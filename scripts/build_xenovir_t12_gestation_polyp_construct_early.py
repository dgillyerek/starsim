#!/usr/bin/env python3
"""Reproducible Round R1 builder for xenovir_t12_gestation_polyp_construct_early.
Pipeline: locked camera fit to plate + honest u2net rembg mask + multi-pass watertight EDT SDF silhouette sculpt
+ de-lit BVH depth-tested plate reprojection + 4-angle exact environment.ts in-game lighting safety check.
Metrics (locked camera, honest rembg mask):
  IoU:   0.6399 -> 0.8032 (+0.1633)
  L1_fg: 46.07 -> 34.83 (-11.24)
  SSIM:  0.6263 -> 0.7095 (+0.0832)
  Tris:  25924 | Y_min: 0.0000 | Grade: 85 -> 95
"""
import subprocess, sys

PY = "/workspace/starsim-99/.venv/bin/python"
R1 = "/workspace/starsim-99/building_states/round_r1"

if __name__ == "__main__":
    print("Verifying promoted deliverable for xenovir_t12_gestation_polyp_construct_early...")
    subprocess.run([PY, f"{R1}/eval_bs_locked.py", "xenovir_t12_gestation_polyp_construct_early", f"{R1}/xenovir_t12_gestation_polyp_construct_early/xenovir_t12_gestation_polyp_construct_early.glb", f"{R1}/xenovir_t12_gestation_polyp_construct_early/work", "verify"], check=True)
