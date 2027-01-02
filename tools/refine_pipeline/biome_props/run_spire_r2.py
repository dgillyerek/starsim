#!/usr/bin/env python3
import os, json, subprocess

ROOT = "/workspace/starsim-99"
BP1 = f"{ROOT}/biome_props/round_r1"
BP2 = f"{ROOT}/biome_props/round_r2"
PY = f"{ROOT}/.venv/bin/python"
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"

prop = "env_preserve_axiom_spire"
wdir = f"{BP2}/{prop}/work"
in_glb = f"{BP1}/{prop}/{prop}.glb"
in_render = f"{BP1}/{prop}/work/renders/c2_render.png"

# Fine SDF tighten (max_px=9, sigma=5) -> a1
sdf1 = f"{wdir}/sdf_r2a1.npz"
g_a1 = f"{wdir}/{prop}_r2a1.glb"
subprocess.run([PY, f"{BP1}/make_sdf_field_bp.py", prop, in_render, sdf1, "9", "5"], check=True, stdout=subprocess.DEVNULL)
subprocess.run([
    BLENDER, "-b", "--python-exit-code", "1", "-P", f"{BP1}/sculpt_and_reproject_bp.py", "--",
    "--in-glb", in_glb, "--out-glb", g_a1, "--asset", prop,
    "--sdf-npz", sdf1, "--sdf-strength", "0.95",
], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ra1 = subprocess.run([PY, f"{BP1}/eval_bp_locked.py", prop, g_a1, wdir, "r2a1"], capture_output=True, text=True, check=True)
print(ra1.stdout.strip())

# Closed-loop reprojection pass 1 -> r2c1
g_c1 = f"{wdir}/{prop}_r2c1.glb"
subprocess.run([
    BLENDER, "-b", "--python-exit-code", "1", "-P", f"{BP1}/closed_loop_reproject_bp.py", "--",
    "--in-glb", g_a1, "--in-render", f"{wdir}/renders/r2a1_render.png",
    "--out-glb", g_c1, "--asset", prop, "--strength", "0.78", "--max-res", "1024",
], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
rc1 = subprocess.run([PY, f"{BP1}/eval_bp_locked.py", prop, g_c1, wdir, "r2c1"], capture_output=True, text=True, check=True)
print(rc1.stdout.strip())

# Closed-loop reprojection pass 2 -> r2c2
g_c2 = f"{wdir}/{prop}_r2c2.glb"
subprocess.run([
    BLENDER, "-b", "--python-exit-code", "1", "-P", f"{BP1}/closed_loop_reproject_bp.py", "--",
    "--in-glb", g_c1, "--in-render", f"{wdir}/renders/r2c1_render.png",
    "--out-glb", g_c2, "--asset", prop, "--strength", "0.68", "--max-res", "1024",
], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
rc2 = subprocess.run([PY, f"{BP1}/eval_bp_locked.py", prop, g_c2, wdir, "r2c2"], capture_output=True, text=True, check=True)
print(rc2.stdout.strip())
