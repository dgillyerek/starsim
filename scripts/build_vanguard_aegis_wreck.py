#!/usr/bin/env python3
"""Standalone Round 8 build wrapper for vanguard_aegis_wreck (v8a_front).
Run with: /workspace/tools/blender-4.2.3-linux-x64/blender -b --python /workspace/starsim-99/wrecks/vanguard_aegis_wreck/final_v8/build_vanguard_aegis_wreck.py
"""
import sys
from pathlib import Path
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "vanguard_aegis_wreck.glb")
sys.argv = [sys.argv[0], "--"] + ['--unit', 'vanguard_aegis', '--raw-glb', '/workspace/starsim-99/wrecks/vanguard_aegis_wreck/v8_work/trellis_clean_s107.glb', '--out-glb', OUT_GLB, '--target-span', '1.063', '--min-inlier-frac', '0.08', '--slab-cut', '0.022', '--slab-grow', '0.040', '--scale-rgb', '0.95,0.95,0.96']
sys.path.insert(0, "/workspace/starsim-99/wrecks")
import process_trellis_r7
if __name__ == "__main__":
    process_trellis_r7.main()
