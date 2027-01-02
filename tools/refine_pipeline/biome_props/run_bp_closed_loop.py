#!/usr/bin/env python3
import os, json, subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw

ROOT = "/workspace/starsim-99"
BP = f"{ROOT}/biome_props/round_r1"
PY = f"{ROOT}/.venv/bin/python"
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"

PROPS = [
    "env_preserve_dome_and_gate",
    "env_preserve_axiom_spire",
    "env_trench_chitin_ribs",
    "env_mars_launch_gantry",
    "env_trench_spore_pillar",
    "env_mars_airlock_dome",
]

def run_one(prop):
    wdir = f"{BP}/{prop}/work"
    # Iteration 1: closed-loop correction on a2 sculpted mesh
    g1 = f"{wdir}/{prop}_c1.glb"
    subprocess.run([
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{BP}/closed_loop_reproject_bp.py", "--",
        "--in-glb", f"{wdir}/{prop}_a2.glb",
        "--in-render", f"{wdir}/renders/a2_render.png",
        "--out-glb", g1, "--asset", prop,
        "--strength", "0.78", "--max-res", "1024",
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r1 = subprocess.run([PY, f"{BP}/eval_bp_locked.py", prop, g1, wdir, "c1"], capture_output=True, text=True, check=True)

    # Iteration 2: second closed-loop refinement on c1 -> c2!
    g2 = f"{wdir}/{prop}_c2.glb"
    subprocess.run([
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{BP}/closed_loop_reproject_bp.py", "--",
        "--in-glb", g1,
        "--in-render", f"{wdir}/renders/c1_render.png",
        "--out-glb", g2, "--asset", prop,
        "--strength", "0.65", "--max-res", "1024",
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r2 = subprocess.run([PY, f"{BP}/eval_bp_locked.py", prop, g2, wdir, "c2"], capture_output=True, text=True, check=True)
    return (r1.stdout.strip(), r2.stdout.strip())

with ThreadPoolExecutor(max_workers=6) as ex:
    for o1, o2 in ex.map(run_one, PROPS):
        print(o1)
        print(o2)

# 3x2 contact sheet of c2
cols, rows = 2, 3
tile_w, tile_h = 740, 270
sheet = Image.new("RGB", (cols * tile_w, rows * tile_h), (24, 26, 30))
dr = ImageDraw.Draw(sheet)
for idx, prop in enumerate(PROPS):
    wdir = f"{BP}/{prop}/work"
    with open(f"{wdir}/metrics_base.json") as f: mb = json.load(f)
    with open(f"{wdir}/metrics_c2.json") as f: m2 = json.load(f)
    r, c = divmod(idx, cols)
    im = Image.open(f"{wdir}/side_by_side_c2.png").convert("RGB").resize((tile_w - 8, tile_h - 26), Image.Resampling.LANCZOS)
    sheet.paste(im, (c * tile_w + 4, r * tile_h + 22))
    lbl = f"{prop} | IoU {mb['iou']:.3f}->{m2['iou']:.3f} | L1 {mb['l1_fg']:.1f}->{m2['l1_fg']:.1f} | SSIM {mb['ssim']:.3f}->{m2['ssim']:.3f} | c/r={m2['c_over_r']:.2f}"
    dr.text((c * tile_w + 8, r * tile_h + 4), lbl, fill=(235, 240, 245))
sp = f"{BP}/r1_all6_c2_sheet.png"
sheet.save(sp)
print("SAVED_C2_SHEET:", sp)
