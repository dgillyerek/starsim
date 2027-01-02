#!/usr/bin/env python3
"""Reproducible Round 11 build script for axiom_weaver_wreck (locked-camera local edit + BVH depth-tested plate reprojection)."""
import subprocess, sys, os

BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"
SCRIPT = "/workspace/starsim-99/wrecks/reproject_and_edit_r11.py"
OUT_GLB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "assets", "models", "axiom_weaver_wreck.glb")

cmd = [BLENDER, "-b", "--python-exit-code", "1", "--python", SCRIPT, "--", "--out-glb", OUT_GLB] + ['--unit', 'axiom_weaver', '--in-glb', '/workspace/starsim-99/wrecks/axiom_weaver_wreck/final_v10/axiom_weaver_wreck.glb', '--local-warp', '[{"px": 425, "py": 230, "rad_px": 120, "dsx": 0.035, "dsy": -0.055}, {"px": 625, "py": 265, "rad_px": 140, "dsx": 0.025, "dsy": 0.045}, {"px": 310, "py": 560, "rad_px": 135, "dsx": 0.06, "dsy": 0.015}, {"px": 615, "py": 645, "rad_px": 115, "dsx": -0.045, "dsy": 0.035}]', '--add-blobs', '[{"px": 730, "py": 445, "rx": 0.11, "ry": 0.08, "h": 0.11, "z0": 0.0, "style": "crystal", "color": [0.45, 0.82, 0.98], "yaw": 20}, {"px": 730, "py": 520, "rx": 0.09, "ry": 0.06, "h": 0.07, "z0": 0.0, "style": "debris", "color": [0.62, 0.5, 0.28], "yaw": -30}]', '--blend', '0.90', '--gain', '1.72']
subprocess.run(cmd, check=True)
print("Built:", OUT_GLB)
