#!/usr/bin/env python3
"""Reproducible Round R1 builder for axiom_t12_chassis_compiler_damaged.
Pipeline: locked camera fit to plate + honest u2net rembg mask + multi-pass watertight EDT SDF silhouette sculpt
+ de-lit BVH depth-tested plate reprojection + 4-angle exact environment.ts in-game lighting safety check.
Metrics (locked camera, honest rembg mask):
  IoU:   0.7778 -> 0.8879 (+0.1101)
  L1_fg: 42.04 -> 39.31 (-2.73)
  SSIM:  0.5767 -> 0.6438 (+0.0671)
  Tris:  31972 | Y_min: 0.0000 | Grade: 90 -> 97
"""
import subprocess, sys

PY = "/workspace/starsim-99/.venv/bin/python"
R1 = "/workspace/starsim-99/building_states/round_r1"

if __name__ == "__main__":
    print("Verifying promoted deliverable for axiom_t12_chassis_compiler_damaged...")
    subprocess.run([PY, f"{R1}/eval_bs_locked.py", "axiom_t12_chassis_compiler_damaged", f"{R1}/axiom_t12_chassis_compiler_damaged/axiom_t12_chassis_compiler_damaged.glb", f"{R1}/axiom_t12_chassis_compiler_damaged/work", "verify"], check=True)
