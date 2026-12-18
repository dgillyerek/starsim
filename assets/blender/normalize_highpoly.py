import argparse
import os
import math
import sys
import tempfile
import bpy
from mathutils import Matrix, Vector

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HIGHPOLY_DIR = os.path.join(REPO_ROOT, "assets", "models", "highpoly")
OUT_DIR = os.path.join(REPO_ROOT, "assets", "models")

TARGET_HEIGHTS = {
    "vanguard_ranger": 1.05,
    "vanguard_aegis": 1.25,
    "vanguard_valkyrie": 1.75,
    "vanguard_scavenger": 0.95,
    "axiom_vector": 0.95,
    "axiom_tessera": 1.35,
    "axiom_weaver": 1.55,
    "axiom_mite": 0.45,
    "axiom_fabricator": 0.85,
    "xenovir_nyx": 1.00,
    "xenovir_vesper": 1.35,
    "xenovir_maw": 1.70,
    "xenovir_forager": 0.85,
}

# Degrees around +Z in Blender to align model forward with +X (TRELLIS.2 outputs face -Y/+Y; +90 aligns to +X)
YAW_OFFSET_DEG = {
    "vanguard_valkyrie": 90.0,
    "axiom_mite": 0.0,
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

    # Detach meshes cleanly from any glTF root empties and remove empties
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for o in list(bpy.context.scene.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)

    # Rotate vertices directly around +Z to guarantee +X forward facing
    yaw_deg = YAW_OFFSET_DEG.get(target_name, 90.0)
    if abs(yaw_deg) > 1e-4:
        rot_m = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        for o in meshes:
            o.data.transform(rot_m)
            o.data.update()
        bpy.context.view_layer.update()

    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    merged = bpy.context.view_layer.objects.active
    merged.name = target_name
    merged.data.name = target_name

    # Exact vertex-space normalization matching rig_valkyrie_mech.py (centered X/Y, grounded Z=0)
    xs = [v.co.x for v in merged.data.vertices]
    ys = [v.co.y for v in merged.data.vertices]
    zs = [v.co.z for v in merged.data.vertices]
    cur_h = max(0.001, max(zs) - min(zs))
    scale = target_h / cur_h
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    mat_norm = Matrix.Scale(scale, 4) @ Matrix.Translation((-cx, -cy, -min(zs)))
    merged.data.transform(mat_norm)
    merged.data.update()

    poly_count = len(merged.data.polygons)
    if poly_count > 60000:
        ratio = 50000.0 / float(poly_count)
        mod = merged.modifiers.new(name="DecimateHighPoly", type="DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = ratio
        bpy.ops.object.modifier_apply(modifier=mod.name)
        print(f"Decimated {target_name}: {poly_count} -> {len(merged.data.polygons)} polys")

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
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Normalize high-poly unit GLBs")
    parser.add_argument("--only", type=str, default="", help="Comma-separated unit stems to process")
    args = parser.parse_args(argv)
    only_set = {s.strip() for s in args.only.split(",") if s.strip()} if args.only else None

    if not os.path.isdir(HIGHPOLY_DIR):
        print(f"No highpoly folder at {HIGHPOLY_DIR}; nothing to import.")
        return
    for fname in sorted(os.listdir(HIGHPOLY_DIR)):
        stem, ext = os.path.splitext(fname)
        if ext.lower() not in (".glb", ".gltf", ".fbx"):
            continue
        if only_set is not None and stem not in only_set:
            continue
        if stem in ("vanguard_valkyrie", "vanguard_aegis", "vanguard_ranger"):
            print(f"[SKIP] {stem} is managed by a dedicated rigging script (preserving rigged/animated GLB).")
            continue
        if stem in TARGET_HEIGHTS:
            normalize_file(os.path.join(HIGHPOLY_DIR, fname), stem, TARGET_HEIGHTS[stem])


if __name__ == "__main__":
    main()
