import os
import bpy
from mathutils import Vector

HIGHPOLY_DIR = r"D:\Development\StarSim\assets\models\highpoly"
OUT_DIR = r"D:\Development\StarSim\assets\models"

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

    out_path = os.path.join(OUT_DIR, f"{target_name}.glb")
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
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
