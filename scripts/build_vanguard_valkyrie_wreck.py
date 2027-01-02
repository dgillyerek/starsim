#!/usr/bin/env python3
"""Reproducible Round 12 build script for vanguard_valkyrie_wreck (new_r12)."""
import subprocess, sys, os
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"
SCRIPT = "/workspace/starsim-99/wrecks/reproject_and_edit_r12.py"
OUT_GLB = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "assets", "models", "vanguard_valkyrie_wreck.glb")
cmd = [BLENDER, "-b", "--python-exit-code", "1", "--python", SCRIPT, "--", "--out-glb", OUT_GLB] + ['--unit', 'vanguard_valkyrie', '--in-glb', '/workspace/starsim-99/wrecks/vanguard_valkyrie_wreck/final_v7/vanguard_valkyrie_wreck.glb', '--local-warp', '[{"px": 505, "py": 905, "rad_px": 95, "dsx": 0.0, "dsy": 0.025}, {"px": 765, "py": 590, "rad_px": 135, "dsx": 0.03, "dsy": -0.01}, {"px": 545, "py": 120, "rad_px": 85, "dsx": 0.0, "dsy": -0.025}]', '--blend', '0.82', '--gain', '1.44', '--delight', '0.42', '--shadow-lift', '0.05']
subprocess.run(cmd, check=True)
print("Built:", OUT_GLB)
