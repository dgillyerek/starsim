#!/usr/bin/env python3
"""eval_bombard.py glb outdir : render hero+4 locked views (512) and score vs rembg masks with shared compare.py"""
import sys, os, json, subprocess
import numpy as np
from PIL import Image
ROOT = "/workspace/starsim-99"
M = ROOT + "/units/round_r1/bombard"
SRC = ROOT + "/units/round_r1/vulcan/eval/baseline"
glb = os.path.abspath(sys.argv[1]); out = os.path.abspath(sys.argv[2])
os.makedirs(out, exist_ok=True)
cams = json.load(open(M + "/locked_cameras.json"))
views = ["hero", "front", "side", "back", "top"]
tmpl = json.load(open(SRC + "/hero_cfg.json"))
for v in views:
    c = json.loads(json.dumps(tmpl))
    c["glbPath"] = glb.replace(ROOT, "", 1)
    cam = cams[v]
    c["camera"] = {k: cam[k] for k in ("azimuthDeg", "elevationDeg", "fov", "distance", "target")}
    json.dump(c, open(f"{out}/{v}_cfg.json", "w"))
    subprocess.run(["node", ROOT + "/_studio/capture.mjs", "--config", f"{out}/{v}_cfg.json".replace(ROOT, "", 1), "--out", f"{out}/{v}.png", "--size", "512"], cwd=ROOT, capture_output=True)
res = {}
for v in views:
    cm = np.asarray(Image.open(f"{M}/masks/{v}_mask.png").convert("L"))
    rgba = np.zeros(cm.shape + (4,), np.uint8); rgba[..., :3] = 255; rgba[..., 3] = cm
    cmp_mask = f"{out}/{v}_concept_mask_rgba.png"
    Image.fromarray(rgba).save(cmp_mask)
    mp = f"{out}/{v}_metrics.json"
    subprocess.run([ROOT + "/.venv/bin/python", ROOT + "/_studio/compare.py", f"{M}/masks/{v}_rgb.png", f"{out}/{v}.png", f"{out}/{v}_sbs.png", mp, cmp_mask], capture_output=True)
    res[v] = json.load(open(mp))
turn = [v for v in views if v != "hero"]
summary = {
    "hero_iou": res["hero"]["iou"], "hero_l1_fg": res["hero"]["l1_fg"],
    "turn_iou": round(float(np.mean([res[v]["iou"] for v in turn])), 4),
    "turn_l1_fg": round(float(np.mean([res[v]["l1_fg"] for v in turn])), 2),
    "views": {v: [res[v]["iou"], res[v]["l1_fg"]] for v in views},
}
json.dump(summary, open(f"{out}/summary.json", "w"), indent=1)
print("SUMMARY", json.dumps(summary))
