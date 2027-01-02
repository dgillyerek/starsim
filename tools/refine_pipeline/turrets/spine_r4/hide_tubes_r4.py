import sys, bpy
argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb = argv[0], argv[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
n = 0
for o in list(bpy.data.objects):
    if o.type == "MESH" and o.name.startswith("tube_"):
        bpy.data.objects.remove(o, do_unlink=True); n += 1
print("REMOVED tubes", n)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format="GLB", export_animations=True, export_image_format="WEBP", export_image_quality=92)
