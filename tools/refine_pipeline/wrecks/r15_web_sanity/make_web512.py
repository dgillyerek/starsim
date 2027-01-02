
import sys, bpy
src, dst, target_tris = sys.argv[-3], sys.argv[-2], int(sys.argv[-1])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
mesh_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.data and len(o.data.polygons) > 0]
total = 0
for o in mesh_objs:
    o.data.calc_loop_triangles()
    total += len(o.data.loop_triangles)
ratio = min(1.0, target_tris / max(total, 1))
for o in mesh_objs:
    mod = o.modifiers.new("Decimate", "DECIMATE")
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=mod.name)
# Downscale all packed textures to 512x512
for img in bpy.data.images:
    if img.size[0] > 512 or img.size[1] > 512:
        img.scale(512, 512)
        img.pack()
after = 0
for o in mesh_objs:
    o.data.calc_loop_triangles()
    after += len(o.data.loop_triangles)
bpy.ops.export_scene.gltf(filepath=dst, export_format="GLB", export_texcoords=True, export_normals=True, export_materials="EXPORT")
print(f"WEB_DEC {dst}: {total} -> {after} tris, 512px textures")
