# SPDX-FileCopyrightText: Copyright (c) 2026 Fidel Makatia
# SPDX-License-Identifier: Apache-2.0
"""
Photorealistic 1920x1080 Blender 5.2 Cycles RTX OptiX Flagship Cover Render:
  - 4-Layer Precision Exploded 7.80 GHz FR3 O-RU Assembly:
      1. CNC Die-Cast Finned Anodized Aluminum O-RU Heatsink Enclosure + Dual SFP28 Cages
      2. Real Digital AUP-ZU3 (AMD Zynq UltraScale+ XCZU3EG) FPGA Digital Low-PHY & DPD Board
      3. Quad-Channel GaN-on-SiC RF Power Amplifier & Shielded Front-End Module + Gold SMP Bullets
      4. Ansys HFSS 7.80 GHz 8-Port (2x2 Dual-Pol 4T4R) Rogers RO4350B Patch Array + Cutaway Radome
  - Curved Optical Split-7.2x eCPRI Single-Mode Fiber Conduit with Luminous Data Pulses
  - Edge AI-RAN GPU Neural O-DU Server Chassis (NVIDIA RTX / Aerial + Sionna Blades)
  - Futuristic Urban/Industrial 6G Deployment Background in True Optical Depth-of-Field (f/3.2)
  - Pure NVIDIA GeForce RTX 4070 OptiX GPU Execution (CPU disabled, < 1.5 GB VRAM)
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy
import mathutils


def parse_args() -> argparse.Namespace:
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=str, required=True)
    ap.add_argument("--samples", type=int, default=256)
    return ap.parse_args(argv)


def configure_optix_gpu_only(samples: int) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"

    prefs = bpy.context.preferences
    prefs.system.memory_cache_limit = 512
    cprefs = prefs.addons["cycles"].preferences
    cprefs.compute_device_type = "OPTIX"
    cprefs.get_devices()

    gpu_ok = False
    for dev in cprefs.devices:
        if dev.type == "OPTIX" and ("NVIDIA" in dev.name.upper() or "RTX" in dev.name.upper()):
            dev.use = True
            gpu_ok = True
            print(f"[Cycles-OptiX] GPU ENABLED: {dev.name}", flush=True)
        else:
            dev.use = False
    if not gpu_ok:
        raise RuntimeError("NVIDIA OptiX GPU not detected — refusing CPU fallback.")

    scene.cycles.device = "GPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.015
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPTIX"
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.use_auto_tile = False

    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
    scene.view_settings.exposure = -0.15


def make_mat(
    name: str,
    color: tuple[float, float, float, float],
    *,
    roughness: float = 0.35,
    metallic: float = 0.0,
    emission: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
    transmission: float = 0.0,
    ior: float = 1.48,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "IOR" in bsdf.inputs:
        bsdf.inputs["IOR"].default_value = ior
    if transmission > 0.0 and "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = transmission
    if emission is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = emission
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def add_box(
    name: str,
    loc: tuple[float, float, float],
    scale: tuple[float, float, float],
    mat: bpy.types.Material,
    *,
    parent: bpy.types.Object | None = None,
    bevel: float = 0.0,
    rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    if bevel > 0.0:
        bev = obj.modifiers.new(name="Bevel", type="BEVEL")
        bev.width = bevel
        bev.segments = 3
        for p in obj.data.polygons:
            p.use_smooth = True
    if parent is not None:
        obj.parent = parent
    return obj


def add_cyl(
    name: str,
    loc: tuple[float, float, float],
    radius: float,
    depth: float,
    mat: bpy.types.Material,
    *,
    rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
    parent: bpy.types.Object | None = None,
    verts: int = 36,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(mat)
    for p in obj.data.polygons:
        p.use_smooth = True
    if parent is not None:
        obj.parent = parent
    return obj


def add_bezier_cable(
    name: str,
    pts: list[tuple[float, float, float]],
    radius: float,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    curve_data = bpy.data.curves.new(name=f"{name}_Curve", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.resolution_u = 28
    curve_data.bevel_depth = radius
    curve_data.bevel_resolution = 10

    spline = curve_data.splines.new("CATMULL_ROM" if hasattr(curve_data.splines, "CATMULL_ROM") else "NURBS")
    spline.points.add(len(pts) - 1)
    for i, (x, y, z) in enumerate(pts):
        spline.points[i].co = (x, y, z, 1.0)
    spline.use_endpoint_u = True

    obj = bpy.data.objects.new(name, curve_data)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def build_flagship_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)

    # 1. Cinematic Deep Twilight Gradient World & 3-Point Studio + Rim Lighting
    world = bpy.data.worlds.new("HeroTwilight")
    bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.012, 0.024, 0.048, 1.0)
    bg.inputs["Strength"].default_value = 1.15
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    lights = [
        # Main cool-white studio key light on exploded O-RU front/right
        ("HeroKey", (2.6, -3.4, 3.6), 420.0, 2.4, (0.88, 0.94, 1.0)),
        # Warm rim/fill light on gold patches & copper heatsink edges
        ("WarmRim", (-2.8, -1.5, 2.9), 260.0, 2.0, (1.0, 0.86, 0.68)),
        # Cyan-emerald under-accent for optical fronthaul & FPGA PCB
        ("CyanAccent", (0.9, -2.2, 0.55), 140.0, 1.6, (0.18, 0.88, 0.95)),
        # NVIDIA-green rim accent over GPU Neural O-DU server rack
        ("NvidiaRackKey", (2.9, 0.4, 2.8), 310.0, 2.2, (0.62, 1.0, 0.35)),
        # Top specular hair light for CNC aluminum fins
        ("TopSpec", (0.2, 0.4, 4.8), 340.0, 2.8, (0.92, 0.96, 1.0)),
    ]
    for lname, loc, energy, sz, col in lights:
        bpy.ops.object.light_add(type="AREA", location=loc)
        lt = bpy.context.active_object
        lt.name = lname
        lt.data.energy = energy
        lt.data.size = sz
        lt.data.color = col
        # Aim light toward scene center
        direction = mathutils.Vector((0.55, 0.45, 1.45)) - mathutils.Vector(loc)
        lt.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    # 2. PBR Materials
    m_floor = make_mat("DarkTechDeck", (0.022, 0.028, 0.038, 1.0), roughness=0.22, metallic=0.65)
    m_alu_dark = make_mat("AnodizedAlu", (0.20, 0.23, 0.27, 1.0), roughness=0.24, metallic=0.93)
    m_alu_bright = make_mat("CNCBrushedAlu", (0.62, 0.66, 0.71, 1.0), roughness=0.20, metallic=0.95)
    m_steel = make_mat("StainlessGuide", (0.76, 0.79, 0.83, 1.0), roughness=0.15, metallic=0.97)
    m_pcb_blue = make_mat("AUP_ZU3_SolderMask", (0.025, 0.13, 0.30, 1.0), roughness=0.28, metallic=0.15)
    m_pcb_rf = make_mat("RF_GreenMask", (0.03, 0.20, 0.11, 1.0), roughness=0.30, metallic=0.15)
    m_bga_lid = make_mat("XCZU3EG_NickelLid", (0.72, 0.75, 0.79, 1.0), roughness=0.18, metallic=0.95)
    m_ic_black = make_mat("IC_Epoxy", (0.04, 0.045, 0.05, 1.0), roughness=0.38, metallic=0.08)
    m_copper = make_mat("ElectroCopper", (0.90, 0.49, 0.20, 1.0), roughness=0.17, metallic=0.97)
    m_gold = make_mat("ENIG_Gold", (0.99, 0.78, 0.20, 1.0), roughness=0.13, metallic=0.99)
    m_rogers = make_mat("RogersRO4350B", (0.83, 0.81, 0.73, 1.0), roughness=0.34, metallic=0.04)
    m_radome = make_mat("CutawayRadome", (0.82, 0.88, 0.95, 1.0), roughness=0.10, metallic=0.0, transmission=0.72, ior=1.52)
    m_led_grn = make_mat("EmeraldLED", (0.06, 0.92, 0.35, 1.0), roughness=0.15, emission=(0.06, 0.95, 0.35, 1.0), emission_strength=6.0)
    m_led_cyn = make_mat("CyanOptical", (0.02, 0.68, 0.98, 1.0), roughness=0.12, emission=(0.02, 0.72, 1.0, 1.0), emission_strength=4.8)
    m_gan_glow = make_mat("GaNDieAccent", (0.05, 0.82, 0.58, 1.0), roughness=0.18, metallic=0.5, emission=(0.04, 0.85, 0.60, 1.0), emission_strength=4.2)
    m_nv_green = make_mat("NvidiaGreen", (0.38, 0.72, 0.0, 1.0), roughness=0.20, emission=(0.42, 0.82, 0.02, 1.0), emission_strength=5.2)
    m_obsidian = make_mat("ServerObsidian", (0.045, 0.05, 0.06, 1.0), roughness=0.26, metallic=0.84)

    # Reflective studio/rooftop deck
    add_box("RooftopDeck", (0.8, 12.0, -0.06), (48.0, 56.0, 0.12), m_floor)

    # -------------------------------------------------------------------------
    # 3. Exploded 4-Layer 7.80 GHz Open-6G AI-O-RU Assembly (Hero Left-Center)
    # -------------------------------------------------------------------------
    bpy.ops.object.empty_add(
        type="PLAIN_AXES",
        location=(-0.55, 0.25, 1.36),
        rotation=(math.radians(7.0), math.radians(-5.0), math.radians(-46.0)),
    )
    oru_root = bpy.context.active_object
    oru_root.name = "Exploded_ORU_Root"

    # Wide exploded Y offsets along assembly axis so all 4 layers (Array, GaN RF, XCZU3EG FPGA, Heatsink) are 100% visible!
    y_heatsink = 0.84
    y_fpga     = 0.28
    y_rf_pa    = -0.28
    y_antenna  = -0.84
    y_radome   = -1.08

    # 4 Stainless Alignment Guide Rails + Standoff Collars connecting the exploded stack
    for gx, gz in [(-0.46, 0.46), (0.46, 0.46), (-0.46, -0.46), (0.46, -0.46)]:
        add_cyl(
            f"ExplodeRail_{gx}_{gz}",
            (gx, (y_heatsink + y_antenna) * 0.5, gz),
            0.009,
            abs(y_heatsink - y_antenna) + 0.06,
            m_steel,
            rot=(math.radians(90.0), 0.0, 0.0),
            parent=oru_root,
        )
        add_cyl(f"HexNut_{gx}_{gz}", (gx, y_antenna - 0.025, gz), 0.020, 0.024, m_gold, rot=(math.radians(90.0), 0.0, 0.0), parent=oru_root, verts=6)

    # LAYER 1 (Rear): CNC Finned Aluminum O-RU Heatsink Housing + Dual SFP28 Cages
    add_box("ORU_RearHousing", (0.0, y_heatsink, 0.0), (1.06, 0.11, 1.06), m_alu_dark, parent=oru_root, bevel=0.018)
    add_box("ORU_InnerCavityRim", (0.0, y_heatsink - 0.055, 0.0), (0.98, 0.04, 0.98), m_alu_bright, parent=oru_root, bevel=0.008)
    for fi in range(-9, 10):
        add_box(f"HeatsinkFin_{fi}", (fi * 0.052, y_heatsink + 0.10, 0.0), (0.015, 0.12, 1.00), m_alu_bright, parent=oru_root, bevel=0.002)
    # Bottom Dual 25G SFP28 Optical Transceiver Ports & Weatherproof Gland
    for si, sx in enumerate([-0.16, 0.04]):
        add_box(f"SFP28_Housing_{si}", (sx, y_heatsink - 0.02, -0.56), (0.11, 0.14, 0.10), m_steel, parent=oru_root, bevel=0.004)
        add_cyl(f"SFP28_Boot_{si}", (sx, y_heatsink - 0.02, -0.64), 0.024, 0.10, m_led_cyn, parent=oru_root)

    # LAYER 2 (Mid-Rear): Real Digital AUP-ZU3 (AMD Zynq UltraScale+ XCZU3EG) Digital FPGA Board
    add_box("AUP_ZU3_PCB", (0.0, y_fpga, 0.0), (0.92, 0.028, 0.92), m_pcb_blue, parent=oru_root, bevel=0.006)
    # Gold edge ground ring on PCB
    for ex, ez, sx, sz in [(0.0, 0.445, 0.88, 0.018), (0.0, -0.445, 0.88, 0.018), (-0.445, 0.0, 0.018, 0.88), (0.445, 0.0, 0.018, 0.88)]:
        add_box(f"PCB_GoldRim_{ex}_{ez}", (ex, y_fpga - 0.015, ez), (sx, 0.004, sz), m_gold, parent=oru_root)
    # Central XCZU3EG MPSoC Package + Substrate + Brushed Nickel Lid + Copper Finned Heatsink Cutaway
    add_box("XCZU3EG_Sub", (0.0, y_fpga - 0.022, 0.02), (0.28, 0.016, 0.28), m_pcb_rf, parent=oru_root, bevel=0.003)
    add_box("XCZU3EG_Lid", (0.0, y_fpga - 0.036, 0.02), (0.22, 0.018, 0.22), m_bga_lid, parent=oru_root, bevel=0.004)
    for cf in range(-4, 5):
        add_box(f"FPGA_CuFin_{cf}", (cf * 0.022, y_fpga - 0.056, 0.02), (0.008, 0.028, 0.20), m_copper, parent=oru_root)
    # 4 LPDDR4 Memory Dies + PMIC Inductors + Copper Microstrip Bus + Status LEDs
    for di, (dx, dz) in enumerate([(-0.26, 0.18), (-0.26, 0.02), (-0.26, -0.14), (0.26, 0.10)]):
        add_box(f"DRAM_{di}", (dx, y_fpga - 0.024, dz), (0.11, 0.016, 0.08), m_ic_black, parent=oru_root, bevel=0.002)
    for li in range(5):
        add_box(f"PMIC_Choke_{li}", (0.26, y_fpga - 0.026, -0.06 - li * 0.065), (0.065, 0.024, 0.05), m_alu_dark, parent=oru_root, bevel=0.003)
        add_box(f"ZU3_LED_{li}", (0.38, y_fpga - 0.022, 0.28 - li * 0.055), (0.024, 0.014, 0.024), m_led_grn if li < 4 else m_led_cyn, parent=oru_root)
    for ti in range(-6, 7):
        add_box(f"CuTrace_{ti}", (ti * 0.024, y_fpga - 0.016, -0.26), (0.006, 0.003, 0.30), m_gold, parent=oru_root)

    # LAYER 3 (Mid-Front): Quad-Channel 7.80 GHz GaN PA & RF Transceiver Module
    add_box("RF_CarrierPlate", (0.0, y_rf_pa, 0.0), (0.88, 0.032, 0.88), m_alu_bright, parent=oru_root, bevel=0.006)
    add_box("RF_PCB", (0.0, y_rf_pa - 0.022, 0.0), (0.82, 0.016, 0.82), m_pcb_rf, parent=oru_root, bevel=0.004)
    for qi, (qx, qz) in enumerate([(-0.21, 0.21), (0.21, 0.21), (-0.21, -0.21), (0.21, -0.21)]):
        # Milled Nickel-Silver EMI Shield Cavity Frame +Glowing GaN-on-SiC PA Die on Copper Spreader
        add_box(f"PA_ShieldRim_{qi}", (qx, y_rf_pa - 0.045, qz), (0.30, 0.034, 0.30), m_steel, parent=oru_root, bevel=0.005)
        add_box(f"PA_CuFlange_{qi}", (qx, y_rf_pa - 0.056, qz), (0.18, 0.018, 0.14), m_copper, parent=oru_root, bevel=0.003)
        add_box(f"GaN_MMIC_Die_{qi}", (qx, y_rf_pa - 0.068, qz), (0.085, 0.012, 0.065), m_gan_glow, parent=oru_root, bevel=0.002)
        # Dual H/V Gold SMP Blind-Mate RF Coax Bullets projecting forward into the RO4350B Antenna Array
        add_cyl(f"SMP_H_{qi}", (qx + 0.075, y_rf_pa - 0.095, qz), 0.018, 0.085, m_gold, rot=(math.radians(90.0), 0.0, 0.0), parent=oru_root)
        add_cyl(f"SMP_V_{qi}", (qx, y_rf_pa - 0.095, qz + 0.075), 0.018, 0.085, m_gold, rot=(math.radians(90.0), 0.0, 0.0), parent=oru_root)

    # LAYER 4 (Front): Ansys HFSS 7.80 GHz 2x2 Dual-Pol (8-Port 4T4R) Rogers RO4350B Array + Cutaway Radome
    add_box("RO4350B_GroundBack", (0.0, y_antenna + 0.014, 0.0), (0.86, 0.006, 0.86), m_copper, parent=oru_root)
    add_box("RO4350B_Substrate", (0.0, y_antenna, 0.0), (0.86, 0.024, 0.86), m_rogers, parent=oru_root, bevel=0.004)
    for ri, pz in enumerate([-0.21, 0.21]):
        for ci, px in enumerate([-0.21, 0.21]):
            add_box(f"HFSS_Patch_{ri}_{ci}", (px, y_antenna - 0.016, pz), (0.25, 0.008, 0.25), m_copper, parent=oru_root, bevel=0.002)
            # Tuning corner chamfers / dual-pol feed pins + microstrip matching stubs
            add_cyl(f"FeedPinH_{ri}_{ci}", (px + 0.075, y_antenna - 0.022, pz), 0.014, 0.016, m_gold, rot=(math.radians(90.0), 0.0, 0.0), parent=oru_root)
            add_cyl(f"FeedPinV_{ri}_{ci}", (px, y_antenna - 0.022, pz + 0.075), 0.014, 0.016, m_gold, rot=(math.radians(90.0), 0.0, 0.0), parent=oru_root)
            add_box(f"StubH_{ri}_{ci}", (px + 0.145, y_antenna - 0.015, pz), (0.055, 0.005, 0.018), m_gold, parent=oru_root)
            add_box(f"StubV_{ri}_{ci}", (px, y_antenna - 0.015, pz + 0.145), (0.018, 0.005, 0.055), m_gold, parent=oru_root)

    # Half-Cutaway Translucent Protective Radome Shell on lower-left half to reveal upper-right copper patches directly
    add_box("RadomeCutaway", (-0.22, y_radome, -0.22), (0.50, 0.018, 0.50), m_radome, parent=oru_root, bevel=0.008)

    # Support Pedestal / Mast Clamp under Rear Housing
    add_cyl("HeroMastStub", (-0.02, 0.82, 0.42), 0.068, 0.86, m_alu_dark)

    # -------------------------------------------------------------------------
    # 4. Edge AI-RAN GPU Neural O-DU Server Rack (Midground Right) + Optical Fiber
    # -------------------------------------------------------------------------
    rack_x, rack_y, rack_z = 2.35, 1.35, 1.24
    rack_rot = (0.0, 0.0, math.radians(28.0))
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(rack_x, rack_y, rack_z), rotation=rack_rot)
    odu_root = bpy.context.active_object
    odu_root.name = "GPU_ODU_Root"

    add_box("ODU_Cabinet", (0.0, 0.0, 0.0), (1.18, 0.95, 2.25), m_obsidian, parent=odu_root, bevel=0.025)
    add_box("ODU_BezelFrame", (0.0, -0.48, 0.0), (1.10, 0.03, 2.14), m_alu_dark, parent=odu_root, bevel=0.01)
    # 4 GPU AI-RAN Compute Blades (Sionna NR PHY + Neural PUSCH Rx + OCUDU Split-7.2x O-DU)
    for bi in range(4):
        bz = -0.58 + bi * 0.39
        add_box(f"GPU_Blade_{bi}", (0.0, -0.50, bz), (1.00, 0.04, 0.28), m_alu_dark, parent=odu_root, bevel=0.006)
        add_box(f"GPU_AccentBar_{bi}", (-0.08, -0.525, bz + 0.07), (0.74, 0.012, 0.028), m_nv_green, parent=odu_root)
        for vi in range(-5, 6):
            add_box(f"GPU_Vent_{bi}_{vi}", (vi * 0.065, -0.522, bz - 0.04), (0.035, 0.008, 0.09), m_obsidian, parent=odu_root)
        # Dual QSFP28/SFP28 Optical NIC Transceivers on right side of blade
        add_box(f"NIC_Port_{bi}", (0.40, -0.525, bz), (0.11, 0.025, 0.07), m_steel, parent=odu_root)
        add_box(f"NIC_ActLED_{bi}", (0.40, -0.538, bz + 0.05), (0.07, 0.008, 0.016), m_led_cyn, parent=odu_root)

    # Twin Glowing Single-Mode Optical Split-7.2x Fronthaul Fibers sweeping from O-RU SFP28 to GPU O-DU Rack
    fiber_pts_a = [
        (-0.08, 0.72, 0.74),
        (0.25, 0.35, 0.24),
        (0.95, 0.38, 0.20),
        (1.65, 0.65, 0.52),
        (2.42, 0.82, 0.98),
    ]
    fiber_pts_b = [
        (0.06, 0.78, 0.74),
        (0.42, 0.45, 0.28),
        (1.08, 0.48, 0.26),
        (1.76, 0.74, 0.64),
        (2.48, 0.86, 1.36),
    ]
    add_bezier_cable("OpticalFronthaul_DL", fiber_pts_a, 0.013, m_led_cyn)
    add_bezier_cable("OpticalFronthaul_UL", fiber_pts_b, 0.011, m_gan_glow)

    # Luminous eCPRI packet spheres along optical fiber
    for idx, t_p in enumerate([(0.16, 0.42, 0.34), (0.82, 0.37, 0.21), (1.48, 0.58, 0.43), (2.08, 0.76, 0.78)]):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.028, location=t_p)
        sp = bpy.context.active_object
        sp.name = f"OpticalPulse_{idx}"
        sp.data.materials.append(m_led_cyn if idx % 2 == 0 else m_nv_green)

    # -------------------------------------------------------------------------
    # 5. Futuristic Urban / Smart-Industrial 6G Corridor Background (Bokeh)
    # -------------------------------------------------------------------------
    m_bldg = make_mat("CityTower", (0.035, 0.055, 0.09, 1.0), roughness=0.22, metallic=0.68)
    m_win_warm = make_mat("CityWinWarm", (1.0, 0.78, 0.42, 1.0), emission=(1.0, 0.78, 0.42, 1.0), emission_strength=3.6)
    m_win_cyan = make_mat("CityWinCyan", (0.10, 0.75, 1.0, 1.0), emission=(0.10, 0.75, 1.0, 1.0), emission_strength=4.0)

    towers = [
        (-10.5, 24.0, 6.5, 4.2, 5.0, 13.0),
        (-5.8, 28.0, 8.5, 3.8, 5.5, 17.0),
        (-1.2, 31.0, 10.5, 4.4, 6.0, 21.0),
        (3.6, 27.0, 7.8, 4.0, 5.2, 15.6),
        (8.4, 30.0, 9.2, 4.5, 6.0, 18.4),
        (13.5, 25.0, 7.0, 4.2, 5.0, 14.0),
    ]
    for ti, (tx, ty, tz, sx, sy, sz) in enumerate(towers):
        add_box(f"BgTower_{ti}", (tx, ty, tz), (sx, sy, sz), m_bldg, bevel=0.06)
        for wz in range(2, int(sz), 2):
            for wx_i in (-1, 0, 1):
                wmat = m_win_cyan if (ti + wz + wx_i) % 3 == 0 else m_win_warm
                add_box(
                    f"BgWin_{ti}_{wz}_{wx_i}",
                    (tx + wx_i * (sx * 0.26), ty - sy * 0.51, float(wz)),
                    (sx * 0.18, 0.06, 0.20),
                    wmat,
                )

    # Subtle 7.8 GHz FR3 Beam Rays in Background Corridor
    m_beam = make_mat("FR3Beam", (0.04, 0.78, 0.92, 1.0), roughness=0.2, emission=(0.04, 0.80, 0.95, 1.0), emission_strength=2.4)
    for bi, dst in enumerate([(-4.2, 20.0, 1.0), (0.8, 22.0, 1.3), (5.8, 20.5, 1.0)]):
        p0 = mathutils.Vector((0.2, 5.0, 6.2))
        p1 = mathutils.Vector(dst)
        dv = p1 - p0
        bm = add_cyl(f"BgFR3Beam_{bi}", tuple((p0 + p1) * 0.5), 0.022, dv.length, m_beam)
        bm.rotation_euler = dv.to_track_quat("Z", "Y").to_euler()

    # -------------------------------------------------------------------------
    # 6. Camera Framing & Optical Depth-of-Field (35mm Wide Studio Hero, f/4.0)
    # -------------------------------------------------------------------------
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(-0.35, 0.10, 1.34))
    focus_empty = bpy.context.active_object
    focus_empty.name = "HeroFocusPoint"

    bpy.ops.object.camera_add(location=(0.68, -5.65, 1.82))
    cam = bpy.context.active_object
    cam.name = "HeroCamera"
    bpy.context.scene.camera = cam
    cam.data.lens = 35.0
    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = focus_empty
    cam.data.dof.aperture_fstop = 4.2

    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0.68, 0.55, 1.32))
    aim_empty = bpy.context.active_object
    aim_empty.name = "HeroAimTarget"
    trk = cam.constraints.new(type="TRACK_TO")
    trk.target = aim_empty
    trk.track_axis = "TRACK_NEGATIVE_Z"
    trk.up_axis = "UP_Y"


def main() -> None:
    args = parse_args()
    build_flagship_scene()
    configure_optix_gpu_only(args.samples)
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)
    print(f"[HERO-RENDER-OK] Saved 1920x1080 Cycles OptiX render -> {out_path}", flush=True)


if __name__ == "__main__":
    main()
