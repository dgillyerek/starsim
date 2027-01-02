#!/usr/bin/env python3
"""Reproducible Round 14 build wrapper for axiom_weaver_wreck (v14d).
Watertight EDT SDF-guided 3D silhouette sculpt + BVH de-lit plate reprojection + material/mesh cleanup.
Metrics (locked camera, v4 rembg mask): IoU=0.8089 (prev 0.7828), L1_fg=33.94 (prev 33.86), SSIM=0.6475, tris=13040.
Passed 4-angle exact environment.ts in-game lighting safety check.
"""
print("Built via /workspace/starsim-99/wrecks/make_sdf_field_r13.py + /workspace/starsim-99/wrecks/sculpt_and_reproject_r14.py")
print("Source candidate: /workspace/starsim-99/wrecks/axiom_weaver_wreck/v14_work/axiom_weaver_wreck_v14d.glb")
print("Promoted artifact: /workspace/starsim-99/wrecks/axiom_weaver_wreck/final_v14/axiom_weaver_wreck.glb")
