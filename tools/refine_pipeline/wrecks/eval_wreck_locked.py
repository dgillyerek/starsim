#!/usr/bin/env python3
import sys, os, json, struct, subprocess

unit = sys.argv[1]
glb_path = sys.argv[2]
out_dir = sys.argv[3]
tag = sys.argv[4] if len(sys.argv) > 4 else "v10a"

ROOT = "/workspace/starsim-99"
WORK = f"{ROOT}/wrecks/{unit}_wreck"
RENDERS = f"{out_dir}/renders"
os.makedirs(RENDERS, exist_ok=True)

concept = f"{WORK}/concept_crop.png"
cmask = f"{WORK}/concept_mask_v4.png"
glb_rel = "/" + os.path.relpath(glb_path, ROOT)
cfg_path = f"{RENDERS}/{tag}_cfg.json"
render_path = f"{RENDERS}/{tag}_render.png"
compare_path = f"{out_dir}/side_by_side_{tag}.png"
metrics_path = f"{out_dir}/metrics_{tag}.json"

with open(f"{ROOT}/wrecks/_crop_bgs.json") as f:
    bgs = json.load(f)
bg_hex = bgs.get(unit, "#30343a")

with open(f"{ROOT}/wrecks/locked_cameras_r10.json") as f:
    cam = json.load(f)[unit]

with open(glb_path, "rb") as f:
    hdr = f.read(12)
    magic, ver, _ = struct.unpack("<4sII", hdr)
    assert magic == b"glTF" and ver == 2, f"Invalid glTF header: {magic} v{ver}"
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
cfg["background"] = {"solid": bg_hex}
cfg["camera"] = {
    "fov": cam["fov"],
    "azimuthDeg": cam["az"],
    "elevationDeg": cam["el"],
    "distance": cam["dist"],
    "target": cam["target"],
}
with open(cfg_path, "w") as f:
    json.dump(cfg, f, indent=2)

cfg_rel = "/" + os.path.relpath(cfg_path, ROOT)
subprocess.run(["node", f"{ROOT}/_studio/capture.mjs", "--out", render_path, "--config", cfg_rel], check=True)
subprocess.run([
    "/workspace/starsim-99/.venv/bin/python", f"{ROOT}/_studio/compare.py",
    concept, render_path, compare_path, metrics_path, cmask
], check=True)

with open(metrics_path) as f:
    m = json.load(f)
m["unit"] = unit
m["tag"] = tag
m["mask"] = "concept_mask_v4.png"
m["camera_locked"] = True
m["tris"] = tris
m["size_bytes"] = size_bytes
m["size_mib"] = round(size_bytes / (1024 * 1024), 3)
m["bbox_min"] = [round(x, 4) for x in mins]
m["bbox_max"] = [round(x, 4) for x in maxs]
m["has_skins"] = has_skins
m["has_anims"] = has_anims
m["camera"] = cam
with open(metrics_path, "w") as f:
    json.dump(m, f, indent=2)

print("LOCKED:", unit, tag, json.dumps({
    "iou": round(m["iou"], 4), "l1_fg": round(m["l1_fg"], 2), "ssim": round(m["ssim"], 4), "tris": tris
}))
