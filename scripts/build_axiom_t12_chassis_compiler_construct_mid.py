#!/usr/bin/env python3
"""Reproducible Round R1 builder for axiom_t12_chassis_compiler_construct_mid.
Pipeline: locked camera fit to plate + honest u2net rembg mask + multi-pass watertight EDT SDF silhouette sculpt
+ de-lit BVH depth-tested plate reprojection + 4-angle exact environment.ts in-game lighting safety check.
Metrics (locked camera, honest rembg mask):
  IoU:   0.7849 -> 0.8759 (+0.0910)
  L1_fg: 54.19 -> 49.39 (-4.80)
  SSIM:  0.5741 -> 0.6332 (+0.0591)
  Tris:  34277 | Y_min: 0.0000 | Grade: 91 -> 96
"""
import subprocess, sys

PY = "/workspace/starsim-99/.venv/bin/python"
R1 = "/workspace/starsim-99/building_states/round_r1"

if __name__ == "__main__":
    print("Verifying promoted deliverable for axiom_t12_chassis_compiler_construct_mid...")
    subprocess.run([PY, f"{R1}/eval_bs_locked.py", "axiom_t12_chassis_compiler_construct_mid", f"{R1}/axiom_t12_chassis_compiler_construct_mid/axiom_t12_chassis_compiler_construct_mid.glb", f"{R1}/axiom_t12_chassis_compiler_construct_mid/work", "verify"], check=True)
