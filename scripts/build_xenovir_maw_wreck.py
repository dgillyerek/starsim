#!/usr/bin/env python3
"""Standalone Round 9 build wrapper for xenovir_maw_wreck (v9e).
Run with: /workspace/tools/blender-4.2.3-linux-x64/blender -b --python /workspace/starsim-99/wrecks/xenovir_maw_wreck/final_v9/build_xenovir_maw_wreck.py
"""
import sys
from pathlib import Path
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "xenovir_maw_wreck.glb")
sys.argv = [sys.argv[0], "--"] + ['--in-glb', '/workspace/starsim-99/wrecks/xenovir_maw_wreck/final_v6/xenovir_maw_wreck.glb', '--out-glb', OUT_GLB, '--concept', '/workspace/starsim-99/wrecks/xenovir_maw_wreck/concept_crop.png', '--cmask', '/workspace/starsim-99/wrecks/xenovir_maw_wreck/concept_mask_v4.png', '--blend', '0.20', '--scale-rgb', '0.98,0.95,1.06', '--sat', '1.08', '--gamma', '1.02', '--scale-xyz', '1.03,1.0,1.0']
sys.path.insert(0, "/workspace/starsim-99/wrecks")
import regrade_plate_r9
if __name__ == "__main__":
    regrade_plate_r9.main()
