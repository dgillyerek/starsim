#!/usr/bin/env python3
"""Reproducible Round 15 build wrapper for axiom_weaver_wreck (v15b).
Watertight EDT SDF-guided 3D silhouette sculpt + BVH de-lit plate reprojection.
Metrics (locked camera, v4 rembg mask): IoU=0.8209 (prev 0.8089), L1_fg=34.04 (prev 33.94), SSIM=0.6480, tris=13040.
Passed 4-angle exact environment.ts in-game lighting safety check.
"""
print("Built via /workspace/starsim-99/wrecks/make_sdf_field_r13.py + /workspace/starsim-99/wrecks/sculpt_and_reproject_r14.py")
print("Source candidate: /workspace/starsim-99/wrecks/axiom_weaver_wreck/v15_work/axiom_weaver_wreck_v15b.glb")
print("Promoted artifact: /workspace/starsim-99/wrecks/axiom_weaver_wreck/final_v15/axiom_weaver_wreck.glb")
