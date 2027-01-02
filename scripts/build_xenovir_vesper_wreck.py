#!/usr/bin/env python3
"""Standalone Round 10 build wrapper for xenovir_vesper_wreck (v10p, locked-camera eval).
Run with: /workspace/tools/blender-4.2.3-linux-x64/blender -b --python /workspace/starsim-99/wrecks/xenovir_vesper_wreck/final_v10/build_xenovir_vesper_wreck.py
"""
import sys, runpy
from pathlib import Path
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "xenovir_vesper_wreck.glb")
sys.argv = [sys.argv[0], "--"] + ['--out-glb', OUT_GLB, '--fwd-start', '-0.02', '--len-scale', '0.36', '--narrow-perp', '0.92', '--blend', '0.22', '--scale-rgb', '0.90,0.96,1.02', '--gamma', '1.03']
runpy.run_path('/workspace/starsim-99/wrecks/xenovir_vesper_wreck/v10_work/build_vesper_v10_final.py', run_name="__main__")
