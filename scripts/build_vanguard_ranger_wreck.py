#!/usr/bin/env python3
"""Reproducible Round 11 build script for vanguard_ranger_wreck (locked-camera local edit + BVH depth-tested plate reprojection)."""
import subprocess, sys, os

BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"
SCRIPT = "/workspace/starsim-99/wrecks/reproject_and_edit_r11.py"
OUT_GLB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "assets", "models", "vanguard_ranger_wreck.glb")

cmd = [BLENDER, "-b", "--python-exit-code", "1", "--python", SCRIPT, "--", "--out-glb", OUT_GLB] + ['--unit', 'vanguard_ranger', '--in-glb', '/workspace/starsim-99/wrecks/vanguard_ranger_wreck/final_v9/vanguard_ranger_wreck.glb', '--part-shift=RifleUpper:-0.045,-0.035', '--local-warp', '[{"px": 460, "py": 320, "rad_px": 100, "dsx": 0.03, "dsy": -0.03}, {"px": 220, "py": 560, "rad_px": 115, "dsx": 0.035, "dsy": 0.025}, {"px": 315, "py": 665, "rad_px": 105, "dsx": 0.03, "dsy": 0.035}, {"px": 585, "py": 225, "rad_px": 105, "dsx": -0.01, "dsy": 0.045, "dsz": 0.035}]', '--blend', '0.88', '--gain', '1.42']
subprocess.run(cmd, check=True)
print("Built:", OUT_GLB)
