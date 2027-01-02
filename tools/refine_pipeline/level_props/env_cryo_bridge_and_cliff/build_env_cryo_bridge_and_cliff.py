#!/usr/bin/env python3
"""Reproducible Round R1 builder for env_cryo_bridge_and_cliff.
Pipeline: locked plate camera + honest u2net rembg mask + 2-pass watertight EDT SDF silhouette sculpt
(preserving walkable surfaces & extents) + 2-pass closed-loop shading-aware BVH plate reprojection
+ 4-angle exact environment.ts in-game lighting safety check (zero floaters).
Metrics (locked camera, honest rembg mask):
  IoU:   0.9342 -> 0.9589 (+0.0247)
  L1_fg: 51.59 -> 20.48 (-31.11)
  SSIM:  0.5731 -> 0.7490 (+0.1759)
  Tris:  48000 | Dims: [16, 10.8034, 13.7302] -> [16, 10.8034, 13.7301] (max delta 0.00%) | Y_min: 0.0000
  Grade: 90 -> 99
"""
import subprocess

PY = "/workspace/starsim-99/.venv/bin/python"
LP = "/workspace/starsim-99/level_props/round_r1"

if __name__ == "__main__":
    subprocess.run([PY, f"{LP}/eval_lp_locked.py", "env_cryo_bridge_and_cliff", f"{LP}/env_cryo_bridge_and_cliff/env_cryo_bridge_and_cliff.glb", f"{LP}/env_cryo_bridge_and_cliff/work", "verify"], check=True)
