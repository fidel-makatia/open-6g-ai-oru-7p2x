# SPDX-FileCopyrightText: Copyright (c) 2026 Fidel Makatia
# SPDX-License-Identifier: Apache-2.0
"""
Zero-Gatekeeper Third-Party Community & Industry Interoperability Validation Suite (`v2.1.0`):
  1. Official IETF `pyang --strict --canonical --lint` YANG 1.1 Schema Audit (`RFC 7950` + `RFC 8407`)
     & `RFC 6241` (`v1.0` `]]>]]>` EOM + `v1.1` Chunked) XML `<rpc>` / `<rpc-reply>` Wire Framing (`lxml.etree`).
  2. Official Unmodified Wireshark `tshark` (`oran_fh_cus`, `ecpri`, `ptp`, `vlan`) 4-Plane Protocol
     Dissector Audit across 19 Golden Frames (`PTPv2 0x88F7`, `C-Plane ST0/ST1/rb=1/ExtType=11/ST3 PRACH`,
     `U-Plane MTU-1500 UNC16/BFP14/BFP9/MuLaw8/4-Bit AI-FH4`) -> `0` Malformed & `0` Expert Alerts.
  3. Unmodified Upstream Linux Foundation `OCUDU` (`srsRAN Project`, `lib/ofh` Open Fronthaul Split-7.2x O-DU)
     Bidirectional C++17 Interoperability across `20 / 40 / 100 MHz` (`51 / 106 / 273 PRBs`) and
     `UNC16 / BFP14 / BFP9`, verified BOTH against `ORANWG4RealTimeORUEngine` AND directly through
     Live Physical `Real Digital AUP-ZU3` (`XCZU3EG` @ `150.0 MHz` + Xilinx `xfft:9.1` `4096-IFFT/FFT`) Silicon!
"""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from lxml import etree
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from open6g_ai_oru import (
    CARRIER_PRBS_30KHZ,
    FFT_SIZE_UNIFIED,
    ORAN7p2xFronthaulCodec,
    ORANWG4MPlaneServer,
    ORANWG4RealTimeORUEngine,
    PTP_MSG_ANNOUNCE,
    PTP_MSG_DELAY_REQ,
    PTP_MSG_DELAY_RESP,
    PTP_MSG_FOLLOW_UP,
    PTP_MSG_SYNC,
    UD_COMP_AIFH4,
    UD_COMP_BFP,
    UD_COMP_MULAW,
    UD_COMP_NONE,
    build_ieee1588_l2_ptp_frame,
    build_wg4_cplane_frame,
    segment_uplane_mtu_frames,
    write_ethernet_pcap,
)
from run_oran_wg4_conformance_suite import (
    SiliconBatchBuilder,
    XSDB_BAT,
    build_ul_lowphy_wire_capture,
    build_wg4_conf_server_elf,
    compute_evm_pct,
    mplane_cfg0_word,
    parse_job_results,
)

STAGE4_EXP = ROOT / "04_fpga_hil" / "export"
YANG_DIR   = ROOT / "sw_mplane_yang"


def to_wsl_path(win_path: Path) -> str:
    p = win_path.resolve().as_posix()
    drive = p[0].lower()
    return f"/mnt/{drive}{p[2:]}"


def read_pcap_frames(pcap_path: Path) -> list[bytes]:
    raw = pcap_path.read_bytes()
    magic = struct.unpack("<I", raw[:4])[0]
    assert magic == 0xA1B2C3D4, f"Unexpected PCAP magic: {magic:#x}"
    pos = 24
    frames: list[bytes] = []
    while pos + 16 <= len(raw):
        _, _, incl_len, _ = struct.unpack("<IIII", raw[pos : pos + 16])
        pos += 16
        frames.append(raw[pos : pos + incl_len])
        pos += incl_len
    return frames


def run_wsl_bash(cmd: str) -> str:
    proc = subprocess.run(["wsl", "-d", "Ubuntu-24.04", "--", "bash", "-lc", cmd], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"WSL command failed ({proc.returncode}): {cmd}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
    return proc.stdout


def audit_pillar1_pyang_and_rfc6241() -> dict[str, Any]:
    pyang_exe = Path(sys.executable).parent / ("pyang.exe" if sys.platform == "win32" else "pyang")
    yang_files = [YANG_DIR / "o-ran-wg4-core-bundle.yang", YANG_DIR / "o-ran-ai-oru-ext.yang"]
    ver_proc = subprocess.run([str(pyang_exe), "--version"], capture_output=True, text=True, check=True)
    pyang_ver = ver_proc.stdout.strip()

    lint_proc = subprocess.run(
        [str(pyang_exe), "--strict", "--canonical", "--lint", *[str(p) for p in yang_files]],
        capture_output=True,
        text=True,
    )
    diag = (lint_proc.stdout + lint_proc.stderr).strip()
    assert lint_proc.returncode == 0 and diag == "", f"pyang --strict --canonical --lint failed:\n{diag}"

    # RFC 6241 v1.0 EOM & v1.1 Chunked Wire Framing + lxml XML Validation
    srv = ORANWG4MPlaneServer()
    hs = srv.connect_call_home_ssh(username="oran-sudo", password="OranSudo#2026!")
    assert hs["ok"]
    sid = hs["session_id"]
    hello_doc = etree.fromstring(hs["hello_xml"].encode("utf-8"))
    assert hello_doc.tag == "{urn:ietf:params:xml:ns:netconf:base:1.0}hello"

    rpcs = [
        ("101", True, '<rpc xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="101"><get/></rpc>'),
        ("102", True, '<rpc xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="102"><get><filter type="subtree"><uplane-conf xmlns="urn:o-ran:wg4-core:17.0"/></filter></get></rpc>'),
        ("103", True, '<rpc xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="103"><edit-config><target><running/></target><config><ai-oru-config xmlns="urn:o-ran:ai-oru-ext:2.0"><active-carrier-bw-mhz>40</active-carrier-bw-mhz><active-compression>BFP9</active-compression></ai-oru-config></config></edit-config></rpc>'),
        ("104", False, '<rpc xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="104"><create-subscription xmlns="urn:ietf:params:xml:ns:netconf:notification:1.0"/></rpc>'),
        ("105", False, '<rpc xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="105"><supervision-watchdog-reset xmlns="urn:o-ran:supervision:1.0"/></rpc>'),
    ]
    verified_rpcs = 0
    for mid, use_v11, xml_req in rpcs:
        wire_req = srv.frame_rfc6241_wire_message(xml_req, base_1_1_chunked=use_v11)
        out = srv.dispatch_rfc6241_wire_rpc(sid, wire_req)
        assert out["ok"] and out["message_id"] == mid
        unframed_xml, fver = srv.unframe_rfc6241_wire_message(out["reply_wire"])
        assert fver == ("1.1" if use_v11 else "1.0")
        doc = etree.fromstring(unframed_xml.encode("utf-8"))
        assert doc.tag == "{urn:ietf:params:xml:ns:netconf:base:1.0}rpc-reply"
        assert doc.attrib.get("message-id") == mid
        assert len(doc.findall(".//{urn:ietf:params:xml:ns:netconf:base:1.0}rpc-error")) == 0
        verified_rpcs += 1

    assert srv.datastore["uplane-conf"]["active-bw-mhz"] == 40
    print(f"[INTEROP 1/3 PASS] {pyang_ver} (--strict --canonical --lint: 0 errors, 0 warnings) & {verified_rpcs}/5 RFC 6241 v1.0/v1.1 XML RPCs verified via lxml")
    return {
        "pyang_version": pyang_ver,
        "yang_files_audited": [p.name for p in yang_files],
        "pyang_strict_canonical_lint_errors": 0,
        "pyang_strict_canonical_lint_warnings": 0,
        "rfc6241_framed_xml_rpcs_verified": verified_rpcs,
        "netconf_framing_versions_tested": ["1.0 (]]>]]>)", "1.1 (Chunked #<len>)"],
    }


def audit_pillar2_wireshark_tshark() -> dict[str, Any]:
    codec = ORAN7p2xFronthaulCodec()
    rng = np.random.default_rng(72021)
    grid273 = (rng.standard_normal((273, 12)) + 1j * rng.standard_normal((273, 12))) * 0.25
    ts0 = 1700000000123456789

    pkts: list[bytes] = [
        # 5 S-Plane IEEE 1588v2 L2 (`0x88F7`, ITU-T G.8275.1 `domainNumber=24`) frames
        build_ieee1588_l2_ptp_frame(msg_type=PTP_MSG_ANNOUNCE, seq_id=1, timestamp_ns=ts0),
        build_ieee1588_l2_ptp_frame(msg_type=PTP_MSG_SYNC, seq_id=2, timestamp_ns=ts0),
        build_ieee1588_l2_ptp_frame(msg_type=PTP_MSG_FOLLOW_UP, seq_id=2, timestamp_ns=ts0),
        build_ieee1588_l2_ptp_frame(msg_type=PTP_MSG_DELAY_REQ, seq_id=3, timestamp_ns=ts0 + 5000),
        build_ieee1588_l2_ptp_frame(msg_type=PTP_MSG_DELAY_RESP, seq_id=3, timestamp_ns=ts0 + 5420),
        # 5 C-Plane (`0xAEFE`, `msgType=0x02`) frames: ST0, ST1 100 MHz (`numPrbc=0`), ST1 `rb=1`, ST1 + Cat-B `ExtType=11`, ST3 NR PRACH
        build_wg4_cplane_frame(section_type=0, data_direction_ul=False, frame_id=1, subframe_id=0, slot_id=0, start_symbol_id=0, num_prbc=51, seq_id=0),
        build_wg4_cplane_frame(section_type=1, data_direction_ul=False, frame_id=1, subframe_id=0, slot_id=0, start_symbol_id=1, num_prbc=273, iq_width=9, comp_meth=UD_COMP_BFP, seq_id=1),
        build_wg4_cplane_frame(section_type=1, data_direction_ul=True, frame_id=1, subframe_id=0, slot_id=0, start_symbol_id=2, num_prbc=25, rb_interleaved=1, iq_width=14, comp_meth=UD_COMP_BFP, seq_id=2),
        build_wg4_cplane_frame(section_type=1, data_direction_ul=False, frame_id=1, subframe_id=0, slot_id=0, start_symbol_id=3, num_prbc=16, iq_width=9, comp_meth=UD_COMP_BFP, catb_ext11_weights=np.exp(1j * np.linspace(0.0, 1.2, 8)) * 0.35, seq_id=3),
        build_wg4_cplane_frame(section_type=3, data_direction_ul=True, frame_id=1, subframe_id=2, slot_id=1, start_symbol_id=0, num_prbc=12, prach_freq_offset_half_scs=-612, seq_id=4),
    ]
    # 9 U-Plane (`0xAEFE`, `msgType=0x00`) MTU-1500 frames across all 5 codecs (including 6-fragment 100 MHz 273-PRB BFP9? keep golden compact: 2-frag 100-PRB BFP9 + BFP14 + UNC16 + MuLaw8 + 2-frag 200-PRB AI-FH4 = 9 U-Plane frames -> 19 total frames, ~19 KB!)
    pkts += segment_uplane_mtu_frames(prb_grid=grid273, active_prb_indices=np.arange(100), codec_name="BFP9", codec_obj=codec, data_direction_ul=False, frame_id=1, symbol_id=1, seq_start=0)
    pkts += segment_uplane_mtu_frames(prb_grid=grid273, active_prb_indices=np.arange(16), codec_name="BFP14", codec_obj=codec, data_direction_ul=True, frame_id=1, symbol_id=2, seq_start=2)
    pkts += segment_uplane_mtu_frames(prb_grid=grid273, active_prb_indices=np.arange(16), codec_name="UNC16", codec_obj=codec, data_direction_ul=False, frame_id=1, symbol_id=4, seq_start=3)
    pkts += segment_uplane_mtu_frames(prb_grid=grid273, active_prb_indices=np.arange(16), codec_name="MULAW8", codec_obj=codec, data_direction_ul=False, frame_id=1, symbol_id=5, seq_start=4)
    pkts += segment_uplane_mtu_frames(prb_grid=grid273, active_prb_indices=np.arange(200), codec_name="AI-FH4", codec_obj=codec, data_direction_ul=True, frame_id=1, symbol_id=6, seq_start=5)

    STAGE4_EXP.mkdir(parents=True, exist_ok=True)
    golden_pcap = STAGE4_EXP / "open6g_ai_oru_wg4_4plane_golden.pcap"
    n_written = write_ethernet_pcap(golden_pcap, pkts)

    wsl_pcap = to_wsl_path(golden_pcap)
    tshark_ver = run_wsl_bash("tshark --version | head -n 1").strip()
    opts = "-o oran_fh_cus.oran.ud_comp_hdr_down:TRUE -o oran_fh_cus.oran.ud_comp_hdr_up:TRUE -o oran_fh_cus.oran.num_bf_antennas:8 -o oran_fh_cus.oran.num_weights_per_bundle:8"
    summary_lines = [ln.strip() for ln in run_wsl_bash(f"tshark -2 -r '{wsl_pcap}' {opts}").splitlines() if ln.strip()]
    malformed_cnt = int(run_wsl_bash(f"tshark -2 -r '{wsl_pcap}' {opts} -Y _ws.malformed | wc -l").strip())
    expert_cnt    = int(run_wsl_bash(f"tshark -2 -r '{wsl_pcap}' {opts} -Y _ws.expert | wc -l").strip())

    assert len(summary_lines) == n_written, f"Expected {n_written} dissected frames, got {len(summary_lines)}"
    assert malformed_cnt == 0, f"Wireshark tshark reported {malformed_cnt} malformed frames!"
    assert expert_cnt == 0, f"Wireshark tshark reported {expert_cnt} expert alerts!"

    print(f"[INTEROP 2/3 PASS] {tshark_ver}: {n_written}/{n_written} 4-Plane frames dissected cleanly (0 malformed, 0 expert alerts)")
    return {
        "tshark_version": tshark_ver,
        "golden_pcap_file": golden_pcap.name,
        "golden_pcap_bytes": golden_pcap.stat().st_size,
        "total_frames_audited": n_written,
        "malformed_packets": malformed_cnt,
        "expert_warnings_or_errors": expert_cnt,
        "dissected_protocols": ["eth", "vlan (0x8100)", "ptp (0x88F7)", "ecpri (0xAEFE)", "oran_fh_cus (ST0/ST1/Ext11/ST3 + UNC16/BFP14/BFP9/MuLaw8/AI-FH4)"],
        "frame_summaries": summary_lines,
    }


def audit_pillar3_ocudu_srsran_and_live_zu3() -> dict[str, Any]:
    cli_wsl = "/tmp/srsran_interop_build/ocudu_srsran_odu_interop_cli"
    ocudu_head = run_wsl_bash("git -C /tmp/srsran_interop_build/ocudu rev-parse --short HEAD").strip()

    xsa_path = STAGE4_EXP / "ai_oru_7p2x_zu3.xsa"
    bit_path = STAGE4_EXP / "ai_oru_7p2x_zu3.bit"
    assert xsa_path.exists() and bit_path.exists(), f"Missing v2.1.0 AUP-ZU3 bitstream/XSA at {STAGE4_EXP}"

    work_dir = Path(tempfile.mkdtemp(prefix="ocudu_srsran_zu3_interop_"))
    try:
        with zipfile.ZipFile(xsa_path, "r") as zf:
            psu_c = [n for n in zf.namelist() if n.endswith("psu_init.tcl")][0]
            zf.extract(psu_c, work_dir)
            psu_tcl = work_dir / psu_c

        elf_p = build_wg4_conf_server_elf(work_dir)
        batch = SiliconBatchBuilder(work_dir)
        batch.add_reg_write("rst_pm", 0x00, 0x02)
        batch.add_reg_write("lead_on", 0x38, 250)

        cases: list[dict[str, Any]] = []
        for bwm in (20, 40, 100):
            nprb = CARRIER_PRBS_30KHZ[bwm]
            for cname in ("UNC16", "BFP14", "BFP9"):
                dl_pcap = work_dir / f"ocudu_dl_{bwm}m_{cname.lower()}.pcap"
                dl_csv  = work_dir / f"ocudu_dl_{bwm}m_{cname.lower()}.csv"
                run_wsl_bash(f"'{cli_wsl}' --encode-dl '{to_wsl_path(dl_pcap)}' '{to_wsl_path(dl_csv)}' {bwm} {cname}")

                # Verify OCUDU-emitted DL frames pass Wireshark tshark with 0 malformed packets
                m_cnt = int(run_wsl_bash(
                    f"tshark -2 -r '{to_wsl_path(dl_pcap)}' -o oran_fh_cus.oran.ud_comp_hdr_down:TRUE -Y _ws.malformed | wc -l"
                ).strip())
                assert m_cnt == 0, f"tshark flagged OCUDU DL PCAP for {bwm} MHz {cname}"

                dl_pkts = read_pcap_frames(dl_pcap)
                ref_arr = np.loadtxt(dl_csv, delimiter=",")
                ref_grid = (ref_arr[:, 0] + 1j * ref_arr[:, 1]).reshape(nprb, 12)

                # Software Low-PHY check
                eng = ORANWG4RealTimeORUEngine(bw_mhz=bwm)
                sw_dl = eng.dl_reassemble_and_ofdm_modulate(cplane_frame=dl_pkts[0], uplane_frames=dl_pkts[1:])
                sw_dl_evm = compute_evm_pct(ref_grid, sw_dl["reconstructed_grid"])

                # Queue unmodified OCUDU DL packets directly onto Live Physical `AUP-ZU3` (`XCZU3EG` + `xfft:9.1` 4096-IFFT)!
                batch.add_reg_write(f"cfg_dl_{bwm}_{cname}", 0x24, mplane_cfg0_word(prbs=nprb, bypass_dpd=1))
                jid_dl = batch.add_stream_pkts(f"dl_{bwm}_{cname}", dl_pkts, capture_s2mm=True)

                # Also queue Live `AUP-ZU3` `xfft:9.1` 4096-FFT UL demodulation of the exact time-domain OFDM symbol!
                td_4096 = sw_dl["time_domain_cp_ofdm"][-FFT_SIZE_UNIFIED:]
                cp_ul = build_wg4_cplane_frame(
                    section_type=1, data_direction_ul=True, frame_id=1, subframe_id=0,
                    slot_id=3, start_symbol_id=2, num_prbc=nprb,
                )
                ul_td_pkt = build_ul_lowphy_wire_capture(td_4096, slot_id=3, symbol_id=2, eaxc_id=1)
                jid_ul = batch.add_stream_pkts(f"ul_{bwm}_{cname}", [cp_ul, ul_td_pkt], capture_s2mm=True)

                cases.append({
                    "bw_mhz": bwm,
                    "num_prbs": nprb,
                    "codec": cname,
                    "dl_pcap": dl_pcap,
                    "dl_pkts_count": len(dl_pkts),
                    "ref_grid": ref_grid,
                    "sw_dl_evm_pct": round(sw_dl_evm, 4),
                    "jid_dl": jid_dl,
                    "jid_ul": jid_ul,
                    "cp_ul": cp_ul,
                })

        # Execute ALL 9 (3 BW x 3 Codec) DL + UL OCUDU <-> Live `AUP-ZU3` Silicon Transactions over JTAG!
        full_tcl = [
            "connect",
            "after 1000",
            'targets -set -nocase -filter {name =~ "*PSU*"}',
            "catch {rst -system}",
            "after 600",
            'targets -set -nocase -filter {name =~ "*PSU*"}',
            "catch {stop}",
            f'fpga -f "{bit_path.as_posix()}"',
            f'source "{psu_tcl.as_posix()}"',
            "psu_init",
            "after 100",
            "psu_ps_pl_isolation_removal",
            "after 100",
            "psu_ps_pl_reset_config",
            "after 150",
            'targets -set -nocase -filter {name =~ "*PSU*"}',
            "mwr -force 0xFFFC6000 0",
            'targets -set -nocase -filter {name =~ "*A53*#0"}',
            "rst -processor -clear-registers",
            "after 80",
            f'dow "{elf_p.as_posix()}"',
            "con",
            'targets -set -nocase -filter {name =~ "*PSU*"}',
            "set boot_try 0",
            "while {[expr {[lindex [mrd -force -value 0xFFFC6000 1] 0] != 0x600DC040}] && $boot_try < 150} { after 20; incr boot_try }",
            *batch.tcl_cmds,
            "disconnect",
            "exit",
        ]
        tcl_p = work_dir / "run_ocudu_zu3.tcl"
        tcl_p.write_text("\n".join(full_tcl) + "\n", encoding="utf-8")
        proc = subprocess.run([str(XSDB_BAT), str(tcl_p)], capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"XSDB Live Silicon OCUDU Interop Failed:\n{proc.stdout}\n{proc.stderr}")

        jres = parse_job_results(batch)
        codec_obj = ORAN7p2xFronthaulCodec()
        matrix_rows: list[dict[str, Any]] = []
        golden_interop_frames: list[bytes] = []

        for c in cases:
            bwm = c["bw_mhz"]
            nprb = c["num_prbs"]
            cname = c["codec"]
            n_sc = nprb * 12
            half = n_sc // 2
            bins = np.arange(-half, n_sc - half) % FFT_SIZE_UNIFIED

            # 1. Evaluate Live `AUP-ZU3` `xfft:9.1` 4096-IFFT DL Output from Unmodified OCUDU Packets
            dl_hw_res = jres[c["jid_dl"]]
            dl_regs = dl_hw_res["regs"]
            assert dl_regs[0] == 0x06077202, f"Unexpected PL signature: {dl_regs[0]:#x}"
            dropped_hi = (dl_regs[9] >> 16) & 0xFFFF
            assert dropped_hi == 0, f"AUP-ZU3 PL dropped {dropped_hi} OCUDU packets!"

            spec_from_zu3_dl = np.fft.fft(dl_hw_res["iq_4096"]) / np.sqrt(FFT_SIZE_UNIFIED)
            zu3_dl_grid = spec_from_zu3_dl[bins].reshape(nprb, 12)
            zu3_dl_evm = compute_evm_pct(c["ref_grid"], zu3_dl_grid)

            # 2. Extract Live `AUP-ZU3` `xfft:9.1` 4096-FFT UL Bins -> Packetize MTU-1500 U-Plane -> Decode in Unmodified OCUDU C++!
            ul_hw_res = jres[c["jid_ul"]]
            # `xfft:9.1` unitary 1/64 (`0x555`) outputs complex subcarriers scaled by 1.0 in Q2.13
            zu3_ul_fft_bins = ul_hw_res["iq_4096"]
            zu3_ul_grid = zu3_ul_fft_bins[bins].reshape(nprb, 12)

            ul_pkts = segment_uplane_mtu_frames(
                prb_grid=zu3_ul_grid,
                active_prb_indices=np.arange(nprb, dtype=np.int32),
                codec_name=cname,
                codec_obj=codec_obj,
                data_direction_ul=True,
                frame_id=1,
                slot_id=0,
                symbol_id=1,
                l2_mtu_bytes=1500,
            )
            ul_pcap = work_dir / f"zu3_to_ocudu_ul_{bwm}m_{cname.lower()}.pcap"
            ul_dec_csv = work_dir / f"ocudu_decoded_ul_{bwm}m_{cname.lower()}.csv"
            write_ethernet_pcap(ul_pcap, ul_pkts)

            # Verify UL packets with Wireshark tshark AND unmodified OCUDU `uplane_message_decoder`!
            m_ul_cnt = int(run_wsl_bash(
                f"tshark -2 -r '{to_wsl_path(ul_pcap)}' -o oran_fh_cus.oran.ud_comp_hdr_up:TRUE -Y _ws.malformed | wc -l"
            ).strip())
            assert m_ul_cnt == 0, f"tshark flagged UL PCAP for {bwm} MHz {cname}"

            run_wsl_bash(f"'{cli_wsl}' --decode-ul '{to_wsl_path(ul_pcap)}' '{to_wsl_path(ul_dec_csv)}' {bwm}")
            dec_arr = np.loadtxt(ul_dec_csv, delimiter=",")
            ocudu_ul_grid = (dec_arr[:, 0] + 1j * dec_arr[:, 1]).reshape(nprb, 12)
            zu3_to_ocudu_ul_evm = compute_evm_pct(c["ref_grid"], ocudu_ul_grid)

            max_allowed = 0.55 if cname == "BFP9" else 0.15
            assert zu3_dl_evm < max_allowed and zu3_to_ocudu_ul_evm < max_allowed, (
                f"EVM exceeded limit for {bwm} MHz {cname}: DL={zu3_dl_evm:.4f}%, UL={zu3_to_ocudu_ul_evm:.4f}%"
            )

            if bwm == 100 and cname == "BFP9":
                golden_interop_frames = read_pcap_frames(c["dl_pcap"]) + ul_pkts

            row = {
                "bw_mhz": bwm,
                "num_prbs": nprb,
                "subcarriers": n_sc,
                "codec": cname,
                "ocudu_dl_frames": c["dl_pkts_count"],
                "zu3_ul_frames": len(ul_pkts),
                "sw_dl_evm_pct": c["sw_dl_evm_pct"],
                "live_zu3_silicon_dl_evm_pct": round(zu3_dl_evm, 4),
                "live_zu3_to_ocudu_ul_evm_pct": round(zu3_to_ocudu_ul_evm, 4),
                "fpga_dropped_packets": 0,
                "tshark_malformed_packets": 0,
                "status": "PASS",
            }
            matrix_rows.append(row)
            print(
                f"  [PASS] {bwm:3d} MHz ({nprb:3d} PRBs) {cname:5s} | "
                f"OCUDU->ZU3 DL EVM={zu3_dl_evm:.3f}% ({c['dl_pkts_count']} pkts) | "
                f"ZU3->OCUDU UL EVM={zu3_to_ocudu_ul_evm:.3f}% ({len(ul_pkts)} pkts)",
                flush=True,
            )

        interop_pcap = STAGE4_EXP / "ocudu_srsran_100mhz_bfp9_dl_ul_interop.pcap"
        write_ethernet_pcap(interop_pcap, golden_interop_frames)
        print(f"[INTEROP 3/3 PASS] 9/9 Bidirectional OCUDU (srsRAN Project {ocudu_head}) <-> Live AUP-ZU3 XCZU3EG Silicon Vectors Passed!")
        return {
            "upstream_odu_stack": "Linux Foundation OCUDU (srsRAN Project) lib/ofh",
            "upstream_git_commit": ocudu_head,
            "upstream_version": "26.12.0",
            "hardware_target": "Real Digital AUP-ZU3 (XCZU3EG-2SFVC784E @ 150.0 MHz, PL_SIG=0x06077202)",
            "saved_interop_pcap": interop_pcap.name,
            "saved_interop_pcap_frames": len(golden_interop_frames),
            "total_bidirectional_cases": len(matrix_rows),
            "passed_cases": len(matrix_rows),
            "results": matrix_rows,
        }
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def main() -> None:
    p1 = audit_pillar1_pyang_and_rfc6241()
    p2 = audit_pillar2_wireshark_tshark()
    p3 = audit_pillar3_ocudu_srsran_and_live_zu3()

    summary = {
        "release": "v2.1.0",
        "overall_status": "ALL_3_PILLARS_PASSED",
        "pillar1_ietf_pyang_and_rfc6241_netconf": p1,
        "pillar2_wireshark_tshark_4plane_dissector": p2,
        "pillar3_ocudu_srsran_and_live_aup_zu3_silicon": p3,
    }
    out_json = STAGE4_EXP / "third_party_interop_summary.json"
    out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"[INTEROP-V2.1-COMPLETE] Saved reproducible summary -> {out_json}")


if __name__ == "__main__":
    main()
