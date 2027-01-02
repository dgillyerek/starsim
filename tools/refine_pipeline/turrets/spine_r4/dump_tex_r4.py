import sys, bpy, os
argv = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=argv[0])
os.makedirs(argv[1], exist_ok=True)
seen = set()
for im in bpy.data.images:
    if im.size[0] == 0 or im.name in seen: continue
    seen.add(im.name)
    im.filepath_raw = os.path.join(argv[1], im.name.replace(".", "_") + ".png")
    im.file_format = "PNG"
    im.save()
    print("SAVED", im.name, im.size[:], im.colorspace_settings.name)
