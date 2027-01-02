
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath="/workspace/starsim-99/repo/assets/models/xenovir_t12_gestation_polyp.glb")
for obj in bpy.data.objects:
    if obj.type == "MESH":
        verts = [obj.matrix_world @ v.co for v in obj.data.vertices]
        xs = [v.x for v in verts]; ys = [v.y for v in verts]; zs = [v.z for v in verts]
        print(f"XENO {obj.name:30s}: tris={len(obj.data.polygons):5d}, Z=[{min(zs):.2f},{max(zs):.2f}], X=[{min(xs):.2f},{max(xs):.2f}]")
