import os
import bpy

SRC_MODELS = r"D:\Development\StarSim\assets\models"
DST_MODELS = r"D:\Development\StarSim\unreal-client\Content\Models"
SRC_LEVEL = r"D:\Development\StarSim\assets\levels\sector09.glb"
DST_LEVEL = r"D:\Development\StarSim\unreal-client\Content\Levels\sector09.glb"


def bake_single_glb(src_path, dst_path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src_path)

    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not meshes:
        print(f"WARNING: no meshes in {src_path}")
        return

    # Unparent while keeping world transform, apply transforms, then join into a single mesh
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    if len(meshes) > 1:
        bpy.ops.object.join()

    # Delete leftover empties/cameras/lights
    for o in list(bpy.context.scene.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)

    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(
        filepath=dst_path,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
    )
    print(f"Baked unified UE5 GLB: {dst_path} ({os.path.getsize(dst_path)} bytes)")


def main():
    for fname in os.listdir(SRC_MODELS):
        if fname.endswith(".glb"):
            bake_single_glb(os.path.join(SRC_MODELS, fname), os.path.join(DST_MODELS, fname))


if __name__ == "__main__":
    main()
