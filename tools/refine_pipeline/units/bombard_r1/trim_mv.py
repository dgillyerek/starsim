import sys, json, struct, math
import numpy as np
from PIL import Image
from scipy import ndimage
sys.path.insert(0, "/workspace/starsim-99/units/round_r1")
from gltf_world import read_glb, accessor, mesh_primitives_world

# trim_mv.py src dst dilate need [dry]
src, dst = sys.argv[1], sys.argv[2]
dilate = int(sys.argv[3]); need = int(sys.argv[4])
dry = len(sys.argv) > 5 and sys.argv[5] == "dry"
REN = sys.argv[6] if len(sys.argv) > 6 else "eval/reproj_0.6"
ROOT = "/workspace/starsim-99/units/round_r1/bombard"
cams = json.load(open(ROOT + "/locked_cameras.json"))
N = 512

def basis(cam):
    az = math.radians(float(cam["azimuthDeg"])); el = math.radians(float(cam["elevationDeg"]))
    dist = float(cam["distance"]); target = np.array(cam["target"], float)
    pos = target + dist * np.array([math.cos(el) * math.sin(az), math.sin(el), math.cos(el) * math.cos(az)])
    fwd = target - pos; fwd /= np.linalg.norm(fwd)
    up0 = np.array([0.0, 1.0, 0.0])
    right = np.cross(fwd, up0)
    if np.linalg.norm(right) < 1e-6:
        right = np.array([0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd); up /= np.linalg.norm(up)
    f = 1.0 / math.tan(math.radians(float(cam["fov"])) * 0.5)
    return pos, fwd, right, up, f

def project(B, P):
    pos, fwd, right, up, f = B
    rel = P - pos
    z = rel @ fwd
    x = (rel @ right) / z * f
    y = (rel @ up) / z * f
    px = (x + 1) * 0.5 * N
    py = (1 - y) * 0.5 * N
    return px, py, z

js, blob0, data, prims = mesh_primitives_world(src)
# gather triangles
tris = []
for pi, p in enumerate(prims):
    idx = p["indices"]
    if idx is None:
        idx = np.arange(len(p["world"]))
    T = idx.reshape(-1, 3)
    tris.append((pi, p["world"], T))

def raster(B):
    depth = np.full((N, N), np.inf)
    for pi, W, T in tris:
        px, py, z = project(B, W)
        for a, b, c in T:
            xs = px[[a, b, c]]; ys = py[[a, b, c]]; zs = z[[a, b, c]]
            if np.min(zs) <= 1e-4:
                continue
            x0 = max(int(np.floor(xs.min())), 0); x1 = min(int(np.ceil(xs.max())), N - 1)
            y0 = max(int(np.floor(ys.min())), 0); y1 = min(int(np.ceil(ys.max())), N - 1)
            if x1 < x0 or y1 < y0:
                continue
            den = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
            if abs(den) < 1e-9:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            w0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / den
            w1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / den
            w2 = 1 - w0 - w1
            inside = (w0 >= -0.01) & (w1 >= -0.01) & (w2 >= -0.01)
            if not inside.any():
                continue
            zz = w0 * zs[0] + w1 * zs[1] + w2 * zs[2]
            sub = depth[y0:y1 + 1, x0:x1 + 1]
            upd = inside & (zz < sub)
            sub[upd] = zz[upd]
    return depth

views = []
for name, cam in cams.items():
    B = basis(cam)
    cm = np.asarray(Image.open(f"{ROOT}/masks/{name}_mask.png").convert("L").resize((N, N))) > 127
    dil = ndimage.binary_dilation(cm, iterations=dilate)
    dep = raster(B)
    sil = np.isfinite(dep)
    rm = np.asarray(Image.open(f"{ROOT}/{REN}/{name}_mask.png").convert("RGBA"))[..., 3] > 16
    rm = np.asarray(Image.fromarray((rm * 255).astype(np.uint8)).resize((N, N))) > 127
    inter = (sil & rm).sum(); union = (sil | rm).sum()
    print("proj", name, "sil-vs-studio IoU", round(inter / max(union, 1), 4), "sil", int(sil.sum()), "studio", int(rm.sum()))
    views.append((name, B, dil, dep))

extra_votes = []
vis_votes = []
face_refs = []
for pi, W, T in tris:
    C = W[T].mean(1)
    ev = np.zeros(len(T), int); vv = np.zeros(len(T), int)
    for name, B, dil, dep in views:
        px, py, z = project(B, C)
        ix = np.clip(px.astype(int), 0, N - 1); iy = np.clip(py.astype(int), 0, N - 1)
        inb = (px >= 0) & (px < N) & (py >= 0) & (py < N)
        vis = inb & (z <= dep[iy, ix] + 0.012)
        vp = project(B, W)
        vx = np.clip(vp[0].astype(int), 0, N - 1); vy = np.clip(vp[1].astype(int), 0, N - 1)
        vout = ~dil[vy, vx]
        out = vis & (~dil[iy, ix] | vout[T].any(1))
        vv += vis; ev += out
    kill = (ev >= need)
    extra_votes.append(kill)
    print("prim", prims[pi]["node"], prims[pi]["prim"], "faces", len(T), "kill", int(kill.sum()), "visible>=3", int((vv >= 3).sum()))

if dry:
    sys.exit(0)

# rewrite indices in GLB, matching primitives by order of mesh primitives
b = open(src, "rb").read(); n = struct.unpack("<I", b[12:16])[0]
js2 = json.loads(b[20:20 + n]); off = 20 + n
bl = struct.unpack("<I", b[off:off + 4])[0]; blob = bytearray(b[off + 8:off + 8 + bl])

def append_acc(arr, ctype):
    pad = (4 - len(blob) % 4) % 4
    blob.extend(b"\x00" * pad)
    o = len(blob)
    data2 = arr.astype(np.uint16 if ctype == 5123 else np.uint32).tobytes()
    blob.extend(data2)
    js2["bufferViews"].append({"buffer": 0, "byteOffset": o, "byteLength": len(data2), "target": 34963})
    js2["accessors"].append({"bufferView": len(js2["bufferViews"]) - 1, "componentType": ctype, "count": int(len(arr)), "type": "SCALAR"})
    return len(js2["accessors"]) - 1

k = 0
for nd in js2["nodes"]:
    if "mesh" not in nd:
        continue
    for pr in js2["meshes"][nd["mesh"]]["primitives"]:
        kill = extra_votes[k]; k += 1
        if not kill.any():
            continue
        acc = js2["accessors"][pr["indices"]]
        idx = accessor(js2, blob, pr["indices"]).reshape(-1, 3)
        keep = idx[~kill].reshape(-1)
        ct = 5123 if keep.max(initial=0) < 65535 else 5125
        pr["indices"] = append_acc(keep, ct)
        print("kept faces", len(keep) // 3, "of", len(idx))
js2["buffers"][0]["byteLength"] = len(blob)
jb = json.dumps(js2, separators=(",", ":")).encode(); jb += b" " * ((4 - len(jb) % 4) % 4)
bb = bytes(blob); bb += b"\x00" * ((4 - len(bb) % 4) % 4)
out = bytearray(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(jb) + 8 + len(bb)))
out += struct.pack("<II", len(jb), 0x4E4F534A) + jb
out += struct.pack("<II", len(bb), 0x004E4942) + bb
open(dst, "wb").write(out)
print("WROTE", dst)
