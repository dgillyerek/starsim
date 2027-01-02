import sys, bpy
argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb, estr = argv[0], argv[1], float(argv[2])
egain = float(argv[3]) if len(argv) > 3 else 1.0
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
for m in bpy.data.materials:
    if not m.use_nodes: continue
    b = m.node_tree.nodes.get("Principled BSDF")
    if b:
        b.inputs["Emission Strength"].default_value = estr
        print("EMIS", m.name, estr)
if egain != 1.0:
    for im in bpy.data.images:
        if im.name.startswith("emissive"):
            px = list(im.pixels)
            for i in range(0, len(px), 4):
                px[i] *= egain; px[i+1] *= egain; px[i+2] *= egain
            im.pixels = px
            print("EMISSIVE TEX gain", egain)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format="GLB", export_animations=True, export_image_format="WEBP", export_image_quality=92)
