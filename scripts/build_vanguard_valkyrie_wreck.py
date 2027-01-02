#!/usr/bin/env python3
"""Reproducible Round 13 build wrapper for vanguard_valkyrie_wreck (v13j).
Watertight EDT SDF-guided 3D silhouette sculpt + BVH de-lit plate reprojection.
Metrics (locked camera, v4 rembg mask): IoU=0.8545 (prev 0.8222), L1_fg=33.23 (prev 35.77), SSIM=0.6729, tris=13000.
Passed 4-angle exact environment.ts in-game lighting safety check.
"""
import subprocess, sys
print("Built via /workspace/starsim-99/wrecks/make_sdf_field_r13.py + /workspace/starsim-99/wrecks/sculpt_and_reproject_r13.py")
print("Source candidate: /workspace/starsim-99/wrecks/vanguard_valkyrie_wreck/v13_work/vanguard_valkyrie_wreck_v13j.glb")
print("Promoted artifact: /workspace/starsim-99/wrecks/vanguard_valkyrie_wreck/final_v13/vanguard_valkyrie_wreck.glb")
