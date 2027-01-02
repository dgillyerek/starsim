#!/usr/bin/env python3
import bpy, sys
in_glb, out_glb = sys.argv[-2], sys.argv[-1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
meshes = [x for x in bpy.context.scene.objects if x.type == "MESH"]
bpy.ops.object.select_all(action="DESELECT")
for o in meshes: o.select_set(True)
if meshes:
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

dropped = 0
for o in meshes:
    if not o.data.vertices: continue
    zs = [v.co.z for v in o.data.vertices]
    zmin, zmax = min(zs), max(zs)
    # Any disconnected small rubble/rebar object floating above 0.35m -> drop onto rubble base
    if zmin > 0.35 and len(o.data.vertices) < 500:
        dz = zmin - 0.05
        for v in o.data.vertices:
            v.co.z -= dz
        o.data.update()
        dropped += 1
        print(f"GROUNDED_OBJ {o.name}: verts={len(o.data.vertices)} old_zmin={zmin:.3f}")
print("TOTAL_GROUNDED:", dropped)
bpy.ops.export_scene.gltf(
    filepath=out_glb,
    export_format="GLB",
    export_image_format="JPEG",
    export_jpeg_quality=88,
    export_materials="EXPORT",
    export_texcoords=True,
    export_normals=True,
)
