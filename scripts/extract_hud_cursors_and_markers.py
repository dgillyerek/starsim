#!/usr/bin/env python3
"""Cut StarSim HUD cursors and in-world markers from the concept sheet.

Reads assets/concept/ui/hud_cursors_and_markers_sheet.jpg (never writes there)
and writes derived PNGs under web-client/public/assets/ui/.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
SHEET = ROOT / "assets/concept/ui/hud_cursors_and_markers_sheet.jpg"
CURSOR_DIR = ROOT / "web-client/public/assets/ui/cursors"
MARKER_DIR = ROOT / "web-client/public/assets/ui/markers"

# Search windows around each plate element (x0, y0, x1, y1) on the 1344x756 sheet.
CURSOR_WINDOWS = {
    "select": (90, 120, 250, 310),
    "attack": (280, 120, 460, 310),
    "move": (490, 120, 655, 310),
    "harvest": (680, 120, 865, 310),
    "patrol": (885, 120, 1060, 310),
    "forbid": (1085, 120, 1260, 310),
}

MARKER_WINDOWS = {
    "rally_vanguard": (50, 360, 290, 690),
    "rally_axiom": (300, 360, 545, 690),
    "rally_xenovir": (545, 360, 800, 690),
    "ping_attack": (800, 360, 1045, 690),
    "ping_move": (1040, 360, 1300, 690),
}

CURSOR_1X = 64
CURSOR_2X = 128


def sample_bg(im: Image.Image) -> tuple[float, float, float]:
    px = im.load()
    w, h = im.size
    samples = [
        px[2, 2],
        px[w - 3, 2],
        px[2, h - 3],
        px[w - 3, h - 3],
        px[w // 2, 4],
        px[4, h // 2],
    ]
    n = float(len(samples))
    return (
        sum(p[0] for p in samples) / n,
        sum(p[1] for p in samples) / n,
        sum(p[2] for p in samples) / n,
    )


def flood_background(src: Image.Image, bg: tuple[float, float, float], tol: float) -> list[list[bool]]:
    """Mark studio-slate pixels connected to the crop border."""
    w, h = src.size
    px = src.load()
    br, bgc, bb = bg
    seen = [[False] * w for _ in range(h)]
    stack: list[tuple[int, int]] = []

    def is_bg(x: int, y: int) -> bool:
        r, g, b = px[x, y]
        dist = abs(r - br) + abs(g - bgc) + abs(b - bb)
        lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
        chroma = max(r, g, b) - min(r, g, b)
        return dist <= tol and chroma < 18 and lum < 62

    for x in range(w):
        stack.append((x, 0))
        stack.append((x, h - 1))
    for y in range(h):
        stack.append((0, y))
        stack.append((w - 1, y))
    while stack:
        x, y = stack.pop()
        if x < 0 or y < 0 or x >= w or y >= h or seen[y][x]:
            continue
        if not is_bg(x, y):
            continue
        seen[y][x] = True
        stack.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
    return seen


def key_rgba(
    crop: Image.Image,
    bg: tuple[float, float, float],
    glow: bool,
    suppress_halo: bool = True,
) -> Image.Image:
    """Soft-key the studio slate, recovering foreground color from JPEG composite."""
    src = crop.convert("RGB")
    w, h = src.size
    sp = src.load()
    flooded = flood_background(src, bg, 28.0 if glow else 24.0)
    out = Image.new("RGBA", (w, h))
    dp = out.load()
    br, bgc, bb = bg
    bg_lum = 0.2126 * br + 0.7152 * bgc + 0.0722 * bb

    for y in range(h):
        for x in range(w):
            r, g, b = sp[x, y]
            dist = abs(r - br) + abs(g - bgc) + abs(b - bb)
            lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
            chroma = max(r, g, b) - min(r, g, b)
            lift = max(0.0, lum - bg_lum)
            # Distance from background plus a chroma/luma lift so dark metal survives.
            score = dist + lift * 0.7 + chroma * 0.45
            lo = 12.0 if glow else 14.0
            hi = 42.0 if glow else 36.0
            if flooded[y][x] and score < hi + 8:
                a = 0.0 if score <= lo else ((score - lo) / (hi - lo)) * 0.35
            elif score <= lo:
                a = 0.0
            elif score >= hi:
                a = 1.0
            else:
                t = (score - lo) / (hi - lo)
                a = t * t * (3.0 - 2.0 * t)
            # Kill muddy JPEG fringe that is barely above the slate.
            if a < 0.92 and dist < 18 and chroma < 12 and lift < 8:
                a *= 0.25
            if a <= 0.01:
                dp[x, y] = (0, 0, 0, 0)
                continue
            # Keep plate RGB so the cut matches the sheet; alpha carries the key.
            dp[x, y] = (r, g, b, int(max(0, min(255, round(a * 255)))))
    if glow and suppress_halo:
        out = suppress_dark_halo(out, src, bg)
    # Gentle edge cleanup without eating glow.
    rgb = out.convert("RGB")
    alpha = out.getchannel("A").filter(ImageFilter.GaussianBlur(radius=0.55 if glow else 0.35))
    keyed = rgb.convert("RGBA")
    keyed.putalpha(alpha)
    return keyed


def suppress_dark_halo(keyed: Image.Image, src: Image.Image, bg: tuple[float, float, float]) -> Image.Image:
    """Drop muddy slate-tinted glow fringe while keeping metal, crystal, and bright bloom."""
    w, h = keyed.size
    kp = keyed.load()
    sp = src.load()
    br, bgc, bb = bg
    bg_lum = 0.2126 * br + 0.7152 * bgc + 0.0722 * bb

    solid = [[False] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            r, g, b, a = kp[x, y]
            if a < 40:
                continue
            lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
            chroma = max(r, g, b) - min(r, g, b)
            if lum >= 62 or (lum >= 44 and chroma >= 18):
                solid[y][x] = True

    dil = [[False] * w for _ in range(h)]
    rad = 5
    for y in range(h):
        for x in range(w):
            if not solid[y][x]:
                continue
            for oy in range(-rad, rad + 1):
                yy = y + oy
                if yy < 0 or yy >= h:
                    continue
                for ox in range(-rad, rad + 1):
                    xx = x + ox
                    if 0 <= xx < w:
                        dil[yy][xx] = True

    out = keyed.copy()
    dp = out.load()
    for y in range(h):
        for x in range(w):
            r, g, b, a = dp[x, y]
            if a == 0 or dil[y][x]:
                continue
            sr, sg, sb = sp[x, y]
            lum = 0.2126 * sr + 0.7152 * sg + 0.0722 * sb
            lift = lum - bg_lum
            chroma = max(sr, sg, sb) - min(sr, sg, sb)
            # Outside the solid silhouette, only keep luminous or chromatic bloom.
            if lift < 5 and chroma < 12:
                dp[x, y] = (0, 0, 0, 0)
                continue
            glow_a = max(0.0, min(1.0, (lift - 2.0) / 24.0))
            glow_a = max(glow_a, max(0.0, min(1.0, (chroma - 8.0) / 28.0)))
            new_a = int(round(min(a / 255.0, glow_a) * 255))
            if new_a < 8:
                dp[x, y] = (0, 0, 0, 0)
            else:
                dp[x, y] = (r, g, b, new_a)
    return out


def opaque_bbox(im: Image.Image, thresh: int = 18) -> tuple[int, int, int, int]:
    a = im.getchannel("A")
    w, h = im.size
    px = a.load()
    minx, miny, maxx, maxy = w, h, -1, -1
    for y in range(h):
        for x in range(w):
            if px[x, y] >= thresh:
                if x < minx:
                    minx = x
                if y < miny:
                    miny = y
                if x > maxx:
                    maxx = x
                if y > maxy:
                    maxy = y
    if maxx < 0:
        return (0, 0, w, h)
    return (minx, miny, maxx + 1, maxy + 1)


def pad_box(box: tuple[int, int, int, int], pad: int, w: int, h: int) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = box
    return (max(0, x0 - pad), max(0, y0 - pad), min(w, x1 + pad), min(h, y1 + pad))


def fit_square(im: Image.Image, size: int, margin: int) -> Image.Image:
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    inner = size - margin * 2
    scale = min(inner / im.size[0], inner / im.size[1])
    nw = max(1, int(round(im.size[0] * scale)))
    nh = max(1, int(round(im.size[1] * scale)))
    resized = im.resize((nw, nh), Image.Resampling.LANCZOS)
    ox = (size - nw) // 2
    oy = (size - nh) // 2
    canvas.paste(resized, (ox, oy), resized)
    return canvas, scale, ox, oy


def hotspot_select(im: Image.Image) -> tuple[int, int]:
    a = im.getchannel("A")
    w, h = im.size
    px = a.load()
    best = None
    best_score = 1e9
    for y in range(h):
        for x in range(w):
            if px[x, y] < 160:
                continue
            score = x * 1.15 + y
            if score < best_score:
                best_score = score
                best = (x, y)
    return best or (2, 2)


def hotspot_patrol(im: Image.Image) -> tuple[int, int]:
    a = im.getchannel("A")
    w, h = im.size
    px = a.load()
    best = None
    best_score = -1e9
    for y in range(h):
        for x in range(w):
            if px[x, y] < 160:
                continue
            score = x * 1.2 - y * 0.15
            if score > best_score:
                best_score = score
                best = (x, y)
    return best or (w - 3, h // 3)


def hotspot_center(im: Image.Image) -> tuple[int, int]:
    box = opaque_bbox(im, 80)
    return ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)


def extract_cursor(sheet: Image.Image, name: str, window: tuple[int, int, int, int], bg) -> dict:
    crop = sheet.crop(window)
    keyed = key_rgba(crop, bg, glow=True, suppress_halo=False)
    box = pad_box(opaque_bbox(keyed, 12), 8, keyed.size[0], keyed.size[1])
    tight = keyed.crop(box)

    # Keep near-native plate resolution so the cut stays faithful, then derive 1x/2x.
    native = tight
    if max(native.size) > CURSOR_2X:
        scale = CURSOR_2X / max(native.size)
        native = native.resize(
            (max(1, int(round(native.size[0] * scale))), max(1, int(round(native.size[1] * scale)))),
            Image.Resampling.LANCZOS,
        )
    c2 = Image.new("RGBA", (CURSOR_2X, CURSOR_2X), (0, 0, 0, 0))
    ox2 = (CURSOR_2X - native.size[0]) // 2
    oy2 = (CURSOR_2X - native.size[1]) // 2
    c2.paste(native, (ox2, oy2), native)
    c1 = c2.resize((CURSOR_1X, CURSOR_1X), Image.Resampling.LANCZOS)

    if name == "select":
        hx, hy = hotspot_select(c1)
        hx2, hy2 = hotspot_select(c2)
    elif name == "patrol":
        hx, hy = hotspot_patrol(c1)
        hx2, hy2 = hotspot_patrol(c2)
    else:
        hx, hy = hotspot_center(c1)
        hx2, hy2 = hotspot_center(c2)

    CURSOR_DIR.mkdir(parents=True, exist_ok=True)
    c1.save(CURSOR_DIR / f"{name}.png")
    c2.save(CURSOR_DIR / f"{name}@2x.png")
    return {
        "name": name,
        "hotspot": [hx, hy],
        "hotspot2x": [hx2, hy2],
        "size": CURSOR_1X,
        "size2x": CURSOR_2X,
    }


def extract_marker(sheet: Image.Image, name: str, window: tuple[int, int, int, int], bg) -> None:
    crop = sheet.crop(window)
    keyed = key_rgba(crop, bg, glow=True, suppress_halo=True)
    box = pad_box(opaque_bbox(keyed, 12), 10, keyed.size[0], keyed.size[1])
    tight = keyed.crop(box)
    # Keep native plate resolution; also write a 2x upscale for HiDPI sprites.
    MARKER_DIR.mkdir(parents=True, exist_ok=True)
    tight.save(MARKER_DIR / f"{name}.png")
    up = tight.resize((tight.size[0] * 2, tight.size[1] * 2), Image.Resampling.LANCZOS)
    up.save(MARKER_DIR / f"{name}@2x.png")


def main() -> None:
    sheet = Image.open(SHEET).convert("RGB")
    bg = sample_bg(sheet)
    manifest = {"background": [round(c, 2) for c in bg], "cursors": {}}
    for name, window in CURSOR_WINDOWS.items():
        manifest["cursors"][name] = extract_cursor(sheet, name, window, bg)
        print("cursor", name, manifest["cursors"][name])
    for name, window in MARKER_WINDOWS.items():
        extract_marker(sheet, name, window, bg)
        print("marker", name)
    (CURSOR_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print("wrote", CURSOR_DIR)
    print("wrote", MARKER_DIR)


if __name__ == "__main__":
    main()
