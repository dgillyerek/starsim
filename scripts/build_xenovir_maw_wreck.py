#!/usr/bin/env python3
"""Standalone Round 10 build wrapper for xenovir_maw_wreck (v10b, locked-camera eval).
Run with: /workspace/tools/blender-4.2.3-linux-x64/blender -b --python /workspace/starsim-99/wrecks/xenovir_maw_wreck/final_v10/build_xenovir_maw_wreck.py
"""
import sys, runpy
from pathlib import Path
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "xenovir_maw_wreck.glb")
sys.argv = [sys.argv[0], "--"] + ['--in-glb', '/workspace/starsim-99/wrecks/xenovir_maw_wreck/final_v9/xenovir_maw_wreck.glb', '--out-glb', OUT_GLB, '--concept', '/workspace/starsim-99/wrecks/xenovir_maw_wreck/concept_crop.png', '--cmask', '/workspace/starsim-99/wrecks/xenovir_maw_wreck/concept_mask_v4.png', '--blend', '0.0', '--scale-rgb', '1.00,0.99,1.02', '--sat', '1.04', '--gamma', '1.00', '--scale-xyz', '1.02,1.0,1.02']
runpy.run_path('/workspace/starsim-99/wrecks/regrade_plate_r9.py', run_name="__main__")
