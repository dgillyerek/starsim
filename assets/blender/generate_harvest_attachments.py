"""
Generate high-detail PBR GLB attachments for all 3 StarSim harvesters in Blender 5.2 LTS.
Reuses real textured ore/crystal geometry from resource_ferrite_alloy.glb and
resource_resonance_crystal.glb, plus beveled/ribbed/bolted industrial and organic meshes.

Exports to both:
  - assets/models/harvest/
  - web-client/public/assets/models/harvest/

Coordinate convention: Blender builds in (X, Y, Z_up); glTF exports with export_yup=True
so Blender (x, y, z) -> Three.js (x, z, -y).
Measured GLB bounds in Three.js Y-up:
  - vanguard_scavenger.glb: X in [-1.01, +1.01], Y_up in [0, 0.95], Z_depth in [-0.51, +0.52]
  - axiom_fabricator.glb:   X in [-0.69, +0.69], Y_up in [0, 0.85], Z_depth in [-0.60, +0.60]
  - xenovir_forager.glb:    X in [-0.80, +0.80], Y_up in [0, 0.85], Z_depth in [-0.50, +0.50]
"""
import math
import os
import random
import shutil
import bpy
import bmesh
from mathutils import Euler, Matrix, Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RES_DIR = os.path.join(ROOT, "web-client", "public", "assets", "models")
OUT_DIRS = [
    os.path.join(ROOT, "assets", "models", "harvest"),
    os.path.join(ROOT, "web-client", "public", "assets", "models", "harvest"),
]
for d in OUT_DIRS:
    os.makedirs(d, exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def export_glb(filename):
    primary = os.path.join(OUT_DIRS[0], filename)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(
        filepath=primary,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_materials="EXPORT",
    )
    for d in OUT_DIRS[1:]:
        shutil.copy2(primary, os.path.join(d, filename))
    print(f"[EXPORT] {filename} -> {os.path.getsize(primary)} bytes")


def make_mat(name, base_color, metallic=0.0, roughness=0.45, emission=None, emission_strength=0.0, alpha=1.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
    if emission is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def link_obj(name, bm, loc=(0, 0, 0), rot=(0, 0, 0), mat=None, smooth=False, parent=None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = Euler(rot, "XYZ")
    if mat:
        obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    if parent:
        obj.parent = parent
    return obj


def box_bm(size, bevel=0.0, segments=2):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segments, affect="EDGES", clamp_overlap=True)
    return bm


def cyl_bm(r1, r2, depth, segs=18):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth)
    return bm


def torus_bm(major_r, minor_r, major_segs=24, minor_segs=10):
    bm = bmesh.new()
    for i in range(major_segs):
        theta = (i / major_segs) * math.tau
        ct, st = math.cos(theta), math.sin(theta)
        for j in range(minor_segs):
            phi = (j / minor_segs) * math.tau
            cp, sp = math.cos(phi), math.sin(phi)
            x = (major_r + minor_r * cp) * ct
            y = (major_r + minor_r * cp) * st
            z = minor_r * sp
            bm.verts.new((x, y, z))
    bm.verts.ensure_lookup_table()
    for i in range(major_segs):
        ni = (i + 1) % major_segs
        for j in range(minor_segs):
            nj = (j + 1) % minor_segs
            v0 = bm.verts[i * minor_segs + j]
            v1 = bm.verts[ni * minor_segs + j]
            v2 = bm.verts[ni * minor_segs + nj]
            v3 = bm.verts[i * minor_segs + nj]
            bm.faces.new((v0, v1, v2, v3))
    return bm


def sphere_bm(r, segs=18, rings=12):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=r)
    return bm


def make_strut_bm(p0, p1, radius, segs=8):
    v0 = Vector(p0)
    v1 = Vector(p1)
    diff = v1 - v0
    length = diff.length
    bm = bmesh.new()
    if length < 1e-4:
        return bm
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius, depth=length)
    mid = (v0 + v1) * 0.5
    quat = Vector((0, 0, 1)).rotation_difference(diff.normalized())
    mat = Matrix.Translation(mid) @ quat.to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=mat, verts=bm.verts)
    return bm


def extract_upper_resource_mesh(glb_path, z_keep_frac=0.50, target_name="ExtractedMesh"):
    """Import a normalized resource GLB and keep only upper faces (e.g. ore peak or floating spire)."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=glb_path)
    added = [o for o in bpy.data.objects if o not in before]
    mesh_objs = [o for o in added if o.type == "MESH"]
    if not mesh_objs:
        raise RuntimeError(f"No mesh found in {glb_path}")

    # Pick largest mesh by vertex count
    src = max(mesh_objs, key=lambda o: len(o.data.vertices))
    bpy.ops.object.select_all(action="DESELECT")
    src.select_set(True)
    bpy.context.view_layer.objects.active = src
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Remove non-selected imported empties/other meshes
    for o in added:
        if o != src:
            bpy.data.objects.remove(o, do_unlink=True)

    zs = [v.co.z for v in src.data.vertices]
    zmin, zmax = min(zs), max(zs)
    thresh = zmin + (zmax - zmin) * z_keep_frac

    bm = bmesh.new()
    bm.from_mesh(src.data)
    del_verts = [v for v in bm.verts if v.co.z < thresh]
    bmesh.ops.delete(bm, geom=del_verts, context="VERTS")
    if len(bm.verts) == 0:
        bm.free()
        raise RuntimeError(f"Threshold removed all verts from {glb_path}")

    # Center horizontally and place base at z=0
    cx = sum(v.co.x for v in bm.verts) / len(bm.verts)
    cy = sum(v.co.y for v in bm.verts) / len(bm.verts)
    cz = min(v.co.z for v in bm.verts)
    bmesh.ops.translate(bm, vec=(-cx, -cy, -cz), verts=bm.verts)
    bm.to_mesh(src.data)
    bm.free()
    src.name = target_name
    return src


def build_vanguard_cargo_ferrite():
    clear_scene()
    ferrite_glb = os.path.join(RES_DIR, "resource_ferrite_alloy.glb")
    src = extract_upper_resource_mesh(ferrite_glb, z_keep_frac=0.48, target_name="FerriteSource")
    # Compute bounding extent so chunks fit tightly inside dump bed X in [-0.82, -0.34], Y_up in [0.68, 0.88]
    xs = [v.co.x for v in src.data.vertices]
    ys = [v.co.y for v in src.data.vertices]
    zs = [v.co.z for v in src.data.vertices]
    span = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs), 1e-4)
    norm_s = 1.0 / span

    # Note: Blender (x, y, z_up) -> Three.js (x, z_up, -y)
    # Dump bed center: x=-0.58, y_bl=0, z_up=0.72..0.88
    placements = [
        ("OreChunk_0", (-0.43,  0.11, 0.66), (0.2,  0.4,  0.5), 0.34),
        ("OreChunk_1", (-0.61, -0.05, 0.68), (-0.1, 0.3,  1.8), 0.42),
        ("OreChunk_2", (-0.76,  0.09, 0.65), (0.3, -0.2,  2.7), 0.33),
        ("OreChunk_3", (-0.49, -0.14, 0.67), (-0.2, -0.3, 4.1), 0.32),
        ("OreChunk_4", (-0.70, -0.12, 0.66), (0.15, 0.25, 5.2), 0.35),
    ]
    for name, loc, rot, scale in placements:
        dup = src.copy()
        dup.data = src.data.copy()
        dup.name = name
        dup.location = loc
        dup.rotation_euler = Euler(rot, "XYZ")
        dup.scale = (norm_s * scale, norm_s * scale, norm_s * scale)
        bpy.context.collection.objects.link(dup)

    bpy.data.objects.remove(src, do_unlink=True)
    export_glb("vanguard_cargo_ferrite.glb")


def build_vanguard_rig_plasma():
    clear_scene()
    m_frost = make_mat("FrostedSteel", (0.56, 0.66, 0.74), metallic=0.68, roughness=0.42)
    m_gunmetal = make_mat("Gunmetal", (0.14, 0.17, 0.20), metallic=0.80, roughness=0.38)
    m_brass = make_mat("BrassValve", (0.76, 0.56, 0.24), metallic=0.88, roughness=0.28)
    m_rubber = make_mat("CorrugatedHose", (0.09, 0.10, 0.12), metallic=0.12, roughness=0.72)
    m_gauge = make_mat("GaugeFace", (0.88, 0.90, 0.86), metallic=0.0, roughness=0.35)
    m_glass_frame = make_mat("SightFrame", (0.07, 0.09, 0.12), metallic=0.82, roughness=0.30)
    m_fluid = make_mat("PlasmaFluidMat", (0.18, 0.88, 1.0), metallic=0.0, roughness=0.15, emission=(0.18, 0.88, 1.0), emission_strength=3.6)
    m_bell_lip = make_mat("BellGlowLip", (0.16, 0.85, 1.0), metallic=0.0, roughness=0.2, emission=(0.16, 0.85, 1.0), emission_strength=2.8)

    tank_root = bpy.data.objects.new("PlasmaTank", None)
    bpy.context.collection.objects.link(tank_root)

    # Horizontal pressure vessel centered in dump bed at x=-0.60, y=0, z_up=0.79
    tx, ty, tz = -0.60, 0.0, 0.79
    tr, tlen = 0.19, 0.46
    link_obj("TankBody", cyl_bm(tr, tr, tlen, segs=24), (tx, ty, tz), (0, math.pi / 2, 0), mat=m_frost, smooth=True, parent=tank_root)
    for sx in (-1, 1):
        cap = sphere_bm(tr, segs=24, rings=12)
        bmesh.ops.scale(cap, vec=(0.55, 1.0, 1.0), verts=cap.verts)
        link_obj(f"TankCap_{sx}", cap, (tx + sx * tlen * 0.5, ty, tz), mat=m_frost, smooth=True, parent=tank_root)

    # Twin bolted gunmetal mounting straps + saddle brackets
    for sx in (-0.16, 0.16):
        strap = torus_bm(tr + 0.012, 0.016, 24, 8)
        link_obj(f"TankStrap_{sx}", strap, (tx + sx, ty, tz), (0, math.pi / 2, 0), mat=m_gunmetal, smooth=True, parent=tank_root)
        link_obj(f"TankBoltL_{sx}", cyl_bm(0.014, 0.014, 0.03, 6), (tx + sx, tr + 0.02, tz - 0.08), (math.pi / 2, 0, 0), mat=m_brass, parent=tank_root)
        link_obj(f"TankBoltR_{sx}", cyl_bm(0.014, 0.014, 0.03, 6), (tx + sx, -(tr + 0.02), tz - 0.08), (math.pi / 2, 0, 0), mat=m_brass, parent=tank_root)

    # Top brass valve manifold & analog pressure gauge
    link_obj("ValveStem", cyl_bm(0.032, 0.032, 0.09, 10), (tx + 0.08, 0.0, tz + tr + 0.03), mat=m_brass, smooth=True, parent=tank_root)
    link_obj("ValveWheel", torus_bm(0.048, 0.010, 14, 8), (tx + 0.08, 0.0, tz + tr + 0.08), mat=m_gunmetal, smooth=True, parent=tank_root)
    link_obj("GaugeStem", cyl_bm(0.016, 0.016, 0.07, 8), (tx - 0.08, 0.0, tz + tr + 0.02), mat=m_brass, smooth=True, parent=tank_root)
    link_obj("GaugeBezel", cyl_bm(0.046, 0.046, 0.028, 16), (tx - 0.08, 0.0, tz + tr + 0.07), (math.pi / 2, 0, 0), mat=m_brass, smooth=True, parent=tank_root)
    link_obj("GaugeFace", cyl_bm(0.038, 0.038, 0.032, 16), (tx - 0.08, 0.0, tz + tr + 0.07), (math.pi / 2, 0, 0), mat=m_gauge, smooth=True, parent=tank_root)

    # Armored beveled sight-glass frames on both flanks
    for sy in (-1, 1):
        fy = sy * (tr + 0.008)
        link_obj(f"SightBack_{sy}", box_bm((0.28, 0.022, 0.16), bevel=0.005), (tx, fy, tz), mat=m_glass_frame, parent=tank_root)
        for rx in (-0.09, 0.0, 0.09):
            link_obj(f"SightRib_{sy}_{rx}", box_bm((0.016, 0.034, 0.175), bevel=0.004), (tx + rx, fy + sy * 0.008, tz), mat=m_gunmetal, parent=tank_root)
        link_obj(f"SightTop_{sy}", box_bm((0.30, 0.034, 0.020), bevel=0.004), (tx, fy + sy * 0.006, tz + 0.088), mat=m_gunmetal, parent=tank_root)
        link_obj(f"SightBot_{sy}", box_bm((0.30, 0.034, 0.020), bevel=0.004), (tx, fy + sy * 0.006, tz - 0.088), mat=m_gunmetal, parent=tank_root)

    # Separate PlasmaFluid bar that scales vertically (0->1) inside sight-glass recess without z-fighting
    fluid_bm = box_bm((0.255, (tr + 0.021) * 2.0, 0.142), bevel=0.006)
    link_obj("PlasmaFluid", fluid_bm, (tx, 0.0, tz), mat=m_fluid, parent=tank_root)

    # Front brass discharge collar
    link_obj("TankCollar", cyl_bm(0.056, 0.056, 0.08, 14), (-0.28, 0.0, 0.86), (0, math.pi / 2, 0), mat=m_brass, smooth=True, parent=tank_root)

    # Smooth curved corrugated rubber siphon hose over cab roll-cage down to CaptureBell
    ctrl = [
        Vector((-0.26, 0.0, 0.86)),
        Vector((-0.02, 0.0, 1.04)),
        Vector((0.34, 0.0, 1.02)),
        Vector((0.68, 0.0, 0.84)),
        Vector((0.92, 0.0, 0.58)),
        Vector((1.05, 0.0, 0.34)),
    ]

    def eval_bezier(t):
        # Quintic Bernstein interpolation through 6 control points
        n = len(ctrl) - 1
        p = Vector((0, 0, 0))
        for k, cp in enumerate(ctrl):
            coeff = math.comb(n, k) * ((1 - t) ** (n - k)) * (t ** k)
            p += cp * coeff
        return p

    samples = 28
    pts = [eval_bezier(k / samples) for k in range(samples + 1)]
    for k in range(samples):
        p0, p1 = pts[k], pts[k + 1]
        link_obj(f"HoseSeg_{k}", make_strut_bm(p0, p1, 0.036, 10), mat=m_rubber, smooth=True, parent=tank_root)
        # Corrugated rib ring on every segment
        mid = (p0 + p1) * 0.5
        tan = (p1 - p0).normalized()
        quat = Vector((0, 0, 1)).rotation_difference(tan)
        rib = torus_bm(0.039, 0.009, 12, 6)
        bmesh.ops.transform(rib, matrix=Matrix.Translation(mid) @ quat.to_matrix().to_4x4(), verts=rib.verts)
        rib_mat = m_frost if k in (6, 14, 22) else m_rubber
        link_obj(f"HoseRib_{k}", rib, mat=rib_mat, smooth=True, parent=tank_root)

    # Bolted steel CaptureBell shroud at front boom tip (x=+1.06, z_up=0.22)
    bell_root = bpy.data.objects.new("CaptureBell", None)
    bpy.context.collection.objects.link(bell_root)
    bx, by, bz = 1.06, 0.0, 0.22
    link_obj("BellCollar", cyl_bm(0.09, 0.09, 0.09, 16), (bx, by, bz + 0.14), mat=m_gunmetal, smooth=True, parent=bell_root)
    link_obj("BellBody", cyl_bm(0.24, 0.11, 0.20, 20), (bx, by, bz), mat=m_gunmetal, smooth=True, parent=bell_root)
    link_obj("BellFlange", cyl_bm(0.275, 0.275, 0.036, 20), (bx, by, bz - 0.095), mat=m_frost, smooth=True, parent=bell_root)
    link_obj("BellGasket", torus_bm(0.255, 0.026, 20, 8), (bx, by, bz - 0.12), mat=m_rubber, smooth=True, parent=bell_root)
    link_obj("BellGlowRing", torus_bm(0.205, 0.018, 20, 8), (bx, by, bz - 0.125), mat=m_bell_lip, smooth=True, parent=bell_root)

    for k in range(8):
        ang = (k / 8) * math.tau
        ca, sa = math.cos(ang), math.sin(ang)
        p0 = (bx + ca * 0.105, by + sa * 0.105, bz + 0.09)
        p1 = (bx + ca * 0.245, by + sa * 0.245, bz - 0.085)
        link_obj(f"BellRib_{k}", make_strut_bm(p0, p1, 0.016, 6), mat=m_frost, parent=bell_root)
    for k in range(12):
        ang = (k / 12) * math.tau
        link_obj(
            f"BellBolt_{k}",
            cyl_bm(0.013, 0.013, 0.03, 6),
            (bx + math.cos(ang) * 0.25, by + math.sin(ang) * 0.25, bz - 0.072),
            mat=m_brass,
            parent=bell_root,
        )

    export_glb("vanguard_rig_plasma.glb")


def build_vanguard_rig_resonance():
    clear_scene()
    m_copper = make_mat("OxidizedCopper", (0.72, 0.42, 0.22), metallic=0.86, roughness=0.34)
    m_gunmetal = make_mat("Gunmetal", (0.15, 0.18, 0.22), metallic=0.80, roughness=0.38)
    m_cutter = make_mat("CutterTip", (0.25, 0.92, 1.0), metallic=0.0, roughness=0.1, emission=(0.25, 0.92, 1.0), emission_strength=4.0)

    cage_root = bpy.data.objects.new("FaradayCage", None)
    bpy.context.collection.objects.link(cage_root)

    # Real copper-mesh Faraday cage seated on dump bed walls: x in [-0.88, -0.32], y in [-0.28, +0.28], z_up in [0.72, 1.12]
    x0, x1 = -0.88, -0.32
    y0, y1 = -0.28, 0.28
    z0, z1 = 0.72, 1.12
    post_r = 0.022
    bar_r = 0.0085

    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for ci, (cx, cy) in enumerate(corners):
        link_obj(f"Post_{ci}", make_strut_bm((cx, cy, z0), (cx, cy, z1), post_r, 8), mat=m_gunmetal, parent=cage_root)
        for cz in (z0, z1):
            link_obj(f"Gusset_{ci}_{cz:.2f}", box_bm((0.06, 0.06, 0.04), bevel=0.006), (cx, cy, cz), mat=m_copper, parent=cage_root)

    # Perimeter rails
    for cz in (z0, z1):
        for ci in range(4):
            ax, ay = corners[ci]
            bx, by = corners[(ci + 1) % 4]
            link_obj(f"Rail_{cz:.2f}_{ci}", make_strut_bm((ax, ay, cz), (bx, by, cz), 0.017, 8), mat=m_copper, parent=cage_root)

    # Horizontal and vertical copper mesh bars (real geometry, zero wireframe triangles!)
    for fz in (0.25, 0.50, 0.75):
        z = z0 + (z1 - z0) * fz
        for ci in range(4):
            ax, ay = corners[ci]
            bx, by = corners[(ci + 1) % 4]
            link_obj(f"HBar_{fz:.2f}_{ci}", make_strut_bm((ax, ay, z), (bx, by, z), bar_r, 6), mat=m_copper, parent=cage_root)

    for fx in (0.2, 0.4, 0.6, 0.8):
        x = x0 + (x1 - x0) * fx
        for sy in (y0, y1):
            link_obj(f"VX_{fx:.1f}_{sy:.2f}", make_strut_bm((x, sy, z0), (x, sy, z1), bar_r, 6), mat=m_copper, parent=cage_root)
        # Top mesh
        link_obj(f"TX_{fx:.1f}", make_strut_bm((x, y0, z1), (x, y1, z1), bar_r, 6), mat=m_copper, parent=cage_root)

    for fy in (0.25, 0.5, 0.75):
        y = y0 + (y1 - y0) * fy
        for sx in (x0, x1):
            link_obj(f"VY_{fy:.2f}_{sx:.2f}", make_strut_bm((sx, y, z0), (sx, y, z1), bar_r, 6), mat=m_copper, parent=cage_root)
        # Top mesh
        link_obj(f"TY_{fy:.2f}", make_strut_bm((x0, y, z1), (x1, y, z1), bar_r, 6), mat=m_copper, parent=cage_root)

    # Extract real translucent vivid-magenta crystal spire from resource_resonance_crystal.glb
    res_glb = os.path.join(RES_DIR, "resource_resonance_crystal.glb")
    src = extract_upper_resource_mesh(res_glb, z_keep_frac=0.52, target_name="CrystalSrc")
    zs = [v.co.z for v in src.data.vertices]
    span = max(max(zs) - min(zs), 1e-4)
    norm_s = 1.0 / span

    shard_specs = [
        ("Shard_0", (-0.46,  0.07, 0.75), (0.08, -0.05, 0.3), 0.32),
        ("Shard_1", (-0.70, -0.06, 0.75), (-0.06, 0.08, 1.9), 0.30),
        ("Shard_2", (-0.58,  0.01, 0.76), (0.02, 0.03, 3.6),  0.34),
    ]
    for name, loc, rot, scale in shard_specs:
        dup = src.copy()
        dup.data = src.data.copy()
        dup.name = name
        dup.location = loc
        dup.rotation_euler = Euler(rot, "XYZ")
        dup.scale = (norm_s * scale, norm_s * scale, norm_s * scale)
        dup.parent = cage_root
        bpy.context.collection.objects.link(dup)
    bpy.data.objects.remove(src, do_unlink=True)

    # Front boom copper-coil Faraday grappling pincer at (x=+1.04, z_up=0.44)
    grapple_root = bpy.data.objects.new("FaradayGrapple", None)
    bpy.context.collection.objects.link(grapple_root)
    gx, gy, gz = 1.02, 0.0, 0.44
    link_obj("GrappleCore", cyl_bm(0.065, 0.065, 0.28, 14), (gx, gy, gz), (0, math.pi / 2, 0), mat=m_gunmetal, smooth=True, parent=grapple_root)
    for k in range(6):
        cx = gx - 0.10 + k * 0.04
        coil = torus_bm(0.080, 0.014, 16, 8)
        link_obj(f"CopperCoil_{k}", coil, (cx, gy, gz), (0, math.pi / 2, 0), mat=m_copper, smooth=True, parent=grapple_root)
    for sy in (-1, 1):
        p0 = (gx + 0.12, gy + sy * 0.07, gz)
        p1 = (gx + 0.26, gy + sy * 0.14, gz)
        p2 = (gx + 0.36, gy + sy * 0.05, gz)
        link_obj(f"ClawA_{sy}", make_strut_bm(p0, p1, 0.018, 6), mat=m_gunmetal, parent=grapple_root)
        link_obj(f"ClawB_{sy}", make_strut_bm(p1, p2, 0.014, 6), mat=m_copper, parent=grapple_root)
    link_obj("CutterTip", sphere_bm(0.032, 10, 8), (gx + 0.36, gy, gz), mat=m_cutter, smooth=True, parent=grapple_root)

    export_glb("vanguard_rig_resonance.glb")


def build_axiom_rig_harvest():
    clear_scene()
    m_gold = make_mat("BrushedGold", (0.86, 0.68, 0.30), metallic=0.92, roughness=0.22)
    m_obsidian = make_mat("MatteObsidian", (0.06, 0.07, 0.09), metallic=0.55, roughness=0.32)
    m_cyan = make_mat("AxiomCyan", (0.18, 0.90, 1.0), metallic=0.0, roughness=0.1, emission=(0.18, 0.90, 1.0), emission_strength=3.6)
    m_ingot = make_mat("GoldIngot", (0.94, 0.68, 0.24), metallic=0.94, roughness=0.18, emission=(0.55, 0.34, 0.06), emission_strength=0.6)

    # 1. FerriteHalo (at z_up=0.88): thin brushed-gold ring studded with 8 faceted micro-ingots
    halo_root = bpy.data.objects.new("FerriteHalo", None)
    halo_root.location = (0, 0, 0.88)
    bpy.context.collection.objects.link(halo_root)
    link_obj("HaloRing", torus_bm(0.42, 0.014, 32, 8), mat=m_gold, smooth=True, parent=halo_root)
    for k in range(8):
        ang = (k / 8) * math.tau
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=0, radius=0.048)
        bmesh.ops.scale(bm, vec=(1.0, 0.8, 1.25), verts=bm.verts)
        link_obj(
            f"GoldIngot_{k}",
            bm,
            (math.cos(ang) * 0.42, math.sin(ang) * 0.42, math.sin(k * 1.6) * 0.03),
            (k * 0.4, k * 0.7, ang),
            mat=m_ingot,
            parent=halo_root,
        )

    # 2. PlasmaRings (z_up = 0.04, -0.34, -0.72): beveled obsidian/gold rings with glowing cyan inner channel
    pr_root = bpy.data.objects.new("PlasmaRings", None)
    bpy.context.collection.objects.link(pr_root)
    for k in range(3):
        r = 0.24 + k * 0.14
        z = 0.04 - k * 0.38
        link_obj(f"IndOuter_{k}", torus_bm(r + 0.018, 0.018, 32, 8), (0, 0, z), mat=m_obsidian, smooth=True, parent=pr_root)
        link_obj(f"IndTrim_{k}", torus_bm(r + 0.026, 0.008, 32, 6), (0, 0, z + 0.012), mat=m_gold, smooth=True, parent=pr_root)
        link_obj(f"IndCyan_{k}", torus_bm(r - 0.006, 0.013, 32, 8), (0, 0, z), mat=m_cyan, smooth=True, parent=pr_root)

    # 3. ResonanceCradle (at x=+0.92, z_up=0.46): beveled gold diamond struts cradling real magenta crystal
    rc_root = bpy.data.objects.new("ResonanceCradle", None)
    rc_root.location = (0.92, 0, 0.46)
    bpy.context.collection.objects.link(rc_root)
    top = Vector((0, 0, 0.28))
    bot = Vector((0, 0, -0.28))
    eq = [Vector((0.20, 0, 0)), Vector((0, 0.20, 0)), Vector((-0.20, 0, 0)), Vector((0, -0.20, 0))]
    for i in range(4):
        link_obj(f"CradleTop_{i}", make_strut_bm(top, eq[i], 0.009, 6), mat=m_gold, parent=rc_root)
        link_obj(f"CradleBot_{i}", make_strut_bm(bot, eq[i], 0.009, 6), mat=m_gold, parent=rc_root)
        link_obj(f"CradleEq_{i}", make_strut_bm(eq[i], eq[(i + 1) % 4], 0.008, 6), mat=m_gold, parent=rc_root)

    res_glb = os.path.join(RES_DIR, "resource_resonance_crystal.glb")
    src = extract_upper_resource_mesh(res_glb, z_keep_frac=0.55, target_name="AxiomCrystal")
    zs = [v.co.z for v in src.data.vertices]
    span = max(max(zs) - min(zs), 1e-4)
    sc = 0.34 / span
    src.scale = (sc, sc, sc)
    src.location = (0, 0, -0.17)
    src.parent = rc_root

    export_glb("axiom_rig_harvest.glb")


def build_xenovir_rig_harvest():
    clear_scene()
    m_chitin = make_mat("VioletChitin", (0.14, 0.10, 0.20), metallic=0.35, roughness=0.28)
    m_sac = make_mat("AbdomenSacMat", (0.14, 0.56, 0.52), metallic=0.0, roughness=0.18, emission=(0.12, 0.52, 0.48), emission_strength=0.9, alpha=0.88)
    m_gill = make_mat("GillMembrane", (0.18, 0.90, 1.0), metallic=0.0, roughness=0.2, emission=(0.18, 0.90, 1.0), emission_strength=2.8)

    # 1. AbdomenSacs wrapped cleanly around rear abdomen (-0.56, 0, 0.52)
    sac_root = bpy.data.objects.new("AbdomenSacs", None)
    sac_root.location = (-0.56, 0, 0.52)
    bpy.context.collection.objects.link(sac_root)

    rng = random.Random(42)
    lobe_defs = [
        ( 0.08,  0.00,  0.06, 0.19),
        (-0.08,  0.00,  0.04, 0.21),
        (-0.20,  0.00,  0.00, 0.16),
        ( 0.04,  0.19,  0.00, 0.16),
        ( 0.04, -0.19,  0.00, 0.16),
        (-0.10,  0.18, -0.02, 0.15),
        (-0.10, -0.18, -0.02, 0.15),
        (-0.02,  0.00, -0.08, 0.18),
    ]
    # Build single merged AbdomenMembrane mesh for easy per-unit material cloning in Three.js
    mem_bm = bmesh.new()
    for lx, ly, lz, lr in lobe_defs:
        s = sphere_bm(lr, segs=16, rings=10)
        for v in s.verts:
            v.co.x *= 1.18
            v.co.y *= 0.96
            v.co.z *= 0.90
            v.co += Vector((lx, ly, lz)) + Vector((rng.uniform(-0.008, 0.008), rng.uniform(-0.008, 0.008), rng.uniform(-0.008, 0.008)))
        tmp = bpy.data.meshes.new("_tmp_lobe")
        s.to_mesh(tmp)
        s.free()
        mem_bm.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)
    link_obj("AbdomenMembrane", mem_bm, mat=m_sac, smooth=True, parent=sac_root)

    # Dark violet-obsidian curved chitin rib-straps arching over the glowing blisters
    rib_bm = bmesh.new()
    for rx, rr in ((0.11, 0.25), (-0.02, 0.27), (-0.14, 0.24)):
        t = torus_bm(rr, 0.022, 22, 8)
        bmesh.ops.rotate(t, cent=(0, 0, 0), matrix=Euler((0, math.pi / 2, 0)).to_matrix(), verts=t.verts)
        bmesh.ops.scale(t, vec=(1.0, 1.02, 0.92), verts=t.verts)
        bmesh.ops.translate(t, vec=(rx, 0, 0.0), verts=t.verts)
        tmp = bpy.data.meshes.new("_tmp_rib")
        t.to_mesh(tmp)
        t.free()
        rib_bm.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)
    # Dorsal spine keel along top of sacs
    keel = make_strut_bm((0.18, 0, 0.23), (-0.28, 0, 0.14), 0.026, 8)
    tmp = bpy.data.meshes.new("_tmp_keel")
    keel.to_mesh(tmp)
    keel.free()
    rib_bm.from_mesh(tmp)
    bpy.data.meshes.remove(tmp)
    link_obj("AbdomenChitinRibs", rib_bm, mat=m_chitin, smooth=True, parent=sac_root)

    # 2. GillVents: 5 curved organic rib-slits on each thoracic flank with glowing cyan membranes inside
    gill_root = bpy.data.objects.new("GillVents", None)
    bpy.context.collection.objects.link(gill_root)
    for sy in (-1, 1):
        for k in range(5):
            gx = 0.08 + k * 0.075
            gy = sy * (0.37 - abs(k - 2) * 0.015)
            gz = 0.52
            # Dark chitin lip ridge
            link_obj(
                f"GillRidge_{sy}_{k}",
                make_strut_bm((gx, gy, gz - 0.085), (gx + 0.015, gy, gz + 0.085), 0.015, 6),
                mat=m_chitin,
                smooth=True,
                parent=gill_root,
            )
            # Glowing cyan inner gill slit
            link_obj(
                f"GillSlit_{sy}_{k}",
                make_strut_bm((gx + 0.018, gy + sy * 0.008, gz - 0.072), (gx + 0.032, gy + sy * 0.008, gz + 0.072), 0.011, 6),
                mat=m_gill,
                smooth=True,
                parent=gill_root,
            )

    export_glb("xenovir_rig_harvest.glb")


if __name__ == "__main__":
    build_vanguard_cargo_ferrite()
    build_vanguard_rig_plasma()
    build_vanguard_rig_resonance()
    build_axiom_rig_harvest()
    build_xenovir_rig_harvest()
    print("[DONE] Generated all 5 high-detail harvester attachment GLBs.")
