#!/usr/bin/env python3
"""
Procedural Blender 4.2.3 builder for StarSim unit: Vanguard Vulcan (heavy quadruped siege artillery walker).
v8 (9.5/10 polish pass):
  - Chunkier, taller faceted carapace hull (~22% taller upper deck, steeper faceted front glacis,
    thicker bolted side fenders/skirts, deeper recessed dark cheek grilles/vents, crisp panel bevels & edge wear).
  - Brighter weathered steel-grey siege cannon, trunnion yoke, machined breech housing with cooling slots,
    bolt flanges, twin upper/lower recoil cylinders, ribbed rear power drum with copper busbars,
    vertical copper coil tower, and prominent curved copper conduits.
  - Chunkier armored leg housings (beefy white/blue knee caps, recessed hydraulic femur & shin pistons,
    articulated shin armor with double-chevron + blue band, and heavy 4-toed claw feet).
  - Native 2K Cycles AO bake, 15 rig nodes, Idle/Walk/Attack animations, grounded Y-min == 0, +X forward.
"""

import os
import sys
import math
import argparse
import bpy
import bmesh
from mathutils import Vector, Matrix
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
parser = argparse.ArgumentParser()
parser.add_argument("--out", required=True, help="Output .glb path")
parser.add_argument("--tex-dir", required=True, help="Directory for generated/baked textures")
parser.add_argument("--fast", action="store_true", help="Skip Cycles AO bake for fast geometry iteration")
parser.add_argument("--ao-samples", type=int, default=48, help="Cycles AO bake samples")
args = parser.parse_args(argv)

os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
os.makedirs(args.tex_dir, exist_ok=True)


# ---------------------------------------------------------------------------
# Procedural Weathered PBR Texture Generation (PIL + numpy)
# ---------------------------------------------------------------------------
def make_noise(h, w, seed=42, scales=(64, 16, 4), weights=(0.5, 0.32, 0.18)):
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    for sc, wt in zip(scales, weights):
        gh, gw = max(2, h // sc), max(2, w // sc)
        grid = rng.random((gh, gw), dtype=np.float32)
        im = Image.fromarray((grid * 255).astype(np.uint8), mode="L").resize((w, h), Image.BICUBIC)
        acc += (np.array(im, dtype=np.float32) / 255.0) * wt
    acc = (acc - acc.min()) / max(acc.max() - acc.min(), 1e-5)
    return acc


def generate_textures(tex_dir):
    paths = {}

    # 1. Weathered Chalk-White Ceramic Armor (1024x1024) — crisp panel seams, subtle rivets, grime & corner wear
    S = 1024
    n_macro = make_noise(S, S, seed=101, scales=(128, 48, 16), weights=(0.45, 0.35, 0.20))
    n_micro = make_noise(S, S, seed=202, scales=(16, 6, 2), weights=(0.4, 0.35, 0.25))
    n_rust  = make_noise(S, S, seed=303, scales=(64, 24, 8), weights=(0.5, 0.3, 0.2))
    base = np.zeros((S, S, 3), dtype=np.float32)
    chips = (n_micro > 0.77).astype(np.float32)
    grime = np.clip((n_macro - 0.30) * 1.45, 0.0, 1.0)
    warm_dirt = np.clip((n_rust - 0.50) * 1.85, 0.0, 1.0)

    base[:, :, 0] = 198 - 38 * grime - 54 * chips - 15 * warm_dirt
    base[:, :, 1] = 197 - 39 * grime - 54 * chips - 21 * warm_dirt
    base[:, :, 2] = 189 - 40 * grime - 50 * chips - 29 * warm_dirt

    im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), mode="RGB")
    dr = ImageDraw.Draw(im)
    for p in (256, 512, 768):
        # Crisp recessed seam + subtle worn highlight beside seam
        dr.line([(0, p), (S, p)], fill=(54, 56, 54), width=4)
        dr.line([(0, p + 3), (S, p + 3)], fill=(224, 223, 216), width=2)
        dr.line([(p, 0), (p, S)], fill=(54, 56, 54), width=4)
        dr.line([(p + 3, 0), (p + 3, S)], fill=(224, 223, 216), width=2)
        for r in range(32, S, 64):
            dr.ellipse((r - 3, p - 15, r + 3, p - 9), fill=(78, 80, 77))
            dr.ellipse((p + 9, r - 3, p + 15, r + 3), fill=(78, 80, 77))
    im = im.filter(ImageFilter.GaussianBlur(radius=0.3))
    p_white = os.path.join(tex_dir, "armor_white.png")
    im.save(p_white)
    paths["armor_white"] = p_white

    rough = np.clip(138 + 68 * grime - 34 * chips + 22 * n_micro, 86, 236).astype(np.uint8)
    p_white_r = os.path.join(tex_dir, "armor_white_rough.png")
    Image.fromarray(rough, mode="L").save(p_white_r)
    paths["armor_white_rough"] = p_white_r

    # 2. Vanguard Slate-Cobalt Blue Painted Armor (with chipped edge wear)
    nb = make_noise(512, 512, seed=404, scales=(48, 14, 4), weights=(0.45, 0.35, 0.20))
    nb2 = make_noise(512, 512, seed=409, scales=(12, 4, 2), weights=(0.5, 0.3, 0.2))
    blue = np.zeros((512, 512, 3), dtype=np.float32)
    bchip = (nb2 > 0.80).astype(np.float32)
    blue[:, :, 0] = 70 - 18 * nb + 64 * bchip
    blue[:, :, 1] = 106 - 20 * nb + 58 * bchip
    blue[:, :, 2] = 148 - 22 * nb + 44 * bchip
    p_blue = os.path.join(tex_dir, "armor_blue.png")
    Image.fromarray(np.clip(blue, 0, 255).astype(np.uint8), mode="RGB").save(p_blue)
    paths["armor_blue"] = p_blue

    # 3. Shin Double-Chevron Decal Plate (chalk-white upper with bold cobalt chevrons + blue lower band)
    CW = 512
    nc = make_noise(CW, CW, seed=505, scales=(48, 14, 4), weights=(0.45, 0.35, 0.20))
    ch_arr = np.zeros((CW, CW, 3), dtype=np.float32)
    ch_arr[:, :, 0] = 198 - 32 * nc
    ch_arr[:, :, 1] = 197 - 33 * nc
    ch_arr[:, :, 2] = 189 - 34 * nc
    im_ch = Image.fromarray(np.clip(ch_arr, 0, 255).astype(np.uint8), mode="RGB")
    dch = ImageDraw.Draw(im_ch)
    col_b = (68, 104, 146)
    for y_off in (48, 146):
        pts = [
            (72, y_off),
            (256, y_off + 92),
            (440, y_off),
            (440, y_off + 58),
            (256, y_off + 150),
            (72, y_off + 58),
        ]
        dch.polygon(pts, fill=col_b)
    dch.rectangle([(16, 350), (CW - 16, 496)], fill=col_b)
    dch.rectangle([(10, 10), (CW - 10, CW - 10)], outline=(78, 80, 76), width=6)
    ch_np = np.array(im_ch, dtype=np.float32)
    ch_np = ch_np * (0.86 + 0.18 * (1.0 - nc[:, :, None]))
    p_chev = os.path.join(tex_dir, "armor_chevron.png")
    Image.fromarray(np.clip(ch_np, 0, 255).astype(np.uint8), mode="RGB").save(p_chev)
    paths["armor_chevron"] = p_chev

    # 4. Yellow/Black Diagonal Hazard Stripes
    HW = 512
    nh = make_noise(HW, HW, seed=606, scales=(32, 8, 3), weights=(0.5, 0.3, 0.2))
    ys, xs = np.mgrid[0:HW, 0:HW]
    stripe = (((xs + ys) // 48) % 2) == 0
    haz = np.zeros((HW, HW, 3), dtype=np.float32)
    haz[stripe, 0] = 204 - 34 * nh[stripe]
    haz[stripe, 1] = 156 - 30 * nh[stripe]
    haz[stripe, 2] = 42 - 14 * nh[stripe]
    haz[~stripe, 0] = 42 + 16 * nh[~stripe]
    haz[~stripe, 1] = 44 + 16 * nh[~stripe]
    haz[~stripe, 2] = 48 + 16 * nh[~stripe]
    p_haz = os.path.join(tex_dir, "hazard_stripes.png")
    Image.fromarray(np.clip(haz, 0, 255).astype(np.uint8), mode="RGB").save(p_haz)
    paths["hazard_stripes"] = p_haz

    # 5. Crisp Weathered Steel-Grey Gunmetal (lifted albedo + brushed micro-wear so cannon reads bright & machined!)
    GW = 512
    ng = make_noise(GW, GW, seed=707, scales=(64, 16, 4), weights=(0.45, 0.35, 0.20))
    ng2 = make_noise(GW, GW, seed=709, scales=(8, 3, 2), weights=(0.4, 0.35, 0.25))
    # Subtle horizontal brushed steel streaks
    rng_s = np.random.default_rng(711)
    streak_1d = rng_s.normal(0.0, 1.0, (GW, 1)).astype(np.float32)
    streaks = np.repeat(streak_1d, GW, axis=1) * 7.0
    gm = np.zeros((GW, GW, 3), dtype=np.float32)
    wear = (ng2 > 0.74).astype(np.float32)
    gm[:, :, 0] = 172 - 42 * ng + 28 * wear + streaks
    gm[:, :, 1] = 174 - 42 * ng + 28 * wear + streaks
    gm[:, :, 2] = 178 - 40 * ng + 26 * wear + streaks
    im_gm = Image.fromarray(np.clip(gm, 0, 255).astype(np.uint8), mode="RGB")
    dgm = ImageDraw.Draw(im_gm)
    for p in (128, 256, 384):
        dgm.line([(0, p), (GW, p)], fill=(96, 98, 102), width=2)
    p_gm = os.path.join(tex_dir, "gunmetal.png")
    im_gm.save(p_gm)
    paths["gunmetal"] = p_gm

    gm_r = np.clip(76 + 70 * ng - 28 * wear, 44, 178).astype(np.uint8)
    p_gm_r = os.path.join(tex_dir, "gunmetal_rough.png")
    Image.fromarray(gm_r, mode="L").save(p_gm_r)
    paths["gunmetal_rough"] = p_gm_r

    # 6. Warm Burnished Copper / Bronze (for induction coil, drum busbars & curved conduits)
    ncp = make_noise(256, 256, seed=808, scales=(24, 8, 3), weights=(0.5, 0.3, 0.2))
    cop = np.zeros((256, 256, 3), dtype=np.float32)
    cop[:, :, 0] = 214 - 36 * ncp
    cop[:, :, 1] = 128 - 28 * ncp
    cop[:, :, 2] = 72 - 20 * ncp
    p_cop = os.path.join(tex_dir, "copper.png")
    Image.fromarray(np.clip(cop, 0, 255).astype(np.uint8), mode="RGB").save(p_cop)
    paths["copper"] = p_cop

    # 7. Dark Recessed Iron / Bore / Vents (lifted slightly so mechanical crevices stay legible)
    ndm = make_noise(256, 256, seed=909, scales=(24, 8, 3), weights=(0.5, 0.3, 0.2))
    dm = np.zeros((256, 256, 3), dtype=np.float32)
    dm[:, :, 0] = 62 - 18 * ndm
    dm[:, :, 1] = 65 - 18 * ndm
    dm[:, :, 2] = 69 - 18 * ndm
    p_dm = os.path.join(tex_dir, "dark_metal.png")
    Image.fromarray(np.clip(dm, 0, 255).astype(np.uint8), mode="RGB").save(p_dm)
    paths["dark_metal"] = p_dm

    return paths


# ---------------------------------------------------------------------------
# Blender Scene & Material Helpers
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def load_img(path, non_color=False):
    img = bpy.data.images.load(path, check_existing=True)
    if non_color:
        img.colorspace_settings.name = "Non-Color"
    return img


def make_pbr_mat(name, base_color=(0.8, 0.8, 0.8, 1.0), metallic=0.1, roughness=0.5,
                 tex_color=None, tex_rough=None, emission_color=None, emission_strength=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bsdf.inputs["Base Color"].default_value = base_color
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness

    if tex_color:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = load_img(tex_color, non_color=False)
        uv0 = nt.nodes.new("ShaderNodeUVMap")
        uv0.uv_map = "UVMap"
        nt.links.new(uv0.outputs["UV"], tex.inputs["Vector"])
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    if tex_rough:
        texr = nt.nodes.new("ShaderNodeTexImage")
        texr.image = load_img(tex_rough, non_color=True)
        uv0r = nt.nodes.new("ShaderNodeUVMap")
        uv0r.uv_map = "UVMap"
        nt.links.new(uv0r.outputs["UV"], texr.inputs["Vector"])
        nt.links.new(texr.outputs["Color"], bsdf.inputs["Roughness"])

    if emission_color and emission_strength > 0:
        bsdf.inputs["Emission Color"].default_value = emission_color
        bsdf.inputs["Emission Strength"].default_value = emission_strength

    return mat


def build_materials(tex_paths):
    mats = {}
    mats["armor_white"] = make_pbr_mat(
        "Mat_ArmorWhite",
        base_color=(0.80, 0.80, 0.77, 1.0),
        metallic=0.08,
        roughness=0.56,
        tex_color=tex_paths["armor_white"],
        tex_rough=tex_paths["armor_white_rough"],
    )
    mats["armor_blue"] = make_pbr_mat(
        "Mat_ArmorBlue",
        base_color=(0.27, 0.42, 0.58, 1.0),
        metallic=0.12,
        roughness=0.50,
        tex_color=tex_paths["armor_blue"],
    )
    mats["armor_chevron"] = make_pbr_mat(
        "Mat_ArmorChevron",
        base_color=(0.80, 0.80, 0.77, 1.0),
        metallic=0.08,
        roughness=0.54,
        tex_color=tex_paths["armor_chevron"],
    )
    mats["gunmetal"] = make_pbr_mat(
        "Mat_Gunmetal",
        base_color=(0.72, 0.73, 0.75, 1.0),
        metallic=0.46,
        roughness=0.40,
        tex_color=tex_paths["gunmetal"],
        tex_rough=tex_paths["gunmetal_rough"],
    )
    mats["dark_metal"] = make_pbr_mat(
        "Mat_DarkMetal",
        base_color=(0.24, 0.25, 0.27, 1.0),
        metallic=0.45,
        roughness=0.50,
        tex_color=tex_paths["dark_metal"],
    )
    mats["chrome"] = make_pbr_mat(
        "Mat_Chrome",
        base_color=(0.82, 0.84, 0.87, 1.0),
        metallic=0.88,
        roughness=0.18,
    )
    mats["hazard"] = make_pbr_mat(
        "Mat_Hazard",
        base_color=(0.80, 0.61, 0.17, 1.0),
        metallic=0.14,
        roughness=0.52,
        tex_color=tex_paths["hazard_stripes"],
    )
    mats["copper"] = make_pbr_mat(
        "Mat_Copper",
        base_color=(0.84, 0.50, 0.28, 1.0),
        metallic=0.72,
        roughness=0.30,
        tex_color=tex_paths["copper"],
    )
    mats["amber_glow"] = make_pbr_mat(
        "Mat_AmberGlow",
        base_color=(1.0, 0.48, 0.04, 1.0),
        metallic=0.0,
        roughness=0.18,
        emission_color=(1.0, 0.44, 0.03, 1.0),
        emission_strength=4.8,
    )
    return mats


# ---------------------------------------------------------------------------
# Geometry Primitive Helpers
# ---------------------------------------------------------------------------
def add_mesh_obj(name, bm, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), auto_uv=True, uv_scale=1.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv_layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    if auto_uv:
        for f in bm.faces:
            n = f.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for l in f.loops:
                co = l.vert.co
                if az >= ax and az >= ay:
                    l[uv_layer].uv = (co.x * uv_scale + 0.5, co.y * uv_scale + 0.5)
                elif ax >= ay and ax >= az:
                    l[uv_layer].uv = (co.y * uv_scale + 0.5, co.z * uv_scale + 0.5)
                else:
                    l[uv_layer].uv = (co.x * uv_scale + 0.5, co.z * uv_scale + 0.5)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    obj.location = loc
    obj.rotation_euler = rot
    if parent:
        obj.parent = parent
    for p in obj.data.polygons:
        p.use_smooth = False
    return obj


def bm_beveled_box(sx, sy, sz, bevel=0.015, segments=2, taper_top=(1.0, 1.0), taper_front=1.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
        if v.co.z > 0:
            v.co.x *= taper_top[0]
            v.co.y *= taper_top[1]
        if v.co.x > 0:
            v.co.y *= taper_front
    if bevel > 0:
        bmesh.ops.bevel(
            bm, geom=list(bm.edges), offset=bevel, segments=segments,
            affect='EDGES', clamp_overlap=True
        )
    return bm


def bm_cylinder(radius, depth, segs=28, axis='Z', bevel=0.008, r2=None):
    bm = bmesh.new()
    r2 = radius if r2 is None else r2
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius, radius2=r2, depth=depth
    )
    if axis == 'X':
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, 'Y'))
    elif axis == 'Y':
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, 'X'))
    if bevel > 0:
        cap_edges = [e for e in bm.edges if len(e.link_faces) == 2 and abs(e.link_faces[0].normal.dot(e.link_faces[1].normal)) < 0.5]
        if cap_edges:
            bmesh.ops.bevel(bm, geom=cap_edges, offset=bevel, segments=2, affect='EDGES', clamp_overlap=True)
    return bm


def bm_tube_between(p1, p2, r1, r2=None, segs=20, bevel=0.004):
    v1, v2 = Vector(p1), Vector(p2)
    diff = v2 - v1
    length = diff.length
    if length < 1e-5:
        return bmesh.new()
    bm = bm_cylinder(r1, length, segs=segs, axis='Z', bevel=bevel, r2=r2)
    mid = (v1 + v2) * 0.5
    q = Vector((0, 0, 1)).rotation_difference(diff.normalized())
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=q.to_matrix())
    bmesh.ops.translate(bm, verts=bm.verts, vec=mid)
    return bm


def bm_box_between(p1, p2, w, h, bevel=0.012):
    v1, v2 = Vector(p1), Vector(p2)
    diff = v2 - v1
    length = diff.length
    bm = bm_beveled_box(length, w, h, bevel=bevel, segments=2)
    x_ax = diff.normalized()
    up_ref = Vector((0, 0, 1))
    if abs(x_ax.dot(up_ref)) > 0.98:
        up_ref = Vector((1, 0, 0))
    y_ax = up_ref.cross(x_ax).normalized()
    z_ax = x_ax.cross(y_ax).normalized()
    rot_m = Matrix((x_ax, y_ax, z_ax)).transposed()
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=rot_m)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(v1 + v2) * 0.5)
    return bm


def bm_curved_cable(points, radius=0.021, segs=12):
    bm = bmesh.new()
    pts = [Vector(p) for p in points]
    rings = []
    for i, p in enumerate(pts):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[i + 1] - pts[i - 1]).normalized()
        ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
        u = t.cross(ref).normalized()
        v = t.cross(u).normalized()
        ring = []
        for s in range(segs):
            a = 2 * math.pi * s / segs
            pos = p + (u * math.cos(a) + v * math.sin(a)) * radius
            ring.append(bm.verts.new(pos))
        rings.append(ring)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            s2 = (s + 1) % segs
            bm.faces.new((r0[s], r0[s2], r1[s2], r1[s]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    return bm


def set_smooth_by_angle(obj, angle_deg=35.0):
    mesh = obj.data
    for p in mesh.polygons:
        p.use_smooth = True
    bm = bmesh.new()
    bm.from_mesh(mesh)
    thresh = math.radians(angle_deg)
    sharp_edges = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > thresh]
    if sharp_edges:
        bmesh.ops.split_edges(bm, edges=sharp_edges)
    bm.to_mesh(mesh)
    bm.free()


# ---------------------------------------------------------------------------
# Build Hull / Chassis (Chunkier, Taller Faceted Carapace + Thick Fenders)
# ---------------------------------------------------------------------------
def build_hull(root, mats):
    hull = bpy.data.objects.new("Hull", None)
    bpy.context.collection.objects.link(hull)
    hull.parent = root

    # 1. Dark iron lower chassis tub / underbelly
    bm = bm_beveled_box(1.22, 0.92, 0.22, bevel=0.022, taper_top=(1.04, 1.04), taper_front=0.68)
    add_mesh_obj("Hull_Underbelly", bm, mats["dark_metal"], hull, loc=(-0.08, 0.0, 0.62))

    # 2. Central armored hull deck core (~24% taller, steeper faceted turtle-shell carapace!)
    bm = bm_beveled_box(1.22, 1.12, 0.39, bevel=0.032, taper_top=(0.82, 0.78), taper_front=0.78)
    add_mesh_obj("Hull_MainBody", bm, mats["armor_white"], hull, loc=(-0.10, 0.0, 0.86))

    # Raised upper turret-deck plinth pad
    bm = bm_beveled_box(0.84, 0.82, 0.055, bevel=0.014, taper_top=(0.94, 0.94))
    add_mesh_obj("Hull_TopDeckPad", bm, mats["armor_white"], hull, loc=(-0.16, 0.0, 1.04))

    # Rear engine bustle (taller, chunkier)
    bm = bm_beveled_box(0.42, 0.98, 0.36, bevel=0.026, taper_top=(0.88, 0.86))
    add_mesh_obj("Hull_RearBustle", bm, mats["armor_white"], hull, loc=(-0.70, 0.0, 0.84))

    bm = bm_beveled_box(0.09, 0.64, 0.20, bevel=0.01)
    add_mesh_obj("Hull_RearVent", bm, mats["dark_metal"], hull, loc=(-0.90, 0.0, 0.82))

    # Vanguard Cobalt-Blue Dorsal Stripe wrapping cleanly over mid-rear hull & sloped shoulders
    bm = bm_beveled_box(0.23, 1.14, 0.405, bevel=0.016, taper_top=(0.88, 0.79))
    add_mesh_obj("Hull_BlueStripe", bm, mats["armor_blue"], hull, loc=(-0.34, 0.0, 0.865))

    # 3. Steeper, Chunkier Faceted Front Nose Prow (compact length, taller armored profile)
    bm = bmesh.new()
    v_r_tl = bm.verts.new((0.14,  0.29, 1.07))
    v_r_tr = bm.verts.new((0.14, -0.29, 1.07))
    v_r_bl = bm.verts.new((0.14,  0.37, 0.70))
    v_r_br = bm.verts.new((0.14, -0.37, 0.70))

    v_m_tl = bm.verts.new((0.49,  0.22, 0.96))
    v_m_tr = bm.verts.new((0.49, -0.22, 0.96))
    v_m_bl = bm.verts.new((0.52,  0.28, 0.63))
    v_m_br = bm.verts.new((0.52, -0.28, 0.63))

    v_f_tl = bm.verts.new((0.80,  0.17, 0.75))
    v_f_tr = bm.verts.new((0.80, -0.17, 0.75))
    v_f_bl = bm.verts.new((0.83,  0.20, 0.57))
    v_f_br = bm.verts.new((0.83, -0.20, 0.57))

    bm.faces.new((v_r_tl, v_r_tr, v_m_tr, v_m_tl))
    bm.faces.new((v_m_tl, v_m_tr, v_f_tr, v_f_tl))
    bm.faces.new((v_r_bl, v_m_bl, v_m_br, v_r_br))
    bm.faces.new((v_m_bl, v_f_bl, v_f_br, v_m_br))
    bm.faces.new((v_r_tl, v_m_tl, v_m_bl, v_r_bl))
    bm.faces.new((v_m_tl, v_f_tl, v_f_bl, v_m_bl))
    bm.faces.new((v_r_tr, v_r_br, v_m_br, v_m_tr))
    bm.faces.new((v_m_tr, v_m_br, v_f_br, v_f_tr))
    bm.faces.new((v_r_tl, v_r_bl, v_r_br, v_r_tr))
    bm.faces.new((v_f_tl, v_f_tr, v_f_br, v_f_bl))
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.024, segments=2, affect='EDGES', clamp_overlap=True)
    add_mesh_obj("Hull_NoseProw", bm, mats["armor_white"], hull)

    # Raised segmented front nose hood plate + dark seam trim underneath
    bm = bm_beveled_box(0.30, 0.25, 0.046, bevel=0.010)
    add_mesh_obj("Hull_NoseHoodFront", bm, mats["armor_white"], hull, loc=(0.64, 0.0, 0.865), rot=(0, math.radians(31), 0))
    bm = bm_beveled_box(0.31, 0.27, 0.018, bevel=0.004)
    add_mesh_obj("Hull_NoseHoodSeam", bm, mats["dark_metal"], hull, loc=(0.64, 0.0, 0.842), rot=(0, math.radians(31), 0))

    # Recessed dark steel dorsal intake grill on upper nose slope
    bm = bm_beveled_box(0.27, 0.22, 0.052, bevel=0.008)
    add_mesh_obj("Hull_NoseVent", bm, mats["gunmetal"], hull, loc=(0.40, 0.0, 0.995), rot=(0, math.radians(18), 0))
    for k in range(5):
        bm = bm_beveled_box(0.21, 0.016, 0.018, bevel=0.002)
        add_mesh_obj(f"Hull_NoseVentRib_{k}", bm, mats["dark_metal"], hull,
                     loc=(0.40, (k - 2.0) * 0.038, 1.02), rot=(0, math.radians(18), 0))

    # Overhanging armored visor brow
    bm = bm_beveled_box(0.15, 0.34, 0.058, bevel=0.011)
    add_mesh_obj("Hull_VisorBrow", bm, mats["armor_white"], hull, loc=(0.76, 0.0, 0.728), rot=(0, math.radians(26), 0))

    # Deep dark visor housing recess
    bm = bm_beveled_box(0.09, 0.31, 0.058, bevel=0.006)
    add_mesh_obj("Hull_VisorHousing", bm, mats["dark_metal"], hull, loc=(0.805, 0.0, 0.678), rot=(0, math.radians(16), 0))

    # Crisp thin glowing warm orange-amber visor bar
    bm = bm_beveled_box(0.030, 0.26, 0.018, bevel=0.003)
    add_mesh_obj("Hull_VisorGlow", bm, mats["amber_glow"], hull, loc=(0.838, 0.0, 0.675), rot=(0, math.radians(16), 0))

    # Lower armored chin guard + chunky dark mechanical chin bumper
    bm = bm_beveled_box(0.14, 0.31, 0.10, bevel=0.014, taper_top=(0.90, 0.92))
    add_mesh_obj("Hull_NoseChin", bm, mats["armor_white"], hull, loc=(0.775, 0.0, 0.592), rot=(0, math.radians(14), 0))
    bm = bm_beveled_box(0.11, 0.19, 0.075, bevel=0.010)
    add_mesh_obj("Hull_NoseChinCenter", bm, mats["gunmetal"], hull, loc=(0.80, 0.0, 0.538), rot=(0, math.radians(12), 0))

    # 4. Flanking Front Cheek Armor, Steep Layered Shoulder Plates, Deep Cheek Grilles & Thick Side Fenders
    for side in (1, -1):
        # Thick steeply-faceted front cheek armor
        bm = bm_beveled_box(0.48, 0.26, 0.32, bevel=0.024, taper_top=(0.84, 0.78), taper_front=0.76)
        add_mesh_obj(f"Hull_Cheek_{'L' if side>0 else 'R'}", bm, mats["armor_white"], hull,
                     loc=(0.47, side * 0.39, 0.755), rot=(side * math.radians(-8), math.radians(14), side * math.radians(-14)))

        # Steeper, chunkier layered upper shoulder armor plates (with crisp dark seam backing)
        bm = bm_beveled_box(0.38, 0.24, 0.082, bevel=0.015, taper_top=(0.86, 0.82))
        add_mesh_obj(f"Hull_ShoulderPlateF_{'L' if side>0 else 'R'}", bm, mats["armor_white"], hull,
                     loc=(0.21, side * 0.42, 0.995), rot=(side * math.radians(-24), math.radians(9), 0))
        bm = bm_beveled_box(0.24, 0.23, 0.078, bevel=0.014, taper_top=(0.86, 0.82))
        add_mesh_obj(f"Hull_ShoulderPlateM_{'L' if side>0 else 'R'}", bm, mats["armor_white"], hull,
                     loc=(-0.10, side * 0.45, 0.995), rot=(side * math.radians(-25), 0, 0))
        bm = bm_beveled_box(0.22, 0.235, 0.082, bevel=0.014, taper_top=(0.86, 0.82))
        add_mesh_obj(f"Hull_ShoulderBlue_{'L' if side>0 else 'R'}", bm, mats["armor_blue"], hull,
                     loc=(-0.34, side * 0.45, 0.998), rot=(side * math.radians(-25), 0, 0))

        # Deeply recessed dark louvered radiator intake grille flanking the nose!
        bm = bm_beveled_box(0.14, 0.19, 0.185, bevel=0.008)
        add_mesh_obj(f"Hull_CheekVentFrame_{'L' if side>0 else 'R'}", bm, mats["dark_metal"], hull,
                     loc=(0.64, side * 0.31, 0.652), rot=(0, math.radians(10), side * math.radians(-16)))
        for k in range(6):
            bm = bm_beveled_box(0.036, 0.013, 0.155, bevel=0.002)
            add_mesh_obj(f"Hull_CheekSlat_{side}_{k}", bm, mats["gunmetal"], hull,
                         loc=(0.70, side * (0.248 + k * 0.025), 0.650), rot=(0, 0, side * math.radians(-16)))

        # Warm glowing orange cheek marker LEDs in recessed dark housings
        bm = bm_beveled_box(0.060, 0.060, 0.036, bevel=0.006)
        add_mesh_obj(f"Hull_CheekLightBox_{'L' if side>0 else 'R'}", bm, mats["dark_metal"], hull,
                     loc=(0.63, side * 0.33, 0.775), rot=(0, math.radians(16), side * math.radians(-14)))
        bm = bm_beveled_box(0.038, 0.038, 0.022, bevel=0.004)
        add_mesh_obj(f"Hull_CheekLight_{'L' if side>0 else 'R'}", bm, mats["amber_glow"], hull,
                     loc=(0.652, side * 0.34, 0.788), rot=(0, math.radians(16), side * math.radians(-14)))

        # Thicker bolted side fenders / armored flank skirts
        bm = bm_beveled_box(0.48, 0.28, 0.30, bevel=0.024, taper_top=(0.88, 0.84))
        add_mesh_obj(f"Hull_Sponson_{'L' if side>0 else 'R'}", bm, mats["armor_white"], hull,
                     loc=(-0.06, side * 0.57, 0.745))

        bm = bm_beveled_box(0.32, 0.052, 0.13, bevel=0.007)
        add_mesh_obj(f"Hull_SponsonRecess_{'L' if side>0 else 'R'}", bm, mats["dark_metal"], hull,
                     loc=(-0.06, side * 0.695, 0.69))

        # Sponson bolts
        for bx in (-0.20, 0.08):
            bm = bm_cylinder(0.016, 0.024, segs=8, axis='Y', bevel=0.003)
            add_mesh_obj(f"Hull_SponsonBolt_{side}_{bx:.2f}", bm, mats["gunmetal"], hull,
                         loc=(bx, side * 0.70, 0.82))

        bm = bm_beveled_box(0.32, 0.21, 0.24, bevel=0.018)
        add_mesh_obj(f"Hull_RearBox_{'L' if side>0 else 'R'}", bm, mats["armor_white"], hull,
                     loc=(-0.66, side * 0.51, 0.80))

        for ix, px in enumerate((0.16, -0.56)):
            bm = bm_beveled_box(0.22, 0.19, 0.042, bevel=0.009)
            add_mesh_obj(f"Hull_DeckHatch_{side}_{ix}", bm, mats["armor_white"], hull,
                         loc=(px, side * 0.35, 1.045))

        # Armored hip fender collar hoods (front & rear)
        bm = bm_beveled_box(0.26, 0.16, 0.15, bevel=0.016)
        add_mesh_obj(f"Hull_HipFenderF_{side}", bm, mats["armor_white"], hull,
                     loc=(0.32, side * 0.51, 0.855), rot=(side * math.radians(-20), 0, side * math.radians(15)))
        bm = bm_beveled_box(0.28, 0.16, 0.15, bevel=0.016)
        add_mesh_obj(f"Hull_HipFenderR_{side}", bm, mats["armor_white"], hull,
                     loc=(-0.40, side * 0.53, 0.875), rot=(side * math.radians(-20), 0, side * math.radians(-15)))

        # Recessed dark armor seam vents along upper hull cheeks
        for kx, px in enumerate((0.42, 0.08, -0.52)):
            bm = bm_beveled_box(0.095, 0.050, 0.028, bevel=0.004)
            add_mesh_obj(f"Hull_MicroVent_{side}_{kx}", bm, mats["dark_metal"], hull,
                         loc=(px, side * 0.35, 1.058 if px < 0.2 else 0.97))

    return hull


# ---------------------------------------------------------------------------
# Build Turret & Heavy Siege Cannon (Weathered steel-grey, crisp breech & drum)
# ---------------------------------------------------------------------------
def build_turret_and_weapon(root, mats):
    turret_pivot = Vector((-0.18, 0.0, 1.05))
    turret = bpy.data.objects.new("Turret", None)
    bpy.context.collection.objects.link(turret)
    turret.parent = root
    turret.location = turret_pivot

    # 1. Heavy Circular Slewing Turret Ring
    bm = bm_cylinder(0.41, 0.095, segs=36, axis='Z', bevel=0.013)
    o = add_mesh_obj("Turret_BaseRing", bm, mats["gunmetal"], turret, loc=(0, 0, 0.048))
    set_smooth_by_angle(o, 35)

    bm = bm_cylinder(0.355, 0.068, segs=36, axis='Z', bevel=0.01)
    o = add_mesh_obj("Turret_UpperRing", bm, mats["dark_metal"], turret, loc=(0, 0, 0.115))
    set_smooth_by_angle(o, 35)

    bm = bm_cylinder(0.33, 0.060, segs=32, axis='Z', bevel=0.01)
    o = add_mesh_obj("Turret_Deck", bm, mats["gunmetal"], turret, loc=(0, 0, 0.168))
    set_smooth_by_angle(o, 35)

    for i in range(16):
        a = 2 * math.pi * i / 16
        bm = bm_cylinder(0.018, 0.030, segs=8, axis='Z', bevel=0.003)
        add_mesh_obj(f"Turret_Bolt_{i}", bm, mats["dark_metal"], turret,
                     loc=(0.38 * math.cos(a), 0.38 * math.sin(a), 0.098))

    # 2. Twin Sculpted Trunnion Yoke / Cradle Cheek Plates with Gussets & Bolt Rings
    for side in (1, -1):
        bm = bmesh.new()
        pts_xz = [
            (-0.25, 0.16),
            ( 0.25, 0.16),
            ( 0.12, 0.56),
            (-0.20, 0.58),
        ]
        y0, y1 = side * 0.135, side * 0.245
        if side < 0:
            y0, y1 = y1, y0
        front_v = [bm.verts.new((x, y0, z)) for x, z in pts_xz]
        back_v  = [bm.verts.new((x, y1, z)) for x, z in pts_xz]
        bm.faces.new(front_v)
        bm.faces.new(list(reversed(back_v)))
        for i in range(4):
            j = (i + 1) % 4
            bm.faces.new((front_v[i], front_v[j], back_v[j], back_v[i]))
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.017, segments=2, affect='EDGES', clamp_overlap=True)
        add_mesh_obj(f"Turret_Yoke_{'L' if side>0 else 'R'}", bm, mats["gunmetal"], turret)

        # Recessed dark pocket + diagonal gusset rib on outer yoke cheek
        bm = bm_beveled_box(0.24, 0.032, 0.20, bevel=0.008)
        add_mesh_obj(f"Turret_YokePocket_{'L' if side>0 else 'R'}", bm, mats["dark_metal"], turret,
                     loc=(0.01, side * 0.246, 0.32), rot=(0, math.radians(-16), 0))
        bm = bm_beveled_box(0.055, 0.038, 0.22, bevel=0.006)
        add_mesh_obj(f"Turret_YokeGusset_{'L' if side>0 else 'R'}", bm, mats["gunmetal"], turret,
                     loc=(-0.03, side * 0.252, 0.33), rot=(0, math.radians(18), 0))

        # Heavy circular trunnion bearing housing + bolt ring
        bm = bm_cylinder(0.128, 0.072, segs=24, axis='Y', bevel=0.015)
        o = add_mesh_obj(f"Turret_TrunnionCap_{'L' if side>0 else 'R'}", bm, mats["gunmetal"], turret,
                         loc=(-0.03, side * 0.252, 0.52))
        set_smooth_by_angle(o, 35)

        bm = bm_cylinder(0.062, 0.042, segs=18, axis='Y', bevel=0.007)
        add_mesh_obj(f"Turret_TrunnionHub_{'L' if side>0 else 'R'}", bm, mats["dark_metal"], turret,
                     loc=(-0.03, side * 0.290, 0.52))

    # Forward sloped cradle apron & yoke bridge
    bm = bm_beveled_box(0.32, 0.27, 0.16, bevel=0.016)
    add_mesh_obj("Turret_YokeBridge", bm, mats["dark_metal"], turret, loc=(-0.02, 0.0, 0.26))
    bm = bm_beveled_box(0.22, 0.24, 0.08, bevel=0.012)
    add_mesh_obj("Turret_FrontApron", bm, mats["gunmetal"], turret, loc=(0.14, 0.0, 0.26), rot=(0, math.radians(32), 0))

    # 3. Weapon / Heavy Siege Artillery Cannon (24 deg elevation matching concept!)
    weapon = bpy.data.objects.new("Weapon", None)
    bpy.context.collection.objects.link(weapon)
    weapon.parent = turret
    weapon.location = (-0.04, 0.0, 0.52)
    weapon.rotation_euler = (0.0, math.radians(-22.5), 0.0)

    # Machined Breech Receiver Housing with side flanges & cooling slots
    bm = bm_beveled_box(0.46, 0.30, 0.28, bevel=0.022, taper_top=(0.94, 0.88))
    add_mesh_obj("Cannon_BreechBlock", bm, mats["gunmetal"], weapon, loc=(-0.03, 0.0, 0.02))

    # Side machined bolt flanges on breech
    for side in (1, -1):
        bm = bm_beveled_box(0.34, 0.034, 0.14, bevel=0.008)
        add_mesh_obj(f"Cannon_BreechFlange_{side}", bm, mats["gunmetal"], weapon, loc=(-0.02, side * 0.156, 0.04))
        bm = bm_beveled_box(0.22, 0.018, 0.068, bevel=0.004)
        add_mesh_obj(f"Cannon_BreechHatch_{side}", bm, mats["dark_metal"], weapon, loc=(-0.02, side * 0.168, 0.04))

    for k in range(5):
        bm = bm_beveled_box(0.024, 0.17, 0.042, bevel=0.004)
        add_mesh_obj(f"Cannon_BreechSlot_{k}", bm, mats["dark_metal"], weapon, loc=(-0.12 + k * 0.054, 0.0, 0.165))

    # Chunky Cylindrical Ribbed Rear Power Drum (with heavy clamp rings, 14 ribs & warm copper busbars!)
    bm = bm_cylinder(0.256, 0.48, segs=32, axis='X', bevel=0.018)
    o = add_mesh_obj("Cannon_RearDrum", bm, mats["gunmetal"], weapon, loc=(-0.51, 0.0, 0.03))
    set_smooth_by_angle(o, 35)

    for dx in (-0.30, -0.51, -0.72):
        bm = bm_cylinder(0.270, 0.048, segs=32, axis='X', bevel=0.009)
        o = add_mesh_obj(f"Cannon_DrumRing_{dx:.2f}", bm, mats["dark_metal"], weapon, loc=(dx, 0.0, 0.03))
        set_smooth_by_angle(o, 35)

    for i in range(14):
        a = 2 * math.pi * i / 14
        bm = bm_beveled_box(0.39, 0.032, 0.052, bevel=0.006)
        add_mesh_obj(f"Cannon_DrumRib_{i}", bm, mats["gunmetal"], weapon,
                     loc=(-0.51, 0.250 * math.cos(a), 0.03 + 0.250 * math.sin(a)), rot=(a, 0, 0))
        if i % 2 == 0:
            a2 = a + math.pi / 14
            bm = bm_beveled_box(0.34, 0.018, 0.022, bevel=0.003)
            add_mesh_obj(f"Cannon_DrumBusbar_{i}", bm, mats["copper"], weapon,
                         loc=(-0.51, 0.252 * math.cos(a2), 0.03 + 0.252 * math.sin(a2)), rot=(a2, 0, 0))

    bm = bm_cylinder(0.168, 0.09, segs=24, axis='X', bevel=0.015)
    o = add_mesh_obj("Cannon_RearCap", bm, mats["gunmetal"], weapon, loc=(-0.77, 0.0, 0.03))
    set_smooth_by_angle(o, 35)
    bm = bm_cylinder(0.088, 0.05, segs=18, axis='X', bevel=0.008)
    o = add_mesh_obj("Cannon_RearCapHub", bm, mats["dark_metal"], weapon, loc=(-0.82, 0.0, 0.03))
    set_smooth_by_angle(o, 35)

    # Reinforced Breech Barrel Jacket & Heavy Clamp Collars
    bm = bm_cylinder(0.136, 0.42, segs=32, axis='X', bevel=0.013)
    o = add_mesh_obj("Cannon_Jacket", bm, mats["gunmetal"], weapon, loc=(0.35, 0.0, 0.01))
    set_smooth_by_angle(o, 35)

    for dx in (0.21, 0.49):
        bm = bm_beveled_box(0.086, 0.30, 0.29, bevel=0.018)
        add_mesh_obj(f"Cannon_Clamp_{dx:.2f}", bm, mats["gunmetal"], weapon, loc=(dx, 0.0, 0.01))

    # Four Heavy Recoil Recuperator Cylinders with Chrome Rods & Dark End Caps
    for sy in (-1, 1):
        for sz in (-1, 1):
            bm = bm_cylinder(0.042, 0.48, segs=20, axis='X', bevel=0.007)
            o = add_mesh_obj(f"Cannon_Recoil_{sy}_{sz}", bm, mats["gunmetal"], weapon,
                             loc=(0.34, sy * 0.114, 0.01 + sz * 0.108))
            set_smooth_by_angle(o, 35)
            bm = bm_cylinder(0.048, 0.040, segs=16, axis='X', bevel=0.007)
            o = add_mesh_obj(f"Cannon_RecoilCap_{sy}_{sz}", bm, mats["dark_metal"], weapon,
                             loc=(0.59, sy * 0.114, 0.01 + sz * 0.108))
            set_smooth_by_angle(o, 35)
            bm = bm_cylinder(0.024, 0.12, segs=14, axis='X', bevel=0.004)
            o = add_mesh_obj(f"Cannon_RecoilRod_{sy}_{sz}", bm, mats["chrome"], weapon,
                             loc=(0.64, sy * 0.114, 0.01 + sz * 0.108))
            set_smooth_by_angle(o, 35)

    # Stout Tapered Mid-Barrel
    bm = bm_cylinder(0.098, 0.58, segs=32, axis='X', bevel=0.009, r2=0.090)
    o = add_mesh_obj("Cannon_MidBarrel", bm, mats["gunmetal"], weapon, loc=(0.79, 0.0, 0.01))
    set_smooth_by_angle(o, 35)

    bm = bm_cylinder(0.106, 0.052, segs=32, axis='X', bevel=0.008)
    o = add_mesh_obj("Cannon_MidRing", bm, mats["dark_metal"], weapon, loc=(0.90, 0.0, 0.01))
    set_smooth_by_angle(o, 35)

    # Heavy Muzzle Brake (deep dark bore + crisp rectangular side blast ports)
    bm = bm_cylinder(0.105, 0.35, segs=32, axis='X', bevel=0.012, r2=0.099)
    o = add_mesh_obj("Cannon_MuzzleBrake", bm, mats["gunmetal"], weapon, loc=(1.21, 0.0, 0.01))
    set_smooth_by_angle(o, 35)

    bm = bm_cylinder(0.066, 0.048, segs=24, axis='X', bevel=0.004)
    o = add_mesh_obj("Cannon_Bore", bm, mats["dark_metal"], weapon, loc=(1.375, 0.0, 0.01))
    set_smooth_by_angle(o, 35)

    for side in (-1, 1):
        bm = bm_beveled_box(0.102, 0.034, 0.064, bevel=0.005)
        add_mesh_obj(f"Cannon_MuzzlePort_{side}", bm, mats["dark_metal"], weapon,
                     loc=(1.23, side * 0.093, 0.01))

    # 4. Vertical Copper-Wound Coil / Capacitor Tower atop rear breech (tucked & height-matched to concept)
    coil_base = Vector((-0.34, 0.0, 0.62))
    bm = bm_cylinder(0.068, 0.065, segs=20, axis='Z', bevel=0.008)
    o = add_mesh_obj("Turret_CoilBase", bm, mats["gunmetal"], turret, loc=coil_base)
    set_smooth_by_angle(o, 35)

    for k in range(7):
        bm = bm_cylinder(0.062, 0.016, segs=24, axis='Z', bevel=0.004)
        o = add_mesh_obj(f"Turret_CoilRing_{k}", bm, mats["copper"], turret,
                         loc=(coil_base.x, coil_base.y, coil_base.z + 0.044 + k * 0.022))
        set_smooth_by_angle(o, 35)

    bm = bm_cylinder(0.040, 0.19, segs=18, axis='Z', bevel=0.004)
    add_mesh_obj("Turret_CoilCore", bm, mats["dark_metal"], turret,
                 loc=(coil_base.x, coil_base.y, coil_base.z + 0.125))
    bm = bm_cylinder(0.064, 0.036, segs=20, axis='Z', bevel=0.008)
    o = add_mesh_obj("Turret_CoilTop", bm, mats["gunmetal"], turret,
                     loc=(coil_base.x, coil_base.y, coil_base.z + 0.222))
    set_smooth_by_angle(o, 35)

    # 5. Prominent Curved Copper Power Conduits (thicker, warm gleaming copper!)
    for side in (1, -1):
        for idx, (y_off, x_end, z_mid) in enumerate([(0.0, -0.43, 0.36), (0.042, -0.49, 0.31), (0.080, -0.55, 0.26)]):
            pts = [
                (-0.24 - idx * 0.028, side * (0.08 + y_off * 0.38), 0.66 - idx * 0.025),
                (-0.31 - idx * 0.028, side * (0.19 + y_off * 0.72), 0.51 - idx * 0.02),
                (-0.38 - idx * 0.028, side * (0.26 + y_off * 0.88), z_mid),
                (x_end,               side * (0.27 + y_off * 0.88), 0.13),
                (x_end - 0.03,        side * (0.24 + y_off * 0.78), 0.01),
            ]
            bm = bm_curved_cable(pts, radius=0.021, segs=12)
            o = add_mesh_obj(f"Turret_Cable_{side}_{idx}", bm, mats["copper"], turret)
            set_smooth_by_angle(o, 40)

    return turret, weapon


# ---------------------------------------------------------------------------
# Build Quadruped Articulated Mechanical Leg (Chunkier Knees, Pistons & Claws)
# ---------------------------------------------------------------------------
def build_leg(root, name, hip_pos, yaw_deg, mats, is_front=True):
    leg = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(leg)
    leg.parent = root
    leg.location = hip_pos
    leg.rotation_euler = (0.0, 0.0, math.radians(yaw_deg))

    gz = -hip_pos.z
    # Planted heavy-walker quadruped stance matching ref/concept.png!
    p_hip   = Vector((0.0, 0.0, 0.0))
    p_knee  = Vector((0.46 if is_front else 0.50, 0.0, 0.17 if is_front else 0.26))
    p_ankle = Vector((0.64 if is_front else 0.70, 0.0, gz + 0.19))
    p_foot  = Vector((0.64 if is_front else 0.70, 0.0, gz))

    # 1. Hip Joint Housing & Cylindrical Pivot Drum
    bm = bm_cylinder(0.155, 0.26, segs=24, axis='Y', bevel=0.017)
    o = add_mesh_obj(f"{name}_HipDrum", bm, mats["gunmetal"], leg, loc=(0.01, 0.0, 0.0))
    set_smooth_by_angle(o, 35)

    bm = bm_cylinder(0.090, 0.30, segs=20, axis='Y', bevel=0.011)
    o = add_mesh_obj(f"{name}_HipCap", bm, mats["dark_metal"], leg, loc=(0.01, 0.0, 0.0))
    set_smooth_by_angle(o, 35)

    # 2. Femur / Upper Leg Structural Beam (hip -> knee)
    bm = bm_box_between(p_hip + Vector((0.04, 0, 0.02)), p_knee, w=0.20, h=0.19, bevel=0.019)
    add_mesh_obj(f"{name}_FemurCore", bm, mats["gunmetal"], leg)

    for sy in (-1, 1):
        p1 = p_hip + Vector((0.09, sy * 0.106, 0.035))
        p2 = p_knee + Vector((-0.07, sy * 0.106, 0.0))
        bm = bm_box_between(p1, p2, w=0.020, h=0.125, bevel=0.004)
        add_mesh_obj(f"{name}_FemurHazard_{sy}", bm, mats["hazard"], leg, uv_scale=2.4)

    bm = bm_box_between(p_hip + Vector((0.08, 0, 0.115)), p_knee + Vector((-0.05, 0, 0.105)), w=0.17, h=0.062, bevel=0.013)
    add_mesh_obj(f"{name}_FemurCap", bm, mats["armor_white"], leg)

    # Recessed Underside Hydraulic Piston Actuator (beefier cylinder + chrome rod + clevis)
    p_hyd1 = p_hip + Vector((0.03, 0.0, -0.115))
    p_hyd2 = p_knee + Vector((-0.05, 0.0, -0.140))
    p_hyd_mid = p_hyd1.lerp(p_hyd2, 0.56)
    bm = bm_tube_between(p_hyd1, p_hyd_mid, 0.050, 0.050, segs=16)
    o = add_mesh_obj(f"{name}_FemurPistonCyl", bm, mats["dark_metal"], leg)
    set_smooth_by_angle(o, 35)
    bm = bm_tube_between(p_hyd_mid, p_hyd2, 0.027, 0.027, segs=16)
    o = add_mesh_obj(f"{name}_FemurPistonRod", bm, mats["chrome"], leg)
    set_smooth_by_angle(o, 35)

    # 3. Chunkier Knee Drum Pivot & Sculpted White/Blue Armored Knee Cap
    bm = bm_cylinder(0.146, 0.27, segs=24, axis='Y', bevel=0.016)
    o = add_mesh_obj(f"{name}_KneeDrum", bm, mats["gunmetal"], leg, loc=p_knee)
    set_smooth_by_angle(o, 35)

    bm = bm_cylinder(0.078, 0.305, segs=18, axis='Y', bevel=0.009)
    o = add_mesh_obj(f"{name}_KneeHub", bm, mats["dark_metal"], leg, loc=p_knee)
    set_smooth_by_angle(o, 35)

    bm = bm_beveled_box(0.27, 0.27, 0.23, bevel=0.026, taper_top=(0.82, 0.88))
    add_mesh_obj(f"{name}_KneeGuard", bm, mats["armor_white"], leg,
                 loc=p_knee + Vector((0.065, 0.0, 0.095)), rot=(0, math.radians(26), 0))

    bm = bm_beveled_box(0.145, 0.282, 0.095, bevel=0.011)
    add_mesh_obj(f"{name}_KneeBlueBand", bm, mats["armor_blue"], leg,
                 loc=p_knee + Vector((0.098, 0.0, 0.105)), rot=(0, math.radians(26), 0))

    # 4. Tibia / Lower Leg (Chunkier Armored Shin + Articulated Dark Joint Gap)
    shin_dir = (p_ankle - p_knee).normalized()
    bm = bm_box_between(p_knee + Vector((0.02, 0, -0.04)), p_ankle + Vector((0, 0, 0.04)), w=0.17, h=0.18, bevel=0.014)
    add_mesh_obj(f"{name}_ShinCore", bm, mats["dark_metal"], leg)

    p_s1 = p_knee.lerp(p_ankle, 0.07) + Vector((0.058, 0, 0.02))
    p_s2 = p_knee.lerp(p_ankle, 0.54) + Vector((0.050, 0, 0.01))
    p_s3 = p_knee.lerp(p_ankle, 0.90) + Vector((0.040, 0, 0.01))

    bm = bm_box_between(p_s1, p_s2, w=0.255, h=0.22, bevel=0.024)
    add_mesh_obj(f"{name}_ShinUpper", bm, mats["armor_white"], leg)

    # Chevron insignia + solid blue lower band plate on upper shin outer face
    bm = bmesh.new()
    pw, pl, pt = 0.205, 0.27, 0.024
    bmesh.ops.create_cube(bm, size=1.0)
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for v in bm.verts:
        v.co.x *= pt
        v.co.y *= pw
        v.co.z *= pl
    for f in bm.faces:
        for l in f.loops:
            u = (l.vert.co.y / pw) + 0.5
            v = (l.vert.co.z / pl) + 0.5
            l[uv_layer].uv = (u, v)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.004, segments=1, affect='EDGES', clamp_overlap=True)
    shin_pitch = math.atan2(p_ankle.x - p_knee.x, p_knee.z - p_ankle.z)
    plate_center = p_s1.lerp(p_s2, 0.5) + Vector((0.112, 0.0, 0.03))
    add_mesh_obj(f"{name}_ShinChevronPlate", bm, mats["armor_chevron"], leg,
                 loc=plate_center, rot=(0, -shin_pitch, 0), auto_uv=False)

    bm = bm_box_between(p_s2 + shin_dir * 0.045, p_s3, w=0.22, h=0.19, bevel=0.020)
    add_mesh_obj(f"{name}_ShinLower", bm, mats["armor_white"], leg)

    # Rear hydraulic piston behind shin
    p_sh1 = p_knee + Vector((-0.105, 0.0, -0.06))
    p_sh2 = p_ankle + Vector((-0.105, 0.0, 0.04))
    p_sh_mid = p_sh1.lerp(p_sh2, 0.55)
    bm = bm_tube_between(p_sh1, p_sh_mid, 0.043, 0.043, segs=14)
    o = add_mesh_obj(f"{name}_ShinPistonCyl", bm, mats["dark_metal"], leg)
    set_smooth_by_angle(o, 35)
    bm = bm_tube_between(p_sh_mid, p_sh2, 0.024, 0.024, segs=14)
    o = add_mesh_obj(f"{name}_ShinPistonRod", bm, mats["chrome"], leg)
    set_smooth_by_angle(o, 35)

    # 5. Heavy Stocky Ankle & Sculpted 4-Toed Mechanical Claw Foot
    bm = bm_cylinder(0.108, 0.23, segs=20, axis='Y', bevel=0.013)
    o = add_mesh_obj(f"{name}_AnkleDrum", bm, mats["gunmetal"], leg, loc=p_ankle)
    set_smooth_by_angle(o, 35)

    bm = bm_beveled_box(0.21, 0.21, 0.155, bevel=0.018, taper_top=(0.84, 0.84))
    add_mesh_obj(f"{name}_AnkleCollar", bm, mats["gunmetal"], leg, loc=p_foot + Vector((0, 0, 0.145)))

    bm = bm_cylinder(0.182, 0.105, segs=8, axis='Z', bevel=0.016)
    add_mesh_obj(f"{name}_FootHub", bm, mats["gunmetal"], leg, loc=p_foot + Vector((0, 0, 0.052)))

    toe_angles = [0, 82, -82, 180]
    toe_lens   = [0.19, 0.17, 0.17, 0.15]
    for ti, (ta, tl) in enumerate(zip(toe_angles, toe_lens)):
        rad = math.radians(ta)
        dx, dy = math.cos(rad), math.sin(rad)
        bm = bm_beveled_box(tl, 0.155, 0.098, bevel=0.017, taper_top=(0.74, 0.76))
        add_mesh_obj(f"{name}_Toe_{ti}", bm, mats["gunmetal"], leg,
                     loc=p_foot + Vector((dx * (0.115 + tl * 0.34), dy * (0.115 + tl * 0.34), 0.049)),
                     rot=(0, 0, rad))
        bm = bm_beveled_box(tl * 0.94, 0.138, 0.026, bevel=0.005)
        add_mesh_obj(f"{name}_ToeSole_{ti}", bm, mats["dark_metal"], leg,
                     loc=p_foot + Vector((dx * (0.115 + tl * 0.34), dy * (0.115 + tl * 0.34), 0.013)),
                     rot=(0, 0, rad))

    return leg


# ---------------------------------------------------------------------------
# Animations (Idle, Walk, Attack)
# ---------------------------------------------------------------------------
def build_animations(hull, turret, weapon, legs):
    scene = bpy.context.scene
    scene.render.fps = 24

    def record_action(name, keyframes_by_obj):
        for obj, frames in keyframes_by_obj.items():
            act = bpy.data.actions.new(name=f"{name}_{obj.name}")
            act.use_fake_user = True
            if not obj.animation_data:
                obj.animation_data_create()
            obj.animation_data.action = act
            for frame, props in frames:
                for prop, val in props.items():
                    setattr(obj, prop, val)
                    obj.keyframe_insert(data_path=prop, frame=frame)
            if frames:
                for prop, val in frames[0][1].items():
                    setattr(obj, prop, val)
            track = obj.animation_data.nla_tracks.new()
            track.name = name
            strip = track.strips.new(name, 1, act)
            strip.action_frame_start = 1
            obj.animation_data.action = None
        scene.frame_set(1)

    w_loc = tuple(weapon.location)
    w_rot = tuple(weapon.rotation_euler)
    h_loc = tuple(hull.location)
    t_rot = tuple(turret.rotation_euler)

    record_action("Idle", {
        hull: [
            (1,  {"location": h_loc}),
            (25, {"location": (h_loc[0], h_loc[1], h_loc[2] + 0.015)}),
            (49, {"location": h_loc}),
        ],
        turret: [
            (1,  {"rotation_euler": t_rot}),
            (25, {"rotation_euler": (t_rot[0], t_rot[1], t_rot[2] + math.radians(3.0))}),
            (49, {"rotation_euler": t_rot}),
        ],
    })

    walk_kf = {
        hull: [
            (1,  {"location": h_loc}),
            (13, {"location": (h_loc[0], h_loc[1], h_loc[2] + 0.025)}),
            (25, {"location": h_loc}),
        ]
    }
    for lname, leg in legs.items():
        r0 = tuple(leg.rotation_euler)
        phase = 1 if lname in ("LegFL", "LegRR") else -1
        walk_kf[leg] = [
            (1,  {"rotation_euler": r0}),
            (7,  {"rotation_euler": (r0[0], r0[1] - phase * math.radians(6), r0[2] + phase * math.radians(8))}),
            (13, {"rotation_euler": r0}),
            (19, {"rotation_euler": (r0[0], r0[1] + phase * math.radians(6), r0[2] - phase * math.radians(8))}),
            (25, {"rotation_euler": r0}),
        ]
    record_action("Walk", walk_kf)

    pitch = math.radians(22.5)
    recoil_d = 0.14
    w_rec = (w_loc[0] - recoil_d * math.cos(pitch), w_loc[1], w_loc[2] - recoil_d * math.sin(pitch))
    record_action("Attack", {
        weapon: [
            (1,  {"location": w_loc, "rotation_euler": w_rot}),
            (4,  {"location": w_rec, "rotation_euler": (w_rot[0], w_rot[1] - math.radians(2.5), w_rot[2])}),
            (18, {"location": w_loc, "rotation_euler": w_rot}),
        ],
        hull: [
            (1,  {"location": h_loc}),
            (5,  {"location": (h_loc[0] - 0.03, h_loc[1], h_loc[2] - 0.02)}),
            (18, {"location": h_loc}),
        ],
    })


# ---------------------------------------------------------------------------
# Join Meshes per Group + Native glTF Material Output 2K Cycles AO Bake
# ---------------------------------------------------------------------------
def join_group_meshes(empty_parent, keep_name):
    children = [o for o in bpy.data.objects if o.parent == empty_parent and o.type == 'MESH']
    if not children:
        return None
    bpy.ops.object.select_all(action='DESELECT')
    for o in children:
        o.select_set(True)
    bpy.context.view_layer.objects.active = children[0]
    if len(children) > 1:
        bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    joined.name = keep_name + "_Mesh"
    return joined


def get_or_create_gltf_ao_group():
    name = "glTF Material Output"
    if name in bpy.data.node_groups:
        return bpy.data.node_groups[name]
    ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
    ng.interface.new_socket(name="Occlusion", in_out='INPUT', socket_type='NodeSocketFloat')
    return ng


def bake_ao_into_materials(root, tex_dir, samples=48):
    mesh_objs = [o for o in bpy.data.objects if o.type == 'MESH']
    if not mesh_objs:
        return

    bpy.ops.object.select_all(action='DESELECT')
    for o in mesh_objs:
        o.select_set(True)
        if "UV_AO" not in o.data.uv_layers:
            o.data.uv_layers.new(name="UV_AO")
        o.data.uv_layers.active = o.data.uv_layers["UV_AO"]
    bpy.context.view_layer.objects.active = mesh_objs[0]

    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.006)
    bpy.ops.object.mode_set(mode='OBJECT')

    ao_img = bpy.data.images.new("Vulcan_AO_2K", width=2048, height=2048, alpha=False)
    ao_img.colorspace_settings.name = "Non-Color"
    dummy_img = bpy.data.images.new("DummyGlowBake", width=16, height=16, alpha=False)

    temp_nodes = []
    glow_dummy_nodes = []
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        nt = mat.node_tree
        node = nt.nodes.new("ShaderNodeTexImage")
        if mat.name == "Mat_AmberGlow":
            node.image = dummy_img
            nt.nodes.active = node
            glow_dummy_nodes.append((mat, node))
        else:
            node.image = ao_img
            nt.nodes.active = node
            temp_nodes.append((mat, node))

    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.render.bake.margin = 6
    scene.render.bake.use_clear = True

    bpy.ops.object.bake(type='AO')

    ao_path = os.path.join(tex_dir, "vulcan_ao_2k.png")
    ao_img.filepath_raw = ao_path
    ao_img.file_format = 'PNG'
    ao_img.save()

    for mat, node in glow_dummy_nodes:
        mat.node_tree.nodes.remove(node)

    gltf_ng = get_or_create_gltf_ao_group()
    for mat, node in temp_nodes:
        nt = mat.node_tree
        uv_node = nt.nodes.new("ShaderNodeUVMap")
        uv_node.uv_map = "UV_AO"
        nt.links.new(uv_node.outputs["UV"], node.inputs["Vector"])

        grp_node = nt.nodes.new("ShaderNodeGroup")
        grp_node.node_tree = gltf_ng
        nt.links.new(node.outputs["Color"], grp_node.inputs["Occlusion"])

    for o in mesh_objs:
        if "UVMap" in o.data.uv_layers:
            o.data.uv_layers.active = o.data.uv_layers["UVMap"]
            o.data.uv_layers["UVMap"].active_render = True


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    clear_scene()
    tex_paths = generate_textures(args.tex_dir)
    mats = build_materials(tex_paths)

    root = bpy.data.objects.new("VulcanRoot", None)
    bpy.context.collection.objects.link(root)

    hull = build_hull(root, mats)
    turret, weapon = build_turret_and_weapon(root, mats)

    # Planted heavy-walker quadruped stance matching ref/concept.png!
    legs = {}
    legs["LegFL"] = build_leg(root, "LegFL", Vector(( 0.32,  0.46, 0.66)),   52.0, mats, is_front=True)
    legs["LegFR"] = build_leg(root, "LegFR", Vector(( 0.32, -0.46, 0.66)),  -52.0, mats, is_front=True)
    legs["LegRL"] = build_leg(root, "LegRL", Vector((-0.40,  0.49, 0.68)),  120.0, mats, is_front=False)
    legs["LegRR"] = build_leg(root, "LegRR", Vector((-0.40, -0.49, 0.68)), -120.0, mats, is_front=False)

    bpy.context.view_layer.update()
    min_z = 1e9
    max_z = -1e9
    for o in bpy.data.objects:
        if o.type == 'MESH':
            for corner in o.bound_box:
                wc = o.matrix_world @ Vector(corner)
                min_z = min(min_z, wc.z)
                max_z = max(max_z, wc.z)
    if abs(min_z) > 1e-4:
        root.location.z -= min_z
        bpy.context.view_layer.update()
    print(f"VULCAN_BOUNDS_Z: min={min_z:.4f} (shifted to 0.0), height={max_z - min_z:.4f}")

    for grp, gname in [(hull, "Hull"), (turret, "Turret"), (weapon, "Weapon")] + [(legs[k], k) for k in ("LegFL", "LegFR", "LegRL", "LegRR")]:
        join_group_meshes(grp, gname)
    bpy.context.view_layer.update()

    if not args.fast:
        bake_ao_into_materials(root, args.tex_dir, samples=args.ao_samples)

    build_animations(hull, turret, weapon, legs)

    bpy.ops.export_scene.gltf(
        filepath=args.out,
        export_format='GLB',
        use_selection=False,
        export_apply=False,
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
        export_image_format='AUTO',
        export_animations=True,
        export_nla_strips=True,
        export_nla_strips_merged_animation_name="",
    )
    sz = os.path.getsize(args.out)
    print(f"EXPORTED: {args.out} ({sz:,} bytes / {sz/1048576:.2f} MiB)")


if __name__ == "__main__":
    main()
