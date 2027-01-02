#!/usr/bin/env python3
"""Standalone Round 10 build wrapper for xenovir_nyx_wreck (v10e, locked-camera eval).
Run with: /workspace/tools/blender-4.2.3-linux-x64/blender -b --python /workspace/starsim-99/wrecks/xenovir_nyx_wreck/final_v10/build_xenovir_nyx_wreck.py
"""
import sys, runpy
from pathlib import Path
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "xenovir_nyx_wreck.glb")
sys.argv = [sys.argv[0], "--"] + ['--out-glb', OUT_GLB, '--blend', '0.10', '--scale-rgb', '1.04,0.99,1.07', '--gamma', '0.97', '--pool-r', '0.26']
runpy.run_path('/workspace/starsim-99/wrecks/xenovir_nyx_wreck/v10_work/build_nyx_v10_clean.py', run_name="__main__")
