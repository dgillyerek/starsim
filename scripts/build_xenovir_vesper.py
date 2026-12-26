import os, sys, io, json, struct
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

ROOT = "/workspace/starsim-all-assets/xenovir_vesper"
BASE_GLB = f"{ROOT}/ref/baseline.glb"
AO_PATH  = f"{ROOT}/work/bakes/baked_ao.png"
GEO_PATH = f"{ROOT}/work/bakes/uv_geo_512.npz"

VER = sys.argv[1] if len(sys.argv) > 1 else "final"
OUT_GLB = f"{ROOT}/work/xenovir_vesper_{VER}.glb" if VER != "final" else f"{ROOT}/final/xenovir_vesper.glb"
TEX_OUT = f"{ROOT}/work/pbr_{VER}"
os.makedirs(TEX_OUT, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)

def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)

# --- 1. LOAD BASELINE GLB & TEXTURES ---
with open(BASE_GLB, "rb") as f:
    magic, ver, total_len = struct.unpack("<4sII", f.read(12))
    assert magic == b"glTF" and ver == 2
    jlen, jtype = struct.unpack("<I4s", f.read(8))
    gltf = json.loads(f.read(jlen).decode("utf-8"))
    blen, btype = struct.unpack("<I4s", f.read(8))
    bin_data = f.read(blen)

bv0 = gltf["bufferViews"][gltf["images"][0]["bufferView"]]
base_im = Image.open(io.BytesIO(bin_data[bv0.get("byteOffset",0):bv0.get("byteOffset",0)+bv0["byteLength"]])).convert("RGBA")
W, H = 2048, 2048
if base_im.size != (W, H):
    base_im = base_im.resize((W, H), Image.LANCZOS)
base_rgba = np.array(base_im, dtype=np.float32) / 255.0
base_rgb = base_rgba[:, :, :3]
base_a   = base_rgba[:, :, 3]

baked_ao = np.array(Image.open(AO_PATH).convert("L").resize((W, H), Image.LANCZOS), dtype=np.float32) / 255.0

geo = np.load(GEO_PATH)
def up2k(arr2d):
    im = Image.fromarray(arr2d.astype(np.float32), mode="F").resize((W, H), Image.BILINEAR)
    return np.array(im, dtype=np.float32)

px = up2k(geo["pos"][:, :, 0])
py = up2k(geo["pos"][:, :, 1])
pz = up2k(geo["pos"][:, :, 2])
pr = np.sqrt(px * px + pz * pz)
theta = np.arctan2(pz, px)

# --- 2. ANATOMICAL MASKS ---
lum0 = 0.299 * base_rgb[:,:,0] + 0.587 * base_rgb[:,:,1] + 0.114 * base_rgb[:,:,2]
lum_blur = gaussian_filter(lum0, sigma=7.0)
lum_fine = gaussian_filter(lum0, sigma=2.0)
ridge   = np.clip((lum0 - lum_blur) * 5.0 + 0.5, 0.0, 1.0)
edge_hi = np.clip((lum_fine - lum_blur) * 5.8 + 0.45, 0.0, 1.0)
cavity  = np.clip(1.0 - baked_ao, 0.0, 1.0)

# Crown mask: base_a encodes crown (>0.65) vs jellyfish tissue (~0.36-0.42), plus burgundy rim (R > B)
burgundy_m = smoothstep(0.01, 0.09, base_rgb[:,:,0] - base_rgb[:,:,2]) * smoothstep(0.96, 1.06, py)
crown_raw  = np.maximum(smoothstep(0.55, 0.72, base_a) * smoothstep(1.00, 1.08, py), burgundy_m)
crown_m    = np.clip(gaussian_filter(crown_raw, sigma=1.1), 0.0, 1.0)

tissue_m = 1.0 - crown_m
bell_m   = tissue_m * smoothstep(0.79, 0.86, py)
lower_m  = tissue_m * (1.0 - smoothstep(0.79, 0.86, py))
whips_m  = lower_m * smoothstep(0.145, 0.185, pr)
arms_m   = lower_m * (1.0 - smoothstep(0.145, 0.185, pr))

# 3D-consistent organic procedural noise (zero UV seams)
n3d_a = 0.5 + 0.5 * np.sin(px * 38.0 + np.sin(py * 24.0 + pz * 31.0) * 1.8)
rng = np.random.default_rng(42)
n_hi = gaussian_filter(rng.random((H, W), dtype=np.float32), sigma=1.1)

# --- 3. BIOLUMINESCENT VEIN & CORE MASKS (3D-space, seamless) ---
cardinal_4 = np.power(0.5 + 0.5 * np.cos(theta * 4.0), 3.8)
bell_orb = (
    bell_m
    * smoothstep(1.04, 0.95, py)
    * smoothstep(0.84, 0.92, py)
    * np.clip(0.88 * cardinal_4 + 0.45 * np.exp(-((pr / 0.24) ** 2)), 0.0, 1.0)
)
bell_orb_hot = np.power(bell_orb, 2.4)

lobe_arch = 0.5 + 0.5 * np.cos(theta * 8.0)
bell_groove = np.clip(1.0 - baked_ao, 0.0, 1.0) * 0.60 + (1.0 - lobe_arch) * 0.40
bell_cyan_heart = (
    bell_m
    * smoothstep(1.01, 0.88, py)
    * smoothstep(0.80, 0.87, py)
    * (0.24 + 0.52 * lobe_arch)
    * (0.48 + 0.52 * baked_ao)
)

lobe_vein = np.power(0.5 + 0.5 * np.sin(theta * 12.0 + np.sin(py * 16.0) * 0.5), 2.5)
bell_magenta = (
    bell_m
    * smoothstep(0.88, 1.02, py)
    * (0.48 * lobe_vein + 0.32 * cavity + 0.20 * smoothstep(0.96, 1.07, py))
    * (1.0 - 0.68 * bell_orb)
)

warp_c = np.sin(py * 40.0 + theta * 2.0) * 0.036 + np.sin(py * 88.0 - theta * 3.0) * 0.016
vein_c_1 = np.power(np.clip(1.0 - np.abs(np.sin(theta * 3.0 + warp_c * 44.0)), 0.0, 1.0), 4.8)
vein_c_2 = np.power(np.clip(1.0 - np.abs(np.cos(theta * 5.0 - warp_c * 36.0)), 0.0, 1.0), 5.6)
cyan_lightning = (
    tissue_m
    * smoothstep(0.46, 0.62, py)
    * smoothstep(0.93, 0.81, py)
    * np.exp(-((pr / 0.105) ** 2))
    * np.clip(vein_c_1 + 0.70 * vein_c_2, 0.0, 1.0)
)
under_bell_core = (
    tissue_m
    * smoothstep(0.64, 0.82, py)
    * smoothstep(0.93, 0.84, py)
    * np.exp(-((pr / 0.095) ** 2))
)

warp_m = np.cos(py * 31.0 - theta * 3.0) * 0.036 + np.sin(py * 67.0 + theta * 4.0) * 0.015
vein_m_1 = np.power(np.clip(1.0 - np.abs(np.sin(theta * 4.0 + warp_m * 36.0 + 1.0)), 0.0, 1.0), 4.2)
magenta_veins = (
    tissue_m
    * smoothstep(0.48, 0.64, py)
    * smoothstep(0.89, 0.78, py)
    * smoothstep(0.035, 0.075, pr)
    * smoothstep(0.17, 0.105, pr)
    * vein_m_1
)

# --- 4. ALBEDO (2048x2048 sRGB) ---
# A) Armored Chitin Crown: deep sculpted obsidian-plum chitin with crisp silver-slate ridges + dark burgundy rim
crown_val = np.clip((lum0 - 0.10) / 0.40, 0.0, 1.0)
crown_ridge = np.power(np.clip(crown_val * 0.54 + ridge * 0.46, 0.0, 1.0), 1.80)
crown_col = np.zeros((H, W, 3), dtype=np.float32)
crown_col[:,:,0] = 0.018 + 0.125 * crown_ridge + 0.018 * (n_hi - 0.5)
crown_col[:,:,1] = 0.020 + 0.132 * crown_ridge + 0.018 * (n_hi - 0.5)
crown_col[:,:,2] = 0.030 + 0.165 * crown_ridge + 0.018 * (n_hi - 0.5)
burg_col = np.stack([
    np.full((H,W), 0.15, np.float32) + 0.07 * ridge,
    np.full((H,W), 0.055, np.float32) + 0.03 * ridge,
    np.full((H,W), 0.085, np.float32) + 0.05 * ridge,
], axis=-1)
crown_col = crown_col * (1.0 - burgundy_m[:,:,None]) + burg_col * burgundy_m[:,:,None]

# B) Opalescent Translucent Bell
bell_v = np.clip((lum0 - 0.18) / 0.48, 0.0, 1.0)
bell_edge = smoothstep(0.42, 0.84, edge_hi)
bell_depth = np.clip(1.0 - 0.36 * bell_groove, 0.63, 1.0)
bell_col = np.zeros((H, W, 3), dtype=np.float32)
bell_col[:,:,0] = (0.37 + 0.24 * bell_v + 0.20 * bell_edge) * bell_depth
bell_col[:,:,1] = (0.40 + 0.25 * bell_v + 0.21 * bell_edge) * bell_depth
bell_col[:,:,2] = (0.47 + 0.25 * bell_v + 0.21 * bell_edge) * bell_depth
mag_tint = np.array([0.78, 0.36, 0.62], dtype=np.float32)
bell_col = bell_col * (1.0 - 0.45 * bell_magenta[:,:,None]) + mag_tint * (0.45 * bell_magenta[:,:,None])
cyan_tint = np.array([0.30, 0.88, 0.90], dtype=np.float32)
cyan_mix = np.clip(0.68 * bell_orb + 0.25 * bell_cyan_heart, 0.0, 0.84)
bell_col = bell_col * (1.0 - cyan_mix[:,:,None]) + cyan_tint * cyan_mix[:,:,None]

# C) Central Ruffled Oral Arms
arm_v = np.clip((lum0 - 0.20) / 0.46, 0.0, 1.0)
arm_frill = smoothstep(0.44, 0.82, edge_hi)
arm_col = np.zeros((H, W, 3), dtype=np.float32)
arm_col[:,:,0] = 0.27 + 0.19 * arm_v + 0.19 * arm_frill
arm_col[:,:,1] = 0.33 + 0.21 * arm_v + 0.21 * arm_frill
arm_col[:,:,2] = 0.39 + 0.21 * arm_v + 0.21 * arm_frill
pink_fold = np.clip((1.0 - arm_frill) * smoothstep(0.22, 0.72, py) * (0.35 + 0.65 * n3d_a), 0.0, 1.0)
arm_col = arm_col * (1.0 - 0.24 * pink_fold[:,:,None]) + np.array([0.56, 0.35, 0.55], np.float32) * (0.24 * pink_fold[:,:,None])
arm_col = arm_col * (1.0 - 0.85 * cyan_lightning[:,:,None]) + np.array([0.32, 0.97, 0.95], np.float32) * (0.85 * cyan_lightning[:,:,None])
arm_col = arm_col * (1.0 - 0.82 * magenta_veins[:,:,None])  + np.array([0.92, 0.28, 0.70], np.float32) * (0.82 * magenta_veins[:,:,None])

# D) Outer Thin Whip Tendrils
tip_m = whips_m * smoothstep(0.32, 0.04, py)
whip_col = np.zeros((H, W, 3), dtype=np.float32)
whip_col[:,:,0] = 0.38 + 0.20 * arm_v + 0.15 * tip_m
whip_col[:,:,1] = 0.43 + 0.22 * arm_v + 0.18 * tip_m
whip_col[:,:,2] = 0.48 + 0.21 * arm_v + 0.17 * tip_m

out_alb = (
    crown_col * crown_m[:,:,None]
    + bell_col * bell_m[:,:,None]
    + arm_col * arms_m[:,:,None]
    + whip_col * whips_m[:,:,None]
)
out_alb = np.clip(out_alb, 0.012, 0.96)

# --- 5. EMISSIVE MAP ---
emis = np.zeros((H, W, 3), dtype=np.float32)

cyan_glow = np.clip(
    bell_orb * 0.58
    + bell_cyan_heart * 0.16
    + under_bell_core * 0.30
    + cyan_lightning * 1.25,
    0.0, 1.0
)
emis[:,:,0] += cyan_glow * 0.18 + bell_orb_hot * 0.16
emis[:,:,1] += cyan_glow * 0.84 + bell_orb_hot * 0.16
emis[:,:,2] += cyan_glow * 0.86 + bell_orb_hot * 0.16

mag_glow = np.clip(magenta_veins * 0.98 + bell_magenta * 0.20, 0.0, 1.0)
emis[:,:,0] += mag_glow * 0.82
emis[:,:,1] += mag_glow * 0.18
emis[:,:,2] += mag_glow * 0.60

opal_glow = np.clip(
    bell_m * (0.11 + 0.14 * bell_edge) * bell_depth
    + arms_m * (0.10 + 0.13 * arm_frill)
    + whips_m * (0.15 + 0.17 * tip_m),
    0.0, 0.32
)
emis[:,:,0] += opal_glow * 0.60
emis[:,:,1] += opal_glow * 0.66
emis[:,:,2] += opal_glow * 0.72

emis *= (1.0 - crown_m[:,:,None])
emis = np.clip(emis, 0.0, 1.0)

# --- 6. ORM MAP (R=AO, G=Roughness, B=Metallic) ---
ao_ch = (
    crown_m * np.clip(0.10 + 0.90 * baked_ao, 0.10, 1.0)
    + bell_m * np.clip(0.54 + 0.46 * baked_ao, 0.44, 1.0)
    + lower_m * np.clip(0.56 + 0.44 * baked_ao, 0.44, 1.0)
)
rough = (
    crown_m * np.clip(0.60 + 0.18 * cavity - 0.24 * ridge, 0.34, 0.78)
    + bell_m * np.clip(0.16 + 0.08 * cavity - 0.06 * ridge, 0.10, 0.28)
    + lower_m * np.clip(0.25 + 0.10 * cavity - 0.06 * ridge, 0.17, 0.39)
)
metal = crown_m * (0.03 + 0.05 * ridge)

orm = np.stack([np.clip(ao_ch, 0.0, 1.0), np.clip(rough, 0.08, 1.0), np.clip(metal, 0.0, 0.15)], axis=-1)

# --- 7. NORMAL MAP ---
hf = 0.60 * lum0 + 0.28 * baked_ao + 0.12 * (n_hi - 0.5)
gx = np.zeros_like(hf); gy = np.zeros_like(hf)
gx[:, 1:-1] = (hf[:, 2:] - hf[:, :-2]) * 0.5
gy[1:-1, :] = (hf[2:, :] - hf[:-2, :]) * 0.5
strength = crown_m * 5.2 + bell_m * 2.4 + lower_m * 2.4
nx = -gx * strength; ny = -gy * strength; nz = np.ones_like(hf)
inv_len = 1.0 / np.sqrt(nx*nx + ny*ny + nz*nz)
normal = np.stack([(nx*inv_len)*0.5 + 0.5, (ny*inv_len)*0.5 + 0.5, (nz*inv_len)*0.5 + 0.5], axis=-1)

# --- 8. ENCODE 2K JPEGs & PACK GLB ---
def encode_jpeg(arr_f32, save_name, quality=88, size=None):
    im = Image.fromarray((np.clip(arr_f32, 0.0, 1.0) * 255.0).round().astype(np.uint8), mode="RGB")
    if size is not None:
        im = im.resize(size, Image.LANCZOS)
    im.save(os.path.join(TEX_OUT, save_name))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, subsampling=0 if quality >= 88 else 2)
    return buf.getvalue()

alb_bytes  = encode_jpeg(out_alb, "albedo.png",   quality=88)
orm_bytes  = encode_jpeg(orm,     "orm.png",      quality=84)
emis_bytes = encode_jpeg(emis,    "emissive.png", quality=90, size=(1024, 1024))
nrm_bytes  = encode_jpeg(normal,  "normal.png",   quality=84)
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
    {"bufferView": alb_bv_orig, "mimeType": "image/jpeg", "name": "xenovir_vesper_albedo"},
    {"bufferView": orm_bv_orig, "mimeType": "image/jpeg", "name": "xenovir_vesper_orm"},
    {"bufferView": emis_bv_idx, "mimeType": "image/jpeg", "name": "xenovir_vesper_emissive"},
    {"bufferView": nrm_bv_idx,  "mimeType": "image/jpeg", "name": "xenovir_vesper_normal"},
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
    "occlusionTexture": {"index": 1, "strength": 0.65},
    "normalTexture": {"index": 3, "scale": 0.78},
    "emissiveTexture": {"index": 2},
    "emissiveFactor": [1.0, 1.0, 1.0],
    "extensions": {
        "KHR_materials_emissive_strength": {"emissiveStrength": 1.58}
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
