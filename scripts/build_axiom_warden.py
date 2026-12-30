import bpy, os, sys, math
from mathutils import Vector

IN_GLB = "/workspace/starsim-99/repo/assets/models/axiom_warden.glb"
WORK_DIR = "/workspace/starsim-99/axiom_warden/work"
OUT_GLB = sys.argv[-1] if len(sys.argv) > 1 and sys.argv[-1].endswith(".glb") else os.path.join(WORK_DIR, "axiom_warden_v3.glb")
os.makedirs(WORK_DIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=IN_GLB)

pts = []
for o in bpy.context.scene.objects:
    if o.type == 'MESH':
        pts.extend([o.matrix_world @ Vector(c) for c in o.bound_box])
min_z = min(p.z for p in pts)
max_z = max(p.z for p in pts)
h = max_z - min_z
max_r = max(math.hypot(p.x, p.y) for p in pts)

for o in bpy.context.scene.objects:
    if o.type != 'MESH':
        continue
    name = o.name
    mw = o.matrix_world
    mwi = mw.inverted()
    is_dome = ('Dome' in name or 'Crystal' in name or 'Core' in name)
    for v in o.data.vertices:
        wp = mw @ v.co
        r_xy = math.hypot(wp.x, wp.y)
        nz = (wp.z - min_z) / max(h, 1e-6)
        if is_dome or (r_xy < 0.62 and nz > 0.54):
            # Tall hemispherical cyan geodesic crystal dome matching Front/Side/Back turnarounds
            extra_z = max(0.0, (wp.z - (min_z + h * 0.44))) * 0.62
            wp.z += extra_z
            wp.x *= 1.07
            wp.y *= 1.07
        else:
            nr = r_xy / max(max_r, 1e-6)
            if nr < 0.72:
                scale_r = 1.09
            else:
                t = min(1.0, (nr - 0.72) / 0.28)
                scale_r = 1.09 * (1.0 - t) + 0.94 * t
            wp.x *= scale_r
            wp.y *= scale_r
            wp.z = min_z + (wp.z - min_z) * 1.16
        v.co = mwi @ wp
    o.data.update()

bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format='GLB',
    export_animations=True,
    export_nla_strips=True,
)
print(f"EXPORTED: {OUT_GLB} ({os.path.getsize(OUT_GLB):,} bytes)")
