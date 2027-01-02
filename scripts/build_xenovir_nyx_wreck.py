#!/usr/bin/env python3
"""Reproducible Round 12 build script for xenovir_nyx_wreck (new_r12)."""
import subprocess, sys, os
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"
SCRIPT = "/workspace/starsim-99/wrecks/reproject_and_edit_r12.py"
OUT_GLB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "assets", "models", "xenovir_nyx_wreck.glb")
cmd = [BLENDER, "-b", "--python-exit-code", "1", "--python", SCRIPT, "--", "--out-glb", OUT_GLB] + ['--unit', 'xenovir_nyx', '--in-glb', '/workspace/starsim-99/wrecks/xenovir_nyx_wreck/final_v10/xenovir_nyx_wreck.glb', '--part-scale=NyxPool_Belly:0.75,0.68,1.0', '--part-shift=NyxPool_Scythes:0.05,-0.02', '--local-warp', '[{"px": 660, "py": 215, "rad_px": 130, "dsx": 0.0, "dsy": 0.03}, {"px": 895, "py": 425, "rad_px": 90, "dsx": -0.025, "dsy": 0.01}]', '--blend', '0.82', '--gain', '1.65', '--delight', '0.55', '--shadow-lift', '0.08']
subprocess.run(cmd, check=True)
print("Built:", OUT_GLB)
