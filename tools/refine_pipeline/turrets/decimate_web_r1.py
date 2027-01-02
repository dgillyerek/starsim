#!/usr/bin/env python3
import sys, bpy
argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb, target_tris = argv[0], argv[1], int(argv[2])

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
bpy.context.view_layer.update()

mesh_objs = [o for o in bpy.data.objects if o.type == "MESH"]
cur_tris = sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o in mesh_objs)
ratio = min(1.0, max(0.05, target_tris / max(cur_tris, 1)))
print(f"DECIMATE: cur_tris={cur_tris} target={target_tris} ratio={ratio:.4f}")

for o in mesh_objs:
    bpy.context.view_layer.objects.active = o
    mod = o.modifiers.new(name="DecimateWeb", type="DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=mod.name)

new_tris = sum(sum(max(1, len(p.vertices) - 2) for p in o.data.polygons) for o in mesh_objs)
print(f"DECIMATE DONE: new_tris={new_tris}")
bpy.ops.export_scene.gltf(
    filepath=out_glb,
    export_format="GLB",
    export_animations=True,
    export_image_format="WEBP",
    export_image_quality=88,
)
