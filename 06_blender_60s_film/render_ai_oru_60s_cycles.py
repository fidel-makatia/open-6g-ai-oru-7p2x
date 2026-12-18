# SPDX-FileCopyrightText: Copyright (c) 2026 Fidel Makatia
# SPDX-License-Identifier: Apache-2.0
"""
Stage 6A (Option A: `open-6g-ai-oru-7p2x`) — Photorealistic 60.0-Second
(1,440-Frame @ 24 fps) Native 1920x1080 Blender 5.2 Cycles OptiX 3D Digital Twin:
`Open-6G AI-O-RU`: O-RAN Split-7.2x Bidirectional 7.80 GHz Digital O-RU + NVIDIA Sionna GPU O-DU.

Pure NVIDIA GeForce RTX 4070 Laptop GPU VRAM Execution (`OPTIX`, `use_auto_tile = False`):
  - Act I   (0-10s) : Tower-top cutaway macro of the Ansys HFSS 7.80 GHz 8-Port (2x2 Dual-Pol 4T4R)
                      Rogers RO4350B O-RU panel & CNC finned aluminum heatsink articulating via Sionna RT AD.
  - Act II  (10-20s): Urban 7.80 GHz sector under unwhitened BFP9 (6.62 Gbps) I/Q mirror distortion.
  - Act III (20-30s): Co-designed 4-Bit AI-FH4 (3.08 Gbps, -53.6% FH) optical eCPRI stream into the
                      Edge Cloud NVIDIA GPU O-DU Server Rack (`PUSCHNeuralReceiverODU` ONNX).
  - Act IV  (30-40s): Green DL O-RU GaN PA linearization (-61.2% DC power, 0.87% 256-QAM EVM, -45.8 dBc ACLR).
  - Act V   (40-50s): Macro close-up of the live Real Digital AUP-ZU3 (`XCZU3EG`) FPGA board.
  - Act VI  (50-60s): Full urban sector crane shot connecting Tower O-RU, Optical Fronthaul, GPU O-DU & 4 UEs.
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from pathlib import Path

import bpy
import mathutils

HERE   = Path(__file__).resolve().parent
ROOT   = HERE.parent
S2_EXP = ROOT / "02_sionna_odu_7p2x" / "export"


def parse_cli_args() -> argparse.Namespace:
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=str, required=True)
    ap.add_argument("--start", type=int, default=1)
    ap.add_argument("--end", type=int, default=1440)
    ap.add_argument("--samples", type=int, default=14)
    ap.add_argument("--single", type=int, default=0)
    return ap.parse_args(argv)


def configure_rtx_optix_only(samples: int) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"

    prefs = bpy.context.preferences
    prefs.system.memory_cache_limit = 512
    cprefs = prefs.addons["cycles"].preferences
    cprefs.compute_device_type = "OPTIX"
    cprefs.get_devices()

    optix_found = False
    for dev in cprefs.devices:
        if dev.type == "OPTIX" and ("NVIDIA" in dev.name.upper() or "RTX" in dev.name.upper()):
            dev.use = True
            optix_found = True
            print(f"[Cycles-OptiX] ENABLED GPU ONLY: {dev.name} ({dev.type})", flush=True)
        else:
            dev.use = False

    if not optix_found:
        raise RuntimeError("NVIDIA OptiX GPU not found! Refusing CPU fallback.")

    scene.cycles.device = "GPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.05
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPTIX"
    scene.cycles.max_bounces = 3
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 2
    scene.cycles.transparent_max_bounces = 2
    scene.cycles.use_auto_tile = False

    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.render.use_persistent_data = True
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
    scene.view_settings.exposure = -0.35


def make_mat(
    name: str,
    color: tuple[float, float, float, float],
    roughness: float = 0.4,
    metallic: float = 0.0,
    emission: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
    alpha: float = 1.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = alpha
    if emission is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = emission
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def add_box(name: str, loc: tuple[float, float, float], scale: tuple[float, float, float], mat: bpy.types.Material, parent: bpy.types.Object | None = None, bevel: float = 0.0) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    if bevel > 0.0:
        bev = obj.modifiers.new(name="Bevel", type="BEVEL")
        bev.width = bevel
        bev.segments = 2
    if parent is not None:
        obj.parent = parent
    return obj


def add_cyl(name: str, loc: tuple[float, float, float], radius: float, depth: float, mat: bpy.types.Material, rot: tuple[float, float, float] = (0.0, 0.0, 0.0), parent: bpy.types.Object | None = None) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=radius, depth=depth, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(mat)
    for p in obj.data.polygons:
        p.use_smooth = True
    if parent is not None:
        obj.parent = parent
    return obj


def build_sky_and_lights() -> None:
    world = bpy.data.worlds.new("UrbanTwilightSky")
    bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.025, 0.048, 0.092, 1.0)
    bg.inputs["Strength"].default_value = 1.35
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    bpy.ops.object.light_add(type="SUN", location=(20.0, -18.0, 35.0), rotation=(math.radians(48.0), math.radians(15.0), math.radians(32.0)))
    sun = bpy.context.active_object
    sun.data.energy = 3.8
    sun.data.color = (1.0, 0.93, 0.84)
    sun.data.angle = math.radians(1.5)

    for idx, (lx, ly, lz, pwr, col) in enumerate([
        (2.2, -1.8, 17.6, 550.0, (0.82, 0.93, 1.0)),
        (-2.0, 2.2, 16.8, 380.0, (1.0, 0.88, 0.72)),
        (11.5, 4.0, 5.5, 900.0, (0.45, 0.95, 0.72)),
        (26.0, 2.8, 3.8, 420.0, (0.85, 0.94, 1.0)),
        (0.0, 32.0, 14.0, 2800.0, (0.75, 0.88, 1.0)),
    ]):
        bpy.ops.object.light_add(type="AREA", location=(lx, ly, lz))
        lt = bpy.context.active_object
        lt.name = f"KeyLight_{idx}"
        lt.data.energy = pwr
        lt.data.size = 3.2
        lt.data.color = col


def build_scene() -> dict[str, any]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    build_sky_and_lights()

    m_asphalt = make_mat("Asphalt", (0.045, 0.048, 0.055, 1.0), roughness=0.72)
    m_sidewalk = make_mat("Sidewalk", (0.14, 0.15, 0.165, 1.0), roughness=0.58)
    m_bldg_glass = make_mat("BldgGlass", (0.06, 0.11, 0.17, 1.0), roughness=0.14, metallic=0.55)
    m_bldg_conc = make_mat("BldgConc", (0.16, 0.17, 0.19, 1.0), roughness=0.62)
    m_win_glow = make_mat("WinGlow", (1.0, 0.88, 0.68, 1.0), roughness=0.2, emission=(1.0, 0.86, 0.62, 1.0), emission_strength=4.5)
    m_steel = make_mat("TowerSteel", (0.34, 0.37, 0.41, 1.0), roughness=0.30, metallic=0.88)
    m_alu_sink = make_mat("AluHeatsink", (0.58, 0.62, 0.67, 1.0), roughness=0.24, metallic=0.92)
    m_rogers = make_mat("RogersRO4350B", (0.82, 0.80, 0.72, 1.0), roughness=0.38, metallic=0.05)
    m_copper = make_mat("CopperPatch", (0.88, 0.50, 0.22, 1.0), roughness=0.20, metallic=0.96)
    m_gold = make_mat("GoldProbe", (0.98, 0.78, 0.22, 1.0), roughness=0.16, metallic=0.98)
    m_pa_glow = make_mat("GaNPAThermal", (0.10, 0.85, 0.55, 1.0), roughness=0.25, metallic=0.4, emission=(0.10, 0.92, 0.58, 1.0), emission_strength=5.0)

    # 1. Urban FR3 Sector Environment matching Stage 2 OpenUSD scene
    add_box("GroundBoulevard", (4.0, 30.0, -0.15), (95.0, 110.0, 0.3), m_asphalt)
    add_box("SidewalkWest", (-9.0, 30.0, 0.05), (5.0, 90.0, 0.14), m_sidewalk)
    add_box("SidewalkEast", (9.5, 30.0, 0.05), (6.0, 90.0, 0.14), m_sidewalk)

    # Lane markings
    m_lane = make_mat("LaneStripe", (0.85, 0.85, 0.80, 1.0), roughness=0.45, emission=(0.9, 0.9, 0.85, 1.0), emission_strength=0.6)
    for y_s in range(-4, 72, 6):
        add_box(f"Stripe_{y_s}", (0.0, float(y_s), 0.015), (0.18, 2.8, 0.02), m_lane)

    bldg_specs = [
        ("WestOffice", -18.5, 24.0, 11.0, 13.0, 26.0, 22.0),
        ("EastTechHub", 20.5, 32.0, 13.5, 14.0, 30.0, 27.0),
        ("NorthPlaza", -4.0, 66.0, 9.0, 34.0, 12.0, 18.0),
    ]
    for bname, bx, by, bz, sx, sy, sz in bldg_specs:
        add_box(bname, (bx, by, bz), (sx, sy, sz), m_bldg_conc, bevel=0.08)
        add_box(f"{bname}_Glass", (bx + (0.15 if bx < 0 else -0.15), by, bz), (sx - 0.3, sy - 1.2, sz - 1.8), m_bldg_glass)
        for wz in range(3, int(sz) - 2, 4):
            add_box(f"{bname}_Win_{wz}", (bx + (sx * 0.502 if bx < 0 else -sx * 0.502), by, float(wz)), (0.08, sy * 0.78, 0.55), m_win_glow)

    # 2. 16.2m Telecom Mast & Articulating 7.80 GHz 4T4R Dual-Pol AI-O-RU Panel
    add_cyl("TelecomMast", (0.0, 0.8, 8.1), 0.24, 16.2, m_steel)
    for z_r in (4.0, 8.0, 12.0, 15.4):
        add_box(f"MastBracket_{z_r}", (0.0, 0.8, z_r), (0.72, 0.72, 0.16), m_steel, bevel=0.02)

    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0.0, 1.18, 16.2))
    oru_gimbal = bpy.context.active_object
    oru_gimbal.name = "ORU_Gimbal"

    # CNC Finned Aluminum Heatsink O-RU Enclosure (visual macro scale on mast)
    add_box("ORU_Chassis", (0.0, 0.0, 0.0), (0.92, 0.22, 0.92), m_alu_sink, parent=oru_gimbal, bevel=0.02)
    for f_i in range(-7, 8):
        add_box(f"ORU_Fin_{f_i}", (f_i * 0.056, -0.14, 0.0), (0.018, 0.10, 0.88), m_alu_sink, parent=oru_gimbal)

    # 4 GaN PA Thermal Modules on rear/side heatsink
    pa_mods = []
    for pidx, (px, pz) in enumerate([(-0.22, 0.22), (0.22, 0.22), (-0.22, -0.22), (0.22, -0.22)]):
        pm = add_box(f"GaN_PA_Die_{pidx}", (px, -0.02, pz), (0.19, 0.26, 0.19), m_pa_glow, parent=oru_gimbal, bevel=0.01)
        pa_mods.append(pm)

    # Cutaway Rogers RO4350B Substrate + 2x2 Dual-Polarized (8-Port H/V) Copper Patches
    add_box("ORU_RO4350B", (0.0, 0.125, 0.0), (0.76, 0.03, 0.76), m_rogers, parent=oru_gimbal, bevel=0.005)
    for r_i, pz in enumerate([-0.19, 0.19]):
        for c_i, px in enumerate([-0.19, 0.19]):
            add_box(f"Patch_R{r_i}C{c_i}", (px, 0.145, pz), (0.22, 0.008, 0.22), m_copper, parent=oru_gimbal)
            # Orthogonal H-pol & V-pol Gold Coax Feed Probes
            add_cyl(f"ProbeH_{r_i}_{c_i}", (px + 0.065, 0.14, pz), 0.014, 0.04, m_gold, rot=(math.radians(90.0), 0.0, 0.0), parent=oru_gimbal)
            add_cyl(f"ProbeV_{r_i}_{c_i}", (px, 0.14, pz + 0.065), 0.014, 0.04, m_gold, rot=(math.radians(90.0), 0.0, 0.0), parent=oru_gimbal)

    # 3. Edge Cloud NVIDIA GPU O-DU Server Cabinet (@ x=11.5, y=3.5) + eCPRI Optical Conduit
    m_rack = make_mat("ODU_Cabinet", (0.07, 0.08, 0.10, 1.0), roughness=0.32, metallic=0.82)
    m_nv_green = make_mat("NvidiaBladeGlow", (0.46, 0.73, 0.0, 1.0), roughness=0.2, emission=(0.46, 0.85, 0.12, 1.0), emission_strength=7.5)
    add_box("GPU_ODU_Rack", (11.5, 3.5, 1.35), (1.25, 1.35, 2.7), m_rack, bevel=0.03)
    for b_k in range(5):
        bz = 0.55 + b_k * 0.42
        add_box(f"RTX_ODU_Blade_{b_k}", (11.5, 2.81, bz), (1.02, 0.06, 0.24), m_steel)
        add_box(f"RTX_ODU_LED_{b_k}", (11.5, 2.77, bz), (0.86, 0.02, 0.05), m_nv_green)

    # Optical Fronthaul Fiber Conduit & Animated eCPRI Packet Pulses from Tower O-RU to GPU O-DU Rack
    m_fiber = make_mat("FronthaulFiber", (0.08, 0.75, 0.95, 1.0), roughness=0.18, emission=(0.10, 0.78, 1.0, 1.0), emission_strength=4.2)
    p_start = mathutils.Vector((0.2, 0.8, 15.6))
    p_mid   = mathutils.Vector((4.5, 2.0, 3.2))
    p_end   = mathutils.Vector((10.9, 3.5, 2.1))
    seg1 = p_mid - p_start
    seg2 = p_end - p_mid
    c1 = add_cyl("FiberSpan1", tuple((p_start + p_mid) * 0.5), 0.045, seg1.length, m_fiber)
    c1.rotation_euler = seg1.to_track_quat("Z", "Y").to_euler()
    c2 = add_cyl("FiberSpan2", tuple((p_mid + p_end) * 0.5), 0.045, seg2.length, m_fiber)
    c2.rotation_euler = seg2.to_track_quat("Z", "Y").to_euler()

    pulses = []
    m_pulse = make_mat("eCPRIPulse", (0.2, 1.0, 0.72, 1.0), roughness=0.1, emission=(0.2, 1.0, 0.72, 1.0), emission_strength=14.0)
    for k in range(8):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.14, location=tuple(p_start))
        sp = bpy.context.active_object
        sp.name = f"eCPRI_Pulse_{k}"
        sp.data.materials.append(m_pulse)
        pulses.append(sp)

    # 4. Connected 7.80 GHz FR3 Urban Sector UEs + Wireless Beam Cones
    ue_coords = [(-4.5, 22.0, 0.75), (3.8, 31.0, 0.75), (-2.2, 44.0, 0.75), (6.2, 52.0, 0.75)]
    m_car = make_mat("ConnectedVehicle", (0.14, 0.28, 0.52, 1.0), roughness=0.22, metallic=0.78)
    m_beam_good = make_mat("CleanBeam", (0.08, 0.92, 0.68, 1.0), roughness=0.2, emission=(0.08, 0.95, 0.72, 1.0), emission_strength=5.5)
    m_beam_bad  = make_mat("ImpairedSpur", (0.98, 0.18, 0.16, 1.0), roughness=0.2, emission=(1.0, 0.20, 0.15, 1.0), emission_strength=5.5)

    good_beams = []
    bad_beams = []
    oru_origin = mathutils.Vector((0.0, 1.3, 16.2))
    for idx, (ux, uy, uz) in enumerate(ue_coords):
        add_box(f"UE_Vehicle_{idx}", (ux, uy, uz), (1.85, 4.1, 1.35), m_car, bevel=0.12)
        add_box(f"UE_AntPod_{idx}", (ux, uy, uz + 0.76), (0.36, 0.52, 0.14), m_gold)
        tgt = mathutils.Vector((ux, uy, uz + 0.8))
        bvec = tgt - oru_origin
        gb = add_cyl(f"GoodBeam_{idx}", tuple((oru_origin + tgt) * 0.5), 0.065, bvec.length, m_beam_good)
        gb.rotation_euler = bvec.to_track_quat("Z", "Y").to_euler()
        good_beams.append(gb)

        spur_tgt = mathutils.Vector((ux + (3.6 if idx % 2 == 0 else -3.6), uy - 2.5, uz + 1.8))
        svec = spur_tgt - oru_origin
        bb = add_cyl(f"BadSpur_{idx}", tuple((oru_origin + spur_tgt) * 0.5), 0.085, svec.length, m_beam_bad)
        bb.rotation_euler = svec.to_track_quat("Z", "Y").to_euler()
        bad_beams.append(bb)

    # 5. Physical Real Digital AUP-ZU3 (`XCZU3EG`) Showcase Pedestal (@ x=26.0, y=2.8, z=2.0) for Act V
    m_pcb = make_mat("AUP_ZU3_PCB", (0.04, 0.16, 0.34, 1.0), roughness=0.34, metallic=0.18)
    m_bga = make_mat("XCZU3EG_Lid", (0.68, 0.71, 0.75, 1.0), roughness=0.22, metallic=0.94)
    m_led = make_mat("ZU3_UserLED", (0.12, 1.0, 0.38, 1.0), roughness=0.15, emission=(0.12, 1.0, 0.38, 1.0), emission_strength=12.0)
    ped = add_box("ZU3_Pedestal", (26.0, 2.8, 1.0), (2.4, 1.8, 2.0), m_rack, bevel=0.03)
    pcb = add_box("AUP_ZU3_Board", (26.0, 2.8, 2.04), (1.65, 1.15, 0.045), m_pcb, bevel=0.008)
    add_box("XCZU3EG_Die", (26.0, 2.8, 2.09), (0.38, 0.38, 0.055), m_bga, bevel=0.006)
    for c_i in range(4):
        add_box(f"DDR_IC_{c_i}", (25.45, 2.52 + c_i * 0.18, 2.08), (0.16, 0.12, 0.03), m_rack)
        add_box(f"PL_LED_{c_i}", (26.58, 2.52 + c_i * 0.16, 2.075), (0.05, 0.05, 0.03), m_led)
    add_box("USB_JTAG_Port", (25.22, 2.95, 2.10), (0.16, 0.22, 0.10), m_alu_sink)
    add_box("SMA_Clock_Hdr", (26.42, 3.25, 2.10), (0.32, 0.14, 0.10), m_gold)

    # Camera + Track-To Empty
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0.0, 1.18, 16.2))
    cam_tgt = bpy.context.active_object
    cam_tgt.name = "CamTarget"

    bpy.ops.object.camera_add(location=(1.8, -1.6, 16.5))
    cam = bpy.context.active_object
    cam.name = "HeroCam"
    cam.data.lens = 36.0
    bpy.context.scene.camera = cam
    cns = cam.constraints.new(type="TRACK_TO")
    cns.target = cam_tgt
    cns.track_axis = "TRACK_NEGATIVE_Z"
    cns.up_axis = "UP_Y"

    return {
        "cam": cam,
        "cam_tgt": cam_tgt,
        "oru_gimbal": oru_gimbal,
        "m_pa_glow": m_pa_glow,
        "m_fiber": m_fiber,
        "m_pulse": m_pulse,
        "pulses": pulses,
        "p_start": p_start,
        "p_mid": p_mid,
        "p_end": p_end,
        "good_beams": good_beams,
        "bad_beams": bad_beams,
        "ped": ped,
        "pcb": pcb,
    }


def load_ad_trajectory() -> list[dict[str, float]]:
    p = S2_EXP / "sionna_rt_oru_tilt_trajectory.csv"
    if not p.exists():
        return [{"azimuth_deg": 75.0, "downtilt_deg": -8.0}]
    with p.open("r", encoding="utf-8") as fp:
        return [{k: float(v) for k, v in r.items()} for r in csv.DictReader(fp)]


def set_frame_state(ctx: dict[str, any], ad_traj: list[dict[str, float]], fr: int) -> None:
    cam = ctx["cam"]
    tgt = ctx["cam_tgt"]
    gim = ctx["oru_gimbal"]
    pa_bsdf = ctx["m_pa_glow"].node_tree.nodes.get("Principled BSDF")
    fib_bsdf = ctx["m_fiber"].node_tree.nodes.get("Principled BSDF")
    pls_bsdf = ctx["m_pulse"].node_tree.nodes.get("Principled BSDF")

    # Animate eCPRI optical packets along Tower -> Edge GPU O-DU conduit
    p0, p1, p2 = ctx["p_start"], ctx["p_mid"], ctx["p_end"]
    for idx, sp in enumerate(ctx["pulses"]):
        u = ((fr * 0.022) + idx / 8.0) % 1.0
        pos = p0.lerp(p1, u * 2.0) if u < 0.5 else p1.lerp(p2, (u - 0.5) * 2.0)
        sp.location = tuple(pos)

    if fr <= 240:
        # Act I: Macro close-up of 7.80 GHz 2x2 Dual-Pol HFSS O-RU Panel + Sionna RT dr.backward() Gimbal
        u = (fr - 1) / 239.0
        idx = min(int(u * len(ad_traj)), len(ad_traj) - 1)
        az_rad = math.radians(ad_traj[idx]["azimuth_deg"] - 85.0) * 0.45
        dt_rad = math.radians(ad_traj[idx]["downtilt_deg"]) * 0.65
        gim.rotation_euler = (dt_rad, 0.0, az_rad)

        ang = math.radians(-38.0 + 76.0 * u)
        cam.location = (2.20 * math.sin(ang), 1.18 + 2.38 * math.cos(ang), 16.25 + 0.22 * math.sin(u * math.pi))
        tgt.location = (0.0, 1.18, 16.05)
        cam.data.lens = 42.0
        for gb in ctx["good_beams"]: gb.hide_render = True
        for bb in ctx["bad_beams"]:  bb.hide_render = True
        pa_bsdf.inputs["Emission Color"].default_value = (0.10, 0.90, 0.58, 1.0)
        fib_bsdf.inputs["Emission Color"].default_value = (0.10, 0.78, 1.0, 1.0)

    elif fr <= 480:
        # Act II: Unwhitened BFP9 (6.62 Gbps) I/Q Mirror Distortion & Amber Fronthaul Congestion
        u = (fr - 241) / 239.0
        cam.location = (-11.5 + 4.5 * u, 8.0 + 8.0 * u, 13.5 - 2.0 * u)
        tgt.location = (1.0, 26.0, 4.5)
        cam.data.lens = 30.0
        for gb in ctx["good_beams"]: gb.hide_render = True
        for bb in ctx["bad_beams"]:  bb.hide_render = False
        fib_bsdf.inputs["Emission Color"].default_value = (1.0, 0.45, 0.10, 1.0)
        pls_bsdf.inputs["Emission Color"].default_value = (1.0, 0.35, 0.10, 1.0)

    elif fr <= 720:
        # Act III: Co-Designed 4-Bit AI-FH4 (3.08 Gbps, -53.6% FH) -> Edge NVIDIA GPU O-DU Server Rack
        u = (fr - 481) / 239.0
        cam.location = (7.4 + 1.8 * math.sin(u * math.pi), -0.6 + 1.5 * u, 2.5 + 0.6 * u)
        tgt.location = (11.2, 3.3, 1.55)
        cam.data.lens = 34.0
        for gb in ctx["good_beams"]: gb.hide_render = False
        for bb in ctx["bad_beams"]:  bb.hide_render = True
        fib_bsdf.inputs["Emission Color"].default_value = (0.08, 0.95, 0.72, 1.0)
        pls_bsdf.inputs["Emission Color"].default_value = (0.15, 1.0, 0.68, 1.0)

    elif fr <= 960:
        # Act IV: Green DL O-RU GaN PA Thermal Transition (Hot Crimson 501W/Regrowth -> Cool Emerald 194W -61.2% DC)
        u = (fr - 721) / 239.0
        cam.location = (-1.55 + 0.6 * u, -0.55, 16.35)
        tgt.location = (0.0, 1.12, 16.18)
        cam.data.lens = 40.0
        if u < 0.38:
            pa_bsdf.inputs["Emission Color"].default_value = (1.0, 0.16, 0.10, 1.0)
            pa_bsdf.inputs["Emission Strength"].default_value = 9.5
            for gb in ctx["good_beams"]: gb.hide_render = True
            for bb in ctx["bad_beams"]:  bb.hide_render = False
        else:
            pa_bsdf.inputs["Emission Color"].default_value = (0.08, 0.96, 0.56, 1.0)
            pa_bsdf.inputs["Emission Strength"].default_value = 5.5
            for gb in ctx["good_beams"]: gb.hide_render = False
            for bb in ctx["bad_beams"]:  bb.hide_render = True

    elif fr <= 1200:
        # Act V: Macro Close-Up of Physical Real Digital AUP-ZU3 (XCZU3EG) Silicon Accelerator Board
        u = (fr - 961) / 239.0
        ang = math.radians(-30.0 + 60.0 * u)
        cam.location = (26.0 + 1.85 * math.sin(ang), 2.8 - 1.88 * math.cos(ang), 3.18 - 0.14 * u)
        tgt.location = (26.0, 2.8, 1.92)
        cam.data.lens = 44.0
        for gb in ctx["good_beams"]: gb.hide_render = False
        for bb in ctx["bad_beams"]:  bb.hide_render = True

    else:
        # Act VI: Sweeping Urban Sector Architectural Crane Shot (Tower O-RU + Fiber + GPU O-DU + 4 UEs)
        u = (fr - 1201) / 239.0
        cam.location = (15.5 - 6.0 * u, -10.5 - 4.0 * u, 21.0 + 5.5 * u)
        tgt.location = (2.5, 25.0, 6.0)
        cam.data.lens = 26.0
        for gb in ctx["good_beams"]: gb.hide_render = False
        for bb in ctx["bad_beams"]:  bb.hide_render = True


def main() -> None:
    args = parse_cli_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    ctx = build_scene()
    configure_rtx_optix_only(args.samples)
    ad_traj = load_ad_trajectory()

    frames = [args.single] if args.single > 0 else list(range(args.start, args.end + 1))
    for fr in frames:
        bpy.context.scene.frame_set(fr)
        set_frame_state(ctx, ad_traj, fr)
        bpy.context.scene.render.filepath = str(out_dir / f"frame_{fr:04d}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
