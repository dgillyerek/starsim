#!/usr/bin/env python3
"""
Surgical 2048x2048 PBR + Emissive upgrade for StarSim's Axiom Tessera.
Reads ref/axiom_tessera_baseline.glb, preserves 100% of the sculpted mesh,
13-joint rig (axiom_tessera_mesh_Rig), skinning weights, and Idle/Walk/Attack
animations, upgrades 2048x2048 Albedo + ORM (AO/Roughness/Metallic) + Emissive
maps via 3D world-space UV masking, and exports a verified <= 8 MB glTF 2.0 GLB.
"""
import io, json, os, struct, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

BASE_GLB = "/workspace/starsim-all-assets/axiom_tessera/ref/axiom_tessera_baseline.glb"
OUT_GLB  = "/workspace/starsim-all-assets/axiom_tessera/final/axiom_tessera.glb"
TEX_OUT  = "/workspace/starsim-all-assets/axiom_tessera/work/upgraded_tex"

if len(sys.argv) > 1:
    OUT_GLB = sys.argv[1]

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

tex0_pil = extract_image(0).convert("RGB")
tex1_pil = extract_image(1).convert("RGB")
W, H = tex0_pil.size
assert (W, H) == (2048, 2048), f"Unexpected texture size {W}x{H}"

alb0 = np.array(tex0_pil, dtype=np.float32) / 255.0
orm0 = np.array(tex1_pil, dtype=np.float32) / 255.0

prim = gltf["meshes"][0]["primitives"][0]
pos = read_accessor(prim["attributes"]["POSITION"])
uv  = read_accessor(prim["attributes"]["TEXCOORD_0"])
tris = read_accessor(prim["indices"]).reshape(-1, 3)

# Triangle centroids in 3D world space (Y-up: +X forward, +Y up, +Z right/viewer-left)
tri_pos = pos[tris].mean(axis=1)
uv_px = np.stack([uv[:, 0] * (W - 1), uv[:, 1] * (H - 1)], axis=-1)
tri_uv = uv_px[tris]

def rasterize_tri_mask(tri_bool, dilate=3, blur=1.5):
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)
    sel = tri_uv[tri_bool]
    for t in sel:
        draw.polygon([(float(t[0,0]), float(t[0,1])), (float(t[1,0]), float(t[1,1])), (float(t[2,0]), float(t[2,1]))], fill=255)
    if dilate > 0:
        img = img.filter(ImageFilter.MaxFilter(dilate))
    if blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    return np.array(img, dtype=np.float32) / 255.0

tx, ty, tz = tri_pos[:, 0], tri_pos[:, 1], tri_pos[:, 2]

# 1. Chest octahedral crystal core (tighter so bezel stays dark-slate & gold)
dist_chest_core = np.sqrt(((tx - 0.145) / 0.072)**2 + ((ty - 0.955) / 0.082)**2 + ((tz - 0.000) / 0.076)**2)
m_chest_core = rasterize_tri_mask(dist_chest_core < 1.0, dilate=3, blur=1.5)

dist_chest_hot = np.sqrt(((tx - 0.155) / 0.045)**2 + ((ty - 0.955) / 0.045)**2 + ((tz - 0.000) / 0.045)**2)
m_chest_hot = rasterize_tri_mask(dist_chest_hot < 1.0, dilate=3, blur=2.5)

dist_chest_cav = np.sqrt(((tx - 0.115) / 0.095)**2 + ((ty - 0.955) / 0.115)**2 + ((tz - 0.000) / 0.110)**2)
m_chest_cav = rasterize_tri_mask((dist_chest_cav < 1.0) & (tx > 0.055), dilate=3, blur=2.0)

# 2. Energy lance blade & forearm emitter collar
m_lance_blade = rasterize_tri_mask((tx > 0.245) & (tz > 0.365) & (ty < 0.640), dilate=3, blur=1.5)
m_lance_vents = rasterize_tri_mask((tx > 0.14) & (tx < 0.34) & (tz > 0.24) & (tz < 0.44) & (ty > 0.46) & (ty < 0.72), dilate=3, blur=1.5)

# 3. Wing-shield pauldrons (strictly hex core + inner circular thrusters)
m_pauldrons = rasterize_tri_mask((ty > 0.95) & (ty < 1.24) & (np.abs(tz) > 0.21), dilate=3, blur=1.5)

# 4. Dorsal crest circular thruster & brow triangular optic
m_dorsal = rasterize_tri_mask((tx < 0.04) & (tx > -0.16) & (ty > 1.04) & (ty < 1.22) & (np.abs(tz) < 0.095), dilate=3, blur=1.5)
m_brow   = rasterize_tri_mask((tx > 0.07) & (ty > 1.06) & (ty < 1.16) & (np.abs(tz) < 0.055), dilate=3, blur=1.0)

# Pixel-level color features from original albedo
R, G, B = alb0[:, :, 0], alb0[:, :, 1], alb0[:, :, 2]
luma = 0.299 * R + 0.587 * G + 0.114 * B
warmth = R - B
coolness = B - R

# Gold trim mask (warm satin antique brass)
gold_mask = np.clip((warmth - 0.040) / 0.060, 0.0, 1.0) * np.clip((R - 0.22) / 0.18, 0.0, 1.0)
non_gold  = 1.0 - gold_mask

# --- Precision Emissive Masks (preserving facet shading!) ---
# Chest crystal: bright neutral/cool pixels inside chest core, preserving facet modulation
crystal_px  = m_chest_core * non_gold * np.clip((luma - 0.40) / 0.24, 0.0, 1.0)
crystal_fac = np.clip((luma - 0.32) / 0.56, 0.28, 1.0)  # keeps dark/light octahedral facets!
crystal_hot = m_chest_hot * crystal_px * np.clip((luma - 0.62) / 0.24, 0.0, 1.0)

# Chest cavity recess: subtle deep-teal glow around crystal
cavity_px = m_chest_cav * non_gold * (1.0 - crystal_px) * np.clip((coolness - 0.015) / 0.07, 0.0, 1.0) * np.clip((luma - 0.16) / 0.26, 0.0, 1.0)

# Energy lance blade: bright icy-cyan spear preserving ridge facet contrast
blade_px  = m_lance_blade * non_gold * np.clip((luma - 0.36) / 0.24, 0.0, 1.0)
blade_fac = np.clip((luma - 0.30) / 0.58, 0.30, 1.0)
blade_hot = blade_px * np.clip((luma - 0.68) / 0.22, 0.0, 1.0)

# Forearm emitter vents, pauldron hex cores & thrusters, dorsal thruster, brow optic
vents_px    = m_lance_vents * non_gold * (1.0 - blade_px) * np.clip((coolness - 0.030) / 0.065, 0.0, 1.0) * np.clip((luma - 0.32) / 0.24, 0.0, 1.0)
pauldron_px = m_pauldrons   * non_gold * np.clip((coolness - 0.038) / 0.070, 0.0, 1.0) * np.clip((luma - 0.35) / 0.25, 0.0, 1.0)
dorsal_px   = m_dorsal      * non_gold * np.clip((coolness - 0.032) / 0.065, 0.0, 1.0) * np.clip((luma - 0.33) / 0.24, 0.0, 1.0)
brow_px     = m_brow        * non_gold * np.clip((luma - 0.54) / 0.22, 0.0, 1.0) * np.clip((coolness + 0.01) / 0.06, 0.0, 1.0)

total_glow = np.clip(crystal_px + blade_px + 0.80 * vents_px + 0.80 * pauldron_px + 0.75 * dorsal_px + 0.85 * brow_px + 0.45 * cavity_px, 0.0, 1.0)

# --- 1. Upgraded 2048x2048 Albedo ---
# Keep deep charcoal-slate gunmetal (do NOT wash out shadows!), enrich warm satin brass
alb = np.power(np.clip(alb0, 0.0, 1.0), 0.95)
armor_mask = np.clip(1.0 - gold_mask - total_glow, 0.0, 1.0)
# Slightly warm-neutralize charcoal gunmetal & deepen warm antique satin gold
alb[:, :, 0] = alb[:, :, 0] * (1.0 - 0.06 * armor_mask + 0.14 * gold_mask)
alb[:, :, 1] = alb[:, :, 1] * (1.0 - 0.08 * armor_mask + 0.02 * gold_mask)
alb[:, :, 2] = alb[:, :, 2] * (1.0 - 0.14 * armor_mask - 0.22 * gold_mask)

# Tint crystal, blade, cavity, and emitters icy-cyan (modulated by facet shading!)
cyan_deep  = np.array([0.14, 0.56, 0.82], dtype=np.float32)
cyan_core  = np.array([0.34, 0.82, 0.98], dtype=np.float32)
cyan_hot   = np.array([0.82, 0.96, 1.00], dtype=np.float32)
cyan_blade = np.array([0.30, 0.76, 0.96], dtype=np.float32)
cyan_vent  = np.array([0.18, 0.72, 0.94], dtype=np.float32)
cyan_cav   = np.array([0.05, 0.28, 0.44], dtype=np.float32)

def blend_col(base, mask, col, strength=1.0):
    w = (mask * strength)[..., None]
    return base * (1.0 - w) + col[None, None, :] * w

alb = blend_col(alb, cavity_px,   cyan_cav,   0.70)
alb = blend_col(alb, vents_px,    cyan_vent,  0.82)
alb = blend_col(alb, pauldron_px, cyan_vent,  0.82)
alb = blend_col(alb, dorsal_px,   cyan_vent,  0.80)
alb = blend_col(alb, brow_px,     cyan_core,  0.85)
# Facet-modulated blade & crystal albedo
blade_col = cyan_deep[None, None, :] * (1.0 - blade_fac[..., None]) + cyan_blade[None, None, :] * blade_fac[..., None]
alb = alb * (1.0 - (blade_px * 0.88)[..., None]) + blade_col * (blade_px * 0.88)[..., None]
alb = blend_col(alb, blade_hot,   cyan_hot,   0.45)

crys_col = cyan_deep[None, None, :] * (1.0 - crystal_fac[..., None]) + cyan_core[None, None, :] * crystal_fac[..., None]
alb = alb * (1.0 - (crystal_px * 0.90)[..., None]) + crys_col * (crystal_px * 0.90)[..., None]
alb = blend_col(alb, crystal_hot, cyan_hot,   0.52)
alb = np.clip(alb, 0.0, 1.0)

# --- 2. Upgraded 2048x2048 Emissive Map (crisp faceted icy-cyan, never blown-out white) ---
emis = np.zeros((H, W, 3), dtype=np.float32)
emis += (cavity_px[..., None]   * np.array([0.04, 0.28, 0.46], dtype=np.float32)) * 0.28
emis += (vents_px[..., None]    * np.array([0.16, 0.72, 0.96], dtype=np.float32)) * 0.78
emis += (pauldron_px[..., None] * np.array([0.12, 0.64, 0.90], dtype=np.float32)) * 0.62
emis += (dorsal_px[..., None]   * np.array([0.12, 0.62, 0.88], dtype=np.float32)) * 0.58
emis += (brow_px[..., None]     * np.array([0.24, 0.78, 0.96], dtype=np.float32)) * 0.72
emis += ((blade_px * blade_fac)[..., None]    * np.array([0.20, 0.68, 0.92], dtype=np.float32)) * 0.74
emis += (blade_hot[..., None]                 * np.array([0.28, 0.34, 0.36], dtype=np.float32))
emis += ((crystal_px * crystal_fac)[..., None]* np.array([0.24, 0.74, 0.96], dtype=np.float32)) * 0.82
emis += (crystal_hot[..., None]               * np.array([0.36, 0.40, 0.42], dtype=np.float32))
emis = np.clip(emis, 0.0, 1.0)

# --- 3. Upgraded 2048x2048 ORM (R=AO, G=Roughness, B=Metallic) ---
luma_img = Image.fromarray((np.clip(luma, 0, 1) * 255).astype(np.uint8), mode="L")
luma_blur = np.array(luma_img.filter(ImageFilter.GaussianBlur(10)), dtype=np.float32) / 255.0
ao = np.clip(0.82 + 0.48 * (luma - luma_blur) + 0.16 * np.clip(luma / 0.35, 0.0, 1.0), 0.48, 1.0)
ao = np.clip(ao + 0.45 * total_glow, 0.48, 1.0)

orig_r = orm0[:, :, 1]
r_var = (orig_r - orig_r.mean()) * 0.35
# Satin-matte charcoal armor (0.58), satin antique brass (0.36), glossy cyan crystal (0.18)
rough = 0.62 + r_var
rough = rough * (1.0 - gold_mask) + (0.36 + r_var * 0.5) * gold_mask
rough = rough * (1.0 - total_glow) + 0.18 * total_glow
rough = np.clip(rough, 0.12, 0.88)

metal = 0.40 * np.ones((H, W), dtype=np.float32)
metal = metal * (1.0 - gold_mask) + 0.82 * gold_mask
metal = metal * (1.0 - total_glow) + 0.06 * total_glow
metal = np.clip(metal, 0.0, 1.0)

orm = np.stack([ao, rough, metal], axis=-1)

# Encode crisp JPEG Q92/Q90 so final GLB sits comfortably at ~5.5 MiB (<= 8 MB)
def encode_jpeg(arr_f32, save_png_name, quality=92):
    im = Image.fromarray((np.clip(arr_f32, 0.0, 1.0) * 255.0).round().astype(np.uint8), mode="RGB")
    im.save(os.path.join(TEX_OUT, save_png_name))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, subsampling=0)
    return buf.getvalue()

alb_bytes  = encode_jpeg(alb,  "albedo.png",   quality=92)
orm_bytes  = encode_jpeg(orm,  "orm.png",      quality=90)
emis_bytes = encode_jpeg(emis, "emissive.png", quality=90)
print(f"Encoded 2048x2048 JPEG textures: albedo={len(alb_bytes)/1048576:.2f}MiB, orm={len(orm_bytes)/1048576:.2f}MiB, emissive={len(emis_bytes)/1048576:.2f}MiB")

# --- Rebuild Binary GLB preserving 100% of geometry, rig, skins, and animations ---
new_bin = bytearray()
new_bvs = []
old_bvs = gltf["bufferViews"]

for idx, bv in enumerate(old_bvs):
    while len(new_bin) % 4 != 0:
        new_bin.append(0)
    nbv = dict(bv)
    nbv["byteOffset"] = len(new_bin)
    if idx == 6:
        chunk = alb_bytes
    elif idx == 7:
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
emis_bv_idx = len(new_bvs)
new_bvs.append({
    "buffer": 0,
    "byteOffset": len(new_bin),
    "byteLength": len(emis_bytes),
})
new_bin.extend(emis_bytes)
while len(new_bin) % 4 != 0:
    new_bin.append(0)

gltf["bufferViews"] = new_bvs
gltf["buffers"][0]["byteLength"] = len(new_bin)

gltf["images"] = [
    {"bufferView": 6, "mimeType": "image/jpeg", "name": "tessera_albedo"},
    {"bufferView": 7, "mimeType": "image/jpeg", "name": "tessera_orm"},
    {"bufferView": emis_bv_idx, "mimeType": "image/jpeg", "name": "tessera_emissive"},
]
gltf["textures"] = [
    {"sampler": 0, "source": 0},
    {"sampler": 0, "source": 1},
    {"sampler": 0, "source": 2},
]
gltf["materials"][0] = {
    "name": "Material_0",
    "pbrMetallicRoughness": {
        "baseColorTexture": {"index": 0},
        "metallicRoughnessTexture": {"index": 1},
        "metallicFactor": 1.0,
        "roughnessFactor": 1.0,
    },
    "occlusionTexture": {"index": 1, "strength": 1.0},
    "emissiveTexture": {"index": 2},
    "emissiveFactor": [1.0, 1.0, 1.0],
}

json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
while len(json_bytes) % 4 != 0:
    json_bytes += b" "

total_out_len = 12 + 8 + len(json_bytes) + 8 + len(new_bin)
with open(OUT_GLB, "wb") as f:
    f.write(struct.pack("<4sII", b"glTF", 2, total_out_len))
    f.write(struct.pack("<I4s", len(json_bytes), b"JSON"))
    f.write(json_bytes)
    f.write(struct.pack("<I4s", len(new_bin), b"BIN\x00"))
    f.write(new_bin)

sz = os.path.getsize(OUT_GLB)
with open(OUT_GLB, "rb") as f:
    m, v, l = struct.unpack("<4sII", f.read(12))
print(f"WROTE {OUT_GLB}: {sz} bytes ({sz/1048576:.2f} MiB) | header_ok={m==b'glTF' and v==2 and l==sz and sz<=8*1024*1024}")
print("ANIMATIONS:", [a["name"] for a in gltf.get("animations", [])])
print("SKINS:", [(s["name"], len(s["joints"])) for s in gltf.get("skins", [])])
