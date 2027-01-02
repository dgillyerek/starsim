import sys, os, json, subprocess
import numpy as np
from PIL import Image

asset_id = sys.argv[1]
glb_path = sys.argv[2]
tag = sys.argv[3]

ROOT = "/workspace/starsim-99"
WORK = f"{ROOT}/building_states/vanguard_gen4/{asset_id}"
RENDERS = f"{WORK}/renders"
cmask = np.array(Image.open(f"{RENDERS}/concept_mask.png").convert("RGBA"))[:, :, 3] > 32
glb_rel = "/" + os.path.relpath(glb_path, ROOT)
with open(f"{ROOT}/building_states/studio_base_cfg.json") as f:
    base_cfg = json.load(f)

def eval_cam(az, el, dist, tx, ty, tz):
    cfg = json.loads(json.dumps(base_cfg))
    cfg["glbPath"] = glb_rel
    cfg["width"] = 512; cfg["height"] = 512
    cfg["camera"] = {"fov": 22.0, "azimuthDeg": az, "elevationDeg": el, "distance": dist, "target": [tx, ty, tz]}
    cpath = f"{RENDERS}/_tune_cfg.json"
    rpath = f"{RENDERS}/_tune_r.png"
    with open(cpath, "w") as f: json.dump(cfg, f)
    subprocess.run(["node", f"{ROOT}/_studio/capture.mjs", "--out", rpath, "--config", "/" + os.path.relpath(cpath, ROOT)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rm = np.array(Image.open(rpath.replace(".png", "_mask.png")).convert("RGBA").resize((1024, 1024), Image.NEAREST))[:, :, 3] > 16
    inter = np.logical_and(cmask, rm).sum()
    union = np.logical_or(cmask, rm).sum()
    return float(inter / max(union, 1))

best = (0.0, (32.2, 34.0, 6.08, 0.004, 0.45, 0.055))
# Coarse sweep on azimuth
for az in [32.2, 36.0, 40.0, 44.0]:
    iou = eval_cam(az, 33.5, 5.95, 0.004, 0.42, 0.055)
    print(f"  [az={az}] iou={iou:.4f}")
    if iou > best[0]: best = (iou, (az, 33.5, 5.95, 0.004, 0.42, 0.055))

# Coordinate refine around best
az, el, dist, tx, ty, tz = best[1]
for step_az, step_el, step_d, step_t in [(2.0, 2.0, 0.25, 0.04), (1.0, 1.0, 0.12, 0.02)]:
    for idx, delta in [(0, -step_az), (0, step_az), (1, -step_el), (1, step_el), (2, -step_d), (2, step_d), (3, -step_t), (3, step_t), (4, -step_t), (4, step_t), (5, -step_t), (5, step_t)]:
        cand = list(best[1])
        cand[idx] += delta
        if not (28.0 <= cand[0] <= 50.0 and 26.0 <= cand[1] <= 42.0 and 5.0 <= cand[2] <= 7.0):
            continue
        iou = eval_cam(*cand)
        if iou > best[0]:
            best = (iou, tuple(cand))
            print(f"  [refine] iou={iou:.4f} cam={tuple(round(x,3) for x in cand)}")

az, el, dist, tx, ty, tz = best[1]
cam_dir = f"{RENDERS}/{tag}_cam"
os.makedirs(cam_dir, exist_ok=True)
with open(f"{cam_dir}/best_camera.json", "w") as f:
    json.dump({"iou_512": round(best[0], 4), "camera": {"fov": 22.0, "az": round(az, 2), "el": round(el, 2), "dist": round(dist, 3), "target": [round(tx, 4), round(ty, 4), round(tz, 4)]}}, f, indent=2)
print("BEST_CAM:", asset_id, round(best[0], 4), best[1])
