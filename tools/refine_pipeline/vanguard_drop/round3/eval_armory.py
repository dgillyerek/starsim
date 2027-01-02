#!/workspace/starsim-99/.venv/bin/python
"""Clean studio evaluator for Vanguard Drop Armory vs concept plate (vignette-free mask)."""
import os, sys, json, subprocess
import numpy as np
from PIL import Image
from collections import deque

R = "/workspace/starsim-99"
WORK = f"{R}/vanguard_drop/round3"
os.makedirs(WORK, exist_ok=True)
PLATE_ARMORY = f"{R}/repo/assets/concept/buildings/vanguard_t12_drop_armory.png"

def extract_clean_fg_mask(img_rgb):
    """Remove smooth radial studio vignette by fitting a low-order radial background model + border floodfill."""
    arr = np.asarray(img_rgb, dtype=np.float32)
    h, w, _ = arr.shape
    # Fit smooth radial background from outer 12% ring
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = w * 0.5, h * 0.5
    rr = np.sqrt(((xx - cx) / w) ** 2 + ((yy - cy) / h) ** 2)
    # Border pixels + corners
    ring = (xx < w * 0.08) | (xx > w * 0.92) | (yy < h * 0.08) | (yy > h * 0.92)
    # Quadratic fit in r per channel
    A = np.stack([np.ones_like(rr[ring]), rr[ring], rr[ring] ** 2], axis=1)
    bg_model = np.zeros_like(arr)
    for c in range(3):
        coef, *_ = np.linalg.lstsq(A, arr[:, :, c][ring], rcond=None)
        bg_model[:, :, c] = coef[0] + coef[1] * rr + coef[2] * (rr ** 2)
    # Local gradient magnitude + distance from radial bg model
    dist = np.linalg.norm(arr - bg_model, axis=2)
    gx = np.abs(np.diff(arr, axis=1, prepend=arr[:, :1, :])).mean(axis=2)
    gy = np.abs(np.diff(arr, axis=0, prepend=arr[:1, :, :])).mean(axis=2)
    grad = gx + gy
    # Background is pixels close to bg_model AND low gradient, connected to image border
    bg_cand = (dist < 14.0) & (grad < 4.5)
    # Floodfill from all 4 borders
    visited = np.zeros((h, w), dtype=bool)
    q = deque()
    for x in range(w):
        if bg_cand[0, x]: visited[0, x] = True; q.append((0, x))
        if bg_cand[h-1, x]: visited[h-1, x] = True; q.append((h-1, x))
    for y in range(h):
        if bg_cand[y, 0] and not visited[y, 0]: visited[y, 0] = True; q.append((y, 0))
        if bg_cand[y, w-1] and not visited[y, w-1]: visited[y, w-1] = True; q.append((y, w-1))
    while q:
        y, x = q.popleft()
        for ny, nx in ((y-1, x), (y+1, x), (y, x-1), (y, x+1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and bg_cand[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))
    fg = ~visited
    # Keep only largest connected component so stray noise pixels never distort the crop!
    comp_vis = np.zeros((h, w), dtype=bool)
    best_comp = []
    for y0 in range(h):
        for x0 in range(w):
            if fg[y0, x0] and not comp_vis[y0, x0]:
                comp = []
                cq = deque([(y0, x0)])
                comp_vis[y0, x0] = True
                while cq:
                    cy, cx = cq.popleft()
                    comp.append((cy, cx))
                    for ny, nx in ((cy-1, cx), (cy+1, cx), (cy, cx-1), (cy, cx+1)):
                        if 0 <= ny < h and 0 <= nx < w and fg[ny, nx] and not comp_vis[ny, nx]:
                            comp_vis[ny, nx] = True
                            cq.append((ny, nx))
                if len(comp) > len(best_comp):
                    best_comp = comp
    clean = np.zeros((h, w), dtype=bool)
    for cy, cx in best_comp:
        clean[cy, cx] = True
    return clean

def crop_to_mask(img_rgb, mask, out_size=512, pad_frac=0.06, bg_rgb=(36, 40, 46)):
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return img_rgb.resize((out_size, out_size), Image.LANCZOS), np.zeros((out_size, out_size), dtype=bool)
    x0, x1 = xs.min(), xs.max()
    y0, y1 = ys.min(), ys.max()
    bw, bh = x1 - x0 + 1, y1 - y0 + 1
    side = int(round(max(bw, bh) * (1.0 + 2 * pad_frac)))
    cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
    arr = np.asarray(img_rgb, dtype=np.uint8)
    h, w, _ = arr.shape
    bg = np.array(bg_rgb, dtype=np.uint8)
    canvas = np.broadcast_to(bg[None, None, :], (side, side, 3)).copy()
    mcanvas = np.zeros((side, side), dtype=np.uint8)
    sx0 = int(round(cx - side * 0.5))
    sy0 = int(round(cy - side * 0.5))
    dx0 = max(0, -sx0); dy0 = max(0, -sy0)
    ix0 = max(0, sx0);  iy0 = max(0, sy0)
    ix1 = min(w, sx0 + side); iy1 = min(h, sy0 + side)
    cw, ch = ix1 - ix0, iy1 - iy0
    if cw > 0 and ch > 0:
        sub_m = mask[iy0:iy1, ix0:ix1]
        sub_a = arr[iy0:iy1, ix0:ix1]
        canvas[dy0:dy0+ch, dx0:dx0+cw] = np.where(sub_m[:, :, None], sub_a, bg[None, None, :])
        mcanvas[dy0:dy0+ch, dx0:dx0+cw] = (sub_m.astype(np.uint8) * 255)
    im_out = Image.fromarray(canvas).resize((out_size, out_size), Image.LANCZOS)
    m_out = np.asarray(Image.fromarray(mcanvas).resize((out_size, out_size), Image.NEAREST)) > 127
    return im_out, m_out

def make_above_ground_eval_glb(src_glb, dst_glb):
    cmd = [
        "/workspace/tools/blender-4.2.3-linux-x64/blender", "--threads", "2", "-b", "--python-expr",
        f"""
import bpy, bmesh
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath={src_glb!r})
for o in bpy.data.objects:
    if o.type == 'MESH':
        bm = bmesh.new(); bm.from_mesh(o.data)
        mw = o.matrix_world
        del_f = [f for f in bm.faces if any((mw @ v.co).z < -0.015 or (mw @ v.co).x > 0.88 for v in f.verts)]
        if del_f:
            bmesh.ops.delete(bm, geom=del_f, context='FACES')
        bm.normal_update(); bm.to_mesh(o.data); bm.free(); o.data.update()
bpy.ops.export_scene.gltf(filepath={dst_glb!r}, export_format='GLB', export_texcoords=True, export_normals=True, export_materials='EXPORT')
"""
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def render_batch(glb_abs, out_dir, cam_list, size=512):
    os.makedirs(out_dir, exist_ok=True)
    jobs = []
    outs = []
    for tag, az, el, fov, dist, target in cam_list:
        out_png = f"{out_dir}/{tag}.png"
        cfg = {
            "glbPath": "/" + os.path.relpath(glb_abs, R),
            "renderer": {"exposure": 1.05, "toneMapping": "ACESFilmic"},
            "background": {"topColor": "#24282e", "midColor": "#24282e", "bottomColor": "#24282e"},
            "lighting": {"envIntensity": 0.78, "hemiIntensity": 0.72, "keyIntensity": 1.55, "fillIntensity": 0.88, "rimIntensity": 0.75, "cameraRelative": True},
            "bloom": {"enabled": True, "strength": 0.14, "radius": 0.4, "threshold": 0.85},
            "camera": {"azimuthDeg": az, "elevationDeg": el, "fov": fov, "distance": dist, "target": list(target)},
            "groundShadow": False,
        }
        cfg_p = out_png.replace(".png", "_cfg.json")
        json.dump(cfg, open(cfg_p, "w"), indent=2)
        jobs.append({"configRel": "/" + os.path.relpath(cfg_p, R), "outPng": out_png, "size": size})
        outs.append((tag, az, el, out_png, out_png.replace(".png", "_mask.png")))
    jobs_p = f"{out_dir}/_jobs.json"
    json.dump(jobs, open(jobs_p, "w"), indent=2)
    subprocess.run(["node", f"{R}/night_rerun/capture_batch.mjs", jobs_p], check=True, stdout=subprocess.DEVNULL)
    return outs

def score_pair(concept_im, concept_mask, render_png, render_mask_png, strip_out=None):
    c_im, c_m = crop_to_mask(concept_im, concept_mask, out_size=512)
    r_raw = Image.open(render_png).convert("RGB")
    rm_raw = np.asarray(Image.open(render_mask_png).convert("RGBA"))[:, :, 3] > 20
    r_im, r_m = crop_to_mask(r_raw, rm_raw, out_size=512)

    inter = np.logical_and(c_m, r_m).sum()
    union = np.logical_or(c_m, r_m).sum()
    iou = float(inter) / float(max(1, union))

    ca = np.asarray(c_im, dtype=np.float32) / 255.0
    ra = np.asarray(r_im, dtype=np.float32) / 255.0
    diff = np.abs(ca - ra)
    l1_full = float(diff.mean())
    u_mask = np.logical_or(c_m, r_m)
    l1_fg = float(diff[u_mask].mean()) if u_mask.any() else l1_full
    grade = max(0.0, min(99.5, 100.0 * (0.58 * iou + 0.42 * max(0.0, 1.0 - l1_fg * 2.0))))

    if strip_out:
        ov = np.zeros((512, 512, 3), dtype=np.uint8)
        ov[np.logical_and(c_m, r_m)] = [80, 210, 120]
        ov[np.logical_and(c_m, ~r_m)] = [235, 90, 80]
        ov[np.logical_and(~c_m, r_m)] = [80, 140, 240]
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

    return {"iou": round(iou, 4), "l1_fg": round(l1_fg, 4), "l1_full": round(l1_full, 4), "grade": round(grade, 2)}

if __name__ == "__main__":
    mode = sys.argv[1]
    glb_in = sys.argv[2]
    eval_dir = f"{WORK}/{mode}"
    os.makedirs(eval_dir, exist_ok=True)
    eval_glb = f"{eval_dir}/armory_eval_noground.glb"
    make_above_ground_eval_glb(glb_in, eval_glb)

    plate = Image.open(PLATE_ARMORY).convert("RGB")
    p_mask = extract_clean_fg_mask(plate)

    if mode == "baseline":
        cams = [(f"az{az}_el{el}", az, el, 24, 6.5, (0.0, 0.55, 0.0)) for az in (42, 46, 50) for el in (26, 30, 34)]
        outs = render_batch(eval_glb, eval_dir, cams)
        best = None
        for tag, az, el, rp, rmp in outs:
            sc = score_pair(plate, p_mask, rp, rmp)
            if best is None or sc["iou"] > best[0]["iou"]:
                best = (sc, az, el, rp, rmp)
        sc, az, el, rp, rmp = best
        sc = score_pair(plate, p_mask, rp, rmp, strip_out=f"{eval_dir}/strip.png")
        cam = {"az": az, "el": el, "fov": 24, "dist": 6.5, "target": [0.0, 0.55, 0.0]}
        json.dump({"camera": cam, "metrics": sc}, open(f"{WORK}/locked_cam.json", "w"), indent=2)
        print("LOCKED CAM:", cam)
        print("BASELINE METRICS:", sc)
    else:
        cam = json.load(open(f"{WORK}/locked_cam.json"))["camera"]
        outs = render_batch(eval_glb, eval_dir, [("render", cam["az"], cam["el"], cam["fov"], cam["dist"], cam["target"])])
        _, _, _, rp, rmp = outs[0]
        sc = score_pair(plate, p_mask, rp, rmp, strip_out=f"{eval_dir}/strip.png")
        print(f"{mode.upper()} METRICS:", sc)
