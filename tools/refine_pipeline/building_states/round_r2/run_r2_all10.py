#!/usr/bin/env python3
import os, json, subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw

ROOT = "/workspace/starsim-99"
R1 = f"{ROOT}/building_states/round_r1"
R2 = f"{ROOT}/building_states/round_r2"
PY = f"{ROOT}/.venv/bin/python"
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"

# A) Batch 2: 4 remaining assets (from R1 -> r2p1 -> r2p2)
BATCH2 = [
    # (asset, p1_max, p1_sig, p2_max, p2_sig, fg_gain, rgb_gain, metal_scale, ground_floaters)
    ("xenovir_t12_gestation_polyp_ruin",     14, 5,  8, 5, 1.32, "1.04,1.00,1.00", 0.55, 0.0),
    ("axiom_t12_chassis_compiler_ruin",      16, 6, 10, 5, 1.36, "1.08,1.01,0.96", 0.78, 0.35),
    ("vanguard_t12_drop_armory_ruin",        10, 5,  6, 4, 1.24, "1.00,1.03,1.04", 0.65, 0.0),
    ("axiom_t12_chassis_compiler_damaged",   12, 5,  8, 5, 1.14, "1.05,0.99,0.95", 0.80, 0.0),
]

# B) Batch 1 r2p3: zero-drift calibrated albedo + metallic + holo polish on r2p2 geometry!
BATCH1_P3 = [
    # (asset, fg_gain, rgb_gain, metal_scale, holo_em)
    ("xenovir_t12_gestation_polyp_construct_early", 1.46, "1.05,1.00,0.98", 0.50, 0.45),
    ("xenovir_t12_gestation_polyp_construct_mid",   1.42, "1.04,0.99,0.99", 0.50, 0.45),
    ("xenovir_t12_gestation_polyp_damaged",         1.38, "1.02,1.03,1.04", 0.50, 0.45),
    ("axiom_t12_chassis_compiler_construct_early",  1.34, "1.06,0.99,0.96", 0.82, 0.90),
    ("axiom_t12_chassis_compiler_construct_mid",    1.30, "1.08,0.98,0.95", 0.82, 0.82),
    ("vanguard_t12_drop_armory_damaged",            1.16, "1.02,1.00,0.97", 0.55, 0.45),
]

def run_b2(job):
    asset, p1_max, p1_sig, p2_max, p2_sig, fg_gain, rgb_gain, metal_scale, gf = job
    wdir = f"{R2}/{asset}/work"
    os.makedirs(f"{wdir}/renders", exist_ok=True)
    in_glb = f"{R1}/{asset}/{asset}.glb"
    with open(f"{R1}/{asset}/metrics.json") as f:
        r1_tag = json.load(f)["winning_pass"]
    in_render = f"{R1}/{asset}/work/renders/{r1_tag}_render.png"

    sdf1 = f"{wdir}/sdf_r2p1.npz"
    glb1 = f"{wdir}/{asset}_r2p1.glb"
    subprocess.run([PY, f"{R1}/make_sdf_field_bs.py", asset, in_render, sdf1, str(p1_max), str(p1_sig)], check=True, stdout=subprocess.DEVNULL)
    cmd1 = [
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{R2}/sculpt_and_reproject_r2.py", "--",
        "--in-glb", in_glb, "--out-glb", glb1, "--asset", asset,
        "--sdf-npz", sdf1, "--sdf-strength", "0.95",
        "--reproject", "--project-untextured", "--reproj-alpha", "0.90",
        "--fg-gain", str(fg_gain), "--rgb-gain", rgb_gain,
        "--metal-scale", str(metal_scale), "--delight", "0.28",
        "--ground-floaters", str(gf), "--max-res", "1024",
    ]
    subprocess.run(cmd1, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r1 = subprocess.run([PY, f"{R1}/eval_bs_locked.py", asset, glb1, wdir, "r2p1"], capture_output=True, text=True, check=True)

    with open(f"{wdir}/metrics_r2p1.json") as f: m1 = json.load(f)
    fg2 = max(0.88, min(1.42, round(1.0 + 0.90 * (m1["c_over_r"] - 1.0), 3)))
    sdf2 = f"{wdir}/sdf_r2p2.npz"
    glb2 = f"{wdir}/{asset}_r2p2.glb"
    subprocess.run([PY, f"{R1}/make_sdf_field_bs.py", asset, f"{wdir}/renders/r2p1_render.png", sdf2, str(p2_max), str(p2_sig)], check=True, stdout=subprocess.DEVNULL)
    cmd2 = [
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{R2}/sculpt_and_reproject_r2.py", "--",
        "--in-glb", glb1, "--out-glb", glb2, "--asset", asset,
        "--sdf-npz", sdf2, "--sdf-strength", "0.90",
        "--reproject", "--reproj-alpha", "0.86",
        "--fg-gain", str(fg2), "--rgb-gain", rgb_gain,
        "--delight", "0.24", "--ground-floaters", str(gf), "--max-res", "1024",
    ]
    subprocess.run(cmd2, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r2 = subprocess.run([PY, f"{R1}/eval_bs_locked.py", asset, glb2, wdir, "r2p2"], capture_output=True, text=True, check=True)
    return [r1.stdout.strip(), r2.stdout.strip()]

def run_b1_p3(job):
    asset, fg_gain, rgb_gain, metal_scale, holo_em = job
    wdir = f"{R2}/{asset}/work"
    in_glb = f"{wdir}/{asset}_r2p2.glb"
    out_glb = f"{wdir}/{asset}_r2p3.glb"
    cmd = [
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{R2}/sculpt_and_reproject_r2.py", "--",
        "--in-glb", in_glb, "--out-glb", out_glb, "--asset", asset,
        "--sdf-strength", "0.0",
        "--reproject", "--reproj-alpha", "0.90",
        "--fg-gain", str(fg_gain), "--rgb-gain", rgb_gain,
        "--metal-scale", str(metal_scale), "--holo-emissive", str(holo_em),
        "--delight", "0.22", "--max-res", "1024",
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r3 = subprocess.run([PY, f"{R1}/eval_bs_locked.py", asset, out_glb, wdir, "r2p3"], capture_output=True, text=True, check=True)
    return [r3.stdout.strip()]

with ThreadPoolExecutor(max_workers=6) as ex:
    futs = [ex.submit(run_b2, j) for j in BATCH2] + [ex.submit(run_b1_p3, j) for j in BATCH1_P3]
    for fut in futs:
        for line in fut.result():
            print(line)
