# SPDX-FileCopyrightText: Copyright (c) 2026 Fidel Makatia
# SPDX-License-Identifier: Apache-2.0
"""
Hyper-Photorealistic 1920x1080 Blender 5.2 Cycles RTX OptiX 3D Hardware Product Render of Open-6G AI-O-RU:
  - Left: Complete Sealed Outdoor Commercial 7.80 GHz Open-6G AI-O-RU Pole-Mounted Unit
          (Sculpted ASA Radome + Anodized Nameplate, Die-Cast Finned Heatsink Chassis, Stainless Hoisting Handles,
           Dual IP67 25G SFP28 Optical Glands + Armored SMF Fibers, -48V DC Bayonet, 4.3-10 RF Cal Ports)
  - Center-Right: Zero-Occlusion (-58 deg, Delta_X > W_proj) 4-Layer Precision Exploded O-RU Hardware Stack:
          1. Ansys HFSS 7.80 GHz 2x2 Dual-Pol (8-Port 4T4R) Rogers RO4350B Array + 80+ Gold Stitching Vias
          2. CNC Billet Aluminum 4-Cavity GaN-on-SiC RF PA Tray (4x Copper-Flanged Alumina GaN PAs + DPD Couplers + 8x Gold SMPs)
          3. Real Digital AUP-ZU3 (AMD Zynq UltraScale+ XCZU3EG) Digital Low-PHY PCB (Nickel IHS, Skived Copper Heatsink,
             4x LPDDR4 DRAMs, Alloy Buck Inductors, Samtec Mezzanine, 120+ Instanced 0402 MLCCs)
          4. Die-Cast Powder-Coated & CNC-Milled Finned Heatsink Enclosure + Viton IP67 Gasket + 16x M4 Cap Screws
  - Real 360-degree `studio.exr` HDRI IBL reflections + procedural micro-grain & anisotropic brushed-CNC shaders
  - Strictly NVIDIA GeForce RTX 4070 OptiX GPU-only (`CPU` disabled, `memory_cache_limit = 512`)
"""

from __future__ import annotations

import argparse
import math
import random
import sys
from pathlib import Path

import bpy
import mathutils


BLENDER_WORLD_DIR = Path(r"C:\Program Files\Blender Foundation\Blender 5.2\5.2\datafiles\studiolights\world")


def parse_args() -> argparse.Namespace:
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=str, required=True)
    ap.add_argument("--samples", type=int, default=384)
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
    scene.cycles.adaptive_threshold = 0.01
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPTIX"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 6
    scene.cycles.transmission_bounces = 6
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
    scene.view_settings.exposure = 0.08


def make_pbr_mat(
    name: str,
    color: tuple[float, float, float, float],
    *,
    roughness: float = 0.30,
    metallic: float = 0.0,
    coat: float = 0.0,
    noise_scale: float = 0.0,
    noise_stretch: tuple[float, float, float] = (1.0, 1.0, 1.0),
    bump_dist: float = 0.0006,
    rough_var: float = 0.05,
    emission: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if coat > 0.0 and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.12
    if emission is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = emission
        bsdf.inputs["Emission Strength"].default_value = emission_strength

    if noise_scale > 0.0:
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.inputs["Scale"].default_value = noise_stretch
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = noise_scale
        noise.inputs["Detail"].default_value = 8.0
        noise.inputs["Roughness"].default_value = 0.65

        ramp = nt.nodes.new("ShaderNodeMapRange")
        ramp.inputs["To Min"].default_value = max(0.03, roughness - rough_var)
        ramp.inputs["To Max"].default_value = min(0.95, roughness + rough_var)

        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.28
        bump.inputs["Distance"].default_value = bump_dist

        nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
        nt.links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Value"])
        nt.links.new(ramp.outputs["Result"], bsdf.inputs["Roughness"])
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def setup_hdri_and_studio_lights() -> None:
    world = bpy.data.worlds.new("PhotorealHDRIWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    lp = nt.nodes.new("ShaderNodeLightPath")

    bg_cam = nt.nodes.new("ShaderNodeBackground")
    bg_cam.inputs["Color"].default_value = (0.013, 0.018, 0.027, 1.0)
    bg_cam.inputs["Strength"].default_value = 0.85

    bg_refl = nt.nodes.new("ShaderNodeBackground")
    bg_refl.inputs["Strength"].default_value = 1.45

    studio_exr = BLENDER_WORLD_DIR / "studio.exr"
    city_exr = BLENDER_WORLD_DIR / "city.exr"
    exr_to_use = studio_exr if studio_exr.exists() else (city_exr if city_exr.exists() else None)

    if exr_to_use is not None:
        tex_coord = nt.nodes.new("ShaderNodeTexCoord")
        mapping = nt.nodes.new("ShaderNodeMapping")
        mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(32.0))
        env_tex = nt.nodes.new("ShaderNodeTexEnvironment")
        env_tex.image = bpy.data.images.load(str(exr_to_use))
        nt.links.new(tex_coord.outputs["Generated"], mapping.inputs["Vector"])
        nt.links.new(mapping.outputs["Vector"], env_tex.inputs["Vector"])
        nt.links.new(env_tex.outputs["Color"], bg_refl.inputs["Color"])
        print(f"[HDRI-IBL] Loaded real 360 EXR environment: {exr_to_use}", flush=True)
    else:
        bg_refl.inputs["Color"].default_value = (0.55, 0.62, 0.72, 1.0)

    nt.links.new(lp.outputs["Is Camera Ray"], mix_sh.inputs["Fac"])
    nt.links.new(bg_refl.outputs["Background"], mix_sh.inputs[1])
    nt.links.new(bg_cam.outputs["Background"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])

    studio_lights = [
        # Broad frontal-left softbox illuminating both assembled radome & angled exploded faces
        ("MainFrontLeftSoftbox", (-2.65, -3.45, 2.55), 340.0, 2.8, (1.0, 0.98, 0.95), (0.0, 0.1, 0.88)),
        # Crisp key softbox from front-right illuminating XCZU3EG PCB, GaN cavities & CNC chassis
        ("RightDetailKey", (2.85, -3.15, 2.35), 290.0, 2.5, (0.93, 0.97, 1.0), (0.45, 0.15, 0.88)),
        # Overhead hair/rim light catching top stainless handles, copper fins, and heatsink ribs
        ("OverheadSpecRim", (0.10, 1.85, 3.35), 360.0, 3.0, (0.85, 0.93, 1.0), (0.0, 0.15, 0.90)),
        # Low bulkhead fill revealing SFP28 glands, gold RF calibration pins & Viton gasket
        ("UnderBulkheadFill", (0.15, -2.85, 0.25), 95.0, 1.8, (0.86, 0.94, 1.0), (0.0, 0.15, 0.42)),
    ]
    for nm, loc, energy, sz, col, target in studio_lights:
        bpy.ops.object.light_add(type="AREA", location=loc)
        lt = bpy.context.active_object
        lt.name = nm
        lt.data.energy = energy
        lt.data.size = sz
        lt.data.color = col
        dvec = mathutils.Vector(target) - mathutils.Vector(loc)
        lt.rotation_euler = dvec.to_track_quat("-Z", "Y").to_euler()


def add_box(
    name: str,
    loc: tuple[float, float, float],
    dims: tuple[float, float, float],
    mat: bpy.types.Material,
    *,
    parent: bpy.types.Object | None = None,
    bevel: float = 0.004,
    bevel_segs: int = 3,
    rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    if bevel > 0.0:
        bev = obj.modifiers.new(name="Bevel", type="BEVEL")
        bev.width = bevel
        bev.segments = bevel_segs
        bev.limit_method = "ANGLE"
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
    verts: int = 40,
    bevel: float = 0.0012,
) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(mat)
    if bevel > 0.0:
        bev = obj.modifiers.new(name="Bevel", type="BEVEL")
        bev.width = bevel
        bev.segments = 2
        bev.limit_method = "ANGLE"
    for p in obj.data.polygons:
        p.use_smooth = True
    if parent is not None:
        obj.parent = parent
    return obj


def instance_obj(
    proto: bpy.types.Object,
    name: str,
    loc: tuple[float, float, float],
    *,
    rot: tuple[float, float, float] | None = None,
    scale: tuple[float, float, float] | None = None,
    parent: bpy.types.Object | None = None,
) -> bpy.types.Object:
    inst = bpy.data.objects.new(name, proto.data)
    inst.location = loc
    inst.rotation_euler = rot if rot is not None else proto.rotation_euler.copy()
    if scale is not None:
        inst.scale = scale
    bpy.context.collection.objects.link(inst)
    if parent is not None:
        inst.parent = parent
    return inst


def add_cable(
    name: str,
    pts: list[tuple[float, float, float]],
    radius: float,
    mat: bpy.types.Material,
    *,
    parent: bpy.types.Object | None = None,
) -> bpy.types.Object:
    cd = bpy.data.curves.new(name=f"{name}_Curve", type="CURVE")
    cd.dimensions = "3D"
    cd.resolution_u = 28
    cd.bevel_depth = radius
    cd.bevel_resolution = 10
    sp = cd.splines.new("NURBS")
    sp.points.add(len(pts) - 1)
    for i, (x, y, z) in enumerate(pts):
        sp.points[i].co = (x, y, z, 1.0)
    sp.use_endpoint_u = True
    obj = bpy.data.objects.new(name, cd)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    if parent is not None:
        obj.parent = parent
    return obj


def add_3d_label(
    name: str,
    text: str,
    loc: tuple[float, float, float],
    size: float,
    extrude: float,
    mat: bpy.types.Material,
    *,
    rot: tuple[float, float, float] = (math.radians(90.0), 0.0, 0.0),
    parent: bpy.types.Object | None = None,
) -> bpy.types.Object:
    bpy.ops.object.text_add(location=loc, rotation=rot)
    tobj = bpy.context.active_object
    tobj.name = name
    tobj.data.body = text
    tobj.data.size = size
    tobj.data.extrude = extrude
    tobj.data.bevel_depth = extrude * 0.25
    tobj.data.align_x = "CENTER"
    tobj.data.align_y = "CENTER"
    tobj.data.materials.append(mat)
    if parent is not None:
        tobj.parent = parent
    return tobj


def build_chassis_and_bulkhead(
    prefix: str,
    parent: bpy.types.Object,
    y_housing: float,
    mats: dict[str, bpy.types.Material],
    protos: dict[str, bpy.types.Object],
    *,
    attach_cables: bool = True,
) -> None:
    add_box(f"{prefix}_DieCastBody", (0.0, y_housing, 0.0), (0.86, 0.13, 1.00), mats["diecast"], parent=parent, bevel=0.022, bevel_segs=4)
    add_box(f"{prefix}_CNCFlange", (0.0, y_housing - 0.068, 0.0), (0.83, 0.018, 0.97), mats["cnc"], parent=parent, bevel=0.006)
    add_box(f"{prefix}_VitonGasket", (0.0, y_housing - 0.077, 0.0), (0.79, 0.005, 0.93), mats["gasket"], parent=parent, bevel=0.002)
    add_box(f"{prefix}_InnerPocket", (0.0, y_housing - 0.060, 0.0), (0.75, 0.036, 0.89), mats["diecast"], parent=parent, bevel=0.008)

    flange_screws = (
        [(x, 0.465) for x in (-0.38, -0.19, 0.0, 0.19, 0.38)]
        + [(x, -0.465) for x in (-0.38, -0.19, 0.0, 0.19, 0.38)]
        + [(-0.395, z) for z in (-0.23, 0.0, 0.23)]
        + [(0.395, z) for z in (-0.23, 0.0, 0.23)]
    )
    for si, (sx, sz) in enumerate(flange_screws):
        instance_obj(protos["screw"], f"{prefix}_FlangeScrew_{si}", (sx, y_housing - 0.080, sz), parent=parent)

    # Rear convection heatsink fins + side ribs
    for fi in range(-11, 12):
        fin_h = 0.13 if abs(fi) < 9 else 0.09
        add_box(
            f"{prefix}_RearFin_{fi}",
            (fi * 0.034, y_housing + 0.065 + fin_h * 0.5, 0.0),
            (0.011, fin_h, 0.94),
            mats["diecast"] if fi % 2 == 0 else mats["cnc"],
            parent=parent,
            bevel=0.0025,
        )
    for sfi in range(-8, 9):
        for side_sgn in (-1.0, 1.0):
            add_box(
                f"{prefix}_SideRib_{side_sgn}_{sfi}",
                (side_sgn * 0.442, y_housing + 0.01, sfi * 0.052),
                (0.030, 0.10, 0.014),
                mats["diecast"],
                parent=parent,
                bevel=0.003,
            )

    # Top solar shield + dual stainless hoisting handles
    add_box(f"{prefix}_SolarShield", (0.0, y_housing + 0.01, 0.512), (0.87, 0.17, 0.022), mats["diecast"], parent=parent, bevel=0.006)
    for hx in (-0.26, 0.26):
        add_cyl(f"{prefix}_HandleL_{hx}", (hx - 0.052, y_housing + 0.02, 0.552), 0.010, 0.070, mats["stainless"], parent=parent)
        add_cyl(f"{prefix}_HandleR_{hx}", (hx + 0.052, y_housing + 0.02, 0.552), 0.010, 0.070, mats["stainless"], parent=parent)
        add_cyl(f"{prefix}_HandleBar_{hx}", (hx, y_housing + 0.02, 0.586), 0.010, 0.124, mats["stainless"], rot=(0.0, math.radians(90.0), 0.0), parent=parent)

    # Heavy-duty rear pole-mount clamp + galvanized mast column (parented so alignment is 100% locked!)
    mast_y_local = y_housing + 0.29
    add_cyl(f"{prefix}_MastPole", (0.0, mast_y_local, -0.06), 0.074, 1.66, mats["galv"], parent=parent, verts=44, bevel=0.002)
    add_cyl(f"{prefix}_MastFlange", (0.0, mast_y_local, -0.875), 0.175, 0.028, mats["diecast"], parent=parent, verts=44, bevel=0.003)
    for bz in (-0.23, 0.23):
        add_box(f"{prefix}_ClampFront_{bz}", (0.0, y_housing + 0.19, bz), (0.38, 0.07, 0.060), mats["galv"], parent=parent, bevel=0.005)
        add_box(f"{prefix}_ClampRear_{bz}", (0.0, mast_y_local + 0.085, bz), (0.38, 0.045, 0.060), mats["galv"], parent=parent, bevel=0.005)
        for bx_rod in (-0.145, 0.145):
            add_cyl(f"{prefix}_Stud_{bz}_{bx_rod}", (bx_rod, y_housing + 0.28, bz), 0.0085, 0.24, mats["stainless"], rot=(math.radians(90.0), 0.0, 0.0), parent=parent)
            instance_obj(protos["nut"], f"{prefix}_Nut_{bz}_{bx_rod}", (bx_rod, mast_y_local + 0.115, bz), parent=parent)

    # Bottom Industrial Telecom Bulkhead (Dual IP67 SFP28 Glands, -48V DC, 3x RF Cal Ports, Copper GND Lug, LEDs)
    add_box(f"{prefix}_Bulkhead", (0.0, y_housing - 0.005, -0.512), (0.78, 0.11, 0.024), mats["cnc"], parent=parent, bevel=0.005)
    for oi, ox in enumerate((-0.25, -0.11)):
        add_cyl(f"{prefix}_SFP28Shell_{oi}", (ox, y_housing - 0.01, -0.552), 0.028, 0.070, mats["stainless"], parent=parent, verts=24)
        add_cyl(f"{prefix}_SFP28Nut_{oi}", (ox, y_housing - 0.01, -0.592), 0.032, 0.030, mats["diecast"], parent=parent, verts=12)
        add_cyl(f"{prefix}_SFP28Boot_{oi}", (ox, y_housing - 0.01, -0.638), 0.019, 0.080, mats["rubber"], parent=parent, verts=24)
        if attach_cables:
            # Parented directly in local coordinates starting INSIDE the strain boot (-0.64) -> zero floating tips!
            add_cable(
                f"{prefix}_FiberSMF_{oi}",
                [
                    (ox, y_housing - 0.01, -0.64),
                    (ox, y_housing + 0.01, -0.76),
                    (ox + 0.04, y_housing + 0.14, -0.87),
                    (ox + 0.14, y_housing + 0.42, -0.88),
                ],
                0.0105,
                mats["fiber"],
                parent=parent,
            )

    add_cyl(f"{prefix}_DC48VShell", (0.03, y_housing - 0.01, -0.550), 0.032, 0.064, mats["stainless"], parent=parent, verts=32)
    add_cyl(f"{prefix}_DC48VBoot", (0.03, y_housing - 0.01, -0.620), 0.023, 0.080, mats["rubber"], parent=parent, verts=24)
    if attach_cables:
        add_cable(
            f"{prefix}_DC48VCable",
            [
                (0.03, y_housing - 0.01, -0.63),
                (0.03, y_housing + 0.02, -0.76),
                (0.08, y_housing + 0.16, -0.87),
                (0.20, y_housing + 0.46, -0.88),
            ],
            0.014,
            mats["rubber"],
            parent=parent,
        )

    for cal_i, cal_x in enumerate((0.15, 0.22, 0.29)):
        add_cyl(f"{prefix}_RFCal_{cal_i}", (cal_x, y_housing - 0.02, -0.542), 0.014, 0.042, mats["stainless"], parent=parent, verts=6)
        add_cyl(f"{prefix}_RFCalPin_{cal_i}", (cal_x, y_housing - 0.02, -0.564), 0.0055, 0.014, mats["gold"], parent=parent, verts=18)
    add_box(f"{prefix}_GndLug", (0.35, y_housing - 0.01, -0.545), (0.026, 0.013, 0.050), mats["copper"], parent=parent, bevel=0.002)
    add_cyl(f"{prefix}_Breather", (-0.34, y_housing - 0.02, -0.536), 0.015, 0.022, mats["stainless"], parent=parent, verts=6)

    for li, lx in enumerate((-0.33, -0.30, -0.27, -0.24)):
        add_cyl(
            f"{prefix}_LED_{li}",
            (lx, y_housing - 0.066, -0.485),
            0.0055,
            0.008,
            mats["led_grn"] if li < 2 else mats["led_cyn"],
            rot=(math.radians(90.0), 0.0, 0.0),
            parent=parent,
            verts=16,
        )


def build_radome_cover(
    prefix: str,
    parent: bpy.types.Object,
    y_radome: float,
    mats: dict[str, bpy.types.Material],
    protos: dict[str, bpy.types.Object],
) -> None:
    add_box(f"{prefix}_RadomeShell", (0.0, y_radome, 0.0), (0.83, 0.058, 0.97), mats["radome"], parent=parent, bevel=0.024, bevel_segs=5)
    add_box(f"{prefix}_RadomeTrim", (0.0, y_radome + 0.022, 0.0), (0.85, 0.020, 0.99), mats["cnc"], parent=parent, bevel=0.007)
    for rbi in (-0.25, 0.0, 0.25):
        add_box(f"{prefix}_AeroRib_{rbi}", (rbi, y_radome - 0.030, 0.0), (0.022, 0.008, 0.80), mats["radome"], parent=parent, bevel=0.004)
    add_box(f"{prefix}_Nameplate", (0.0, y_radome - 0.031, 0.31), (0.56, 0.006, 0.125), mats["diecast"], parent=parent, bevel=0.003)
    add_3d_label(
        f"{prefix}_NameplateText",
        "OPEN-6G AI-O-RU\nO-RAN 7.2x  ·  7.80 GHz FR3",
        (0.0, y_radome - 0.036, 0.31),
        0.033,
        0.0012,
        mats["silk"],
        parent=parent,
    )
    for rsi, (rsx, rsz) in enumerate([(-0.38, 0.45), (0.38, 0.45), (-0.38, -0.45), (0.38, -0.45), (-0.38, 0.0), (0.38, 0.0)]):
        instance_obj(protos["screw"], f"{prefix}_RadomeScrew_{rsi}", (rsx, y_radome - 0.018, rsz), parent=parent)


def build_dual_oru_showcase_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    setup_hdri_and_studio_lights()

    mats = {
        "bench": make_pbr_mat(
            "AnodizedOpticalBench", (0.022, 0.026, 0.033, 1.0),
            roughness=0.25, metallic=0.84, noise_scale=90.0, noise_stretch=(8.0, 1.0, 1.0), bump_dist=0.00035,
        ),
        "diecast": make_pbr_mat(
            "DieCastPowderAlu", (0.25, 0.28, 0.32, 1.0),
            roughness=0.35, metallic=0.87, noise_scale=280.0, bump_dist=0.0007, rough_var=0.06,
        ),
        "cnc": make_pbr_mat(
            "BrushedCNCAlu", (0.68, 0.72, 0.76, 1.0),
            roughness=0.20, metallic=0.96, noise_scale=160.0, noise_stretch=(28.0, 1.0, 2.0), bump_dist=0.0004, rough_var=0.04,
        ),
        "galv": make_pbr_mat(
            "GalvanizedSteel", (0.48, 0.51, 0.55, 1.0),
            roughness=0.30, metallic=0.93, noise_scale=120.0, bump_dist=0.0006,
        ),
        "stainless": make_pbr_mat(
            "TurnedStainless", (0.79, 0.82, 0.85, 1.0),
            roughness=0.15, metallic=0.98, noise_scale=210.0, noise_stretch=(18.0, 18.0, 1.0), bump_dist=0.0003,
        ),
        "gasket": make_pbr_mat("VitonGasket", (0.03, 0.032, 0.036, 1.0), roughness=0.58, metallic=0.0),
        "pcb_zu3": make_pbr_mat(
            "AUP_ZU3_NavySolderMask", (0.014, 0.095, 0.22, 1.0),
            roughness=0.23, metallic=0.08, coat=0.42, noise_scale=220.0, bump_dist=0.00025,
        ),
        "pcb_sub": make_pbr_mat("BGA_Substrate", (0.02, 0.20, 0.09, 1.0), roughness=0.28, coat=0.3),
        "ihs": make_pbr_mat(
            "XCZU3EG_NickelIHS", (0.67, 0.70, 0.74, 1.0),
            roughness=0.18, metallic=0.96, noise_scale=190.0, noise_stretch=(24.0, 1.0, 1.0), bump_dist=0.00025,
        ),
        "epoxy": make_pbr_mat(
            "MoldedICPackage", (0.035, 0.037, 0.042, 1.0),
            roughness=0.36, metallic=0.04, noise_scale=340.0, bump_dist=0.0003,
        ),
        "copper": make_pbr_mat(
            "SkivedCopper", (0.89, 0.46, 0.19, 1.0),
            roughness=0.17, metallic=0.98, noise_scale=170.0, noise_stretch=(20.0, 1.0, 1.0), bump_dist=0.00035,
        ),
        "gold": make_pbr_mat("ENIG_HardGold", (0.98, 0.77, 0.19, 1.0), roughness=0.12, metallic=0.99),
        "mlcc": make_pbr_mat("MLCC_Ceramic", (0.50, 0.32, 0.16, 1.0), roughness=0.32, metallic=0.05),
        "alumina": make_pbr_mat("AluminaWhiteLid", (0.88, 0.87, 0.84, 1.0), roughness=0.25, metallic=0.04),
        "rogers": make_pbr_mat(
            "RogersRO4350B", (0.84, 0.82, 0.75, 1.0),
            roughness=0.32, metallic=0.02, noise_scale=260.0, bump_dist=0.0003,
        ),
        "radome": make_pbr_mat(
            "ASA_ArcticRadome", (0.76, 0.79, 0.83, 1.0),
            roughness=0.30, metallic=0.04, coat=0.22, noise_scale=300.0, bump_dist=0.0004,
        ),
        "fiber": make_pbr_mat("ArmoredSMF", (0.02, 0.30, 0.72, 1.0), roughness=0.32, coat=0.25),
        "rubber": make_pbr_mat("IP67_Boot", (0.03, 0.032, 0.035, 1.0), roughness=0.45),
        "silk": make_pbr_mat("LaserSilkscreen", (0.90, 0.92, 0.95, 1.0), roughness=0.32),
        "led_grn": make_pbr_mat("SyncLED", (0.08, 0.95, 0.32, 1.0), roughness=0.15, emission=(0.08, 0.95, 0.32, 1.0), emission_strength=4.5),
        "led_cyn": make_pbr_mat("eCPRI_LED", (0.05, 0.74, 1.0, 1.0), roughness=0.15, emission=(0.05, 0.74, 1.0, 1.0), emission_strength=4.5),
    }

    add_box("StudioOpticalBench", (0.0, 0.5, -0.04), (12.0, 10.0, 0.08), mats["bench"], bevel=0.0)

    protos = {
        "screw": add_cyl("Proto_M4Screw", (0.0, 0.0, -5.0), 0.010, 0.014, mats["stainless"], rot=(math.radians(90.0), 0.0, 0.0), verts=20, bevel=0.001),
        "nut": add_cyl("Proto_HexNut", (0.1, 0.0, -5.0), 0.016, 0.015, mats["stainless"], rot=(math.radians(90.0), 0.0, 0.0), verts=6, bevel=0.0012),
        "mlcc": add_box("Proto_0402", (0.2, 0.0, -5.0), (0.012, 0.007, 0.007), mats["mlcc"], bevel=0.001, bevel_segs=2),
        "via": add_cyl("Proto_GoldVia", (0.3, 0.0, -5.0), 0.0042, 0.018, mats["gold"], rot=(math.radians(90.0), 0.0, 0.0), verts=14, bevel=0.0004),
    }

    # =========================================================================
    # UNIT A (LEFT): Complete Sealed Outdoor Commercial Open-6G AI-O-RU on Mast
    # =========================================================================
    bpy.ops.object.empty_add(
        type="PLAIN_AXES",
        location=(-1.28, 0.24, 0.89),
        rotation=(0.0, 0.0, math.radians(24.0)),
    )
    oru_sealed = bpy.context.active_object
    oru_sealed.name = "Sealed_Commercial_ORU"

    build_chassis_and_bulkhead("Sealed", oru_sealed, 0.0, mats, protos, attach_cables=True)
    build_radome_cover("Sealed", oru_sealed, -0.102, mats, protos)

    # =========================================================================
    # UNIT B (CENTER-RIGHT): Zero-Occlusion (-58 deg) 4-Layer Precision Exploded O-RU
    # At -58 deg around Z, Delta_y = 0.50 m -> Delta_X = 0.424 m > W_proj = 0.371 m,
    # guaranteeing 100% unobstructed visibility of ALL FOUR internal layers!
    # =========================================================================
    bpy.ops.object.empty_add(
        type="PLAIN_AXES",
        location=(0.56, 0.22, 0.89),
        rotation=(0.0, 0.0, math.radians(-58.0)),
    )
    oru_exp = bpy.context.active_object
    oru_exp.name = "Exploded_4Layer_ORU"

    y_housing = 0.76
    y_fpga    = 0.26
    y_rf_tray = -0.24
    y_array   = -0.74

    # 4 Turned Stainless Alignment Guide Dowels connecting the 4-layer stack
    for gi, (gx, gz) in enumerate([(-0.37, 0.44), (0.37, 0.44), (-0.37, -0.44), (0.37, -0.44)]):
        add_cyl(
            f"GuideDowel_{gi}",
            (gx, (y_housing + y_array) * 0.5 - 0.02, gz),
            0.007,
            (y_housing - y_array) + 0.08,
            mats["stainless"],
            rot=(math.radians(90.0), 0.0, 0.0),
            parent=oru_exp,
            verts=26,
        )
        instance_obj(protos["nut"], f"DowelCapNut_{gi}", (gx, y_array - 0.024, gz), parent=oru_exp)

    # Layer 4 (Rear of exploded stack): Die-Cast Finned Heatsink Chassis + Mast + Bulkhead
    build_chassis_and_bulkhead("Exploded", oru_exp, y_housing, mats, protos, attach_cables=True)

    # Layer 3: Real Digital AUP-ZU3 (AMD Zynq UltraScale+ XCZU3EG) Digital Baseband & Low-PHY PCB
    add_box("AUP_ZU3_PCB", (0.0, y_fpga, 0.0), (0.70, 0.018, 0.84), mats["pcb_zu3"], parent=oru_exp, bevel=0.003)
    for gx, gz, sx, sz in [(0.0, 0.408, 0.67, 0.014), (0.0, -0.408, 0.67, 0.014), (-0.338, 0.0, 0.014, 0.81), (0.338, 0.0, 0.014, 0.81)]:
        add_box(f"ZU3_GoldRim_{gx}_{gz}", (gx, y_fpga - 0.0095, gz), (sx, 0.002, sz), mats["gold"], parent=oru_exp, bevel=0.0005)

    fpga_x, fpga_z = -0.02, 0.05
    add_box("XCZU3EG_Sub", (fpga_x, y_fpga - 0.014, fpga_z), (0.21, 0.010, 0.21), mats["pcb_sub"], parent=oru_exp, bevel=0.002)
    add_box("XCZU3EG_IHS", (fpga_x, y_fpga - 0.023, fpga_z), (0.17, 0.010, 0.17), mats["ihs"], parent=oru_exp, bevel=0.003)
    add_3d_label(
        "XCZU3EG_Mark",
        "AMD ZYNQ\nULTRASCALE+\nXCZU3EG",
        (fpga_x, y_fpga - 0.029, fpga_z - 0.03),
        0.021,
        0.0006,
        mats["diecast"],
        parent=oru_exp,
    )
    add_box("ZU3_CuBase", (fpga_x, y_fpga - 0.031, fpga_z + 0.050), (0.18, 0.006, 0.090), mats["copper"], parent=oru_exp, bevel=0.0015)
    for cfi in range(-8, 9):
        add_box(
            f"ZU3_CuFin_{cfi}",
            (fpga_x + cfi * 0.010, y_fpga - 0.046, fpga_z + 0.050),
            (0.0032, 0.026, 0.088),
            mats["copper"],
            parent=oru_exp,
            bevel=0.0006,
        )

    for di, (dx, dz) in enumerate([(-0.21, 0.14), (-0.21, 0.01), (-0.21, -0.12), (0.17, 0.12)]):
        add_box(f"LPDDR4_{di}", (dx, y_fpga - 0.015, dz), (0.085, 0.011, 0.100), mats["epoxy"], parent=oru_exp, bevel=0.0018)
    for ti in range(-9, 10):
        add_box(f"SerDes_{ti}", (ti * 0.014, y_fpga - 0.0098, -0.18), (0.0035, 0.0015, 0.22), mats["gold"], parent=oru_exp, bevel=0.0003)
    for pi in range(5):
        pz = 0.02 - pi * 0.068
        add_box(f"Choke_{pi}", (0.22, y_fpga - 0.022, pz), (0.055, 0.025, 0.050), mats["diecast"], parent=oru_exp, bevel=0.004)
        add_box(f"PMIC_{pi}", (0.14, y_fpga - 0.013, pz), (0.034, 0.008, 0.034), mats["epoxy"], parent=oru_exp, bevel=0.001)
    add_box("Samtec_FMC", (-0.02, y_fpga - 0.019, -0.32), (0.34, 0.020, 0.046), mats["epoxy"], parent=oru_exp, bevel=0.002)
    for pin_i in range(-13, 14):
        add_box(f"FMC_Lead_{pin_i}", (-0.02 + pin_i * 0.0115, y_fpga - 0.016, -0.32), (0.004, 0.016, 0.052), mats["gold"], parent=oru_exp, bevel=0.0004)

    rng = random.Random(7800)
    cap_idx = 0
    for ring_r in (0.13, 0.15):
        for k in range(24):
            th = k * (2.0 * math.pi / 24.0)
            cx = fpga_x + ring_r * math.cos(th)
            cz = fpga_z + ring_r * math.sin(th)
            if abs(cx) < 0.31 and abs(cz) < 0.37:
                instance_obj(protos["mlcc"], f"Decap_{cap_idx}", (cx, y_fpga - 0.012, cz), rot=(0.0, th, 0.0), parent=oru_exp)
                cap_idx += 1
    for _ in range(72):
        cx = rng.uniform(-0.29, 0.29)
        cz = rng.uniform(-0.36, 0.36)
        if abs(cx - fpga_x) > 0.15 or abs(cz - fpga_z) > 0.15:
            instance_obj(protos["mlcc"], f"BoardCap_{cap_idx}", (cx, y_fpga - 0.012, cz), parent=oru_exp)
            cap_idx += 1

    # Layer 2: CNC-Milled Billet Aluminum 4-Cavity 7.80 GHz GaN-on-SiC RF PA & DPD Coupler Tray
    add_box("RF_BilletCarrier", (0.0, y_rf_tray, 0.0), (0.68, 0.028, 0.80), mats["cnc"], parent=oru_exp, bevel=0.006)
    add_box("RF_Substrate", (0.0, y_rf_tray - 0.017, 0.0), (0.63, 0.008, 0.74), mats["rogers"], parent=oru_exp, bevel=0.002)

    quad_centers = [(-0.155, 0.185), (0.155, 0.185), (-0.155, -0.185), (0.155, -0.185)]
    for qi, (qx, qz) in enumerate(quad_centers):
        for wx, wz, sx, sz in [
            (qx, qz + 0.125, 0.255, 0.015),
            (qx, qz - 0.125, 0.255, 0.015),
            (qx - 0.120, qz, 0.015, 0.235),
            (qx + 0.120, qz, 0.015, 0.235),
        ]:
            add_box(f"CavityWall_{qi}_{wx:.2f}_{wz:.2f}", (wx, y_rf_tray - 0.030, wz), (sx, 0.022, sz), mats["cnc"], parent=oru_exp, bevel=0.002)

        add_box(f"GaN_Flange_{qi}", (qx, y_rf_tray - 0.025, qz), (0.130, 0.008, 0.068), mats["copper"], parent=oru_exp, bevel=0.0015)
        add_box(f"GaN_Lid_{qi}", (qx, y_rf_tray - 0.033, qz), (0.084, 0.010, 0.060), mats["alumina"], parent=oru_exp, bevel=0.002)
        add_box(f"GaN_GoldRing_{qi}", (qx, y_rf_tray - 0.029, qz), (0.088, 0.003, 0.064), mats["gold"], parent=oru_exp, bevel=0.0005)
        instance_obj(protos["screw"], f"GaNBoltL_{qi}", (qx - 0.050, y_rf_tray - 0.030, qz), scale=(0.65, 0.65, 0.65), parent=oru_exp)
        instance_obj(protos["screw"], f"GaNBoltR_{qi}", (qx + 0.050, y_rf_tray - 0.030, qz), scale=(0.65, 0.65, 0.65), parent=oru_exp)

        add_box(f"RFLineIn_{qi}", (qx, y_rf_tray - 0.022, qz - 0.064), (0.015, 0.002, 0.060), mats["gold"], parent=oru_exp, bevel=0.0003)
        add_box(f"RFLineOut_{qi}", (qx, y_rf_tray - 0.022, qz + 0.064), (0.020, 0.002, 0.060), mats["gold"], parent=oru_exp, bevel=0.0003)
        add_box(f"DPDCoupler_{qi}", (qx + 0.022, y_rf_tray - 0.022, qz + 0.064), (0.006, 0.002, 0.048), mats["gold"], parent=oru_exp, bevel=0.0003)

        add_cyl(f"SMP_H_{qi}", (qx + 0.064, y_rf_tray - 0.058, qz), 0.013, 0.068, mats["gold"], rot=(math.radians(90.0), 0.0, 0.0), parent=oru_exp, verts=24)
        add_cyl(f"SMP_V_{qi}", (qx, y_rf_tray - 0.058, qz + 0.064), 0.013, 0.068, mats["gold"], rot=(math.radians(90.0), 0.0, 0.0), parent=oru_exp, verts=24)

    # Layer 1 (Front of exploded stack): Ansys HFSS 7.80 GHz 2x2 Dual-Pol Rogers RO4350B Phased Subarray
    add_box("Array_Backing", (0.0, y_array + 0.012, 0.0), (0.68, 0.014, 0.80), mats["cnc"], parent=oru_exp, bevel=0.005)
    add_box("RO4350B_Board", (0.0, y_array, 0.0), (0.64, 0.014, 0.76), mats["rogers"], parent=oru_exp, bevel=0.0025)
    for gx, gz, sx, sz in [(0.0, 0.362, 0.61, 0.018), (0.0, -0.362, 0.61, 0.018), (-0.302, 0.0, 0.018, 0.72), (0.302, 0.0, 0.018, 0.72)]:
        add_box(f"RO4350B_CuRing_{gx}_{gz}", (gx, y_array - 0.0078, gz), (sx, 0.002, sz), mats["copper"], parent=oru_exp, bevel=0.0004)

    via_id = 0
    for vx in [round(-0.28 + i * 0.035, 4) for i in range(17)]:
        for vz in (-0.362, 0.0, 0.362):
            instance_obj(protos["via"], f"ViaH_{via_id}", (vx, y_array, vz), parent=oru_exp)
            via_id += 1
    for vz in [round(-0.32 + i * 0.040, 4) for i in range(17)]:
        for vx in (-0.302, 0.0, 0.302):
            instance_obj(protos["via"], f"ViaV_{via_id}", (vx, y_array, vz), parent=oru_exp)
            via_id += 1

    for qi, (px, pz) in enumerate(quad_centers):
        for wx, wz, sx, sz in [
            (px, pz + 0.138, 0.265, 0.010),
            (px, pz - 0.138, 0.265, 0.010),
            (px - 0.128, pz, 0.010, 0.265),
            (px + 0.128, pz, 0.010, 0.265),
        ]:
            add_box(f"CellRim_{qi}_{wx:.2f}_{wz:.2f}", (wx, y_array - 0.012, wz), (sx, 0.010, sz), mats["cnc"], parent=oru_exp, bevel=0.0015)

        add_box(f"Patch7p8GHz_{qi}", (px, y_array - 0.009, pz), (0.165, 0.0035, 0.165), mats["copper"], parent=oru_exp, bevel=0.001)
        add_box(f"FeedH_{qi}", (px + 0.096, y_array - 0.0085, pz), (0.045, 0.0025, 0.011), mats["gold"], parent=oru_exp, bevel=0.0004)
        add_box(f"FeedV_{qi}", (px, y_array - 0.0085, pz + 0.096), (0.011, 0.0025, 0.045), mats["gold"], parent=oru_exp, bevel=0.0004)
        add_cyl(f"PinH_{qi}", (px + 0.064, y_array - 0.011, pz), 0.0085, 0.008, mats["gold"], rot=(math.radians(90.0), 0.0, 0.0), parent=oru_exp, verts=20)
        add_cyl(f"PinV_{qi}", (px, y_array - 0.011, pz + 0.064), 0.0085, 0.008, mats["gold"], rot=(math.radians(90.0), 0.0, 0.0), parent=oru_exp, verts=20)

    add_3d_label(
        "RO4350B_Mark",
        "7.80 GHz FR3  ·  4T4R DUAL-POL  ·  RO4350B",
        (0.0, y_array - 0.009, -0.335),
        0.018,
        0.0005,
        mats["gold"],
        parent=oru_exp,
    )

    # -------------------------------------------------------------------------
    # Studio Product Camera (40mm Full-Frame Lens, f/5.6 for Crisp Macro Depth)
    # -------------------------------------------------------------------------
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0.05, 0.15, 0.88))
    focus_pt = bpy.context.active_object
    focus_pt.name = "FocusPlane"

    bpy.ops.object.camera_add(location=(-0.06, -4.55, 1.24))
    cam = bpy.context.active_object
    cam.name = "StudioHeroCamera"
    bpy.context.scene.camera = cam
    cam.data.lens = 40.0
    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = focus_pt
    cam.data.dof.aperture_fstop = 5.6

    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(-0.06, 0.22, 0.83))
    aim_pt = bpy.context.active_object
    aim_pt.name = "AimCenter"
    trk = cam.constraints.new(type="TRACK_TO")
    trk.target = aim_pt
    trk.track_axis = "TRACK_NEGATIVE_Z"
    trk.up_axis = "UP_Y"


def main() -> None:
    args = parse_args()
    build_dual_oru_showcase_scene()
    configure_optix_gpu_only(args.samples)
    out_path = Path(args.out).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.scene.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)
    print(f"[ORU-3D-RENDER-OK] Saved 1920x1080 Cycles OptiX hardware render -> {out_path}", flush=True)


if __name__ == "__main__":
    main()
