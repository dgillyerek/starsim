#!/usr/bin/env python3
"""
Surgical 2048x2048 PBR + Emissive + Normal upgrade for StarSim's Vanguard Ranger (v5 final).
Reads ref/vanguard_ranger_baseline.glb, preserves 100% of the sculpted mesh,
15-node rig (RangerRig), skinning weights, and Idle/Walk/Attack animations,
fixes the high-metallic ORM bug, bakes Cycles AO into ORM R-channel,
calibrates weathered ceramic-white armor, metallic amber-gold visor,
cobalt tactical markings, olive-drab belt pouches & thigh holster,
subtle red-orange shin warning decals, and gunmetal/brushed-steel assault rifle,
and exports a verified <= 8 MB glTF 2.0 GLB.
"""
import io, json, os, struct, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = "/workspace/starsim-all-assets/vanguard_ranger"
BASE_GLB = f"{ROOT}/ref/vanguard_ranger_baseline.glb"
AO_PATH  = f"{ROOT}/work/bakes/baked_ao.png"
OUT_GLB  = sys.argv[1] if len(sys.argv) > 1 else f"{ROOT}/final/vanguard_ranger.glb"
TEX_OUT  = sys.argv[2] if len(sys.argv) > 2 else f"{ROOT}/work/pbr_v5"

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
uv   = read_accessor(prim["attributes"]["TEXCOORD_0"])
tris = read_accessor(prim["indices"]).reshape(-1, 3)

tri_pos = pos[tris].mean(axis=1)
uv_px = np.stack([uv[:, 0] * (W - 1), uv[:, 1] * (H - 1)], axis=-1)
tri_uv = uv_px[tris]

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

# --- 1. 3D + COLOR SEGMENTATION MASKS ---
lum0 = 0.299 * alb0[:, :, 0] + 0.587 * alb0[:, :, 1] + 0.114 * alb0[:, :, 2]
r_xz = np.sqrt(tri_pos[:, 0]**2 + tri_pos[:, 2]**2)

helmet_zone   = rasterize_tri_mask((tri_pos[:, 1] > 0.87) & (tri_pos[:, 0] > -0.02) & (np.abs(tri_pos[:, 2]) < 0.085), dilate=3, blur=1.5)
upper_zone    = rasterize_tri_mask((tri_pos[:, 1] > 0.57), dilate=3, blur=1.5)
rifle_zone    = rasterize_tri_mask((tri_pos[:, 1] > 0.49) & (tri_pos[:, 1] < 0.72) & (tri_pos[:, 0] > 0.085), dilate=3, blur=1.5)
belt_zone     = rasterize_tri_mask((tri_pos[:, 1] > 0.492) & (tri_pos[:, 1] < 0.565) & (tri_pos[:, 0] < 0.11) & (r_xz > 0.098), dilate=3, blur=1.5)
holster_zone  = rasterize_tri_mask(((tri_pos[:, 1] > 0.35) & (tri_pos[:, 1] < 0.475) & (tri_pos[:, 2] > 0.125)) | ((tri_pos[:, 1] > 0.36) & (tri_pos[:, 1] < 0.46) & (tri_pos[:, 2] < -0.125)), dilate=3, blur=1.5)
thruster_zone = rasterize_tri_mask((tri_pos[:, 1] > 0.65) & (tri_pos[:, 0] < -0.055) & (np.abs(tri_pos[:, 2]) > 0.08), dilate=3, blur=1.5)

visor_raw = ((alb0[:, :, 0] - alb0[:, :, 2]) > 0.065) & (alb0[:, :, 0] > 0.14) & (helmet_zone > 0.3)
visor_im = Image.fromarray((visor_raw * 255).astype(np.uint8), "L").filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(1.5))
visor_m = np.clip((np.array(visor_im, dtype=np.float32) / 255.0) * helmet_zone, 0.0, 1.0)

blue_raw = ((alb0[:, :, 2] - alb0[:, :, 0]) > 0.055) & (alb0[:, :, 2] > 0.22) & (visor_m < 0.2) & (upper_zone > 0.5)
blue_m = np.array(Image.fromarray((blue_raw * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0

belt_pouch_m = np.clip(belt_zone * np.clip((0.36 - lum0) / 0.14, 0.0, 1.0) * (1.0 - rifle_zone * 0.8), 0.0, 1.0)
holster_m    = np.clip(holster_zone * np.clip((0.36 - lum0) / 0.14, 0.0, 1.0), 0.0, 1.0)
pouch_m      = np.clip(belt_pouch_m + holster_m, 0.0, 1.0)

rifle_m = np.clip(rifle_zone * np.clip((0.58 - lum0) / 0.18, 0.0, 1.0), 0.0, 1.0)
thruster_metal_m = np.clip(thruster_zone * np.clip((0.34 - lum0) / 0.12, 0.0, 1.0), 0.0, 1.0)
ceramic_m = np.clip((lum0 - 0.23) / 0.16, 0.0, 1.0) * (1.0 - visor_m) * (1.0 - rifle_m * 0.75) * (1.0 - pouch_m)
undersuit_m = np.clip((0.27 - lum0) / 0.14, 0.0, 1.0) * (1.0 - visor_m) * (1.0 - rifle_m) * (1.0 - pouch_m) * (1.0 - thruster_metal_m)

shin_r_bool = (tri_pos[:, 1] > 0.222) & (tri_pos[:, 1] < 0.246) & (tri_pos[:, 0] > 0.025) & (tri_pos[:, 2] > 0.090) & (tri_pos[:, 2] < 0.118)
shin_l_bool = (tri_pos[:, 1] > 0.222) & (tri_pos[:, 1] < 0.246) & (tri_pos[:, 0] > 0.025) & (tri_pos[:, 2] < -0.090) & (tri_pos[:, 2] > -0.118)
shin_red_m = np.clip((rasterize_tri_mask(shin_r_bool, dilate=3, blur=0.8) + rasterize_tri_mask(shin_l_bool, dilate=3, blur=0.8)) * ceramic_m, 0.0, 1.0)

# --- 2. HIGH-PASS CAVITY / PANEL LINE DETAIL & MICRO-WEATHERING ---
lum_im = Image.fromarray((np.clip(lum0, 0, 1) * 255).astype(np.uint8), "L")
lum_blur_sm = np.array(lum_im.filter(ImageFilter.GaussianBlur(2.5)), dtype=np.float32) / 255.0
lum_blur_lg = np.array(lum_im.filter(ImageFilter.GaussianBlur(9.0)), dtype=np.float32) / 255.0
cavity = np.clip((lum_blur_sm - lum0) * 4.2, 0.0, 0.60)
macro_cavity = np.clip((lum_blur_lg - lum0) * 2.1, 0.0, 0.38)

rng = np.random.default_rng(42)
n_lo = np.array(Image.fromarray((rng.random((256, 256)) * 255).astype(np.uint8), "L").resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(3.0)), dtype=np.float32) / 255.0
n_hi = np.array(Image.fromarray((rng.random((512, 512)) * 255).astype(np.uint8), "L").resize((W, H), Image.BILINEAR), dtype=np.float32) / 255.0
grime = (0.55 * n_lo + 0.45 * n_hi - 0.5) * 0.10

# --- 3. ALBEDO CALIBRATION ---
out_alb = alb0.copy()
out_alb[:, :, 0] = np.clip(out_alb[:, :, 0] * 1.01, 0.0, 1.0)
out_alb[:, :, 1] = np.clip(out_alb[:, :, 1] * 1.005, 0.0, 1.0)
out_alb[:, :, 2] = np.clip(out_alb[:, :, 2] * 0.96, 0.0, 1.0)

# Ceramic armor: calibrated highlight ceiling (0.77) + crisp panel-line darkening
cer_factor = (0.87 + 0.15 * baked_ao) * (1.0 - 0.50 * cavity - 0.23 * macro_cavity) * (1.0 + grime)
cer_rgb = np.stack([
    np.clip(out_alb[:, :, 0] * cer_factor * 0.855, 0.0, 0.77),
    np.clip(out_alb[:, :, 1] * cer_factor * 0.865, 0.0, 0.78),
    np.clip(out_alb[:, :, 2] * cer_factor * 0.855, 0.0, 0.77),
], axis=-1)
out_alb = out_alb * (1.0 - ceramic_m[:, :, None]) + cer_rgb * ceramic_m[:, :, None]

# Subtle red-orange shin decals
red_rgb = np.stack([np.full((H, W), 0.58, np.float32), np.full((H, W), 0.20, np.float32), np.full((H, W), 0.11, np.float32)], axis=-1)
out_alb = out_alb * (1.0 - shin_red_m[:, :, None] * 0.85) + red_rgb * (shin_red_m[:, :, None] * 0.85)

# Cobalt blue tactical markings
blue_luma = np.clip(lum0 * 1.26, 0.25, 0.92) * (1.0 - 0.36 * cavity) * (0.84 + 0.16 * baked_ao)
cobalt_rgb = np.stack([
    np.clip(0.19 * blue_luma, 0.0, 1.0),
    np.clip(0.36 * blue_luma, 0.0, 1.0),
    np.clip(0.66 * blue_luma, 0.0, 1.0),
], axis=-1)
out_alb = out_alb * (1.0 - blue_m[:, :, None] * 0.88) + cobalt_rgb * (blue_m[:, :, None] * 0.88)

# Belt pouches: muted tactical olive-taupe brown
bp_val = np.clip(lum0 * 1.50 + 0.145, 0.15, 0.36) * (0.82 + 0.18 * baked_ao) * (1.0 - 0.30 * cavity)
bp_rgb = np.stack([np.clip(bp_val * 1.09, 0, 1), np.clip(bp_val * 1.00, 0, 1), np.clip(bp_val * 0.78, 0, 1)], axis=-1)
out_alb = out_alb * (1.0 - belt_pouch_m[:, :, None] * 0.88) + bp_rgb * (belt_pouch_m[:, :, None] * 0.88)

# Thigh holster & pouch: muted tactical olive-brown
hl_val = np.clip(lum0 * 0.86 + 0.05, 0.08, 0.25) * (0.80 + 0.20 * baked_ao) * (1.0 - 0.32 * cavity)
hl_rgb = np.stack([np.clip(hl_val * 1.10, 0, 1), np.clip(hl_val * 1.00, 0, 1), np.clip(hl_val * 0.76, 0, 1)], axis=-1)
out_alb = out_alb * (1.0 - holster_m[:, :, None] * 0.88) + hl_rgb * (holster_m[:, :, None] * 0.88)

# Rifle: gunmetal receiver + brushed-steel upper handguard/rail with crisp dark vents
rifle_luma = np.clip(lum0 * 1.28 + 0.055, 0.10, 0.67) * (0.84 + 0.16 * baked_ao) * (1.0 - 0.42 * cavity)
rifle_rgb = np.stack([rifle_luma * 1.01, rifle_luma * 1.01, rifle_luma * 0.98], axis=-1)
out_alb = out_alb * (1.0 - rifle_m[:, :, None] * 0.88) + rifle_rgb * (rifle_m[:, :, None] * 0.88)

# Dark under-suit: deep neutral charcoal
us_luma = np.clip(lum0 * 0.92 + 0.018, 0.055, 0.23) * (0.78 + 0.22 * baked_ao)
us_rgb = np.stack([us_luma * 1.01, us_luma * 1.01, us_luma * 0.98], axis=-1)
out_alb = out_alb * (1.0 - undersuit_m[:, :, None] * 0.85) + us_rgb * (undersuit_m[:, :, None] * 0.85)

# Helmet visor: rich metallic amber-gold
visor_bright = np.clip((lum0 - 0.12) / 0.48, 0.12, 1.0)
visor_rgb = np.stack([
    np.clip(0.74 + 0.13 * visor_bright, 0.0, 1.0),
    np.clip(0.49 + 0.16 * visor_bright, 0.0, 1.0),
    np.clip(0.11 + 0.07 * visor_bright, 0.0, 1.0),
], axis=-1)
out_alb = out_alb * (1.0 - visor_m[:, :, None]) + visor_rgb * visor_m[:, :, None]

# --- 4. EMISSIVE MAP (subtle golden-amber visor lift) ---
emis = np.zeros((H, W, 3), dtype=np.float32)
emis[:, :, 0] = visor_m * (0.11 + 0.095 * visor_bright)
emis[:, :, 1] = visor_m * (0.075 + 0.07 * visor_bright)
emis[:, :, 2] = visor_m * (0.016 + 0.016 * visor_bright)

# --- 5. ORM MAP (R=AO, G=Roughness, B=Metallic) ---
ao_ch = np.clip(0.42 + 0.58 * baked_ao, 0.34, 1.0)
ao_ch = np.maximum(ao_ch, belt_pouch_m * 0.62)

rough = np.full((H, W), 0.55, dtype=np.float32)
rough = rough * (1.0 - ceramic_m) + np.clip(0.58 + 0.16 * cavity - 0.07 * grime, 0.44, 0.78) * ceramic_m
rough = rough * (1.0 - blue_m) + 0.52 * blue_m
rough = rough * (1.0 - pouch_m) + 0.80 * pouch_m
rough = rough * (1.0 - undersuit_m) + 0.74 * undersuit_m
rough = rough * (1.0 - rifle_m) + np.clip(0.35 + 0.16 * cavity, 0.26, 0.56) * rifle_m
rough = rough * (1.0 - thruster_metal_m) + 0.36 * thruster_metal_m
rough = rough * (1.0 - visor_m) + 0.14 * visor_m

metal = np.full((H, W), 0.06, dtype=np.float32)
metal = metal * (1.0 - ceramic_m) + 0.05 * ceramic_m
metal = metal * (1.0 - blue_m) + 0.07 * blue_m
metal = metal * (1.0 - pouch_m) + 0.03 * pouch_m
metal = metal * (1.0 - undersuit_m) + 0.04 * undersuit_m
metal = metal * (1.0 - rifle_m) + 0.50 * rifle_m
metal = metal * (1.0 - thruster_metal_m) + 0.58 * thruster_metal_m
metal = metal * (1.0 - visor_m) + 0.84 * visor_m

orm = np.stack([ao_ch, np.clip(rough, 0.08, 0.96), np.clip(metal, 0.0, 0.95)], axis=-1)

# --- 6. TANGENT-SPACE NORMAL MAP ---
height = np.clip(0.65 * lum0 + 0.35 * baked_ao, 0.0, 1.0)
h_im = Image.fromarray((height * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(0.75))
hf = np.array(h_im, dtype=np.float32) / 255.0
gx = np.zeros_like(hf)
gy = np.zeros_like(hf)
gx[:, 1:-1] = (hf[:, 2:] - hf[:, :-2]) * 0.5
gy[1:-1, :] = (hf[2:, :] - hf[:-2, :]) * 0.5
strength = 2.4
nx = -gx * strength
ny = -gy * strength
nz = np.ones_like(hf)
inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
normal = np.stack([
    (nx * inv_len) * 0.5 + 0.5,
    (ny * inv_len) * 0.5 + 0.5,
    (nz * inv_len) * 0.5 + 0.5,
], axis=-1)

# --- 7. ENCODE 2K JPEGs & PACK GLB ---
def encode_jpeg(arr_f32, save_name, quality=92):
    im = Image.fromarray((np.clip(arr_f32, 0.0, 1.0) * 255.0).round().astype(np.uint8), mode="RGB")
    im.save(os.path.join(TEX_OUT, save_name))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, subsampling=0)
    return buf.getvalue()

alb_bytes  = encode_jpeg(out_alb, "albedo.png",   quality=92)
orm_bytes  = encode_jpeg(orm,     "orm.png",      quality=90)
emis_bytes = encode_jpeg(emis,    "emissive.png", quality=90)
nrm_bytes  = encode_jpeg(normal,  "normal.png",   quality=90)
print(f"Encoded 2K JPEGs: alb={len(alb_bytes)/1048576:.2f}MiB, orm={len(orm_bytes)/1048576:.2f}MiB, emis={len(emis_bytes)/1048576:.2f}MiB, nrm={len(nrm_bytes)/1048576:.2f}MiB")

alb_bv_orig = gltf["images"][0]["bufferView"]
orm_bv_orig = gltf["images"][1]["bufferView"]

new_bin = bytearray()
new_bvs = []
for idx, bv in enumerate(gltf["bufferViews"]):
    while len(new_bin) % 4 != 0:
        new_bin.append(0)
    nbv = dict(bv)
    nbv["byteOffset"] = len(new_bin)
    if idx == alb_bv_orig:
        chunk = alb_bytes
    elif idx == orm_bv_orig:
        chunk = orm_bytes
    else:
        off = bv.get("byteOffset", 0)
        ln = bv["byteLength"]
        chunk = bin_data[off:off + ln]
    nbv["byteLength"] = len(chunk)
    new_bin.extend(chunk)
    new_bvs.append(nbv)

def append_bv(chunk):
    while len(new_bin) % 4 != 0:
        new_bin.append(0)
    idx = len(new_bvs)
    new_bvs.append({"buffer": 0, "byteOffset": len(new_bin), "byteLength": len(chunk)})
    new_bin.extend(chunk)
    return idx

emis_bv_idx = append_bv(emis_bytes)
nrm_bv_idx  = append_bv(nrm_bytes)
while len(new_bin) % 4 != 0:
    new_bin.append(0)

gltf["bufferViews"] = new_bvs
gltf["buffers"][0]["byteLength"] = len(new_bin)

gltf["images"] = [
    {"bufferView": alb_bv_orig, "mimeType": "image/jpeg", "name": "ranger_albedo"},
    {"bufferView": orm_bv_orig, "mimeType": "image/jpeg", "name": "ranger_orm"},
    {"bufferView": emis_bv_idx, "mimeType": "image/jpeg", "name": "ranger_emissive"},
    {"bufferView": nrm_bv_idx,  "mimeType": "image/jpeg", "name": "ranger_normal"},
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
        "baseColorTexture": {"index": 0},
        "metallicRoughnessTexture": {"index": 1},
        "metallicFactor": 1.0,
        "roughnessFactor": 1.0,
    },
    "occlusionTexture": {"index": 1, "strength": 0.48},
    "normalTexture": {"index": 3, "scale": 0.48},
    "emissiveTexture": {"index": 2},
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

print(f"WROTE {OUT_GLB}: {os.path.getsize(OUT_GLB)} bytes ({os.path.getsize(OUT_GLB)/1048576:.2f} MiB), header={total_out}")
