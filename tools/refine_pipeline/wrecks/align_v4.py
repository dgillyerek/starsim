import sys, os, json, subprocess
import numpy as np
from PIL import Image

concept_mask_path = sys.argv[1]
glb_rel = sys.argv[2]
out_dir = sys.argv[3]
target_y = float(sys.argv[4]) if len(sys.argv) > 4 else 0.50
init_dist = float(sys.argv[5]) if len(sys.argv) > 5 else 4.0
init_el = float(sys.argv[6]) if len(sys.argv) > 6 else 35.0
az_hint = float(sys.argv[7]) if len(sys.argv) > 7 else None

os.makedirs(out_dir, exist_ok=True)
W, H = 512, 512
cm = np.array(Image.open(concept_mask_path).convert("RGBA").resize((W, H), Image.NEAREST))[:, :, 3] > 32

def eval_poses(poses):
    pf = os.path.join(out_dir, "_poses.json")
    with open(pf, "w") as f:
        json.dump(poses, f)
    subprocess.run(["node", "/workspace/starsim-99/_studio/batch_mask.mjs", pf, out_dir, glb_rel], check=True, stdout=subprocess.DEVNULL)
    scores = []
    for i in range(len(poses)):
        m = np.array(Image.open(f"{out_dir}/b_{i}.png").convert("RGBA"))[:, :, 3] > 16
        inter = np.logical_and(cm, m).sum()
        union = np.logical_or(cm, m).sum()
        scores.append(float(inter / max(union, 1)))
    return scores

# Stage 1: coarse 2D sweep (az x el) in one browser launch
if az_hint is not None:
    az_list = [((az_hint + d) % 360) for d in range(-24, 25, 6)]
    el_list = [max(8.0, min(68.0, init_el + de)) for de in (-10.0, 0.0, 10.0)]
else:
    az_list = list(range(0, 360, 20))
    el_list = [24.0, 42.0]

poses = [
    {"az": float(az), "el": float(el), "dist": init_dist, "fov": 26.0, "target": [0.0, target_y, 0.0]}
    for el in el_list for az in az_list
]
scores = eval_poses(poses)
idx = int(np.argmax(scores))
best = poses[idx]
best_iou = scores[idx]
print(f"[stage1] best az={best['az']} el={best['el']} iou={best_iou:.4f}", flush=True)

# Stage 2: multi-scale coordinate descent (wider dist 1.5..18, fov 14..50, el 5..70)
for step_az, step_el, step_d, step_t, step_fov in [
    (10.0, 6.0, 0.8,  0.14, 4.0),
    (4.0,  3.0, 0.35, 0.06, 2.0),
    (1.8,  1.2, 0.15, 0.025, 1.0),
    (0.7,  0.5, 0.06, 0.01, 0.5),
    (0.25, 0.2, 0.025, 0.004, 0.25),
]:
    for _ in range(3):
        cands = [dict(best, target=list(best["target"]))]
        for daz in (-step_az, step_az):
            cands.append(dict(best, az=(best["az"] + daz) % 360, target=list(best["target"])))
        for delv in (-step_el, step_el):
            cands.append(dict(best, el=max(5.0, min(70.0, best["el"] + delv)), target=list(best["target"])))
        for dd in (-step_d, step_d):
            cands.append(dict(best, dist=max(1.5, min(18.0, best["dist"] + dd)), target=list(best["target"])))
        for axis in (0, 1, 2):
            for dt in (-step_t, step_t):
                t = list(best["target"]); t[axis] = round(t[axis] + dt, 4)
                cands.append(dict(best, target=t))
        for df in (-step_fov, step_fov):
            cands.append(dict(best, fov=max(14.0, min(50.0, best["fov"] + df)), target=list(best["target"])))
        scores = eval_poses(cands)
        idx = int(np.argmax(scores))
        if scores[idx] > best_iou + 1e-5:
            best = cands[idx]
            best_iou = scores[idx]
        else:
            break

with open(os.path.join(out_dir, "best_camera.json"), "w") as f:
    json.dump({"iou_512": round(best_iou, 4), "camera": best}, f, indent=2)
print("BEST:", json.dumps({"iou_512": round(best_iou, 4), "camera": best}))
