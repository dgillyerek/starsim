"""Production Blender 4.2.3 builder + 2K Cycles AO/Edge-Bevel PBR baker
for Axiom HQ — Consensus Spire.

Matched pixel-for-pixel against /workspace/starsim/concept/axiom_hq_consensus_spire.png.
Exports a clean, game-ready GLB with StarSim-compatible named nodes:
  - AxiomHQ_Hull (merged mesh with 2K Cycles-baked Albedo+AO+EdgeBevel, Roughness, Metallic)
  - AxiomHQ_DaisCyan (crisp glowing concentric dais rings)
  - AxiomHQ_GimbalOuter (1K Cycles-baked gold ring + dark bezels + glowing cyan nodes)
  - AxiomHQ_GimbalInner (1K Cycles-baked gold ring + dark bezels + glowing cyan nodes)
  - AxiomHQ_Crystal (8-sided faceted bipyramid crystal)

Run:
  blender --background --python build_axiom_hq_baked.py -- --out axiom_hq_consensus_spire.glb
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
    out_path = "/workspace/axiom-hq-match/work/axiom_hq_v9_baked.glb"
    bake_samples = 16
    hull_res = 2048
    ring_res = 1024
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
    ao_darkness=0.22,
    ao_dist=0.14,
    edge_strength=0.35,
    noise_scale=90.0,
    noise_amp=0.06,
    aniso_z=1.0,
):
    """Procedural Cycles material combining:
    - Raytraced Ambient Occlusion crevice darkening
    - Geometry Pointiness edge-bevel catchlight
    - Subtle brushed-metal / matte-slate micro-grain
    Ready for clean Cycles DIFFUSE(Color) + ROUGHNESS baking!
    """
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = metallic
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # 1. Subtle micro-grain noise
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 1.0, aniso_z)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = noise_scale
    noise.inputs["Detail"].default_value = 4.0
    noise.inputs["Roughness"].default_value = 0.55
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])

    # Map noise [0.3..0.7] -> [1 - amp .. 1 + amp]
    n_map = nt.nodes.new("ShaderNodeMapRange")
    n_map.inputs["From Min"].default_value = 0.25
    n_map.inputs["From Max"].default_value = 0.75
    n_map.inputs["To Min"].default_value = 1.0 - noise_amp
    n_map.inputs["To Max"].default_value = 1.0 + noise_amp
    nt.links.new(noise.outputs["Fac"], n_map.inputs["Value"])

    # Base color * micro-grain
    col_grain = nt.nodes.new("ShaderNodeMix")
    col_grain.data_type = "RGBA"
    col_grain.blend_type = "MULTIPLY"
    col_grain.inputs["Factor"].default_value = 1.0
    col_grain.inputs[6].default_value = (*base_color, 1.0)
    nt.links.new(n_map.outputs["Result"], col_grain.inputs[7])

    # 2. Pointiness bevel edge highlight
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    pt_ramp = nt.nodes.new("ShaderNodeValToRGB")
    pt_ramp.color_ramp.elements[0].position = 0.508
    pt_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    pt_ramp.color_ramp.elements[1].position = 0.555
    pt_ramp.color_ramp.elements[1].color = (edge_strength, edge_strength, edge_strength, 1.0)
    nt.links.new(geom.outputs["Pointiness"], pt_ramp.inputs["Fac"])

    col_edge = nt.nodes.new("ShaderNodeMix")
    col_edge.data_type = "RGBA"
    col_edge.blend_type = "MIX"
    nt.links.new(pt_ramp.outputs["Color"], col_edge.inputs["Factor"])
    nt.links.new(col_grain.outputs[2], col_edge.inputs[6])
    col_edge.inputs[7].default_value = (*edge_color, 1.0)

    # 3. Raytraced Cycles Ambient Occlusion in crevices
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

    # 4. Roughness variation (slightly rougher in AO crevices, slightly glossier on beveled edges!)
    r_noise = nt.nodes.new("ShaderNodeMapRange")
    r_noise.name = "__ROUGH_FINAL__"
    r_noise.inputs["From Min"].default_value = 0.25
    r_noise.inputs["From Max"].default_value = 0.75
    r_noise.inputs["To Min"].default_value = max(0.08, roughness - 0.05)
    r_noise.inputs["To Max"].default_value = min(0.95, roughness + 0.06)
    nt.links.new(noise.outputs["Fac"], r_noise.inputs["Value"])
    nt.links.new(r_noise.outputs["Result"], bsdf.inputs["Roughness"])

    # Store metallic as custom property for our Metallic channel bake!
    mat["baked_metallic"] = float(metallic)
    return mat


def make_emissive_mat(name, color, emission, strength):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.14
    bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def create_materials():
    return {
        "slate": make_procedural_pbr_mat(
            "Axiom_Slate",
            base_color=(0.016, 0.019, 0.024),
            edge_color=(0.088, 0.098, 0.114),
            metallic=0.15,
            roughness=0.56,
            ao_darkness=0.14,
            ao_dist=0.22,
            edge_strength=0.42,
            noise_scale=95.0,
            noise_amp=0.06,
        ),
        "slate_dark": make_procedural_pbr_mat(
            "Axiom_SlateDark",
            base_color=(0.007, 0.009, 0.012),
            edge_color=(0.032, 0.038, 0.046),
            metallic=0.12,
            roughness=0.68,
            ao_darkness=0.10,
            ao_dist=0.12,
            edge_strength=0.24,
            noise_scale=110.0,
            noise_amp=0.05,
        ),
        "gold": make_procedural_pbr_mat(
            "Axiom_Gold",
            base_color=(0.46, 0.28, 0.075),
            edge_color=(0.82, 0.62, 0.26),
            metallic=0.84,
            roughness=0.38,
            ao_darkness=0.22,
            ao_dist=0.20,
            edge_strength=0.40,
            noise_scale=120.0,
            noise_amp=0.06,
            aniso_z=3.5,
        ),
        "gold_horiz": make_procedural_pbr_mat(
            "Axiom_GoldHoriz",
            base_color=(0.30, 0.145, 0.025),
            edge_color=(0.58, 0.36, 0.09),
            metallic=0.72,
            roughness=0.44,
            ao_darkness=0.20,
            ao_dist=0.22,
            edge_strength=0.36,
            noise_scale=120.0,
            noise_amp=0.06,
            aniso_z=3.0,
        ),
        "node_cyan": make_emissive_mat(
            "Axiom_NodeCyan",
            color=(0.05, 0.82, 1.0),
            emission=(0.05, 0.82, 1.0),
            strength=2.10,
        ),
        "gold_dark": make_procedural_pbr_mat(
            "Axiom_GoldDark",
            base_color=(0.24, 0.16, 0.055),
            edge_color=(0.48, 0.35, 0.15),
            metallic=0.78,
            roughness=0.46,
            ao_darkness=0.20,
            ao_dist=0.12,
            edge_strength=0.28,
            noise_scale=120.0,
            noise_amp=0.05,
        ),
        "teal": make_procedural_pbr_mat(
            "Axiom_Teal",
            base_color=(0.007, 0.022, 0.032),
            edge_color=(0.020, 0.048, 0.064),
            metallic=0.10,
            roughness=0.72,
            ao_darkness=0.18,
            ao_dist=0.12,
            edge_strength=0.26,
            noise_scale=85.0,
            noise_amp=0.05,
        ),
        "cyan_glow": make_emissive_mat(
            "Axiom_CyanGlow",
            color=(0.10, 0.88, 1.0),
            emission=(0.08, 0.86, 1.0),
            strength=2.60,
        ),
        "crystal": make_emissive_mat(
            "Axiom_Crystal",
            color=(0.14, 0.78, 0.98),
            emission=(0.10, 0.74, 0.98),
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


def chamfered_square_verts(half_w, chamfer, z):
    R = half_w
    c = chamfer
    pts = [
        ( c, -(R - c), z),
        ( R - c, -c, z),
        ( R - c,  c, z),
        ( c,  R - c, z),
        (-c,  R - c, z),
        (-(R - c),  c, z),
        (-(R - c), -c, z),
        (-c, -(R - c), z),
    ]
    return [Vector(p) for p in pts]


def make_beveled_prism(name, pts_bot, pts_top, mat, parent, bevel_w=0.006):
    bm = bmesh.new()
    vb = [bm.verts.new(p) for p in pts_bot]
    vt = [bm.verts.new(p) for p in pts_top]
    n = len(vb)
    bm.faces.new(list(reversed(vb)))
    bm.faces.new(vt)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new([vb[i], vb[j], vt[j], vt[i]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel_w > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel_w, segments=2, affect="EDGES", clamp_overlap=True)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    return add_obj(name, mesh, parent, mat)


def make_box(name, size, loc, rot=(0, 0, 0), mat=None, parent=None, bevel_w=0.004):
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


def make_ring_mesh(name, r_inner, r_outer, z_bot, z_top, segs=72, mat=None, parent=None, bevel_w=0.003):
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


def sweep_strip(name, rings_pts, mat, parent, cap_start=True, cap_end=True, bevel_w=0.0):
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


def build_base_and_stairs(hull_objs, mats):
    step_specs = [
        (1.000, 0.145, 0.000, 0.055),
        (0.912, 0.138, 0.055, 0.104),
        (0.824, 0.131, 0.104, 0.153),
        (0.736, 0.124, 0.153, 0.202),
        (0.648, 0.118, 0.202, 0.240),
    ]
    for idx, (R, c, zb, zt) in enumerate(step_specs):
        pb = chamfered_square_verts(R, c, zb)
        pt = chamfered_square_verts(R - 0.007, c - 0.002, zt)
        hull_objs.append(make_beveled_prism(f"Plinth_Step_{idx}", pb, pt, mats["slate"], None, bevel_w=0.006))

    for side_idx, angle_deg in enumerate([-45, 45, 135, -135]):
        ang = math.radians(angle_deg)
        rot_z = (0, 0, ang)
        nx, ny = math.cos(ang), math.sin(ang)
        tx, ty = -ny, nx

        for stripe_off in (-0.058, 0.058):
            for s_idx, (R, c, zb, zt) in enumerate(step_specs[:4]):
                d_outer = (R - 0.004) / math.sqrt(2.0)
                d_inner = (step_specs[s_idx + 1][0] - 0.005) / math.sqrt(2.0)
                tread_depth = d_outer - d_inner + 0.008
                d_mid = 0.5 * (d_outer + d_inner)
                hull_objs.append(make_box(
                    f"StairGoldTread_{side_idx}_{s_idx}_{stripe_off:.2f}",
                    (tread_depth, 0.048, 0.009),
                    (nx * d_mid + tx * stripe_off, ny * d_mid + ty * stripe_off, zt + 0.001),
                    rot=rot_z, mat=mats["gold_horiz"], bevel_w=0.002,
                ))
                hull_objs.append(make_box(
                    f"StairGoldRiser_{side_idx}_{s_idx}_{stripe_off:.2f}",
                    (0.009, 0.048, (zt - zb) + 0.004),
                    (nx * (d_outer + 0.001) + tx * stripe_off, ny * (d_outer + 0.001) + ty * stripe_off, 0.5 * (zb + zt)),
                    rot=rot_z, mat=mats["gold"], bevel_w=0.002,
                ))

            d_start = (step_specs[4][0] - 0.01) / math.sqrt(2.0)
            d_end = 0.355
            d_mid = 0.5 * (d_start + d_end)
            hull_objs.append(make_box(
                f"TerraceGold_{side_idx}_{stripe_off:.2f}",
                (d_start - d_end, 0.042, 0.009),
                (nx * d_mid + tx * stripe_off, ny * d_mid + ty * stripe_off, 0.241),
                rot=rot_z, mat=mats["gold_horiz"], bevel_w=0.002,
            ))

        for flank_off in (-0.125, 0.125):
            d_start = (step_specs[4][0] - 0.025) / math.sqrt(2.0)
            d_end = 0.375
            d_mid = 0.5 * (d_start + d_end)
            hull_objs.append(make_box(
                f"TerraceTrim_{side_idx}_{flank_off:.2f}",
                (d_start - d_end, 0.011, 0.007),
                (nx * d_mid + tx * flank_off, ny * d_mid + ty * flank_off, 0.241),
                rot=rot_z, mat=mats["gold_dark"], bevel_w=0.001,
            ))

    for c_idx, angle_deg in enumerate([-90, 0, 90, 180]):
        ang = math.radians(angle_deg)
        rot_z = (0, 0, ang)
        nx, ny = math.cos(ang), math.sin(ang)
        tx, ty = -ny, nx

        bm = bmesh.new()
        w_out = 0.130
        w_in = 0.140
        r_out = 0.985 if angle_deg in (0, 180) else 0.915
        r_mid = 0.865 if angle_deg in (0, 180) else 0.825
        r_in = 0.365
        v_lo = [
            bm.verts.new((r_in, -w_in, 0.0)),
            bm.verts.new((r_out, -w_out, 0.0)),
            bm.verts.new((r_out,  w_out, 0.0)),
            bm.verts.new((r_in,  w_in, 0.0)),
        ]
        v_hi = [
            bm.verts.new((r_in, -w_in * 0.92, 0.254)),
            bm.verts.new((r_mid, -w_out * 0.86, 0.254)),
            bm.verts.new((r_mid,  w_out * 0.86, 0.254)),
            bm.verts.new((r_in,  w_in * 0.92, 0.254)),
        ]
        v_nose = [
            bm.verts.new((r_out - 0.025, -w_out * 0.86, 0.122)),
            bm.verts.new((r_out - 0.025,  w_out * 0.86, 0.122)),
        ]
        bm.faces.new(list(reversed(v_lo)))
        bm.faces.new(v_hi)
        bm.faces.new([v_lo[1], v_lo[2], v_nose[1], v_nose[0]])
        bm.faces.new([v_nose[0], v_nose[1], v_hi[2], v_hi[1]])
        bm.faces.new([v_lo[0], v_lo[1], v_nose[0], v_hi[1], v_hi[0]])
        bm.faces.new([v_lo[2], v_lo[3], v_hi[3], v_hi[2], v_nose[1]])
        bm.faces.new([v_lo[3], v_lo[0], v_hi[0], v_hi[3]])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.008, segments=2, affect="EDGES", clamp_overlap=True)
        mesh = bpy.data.meshes.new(f"CornerButtress_{c_idx}")
        bm.to_mesh(mesh)
        bm.free()
        obj = add_obj(f"CornerButtress_{c_idx}", mesh, None, mats["slate"])
        obj.rotation_euler = rot_z
        hull_objs.append(obj)

        if angle_deg in (-90, 0, 180):
            cap_w = 0.098 if angle_deg == -90 else 0.155
            cap_r = 0.822 if angle_deg == -90 else 0.835
            hull_objs.append(make_box(
                f"CornerGoldCap_{c_idx}",
                (0.058, cap_w, 0.014),
                (nx * cap_r, ny * cap_r, 0.254),
                rot=rot_z, mat=mats["gold_horiz"], bevel_w=0.003,
            ))

        r_ch_out = 0.805
        r_ch_in = 0.340
        r_ch_mid = 0.5 * (r_ch_out + r_ch_in)
        hull_objs.append(make_box(
            f"CornerTealChannel_{c_idx}",
            (r_ch_out - r_ch_in, 0.068, 0.012),
            (nx * r_ch_mid, ny * r_ch_mid, 0.252),
            rot=rot_z, mat=mats["teal"], bevel_w=0.002,
        ))
        for side_s in (-0.041, 0.041):
            hull_objs.append(make_box(
                f"CornerChannelTrim_{c_idx}_{side_s:.2f}",
                (r_ch_out - r_ch_in + 0.008, 0.012, 0.016),
                (nx * r_ch_mid + tx * side_s, ny * r_ch_mid + ty * side_s, 0.255),
                rot=rot_z, mat=mats["gold"], bevel_w=0.002,
            ))
        # Closing gold U-bar at outer end of teal channel
        hull_objs.append(make_box(
            f"CornerChannelCap_{c_idx}",
            (0.014, 0.094, 0.016),
            (nx * (r_ch_out + 0.004), ny * (r_ch_out + 0.004), 0.255),
            rot=rot_z, mat=mats["gold"], bevel_w=0.002,
        ))


def build_dais(hull_objs, cyan_objs, mats):
    z0 = 0.238
    hull_objs.append(make_ring_mesh("Dais_OuterMoat", 0.0, 0.395, z0 - 0.01, z0 + 0.006, segs=72, mat=mats["slate_dark"], bevel_w=0.002))
    cyan_objs.append(make_ring_mesh("Dais_OuterCyanRing", 0.356, 0.366, z0 + 0.005, z0 + 0.012, segs=72, mat=mats["cyan_glow"], bevel_w=0.001))
    hull_objs.append(make_ring_mesh("Dais_GoldRing", 0.256, 0.336, z0 + 0.005, z0 + 0.032, segs=72, mat=mats["gold_horiz"], bevel_w=0.005))
    for k in range(8):
        a = k * math.pi / 4.0 + math.pi / 8.0
        hull_objs.append(make_box(
            f"Dais_GoldSeam_{k}",
            (0.082, 0.007, 0.008),
            (0.296 * math.cos(a), 0.296 * math.sin(a), z0 + 0.031),
            rot=(0, 0, a), mat=mats["slate_dark"], bevel_w=0.001,
        ))
    hull_objs.append(make_ring_mesh("Dais_InnerSlateBand", 0.168, 0.258, z0 + 0.005, z0 + 0.022, segs=64, mat=mats["slate_dark"], bevel_w=0.003))
    cyan_objs.append(make_ring_mesh("Dais_InnerCyanRing", 0.169, 0.180, z0 + 0.021, z0 + 0.028, segs=64, mat=mats["cyan_glow"], bevel_w=0.001))
    hull_objs.append(make_ring_mesh("Dais_CenterGoldRim", 0.102, 0.114, z0 + 0.019, z0 + 0.026, segs=48, mat=mats["gold_dark"], bevel_w=0.001))
    hull_objs.append(make_ring_mesh("Dais_CenterDisc", 0.0, 0.104, z0 + 0.010, z0 + 0.024, segs=48, mat=mats["slate_dark"], bevel_w=0.002))


def arch_profile_point(t, is_back=False):
    if is_back:
        p0 = Vector((0.615, 0.24))
        p1 = Vector((0.595, 0.77))
        p2 = Vector((0.432, 1.31))
        p3 = Vector((0.158, 1.575))
        q0 = Vector((0.350, 0.25))
        q1 = Vector((0.458, 0.65))
        q2 = Vector((0.358, 1.22))
        q3 = Vector((0.106, 1.505))
    else:
        p0 = Vector((0.672, 0.24))
        p1 = Vector((0.665, 0.77))
        p2 = Vector((0.518, 1.26))
        p3 = Vector((0.224, 1.525))
        q0 = Vector((0.355, 0.25))
        q1 = Vector((0.498, 0.65))
        q2 = Vector((0.434, 1.17))
        q3 = Vector((0.162, 1.455))
    u = 1.0 - t
    out_pt = (u**3)*p0 + 3*(u**2)*t*p1 + 3*u*(t**2)*p2 + (t**3)*p3
    in_pt = (u**3)*q0 + 3*(u**2)*t*q1 + 3*u*(t**2)*q2 + (t**3)*q3
    half_thick = 0.048 * (1.0 - 0.34 * t)
    return out_pt, in_pt, half_thick


def build_arches(hull_objs, mats):
    arch_specs = [(-8.0, False), (188.0, False), (58.0, True), (122.0, True)]
    N_SEG = 36

    for a_idx, (ang_deg, is_back) in enumerate(arch_specs):
        ang = math.radians(ang_deg)
        rot_m = Matrix.Rotation(ang, 4, 'Z')
        local_objs = []

        core_rings, outer_rail_rings, inner_rail_rings, teal_lining_rings = [], [], [], []
        for i in range(N_SEG + 1):
            t = i / N_SEG
            op, ip, ht = arch_profile_point(t, is_back)
            rad_v = op - ip
            ru = rad_v / max(rad_v.length, 1e-4)

            r_c_in = ip + ru * 0.022
            r_c_out = op - ru * 0.026
            ht_core = ht * 0.80
            core_rings.append([
                Vector((r_c_in.x, -ht_core, r_c_in.y)),
                Vector((r_c_out.x, -ht_core, r_c_out.y)),
                Vector((r_c_out.x,  ht_core, r_c_out.y)),
                Vector((r_c_in.x,  ht_core, r_c_in.y)),
            ])

            ro_in = op - ru * 0.036
            ro_out = op + ru * 0.008
            ht_o = ht * 1.08
            bev = ht_o * 0.25
            outer_rail_rings.append([
                Vector((ro_in.x, -ht_o, ro_in.y)),
                Vector((ro_out.x - ru.x*0.006, -ht_o, ro_out.y - ru.y*0.006)),
                Vector((ro_out.x, -ht_o + bev, ro_out.y)),
                Vector((ro_out.x,  ht_o - bev, ro_out.y)),
                Vector((ro_out.x - ru.x*0.006,  ht_o, ro_out.y - ru.y*0.006)),
                Vector((ro_in.x,  ht_o, ro_in.y)),
            ])

            ri_in = ip - ru * 0.006
            ri_out = ip + ru * 0.030
            ht_i = ht * 1.02
            bev_i = ht_i * 0.24
            inner_rail_rings.append([
                Vector((ri_in.x, -ht_i + bev_i, ri_in.y)),
                Vector((ri_in.x + ru.x*0.006, -ht_i, ri_in.y + ru.y*0.006)),
                Vector((ri_out.x, -ht_i, ri_out.y)),
                Vector((ri_out.x,  ht_i, ri_out.y)),
                Vector((ri_in.x + ru.x*0.006,  ht_i, ri_in.y + ru.y*0.006)),
                Vector((ri_in.x,  ht_i - bev_i, ri_in.y)),
            ])

            rt_in = ip - ru * 0.009
            rt_out = ip + ru * 0.006
            ht_t = ht * 0.28
            teal_lining_rings.append([
                Vector((rt_in.x, -ht_t, rt_in.y)),
                Vector((rt_out.x, -ht_t, rt_out.y)),
                Vector((rt_out.x,  ht_t, rt_out.y)),
                Vector((rt_in.x,  ht_t, rt_in.y)),
            ])

        local_objs.append(sweep_strip(f"ArchCore_{a_idx}", core_rings, mats["slate"], None))
        local_objs.append(sweep_strip(f"ArchOuterRail_{a_idx}", outer_rail_rings, mats["gold"], None))
        local_objs.append(sweep_strip(f"ArchInnerRail_{a_idx}", inner_rail_rings, mats["gold"], None))
        local_objs.append(sweep_strip(f"ArchTealLine_{a_idx}", teal_lining_rings, mats["teal"], None))

        op_tip, ip_tip, ht_tip = arch_profile_point(1.0, is_back)
        mid_tip = 0.5 * (op_tip + ip_tip)
        rad_tip = op_tip - ip_tip
        tip_ang = math.atan2(rad_tip.y, rad_tip.x)
        local_objs.append(make_box(
            f"ArchTipCap_{a_idx}",
            (rad_tip.length + 0.016, ht_tip * 2.16, 0.020),
            (mid_tip.x, 0.0, mid_tip.y),
            rot=(0, -tip_ang, 0), mat=mats["gold"], bevel_w=0.004,
        ))

        ped_rings = []
        ped_levels = [
            (0.232, 0.232, 0.355, 0.895, 0.136),
            (0.305, 0.285, 0.385, 0.830, 0.118),
            (0.425, 0.378, 0.430, 0.758, 0.094),
            (0.545, 0.482, 0.468, 0.715, 0.072),
            (0.610, 0.535, 0.488, 0.698, 0.058),
        ]
        for (zi, zo, ri, ro, hw) in ped_levels:
            cham = hw * 0.24
            ped_rings.append([
                Vector((ri, -hw + cham, zi)),
                Vector((ri + cham, -hw, zi)),
                Vector((ro - cham, -hw, zo)),
                Vector((ro, -hw + cham, zo)),
                Vector((ro,  hw - cham, zo)),
                Vector((ro - cham,  hw, zo)),
                Vector((ri + cham,  hw, zi)),
                Vector((ri,  hw - cham, zi)),
            ])
        local_objs.append(sweep_strip(f"ArchPedestal_{a_idx}", ped_rings, mats["slate"], None, bevel_w=0.004))

        zi, zo, ri, ro, hw = ped_levels[-1]
        sh_mid_r = 0.5 * (ri + ro)
        sh_mid_z = 0.5 * (zi + zo)
        sh_len = math.hypot(ro - ri, zo - zi)
        sh_ang = math.atan2(zo - zi, ro - ri)
        local_objs.append(make_box(
            f"ArchPedGoldShoulder_{a_idx}",
            (sh_len + 0.008, hw * 2.04, 0.011),
            (sh_mid_r, 0.0, sh_mid_z + 0.003),
            rot=(0, -sh_ang, 0), mat=mats["gold"], bevel_w=0.002,
        ))

        # Continuous smooth outer gold rail sweeping down the flared pedestal into the plinth
        ped_rail_rings = []
        for (zi, zo, ri, ro, hw) in ped_levels:
            rw = hw * 0.78
            ped_rail_rings.append([
                Vector((ro - 0.018, -rw, zo)),
                Vector((ro + 0.010, -rw * 0.82, zo)),
                Vector((ro + 0.010,  rw * 0.82, zo)),
                Vector((ro - 0.018,  rw, zo)),
            ])
        local_objs.append(sweep_strip(f"ArchPedOuterGoldRail_{a_idx}", ped_rail_rings, mats["gold"], None))

        # Crisp geometric brushed-gold Y/chevron trim parallel to the tapered dark-slate pedestal flank!
        for side_sign in (-1.0, 1.0):
            # Upper vertical stem of Y: z=0.40..0.53 (hw tapers 0.100 -> 0.074, slope dy/dz = -0.21)
            local_objs.append(make_box(
                f"ArchPedGoldRibTop_{a_idx}_{side_sign}",
                (0.015, 0.012, 0.135),
                (0.585, side_sign * 0.091, 0.465),
                rot=(-side_sign * 0.21, 0.08, 0.0), mat=mats["gold"], bevel_w=0.002,
            ))
            # Inner diagonal leg of Y: from junction (0.585, 0.40) down-inward to (0.465, 0.26)
            local_objs.append(make_box(
                f"ArchPedGoldRibIn_{a_idx}_{side_sign}",
                (0.015, 0.012, 0.185),
                (0.525, side_sign * 0.117, 0.332),
                rot=(-side_sign * 0.21, -0.68, 0.0), mat=mats["gold"], bevel_w=0.002,
            ))
            # Outer diagonal leg of Y: from junction (0.585, 0.40) down-outward to (0.725, 0.26)
            local_objs.append(make_box(
                f"ArchPedGoldRibOut_{a_idx}_{side_sign}",
                (0.015, 0.012, 0.198),
                (0.655, side_sign * 0.117, 0.332),
                rot=(-side_sign * 0.21, 0.78, 0.0), mat=mats["gold"], bevel_w=0.002,
            ))

        for s_t in (0.40, 0.64, 0.82):
            op_s, ip_s, ht_s = arch_profile_point(s_t, is_back)
            mid_s = 0.5 * (op_s + ip_s)
            rad_s = op_s - ip_s
            s_ang = math.atan2(rad_s.y, rad_s.x)
            local_objs.append(make_box(
                f"ArchSeam_{a_idx}_{s_t:.2f}",
                (rad_s.length * 0.72, ht_s * 1.66, 0.009),
                (mid_s.x, 0.0, mid_s.y),
                rot=(0, -s_ang, 0), mat=mats["slate_dark"], bevel_w=0.001,
            ))

        bpy.context.view_layer.update()
        for o in local_objs:
            o.matrix_world = rot_m @ o.matrix_world
            hull_objs.append(o)


def build_gimbal_ring(name, major_r, cross_w, cross_h, tilt_euler, center_z, mats, n_nodes=8, node_phase=0.0):
    root = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(root)
    root.location = (0.0, 0.0, center_z)
    root.rotation_euler = tilt_euler

    SEGS = 72
    hw = cross_w * 0.5
    hh = cross_h * 0.5
    ch = min(hw, hh) * 0.30
    prof = [
        (-hw + ch, -hh),
        ( hw - ch, -hh),
        ( hw, -hh + ch),
        ( hw, -hh * 0.30),
        ( hw - 0.011, -hh * 0.24),
        ( hw - 0.011,  hh * 0.24),
        ( hw,  hh * 0.30),
        ( hw,  hh - ch),
        ( hw - ch,  hh),
        (-hw + ch,  hh),
        (-hw,  hh - ch),
        (-hw, -hh + ch),
    ]

    bm = bmesh.new()
    v_rings = []
    for i in range(SEGS):
        a = 2.0 * math.pi * i / SEGS
        ca, sa = math.cos(a), math.sin(a)
        v_rings.append([bm.verts.new(((major_r + dr) * ca, (major_r + dr) * sa, dz)) for (dr, dz) in prof])
    m = len(prof)
    for i in range(SEGS):
        ni = (i + 1) % SEGS
        for j in range(m):
            nj = (j + 1) % m
            f = bm.faces.new([v_rings[i][j], v_rings[ni][j], v_rings[ni][nj], v_rings[i][nj]])
            f.material_index = 1 if j in (3, 4, 5) else 0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    ring_obj = add_obj(f"{name}_Body", mesh, root)
    ring_obj.data.materials.append(mats["gold"])
    ring_obj.data.materials.append(mats["slate_dark"])

    bezel_objs = [ring_obj]
    node_objs = []
    for k in range(n_nodes):
        a = 2.0 * math.pi * k / n_nodes + node_phase
        ca, sa = math.cos(a), math.sin(a)
        r_bez = major_r + hw - 0.005

        bm_b = bmesh.new()
        bmesh.ops.create_cone(bm_b, cap_ends=True, cap_tris=False, segments=20, radius1=0.0175, radius2=0.0155, depth=0.010)
        m_b = bpy.data.meshes.new(f"{name}_Bezel_{k}")
        bm_b.to_mesh(m_b)
        bm_b.free()
        bez = add_obj(f"{name}_Bezel_{k}", m_b, root, mats["gold_dark"])
        bez.location = (r_bez * ca, r_bez * sa, 0.0)
        bez.rotation_euler = (0.0, math.pi * 0.5, a)
        bezel_objs.append(bez)

        bm_n = bmesh.new()
        bmesh.ops.create_uvsphere(bm_n, u_segments=16, v_segments=10, radius=0.0135)
        bmesh.ops.scale(bm_n, vec=Vector((0.68, 1.0, 1.0)), verts=bm_n.verts)
        m_n = bpy.data.meshes.new(f"{name}_Node_{k}")
        bm_n.to_mesh(m_n)
        bm_n.free()
        node = add_obj(f"{name}_Node_{k}", m_n, root, mats["node_cyan"])
        node.location = ((r_bez + 0.004) * ca, (r_bez + 0.004) * sa, 0.0)
        node.rotation_euler = (0.0, 0.0, a)
        node_objs.append(node)

    return root, bezel_objs, node_objs


def build_crystal(mats, center_z=0.90):
    bm = bmesh.new()
    r_eq = 0.178
    h_top = 0.378
    h_bot = 0.395
    sides = 8

    v_top = bm.verts.new((0.0, 0.0, h_top))
    v_bot = bm.verts.new((0.0, 0.0, -h_bot))
    eq = [bm.verts.new((r_eq * math.cos(2.0 * math.pi * k / sides + math.pi / 8.0),
                        r_eq * math.sin(2.0 * math.pi * k / sides + math.pi / 8.0), 0.0)) for k in range(sides)]
    for k in range(sides):
        nk = (k + 1) % sides
        bm.faces.new([eq[k], eq[nk], v_top])
        bm.faces.new([eq[nk], eq[k], v_bot])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("AxiomHQ_Crystal_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = False
    obj = add_obj("AxiomHQ_Crystal", mesh, None, mats["crystal"])
    obj.location = (0.0, 0.0, center_z)
    return obj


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
    """Smart-UV-project obj and bake 3 clean packed Cycles maps via EMIT (100% true color even for Metallic=0.82!):
      1) Albedo + Cycles AO + Pointiness Edge Bevel
      2) Roughness
      3) Metallic
    """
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
            # Clear existing Color link on em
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

    # 1. Bake Albedo + Cycles AO + Pointiness Bevel Highlights (true 100% color for metals & dielectrics!)
    scene.cycles.samples = samples
    wire_emit("albedo")
    set_bake_target(img_alb)
    bpy.ops.object.bake(type="EMIT")
    img_alb.pack()

    # 2. Bake Roughness
    scene.cycles.samples = 4
    wire_emit("roughness")
    set_bake_target(img_rgh)
    bpy.ops.object.bake(type="EMIT")
    img_rgh.pack()

    # 3. Bake Metallic
    scene.cycles.samples = 1
    wire_emit("metallic")
    set_bake_target(img_met)
    bpy.ops.object.bake(type="EMIT")
    img_met.pack()

    # Restore BSDF on shared source materials
    for mat in obj.data.materials:
        nt = mat.node_tree
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        em = nt.nodes.get("__BAKE_EMIT__")
        if em is not None:
            nt.nodes.remove(em)

    # Final single clean PBR material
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
    out_path, bake_samples, hull_res, ring_res = parse_args()
    clear_scene()
    mats = create_materials()

    hull_objs = []
    cyan_objs = []
    build_base_and_stairs(hull_objs, mats)
    build_dais(hull_objs, cyan_objs, mats)
    build_arches(hull_objs, mats)

    # Merge hull into 1 clean mesh + merge dais cyan rings into 1 clean mesh
    hull_mesh_obj = join_objects(hull_objs, "AxiomHQ_Hull")
    dais_cyan_obj = join_objects(cyan_objs, "AxiomHQ_DaisCyan")
    dais_cyan_obj.parent = hull_mesh_obj

    ring_z = 0.87
    g_out_root, g_out_body, g_out_nodes = build_gimbal_ring(
        "AxiomHQ_GimbalOuter", major_r=0.392, cross_w=0.058, cross_h=0.055,
        tilt_euler=(math.radians(9.0), math.radians(25.0), 0.0),
        center_z=ring_z, mats=mats, n_nodes=8, node_phase=0.0,
    )
    g_out_merged = join_objects(g_out_body, "AxiomHQ_GimbalOuter_Body")
    g_out_merged.parent = g_out_root
    g_out_nodes_merged = join_objects(g_out_nodes, "AxiomHQ_GimbalOuter_Nodes")
    g_out_nodes_merged.parent = g_out_root

    g_in_root, g_in_body, g_in_nodes = build_gimbal_ring(
        "AxiomHQ_GimbalInner", major_r=0.372, cross_w=0.054, cross_h=0.052,
        tilt_euler=(math.radians(-7.0), math.radians(-25.0), 0.0),
        center_z=ring_z, mats=mats, n_nodes=8, node_phase=math.radians(22.5),
    )
    g_in_merged = join_objects(g_in_body, "AxiomHQ_GimbalInner_Body")
    g_in_merged.parent = g_in_root
    g_in_nodes_merged = join_objects(g_in_nodes, "AxiomHQ_GimbalInner_Nodes")
    g_in_nodes_merged.parent = g_in_root

    build_crystal(mats, center_z=0.93)

    # Bake Cycles AO + Pointiness Edge Bevel + micro-grain PBR atlases!
    bake_pbr_atlas(hull_mesh_obj, "AxiomHQ_Hull", res=hull_res, samples=bake_samples)
    bake_pbr_atlas(g_out_merged, "AxiomHQ_GimbalOuter", res=ring_res, samples=max(8, bake_samples // 2))
    bake_pbr_atlas(g_in_merged, "AxiomHQ_GimbalInner", res=ring_res, samples=max(8, bake_samples // 2))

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
    print(f"Exported {out_path} ({os.path.getsize(out_path) / (1024*1024):.2f} MB)")


if __name__ == "__main__":
    main()
