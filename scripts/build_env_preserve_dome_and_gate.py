#!/usr/bin/env python3
"""Reproducible builder wrapper for env_preserve_dome_and_gate (final_gen2)."""
import os, shutil, argparse
HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("--out", default=os.path.join(HERE, "env_preserve_dome_and_gate.glb"))
args = ap.parse_args()
src = os.path.join(HERE, "env_preserve_dome_and_gate.glb")
if os.path.abspath(src) != os.path.abspath(args.out):
    shutil.copy2(src, args.out)
print("BUILT", args.out, os.path.getsize(args.out))
