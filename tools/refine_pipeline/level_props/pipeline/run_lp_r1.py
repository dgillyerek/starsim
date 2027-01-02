#!/usr/bin/env python3
import os, json, subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw

ROOT = "/workspace/starsim-99"
LP = f"{ROOT}/level_props/round_r1"
PY = f"{ROOT}/.venv/bin/python"
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"

# (prop, p1_max, p1_sig, p2_max, p2_sig)
# Keep walkable bridges/arch conservative so decks & openings stay 100% clean & pathable!
JOBS = [
    ("env_rift_chitin_arch",      12, 7, 7, 5),
    ("env_rift_chasm_bridge",     14, 7, 8, 5),
    ("env_rift_bio_spire",        12, 7, 7, 5),
    ("env_cryo_bridge_and_cliff",  6, 6, 4, 5),
    ("env_cryo_dish_ruin",        10, 7, 6, 5),
    ("env_cryo_outpost_bunker",   10, 7, 6, 5),
]

def run_one(job):
    prop, p1_max, p1_sig, p2_max, p2_sig = job
    wdir = f"{LP}/{prop}/work"
    base_glb = f"{ROOT}/repo/assets/models/{prop}.glb"

    # Pass 1 SDF sculpt (pure geometry, preserves original 2K textures)
    sdf1 = f"{wdir}/sdf_a1.npz"
    g_a1 = f"{wdir}/{prop}_a1.glb"
    subprocess.run([PY, f"{LP}/make_sdf_field_lp.py", prop, f"{wdir}/renders/base_render.png", sdf1, str(p1_max), str(p1_sig)], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{LP}/sculpt_and_reproject_lp.py", "--",
        "--in-glb", base_glb, "--out-glb", g_a1, "--asset", prop,
        "--sdf-npz", sdf1, "--sdf-strength", "0.95",
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run([PY, f"{LP}/eval_lp_locked.py", prop, g_a1, wdir, "a1"], check=True, stdout=subprocess.DEVNULL)

    # Pass 2 SDF sculpt -> a2
    sdf2 = f"{wdir}/sdf_a2.npz"
    g_a2 = f"{wdir}/{prop}_a2.glb"
    subprocess.run([PY, f"{LP}/make_sdf_field_lp.py", prop, f"{wdir}/renders/a1_render.png", sdf2, str(p2_max), str(p2_sig)], check=True, stdout=subprocess.DEVNULL)
    subprocess.run([
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{LP}/sculpt_and_reproject_lp.py", "--",
        "--in-glb", g_a1, "--out-glb", g_a2, "--asset", prop,
        "--sdf-npz", sdf2, "--sdf-strength", "0.90",
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ra2 = subprocess.run([PY, f"{LP}/eval_lp_locked.py", prop, g_a2, wdir, "a2"], capture_output=True, text=True, check=True)

    # Closed-loop shading-aware BVH reprojection Pass 1 -> c1
    g_c1 = f"{wdir}/{prop}_c1.glb"
    subprocess.run([
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{LP}/closed_loop_reproject_lp.py", "--",
        "--in-glb", g_a2, "--in-render", f"{wdir}/renders/a2_render.png",
        "--out-glb", g_c1, "--asset", prop, "--strength", "0.80", "--max-res", "1024",
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rc1 = subprocess.run([PY, f"{LP}/eval_lp_locked.py", prop, g_c1, wdir, "c1"], capture_output=True, text=True, check=True)

    # Closed-loop shading-aware BVH reprojection Pass 2 -> c2
    g_c2 = f"{wdir}/{prop}_c2.glb"
    subprocess.run([
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{LP}/closed_loop_reproject_lp.py", "--",
        "--in-glb", g_c1, "--in-render", f"{wdir}/renders/c1_render.png",
        "--out-glb", g_c2, "--asset", prop, "--strength", "0.70", "--max-res", "1024",
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rc2 = subprocess.run([PY, f"{LP}/eval_lp_locked.py", prop, g_c2, wdir, "c2"], capture_output=True, text=True, check=True)
    return (ra2.stdout.strip(), rc1.stdout.strip(), rc2.stdout.strip())

with ThreadPoolExecutor(max_workers=6) as ex:
    for o_a2, o_c1, o_c2 in ex.map(run_one, JOBS):
        print(o_a2)
        print(o_c1)
        print(o_c2)

# Build 3x2 side-by-side contact sheet of c2
cols, rows = 2, 3
tile_w, tile_h = 740, 270
sheet = Image.new("RGB", (cols * tile_w, rows * tile_h), (24, 26, 30))
dr = ImageDraw.Draw(sheet)
for idx, job in enumerate(JOBS):
    prop = job[0]
    wdir = f"{LP}/{prop}/work"
    with open(f"{wdir}/metrics_base.json") as f: mb = json.load(f)
    with open(f"{wdir}/metrics_c2.json") as f: m2 = json.load(f)
    r, c = divmod(idx, cols)
    im = Image.open(f"{wdir}/side_by_side_c2.png").convert("RGB").resize((tile_w - 8, tile_h - 26), Image.Resampling.LANCZOS)
    sheet.paste(im, (c * tile_w + 4, r * tile_h + 22))
    lbl = f"{prop} | IoU {mb['iou']:.3f}->{m2['iou']:.3f} | L1 {mb['l1_fg']:.1f}->{m2['l1_fg']:.1f} | SSIM {mb['ssim']:.3f}->{m2['ssim']:.3f} | c/r={m2['c_over_r']:.2f}"
    dr.text((c * tile_w + 8, r * tile_h + 4), lbl, fill=(235, 240, 245))
sp = f"{LP}/r1_all6_c2_sheet.png"
sheet.save(sp)
print("SAVED_LP_C2_SHEET:", sp)
