import bpy
import bmesh
import math
import os
import sys
import numpy as np
from mathutils import Vector, Matrix, Euler
from PIL import Image, ImageDraw, ImageFilter

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
FAST_MODE = "--fast" in argv
NO_BAKE = "--nobake" in argv
OUT_GLB = "/workspace/starsim-all-assets/xenovir_cantor/final/xenovir_cantor.glb"
TEX_DIR = "/workspace/starsim-all-assets/xenovir_cantor/work/textures_final"
AO_SAMPLES = 16 if FAST_MODE else 48
AO_SIZE = 1024 if FAST_MODE else 2048

for i, a in enumerate(argv):
    if a == "--out" and i + 1 < len(argv):
        OUT_GLB = argv[i + 1]
    elif a == "--texdir" and i + 1 < len(argv):
        TEX_DIR = argv[i + 1]
    elif a == "--samples" and i + 1 < len(argv):
        AO_SAMPLES = int(argv[i + 1])

os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(TEX_DIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = AO_SAMPLES
scene.cycles.use_denoising = False

# ---------------------------------------------------------------------------
# 1. Procedural High-Detail PBR + Bioluminescent Textures
# ---------------------------------------------------------------------------
def make_noise(h, w, seed=42, scales=(4, 16, 48, 128)):
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    weight = 1.0
    wsum = 0.0
    for s in scales:
        gh = max(2, h // s)
        gw = max(2, w // s)
        grid = rng.random((gh, gw), dtype=np.float32)
        im = Image.fromarray((grid * 255).astype(np.uint8), mode='L').resize((w, h), Image.BICUBIC)
        acc += (np.array(im, dtype=np.float32) / 255.0) * weight
        wsum += weight
        weight *= 0.52
    return acc / max(wsum, 1e-6)

def save_opt(im, path):
    im.save(path, format='PNG', optimize=True)

def height_to_normal(h_arr, strength=3.4):
    gx = np.roll(h_arr, -1, axis=1) - np.roll(h_arr, 1, axis=1)
    gy = np.roll(h_arr, -1, axis=0) - np.roll(h_arr, 1, axis=0)
    nx = -gx * strength
    ny = -gy * strength
    nz = np.ones_like(h_arr)
    ln = np.sqrt(nx*nx + ny*ny + nz*nz) + 1e-8
    out = np.stack([
        (nx / ln * 0.5 + 0.5) * 255.0,
        (ny / ln * 0.5 + 0.5) * 255.0,
        (nz / ln * 0.5 + 0.5) * 255.0,
    ], axis=-1).astype(np.uint8)
    return Image.fromarray(out, mode='RGB')

def generate_textures(tex_dir):
    paths = {}
    S = 1024
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    v_uv = 1.0 - yy

    # A. Rich Dusty Plum-Charcoal Chitin Carapace with pale cool-lavender dry-brushed bevel wear
    n1 = make_noise(S, S, seed=101, scales=(8, 24, 64, 160))
    n2 = make_noise(S, S, seed=202, scales=(4, 12, 32, 96))
    n3 = make_noise(S, S, seed=307, scales=(2, 6, 16, 48))
    striations = 0.5 + 0.5 * np.sin((xx * 72.0 + n1 * 4.0) * math.pi * 2.0)
    bevel_edge = np.exp(-((v_uv - 0.76) / 0.075) ** 2)
    crev_dark  = np.clip(np.sin(np.clip(v_uv, 0, 1) * math.pi) ** 0.45, 0.16, 1.0)
    wear = np.power(np.clip(striations, 0, 1), 2.4) * 0.14 + bevel_edge * 0.36 + np.power(n3, 2.0) * 0.09

    # Concept-matched dusty plum-indigo (slightly warmer plum hue, crisp lavender ridge highlights!)
    r = (0.18 + 0.08 * n1 + 0.22 * wear + 0.03 * (1.0 - n2)) * crev_dark
    g = (0.14 + 0.07 * n1 + 0.20 * wear + 0.03 * n2) * crev_dark
    b = (0.21 + 0.09 * n1 + 0.25 * wear + 0.04 * n2) * crev_dark
    alb = np.stack([r, g, b], axis=-1)
    paths["chitin_alb"] = os.path.join(tex_dir, "chitin_alb.png")
    save_opt(Image.fromarray(np.clip(alb * 255.0, 0, 255).astype(np.uint8), mode='RGB'), paths["chitin_alb"])

    rough = np.clip(0.46 - 0.18 * bevel_edge + 0.12 * (n2 - 0.5) + 0.16 * (1.0 - crev_dark), 0.24, 0.72)
    paths["chitin_rough"] = os.path.join(tex_dir, "chitin_rough.png")
    save_opt(Image.fromarray((rough * 255.0).astype(np.uint8), mode='L'), paths["chitin_rough"])

    h_map = np.clip(0.40 * crev_dark + 0.28 * bevel_edge + 0.18 * striations + 0.14 * n3, 0.0, 1.0)
    paths["chitin_nrm"] = os.path.join(tex_dir, "chitin_nrm.png")
    save_opt(height_to_normal(h_map, strength=4.2), paths["chitin_nrm"])

    # B. Iridescent Dorsal Fin Membrane (cyan-aqua outer/spine edges -> luminous rose-magenta lobes + organic spots)
    F = 512
    fy, fx = np.mgrid[0:F, 0:F].astype(np.float32) / float(F)
    v_coord = 1.0 - fy
    u_coord = fx
    fn1 = make_noise(F, F, seed=303, scales=(8, 24, 64))
    fn2 = make_noise(F, F, seed=404, scales=(4, 16, 48))

    veins = np.power(0.5 + 0.5 * np.sin((u_coord * 48.0 + fn1 * 1.4) * math.pi * 2.0), 4.0)
    lobe_phase = np.sin(u_coord * math.pi * 7.0) ** 2
    cyan_w = np.clip(0.72 * np.power(v_coord, 0.80) + 0.36 * (1.0 - lobe_phase) - 0.24 * np.sin(v_coord * math.pi) + 0.20 * (fn1 - 0.5), 0.0, 1.0)

    cyan_col = np.array([0.50, 0.92, 0.93], dtype=np.float32)
    pink_col = np.array([0.88, 0.44, 0.78], dtype=np.float32)
    root_col = np.array([0.20, 0.15, 0.28], dtype=np.float32)

    fin_rgb = cyan_col[None, None, :] * cyan_w[:, :, None] + pink_col[None, None, :] * (1.0 - cyan_w[:, :, None])
    root_blend = np.clip((v_coord - 0.04) / 0.20, 0.0, 1.0)[:, :, None]
    fin_rgb = root_col[None, None, :] * (1.0 - root_blend) + fin_rgb * root_blend
    fin_rgb = np.clip(fin_rgb + 0.10 * veins[:, :, None] * v_coord[:, :, None], 0.0, 1.0)

    for (su, sv, sr) in [(0.34, 0.68, 0.014), (0.49, 0.62, 0.015), (0.21, 0.74, 0.011)]:
        d2 = ((u_coord - su) * 1.8) ** 2 + (v_coord - sv) ** 2
        spot = np.exp(-d2 / (sr * sr))
        fin_rgb = fin_rgb * (1.0 - 0.78 * spot[:, :, None]) + np.array([0.10, 0.08, 0.14])[None, None, :] * (0.78 * spot[:, :, None])

    rim_mask = np.clip((v_coord - 0.91) / 0.09, 0.0, 1.0)[:, :, None]
    fin_rgb = fin_rgb * (1.0 - 0.68 * rim_mask) + np.array([0.15, 0.11, 0.21])[None, None, :] * (0.68 * rim_mask)

    paths["fin_alb"] = os.path.join(tex_dir, "fin_alb.png")
    save_opt(Image.fromarray(np.clip(fin_rgb * 255.0, 0, 255).astype(np.uint8), mode='RGB'), paths["fin_alb"])

    em_mask = np.clip(np.sin(np.clip(v_coord, 0, 1) * math.pi * 0.92), 0.08, 1.0) * (1.0 - 0.78 * rim_mask[:, :, 0])
    fin_em = fin_rgb * em_mask[:, :, None] * (0.74 + 0.26 * fn2[:, :, None])
    paths["fin_em"] = os.path.join(tex_dir, "fin_em.png")
    save_opt(Image.fromarray(np.clip(fin_em * 255.0, 0, 255).astype(np.uint8), mode='RGB'), paths["fin_em"])

    # C. Ribcage Bioluminescent Core (vivid turquoise-cyan upper -> rich orchid-magenta lower)
    C = 256
    cy, cx = np.mgrid[0:C, 0:C].astype(np.float32) / float(C)
    cv = 1.0 - cy
    cn = make_noise(C, C, seed=505, scales=(4, 12, 32))
    top_cyan = np.array([0.18, 0.94, 0.98], dtype=np.float32)
    bot_mag  = np.array([0.84, 0.14, 0.96], dtype=np.float32)
    blend = np.clip((cv - 0.48) / 0.26 + (cn - 0.5) * 0.18, 0.0, 1.0)[:, :, None]
    core_rgb = bot_mag[None, None, :] * (1.0 - blend) + top_cyan[None, None, :] * blend
    vein_dark = 0.68 + 0.32 * np.power(cn, 0.9)
    core_rgb = np.clip(core_rgb * vein_dark[:, :, None], 0.0, 1.0)
    paths["core_em"] = os.path.join(tex_dir, "core_em.png")
    save_opt(Image.fromarray((core_rgb * 255.0).astype(np.uint8), mode='RGB'), paths["core_em"])

    # D. Head Curling Whisker Tendrils
    T = 256
    ty, tx = np.mgrid[0:T, 0:T].astype(np.float32) / float(T)
    tv = 1.0 - ty
    t_root = np.array([0.16, 0.13, 0.24], dtype=np.float32)
    t_mid  = np.array([0.46, 0.88, 0.96], dtype=np.float32)
    t_tip  = np.array([0.92, 0.38, 0.96], dtype=np.float32)
    w1 = np.clip(tv / 0.50, 0.0, 1.0)[:, :, None]
    w2 = np.clip((tv - 0.52) / 0.42, 0.0, 1.0)[:, :, None]
    t_alb = (t_root[None, None, :] * (1.0 - w1) + t_mid[None, None, :] * w1) * (1.0 - w2) + t_tip[None, None, :] * w2
    t_em  = t_alb * np.clip((tv - 0.25) / 0.65, 0.0, 1.0)[:, :, None]
    paths["tendril_alb"] = os.path.join(tex_dir, "tendril_alb.png")
    paths["tendril_em"]  = os.path.join(tex_dir, "tendril_em.png")
    save_opt(Image.fromarray(np.clip(t_alb * 255.0, 0, 255).astype(np.uint8), mode='RGB'), paths["tendril_alb"])
    save_opt(Image.fromarray(np.clip(t_em * 255.0, 0, 255).astype(np.uint8), mode='RGB'), paths["tendril_em"])

    # E. Pale Slate-Teal Ground Root Tendrils
    R = 256
    rn = make_noise(R, R, seed=606, scales=(4, 16, 48))
    ry, rx = np.mgrid[0:R, 0:R].astype(np.float32) / float(R)
    rv = 1.0 - ry
    r_base = np.array([0.14, 0.14, 0.20], dtype=np.float32)
    r_tip  = np.array([0.30, 0.46, 0.50], dtype=np.float32)
    rb = np.clip(rv * 1.15, 0.0, 1.0)[:, :, None]
    root_rgb = np.clip((r_base[None, None, :] * (1.0 - rb) + r_tip[None, None, :] * rb) * (0.82 + 0.30 * rn[:, :, None]), 0.0, 1.0)
    paths["root_alb"] = os.path.join(tex_dir, "root_alb.png")
    save_opt(Image.fromarray((root_rgb * 255.0).astype(np.uint8), mode='RGB'), paths["root_alb"])

    return paths

TEX = generate_textures(TEX_DIR)

# ---------------------------------------------------------------------------
# 2. PBR Materials
# ---------------------------------------------------------------------------
def load_img(path, colorspace='sRGB'):
    im = bpy.data.images.load(path)
    im.colorspace_settings.name = colorspace
    return im

def make_chitin_mat(name="Mat_Chitin", tint=(1.0, 1.0, 1.0), metallic=0.14, rough_scale=0.90):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = metallic
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.65
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = load_img(TEX["chitin_alb"], 'sRGB')
    if tint != (1.0, 1.0, 1.0):
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = 'RGBA'
        mix.blend_type = 'MULTIPLY'
        mix.inputs["Factor"].default_value = 1.0
        mix.inputs[7].default_value = (*tint, 1.0)
        nt.links.new(tex_alb.outputs["Color"], mix.inputs[6])
        nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    else:
        nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    tex_r = nt.nodes.new("ShaderNodeTexImage")
    tex_r.image = load_img(TEX["chitin_rough"], 'Non-Color')
    if rough_scale != 1.0:
        m = nt.nodes.new("ShaderNodeMath")
        m.operation = 'MULTIPLY'
        m.use_clamp = True
        m.inputs[1].default_value = rough_scale
        nt.links.new(tex_r.outputs["Color"], m.inputs[0])
        nt.links.new(m.outputs["Value"], bsdf.inputs["Roughness"])
    else:
        nt.links.new(tex_r.outputs["Color"], bsdf.inputs["Roughness"])

    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.image = load_img(TEX["chitin_nrm"], 'Non-Color')
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 1.15
    nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

def make_fin_mat():
    mat = bpy.data.materials.new("Mat_FinMembrane")
    mat.use_nodes = True
    mat.use_backface_culling = False
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.06
    bsdf.inputs["Roughness"].default_value = 0.30
    bsdf.inputs["Alpha"].default_value = 0.90
    mat.blend_method = 'BLEND'
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = load_img(TEX["fin_alb"], 'sRGB')
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    tex_em = nt.nodes.new("ShaderNodeTexImage")
    tex_em.image = load_img(TEX["fin_em"], 'sRGB')
    nt.links.new(tex_em.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.44
    return mat

def make_core_mat():
    mat = bpy.data.materials.new("Mat_BioCore")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.24
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_em = nt.nodes.new("ShaderNodeTexImage")
    tex_em.image = load_img(TEX["core_em"], 'sRGB')
    nt.links.new(tex_em.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex_em.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.98
    return mat

def make_tendril_mat():
    mat = bpy.data.materials.new("Mat_Tendril")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.08
    bsdf.inputs["Roughness"].default_value = 0.28
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = load_img(TEX["tendril_alb"], 'sRGB')
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    tex_em = nt.nodes.new("ShaderNodeTexImage")
    tex_em.image = load_img(TEX["tendril_em"], 'sRGB')
    nt.links.new(tex_em.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 1.05
    return mat

def make_root_mat():
    mat = bpy.data.materials.new("Mat_Root")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.06
    bsdf.inputs["Roughness"].default_value = 0.56
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = load_img(TEX["root_alb"], 'sRGB')
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])
    return mat

MAT_CHITIN      = make_chitin_mat("Mat_Chitin", tint=(1.0, 1.0, 1.0), metallic=0.14, rough_scale=0.88)
MAT_CHITIN_DARK = make_chitin_mat("Mat_Chitin_Dark", tint=(0.36, 0.33, 0.44), metallic=0.10, rough_scale=1.20)
MAT_SPINE       = make_chitin_mat("Mat_Spine", tint=(0.86, 0.82, 0.96), metallic=0.20, rough_scale=0.84)
MAT_FIN         = make_fin_mat()
MAT_CORE        = make_core_mat()
MAT_TENDRIL     = make_tendril_mat()
MAT_ROOT        = make_root_mat()

# ---------------------------------------------------------------------------
# 3. Geometry Helpers
# ---------------------------------------------------------------------------
def catmull_rom(pts, n_samples):
    P = [Vector(p) for p in pts]
    P_ext = [P[0] + (P[0] - P[1])] + P + [P[-1] + (P[-1] - P[-2])]
    out = []
    segs = len(P) - 1
    for i in range(n_samples):
        u = i / max(n_samples - 1, 1) * segs
        idx = min(int(u), segs - 1)
        t = u - idx
        p0, p1, p2, p3 = P_ext[idx], P_ext[idx+1], P_ext[idx+2], P_ext[idx+3]
        t2, t3 = t*t, t*t*t
        pt = 0.5 * (
            (2.0 * p1) +
            (-p0 + p2) * t +
            (2.0*p0 - 5.0*p1 + 4.0*p2 - p3) * t2 +
            (-p0 + 3.0*p1 - 3.0*p2 + p3) * t3
        )
        out.append(pt)
    return out

def compute_frames(pts, up_hint=Vector((0, 0, 1))):
    n = len(pts)
    tangents = []
    for i in range(n):
        if i == 0:
            t = (pts[1] - pts[0]).normalized()
        elif i == n - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[i+1] - pts[i-1]).normalized()
        tangents.append(t)

    normals, binormals = [], []
    t0 = tangents[0]
    ref = up_hint if abs(t0.dot(up_hint)) < 0.92 else Vector((1, 0, 0))
    n0 = (ref - t0 * ref.dot(t0)).normalized()
    b0 = t0.cross(n0).normalized()
    normals.append(n0)
    binormals.append(b0)
    for i in range(1, n):
        t_prev, t_curr = tangents[i-1], tangents[i]
        axis = t_prev.cross(t_curr)
        if axis.length > 1e-6:
            angle = math.acos(max(-1.0, min(1.0, t_prev.dot(t_curr))))
            rot = Matrix.Rotation(angle, 3, axis.normalized())
            ni = (rot @ normals[-1]).normalized()
        else:
            ni = normals[-1].copy()
        ni = (ni - t_curr * ni.dot(t_curr)).normalized()
        bi = t_curr.cross(ni).normalized()
        normals.append(ni)
        binormals.append(bi)
    return tangents, normals, binormals

def make_mesh_obj(name, bm, mat, parent=None, smooth=True, split_sharp_deg=None):
    if split_sharp_deg is not None:
        bm.normal_update()
        thr = math.radians(split_sharp_deg)
        sharp_edges = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > thr]
        if sharp_edges:
            bmesh.ops.split_edges(bm, edges=sharp_edges)
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if mat:
        obj.data.materials.append(mat)
    if parent:
        obj.parent = parent
    return obj

def add_swept_tube(bm, uv_layer, pts, radii, n_ring=12, ground_clamp=False,
                   profile_fn=None, cap_start=True, cap_end=True, v_scale=1.0):
    tangents, normals, binormals = compute_frames(pts)
    rings = []
    n = len(pts)
    for i in range(n):
        p = pts[i]
        r = radii[i]
        ni, bi = normals[i], binormals[i]
        ring = []
        for j in range(n_ring):
            ang = 2.0 * math.pi * j / n_ring
            rx, ry = math.cos(ang), math.sin(ang)
            if profile_fn:
                rx, ry = profile_fn(ang, i / max(n - 1, 1))
            pos = p + ni * (rx * r) + bi * (ry * r)
            if ground_clamp and pos.z < 0.0:
                pos.z = 0.0
            ring.append(bm.verts.new(pos))
        rings.append(ring)

    for i in range(n - 1):
        v0 = (i / max(n - 1, 1)) * v_scale
        v1 = ((i + 1) / max(n - 1, 1)) * v_scale
        for j in range(n_ring):
            jn = (j + 1) % n_ring
            u0, u1 = j / n_ring, (j + 1) / n_ring
            try:
                f = bm.faces.new((rings[i][j], rings[i][jn], rings[i+1][jn], rings[i+1][j]))
                for loop, uv in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                    loop[uv_layer].uv = uv
            except ValueError:
                pass

    if cap_start and len(rings[0]) >= 3:
        c = bm.verts.new(pts[0])
        for j in range(n_ring):
            jn = (j + 1) % n_ring
            try:
                f = bm.faces.new((c, rings[0][jn], rings[0][j]))
                for loop in f.loops:
                    loop[uv_layer].uv = (0.5, 0.0)
            except ValueError:
                pass
    if cap_end and len(rings[-1]) >= 3:
        c = bm.verts.new(pts[-1])
        for j in range(n_ring):
            jn = (j + 1) % n_ring
            try:
                f = bm.faces.new((c, rings[-1][j], rings[-1][jn]))
                for loop in f.loops:
                    loop[uv_layer].uv = (0.5, 1.0)
            except ValueError:
                pass

def add_faceted_scute(bm, uv_layer, center, tangent, normal, binormal,
                      radius, length, flare=1.18, keel=0.18, chevron=0.72,
                      lateral_flange=0.16, n_ring=16, ground_clamp=False, world_dorsal=None, seed_phase=0.0):
    t = tangent.normalized()
    if world_dorsal is not None:
        d = (world_dorsal - t * world_dorsal.dot(t))
        if d.length > 1e-4:
            n = d.normalized()
            b = t.cross(n).normalized()
        else:
            n, b = normal, binormal
    else:
        n, b = normal, binormal

    z_offs = [-0.62 * length, 0.14 * length, 0.46 * length, 0.56 * length, 0.28 * length]
    r_mult = [0.88,           1.04,          flare,         flare * 0.96,  0.82]
    v_vals = [0.04,           0.48,          0.76,          0.88,          0.98]

    rings = []
    for k_idx, (zo, rm) in enumerate(zip(z_offs, r_mult)):
        ring = []
        for j in range(n_ring):
            ang = 2.0 * math.pi * j / n_ring
            ca, sa = math.cos(ang), math.sin(ang)
            dorsal_ridge = keel * (max(0.0, ca) ** 2.6)
            lat_wing = lateral_flange * (abs(sa) ** 1.7) * (1.0 if k_idx in (2, 3) else 0.35)
            ventral_keel = 0.08 * (max(0.0, -ca) ** 4.0) * (1.0 if k_idx in (1, 2) else 0.2)
            notch = 0.045 * math.sin(ang * 4.0 + seed_phase) * (1.0 if k_idx == 2 else 0.0)
            rad_local = radius * (rm + dorsal_ridge + lat_wing + ventral_keel + notch)
            v_chev = chevron * length * (max(0.0, -ca) ** 1.1 - 0.32 * abs(sa))
            pos = center + t * (zo - v_chev) + n * (ca * rad_local) + b * (sa * rad_local * 1.04)
            if ground_clamp and pos.z < 0.0:
                pos.z = 0.0
            ring.append(bm.verts.new(pos))
        rings.append(ring)

    for k in range(len(rings) - 1):
        v0, v1 = v_vals[k], v_vals[k + 1]
        for j in range(n_ring):
            jn = (j + 1) % n_ring
            u0, u1 = j / n_ring, (j + 1) / n_ring
            try:
                f = bm.faces.new((rings[k][j], rings[k][jn], rings[k+1][jn], rings[k+1][j]))
                for loop, uv in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                    loop[uv_layer].uv = uv
            except ValueError:
                pass

# ---------------------------------------------------------------------------
# 4. Build Rig Hierarchy
# ---------------------------------------------------------------------------
Root = bpy.data.objects.new("Xenovir_Cantor_Root", None)
bpy.context.collection.objects.link(Root)

BaseCoil_Node = bpy.data.objects.new("Base_Coil", None)
BaseCoil_Node.parent = Root
bpy.context.collection.objects.link(BaseCoil_Node)

LowerTrunk_Node = bpy.data.objects.new("Lower_Trunk", None)
LowerTrunk_Node.parent = BaseCoil_Node
LowerTrunk_Node.location = Vector((0.08, -0.04, 0.23))
bpy.context.collection.objects.link(LowerTrunk_Node)

UpperChest_Node = bpy.data.objects.new("Upper_Chest", None)
UpperChest_Node.parent = LowerTrunk_Node
UpperChest_Node.location = Vector((-0.15, 0.09, 0.63))
bpy.context.collection.objects.link(UpperChest_Node)

NeckUpper_Node = bpy.data.objects.new("Neck_Upper", None)
NeckUpper_Node.parent = UpperChest_Node
NeckUpper_Node.location = Vector((-0.08, 0.03, 0.44))
bpy.context.collection.objects.link(NeckUpper_Node)

Head_Node = bpy.data.objects.new("Head_Rig", None)
Head_Node.parent = NeckUpper_Node
Head_Node.location = Vector((0.26, -0.06, 0.22))
bpy.context.collection.objects.link(Head_Node)

def to_local(node, pt):
    off = Vector((0, 0, 0))
    cur = node
    while cur:
        off += cur.location
        cur = cur.parent
    return Vector(pt) - off

# ---------------------------------------------------------------------------
# 5. Master Serpentine Spine
# ---------------------------------------------------------------------------
# Segment A: Ground Coil — mathematically aligned back-left loop (AWAY from cam & LEFT) + compact front-right main coil!
coil_ctrl = [
    (-0.24,  0.22, 0.26),   # Pointed tail tip peeking up behind right of trunk!
    (-0.20, -0.34, 0.11),   # Wrapping behind trunk
    (-0.12, -0.70, 0.10),   # Back-left tail loop (BEHIND trunk & UP on screen!)
    ( 0.06, -0.70, 0.10),   # Far back-left outer curve!
    ( 0.12, -0.42, 0.11),   # Sweeps neatly behind rising trunk (NO bottom-left bulge!)
    ( 0.06, -0.18, 0.12),   # Tucks cleanly behind rising trunk base
    (-0.06,  0.14, 0.13),   # Compact front-bottom-center coil
    (-0.32,  0.30, 0.14),   # Front-bottom-right thick coil
    (-0.58,  0.20, 0.14),   # Far screen-right outer coil
    (-0.52, -0.12, 0.14),   # Back-right coil (fills top rim of right coil!)
    (-0.22, -0.22, 0.16),   # Sweeps inward behind trunk
    ( 0.08, -0.04, 0.23),   # Base of rising trunk!
]
coil_pts = catmull_rom(coil_ctrl, 74)
coil_rad = []
for i in range(len(coil_pts)):
    u = i / (len(coil_pts) - 1)
    if u < 0.08:
        r = 0.014 + 0.052 * (u / 0.08)
    elif u < 0.44:
        r = 0.066 + 0.034 * ((u - 0.08) / 0.36)
    elif u < 0.85:
        r = 0.100 + 0.036 * math.sin(((u - 0.44) / 0.41) * math.pi)
    else:
        r = 0.118 + 0.020 * ((u - 0.85) / 0.15)
    coil_rad.append(r)

for i in range(len(coil_pts)):
    if 3 <= i < len(coil_pts) - 6:
        coil_pts[i].z = max(coil_rad[i] * 0.82, coil_pts[i].z)

bm_coil_core = bmesh.new()
uv_cc = bm_coil_core.loops.layers.uv.new("UVMap")
add_swept_tube(bm_coil_core, uv_cc, coil_pts, [r * 0.86 for r in coil_rad], n_ring=12, ground_clamp=True, v_scale=6.0)
make_mesh_obj("Coil_InnerCore", bm_coil_core, MAT_CHITIN_DARK, parent=BaseCoil_Node)

bm_coil_plates = bmesh.new()
uv_cp = bm_coil_plates.loops.layers.uv.new("UVMap")
c_t, c_n, c_b = compute_frames(coil_pts)
for i in range(5, len(coil_pts) - 1, 3):
    r = coil_rad[i]
    add_faceted_scute(
        bm_coil_plates, uv_cp, coil_pts[i], c_t[i], c_n[i], c_b[i],
        radius=r * 1.03, length=r * 1.18, flare=1.18, keel=0.18, chevron=0.30,
        lateral_flange=0.13, n_ring=14, ground_clamp=True, world_dorsal=Vector((0, 0, 1)), seed_phase=i * 0.7
    )
make_mesh_obj("Coil_ArmorPlates", bm_coil_plates, MAT_CHITIN, parent=BaseCoil_Node, split_sharp_deg=48.0)

# Segment B: Sinuous Pale Slate-Teal Ground Root Tendrils
bm_roots = bmesh.new()
uv_rt = bm_roots.loops.layers.uv.new("UVMap")

def add_root_tendril(start_xy, dir_angle_deg, length=0.32, r0=0.015, fork=True, seed=0):
    rng = np.random.default_rng(seed)
    ang = math.radians(dir_angle_deg)
    d0 = Vector((math.cos(ang), math.sin(ang), 0.0))
    perp = Vector((-d0.y, d0.x, 0.0))
    p0 = Vector((start_xy[0], start_xy[1], 0.022))
    p1 = p0 + d0 * (length * 0.32) + perp * (rng.uniform(-0.05, 0.05)) + Vector((0, 0, -0.008))
    p2 = p0 + d0 * (length * 0.68) + perp * (rng.uniform(-0.08, 0.08)) + Vector((0, 0, -0.015))
    p3 = p0 + d0 * length + perp * (rng.uniform(-0.10, 0.10)) + Vector((0, 0, -0.019))
    pts = catmull_rom([p0, p1, p2, p3], 14)
    rads = [r0 * (1.0 - 0.88 * (k / 13.0)) for k in range(14)]
    add_swept_tube(bm_roots, uv_rt, pts, rads, n_ring=6, ground_clamp=True, v_scale=1.0)
    if fork:
        for side in (-1, 1):
            if rng.random() < 0.85:
                f_start = pts[5]
                fang = ang + side * math.radians(rng.uniform(22, 46))
                fd = Vector((math.cos(fang), math.sin(fang), 0.0))
                flen = length * rng.uniform(0.38, 0.58)
                fp1 = f_start + fd * (flen * 0.5) + Vector((0, 0, -0.004))
                fp2 = f_start + fd * flen + Vector((0, 0, -0.005))
                fpts = catmull_rom([f_start, fp1, fp2], 8)
                frads = [r0 * 0.46 * (1.0 - 0.86 * (k / 7.0)) for k in range(8)]
                add_swept_tube(bm_roots, uv_rt, fpts, frads, n_ring=5, ground_clamp=True, v_scale=1.0)

root_specs = [
    (( 0.08, -0.70), -65, 0.22, 0.013, True,  1),
    (( 0.14, -0.38),  12, 0.26, 0.014, True,  2),
    ((-0.02,  0.06),  52, 0.34, 0.016, True,  3),
    ((-0.16,  0.22),  86, 0.38, 0.017, True,  4),
    ((-0.34,  0.30), 118, 0.40, 0.017, True,  5),
    ((-0.52,  0.24), 148, 0.40, 0.017, True,  6),
    ((-0.58,  0.12), 172, 0.38, 0.016, True,  7),
    ((-0.50, -0.10), 202, 0.28, 0.014, True,  8),
    ((-0.42,  0.28), 132, 0.36, 0.016, True,  9),
]
for spec in root_specs:
    add_root_tendril(*spec)
make_mesh_obj("Root_Tendrils", bm_roots, MAT_ROOT, parent=BaseCoil_Node)

# Segment C: Graceful S-Curved Rising Trunk (trimmed slightly inward to eliminate left green sliver!)
trunk_ctrl_w = [
    ( 0.08, -0.04, 0.23),
    ( 0.12, -0.04, 0.44),
    ( 0.03,  0.00, 0.66),
    (-0.07,  0.05, 0.86),
]
trunk_pts_l = [to_local(LowerTrunk_Node, p) for p in catmull_rom(trunk_ctrl_w, 20)]
trunk_rad = [0.144 - 0.016 * (i / 19.0) for i in range(20)]

bm_trunk_core = bmesh.new()
uv_tc = bm_trunk_core.loops.layers.uv.new("UVMap")
add_swept_tube(bm_trunk_core, uv_tc, trunk_pts_l, [r * 0.86 for r in trunk_rad], n_ring=12, v_scale=2.2)
make_mesh_obj("Trunk_InnerCore", bm_trunk_core, MAT_CHITIN_DARK, parent=LowerTrunk_Node)

bm_trunk_plates = bmesh.new()
uv_tp = bm_trunk_plates.loops.layers.uv.new("UVMap")
t_t, t_n, t_b = compute_frames(trunk_pts_l)
for i in range(1, len(trunk_pts_l), 2):
    r = trunk_rad[i]
    add_faceted_scute(
        bm_trunk_plates, uv_tp, trunk_pts_l[i], t_t[i], t_n[i], t_b[i],
        radius=r * 1.04, length=r * 1.04, flare=1.18, keel=0.18, chevron=0.74,
        lateral_flange=0.15, n_ring=16, world_dorsal=Vector((-1, 0, 0)), seed_phase=i * 0.9
    )
make_mesh_obj("Trunk_ArmorPlates", bm_trunk_plates, MAT_CHITIN, parent=LowerTrunk_Node, split_sharp_deg=48.0)

# Segment D: Upper Chest Thorax, Exposed Dark Ribcage, Compact Layered Pauldrons & Vivid Bio-Core
chest_ctrl_w = [
    (-0.07,  0.05, 0.86),
    (-0.09,  0.06, 1.04),
    (-0.11,  0.07, 1.20),
    (-0.14,  0.08, 1.30),
]
chest_pts_l = [to_local(UpperChest_Node, p) for p in catmull_rom(chest_ctrl_w, 16)]
chest_rad = [0.130, 0.136, 0.150, 0.164, 0.174, 0.176, 0.172, 0.164, 0.154, 0.144, 0.132, 0.122, 0.114, 0.106, 0.102, 0.098]

bm_chest_back = bmesh.new()
uv_cb = bm_chest_back.loops.layers.uv.new("UVMap")
add_swept_tube(bm_chest_back, uv_cb, chest_pts_l, [r * 0.78 for r in chest_rad], n_ring=12, v_scale=1.6)
make_mesh_obj("Chest_CoreSpine", bm_chest_back, MAT_CHITIN_DARK, parent=UpperChest_Node)

bm_core = bmesh.new()
uv_core = bm_core.loops.layers.uv.new("UVMap")
bmesh.ops.create_uvsphere(bm_core, u_segments=22, v_segments=16, radius=1.0)
core_center_l = to_local(UpperChest_Node, Vector((-0.08, 0.06, 1.11)))
for v in bm_core.verts:
    x0, y0, z0 = v.co.x, v.co.y, v.co.z
    bulge = 1.0 + 0.10 * math.sin(z0 * 3.0) * math.cos(math.atan2(y0, x0) * 2.0)
    v.co = core_center_l + Vector((x0 * 0.112 * bulge, y0 * 0.128 * bulge, z0 * 0.162))
for f in bm_core.faces:
    for loop in f.loops:
        co = loop.vert.co - core_center_l
        u = 0.5 + math.atan2(co.y, co.x) / (2.0 * math.pi)
        v_uv = float(np.clip((co.z / 0.162) * 0.5 + 0.5, 0.0, 1.0))
        loop[uv_core].uv = (u, v_uv)
make_mesh_obj("Bio_Core", bm_core, MAT_CORE, parent=UpperChest_Node)

bm_ribs = bmesh.new()
uv_rb = bm_ribs.loops.layers.uv.new("UVMap")

for side in (-1, 1):
    for k in range(6):
        frac = k / 5.0
        z_base = 0.95 + frac * 0.29
        w_spread = 0.155 + 0.036 * math.sin(frac * math.pi)
        f_reach  = 0.090 + 0.022 * math.sin(frac * math.pi)
        p0 = to_local(UpperChest_Node, Vector((-0.15, 0.06 + side * 0.04, z_base + 0.025)))
        p1 = to_local(UpperChest_Node, Vector((-0.09, 0.06 + side * w_spread, z_base + 0.02)))
        p2 = to_local(UpperChest_Node, Vector(( 0.03, 0.06 + side * (w_spread * 0.88), z_base - 0.015)))
        p3 = to_local(UpperChest_Node, Vector(( f_reach - 0.04, 0.06 + side * 0.018, z_base - 0.045)))
        rpts = catmull_rom([p0, p1, p2, p3], 14)
        rrads = [0.019 + 0.007 * math.sin((j / 13.0) * math.pi) for j in range(14)]
        add_swept_tube(bm_ribs, uv_rb, rpts, rrads, n_ring=9, v_scale=1.5)

sternum_pts = [to_local(UpperChest_Node, p) for p in catmull_rom([
    (0.02, 0.06, 0.88),
    (0.06, 0.06, 1.04),
    (0.06, 0.06, 1.18),
    (0.01, 0.06, 1.30),
], 14)]
add_swept_tube(bm_ribs, uv_rb, sternum_pts, [0.022 + 0.006 * math.sin((j/13.0)*math.pi) for j in range(14)], n_ring=8)

for side in (-1, 1):
    p_pts = [to_local(UpperChest_Node, p) for p in catmull_rom([
        (-0.12, 0.06 + side * 0.10, 1.08),
        (-0.15, 0.06 + side * 0.17, 1.19),
        (-0.18, 0.06 + side * 0.16, 1.28),
        (-0.28, 0.06 + side * 0.12, 1.34),
    ], 12)]
    p_rads = [0.028, 0.056, 0.074, 0.082, 0.080, 0.072, 0.062, 0.050, 0.038, 0.026, 0.015, 0.006]
    add_swept_tube(bm_ribs, uv_rb, p_pts, p_rads, n_ring=11)

    c_pts = [to_local(UpperChest_Node, p) for p in catmull_rom([
        ( 0.02, 0.06 + side * 0.08, 1.26),
        (-0.12, 0.06 + side * 0.16, 1.31),
        (-0.30, 0.06 + side * 0.11, 1.37),
    ], 10)]
    add_swept_tube(bm_ribs, uv_rb, c_pts, [0.024 * (1.0 - 0.72 * (j/9.0)) for j in range(10)], n_ring=8)

make_mesh_obj("Chest_Ribcage", bm_ribs, MAT_CHITIN, parent=UpperChest_Node)

# Segment E: Graceful Cobra S-Curved Armored Neck
neck_ctrl_w = [
    (-0.14,  0.08, 1.30),
    (-0.17,  0.08, 1.48),
    (-0.07,  0.05, 1.63),
    ( 0.07,  0.01, 1.63),
    ( 0.15,  0.00, 1.52),
]
neck_pts_l = [to_local(NeckUpper_Node, p) for p in catmull_rom(neck_ctrl_w, 20)]
neck_rad = [0.108 - 0.024 * (i / 19.0) for i in range(20)]

bm_neck_core = bmesh.new()
uv_nc = bm_neck_core.loops.layers.uv.new("UVMap")
add_swept_tube(bm_neck_core, uv_nc, neck_pts_l, [r * 0.86 for r in neck_rad], n_ring=12, v_scale=2.0)
make_mesh_obj("Neck_InnerCore", bm_neck_core, MAT_CHITIN_DARK, parent=NeckUpper_Node)

bm_neck_plates = bmesh.new()
uv_np = bm_neck_plates.loops.layers.uv.new("UVMap")
n_t, n_n, n_b = compute_frames(neck_pts_l)
for i in range(1, len(neck_pts_l), 2):
    r = neck_rad[i]
    add_faceted_scute(
        bm_neck_plates, uv_np, neck_pts_l[i], n_t[i], n_n[i], n_b[i],
        radius=r * 1.07, length=r * 0.94, flare=1.18, keel=0.22, chevron=0.38,
        lateral_flange=0.12, n_ring=14, world_dorsal=Vector((-0.4, 0, 0.91)), seed_phase=i * 1.1
    )
make_mesh_obj("Neck_ArmorPlates", bm_neck_plates, MAT_CHITIN, parent=NeckUpper_Node, split_sharp_deg=48.0)

# ---------------------------------------------------------------------------
# 6. Sleek Crested Serpent Head + 6 Gracefully Curled Bioluminescent Whisker Tendrils
# ---------------------------------------------------------------------------
bm_head = bmesh.new()
uv_hd = bm_head.loops.layers.uv.new("UVMap")

head_ctrl = [
    (-0.04, 0.0,  0.07),
    ( 0.05, 0.0, -0.02),
    ( 0.14, 0.0, -0.14),
    ( 0.22, 0.0, -0.29),
]
h_pts = catmull_rom(head_ctrl, 16)
h_rads = [0.090, 0.098, 0.104, 0.100, 0.094, 0.085, 0.075, 0.064, 0.055, 0.046, 0.039, 0.032, 0.025, 0.018, 0.011, 0.004]
def head_profile(ang, u):
    rx = math.cos(ang) * 1.24
    ry = math.sin(ang) * 0.84
    if math.cos(ang) > 0.25:
        rx *= 1.18
    return rx, ry
add_swept_tube(bm_head, uv_hd, h_pts, h_rads, n_ring=14, profile_fn=head_profile, v_scale=1.5)

for k in range(5):
    u = 0.08 + k * 0.17
    idx = min(int(u * (len(h_pts) - 1)), len(h_pts) - 2)
    ht = (h_pts[idx+1] - h_pts[idx]).normalized()
    add_faceted_scute(
        bm_head, uv_hd, h_pts[idx], ht, Vector((0, 0, 1)), Vector((0, 1, 0)),
        radius=h_rads[idx] * 1.10, length=0.068, flare=1.20, keel=0.24, chevron=0.36,
        lateral_flange=0.12, n_ring=14, world_dorsal=Vector((0.45, 0, 0.89)), seed_phase=k
    )

jaw_pts = catmull_rom([
    (0.02, 0.0, -0.06),
    (0.09, 0.0, -0.18),
    (0.16, 0.0, -0.30),
], 10)
add_swept_tube(bm_head, uv_hd, jaw_pts, [0.038 * (1.0 - 0.82 * (j/9.0)) for j in range(10)], n_ring=9)
make_mesh_obj("Head_Skull", bm_head, MAT_CHITIN, parent=Head_Node, split_sharp_deg=48.0)

bm_tendrils = bmesh.new()
uv_td = bm_tendrils.loops.layers.uv.new("UVMap")

tendril_curves = [
    [(0.05, -0.04, 0.05), (0.11, -0.11, 0.18), (0.10, -0.14, 0.30), (0.04, -0.13, 0.36), (-0.01, -0.09, 0.32)],
    [(0.09, -0.05, -0.04), (0.19, -0.12, -0.03), (0.25, -0.16, 0.03), (0.24, -0.15, 0.09), (0.18, -0.11, 0.09)],
    [(0.10, -0.04, -0.09), (0.21, -0.12, -0.17), (0.31, -0.20, -0.26), (0.34, -0.22, -0.35), (0.27, -0.18, -0.41), (0.22, -0.14, -0.36)],
    [(0.10,  0.03, -0.16), (0.09,  0.05, -0.29), (0.12,  0.02, -0.41), (0.16, -0.04, -0.49), (0.11, -0.08, -0.50), (0.07, -0.06, -0.45)],
    [(0.01,  0.05,  0.02), (-0.11,  0.13,  0.13), (-0.24,  0.18,  0.22), (-0.35,  0.17,  0.24), (-0.39,  0.13,  0.18)],
    [(0.05,  0.05, -0.07), (-0.09,  0.14, -0.07), (-0.24,  0.20, -0.04), (-0.35,  0.22, -0.11), (-0.34,  0.18, -0.19)],
]
for curve in tendril_curves:
    tpts = catmull_rom(curve, 24)
    trads = [0.012 * (1.0 - 0.72 * (j / 23.0)) for j in range(24)]
    add_swept_tube(bm_tendrils, uv_td, tpts, trads, n_ring=7, v_scale=1.0)
make_mesh_obj("Head_Tendrils", bm_tendrils, MAT_TENDRIL, parent=Head_Node)

# ---------------------------------------------------------------------------
# 7. Sweeping Iridescent Scalloped Dorsal Fin Sail (tuned crown + lower-right lobe!)
# ---------------------------------------------------------------------------
bm_spines = bmesh.new()
uv_sp = bm_spines.loops.layers.uv.new("UVMap")

spine_specs_w = [
    # 1. Front crown spine curving neatly over head
    (( 0.14, -0.03, 1.60), ( 0.12, -0.03, 1.78), ( 0.07, -0.02, 1.93), 0.020),
    # 2. Tallest peak crest spine!
    (( 0.00,  0.00, 1.63), (-0.10,  0.03, 1.88), (-0.22,  0.07, 2.08), 0.026),
    # 3. Upper-back crest spine
    ((-0.10,  0.03, 1.56), (-0.31,  0.10, 1.80), (-0.54,  0.18, 1.97), 0.025),
    # 4. Wide sweeping upper-mid spine
    ((-0.12,  0.03, 1.46), (-0.44,  0.14, 1.65), (-0.79,  0.28, 1.79), 0.024),
    # 5. Widest sweeping mid spine
    ((-0.12,  0.03, 1.34), (-0.49,  0.17, 1.42), (-0.88,  0.33, 1.44), 0.023),
    # 6. Lower-mid back spine
    ((-0.10,  0.03, 1.20), (-0.43,  0.15, 1.19), (-0.77,  0.29, 1.11), 0.021),
    # 7. Lower back spine behind thorax
    ((-0.06,  0.02, 1.06), (-0.34,  0.12, 1.01), (-0.61,  0.23, 0.92), 0.018),
    # 8. Small trailing dorsal fin spine
    ((-0.02,  0.01, 0.92), (-0.18,  0.06, 0.87), (-0.34,  0.12, 0.77), 0.015),
]

sampled_spines_l = []
N_SPINE = 14
for root_w, mid_w, tip_w, r0 in spine_specs_w:
    pts_l = [to_local(NeckUpper_Node, p) for p in catmull_rom([root_w, mid_w, tip_w], N_SPINE)]
    sampled_spines_l.append(pts_l)
    rads = []
    for j in range(N_SPINE):
        u = j / (N_SPINE - 1)
        knuckle = 1.0 + 0.18 * math.exp(-((u - 0.34) / 0.08) ** 2) + 0.16 * math.exp(-((u - 0.68) / 0.07) ** 2)
        rads.append(r0 * (1.0 - 0.86 * u) * knuckle)
    add_swept_tube(bm_spines, uv_sp, pts_l, rads, n_ring=8, v_scale=2.0)

make_mesh_obj("Fin_Spines", bm_spines, MAT_SPINE, parent=NeckUpper_Node)

bm_fin = bmesh.new()
uv_fn = bm_fin.loops.layers.uv.new("UVMap")

N_U_SEG = 8
N_V_SEG = 10

for s_idx in range(len(sampled_spines_l) - 1):
    spA = sampled_spines_l[s_idx]
    spB = sampled_spines_l[s_idx + 1]
    grid = []
    for iu in range(N_U_SEG + 1):
        fu = iu / N_U_SEG
        scallop = 0.90 - 0.22 * math.sin(fu * math.pi)
        col = []
        for iv in range(N_V_SEG + 1):
            fv = iv / N_V_SEG
            v_eff = fv * (0.90 - (0.90 - scallop) * (fv ** 1.30))
            f_idx = v_eff * (N_SPINE - 1)
            i0 = min(int(f_idx), N_SPINE - 2)
            ft = f_idx - i0
            pA = spA[i0].lerp(spA[i0 + 1], ft)
            pB = spB[i0].lerp(spB[i0 + 1], ft)
            p = pA.lerp(pB, fu)
            p.y += 0.015 * math.sin(fu * math.pi) * (fv ** 1.2) * (1 if s_idx % 2 == 0 else -1)
            col.append(bm_fin.verts.new(p))
        grid.append(col)

    u_base = s_idx / (len(sampled_spines_l) - 1)
    u_step = 1.0 / (len(sampled_spines_l) - 1)
    for iu in range(N_U_SEG):
        u0 = u_base + (iu / N_U_SEG) * u_step
        u1 = u_base + ((iu + 1) / N_U_SEG) * u_step
        for iv in range(N_V_SEG):
            v0 = iv / N_V_SEG
            v1 = (iv + 1) / N_V_SEG
            try:
                f = bm_fin.faces.new((grid[iu][iv], grid[iu+1][iv], grid[iu+1][iv+1], grid[iu][iv+1]))
                for loop, uv in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                    loop[uv_fn].uv = uv
            except ValueError:
                pass

make_mesh_obj("Fin_Membrane", bm_fin, MAT_FIN, parent=NeckUpper_Node)

# ---------------------------------------------------------------------------
# 8. Ground Alignment Verification (Z-min == 0.000 -> Y-min == 0 in glTF)
# ---------------------------------------------------------------------------
bpy.context.view_layer.update()
min_z = 1e9
for obj in bpy.data.objects:
    if obj.type == 'MESH':
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            if wc.z < min_z:
                min_z = wc.z
if abs(min_z) > 1e-5:
    Root.location.z -= min_z
    bpy.context.view_layer.update()
print(f"GROUND_ALIGNED: shifted by {-min_z:.5f}, new min_z=0.0000")

# ---------------------------------------------------------------------------
# 9. Real 2K Cycles AO Bake (TEXCOORD_1 / UVMap_AO)
# ---------------------------------------------------------------------------
if not NO_BAKE:
    ao_meshes = [o for o in bpy.data.objects if o.type == 'MESH' and o.name not in ("Fin_Membrane", "Bio_Core", "Head_Tendrils")]
    for o in ao_meshes:
        if "UVMap_AO" not in o.data.uv_layers:
            o.data.uv_layers.new(name="UVMap_AO")
        o.data.uv_layers.active = o.data.uv_layers["UVMap_AO"]

    bpy.ops.object.select_all(action='DESELECT')
    for o in ao_meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = ao_meshes[0]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.008)
    bpy.ops.object.mode_set(mode='OBJECT')

    ao_img = bpy.data.images.new("Baked_AO", width=AO_SIZE, height=AO_SIZE, alpha=False)
    ao_path = os.path.join(TEX_DIR, "baked_ao.png")

    bake_nodes = []
    seen_mats = set()
    for o in ao_meshes:
        for slot in o.material_slots:
            mat = slot.material
            if mat and mat.use_nodes and mat.name not in seen_mats:
                seen_mats.add(mat.name)
                nt = mat.node_tree
                bnode = nt.nodes.new("ShaderNodeTexImage")
                bnode.image = ao_img
                bnode.name = "AO_Bake_Target"
                for n in nt.nodes:
                    n.select = False
                bnode.select = True
                nt.nodes.active = bnode
                bake_nodes.append((mat, bnode))

    scene.render.bake.margin = 4
    scene.render.bake.use_clear = True
    if not scene.world:
        scene.world = bpy.data.worlds.new("World")
    scene.world.light_settings.distance = 0.35
    print(f"Baking {AO_SIZE}x{AO_SIZE} Cycles AO ({scene.cycles.samples} samples) across {len(ao_meshes)} meshes...")
    bpy.ops.object.bake(type='AO')
    ao_img.filepath_raw = ao_path
    ao_img.file_format = 'PNG'
    ao_img.save()

    im_ao = Image.open(ao_path).convert("L")
    arr_ao = np.array(im_ao, dtype=np.float32) / 255.0
    arr_ao = np.clip(np.power(arr_ao, 1.25) * 0.88 + 0.12, 0.12, 1.0)
    save_opt(Image.fromarray((arr_ao * 255).astype(np.uint8), mode='L'), ao_path)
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
# 10. STAR-SIM GLTF ANIMATIONS (Idle, Walk, Attack)
# ---------------------------------------------------------------------------
bio_core_obj = bpy.data.objects["Bio_Core"]
tendrils_obj = bpy.data.objects["Head_Tendrils"]

def kf_prop(obj, data_path, frame):
    if not obj.animation_data:
        obj.animation_data_create()
    if not obj.animation_data.action:
        obj.animation_data.action = bpy.data.actions.new(name="tmp")
    obj.keyframe_insert(data_path=data_path, frame=frame)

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
    c = math.cos(2.0 * math.pi * t)
    LowerTrunk_Node.rotation_euler = (0.025 * s, 0.020 * c, 0.030 * s)
    UpperChest_Node.rotation_euler = (0.030 * c, 0.028 * s, -0.025 * c)
    NeckUpper_Node.rotation_euler  = (-0.035 * s, 0.040 * c, 0.035 * s)
    Head_Node.rotation_euler       = (0.030 * c, -0.045 * s, 0.020 * c)
    pulse = 1.0 + 0.055 * (0.5 + 0.5 * math.sin(4.0 * math.pi * t))
    bio_core_obj.scale = (pulse, pulse, pulse)
    tendrils_obj.rotation_euler = (0.04 * s, 0.05 * c, 0.03 * s)
    for o in (LowerTrunk_Node, UpperChest_Node, NeckUpper_Node, Head_Node, tendrils_obj):
        kf_prop(o, "rotation_euler", f)
    kf_prop(bio_core_obj, "scale", f)
    return [LowerTrunk_Node, UpperChest_Node, NeckUpper_Node, Head_Node, tendrils_obj, bio_core_obj]

def walk_pose(t, f):
    s = math.sin(2.0 * math.pi * t)
    c = math.cos(2.0 * math.pi * t)
    BaseCoil_Node.rotation_euler   = (0.0, 0.0, 0.08 * s)
    LowerTrunk_Node.rotation_euler = (0.06 * s, 0.08, -0.06 * s)
    UpperChest_Node.rotation_euler = (-0.07 * c, 0.05 * s, 0.07 * c)
    NeckUpper_Node.rotation_euler  = (0.08 * s, -0.06, -0.08 * s)
    Head_Node.rotation_euler       = (-0.05 * c, -0.04, 0.06 * c)
    tendrils_obj.rotation_euler    = (0.06 * s, -0.10, 0.06 * c)
    for o in (BaseCoil_Node, LowerTrunk_Node, UpperChest_Node, NeckUpper_Node, Head_Node, tendrils_obj):
        kf_prop(o, "rotation_euler", f)
    return [BaseCoil_Node, LowerTrunk_Node, UpperChest_Node, NeckUpper_Node, Head_Node, tendrils_obj]

def attack_pose(t, f):
    if t < 0.38:
        u = math.sin((t / 0.38) * math.pi * 0.5)
        pitch_trunk, pitch_chest, pitch_neck, pitch_head = -0.14 * u, -0.18 * u, -0.16 * u, -0.10 * u
        surge = 1.0 + 0.16 * u
    elif t < 0.65:
        u = (t - 0.38) / 0.27
        su = math.sin(u * math.pi * 0.5)
        pitch_trunk = -0.14 + 0.36 * su
        pitch_chest = -0.18 + 0.44 * su
        pitch_neck  = -0.16 + 0.38 * su
        pitch_head  = -0.10 + 0.24 * su
        surge = 1.16 + 0.12 * math.sin(u * math.pi)
    else:
        u = (t - 0.65) / 0.35
        cu = math.cos(u * math.pi * 0.5)
        pitch_trunk, pitch_chest, pitch_neck, pitch_head = 0.22 * cu, 0.26 * cu, 0.22 * cu, 0.14 * cu
        surge = 1.0 + 0.16 * cu

    LowerTrunk_Node.rotation_euler = (0.0, pitch_trunk, 0.0)
    UpperChest_Node.rotation_euler = (0.0, pitch_chest, 0.0)
    NeckUpper_Node.rotation_euler  = (0.0, pitch_neck, 0.0)
    Head_Node.rotation_euler       = (0.0, pitch_head, 0.0)
    bio_core_obj.scale             = (surge, surge, surge)
    tendrils_obj.rotation_euler    = (0.0, -pitch_neck * 0.5, 0.0)
    for o in (LowerTrunk_Node, UpperChest_Node, NeckUpper_Node, Head_Node, tendrils_obj):
        kf_prop(o, "rotation_euler", f)
    kf_prop(bio_core_obj, "scale", f)
    return [LowerTrunk_Node, UpperChest_Node, NeckUpper_Node, Head_Node, tendrils_obj, bio_core_obj]

make_clip("Idle", 49, idle_pose)
make_clip("Walk", 33, walk_pose)
make_clip("Attack", 25, attack_pose)

for o in (BaseCoil_Node, LowerTrunk_Node, UpperChest_Node, NeckUpper_Node, Head_Node, tendrils_obj):
    o.rotation_euler = (0.0, 0.0, 0.0)
bio_core_obj.scale = (1.0, 1.0, 1.0)
bpy.context.view_layer.update()

# ---------------------------------------------------------------------------
# 11. EXPORT GLB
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
    export_image_format='AUTO',
    export_texcoords=True,
    export_normals=True,
)
print(f"EXPORTED: {OUT_GLB} ({os.path.getsize(OUT_GLB):,} bytes)")
