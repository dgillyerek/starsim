#!/usr/bin/env python3
import os, sys, json
import numpy as np
from PIL import Image
from collections import deque

ROOT = "/workspace/starsim-99/wrecks"
with open(f"{ROOT}/_crop_bgs.json") as f:
    bgs = json.load(f)

def hex_to_rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.float32)

def clean_cutout(unit, color_thresh=34.0, grad_thresh=16.0, pad_frac=0.16, extra_erode=0, seed_inside_holes=False):
    WORK = f"{ROOT}/{unit}_wreck"
    OUT_DIR = f"{WORK}/v7_work"
    os.makedirs(OUT_DIR, exist_ok=True)
    rgb = np.array(Image.open(f"{WORK}/concept_crop.png").convert("RGB"), dtype=np.float32)
    mask = np.array(Image.open(f"{WORK}/concept_mask_v4.png").convert("RGBA"))[:, :, 3] > 48
    H, W = mask.shape

    # Sample actual floor/bg color from border pixels of concept_crop outside mask
    bg_pixels = rgb[~mask]
    bg_med = np.median(bg_pixels, axis=0) if len(bg_pixels) > 100 else hex_to_rgb(bgs.get(unit, "#30343a"))
    # Compute color distance to bg_med and local Sobel-like gradient magnitude
    dist = np.linalg.norm(rgb - bg_med[None, None, :], axis=2)
    gray = 0.299*rgb[:,:,0] + 0.587*rgb[:,:,1] + 0.114*rgb[:,:,2]
    gx = np.abs(np.diff(gray, axis=1, prepend=gray[:, :1]))
    gy = np.abs(np.diff(gray, axis=0, prepend=gray[:1, :]))
    grad = np.maximum(gx, gy)
    # Candidate background/smoke/floor pixels: close to bg color AND low gradient (or very close to bg)
    # Smoke is slightly brighter/darker than bg with very low saturation and low gradient
    sat = rgb.max(axis=2) - rgb.min(axis=2)
    is_bg_like = ((dist < color_thresh) & (grad < grad_thresh) & (sat < 26.0)) | ((dist < color_thresh * 0.65) & (sat < 22.0))

    # Flood-fill from outside the mask (and optionally interior floor pockets)
    keep = mask.copy()
    visited = ~mask
    q = deque()
    # Seed all mask pixels adjacent to ~mask that are bg_like
    for y in range(H):
        for x in range(W):
            if not keep[y, x] or not is_bg_like[y, x]:
                continue
            if (y == 0 or y == H-1 or x == 0 or x == W-1 or
                not mask[y-1, x] or not mask[y+1, x] or not mask[y, x-1] or not mask[y, x+1]):
                visited[y, x] = True
                keep[y, x] = False
                q.append((y, x))
    while q:
        cy, cx = q.popleft()
        for dy, dx in ((-1,0),(1,0),(0,-1),(0,1)):
            ny, nx = cy+dy, cx+dx
            if 0 <= ny < H and 0 <= nx < W and not visited[ny, nx]:
                if is_bg_like[ny, nx]:
                    visited[ny, nx] = True
                    keep[ny, nx] = False
                    q.append((ny, nx))

    if seed_inside_holes:
        # Also remove large smooth bg-like pockets trapped inside rings (e.g. Weaver)
        inner_cand = keep & (dist < color_thresh * 0.78) & (grad < grad_thresh * 0.85) & (sat < 22.0)
        # Keep only pockets >= 300 px so we don't punch tiny holes in dark armor
        vis2 = np.zeros((H, W), dtype=bool)
        for y in range(H):
            for x in range(W):
                if inner_cand[y, x] and not vis2[y, x]:
                    comp = []
                    dq = deque([(y, x)])
                    vis2[y, x] = True
                    while dq:
                        cy, cx = dq.popleft()
                        comp.append((cy, cx))
                        for dy, dx in ((-1,0),(1,0),(0,-1),(0,1)):
                            ny, nx = cy+dy, cx+dx
                            if 0 <= ny < H and 0 <= nx < W and inner_cand[ny, nx] and not vis2[ny, nx]:
                                vis2[ny, nx] = True
                                dq.append((ny, nx))
                    if len(comp) >= 280:
                        for py, px in comp:
                            keep[py, px] = False

    # Drop tiny disconnected debris islands (< 120 px)
    vis3 = np.zeros((H, W), dtype=bool)
    for y in range(H):
        for x in range(W):
            if keep[y, x] and not vis3[y, x]:
                comp = []
                dq = deque([(y, x)])
                vis3[y, x] = True
                while dq:
                    cy, cx = dq.popleft()
                    comp.append((cy, cx))
                    for dy, dx in ((-1,0),(1,0),(0,-1),(0,1)):
                        ny, nx = cy+dy, cx+dx
                        if 0 <= ny < H and 0 <= nx < W and keep[ny, nx] and not vis3[ny, nx]:
                            vis3[ny, nx] = True
                            dq.append((ny, nx))
                if len(comp) < 120:
                    for py, px in comp:
                        keep[py, px] = False

    ys, xs = np.where(keep)
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    rgba = np.dstack([rgb[y0:y1, x0:x1].astype(np.uint8), np.where(keep[y0:y1, x0:x1], 255, 0).astype(np.uint8)])
    im = Image.fromarray(rgba, "RGBA")
    max_dim = max(im.size)
    pad = int(round(max_dim * pad_frac))
    side = max_dim + 2 * pad
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    canvas = canvas.resize((1024, 1024), Image.Resampling.LANCZOS)
    out_path = f"{OUT_DIR}/trellis_prep_clean.png"
    canvas.save(out_path)
    removed_pct = 100.0 * (mask.sum() - keep.sum()) / max(1, mask.sum())
    print(f"[CLEAN] {unit} bg={np.round(bg_med,1).tolist()} removed={removed_pct:.1f}% -> {out_path}")

if __name__ == "__main__":
    clean_cutout("axiom_weaver", color_thresh=38.0, grad_thresh=18.0, pad_frac=0.16, seed_inside_holes=True)
    clean_cutout("vanguard_valkyrie", color_thresh=42.0, grad_thresh=18.0, pad_frac=0.16, seed_inside_holes=False)
    clean_cutout("axiom_vector", color_thresh=40.0, grad_thresh=18.0, pad_frac=0.16, seed_inside_holes=False)
