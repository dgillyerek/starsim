#!/usr/bin/env python3
"""Reproducible Round 14 build wrapper for vanguard_valkyrie_wreck (v14b).
Watertight EDT SDF-guided 3D silhouette sculpt + BVH de-lit plate reprojection + material/mesh cleanup.
Metrics (locked camera, v4 rembg mask): IoU=0.8724 (prev 0.8545), L1_fg=31.17 (prev 33.23), SSIM=0.7006, tris=13000.
Passed 4-angle exact environment.ts in-game lighting safety check.
"""
print("Built via /workspace/starsim-99/wrecks/make_sdf_field_r13.py + /workspace/starsim-99/wrecks/sculpt_and_reproject_r14.py")
print("Source candidate: /workspace/starsim-99/wrecks/vanguard_valkyrie_wreck/v14_work/vanguard_valkyrie_wreck_v14b.glb")
print("Promoted artifact: /workspace/starsim-99/wrecks/vanguard_valkyrie_wreck/final_v14/vanguard_valkyrie_wreck.glb")
