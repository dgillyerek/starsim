import sys, bpy, bmesh
argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb = argv[0], argv[1]
dist = float(argv[2]) if len(argv) > 2 else 1e-5
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
for o in [o for o in bpy.data.objects if o.type == "MESH"]:
    bm = bmesh.new(); bm.from_mesh(o.data)
    n0 = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dist)
    n1 = len(bm.verts)
    bm.to_mesh(o.data); bm.free()
    o.data.update()
    try:
        o.data.normals_split_custom_set([(0, 0, 0)] * len(o.data.loops))
    except Exception as e:
        print("custom normals", e)
    for p in o.data.polygons:
        p.use_smooth = True
    print("WELD", o.name, n0, "->", n1)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format="GLB", export_animations=True, export_image_format="WEBP", export_image_quality=88)
