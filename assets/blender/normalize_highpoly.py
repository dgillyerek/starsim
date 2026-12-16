import os
import math
import tempfile
import bpy
from mathutils import Vector

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HIGHPOLY_DIR = os.path.join(REPO_ROOT, "assets", "models", "highpoly")
OUT_DIR = os.path.join(REPO_ROOT, "assets", "models")

TARGET_HEIGHTS = {
    "vanguard_ranger": 1.05,
    "vanguard_aegis": 1.25,
    "vanguard_valkyrie": 1.75,
    "axiom_vector": 0.95,
    "axiom_tessera": 1.35,
    "axiom_weaver": 1.55,
    "axiom_mite": 0.45,
    "xenovir_nyx": 1.00,
    "xenovir_vesper": 1.35,
    "xenovir_maw": 1.70,
}

# Degrees around +Z in Blender to align model forward with +X
YAW_OFFSET_DEG = {
    "vanguard_valkyrie": 90.0,
}


def normalize_file(filepath, target_name, target_h):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ext = os.path.splitext(filepath)[1].lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=filepath)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=filepath)
    else:
        return False

    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not meshes:
        return False

    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]

    yaw_deg = YAW_OFFSET_DEG.get(target_name, 0.0)
    if abs(yaw_deg) > 1e-4:
        yaw_root = bpy.data.objects.new("YawRoot", None)
        bpy.context.collection.objects.link(yaw_root)
        for o in bpy.context.scene.objects:
            if o != yaw_root and o.parent is None:
                o.parent = yaw_root
        yaw_root.rotation_euler = (0.0, 0.0, math.radians(yaw_deg))
        bpy.context.view_layer.update()
        bpy.ops.object.select_all(action="DESELECT")
        for o in meshes:
            o.select_set(True)
        bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
        bpy.data.objects.remove(yaw_root, do_unlink=True)

    # Compute world-space bounding box across all imported meshes
    min_v = Vector((1e9, 1e9, 1e9))
    max_v = Vector((-1e9, -1e9, -1e9))
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for o in meshes:
        eo = o.evaluated_get(depsgraph)
        for corner in eo.bound_box:
            wc = eo.matrix_world @ Vector(corner)
            min_v.x = min(min_v.x, wc.x)
            min_v.y = min(min_v.y, wc.y)
            min_v.z = min(min_v.z, wc.z)
            max_v.x = max(max_v.x, wc.x)
            max_v.y = max(max_v.y, wc.y)
            max_v.z = max(max_v.z, wc.z)

    cur_h = max(0.001, max_v.z - min_v.z)
    scale = target_h / cur_h
    cx = 0.5 * (min_v.x + max_v.x)
    cy = 0.5 * (min_v.y + max_v.y)

    root = bpy.data.objects.new("Root", None)
    bpy.context.collection.objects.link(root)
    for o in bpy.context.scene.objects:
        if o != root and o.parent is None:
            o.parent = root

    root.location = (-cx * scale, -cy * scale, -min_v.z * scale)
    root.scale = (scale, scale, scale)
    bpy.context.view_layer.update()

    # Bake transforms and join all submeshes into a single multi-material mesh for UE5 StaticMesh import
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.data.objects.remove(root, do_unlink=True)

    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    merged = bpy.context.view_layer.objects.active
    merged.name = target_name
    merged.data.name = target_name

    out_path = os.path.join(OUT_DIR, f"{target_name}.glb")
    # Convert any WebP/unusual packed images to lossless PNG so UE 5.9 Interchange doesn't reject EXT_texture_webp
    with tempfile.TemporaryDirectory() as tmpdir:
        for idx, img in enumerate(bpy.data.images):
            if img.type == "IMAGE" and img.size[0] > 0 and img.file_format not in ("PNG", "JPEG"):
                tmp_png = os.path.join(tmpdir, f"tex_{idx}.png")
                img.filepath_raw = tmp_png
                img.file_format = "PNG"
                img.save()
                img.filepath = tmp_png
                img.reload()
                img.pack()

    bpy.ops.object.select_all(action="DESELECT")
    merged.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        export_image_format="AUTO",
        use_selection=True,
        export_yup=True,
        export_apply=True,
    )
    print(f"Normalized {filepath} -> {out_path} (height={target_h})")
    return True


def main():
    if not os.path.isdir(HIGHPOLY_DIR):
        print(f"No highpoly folder at {HIGHPOLY_DIR}; nothing to import.")
        return
    for fname in os.listdir(HIGHPOLY_DIR):
        stem, ext = os.path.splitext(fname)
        if ext.lower() not in (".glb", ".gltf", ".fbx"):
            continue
        if stem in TARGET_HEIGHTS:
            normalize_file(os.path.join(HIGHPOLY_DIR, fname), stem, TARGET_HEIGHTS[stem])


if __name__ == "__main__":
    main()
