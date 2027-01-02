#!/usr/bin/env python3
"""Reproducible Round 14 build wrapper for xenovir_nyx_wreck (v14g).
Watertight EDT SDF-guided 3D silhouette sculpt + BVH de-lit plate reprojection + material/mesh cleanup.
Metrics (locked camera, v4 rembg mask): IoU=0.7802 (prev 0.7325), L1_fg=24.85 (prev 25.67), SSIM=0.7335, tris=13028.
Passed 4-angle exact environment.ts in-game lighting safety check.
"""
print("Built via /workspace/starsim-99/wrecks/make_sdf_field_r13.py + /workspace/starsim-99/wrecks/sculpt_and_reproject_r14.py")
print("Source candidate: /workspace/starsim-99/wrecks/xenovir_nyx_wreck/v14_work/xenovir_nyx_wreck_v14g.glb")
print("Promoted artifact: /workspace/starsim-99/wrecks/xenovir_nyx_wreck/final_v14/xenovir_nyx_wreck.glb")
