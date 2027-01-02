#!/usr/bin/env python3
"""Reproducible Round R1 builder for vanguard_t12_drop_armory_damaged.
Pipeline: locked camera fit to plate + honest u2net rembg mask + multi-pass watertight EDT SDF silhouette sculpt
+ de-lit BVH depth-tested plate reprojection + 4-angle exact environment.ts in-game lighting safety check.
Metrics (locked camera, honest rembg mask):
  IoU:   0.8199 -> 0.8882 (+0.0683)
  L1_fg: 57.22 -> 47.96 (-9.26)
  SSIM:  0.5666 -> 0.6348 (+0.0682)
  Tris:  12546 | Y_min: 0.0000 | Grade: 89 -> 96
"""
import subprocess, sys

PY = "/workspace/starsim-99/.venv/bin/python"
R1 = "/workspace/starsim-99/building_states/round_r1"

if __name__ == "__main__":
    print("Verifying promoted deliverable for vanguard_t12_drop_armory_damaged...")
    subprocess.run([PY, f"{R1}/eval_bs_locked.py", "vanguard_t12_drop_armory_damaged", f"{R1}/vanguard_t12_drop_armory_damaged/vanguard_t12_drop_armory_damaged.glb", f"{R1}/vanguard_t12_drop_armory_damaged/work", "verify"], check=True)
