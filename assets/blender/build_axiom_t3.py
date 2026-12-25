"""Production Blender 4.2.3 builder + Cycles EMIT AO/Edge-Bevel PBR baker
for Axiom Tier 3 — Singularity Forge (v4).
"""

import math
import os
import random
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix


def parse_args():
    argv = sys.argv
    extra = argv[argv.index("--") + 1:] if "--" in argv else []
    out_path = "/workspace/axiom-t3-match/work/axiom_t3_v4.glb"
    bake_samples = 8
    hull_res = 1024
    ring_res = 512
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
        elif extra[i] == "--ring-res" and i + 1 < len(extra):
            ring_res = int(extra[i + 1])
            i += 2
        else:
            i += 1
    return out_path, bake_samples, hull_res, ring_res


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_procedural_pbr_mat(
    name,
    base_color,
    edge_color,
    metallic=0.2,
    roughness=0.5,
    ao_darkness=0.16,
    ao_dist=0.18,
    edge_strength=0.38,
    noise_scale=95.0,
    noise_amp=0.05,
    aniso_z=1.0,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = metallic
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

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
    pt_ramp.color_ramp.elements[1].position = 0.552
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

    ao_ramp = nt.nodes.new("ShaderNodeValToRGB")
    ao_ramp.color_ramp.elements[0].position = 0.12
    ao_ramp.color_ramp.elements[0].color = (ao_darkness, ao_darkness, ao_darkness, 1.0)
    ao_ramp.color_ramp.elements[1].position = 0.92
    ao_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(ao.outputs["AO"], ao_ramp.inputs["Fac"])

    col_final = nt.nodes.new("ShaderNodeMix")
    col_final.name = "__ALBEDO_FINAL__"
    col_final.data_type = "RGBA"
    col_final.blend_type = "MULTIPLY"
    col_final.inputs["Factor"].default_value = 1.0
    nt.links.new(col_edge.outputs[2], col_final.inputs[6])
    nt.links.new(ao_ramp.outputs["Color"], col_final.inputs[7])
    nt.links.new(col_final.outputs[2], bsdf.inputs["Base Color"])

    r_noise = nt.nodes.new("ShaderNodeMapRange")
    r_noise.name = "__ROUGH_FINAL__"
    r_noise.inputs["From Min"].default_value = 0.25
    r_noise.inputs["From Max"].default_value = 0.75
    r_noise.inputs["To Min"].default_value = max(0.08, roughness - 0.05)
    r_noise.inputs["To Max"].default_value = min(0.95, roughness + 0.06)
    nt.links.new(noise.outputs["Fac"], r_noise.inputs["Value"])
    nt.links.new(r_noise.outputs["Result"], bsdf.inputs["Roughness"])

    mat["baked_metallic"] = float(metallic)
    return mat


def make_emissive_mat(name, base_color, emission, strength):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.45
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.05
    bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def create_materials():
    return {
        "slate": make_procedural_pbr_mat(
            "Axiom_Slate",
            base_color=(0.008, 0.011, 0.015),
            edge_color=(0.055, 0.068, 0.085),
            metallic=0.16,
            roughness=0.55,
            ao_darkness=0.12,
            ao_dist=0.22,
            edge_strength=0.42,
            noise_scale=95.0,
            noise_amp=0.05,
        ),
        "slate_ring": make_procedural_pbr_mat(
            "Axiom_SlateRing",
            base_color=(0.009, 0.013, 0.020),
            edge_color=(0.175, 0.200, 0.230),
            metallic=0.52,
            roughness=0.23,
            ao_darkness=0.12,
            ao_dist=0.16,
            edge_strength=0.52,
            noise_scale=110.0,
            noise_amp=0.05,
        ),
        "slate_dark": make_procedural_pbr_mat(
            "Axiom_SlateDark",
            base_color=(0.004, 0.006, 0.009),
            edge_color=(0.022, 0.028, 0.036),
            metallic=0.12,
            roughness=0.68,
            ao_darkness=0.10,
            ao_dist=0.12,
            edge_strength=0.22,
            noise_scale=110.0,
            noise_amp=0.04,
        ),
        "gold": make_procedural_pbr_mat(
            "Axiom_Gold",
            base_color=(0.32, 0.23, 0.100),
            edge_color=(0.68, 0.56, 0.32),
            metallic=0.82,
            roughness=0.34,
            ao_darkness=0.18,
            ao_dist=0.18,
            edge_strength=0.40,
            noise_scale=120.0,
            noise_amp=0.05,
            aniso_z=3.0,
        ),
        "gold_base": make_procedural_pbr_mat(
            "Axiom_GoldBase",
            base_color=(0.20, 0.135, 0.052),
            edge_color=(0.50, 0.38, 0.19),
            metallic=0.80,
            roughness=0.40,
            ao_darkness=0.18,
            ao_dist=0.16,
            edge_strength=0.40,
            noise_scale=120.0,
            noise_amp=0.05,
        ),
        "gold_trim": make_procedural_pbr_mat(
            "Axiom_GoldTrim",
            base_color=(0.22, 0.15, 0.058),
            edge_color=(0.46, 0.35, 0.17),
            metallic=0.76,
            roughness=0.42,
            ao_darkness=0.18,
            ao_dist=0.14,
            edge_strength=0.36,
            noise_scale=130.0,
            noise_amp=0.05,
        ),
        # Dark base_color + pure saturated electric cyan-blue emission (no white specular washout!)
        "cyan_conduit": make_emissive_mat(
            "Axiom_CyanConduit",
            base_color=(0.00, 0.05, 0.11),
            emission=(0.010, 0.46, 1.00),
            strength=1.75,
        ),
        "cyan_pylon": make_emissive_mat(
            "Axiom_CyanPylon",
            base_color=(0.00, 0.04, 0.10),
            emission=(0.010, 0.44, 1.00),
            strength=1.60,
        ),
        "cyan_track": make_emissive_mat(
            "Axiom_CyanTrack",
            base_color=(0.00, 0.04, 0.08),
            emission=(0.008, 0.22, 0.52),
            strength=0.85,
        ),
        "cyan_well": make_emissive_mat(
            "Axiom_CyanWell",
            base_color=(0.00, 0.12, 0.18),
            emission=(0.10, 0.78, 1.00),
            strength=2.35,
        ),
        "cyan_bead": make_emissive_mat(
            "Axiom_CyanBead",
            base_color=(0.00, 0.10, 0.18),
            emission=(0.06, 0.74, 1.00),
            strength=2.60,
        ),
        "cyan_lightning": make_emissive_mat(
            "Axiom_CyanLightning",
            base_color=(0.00, 0.09, 0.17),
            emission=(0.08, 0.72, 1.00),
            strength=2.75,
        ),
    }


def link_obj(mesh_data, name, mat=None):
    obj = bpy.data.objects.new(name, mesh_data)
    bpy.context.collection.objects.link(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def make_loft_rings(name, rings, mat=None, closed_loop=False, cap_ends=True):
    bm = bmesh.new()
    v_rings = []
    for ring in rings:
        v_rings.append([bm.verts.new(Vector(p)) for p in ring])
    n_rings = len(v_rings)
    n_pts = len(v_rings[0])
    n_seg = n_rings if closed_loop else n_rings - 1
    for i in range(n_seg):
        r0 = v_rings[i]
        r1 = v_rings[(i + 1) % n_rings]
        for j in range(n_pts):
            jn = (j + 1) % n_pts
            bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
    if cap_ends and not closed_loop:
        bm.faces.new(list(reversed(v_rings[0])))
        bm.faces.new(v_rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return link_obj(me, name, mat)


def make_oct_profile_shell(name, profile_rz, n_sides=8, angle_offset=0.0, mat=None, cap_bottom=True, cap_top=True, inner_hole=False):
    rings = []
    for (r, z) in profile_rz:
        ring = []
        for k in range(n_sides):
            ang = angle_offset + 2.0 * math.pi * k / n_sides
            ring.append((r * math.sin(ang), -r * math.cos(ang), z))
        rings.append(ring)
    return make_loft_rings(name, rings, mat=mat, closed_loop=inner_hole, cap_ends=(cap_bottom and cap_top and not inner_hole))


def build_base(mats):
    base_objs = []
    cyan_objs = []

    r_well = 0.188
    hull_profile = [
        (r_well, 0.02),
        (0.855, 0.00),
        (0.859, 0.028),
        (0.775, 0.138),
        (0.742, 0.160),
        (0.295, 0.244),
        (0.245, 0.262),
        (r_well + 0.014, 0.262),
        (r_well, 0.240),
        (r_well, 0.065),
    ]
    base_objs.append(make_oct_profile_shell("Base_MainHull", hull_profile, n_sides=8, angle_offset=0.0, mat=mats["slate"], inner_hole=True))

    well_wall_prof = [
        (r_well + 0.015, 0.262),
        (r_well - 0.004, 0.240),
        (r_well - 0.004, 0.070),
        (r_well + 0.024, 0.070),
        (r_well + 0.024, 0.262),
    ]
    base_objs.append(make_oct_profile_shell("Base_WellWall", well_wall_prof, n_sides=32, mat=mats["slate_dark"], inner_hole=True))

    collar_prof = [
        (0.232, 0.258),
        (0.254, 0.258),
        (0.254, 0.272),
        (0.228, 0.272),
        (0.214, 0.262),
    ]
    base_objs.append(make_oct_profile_shell("Base_WellGoldCollar", collar_prof, n_sides=8, mat=mats["gold"], inner_hole=True))

    # Central Energy Well
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=32, radius1=r_well - 0.006, radius2=r_well - 0.006, depth=0.020)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, 0.088))
    me = bpy.data.meshes.new("Well_CoreDisc")
    bm.to_mesh(me); bm.free()
    cyan_objs.append(link_obj(me, "Well_CoreDisc", mats["cyan_well"]))

    for idx, (rw_in, rw_out, zw) in enumerate([
        (0.110, 0.126, 0.105),
        (0.148, 0.165, 0.132),
        (0.172, 0.188, 0.178),
        (0.182, 0.196, 0.224),
    ]):
        ring_prof = [
            (rw_in, zw - 0.008),
            (rw_out, zw - 0.008),
            (rw_out, zw + 0.008),
            (rw_in, zw + 0.008),
        ]
        cyan_objs.append(make_oct_profile_shell(f"Well_GlowRing_{idx}", ring_prof, n_sides=32, mat=mats["cyan_well"], inner_hole=True))

    # 8 Radial Raised Ribs + Crisp Narrow Cyan Conduits (stopping at outer bevel shoulder!) + Gold Shoulder Brackets
    for k in range(8):
        ang = k * (math.pi / 4.0)
        u = Vector((math.sin(ang), -math.cos(ang), 0.0))
        v = Vector((math.cos(ang), math.sin(ang), 0.0))
        z_ax = Vector((0.0, 0.0, 1.0))

        def pt(r, t, z):
            return u * r + v * t + z_ax * z

        rib_stations = [
            (0.225, 0.060, 0.248, 0.282),
            (0.430, 0.066, 0.208, 0.250),
            (0.700, 0.072, 0.156, 0.200),
            (0.782, 0.074, 0.134, 0.174),
            (0.888, 0.068, 0.014, 0.056),
            (0.908, 0.062, 0.000, 0.032),
        ]
        rib_rings = []
        for (r, hw, zb, zt) in rib_stations:
            rib_rings.append([
                pt(r, -hw, zb),
                pt(r,  hw, zb),
                pt(r,  hw * 0.80, zt),
                pt(r, -hw * 0.80, zt),
            ])
        base_objs.append(make_loft_rings(f"Rib_Slate_{k}", rib_rings, mat=mats["slate"]))

        for side in (-1.0, 1.0):
            rail_rings = []
            for (r, hw, zb, zt) in [
                (0.238, 0.055, 0.262, 0.285),
                (0.460, 0.061, 0.222, 0.249),
                (0.715, 0.067, 0.170, 0.201),
                (0.792, 0.069, 0.140, 0.176),
                (0.896, 0.065, 0.020, 0.060),
                (0.912, 0.060, 0.000, 0.034),
            ]:
                t_in = side * (hw * 0.64)
                t_out = side * (hw * 1.04)
                pts = [
                    pt(r, t_in, zb),
                    pt(r, t_out, zb),
                    pt(r, t_out, zt),
                    pt(r, t_in, zt),
                ]
                if side < 0:
                    pts.reverse()
                rail_rings.append(pts)
            base_objs.append(make_loft_rings(f"Rib_GoldRail_{k}_{int(side)}", rail_rings, mat=mats["gold_base"]))

        # Cyan conduit runs from well rim out to outer top bevel shoulder (r=0.795), matching concept!
        conduit_rings = []
        for (r, hw, zb, zt) in [
            (0.198, 0.015, 0.250, 0.280),
            (0.242, 0.015, 0.268, 0.286),
            (0.460, 0.012, 0.234, 0.252),
            (0.705, 0.011, 0.184, 0.202),
            (0.792, 0.009, 0.156, 0.176),
        ]:
            conduit_rings.append([
                pt(r, -hw, zb),
                pt(r,  hw, zb),
                pt(r,  hw * 0.82, zt),
                pt(r, -hw * 0.82, zt),
            ])
        cyan_objs.append(make_loft_rings(f"Rib_CyanConduit_{k}", conduit_rings, mat=mats["cyan_conduit"]))

        # Crisp vertical gold seam running down the beveled outer foot of each rib
        foot_rings = [
            [pt(0.795, -0.007, 0.170), pt(0.795, 0.007, 0.170), pt(0.795, 0.007, 0.152), pt(0.795, -0.007, 0.152)],
            [pt(0.892, -0.007, 0.056), pt(0.892, 0.007, 0.056), pt(0.892, 0.007, 0.036), pt(0.892, -0.007, 0.036)],
            [pt(0.916, -0.007, 0.034), pt(0.916, 0.007, 0.034), pt(0.916, 0.007, 0.002), pt(0.916, -0.007, 0.002)],
        ]
        base_objs.append(make_loft_rings(f"Rib_FootGold_{k}", foot_rings, mat=mats["gold_trim"]))

    # 8 Recessed Panels Between Ribs — Fine Brushed-Gold Circuit Inlay Lines + Dark Skirt Armor Plates
    for k in range(8):
        ang_mid = (k + 0.5) * (math.pi / 4.0)
        u = Vector((math.sin(ang_mid), -math.cos(ang_mid), 0.0))
        v = Vector((math.cos(ang_mid), math.sin(ang_mid), 0.0))
        z_ax = Vector((0.0, 0.0, 1.0))

        def deck_z(r):
            t = max(0.0, min(1.0, (0.742 - r) / (0.742 - 0.295)))
            return 0.160 + t * (0.244 - 0.160) + 0.003

        def add_trace(name_t, pts_rt, w=0.0040, h=0.004, mat_t=mats["gold_trim"]):
            for idx in range(len(pts_rt) - 1):
                r0, t0 = pts_rt[idx]
                r1, t1 = pts_rt[idx + 1]
                p0 = u * r0 + v * t0 + z_ax * deck_z(r0)
                p1 = u * r1 + v * t1 + z_ax * deck_z(r1)
                d = p1 - p0
                L = d.length
                if L < 1e-4:
                    continue
                d_n = d / L
                perp = z_ax.cross(d_n).normalized()
                rings_t = [
                    [p0 - perp * w - z_ax * 0.002, p0 + perp * w - z_ax * 0.002, p0 + perp * w + z_ax * h, p0 - perp * w + z_ax * h],
                    [p1 - perp * w - z_ax * 0.002, p1 + perp * w - z_ax * 0.002, p1 + perp * w + z_ax * h, p1 - perp * w + z_ax * h],
                ]
                base_objs.append(make_loft_rings(f"{name_t}_{k}_{idx}", rings_t, mat=mat_t))

        add_trace("CircuitOuter", [
            (0.31, -0.054), (0.31, 0.054),
            (0.68, 0.156), (0.68, -0.156), (0.31, -0.054)
        ], w=0.0030, h=0.0036)
        add_trace("CircuitInnerL", [(0.38, -0.048), (0.50, -0.086), (0.50, -0.032), (0.62, -0.032), (0.62, -0.080)], w=0.0026, h=0.0034)
        add_trace("CircuitInnerR", [(0.38,  0.048), (0.50,  0.086), (0.50,  0.032), (0.62,  0.032), (0.62,  0.080)], w=0.0026, h=0.0034)
        add_trace("CircuitMid", [(0.36, 0.0), (0.56, 0.0)], w=0.0026, h=0.0034)
        add_trace("CircuitCross", [(0.56, -0.032), (0.56, 0.032)], w=0.0024, h=0.0034)

        # Raised dark-slate beveled armor plate on each skirt face (breaks up flat grey reflection!)
        n_out = (u * 0.72 + z_ax * 0.69).normalized()
        plate_rings = [
            [
                u * 0.858 - v * 0.190 + z_ax * 0.042,
                u * 0.858 + v * 0.190 + z_ax * 0.042,
                u * 0.798 + v * 0.172 + z_ax * 0.104,
                u * 0.798 - v * 0.172 + z_ax * 0.104,
            ],
            [
                u * 0.858 - v * 0.174 + z_ax * 0.048 + n_out * 0.012,
                u * 0.858 + v * 0.174 + z_ax * 0.048 + n_out * 0.012,
                u * 0.798 + v * 0.158 + z_ax * 0.098 + n_out * 0.012,
                u * 0.798 - v * 0.158 + z_ax * 0.098 + n_out * 0.012,
            ],
        ]
        base_objs.append(make_loft_rings(f"SkirtPlate_{k}", plate_rings, mat=mats["slate_dark"]))

        for r_s, z_s, hw_s in [(0.812, 0.088, 0.188), (0.850, 0.046, 0.204)]:
            pL = u * r_s - v * hw_s + z_ax * z_s
            pR = u * r_s + v * hw_s + z_ax * z_s
            rings_s = [
                [pL - z_ax * 0.0028, pL + z_ax * 0.0028, pL + z_ax * 0.0028 + n_out * 0.0045, pL - z_ax * 0.0028 + n_out * 0.0045],
                [pR - z_ax * 0.0028, pR + z_ax * 0.0028, pR + z_ax * 0.0028 + n_out * 0.0045, pR - z_ax * 0.0028 + n_out * 0.0045],
            ]
            base_objs.append(make_loft_rings(f"SkirtTrim_{k}_{int(z_s*100)}", rings_s, mat=mats["gold_trim"]))

    return base_objs, cyan_objs


def build_pylons(mats):
    """4 sleek dark-slate faceted vertical diamond-prism pylons aligned tightly to concept overlay."""
    pylon_objs = []
    cyan_objs = []

    pylon_coords = [
        ("FL", -0.855, -0.60, 0.48, 1.14),
        ("FR",  0.855, -0.60, 0.48, 1.14),
        ("BL", -0.740,  0.54, 0.69, 1.06),
        ("BR",  0.740,  0.54, 0.69, 1.06),
    ]

    for (tag, px, py, pz, sc) in pylon_coords:
        rot_z = math.atan2(py, px)

        def make_hex_section(rx, ry, z_loc):
            pts = []
            for k in range(6):
                a = k * (math.pi / 3.0)
                lx = rx * sc * math.cos(a)
                ly = ry * sc * math.sin(a)
                wx = px + lx * math.cos(rot_z) - ly * math.sin(rot_z)
                wy = py + lx * math.sin(rot_z) + ly * math.cos(rot_z)
                pts.append((wx, wy, pz + z_loc * sc * 1.10))
            return pts

        body_rings = [
            make_hex_section(0.032, 0.032, -0.195),
            make_hex_section(0.078, 0.072, -0.025),
            make_hex_section(0.084, 0.078,  0.000),
            make_hex_section(0.078, 0.072,  0.025),
            make_hex_section(0.032, 0.032,  0.195),
        ]
        pylon_objs.append(make_loft_rings(f"Pylon_Body_{tag}", body_rings, mat=mats["slate"]))

        top_cap = [
            make_hex_section(0.039, 0.037, 0.172),
            make_hex_section(0.034, 0.032, 0.205),
            make_hex_section(0.003, 0.003, 0.288),
        ]
        pylon_objs.append(make_loft_rings(f"Pylon_GoldTop_{tag}", top_cap, mat=mats["gold"]))

        bot_cap = [
            make_hex_section(0.003, 0.003, -0.288),
            make_hex_section(0.034, 0.032, -0.205),
            make_hex_section(0.039, 0.037, -0.172),
        ]
        pylon_objs.append(make_loft_rings(f"Pylon_GoldBot_{tag}", bot_cap, mat=mats["gold"]))

        waist = [
            make_hex_section(0.082, 0.076, -0.013),
            make_hex_section(0.090, 0.084,  0.000),
            make_hex_section(0.082, 0.076,  0.013),
        ]
        pylon_objs.append(make_loft_rings(f"Pylon_GoldWaist_{tag}", waist, mat=mats["gold"]))

        # Crisp thin saturated cyan vertical emitter slits on each facet
        for k in range(6):
            a_mid = (k + 0.5) * (math.pi / 3.0) + rot_z
            n_dir = Vector((math.cos(a_mid), math.sin(a_mid), 0.0))
            t_dir = Vector((-math.sin(a_mid), math.cos(a_mid), 0.0))
            for (s_name, z0, z1, r0, r1) in [
                ("Up", 0.034, 0.156, 0.068, 0.038),
                ("Dn", -0.156, -0.034, 0.038, 0.068),
            ]:
                p_bot = Vector((px, py, pz + z0 * sc * 1.10)) + n_dir * (r0 * sc)
                p_top = Vector((px, py, pz + z1 * sc * 1.10)) + n_dir * (r1 * sc)
                hw = 0.0064 * sc
                th = 0.0046 * sc
                slot_rings = [
                    [p_bot - t_dir * hw, p_bot + t_dir * hw, p_bot + t_dir * hw + n_dir * th, p_bot - t_dir * hw + n_dir * th],
                    [p_top - t_dir * hw, p_top + t_dir * hw, p_top + t_dir * hw + n_dir * th, p_top - t_dir * hw + n_dir * th],
                ]
                cyan_objs.append(make_loft_rings(f"Pylon_CyanSlot_{tag}_{k}_{s_name}", slot_rings, mat=mats["cyan_pylon"]))

    return pylon_objs, cyan_objs, pylon_coords


def build_gyro_ring(ring_name, center, radius, normal_vec, mats, n_segs=48, n_beads=32, n_clamps=8, twist_deg=0.0):
    pbr_objs = []
    cyan_objs = []

    n = Vector(normal_vec).normalized()
    q = Vector((0.0, 0.0, 1.0)).rotation_difference(n)
    rot_mat = q.to_matrix().to_4x4() @ Matrix.Rotation(math.radians(twist_deg), 4, 'Z')
    c_vec = Vector(center)

    def to_world(local_pt):
        return c_vec + (rot_mat @ Vector(local_pt))

    dr = 0.045
    dz = 0.049

    # 1. Main faceted dark-slate ring body
    slate_profile = [
        (radius - dr * 1.02, -dz * 0.62),
        (radius - dr * 0.60, -dz * 0.90),
        (radius + dr * 0.72, -dz * 0.90),
        (radius + dr * 1.16, -dz * 0.62),
        (radius + dr * 1.16,  dz * 0.62),
        (radius + dr * 0.72,  dz * 0.90),
        (radius - dr * 0.60,  dz * 0.90),
        (radius - dr * 1.02,  dz * 0.62),
    ]
    rings_body = []
    for i in range(n_segs):
        a = 2.0 * math.pi * i / n_segs
        ca, sa = math.cos(a), math.sin(a)
        rings_body.append([to_world((r * ca, r * sa, z)) for (r, z) in slate_profile])
    pbr_objs.append(make_loft_rings(f"{ring_name}_SlateBody", rings_body, mat=mats["slate_ring"], closed_loop=True, cap_ends=False))

    # 2. Slim brushed antique-gold side rails
    for side_sign in (-1.0, 1.0):
        rail_prof = [
            (radius - dr * 0.86, side_sign * dz * 0.75),
            (radius + dr * 0.82, side_sign * dz * 0.75),
            (radius + dr * 0.96, side_sign * dz * 0.91),
            (radius + dr * 0.64, side_sign * dz * 1.06),
            (radius - dr * 0.64, side_sign * dz * 1.06),
            (radius - dr * 0.94, side_sign * dz * 0.91),
        ]
        if side_sign < 0:
            rail_prof = list(reversed(rail_prof))
        rail_rings = []
        for i in range(n_segs):
            a = 2.0 * math.pi * i / n_segs
            ca, sa = math.cos(a), math.sin(a)
            rail_rings.append([to_world((r * ca, r * sa, z)) for (r, z) in rail_prof])
        pbr_objs.append(make_loft_rings(f"{ring_name}_GoldRail_{int(side_sign)}", rail_rings, mat=mats["gold"], closed_loop=True, cap_ends=False))

    # 3. Crisp brushed-gold collar clamps every 45 deg
    clamp_prof = [
        (radius - dr * 1.06, -dz * 0.76),
        (radius - dr * 0.65, -dz * 1.16),
        (radius + dr * 0.72, -dz * 1.16),
        (radius + dr * 1.24, -dz * 0.68),
        (radius + dr * 1.24,  dz * 0.68),
        (radius + dr * 0.72,  dz * 1.16),
        (radius - dr * 0.65,  dz * 1.16),
        (radius - dr * 1.06,  dz * 0.76),
    ]
    clamp_span = 0.054
    for k in range(n_clamps):
        a0 = 2.0 * math.pi * k / n_clamps
        c_rings = []
        for da in (-clamp_span, 0.0, clamp_span):
            a = a0 + da
            ca, sa = math.cos(a), math.sin(a)
            c_rings.append([to_world((r * ca, r * sa, z)) for (r, z) in clamp_prof])
        pbr_objs.append(make_loft_rings(f"{ring_name}_Clamp_{k}", c_rings, mat=mats["gold"], closed_loop=False, cap_ends=True))

        ca, sa = math.cos(a0), math.sin(a0)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(0.010, 0.015, 0.015), verts=bm.verts)
        bmesh.ops.rotate(bm, verts=bm.verts, matrix=Matrix.Rotation(a0, 3, 'Z'))
        bmesh.ops.translate(bm, verts=bm.verts, vec=((radius + dr * 1.22) * ca, (radius + dr * 1.22) * sa, 0.0))
        bmesh.ops.transform(bm, matrix=Matrix.Translation(c_vec) @ rot_mat, verts=bm.verts)
        me = bpy.data.meshes.new(f"{ring_name}_ClampDot_{k}")
        bm.to_mesh(me); bm.free()
        cyan_objs.append(link_obj(me, f"{ring_name}_ClampDot_{k}", mats["cyan_conduit"]))

        a_mid = a0 + math.pi / n_clamps
        cm, sm = math.cos(a_mid), math.sin(a_mid)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(0.008, 0.084, 0.009), verts=bm.verts)
        bmesh.ops.rotate(bm, verts=bm.verts, matrix=Matrix.Rotation(a_mid, 3, 'Z'))
        bmesh.ops.translate(bm, verts=bm.verts, vec=((radius + dr * 1.16) * cm, (radius + dr * 1.16) * sm, 0.0))
        bmesh.ops.transform(bm, matrix=Matrix.Translation(c_vec) @ rot_mat, verts=bm.verts)
        me = bpy.data.meshes.new(f"{ring_name}_OuterDash_{k}")
        bm.to_mesh(me); bm.free()
        cyan_objs.append(link_obj(me, f"{ring_name}_OuterDash_{k}", mats["cyan_conduit"]))

        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(0.008, 0.010, 0.038), verts=bm.verts)
        bmesh.ops.rotate(bm, verts=bm.verts, matrix=Matrix.Rotation(a_mid, 3, 'Z'))
        bmesh.ops.translate(bm, verts=bm.verts, vec=((radius + dr * 1.16) * cm, (radius + dr * 1.16) * sm, 0.0))
        bmesh.ops.transform(bm, matrix=Matrix.Translation(c_vec) @ rot_mat, verts=bm.verts)
        me = bpy.data.meshes.new(f"{ring_name}_OuterCross_{k}")
        bm.to_mesh(me); bm.free()
        cyan_objs.append(link_obj(me, f"{ring_name}_OuterCross_{k}", mats["cyan_conduit"]))

    # 4. Subtle glowing deep-cyan inner channel track behind the beads (gives continuous inner blue-cyan glow!)
    track_prof = [
        (radius - dr * 1.04, -dz * 0.42),
        (radius - dr * 0.98, -dz * 0.42),
        (radius - dr * 0.98,  dz * 0.42),
        (radius - dr * 1.04,  dz * 0.42),
    ]
    track_rings = []
    for i in range(n_segs):
        a = 2.0 * math.pi * i / n_segs
        ca, sa = math.cos(a), math.sin(a)
        track_rings.append([to_world((r * ca, r * sa, z)) for (r, z) in track_prof])
    cyan_objs.append(make_loft_rings(f"{ring_name}_InnerTrack", track_rings, mat=mats["cyan_track"], closed_loop=True, cap_ends=False))

    # 5. Inner Track of Bright Glowing Cyan Circular Energy Beads (32 around inner face)
    bm_beads = bmesh.new()
    bead_r = radius - dr * 1.06
    for b in range(n_beads):
        ab = 2.0 * math.pi * b / n_beads
        cb, sb = math.cos(ab), math.sin(ab)
        res = bmesh.ops.create_icosphere(bm_beads, subdivisions=1, radius=0.0215)
        bmesh.ops.scale(bm_beads, vec=(0.60, 1.0, 1.0), verts=res["verts"])
        bmesh.ops.rotate(bm_beads, verts=res["verts"], matrix=Matrix.Rotation(ab, 3, 'Z'))
        bmesh.ops.translate(bm_beads, verts=res["verts"], vec=(bead_r * cb, bead_r * sb, 0.0))
    bmesh.ops.transform(bm_beads, matrix=Matrix.Translation(c_vec) @ rot_mat, verts=bm_beads.verts)
    me_b = bpy.data.meshes.new(f"{ring_name}_InnerBeads")
    bm_beads.to_mesh(me_b); bm_beads.free()
    cyan_objs.append(link_obj(me_b, f"{ring_name}_InnerBeads", mats["cyan_bead"]))

    return pbr_objs, cyan_objs


def make_lightning_arc(name, p_start, p_end, mat, seed=42, segments=14, jitter=0.020, r_mid=0.0042, branches=1):
    rng = random.Random(seed)
    p0 = Vector(p_start)
    p1 = Vector(p_end)
    d = p1 - p0
    L = d.length
    if L < 1e-4:
        return []
    fwd = d / L
    up = Vector((0, 0, 1)) if abs(fwd.z) < 0.9 else Vector((1, 0, 0))
    s1 = fwd.cross(up).normalized()
    s2 = fwd.cross(s1).normalized()

    pts = [p0]
    for i in range(1, segments):
        t = i / segments
        env = math.sin(math.pi * t)
        base = p0.lerp(p1, t)
        off = s1 * rng.uniform(-jitter, jitter) * env + s2 * rng.uniform(-jitter, jitter) * env
        pts.append(base + off)
    pts.append(p1)

    def tube_from_pts(t_name, t_pts, rad_base):
        rings = []
        n_c = 5
        for i, p in enumerate(t_pts):
            t = i / max(1, len(t_pts) - 1)
            rad = rad_base * (0.55 + 0.55 * math.sin(math.pi * t))
            if i == 0:
                tang = (t_pts[1] - t_pts[0]).normalized()
            elif i == len(t_pts) - 1:
                tang = (t_pts[-1] - t_pts[-2]).normalized()
            else:
                tang = (t_pts[i + 1] - t_pts[i - 1]).normalized()
            ref = Vector((0, 0, 1)) if abs(tang.z) < 0.9 else Vector((1, 0, 0))
            b1 = tang.cross(ref).normalized()
            b2 = tang.cross(b1).normalized()
            rings.append([p + (b1 * math.cos(2 * math.pi * j / n_c) + b2 * math.sin(2 * math.pi * j / n_c)) * rad for j in range(n_c)])
        return make_loft_rings(t_name, rings, mat=mat, closed_loop=False, cap_ends=True)

    objs = [tube_from_pts(name, pts, r_mid)]
    for b_idx in range(branches):
        bi = rng.randint(max(2, segments // 4), min(segments - 2, 3 * segments // 4))
        bp0 = pts[bi]
        bp1 = bp0 + fwd * rng.uniform(0.05, 0.11) + s1 * rng.uniform(-0.08, 0.08) + s2 * rng.uniform(-0.08, 0.08)
        b_pts = [bp0]
        for j in range(1, 5):
            tt = j / 5.0
            b_pts.append(bp0.lerp(bp1, tt) + s1 * rng.uniform(-0.013, 0.013) + s2 * rng.uniform(-0.013, 0.013))
        b_pts.append(bp1)
        objs.append(tube_from_pts(f"{name}_br{b_idx}", b_pts, r_mid * 0.50))
    return objs


def join_objects(objs, name):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    joined.name = name
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return joined


def bake_pbr_atlas(obj, atlas_name, res=1024, samples=8):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60.0), island_margin=0.008)
    bpy.ops.object.mode_set(mode="OBJECT")

    img_alb = bpy.data.images.new(f"{atlas_name}_Albedo", width=res, height=res)
    img_rgh = bpy.data.images.new(f"{atlas_name}_Roughness", width=res, height=res)
    img_rgh.colorspace_settings.name = "Non-Color"
    img_met = bpy.data.images.new(f"{atlas_name}_Metallic", width=res, height=res)
    img_met.colorspace_settings.name = "Non-Color"

    def set_bake_target(img):
        for mat in obj.data.materials:
            nt = mat.node_tree
            tex_node = nt.nodes.get("__BAKE_TARGET__")
            if tex_node is None:
                tex_node = nt.nodes.new("ShaderNodeTexImage")
                tex_node.name = "__BAKE_TARGET__"
            tex_node.image = img
            for n in nt.nodes:
                n.select = False
            tex_node.select = True
            nt.nodes.active = tex_node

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

    scene.render.bake.margin = 4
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
        for n_name in ("__BAKE_EMIT__", "__BAKE_TARGET__"):
            nd = nt.nodes.get(n_name)
            if nd is not None:
                nt.nodes.remove(nd)

    final_mat = bpy.data.materials.new(name=f"{atlas_name}_BakedPBR")
    final_mat.use_nodes = True
    nt = final_mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")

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


def main():
    out_path, bake_samples, hull_res, ring_res = parse_args()
    clear_scene()
    mats = create_materials()

    # 1. Base
    base_pbr_objs, base_cyan_objs = build_base(mats)
    base_obj = join_objects(base_pbr_objs, "AxiomForge_Base")
    base_cyan_obj = join_objects(base_cyan_objs, "AxiomForge_BaseCyan")

    # 2. 4 Floating Pylons
    pylon_pbr_objs, pylon_cyan_objs, pylon_coords = build_pylons(mats)
    pylons_obj = join_objects(pylon_pbr_objs, "AxiomForge_Pylons")
    pylons_cyan_obj = join_objects(pylon_cyan_objs, "AxiomForge_PylonsCyan")

    # 3. 3 Interlocking Gyro Rings scaled & tilted directly to concept overlay!
    ring_center = (0.0, 0.0, 1.12)

    # RingOuter: steep upright front-crossing ring (tilted 4 deg left at top to lock onto overlay!)
    r1_pbr, r1_cyan = build_gyro_ring("RingOuter", ring_center, radius=0.578, normal_vec=(0.74, -0.65, 0.19), mats=mats, n_segs=48, n_beads=34, n_clamps=8, twist_deg=18.0)
    r1_obj = join_objects(r1_pbr, "AxiomForge_RingOuter")
    r1_cyan_obj = join_objects(r1_cyan, "AxiomForge_RingOuterCyan")

    # RingMid: oblique horizontal-ish ring (high-left to low-right, front crossing band!)
    r2_pbr, r2_cyan = build_gyro_ring("RingMid", ring_center, radius=0.566, normal_vec=(0.50, -0.14, 0.85), mats=mats, n_segs=48, n_beads=34, n_clamps=8, twist_deg=22.0)
    r2_obj = join_objects(r2_pbr, "AxiomForge_RingMid")
    r2_cyan_obj = join_objects(r2_cyan, "AxiomForge_RingMidCyan")

    # RingInner: opposite oblique horizontal-ish ring (high-right to low-left, sweeping inner cyan beads!)
    r3_pbr, r3_cyan = build_gyro_ring("RingInner", ring_center, radius=0.544, normal_vec=(-0.50, -0.17, 0.85), mats=mats, n_segs=48, n_beads=34, n_clamps=8, twist_deg=6.0)
    r3_obj = join_objects(r3_pbr, "AxiomForge_RingInner")
    r3_cyan_obj = join_objects(r3_cyan, "AxiomForge_RingInnerCyan")

    # 4. Crisp 3D Jagged Cyan Lightning Arcs
    lightning_objs = []
    tether_targets = {
        "FL": (-0.34, -0.26, 0.92),
        "FR": ( 0.34, -0.26, 0.92),
        "BL": (-0.50,  0.08, 1.01),
        "BR": ( 0.50,  0.08, 1.01),
    }
    for idx, (tag, px, py, pz, sc) in enumerate(pylon_coords):
        start_z = pz + (0.11 if tag.startswith("F") else 0.05) * sc
        in_dir = Vector((-px, -py, 0.0)).normalized()
        p_start = Vector((px, py, start_z)) + in_dir * (0.062 * sc)
        p_end = Vector(tether_targets[tag])
        lightning_objs.extend(make_lightning_arc(f"Tether_{tag}", p_start, p_end, mats["cyan_lightning"], seed=100 + idx, segments=14, jitter=0.010, r_mid=0.0064, branches=1))
        # Glowing cyan contact spark at tether-to-ring junction
        bm_sp = bmesh.new()
        bmesh.ops.create_icosphere(bm_sp, subdivisions=1, radius=0.016)
        bmesh.ops.translate(bm_sp, verts=bm_sp.verts, vec=p_end)
        me_sp = bpy.data.meshes.new(f"Spark_{tag}")
        bm_sp.to_mesh(me_sp); bm_sp.free()
        lightning_objs.append(link_obj(me_sp, f"Spark_{tag}", mats["cyan_lightning"]))

    interior_arcs = [
        (( 0.08, -0.04, 1.58), ( 0.28,  0.10, 1.36)),
        ((-0.22, -0.08, 1.42), ( 0.16,  0.16, 1.48)),
        (( 0.28, -0.06, 1.30), ( 0.38,  0.06, 0.96)),
        ((-0.34, -0.05, 1.18), (-0.16,  0.10, 0.84)),
        ((-0.16,  0.06, 1.46), (-0.36, -0.04, 1.10)),
        (( 0.18, -0.10, 1.44), ( 0.36,  0.10, 1.14)),
        ((-0.12, -0.12, 0.72), ( 0.22, -0.06, 0.74)),
        ((-0.26,  0.12, 0.90), ( 0.18,  0.16, 0.80)),
        (( 0.06,  0.10, 1.54), ( 0.30, -0.04, 1.26)),
        ((-0.08, -0.04, 0.68), (-0.28, -0.10, 0.94)),
        (( 0.20,  0.04, 1.10), ( 0.02,  0.14, 1.44)),
        ((-0.24,  0.08, 1.24), ( 0.16, -0.06, 1.28)),
        ((-0.04,  0.02, 0.66), ( 0.24,  0.08, 0.90)),
    ]
    for idx, (a0, a1) in enumerate(interior_arcs):
        lightning_objs.extend(make_lightning_arc(f"Arc_{idx}", a0, a1, mats["cyan_lightning"], seed=200 + idx, segments=10, jitter=0.028, r_mid=0.0036, branches=1))

    lightning_obj = join_objects(lightning_objs, "AxiomForge_Lightning")

    # 5. Cycles EMIT Bake
    bake_pbr_atlas(base_obj, "ForgeBase", res=hull_res, samples=bake_samples)
    bake_pbr_atlas(pylons_obj, "ForgePylons", res=max(512, hull_res // 2), samples=bake_samples)
    for r_o, r_nm in [(r1_obj, "ForgeRingOuter"), (r2_obj, "ForgeRingMid"), (r3_obj, "ForgeRingInner")]:
        bake_pbr_atlas(r_o, r_nm, res=ring_res, samples=bake_samples)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="WEBP",
        export_image_quality=92,
    )
    print(f"[export] Wrote {out_path} ({os.path.getsize(out_path) / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
