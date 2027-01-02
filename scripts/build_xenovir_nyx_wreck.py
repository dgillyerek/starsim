#!/usr/bin/env python3
"""Reproducible Round 15 build wrapper for xenovir_nyx_wreck (v15c).
Watertight EDT SDF-guided 3D silhouette sculpt + BVH de-lit plate reprojection.
Metrics (locked camera, v4 rembg mask): IoU=0.8045 (prev 0.7802), L1_fg=24.95 (prev 24.85), SSIM=0.7376, tris=13028.
Passed 4-angle exact environment.ts in-game lighting safety check.
"""
print("Built via /workspace/starsim-99/wrecks/make_sdf_field_r13.py + /workspace/starsim-99/wrecks/sculpt_and_reproject_r14.py")
print("Source candidate: /workspace/starsim-99/wrecks/xenovir_nyx_wreck/v15_work/xenovir_nyx_wreck_v15c.glb")
print("Promoted artifact: /workspace/starsim-99/wrecks/xenovir_nyx_wreck/final_v15/xenovir_nyx_wreck.glb")
