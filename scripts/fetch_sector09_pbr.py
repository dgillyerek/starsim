"""Fetch real CC0 2K photogrammetry PBR texture sets from Poly Haven / ambientCG
and harmonize them for Sector 09 (both WebGL Three.js and Unreal Engine 5.9).

Outputs:
  - assets/textures/raw_pbr/<slug>/  (downloaded source archives/maps)
  - web-client/public/assets/textures/sector09/<slug>_{albedo,normal,roughness}.png
  - unreal-client/Content/Textures/Sector09/<slug>_{albedo,normal_dx,roughness,disp}.png
  - web-client/public/assets/textures/sector09/sector09_splat.png
  - web-client/public/assets/textures/sector09/sector09_macro.png
"""

from __future__ import annotations

import io
import json
import math
import os
import sys
import urllib.error
import urllib.request
import zipfile
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RAW_DIR = os.path.join(REPO_ROOT, "assets", "textures", "raw_pbr")
WEB_TEX_DIR = os.path.join(REPO_ROOT, "web-client", "public", "assets", "textures", "sector09")
UE_TEX_DIR = os.path.join(REPO_ROOT, "unreal-client", "Content", "Textures", "Sector09")

os.makedirs(RAW_DIR, exist_ok=True)
os.makedirs(WEB_TEX_DIR, exist_ok=True)
os.makedirs(UE_TEX_DIR, exist_ok=True)

HEADERS = {"User-Agent": "StarSimAssetPipeline/1.0 (+https://github.com/starsim)"}

# Preferred Poly Haven asset IDs (checked dynamically against /assets?type=textures,
# with keyword search fallback and ambientCG fallback).
TEXTURE_SPECS: Dict[str, dict] = {
    "basalt_cliff": {
        "ph_candidates": ["rock_face_03", "cliff_side", "dark_rock", "rock_wall_04", "cracked_dark_rock", "slate_rock_wall"],
        "ph_keywords": ["cliff", "basalt", "rock_face", "rock_wall", "slate"],
        "acg_keywords": ["Rock030", "Rock051", "Rock035", "Rock020"],
        "target_size": 2048,
        "tint_rgb": (0.48, 0.50, 0.56),  # dark slate-charcoal basalt
        "sat": 0.42,
        "brightness": 0.72,
        "contrast": 1.28,
        "rough_scale": 1.05,
        "rough_bias": 0.04,
        "normal_strength": 1.35,
    },
    "volcanic_dirt": {
        "ph_candidates": ["gravel_embedded_concrete", "asphalt_pit_lane", "gravelly_sand", "brown_mud_03", "red_dirt_mud_01"],
        "ph_keywords": ["gravel", "scree", "dirt", "mud", "sand"],
        "acg_keywords": ["Ground037", "Ground054", "Ground048", "Ground029"],
        "target_size": 2048,
        "tint_rgb": (0.76, 0.66, 0.56),  # warm dusty volcanic umber-taupe earth matching concept
        "sat": 0.36,
        "brightness": 0.84,
        "contrast": 1.24,
        "rough_scale": 1.04,
        "rough_bias": 0.06,
        "normal_strength": 1.38,
    },
    "plateau_plate": {
        "ph_candidates": ["concrete_floor_worn_001", "concrete_floor_02", "concrete_wall_008", "concrete_layers_02", "asphalt_02"],
        "ph_keywords": ["concrete_floor", "concrete_wall", "concrete_layers", "asphalt"],
        "acg_keywords": ["Concrete034", "Concrete042A", "Concrete031", "Concrete022"],
        "target_size": 2048,
        "tint_rgb": (0.68, 0.71, 0.76),  # crisp weathered aerospace concrete (lifted midtones)
        "sat": 0.22,
        "brightness": 0.88,
        "contrast": 1.22,
        "rough_scale": 0.98,
        "rough_bias": 0.04,
        "normal_strength": 1.15,
    },
    "basin_deck": {
        "ph_candidates": ["concrete_floor_02", "industrial_concrete_floor", "worn_concrete_floor", "metal_plate_02", "factory_concrete"],
        "ph_keywords": ["concrete_floor", "metal_plate", "asphalt", "concrete"],
        "acg_keywords": ["MetalPlates006", "MetalPlates013", "Concrete022", "Concrete019"],
        "target_size": 2048,
        "tint_rgb": (0.60, 0.67, 0.76),  # cool dark blue-slate armored deck (lifted contrast)
        "sat": 0.32,
        "brightness": 0.80,
        "contrast": 1.28,
        "rough_scale": 0.86,
        "rough_bias": -0.04,
        "normal_strength": 1.28,
    },
    "ramp_grate": {
        "ph_candidates": ["metal_plate", "rusty_metal_grid", "corrugated_iron_02", "metal_grate", "diamond_plate"],
        "ph_keywords": ["metal_plate", "grate", "grid", "diamond", "corrugated"],
        "acg_keywords": ["DiamondPlate008C", "Metal034", "MetalPlates001", "Grate001"],
        "target_size": 2048,
        "tint_rgb": (0.86, 0.90, 0.95),  # bright brushed worn steel bar grating
        "sat": 0.18,
        "brightness": 1.05,
        "contrast": 1.25,
        "rough_scale": 0.78,
        "rough_bias": -0.08,
        "normal_strength": 1.35,
    },
    "struct_concrete": {
        "ph_candidates": ["concrete_wall_008", "concrete_wall_004", "concrete_wall_007", "weathered_planks_concrete", "raw_concrete"],
        "ph_keywords": ["concrete_wall", "concrete_layers", "raw_concrete", "brutalist"],
        "acg_keywords": ["Concrete030", "Concrete024", "Concrete012", "Concrete016"],
        "target_size": 2048,
        "tint_rgb": (0.68, 0.72, 0.76),  # weathered architectural concrete
        "sat": 0.22,
        "brightness": 0.82,
        "contrast": 1.15,
        "rough_scale": 1.0,
        "rough_bias": 0.05,
        "normal_strength": 1.15,
    },
    "struct_steel": {
        "ph_candidates": ["brushed_concrete_02", "rusty_metal_02", "metal_plate_02", "dark_metal", "painted_metal_shutter"],
        "ph_keywords": ["metal_plate", "painted_metal", "rusty_metal", "metal_shutter", "iron"],
        "acg_keywords": ["Metal032", "Metal038", "Metal009", "Metal027"],
        "target_size": 2048,
        "tint_rgb": (0.58, 0.63, 0.70),  # dark gunmetal armored steel
        "sat": 0.28,
        "brightness": 0.70,
        "contrast": 1.22,
        "rough_scale": 0.86,
        "rough_bias": -0.05,
        "normal_strength": 1.10,
    },
}


def http_get_bytes(url: str, timeout: int = 45) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def http_get_json(url: str, timeout: int = 30) -> dict:
    return json.loads(http_get_bytes(url, timeout=timeout).decode("utf-8"))


def pick_polyhaven_asset(catalog: dict, spec: dict) -> Optional[str]:
    for cand in spec["ph_candidates"]:
        if cand in catalog:
            return cand
    # Score remaining assets by keyword match
    best_id = None
    best_score = 0
    for asset_id, meta in catalog.items():
        hay = (asset_id + " " + " ".join(meta.get("tags", [])) + " " + meta.get("name", "")).lower()
        score = 0
        for idx, kw in enumerate(spec["ph_keywords"]):
            if kw in hay:
                score += (len(spec["ph_keywords"]) - idx) * 2
        if score > best_score:
            best_score = score
            best_id = asset_id
    return best_id if best_score > 0 else None


def download_polyhaven_set(asset_id: str, dst_dir: str) -> Dict[str, str]:
    """Download 2k Diffuse, Normal (GL), Roughness, Displacement maps from Poly Haven."""
    os.makedirs(dst_dir, exist_ok=True)
    meta_path = os.path.join(dst_dir, "_source.json")
    files = http_get_json(f"https://api.polyhaven.com/files/{asset_id}")

    wanted = {
        "albedo": ("Diffuse", "diff", "Color", "Albedo"),
        "normal": ("nor_gl", "Normal"),
        "normal_dx": ("nor_dx",),
        "roughness": ("Rough", "rough"),
        "disp": ("Displacement", "disp", "Height"),
        "ao": ("AO", "ao"),
    }
    saved: Dict[str, str] = {}

    for role, keys in wanted.items():
        node = None
        for k in keys:
            if k in files:
                node = files[k]
                break
        if not isinstance(node, dict):
            continue
        res_node = node.get("2k") or node.get("1k") or node.get("4k")
        if not isinstance(res_node, dict):
            continue
        # Prefer jpg for speed/size on albedo/rough/disp, png on normal
        fmts = ("png", "jpg") if role in ("normal", "normal_dx") else ("jpg", "png")
        url = None
        ext = "png"
        for fmt in fmts:
            if fmt in res_node and isinstance(res_node[fmt], dict) and "url" in res_node[fmt]:
                url = res_node[fmt]["url"]
                ext = fmt
                break
        if not url:
            continue
        out_path = os.path.join(dst_dir, f"{role}.{ext}")
        if not os.path.isfile(out_path) or os.path.getsize(out_path) < 1000:
            print(f"    [DL] {asset_id} {role} -> {os.path.basename(out_path)}", flush=True)
            data = http_get_bytes(url, timeout=90)
            with open(out_path, "wb") as f:
                f.write(data)
        saved[role] = out_path

    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump({"provider": "polyhaven", "asset_id": asset_id, "files": saved}, f, indent=2)
    return saved


def download_ambientcg_set(asset_ids: List[str], dst_dir: str) -> Dict[str, str]:
    """Fallback downloader using ambientCG 2K-JPG zip packages."""
    os.makedirs(dst_dir, exist_ok=True)
    for asset_id in asset_ids:
        url = f"https://ambientCG.com/get?file={asset_id}_2K-JPG.zip"
        try:
            print(f"    [DL] ambientCG {asset_id}_2K-JPG.zip", flush=True)
            raw = http_get_bytes(url, timeout=120)
            if raw[:2] != b"PK":
                continue
            saved: Dict[str, str] = {}
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                for info in zf.infolist():
                    low = info.filename.lower()
                    role = None
                    if "_color." in low:
                        role = "albedo"
                    elif "_normalgl." in low:
                        role = "normal"
                    elif "_normaldx." in low:
                        role = "normal_dx"
                    elif "_roughness." in low:
                        role = "roughness"
                    elif "_displacement." in low:
                        role = "disp"
                    elif "_ambientocclusion." in low:
                        role = "ao"
                    if not role:
                        continue
                    ext = os.path.splitext(info.filename)[1].lstrip(".") or "jpg"
                    out_path = os.path.join(dst_dir, f"{role}.{ext}")
                    with open(out_path, "wb") as f:
                        f.write(zf.read(info))
                    saved[role] = out_path
            if "albedo" in saved and ("normal" in saved or "normal_dx" in saved):
                with open(os.path.join(dst_dir, "_source.json"), "w", encoding="utf-8") as f:
                    json.dump({"provider": "ambientcg", "asset_id": asset_id, "files": saved}, f, indent=2)
                return saved
        except Exception as exc:
            print(f"    [WARN] ambientCG {asset_id} failed: {exc}", flush=True)
    return {}


def load_rgb_f32(path: str, size: int) -> np.ndarray:
    img = Image.open(path).convert("RGB")
    if img.size != (size, size):
        img = img.resize((size, size), Image.Resampling.LANCZOS)
    return np.asarray(img, dtype=np.float32) / 255.0


def load_gray_f32(path: str, size: int) -> np.ndarray:
    img = Image.open(path).convert("L")
    if img.size != (size, size):
        img = img.resize((size, size), Image.Resampling.LANCZOS)
    return np.asarray(img, dtype=np.float32) / 255.0


def save_rgb_png(arr: np.ndarray, path: str) -> None:
    u8 = np.clip(arr * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
    Image.fromarray(u8, mode="RGB").save(path, optimize=True)


def save_rgba_png(arr: np.ndarray, path: str) -> None:
    u8 = np.clip(arr * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
    Image.fromarray(u8, mode="RGBA").save(path, optimize=True)


def scale_normal_strength(normal_rgb: np.ndarray, strength: float) -> np.ndarray:
    n = normal_rgb * 2.0 - 1.0
    n[:, :, 0] *= strength
    n[:, :, 1] *= strength
    length = np.sqrt(np.maximum(1e-6, np.sum(n * n, axis=-1, keepdims=True)))
    n = n / length
    return np.clip(n * 0.5 + 0.5, 0.0, 1.0)


def flip_normal_green(normal_rgb: np.ndarray) -> np.ndarray:
    out = normal_rgb.copy()
    out[:, :, 1] = 1.0 - out[:, :, 1]
    return out


def harmonize_set(slug: str, raw_files: Dict[str, str], spec: dict) -> None:
    size = spec["target_size"]
    albedo = load_rgb_f32(raw_files["albedo"], size)

    # Optional AO crevice multiplication into albedo for richer macro depth
    if "ao" in raw_files:
        ao = load_gray_f32(raw_files["ao"], size)
        albedo = albedo * (0.68 + 0.32 * ao[:, :, None])

    # Grade albedo toward Sector 09 cool twilight basalt-industrial palette
    luma = (albedo[:, :, 0] * 0.2126 + albedo[:, :, 1] * 0.7152 + albedo[:, :, 2] * 0.0722)[:, :, None]
    albedo = luma + (albedo - luma) * spec["sat"]
    # Normalize mean luminance slightly so all scanned sets sit consistently under ACES
    mean_l = float(np.mean(luma))
    if mean_l > 0.02:
        norm_gain = np.clip(0.38 / mean_l, 0.45, 2.2)
        albedo = albedo * (0.55 + 0.45 * norm_gain)
    albedo = (albedo - 0.35) * spec["contrast"] + 0.35
    albedo = np.clip(albedo, 0.02, 0.98)
    tint = np.array(spec["tint_rgb"], dtype=np.float32)[None, None, :]
    albedo = np.clip(albedo * tint * spec["brightness"] * 1.45, 0.02, 0.96)

    # Roughness
    if "roughness" in raw_files:
        rough = load_gray_f32(raw_files["roughness"], size)
    else:
        rough = 1.0 - np.clip(luma[:, :, 0], 0.0, 1.0)
    rough = np.clip(rough * spec["rough_scale"] + spec["rough_bias"], 0.18, 0.98)
    rough_rgb = np.repeat(rough[:, :, None], 3, axis=2)

    # Normal (OpenGL +Y for WebGL/Blender, DirectX -Y for UE 5.9)
    if "normal" in raw_files:
        normal_gl = load_rgb_f32(raw_files["normal"], size)
    elif "normal_dx" in raw_files:
        normal_gl = flip_normal_green(load_rgb_f32(raw_files["normal_dx"], size))
    else:
        normal_gl = np.ones((size, size, 3), dtype=np.float32) * np.array([0.5, 0.5, 1.0], dtype=np.float32)
    normal_gl = scale_normal_strength(normal_gl, spec["normal_strength"])
    normal_dx = flip_normal_green(normal_gl)

    # Hybrid photogrammetry steel-bar grating generator for ramp_grate (bright metallic bars + dark open slots)
    if slug == "ramp_grate":
        yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
        bar_pitch_x = 64.0
        bx = np.mod(xx, bar_pitch_x)
        bar_mask = smoothstep(8.0, 13.0, bx) * (1.0 - smoothstep(42.0, 47.0, bx))
        runner_y = np.mod(yy, 256.0)
        runner_mask = 1.0 - smoothstep(14.0, 22.0, np.minimum(runner_y, 256.0 - runner_y))
        cross_y = np.mod(yy, 32.0)
        cross_mask = smoothstep(4.0, 7.0, cross_y) * (1.0 - smoothstep(13.0, 16.0, cross_y)) * 0.65
        metal_mask = np.clip(np.maximum(np.maximum(bar_mask, runner_mask), cross_mask), 0.0, 1.0)
        edge_hi = (smoothstep(10.0, 14.0, bx) * (1.0 - smoothstep(14.0, 19.0, bx))) + (
            smoothstep(36.0, 41.0, bx) * (1.0 - smoothstep(41.0, 45.0, bx))
        )
        steel_surf = np.clip(albedo * 1.15 + 0.14 + edge_hi[:, :, None] * 0.16, 0.22, 0.88)
        slot_col = np.array([0.055, 0.065, 0.080], dtype=np.float32)[None, None, :]
        albedo = slot_col * (1.0 - metal_mask[:, :, None]) + steel_surf * metal_mask[:, :, None]
        rough = np.clip(0.95 * (1.0 - metal_mask) + (0.30 + rough * 0.22) * metal_mask - edge_hi * 0.08, 0.22, 0.96)
        rough_rgb = np.repeat(rough[:, :, None], 3, axis=2)
        h_map = 0.05 + metal_mask * 0.78 + edge_hi * 0.12
        dx_g = (np.roll(h_map, -1, axis=1) - np.roll(h_map, 1, axis=1)) * 4.5
        dy_g = (np.roll(h_map, -1, axis=0) - np.roll(h_map, 1, axis=0)) * 4.5
        nz_g = np.ones_like(h_map)
        inv_l = 1.0 / np.sqrt(dx_g * dx_g + dy_g * dy_g + nz_g * nz_g)
        normal_gl = np.stack([(-dx_g * inv_l) * 0.5 + 0.5, (-dy_g * inv_l) * 0.5 + 0.5, (nz_g * inv_l) * 0.5 + 0.5], axis=-1)
        normal_dx = flip_normal_green(normal_gl)
        save_rgb_png(albedo, os.path.join(WEB_TEX_DIR, f"{slug}_albedo.png"))
        save_rgb_png(normal_gl, os.path.join(WEB_TEX_DIR, f"{slug}_normal.png"))
        save_rgb_png(rough_rgb, os.path.join(WEB_TEX_DIR, f"{slug}_roughness.png"))
        save_rgb_png(albedo, os.path.join(UE_TEX_DIR, f"{slug}_albedo.png"))
        save_rgb_png(normal_dx, os.path.join(UE_TEX_DIR, f"{slug}_normal_dx.png"))
        save_rgb_png(rough_rgb, os.path.join(UE_TEX_DIR, f"{slug}_roughness.png"))
        print(f"  [OK] Harmonized hybrid steel-bar grating {slug} ({size}x{size}) -> WebGL + UE 5.9", flush=True)
        return

    # Save WebGL/Blender copies
    save_rgb_png(albedo, os.path.join(WEB_TEX_DIR, f"{slug}_albedo.png"))
    save_rgb_png(normal_gl, os.path.join(WEB_TEX_DIR, f"{slug}_normal.png"))
    save_rgb_png(rough_rgb, os.path.join(WEB_TEX_DIR, f"{slug}_roughness.png"))

    # Save UE 5.9 copies
    save_rgb_png(albedo, os.path.join(UE_TEX_DIR, f"{slug}_albedo.png"))
    save_rgb_png(normal_dx, os.path.join(UE_TEX_DIR, f"{slug}_normal_dx.png"))
    save_rgb_png(rough_rgb, os.path.join(UE_TEX_DIR, f"{slug}_roughness.png"))

    if "disp" in raw_files:
        disp = load_gray_f32(raw_files["disp"], size)
        save_rgb_png(np.repeat(disp[:, :, None], 3, axis=2), os.path.join(UE_TEX_DIR, f"{slug}_disp.png"))

    print(f"  [OK] Harmonized {slug} ({size}x{size}) -> WebGL + UE 5.9", flush=True)


def fast_fbm(h: int, w: int, seed: int = 42, octaves: int = 5) -> np.ndarray:
    """Fast vectorized multi-octave smooth noise in [0, 1] using PIL upsampling."""
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    norm = 0.0
    amp = 0.5
    freq = 6
    for _ in range(octaves):
        gw = max(2, freq)
        gh = max(2, int(freq * h / w))
        grid = (rng.random((gh, gw), dtype=np.float32) * 255.0).astype(np.uint8)
        up = np.asarray(Image.fromarray(grid, mode="L").resize((w, h), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0
        acc += up * amp
        norm += amp
        amp *= 0.5
        freq *= 2
    return acc / max(norm, 1e-6)


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / max(1e-6, e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def build_splat_and_macro_maps(size: int = 2048) -> None:
    """Generate world-space sector09_splat.png and sector09_macro.png matching
    the EXACT concept layout of sector09_keyart.jpg over x in [-88, 88], y in [-68, 68].
    """
    print("Generating concept-matched sector09_splat.png & sector09_macro.png ...", flush=True)
    x_min, x_max = -88.0, 88.0
    y_min, y_max = -68.0, 68.0

    us = (np.arange(size, dtype=np.float32) + 0.5) / size
    vs = (np.arange(size, dtype=np.float32) + 0.5) / size
    xx = x_min + us[None, :] * (x_max - x_min)
    yy = y_min + vs[:, None] * (y_max - y_min)
    ax = np.abs(xx)
    ay = np.abs(yy)

    inv_sq2 = 0.70710678
    oct_d = np.maximum(np.maximum(ax, ay), (ax + ay) * inv_sq2)
    diag_u = (ax + ay) * inv_sq2
    diag_v = np.abs(ax - ay) * inv_sq2

    n_macro = fast_fbm(size, size, seed=71, octaves=5)
    n_edge = fast_fbm(size, size, seed=137, octaves=4) - 0.5
    n_micro = fast_fbm(size, size, seed=211, octaves=3) - 0.5

    # 1. Central sunken octagonal Relay Platform (oct_d <= 20.0)
    w_basin = 1.0 - smoothstep(19.4, 21.0, oct_d + n_edge * 1.1)

    # 2. West & East C-shaped Twin-Bastion Concrete Plateaus
    #    (oct_d >= 32.0, |x| in [20.5, 57.0], |y| <= 36.8, clipped nicely around outer bastion corners)
    bastion_inner = smoothstep(30.8, 32.6, oct_d + n_edge * 0.9) * smoothstep(19.5, 21.2, ax + n_edge * 0.9)
    bastion_outer = (1.0 - smoothstep(55.8, 58.0, ax + n_edge * 1.4)) * (1.0 - smoothstep(35.6, 37.8, ay + n_edge * 1.4))
    w_plat = np.clip(bastion_inner * bastion_outer, 0.0, 1.0)

    # Organic volcanic dust blowing across concrete edges
    dust_creep = smoothstep(0.56, 0.86, n_macro + n_micro * 0.35) * 0.36
    w_basin = np.clip(w_basin * (1.0 - dust_creep * 0.55), 0.0, 1.0)
    w_plat = np.clip(w_plat * (1.0 - dust_creep * 0.68), 0.0, 1.0)

    # 3. Basalt cliffs: 360° chasm crater moat, N/S crater void, towering North mesas, outer side rims & low South rim
    in_chasm = smoothstep(19.6, 21.4, oct_d) * (1.0 - smoothstep(31.2, 33.2, oct_d))
    in_ns_void = (1.0 - smoothstep(19.2, 21.4, ax)) * smoothstep(19.6, 21.8, ay) * (1.0 - smoothstep(35.5, 39.5, ay))
    north_mesa = smoothstep(-45.5, -50.5, yy + n_edge * 2.5) * smoothstep(10.0, 17.0, ax)
    side_rim = smoothstep(61.5, 68.0, ax + n_edge * 2.5)
    south_rim = smoothstep(37.5, 43.0, yy + n_edge * 2.2)
    w_cliff = np.clip(
        np.maximum(np.maximum(np.maximum(in_chasm, in_ns_void), north_mesa), np.maximum(side_rim, south_rim)),
        0.0,
        1.0,
    )
    # Keep bridge landings readable at ends
    bridge_ends = smoothstep(19.0, 20.5, diag_u) * (1.0 - smoothstep(31.5, 33.0, diag_u)) * (1.0 - smoothstep(3.8, 4.8, diag_v))
    w_cliff = w_cliff * (1.0 - bridge_ends * 0.35)

    # 4. Outer northern volcanic dirt canyon road & flanks
    w_dirt = np.clip(1.0 - np.maximum(w_basin, w_plat) - w_cliff * 0.85, 0.0, 1.0)
    w_dirt = np.clip(w_dirt + dust_creep * 0.32 * (1.0 - w_cliff), 0.0, 1.0)

    total = np.maximum(1e-5, w_dirt + w_plat + w_basin + w_cliff)
    splat = np.stack([w_dirt / total, w_plat / total, w_basin / total, w_cliff / total], axis=-1)
    save_rgba_png(splat, os.path.join(WEB_TEX_DIR, "sector09_splat.png"))
    save_rgba_png(splat, os.path.join(UE_TEX_DIR, "sector09_splat.png"))

    # --- Ultra-Crisp 4K Weathered Aerospace Macro Decal Overlay (sector09_macro.png) ---
    msize = 4096
    print(f"  Building {msize}x{msize} sector09_macro.png...", flush=True)
    img = Image.new("RGBA", (msize, msize), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")

    def to_px(x_sim: float, y_sim: float) -> Tuple[float, float]:
        return ((x_sim - x_min) / (x_max - x_min) * msize, (y_sim - y_min) / (y_max - y_min) * msize)

    def draw_oct_pad(cx: float, cy: float, radius: float, line_w: int = 8, alpha: int = 185) -> None:
        pts_o, pts_b, pts_m, pts_i, pts_c = [], [], [], [], []
        for k in range(8):
            a = math.pi / 8.0 + k * (math.pi / 4.0)
            pts_o.append(to_px(cx + math.cos(a) * radius, cy + math.sin(a) * radius))
            pts_b.append(to_px(cx + math.cos(a) * (radius * 0.94), cy + math.sin(a) * (radius * 0.94)))
            pts_m.append(to_px(cx + math.cos(a) * (radius * 0.80), cy + math.sin(a) * (radius * 0.80)))
            pts_i.append(to_px(cx + math.cos(a) * (radius * 0.56), cy + math.sin(a) * (radius * 0.56)))
            pts_c.append(to_px(cx + math.cos(a) * (radius * 0.28), cy + math.sin(a) * (radius * 0.28)))
        # Subtle recessed concrete pad slab darkening
        draw.polygon(pts_o, fill=(18, 22, 28, int(alpha * 0.22)))
        draw.polygon(pts_o, outline=(28, 32, 38, int(alpha * 0.88)), width=line_w + 10)
        draw.polygon(pts_o, outline=(196, 206, 218, alpha), width=line_w)
        draw.polygon(pts_b, outline=(62, 70, 80, int(alpha * 0.72)), width=max(3, line_w - 3))
        draw.polygon(pts_m, outline=(168, 178, 190, int(alpha * 0.80)), width=max(4, line_w - 2))
        draw.polygon(pts_i, outline=(218, 172, 92, int(alpha * 0.78)), width=max(3, line_w - 3))
        draw.polygon(pts_c, outline=(140, 152, 166, int(alpha * 0.58)), width=3)
        # 8 corner reinforcement bracket plates + rivets
        for k in range(8):
            a = math.pi / 8.0 + k * (math.pi / 4.0)
            p0 = to_px(cx + math.cos(a) * (radius * 0.80), cy + math.sin(a) * (radius * 0.80))
            p1 = to_px(cx + math.cos(a) * (radius * 1.03), cy + math.sin(a) * (radius * 1.03))
            draw.line([p0, p1], fill=(24, 28, 34, int(alpha * 0.90)), width=line_w + 8)
            draw.line([p0, p1], fill=(154, 164, 176, int(alpha * 0.85)), width=max(3, line_w - 2))
            # Rivet dot at inner corner
            rp = to_px(cx + math.cos(a) * (radius * 0.88), cy + math.sin(a) * (radius * 0.88))
            draw.ellipse([rp[0] - 4, rp[1] - 4, rp[0] + 4, rp[1] + 4], fill=(42, 48, 56, int(alpha * 0.9)))
        # 4 cardinal weathered amber alignment ticks + maintenance hatch plates
        for k in range(4):
            a = k * (math.pi / 2.0)
            p0 = to_px(cx + math.cos(a) * (radius * 0.58), cy + math.sin(a) * (radius * 0.58))
            p1 = to_px(cx + math.cos(a) * (radius * 0.92), cy + math.sin(a) * (radius * 0.92))
            draw.line([p0, p1], fill=(224, 166, 78, int(alpha * 0.88)), width=max(5, line_w))
            # Flanking dark joint notch
            hp0 = to_px(cx + math.cos(a + 0.14) * (radius * 0.42), cy + math.sin(a + 0.14) * (radius * 0.42))
            hp1 = to_px(cx + math.cos(a - 0.14) * (radius * 0.42), cy + math.sin(a - 0.14) * (radius * 0.42))
            draw.line([hp0, hp1], fill=(32, 36, 42, int(alpha * 0.72)), width=4)
        # Central bolted square service hatch
        h0 = to_px(cx - radius * 0.11, cy - radius * 0.11)
        h1 = to_px(cx + radius * 0.11, cy + radius * 0.11)
        draw.rectangle([h0, h1], fill=(36, 42, 50, int(alpha * 0.55)), outline=(170, 180, 192, int(alpha * 0.75)), width=4)
        draw.line([h0, h1], fill=(26, 30, 36, int(alpha * 0.75)), width=3)

    def draw_drain_grate(cx: float, cy: float, w: float, h: float, vertical: bool = False) -> None:
        p0 = to_px(cx - w * 0.5, cy - h * 0.5)
        p1 = to_px(cx + w * 0.5, cy + h * 0.5)
        draw.rectangle([p0, p1], fill=(16, 18, 22, 185), outline=(108, 118, 128, 165), width=3)
        bars = 6
        for bi in range(1, bars):
            t = bi / bars
            if vertical:
                gx = cx - w * 0.5 + t * w
                draw.line([to_px(gx, cy - h * 0.46), to_px(gx, cy + h * 0.46)], fill=(124, 134, 146, 160), width=2)
            else:
                gy = cy - h * 0.5 + t * h
                draw.line([to_px(cx - w * 0.46, gy), to_px(cx + w * 0.46, gy)], fill=(124, 134, 146, 160), width=2)

    # Aerospace concrete slab expansion joint grid + subtle panel tone variation
    for gx in range(-56, 58, 4):
        if abs(gx) < 20:
            continue
        is_major = (gx % 8 == 0)
        p0 = to_px(float(gx), -36.5)
        p1 = to_px(float(gx), 36.5)
        draw.line([p0, p1], fill=(18, 22, 28, 92 if is_major else 48), width=4 if is_major else 2)
        if is_major:
            draw.line([to_px(gx + 0.14, -36.5), to_px(gx + 0.14, 36.5)], fill=(168, 178, 188, 34), width=2)
    for gy in range(-36, 38, 4):
        is_major = (gy % 8 == 0)
        for sx in (-1, 1):
            p0 = to_px(sx * 20.5, float(gy))
            p1 = to_px(sx * 56.5, float(gy))
            draw.line([p0, p1], fill=(18, 22, 28, 92 if is_major else 48), width=4 if is_major else 2)
            if is_major:
                draw.line([to_px(sx * 20.5, gy + 0.14), to_px(sx * 56.5, gy + 0.14)], fill=(168, 178, 188, 34), width=2)

    # Secondary deck service lines & steel maintenance hatch covers along bastion decks
    for sx in (-1, 1):
        # Connecting spine walkway markings between NW-West-SW & NE-East-SE pads
        draw.line([to_px(sx * 38.5, -16.0), to_px(sx * 38.5, 16.0)], fill=(186, 194, 204, 88), width=4)
        draw.line([to_px(sx * 41.2, -16.0), to_px(sx * 41.2, 16.0)], fill=(214, 164, 82, 68), width=3)
        for sy in (-1, 1):
            # Subtle walkway edge markings leading from bridge landing to bastion corner pad
            draw.line([to_px(sx * 23.0, sy * 22.8), to_px(sx * 31.2, sy * 22.8)], fill=(192, 200, 210, 96), width=4)
            # Floor drain grates near hangars & bastion walkways
            draw_drain_grate(sx * 30.8, sy * 15.2, 2.2, 0.9, vertical=True)
            draw_drain_grate(sx * 46.8, sy * 14.5, 1.0, 2.4, vertical=False)
            draw_drain_grate(sx * 27.5, sy * 28.5, 2.0, 0.85, vertical=True)
        # Central drain grates near HQ apron
        draw_drain_grate(sx * 36.2, 0.0, 1.2, 2.8, vertical=False)
        draw_drain_grate(sx * 51.8, -8.5, 2.2, 0.9, vertical=True)
        draw_drain_grate(sx * 51.8, 8.5, 2.2, 0.9, vertical=True)

    # Large bold concept octagonal landing pads on all 4 Bastion corners + Central Command pads
    for sx in (-1, 1):
        draw_oct_pad(sx * 44.0, 0.0, 6.4, line_w=8, alpha=185)
        for sy in (-1, 1):
            draw_oct_pad(sx * 38.5, sy * 23.0, 7.8, line_w=9, alpha=192)

    # Central octagon subtle radial panel bevel lines & service hatch rings
    oct_pts = []
    for k in range(8):
        a = math.pi / 8.0 + k * (math.pi / 4.0)
        oct_pts.append(to_px(math.cos(a) * 19.2, math.sin(a) * 19.2))
    draw.polygon(oct_pts, outline=(36, 44, 54, 130), width=8)
    for k in range(8):
        a = k * (math.pi / 4.0)
        draw.line(
            [to_px(math.cos(a) * 6.0, math.sin(a) * 6.0), to_px(math.cos(a) * 18.8, math.sin(a) * 18.8)],
            fill=(26, 36, 48, 118),
            width=10,
        )

    # Black-backed crisp yellow-amber hazard chevrons at all 8 diagonal bridge abutments
    for sx in (-1, 1):
        for sy in (-1, 1):
            for u_pos in (18.8, 32.8):
                cx = sx * u_pos * inv_sq2
                cy = sy * u_pos * inv_sq2
                tx, ty = -sy * inv_sq2, sx * inv_sq2
                nx, ny = sx * inv_sq2, sy * inv_sq2
                # Black steel backing band
                b0 = to_px(cx - tx * 4.4 - nx * 0.72, cy - ty * 4.4 - ny * 0.72)
                b1 = to_px(cx + tx * 4.4 - nx * 0.72, cy + ty * 4.4 - ny * 0.72)
                b2 = to_px(cx + tx * 4.4 + nx * 0.72, cy + ty * 4.4 + ny * 0.72)
                b3 = to_px(cx - tx * 4.4 + nx * 0.72, cy - ty * 4.4 + ny * 0.72)
                draw.polygon([b0, b1, b2, b3], fill=(18, 20, 24, 185))
                # Slanted amber-yellow warning stripes
                for s_i in range(-4, 5):
                    px0 = cx + tx * (s_i * 0.90 - 0.15) - nx * 0.56
                    py0 = cy + ty * (s_i * 0.90 - 0.15) - ny * 0.56
                    px1 = cx + tx * (s_i * 0.90 + 0.35) + nx * 0.56
                    py1 = cy + ty * (s_i * 0.90 + 0.35) + ny * 0.56
                    draw.line([to_px(px0, py0), to_px(px1, py1)], fill=(232, 168, 52, 205), width=14)

    # Heavy vehicle tire tracks exiting the 4 diagonal bridges onto bastion decks & curves to hangars
    for sx in (-1, 1):
        for sy in (-1, 1):
            for lane in (-1.35, -0.45, 0.45, 1.35):
                pts = []
                for t_i in range(28):
                    t = t_i / 27.0
                    bx = sx * (23.2 + t * 14.5)
                    by = sy * (23.2 + math.sin(t * math.pi * 0.65) * 1.4 - t * 0.4) + lane * 0.62
                    pts.append(to_px(bx, by))
                draw.line(pts, fill=(38, 33, 28, 72), width=6)

    # Deep multi-pass heavy vehicle wheel ruts along the northern volcanic dirt canyon road
    for sx in (-1, 1):
        for lane in (-1.8, -0.9, 0.0, 0.9, 1.8):
            pts = []
            for t_i in range(44):
                t = t_i / 43.0
                x_t = sx * (54.0 - t * 51.0)
                y_t = -38.6 + lane * 0.78 - math.sin(t * math.pi) * 4.4 + math.sin(t * math.pi * 3.0) * 0.45
                pts.append(to_px(x_t, y_t))
            draw.line(pts, fill=(26, 21, 17, 128), width=10)
            draw.line(pts, fill=(92, 76, 62, 54), width=4)

    img = img.filter(ImageFilter.GaussianBlur(radius=0.85))
    macro = np.asarray(img, dtype=np.float32) / 255.0

    # Upsample procedural spatial fields smoothly from 2048 -> 4096 for grime/dust compositing
    def upsample_f32(arr: np.ndarray) -> np.ndarray:
        return np.asarray(
            Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8)).resize((msize, msize), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0

    oct_d_m = np.maximum(
        np.maximum(np.abs(x_min + ((np.arange(msize, dtype=np.float32) + 0.5) / msize)[None, :] * (x_max - x_min)),
                   np.abs(y_min + ((np.arange(msize, dtype=np.float32) + 0.5) / msize)[:, None] * (y_max - y_min))),
        (np.abs(x_min + ((np.arange(msize, dtype=np.float32) + 0.5) / msize)[None, :] * (x_max - x_min))
         + np.abs(y_min + ((np.arange(msize, dtype=np.float32) + 0.5) / msize)[:, None] * (y_max - y_min))) * inv_sq2,
    )
    ax_m = np.abs(x_min + ((np.arange(msize, dtype=np.float32) + 0.5) / msize)[None, :] * (x_max - x_min))
    ay_m = np.abs(y_min + ((np.arange(msize, dtype=np.float32) + 0.5) / msize)[:, None] * (y_max - y_min))
    w_plat_m = upsample_f32(w_plat)
    w_cliff_m = upsample_f32(w_cliff)
    n_macro_m = upsample_f32(n_macro)
    n_edge_m = upsample_f32(n_edge + 0.5) - 0.5
    n_micro_m = upsample_f32(n_micro + 0.5) - 0.5

    # Deep dark weathering, dampness & rust AO around chasm drop & outer retaining walls
    chasm_ao = (1.0 - smoothstep(0.0, 2.5, np.abs(oct_d_m - 20.0))) * 0.64
    bastion_rim_ao = (1.0 - smoothstep(0.0, 2.6, np.abs(oct_d_m - 32.0))) * w_plat_m * 0.62
    outer_wall_ao = np.maximum(
        smoothstep(52.5, 56.5, ax_m),
        smoothstep(33.2, 36.8, ay_m),
    ) * w_plat_m * 0.60
    grime_patches = smoothstep(0.54, 0.84, n_macro_m) * 0.36 * (1.0 - w_cliff_m)
    # Warm volcanic dust drift accumulated across deck perimeters and lee sides
    dust_drift = np.clip(
        np.maximum(outer_wall_ao * 0.65, bastion_rim_ao * 0.45) * smoothstep(0.32, 0.78, n_macro_m + n_micro_m * 0.4),
        0.0,
        0.48,
    )

    grime_a = np.clip(
        np.maximum(np.maximum(chasm_ao, bastion_rim_ao), outer_wall_ao) + grime_patches * 0.45,
        0.0,
        0.82,
    )
    grime_rgb = np.zeros((msize, msize, 3), dtype=np.float32)
    grime_rgb[:, :, 0] = 0.082 + 0.065 * n_macro_m
    grime_rgb[:, :, 1] = 0.074 + 0.052 * n_macro_m
    grime_rgb[:, :, 2] = 0.068 + 0.036 * n_macro_m

    # Blend warm brown-taupe dust tint into perimeter grime
    dust_rgb = np.array([0.34, 0.27, 0.21], dtype=np.float32)
    dust_blend = dust_drift[:, :, None]
    grime_rgb = grime_rgb * (1.0 - dust_blend) + dust_rgb * dust_blend

    chip = smoothstep(0.22, 0.72, n_edge_m + 0.54 + n_micro_m * 0.65)
    decal_a = macro[:, :, 3] * (0.52 + 0.48 * chip)
    decal_rgb = macro[:, :, :3]

    out_a = decal_a + grime_a * (1.0 - decal_a)
    safe_a = np.maximum(1e-5, out_a)[:, :, None]
    out_rgb = (decal_rgb * decal_a[:, :, None] + grime_rgb * (grime_a * (1.0 - decal_a))[:, :, None]) / safe_a
    out_rgba = np.concatenate([np.clip(out_rgb, 0.0, 1.0), np.clip(out_a[:, :, None], 0.0, 1.0)], axis=-1)

    save_rgba_png(out_rgba, os.path.join(WEB_TEX_DIR, "sector09_macro.png"))
    save_rgba_png(out_rgba, os.path.join(UE_TEX_DIR, "sector09_macro.png"))
    print("  [OK] Saved concept-matched sector09_splat.png (2K) & sector09_macro.png (4K)", flush=True)


def main() -> int:
    only = None
    if "--only" in sys.argv:
        idx = sys.argv.index("--only")
        if idx + 1 < len(sys.argv):
            only = {s.strip() for s in sys.argv[idx + 1].split(",") if s.strip()}

    skip_download = "--regrade-only" in sys.argv
    splat_only = "--splat-only" in sys.argv
    if splat_only:
        build_splat_and_macro_maps(2048)
        return 0

    ph_catalog: dict = {}
    if not skip_download:
        try:
            print("Querying Poly Haven texture catalog...", flush=True)
            ph_catalog = http_get_json("https://api.polyhaven.com/assets?type=textures", timeout=30)
            print(f"  Found {len(ph_catalog)} Poly Haven CC0 textures.", flush=True)
        except Exception as exc:
            print(f"  [WARN] Poly Haven catalog unreachable: {exc}", flush=True)

    succeeded = 0
    for slug, spec in TEXTURE_SPECS.items():
        if only is not None and slug not in only:
            continue
        dst_raw = os.path.join(RAW_DIR, slug)
        raw_files: Dict[str, str] = {}
        meta_file = os.path.join(dst_raw, "_source.json")

        if os.path.isfile(meta_file):
            try:
                with open(meta_file, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                cached = meta.get("files", {})
                if cached.get("albedo") and os.path.isfile(cached["albedo"]):
                    raw_files = cached
                    print(f"[{slug}] Using cached source ({meta.get('provider')}:{meta.get('asset_id')})", flush=True)
            except Exception:
                raw_files = {}

        if not raw_files and not skip_download:
            if ph_catalog:
                ph_id = pick_polyhaven_asset(ph_catalog, spec)
                if ph_id:
                    print(f"[{slug}] Downloading Poly Haven '{ph_id}'...", flush=True)
                    try:
                        raw_files = download_polyhaven_set(ph_id, dst_raw)
                    except Exception as exc:
                        print(f"  [WARN] Poly Haven download failed for {ph_id}: {exc}", flush=True)
            if not raw_files or "albedo" not in raw_files:
                print(f"[{slug}] Falling back to ambientCG...", flush=True)
                raw_files = download_ambientcg_set(spec["acg_keywords"], dst_raw)

        if raw_files and "albedo" in raw_files:
            harmonize_set(slug, raw_files, spec)
            succeeded += 1
        else:
            print(f"[{slug}] ERROR: No source PBR maps obtained!", flush=True)

    build_splat_and_macro_maps(2048)
    print(f"=== Done: harmonized {succeeded}/{len(TEXTURE_SPECS)} PBR texture sets ===", flush=True)
    return 0 if succeeded > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
