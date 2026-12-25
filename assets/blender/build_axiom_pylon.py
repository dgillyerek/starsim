"""Production Blender 4.2.3 builder + 2K Cycles EMIT PBR baker
for Axiom Siphon Pylon (axiom_siphon_pylon.glb).

Matched against /workspace/axiom-pylon-match/ref/axiom_siphon_pylon.png.
"""

import math
import os
import random
import struct
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix


def parse_args():
    argv = sys.argv
    extra = argv[argv.index("--") + 1:] if "--" in argv else []
    out_path = "/workspace/axiom-pylon-match/renders/axiom_pylon_v2.glb"
    bake_samples = 24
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
    metallic=0.18,
    roughness=0.52,
    ao_darkness=0.35,
    ao_dist=0.14,
    edge_strength=0.45,
    noise_scale=95.0,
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
    pt_ramp.color_ramp.elements[0].position = 0.506
    pt_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    pt_ramp.color_ramp.elements[1].position = 0.542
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


def make_emissive_mat(name, color, emission, strength=3.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.12
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def create_materials(fast_export=False):
    return {
        "obsidian": make_procedural_pbr_mat(
            "Axiom_Obsidian",
            base_color=(0.017, 0.020, 0.025),
            edge_color=(0.088, 0.098, 0.112),
            metallic=0.15,
            roughness=0.58,
            ao_darkness=0.40,
            ao_dist=0.14,
            edge_strength=0.48,
            noise_scale=105.0,
            noise_amp=0.06,
            fast_export=fast_export,
        ),
        "obsidian_dark": make_procedural_pbr_mat(
            "Axiom_ObsidianDark",
            base_color=(0.014, 0.017, 0.021),
            edge_color=(0.044, 0.052, 0.064),
            metallic=0.18,
            roughness=0.60,
            ao_darkness=0.32,
            ao_dist=0.10,
            edge_strength=0.25,
            noise_scale=125.0,
            noise_amp=0.04,
            fast_export=fast_export,
        ),
        "obsidian_cyan_rim": make_procedural_pbr_mat(
            "Axiom_ObsidianCyanRim",
            base_color=(0.030, 0.072, 0.092),
            edge_color=(0.082, 0.165, 0.205),
            metallic=0.14,
            roughness=0.66,
            ao_darkness=0.28,
            ao_dist=0.10,
            edge_strength=0.42,
            noise_scale=95.0,
            noise_amp=0.05,
            fast_export=fast_export,
        ),
        "gold": make_procedural_pbr_mat(
            "Axiom_Gold",
            base_color=(0.54, 0.42, 0.19),
            edge_color=(0.80, 0.66, 0.35),
            metallic=0.85,
            roughness=0.34,
            ao_darkness=0.34,
            ao_dist=0.12,
            edge_strength=0.42,
            noise_scale=135.0,
            noise_amp=0.05,
            aniso_z=2.5,
            fast_export=fast_export,
        ),
        "gold_dark": make_procedural_pbr_mat(
            "Axiom_GoldDark",
            base_color=(0.28, 0.21, 0.10),
            edge_color=(0.46, 0.36, 0.18),
            metallic=0.78,
            roughness=0.44,
            ao_darkness=0.30,
            ao_dist=0.10,
            edge_strength=0.32,
            noise_scale=135.0,
            noise_amp=0.04,
            fast_export=fast_export,
        ),
        "gold_cyan_inner": make_procedural_pbr_mat(
            "Axiom_GoldCyanInner",
            base_color=(0.34, 0.38, 0.28),
            edge_color=(0.56, 0.60, 0.44),
            metallic=0.82,
            roughness=0.34,
            ao_darkness=0.25,
            ao_dist=0.10,
            edge_strength=0.34,
            noise_scale=115.0,
            noise_amp=0.04,
            fast_export=fast_export,
        ),
        "cyan_arc": make_emissive_mat(
            "Axiom_CyanArc",
            color=(0.12, 0.74, 1.0),
            emission=(0.10, 0.68, 1.0),
            strength=2.5,
        ),
        "cyan_emitter": make_emissive_mat(
            "Axiom_CyanEmitter",
            color=(0.22, 0.84, 1.0),
            emission=(0.16, 0.78, 1.0),
            strength=3.2,
        ),
        "crystal": make_emissive_mat(
            "Axiom_Crystal",
            color=(0.16, 0.74, 0.98),
            emission=(0.14, 0.68, 0.96),
            strength=2.0,
        ),
    }


def add_obj(name, mesh, parent=None, mat=None):
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def set_flat(mesh):
    for p in mesh.polygons:
        p.use_smooth = False


def make_oct_ring(name, r_inner, r_outer, z0, z1, mat, bevel_w=0.008, chamfer_top=0.0):
    bm = bmesh.new()
    segs = 8
    ang_off = math.pi / 8.0
    bot_out, top_out, bot_in, top_in = [], [], [], []
    r_out_top = r_outer - chamfer_top
    for k in range(segs):
        a = 2.0 * math.pi * k / segs + ang_off
        ca, sa = math.cos(a), math.sin(a)
        bot_out.append(bm.verts.new((r_outer * ca, r_outer * sa, z0)))
        top_out.append(bm.verts.new((r_out_top * ca, r_out_top * sa, z1)))
        bot_in.append(bm.verts.new((r_inner * ca, r_inner * sa, z0)))
        top_in.append(bm.verts.new((r_inner * ca, r_inner * sa, z1)))

    for k in range(segs):
        nk = (k + 1) % segs
        bm.faces.new([bot_out[k], bot_out[nk], top_out[nk], top_out[k]])
        bm.faces.new([top_out[k], top_out[nk], top_in[nk], top_in[k]])
        bm.faces.new([top_in[k], top_in[nk], bot_in[nk], bot_in[k]])
        bm.faces.new([bot_in[k], bot_in[nk], bot_out[nk], bot_out[k]])

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel_w > 0:
        bmesh.ops.bevel(
            bm, geom=list(bm.edges), offset=bevel_w,
            segments=2, affect="EDGES", clamp_overlap=True
        )
    for v in bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.0
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    set_flat(mesh)
    return add_obj(name, mesh, None, mat)


def make_box(name, size, loc=(0, 0, 0), rot=(0, 0, 0), mat=None, bevel_w=0.005):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel_w > 0:
        bmesh.ops.bevel(
            bm, geom=list(bm.edges), offset=bevel_w,
            segments=2, affect="EDGES", clamp_overlap=True
        )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    set_flat(mesh)
    obj = add_obj(name, mesh, None, mat)
    obj.location = loc
    obj.rotation_euler = rot
    return obj


def make_extruded_profile_y(name, pts_xz, half_y_default, mat=None, bevel_w=0.006):
    bm = bmesh.new()
    front_v, back_v = [], []
    for p in pts_xz:
        if len(p) == 3:
            x, z, hy = p
        else:
            x, z = p
            hy = half_y_default
        front_v.append(bm.verts.new((x, -hy, z)))
        back_v.append(bm.verts.new((x, hy, z)))
    n = len(pts_xz)
    bm.faces.new(front_v)
    bm.faces.new(list(reversed(back_v)))
    for i in range(n):
        ni = (i + 1) % n
        bm.faces.new([front_v[i], back_v[i], back_v[ni], front_v[ni]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel_w > 0:
        bmesh.ops.bevel(
            bm, geom=list(bm.edges), offset=bevel_w,
            segments=2, affect="EDGES", clamp_overlap=True
        )
    for v in bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.0
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    set_flat(mesh)
    return add_obj(name, mesh, None, mat)


def build_plinth(hull_objs, mats):
    """Wide 3-tier stepped octagonal obsidian plinth matching baseline.glb 2.00 footprint."""
    c225 = math.cos(math.pi / 8.0)

    # Full 2.00 diameter footprint (apothem a1 = 0.995 -> flat-to-flat 1.99)
    a1, a2, a3, aw = 0.995, 0.830, 0.665, 0.435
    r1, r2, r3, rw = a1 / c225, a2 / c225, a3 / c225, aw / c225

    z0, z1, z2, z3 = 0.0, 0.135, 0.265, 0.395

    hull_objs.append(make_oct_ring("Plinth_Tier1", rw - 0.02, r1, z0, z1, mats["obsidian"], bevel_w=0.010, chamfer_top=0.016))
    hull_objs.append(make_oct_ring("Plinth_BaseSkirt", rw, r1 + 0.005, 0.0, 0.032, mats["obsidian_dark"], bevel_w=0.003))
    hull_objs.append(make_oct_ring("Plinth_Tier2", rw - 0.01, r2, z1 - 0.005, z2, mats["obsidian"], bevel_w=0.010, chamfer_top=0.014))
    hull_objs.append(make_oct_ring("Plinth_Tier3", rw, r3, z2 - 0.005, z3, mats["obsidian"], bevel_w=0.010, chamfer_top=0.012))

    # Recessed dark inner well
    hull_objs.append(make_oct_ring("Well_Floor", 0.005, rw + 0.02, 0.0, 0.075, mats["obsidian_dark"], bevel_w=0.002))
    hull_objs.append(make_oct_ring("Well_InnerWall", rw - 0.016, rw + 0.016, 0.07, z3 - 0.02, mats["obsidian_dark"], bevel_w=0.003))
    hull_objs.append(make_oct_ring("Well_TopCyanRim", rw - 0.006, rw + 0.042, z3 - 0.012, z3 + 0.004, mats["obsidian_cyan_rim"], bevel_w=0.004))

    for k in range(16):
        ang = 2.0 * math.pi * k / 16.0
        rr = aw - 0.010
        hull_objs.append(make_box(
            f"Well_Rib_{k}",
            (0.028, 0.024, z3 - 0.09),
            (rr * math.cos(ang), rr * math.sin(ang), 0.075 + (z3 - 0.09) * 0.5),
            rot=(0.0, 0.0, ang),
            mat=mats["obsidian"],
            bevel_w=0.003,
        ))

    # Subtle gold accent trim lines on each tier's outer top edge
    for idx, (ap, zt) in enumerate([(a1 - 0.048, z1), (a2 - 0.044, z2), (a3 - 0.040, z3)]):
        rv_out = (ap + 0.006) / c225
        rv_in = (ap - 0.006) / c225
        hull_objs.append(make_oct_ring(f"Plinth_GoldLine_{idx}", rv_in, rv_out, zt - 0.003, zt + 0.0025, mats["gold_dark"], bevel_w=0.0008))

    # Recessed dark armor panel seam lines
    for idx, (ap, zt) in enumerate([(a1 - 0.105, z1), (a2 - 0.098, z2), (a3 - 0.105, z3)]):
        rv_out = (ap + 0.005) / c225
        rv_in = (ap - 0.005) / c225
        hull_objs.append(make_oct_ring(f"Plinth_SeamLine_{idx}", rv_in, rv_out, zt - 0.003, zt + 0.002, mats["obsidian_dark"], bevel_w=0.0005))

    # 4 Cardinal Brushed-Gold Circuit Inlay Bands (at 0, 90, 180, 270 deg)
    for c_idx in range(4):
        phi = c_idx * math.pi * 0.5
        rot_m = Matrix.Rotation(phi, 4, "Z")
        local = []

        segs = [
            (aw - 0.002, a3 - 0.008, z3 + 0.003, z3 + 0.003, False),
            (a3 - 0.002, a3 + 0.003, z2 + 0.002, z3 + 0.002, True),
            (a3 - 0.002, a2 - 0.008, z2 + 0.003, z2 + 0.003, False),
            (a2 - 0.002, a2 + 0.003, z1 + 0.002, z2 + 0.002, True),
            (a2 - 0.002, a1 - 0.010, z1 + 0.003, z1 + 0.003, False),
            (a1 - 0.004, a1 + 0.004, z0 + 0.016, z1 + 0.002, True),
        ]

        rail_ys = [
            (-0.068, 0.016, mats["gold"]),
            (-0.042, 0.007, mats["gold_dark"]),
            (-0.016, 0.006, mats["gold_dark"]),
            (0.000,  0.007, mats["gold_dark"]),
            (0.016,  0.006, mats["gold_dark"]),
            (0.042,  0.007, mats["gold_dark"]),
            (0.068,  0.016, mats["gold"]),
        ]

        for s_i, (rs, re, zs, ze, is_vert) in enumerate(segs):
            if not is_vert:
                length = re - rs
                rmid = 0.5 * (rs + re)
                local.append(make_box(
                    f"CardBand_{c_idx}_{s_i}_Back",
                    (length, 0.172, 0.006),
                    (rmid, 0.0, zs - 0.002),
                    mat=mats["obsidian_dark"],
                    bevel_w=0.001,
                ))
                for r_i, (ry, rw_y, rmat) in enumerate(rail_ys):
                    local.append(make_box(
                        f"CardBand_{c_idx}_{s_i}_R{r_i}",
                        (length + 0.003, rw_y, 0.006),
                        (rmid, ry, zs + 0.001),
                        mat=rmat,
                        bevel_w=0.001,
                    ))
            else:
                height = ze - zs
                zmid = 0.5 * (zs + ze)
                rmid = 0.5 * (rs + re)
                local.append(make_box(
                    f"CardBand_{c_idx}_{s_i}_VBack",
                    (0.010, 0.172, height),
                    (rmid, 0.0, zmid),
                    mat=mats["obsidian_dark"],
                    bevel_w=0.001,
                ))
                for r_i, (ry, rw_y, rmat) in enumerate(rail_ys):
                    local.append(make_box(
                        f"CardBand_{c_idx}_{s_i}_VR{r_i}",
                        (0.011, rw_y, height + 0.002),
                        (rmid + 0.002, ry, zmid),
                        mat=rmat,
                        bevel_w=0.001,
                    ))

        # Subtle warm-gold center accent cross-bars on Tier 3 cardinal band
        local.append(make_box(
            f"CardBand_{c_idx}_CrossBar",
            (0.012, 0.138, 0.007),
            (aw + 0.105, 0.0, z3 + 0.004),
            mat=mats["gold"],
            bevel_w=0.001,
        ))

        bpy.context.view_layer.update()
        for o in local:
            o.matrix_world = rot_m @ o.matrix_world
            hull_objs.append(o)


def build_emitter_buttresses(hull_objs, cyan_objs, mats):
    """4 upright-angled diagonal emitter buttresses sitting OUTSIDE the horizontal ring (r_tip ~ 0.60, z_tip ~ 0.72)."""
    emitter_tips = []
    for idx in range(4):
        phi = math.radians(45.0 + idx * 90.0)
        rot_m = Matrix.Rotation(phi, 4, "Z")
        local_hull = []
        local_cyan = []

        # More upright silhouette so tips sit clearly OUTSIDE the horizontal ring!
        fin_pts = [
            (0.96, 0.08, 0.076),   # outer lower foot
            (0.88, 0.28, 0.070),   # outer mid knee
            (0.78, 0.76, 0.040),   # outer upper peak
            (0.66, 0.78, 0.035),   # inner peak tip
            (0.60, 0.44, 0.056),   # inner lower wall
            (0.60, 0.36, 0.070),   # inner foot on Tier 3
            (0.86, 0.10, 0.076),   # bottom tie
        ]
        local_hull.append(make_extruded_profile_y(
            f"Buttress_{idx}_Body", fin_pts, 0.066, mat=mats["obsidian"], bevel_w=0.007
        ))

        # Recessed dark side cheeks
        cheek_pts = [
            (0.82, 0.25, 0.008),
            (0.68, 0.66, 0.008),
            (0.60, 0.67, 0.008),
            (0.58, 0.43, 0.008),
            (0.72, 0.27, 0.008),
        ]
        for side in (-1.0, 1.0):
            ch = make_extruded_profile_y(
                f"Buttress_{idx}_Cheek_{int(side)}", cheek_pts, 0.008, mat=mats["obsidian_dark"], bevel_w=0.002
            )
            ch.location = (0.0, side * 0.048, 0.0)
            local_hull.append(ch)

        # Brushed-gold outer spine rail
        spine_pts = [
            (0.972, 0.11, 0.022),
            (0.892, 0.292, 0.020),
            (0.792, 0.772, 0.017),
            (0.658, 0.790, 0.016),
            (0.652, 0.758, 0.016),
            (0.766, 0.744, 0.017),
            (0.864, 0.276, 0.020),
            (0.942, 0.11, 0.022),
        ]
        local_hull.append(make_extruded_profile_y(
            f"Buttress_{idx}_GoldSpine", spine_pts, 0.020, mat=mats["gold"], bevel_w=0.003
        ))

        # Gold side trim strips
        for side in (-1.0, 1.0):
            local_hull.append(make_box(
                f"Buttress_{idx}_SideTrim_{int(side)}",
                (0.015, 0.011, 0.34),
                (0.730, side * 0.045, 0.51),
                rot=(0.0, math.radians(-18.5), 0.0),
                mat=mats["gold"],
                bevel_w=0.002,
            ))

        # Clean solid chamfered gold base clamp block on Tier 1 outer face (no claw cuts!)
        clamp_pts = [
            (1.005, 0.014, 0.076),
            (1.000, 0.136, 0.076),
            (0.895, 0.185, 0.074),
            (0.855, 0.180, 0.074),
            (0.855, 0.014, 0.076),
        ]
        local_hull.append(make_extruded_profile_y(
            f"Buttress_{idx}_GoldClamp", clamp_pts, 0.076, mat=mats["gold"], bevel_w=0.005
        ))
        # Subtle thin recessed accent lines on the clamp
        for sy in (-0.036, 0.036):
            local_hull.append(make_box(
                f"Buttress_{idx}_ClampLine_{sy:.2f}",
                (0.155, 0.005, 0.14),
                (0.935, sy, 0.095),
                rot=(0.0, math.radians(-16.0), 0.0),
                mat=mats["gold_dark"],
                bevel_w=0.0005,
            ))

        # Gold Tier 3 base collar plates flanking each buttress inner foot
        for side in (-1.0, 1.0):
            local_hull.append(make_box(
                f"Buttress_{idx}_Collar_{int(side)}",
                (0.195, 0.052, 0.012),
                (0.550, side * 0.095, 0.398),
                mat=mats["gold_dark"],
                bevel_w=0.002,
            ))
            local_hull.append(make_box(
                f"Buttress_{idx}_CollarHi_{int(side)}",
                (0.180, 0.015, 0.014),
                (0.550, side * 0.116, 0.400),
                mat=mats["gold"],
                bevel_w=0.002,
            ))

        # Glowing electric-cyan emitter node recessed into inner peak tip
        local_cyan.append(make_box(
            f"Buttress_{idx}_CyanTip",
            (0.028, 0.038, 0.064),
            (0.652, 0.0, 0.735),
            rot=(0.0, math.radians(10.0), 0.0),
            mat=mats["cyan_emitter"],
            bevel_w=0.004,
        ))

        bpy.context.view_layer.update()
        for o in local_hull:
            o.matrix_world = rot_m @ o.matrix_world
            hull_objs.append(o)
        for o in local_cyan:
            o.matrix_world = rot_m @ o.matrix_world
            cyan_objs.append(o)

        tip_world = rot_m @ Vector((0.642, 0.0, 0.740))
        emitter_tips.append(tip_world)

    return emitter_tips


def make_beveled_gyro_ring(name, radius, radial_w, height_h, mats, segs=80):
    bm = bmesh.new()
    hw = radial_w * 0.5
    hh = height_h * 0.5
    ch = height_h * 0.22
    gd = radial_w * 0.14

    profile = [
        (hw - 0.005,  hh),
        (hw,          hh - 0.005),
        (hw,          ch),
        (hw - gd,     ch - 0.003),
        (hw - gd,    -ch + 0.003),
        (hw,         -ch),
        (hw,         -hh + 0.005),
        (hw - 0.005, -hh),
        (-hw + 0.006,-hh),
        (-hw,        -hh + 0.006),
        (-hw,         hh - 0.006),
        (-hw + 0.006, hh),
    ]
    n_p = len(profile)
    rings = []
    for s in range(segs):
        a = 2.0 * math.pi * s / segs
        ca, sa = math.cos(a), math.sin(a)
        ring_v = []
        for dr, dz in profile:
            r = radius + dr
            ring_v.append(bm.verts.new((r * ca, r * sa, dz)))
        rings.append(ring_v)

    for s in range(segs):
        ns = (s + 1) % segs
        for p in range(n_p):
            np = (p + 1) % n_p
            f = bm.faces.new([rings[s][p], rings[ns][p], rings[ns][np], rings[s][np]])
            if p in (2, 3, 4):
                f.material_index = 1
            elif p in (8, 9, 10):
                f.material_index = 2
            else:
                f.material_index = 0

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True

    obj = add_obj(name, mesh, None, None)
    obj.data.materials.append(mats["gold"])
    obj.data.materials.append(mats["gold_dark"])
    obj.data.materials.append(mats["gold_cyan_inner"])
    return obj


def build_gyro_rings(hull_objs, mats, center_z=0.905):
    """Three interlocking brushed-gold gyroscopic rings proportioned tightly to concept art."""
    # Horizontal equatorial ring + 2 criss-crossing oblique vertical armillary rings via Rz(yaw) @ Ry(roll) @ Rx(pitch)
    # Exact 3D target normals for true orthogonal armillary crossing!
    ring_specs = [
        # (name, radius, radial_w, height_h, normal_xyz)
        ("GyroRing_Horiz", 0.505, 0.046, 0.058, (0.0, 0.0, 1.0)),
        # Tall primary ring: arches high UPPER-LEFT (11:25) to LOWER-RIGHT (4:30), tight match to concept top arch!
        ("GyroRing_Tall",  0.478, 0.052, 0.066, (-0.45, -0.88, -0.14)),
        # Secondary tilted ring: arches UPPER-RIGHT (1:30) to LOWER-LEFT (7:30), framing crystal cleanly!
        ("GyroRing_Inner", 0.435, 0.040, 0.050, ( 0.54, -0.80, -0.24)),
    ]

    z_axis = Vector((0.0, 0.0, 1.0))
    for rname, rad, rw, hh, n_xyz in ring_specs:
        r_obj = make_beveled_gyro_ring(rname, rad, rw, hh, mats, segs=84)
        n_vec = Vector(n_xyz).normalized()
        rot_m = z_axis.rotation_difference(n_vec).to_matrix().to_4x4()
        r_obj.matrix_world = Matrix.Translation((0.0, 0.0, center_z)) @ rot_m
        hull_objs.append(r_obj)

    # 4 diagonal gold rivet/node bosses on Horizontal Ring outer rim
    horiz_nodes = []
    for idx in range(4):
        phi = math.radians(45.0 + idx * 90.0)
        nr = 0.518
        pos = Vector((nr * math.cos(phi), nr * math.sin(phi), center_z))
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.019)
        mesh = bpy.data.meshes.new(f"HorizRing_Node_{idx}_Mesh")
        bm.to_mesh(mesh)
        bm.free()
        for p in mesh.polygons:
            p.use_smooth = True
        n_obj = add_obj(f"HorizRing_Node_{idx}", mesh, None, mats["gold"])
        n_obj.location = pos
        hull_objs.append(n_obj)
        horiz_nodes.append(pos)

    return horiz_nodes


def build_crystal_core(mats, center_z=0.905):
    """Crisp faceted electric-cyan octahedral diamond crystal."""
    bm = bmesh.new()
    r_eq = 0.165
    h_top = 0.238
    h_bot = 0.238
    sides = 4
    v_top = bm.verts.new((0.0, 0.0, h_top))
    v_bot = bm.verts.new((0.0, 0.0, -h_bot))
    eq = [bm.verts.new((
        r_eq * math.cos(2.0 * math.pi * k / sides),
        r_eq * math.sin(2.0 * math.pi * k / sides),
        0.0,
    )) for k in range(sides)]

    for k in range(sides):
        nk = (k + 1) % sides
        bm.faces.new([eq[k], eq[nk], v_top])
        bm.faces.new([eq[nk], eq[k], v_bot])

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.0035, segments=1, affect="EDGES", clamp_overlap=True)
    mesh = bpy.data.meshes.new("AxiomPylon_Crystal_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    set_flat(mesh)
    c_obj = add_obj("AxiomPylon_Crystal", mesh, None, mats["crystal"])
    c_obj.location = (0.0, 0.0, center_z)
    return c_obj


def make_lightning_bolt(name, p0, p1, radius, jitter, segs, seed, mat, branches=1):
    rng = random.Random(seed)
    p0 = Vector(p0)
    p1 = Vector(p1)
    axis = p1 - p0
    length = axis.length
    if length < 1e-4:
        return None
    u = axis.normalized()
    up = Vector((0, 0, 1)) if abs(u.z) < 0.9 else Vector((1, 0, 0))
    v1 = u.cross(up).normalized()
    v2 = u.cross(v1).normalized()

    pts = [p0]
    for i in range(1, segs):
        t = i / segs
        env = math.sin(math.pi * t)
        off = (v1 * rng.uniform(-1, 1) + v2 * rng.uniform(-1, 1)) * jitter * env
        pts.append(p0.lerp(p1, t) + off)
    pts.append(p1)

    bm = bmesh.new()

    def add_polyline_tube(poly_pts, r_base, sides=5):
        rings = []
        n = len(poly_pts)
        for idx, pt in enumerate(poly_pts):
            t = idx / max(1, n - 1)
            r = r_base * (0.65 + 0.50 * math.sin(math.pi * t))
            if idx == 0:
                tang = (poly_pts[1] - poly_pts[0]).normalized()
            elif idx == n - 1:
                tang = (poly_pts[-1] - poly_pts[-2]).normalized()
            else:
                tang = (poly_pts[idx + 1] - poly_pts[idx - 1]).normalized()
            ref = Vector((0, 0, 1)) if abs(tang.z) < 0.9 else Vector((1, 0, 0))
            b1 = tang.cross(ref).normalized()
            b2 = tang.cross(b1).normalized()
            rv = []
            for s in range(sides):
                ang = 2.0 * math.pi * s / sides
                rv.append(bm.verts.new(pt + (b1 * math.cos(ang) + b2 * math.sin(ang)) * r))
            rings.append(rv)
        for i in range(n - 1):
            for s in range(sides):
                ns = (s + 1) % sides
                bm.faces.new([rings[i][s], rings[i][ns], rings[i + 1][ns], rings[i + 1][s]])

    add_polyline_tube(pts, radius, sides=5)

    for b in range(branches):
        bi = rng.randint(max(1, segs // 4), max(2, (3 * segs) // 4))
        bp0 = pts[bi]
        bdir = (u + v1 * rng.uniform(-0.9, 0.9) + v2 * rng.uniform(-0.9, 0.9)).normalized()
        blen = length * rng.uniform(0.20, 0.36)
        bpts = [bp0]
        for j in range(1, 5):
            bt = j / 4.0
            boff = (v1 * rng.uniform(-1, 1) + v2 * rng.uniform(-1, 1)) * jitter * 0.45 * bt
            bpts.append(bp0 + bdir * (blen * bt) + boff)
        add_polyline_tube(bpts, radius * 0.52, sides=4)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    return add_obj(name, mesh, None, mat)


def build_lightning_arcs(cyan_objs, emitter_tips, horiz_nodes, mats, center_z=0.905):
    """Crisp thin crackling electric-cyan arcs: 4 outer emitter->ring + 8 inner crystal->ring."""
    for idx in range(4):
        p0 = emitter_tips[idx]
        p1 = horiz_nodes[idx]
        bolt = make_lightning_bolt(
            f"OuterArc_{idx}_Main", p0, p1, radius=0.0068, jitter=0.028, segs=11,
            seed=100 + idx * 17, mat=mats["cyan_arc"], branches=2
        )
        if bolt:
            cyan_objs.append(bolt)
        bolt2 = make_lightning_bolt(
            f"OuterArc_{idx}_Sub", p0, p1, radius=0.0038, jitter=0.038, segs=10,
            seed=200 + idx * 23, mat=mats["cyan_arc"], branches=1
        )
        if bolt2:
            cyan_objs.append(bolt2)

    inner_pairs = [
        ((0.0, 0.0, center_z + 0.22), (0.01, 0.02, center_z + 0.43), 301),
        ((0.0, 0.0, center_z - 0.22), (-0.01, 0.01, center_z - 0.41), 302),
        ((-0.15, 0.01, center_z + 0.01), (-0.43, 0.03, center_z + 0.01), 303),
        ((0.15, -0.01, center_z + 0.01), (0.43, -0.02, center_z + 0.01), 304),
        ((-0.10, -0.05, center_z + 0.10), (-0.29, -0.14, center_z + 0.26), 305),
        ((0.10, -0.04, center_z + 0.10), (0.28, -0.13, center_z + 0.25), 306),
        ((-0.10, -0.06, center_z - 0.08), (-0.32, -0.18, center_z - 0.10), 307),
        ((0.10, -0.06, center_z - 0.08), (0.32, -0.18, center_z - 0.10), 308),
    ]
    for idx, (p0, p1, sd) in enumerate(inner_pairs):
        bolt = make_lightning_bolt(
            f"InnerArc_{idx}", p0, p1, radius=0.0040, jitter=0.022, segs=9,
            seed=sd, mat=mats["cyan_arc"], branches=1
        )
        if bolt:
            cyan_objs.append(bolt)


def join_objects(objs, new_name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    joined = bpy.context.active_object
    joined.name = new_name
    return joined


def bake_pbr_atlas(obj, atlas_name, res=2048, samples=24):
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


def verify_glb(path):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        magic, ver, length = struct.unpack("<III", f.read(12))
    assert magic == 0x46546C67, f"Bad GLB magic: {hex(magic)}"
    assert length == size, f"Truncated GLB: header={length} != file={size}"
    print(f"Verified GLB header OK: {path} ({size:,} bytes)")


def main():
    out_path, bake_samples, hull_res, do_bake = parse_args()
    clear_scene()
    mats = create_materials(fast_export=(not do_bake))

    root = bpy.data.objects.new("axiom_siphon_pylon", None)
    bpy.context.scene.collection.objects.link(root)

    center_z = 0.905
    hull_objs = []
    cyan_objs = []

    build_plinth(hull_objs, mats)
    emitter_tips = build_emitter_buttresses(hull_objs, cyan_objs, mats)
    horiz_nodes = build_gyro_rings(hull_objs, mats, center_z=center_z)
    build_lightning_arcs(cyan_objs, emitter_tips, horiz_nodes, mats, center_z=center_z)
    crystal_mesh = build_crystal_core(mats, center_z=center_z)

    hull_mesh = join_objects(hull_objs, "AxiomPylon_Hull")
    cyan_mesh = join_objects(cyan_objs, "AxiomPylon_Cyan")

    for ob in (hull_mesh, cyan_mesh, crystal_mesh):
        ob.parent = root
    bpy.context.view_layer.update()

    if do_bake:
        bake_pbr_atlas(hull_mesh, "AxiomPylon_Hull", res=hull_res, samples=bake_samples)

    bpy.context.view_layer.update()
    for ob in bpy.data.objects:
        if ob.type == "MESH":
            pts = [ob.matrix_world @ v.co for v in ob.data.vertices]
            xs, ys, zs = [p.x for p in pts], [p.y for p in pts], [p.z for p in pts]
            print(f"  Mesh {ob.name:24s}: x=[{min(xs):.3f},{max(xs):.3f}] y=[{min(ys):.3f},{max(ys):.3f}] z=[{min(zs):.3f},{max(zs):.3f}]")

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        export_apply=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
    )
    verify_glb(out_path)


if __name__ == "__main__":
    main()
