import os
import sys
import bpy
from mathutils import Vector

DEFAULT_SRC = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "models", "highpoly", "vanguard_hq_ares_lander_hunyuan.glb")
)
DEFAULT_DST = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "models", "vanguard_hq_ares_lander.glb")
)

argv = sys.argv
if "--" in argv:
    extra = argv[argv.index("--") + 1:]
else:
    extra = []

SRC = os.path.abspath(extra[0]) if len(extra) >= 1 else DEFAULT_SRC
DST = os.path.abspath(extra[1]) if len(extra) >= 2 else DEFAULT_DST
MESH_NAME = extra[2] if len(extra) >= 3 else "vanguard_hq_ares_lander"
TARGET_EXTENT = float(extra[3]) if len(extra) >= 4 else 2.25

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)

meshes = [o for o in bpy.data.objects if o.type == "MESH"]
print(f"[normalize_hunyuan] Imported {len(meshes)} mesh(es) from {SRC}")

bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
if len(meshes) > 1:
    bpy.ops.object.join()
obj = bpy.context.active_object
obj.name = MESH_NAME
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

bbox = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
min_x, max_x = min(v.x for v in bbox), max(v.x for v in bbox)
min_y, max_y = min(v.y for v in bbox), max(v.y for v in bbox)
min_z, max_z = min(v.z for v in bbox), max(v.z for v in bbox)
span_xy = max(max_x - min_x, max_y - min_y, 1e-4)
scale = TARGET_EXTENT / span_xy

obj.location.x = -(min_x + max_x) * 0.5
obj.location.y = -(min_y + max_y) * 0.5
obj.location.z = -min_z
bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
obj.scale = (scale, scale, scale)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

print(
    f"[normalize_hunyuan] {MESH_NAME}: {len(obj.data.vertices)} verts, "
    f"{len(obj.data.polygons)} polys, scale={scale:.4f}"
)

os.makedirs(os.path.dirname(DST), exist_ok=True)
bpy.ops.export_scene.gltf(
    filepath=DST,
    export_format="GLB",
    export_apply=True,
    export_texcoords=True,
    export_normals=True,
    export_materials="EXPORT",
    export_yup=True,
)
print(f"[normalize_hunyuan] Exported {DST}")
