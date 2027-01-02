#!/usr/bin/env python3
import sys, numpy as np
from PIL import Image
from scipy import ndimage

cmask_path, rmask_path, out_npz = sys.argv[1], sys.argv[2], sys.argv[3]
W, H = 1024, 1024
cm = np.array(Image.open(cmask_path).convert("RGBA").resize((W, H), Image.NEAREST))[:, :, 3] > 32
rm = np.array(Image.open(rmask_path).convert("RGBA").resize((W, H), Image.NEAREST))[:, :, 3] > 16

dist_in  = ndimage.distance_transform_edt(cm)
dist_out = ndimage.distance_transform_edt(~cm)
sdf = (dist_in - dist_out).astype(np.float32)

sdf_s = ndimage.gaussian_filter(sdf, sigma=2.0)
gy, gx = np.gradient(sdf_s)
mag = np.sqrt(gx*gx + gy*gy) + 1e-6
gx = (gx / mag).astype(np.float32)
gy = (gy / mag).astype(np.float32)
r_dist_in = ndimage.distance_transform_edt(rm).astype(np.float32)

np.savez_compressed(out_npz, sdf=sdf, gx=gx, gy=gy, cm=cm, rm=rm, r_dist_in=r_dist_in)
print(f"SDF saved: {out_npz} | concept_px={int(cm.sum())} render_px={int(rm.sum())} sdf=[{sdf.min():.1f}, {sdf.max():.1f}]")
