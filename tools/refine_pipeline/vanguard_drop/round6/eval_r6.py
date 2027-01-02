#!/workspace/starsim-99/.venv/bin/python
"""Round 6 studio evaluator using honest rembg concept mask + exact same locked camera, metrics, stairwell mask note, and 4-angle in-game check."""
import os, sys, json
import numpy as np
from PIL import Image
sys.path.insert(0, "/workspace/starsim-99/vanguard_drop/round3")
sys.path.insert(0, "/workspace/starsim-99/vanguard_drop/round4")
import eval_armory as ev
import eval_r4 as er4

R = "/workspace/starsim-99"
WORK = f"{R}/vanguard_drop/round6"
REMBG_PNG = f"{WORK}/audit/concept_rembg.png"
CAM = er4.CAM

def load_rembg_mask():
    return np.array(Image.open(REMBG_PNG).convert("RGBA"))[:, :, 3] > 128

def render_1024(glb_abs, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    eval_glb = f"{out_dir}/armory_eval_noground.glb"
    ev.make_above_ground_eval_glb(glb_abs, eval_glb)
    outs = ev.render_batch(eval_glb, out_dir, [("render1024", CAM["az"], CAM["el"], CAM["fov"], CAM["dist"], CAM["target"])], size=1024)
    return outs[0][3], outs[0][4]

def evaluate_r6(tag, glb_abs, do_4angle=False, do_1024=False, also_legacy=False):
    eval_dir = f"{WORK}/{tag}"
    os.makedirs(eval_dir, exist_ok=True)
    eval_glb = f"{eval_dir}/armory_eval_noground.glb"
    ev.make_above_ground_eval_glb(glb_abs, eval_glb)
    outs = ev.render_batch(eval_glb, eval_dir, [("render", CAM["az"], CAM["el"], CAM["fov"], CAM["dist"], CAM["target"])], size=512)
    _, _, _, rp, rmp = outs[0]
    plate = Image.open(ev.PLATE_ARMORY).convert("RGB")
    rembg_mask = load_rembg_mask()
    sc = er4.score_with_stair_excl(plate, rembg_mask, rp, rmp, strip_out=f"{eval_dir}/strip.png")
    print(f"[{tag}] REMBG METRICS:", json.dumps(sc))
    if also_legacy:
        old_mask = ev.extract_clean_fg_mask(plate)
        sc_old = er4.score_with_stair_excl(plate, old_mask, rp, rmp)
        print(f"[{tag}] LEGACY METRICS:", json.dumps(sc_old))
    if do_1024:
        ev.render_batch(eval_glb, eval_dir, [("render1024", CAM["az"], CAM["el"], CAM["fov"], CAM["dist"], CAM["target"])], size=1024)
    if do_4angle:
        er4.render_ingame_4angles(eval_glb, eval_dir, f"{eval_dir}/ingame_4angle.png")
        print(f"[{tag}] 4-ANGLE SAVED: {eval_dir}/ingame_4angle.png")
    return sc

if __name__ == "__main__":
    tag, glb = sys.argv[1], sys.argv[2]
    evaluate_r6(tag, glb, do_4angle="--4angle" in sys.argv, do_1024="--1024" in sys.argv, also_legacy="--legacy" in sys.argv)
