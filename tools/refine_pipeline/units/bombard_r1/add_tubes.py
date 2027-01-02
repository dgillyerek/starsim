import sys, json, struct
import numpy as np
sys.path.insert(0, "/workspace/starsim-99/units/round_r1")
from gltf_world import read_glb, accessor, mesh_primitives_world
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

# add_tubes.py src vox.npy dst min_cluster radius max_gap
src, vox, dst = sys.argv[1], sys.argv[2], sys.argv[3]
min_cluster = int(sys.argv[4]); radius = float(sys.argv[5]); max_gap = float(sys.argv[6])
dark_uv = np.load("work/dark_uv.npy")
# bounds limits: keep within 2% of baseline size, y >= 0
LIM_MIN = np.array([-2.0804 - 0.02 * 4.25, 0.0, -2.5337 - 0.02 * 5.0621])
LIM_MAX = np.array([2.1696 + 0.02 * 4.25, 3.2669 + 0.02 * 3.2669, 2.5284 + 0.02 * 5.0621])
C = np.load(vox)
C = C[C[:, 1] >= 0.0]
pairs = cKDTree(C).query_pairs(0.09, output_type="ndarray")
g = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(len(C), len(C)))
nc, lab = connected_components(g, directed=False)
sizes = np.bincount(lab)

js, blob, data, prims = mesh_primitives_world(src)
hull = [p for p in prims if p["node"] == "Bombard_Hull"][0]
V = hull["world"]
tree = cKDTree(V)

tubes = []
for k in range(nc):
    if sizes[k] < min_cluster:
        continue
    P = C[lab == k]
    d, idx = tree.query(P)
    j = int(np.argmin(d))
    base = V[idx[j]]
    if d[j] > max_gap:
        print("skip far cluster", int(sizes[k]), round(float(d[j]), 3))
        continue
    far = P[int(np.argmax(np.linalg.norm(P - base, axis=1)))].copy()
    # pull the tip back along the tube until it is inside the bounds limits (with radius margin)
    for _ in range(40):
        if np.all(far >= LIM_MIN + 2.2 * radius) and np.all(far <= LIM_MAX - 2.2 * radius):
            break
        far = base + (far - base) * 0.9
    if np.linalg.norm(far - base) < 0.05:
        continue
    tubes.append((base, far, int(idx[j]), int(sizes[k])))
    print("tube", int(sizes[k]), "base", base.round(2), "far", far.round(2), "gap", round(float(d[j]), 3))

def cylinder(a, b, r, seg=8):
    axis = b - a
    L = np.linalg.norm(axis)
    axis = axis / L
    tmp = np.array([0, 1.0, 0]) if abs(axis[1]) < 0.9 else np.array([1.0, 0, 0])
    u = np.cross(axis, tmp); u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    # extend slightly into the body so it joins
    a2 = a - axis * min(0.08, L * 0.5)
    ring = []
    for s in range(seg):
        t = 2 * np.pi * s / seg
        ring.append(u * np.cos(t) + v * np.sin(t))
    ring = np.array(ring)
    verts = []
    norms = []
    for s in range(seg):
        verts.append(a2 + ring[s] * r * 1.15); norms.append(ring[s])
    for s in range(seg):
        verts.append(b + ring[s] * r * 0.55); norms.append(ring[s])
    tip = len(verts); verts.append(b + axis * r * 0.6); norms.append(axis)
    faces = []
    for s in range(seg):
        s2 = (s + 1) % seg
        faces.append((s, s2, seg + s2)); faces.append((s, seg + s2, seg + s))
        faces.append((seg + s, seg + s2, tip))
    return np.array(verts), np.array(norms), np.array(faces)

b = open(src, "rb").read(); n = struct.unpack("<I", b[12:16])[0]
js2 = json.loads(b[20:20 + n]); off = 20 + n
bl = struct.unpack("<I", b[off:off + 4])[0]; blob2 = bytearray(b[off + 8:off + 8 + bl])

def append_acc(arr, ctype, typ, target):
    pad = (4 - len(blob2) % 4) % 4
    blob2.extend(b"\x00" * pad)
    o = len(blob2)
    dt = {5126: np.float32, 5123: np.uint16, 5125: np.uint32, 5121: np.uint8}[ctype]
    data2 = np.asarray(arr).astype(dt).tobytes()
    blob2.extend(data2)
    js2["bufferViews"].append({"buffer": 0, "byteOffset": o, "byteLength": len(data2), "target": target})
    acc = {"bufferView": len(js2["bufferViews"]) - 1, "componentType": ctype, "count": int(len(arr)), "type": typ}
    if typ == "VEC3" and ctype == 5126:
        acc["min"] = [float(x) for x in np.asarray(arr).min(0)]; acc["max"] = [float(x) for x in np.asarray(arr).max(0)]
    js2["accessors"].append(acc)
    return len(js2["accessors"]) - 1

hull_node = [nd for nd in js2["nodes"] if nd.get("name") == "Bombard_Hull"][0]
prim = js2["meshes"][hull_node["mesh"]]["primitives"][0]
attrs = {k: accessor(js2, blob2, v) for k, v in prim["attributes"].items()}
old_idx = accessor(js2, blob2, prim["indices"]).reshape(-1).astype(np.int64)
base_count = len(attrs["POSITION"])

newP, newN, newUV, newJ, newW, newI = [], [], [], [], [], []
voff = base_count
for base, far, vi, sz in tubes:
    vp, vn, vf = cylinder(base, far, radius)
    newP.append(vp); newN.append(vn)
    newUV.append(np.repeat(dark_uv[None, :], len(vp), 0))
    newJ.append(np.repeat(attrs["JOINTS_0"][vi][None, :], len(vp), 0))
    newW.append(np.repeat(attrs["WEIGHTS_0"][vi][None, :], len(vp), 0))
    newI.append((vf + voff).reshape(-1))
    voff += len(vp)

if newP:
    allP = np.concatenate([attrs["POSITION"]] + newP)
    allN = np.concatenate([attrs["NORMAL"]] + newN)
    allUV = np.concatenate([attrs["TEXCOORD_0"]] + newUV)
    allJ = np.concatenate([attrs["JOINTS_0"]] + newJ)
    allW = np.concatenate([attrs["WEIGHTS_0"]] + newW)
    allI = np.concatenate([old_idx] + newI)
    prim["attributes"]["POSITION"] = append_acc(allP, 5126, "VEC3", 34962)
    prim["attributes"]["NORMAL"] = append_acc(allN, 5126, "VEC3", 34962)
    prim["attributes"]["TEXCOORD_0"] = append_acc(allUV, 5126, "VEC2", 34962)
    prim["attributes"]["JOINTS_0"] = append_acc(allJ, js2["accessors"][prim["attributes"]["JOINTS_0"]]["componentType"], "VEC4", 34962)
    prim["attributes"]["WEIGHTS_0"] = append_acc(allW, 5126, "VEC4", 34962)
    prim["indices"] = append_acc(allI, 5123 if allI.max() < 65535 else 5125, "SCALAR", 34963)
    print("added verts", voff - base_count, "tris", (len(allI) - len(old_idx)) // 3, "tubes", len(tubes))

js2["buffers"][0]["byteLength"] = len(blob2)
jb = json.dumps(js2, separators=(",", ":")).encode(); jb += b" " * ((4 - len(jb) % 4) % 4)
bb = bytes(blob2); bb += b"\x00" * ((4 - len(bb) % 4) % 4)
out = bytearray(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(jb) + 8 + len(bb)))
out += struct.pack("<II", len(jb), 0x4E4F534A) + jb
out += struct.pack("<II", len(bb), 0x004E4942) + bb
open(dst, "wb").write(out)
print("WROTE", dst)
