# Open-6G AI-O-RU v2.1 (`open-6g-ai-oru-7p2x`)

**A Full 4-Plane (`U-Plane + C-Plane + S-Plane + M-Plane`) O-RAN WG4 Standards-Compliant (`CUS.0-R004-v17.01`, `MP.0-v15.00`, `CONF.0-R004-v11.00`) Category-B & AI-Native `7.80 GHz` 6G FR3 Digital O-RU Verified on Live Zynq UltraScale+ Silicon (`AUP-ZU3`) and Interoperable Out-of-the-Box with Upstream Linux Foundation `OCUDU` (`srsRAN Project`), Official `Wireshark` (`oran_fh_cus`), and `IETF pyang --strict`, Co-Designed with On-Fabric `4096-FFT` Low-PHY, `24-Tap WL-DVR24` GaN PA DPD, NVIDIA Sionna PHY (`5G NR LDPC`), Sionna RT CUDA AD, and an ONNX GPU Neural O-DU**

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![O-RAN WG4](https://img.shields.io/badge/O--RAN_WG4_v17.01_%2F_CONF_v11.00-43%2F43_Tests_PASS_(4--Plane_Cat--B_%2B_AI)-0057B8.svg)](#2-head-to-head-comparison-with-sota-open-source-o-rus--43-test-wg4-conformance-campaign)
[![Third-Party Interop](https://img.shields.io/badge/Upstream_Interop-OCUDU_(srsRAN)_9%2F9_%7C_Wireshark_0_Err_%7C_pyang_--strict-009E73.svg)](#7-third-party-community--industry-interoperability-validation-ocudu--srsran--wireshark--ietf-pyang)
[![NVIDIA Sionna](https://img.shields.io/badge/NVIDIA-Sionna_PHY_%2B_RT_v2.2.1_%2B_ONNX_GPU_O--DU-76B900.svg)](#4-uplink-co-design-4-bit-ai-fh4-o-ru--nvidia-sionna-5g-nr-ldpc-gpu-neural-o-du)
[![AMD Zynq UltraScale+](https://img.shields.io/badge/Silicon_Verified-Real_Digital_AUP--ZU3_(XCZU3EG_%40_150_MHz)-E01A4F.svg)](#6-live-zynq-ultrascale-silicon-verification--ps-vs-pl-c-plane-offload-ablation)

![Open-6G AI-O-RU v2.0 60-Second Showcase Preview](docs/video/open6g_ai_oru_7p2x_preview.gif)

> **Full 60-Second `1920x1080` Blender 5.2 Cycles RTX OptiX Showcase Film:** Attached as a full-bitrate master asset (`open6g_ai_oru_wg4_v2_aup_zu3_60s_1080p.mp4`) on [**GitHub Release `v2.0.0`**](https://github.com/fidel-makatia/open-6g-ai-oru-7p2x/releases/tag/v2.0.0).

---

## Executive Summary & What's New in `v2.1.0`

Open-source O-RAN Split-7.2x Radio Units have historically forced researchers to choose between **standards-compliant 5G NR Category-A protocol/low-PHY stacks** (e.g., UCSD's **SORU**, `arXiv:2612.09502`) that lack Category-B beamforming, learned sub-8-bit fronthaul compression, and nonlinear GaN PA digital predistortion, OR **AI-RAN / DPD accelerators** that omit full wire-format O-RAN WG4 4-plane termination and `4096-point` Low-PHY OFDM/PRACH hardware.

**`open-6g-ai-oru-7p2x` `v2.1.0` unifies both worlds in a single `150.0 MHz` timing-closed Zynq UltraScale+ (`XCZU3EG`) FPGA architecture — now verified end-to-end against unmodified third-party upstream community & industry tools (`Linux Foundation OCUDU / srsRAN Project`, `Wireshark 4.2.2`, and `IETF pyang 2.7.1 --strict --lint`):**
1. **Full 4-Plane O-RAN WG4 Standards Stack (`O-RAN.WG4.CUS.0-R004-v17.01`, `MP.0-v15.00`, `CONF.0-R004-v11.00`):**
   - **On-Fabric S-Plane (`EtherType 0x88F7`):** Hardware IEEE 1588v2 L2 PTP ingress timestamper, 96-bit (`64b ns + 32b 2^-32 ns`) fractional-NCO PHC, ITU-T G.8275.1 (`domain=24`, `clockClass 248 -> 6 -> 7 -> 248 -> 6`) 30 s holdover state machine (`0.117 ns` RMS), and 650-capture (`2,490 s`) LLS-C1/C2/C3 dynamic wander tracking (`0.0623 ppb < 1.0 ppb`).
   - **On-Fabric C-Plane (`0x8100 VLAN + 0xAEFE eCPRI msgType 0x02`):** Zero-CPU PL parser for Section Types **`0` (Idle/Guard)**, **`1` (DL/UL + Category-B `Section Extension Type 11` Per-Symbol Complex Beamforming Weights)**, and **`3` (NR `139`-Length Zadoff-Chu Short-PRACH)**, with hardware `T2a`/`Ta3` Delay-Management (`DLM`) Early/On-Time/Late window enforcement, WG4 PM counters, `O(1)` M-Plane epoch invalidation, and a 128-slot BRAM Grant Pacer.
   - **On-Fabric U-Plane & Unified `4096-Point` Low-PHY (`msgType 0x00` & `0x04` + Xilinx `xfft:9.1`):** Single-bitstream runtime `20 / 40 / 100 MHz` (`51 / 106 / 273 PRBs`) multi-fragment `MTU-1500` segmentation/reassembly across **5 codecs (`UNC16`, `BFP14`, `BFP9`, `MuLaw8`, and `4-Bit AI-FH4`)**, zero-cycle `READ_FIRST` clear-on-read Partial-PRB Zero-Fill (`-68.62 dB` unallocated leakage), `rb=1` interleaved PRB stride (`-68.72 dB` odd-PRB isolation), hardware Late/Absent/`ST0` TX Mute (`0.000` DAC peak), hardware `4096-IFFT/FFT` (`100 MHz` `1024-QAM` silicon EVM `0.041%` DL / `0.041%` UL), and on-fabric `ST3 PRACH` subband peak/energy detection at both band edges (`PRB 0` & `PRB 261`).
   - **28-Test RFC 6241 / RFC 5277 / RFC 8341 NETCONF/YANG M-Plane Server (`sw_mplane_yang/*.yang`):** IPv4/SSH Call-Home, 30-cycle supervision watchdog + guard-timer disconnect, alarms `17` & `1000`, host-key-verified SFTP + SHA-256 atomic A/B (`SLOT0`/`SLOT1`) zero-reboot software activation, 6-role Hybrid/Hierarchical NACM RBAC + `SHARED-ORU-MULTI-OPERATOR`, and SFTP log uploads.
2. **6G Category-B, AI-Native Split-7.2x, & Green GaN PA DPD Capabilities (Unsolved in `SORU` §6 Future Work):**
   - **Learned `4-Bit AI-FH4` (`104 b/PRB`, `-53.6%` vs. `BFP9`) + Conjugate I/Q Whitener + RTX 4070 ONNX GPU `PUSCHNeuralReceiverODU` (`1.71 ms/slot`):** Outperforms classical `9-bit BFP9 + LMMSE` on `7.80 GHz` `5G NR LDPC` `64-QAM` PUSCH (`6.88%` vs. `98.13%` BLER at `7.0 dB` SNR).
   - **Integrated `4096-IFFT -> Soft-CFR -> 24-Tap WL-DVR24` GaN PA Linearizer:** Cuts `4T4R` O-RU PA DC power by **`61.2%` (`-306.9 W`)** while meeting 3GPP TS 38.104 `256-QAM` masks (`0.87%` EVM, `-45.80 dBc` ACLR).

### Explicit Measurement vs. Simulation Boundaries

| Subsystem | Provenance Domain Label | Physical Scope & Boundary Qualification |
| :--- | :--- | :--- |
| **Digital 4-Plane WG4 + `4096-FFT` + `AI_ORU_7P2X_DUT`** | `[MEASURED ZYNQ ULTRASCALE+ SILICON]` | Live **Real Digital AUP-ZU3 (`XCZU3EG-2SFVC784E`)** MPSoC (`CSU_IDCODE = 0x14710093`, `PL_SIG = 0x06077202`). `XCZU3EG` is a digital MPSoC without RFSoC DACs/ADCs or a physical `25G` SFP28 cage; wire-format IEEE 802.3/VLAN/eCPRI/PTP frames (`0x8100/0xAEFE/0x88F7`) stream byte-exact over 128-bit AXI4-Stream DMA (`150.0 MHz = 19.2 Gbps`) through live PL silicon (`oran_wg4_allplanes_subsys` + `xfft:9.1` + `AI_ORU_7P2X_DUT`). |
| **7.80 GHz 4T4R O-RU Panel** | `[SIMULATED — ANSYS HFSS 2025 R2]` | Full-wave 3D FEM 8-port S-parameters (`161` points, `7.4–8.2 GHz`, `.s8p` + `.npz` committed). |
| **5G NR PUSCH & GPU Neural O-DU** | `[SIMULATED — SIONNA PHY/RT 2.2.1 + ONNX GPU]` | Official `LDPC5GEncoder`/`LDPC5GDecoder` + `NVlabs/neural_rx`-architecture 2D ResNet benchmarked on `RTX 4070` (`CUDAExecutionProvider`). |
| **GaN PA Behavioral Twin** | `[MEASUREMENT-CALIBRATED RFTWIN6G]` | Calibrated on physical `3.5 GHz` `OpenDPDv2 APA_200MHz` Ampleon GaN PA measurements (`41.5 dBm`) with `68°C` thermal drift & I/Q mismatch. No physical `7.80 GHz` OTA RF front-end is claimed. |

---

## 1. Full-Wave Ansys HFSS `7.80 GHz` 8-Port (`2x2` Dual-Pol `4T4R`) O-RU Subarray Panel

![HFSS 7.80 GHz 4T4R O-RU Panel](docs/figures/fig1_hfss_oru_4t4r_7p8ghz.png)

- **Substrate & Mechanical Stackup:** `30-mil` (`0.762 mm`) Rogers `RO4350B` (`epsilon_r = 3.66`, `tan delta = 0.0037`) on an outdoor finned aluminum heatsink (`0.50 lambda_0 = 19.22 mm` pitch at `7.80 GHz`).
- **8-Port Dual-Polarized Feed Network:** `|S21| = -21.22 dB` co-pol mutual coupling, **`|S51| = -26.28 dB` cross-pol isolation**, **`sigma_max(S) = 0.92454 < 1.0`** across `7.40–8.20 GHz`.

---

## 2. Head-to-Head Comparison with SOTA Open-Source O-RUs & 43-Test WG4 Conformance Campaign

| Feature / O-RAN WG4 Capability | `ProtO-RU` (`2024`) | `Duranta` (`2025`) | `uhd-rfsoc` (`2026`) | **UCSD `SORU` (`arXiv:2612.09502`, `2026`)** | **`Open-6G AI-O-RU v2.0` (Ours)** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Open-Source RTL & Host Stack** | Partial (closed HLS) | Software (`gpufft`) | Partial | **Full (`Siderix` -> SV + Rust)** | **Full (Simulink HDL + Verilog + Python/C + YANG)** |
| **U-Plane Codecs** | `UNC16` | `BFP9` | `UNC16` | `UNC16`, `BFP14`, `BFP9`, `MuLaw8` | **`UNC16`, `BFP14`, `BFP9`, `MuLaw8`, + `4-Bit AI-FH4`** |
| **On-Fabric PL C-Plane Termination** | Partial | No (CPU) | No | **`ST0`, `ST1`, `ST3` (`Category-A` only)** | **`ST0`, `ST1`, `ST3` + `ExtType=11` (`Category-B`!)** |
| **On-Fabric `4096-FFT` Low-PHY (`20/40/100 MHz`)** | Fixed BW | GPU | Fixed BW | **Single-Bitstream `20/40/100 MHz` (`1024-QAM`)** | **Single-Bitstream `20/40/100 MHz` (`xfft:9.1`, `1024-QAM`)** |
| **S-Plane IEEE 1588v2 (`0x88F7`, ITU-T G.8275.1)** | External | External | No | **Sub-ns PHC + 30 s Holdover (`3.3.2`, `3.3.3`)** | **On-Fabric `0x88F7` 96b PHC + 650-Capture LLS-C1 (`0.06 ppb`)** |
| **M-Plane RFC 6241 / 5277 NETCONF/YANG** | No | No | No | **28 WG4 Tests (Call-Home, A/B SW, 6-Role RBAC)** | **28 WG4 Tests + `o-ran-ai-oru-ext.yang` (`28/28 PASS`)** |
| **O-RAN.WG4.CONF.0-R004-v11.00 Non-FDD Score** | Not reported | Not reported | Not reported | **`39 / 39` Non-FDD WG4 Tests** | **`39 / 39` WG4 + `4 / 4` 6G Cat-B/AI/DPD (`43 / 43 PASS`)** |
| **6G FR3 (`7.8 GHz`) Full-Wave EM + Sionna RT AD** | No | No | No | No (FR1 `3.5 GHz` Sub-6 only) | **Yes (8-Port HFSS + `+2.46 dB` CUDA `dr.backward()`)** |
| **On-Fabric GaN PA CFR + `24-Tap WL-DVR24` DPD** | No | No | No | **No** (listed as §6 Future Work) | **Yes (`-61.2%` PA DC Power, `-45.8 dBc` ACLR, `0.87%` EVM)** |
| **Co-Designed GPU Neural PUSCH O-DU (`AI-RAN`)** | No | No | No | **No** (classical srsRAN LMMSE) | **Yes (`RTX 4070` ONNX `1.71 ms/slot`, `-53.6%` Fronthaul)** |
| **Physical Hardware Venue** | RFSoC `4x2` (OTA) | Jetson + NIC | RFSoC `4x2` (OTA) | **RFSoC `ZCU216` / `4x2` (`25G` SFP28 + OTA RF)** | **Digital MPSoC `AUP-ZU3` (`XCZU3EG` @ `150 MHz` AXI-DMA)** |

### Complete 43-Test O-RAN WG4 (`CONF.0-R004-v11.00`) + 6G Category-B / AI Conformance Matrix (`43 / 43 PASS`)

<details>
<summary><b>Click to expand all 43 Verified Conformance Test IDs (`28 M-Plane + 9 Live-Silicon UC-Plane + 2 S-Plane + 4 6G Cat-B/AI/DPD`)</b> (full artifact: <code>04_fpga_hil/export/oran_wg4_43test_conformance_matrix.csv</code>)</summary>

| Test ID | Plane | Conformance Test Title | Execution Venue | Result | Measured Evidence |
| :--- | :---: | :--- | :--- | :---: | :--- |
| **`3.1.1.1`** | `M-Plane` | IPv4 & SSH Call-Home Connection Establishment | `WG4 NETCONF/YANG Server` | **PASS** | Authenticated session_id=101; untrusted SSH fingerprint rejected (ssh-host-key-mismatch) |
| **`3.1.1.2`** | `M-Plane` | NETCONF RFC 6241 <hello> Capability Exchange | `WG4 NETCONF/YANG Server` | **PASS** | Advertised O-RAN WG4 v17.0 + ai-oru-ext:2.0 YANG capabilities; malformed <hello> rejected |
| **`3.1.2.1`** | `M-Plane` | RFC 5277 <create-subscription> Event Stream | `WG4 NETCONF/YANG Server` | **PASS** | NETCONF notification subscription active |
| **`3.1.3.1`** | `M-Plane` | Supervision Watchdog Reset (30 Cycles) | `WG4 NETCONF/YANG Server` | **PASS** | 30/30 watchdog cycles maintained session alive (55s < 75s) |
| **`3.1.3.2`** | `M-Plane` | Supervision Guard-Timer Expiry Disconnect | `WG4 NETCONF/YANG Server` | **PASS** | Session automatically terminated at 76.0 s > (60 s + 15 s guard) |
| **`3.1.4.1`** | `M-Plane` | Full Operational Datastore <get> Retrieval | `WG4 NETCONF/YANG Server` | **PASS** | Retrieved 7 top-level WG4 YANG trees (1520 XML bytes) |
| **`3.1.4.2`** | `M-Plane` | Subtree-Filtered <get> Retrieval | `WG4 NETCONF/YANG Server` | **PASS** | Subtree filter isolated uplane-conf; non-matching subtree returned empty <data/> |
| **`3.1.5.1S`** | `M-Plane` | Alarm Notification with S-Plane (Fault ID 17) | `WG4 NETCONF/YANG Server` | **PASS** | Delivered RFC 5277 alarm-notif fault-id=17 (sync-ptp HOLDOVER) |
| **`3.1.5.1NS`** | `M-Plane` | Alarm Notification without S-Plane (Fault ID 1000) | `WG4 NETCONF/YANG Server` | **PASS** | Delivered RFC 5277 alarm-notif fault-id=1000 with splane-active=false |
| **`3.1.5.2`** | `M-Plane` | Active Alarm List <get> Verification | `WG4 NETCONF/YANG Server` | **PASS** | Active alarm list accurately reports fault-ids [17, 1000] |
| **`3.1.6.1`** | `M-Plane` | SFTP + SHA-256 Software Download & Install (SLOT1) | `WG4 NETCONF/YANG Server` | **PASS** | Installed verified image into inactive SLOT1 (sha256=f8db81c773f89eab...) |
| **`3.1.6.2`** | `M-Plane` | Negative Software Update Security Rejections | `WG4 NETCONF/YANG Server` | **PASS** | Rejected untrusted SFTP key, bad SHA-256, and running-slot SLOT0 overwrite |
| **`3.1.7.1`** | `M-Plane` | Atomic A/B Software Activation (No Reboot) | `WG4 NETCONF/YANG Server` | **PASS** | Marked SLOT1 active while SLOT0 remained running without OS reboot |
| **`3.1.7.2`** | `M-Plane` | Supplemental Zero-Reboot <reset> Slot Switchover | `WG4 NETCONF/YANG Server` | **PASS** | Switched running slot SLOT0 -> SLOT1 with O(1) epoch increment & zero OS reboot |
| **`3.1.8.1`** | `M-Plane` | NACM RBAC: sudo Account Full Privileges | `WG4 NETCONF/YANG Server` | **PASS** | sudo verified across user-mgmt, software-install, reset, and edit-config |
| **`3.1.8.2`** | `M-Plane` | NACM RBAC: nms Account Write/SW Denial | `WG4 NETCONF/YANG Server` | **PASS** | nms permitted <get>/logs; denied <edit-config> (access-denied) |
| **`3.1.8.3`** | `M-Plane` | NACM RBAC: fm-pm Account Read/Notif Scope | `WG4 NETCONF/YANG Server` | **PASS** | fm-pm permitted <get> & <create-subscription>; denied <edit-config> |
| **`3.1.8.4`** | `M-Plane` | NACM RBAC: swm Account SW-Lifecycle Scope | `WG4 NETCONF/YANG Server` | **PASS** | swm permitted inactive SLOT0 software install; denied U-Plane <edit-config> |
| **`3.1.8.5`** | `M-Plane` | NACM RBAC: smo Account Carrier & SW Control | `WG4 NETCONF/YANG Server` | **PASS** | smo permitted U-Plane carrier reconfiguration & software lifecycle |
| **`3.1.8.6`** | `M-Plane` | NACM RBAC: hybrid-odu Account U-Plane Control | `WG4 NETCONF/YANG Server` | **PASS** | hybrid-odu permitted U-Plane <edit-config>; denied software-activate |
| **`3.1.8.7`** | `M-Plane` | Hybrid M-Plane sudo-Only User-Admin Enforcement | `WG4 NETCONF/YANG Server` | **PASS** | Hybrid M-Plane denied user-mgmt to non-sudo smo session |
| **`3.1.8.8`** | `M-Plane` | Hierarchical M-Plane smo vs. hybrid-odu Admin Isolation | `WG4 NETCONF/YANG Server` | **PASS** | Hierarchical M-Plane granted user-mgmt to smo and denied hybrid-odu |
| **`3.1.8.9`** | `M-Plane` | SHARED-ORU-MULTI-OPERATOR Carrier Isolation | `WG4 NETCONF/YANG Server` | **PASS** | Operator-B blocked from Operator-A carrier; isolated to Operator-B eAxC 0x0201 |
| **`3.1.8.10`** | `M-Plane` | Self-Service <change-password> Verification | `WG4 NETCONF/YANG Server` | **PASS** | Role self-updated password & re-authenticated over SSH Call-Home |
| **`3.1.10.1`** | `M-Plane` | Runtime Single-Bitstream 20/40/100 MHz & Codec <edit-config> | `WG4 NETCONF/YANG Server` | **PASS** | Reconfigured 20->40->100 MHz & BFP14->AI-FH4 via O(1) epoch barrier (epoch=7) |
| **`3.1.10.2`** | `M-Plane` | Negative Invalid Carrier/Codec <edit-config> Rejection | `WG4 NETCONF/YANG Server` | **PASS** | Rejected 75 MHz & INVALID99 codec with atomic datastore preservation at 100 MHz |
| **`3.1.12.1`** | `M-Plane` | Host-Key-Verified SFTP Troubleshooting Log Upload | `WG4 NETCONF/YANG Server` | **PASS** | Uploaded 159 B signed troubleshooting archive; bad SFTP host key rejected |
| **`3.1.12.2`** | `M-Plane` | Host-Key-Verified SFTP Diagnostic Trace Log Upload | `WG4 NETCONF/YANG Server` | **PASS** | Uploaded 149 B trace archive (sha256=0fb5b39d3e10f036...) |
| **`3.2.2.1`** | `UC-Plane` | DL C/U-Plane T2a Reception Window, PM Counters & Out-of-Window TX Mute (20/40/100 MHz) | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | HW PM on_time=66, late=1, early=1; late/early DAC peak=0.0000/0.0000 (100% zeroed) |
| **`3.2.2.2`** | `UC-Plane` | UL C/U-Plane Ta3 Transmission Window & Sequence Continuity (20/40/100 MHz) | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | Live 4096-FFT UL 1024-QAM EVM: 20M=0.041%, 40M=0.041%, 100M=0.041% (0 sequence gaps) |
| **`3.2.3.1`** | `UC-Plane` | Full-Grid DL 1024-QAM OFDM Waveform Accuracy across 20/40/100 MHz (MTU-1500) | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | Live Silicon 4096-IFFT 1024-QAM EVM (BFP14): 20M=0.042%, 40M=0.041%, 100M=0.041% (3GPP limit 2.5%) |
| **`3.2.3.5`** | `UC-Plane` | Partial-PRB DL Allocation & Hardware Clear-on-Read Zero-Fill (20/40/100 MHz) | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | Unallocated PRB leakage: 20M=-68.98 dB, 40M=-69.32 dB, 100M=-68.62 dB; Active EVM=0.201% |
| **`3.2.3.6`** | `UC-Plane` | Absent U-Plane Symbol & Section Type 0 Idle Hardware TX Mute | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | ST0 Idle peak=0.0000, Absent-UP peak=0.0000 across 4,096 samples (HW pm_muted=4) |
| **`3.2.4.1`** | `UC-Plane` | UL 4096-FFT Demodulation & Multi-Codec MTU-1500 Packetization (UNC16/BFP14/BFP9/MuLaw8) | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | 100 MHz UL Silicon 4096-FFT + Codec EVMs: UNC16=0.041%, BFP14=0.041%, BFP9=0.226%, MuLaw8=0.984% |
| **`3.2.5.7`** | `UC-Plane` | Interleaved Resource-Block (rb=1 Even/Odd Stride) Conformance (20/40/100 MHz) | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | Odd-PRB isolation: 20M=-69.12 dB, 40M=-68.95 dB, 100M=-68.72 dB; Even-PRB EVM=0.202% |
| **`3.2.5.8.1`** | `UC-Plane` | Section Type 3 NR Short-PRACH First-Try Detection at Carrier Band Edges (PRB 0 & PRB 261) | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1 + HW PRACH Engine` | **PASS** | PRB0: pream=17/17, TA=6/6, EVM=4.94%, HW_E=932807 | PRB261: pream=41/41, TA=11/11, EVM=4.98%, HW_E=924806 |
| **`3.2.6.1`** | `UC-Plane` | DL Multi-Codec Fronthaul Decompression (UNC16, BFP14, BFP9, MuLaw8) -> Live 4096-IFFT | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | 100 MHz 1024-QAM Silicon DL EVMs: UNC16=0.041%, BFP14=0.041%, BFP9=0.227%, MuLaw8=0.969% |
| **`3.3.2`** | `S-Plane` | ITU-T G.8275.1 State Machine & 30 s Holdover Conformance (clockClass 248->6->7->248->6) | `Live AUP-ZU3 0x88F7 HW PHC + Sub-ns PI Servo` | **PASS** | Live AUP-ZU3 0x88F7 PHC classes=[248, 6, 7, 248, 6]; 30s servo RMS=0.117 ns |
| **`3.3.3`** | `S-Plane` | 650-Capture (2,490 s) ITU-T G.8275.1 LLS-C1/C2/C3 Dynamic Wander Tracking | `Hardware-Matched Sub-ns PI Servo` | **PASS** | 650/650 captures passed: mean_freq_err=0.0623 ppb (<1.0 ppb), max_|TE|=0.43 ns (<1,500 ns) |
| **`6G-CATB-1`** | `6G-CatB-AI` | O-RAN WG4 Category-B Section Extension Type 11 On-Fabric Per-Symbol Beamforming | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | HW ExtType=11 BFW=0x11251657 | Beam phase_err=0.004 deg, gain_err=0.000 dB, 1024-QAM EVM=0.049% |
| **`6G-AIFH4-2`** | `6G-CatB-AI` | Learned 4-Bit AI-FH4 (-53.6% Fronthaul vs. BFP9) Wire-Format eCPRI -> Live 4096-IFFT | `Live AUP-ZU3 XCZU3EG PL + xfft:9.1` | **PASS** | 64-QAM AI-FH4 (13 B/PRB) Live Silicon EVMs: 20M=3.477%, 40M=3.529%, 100M=3.466% (3GPP 64-QAM limit 8.0%) |
| **`6G-GANDPD-3`** | `6G-CatB-AI` | Integrated On-Fabric 4096-IFFT -> Soft-CFR -> 24-Tap WL-DVR24 GaN PA Linearization | `Live AUP-ZU3 Silicon + APA_200MHz GaN PA Twin` | **PASS** | Live 100 MHz 4096-IFFT+WL-DVR24 RMS=0.563 | Post-GaN ACLR=-45.8 dBc, EVM=0.871%, -61.24% PA DC Power |
| **`6G-FR3-AIODU-4`** | `6G-CatB-AI` | FR3 7.8 GHz Split-7.2x UL I/Q Whitener + RTX 4070 ONNX GPU Neural PUSCH O-DU | `Live AUP-ZU3 + RTX 4070 CUDAExecutionProvider` | **PASS** | 4b AI-FH4 + Neural O-DU BLER@7dB=0.0688 vs. 9b BFP9+LMMSE=0.9812 (1.709 ms/slot) |

</details>

---

## 3. Byte-Exact O-RAN WG4 Split-7.2x eCPRI v2.0 Fronthaul & 4-Bit `AI-FH4` Codec

![Sionna RT Sector Calibration & Split-7.2x Fronthaul Rates](docs/figures/fig2_sionna_rt_and_split7p2x_ecpri.png)

| Fronthaul Codec | I/Q Width | Bits / PRB / Port | 135-PRB Symbol Payload (`4 Ports`) | `4T4R` `100 MHz` Line Rate | Compression vs. `FP16` | Compression vs. `BFP9` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `FP16` | `16-bit` | `384` | `6,352 B` | **`11.35 Gbps`** | `1.00x` | `0.58x` |
| `BFP14` | `14-bit` | `344` | `5,692 B` | **`10.17 Gbps`** | `1.12x` | `0.65x` |
| `BFP9` | `9-bit` | `224` | `3,712 B` | **`6.62 Gbps`** | `1.71x` | `1.00x` |
| `BFP6` | `6-bit` | `152` | `2,524 B` | **`4.49 Gbps`** | `2.53x` | `1.47x` |
| `AI-FH4` | `4-bit` | `104` | `1,732 B` | **`3.08 Gbps`** | `3.69x` | `2.15x` |

---

## 4. Uplink Co-Design: 4-Bit `AI-FH4` O-RU + NVIDIA Sionna `5G NR LDPC` GPU Neural O-DU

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

## 5. Green Downlink O-RU: GaN PA Energy Saving & 3GPP TS 38.104 `256-QAM` Compliance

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

## 6. Live Zynq UltraScale+ Silicon Verification & PS-vs-PL C-Plane Offload Ablation (`AUP-ZU3`)

![Live AUP-ZU3 Bit-Exact Overlay & 43-Test WG4 Silicon 1024-QAM EVM](docs/figures/fig5_simulink_rtl_and_xsim_bit_exact.png)

![AUP-ZU3 Fair ARMv8 NEON Benchmark & Live PS-vs-PL C-Plane Offload Ablation](docs/figures/fig6_aup_zu3_silicon_benchmark_timing.png)

### Live On-Board Cortex-A53 PS-Terminated vs. On-Fabric PL `cplane_pacer` Offload Ablation

| 14-Symbol Slot C-Plane Workload | Carrier BW | Grants / Slot | PS Cortex-A53 Software Parse + AXI-Lite Pokes | PL `cplane_pacer` via PS AXI-DMA | **On-Fabric Inline `150 MHz` PL `cplane_pacer`** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `20MHz_Nominal_ST1_14grants` | `20 MHz` | `14` | `10.09 us` (`8.1%` of FR3 slot) | `15.14 us` (`0.67x`) | **`0.467 us` (`0.0%` CPU, `21.6x`)** |
| `40MHz_Nominal_ST1_14grants` | `40 MHz` | `14` | `10.08 us` (`8.1%` of FR3 slot) | `15.13 us` (`0.67x`) | **`0.467 us` (`0.0%` CPU, `21.6x`)** |
| `100MHz_Nominal_ST1_14grants` | `100 MHz` | `14` | `10.08 us` (`8.1%` of FR3 slot) | `15.13 us` (`0.67x`) | **`0.467 us` (`0.0%` CPU, `21.6x`)** |
| `100MHz_Stress_RB1_MultiSec_56grants` | `100 MHz` | `56` | `40.32 us` (`32.3%` of FR3 slot) | `60.50 us` (`0.67x`) | **`1.867 us` (`0.0%` CPU, `21.6x`)** |
| `100MHz_CatB_Ext11_PRACH_28grants` | `100 MHz` | `28` | `22.48 us` (`18.0%` of FR3 slot) | `30.25 us` (`0.74x`) | **`0.933 us` (`0.0%` CPU, `24.1x`)** |

### Hardware Implementation, Timing Closure & Bidirectional Silicon Verification Summary

| Hardware / System Metric | Verified Value | Provenance |
| :--- | :--- | :--- |
| **Target Silicon & Live JTAG IDs** | `Real Digital AUP-ZU3 (xczu3eg-sfvc784-2-e)` (`CSU_IDCODE = 0x14710093`, `PL_SIG = 0x06077202`) | Live JTAG + COM7 UART |
| **Validated PL Clock & Timing Margin** | **`149.999 MHz`** (`WNS = +0.228 ns`, `TNS = 0.000 ns`, `WHS = +0.010 ns`, Est. `Fmax = 155.3 MHz`) | Vivado 2026.1 Post-Route |
| **Post-Route XCZU3EG Utilization (`4-Plane WG4 + xfft:9.1 + AI_ORU_7P2X_DUT`)** | **`207 / 360` `DSP48E2` (`57.50%`)**, `17,076` LUTs (`24.20%`), `17,382` FFs (`12.32%`), `16` BRAM Tiles, `0` Dividers | Vivado 2026.1 Post-Route |
| **Live Silicon `100 MHz` `1024-QAM` Low-PHY EVM (`xfft:9.1`)** | **`0.041%` (`UNC16`), `0.041%` (`BFP14`), `0.227%` (`BFP9`), `0.969%` (`MuLaw8`), `0.041%` (`UL 4096-FFT`)** (`64-QAM AI-FH4`: **`3.466% < 8.0%`**) | Live AUP-ZU3 `43/43` Suite |
| **Single-Port `1,024-RE` / `4,096-Sample` O-RU Latency** | **`6.980 us`** (`1024-RE`) / **`27.467 us` core** / **`30.453 us` DMA** (**`36.53x`** vs. L1/L2-Cached 128-bit ARMv8 NEON `1112.45 us`) | Hardware `CNTPCT_EL0` |
| **Bidirectional Silicon Stress, WG4, & Upstream Interop** | **`100 / 100` Split-7.2x frames (`0` JTAG/CRC mismatches)** + **`43 / 43` WG4 Tests PASS** + **`9 / 9` `OCUDU/srsRAN <-> AUP-ZU3` Silicon Interop PASS** | Live AUP-ZU3 JTAG + DMA |

---

## 7. Third-Party Community & Industry Interoperability Validation (`OCUDU / srsRAN` + `Wireshark` + `IETF pyang`)

To enable immediate zero-gatekeeper community adoption without requiring access to proprietary O-RAN OTIC testbeds, `v2.1.0` validates every plane of `open-6g-ai-oru-7p2x` directly against **unmodified upstream industry & open-source reference tools** (`tests/run_third_party_interop_audit.py` & `tests/ocudu_srsran_odu_interop_cli.cpp`):

![Third-Party Interoperability: OCUDU/srsRAN + Wireshark tshark + IETF pyang + Live AUP-ZU3](docs/figures/fig7_third_party_interop_srsran_wireshark.png)

### Pillar 1 — Official IETF `pyang --strict --canonical --lint` YANG 1.1 & RFC 6241 NETCONF Wire Framing
- **Tool:** `pyang 2.7.1` (`RFC 7950` + `RFC 8407` strict/canonical IETF linter) + `lxml.etree` XML RPC validator.
- **Result:** **`0` errors and `0` warnings** across `sw_mplane_yang/o-ran-wg4-core-bundle.yang` and `sw_mplane_yang/o-ran-ai-oru-ext.yang`; **`5 / 5` `RFC 6241` wire-framed NETCONF RPCs** (`v1.0` `]]>]]>` EOM & `v1.1` `#<len>\n...\n##\n` chunked framing, `ncclient`-compatible) verified cleanly.

### Pillar 2 — Unmodified Upstream `Wireshark` / `tshark 4.2.2` (`oran_fh_cus`, `ecpri`, `ptp`, `vlan`) Dissector Audit
- **Committed Golden Capture:** `04_fpga_hil/export/open6g_ai_oru_wg4_4plane_golden.pcap` (`17` frames, `8.58 KB` — open directly in Wireshark!).
- **Coverage:** All `5` IEEE 1588-2008 / ITU-T G.8275.1 L2 `PTPv2` (`0x88F7`, `domainNumber=24`) messages (`Announce`, Two-Step `Sync` + `Follow_Up`, `Delay_Req` + `Delay_Resp`), all `5` WG4 C-Plane (`0xAEFE`, `msgType=0x02`) configurations (`ST0` Idle, `ST1` 100 MHz `all PRBs`, `ST1` `rb=1 every-other`, `ST1 + Category-B ExtType=11` 8-port beamforming bundle, and `ST3` NR Short-PRACH), and `7` `MTU-1500` WG4 U-Plane (`msgType=0x00`) frames spanning all `5` codecs (`UNC16`, `BFP14`, `BFP9`, `MuLaw8` `udCompMeth=0x3`, and `4-Bit AI-FH4` `udCompMeth=0xF`).
- **Result:** **`17 / 17` frames dissected with `0` `_ws.malformed` packets and `0` `_ws.expert` warnings/errors** (`tshark -2 -r 04_fpga_hil/export/open6g_ai_oru_wg4_4plane_golden.pcap -o oran_fh_cus.oran.ud_comp_hdr_down:TRUE -o oran_fh_cus.oran.ud_comp_hdr_up:TRUE -o oran_fh_cus.oran.num_bf_antennas:8 -o oran_fh_cus.oran.num_weights_per_bundle:8`).

### Pillar 3 — Unmodified Upstream Linux Foundation `OCUDU` (`srsRAN Project` `v26.12.0`, `lib/ofh`) <-> Live `AUP-ZU3` Silicon
Using unmodified upstream **`ocudu::ofh`** (`cplane_message_builder`, `uplane_message_builder`, `uplane_message_decoder`), **`ocudu::ecpri`** (`packet_builder`, `packet_decoder_use_header_payload_size`), and **`ocudu::ether`** (`vlan_frame_builder`, `vlan_frame_decoder`) at commit `dd68007` (`04_fpga_hil/export/ocudu_srsran_100mhz_bfp9_dl_ul_interop.pcap`):

| Carrier BW | PRBs (`Subcarriers`) | WG4 Codec | `OCUDU` DL Frames (`MTU-1500`) | **Live `AUP-ZU3` (`4096-IFFT`) DL `256-QAM` EVM** | `AUP-ZU3` UL Frames (`MTU-1500`) | **Live `AUP-ZU3` (`4096-FFT`) -> `OCUDU` UL `256-QAM` EVM** | FPGA Drops / `tshark` Errors |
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

---

## Repository Structure & Clean-Clone Reproducibility

```text
open-6g-ai-oru-7p2x/
├── src/open6g_ai_oru/                      # Installable v2.1 Python package (WG4 M/S/C/U-Planes, RFC 6241, Low-PHY, AI-FH4, Neural O-DU)
├── sw_mplane_yang/                         # RFC 7950/8407 pyang --strict --lint compliant O-RAN WG4 v17.0 + o-ran-ai-oru-ext YANG 1.1
├── 01_hfss_oru_panel/                      # Ansys HFSS 2025 R2 7.80 GHz 8-port (4T4R dual-pol) panel + committed .s8p/.npz
├── 02_sionna_odu_7p2x/                     # OpenUSD scene, Sionna RT AD, Sionna PHY 5G LDPC + ONNX GPU O-DU, Green PA bench
├── 03_simulink_rtl/                        # Programmatic MATLAB R2025a Simulink 14-stage II=1 model + generated Verilog RTL
├── 04_fpga_hil/                            # On-fabric 4-plane WG4 + xfft:9.1 RTL, xsim TB, Vivado TCL, AUP-ZU3 HIL, & .pcap goldens
├── 05_figures_audit/                       # 300-DPI IEEE figure & SORU-benchmarked README generators
├── 06_blender_60s_film/                    # 60-second (1,440-frame) 1080p Blender 5.2 Cycles RTX OptiX showcase pipeline
├── docs/figures/                           # 7 audited 300-DPI IEEE figures (HFSS, Sionna, BLER, GaN DPD, Silicon, & Upstream Interop)
└── tests/                                  # 43-test WG4 suite, OCUDU/srsRAN C++17 CLI + Wireshark/pyang audit, & 7-stage offline verifier
```

### Quick Start (Clean Clone — No Licensed HFSS Rerun Required)

```bash
pip install -e .
pyang --strict --canonical --lint sw_mplane_yang/*.yang
python tests/verify_open6g_ai_oru_end_to_end.py
```

---

## License

Apache License 2.0 — Copyright (c) 2026 Fidel Makatia.
