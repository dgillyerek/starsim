import bpy, os, sys, math
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, ffd_npz, out_glb = argv[0], argv[1], argv[2]

data = np.load(ffd_npz)
bmin = data["bmin"].astype(np.float64)
bmax = data["bmax"].astype(np.float64)
grid = data["grid"].astype(np.float64)
G = grid.shape[0]

def eval_ffd_batch(pts):
    norm = np.clip((pts - bmin[None, :]) / np.maximum(bmax - bmin, 1e-6)[None, :], 0.0, 1.0 - 1e-6) * (G - 1)
    i0 = np.floor(norm).astype(np.int32)
    f = norm - i0
    i1 = np.minimum(i0 + 1, G - 1)
    fx, fy, fz = f[:, 0:1], f[:, 1:2], f[:, 2:3]
    ix0, iy0, iz0 = i0[:, 0], i0[:, 1], i0[:, 2]
    ix1, iy1, iz1 = i1[:, 0], i1[:, 1], i1[:, 2]
    disp = (
        grid[ix0, iy0, iz0] * (1 - fx) * (1 - fy) * (1 - fz) +
        grid[ix1, iy0, iz0] * fx       * (1 - fy) * (1 - fz) +
        grid[ix0, iy1, iz0] * (1 - fx) * fy       * (1 - fz) +
        grid[ix1, iy1, iz0] * fx       * fy       * (1 - fz) +
        grid[ix0, iy0, iz1] * (1 - fx) * (1 - fy) * fz +
        grid[ix1, iy0, iz1] * fx       * (1 - fy) * fz +
        grid[ix0, iy1, iz1] * (1 - fx) * fy       * fz +
        grid[ix1, iy1, iz1] * fx       * fy       * fz
    )
    return pts + disp

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
bpy.context.view_layer.update()

# Evaluate deformed world-space vertex positions, keeping exact original ground plane (min Y)
mesh_objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
orig_min_y = 1e9
new_min_y = 1e9
cached = []
for o in mesh_objs:
    n = len(o.data.vertices)
    if n == 0:
        continue
    mw = np.array(o.matrix_world, dtype=np.float64)
    mwi = np.array(o.matrix_world.inverted(), dtype=np.float64)
    co = np.empty(n * 3, dtype=np.float64)
    o.data.vertices.foreach_get("co", co)
    co = co.reshape((n, 3))
    ones = np.ones((n, 1), dtype=np.float64)
    b_world = (np.hstack([co, ones]) @ mw.T)[:, :3]
    g_pts = np.stack([b_world[:, 0], b_world[:, 2], -b_world[:, 1]], axis=-1)
    g_new = eval_ffd_batch(g_pts)
    orig_min_y = min(orig_min_y, float(g_pts[:, 1].min()))
    new_min_y = min(new_min_y, float(g_new[:, 1].min()))
    cached.append((o, mwi, ones, g_new))

dy_shift = new_min_y - orig_min_y
for o, mwi, ones, g_new in cached:
    g_adj = g_new.copy()
    g_adj[:, 1] -= dy_shift
    b_new = np.stack([g_adj[:, 0], -g_adj[:, 2], g_adj[:, 1]], axis=-1)
    loc_new = (np.hstack([b_new, ones]) @ mwi.T)[:, :3]
    o.data.vertices.foreach_set("co", loc_new.astype(np.float32).ravel())
    o.data.update()

os.makedirs(os.path.dirname(os.path.abspath(out_glb)), exist_ok=True)
bpy.ops.export_scene.gltf(
    filepath=out_glb,
    export_format='GLB',
    export_animations=True,
    export_nla_strips=True,
)
print(f"EXPORTED: {out_glb} ({os.path.getsize(out_glb):,} bytes) orig_min_y={orig_min_y:.4f} dy_shift={dy_shift:+.4f}")
