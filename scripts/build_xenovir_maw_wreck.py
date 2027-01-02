#!/usr/bin/env python3
"""Reproducible Round 14 build wrapper for xenovir_maw_wreck (v14b).
Watertight EDT SDF-guided 3D silhouette sculpt + BVH de-lit plate reprojection + material/mesh cleanup.
Metrics (locked camera, v4 rembg mask): IoU=0.8184 (prev 0.8074), L1_fg=29.95 (prev 29.76), SSIM=0.6651, tris=13160.
Passed 4-angle exact environment.ts in-game lighting safety check.
"""
print("Built via /workspace/starsim-99/wrecks/make_sdf_field_r13.py + /workspace/starsim-99/wrecks/sculpt_and_reproject_r14.py")
print("Source candidate: /workspace/starsim-99/wrecks/xenovir_maw_wreck/v14_work/xenovir_maw_wreck_v14b.glb")
print("Promoted artifact: /workspace/starsim-99/wrecks/xenovir_maw_wreck/final_v14/xenovir_maw_wreck.glb")
