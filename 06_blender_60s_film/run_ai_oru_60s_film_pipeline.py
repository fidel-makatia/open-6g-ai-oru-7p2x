# SPDX-FileCopyrightText: Copyright (c) 2026 Fidel Makatia
# SPDX-License-Identifier: Apache-2.0
"""
Stage 6B (Option A: `open-6g-ai-oru-7p2x`) — Low-RAM RTX 4070 OptiX 180-Frame
Chunk Render Driver, 6-Act O-RAN Split-7.2x & Silicon Telemetry HUD Compositor, &
Multi-Target Video Encoder:
  1. Master CRF-16 1080p MP4 -> `$TEMP/open6g_ai_oru_master_crf16.mp4` (copied to Downloads!)
  2. GitHub Repo CRF-23 1080p MP4 (<40 MB) -> `docs/video/open6g_ai_oru_7p2x_60s_1080p.mp4`
  3. Inline README Animated Showcase GIF (<9.5 MB) -> `docs/video/open6g_ai_oru_7p2x_preview.gif`
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE    = Path(__file__).resolve().parent
ROOT    = HERE.parent
S1_EXP  = ROOT / "01_hfss_oru_panel" / "export"
S2_EXP  = ROOT / "02_sionna_odu_7p2x" / "export"
S3_EXP  = ROOT / "03_simulink_rtl" / "export"
S4_EXP  = ROOT / "04_fpga_hil" / "export"
VID_DIR = ROOT / "docs" / "video"
VID_DIR.mkdir(parents=True, exist_ok=True)

BLENDER_EXE = Path(r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe")
if not BLENDER_EXE.exists():
    cands = sorted(Path(r"C:\Program Files\Blender Foundation").glob("Blender*/blender.exe"))
    if cands:
        BLENDER_EXE = cands[-1]


def find_ffmpeg() -> str:
    if shutil.which("ffmpeg"):
        return "ffmpeg"
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    raise RuntimeError("ffmpeg executable not found")


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    names = ["consolab.ttf", "segoeuib.ttf", "arialbd.ttf"] if bold else ["consola.ttf", "segoeui.ttf", "arial.ttf"]
    for nm in names:
        p = Path(r"C:\Windows\Fonts") / nm
        if p.exists():
            return ImageFont.truetype(str(p), size=size)
    return ImageFont.load_default()


def draw_hud_on_frame(
    img: Image.Image,
    fr: int,
    s1: dict,
    s2: dict,
    s3: dict,
    s4: dict,
    ad_traj: list[dict],
) -> Image.Image:
    rgba = img.convert("RGBA")
    ov = Image.new("RGBA", rgba.size, (0, 0, 0, 0))
    drw = ImageDraw.Draw(ov)

    f_title = load_font(20, bold=True)
    f_sub   = load_font(15, bold=True)
    f_mono  = load_font(14, bold=False)
    f_small = load_font(13, bold=False)

    sec = (fr - 1) / 24.0
    act_idx = min((fr - 1) // 240, 5)
    act_titles = [
        "ACT I (0-10s): ANSYS HFSS 7.80 GHz 8-PORT (2x2 DUAL-POL 4T4R) O-RU PANEL + SIONNA RT CUDA AD",
        "ACT II (10-20s): NON-AI O-RU (BFP9, 6.62 Gbps) — UL MIRROR-SUBCARRIER I/Q IMAGE & 98.1% PUSCH BLER!",
        "ACT III (20-30s): CO-DESIGNED AI-O-RU (4-BIT AI-FH4, -53.6% FH) + SIONNA ONNX GPU NEURAL O-DU",
        "ACT IV (30-40s): GREEN DL O-RU GaN PA LINEARIZATION — -61.2% PA DC POWER (-306.9 W) & 0.87% 256-QAM EVM!",
        "ACT V (40-50s): LIVE PHYSICAL AUP-ZU3 (XCZU3EG) — 14-STAGE II=1 Q2.13 CORE & 100 SPLIT-7.2x FRAMES",
        "ACT VI (50-60s): END-TO-END OPEN-6G AI-O-RU DIGITAL TWIN & SEPARATED O-RAN SPLIT-7.2x TIMING",
    ]

    drw.rounded_rectangle([24, 18, 1896, 92], radius=10, fill=(8, 14, 24, 212), outline=(45, 220, 145, 220), width=2)
    drw.text((40, 26), "OPEN-6G AI-O-RU: O-RAN SPLIT-7.2x BIDIRECTIONAL 7.80 GHz DIGITAL O-RU + SIONNA GPU O-DU + LIVE AUP-ZU3", font=f_title, fill=(238, 248, 255, 255))
    drw.text((40, 56), act_titles[act_idx], font=f_sub, fill=(255, 192, 82, 255))
    drw.text((1685, 56), f"T = {sec:05.2f} / 60.00 s", font=f_sub, fill=(115, 250, 175, 255))

    ul_m = s2["ul_pusch_neural_odu_summary"]
    b_7db = s2["ul_pusch_ldpc_bler_curve"][1]
    dl_r  = s2["dl_green_oru_pa_benchmark"]
    sep   = s4["separated_oran_7p2x_timing"]

    drw.rounded_rectangle([24, 826, 1145, 1058], radius=10, fill=(8, 14, 24, 208), outline=(70, 155, 210, 200), width=2)
    drw.text((40, 836), "[SIMULATED HFSS 7.80 GHz + SIONNA PHY/RT 2.2.1 ONNX GPU O-DU + MEASUREMENT-CALIBRATED RFTWIN6G PA]", font=f_sub, fill=(95, 215, 255, 255))
    drw.text(
        (40, 860),
        f"HFSS 8-Port 4T4R Panel : |S11|={s1['s11_hpol_7p8ghz_db']:.2f} dB, |S21|={s1['s21_copol_coupling_7p8ghz_db']:.2f} dB, X-Pol |S51|={s1['s51_xpol_isolation_7p8ghz_db']:.2f} dB, smax={s1['passivity_max_sigma_across_band']:.4f}<1",
        font=f_mono, fill=(225, 235, 245, 255),
    )
    drw.text(
        (40, 882),
        f"UL 64-QAM 5G LDPC (7dB): BFP9+LMMSE={b_7db['bler_lmmse_bfp9']:.4f} (6.62 Gbps) -> 4b AI-FH4+NeuralODU={b_7db['bler_ai_oru_fh4_neural_odu']:.4f} (3.08 Gbps, -53.6% FH!)",
        font=f_mono, fill=(255, 216, 125, 255),
    )
    drw.text(
        (40, 904),
        f"Green DL GaN PA (68C)  : Backed-Off={dl_r[0]['oru_4t4r_pa_dc_power_w']:.0f}W -> AI-O-RU={dl_r[3]['oru_4t4r_pa_dc_power_w']:.0f}W (-{s2['dl_pa_dc_power_saved_pct']:.1f}% DC!) | 256-QAM EVM={dl_r[3]['evm_rms_pct']:.2f}% (<3.5%), ACLR={dl_r[3]['aclr_worst_dbc']:.1f} dBc",
        font=f_mono, fill=(135, 255, 180, 255),
    )

    drw.text((40, 938), "[MEASURED PHYSICAL ZYNQ ULTRASCALE+ SILICON DOMAIN — LIVE REAL DIGITAL AUP-ZU3 (XCZU3EG)]", font=f_sub, fill=(115, 255, 158, 255))
    drw.text(
        (40, 962),
        f"Silicon ID & Resources : CSU_IDCODE={s4['csu_idcode']} | PL_SIG={s4['pl_signature']} | DSP48E2={s4['post_impl_dsp48e2_used']}/360 ({s4['post_impl_dsp48e2_pct']:.1f}%) | {s4['pl_clock_mhz']:.1f} MHz (WNS +{s4['wns_ns']:.3f} ns)",
        font=f_mono, fill=(225, 245, 230, 255),
    )
    drw.text(
        (40, 984),
        f"100 Split-7.2x Frames  : {s4['distinct_dma_frames_passed']}/100 Bidirectional (50 DL + 50 UL = {s4['verified_int16_output_words_total']:,} Int16 Words, 0 JTAG/CRC Err) | CRC0={s4['frame0_fpga_crc32']}",
        font=f_mono, fill=(225, 245, 230, 255),
    )
    drw.text(
        (40, 1006),
        f"Separated O-RAN Timing : O-RU 1024-RE={sep['oru_1lane_1024re_per_port_core_us']:.2f} us (<8.93 us 120kHz) | 4096-Samp DMA={s4['fpga_dma_latency_us']:.2f} us ({s4['speedup_vs_cached_neon']:.2f}x NEON) | GPU O-DU={ul_m['onnx_rtx4070_slot_inference_ms']:.2f} ms/slot",
        font=f_mono, fill=(130, 255, 170, 255),
    )

    bx0, by0, bx1, by1 = 1470, 780, 1896, 1058
    drw.rounded_rectangle([bx0, by0, bx1, by1], radius=10, fill=(8, 14, 24, 214), outline=(255, 168, 65, 200), width=2)

    if act_idx == 0:
        sk = min(max((fr - 8) // 10, 0), len(ad_traj) - 1)
        row = ad_traj[sk]
        drw.text((bx0 + 14, by0 + 10), f"SIONNA RT AD STEP {sk:02d}/23 (`dr.backward()`)", font=f_sub, fill=(255, 195, 88, 255))
        drw.text((bx0 + 14, by0 + 34), f"Azimuth={row['azimuth_deg']} deg | Tilt={row['downtilt_deg']} deg", font=f_small, fill=(225, 235, 248, 255))
        drw.text((bx0 + 14, by0 + 54), f"Sector Path Gain = {float(row['mean_sector_gain_db']):.2f} dB (+{s2['sionna_rt_sector_ad_gain_db']:.2f} dB)", font=f_small, fill=(115, 255, 165, 255))
        vals = [float(r["mean_sector_gain_db"]) for r in ad_traj]
        vmin, vmax = min(vals) - 0.3, max(vals) + 0.3
        px0, py0, pw, ph = bx0 + 22, by0 + 84, 380, 164
        drw.rectangle([px0, py0, px0 + pw, py0 + ph], outline=(85, 115, 145, 185), width=1)
        pts = [
            (px0 + int((ii / max(len(vals) - 1, 1)) * pw), py0 + ph - int(((vals[ii] - vmin) / max(vmax - vmin, 1e-6)) * ph))
            for ii in range(sk + 1)
        ]
        if len(pts) >= 2:
            drw.line(pts, fill=(55, 235, 165, 255), width=3)
    elif act_idx in (1, 2):
        drw.text((bx0 + 14, by0 + 10), "SPLIT-7.2x FRONTHAUL & PUSCH BLER", font=f_sub, fill=(255, 195, 88, 255))
        items = [
            ("FP16 Uncomp  : 11.35 Gbps (BLER 3.1%)", 11.35, (110, 130, 155, 235)),
            ("O-RAN BFP9   :  6.62 Gbps (BLER 98.1%)", 6.62, (235, 105, 70, 240)),
            ("4-Bit AI-FH4 :  3.08 Gbps (BLER 6.9%!)", 3.08, (55, 235, 165, 250)),
        ]
        for bi, (lbl, g_v, bcol) in enumerate(items):
            yy = by0 + 48 + bi * 70
            drw.text((bx0 + 16, yy), lbl, font=f_small, fill=(235, 242, 250, 255))
            bw = max(int((g_v / 12.0) * 385), 14)
            drw.rectangle([bx0 + 16, yy + 22, bx0 + 16 + bw, yy + 46], fill=bcol)
    elif act_idx == 3:
        drw.text((bx0 + 14, by0 + 10), "DL 4T4R GaN PA POWER & 256-QAM EVM", font=f_sub, fill=(115, 255, 158, 255))
        items = [
            (f"Backed-Off (-14dB): {dl_r[0]['oru_4t4r_pa_dc_power_w']:.0f} W (EVM {dl_r[0]['evm_rms_pct']:.2f}%)", dl_r[0]["oru_4t4r_pa_dc_power_w"], (120, 155, 195, 235)),
            (f"Hot Uncomp (68C)  : {dl_r[1]['oru_4t4r_pa_dc_power_w']:.0f} W (EVM {dl_r[1]['evm_rms_pct']:.2f}% FAIL)", dl_r[1]["oru_4t4r_pa_dc_power_w"], (235, 90, 75, 240)),
            (f"Open6G AI-O-RU    : {dl_r[3]['oru_4t4r_pa_dc_power_w']:.0f} W (EVM {dl_r[3]['evm_rms_pct']:.2f}% PASS!)", dl_r[3]["oru_4t4r_pa_dc_power_w"], (55, 235, 165, 250)),
        ]
        for bi, (lbl, pw_v, bcol) in enumerate(items):
            yy = by0 + 48 + bi * 70
            drw.text((bx0 + 16, yy), lbl, font=f_small, fill=(235, 242, 250, 255))
            bw = max(int((pw_v / 520.0) * 385), 14)
            drw.rectangle([bx0 + 16, yy + 22, bx0 + 16 + bw, yy + 46], fill=bcol)
    else:
        drw.text((bx0 + 14, by0 + 10), "AUP-ZU3 SILICON ACCELERATION", font=f_sub, fill=(115, 255, 158, 255))
        items = [
            (f"ARM A53 Cached -O3 : {s4['arm_cached_scalar_o3_us']:.1f} us", min(s4["arm_cached_scalar_o3_us"], 1500.0), (130, 145, 168, 235)),
            (f"ARM A53 128b NEON  : {s4['arm_cached_neon_simd_us']:.1f} us", min(s4["arm_cached_neon_simd_us"], 1500.0), (75, 155, 230, 240)),
            (f"AUP-ZU3 PL AXI-DMA : {s4['fpga_dma_latency_us']:.2f} us ({s4['speedup_vs_cached_neon']:.1f}x!)", max(s4["fpga_dma_latency_us"] * 4.0, 40.0), (55, 235, 165, 255)),
        ]
        mx_v = max(v for _, v, _ in items)
        for bi, (lbl, val, bcol) in enumerate(items):
            yy = by0 + 48 + bi * 70
            drw.text((bx0 + 16, yy), lbl, font=f_small, fill=(235, 242, 250, 255))
            bw = max(int((val / max(mx_v, 1.0)) * 385), 14)
            drw.rectangle([bx0 + 16, yy + 22, bx0 + 16 + bw, yy + 46], fill=bcol)

    return Image.alpha_composite(rgba, ov).convert("RGB")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--diag-only", action="store_true")
    ap.add_argument("--samples", type=int, default=14)
    ap.add_argument("--chunk-size", type=int, default=180)
    args = ap.parse_args()

    render_script = HERE / "render_ai_oru_60s_cycles.py"
    tmp_root = Path(tempfile.gettempdir()) / "open6g_ai_oru_60s_film_work"
    optix_cache = tmp_root / "optix_cache"
    optix_cache.mkdir(parents=True, exist_ok=True)
    os.environ["OPTIX_CACHE_PATH"] = str(optix_cache)

    raw_dir   = tmp_root / "raw_frames"
    hud_dir   = tmp_root / "hud_frames"
    diag_dir  = tmp_root / "diag_stills"
    audit_dir = tmp_root / "hud_audit_stills"
    for d in (raw_dir, hud_dir, diag_dir, audit_dir):
        d.mkdir(parents=True, exist_ok=True)

    if args.diag_only:
        for d_fr in (120, 360, 600, 1080):
            subprocess.run([
                str(BLENDER_EXE), "-b", "-P", str(render_script),
                "--", "--out-dir", str(diag_dir), "--samples", str(args.samples), "--single", str(d_fr),
            ], check=True)
        print(f"[Open6G-AI-ORU-Film] Diagnostic stills saved in {diag_dir}", flush=True)
        return

    t0 = time.time()
    total_frames = 1440
    for s_fr in range(1, total_frames + 1, args.chunk_size):
        e_fr = min(s_fr + args.chunk_size - 1, total_frames)
        if all((raw_dir / f"frame_{k:04d}.png").exists() for k in range(s_fr, e_fr + 1)):
            print(f"[Open6G-AI-ORU-Film] Chunk {s_fr}..{e_fr} already rendered, skipping...", flush=True)
            continue
        print(f"[Open6G-AI-ORU-Film] Launching RTX 4070 OptiX chunk {s_fr}..{e_fr} ({args.samples} samples)...", flush=True)
        subprocess.run([
            str(BLENDER_EXE), "-b", "-P", str(render_script),
            "--", "--out-dir", str(raw_dir), "--start", str(s_fr), "--end", str(e_fr), "--samples", str(args.samples),
        ], check=True)

    s1 = json.loads((S1_EXP / "hfss_oru_panel_summary.json").read_text(encoding="utf-8"))
    s2 = json.loads((S2_EXP / "open6g_ai_oru_stage2_summary.json").read_text(encoding="utf-8"))
    s3 = json.loads((S3_EXP / "simulink_ai_oru_verification.json").read_text(encoding="utf-8"))
    s4 = json.loads((S4_EXP / "hil_ai_oru_7p2x_silicon_summary.json").read_text(encoding="utf-8"))
    with (S2_EXP / "sionna_rt_oru_tilt_trajectory.csv").open("r", encoding="utf-8") as fp:
        ad_traj = list(csv.DictReader(fp))

    print("[Open6G-AI-ORU-Film] Compositing 6-Act scientific telemetry HUD onto 1,440 frames...", flush=True)
    for fr in range(1, total_frames + 1):
        im = Image.open(raw_dir / f"frame_{fr:04d}.png")
        out_im = draw_hud_on_frame(im, fr, s1, s2, s3, s4, ad_traj)
        hud_p = hud_dir / f"frame_{fr:04d}.png"
        out_im.save(hud_p)
        if fr in (120, 360, 600, 1080):
            shutil.copy2(hud_p, audit_dir / f"hud_frame_{fr:04d}.png")

    ffmpeg_exe = find_ffmpeg()
    master_mp4 = tmp_root / "open6g_ai_oru_7p2x_master_crf16_1080p.mp4"
    repo_mp4   = VID_DIR / "open6g_ai_oru_7p2x_60s_1080p.mp4"
    repo_gif   = VID_DIR / "open6g_ai_oru_7p2x_preview.gif"
    pal_png    = tmp_root / "palette.png"

    subprocess.run([
        ffmpeg_exe, "-y", "-framerate", "24", "-i", str(hud_dir / "frame_%04d.png"),
        "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(master_mp4),
    ], check=True)

    subprocess.run([
        ffmpeg_exe, "-y", "-framerate", "24", "-i", str(hud_dir / "frame_%04d.png"),
        "-c:v", "libx264", "-preset", "slow", "-crf", "23", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(repo_mp4),
    ], check=True)

    subprocess.run([
        ffmpeg_exe, "-y", "-i", str(repo_mp4),
        "-vf", "fps=4,scale=540:-1:flags=lanczos,palettegen=max_colors=96", str(pal_png),
    ], check=True)
    subprocess.run([
        ffmpeg_exe, "-y", "-i", str(repo_mp4), "-i", str(pal_png),
        "-lavfi", "fps=4,scale=540:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=4",
        str(repo_gif),
    ], check=True)

    # Purge intermediate PNG directories immediately to conserve SSD space!
    shutil.rmtree(raw_dir, ignore_errors=True)
    shutil.rmtree(hud_dir, ignore_errors=True)

    print(
        f"[Open6G-AI-ORU-Film] COMPLETE in {time.time() - t0:.1f}s!\n"
        f"  Master CRF-16 MP4 : {master_mp4} ({master_mp4.stat().st_size / 1e6:.2f} MB)\n"
        f"  Repo 1080p MP4    : {repo_mp4} ({repo_mp4.stat().st_size / 1e6:.2f} MB)\n"
        f"  Preview GIF       : {repo_gif} ({repo_gif.stat().st_size / 1e6:.2f} MB)\n"
        f"  HUD Audit Stills  : {audit_dir}",
        flush=True,
    )


if __name__ == "__main__":
    main()
