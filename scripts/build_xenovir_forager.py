#!/usr/bin/env python3
"""
Surgical 2048x2048 PBR + Emissive + Cycles AO + Normal upgrade for StarSim's Xenovir Forager (v4 final).
Preserves 100% of the 54,592-vert sculpted organic mesh, node name ('xenovir_forager'),
grounded Y-min (~0), +X forward axis, and exact renderer.ts harvest-rig attachment coordinates.
"""
import io, json, os, struct, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT     = "/workspace/starsim-all-assets/xenovir_forager"
BASE_GLB = f"{ROOT}/ref/xenovir_forager.glb"
AO_PATH  = f"{ROOT}/work/bakes/baked_ao.png"
OUT_GLB  = sys.argv[1] if len(sys.argv) > 1 else f"{ROOT}/final/xenovir_forager.glb"
TEX_OUT  = sys.argv[2] if len(sys.argv) > 2 else f"{ROOT}/work/pbr_v4"

os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(TEX_OUT, exist_ok=True)

with open(BASE_GLB, "rb") as f:
    magic, version, total_len = struct.unpack("<4sII", f.read(12))
    assert magic == b"glTF" and version == 2
    c0_len, c0_type = struct.unpack("<I4s", f.read(8))
    assert c0_type == b"JSON"
    gltf = json.loads(f.read(c0_len).decode("utf-8"))
    c1_len, c1_type = struct.unpack("<I4s", f.read(8))
    assert c1_type == b"BIN\x00"
    bin_data = f.read(c1_len)

def read_accessor(acc_idx):
    acc = gltf["accessors"][acc_idx]
    bv = gltf["bufferViews"][acc["bufferView"]]
    off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    cnt = acc["count"]
    dt = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}[acc["componentType"]]
    nc = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[acc["type"]]
    arr = np.frombuffer(bin_data, dtype=dt, count=cnt * nc, offset=off)
    return arr.reshape((cnt, nc)) if nc > 1 else arr

def extract_image(img_idx):
    im_def = gltf["images"][img_idx]
    bv = gltf["bufferViews"][im_def["bufferView"]]
    off = bv.get("byteOffset", 0)
    ln = bv["byteLength"]
    return Image.open(io.BytesIO(bin_data[off:off + ln]))

alb0 = np.array(extract_image(0).convert("RGB"), dtype=np.float32) / 255.0
orm0 = np.array(extract_image(1).convert("RGB"), dtype=np.float32) / 255.0
W, H = alb0.shape[1], alb0.shape[0]
assert (W, H) == (2048, 2048)

baked_ao = np.array(Image.open(AO_PATH).convert("L").resize((W, H), Image.LANCZOS), dtype=np.float32) / 255.0

prim = gltf["meshes"][0]["primitives"][0]
pos  = read_accessor(prim["attributes"]["POSITION"])
nrm  = read_accessor(prim["attributes"]["NORMAL"])
uv   = read_accessor(prim["attributes"]["TEXCOORD_0"])
tris = read_accessor(prim["indices"]).reshape(-1, 3)

tri_pos = pos[tris].mean(axis=1)
tri_nrm = nrm[tris].mean(axis=1)
uv_px = np.stack([uv[:, 0] * (W - 1), uv[:, 1] * (H - 1)], axis=-1)
tri_uv = uv_px[tris]

tx, ty, tz = tri_pos[:, 0], tri_pos[:, 1], tri_pos[:, 2]
nx, ny, nz = tri_nrm[:, 0], tri_nrm[:, 1], tri_nrm[:, 2]

def rasterize_tri_mask(tri_bool, dilate=3, blur=1.5):
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)
    for t in tri_uv[tri_bool]:
        draw.polygon([(float(t[0,0]), float(t[0,1])), (float(t[1,0]), float(t[1,1])), (float(t[2,0]), float(t[2,1]))], fill=255)
    if dilate >= 3:
        img = img.filter(ImageFilter.MaxFilter(dilate))
    if blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    return np.array(img, dtype=np.float32) / 255.0

def rasterize_barycentric_3d(tri_indices, eval_fn, blur=0.5):
    out = np.zeros((H, W), dtype=np.float32)
    for idx in tri_indices:
        tuv = tri_uv[idx]
        t3d = pos[tris[idx]]
        u0, v0 = tuv[0]
        u1, v1 = tuv[1]
        u2, v2 = tuv[2]
        umin = max(0, int(np.floor(min(u0, u1, u2))) - 1)
        umax = min(W - 1, int(np.ceil(max(u0, u1, u2))) + 1)
        vmin = max(0, int(np.floor(min(v0, v1, v2))) - 1)
        vmax = min(H - 1, int(np.ceil(max(v0, v1, v2))) + 1)
        if umax < umin or vmax < vmin:
            continue
        denom = (v1 - v2) * (u0 - u2) + (u2 - u1) * (v0 - v2)
        if abs(denom) < 1e-6:
            continue
        us = np.arange(umin, umax + 1, dtype=np.float32)
        vs = np.arange(vmin, vmax + 1, dtype=np.float32)
        uu, vv = np.meshgrid(us, vs)
        w0 = ((v1 - v2) * (uu - u2) + (u2 - u1) * (vv - v2)) / denom
        w1 = ((v2 - v0) * (uu - u2) + (u0 - u2) * (vv - v2)) / denom
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -0.04) & (w1 >= -0.04) & (w2 >= -0.04)
        if not inside.any():
            continue
        px = w0[inside] * t3d[0, 0] + w1[inside] * t3d[1, 0] + w2[inside] * t3d[2, 0]
        py = w0[inside] * t3d[0, 1] + w1[inside] * t3d[1, 1] + w2[inside] * t3d[2, 1]
        pz = w0[inside] * t3d[0, 2] + w1[inside] * t3d[1, 2] + w2[inside] * t3d[2, 2]
        vals = eval_fn(px, py, pz)
        patch = out[vmin:vmax + 1, umin:umax + 1]
        patch[inside] = np.maximum(patch[inside], vals)
    if blur > 0:
        out = np.array(Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(blur)), dtype=np.float32) / 255.0
    return out

# --- PIXEL-SPACE CLASSIFIERS FROM BASELINE TEXTURE ---
r0, g0, b0 = alb0[:, :, 0], alb0[:, :, 1], alb0[:, :, 2]
luma0 = 0.299 * r0 + 0.587 * g0 + 0.114 * b0

luma_blur = np.array(Image.fromarray((np.clip(luma0, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3.5)), dtype=np.float32) / 255.0
micro_detail = np.clip(luma0 - luma_blur, -0.25, 0.25)

cyan_score = np.clip(((g0 - r0) * 2.8 + (b0 - r0) * 2.0 - 0.18), 0.0, 1.0) * np.clip((g0 - 0.12) * 3.5, 0.0, 1.0)
mag_score  = np.clip(((r0 - g0) * 3.6 + (b0 - g0) * 1.1 - 0.10), 0.0, 1.0) * np.clip((r0 - 0.10) * 3.5, 0.0, 1.0)

# --- 3D SPATIAL REGION MASKS ---
# 1. Abdomen sac region (rear X < -0.16, Y in [0.22, 0.56])
abd_region_tris = (tx < -0.16) & (ty > 0.22) & (ty < 0.56) & (np.abs(tz) > 0.03)
m_abd_region = rasterize_tri_mask(abd_region_tris, dilate=3, blur=2.0)
m_abd_sac = np.clip(m_abd_region * cyan_score * 1.40, 0.0, 1.0)

# 1b. Staggered organic cluster of plump spherical emerald-turquoise bioluminescent orbs
pods = np.array([
    [-0.535, 0.395, 0.105, 0.052, 0.056],
    [-0.455, 0.445, 0.140, 0.058, 0.055],
    [-0.425, 0.335, 0.135, 0.058, 0.052],
    [-0.360, 0.455, 0.160, 0.060, 0.056],
    [-0.330, 0.340, 0.155, 0.060, 0.054],
    [-0.265, 0.430, 0.148, 0.055, 0.052],
    [-0.250, 0.320, 0.135, 0.052, 0.048],
], dtype=np.float32)

def pod_distances(px, py, pz):
    wx = px + 0.009 * np.sin(py * 38.0 + np.abs(pz) * 26.0)
    wy = py + 0.009 * np.cos(px * 34.0 - np.abs(pz) * 22.0)
    wz = np.abs(pz)
    dx = (wx[:, None] - pods[None, :, 0]) / pods[None, :, 3]
    dy = (wy[:, None] - pods[None, :, 1]) / pods[None, :, 4]
    dz = (wz[:, None] - pods[None, :, 2]) / 0.090
    dist = np.sqrt(dx * dx + dy * dy + dz * dz)
    order = np.argsort(dist, axis=1)
    idx0 = np.arange(len(px))
    d1 = dist[idx0, order[:, 0]]
    d2 = dist[idx0, order[:, 1]]
    dx_hi = (wx[:, None] - (pods[None, :, 0] - 0.007)) / (pods[None, :, 3] * 0.68)
    dy_hi = (wy[:, None] - (pods[None, :, 1] + 0.009)) / (pods[None, :, 4] * 0.68)
    d_hi = np.sqrt(dx_hi * dx_hi + dy_hi * dy_hi + dz * dz)[idx0, order[:, 0]]
    return d1, d2, d_hi

def eval_abd_dome(px, py, pz):
    d1, d2, _ = pod_distances(px, py, pz)
    gap = d2 - d1
    rib_clear = np.clip((gap - 0.23) / 0.56, 0.0, 1.0) ** 0.85
    sphere = np.clip(1.0 - (d1 / 1.05) ** 2, 0.0, 1.0) ** 0.70
    return np.clip(rib_clear * (0.32 + 0.68 * sphere), 0.0, 1.0)

def eval_abd_core(px, py, pz):
    d1, d2, d_hi = pod_distances(px, py, pz)
    gap = d2 - d1
    rib_clear = np.clip((gap - 0.30) / 0.45, 0.0, 1.0)
    core = np.exp(-((d_hi / 0.44) ** 2))
    return np.clip(rib_clear * core, 0.0, 1.0)

def eval_abd_ribs(px, py, pz):
    d1, d2, _ = pod_distances(px, py, pz)
    gap = d2 - d1
    rib_vor = np.clip(1.0 - gap / 0.38, 0.0, 1.0) ** 1.08
    rib_rad = np.clip((d1 - 0.76) / 0.35, 0.0, 1.0) ** 1.15
    return np.clip(np.maximum(rib_vor, rib_rad * 0.88), 0.0, 1.0)

abd_idx = np.where(abd_region_tris)[0]
m_abd_pod_dome = rasterize_barycentric_3d(abd_idx, eval_abd_dome, blur=1.2)
m_abd_pod_core = rasterize_barycentric_3d(abd_idx, eval_abd_core, blur=1.3)
m_abd_web_rib  = rasterize_barycentric_3d(abd_idx, eval_abd_ribs, blur=1.0)

m_sac_glow = np.clip(m_abd_sac * m_abd_pod_dome, 0.0, 1.0)
m_sac_core = np.clip(m_abd_sac * m_abd_pod_core * (1.0 - m_abd_web_rib), 0.0, 1.0)
m_sac_rib  = np.clip(m_abd_sac * m_abd_web_rib, 0.0, 1.0)

# 2. Mandible glowing cyan tips ONLY (strictly below forehead: Y < 0.44, X > 0.54)
mand_tris = (tx > 0.54) & (ty > 0.14) & (ty < 0.44)
mand_idx = np.where(mand_tris)[0]
m_mand_grad = rasterize_barycentric_3d(
    mand_idx,
    lambda px, py, pz: np.clip((px - 0.58) / 0.18, 0.0, 1.0) ** 0.95 * np.clip((0.43 - py) / 0.14, 0.0, 1.0),
    blur=1.0
)
m_mand_reg = rasterize_tri_mask(mand_tris, dilate=2, blur=1.2)
m_mand_cyan = np.clip(np.maximum(m_mand_grad * 0.92, cyan_score * m_mand_reg), 0.0, 1.0)

# 3. Dorsal crest magenta membranes (Y > 0.54): dark glossy obsidian-plum bony tips, translucent rose-magenta valleys!
dorsal_tris = (ty > 0.54) & (tx > -0.60) & (tx < 0.44)
dorsal_idx = np.where(dorsal_tris)[0]
m_dorsal_valley = rasterize_barycentric_3d(
    dorsal_idx,
    lambda px, py, pz: np.clip((py - 0.55) / 0.08, 0.0, 1.0) * np.clip((0.815 - py) / 0.115, 0.08, 1.0),
    blur=1.5
)
# Also keep upward-facing bony spine ridge edges darker obsidian-plum
spine_edge_tris = dorsal_tris & (ny > 0.36)
m_spine_edge = rasterize_tri_mask(spine_edge_tris, dilate=2, blur=1.8)
m_dorsal_reg = rasterize_tri_mask(dorsal_tris, dilate=3, blur=2.0)
m_dorsal_mag = np.clip(m_dorsal_reg * mag_score * 1.48 * (0.12 + 0.88 * m_dorsal_valley) * (1.0 - 0.42 * m_spine_edge), 0.0, 1.0)

# 4. Fleshy magenta body vents, cheek gill crease, ribcage grooves, & hip/leg joints
cheek_tris = (tx > 0.24) & (tx < 0.56) & (ty > 0.44) & (ty < 0.62) & (np.abs(tz) > 0.05)
rib_tris   = (tx > -0.24) & (tx < 0.34) & (ty > 0.24) & (ty < 0.54) & (np.abs(tz) < 0.28)
m_cheek_reg = rasterize_tri_mask(cheek_tris, dilate=2, blur=1.5)
m_rib_reg   = rasterize_tri_mask(rib_tris, dilate=2, blur=2.0)
m_rib_flesh = m_rib_reg * np.clip((0.72 - baked_ao) * 1.8, 0.0, 1.0) * 0.46
m_cheek_vent = m_cheek_reg * np.clip((0.75 - baked_ao) * 1.9, 0.0, 1.0) * 0.55
m_body_mag = np.clip(((1.0 - m_dorsal_reg) + m_cheek_reg * 0.85) * mag_score * 1.38 + m_rib_flesh + m_cheek_vent, 0.0, 1.0)

# 5. Olive-bone / horn foot claws (crisp at toe tips Y < 0.033)
claw_tris = (ty < 0.033)
m_claw = rasterize_tri_mask(claw_tris, dilate=2, blur=0.8) * np.clip(0.64 + luma0 * 1.6, 0.0, 1.0)

# 6. Top-facing carapace ridge sheen + cranial brow gleam
top_tris = (ny > 0.22) & (ty > 0.16)
m_top_plate = rasterize_tri_mask(top_tris, dilate=3, blur=3.0)
head_dome_tris = (tx > 0.32) & (tx < 0.64) & (ty > 0.50) & (ny > 0.15)
m_head_dome = rasterize_tri_mask(head_dome_tris, dilate=2, blur=2.5)

# --- 1. UPGRADED 2048x2048 ALBEDO ---
ao_lift = np.clip(0.32 + 0.68 * baked_ao, 0.28, 1.0)
ridge_hi = np.clip((luma0 - 0.09) * 2.2 + micro_detail * 2.0 + m_top_plate * 0.16 + m_head_dome * 0.10, 0.0, 1.0)

chitin_r = (0.108 + 0.152 * ridge_hi + 0.036 * m_top_plate + 0.025 * m_head_dome) * ao_lift
chitin_g = (0.103 + 0.148 * ridge_hi + 0.036 * m_top_plate + 0.024 * m_head_dome) * ao_lift
chitin_b = (0.142 + 0.188 * ridge_hi + 0.050 * m_top_plate + 0.038 * m_head_dome) * ao_lift
chitin_r += np.clip(r0 - g0, 0.0, 0.25) * 0.26 * ao_lift
chitin_b += np.clip(b0 - g0, 0.0, 0.25) * 0.20 * ao_lift
alb_chitin = np.stack([chitin_r, chitin_g, chitin_b], axis=2)

# Dorsal translucent deep crimson-rose / wine-magenta fins
mag_hi = np.clip(0.45 + 0.55 * (r0 * 1.55 + baked_ao * 0.30), 0.30, 1.0)
alb_dorsal = np.stack([
    0.53 * mag_hi + 0.04,
    0.13 * mag_hi + 0.02,
    0.30 * mag_hi + 0.035,
], axis=2)

# Body fleshy dark plum-magenta vents, ribs & joints
alb_body_mag = np.stack([
    0.42 * (0.52 + 0.48 * ao_lift),
    0.14 * (0.52 + 0.48 * ao_lift),
    0.27 * (0.52 + 0.48 * ao_lift),
], axis=2)

# Deep saturated emerald-turquoise plump orbs with tight luminous seafoam bead centers!
pod_d = np.clip(m_abd_pod_dome, 0.0, 1.0)
pod_c = np.clip(m_abd_pod_core, 0.0, 1.0)
alb_sac = np.stack([
    0.018 + 0.095 * pod_d + 0.34 * (pod_c ** 1.55),
    0.19 + 0.36 * pod_d + 0.38 * pod_c,
    0.21 + 0.35 * pod_d + 0.36 * pod_c,
], axis=2)

# Dark obsidian-plum chitin webbing ribs over the abdomen sacs
alb_web = np.stack([
    np.full((H, W), 0.082, dtype=np.float32),
    np.full((H, W), 0.078, dtype=np.float32),
    np.full((H, W), 0.116, dtype=np.float32),
], axis=2)

# Mandible turquoise-cyan gradient
alb_mand = np.stack([
    0.09 + 0.28 * (m_mand_cyan ** 1.5),
    0.44 + 0.40 * m_mand_cyan,
    0.48 + 0.40 * m_mand_cyan,
], axis=2)

# Distinct dark olive-ochre horn claws
alb_claw = np.stack([
    0.41 * ao_lift + 0.10,
    0.39 * ao_lift + 0.09,
    0.21 * ao_lift + 0.04,
], axis=2)

alb_out = alb_chitin.copy()
alb_out = alb_out * (1.0 - m_body_mag[:, :, None]) + alb_body_mag * m_body_mag[:, :, None]
alb_out = alb_out * (1.0 - m_dorsal_mag[:, :, None]) + alb_dorsal * m_dorsal_mag[:, :, None]
alb_out = alb_out * (1.0 - m_claw[:, :, None]) + alb_claw * m_claw[:, :, None]
alb_out = alb_out * (1.0 - m_abd_sac[:, :, None]) + alb_sac * m_abd_sac[:, :, None]
alb_out = alb_out * (1.0 - m_sac_rib[:, :, None]) + alb_web * m_sac_rib[:, :, None]
alb_out = alb_out * (1.0 - m_mand_cyan[:, :, None]) + alb_mand * m_mand_cyan[:, :, None]

non_glow = np.clip(1.0 - m_sac_glow - m_mand_cyan * 0.6, 0.0, 1.0)
alb_out = np.clip(alb_out + micro_detail[:, :, None] * 0.28 * non_glow[:, :, None], 0.015, 0.96)

# --- 2. UPGRADED 2048x2048 ORM (R=Cycles AO, G=Roughness, B=Metallic) ---
ao_ch = np.clip(0.30 + 0.70 * baked_ao, 0.26, 1.0)
ao_ch = np.maximum(ao_ch, np.clip(m_sac_glow * 0.92 + m_dorsal_mag * 0.70 + m_mand_cyan * 0.88, 0.0, 1.0))

rough_ch = 0.27 + 0.34 * (1.0 - baked_ao) - 0.06 * m_top_plate - 0.03 * m_head_dome
rough_ch = rough_ch * (1.0 - m_dorsal_mag) + 0.32 * m_dorsal_mag
rough_ch = rough_ch * (1.0 - m_sac_glow) + 0.14 * m_sac_glow
rough_ch = rough_ch * (1.0 - m_sac_rib) + 0.28 * m_sac_rib
rough_ch = rough_ch * (1.0 - m_mand_cyan) + 0.18 * m_mand_cyan
rough_ch = rough_ch * (1.0 - m_claw) + 0.34 * m_claw
rough_ch = np.clip(rough_ch, 0.12, 0.85)

metal_ch = 0.15 + 0.08 * m_top_plate * baked_ao - 0.08 * (1.0 - baked_ao)
metal_ch = metal_ch * (1.0 - m_dorsal_mag) + 0.04 * m_dorsal_mag
metal_ch = metal_ch * (1.0 - m_sac_glow) + 0.03 * m_sac_glow
metal_ch = metal_ch * (1.0 - m_sac_rib) + 0.16 * m_sac_rib
metal_ch = metal_ch * (1.0 - m_mand_cyan) + 0.05 * m_mand_cyan
metal_ch = metal_ch * (1.0 - m_claw) + 0.05 * m_claw
metal_ch = np.clip(metal_ch, 0.02, 0.25)

orm_out = np.stack([ao_ch, rough_ch, metal_ch], axis=2)

# --- 3. UPGRADED 2048x2048 EMISSIVE ---
emis_out = np.zeros((H, W, 3), dtype=np.float32)

sac_e = m_sac_glow * (1.0 - m_sac_rib)
emis_out[:, :, 0] += sac_e * (0.015 + 0.22 * (pod_c ** 1.55))
emis_out[:, :, 1] += sac_e * (0.24 + 0.50 * pod_c)
emis_out[:, :, 2] += sac_e * (0.26 + 0.46 * pod_c)

emis_out[:, :, 0] += m_mand_cyan * 0.09
emis_out[:, :, 1] += m_mand_cyan * 0.45
emis_out[:, :, 2] += m_mand_cyan * 0.52

emis_out[:, :, 0] += m_dorsal_mag * 0.17
emis_out[:, :, 1] += m_dorsal_mag * 0.022
emis_out[:, :, 2] += m_dorsal_mag * 0.09

emis_out[:, :, 0] += m_body_mag * 0.075
emis_out[:, :, 1] += m_body_mag * 0.015
emis_out[:, :, 2] += m_body_mag * 0.042

emis_out = np.clip(emis_out, 0.0, 1.0)

# --- 4. CRISP 2K TANGENT-SPACE NORMAL MAP ---
h_field = np.clip(luma0 * 0.50 + baked_ao * 0.48 + m_sac_rib * 0.38 + m_sac_glow * 0.20, 0.0, 1.0)
h_blur = np.array(Image.fromarray((h_field * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.85)), dtype=np.float32) / 255.0
gx = np.zeros_like(h_blur)
gy = np.zeros_like(h_blur)
gx[:, 1:-1] = (h_blur[:, 2:] - h_blur[:, :-2]) * 3.0
gy[1:-1, :] = (h_blur[2:, :] - h_blur[:-2, :]) * 3.0
nz_n = np.ones_like(h_blur)
n_len = np.sqrt(gx * gx + gy * gy + nz_n * nz_n) + 1e-8
nrm_out = np.stack([(-gx / n_len) * 0.5 + 0.5, (-gy / n_len) * 0.5 + 0.5, (nz_n / n_len) * 0.5 + 0.5], axis=2)

# --- 5. ENCODE 2K JPEGs & PACK GLB ---
def save_and_encode_jpeg(arr, name, quality=91):
    im = Image.fromarray((np.clip(arr, 0, 1) * 255).round().astype(np.uint8), "RGB")
    im.save(f"{TEX_OUT}/{name}.png")
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, subsampling=0, optimize=True)
    return buf.getvalue()

alb_bytes  = save_and_encode_jpeg(alb_out, "albedo", quality=92)
orm_bytes  = save_and_encode_jpeg(orm_out, "orm", quality=90)
nrm_bytes  = save_and_encode_jpeg(nrm_out, "normal", quality=88)
emis_bytes = save_and_encode_jpeg(emis_out, "emissive", quality=90)

img_bvs = {im["bufferView"] for im in gltf.get("images", [])}
new_bin = bytearray()
new_bvs = []
bv_remap = {}

for old_idx, bv in enumerate(gltf["bufferViews"]):
    if old_idx in img_bvs:
        continue
    off = bv.get("byteOffset", 0)
    ln = bv["byteLength"]
    while len(new_bin) % 4 != 0:
        new_bin.append(0)
    new_off = len(new_bin)
    new_bin.extend(bin_data[off:off + ln])
    nbv = dict(bv)
    nbv["byteOffset"] = new_off
    nbv["buffer"] = 0
    bv_remap[old_idx] = len(new_bvs)
    new_bvs.append(nbv)

for acc in gltf.get("accessors", []):
    if "bufferView" in acc:
        acc["bufferView"] = bv_remap[acc["bufferView"]]

def append_image_bv(data_bytes):
    while len(new_bin) % 4 != 0:
        new_bin.append(0)
    off = len(new_bin)
    new_bin.extend(data_bytes)
    bv_idx = len(new_bvs)
    new_bvs.append({"buffer": 0, "byteOffset": off, "byteLength": len(data_bytes)})
    return bv_idx

bv_alb  = append_image_bv(alb_bytes)
bv_orm  = append_image_bv(orm_bytes)
bv_nrm  = append_image_bv(nrm_bytes)
bv_emis = append_image_bv(emis_bytes)

while len(new_bin) % 4 != 0:
    new_bin.append(0)

gltf["bufferViews"] = new_bvs
gltf["buffers"] = [{"byteLength": len(new_bin)}]
gltf["images"] = [
    {"name": "forager_albedo",   "mimeType": "image/jpeg", "bufferView": bv_alb},
    {"name": "forager_orm",      "mimeType": "image/jpeg", "bufferView": bv_orm},
    {"name": "forager_normal",   "mimeType": "image/jpeg", "bufferView": bv_nrm},
    {"name": "forager_emissive", "mimeType": "image/jpeg", "bufferView": bv_emis},
]
gltf["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}]
gltf["textures"] = [
    {"sampler": 0, "source": 0},
    {"sampler": 0, "source": 1},
    {"sampler": 0, "source": 2},
    {"sampler": 0, "source": 3},
]
gltf["materials"] = [{
    "name": "Xenovir_Forager_Chitin",
    "pbrMetallicRoughness": {
        "baseColorFactor": [1.0, 1.0, 1.0, 1.0],
        "baseColorTexture": {"index": 0},
        "metallicFactor": 1.0,
        "roughnessFactor": 1.0,
        "metallicRoughnessTexture": {"index": 1},
    },
    "occlusionTexture": {"index": 1, "strength": 0.90},
    "normalTexture": {"index": 2, "scale": 1.28},
    "emissiveFactor": [1.0, 1.0, 1.0],
    "emissiveTexture": {"index": 3},
    "doubleSided": False,
}]

json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
while len(json_bytes) % 4 != 0:
    json_bytes += b" "

out_total = 12 + 8 + len(json_bytes) + 8 + len(new_bin)
with open(OUT_GLB, "wb") as f:
    f.write(struct.pack("<4sII", b"glTF", 2, out_total))
    f.write(struct.pack("<I4s", len(json_bytes), b"JSON"))
    f.write(json_bytes)
    f.write(struct.pack("<I4s", len(new_bin), b"BIN\x00"))
    f.write(new_bin)

sz = os.path.getsize(OUT_GLB)
print(f"BUILT {OUT_GLB}: {sz:,} bytes ({sz/1048576:.2f} MiB) | alb={len(alb_bytes)//1024}KB orm={len(orm_bytes)//1024}KB nrm={len(nrm_bytes)//1024}KB emis={len(emis_bytes)//1024}KB")
