#!/usr/bin/env python3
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
