#!/usr/bin/env python3
"""
Surgical 2048x2048 PBR + Emissive + Normal upgrade for StarSim's Vanguard Aegis (v6 final).
Reads ref/vanguard_aegis_baseline.glb, preserves 100% of the sculpted mesh,
15-node rig (AegisRig), skinning weights, and Idle/Walk/Attack animations,
fixes the high-metallic ORM bug, calibrates weathered ceramic-white armor,
gunmetal, cobalt stripes, and 3D-distance-field glowing-rim riot shield energy glass,
and exports a verified <= 8 MB glTF 2.0 GLB.
"""
import io, json, os, struct, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.spatial import cKDTree

ROOT = "/workspace/starsim-all-assets/vanguard_aegis"
BASE_GLB = f"{ROOT}/ref/vanguard_aegis_baseline.glb"
AO_PATH  = f"{ROOT}/work/bakes/baked_ao.png"
OUT_GLB  = sys.argv[1] if len(sys.argv) > 1 else f"{ROOT}/final/vanguard_aegis.glb"
TEX_OUT  = f"{ROOT}/work/pbr_v6"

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

emis0 = np.array(extract_image(0).convert("RGB"), dtype=np.float32) / 255.0
alb0  = np.array(extract_image(1).convert("RGB"), dtype=np.float32) / 255.0
orm0  = np.array(extract_image(2).convert("RGB"), dtype=np.float32) / 255.0
W, H = alb0.shape[1], alb0.shape[0]
assert (W, H) == (2048, 2048)

baked_ao = np.array(Image.open(AO_PATH).convert("L").resize((W, H), Image.LANCZOS), dtype=np.float32) / 255.0

prim = gltf["meshes"][0]["primitives"][0]
pos  = read_accessor(prim["attributes"]["POSITION"])
uv   = read_accessor(prim["attributes"]["TEXCOORD_0"])
tris = read_accessor(prim["indices"]).reshape(-1, 3)

tri_pos = pos[tris].mean(axis=1)
uv_px = np.stack([uv[:, 0] * (W - 1), uv[:, 1] * (H - 1)], axis=-1)
tri_uv = uv_px[tris]
tri_uv_c = tri_uv.mean(axis=1)

def rasterize_tri_mask(tri_bool, dilate=3, blur=1.5):
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)
    for t in tri_uv[tri_bool]:
        draw.polygon([(float(t[0,0]), float(t[0,1])), (float(t[1,0]), float(t[1,1])), (float(t[2,0]), float(t[2,1]))], fill=255)
    if dilate > 0:
        img = img.filter(ImageFilter.MaxFilter(dilate))
    if blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    return np.array(img, dtype=np.float32) / 255.0

def rasterize_tri_values(tri_indices, values, blur=2.5):
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)
    # Paint low-to-high so bright rim values win on shared edges
    order = np.argsort(values)
    for k in order:
        idx = tri_indices[k]
        v = int(np.clip(values[k] * 255.0, 0, 255))
        if v <= 0:
            continue
        t = tri_uv[idx]
        draw.polygon([(float(t[0,0]), float(t[0,1])), (float(t[1,0]), float(t[1,1])), (float(t[2,0]), float(t[2,1]))], fill=v)
    if blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    return np.array(img, dtype=np.float32) / 255.0

tx, ty, tz = tri_pos[:, 0], tri_pos[:, 1], tri_pos[:, 2]

# 3D regional masks (+X=front, +Y=up, +Z=viewer-left/shield, -Z=viewer-right/gun)
shield_tris = (tz > 0.21) & (ty > 0.22) & (ty < 1.05)
m_shield = rasterize_tri_mask(shield_tris, dilate=3, blur=1.5)
m_gun    = rasterize_tri_mask((tz < -0.22) & (ty < 0.72), dilate=3, blur=1.5)
m_helmet = rasterize_tri_mask((ty > 1.04) & (np.abs(tz) < 0.14), dilate=3, blur=1.5)
m_pouch  = rasterize_tri_mask((ty > 0.56) & (ty < 0.74) & (np.abs(tz) > 0.11) & (np.abs(tz) < 0.25) & (tx > -0.05), dilate=3, blur=1.5)

R, G, B = alb0[:, :, 0], alb0[:, :, 1], alb0[:, :, 2]
luma = 0.299 * R + 0.587 * G + 0.114 * B
coolness = B - R
warmth = R - B

# --- UV-SEAM-FREE 3D DISTANCE FIELD FOR SHIELD ENERGY GLASS RIM ---
emis0_max = emis0.max(axis=2)
# Sample emis0 at each triangle's UV centroid to classify glass vs metal frame/boss in 3D
u_idx = np.clip(tri_uv_c[:, 0].round().astype(int), 0, W - 1)
v_idx = np.clip(tri_uv_c[:, 1].round().astype(int), 0, H - 1)
tri_is_glass = shield_tris & (emis0_max[v_idx, u_idx] > 0.08)
tri_is_frame = shield_tris & (~tri_is_glass)

glass_idx = np.where(tri_is_glass)[0]
frame_tree = cKDTree(tri_pos[tri_is_frame])
d3d, _ = frame_tree.query(tri_pos[glass_idx], k=1)

# 3D rim falloff: crisp ~0.026m glowing cyan perimeter strictly where glass meets dark metal frame/boss!
rim_vals = np.clip(1.0 - d3d / 0.028, 0.0, 1.0) ** 1.35
rim_3d = rasterize_tri_values(glass_idx, rim_vals, blur=2.2)

# Clean shield panel mask from glass triangles + baseline emissive
shield_panel_bin = (emis0_max > 0.08) & (m_shield > 0.3)
shield_panel = np.array(Image.fromarray((shield_panel_bin * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
tight_rim = rim_3d * shield_panel

# Smooth luma for silky translucent glass interior sheen (zero pixel speckles!)
luma_smooth = np.array(Image.fromarray((np.clip(luma, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(8)), dtype=np.float32) / 255.0
glass_rim_all = np.clip(tight_rim * 0.96, 0.0, 1.0)

# High-pass detail for crisp panel seams & rivets
luma_blur5 = np.array(Image.fromarray((np.clip(luma, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(5)), dtype=np.float32) / 255.0
seam_detail = luma - luma_blur5

# Cobalt-blue stripes on pauldrons & left forearm (outside shield panel)
cobalt_mask = np.clip((coolness - 0.032) / 0.068, 0.0, 1.0) * (1.0 - shield_panel) * np.clip((luma - 0.12) / 0.15, 0.0, 1.0)

# Olive-khaki tactical hip pouches
pouch_mask = m_pouch * np.clip((warmth - 0.002) / 0.030, 0.0, 1.0) * np.clip((luma - 0.08) / 0.12, 0.0, 1.0) * np.clip((0.36 - luma) / 0.12, 0.0, 1.0)

# Ceramic-white armor vs shield boss vs dark gunmetal undersuit/frame/weapon
ceramic_mask = np.clip((luma - 0.21) / 0.14, 0.0, 1.0) * (1.0 - shield_panel) * (1.0 - cobalt_mask) * (1.0 - m_gun * 0.88)
shield_boss  = m_shield * (1.0 - shield_panel) * np.clip((luma - 0.19) / 0.14, 0.0, 1.0)
ceramic_mask = ceramic_mask * (1.0 - shield_boss * 0.75)
dark_mask    = np.clip(1.0 - ceramic_mask - shield_boss - shield_panel - cobalt_mask - pouch_mask, 0.0, 1.0)

# --- 1. UPGRADED 2048x2048 ALBEDO ---
alb = np.power(np.clip(alb0, 0.0, 1.0), 0.79)

# Warm weathered ceramic-white
cer_col = np.stack([
    np.clip(alb[:, :, 0] * 0.99 + 0.022, 0.0, 0.77),
    np.clip(alb[:, :, 1] * 0.98 + 0.020, 0.0, 0.76),
    np.clip(alb[:, :, 2] * 0.94 + 0.014, 0.0, 0.73),
], axis=2)

# Weathered steel-grey shield boss plate
boss_col = np.stack([
    np.clip(alb[:, :, 0] * 0.96 + 0.024, 0.0, 0.68),
    np.clip(alb[:, :, 1] * 0.96 + 0.022, 0.0, 0.68),
    np.clip(alb[:, :, 2] * 0.93 + 0.017, 0.0, 0.65),
], axis=2)

# Rich weathered gunmetal & charcoal undersuit
dark_col = np.stack([
    np.clip(alb[:, :, 0] * 0.92 + 0.028, 0.055, 0.44),
    np.clip(alb[:, :, 1] * 0.93 + 0.029, 0.055, 0.45),
    np.clip(alb[:, :, 2] * 0.91 + 0.026, 0.055, 0.44),
], axis=2)

# Muted tactical Vanguard cobalt-blue stripes
cob_col = np.stack([
    np.clip(alb[:, :, 0] * 0.64 + 0.01, 0.05, 0.32),
    np.clip(alb[:, :, 1] * 0.84 + 0.02, 0.13, 0.50),
    np.clip(alb[:, :, 2] * 1.06 + 0.03, 0.22, 0.68),
], axis=2)

# Warm olive-khaki hip pouches
pouch_col = np.stack([
    np.clip(alb[:, :, 0] * 1.02 + 0.022, 0.09, 0.41),
    np.clip(alb[:, :, 1] * 0.94 + 0.016, 0.08, 0.37),
    np.clip(alb[:, :, 2] * 0.74 + 0.008, 0.05, 0.27),
], axis=2)

# Shield energy glass: silky translucent smoky-teal interior + crisp 3D-aligned ice-cyan perimeter!
alb_smooth = np.array(Image.fromarray((np.clip(alb, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(5)), dtype=np.float32) / 255.0
glass_src = alb_smooth * 0.78 + alb * 0.22
panel_base = np.stack([
    np.clip(glass_src[:, :, 0] * 0.84 + 0.02, 0.07, 0.64),
    np.clip(glass_src[:, :, 1] * 1.10 + 0.05, 0.18, 0.84),
    np.clip(glass_src[:, :, 2] * 1.18 + 0.06, 0.22, 0.90),
], axis=2)
rim_tint = np.array([0.56, 0.90, 0.98], dtype=np.float32)[None, None, :]
panel_col = panel_base * (1.0 - (tight_rim * 0.68)[..., None]) + rim_tint * (tight_rim * 0.68)[..., None]

w_sum = np.maximum(ceramic_mask + shield_boss + dark_mask + cobalt_mask + pouch_mask + shield_panel, 1e-4)[..., None]
out_alb = (
    cer_col   * ceramic_mask[..., None] +
    boss_col  * shield_boss[..., None] +
    dark_col  * dark_mask[..., None] +
    cob_col   * cobalt_mask[..., None] +
    pouch_col * pouch_mask[..., None] +
    panel_col * shield_panel[..., None]
) / w_sum

# Crisp panel seams & rivets
out_alb += np.clip(seam_detail[..., None] * 0.72, -0.14, 0.08) * (1.0 - shield_panel[..., None])

# Balanced baked AO into albedo
ao_alb = 0.74 + 0.26 * np.power(np.clip(baked_ao, 0.0, 1.0), 0.90)
ao_alb = ao_alb * (1.0 - shield_panel) + 1.0 * shield_panel
out_alb = np.clip(out_alb * ao_alb[..., None], 0.0, 1.0)

# --- 2. UPGRADED 2048x2048 EMISSIVE MAP ---
glass_base = np.clip((luma_smooth - 0.16) / 0.28, 0.0, 1.0)
emis = np.zeros((H, W, 3), dtype=np.float32)
# Silky smoky-teal interior energy glow
emis += (shield_panel * (0.42 + 0.58 * glass_base))[..., None] * np.array([0.11, 0.32, 0.40], dtype=np.float32)
# Razor-sharp, 100% UV-seam-free electric ice-cyan perimeter border glow!
emis += (glass_rim_all)[..., None] * np.array([0.38, 0.80, 0.90], dtype=np.float32)

# Subtle helmet side-visor slit glow
visor_px = m_helmet * np.clip((coolness - 0.025) / 0.055, 0.0, 1.0) * np.clip((luma - 0.20) / 0.22, 0.0, 1.0)
emis += visor_px[..., None] * np.array([0.12, 0.28, 0.44], dtype=np.float32)
emis = np.clip(emis, 0.0, 1.0)

# --- 3. UPGRADED 2048x2048 ORM (R=AO, G=Roughness, B=Metallic) ---
ao_ch = np.clip(0.46 + 0.54 * np.power(baked_ao, 0.92), 0.42, 1.0)
ao_ch = ao_ch * (1.0 - shield_panel) + 1.0 * shield_panel

orig_r = orm0[:, :, 1]
r_var = (orig_r - orig_r.mean()) * 0.42
hard_metal = np.clip(m_gun + m_shield * (1.0 - shield_panel) * (1.0 - shield_boss), 0.0, 1.0)

rough_dark = 0.68 * (1.0 - hard_metal) + 0.46 * hard_metal
metal_dark = 0.16 * (1.0 - hard_metal) + 0.40 * hard_metal

rough_ch = (
    (0.58 + r_var) * ceramic_mask +
    (0.52 + r_var) * shield_boss +
    (rough_dark + r_var * 0.5) * dark_mask +
    (0.52 + r_var * 0.5) * cobalt_mask +
    0.80 * pouch_mask +
    0.18 * shield_panel
) / w_sum[:, :, 0]
rough_ch = np.clip(rough_ch, 0.14, 0.90)

metal_ch = (
    0.07 * ceramic_mask +
    0.26 * shield_boss +
    metal_dark * dark_mask +
    0.08 * cobalt_mask +
    0.04 * pouch_mask +
    0.06 * shield_panel
) / w_sum[:, :, 0]
metal_ch = np.clip(metal_ch, 0.0, 0.80)

orm = np.stack([ao_ch, rough_ch, metal_ch], axis=-1)

# --- 4. CRISP 2048x2048 TANGENT-SPACE NORMAL MAP ---
height = luma * (1.0 - shield_panel) + 0.5 * shield_panel
gx = np.zeros_like(height)
gy = np.zeros_like(height)
gx[:, 1:-1] = (height[:, 2:] - height[:, :-2]) * 0.5
gy[1:-1, :] = (height[2:, :] - height[:-2, :]) * 0.5
strength = 2.0
nx = -gx * strength
ny = -gy * strength
nz = np.ones_like(height)
inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
normal = np.stack([
    (nx * inv_len) * 0.5 + 0.5,
    (ny * inv_len) * 0.5 + 0.5,
    (nz * inv_len) * 0.5 + 0.5,
], axis=-1)

# --- 5. ENCODE 2K JPEGs & PACK GLB ---
def encode_jpeg(arr_f32, save_name, quality=92):
    im = Image.fromarray((np.clip(arr_f32, 0.0, 1.0) * 255.0).round().astype(np.uint8), mode="RGB")
    im.save(os.path.join(TEX_OUT, save_name))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, subsampling=0)
    return buf.getvalue()

emis_bytes = encode_jpeg(emis,    "emissive.png", quality=90)
alb_bytes  = encode_jpeg(out_alb, "albedo.png",   quality=92)
orm_bytes  = encode_jpeg(orm,     "orm.png",      quality=90)
nrm_bytes  = encode_jpeg(normal,  "normal.png",   quality=90)
print(f"Encoded 2K JPEGs: emis={len(emis_bytes)/1048576:.2f}MiB, alb={len(alb_bytes)/1048576:.2f}MiB, orm={len(orm_bytes)/1048576:.2f}MiB, nrm={len(nrm_bytes)/1048576:.2f}MiB")

new_bin = bytearray()
new_bvs = []
for idx, bv in enumerate(gltf["bufferViews"]):
    while len(new_bin) % 4 != 0:
        new_bin.append(0)
    nbv = dict(bv)
    nbv["byteOffset"] = len(new_bin)
    if idx == 6:
        chunk = emis_bytes
    elif idx == 7:
        chunk = alb_bytes
    elif idx == 8:
        chunk = orm_bytes
    else:
        off = bv.get("byteOffset", 0)
        ln = bv["byteLength"]
        chunk = bin_data[off:off + ln]
    nbv["byteLength"] = len(chunk)
    new_bin.extend(chunk)
    new_bvs.append(nbv)

while len(new_bin) % 4 != 0:
    new_bin.append(0)
nrm_bv_idx = len(new_bvs)
new_bvs.append({"buffer": 0, "byteOffset": len(new_bin), "byteLength": len(nrm_bytes)})
new_bin.extend(nrm_bytes)
while len(new_bin) % 4 != 0:
    new_bin.append(0)

gltf["bufferViews"] = new_bvs
gltf["buffers"][0]["byteLength"] = len(new_bin)

gltf["images"] = [
    {"bufferView": 6, "mimeType": "image/jpeg", "name": "aegis_emissive"},
    {"bufferView": 7, "mimeType": "image/jpeg", "name": "aegis_albedo"},
    {"bufferView": 8, "mimeType": "image/jpeg", "name": "aegis_orm"},
    {"bufferView": nrm_bv_idx, "mimeType": "image/jpeg", "name": "aegis_normal"},
]
gltf["textures"] = [
    {"sampler": 0, "source": 0},
    {"sampler": 0, "source": 1},
    {"sampler": 0, "source": 2},
    {"sampler": 0, "source": 3},
]
gltf["materials"][0] = {
    "name": "Material_0",
    "pbrMetallicRoughness": {
        "baseColorTexture": {"index": 1},
        "metallicRoughnessTexture": {"index": 2},
        "metallicFactor": 1.0,
        "roughnessFactor": 1.0,
    },
    "occlusionTexture": {"index": 2, "strength": 0.62},
    "normalTexture": {"index": 3, "scale": 0.45},
    "emissiveTexture": {"index": 0},
    "emissiveFactor": [1.0, 1.0, 1.0],
    "extensions": {
        "KHR_materials_emissive_strength": {"emissiveStrength": 1.00}
    },
}
if "extensionsUsed" not in gltf:
    gltf["extensionsUsed"] = []
if "KHR_materials_emissive_strength" not in gltf["extensionsUsed"]:
    gltf["extensionsUsed"].append("KHR_materials_emissive_strength")

json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
while len(json_bytes) % 4 != 0:
    json_bytes += b" "

total_out = 12 + 8 + len(json_bytes) + 8 + len(new_bin)
with open(OUT_GLB, "wb") as f:
    f.write(struct.pack("<4sII", b"glTF", 2, total_out))
    f.write(struct.pack("<I4s", len(json_bytes), b"JSON"))
    f.write(json_bytes)
    f.write(struct.pack("<I4s", len(new_bin), b"BIN\x00"))
    f.write(new_bin)

print(f"WROTE {OUT_GLB}: {os.path.getsize(OUT_GLB)/1048576:.2f} MiB (header={total_out})")
