#!/usr/bin/env python3
import os, json, subprocess
from concurrent.futures import ThreadPoolExecutor

ROOT = "/workspace/starsim-99"
R1 = f"{ROOT}/building_states/round_r1"
PY = f"{ROOT}/.venv/bin/python"
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"

# Pure calibrated de-lit BVH reprojection polish on p4 geometry (zero geometry drift!)
JOBS = [
    ("xenovir_t12_gestation_polyp_construct_early", "p4", 1.44, 0.85, 0.34),
    ("xenovir_t12_gestation_polyp_construct_mid",   "p4", 1.42, 0.85, 0.34),
    ("xenovir_t12_gestation_polyp_ruin",            "p4", 1.32, 0.82, 0.32),
    ("xenovir_t12_gestation_polyp_damaged",         "p4", 1.38, 0.84, 0.32),
    ("axiom_t12_chassis_compiler_ruin",             "p4", 1.40, 0.85, 0.32),
    ("vanguard_t12_drop_armory_ruin",               "p4", 1.34, 0.84, 0.32),
    ("vanguard_t12_drop_armory_damaged",            "p4", 1.24, 0.85, 0.32),
    ("axiom_t12_chassis_compiler_damaged",          "p4", 1.20, 0.82, 0.32),
]

def run_job(job):
    asset, src_tag, fg_gain, alpha, delight = job
    wdir = f"{R1}/{asset}/work"
    in_glb = f"{wdir}/{asset}_{src_tag}.glb"
    out_glb = f"{wdir}/{asset}_p5.glb"
    cmd = [
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{R1}/sculpt_and_reproject_bs.py", "--",
        "--in-glb", in_glb, "--out-glb", out_glb, "--asset", asset,
        "--sdf-strength", "0.0",
        "--reproject", "--reproj-alpha", str(alpha),
        "--fg-gain", str(fg_gain), "--delight", str(delight),
        "--max-res", "1024",
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r = subprocess.run([PY, f"{R1}/eval_bs_locked.py", asset, out_glb, wdir, "p5"], capture_output=True, text=True, check=True)
    return r.stdout.strip()

with ThreadPoolExecutor(max_workers=5) as ex:
    for line in ex.map(run_job, JOBS):
        print(line)
