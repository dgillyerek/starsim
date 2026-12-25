"""Production Blender 4.2.3 builder + 2K Cycles AO/Edge-Bevel PBR baker
for Axiom T1/T2 Building — Chassis Compiler (axiom_t12_chassis_compiler.glb).

Matched against /workspace/starsim/concept/axiom_t12_chassis_compiler.png.
"""

import math
import os
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix


def parse_args():
    argv = sys.argv
    extra = argv[argv.index("--") + 1:] if "--" in argv else []
    out_path = "/workspace/axiom-t12-match/renders/axiom_t12_v3.glb"
    bake_samples = 16
    hull_res = 2048
    do_bake = True
    i = 0
    while i < len(extra):
        if extra[i] == "--out" and i + 1 < len(extra):
            out_path = os.path.abspath(extra[i + 1])
            i += 2
        elif extra[i] == "--samples" and i + 1 < len(extra):
            bake_samples = int(extra[i + 1])
            i += 2
        elif extra[i] == "--hull-res" and i + 1 < len(extra):
            hull_res = int(extra[i + 1])
            i += 2
        elif extra[i] == "--no-bake":
            do_bake = False
            i += 1
        else:
            i += 1
    return out_path, bake_samples, hull_res, do_bake


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_procedural_pbr_mat(
    name,
    base_color,
    edge_color,
    metallic=0.2,
    roughness=0.5,
    ao_darkness=0.22,
    ao_dist=0.14,
    edge_strength=0.35,
    noise_scale=90.0,
    noise_amp=0.06,
    aniso_z=1.0,
    fast_export=False,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat["baked_metallic"] = float(metallic)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if fast_export:
        return mat

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 1.0, aniso_z)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = noise_scale
    noise.inputs["Detail"].default_value = 4.0
    noise.inputs["Roughness"].default_value = 0.55
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])

    n_map = nt.nodes.new("ShaderNodeMapRange")
    n_map.inputs["From Min"].default_value = 0.25
    n_map.inputs["From Max"].default_value = 0.75
    n_map.inputs["To Min"].default_value = 1.0 - noise_amp
    n_map.inputs["To Max"].default_value = 1.0 + noise_amp
    nt.links.new(noise.outputs["Fac"], n_map.inputs["Value"])

    col_grain = nt.nodes.new("ShaderNodeMix")
    col_grain.data_type = "RGBA"
    col_grain.blend_type = "MULTIPLY"
    col_grain.inputs["Factor"].default_value = 1.0
    col_grain.inputs[6].default_value = (*base_color, 1.0)
    nt.links.new(n_map.outputs["Result"], col_grain.inputs[7])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    pt_ramp = nt.nodes.new("ShaderNodeValToRGB")
    pt_ramp.color_ramp.elements[0].position = 0.508
    pt_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    pt_ramp.color_ramp.elements[1].position = 0.545
    pt_ramp.color_ramp.elements[1].color = (edge_strength, edge_strength, edge_strength, 1.0)
    nt.links.new(geom.outputs["Pointiness"], pt_ramp.inputs["Fac"])

    col_edge = nt.nodes.new("ShaderNodeMix")
    col_edge.data_type = "RGBA"
    col_edge.blend_type = "MIX"
    nt.links.new(pt_ramp.outputs["Color"], col_edge.inputs["Factor"])
    nt.links.new(col_grain.outputs[2], col_edge.inputs[6])
    col_edge.inputs[7].default_value = (*edge_color, 1.0)

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = ao_dist
    ao_map = nt.nodes.new("ShaderNodeMapRange")
    ao_map.inputs["From Min"].default_value = 0.0
    ao_map.inputs["From Max"].default_value = 1.0
    ao_map.inputs["To Min"].default_value = 1.0 - ao_darkness
    ao_map.inputs["To Max"].default_value = 1.0
    nt.links.new(ao.outputs["AO"], ao_map.inputs["Value"])

    col_final = nt.nodes.new("ShaderNodeMix")
    col_final.name = "__ALBEDO_FINAL__"
    col_final.data_type = "RGBA"
    col_final.blend_type = "MULTIPLY"
    col_final.inputs["Factor"].default_value = 1.0
    nt.links.new(col_edge.outputs[2], col_final.inputs[6])
    nt.links.new(ao_map.outputs["Result"], col_final.inputs[7])
    nt.links.new(col_final.outputs[2], bsdf.inputs["Base Color"])

    r_map = nt.nodes.new("ShaderNodeMapRange")
    r_map.name = "__ROUGH_FINAL__"
    r_map.inputs["From Min"].default_value = 0.25
    r_map.inputs["From Max"].default_value = 0.75
    r_map.inputs["To Min"].default_value = max(0.08, roughness - 0.05)
    r_map.inputs["To Max"].default_value = min(0.95, roughness + 0.05)
    nt.links.new(noise.outputs["Fac"], r_map.inputs["Value"])
    nt.links.new(r_map.outputs["Result"], bsdf.inputs["Roughness"])

    return mat


def make_emissive_mat(name, color, emission, strength=1.8):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.15
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def create_materials(fast_export=False):
    return {
        "slate": make_procedural_pbr_mat(
            "Axiom_Slate",
            base_color=(0.038, 0.042, 0.048),
            edge_color=(0.145, 0.155, 0.172),
            metallic=0.18,
            roughness=0.44,
            ao_darkness=0.34,
            ao_dist=0.14,
            edge_strength=0.56,
            noise_scale=95.0,
            noise_amp=0.05,
            fast_export=fast_export,
        ),
        "slate_deck": make_procedural_pbr_mat(
            "Axiom_SlateDeck",
            base_color=(0.025, 0.029, 0.035),
            edge_color=(0.088, 0.098, 0.112),
            metallic=0.24,
            roughness=0.24,
            ao_darkness=0.28,
            ao_dist=0.12,
            edge_strength=0.34,
            noise_scale=110.0,
            noise_amp=0.04,
            fast_export=fast_export,
        ),
        "slate_ramp": make_procedural_pbr_mat(
            "Axiom_SlateRamp",
            base_color=(0.020, 0.024, 0.030),
            edge_color=(0.088, 0.098, 0.112),
            metallic=0.10,
            roughness=0.68,
            ao_darkness=0.30,
            ao_dist=0.12,
            edge_strength=0.45,
            noise_scale=100.0,
            noise_amp=0.04,
            fast_export=fast_export,
        ),
        "slate_dark": make_procedural_pbr_mat(
            "Axiom_SlateDark",
            base_color=(0.015, 0.018, 0.023),
            edge_color=(0.046, 0.054, 0.066),
            metallic=0.24,
            roughness=0.56,
            ao_darkness=0.24,
            ao_dist=0.10,
            edge_strength=0.24,
            noise_scale=120.0,
            noise_amp=0.04,
            fast_export=fast_export,
        ),
        "gunmetal": make_procedural_pbr_mat(
            "Axiom_Gunmetal",
            base_color=(0.052, 0.058, 0.068),
            edge_color=(0.160, 0.175, 0.195),
            metallic=0.52,
            roughness=0.34,
            ao_darkness=0.28,
            ao_dist=0.08,
            edge_strength=0.44,
            noise_scale=140.0,
            noise_amp=0.05,
            fast_export=fast_export,
        ),
        "gold": make_procedural_pbr_mat(
            "Axiom_Gold",
            base_color=(0.60, 0.44, 0.19),
            edge_color=(0.88, 0.74, 0.40),
            metallic=0.80,
            roughness=0.36,
            ao_darkness=0.22,
            ao_dist=0.12,
            edge_strength=0.38,
            noise_scale=130.0,
            noise_amp=0.05,
            aniso_z=3.0,
            fast_export=fast_export,
        ),
        "gold_dark": make_procedural_pbr_mat(
            "Axiom_GoldDark",
            base_color=(0.34, 0.24, 0.095),
            edge_color=(0.60, 0.46, 0.22),
            metallic=0.78,
            roughness=0.42,
            ao_darkness=0.22,
            ao_dist=0.10,
            edge_strength=0.28,
            noise_scale=130.0,
            noise_amp=0.05,
            fast_export=fast_export,
        ),
        "teal": make_procedural_pbr_mat(
            "Axiom_Teal",
            base_color=(0.010, 0.032, 0.044),
            edge_color=(0.026, 0.064, 0.084),
            metallic=0.16,
            roughness=0.60,
            ao_darkness=0.20,
            ao_dist=0.10,
            edge_strength=0.28,
            noise_scale=90.0,
            noise_amp=0.05,
            fast_export=fast_export,
        ),
        "cyan_glow": make_emissive_mat(
            "Axiom_CyanGlow",
            color=(0.05, 0.80, 1.0),
            emission=(0.04, 0.78, 1.0),
            strength=2.05,
        ),
        "holo_ring": make_emissive_mat(
            "Axiom_HoloRing",
            color=(0.06, 0.82, 1.0),
            emission=(0.04, 0.80, 1.0),
            strength=1.72,
        ),
        "crystal": make_emissive_mat(
            "Axiom_Crystal",
            color=(0.16, 0.80, 0.98),
            emission=(0.12, 0.76, 0.98),
            strength=1.25,
        ),
    }


def add_obj(name, mesh, parent=None, mat=None):
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    if mat is not None:
        if len(obj.data.materials) == 0:
            obj.data.materials.append(mat)
        else:
            obj.data.materials[0] = mat
    return obj


def make_box(name, size, loc, rot=(0, 0, 0), mat=None, parent=None, bevel_w=0.003):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    if bevel_w > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel_w, segments=2, affect="EDGES", clamp_overlap=True)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = add_obj(name, mesh, parent, mat)
    obj.location = loc
    obj.rotation_euler = rot
    return obj


def make_cyl(name, r1, r2, depth, loc, rot=(0, 0, 0), segs=32, mat=None, parent=None, bevel_w=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth)
    if bevel_w > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel_w, segments=1, affect="EDGES", clamp_overlap=True)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = add_obj(name, mesh, parent, mat)
    obj.location = loc
    obj.rotation_euler = rot
    return obj


def make_ring_mesh(name, r_inner, r_outer, z_bot, z_top, segs=72, mat=None, parent=None, bevel_w=0.002):
    bm = bmesh.new()
    bi, bo, ti, to = [], [], [], []
    for k in range(segs):
        a = 2.0 * math.pi * k / segs
        ca, sa = math.cos(a), math.sin(a)
        bi.append(bm.verts.new((r_inner * ca, r_inner * sa, z_bot)))
        bo.append(bm.verts.new((r_outer * ca, r_outer * sa, z_bot)))
        ti.append(bm.verts.new((r_inner * ca, r_inner * sa, z_top)))
        to.append(bm.verts.new((r_outer * ca, r_outer * sa, z_top)))
    for k in range(segs):
        nk = (k + 1) % segs
        bm.faces.new([ti[k], to[k], to[nk], ti[nk]])
        bm.faces.new([bi[nk], bo[nk], bo[k], bi[k]])
        bm.faces.new([bo[k], bo[nk], to[nk], to[k]])
        bm.faces.new([bi[nk], bi[k], ti[k], ti[nk]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel_w > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel_w, segments=1, affect="EDGES", clamp_overlap=True)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    return add_obj(name, mesh, parent, mat)


def make_lathe(name, profile_rz, segs=72, mat=None, parent=None):
    bm = bmesh.new()
    rings = []
    for k in range(segs):
        a = 2.0 * math.pi * k / segs
        ca, sa = math.cos(a), math.sin(a)
        rings.append([bm.verts.new((r * ca, r * sa, z)) for (r, z) in profile_rz])
    m = len(profile_rz)
    for k in range(segs):
        nk = (k + 1) % segs
        for j in range(m - 1):
            bm.faces.new([rings[k][j], rings[nk][j], rings[nk][j + 1], rings[k][j + 1]])
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    return add_obj(name, mesh, parent, mat)


def sweep_strip(name, rings_pts, mat, parent=None, cap_start=True, cap_end=True, bevel_w=0.0):
    bm = bmesh.new()
    v_rings = [[bm.verts.new(p) for p in ring] for ring in rings_pts]
    n_rings = len(v_rings)
    m = len(v_rings[0])
    for i in range(n_rings - 1):
        r0, r1 = v_rings[i], v_rings[i + 1]
        for j in range(m):
            nj = (j + 1) % m
            bm.faces.new([r0[j], r0[nj], r1[nj], r1[j]])
    if cap_start:
        bm.faces.new(list(reversed(v_rings[0])))
    if cap_end:
        bm.faces.new(v_rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel_w > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel_w, segments=1, affect="EDGES", clamp_overlap=True)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    return add_obj(name, mesh, parent, mat)


def build_platform(hull_objs, cyan_objs, mats):
    """Beveled circular dark charcoal-slate platform with thin crisp cyan rim, gold bezels, and 8 dual-gold radial spoke channels."""
    prof = [
        (0.0, 0.000),
        (0.715, 0.000),
        (0.735, 0.018),
        (0.735, 0.044),
        (0.716, 0.046),
        (0.716, 0.058),
        (0.734, 0.060),
        (0.734, 0.086),
        (0.692, 0.120),
        (0.542, 0.120),
        (0.542, 0.114),
        (0.522, 0.114),
        (0.522, 0.120),
        (0.160, 0.120),
        (0.160, 0.114),
        (0.142, 0.114),
        (0.142, 0.120),
        (0.0, 0.120),
    ]
    hull_objs.append(make_lathe("Platform_BaseBody", prof, segs=96, mat=mats["slate"]))
    hull_objs.append(make_cyl("Platform_InnerDeck", 0.522, 0.522, 0.006, (0, 0, 0.120), segs=72, mat=mats["slate_deck"]))
    hull_objs.append(make_cyl("Platform_CenterDisc", 0.140, 0.140, 0.010, (0, 0, 0.121), segs=48, mat=mats["slate_dark"], bevel_w=0.002))

    # Crisp thin glowing cyan lower outer rim strip
    cyan_objs.append(make_ring_mesh("Platform_RimCyan", 0.717, 0.733, 0.046, 0.058, segs=96, mat=mats["cyan_glow"], bevel_w=0.0))

    # Outer brushed-gold bezel ring + outer dark track
    hull_objs.append(make_ring_mesh("Platform_OuterGoldRing", 0.642, 0.674, 0.118, 0.131, segs=96, mat=mats["gold"], bevel_w=0.002))
    hull_objs.append(make_ring_mesh("Platform_OuterTrackDark", 0.542, 0.640, 0.118, 0.124, segs=96, mat=mats["slate_deck"], bevel_w=0.001))

    # Crisp razor-thin outer glowing cyan deck ring + thin gold bezel lip
    cyan_objs.append(make_ring_mesh("Platform_OuterCyanRing", 0.524, 0.538, 0.118, 0.125, segs=96, mat=mats["cyan_glow"], bevel_w=0.0))
    hull_objs.append(make_ring_mesh("Platform_MidGoldLip", 0.540, 0.553, 0.118, 0.128, segs=96, mat=mats["gold_dark"], bevel_w=0.0015))

    # Inner brushed-gold ring + crisp thin inner cyan ring
    hull_objs.append(make_ring_mesh("Platform_InnerGoldRing", 0.194, 0.230, 0.119, 0.132, segs=72, mat=mats["gold"], bevel_w=0.002))
    cyan_objs.append(make_ring_mesh("Platform_InnerCyanRing", 0.142, 0.158, 0.119, 0.127, segs=72, mat=mats["cyan_glow"], bevel_w=0.0))

    # 8 radial dual-gold spoke channels (every 45 deg, aligned with ramp at -90 deg)
    for k in range(8):
        ang = -math.pi * 0.5 + k * (math.pi / 4.0)
        ca, sa = math.cos(ang), math.sin(ang)
        rot_z = (0.0, 0.0, ang)

        r_mid = 0.372
        hull_objs.append(make_box(
            f"DeckSpokeGroove_{k}",
            (0.295, 0.026, 0.005),
            (r_mid * ca, r_mid * sa, 0.1235),
            rot=rot_z, mat=mats["slate_dark"], bevel_w=0.001
        ))

        for side in (-1.0, 1.0):
            perp_x, perp_y = -sa * 0.022 * side, ca * 0.022 * side
            hull_objs.append(make_box(
                f"DeckSpokeGold_{k}_{int(side)}",
                (0.298, 0.0175, 0.010),
                (r_mid * ca + perp_x, r_mid * sa + perp_y, 0.126),
                rot=rot_z, mat=mats["gold"], bevel_w=0.0015
            ))
            fl_r = 0.502
            fl_px, fl_py = -sa * 0.044 * side, ca * 0.044 * side
            hull_objs.append(make_box(
                f"DeckSpokeFlare_{k}_{int(side)}",
                (0.052, 0.014, 0.009),
                (fl_r * ca + fl_px, fl_r * sa + fl_py, 0.126),
                rot=(0.0, 0.0, ang + side * 0.55), mat=mats["gold"], bevel_w=0.0015
            ))

        tr_r = 0.594
        hull_objs.append(make_box(
            f"OuterTrackSeam_{k}",
            (0.092, 0.008, 0.005),
            (tr_r * ca, tr_r * sa, 0.124),
            rot=rot_z, mat=mats["slate_dark"], bevel_w=0.001
        ))


def build_ramp(hull_objs, cyan_objs, mats):
    """Front-right sloped exit ramp extending cleanly along -Y (Three.js +Z)."""
    stations = [
        (-0.38, 0.136, 0.080, 0.182, 0.192),
        (-0.60, 0.136, 0.020, 0.182, 0.206),
        (-0.64, 0.128, 0.000, 0.184, 0.212),
        (-0.91, 0.016, 0.000, 0.195, 0.225),
        (-0.94, 0.005, 0.000, 0.196, 0.226),
    ]
    rings = []
    for (y, zt, zb, hwt, hwb) in stations:
        rings.append([
            Vector((-hwb, y, zb)),
            Vector(( hwb, y, zb)),
            Vector(( hwt, y, zt)),
            Vector((-hwt, y, zt)),
        ])
    hull_objs.append(sweep_strip("Ramp_Body", rings, mats["slate_ramp"], bevel_w=0.004))

    for side in (-1.0, 1.0):
        rail_rings = []
        for (y, zt, zb, hwt, hwb) in stations:
            x_out = side * (hwt - 0.004)
            x_in = side * (hwt - 0.028)
            x0, x1 = (x_in, x_out) if side > 0 else (x_out, x_in)
            rail_rings.append([
                Vector((x0, y, zt - 0.002)),
                Vector((x1, y, zt - 0.002)),
                Vector((x1, y, zt + 0.011)),
                Vector((x0, y, zt + 0.011)),
            ])
        hull_objs.append(sweep_strip(f"Ramp_GoldRail_{int(side)}", rail_rings, mats["gold"], bevel_w=0.002))

    def ramp_z(y):
        if y >= -0.60:
            return 0.136
        if y >= -0.64:
            t = (-0.60 - y) / 0.04
            return 0.136 * (1 - t) + 0.128 * t
        t = (-0.64 - y) / 0.31
        return 0.128 * (1 - t) + 0.016 * t

    def add_ramp_cyan_strip(name, x_c, hw, y_start, y_end):
        ys = [y_start]
        if y_start >= -0.60 >= y_end:
            ys.append(-0.60)
        if y_start >= -0.64 >= y_end:
            ys.append(-0.64)
        ys.append(y_end)
        s_rings = []
        for y in ys:
            zt = ramp_z(y) + 0.006
            zb = ramp_z(y) - 0.001
            s_rings.append([
                Vector((x_c - hw, y, zb)),
                Vector((x_c + hw, y, zb)),
                Vector((x_c + hw, y, zt)),
                Vector((x_c - hw, y, zt)),
            ])
        cyan_objs.append(sweep_strip(name, s_rings, mats["cyan_glow"], bevel_w=0.0))

    # Crisp slender glowing cyan guide strips
    add_ramp_cyan_strip("Ramp_CyanCenter", 0.0, 0.0068, -0.44, -0.86)
    add_ramp_cyan_strip("Ramp_CyanLeft", -0.096, 0.0052, -0.45, -0.74)
    add_ramp_cyan_strip("Ramp_CyanRight", 0.096, 0.0052, -0.45, -0.74)

    for idx, sy in enumerate((-0.76, -0.88)):
        zt = ramp_z(sy) + 0.001
        tilt = 0.0 if sy > -0.64 else -0.28
        hull_objs.append(make_box(
            f"Ramp_Seam_{idx}",
            (0.315, 0.007, 0.005),
            (0.0, sy, zt),
            rot=(tilt, 0.0, 0.0), mat=mats["slate_dark"], bevel_w=0.001
        ))


def build_robotic_arm(name_prefix, base_r, base_z, elbow_r, elbow_z, wrist_r, wrist_z, rot_m, hull_objs, cyan_objs, mats):
    """Chunky articulated mechanical pincer arm with gold joints and glowing cyan mount socket."""
    local_hull = []
    local_cyan = []

    p0 = Vector((base_r, 0.0, base_z))
    p1 = Vector((elbow_r, 0.0, elbow_z))
    p2 = Vector((wrist_r, 0.0, wrist_z))

    local_cyan.append(make_cyl(f"{name_prefix}_MountCyan", 0.034, 0.028, 0.018, (base_r + 0.008, 0.0, base_z), rot=(0.0, math.pi * 0.5, 0.0), segs=20, mat=mats["cyan_glow"]))
    arc = make_ring_mesh(f"{name_prefix}_MountArc", 0.044, 0.050, -0.004, 0.004, segs=24, mat=mats["holo_ring"], bevel_w=0.0)
    arc.location = (base_r - 0.008, 0.0, base_z)
    arc.rotation_euler = (0.0, math.pi * 0.5, 0.0)
    local_cyan.append(arc)
    local_hull.append(make_cyl(f"{name_prefix}_MountBezel", 0.042, 0.038, 0.018, (base_r + 0.016, 0.0, base_z), rot=(0.0, math.pi * 0.5, 0.0), segs=20, mat=mats["slate_dark"]))

    for jname, pt, rad in [("Shoulder", p0 + Vector((-0.018, 0, 0)), 0.028), ("Elbow", p1, 0.026), ("Wrist", p2, 0.021)]:
        local_hull.append(make_cyl(f"{name_prefix}_{jname}", rad, rad, 0.042, pt, rot=(math.pi * 0.5, 0.0, 0.0), segs=18, mat=mats["gold"], bevel_w=0.002))

    for sname, pa, pb, thick in [("UpperArm", p0 + Vector((-0.018, 0, 0)), p1, 0.030), ("ForeArm", p1, p2, 0.024)]:
        d = pb - pa
        length = d.length
        mid = 0.5 * (pa + pb)
        ang = math.atan2(d.z, d.x)
        local_hull.append(make_box(
            f"{name_prefix}_{sname}",
            (length, thick * 1.15, thick),
            mid, rot=(0.0, -ang, 0.0), mat=mats["gunmetal"], bevel_w=0.004
        ))

    dir_in = (p2 - p1).normalized()
    claw_ang = math.atan2(dir_in.z, dir_in.x)
    for prong in (-1.0, 1.0):
        jaw_a = claw_ang + prong * 0.50
        jaw_mid = p2 + Vector((math.cos(jaw_a) * 0.034, 0.0, math.sin(jaw_a) * 0.034))
        local_hull.append(make_box(
            f"{name_prefix}_ClawBase_{int(prong)}",
            (0.058, 0.016, 0.014),
            jaw_mid, rot=(0.0, -jaw_a, 0.0), mat=mats["gunmetal"], bevel_w=0.002
        ))
        tip_a = claw_ang - prong * 0.22
        tip_start = p2 + Vector((math.cos(jaw_a) * 0.058, 0.0, math.sin(jaw_a) * 0.058))
        tip_mid = tip_start + Vector((math.cos(tip_a) * 0.026, 0.0, math.sin(tip_a) * 0.026))
        local_hull.append(make_box(
            f"{name_prefix}_ClawTip_{int(prong)}",
            (0.048, 0.014, 0.012),
            tip_mid, rot=(0.0, -tip_a, 0.0), mat=mats["gold"], bevel_w=0.002
        ))

    bpy.context.view_layer.update()
    for o in local_hull:
        o.matrix_world = rot_m @ o.matrix_world
        hull_objs.append(o)
    for o in local_cyan:
        o.matrix_world = rot_m @ o.matrix_world
        cyan_objs.append(o)


def build_pylons_and_arms(hull_objs, cyan_objs, mats):
    """3 tall angular faceted pylons matched to axiom_t12_chassis_compiler.png."""
    # Refined from Iteration 2 overlay:
    # Back pylon at +58 deg, Right pylon at -10 deg, Left pylon at +168 deg!
    pylon_specs = [
        ("Back",  math.radians(64.0),  "back"),
        ("Right", math.radians(-10.0), "right"),
        ("Left",  math.radians(179.0), "left"),
    ]

    # Taller, sharper, wider-stance blade profile (r_in, r_out, z, half_w_in, half_w_out)
    stations = [
        (0.54, 0.86, 0.00, 0.098, 0.110),
        (0.56, 0.84, 0.18, 0.088, 0.096),
        (0.58, 0.78, 0.26, 0.078, 0.080),
        (0.58, 0.77, 0.55, 0.074, 0.076),  # knee kink
        (0.55, 0.73, 0.63, 0.068, 0.070),
        (0.36, 0.52, 1.02, 0.050, 0.052),
        (0.24, 0.36, 1.29, 0.034, 0.036),
        (0.21, 0.29, 1.38, 0.025, 0.027),  # sharp top tip
    ]

    for p_name, phi, role in pylon_specs:
        rot_m = Matrix.Rotation(phi, 4, "Z")
        local_hull = []
        local_cyan = []

        rings = []
        for (ri, ro, z, hwi, hwo) in stations:
            ch = min(0.012, hwi * 0.35)
            rings.append([
                Vector((ri,      -hwi + ch, z)),
                Vector((ri + ch, -hwi,      z)),
                Vector((ro - ch, -hwo,      z)),
                Vector((ro,      -hwo + ch, z)),
                Vector((ro,       hwo - ch, z)),
                Vector((ro - ch,  hwo,      z)),
                Vector((ri + ch,  hwi,      z)),
                Vector((ri,       hwi - ch, z)),
            ])
        local_hull.append(sweep_strip(f"Pylon_{p_name}_Body", rings, mats["slate"], bevel_w=0.0035))

        # Outer ankle glowing cyan vertical slot framed in brushed gold
        local_hull.append(make_box(
            f"Pylon_{p_name}_AnkleGoldFrame",
            (0.024, 0.072, 0.148),
            (0.858, 0.0, 0.108),
            rot=(0.0, 0.12, 0.0), mat=mats["gold"], bevel_w=0.003
        ))
        local_hull.append(make_box(
            f"Pylon_{p_name}_AnkleDarkInset",
            (0.020, 0.048, 0.120),
            (0.864, 0.0, 0.108),
            rot=(0.0, 0.12, 0.0), mat=mats["slate_dark"], bevel_w=0.001
        ))
        local_cyan.append(make_box(
            f"Pylon_{p_name}_AnkleCyan",
            (0.016, 0.024, 0.098),
            (0.870, 0.0, 0.108),
            rot=(0.0, 0.12, 0.0), mat=mats["cyan_glow"], bevel_w=0.0
        ))

        # Chunky brushed-gold knee/elbow armor plate (z=0.56..0.70)
        knee_rings = [
            [Vector((0.65, -0.080, 0.515)), Vector((0.788, -0.078, 0.515)), Vector((0.788, 0.078, 0.515)), Vector((0.65, 0.080, 0.515))],
            [Vector((0.65, -0.082, 0.570)), Vector((0.795, -0.078, 0.570)), Vector((0.795, 0.078, 0.570)), Vector((0.65, 0.082, 0.570))],
            [Vector((0.63, -0.076, 0.645)), Vector((0.748, -0.072, 0.645)), Vector((0.748, 0.072, 0.645)), Vector((0.63, 0.076, 0.645))],
        ]
        local_hull.append(sweep_strip(f"Pylon_{p_name}_KneeGold", knee_rings, mats["gold"], bevel_w=0.0035))

        # Brushed-gold outer spine on upper blade
        spine_rings = [
            [Vector((0.72, -0.020, 0.64)), Vector((0.742, -0.016, 0.64)), Vector((0.742, 0.016, 0.64)), Vector((0.72, 0.020, 0.64))],
            [Vector((0.50, -0.017, 1.02)), Vector((0.522, -0.014, 1.02)), Vector((0.522, 0.014, 1.02)), Vector((0.50, 0.017, 1.02))],
            [Vector((0.34, -0.015, 1.29)), Vector((0.362, -0.012, 1.29)), Vector((0.362, 0.012, 1.29)), Vector((0.34, 0.015, 1.29))],
        ]
        local_hull.append(sweep_strip(f"Pylon_{p_name}_UpperSpineGold", spine_rings, mats["gold"], bevel_w=0.002))

        for side in (-1.0, 1.0):
            local_hull.append(make_box(
                f"Pylon_{p_name}_FootGoldRib_{int(side)}",
                (0.25, 0.014, 0.018),
                (0.715, side * 0.096, 0.150),
                rot=(0.0, 0.56, 0.0), mat=mats["gold"], bevel_w=0.002
            ))
            local_hull.append(make_box(
                f"Pylon_{p_name}_LegGoldTrim_{int(side)}",
                (0.018, 0.014, 0.31),
                (0.772, side * 0.072, 0.420),
                rot=(0.0, 0.04, 0.0), mat=mats["gold"], bevel_w=0.002
            ))
            local_hull.append(make_box(
                f"Pylon_{p_name}_BladeGoldTrim_{int(side)}",
                (0.023, 0.016, 0.69),
                (0.522, side * 0.054, 0.965),
                rot=(0.0, -0.53, 0.0), mat=mats["gold"], bevel_w=0.002
            ))

        # Bold brushed-gold angled cap at top tip
        cap_rings = [
            [Vector((0.245, -0.036, 1.275)), Vector((0.358, -0.036, 1.275)), Vector((0.358, 0.036, 1.275)), Vector((0.245, 0.036, 1.275))],
            [Vector((0.214, -0.028, 1.380)), Vector((0.290, -0.028, 1.380)), Vector((0.290, 0.028, 1.380)), Vector((0.214, 0.028, 1.380))],
            [Vector((0.218, -0.022, 1.398)), Vector((0.264, -0.022, 1.398)), Vector((0.264, 0.022, 1.398)), Vector((0.218, 0.022, 1.398))],
        ]
        local_hull.append(sweep_strip(f"Pylon_{p_name}_TopCapGold", cap_rings, mats["gold"], bevel_w=0.0025))

        # Inner recessed dark-teal channel + glowing cyan vertical emitter strips
        local_hull.append(make_box(
            f"Pylon_{p_name}_InnerChannelUpper",
            (0.022, 0.042, 0.56),
            (0.422, 0.0, 0.96),
            rot=(0.0, -0.52, 0.0), mat=mats["teal"], bevel_w=0.002
        ))
        local_cyan.append(make_box(
            f"Pylon_{p_name}_InnerCyanTop",
            (0.018, 0.028, 0.205),
            (0.305, 0.0, 1.185),
            rot=(0.0, -0.52, 0.0), mat=mats["cyan_glow"], bevel_w=0.0
        ))
        local_cyan.append(make_box(
            f"Pylon_{p_name}_InnerCyanLow",
            (0.014, 0.018, 0.125),
            (0.592, 0.0, 0.36),
            rot=(0.0, 0.03, 0.0), mat=mats["cyan_glow"], bevel_w=0.0
        ))
        # Crisp recessed armor panel seam lines on pylon cheeks
        for s_idx, (sr, sz, srot, slen) in enumerate([
            (0.68, 0.36, 0.04, 0.18),
            (0.49, 0.84, -0.52, 0.16),
            (0.36, 1.12, -0.52, 0.13),
        ]):
            local_hull.append(make_box(
                f"Pylon_{p_name}_PanelSeam_{s_idx}",
                (slen, 0.156 - s_idx * 0.028, 0.007),
                (sr, 0.0, sz),
                rot=(0.0, srot, 0.0), mat=mats["slate_dark"], bevel_w=0.001
            ))

        bpy.context.view_layer.update()
        for o in local_hull:
            o.matrix_world = rot_m @ o.matrix_world
            hull_objs.append(o)
        for o in local_cyan:
            o.matrix_world = rot_m @ o.matrix_world
            cyan_objs.append(o)

        if role == "back":
            build_robotic_arm("Arm_Back_Upper", 0.39, 0.96, 0.27, 0.92, 0.19, 0.81, rot_m, hull_objs, cyan_objs, mats)
        elif role == "right":
            build_robotic_arm("Arm_Right_Upper", 0.45, 0.86, 0.35, 0.92, 0.25, 0.84, rot_m, hull_objs, cyan_objs, mats)
            build_robotic_arm("Arm_Right_Lower", 0.56, 0.54, 0.44, 0.51, 0.32, 0.56, rot_m, hull_objs, cyan_objs, mats)
        elif role == "left":
            arm_rot = Matrix.Rotation(phi - math.radians(10.0), 4, "Z")
            build_robotic_arm("Arm_Left_Lower", 0.54, 0.59, 0.40, 0.65, 0.27, 0.60, arm_rot, hull_objs, cyan_objs, mats)


def build_hologram_and_rings(mats, center_z=0.70):
    bm = bmesh.new()
    r_eq = 0.118
    h_top = 0.235
    h_bot = 0.235
    sides = 8
    v_top = bm.verts.new((0.0, 0.0, h_top))
    v_bot = bm.verts.new((0.0, 0.0, -h_bot))
    eq = [bm.verts.new((
        r_eq * math.cos(2.0 * math.pi * k / sides + math.pi / 8.0),
        r_eq * math.sin(2.0 * math.pi * k / sides + math.pi / 8.0),
        0.0
    )) for k in range(sides)]
    for k in range(sides):
        nk = (k + 1) % sides
        bm.faces.new([eq[k], eq[nk], v_top])
        bm.faces.new([eq[nk], eq[k], v_bot])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("AxiomCompiler_Crystal_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = False
    c_obj = add_obj("AxiomCompiler_Crystal", mesh, None, mats["crystal"])
    c_obj.location = (0.0, 0.0, center_z)

    ring_objs = []
    ring_specs = [
        (0.142, 0.148, 0.0030, (math.radians(3.0), math.radians(-2.0), 0.0)),
        (0.174, 0.178, 0.0020, (math.radians(-2.5), math.radians(3.0), 0.0)),
        (0.205, 0.208, 0.0016, (math.radians(2.0), math.radians(2.0), 0.0)),
    ]
    for idx, (ri, ro, h, tilt) in enumerate(ring_specs):
        r_obj = make_ring_mesh(f"HoloRing_{idx}", ri, ro, -h * 0.5, h * 0.5, segs=72, mat=mats["holo_ring"], bevel_w=0.0)
        r_obj.location = (0.0, 0.0, center_z)
        r_obj.rotation_euler = tilt
        ring_objs.append(r_obj)

    holo_rings = join_objects(ring_objs, "AxiomCompiler_HoloRings")
    return c_obj, holo_rings


def join_objects(objs, new_name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    joined = bpy.context.active_object
    joined.name = new_name
    return joined


def bake_pbr_atlas(obj, atlas_name, res=2048, samples=16):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.004)
    bpy.ops.object.mode_set(mode="OBJECT")

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 4

    img_alb = bpy.data.images.new(f"{atlas_name}_Albedo", width=res, height=res, alpha=False)
    img_rgh = bpy.data.images.new(f"{atlas_name}_Roughness", width=res, height=res, alpha=False)
    img_rgh.colorspace_settings.name = "Non-Color"
    img_met = bpy.data.images.new(f"{atlas_name}_Metallic", width=res, height=res, alpha=False)
    img_met.colorspace_settings.name = "Non-Color"

    def set_bake_target(img):
        for mat in obj.data.materials:
            nt = mat.node_tree
            node = nt.nodes.get("__BAKE_TARGET__")
            if node is None:
                node = nt.nodes.new("ShaderNodeTexImage")
                node.name = "__BAKE_TARGET__"
            node.image = img
            for n in nt.nodes:
                n.select = False
            node.select = True
            nt.nodes.active = node

    def wire_emit(mode):
        for mat in obj.data.materials:
            nt = mat.node_tree
            out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
            em = nt.nodes.get("__BAKE_EMIT__")
            if em is None:
                em = nt.nodes.new("ShaderNodeEmission")
                em.name = "__BAKE_EMIT__"
            em.inputs["Strength"].default_value = 1.0
            for lk in list(em.inputs["Color"].links):
                nt.links.remove(lk)
            if mode == "albedo":
                src = nt.nodes["__ALBEDO_FINAL__"].outputs[2]
                nt.links.new(src, em.inputs["Color"])
            elif mode == "roughness":
                src = nt.nodes["__ROUGH_FINAL__"].outputs["Result"]
                nt.links.new(src, em.inputs["Color"])
            elif mode == "metallic":
                m_val = float(mat.get("baked_metallic", 0.2))
                em.inputs["Color"].default_value = (m_val, m_val, m_val, 1.0)
            nt.links.new(em.outputs["Emission"], out.inputs["Surface"])

    scene.cycles.samples = samples
    wire_emit("albedo")
    set_bake_target(img_alb)
    bpy.ops.object.bake(type="EMIT")
    img_alb.pack()

    scene.cycles.samples = 4
    wire_emit("roughness")
    set_bake_target(img_rgh)
    bpy.ops.object.bake(type="EMIT")
    img_rgh.pack()

    scene.cycles.samples = 1
    wire_emit("metallic")
    set_bake_target(img_met)
    bpy.ops.object.bake(type="EMIT")
    img_met.pack()

    for mat in obj.data.materials:
        nt = mat.node_tree
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        em = nt.nodes.get("__BAKE_EMIT__")
        if em is not None:
            nt.nodes.remove(em)

    final_mat = bpy.data.materials.new(name=f"{atlas_name}_BakedPBR")
    final_mat.use_nodes = True
    nt = final_mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.image = img_alb
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    t_rgh = nt.nodes.new("ShaderNodeTexImage")
    t_rgh.image = img_rgh
    nt.links.new(t_rgh.outputs["Color"], bsdf.inputs["Roughness"])

    t_met = nt.nodes.new("ShaderNodeTexImage")
    t_met.image = img_met
    nt.links.new(t_met.outputs["Color"], bsdf.inputs["Metallic"])

    obj.data.materials.clear()
    obj.data.materials.append(final_mat)
    print(f"Baked {atlas_name} ({res}x{res}, {samples} samples) cleanly via EMIT!")


def main():
    out_path, bake_samples, hull_res, do_bake = parse_args()
    clear_scene()
    mats = create_materials(fast_export=(not do_bake))

    root = bpy.data.objects.new("axiom_t12_chassis_compiler", None)
    bpy.context.scene.collection.objects.link(root)

    hull_objs = []
    cyan_objs = []
    build_platform(hull_objs, cyan_objs, mats)
    build_ramp(hull_objs, cyan_objs, mats)
    build_pylons_and_arms(hull_objs, cyan_objs, mats)

    hull_mesh = join_objects(hull_objs, "AxiomCompiler_Hull")
    cyan_mesh = join_objects(cyan_objs, "AxiomCompiler_Cyan")
    crystal_mesh, holo_rings = build_hologram_and_rings(mats, center_z=0.69)

    for ob in (hull_mesh, cyan_mesh, crystal_mesh, holo_rings):
        ob.parent = root
    root.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()

    if do_bake:
        bake_pbr_atlas(hull_mesh, "AxiomCompiler_Hull", res=hull_res, samples=bake_samples)

    bpy.context.view_layer.update()
    for ob in bpy.data.objects:
        if ob.type == "MESH":
            zs = [(ob.matrix_world @ v.co).z for v in ob.data.vertices]
            print(f"  Mesh {ob.name:28s}: z=[{min(zs):.4f}, {max(zs):.4f}]")

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        export_apply=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
    )
    print("Exported:", out_path)


if __name__ == "__main__":
    main()
