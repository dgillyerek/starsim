"""Batch-decimate oversized web-client GLB models using Blender 5.2 headless.

Operates ONLY on web-client/public/assets/models/**/*.glb.
Master high-poly assets under assets/models/ and assets/levels/ are NEVER modified.
"""

from __future__ import annotations

import os
from pathlib import Path

import bpy

REPO_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = REPO_ROOT / "web-client" / "public" / "assets" / "models"


def target_tris_for(path: Path, current_tris: int) -> int | None:
    rel = path.relative_to(MODELS_DIR).as_posix().lower()
    name = path.name.lower()

    if name == "axiom_mite.glb":
        target = 2500
    elif rel.startswith("harvest/"):
        target = 2500
    elif any(tok in name for tok in ("_ruin.glb", "_construct_", "_damaged.glb")):
        target = 6000
    elif name.endswith("_wreck.glb"):
        target = 8000
    elif name.startswith("env"):
        target = 8000
    elif any(tok in name for tok in ("_hq_", "_t12_", "_t3_", "pylon", "tendril", "depot", "turret")):
        if current_tris <= 22000:
            return None
        target = 14000
    else:
        if current_tris <= 18000:
            return None
        target = 9000

    if current_tris <= int(target * 1.15):
        return None
    return target


def count_tris(mesh_objs: list[bpy.types.Object]) -> int:
    depsgraph = bpy.context.evaluated_depsgraph_get()
    total = 0
    for obj in mesh_objs:
        me = obj.data
        me.calc_loop_triangles()
        total += len(me.loop_triangles)
    del depsgraph
    return total


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def decimate_file(path: Path) -> None:
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=str(path))

    mesh_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.data and len(o.data.polygons) > 0]
    if not mesh_objs:
        return

    before_tris = count_tris(mesh_objs)
    target = target_tris_for(path, before_tris)
    if target is None:
        return

    eligible = []
    fixed_tris = 0
    for obj in mesh_objs:
        me = obj.data
        if me.shape_keys and len(me.shape_keys.key_blocks) > 1:
            me.calc_loop_triangles()
            fixed_tris += len(me.loop_triangles)
            continue
        if me.users > 1:
            obj.data = me.copy()
        obj.data.calc_loop_triangles()
        eligible.append((obj, len(obj.data.loop_triangles)))

    elig_tris = sum(t for _, t in eligible)
    if elig_tris <= 0 or target <= fixed_tris:
        print(f"SKIP {path.name}: before={before_tris}, fixed={fixed_tris}, target={target}")
        return

    avail_target = max(400, target - fixed_tris)
    ratio = max(0.08, min(0.95, avail_target / float(elig_tris)))

    bpy.ops.object.mode_set(mode="OBJECT") if bpy.context.active_object and bpy.context.active_object.mode != "OBJECT" else None
    for obj, tris in eligible:
        if tris < 120:
            continue
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new(name="WebDecimate", type="DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = ratio
        mod.use_collapse_triangulate = True
        try:
            bpy.ops.object.modifier_move_to_index(modifier=mod.name, index=0)
        except Exception:
            pass
        try:
            bpy.ops.object.modifier_apply(modifier=mod.name)
        except Exception as exc:
            print(f"  WARN apply {path.name}/{obj.name}: {exc}")
            if mod.name in obj.modifiers:
                obj.modifiers.remove(mod)

    after_tris = count_tris(mesh_objs)
    if after_tris >= before_tris:
        print(f"KEEP {path.name}: before={before_tris} after={after_tris}")
        return

    tmp_path = path.with_suffix(".tmp.glb")
    before_mb = path.stat().st_size / 1e6
    bpy.ops.export_scene.gltf(
        filepath=str(tmp_path),
        export_format="GLB",
        export_animations=True,
        export_skins=True,
        export_materials="EXPORT",
        export_apply=False,
        export_yup=True,
    )
    if tmp_path.exists() and tmp_path.stat().st_size > 1024:
        os.replace(tmp_path, path)
        after_mb = path.stat().st_size / 1e6
        print(
            f"DECIMATED {path.relative_to(MODELS_DIR).as_posix()}: "
            f"{before_tris} -> {after_tris} tris ({before_mb:.2f} MB -> {after_mb:.2f} MB, ratio={ratio:.3f})"
        )
    elif tmp_path.exists():
        tmp_path.unlink()


def main() -> None:
    if not MODELS_DIR.exists():
        raise SystemExit(f"Missing {MODELS_DIR}")
    glbs = sorted(MODELS_DIR.rglob("*.glb"))
    print(f"Scanning {len(glbs)} web GLB models under {MODELS_DIR}")
    for p in glbs:
        try:
            decimate_file(p)
        except Exception as exc:
            print(f"ERROR {p.name}: {exc}")
    print("Done decimating web GLBs.")


if __name__ == "__main__":
    main()
