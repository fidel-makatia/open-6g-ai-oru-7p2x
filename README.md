# Open-6G AI-O-RU (`open-6g-ai-oru-7p2x`)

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
1. **Ansys HFSS 2025 R2 Full-Wave Electromagnetics:** `7.80 GHz` 8-Port (`2x2` Dual-Polarized H/V = `4T4R`) tower-top O-RU subarray panel on Rogers `RO4350B` with finned aluminum heatsink (`|S51| = -26.28 dB` cross-pol isolation, strictly passive `sigma_max = 0.92454 < 1.0`).
2. **NVIDIA Sionna RT 2.2.1 CUDA Differentiable Sector Calibration + O-RAN WG4 eCPRI v2.0 Transport:** OpenUSD (`.usda`) urban sector scene with `+2.46 dB` gradient-calibrated O-RU orientation and byte-exact eCPRI C-Plane Type 1 (`24 B`) & U-Plane packetization (`-51.5%` packet size vs. `BFP9`).
3. **NVIDIA Sionna PHY 2.2.1 (`5G NR LDPC`) + `NVlabs/neural_rx`-Architecture ONNX GPU O-DU:** Co-designing the O-RU time-domain I/Q conjugate pre-whitener & **4-Bit Learned Companded Fronthaul Codec (`AI-FH4`, `104 bits/PRB`)** with a `54,476`-parameter 2D time-frequency ResNet O-DU (`1.71 ms/slot` on RTX 4070 `CUDAExecutionProvider`) outperforms `9-bit BFP9 + Classical O-DU LMMSE` (`224 bits/PRB`) while cutting Split-7.2x fronthaul bandwidth by **`53.6%`**.
4. **Green DL O-RU GaN PA Linearization (`rftwin6g` `APA_200MHz` Physical GaN PA Twin):** Joint Q2.13 Soft-CFR + Conjugate I/Q Pre-Compensation + 24-Tap Widely-Linear Decomposed Vector Rotation (`WL-DVR24`) cuts `4T4R` O-RU PA DC power by **`61.2%` (`-306.9 W` per O-RU)** while meeting 3GPP `256-QAM` EVM & ACLR masks.
5. **MATLAB R2025a Simulink HDL Coder -> Vivado 2026.1 -> Live AUP-ZU3 (`XCZU3EG`) Silicon HIL:** `0 / 8,192` bit mismatches across Python, Simulink, Vivado `xsim`, and live JTAG OCM readback (`CSU_IDCODE = 0x14710093`, `PL_SIG = 0x06077200`), timing-closed at **`149.999 MHz` (`WNS = +0.356 ns`, `TNS = 0.000 ns`)**, verified across **`100 / 100` distinct bidirectional (`50 DL + 50 UL`) Split-7.2x transactions (`819,200` verified `int16` silicon words)** with **`36.95x`** speedup over L1/L2-cached 128-bit ARMv8 NEON SIMD.

### Explicit Measurement vs. Simulation Boundaries

| Subsystem | Provenance Domain Label | Physical Scope & Boundary Qualification |
| :--- | :--- | :--- |
| **7.80 GHz 4T4R O-RU Panel** | `[SIMULATED — ANSYS HFSS 2025 R2]` | Full-wave 3D FEM 8-port S-parameters (`161` points, `7.4–8.2 GHz`, `.s8p` + `.npz` committed for clean-clone reproducibility). |
| **5G NR PUSCH & GPU Neural O-DU** | `[SIMULATED — SIONNA PHY/RT 2.2.1 + ONNX GPU]` | Official `LDPC5GEncoder`/`LDPC5GDecoder` + `NVlabs/neural_rx`-architecture 2D ResNet exported to ONNX and benchmarked on `NVIDIA GeForce RTX 4070` (`CUDAExecutionProvider`). |
| **GaN PA Behavioral Twin** | `[MEASUREMENT-CALIBRATED RFTWIN6G]` | Behavioral PA model calibrated on physical `3.5 GHz` `APA_200MHz` Ampleon GaN PA hardware measurements (`41.5 dBm`), wrapped with `68°C` die thermal drift & I/Q mismatch. No physical `7.80 GHz` OTA RF upconverter is claimed. |
| **Digital O-RU Core & AXI-DMA** | `[MEASURED ZYNQ ULTRASCALE+ SILICON]` | Live Real Digital **AUP-ZU3 (`XCZU3EG-2SFVC784E`)** MPSoC silicon (`CSU_IDCODE = 0x14710093`). The `XCZU3EG` is a digital MPSoC (not an RFSoC and without an onboard `25G` SFP28 optical cage); Split-7.2x packets are verified byte-exact over AXI4-Stream DMA (`128-bit @ 150 MHz = 19.2 Gbps`). |

---

## 1. Full-Wave Ansys HFSS `7.80 GHz` 8-Port (`2x2` Dual-Pol `4T4R`) O-RU Subarray Panel

![HFSS 7.80 GHz 4T4R O-RU Panel](docs/figures/fig1_hfss_oru_4t4r_7p8ghz.png)

- **Substrate & Mechanical Stackup:** `30-mil` (`0.762 mm`) Rogers `RO4350B` (`epsilon_r = 3.66`, `tan delta = 0.0037`) mounted on an outdoor finned aluminum O-RU heatsink housing (`0.50 lambda_0 = 19.22 mm` element pitch at `7.80 GHz`).
- **8-Port Dual-Polarized Feed Network:** Ports `1..4` excite Horizontal (`H`) polarization and Ports `5..8` excite orthogonal Vertical (`V`) polarization (`|S21| = -21.22 dB` co-pol mutual coupling, **`|S51| = -26.28 dB` cross-pol isolation**, **`sigma_max(S) = 0.92454 < 1.0`** across the entire `7.40–8.20 GHz` sweep).

---

## 2. Byte-Exact O-RAN WG4 Split-7.2x eCPRI v2.0 Fronthaul & 4-Bit `AI-FH4` Codec

![Sionna RT Sector Calibration & Split-7.2x Fronthaul Rates](docs/figures/fig2_sionna_rt_and_split7p2x_ecpri.png)

| Fronthaul Codec | I/Q Width | Bits / PRB / Port | 135-PRB Symbol Payload (`4 Ports`) | `4T4R` `100 MHz` Line Rate | Compression vs. `FP16` | Compression vs. `BFP9` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `FP16` | `16-bit` | `384` | `6,352 B` | **`11.35 Gbps`** | `1.00x` | `0.58x` |
| `BFP14` | `14-bit` | `344` | `5,692 B` | **`10.17 Gbps`** | `1.12x` | `0.65x` |
| `BFP9` | `9-bit` | `224` | `3,712 B` | **`6.62 Gbps`** | `1.71x` | `1.00x` |
| `BFP6` | `6-bit` | `152` | `2,524 B` | **`4.49 Gbps`** | `2.53x` | `1.47x` |
| `AI-FH4` | `4-bit` | `104` | `1,732 B` | **`3.08 Gbps`** | `3.69x` | `2.15x` |

---

## 3. Uplink Co-Design: 4-Bit `AI-FH4` O-RU + NVIDIA Sionna `5G NR LDPC` GPU Neural O-DU

![UL Sionna 5G NR LDPC PUSCH BLER Waterfall](docs/figures/fig3_ul_sionna_pusch_neural_odu_bler.png)

| Per-Rx SNR | Info Bits Tested | `Naive BFP4 + LMMSE` (`104 b/PRB`) | `Unwhitened BFP4 + NeuralODU` | `Standard BFP9 + LMMSE` (`224 b/PRB`) | **`AI-O-RU (AI-FH4) + NeuralODU` (`104 b/PRB`)** | `Ideal FP16 + NeuralODU` (`384 b/PRB`) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `5.5 dB` | `1,105,920` | `1.00000` | `1.00000` | `1.00000` | **`0.99687`** | `0.98438` |
| `7.0 dB` | `1,105,920` | `1.00000` | `0.67188` | `0.98125` | **`0.06875`** | `0.03125` |
| `8.5 dB` | `1,105,920` | `0.41563` | `0.01562` | `0.15625` | **`0.00000`** | `0.00000` |
| `10.0 dB` | `1,105,920` | `0.01250` | `0.00000` | `0.00313` | **`0.00000`** | `0.00000` |
| `11.5 dB` | `1,105,920` | `0.00000` | `0.00000` | `0.00313` | **`0.00000`** | `0.00000` |
| `13.0 dB` | `1,105,920` | `0.00000` | `0.00000` | `0.00000` | **`0.00000`** | `0.00000` |
| `14.5 dB` | `1,105,920` | `0.00000` | `0.00000` | `0.00000` | **`0.00000`** | `0.00000` |
| `16.0 dB` | `1,105,920` | `0.00000` | `0.00000` | `0.00000` | **`0.00000`** | `0.00000` |

---

## 4. Green Downlink O-RU: GaN PA Energy Saving & 3GPP TS 38.104 `256-QAM` Compliance

![DL Green O-RU GaN PA Spectrum & Power](docs/figures/fig4_dl_green_oru_pa_spectrum_power.png)

| Downlink O-RU Configuration (`41.5 dBm/port` = `56.5 W` Total RF) | PA Drain Eff. | `4T4R` PA DC Power | RMS EVM (`<3.5%`) | Worst ACLR (`<-45 dBc`) | NMSE | 3GPP `256-QAM` Mask |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| 1. Backed-Off PA (-14 dB BO, No CFR/DPD) | `11.28%` | `501.1 W` | `0.77%` | `-50.21 dBc` | `-23.52 dB` | **256-QAM PASS** |
| 2. High-Efficiency PA (68C, No CFR/DPD) | `29.09%` | `194.2 W` | `5.84%` | `-32.22 dBc` | `-20.84 dB` | **FAIL** |
| 3. Hard-Clip CFR Only (68C, No DPD) | `29.09%` | `194.2 W` | `5.84%` | `-32.27 dBc` | `-20.84 dB` | **FAIL** |
| 4. Open6G AI-O-RU Q2.13 (BFP9 + Soft-CFR + WL-DVR24) | `29.09%` | `194.2 W` | `0.87%` | `-45.80 dBc` | `-38.51 dB` | **256-QAM PASS** |
| 5. Open6G AI-O-RU Q2.13 (BFP6 [-32% FH] + WL-DVR24) | `29.09%` | `194.2 W` | `2.67%` | `-45.86 dBc` | `-31.32 dB` | **256-QAM PASS** |
| 6. Open6G AI-O-RU Q2.13 (4b AI-FH4 [-54% FH, 64-QAM]) | `29.09%` | `194.2 W` | `7.06%` | `-45.73 dBc` | `-22.90 dB` | **64-QAM PASS** |

---

## 5. Live Zynq UltraScale+ Silicon Verification (Real Digital AUP-ZU3)

![Simulink RTL vs Live AUP-ZU3 Silicon Bit-Exact Verification](docs/figures/fig5_simulink_rtl_and_xsim_bit_exact.png)

![AUP-ZU3 Fair ARMv8 NEON Benchmark & O-RAN Timing Separation](docs/figures/fig6_aup_zu3_silicon_benchmark_timing.png)

### Hardware Implementation, Timing Separation & Fair Cortex-A53 NEON Benchmark

| Hardware / System Metric | Verified Value | Provenance |
| :--- | :--- | :--- |
| **Target Silicon & Live JTAG IDs** | `Real Digital AUP-ZU3 (xczu3eg-sfvc784-2-e)` (`CSU_IDCODE = 0x14710093`, `PL_SIG = 0x06077200`) | Live JTAG + COM7 UART |
| **Validated PL Clock & Timing Margin** | **`149.999 MHz`** (`WNS = +0.356 ns`, `TNS = 0.000 ns`, `WHS = +0.008 ns`, Est. `Fmax = 158.5 MHz`) | Vivado 2026.1 Post-Route |
| **Post-Route XCZU3EG Utilization** | **`184 / 360` `DSP48E2` (`51.11%`)**, `9,587` LUTs (`13.59%`), `9,567` FFs (`6.78%`), `0` Dividers | Vivado 2026.1 Post-Route |
| **Single-Port `1,024-RE` OFDM Symbol Core Latency** | **`6.980 us`** (meets `120 kHz` NR SCS `8.93 us` budget when replicated `4x` for `4T4R`) | Hardware Cycle Counter |
| **4-Port Muxed `4,096-Sample` Core / AXI-DMA Latency** | **`27.467 us` core** / **`30.105 us` DMA** (`149.1 MS/s`, meets `30 kHz` SCS `35.71 us` budget directly) | Hardware `CNTPCT_EL0` |
| **GPU O-DU `PUSCHNeuralReceiverODU` Latency** | **`1.709 ms / 14-symbol slot`** (`RTX 4070` `CUDAExecutionProvider`) | ONNX Runtime GPU |
| **Cortex-A53 L1/L2-Cached 128-Bit ARMv8 NEON SIMD** | `1112.357 us` (**`36.95x` FPGA speedup**, `0` bit mismatches vs. scalar) | Bare-Metal EL3 MMU WB |
| **Cortex-A53 Cached FP32 / Cached Scalar `-O3` / Uncached** | `1015.44 us` (`33.73x`) / `1315.46 us` (`43.70x`) / `50008.52 us` (`1661.14x`) | Bare-Metal EL3 MMU WB |
| **Bidirectional Silicon Stress Verification** | **`100 / 100` frames (`50 DL + 50 UL` = `819,200` `int16` words, `0` JTAG/CRC mismatches)** | Live AUP-ZU3 JTAG + DMA |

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
