#!/usr/bin/env python3
"""Standalone Round 7 build wrapper for axiom_tessera_wreck (v7f).
Run with: /workspace/tools/blender-4.2.3-linux-x64/blender -b --python /workspace/starsim-99/wrecks/axiom_tessera_wreck/final_v7/build_axiom_tessera_wreck.py
"""
import sys
from pathlib import Path
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "axiom_tessera_wreck.glb")
sys.argv = [sys.argv[0], "--"] + ['--unit', 'axiom_tessera', '--raw-glb', '/workspace/starsim-99/wrecks/axiom_tessera_wreck/v6_work/trellis_raw_s42.glb', '--out-glb', OUT_GLB, '--target-span', '1.609', '--slab-cut', '0.020', '--slab-grow', '0.038', '--rot-y-deg', '22', '--scale-rgb', '0.94,0.94,0.95']
sys.path.insert(0, "/workspace/starsim-99/wrecks")
import process_trellis_r7
if __name__ == "__main__":
    process_trellis_r7.main()
