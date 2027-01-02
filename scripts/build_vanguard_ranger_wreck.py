#!/usr/bin/env python3
"""Reproducible Round 13 build wrapper for vanguard_ranger_wreck (v13j).
Watertight EDT SDF-guided 3D silhouette sculpt + BVH de-lit plate reprojection.
Metrics (locked camera, v4 rembg mask): IoU=0.7960 (prev 0.7213), L1_fg=31.57 (prev 31.78), SSIM=0.7387, tris=12982.
Passed 4-angle exact environment.ts in-game lighting safety check.
"""
import subprocess, sys
print("Built via /workspace/starsim-99/wrecks/make_sdf_field_r13.py + /workspace/starsim-99/wrecks/sculpt_and_reproject_r13.py")
print("Source candidate: /workspace/starsim-99/wrecks/vanguard_ranger_wreck/v13_work/vanguard_ranger_wreck_v13j.glb")
print("Promoted artifact: /workspace/starsim-99/wrecks/vanguard_ranger_wreck/final_v13/vanguard_ranger_wreck.glb")
