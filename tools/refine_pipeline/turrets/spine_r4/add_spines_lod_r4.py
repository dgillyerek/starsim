#!/usr/bin/env python3
"""Add procedural geometry filling concept-only silhouette regions.
Skeleton polylines of the mask difference are lifted to 3D with the locked camera:
each sample is placed on its camera ray at the depth of the nearest existing surface
(raycast at the nearest render-silhouette pixel), and swept as a tube whose radius is
the local half-width of the missing region. Tubes are joined into the nearest rig node.
usage: blender -b --python add_spines_r2.py -- in.glb cfg.json spines.json out.glb [radius_scale] [min_area] [sides]
"""
import sys, os, json, math
import numpy as np
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, cfg_json, spines_json, out_glb = argv[0:4]
radius_scale = float(argv[4]) if len(argv) > 4 else 1.0
min_area = float(argv[5]) if len(argv) > 5 else 150
sides = int(argv[6]) if len(argv) > 6 else 7
spacing = float(argv[7]) if len(argv) > 7 else 3.0

cfg = json.load(open(cfg_json)); cam = cfg["camera"]
fov = float(cam["fov"]); az = math.radians(float(cam["azimuthDeg"])); el = math.radians(float(cam["elevationDeg"]))
dist = float(cam["distance"]); target = np.array(cam["target"], float)
cam_pos = target + np.array([dist*math.cos(el)*math.sin(az), dist*math.sin(el), dist*math.cos(el)*math.cos(az)])
fwd = target - cam_pos; fwd /= np.linalg.norm(fwd)
right = np.cross(fwd, [0,1,0]); right /= np.linalg.norm(right)
up = np.cross(right, fwd); up /= np.linalg.norm(up)
W = H = 1024
f_px = (H*0.5)/math.tan(math.radians(fov)*0.5)

def t2b(v): return Vector((float(v[0]), float(-v[2]), float(v[1])))
def b2t(v): return np.array([v[0], v[2], -v[1]], float)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
bpy.context.view_layer.update()
meshes = [o for o in bpy.data.objects if o.type == "MESH"]

# world-space BVH over all meshes (three coords), plus owner index
verts_all, polys_all, owner_all = [], [], []
for oi, o in enumerate(meshes):
    mw = o.matrix_world
    base = len(verts_all)
    for v in o.data.vertices:
        verts_all.append(b2t(mw @ v.co))
    o.data.calc_loop_triangles()
    for t in o.data.loop_triangles:
        polys_all.append(tuple(base + i for i in t.vertices)); owner_all.append(oi)
vert_owner = []
for oi, o in enumerate(meshes):
    vert_owner += [oi]*len(o.data.vertices)
bvh = BVHTree.FromPolygons([Vector(v) for v in verts_all], polys_all, all_triangles=True)
V = np.array(verts_all)

# render mask for nearest-silhouette lookup
from PIL import Image
rm = np.array(Image.open(cfg["_render_mask"]).convert("RGBA").resize((1024,1024), Image.NEAREST))[:,:,3] > 16
rys, rxs = np.where(rm)
# boundary pixels of render
import numpy as np
edge = rm & ~np.pad(rm,1)[0:-2,1:-1] | rm & ~np.pad(rm,1)[2:,1:-1] | rm & ~np.pad(rm,1)[1:-1,0:-2] | rm & ~np.pad(rm,1)[1:-1,2:]
eys, exs = np.where(edge)
EP = np.stack([exs, eys], 1).astype(float)

class Tree:
    def __init__(self, P): self.P = P
    def query(self, q, k=1):
        d = ((self.P - np.asarray(q)) ** 2).sum(1)
        idx = np.argpartition(d, min(k, len(d)-1))[:k]
        return d[idx], idx
tree = Tree(EP)

def ray_dir(u, v):
    d = fwd + right*((u - W*0.5)/f_px) + up*((H*0.5 - v)/f_px)
    return d / np.linalg.norm(d)

def surface_depth(u, v):
    """camera-forward depth of the surface nearest to pixel (u,v); search nearest edge pixels."""
    dd = ((EP - np.array([u, v])) ** 2).sum(1)
    idx = np.argsort(dd)[:14]
    best = None
    for j in idx:
        eu, ev = EP[j]
        d = ray_dir(eu, ev)
        hit = bvh.ray_cast(Vector(cam_pos), Vector(d), 50.0)
        if hit[0] is not None:
            zc = float((np.array(hit[0]) - cam_pos) @ fwd)
            if best is None or zc < best[0]:
                best = (zc, hit[3])
    if best is None:
        # fallback: depth of the mesh vertex whose projection is nearest this pixel
        rel = V - cam_pos
        zc_v = rel @ fwd
        uu = W*0.5 + (rel @ right)/zc_v*f_px
        vv = H*0.5 - (rel @ up)/zc_v*f_px
        j = int(np.argmin((uu-u)**2 + (vv-v)**2))
        best = (float(zc_v[j]), -1 - j)
    return best

sp = json.load(open(spines_json))["spines"]
added = {o.name: 0 for o in meshes}
new_objs = {o.name: [] for o in meshes}
tris_added = 0
mat = meshes[0].data.materials[0] if meshes[0].data.materials else None

def smooth_poly(poly, hw, k=2):
    p = np.array(poly, float); w = np.array(hw, float)
    if len(p) < 5: return p, w
    ker = np.ones(2*k+1)/(2*k+1)
    ps = p.copy(); ws = w.copy()
    for c in range(2):
        ps[k:-k, c] = np.convolve(p[:, c], ker, mode="valid")
    ws[k:-k] = np.convolve(w, ker, mode="valid")
    return ps, ws

for s in sp:
    if s["area"] < min_area or len(s["poly"]) < 3:
        continue
    poly, hw = smooth_poly(s["poly"], s["halfwidth"])
    # extend root a few px backward so the tube fuses into the body
    if len(poly) >= 2:
        t = poly[0] - poly[min(3, len(poly)-1)]
        n = np.linalg.norm(t)
        if n > 1e-6:
            ext = poly[0] + t/n*4.0
            poly = np.vstack([ext, poly]); hw = np.concatenate([[hw[0]], hw])
    # subsample to ~ every 3 px
    keep = [0]; 
    for i in range(1, len(poly)):
        if np.linalg.norm(poly[i]-poly[keep[-1]]) >= spacing or i == len(poly)-1:
            keep.append(i)
    poly = poly[keep]; hw = hw[keep]
    if len(poly) < 2: continue
    pts3 = []; radii = []; owners = []; zs = []; dirs = []
    ok = True
    for (u, v), h in zip(poly, hw):
        sd = surface_depth(u, v)
        if sd is None:
            ok = False; break
        zc, face = sd
        d = ray_dir(u, v)
        # point on ray at camera-forward depth zc
        p = cam_pos + d * (zc / float(d @ fwd))
        pts3.append(p); zs.append(zc); dirs.append(d)
        radii.append(max(h, 0.8) * radius_scale * zc / f_px)
        owners.append(owner_all[int(face)] if face >= 0 else vert_owner[-1-int(face)])
    if not ok:
        print('SKIP depth', s['area']); continue
    pts3 = np.array(pts3); radii = np.array(radii)
    if os.environ.get("CONST_DEPTH") == "1":
        zmed = float(np.median(zs))
        pts3 = np.array([cam_pos + d * (zmed / float(d @ fwd)) for d in dirs])
        radii = radii * (zmed / np.array(zs))
    # BVH face index is not reliable for ownership; assign by the rig split heights (three Y)
    names = [o.name for o in meshes]
    ycen = float(np.median(pts3[:, 1]))
    want = "TurretPitch" if ycen >= 1.32 else ("TurretYaw" if ycen >= 0.44 else "Base")
    owner = names.index(want) if want in names else max(set(owners), key=owners.count)
    print('TUBE', s['area'], 'n', len(pts3), 'r', radii.mean().round(4), 'owner', meshes[owner].name, 'y', pts3[:,1].mean().round(2), 'z', pts3[:,2].mean().round(2))
    # build tube
    verts = []; faces = []
    n = len(pts3)
    prev_n = None
    for i in range(n):
        if i == 0: tang = pts3[1] - pts3[0]
        elif i == n-1: tang = pts3[-1] - pts3[-2]
        else: tang = pts3[i+1] - pts3[i-1]
        tang = tang / (np.linalg.norm(tang) + 1e-9)
        if prev_n is None:
            ref = fwd if abs(tang @ fwd) < 0.9 else up
            nrm = np.cross(tang, ref); nrm /= np.linalg.norm(nrm)
        else:
            nrm = prev_n - tang * (prev_n @ tang); nrm /= np.linalg.norm(nrm)
        prev_n = nrm
        bn = np.cross(tang, nrm)
        # taper tip
        r = radii[i]
        if i >= n-2 and n > 3:
            r *= 0.75 if i == n-2 else 0.45
        for k in range(sides):
            a = 2*math.pi*k/sides
            verts.append(pts3[i] + r*(math.cos(a)*nrm + math.sin(a)*bn))
    for i in range(n-1):
        for k in range(sides):
            a = i*sides + k; b = i*sides + (k+1) % sides
            c = (i+1)*sides + (k+1) % sides; d = (i+1)*sides + k
            faces.append((a, b, c, d))
    # caps
    faces.append(tuple(range(sides-1, -1, -1)))
    faces.append(tuple((n-1)*sides + k for k in range(sides)))
    me = bpy.data.meshes.new("spine_add")
    host = meshes[owner]
    mwi = host.matrix_world.inverted()
    lverts = [mwi @ t2b(p) for p in verts]
    me.from_pydata([tuple(v) for v in lverts], [], faces)
    me.update()
    if mat: me.materials.append(mat)
    ob = bpy.data.objects.new("spine_add", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.matrix_world = host.matrix_world
    new_objs[host.name].append(ob)
    added[host.name] += 1
    tris_added += sum(len(f)-2 for f in faces)

# UV: copy from nearest host vertex
for host in meshes:
    objs = new_objs[host.name]
    if not objs: continue
    uvh = host.data.uv_layers.active
    hv = np.array([tuple(host.matrix_world @ v.co) for v in host.data.vertices])
    # uv per vertex: average of loops
    huv = np.zeros((len(hv), 2)); cnt = np.zeros(len(hv))
    if uvh:
        for li, loop in enumerate(host.data.loops):
            huv[loop.vertex_index] += uvh.data[li].uv; cnt[loop.vertex_index] += 1
        huv /= np.maximum(cnt, 1)[:, None]
    htree = Tree(hv)
    for ob in objs:
        uvl = ob.data.uv_layers.new(name="UVMap")
        wv = [tuple(ob.matrix_world @ v.co) for v in ob.data.vertices]
        Q = np.array(wv)
        nn = np.array([int(np.argmin(((hv - q) ** 2).sum(1))) for q in Q])
        for li, loop in enumerate(ob.data.loops):
            uvl.data[li].uv = huv[nn[loop.vertex_index]]
    for k, ob in enumerate(objs):
        w = ob.matrix_world.copy()
        ob.parent = host
        ob.matrix_parent_inverse = host.matrix_world.inverted()
        ob.matrix_world = w
        ob.name = "tube_%s_%d" % (host.name, k)

print("ADDED", added, "tris", tris_added)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format="GLB", export_animations=True, export_image_format="WEBP", export_image_quality=92)
print("WROTE", out_glb)
