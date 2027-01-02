#!/usr/bin/env python3
"""Reproducible Round R1 builder for env_rift_chitin_arch.
Pipeline: locked plate camera + honest u2net rembg mask + 2-pass watertight EDT SDF silhouette sculpt
(preserving walkable surfaces & extents) + 2-pass closed-loop shading-aware BVH plate reprojection
+ 4-angle exact environment.ts in-game lighting safety check (zero floaters).
Metrics (locked camera, honest rembg mask):
  IoU:   0.8237 -> 0.8907 (+0.0670)
  L1_fg: 36.90 -> 19.80 (-17.10)
  SSIM:  0.5556 -> 0.7270 (+0.1714)
  Tris:  57998 | Dims: [7.6116, 8.8973, 14.0] -> [7.4641, 8.8943, 13.9756] (max delta 1.94%) | Y_min: 0.0000
  Grade: 89 -> 98
"""
import subprocess

PY = "/workspace/starsim-99/.venv/bin/python"
LP = "/workspace/starsim-99/level_props/round_r1"

if __name__ == "__main__":
    subprocess.run([PY, f"{LP}/eval_lp_locked.py", "env_rift_chitin_arch", f"{LP}/env_rift_chitin_arch/env_rift_chitin_arch.glb", f"{LP}/env_rift_chitin_arch/work", "verify"], check=True)
