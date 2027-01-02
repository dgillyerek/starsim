#!/workspace/starsim-99/.venv/bin/python
"""Round 4 studio evaluator (raw + stairwell-excluded metrics) & 4-angle in-game lighting checker."""
import os, sys, json, subprocess
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, "/workspace/starsim-99/vanguard_drop/round3")
import eval_armory as ev

R = "/workspace/starsim-99"
WORK = f"{R}/vanguard_drop/round4"
CAM = json.load(open(f"{R}/vanguard_drop/round3/locked_cam.json"))["camera"]

def score_with_stair_excl(plate, p_mask, rp, rmp, strip_out=None):
    c_im, c_m = ev.crop_to_mask(plate, p_mask, out_size=512)
    r_raw = Image.open(rp).convert("RGB")
    rm_raw = np.asarray(Image.open(rmp).convert("RGBA"))[:, :, 3] > 20
    r_im, r_m = ev.crop_to_mask(r_raw, rm_raw, out_size=512)

    yy, xx = np.mgrid[0:512, 0:512]
    stair_box = (xx >= 310) & (xx <= 460) & (yy >= 330) & (yy <= 450)
    stair_excl = stair_box & c_m & (~r_m)
    valid = ~stair_excl

    inter_raw = np.logical_and(c_m, r_m).sum()
    union_raw = np.logical_or(c_m, r_m).sum()
    iou_raw = float(inter_raw) / float(max(1, union_raw))

    c_m_ex = c_m & valid
    r_m_ex = r_m & valid
    inter_ex = np.logical_and(c_m_ex, r_m_ex).sum()
    union_ex = np.logical_or(c_m_ex, r_m_ex).sum()
    iou_ex = float(inter_ex) / float(max(1, union_ex))

    ca = np.asarray(c_im, dtype=np.float32) / 255.0
    ra = np.asarray(r_im, dtype=np.float32) / 255.0
    diff = np.abs(ca - ra)
    u_raw = np.logical_or(c_m, r_m)
    u_ex = np.logical_or(c_m_ex, r_m_ex)
    both = c_m_ex & r_m_ex

    l1_full = float(diff.mean())
    l1_fg_raw = float(diff[u_raw].mean())
    l1_fg_ex = float(diff[u_ex].mean())
    l1_both = float(diff[both].mean()) if both.any() else l1_fg_ex

    grade_raw = max(0.0, min(99.5, 100.0 * (0.58 * iou_raw + 0.42 * max(0.0, 1.0 - l1_fg_raw * 2.0))))
    grade_ex  = max(0.0, min(99.5, 100.0 * (0.58 * iou_ex  + 0.42 * max(0.0, 1.0 - l1_fg_ex  * 2.0))))

    if strip_out:
        ov = np.zeros((512, 512, 3), dtype=np.uint8)
        ov[both] = [75, 205, 115]
        ov[c_m_ex & (~r_m_ex)] = [235, 85, 75]
        ov[(~c_m_ex) & r_m_ex] = [75, 140, 240]
        ov[stair_excl] = [235, 210, 65]  # yellow = excluded stairwell cutout
        dmag = np.clip(diff.mean(axis=2) * 3.0, 0, 1)
        hm = np.zeros((512, 512, 3), dtype=np.uint8)
        hm[:, :, 0] = (np.clip(dmag * 2.0, 0, 1) * 255).astype(np.uint8)
        hm[:, :, 1] = (np.clip(dmag * 2.0 - 0.8, 0, 1) * 220).astype(np.uint8)
        hm[:, :, 2] = ((1.0 - dmag) * 90).astype(np.uint8)
        strip = Image.new("RGB", (512 * 4, 512))
        strip.paste(c_im, (0, 0))
        strip.paste(r_im, (512, 0))
        strip.paste(Image.fromarray(ov), (1024, 0))
        strip.paste(Image.fromarray(hm), (1536, 0))
        strip.save(strip_out)

    return {
        "iou_raw": round(iou_raw, 4),
        "l1_fg_raw": round(l1_fg_raw, 4),
        "grade_raw": round(grade_raw, 2),
        "iou_excl_stairs": round(iou_ex, 4),
        "l1_fg_excl_stairs": round(l1_fg_ex, 4),
        "l1_interior": round(l1_both, 4),
        "l1_full": round(l1_full, 4),
        "grade_excl_stairs": round(grade_ex, 2),
        "stairwell_excl_px": int(stair_excl.sum()),
    }

def render_ingame_4angles(glb_abs, out_dir, out_grid_png):
    """Render 4 orbital angles under in-game lighting matching RtsRenderer.ts + environment.ts
    (ACESFilmic, exposure=1.08, envIntensity=0.92, world-space key light)."""
    os.makedirs(out_dir, exist_ok=True)
    jobs = []
    tags = [("az46_frontL", 46), ("az136_frontR", 136), ("az226_backR", 226), ("az316_backL", 316)]
    for tag, az in tags:
        out_png = f"{out_dir}/ig_{tag}.png"
        cfg = {
            "glbPath": "/" + os.path.relpath(glb_abs, R),
            "renderer": {"exposure": 1.08, "toneMapping": "ACESFilmic"},
            "background": {"topColor": "#28303b", "midColor": "#2d3540", "bottomColor": "#343b45"},
            "lighting": {
                "envIntensity": 0.92,
                "hemiIntensity": 0.85,
                "keyIntensity": 1.80,
                "fillIntensity": 0.72,
                "rimIntensity": 0.65,
                "cameraRelative": False,
            },
            "bloom": {"enabled": True, "strength": 0.14, "radius": 0.4, "threshold": 0.85},
            "camera": {"azimuthDeg": az, "elevationDeg": 32, "fov": 26, "distance": 6.6, "target": [0.0, 0.48, 0.0]},
            "groundShadow": False,
        }
        cp = out_png.replace(".png", "_cfg.json")
        json.dump(cfg, open(cp, "w"), indent=2)
        jobs.append({"configRel": "/" + os.path.relpath(cp, R), "outPng": out_png, "size": 512})
    jp = f"{out_dir}/_ig4_jobs.json"
    json.dump(jobs, open(jp, "w"), indent=2)
    subprocess.run(["node", f"{R}/night_rerun/capture_batch.mjs", jp], check=True, stdout=subprocess.DEVNULL)

    grid = Image.new("RGB", (512 * 4, 540), (24, 27, 32))
    dr = ImageDraw.Draw(grid)
    for i, (tag, az) in enumerate(tags):
        dr.text((i * 512 + 10, 6), f"In-game lighting (ACES 1.08, world key) — {tag}", fill=(235, 240, 245))
        grid.paste(Image.open(f"{out_dir}/ig_{tag}.png").convert("RGB"), (i * 512, 28))
    grid.save(out_grid_png)
    return out_grid_png

def evaluate(tag, glb_abs, do_4angle=False):
    eval_dir = f"{WORK}/{tag}"
    os.makedirs(eval_dir, exist_ok=True)
    eval_glb = f"{eval_dir}/armory_eval_noground.glb"
    ev.make_above_ground_eval_glb(glb_abs, eval_glb)
    outs = ev.render_batch(eval_glb, eval_dir, [("render", CAM["az"], CAM["el"], CAM["fov"], CAM["dist"], CAM["target"])])
    _, _, _, rp, rmp = outs[0]
    plate = Image.open(ev.PLATE_ARMORY).convert("RGB")
    p_mask = ev.extract_clean_fg_mask(plate)
    sc = score_with_stair_excl(plate, p_mask, rp, rmp, strip_out=f"{eval_dir}/strip.png")
    print(f"[{tag}] METRICS:", json.dumps(sc))
    if do_4angle:
        render_ingame_4angles(eval_glb, eval_dir, f"{eval_dir}/ingame_4angle.png")
        print(f"[{tag}] 4-ANGLE SAVED: {eval_dir}/ingame_4angle.png")
    return sc

if __name__ == "__main__":
    tag = sys.argv[1]
    glb = sys.argv[2]
    do4 = "--4angle" in sys.argv
    evaluate(tag, glb, do_4angle=do4)
