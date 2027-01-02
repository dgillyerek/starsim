#!/usr/bin/env python3
"""Reproducible Round 12 build script for vanguard_aegis_wreck (new_r12)."""
import subprocess, sys, os
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"
SCRIPT = "/workspace/starsim-99/wrecks/reproject_and_edit_r12.py"
OUT_GLB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "assets", "models", "vanguard_aegis_wreck.glb")
cmd = [BLENDER, "-b", "--python-exit-code", "1", "--python", SCRIPT, "--", "--out-glb", OUT_GLB] + ['--unit', 'vanguard_aegis', '--in-glb', '/workspace/starsim-99/wrecks/vanguard_aegis_wreck/final_v8/vanguard_aegis_wreck.glb', '--local-warp', '[{"px": 645, "py": 720, "rad_px": 155, "dsx": -0.025, "dsy": -0.03}, {"px": 955, "py": 305, "rad_px": 85, "dsx": -0.06, "dsy": -0.02}, {"px": 380, "py": 605, "rad_px": 120, "dsx": 0.025, "dsy": -0.02}]', '--blend', '0.88', '--gain', '1.06', '--delight', '0.22']
subprocess.run(cmd, check=True)
print("Built:", OUT_GLB)
