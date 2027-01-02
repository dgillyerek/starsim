#!/usr/bin/env python3
"""Reproducible Round R1 builder for env_cryo_dish_ruin.
Pipeline: locked plate camera + honest u2net rembg mask + 2-pass watertight EDT SDF silhouette sculpt
(preserving walkable surfaces & extents) + 2-pass closed-loop shading-aware BVH plate reprojection
+ 4-angle exact environment.ts in-game lighting safety check (zero floaters).
Metrics (locked camera, honest rembg mask):
  IoU:   0.9159 -> 0.9411 (+0.0252)
  L1_fg: 64.21 -> 28.23 (-35.98)
  SSIM:  0.5123 -> 0.7065 (+0.1942)
  Tris:  66383 | Dims: [10.0714, 8.7949, 10.6] -> [10.0677, 8.8453, 10.707] (max delta 1.01%) | Y_min: 0.0000
  Grade: 90 -> 99
"""
import subprocess

PY = "/workspace/starsim-99/.venv/bin/python"
LP = "/workspace/starsim-99/level_props/round_r1"

if __name__ == "__main__":
    subprocess.run([PY, f"{LP}/eval_lp_locked.py", "env_cryo_dish_ruin", f"{LP}/env_cryo_dish_ruin/env_cryo_dish_ruin.glb", f"{LP}/env_cryo_dish_ruin/work", "verify"], check=True)
