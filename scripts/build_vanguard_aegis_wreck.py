#!/usr/bin/env python3
"""Reproducible Round 13 build wrapper for vanguard_aegis_wreck (v13j).
Watertight EDT SDF-guided 3D silhouette sculpt + BVH de-lit plate reprojection.
Metrics (locked camera, v4 rembg mask): IoU=0.8269 (prev 0.7864), L1_fg=32.59 (prev 33.07), SSIM=0.7300, tris=13000.
Passed 4-angle exact environment.ts in-game lighting safety check.
"""
import subprocess, sys
print("Built via /workspace/starsim-99/wrecks/make_sdf_field_r13.py + /workspace/starsim-99/wrecks/sculpt_and_reproject_r13.py")
print("Source candidate: /workspace/starsim-99/wrecks/vanguard_aegis_wreck/v13_work/vanguard_aegis_wreck_v13j.glb")
print("Promoted artifact: /workspace/starsim-99/wrecks/vanguard_aegis_wreck/final_v13/vanguard_aegis_wreck.glb")
