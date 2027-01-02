import sys, bpy
argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb = argv[0], argv[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
bpy.context.view_layer.update()
for host_name in ("Base", "TurretYaw", "TurretPitch"):
    host = bpy.data.objects.get(host_name)
    kids = [o for o in bpy.data.objects if o.type == "MESH" and o.parent == host and o.name.startswith("tube_")]
    if not kids: continue
    bpy.ops.object.select_all(action="DESELECT")
    for k in kids: k.select_set(True)
    host.select_set(True)
    bpy.context.view_layer.objects.active = host
    bpy.ops.object.join()
    print("JOINED", host_name, len(kids))
print("OBJS", [(o.name, o.parent.name if o.parent else None) for o in bpy.data.objects])
bpy.ops.export_scene.gltf(filepath=out_glb, export_format="GLB", export_animations=True, export_image_format="WEBP", export_image_quality=92)
