#!/usr/bin/env python3
"""Cut, mask, and clean combat VFX textures from the concept plates."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
PLATES = ROOT / "assets" / "concept" / "vfx"
OUT = ROOT / "web-client" / "public" / "assets" / "vfx" / "plates"


def load(name: str) -> np.ndarray:
    return np.asarray(Image.open(PLATES / name).convert("RGB")).astype(np.float32)


def crop(arr: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    x0, y0, x1, y1 = box
    return arr[y0:y1, x0:x1].copy()


def luma(rgb: np.ndarray) -> np.ndarray:
    return rgb[..., 0] * 0.2126 + rgb[..., 1] * 0.7152 + rgb[..., 2] * 0.0722


def sat(rgb: np.ndarray) -> np.ndarray:
    return rgb.max(axis=2) - rgb.min(axis=2)


def key_glow(
    rgb: np.ndarray,
    *,
    luma_lo: float = 48.0,
    luma_hi: float = 170.0,
    sat_lo: float = 18.0,
    sat_hi: float = 70.0,
    keep_dark_cracks: bool = False,
) -> np.ndarray:
    """Return RGBA with background keyed out and glow preserved."""
    y = luma(rgb)
    s = sat(rgb)
    glow = np.clip((y - luma_lo) / max(1.0, luma_hi - luma_lo), 0.0, 1.0)
    chroma = np.clip((s - sat_lo) / max(1.0, sat_hi - sat_lo), 0.0, 1.0)
    alpha = np.maximum(glow, chroma * np.clip((y - 28.0) / 90.0, 0.0, 1.0))
    if keep_dark_cracks:
        dark = np.clip((42.0 - y) / 28.0, 0.0, 1.0) * np.clip((s + 8.0) / 24.0, 0.0, 1.0)
        alpha = np.maximum(alpha, dark * 0.85)
    # Soft edge so billboards don't show a hard rectangle.
    h, w = alpha.shape
    yy, xx = np.mgrid[0:h, 0:w]
    nx = np.minimum(xx, w - 1 - xx) / max(1.0, w * 0.08)
    ny = np.minimum(yy, h - 1 - yy) / max(1.0, h * 0.08)
    alpha *= np.clip(np.minimum(nx, ny), 0.0, 1.0)
    alpha = np.clip(alpha, 0.0, 1.0)
    return finish_rgba(rgb, alpha, y)


def erode_dilate(alpha: np.ndarray, erode: int = 1, dilate: int = 2) -> np.ndarray:
    """Erode speckles, then dilate and feather so extraction edges disappear."""
    img = Image.fromarray((np.clip(alpha, 0.0, 1.0) * 255.0).astype(np.uint8), "L")
    if erode > 0:
        img = img.filter(ImageFilter.MinFilter(erode * 2 + 1))
    if dilate > 0:
        img = img.filter(ImageFilter.MaxFilter(dilate * 2 + 1))
    img = img.filter(ImageFilter.GaussianBlur(radius=1.35))
    return np.asarray(img).astype(np.float32) / 255.0


def finish_rgba(rgb: np.ndarray, alpha: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Rebuild alpha from luminance, feather, and keep plate color for additive sprites."""
    luma_alpha = np.clip((y - 22.0) / 150.0, 0.0, 1.0)
    alpha = np.maximum(alpha * 0.55, luma_alpha * np.clip(alpha * 1.35, 0.0, 1.0))
    # Drop leftover unit metal so plate cuts don't carry body silhouettes.
    metal = (sat(rgb) < 28.0) & (y < 165.0)
    alpha = np.where(metal, 0.0, alpha)
    alpha = erode_dilate(alpha)
    # Soft radial falloff kills leftover crop rectangles.
    h, w = alpha.shape
    yy, xx = np.mgrid[0:h, 0:w]
    nx = (xx - (w - 1) * 0.5) / max(1.0, w * 0.5)
    ny = (yy - (h - 1) * 0.5) / max(1.0, h * 0.5)
    radial = np.clip(1.15 - np.sqrt(nx * nx + ny * ny), 0.0, 1.0)
    alpha *= radial
    # Kill leftover dark plate fill so additive sprites cannot draw a crop square.
    alpha = np.where((y < 28.0) & (sat(rgb) < 24.0), 0.0, alpha)
    out = np.zeros((h, w, 4), dtype=np.uint8)
    rgb_u8 = np.clip(rgb, 0, 255).astype(np.uint8)
    a_u8 = (np.clip(alpha, 0.0, 1.0) * 255.0).astype(np.uint8)
    rgb_u8[a_u8 < 6] = 0
    out[..., 0:3] = rgb_u8
    out[..., 3] = a_u8
    return out


def key_color(
    rgb: np.ndarray,
    *,
    channel: str,
    thresh: float,
    other_max: float,
) -> np.ndarray:
    y = luma(rgb)
    s = sat(rgb)
    if channel == "cyan":
        score = (rgb[..., 1] + rgb[..., 2]) * 0.5 - rgb[..., 0]
    elif channel == "magenta":
        score = (rgb[..., 0] + rgb[..., 2]) * 0.5 - rgb[..., 1]
    elif channel == "warm":
        score = rgb[..., 0] - rgb[..., 2] * 0.55
    elif channel == "gold":
        score = (rgb[..., 0] + rgb[..., 1]) * 0.5 - rgb[..., 2]
    else:
        score = y
    # Drop gray/white unit metal; keep saturated glow and hot cores.
    chroma_ok = (s > 22.0) | (y > 200.0)
    mask = (score > thresh) & (y > other_max) & chroma_ok
    alpha = np.clip((score - thresh) / 42.0, 0.0, 1.0) * np.clip((y - other_max) / 36.0, 0.0, 1.0)
    alpha = np.where(mask, np.maximum(alpha, 0.42), 0.0)
    # Keep bright cores even if slightly less saturated.
    core = (y > 210.0) & (score > thresh * 0.45)
    alpha = np.maximum(alpha, np.where(core, np.clip((y - 190.0) / 50.0, 0.0, 1.0), 0.0))
    h, w = alpha.shape
    yy, xx = np.mgrid[0:h, 0:w]
    nx = np.minimum(xx, w - 1 - xx) / max(1.0, w * 0.06)
    ny = np.minimum(yy, h - 1 - yy) / max(1.0, h * 0.06)
    alpha *= np.clip(np.minimum(nx, ny), 0.0, 1.0)
    return finish_rgba(rgb, alpha, y)


def pad_square(rgba: np.ndarray, size: int = 256) -> Image.Image:
    im = Image.fromarray(rgba, "RGBA")
    # Trim empty border but keep a little padding.
    alpha = np.asarray(im.split()[-1])
    ys, xs = np.where(alpha > 12)
    if len(xs) > 8:
        pad = 8
        x0 = max(0, int(xs.min()) - pad)
        y0 = max(0, int(ys.min()) - pad)
        x1 = min(im.width, int(xs.max()) + pad + 1)
        y1 = min(im.height, int(ys.max()) + pad + 1)
        im = im.crop((x0, y0, x1, y1))
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    im.thumbnail((size - 8, size - 8), Image.Resampling.LANCZOS)
    canvas.paste(im, ((size - im.width) // 2, (size - im.height) // 2), im)
    return canvas.filter(ImageFilter.SMOOTH)


def save(name: str, rgba: np.ndarray, size: int = 256) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    pad_square(rgba, size).save(OUT / name)
    print("wrote", name)


def extract_box(plate: str, box: tuple[int, int, int, int], **kwargs) -> np.ndarray:
    return key_glow(crop(load(plate), box), **kwargs)


def main() -> None:
    v12 = "vanguard_t12_vfx.jpg"
    x12 = "xenovir_t12_vfx.jpg"
    a12 = "axiom_t12_vfx.jpg"
    tur = "turrets_vfx_combat.jpg"
    st = "status_effects_sheet.jpg"
    vt3 = "vanguard_t3_vfx.jpg"
    at3 = "axiom_t3_vfx.jpg"
    xt3 = "xenovir_t3_vfx.jpg"

    save("muzzle_warm.png", key_color(crop(load(v12), (355, 375, 455, 465)), channel="warm", thresh=18, other_max=70))
    save("muzzle_aegis.png", key_color(crop(load(v12), (720, 410, 850, 520)), channel="warm", thresh=18, other_max=70))
    save("shotgun_spread.png", key_color(crop(load(v12), (820, 430, 1120, 640)), channel="warm", thresh=14, other_max=50), 384)
    save("rail_bolt.png", key_color(crop(load(v12), (1160, 250, 1340, 460)), channel="cyan", thresh=24, other_max=50), 384)
    save("thruster_blue.png", key_color(crop(load(v12), (145, 430, 235, 530)), channel="cyan", thresh=12, other_max=35))
    save("smoke_puff.png", extract_box(v12, (70, 270, 200, 420), luma_lo=55, luma_hi=150))
    save("hex_shield.png", key_color(crop(load(v12), (610, 210, 880, 650)), channel="cyan", thresh=22, other_max=48), 512)

    save("claw_trail.png", key_color(crop(load(x12), (20, 110, 560, 690)), channel="cyan", thresh=26, other_max=50), 512)
    save("plasma_cyan.png", key_color(crop(load(x12), (430, 370, 530, 480)), channel="cyan", thresh=18, other_max=50))
    save("plasma_cyan_b.png", key_color(crop(load(x12), (820, 270, 930, 380)), channel="cyan", thresh=18, other_max=50))
    save("impact_cyan.png", key_color(crop(load(x12), (470, 500, 640, 680)), channel="cyan", thresh=18, other_max=42), 384)
    save("impact_cyan_b.png", extract_box(x12, (690, 530, 870, 710), luma_lo=50, luma_hi=170, keep_dark_cracks=True), 384)
    save("maw_ring.png", key_color(crop(load(x12), (840, 430, 1300, 710)), channel="magenta", thresh=20, other_max=40), 512)
    save("maw_beam.png", key_color(crop(load(x12), (1080, 400, 1280, 500)), channel="magenta", thresh=22, other_max=45), 384)

    save("gold_orbit.png", key_color(crop(load(a12), (20, 230, 280, 430)), channel="gold", thresh=14, other_max=35), 384)
    save("lightning_bolt.png", key_color(crop(load(a12), (280, 280, 530, 640)), channel="cyan", thresh=20, other_max=45), 384)
    save("crack_axiom.png", extract_box(a12, (240, 490, 540, 730), luma_lo=38, luma_hi=165, keep_dark_cracks=True), 384)
    save("crack_tessera.png", extract_box(a12, (700, 400, 1280, 710), luma_lo=40, luma_hi=160, keep_dark_cracks=True), 512)
    save("muzzle_cyan.png", key_color(crop(load(a12), (300, 280, 400, 380)), channel="cyan", thresh=18, other_max=60))

    save("bastion_muzzle.png", extract_box(tur, (300, 270, 490, 430), luma_lo=70, luma_hi=190))
    save("bastion_beam.png", key_color(crop(load(tur), (360, 310, 640, 530)), channel="warm", thresh=20, other_max=50), 384)
    save("bastion_impact.png", extract_box(tur, (370, 490, 570, 670), luma_lo=50, luma_hi=180, keep_dark_cracks=True), 384)
    save("sentinel_beam.png", key_color(crop(load(tur), (680, 170, 880, 650)), channel="cyan", thresh=18, other_max=45), 384)
    save("sentinel_impact.png", extract_box(tur, (750, 550, 980, 730), luma_lo=50, luma_hi=180, keep_dark_cracks=True), 384)
    save("spine_plasma.png", key_color(crop(load(tur), (860, 170, 1120, 530)), channel="magenta", thresh=16, other_max=40), 384)
    save("spine_impact.png", extract_box(tur, (900, 450, 1140, 640), luma_lo=45, luma_hi=170), 384)

    save("status_arc.png", key_color(crop(load(st), (70, 300, 280, 560)), channel="cyan", thresh=16, other_max=40), 384)
    save("status_slow.png", key_glow(crop(load(st), (300, 470, 680, 700)), luma_lo=32, luma_hi=140, sat_lo=12, sat_hi=48), 384)
    save("status_hex.png", key_color(crop(load(st), (640, 190, 990, 690)), channel="cyan", thresh=14, other_max=38), 512)
    save("status_gold.png", key_color(crop(load(st), (1000, 230, 1300, 570)), channel="gold", thresh=16, other_max=40), 384)

    save("obelisk_beam.png", key_color(crop(load(at3), (180, 240, 430, 640)), channel="cyan", thresh=18, other_max=45), 384)
    save("obelisk_impact.png", extract_box(at3, (230, 490, 520, 730), luma_lo=50, luma_hi=180, keep_dark_cracks=True), 384)
    save("sanctuary_dome.png", key_color(crop(load(at3), (470, 130, 910, 570)), channel="cyan", thresh=18, other_max=40), 512)
    save("weaver_blade.png", key_color(crop(load(at3), (980, 350, 1200, 530)), channel="cyan", thresh=18, other_max=45), 384)
    save("weaver_rings.png", extract_box(at3, (850, 490, 1300, 720), luma_lo=45, luma_hi=170), 512)

    save("vulcan_muzzle.png", extract_box(vt3, (340, 100, 530, 230), luma_lo=70, luma_hi=190))
    save("vulcan_smoke.png", extract_box(vt3, (430, 140, 720, 430), luma_lo=50, luma_hi=160), 384)
    save("vulcan_fire.png", extract_box(vt3, (520, 380, 780, 620), luma_lo=55, luma_hi=180), 384)
    save("vulcan_impact.png", extract_box(vt3, (470, 350, 870, 690), luma_lo=45, luma_hi=170, keep_dark_cracks=True), 512)
    save("argus_dome.png", key_color(crop(load(vt3), (840, 130, 1300, 650)), channel="warm", thresh=16, other_max=45), 512)
    save("argus_muzzle.png", extract_box(vt3, (770, 350, 930, 510), luma_lo=70, luma_hi=190))

    save("bombard_plasma.png", key_color(crop(load(xt3), (270, 110, 640, 370)), channel="magenta", thresh=16, other_max=40), 384)
    save("bombard_impact.png", extract_box(xt3, (390, 350, 740, 690), luma_lo=45, luma_hi=170), 512)
    save("cantor_rings.png", extract_box(xt3, (700, 330, 1300, 710), luma_lo=40, luma_hi=160), 512)
    save("cantor_beam.png", key_color(crop(load(xt3), (900, 300, 1180, 420)), channel="cyan", thresh=14, other_max=40), 384)

    # Shared fallbacks used by both T12 and T3.
    save("starburst_cyan.png", extract_box(at3, (230, 490, 520, 730), luma_lo=55, luma_hi=185, keep_dark_cracks=True), 384)
    save("fire_burst.png", extract_box(vt3, (520, 380, 780, 620), luma_lo=55, luma_hi=180), 384)


if __name__ == "__main__":
    main()
