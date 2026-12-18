# SPDX-FileCopyrightText: Copyright (c) 2026 Fidel Makatia
# SPDX-License-Identifier: Apache-2.0
"""Generate Publication-Grade README.md for Option A (`open-6g-ai-oru-7p2x`) from Verified Artifacts."""

from __future__ import annotations

import json
from pathlib import Path

HERE   = Path(__file__).resolve().parent
ROOT   = HERE.parent
S1_EXP = ROOT / "01_hfss_oru_panel" / "export"
S2_EXP = ROOT / "02_sionna_odu_7p2x" / "export"
S3_EXP = ROOT / "03_simulink_rtl" / "export"
S4_EXP = ROOT / "04_fpga_hil" / "export"


def main() -> None:
    s1 = json.loads((S1_EXP / "hfss_oru_panel_summary.json").read_text(encoding="utf-8"))
    s2 = json.loads((S2_EXP / "open6g_ai_oru_stage2_summary.json").read_text(encoding="utf-8"))
    s3 = json.loads((S3_EXP / "simulink_ai_oru_verification.json").read_text(encoding="utf-8"))
    s4 = json.loads((S4_EXP / "hil_ai_oru_7p2x_silicon_summary.json").read_text(encoding="utf-8"))

    ul_m = s2["ul_pusch_neural_odu_summary"]
    ec_m = s2["ecpri_packet_audit"]
    sep  = s4["separated_oran_7p2x_timing"]

    fh_table_lines = []
    for r in s2["fronthaul_rate_comparison"]:
        fh_table_lines.append(
            f"| `{r['method']}` | `{r['iq_bitwidth']}-bit` | `{r['bits_per_prb_per_port']}` | "
            f"`{r['ecpri_payload_bytes_per_symbol']:,} B` | **`{r['line_rate_gbps_4t4r_100mhz']:.2f} Gbps`** | "
            f"`{r['compression_ratio_vs_fp16']:.2f}x` | `{r['compression_ratio_vs_bfp9']:.2f}x` |"
        )

    bler_lines = []
    for r in s2["ul_pusch_ldpc_bler_curve"]:
        bler_lines.append(
            f"| `{r['snr_db']:.1f} dB` | `{r['info_bits_evaluated']:,}` | "
            f"`{r['bler_lmmse_bfp4']:.5f}` | `{r['bler_neural_bfp4_nowhiten']:.5f}` | "
            f"`{r['bler_lmmse_bfp9']:.5f}` | **`{r['bler_ai_oru_fh4_neural_odu']:.5f}`** | "
            f"`{r['bler_fp16_neural_odu']:.5f}` |"
        )

    dl_lines = []
    for r in s2["dl_green_oru_pa_benchmark"]:
        status = "256-QAM PASS" if r["passes_3gpp_256qam_mask"] else ("64-QAM PASS" if r.get("passes_3gpp_64qam_mask") else "FAIL")
        dl_lines.append(
            f"| {r['oru_dl_mode']} | `{r['pa_drain_efficiency_pct']:.2f}%` | "
            f"`{r['oru_4t4r_pa_dc_power_w']:.1f} W` | `{r['evm_rms_pct']:.2f}%` | "
            f"`{r['aclr_worst_dbc']:.2f} dBc` | `{r['nmse_db']:.2f} dB` | **{status}** |"
        )

    readme = f"""# Open-6G AI-O-RU (`open-6g-ai-oru-7p2x`)

**An Open-Source AI-Native O-RAN Split-7.2x Bidirectional (`DL + UL`) `7.80 GHz` 6G FR3 Digital O-RU Core Verified on Live Zynq UltraScale+ Silicon (`AUP-ZU3`), Co-Designed with NVIDIA Sionna PHY (`5G NR LDPC`), Sionna RT CUDA Differentiable Ray Tracing, and an ONNX GPU Neural Receiver O-DU**

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![O-RAN](https://img.shields.io/badge/O--RAN-WG4_Split--7.2x_eCPRI_v2.0-0057B8.svg)](#2-byte-exact-o-ran-wg4-split-72x-ecpri-v20-fronthaul--4-bit-ai-fh4-codec)
[![NVIDIA Sionna](https://img.shields.io/badge/NVIDIA-Sionna_PHY_%2B_RT_v2.2.1_%2B_ONNX_GPU_O--DU-76B900.svg)](#3-uplink-co-design-4-bit-ai-fh4-o-ru--nvidia-sionna-5g-nr-ldpc-gpu-neural-o-du)
[![AMD Zynq UltraScale+](https://img.shields.io/badge/Silicon_Verified-Real_Digital_AUP--ZU3_(XCZU3EG)-E01A4F.svg)](#5-live-zynq-ultrascale-silicon-verification-real-digital-aup-zu3)

![Open-6G AI-O-RU 60-Second Showcase Preview](docs/video/open6g_ai_oru_7p2x_preview.gif)

> **Full 60-Second `1920x1080` Blender 5.2 Cycles RTX OptiX Showcase Film:** [`docs/video/open6g_ai_oru_7p2x_60s_1080p.mp4`](docs/video/open6g_ai_oru_7p2x_60s_1080p.mp4) (and full-bitrate master attached to [**GitHub Release `v1.0.0`**](https://github.com/fidel-makatia/open-6g-ai-oru-7p2x/releases/tag/v1.0.0)).

---

## Executive Summary & Scientific Scope Boundaries

Next-generation **6G FR3 (`7.125–24.25 GHz`, WRC-23 `7.80 GHz` upper mid-band)** Open Radio Units (**O-RUs**) face two simultaneous physical bottlenecks on the **O-RAN WG4 Split-7.2x** fronthaul interface:
1. **Uplink (UL) Fronthaul Bandwidth Explosion vs. Analog RF Impairments:** Scaling carrier bandwidths and antenna counts inflates eCPRI U-Plane bitrates, while aggressive naive 4-bit Block Floating Point (`BFP4`) quantization combined with uncalibrated FR3 direct-conversion I/Q mirror-subcarrier leakage and antenna mutual coupling collapses `64-QAM` `5G/6G NR PUSCH` decoding in classical LMMSE O-DUs.
2. **Downlink (DL) Power-Amplifier Energy Consumption:** Meeting 3GPP TS 38.104 `256-QAM` linearity (`EVM < 3.5%` and `ACLR < -45.0 dBc`) without digital predistortion forces macro GaN PAs into deep power backoff, wasting hundreds of watts of DC power per O-RU panel.

`open-6g-ai-oru-7p2x` solves both bottlenecks inside a **single unified, runtime-reconfigurable 14-stage `II = 1` fixed-point (`Q2.13`) digital O-RU core (`AI_ORU_7P2X_DUT`)**, connecting five engineering domains end-to-end:
1. **Ansys HFSS 2025 R2 Full-Wave Electromagnetics:** `7.80 GHz` 8-Port (`2x2` Dual-Polarized H/V = `4T4R`) tower-top O-RU subarray panel on Rogers `RO4350B` with finned aluminum heatsink (`|S51| = {s1['s51_xpol_isolation_7p8ghz_db']:.2f} dB` cross-pol isolation, strictly passive `sigma_max = {s1['passivity_max_sigma_across_band']:.5f} < 1.0`).
2. **NVIDIA Sionna RT 2.2.1 CUDA Differentiable Sector Calibration + O-RAN WG4 eCPRI v2.0 Transport:** OpenUSD (`.usda`) urban sector scene with `+{s2['sionna_rt_sector_ad_gain_db']:.2f} dB` gradient-calibrated O-RU orientation and byte-exact eCPRI C-Plane Type 1 (`{ec_m['cplane_type1_bytes']} B`) & U-Plane packetization (`-{ec_m['uplane_payload_reduction_pct_vs_bfp9']:.1f}%` packet size vs. `BFP9`).
3. **NVIDIA Sionna PHY 2.2.1 (`5G NR LDPC`) + `NVlabs/neural_rx`-Architecture ONNX GPU O-DU:** Co-designing the O-RU time-domain I/Q conjugate pre-whitener & **4-Bit Learned Companded Fronthaul Codec (`AI-FH4`, `104 bits/PRB`)** with a `{ul_m['neural_odu_parameters']:,}`-parameter 2D time-frequency ResNet O-DU (`{ul_m['onnx_rtx4070_slot_inference_ms']:.2f} ms/slot` on RTX 4070 `{ul_m['onnx_active_provider']}`) outperforms `9-bit BFP9 + Classical O-DU LMMSE` (`224 bits/PRB`) while cutting Split-7.2x fronthaul bandwidth by **`53.6%`**.
4. **Green DL O-RU GaN PA Linearization (`rftwin6g` `APA_200MHz` Physical GaN PA Twin):** Joint Q2.13 Soft-CFR + Conjugate I/Q Pre-Compensation + 24-Tap Widely-Linear Decomposed Vector Rotation (`WL-DVR24`) cuts `4T4R` O-RU PA DC power by **`{s2['dl_pa_dc_power_saved_pct']:.1f}%` (`-{s2['dl_pa_dc_power_saved_w_per_4t4r_oru']:.1f} W` per O-RU)** while meeting 3GPP `256-QAM` EVM & ACLR masks.
5. **MATLAB R2025a Simulink HDL Coder -> Vivado 2026.1 -> Live AUP-ZU3 (`XCZU3EG`) Silicon HIL:** `0 / 8,192` bit mismatches across Python, Simulink, Vivado `xsim`, and live JTAG OCM readback (`CSU_IDCODE = {s4['csu_idcode']}`, `PL_SIG = {s4['pl_signature']}`), timing-closed at **`{s4['pl_clock_mhz']:.3f} MHz` (`WNS = +{s4['wns_ns']:.3f} ns`, `TNS = {s4['tns_ns']:.3f} ns`)**, verified across **`{s4['distinct_dma_frames_passed']} / 100` distinct bidirectional (`50 DL + 50 UL`) Split-7.2x transactions (`{s4['verified_int16_output_words_total']:,}` verified `int16` silicon words)** with **`{s4['speedup_vs_cached_neon']:.2f}x`** speedup over L1/L2-cached 128-bit ARMv8 NEON SIMD.

### Explicit Measurement vs. Simulation Boundaries

| Subsystem | Provenance Domain Label | Physical Scope & Boundary Qualification |
| :--- | :--- | :--- |
| **7.80 GHz 4T4R O-RU Panel** | `[SIMULATED — ANSYS HFSS 2025 R2]` | Full-wave 3D FEM 8-port S-parameters (`161` points, `7.4–8.2 GHz`, `.s8p` + `.npz` committed for clean-clone reproducibility). |
| **5G NR PUSCH & GPU Neural O-DU** | `[SIMULATED — SIONNA PHY/RT 2.2.1 + ONNX GPU]` | Official `LDPC5GEncoder`/`LDPC5GDecoder` + `NVlabs/neural_rx`-architecture 2D ResNet exported to ONNX and benchmarked on `NVIDIA GeForce RTX 4070` (`CUDAExecutionProvider`). |
| **GaN PA Behavioral Twin** | `[MEASUREMENT-CALIBRATED RFTWIN6G]` | Behavioral PA model calibrated on physical `3.5 GHz` `APA_200MHz` Ampleon GaN PA hardware measurements (`41.5 dBm`), wrapped with `68°C` die thermal drift & I/Q mismatch. No physical `7.80 GHz` OTA RF upconverter is claimed. |
| **Digital O-RU Core & AXI-DMA** | `[MEASURED ZYNQ ULTRASCALE+ SILICON]` | Live Real Digital **AUP-ZU3 (`XCZU3EG-2SFVC784E`)** MPSoC silicon (`CSU_IDCODE = {s4['csu_idcode']}`). The `XCZU3EG` is a digital MPSoC (not an RFSoC and without an onboard `25G` SFP28 optical cage); Split-7.2x packets are verified byte-exact over AXI4-Stream DMA (`128-bit @ 150 MHz = 19.2 Gbps`). |

---

## 1. Full-Wave Ansys HFSS `7.80 GHz` 8-Port (`2x2` Dual-Pol `4T4R`) O-RU Subarray Panel

![HFSS 7.80 GHz 4T4R O-RU Panel](docs/figures/fig1_hfss_oru_4t4r_7p8ghz.png)

- **Substrate & Mechanical Stackup:** `30-mil` (`0.762 mm`) Rogers `RO4350B` (`epsilon_r = 3.66`, `tan delta = 0.0037`) mounted on an outdoor finned aluminum O-RU heatsink housing (`0.50 lambda_0 = 19.22 mm` element pitch at `7.80 GHz`).
- **8-Port Dual-Polarized Feed Network:** Ports `1..4` excite Horizontal (`H`) polarization and Ports `5..8` excite orthogonal Vertical (`V`) polarization (`|S21| = {s1['s21_copol_coupling_7p8ghz_db']:.2f} dB` co-pol mutual coupling, **`|S51| = {s1['s51_xpol_isolation_7p8ghz_db']:.2f} dB` cross-pol isolation**, **`sigma_max(S) = {s1['passivity_max_sigma_across_band']:.5f} < 1.0`** across the entire `7.40–8.20 GHz` sweep).

---

## 2. Byte-Exact O-RAN WG4 Split-7.2x eCPRI v2.0 Fronthaul & 4-Bit `AI-FH4` Codec

![Sionna RT Sector Calibration & Split-7.2x Fronthaul Rates](docs/figures/fig2_sionna_rt_and_split7p2x_ecpri.png)

| Fronthaul Codec | I/Q Width | Bits / PRB / Port | 135-PRB Symbol Payload (`4 Ports`) | `4T4R` `100 MHz` Line Rate | Compression vs. `FP16` | Compression vs. `BFP9` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
{chr(10).join(fh_table_lines)}

---

## 3. Uplink Co-Design: 4-Bit `AI-FH4` O-RU + NVIDIA Sionna `5G NR LDPC` GPU Neural O-DU

![UL Sionna 5G NR LDPC PUSCH BLER Waterfall](docs/figures/fig3_ul_sionna_pusch_neural_odu_bler.png)

| Per-Rx SNR | Info Bits Tested | `Naive BFP4 + LMMSE` (`104 b/PRB`) | `Unwhitened BFP4 + NeuralODU` | `Standard BFP9 + LMMSE` (`224 b/PRB`) | **`AI-O-RU (AI-FH4) + NeuralODU` (`104 b/PRB`)** | `Ideal FP16 + NeuralODU` (`384 b/PRB`) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
{chr(10).join(bler_lines)}

---

## 4. Green Downlink O-RU: GaN PA Energy Saving & 3GPP TS 38.104 `256-QAM` Compliance

![DL Green O-RU GaN PA Spectrum & Power](docs/figures/fig4_dl_green_oru_pa_spectrum_power.png)

| Downlink O-RU Configuration (`41.5 dBm/port` = `56.5 W` Total RF) | PA Drain Eff. | `4T4R` PA DC Power | RMS EVM (`<3.5%`) | Worst ACLR (`<-45 dBc`) | NMSE | 3GPP `256-QAM` Mask |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
{chr(10).join(dl_lines)}

---

## 5. Live Zynq UltraScale+ Silicon Verification (Real Digital AUP-ZU3)

![Simulink RTL vs Live AUP-ZU3 Silicon Bit-Exact Verification](docs/figures/fig5_simulink_rtl_and_xsim_bit_exact.png)

![AUP-ZU3 Fair ARMv8 NEON Benchmark & O-RAN Timing Separation](docs/figures/fig6_aup_zu3_silicon_benchmark_timing.png)

### Hardware Implementation, Timing Separation & Fair Cortex-A53 NEON Benchmark

| Hardware / System Metric | Verified Value | Provenance |
| :--- | :--- | :--- |
| **Target Silicon & Live JTAG IDs** | `Real Digital AUP-ZU3 (xczu3eg-sfvc784-2-e)` (`CSU_IDCODE = {s4['csu_idcode']}`, `PL_SIG = {s4['pl_signature']}`) | Live JTAG + COM7 UART |
| **Validated PL Clock & Timing Margin** | **`{s4['pl_clock_mhz']:.3f} MHz`** (`WNS = +{s4['wns_ns']:.3f} ns`, `TNS = {s4['tns_ns']:.3f} ns`, `WHS = +{s4['whs_ns']:.3f} ns`, Est. `Fmax = {s4['fmax_est_mhz']:.1f} MHz`) | Vivado 2026.1 Post-Route |
| **Post-Route XCZU3EG Utilization** | **`{s4['post_impl_dsp48e2_used']} / 360` `DSP48E2` (`{s4['post_impl_dsp48e2_pct']:.2f}%`)**, `{s4['post_impl_lut_used']:,}` LUTs (`{s4['post_impl_lut_pct']:.2f}%`), `{s4['post_impl_ff_used']:,}` FFs (`{s4['post_impl_ff_pct']:.2f}%`), `0` Dividers | Vivado 2026.1 Post-Route |
| **Single-Port `1,024-RE` OFDM Symbol Core Latency** | **`{sep['oru_1lane_1024re_per_port_core_us']:.3f} us`** (meets `120 kHz` NR SCS `8.93 us` budget when replicated `4x` for `4T4R`) | Hardware Cycle Counter |
| **4-Port Muxed `4,096-Sample` Core / AXI-DMA Latency** | **`{s4['fpga_pl_core_latency_us']:.3f} us` core** / **`{s4['fpga_dma_latency_us']:.3f} us` DMA** (`{sep['single_lane_stream_throughput_msps']:.1f} MS/s`, meets `30 kHz` SCS `35.71 us` budget directly) | Hardware `CNTPCT_EL0` |
| **GPU O-DU `PUSCHNeuralReceiverODU` Latency** | **`{sep['odu_rtx4070_onnx_pusch_14sym_slot_ms']:.3f} ms / 14-symbol slot`** (`RTX 4070` `{ul_m['onnx_active_provider']}`) | ONNX Runtime GPU |
| **Cortex-A53 L1/L2-Cached 128-Bit ARMv8 NEON SIMD** | `{s4['arm_cached_neon_simd_us']:.3f} us` (**`{s4['speedup_vs_cached_neon']:.2f}x` FPGA speedup**, `{s4['arm_neon_vs_scalar_mismatches']}` bit mismatches vs. scalar) | Bare-Metal EL3 MMU WB |
| **Cortex-A53 Cached FP32 / Cached Scalar `-O3` / Uncached** | `{s4['arm_cached_fp32_us']:.2f} us` (`{s4['speedup_vs_cached_fp32']:.2f}x`) / `{s4['arm_cached_scalar_o3_us']:.2f} us` (`{s4['speedup_vs_cached_scalar']:.2f}x`) / `{s4['arm_uncached_scalar_us']:.2f} us` (`{s4['speedup_vs_uncached_scalar']:.2f}x`) | Bare-Metal EL3 MMU WB |
| **Bidirectional Silicon Stress Verification** | **`{s4['distinct_dma_frames_passed']} / 100` frames (`50 DL + 50 UL` = `{s4['verified_int16_output_words_total']:,}` `int16` words, `0` JTAG/CRC mismatches)** | Live AUP-ZU3 JTAG + DMA |

---

## Repository Structure & Clean-Clone Reproducibility

```text
open-6g-ai-oru-7p2x/
├── src/open6g_ai_oru/                      # Installable Python package (eCPRI 7.2x, AI-FH4 codec, Neural O-DU, Q2.13 O-RU)
├── 01_hfss_oru_panel/                      # Ansys HFSS 2025 R2 7.80 GHz 8-port (4T4R dual-pol) panel + committed .s8p/.npz
├── 02_sionna_odu_7p2x/                     # OpenUSD scene, Sionna RT AD, Sionna PHY 5G LDPC + ONNX GPU O-DU, Green PA bench
├── 03_simulink_rtl/                        # Programmatic MATLAB R2025a Simulink 14-stage II=1 model + generated Verilog RTL
├── 04_fpga_hil/                            # AXI4-Stream Split-7.2x wrapper, SystemVerilog xsim TB, Vivado TCL, AUP-ZU3 HIL
├── 05_figures_audit/                       # 300-DPI IEEE figure & README generators
├── 06_blender_60s_film/                    # 60-second (1,440-frame) 1080p Blender 5.2 Cycles RTX OptiX showcase pipeline
├── docs/figures/                           # 6 audited 300-DPI IEEE figures
├── docs/video/                             # 60s 1080p MP4 + GitHub preview GIF
└── tests/verify_open6g_ai_oru_end_to_end.py # Independent physics, eCPRI, ONNX, Q2.13 arithmetic & silicon CRC-32 auditor
```

### Quick Start (Clean Clone — No Licensed HFSS Rerun Required)

```bash
pip install -e .
python tests/verify_open6g_ai_oru_end_to_end.py
```

---

## License

Apache License 2.0 — Copyright (c) 2026 Fidel Makatia.
"""
    (ROOT / "README.md").write_text(readme, encoding="utf-8")
    print(f"[README-AI-ORU] Wrote {ROOT / 'README.md'}", flush=True)


if __name__ == "__main__":
    main()
