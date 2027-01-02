import sys, bpy
argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb, mode = argv[0], argv[1], argv[2]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
for m in bpy.data.materials:
    if not m.use_nodes: continue
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    if mode == "rough1":
        for l in list(b.inputs["Roughness"].links):
            nt.links.remove(l)
        b.inputs["Roughness"].default_value = 1.0
    elif mode == "nospec":
        if "Specular IOR Level" in b.inputs:
            b.inputs["Specular IOR Level"].default_value = 0.0
    elif mode == "albedo_only":
        for nm in ("Emission Color", "Emission Strength"):
            for l in list(b.inputs[nm].links):
                nt.links.remove(l)
        b.inputs["Emission Strength"].default_value = 0.0
        for l in list(b.inputs["Roughness"].links):
            nt.links.remove(l)
        b.inputs["Roughness"].default_value = 1.0
    print("MODE", mode)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format="GLB", export_animations=True, export_image_format="WEBP", export_image_quality=92)
