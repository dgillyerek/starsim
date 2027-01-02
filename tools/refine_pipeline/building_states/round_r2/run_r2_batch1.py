#!/usr/bin/env python3
import os, json, subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw

ROOT = "/workspace/starsim-99"
R1 = f"{ROOT}/building_states/round_r1"
R2 = f"{ROOT}/building_states/round_r2"
PY = f"{ROOT}/.venv/bin/python"
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"

# (asset, p1_max, p1_sig, p2_max, p2_sig, fg_gain, rgb_gain, proj_untex, proj_sacs, proj_holo, holo_em, delight)
JOBS = [
    ("xenovir_t12_gestation_polyp_construct_early", 18, 6, 12, 5, 1.24, "1.06,1.00,0.98", True,  True,  False, 0.45, 0.30),
    ("xenovir_t12_gestation_polyp_construct_mid",   16, 6, 10, 5, 1.18, "1.05,0.99,0.99", True,  True,  False, 0.45, 0.30),
    ("xenovir_t12_gestation_polyp_damaged",         14, 6, 10, 5, 1.24, "1.02,1.04,1.06", True,  True,  False, 0.45, 0.30),
    ("axiom_t12_chassis_compiler_construct_early",  10, 6,  6, 5, 1.08, "1.08,0.98,0.94", True,  False, True,  0.52, 0.28),
    ("axiom_t12_chassis_compiler_construct_mid",    10, 6,  6, 5, 1.08, "1.12,0.96,0.92", True,  False, True,  0.50, 0.28),
    ("vanguard_t12_drop_armory_damaged",            12, 5,  8, 5, 1.04, "1.03,1.01,0.96", True,  False, False, 0.45, 0.28),
]

def run_job(job):
    asset, p1_max, p1_sig, p2_max, p2_sig, fg_gain, rgb_gain, proj_untex, proj_sacs, proj_holo, holo_em, delight = job
    wdir = f"{R2}/{asset}/work"
    os.makedirs(f"{wdir}/renders", exist_ok=True)
    in_glb = f"{R1}/{asset}/{asset}.glb"
    with open(f"{R1}/{asset}/metrics.json") as f:
        m_r1 = json.load(f)
    r1_tag = m_r1["winning_pass"]
    in_render = f"{R1}/{asset}/work/renders/{r1_tag}_render.png"

    # R2 Pass 1: Opaque-only per-texel BVH reproject + SDF tighten
    sdf1 = f"{wdir}/sdf_r2p1.npz"
    glb1 = f"{wdir}/{asset}_r2p1.glb"
    subprocess.run([PY, f"{R1}/make_sdf_field_bs.py", asset, in_render, sdf1, str(p1_max), str(p1_sig)], check=True, stdout=subprocess.DEVNULL)
    cmd1 = [
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{R2}/sculpt_and_reproject_r2.py", "--",
        "--in-glb", in_glb, "--out-glb", glb1, "--asset", asset,
        "--sdf-npz", sdf1, "--sdf-strength", "0.95",
        "--reproject", "--reproj-alpha", "0.90",
        "--fg-gain", str(fg_gain), "--rgb-gain", rgb_gain,
        "--delight", str(delight), "--holo-emissive", str(holo_em), "--max-res", "1024",
    ]
    if proj_untex: cmd1.append("--project-untextured")
    if proj_sacs:  cmd1.append("--project-blend-sacs")
    if proj_holo:  cmd1.append("--project-holo")
    subprocess.run(cmd1, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r1 = subprocess.run([PY, f"{R1}/eval_bs_locked.py", asset, glb1, wdir, "r2p1"], capture_output=True, text=True, check=True)

    # R2 Pass 2: Fine SDF polish + auto-calibrated brightness reprojection
    with open(f"{wdir}/metrics_r2p1.json") as f:
        m1 = json.load(f)
    fg2 = max(0.86, min(1.32, round(1.0 + 0.80 * (m1["c_over_r"] - 1.0), 3)))
    sdf2 = f"{wdir}/sdf_r2p2.npz"
    glb2 = f"{wdir}/{asset}_r2p2.glb"
    subprocess.run([PY, f"{R1}/make_sdf_field_bs.py", asset, f"{wdir}/renders/r2p1_render.png", sdf2, str(p2_max), str(p2_sig)], check=True, stdout=subprocess.DEVNULL)
    cmd2 = [
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{R2}/sculpt_and_reproject_r2.py", "--",
        "--in-glb", glb1, "--out-glb", glb2, "--asset", asset,
        "--sdf-npz", sdf2, "--sdf-strength", "0.90",
        "--reproject", "--reproj-alpha", "0.85",
        "--fg-gain", str(fg2), "--rgb-gain", rgb_gain,
        "--delight", "0.24", "--max-res", "1024",
    ]
    subprocess.run(cmd2, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r2 = subprocess.run([PY, f"{R1}/eval_bs_locked.py", asset, glb2, wdir, "r2p2"], capture_output=True, text=True, check=True)
    return (r1.stdout.strip(), r2.stdout.strip())

with ThreadPoolExecutor(max_workers=6) as ex:
    for o1, o2 in ex.map(run_job, JOBS):
        print(o1)
        print(o2)

# Contact sheet for Batch 1 (6 rows)
tile_w, tile_h = 1080, 260
sheet = Image.new("RGB", (tile_w, len(JOBS) * tile_h), (24, 26, 30))
draw = ImageDraw.Draw(sheet)
for idx, job in enumerate(JOBS):
    asset = job[0]
    wdir = f"{R2}/{asset}/work"
    with open(f"{R1}/{asset}/metrics.json") as f: m1 = json.load(f)
    with open(f"{wdir}/metrics_r2p2.json") as f: m2 = json.load(f)
    im = Image.open(f"{wdir}/side_by_side_r2p2.png").convert("RGB").resize((tile_w - 8, tile_h - 26), Image.Resampling.LANCZOS)
    sheet.paste(im, (4, idx * tile_h + 22))
    lbl = f"{asset} | IoU: {m1['iou']:.4f} -> {m2['iou']:.4f} | L1_fg: {m1['l1_fg']:.2f} -> {m2['l1_fg']:.2f} | SSIM: {m1['ssim']:.4f} -> {m2['ssim']:.4f} | c/r={m2['c_over_r']:.2f}"
    draw.text((8, idx * tile_h + 4), lbl, fill=(235, 240, 245))
sp = f"{R2}/r2_batch1_sheet.png"
sheet.save(sp)
print("SAVED_R2_B1:", sp)
