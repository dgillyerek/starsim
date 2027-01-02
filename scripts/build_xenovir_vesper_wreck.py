#!/usr/bin/env python3
"""Reproducible Round 11 build script for xenovir_vesper_wreck (locked-camera local edit + BVH depth-tested plate reprojection)."""
import subprocess, sys, os

BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"
SCRIPT = "/workspace/starsim-99/wrecks/reproject_and_edit_r11.py"
OUT_GLB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "assets", "models", "xenovir_vesper_wreck.glb")

cmd = [BLENDER, "-b", "--python-exit-code", "1", "--python", SCRIPT, "--", "--out-glb", OUT_GLB] + ['--unit', 'xenovir_vesper', '--in-glb', '/workspace/starsim-99/wrecks/xenovir_vesper_wreck/final_v10/xenovir_vesper_wreck.glb', '--local-warp', '[{"px": 330, "py": 350, "rad_px": 140, "dsx": 0.05, "dsy": -0.01}, {"px": 685, "py": 390, "rad_px": 110, "dsx": -0.035, "dsy": 0.01}, {"px": 510, "py": 185, "rad_px": 120, "dsx": 0.0, "dsy": 0.035}, {"px": 655, "py": 720, "rad_px": 150, "dsx": 0.03, "dsy": -0.04}]', '--blend', '0.88', '--gain', '1.18']
subprocess.run(cmd, check=True)
print("Built:", OUT_GLB)
