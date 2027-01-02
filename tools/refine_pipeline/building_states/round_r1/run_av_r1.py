#!/usr/bin/env python3
import os, json, subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw

ROOT = "/workspace/starsim-99"
R1 = f"{ROOT}/building_states/round_r1"
PY = f"{ROOT}/.venv/bin/python"
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"

JOBS = [
    # (asset, p1_max, p1_sig, p2_max, p2_sig, fg_gain, proj_untex, reproj_alpha)
    ("axiom_t12_chassis_compiler_ruin",            36, 10, 24, 7, 1.28, True, 0.85),
    ("vanguard_t12_drop_armory_ruin",              22, 9,  14, 6, 0.96, True, 0.85),
    ("vanguard_t12_drop_armory_damaged",           24, 9,  14, 6, 1.06, True, 0.86),
    ("axiom_t12_chassis_compiler_damaged",         28, 10, 18, 7, 1.24, True, 0.84),
    ("axiom_t12_chassis_compiler_construct_early", 20, 9,  12, 6, 1.18, True, 0.84),
    ("axiom_t12_chassis_compiler_construct_mid",   24, 9,  14, 6, 1.08, True, 0.84),
]

def run_job(job):
    asset, p1_max, p1_sig, p2_max, p2_sig, fg_gain, proj_untex, reproj_alpha = job
    wdir = f"{R1}/{asset}/work"
    base_glb = f"{ROOT}/repo/assets/models/{asset}.glb"
    base_render = f"{wdir}/renders/base_render.png"

    sdf1 = f"{wdir}/sdf_p1.npz"
    glb1 = f"{wdir}/{asset}_p1.glb"
    subprocess.run([PY, f"{R1}/make_sdf_field_bs.py", asset, base_render, sdf1, str(p1_max), str(p1_sig)], check=True, stdout=subprocess.DEVNULL)
    cmd1 = [
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{R1}/sculpt_and_reproject_bs.py", "--",
        "--in-glb", base_glb, "--out-glb", glb1, "--asset", asset,
        "--sdf-npz", sdf1, "--sdf-strength", "1.0",
        "--reproject", "--reproj-alpha", str(reproj_alpha),
        "--fg-gain", str(fg_gain), "--delight", "0.42",
        "--max-res", "1024",
    ]
    if proj_untex:
        cmd1.append("--project-untextured")
    subprocess.run(cmd1, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r1 = subprocess.run([PY, f"{R1}/eval_bs_locked.py", asset, glb1, wdir, "p1"], capture_output=True, text=True, check=True)

    p1_render = f"{wdir}/renders/p1_render.png"
    with open(f"{wdir}/metrics_p1.json") as f:
        m1 = json.load(f)
    fg2 = max(0.84, min(1.30, round(1.0 + 0.65 * (m1["c_over_r"] - 1.0), 3)))
    sdf2 = f"{wdir}/sdf_p2.npz"
    glb2 = f"{wdir}/{asset}_p2.glb"
    subprocess.run([PY, f"{R1}/make_sdf_field_bs.py", asset, p1_render, sdf2, str(p2_max), str(p2_sig)], check=True, stdout=subprocess.DEVNULL)
    cmd2 = [
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{R1}/sculpt_and_reproject_bs.py", "--",
        "--in-glb", glb1, "--out-glb", glb2, "--asset", asset,
        "--sdf-npz", sdf2, "--sdf-strength", "0.95",
        "--reproject", "--reproj-alpha", "0.60",
        "--fg-gain", str(fg2), "--delight", "0.35",
        "--max-res", "1024",
    ]
    subprocess.run(cmd2, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r2 = subprocess.run([PY, f"{R1}/eval_bs_locked.py", asset, glb2, wdir, "p2"], capture_output=True, text=True, check=True)
    return (r1.stdout.strip(), r2.stdout.strip())

with ThreadPoolExecutor(max_workers=6) as ex:
    res = list(ex.map(run_job, JOBS))
for o1, o2 in res:
    print(o1)
    print(o2)

# Build 6-row contact sheet
tile_w, tile_h = 1080, 270
sheet = Image.new("RGB", (tile_w, len(JOBS) * tile_h), (24, 26, 30))
draw = ImageDraw.Draw(sheet)
for idx, job in enumerate(JOBS):
    asset = job[0]
    wdir = f"{R1}/{asset}/work"
    with open(f"{wdir}/metrics_base.json") as f: mb = json.load(f)
    with open(f"{wdir}/metrics_p2.json") as f: m2 = json.load(f)
    im = Image.open(f"{wdir}/side_by_side_p2.png").convert("RGB").resize((tile_w - 8, tile_h - 26), Image.Resampling.LANCZOS)
    sheet.paste(im, (4, idx * tile_h + 22))
    lbl = f"{asset} | IoU: {mb['iou']:.4f} -> {m2['iou']:.4f} | L1_fg: {mb['l1_fg']:.2f} -> {m2['l1_fg']:.2f} | SSIM: {mb['ssim']:.4f} -> {m2['ssim']:.4f} | c/r={m2['c_over_r']:.2f}"
    draw.text((8, idx * tile_h + 4), lbl, fill=(235, 240, 245))
sp = f"{R1}/axiom_vanguard_p2_sheet.png"
sheet.save(sp)
print("SAVED:", sp)
