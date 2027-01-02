
import sys, json, numpy as np
from PIL import Image
from scipy import ndimage

unit, render_png, out_npz = sys.argv[1], sys.argv[2], sys.argv[3]
max_px = float(sys.argv[4]) if len(sys.argv) > 4 else 24.0
sigma = float(sys.argv[5]) if len(sys.argv) > 5 else 10.0

W = "/workspace/starsim-99/wrecks"
mask_png = render_png.replace(".png", "_mask.png")
C = np.array(Image.open(f"{W}/{unit}_wreck/concept_mask_v4.png").convert("RGBA").resize((1024, 1024), Image.NEAREST))[:, :, 3] > 32
R = np.array(Image.open(mask_png).convert("RGBA").resize((1024, 1024), Image.NEAREST))[:, :, 3] > 16

H, W_im = C.shape
yy, xx = np.mgrid[0:H, 0:W_im].astype(np.float32)

# 1. Exact inward pull on FP (R & ~C)
fp = R & (~C)
_, idx_c = ndimage.distance_transform_edt(~C, return_indices=True)
dx_fp = np.where(fp, idx_c[1] - xx, 0.0)
dy_fp = np.where(fp, idx_c[0] - yy, 0.0)

# 2. Exact outward push on R's boundary adjacent to FN (C & ~R)
fn = C & (~R)
dist_r, idx_r = ndimage.distance_transform_edt(~R, return_indices=True)
near_fn = fn & (dist_r <= max_px * 1.8)
dx_fn = np.zeros((H, W_im), dtype=np.float32)
dy_fn = np.zeros((H, W_im), dtype=np.float32)
cnt_fn = np.zeros((H, W_im), dtype=np.float32)
if near_fn.any():
    fy, fx = np.where(near_fn)
    ry, rx = idx_r[0][fy, fx], idx_r[1][fy, fx]
    w = 1.0 + 0.12 * dist_r[fy, fx]
    np.add.at(dx_fn, (ry, rx), (fx - rx) * w)
    np.add.at(dy_fn, (ry, rx), (fy - ry) * w)
    np.add.at(cnt_fn, (ry, rx), w)
    hit = cnt_fn > 0
    dx_fn[hit] /= cnt_fn[hit]
    dy_fn[hit] /= cnt_fn[hit]

# Normalized convolution with low damping (0.015) so thin FN boundary pushes stay full-strength yet smooth!
w_fn = (cnt_fn > 0).astype(np.float32) * 3.0
w_tot = fp.astype(np.float32) + w_fn
dx_raw = dx_fp + dx_fn * 3.0
dy_raw = dy_fp + dy_fn * 3.0

w_s = ndimage.gaussian_filter(w_tot, sigma=sigma)
dx_s = ndimage.gaussian_filter(dx_raw, sigma=sigma) / (w_s + 0.015)
dy_s = ndimage.gaussian_filter(dy_raw, sigma=sigma) / (w_s + 0.015)

err_gate = np.clip(ndimage.gaussian_filter((fp | near_fn).astype(np.float32), sigma=sigma) * 3.0, 0.0, 1.0)
dx_s *= err_gate; dy_s *= err_gate

mag = np.sqrt(dx_s * dx_s + dy_s * dy_s)
clamp = np.where(mag > max_px, max_px / (mag + 1e-6), 1.0)
dx_s *= clamp; dy_s *= clamp

np.savez_compressed(out_npz, dx=dx_s.astype(np.float32), dy=dy_s.astype(np.float32))
print(f"FIELD2 {unit}: fp={int(fp.sum())} fn={int(fn.sum())} max_shift={float(np.sqrt(dx_s**2+dy_s**2).max()):.1f}px")
