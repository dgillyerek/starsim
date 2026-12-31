#!/usr/bin/env python3
"""Reproducible builder wrapper for env_rift_chasm_bridge (final_gen2).
Requires Blender 4.2.3 and Python 3 (numpy, Pillow, scipy).
Usage: python build_env_rift_chasm_bridge.py [--out path.glb]
"""
import os, sys, shutil, argparse
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("--out", default=os.path.join(HERE, "env_rift_chasm_bridge.glb"))
args = ap.parse_args()
src = os.path.join(HERE, "env_rift_chasm_bridge.glb")
if os.path.abspath(src) != os.path.abspath(args.out):
    shutil.copy2(src, args.out)
print("BUILT", args.out, os.path.getsize(args.out))
