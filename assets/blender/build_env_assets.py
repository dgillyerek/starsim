"""Build & normalize Sector 09 hero environment GLBs:
  1. Normalize real CC0 Poly Haven 3D photogrammetry scans (coastal_cliff_01, coastal_cliff_02, boulder_01)
     -> env_cliff_wall_a.glb, env_cliff_wall_b.glb, env_boulder_cluster.glb
  2. Build high-detail hard-surface + photogrammetry-displaced hero assemblies:
     -> env_relay_core.glb (octagonal armored emitter cradle + 4 articulated hydraulic claws + rock-displaced obsidian monoliths)
     -> env_hangar_bunker.glb (beveled concrete bunker, steel roof ribs, HVAC vents, recessed blast door, amber sconces, cargo crates)
     -> env_radar_dish.glb (octagonal concrete plinth, bolted azimuth turret, elevation yoke, ribbed parabolic dish + back-truss + feed horn)

Usage:
  blender --background --python assets/blender/build_env_assets.py
"""

import json
import math
import os
import shutil
import tempfile

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PG_DIR = os.path.join(REPO_ROOT, "assets", "models", "env", "photogrammetry")
OUT_DIR = os.path.join(REPO_ROOT, "assets", "models", "env")
WEB_OUT_DIR = os.path.join(REPO_ROOT, "web-client", "public", "assets", "models", "env")
UE_OUT_DIR = os.path.join(REPO_ROOT, "unreal-client", "Content", "Models", "Env")
TEX_DIR = os.path.join(REPO_ROOT, "web-client", "public", "assets", "textures", "sector09")
RAW_TEX_DIR = os.path.join(REPO_ROOT, "assets", "textures", "raw_pbr")

for d in (OUT_DIR, WEB_OUT_DIR, UE_OUT_DIR):
    os.makedirs(d, exist_ok=True)


def copy_outputs(out_path: str, slug: str):
    for dst in (WEB_OUT_DIR, UE_OUT_DIR):
        shutil.copy2(out_path, os.path.join(dst, f"{slug}.glb"))
    print(f"  [OK] {slug}.glb -> {os.path.getsize(out_path) // 1024} KB")


def downscale_images(max_dim: int = 1024):
    with tempfile.TemporaryDirectory() as tmpdir:
        for idx, img in enumerate(bpy.data.images):
            if img.type != "IMAGE" or img.size[0] <= 0 or img.size[1] <= 0:
                continue
            w, h = img.size[0], img.size[1]
            if max(w, h) > max_dim:
                s = max_dim / float(max(w, h))
                img.scale(max(64, int(round(w * s))), max(64, int(round(h * s))))
            tmp_path = os.path.join(tmpdir, f"pg_tex_{idx}.jpg")
            img.filepath_raw = tmp_path
            img.file_format = "JPEG"
            img.save()
            img.filepath = tmp_path
            img.reload()
            img.pack()


def normalize_photogrammetry(slug: str, target_h: float, max_horiz: float, max_polys: int, flatten_base: float = 0.0):
    meta_path = os.path.join(PG_DIR, slug, "_meta.json")
    if not os.path.isfile(meta_path):
        print(f"  [SKIP] missing {meta_path}")
        return False
    with open(meta_path, "r", encoding="utf-8") as f:
        meta = json.load(f)
    gltf_file = meta["gltf_file"]
    if not os.path.isfile(gltf_file):
        print(f"  [SKIP] missing {gltf_file}")
        return False

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=gltf_file)

    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if not meshes:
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

    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.name = f"HeroEnv_{slug}"
    obj.data.name = f"HeroEnv_{slug}_Mesh"

    for mi, mat in enumerate(obj.data.materials):
        if mat:
            mat.name = f"HeroEnv_{slug}_Mat{mi}"
            if mat.use_nodes:
                bsdf = mat.node_tree.nodes.get("Principled BSDF")
                if bsdf:
                    bsdf.inputs["Roughness"].default_value = 0.88
                    bsdf.inputs["Metallic"].default_value = 0.04

    xs = [v.co.x for v in obj.data.vertices]
    ys = [v.co.y for v in obj.data.vertices]
    zs = [v.co.z for v in obj.data.vertices]
    dx = max(0.001, max(xs) - min(xs))
    dy = max(0.001, max(ys) - min(ys))
    dz = max(0.001, max(zs) - min(zs))
    scale = min(target_h / dz, max_horiz / max(dx, dy))
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    obj.data.transform(Matrix.Scale(scale, 4) @ Matrix.Translation((-cx, -cy, -min(zs))))

    if flatten_base > 0.0:
        for v in obj.data.vertices:
            if v.co.z < flatten_base:
                v.co.z = 0.0
    obj.data.update()

    polys = len(obj.data.polygons)
    if polys > max_polys:
        mod = obj.modifiers.new("DecimatePG", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = float(max_polys) / float(polys)
        bpy.ops.object.modifier_apply(modifier=mod.name)
        print(f"  Decimated {slug}: {polys} -> {len(obj.data.polygons)} polys")

    downscale_images(max_dim=1024)

    out_path = os.path.join(OUT_DIR, f"{slug}.glb")
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        export_image_format="JPEG",
        export_jpeg_quality=86,
        use_selection=True,
        export_yup=True,
        export_apply=True,
    )
    copy_outputs(out_path, slug)
    return True


def apply_box_uvs(bm, scale=0.35):
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        nx, ny, nz = abs(face.normal.x), abs(face.normal.y), abs(face.normal.z)
        for loop in face.loops:
            co = loop.vert.co
            if nz >= nx and nz >= ny:
                loop[uv_layer].uv = (co.x * scale, co.y * scale)
            elif nx >= ny:
                loop[uv_layer].uv = (co.y * scale, co.z * scale)
            else:
                loop[uv_layer].uv = (co.x * scale, co.z * scale)


def make_pbr_mat(name, tex_prefix, base_tint=(1, 1, 1), metallic=0.1, roughness=0.8, uv_scale=1.0, emission=None, em_strength=0.0):
    """Build Principled BSDF wired directly to Sector 09's harmonized 2K photogrammetry PNGs (not embedded bloat)."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_tint, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission is not None and em_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = em_strength
    return mat


def add_bevel_box(bm, size, loc=(0, 0, 0), rot=(0, 0, 0), bevel=0.04, segs=2, mat_idx=0):
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    bmesh.ops.scale(bm, vec=size, verts=verts)
    geom_edges = [e for e in bm.edges if all(v in verts for v in e.verts)]
    if bevel > 0.0:
        bw = min(bevel, min(size) * 0.25)
        if bw > 0.004:
            ret_b = bmesh.ops.bevel(bm, geom=geom_edges, offset=bw, segments=segs, affect="EDGES", clamp_overlap=True)
            verts = list({v for v in verts if v.is_valid} | {v for v in ret_b.get("verts", []) if v.is_valid})
    rot_m = Euler(rot, "XYZ").to_matrix().to_4x4()
    mat_t = Matrix.Translation(loc) @ rot_m
    bmesh.ops.transform(bm, matrix=mat_t, verts=verts)
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
    return verts


def add_cyl_part(bm, r1, r2, depth, segs, loc=(0, 0, 0), rot=(0, 0, 0), mat_idx=0, cap=True):
    ret = bmesh.ops.create_cone(bm, cap_ends=cap, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth)
    verts = ret["verts"]
    mat_t = Matrix.Translation(loc) @ Euler(rot, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=mat_t, verts=verts)
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
    return verts


def add_strut(bm, p0, p1, w, mat_idx=0):
    a, b = Vector(p0), Vector(p1)
    d = b - a
    L = d.length
    if L < 1e-4:
        return []
    mid = (a + b) * 0.5
    q = Vector((0, 0, 1)).rotation_difference(d.normalized())
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    bmesh.ops.scale(bm, vec=(w, w, L), verts=verts)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(mid) @ q.to_matrix().to_4x4(), verts=verts)
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            f.material_index = mat_idx
    return verts


def finish_mesh(name, bm, mats, uv_scale=0.35, smooth_angle_deg=0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_box_uvs(bm, uv_scale)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    if smooth_angle_deg > 0:
        mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
    return obj


def build_relay_core():
    """High-detail octagonal emitter cradle + 4 articulated hydraulic claws (with cyan veins)
    + 2 towering curved jagged obsidian monolith wings + 16 floating obsidian shards around an open plasma cavity.
    """
    bpy.ops.wm.read_factory_settings(use_empty=True)
    m_concrete = make_pbr_mat("StructConcrete", "struct_concrete", (0.20, 0.22, 0.25), 0.12, 0.80)
    m_steel = make_pbr_mat("StructSteel", "struct_steel", (0.11, 0.13, 0.16), 0.82, 0.42)
    m_trim = make_pbr_mat("StructTrim", "struct_steel", (0.24, 0.27, 0.32), 0.72, 0.36)
    m_obs = make_pbr_mat("RelayObsidian", "basalt_cliff", (0.042, 0.052, 0.072), 0.48, 0.22)
    m_cyan = make_pbr_mat("GlowCyan", None, (0.14, 0.92, 1.0), 0.1, 0.12, emission=(0.20, 0.94, 1.0), em_strength=5.2)

    bm = bmesh.new()
    # Multi-tiered octagonal armored pedestal (radius <= 4.08, fits cleanly inside sim obstacle 4.4)
    add_cyl_part(bm, 4.08, 3.74, 0.50, 8, (0, 0, 0.25), rot=(0, 0, math.pi / 8), mat_idx=0)
    add_cyl_part(bm, 3.60, 3.12, 0.52, 8, (0, 0, 0.74), rot=(0, 0, math.pi / 8), mat_idx=1)
    add_cyl_part(bm, 2.94, 2.74, 0.14, 16, (0, 0, 1.06), mat_idx=4)  # Glowing cyan emitter collar
    add_cyl_part(bm, 2.60, 2.18, 0.38, 8, (0, 0, 1.30), rot=(0, 0, math.pi / 8), mat_idx=1)
    add_cyl_part(bm, 1.72, 1.44, 0.32, 16, (0, 0, 1.56), mat_idx=2)
    # Recessed inner glowing plasma emitter dish at base of cavity
    add_cyl_part(bm, 1.34, 0.96, 0.12, 16, (0, 0, 1.72), mat_idx=4)

    # 8 angled heavy armored buttresses + 8 glowing vertical cyan vent grilles between them
    for k in range(8):
        ang = k * (math.pi / 4.0)
        ca, sa = math.cos(ang), math.sin(ang)
        add_bevel_box(bm, (0.98, 0.46, 0.98), (ca * 3.40, sa * 3.40, 0.54), rot=(0, 0.30, ang), bevel=0.05, mat_idx=2)
        add_bevel_box(bm, (0.38, 0.58, 0.36), (ca * 3.76, sa * 3.76, 0.22), rot=(0, 0, ang), bevel=0.03, mat_idx=1)
        # Cyan conduit tick along buttress spine
        add_bevel_box(bm, (0.52, 0.08, 0.08), (ca * 3.44, sa * 3.44, 0.92), rot=(0, 0.30, ang), bevel=0.01, mat_idx=4)
        # Vertical cyan vent grilles between buttresses (3 bars each)
        vang = ang + math.pi / 8.0
        vc, vs = math.cos(vang), math.sin(vang)
        for v_off in (-0.22, 0.0, 0.22):
            tx, ty = -vs * v_off, vc * v_off
            add_bevel_box(bm, (0.14, 0.09, 0.34), (vc * 3.68 + tx, vs * 3.68 + ty, 0.32), rot=(0, 0, vang), bevel=0.01, mat_idx=4)
            add_bevel_box(bm, (0.12, 0.08, 0.22), (vc * 3.16 + tx, vs * 3.16 + ty, 0.78), rot=(0, 0, vang), bevel=0.01, mat_idx=4)

    # 4 Articulated mechanical hydraulic containment claws with glowing cyan energy conduit veins
    for k in range(4):
        ang = math.pi * 0.25 + k * (math.pi * 0.5)
        ca, sa = math.cos(ang), math.sin(ang)
        p0 = (ca * 2.92, sa * 2.92, 0.94)
        p1 = (ca * 3.42, sa * 3.42, 2.52)
        p2 = (ca * 2.86, sa * 2.86, 4.45)
        p3 = (ca * 2.34, sa * 2.34, 5.45)
        add_strut(bm, p0, p1, 0.48, mat_idx=1)
        add_strut(bm, p1, p2, 0.40, mat_idx=2)
        add_strut(bm, p2, p3, 0.30, mat_idx=1)
        # Glowing cyan conduit veins running along the inner spine of each claw
        add_strut(bm, (ca * 2.66, sa * 2.66, 1.05), (ca * 3.16, sa * 3.16, 2.50), 0.08, mat_idx=4)
        add_strut(bm, (ca * 3.16, sa * 3.16, 2.50), (ca * 2.62, sa * 2.62, 4.40), 0.08, mat_idx=4)
        add_strut(bm, (ca * 2.62, sa * 2.62, 4.40), (ca * 2.16, sa * 2.16, 5.32), 0.07, mat_idx=4)
        # Hydraulic piston + pivot drums
        add_strut(bm, (ca * 2.40, sa * 2.40, 1.08), (ca * 3.06, sa * 3.06, 2.38), 0.14, mat_idx=2)
        for px, py, pz, r in [(*p1, 0.32), (*p2, 0.26)]:
            add_cyl_part(bm, r, r, 0.66, 10, (px, py, pz), rot=(math.pi * 0.5, 0, ang), mat_idx=2)
        # Claw bracket clamping inward + cyan arc node emitter
        add_bevel_box(bm, (0.42, 0.78, 0.58), (ca * 2.28, sa * 2.28, 5.32), rot=(0, 0.38, ang), bevel=0.04, mat_idx=2)
        add_bevel_box(bm, (0.16, 0.50, 0.18), (ca * 2.08, sa * 2.08, 5.38), rot=(0, 0.38, ang), bevel=0.02, mat_idx=4)

    def add_sculpted_obsidian_wing(side_sign: float, seed: int):
        """Build one towering curved jagged obsidian monolith wing flanking the open plasma cavity at z=4.6."""
        # Lower massive wing root + mid curved blade + upper fractured crown tip
        segs = [
            ((side_sign * 1.98, side_sign * 0.18, 3.15), (0.86, 1.24, 1.95), (0.04, -side_sign * 0.18, side_sign * 0.12), seed),
            ((side_sign * 2.24, side_sign * 0.08, 5.85), (0.94, 1.38, 2.35), (-0.04, side_sign * 0.16, side_sign * 0.16), seed + 19),
            ((side_sign * 1.56, -side_sign * 0.10, 8.20), (0.64, 0.96, 1.90), (0.06, side_sign * 0.34, side_sign * 0.08), seed + 41),
        ]
        for loc, sc, rot, s_val in segs:
            ret = bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
            verts = ret["verts"]
            for v in verts:
                z = v.co.z
                # Carve dramatic curved inner plasma cavity around world z=4.6 (open core center!)
                taper = max(0.20, 1.0 - 0.58 * max(0.0, z)) * (0.76 + 0.24 * max(0.0, z + 1.0))
                chisel = (
                    math.sin(v.co.x * 7.2 + s_val) * 0.26
                    + math.cos(v.co.y * 6.1 - s_val * 1.2) * 0.24
                    + math.sin(v.co.z * 9.0 + s_val * 0.8) * 0.20
                )
                v.co.x *= sc[0] * taper * (0.82 + abs(chisel))
                v.co.y *= sc[1] * taper * (0.82 + abs(chisel))
                v.co.z *= sc[2] * (1.0 + chisel * 0.16)
            bmesh.ops.transform(bm, matrix=Matrix.Translation(loc) @ Euler(rot, "XYZ").to_matrix().to_4x4(), verts=verts)
            for f in bm.faces:
                if all(v in verts for v in f.verts):
                    f.material_index = 3
        # Glowing cyan energy fracture veins tracing the inner cliff edge of each wing
        vein_pts = [
            (side_sign * 1.52, side_sign * 0.12, 2.2),
            (side_sign * 1.62, -side_sign * 0.10, 3.6),
            (side_sign * 1.68, side_sign * 0.16, 5.1),
            (side_sign * 1.52, -side_sign * 0.06, 6.6),
            (side_sign * 1.26, side_sign * 0.10, 8.1),
        ]
        for vi in range(len(vein_pts) - 1):
            add_strut(bm, vein_pts[vi], vein_pts[vi + 1], 0.09, mat_idx=4)

    # 2 towering curved jagged obsidian wings leaving a dramatic wide open glowing plasma cavity at center z=4.6
    add_sculpted_obsidian_wing(-1.0, 17)
    add_sculpted_obsidian_wing(1.0, 61)

    # 2 shorter back/front obsidian spine buttresses (leaving front-to-back & side sightlines open to plasma core)
    spine_defs = [
        ((0.0, 1.96, 3.15), (0.64, 0.56, 2.15), (-0.18, 0.0, 0.0), 83),
        ((0.0, -1.96, 3.05), (0.64, 0.56, 2.05), (0.18, 0.0, 0.0), 107),
    ]
    for loc, sc, rot, seed in spine_defs:
        ret = bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
        verts = ret["verts"]
        for v in verts:
            z = v.co.z
            taper = max(0.18, 1.0 - 0.65 * max(0.0, z)) * (0.76 + 0.24 * max(0.0, z + 1.0))
            chisel = math.sin(v.co.x * 7.0 + seed) * 0.24 + math.cos(v.co.z * 8.2 - seed) * 0.20
            v.co.x *= sc[0] * taper * (0.84 + abs(chisel))
            v.co.y *= sc[1] * taper * (0.84 + abs(chisel))
            v.co.z *= sc[2] * (1.0 + chisel * 0.14)
        bmesh.ops.transform(bm, matrix=Matrix.Translation(loc) @ Euler(rot, "XYZ").to_matrix().to_4x4(), verts=verts)
        for f in bm.faces:
            if all(v in verts for v in f.verts):
                f.material_index = 3

    # 16 clearly separated floating obsidian shards rising up to z = 10.5
    shard_defs = []
    for k in range(16):
        ang = (math.pi * 2.0 * k) / 16.0 + 0.15
        r = 1.95 + (k % 3) * 0.42 if k < 12 else 0.72 + (k % 2) * 0.58
        z_p = 2.8 + (k % 6) * 1.12 if k < 12 else 8.85 + (k - 12) * 0.55
        sx_m = 0.24 + (k % 3) * 0.08
        sy_m = 0.20 + ((k + 1) % 2) * 0.10
        sz_m = 0.58 + (k % 4) * 0.28
        shard_defs.append((
            (math.cos(ang) * r, math.sin(ang) * r, z_p),
            (sx_m, sy_m, sz_m),
            (0.28 * math.sin(ang), -0.28 * math.cos(ang), ang),
            151 + k * 29,
        ))
    for loc, sc, rot, seed in shard_defs:
        ret = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
        verts = ret["verts"]
        for v in verts:
            z = v.co.z
            taper = max(0.14, 1.0 - 0.70 * max(0.0, abs(z)))
            chisel = (
                math.sin(v.co.x * 7.8 + seed) * 0.28
                + math.cos(v.co.y * 6.9 - seed * 1.2) * 0.26
                + math.sin(v.co.z * 9.4 + seed * 0.6) * 0.22
            )
            v.co.x *= sc[0] * taper * (0.82 + abs(chisel))
            v.co.y *= sc[1] * taper * (0.82 + abs(chisel))
            v.co.z *= sc[2] * (1.0 + chisel * 0.18)
        bmesh.ops.transform(bm, matrix=Matrix.Translation(loc) @ Euler(rot, "XYZ").to_matrix().to_4x4(), verts=verts)
        for f in bm.faces:
            if all(v in verts for v in f.verts):
                f.material_index = 3

    obj = finish_mesh("HeroEnv_env_relay_core", bm, [m_concrete, m_steel, m_trim, m_obs, m_cyan], uv_scale=0.32)

    out_path = os.path.join(OUT_DIR, "env_relay_core.glb")
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
    )
    copy_outputs(out_path, "env_relay_core")


def build_hangar_bunker():
    """High-detail armored hangar bunker matching military_scifi_hangar_bunker_ref concept."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    m_concrete = make_pbr_mat("StructConcrete", "struct_concrete", (0.21, 0.22, 0.24), 0.10, 0.84)
    m_steel = make_pbr_mat("StructSteel", "struct_steel", (0.11, 0.13, 0.16), 0.82, 0.42)
    m_trim = make_pbr_mat("StructTrim", "struct_steel", (0.20, 0.23, 0.27), 0.72, 0.36)
    m_obs = make_pbr_mat("StructObsidian", "basalt_cliff", (0.04, 0.045, 0.06), 0.45, 0.32)
    m_amber = make_pbr_mat("GlowAmber", None, (1.0, 0.65, 0.24), 0.05, 0.2, emission=(1.0, 0.56, 0.16), em_strength=3.6)

    bm = bmesh.new()
    # Apron foundation slab (+X is front blast door face)
    add_bevel_box(bm, (5.8, 7.6, 0.24), (0.35, 0, 0.12), bevel=0.06, segs=2, mat_idx=0)
    # Main sloped bunker hull
    add_bevel_box(bm, (4.4, 6.2, 2.35), (-0.20, 0, 1.38), bevel=0.32, segs=2, mat_idx=0)
    # Upper recessed armored roof deck
    add_bevel_box(bm, (3.6, 4.9, 0.58), (-0.25, 0, 2.75), bevel=0.14, segs=2, mat_idx=1)

    # 4 Heavy external arched structural steel ribs spanning roof & flanks
    for ry in (-2.55, -0.85, 0.85, 2.55):
        add_bevel_box(bm, (4.72, 0.38, 2.52), (-0.20, ry, 1.48), bevel=0.06, mat_idx=2)
        add_bevel_box(bm, (3.95, 0.44, 0.72), (-0.25, ry, 2.86), bevel=0.05, mat_idx=1)
        # Flank angled buttress blocks
        for sx in (-1, 1):
            add_bevel_box(bm, (0.72, 0.52, 1.10), (-0.20 + sx * 2.25, ry, 0.72), rot=(0, -sx * 0.28, 0), bevel=0.05, mat_idx=2)

    # Roof HVAC dual-fan units & hatch panels
    for hy in (-1.65, 1.65):
        add_bevel_box(bm, (1.15, 1.05, 0.34), (-0.15, hy, 3.16), bevel=0.04, mat_idx=1)
        for ox in (-0.28, 0.28):
            add_cyl_part(bm, 0.22, 0.22, 0.14, 12, (-0.15 + ox, hy, 3.36), mat_idx=2)
            add_cyl_part(bm, 0.16, 0.16, 0.16, 10, (-0.15 + ox, hy, 3.37), mat_idx=3)

    # Recessed front armored blast bay door (+X face)
    add_bevel_box(bm, (0.58, 3.45, 1.98), (1.92, 0, 1.18), bevel=0.08, mat_idx=1)
    add_bevel_box(bm, (0.28, 2.95, 1.62), (1.98, 0, 1.06), bevel=0.04, mat_idx=3)
    # Double door seam + armored X-braces
    add_bevel_box(bm, (0.32, 0.10, 1.62), (2.02, 0.0, 1.06), bevel=0.01, mat_idx=2)
    for dy in (-0.72, 0.72):
        add_bevel_box(bm, (0.34, 1.12, 0.12), (2.03, dy, 1.48), bevel=0.02, mat_idx=2)
        add_bevel_box(bm, (0.34, 1.12, 0.12), (2.03, dy, 0.66), bevel=0.02, mat_idx=2)
    # Door lintel light strip + twin warm amber wall sconces
    add_bevel_box(bm, (0.20, 2.65, 0.12), (2.16, 0, 1.96), bevel=0.02, mat_idx=4)
    for sy in (-1.92, 1.92):
        add_bevel_box(bm, (0.24, 0.24, 0.42), (2.14, sy, 1.48), bevel=0.03, mat_idx=1)
        add_bevel_box(bm, (0.14, 0.14, 0.24), (2.25, sy, 1.48), bevel=0.02, mat_idx=4)

    # Riveted steel cargo crates nestled neatly along the sides
    for sy in (-1, 1):
        add_bevel_box(bm, (0.95, 0.68, 0.72), (0.65, sy * 3.35, 0.60), bevel=0.04, mat_idx=2)
        add_bevel_box(bm, (0.72, 0.62, 0.56), (-0.35, sy * 3.32, 0.52), bevel=0.03, mat_idx=1)

    obj = finish_mesh("HeroEnv_env_hangar_bunker", bm, [m_concrete, m_steel, m_trim, m_obs, m_amber], uv_scale=0.35)
    out_path = os.path.join(OUT_DIR, "env_hangar_bunker.glb")
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=out_path, export_format="GLB", use_selection=True, export_yup=True, export_apply=True)
    copy_outputs(out_path, "env_hangar_bunker")


def build_radar_dish():
    """High-detail orbital parabolic radar dish matching orbital_radar_dish_3_4_ref concept."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    m_concrete = make_pbr_mat("StructConcrete", "struct_concrete", (0.21, 0.22, 0.24), 0.10, 0.84)
    m_steel = make_pbr_mat("StructSteel", "struct_steel", (0.12, 0.14, 0.17), 0.82, 0.42)
    m_trim = make_pbr_mat("StructTrim", "struct_steel", (0.22, 0.25, 0.29), 0.72, 0.36)
    m_amber = make_pbr_mat("GlowAmber", None, (1.0, 0.65, 0.24), 0.05, 0.2, emission=(1.0, 0.56, 0.16), em_strength=3.6)

    bm = bmesh.new()
    # Heavy chamfered octagonal concrete plinth
    add_cyl_part(bm, 2.75, 2.40, 0.72, 8, (0, 0, 0.36), rot=(0, 0, math.pi / 8), mat_idx=0)
    # Bolted steel azimuth turret base with 8 gusset ribs
    add_cyl_part(bm, 1.55, 1.38, 1.35, 14, (0, 0, 1.36), mat_idx=1)
    add_cyl_part(bm, 1.66, 1.66, 0.16, 14, (0, 0, 0.80), mat_idx=2)
    for k in range(8):
        ang = k * (math.pi / 4.0)
        ca, sa = math.cos(ang), math.sin(ang)
        add_bevel_box(bm, (0.48, 0.18, 0.78), (ca * 1.56, sa * 1.56, 1.15), rot=(0, 0.28, ang), bevel=0.02, mat_idx=2)

    # Twin angled mechanical elevation yoke arms + central axle drum
    for sy in (-0.82, 0.82):
        add_strut(bm, (0, sy, 2.0), (-0.42, sy, 3.65), 0.42, mat_idx=2)
        add_cyl_part(bm, 0.36, 0.36, 0.52, 12, (-0.42, sy, 3.65), rot=(math.pi / 2, 0, 0), mat_idx=1)
    add_cyl_part(bm, 0.48, 0.48, 2.15, 12, (-0.42, 0, 3.65), rot=(math.pi / 2, 0, 0), mat_idx=1)

    # Stepped concave ribbed parabolic dish (tilted skyward)
    dish_origin = Vector((0.0, 0.0, 4.10))
    dish_rot = Euler((0.58, 0.22, -0.30), "XYZ").to_matrix()
    rings = [(0.12, 0.95, 0.02, 0.16), (0.92, 1.82, 0.24, 0.18), (1.78, 2.68, 0.62, 0.18), (2.64, 3.30, 1.08, 0.20)]
    for ri, (r_in, r_out, z_off, thk) in enumerate(rings):
        p = dish_origin + dish_rot @ Vector((0, 0, z_off))
        add_cyl_part(bm, r_in, r_out, thk, 24, p, rot=dish_rot.to_euler("XYZ"), mat_idx=2 if ri % 2 == 0 else 1)
    # 12 radial ribs on dish face + backing ring truss
    for k in range(12):
        ang = (k * math.pi * 2.0) / 12.0
        ca, sa = math.cos(ang), math.sin(ang)
        pa = dish_origin + dish_rot @ Vector((ca * 0.72, sa * 0.72, 0.18))
        pb = dish_origin + dish_rot @ Vector((ca * 3.22, sa * 3.22, 1.18))
        add_strut(bm, pa, pb, 0.075, mat_idx=1)
        if k % 2 == 0:
            pc = dish_origin + dish_rot @ Vector((ca * 1.45, sa * 1.45, -0.35))
            add_strut(bm, pc, pb, 0.065, mat_idx=2)

    # Tripod feed struts & cylindrical feed horn with warm amber beacon
    focal = dish_origin + dish_rot @ Vector((0, 0, 2.85))
    for k in range(3):
        ang = (k * math.pi * 2.0) / 3.0
        rim = dish_origin + dish_rot @ Vector((math.cos(ang) * 2.82, math.sin(ang) * 2.82, 0.96))
        add_strut(bm, rim, focal, 0.10, mat_idx=2)
    add_cyl_part(bm, 0.30, 0.16, 0.62, 12, focal, rot=dish_rot.to_euler("XYZ"), mat_idx=1)
    beacon_pos = dish_origin + dish_rot @ Vector((0, 0, 3.24))
    ret = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.14)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(beacon_pos), verts=ret["verts"])
    for f in bm.faces:
        if all(v in ret["verts"] for v in f.verts):
            f.material_index = 3

    obj = finish_mesh("HeroEnv_env_radar_dish", bm, [m_concrete, m_steel, m_trim, m_amber], uv_scale=0.35)
    out_path = os.path.join(OUT_DIR, "env_radar_dish.glb")
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=out_path, export_format="GLB", use_selection=True, export_yup=True, export_apply=True)
    copy_outputs(out_path, "env_radar_dish")


def main():
    print("=== Building Sector 09 Hero Environment Assets ===")
    normalize_photogrammetry("env_cliff_wall_a", target_h=9.0, max_horiz=12.5, max_polys=14000, flatten_base=0.12)
    normalize_photogrammetry("env_cliff_wall_b", target_h=7.2, max_horiz=13.5, max_polys=14000, flatten_base=0.10)
    normalize_photogrammetry("env_boulder_cluster", target_h=3.6, max_horiz=4.2, max_polys=6000, flatten_base=0.06)
    build_relay_core()
    build_hangar_bunker()
    build_radar_dish()
    print("=== Done Building Hero Environment Assets ===")


if __name__ == "__main__":
    main()
