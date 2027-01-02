import os, json
import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

REPO = "/workspace/starsim-99/repo/assets/concept/buildings/states"
OUT_ROOT = "/workspace/starsim-99/building_states"

ITEMS = [
    ("vanguard", "vanguard_t12_drop_armory_construct_s1", "vanguard_building_construction.jpg", (5, 452, 95, 710)),
    ("vanguard", "vanguard_t12_drop_armory_construct_s2", "vanguard_building_construction.jpg", (448, 895, 95, 710)),
    ("vanguard", "vanguard_t12_drop_armory_damaged",      "vanguard_building_ruins.jpg",        (10, 670, 50, 725)),
    ("vanguard", "vanguard_t12_drop_armory_ruin",         "vanguard_building_ruins.jpg",        (670, 1334, 50, 725)),
    ("axiom", "axiom_t12_chassis_compiler_construct_s1",  "axiom_building_construction.jpg",    (10, 460, 85, 715)),
    ("axiom", "axiom_t12_chassis_compiler_construct_s2",  "axiom_building_construction.jpg",    (458, 895, 85, 715)),
    ("axiom", "axiom_t12_chassis_compiler_damaged",       "axiom_building_ruins.jpg",           (10, 670, 40, 735)),
    ("axiom", "axiom_t12_chassis_compiler_ruin",          "axiom_building_ruins.jpg",           (670, 1334, 40, 735)),
    ("xenovir", "xenovir_t12_gestation_polyp_construct_s1", "xenovir_building_construction.jpg", (10, 435, 160, 720)),
    ("xenovir", "xenovir_t12_gestation_polyp_construct_s2", "xenovir_building_construction.jpg", (425, 865, 110, 720)),
    ("xenovir", "xenovir_t12_gestation_polyp_damaged",      "xenovir_building_ruins.jpg",        (10, 670, 50, 730)),
    ("xenovir", "xenovir_t12_gestation_polyp_ruin",         "xenovir_building_ruins.jpg",        (670, 1334, 50, 730)),
]

def fit_plate_bg(parr):
    # Fit smooth 2D quadratic polynomial to background pixels (top 80px, bottom 35px, left/right 25px)
    H, W, _ = parr.shape
    yy, xx = np.mgrid[0:H, 0:W]
    xn = (xx / W) * 2.0 - 1.0
    yn = (yy / H) * 2.0 - 1.0
    bg_sample = np.zeros((H, W), dtype=bool)
    bg_sample[:80, :] = True
    bg_sample[-30:, :] = True
    bg_sample[:, :20] = True
    bg_sample[:, -20:] = True
    # Also exclude any high-gradient pixels from sample
    gray = parr.mean(axis=2)
    gx = np.abs(np.diff(gray, axis=1, prepend=gray[:, :1]))
    gy = np.abs(np.diff(gray, axis=0, prepend=gray[:1, :]))
    bg_sample &= ((gx + gy) < 4.0)

    def design(x, y):
        return np.stack([np.ones_like(x), x, y, x*x, x*y, y*y, x*x*x, y*y*y], axis=-1)

    A = design(xn[bg_sample], yn[bg_sample])
    bg_pred = np.zeros((H, W, 3), dtype=np.float32)
    A_full = design(xn.ravel(), yn.ravel())
    for c in range(3):
        coef, _, _, _ = np.linalg.lstsq(A, parr[:, :, c][bg_sample].astype(np.float32), rcond=None)
        bg_pred[:, :, c] = (A_full @ coef).reshape(H, W)
    return bg_pred

def compute_mask(crop_arr, bg_crop):
    diff = np.linalg.norm(crop_arr.astype(np.float32) - bg_crop, axis=2)
    # Local gradient magnitude (catches dark edges on dark bg)
    gray = crop_arr.mean(axis=2).astype(np.float32)
    sx = ndimage.sobel(gray, axis=1)
    sy = ndimage.sobel(gray, axis=0)
    grad = np.hypot(sx, sy)
    sat = (crop_arr.max(axis=2).astype(np.float32) - crop_arr.min(axis=2).astype(np.float32))

    raw = (diff > 16.0) | ((diff > 10.0) & (sat > 14.0)) | (grad > 28.0)
    # Clean noise
    raw = ndimage.binary_opening(raw, iterations=1)
    raw = ndimage.binary_closing(raw, iterations=4)
    raw = ndimage.binary_fill_holes(raw)
    # Keep largest connected component(s)
    labeled, n = ndimage.label(raw)
    if n > 0:
        sizes = ndimage.sum(raw, labeled, range(1, n + 1))
        max_sz = sizes.max()
        keep = np.zeros_like(raw)
        for i, sz in enumerate(sizes, 1):
            if sz >= max(400, max_sz * 0.015):
                keep |= (labeled == i)
        raw = keep
    return raw

bg_cache = {}
manifest = []
sheet_tiles = []

for faction, asset_id, plate_name, (x0, x1, y0, y1) in ITEMS:
    if plate_name not in bg_cache:
        parr = np.array(Image.open(os.path.join(REPO, plate_name)).convert("RGB"))
        bg_cache[plate_name] = (parr, fit_plate_bg(parr))
    parr, bg_full = bg_cache[plate_name]

    crop = parr[y0:y1, x0:x1]
    bg_crop = bg_full[y0:y1, x0:x1]
    mask = compute_mask(crop, bg_crop)

    ys, xs = np.where(mask)
    if len(ys) == 0:
        raise RuntimeError(f"Empty mask for {asset_id}")
    by0, by1 = max(0, int(ys.min()) - 10), min(crop.shape[0], int(ys.max()) + 10)
    bx0, bx1 = max(0, int(xs.min()) - 10), min(crop.shape[1], int(xs.max()) + 10)

    sub_img = crop[by0:by1, bx0:bx1]
    sub_mask = mask[by0:by1, bx0:bx1]

    sh, sw = sub_img.shape[:2]
    target = int(1024 * 0.80)
    scale = min(target / sw, target / sh)
    nw, nh = max(1, int(round(sw * scale))), max(1, int(round(sh * scale)))

    pil_sub = Image.fromarray(sub_img).resize((nw, nh), Image.Resampling.LANCZOS)
    pil_msk = Image.fromarray((sub_mask.astype(np.uint8) * 255)).resize((nw, nh), Image.Resampling.LANCZOS)

    # Neutral flat studio background matching the plate's center-dark charcoal
    bg_col = (36, 39, 44)
    canvas = Image.new("RGB", (1024, 1024), bg_col)
    ox = (1024 - nw) // 2
    oy = (1024 - nh) // 2

    # Dilate mask 6px and feather 4px so glow/shadows stay intact while background is 100% uniform!
    dil_msk = Image.fromarray((ndimage.binary_dilation(sub_mask, iterations=6).astype(np.uint8) * 255)).resize((nw, nh), Image.Resampling.LANCZOS)
    dil_soft = dil_msk.filter(ImageFilter.GaussianBlur(radius=4))
    canvas.paste(pil_sub, (ox, oy), dil_soft)

    mask_canvas = Image.new("L", (1024, 1024), 0)
    mask_bin = pil_msk.point(lambda v: 255 if v >= 128 else 0)
    mask_canvas.paste(mask_bin, (ox, oy))

    work_dir = os.path.join(OUT_ROOT, faction, asset_id)
    os.makedirs(os.path.join(work_dir, "renders"), exist_ok=True)
    os.makedirs(os.path.join(work_dir, "raw"), exist_ok=True)
    os.makedirs(os.path.join(OUT_ROOT, faction, "final"), exist_ok=True)

    crop_path = os.path.join(work_dir, "concept_crop.png")
    mask_path = os.path.join(work_dir, "renders", "concept_mask.png")
    canvas.save(crop_path)
    mask_canvas.save(mask_path)

    thumb = canvas.resize((320, 320), Image.Resampling.LANCZOS)
    t_arr = np.array(thumb)
    m_arr = np.array(mask_canvas.resize((320, 320), Image.Resampling.NEAREST)) > 128
    edge = m_arr ^ ndimage.binary_erosion(m_arr, iterations=2)
    t_arr[edge] = [255, 60, 60]
    sheet_tiles.append((asset_id, Image.fromarray(t_arr)))

    fg_pct = float(np.mean(np.array(mask_canvas) > 128) * 100.0)
    manifest.append({
        "faction": faction,
        "asset_id": asset_id,
        "plate": plate_name,
        "crop_box": [x0 + bx0, y0 + by0, x0 + bx1, y0 + by1],
        "crop_path": crop_path,
        "mask_path": mask_path,
        "bg_rgb": list(bg_col),
        "fg_pct": round(fg_pct, 2),
    })
    print(f"OK {asset_id}: src={sw}x{sh} -> 1024x1024, fg={fg_pct:.1f}%")

sheet = Image.new("RGB", (320 * 4, 320 * 3), (20, 20, 24))
for idx, (name, tile) in enumerate(sheet_tiles):
    r, c = divmod(idx, 4)
    sheet.paste(tile, (c * 320, r * 320))
sheet_path = os.path.join(OUT_ROOT, "crops_contact_sheet.png")
sheet.save(sheet_path)
with open(os.path.join(OUT_ROOT, "crops_manifest.json"), "w") as f:
    json.dump(manifest, f, indent=2)
print("Saved contact sheet:", sheet_path)
