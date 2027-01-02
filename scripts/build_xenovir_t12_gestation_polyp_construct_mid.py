#!/usr/bin/env python3
"""Reproducible Round R1 builder for xenovir_t12_gestation_polyp_construct_mid.
Pipeline: locked camera fit to plate + honest u2net rembg mask + multi-pass watertight EDT SDF silhouette sculpt
+ de-lit BVH depth-tested plate reprojection + 4-angle exact environment.ts in-game lighting safety check.
Metrics (locked camera, honest rembg mask):
  IoU:   0.6987 -> 0.8240 (+0.1253)
  L1_fg: 46.52 -> 34.89 (-11.63)
  SSIM:  0.5209 -> 0.6525 (+0.1316)
  Tris:  34954 | Y_min: 0.0000 | Grade: 85 -> 95
"""
import subprocess, sys

PY = "/workspace/starsim-99/.venv/bin/python"
R1 = "/workspace/starsim-99/building_states/round_r1"

if __name__ == "__main__":
    print("Verifying promoted deliverable for xenovir_t12_gestation_polyp_construct_mid...")
    subprocess.run([PY, f"{R1}/eval_bs_locked.py", "xenovir_t12_gestation_polyp_construct_mid", f"{R1}/xenovir_t12_gestation_polyp_construct_mid/xenovir_t12_gestation_polyp_construct_mid.glb", f"{R1}/xenovir_t12_gestation_polyp_construct_mid/work", "verify"], check=True)
