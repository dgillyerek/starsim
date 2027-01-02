#!/usr/bin/env python3
"""Reproducible Round 12 build script for axiom_tessera_wreck (new_r12)."""
import subprocess, sys, os
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"
SCRIPT = "/workspace/starsim-99/wrecks/reproject_and_edit_r12.py"
OUT_GLB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "assets", "models", "axiom_tessera_wreck.glb")
cmd = [BLENDER, "-b", "--python-exit-code", "1", "--python", SCRIPT, "--", "--out-glb", OUT_GLB] + ['--unit', 'axiom_tessera', '--in-glb', '/workspace/starsim-99/wrecks/axiom_tessera_wreck/final_v9/axiom_tessera_wreck.glb', '--part-shift=EnergyCube:-0.12,-0.17', '--part-scale=EnergyCube:1.16,1.16,1.12', '--local-warp', '[{"px": 470, "py": 660, "rad_px": 165, "dsx": 0.055, "dsy": -0.05}, {"px": 430, "py": 760, "rad_px": 130, "dsx": 0.035, "dsy": -0.02}, {"px": 810, "py": 240, "rad_px": 110, "dsx": -0.025, "dsy": -0.03}, {"px": 575, "py": 185, "rad_px": 95, "dsx": -0.015, "dsy": -0.02}]', '--blend', '0.82', '--gain', '1.52', '--delight', '0.45', '--shadow-lift', '0.07']
subprocess.run(cmd, check=True)
print("Built:", OUT_GLB)
