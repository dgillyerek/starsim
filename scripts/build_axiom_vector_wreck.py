#!/usr/bin/env python3
"""Reproducible Round 12 build script for axiom_vector_wreck (r11_delight_fix)."""
import subprocess, sys, os
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"
SCRIPT = "/workspace/starsim-99/wrecks/reproject_and_edit_r12.py"
OUT_GLB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "assets", "models", "axiom_vector_wreck.glb")
cmd = [BLENDER, "-b", "--python-exit-code", "1", "--python", SCRIPT, "--", "--out-glb", OUT_GLB] + ['--unit', 'axiom_vector', '--in-glb', '/workspace/starsim-99/wrecks/axiom_vector_wreck/final_v7/axiom_vector_wreck.glb', '--local-warp', '[{"px": 640, "py": 230, "rad_px": 190, "dsx": 0.05, "dsy": 0.14}, {"px": 500, "py": 700, "rad_px": 160, "dsx": 0.04, "dsy": -0.05}, {"px": 380, "py": 820, "rad_px": 110, "dsx": 0.03, "dsy": 0.05}]', '--blend', '0.80', '--gain', '1.32', '--delight', '0.55', '--shadow-lift', '0.09']
subprocess.run(cmd, check=True)
print("Built:", OUT_GLB)
