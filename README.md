# Open-6G AI-O-RU (`open-6g-ai-oru-7p2x` v2.2)

![Open-6G AI-O-RU Conceptual System Visualization](docs/figures/showcase_01_flagship_cover_1080p.png)

> *Conceptual 3D system visualization rendered in Blender 5.2 Cycles (NVIDIA RTX OptiX) — not a photograph of a deployed outdoor radio unit.*

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![O-RAN WG4](https://img.shields.io/badge/O--RAN_WG4_v17.01_%2F_CONF_v11.00-43%2F43_Tests_PASS_(4--Plane_Cat--B_%2B_AI)-0057B8.svg)](#6-interoperability-validation-dashboard--wg4-conformance)
[![Third-Party Interop](https://img.shields.io/badge/Upstream_Interop-OCUDU_(srsRAN)_9%2F9_%7C_Wireshark_0_Err_%7C_pyang_--strict-009E73.svg)](#6-interoperability-validation-dashboard--wg4-conformance)
[![NVIDIA AI-RAN](https://img.shields.io/badge/NVIDIA_AI--RAN-Sionna_PHY_%2B_RT_v2.2.1_%2B_ONNX_GPU_O--DU-76B900.svg)](#7-ai-fronthaul-compression--gpu-neural-receiver-results)
[![AMD Zynq UltraScale+](https://img.shields.io/badge/Silicon_Verified-Real_Digital_AUP--ZU3_(XCZU3EG_%40_150_MHz)-E01A4F.svg)](#5-physical-fpga-verification-real-digital-aup-zu3--1500-mhz)

**Open-6G AI-O-RU** is an open-source, hardware-verified O-RAN Split-7.2x Radio Unit architecture designed to connect **GPU-accelerated AI-RAN Distributed Units (O-DUs)** directly to **FPGA-accelerated Low-PHY and GaN PA linearization silicon**. It unifies a full 4-plane (`C/U/S/M-Plane`) standards-compliant O-RAN WG4 protocol stack on live AMD Zynq UltraScale+ (`AUP-ZU3`) hardware with NVIDIA Sionna neural PUSCH reception, learned 4-bit fronthaul compression, and measurement-calibrated digital predistortion.

---

## 1. Executive Summary of the Research Contribution

Open-source O-RAN Split-7.2x Radio Units have historically forced researchers to choose between **standards-compliant Category-A protocol/low-PHY stacks** (such as UCSD's `SORU`, `arXiv:2612.09502`) that lack Category-B beamforming, sub-8-bit learned compression, and nonlinear PA linearization, or **standalone AI/DPD accelerators** that omit wire-format O-RAN WG4 4-plane termination.

**`open-6g-ai-oru-7p2x` closes that gap across five co-designed engineering layers:**

- **Full 4-Plane O-RAN WG4 Hardware & Management Stack (`CUS.0-R004-v17.01`, `MP.0-v15.00`, `CONF.0-R004-v11.00`):** Zero-CPU on-fabric termination of IEEE 1588v2 L2 PTP (`0x88F7`, ITU-T G.8275.1), VLAN/eCPRI C-Plane (`ST0` Idle, `ST1` DL/UL + Category-B `ExtType=11` beamforming weights, `ST3` NR Short-PRACH), single-bitstream `20/40/100 MHz` `4096-FFT/IFFT` U-Plane (`5` codecs), and a 28-test RFC 6241/5277/8341 NETCONF/YANG 1.1 M-Plane server.
- **Zero-Gatekeeper Third-Party Packet Interoperability:** Verified out-of-the-box against unmodified Linux Foundation **`OCUDU` (`srsRAN Project` `v26.12.0`, `lib/ofh`)** (`9/9` bidirectional cases on live FPGA silicon), unmodified **`Wireshark 4.2.2`** (`0` malformed packets across `17/17` 4-plane frames), and **`IETF pyang 2.7.1 --strict --lint`** (`0` warnings).
- **AI-Native Fronthaul Co-Design with NVIDIA Sionna & ONNX GPU O-DU:** Learned 4-bit **`AI-FH4`** (`104 bits/PRB`, **53.6% IQ payload reduction** vs. `BFP9`) paired with an `RTX 4070` ONNX `PUSCHNeuralReceiverODU` (`1.71 ms/slot`) reduces `7.80 GHz` 5G NR LDPC `64-QAM` PUSCH BLER from `98.13%` (`9-bit BFP9 + LMMSE`) to **`6.88%`** at `7.0 dB` SNR.
- **Green Radio On-Fabric GaN PA Linearization:** Inline `150.0 MHz` `Q2.13` Soft-CFR + 24-tap Widely-Linear DVR (`WL-DVR24`) DPD cuts projected `4T4R` PA DC power by **`61.2%` (`306.9 W` saved)** while passing 3GPP TS 38.104 `256-QAM` EVM (`0.87%`) and ACLR (`-45.80 dBc`) masks on a measurement-calibrated GaN PA twin.

---

## 2. Key Performance Results

| Engineering Metric | Verified Result | Verification Venue & Provenance |
| :--- | :---: | :--- |
| **FPGA Clock & Timing Closure** | **`150.0 MHz` (`WNS = +0.228 ns`)** | Live `Real Digital AUP-ZU3` (`XCZU3EG`), Vivado 2026.1 Post-Route (`207/360` DSP48E2) |
| **Live Silicon `100 MHz` `1024-QAM` EVM** | **`0.041%` DL / `0.041%` UL** | Live `AUP-ZU3` `xfft:9.1` (`BFP14`/`UNC16`; 3GPP TS 38.104 limit `< 2.5%`) |
| **FPGA Core Latency & Acceleration** | **`27.47 µs` (`36.53×` speedup)** | `4,096`-sample transaction (`6.98 µs` / `1,024-RE`) vs. cached 128-bit ARMv8 NEON |
| **Silicon Bit-Exactness Stress Test** | **`100 / 100` frames (`0` errors)** | `819,200` verified `int16` output words via live JTAG OCM + AXI-DMA CRC-32 |
| **Third-Party `OCUDU` (`srsRAN`) Interop** | **`9 / 9` cases (`0` drops)** | Unmodified `OCUDU v26.12.0` (`dd68007`) ↔ Live `AUP-ZU3` across `20/40/100 MHz` × `3` codecs |
| **Wireshark & IETF YANG Audit** | **`0` malformed / `0` warnings** | Unmodified `tshark 4.2.2` (`17/17` frames) + `pyang 2.7.1 --strict --canonical --lint` |
| **O-RAN WG4 Conformance Suite** | **`43 / 43` tests PASS** | `39/39` `CONF.0-R004-v11.00` non-FDD tests + `4/4` 6G Category-B / AI / GaN DPD tests |
| **Experimental `AI-FH4` IQ Payload Cut** | **`53.6%` reduction vs. `BFP9`** | `104 bits/PRB/port` vs. `224 bits/PRB/port` (`BFP9`); excludes Ethernet/VLAN/eCPRI headers |
| **GPU Neural O-DU `64-QAM` PUSCH BLER** | **`6.88%` vs. `98.13%` (`BFP9+LMMSE`)** | Simulated `7.80 GHz` Sionna 5G NR LDPC at `7.0 dB` SNR (`RTX 4070` ONNX `1.71 ms/slot`) |
| **Projected `4T4R` GaN PA Power Cut** | **`61.2%` (`306.9 W` saved)** | `194.2 W` vs. `501.1 W` on `OpenDPDv2 APA_200MHz`-calibrated GaN PA model (`-45.8 dBc` ACLR) |

---

## 3. Complete System Architecture

![Open-6G AI-O-RU Complete System Architecture](docs/figures/showcase_02_system_architecture.png)

The architecture cleanly separates **GPU-native AI-RAN baseband processing** on the O-DU from **deterministic, zero-CPU cycle-accurate Low-PHY and RF linearization** on the Zynq UltraScale+ O-RU across a standard Ethernet/VLAN/eCPRI Split-7.2x interface, with every physical vs. simulated boundary explicitly labeled.

---

## 4. 60-Second 1080p Demonstration Video

![Open-6G AI-O-RU 60-Second Showcase Preview](docs/video/open6g_ai_oru_7p2x_preview.gif)

> **Full-Resolution 60-Second `1920 × 1080` Showcase Film:** Available as a full-bitrate master asset (`open6g_ai_oru_wg4_v2_aup_zu3_60s_1080p.mp4`) on [**GitHub Release `v2.0.0`**](https://github.com/fidel-makatia/open-6g-ai-oru-7p2x/releases/tag/v2.0.0).

---

## 5. Physical FPGA Verification (`Real Digital AUP-ZU3` @ `150.0 MHz`)

![Live Physical FPGA Hardware Verification Dashboard](docs/figures/showcase_05_physical_fpga_verification.png)

All 4-plane O-RAN WG4 packet termination, `4096-point` `xfft:9.1` OFDM/PRACH processing, `AI-FH4` whitening/compression, and `24-tap WL-DVR24` DPD execute on physical **`Real Digital AUP-ZU3` (`XCZU3EG-2SFVC784E`)** silicon (`CSU_IDCODE = 0x14710093`, `PL_SIGNATURE = 0x06077202`) at `149.999 MHz` (`WNS = +0.228 ns`, `TNS = 0.000 ns`).

| Hardware / System Metric | Verified Value | Provenance |
| :--- | :--- | :--- |
| **Target Silicon & Live JTAG IDs** | `Real Digital AUP-ZU3 (xczu3eg-sfvc784-2-e)` (`CSU_IDCODE = 0x14710093`, `PL_SIG = 0x06077202`) | Live JTAG + `COM7` UART |
| **Validated PL Clock & Timing Margin** | **`149.999 MHz`** (`WNS = +0.228 ns`, `TNS = 0.000 ns`, `WHS = +0.010 ns`, Est. `Fmax = 155.3 MHz`) | Vivado 2026.1 Post-Route |
| **Post-Route `XCZU3EG` Resource Utilization** | **`207 / 360` `DSP48E2` (`57.50%`)**, `17,076` LUTs (`24.20%`), `17,382` FFs (`12.32%`), `16` BRAMs, `0` Dividers | Vivado 2026.1 Post-Route |
| **Live Silicon `100 MHz` `1024-QAM` EVM (`xfft:9.1`)** | **`0.041%` (`UNC16`), `0.041%` (`BFP14`), `0.227%` (`BFP9`), `0.969%` (`MuLaw8`), `0.041%` (`UL 4096-FFT`)** | Live `AUP-ZU3` `43/43` Suite |
| **Core Latency & Fair ARMv8 NEON Speedup** | **`6.980 µs`** (`1,024-RE`) / **`27.467 µs` core** / **`30.453 µs` DMA** (**`36.53×`** vs. L1/L2-Cached NEON `1,112.45 µs`) | Hardware `CNTPCT_EL0` |

### Live Cortex-A53 PS-Terminated vs. On-Fabric PL `cplane_pacer` Offload Ablation

| 14-Symbol Slot C-Plane Workload | Carrier BW | Grants / Slot | PS Cortex-A53 Software Parse + AXI-Lite Pokes | PL `cplane_pacer` via PS AXI-DMA | **On-Fabric Inline `150 MHz` PL `cplane_pacer`** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `20MHz_Nominal_ST1_14grants` | `20 MHz` | `14` | `10.09 µs` (`8.1%` of FR3 slot) | `15.14 µs` (`0.67×`) | **`0.467 µs` (`0.0%` CPU, `21.6×`)** |
| `40MHz_Nominal_ST1_14grants` | `40 MHz` | `14` | `10.08 µs` (`8.1%` of FR3 slot) | `15.13 µs` (`0.67×`) | **`0.467 µs` (`0.0%` CPU, `21.6×`)** |
| `100MHz_Nominal_ST1_14grants` | `100 MHz` | `14` | `10.08 µs` (`8.1%` of FR3 slot) | `15.13 µs` (`0.67×`) | **`0.467 µs` (`0.0%` CPU, `21.6×`)** |
| `100MHz_Stress_RB1_MultiSec_56grants` | `100 MHz` | `56` | `40.32 µs` (`32.3%` of FR3 slot) | `60.50 µs` (`0.67×`) | **`1.867 µs` (`0.0%` CPU, `21.6×`)** |
| `100MHz_CatB_Ext11_PRACH_28grants` | `100 MHz` | `28` | `22.48 µs` (`18.0%` of FR3 slot) | `30.25 µs` (`0.74×`) | **`0.933 µs` (`0.0%` CPU, `24.1×`)** |

<details>
<summary><b>Click to view detailed IEEE 300-DPI Silicon Bit-Exactness & Timing Figures (<code>fig5</code> & <code>fig6</code>)</b></summary>

![Live AUP-ZU3 Bit-Exact Overlay & 43-Test WG4 Silicon 1024-QAM EVM](docs/figures/fig5_simulink_rtl_and_xsim_bit_exact.png)

![AUP-ZU3 Fair ARMv8 NEON Benchmark & Live PS-vs-PL C-Plane Offload Ablation](docs/figures/fig6_aup_zu3_silicon_benchmark_timing.png)

</details>

---

## 6. Interoperability Validation Dashboard & WG4 Conformance

![Third-Party Packet & Silicon Interoperability Dashboard](docs/figures/showcase_06_interoperability_dashboard.png)

To ensure immediate interoperability with open-source and commercial O-DU stacks—including a clear path toward **NVIDIA Aerial CUDA-Accelerated RAN** fronthaul integration—every plane is audited against unmodified upstream reference implementations (`tests/run_third_party_interop_audit.py` & `tests/ocudu_srsran_odu_interop_cli.cpp`). *Note: These results establish packet-level and AXI-DMA FPGA silicon interoperability, not formal OTIC laboratory certification.*

### Unmodified Linux Foundation `OCUDU` (`srsRAN Project` `v26.12.0`, `lib/ofh` @ `dd68007`) ↔ Live `AUP-ZU3` Silicon

| Carrier BW | PRBs (`Subcarriers`) | WG4 Codec | `OCUDU` DL Frames (`MTU-1500`) | **Live `AUP-ZU3` (`4096-IFFT`) DL `256-QAM` EVM** | `AUP-ZU3` UL Frames (`MTU-1500`) | **Live `AUP-ZU3` (`4096-FFT`) → `OCUDU` UL `256-QAM` EVM** | FPGA Drops / `tshark` Errors |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `20 MHz` | `51` (`612`) | `UNC16` | `3` (`1 CP + 2 UP`) | **`0.023%`** (`< 3.5%`) | `2` | **`0.010%`** (`< 3.5%`) | **`0 / 0` (`PASS`)** |
| `20 MHz` | `51` (`612`) | `BFP14` | `3` (`1 CP + 2 UP`) | **`0.023%`** (`< 3.5%`) | `2` | **`0.010%`** (`< 3.5%`) | **`0 / 0` (`PASS`)** |
| `20 MHz` | `51` (`612`) | `BFP9` | `2` (`1 CP + 1 UP`) | **`0.322%`** (`< 3.5%`) | `1` | **`0.322%`** (`< 3.5%`) | **`0 / 0` (`PASS`)** |
| `40 MHz` | `106` (`1,272`) | `UNC16` | `5` (`1 CP + 4 UP`) | **`0.023%`** (`< 3.5%`) | `4` | **`0.010%`** (`< 3.5%`) | **`0 / 0` (`PASS`)** |
| `40 MHz` | `106` (`1,272`) | `BFP14` | `5` (`1 CP + 4 UP`) | **`0.023%`** (`< 3.5%`) | `4` | **`0.010%`** (`< 3.5%`) | **`0 / 0` (`PASS`)** |
| `40 MHz` | `106` (`1,272`) | `BFP9` | `4` (`1 CP + 3 UP`) | **`0.312%`** (`< 3.5%`) | `3` | **`0.310%`** (`< 3.5%`) | **`0 / 0` (`PASS`)** |
| `100 MHz` | `273` (`3,276`) | `UNC16` | `11` (`1 CP + 10 UP`) | **`0.024%`** (`< 3.5%`) | `10` | **`0.010%`** (`< 3.5%`) | **`0 / 0` (`PASS`)** |
| `100 MHz` | `273` (`3,276`) | `BFP14` | `10` (`1 CP + 9 UP`) | **`0.024%`** (`< 3.5%`) | `9` | **`0.010%`** (`< 3.5%`) | **`0 / 0` (`PASS`)** |
| `100 MHz` | `273` (`3,276`) | `BFP9` | `7` (`1 CP + 6 UP`) | **`0.329%`** (`< 3.5%`) | `6` | **`0.328%`** (`< 3.5%`) | **`0 / 0` (`PASS`)** |

### Head-to-Head Comparison with State-of-the-Art Open-Source O-RUs

| Feature / O-RAN WG4 Capability | `ProtO-RU` (`2024`) | `Duranta` (`2025`) | `uhd-rfsoc` (`2026`) | **UCSD `SORU` (`arXiv:2612.09502`, `2026`)** | **`Open-6G AI-O-RU v2.2` (Ours)** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Open-Source RTL & Host Stack** | Partial (closed HLS) | Software (`gpufft`) | Partial | **Full (`Siderix` → SV + Rust)** | **Full (Simulink HDL + Verilog + Python/C + YANG)** |
| **U-Plane Codecs** | `UNC16` | `BFP9` | `UNC16` | `UNC16`, `BFP14`, `BFP9`, `MuLaw8` | **`UNC16`, `BFP14`, `BFP9`, `MuLaw8`, + `4-Bit AI-FH4`** |
| **On-Fabric PL C-Plane Termination** | Partial | No (CPU) | No | **`ST0`, `ST1`, `ST3` (`Category-A` only)** | **`ST0`, `ST1`, `ST3` + `ExtType=11` (`Category-B`)** |
| **On-Fabric `4096-FFT` Low-PHY (`20/40/100 MHz`)** | Fixed BW | GPU | Fixed BW | **Single-Bitstream `20/40/100 MHz` (`1024-QAM`)** | **Single-Bitstream `20/40/100 MHz` (`xfft:9.1`, `1024-QAM`)** |
| **S-Plane IEEE 1588v2 (`0x88F7`, ITU-T G.8275.1)** | External | External | No | **Sub-ns PHC + 30 s Holdover (`3.3.2`, `3.3.3`)** | **On-Fabric `0x88F7` 96b PHC + 650-Capture LLS-C1 (`0.06 ppb`)** |
| **M-Plane RFC 6241 / 5277 NETCONF/YANG** | No | No | No | **28 WG4 Tests (Call-Home, A/B SW, 6-Role RBAC)** | **28 WG4 Tests + `o-ran-ai-oru-ext.yang` (`pyang --strict`)** |
| **O-RAN.WG4.CONF.0-R004-v11.00 Non-FDD Score** | Not reported | Not reported | Not reported | **`39 / 39` Non-FDD WG4 Tests** | **`39 / 39` WG4 + `4 / 4` 6G Cat-B/AI/DPD (`43 / 43 PASS`)** |
| **On-Fabric GaN PA CFR + `24-Tap WL-DVR24` DPD** | No | No | No | **No** (listed as §6 Future Work) | **Yes (`-61.2%` Modeled PA DC Power, `-45.8 dBc` ACLR)** |
| **Co-Designed GPU Neural PUSCH O-DU (`AI-RAN`)** | No | No | No | **No** (classical srsRAN LMMSE) | **Yes (`RTX 4070` ONNX `1.71 ms/slot`, `-53.6%` IQ Payload)** |
| **Physical Hardware Venue** | RFSoC `4x2` (OTA) | Jetson + NIC | RFSoC `4x2` (OTA) | **RFSoC `ZCU216` / `4x2` (`25G` SFP28 + OTA RF)** | **Digital MPSoC `AUP-ZU3` (`XCZU3EG` @ `150 MHz` AXI-DMA)** |

<details>
<summary><b>Click to expand all 43 Verified O-RAN WG4 (<code>CONF.0-R004-v11.00</code>) + 6G Category-B/AI Conformance Test IDs & Detailed Interop Figure (<code>fig7</code>)</b></summary>

![Third-Party Interoperability: OCUDU/srsRAN + Wireshark tshark + IETF pyang + Live AUP-ZU3](docs/figures/fig7_third_party_interop_srsran_wireshark.png)

| Test ID | Plane | Conformance Test Title | Execution Venue | Result | Measured Evidence |
| :--- | :---: | :--- | :--- | :---: | :--- |
| **`3.1.1.1`** | `M-Plane` | IPv4 & SSH Call-Home Connection Establishment | `WG4 NETCONF/YANG Server` | **PASS** | Authenticated session_id=101; untrusted SSH fingerprint rejected (ssh-host-key-mismatch) |
| **`3.1.1.2`** | `M-Plane` | NETCONF RFC 6241 `<hello>` Capability Exchange | `WG4 NETCONF/YANG Server` | **PASS** | Advertised O-RAN WG4 v17.0 + ai-oru-ext:2.0 YANG capabilities; malformed `<hello>` rejected |
| **`3.1.2.1`** | `M-Plane` | RFC 5277 `<create-subscription>` Event Stream | `WG4 NETCONF/YANG Server` | **PASS** | NETCONF notification subscription active |
| **`3.1.3.1`** | `M-Plane` | Supervision Watchdog Reset (30 Cycles) | `WG4 NETCONF/YANG Server` | **PASS** | 30/30 watchdog cycles maintained session alive (55s < 75s) |
| **`3.1.3.2`** | `M-Plane` | Supervision Guard-Timer Expiry Disconnect | `WG4 NETCONF/YANG Server` | **PASS** | Session automatically terminated at 76.0 s > (60 s + 15 s guard) |
| **`3.1.4.1`** | `M-Plane` | Full Operational Datastore `<get>` Retrieval | `WG4 NETCONF/YANG Server` | **PASS** | Retrieved 7 top-level WG4 YANG trees (1520 XML bytes) |
| **`3.1.4.2`** | `M-Plane` | Subtree-Filtered `<get>` Retrieval | `WG4 NETCONF/YANG Server` | **PASS** | Subtree filter isolated uplane-conf; non-matching subtree returned empty `<data/>` |
| **`3.1.5.1S`** | `M-Plane` | Alarm Notification with S-Plane (Fault ID 17) | `WG4 NETCONF/YANG Server` | **PASS** | Delivered RFC 5277 alarm-notif fault-id=17 (sync-ptp HOLDOVER) |
| **`3.1.5.1NS`** | `M-Plane` | Alarm Notification without S-Plane (Fault ID 1000) | `WG4 NETCONF/YANG Server` | **PASS** | Delivered RFC 5277 alarm-notif fault-id=1000 with splane-active=false |
| **`3.1.5.2`** | `M-Plane` | Active Alarm List `<get>` Verification | `WG4 NETCONF/YANG Server` | **PASS** | Active alarm list accurately reports fault-ids [17, 1000] |
| **`3.1.6.1`** | `M-Plane` | SFTP + SHA-256 Software Download & Install (SLOT1) | `WG4 NETCONF/YANG Server` | **PASS** | Installed verified image into inactive SLOT1 (sha256=f8db81c773f89eab...) |
| **`3.1.6.2`** | `M-Plane` | Negative Software Update Security Rejections | `WG4 NETCONF/YANG Server` | **PASS** | Rejected untrusted SFTP key, bad SHA-256, and running-slot SLOT0 overwrite |
| **`3.1.7.1`** | `M-Plane` | Atomic A/B Software Activation (No Reboot) | `WG4 NETCONF/YANG Server` | **PASS** | Marked SLOT1 active while SLOT0 remained running without OS reboot |
| **`3.1.7.2`** | `M-Plane` | Supplemental Zero-Reboot `<reset>` Slot Switchover | `WG4 NETCONF/YANG Server` | **PASS** | Switched running slot SLOT0 -> SLOT1 with O(1) epoch increment & zero OS reboot |
| **`3.1.8.1`** | `M-Plane` | NACM RBAC: sudo Account Full Privileges | `WG4 NETCONF/YANG Server` | **PASS** | sudo verified across user-mgmt, software-install, reset, and edit-config |
| **`3.1.8.2`** | `M-Plane` | NACM RBAC: nms Account Write/SW Denial | `WG4 NETCONF/YANG Server` | **PASS** | nms permitted `<get>`/logs; denied `<edit-config>` (access-denied) |
| **`3.1.8.3`** | `M-Plane` | NACM RBAC: fm-pm Account Read/Notif Scope | `WG4 NETCONF/YANG Server` | **PASS** | fm-pm permitted `<get>` & `<create-subscription>`; denied `<edit-config>` |
| **`3.1.8.4`** | `M-Plane` | NACM RBAC: swm Account SW-Lifecycle Scope | `WG4 NETCONF/YANG Server` | **PASS** | swm permitted inactive SLOT0 software install; denied U-Plane `<edit-config>` |
| **`3.1.8.5`** | `M-Plane` | NACM RBAC: smo Account Carrier & SW Control | `WG4 NETCONF/YANG Server` | **PASS** | smo permitted U-Plane carrier reconfiguration & software lifecycle |
| **`3.1.8.6`** | `M-Plane` | NACM RBAC: hybrid-odu Account U-Plane Control | `WG4 NETCONF/YANG Server` | **PASS** | hybrid-odu permitted U-Plane `<edit-config>`; denied software-activate |
| **`3.1.8.7`** | `M-Plane` | Hybrid M-Plane sudo-Only User-Admin Enforcement | `WG4 NETCONF/YANG Server` | **PASS** | Hybrid M-Plane denied user-mgmt to non-sudo smo session |
| **`3.1.8.8`** | `M-Plane` | Hierarchical M-Plane smo vs. hybrid-odu Admin Isolation | `WG4 NETCONF/YANG Server` | **PASS** | Hierarchical M-Plane granted user-mgmt to smo and denied hybrid-odu |
| **`3.1.8.9`** | `M-Plane` | SHARED-ORU-MULTI-OPERATOR Carrier Isolation | `WG4 NETCONF/YANG Server` | **PASS** | Operator-B blocked from Operator-A carrier; isolated to Operator-B eAxC 0x0201 |
| **`3.1.8.10`** | `M-Plane` | Self-Service `<change-password>` Verification | `WG4 NETCONF/YANG Server` | **PASS** | Role self-updated password & re-authenticated over SSH Call-Home |
| **`3.1.10.1`** | `M-Plane` | Runtime Single-Bitstream 20/40/100 MHz & Codec `<edit-config>` | `WG4 NETCONF/YANG Server` | **PASS** | Reconfigured 20->40->100 MHz & BFP14->AI-FH4 via O(1) epoch barrier (epoch=7) |
| **`3.1.10.2`** | `M-Plane` | Negative Invalid Carrier/Codec `<edit-config>` Rejection | `WG4 NETCONF/YANG Server` | **PASS** | Rejected 75 MHz & INVALID99 codec with atomic datastore preservation at 100 MHz |
| **`3.1.12.1`** | `M-Plane` | Host-Key-Verified SFTP Troubleshooting Log Upload | `WG4 NETCONF/YANG Server` | **PASS** | Uploaded 159 B signed troubleshooting archive; bad SFTP host key rejected |
| **`3.1.12.2`** | `M-Plane` | Host-Key-Verified SFTP Diagnostic Trace Log Upload | `WG4 NETCONF/YANG Server` | **PASS** | Uploaded 149 B trace archive (sha256=0fb5b39d3e10f036...) |
| **`3.2.2.1`** | `UC-Plane` | DL C/U-Plane T2a Reception Window, PM Counters & Out-of-Window TX Mute (20/40/100 MHz) | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | HW PM on_time=66, late=1, early=1; late/early DAC peak=0.0000/0.0000 (100% zeroed) |
| **`3.2.2.2`** | `UC-Plane` | UL C/U-Plane Ta3 Transmission Window & Sequence Continuity (20/40/100 MHz) | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | Live 4096-FFT UL 1024-QAM EVM: 20M=0.041%, 40M=0.041%, 100M=0.041% (0 sequence gaps) |
| **`3.2.3.1`** | `UC-Plane` | Full-Grid DL 1024-QAM OFDM Waveform Accuracy across 20/40/100 MHz (MTU-1500) | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | Live Silicon 4096-IFFT 1024-QAM EVM (BFP14): 20M=0.042%, 40M=0.041%, 100M=0.041% (3GPP limit 2.5%) |
| **`3.2.3.5`** | `UC-Plane` | Partial-PRB DL Allocation & Hardware Clear-on-Read Zero-Fill (20/40/100 MHz) | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | Unallocated PRB leakage: 20M=-68.98 dB, 40M=-69.32 dB, 100M=-68.62 dB; Active EVM=0.201% |
| **`3.2.3.6`** | `UC-Plane` | Absent U-Plane Symbol & Section Type 0 Idle Hardware TX Mute | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | ST0 Idle peak=0.0000, Absent-UP peak=0.0000 across 4,096 samples (HW pm_muted=4) |
| **`3.2.4.1`** | `UC-Plane` | UL 4096-FFT Demodulation & Multi-Codec MTU-1500 Packetization (UNC16/BFP14/BFP9/MuLaw8) | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | 100 MHz UL Silicon 4096-FFT + Codec EVMs: UNC16=0.041%, BFP14=0.041%, BFP9=0.226%, MuLaw8=0.984% |
| **`3.2.5.7`** | `UC-Plane` | Interleaved Resource-Block (rb=1 Even/Odd Stride) Conformance (20/40/100 MHz) | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | Odd-PRB isolation: 20M=-69.12 dB, 40M=-68.95 dB, 100M=-68.72 dB; Even-PRB EVM=0.202% |
| **`3.2.5.8.1`** | `UC-Plane` | Section Type 3 NR Short-PRACH First-Try Detection at Carrier Band Edges (PRB 0 & PRB 261) | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1 + HW PRACH Engine` | **PASS** | PRB0: pream=17/17, TA=6/6, EVM=4.94%, HW_E=932807 \| PRB261: pream=41/41, TA=11/11, EVM=4.98%, HW_E=924806 |
| **`3.2.6.1`** | `UC-Plane` | DL Multi-Codec Fronthaul Decompression (UNC16, BFP14, BFP9, MuLaw8) -> Live 4096-IFFT | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | 100 MHz 1024-QAM Silicon DL EVMs: UNC16=0.041%, BFP14=0.041%, BFP9=0.227%, MuLaw8=0.969% |
| **`3.3.2`** | `S-Plane` | ITU-T G.8275.1 State Machine & 30 s Holdover Conformance (clockClass 248->6->7->248->6) | `Live AUP-ZU3 0x88F7 HW PHC + Sub-ns PI Servo` | **PASS** | Live AUP-ZU3 0x88F7 PHC classes=[248, 6, 7, 248, 6]; 30s servo RMS=0.117 ns |
| **`3.3.3`** | `S-Plane` | 650-Capture (2,490 s) ITU-T G.8275.1 LLS-C1/C2/C3 Dynamic Wander Tracking | `Hardware-Matched Sub-ns PI Servo` | **PASS** | 650/650 captures passed: mean_freq_err=0.0623 ppb (<1.0 ppb), max_\|TE\|=0.43 ns (<1,500 ns) |
| **`6G-CATB-1`** | `6G-CatB-AI` | O-RAN WG4 Category-B Section Extension Type 11 On-Fabric Per-Symbol Beamforming | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | HW ExtType=11 BFW=0x11251657 \| Beam phase_err=0.004 deg, gain_err=0.000 dB, 1024-QAM EVM=0.049% |
| **`6G-AIFH4-2`** | `6G-CatB-AI` | Learned 4-Bit AI-FH4 (-53.6% Fronthaul vs. BFP9) Wire-Format eCPRI -> Live 4096-IFFT | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | 64-QAM AI-FH4 (13 B/PRB) Live Silicon EVMs: 20M=3.477%, 40M=3.529%, 100M=3.466% (3GPP 64-QAM limit 8.0%) |
| **`6G-GANDPD-3`** | `6G-CatB-AI` | Integrated On-Fabric 4096-IFFT -> Soft-CFR -> 24-Tap WL-DVR24 GaN PA Linearization | `Live AUP-ZU3 Silicon + APA_200MHz GaN PA Twin` | **PASS** | Live 100 MHz 4096-IFFT+WL-DVR24 RMS=0.563 \| Post-GaN ACLR=-45.8 dBc, EVM=0.871%, -61.24% PA DC Power |
| **`6G-FR3-AIODU-4`** | `6G-CatB-AI` | FR3 7.8 GHz Split-7.2x UL I/Q Whitener + RTX 4070 ONNX GPU Neural PUSCH O-DU | `Live AUP-ZU3 + RTX 4070 CUDAExecutionProvider` | **PASS** | 4b AI-FH4 + Neural O-DU BLER@7dB=0.0688 vs. 9b BFP9+LMMSE=0.9812 (1.709 ms/slot) |

</details>

---

## 7. AI Fronthaul Compression & GPU Neural Receiver Results

![Fronthaul IQ Payload Compression Impact](docs/figures/showcase_03_fronthaul_compression_impact.png)

Fronthaul bandwidth is a primary bottleneck in 6G massive-MIMO and AI-RAN deployments. By co-designing an on-fabric `Q2.13` conjugate I/Q whitener + learned 4-bit block non-uniform codec (**`AI-FH4`**, experimental `udCompMeth = 0xF`) on the FPGA O-RU with a 2D-ResNet **`PUSCHNeuralReceiverODU`** running in `1.71 ms/slot` via ONNX Runtime (`CUDAExecutionProvider`) on an NVIDIA RTX 4070 O-DU, the system reduces per-PRB IQ payload bits by **`53.6%`** relative to standard `BFP9` while outperforming `9-bit BFP9 + LMMSE` on `5G NR LDPC` `64-QAM` PUSCH.

| Fronthaul Codec | I/Q Width | IQ Payload Bits / PRB / Port | 135-PRB Symbol Payload (`4 Ports`) | `4T4R` `100 MHz` Line Rate (w/ Headers) | IQ Reduction vs. `BFP9` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `FP16` (`UNC16`) | `16-bit` | `384 bits` | `6,352 B` | `11.35 Gbps` | `+71.4%` |
| `BFP14` | `14-bit` | `344 bits` | `5,692 B` | `10.17 Gbps` | `+53.6%` |
| **`BFP9` (Standard)** | `9-bit` | **`224 bits`** | `3,712 B` | `6.62 Gbps` | `Baseline (0.0%)` |
| `BFP6` | `6-bit` | `152 bits` | `2,524 B` | `4.49 Gbps` | `-32.1%` |
| **`AI-FH4` (Experimental)** | **`4-bit`** | **`104 bits`** | **`1,732 B`** | **`3.08 Gbps`** | **`-53.6%` (`2.15×`)** |

### Simulated `7.80 GHz` 5G NR LDPC `64-QAM` PUSCH BLER (`NVIDIA Sionna PHY v2.2.1` + `RTX 4070` ONNX O-DU)

| Per-Rx SNR | Info Bits Tested | `Naive BFP4 + LMMSE` (`104 b/PRB`) | `Unwhitened BFP4 + NeuralODU` | `Standard BFP9 + LMMSE` (`224 b/PRB`) | **`AI-O-RU (AI-FH4) + NeuralODU` (`104 b/PRB`)** | `Ideal FP16 + NeuralODU` (`384 b/PRB`) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `5.5 dB` | `1,105,920` | `1.00000` | `1.00000` | `1.00000` | **`0.99687`** | `0.98438` |
| `7.0 dB` | `1,105,920` | `1.00000` | `0.67188` | `0.98125` | **`0.06875`** | `0.03125` |
| `8.5 dB` | `1,105,920` | `0.41563` | `0.01562` | `0.15625` | **`0.00000`** | `0.00000` |
| `10.0 dB` | `1,105,920` | `0.01250` | `0.00000` | `0.00313` | **`0.00000`** | `0.00000` |
| `11.5 dB` | `1,105,920` | `0.00000` | `0.00000` | `0.00313` | **`0.00000`** | `0.00000` |

<details>
<summary><b>Click to view detailed IEEE 300-DPI Sionna RT Sector Calibration & PUSCH BLER Waterfall Figures (<code>fig2</code> & <code>fig3</code>)</b></summary>

![Sionna RT Sector Calibration & Split-7.2x Fronthaul Rates](docs/figures/fig2_sionna_rt_and_split7p2x_ecpri.png)

![UL Sionna 5G NR LDPC PUSCH BLER Waterfall](docs/figures/fig3_ul_sionna_pusch_neural_odu_bler.png)

</details>

---

## 8. RF Energy Efficiency & `7.80 GHz` FR3 Antenna Co-Design

![Green Radio Projected 4T4R PA DC Power Savings](docs/figures/showcase_04_green_radio_energy_savings.png)

Power amplifiers dominate Radio Unit energy consumption. Driving a measurement-calibrated GaN PA behavioral twin (fitted to physical `3.5 GHz` `OpenDPDv2 APA_200MHz` Ampleon GaN PA measurements at `41.5 dBm` average output power and `68 °C` thermal operating point) near compression boosts drain efficiency from `11.28%` to `29.09%`, while our on-fabric `Q2.13` Soft-CFR + `24-tap WL-DVR24` digital predistorter restores 3GPP TS 38.104 `256-QAM` spectral and EVM compliance. *Note: Power figures reflect modeled `4T4R` PA DC consumption, not measured total O-RU wall power.*

| Downlink `4T4R` PA Configuration (`41.5 dBm/port` = `56.5 W` Modeled RF) | PA Drain Eff. | Modeled `4T4R` PA DC Power | RMS EVM (`< 3.5%`) | Worst ACLR (`< -45 dBc`) | NMSE | 3GPP `256-QAM` Mask |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| 1. Conventional Backed-Off PA (`-14 dB` BO, No CFR/DPD) | `11.28%` | `501.1 W` | `0.77%` | `-50.21 dBc` | `-23.52 dB` | **256-QAM PASS** |
| 2. High-Efficiency PA without DPD (`68 °C`) | `29.09%` | `194.2 W` | `5.84%` | `-32.22 dBc` | `-20.84 dB` | **FAIL** |
| 3. **Open-6G AI-O-RU `Q2.13` (`BFP9` + Soft-CFR + `WL-DVR24`)** | **`29.09%`** | **`194.2 W` (`-61.2%`)** | **`0.87%`** | **`-45.80 dBc`** | **`-38.51 dB`** | **256-QAM PASS** |
| 4. **Open-6G AI-O-RU `Q2.13` (`BFP6` `[-32% FH]` + `WL-DVR24`)** | **`29.09%`** | **`194.2 W` (`-61.2%`)** | **`2.67%`** | **`-45.86 dBc`** | **`-31.32 dB`** | **256-QAM PASS** |
| 5. Open-6G AI-O-RU `Q2.13` (`4b AI-FH4` `[-53.6% FH, 64-QAM]`) | `29.09%` | `194.2 W` (`-61.2%`) | `7.06%` | `-45.73 dBc` | `-22.90 dB` | **64-QAM PASS** |

<details>
<summary><b>Click to view Full-Wave Ansys HFSS <code>7.80 GHz</code> 8-Port (<code>4T4R</code> Dual-Pol) O-RU Subarray & GaN PA Spectrum Figures (<code>fig1</code> & <code>fig4</code>)</b></summary>

![HFSS 7.80 GHz 4T4R O-RU Panel](docs/figures/fig1_hfss_oru_4t4r_7p8ghz.png)

- **Ansys HFSS 2025 R2 `7.80 GHz` 8-Port Dual-Pol Subarray:** `30-mil` Rogers `RO4350B` (`0.50 lambda_0 = 19.22 mm` pitch), `|S21| = -21.22 dB` co-pol coupling, `|S51| = -26.28 dB` cross-pol isolation, multiport passivity `sigma_max(S) = 0.92454 < 1.0` across `7.40–8.20 GHz`.

![DL Green O-RU GaN PA Spectrum & Power](docs/figures/fig4_dl_green_oru_pa_spectrum_power.png)

</details>

---

## 9. Reproduction Instructions, Scope & Limitations

### Explicit Measurement vs. Simulation Boundaries

| Subsystem | Provenance Label | Physical Scope & Boundary Qualification |
| :--- | :--- | :--- |
| **Digital 4-Plane WG4 + `4096-FFT` + `AI_ORU_7P2X_DUT`** | `[MEASURED ZYNQ ULTRASCALE+ SILICON]` | Live **Real Digital AUP-ZU3 (`XCZU3EG-2SFVC784E`)** MPSoC (`CSU_IDCODE = 0x14710093`, `PL_SIG = 0x06077202`). `XCZU3EG` is a digital MPSoC without integrated RFSoC DACs/ADCs or a `25G` SFP28 optical cage; wire-format IEEE 802.3/VLAN/eCPRI/PTP frames (`0x8100/0xAEFE/0x88F7`) stream byte-exact over 128-bit AXI4-Stream DMA (`150.0 MHz = 19.2 Gbps`) through live PL silicon (`oran_wg4_allplanes_subsys` + `xfft:9.1` + `AI_ORU_7P2X_DUT`). |
| **Third-Party `OCUDU` / `Wireshark` / `pyang` Interop** | `[PACKET & SILICON INTEROP VERIFIED]` | Packet-level wire-format and AXI-DMA FPGA silicon interoperability against unmodified `OCUDU v26.12.0` (`lib/ofh`), `Wireshark tshark 4.2.2`, and `IETF pyang 2.7.1 --strict --lint` — not formal OTIC certification. |
| **5G NR PUSCH & GPU Neural O-DU** | `[SIMULATED — SIONNA PHY/RT 2.2.1 + ONNX GPU]` | Official `LDPC5GEncoder`/`LDPC5GDecoder` + 2D-ResNet neural receiver benchmarked on an `NVIDIA RTX 4070` (`CUDAExecutionProvider`). |
| **GaN PA Behavioral Twin** | `[MEASUREMENT-CALIBRATED PA MODEL]` | Behavioral model calibrated on physical `3.5 GHz` `OpenDPDv2 APA_200MHz` Ampleon GaN PA captures (`41.5 dBm`); projected `61.2%` power cut applies to modeled `4T4R` PA DC power, and no physical `7.80 GHz` over-the-air RF front-end is claimed. |
| **`7.80 GHz` `4T4R` O-RU Antenna Array** | `[SIMULATED — ANSYS HFSS 2025 R2]` | Full-wave 3D FEM 8-port S-parameters (`161` points, `7.4–8.2 GHz`, `.s8p` + `.npz` committed for license-free reproduction). |

### Repository Layout & Clean-Clone Quick Start

```text
open-6g-ai-oru-7p2x/
├── src/open6g_ai_oru/            # Installable v2.2 Python package (WG4 M/S/C/U-Planes, RFC 6241, Low-PHY, AI-FH4, Neural O-DU)
├── sw_mplane_yang/               # RFC 7950/8407 pyang --strict --lint compliant O-RAN WG4 v17.0 + o-ran-ai-oru-ext YANG 1.1
├── 01_hfss_oru_panel/            # Ansys HFSS 2025 R2 7.80 GHz 8-port (4T4R dual-pol) panel + committed .s8p/.npz
├── 02_sionna_odu_7p2x/           # OpenUSD scene, Sionna RT AD, Sionna PHY 5G LDPC + ONNX GPU O-DU, Green PA benchmark
├── 03_simulink_rtl/              # Programmatic MATLAB R2025a Simulink 14-stage II=1 model + generated Verilog RTL
├── 04_fpga_hil/                  # On-fabric 4-plane WG4 + xfft:9.1 RTL, xsim TB, Vivado TCL, AUP-ZU3 HIL, & .pcap goldens
├── 05_figures_audit/             # Blender 5.2 Cycles flagship cover, NVIDIA Aerial showcase graphics, & IEEE 300-DPI generators
├── 06_blender_60s_film/          # 60-second (1,440-frame) 1080p Blender 5.2 Cycles RTX OptiX showcase pipeline
├── docs/figures/                 # 6 NVIDIA Aerial showcase graphics (showcase_01..06) + 7 detailed 300-DPI IEEE figures
└── tests/                        # 43-test WG4 suite, OCUDU/srsRAN C++17 CLI + Wireshark/pyang audit, & 7-stage offline verifier
```

```bash
pip install -e .
pyang --strict --canonical --lint sw_mplane_yang/*.yang
python tests/verify_open6g_ai_oru_end_to_end.py
```

---

## 10. License

Apache License 2.0 — Copyright (c) 2026 Fidel Makatia.

---

<!-- NVIDIA_AERIAL_VALIDATION_START -->
## Official NVIDIA Aerial Ecosystem Validation (`gpu3gppchan` · `aerial-lls` · `aerial-sls`)

In addition to site-specific **NVIDIA Sionna RT** ray tracing and live **Real Digital `AUP-ZU3` (`XCZU3EG`)** FPGA silicon verification, this repository is validated end-to-end against NVIDIA's official **Aerial CUDA-Accelerated RAN** Python simulation suite on **`NVIDIA GeForce RTX 4070 Laptop GPU` (`PyTorch 2.16.0+cu135`)**:

![Official NVIDIA Aerial Ecosystem Validation](docs/figures/nvidia_aerial_ecosystem_validation.png)

| NVIDIA Aerial Library | Validation Scope (`7.80 GHz`, `30 km/h`) | Baseline Result | Proposed Hardware-Aware Result | Verified Status |
| :--- | :--- | :--- | :--- | :--- |
| **[`gpu3gppchan` (`v0.1.7`)](https://github.com/NVIDIA/aerial-cuda-accelerated-ran)** | Standardized 3GPP TR 38.901 `CDL-C` (`100 ns`, $f_d = 216.8\text{ Hz}$, $\mu = 2$) @ `22 dB` SNR | `7.0243` (`Unlinearized BFP6 Fronthaul`) | **`20.7064`** (`Split-7.2x AI-FH4 + Q2.13 DPD (104b)`) | `Post-ZF MU-MIMO SINR_dB (higher better)` |
| **[`aerial-lls` (`v0.1.0`)](https://docs.nvidia.com/aerial/lls/overview)** | Official `cuPHY` Link-Level `PUSCH` (`7018`) & `PDSCH` (`3001`) + `Q2.13` Fixed-Point Grid Audit on `cuda:0` | `PUSCH` `0 / 32` bit err | **`PDSCH` `0` detect err · `Q2.13` EVM = `0.0027%`** | `100% cuPHY Pass` |
| **[`aerial-sls` (`v0.1.0`)](https://docs.nvidia.com/aerial/sls/index)** | Multi-Cell (`3` Cells, `24` UEs, `2×2` UPA) Scheduling + `dump_lls()` Bridge | `0.385 Gbps/cell` (`49.7 Mbps` med UE) | **`0.607 Gbps/cell` (`+57.4%`, `60.0 Mbps` med UE)** | `SLS→LLS Bridge (30 allocs)` |

```powershell
pip install aerial-lls aerial-sls gpu3gppchan --extra-index-url https://download.pytorch.org/whl/cu135
python aerial_validation/run_nvidia_aerial_benchmark.py
python tests/test_nvidia_aerial_validation.py
```
<!-- NVIDIA_AERIAL_VALIDATION_END -->
