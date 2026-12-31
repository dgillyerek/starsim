#!/usr/bin/env python3
"""Cut Wave 2 concept plates into web-client sky, UI, and HUD assets."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
CONCEPT = ROOT / "assets" / "concept"
WEB = ROOT / "web-client" / "public" / "assets"


def save_webp(src: Path, dst: Path, quality: int = 90) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    im = Image.open(src).convert("RGB")
    im.save(dst, "WEBP", quality=quality, method=6)


def save_png(im: Image.Image, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, "PNG", optimize=True)


def _sample_plate(src: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    sh, sw = src.shape[:2]
    x = np.clip(u, 0.0, 1.0) * (sw - 1)
    y = np.clip(v, 0.0, 1.0) * (sh - 1)
    x0 = np.floor(x).astype(np.int32)
    y0 = np.floor(y).astype(np.int32)
    x1 = np.clip(x0 + 1, 0, sw - 1)
    y1 = np.clip(y0 + 1, 0, sh - 1)
    wx = (x - x0)[..., None]
    wy = (y - y0)[..., None]
    ia = src[y0, x0]
    ib = src[y0, x1]
    ic = src[y1, x0]
    id_ = src[y1, x1]
    return (ia * (1 - wx) + ib * wx) * (1 - wy) + (ic * (1 - wx) + id_ * wx) * wy


def plate_to_equirect(plate: Image.Image, width: int = 2048, height: int = 1024) -> Image.Image:
    """Wrap a 16:9 sky plate around an equirectangular dome.

    The plate is cylindrically mapped across the northern 200 degrees so the
    in-game horizon keeps the concept composition. The remaining azimuth
    mirrors the plate so orbiting the camera never hits an empty back sky.
    """
    src = np.asarray(plate.convert("RGB"), dtype=np.float32)
    xs = (np.arange(width, dtype=np.float32) + 0.5) / width
    ys = (np.arange(height, dtype=np.float32) + 0.5) / height
    lon = xs * (math.pi * 2.0) - math.pi
    lat = math.pi * 0.5 - ys * math.pi
    lon_g, lat_g = np.meshgrid(lon, lat)

    center_lon = math.pi * 0.5
    cover = math.radians(200.0)
    delta = (lon_g - center_lon + math.pi) % (math.pi * 2.0) - math.pi
    # Mirror-wrap longitude so the far side continues the same sky painting.
    wrapped = np.abs(((delta / math.pi) + 1.0) % 2.0 - 1.0)
    u = wrapped
    # Plate top is zenith-adjacent sky; plate bottom is the ground strip.
    v = np.clip(0.5 - lat_g / math.radians(78.0) * 0.5, 0.0, 1.0)
    out = _sample_plate(src, u, v)

    nadir = np.clip((-lat_g - math.radians(8.0)) / math.radians(50.0), 0.0, 1.0)[..., None]
    ground = src[-12:].mean(axis=(0, 1))
    out = out * (1.0 - 0.62 * nadir) + ground * (0.62 * nadir)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


def cut_hud_icons() -> None:
    sheet = Image.open(CONCEPT / "ui" / "hud_defenses_and_supply_sheet.jpg").convert("RGBA")
    boxes = {
        "bldg_vanguard_bastion": (29, 260, 270, 498),
        "bldg_axiom_sentinel": (290, 260, 531, 498),
        "bldg_xenovir_spine": (552, 260, 793, 498),
        "bldg_axiom_supply_capacitor": (813, 260, 1054, 498),
        "bldg_xenovir_supply_node": (1074, 260, 1315, 498),
    }
    icon_dir = WEB / "icons"
    chrome_dir = WEB / "concept" / "ui" / "hud"
    icon_dir.mkdir(parents=True, exist_ok=True)
    chrome_dir.mkdir(parents=True, exist_ok=True)
    for name, box in boxes.items():
        crop = sheet.crop(box)
        save_png(crop, chrome_dir / f"{name}.png")
        # Square HUD icon: keep the framed plate crop, scaled for command tiles.
        icon = crop.resize((128, 128), Image.Resampling.LANCZOS)
        save_png(icon, icon_dir / f"{name}.png")

    # Keep the existing Vanguard supply depot icon, but also export a framed
    # HUD panel crop derived from the depot turnaround so supply tooltips match
    # the defenses sheet language.
    depot_src = CONCEPT / "buildings" / "turnarounds" / "vanguard_supply_depot_turnaround.jpg"
    if depot_src.exists():
        depot = Image.open(depot_src).convert("RGB")
        save_webp(depot_src, chrome_dir / "vanguard_supply_depot.webp")

    save_webp(CONCEPT / "ui" / "hud_defenses_and_supply_sheet.jpg", WEB / "concept" / "ui" / "hud_defenses_and_supply_sheet.webp")


def main() -> None:
    skies = {
        "mars": CONCEPT / "env" / "biome_mars_ares_prime_skybox.jpg",
        "preserve": CONCEPT / "env" / "biome_earth_preserve_skybox.jpg",
        "biobloom": CONCEPT / "env" / "biome_biobloom_trench_skybox.jpg",
    }
    for biome, src in skies.items():
        plate = Image.open(src)
        equirect = plate_to_equirect(plate)
        save_png(equirect, WEB / "textures" / "biomes" / f"{biome}_skybox.png")
        save_webp(src, WEB / "concept" / "env" / f"{src.stem}.webp")

    ui_plates = [
        CONCEPT / "ui" / "faction_select_axiom.jpg",
        CONCEPT / "ui" / "faction_select_vanguard.jpg",
        CONCEPT / "ui" / "faction_select_xenovir.jpg",
        CONCEPT / "ui" / "victory_defeat_axiom.jpg",
        CONCEPT / "ui" / "victory_defeat_vanguard.jpg",
    ]
    for src in ui_plates:
        save_webp(src, WEB / "concept" / "ui" / f"{src.stem}.webp")

    xenovir_outcome = Path("/opt/cursor/artifacts/assets/victory_defeat_xenovir.jpg")
    if xenovir_outcome.exists():
        save_webp(xenovir_outcome, WEB / "concept" / "ui" / "victory_defeat_xenovir.webp")

    cut_hud_icons()
    print("Wrote Wave 2 web assets")


if __name__ == "__main__":
    main()
