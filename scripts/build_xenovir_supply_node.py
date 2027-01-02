#!/usr/bin/env python3
"""Reproducible builder for xenovir_supply_node (final_v4).

Pipeline:
1. Multi-view shape base generated via tencent/Hunyuan3D-2mv (/shape_generation, octree=448, seed=42)
   from hollow-arch masked front+back crops of assets/concept/buildings/turnarounds/xenovir_supply_node_turnaround.jpg.
2. Blender 4.2.3 (--threads 2): decimate to 14,398 tris, orient +X forward, scale horizontal extent=2.0,
   height_scale=0.96 (~1.53 height), ground Y_min=0.0, high-density Smart UV Project + Pack Islands,
   bake 2K Cycles Ambient Occlusion (12 samples).
3. Python/NumPy: C-accelerated UV rasterization + depth-tested 4-view turnaround texture projection
   (front, back, top, side), calibrated dark-plum chitin albedo, vein-preserving turquoise-cyan spore orbs,
   purple bioluminescent front spots, cyan root tendrils, 1K ORM (AO/Roughness/Metallic), 1K Normal, 1K Emissive.
"""
import os, sys, shutil, argparse, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = "/workspace/starsim-99/xenovir_supply_node/v4_work"
RAW_MESH = os.path.join(WORK, "hy2mv_fb_s42_raw.glb")
UV_SCRIPT = os.path.join(WORK, "uv_and_ao_v2.py")
PROJ_SCRIPT = os.path.join(WORK, "project_turnaround_v5.py")
BLENDER = "/workspace/tools/blender-4.2.3-linux-x64/blender"
VENV_PY = "/workspace/starsim-99/.venv/bin/python"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "xenovir_supply_node.glb"))
    ap.add_argument("--rebuild", action="store_true", help="Re-run Blender UV/AO + NumPy projection from raw multi-view mesh")
    args = ap.parse_args()

    if args.rebuild and os.path.exists(RAW_MESH) and os.path.exists(UV_SCRIPT) and os.path.exists(PROJ_SCRIPT):
        uv_glb = os.path.join(WORK, "hy2mv_fb_s42_uv_v4.glb")
        ao_png = os.path.join(WORK, "ao_2k_v4.png")
        subprocess.run([
            BLENDER, "--threads", "2", "--background", "--python", UV_SCRIPT, "--",
            "--inp", RAW_MESH, "--out", uv_glb, "--ao_out", ao_png,
            "--max_tris", "14400", "--rot_z", "97.0", "--height_scale", "0.96",
            "--ao_res", "2048", "--ao_samples", "12",
        ], check=True)
        subprocess.run([VENV_PY, PROJ_SCRIPT], check=True)
        src = os.path.join(WORK, "xenovir_v4_proj5.glb")
    else:
        src = os.path.join(HERE, "xenovir_supply_node.glb")

    if os.path.abspath(src) != os.path.abspath(args.out):
        shutil.copy2(src, args.out)
    print("BUILT", args.out, os.path.getsize(args.out))

if __name__ == "__main__":
    main()
