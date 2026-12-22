// SPDX-FileCopyrightText: Copyright (c) 2026 Fidel Makatia
// SPDX-License-Identifier: Apache-2.0
//
// Bidirectional Open Fronthaul Split-7.2x Interoperability Harness against
// Unmodified Upstream Linux Foundation OCUDU (srsRAN Project) `lib/ofh`:
//   1. `encode-dl`: Uses real `ocudu::ofh` C-Plane (`ST0`, `ST1`, `ST3`) &
//      U-Plane (`BFP9`, `BFP14`, `UNC16`) builders + `ocudu::ecpri` +
//      `ocudu::ether` VLAN builders to emit standard MTU-1500 `.pcap` frames
//      for ingestion by `open-6g-ai-oru-7p2x` and live `AUP-ZU3` FPGA silicon.
//   2. `decode-ul`: Feeds UL `.pcap` frames emitted by `open-6g-ai-oru-7p2x`
//      (from live `AUP-ZU3` `xfft:9.1` 4096-FFT silicon) directly into real
//      `ocudu::ether::vlan_frame_decoder` -> `ocudu::ecpri::packet_decoder` ->
//      `ocudu::ofh::uplane_message_decoder`, verifying 100% packet acceptance
//      and dumping reconstructed complex subcarriers for 3GPP EVM verification.

#include "ocudu/adt/complex.h"
#include "ocudu/adt/span.h"
#include "ocudu/ocudulog/ocudulog.h"
#include "ocudu/ofh/compression/compression_factory.h"
#include "ocudu/ofh/compression/compression_properties.h"
#include "ocudu/ofh/ecpri/ecpri_factories.h"
#include "ocudu/ofh/ethernet/ethernet_factories.h"
#include "ocudu/ofh/serdes/ofh_serdes_factories.h"
#include "ocudu/ran/cyclic_prefix.h"
#include "ocudu/ran/slot_point.h"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <memory>
#include <random>
#include <string>
#include <vector>

using namespace ocudu;

namespace {

#pragma pack(push, 1)
struct pcap_global_hdr_t {
  uint32_t magic_number;
  uint16_t version_major;
  uint16_t version_minor;
  int32_t  thiszone;
  uint32_t sigfigs;
  uint32_t snaplen;
  uint32_t network;
};

struct pcap_pkt_hdr_t {
  uint32_t ts_sec;
  uint32_t ts_usec;
  uint32_t incl_len;
  uint32_t orig_len;
};
#pragma pack(pop)

unsigned bw_to_prbs(int bw_mhz)
{
  if (bw_mhz == 20) {
    return 51U;
  }
  if (bw_mhz == 40) {
    return 106U;
  }
  return 273U;
}

ofh::ru_compression_params parse_codec(const std::string& name)
{
  if (name == "UNC16" || name == "NONE") {
    return {ofh::compression_type::none, 16U};
  }
  if (name == "BFP14") {
    return {ofh::compression_type::BFP, 14U};
  }
  return {ofh::compression_type::BFP, 9U};
}

void write_pcap_file(const std::string& path, const std::vector<std::vector<uint8_t>>& frames)
{
  std::ofstream ofs(path, std::ios::binary);
  if (!ofs) {
    std::cerr << "FATAL: Cannot open output PCAP: " << path << "\n";
    std::exit(1);
  }
  pcap_global_hdr_t gh{0xA1B2C3D4U, 2U, 4U, 0, 0U, 65535U, 1U};
  ofs.write(reinterpret_cast<const char*>(&gh), sizeof(gh));
  uint32_t idx = 0;
  for (const auto& f : frames) {
    pcap_pkt_hdr_t ph{1700001000U, idx * 50U, static_cast<uint32_t>(f.size()), static_cast<uint32_t>(f.size())};
    ofs.write(reinterpret_cast<const char*>(&ph), sizeof(ph));
    ofs.write(reinterpret_cast<const char*>(f.data()), static_cast<std::streamsize>(f.size()));
    ++idx;
  }
}

std::vector<std::vector<uint8_t>> read_pcap_file(const std::string& path)
{
  std::ifstream ifs(path, std::ios::binary);
  if (!ifs) {
    std::cerr << "FATAL: Cannot open input PCAP: " << path << "\n";
    std::exit(1);
  }
  pcap_global_hdr_t gh{};
  ifs.read(reinterpret_cast<char*>(&gh), sizeof(gh));
  if (!ifs || gh.magic_number != 0xA1B2C3D4U) {
    std::cerr << "FATAL: Invalid libpcap header in " << path << "\n";
    std::exit(1);
  }
  std::vector<std::vector<uint8_t>> out;
  while (ifs.peek() != EOF) {
    pcap_pkt_hdr_t ph{};
    ifs.read(reinterpret_cast<char*>(&ph), sizeof(ph));
    if (!ifs) {
      break;
    }
    std::vector<uint8_t> pkt(ph.incl_len);
    ifs.read(reinterpret_cast<char*>(pkt.data()), static_cast<std::streamsize>(ph.incl_len));
    if (!ifs) {
      break;
    }
    out.push_back(std::move(pkt));
  }
  return out;
}

int run_encode_dl(const std::string& pcap_path, const std::string& csv_path, int bw_mhz, const std::string& codec_str)
{
  ocudulog::init();
  auto& logger = ocudulog::fetch_basic_logger("OFH_INTEROP");
  logger.set_level(ocudulog::basic_levels::warning);

  const unsigned                   nof_prbs = bw_to_prbs(bw_mhz);
  const ofh::ru_compression_params compr    = parse_codec(codec_str);

  // Scale float [-2, +2) -> Q1.15 int16 with 0.25 factor so 1.0 == 8192 (exact Q2.13 scale!)
  std::array<std::unique_ptr<ofh::iq_compressor>, ofh::NOF_COMPRESSION_TYPES_SUPPORTED> comps;
  for (unsigned i = 0; i < comps.size(); ++i) {
    comps[i] = ofh::create_iq_compressor(static_cast<ofh::compression_type>(i), logger, 0.25F);
  }
  auto comp_sel   = ofh::create_iq_compressor_selector(std::move(comps));
  auto cp_builder = ofh::create_ofh_control_plane_dynamic_compression_message_builder();
  auto up_builder = ofh::create_dynamic_compr_method_ofh_user_plane_packet_builder(logger, *comp_sel);
  auto ec_builder = ecpri::create_ecpri_packet_builder();

  ether::vlan_frame_params eth_p{};
  eth_p.mac_dst_address = {0x00, 0x0A, 0x35, 0x06, 0x72, 0x00};
  eth_p.mac_src_address = {0x00, 0x1B, 0x21, 0xAA, 0x55, 0x01};
  eth_p.vlan_config     = ether::vlan_parameters{.tci_vid = 5, .tci_pcp = 7};
  eth_p.eth_type        = 0xAEFE;
  auto eth_builder      = ether::create_vlan_frame_builder(eth_p);

  const unsigned eth_hdr_len = eth_builder->get_header_size().value();
  const unsigned ec_ctrl_len = ec_builder->get_header_size(ecpri::message_type::rt_control_data).value();
  const unsigned ec_data_len = ec_builder->get_header_size(ecpri::message_type::iq_data).value();

  // Slot: numerology=1 (30 kHz), SFN=1, subframe=0, slot_in_subframe=0, sym=1
  slot_point slot(1U, 1U, 0U, 0U);
  std::vector<std::vector<uint8_t>> frames;

  // 1. Build C-Plane Section Type 1 DL Grant via unmodified `ocudu::ofh::cplane_message_builder`
  {
    std::vector<uint8_t> buf(256, 0);
    ofh::cplane_section_type1_parameters cp1{};
    cp1.radio_hdr.direction    = ofh::data_direction::downlink;
    cp1.radio_hdr.filter_index = ofh::filter_index_type::standard_channel_filter;
    cp1.radio_hdr.start_symbol = 1U;
    cp1.radio_hdr.slot         = slot;
    cp1.compr_params           = compr;
    cp1.section_fields.common_fields.section_id  = 1U;
    cp1.section_fields.common_fields.prb_start   = 0U;
    cp1.section_fields.common_fields.nof_prb     = nof_prbs;
    cp1.section_fields.common_fields.re_mask     = 0x0FFFU;
    cp1.section_fields.common_fields.nof_symbols = 1U;
    cp1.section_fields.beam_id                   = 0U;

    unsigned cp_len = cp_builder->build_dl_ul_radio_channel_message(
        span<uint8_t>(buf.data() + eth_hdr_len + ec_ctrl_len, buf.size() - eth_hdr_len - ec_ctrl_len), cp1);
    unsigned raw_len = eth_hdr_len + ec_ctrl_len + cp_len;
    ecpri::realtime_control_parameters rtp{};
    rtp.rtc_id = 0x0001U;
    rtp.seq_id = 0x0180U; // seqId=1, E=1, subSeq=0
    ec_builder->build_control_packet(span<uint8_t>(buf.data() + eth_hdr_len, ec_ctrl_len + cp_len), rtp);
    eth_builder->build_frame(span<uint8_t>(buf.data(), raw_len));

    unsigned padded_len = std::max(64U, ((raw_len + 15U) / 16U) * 16U);
    buf.resize(padded_len, 0U);
    frames.push_back(std::move(buf));
  }

  // 2. Generate deterministic 256-QAM constellation across `nof_prbs * 12` subcarriers
  const unsigned        total_sc = nof_prbs * 12U;
  std::mt19937          rng(2026072U + static_cast<unsigned>(bw_mhz));
  std::uniform_int_distribution<int> pam16(-15, 15);
  std::vector<cbf16_t>  iq_bf16(total_sc);
  std::ofstream         csv(csv_path);
  const float           norm = 1.0F / std::sqrt(170.0F) * 0.55F;
  for (unsigned k = 0; k < total_sc; ++k) {
    int   lv_i = 2 * (rng() % 8) - 15 + 8; // {-15,-13,...,+13,+15} 256-QAM levels
    int   lv_q = 2 * (rng() % 8) - 15 + 8;
    lv_i       = -15 + 2 * static_cast<int>(rng() % 16U);
    lv_q       = -15 + 2 * static_cast<int>(rng() % 16U);
    float re   = static_cast<float>(lv_i) * norm;
    float im   = static_cast<float>(lv_q) * norm;
    iq_bf16[k] = to_cbf16(cf_t{re, im});
    cf_t q_cf  = to_cf(iq_bf16[k]);
    csv << q_cf.real() << "," << q_cf.imag() << "\n";
  }
  csv.close();

  // 3. Segment U-Plane into standard MTU-1500 Ethernet frames via `ocudu::ofh::uplane_message_builder`
  const unsigned prb_bytes    = ofh::get_compressed_prb_size(compr).value();
  const unsigned up_hdr_bytes = up_builder->get_header_size(compr).value();
  const unsigned max_prbs_pkt = std::max(1U, (1500U - 48U) / prb_bytes);

  unsigned seq_idx = 0U;
  for (unsigned p0 = 0; p0 < nof_prbs; p0 += max_prbs_pkt) {
    unsigned p1     = std::min(p0 + max_prbs_pkt, nof_prbs);
    unsigned n_cur  = p1 - p0;
    bool     is_end = (p1 == nof_prbs);

    std::vector<uint8_t> buf(2048, 0);
    ofh::uplane_message_params upp{};
    upp.direction          = ofh::data_direction::downlink;
    upp.slot               = slot;
    upp.filter_index       = ofh::filter_index_type::standard_channel_filter;
    upp.start_prb          = p0;
    upp.nof_prb            = n_cur;
    upp.symbol_id          = 1U;
    upp.sect_type          = ofh::section_type::type_1;
    upp.compression_params = compr;

    span<const cbf16_t> iq_slice(iq_bf16.data() + p0 * 12U, n_cur * 12U);
    unsigned up_len = up_builder->build_message(
        span<uint8_t>(buf.data() + eth_hdr_len + ec_data_len, up_hdr_bytes + n_cur * prb_bytes + 32U), iq_slice, upp);

    unsigned raw_len = eth_hdr_len + ec_data_len + up_len;
    ecpri::iq_data_parameters iqp{};
    iqp.pc_id  = 0x0001U;
    iqp.seq_id = static_cast<uint16_t>(((seq_idx & 0xFFU) << 8U) | ((is_end ? 1U : 0U) << 7U) | (seq_idx & 0x7FU));
    ec_builder->build_data_packet(span<uint8_t>(buf.data() + eth_hdr_len, ec_data_len + up_len), iqp);
    eth_builder->build_frame(span<uint8_t>(buf.data(), raw_len));

    unsigned padded_len = std::max(64U, ((raw_len + 15U) / 16U) * 16U);
    buf.resize(padded_len, 0U);
    frames.push_back(std::move(buf));
    ++seq_idx;
  }

  write_pcap_file(pcap_path, frames);
  std::cout << "OCUDU_SRSRAN_ENCODE_DL_OK bw=" << bw_mhz << "MHz codec=" << codec_str << " prbs=" << nof_prbs
            << " frames=" << frames.size() << "\n";
  return 0;
}

int run_decode_ul(const std::string& pcap_path, const std::string& csv_path, int bw_mhz)
{
  ocudulog::init();
  auto& logger = ocudulog::fetch_basic_logger("OFH_INTEROP");
  logger.set_level(ocudulog::basic_levels::warning);

  const unsigned nof_prbs = bw_to_prbs(bw_mhz);
  auto           frames   = read_pcap_file(pcap_path);
  if (frames.empty()) {
    std::cerr << "FATAL: Empty UL PCAP in decode-ul\n";
    return 2;
  }

  std::array<std::unique_ptr<ofh::iq_decompressor>, ofh::NOF_COMPRESSION_TYPES_SUPPORTED> decomps;
  for (unsigned i = 0; i < decomps.size(); ++i) {
    decomps[i] = ofh::create_iq_decompressor(static_cast<ofh::compression_type>(i), logger);
  }
  auto decomp_sel  = ofh::create_iq_decompressor_selector(std::move(decomps));
  auto eth_decoder = ether::create_vlan_frame_decoder(logger, 0U);
  auto ec_decoder  = ecpri::create_ecpri_packet_decoder_using_payload_size(logger, 0U);
  auto up_decoder  = ofh::create_dynamic_compr_method_ofh_user_plane_packet_decoder(
      logger, subcarrier_spacing::kHz30, cyclic_prefix::NORMAL, nof_prbs, 0U, std::move(decomp_sel));

  std::vector<cf_t> full_grid(nof_prbs * 12U, cf_t{0.0F, 0.0F});
  unsigned          decoded_pkts = 0U;
  unsigned          decoded_prbs = 0U;

  for (const auto& pkt : frames) {
    ether::vlan_frame_params eth_out{};
    span<const uint8_t>      ec_span = eth_decoder->decode(span<const uint8_t>(pkt.data(), pkt.size()), eth_out);
    if (ec_span.empty()) {
      std::cerr << "FATAL: OCUDU vlan_frame_decoder rejected packet!\n";
      return 3;
    }
    // Note: In OCUDU (`vlan_ethernet_frame_decoder_impl.cpp`), Linux NIC hardware RX VLAN stripping removes the 4-byte
    // 802.1Q tag before userspace socket delivery; strip 802.1Q tag when reading raw wire `.pcap` captures.
    uint16_t eff_ethertype = eth_out.eth_type;
    if (eff_ethertype == 0x8100U && ec_span.size() >= 4U) {
      eff_ethertype = static_cast<uint16_t>((static_cast<uint16_t>(ec_span[2]) << 8U) | ec_span[3]);
      ec_span       = ec_span.subspan(4U, ec_span.size() - 4U);
    }
    if (eff_ethertype != 0xAEFEU) {
      std::cerr << "FATAL: Expected inner EtherType 0xAEFE, got 0x" << std::hex << eff_ethertype << std::dec << "\n";
      return 3;
    }

    ecpri::packet_parameters ec_out{};
    span<const uint8_t>      oran_span = ec_decoder->decode(ec_span, ec_out);
    if (oran_span.empty() || ec_out.header.msg_type != ecpri::message_type::iq_data) {
      std::cerr << "FATAL: OCUDU ecpri::packet_decoder_use_header_payload_size rejected packet!\n";
      return 4;
    }

    ofh::uplane_message_decoder_results up_res{};
    if (!up_decoder->decode(up_res, oran_span) || up_res.sections.empty()) {
      std::cerr << "FATAL: OCUDU ofh::uplane_message_decoder rejected UL U-Plane packet!\n";
      return 5;
    }

    const auto& sec = up_res.sections.front();
    for (unsigned p = 0; p < sec.nof_prbs; ++p) {
      unsigned dst_prb = sec.start_prb + p * (sec.is_every_rb_used ? 1U : 2U);
      if (dst_prb < nof_prbs) {
        for (unsigned r = 0; r < 12U; ++r) {
          cf_t val = to_cf(sec.iq_samples[p * 12U + r]);
          // Convert Q1.15 full-scale (32768) back to Q2.13 unity (8192) -> x4.0f
          full_grid[dst_prb * 12U + r] = cf_t{val.real() * 4.0F, val.imag() * 4.0F};
        }
        ++decoded_prbs;
      }
    }
    ++decoded_pkts;
  }

  std::ofstream csv(csv_path);
  for (const auto& c : full_grid) {
    csv << c.real() << "," << c.imag() << "\n";
  }
  csv.close();

  std::cout << "OCUDU_SRSRAN_DECODE_UL_OK bw=" << bw_mhz << "MHz pkts=" << decoded_pkts << " prbs=" << decoded_prbs
            << "\n";
  return 0;
}

} // namespace

int main(int argc, char** argv)
{
  if (argc >= 6 && std::string(argv[1]) == "--encode-dl") {
    return run_encode_dl(argv[2], argv[3], std::atoi(argv[4]), argv[5]);
  }
  if (argc >= 5 && std::string(argv[1]) == "--decode-ul") {
    return run_decode_ul(argv[2], argv[3], std::atoi(argv[4]));
  }
  std::cerr << "Usage:\n"
            << "  " << argv[0] << " --encode-dl <out.pcap> <out_iq.csv> <bw_mhz> <UNC16|BFP14|BFP9>\n"
            << "  " << argv[0] << " --decode-ul <in_ul.pcap> <out_iq.csv> <bw_mhz>\n";
  return 1;
}
