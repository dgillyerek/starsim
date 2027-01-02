import sys, os, json, struct, subprocess

faction = sys.argv[1]
asset_id = sys.argv[2]
glb_path = sys.argv[3]
tag = sys.argv[4] if len(sys.argv) > 4 else "v1"
az_hint = sys.argv[5] if len(sys.argv) > 5 else None
mask_override = sys.argv[6] if len(sys.argv) > 6 and sys.argv[6] != "NONE" else None
reuse_align = sys.argv[7] if len(sys.argv) > 7 else None

ROOT = "/workspace/starsim-99"
WORK = f"{ROOT}/building_states/{faction}/{asset_id}"
RENDERS = f"{WORK}/renders"
os.makedirs(RENDERS, exist_ok=True)

concept = f"{WORK}/concept_crop.png"
cmask = mask_override if mask_override else f"{RENDERS}/concept_mask.png"
glb_rel = "/" + os.path.relpath(glb_path, ROOT)
align_dir = reuse_align if reuse_align else f"{RENDERS}/{tag}_align"
cfg_path = f"{RENDERS}/{tag}_cfg.json"
render_path = f"{RENDERS}/{tag}_render.png"
compare_path = f"{RENDERS}/{tag}_compare.png"
metrics_path = f"{RENDERS}/{tag}_metrics.json"

with open(glb_path, "rb") as f:
    f.read(12)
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

if not reuse_align:
    cy = (mins[1] + maxs[1]) * 0.5
    span = max(maxs[0] - mins[0], maxs[1] - mins[1], maxs[2] - mins[2])
    init_dist = max(2.8, span * 2.4)
    cmd = [
        "/workspace/starsim-99/.venv/bin/python", f"{ROOT}/_studio/align.py",
        cmask, glb_rel, align_dir, f"{cy:.3f}", f"{init_dist:.2f}", "28.0"
    ]
    if az_hint and az_hint != "NONE":
        cmd.append(az_hint)
    subprocess.run(cmd, check=True)

with open(f"{align_dir}/best_camera.json") as f:
    best = json.load(f)
cam = best["camera"]

with open(f"{ROOT}/building_states/studio_base_cfg.json") as f:
    cfg = json.load(f)
cfg["glbPath"] = glb_rel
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
m["tris"] = tris
m["size_bytes"] = size_bytes
m["size_mib"] = round(size_bytes / (1024 * 1024), 3)
m["bbox_min"] = [round(x, 4) for x in mins]
m["bbox_max"] = [round(x, 4) for x in maxs]
m["camera"] = cam
with open(metrics_path, "w") as f:
    json.dump(m, f, indent=2)
print("EVAL_SUMMARY:", asset_id, tag, json.dumps({
    "iou": m["iou"], "l1_fg": m["l1_fg"], "ssim": m["ssim"],
    "tris": tris, "mib": m["size_mib"], "y_min": m["bbox_min"][1]
}))
