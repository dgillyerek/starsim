#!/workspace/starsim-99/.venv/bin/python
"""Round 7 dual evaluator: shared building-states scorer (_studio/compare.py) + harsher Drop Armory formula, honest rembg mask."""
import os, sys, json, subprocess
import numpy as np
from PIL import Image
sys.path.insert(0, "/workspace/starsim-99/vanguard_drop/round3")
sys.path.insert(0, "/workspace/starsim-99/vanguard_drop/round4")
import eval_armory as ev
import eval_r4 as er4

ROOT = "/workspace/starsim-99"
WORK = f"{ROOT}/vanguard_drop/round7"
REMBG_PNG = f"{ROOT}/vanguard_drop/round6/audit/concept_rembg.png"
CAM = er4.CAM

def load_rembg_mask():
    return np.array(Image.open(REMBG_PNG).convert("RGBA"))[:, :, 3] > 128

def evaluate_r7(tag, glb_abs, do_4angle=False, do_1024=False, do_shared=False):
    eval_dir = f"{WORK}/{tag}"
    os.makedirs(eval_dir, exist_ok=True)
    eval_glb = f"{eval_dir}/armory_eval_noground.glb"
    ev.make_above_ground_eval_glb(glb_abs, eval_glb)

    # A. Harsher Drop Armory formula (night_rerun/capture_batch.mjs, 512px)
    outs = ev.render_batch(eval_glb, eval_dir, [("render", CAM["az"], CAM["el"], CAM["fov"], CAM["dist"], CAM["target"])], size=512)
    _, _, _, rp, rmp = outs[0]
    plate = Image.open(ev.PLATE_ARMORY).convert("RGB")
    rembg_mask = load_rembg_mask()
    sc = er4.score_with_stair_excl(plate, rembg_mask, rp, rmp, strip_out=f"{eval_dir}/strip.png")
    print(f"[{tag}] HARSH_R7:", json.dumps(sc))

    if do_1024:
        ev.render_batch(eval_glb, eval_dir, [("render1024", CAM["az"], CAM["el"], CAM["fov"], CAM["dist"], CAM["target"])], size=1024)

    shared_out = None
    if do_shared:
        # B. Exact shared building-states scorer (_studio/capture.mjs + _studio/compare.py, 1024px)
        c_crop, cm_crop = ev.crop_to_mask(plate, rembg_mask, out_size=1024)
        c_crop.save(f"{eval_dir}/concept_crop_1024.png")
        cm_rgba = np.zeros((1024, 1024, 4), dtype=np.uint8); cm_rgba[cm_crop] = [255, 255, 255, 255]
        Image.fromarray(cm_rgba).save(f"{eval_dir}/concept_mask_1024.png")

        with open(f"{ROOT}/building_states/studio_base_cfg.json") as f:
            cfg = json.load(f)
        cfg["glbPath"] = "/" + os.path.relpath(eval_glb, ROOT)
        cfg["background"] = {"solid": "#24282e"}
        cfg["camera"] = {"fov": CAM["fov"], "azimuthDeg": CAM["az"], "elevationDeg": CAM["el"], "distance": CAM["dist"], "target": CAM["target"]}
        cfg_p = f"{eval_dir}/bs_cfg.json"
        json.dump(cfg, open(cfg_p, "w"), indent=2)
        raw_render = f"{eval_dir}/bs_render_raw.png"
        subprocess.run(["node", f"{ROOT}/_studio/capture.mjs", "--out", raw_render, "--config", "/" + os.path.relpath(cfg_p, ROOT)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        r_raw = Image.open(raw_render).convert("RGB")
        rm_raw = np.array(Image.open(raw_render.replace(".png", "_mask.png")).convert("RGBA"))[:, :, 3] > 16
        r_crop, rm_crop = ev.crop_to_mask(r_raw, rm_raw, out_size=1024)
        r_crop.save(f"{eval_dir}/bs_render_1024.png")
        rm_rgba = np.zeros((1024, 1024, 4), dtype=np.uint8); rm_rgba[rm_crop] = [255, 255, 255, 255]
        Image.fromarray(rm_rgba).save(f"{eval_dir}/bs_render_1024_mask.png")

        subprocess.run(["/workspace/starsim-99/.venv/bin/python", f"{ROOT}/_studio/compare.py",
            f"{eval_dir}/concept_crop_1024.png", f"{eval_dir}/bs_render_1024.png",
            f"{eval_dir}/bs_sbs_raw.png", f"{eval_dir}/bs_metrics_raw.json", f"{eval_dir}/concept_mask_1024.png"
        ], check=True, stdout=subprocess.DEVNULL)

        yy, xx = np.mgrid[0:1024, 0:1024]
        stair_box = (xx >= 620) & (xx <= 920) & (yy >= 660) & (yy <= 900)
        stair_excl = stair_box & cm_crop & (~rm_crop)
        cm_ex = cm_crop & (~stair_excl)
        cm_ex_rgba = np.zeros((1024, 1024, 4), dtype=np.uint8); cm_ex_rgba[cm_ex] = [255, 255, 255, 255]
        Image.fromarray(cm_ex_rgba).save(f"{eval_dir}/concept_mask_1024_excl.png")

        subprocess.run(["/workspace/starsim-99/.venv/bin/python", f"{ROOT}/_studio/compare.py",
            f"{eval_dir}/concept_crop_1024.png", f"{eval_dir}/bs_render_1024.png",
            f"{eval_dir}/bs_sbs_excl.png", f"{eval_dir}/bs_metrics_excl.json", f"{eval_dir}/concept_mask_1024_excl.png"
        ], check=True, stdout=subprocess.DEVNULL)

        ca = np.array(c_crop, dtype=np.float32); ra = np.array(r_crop, dtype=np.float32)
        inter = cm_ex & rm_crop
        c_over_r = round(float(ca[inter].mean()) / max(float(ra[inter].mean()), 1.0), 3)
        m_raw = json.load(open(f"{eval_dir}/bs_metrics_raw.json"))
        m_ex  = json.load(open(f"{eval_dir}/bs_metrics_excl.json"))
        m_raw["c_over_r"] = c_over_r; m_ex["c_over_r"] = c_over_r
        shared_out = {"raw": m_raw, "excl": m_ex}
        print(f"[{tag}] SHARED_RAW :", json.dumps(m_raw))
        print(f"[{tag}] SHARED_EXCL:", json.dumps(m_ex))

    if do_4angle:
        er4.render_ingame_4angles(eval_glb, eval_dir, f"{eval_dir}/ingame_4angle.png")
        print(f"[{tag}] 4-ANGLE SAVED: {eval_dir}/ingame_4angle.png")
    return sc, shared_out

if __name__ == "__main__":
    tag, glb = sys.argv[1], sys.argv[2]
    evaluate_r7(tag, glb, do_4angle="--4angle" in sys.argv, do_1024="--1024" in sys.argv, do_shared="--shared" in sys.argv)
