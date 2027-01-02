
import os, json, struct, subprocess
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw
import numpy as np

ROOT = "/workspace/starsim-99"
BS = f"{ROOT}/building_states"
R1 = f"{BS}/round_r1"
REMBG_PY = "/workspace/.venv_rembg/bin/python"
os.makedirs(R1, exist_ok=True)

ASSETS = [
    ("xenovir_t12_gestation_polyp_construct_early", "xenovir_t12_gestation_polyp_construct_s1", "xenovir", 85),
    ("xenovir_t12_gestation_polyp_construct_mid",   "xenovir_t12_gestation_polyp_construct_s2", "xenovir", 85),
    ("xenovir_t12_gestation_polyp_ruin",            "xenovir_t12_gestation_polyp_ruin",         "xenovir", 87),
    ("xenovir_t12_gestation_polyp_damaged",         "xenovir_t12_gestation_polyp_damaged",      "xenovir", 88),
    ("axiom_t12_chassis_compiler_ruin",             "axiom_t12_chassis_compiler_ruin",          "axiom",   88),
    ("vanguard_t12_drop_armory_ruin",               "vanguard_t12_drop_armory_ruin",            "vanguard",88),
    ("vanguard_t12_drop_armory_damaged",            "vanguard_t12_drop_armory_damaged",         "vanguard",89),
    ("axiom_t12_chassis_compiler_damaged",          "axiom_t12_chassis_compiler_damaged",       "axiom",   90),
    ("axiom_t12_chassis_compiler_construct_early",  "axiom_t12_chassis_compiler_construct_s1",  "axiom",   91),
    ("axiom_t12_chassis_compiler_construct_mid",    "axiom_t12_chassis_compiler_construct_s2",  "axiom",   91),
]

# 1. Batch-generate honest rembg masks using .venv_rembg
pairs = []
locked_cams = {}
for asset, old_id, faction, grade in ASSETS:
    adir = f"{R1}/{asset}"
    wdir = f"{adir}/work"
    os.makedirs(f"{wdir}/renders", exist_ok=True)
    crop_src = f"{BS}/{faction}/{old_id}/concept_crop.png"
    mask_dst = f"{wdir}/concept_mask_rembg.png"
    if not os.path.exists(mask_dst):
        pairs.append((crop_src, mask_dst))
    cam_src = f"{ROOT}/building_states_refine/cams/{old_id}/best_camera.json"
    with open(cam_src) as f:
        cam = json.load(f)["camera"]
    locked_cams[asset] = {
        "faction": faction,
        "old_id": old_id,
        "prev_grade": grade,
        "concept_crop": crop_src,
        "concept_mask": mask_dst,
        "bg_hex": "#24272c",
        "az": cam["az"],
        "el": cam["el"],
        "dist": cam["dist"],
        "fov": cam["fov"],
        "target": cam["target"],
    }

if pairs:
    rembg_script = f"""
import json
from PIL import Image
from rembg import remove, new_session
sess = new_session("u2net")
pairs = {json.dumps(pairs)}
for src, dst in pairs:
    im = Image.open(src).convert("RGBA")
    out = remove(im, session=sess)
    out.save(dst)
print("REMBG_DONE", len(pairs))
"""
    r = subprocess.run([REMBG_PY, "-c", rembg_script], capture_output=True, text=True, check=True)
    print(r.stdout.strip())

with open(f"{R1}/locked_cameras_r1.json", "w") as f:
    json.dump(locked_cams, f, indent=2)

# 2. Write reusable locked evaluator for building states
eval_code = r'''#!/usr/bin/env python3
import sys, os, json, struct, subprocess
asset = sys.argv[1]
glb_path = sys.argv[2]
out_dir = sys.argv[3]
tag = sys.argv[4] if len(sys.argv) > 4 else "base"

ROOT = "/workspace/starsim-99"
R1 = f"{ROOT}/building_states/round_r1"
with open(f"{R1}/locked_cameras_r1.json") as f:
    meta = json.load(f)[asset]

RENDERS = f"{out_dir}/renders"
os.makedirs(RENDERS, exist_ok=True)
concept = meta["concept_crop"]
cmask = meta["concept_mask"]
glb_rel = "/" + os.path.relpath(glb_path, ROOT)
cfg_path = f"{RENDERS}/{tag}_cfg.json"
render_path = f"{RENDERS}/{tag}_render.png"
compare_path = f"{out_dir}/side_by_side_{tag}.png"
metrics_path = f"{out_dir}/metrics_{tag}.json"

with open(glb_path, "rb") as f:
    hdr = f.read(12)
    magic, ver, _ = struct.unpack("<4sII", hdr)
    assert magic == b"glTF" and ver == 2, f"Invalid glTF: {magic} v{ver}"
    clen, _ = struct.unpack("<II", f.read(8))
    j = json.loads(f.read(clen))

mins = [1e9, 1e9, 1e9]; maxs = [-1e9, -1e9, -1e9]; tris = 0
for m in j.get("meshes", []):
    for prim in m.get("primitives", []):
        if "POSITION" in prim.get("attributes", {}):
            acc = j["accessors"][prim["attributes"]["POSITION"]]
            if "min" in acc and "max" in acc:
                for k in range(3):
                    mins[k] = min(mins[k], acc["min"][k])
                    maxs[k] = max(maxs[k], acc["max"][k])
        if "indices" in prim:
            tris += j["accessors"][prim["indices"]]["count"] // 3
size_bytes = os.path.getsize(glb_path)
has_skins = len(j.get("skins", [])) > 0
has_anims = len(j.get("animations", [])) > 0

with open(f"{ROOT}/building_states/studio_base_cfg.json") as f:
    cfg = json.load(f)
cfg["glbPath"] = glb_rel
cfg["background"] = {"solid": meta["bg_hex"]}
cfg["camera"] = {
    "fov": meta["fov"],
    "azimuthDeg": meta["az"],
    "elevationDeg": meta["el"],
    "distance": meta["dist"],
    "target": meta["target"],
}
with open(cfg_path, "w") as f:
    json.dump(cfg, f, indent=2)

cfg_rel = "/" + os.path.relpath(cfg_path, ROOT)
subprocess.run(["node", f"{ROOT}/_studio/capture.mjs", "--out", render_path, "--config", cfg_rel], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
subprocess.run([
    "/workspace/starsim-99/.venv/bin/python", f"{ROOT}/_studio/compare.py",
    concept, render_path, compare_path, metrics_path, cmask
], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

with open(metrics_path) as f:
    met = json.load(f)

# Compute FG brightness ratio (concept mean vs render mean on intersection)
import numpy as np
from PIL import Image
c_im = np.array(Image.open(concept).convert("RGB"), dtype=np.float32)
r_im = np.array(Image.open(render_path).convert("RGB"), dtype=np.float32)
cm = np.array(Image.open(cmask).convert("RGBA"))[:,:,3] > 32
rm = np.array(Image.open(render_path).convert("RGBA"))[:,:,3] > 16
if r_im.shape[:2] != c_im.shape[:2]:
    r_im = np.array(Image.open(render_path).convert("RGB").resize((c_im.shape[1], c_im.shape[0])), dtype=np.float32)
    rm = np.array(Image.open(render_path).convert("RGBA").resize((c_im.shape[1], c_im.shape[0])))[:,:,3] > 16
inter = cm & rm
c_mean = float(c_im[inter].mean()) if inter.sum() > 50 else 0.0
r_mean = float(r_im[inter].mean()) if inter.sum() > 50 else 1.0
ratio = round(c_mean / max(r_mean, 1.0), 3)

met.update({
    "asset": asset,
    "tag": tag,
    "mask": "concept_mask_rembg.png",
    "camera_locked": True,
    "tris": tris,
    "size_bytes": size_bytes,
    "size_mib": round(size_bytes / (1024 * 1024), 3),
    "bbox_min": [round(x, 4) for x in mins],
    "bbox_max": [round(x, 4) for x in maxs],
    "has_skins": has_skins,
    "has_anims": has_anims,
    "c_mean": round(c_mean, 2),
    "r_mean": round(r_mean, 2),
    "c_over_r": ratio,
    "camera": {k: meta[k] for k in ("az", "el", "dist", "fov", "target")},
})
with open(metrics_path, "w") as f:
    json.dump(met, f, indent=2)
print(f"LOCKED_BS: {asset:46s} {tag:6s} iou={met['iou']:.4f} l1_fg={met['l1_fg']:.2f} ssim={met['ssim']:.4f} c/r={ratio:.2f} tris={tris} ymin={mins[1]:.4f}")
'''
eval_py = f"{R1}/eval_bs_locked.py"
with open(eval_py, "w") as f:
    f.write(eval_code)

# 3. Evaluate all 10 current repo GLBs in parallel
def eval_one(item):
    asset, old_id, faction, grade = item
    glb = f"{ROOT}/repo/assets/models/{asset}.glb"
    wdir = f"{R1}/{asset}/work"
    res = subprocess.run(["/workspace/starsim-99/.venv/bin/python", eval_py, asset, glb, wdir, "base"], capture_output=True, text=True, check=True)
    return res.stdout.strip()

with ThreadPoolExecutor(max_workers=5) as ex:
    outs = list(ex.map(eval_one, ASSETS))
for o in outs:
    print(o)

# 4. Build a compact 5x2 contact sheet of all 10 baseline side-by-side renders (with red rembg outlines!)
cols = 2
rows = 5
tile_w, tile_h = 720, 260
sheet = Image.new("RGB", (cols * tile_w, rows * tile_h), (24, 26, 30))
draw = ImageDraw.Draw(sheet)
for idx, (asset, old_id, faction, grade) in enumerate(ASSETS):
    r, c = divmod(idx, cols)
    sbs_path = f"{R1}/{asset}/work/side_by_side_base.png"
    met_path = f"{R1}/{asset}/work/metrics_base.json"
    im = Image.open(sbs_path).convert("RGB").resize((tile_w - 8, tile_h - 26), Image.Resampling.LANCZOS)
    sheet.paste(im, (c * tile_w + 4, r * tile_h + 22))
    with open(met_path) as f:
        m = json.load(f)
    lbl = f"{asset} | prev={grade} | IoU={m['iou']:.3f} L1={m['l1_fg']:.1f} c/r={m['c_over_r']:.2f}"
    draw.text((c * tile_w + 8, r * tile_h + 4), lbl, fill=(235, 235, 240))
sheet_path = f"{R1}/baseline_v0_contact_sheet.png"
sheet.save(sheet_path)
print("SAVED_SHEET:", sheet_path)
