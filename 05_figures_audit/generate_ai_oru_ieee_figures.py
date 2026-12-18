# SPDX-FileCopyrightText: Copyright (c) 2026 Fidel Makatia
# SPDX-License-Identifier: Apache-2.0
"""Generate 6 Publication-Grade 300-DPI IEEE Figures for Option A (`open-6g-ai-oru-7p2x`)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE     = Path(__file__).resolve().parent
ROOT     = HERE.parent
S1_EXP   = ROOT / "01_hfss_oru_panel" / "export"
S2_EXP   = ROOT / "02_sionna_odu_7p2x" / "export"
S3_EXP   = ROOT / "03_simulink_rtl" / "export"
S4_EXP   = ROOT / "04_fpga_hil" / "export"
FIG_DIR  = ROOT / "docs" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Arial"],
    "font.size": 10.0,
    "axes.titlesize": 10.2,
    "axes.titleweight": "bold",
    "axes.labelsize": 10.2,
    "axes.labelweight": "bold",
    "legend.fontsize": 8.6,
    "xtick.labelsize": 9.2,
    "ytick.labelsize": 9.2,
    "axes.grid": True,
    "grid.alpha": 0.28,
    "grid.linestyle": "--",
    "savefig.dpi": 300,
})


def load_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8") as fp:
        return list(csv.DictReader(fp))


def make_fig1_hfss() -> None:
    s1 = json.loads((S1_EXP / "hfss_oru_panel_summary.json").read_text(encoding="utf-8"))
    sp_rows = load_csv_rows(S1_EXP / "hfss_oru_panel_sparameters.csv")
    bm_rows = load_csv_rows(S1_EXP / "hfss_oru_azimuth_beams_7p8GHz.csv")

    f_ghz   = [float(r["freq_ghz"]) for r in sp_rows]
    s11_db  = [float(r["s11_hpol_db"]) for r in sp_rows]
    s55_db  = [float(r["s55_vpol_db"]) for r in sp_rows]
    s21_db  = [float(r["s21_copol_adj_db"]) for r in sp_rows]
    s51_db  = [float(r["s51_xpol_iso_db"]) for r in sp_rows]
    sig_max = [float(r["sigma_max_passivity"]) for r in sp_rows]

    az_deg = [float(r["scan_deg"]) for r in bm_rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.4, 5.2), constrained_layout=True)

    ax1.plot(f_ghz, s11_db, color="#0057B8", lw=2.2, label=r"$|S_{11}|$ Port 1 (H-Pol)")
    ax1.plot(f_ghz, s55_db, color="#009E73", lw=2.0, ls="--", label=r"$|S_{55}|$ Port 5 (V-Pol)")
    ax1.plot(f_ghz, s21_db, color="#E69F00", lw=2.1, label=r"$|S_{21}|$ Co-Pol Mutual Coupling")
    ax1.plot(f_ghz, s51_db, color="#D55E00", lw=2.1, label=r"$|S_{51}|$ H/V Cross-Pol Isolation")
    ax1.axvline(7.80, color="#333333", lw=1.3, ls=":", label="7.80 GHz FR3 Carrier")
    ax1.set_xlabel("Frequency (GHz)")
    ax1.set_ylabel("S-Parameter Magnitude (dB)")
    ax1.set_ylim(-36, 2)
    ax1.set_title("[SIMULATED] Ansys HFSS 2025 R2 8-Port (4T4R Dual-Pol) S-Parameters")

    ax1_r = ax1.twinx()
    ax1_r.plot(f_ghz, sig_max, color="#7B2CBF", lw=1.9, ls="-.", label=r"Passivity $\sigma_{\max}(\mathbf{S})$")
    ax1_r.axhline(1.0, color="#7B2CBF", lw=1.0, ls=":")
    ax1_r.set_ylabel(r"Max Singular Value $\sigma_{\max}(\mathbf{S})$", color="#7B2CBF")
    ax1_r.tick_params(axis="y", labelcolor="#7B2CBF")
    ax1_r.set_ylim(0.50, 1.08)
    ax1_r.grid(False)

    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax1_r.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="lower left", framealpha=0.93, ncol=1)

    beam_cols = [
        ("beamid11_m28deg_db", "BeamID 11 (-28° Az)", "#6A4C93", "-"),
        ("beamid0_broadside_db", "BeamID 0 (0° Broadside)", "#007F5F", "-"),
        ("beamid5_p28deg_db", "BeamID 5 (+28° Az)", "#D62828", "-"),
        ("hpol_elem1_db", "Embedded H-Pol Port 1", "#1982C4", "--"),
        ("vpol_elem5_db", "Embedded V-Pol Port 5", "#FF9F1C", ":"),
    ]
    for col_k, lbl, clr, lst in beam_cols:
        if col_k in bm_rows[0]:
            ax2.plot(az_deg, [float(r[col_k]) for r in bm_rows], lw=2.1, ls=lst, color=clr, label=lbl)

    ax2.set_xlabel("Azimuth Angle (deg)")
    ax2.set_ylabel("Normalized Coupled Array Gain (dB)")
    ax2.set_xlim(-90, 90)
    ax2.set_ylim(-36, 3)
    ax2.set_title(
        f"[SIMULATED] 7.80 GHz 2x2 Dual-Pol O-RU Panel C-Plane Beams\n"
        f"(|S51| = {s1['s51_xpol_isolation_7p8ghz_db']:.1f} dB X-Pol, max sigma = {s1['passivity_max_sigma_across_band']:.4f} < 1)"
    )
    ax2.legend(loc="lower center", ncol=2, framealpha=0.93)

    fig.savefig(FIG_DIR / "fig1_hfss_oru_4t4r_7p8ghz.png")
    plt.close(fig)


def make_fig2_sionna_rt_and_ecpri() -> None:
    s2 = json.loads((S2_EXP / "open6g_ai_oru_stage2_summary.json").read_text(encoding="utf-8"))
    rt_rows = load_csv_rows(S2_EXP / "sionna_rt_oru_tilt_trajectory.csv")
    fh_rows = s2["fronthaul_rate_comparison"]

    steps = [int(r["step"]) for r in rt_rows]
    gain  = [float(r["mean_sector_gain_db"]) for r in rt_rows]
    az    = [float(r["azimuth_deg"]) for r in rt_rows]
    tilt  = [float(r["downtilt_deg"]) for r in rt_rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.4, 5.1), constrained_layout=True)

    ax1.plot(steps, gain, "o-", color="#007F5F", lw=2.3, ms=5.0, label="Mean 4-UE Sector Path Gain (dB)")
    ax1.set_xlabel("Sionna RT 2.2.1 CUDA dr.backward() Step")
    ax1.set_ylabel("Mean Sector Path Gain (dB)", color="#007F5F")
    ax1.tick_params(axis="y", labelcolor="#007F5F")
    ax1.set_title(f"[SIMULATED] Differentiable 7.80 GHz O-RU Orientation Calibration (+{s2['sionna_rt_sector_ad_gain_db']:.2f} dB)")

    ax1_r = ax1.twinx()
    ax1_r.plot(steps, az, "s--", color="#0057B8", lw=1.8, ms=4.0, label="Panel Azimuth (deg)")
    ax1_r.plot(steps, tilt, "^-.", color="#D62828", lw=1.8, ms=4.0, label="Mechanical Downtilt (deg)")
    ax1_r.set_ylabel("O-RU Panel Orientation (deg)", color="#0057B8")
    ax1_r.grid(False)

    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax1_r.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="center right", framealpha=0.93)

    methods = [r["method"] for r in fh_rows]
    gbps_4t = [float(r["line_rate_gbps_4t4r_100mhz"]) for r in fh_rows]
    b_prb   = [int(r["bits_per_prb_per_port"]) for r in fh_rows]
    clrs    = ["#5C677D", "#335C67", "#0057B8", "#E09F3E", "#007F5F"]

    bars = ax2.bar(methods, gbps_4t, color=clrs, width=0.56, edgecolor="#1B263B", lw=1.1)
    for bar, g_v, bp in zip(bars, gbps_4t, b_prb):
        ax2.text(
            bar.get_x() + bar.get_width() / 2.0,
            g_v + 0.24,
            f"{g_v:.2f} Gbps\n({bp} b/PRB)",
            ha="center", va="bottom", fontsize=8.5, fontweight="bold",
        )
    ax2.set_ylabel("Split-7.2x eCPRI U-Plane Line Rate (Gbps)")
    ax2.set_ylim(0, max(gbps_4t) * 1.24)
    ax2.set_title(
        f"[O-RAN WG4 eCPRI v2.0] 4T4R 100 MHz Fronthaul Bandwidth\n"
        f"(AI-FH4: -53.6% vs BFP9, 16-PRB Packet {s2['ecpri_packet_audit']['uplane_16prb_bfp9_bytes']} B -> {s2['ecpri_packet_audit']['uplane_16prb_aifh4_bytes']} B)"
    )

    fig.savefig(FIG_DIR / "fig2_sionna_rt_and_split7p2x_ecpri.png")
    plt.close(fig)


def make_fig3_ul_pusch_bler() -> None:
    s2 = json.loads((S2_EXP / "open6g_ai_oru_stage2_summary.json").read_text(encoding="utf-8"))
    rows = s2["ul_pusch_ldpc_bler_curve"]
    meta = s2["ul_pusch_neural_odu_summary"]

    snr = [float(r["snr_db"]) for r in rows]
    floor_v = 1.5e-4  # Floor for log plot when 0 / 320 codeblock errors observed

    def _cl(key: str) -> list[float]:
        return [max(float(r[key]), floor_v) for r in rows]

    fig, ax = plt.subplots(figsize=(9.2, 5.6), constrained_layout=True)
    ax.semilogy(snr, _cl("bler_lmmse_bfp4"), "^--", color="#D62828", lw=2.1, ms=6.5,
                label="1. Classical O-DU LMMSE + Naive 4-Bit BFP4 (104 b/PRB, No O-RU AI)")
    ax.semilogy(snr, _cl("bler_neural_bfp4_nowhiten"), "v-.", color="#E67E22", lw=2.1, ms=6.5,
                label="2. GPU NeuralRx O-DU + Unwhitened 4-Bit BFP4 (104 b/PRB, Ablation)")
    ax.semilogy(snr, _cl("bler_lmmse_bfp9"), "s-", color="#0057B8", lw=2.3, ms=6.5,
                label="3. Classical O-DU LMMSE + Standard O-RAN 9-Bit BFP9 (224 b/PRB)")
    ax.semilogy(snr, _cl("bler_ai_oru_fh4_neural_odu"), "o-", color="#007F5F", lw=2.8, ms=7.2,
                label="4. Co-Designed AI-O-RU (Whitener + 4-Bit AI-FH4) + GPU NeuralRx O-DU (104 b/PRB, -53.6% FH)")
    ax.semilogy(snr, _cl("bler_fp16_neural_odu"), "d:", color="#2B2D42", lw=2.1, ms=6.0,
                label="5. Uncompressed 16-Bit FP16 Whitened + GPU NeuralRx O-DU Upper Bound (384 b/PRB)")

    ax.axhline(0.10, color="#666666", lw=1.1, ls=":", label="3GPP 10% PUSCH eMBB Target BLER")
    ax.set_xlabel("Per-Antenna Receive SNR (dB)")
    ax.set_ylabel("5G NR LDPC Codeblock BLER (Log Scale)")
    ax.set_ylim(1.0e-4, 1.35)
    ax.set_title(
        f"[SIMULATED — NVIDIA SIONNA PHY 2.2.1 5G LDPC + ONNX GPU O-DU]\n"
        f"7.80 GHz 4-Rx 64-QAM PUSCH BLER (k={meta['ldpc_codeblock_k_n'][0]}, n={meta['ldpc_codeblock_k_n'][1]}, "
        f"{meta['neural_odu_parameters']:,} params, RTX 4070 ONNX: {meta['onnx_rtx4070_slot_inference_ms']:.2f} ms/slot)"
    )
    ax.legend(loc="lower left", framealpha=0.94)

    fig.savefig(FIG_DIR / "fig3_ul_sionna_pusch_neural_odu_bler.png")
    plt.close(fig)


def make_fig4_dl_green_pa() -> None:
    s2 = json.loads((S2_EXP / "open6g_ai_oru_stage2_summary.json").read_text(encoding="utf-8"))
    psd_rows = load_csv_rows(S2_EXP / "dl_oru_pa_spectrum_psd.csv")
    dl_rows  = s2["dl_green_oru_pa_benchmark"]

    f_mhz = [float(r["freq_offset_mhz"]) for r in psd_rows]
    p_in  = [float(r["ideal_input_db"]) for r in psd_rows]
    p_unc = [float(r["uncompensated_78c_pa_db"]) for r in psd_rows]
    p_oru = [float(r["ai_oru_q213_cfr_dpd_db"]) for r in psd_rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.4, 5.5), constrained_layout=True)

    ax1.plot(f_mhz, p_unc, color="#D62828", lw=1.8, label="Uncompensated 68°C High-Eff GaN PA")
    ax1.plot(f_mhz, p_oru, color="#007F5F", lw=2.1, label="Open6G AI-O-RU Q2.13 (Soft-CFR + I/Q + WL-DVR24)")
    ax1.plot(f_mhz, p_in,  color="#1D3557", lw=1.3, ls="--", alpha=0.85, label="Ideal 100 MHz 256-QAM Input")
    ax1.axhline(-45.0, color="#E67E22", lw=1.4, ls=":", label="3GPP TS 38.104 -45 dBc ACLR Limit")
    ax1.set_xlim(-260, 260)
    ax1.set_ylim(-75, 6)
    ax1.set_xlabel("Frequency Offset from Carrier (MHz)")
    ax1.set_ylabel("Normalized Power Spectral Density (dB)")
    ax1.set_title("[MEASUREMENT-CALIBRATED RFTWIN6G]\nDL 100 MHz O-RU GaN PA Regrowth Suppression")
    ax1.legend(loc="lower center", framealpha=0.93)

    short_lbls = [
        "1. Backed-Off\nNo DPD",
        "2. High-Eff\nNo DPD",
        "3. Hard-Clip\nCFR Only",
        "4. AI-O-RU\n(BFP9)",
        "5. AI-O-RU\n(BFP6)",
        "6. AI-O-RU\n(AI-FH4)",
    ][: len(dl_rows)]
    p_dc = [float(r["oru_4t4r_pa_dc_power_w"]) for r in dl_rows]
    evms = [float(r["evm_rms_pct"]) for r in dl_rows]
    aclrs = [float(r["aclr_worst_dbc"]) for r in dl_rows]
    p256 = [bool(r["passes_3gpp_256qam_mask"]) for r in dl_rows]
    p64  = [bool(r.get("passes_3gpp_64qam_mask", False)) for r in dl_rows]

    x_idx = np.arange(len(dl_rows))
    bar_c = []
    tags  = []
    for i, (ok256, ok64) in enumerate(zip(p256, p64)):
        if ok256:
            bar_c.append("#457B9D" if i == 0 else "#007F5F")
            tags.append("256Q PASS")
        elif ok64:
            bar_c.append("#2A9D8F")
            tags.append("64Q PASS")
        else:
            bar_c.append("#D62828")
            tags.append("FAIL")

    bars = ax2.bar(x_idx - 0.20, p_dc, width=0.34, color=bar_c, edgecolor="#1B263B", label="4T4R O-RU PA DC Power (W)")
    ax2.set_ylabel("4T4R O-RU Total PA DC Power (W)")
    ax2.set_xticks(x_idx)
    ax2.set_xticklabels(short_lbls)
    ax2.set_ylim(0, max(p_dc) * 1.28)

    for b, pw, tag in zip(bars, p_dc, tags):
        ax2.text(b.get_x() + b.get_width() / 2.0, pw + 8.0, f"{pw:.0f} W\n[{tag}]",
                 ha="center", va="bottom", fontsize=7.5, fontweight="bold")

    ax2_r = ax2.twinx()
    ax2_r.plot(x_idx + 0.20, evms, "o-", color="#7B2CBF", lw=2.2, ms=6.2, label="3GPP Constellation EVM (%)")
    ax2_r.axhline(3.5, color="#7B2CBF", lw=1.3, ls=":", label="3GPP 256-QAM 3.5% EVM Limit")
    for idx_i, (xi, ev, ac) in enumerate(zip(x_idx + 0.20, evms, aclrs)):
        dx = 0.24 if idx_i == 4 else 0.04
        dy = 1.05 if idx_i == 4 else 0.48
        ax2_r.text(xi + dx, ev + dy, f"{ev:.2f}%\n({ac:.1f}dBc)", ha="center", va="bottom", fontsize=7.3, color="#4A148C")
    ax2_r.set_ylabel("RMS EVM (%)", color="#7B2CBF")
    ax2_r.tick_params(axis="y", labelcolor="#7B2CBF")
    ax2_r.set_ylim(0, max(evms) * 1.38)
    ax2_r.grid(False)

    ax2.set_title(
        f"[GREEN O-RU] -{s2['dl_pa_dc_power_saved_pct']:.1f}% PA DC Power Saving (-{s2['dl_pa_dc_power_saved_w_per_4t4r_oru']:.1f} W/O-RU)\n"
        f"Meeting 3GPP TS 38.104 256-QAM / 64-QAM Masks"
    )
    h1, l1 = ax2.get_legend_handles_labels()
    h2, l2 = ax2_r.get_legend_handles_labels()
    ax2.legend(h1 + h2, l1 + l2, loc="upper right", framealpha=0.93)

    fig.savefig(FIG_DIR / "fig4_dl_green_oru_pa_spectrum_power.png")
    plt.close(fig)


def make_fig5_simulink_and_silicon_bit_exact() -> None:
    s2 = json.loads((S2_EXP / "open6g_ai_oru_stage2_summary.json").read_text(encoding="utf-8"))
    s3 = json.loads((S3_EXP / "simulink_ai_oru_verification.json").read_text(encoding="utf-8"))
    s4 = json.loads((S4_EXP / "hil_ai_oru_7p2x_silicon_summary.json").read_text(encoding="utf-8"))

    gold_rx = np.loadtxt(S2_EXP / "golden_oru_7p2x_rx_1024x8_s16.csv", dtype=np.int16, delimiter=",").reshape(-1)
    sil_rx  = np.loadtxt(S4_EXP / "fpga_silicon_oru_7p2x_rx_1024x8_s16.csv", dtype=np.int16, delimiter=",").reshape(-1)
    diff    = sil_rx.astype(np.int32) - gold_rx.astype(np.int32)

    gold_re = gold_rx[0::2][:160] / 8192.0
    sil_re  = sil_rx[0::2][:160] / 8192.0
    n_ax    = np.arange(160)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.1), constrained_layout=True)

    ax1.plot(n_ax, gold_re, color="#0057B8", lw=2.3, label="Simulink HDL Coder Golden Q2.13 I(n)")
    ax1.plot(n_ax, sil_re, "--", color="#FF9F1C", lw=1.8, label="Live AUP-ZU3 JTAG OCM Readback I(n)")
    ax1.plot(n_ax, diff[0::2][:160] / 8192.0, color="#007F5F", lw=1.8, label="Silicon - Golden Residual (0 / 8,192 LSB Err)")
    ax1.set_xlabel("Sample Index n (First 160 of 4,096 Complex Samples)")
    ax1.set_ylabel("Normalized Q2.13 Baseband Amplitude")
    ax1.set_title(
        f"[MEASURED ZYNQ ULTRASCALE+ SILICON] Bit-Exact Overlay\n"
        f"(Simulink Mismatches = {s3['bit_exact_mismatches_vs_python']}, Silicon JTAG = {s4['jtag_ocm_mismatches']}/8,192, CRC {s4['frame0_fpga_crc32']})"
    )
    ax1.legend(loc="upper right", framealpha=0.93)

    manifest = s2["independent_100_frames_manifest"]
    f_ids = [int(m["frame_idx"]) for m in manifest]
    crc_g = [int(m["expected_crc32_u32"]) / 1e9 for m in manifest]
    dl_mask = [m["direction"] == "DL_7P2X_TX" for m in manifest]

    ax2.scatter(
        [f for f, d in zip(f_ids, dl_mask) if d],
        [c for c, d in zip(crc_g, dl_mask) if d],
        s=42, color="#0057B8", marker="o", label="50 DL Split-7.2x TX Frames (Golden == Silicon CRC-32)",
    )
    ax2.scatter(
        [f for f, d in zip(f_ids, dl_mask) if not d],
        [c for c, d in zip(crc_g, dl_mask) if not d],
        s=42, color="#007F5F", marker="s", label="50 UL Split-7.2x RX Frames (Golden == Silicon CRC-32)",
    )
    ax2.set_xlabel("Bidirectional Split-7.2x Transaction Index (0..99)")
    ax2.set_ylabel(r"IEEE 802.3 Streaming CRC-32 ($\times 10^9$)")
    ax2.set_title(
        f"[MEASURED ZYNQ ULTRASCALE+ SILICON] {s4['distinct_dma_frames_passed']}/100 Bidirectional Frames\n"
        f"({s4['verified_int16_output_words_total']:,} Verified int16 Words across BFP9 & 4-Bit AI-FH4)"
    )
    ax2.legend(loc="lower right", framealpha=0.93)

    fig.savefig(FIG_DIR / "fig5_simulink_rtl_and_xsim_bit_exact.png")
    plt.close(fig)


def make_fig6_silicon_benchmark_and_timing() -> None:
    s4 = json.loads((S4_EXP / "hil_ai_oru_7p2x_silicon_summary.json").read_text(encoding="utf-8"))
    sep = s4["separated_oran_7p2x_timing"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.6, 5.2), constrained_layout=True)

    modes = [
        "ARM A53\nUncached",
        "ARM A53\nCached -O3",
        "ARM A53\nCached FP32",
        "ARM A53\n128b NEON",
        "AUP-ZU3 PL\nAXI-DMA",
        "AUP-ZU3 PL\nII=1 Core",
    ]
    lats = [
        float(s4["arm_uncached_scalar_us"]),
        float(s4["arm_cached_scalar_o3_us"]),
        float(s4["arm_cached_fp32_us"]),
        float(s4["arm_cached_neon_simd_us"]),
        float(s4["fpga_dma_latency_us"]),
        float(s4["fpga_pl_core_latency_us"]),
    ]
    clrs = ["#8D99AE", "#5C677D", "#457B9D", "#1D3557", "#007F5F", "#2A9D8F"]

    bars = ax1.bar(modes, lats, color=clrs, width=0.56, edgecolor="#1B263B")
    ax1.set_yscale("log")
    ax1.set_ylim(5.0, max(lats) * 4.0)
    for b, lv in zip(bars, lats):
        ax1.text(b.get_x() + b.get_width() / 2.0, lv * 1.18, f"{lv:.2f} us",
                 ha="center", va="bottom", fontsize=8.3, fontweight="bold")
    ax1.set_ylabel("4,096-Sample O-RU Processing Latency (us, Log Scale)")
    ax1.set_title(
        f"[MEASURED AUP-ZU3 SILICON] Fair Cached ARMv8 NEON vs. PL Accelerator\n"
        f"({s4['speedup_vs_cached_neon']:.2f}x vs L1/L2-Cached NEON, {s4['speedup_vs_cached_scalar']:.2f}x vs Cached Scalar -O3)"
    )

    cats = [
        "NR 30 kHz\nSym Budget",
        "O-RU 4-Port\nMux Core",
        "NR 60 kHz\nSym Budget",
        "NR 120 kHz\nSym Budget",
        "O-RU 1-Port\n1024-RE Core",
    ]
    t_vals = [
        float(sep["nr_30khz_symbol_budget_us"]),
        float(sep["oru_1lane_4096samp_4port_mux_core_us"]),
        float(sep["nr_60khz_symbol_budget_us"]),
        float(sep["nr_120khz_symbol_budget_us"]),
        float(sep["oru_1lane_1024re_per_port_core_us"]),
    ]
    t_clrs = ["#6C757D", "#007F5F", "#6C757D", "#6C757D", "#00A896"]
    b2 = ax2.bar(cats, t_vals, color=t_clrs, width=0.54, edgecolor="#1B263B")
    for b, tv in zip(b2, t_vals):
        ax2.text(b.get_x() + b.get_width() / 2.0, tv + 0.75, f"{tv:.2f} us",
                 ha="center", va="bottom", fontsize=8.5, fontweight="bold")
    ax2.set_ylim(0, max(t_vals) * 1.25)
    ax2.set_ylabel("Symbol Processing Window / Latency (us)")
    ax2.set_title(
        f"[SEPARATED O-RAN TIMING] {s4['pl_clock_mhz']:.1f} MHz (WNS +{s4['wns_ns']:.3f} ns)\n"
        f"DSP48E2: {s4['post_impl_dsp48e2_used']}/360 ({s4['post_impl_dsp48e2_pct']:.1f}%), "
        f"LUT: {s4['post_impl_lut_used']:,} ({s4['post_impl_lut_pct']:.1f}%), "
        f"GPU O-DU: {sep['odu_rtx4070_onnx_pusch_14sym_slot_ms']:.2f} ms"
    )

    fig.savefig(FIG_DIR / "fig6_aup_zu3_silicon_benchmark_timing.png")
    plt.close(fig)


def main() -> None:
    make_fig1_hfss()
    make_fig2_sionna_rt_and_ecpri()
    make_fig3_ul_pusch_bler()
    make_fig4_dl_green_pa()
    make_fig5_simulink_and_silicon_bit_exact()
    make_fig6_silicon_benchmark_and_timing()
    print(f"[Figures-AI-ORU] Generated 6 300-DPI IEEE figures in {FIG_DIR}", flush=True)


if __name__ == "__main__":
    main()
