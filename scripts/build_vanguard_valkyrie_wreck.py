#!/usr/bin/env python3
"""Standalone Round 7 build wrapper for vanguard_valkyrie_wreck (v7c).
Run with: /workspace/tools/blender-4.2.3-linux-x64/blender -b --python /workspace/starsim-99/wrecks/vanguard_valkyrie_wreck/final_v7/build_vanguard_valkyrie_wreck.py
"""
import sys
from pathlib import Path
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "vanguard_valkyrie_wreck.glb")
sys.argv = [sys.argv[0], "--"] + ['--unit', 'vanguard_valkyrie', '--raw-glb', '/workspace/starsim-99/wrecks/vanguard_valkyrie_wreck/v7_work/trellis_clean_s107.glb', '--out-glb', OUT_GLB, '--target-span', '1.285', '--slab-cut', '0.025', '--slab-grow', '0.048', '--scale-rgb', '0.95,0.95,0.96']
sys.path.insert(0, "/workspace/starsim-99/wrecks")
import process_trellis_r7
if __name__ == "__main__":
    process_trellis_r7.main()
