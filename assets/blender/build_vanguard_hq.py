"""Procedural hard-surface Blender 5.2 builder + 2K weathered PBR Cycles baker
for the Vanguard HQ — Ares Lander.

Features:
- Concept-matched octagonal Ares Lander with dense mechanical greebles
  (recessed panel seams, radiator louver grilles, corner lugs, bulkhead ribs,
   alternating black/yellow hazard ramp stripes, twin leg braces, bridge visors).
- Real 2K PBR weathering (`struct_steel`, `plateau_plate`, `ramp_grate`) box-projected
  with Cycles Ambient Occlusion crevice grime, noise breakup, and chipped edge wear.
- Clean 2048x2048 baked albedo, roughness, and normal maps embedded into the GLB.
- Crisp separate emissive/glass materials (`HangarGlow`, `CyanBeacon`, `CockpitGlass`).

Run:
  "C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" \
      --background --python assets/blender/build_vanguard_hq.py
"""

import math
import os
import bpy
import bmesh
from mathutils import Vector, Euler

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TEX_DIR = os.path.join(ROOT_DIR, "web-client", "public", "assets", "textures", "sector09")
OUT_PATH = os.path.join(ROOT_DIR, "assets", "models", "vanguard_hq_ares_lander.glb")
BAKE_RES = 2048
BAKE_SAMPLES = 16


# ---------------------------------------------------------------------------
# Procedural Weathered PBR Materials (box-projected 2K scans + AO + edge wear)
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
    tex_scale=3.2,
    metallic=0.25,
    rough_bias=0.0,
    rough_mult=1.0,
    grime_strength=0.62,
    edge_wear=0.30,
    bump_strength=0.28,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = metallic
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Object-space box projection (seamless across beveled hard-surface parts)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (tex_scale, tex_scale, tex_scale)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    # Albedo grain texture tinted by faction paint color
    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = load_img(f"{tex_prefix}_albedo.png", "sRGB")
    tex_alb.projection = "BOX"
    tex_alb.projection_blend = 0.25
    nt.links.new(mp.outputs["Vector"], tex_alb.inputs["Vector"])

    # Desaturate grain slightly so paint color stays faithful
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = 0.28
    hsv.inputs["Value"].default_value = 1.18
    nt.links.new(tex_alb.outputs["Color"], hsv.inputs["Color"])

    # Large-scale weathering blotch noise
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 9.0
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

    # Paint tint * subtle grain
    tint = nt.nodes.new("ShaderNodeMix")
    tint.data_type = "RGBA"
    tint.blend_type = "MULTIPLY"
    tint.inputs["Factor"].default_value = 0.55
    tint.inputs[6].default_value = (*base_color, 1.0)
    nt.links.new(hsv.outputs["Color"], tint.inputs[7])

    # Cycles AO crevice grime (dark soot/oil in seams and corners)
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.18
    ao_ramp = nt.nodes.new("ShaderNodeValToRGB")
    ao_ramp.color_ramp.elements[0].position = 0.18
    ao_ramp.color_ramp.elements[0].color = (0.14, 0.14, 0.16, 1.0)
    ao_ramp.color_ramp.elements[1].position = 0.88
    ao_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(ao.outputs["AO"], ao_ramp.inputs["Fac"])

    grime_mix = nt.nodes.new("ShaderNodeMix")
    grime_mix.data_type = "RGBA"
    grime_mix.blend_type = "MULTIPLY"
    grime_mix.inputs["Factor"].default_value = grime_strength
    nt.links.new(tint.outputs[2], grime_mix.inputs[6])
    nt.links.new(ao_ramp.outputs["Color"], grime_mix.inputs[7])

    # Subtle noise blotch dirt
    dirt_ramp = nt.nodes.new("ShaderNodeValToRGB")
    dirt_ramp.color_ramp.elements[0].position = 0.35
    dirt_ramp.color_ramp.elements[0].color = (0.68, 0.63, 0.56, 1.0)
    dirt_ramp.color_ramp.elements[1].position = 0.72
    dirt_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(noise.outputs["Fac"], dirt_ramp.inputs["Fac"])

    dirt_mix = nt.nodes.new("ShaderNodeMix")
    dirt_mix.data_type = "RGBA"
    dirt_mix.blend_type = "MULTIPLY"
    dirt_mix.inputs["Factor"].default_value = 0.42
    nt.links.new(grime_mix.outputs[2], dirt_mix.inputs[6])
    nt.links.new(dirt_ramp.outputs["Color"], dirt_mix.inputs[7])

    # Edge wear (chipped bare steel along sharp panel corners)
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
    wear_mix.inputs[7].default_value = (0.62, 0.65, 0.68, 1.0)
    nt.links.new(wear_mix.outputs[2], bsdf.inputs["Base Color"])

    # Roughness from real PBR scan + noise variation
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

    # Bump from real albedo luminance (gives crisp micro-pitting/brushed steel)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.015
    nt.links.new(tex_alb.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def make_emissive_mat(name, base_color, emission, emission_strength, metallic=0.0, roughness=0.2):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
    bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def create_materials():
    return {
        "white": make_weathered_mat(
            "ArmorWhite", (0.76, 0.78, 0.80), "plateau_plate",
            tex_scale=2.2, metallic=0.16, rough_bias=0.05, rough_mult=0.78,
            grime_strength=0.70, edge_wear=0.38, bump_strength=0.30,
        ),
        "white_dirty": make_weathered_mat(
            "ArmorWhiteAlt", (0.58, 0.61, 0.64), "plateau_plate",
            tex_scale=2.6, metallic=0.22, rough_bias=0.08, rough_mult=0.82,
            grime_strength=0.76, edge_wear=0.36, bump_strength=0.34,
        ),
        "blue": make_weathered_mat(
            "ArmorBlue", (0.20, 0.34, 0.49), "struct_steel",
            tex_scale=2.6, metallic=0.34, rough_bias=0.02, rough_mult=0.78,
            grime_strength=0.74, edge_wear=0.42, bump_strength=0.30,
        ),
        "dark": make_weathered_mat(
            "SteelDark", (0.14, 0.16, 0.19), "struct_steel",
            tex_scale=3.2, metallic=0.78, rough_bias=-0.04, rough_mult=0.75,
            grime_strength=0.65, edge_wear=0.40, bump_strength=0.32,
        ),
        "mid": make_weathered_mat(
            "SteelMid", (0.34, 0.37, 0.40), "ramp_grate",
            tex_scale=3.4, metallic=0.70, rough_bias=0.0, rough_mult=0.78,
            grime_strength=0.72, edge_wear=0.38, bump_strength=0.40,
        ),
        "chrome": make_weathered_mat(
            "ChromePiston", (0.76, 0.80, 0.84), "struct_steel",
            tex_scale=4.0, metallic=0.95, rough_bias=-0.12, rough_mult=0.35,
            grime_strength=0.25, edge_wear=0.10, bump_strength=0.08,
        ),
        "copper": make_weathered_mat(
            "ThrusterCopper", (0.42, 0.30, 0.22), "struct_steel",
            tex_scale=3.6, metallic=0.84, rough_bias=-0.02, rough_mult=0.65,
            grime_strength=0.68, edge_wear=0.35, bump_strength=0.28,
        ),
        "hazard": make_weathered_mat(
            "HazardYellow", (0.86, 0.62, 0.10), "plateau_plate",
            tex_scale=3.0, metallic=0.12, rough_bias=0.04, rough_mult=0.80,
            grime_strength=0.66, edge_wear=0.32, bump_strength=0.24,
        ),
        # Separate emissive / reflective materials (NOT baked into hull atlas)
        "glass": make_emissive_mat(
            "CockpitGlass", (0.05, 0.07, 0.10), (0.95, 0.60, 0.22), 0.55,
            metallic=0.92, roughness=0.07,
        ),
        "hangar_glow": make_emissive_mat(
            "HangarGlow", (1.0, 0.78, 0.38), (1.0, 0.68, 0.24), 5.6,
            metallic=0.0, roughness=0.18,
        ),
        "cyan": make_emissive_mat(
            "CyanBeacon", (0.28, 0.92, 1.0), (0.20, 0.88, 1.0), 4.8,
            metallic=0.0, roughness=0.15,
        ),
    }


EMISSIVE_NAMES = {"CockpitGlass", "HangarGlow", "CyanBeacon"}


# ---------------------------------------------------------------------------
# Geometry Helpers
# ---------------------------------------------------------------------------

def finish_obj(bm, name, mat, bevel_width=0.0, bevel_segments=1):
    if bevel_width > 0.0:
        edges = [e for e in bm.edges if e.is_manifold]
        if edges:
            try:
                bmesh.ops.bevel(
                    bm,
                    geom=edges,
                    offset=bevel_width,
                    segments=bevel_segments,
                    profile=0.5,
                    affect="EDGES",
                    clamp_overlap=True,
                )
            except Exception:
                pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


def add_box(name, size, loc, mat, rot=(0.0, 0.0, 0.0), bevel=0.008):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    bmesh.ops.rotate(bm, cent=Vector((0, 0, 0)), matrix=Euler(rot).to_matrix(), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector(loc), verts=bm.verts)
    return finish_obj(bm, name, mat, bevel_width=bevel, bevel_segments=1)


def add_cyl(name, radius, depth, loc, mat, segs=20, rot=(0.0, 0.0, 0.0), r2=None, bevel=0.0):
    bm = bmesh.new()
    rad2 = radius if r2 is None else r2
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius, radius2=rad2, depth=depth,
    )
    bmesh.ops.rotate(bm, cent=Vector((0, 0, 0)), matrix=Euler(rot).to_matrix(), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector(loc), verts=bm.verts)
    return finish_obj(bm, name, mat, bevel_width=bevel, bevel_segments=1)


def add_oct_frustum(name, r_bot, r_top, z0, z1, mat, bevel=0.014, yaw_deg=22.5):
    bm = bmesh.new()
    bot_v = []
    top_v = []
    for i in range(8):
        ang = math.radians(yaw_deg + i * 45.0)
        ca, sa = math.cos(ang), math.sin(ang)
        bot_v.append(bm.verts.new((r_bot * ca, r_bot * sa, z0)))
        top_v.append(bm.verts.new((r_top * ca, r_top * sa, z1)))
    bm.faces.new(list(reversed(bot_v)))
    bm.faces.new(top_v)
    for i in range(8):
        ni = (i + 1) % 8
        bm.faces.new([bot_v[i], bot_v[ni], top_v[ni], top_v[i]])
    return finish_obj(bm, name, mat, bevel_width=bevel, bevel_segments=2)


# ---------------------------------------------------------------------------
# Sub-Assemblies (Dense Hard-Surface Greebles)
# ---------------------------------------------------------------------------

def build_hull(m):
    add_oct_frustum("Hull_Core", 0.72, 0.70, 0.19, 0.56, m["dark"], bevel=0.01)
    add_oct_frustum("Hull_LowerBelt", 0.74, 0.78, 0.21, 0.31, m["blue"], bevel=0.014)
    add_oct_frustum("Hull_MainBand", 0.78, 0.77, 0.30, 0.50, m["blue"], bevel=0.014)
    add_oct_frustum("Hull_SlopeDeck", 0.77, 0.60, 0.49, 0.61, m["white"], bevel=0.016)
    add_oct_frustum("Hull_TopDeck", 0.59, 0.56, 0.60, 0.635, m["dark"], bevel=0.01)
    add_oct_frustum("Hull_TopDeckTrim", 0.54, 0.52, 0.625, 0.65, m["white_dirty"], bevel=0.008)

    # Raised beveled white armor plates, recessed dark frames & corner bolt lugs
    for i in range(8):
        ang_deg = i * 45.0
        if i == 0:
            continue
        rad = math.radians(ang_deg)
        nx, ny = math.cos(rad), math.sin(rad)
        tx, ty = -ny, nx
        w = 0.40 if (i % 2 == 0) else 0.34
        # Recessed dark backing frame
        add_box(f"Hull_BackFrame_{i}", (0.045, w + 0.04, 0.21), (nx * 0.725, ny * 0.725, 0.40),
                m["dark"], rot=(0.0, 0.0, rad), bevel=0.005)
        # Main vertical armor plate
        add_box(f"Hull_Plate_{i}", (0.058, w, 0.175), (nx * 0.744, ny * 0.744, 0.40),
                m["white"], rot=(0.0, 0.0, rad), bevel=0.010)
        # Center seam groove rib
        add_box(f"Hull_Seam_{i}", (0.064, 0.018, 0.14), (nx * 0.748, ny * 0.748, 0.40),
                m["dark"], rot=(0.0, 0.0, rad), bevel=0.002)
        # Corner bolt lugs
        for sy in (-1, 1):
            for sz in (-1, 1):
                lx = nx * 0.768 + tx * sy * (w * 0.38)
                ly = ny * 0.768 + ty * sy * (w * 0.38)
                add_box(f"Hull_Lug_{i}_{sy}_{sz}", (0.022, 0.028, 0.022), (lx, ly, 0.40 + sz * 0.062),
                        m["mid"], rot=(0.0, 0.0, rad), bevel=0.003)

        # Sloped upper armor plate + dark vent grille louver bars
        add_box(f"Hull_SlopePlate_{i}", (0.24, w * 0.88, 0.042), (nx * 0.63, ny * 0.63, 0.555),
                m["white"], rot=(0.0, math.radians(34.0), rad), bevel=0.008)
        if i in (2, 4, 6):
            for lv in range(3):
                off = (lv - 1) * 0.042
                add_box(f"Hull_Louver_{i}_{lv}", (0.026, w * 0.52, 0.016),
                        (nx * (0.61 + off * 0.8), ny * (0.61 + off * 0.8), 0.578 - off * 0.55),
                        m["dark"], rot=(0.0, math.radians(34.0), rad), bevel=0.002)

        # Lower skirt plate + trim rib
        add_box(f"Hull_Skirt_{i}", (0.05, w * 0.92, 0.07), (nx * 0.72, ny * 0.72, 0.25),
                m["white_dirty"], rot=(0.0, 0.0, rad), bevel=0.006)

    # Top deck radiator grilles flanking bridge
    for s in (-1, 1):
        add_box(f"Deck_GrilleBase_{s}", (0.22, 0.14, 0.018), (-0.02, s * 0.41, 0.652), m["dark"], bevel=0.003)
        for k in range(5):
            add_box(f"Deck_GrilleBar_{s}_{k}", (0.016, 0.125, 0.016), (-0.10 + k * 0.04, s * 0.41, 0.664),
                    m["mid"], bevel=0.002)

    # Underside 8 retro-thruster bells
    for i in range(8):
        ang = math.radians(22.5 + i * 45.0)
        tx, ty = math.cos(ang) * 0.54, math.sin(ang) * 0.54
        add_cyl(f"Thruster_Bell_{i}", 0.075, 0.11, (tx, ty, 0.16), m["copper"], segs=16, r2=0.048)
        add_cyl(f"Thruster_Rim_{i}", 0.078, 0.018, (tx, ty, 0.108), m["dark"], segs=16)


def build_hangar_and_ramp(m):
    add_box("Hangar_Header", (0.15, 0.54, 0.115), (0.71, 0.0, 0.50), m["white"], bevel=0.01)
    add_box("Hangar_FrameL", (0.165, 0.095, 0.34), (0.71, 0.245, 0.35), m["blue"], bevel=0.009)
    add_box("Hangar_FrameR", (0.165, 0.095, 0.34), (0.71, -0.245, 0.35), m["blue"], bevel=0.009)
    # Bulkhead ribs inside doorway frame
    for rz in (0.26, 0.33, 0.40):
        for sy in (-1, 1):
            add_box(f"Hangar_Rib_{rz:.2f}_{sy}", (0.08, 0.03, 0.018), (0.70, sy * 0.185, rz), m["mid"], bevel=0.002)

    add_box("Hangar_Floor", (0.42, 0.40, 0.03), (0.58, 0.0, 0.20), m["mid"], bevel=0.004)
    add_box("Hangar_BackWall", (0.04, 0.40, 0.28), (0.40, 0.0, 0.33), m["dark"], bevel=0.004)
    add_box("Hangar_SideL", (0.36, 0.035, 0.27), (0.58, 0.195, 0.33), m["dark"], bevel=0.004)
    add_box("Hangar_SideR", (0.36, 0.035, 0.27), (0.58, -0.195, 0.33), m["dark"], bevel=0.004)
    add_box("Hangar_GlowTop", (0.28, 0.30, 0.02), (0.56, 0.0, 0.435), m["hangar_glow"], bevel=0.002)
    add_box("Hangar_GlowL", (0.24, 0.018, 0.05), (0.57, 0.172, 0.29), m["hangar_glow"], bevel=0.002)
    add_box("Hangar_GlowR", (0.24, 0.018, 0.05), (0.57, -0.172, 0.29), m["hangar_glow"], bevel=0.002)
    add_box("Hangar_CyanStrip", (0.02, 0.22, 0.016), (0.788, 0.0, 0.46), m["cyan"], bevel=0.002)

    ramp_len = 0.47
    ramp_pitch = math.atan2(0.18, 0.42)
    add_box("Ramp_Deck", (ramp_len, 0.39, 0.036), (0.95, 0.0, 0.105), m["mid"],
            rot=(0.0, ramp_pitch, 0.0), bevel=0.006)
    for k in range(6):
        t = (k + 0.5) / 6.0
        rx = 0.75 + t * 0.40
        rz = 0.20 - t * 0.175
        add_box(f"Ramp_Rib_{k}", (0.024, 0.33, 0.016), (rx, 0.0, rz + 0.016), m["dark"],
                rot=(0.0, ramp_pitch, 0.0), bevel=0.003)
        # Alternating black/yellow hazard blocks on both ramp rails
        hm = m["hazard"] if (k % 2 == 0) else m["dark"]
        for s in (-1, 1):
            add_box(f"Ramp_Haz_{s}_{k}", (0.068, 0.042, 0.046), (rx, s * 0.186, rz + 0.004), hm,
                    rot=(0.0, ramp_pitch, 0.0), bevel=0.003)

    for s in (-1, 1):
        add_cyl(f"Ramp_Strut_{s}", 0.012, 0.29, (0.86, s * 0.195, 0.26), m["chrome"],
                segs=10, rot=(0.0, math.radians(-38.0), 0.0))
        y = s * 0.15
        add_box(f"Crane_Mount_{s}", (0.12, 0.075, 0.10), (0.76, y, 0.51), m["dark"], bevel=0.006)
        add_box(f"Crane_Boom_{s}", (0.35, 0.048, 0.048), (0.915, y, 0.50), m["mid"], bevel=0.006)
        add_box(f"Crane_TopRib_{s}", (0.31, 0.026, 0.022), (0.905, y, 0.532), m["white"], bevel=0.004)
        for tr in (0.82, 0.90, 0.98):
            add_box(f"Crane_Truss_{s}_{tr:.2f}", (0.018, 0.056, 0.062), (tr, y, 0.505), m["dark"], bevel=0.002)
        add_cyl(f"Crane_Cable_{s}", 0.006, 0.12, (1.04, y, 0.43), m["dark"], segs=8)
        add_box(f"Crane_HookBlock_{s}", (0.042, 0.036, 0.044), (1.04, y, 0.365), m["hazard"], bevel=0.004)


def build_landing_legs(m):
    for i, deg in enumerate((45.0, 135.0, 225.0, 315.0)):
        rad = math.radians(deg)
        ux, uy = math.cos(rad), math.sin(rad)
        rot_z = (0.0, 0.0, rad)

        add_cyl(f"Leg_Hip_{i}", 0.095, 0.17, (ux * 0.72, uy * 0.72, 0.39), m["dark"],
                segs=16, rot=(math.pi * 0.5, 0.0, rad))
        add_box(f"Leg_Shroud_{i}", (0.185, 0.185, 0.22), (ux * 0.80, uy * 0.80, 0.36), m["blue"],
                rot=(0.0, math.radians(16.0), rad), bevel=0.012)
        add_box(f"Leg_ShroudCap_{i}", (0.145, 0.145, 0.07), (ux * 0.78, uy * 0.78, 0.475), m["white"],
                rot=(0.0, math.radians(16.0), rad), bevel=0.008)
        # Clevis ribs & bolts on hip armor
        add_box(f"Leg_HipRib_{i}", (0.20, 0.04, 0.14), (ux * 0.81, uy * 0.81, 0.36), m["dark"],
                rot=(0.0, math.radians(16.0), rad), bevel=0.004)
        add_box(f"Leg_Beacon_{i}", (0.025, 0.09, 0.022), (ux * 0.892, uy * 0.892, 0.40), m["cyan"],
                rot=rot_z, bevel=0.002)

        add_cyl(f"Leg_Upper_{i}", 0.056, 0.22, (ux * 0.88, uy * 0.88, 0.28), m["mid"],
                segs=14, rot=(0.0, math.radians(-22.0), rad))
        add_cyl(f"Leg_Collar_{i}", 0.068, 0.036, (ux * 0.905, uy * 0.905, 0.215), m["dark"],
                segs=14, rot=(0.0, math.radians(-22.0), rad))
        add_cyl(f"Leg_Piston_{i}", 0.036, 0.22, (ux * 0.94, uy * 0.94, 0.15), m["chrome"],
                segs=14, rot=(0.0, math.radians(-22.0), rad))
        add_cyl(f"Leg_Brace_{i}", 0.022, 0.34, (ux * 0.80, uy * 0.80, 0.18), m["dark"],
                segs=10, rot=(0.0, math.radians(48.0), rad))

        fx, fy = ux * 0.98, uy * 0.98
        add_cyl(f"Leg_Ankle_{i}", 0.068, 0.06, (fx, fy, 0.08), m["dark"], segs=12)
        add_box(f"Leg_FootBase_{i}", (0.29, 0.29, 0.042), (fx, fy, 0.021), m["mid"], rot=rot_z, bevel=0.008)
        add_box(f"Leg_FootTop_{i}", (0.185, 0.185, 0.046), (fx, fy, 0.058), m["dark"], rot=rot_z, bevel=0.007)
        for toe in (-1, 1):
            ang_toe = rad + toe * 0.42
            tx, ty = fx + math.cos(ang_toe) * 0.135, fy + math.sin(ang_toe) * 0.135
            add_box(f"Leg_Toe_{i}_{toe}", (0.115, 0.072, 0.032), (tx, ty, 0.016), m["white_dirty"],
                    rot=(0.0, 0.0, ang_toe), bevel=0.005)


def build_side_pods(m):
    for s in (-1, 1):
        sy = s * 0.72
        add_cyl(f"Side_Tank_{s}", 0.072, 0.32, (-0.08, s * 0.62, 0.56), m["white"],
                segs=18, rot=(0.0, math.pi * 0.5, 0.0), bevel=0.006)
        for band in (-0.11, 0.0, 0.11):
            add_cyl(f"Side_TankBand_{s}_{band:.2f}", 0.079, 0.026, (-0.08 + band, s * 0.62, 0.56),
                    m["dark"], segs=18, rot=(0.0, math.pi * 0.5, 0.0))
        add_box(f"Side_Cargo_{s}", (0.28, 0.13, 0.16), (-0.06, sy + s * 0.04, 0.36), m["white_dirty"], bevel=0.01)
        add_box(f"Side_CargoStrap_{s}", (0.04, 0.142, 0.172), (-0.06, sy + s * 0.04, 0.36), m["dark"], bevel=0.004)
        add_box(f"Side_CargoLatch_{s}", (0.20, 0.018, 0.032), (-0.06, sy + s * 0.11, 0.36), m["mid"], bevel=0.003)
        add_cyl(f"Side_CapCan_{s}", 0.06, 0.14, (0.11, sy + s * 0.04, 0.36), m["white"], segs=16, bevel=0.005)
        add_cyl(f"Side_CapTop_{s}", 0.064, 0.022, (0.11, sy + s * 0.04, 0.425), m["dark"], segs=16)


def build_bridge_and_comms(m):
    add_oct_frustum("Bridge_Base", 0.34, 0.31, 0.62, 0.72, m["dark"], bevel=0.009)
    add_oct_frustum("Bridge_Body", 0.30, 0.25, 0.71, 0.85, m["white"], bevel=0.012)
    add_oct_frustum("Bridge_Roof", 0.24, 0.19, 0.84, 0.89, m["white_dirty"], bevel=0.01)
    add_box("Bridge_RoofHatch", (0.14, 0.14, 0.032), (-0.02, 0.0, 0.896), m["mid"], bevel=0.005)
    add_box("Bridge_HVAC", (0.11, 0.16, 0.055), (-0.16, 0.0, 0.875), m["dark"], bevel=0.005)

    for i, deg in enumerate((-45.0, 0.0, 45.0)):
        rad = math.radians(deg)
        nx, ny = math.cos(rad), math.sin(rad)
        # Armored eyebrow visor above window
        add_box(f"Bridge_Visor_{i}", (0.048, 0.18, 0.020), (nx * 0.268, ny * 0.268, 0.822), m["blue"],
                rot=(0.0, math.radians(-12.0), rad), bevel=0.003)
        add_box(f"Bridge_Window_{i}", (0.032, 0.16, 0.072), (nx * 0.258, ny * 0.258, 0.785), m["glass"],
                rot=(0.0, math.radians(-18.0), rad), bevel=0.003)
        add_box(f"Bridge_Mullion_{i}", (0.038, 0.018, 0.082), (nx * 0.262, ny * 0.262, 0.785), m["dark"],
                rot=(0.0, math.radians(-18.0), rad), bevel=0.002)

    add_cyl("Sensor_Pedestal", 0.042, 0.09, (0.04, 0.33, 0.67), m["dark"], segs=12)
    add_box("Sensor_Head", (0.095, 0.085, 0.072), (0.06, 0.33, 0.73), m["mid"], bevel=0.007)
    add_cyl("Sensor_Lens", 0.022, 0.028, (0.11, 0.33, 0.73), m["cyan"], segs=14, rot=(0.0, math.pi * 0.5, 0.0))

    add_cyl("Radar_Base", 0.048, 0.06, (-0.06, 0.11, 0.915), m["dark"], segs=14)
    add_cyl("Radar_Mast", 0.022, 0.08, (-0.06, 0.11, 0.97), m["copper"], segs=12)
    add_box("Radar_Array", (0.028, 0.22, 0.11), (-0.06, 0.11, 1.03), m["copper"],
            rot=(0.0, math.radians(-10.0), math.radians(-28.0)), bevel=0.004)
    add_box("Radar_Frame", (0.018, 0.24, 0.018), (-0.06, 0.11, 1.085), m["dark"],
            rot=(0.0, 0.0, math.radians(-28.0)), bevel=0.002)

    add_cyl("Dish_Base", 0.036, 0.05, (-0.09, -0.34, 0.655), m["dark"], segs=12)
    add_cyl("Dish_Arm", 0.018, 0.12, (-0.09, -0.34, 0.72), m["mid"], segs=10, rot=(0.0, math.radians(-22.0), 0.0))
    add_cyl("Dish_Bowl", 0.105, 0.026, (-0.06, -0.34, 0.785), m["white"], segs=20, r2=0.035,
            rot=(0.0, math.radians(52.0), math.radians(24.0)))
    add_cyl("Dish_Feed", 0.01, 0.08, (-0.01, -0.32, 0.82), m["dark"], segs=8,
            rot=(0.0, math.radians(52.0), math.radians(24.0)))

    for idx, (ax, ay, az, h) in enumerate([
        (-0.18, 0.14, 0.89, 0.26),
        (-0.20, 0.06, 0.89, 0.20),
        (-0.18, -0.14, 0.89, 0.28),
        (-0.14, -0.20, 0.89, 0.18),
    ]):
        add_cyl(f"Antenna_{idx}", 0.008, h, (ax, ay, az + h * 0.5), m["mid"], segs=8)
        add_cyl(f"Antenna_Tip_{idx}", 0.014, 0.02, (ax, ay, az + h), m["dark"], segs=8)


# ---------------------------------------------------------------------------
# Cycles 2K PBR Baking (Albedo + AO + Edge Wear, Roughness, Normal)
# ---------------------------------------------------------------------------

def bake_hull_pbr(hull_obj):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = BAKE_SAMPLES
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 8
    scene.render.bake.use_clear = True

    bpy.ops.object.select_all(action="DESELECT")
    hull_obj.select_set(True)
    bpy.context.view_layer.objects.active = hull_obj

    # Clean non-overlapping Smart UV atlas across the joined hull
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60.0), island_margin=0.006, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode="OBJECT")

    img_alb = bpy.data.images.new("ares_baked_albedo", width=BAKE_RES, height=BAKE_RES, alpha=False)
    img_alb.colorspace_settings.name = "sRGB"
    img_rgh = bpy.data.images.new("ares_baked_roughness", width=BAKE_RES, height=BAKE_RES, alpha=False)
    img_rgh.colorspace_settings.name = "Non-Color"
    img_nrm = bpy.data.images.new("ares_baked_normal", width=BAKE_RES, height=BAKE_RES, alpha=False)
    img_nrm.colorspace_settings.name = "Non-Color"

    def attach_target(img):
        nodes = []
        for mat in hull_obj.data.materials:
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

    print(f"[bake] Baking {BAKE_RES}x{BAKE_RES} Albedo (with Cycles AO + edge wear + 2K grain)...")
    t = attach_target(img_alb)
    scene.render.bake.use_pass_direct = False
    scene.render.bake.use_pass_indirect = False
    scene.render.bake.use_pass_color = True
    bpy.ops.object.bake(type="DIFFUSE")
    remove_targets(t)

    print(f"[bake] Baking {BAKE_RES}x{BAKE_RES} Roughness...")
    t = attach_target(img_rgh)
    bpy.ops.object.bake(type="ROUGHNESS")
    remove_targets(t)

    print(f"[bake] Baking {BAKE_RES}x{BAKE_RES} Normal...")
    t = attach_target(img_nrm)
    bpy.ops.object.bake(type="NORMAL", normal_space="TANGENT")
    remove_targets(t)

    # Replace multi-node shader stack with one crisp glTF-friendly Principled BSDF
    baked_mat = bpy.data.materials.new("AresLander_BakedPBR")
    baked_mat.use_nodes = True
    nt = baked_mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Metallic"].default_value = 0.42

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

    hull_obj.data.materials.clear()
    hull_obj.data.materials.append(baked_mat)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = create_materials()

    build_hull(mats)
    build_hangar_and_ramp(mats)
    build_landing_legs(mats)
    build_side_pods(mats)
    build_bridge_and_comms(mats)

    hull_objs = []
    emissive_objs = []
    for obj in list(bpy.data.objects):
        if obj.type != "MESH":
            continue
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new("EdgeSplit_Sharp", type="EDGE_SPLIT")
        mod.use_edge_angle = True
        mod.split_angle = math.radians(35.0)
        bpy.ops.object.modifier_apply(modifier=mod.name)

        mat_name = obj.data.materials[0].name if obj.data.materials else ""
        if mat_name in EMISSIVE_NAMES:
            emissive_objs.append(obj)
        else:
            hull_objs.append(obj)

    # Join all weathered hull meshes and bake 2K PBR atlas
    bpy.ops.object.select_all(action="DESELECT")
    for o in hull_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = hull_objs[0]
    bpy.ops.object.join()
    hull = bpy.context.active_object
    hull.name = "AresLander_Hull"

    bake_hull_pbr(hull)

    # Join emissive/glass parts back together with hull
    bpy.ops.object.select_all(action="DESELECT")
    hull.select_set(True)
    for o in emissive_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = hull
    bpy.ops.object.join()
    hq = bpy.context.active_object
    hq.name = "vanguard_hq_ares_lander"

    # Ground tightly at Z=0 and center X/Y
    bbox = [hq.matrix_world @ Vector(corner) for corner in hq.bound_box]
    min_x = min(v.x for v in bbox)
    max_x = max(v.x for v in bbox)
    min_y = min(v.y for v in bbox)
    max_y = max(v.y for v in bbox)
    min_z = min(v.z for v in bbox)
    hq.location.x -= (min_x + max_x) * 0.5
    hq.location.y -= (min_y + max_y) * 0.5
    hq.location.z -= min_z
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=OUT_PATH,
        export_format="GLB",
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_yup=True,
    )
    print(
        f"[build_vanguard_hq] Exported {OUT_PATH} "
        f"({len(hq.data.vertices)} verts, {len(hq.data.polygons)} polys)"
    )


if __name__ == "__main__":
    main()
