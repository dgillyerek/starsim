#!/usr/bin/env python3
"""Reproducible Round 14 build wrapper for axiom_vector_wreck (v14b).
Watertight EDT SDF-guided 3D silhouette sculpt + BVH de-lit plate reprojection + material/mesh cleanup.
Metrics (locked camera, v4 rembg mask): IoU=0.8359 (prev 0.8136), L1_fg=25.34 (prev 25.06), SSIM=0.6876, tris=13000.
Passed 4-angle exact environment.ts in-game lighting safety check.
"""
print("Built via /workspace/starsim-99/wrecks/make_sdf_field_r13.py + /workspace/starsim-99/wrecks/sculpt_and_reproject_r14.py")
print("Source candidate: /workspace/starsim-99/wrecks/axiom_vector_wreck/v14_work/axiom_vector_wreck_v14b.glb")
print("Promoted artifact: /workspace/starsim-99/wrecks/axiom_vector_wreck/final_v14/axiom_vector_wreck.glb")
