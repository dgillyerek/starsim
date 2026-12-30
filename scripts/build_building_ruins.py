#!/usr/bin/env python3
"""Build dedicated StarSim building ruin GLBs from the intact building models.

Usage:
  blender --background --python scripts/build_building_ruins.py

The script cell-fractures each building, removes and slumps chunks to match the
faction ruin plates, adds rubble / rebar / withered tendrils / slime, bakes a
char tint into materials, and writes `<stem>_ruin.glb` into all four model mirrors.
"""
from __future__ import annotations

import math
import os
import random
import shutil
import sys

import bpy
from mathutils import Euler, Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC_DIR = os.path.join(ROOT, "assets", "models")
MIRRORS = [
    os.path.join(ROOT, "assets", "models"),
    os.path.join(ROOT, "web-client", "public", "assets", "models"),
    os.path.join(ROOT, "unity-client", "Assets", "Models"),
    os.path.join(ROOT, "unreal-client", "Content", "Models"),
]

BUILDINGS = [
    ("vanguard_hq_ares_lander", "vanguard"),
    ("vanguard_t12_drop_armory", "vanguard"),
    ("vanguard_t3_strider_gantry", "vanguard"),
    ("axiom_hq_consensus_spire", "axiom"),
    ("axiom_t12_chassis_compiler", "axiom"),
    ("axiom_t3_singularity_forge", "axiom"),
    ("axiom_siphon_pylon", "axiom"),
    ("xenovir_hq_brood_ark", "xenovir"),
    ("xenovir_t12_gestation_polyp", "xenovir"),
    ("xenovir_t3_chrysalis_pit", "xenovir"),
    ("xenovir_bloom_tendril", "xenovir"),
]


def clear_scene() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.collections):
        for item in list(block):
            if item.users == 0:
                block.remove(item)


def mesh_objects():
    return [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]


def world_bbox(obj):
    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs = [c.x for c in corners]
    ys = [c.y for c in corners]
    zs = [c.z for c in corners]
    return Vector((min(xs), min(ys), min(zs))), Vector((max(xs), max(ys), max(zs)))


def scene_bounds():
    mins = Vector((1e9, 1e9, 1e9))
    maxs = Vector((-1e9, -1e9, -1e9))
    for obj in mesh_objects():
        mn, mx = world_bbox(obj)
        mins.x, mins.y, mins.z = min(mins.x, mn.x), min(mins.y, mn.y), min(mins.z, mn.z)
        maxs.x, maxs.y, maxs.z = max(maxs.x, mx.x), max(maxs.y, mx.y), max(maxs.z, mx.z)
    return mins, maxs


def enable_fracture() -> None:
    bpy.ops.preferences.addon_enable(module="object_fracture_cell")


def fracture_object(obj, limit: int, noise: float) -> list:
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    before = set(bpy.context.scene.objects)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bpy.ops.object.add_fracture_cell_objects(
        source_limit=limit,
        source_noise=noise,
        recursion=1,
        use_recenter=True,
        use_remove_original=True,
        use_data_match=True,
        use_island_split=True,
        margin=0.001,
    )
    created = [o for o in bpy.context.scene.objects if o not in before and o.type == "MESH"]
    return created if created else [obj] if obj.name in bpy.context.scene.objects else []


def char_images(faction: str) -> None:
    tint = {
        "vanguard": (0.74, 0.68, 0.60),
        "axiom": (0.68, 0.70, 0.74),
        "xenovir": (0.70, 0.60, 0.66),
    }[faction]
    for img in bpy.data.images:
        if img.size[0] == 0 or img.size[1] == 0:
            continue
        px = list(img.pixels)
        for i in range(0, len(px), 4):
            px[i] *= tint[0]
            px[i + 1] *= tint[1]
            px[i + 2] *= tint[2]
        img.pixels = px
        img.update()


def char_materials(faction: str) -> None:
    char_images(faction)
    tint = {
        "vanguard": (0.42, 0.36, 0.30, 1.0),
        "axiom": (0.28, 0.30, 0.34, 1.0),
        "xenovir": (0.34, 0.24, 0.32, 1.0),
    }[faction]
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if not bsdf:
            continue
        base = bsdf.inputs.get("Base Color")
        if base and not base.is_linked:
            c = base.default_value
            base.default_value = (c[0] * tint[0], c[1] * tint[1], c[2] * tint[2], 1.0)
        elif base and base.is_linked:
            link = base.links[0]
            from_socket = link.from_socket
            mat.node_tree.links.remove(link)
            mix = mat.node_tree.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 0.72
            mix.inputs["B"].default_value = tint
            mat.node_tree.links.new(from_socket, mix.inputs["A"])
            mat.node_tree.links.new(mix.outputs["Result"], base)
        rough = bsdf.inputs.get("Roughness")
        if rough and not rough.is_linked:
            rough.default_value = min(1.0, rough.default_value + 0.28)
        metal = bsdf.inputs.get("Metallic")
        if metal and not metal.is_linked:
            metal.default_value = max(0.0, metal.default_value * 0.55)
        emit = bsdf.inputs.get("Emission Strength") or bsdf.inputs.get("Emission")
        if emit and hasattr(emit, "default_value") and not emit.is_linked:
            try:
                if isinstance(emit.default_value, float):
                    emit.default_value *= 0.25
            except Exception:
                pass


def add_cube(name, loc, scale, rot, mat):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    if mat:
        obj.data.materials.append(mat)
    return obj


def add_cylinder(name, loc, radius, depth, rot, mat):
    bpy.ops.mesh.primitive_cylinder_add(radius=radius, depth=depth, location=loc, rotation=rot)
    obj = bpy.context.active_object
    obj.name = name
    if mat:
        obj.data.materials.append(mat)
    return obj


def make_mat(name, color, roughness=0.7, metallic=0.1, emit=None, emit_strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emit is not None:
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*emit, 1.0)
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = emit_strength
    return mat


def add_rubble(faction: str, mins: Vector, maxs: Vector, rng: random.Random) -> None:
    extent = max(maxs.x - mins.x, maxs.y - mins.y, 0.8)
    if faction == "vanguard":
        mat = make_mat("RuinRubble", (0.22, 0.20, 0.18), 0.82, 0.16)
        plate = make_mat("RuinPlate", (0.32, 0.33, 0.34), 0.55, 0.38)
        rebar = make_mat("RuinRebar", (0.22, 0.18, 0.14), 0.42, 0.7)
    elif faction == "axiom":
        mat = make_mat("RuinRubble", (0.10, 0.11, 0.13), 0.55, 0.35)
        plate = make_mat("RuinPlate", (0.62, 0.50, 0.24), 0.32, 0.82)
        rebar = make_mat("RuinRebar", (0.18, 0.20, 0.24), 0.4, 0.6)
    else:
        mat = make_mat("RuinRubble", (0.16, 0.10, 0.16), 0.7, 0.08)
        plate = make_mat("RuinPlate", (0.22, 0.12, 0.20), 0.55, 0.12)
        rebar = make_mat("RuinRebar", (0.18, 0.28, 0.26), 0.6, 0.05)

    count = 28 if faction != "xenovir" else 16
    for i in range(count):
        ang = rng.random() * math.tau
        rad = extent * (0.12 + rng.random() * 0.38)
        loc = (
            math.cos(ang) * rad,
            math.sin(ang) * rad,
            mins.z + 0.02 + rng.random() * 0.06,
        )
        scale = (
            extent * (0.04 + rng.random() * 0.08),
            extent * (0.03 + rng.random() * 0.07),
            extent * (0.015 + rng.random() * 0.04),
        )
        rot = (rng.random() * 0.7, rng.random() * 0.7, rng.random() * math.tau)
        add_cube(f"Rubble_{i}", loc, scale, rot, plate if i % 3 == 0 else mat)

    if faction != "xenovir":
        for i in range(7):
            ang = rng.random() * math.tau
            rad = extent * (0.12 + rng.random() * 0.28)
            loc = (math.cos(ang) * rad, math.sin(ang) * rad, mins.z + extent * 0.08)
            rot = (rng.random() * 1.2, rng.random() * 1.2, rng.random() * math.tau)
            add_cylinder(f"Rebar_{i}", loc, extent * 0.008, extent * (0.12 + rng.random() * 0.16), rot, rebar)


def add_xenovir_details(mins: Vector, maxs: Vector, rng: random.Random) -> None:
    extent = max(maxs.x - mins.x, maxs.y - mins.y, 0.8)
    chitin = make_mat("WitheredChitin", (0.18, 0.10, 0.16), 0.62, 0.1)
    slime = make_mat("RuinSlime", (0.18, 0.42, 0.38), 0.18, 0.05, emit=(0.12, 0.45, 0.40), emit_strength=0.35)
    for i in range(10):
        ang = rng.random() * math.tau
        rad = extent * (0.22 + rng.random() * 0.4)
        loc = (math.cos(ang) * rad, math.sin(ang) * rad, mins.z + 0.03)
        rot = (1.15 + rng.random() * 0.3, 0.0, ang)
        add_cylinder(f"WitheredTendril_{i}", loc, extent * 0.012, extent * (0.18 + rng.random() * 0.22), rot, chitin)
    bpy.ops.mesh.primitive_cylinder_add(radius=extent * 0.42, depth=0.02, location=(0.0, 0.0, mins.z + 0.012))
    pool = bpy.context.active_object
    pool.name = "SlimePool"
    pool.data.materials.append(slime)


def collapse_chunks(chunks, faction: str, mins: Vector, maxs: Vector, rng: random.Random) -> None:
    height = max(0.2, maxs.z - mins.z)
    keep_rear = faction == "vanguard"
    for obj in list(chunks):
        if obj.name not in bpy.context.scene.objects:
            continue
        mn, mx = world_bbox(obj)
        center = (mn + mx) * 0.5
        hz = (center.z - mins.z) / height
        top = (mx.z - mins.z) / height
        # Keep more of the rear/low mass; delete a share of high front chunks.
        delete_chance = 0.12 + hz * (0.62 if faction != "xenovir" else 0.22)
        if keep_rear and center.x < (mins.x + maxs.x) * 0.42 and hz > 0.28:
            delete_chance *= 0.28
        if faction == "axiom" and hz < 0.18:
            delete_chance *= 0.15
        if faction == "vanguard" and top > 0.48 and center.x > (mins.x + maxs.x) * 0.28:
            delete_chance = 0.9
        if faction == "axiom" and top > 0.38:
            delete_chance = max(delete_chance, 0.78)
        if faction == "xenovir" and top > 0.62:
            delete_chance = max(delete_chance, 0.45)
        if rng.random() < delete_chance and top > 0.22:
            bpy.data.objects.remove(obj, do_unlink=True)
            continue
        slump = 0.12 + hz * (0.34 if faction != "xenovir" else 0.2)
        obj.location.z -= slump * height * 0.42
        obj.location.x += (rng.random() - 0.5) * 0.08
        obj.location.y += (rng.random() - 0.5) * 0.08
        obj.rotation_euler.rotate(Euler((
            (rng.random() - 0.5) * (0.55 if hz > 0.4 else 0.18),
            (rng.random() - 0.5) * (0.55 if hz > 0.4 else 0.18),
            (rng.random() - 0.5) * 0.35,
        )))


def hide_xenovir_glow() -> None:
    for obj in list(mesh_objects()):
        name = obj.name.lower()
        if any(k in name for k in ("sac", "embryo", "spore", "orb", "glow", "membrane")):
            bpy.data.objects.remove(obj, do_unlink=True)


def join_by_material() -> None:
    groups: dict[str, list] = {}
    for obj in mesh_objects():
        key = obj.data.materials[0].name if obj.data.materials else "_none"
        groups.setdefault(key, []).append(obj)
    for objs in groups.values():
        if len(objs) < 2:
            continue
        bpy.ops.object.select_all(action="DESELECT")
        for obj in objs:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]
        bpy.ops.object.join()


def process_building(stem: str, faction: str) -> str:
    rng = random.Random(hash(stem) & 0xFFFFFFFF)
    clear_scene()
    enable_fracture()
    src = os.path.join(SRC_DIR, f"{stem}.glb")
    bpy.ops.import_scene.gltf(filepath=src)

    if faction == "xenovir":
        hide_xenovir_glow()

    mins, maxs = scene_bounds()
    chunks = []
    if faction == "xenovir":
        # Keep the readable polyp silhouette; the plate ruin is a slumped husk, not concrete rubble.
        for obj in mesh_objects():
            obj.location.z -= 0.04
            obj.rotation_euler.x += 0.18
            obj.scale.z *= 0.78
            chunks.append(obj)
    else:
        for obj in list(mesh_objects()):
            mn, mx = world_bbox(obj)
            size = (mx - mn).length
            limit = 24 if size < 0.6 else 56
            chunks.extend(fracture_object(obj, limit, 0.35))

    mins, maxs = scene_bounds()
    collapse_chunks(chunks, faction, mins, maxs, rng)
    char_materials(faction)
    mins, maxs = scene_bounds()
    add_rubble(faction, mins, maxs, rng)
    if faction == "xenovir":
        add_xenovir_details(mins, maxs, rng)

    # Ground the ruin, then join by material so each ruin stays a handful of draw calls.
    mins, maxs = scene_bounds()
    dz = -mins.z
    for obj in mesh_objects():
        obj.location.z += dz
    join_by_material()

    out_name = f"{stem}_ruin.glb"
    primary = os.path.join(MIRRORS[0], out_name)
    bpy.ops.export_scene.gltf(
        filepath=primary,
        export_format="GLB",
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
    )
    for mirror in MIRRORS[1:]:
        os.makedirs(mirror, exist_ok=True)
        shutil.copy2(primary, os.path.join(mirror, out_name))
    print(f"wrote {out_name}")
    return primary


def main() -> None:
    only = None
    if "--" in sys.argv:
        extra = sys.argv[sys.argv.index("--") + 1 :]
        if extra:
            only = extra[0]
    for stem, faction in BUILDINGS:
        if only and only not in stem:
            continue
        process_building(stem, faction)


if __name__ == "__main__":
    main()
