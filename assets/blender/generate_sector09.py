import math
import os
import shutil
import bpy
import bmesh
from mathutils import Euler, Vector

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_DIR = os.path.join(REPO_ROOT, "assets", "levels")
TEX_DIR = os.path.join(REPO_ROOT, "web-client", "public", "assets", "textures", "sector09")
PREVIEW_PATH = r"C:\Users\derek\.gemini\antigravity\brain\e6ef2117-1a53-4d47-8394-45fde9e10995\scratch\sector09_cycles_preview.png"
os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(PREVIEW_PATH), exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_mat(
    name,
    base_color,
    metallic=0.25,
    roughness=0.65,
    emission=None,
    emission_strength=0.0,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def hash2(x, y):
    n = math.sin(x * 12.9898 + y * 78.233) * 43758.5453
    return n - math.floor(n)


def value_noise(x, y):
    ix = math.floor(x)
    iy = math.floor(y)
    fx = x - ix
    fy = y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = hash2(ix, iy)
    b = hash2(ix + 1, iy)
    c = hash2(ix, iy + 1)
    d = hash2(ix + 1, iy + 1)
    return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy


def fbm2(x, y, octaves=4):
    val = 0.0
    amp = 0.5
    freq = 1.0
    for _ in range(octaves):
        val += amp * (value_noise(x * freq, y * freq) * 2.0 - 1.0)
        freq *= 2.03
        amp *= 0.5
    return val


def smoothstep(edge0, edge1, x):
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def terrain_height_sim(x, y):
    """Exact match to crates/sim-core/src/terrain.rs inside playable bounds |x|<=80, |y|<=60."""
    ax = abs(x)
    if ax <= 38.0:
        return 0.0
    if ax >= 44.0:
        return 2.4
    ay = abs(y)
    if 18.0 <= ay <= 28.0:
        return 2.4 * ((ax - 38.0) / 6.0)
    return 2.4 if ax >= 41.0 else 0.0


def apply_box_uvs(bm, scale=0.22):
    """Assign world-axis triplanar box UVs so all meshes sample PBR maps cleanly."""
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        nx = abs(face.normal.x)
        ny = abs(face.normal.y)
        nz = abs(face.normal.z)
        for loop in face.loops:
            co = loop.vert.co
            if nz >= nx and nz >= ny:
                loop[uv_layer].uv = (co.x * scale, co.y * scale)
            elif nx >= ny:
                loop[uv_layer].uv = (co.y * scale, co.z * scale)
            else:
                loop[uv_layer].uv = (co.x * scale, co.z * scale)


def surrounding_terrain_height(x, y):
    """Extended volcanic canyon & mesa height outside playable arena, plus recessed gorge under bridge decks."""
    ax = abs(x)
    ay = abs(y)
    base_h = terrain_height_sim(x, y)

    # Inside playable arena: keep walkable areas 100% faithful to terrain.rs,
    # while carving a deep rocky chasm underneath the 4 elevated Sector09_RampDeck bridges
    # and sharpening the non-walkable interior cliff strip (|x| in 39..43.2 outside ramps).
    if ax <= 80.0 and ay <= 60.0:
        in_ramp_span = 18.15 <= ay <= 27.85
        if in_ramp_span and 38.35 <= ax <= 43.65:
            # Deep misty chasm floor underneath the armored bridge decks
            gorge_w = smoothstep(38.35, 39.4, ax) * (1.0 - smoothstep(42.6, 43.65, ax))
            edge_y = smoothstep(18.15, 19.2, ay) * (1.0 - smoothstep(26.8, 27.85, ay))
            pit_depth = -5.2 + fbm2(x * 0.45, y * 0.45, 3) * 0.85
            return base_h * (1.0 - gorge_w * edge_y) + pit_depth * (gorge_w * edge_y)
        return base_h

    # Blend edge right outside playable zone
    ex = max(0.0, ax - 80.0)
    ey_north = max(0.0, -60.0 - y)
    ey_south = max(0.0, y - 60.0)
    out_t = smoothstep(0.0, 5.0, max(ex, ey_north, ey_south))

    pass_factor = 1.0 - smoothstep(10.0, 24.0, ax)

    # Towering North & NW/NE flat-topped terraced basalt mesas (z = 11.2 for radar stations)
    north_mesa = 0.0
    if y < -60.0:
        ny = smoothstep(-61.0, -69.5, y)
        radar_plateau_w = smoothstep(27.0, 38.0, ax) * smoothstep(-63.5, -67.5, y)
        raw_m = 11.2 + fbm2(x * 0.08 + 3.1, y * 0.08 - 1.7, 4) * 3.4
        terraced = round(raw_m * 1.25) / 1.25
        mesa_h = terraced * (1.0 - radar_plateau_w) + 11.2 * radar_plateau_w
        north_mesa = (2.4 * (1.0 - ny) + mesa_h * ny) * (1.0 - 0.88 * pass_factor)

    # Far West & East outer canyon rims
    side_rim = 0.0
    if ax > 80.0:
        sx = smoothstep(81.0, 96.0, ax)
        rim_n = 6.2 + fbm2(x * 0.08 - 4.0, y * 0.08 + 2.0, 4) * 2.6
        south_fade = 1.0 - 0.72 * smoothstep(25.0, 68.0, y)
        side_rim = (2.4 + sx * rim_n) * south_fade

    # South foreground low rugged volcanic rim (kept low so camera from +Z is never occluded)
    south_rim = 0.0
    if y > 60.0:
        sy = smoothstep(61.0, 76.0, y)
        rough_s = 0.7 + fbm2(x * 0.12, y * 0.12, 3) * 0.65
        if ax < 38.0:
            south_rim = sy * (0.35 + rough_s * 0.65)
        else:
            south_rim = 2.4 * (1.0 - sy * 0.45) + sy * (rough_s * 0.45)

    outer_target = max(north_mesa, side_rim, south_rim)
    h = base_h * (1.0 - out_t) + outer_target * out_t
    if y < -60.0 and pass_factor > 0.35 and ax < 24.0:
        h = min(h, 0.45 + abs(fbm2(x * 0.10, y * 0.10, 3)) * 0.75)
    return h


def register_obj(obj, group_list=None, parent=None):
    bpy.context.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    if group_list is not None:
        group_list.append(obj)
    return obj


def add_box(
    name,
    size,
    loc_sim,
    rot=(0, 0, 0),
    mat=None,
    bevel=0.0,
    parent=None,
    group=None,
):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0.0:
        max_b = min(size[0], size[1], size[2]) * 0.28
        bw = min(bevel, max_b)
        if bw > 0.004:
            bmesh.ops.bevel(
                bm,
                geom=list(bm.edges),
                offset=bw,
                segments=1,
                affect="EDGES",
                clamp_overlap=True,
            )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_box_uvs(bm, 0.22)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (loc_sim[0], -loc_sim[1], loc_sim[2]) if parent is None else loc_sim
    obj.rotation_euler = Euler(rot, "XYZ")
    if mat:
        obj.data.materials.append(mat)
    return register_obj(obj, group, parent)


def add_cyl(
    name,
    r1,
    r2,
    depth,
    segs,
    loc_sim,
    rot=(0, 0, 0),
    mat=None,
    parent=None,
    group=None,
    smooth=False,
):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=r1,
        radius2=r2,
        depth=depth,
    )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_box_uvs(bm, 0.22)
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (loc_sim[0], -loc_sim[1], loc_sim[2]) if parent is None else loc_sim
    obj.rotation_euler = Euler(rot, "XYZ")
    if mat:
        obj.data.materials.append(mat)
    return register_obj(obj, group, parent)


def add_sphere(
    name,
    radius,
    loc_sim,
    mat=None,
    segs=18,
    rings=12,
    parent=None,
    group=None,
):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=radius)
    bm.to_mesh(mesh)
    bm.free()
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (loc_sim[0], -loc_sim[1], loc_sim[2]) if parent is None else loc_sim
    if mat:
        obj.data.materials.append(mat)
    return register_obj(obj, group, parent)


def add_beam(
    name,
    p0_sim,
    p1_sim,
    thickness,
    mat,
    parent=None,
    group=None,
):
    """Create a rectangular steel strut between two simulation-space 3D points."""
    a = Vector((p0_sim[0], -p0_sim[1], p0_sim[2])) if parent is None else Vector(p0_sim)
    b = Vector((p1_sim[0], -p1_sim[1], p1_sim[2])) if parent is None else Vector(p1_sim)
    delta = b - a
    length = delta.length
    if length < 1e-4:
        return None
    mid = (a + b) * 0.5
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(delta.normalized())
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(thickness, thickness, length), verts=bm.verts)
    apply_box_uvs(bm, 0.28)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = mid
    obj.rotation_euler = quat.to_euler("XYZ")
    obj.data.materials.append(mat)
    return register_obj(obj, group, parent)


def create_rock_cluster(name, loc_sim, scale_xyz, seed, mat, subdivs=3, group=None):
    """Sculpt angular faceted columnar basalt cliff formation with sharp fractured ledges & scree."""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()

    num_pillars = 6 + (seed % 3)
    for p_i in range(num_pillars):
        ang = (p_i / num_pillars) * math.pi * 2.0 + hash2(seed, p_i) * 0.85
        radial = 0.10 + hash2(p_i, seed + 17) * 0.48
        ox = math.cos(ang) * radial * scale_xyz[0] * 0.72
        oy = math.sin(ang) * radial * scale_xyz[1] * 0.72
        h_frac = 0.52 + hash2(seed + 31, p_i) * 0.58
        p_h = scale_xyz[2] * 2.05 * h_frac
        r_bot = (0.36 + hash2(p_i + 7, seed) * 0.28) * min(scale_xyz[0], scale_xyz[1])
        r_top = r_bot * (0.52 + hash2(seed, p_i + 41) * 0.30)
        segs = 6 if (p_i % 2 == 0) else 7

        ret = bmesh.ops.create_cone(
            bm,
            cap_ends=True,
            cap_tris=False,
            segments=segs,
            radius1=r_bot,
            radius2=r_top,
            depth=p_h,
        )
        p_verts = ret["verts"]
        tilt_x = (hash2(seed + 3, p_i) - 0.5) * 0.22
        tilt_y = (hash2(p_i, seed + 9) - 0.5) * 0.22
        yaw = hash2(seed + 55, p_i) * math.pi
        rot_m = Euler((tilt_x, tilt_y, yaw), "XYZ").to_matrix()

        # Fracture each column with sharp horizontal strata steps & angular chiseling
        for v in p_verts:
            strata = math.floor((v.co.z + p_h * 0.5) * 1.8) / 1.8
            chisel = 0.84 + abs(math.sin(v.co.x * 3.4 + v.co.y * 2.9 + seed + p_i)) * 0.32
            ledge = 1.0 + math.sin(strata * 4.5 + seed) * 0.14
            v.co.x *= chisel * ledge
            v.co.y *= chisel * ledge
            v.co = rot_m @ v.co + Vector((ox, oy, p_h * 0.34 - scale_xyz[2] * 0.42))

    # Add 4 angular base scree boulders
    for b_i in range(4):
        ang = (b_i / 4.0) * math.pi * 2.0 + hash2(seed + 88, b_i) * 1.1
        dist = (0.72 + hash2(b_i, seed + 99) * 0.38) * max(scale_xyz[0], scale_xyz[1])
        ret = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.38 * min(scale_xyz[0], scale_xyz[1]))
        bx = math.cos(ang) * dist * 0.65
        by = math.sin(ang) * dist * 0.65
        for v in ret["verts"]:
            v.co.x *= 1.15 + hash2(v.co.x, seed) * 0.35
            v.co.y *= 1.05 + hash2(v.co.y, seed + 5) * 0.35
            v.co.z = v.co.z * 0.55 - scale_xyz[2] * 0.36
            v.co += Vector((bx, by, 0.0))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_box_uvs(bm, 0.24)
    bm.to_mesh(mesh)
    bm.free()
    # Flat shading makes fractured volcanic rock planes catch crisp specular highlights
    mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (loc_sim[0], -loc_sim[1], loc_sim[2])
    obj.rotation_euler = Euler((0.0, 0.0, (seed % 9) * 0.42), "XYZ")
    obj.data.materials.append(mat)
    return register_obj(obj, group, None)


def create_craggy_monolith(name, scale_xyz, loc_local, rot, seed, mat, parent=None, group=None):
    """Sculpt razor-sharp faceted obsidian monolith spire for central Relay Core."""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    for v in bm.verts:
        taper = 1.0 - 0.62 * max(0.0, v.co.z)
        chisel = (
            math.sin(v.co.x * 5.8 + seed) * 0.26
            + math.cos(v.co.y * 5.1 - seed * 1.4) * 0.24
            + math.sin(v.co.z * 7.1 + seed * 0.5) * 0.18
        )
        v.co.x *= scale_xyz[0] * taper * (0.82 + abs(chisel))
        v.co.y *= scale_xyz[1] * taper * (0.82 + abs(chisel))
        v.co.z *= scale_xyz[2] * (1.0 + chisel * 0.22)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_box_uvs(bm, 0.35)
    bm.to_mesh(mesh)
    bm.free()
    mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc_local
    obj.rotation_euler = Euler(rot, "XYZ")
    obj.data.materials.append(mat)
    return register_obj(obj, group, parent)


def create_lightning_arc(name, p0_local, p1_local, seed, mat, thickness=0.04, segs=8, parent=None):
    """Build a jagged multi-segment electric lightning bolt mesh."""
    a = Vector(p0_local)
    b = Vector(p1_local)
    pts = [a]
    for i in range(1, segs):
        t = i / segs
        base = a.lerp(b, t)
        envelope = math.sin(t * math.pi)
        jx = math.sin(i * 4.7 + seed * 1.9) * 0.28 * envelope
        jy = math.cos(i * 5.3 - seed * 2.3) * 0.28 * envelope
        jz = math.sin(i * 3.9 + seed * 0.8) * 0.18 * envelope
        pts.append(base + Vector((jx, jy, jz)))
    pts.append(b)

    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    for i in range(len(pts) - 1):
        seg_a = pts[i]
        seg_b = pts[i + 1]
        delta = seg_b - seg_a
        length = delta.length
        if length < 1e-4:
            continue
        mid = (seg_a + seg_b) * 0.5
        quat = Vector((0.0, 0.0, 1.0)).rotation_difference(delta.normalized())
        ret = bmesh.ops.create_cube(bm, size=1.0)
        for v in ret["verts"]:
            v.co.x *= thickness
            v.co.y *= thickness
            v.co.z *= length * 1.10
            v.co = quat @ v.co + mid
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    return register_obj(obj, None, parent)


def build_terrain_mesh(mats):
    # mats: [0: BasinDeck, 1: PlateauPlate, 2: RampGrate, 3: BasaltCliff, 4: DirtGround]
    nx, ny = 240, 184
    x_min, x_max = -104.0, 104.0
    y_min, y_max = -82.0, 82.0

    mesh = bpy.data.meshes.new("Sector09_TerrainMesh")
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    lm_layer = bm.loops.layers.uv.new("LightMap")

    grid = []
    for j in range(ny + 1):
        row = []
        y_sim = y_min + (y_max - y_min) * (j / ny)
        for i in range(nx + 1):
            x_sim = x_min + (x_max - x_min) * (i / nx)
            h = surrounding_terrain_height(x_sim, y_sim)

            ax = abs(x_sim)
            ay = abs(y_sim)
            in_ramp = 17.8 <= ay <= 28.2
            in_playable = ax <= 80.0 and ay <= 60.0
            if in_playable and (39.0 <= ax <= 43.2) and not in_ramp:
                strata = fbm2(x_sim * 0.85, y_sim * 0.72, 3) * 0.28
                h += strata

            v = bm.verts.new((x_sim, -y_sim, h))
            row.append((v, x_sim, y_sim, h))
        grid.append(row)

    for j in range(ny):
        for i in range(nx):
            v00, x0, y0, h00 = grid[j][i]
            v10, x1, _, h10 = grid[j][i + 1]
            v11, _, y1, h11 = grid[j + 1][i + 1]
            v01, _, _, h01 = grid[j + 1][i]
            face = bm.faces.new((v00, v10, v11, v01))
            uvs = [
                (x0 * 0.12, y0 * 0.12),
                (x1 * 0.12, y0 * 0.12),
                (x1 * 0.12, y1 * 0.12),
                (x0 * 0.12, y1 * 0.12),
            ]
            lm_uvs = [
                ((x0 - x_min) / (x_max - x_min), (y0 - y_min) / (y_max - y_min)),
                ((x1 - x_min) / (x_max - x_min), (y0 - y_min) / (y_max - y_min)),
                ((x1 - x_min) / (x_max - x_min), (y1 - y_min) / (y_max - y_min)),
                ((x0 - x_min) / (x_max - x_min), (y1 - y_min) / (y_max - y_min)),
            ]
            for loop, uv, lmuv in zip(face.loops, uvs, lm_uvs):
                loop[uv_layer].uv = uv
                loop[lm_layer].uv = lmuv

            avg_h = 0.25 * (h00 + h10 + h11 + h01)
            max_dh = max(h00, h10, h11, h01) - min(h00, h10, h11, h01)
            mid_x = 0.5 * (x0 + x1)
            mid_y = 0.5 * (y0 + y1)
            ax = abs(mid_x)
            ay = abs(mid_y)
            oct_d = max(ax * 0.96, ay * 0.88, (ax + ay) * 0.66)
            in_exp = (abs(ax - 24.0) <= 9.0) and (abs(ay - 44.0) <= 8.5)

            if avg_h < -0.5 or max_dh > 0.34:
                face.material_index = 3  # BasaltCliff (chasm gorge & cliff walls)
            elif 37.8 <= ax <= 44.2 and 17.8 <= ay <= 28.2:
                face.material_index = 2  # RampGrate (bridge abutment lip)
            elif 44.0 <= ax <= 78.5 and ay <= 56.5:
                face.material_index = 1  # PlateauPlate
            elif in_exp:
                face.material_index = 1  # Natural expansion pad plate
            elif ax <= 38.0 and oct_d <= 28.0 and ay <= 28.0:
                face.material_index = 0  # BasinDeck (central octagonal platform)
            elif ax <= 38.0 and 17.6 <= ay <= 28.4:
                face.material_index = 0  # BasinDeck approach lanes to ramps
            elif avg_h > 3.5:
                face.material_index = 3  # BasaltCliff mesas
            else:
                face.material_index = 4  # DirtGround (outer basin / volcanic earth)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("Sector09_Terrain", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    return obj


def join_group(name, objs):
    valid = [o for o in objs if o is not None and o.type == "MESH"]
    if not valid:
        return None
    bpy.ops.object.select_all(action="DESELECT")
    for o in valid:
        o.select_set(True)
    bpy.context.view_layer.objects.active = valid[0]
    if len(valid) > 1:
        bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    joined.name = name
    return joined


def build_gantry_crane(idx, cx, cy, side_sign, m_steel, m_trim, m_amber, group):
    """Build detailed open-lattice steel truss gantry crane at plateau edge."""
    z0 = 2.4
    mast_h = 4.9
    half_w = 0.44
    corners = [(-half_w, -half_w), (half_w, -half_w), (half_w, half_w), (-half_w, half_w)]
    for ox, oy in corners:
        add_beam(
            f"CraneLeg_{idx}_{ox}_{oy}",
            (cx + ox, cy + oy, z0),
            (cx + ox, cy + oy, z0 + mast_h),
            0.095,
            m_steel,
            group=group,
        )
    tiers = [z0 + 0.15, z0 + 1.35, z0 + 2.55, z0 + 3.75, z0 + mast_h]
    for t_i in range(len(tiers) - 1):
        za, zb = tiers[t_i], tiers[t_i + 1]
        for a, b in [(0, 1), (1, 2), (2, 3), (3, 0)]:
            p0 = (cx + corners[a][0], cy + corners[a][1], za)
            p1 = (cx + corners[b][0], cy + corners[b][1], za)
            p2 = (cx + corners[b][0], cy + corners[b][1], zb)
            p3 = (cx + corners[a][0], cy + corners[a][1], zb)
            add_beam(f"CraneH_{idx}_{t_i}_{a}", p0, p1, 0.06, m_trim, group=group)
            add_beam(f"CraneX1_{idx}_{t_i}_{a}", p0, p2, 0.045, m_trim, group=group)
            add_beam(f"CraneX2_{idx}_{t_i}_{a}", p1, p3, 0.045, m_trim, group=group)

    add_box(f"CraneBase_{idx}", (1.35, 1.35, 0.30), (cx, cy, z0 + 0.15), mat=m_steel, bevel=0.04, group=group)
    add_box(
        f"CraneCab_{idx}",
        (1.0, 0.88, 0.88),
        (cx - side_sign * 0.58, cy + 0.35, z0 + mast_h + 0.25),
        mat=m_trim,
        bevel=0.05,
        group=group,
    )
    add_box(
        f"CraneCW_{idx}",
        (1.15, 0.92, 0.68),
        (cx + side_sign * 1.18, cy, z0 + mast_h + 0.35),
        mat=m_steel,
        bevel=0.04,
        group=group,
    )
    spire_top = (cx, cy, z0 + mast_h + 1.65)
    add_beam(f"CraneSpire_{idx}", (cx, cy, z0 + mast_h), spire_top, 0.09, m_trim, group=group)

    jib_len = 4.8
    jib_end = (cx - side_sign * jib_len, cy, z0 + mast_h + 1.10)
    jib_start = (cx + side_sign * 1.4, cy, z0 + mast_h + 0.35)
    for oy in (-0.25, 0.25):
        add_beam(
            f"CraneBoomLo_{idx}_{oy}",
            (jib_start[0], jib_start[1] + oy, jib_start[2]),
            (jib_end[0], jib_end[1] + oy, jib_end[2]),
            0.068,
            m_steel,
            group=group,
        )
    add_beam(
        f"CraneBoomTop_{idx}",
        (jib_start[0], jib_start[1], jib_start[2] + 0.44),
        (jib_end[0], jib_end[1], jib_end[2] + 0.34),
        0.06,
        m_trim,
        group=group,
    )
    for s in range(6):
        t = s / 5.0
        bx = jib_start[0] + (jib_end[0] - jib_start[0]) * t
        bz = jib_start[2] + (jib_end[2] - jib_start[2]) * t
        add_beam(f"CraneJibV_{idx}_{s}", (bx, cy - 0.25, bz), (bx, cy, bz + 0.38), 0.042, m_trim, group=group)
        add_beam(f"CraneJibV2_{idx}_{s}", (bx, cy + 0.25, bz), (bx, cy, bz + 0.38), 0.042, m_trim, group=group)

    add_beam(f"CraneStayA_{idx}", spire_top, (jib_end[0], cy, jib_end[2] + 0.30), 0.032, m_trim, group=group)
    add_beam(f"CraneStayB_{idx}", spire_top, (cx + side_sign * 1.4, cy, z0 + mast_h + 0.60), 0.032, m_trim, group=group)

    hook_x = jib_end[0] + side_sign * 0.65
    hook_z = jib_end[2] - 1.80
    add_beam(f"CraneCable_{idx}", (hook_x, cy, jib_end[2]), (hook_x, cy, hook_z), 0.025, m_steel, group=group)
    add_box(f"CraneHook_{idx}", (0.36, 0.28, 0.34), (hook_x, cy, hook_z - 0.14), mat=m_trim, bevel=0.03, group=group)
    add_sphere(f"CraneBulb_{idx}", 0.09, (jib_end[0], cy, jib_end[2] - 0.06), mat=m_amber, segs=8, rings=6, group=group)


def build_radar_station(idx, cx, cy, z_base, aim_sign, m_concrete, m_steel, m_trim, m_amber, group):
    """Build detailed parabolic orbital radar dish assembly on mesa."""
    add_cyl(f"RadarPlinth_{idx}", 2.35, 2.0, 0.95, 8, (cx, cy, z_base + 0.45), mat=m_concrete, group=group)
    add_cyl(f"RadarPedestal_{idx}", 1.22, 0.90, 2.2, 10, (cx, cy, z_base + 1.90), mat=m_steel, group=group)

    dish_center = Vector((cx, -cy, z_base + 3.60))
    dish_rot = Euler((0.52, aim_sign * 0.28, -0.35 * aim_sign), "XYZ")
    dish_mat_rot = dish_rot.to_matrix()

    for ring_idx, (r_in, r_out, z_off, h_seg) in enumerate(
        [(0.1, 1.05, 0.0, 0.22), (0.98, 2.00, 0.30, 0.24), (1.92, 2.85, 0.76, 0.22)]
    ):
        loc_local = dish_center + dish_mat_rot @ Vector((0, 0, z_off))
        add_cyl(
            f"DishBowl_{idx}_{ring_idx}",
            r_in,
            r_out,
            h_seg,
            16,
            (loc_local.x, -loc_local.y, loc_local.z),
            rot=dish_rot,
            mat=m_trim if ring_idx < 2 else m_steel,
            group=group,
        )
    focal = dish_center + dish_mat_rot @ Vector((0, 0, 2.50))
    for k in range(3):
        ang = (math.pi * 2.0 * k) / 3.0
        rim = dish_center + dish_mat_rot @ Vector((math.cos(ang) * 2.50, math.sin(ang) * 2.50, 0.82))
        add_beam(
            f"DishStrut_{idx}_{k}",
            (rim.x, -rim.y, rim.z),
            (focal.x, -focal.y, focal.z),
            0.075,
            m_steel,
            group=group,
        )
    add_cyl(
        f"DishFeed_{idx}",
        0.24,
        0.13,
        0.52,
        8,
        (focal.x, -focal.y, focal.z),
        rot=dish_rot,
        mat=m_trim,
        group=group,
    )
    add_sphere(f"DishBeacon_{idx}", 0.11, (focal.x, -focal.y, focal.z + 0.28), mat=m_amber, segs=8, rings=6, group=group)


def build_lattice_tower(idx, cx, cy, z_base, height, m_steel, m_trim, m_amber, group):
    """Build tapered open-lattice comms tower with crossbars & beacon."""
    b_w = 0.90
    t_w = 0.22
    tiers = 5
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    for t_i in range(tiers):
        f0 = t_i / tiers
        f1 = (t_i + 1) / tiers
        w0 = b_w + (t_w - b_w) * f0
        w1 = b_w + (t_w - b_w) * f1
        z0 = z_base + height * f0
        z1 = z_base + height * f1
        for k, (sx, sy) in enumerate(corners):
            add_beam(
                f"TowerLeg_{idx}_{t_i}_{k}",
                (cx + sx * w0, cy + sy * w0, z0),
                (cx + sx * w1, cy + sy * w1, z1),
                0.085,
                m_steel,
                group=group,
            )
        for a, b in [(0, 1), (1, 2), (2, 3), (3, 0)]:
            p0 = (cx + corners[a][0] * w0, cy + corners[a][1] * w0, z0)
            p1 = (cx + corners[b][0] * w0, cy + corners[b][1] * w0, z0)
            p2 = (cx + corners[b][0] * w1, cy + corners[b][1] * w1, z1)
            add_beam(f"TowerH_{idx}_{t_i}_{a}", p0, p1, 0.055, m_trim, group=group)
            add_beam(f"TowerD_{idx}_{t_i}_{a}", p0, p2, 0.045, m_trim, group=group)
    top_z = z_base + height
    add_beam(f"TowerCrossA_{idx}", (cx - 1.2, cy, top_z - 0.5), (cx + 1.2, cy, top_z - 0.5), 0.07, m_trim, group=group)
    add_beam(f"TowerCrossB_{idx}", (cx, cy - 0.95, top_z - 1.2), (cx, cy + 0.95, top_z - 1.2), 0.06, m_trim, group=group)
    add_beam(f"TowerSpire_{idx}", (cx, cy, top_z), (cx, cy, top_z + 1.5), 0.055, m_steel, group=group)
    add_sphere(f"TowerBeacon_{idx}", 0.11, (cx, cy, top_z + 1.55), mat=m_amber, segs=8, rings=6, group=group)


def add_uv2_atlas(objs):
    """Pack non-overlapping UV2 ('LightMap') across static architecture meshes."""
    valid = [o for o in objs if o is not None and o.type == "MESH"]
    if not valid:
        return
    for obj in valid:
        uvs = obj.data.uv_layers
        if "UVMap" not in uvs:
            uvs.new(name="UVMap")
        if "LightMap" not in uvs:
            uvs.new(name="LightMap")
        uvs.active = uvs["LightMap"]
        uvs["LightMap"].active_render = True

    bpy.ops.object.select_all(action="DESELECT")
    for o in valid:
        o.select_set(True)
    bpy.context.view_layer.objects.active = valid[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.003)
    bpy.ops.object.mode_set(mode="OBJECT")


def create_blank_image(name, size, color, is_data=True):
    img = bpy.data.images.new(name=name, width=size, height=size, alpha=False, float_buffer=False, is_data=is_data)
    pixels = [color[0], color[1], color[2], 1.0] * (size * size)
    img.pixels.foreach_set(pixels)
    return img


def setup_cycles_lighting(lights_list):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 1
    scene.cycles.samples = 32
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0

    # Deep twilight blue sky world
    world = bpy.data.worlds.new("Sector09_Twilight")
    scene.world = world
    world.use_nodes = True
    wnodes = world.node_tree.nodes
    wlinks = world.node_tree.links
    wnodes.clear()
    bg = wnodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.045, 0.072, 0.145, 1.0)
    bg.inputs["Strength"].default_value = 0.65
    wout = wnodes.new("ShaderNodeOutputWorld")
    wlinks.new(bg.outputs["Background"], wout.inputs["Surface"])

    def add_point(name, loc_sim, color, energy, radius=0.30):
        ldata = bpy.data.lights.new(name=name, type="POINT")
        ldata.color = color
        ldata.energy = energy
        ldata.shadow_soft_size = radius
        lobj = bpy.data.objects.new(name, ldata)
        lobj.location = (loc_sim[0], -loc_sim[1], loc_sim[2])
        bpy.context.collection.objects.link(lobj)
        lights_list.append(lobj)

    # Cool raking moonlight sun
    sun_d = bpy.data.lights.new(name="BakeSun", type="SUN")
    sun_d.color = (0.72, 0.84, 1.0)
    sun_d.energy = 0.85
    sun_d.angle = math.radians(6.0)
    sun_o = bpy.data.objects.new("BakeSun", sun_d)
    sun_o.rotation_euler = Euler((math.radians(42.0), math.radians(18.0), math.radians(-35.0)), "XYZ")
    bpy.context.collection.objects.link(sun_o)
    lights_list.append(sun_o)

    # Central Relay Core intense cyan light cluster
    add_point("CoreCyanMain", (0.0, 0.0, 4.0), (0.14, 0.86, 1.0), 22000.0, radius=1.8)
    add_point("CoreCyanLow", (0.0, 0.0, 1.2), (0.16, 0.88, 1.0), 7500.0, radius=1.4)
    for py in (-24.0, 24.0):
        add_point(f"PylonCyan_{py}", (0.0, py, 2.8), (0.18, 0.88, 1.0), 900.0, radius=0.6)

    # Radial conduit glow fill lights along the 8 basin channels
    for k, (rx, ry) in enumerate([
        (16.0, 9.6), (16.0, -9.6), (-16.0, 9.6), (-16.0, -9.6),
        (15.0, 0.0), (-15.0, 0.0), (0.0, 13.0), (0.0, -13.0),
    ]):
        add_point(f"ConduitCyan_{k}", (rx, ry, 0.85), (0.15, 0.85, 1.0), 420.0, radius=0.9)

    # Warm amber lights at every ramp lamp post (16) and parapet bollard + hangar sconces
    amber_col = (1.0, 0.50, 0.14)
    for sx in (-1, 1):
        for ry in (-23.0, 23.0):
            for edge in (-5.15, 5.15):
                ey = ry + edge
                add_point(f"RampLamp_{sx}_{ry}_{edge}_lo", (sx * 38.05, ey, 1.35), amber_col, 320.0, radius=0.25)
                add_point(f"RampLamp_{sx}_{ry}_{edge}_hi", (sx * 43.95, ey, 3.75), amber_col, 320.0, radius=0.25)

        parapet_spans = [(-56.0, -28.4), (-17.6, 17.6), (28.4, 56.0)]
        for sp_i, (y0, y1) in enumerate(parapet_spans):
            ylen = y1 - y0
            steps = max(3, int(round(ylen / 7.5)) + 1)
            for b_i in range(steps):
                by = y0 + 0.6 + (ylen - 1.2) * (b_i / max(1, steps - 1))
                add_point(f"ParapetLamp_{sx}_{sp_i}_{b_i}", (sx * 43.2, by, 3.95), amber_col, 240.0, radius=0.25)

        for h_i, (hx, hy) in enumerate([(sx * 76.5, -36.0), (sx * 76.5, 36.0), (sx * 77.0, 0.0)]):
            door_x = hx - sx * 2.15
            add_point(f"HangarLamp_{sx}_{h_i}", (door_x, hy, 3.9), amber_col, 380.0, radius=0.35)


def bake_ao_pass(terrain_obj, arch_objs):
    scene = bpy.context.scene
    scene.cycles.samples = 16
    scene.cycles.bake_type = "EMIT"

    ao_mat = bpy.data.materials.new("TempBake_AO")
    ao_mat.use_nodes = True
    nodes = ao_mat.node_tree.nodes
    links = ao_mat.node_tree.links
    nodes.clear()
    ao_node = nodes.new("ShaderNodeAmbientOcclusion")
    ao_node.samples = 12
    ao_node.inputs["Distance"].default_value = 4.5
    emit = nodes.new("ShaderNodeEmission")
    out = nodes.new("ShaderNodeOutputMaterial")
    tex_node = nodes.new("ShaderNodeTexImage")
    links.new(ao_node.outputs["AO"], emit.inputs["Color"])
    links.new(emit.outputs["Emission"], out.inputs["Surface"])
    nodes.active = tex_node

    all_objs = [terrain_obj] + arch_objs
    saved_mats = {o: list(o.data.materials) for o in all_objs}
    for o in all_objs:
        o.data.materials.clear()
        o.data.materials.append(ao_mat)

    # 1. Terrain AO
    t_img = create_blank_image("sector09_terrain_ao.png", 2048, (1.0, 1.0, 1.0), is_data=True)
    tex_node.image = t_img
    bpy.ops.object.select_all(action="DESELECT")
    terrain_obj.select_set(True)
    bpy.context.view_layer.objects.active = terrain_obj
    terrain_obj.data.uv_layers["LightMap"].active = True
    bpy.ops.object.bake(type="EMIT", use_clear=True, margin=6)
    t_path = os.path.join(TEX_DIR, "sector09_terrain_ao.png")
    t_img.filepath_raw = t_path
    t_img.file_format = "PNG"
    t_img.save()
    bpy.data.images.remove(t_img)
    print(f"Baked {t_path}")

    # 2. Shared Static Arch AO
    a_img = create_blank_image("sector09_arch_ao.png", 2048, (1.0, 1.0, 1.0), is_data=True)
    tex_node.image = a_img
    for idx, o in enumerate(arch_objs):
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        o.data.uv_layers["LightMap"].active = True
        bpy.ops.object.bake(type="EMIT", use_clear=(idx == 0), margin=3)
    a_path = os.path.join(TEX_DIR, "sector09_arch_ao.png")
    a_img.filepath_raw = a_path
    a_img.file_format = "PNG"
    a_img.save()
    bpy.data.images.remove(a_img)
    print(f"Baked {a_path}")

    # Restore original materials
    for o, mats in saved_mats.items():
        o.data.materials.clear()
        for m in mats:
            o.data.materials.append(m)
    bpy.data.materials.remove(ao_mat)


def bake_lightmap_pass(terrain_obj, arch_objs):
    scene = bpy.context.scene
    scene.cycles.samples = 32
    scene.cycles.bake_type = "DIFFUSE"
    scene.render.bake.use_pass_direct = True
    scene.render.bake.use_pass_indirect = True
    scene.render.bake.use_pass_color = False

    all_objs = [terrain_obj] + arch_objs
    used_mats = set()
    for o in all_objs:
        for m in o.data.materials:
            if m:
                used_mats.add(m)

    bake_nodes = {}
    for m in used_mats:
        tn = m.node_tree.nodes.new("ShaderNodeTexImage")
        m.node_tree.nodes.active = tn
        bake_nodes[m] = tn

    # 1. Terrain Lightmap
    t_img = create_blank_image("sector09_terrain_lightmap.png", 2048, (0.0, 0.0, 0.0), is_data=False)
    for tn in bake_nodes.values():
        tn.image = t_img
    bpy.ops.object.select_all(action="DESELECT")
    terrain_obj.select_set(True)
    bpy.context.view_layer.objects.active = terrain_obj
    terrain_obj.data.uv_layers["LightMap"].active = True
    bpy.ops.object.bake(type="DIFFUSE", use_clear=True, margin=6)
    t_path = os.path.join(TEX_DIR, "sector09_terrain_lightmap.png")
    t_img.filepath_raw = t_path
    t_img.file_format = "PNG"
    t_img.save()
    bpy.data.images.remove(t_img)
    print(f"Baked {t_path}")

    # 2. Shared Static Arch Lightmap
    a_img = create_blank_image("sector09_arch_lightmap.png", 2048, (0.0, 0.0, 0.0), is_data=False)
    for tn in bake_nodes.values():
        tn.image = a_img
    for idx, o in enumerate(arch_objs):
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        o.data.uv_layers["LightMap"].active = True
        bpy.ops.object.bake(type="DIFFUSE", use_clear=(idx == 0), margin=3)
    a_path = os.path.join(TEX_DIR, "sector09_arch_lightmap.png")
    a_img.filepath_raw = a_path
    a_img.file_format = "PNG"
    a_img.save()
    bpy.data.images.remove(a_img)
    print(f"Baked {a_path}")

    # Clean up temporary bake nodes
    for m, tn in bake_nodes.items():
        m.node_tree.nodes.remove(tn)


def render_preview():
    scene = bpy.context.scene
    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_data.lens = 28.0
    cam_obj = bpy.data.objects.new("PreviewCam", cam_data)
    cam_obj.location = (0.0, -76.0, 48.0)
    direction = Vector((0.0, 0.0, 2.0)) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.filepath = PREVIEW_PATH
    scene.cycles.samples = 24
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam_obj, do_unlink=True)
    bpy.data.cameras.remove(cam_data)
    print(f"Rendered Cycles preview: {PREVIEW_PATH}")


def build_sector09():
    clear_scene()

    m_basin = make_mat("BasinDeck", (0.12, 0.14, 0.17), metallic=0.28, roughness=0.72)
    m_plateau = make_mat("PlateauPlate", (0.17, 0.18, 0.20), metallic=0.14, roughness=0.84)
    m_ramp = make_mat("RampGrate", (0.13, 0.15, 0.17), metallic=0.64, roughness=0.46)
    m_cliff = make_mat("BasaltCliff", (0.06, 0.065, 0.075), metallic=0.06, roughness=0.92)
    m_dirt = make_mat("DirtGround", (0.11, 0.10, 0.092), metallic=0.04, roughness=0.94)
    m_rock = make_mat("StructBasalt", (0.065, 0.07, 0.082), metallic=0.08, roughness=0.90)
    m_concrete = make_mat("StructConcrete", (0.185, 0.19, 0.20), metallic=0.08, roughness=0.84)
    m_steel = make_mat("StructSteel", (0.115, 0.128, 0.145), metallic=0.78, roughness=0.45)
    m_trim = make_mat("StructTrim", (0.21, 0.225, 0.245), metallic=0.66, roughness=0.40)
    m_obsidian = make_mat("StructObsidian", (0.04, 0.05, 0.068), metallic=0.38, roughness=0.32)
    m_relay_obs = make_mat("RelayObsidian", (0.035, 0.045, 0.065), metallic=0.45, roughness=0.28)
    m_cyan = make_mat(
        "GlowCyan",
        (0.14, 0.88, 1.0),
        metallic=0.1,
        roughness=0.15,
        emission=(0.18, 0.90, 1.0),
        emission_strength=3.2,
    )
    m_arc = make_mat(
        "RelayArc",
        (0.55, 0.96, 1.0),
        metallic=0.05,
        roughness=0.1,
        emission=(0.45, 0.95, 1.0),
        emission_strength=4.5,
    )
    m_amber = make_mat(
        "GlowAmber",
        (1.0, 0.65, 0.24),
        metallic=0.05,
        roughness=0.2,
        emission=(1.0, 0.54, 0.16),
        emission_strength=3.5,
    )

    # 1. Terrain mesh (with planar UV2 LightMap)
    terrain_obj = build_terrain_mesh([m_basin, m_plateau, m_ramp, m_cliff, m_dirt])

    basin_objs = []
    ramp_deck_objs = []
    ramp_objs = []
    plateau_objs = []
    cliff_objs = []
    skyline_objs = []

    # 2. Central Octagonal Platform Fortified Perimeter Walls, Ribs & Floor Energy Conduits (z = 0.0)
    oct_pts = [
        (26.0, -10.8),
        (26.0, 10.8),
        (10.8, 26.0),
        (-10.8, 26.0),
        (-26.0, 10.8),
        (-26.0, -10.8),
        (-10.8, -26.0),
        (10.8, -26.0),
    ]
    for k in range(8):
        p0 = oct_pts[k]
        p1 = oct_pts[(k + 1) % 8]
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        seg_len = math.hypot(dx, dy)
        mx = 0.5 * (p0[0] + p1[0])
        my = 0.5 * (p0[1] + p1[1])
        ang = math.atan2(-dy, dx)
        add_box(f"OctCurb_{k}", (seg_len + 0.5, 0.68, 0.18), (mx, my, 0.08), rot=(0, 0, ang), mat=m_concrete, bevel=0.04, group=basin_objs)
        add_box(f"OctSkirt_{k}", (seg_len + 0.3, 0.42, 0.32), (mx * 1.015, my * 1.015, -0.08), rot=(0, 0, ang), mat=m_steel, bevel=0.03, group=basin_objs)
        add_box(f"OctAbut_{k}", (1.35, 1.35, 0.28), (p0[0], p0[1], 0.12), rot=(0, 0, k * math.pi / 4.0), mat=m_steel, bevel=0.05, group=basin_objs)
        # Subtle cyan deck trim strip on perimeter
        add_box(f"OctTrim_{k}", (seg_len * 0.55, 0.08, 0.04), (mx * 0.98, my * 0.98, 0.16), rot=(0, 0, ang), mat=m_cyan, group=basin_objs)

    # Inner octagonal circuit trench around Relay Core (radius ~6.4)
    for k in range(8):
        a0 = (k + 0.5) * (math.pi / 4.0)
        a1 = (k + 1.5) * (math.pi / 4.0)
        r_ring = 6.4
        p0 = (math.cos(a0) * r_ring, math.sin(a0) * r_ring)
        p1 = (math.cos(a1) * r_ring, math.sin(a1) * r_ring)
        mx = 0.5 * (p0[0] + p1[0])
        my = 0.5 * (p0[1] + p1[1])
        seg_len = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        ang = math.atan2(-(p1[1] - p0[1]), p1[0] - p0[0])
        add_box(f"InnerRingFrame_{k}", (seg_len, 0.52, 0.04), (mx, my, 0.02), rot=(0, 0, ang), mat=m_steel, group=basin_objs)
        add_box(f"InnerRingGlow_{k}", (seg_len - 0.10, 0.14, 0.05), (mx, my, 0.026), rot=(0, 0, ang), mat=m_cyan, group=basin_objs)

    # 8 radial recessed floor energy conduit channels
    radial_dirs = [
        (36.5, 22.0),
        (36.5, -22.0),
        (-36.5, 22.0),
        (-36.5, -22.0),
        (25.0, 0.0),
        (-25.0, 0.0),
        (0.0, 21.5),
        (0.0, -21.5),
    ]
    for idx, (ex, ey) in enumerate(radial_dirs):
        dist = math.hypot(ex, ey)
        ux, uy = ex / dist, ey / dist
        r_start = 4.2
        r_end = dist - 0.5
        c_len = r_end - r_start
        rm = 0.5 * (r_start + r_end)
        ang = math.atan2(-uy, ux)
        add_box(f"ConduitFrame_{idx}", (c_len, 0.72, 0.036), (ux * rm, uy * rm, 0.018), rot=(0, 0, ang), mat=m_steel, group=basin_objs)
        add_box(f"ConduitGlow_{idx}", (c_len - 0.2, 0.15, 0.048), (ux * rm, uy * rm, 0.024), rot=(0, 0, ang), mat=m_cyan, group=basin_objs)
        for b_i in range(6):
            rb = r_start + c_len * (0.10 + b_i * 0.16)
            add_box(f"ConduitBridge_{idx}_{b_i}", (0.34, 0.78, 0.06), (ux * rb, uy * rb, 0.03), rot=(0, 0, ang), mat=m_trim, bevel=0.01, group=basin_objs)

    # 3. Hero Central Fractured Orbital Relay Core at (0, 0) (obstacle radius <= 4.2)
    add_cyl("Relay_PedestalLo", 4.18, 3.70, 0.52, 8, (0, 0, 0.26), mat=m_concrete, group=basin_objs)
    add_cyl("Relay_PedestalMid", 3.50, 2.98, 0.56, 8, (0, 0, 0.78), mat=m_steel, group=basin_objs)
    add_cyl("Relay_EmitterRing", 2.82, 2.66, 0.12, 16, (0, 0, 1.12), mat=m_cyan, group=basin_objs)
    add_cyl("Relay_EmitterCap", 2.48, 2.06, 0.36, 8, (0, 0, 1.34), mat=m_obsidian, group=basin_objs)

    for k in range(8):
        ang = (math.pi * 2.0 * k) / 8.0
        add_box(f"Relay_Rib_{k}", (0.90, 0.44, 1.05), (math.cos(ang) * 3.42, math.sin(ang) * 3.42, 0.58), rot=(0, 0.28, ang), mat=m_trim, bevel=0.04, group=basin_objs)
    for k in range(4):
        ang = (math.pi * 2.0 * k) / 4.0 + math.pi * 0.25
        cx, cy = math.cos(ang), math.sin(ang)
        add_box(f"Relay_ClawLo_{k}", (0.58, 0.65, 1.60), (cx * 2.75, cy * 2.75, 1.68), rot=(0, -0.32, ang), mat=m_steel, bevel=0.04, group=basin_objs)
        add_box(f"Relay_ClawHi_{k}", (0.44, 0.48, 1.40), (cx * 2.94, cy * 2.94, 2.80), rot=(0, 0.36, ang), mat=m_trim, bevel=0.03, group=basin_objs)
        add_box(f"Relay_ClawTip_{k}", (0.20, 0.28, 0.38), (cx * 2.55, cy * 2.55, 3.32), rot=(0, 0.36, ang), mat=m_cyan, group=basin_objs)

    relay_float = bpy.data.objects.new("RelayCore_Float", None)
    relay_float.location = (0, 0, 3.45)
    bpy.context.collection.objects.link(relay_float)
    add_sphere("RelayCore_Orb", 1.02, (0, 0, 0), mat=m_cyan, segs=18, rings=12, parent=relay_float)

    create_craggy_monolith("RelayMonolith_L", (0.76, 0.96, 2.75), (-1.22, 0.12, 0.45), (0.08, 0.24, 0.26), seed=17, mat=m_relay_obs, parent=relay_float)
    create_craggy_monolith("RelayMonolith_R", (0.72, 0.90, 2.65), (1.18, -0.10, 0.38), (-0.08, -0.26, -0.32), seed=43, mat=m_relay_obs, parent=relay_float)
    create_craggy_monolith("RelayMonolith_C", (0.48, 0.54, 1.85), (0.05, 0.92, 1.05), (0.22, 0.08, 0.90), seed=79, mat=m_relay_obs, parent=relay_float)
    for k in range(14):
        ang = (math.pi * 2.0 * k) / 14.0 + 0.15
        r = 1.40 + (k % 3) * 0.30
        z_off = -1.05 + (k % 5) * 0.56
        create_craggy_monolith(
            f"RelayShard_{k}",
            (0.32 + (k % 2) * 0.12, 0.24, 0.78 + (k % 3) * 0.36),
            (math.cos(ang) * r, math.sin(ang) * r, z_off),
            (0.24 * math.sin(ang), -0.24 * math.cos(ang), ang),
            seed=101 + k * 19,
            mat=m_relay_obs,
            parent=relay_float,
        )

    relay_arcs = bpy.data.objects.new("RelayCore_Arcs", None)
    relay_arcs.location = (0, 0, 3.45)
    bpy.context.collection.objects.link(relay_arcs)
    for k in range(18):
        ang = (math.pi * 2.0 * k) / 18.0
        if k < 6:
            p0 = (math.cos(ang + 0.78) * 2.45, math.sin(ang + 0.78) * 2.45, -0.1)
            p1 = (math.cos(ang + 0.4) * 0.65, math.sin(ang + 0.4) * 0.65, 0.22)
        elif k < 13:
            a2 = ang + 0.95
            p0 = (math.cos(ang) * 1.45, math.sin(ang) * 1.45, -0.75 + (k % 3) * 0.48)
            p1 = (math.cos(a2) * 1.50, math.sin(a2) * 1.50, 0.75 + (k % 2) * 0.60)
        else:
            p0 = (math.cos(ang) * 0.48, math.sin(ang) * 0.48, 0.65)
            p1 = (math.cos(ang + 0.3) * 0.36, math.sin(ang + 0.3) * 0.36, 3.85 + (k % 3) * 0.85)
        create_lightning_arc(f"RelayArc_{k}", p0, p1, seed=211 + k * 31, mat=m_arc, thickness=0.048, parent=relay_arcs)

    # 4. Flanking Armored Relay Junction Pylons at (0, ±24) (radius <= 2.4)
    for py in (-24.0, 24.0):
        add_cyl(f"PylonPlinth_{py}", 2.30, 2.00, 0.52, 8, (0, py, 0.26), mat=m_concrete, group=basin_objs)
        add_cyl(f"PylonBody_{py}", 1.52, 1.25, 2.85, 8, (0, py, 1.92), mat=m_steel, group=basin_objs)
        add_cyl(f"PylonCap_{py}", 1.60, 1.15, 0.48, 8, (0, py, 3.55), mat=m_trim, group=basin_objs)
        for k in range(4):
            ang = math.pi * 0.25 + k * math.pi * 0.5
            bx, by = math.cos(ang) * 1.42, py + math.sin(ang) * 1.42
            add_box(f"PylonButtress_{py}_{k}", (0.36, 0.36, 3.00), (bx, by, 1.95), rot=(0, 0, ang), mat=m_trim, bevel=0.03, group=basin_objs)
            sx_s, sy_s = math.cos(ang + math.pi * 0.25) * 1.32, py + math.sin(ang + math.pi * 0.25) * 1.32
            add_box(f"PylonSlit_{py}_{k}", (0.08, 0.10, 1.60), (sx_s, sy_s, 1.95), rot=(0, 0, ang + math.pi * 0.25), mat=m_cyan, group=basin_objs)
        add_beam(f"PylonMast_{py}", (0, py, 3.75), (0, py, 5.45), 0.14, m_steel, group=basin_objs)
        add_sphere(f"PylonTip_{py}", 0.14, (0, py, 5.52), mat=m_cyan, segs=8, rings=6, group=basin_objs)

    # 4 Diagonal Basalt Tactical Cover Pillars at (±20, ±14) (obstacle radius 2.0)
    for (ox, oy) in [(-20.0, -14.0), (-20.0, 14.0), (20.0, -14.0), (20.0, 14.0)]:
        create_rock_cluster(f"BasinCoverRock_{ox}_{oy}", (ox, oy, 1.15), (1.70, 1.70, 1.85), int(abs(ox) + abs(oy)), m_rock, group=basin_objs)

    # 5. Four Elevated Armored Bridge Decks (top surface matches exact terrain_height_sim 0..2.4)
    ramp_slope = math.atan2(2.4, 6.0)
    deck_len = math.hypot(6.0, 2.4) + 0.65
    for sx in (-1, 1):
        tilt = -ramp_slope * sx
        cos_t = math.cos(ramp_slope)
        for ry in (-23.0, 23.0):
            # Solid steel-grate bridge deck spanning the recessed gorge (top flush with ramp height)
            add_box(
                f"RampBridgeSlab_{sx}_{ry}",
                (deck_len, 10.1, 0.44),
                (sx * 41.0, ry, 1.2 - 0.22 * cos_t),
                rot=(0, tilt, 0),
                mat=m_ramp,
                bevel=0.03,
                group=ramp_deck_objs,
            )
            # Under-bridge concrete abutment piers + steel trusses descending into chasm (-5.5)
            for pier_x, top_z in [(sx * 38.4, -0.2), (sx * 43.6, 2.15)]:
                for py_off in (-4.4, 0.0, 4.4):
                    add_box(f"BridgePier_{sx}_{ry}_{pier_x}_{py_off}", (1.15, 1.15, top_z + 5.8), (pier_x, ry + py_off, 0.5 * (top_z - 5.8)), mat=m_concrete, bevel=0.04, group=ramp_objs)
            for cross_x in (39.6, 42.4):
                cx = sx * cross_x
                cz = 2.4 * ((cross_x - 38.0) / 6.0) - 0.6
                add_beam(f"BridgeTrussA_{sx}_{ry}_{cross_x}", (cx, ry - 4.4, cz), (cx, ry + 4.4, cz - 3.6), 0.22, m_steel, group=ramp_objs)
                add_beam(f"BridgeTrussB_{sx}_{ry}_{cross_x}", (cx, ry + 4.4, cz), (cx, ry - 4.4, cz - 3.6), 0.22, m_steel, group=ramp_objs)

            for lane_y in (-2.0, 2.0):
                add_box(f"RampLane_{sx}_{ry}_{lane_y}", (deck_len - 0.2, 0.20, 0.04), (sx * 41.0, ry + lane_y, 1.21), rot=(0, tilt, 0), mat=m_steel, group=ramp_objs)
            for edge in (-5.15, 5.15):
                ey = ry + edge
                add_box(f"RampGirder_{sx}_{ry}_{edge}", (deck_len + 0.15, 0.50, 0.52), (sx * 41.0, ey, 1.26), rot=(0, tilt, 0), mat=m_steel, bevel=0.03, group=ramp_objs)
                for r_h in (0.40, 0.72):
                    add_box(f"RampRail_{sx}_{ry}_{edge}_{r_h}", (deck_len, 0.09, 0.08), (sx * 41.0, ey, 1.32 + r_h), rot=(0, tilt, 0), mat=m_trim, group=ramp_objs)
                for p_i in range(7):
                    t = p_i / 6.0
                    px = sx * (38.1 + t * 5.8)
                    pz = t * 2.4
                    add_box(f"RampPost_{sx}_{ry}_{edge}_{p_i}", (0.14, 0.14, 0.80), (px, ey, pz + 0.44), mat=m_steel, group=ramp_objs)
                for end_x, end_z in [(sx * 38.05, 0.0), (sx * 43.95, 2.4)]:
                    add_box(f"RampLampPost_{sx}_{ry}_{edge}_{end_x}", (0.22, 0.22, 1.05), (end_x, ey, end_z + 0.52), mat=m_steel, bevel=0.02, group=ramp_objs)
                    add_sphere(f"RampLampBulb_{sx}_{ry}_{edge}_{end_x}", 0.10, (end_x, ey, end_z + 1.10), mat=m_amber, segs=8, rings=6, group=ramp_objs)

    # 6. West/East Main Base Plateaus: Fortified Parapets, Hangars, Cranes, Containers & Props
    for sx in (-1, 1):
        parapet_spans = [(-56.0, -28.4), (-17.6, 17.6), (28.4, 56.0)]
        for sp_i, (y0, y1) in enumerate(parapet_spans):
            ym = 0.5 * (y0 + y1)
            ylen = y1 - y0
            px = sx * 43.7
            add_box(f"ParapetWall_{sx}_{sp_i}", (0.72, ylen, 0.88), (px, ym, 2.78), mat=m_concrete, bevel=0.05, group=plateau_objs)
            add_box(f"ParapetCap_{sx}_{sp_i}", (0.82, ylen + 0.12, 0.12), (px, ym, 3.24), mat=m_steel, bevel=0.02, group=plateau_objs)
            add_box(f"ParapetRail_{sx}_{sp_i}", (0.10, ylen, 0.09), (px + sx * 0.24, ym, 3.54), mat=m_trim, group=plateau_objs)

            steps = max(3, int(round(ylen / 7.5)) + 1)
            for b_i in range(steps):
                by = y0 + 0.6 + (ylen - 1.2) * (b_i / max(1, steps - 1))
                add_box(f"CliffButtress_{sx}_{sp_i}_{b_i}", (1.10, 0.68, 3.15), (px - sx * 0.44, by, 1.48), mat=m_concrete, bevel=0.05, group=plateau_objs)
                add_box(f"ParapetPost_{sx}_{sp_i}_{b_i}", (0.20, 0.20, 0.68), (px, by, 3.52), mat=m_steel, group=plateau_objs)
                add_sphere(f"ParapetBulb_{sx}_{sp_i}_{b_i}", 0.095, (px, by, 3.90), mat=m_amber, segs=8, rings=6, group=plateau_objs)

        add_box(f"RearCurb_{sx}", (0.70, 113.0, 0.56), (sx * 78.2, 0.0, 2.68), mat=m_concrete, bevel=0.04, group=plateau_objs)
        for sy in (-1, 1):
            add_box(f"SideCurb_{sx}_{sy}", (34.5, 0.70, 0.56), (sx * 61.0, sy * 56.5, 2.68), mat=m_concrete, bevel=0.04, group=plateau_objs)

        hangar_spots = [(sx * 76.5, -36.0), (sx * 76.5, 36.0), (sx * 77.0, 0.0)]
        for h_i, (hx, hy) in enumerate(hangar_spots):
            add_box(f"HangarHull_{sx}_{h_i}", (3.9, 5.8, 2.25), (hx, hy, 3.50), mat=m_concrete, bevel=0.10, group=plateau_objs)
            add_box(f"HangarCap_{sx}_{h_i}", (3.3, 5.1, 0.60), (hx, hy, 4.82), mat=m_steel, bevel=0.06, group=plateau_objs)
            for r_i in range(4):
                ry_off = hy - 1.85 + r_i * 1.24
                add_box(f"HangarRib_{sx}_{h_i}_{r_i}", (4.15, 0.38, 2.45), (hx, ry_off, 3.60), mat=m_trim, bevel=0.04, group=plateau_objs)
            door_x = hx - sx * 1.92
            add_box(f"HangarDoorFrame_{sx}_{h_i}", (0.34, 2.9, 1.60), (door_x, hy, 3.18), mat=m_steel, bevel=0.04, group=plateau_objs)
            add_box(f"HangarDoor_{sx}_{h_i}", (0.16, 2.4, 1.32), (door_x + sx * 0.04, hy, 3.06), mat=m_obsidian, group=plateau_objs)
            add_box(f"HangarLintels_{sx}_{h_i}", (0.18, 2.4, 0.14), (door_x - sx * 0.08, hy, 3.82), mat=m_amber, group=plateau_objs)
            for s_y in (-1.60, 1.60):
                add_sphere(f"HangarSconce_{sx}_{h_i}_{s_y}", 0.09, (door_x - sx * 0.16, hy + s_y, 3.76), mat=m_amber, segs=8, rings=6, group=plateau_objs)

        for c_i, cy in enumerate((-20.0, 20.0)):
            build_gantry_crane(f"{sx}_{c_i}", sx * 75.2, cy, sx, m_steel, m_trim, m_amber, plateau_objs)

        for sy in (-1, 1):
            cx_c, cy_c = sx * 73.5, sy * 46.0
            add_box(f"Container_{sx}_{sy}", (2.4, 1.25, 1.15), (cx_c, cy_c, 2.95), rot=(0, 0, 0.18 * sx * sy), mat=m_steel, bevel=0.04, group=plateau_objs)
            for rib_k in range(4):
                rx = cx_c + (-0.85 + rib_k * 0.55)
                add_box(f"ContainerRib_{sx}_{sy}_{rib_k}", (0.11, 1.32, 1.18), (rx, cy_c, 2.95), rot=(0, 0, 0.18 * sx * sy), mat=m_trim, group=plateau_objs)
            add_box(f"CrateA_{sx}_{sy}", (1.05, 0.95, 0.78), (sx * 70.0, sy * 48.0, 2.78), rot=(0, 0, -0.22), mat=m_trim, bevel=0.04, group=plateau_objs)
            add_box(f"CrateB_{sx}_{sy}", (0.78, 0.78, 0.60), (sx * 68.5, sy * 49.0, 2.70), rot=(0, 0, 0.35), mat=m_concrete, bevel=0.03, group=plateau_objs)
            add_cyl(f"DrumA_{sx}_{sy}", 0.26, 0.26, 0.76, 10, (sx * 74.0, sy * 15.0, 2.78), mat=m_trim, group=plateau_objs)
            add_cyl(f"DrumB_{sx}_{sy}", 0.26, 0.26, 0.76, 10, (sx * 74.5, sy * 14.3, 2.78), mat=m_steel, group=plateau_objs)
            add_box(f"Barrier_{sx}_{sy}", (0.52, 2.2, 0.56), (sx * 54.0, sy * 48.0, 2.68), rot=(0, 0, 0.4 * sy * sx), mat=m_concrete, bevel=0.05, group=plateau_objs)

    # 7. Columnar Fractured Volcanic Basalt Cliff Walls & Gorge Flanks
    interior_cliffs = [
        (-41.0, -52.0, (2.3, 3.1, 2.1), 11),
        (-41.2, -38.0, (2.5, 3.4, 2.2), 23),
        (-41.0, -30.2, (2.1, 2.2, 2.0), 29),
        (-41.0, -15.6, (2.1, 2.2, 2.0), 33),
        (-41.0, -6.5, (2.2, 2.8, 2.1), 37),
        (-41.1, 6.5, (2.2, 2.8, 2.1), 41),
        (-41.0, 15.6, (2.1, 2.2, 2.0), 47),
        (-41.0, 30.2, (2.1, 2.2, 2.0), 51),
        (-41.2, 38.0, (2.5, 3.4, 2.2), 53),
        (-41.0, 52.0, (2.3, 3.1, 2.1), 67),
        (41.0, -52.0, (2.3, 3.1, 2.1), 73),
        (41.2, -38.0, (2.5, 3.4, 2.2), 89),
        (41.0, -30.2, (2.1, 2.2, 2.0), 91),
        (41.0, -15.6, (2.1, 2.2, 2.0), 95),
        (41.0, -6.5, (2.2, 2.8, 2.1), 97),
        (41.1, 6.5, (2.2, 2.8, 2.1), 103),
        (41.0, 15.6, (2.1, 2.2, 2.0), 107),
        (41.0, 30.2, (2.1, 2.2, 2.0), 109),
        (41.2, 38.0, (2.5, 3.4, 2.2), 113),
        (41.0, 52.0, (2.3, 3.1, 2.1), 127),
        # Northern mesa cliff faces & outer canyon outcrops
        (-28.0, -63.5, (4.2, 3.2, 5.2), 131),
        (-52.0, -63.5, (4.5, 3.2, 5.4), 137),
        (28.0, -63.5, (4.2, 3.2, 5.2), 139),
        (52.0, -63.5, (4.5, 3.2, 5.4), 143),
        (-8.0, -55.0, (3.2, 2.4, 1.9), 141),
        (8.0, -55.0, (3.2, 2.4, 1.9), 153),
        (-8.0, 55.0, (3.0, 2.2, 1.6), 167),
        (8.0, 55.0, (3.0, 2.2, 1.6), 179),
    ]
    for idx, (rx, ry, sc, sd) in enumerate(interior_cliffs):
        z_place = 1.15 if ry > -60.0 else 4.8
        create_rock_cluster(f"CliffRock_{idx}", (rx, ry, z_place), sc, sd, m_rock, group=cliff_objs)

    # 8. Skyline Orbital Radar Dishes & Lattice Comms Towers on NW & NE Terraced Mesas
    nw_z = surrounding_terrain_height(-46.0, -70.0)
    ne_z = surrounding_terrain_height(46.0, -70.0)
    build_radar_station("NW_Main", -46.0, -70.0, nw_z, 1, m_concrete, m_steel, m_trim, m_amber, skyline_objs)
    build_radar_station("NE_Main", 46.0, -70.0, ne_z, -1, m_concrete, m_steel, m_trim, m_amber, skyline_objs)

    for side, sx in [("W", -1), ("E", 1)]:
        t_z = surrounding_terrain_height(sx * 64.0, -68.0)
        build_lattice_tower(f"MesaTower_{side}", sx * 64.0, -68.0, t_z - 0.1, 8.2, m_steel, m_trim, m_amber, skyline_objs)
        on_z = surrounding_terrain_height(sx * 86.0, -52.0)
        os_z = surrounding_terrain_height(sx * 86.0, 32.0)
        build_lattice_tower(f"OuterTowerN_{side}", sx * 86.0, -52.0, on_z - 0.1, 8.6, m_steel, m_trim, m_amber, skyline_objs)
        build_lattice_tower(f"OuterTowerS_{side}", sx * 86.0, 32.0, os_z - 0.1, 7.2, m_steel, m_trim, m_amber, skyline_objs)
        sd_z = surrounding_terrain_height(sx * 34.0, -70.0)
        add_cyl(f"SecDishPed_{side}", 0.85, 0.65, 1.7, 8, (sx * 34.0, -70.0, sd_z + 0.75), mat=m_steel, group=skyline_objs)
        add_cyl(f"SecDishBowl_{side}", 0.12, 1.65, 0.42, 12, (sx * 34.0, -70.0, sd_z + 1.85), rot=(0.55, -0.35 * sx, 0), mat=m_trim, group=skyline_objs)

    # Batch static mesh groups cleanly
    arch_objs = [
        join_group("Sector09_BasinArch", basin_objs),
        join_group("Sector09_RampDeck", ramp_deck_objs),
        join_group("Sector09_Ramps", ramp_objs),
        join_group("Sector09_PlateauProps", plateau_objs),
        join_group("Sector09_Cliffs", cliff_objs),
        join_group("Sector09_Skyline", skyline_objs),
    ]
    arch_objs = [o for o in arch_objs if o is not None]

    # Add non-overlapping LightMap UV2 to all static architecture meshes
    add_uv2_atlas(arch_objs)

    # Bake Cycles AO & Multi-Light GI Lightmaps
    temp_lights = []
    setup_cycles_lighting(temp_lights)
    bake_ao_pass(terrain_obj, arch_objs)
    bake_lightmap_pass(terrain_obj, arch_objs)
    render_preview()

    # Cleanup temporary lights before exporting clean glTF
    for lo in temp_lights:
        ldata = lo.data
        bpy.data.objects.remove(lo, do_unlink=True)
        bpy.data.lights.remove(ldata)

    # Ensure primary UVMap is active & active_render for glTF export (TEXCOORD_0 = UVMap, TEXCOORD_1 = LightMap)
    for o in [terrain_obj] + arch_objs:
        if "UVMap" in o.data.uv_layers:
            o.data.uv_layers["UVMap"].active = True
            o.data.uv_layers["UVMap"].active_render = True

    path = os.path.join(OUT_DIR, "sector09.glb")
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
    )
    print(f"Exported {path} ({os.path.getsize(path)} bytes)")

    for dst in [
        os.path.join(REPO_ROOT, "web-client", "public", "assets", "levels", "sector09.glb"),
        os.path.join(REPO_ROOT, "unreal-client", "Content", "Levels", "sector09.glb"),
        os.path.join(REPO_ROOT, "unity-client", "Assets", "Levels", "sector09.glb"),
    ]:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(path, dst)
        print(f"Copied -> {dst}")


if __name__ == "__main__":
    build_sector09()
