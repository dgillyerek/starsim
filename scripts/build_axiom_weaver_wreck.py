#!/usr/bin/env python3
"""Standalone Round 10 build wrapper for axiom_weaver_wreck (v10o, locked-camera eval).
Run with: /workspace/tools/blender-4.2.3-linux-x64/blender -b --python /workspace/starsim-99/wrecks/axiom_weaver_wreck/final_v10/build_axiom_weaver_wreck.py
"""
import sys, runpy
from pathlib import Path
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "axiom_weaver_wreck.glb")
sys.argv = [sys.argv[0], "--"] + ['--out-glb', OUT_GLB, '--tx', '0.0', '--ty', '0.0', '--sz', '1.015']
runpy.run_path('/workspace/starsim-99/wrecks/axiom_weaver_wreck/v10_work/build_weaver_shift.py', run_name="__main__")
