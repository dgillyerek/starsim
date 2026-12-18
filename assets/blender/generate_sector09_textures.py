import math
import os
import bpy
import numpy as np

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_DIR = os.path.join(REPO_ROOT, "web-client", "public", "assets", "textures", "sector09")
os.makedirs(OUT_DIR, exist_ok=True)


def save_png(path, arr):
    """Save (H, W, 3) or (H, W, 4) float32 array in [0, 1] directly as 8-bit PNG (row 0 = bottom in Blender)."""
    h, w, ch = arr.shape
    has_alpha = ch == 4
    img = bpy.data.images.new(
        name=os.path.basename(path),
        width=w,
        height=h,
        alpha=has_alpha,
        float_buffer=False,
        is_data=True,
    )
    if has_alpha:
        rgba = np.clip(arr, 0.0, 1.0).astype(np.float32)
    else:
        rgba = np.ones((h, w, 4), dtype=np.float32)
        rgba[:, :, :3] = np.clip(arr, 0.0, 1.0)
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def tileable_value_noise(h, w, freq_y, freq_x, seed):
    """Fast periodic seamless 2D value noise via NumPy."""
    rng = np.random.default_rng(seed)
    grid = rng.random((freq_y, freq_x), dtype=np.float32)

    ys = (np.arange(h, dtype=np.float32) / h) * freq_y
    xs = (np.arange(w, dtype=np.float32) / w) * freq_x
    iy = np.floor(ys).astype(np.int32) % freq_y
    ix = np.floor(xs).astype(np.int32) % freq_x
    fy = (ys - np.floor(ys))[:, None]
    fx = (xs - np.floor(xs))[None, :]

    uy = fy * fy * (3.0 - 2.0 * fy)
    ux = fx * fx * (3.0 - 2.0 * fx)

    iy1 = (iy + 1) % freq_y
    ix1 = (ix + 1) % freq_x

    a = grid[iy[:, None], ix[None, :]]
    b = grid[iy[:, None], ix1[None, :]]
    c = grid[iy1[:, None], ix[None, :]]
    d = grid[iy1[:, None], ix1[None, :]]

    return (a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy).astype(np.float32)


def tileable_fbm(size, base_freq, octaves=5, seed=1):
    total = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    norm = 0.0
    freq = base_freq
    for o in range(octaves):
        total += amp * tileable_value_noise(size, size, freq, freq, seed + o * 97)
        norm += amp
        amp *= 0.5
        freq = min(size // 2, freq * 2)
    return total / max(norm, 1e-6)


def tileable_voronoi_edges(size, cells, seed=1):
    """Periodic Voronoi edge distance (0 on fracture cracks, 1 inside rock blocks)."""
    rng = np.random.default_rng(seed)
    pts_y = rng.random((cells, cells), dtype=np.float32)
    pts_x = rng.random((cells, cells), dtype=np.float32)

    gy, gx = np.mgrid[0:size, 0:size].astype(np.float32)
    gy = (gy / size) * cells
    gx = (gx / size) * cells
    cy = np.floor(gy).astype(np.int32)
    cx = np.floor(gx).astype(np.int32)

    d1 = np.full((size, size), 1e6, dtype=np.float32)
    d2 = np.full((size, size), 1e6, dtype=np.float32)

    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            ny = (cy + dy) % cells
            nx = (cx + dx) % cells
            py = (cy + dy).astype(np.float32) + pts_y[ny, nx]
            px = (cx + dx).astype(np.float32) + pts_x[ny, nx]
            dist = np.sqrt((gy - py) ** 2 + (gx - px) ** 2)
            mask = dist < d1
            d2 = np.where(mask, d1, np.minimum(d2, dist))
            d1 = np.where(mask, dist, d1)

    return np.clip(d2 - d1, 0.0, 1.0)


def height_to_normal(height, strength=3.0):
    """Convert periodic heightmap in [0, 1] to OpenGL tangent-space RGB normal map."""
    xm = np.roll(height, 1, axis=1)
    xp = np.roll(height, -1, axis=1)
    ym = np.roll(height, 1, axis=0)
    yp = np.roll(height, -1, axis=0)

    # Note: in PNG saved from Blender, row index increases upwards (v_blender),
    # while Three.js tangent +Y points upward in UV space -> dy = (yp - ym)
    dx = (xp - xm) * 0.5 * strength
    dy = (yp - ym) * 0.5 * strength
    nz = np.ones_like(height, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(dx * dx + dy * dy + nz * nz)

    nx = (-dx * inv_len) * 0.5 + 0.5
    ny = (-dy * inv_len) * 0.5 + 0.5
    nzz = (nz * inv_len) * 0.5 + 0.5
    return np.stack([nx, ny, nzz], axis=-1)


def smoothstep_np(e0, e1, x):
    t = np.clip((x - e0) / max(1e-6, e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def make_basin_deck(size=1024):
    fbm_m = tileable_fbm(size, 6, 5, seed=101)
    fbm_f = tileable_fbm(size, 32, 3, seed=109)
    grime = tileable_fbm(size, 4, 4, seed=121)

    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    tile = 256.0
    tx = np.mod(xx, tile)
    ty = np.mod(yy, tile)
    edge = np.minimum(np.minimum(tx, tile - tx), np.minimum(ty, tile - ty))
    seam = 1.0 - smoothstep_np(1.5, 5.5, edge)
    bevel_hi = smoothstep_np(4.0, 6.5, edge) * (1.0 - smoothstep_np(6.5, 11.0, edge))

    # Corner anchor bolts per 256px slab
    bx = np.minimum(tx, tile - tx) - 18.0
    by = np.minimum(ty, tile - ty) - 18.0
    bolt_d = np.sqrt(bx * bx + by * by)
    bolt = 1.0 - smoothstep_np(3.2, 5.2, bolt_d)

    # Subtle per-slab tonal variation
    slab_id = (np.floor(yy / tile) * 7.0 + np.floor(xx / tile) * 13.0)
    slab_var = (np.sin(slab_id * 12.9898) * 43758.5453) % 1.0
    slab_tint = 0.92 + slab_var * 0.14

    base_rgb = np.array([82, 92, 106], dtype=np.float32) / 255.0
    shade = (0.76 + fbm_m * 0.34 + fbm_f * 0.12) * slab_tint
    albedo = base_rgb[None, None, :] * shade[:, :, None]

    # Oil / grime variation
    oil = smoothstep_np(0.56, 0.78, grime)
    oil_col = np.array([44, 50, 58], dtype=np.float32) / 255.0
    albedo = albedo * (1.0 - 0.50 * oil[:, :, None]) + oil_col[None, None, :] * (0.50 * oil[:, :, None])
    albedo = albedo * (1.0 - 0.72 * seam[:, :, None]) + bevel_hi[:, :, None] * 0.05 + bolt[:, :, None] * 0.07

    height = 0.62 + fbm_m * 0.16 + fbm_f * 0.08 - seam * 0.45 + bevel_hi * 0.06 + bolt * 0.12
    normal = height_to_normal(height, strength=4.2)

    rough = 0.68 + (1.0 - fbm_f) * 0.16 - oil * 0.28 + seam * 0.18 - bevel_hi * 0.10
    rough = np.clip(rough, 0.28, 0.95)
    return albedo, normal, np.repeat(rough[:, :, None], 3, axis=2)


def make_plateau_plate(size=1024):
    fbm_m = tileable_fbm(size, 6, 5, seed=201)
    fbm_f = tileable_fbm(size, 36, 3, seed=211)
    cracks = tileable_voronoi_edges(size, 10, seed=223)
    crack_mask = 1.0 - smoothstep_np(0.0, 0.035, cracks + (fbm_f - 0.5) * 0.025)

    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    tile = 256.0
    tx = np.mod(xx, tile)
    ty = np.mod(yy, tile)
    edge = np.minimum(np.minimum(tx, tile - tx), np.minimum(ty, tile - ty))
    seam = 1.0 - smoothstep_np(1.2, 4.8, edge)
    bevel_hi = smoothstep_np(3.8, 6.0, edge) * (1.0 - smoothstep_np(6.0, 10.0, edge))

    slab_id = (np.floor(yy / tile) * 11.0 + np.floor(xx / tile) * 19.0)
    slab_var = (np.sin(slab_id * 78.233) * 43758.5453) % 1.0
    slab_tint = 0.90 + slab_var * 0.18

    base_rgb = np.array([106, 112, 120], dtype=np.float32) / 255.0
    dust_rgb = np.array([84, 78, 72], dtype=np.float32) / 255.0
    dust = smoothstep_np(0.52, 0.80, fbm_m) * 0.45

    albedo = base_rgb[None, None, :] * ((0.76 + fbm_m * 0.28 + fbm_f * 0.16) * slab_tint)[:, :, None]
    albedo = albedo * (1.0 - dust[:, :, None]) + dust_rgb[None, None, :] * dust[:, :, None]
    albedo *= (1.0 - 0.65 * seam[:, :, None]) * (1.0 - 0.35 * crack_mask[:, :, None])
    albedo += bevel_hi[:, :, None] * 0.04

    height = 0.64 + fbm_m * 0.14 + fbm_f * 0.10 - seam * 0.42 - crack_mask * 0.16 + bevel_hi * 0.05
    normal = height_to_normal(height, strength=3.8)

    rough = 0.78 + fbm_f * 0.14 + dust * 0.08 + seam * 0.10
    rough = np.clip(rough, 0.58, 0.96)
    return albedo, normal, np.repeat(rough[:, :, None], 3, axis=2)


def make_ramp_grate(size=1024):
    fbm_f = tileable_fbm(size, 24, 3, seed=307)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)

    # Transverse heavy steel bars + longitudinal structural runners
    bar_y = np.mod(yy, 32.0)
    bar_mask = smoothstep_np(3.0, 6.0, bar_y) * (1.0 - smoothstep_np(19.0, 22.0, bar_y))
    rib_x = np.mod(xx, 128.0)
    rib_mask = 1.0 - smoothstep_np(8.0, 14.0, np.minimum(rib_x, 128.0 - rib_x))
    metal_mask = np.maximum(bar_mask, rib_mask)

    # Subtle diamond tread inside bars
    tread = 0.5 + 0.5 * np.sin((xx + yy) * 0.45) * np.sin((xx - yy) * 0.45)
    tread_relief = metal_mask * tread * 0.12

    dark_slot = np.array([24, 28, 34], dtype=np.float32) / 255.0
    worn_steel = np.array([112, 120, 134], dtype=np.float32) / 255.0
    wear = 0.78 + fbm_f * 0.38

    albedo = dark_slot[None, None, :] * (1.0 - metal_mask[:, :, None]) + worn_steel[None, None, :] * (metal_mask * wear)[:, :, None]
    height = 0.12 + metal_mask * 0.65 + tread_relief + fbm_f * 0.05
    normal = height_to_normal(height, strength=5.0)

    rough = 0.90 * (1.0 - metal_mask) + (0.32 + fbm_f * 0.18) * metal_mask
    rough = np.clip(rough, 0.24, 0.95)
    return albedo, normal, np.repeat(rough[:, :, None], 3, axis=2)


def make_basalt_cliff(size=1024):
    fbm_c = tileable_fbm(size, 6, 5, seed=401)
    fbm_f = tileable_fbm(size, 40, 3, seed=409)
    cracks = tileable_voronoi_edges(size, 14, seed=419)
    crevice = 1.0 - smoothstep_np(0.0, 0.09, cracks + (fbm_f - 0.5) * 0.04)

    yy, _ = np.mgrid[0:size, 0:size].astype(np.float32)
    strata = 0.5 + 0.5 * np.sin((yy / size) * math.pi * 24.0 + fbm_c * 6.5)

    dark_basalt = np.array([54, 58, 68], dtype=np.float32) / 255.0
    warm_dust = np.array([90, 80, 72], dtype=np.float32) / 255.0
    dust_mix = np.clip(crevice * 0.65 + (1.0 - strata) * 0.25, 0.0, 0.85)

    rock_val = 0.65 + strata * 0.35 + fbm_f * 0.25
    albedo = dark_basalt[None, None, :] * rock_val[:, :, None]
    albedo = albedo * (1.0 - dust_mix[:, :, None]) + warm_dust[None, None, :] * dust_mix[:, :, None]
    albedo *= (1.0 - 0.55 * crevice[:, :, None])

    height = 0.55 + strata * 0.18 + cracks * 0.25 + fbm_f * 0.12 - crevice * 0.28
    normal = height_to_normal(height, strength=5.6)

    rough = 0.78 + fbm_f * 0.14 + crevice * 0.10
    rough = np.clip(rough, 0.65, 0.98)
    return albedo, normal, np.repeat(rough[:, :, None], 3, axis=2)


def make_volcanic_dirt(size=1024):
    fbm_c = tileable_fbm(size, 6, 5, seed=501)
    fbm_f = tileable_fbm(size, 48, 4, seed=509)
    pebbles = tileable_voronoi_edges(size, 28, seed=521)

    dark_soil = np.array([62, 58, 56], dtype=np.float32) / 255.0
    ash_soil = np.array([96, 88, 82], dtype=np.float32) / 255.0
    blend = np.clip(fbm_c * 0.85 + fbm_f * 0.25, 0.0, 1.0)

    albedo = dark_soil[None, None, :] * (1.0 - blend[:, :, None]) + ash_soil[None, None, :] * blend[:, :, None]
    albedo *= (0.85 + pebbles[:, :, None] * 0.22)

    height = fbm_c * 0.42 + fbm_f * 0.35 + pebbles * 0.23
    normal = height_to_normal(height, strength=4.2)

    rough = 0.84 + fbm_f * 0.12 - (1.0 - fbm_c) * 0.10
    rough = np.clip(rough, 0.68, 0.98)
    return albedo, normal, np.repeat(rough[:, :, None], 3, axis=2)


def make_struct_concrete(size=1024):
    fbm_m = tileable_fbm(size, 6, 4, seed=601)
    fbm_f = tileable_fbm(size, 32, 3, seed=613)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)

    # Poured concrete horizontal formwork seams + vertical rain streaks
    row_y = np.mod(yy, 128.0)
    seam = 1.0 - smoothstep_np(1.0, 4.0, np.minimum(row_y, 128.0 - row_y))
    streak = tileable_value_noise(size, size, 4, 32, seed=631)
    streak_mask = smoothstep_np(0.55, 0.85, streak) * 0.28

    base_rgb = np.array([106, 112, 120], dtype=np.float32) / 255.0
    albedo = base_rgb[None, None, :] * (0.80 + fbm_m * 0.26 + fbm_f * 0.12)[:, :, None]
    albedo *= (1.0 - 0.55 * seam[:, :, None]) * (1.0 - streak_mask[:, :, None])

    height = 0.60 + fbm_m * 0.14 + fbm_f * 0.10 - seam * 0.32
    normal = height_to_normal(height, strength=3.4)

    rough = np.clip(0.80 + fbm_f * 0.14 + streak_mask * 0.10, 0.62, 0.96)
    return albedo, normal, np.repeat(rough[:, :, None], 3, axis=2)


def make_struct_steel(size=1024):
    fbm_m = tileable_fbm(size, 8, 4, seed=701)
    fbm_f = tileable_fbm(size, 40, 3, seed=719)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)

    tile = 256.0
    tx = np.mod(xx, tile)
    ty = np.mod(yy, tile)
    edge = np.minimum(np.minimum(tx, tile - tx), np.minimum(ty, tile - ty))
    seam = 1.0 - smoothstep_np(1.0, 3.8, edge)
    edge_wear = smoothstep_np(3.2, 6.0, edge) * (1.0 - smoothstep_np(6.0, 14.0, edge)) * fbm_m

    base_rgb = np.array([84, 92, 104], dtype=np.float32) / 255.0
    albedo = base_rgb[None, None, :] * (0.78 + fbm_m * 0.28 + fbm_f * 0.12)[:, :, None]
    albedo = albedo * (1.0 - 0.68 * seam[:, :, None]) + edge_wear[:, :, None] * 0.12

    height = 0.62 + fbm_m * 0.10 + fbm_f * 0.06 - seam * 0.36
    normal = height_to_normal(height, strength=3.6)

    rough = np.clip(0.42 + fbm_f * 0.22 - edge_wear * 0.18 + seam * 0.20, 0.24, 0.85)
    return albedo, normal, np.repeat(rough[:, :, None], 3, axis=2)


def make_sector09_macro(size=2048):
    """World-space RGBA overlay aligned to terrain UV2: x in [-104, 104], y in [-82, 82].
    Row 0 corresponds to y_sim = -82 (bottom in Blender image), Row size-1 to y_sim = +82.
    """
    fbm_m = tileable_fbm(size, 12, 4, seed=901)
    fbm_f = tileable_fbm(size, 48, 3, seed=911)

    ys = np.linspace(-82.0 + 82.0 / size, 82.0 - 82.0 / size, size, dtype=np.float32)
    xs = np.linspace(-104.0 + 104.0 / size, 104.0 - 104.0 / size, size, dtype=np.float32)
    X, Y = np.meshgrid(xs, ys)
    AX = np.abs(X)
    AY = np.abs(Y)

    macro_rgb = np.zeros((size, size, 3), dtype=np.float32)
    macro_a = np.zeros((size, size), dtype=np.float32)

    def blend_layer(col_rgb, weight):
        nonlocal macro_rgb, macro_a
        w = np.clip(weight, 0.0, 1.0)
        macro_rgb = macro_rgb * (1.0 - w[:, :, None]) + col_rgb[None, None, :] * w[:, :, None]
        macro_a = 1.0 - (1.0 - macro_a) * (1.0 - w)

    # 1. Windblown volcanic dust spilling across concrete/plateau/basin borders
    dust_col = np.array([86, 78, 72], dtype=np.float32) / 255.0
    noise_off = (fbm_m - 0.5) * 3.8 + (fbm_f - 0.5) * 1.4

    # Plateau edge dust bleed (|x| ~ 44..48, |x| ~ 75..79, |y| ~ 53..57)
    in_plat = (AX >= 43.5) & (AX <= 79.0) & (AY <= 57.5)
    d_plat_edge = np.minimum(
        np.minimum(np.abs(AX - 44.0), np.abs(78.5 - AX)),
        np.abs(56.5 - AY),
    )
    plat_dust = in_plat.astype(np.float32) * (1.0 - smoothstep_np(0.2, 4.2, d_plat_edge + noise_off * 0.65)) * 0.68

    # Central basin octagon edge dust bleed (oct_d = 28)
    oct_d = np.maximum(np.maximum(AX * 0.96, AY * 0.88), (AX + AY) * 0.66)
    in_oct = (AX <= 38.0) & (oct_d <= 28.5) & (AY <= 28.5)
    oct_dust = in_oct.astype(np.float32) * (1.0 - smoothstep_np(0.2, 3.6, np.abs(28.0 - oct_d) + noise_off * 0.55)) * 0.58

    # Natural expansion pads dust bleed (|x-24|<=9, |y-44|<=8.5)
    dx_exp = np.abs(AX - 24.0)
    dy_exp = np.abs(AY - 44.0)
    in_exp = (dx_exp <= 9.2) & (dy_exp <= 8.7)
    d_exp = np.minimum(9.0 - dx_exp, 8.5 - dy_exp)
    exp_dust = in_exp.astype(np.float32) * (1.0 - smoothstep_np(0.1, 2.8, d_exp + noise_off * 0.45)) * 0.72

    blend_layer(dust_col, np.maximum(np.maximum(plat_dust, oct_dust), exp_dust))

    # 2. Curved vehicle & mech tire ruts in outer volcanic dirt & approaching ramps
    rut_col = np.array([44, 40, 38], dtype=np.float32) / 255.0
    in_dirt_outer = (AX <= 38.5) & (~in_oct) & (~in_exp)
    # Curved arcs sweeping between North pass, East/West ramps, and Natural Expansions
    curve1 = np.abs(np.hypot(AX - 46.0, AY - 0.0) - 24.0)
    rut1 = (1.0 - smoothstep_np(0.15, 0.75, np.abs(curve1 - 0.55))) + (1.0 - smoothstep_np(0.15, 0.75, np.abs(curve1 + 0.55)))
    curve2 = np.abs(np.hypot(AX - 0.0, AY + 78.0) - 42.0)
    rut2 = (1.0 - smoothstep_np(0.15, 0.80, np.abs(curve2 - 0.6)))
    # Ramp approach tracks along |y| ~ 23, |x| ~ 27..38
    rut_approach = (1.0 - smoothstep_np(0.15, 0.65, np.abs(np.abs(AY - 23.0) - 1.4))) * smoothstep_np(24.0, 29.0, AX) * (1.0 - smoothstep_np(37.5, 39.0, AX))
    ruts = np.clip((rut1 * 0.7 + rut2 * 0.65 + rut_approach * 0.8) * (0.55 + fbm_m * 0.65), 0.0, 0.78) * in_dirt_outer.astype(np.float32)
    blend_layer(rut_col, ruts * 0.65)

    # 3. Chasm pit deep darkening under bridges & cliff bases
    in_chasm = (AX >= 38.2) & (AX <= 43.8)
    chasm_dark = in_chasm.astype(np.float32) * (1.0 - smoothstep_np(0.0, 2.2, np.abs(AX - 41.0))) * 0.65
    blend_layer(np.array([12, 14, 18], dtype=np.float32) / 255.0, chasm_dark)

    # 4. Weathered painted octagonal landing pad stencils (chipped paint via fbm_f)
    paint_col = np.array([154, 160, 168], dtype=np.float32) / 255.0
    chip = smoothstep_np(0.28, 0.62, fbm_f * 0.65 + fbm_m * 0.35)
    stencil_mask = np.zeros((size, size), dtype=np.float32)

    def add_octagon_pad(cx, cy, r_outer, r_inner):
        nonlocal stencil_mask
        dx = np.abs(X - cx)
        dy = np.abs(Y - cy)
        oct_r = np.maximum(np.maximum(dx, dy), (dx + dy) * 0.7071)
        ring1 = 1.0 - smoothstep_np(0.06, 0.20, np.abs(oct_r - r_outer))
        ring2 = 1.0 - smoothstep_np(0.04, 0.14, np.abs(oct_r - r_inner))
        cross = (1.0 - smoothstep_np(0.05, 0.16, np.minimum(dx, dy))) * (oct_r < r_outer - 0.5) * (oct_r > r_inner + 0.4)
        stencil_mask = np.maximum(stencil_mask, np.maximum(ring1, np.maximum(ring2 * 0.75, cross * 0.55)))

    for sx in (-1.0, 1.0):
        add_octagon_pad(sx * 62.0, 0.0, 5.4, 3.6)
        for sy in (-1.0, 1.0):
            add_octagon_pad(sx * 52.0, sy * 18.0, 3.8, 2.5)
            add_octagon_pad(sx * 24.0, sy * 44.0, 5.0, 3.3)

    blend_layer(paint_col, stencil_mask * chip * 0.78)

    # 5. Weathered faded yellow-amber hazard chevron bands at ramp approaches
    hazard_col = np.array([176, 134, 56], dtype=np.float32) / 255.0
    near_ramp_mouth = (
        ((AX >= 36.8) & (AX <= 37.9)) | ((AX >= 44.1) & (AX <= 45.2))
    ) & (AY >= 18.3) & (AY <= 27.7)
    stripe = smoothstep_np(0.1, 0.3, np.sin((Y + X * 0.8) * 3.8))
    blend_layer(hazard_col, near_ramp_mouth.astype(np.float32) * stripe * chip * 0.62)

    return np.concatenate([macro_rgb, macro_a[:, :, None]], axis=-1)


def main():
    generators = {
        "basin_deck": make_basin_deck,
        "plateau_plate": make_plateau_plate,
        "ramp_grate": make_ramp_grate,
        "basalt_cliff": make_basalt_cliff,
        "volcanic_dirt": make_volcanic_dirt,
        "struct_concrete": make_struct_concrete,
        "struct_steel": make_struct_steel,
    }
    for name, fn in generators.items():
        albedo, normal, rough = fn(1024)
        save_png(os.path.join(OUT_DIR, f"{name}_albedo.png"), albedo)
        save_png(os.path.join(OUT_DIR, f"{name}_normal.png"), normal)
        save_png(os.path.join(OUT_DIR, f"{name}_roughness.png"), rough)
        print(f"Generated PBR set: {name}")

    macro = make_sector09_macro(2048)
    save_png(os.path.join(OUT_DIR, "sector09_macro.png"), macro)
    print("Generated world-space macro map: sector09_macro.png")


if __name__ == "__main__":
    main()
