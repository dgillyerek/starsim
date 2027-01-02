#!/usr/bin/env python3
"""Cut flipbook frames from VFX concept plates and pack group atlases.

Concept plates under assets/concept/vfx are read-only. Each atlas is at most
1024x1024 and is stored as PNG so soft additive alpha survives packing.
Beam frames are rotated from bright-core endpoints so a stretched quad can
follow the shot.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from extract_plate_vfx import crop, key_color, key_glow, load, pad_square

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web-client" / "public" / "assets" / "vfx" / "atlases"
ATLAS = 1024


def as_image(rgba: np.ndarray) -> Image.Image:
    return Image.fromarray(rgba, "RGBA")


def boost_alpha(im: Image.Image, gain: float = 1.55) -> Image.Image:
    arr = np.asarray(im).copy()
    arr[..., 3] = np.clip(arr[..., 3].astype(np.float32) * gain, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def fit(im: Image.Image, width: int, height: int) -> Image.Image:
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    src = im.convert("RGBA")
    scale = min((width - 6) / max(1, src.width), (height - 6) / max(1, src.height))
    size = (max(1, int(src.width * scale)), max(1, int(src.height * scale)))
    src = src.resize(size, Image.Resampling.LANCZOS)
    canvas.alpha_composite(src, ((width - src.width) // 2, (height - src.height) // 2))
    return boost_alpha(canvas, 1.25)


def bright_endpoints(im: Image.Image) -> tuple[tuple[float, float], tuple[float, float]] | None:
    alpha = np.asarray(im.split()[-1]).astype(np.float32)
    luma = np.asarray(im.convert("L")).astype(np.float32)
    score = luma * (alpha / 255.0)
    thresh = max(40.0, float(np.percentile(score[score > 8], 82)) if np.any(score > 8) else 40.0)
    ys, xs = np.where(score >= thresh)
    if len(xs) < 8:
        ys, xs = np.where(alpha > 24)
    if len(xs) < 8:
        return None
    pts = np.stack([xs.astype(np.float32), ys.astype(np.float32)], axis=1)
    # Farthest pair among a subsample of bright pixels.
    step = max(1, len(pts) // 80)
    sample = pts[::step]
    best = 0.0
    a = sample[0]
    b = sample[-1]
    for i in range(len(sample)):
        delta = sample[i + 1 :] - sample[i]
        if len(delta) == 0:
            continue
        dist = np.sum(delta * delta, axis=1)
        j = int(np.argmax(dist))
        if dist[j] > best:
            best = float(dist[j])
            a = sample[i]
            b = sample[i + 1 + j]
    return (float(a[0]), float(a[1])), (float(b[0]), float(b[1]))


def align_beam(rgba: np.ndarray) -> Image.Image:
    im = as_image(rgba)
    ends = bright_endpoints(im)
    if ends is None:
        return im
    (x0, y0), (x1, y1) = ends
    # PIL rotate is counter-clockwise, and image Y grows downward, so the
    # image-space beam angle has to be applied with a positive sign.
    angle = math.degrees(math.atan2(y1 - y0, x1 - x0))
    rotated = im.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    arr = np.asarray(rotated)
    alpha = arr[..., 3]
    ys, xs = np.where(alpha > 12)
    if len(xs) > 8:
        pad = 6
        crop_box = (
            max(0, int(xs.min()) - pad),
            max(0, int(ys.min()) - pad),
            min(rotated.width, int(xs.max()) + pad + 1),
            min(rotated.height, int(ys.max()) + pad + 1),
        )
        rotated = rotated.crop(crop_box)
        arr = np.asarray(rotated)
    # Keep the heavier impact bloom on the right so a stretched quad runs muzzle -> hit.
    width = arr.shape[1]
    band = max(4, width // 6)
    left = float(arr[:, :band, 3].sum())
    right = float(arr[:, -band:, 3].sum())
    if left > right * 1.08:
        rotated = rotated.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return rotated


def reveal_frames(beam: Image.Image, count: int = 4) -> list[Image.Image]:
    width, height = beam.size
    frames = []
    for i in range(count):
        frac = 1.0 if i == 0 else 0.42 + 0.58 * (i / (count - 1))
        cut = max(8, int(width * frac))
        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        piece = beam.crop((0, 0, cut, height))
        canvas.alpha_composite(piece.convert("RGBA"), (0, 0))
        frames.append(canvas)
    return frames


class Packer:
    def __init__(self, name: str) -> None:
        self.name = name
        self.atlas = Image.new("RGBA", (ATLAS, ATLAS), (0, 0, 0, 0))
        self.frames: dict[str, list[int]] = {}
        self.x = 0
        self.y = 0
        self.row_h = 0

    def add(self, key: str, im: Image.Image) -> None:
        w, h = im.size
        if self.x + w > ATLAS:
            self.x = 0
            self.y += self.row_h
            self.row_h = 0
        if self.y + h > ATLAS:
            raise RuntimeError(f"{self.name} atlas overflow at {key}")
        self.atlas.alpha_composite(im.convert("RGBA"), (self.x, self.y))
        self.frames[key] = [self.x, self.y, w, h]
        self.x += w
        self.row_h = max(self.row_h, h)

    def save(self) -> dict:
        OUT.mkdir(parents=True, exist_ok=True)
        path = OUT / f"{self.name}.png"
        self.atlas.save(path, "PNG", optimize=True)
        print("wrote", self.name, "frames", len(self.frames), "bytes", path.stat().st_size)
        return {"atlas": f"/assets/vfx/atlases/{self.name}.png", "size": ATLAS, "frames": self.frames}


def keyed(plate: str, box: tuple[int, int, int, int], channel: str, thresh: float, other_max: float) -> np.ndarray:
    return key_color(crop(load(plate), box), channel=channel, thresh=thresh, other_max=other_max)


def drop_metal(im: Image.Image) -> Image.Image:
    """Clear leftover unit armor so shield and dome cuts stay energy-only."""
    arr = np.asarray(im.convert("RGBA")).copy()
    rgb = arr[..., :3].astype(np.float32)
    sat = rgb.max(axis=2) - rgb.min(axis=2)
    y = rgb.mean(axis=2)
    metal = (sat < 34.0) & (y < 175.0)
    arr[..., 3] = np.where(metal, 0, arr[..., 3])
    return Image.fromarray(arr, "RGBA")


def keep_rim(im: Image.Image, inner: float = 0.62) -> Image.Image:
    """Keep the outer Faraday rim and drop the unit sitting in the dome center."""
    arr = np.asarray(im.convert("RGBA")).copy()
    h, w = arr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    nx = (xx - (w - 1) * 0.5) / max(1.0, w * 0.5)
    ny = (yy - (h - 1) * 0.5) / max(1.0, h * 0.5)
    radius = np.sqrt(nx * nx + ny * ny)
    fade = np.clip((radius - inner) / 0.12, 0.0, 1.0)
    arr[..., 3] = (arr[..., 3].astype(np.float32) * fade).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def main() -> None:
    v12 = "vanguard_t12_vfx.jpg"
    at3 = "axiom_t3_vfx.jpg"
    tur = "turrets_vfx_combat.jpg"
    vt3 = "vanguard_t3_vfx.jpg"

    vanguard = Packer("vanguard")
    vanguard.add("rangerMuzzle", fit(as_image(keyed(v12, (355, 375, 455, 465), "warm", 18, 70)), 192, 192))
    vanguard.add("aegisMuzzle", fit(as_image(keyed(v12, (720, 410, 850, 520), "warm", 18, 70)), 192, 192))
    # Same cyan key as the existing plate cut: rim glow stays, unit metal drops.
    shield = drop_metal(as_image(keyed(v12, (610, 210, 880, 650), "cyan", 22, 48)))
    vanguard.add("aegisShield", fit(shield, 320, 320))
    vanguard.add("aegisSpread0", fit(pad_square(keyed(v12, (820, 430, 1120, 640), "warm", 14, 50), 384), 256, 192))
    ranger = align_beam(keyed(v12, (400, 390, 560, 500), "warm", 14, 50))
    for i, frame in enumerate(reveal_frames(ranger)):
        vanguard.add(f"rangerTracer{i}", fit(frame, 256, 96))
    for i, frame in enumerate(reveal_frames(align_beam(keyed(v12, (860, 450, 1120, 620), "warm", 14, 50)), 3), start=1):
        vanguard.add(f"aegisSpread{i}", fit(frame, 192, 96))
    valk = align_beam(keyed(v12, (1160, 250, 1340, 460), "cyan", 24, 50))
    for i, frame in enumerate(reveal_frames(valk)):
        vanguard.add(f"valkBeam{i}", fit(frame, 320, 128))

    axiom = Packer("axiom_t3")
    dome = drop_metal(as_image(keyed(at3, (470, 130, 910, 570), "cyan", 18, 40)))
    axiom.add("sanctuaryDome", fit(dome, 320, 320))
    axiom.add("obeliskImpact", fit(as_image(key_glow(crop(load(at3), (230, 490, 520, 730)), luma_lo=50, luma_hi=180, keep_dark_cracks=True)), 256, 256))
    rings = as_image(key_glow(crop(load(at3), (850, 490, 1300, 720)), luma_lo=45, luma_hi=170))
    axiom.add("weaverRings", fit(rings, 384, 192))
    axiom.add("weaverBlade", fit(as_image(keyed(at3, (980, 350, 1200, 530), "cyan", 18, 45)), 192, 192))
    obelisk = align_beam(keyed(at3, (180, 240, 430, 640), "cyan", 18, 45))
    for i, frame in enumerate(reveal_frames(obelisk)):
        axiom.add(f"obeliskBeam{i}", fit(frame, 320, 160))
    for i, frame in enumerate(reveal_frames(align_beam(keyed(at3, (980, 350, 1220, 540), "cyan", 16, 42)), 3)):
        axiom.add(f"weaverArc{i}", fit(frame, 192, 96))

    turrets = Packer("turrets")
    turrets.add("bastionMuzzle", fit(pad_square(key_glow(crop(load(tur), (300, 270, 490, 430)), luma_lo=70, luma_hi=190), 256), 192, 192))
    turrets.add("bastionImpact", fit(pad_square(key_glow(crop(load(tur), (370, 490, 570, 670)), luma_lo=50, luma_hi=180, keep_dark_cracks=True), 384), 256, 256))
    turrets.add("sentinelImpact", fit(pad_square(key_glow(crop(load(tur), (750, 550, 980, 730)), luma_lo=50, luma_hi=180, keep_dark_cracks=True), 384), 256, 256))
    turrets.add("spineImpact", fit(pad_square(key_glow(crop(load(tur), (900, 450, 1140, 640)), luma_lo=45, luma_hi=170), 384), 256, 256))
    turrets.add("spinePlasma", fit(pad_square(keyed(tur, (860, 170, 1120, 530), "magenta", 16, 40), 384), 256, 256))
    for i, frame in enumerate(reveal_frames(align_beam(keyed(tur, (360, 310, 640, 530), "warm", 20, 50)))):
        turrets.add(f"bastionBeam{i}", fit(frame, 320, 128))
    for i, frame in enumerate(reveal_frames(align_beam(keyed(tur, (680, 170, 880, 650), "cyan", 18, 45)))):
        turrets.add(f"sentinelBeam{i}", fit(frame, 320, 160))
    for i, frame in enumerate(reveal_frames(align_beam(keyed(tur, (900, 180, 1180, 420), "magenta", 14, 38)), 3)):
        turrets.add(f"spineShot{i}", fit(frame, 192, 96))

    vanguard_t3 = Packer("vanguard_t3")
    dome = keep_rim(drop_metal(as_image(keyed(vt3, (820, 120, 1320, 660), "warm", 14, 42))))
    vanguard_t3.add("argusDome", fit(dome, 384, 384))
    vanguard_t3.add("argusMuzzle", fit(as_image(keyed(vt3, (760, 340, 940, 520), "warm", 16, 55)), 192, 192))
    vanguard_t3.add("vulcanMuzzle", fit(as_image(key_glow(crop(load(vt3), (330, 90, 540, 240)), luma_lo=70, luma_hi=190)), 192, 192))
    vanguard_t3.add("vulcanSmoke", fit(as_image(key_glow(crop(load(vt3), (420, 130, 730, 440)), luma_lo=48, luma_hi=160)), 256, 256))
    vanguard_t3.add("vulcanFire", fit(as_image(key_glow(crop(load(vt3), (500, 360, 800, 640)), luma_lo=50, luma_hi=180)), 256, 256))
    vanguard_t3.add(
        "vulcanImpact",
        fit(as_image(key_glow(crop(load(vt3), (450, 330, 890, 710)), luma_lo=42, luma_hi=170, keep_dark_cracks=True)), 320, 320),
    )
    vulcan = align_beam(key_glow(crop(load(vt3), (300, 80, 560, 280)), luma_lo=60, luma_hi=190))
    for i, frame in enumerate(reveal_frames(vulcan)):
        vanguard_t3.add(f"vulcanTracer{i}", fit(frame, 256, 96))

    # Drop previous lossy webp packs so the runtime loads the PNG atlases.
    for stale in OUT.glob("*.webp"):
        stale.unlink()

    manifest = {
        "vanguard": vanguard.save(),
        "axiom_t3": axiom.save(),
        "turrets": turrets.save(),
        "vanguard_t3": vanguard_t3.save(),
    }
    (OUT / "atlases.json").write_text(json.dumps(manifest, indent=2))
    total = sum(p.stat().st_size for p in OUT.glob("*.png"))
    print("total atlas bytes", total)


if __name__ == "__main__":
    main()
