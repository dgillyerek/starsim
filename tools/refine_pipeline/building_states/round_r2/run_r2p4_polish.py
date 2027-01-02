#!/usr/bin/env python3
import os, json, subprocess
from concurrent.futures import ThreadPoolExecutor

ROOT = "/workspace/starsim-99"
R1 = f"{ROOT}/building_states/round_r1"
R2 = f"{ROOT}/building_states/round_r2"
PY = f"{ROOT}/.venv/bin/python"
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"

# Pure calibrated de-lit reprojection (delight=0.38, original metal_scale=1.0 on r2p2 geometry!)
# (asset, src_tag, fg_gain, rgb_gain, delight, reproj_alpha)
JOBS = [
    ("xenovir_t12_gestation_polyp_construct_early", "r2p2", 1.32, "1.03,1.00,0.99", 0.38, 0.88),
    ("xenovir_t12_gestation_polyp_construct_mid",   "r2p2", 1.30, "1.02,0.99,0.99", 0.38, 0.88),
    ("xenovir_t12_gestation_polyp_damaged",         "r2p2", 1.24, "1.01,1.02,1.03", 0.38, 0.88),
    ("xenovir_t12_gestation_polyp_ruin",            "r2p2", 1.22, "1.02,1.00,1.00", 0.38, 0.88),
    ("axiom_t12_chassis_compiler_ruin",             "r2p2", 1.30, "1.06,1.00,0.97", 0.36, 0.88),
    ("vanguard_t12_drop_armory_ruin",               "r2p2", 1.22, "1.00,1.02,1.03", 0.36, 0.88),
    ("axiom_t12_chassis_compiler_damaged",          "r2p2", 1.12, "1.04,0.99,0.96", 0.36, 0.88),
]

def run_one(job):
    asset, src_tag, fg_gain, rgb_gain, delight, alpha = job
    wdir = f"{R2}/{asset}/work"
    in_glb = f"{wdir}/{asset}_{src_tag}.glb"
    out_glb = f"{wdir}/{asset}_r2p4.glb"
    cmd = [
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{R2}/sculpt_and_reproject_r2.py", "--",
        "--in-glb", in_glb, "--out-glb", out_glb, "--asset", asset,
        "--sdf-strength", "0.0",
        "--reproject", "--reproj-alpha", str(alpha),
        "--fg-gain", str(fg_gain), "--rgb-gain", rgb_gain,
        "--delight", str(delight), "--max-res", "1024",
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r = subprocess.run([PY, f"{R1}/eval_bs_locked.py", asset, out_glb, wdir, "r2p4"], capture_output=True, text=True, check=True)
    return r.stdout.strip()

with ThreadPoolExecutor(max_workers=7) as ex:
    for line in ex.map(run_one, JOBS):
        print(line)
