#!/usr/bin/env python3
import os, json, subprocess
from concurrent.futures import ThreadPoolExecutor

ROOT = "/workspace/starsim-99"
BP = f"{ROOT}/biome_props/round_r1"
PY = f"{ROOT}/.venv/bin/python"
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"

PROPS = [
    ("env_preserve_dome_and_gate", 10, 7, 6, 5),
    ("env_preserve_axiom_spire",   16, 7, 10, 5),
    ("env_trench_chitin_ribs",     14, 7, 8, 5),
    ("env_mars_launch_gantry",     12, 7, 7, 5),
    ("env_trench_spore_pillar",    10, 7, 6, 5),
    ("env_mars_airlock_dome",       6, 6, 4, 5),
]

def run_one(item):
    prop, p1_max, p1_sig, p2_max, p2_sig = item
    wdir = f"{BP}/{prop}/work"
    base_glb = f"{ROOT}/repo/assets/models/{prop}.glb"
    sdf1 = f"{wdir}/sdf_s1.npz"
    sdf2 = f"{wdir}/sdf_s2.npz"

    # Variant A: Pure 2-pass watertight SDF sculpt (preserves original 2048x2048 PBR textures 100% untouched!)
    g_a1 = f"{wdir}/{prop}_a1.glb"
    g_a2 = f"{wdir}/{prop}_a2.glb"
    subprocess.run([
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{BP}/sculpt_and_reproject_bp.py", "--",
        "--in-glb", base_glb, "--out-glb", g_a1, "--asset", prop,
        "--sdf-npz", sdf1, "--sdf-strength", "0.95",
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run([
        BLENDER, "-b", "--python-exit-code", "1", "-P", f"{BP}/sculpt_and_reproject_bp.py", "--",
        "--in-glb", g_a1, "--out-glb", g_a2, "--asset", prop,
        "--sdf-npz", sdf2, "--sdf-strength", "0.90",
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ra = subprocess.run([PY, f"{BP}/eval_bp_locked.py", prop, g_a2, wdir, "a2"], capture_output=True, text=True, check=True)
    return ra.stdout.strip()

with ThreadPoolExecutor(max_workers=6) as ex:
    for line in ex.map(run_one, PROPS):
        print(line)
