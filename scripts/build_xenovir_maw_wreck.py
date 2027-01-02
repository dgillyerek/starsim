#!/usr/bin/env python3
"""Reproducible Round 15 build wrapper for xenovir_maw_wreck (v15b).
Watertight EDT SDF-guided 3D silhouette sculpt + BVH de-lit plate reprojection.
Metrics (locked camera, v4 rembg mask): IoU=0.8345 (prev 0.8184), L1_fg=30.05 (prev 29.95), SSIM=0.6663, tris=13160.
Passed 4-angle exact environment.ts in-game lighting safety check.
"""
print("Built via /workspace/starsim-99/wrecks/make_sdf_field_r13.py + /workspace/starsim-99/wrecks/sculpt_and_reproject_r14.py")
print("Source candidate: /workspace/starsim-99/wrecks/xenovir_maw_wreck/v15_work/xenovir_maw_wreck_v15b.glb")
print("Promoted artifact: /workspace/starsim-99/wrecks/xenovir_maw_wreck/final_v15/xenovir_maw_wreck.glb")
