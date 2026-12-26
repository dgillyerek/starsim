#!/usr/bin/env python3
"""
Reproducible 2K PBR + Emissive surgical upgrade builder for Xenovir Maw (xenovir_maw.glb).
Preserves 100% of the rigged 15-node xenovir_maw_mesh_Rig skeleton, vertex skinning, and Idle/Walk/Attack animations.
Fixes the baseline 0.98-metallic ORM bug, bakes Cycles AO, restores organic smoky violet-obsidian chitin,
crimson-plum striated muscle, weathered bone-ivory claws/spikes/teeth, and vivid neon-magenta bioluminescent vents.
"""
import io, json, os, struct, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = "/workspace/starsim-all-assets/xenovir_maw"
IN_GLB = f"{ROOT}/ref/xenovir_maw_baseline.glb"
AO_PATH = f"{ROOT}/work/bakes/baked_ao.png"

TAG = sys.argv[1] if len(sys.argv) > 1 else "final"
OUT_GLB = sys.argv[2] if len(sys.argv) > 2 else f"{ROOT}/work/xenovir_maw_{TAG}.glb"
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
tri_nrm = nrm[tris].mean(axis=1)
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

height_uv = rasterize_tri_scalar(np.clip(tri_pos[:, 1] / 1.70, 0.0, 1.0), blur=5.0, bg=128)

# --- 1. COLOR & 3D SEGMENTATION MASKS ---
R0, G0, B0 = alb0[:, :, 0], alb0[:, :, 1], alb0[:, :, 2]
lum0 = 0.299 * R0 + 0.587 * G0 + 0.114 * B0

# Existing painted magenta vents (neck gills, eyes, rib slits, dorsal base)
neck_eye_3d = rasterize_tri_mask(
    (tri_pos[:, 1] > 1.16) & (tri_pos[:, 1] < 1.35) & (tri_pos[:, 0] > 0.08) & (np.abs(tri_pos[:, 2]) < 0.24),
    dilate=3, blur=1.2
)
rib_vent_3d = rasterize_tri_mask(
    (tri_pos[:, 1] > 0.78) & (tri_pos[:, 1] < 1.05) & (tri_pos[:, 0] > -0.05) & (np.abs(tri_pos[:, 2]) < 0.28),
    dilate=3, blur=1.2
)
dorsal_base_3d = rasterize_tri_mask(
    (tri_pos[:, 1] > 1.30) & (tri_pos[:, 1] < 1.50) & (tri_pos[:, 0] > -0.15) & (tri_pos[:, 0] < 0.10) & (np.abs(tri_pos[:, 2]) < 0.34),
    dilate=3, blur=1.5
)

# Anatomical 3D vents matching hero concept:
px, py, pz = tri_pos[:, 0], tri_pos[:, 1], np.abs(tri_pos[:, 2])
# (a) Tall vertical magenta cores inside front-facing channels of main dorsal spires
d_front_spire = np.sqrt(((px - (-0.010)) / 0.058)**2 + ((py - 1.480) / 0.115)**2 + ((pz - 0.185) / 0.075)**2)
front_spire_val = np.clip(1.0 - d_front_spire, 0.0, 1.0) * np.clip((tri_nrm[:, 0] + 0.20) / 0.55, 0.0, 1.0)
# (b) Secondary rear dorsal spire glow
d_rear_spire = np.sqrt(((px - (-0.275)) / 0.060)**2 + ((py - 1.385) / 0.072)**2 + ((pz - 0.185) / 0.070)**2)
rear_spire_val = np.clip(1.0 - d_rear_spire, 0.0, 1.0) * np.clip((tri_nrm[:, 0] + 0.22) / 0.55, 0.0, 1.0)
# (c) Left & right shoulder pauldron front-center horizontal almond eye-slits (symmetric |Z|)
d_shoulder = np.sqrt(((px - 0.138) / 0.042)**2 + ((py - 1.202) / 0.015)**2 + ((pz - 0.420) / 0.040)**2)
shoulder_slit_val = np.clip(1.0 - d_shoulder, 0.0, 1.0) * np.clip((tri_nrm[:, 0] * 0.6 + np.abs(tri_nrm[:, 2]) * 0.8 - 0.30) / 0.40, 0.0, 1.0)

dorsal_synth_m = rasterize_tri_scalar(np.clip(np.maximum(front_spire_val * 1.45, rear_spire_val * 1.35), 0.0, 1.0), blur=2.2, bg=0)
shoulder_synth_m = rasterize_tri_scalar(np.clip(shoulder_slit_val * 1.18, 0.0, 1.0), blur=1.2, bg=0)

# Painted magenta detector (neck gills, eyes, ribs, dorsal base)
mag_strict = np.clip((np.minimum(R0, B0) - G0 - 0.055) / 0.11, 0.0, 1.0) * np.clip((B0 - G0 - 0.075) / 0.11, 0.0, 1.0)
mag_painted = np.clip(mag_strict * (neck_eye_3d * 0.88 + rib_vent_3d * 0.82 + dorsal_base_3d * 1.05), 0.0, 1.0)

mag_raw = np.clip(np.maximum(mag_painted, np.maximum(dorsal_synth_m, shoulder_synth_m)), 0.0, 1.0)
mag_core_m = np.clip((mag_raw - 0.42) / 0.48, 0.0, 1.0)
mag_halo = blur_f(mag_raw, 1.2)
mag_m = np.clip(np.maximum(mag_raw, mag_halo * 0.56), 0.0, 1.0)

# Bone / ivory claws, forearm spikes, foot talons, teeth
bone_pix = np.clip((R0 - B0 - 0.002) / 0.032, 0.0, 1.0) * np.clip((G0 - B0 + 0.012) / 0.035, 0.0, 1.0) * np.clip((lum0 - 0.11) / 0.12, 0.0, 1.0)
bone_zone_3d = rasterize_tri_mask(
    (tri_pos[:, 1] < 0.22) |  # foot talons
    ((np.abs(tri_pos[:, 2]) > 0.36) & (tri_pos[:, 1] < 1.12)) |  # forearm spikes & hand claws
    ((tri_pos[:, 0] > 0.24) & (tri_pos[:, 1] > 1.08) & (tri_pos[:, 1] < 1.30) & (np.abs(tri_pos[:, 2]) < 0.16)),  # teeth
    dilate=3, blur=1.5
)
bone_m = np.clip(bone_pix * (0.25 + 0.75 * bone_zone_3d), 0.0, 1.0) * (1.0 - mag_m)

# Crimson-plum striated muscle fibers
muscle_pix = np.clip((R0 - G0 - 0.015) / 0.050, 0.0, 1.0) * np.clip((R0 - B0 + 0.025) / 0.058, 0.0, 1.0) * np.clip((0.36 - lum0) / 0.18, 0.25, 1.0)
muscle_m = np.clip(muscle_pix * (1.0 - bone_m) * (1.0 - mag_m), 0.0, 1.0)

# --- 2. MULTI-SCALE CHITIN CAVITY, RIDGE & ORGANIC MICRO-GRAIN ---
lum_s3 = blur_f(lum0, 2.5)
lum_s10 = blur_f(lum0, 9.0)
cavity = np.clip((lum_s3 - lum0) * 5.8, 0.0, 1.0)
macro_cavity = np.clip((lum_s10 - lum0) * 3.1, 0.0, 1.0)
ridge = np.clip((lum0 - lum_s3) * 5.0, 0.0, 1.0)

rng = np.random.default_rng(1337)
n_lo = np.array(Image.fromarray((rng.random((256, 256)) * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC), dtype=np.float32) / 255.0
n_hi = np.array(Image.fromarray((rng.random((1024, 1024)) * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC), dtype=np.float32) / 255.0
grain = (0.50 * n_lo + 0.50 * n_hi - 0.5) * 0.09

# Grounding gradient: dark grounded feet (0.48), balanced knees/arms (0.98), tamed upper crests/spires (0.78)
h_c = np.clip(height_uv, 0.0, 1.0)
vert_grad = 0.48 + 0.54 * np.clip(h_c / 0.58, 0.0, 1.0) - 0.22 * np.clip((h_c - 0.74) / 0.26, 0.0, 1.0)

# Chest & neck front lift so torso & maw read crisply against dark crevices
chest_3d = rasterize_tri_mask(
    (tri_pos[:, 0] > 0.02) & (tri_pos[:, 1] > 0.72) & (tri_pos[:, 1] < 1.28) & (np.abs(tri_pos[:, 2]) < 0.28),
    dilate=7, blur=6.0
)
chest_lift = 1.0 + 0.24 * chest_3d

# --- 3. ALBEDO CALIBRATION ---
ao_mod = (0.64 + 0.38 * baked_ao) * (1.0 - 0.48 * cavity - 0.20 * macro_cavity) * (1.0 + 0.20 * ridge + grain) * vert_grad * chest_lift

# Chitin: smoky violet-obsidian (balanced B channel matching concept [55.7, 49.6, 61.6])
chitin_rgb = np.stack([
    np.clip(R0 * 1.24 * ao_mod + 0.020 * ridge, 0.0, 0.66),
    np.clip(G0 * 1.18 * ao_mod + 0.018 * ridge, 0.0, 0.62),
    np.clip(B0 * 1.19 * ao_mod + 0.024 * ridge, 0.0, 0.68),
], axis=-1)

# Muscle: rich deep wine-plum / striated crimson-violet
muscle_rgb = np.stack([
    np.clip(R0 * 1.64 * ao_mod + 0.022, 0.0, 0.64),
    np.clip(G0 * 1.10 * ao_mod + 0.008, 0.0, 0.44),
    np.clip(B0 * 1.18 * ao_mod + 0.012, 0.0, 0.52),
], axis=-1)

# Bone / claws / spikes / teeth: weathered warm ivory-ochre horn
bone_luma = np.clip(lum0 * 1.36 + 0.05, 0.10, 0.68) * (0.70 + 0.32 * baked_ao) * (1.0 - 0.34 * cavity) * (0.58 + 0.44 * np.clip(h_c / 0.50, 0.0, 1.0))
bone_rgb = np.stack([
    np.clip(bone_luma * 1.18, 0.0, 0.78),
    np.clip(bone_luma * 1.04, 0.0, 0.70),
    np.clip(bone_luma * 0.76, 0.0, 0.54),
], axis=-1)

# Bioluminescent vents: vivid saturated neon-magenta with bright pink-violet core
mag_rgb = np.stack([
    np.clip(0.92 + 0.08 * mag_core_m, 0.0, 1.0),
    np.clip(0.08 + 0.34 * mag_core_m, 0.0, 1.0),
    np.clip(0.90 + 0.10 * mag_core_m, 0.0, 1.0),
], axis=-1)

out_alb = chitin_rgb.copy()
out_alb = out_alb * (1.0 - muscle_m[:, :, None] * 0.85) + muscle_rgb * (muscle_m[:, :, None] * 0.85)
out_alb = out_alb * (1.0 - bone_m[:, :, None] * 0.92)   + bone_rgb * (bone_m[:, :, None] * 0.92)
out_alb = out_alb * (1.0 - mag_m[:, :, None])           + mag_rgb * mag_m[:, :, None]

# --- 4. EMISSIVE MAP (saturated neon-magenta bioluminescence) ---
emis = np.zeros((H, W, 3), dtype=np.float32)
emis[:, :, 0] = np.clip(mag_m * (0.86 + 0.14 * mag_core_m), 0.0, 1.0)
emis[:, :, 1] = np.clip(mag_m * (0.04 + 0.32 * mag_core_m), 0.0, 1.0)
emis[:, :, 2] = np.clip(mag_m * (0.90 + 0.10 * mag_core_m), 0.0, 1.0)

# --- 5. ORM MAP (R=AO, G=Roughness, B=Metallic) ---
ao_ch = np.clip(0.42 + 0.58 * baked_ao, 0.34, 1.0)

rough = np.clip(0.57 + 0.18 * cavity - 0.10 * ridge - 0.03 * grain, 0.43, 0.78)
rough = rough * (1.0 - muscle_m) + np.clip(0.52 + 0.14 * cavity, 0.40, 0.68) * muscle_m
rough = rough * (1.0 - bone_m)   + np.clip(0.58 + 0.14 * cavity, 0.46, 0.76) * bone_m
rough = rough * (1.0 - mag_m)    + 0.20 * mag_m

metal = np.full((H, W), 0.06, dtype=np.float32) + 0.04 * ridge
metal = metal * (1.0 - muscle_m) + 0.03 * muscle_m
metal = metal * (1.0 - bone_m)   + 0.02 * bone_m
metal = metal * (1.0 - mag_m)    + 0.04 * mag_m

orm = np.stack([ao_ch, np.clip(rough, 0.05, 1.0), np.clip(metal, 0.0, 0.25)], axis=-1)

# --- 6. CRISP ORGANIC CHITIN & MUSCLE NORMAL MAP ---
hf = (0.64 * lum0 + 0.26 * baked_ao + 0.10 * (n_hi - 0.5)) * (1.0 - 0.38 * cavity)
gx = np.zeros_like(hf)
gy = np.zeros_like(hf)
gx[:, 1:-1] = (hf[:, 2:] - hf[:, :-2]) * 0.5
gy[1:-1, :] = (hf[2:, :] - hf[:-2, :]) * 0.5
strength = 4.2 * (1.0 - mag_m * 0.85)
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
    {"bufferView": alb_bv_orig, "mimeType": "image/jpeg", "name": "xenovir_maw_albedo"},
    {"bufferView": orm_bv_orig, "mimeType": "image/jpeg", "name": "xenovir_maw_orm"},
    {"bufferView": emis_bv_idx, "mimeType": "image/jpeg", "name": "xenovir_maw_emissive"},
    {"bufferView": nrm_bv_idx,  "mimeType": "image/jpeg", "name": "xenovir_maw_normal"},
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
    "normalTexture": {"index": 3, "scale": 0.72},
    "emissiveTexture": {"index": 2},
    "emissiveFactor": [1.0, 1.0, 1.0],
    "extensions": {
        "KHR_materials_emissive_strength": {"emissiveStrength": 1.95}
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
