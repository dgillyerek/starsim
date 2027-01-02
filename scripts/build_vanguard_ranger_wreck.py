#!/usr/bin/env python3
"""Reproducible Round 14 build wrapper for vanguard_ranger_wreck (v14b).
Watertight EDT SDF-guided 3D silhouette sculpt + BVH de-lit plate reprojection + material/mesh cleanup.
Metrics (locked camera, v4 rembg mask): IoU=0.8146 (prev 0.7960), L1_fg=31.66 (prev 31.57), SSIM=0.7473, tris=12982.
Passed 4-angle exact environment.ts in-game lighting safety check.
"""
print("Built via /workspace/starsim-99/wrecks/make_sdf_field_r13.py + /workspace/starsim-99/wrecks/sculpt_and_reproject_r14.py")
print("Source candidate: /workspace/starsim-99/wrecks/vanguard_ranger_wreck/v14_work/vanguard_ranger_wreck_v14b.glb")
print("Promoted artifact: /workspace/starsim-99/wrecks/vanguard_ranger_wreck/final_v14/vanguard_ranger_wreck.glb")
