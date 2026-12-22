# SPDX-FileCopyrightText: Copyright (c) 2026 Fidel Makatia
# SPDX-License-Identifier: Apache-2.0
"""Byte-exact O-RAN WG4 Split-7.2x eCPRI v2.0 C-Plane (Section Type 1) & U-Plane packetizer and BFP / AI-FH4 codecs."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Any

import numpy as np

# O-RAN.WG4.CUS.0 udCompMeth codes (4-bit field in udCompHdr)
UD_COMP_NONE  = 0x0  # Uncompressed 16-bit I + 16-bit Q (384 bits / PRB)
UD_COMP_BFP   = 0x1  # Block Floating Point (BFP14 = 344 b/PRB, BFP9 = 224 b/PRB, BFP6 = 152 b/PRB)
UD_COMP_AIFH4 = 0xF  # User-Defined AI-Native Learned Companded 4-Bit Fronthaul (104 bits / PRB)


@dataclass(frozen=True)
class FronthaulRateReport:
    method: str
    iq_bitwidth: int
    bits_per_prb_per_port: int
    ecpri_payload_bytes_per_symbol: int
    line_rate_gbps_4t4r_100mhz: float
    line_rate_gbps_64t64r_400mhz: float
    compression_ratio_vs_fp16: float
    compression_ratio_vs_bfp9: float


def build_ecpri_cplane_type1_packet(
    *,
    pc_id: int,
    seq_id: int,
    data_direction_ul: bool,
    frame_id: int,
    subframe_id: int,
    slot_id: int,
    start_symbol_id: int,
    section_id: int,
    start_prbc: int,
    num_prbc: int,
    beam_id: int,
    iq_width: int = 9,
    comp_meth: int = UD_COMP_BFP,
) -> bytes:
    """Construct a standard O-RAN.WG4.CUS.0 eCPRI v2.0 C-Plane Section Type 1 packet (8B eCPRI + 16B Type-1)."""
    ud_comp_hdr = (((iq_width & 0xF) << 4) | (comp_meth & 0xF)) & 0xFF
    dir_ver = ((0 if data_direction_ul else 1) << 7) | (0x1 << 4)
    sub_slot = ((subframe_id & 0xF) << 4) | ((slot_id >> 2) & 0xF)
    slot_sym = ((slot_id & 0x3) << 6) | (start_symbol_id & 0x3F)

    # 8-byte O-RAN C-Plane Radio Application Header (Section Type = 1)
    app_hdr = struct.pack(
        "!BBBBBBBB",
        dir_ver,
        frame_id & 0xFF,
        sub_slot,
        slot_sym,
        1,               # numberOfSections = 1
        1,               # sectionType = 1 (DL/UL Most Channels)
        ud_comp_hdr,
        0,               # reserved
    )
    # 8-byte Section Type 1 entry: sectionId(12b)|rb(1b)|symInc(1b)|startPrbc(10b), numPrbc(8b), reMask(12b)|numSymbol(4b), ef(1b)|beamId(15b)
    w0 = ((section_id & 0xFFF) << 12) | (start_prbc & 0x3FF)
    b0, b1, b2 = (w0 >> 16) & 0xFF, (w0 >> 8) & 0xFF, w0 & 0xFF
    re_numsym = (0xFFF << 4) | 0xE  # all 12 REs, 14 symbols
    ef_beam = beam_id & 0x7FFF
    sec_entry = struct.pack("!BBBBHH", b0, b1, b2, num_prbc & 0xFF, re_numsym, ef_beam)

    payload = app_hdr + sec_entry
    # 8-byte eCPRI Header: rev=0x10 (eCPRI protocol rev 1 per eCPRI v2.0 Table 2 & srsRAN/OCUDU), msgType=0x02, payloadSize (includes 4B Rtcid+Seqid)
    ecpri_hdr = struct.pack("!BBHHH", 0x10, 0x02, len(payload) + 4, pc_id & 0xFFFF, seq_id & 0xFFFF)
    return ecpri_hdr + payload


class ORAN7p2xFronthaulCodec:
    """Standard O-RAN WG4 Block Floating Point (BFP14/BFP9/BFP6) & Learned 4-Bit AI-Fronthaul (`AI-FH4`) Codec."""

    def __init__(
        self,
        *,
        comp_tau: float = 0.22,
        comp_alpha: float = 0.34,
        decomp_c3: float = 0.42,
        pre_gain: float = 1.12,
    ) -> None:
        self.comp_tau = float(comp_tau)
        self.comp_alpha = float(comp_alpha)
        self.decomp_c3 = float(decomp_c3)
        self.pre_gain = float(pre_gain)

    @staticmethod
    def rate_report(method: str, num_prbs_100mhz: int = 132, scs_khz: float = 60.0) -> FronthaulRateReport:
        m = method.upper()
        if m == "FP16":
            bw, bits_prb = 16, 12 * 2 * 16
        elif m == "BFP14":
            bw, bits_prb = 14, 8 + 12 * 2 * 14
        elif m == "BFP9":
            bw, bits_prb = 9, 8 + 12 * 2 * 9
        elif m == "BFP6":
            bw, bits_prb = 6, 8 + 12 * 2 * 6
        elif m in ("AI-FH4", "AIFH4"):
            bw, bits_prb = 4, 8 + 12 * 2 * 4
        else:
            raise ValueError(f"Unknown fronthaul compression method: {method}")

        # 14 OFDM symbols per slot; slot_dur_s = 1e-3 / (scs_khz / 15.0)
        syms_per_sec = 14.0 * 1000.0 * (scs_khz / 15.0)
        ecpri_bytes_sym = int(np.ceil((num_prbs_100mhz * bits_prb) / 8.0)) + 16
        gbps_4t4r_100m = (4.0 * num_prbs_100mhz * bits_prb * syms_per_sec) / 1e9
        # 64T64R 400 MHz @ 120 kHz SCS -> 273 PRBs, 112,000 OFDM symbols/s
        gbps_64t_400m = (64.0 * 273.0 * bits_prb * (14.0 * 8000.0)) / 1e9
        return FronthaulRateReport(
            method=m,
            iq_bitwidth=bw,
            bits_per_prb_per_port=bits_prb,
            ecpri_payload_bytes_per_symbol=ecpri_bytes_sym,
            line_rate_gbps_4t4r_100mhz=round(gbps_4t4r_100m, 4),
            line_rate_gbps_64t64r_400mhz=round(gbps_64t_400m, 3),
            compression_ratio_vs_fp16=round(384.0 / bits_prb, 3),
            compression_ratio_vs_bfp9=round(224.0 / bits_prb, 3),
        )

    @staticmethod
    def compress_decompress_bfp(prb_iq: np.ndarray, iq_width: int = 9) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Standard O-RAN.WG4.CUS.0 Annex A Block Floating Point (12 REs per PRB share 1 unsigned 4-bit exponent)."""
        orig_shape = prb_iq.shape
        n_prb = prb_iq.size // 12
        blocks = np.asarray(prb_iq, dtype=np.complex128).reshape(n_prb, 12)

        # Scale complex float in [-2, 2) to signed 16-bit integer reference grid (Q2.13: 1.0 = 8192)
        re16 = np.clip(np.round(blocks.real * 8192.0), -32768, 32767).astype(np.int32)
        im16 = np.clip(np.round(blocks.imag * 8192.0), -32768, 32767).astype(np.int32)

        max_v = np.maximum(np.max(np.abs(re16), axis=1), np.max(np.abs(im16), axis=1))
        q_max = (1 << (iq_width - 1)) - 1
        q_min = -(1 << (iq_width - 1))

        exponents = np.zeros(n_prb, dtype=np.uint8)
        for p in range(n_prb):
            mv = int(max_v[p])
            exp = 0
            while (mv >> exp) > q_max and exp < (16 - iq_width):
                exp += 1
            exponents[p] = exp

        exp_col = exponents[:, None].astype(np.int32)
        bias = np.where(exp_col > 0, 1 << np.maximum(exp_col - 1, 0), 0)
        q_re = np.clip((re16 + bias) >> exp_col, q_min, q_max)
        q_im = np.clip((im16 + bias) >> exp_col, q_min, q_max)

        rec_re = (q_re << exp_col).astype(np.float64) / 8192.0
        rec_im = (q_im << exp_col).astype(np.float64) / 8192.0
        rec = (rec_re + 1j * rec_im).reshape(orig_shape)
        mant = np.stack([q_re, q_im], axis=-1)
        return rec, exponents, mant

    def compress_decompress_ai_fh4(self, prb_iq: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Hardware-Matched 4-Bit Learned Companded Fronthaul Codec (`AI-FH4`, 104 bits/PRB = 13 bytes/PRB).

        Uses the 8-bit `udCompParam` byte per PRB as a fine 1/32-octave log2 block-gain header
        (eliminating the 0..6.02 dB power-of-2 BFP step waste!) combined with an exact invertible
        monotonic soft-knee rational compander `g(u) = (1 + mu) * u / (1 + mu * |u|)` into 16
        symmetric mid-rise 4-bit levels (`q4 in [-8, +7]` -> `(q4 + 0.5) / 7.5`).
        Total PRB size: `8-bit header + 24 x 4-bit I/Q = 104 bits/PRB` (identical byte size to BFP4,
        -53.6% payload reduction vs. O-RAN BFP9's 224 bits/PRB!).
        """
        orig_shape = prb_iq.shape
        n_prb = prb_iq.size // 12
        blocks = np.asarray(prb_iq, dtype=np.complex128).reshape(n_prb, 12)
        mu = float(max(self.comp_alpha, 0.05))  # default 0.34..0.55

        max_env = np.maximum(
            np.max(np.abs(blocks.real), axis=1),
            np.max(np.abs(blocks.imag), axis=1),
        )
        max_env = np.maximum(max_env, 1e-7)

        # Encode peak scale in 8-bit log2 index (step = 1/24 octave -> max scale quantization error < 0.12 dB!)
        # Index 0..255 covers 2^(-7.5) .. 2^(+3.125), covering all Q2.13 baseband dynamic ranges.
        log2_s = np.log2(max_env)
        exp_u8 = np.clip(np.round((log2_s + 7.5) * 24.0), 0, 255).astype(np.uint8)
        scale_rec = (2.0 ** ((exp_u8.astype(np.float64) / 24.0) - 7.5))[:, None]

        u_re = np.clip(blocks.real / scale_rec, -1.0, 1.0)
        u_im = np.clip(blocks.imag / scale_rec, -1.0, 1.0)

        # Monotonic rational companding g(u) = (1 + mu) u / (1 + mu |u|) in [-1, +1]
        c_re = ((1.0 + mu) * u_re) / (1.0 + mu * np.abs(u_re))
        c_im = ((1.0 + mu) * u_im) / (1.0 + mu * np.abs(u_im))

        # 16-level symmetric mid-rise 4-bit quantizer: q in {-8, -7, ..., +6, +7}, level = (q + 0.5) / 7.5
        q4_re = np.clip(np.floor(c_re * 7.5), -8, 7).astype(np.int32)
        q4_im = np.clip(np.floor(c_im * 7.5), -8, 7).astype(np.int32)

        deq_re = np.clip((q4_re.astype(np.float64) + 0.5) / 7.5, -0.999, 0.999)
        deq_im = np.clip((q4_im.astype(np.float64) + 0.5) / 7.5, -0.999, 0.999)

        # Exact closed-form inverse expansion g^{-1}(v) = v / (1 + mu - mu |v|)
        inv_re = deq_re / np.maximum(1.0 + mu - mu * np.abs(deq_re), 1e-6)
        inv_im = deq_im / np.maximum(1.0 + mu - mu * np.abs(deq_im), 1e-6)

        rec = ((inv_re + 1j * inv_im) * scale_rec).reshape(orig_shape)
        return rec, exp_u8, np.stack([q4_re, q4_im], axis=-1)


def build_ecpri_uplane_packet(
    *,
    pc_id: int,
    seq_id: int,
    data_direction_ul: bool,
    frame_id: int,
    subframe_id: int,
    slot_id: int,
    symbol_id: int,
    section_id: int,
    start_prbu: int,
    exponents: np.ndarray,
    mantissas_iq: np.ndarray,
    iq_width: int,
    comp_meth: int,
) -> bytes:
    """Pack compressed PRBs into a byte-exact O-RAN.WG4.CUS.0 eCPRI U-Plane packet."""
    n_prb = int(len(exponents))
    dir_ver = ((0 if data_direction_ul else 1) << 7) | (0x1 << 4)
    sub_slot = ((subframe_id & 0xF) << 4) | ((slot_id >> 2) & 0xF)
    slot_sym = ((slot_id & 0x3) << 6) | (symbol_id & 0x3F)
    ud_comp_hdr = (((iq_width & 0xF) << 4) | (comp_meth & 0xF)) & 0xFF

    app_hdr = struct.pack("!BBBB", dir_ver, frame_id & 0xFF, sub_slot, slot_sym)
    w0 = ((section_id & 0xFFF) << 12) | (start_prbu & 0x3FF)
    sec_hdr = struct.pack("!BBBBBB", (w0 >> 16) & 0xFF, (w0 >> 8) & 0xFF, w0 & 0xFF, n_prb & 0xFF, ud_comp_hdr, 0)

    prb_chunks: list[bytes] = []
    mask = (1 << iq_width) - 1
    for p in range(n_prb):
        exp_byte = struct.pack("!B", int(exponents[p]) & 0xFF)
        acc = 0
        nbits = 0
        out_b = bytearray()
        for re_i in range(12):
            for c_i in range(2):
                val = int(mantissas_iq[p, re_i, c_i]) & mask
                acc = (acc << iq_width) | val
                nbits += iq_width
                while nbits >= 8:
                    nbits -= 8
                    out_b.append((acc >> nbits) & 0xFF)
        if nbits > 0:
            out_b.append((acc << (8 - nbits)) & 0xFF)
        prb_chunks.append(exp_byte + bytes(out_b))

    payload = app_hdr + sec_hdr + b"".join(prb_chunks)
    ecpri_hdr = struct.pack("!BBHHH", 0x10, 0x00, len(payload) + 4, pc_id & 0xFFFF, seq_id & 0xFFFF)
    return ecpri_hdr + payload


def parse_ecpri_uplane_packet(pkt: bytes) -> dict[str, Any]:
    """Parse and validate an O-RAN.WG4.CUS.0 eCPRI U-Plane packet header & compressed PRB payload."""
    rev, msg_type, plen, pc_id, seq_id = struct.unpack("!BBHHH", pkt[:8])
    assert (rev >> 4) in (1, 2) and msg_type == 0x00, "Invalid eCPRI U-Plane header"
    body_len = (plen - 4) if (plen >= 14 and (4 + plen) <= len(pkt)) else plen
    body = pkt[8 : 8 + body_len]
    dir_ver, frame_id, sub_slot, slot_sym = struct.unpack("!BBBB", body[:4])
    b0, b1, b2, n_prb, ud_comp_hdr, _ = struct.unpack("!BBBBBB", body[4:10])
    w0 = (b0 << 16) | (b1 << 8) | b2
    iq_width = (ud_comp_hdr >> 4) & 0xF
    comp_meth = ud_comp_hdr & 0xF
    if iq_width == 0 and comp_meth == 0:
        iq_width = 16
    prb_bytes = 1 + int(np.ceil((24 * iq_width) / 8.0))
    return {
        "ecpri_version": rev >> 4,
        "pc_id": pc_id,
        "seq_id": seq_id,
        "is_uplink": not bool((dir_ver >> 7) & 1),
        "frame_id": frame_id,
        "subframe_id": (sub_slot >> 4) & 0xF,
        "slot_id": ((sub_slot & 0xF) << 2) | ((slot_sym >> 6) & 0x3),
        "symbol_id": slot_sym & 0x3F,
        "section_id": (w0 >> 12) & 0xFFF,
        "start_prbu": w0 & 0x3FF,
        "num_prbu": n_prb,
        "iq_width": iq_width,
        "comp_meth": comp_meth,
        "bytes_per_prb": prb_bytes,
        "total_packet_bytes": len(pkt),
    }
