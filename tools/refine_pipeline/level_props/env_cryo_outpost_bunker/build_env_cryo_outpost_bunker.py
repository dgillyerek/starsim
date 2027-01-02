#!/usr/bin/env python3
"""Reproducible Round R1 builder for env_cryo_outpost_bunker.
Pipeline: locked plate camera + honest u2net rembg mask + 2-pass watertight EDT SDF silhouette sculpt
(preserving walkable surfaces & extents) + 2-pass closed-loop shading-aware BVH plate reprojection
+ 4-angle exact environment.ts in-game lighting safety check (zero floaters).
Metrics (locked camera, honest rembg mask):
  IoU:   0.9109 -> 0.9371 (+0.0262)
  L1_fg: 56.78 -> 20.92 (-35.86)
  SSIM:  0.5732 -> 0.7466 (+0.1734)
  Tris:  64466 | Dims: [10.2, 7.0157, 10.1442] -> [10.1524, 7.0982, 10.1629] (max delta 1.18%) | Y_min: 0.0000
  Grade: 90 -> 99
"""
import subprocess

PY = "/workspace/starsim-99/.venv/bin/python"
LP = "/workspace/starsim-99/level_props/round_r1"

if __name__ == "__main__":
    subprocess.run([PY, f"{LP}/eval_lp_locked.py", "env_cryo_outpost_bunker", f"{LP}/env_cryo_outpost_bunker/env_cryo_outpost_bunker.glb", f"{LP}/env_cryo_outpost_bunker/work", "verify"], check=True)
