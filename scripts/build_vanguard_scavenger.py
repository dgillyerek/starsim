#!/usr/bin/env python3
"""
Surgical 2048x2048 PBR + Emissive + Cycles AO + Normal upgrade for StarSim's Vanguard Scavenger (v5 final).
Preserves 100% of the sculpted mesh & coordinate frame (exact renderer.ts harvest anchors).
"""
import io, json, os, struct, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.spatial import cKDTree

ROOT = "/workspace/starsim-all-assets/vanguard_scavenger"
BASE_GLB = f"{ROOT}/ref/vanguard_scavenger_baseline.glb"
AO_PATH  = f"{ROOT}/work/bakes/baked_ao.png"
OUT_GLB  = sys.argv[1] if len(sys.argv) > 1 else f"{ROOT}/final/vanguard_scavenger.glb"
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
nrm  = read_accessor(prim["attributes"]["NORMAL"])
uv   = read_accessor(prim["attributes"]["TEXCOORD_0"])
tris = read_accessor(prim["indices"]).reshape(-1, 3)

tri_pos = pos[tris].mean(axis=1)
tri_nrm = nrm[tris].mean(axis=1)
uv_px = np.stack([uv[:, 0] * (W - 1), uv[:, 1] * (H - 1)], axis=-1)
tri_uv = uv_px[tris]
tri_uv_c = tri_uv.mean(axis=1)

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

def rasterize_tri_values(tri_indices, values, dilate=0, blur=1.5):
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)
    order = np.argsort(values)
    for k in order:
        idx = tri_indices[k]
        v = int(np.clip(values[k] * 255.0, 0, 255))
        if v <= 0:
            continue
        t = tri_uv[idx]
        draw.polygon([(float(t[0,0]), float(t[0,1])), (float(t[1,0]), float(t[1,1])), (float(t[2,0]), float(t[2,1]))], fill=v)
    if dilate >= 3:
        img = img.filter(ImageFilter.MaxFilter(dilate))
    if blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    return np.array(img, dtype=np.float32) / 255.0

def rasterize_barycentric_3d(tri_indices, eval_fn, blur=0.6):
    """Pixel-exact barycentric 3D-to-UV rasterizer for razor-sharp procedural decals/stripes."""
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

tx, ty, tz = tri_pos[:, 0], tri_pos[:, 1], tri_pos[:, 2]
nx, ny, nz = tri_nrm[:, 0], tri_nrm[:, 1], tri_nrm[:, 2]

u_c = np.clip(tri_uv_c[:, 0].round().astype(int), 0, W - 1)
v_c = np.clip(tri_uv_c[:, 1].round().astype(int), 0, H - 1)
t_alb = alb0[v_c, u_c]
t_luma = 0.299 * t_alb[:, 0] + 0.587 * t_alb[:, 1] + 0.114 * t_alb[:, 2]

# --- 3D REGIONAL MASKS ---
# 1. Wheels: rubber tires vs gunmetal rims/hubs
fw_mask = (tx > 0.04) & (tx < 0.50) & (ty < 0.48) & (np.abs(tz) > 0.235)
rw_mask = (tx < -0.34) & (tx > -0.92) & (ty < 0.48) & (np.abs(tz) > 0.235)
r_front = np.sqrt((tx - 0.27)**2 + (ty - 0.238)**2)
r_rear  = np.sqrt((tx + 0.625)**2 + (ty - 0.238)**2)
wheel_all = fw_mask | rw_mask
hub_tris  = (fw_mask & (r_front < 0.128)) | (rw_mask & (r_rear < 0.128))
tire_tris = wheel_all & (~hub_tris)

m_tire = rasterize_tri_mask(tire_tris, dilate=3, blur=1.5)
m_hub  = rasterize_tri_mask(hub_tris, dilate=3, blur=1.5)

# 2. Roof warning beacons (amber dome caps only, warm translucent gradient)
beacon_tris = (tx > -0.045) & (tx < 0.045) & (ty > 0.903) & (np.abs(tz) > 0.155) & (np.abs(tz) < 0.198)
beacon_idx = np.where(beacon_tris)[0]
b_grad = np.clip((ty[beacon_idx] - 0.902) / 0.036, 0.38, 1.0)
m_beacon = rasterize_tri_values(beacon_idx, b_grad, dilate=3, blur=1.2)

# 3. Front cab visor slit (dark recessed brow + luminous amber-orange horizontal slit + subtle warm halo)
visor_recess_tris = (tx > 0.455) & (tx < 0.555) & (ty > 0.650) & (ty < 0.710) & (np.abs(tz) < 0.124) & (t_luma < 0.40)
m_visor_recess = rasterize_tri_mask(visor_recess_tris, dilate=3, blur=1.0)
visor_idx = np.where(visor_recess_tris)[0]
m_visor = rasterize_barycentric_3d(
    visor_idx,
    lambda px, py, pz: np.clip(1.0 - np.abs(py - 0.676) / 0.0185, 0.0, 1.0) ** 0.75 * np.clip((0.118 - np.abs(pz)) / 0.016, 0.0, 1.0),
    blur=1.1
)

# 4. Front fender side marker lights (tiny crisp horizontal amber light on outer vertical fender face)
fender_side_tris = (tx > 0.25) & (tx < 0.37) & (ty > 0.50) & (ty < 0.56) & (np.abs(tz) > 0.30) & (np.abs(nz) > 0.55)
fender_idx = np.where(fender_side_tris)[0]
m_marker = rasterize_barycentric_3d(
    fender_idx,
    lambda px, py, pz: (
        np.clip((px - 0.304) / 0.005, 0.0, 1.0)
        * np.clip((0.338 - px) / 0.005, 0.0, 1.0)
        * np.clip((py - 0.520) / 0.004, 0.0, 1.0)
        * np.clip((0.535 - py) / 0.004, 0.0, 1.0)
    ),
    blur=0.6
)

# 5. Cab side windows (clean dark slate-blue armored glass)
win_tris = (tx > 0.032) & (tx < 0.352) & (ty > 0.652) & (ty < 0.802) & (np.abs(tz) > 0.220) & (t_luma < 0.22)
m_window = rasterize_tri_mask(win_tris, dilate=3, blur=1.2)

# 6. Rollbar tubes on roof
rollbar_tris = (ty > 0.835) & (tx > -0.08) & (tx < 0.36) & (~beacon_tris) & (t_luma < 0.24)
m_rollbar = rasterize_tri_mask(rollbar_tris, dilate=3, blur=1.2)

# 7. Drill head: DARK GUNMETAL AUGER CONE + SHARP PROTRUDING ICE-CYAN CRYSTALLINE TEETH ONLY!
drill_tris = (tx > 0.815) & (ty < 0.385)
m_drill = rasterize_tri_mask(drill_tris, dilate=3, blur=1.5)

drill_cone_tris = (tx > 0.855) & (ty < 0.360)
drill_idx = np.where(drill_cone_tris)[0]
dp = tri_pos[drill_idx]
d_mean = np.array([0.9304, 0.2728, 0.0], dtype=np.float32)
d_axis = np.array([0.4813, -0.8765, 0.0], dtype=np.float32)
d_axis /= np.linalg.norm(d_axis)
rel = dp - d_mean
s_ax = rel @ d_axis
rad = np.linalg.norm(rel - np.outer(s_ax, d_axis), axis=1)

dtree = cKDTree(dp)
_, nn_idx = dtree.query(dp, k=min(24, len(dp)))
local_rad = rad[nn_idx].mean(axis=1)
diff_rad = rad - local_rad
thresh = np.percentile(diff_rad, 72)
tooth_peaks = np.clip((diff_rad - thresh) / max(np.percentile(diff_rad, 96) - thresh, 0.004), 0.0, 1.0)
apex_tip = np.clip((s_ax - 0.068) / 0.028, 0.0, 1.0)
drill_tooth_vals = np.clip(np.maximum(tooth_peaks, apex_tip), 0.0, 1.0)
drill_tooth_vals *= np.clip((s_ax + 0.052) / 0.024, 0.0, 1.0)
drill_tooth_vals = np.power(drill_tooth_vals, 1.15)
m_drill_teeth = rasterize_tri_values(drill_idx, drill_tooth_vals, dilate=0, blur=0.9)

# 8. Dump bed top rail: PIXEL-EXACT DIAGONAL '/' OCHRE-YELLOW HAZARD STRIPES + REAR COBALT STRIPES!
rail_side_tris = (tx < -0.14) & (tx > -0.96) & (ty > 0.700) & (ty < 0.815) & (np.abs(tz) > 0.305) & (np.abs(nz) > 0.45)
rail_idx = np.where(rail_side_tris)[0]

def eval_hazard_yellow(px, py, pz):
    # Forward-up '/' diagonal stripes matching concept exactly (constant px - py*0.95)
    phase = (px - py * 0.95) / 0.052
    wave = np.sin(2.0 * np.pi * phase)
    stripe = np.clip((wave - 0.02) / 0.16, 0.0, 1.0)
    in_y = np.clip((py - 0.734) / 0.006, 0.0, 1.0) * np.clip((0.778 - py) / 0.006, 0.0, 1.0)
    in_x = np.clip((px + 0.825) / 0.010, 0.0, 1.0) * np.clip((-0.220 - px) / 0.010, 0.0, 1.0)
    return stripe * in_y * in_x

def eval_rear_cobalt(px, py, pz):
    phase = (px - py * 0.95) / 0.052
    wave = np.sin(2.0 * np.pi * phase)
    stripe = np.clip((wave - 0.02) / 0.16, 0.0, 1.0)
    in_y = np.clip((py - 0.734) / 0.006, 0.0, 1.0) * np.clip((0.778 - py) / 0.006, 0.0, 1.0)
    in_x = np.clip((px + 0.925) / 0.010, 0.0, 1.0) * np.clip((-0.828 - px) / 0.010, 0.0, 1.0)
    return stripe * in_y * in_x

m_hazard_yellow = rasterize_barycentric_3d(rail_idx, eval_hazard_yellow, blur=0.5)
m_rear_cobalt   = rasterize_barycentric_3d(rail_idx, eval_rear_cobalt, blur=0.5)

# Subtle slim diagonal cobalt accent stripe on lower cab door/cheek
cab_side_tris = (tx > 0.06) & (tx < 0.44) & (ty > 0.56) & (ty < 0.71) & (np.abs(tz) > 0.225) & (np.abs(nz) > 0.45)
cab_idx = np.where(cab_side_tris)[0]
def eval_cab_cobalt(px, py, pz):
    y_line = 0.648 - (px - 0.16) * 0.24
    band = np.clip((0.011 - np.abs(py - y_line)) / 0.004, 0.0, 1.0)
    in_x = np.clip((px - 0.16) / 0.015, 0.0, 1.0) * np.clip((0.38 - px) / 0.015, 0.0, 1.0)
    return band * in_x * 0.68

# Middle dump-bed vertical cobalt stencil
bed_rib_tris = (tx > -0.46) & (tx < -0.34) & (ty > 0.54) & (ty < 0.71) & (np.abs(tz) > 0.285) & (np.abs(nz) > 0.45)
bed_idx = np.where(bed_rib_tris)[0]
def eval_bed_cobalt(px, py, pz):
    band = np.clip((0.018 - np.abs(px + 0.402)) / 0.005, 0.0, 1.0)
    in_y = np.clip((py - 0.57) / 0.015, 0.0, 1.0) * np.clip((0.68 - py) / 0.015, 0.0, 1.0)
    return band * in_y * 0.64

m_cobalt_3d = np.clip(
    m_rear_cobalt
    + rasterize_barycentric_3d(cab_idx, eval_cab_cobalt, blur=0.7)
    + rasterize_barycentric_3d(bed_idx, eval_bed_cobalt, blur=0.7),
    0.0, 1.0
)

# 9. Chassis / undercarriage / suspension / fuel tank
chassis_tris = (ty < 0.49) & (~wheel_all) & (~drill_tris)
m_chassis = rasterize_tri_mask(chassis_tris, dilate=3, blur=1.5)

# 10. Cab body ceramic area (for clean low-frequency dark smudge removal)
cab_body_tris = (tx > -0.05) & (tx < 0.62) & (ty > 0.49) & (ty < 0.89) & (~win_tris) & (~visor_recess_tris) & (~rollbar_tris) & (~beacon_tris)
m_cab_body = rasterize_tri_mask(cab_body_tris, dilate=3, blur=1.5)

# --- PIXEL-SPACE CLASSIFICATION ---
R, G, B = alb0[:, :, 0], alb0[:, :, 1], alb0[:, :, 2]
luma = 0.299 * R + 0.587 * G + 0.114 * B

luma_blur4 = np.array(Image.fromarray((np.clip(luma, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(4)), dtype=np.float32) / 255.0
seam_detail = luma - luma_blur4

luma_blur24 = np.array(Image.fromarray((np.clip(luma, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(24)), dtype=np.float32) / 255.0
cab_smudge_fix = m_cab_body * np.clip((0.39 - luma_blur24) / 0.26, 0.0, 1.0) * np.clip((luma - 0.095) / 0.085, 0.0, 1.0)

cobalt_mask = np.clip(m_cobalt_3d, 0.0, 1.0) * (1.0 - m_drill) * (1.0 - m_window) * (1.0 - m_tire) * (1.0 - m_hazard_yellow)
m_special = np.clip(m_tire + m_hub + m_window + m_beacon + m_visor_recess + m_marker + m_drill + m_rollbar, 0.0, 1.0)

luma_clean = np.clip(luma + cab_smudge_fix * 0.26, 0.0, 1.0)
ceramic_mask = np.clip((luma_clean - 0.165) / 0.13, 0.0, 1.0) * (1.0 - m_special) * (1.0 - m_chassis * 0.88) * (1.0 - m_hazard_yellow) * (1.0 - cobalt_mask)
gunmetal_mask = np.clip(1.0 - ceramic_mask - m_tire - m_hub - m_window - m_beacon - m_visor_recess - m_marker - m_drill - m_hazard_yellow - cobalt_mask, 0.0, 1.0)

# --- 1. UPGRADED 2048x2048 ALBEDO (calibrated to concept RGB [91.0, 89.7, 83.8]) ---
alb = np.power(np.clip(alb0, 0.0, 1.0), 0.75)
alb = np.clip(alb + (cab_smudge_fix * 0.23)[:, :, None], 0.0, 1.0)

# Warm dusty weathered bone-ceramic armor (balanced neutral-warm blue channel!)
cer_col = np.stack([
    np.clip(alb[:, :, 0] * 0.99 + 0.048, 0.27, 0.80),
    np.clip(alb[:, :, 1] * 0.98 + 0.045, 0.26, 0.79),
    np.clip(alb[:, :, 2] * 0.920 + 0.033, 0.23, 0.74),
], axis=2)

# Warm olive-taupe weathered gunmetal (chassis, fuel tank, suspension, rollbar, grilles)
gun_col = np.stack([
    np.clip(alb[:, :, 0] * 0.84 + 0.088, 0.10, 0.45),
    np.clip(alb[:, :, 1] * 0.835 + 0.086, 0.10, 0.44),
    np.clip(alb[:, :, 2] * 0.795 + 0.078, 0.092, 0.41),
], axis=2)

# Matte dusty charcoal-olive rubber tires
tire_l = np.power(np.clip(luma, 0.0, 1.0), 0.66)
tire_col = np.stack([
    np.clip(tire_l * 0.54 + 0.082, 0.078, 0.33),
    np.clip(tire_l * 0.535 + 0.080, 0.078, 0.325),
    np.clip(tire_l * 0.505 + 0.072, 0.072, 0.30),
], axis=2)

# Weathered warm gunmetal wheel hubs/rims
hub_col = np.stack([
    np.clip(alb[:, :, 0] * 0.82 + 0.105, 0.12, 0.44),
    np.clip(alb[:, :, 1] * 0.815 + 0.103, 0.12, 0.435),
    np.clip(alb[:, :, 2] * 0.775 + 0.094, 0.11, 0.405),
], axis=2)

# Clean dark slate-blue armored cab window
win_col = np.stack([
    np.full((H, W), 0.105, dtype=np.float32) + luma * 0.04,
    np.full((H, W), 0.135, dtype=np.float32) + luma * 0.05,
    np.full((H, W), 0.170, dtype=np.float32) + luma * 0.06,
], axis=2)

# Weathered ochre-yellow hazard stripes
grime_mod = np.clip(0.78 + luma * 0.40, 0.66, 1.05)
haz_col = np.stack([
    np.clip(0.70 * grime_mod, 0.44, 0.76),
    np.clip(0.54 * grime_mod, 0.34, 0.60),
    np.clip(0.19 * grime_mod, 0.11, 0.25),
], axis=2)

# Weathered muted Vanguard slate-cobalt stripes
cob_col = np.stack([
    np.clip(0.28 * grime_mod, 0.18, 0.36),
    np.clip(0.36 * grime_mod, 0.24, 0.46),
    np.clip(0.45 * grime_mod, 0.30, 0.55),
], axis=2)

# Drill head: dark gunmetal steel flutes + bright icy-cyan crystalline teeth
drill_metal = np.stack([
    np.clip(alb[:, :, 0] * 0.54 + 0.055, 0.065, 0.23),
    np.clip(alb[:, :, 1] * 0.58 + 0.062, 0.072, 0.25),
    np.clip(alb[:, :, 2] * 0.66 + 0.072, 0.085, 0.29),
], axis=2)
drill_cyan = np.stack([
    np.full((H, W), 0.56, dtype=np.float32),
    np.full((H, W), 0.90, dtype=np.float32),
    np.full((H, W), 1.00, dtype=np.float32),
], axis=2)
drill_col = drill_metal * (1.0 - m_drill_teeth[:, :, None]) + drill_cyan * m_drill_teeth[:, :, None]

# Visor recess: dark charcoal brow with hot glowing amber-orange slit inside
visor_bezel = np.stack([
    np.full((H, W), 0.045, dtype=np.float32),
    np.full((H, W), 0.040, dtype=np.float32),
    np.full((H, W), 0.036, dtype=np.float32),
], axis=2)
amber_hot = np.stack([
    np.full((H, W), 1.00, dtype=np.float32),
    np.full((H, W), 0.58, dtype=np.float32),
    np.full((H, W), 0.08, dtype=np.float32),
], axis=2)
visor_col = visor_bezel * (1.0 - m_visor[:, :, None]) + amber_hot * m_visor[:, :, None]

# Beacon amber dome
beacon_col = np.stack([
    np.full((H, W), 1.00, dtype=np.float32),
    np.full((H, W), 0.52, dtype=np.float32),
    np.full((H, W), 0.06, dtype=np.float32),
], axis=2)

# Composite albedo
w_sum = (ceramic_mask + gunmetal_mask + m_tire + m_hub + m_window + m_hazard_yellow + cobalt_mask + m_drill + m_beacon + m_visor_recess + m_marker) + 1e-6
alb_out = (
    cer_col * ceramic_mask[:, :, None]
    + gun_col * gunmetal_mask[:, :, None]
    + tire_col * m_tire[:, :, None]
    + hub_col * m_hub[:, :, None]
    + win_col * m_window[:, :, None]
    + haz_col * m_hazard_yellow[:, :, None]
    + cob_col * cobalt_mask[:, :, None]
    + drill_col * m_drill[:, :, None]
    + beacon_col * m_beacon[:, :, None]
    + visor_col * m_visor_recess[:, :, None]
    + amber_hot * m_marker[:, :, None]
) / w_sum[:, :, None]

# Crisp panel-seam & tire-tread micro-contrast + subtle warm crevice grime from Cycles AO
ao_soft = np.clip(0.44 + 0.56 * baked_ao, 0.40, 1.0)
alb_out = np.clip(alb_out + seam_detail[:, :, None] * 0.28, 0.025, 0.98)
non_emis = np.clip(1.0 - m_beacon - m_visor - m_marker - m_drill_teeth, 0.0, 1.0)
grime = (1.0 - ao_soft) * non_emis
alb_out[:, :, 0] *= (1.0 - grime * 0.23)
alb_out[:, :, 1] *= (1.0 - grime * 0.25)
alb_out[:, :, 2] *= (1.0 - grime * 0.29)
alb_out = np.clip(alb_out, 0.025, 0.98)

# --- 2. UPGRADED 2048x2048 ORM (R=Cycles AO, G=Roughness, B=Metallic) ---
ao_ch = np.clip(0.30 + 0.70 * baked_ao, 0.26, 1.0)

rough_ch = (
    0.67 * ceramic_mask
    + 0.52 * gunmetal_mask
    + 0.90 * m_tire
    + 0.48 * m_hub
    + 0.15 * m_window
    + 0.66 * m_hazard_yellow
    + 0.64 * cobalt_mask
    + (0.36 * (1.0 - m_drill_teeth) + 0.16 * m_drill_teeth) * m_drill
    + 0.18 * (m_beacon + m_visor_recess + m_marker)
) / w_sum
rough_ch = np.clip(rough_ch + (orm0[:, :, 1] - 0.60) * 0.14, 0.12, 0.95)

metal_ch = (
    0.04 * ceramic_mask
    + 0.46 * gunmetal_mask
    + 0.02 * m_tire
    + 0.48 * m_hub
    + 0.10 * m_window
    + 0.04 * m_hazard_yellow
    + 0.06 * cobalt_mask
    + (0.72 * (1.0 - m_drill_teeth) + 0.10 * m_drill_teeth) * m_drill
    + 0.04 * (m_beacon + m_visor_recess + m_marker)
) / w_sum
metal_ch = np.clip(metal_ch, 0.0, 0.85)

orm_out = np.stack([ao_ch, rough_ch, metal_ch], axis=2)

# --- 3. UPGRADED 2048x2048 EMISSIVE ---
emis_out = np.zeros((H, W, 3), dtype=np.float32)
# Visor slit: hot luminous amber-orange glow
emis_out[:, :, 0] += m_visor * 1.00
emis_out[:, :, 1] += m_visor * 0.52
emis_out[:, :, 2] += m_visor * 0.04
# Roof beacons: warm glowing amber-orange dome
emis_out[:, :, 0] += m_beacon * 0.98
emis_out[:, :, 1] += m_beacon * 0.46
emis_out[:, :, 2] += m_beacon * 0.04
# Front fender tiny marker lights
emis_out[:, :, 0] += m_marker * 0.94
emis_out[:, :, 1] += m_marker * 0.62
emis_out[:, :, 2] += m_marker * 0.16
# Drill bit sharp ice-cyan crystalline teeth
emis_out[:, :, 0] += m_drill_teeth * 0.36
emis_out[:, :, 1] += m_drill_teeth * 0.86
emis_out[:, :, 2] += m_drill_teeth * 1.00
emis_out = np.clip(emis_out, 0.0, 1.0)

# --- 4. MICRO-DETAIL NORMAL MAP ---
h_field = np.clip(luma * 0.62 + baked_ao * 0.38, 0.0, 1.0)
h_blur = np.array(Image.fromarray((h_field * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.9)), dtype=np.float32) / 255.0
gx = np.zeros_like(h_blur)
gy = np.zeros_like(h_blur)
gx[:, 1:-1] = (h_blur[:, 2:] - h_blur[:, :-2]) * 2.1
gy[1:-1, :] = (h_blur[2:, :] - h_blur[:-2, :]) * 2.1
nz_n = np.ones_like(h_blur)
n_len = np.sqrt(gx*gx + gy*gy + nz_n*nz_n) + 1e-8
nrm_out = np.stack([(-gx/n_len)*0.5 + 0.5, (-gy/n_len)*0.5 + 0.5, (nz_n/n_len)*0.5 + 0.5], axis=2)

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

def append_image_bv(data):
    while len(new_bin) % 4 != 0:
        new_bin.append(0)
    off = len(new_bin)
    new_bin.extend(data)
    bv_idx = len(new_bvs)
    new_bvs.append({"buffer": 0, "byteOffset": off, "byteLength": len(data)})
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
    {"name": "scavenger_albedo",   "mimeType": "image/jpeg", "bufferView": bv_alb},
    {"name": "scavenger_orm",      "mimeType": "image/jpeg", "bufferView": bv_orm},
    {"name": "scavenger_normal",   "mimeType": "image/jpeg", "bufferView": bv_nrm},
    {"name": "scavenger_emissive", "mimeType": "image/jpeg", "bufferView": bv_emis},
]
gltf["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}]
gltf["textures"] = [
    {"sampler": 0, "source": 0},
    {"sampler": 0, "source": 1},
    {"sampler": 0, "source": 2},
    {"sampler": 0, "source": 3},
]
gltf["materials"] = [{
    "name": "VanguardScavengerPBR",
    "pbrMetallicRoughness": {
        "baseColorTexture": {"index": 0},
        "metallicRoughnessTexture": {"index": 1},
        "metallicFactor": 1.0,
        "roughnessFactor": 1.0,
    },
    "occlusionTexture": {"index": 1, "strength": 0.82},
    "normalTexture": {"index": 2, "scale": 0.62},
    "emissiveTexture": {"index": 3},
    "emissiveFactor": [1.0, 1.0, 1.0],
}]

json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
while len(json_bytes) % 4 != 0:
    json_bytes += b" "

total_size = 12 + 8 + len(json_bytes) + 8 + len(new_bin)
with open(OUT_GLB, "wb") as f:
    f.write(struct.pack("<4sII", b"glTF", 2, total_size))
    f.write(struct.pack("<I4s", len(json_bytes), b"JSON"))
    f.write(json_bytes)
    f.write(struct.pack("<I4s", len(new_bin), b"BIN\x00"))
    f.write(new_bin)

print(f"WROTE {OUT_GLB}: {total_size} bytes ({total_size/1048576:.2f} MiB)")
print(f"  tex bytes: alb={len(alb_bytes)//1024}KB orm={len(orm_bytes)//1024}KB nrm={len(nrm_bytes)//1024}KB emis={len(emis_bytes)//1024}KB")
