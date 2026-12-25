"""Procedural hard-surface Blender 5.2 builder + 2K Cycles PBR baker
for the Axiom HQ — Consensus Spire.

Option 1 upgrade:
- Sleek Gothic-arch pointed pylons with clean unified vertical-blade crown tips
  and flush concave armored base flares (no protruding toothpick Y-struts).
- Higher, balanced X-cross gimbal hoops exposing the crystal's sharp bottom tip.
- Flush inlaid antique bronze-gold stair trim bands inside beveled dark-slate steps.
- Thinner crisp electric-cyan concentric deck rings.
- Real Cycles-baked PBR atlases packed directly into the GLB:
  - AxiomHQ_Armor_BakedPBR (2048x2048 albedo/roughness/normal, metallic 0.32)
    with struct_steel grain, AO crevice grime, and Pointiness edge wear.
  - AxiomHQ_Gold_BakedPBR (1024x1024 albedo/roughness/normal, metallic 0.84)
    in rich warm antique bronze-gold.
- Filmic Medium High Contrast color management for vivid electric cyan-turquoise
  crystal & rings (eliminates AgX milky washout).

Run:
  "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" \
      --background --python assets/blender/build_axiom_hq.py -- \
      --preview path/to/preview.png
"""

import math
import os
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TEX_DIR = os.path.join(ROOT_DIR, "web-client", "public", "assets", "textures", "sector09")
OUT_PATH = os.path.join(ROOT_DIR, "assets", "models", "axiom_hq_consensus_spire.glb")

TARGET_SPAN_XY = 2.0  # [-1.0, 1.0]
CRYSTAL_CENTER_Z = 0.80
BAKE_SAMPLES = 16


def parse_args():
    argv = sys.argv
    extra = argv[argv.index("--") + 1:] if "--" in argv else []
    preview_path = None
    out_path = OUT_PATH
    i = 0
    while i < len(extra):
        if extra[i] == "--preview" and i + 1 < len(extra):
            preview_path = os.path.abspath(extra[i + 1])
            i += 2
        elif extra[i] == "--out" and i + 1 < len(extra):
            out_path = os.path.abspath(extra[i + 1])
            i += 2
        else:
            i += 1
    return out_path, preview_path


# ---------------------------------------------------------------------------
# Procedural Weathered PBR Materials (box-projected 2K steel + AO + edge wear)
# ---------------------------------------------------------------------------

def load_img(filename, colorspace="sRGB"):
    path = os.path.join(TEX_DIR, filename)
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def make_weathered_mat(
    name,
    base_color,
    tex_prefix="struct_steel",
    tex_scale=3.0,
    metallic=0.32,
    rough_bias=0.0,
    rough_mult=0.85,
    grain_factor=0.52,
    dirt_factor=0.36,
    grime_strength=0.68,
    edge_wear=0.22,
    edge_color=(0.38, 0.42, 0.47, 1.0),
    bump_strength=0.18,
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
    mp.inputs["Scale"].default_value = (tex_scale, tex_scale, tex_scale)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    # Real 2K brushed steel grain
    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = load_img(f"{tex_prefix}_albedo.png", "sRGB")
    tex_alb.projection = "BOX"
    tex_alb.projection_blend = 0.25
    nt.links.new(mp.outputs["Vector"], tex_alb.inputs["Vector"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = 0.22
    hsv.inputs["Value"].default_value = 1.12
    nt.links.new(tex_alb.outputs["Color"], hsv.inputs["Color"])

    tint = nt.nodes.new("ShaderNodeMix")
    tint.data_type = "RGBA"
    tint.blend_type = "MULTIPLY"
    tint.inputs["Factor"].default_value = grain_factor
    tint.inputs[6].default_value = (*base_color, 1.0)
    nt.links.new(hsv.outputs["Color"], tint.inputs[7])

    # Cycles AO crevice grime
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.16
    ao_ramp = nt.nodes.new("ShaderNodeValToRGB")
    ao_ramp.color_ramp.elements[0].position = 0.14
    ao_ramp.color_ramp.elements[0].color = (0.16, 0.16, 0.18, 1.0)
    ao_ramp.color_ramp.elements[1].position = 0.86
    ao_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(ao.outputs["AO"], ao_ramp.inputs["Fac"])

    grime_mix = nt.nodes.new("ShaderNodeMix")
    grime_mix.data_type = "RGBA"
    grime_mix.blend_type = "MULTIPLY"
    grime_mix.inputs["Factor"].default_value = grime_strength
    nt.links.new(tint.outputs[2], grime_mix.inputs[6])
    nt.links.new(ao_ramp.outputs["Color"], grime_mix.inputs[7])

    # Subtle noise blotch variation
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 10.0
    noise.inputs["Detail"].default_value = 5.0
    noise.inputs["Roughness"].default_value = 0.62
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

    dirt_ramp = nt.nodes.new("ShaderNodeValToRGB")
    dirt_ramp.color_ramp.elements[0].position = 0.32
    dirt_ramp.color_ramp.elements[0].color = (0.76, 0.74, 0.72, 1.0)
    dirt_ramp.color_ramp.elements[1].position = 0.74
    dirt_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(noise.outputs["Fac"], dirt_ramp.inputs["Fac"])

    dirt_mix = nt.nodes.new("ShaderNodeMix")
    dirt_mix.data_type = "RGBA"
    dirt_mix.blend_type = "MULTIPLY"
    dirt_mix.inputs["Factor"].default_value = dirt_factor
    nt.links.new(grime_mix.outputs[2], dirt_mix.inputs[6])
    nt.links.new(dirt_ramp.outputs["Color"], dirt_mix.inputs[7])

    # Pointiness bevel edge-wear highlights
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    edge_ramp = nt.nodes.new("ShaderNodeValToRGB")
    edge_ramp.color_ramp.elements[0].position = 0.515
    edge_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    edge_ramp.color_ramp.elements[1].position = 0.575
    edge_ramp.color_ramp.elements[1].color = (edge_wear, edge_wear, edge_wear, 1.0)
    nt.links.new(geom.outputs["Pointiness"], edge_ramp.inputs["Fac"])

    wear_mix = nt.nodes.new("ShaderNodeMix")
    wear_mix.data_type = "RGBA"
    wear_mix.blend_type = "MIX"
    nt.links.new(edge_ramp.outputs["Color"], wear_mix.inputs["Factor"])
    nt.links.new(dirt_mix.outputs[2], wear_mix.inputs[6])
    wear_mix.inputs[7].default_value = edge_color
    nt.links.new(wear_mix.outputs[2], bsdf.inputs["Base Color"])

    # Roughness from real PBR scan
    tex_r = nt.nodes.new("ShaderNodeTexImage")
    tex_r.image = load_img(f"{tex_prefix}_roughness.png", "Non-Color")
    tex_r.projection = "BOX"
    tex_r.projection_blend = 0.25
    nt.links.new(mp.outputs["Vector"], tex_r.inputs["Vector"])

    r_math = nt.nodes.new("ShaderNodeMath")
    r_math.operation = "MULTIPLY_ADD"
    r_math.inputs[1].default_value = rough_mult
    r_math.inputs[2].default_value = rough_bias
    r_math.use_clamp = True
    nt.links.new(tex_r.outputs["Color"], r_math.inputs[0])
    nt.links.new(r_math.outputs["Value"], bsdf.inputs["Roughness"])

    # Micro-bump from real brushed steel scan
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.010
    nt.links.new(tex_alb.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def make_pbr_mat(name, base_color, metallic=0.3, roughness=0.4, emission=None, emission_strength=0.0, coat=0.0, transmission=0.0, ior=1.45):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if coat > 0.0 and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.05
    if transmission > 0.0 and "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = transmission
        bsdf.inputs["IOR"].default_value = ior
    if emission is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def create_materials():
    return {
        "obsidian": make_weathered_mat(
            "ObsidianArmor",
            base_color=(0.042, 0.048, 0.058),
            tex_scale=3.4,
            metallic=0.32,
            rough_bias=0.04,
            rough_mult=0.72,
            grime_strength=0.72,
            edge_wear=0.22,
            edge_color=(0.30, 0.34, 0.40, 1.0),
            bump_strength=0.18,
        ),
        "stair_slate": make_weathered_mat(
            "StairSlate",
            base_color=(0.068, 0.075, 0.088),
            tex_scale=3.0,
            metallic=0.24,
            rough_bias=0.08,
            rough_mult=0.78,
            grime_strength=0.74,
            edge_wear=0.24,
            edge_color=(0.34, 0.38, 0.43, 1.0),
            bump_strength=0.20,
        ),
        "obsidian_dark": make_weathered_mat(
            "ObsidianDark",
            base_color=(0.022, 0.026, 0.032),
            tex_scale=3.8,
            metallic=0.36,
            rough_bias=0.05,
            rough_mult=0.74,
            grime_strength=0.76,
            edge_wear=0.20,
            edge_color=(0.24, 0.28, 0.33, 1.0),
            bump_strength=0.18,
        ),
        "teal": make_weathered_mat(
            "TealInlay",
            base_color=(0.038, 0.120, 0.150),
            tex_scale=3.6,
            metallic=0.28,
            rough_bias=0.0,
            rough_mult=0.68,
            grime_strength=0.64,
            edge_wear=0.18,
            edge_color=(0.22, 0.36, 0.42, 1.0),
            bump_strength=0.14,
        ),
        "gold": make_weathered_mat(
            "BrushedGold",
            base_color=(0.86, 0.70, 0.36),
            tex_scale=4.2,
            metallic=0.70,
            rough_bias=-0.04,
            rough_mult=0.52,
            grain_factor=0.25,
            dirt_factor=0.14,
            grime_strength=0.28,
            edge_wear=0.32,
            edge_color=(0.98, 0.86, 0.56, 1.0),
            bump_strength=0.12,
        ),
        "cyan": make_pbr_mat(
            "CyanEmissive",
            base_color=(0.06, 0.80, 1.0),
            metallic=0.02,
            roughness=0.14,
            emission=(0.0, 0.78, 1.0),
            emission_strength=1.75,
        ),
        "crystal": make_pbr_mat(
            "CrystalCore",
            base_color=(0.0, 0.44, 0.82),
            metallic=0.04,
            roughness=0.04,
            emission=(0.0, 0.78, 1.0),
            emission_strength=0.70,
            coat=1.0,
            transmission=0.24,
            ior=1.45,
        ),
        "crystal_inner": make_pbr_mat(
            "CrystalInner",
            base_color=(0.06, 0.92, 1.0),
            metallic=0.0,
            roughness=0.06,
            emission=(0.06, 0.92, 1.0),
            emission_strength=1.45,
        ),
    }


# ---------------------------------------------------------------------------
# Mesh Helpers
# ---------------------------------------------------------------------------

def new_mesh_obj(name, bm, mat, location=(0.0, 0.0, 0.0), smooth=False):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = smooth
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def bevel_bm(bm, width=0.004, segments=1, angle_limit_deg=28.0):
    angle_rad = math.radians(angle_limit_deg)
    edges = [
        e for e in bm.edges
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > angle_rad
    ]
    if edges:
        bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=width,
            offset_type="OFFSET",
            segments=segments,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )


def add_hex_prism(bm, radius, z0, z1, rot_z=0.0):
    verts_b = []
    verts_t = []
    for i in range(6):
        a = rot_z + i * (math.pi / 3.0)
        x = radius * math.cos(a)
        y = radius * math.sin(a)
        verts_b.append(bm.verts.new((x, y, z0)))
        verts_t.append(bm.verts.new((x, y, z1)))
    bm.faces.new(verts_b[::-1])
    bm.faces.new(verts_t)
    for i in range(6):
        j = (i + 1) % 6
        bm.faces.new([verts_b[i], verts_b[j], verts_t[j], verts_t[i]])


def add_box_transformed(bm, size_xyz, matrix):
    sx, sy, sz = size_xyz
    scale_m = Matrix.Diagonal((sx, sy, sz, 1.0))
    bmesh.ops.create_cube(bm, size=1.0, matrix=matrix @ scale_m)


def add_ring_strip(bm, r_inner, r_outer, z0, z1, segs=64):
    vb_i, vb_o, vt_i, vt_o = [], [], [], []
    for i in range(segs):
        a = (2.0 * math.pi * i) / segs
        ca, sa = math.cos(a), math.sin(a)
        vb_i.append(bm.verts.new((r_inner * ca, r_inner * sa, z0)))
        vb_o.append(bm.verts.new((r_outer * ca, r_outer * sa, z0)))
        vt_i.append(bm.verts.new((r_inner * ca, r_inner * sa, z1)))
        vt_o.append(bm.verts.new((r_outer * ca, r_outer * sa, z1)))
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new([vb_o[i], vb_o[j], vt_o[j], vt_o[i]])
        bm.faces.new([vb_i[j], vb_i[i], vt_i[i], vt_i[j]])
        bm.faces.new([vt_i[i], vt_o[i], vt_o[j], vt_i[j]])
        bm.faces.new([vb_o[i], vb_i[i], vb_i[j], vb_o[j]])


def add_arc_ring_strip(bm, r_inner, r_outer, z0, z1, a_start, a_end, segs=24):
    vb_i, vb_o, vt_i, vt_o = [], [], [], []
    for i in range(segs + 1):
        t = i / segs
        a = a_start + (a_end - a_start) * t
        ca, sa = math.cos(a), math.sin(a)
        vb_i.append(bm.verts.new((r_inner * ca, r_inner * sa, z0)))
        vb_o.append(bm.verts.new((r_outer * ca, r_outer * sa, z0)))
        vt_i.append(bm.verts.new((r_inner * ca, r_inner * sa, z1)))
        vt_o.append(bm.verts.new((r_outer * ca, r_outer * sa, z1)))
    for i in range(segs):
        j = i + 1
        bm.faces.new([vb_o[i], vb_o[j], vt_o[j], vt_o[i]])
        bm.faces.new([vb_i[j], vb_i[i], vt_i[i], vt_i[j]])
        bm.faces.new([vt_i[i], vt_o[i], vt_o[j], vt_i[j]])
        bm.faces.new([vb_o[i], vb_i[i], vb_i[j], vb_o[j]])
    bm.faces.new([vb_i[0], vb_o[0], vt_o[0], vt_i[0]])
    bm.faces.new([vb_o[-1], vb_i[-1], vt_i[-1], vt_o[-1]])


def append_loft_xz(bm, centers, normals_out, d_in_list, d_out_list, y_min_list, y_max_list, rot_m, cap_top=True, top_vx=None, top_outer_drop=0.048):
    """Loft a crisp arch blade with unified vertical-blade crown cut."""
    rings = []
    n_pts = len(centers)
    for i in range(n_pts):
        p = centers[i]
        n = normals_out[i]
        di = d_in_list[i]
        do = d_out_list[i]
        y0 = y_min_list[i]
        y1 = y_max_list[i]
        p_out = p + n * do
        p_in = p + n * di
        if i == n_pts - 1 and top_vx is not None:
            # Clean unified vertical inner blade cut with sloped top-outer chamfer
            p_in = Vector((top_vx, 0.0, p_in.z))
            p_out = Vector((top_vx + max(0.024, (do - di)), 0.0, p_in.z - top_outer_drop))
        c0 = bm.verts.new(rot_m @ (p_out + Vector((0.0, y0, 0.0))))
        c1 = bm.verts.new(rot_m @ (p_out + Vector((0.0, y1, 0.0))))
        c2 = bm.verts.new(rot_m @ (p_in + Vector((0.0, y1, 0.0))))
        c3 = bm.verts.new(rot_m @ (p_in + Vector((0.0, y0, 0.0))))
        rings.append((c0, c1, c2, c3))

    for i in range(len(rings) - 1):
        a = rings[i]
        b = rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            bm.faces.new([a[k], a[kn], b[kn], b[k]])

    bm.faces.new([rings[0][3], rings[0][2], rings[0][1], rings[0][0]])
    if cap_top:
        bm.faces.new([rings[-1][0], rings[-1][1], rings[-1][2], rings[-1][3]])


# ---------------------------------------------------------------------------
# 1. 4-Step Hexagonal Plinth with Flush Inlaid Gold Stair Trim
# ---------------------------------------------------------------------------

def build_hex_plinth(mats):
    armor_objs = []
    gold_objs = []

    bm_stairs = bmesh.new()
    bm_deck = bmesh.new()
    hex_rot = math.radians(30.0)  # front vertex at 270 deg (-Y)

    tier_specs = [
        (1.000, 0.000, 0.056),
        (0.916, 0.054, 0.110),
        (0.832, 0.108, 0.164),
        (0.748, 0.162, 0.218),
    ]
    for r, z0, z1 in tier_specs:
        add_hex_prism(bm_stairs, r, z0, z1, rot_z=hex_rot)
    bevel_bm(bm_stairs, width=0.006, segments=1)
    armor_objs.append(new_mesh_obj("Plinth_Stairs", bm_stairs, mats["stair_slate"]))

    add_hex_prism(bm_deck, 0.678, 0.216, 0.238, rot_z=hex_rot)
    bevel_bm(bm_deck, width=0.004, segments=1)
    armor_objs.append(new_mesh_obj("Plinth_Deck", bm_deck, mats["obsidian"]))

    bm_but = bmesh.new()
    bm_but_gold = bmesh.new()
    bm_but_teal = bmesh.new()
    apothem_scale = math.cos(math.pi / 6.0)

    for i in range(6):
        ang = hex_rot + i * (math.pi / 3.0)
        rot_m = Matrix.Rotation(ang, 4, "Z")

        # Sleek wide beveled corner buttress spine
        prof = [
            (0.992, 0.000),
            (1.018, 0.048),
            (0.996, 0.106),
            (0.892, 0.168),
            (0.768, 0.218),
            (0.585, 0.246),
            (0.455, 0.246),
            (0.455, 0.205),
        ]
        hw = 0.068
        verts_l = [bm_but.verts.new(rot_m @ Vector((r, -hw, z))) for r, z in prof]
        verts_r = [bm_but.verts.new(rot_m @ Vector((r, hw, z))) for r, z in prof]
        bm_but.faces.new(verts_l[::-1])
        bm_but.faces.new(verts_r)
        for k in range(len(prof)):
            kn = (k + 1) % len(prof)
            bm_but.faces.new([verts_l[k], verts_l[kn], verts_r[kn], verts_r[k]])

        # Two subtle vertical dark groove notches on front nose
        for ny in (-0.028, 0.028):
            nm = rot_m @ Matrix.Translation((1.010, ny, 0.072)) @ Matrix.Rotation(math.radians(8.0), 4, "Y")
            add_box_transformed(bm_but, (0.010, 0.008, 0.056), nm)

        # Prominent crisp champagne-gold rectangular shoulder cap plate above nose
        cap_m = rot_m @ Matrix.Translation((0.835, 0.0, 0.196)) @ Matrix.Rotation(math.radians(23.5), 4, "Y")
        add_box_transformed(bm_but_gold, (0.115, 0.074, 0.013), cap_m)

        # Sleek flat recessed dark slate-teal top channel on buttress
        tm = rot_m @ Matrix.Translation((0.608, 0.0, 0.244)) @ Matrix.Rotation(math.radians(6.0), 4, "Y")
        add_box_transformed(bm_but_teal, (0.290, 0.064, 0.006), tm)

        # Crisp gold border trim framing teal channel & forking around pedestal collar
        for sy in (-0.058, 0.058):
            sm = rot_m @ Matrix.Translation((0.618, sy, 0.241)) @ Matrix.Rotation(math.radians(6.5), 4, "Y")
            add_box_transformed(bm_but_gold, (0.268, 0.014, 0.009), sm)
            fk_ang = math.radians(38.0 if sy > 0 else -38.0)
            fm = rot_m @ Matrix.Translation((0.455, sy * 1.44, 0.241)) @ Matrix.Rotation(fk_ang, 4, "Z")
            add_box_transformed(bm_but_gold, (0.106, 0.014, 0.009), fm)

        # Crisp flush inlaid gold stair trim bands (0.0025 proud, beveled)
        face_ang = ang + math.pi / 6.0
        frot = Matrix.Rotation(face_ang, 4, "Z")
        band_specs = [
            (-0.185, 0.056),  # wide outer band
            (-0.114, 0.022),  # narrow inner stripe
            (+0.114, 0.022),  # narrow inner stripe
            (+0.185, 0.056),  # wide outer band
        ]
        for t_idx in range(4):
            r_outer = tier_specs[t_idx][0] * apothem_scale
            z_top = tier_specs[t_idx][2]
            z_bot = tier_specs[t_idx][1]
            z_mid = 0.5 * (z_top + z_bot)
            for sy, bw in band_specs:
                tr_m = frot @ Matrix.Translation((r_outer - 0.036, sy, z_top + 0.0025))
                add_box_transformed(bm_but_gold, (0.072, bw, 0.005), tr_m)
                rs_m = frot @ Matrix.Translation((r_outer + 0.0022, sy, z_mid))
                add_box_transformed(bm_but_gold, (0.005, bw, (z_top - z_bot)), rs_m)

        # Geometric gold deck inlay lines leading toward pedestal collar
        for sy in (-0.185, +0.185):
            in_m = frot @ Matrix.Translation((0.505, sy * 0.85, 0.240)) @ Matrix.Rotation(math.radians(-16.0 if sy > 0 else 16.0), 4, "Z")
            add_box_transformed(bm_but_gold, (0.148, 0.015, 0.006), in_m)

        # Top hex deck gold border bar
        deck_r = 0.655 * apothem_scale
        dm = frot @ Matrix.Translation((deck_r, 0.0, 0.240))
        add_box_transformed(bm_but_gold, (0.016, 0.54, 0.006), dm)

    bevel_bm(bm_but, width=0.005, segments=1)
    bevel_bm(bm_but_gold, width=0.0015, segments=1)
    armor_objs.append(new_mesh_obj("Plinth_Buttresses", bm_but, mats["obsidian_dark"]))
    armor_objs.append(new_mesh_obj("Plinth_TealInlay", bm_but_teal, mats["teal"]))
    gold_objs.append(new_mesh_obj("Plinth_GoldTrim", bm_but_gold, mats["gold"]))
    return armor_objs, gold_objs


# ---------------------------------------------------------------------------
# 2. Central Pedestal, Radial Seam Notches & Thin Crisp Cyan Deck Rings
# ---------------------------------------------------------------------------

def build_pedestal_rings(mats):
    armor_objs = []
    gold_objs = []

    bm_obs = bmesh.new()
    bm_gold = bmesh.new()
    bm_cyan = bmesh.new()

    add_ring_strip(bm_obs, 0.001, 0.455, 0.218, 0.234, segs=64)
    add_ring_strip(bm_obs, 0.132, 0.292, 0.230, 0.244, segs=64)
    add_ring_strip(bm_obs, 0.001, 0.106, 0.230, 0.244, segs=48)

    # Thinner crisp outer electric-cyan arc ring segments
    for i in range(4):
        base_a = math.radians(90.0 * i)
        add_arc_ring_strip(
            bm_cyan,
            r_inner=0.390,
            r_outer=0.414,
            z0=0.233,
            z1=0.244,
            a_start=base_a - 0.50,
            a_end=base_a + 0.50,
            segs=28,
        )

    # Raised beveled antique bronze-gold collar
    add_ring_strip(bm_gold, 0.295, 0.370, 0.230, 0.258, segs=64)
    # Thin inner gold trim ring
    add_ring_strip(bm_gold, 0.256, 0.274, 0.236, 0.250, segs=64)
    # Thin center gold ring
    add_ring_strip(bm_gold, 0.106, 0.132, 0.238, 0.252, segs=48)

    # Thinner crisp inner electric-cyan ring beneath the crystal tip
    add_ring_strip(bm_cyan, 0.224, 0.244, 0.237, 0.251, segs=64)

    bevel_bm(bm_gold, width=0.004, segments=2)
    armor_objs.append(new_mesh_obj("Pedestal_Obsidian", bm_obs, mats["obsidian_dark"]))
    gold_objs.append(new_mesh_obj("Pedestal_Gold", bm_gold, mats["gold"]))
    cyan_obj = new_mesh_obj("Pedestal_Cyan", bm_cyan, mats["cyan"])
    return armor_objs, gold_objs, cyan_obj


# ---------------------------------------------------------------------------
# 3. Sleek Gothic-Arch Pylons (Unified Blade Crown + Flush Concave Base Flare)
# ---------------------------------------------------------------------------

def pylon_curve_point(t, z_top=1.46, r_top=0.185, r_mid=0.680):
    """Sleek pointed Gothic arch planted solidly on the hex deck."""
    p0 = Vector((0.610, 0.0, 0.22))
    p1 = Vector((r_mid, 0.0, 0.74))
    p2 = Vector((0.500, 0.0, z_top - 0.16))
    p3 = Vector((r_top, 0.0, z_top))
    u = 1.0 - t
    return (
        p0 * (u ** 3)
        + p1 * (3.0 * u * u * t)
        + p2 * (3.0 * u * t * t)
        + p3 * (t ** 3)
    )


def build_curved_pylons(mats):
    armor_objs = []
    gold_objs = []

    bm_obs = bmesh.new()
    bm_gold = bmesh.new()
    bm_teal = bmesh.new()

    segs = 32
    ts = [i / segs for i in range(segs + 1)]

    # (angle_deg, z_top, r_top, r_mid)
    pylon_configs = [
        (186.0, 1.46, 0.195, 0.685),  # front-left
        (354.0, 1.46, 0.195, 0.685),  # front-right
        (118.0, 1.58, 0.145, 0.650),  # back-left (taller inner crown prong)
        (62.0,  1.58, 0.145, 0.650),  # back-right (taller inner crown prong)
    ]

    for ang_deg, z_top, r_top, r_mid in pylon_configs:
        rot_m = Matrix.Rotation(math.radians(ang_deg), 4, "Z")
        pts_base = [pylon_curve_point(t, z_top=z_top, r_top=r_top, r_mid=r_mid) for t in ts]

        normals_out = []
        for i in range(len(ts)):
            if i == 0:
                tg = (pts_base[1] - pts_base[0]).normalized()
            elif i == len(ts) - 1:
                tg = (pts_base[-1] - pts_base[-2]).normalized()
            else:
                tg = (pts_base[i + 1] - pts_base[i - 1]).normalized()
            n_out = Vector((tg.z, 0.0, -tg.x)).normalized()
            if n_out.x < 0.0:
                n_out = -n_out
            normals_out.append(n_out)

        # Sleek tapered blade profile with flush concave armored base flare (NO toothpick struts!)
        d_in_obs = [-(0.072 * (1.0 - 0.42 * t) + 0.052 * ((1.0 - t) ** 3.6)) for t in ts]
        d_out_obs = [+(0.074 * (1.0 - 0.42 * t) + 0.105 * ((1.0 - t) ** 4.0)) for t in ts]
        hw_obs = [0.026 * (1.0 - 0.26 * t) + 0.016 * ((1.0 - t) ** 4.0) for t in ts]

        top_vx = r_top - 0.012

        # Dark charcoal blade web
        append_loft_xz(
            bm_obs, pts_base, normals_out,
            d_in_obs, d_out_obs,
            [-w for w in hw_obs], [w for w in hw_obs],
            rot_m, cap_top=True, top_vx=top_vx, top_outer_drop=0.052,
        )

        # Bolder beveled champagne-gold OUTER spine tapering cleanly into unified blade cut
        append_loft_xz(
            bm_gold, pts_base, normals_out,
            [d - 0.005 for d in d_out_obs],
            [d + 0.020 * (1.0 - 0.18 * ts[i]) for i, d in enumerate(d_out_obs)],
            [-w * 1.10 for w in hw_obs],
            [+w * 1.10 for w in hw_obs],
            rot_m, cap_top=True, top_vx=top_vx + 0.024, top_outer_drop=0.058,
        )

        # Parallel thin flush champagne-gold accent rib along the arch blade face
        rib_in = [0.5 * (d_in_obs[i] + d_out_obs[i]) + 0.008 for i in range(len(ts))]
        rib_out = [0.5 * (d_in_obs[i] + d_out_obs[i]) + 0.020 for i in range(len(ts))]
        for side_s in (-1.0, 1.0):
            append_loft_xz(
                bm_gold, pts_base, normals_out,
                rib_in, rib_out,
                [min(side_s * (hw_obs[i] - 0.002), side_s * (hw_obs[i] + 0.004)) for i in range(len(ts))],
                [max(side_s * (hw_obs[i] - 0.002), side_s * (hw_obs[i] + 0.004)) for i in range(len(ts))],
                rot_m, cap_top=True, top_vx=top_vx + 0.010, top_outer_drop=0.050,
            )

        # Bolder beveled champagne-gold INNER rim tapering cleanly into unified blade cut
        append_loft_xz(
            bm_gold, pts_base, normals_out,
            [d - 0.017 * (1.0 - 0.18 * ts[i]) for i, d in enumerate(d_in_obs)],
            [d + 0.005 for d in d_in_obs],
            [-w * 1.02 for w in hw_obs],
            [+w * 1.02 for w in hw_obs],
            rot_m, cap_top=True, top_vx=top_vx - 0.008, top_outer_drop=0.044,
        )

        # Flush subtle recessed slate-teal inner channel facing the crystal
        for side_s in (-1.0, 1.0):
            append_loft_xz(
                bm_teal, pts_base, normals_out,
                [d_in_obs[i] * 0.78 for i in range(len(ts))],
                [d_in_obs[i] * 0.42 for i in range(len(ts))],
                [min(side_s * (hw_obs[i] - 0.002), side_s * (hw_obs[i] + 0.003)) for i in range(len(ts))],
                [max(side_s * (hw_obs[i] - 0.002), side_s * (hw_obs[i] + 0.003)) for i in range(len(ts))],
                rot_m, cap_top=True, top_vx=top_vx + 0.002, top_outer_drop=0.048,
            )

        # Flush inlaid gold geometric base-panel collar hugging lower concave flare
        for b_idx in (2, 4):
            bp = pts_base[b_idx]
            bn = normals_out[b_idx]
            col_m = rot_m @ Matrix.Translation(bp + bn * (d_out_obs[b_idx] * 0.45)) @ Matrix.Rotation(math.radians(8.0 + b_idx * 3.0), 4, "Y")
            add_box_transformed(bm_gold, (0.205 if b_idx == 2 else 0.165, hw_obs[b_idx] * 2.18, 0.008), col_m)

    bevel_bm(bm_obs, width=0.003, segments=1)
    bevel_bm(bm_gold, width=0.002, segments=1)
    armor_objs.append(new_mesh_obj("Pylons_Obsidian", bm_obs, mats["obsidian"]))
    armor_objs.append(new_mesh_obj("Pylons_Teal", bm_teal, mats["teal"]))
    gold_objs.append(new_mesh_obj("Pylons_Gold", bm_gold, mats["gold"]))
    return armor_objs, gold_objs


# ---------------------------------------------------------------------------
# 4. Bold Smooth-Beveled Antique Bronze-Gold Gimbal Rings
# ---------------------------------------------------------------------------

def build_gimbal_ring(name, major_r, thickness_r, height_z, tilt_euler_deg, mats, num_nodes=6, node_offset_deg=-90.0):
    tilt_m = Euler([math.radians(a) for a in tilt_euler_deg], "XYZ").to_matrix().to_4x4()

    bm_gold = bmesh.new()
    bm_dark = bmesh.new()
    bm_cyan = bmesh.new()

    segs = 72
    r_in = major_r - thickness_r * 0.5
    r_out = major_r + thickness_r * 0.5
    hz = height_z * 0.5

    add_ring_strip(bm_gold, r_in, r_out, -hz, hz, segs=segs)
    bevel_bm(bm_gold, width=0.008, segments=2)

    add_ring_strip(bm_dark, r_out - 0.003, r_out + 0.0025, -hz * 0.22, hz * 0.22, segs=segs)

    for i in range(num_nodes):
        a = math.radians(node_offset_deg) + (2.0 * math.pi * i) / num_nodes
        ca, sa = math.cos(a), math.sin(a)
        pos_sock = Vector(((r_out + 0.002) * ca, (r_out + 0.002) * sa, 0.0))
        rot_sock = Matrix.Rotation(a, 4, "Z") @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
        sock_m = Matrix.Translation(pos_sock) @ rot_sock

        bmesh.ops.create_cone(
            bm_dark,
            cap_ends=True,
            cap_tris=False,
            segments=18,
            radius1=0.028,
            radius2=0.023,
            depth=0.015,
            matrix=sock_m,
        )
        pos_orb = Vector(((r_out + 0.008) * ca, (r_out + 0.008) * sa, 0.0))
        orb_m = Matrix.Translation(pos_orb) @ rot_sock
        bmesh.ops.create_uvsphere(
            bm_cyan,
            u_segments=14,
            v_segments=10,
            radius=0.019,
            matrix=orb_m @ Matrix.Diagonal((1.0, 1.0, 0.62, 1.0)),
        )

    bmesh.ops.transform(bm_gold, matrix=tilt_m, verts=bm_gold.verts)
    bmesh.ops.transform(bm_dark, matrix=tilt_m, verts=bm_dark.verts)
    bmesh.ops.transform(bm_cyan, matrix=tilt_m, verts=bm_cyan.verts)

    pivot_z = CRYSTAL_CENTER_Z + 0.03
    obj_g = new_mesh_obj(f"{name}_Gold", bm_gold, mats["gold"], location=(0.0, 0.0, pivot_z), smooth=False)
    obj_d = new_mesh_obj(f"{name}_Groove", bm_dark, mats["obsidian_dark"], location=(0.0, 0.0, pivot_z))
    obj_c = new_mesh_obj(f"{name}_Cyan", bm_cyan, mats["cyan"], location=(0.0, 0.0, pivot_z), smooth=True)

    bpy.ops.object.select_all(action="DESELECT")
    for o in (obj_g, obj_d, obj_c):
        o.select_set(True)
    bpy.context.view_layer.objects.active = obj_g
    bpy.ops.object.join()
    ring_obj = bpy.context.active_object
    ring_obj.name = name
    return ring_obj


# ---------------------------------------------------------------------------
# 5. Elongated 6-Sided Cyan-Turquoise Bipyramid Crystal
# ---------------------------------------------------------------------------

def build_crystal(mats):
    bm = bmesh.new()
    sides = 6
    radius = 0.228
    top_z = 0.42
    bot_z = -0.45

    v_top = bm.verts.new((0.0, 0.0, top_z))
    v_bot = bm.verts.new((0.0, 0.0, bot_z))
    mid_verts = []
    for i in range(sides):
        a = (2.0 * math.pi * i) / sides + math.pi / 6.0
        mid_verts.append(bm.verts.new((radius * math.cos(a), radius * math.sin(a), 0.0)))
    for i in range(sides):
        j = (i + 1) % sides
        bm.faces.new([v_top, mid_verts[i], mid_verts[j]])
        bm.faces.new([v_bot, mid_verts[j], mid_verts[i]])

    return new_mesh_obj(
        "AxiomHQ_Crystal",
        bm,
        mats["crystal"],
        location=(0.0, 0.0, CRYSTAL_CENTER_Z),
        smooth=False,
    )


# ---------------------------------------------------------------------------
# Cycles 2K/1K PBR Atlas Baker (packs real textures directly into the GLB!)
# ---------------------------------------------------------------------------

def bake_object_pbr(target_obj, mat_name, res, metallic_value):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = BAKE_SAMPLES
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 6
    scene.render.bake.use_clear = True

    bpy.ops.object.select_all(action="DESELECT")
    target_obj.select_set(True)
    bpy.context.view_layer.objects.active = target_obj

    uv_layers = target_obj.data.uv_layers
    while len(uv_layers) > 0:
        uv_layers.remove(uv_layers[0])
    uv_layers.new(name="UVMap")

    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.008, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode="OBJECT")

    img_alb = bpy.data.images.new(f"{mat_name}_Albedo", width=res, height=res, alpha=False)
    img_rgh = bpy.data.images.new(f"{mat_name}_Roughness", width=res, height=res, alpha=False)
    img_rgh.colorspace_settings.name = "Non-Color"
    img_nrm = bpy.data.images.new(f"{mat_name}_Normal", width=res, height=res, alpha=False)
    img_nrm.colorspace_settings.name = "Non-Color"

    def attach_target(img):
        nodes = []
        for mat in target_obj.data.materials:
            if not mat or not mat.use_nodes:
                continue
            nt = mat.node_tree
            node = nt.nodes.new("ShaderNodeTexImage")
            node.image = img
            for n in nt.nodes:
                n.select = False
            node.select = True
            nt.nodes.active = node
            nodes.append((nt, node))
        return nodes

    def remove_targets(nodes):
        for nt, node in nodes:
            nt.nodes.remove(node)

    print(f"[bake] {mat_name}: baking {res}x{res} Albedo (steel grain + AO + edge wear)...")
    t = attach_target(img_alb)
    scene.render.bake.use_pass_direct = False
    scene.render.bake.use_pass_indirect = False
    scene.render.bake.use_pass_color = True
    bpy.ops.object.bake(type="DIFFUSE")
    remove_targets(t)

    print(f"[bake] {mat_name}: baking {res}x{res} Roughness...")
    t = attach_target(img_rgh)
    bpy.ops.object.bake(type="ROUGHNESS")
    remove_targets(t)

    print(f"[bake] {mat_name}: baking {res}x{res} Normal...")
    t = attach_target(img_nrm)
    bpy.ops.object.bake(type="NORMAL", normal_space="TANGENT")
    remove_targets(t)

    baked_mat = bpy.data.materials.new(mat_name)
    baked_mat.use_nodes = True
    nt = baked_mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Metallic"].default_value = metallic_value

    n_alb = nt.nodes.new("ShaderNodeTexImage")
    n_alb.image = img_alb
    nt.links.new(n_alb.outputs["Color"], bsdf.inputs["Base Color"])

    n_rgh = nt.nodes.new("ShaderNodeTexImage")
    n_rgh.image = img_rgh
    nt.links.new(n_rgh.outputs["Color"], bsdf.inputs["Roughness"])

    n_nrm = nt.nodes.new("ShaderNodeTexImage")
    n_nrm.image = img_nrm
    nrm_map = nt.nodes.new("ShaderNodeNormalMap")
    nrm_map.inputs["Strength"].default_value = 1.0
    nt.links.new(n_nrm.outputs["Color"], nrm_map.inputs["Color"])
    nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

    img_alb.pack()
    img_rgh.pack()
    img_nrm.pack()

    target_obj.data.materials.clear()
    target_obj.data.materials.append(baked_mat)


# ---------------------------------------------------------------------------
# Normalization (preserving animated object pivots!)
# ---------------------------------------------------------------------------

def normalize_assembly(hull_obj, animated_objs):
    bpy.context.view_layer.update()

    all_objs = [hull_obj] + animated_objs
    min_x = min_y = min_z = 1e9
    max_x = max_y = max_z = -1e9

    for o in all_objs:
        for corner in o.bound_box:
            w = o.matrix_world @ Vector(corner)
            min_x = min(min_x, w.x)
            max_x = max(max_x, w.x)
            min_y = min(min_y, w.y)
            max_y = max(max_y, w.y)
            min_z = min(min_z, w.z)
            max_z = max(max_z, w.z)

    cx = 0.5 * (min_x + max_x)
    cy = 0.5 * (min_y + max_y)
    span_xy = max(max_x - min_x, max_y - min_y, 1e-4)
    scale = TARGET_SPAN_XY / span_xy

    for o in all_objs:
        o.location.x = (o.location.x - cx) * scale
        o.location.y = (o.location.y - cy) * scale
        o.location.z = (o.location.z - min_z) * scale
        o.scale = (o.scale.x * scale, o.scale.y * scale, o.scale.z * scale)

    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action="DESELECT")
    for o in all_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = hull_obj
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    final_h = (max_z - min_z) * scale
    print(f"[build_axiom_hq] Normalized scale={scale:.4f}, min_z={min_z:.4f}, height={final_h:.4f}, span_xy={TARGET_SPAN_XY:.3f}")
    return final_h


# ---------------------------------------------------------------------------
# Solo-Asset Studio Preview (Filmic High Contrast for vivid cyan!)
# ---------------------------------------------------------------------------

def render_preview(preview_path, crystal_obj, mats):
    bm_in = bmesh.new()
    sides = 6
    v_top = bm_in.verts.new((0.0, 0.0, 0.24))
    v_bot = bm_in.verts.new((0.0, 0.0, -0.23))
    mid = []
    for i in range(sides):
        a = (2.0 * math.pi * i) / sides + math.pi / 6.0
        r = 0.125
        mid.append(bm_in.verts.new((r * math.cos(a), r * math.sin(a), 0.0)))
    for i in range(sides):
        j = (i + 1) % sides
        bm_in.faces.new([v_top, mid[i], mid[j]])
        bm_in.faces.new([v_bot, mid[j], mid[i]])
    inner_obj = new_mesh_obj(
        "PreviewCrystalInner",
        bm_in,
        mats["crystal_inner"],
        location=crystal_obj.location.copy(),
        smooth=False,
    )

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 64
    scene.cycles.sample_clamp_indirect = 4.0
    try:
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        scene.cycles.use_denoising = False

    scene.render.resolution_x = 768
    scene.render.resolution_y = 768
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = preview_path

    # Filmic preserves rich electric cyan-turquoise saturation (no AgX milky washout!)
    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = 0.10

    world = bpy.data.worlds.new("PreviewWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputWorld")
    bg_cam = nt.nodes.new("ShaderNodeBackground")
    bg_cam.inputs["Color"].default_value = (0.0097, 0.0116, 0.0144, 1.0)
    bg_cam.inputs["Strength"].default_value = 1.0
    bg_env = nt.nodes.new("ShaderNodeBackground")
    bg_env.inputs["Color"].default_value = (0.14, 0.155, 0.175, 1.0)
    bg_env.inputs["Strength"].default_value = 1.65
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs["Fac"])
    nt.links.new(bg_env.outputs["Background"], mix.inputs[1])
    nt.links.new(bg_cam.outputs["Background"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out_n.inputs["Surface"])

    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_data.lens = 54.0
    cam_obj = bpy.data.objects.new("PreviewCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    cam_obj.location = (0.0, -3.65, 2.40)
    target = Vector((0.0, 0.0, 0.66))
    cam_obj.rotation_euler = (target - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj

    def add_area(name, loc, target_pt, energy, color, size):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.color = color
        ld.size = size
        lo = bpy.data.objects.new(name, ld)
        bpy.context.collection.objects.link(lo)
        lo.location = loc
        lo.rotation_euler = (target_pt - lo.location).to_track_quat("-Z", "Y").to_euler()

    add_area("KeyLight", (2.8, -2.5, 4.2), target, 180.0, (0.98, 0.95, 0.90), 3.0)
    add_area("RimLight", (-2.8, 2.6, 3.0), target, 115.0, (0.76, 0.92, 1.0), 2.5)
    add_area("WarmFill", (-2.4, -2.8, 2.0), target, 72.0, (1.0, 0.86, 0.64), 2.8)

    pd = bpy.data.lights.new("CrystalLight", type="POINT")
    pd.energy = 42.0
    pd.color = (0.06, 0.86, 1.0)
    pd.shadow_soft_size = 0.14
    po = bpy.data.objects.new("CrystalLight", pd)
    bpy.context.collection.objects.link(po)
    po.location = (0.0, 0.0, crystal_obj.location.z)

    pd2 = bpy.data.lights.new("DeckCyanBounce", type="POINT")
    pd2.energy = 16.0
    pd2.color = (0.04, 0.84, 1.0)
    pd2.shadow_soft_size = 0.24
    po2 = bpy.data.objects.new("DeckCyanBounce", pd2)
    bpy.context.collection.objects.link(po2)
    po2.location = (0.0, 0.0, 0.34)

    os.makedirs(os.path.dirname(preview_path), exist_ok=True)
    print(f"[build_axiom_hq] Rendering preview to {preview_path}...")
    bpy.ops.render.render(write_still=True)

    bpy.data.objects.remove(inner_obj, do_unlink=True)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    out_path, preview_path = parse_args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = create_materials()

    p_armor, p_gold = build_hex_plinth(mats)
    d_armor, d_gold, d_cyan = build_pedestal_rings(mats)
    py_armor, py_gold = build_curved_pylons(mats)

    armor_objs = p_armor + d_armor + py_armor
    gold_objs = p_gold + d_gold + py_gold

    # Join all armor/slate/teal meshes -> bake 2048x2048 PBR atlas
    bpy.ops.object.select_all(action="DESELECT")
    for o in armor_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = armor_objs[0]
    bpy.ops.object.join()
    armor_mesh = bpy.context.active_object
    armor_mesh.name = "AxiomHQ_Armor"

    # Join all static gold meshes -> bake 1024x1024 PBR atlas
    bpy.ops.object.select_all(action="DESELECT")
    for o in gold_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = gold_objs[0]
    bpy.ops.object.join()
    gold_mesh = bpy.context.active_object
    gold_mesh.name = "AxiomHQ_Gold"

    # Keep all animated parts in place so AO captures real contact shadows during bake
    gimbal_outer = build_gimbal_ring(
        "AxiomHQ_GimbalOuter",
        major_r=0.445,
        thickness_r=0.050,
        height_z=0.054,
        tilt_euler_deg=(14.0, 24.0, 0.0),
        mats=mats,
        num_nodes=6,
        node_offset_deg=-90.0,
    )
    gimbal_inner = build_gimbal_ring(
        "AxiomHQ_GimbalInner",
        major_r=0.392,
        thickness_r=0.048,
        height_z=0.050,
        tilt_euler_deg=(14.0, -24.0, 0.0),
        mats=mats,
        num_nodes=6,
        node_offset_deg=-30.0,
    )
    crystal = build_crystal(mats)

    # Bake real 2K Armor & 1K Gold PBR maps directly into GLB textures!
    bake_object_pbr(armor_mesh, "AxiomHQ_Armor_BakedPBR", 2048, 0.32)
    bake_object_pbr(gold_mesh, "AxiomHQ_Gold_BakedPBR", 1024, 0.70)

    # Join baked armor + baked gold + emissive deck cyan into AxiomHQ_Hull
    bpy.ops.object.select_all(action="DESELECT")
    for o in (armor_mesh, gold_mesh, d_cyan):
        o.select_set(True)
    bpy.context.view_layer.objects.active = armor_mesh
    bpy.ops.object.join()
    hull = bpy.context.active_object
    hull.name = "AxiomHQ_Hull"

    animated = [gimbal_outer, gimbal_inner, crystal]
    normalize_assembly(hull, animated)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_yup=True,
    )

    total_verts = sum(len(o.data.vertices) for o in [hull] + animated)
    total_polys = sum(len(o.data.polygons) for o in [hull] + animated)
    size_kb = os.path.getsize(out_path) / 1024.0
    print(
        f"[build_axiom_hq] Exported {out_path} "
        f"({total_verts} verts, {total_polys} polys, {size_kb:.1f} KB)"
    )

    if preview_path:
        render_preview(preview_path, crystal, mats)


if __name__ == "__main__":
    main()
