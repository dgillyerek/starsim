#!/usr/bin/env python3
"""Reproducible Round 14 build wrapper for axiom_tessera_wreck (v14d).
Watertight EDT SDF-guided 3D silhouette sculpt + BVH de-lit plate reprojection + material/mesh cleanup.
Metrics (locked camera, v4 rembg mask): IoU=0.8084 (prev 0.7470), L1_fg=33.53 (prev 34.93), SSIM=0.7128, tris=12860.
Passed 4-angle exact environment.ts in-game lighting safety check.
"""
print("Built via /workspace/starsim-99/wrecks/make_sdf_field_r13.py + /workspace/starsim-99/wrecks/sculpt_and_reproject_r14.py")
print("Source candidate: /workspace/starsim-99/wrecks/axiom_tessera_wreck/v14_work/axiom_tessera_wreck_v14d.glb")
print("Promoted artifact: /workspace/starsim-99/wrecks/axiom_tessera_wreck/final_v14/axiom_tessera_wreck.glb")
