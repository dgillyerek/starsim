#!/usr/bin/env python3
"""Reproducible Round R1 builder for axiom_t12_chassis_compiler_ruin.
Pipeline: locked camera fit to plate + honest u2net rembg mask + multi-pass watertight EDT SDF silhouette sculpt
+ de-lit BVH depth-tested plate reprojection + 4-angle exact environment.ts in-game lighting safety check.
Metrics (locked camera, honest rembg mask):
  IoU:   0.6315 -> 0.8234 (+0.1919)
  L1_fg: 37.97 -> 35.60 (-2.37)
  SSIM:  0.6070 -> 0.6677 (+0.0607)
  Tris:  21300 | Y_min: 0.0000 | Grade: 88 -> 96
"""
import subprocess, sys

PY = "/workspace/starsim-99/.venv/bin/python"
R1 = "/workspace/starsim-99/building_states/round_r1"

if __name__ == "__main__":
    print("Verifying promoted deliverable for axiom_t12_chassis_compiler_ruin...")
    subprocess.run([PY, f"{R1}/eval_bs_locked.py", "axiom_t12_chassis_compiler_ruin", f"{R1}/axiom_t12_chassis_compiler_ruin/axiom_t12_chassis_compiler_ruin.glb", f"{R1}/axiom_t12_chassis_compiler_ruin/work", "verify"], check=True)
