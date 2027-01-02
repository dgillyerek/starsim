import sys, bpy
argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb, target_total, tube_ratio = argv[0], argv[1], int(argv[2]), float(argv[3])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
bpy.context.view_layer.update()
mesh_objs = [o for o in bpy.data.objects if o.type == "MESH"]
def tris(o):
    o.data.calc_loop_triangles(); return len(o.data.loop_triangles)
def dec(o, ratio):
    if ratio >= 0.999: return
    bpy.context.view_layer.objects.active = o
    mod = o.modifiers.new(name="Dec", type="DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = max(0.02, ratio)
    mod.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=mod.name)
body = [o for o in mesh_objs if not o.name.startswith("tube_")]
tubes = [o for o in mesh_objs if o.name.startswith("tube_")]
for o in tubes: dec(o, tube_ratio)
tt = sum(tris(o) for o in tubes); bt = sum(tris(o) for o in body)
ratio = min(1.0, (target_total - tt) / max(bt, 1))
for o in body: dec(o, ratio)
print("SPLIT tubes", tt, "body", sum(tris(o) for o in body), "total", sum(tris(o) for o in mesh_objs), "body_ratio", round(ratio, 4))
bpy.ops.export_scene.gltf(filepath=out_glb, export_format="GLB", export_animations=True, export_image_format="WEBP", export_image_quality=88)
