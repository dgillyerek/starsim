import bpy, bmesh, math, os, sys, random, struct
from mathutils import Vector, Matrix, Euler
import numpy as np
from PIL import Image, ImageFilter

TEX_RES = int(os.environ.get("TEX_RES", "2048"))
BAKE_SAMPLES = int(os.environ.get("BAKE_SAMPLES", "20"))
OUT_GLB = os.environ.get("OUT_GLB", "/workspace/xenovir-tendril-match/work/xenovir_tendril_v8.glb")
TEX_DIR = os.environ.get("TEX_DIR", "/workspace/xenovir-tendril-match/work/tex_v8")
TARGET_HEIGHT = 1.4261783361434937

os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
random.seed(42)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = BAKE_SAMPLES
scene.cycles.use_denoising = False

# ==============================================================================
# PROCEDURAL 1024x512 SILKY ORGANIC BIOLUMINESCENT ORB TEXTURE
# ==============================================================================
def generate_orb_textures(tex_dir):
    W, H = 1024, 512
    u = np.linspace(0, 1, W, endpoint=False)
    v = np.linspace(1, 0, H)
    uu, vv = np.meshgrid(u, v)
    theta = (uu - 0.5) * 2.0 * np.pi
    phi = (vv - 0.5) * np.pi
    sx = np.cos(phi) * np.cos(theta)
    sy = np.cos(phi) * np.sin(theta)
    sz = np.sin(phi)

    rng = np.random.RandomState(23)
    pts = rng.normal(size=(18, 3))
    pts /= np.linalg.norm(pts, axis=1, keepdims=True)

    wx = sx + 0.16 * np.sin(sy * 3.6 + sz * 3.1)
    wy = sy + 0.16 * np.cos(sz * 3.6 - sx * 3.1)
    wz = sz + 0.16 * np.sin(sx * 3.6 + sy * 3.1)

    d1 = np.full((H, W), 1e9, dtype=np.float32)
    d2 = np.full((H, W), 1e9, dtype=np.float32)
    for p in pts:
        dist = np.sqrt((wx - p[0])**2 + (wy - p[1])**2 + (wz - p[2])**2).astype(np.float32)
        m = dist < d1
        d2 = np.where(m, d1, np.minimum(d2, dist))
        d1 = np.where(m, dist, d1)

    vein_main = np.power(np.clip(1.0 - (d2 - d1) / 0.14, 0.0, 1.0), 1.9)

    pts2 = rng.normal(size=(42, 3))
    pts2 /= np.linalg.norm(pts2, axis=1, keepdims=True)
    e1 = np.full((H, W), 1e9, dtype=np.float32)
    e2 = np.full((H, W), 1e9, dtype=np.float32)
    for p in pts2:
        dist = np.sqrt((sx - p[0])**2 + (sy - p[1])**2 + (sz - p[2])**2).astype(np.float32)
        m = dist < e1
        e2 = np.where(m, e1, np.minimum(e2, dist))
        e1 = np.where(m, dist, e1)
    vein_fine = np.power(np.clip(1.0 - (e2 - e1) / 0.07, 0.0, 1.0), 2.5) * 0.28

    vein_raw = np.clip(vein_main * 0.85 + vein_fine, 0.0, 1.0)
    vein_im = Image.fromarray((vein_raw * 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(radius=1.8))
    vein = np.array(vein_im, dtype=np.float32) / 255.0

    def blob(bx, by, bz, sigma):
        d = np.sqrt((sx - bx)**2 + (sy - by)**2 + (sz - bz)**2)
        return np.exp(-(d*d) / (2 * sigma * sigma))

    heart = 0.96 * blob(-0.05, -0.96, -0.05, 0.48) + 0.55 * blob(0.0, 0.96, 0.0, 0.48)
    heart = np.clip(heart, 0.0, 1.0)

    mag = (
        0.78 * blob(0.46, -0.80, 0.36, 0.30) +
        0.48 * blob(-0.14, -0.84, -0.50, 0.28) +
        0.45 * blob(-0.45, 0.80, 0.35, 0.32)
    )
    mag = np.clip(mag, 0.0, 1.0)

    r = 0.06 + 0.16 * vein + 0.19 * heart + 0.44 * mag * (1.0 - 0.45 * vein)
    g = 0.26 + 0.40 * vein + 0.44 * heart - 0.14 * mag
    b = 0.29 + 0.36 * vein + 0.32 * heart + 0.24 * mag

    a = np.clip(0.50 + 0.32 * vein + 0.18 * heart + 0.08 * mag, 0.45, 0.90)

    rgba = np.stack([
        np.clip(r * 255, 0, 255),
        np.clip(g * 255, 0, 255),
        np.clip(b * 255, 0, 255),
        np.clip(a * 255, 0, 255),
    ], axis=-1).astype(np.uint8)
    alb_path = os.path.join(tex_dir, "orb_rgba.png")
    Image.fromarray(rgba, mode="RGBA").save(alb_path)

    er = 0.04 + 0.18 * vein + 0.21 * heart + 0.40 * mag
    eg = 0.18 + 0.42 * vein + 0.48 * heart - 0.12 * mag
    eb = 0.20 + 0.38 * vein + 0.34 * heart + 0.26 * mag
    em_rgb = np.stack([
        np.clip(er * 255, 0, 255),
        np.clip(eg * 255, 0, 255),
        np.clip(eb * 255, 0, 255),
    ], axis=-1).astype(np.uint8)
    em_path = os.path.join(tex_dir, "orb_emissive.png")
    Image.fromarray(em_rgb, mode="RGB").save(em_path)
    return alb_path, em_path

orb_alb_path, orb_em_path = generate_orb_textures(TEX_DIR)

# ==============================================================================
# DARK MOODY XENOVIR PROCEDURAL MATERIALS
# ==============================================================================
def make_chitin_mat(name, base_col=(0.028, 0.020, 0.029, 1.0), hi_col=(0.088, 0.064, 0.086, 1.0),
                    dark_col=(0.004, 0.003, 0.005, 1.0), rough_base=0.33, bump_str=0.64,
                    scale_macro=9.0, scale_micro=38.0, metallic=0.04):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")

    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = scale_macro
    n1.inputs["Detail"].default_value = 9.0
    n1.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = scale_micro
    n2.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], n2.inputs["Vector"])

    v1 = nt.nodes.new("ShaderNodeTexVoronoi")
    v1.feature = 'DISTANCE_TO_EDGE'
    v1.inputs["Scale"].default_value = scale_micro * 0.72
    nt.links.new(tc.outputs["Object"], v1.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 12
    ao.inputs["Distance"].default_value = 0.16

    mix1 = nt.nodes.new("ShaderNodeMix")
    mix1.data_type = 'RGBA'
    mix1.inputs["A"].default_value = base_col
    mix1.inputs["B"].default_value = hi_col
    nt.links.new(n1.outputs["Fac"], mix1.inputs["Factor"])

    pow_ao = nt.nodes.new("ShaderNodeMath")
    pow_ao.operation = 'POWER'
    pow_ao.inputs[1].default_value = 2.4
    nt.links.new(ao.outputs["AO"], pow_ao.inputs[0])

    mix2 = nt.nodes.new("ShaderNodeMix")
    mix2.data_type = 'RGBA'
    mix2.inputs["A"].default_value = dark_col
    nt.links.new(pow_ao.outputs["Value"], mix2.inputs["Factor"])
    nt.links.new(mix1.outputs["Result"], mix2.inputs["B"])
    nt.links.new(mix2.outputs["Result"], bsdf.inputs["Base Color"])

    r_map = nt.nodes.new("ShaderNodeMapRange")
    r_map.inputs["From Min"].default_value = 0.2
    r_map.inputs["From Max"].default_value = 0.8
    r_map.inputs["To Min"].default_value = max(0.18, rough_base - 0.13)
    r_map.inputs["To Max"].default_value = min(0.76, rough_base + 0.15)
    nt.links.new(n1.outputs["Fac"], r_map.inputs["Value"])
    nt.links.new(r_map.outputs["Result"], bsdf.inputs["Roughness"])

    bsdf.inputs["Metallic"].default_value = metallic

    b_add = nt.nodes.new("ShaderNodeMath")
    b_add.operation = 'ADD'
    nt.links.new(n1.outputs["Fac"], b_add.inputs[0])
    v_sc = nt.nodes.new("ShaderNodeMath")
    v_sc.operation = 'MULTIPLY'
    v_sc.inputs[1].default_value = 0.45
    nt.links.new(v1.outputs["Distance"], v_sc.inputs[0])
    nt.links.new(v_sc.outputs["Value"], b_add.inputs[1])

    b_add2 = nt.nodes.new("ShaderNodeMath")
    b_add2.operation = 'ADD'
    nt.links.new(b_add.outputs["Value"], b_add2.inputs[0])
    n2_sc = nt.nodes.new("ShaderNodeMath")
    n2_sc.operation = 'MULTIPLY'
    n2_sc.inputs[1].default_value = 0.30
    nt.links.new(n2.outputs["Fac"], n2_sc.inputs[0])
    nt.links.new(n2_sc.outputs["Value"], b_add2.inputs[1])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_str
    bump.inputs["Distance"].default_value = 0.015
    nt.links.new(b_add2.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

def make_glow_mycelium_mat(name, base_col=(0.024, 0.12, 0.13, 1.0), em_col=(0.10, 0.44, 0.43, 1.0), em_str=0.52, radial_fade=True):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 14.0
    n1.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    bsdf.inputs["Base Color"].default_value = base_col
    bsdf.inputs["Roughness"].default_value = 0.30
    bsdf.inputs["Metallic"].default_value = 0.0

    em_mix = nt.nodes.new("ShaderNodeMix")
    em_mix.data_type = 'RGBA'
    em_mix.inputs["A"].default_value = (em_col[0]*0.30, em_col[1]*0.30, em_col[2]*0.30, 1.0)
    em_mix.inputs["B"].default_value = em_col
    nt.links.new(n1.outputs["Fac"], em_mix.inputs["Factor"])

    if radial_fade:
        vlen = nt.nodes.new("ShaderNodeVectorMath")
        vlen.operation = 'LENGTH'
        nt.links.new(tc.outputs["Object"], vlen.inputs[0])
        rmap = nt.nodes.new("ShaderNodeMapRange")
        rmap.inputs["From Min"].default_value = 0.48
        rmap.inputs["From Max"].default_value = 0.96
        rmap.inputs["To Min"].default_value = 1.0
        rmap.inputs["To Max"].default_value = 0.28
        nt.links.new(vlen.outputs["Value"], rmap.inputs["Value"])
        fade_mix = nt.nodes.new("ShaderNodeMix")
        fade_mix.data_type = 'RGBA'
        fade_mix.inputs["A"].default_value = (0.01, 0.045, 0.05, 1.0)
        nt.links.new(rmap.outputs["Result"], fade_mix.inputs["Factor"])
        nt.links.new(em_mix.outputs["Result"], fade_mix.inputs["B"])
        nt.links.new(fade_mix.outputs["Result"], bsdf.inputs["Emission Color"])
    else:
        nt.links.new(em_mix.outputs["Result"], bsdf.inputs["Emission Color"])

    bsdf.inputs["Emission Strength"].default_value = em_str

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.28
    bump.inputs["Distance"].default_value = 0.01
    nt.links.new(n1.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

mat_claw = make_chitin_mat(
    "Mat_Claw",
    base_col=(0.028, 0.020, 0.028, 1.0),
    hi_col=(0.098, 0.070, 0.090, 1.0),
    dark_col=(0.005, 0.003, 0.006, 1.0),
    rough_base=0.31, bump_str=0.66, scale_macro=8.5, scale_micro=36.0, metallic=0.04
)
mat_plate = make_chitin_mat(
    "Mat_Plate",
    base_col=(0.032, 0.024, 0.035, 1.0),
    hi_col=(0.096, 0.072, 0.098, 1.0),
    dark_col=(0.005, 0.004, 0.007, 1.0),
    rough_base=0.31, bump_str=0.64, scale_macro=11.0, scale_micro=42.0, metallic=0.05
)
mat_flesh = make_chitin_mat(
    "Mat_Flesh",
    base_col=(0.040, 0.025, 0.034, 1.0),
    hi_col=(0.118, 0.076, 0.096, 1.0),
    dark_col=(0.004, 0.003, 0.005, 1.0),
    rough_base=0.28, bump_str=0.70, scale_macro=12.0, scale_micro=44.0, metallic=0.03
)
mat_cavity = make_chitin_mat(
    "Mat_Cavity",
    base_col=(0.005, 0.003, 0.006, 1.0),
    hi_col=(0.011, 0.007, 0.013, 1.0),
    dark_col=(0.002, 0.001, 0.002, 1.0),
    rough_base=0.72, bump_str=0.30, scale_macro=12.0, scale_micro=24.0, metallic=0.0
)
mat_tendon = make_chitin_mat(
    "Mat_Tendon",
    base_col=(0.11, 0.052, 0.074, 1.0),
    hi_col=(0.24, 0.125, 0.155, 1.0),
    dark_col=(0.022, 0.010, 0.016, 1.0),
    rough_base=0.26, bump_str=0.40, scale_macro=15.0, scale_micro=32.0, metallic=0.03
)
mat_root_dark = make_chitin_mat(
    "Mat_RootDark",
    base_col=(0.028, 0.020, 0.031, 1.0),
    hi_col=(0.084, 0.062, 0.088, 1.0),
    dark_col=(0.005, 0.004, 0.007, 1.0),
    rough_base=0.34, bump_str=0.46, scale_macro=12.0, scale_micro=36.0, metallic=0.04
)
mat_mycelium = make_glow_mycelium_mat(
    "Mat_Mycelium",
    base_col=(0.024, 0.12, 0.13, 1.0),
    em_col=(0.10, 0.44, 0.43, 1.0),
    em_str=0.52,
    radial_fade=True
)
mat_well_glow = make_glow_mycelium_mat(
    "Mat_WellGlow",
    base_col=(0.05, 0.24, 0.26, 1.0),
    em_col=(0.14, 0.48, 0.48, 1.0),
    em_str=0.44,
    radial_fade=False
)

# ==============================================================================
# DIRECT GLTF PBR MATERIALS FOR TRANSLUCENT ORB
# ==============================================================================
def make_textured_orb_mat(alb_path, em_path):
    mat = bpy.data.materials.new("Xenovir_Orb_Shell")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    t_alb = nt.nodes.new("ShaderNodeTexImage")
    im_a = bpy.data.images.load(alb_path)
    im_a.colorspace_settings.name = 'sRGB'
    im_a.pack()
    t_alb.image = im_a

    t_em = nt.nodes.new("ShaderNodeTexImage")
    im_e = bpy.data.images.load(em_path)
    im_e.colorspace_settings.name = 'sRGB'
    im_e.pack()
    t_em.image = im_e

    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(t_alb.outputs["Alpha"], bsdf.inputs["Alpha"])
    nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.88
    bsdf.inputs["Roughness"].default_value = 0.04
    bsdf.inputs["Metallic"].default_value = 0.05
    mat.blend_method = 'BLEND'
    return mat

def make_blend_mat(name, base_col, em_col, em_str, alpha, rough=0.18, metal=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = base_col
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Alpha"].default_value = alpha
    bsdf.inputs["Emission Color"].default_value = em_col
    bsdf.inputs["Emission Strength"].default_value = em_str
    mat.blend_method = 'BLEND'
    return mat

mat_orb_shell  = make_textured_orb_mat(orb_alb_path, orb_em_path)
mat_orb_vein   = make_blend_mat("Xenovir_Orb_Veins",  (0.20, 0.72, 0.68, 1.0), (0.12, 0.48, 0.45, 1.0), 0.34, alpha=0.42, rough=0.18)
mat_mucous     = make_blend_mat("Xenovir_Mucous_Web", (0.16, 0.56, 0.58, 1.0), (0.10, 0.42, 0.44, 1.0), 0.38, alpha=0.48, rough=0.14)
mat_spore      = make_blend_mat("Xenovir_Spore_Glow", (0.34, 0.88, 0.85, 1.0), (0.24, 0.74, 0.72, 1.0), 0.70, alpha=0.86, rough=0.12)

# ==============================================================================
# GEOMETRY HELPERS
# ==============================================================================
opaque_objs = []
direct_objs = []

def link_obj(obj, mat, is_direct=False):
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    if is_direct:
        direct_objs.append(obj)
    else:
        opaque_objs.append(obj)
    return obj

def smooth_shade(obj):
    for p in obj.data.polygons:
        p.use_smooth = True

def eval_catmull(pts, n_samples):
    P = [Vector(p) for p in pts]
    if len(P) < 2:
        return P
    ext = [P[0] + (P[0] - P[1])] + P + [P[-1] + (P[-1] - P[-2])]
    out = []
    segs = len(P) - 1
    for i in range(n_samples):
        u = i / max(n_samples - 1, 1) * segs
        idx = min(int(u), segs - 1)
        t = u - idx
        p0, p1, p2, p3 = ext[idx], ext[idx+1], ext[idx+2], ext[idx+3]
        t2, t3 = t*t, t*t*t
        val = 0.5 * ((2*p1) + (-p0 + p2)*t + (2*p0 - 5*p1 + 4*p2 - p3)*t2 + (-p0 + 3*p1 - 3*p2 + p3)*t3)
        out.append(val)
    return out

def interp_list(vals, n_samples):
    out = []
    segs = len(vals) - 1
    for i in range(n_samples):
        u = i / max(n_samples - 1, 1) * segs
        idx = min(int(u), segs - 1)
        t = u - idx
        v0, v1 = vals[idx], vals[idx+1]
        if isinstance(v0, (tuple, list)):
            out.append((v0[0]*(1-t)+v1[0]*t, v0[1]*(1-t)+v1[1]*t))
        else:
            out.append(v0*(1-t) + v1*t)
    return out

def create_tube(name, pts, radii, mat, segs=12, is_direct=False, flute_n=0, flute_amp=0.0, cap_ends=True):
    bm = bmesh.new()
    n_pts = len(pts)
    rings = []
    prev_n = None
    for i, p in enumerate(pts):
        p = Vector(p)
        if i == 0:
            t = (Vector(pts[1]) - p).normalized()
        elif i == n_pts - 1:
            t = (p - Vector(pts[i-1])).normalized()
        else:
            t = (Vector(pts[i+1]) - Vector(pts[i-1])).normalized()
        if t.length < 1e-6:
            t = Vector((0, 0, 1))
        if prev_n is None:
            up = Vector((0, 0, 1)) if abs(t.z) < 0.92 else Vector((1, 0, 0))
            n = t.cross(up).normalized()
        else:
            n = prev_n - t * prev_n.dot(t)
            if n.length < 1e-6:
                up = Vector((0, 0, 1)) if abs(t.z) < 0.92 else Vector((1, 0, 0))
                n = t.cross(up).normalized()
            else:
                n.normalize()
        b = t.cross(n).normalized()
        prev_n = n

        r = radii[i]
        ring = []
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            mod = 1.0 + flute_amp * math.cos(flute_n * ang) if flute_n > 0 else 1.0
            rx, ry = (r[0]*mod, r[1]*mod) if isinstance(r, (tuple, list)) else (r*mod, r*mod)
            pos = p + n * (math.cos(ang) * rx) + b * (math.sin(ang) * ry)
            ring.append(bm.verts.new(pos))
        rings.append(ring)

    for i in range(n_pts - 1):
        r0, r1 = rings[i], rings[i+1]
        for s in range(segs):
            s2 = (s + 1) % segs
            bm.faces.new((r0[s], r0[s2], r1[s2], r1[s]))
    if cap_ends:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    smooth_shade(obj)
    return link_obj(obj, mat, is_direct=is_direct)

# ==============================================================================
# 1. SCULPTED BASE MOUND (COMPACT BOTTOM + TALLER ORGANIC FENESTRATED DOME)
# ==============================================================================
def build_base_mound():
    bm = bmesh.new()
    segs = 64
    prof = [
        (0.42, 0.00),
        (0.41, 0.07),
        (0.39, 0.16),
        (0.35, 0.27),
        (0.30, 0.38),
        (0.26, 0.48),
        (0.24, 0.55),
        (0.22, 0.57),
        (0.20, 0.53),
        (0.16, 0.48),
        (0.12, 0.44),
        (0.06, 0.42),
        (0.01, 0.42),
    ]
    vert_rings = []
    for ri, (rad, z) in enumerate(prof):
        ring = []
        for si in range(segs):
            ang = 2.0 * math.pi * si / segs
            x_bias = 1.0 + 0.16 * (math.cos(ang) ** 2) + 0.14 * max(0.0, math.sin(ang)) - 0.05 * max(0.0, -math.sin(ang))
            lobe = 1.0 + 0.045 * math.cos(7 * ang + 0.4) + 0.018 * math.sin(19 * ang + ri * 1.1)
            z_mod = z + 0.016 * math.cos(7 * ang + 0.4) * (1.0 - ri / 13.0)
            r_eff = rad * lobe * x_bias
            ring.append(bm.verts.new((r_eff * math.cos(ang), r_eff * math.sin(ang), max(0.0, z_mod))))
        vert_rings.append(ring)

    for ri in range(len(vert_rings) - 1):
        r0, r1 = vert_rings[ri], vert_rings[ri+1]
        for si in range(segs):
            s2 = (si + 1) % segs
            bm.faces.new((r0[si], r0[s2], r1[s2], r1[si]))
    bm.faces.new(list(reversed(vert_rings[0])))
    bm.faces.new(vert_rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    mesh = bpy.data.meshes.new("Base_Mound")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("Base_Mound", mesh)
    smooth_shade(obj)
    link_obj(obj, mat_flesh)

    bm2 = bmesh.new()
    bmesh.ops.create_icosphere(bm2, subdivisions=3, radius=0.17)
    for v in bm2.verts:
        v.co.z = v.co.z * 0.26 + 0.495
    mesh2 = bpy.data.meshes.new("Well_Glow_Basin")
    bm2.to_mesh(mesh2)
    bm2.free()
    obj2 = bpy.data.objects.new("Well_Glow_Basin", mesh2)
    smooth_shade(obj2)
    link_obj(obj2, mat_well_glow)

build_base_mound()

# ==============================================================================
# 2. SHINGLED CHITIN CARAPACE PLATES (7 COMPACT RADIATING COLUMNS — ROOTS VISIBLE BELOW!)
# ==============================================================================
def build_carapace_plate(name, az_deg, r_inner, r_outer, z_top, z_bot, arc_deg, thickness=0.030):
    bm = bmesh.new()
    nu, nv = 16, 7
    az0 = math.radians(az_deg)
    half_arc = math.radians(arc_deg * 0.5)

    top_grid, bot_grid = [], []
    for iv in range(nv):
        v = iv / (nv - 1)
        r = r_inner + (r_outer - r_inner) * v
        z_base = z_top * (1 - v) + z_bot * v + 0.013 * math.sin(math.pi * (v ** 0.7))
        row_t, row_b = [], []
        for iu in range(nu):
            u = (iu / (nu - 1)) * 2.0 - 1.0
            ang = az0 + u * half_arc * (0.90 + 0.14 * v)
            rib = 0.0046 * math.cos(u * math.pi * 7.0) * (0.25 + 0.75 * v)
            arch = (1.0 - u*u) * 0.021 + (1.0 - abs(u)) * 0.007 + rib
            t_loc = thickness * (0.55 + 0.45 * (1.0 - u*u)) * (0.75 + 0.25 * math.sin(math.pi * v))
            r_loc = r + (0.013 * (1.0 - u*u) + 0.004 * math.cos(u * math.pi * 6.0)) * v
            zt = max(0.012, z_base + arch)
            zb = max(0.004, zt - t_loc)
            row_t.append(bm.verts.new((r_loc * math.cos(ang), r_loc * math.sin(ang), zt)))
            row_b.append(bm.verts.new((r_loc * math.cos(ang), r_loc * math.sin(ang), zb)))
        top_grid.append(row_t)
        bot_grid.append(row_b)

    for iv in range(nv - 1):
        for iu in range(nu - 1):
            bm.faces.new((top_grid[iv][iu], top_grid[iv][iu+1], top_grid[iv+1][iu+1], top_grid[iv+1][iu]))
            bm.faces.new((bot_grid[iv][iu+1], bot_grid[iv][iu], bot_grid[iv+1][iu], bot_grid[iv+1][iu+1]))
    for iu in range(nu - 1):
        bm.faces.new((top_grid[0][iu+1], top_grid[0][iu], bot_grid[0][iu], bot_grid[0][iu+1]))
        bm.faces.new((top_grid[-1][iu], top_grid[-1][iu+1], bot_grid[-1][iu+1], bot_grid[-1][iu]))
    for iv in range(nv - 1):
        bm.faces.new((top_grid[iv][0], top_grid[iv+1][0], bot_grid[iv+1][0], bot_grid[iv][0]))
        bm.faces.new((top_grid[iv+1][-1], top_grid[iv][-1], bot_grid[iv][-1], bot_grid[iv+1][-1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    smooth_shade(obj)
    return link_obj(obj, mat_plate)

lobe_specs = [
    (-118, 28, 0.84),  # Front-left
    (-62,  28, 0.84),  # Front-right
    (-156, 32, 1.04),  # Mid-left shoulder
    (-24,  32, 1.04),  # Mid-right shoulder
    (160,  36, 1.24),  # Wide outer-left back shoulder (fills y=500..660!)
    (20,   36, 1.24),  # Wide outer-right back shoulder (fills y=500..660!)
    (124,  32, 1.16),  # Upper back-left flank
    (56,   32, 1.16),  # Upper back-right flank
    (90,   36, 1.04),  # Back center
]
for li, (az, arc, r_sc) in enumerate(lobe_specs):
    tiers = [
        (0.28*r_sc, 0.39*r_sc, 0.54, 0.44, arc * 0.86, 0.028),
        (0.36*r_sc, 0.47*r_sc, 0.45, 0.34, arc * 0.94, 0.030),
        (0.44*r_sc, 0.55*r_sc, 0.36, 0.24, arc * 0.98, 0.030),
        (0.51*r_sc, 0.62*r_sc, 0.26, 0.15, arc * 0.94, 0.027),
        (0.57*r_sc, 0.68*r_sc, 0.17, 0.07, arc * 0.84, 0.023),
    ]
    for ti, (ri, ro, zt, zb, a_w, th) in enumerate(tiers):
        build_carapace_plate(f"Plate_L{li}_T{ti}", az, ri, ro, zt, zb, a_w, th)

# ==============================================================================
# 3. DENSE ORGANIC CRISS-CROSSING FENESTRATED SINEW WEBBING (ZERO BARE SMOOTH MOUND!)
# ==============================================================================
def build_fenestrated_sinew_mesh():
    rng = random.Random(609)
    # A. 44 sweeping criss-crossing diagonal flesh tendons forming rich honeycomb fenestrations
    for ci in range(44):
        a0 = 2.0 * math.pi * ci / 44.0 + rng.uniform(-0.03, 0.03)
        side = 1 if ci % 2 == 0 else -1
        sweep1 = side * rng.uniform(0.24, 0.40)
        sweep2 = sweep1 + side * rng.uniform(0.16, 0.32)
        p0 = Vector((0.25 * math.cos(a0), 0.25 * math.sin(a0), 0.575))
        p1 = Vector((0.31 * math.cos(a0 + sweep1 * 0.55), 0.31 * math.sin(a0 + sweep1 * 0.55), 0.515))
        p2 = Vector((0.38 * math.cos(a0 + sweep1), 0.38 * math.sin(a0 + sweep1), 0.425))
        p3 = Vector((0.44 * math.cos(a0 + sweep2), 0.44 * math.sin(a0 + sweep2), 0.320))
        r0 = rng.uniform(0.012, 0.017)
        create_tube(
            f"CollarWeb_{ci}",
            eval_catmull([p0, p1, p2, p3], 14),
            interp_list([r0 * 1.15, r0, r0 * 0.85, r0 * 0.48], 14),
            mat_flesh, segs=7
        )

    # B. Organic cradle lip rim
    rim_pts = []
    for k in range(33):
        a = 2.0 * math.pi * k / 32.0
        r = 0.252 + 0.012 * math.sin(5 * a + 0.4)
        z = 0.572 + 0.010 * math.cos(3 * a)
        rim_pts.append(Vector((r * math.cos(a), r * math.sin(a), z)))
    rim_rads = [0.024 + 0.006 * math.sin(6 * math.pi * k / 32.0) for k in range(33)]
    create_tube("Cradle_Lip_Rim", rim_pts, rim_rads, mat_flesh, segs=8, cap_ends=False)

    # C. 36 horizontal-diagonal fenestration cross-bridges across z=0.28..0.54
    for bi in range(28):
        a_mid = 2.0 * math.pi * bi / 36.0 + rng.uniform(-0.04, 0.04)
        span = rng.uniform(0.22, 0.36)
        z_mid = rng.uniform(0.30, 0.53)
        r_mid = 0.27 + (0.57 - z_mid) * 0.78
        p0 = Vector((r_mid * math.cos(a_mid - span * 0.5), r_mid * math.sin(a_mid - span * 0.5), z_mid + rng.uniform(-0.02, 0.02)))
        p1 = Vector(((r_mid + 0.016) * math.cos(a_mid), (r_mid + 0.016) * math.sin(a_mid), z_mid + 0.012))
        p2 = Vector((r_mid * math.cos(a_mid + span * 0.5), r_mid * math.sin(a_mid + span * 0.5), z_mid + rng.uniform(-0.02, 0.02)))
        r_b = rng.uniform(0.009, 0.013)
        create_tube(f"CollarBridge_{bi}", eval_catmull([p0, p1, p2], 9), interp_list([r_b, r_b*0.78, r_b], 9), mat_flesh, segs=6)

    # D. Deep valley sinew bundles flowing from collar down between the 7 plate columns
    valley_angles = [-90, -136, -44, -174, -6, 134, 46]
    for vi, az_deg in enumerate(valley_angles):
        rib_defs = [
            (0.0,  0.0,  0.028),
            (-3.2, 3.5,  0.023),
            (3.2, -3.5,  0.023),
            (-6.8, 4.8,  0.020),
            (6.8, -4.8,  0.020),
            (-10.5, 5.0, 0.017),
            (10.5, -5.0, 0.017),
        ]
        for si, (d0, amp, r0) in enumerate(rib_defs):
            pts = []
            for k in range(9):
                t = k / 8.0
                r = 0.25 + 0.40 * t
                a_off = d0 * (0.65 + 0.42 * t) + amp * math.sin(t * math.pi * 2.2 + si * 0.8)
                a = math.radians(az_deg + a_off)
                z = 0.56 * ((1.0 - t) ** 1.28) + 0.020 + 0.014 * math.sin(t * math.pi)
                pts.append(Vector((r * math.cos(a), r * math.sin(a), z)))
            c_pts = eval_catmull(pts, 16)
            rads = [r0 * (0.85 + 0.25 * math.sin(math.pi * i / 15.0)) * (1.0 - 0.45 * (i / 15.0)) for i in range(16)]
            create_tube(f"OrgSinew_V{vi}_{si}", c_pts, rads, mat_flesh, segs=7)

    # E. Sculpted fleshy waist buttresses flaring from claw bases down to side shoulders (fills y=500..580!)
    for s_tag, az_c in [("L", 180), ("R", 0)]:
        for bi, (da, r_end, z_hi) in enumerate([(-20, 0.64, 0.48), (-10, 0.70, 0.54), (0, 0.72, 0.56), (10, 0.70, 0.54), (20, 0.66, 0.50)]):
            a = math.radians(az_c + da)
            p0 = Vector((0.36 * math.cos(a), 0.36 * math.sin(a), z_hi))
            p1 = Vector((0.55 * math.cos(a), 0.55 * math.sin(a), z_hi * 0.62))
            p2 = Vector((r_end * math.cos(a), r_end * math.sin(a), 0.14))
            create_tube(f"WaistButt_{s_tag}_{bi}", eval_catmull([p0, p1, p2], 12), interp_list([0.036, 0.032, 0.016], 12), mat_flesh, segs=7)

build_fenestrated_sinew_mesh()

# ==============================================================================
# 4. THREE CONTINUOUS SCULPTED ARTICULATED CHITINOUS CLAWS (DEAD-ON SILHOUETTE!)
# ==============================================================================
def build_seamless_claw(name, az_deg, elbow_r=0.59, elbow_z=0.66, upper_r=0.47, upper_z=1.06,
                        tip_r=0.12, tip_z=1.32, tip_tan=0.0, thick_scale=1.0):
    az = math.radians(az_deg)
    rad_dir = Vector((math.cos(az), math.sin(az), 0.0))
    tan_dir = Vector((-math.sin(az), math.cos(az), 0.0))

    ctrl = [
        rad_dir * 0.27 + Vector((0, 0, 0.48)),
        rad_dir * 0.45 + Vector((0, 0, 0.58)),
        rad_dir * elbow_r + Vector((0, 0, elbow_z)),
        rad_dir * (elbow_r * 0.96) + Vector((0, 0, elbow_z + (upper_z - elbow_z)*0.36)),
        rad_dir * (elbow_r * 0.40 + upper_r * 0.60) + Vector((0, 0, elbow_z + (upper_z - elbow_z)*0.74)),
        rad_dir * upper_r + Vector((0, 0, upper_z)),
        rad_dir * (upper_r * 0.72) + tan_dir * (tip_tan * 0.25) + Vector((0, 0, upper_z + (tip_z - upper_z)*0.58)),
        rad_dir * (upper_r * 0.34 + tip_r * 0.66) + tan_dir * (tip_tan * 0.68) + Vector((0, 0, upper_z + (tip_z - upper_z)*0.91)),
        rad_dir * tip_r + tan_dir * tip_tan + Vector((0, 0, tip_z)),
    ]
    n_samp = 44
    spine = eval_catmull(ctrl, n_samp)

    ts = thick_scale
    rad_ctrl = [
        (0.118*ts, 0.098*ts),
        (0.088*ts, 0.074*ts),
        (0.106*ts, 0.088*ts),
        (0.078*ts, 0.066*ts),
        (0.074*ts, 0.062*ts),
        (0.092*ts, 0.076*ts),
        (0.060*ts, 0.044*ts),
        (0.030*ts, 0.020*ts),
        (0.006*ts, 0.005*ts),
    ]
    rads = interp_list(rad_ctrl, n_samp)
    create_tube(name + "_Body", spine, rads, mat_claw, segs=20, flute_n=6, flute_amp=0.14)

    for jname, idx, dir_out, sz in [
        ("ElbowSpur", 11, (rad_dir * 0.90 + Vector((0, 0, -0.30))).normalized(), (0.084*ts, 0.068*ts)),
        ("UpperSpur", 27, (rad_dir * 0.84 + Vector((0, 0, 0.38))).normalized(), (0.072*ts, 0.060*ts)),
    ]:
        p_j = spine[idx]
        spur_pts = [p_j - dir_out * 0.03, p_j + dir_out * 0.045, p_j + dir_out * 0.095]
        create_tube(f"{name}_{jname}", spur_pts, [(sz[0]*0.9, sz[1]*0.9), (sz[0]*0.65, sz[1]*0.65), (0.015, 0.013)], mat_claw, segs=10)

    for side in (-1, 1):
        ridge_pts = [pt + rad_dir * (0.045*ts) + tan_dir * (side * 0.043*ts) for pt in spine[3:33]]
        ridge_rads = [0.021*ts * (1.0 - 0.58 * (i / 29.0)) for i in range(len(ridge_pts))]
        create_tube(f"{name}_Ridge_{side}", ridge_pts, ridge_rads, mat_claw, segs=8)

    for side in (-1, 1):
        for bi, h_off in enumerate([0.0, 0.065]):
            b_pts = [
                rad_dir * 0.26 + tan_dir * (side * (0.14 + bi*0.045)) + Vector((0, 0, 0.49)),
                rad_dir * 0.42 + tan_dir * (side * 0.10) + Vector((0, 0, 0.57 + h_off)),
                rad_dir * (elbow_r * 0.84) + tan_dir * (side * 0.042) + Vector((0, 0, elbow_z * 0.84 + h_off)),
            ]
            create_tube(f"{name}_Butt_{side}_{bi}", eval_catmull(b_pts, 10), interp_list([0.038, 0.025, 0.017], 10), mat_flesh, segs=7)

    return spine

spine_L = build_seamless_claw("Claw_Left",  az_deg=182, elbow_r=0.590, elbow_z=0.68, upper_r=0.465, upper_z=1.14, tip_r=0.16, tip_z=1.36, tip_tan=0.0, thick_scale=0.94)
spine_R = build_seamless_claw("Claw_Right", az_deg=-2,  elbow_r=0.575, elbow_z=0.67, upper_r=0.465, upper_z=1.15, tip_r=0.15, tip_z=1.36, tip_tan=0.0, thick_scale=0.93)
spine_B = build_seamless_claw("Claw_Back",  az_deg=118, elbow_r=0.42,  elbow_z=0.82, upper_r=0.32, upper_z=1.25, tip_r=0.10, tip_z=1.45, tip_tan=-0.04, thick_scale=0.88)

# ==============================================================================
# 5. SPREADING GROUND ROOTS & MOODY TEAL MYCELIUM
# ==============================================================================
def build_smooth_root(name, start_r, az_deg, length, mat, r_start=0.034, z_start=0.085, branches=2, seed=0):
    rng = random.Random(seed)
    az = math.radians(az_deg)
    ctrl = []
    wave_amp = rng.uniform(0.08, 0.16) * (1 if rng.random() > 0.5 else -1)
    wave_freq = rng.uniform(1.2, 2.0)
    for i in range(5):
        t = i / 4.0
        r = start_r + length * t
        ang = az + wave_amp * math.sin(t * math.pi * wave_freq)
        z = z_start * ((1.0 - t) ** 1.65) + 0.007 * (1.0 - t) + 0.004
        ctrl.append(Vector((r * math.cos(ang), r * math.sin(ang), z)))
    pts = eval_catmull(ctrl, 16)
    rads = [r_start * ((1.0 - 0.88 * (i / 15.0)) ** 1.05) for i in range(16)]
    create_tube(name, pts, rads, mat, segs=8)

    for bi in range(branches):
        fork_idx = rng.randint(5, 9)
        p0 = pts[fork_idx]
        t_dir = (pts[fork_idx+1] - pts[fork_idx-1]).normalized()
        base_ang = math.atan2(t_dir.y, t_dir.x)
        side = -1 if bi % 2 == 0 else 1
        sub_ctrl = [p0]
        sub_len = length * rng.uniform(0.32, 0.52)
        sub_ang = base_ang + side * rng.uniform(0.35, 0.58)
        for j in range(1, 5):
            u = j / 4.0
            a_loc = sub_ang + side * 0.16 * math.sin(u * math.pi)
            d_loc = sub_len * u
            sub_ctrl.append(Vector((
                p0.x + d_loc * math.cos(a_loc),
                p0.y + d_loc * math.sin(a_loc),
                max(0.003, p0.z * ((1.0 - u) ** 1.35) + 0.003)
            )))
        sub_pts = eval_catmull(sub_ctrl, 10)
        sub_rads = [rads[fork_idx] * 0.78 * (1.0 - 0.88 * (j / 9.0)) for j in range(10)]
        create_tube(f"{name}_B{bi}", sub_pts, sub_rads, mat, segs=7)

dark_root_specs = [
    (-90, 0.26, 0.024, 2), (-112, 0.36, 0.024, 2), (-68, 0.26, 0.023, 2),
    (-134, 0.38, 0.024, 2), (-156, 0.44, 0.025, 2), (-175, 0.48, 0.025, 2),
    (168, 0.52, 0.026, 2), (154, 0.52, 0.025, 2), (138, 0.48, 0.024, 2),
    (-46, 0.38, 0.024, 2), (-24, 0.44, 0.025, 2), (-5, 0.48, 0.025, 2),
    (12, 0.52, 0.026, 2), (26, 0.52, 0.025, 2), (42, 0.48, 0.024, 2),
    (68, 0.38, 0.022, 1), (90, 0.38, 0.024, 2), (112, 0.38, 0.022, 1),
]
for i, (az, ln, rs, br) in enumerate(dark_root_specs):
    build_smooth_root(f"DarkRoot_{i}", 0.48, az, ln, mat_root_dark, r_start=rs, z_start=0.085, branches=br, seed=100+i)

mycelium_specs = [
    (-80, 0.26, 0.022, 2), (-102, 0.33, 0.021, 2),
    (-34, 0.40, 0.022, 2), (-14, 0.44, 0.022, 2),
    (-146, 0.40, 0.022, 2), (-166, 0.44, 0.022, 2),
    (160, 0.48, 0.021, 2), (144, 0.46, 0.020, 1),
    (20, 0.48, 0.021, 2), (36, 0.46, 0.020, 1),
    (78, 0.30, 0.018, 1), (108, 0.30, 0.018, 1),
]
for i, (az, ln, rs, br) in enumerate(mycelium_specs):
    build_smooth_root(f"Mycelium_{i}", 0.49, az, ln, mat_mycelium, r_start=rs, z_start=0.065, branches=br, seed=300+i)

# ==============================================================================
# 6. HORIZONTAL MAUVE-PINK FLESHY TENDON BRIDGES (CLAWS -> ORB)
# ==============================================================================
ORB_CENTER = Vector((0.0, 0.0, 0.94))
ORB_RADIUS = 0.295

def build_tendon_bridge(name, spine, az_deg):
    az = math.radians(az_deg)
    rad_dir = Vector((math.cos(az), math.sin(az), 0.0))
    tan_dir = Vector((-math.sin(az), math.cos(az), 0.0))
    p_claw = spine[21] - rad_dir * 0.03
    p_mid = p_claw.lerp(ORB_CENTER + rad_dir * (ORB_RADIUS * 0.96), 0.52)
    for bi, (idx_s, dz, dt, r0) in enumerate([
        (25,  0.11,  0.02, 0.017),
        (21,  0.02,  0.00, 0.025),
        (17, -0.08, -0.02, 0.017),
        (22,  0.05, -0.06, 0.014),
    ]):
        p_orb = ORB_CENTER + (rad_dir * 0.96 + tan_dir * dt + Vector((0, 0, dz))).normalized() * (ORB_RADIUS * 0.97)
        p_start = spine[idx_s] - rad_dir * 0.03
        c_pts = eval_catmull([p_start, p_mid + Vector((0, 0, dz*0.4)), p_orb], 10)
        rads = interp_list([r0*1.2, r0*0.65, r0*0.42], 10)
        create_tube(f"{name}_{bi}", c_pts, rads, mat_tendon, segs=7)

build_tendon_bridge("Tendon_L", spine_L, 182)
build_tendon_bridge("Tendon_R", spine_R, -2)
build_tendon_bridge("Tendon_B", spine_B, 112)

# ==============================================================================
# 7. TRANSLUCENT TEXTURED CELLULAR ORB, SUBTLE VEINS, MUCOUS WEB & SPORES
# ==============================================================================
def build_orb_assembly():
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=32, radius=ORB_RADIUS, location=ORB_CENTER)
    obj = bpy.context.active_object
    obj.name = "Orb_Outer_Shell"
    smooth_shade(obj)
    obj.data.materials.append(mat_orb_shell)
    direct_objs.append(obj)

    rng = random.Random(77)
    for vi in range(5):
        th0 = rng.uniform(0, 2*math.pi)
        ph0 = rng.uniform(-0.9, 0.9)
        pts = []
        r_v = ORB_RADIUS * rng.uniform(0.66, 0.80)
        for s in range(12):
            u = s / 11.0
            th = th0 + u * rng.uniform(1.0, 1.7) * (1 if vi % 2 == 0 else -1)
            ph = ph0 + math.sin(u * math.pi * 1.3) * 0.42
            p = ORB_CENTER + Vector((
                r_v * math.cos(ph) * math.cos(th),
                r_v * math.cos(ph) * math.sin(th),
                r_v * math.sin(ph),
            ))
            pts.append(p)
        rads = [0.0038 * math.sin(math.pi * (s + 0.5) / 12.0) + 0.0014 for s in range(12)]
        create_tube(f"Orb_Vein_{vi}", pts, rads, mat_orb_vein, segs=6, is_direct=True)

    for wi in range(20):
        ang = 2.0 * math.pi * wi / 20.0 + rng.uniform(-0.08, 0.08)
        r_top = rng.uniform(0.05, 0.17)
        r_bot = rng.uniform(0.07, 0.20)
        r_mid = min(r_top, r_bot) * rng.uniform(0.58, 0.84)
        p_top = ORB_CENTER + Vector((r_top * math.cos(ang), r_top * math.sin(ang), -math.sqrt(max(0.01, ORB_RADIUS**2 - r_top**2)) * 0.94))
        p_mid = Vector((r_mid * math.cos(ang + 0.20), r_mid * math.sin(ang + 0.20), 0.57 + rng.uniform(-0.04, 0.04)))
        p_bot = Vector((r_bot * math.cos(ang + 0.08), r_bot * math.sin(ang + 0.08), 0.41))
        c_pts = eval_catmull([p_top, p_mid, p_bot], 10)
        r_base = rng.uniform(0.0058, 0.0102)
        rads = interp_list([r_base*1.25, r_base*0.45, r_base*1.35], 10)
        create_tube(f"MucousStrand_{wi}", c_pts, rads, mat_mucous, segs=6, is_direct=True)

    spore_dirs = [
        Vector((-0.86, -0.22, 0.46)).normalized(),
        Vector((0.84, -0.20, 0.50)).normalized(),
        Vector((0.94, -0.15, -0.26)).normalized(),
        Vector((-0.55, 0.65, 0.52)).normalized(),
    ]
    for si, d in enumerate(spore_dirs):
        p0 = ORB_CENTER + d * (ORB_RADIUS * 0.96)
        p1 = ORB_CENTER + d * (ORB_RADIUS + 0.046)
        create_tube(f"SporeStalk_{si}", [p0, p1], [0.0032, 0.0018], mat_orb_vein, segs=6, is_direct=True)
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.0082)
        for v in bm.verts:
            v.co += p1
        mesh = bpy.data.meshes.new(f"SporeBud_{si}")
        bm.to_mesh(mesh)
        bm.free()
        obj_b = bpy.data.objects.new(f"SporeBud_{si}", mesh)
        smooth_shade(obj_b)
        link_obj(obj_b, mat_spore, is_direct=True)

    mote_offsets = [
        (-0.32, -0.08, 0.14, 0.0040), (-0.33, -0.04, 0.02, 0.0032), (-0.30, -0.06, -0.15, 0.0038),
        (0.21, -0.10, 0.26, 0.0040),  (0.33, -0.08, 0.10, 0.0032),  (0.34, -0.06, -0.12, 0.0040),
        (-0.15, -0.14, 0.28, 0.0032), (0.10, -0.12, 0.30, 0.0038),
    ]
    for mi, (dx, dy, dz, mr) in enumerate(mote_offsets):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=mr)
        for v in bm.verts:
            v.co += ORB_CENTER + Vector((dx, dy, dz))
        mesh = bpy.data.meshes.new(f"SporeMote_{mi}")
        bm.to_mesh(mesh)
        bm.free()
        obj_m = bpy.data.objects.new(f"SporeMote_{mi}", mesh)
        smooth_shade(obj_m)
        link_obj(obj_m, mat_spore, is_direct=True)

build_orb_assembly()

# ==============================================================================
# 8. NORMALIZE SCALE TO EXACT BASELINE HEIGHT & GROUND AT Z = 0, CENTER X/Y = 0
# ==============================================================================
all_objs = opaque_objs + direct_objs
min_v = Vector((1e9, 1e9, 1e9))
max_v = Vector((-1e9, -1e9, -1e9))
for o in all_objs:
    for c in o.bound_box:
        wc = o.matrix_world @ Vector(c)
        min_v.x = min(min_v.x, wc.x); min_v.y = min(min_v.y, wc.y); min_v.z = min(min_v.z, wc.z)
        max_v.x = max(max_v.x, wc.x); max_v.y = max(max_v.y, wc.y); max_v.z = max(max_v.z, wc.z)

cur_h = max_v.z - min_v.z
scale_f = TARGET_HEIGHT / cur_h
cx = 0.5 * (min_v.x + max_v.x)
cy = 0.5 * (min_v.y + max_v.y)
z0 = min_v.z
print(f"Pre-norm bounds: X=[{min_v.x:.3f},{max_v.x:.3f}] Y=[{min_v.y:.3f},{max_v.y:.3f}] Z=[{min_v.z:.3f},{max_v.z:.3f}], scale={scale_f:.4f}")

for o in all_objs:
    mw = o.matrix_world.copy()
    o.matrix_world = Matrix.Identity(4)
    for v in o.data.vertices:
        w = mw @ v.co
        v.co.x = (w.x - cx) * scale_f
        v.co.y = (w.y - cy) * scale_f
        v.co.z = (w.z - z0) * scale_f
    o.data.update()

# ==============================================================================
# 9. JOIN OPAQUE MESHES & UV UNWRAP FOR CYCLES PBR BAKING
# ==============================================================================
bpy.ops.object.select_all(action='DESELECT')
for o in opaque_objs:
    o.select_set(True)
bpy.context.view_layer.objects.active = opaque_objs[0]
bpy.ops.object.join()
body_obj = bpy.context.active_object
body_obj.name = "xenovir_tendril_body"

bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.008)
bpy.ops.object.mode_set(mode='OBJECT')

# ==============================================================================
# 10. CYCLES PBR BAKING (EMIT TRICK + AO + NORMAL)
# ==============================================================================
def bake_channel(channel_name, out_path, colorspace):
    img = bpy.data.images.new(f"bake_{channel_name}", width=TEX_RES, height=TEX_RES, alpha=False)
    img.colorspace_settings.name = colorspace
    img.filepath_raw = out_path
    img.file_format = 'PNG'

    orig_links = []
    temp_nodes = []
    for mat in body_obj.data.materials:
        if not mat or not mat.use_nodes:
            continue
        nt = mat.node_tree
        out_node = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
        bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')

        tex_node = nt.nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        nt.nodes.active = tex_node
        temp_nodes.append((nt, tex_node))

        if channel_name in ('NORMAL', 'AO'):
            continue

        for l in list(out_node.inputs["Surface"].links):
            orig_links.append((nt, l.from_socket, l.to_socket))
            nt.links.remove(l)

        em = nt.nodes.new("ShaderNodeEmission")
        temp_nodes.append((nt, em))

        if channel_name == 'ALBEDO':
            inp = bsdf.inputs["Base Color"]
            if inp.is_linked: nt.links.new(inp.links[0].from_socket, em.inputs["Color"])
            else: em.inputs["Color"].default_value = inp.default_value
        elif channel_name == 'ROUGH':
            inp = bsdf.inputs["Roughness"]
            if inp.is_linked: nt.links.new(inp.links[0].from_socket, em.inputs["Color"])
            else:
                v = inp.default_value
                em.inputs["Color"].default_value = (v, v, v, 1.0)
        elif channel_name == 'METAL':
            inp = bsdf.inputs["Metallic"]
            if inp.is_linked: nt.links.new(inp.links[0].from_socket, em.inputs["Color"])
            else:
                v = inp.default_value
                em.inputs["Color"].default_value = (v, v, v, 1.0)
        elif channel_name == 'EMISSIVE':
            inp_c, inp_s = bsdf.inputs["Emission Color"], bsdf.inputs["Emission Strength"]
            if inp_s.default_value > 0.001:
                if inp_c.is_linked: nt.links.new(inp_c.links[0].from_socket, em.inputs["Color"])
                else: em.inputs["Color"].default_value = inp_c.default_value
                em.inputs["Strength"].default_value = min(inp_s.default_value, 1.0)
            else:
                em.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
        nt.links.new(em.outputs["Emission"], out_node.inputs["Surface"])

    bpy.ops.object.select_all(action='DESELECT')
    body_obj.select_set(True)
    bpy.context.view_layer.objects.active = body_obj
    scene.render.bake.margin = 4
    scene.render.bake.use_clear = True
    if channel_name == 'NORMAL':
        bpy.ops.object.bake(type='NORMAL', normal_space='TANGENT')
    elif channel_name == 'AO':
        bpy.ops.object.bake(type='AO')
    else:
        bpy.ops.object.bake(type='EMIT')
    img.save()

    for nt, n in temp_nodes: nt.nodes.remove(n)
    for nt, from_s, to_s in orig_links: nt.links.new(from_s, to_s)
    bpy.data.images.remove(img)

for ch, fn, cs in [
    ('ALBEDO', 'albedo.png', 'sRGB'),
    ('AO', 'ao.png', 'Non-Color'),
    ('ROUGH', 'rough.png', 'Non-Color'),
    ('METAL', 'metal.png', 'Non-Color'),
    ('EMISSIVE', 'emissive.png', 'sRGB'),
    ('NORMAL', 'normal.png', 'Non-Color'),
]:
    print(f"Baking {ch} ({TEX_RES}x{TEX_RES})...")
    bake_channel(ch, os.path.join(TEX_DIR, fn), cs)

ao_im = np.array(Image.open(os.path.join(TEX_DIR, "ao.png")).convert("L"))
r_im  = np.array(Image.open(os.path.join(TEX_DIR, "rough.png")).convert("L"))
m_im  = np.array(Image.open(os.path.join(TEX_DIR, "metal.png")).convert("L"))
Image.fromarray(np.stack([ao_im, r_im, m_im], axis=-1), mode="RGB").save(os.path.join(TEX_DIR, "orm.png"))

baked_mat = bpy.data.materials.new("Xenovir_Tendril_PBR")
baked_mat.use_nodes = True
nt = baked_mat.node_tree
nt.nodes.clear()
out = nt.nodes.new("ShaderNodeOutputMaterial")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

def add_tex(path, colorspace):
    n = nt.nodes.new("ShaderNodeTexImage")
    im = bpy.data.images.load(path)
    im.colorspace_settings.name = colorspace
    im.pack()
    n.image = im
    return n

t_alb = add_tex(os.path.join(TEX_DIR, "albedo.png"), 'sRGB')
t_orm = add_tex(os.path.join(TEX_DIR, "orm.png"), 'Non-Color')
t_em  = add_tex(os.path.join(TEX_DIR, "emissive.png"), 'sRGB')
t_nrm = add_tex(os.path.join(TEX_DIR, "normal.png"), 'Non-Color')

nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])
sep = nt.nodes.new("ShaderNodeSeparateColor")
nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

gltf_ng = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
gltf_ng.interface.new_socket("Occlusion", in_out='INPUT', socket_type='NodeSocketFloat')
gltf_out = nt.nodes.new("ShaderNodeGroup")
gltf_out.node_tree = gltf_ng
nt.links.new(sep.outputs["Red"], gltf_out.inputs["Occlusion"])

nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
bsdf.inputs["Emission Strength"].default_value = 1.15
nrm_map = nt.nodes.new("ShaderNodeNormalMap")
nrm_map.inputs["Strength"].default_value = 1.0
nt.links.new(t_nrm.outputs["Color"], nrm_map.inputs["Color"])
nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

body_obj.data.materials.clear()
body_obj.data.materials.append(baked_mat)

# ==============================================================================
# 11. PARENT UNDER ROOT NODE "xenovir_bloom_tendril" & EXPORT GLB
# ==============================================================================
root = bpy.data.objects.new("xenovir_bloom_tendril", None)
bpy.context.collection.objects.link(root)
for o in [body_obj] + direct_objs:
    o.parent = root

bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format='GLB',
    export_texcoords=True,
    export_normals=True,
    export_materials='EXPORT',
    export_image_format='AUTO',
    export_yup=True,
)

fsize = os.path.getsize(OUT_GLB)
with open(OUT_GLB, "rb") as f:
    magic, ver, hdr_len = struct.unpack("<III", f.read(12))
assert magic == 0x46546C67 and hdr_len == fsize, f"GLB header mismatch: {hdr_len} vs {fsize}"
print(f"EXPORTED OK: {OUT_GLB} ({fsize:,} bytes = {fsize/1048576:.2f} MB, header verified)")
