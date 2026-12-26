#!/usr/bin/env python3
"""
Reproducible 2K PBR + Emissive surgical upgrade builder for Vanguard Valkyrie (vanguard_valkyrie.glb).
Preserves 100% of the rigged 15-node ValkyrieRig skeleton, vertex skinning, and Idle/Walk/Attack animations.
"""
import io, json, os, struct, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = "/workspace/starsim-all-assets/vanguard_valkyrie"
IN_GLB = f"{ROOT}/ref/vanguard_valkyrie_baseline.glb"
AO_PATH = f"{ROOT}/work/bakes/baked_ao.png"

TAG = sys.argv[1] if len(sys.argv) > 1 else "final"
OUT_GLB = sys.argv[2] if len(sys.argv) > 2 else f"{ROOT}/work/vanguard_valkyrie_{TAG}.glb"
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
orm0 = np.array(extract_image(1).convert("RGB"), dtype=np.float32) / 255.0
H, W = alb0.shape[:2]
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

def rasterize_tri_scalar(tri_vals, blur=3.0):
    img = Image.new("L", (W, H), 128)
    draw = ImageDraw.Draw(img)
    vals_u8 = np.clip(tri_vals * 255.0, 0, 255).astype(np.uint8)
    for t, v in zip(tri_uv, vals_u8):
        draw.polygon([(float(t[0,0]), float(t[0,1])), (float(t[1,0]), float(t[1,1])), (float(t[2,0]), float(t[2,1]))], fill=int(v))
    if blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    return np.array(img, dtype=np.float32) / 255.0

def blur_f(arr, r):
    im = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8), mode="L")
    return np.array(im.filter(ImageFilter.GaussianBlur(r)), dtype=np.float32) / 255.0

# Height map in UV space (0 at feet -> 1 at top of dorsal fins) for natural grounded shading
height_uv = rasterize_tri_scalar(np.clip(tri_pos[:, 1] / 1.75, 0.0, 1.0), blur=5.0)

# --- 1. 3D + COLOR SEGMENTATION MASKS ---
lum0 = 0.299 * alb0[:, :, 0] + 0.587 * alb0[:, :, 1] + 0.114 * alb0[:, :, 2]
warm_pix = np.clip((alb0[:, :, 0] - alb0[:, :, 2] - 0.06) / 0.14, 0.0, 1.0) * np.clip((alb0[:, :, 0] - 0.20) / 0.20, 0.0, 1.0)
blue_pix = np.clip((alb0[:, :, 2] - alb0[:, :, 0] - 0.025) / 0.08, 0.0, 1.0) * np.clip((alb0[:, :, 2] - 0.14) / 0.15, 0.0, 1.0)

# Visor slit: full sleek curved cockpit visor channel (center yellow + flanking dark recessed slit)
visor_center_3d = rasterize_tri_mask(
    (tri_pos[:, 0] > 0.345) & (tri_pos[:, 1] > 1.209) & (tri_pos[:, 1] < 1.233) & (np.abs(tri_pos[:, 2]) < 0.052),
    dilate=1, blur=0.8
)
visor_wings_3d = rasterize_tri_mask(
    (tri_pos[:, 0] > 0.310) & (tri_pos[:, 1] > 1.211) & (tri_pos[:, 1] < 1.236) & (np.abs(tri_pos[:, 2]) < 0.092),
    dilate=1, blur=0.8
)
dark_recess = np.clip((0.36 - lum0) / 0.18, 0.0, 1.0)
visor_m = np.clip(visor_center_3d * np.clip(warm_pix * 2.5 + dark_recess * 0.85, 0.0, 1.0) +
                  visor_wings_3d * dark_recess * 0.85, 0.0, 1.0)
visor_m = blur_f(visor_m, 1.0)
visor_core_m = np.clip(visor_center_3d * np.clip(warm_pix * 2.0 + 0.3, 0.0, 1.0), 0.0, 1.0)

# Weapon housing top-front amber sensor pips (symmetric on both L & R cannons)
pip_3d = rasterize_tri_mask(
    (tri_pos[:, 0] > -0.078) & (tri_pos[:, 0] < -0.052) &
    (tri_pos[:, 1] > 1.518) & (tri_pos[:, 1] < 1.538) &
    (np.abs(tri_pos[:, 2]) > 0.388) & (np.abs(tri_pos[:, 2]) < 0.415),
    dilate=1, blur=0.8
)
pip_m = blur_f(pip_3d, 1.0)

# Cobalt blue tactical markings (dorsal fin tips + shoulder pauldrons)
blue_zone_3d = rasterize_tri_mask(
    ((tri_pos[:, 1] > 1.58) & (tri_pos[:, 0] < -0.15)) |
    ((tri_pos[:, 1] > 1.12) & (tri_pos[:, 1] < 1.42) & (np.abs(tri_pos[:, 2]) > 0.28)),
    dilate=5, blur=2.0
)
blue_m = np.clip(blue_zone_3d * blue_pix, 0.0, 1.0)
blue_m = blur_f(blue_m, 1.2)

# Shoulder cannons & housings
cannon_3d = rasterize_tri_mask(
    (tri_pos[:, 1] > 1.33) & (np.abs(tri_pos[:, 2]) > 0.25),
    dilate=3, blur=1.5
) * (1.0 - pip_m) * (1.0 - blue_m)

# Dorsal fins (ceramic fins above torso, excluding blue tips)
fins_3d = rasterize_tri_mask(
    (tri_pos[:, 1] > 1.44) & (np.abs(tri_pos[:, 2]) <= 0.28) & (tri_pos[:, 0] < 0.0),
    dilate=3, blur=1.5
) * (1.0 - blue_m)

# Ceramic armor vs dark gunmetal mechanical frame
is_light = np.clip((lum0 - 0.26) / 0.14, 0.0, 1.0)
ceramic_m = is_light * (1.0 - visor_m) * (1.0 - pip_m) * (1.0 - blue_m) * (1.0 - cannon_3d * 0.65)
gunmetal_m = (1.0 - is_light) * (1.0 - visor_m) * (1.0 - pip_m) * (1.0 - blue_m) * (1.0 - cannon_3d * 0.50)

# --- 2. MULTI-SCALE PANEL CAVITY & WEATHERING GRIME ---
lum_s3 = blur_f(lum0, 3.0)
lum_s10 = blur_f(lum0, 10.0)
cavity = np.clip((lum_s3 - lum0) * 5.0, 0.0, 1.0)
macro_cavity = np.clip((lum_s10 - lum0) * 3.0, 0.0, 1.0)

rng = np.random.default_rng(42)
n_lo = np.array(Image.fromarray((rng.random((256, 256)) * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC), dtype=np.float32) / 255.0
n_hi = np.array(Image.fromarray((rng.random((1024, 1024)) * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC), dtype=np.float32) / 255.0
grime = (0.55 * n_lo + 0.45 * n_hi - 0.5) * 0.12

# Subtle vertical grounding gradient (0.83 at feet/shins -> 1.02 at cockpit/fins)
vert_grad = 0.73 + 0.28 * np.clip(height_uv, 0.0, 1.0)

# --- 3. ALBEDO CALIBRATION ---
out_alb = alb0.copy()
out_alb[:, :, 0] = np.clip(out_alb[:, :, 0] * 1.008, 0.0, 1.0)
out_alb[:, :, 1] = np.clip(out_alb[:, :, 1] * 1.006, 0.0, 1.0)
out_alb[:, :, 2] = np.clip(out_alb[:, :, 2] * 0.960, 0.0, 1.0)

# Ceramic armor: neutral-warm weathered stone/off-white ceramic with crisp panel-line darkening
cer_factor = (0.85 + 0.16 * baked_ao) * (1.0 - 0.58 * cavity - 0.26 * macro_cavity) * (1.0 + grime) * vert_grad
cer_rgb = np.stack([
    np.clip(out_alb[:, :, 0] * cer_factor * 0.775, 0.0, 0.695),
    np.clip(out_alb[:, :, 1] * cer_factor * 0.780, 0.0, 0.695),
    np.clip(out_alb[:, :, 2] * cer_factor * 0.768, 0.0, 0.680),
], axis=-1)
out_alb = out_alb * (1.0 - ceramic_m[:, :, None]) + cer_rgb * ceramic_m[:, :, None]

# Dorsal fins: subtle lift for upper rim catch
fin_lift = 1.0 + 0.08 * fins_3d * is_light
out_alb = np.clip(out_alb * fin_lift[:, :, None], 0.0, 0.78)

# Gunmetal mechanical frame (joints, vents, pistons, pelvis underside, feet)
gm_luma = np.clip(lum0 * 1.38 + 0.108, 0.16, 0.45) * (0.85 + 0.15 * baked_ao) * (1.0 - 0.38 * cavity) * (0.92 + 0.10 * height_uv)
gm_rgb = np.stack([gm_luma * 1.00, gm_luma * 1.015, gm_luma * 1.005], axis=-1)
out_alb = out_alb * (1.0 - gunmetal_m[:, :, None] * 0.88) + gm_rgb * (gunmetal_m[:, :, None] * 0.88)

# Shoulder cannons & housings: crisp medium-dark gunmetal barrels + weathered housing
can_luma = np.clip(lum0 * 1.46 + 0.142, 0.22, 0.68) * (0.86 + 0.14 * baked_ao) * (1.0 - 0.42 * cavity)
can_rgb = np.stack([can_luma * 0.99, can_luma * 1.01, can_luma * 1.01], axis=-1)
out_alb = out_alb * (1.0 - cannon_3d[:, :, None] * 0.85) + can_rgb * (cannon_3d[:, :, None] * 0.85)

# Cobalt blue tactical markings (dorsal fin tips + shoulder pauldron stripes)
blue_luma = np.clip(lum0 * 1.32 + 0.10, 0.30, 0.88) * (1.0 - 0.30 * cavity) * (0.86 + 0.14 * baked_ao)
cobalt_rgb = np.stack([
    np.clip(0.36 * blue_luma, 0.0, 1.0),
    np.clip(0.51 * blue_luma, 0.0, 1.0),
    np.clip(0.74 * blue_luma, 0.0, 1.0),
], axis=-1)
out_alb = out_alb * (1.0 - blue_m[:, :, None] * 0.88) + cobalt_rgb * (blue_m[:, :, None] * 0.88)

# Cockpit visor: vivid glowing amber-orange slit
visor_rgb = np.stack([
    np.clip(0.98 + 0.02 * visor_core_m, 0.0, 1.0),
    np.clip(0.42 + 0.24 * visor_core_m, 0.0, 1.0),
    np.clip(0.04 + 0.08 * visor_core_m, 0.0, 1.0),
], axis=-1)
out_alb = out_alb * (1.0 - visor_m[:, :, None]) + visor_rgb * visor_m[:, :, None]

# Weapon sensor pips: crisp amber-orange glow
pip_rgb = np.stack([np.full((H,W), 1.0, np.float32), np.full((H,W), 0.52, np.float32), np.full((H,W), 0.08, np.float32)], axis=-1)
out_alb = out_alb * (1.0 - pip_m[:, :, None]) + pip_rgb * pip_m[:, :, None]

# --- 4. EMISSIVE MAP (rich amber-orange visor + cannon sensor pips) ---
emis = np.zeros((H, W, 3), dtype=np.float32)
emis[:, :, 0] = np.clip(visor_m * (0.85 + 0.15 * visor_core_m) + pip_m * 0.95, 0.0, 1.0)
emis[:, :, 1] = np.clip(visor_m * (0.26 + 0.34 * visor_core_m) + pip_m * 0.42, 0.0, 1.0)
emis[:, :, 2] = np.clip(visor_m * (0.02 + 0.05 * visor_core_m) + pip_m * 0.04, 0.0, 1.0)

# --- 5. ORM MAP (R=AO, G=Roughness, B=Metallic) ---
ao_ch = np.clip(0.48 + 0.52 * baked_ao, 0.42, 1.0)

rough = np.full((H, W), 0.58, dtype=np.float32)
rough = rough * (1.0 - ceramic_m) + np.clip(0.62 + 0.16 * cavity - 0.06 * grime, 0.48, 0.80) * ceramic_m
rough = rough * (1.0 - blue_m) + 0.54 * blue_m
rough = rough * (1.0 - gunmetal_m) + np.clip(0.42 + 0.14 * cavity, 0.32, 0.60) * gunmetal_m
rough = rough * (1.0 - cannon_3d) + np.clip(0.36 + 0.16 * cavity, 0.26, 0.56) * cannon_3d
rough = rough * (1.0 - visor_m) + 0.15 * visor_m
rough = rough * (1.0 - pip_m) + 0.15 * pip_m

metal = np.full((H, W), 0.06, dtype=np.float32)
metal = metal * (1.0 - ceramic_m) + 0.05 * ceramic_m
metal = metal * (1.0 - blue_m) + 0.07 * blue_m
metal = metal * (1.0 - gunmetal_m) + 0.36 * gunmetal_m
metal = metal * (1.0 - cannon_3d) + 0.40 * cannon_3d
metal = metal * (1.0 - visor_m) + 0.08 * visor_m
metal = metal * (1.0 - pip_m) + 0.08 * pip_m

orm = np.stack([ao_ch, rough, metal], axis=-1)

# --- 6. PROCEDURAL PANEL-LINE NORMAL MAP ---
hf = (0.65 * lum0 + 0.25 * baked_ao + 0.10 * (n_hi - 0.5)) * (1.0 - 0.40 * cavity)
gx = np.zeros_like(hf)
gy = np.zeros_like(hf)
gx[:, 1:-1] = (hf[:, 2:] - hf[:, :-2]) * 0.5
gy[1:-1, :] = (hf[2:, :] - hf[:-2, :]) * 0.5
strength = 2.9 * (1.0 - visor_m * 0.85)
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
    {"bufferView": alb_bv_orig, "mimeType": "image/jpeg", "name": "valkyrie_albedo"},
    {"bufferView": orm_bv_orig, "mimeType": "image/jpeg", "name": "valkyrie_orm"},
    {"bufferView": emis_bv_idx, "mimeType": "image/jpeg", "name": "valkyrie_emissive"},
    {"bufferView": nrm_bv_idx,  "mimeType": "image/jpeg", "name": "valkyrie_normal"},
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
    "occlusionTexture": {"index": 1, "strength": 0.44},
    "normalTexture": {"index": 3, "scale": 0.58},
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
