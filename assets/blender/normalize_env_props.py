"""Normalize & decimate TRELLIS.2 / Hunyuan3D hero environment prop GLBs for Sector 09.

Usage:
  blender --background --python assets/blender/normalize_env_props.py
"""

import math
import os
import shutil
import sys
import tempfile

import bpy
from mathutils import Matrix

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HIGHPOLY_DIR = os.path.join(REPO_ROOT, "assets", "models", "env", "highpoly")
OUT_DIR = os.path.join(REPO_ROOT, "assets", "models", "env")
WEB_OUT_DIR = os.path.join(REPO_ROOT, "web-client", "public", "assets", "models", "env")
UE_OUT_DIR = os.path.join(REPO_ROOT, "unreal-client", "Content", "Models", "Env")

os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(WEB_OUT_DIR, exist_ok=True)
os.makedirs(UE_OUT_DIR, exist_ok=True)

# (target_height, max_horiz_extent, max_polys, yaw_deg)
ENV_SPECS = {
    "env_relay_core": (9.5, 7.6, 30000, 0.0),       # Fits strictly inside obstacle radius=4.2
    "env_cliff_wall_a": (8.0, 9.2, 18000, 0.0),     # Tall sheer columnar basalt cliff
    "env_cliff_wall_b": (6.5, 11.2, 18000, 0.0),    # Wide terraced basalt outcrop
    "env_hangar_bunker": (3.8, 7.4, 18000, 90.0),   # Hangar door faces +X toward basin center
    "env_radar_dish": (7.5, 5.8, 18000, 0.0),       # Orbital radar dish assembly
}


def convert_and_downscale_images(max_dim: int = 1024):
    """Ensure all packed images are PNG/JPEG (no WebP for UE 5.9) and <= max_dim for lean GLB."""
    with tempfile.TemporaryDirectory() as tmpdir:
        for idx, img in enumerate(bpy.data.images):
            if img.type != "IMAGE" or img.size[0] <= 0 or img.size[1] <= 0:
                continue
            w, h = img.size[0], img.size[1]
            needs_resize = max(w, h) > max_dim
            needs_convert = img.file_format not in ("PNG", "JPEG")
            if not needs_resize and not needs_convert:
                continue
            if needs_resize:
                scale = max_dim / float(max(w, h))
                nw = max(64, int(round(w * scale)))
                nh = max(64, int(round(h * scale)))
                img.scale(nw, nh)
                print(f"    Resized image '{img.name}': {w}x{h} -> {nw}x{nh}")
            tmp_path = os.path.join(tmpdir, f"env_tex_{idx}.png")
            img.filepath_raw = tmp_path
            img.file_format = "PNG"
            img.save()
            img.filepath = tmp_path
            img.reload()
            img.pack()


def normalize_prop(filepath: str, slug: str, spec: tuple) -> bool:
    target_h, max_horiz, max_polys, yaw_deg = spec
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=filepath)

    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not meshes:
        print(f"  [WARN] No meshes in {filepath}")
        return False

    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for o in list(bpy.context.scene.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)

    if abs(yaw_deg) > 1e-4:
        rot_m = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        for o in meshes:
            o.data.transform(rot_m)
            o.data.update()

    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    merged = bpy.context.view_layer.objects.active
    merged.name = f"HeroEnv_{slug}"
    merged.data.name = f"HeroEnv_{slug}_Mesh"

    # Prefix material names so renderers keep unique TRELLIS.2 baked PBR maps intact
    for m_i, mat in enumerate(merged.data.materials):
        if mat:
            mat.name = f"HeroEnv_{slug}_Mat{m_i}"

    # Ground Z=0, center X/Y, fit within both target_h and max_horiz
    xs = [v.co.x for v in merged.data.vertices]
    ys = [v.co.y for v in merged.data.vertices]
    zs = [v.co.z for v in merged.data.vertices]
    dx = max(0.001, max(xs) - min(xs))
    dy = max(0.001, max(ys) - min(ys))
    dz = max(0.001, max(zs) - min(zs))

    scale_h = target_h / dz
    scale_xy = max_horiz / max(dx, dy)
    scale = min(scale_h, scale_xy)
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    mat_norm = Matrix.Scale(scale, 4) @ Matrix.Translation((-cx, -cy, -min(zs)))
    merged.data.transform(mat_norm)
    merged.data.update()

    final_dx = dx * scale
    final_dy = dy * scale
    final_dz = dz * scale

    poly_count = len(merged.data.polygons)
    if poly_count > max_polys:
        ratio = float(max_polys) / float(poly_count)
        mod = merged.modifiers.new(name="DecimateEnvProp", type="DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = ratio
        bpy.ops.object.modifier_apply(modifier=mod.name)
        print(f"  Decimated {slug}: {poly_count} -> {len(merged.data.polygons)} polys")

    convert_and_downscale_images(max_dim=1024)

    out_path = os.path.join(OUT_DIR, f"{slug}.glb")
    bpy.ops.object.select_all(action="DESELECT")
    merged.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        export_image_format="JPEG",
        export_jpeg_quality=88,
        use_selection=True,
        export_yup=True,
        export_apply=True,
    )
    size_bytes = os.path.getsize(out_path)
    print(f"  [OK] {slug}.glb -> {size_bytes // 1024} KB (dims={final_dx:.2f}x{final_dy:.2f}x{final_dz:.2f})")

    for dst_dir in (WEB_OUT_DIR, UE_OUT_DIR):
        shutil.copy2(out_path, os.path.join(dst_dir, f"{slug}.glb"))
    return True


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    only_set = None
    if "--only" in argv:
        idx = argv.index("--only")
        if idx + 1 < len(argv):
            only_set = {s.strip() for s in argv[idx + 1].split(",") if s.strip()}

    if not os.path.isdir(HIGHPOLY_DIR):
        print(f"No highpoly dir at {HIGHPOLY_DIR}")
        return
    for slug, spec in ENV_SPECS.items():
        if only_set is not None and slug not in only_set:
            continue
        src = os.path.join(HIGHPOLY_DIR, f"{slug}.glb")
        if not os.path.isfile(src):
            print(f"  [SKIP] {slug}.glb not yet generated in highpoly/")
            continue
        normalize_prop(src, slug, spec)


if __name__ == "__main__":
    main()
