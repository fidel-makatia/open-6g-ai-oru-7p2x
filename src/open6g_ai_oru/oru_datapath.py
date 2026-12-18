# SPDX-FileCopyrightText: Copyright (c) 2026 Fidel Makatia
# SPDX-License-Identifier: Apache-2.0
"""Bit-exact Q2.13 Bidirectional (DL + UL) O-RAN Split-7.2x AI-O-RU Hardware Datapath (`AI_ORU_7P2X_DUT`)."""

from __future__ import annotations

import zlib
from dataclasses import dataclass
from typing import Any

import numpy as np

Q13_ONE = 8192
Q13_MIN = -32768
Q13_MAX = 32767

DVR24_LINEAR_TAPS: tuple[int, ...] = (0, 1, 2, 3, 5, 8, 12, 16)          # 8 taps
DVR24_CONJ_THRESH_Q13: tuple[int, ...] = (512, 2048)                     # 2 taps (0.0625, 0.250)
DVR24_ALIGNED_TAPS: tuple[int, ...] = (0, 1, 3, 7)                       # 4 lags x 3 thresholds = 12 taps
DVR24_ALIGNED_THRESH_Q13: tuple[int, ...] = (512, 1792, 3840)            # (0.0625, 0.21875, 0.46875)
DVR24_CROSS_PAIRS: tuple[tuple[int, int, int], ...] = ((0, 1, 512), (1, 0, 512))  # 2 taps -> Total = 24 taps!


def sat16(val: np.ndarray | int) -> np.ndarray | int:
    if isinstance(val, np.ndarray):
        return np.clip(val, Q13_MIN, Q13_MAX).astype(np.int16)
    v = int(val)
    return Q13_MAX if v > Q13_MAX else (Q13_MIN if v < Q13_MIN else v)


def quantize_q213(values: np.ndarray) -> tuple[np.ndarray, np.ndarray] | np.ndarray:
    arr = np.asarray(values)
    if np.iscomplexobj(arr):
        re = np.clip(np.round(arr.real * Q13_ONE), Q13_MIN, Q13_MAX).astype(np.int16)
        im = np.clip(np.round(arr.imag * Q13_ONE), Q13_MIN, Q13_MAX).astype(np.int16)
        return re, im
    return np.clip(np.round(arr * Q13_ONE), Q13_MIN, Q13_MAX).astype(np.int16)


def crc32_int16_le(words_s16: np.ndarray) -> int:
    arr = np.ascontiguousarray(words_s16, dtype="<i2")
    return int(zlib.crc32(arr.tobytes()) & 0xFFFFFFFF)


def build_dvr24_basis_float(x: np.ndarray) -> np.ndarray:
    """Floating-point 24-tap Widely-Linear DVR basis `[N, 24]` for closed-form ILA / MMSE identification."""
    sig = np.asarray(x, dtype=np.complex128).reshape(-1)
    r2 = sig.real ** 2 + sig.imag ** 2

    def _dly(arr: np.ndarray, m: int) -> np.ndarray:
        if m == 0:
            return arr
        out = np.zeros_like(arr)
        out[m:] = arr[:-m]
        return out

    xd = {m: _dly(sig, m) for m in range(17)}
    ed = {m: _dly(r2, m) for m in range(17)}
    x0c = np.conj(xd[0])

    cols: list[np.ndarray] = []
    for m in DVR24_LINEAR_TAPS:
        cols.append(xd[m])
    for th_q in DVR24_CONJ_THRESH_Q13:
        cols.append(np.maximum(ed[0] - (th_q / 8192.0), 0.0) * x0c)
    for m in DVR24_ALIGNED_TAPS:
        for th_q in DVR24_ALIGNED_THRESH_Q13:
            cols.append(np.maximum(ed[m] - (th_q / 8192.0), 0.0) * xd[m])
    for mx, me, th_q in DVR24_CROSS_PAIRS:
        cols.append(np.maximum(ed[me] - (th_q / 8192.0), 0.0) * xd[mx])
    assert len(cols) == 24
    return np.column_stack(cols)


@dataclass
class ORUConfigHeader:
    """8-Beat (`64 x int16`) Runtime O-RAN Split-7.2x C-Plane / M-Plane Hardware Configuration Header."""

    dir_mode: int = 0             # 0 = DL Split-7.2x TX, 1 = UL Split-7.2x RX
    fh_mode: int = 0              # 0 = O-RAN WG4 BFP9,   1 = 4-Bit Learned AI-FH4
    fh_exp_shift: int = 5         # 0..11 shared block exponent shift (`BFP9` ~ 5, `AI-FH4` ~ 10)
    cfr_tau_q13: int = 4506       # 0.55 in Q2.13 (Soft-CFR / UL Compander threshold)
    cfr_alpha_q13: int = 2785     # 0.34 in Q2.13 (Soft-CFR / UL Compander slope)
    pre_gain_q13: int = 8192      # 1.00 in Q2.13
    beam_weight: complex = 1.0 + 0.0j
    iq_conj_weight: complex = 0.0 + 0.0j
    decomp_c3_q13: int = 0
    decomp_th_q13: int = 1475
    section_id: int = 1
    beam_id: int = 0
    slot_id: int = 0
    dvr24_weights: np.ndarray | None = None

    def to_int16_words(self) -> np.ndarray:
        words = np.zeros(64, dtype=np.int16)
        words[0] = np.int16(self.dir_mode)
        words[1] = np.int16(self.fh_mode)
        words[2] = np.int16(np.clip(self.fh_exp_shift, 0, 12))
        words[3] = np.int16(sat16(self.cfr_tau_q13))
        words[4] = np.int16(sat16(self.cfr_alpha_q13))
        words[5] = np.int16(sat16(self.pre_gain_q13))
        bre, bim = quantize_q213(np.array([self.beam_weight], dtype=np.complex128))
        ire, iim = quantize_q213(np.array([self.iq_conj_weight], dtype=np.complex128))
        words[6] = bre[0]
        words[7] = bim[0]
        words[8] = ire[0]
        words[9] = iim[0]
        words[10] = np.int16(sat16(self.decomp_c3_q13))
        words[11] = np.int16(sat16(self.decomp_th_q13))
        words[12] = np.int16(0)
        words[13] = np.int16(self.section_id & 0x7FFF)
        words[14] = np.int16(self.beam_id & 0x7FFF)
        words[15] = np.int16(self.slot_id & 0x7FFF)

        if self.dvr24_weights is None:
            w = np.zeros(24, dtype=np.complex128)
            w[0] = 1.0 + 0.0j
        else:
            w = np.asarray(self.dvr24_weights, dtype=np.complex128).reshape(24)
        wre, wim = quantize_q213(w)
        for k in range(24):
            words[16 + 2 * k] = wre[k]
            words[16 + 2 * k + 1] = wim[k]
        return words


def sim_ai_oru_7p2x_q213_bit_exact(
    xr_s16: np.ndarray,
    xi_s16: np.ndarray,
    cfg_words_s16: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """100% Bit-Exact Signed Q2.13 Reference for Simulink HDL Coder & Live AUP-ZU3 `AI_ORU_7P2X_DUT`."""
    xr = np.asarray(xr_s16, dtype=np.int64).reshape(-1)
    xi = np.asarray(xi_s16, dtype=np.int64).reshape(-1)
    cfg = np.asarray(cfg_words_s16, dtype=np.int64).reshape(64)

    dir_mode      = int(cfg[0])
    fh_mode       = int(cfg[1])
    fh_exp_shift  = int(np.clip(cfg[2], 0, 12))
    cfr_tau       = int(cfg[3])
    cfr_alpha     = int(cfg[4])
    pre_gain      = int(cfg[5])
    beam_re       = int(cfg[6])
    beam_im       = int(cfg[7])
    iq_re         = int(cfg[8])
    iq_im         = int(cfg[9])
    decomp_c3     = int(cfg[10])
    decomp_th     = int(cfg[11])

    w_re = np.array([int(cfg[16 + 2 * k]) for k in range(24)], dtype=np.int64)
    w_im = np.array([int(cfg[16 + 2 * k + 1]) for k in range(24)], dtype=np.int64)

    # Step A: Pre-Gain + DL AI-FH4 Decompanding
    g_re = np.clip((xr * pre_gain) >> 13, Q13_MIN, Q13_MAX)
    g_im = np.clip((xi * pre_gain) >> 13, Q13_MIN, Q13_MAX)
    r2_g = np.clip((g_re * g_re + g_im * g_im) >> 13, 0, Q13_MAX)

    if dir_mode == 0 and fh_mode == 1:
        ex_d = np.maximum(r2_g - decomp_th, 0)
        exp_fac = np.clip(Q13_ONE + ((ex_d * decomp_c3) >> 13), Q13_MIN, Q13_MAX)
    else:
        exp_fac = np.full_like(g_re, Q13_ONE)

    d_re = np.clip((g_re * exp_fac) >> 13, Q13_MIN, Q13_MAX)
    d_im = np.clip((g_im * exp_fac) >> 13, Q13_MIN, Q13_MAX)

    # Step B: C-Plane BeamID Steering + Widely-Linear Conjugate I/Q Pre-Whitener
    b_re = np.clip(((d_re * beam_re - d_im * beam_im) + (d_re * iq_re + d_im * iq_im)) >> 13, Q13_MIN, Q13_MAX)
    b_im = np.clip(((d_re * beam_im + d_im * beam_re) + (d_re * iq_im - d_im * iq_re)) >> 13, Q13_MIN, Q13_MAX)

    # Step C: Learned Peak-Cancellation Soft-CFR (DL) / Learned AI-FH4 Dynamic-Range Compander (UL)
    r2_b = np.clip((b_re * b_re + b_im * b_im) >> 13, 0, Q13_MAX)
    ex_c = np.maximum(r2_b - cfr_tau, 0)
    att_c = np.clip(Q13_ONE - ((ex_c * cfr_alpha) >> 13), 2867, Q13_ONE)
    c_re = np.clip((b_re * att_c) >> 13, Q13_MIN, Q13_MAX)
    c_im = np.clip((b_im * att_c) >> 13, Q13_MIN, Q13_MAX)

    # Step D: 24-Tap Widely-Linear DVR-DPD (DL) / Multi-Tap Subband & Memory Whitener (UL)
    env = np.clip((c_re * c_re + c_im * c_im) >> 13, 0, Q13_MAX)

    def _dly(arr: np.ndarray, m: int) -> np.ndarray:
        if m == 0:
            return arr.copy()
        out = np.zeros_like(arr)
        out[m:] = arr[:-m]
        return out

    def _mul13(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        return np.clip((a * b) >> 13, Q13_MIN, Q13_MAX)

    crd = {m: _dly(c_re, m) for m in range(17)}
    cid = {m: _dly(c_im, m) for m in range(17)}
    evd = {m: _dly(env, m) for m in range(17)}
    ci0_neg = np.clip(-cid[0], Q13_MIN, Q13_MAX)

    re_cols: list[np.ndarray] = []
    im_cols: list[np.ndarray] = []
    for m in DVR24_LINEAR_TAPS:
        re_cols.append(crd[m])
        im_cols.append(cid[m])
    for th_q in DVR24_CONJ_THRESH_Q13:
        hk = np.maximum(evd[0] - th_q, 0)
        re_cols.append(_mul13(hk, crd[0]))
        im_cols.append(_mul13(hk, ci0_neg))
    for m in DVR24_ALIGNED_TAPS:
        for th_q in DVR24_ALIGNED_THRESH_Q13:
            hk = np.maximum(evd[m] - th_q, 0)
            re_cols.append(_mul13(hk, crd[m]))
            im_cols.append(_mul13(hk, cid[m]))
    for mx, me, th_q in DVR24_CROSS_PAIRS:
        hk = np.maximum(evd[me] - th_q, 0)
        re_cols.append(_mul13(hk, crd[mx]))
        im_cols.append(_mul13(hk, cid[mx]))

    phi_re = np.column_stack(re_cols)
    phi_im = np.column_stack(im_cols)

    fir_re = np.clip((phi_re * w_re[None, :] - phi_im * w_im[None, :]).sum(axis=1) >> 13, Q13_MIN, Q13_MAX)
    fir_im = np.clip((phi_re * w_im[None, :] + phi_im * w_re[None, :]).sum(axis=1) >> 13, Q13_MIN, Q13_MAX)

    # Step E: Direct Q2.13 DAC Output (DL) vs. O-RAN Split-7.2x BFP9 / AI-FH4 Quantizer (UL)
    if dir_mode == 0:
        out_re = fir_re
        out_im = fir_im
    else:
        bias = (1 << (fh_exp_shift - 1)) if fh_exp_shift > 0 else 0
        q_lo, q_hi = (-256, 255) if fh_mode == 0 else (-8, 7)
        q_re = np.clip((fir_re + bias) >> fh_exp_shift, q_lo, q_hi)
        q_im = np.clip((fir_im + bias) >> fh_exp_shift, q_lo, q_hi)
        out_re = np.clip(q_re << fh_exp_shift, Q13_MIN, Q13_MAX)
        out_im = np.clip(q_im << fh_exp_shift, Q13_MIN, Q13_MAX)

    return out_re.astype(np.int16), out_im.astype(np.int16)


def pack_oru_7p2x_dma_transaction(
    cfg: ORUConfigHeader,
    x_complex: np.ndarray,
) -> dict[str, Any]:
    """Pack an 8-beat C/M-Plane header + 1,024-beat (`4,096` complex samples) Split-7.2x DMA transaction."""
    sig = np.asarray(x_complex, dtype=np.complex128).reshape(-1)
    assert len(sig) == 4096, f"Expected 4096 complex samples, got {len(sig)}"

    cfg_words = cfg.to_int16_words()
    xr_s16, xi_s16 = quantize_q213(sig)

    tx_beats = np.zeros((1032, 8), dtype=np.int16)
    tx_beats[:8] = cfg_words.reshape(8, 8)
    for b in range(1024):
        for c in range(4):
            s = 4 * b + c
            tx_beats[8 + b, 2 * c] = xr_s16[s]
            tx_beats[8 + b, 2 * c + 1] = xi_s16[s]

    yr_s16, yi_s16 = sim_ai_oru_7p2x_q213_bit_exact(xr_s16, xi_s16, cfg_words)
    rx_beats = np.zeros((1024, 8), dtype=np.int16)
    for b in range(1024):
        for c in range(4):
            s = 4 * b + c
            rx_beats[b, 2 * c] = yr_s16[s]
            rx_beats[b, 2 * c + 1] = yi_s16[s]

    crc = crc32_int16_le(rx_beats.reshape(-1))
    y_float = (yr_s16.astype(np.float64) + 1j * yi_s16.astype(np.float64)) / float(Q13_ONE)
    return {
        "cfg_words_s16": cfg_words,
        "tx_beats_s16": tx_beats,
        "golden_rx_beats_s16": rx_beats,
        "xr_s16": xr_s16,
        "xi_s16": xi_s16,
        "yr_s16": yr_s16,
        "yi_s16": yi_s16,
        "y_complex_q213": y_float,
        "crc32_u32": crc,
        "crc32_hex": f"0x{crc:08X}",
    }
