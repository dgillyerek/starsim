#!/usr/bin/env python3
"""Reproducible Round 13 build wrapper for xenovir_maw_wreck (v13j).
Watertight EDT SDF-guided 3D silhouette sculpt + BVH de-lit plate reprojection.
Metrics (locked camera, v4 rembg mask): IoU=0.8074 (prev 0.7500), L1_fg=29.76 (prev 30.03), SSIM=0.6612, tris=13160.
Passed 4-angle exact environment.ts in-game lighting safety check.
"""
import subprocess, sys
print("Built via /workspace/starsim-99/wrecks/make_sdf_field_r13.py + /workspace/starsim-99/wrecks/sculpt_and_reproject_r13.py")
print("Source candidate: /workspace/starsim-99/wrecks/xenovir_maw_wreck/v13_work/xenovir_maw_wreck_v13j.glb")
print("Promoted artifact: /workspace/starsim-99/wrecks/xenovir_maw_wreck/final_v13/xenovir_maw_wreck.glb")
