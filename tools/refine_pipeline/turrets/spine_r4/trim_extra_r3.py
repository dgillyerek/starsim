#!/usr/bin/env python3
"""Remove faces whose hero-camera projection lies in the extra silhouette (render outside concept).
usage: blender -b --python trim_extra_r3.py -- in.glb cfg.json concept_mask out.glb [dilate_px] [mode]
mode: centroid (centroid in extra) | majority (centroid in extra and >=2 verts in extra) | all (all 3 verts in extra)
Faces are deleted; loose verts removed. Hierarchy and animations preserved."""
import sys, json, math
import numpy as np
import bpy, bmesh
from PIL import Image
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, cfg_json, cmask, out_glb = argv[0:4]
dil = int(argv[4]) if len(argv) > 4 else 1
mode = argv[5] if len(argv) > 5 else "majority"

cfg = json.load(open(cfg_json)); cam = cfg["camera"]
fov = float(cam["fov"]); az = math.radians(float(cam["azimuthDeg"])); el = math.radians(float(cam["elevationDeg"]))
dist = float(cam["distance"]); target = np.array(cam["target"], float)
cam_pos = target + np.array([dist*math.cos(el)*math.sin(az), dist*math.sin(el), dist*math.cos(el)*math.cos(az)])
fwd = target - cam_pos; fwd /= np.linalg.norm(fwd)
right = np.cross(fwd, [0,1,0]); right /= np.linalg.norm(right)
up = np.cross(right, fwd); up /= np.linalg.norm(up)
W = H = 1024
f_px = (H*0.5)/math.tan(math.radians(fov)*0.5)

def project(P):
    rel = P - cam_pos
    zc = rel @ fwd
    u = W*0.5 + (rel @ right)/zc*f_px
    v = H*0.5 - (rel @ up)/zc*f_px
    return u, v

cm = np.array(Image.open(cmask).convert("RGBA").resize((1024,1024), Image.NEAREST))[:,:,3] > 32
if dil > 0:
    from scipy.ndimage import binary_dilation
    keep = binary_dilation(cm, iterations=dil)
elif dil < 0:
    from scipy.ndimage import binary_erosion
    keep = binary_erosion(cm, iterations=-dil)
else:
    keep = cm

def outside(u, v):
    ui = np.clip(np.round(u).astype(int), 0, W-1); vi = np.clip(np.round(v).astype(int), 0, H-1)
    return ~keep[vi, ui]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
bpy.context.view_layer.update()
total = 0
for o in [o for o in bpy.data.objects if o.type == "MESH"]:
    me = o.data
    mw = np.array(o.matrix_world)
    n = len(me.vertices)
    co = np.empty(n*3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    w = co @ mw[:3, :3].T + mw[:3, 3]
    t = np.stack([w[:, 0], w[:, 2], -w[:, 1]], 1)
    u, v = project(t)
    vo = outside(u, v)
    me.calc_loop_triangles()
    bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table()
    kill = []
    for f in bm.faces:
        vs = [vv.index for vv in f.verts]
        c = t[vs].mean(0)
        cu, cv = project(c[None])
        co_ = bool(outside(cu, cv)[0])
        cnt = int(vo[vs].sum())
        if mode == "centroid": k = co_
        elif mode == "all": k = cnt == len(vs)
        else: k = co_ and cnt >= 2
        if k: kill.append(f)
    bmesh.ops.delete(bm, geom=kill, context="FACES")
    loose = [vv for vv in bm.verts if not vv.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(me); bm.free(); me.update()
    print("TRIM", o.name, "killed", len(kill))
    total += len(kill)
print("TRIM total", total)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format="GLB", export_animations=True, export_image_format="WEBP", export_image_quality=92)
