#!/usr/bin/env python3
"""
Hierarchy- & animation-preserving bidirectional 3D SDF silhouette sculpt for StarSim turrets.
- Keeps Base -> TurretYaw -> TurretPitch (and attached nodes) intact
- Keeps Idle & Attack animations intact
- Pins Y<=pin_y_max ground contact so Y=0 never shifts
- Pushes outside vertices (sdf < -1.5) inward AND pulls render-silhouette rim vertices outward into concept gaps!
- Clamps displacement and applies Laplacian smoothing on moved vertices (zero spikes/floaters)
"""
import sys, os, json, math
import numpy as np
import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, cfg_json, sdf_npz, out_glb = argv[0], argv[1], argv[2], argv[3]
max_disp   = float(argv[4]) if len(argv) > 4 else 0.14
push_gain  = float(argv[5]) if len(argv) > 5 else 0.85
pull_gain  = float(argv[6]) if len(argv) > 6 else 0.70
iters      = int(argv[7])   if len(argv) > 7 else 3
pin_y_max  = float(argv[8]) if len(argv) > 8 else 0.03
skip_names = set(argv[9].split(",")) if len(argv) > 9 and argv[9] else set()

cfg = json.load(open(cfg_json))
cam = cfg["camera"]
fov_deg = float(cam["fov"])
az = math.radians(float(cam["azimuthDeg"]))
el = math.radians(float(cam["elevationDeg"]))
dist = float(cam["distance"])
target = np.array(cam["target"], dtype=np.float64)

cam_pos = target + np.array([
    dist * math.cos(el) * math.sin(az),
    dist * math.sin(el),
    dist * math.cos(el) * math.cos(az),
], dtype=np.float64)
fwd = target - cam_pos; fwd /= np.linalg.norm(fwd)
right = np.cross(fwd, np.array([0.0, 1.0, 0.0])); right /= np.linalg.norm(right)
up = np.cross(right, fwd); up /= np.linalg.norm(up)

W, H = 1024, 1024
f_px = (H * 0.5) / math.tan(math.radians(fov_deg) * 0.5)

data = np.load(sdf_npz)
sdf = data["sdf"]
gx_map = data["gx"]
gy_map = data["gy"]
r_dist_in = data["r_dist_in"]

def b2three(v):
    return np.array([v[0], v[2], -v[1]], dtype=np.float64)

def three2b(v):
    return np.array([v[0], -v[2], v[1]], dtype=np.float64)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
bpy.context.view_layer.update()

mesh_objs = [o for o in bpy.data.objects if o.type == "MESH" and o.name not in skip_names]
print(f"SCULPT V2: {len(mesh_objs)} mesh objects, max_disp={max_disp}, push={push_gain}, pull={pull_gain}, iters={iters}")

total_moved = 0
for obj in mesh_objs:
    me = obj.data
    mw = obj.matrix_world.copy()
    mw_inv = mw.inverted()
    n_verts = len(me.vertices)
    if n_verts == 0:
        continue

    adj = [[] for _ in range(n_verts)]
    for e in me.edges:
        a, b = e.vertices[0], e.vertices[1]
        adj[a].append(b); adj[b].append(a)

    orig_w = np.zeros((n_verts, 3), dtype=np.float64)
    for i, v in enumerate(me.vertices):
        orig_w[i] = b2three(mw @ v.co)

    cur_w = orig_w.copy()
    moved_mask = np.zeros(n_verts, dtype=bool)

    for it in range(iters):
        step_scale = 1.0 / iters
        delta_w = np.zeros_like(cur_w)
        for i in range(n_verts):
            p = cur_w[i]
            rel = p - cam_pos
            z_cam = float(np.dot(rel, fwd))
            if z_cam <= 0.1:
                continue
            u = W * 0.5 + (float(np.dot(rel, right)) / z_cam) * f_px
            v_px = H * 0.5 - (float(np.dot(rel, up)) / z_cam) * f_px
            ui = int(round(u)); vi = int(round(v_px))
            if ui < 1 or ui >= W - 1 or vi < 1 or vi >= H - 1:
                continue

            d_px = float(sdf[vi, ui])
            world_per_px = z_cam / f_px
            gx = float(gx_map[vi, ui])
            gy = float(gy_map[vi, ui])

            if d_px < -1.5:
                # Outside concept mask -> push INWARD along +grad
                mag_w = min(abs(d_px) * world_per_px * push_gain * step_scale, max_disp * step_scale)
                delta_w[i] = (gx * right - gy * up) * mag_w
                moved_mask[i] = True
            elif pull_gain > 0.0 and d_px > 2.0 and r_dist_in[vi, ui] < 8.0:
                # On render silhouette rim, still inside concept mask -> pull OUTWARD along -grad to fill red gap!
                rim_w = max(0.0, 1.0 - float(r_dist_in[vi, ui]) / 8.0)
                mag_w = min(d_px * world_per_px * pull_gain * rim_w * step_scale, max_disp * 0.75 * step_scale)
                delta_w[i] = -(gx * right - gy * up) * mag_w
                moved_mask[i] = True

        for i in range(n_verts):
            if np.any(delta_w[i] != 0.0):
                if orig_w[i, 1] <= pin_y_max:
                    delta_w[i, 1] = 0.0
                    delta_w[i] *= 0.35
                cand = cur_w[i] + delta_w[i]
                tot = cand - orig_w[i]
                tmag = float(np.linalg.norm(tot))
                if tmag > max_disp:
                    cand = orig_w[i] + tot * (max_disp / tmag)
                if orig_w[i, 1] <= pin_y_max:
                    cand[1] = orig_w[i, 1]
                cur_w[i] = cand

        ring = moved_mask.copy()
        for i in range(n_verts):
            if moved_mask[i]:
                for nb in adj[i]:
                    ring[nb] = True
        for _ in range(2):
            nxt = cur_w.copy()
            for i in range(n_verts):
                if ring[i] and adj[i]:
                    nb_mean = cur_w[adj[i]].mean(axis=0)
                    blend = 0.32 if moved_mask[i] else 0.16
                    cand = cur_w[i] * (1.0 - blend) + nb_mean * blend
                    if orig_w[i, 1] <= pin_y_max:
                        cand[1] = orig_w[i, 1]
                    nxt[i] = cand
            cur_w = nxt

    for i, v in enumerate(me.vertices):
        if moved_mask[i] or np.linalg.norm(cur_w[i] - orig_w[i]) > 1e-6:
            v.co = mw_inv @ Vector(three2b(cur_w[i]))
            total_moved += 1
    me.update()

print(f"SCULPT V2 DONE: moved {total_moved} verts")
bpy.ops.export_scene.gltf(
    filepath=out_glb,
    export_format="GLB",
    export_animations=True,
    export_image_format="WEBP",
    export_image_quality=92,
)
