#!/workspace/starsim-99/.venv/bin/python
"""SDF-guided 2D silhouette displacement field (adapted from wrecks/make_sdf_field_r13.py) against honest rembg mask."""
import sys, numpy as np
from PIL import Image
from scipy import ndimage
sys.path.insert(0, "/workspace/starsim-99/vanguard_drop/round3")
import eval_armory as ev

render_mask_1024, out_npz = sys.argv[1], sys.argv[2]
max_px = float(sys.argv[3]) if len(sys.argv) > 3 else 28.0
sigma  = float(sys.argv[4]) if len(sys.argv) > 4 else 11.0

W = "/workspace/starsim-99/vanguard_drop/round6"
plate = Image.open(ev.PLATE_ARMORY).convert("RGB")
c_mask_full = np.array(Image.open(f"{W}/audit/concept_rembg.png").convert("RGBA"))[:, :, 3] > 128
_, C = ev.crop_to_mask(plate, c_mask_full, out_size=1024)

rm_raw = np.array(Image.open(render_mask_1024).convert("RGBA"))[:, :, 3] > 20
r_dummy = Image.new("RGB", (rm_raw.shape[1], rm_raw.shape[0]), (36, 40, 46))
_, R = ev.crop_to_mask(r_dummy, rm_raw, out_size=1024)

# Also compute exact crop transform from raw render1024 -> cropped 1024 so sculpt_armory_r6.py projects identically!
ys, xs = np.where(rm_raw)
x0, x1 = int(xs.min()), int(xs.max()) + 1
y0, y1 = int(ys.min()), int(ys.max()) + 1
bw, bh = x1 - x0, y1 - y0
pad = int(round(max(bw, bh) * 0.06))
side = max(bw, bh) + 2 * pad
cx_b, cy_b = (x0 + x1) * 0.5, (y0 + y1) * 0.5
sx0 = cx_b - side * 0.5
sy0 = cy_b - side * 0.5
scale_crop_to_raw = side / 1024.0

# Stairwell exclusion in 1024x1024 cropped space (2x of 512x512 [310..460, 330..450])
H, W_im = C.shape
yy, xx = np.mgrid[0:H, 0:W_im].astype(np.float32)
stair_box = (xx >= 620) & (xx <= 920) & (yy >= 660) & (yy <= 900)
stair_excl = stair_box & C & (~R)
C_eff = C & (~stair_excl)

# 1. Exact inward pull on FP (R & ~C_eff)
fp = R & (~C_eff)
_, idx_c = ndimage.distance_transform_edt(~C_eff, return_indices=True)
dx_fp = np.where(fp, idx_c[1] - xx, 0.0)
dy_fp = np.where(fp, idx_c[0] - yy, 0.0)

# 2. Exact outward push on R's boundary adjacent to FN (C_eff & ~R)
fn = C_eff & (~R)
dist_r, idx_r = ndimage.distance_transform_edt(~R, return_indices=True)
near_fn = fn & (dist_r <= max_px * 2.0)
dx_fn = np.zeros((H, W_im), dtype=np.float32)
dy_fn = np.zeros((H, W_im), dtype=np.float32)
cnt_fn = np.zeros((H, W_im), dtype=np.float32)
if near_fn.any():
    fy, fx = np.where(near_fn)
    ry, rx = idx_r[0][fy, fx], idx_r[1][fy, fx]
    w = 1.0 + 0.14 * dist_r[fy, fx]
    np.add.at(dx_fn, (ry, rx), (fx - rx) * w)
    np.add.at(dy_fn, (ry, rx), (fy - ry) * w)
    np.add.at(cnt_fn, (ry, rx), w)
    hit = cnt_fn > 0
    dx_fn[hit] /= cnt_fn[hit]
    dy_fn[hit] /= cnt_fn[hit]

# Normalized convolution (exact wrecks r13 formulation)
w_fn = (cnt_fn > 0).astype(np.float32) * 5.5
w_tot = fp.astype(np.float32) + w_fn
dx_raw = dx_fp + dx_fn * 5.5
dy_raw = dy_fp + dy_fn * 5.5

w_s = ndimage.gaussian_filter(w_tot, sigma=sigma)
dx_s = ndimage.gaussian_filter(dx_raw, sigma=sigma) / (w_s + 0.015)
dy_s = ndimage.gaussian_filter(dy_raw, sigma=sigma) / (w_s + 0.015)

err_gate = np.clip(ndimage.gaussian_filter((fp | near_fn).astype(np.float32), sigma=sigma) * 3.0, 0.0, 1.0)
dx_s *= err_gate; dy_s *= err_gate

# Zero out displacement near the stairwell opening so stairwell geometry never shifts
stair_protect = ndimage.gaussian_filter(stair_box.astype(np.float32), sigma=10.0)
keep_w = np.clip(1.0 - stair_protect * 1.4, 0.0, 1.0)
dx_s *= keep_w; dy_s *= keep_w

mag = np.sqrt(dx_s * dx_s + dy_s * dy_s)
clamp = np.where(mag > max_px, max_px / (mag + 1e-6), 1.0)
dx_s *= clamp; dy_s *= clamp

np.savez_compressed(
    out_npz,
    dx=dx_s.astype(np.float32),
    dy=dy_s.astype(np.float32),
    sx0=np.float32(sx0),
    sy0=np.float32(sy0),
    side=np.float32(side),
    scale_crop_to_raw=np.float32(scale_crop_to_raw),
    rm_w=np.int32(rm_raw.shape[1]),
    rm_h=np.int32(rm_raw.shape[0]),
)
print(f"SDF_FIELD: fp={int(fp.sum())} fn={int(fn.sum())} max_shift={float(np.sqrt(dx_s**2+dy_s**2).max()):.1f}px scale={scale_crop_to_raw:.3f}")
