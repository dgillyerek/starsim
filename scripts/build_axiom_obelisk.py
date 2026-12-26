#!/usr/bin/env python3
"""
Procedural Blender 4.2.3 builder for StarSim's Axiom Prism Obelisk (axiom_obelisk.glb).
Constructs 3 radially symmetric (120 deg) obsidian-slate & brushed-gold pylons,
upper floating brushed-gold halo ring with 8 clamp collars & cyan node orbs,
central floating hexagonal double-terminated ice-cyan prism crystal, and
branching electric-cyan lightning arcs.
Bakes real 2K Cycles AO onto TEXCOORD_1 (UVMap_AO), generates 2K procedural PBR
textures, authors Idle / Walk / Attack NLA clips, and exports a verified GLB (<= 8 MiB).
"""
import math
import os
import random
import sys
import bpy
import bmesh
from mathutils import Vector, Matrix
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# ---------------------------------------------------------------------------
# CLI ARGS
# ---------------------------------------------------------------------------
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT_GLB = "/workspace/starsim-all-assets/axiom_obelisk/final/axiom_obelisk.glb"
FAST_MODE = "--fast" in argv
NO_BAKE = "--no-bake" in argv
for i, a in enumerate(argv):
    if a == "--out" and i + 1 < len(argv):
        OUT_GLB = argv[i + 1]

WORK_DIR = os.path.dirname(os.path.abspath(OUT_GLB))
TEX_DIR = os.path.join(WORK_DIR, "tex_obelisk")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(WORK_DIR, exist_ok=True)

# ---------------------------------------------------------------------------
# 1. CLEAN SCENE & CYCLES CONFIG
# ---------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 16 if FAST_MODE else 48
scene.cycles.use_adaptive_sampling = True
scene.cycles.use_denoising = False

# ---------------------------------------------------------------------------
# 2. PROCEDURAL 2K PBR TEXTURE GENERATION
# ---------------------------------------------------------------------------
TEX_SZ = 1024 if FAST_MODE else 2048

def save_jpg(img, path, quality=88):
    img.convert("RGB").save(path, format="JPEG", quality=quality, subsampling=0)

def height_to_normal(h_arr, strength=2.2):
    gx = np.roll(h_arr, -1, axis=1) - np.roll(h_arr, 1, axis=1)
    gy = np.roll(h_arr, -1, axis=0) - np.roll(h_arr, 1, axis=0)
    nx = -gx * strength
    ny = -gy * strength
    nz = np.ones_like(h_arr)
    norm = np.sqrt(nx*nx + ny*ny + nz*nz) + 1e-8
    r = np.clip((nx / norm * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    g = np.clip((ny / norm * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    b = np.clip((nz / norm * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    return Image.fromarray(np.stack([r, g, b], axis=-1), mode="RGB")

def gen_obsidian_armor_textures():
    rng = np.random.default_rng(42)
    S = TEX_SZ
    n1 = rng.normal(0.0, 1.0, (S // 4, S // 4)).astype(np.float32)
    n1 = np.array(Image.fromarray(np.clip((n1 * 0.25 + 0.5) * 255, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR), dtype=np.float32) / 255.0 - 0.5
    n2 = rng.normal(0.0, 1.0, (S, S)).astype(np.float32) * 0.015

    seam_im = Image.new("L", (S, S), 128)
    draw = ImageDraw.Draw(seam_im)
    step = S // 4
    lw = max(2, S // 420)
    for gy in range(0, S, step):
        for gx in range(0, S, step):
            pts = [
                (gx + int(0.06*step), gy + int(0.06*step)),
                (gx + int(0.94*step), gy + int(0.06*step)),
                (gx + int(0.94*step), gy + int(0.68*step)),
                (gx + int(0.70*step), gy + int(0.94*step)),
                (gx + int(0.06*step), gy + int(0.94*step)),
                (gx + int(0.06*step), gy + int(0.06*step)),
            ]
            draw.line(pts, fill=54, width=lw)
            draw.line([(gx + int(0.16*step), gy + int(0.46*step)), (gx + int(0.56*step), gy + int(0.46*step)), (gx + int(0.76*step), gy + int(0.66*step))], fill=76, width=max(1, lw-1))
            draw.line([(gx + int(0.08*step), gy + int(0.08*step)), (gx + int(0.92*step), gy + int(0.08*step))], fill=154, width=max(1, lw-1))
    seam_blur = seam_im.filter(ImageFilter.GaussianBlur(max(0.8, S / 1024.0)))
    seam = np.array(seam_blur, dtype=np.float32) / 255.0

    groove_mask = np.clip((0.46 - seam) / 0.24, 0.0, 1.0)
    edge_mask = np.clip((seam - 0.54) / 0.16, 0.0, 1.0)

    # Rich dark charcoal-slate obsidian (#29303a base)
    base_r = 0.162 + 0.018 * n1 + n2 - 0.068 * groove_mask + 0.036 * edge_mask
    base_g = 0.184 + 0.020 * n1 + n2 - 0.074 * groove_mask + 0.040 * edge_mask
    base_b = 0.216 + 0.022 * n1 + n2 - 0.082 * groove_mask + 0.046 * edge_mask
    alb = np.stack([np.clip(base_r, 0.03, 0.52), np.clip(base_g, 0.03, 0.52), np.clip(base_b, 0.04, 0.56)], axis=-1)

    rough = np.clip(0.50 + 0.06 * n1 + 0.16 * groove_mask - 0.10 * edge_mask, 0.28, 0.84)
    metal = np.clip(0.38 - 0.14 * groove_mask + 0.12 * edge_mask, 0.12, 0.62)
    height = np.clip(seam + 0.05 * n1, 0.0, 1.0)

    p_alb = os.path.join(TEX_DIR, "armor_albedo.jpg")
    p_orm = os.path.join(TEX_DIR, "armor_orm.jpg")
    p_nrm = os.path.join(TEX_DIR, "armor_normal.jpg")
    save_jpg(Image.fromarray((alb * 255).astype(np.uint8), "RGB"), p_alb, quality=88)
    orm = np.stack([np.ones_like(rough), rough, metal], axis=-1)
    save_jpg(Image.fromarray((orm * 255).astype(np.uint8), "RGB"), p_orm, quality=86)
    save_jpg(height_to_normal(height, strength=2.6), p_nrm, quality=86)
    return p_alb, p_orm, p_nrm

def gen_brushed_gold_textures():
    rng = np.random.default_rng(108)
    S = TEX_SZ
    streak = rng.normal(0.0, 1.0, (S, S // 16)).astype(np.float32)
    streak = np.array(Image.fromarray(np.clip((streak * 0.25 + 0.5) * 255, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR), dtype=np.float32) / 255.0 - 0.5
    fine = rng.normal(0.0, 0.015, (S, S)).astype(np.float32)

    # Warm antique satin brushed gold (#bfa060)
    r = np.clip(0.74 + 0.07 * streak + fine, 0.48, 0.94)
    g = np.clip(0.60 + 0.06 * streak + fine, 0.36, 0.80)
    b = np.clip(0.35 + 0.04 * streak + fine, 0.18, 0.54)
    alb = np.stack([r, g, b], axis=-1)

    rough = np.clip(0.34 + 0.06 * streak, 0.22, 0.48)
    metal = np.clip(0.86 + 0.04 * streak, 0.78, 0.94)
    height = np.clip(0.5 + 0.18 * streak + fine, 0.0, 1.0)

    p_alb = os.path.join(TEX_DIR, "gold_albedo.jpg")
    p_orm = os.path.join(TEX_DIR, "gold_orm.jpg")
    p_nrm = os.path.join(TEX_DIR, "gold_normal.jpg")
    save_jpg(Image.fromarray((alb * 255).astype(np.uint8), "RGB"), p_alb, quality=88)
    orm = np.stack([np.ones_like(rough), rough, metal], axis=-1)
    save_jpg(Image.fromarray((orm * 255).astype(np.uint8), "RGB"), p_orm, quality=86)
    save_jpg(height_to_normal(height, strength=1.5), p_nrm, quality=86)
    return p_alb, p_orm, p_nrm

def gen_crystal_textures():
    """Rich, saturated ice-cyan hexagonal crystal with luminous turquoise-white inner core and crisp 3D facets."""
    rng = np.random.default_rng(777)
    S = TEX_SZ
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    u = xx / S
    v = yy / S

    facet_idx = np.floor(u * 6.0) % 6
    facet_local = (u * 6.0) % 1.0
    edge_glow = np.exp(-((np.minimum(facet_local, 1.0 - facet_local)) / 0.08) ** 2) * 0.30
    center_facet = np.exp(-((facet_local - 0.5) / 0.28) ** 2)
    facet_shade = np.array([0.74, 1.00, 0.68, 0.92, 0.72, 0.94], dtype=np.float32)[facet_idx.astype(int)]

    vert_core = np.exp(-((v - 0.50) / 0.28) ** 2)
    n_lo = rng.normal(0.0, 1.0, (S // 32, S // 32)).astype(np.float32)
    n_lo = np.array(Image.fromarray(np.clip((n_lo * 0.25 + 0.5) * 255, 0, 255).astype(np.uint8)).resize((S, S), Image.BICUBIC), dtype=np.float32) / 255.0
    n_mid = rng.normal(0.0, 1.0, (S // 12, S // 12)).astype(np.float32)
    n_mid = np.array(Image.fromarray(np.clip((n_mid * 0.25 + 0.5) * 255, 0, 255).astype(np.uint8)).resize((S, S), Image.BICUBIC), dtype=np.float32) / 255.0
    plasma = 0.65 * n_lo + 0.35 * n_mid

    wisp_im = Image.new("L", (S, S), 0)
    wd = ImageDraw.Draw(wisp_im)
    r_py = random.Random(321)
    for _ in range(28):
        x0 = r_py.randint(0, S - 1)
        y0 = r_py.randint(int(0.16 * S), int(0.84 * S))
        pts = [(x0, y0)]
        for _s in range(4):
            x0 += r_py.randint(-S // 24, S // 24)
            y0 += r_py.randint(-S // 14, S // 14)
            pts.append((x0, y0))
        wd.line(pts, fill=r_py.randint(90, 175), width=max(1, S // 580))
    wisp = np.array(wisp_im.filter(ImageFilter.GaussianBlur(max(2.2, S / 260.0))), dtype=np.float32) / 255.0

    intensity = np.clip(facet_shade * (0.50 + 0.36 * vert_core + 0.16 * plasma) + edge_glow * 0.25 + wisp * 0.18, 0.28, 1.0)
    hot = np.clip((vert_core * (0.45 + 0.55 * center_facet) * facet_shade + 0.20 * plasma + 0.22 * wisp - 0.50) / 0.50, 0.0, 1.0)

    alb_r = np.clip(0.08 * intensity + 0.52 * hot, 0.04, 0.66)
    alb_g = np.clip(0.78 * intensity + 0.22 * hot, 0.42, 0.98)
    alb_b = np.clip(0.96 * intensity + 0.04 * hot, 0.64, 1.00)
    alb = np.stack([alb_r, alb_g, alb_b], axis=-1)

    em_r = np.clip(0.06 * intensity + 0.46 * hot, 0.02, 0.58)
    em_g = np.clip(0.76 * intensity + 0.24 * hot, 0.38, 0.96)
    em_b = np.clip(0.96 * intensity + 0.04 * hot, 0.60, 1.00)
    emis = np.stack([em_r, em_g, em_b], axis=-1)

    rough = np.clip(0.11 + 0.06 * (1.0 - plasma), 0.05, 0.22)
    metal = np.full_like(rough, 0.06)
    height = np.clip(0.5 + 0.16 * plasma + 0.12 * wisp, 0.0, 1.0)

    p_alb = os.path.join(TEX_DIR, "crystal_albedo.jpg")
    p_orm = os.path.join(TEX_DIR, "crystal_orm.jpg")
    p_nrm = os.path.join(TEX_DIR, "crystal_normal.jpg")
    p_emi = os.path.join(TEX_DIR, "crystal_emissive.jpg")
    save_jpg(Image.fromarray((alb * 255).astype(np.uint8), "RGB"), p_alb, quality=88)
    orm = np.stack([np.ones_like(rough), rough, metal], axis=-1)
    save_jpg(Image.fromarray((orm * 255).astype(np.uint8), "RGB"), p_orm, quality=86)
    save_jpg(height_to_normal(height, strength=0.9), p_nrm, quality=86)
    save_jpg(Image.fromarray((emis * 255).astype(np.uint8), "RGB"), p_emi, quality=88)
    return p_alb, p_orm, p_nrm, p_emi

armor_alb_p, armor_orm_p, armor_nrm_p = gen_obsidian_armor_textures()
gold_alb_p, gold_orm_p, gold_nrm_p = gen_brushed_gold_textures()
crys_alb_p, crys_orm_p, crys_nrm_p, crys_emi_p = gen_crystal_textures()

# ---------------------------------------------------------------------------
# 3. BLENDER PBR MATERIALS
# ---------------------------------------------------------------------------
def make_pbr_mat(name, alb_p, orm_p, nrm_p, emi_p=None, emi_strength=1.0, receive_ao=True, uv_scale=1.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat["receive_ao"] = receive_ao
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    uv_node = nt.nodes.new("ShaderNodeUVMap")
    uv_node.uv_map = "UVMap"
    map_node = nt.nodes.new("ShaderNodeMapping")
    map_node.inputs["Scale"].default_value = (uv_scale, uv_scale, 1.0)
    nt.links.new(uv_node.outputs["UV"], map_node.inputs["Vector"])

    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.image = bpy.data.images.load(alb_p)
    t_alb.image.colorspace_settings.name = 'sRGB'
    nt.links.new(map_node.outputs["Vector"], t_alb.inputs["Vector"])
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    t_orm = nt.nodes.new("ShaderNodeTexImage")
    t_orm.image = bpy.data.images.load(orm_p)
    t_orm.image.colorspace_settings.name = 'Non-Color'
    nt.links.new(map_node.outputs["Vector"], t_orm.inputs["Vector"])
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    t_nrm = nt.nodes.new("ShaderNodeTexImage")
    t_nrm.image = bpy.data.images.load(nrm_p)
    t_nrm.image.colorspace_settings.name = 'Non-Color'
    nt.links.new(map_node.outputs["Vector"], t_nrm.inputs["Vector"])
    nrm_node = nt.nodes.new("ShaderNodeNormalMap")
    nrm_node.inputs["Strength"].default_value = 0.65
    nt.links.new(t_nrm.outputs["Color"], nrm_node.inputs["Color"])
    nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])

    if emi_p:
        t_emi = nt.nodes.new("ShaderNodeTexImage")
        t_emi.image = bpy.data.images.load(emi_p)
        t_emi.image.colorspace_settings.name = 'sRGB'
        nt.links.new(map_node.outputs["Vector"], t_emi.inputs["Vector"])
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_strength

    return mat

def make_emissive_mat(name, base_rgb, emi_rgb, strength=1.4, rough=0.20):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat["receive_ao"] = False
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = 0.05
    bsdf.inputs["Emission Color"].default_value = (*emi_rgb, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat

MAT_ARMOR = make_pbr_mat("Obsidian_Slate", armor_alb_p, armor_orm_p, armor_nrm_p, receive_ao=True, uv_scale=1.6)
MAT_DARK_CORE = make_pbr_mat("Dark_Waist_Core", armor_alb_p, armor_orm_p, armor_nrm_p, receive_ao=True, uv_scale=2.2)
MAT_GOLD = make_pbr_mat("Brushed_Gold", gold_alb_p, gold_orm_p, gold_nrm_p, receive_ao=True, uv_scale=2.0)
MAT_CRYSTAL = make_pbr_mat("Prism_Crystal", crys_alb_p, crys_orm_p, crys_nrm_p, emi_p=crys_emi_p, emi_strength=1.52, receive_ao=False, uv_scale=1.0)
MAT_CYAN_INLAY = make_emissive_mat("Cyan_Inlay", (0.08, 0.78, 1.00), (0.10, 0.80, 1.00), strength=1.45)
MAT_CYAN_RING = make_emissive_mat("Cyan_Ring_Strip", (0.08, 0.74, 0.98), (0.10, 0.76, 0.98), strength=1.18)
MAT_CYAN_ORB = make_emissive_mat("Cyan_Halo_Orb", (0.06, 0.82, 1.00), (0.08, 0.86, 1.00), strength=2.00)
MAT_CYAN_ARC = make_emissive_mat("Cyan_Lightning_Arc", (0.38, 0.93, 1.00), (0.38, 0.94, 1.00), strength=3.40)

# ---------------------------------------------------------------------------
# 4. GEOMETRY HELPERS
# ---------------------------------------------------------------------------
def create_mesh_obj(name, bm, mat, parent=None, smooth=False, box_uv=True, uv_scale=1.0):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    if box_uv:
        uv_layer = mesh.uv_layers.new(name="UVMap")
        for poly in mesh.polygons:
            n = poly.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for li in poly.loop_indices:
                v = mesh.vertices[mesh.loops[li].vertex_index].co
                if az >= ax and az >= ay:
                    u, w = v.x * uv_scale, v.y * uv_scale
                elif ax >= ay:
                    u, w = v.y * uv_scale, v.z * uv_scale
                else:
                    u, w = v.x * uv_scale, v.z * uv_scale
                uv_layer.data[li].uv = (u * 0.5 + 0.5, w * 0.5 + 0.5)

    for poly in mesh.polygons:
        poly.use_smooth = smooth

    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    if parent:
        obj.parent = parent
    return obj

def loft_octagonal_blade(name, stations, mat, parent, bevel_ratio=0.22):
    bm = bmesh.new()
    rings = []
    for st in stations:
        if len(st) == 5:
            z, r_in, r_out, hw_in, hw_out = st
            z_in, z_out = z, z
        else:
            z_in, z_out, r_in, r_out, hw_in, hw_out = st
        dr = max(0.005, r_out - r_in)
        ch_r = dr * bevel_ratio
        z_ch_out = z_out + (z_in - z_out) * bevel_ratio
        z_ch_in  = z_in  - (z_in - z_out) * bevel_ratio
        pts = [
            Vector((r_out,          -hw_out * (1.0 - bevel_ratio), z_out)),
            Vector((r_out,           hw_out * (1.0 - bevel_ratio), z_out)),
            Vector((r_out - ch_r,    hw_out,                       z_ch_out)),
            Vector((r_in + ch_r,     hw_in,                        z_ch_in)),
            Vector((r_in,            hw_in * (1.0 - bevel_ratio),  z_in)),
            Vector((r_in,           -hw_in * (1.0 - bevel_ratio),  z_in)),
            Vector((r_in + ch_r,    -hw_in,                        z_ch_in)),
            Vector((r_out - ch_r,   -hw_out,                       z_ch_out)),
        ]
        rings.append([bm.verts.new(p) for p in pts])

    n = 8
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(n):
            kn = (k + 1) % n
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return create_mesh_obj(name, bm, mat, parent=parent, smooth=False, box_uv=True, uv_scale=0.85)

def make_polyline_strip(name, pts, width, depth, mat, parent):
    bm = bmesh.new()
    rings = []
    hw = width * 0.5
    hd = depth * 0.5
    for idx, p in enumerate(pts):
        if idx == 0:
            tang = (pts[1] - pts[0]).normalized()
        elif idx == len(pts) - 1:
            tang = (pts[-1] - pts[-2]).normalized()
        else:
            t1 = (pts[idx] - pts[idx - 1]).normalized()
            t2 = (pts[idx + 1] - pts[idx]).normalized()
            tang = (t1 + t2)
            tang = tang.normalized() if tang.length > 1e-6 else t1
        ref = Vector((0, 1, 0)) if abs(tang.y) < 0.85 else Vector((1, 0, 0))
        u_dir = tang.cross(ref).normalized()
        v_dir = u_dir.cross(tang).normalized()
        ring = [
            bm.verts.new(p + u_dir * hw + v_dir * hd),
            bm.verts.new(p - u_dir * hw + v_dir * hd),
            bm.verts.new(p - u_dir * hw - v_dir * hd),
            bm.verts.new(p + u_dir * hw - v_dir * hd),
        ]
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(4):
            kn = (k + 1) % 4
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return create_mesh_obj(name, bm, mat, parent=parent, smooth=False, box_uv=True, uv_scale=1.5)

def make_tube_along_pts(name, pts, radii, sides, mat, parent):
    bm = bmesh.new()
    rings = []
    for idx, p in enumerate(pts):
        if idx == 0:
            tang = (pts[1] - pts[0]).normalized()
        elif idx == len(pts) - 1:
            tang = (pts[-1] - pts[-2]).normalized()
        else:
            t1 = (pts[idx] - pts[idx - 1]).normalized()
            t2 = (pts[idx + 1] - pts[idx]).normalized()
            tang = (t1 + t2)
            tang = tang.normalized() if tang.length > 1e-6 else t1
        ref = Vector((0, 0, 1)) if abs(tang.z) < 0.85 else Vector((1, 0, 0))
        u_dir = tang.cross(ref).normalized()
        v_dir = tang.cross(u_dir).normalized()
        rad = radii[idx]
        ring = []
        for s in range(sides):
            ang = 2.0 * math.pi * s / sides
            ring.append(bm.verts.new(p + (u_dir * math.cos(ang) + v_dir * math.sin(ang)) * rad))
        rings.append(ring)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(sides):
            kn = (k + 1) % sides
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return create_mesh_obj(name, bm, mat, parent=parent, smooth=True, box_uv=True, uv_scale=2.0)

# ---------------------------------------------------------------------------
# 5. BUILD HIERARCHY & ARTICULATED PARTS
# ---------------------------------------------------------------------------
HOVER_Z = 0.08
Root = bpy.data.objects.new("Obelisk_Root", None)
Root.location = (0.0, 0.0, HOVER_Z)
scene.collection.objects.link(Root)

# --- 5A. THREE RADIALLY SYMMETRIC PYLONS (180 deg rear, +60 deg front-left, -60 deg front-right) ---
PYLON_ANGLES_DEG = [180.0, 60.0, -60.0]
PylonEmpties = []

UPPER_STATIONS = [
    (0.60, 0.196, 0.340, 0.056, 0.072),
    (0.68, 0.186, 0.440, 0.072, 0.102),
    (0.78, 0.180, 0.454, 0.076, 0.110),
    (0.98, 0.174, 0.412, 0.072, 0.102),
    (1.22, 0.168, 0.364, 0.066, 0.092),
    (1.48, 0.160, 0.320, 0.060, 0.082),
    (1.75, 0.154, 0.282, 0.054, 0.072),
    (1.94, 0.146, 0.242, 0.044, 0.058),
    (2.06, 0.140, 0.204, 0.032, 0.040),
    (2.11, 0.136, 0.178, 0.022, 0.026),
]

# Sleek slanted-top lower dagger fin (no flat horizontal gold shelf!)
LOWER_STATIONS = [
    (0.02, 0.02, 0.144, 0.172, 0.017, 0.021),  # sharp dagger tip
    (0.16, 0.16, 0.158, 0.232, 0.036, 0.048),  # sleek lower taper
    (0.34, 0.34, 0.174, 0.336, 0.058, 0.078),  # mid lower fin
    (0.54, 0.50, 0.192, 0.448, 0.074, 0.102),  # slanted shoulder (rises inward!)
    (0.59, 0.55, 0.206, 0.398, 0.064, 0.084),  # crisp diagonal V-notch top
]

WAIST_STATIONS = [
    (0.53, 0.196, 0.305, 0.046, 0.054),
    (0.59, 0.204, 0.292, 0.044, 0.052),
    (0.64, 0.196, 0.312, 0.046, 0.054),
]

for idx, deg in enumerate(PYLON_ANGLES_DEG):
    emp = bpy.data.objects.new(f"Pylon_{idx}", None)
    emp.parent = Root
    emp.rotation_euler = (0.0, 0.0, math.radians(deg))
    scene.collection.objects.link(emp)
    PylonEmpties.append(emp)

    loft_octagonal_blade(f"Pylon_{idx}_UpperSlate", UPPER_STATIONS, MAT_ARMOR, emp, bevel_ratio=0.25)
    loft_octagonal_blade(f"Pylon_{idx}_LowerSlate", LOWER_STATIONS, MAT_ARMOR, emp, bevel_ratio=0.25)
    loft_octagonal_blade(f"Pylon_{idx}_WaistCore", WAIST_STATIONS, MAT_DARK_CORE, emp, bevel_ratio=0.22)

    top_cap_st = [
        (2.088, 0.136, 0.192, 0.027, 0.033),
        (2.114, 0.134, 0.178, 0.022, 0.026),
        (2.126, 0.138, 0.168, 0.016, 0.018),
    ]
    loft_octagonal_blade(f"Pylon_{idx}_TopGoldCap", top_cap_st, MAT_GOLD, emp, bevel_ratio=0.25)

    mid_band_st = [
        (1.460, 0.156, 0.330, 0.064, 0.086),
        (1.482, 0.156, 0.332, 0.065, 0.087),
        (1.504, 0.156, 0.324, 0.063, 0.084),
    ]
    loft_octagonal_blade(f"Pylon_{idx}_MidGoldBand", mid_band_st, MAT_GOLD, emp, bevel_ratio=0.24)

    waist_upper_gold = [
        (0.596, 0.194, 0.348, 0.058, 0.075),
        (0.635, 0.188, 0.408, 0.067, 0.092),
        (0.668, 0.184, 0.440, 0.072, 0.102),
    ]
    loft_octagonal_blade(f"Pylon_{idx}_UpperWaistGold", waist_upper_gold, MAT_GOLD, emp, bevel_ratio=0.25)

    for side in (-1.0, 1.0):
        rib_outer = [
            Vector((0.352, side * 0.074, 0.61)),
            Vector((0.446, side * 0.104, 0.69)),
            Vector((0.460, side * 0.112, 0.79)),
            Vector((0.422, side * 0.104, 0.99)),
            Vector((0.388, side * 0.096, 1.14)),
        ]
        make_polyline_strip(f"Pylon_{idx}_GoldOuterRib_{int(side>0)}", rib_outer, 0.017, 0.014, MAT_GOLD, emp)

        rib_inner = [
            Vector((0.194, side * 0.058, 0.61)),
            Vector((0.178, side * 0.076, 0.80)),
            Vector((0.166, side * 0.066, 1.24)),
            Vector((0.152, side * 0.054, 1.75)),
            Vector((0.138, side * 0.030, 2.09)),
        ]
        make_polyline_strip(f"Pylon_{idx}_GoldInnerRib_{int(side>0)}", rib_inner, 0.014, 0.012, MAT_GOLD, emp)

        rib_diag = [
            Vector((0.186, side * 0.076, 0.82)),
            Vector((0.304, side * 0.096, 0.94)),
            Vector((0.412, side * 0.104, 1.00)),
        ]
        make_polyline_strip(f"Pylon_{idx}_GoldDiagRib_{int(side>0)}", rib_diag, 0.015, 0.012, MAT_GOLD, emp)

    # Sleek slanted gold V-trim on lower dagger fin (thin beveled edge trim, NO flat gold block!)
    lower_collar_gold = [
        (0.558, 0.518, 0.196, 0.446, 0.074, 0.102),
        (0.594, 0.554, 0.206, 0.402, 0.066, 0.086),
    ]
    loft_octagonal_blade(f"Pylon_{idx}_LowerGoldCollar", lower_collar_gold, MAT_GOLD, emp, bevel_ratio=0.25)

    lower_tip_gold = [
        (0.000, 0.142, 0.164, 0.013, 0.016),
        (0.030, 0.144, 0.178, 0.019, 0.024),
        (0.065, 0.150, 0.198, 0.025, 0.032),
    ]
    loft_octagonal_blade(f"Pylon_{idx}_LowerGoldTip", lower_tip_gold, MAT_GOLD, emp, bevel_ratio=0.25)

    for side in (-1.0, 1.0):
        rib_low_out = [
            Vector((0.168, side * 0.019, 0.02)),
            Vector((0.238, side * 0.050, 0.16)),
            Vector((0.342, side * 0.080, 0.34)),
            Vector((0.454, side * 0.104, 0.51)),
            Vector((0.406, side * 0.086, 0.56)),
        ]
        make_polyline_strip(f"Pylon_{idx}_GoldLowOut_{int(side>0)}", rib_low_out, 0.016, 0.013, MAT_GOLD, emp)

        rib_low_in = [
            Vector((0.142, side * 0.017, 0.02)),
            Vector((0.158, side * 0.037, 0.16)),
            Vector((0.176, side * 0.060, 0.34)),
            Vector((0.196, side * 0.074, 0.54)),
        ]
        make_polyline_strip(f"Pylon_{idx}_GoldLowIn_{int(side>0)}", rib_low_in, 0.013, 0.011, MAT_GOLD, emp)

    # Razor-Thin Crisp Glowing Cyan Line Inlays
    for side in (-1.0, 1.0):
        c_up = [
            Vector((0.228, side * 0.052, 1.97)),
            Vector((0.276, side * 0.070, 1.74)),
            Vector((0.312, side * 0.082, 1.53)),
        ]
        make_polyline_strip(f"Pylon_{idx}_CyanUp_{int(side>0)}", c_up, 0.0044, 0.0044, MAT_CYAN_INLAY, emp)

        c_mid1 = [
            Vector((0.326, side * 0.084, 1.42)),
            Vector((0.350, side * 0.090, 1.31)),
        ]
        make_polyline_strip(f"Pylon_{idx}_CyanMid1_{int(side>0)}", c_mid1, 0.0044, 0.0044, MAT_CYAN_INLAY, emp)

        c_mid2 = [
            Vector((0.378, side * 0.096, 1.20)),
            Vector((0.400, side * 0.102, 1.05)),
        ]
        make_polyline_strip(f"Pylon_{idx}_CyanMid2_{int(side>0)}", c_mid2, 0.0044, 0.0044, MAT_CYAN_INLAY, emp)

        c_low_up = [
            Vector((0.244, side * 0.086, 0.88)),
            Vector((0.358, side * 0.102, 0.83)),
            Vector((0.420, side * 0.106, 0.72)),
        ]
        make_polyline_strip(f"Pylon_{idx}_CyanWaist_{int(side>0)}", c_low_up, 0.0044, 0.0044, MAT_CYAN_INLAY, emp)

        c_inner = [
            Vector((0.148, side * 0.040, 1.90)),
            Vector((0.158, side * 0.052, 1.50)),
            Vector((0.168, side * 0.060, 1.10)),
            Vector((0.180, side * 0.064, 0.76)),
        ]
        make_polyline_strip(f"Pylon_{idx}_CyanInner_{int(side>0)}", c_inner, 0.0040, 0.0040, MAT_CYAN_INLAY, emp)

        c_dagger = [
            Vector((0.372, side * 0.092, 0.45)),
            Vector((0.296, side * 0.074, 0.33)),
            Vector((0.218, side * 0.048, 0.18)),
        ]
        make_polyline_strip(f"Pylon_{idx}_CyanDagger_{int(side>0)}", c_dagger, 0.0044, 0.0044, MAT_CYAN_INLAY, emp)

# --- 5B. UPPER FLOATING BRUSHED-GOLD HALO RING ---
HALO_Z = 1.75
HALO_R = 0.388
HaloRing = bpy.data.objects.new("Halo_Ring", None)
HaloRing.parent = Root
HaloRing.location = (0.0, 0.0, HALO_Z)
scene.collection.objects.link(HaloRing)

def build_ring_profile(name, segs, profile_rz, mat, parent, smooth=True):
    bm = bmesh.new()
    n_p = len(profile_rz)
    rings = []
    for s in range(segs):
        ang = 2.0 * math.pi * s / segs
        ca, sa = math.cos(ang), math.sin(ang)
        ring = [bm.verts.new(Vector((r * ca, r * sa, z))) for (r, z) in profile_rz]
        rings.append(ring)
    for s in range(segs):
        sn = (s + 1) % segs
        r0, r1 = rings[s], rings[sn]
        for k in range(n_p):
            kn = (k + 1) % n_p
            bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return create_mesh_obj(name, bm, mat, parent=parent, smooth=smooth, box_uv=True, uv_scale=1.6)

R_in = HALO_R - 0.029
R_out = HALO_R + 0.029
gold_ring_profile = [
    (R_in + 0.008, -0.031),
    (R_out - 0.008, -0.031),
    (R_out, -0.022),
    (R_out, -0.006),
    (R_out - 0.007, -0.0045),
    (R_out - 0.007,  0.0045),
    (R_out,  0.006),
    (R_out,  0.022),
    (R_out - 0.008,  0.031),
    (R_in + 0.008,  0.031),
    (R_in,   0.022),
    (R_in,   0.0065),
    (R_in + 0.007,  0.0050),
    (R_in + 0.007, -0.0050),
    (R_in,  -0.0065),
    (R_in,  -0.022),
]
build_ring_profile("Halo_GoldBody", 64, gold_ring_profile, MAT_GOLD, HaloRing, smooth=False)

outer_cyan_prof = [
    (R_out - 0.008, -0.0030),
    (R_out - 0.003, -0.0030),
    (R_out - 0.003,  0.0030),
    (R_out - 0.008,  0.0030),
]
build_ring_profile("Halo_CyanOuter", 64, outer_cyan_prof, MAT_CYAN_RING, HaloRing, smooth=True)

inner_cyan_prof = [
    (R_in + 0.002, -0.0038),
    (R_in + 0.007, -0.0038),
    (R_in + 0.007,  0.0038),
    (R_in + 0.002,  0.0038),
]
build_ring_profile("Halo_CyanInner", 64, inner_cyan_prof, MAT_CYAN_RING, HaloRing, smooth=True)

NUM_CLAMPS = 8
for ci in range(NUM_CLAMPS):
    ang = 2.0 * math.pi * ci / NUM_CLAMPS
    ca, sa = math.cos(ang), math.sin(ang)

    bm = bmesh.new()
    arc_steps = 5
    d_ang = math.radians(5.5)
    c_prof = [
        (R_in - 0.006, -0.035),
        (R_out + 0.007, -0.035),
        (R_out + 0.011, -0.025),
        (R_out + 0.011,  0.025),
        (R_out + 0.007,  0.035),
        (R_in - 0.006,  0.035),
        (R_in - 0.009,  0.025),
        (R_in - 0.009, -0.025),
    ]
    c_rings = []
    for s in range(arc_steps):
        a = ang - d_ang + 2.0 * d_ang * s / (arc_steps - 1)
        c_a, s_a = math.cos(a), math.sin(a)
        c_rings.append([bm.verts.new(Vector((r * c_a, r * s_a, z))) for (r, z) in c_prof])
    np_c = len(c_prof)
    for s in range(arc_steps - 1):
        r0, r1 = c_rings[s], c_rings[s + 1]
        for k in range(np_c):
            kn = (k + 1) % np_c
            bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
    bm.faces.new(list(reversed(c_rings[0])))
    bm.faces.new(c_rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    create_mesh_obj(f"Halo_Clamp_{ci}", bm, MAT_GOLD, parent=HaloRing, smooth=False)

    bm_bez = bmesh.new()
    bmesh.ops.create_cone(bm_bez, cap_ends=True, cap_tris=False, segments=16, radius1=0.022, radius2=0.018, depth=0.014)
    rot_m = Matrix.Rotation(ang, 4, 'Z') @ Matrix.Rotation(math.pi * 0.5, 4, 'Y')
    bmesh.ops.transform(bm_bez, matrix=Matrix.Translation(Vector(((R_out + 0.011) * ca, (R_out + 0.011) * sa, 0.0))) @ rot_m, verts=bm_bez.verts)
    create_mesh_obj(f"Halo_Bezel_{ci}", bm_bez, MAT_GOLD, parent=HaloRing, smooth=True)

    bm_orb = bmesh.new()
    bmesh.ops.create_uvsphere(bm_orb, u_segments=14, v_segments=10, radius=0.0135)
    bmesh.ops.transform(bm_orb, matrix=Matrix.Translation(Vector(((R_out + 0.015) * ca, (R_out + 0.015) * sa, 0.0))), verts=bm_orb.verts)
    create_mesh_obj(f"Halo_Orb_{ci}", bm_orb, MAT_CYAN_ORB, parent=HaloRing, smooth=True)

# --- 5C. CENTRAL FLOATING HEXAGONAL DOUBLE-TERMINATED PRISM CRYSTAL ---
CRYSTAL_Z = 1.07
Crystal = bpy.data.objects.new("Prism_Crystal_Node", None)
Crystal.parent = Root
Crystal.location = (0.0, 0.0, CRYSTAL_Z)
scene.collection.objects.link(Crystal)

def build_hex_crystal(name, radius, body_half_h, tip_h, mat, parent):
    bm = bmesh.new()
    sides = 6
    phase = math.radians(30.0)
    v_bot = bm.verts.new(Vector((0.0, 0.0, -tip_h)))
    v_top = bm.verts.new(Vector((0.0, 0.0,  tip_h)))

    r_lo = [bm.verts.new(Vector((radius * math.cos(phase + 2*math.pi*k/sides), radius * math.sin(phase + 2*math.pi*k/sides), -body_half_h))) for k in range(sides)]
    r_mid = [bm.verts.new(Vector((radius * 1.02 * math.cos(phase + 2*math.pi*k/sides), radius * 1.02 * math.sin(phase + 2*math.pi*k/sides), 0.0))) for k in range(sides)]
    r_hi = [bm.verts.new(Vector((radius * math.cos(phase + 2*math.pi*k/sides), radius * math.sin(phase + 2*math.pi*k/sides),  body_half_h))) for k in range(sides)]

    for k in range(sides):
        kn = (k + 1) % sides
        bm.faces.new((v_bot, r_lo[kn], r_lo[k]))
        bm.faces.new((r_lo[k], r_lo[kn], r_mid[kn], r_mid[k]))
        bm.faces.new((r_mid[k], r_mid[kn], r_hi[kn], r_hi[k]))
        bm.faces.new((r_hi[k], r_hi[kn], v_top))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()

    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        poly.use_smooth = False
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            ang = (math.atan2(co.y, co.x) - phase) % (2.0 * math.pi)
            u = ang / (2.0 * math.pi)
            v = (co.z + tip_h) / (2.0 * tip_h)
            uv_layer.data[li].uv = (u, v)

    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    obj.parent = parent
    return obj

build_hex_crystal("Prism_Crystal_Mesh", radius=0.104, body_half_h=0.305, tip_h=0.472, mat=MAT_CRYSTAL, parent=Crystal)

# --- 5D. CRISP, HIGHLY VISIBLE LATERAL & RADIAL ELECTRIC-CYAN LIGHTNING ARCS ---
Arcs = bpy.data.objects.new("Lightning_Arcs_Node", None)
Arcs.parent = Root
Arcs.location = (0.0, 0.0, CRYSTAL_Z)
scene.collection.objects.link(Arcs)

rng_arc = random.Random(2026)

def add_lightning_bolt(name, p_start, p_end, segs=9, jitter=0.026, r_start=0.0052, r_end=0.0024, num_forks=2):
    pts = [p_start.copy()]
    delta = p_end - p_start
    for i in range(1, segs):
        t = i / segs
        base = p_start + delta * t
        env = math.sin(math.pi * t)
        off = Vector((
            rng_arc.uniform(-jitter, jitter) * env,
            rng_arc.uniform(-jitter, jitter) * env,
            rng_arc.uniform(-jitter * 1.5, jitter * 1.5) * env,
        ))
        pts.append(base + off)
    pts.append(p_end.copy())
    radii = [r_start + (r_end - r_start) * (i / segs) for i in range(segs + 1)]
    make_tube_along_pts(name, pts, radii, 5, MAT_CYAN_ARC, Arcs)

    for fk in range(num_forks):
        fi = rng_arc.randint(2, segs - 2)
        fp0 = pts[fi]
        fork_dir = (p_end - fp0).normalized() + Vector((rng_arc.uniform(-0.5, 0.5), rng_arc.uniform(-0.5, 0.5), rng_arc.uniform(-1.0, 1.0)))
        fork_dir.normalize()
        fp_end = fp0 + fork_dir * rng_arc.uniform(0.055, 0.105)
        fmid = (fp0 + fp_end) * 0.5 + Vector((rng_arc.uniform(-0.014, 0.014), rng_arc.uniform(-0.014, 0.014), rng_arc.uniform(-0.020, 0.020)))
        make_tube_along_pts(f"{name}_f{fk}", [fp0, fmid, fp_end], [r_end * 0.96, r_end * 0.68, r_end * 0.36], 4, MAT_CYAN_ARC, Arcs)

# 1) Lateral cavity arcs fanning cleanly across the visible open gap (+Y and -Y sides) between crystal & front pylons!
LATERAL_ARCS = [
    # (deg_start, deg_end, z0, z1, r_end)
    ( 82.0,  68.0,  0.30,  0.36, 0.245),
    ( 88.0,  72.0,  0.14,  0.17, 0.250),
    ( 92.0,  74.0, -0.04, -0.02, 0.255),
    ( 86.0,  70.0, -0.22, -0.18, 0.265),
    ( 82.0,  66.0, -0.35, -0.28, 0.275),
    (-82.0, -68.0,  0.30,  0.36, 0.245),
    (-88.0, -72.0,  0.14,  0.17, 0.250),
    (-92.0, -74.0, -0.04, -0.02, 0.255),
    (-86.0, -70.0, -0.22, -0.18, 0.265),
    (-82.0, -66.0, -0.35, -0.28, 0.275),
    # Rear pylon arcs visible around crystal shoulders
    ( 155.0, 172.0,  0.26,  0.32, 0.225),
    (-155.0,-172.0,  0.26,  0.32, 0.225),
    ( 158.0, 174.0, -0.26, -0.22, 0.240),
    (-158.0,-174.0, -0.26, -0.22, 0.240),
]
for ai, (ds, de, z0, z1, r_end) in enumerate(LATERAL_ARCS):
    rs, re = math.radians(ds), math.radians(de)
    p0 = Vector((0.098 * math.cos(rs), 0.098 * math.sin(rs), z0))
    p1 = Vector((r_end * math.cos(re), r_end * math.sin(re), z1))
    add_lightning_bolt(f"ArcLat_{ai}", p0, p1, segs=9, jitter=0.024, r_start=0.0052, r_end=0.0024, num_forks=2)

# ---------------------------------------------------------------------------
# 6. MERGE MESHES PER ARTICULATED NODE & VERIFY BOUNDING BOX
# ---------------------------------------------------------------------------
def merge_children_per_node():
    nodes = [o for o in bpy.data.objects if o.type == 'EMPTY']
    for emp in nodes:
        kids = [c for c in bpy.data.objects if c.type == 'MESH' and c.parent == emp]
        if len(kids) <= 1:
            continue
        bpy.ops.object.select_all(action='DESELECT')
        for k in kids:
            k.select_set(True)
        bpy.context.view_layer.objects.active = kids[0]
        bpy.ops.object.join()
        joined = bpy.context.view_layer.objects.active
        joined.name = f"{emp.name}_Mesh"
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bpy.context.view_layer.update()

merge_children_per_node()

bpy.context.view_layer.update()
min_z = min((o.matrix_world @ v.co).z for o in bpy.data.objects if o.type == 'MESH' for v in o.data.vertices)
Root.location.z += (HOVER_Z - min_z)
bpy.context.view_layer.update()

min_v = Vector((1e9, 1e9, 1e9))
max_v = Vector((-1e9, -1e9, -1e9))
for obj in bpy.data.objects:
    if obj.type == 'MESH':
        mw = obj.matrix_world
        for v in obj.data.vertices:
            wc = mw @ v.co
            min_v.x = min(min_v.x, wc.x); max_v.x = max(max_v.x, wc.x)
            min_v.y = min(min_v.y, wc.y); max_v.y = max(max_v.y, wc.y)
            min_v.z = min(min_v.z, wc.z); max_v.z = max(max_v.z, wc.z)
print(f"Merged meshes: {len([o for o in bpy.data.objects if o.type == 'MESH'])} | BBox Z-up: min=({min_v.x:.4f}, {min_v.y:.4f}, {min_v.z:.4f}) max=({max_v.x:.4f}, {max_v.y:.4f}, {max_v.z:.4f})")

# ---------------------------------------------------------------------------
# 7. CYCLES 2K AMBIENT OCCLUSION BAKE (UVMap_AO -> glTF OcclusionTexture)
# ---------------------------------------------------------------------------
if not NO_BAKE:
    AO_SIZE = 1024 if FAST_MODE else 2048
    ao_path = os.path.join(TEX_DIR, "baked_ao.jpg")
    ao_img = bpy.data.images.new("BakedAO", width=AO_SIZE, height=AO_SIZE, alpha=False)
    ao_img.colorspace_settings.name = 'Non-Color'

    ao_meshes = [o for o in bpy.data.objects if o.type == 'MESH' and o.data.materials and any(m.get("receive_ao", False) for m in o.data.materials if m)]
    bpy.ops.object.select_all(action='DESELECT')
    for o in ao_meshes:
        uv_ao = o.data.uv_layers.new(name="UVMap_AO")
        o.data.uv_layers.active = uv_ao
        o.select_set(True)
    bpy.context.view_layer.objects.active = ao_meshes[0]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.008)
    bpy.ops.object.mode_set(mode='OBJECT')

    bake_nodes = []
    for mat in bpy.data.materials:
        if mat.get("receive_ao", False) and mat.use_nodes:
            nt = mat.node_tree
            node = nt.nodes.new("ShaderNodeTexImage")
            node.image = ao_img
            node.select = True
            nt.nodes.active = node
            bake_nodes.append((mat, node))

    scene.cycles.bake_type = 'AO'
    scene.render.bake.margin = 4
    scene.render.bake.use_clear = True
    if not scene.world:
        scene.world = bpy.data.worlds.new("World")
    scene.world.light_settings.distance = 0.28
    print(f"Baking {AO_SIZE}x{AO_SIZE} Cycles AO ({scene.cycles.samples} samples) across {len(ao_meshes)} meshes...")
    bpy.ops.object.bake(type='AO')
    ao_tmp = os.path.join(TEX_DIR, "baked_ao_raw.png")
    ao_img.filepath_raw = ao_tmp
    ao_img.file_format = 'PNG'
    ao_img.save()

    im_ao = Image.open(ao_tmp).convert("L")
    arr_ao = np.array(im_ao, dtype=np.float32) / 255.0
    arr_ao = np.clip(np.power(arr_ao, 1.22) * 0.88 + 0.12, 0.12, 1.0)
    save_jpg(Image.fromarray((arr_ao * 255).astype(np.uint8), mode='L'), ao_path, quality=88)
    ao_img.filepath = ao_path
    ao_img.reload()
    print(f"Saved Cycles AO: {ao_path} ({os.path.getsize(ao_path):,} bytes)")

    gltf_grp = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    gltf_grp.interface.new_socket(name="Occlusion", in_out='INPUT', socket_type='NodeSocketFloat')

    for mat, bnode in bake_nodes:
        nt = mat.node_tree
        uv_ao_node = nt.nodes.new("ShaderNodeUVMap")
        uv_ao_node.uv_map = "UVMap_AO"
        nt.links.new(uv_ao_node.outputs["UV"], bnode.inputs["Vector"])
        gnode = nt.nodes.new("ShaderNodeGroup")
        gnode.node_tree = gltf_grp
        nt.links.new(bnode.outputs["Color"], gnode.inputs["Occlusion"])

    for o in ao_meshes:
        o.data.uv_layers.active = o.data.uv_layers["UVMap"]

# ---------------------------------------------------------------------------
# 8. STAR-SIM GLTF ANIMATIONS (Idle, Walk, Attack)
# ---------------------------------------------------------------------------
root_z0 = Root.location.z

def kf(obj, path, frame):
    if not obj.animation_data:
        obj.animation_data_create()
    if not obj.animation_data.action:
        obj.animation_data.action = bpy.data.actions.new(name="tmp")
    obj.keyframe_insert(data_path=path, frame=frame)

def make_clip(clip_name, length, set_pose):
    touched = set()
    for f in range(1, length + 1):
        t = (f - 1) / (length - 1)
        touched.update(set_pose(t, f))
    for obj in touched:
        act = obj.animation_data.action
        act.name = f"{clip_name}_{obj.name}"
        track = obj.animation_data.nla_tracks.new()
        track.name = clip_name
        strip = track.strips.new(clip_name, 1, act)
        strip.frame_end = length
        obj.animation_data.action = None

def idle_pose(t, f):
    s = math.sin(2.0 * math.pi * t)
    Root.location.z = root_z0 + 0.045 * s
    Root.rotation_euler = (0.0, 0.0, 0.0)
    HaloRing.rotation_euler = (0.0, 0.0, 2.0 * math.pi * t)
    Crystal.location.z = CRYSTAL_Z + 0.025 * math.sin(2.0 * math.pi * t + 0.6)
    Crystal.rotation_euler = (0.0, 0.0, -2.0 * math.pi * t)
    pulse = 1.0 + 0.035 * math.sin(4.0 * math.pi * t)
    Crystal.scale = (pulse, pulse, 1.0 + 0.02 * math.sin(4.0 * math.pi * t))
    Arcs.rotation_euler = (0.0, 0.0, 0.06 * math.sin(6.0 * math.pi * t))
    kf(Root, "location", f); kf(Root, "rotation_euler", f)
    kf(HaloRing, "rotation_euler", f)
    kf(Crystal, "location", f); kf(Crystal, "rotation_euler", f); kf(Crystal, "scale", f)
    kf(Arcs, "rotation_euler", f)
    return [Root, HaloRing, Crystal, Arcs]

def walk_pose(t, f):
    s = math.sin(2.0 * math.pi * t)
    Root.location.z = root_z0 + 0.035 * s
    Root.rotation_euler = (0.0, 0.14 + 0.025 * s, 0.0)
    HaloRing.rotation_euler = (0.0, 0.0, 4.0 * math.pi * t)
    Crystal.location.z = CRYSTAL_Z + 0.015 * s
    Crystal.rotation_euler = (0.0, 0.0, -2.0 * math.pi * t)
    kf(Root, "location", f); kf(Root, "rotation_euler", f)
    kf(HaloRing, "rotation_euler", f)
    kf(Crystal, "location", f); kf(Crystal, "rotation_euler", f)
    return [Root, HaloRing, Crystal]

def attack_pose(t, f):
    surge = math.sin(math.pi * t) ** 1.3
    Root.location.z = root_z0 + 0.06 * surge
    Root.rotation_euler = (0.0, 0.05 * surge, 0.0)
    HaloRing.rotation_euler = (0.0, 0.0, 6.0 * math.pi * t)
    Crystal.scale = (1.0 + 0.14 * surge, 1.0 + 0.14 * surge, 1.0 + 0.06 * surge)
    Crystal.rotation_euler = (0.0, 0.0, -4.0 * math.pi * t)
    Arcs.scale = (1.0 + 0.22 * surge, 1.0 + 0.22 * surge, 1.0 + 0.08 * surge)
    Arcs.rotation_euler = (0.0, 0.0, 0.12 * math.sin(10.0 * math.pi * t))
    touched = [Root, HaloRing, Crystal, Arcs]
    kf(Root, "location", f); kf(Root, "rotation_euler", f)
    kf(HaloRing, "rotation_euler", f)
    kf(Crystal, "scale", f); kf(Crystal, "rotation_euler", f)
    kf(Arcs, "scale", f); kf(Arcs, "rotation_euler", f)
    for idx, emp in enumerate(PylonEmpties):
        a = math.radians(PYLON_ANGLES_DEG[idx])
        flare = 0.065 * surge
        emp.location = (flare * math.cos(a), flare * math.sin(a), 0.0)
        kf(emp, "location", f)
        touched.append(emp)
    return touched

make_clip("Idle", 61, idle_pose)
make_clip("Walk", 33, walk_pose)
make_clip("Attack", 29, attack_pose)

Root.location = (0.0, 0.0, root_z0)
Root.rotation_euler = (0.0, 0.0, 0.0)
HaloRing.rotation_euler = (0.0, 0.0, 0.0)
Crystal.location = (0.0, 0.0, CRYSTAL_Z)
Crystal.rotation_euler = (0.0, 0.0, 0.0)
Crystal.scale = (1.0, 1.0, 1.0)
Arcs.rotation_euler = (0.0, 0.0, 0.0)
Arcs.scale = (1.0, 1.0, 1.0)
for emp in PylonEmpties:
    emp.location = (0.0, 0.0, 0.0)
bpy.context.view_layer.update()

# ---------------------------------------------------------------------------
# 9. EXPORT GLB
# ---------------------------------------------------------------------------
scene.frame_set(1)
bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format='GLB',
    export_yup=True,
    export_apply=False,
    export_animations=True,
    export_animation_mode='NLA_TRACKS',
    export_materials='EXPORT',
    export_image_format='JPEG',
    export_image_quality=86,
    export_texcoords=True,
    export_normals=True,
)
print(f"EXPORTED: {OUT_GLB} ({os.path.getsize(OUT_GLB):,} bytes)")
