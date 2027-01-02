import sys, bpy
argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb = argv[0], argv[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
bpy.context.view_layer.update()
n = 0
for o in bpy.data.objects:
    if o.type != "MESH": continue
    mw = o.matrix_world; inv = mw.inverted()
    for v in o.data.vertices:
        w = mw @ v.co
        if w.z < 0.0:  # blender z is three Y
            w.z = 0.0
            v.co = inv @ w
            n += 1
print("CLAMPED", n)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format="GLB", export_animations=True, export_image_format="WEBP", export_image_quality=92)
