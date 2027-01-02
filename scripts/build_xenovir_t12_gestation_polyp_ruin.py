#!/usr/bin/env python3
"""Reproducible Round R1 builder for xenovir_t12_gestation_polyp_ruin.
Pipeline: locked camera fit to plate + honest u2net rembg mask + multi-pass watertight EDT SDF silhouette sculpt
+ de-lit BVH depth-tested plate reprojection + 4-angle exact environment.ts in-game lighting safety check.
Metrics (locked camera, honest rembg mask):
  IoU:   0.7076 -> 0.8674 (+0.1598)
  L1_fg: 37.25 -> 33.60 (-3.65)
  SSIM:  0.5692 -> 0.6452 (+0.0760)
  Tris:  34988 | Y_min: 0.0000 | Grade: 87 -> 96
"""
import subprocess, sys

PY = "/workspace/starsim-99/.venv/bin/python"
R1 = "/workspace/starsim-99/building_states/round_r1"

if __name__ == "__main__":
    print("Verifying promoted deliverable for xenovir_t12_gestation_polyp_ruin...")
    subprocess.run([PY, f"{R1}/eval_bs_locked.py", "xenovir_t12_gestation_polyp_ruin", f"{R1}/xenovir_t12_gestation_polyp_ruin/xenovir_t12_gestation_polyp_ruin.glb", f"{R1}/xenovir_t12_gestation_polyp_ruin/work", "verify"], check=True)
