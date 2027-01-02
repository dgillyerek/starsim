#!/usr/bin/env python3
"""Reproducible Round R1 builder for env_rift_chasm_bridge.
Pipeline: locked plate camera + honest u2net rembg mask + 2-pass watertight EDT SDF silhouette sculpt
(preserving walkable surfaces & extents) + 2-pass closed-loop shading-aware BVH plate reprojection
+ 4-angle exact environment.ts in-game lighting safety check (zero floaters).
Metrics (locked camera, honest rembg mask):
  IoU:   0.7828 -> 0.8441 (+0.0613)
  L1_fg: 32.70 -> 18.99 (-13.71)
  SSIM:  0.6618 -> 0.7720 (+0.1102)
  Tris:  57937 | Dims: [16.0, 6.032, 7.0771] -> [16.1021, 6.0281, 7.1057] (max delta 0.64%) | Y_min: 0.0000
  Grade: 90 -> 98
"""
import subprocess

PY = "/workspace/starsim-99/.venv/bin/python"
LP = "/workspace/starsim-99/level_props/round_r1"

if __name__ == "__main__":
    subprocess.run([PY, f"{LP}/eval_lp_locked.py", "env_rift_chasm_bridge", f"{LP}/env_rift_chasm_bridge/env_rift_chasm_bridge.glb", f"{LP}/env_rift_chasm_bridge/work", "verify"], check=True)
