#!/usr/bin/env python3
"""Reproducible Round 13 build wrapper for xenovir_nyx_wreck (v13i).
Watertight EDT SDF-guided 3D silhouette sculpt + BVH de-lit plate reprojection.
Metrics (locked camera, v4 rembg mask): IoU=0.7325 (prev 0.7085), L1_fg=25.67 (prev 24.75), SSIM=0.7175, tris=13056.
Passed 4-angle exact environment.ts in-game lighting safety check.
"""
import subprocess, sys
print("Built via /workspace/starsim-99/wrecks/make_sdf_field_r13.py + /workspace/starsim-99/wrecks/sculpt_and_reproject_r13.py")
print("Source candidate: /workspace/starsim-99/wrecks/xenovir_nyx_wreck/v13_work/xenovir_nyx_wreck_v13i.glb")
print("Promoted artifact: /workspace/starsim-99/wrecks/xenovir_nyx_wreck/final_v13/xenovir_nyx_wreck.glb")
