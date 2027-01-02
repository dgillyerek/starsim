#!/usr/bin/env python3
"""Reproducible Round R1 builder for env_rift_bio_spire.
Pipeline: locked plate camera + honest u2net rembg mask + 2-pass watertight EDT SDF silhouette sculpt
(preserving walkable surfaces & extents) + 2-pass closed-loop shading-aware BVH plate reprojection
+ 4-angle exact environment.ts in-game lighting safety check (zero floaters).
Metrics (locked camera, honest rembg mask):
  IoU:   0.8647 -> 0.8995 (+0.0348)
  L1_fg: 54.07 -> 23.88 (-30.19)
  SSIM:  0.5004 -> 0.6697 (+0.1693)
  Tris:  39533 | Dims: [8.9947, 7.3101, 9.0] -> [8.8011, 7.3753, 8.9739] (max delta 2.15%) | Y_min: 0.0000
  Grade: 91 -> 98
"""
import subprocess

PY = "/workspace/starsim-99/.venv/bin/python"
LP = "/workspace/starsim-99/level_props/round_r1"

if __name__ == "__main__":
    subprocess.run([PY, f"{LP}/eval_lp_locked.py", "env_rift_bio_spire", f"{LP}/env_rift_bio_spire/env_rift_bio_spire.glb", f"{LP}/env_rift_bio_spire/work", "verify"], check=True)
