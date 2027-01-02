import sys, json, math
import numpy as np
from PIL import Image
from scipy import ndimage
ROOT = "/workspace/starsim-99/units/round_r1/bombard"
REN = sys.argv[1]
need = int(sys.argv[2]) if len(sys.argv) > 2 else 3
cams = json.load(open(ROOT + "/locked_cameras.json"))
N = 512

def basis(cam):
    az = math.radians(float(cam["azimuthDeg"])); el = math.radians(float(cam["elevationDeg"]))
    dist = float(cam["distance"]); target = np.array(cam["target"], float)
    pos = target + dist * np.array([math.cos(el) * math.sin(az), math.sin(el), math.cos(el) * math.cos(az)])
    fwd = target - pos; fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, np.array([0.0, 1.0, 0.0]))
    if np.linalg.norm(right) < 1e-6:
        right = np.array([0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd); up /= np.linalg.norm(up)
    f = 1.0 / math.tan(math.radians(float(cam["fov"])) * 0.5)
    return pos, fwd, right, up, f

views = []
for name, cam in cams.items():
    B = basis(cam)
    cm = np.asarray(Image.open(f"{ROOT}/masks/{name}_mask.png").convert("L").resize((N, N))) > 127
    rm = np.asarray(Image.open(f"{ROOT}/{REN}/{name}_mask.png").convert("RGBA").resize((N, N)))[..., 3] > 16
    miss = cm & ~ndimage.binary_dilation(rm, iterations=2)
    views.append((name, B, miss, cm, rm))
    print(name, "miss px", int(miss.sum()))

lo = np.array([-2.6, -0.3, -3.0]); hi = np.array([2.7, 3.7, 3.0])
step = 0.04
xs = np.arange(lo[0], hi[0], step); ys = np.arange(lo[1], hi[1], step); zs = np.arange(lo[2], hi[2], step)
G = np.stack(np.meshgrid(xs, ys, zs, indexing="ij"), -1).reshape(-1, 3)
votes = np.zeros(len(G), int)
seen = np.zeros(len(G), int)
for name, B, miss, cm, rm in views:
    pos, fwd, right, up, f = B
    rel = G - pos
    z = rel @ fwd
    px = ((rel @ right) / z * f + 1) * 0.5 * N
    py = (1 - (rel @ up) / z * f) * 0.5 * N
    inb = (px >= 0) & (px < N) & (py >= 0) & (py < N) & (z > 0)
    ix = np.clip(px.astype(int), 0, N - 1); iy = np.clip(py.astype(int), 0, N - 1)
    votes += inb & miss[iy, ix]
    seen += inb
cand = (votes >= need)
print("candidate voxels", int(cand.sum()), "of", len(G))
C = G[cand]
np.save(ROOT + "/work/miss_voxels.npy", C)
# project candidates back to each view for a picture
tiles = []
for name, B, miss, cm, rm in views:
    pos, fwd, right, up, f = B
    img = np.zeros((N, N, 3), np.uint8)
    img[cm] = (60, 60, 60)
    img[rm] = (110, 110, 140)
    img[miss] = (40, 200, 40)
    if len(C):
        rel = C - pos
        z = rel @ fwd
        px = ((rel @ right) / z * f + 1) * 0.5 * N
        py = (1 - (rel @ up) / z * f) * 0.5 * N
        ix = np.clip(px.astype(int), 0, N - 1); iy = np.clip(py.astype(int), 0, N - 1)
        img[iy, ix] = (255, 60, 60)
    tiles.append(Image.fromarray(img).resize((300, 300)))
o = Image.new("RGB", (300 * 5, 300))
for i, t in enumerate(tiles):
    o.paste(t, (300 * i, 0))
o.save(ROOT + "/work/miss_voxels.png")
if len(C):
    print("cand bounds", C.min(0).round(3), C.max(0).round(3))
