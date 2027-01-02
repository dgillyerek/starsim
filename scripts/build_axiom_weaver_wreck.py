#!/usr/bin/env python3
"""Standalone Round 8 build wrapper for axiom_weaver_wreck (v8e).
Run with: /workspace/tools/blender-4.2.3-linux-x64/blender -b --python /workspace/starsim-99/wrecks/axiom_weaver_wreck/final_v8/build_axiom_weaver_wreck.py
"""
import sys
from pathlib import Path
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "axiom_weaver_wreck.glb")
sys.argv = [sys.argv[0], "--"] + ['--unit', 'axiom_weaver', '--raw-glb', '/workspace/starsim-99/wrecks/axiom_weaver_wreck/v8_work/trellis_lgray_s777.glb', '--out-glb', OUT_GLB, '--target-span', '1.312', '--slab-cut', '0.012', '--slab-grow', '0.022', '--rot-x-deg', '10', '--scale-rgb', '1.05,1.05,1.08', '--gamma', '0.92']
sys.path.insert(0, "/workspace/starsim-99/wrecks")
import process_trellis_r7
if __name__ == "__main__":
    process_trellis_r7.main()
