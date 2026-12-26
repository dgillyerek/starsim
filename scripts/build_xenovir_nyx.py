#!/usr/bin/env python3
"""
Reproducible 2K PBR + Emissive surgical upgrade builder for Xenovir Nyx (xenovir_nyx.glb).
Preserves 100% of the rigged 15-node xenovir_nyx_mesh_Rig skeleton, vertex skinning, and Idle/Walk/Attack animations.
Fixes the baseline 0.998-metallic ORM bug, bakes Cycles AO, restores glossy iridescent violet-obsidian chitin,
luminous rose-magenta dorsal spines/gills/vents, and icy cyan-turquoise bioluminescent blade claws.
"""
import io, json, os, struct, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = "/workspace/starsim-all-assets/xenovir_nyx"
IN_GLB = f"{ROOT}/ref/xenovir_nyx_baseline.glb"
AO_PATH = f"{ROOT}/work/bakes/baked_ao.png"

TAG = sys.argv[1] if len(sys.argv) > 1 else "final"
OUT_GLB = sys.argv[2] if len(sys.argv) > 2 else f"{ROOT}/work/xenovir_nyx_{TAG}.glb"
TEX_OUT = f"{ROOT}/work/pbr_{TAG}"
os.makedirs(TEX_OUT, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)

with open(IN_GLB, "rb") as f:
    magic, version, total_len = struct.unpack("<4sII", f.read(12))
    assert magic == b"glTF" and version == 2
    c0_len, c0_type = struct.unpack("<I4s", f.read(8))
    gltf = json.loads(f.read(c0_len))
    c1_len, c1_type = struct.unpack("<I4s", f.read(8))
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
H, W = alb0.shape[:2]
assert (W, H) == (2048, 2048)

baked_ao = np.array(Image.open(AO_PATH).convert("L").resize((W, H), Image.LANCZOS), dtype=np.float32) / 255.0

prim = gltf["meshes"][0]["primitives"][0]
pos  = read_accessor(prim["attributes"]["POSITION"])
nrm  = read_accessor(prim["attributes"]["NORMAL"])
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

def rasterize_tri_scalar(tri_vals, blur=3.0, bg=128):
    img = Image.new("L", (W, H), bg)
    draw = ImageDraw.Draw(img)
    vals_u8 = np.clip(tri_vals * 255.0, 0, 255).astype(np.uint8)
    for t, v in zip(tri_uv, vals_u8):
        if v == bg: continue
        draw.polygon([(float(t[0,0]), float(t[0,1])), (float(t[1,0]), float(t[1,1])), (float(t[2,0]), float(t[2,1]))], fill=int(v))
    if blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    return np.array(img, dtype=np.float32) / 255.0

def blur_f(arr, r):
    im = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8), mode="L")
    return np.array(im.filter(ImageFilter.GaussianBlur(r)), dtype=np.float32) / 255.0

height_uv = rasterize_tri_scalar(np.clip(tri_pos[:, 1] / 1.00, 0.0, 1.0), blur=5.0, bg=128)

# --- 1. COLOR & 3D SEGMENTATION MASKS ---
R0, G0, B0 = alb0[:, :, 0], alb0[:, :, 1], alb0[:, :, 2]
lum0 = 0.299 * R0 + 0.587 * G0 + 0.114 * B0

# (a) Luminous icy cyan-turquoise blade claws (cerulean base -> aqua-turquoise mid -> icy cyan tip)
cyan_raw = np.clip((np.minimum(G0, B0) - R0 - 0.050) / 0.17, 0.0, 1.0) * np.clip((B0 - 0.19) / 0.22, 0.0, 1.0)
cyan_core = np.clip((np.minimum(G0, B0) - R0 - 0.17) / 0.24, 0.0, 1.0) * np.clip((G0 - 0.34) / 0.30, 0.0, 1.0)
cyan_halo = blur_f(cyan_raw, 1.2)
cyan_m = np.clip(np.maximum(cyan_raw, cyan_halo * 0.45), 0.0, 1.0)

# (b) Organic translucent rose-magenta dorsal spines, cranial crest gills, neck gills, ribcage & wrist/elbow vents
dorsal_3d = rasterize_tri_mask(
    (tri_pos[:, 1] > 0.68) & (tri_pos[:, 0] < 0.04) & (np.abs(tri_pos[:, 2]) < 0.15),
    dilate=5, blur=2.0
)
head_gill_3d = rasterize_tri_mask(
    (tri_pos[:, 1] > 0.72) & (tri_pos[:, 0] >= 0.02) & (np.abs(tri_pos[:, 2]) < 0.15),
    dilate=3, blur=1.5
)
mag_pix = np.clip((R0 - G0 - 0.030) / 0.095, 0.0, 1.0) * np.clip((R0 - 0.12) / 0.16, 0.0, 1.0) * (1.0 - cyan_m)
mag_dorsal = np.clip(mag_pix * (1.0 + 0.35 * dorsal_3d), 0.0, 1.0)
mag_core = np.clip((mag_dorsal - 0.44) / 0.46, 0.0, 1.0)
mag_halo = blur_f(mag_dorsal, 1.2)
mag_m = np.clip(np.maximum(mag_dorsal, mag_halo * 0.38), 0.0, 1.0) * (1.0 - cyan_m)

# (c) Horn / taupe secondary claws and toe talons
horn_pix = np.clip((R0 - B0 - 0.008) / 0.045, 0.0, 1.0) * np.clip((G0 - B0 - 0.002) / 0.040, 0.0, 1.0) * np.clip((lum0 - 0.08) / 0.14, 0.0, 1.0)
feet_hand_3d = rasterize_tri_mask((tri_pos[:, 1] < 0.14) | ((tri_pos[:, 1] < 0.42) & (np.abs(tri_pos[:, 2]) > 0.18)), dilate=3, blur=1.5)
horn_m = np.clip(horn_pix * (0.30 + 0.70 * feet_hand_3d), 0.0, 1.0) * (1.0 - cyan_m) * (1.0 - mag_m)

# (d) 3D Anatomical balance masks: tame bright head dome, lift shadowed torso/ribcage
dome_3d = rasterize_tri_mask(
    (tri_pos[:, 1] > 0.75) & (tri_pos[:, 0] > 0.02) & (np.abs(tri_pos[:, 2]) < 0.16),
    dilate=5, blur=3.5
)
torso_3d = rasterize_tri_mask(
    (tri_pos[:, 1] > 0.38) & (tri_pos[:, 1] < 0.74) & (tri_pos[:, 0] > -0.22) & (tri_pos[:, 0] < 0.22) & (np.abs(tri_pos[:, 2]) < 0.20),
    dilate=7, blur=5.0
)

# --- 2. MULTI-SCALE CHITIN CAVITY, RIDGE & ORGANIC MICRO-GRAIN ---
lum_s3 = blur_f(lum0, 2.5)
lum_s10 = blur_f(lum0, 9.0)
cavity = np.clip((lum_s3 - lum0) * 5.6, 0.0, 1.0)
macro_cavity = np.clip((lum_s10 - lum0) * 3.0, 0.0, 1.0)
ridge = np.clip((lum0 - lum_s3) * 5.0, 0.0, 1.0)

rng = np.random.default_rng(2026)
n_lo = np.array(Image.fromarray((rng.random((256, 256)) * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC), dtype=np.float32) / 255.0
n_hi = np.array(Image.fromarray((rng.random((1024, 1024)) * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC), dtype=np.float32) / 255.0
grain = (0.50 * n_lo + 0.50 * n_hi - 0.5) * 0.07

# Grounding & upper-head taming + torso/ribcage lift
h_c = np.clip(height_uv, 0.0, 1.0)
vert_grad = 0.74 + 0.24 * np.clip(h_c / 0.45, 0.0, 1.0) - 0.36 * np.clip((h_c - 0.72) / 0.28, 0.0, 1.0)
dome_tame = 1.0 - 0.36 * dome_3d
torso_lift = 1.0 + 0.56 * torso_3d

# --- 3. ALBEDO CALIBRATION ---
ao_mod = (0.54 + 0.48 * baked_ao) * (1.0 - 0.48 * cavity - 0.22 * macro_cavity) * (1.0 + 0.22 * ridge + grain) * vert_grad * dome_tame * torso_lift

# Chitin: deep smoky obsidian-indigo with subtle plum-violet midtone & balanced cool slate ridge highlights
chitin_rgb = np.stack([
    np.clip(R0 * 1.26 * ao_mod + 0.017 * ridge, 0.0, 0.58),
    np.clip(G0 * 1.24 * ao_mod + 0.017 * ridge, 0.0, 0.56),
    np.clip(B0 * 1.18 * ao_mod + 0.020 * ridge, 0.0, 0.59),
], axis=-1)

# Horn / secondary talons: dark olive-bronze horn
horn_luma = np.clip(lum0 * 1.30 + 0.04, 0.09, 0.55) * (0.68 + 0.34 * baked_ao)
horn_rgb = np.stack([
    np.clip(horn_luma * 1.18, 0.0, 0.58),
    np.clip(horn_luma * 1.05, 0.0, 0.52),
    np.clip(horn_luma * 0.74, 0.0, 0.40),
], axis=-1)

# Organic translucent rose-plum / dusty magenta-pink (calibrated to concept [123, 77, 105])
mag_rgb = np.stack([
    np.clip(0.51 + 0.23 * mag_core + 0.09 * dorsal_3d, 0.0, 0.82),
    np.clip(0.18 + 0.16 * mag_core + 0.03 * dorsal_3d, 0.0, 0.44),
    np.clip(0.32 + 0.18 * mag_core + 0.05 * dorsal_3d, 0.0, 0.58),
], axis=-1) * (0.66 + 0.34 * baked_ao[:, :, None])

# Icy cyan-turquoise blade claws (calibrated to concept [92, 163, 171])
cyan_rgb = np.stack([
    np.clip(0.16 + 0.30 * cyan_core, 0.0, 0.58),
    np.clip(0.52 + 0.30 * cyan_core, 0.0, 0.84),
    np.clip(0.54 + 0.28 * cyan_core, 0.0, 0.86),
], axis=-1)

out_alb = chitin_rgb.copy()
out_alb = out_alb * (1.0 - horn_m[:, :, None] * 0.90) + horn_rgb * (horn_m[:, :, None] * 0.90)
out_alb = out_alb * (1.0 - mag_m[:, :, None] * 0.85)  + mag_rgb * (mag_m[:, :, None] * 0.85)
out_alb = out_alb * (1.0 - cyan_m[:, :, None])        + cyan_rgb * cyan_m[:, :, None]

# --- 4. EMISSIVE MAP (controlled icy aqua-cyan blades + soft translucent rose-magenta dorsal/gills) ---
emis = np.zeros((H, W, 3), dtype=np.float32)
emis[:, :, 0] += cyan_m * (0.08 + 0.26 * cyan_core)
emis[:, :, 1] += cyan_m * (0.40 + 0.36 * cyan_core)
emis[:, :, 2] += cyan_m * (0.42 + 0.36 * cyan_core)

mag_em_str = (0.09 + 0.20 * dorsal_3d + 0.08 * head_gill_3d) * mag_m * (0.40 + 0.60 * mag_core)
emis[:, :, 0] += mag_em_str * 0.78
emis[:, :, 1] += mag_em_str * 0.22
emis[:, :, 2] += mag_em_str * 0.44
emis = np.clip(emis, 0.0, 1.0)

# --- 5. ORM MAP (R=AO, G=Roughness, B=Metallic) ---
ao_ch = np.clip(0.40 + 0.60 * baked_ao, 0.32, 1.0)

rough = np.clip(0.40 + 0.22 * cavity - 0.12 * ridge - 0.03 * grain, 0.25, 0.72)
rough = rough * (1.0 - dome_3d * 0.45) + 0.22 * (dome_3d * 0.45)
rough = rough * (1.0 - horn_m) + np.clip(0.46 + 0.14 * cavity, 0.36, 0.66) * horn_m
rough = rough * (1.0 - mag_m)  + 0.36 * mag_m
rough = rough * (1.0 - cyan_m) + 0.20 * cyan_m

metal = np.full((H, W), 0.09, dtype=np.float32) + 0.05 * ridge + 0.04 * dome_3d
metal = metal * (1.0 - horn_m) + 0.02 * horn_m
metal = metal * (1.0 - mag_m)  + 0.02 * mag_m
metal = metal * (1.0 - cyan_m) + 0.04 * cyan_m

orm = np.stack([ao_ch, np.clip(rough, 0.08, 1.0), np.clip(metal, 0.0, 0.25)], axis=-1)

# --- 6. CRISP ORGANIC CHITIN & MUSCLE NORMAL MAP ---
hf = (0.65 * lum0 + 0.25 * baked_ao + 0.10 * (n_hi - 0.5)) * (1.0 - 0.36 * cavity)
gx = np.zeros_like(hf)
gy = np.zeros_like(hf)
gx[:, 1:-1] = (hf[:, 2:] - hf[:, :-2]) * 0.5
gy[1:-1, :] = (hf[2:, :] - hf[:-2, :]) * 0.5
strength = 4.2 * (1.0 - cyan_m * 0.70) * (1.0 - dome_3d * 0.30)
nx = -gx * strength
ny = -gy * strength
nz = np.ones_like(hf)
inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
normal = np.stack([(nx * inv_len) * 0.5 + 0.5, (ny * inv_len) * 0.5 + 0.5, (nz * inv_len) * 0.5 + 0.5], axis=-1)

# --- 7. ENCODE 2K JPEGs (<= 8 MiB GLB) & PACK GLB ---
def encode_jpeg(arr_f32, save_name, quality=88, size=None):
    im = Image.fromarray((np.clip(arr_f32, 0.0, 1.0) * 255.0).round().astype(np.uint8), mode="RGB")
    if size is not None:
        im = im.resize(size, Image.LANCZOS)
    im.save(os.path.join(TEX_OUT, save_name))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, subsampling=0 if quality >= 88 else 2)
    return buf.getvalue()

alb_bytes  = encode_jpeg(out_alb, "albedo.png",   quality=88)
orm_bytes  = encode_jpeg(orm,     "orm.png",      quality=82)
emis_bytes = encode_jpeg(emis,    "emissive.png", quality=88, size=(1024, 1024))
nrm_bytes  = encode_jpeg(normal,  "normal.png",   quality=82)
print(f"Encoded JPEGs: alb={len(alb_bytes)/1048576:.2f}MiB, orm={len(orm_bytes)/1048576:.2f}MiB, emis={len(emis_bytes)/1048576:.2f}MiB, nrm={len(nrm_bytes)/1048576:.2f}MiB")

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
        orig_off = bv.get("byteOffset", 0)
        chunk = bin_data[orig_off:orig_off + bv["byteLength"]]
    nbv["byteLength"] = len(chunk)
    new_bin.extend(chunk)
    new_bvs.append(nbv)

def append_bv(chunk):
    while len(new_bin) % 4 != 0:
        new_bin.append(0)
    off = len(new_bin)
    new_bin.extend(chunk)
    new_bvs.append({"buffer": 0, "byteOffset": off, "byteLength": len(chunk)})
    return len(new_bvs) - 1

emis_bv_idx = append_bv(emis_bytes)
nrm_bv_idx  = append_bv(nrm_bytes)
while len(new_bin) % 4 != 0:
    new_bin.append(0)

gltf["bufferViews"] = new_bvs
gltf["buffers"][0]["byteLength"] = len(new_bin)

gltf["images"] = [
    {"bufferView": alb_bv_orig, "mimeType": "image/jpeg", "name": "xenovir_nyx_albedo"},
    {"bufferView": orm_bv_orig, "mimeType": "image/jpeg", "name": "xenovir_nyx_orm"},
    {"bufferView": emis_bv_idx, "mimeType": "image/jpeg", "name": "xenovir_nyx_emissive"},
    {"bufferView": nrm_bv_idx,  "mimeType": "image/jpeg", "name": "xenovir_nyx_normal"},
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
    "occlusionTexture": {"index": 1, "strength": 0.50},
    "normalTexture": {"index": 3, "scale": 0.80},
    "emissiveTexture": {"index": 2},
    "emissiveFactor": [1.0, 1.0, 1.0],
    "extensions": {
        "KHR_materials_emissive_strength": {"emissiveStrength": 0.90}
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
