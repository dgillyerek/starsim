#!/usr/bin/env python3
"""Reproducible Round 11 build script for xenovir_maw_wreck (locked-camera local edit + BVH depth-tested plate reprojection)."""
import subprocess, sys, os

BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"
SCRIPT = "/workspace/starsim-99/wrecks/reproject_and_edit_r11.py"
OUT_GLB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "assets", "models", "xenovir_maw_wreck.glb")

cmd = [BLENDER, "-b", "--python-exit-code", "1", "--python", SCRIPT, "--", "--out-glb", OUT_GLB] + ['--unit', 'xenovir_maw', '--in-glb', '/workspace/starsim-99/wrecks/xenovir_maw_wreck/final_v10/xenovir_maw_wreck.glb', '--add-blobs', '[{"px": 735, "py": 280, "rx": 0.22, "ry": 0.1, "h": 0.16, "style": "tail", "color": [0.28, 0.22, 0.34], "yaw": 20}, {"px": 285, "py": 565, "rx": 0.11, "ry": 0.085, "h": 0.11, "style": "debris", "color": [0.3, 0.25, 0.34], "yaw": -25}]', '--blend', '0.90', '--gain', '1.70']
subprocess.run(cmd, check=True)
print("Built:", OUT_GLB)
