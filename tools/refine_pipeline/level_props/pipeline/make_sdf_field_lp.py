#!/usr/bin/env python3
import sys, json, numpy as np
from PIL import Image
from scipy import ndimage

prop, render_png, out_npz = sys.argv[1], sys.argv[2], sys.argv[3]
max_px = float(sys.argv[4]) if len(sys.argv) > 4 else 14.0
sigma = float(sys.argv[5]) if len(sys.argv) > 5 else 8.0

BP = "/workspace/starsim-99/level_props/round_r1"
with open(f"{BP}/locked_cameras_r1.json") as f:
    meta = json.load(f)[prop]

mask_png = render_png.replace(".png", "_mask.png")
C = np.array(Image.open(meta["concept_mask"]).convert("RGBA").resize((1024, 1024), Image.NEAREST))[:, :, 3] > 32
R = np.array(Image.open(mask_png).convert("RGBA").resize((1024, 1024), Image.NEAREST))[:, :, 3] > 16

H, W_im = C.shape
yy, xx = np.mgrid[0:H, 0:W_im].astype(np.float32)

fp = R & (~C)
_, idx_c = ndimage.distance_transform_edt(~C, return_indices=True)
dx_fp = np.where(fp, idx_c[1] - xx, 0.0)
dy_fp = np.where(fp, idx_c[0] - yy, 0.0)

fn = C & (~R)
dist_r, idx_r = ndimage.distance_transform_edt(~R, return_indices=True)
near_fn = fn & (dist_r <= max_px * 1.9)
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

dx = dx_fp + dx_fn
dy = dy_fp + dy_fn
valid = (fp | (cnt_fn > 0)).astype(np.float32)
dist_in = ndimage.distance_transform_edt(R & C)
anchor = (dist_in > max_px * 0.9).astype(np.float32) * 0.30
w_all = valid + anchor
sx = ndimage.gaussian_filter(dx * valid, sigma=sigma) / (ndimage.gaussian_filter(w_all, sigma=sigma) + 1e-6)
sy = ndimage.gaussian_filter(dy * valid, sigma=sigma) / (ndimage.gaussian_filter(w_all, sigma=sigma) + 1e-6)

mag = np.hypot(sx, sy)
scale = np.minimum(1.0, max_px / np.maximum(mag, 1e-6))
sx = (sx * scale).astype(np.float32)
sy = (sy * scale).astype(np.float32)

np.savez_compressed(out_npz, dx=sx, dy=sy)
print(f"SDF_BP {prop}: fp={int(fp.sum())} fn={int(fn.sum())} max_disp={float(np.hypot(sx,sy).max()):.2f}px")
