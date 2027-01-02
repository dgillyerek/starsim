#!/usr/bin/env python3
import os, json, subprocess
from concurrent.futures import ThreadPoolExecutor

ROOT = "/workspace/starsim-99"
R1 = f"{ROOT}/building_states/round_r1"
R2 = f"{ROOT}/building_states/round_r2"
PY = f"{ROOT}/.venv/bin/python"
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"

# Clean R1 -> r2p5 SDF sculpt + calibrated de-lit reproject (metal_scale=1.0, delight=0.34, reproj_alpha=0.75)
JOBS = [
    ("xenovir_t12_gestation_polyp_ruin",            12, 5, 1.14, 0.34, 0.75),
    ("xenovir_t12_gestation_polyp_construct_early", 16, 6, 1.18, 0.34, 0.75),
    ("xenovir_t12_gestation_polyp_construct_mid",   14, 6, 1.14, 0.34, 0.75),
]

def run_one(job):
    asset, max_px, sig, fg_gain, delight, alpha = job
    wdir = f"{R2}/{asset}/work"
    in_glb = f"{R1}/{asset}/{asset}.glb"
    with open(f"{R1}/{asset}/metrics.json") as f:
        r1_tag = json.load(f)["winning_pass"]
    in_render = f"{R1}/{asset}/work/renders/{r1_tag}_render.png"
    sdf5 = f"{wdir}/sdf_r2p5.npz"
    out_glb = f"{wdir}/{asset}_r2p5.glb"
    subprocess.run([PY, f"{R1}/make_sdf_field_bs.py", asset, in_render, sdf5, str(max_px), str(sig)], check=True, stdout=subprocess.DEVNULL)
    cmd = [
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{R2}/sculpt_and_reproject_r2.py", "--",
        "--in-glb", in_glb, "--out-glb", out_glb, "--asset", asset,
        "--sdf-npz", sdf5, "--sdf-strength", "0.95",
        "--reproject", "--reproj-alpha", str(alpha),
        "--fg-gain", str(fg_gain), "--delight", str(delight),
        "--max-res", "1024",
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r = subprocess.run([PY, f"{R1}/eval_bs_locked.py", asset, out_glb, wdir, "r2p5"], capture_output=True, text=True, check=True)
    return r.stdout.strip()

with ThreadPoolExecutor(max_workers=3) as ex:
    for line in ex.map(run_one, JOBS):
        print(line)
