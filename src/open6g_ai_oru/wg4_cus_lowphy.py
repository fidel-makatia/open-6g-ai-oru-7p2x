# SPDX-FileCopyrightText: Copyright (c) 2026 Fidel Makatia
# SPDX-License-Identifier: Apache-2.0
"""
O-RAN WG4 CUS-Plane & Low-PHY (`O-RAN.WG4.CUS.0-R004-v17.01` & `O-RAN.WG4.CONF.0-R004-v11.00`):
  - Full Wire-Format IEEE 802.3 + IEEE 802.1Q VLAN (`0x8100`) + eCPRI v2.0 (`EtherType 0xAEFE`) Frames
  - C-Plane (`msgType = 0x02`) Section Types `0` (Idle/Guard), `1` (DL/UL Data), `3` (NR PRACH),
    PLUS `Section Extension Type 11` (Category-B Per-PRB Flexible Beamforming Weights!)
  - U-Plane (`msgType = 0x00`) Multi-Codec (`UNC16`, `BFP14`, `BFP9`, `MuLaw8`, `4-Bit AI-FH4`) with
    Standard `1500 B` Ethernet MTU Multi-Fragment Segmentation & Reassembly (`20 / 40 / 100 MHz`)
  - Partial-PRB Zero-Fill, `rb=1` Interleaved Resource-Block Allocation, & Late/Absent-Symbol TX Mute
  - Delay-Management (`DLM`) Early / On-Time / Late Window Classifier (`T2a` & `Ta3`) + PM Counters
  - Unified `4096-Point` Low-PHY OFDM (`QPSK` .. `1024-QAM` + Normal CP) & `ST3 PRACH` Zadoff-Chu Detector
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .fronthaul import ORAN7p2xFronthaulCodec, UD_COMP_AIFH4, UD_COMP_BFP, UD_COMP_NONE

ETHERTYPE_VLAN  = 0x8100
ETHERTYPE_ECPRI = 0xAEFE

ECPRI_MSG_UPLANE  = 0x00
ECPRI_MSG_CPLANE  = 0x02
ECPRI_MSG_OWDELAY = 0x05

UD_COMP_MULAW = 0x3  # O-RAN.WG4.CUS.0 Table 8.3.3.13-2: 0x3 = u-law compression (1B compBitWidth|compShift + IQ)

CARRIER_PRBS_30KHZ: dict[int, int] = {20: 51, 40: 106, 100: 273}
FFT_SIZE_UNIFIED = 4096
CP_LEN_NORMAL    = 288   # 288 @ 122.88 MS/s (2.34 us normal CP; 352 on symbol 0/7)


@dataclass
class DelayWindowProfile:
    """O-RAN WG4 `o-ran-delay-management` Reception & Transmission Windows (microseconds)."""

    t2a_min_up_us: float = 70.0
    t2a_max_up_us: float = 390.0
    t2a_min_cp_dl_us: float = 200.0
    t2a_max_cp_dl_us: float = 556.0
    t2a_min_cp_ul_us: float = 180.0
    t2a_max_cp_ul_us: float = 522.0
    ta3_min_us: float = 40.0
    ta3_max_us: float = 450.0


def wrap_l2_vlan_ecpri_frame(
    *,
    ecpri_msg_type: int,
    ecpri_payload: bytes,
    eaxc_id: int = 0x0001,
    seq_id: int = 0,
    e_bit: int = 1,
    sub_seq_id: int = 0,
    vlan_id: int = 5,
    pad_to_128b: bool = True,
) -> bytes:
    """Wrap an O-RAN CUS payload inside a standard IEEE 802.3 + 802.1Q VLAN (`0x8100`) + eCPRI (`0xAEFE`) frame."""
    dst_mac = bytes.fromhex("000A35067200")
    src_mac = bytes.fromhex("001B21AA5501")
    vlan_tci = (7 << 13) | (vlan_id & 0x0FFF)
    l2_hdr = dst_mac + src_mac + struct.pack("!HHH", ETHERTYPE_VLAN, vlan_tci, ETHERTYPE_ECPRI)

    seq_word = ((seq_id & 0xFF) << 8) | ((e_bit & 0x1) << 7) | (sub_seq_id & 0x7F)
    # eCPRI v2.0 §3.2.3.1: protocol revision = 1 (0x10), payloadSize includes 4B Rtcid/Pcid + Seqid!
    ecpri_hdr = struct.pack("!BBHHH", 0x10, ecpri_msg_type & 0xFF, len(ecpri_payload) + 4, eaxc_id & 0xFFFF, seq_word)
    raw = l2_hdr + ecpri_hdr + ecpri_payload
    if not pad_to_128b:
        return raw if len(raw) >= 60 else raw + (b"\x00" * (60 - len(raw)))
    target_len = max(64, ((len(raw) + 15) // 16) * 16)
    return raw + (b"\x00" * (target_len - len(raw)))


def unwrap_l2_vlan_ecpri_frame(frame: bytes) -> dict[str, Any]:
    """Parse a wire-format IEEE 802.3 + optional 802.1Q VLAN + eCPRI frame."""
    eth0 = struct.unpack("!H", frame[12:14])[0]
    if eth0 == ETHERTYPE_VLAN:
        tci, ethertype = struct.unpack("!HH", frame[14:18])
        vlan_id = tci & 0x0FFF
        off = 18
    else:
        ethertype = eth0
        vlan_id = 0
        off = 14
    assert ethertype == ETHERTYPE_ECPRI, f"Expected eCPRI EtherType 0xAEFE, got {ethertype:#x}"
    rev, msg_type, plen, eaxc_id, seq_w = struct.unpack("!BBHHH", frame[off : off + 8])
    cus_len = max(0, plen - 4) if (off + 4 + plen) <= len(frame) else plen
    payload = frame[off + 8 : off + 8 + cus_len]
    return {
        "vlan_id": vlan_id,
        "ecpri_rev": rev,
        "msg_type": msg_type,
        "payload_size": plen,
        "eaxc_id": eaxc_id,
        "seq_id": (seq_w >> 8) & 0xFF,
        "e_bit": (seq_w >> 7) & 0x1,
        "sub_seq_id": seq_w & 0x7F,
        "payload": payload,
    }


def build_wg4_cplane_frame(
    *,
    section_type: int,
    data_direction_ul: bool,
    frame_id: int,
    subframe_id: int,
    slot_id: int,
    start_symbol_id: int,
    section_id: int = 1,
    rb_interleaved: int = 0,
    start_prbc: int = 0,
    num_prbc: int = 273,
    num_symbol: int = 1,
    beam_id: int = 1,
    iq_width: int = 9,
    comp_meth: int = UD_COMP_BFP,
    time_offset_samples: int = 0,
    cp_length_samples: int = CP_LEN_NORMAL,
    fft_scs_code: int = 0xC1,       # FFT=4096 (0xC), SCS=30 kHz (0x1)
    prach_freq_offset_half_scs: int = 0,
    catb_ext11_weights: np.ndarray | None = None,
    eaxc_id: int = 0x0001,
    seq_id: int = 0,
) -> bytes:
    """Build O-RAN WG4 C-Plane Section Type `0` (Idle), `1` (DL/UL + optional Cat-B ExtType=11), or `3` (NR PRACH)."""
    # O-RAN.WG4.CUS.0 §7.5.2.1: dataDirection = 0 for Uplink, 1 for Downlink!
    dir_ver = ((0 if data_direction_ul else 1) << 7) | (0x1 << 4)
    sub_slot = ((subframe_id & 0xF) << 4) | ((slot_id >> 2) & 0xF)
    slot_sym = ((slot_id & 0x3) << 6) | (start_symbol_id & 0x3F)
    ud_comp_hdr = (((iq_width & 0xF) << 4) | (comp_meth & 0xF)) & 0xFF
    nprb_field = 0 if num_prbc >= 256 else (num_prbc & 0xFF)  # O-RAN WG4: numPrbc=0 denotes all (>255) PRBs!

    if section_type == 0:
        # O-RAN.WG4.CUS.0 Table 7.4.2-1 Section Type 0: Exact 12-byte Radio App Header + 8-byte ST0 entry
        hdr = struct.pack(
            "!BBBBBBHBHB",
            dir_ver, frame_id & 0xFF, sub_slot, slot_sym, 1, 0,
            time_offset_samples & 0xFFFF,
            fft_scs_code & 0xFF,
            cp_length_samples & 0xFFFF,
            0,
        )
        w0 = ((section_id & 0xFFF) << 12) | ((rb_interleaved & 0x1) << 11) | (start_prbc & 0x3FF)
        sec = struct.pack("!BBBBHH", (w0 >> 16) & 0xFF, (w0 >> 8) & 0xFF, w0 & 0xFF, nprb_field, (0xFFF << 4) | (num_symbol & 0xF), 0)
        body = hdr + sec

    elif section_type == 1:
        hdr = struct.pack("!BBBBBBBB", dir_ver, frame_id & 0xFF, sub_slot, slot_sym, 1, 1, ud_comp_hdr, 0)
        ef = 1 if catb_ext11_weights is not None else 0
        w0 = ((section_id & 0xFFF) << 12) | ((rb_interleaved & 0x1) << 11) | (start_prbc & 0x3FF)
        sec = struct.pack("!BBBBHH", (w0 >> 16) & 0xFF, (w0 >> 8) & 0xFF, w0 & 0xFF, nprb_field,
                          (0xFFF << 4) | (num_symbol & 0xF), ((ef & 0x1) << 15) | (beam_id & 0x7FFF))
        ext_bytes = b""
        if catb_ext11_weights is not None:
            # O-RAN.WG4.CUS.0 Table 7.7.11.1-1 Section Extension Type 11 (16-bit extLen in 32-bit words, 1 bundle):
            #   byte 0: ef(0) | extType=11 (0x0B)
            #   bytes 1..2: extLen (uint16, 32-bit words)
            #   byte 3: disableBFWs(0) | RAD(0) | reserved(0)
            #   byte 4: numBundPrb (= num_prbc when <= 255, else 0 for full-band single bundle)
            #   byte 5: bfwCompHdr (0x00 = 16-bit uncompressed Q2.13 I/Q -> no bfwCompParam byte)
            #   bytes 6..7: reserved(1b) | bund_beamId(15b)
            #   bytes 8..8+4*K-1: K * (bfwI_s16, bfwQ_s16)
            bfw = np.asarray(catb_ext11_weights, dtype=np.complex128).reshape(-1)
            bfw_i = np.clip(np.round(bfw.real * 8192.0), -32768, 32767).astype(">i2")
            bfw_q = np.clip(np.round(bfw.imag * 8192.0), -32768, 32767).astype(">i2")
            iq_raw = b"".join(struct.pack("!hh", int(ir), int(iq)) for ir, iq in zip(bfw_i, bfw_q))
            bund_prb = nprb_field
            raw_len = 8 + len(iq_raw)
            pad_n = (-raw_len) % 4
            ext_words = (raw_len + pad_n) // 4
            ext_hdr = struct.pack("!BHBBBH", 0x0B, ext_words & 0xFFFF, 0x00, bund_prb, 0x00, beam_id & 0x7FFF)
            ext_bytes = ext_hdr + iq_raw + (b"\x00" * pad_n)
        body = hdr + sec + ext_bytes

    elif section_type == 3:
        # O-RAN.WG4.CUS.0 Table 7.4.5-1 Section Type 3 (PRACH): Exact 12-byte Radio App Header + 12-byte ST3 Entry
        hdr = struct.pack(
            "!BBBBBBHBHB",
            dir_ver, frame_id & 0xFF, sub_slot, slot_sym, 1, 3,
            time_offset_samples & 0xFFFF,
            fft_scs_code & 0xFF,
            cp_length_samples & 0xFFFF,
            ud_comp_hdr,
        )
        w0 = ((section_id & 0xFFF) << 12) | ((rb_interleaved & 0x1) << 11) | (start_prbc & 0x3FF)
        fo24 = prach_freq_offset_half_scs & 0xFFFFFF
        sec = struct.pack(
            "!BBBBHHBBBB",
            (w0 >> 16) & 0xFF, (w0 >> 8) & 0xFF, w0 & 0xFF, nprb_field,
            (0xFFF << 4) | (num_symbol & 0xF), beam_id & 0x7FFF,
            (fo24 >> 16) & 0xFF, (fo24 >> 8) & 0xFF, fo24 & 0xFF, 0,
        )
        body = hdr + sec
    else:
        raise ValueError(f"Unsupported O-RAN C-Plane sectionType={section_type}")

    return wrap_l2_vlan_ecpri_frame(ecpri_msg_type=ECPRI_MSG_CPLANE, ecpri_payload=body, eaxc_id=eaxc_id, seq_id=seq_id)


def parse_wg4_cplane_frame(frame: bytes, carrier_max_prbs: int = 273) -> dict[str, Any]:
    """Decode wire-format O-RAN WG4 C-Plane Section Types `0`, `1` (+ `ExtType=11`), & `3` (PRACH)."""
    info = unwrap_l2_vlan_ecpri_frame(frame)
    assert info["msg_type"] == ECPRI_MSG_CPLANE
    p = info["payload"]
    ul = not bool((p[0] >> 7) & 0x1)
    frame_id = p[1]
    subframe_id = (p[2] >> 4) & 0xF
    slot_id = ((p[2] & 0xF) << 2) | ((p[3] >> 6) & 0x3)
    start_sym = p[3] & 0x3F
    nsec = p[4]
    sec_type = p[5]

    ext11_weights = None
    prach_freq_off = 0
    if sec_type == 1:
        ud_comp = p[6]
        s_off = 8
    elif sec_type == 3:
        ud_comp = p[11]
        s_off = 12
    else:
        ud_comp = 0
        s_off = 12

    w0 = (p[s_off] << 16) | (p[s_off + 1] << 8) | p[s_off + 2]
    section_id = (w0 >> 12) & 0xFFF
    rb_interleaved = (w0 >> 11) & 0x1
    start_prbc = w0 & 0x3FF
    nprb_raw = p[s_off + 3]
    num_prbc = carrier_max_prbs if nprb_raw == 0 else nprb_raw
    re_numsym = struct.unpack("!H", p[s_off + 4 : s_off + 6])[0]
    ef_beam = struct.unpack("!H", p[s_off + 6 : s_off + 8])[0]
    ef = (ef_beam >> 15) & 0x1
    beam_id = ef_beam & 0x7FFF

    if sec_type == 1 and ef == 1 and len(p) >= s_off + 16:
        ext_t = p[s_off + 8] & 0x7F
        ext_words = struct.unpack("!H", p[s_off + 9 : s_off + 11])[0]
        n_port = max(0, ext_words - 2)
        if ext_t == 11 and n_port > 0:
            ws = []
            pos = s_off + 16
            for _ in range(n_port):
                if pos + 4 <= len(p):
                    wi, wq = struct.unpack("!hh", p[pos : pos + 4])
                    ws.append((wi + 1j * wq) / 8192.0)
                pos += 4
            ext11_weights = np.array(ws, dtype=np.complex128)
    elif sec_type == 3 and len(p) >= s_off + 12:
        raw24 = (p[s_off + 8] << 16) | (p[s_off + 9] << 8) | p[s_off + 10]
        prach_freq_off = raw24 - 0x1000000 if (raw24 & 0x800000) else raw24

    return {
        **info,
        "data_direction_ul": ul,
        "frame_id": frame_id,
        "subframe_id": subframe_id,
        "slot_id": slot_id,
        "start_symbol_id": start_sym,
        "num_sections": nsec,
        "section_type": sec_type,
        "iq_width": 16 if ((ud_comp >> 4) & 0xF) == 0 else ((ud_comp >> 4) & 0xF),
        "comp_meth": ud_comp & 0xF,
        "section_id": section_id,
        "rb_interleaved": rb_interleaved,
        "start_prbc": start_prbc,
        "num_prbc": num_prbc,
        "num_symbol": re_numsym & 0xF,
        "beam_id": beam_id,
        "ext11_weights": ext11_weights,
        "prach_freq_offset_half_scs": prach_freq_off,
    }


def _pack_prb_bytes(prb_iq: np.ndarray, codec_name: str, codec_obj: ORAN7p2xFronthaulCodec) -> tuple[bytes, int, int]:
    """Encode `[N_prb, 12]` complex PRBs into wire-format O-RAN WG4 U-Plane PRB bytes."""
    cm = codec_name.upper()
    n_prb = prb_iq.shape[0]
    if cm == "UNC16":
        re16 = np.clip(np.round(prb_iq.real * 8192.0), -32768, 32767).astype(">i2")
        im16 = np.clip(np.round(prb_iq.imag * 8192.0), -32768, 32767).astype(">i2")
        inter = np.empty((n_prb, 24), dtype=">i2")
        inter[:, 0::2] = re16
        inter[:, 1::2] = im16
        return inter.tobytes(), 0, UD_COMP_NONE  # iqWidth=0 in udCompHdr denotes 16-bit!

    if cm in ("BFP14", "BFP9"):
        iq_w = 14 if cm == "BFP14" else 9
        _, exps, mant = codec_obj.compress_decompress_bfp(prb_iq, iq_width=iq_w)
        comp_m = UD_COMP_BFP
    elif cm in ("AI-FH4", "AIFH4"):
        iq_w = 4
        _, exps, mant = codec_obj.compress_decompress_ai_fh4(prb_iq)
        comp_m = UD_COMP_AIFH4
    elif cm == "MULAW8":
        iq_w = 8
        mx = np.maximum(np.max(np.abs(prb_iq.real), axis=1), np.max(np.abs(prb_iq.imag), axis=1))
        sh = np.clip(np.ceil(np.log2(np.maximum(mx, 1e-4) + 1e-9)).astype(np.int32) + 2, 0, 15).astype(np.uint8)
        sc = (2.0 ** (sh.astype(np.float64) - 2.0))[:, None]
        u_r = np.clip(prb_iq.real / sc, -1.0, 1.0)
        u_i = np.clip(prb_iq.imag / sc, -1.0, 1.0)
        mu = 255.0
        c_r = np.sign(u_r) * np.log1p(mu * np.abs(u_r)) / np.log1p(mu)
        c_i = np.sign(u_i) * np.log1p(mu * np.abs(u_i)) / np.log1p(mu)
        qr = np.clip(np.round(c_r * 127.0), -128, 127).astype(np.int32)
        qi = np.clip(np.round(c_i * 127.0), -128, 127).astype(np.int32)
        # O-RAN.WG4.CUS.0 Annex A.3 Table A.3-1: udCompParam = compBitWidth[7:4] (8) | compShift[3:0]
        exps = ((8 << 4) | (sh & 0x0F)).astype(np.uint8)
        mant = np.stack([qr, qi], axis=-1)
        comp_m = UD_COMP_MULAW
    else:
        raise ValueError(f"Unsupported U-Plane codec: {codec_name}")

    mask = (1 << iq_w) - 1
    out = bytearray()
    for p in range(n_prb):
        out.append(int(exps[p]) & 0xFF)
        acc = 0
        nbits = 0
        for r_i in range(12):
            for c_i in range(2):
                acc = (acc << iq_w) | (int(mant[p, r_i, c_i]) & mask)
                nbits += iq_w
                while nbits >= 8:
                    nbits -= 8
                    out.append((acc >> nbits) & 0xFF)
    return bytes(out), iq_w, comp_m


def _unpack_prb_bytes(raw: bytes, n_prb: int, iq_w_hdr: int, comp_m: int, codec_obj: ORAN7p2xFronthaulCodec) -> np.ndarray:
    """Decode wire-format O-RAN WG4 U-Plane PRB bytes back into `[N_prb, 12]` complex floats."""
    if comp_m == UD_COMP_NONE:
        arr = np.frombuffer(raw[: n_prb * 48], dtype=">i2").reshape(n_prb, 24).astype(np.float64) / 8192.0
        return arr[:, 0::2] + 1j * arr[:, 1::2]

    iq_w = 16 if iq_w_hdr == 0 else iq_w_hdr
    bytes_per_prb = 1 + (24 * iq_w) // 8
    sign_bit = 1 << (iq_w - 1)
    mask = (1 << iq_w) - 1
    exps = np.zeros(n_prb, dtype=np.uint8)
    mant = np.zeros((n_prb, 12, 2), dtype=np.int32)

    for p in range(n_prb):
        sl = raw[p * bytes_per_prb : (p + 1) * bytes_per_prb]
        exps[p] = sl[0]
        acc = 0
        nbits = 0
        b_idx = 1
        for r_i in range(12):
            for c_i in range(2):
                while nbits < iq_w:
                    acc = (acc << 8) | sl[b_idx]
                    b_idx += 1
                    nbits += 8
                nbits -= iq_w
                uval = (acc >> nbits) & mask
                mant[p, r_i, c_i] = (uval - (1 << iq_w)) if (uval & sign_bit) else uval

    if comp_m == UD_COMP_BFP:
        sh = exps[:, None].astype(np.int32)
        rec = ((mant[:, :, 0] << sh) + 1j * (mant[:, :, 1] << sh)) / 8192.0
        return rec
    if comp_m == UD_COMP_AIFH4:
        mu = float(max(codec_obj.comp_alpha, 0.05))
        scale_rec = (2.0 ** ((exps.astype(np.float64) / 24.0) - 7.5))[:, None]
        dr = np.clip((mant[:, :, 0].astype(np.float64) + 0.5) / 7.5, -0.999, 0.999)
        di = np.clip((mant[:, :, 1].astype(np.float64) + 0.5) / 7.5, -0.999, 0.999)
        ir = dr / np.maximum(1.0 + mu - mu * np.abs(dr), 1e-6)
        ii = di / np.maximum(1.0 + mu - mu * np.abs(di), 1e-6)
        return (ir + 1j * ii) * scale_rec
    if comp_m == UD_COMP_MULAW:
        mu = 255.0
        sh_low = (exps & 0x0F).astype(np.float64)
        sc = (2.0 ** (sh_low - 2.0))[:, None]
        cr = mant[:, :, 0].astype(np.float64) / 127.0
        ci = mant[:, :, 1].astype(np.float64) / 127.0
        ur = np.sign(cr) * (np.expm1(np.abs(cr) * np.log1p(mu)) / mu)
        ui = np.sign(ci) * (np.expm1(np.abs(ci) * np.log1p(mu)) / mu)
        return (ur + 1j * ui) * sc
    raise ValueError(f"Unsupported compMeth={comp_m}")


def segment_uplane_mtu_frames(
    *,
    prb_grid: np.ndarray,
    active_prb_indices: np.ndarray,
    codec_name: str,
    codec_obj: ORAN7p2xFronthaulCodec,
    data_direction_ul: bool,
    frame_id: int = 0,
    subframe_id: int = 0,
    slot_id: int = 0,
    symbol_id: int = 0,
    section_id: int = 1,
    rb_interleaved: int = 0,
    eaxc_id: int = 0x0001,
    seq_start: int = 0,
    l2_mtu_bytes: int = 1500,
) -> list[bytes]:
    """Segment an OFDM symbol into MTU-bounded (`1500 B` default or `9000 B` jumbo) wire-format eCPRI U-Plane frames."""
    idx_arr = np.asarray(active_prb_indices, dtype=np.int32).reshape(-1)
    sel_prbs = prb_grid[idx_arr]  # [N_sel, 12]
    cm = codec_name.upper()
    bytes_per_prb = {"UNC16": 48, "BFP14": 43, "BFP9": 28, "MULAW8": 25, "AI-FH4": 13}[cm]
    # L2(18) + eCPRI(8) + RadioApp(4) + SecHdr(8) = 38 B overhead -> remaining payload budget inside l2_mtu_bytes
    max_prbs_pkt = max(1, (l2_mtu_bytes - 48) // bytes_per_prb)

    frames: list[bytes] = []
    n_sel = len(idx_arr)
    sub_seq = 0
    for s0 in range(0, n_sel, max_prbs_pkt):
        s1 = min(s0 + max_prbs_pkt, n_sel)
        e_bit = 1 if s1 == n_sel else 0
        chunk = sel_prbs[s0:s1]
        start_prbu = int(idx_arr[s0])
        n_prbu = s1 - s0

        prb_raw, iq_w_hdr, comp_m = _pack_prb_bytes(chunk, cm, codec_obj)
        dir_ver = ((0 if data_direction_ul else 1) << 7) | (0x1 << 4)
        sub_slot = ((subframe_id & 0xF) << 4) | ((slot_id >> 2) & 0xF)
        slot_sym = ((slot_id & 0x3) << 6) | (symbol_id & 0x3F)
        ud_comp_hdr = (((iq_w_hdr & 0xF) << 4) | (comp_m & 0xF)) & 0xFF

        app_hdr = struct.pack("!BBBB", dir_ver, frame_id & 0xFF, sub_slot, slot_sym)
        w0 = ((section_id & 0xFFF) << 12) | ((rb_interleaved & 0x1) << 11) | (start_prbu & 0x3FF)
        nprb_field = 0 if n_prbu >= 256 else (n_prbu & 0xFF)
        sec_hdr = struct.pack("!BBBBBB", (w0 >> 16) & 0xFF, (w0 >> 8) & 0xFF, w0 & 0xFF, nprb_field, ud_comp_hdr, 0)

        frames.append(
            wrap_l2_vlan_ecpri_frame(
                ecpri_msg_type=ECPRI_MSG_UPLANE,
                ecpri_payload=app_hdr + sec_hdr + prb_raw,
                eaxc_id=eaxc_id,
                seq_id=(seq_start + len(frames)) & 0xFF,
                e_bit=e_bit,
                sub_seq_id=sub_seq,
                pad_to_128b=True,
            )
        )
        sub_seq += 1
    return frames


@dataclass
class ORANWG4RealTimeORUEngine:
    """Standards-Compliant O-RAN WG4 Low-PHY (`4096-pt` OFDM + `ST3 PRACH`) & C/U-Plane DLM Termination Engine."""

    bw_mhz: int = 100
    scs_khz: int = 30
    delay_profile: DelayWindowProfile = field(default_factory=DelayWindowProfile)
    codec: ORAN7p2xFronthaulCodec = field(default_factory=ORAN7p2xFronthaulCodec)
    tx_array_active: bool = True
    pm_counters: dict[str, int] = field(default_factory=lambda: {
        "rx_total": 0, "rx_on_time": 0, "rx_early": 0, "rx_late": 0,
        "tx_total": 0, "cplane_grants": 0, "seq_gaps": 0, "muted_late_symbols": 0,
    })

    @property
    def num_prbs(self) -> int:
        return CARRIER_PRBS_30KHZ[self.bw_mhz]

    def classify_arrival_window(self, *, is_cplane: bool, is_ul: bool, lead_or_delay_us: float) -> str:
        dp = self.delay_profile
        self.pm_counters["rx_total"] += 1
        if is_cplane:
            lo, hi = (dp.t2a_min_cp_ul_us, dp.t2a_max_cp_ul_us) if is_ul else (dp.t2a_min_cp_dl_us, dp.t2a_max_cp_dl_us)
        else:
            lo, hi = (dp.ta3_min_us, dp.ta3_max_us) if is_ul else (dp.t2a_min_up_us, dp.t2a_max_up_us)
        if lead_or_delay_us < lo:
            self.pm_counters["rx_late"] += 1
            return "LATE"
        if lead_or_delay_us > hi:
            self.pm_counters["rx_early"] += 1
            return "EARLY"
        self.pm_counters["rx_on_time"] += 1
        return "ON_TIME"

    def dl_reassemble_and_ofdm_modulate(
        self,
        *,
        cplane_frame: bytes,
        uplane_frames: list[bytes],
        cplane_lead_us: float = 310.0,
        uplane_last_frag_lead_us: float = 110.0,
        freq_offset_subcarriers: int = 0,
    ) -> dict[str, Any]:
        """Execute C-Plane Grant Parse -> DLM Check -> Partial-PRB Zero-Fill -> 4096-IFFT + CP + TDD Safety Gate."""
        cp_info = parse_wg4_cplane_frame(cplane_frame, carrier_max_prbs=self.num_prbs)
        cp_win = self.classify_arrival_window(is_cplane=True, is_ul=False, lead_or_delay_us=cplane_lead_us)
        if cp_win == "ON_TIME":
            self.pm_counters["cplane_grants"] += 1

        # Zero-filled full carrier resource grid (automatically zero-fills unwritten partial PRBs!)
        full_grid = np.zeros((self.num_prbs, 12), dtype=np.complex128)
        if not self.tx_array_active or cp_info["section_type"] == 0 or cp_win != "ON_TIME" or len(uplane_frames) == 0:
            self.pm_counters["muted_late_symbols"] += 1
            return {
                "muted": True,
                "cplane_window": cp_win,
                "uplane_window": "ABSENT" if len(uplane_frames) == 0 else "SKIPPED",
                "time_domain_cp_ofdm": np.zeros(FFT_SIZE_UNIFIED + CP_LEN_NORMAL, dtype=np.complex128),
                "reconstructed_grid": full_grid,
            }

        up_win = "ON_TIME"
        for uf in uplane_frames:
            w_st = self.classify_arrival_window(is_cplane=False, is_ul=False, lead_or_delay_us=uplane_last_frag_lead_us)
            if w_st != "ON_TIME":
                up_win = w_st
            u_info = unwrap_l2_vlan_ecpri_frame(uf)
            up = u_info["payload"]
            w0 = (up[4] << 16) | (up[5] << 8) | up[6]
            rb_int = (w0 >> 11) & 0x1
            start_prb = w0 & 0x3FF
            n_raw = up[7]
            n_prb = self.num_prbs if n_raw == 0 else n_raw
            ud_comp = up[8]
            rec_prbs = _unpack_prb_bytes(up[10:], n_prb, (ud_comp >> 4) & 0xF, ud_comp & 0xF, self.codec)
            step = 2 if rb_int == 1 else 1
            for k in range(n_prb):
                dst_p = start_prb + k * step
                if 0 <= dst_p < self.num_prbs:
                    full_grid[dst_p] = rec_prbs[k]

        if up_win != "ON_TIME":
            # O-RAN WG4 hardware TX safety: mute symbol when any fragment misses T2a_min_up or exceeds T2a_max_up!
            self.pm_counters["muted_late_symbols"] += 1
            return {
                "muted": True,
                "cplane_window": cp_win,
                "uplane_window": up_win,
                "time_domain_cp_ofdm": np.zeros(FFT_SIZE_UNIFIED + CP_LEN_NORMAL, dtype=np.complex128),
                "reconstructed_grid": np.zeros_like(full_grid),
            }

        # Apply Category-B Section Extension Type 11 beamforming weight if present
        if cp_info["ext11_weights"] is not None:
            full_grid = full_grid * cp_info["ext11_weights"][0]

        # Unified 4096-point DC-centered IFFT + Normal Cyclic Prefix
        n_sc = self.num_prbs * 12
        spec = np.zeros(FFT_SIZE_UNIFIED, dtype=np.complex128)
        flat_sc = full_grid.reshape(-1)
        half = n_sc // 2
        bins = (np.arange(-half, n_sc - half) + freq_offset_subcarriers) % FFT_SIZE_UNIFIED
        spec[bins] = flat_sc
        td = np.fft.ifft(spec) * np.sqrt(FFT_SIZE_UNIFIED)
        cp_ofdm = np.concatenate([td[-CP_LEN_NORMAL:], td])
        self.pm_counters["tx_total"] += len(uplane_frames)
        return {
            "muted": False,
            "cplane_window": cp_win,
            "uplane_window": up_win,
            "time_domain_cp_ofdm": cp_ofdm,
            "reconstructed_grid": full_grid,
        }

    def ul_ofdm_demodulate_and_packetize(
        self,
        *,
        rx_cp_ofdm: np.ndarray,
        cplane_frame: bytes,
        codec_name: str = "BFP9",
        freq_offset_subcarriers: int = 0,
        l2_mtu_bytes: int = 1500,
    ) -> dict[str, Any]:
        """Execute UL CP Removal -> 4096-FFT -> PRB Gather (`rb=0` or `rb=1`) -> Codec -> MTU-1500 Packetizer."""
        cp_info = parse_wg4_cplane_frame(cplane_frame, carrier_max_prbs=self.num_prbs)
        td = np.asarray(rx_cp_ofdm, dtype=np.complex128)[CP_LEN_NORMAL : CP_LEN_NORMAL + FFT_SIZE_UNIFIED]
        spec = np.fft.fft(td) / np.sqrt(FFT_SIZE_UNIFIED)

        n_sc = self.num_prbs * 12
        half = n_sc // 2
        bins = (np.arange(-half, n_sc - half) + freq_offset_subcarriers) % FFT_SIZE_UNIFIED
        full_grid = spec[bins].reshape(self.num_prbs, 12)

        step = 2 if cp_info["rb_interleaved"] == 1 else 1
        act_idx = np.array([cp_info["start_prbc"] + k * step for k in range(cp_info["num_prbc"]) if (cp_info["start_prbc"] + k * step) < self.num_prbs], dtype=np.int32)
        pkts = segment_uplane_mtu_frames(
            prb_grid=full_grid,
            active_prb_indices=act_idx,
            codec_name=codec_name,
            codec_obj=self.codec,
            data_direction_ul=True,
            rb_interleaved=cp_info["rb_interleaved"],
            l2_mtu_bytes=l2_mtu_bytes,
        )
        return {"uplane_packets": pkts, "demod_grid": full_grid, "active_prb_indices": act_idx}

    def prach_st3_generate_and_detect(
        self,
        *,
        preamble_index: int = 17,
        start_prb: int = 0,
        snr_db: float = 18.0,
        timing_delay_samples: int = 6,
        seed: int = 32581,
    ) -> dict[str, Any]:
        """Execute O-RAN WG4 Section Type 3 (`3.2.5.8.1`) NR `139`-Length Short-PRACH Generation & First-Try Detection."""
        n_zc = 139
        u_root = 29  # 3GPP TS 38.211 §6.3.3.1 Short-PRACH Zadoff-Chu root
        n = np.arange(n_zc, dtype=np.float64)
        xu_td = np.exp(-1j * np.pi * u_root * n * (n + 1.0) / n_zc)
        xu_fd = np.fft.fft(xu_td) / np.sqrt(n_zc)
        # 64 cyclic-shift zones across 4096-sample PRACH observation window (zone width = 64 samples; 0 <= TA < 64)
        zone_width = FFT_SIZE_UNIFIED // 64  # 64 samples per preamble cyclic-shift zone

        n_sc = self.num_prbs * 12
        half = n_sc // 2
        sc_start = start_prb * 12
        signed_bins = np.arange(-half, n_sc - half, dtype=np.float64)[sc_start : sc_start + n_zc]
        bins = signed_bins.astype(np.int64) % FFT_SIZE_UNIFIED

        # Preamble v applies cyclic shift (v * zone_width) samples in the 4096-sample PRACH symbol
        total_shift = (preamble_index * zone_width) + int(timing_delay_samples)
        spec = np.zeros(FFT_SIZE_UNIFIED, dtype=np.complex128)
        spec[bins] = xu_fd
        td = np.roll(np.fft.ifft(spec) * np.sqrt(FFT_SIZE_UNIFIED), total_shift)

        rng = np.random.default_rng(seed + start_prb + preamble_index)
        # Unitary 4096-FFT: time-domain std == per-subcarrier frequency-domain std!
        n_std = np.sqrt(1.0 * (10.0 ** (-snr_db / 10.0)) / 2.0)
        rx_td = td + n_std * (rng.standard_normal(FFT_SIZE_UNIFIED) + 1j * rng.standard_normal(FFT_SIZE_UNIFIED))

        # Section Type 3 C-Plane Grant + Hardware-Matched 4096-FFT PRACH Subband Extractor
        freq_off_half_scs = int((-half + sc_start) * 2)
        cp_st3 = build_wg4_cplane_frame(
            section_type=3, data_direction_ul=True, frame_id=1, subframe_id=2, slot_id=1, start_symbol_id=0,
            start_prbc=start_prb, num_prbc=12, prach_freq_offset_half_scs=freq_off_half_scs,
        )
        st3_parsed = parse_wg4_cplane_frame(cp_st3, carrier_max_prbs=self.num_prbs)
        sc0_parsed = (st3_parsed["prach_freq_offset_half_scs"] // 2) + half
        rx_signed = np.arange(-half, n_sc - half, dtype=np.float64)[sc0_parsed : sc0_parsed + n_zc]
        rx_bins = rx_signed.astype(np.int64) % FFT_SIZE_UNIFIED

        rx_spec = np.fft.fft(rx_td) / np.sqrt(FFT_SIZE_UNIFIED)
        y_prach = rx_spec[rx_bins]

        # Zero-padded 4096-point Zadoff-Chu matched-filter PDP -> decodes Preamble Zone (0..63) + Intra-Zone TA (0..63)!
        mf_spec = np.zeros(FFT_SIZE_UNIFIED, dtype=np.complex128)
        mf_spec[rx_bins] = y_prach * np.conj(xu_fd)
        pdp = np.abs(np.fft.ifft(mf_spec))
        pk_lag = int(np.argmax(pdp))
        best_p = (pk_lag // zone_width) % 64
        best_ta = pk_lag % zone_width

        # De-rotate total_shift phase slope & compute 3GPP TS 38.104 PRACH EVM (%)
        y_al = y_prach * np.exp(1j * 2.0 * np.pi * pk_lag * rx_signed / FFT_SIZE_UNIFIED)
        g_hat = np.vdot(xu_fd, y_al) / np.vdot(xu_fd, xu_fd)
        best_evm = float(np.linalg.norm(y_al - g_hat * xu_fd) / np.linalg.norm(g_hat * xu_fd) * 100.0)

        return {
            "detected_preamble": best_p,
            "expected_preamble": preamble_index,
            "detected_ta_samples": best_ta,
            "detected_ok": bool(best_p == preamble_index and best_ta == timing_delay_samples),
            "prach_evm_pct": round(best_evm, 3),
            "cplane_st3_bytes": len(cp_st3),
        }


def write_ethernet_pcap(pcap_path: Any, frames: list[bytes], *, base_epoch_s: int = 1700000000, step_us: int = 50) -> int:
    """Export wire-format IEEE 802.3 Ethernet frames into a standard libpcap (`LINKTYPE_ETHERNET = 1`) capture."""
    with open(pcap_path, "wb") as fp:
        fp.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
        for idx, pkt in enumerate(frames):
            tot_us = idx * step_us
            ts_sec = base_epoch_s + (tot_us // 1_000_000)
            ts_usec = tot_us % 1_000_000
            fp.write(struct.pack("<IIII", ts_sec, ts_usec, len(pkt), len(pkt)))
            fp.write(pkt)
    return len(frames)
