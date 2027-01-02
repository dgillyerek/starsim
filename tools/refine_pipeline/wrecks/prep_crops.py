
import os, json
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

REPO = "/workspace/starsim-99/repo"
OUT = "/workspace/starsim-99/wrecks"

CROPS = {
    "axiom_vector":      (f"{REPO}/assets/concept/vfx/axiom_unit_wrecks.jpg",    (20,  195, 455, 585)),
    "axiom_tessera":     (f"{REPO}/assets/concept/vfx/axiom_unit_wrecks.jpg",    (445, 175, 920, 610)),
    "axiom_weaver":      (f"{REPO}/assets/concept/vfx/axiom_unit_wrecks.jpg",    (910, 265, 1315, 625)),
    "vanguard_ranger":   (f"{REPO}/assets/concept/vfx/vanguard_unit_wrecks.jpg", (40,  280, 430, 595)),
    "vanguard_aegis":    (f"{REPO}/assets/concept/vfx/vanguard_unit_wrecks.jpg", (425, 265, 875, 615)),
    "vanguard_valkyrie": (f"{REPO}/assets/concept/vfx/vanguard_unit_wrecks.jpg", (860, 135, 1310, 620)),
    "xenovir_nyx":       (f"{REPO}/assets/concept/vfx/xenovir_unit_wrecks.jpg",  (30,  225, 495, 595)),
    "xenovir_vesper":    (f"{REPO}/assets/concept/vfx/xenovir_unit_wrecks.jpg",  (495, 200, 825, 625)),
    "xenovir_maw":       (f"{REPO}/assets/concept/vfx/xenovir_unit_wrecks.jpg",  (815, 185, 1320, 610)),
}

def fit_floor_plane(arr):
    # Fit a quadratic 2D surface to perimeter floor pixels (using robust IRLS)
    H, W, _ = arr.shape
    ys, xs = np.mgrid[0:H, 0:W]
    yn = (ys / float(H)) * 2.0 - 1.0
    xn = (xs / float(W)) * 2.0 - 1.0
    # Sample perimeter band (18px)
    perim = np.zeros((H, W), dtype=bool)
    perim[:18, :] = True; perim[-18:, :] = True
    perim[:, :16] = True; perim[:, -16:] = True
    X = np.stack([np.ones_like(xn), xn, yn, xn*xn, xn*yn, yn*yn], axis=-1)
    Xp = X[perim]
    Yp = arr[perim] # (N, 3)
    # 3 rounds of IRLS to reject any smoke/debris touching the border
    w = np.ones(len(Xp), dtype=np.float32)
    for _ in range(3):
        Xw = Xp * w[:, None]
        Yw = Yp * w[:, None]
        coef, _, _, _ = np.linalg.lstsq(Xw, Yw, rcond=None)
        pred = Xp @ coef
        err = np.linalg.norm(Yp - pred, axis=1)
        med = np.median(err) + 2.0
        w = np.where(err < med * 1.8, 1.0, 0.05)
    bg = np.tensordot(X, coef, axes=([-1], [0]))
    return np.clip(bg, 0, 255)

def make_square_and_mask(plate_path, box, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    im = Image.open(plate_path).convert("RGB")
    crop = im.crop(box)
    cw, ch = crop.size
    arr = np.array(crop, dtype=np.float32)

    bg_plane = fit_floor_plane(arr)
    bg_med = np.median(bg_plane.reshape(-1, 3), axis=0)

    # Compute foreground on crop BEFORE padding
    diff = np.linalg.norm(arr - bg_plane, axis=2)
    # Chroma difference (floor is neutral grey, units/glows/ichor have color or strong luma contrast)
    chroma_arr = arr.max(axis=2) - arr.min(axis=2)
    chroma_bg = bg_plane.max(axis=2) - bg_plane.min(axis=2)
    cdiff = np.maximum(0.0, chroma_arr - chroma_bg)

    # Local high-frequency detail (suppress thin tile lines via median filter)
    luma = 0.299*arr[:,:,0] + 0.587*arr[:,:,1] + 0.114*arr[:,:,2]
    luma_med = ndimage.median_filter(luma, size=5)
    detail = np.abs(luma - luma_med)
    detail_s = ndimage.gaussian_filter(detail, sigma=3.5)

    # Strong foreground: clearly different from floor plane, or chromatic, or dense detail + moderate diff
    fg = (diff > 24.0) | ((diff > 14.0) & (cdiff > 14.0)) | ((diff > 15.0) & (detail_s > 6.5))
    # Clear 6px border so floor edge never bleeds
    fg[:6, :] = False; fg[-6:, :] = False; fg[:, :6] = False; fg[:, -6:] = False

    fg = ndimage.binary_closing(fg, iterations=4)
    fg = ndimage.binary_fill_holes(fg)
    fg = ndimage.binary_opening(fg, iterations=2)

    lbl, n = ndimage.label(fg)
    if n > 0:
        sizes = ndimage.sum(fg, lbl, range(1, n + 1))
        max_sz = max(sizes)
        keep = np.zeros_like(fg)
        for i, sz in enumerate(sizes, 1):
            if sz >= max(150, max_sz * 0.012):
                keep |= (lbl == i)
        fg = keep
    fg = ndimage.binary_closing(fg, iterations=3)
    fg = ndimage.binary_fill_holes(fg)

    # Pad both crop and mask to square
    side = int(max(cw, ch) * 1.12)
    ox = (side - cw) // 2
    oy = (side - ch) // 2
    sq = Image.new("RGB", (side, side), tuple(int(round(c)) for c in bg_med))
    sq.paste(crop, (ox, oy))
    sq1024 = sq.resize((1024, 1024), Image.LANCZOS)
    sq1024.save(os.path.join(out_dir, "concept_crop.png"))

    fg_sq = Image.new("L", (side, side), 0)
    fg_sq.paste(Image.fromarray(np.where(fg, 255, 0).astype(np.uint8), "L"), (ox, oy))
    fg1024 = np.array(fg_sq.resize((1024, 1024), Image.NEAREST)) > 127

    mask_rgba = np.zeros((1024, 1024, 4), dtype=np.uint8)
    mask_rgba[:, :, :3] = 255
    mask_rgba[:, :, 3] = np.where(fg1024, 255, 0).astype(np.uint8)
    Image.fromarray(mask_rgba, "RGBA").save(os.path.join(out_dir, "concept_mask.png"))
    return sq1024, fg1024, bg_med

grid = Image.new("RGB", (3 * 360, 3 * 360), (20, 22, 26))
draw = ImageDraw.Draw(grid)
names = list(CROPS.keys())
bg_colors = {}

for idx, name in enumerate(names):
    plate_path, box = CROPS[name]
    out_dir = os.path.join(OUT, f"{name}_wreck")
    sq, fg, bg_med = make_square_and_mask(plate_path, box, out_dir)
    bg_colors[name] = "#{:02x}{:02x}{:02x}".format(int(bg_med[0]), int(bg_med[1]), int(bg_med[2]))
    arr = np.array(sq, dtype=np.uint8)
    edge = fg ^ ndimage.binary_erosion(fg, iterations=4)
    arr[edge] = [60, 255, 110]
    thumb = Image.fromarray(arr).resize((360, 360), Image.LANCZOS)
    r, c = idx // 3, idx % 3
    grid.paste(thumb, (c * 360, r * 360))
    draw.rectangle([c*360, r*360, c*360 + 210, r*360 + 24], fill=(15, 18, 22))
    draw.text((c*360 + 6, r*360 + 5), f"{name} ({bg_colors[name]})", fill=(230, 240, 255))

grid.save(os.path.join(OUT, "_crops_preview.png"))
with open(os.path.join(OUT, "_crop_bgs.json"), "w") as f:
    json.dump(bg_colors, f, indent=2)
print("CROPS_V2_DONE:", json.dumps(bg_colors))
