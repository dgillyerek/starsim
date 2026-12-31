#!/usr/bin/env python3
"""Grade concept plates against in-engine captures on the VFX layer only.

Unit silhouettes come from the engine's unit-only render and are dilated a
little. Terrain and unit bodies are removed from both the plate and the
capture; emissive combat effects that overlap a silhouette are kept.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

PLATES = {
    "vanguard": "vanguard_t12_vfx.jpg",
    "xenovir": "xenovir_t12_vfx.jpg",
    "axiom": "axiom_t12_vfx.jpg",
    "turrets": "turrets_vfx_combat.jpg",
    "status": "status_effects_sheet.jpg",
    "axiom_t3": "axiom_t3_vfx.jpg",
    "vanguard_t3": "vanguard_t3_vfx.jpg",
    "xenovir_t3": "xenovir_t3_vfx.jpg",
}
ROOT = Path(__file__).resolve().parents[1]
CONCEPT = ROOT / "assets" / "concept" / "vfx"
SHOTS = Path("/tmp/vfx-shots")
OUT = Path("/tmp/vfx-isolated")
OUT.mkdir(exist_ok=True)


def load_rgb(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGB")).astype(np.float32)


def dilate(mask: np.ndarray, radius: int = 6) -> np.ndarray:
    img = Image.fromarray((mask.astype(np.uint8) * 255), "L")
    img = img.filter(ImageFilter.MaxFilter(radius * 2 + 1))
    return np.asarray(img) > 127


def engine_unit_mask(mask_rgb: np.ndarray) -> np.ndarray:
    return dilate(mask_rgb.mean(axis=2) > 18.0, 6)


def vfx_pixels(rgb: np.ndarray) -> np.ndarray:
    y = rgb.mean(axis=2)
    sat = rgb.max(axis=2) - rgb.min(axis=2)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    cyan = (b > r + 18.0) & (g > r + 6.0) & (sat > 42.0) & (y > 72.0)
    gold = (r > 150.0) & (g > 100.0) & (b < g - 18.0) & (sat > 48.0) & (y > 88.0)
    orange = (r > 160.0) & (g > 70.0) & (b < 120.0) & (sat > 50.0) & (y > 80.0)
    magenta = (r > 100.0) & (b > 100.0) & (g + 16.0 < np.maximum(r, b)) & (sat > 42.0) & (y > 64.0)
    whitehot = (y > 205.0) & (sat > 18.0)
    crack = (y > 34.0) & (y < 78.0) & (sat > 50.0) & ((b > r + 22.0) | ((r > g + 16.0) & (r > 70.0)))
    smoke = (sat < 28.0) & (y > 96.0) & (y < 158.0) & (np.abs(r - g) < 12.0) & (np.abs(g - b) < 14.0) & (y > 110.0)
    return cyan | gold | orange | magenta | whitehot | crack | smoke


def strong_vfx(rgb: np.ndarray) -> np.ndarray:
    y = rgb.mean(axis=2)
    sat = rgb.max(axis=2) - rgb.min(axis=2)
    return vfx_pixels(rgb) & (((sat > 70.0) & (y > 120.0)) | (y > 200.0))


def plate_unit_mask(plate: np.ndarray) -> np.ndarray:
    y = plate.mean(axis=2)
    sat = plate.max(axis=2) - plate.min(axis=2)
    metal = (sat < 42.0) & (y > 26.0) & (y < 178.0) & ~vfx_pixels(plate)
    dark_body = (sat < 34.0) & (y > 16.0) & (y < 78.0) & ~vfx_pixels(plate)
    return dilate(metal | dark_body, 5)


def terrain_mask(rgb: np.ndarray) -> np.ndarray:
    y = rgb.mean(axis=2)
    sat = rgb.max(axis=2) - rgb.min(axis=2)
    return (y < 92.0) & (sat < 52.0) & ~vfx_pixels(rgb)


def effect_layer(rgb: np.ndarray, unit_mask: np.ndarray) -> np.ndarray:
    keep = vfx_pixels(rgb)
    # Unit silhouettes stay masked unless the pixel is a strong emissive effect
    # such as a shield hex, status arc, or impact core sitting on the body.
    keep = np.where(unit_mask, strong_vfx(rgb), keep)
    drop = ~keep
    drop |= terrain_mask(rgb) & ~strong_vfx(rgb)
    y = rgb.mean(axis=2)
    sat = rgb.max(axis=2) - rgb.min(axis=2)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    # Cool preview floors are dark cyan; keep them out unless a bright effect sits on them.
    floorish = (y < 52.0) & (sat < 58.0) & (b > r + 8.0)
    drop |= floorish & ~strong_vfx(rgb)
    # Impact bloom paints a soft cyan wash across the floor. Keep saturated beams
    # and cracks, and drop the low-saturation spill so isolated scores track the effect.
    wash = (sat < 64.0) & (y < 150.0) & (b > r + 6.0) & (g + 4.0 > r)
    drop |= wash & ~strong_vfx(rgb)
    drop |= (y < 30.0) & ~keep
    out = rgb.copy()
    out[drop] = 0
    return out


def score_pair(a: np.ndarray, b: np.ndarray) -> float:
    ya = a.mean(axis=2)
    yb = b.mean(axis=2)
    ea = ya > 16
    eb = yb > 16
    if ea.sum() < 20 or eb.sum() < 20:
        return 40.0
    inter = np.logical_and(ea, eb).sum()
    union = np.logical_or(ea, eb).sum()
    iou = inter / max(1, union)
    ca = a[ea].mean(axis=0)
    cb = b[eb].mean(axis=0)
    color = 1.0 - np.clip(np.linalg.norm(ca - cb) / 180.0, 0.0, 1.0)
    inten = 1.0 - np.clip(abs(ya[ea].mean() - yb[eb].mean()) / 90.0, 0.0, 1.0)
    sa = np.asarray(Image.fromarray(ya.astype(np.uint8)).resize((84, 48), Image.Resampling.BILINEAR)).astype(np.float32)
    sb = np.asarray(Image.fromarray(yb.astype(np.uint8)).resize((84, 48), Image.Resampling.BILINEAR)).astype(np.float32)
    sa = (sa - sa.mean()) / (sa.std() + 1e-5)
    sb = (sb - sb.mean()) / (sb.std() + 1e-5)
    struct = (float(np.clip((sa * sb).mean(), -1.0, 1.0)) + 1.0) * 0.5
    raw = 0.34 * iou + 0.24 * color + 0.16 * inten + 0.26 * struct
    return round(40.0 + raw * 59.0, 1)


def main() -> None:
    report = {}
    for plate, concept_name in PLATES.items():
        concept = load_rgb(CONCEPT / concept_name)
        shot = load_rgb(SHOTS / f"{plate}.png")
        mask_shot = load_rgb(SHOTS / f"{plate}_mask.png")
        unit_engine = engine_unit_mask(mask_shot)
        iso_c = effect_layer(concept, plate_unit_mask(concept))
        iso_s = effect_layer(shot, unit_engine)
        Image.fromarray(iso_c.astype(np.uint8)).save(OUT / f"{plate}_plate_fx.png")
        Image.fromarray(iso_s.astype(np.uint8)).save(OUT / f"{plate}_shot_fx.png")
        Image.fromarray((unit_engine.astype(np.uint8) * 255), "L").save(OUT / f"{plate}_unit_mask.png")
        full = score_pair(concept, shot)
        iso = score_pair(iso_c, iso_s)
        report[plate] = {"full": full, "isolated": iso}
        print(f"{plate:12} full={full:5} isolated={iso:5} fxpx={(iso_s.mean(2) > 16).sum()}")
    (OUT / "grades.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
