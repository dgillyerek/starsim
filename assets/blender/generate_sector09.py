import math
import os
import bpy
import bmesh
from mathutils import Euler, Vector

OUT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "levels"))
os.makedirs(OUT_DIR, exist_ok=True)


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
    """Extended volcanic canyon & mesa height outside playable arena (|x|>80 or |y|>60)."""
    ax = abs(x)
    ay = abs(y)
    base_h = terrain_height_sim(x, y)

    # Playable core matches terrain.rs strictly everywhere units/buildings/resources exist
    if ax <= 80.0 and ay <= 60.0:
        return base_h

    # Blend edge right outside playable zone
    ex = max(0.0, ax - 80.0)
    ey_north = max(0.0, -60.0 - y)
    ey_south = max(0.0, y - 60.0)
    out_t = smoothstep(0.0, 5.0, max(ex, ey_north, ey_south))

    # Central canyon pass running north along |x| < 18.0
    pass_factor = 1.0 - smoothstep(10.0, 24.0, ax)

    # North and NW/NE flat-topped terraced basalt mesas (clean summit at z=10.5 for radar stations)
    north_mesa = 0.0
    if y < -60.0:
        ny = smoothstep(-61.5, -70.0, y)
        radar_plateau_w = smoothstep(28.0, 38.0, ax) * smoothstep(-64.0, -68.0, y)
        raw_m = 10.5 + fbm2(x * 0.08 + 3.1, y * 0.08 - 1.7, 4) * 3.0
        terraced = round(raw_m * 1.2) / 1.2
        mesa_h = terraced * (1.0 - radar_plateau_w) + 10.5 * radar_plateau_w
        north_mesa = (2.4 * (1.0 - ny) + mesa_h * ny) * (1.0 - 0.85 * pass_factor)

    # Far West & East outer canyon rims behind plateaus
    side_rim = 0.0
    if ax > 80.0:
        sx = smoothstep(81.0, 96.0, ax)
        rim_n = 5.5 + fbm2(x * 0.08 - 4.0, y * 0.08 + 2.0, 4) * 2.4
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
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = mid
    obj.rotation_euler = quat.to_euler("XYZ")
    obj.data.materials.append(mat)
    return register_obj(obj, group, parent)


def create_rock_cluster(name, loc_sim, scale_xyz, seed, mat, subdivs=3, group=None):
    """Sculpt angular stratified volcanic basalt cliff formation."""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdivs, radius=1.0)
    for v in bm.verts:
        # Stratified horizontal basalt ledges + jagged vertical fracture planes
        strata = math.sin(v.co.z * 9.0 + seed) * 0.16
        ridges = (
            abs(math.sin(v.co.x * 3.1 + seed * 1.1)) * 0.28
            + abs(math.cos(v.co.y * 3.6 - seed * 0.7)) * 0.24
        )
        crag = fbm2(v.co.x * 2.8 + seed, v.co.y * 2.8 - seed, 3) * 0.32
        factor = 0.78 + ridges + strata + crag
        v.co.x *= scale_xyz[0] * factor
        v.co.y *= scale_xyz[1] * factor
        v.co.z *= scale_xyz[2] * (0.95 + strata * 0.75 + crag * 0.35)
        # Step flat basalt shelves near top
        if v.co.z > 0.72 * scale_xyz[2]:
            v.co.z = 0.72 * scale_xyz[2] + (v.co.z - 0.72 * scale_xyz[2]) * 0.22
        if v.co.z < -0.32 * scale_xyz[2]:
            v.co.z = -0.32 * scale_xyz[2]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_box_uvs(bm, 0.22)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (loc_sim[0], -loc_sim[1], loc_sim[2])
    obj.rotation_euler = Euler((0.0, 0.0, (seed % 9) * 0.38), "XYZ")
    obj.data.materials.append(mat)
    return register_obj(obj, group, None)


def create_craggy_monolith(name, scale_xyz, loc_local, rot, seed, mat, parent=None, group=None):
    """Sculpt angular fractured obsidian monolith shell for central Relay Core."""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    for v in bm.verts:
        taper = 1.0 - 0.55 * max(0.0, v.co.z)
        chisel = (
            math.sin(v.co.x * 5.2 + seed) * 0.24
            + math.cos(v.co.y * 4.7 - seed * 1.4) * 0.22
            + math.sin(v.co.z * 6.3 + seed * 0.5) * 0.16
        )
        v.co.x *= scale_xyz[0] * taper * (0.85 + abs(chisel))
        v.co.y *= scale_xyz[1] * taper * (0.85 + abs(chisel))
        v.co.z *= scale_xyz[2] * (1.0 + chisel * 0.2)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc_local
    obj.rotation_euler = Euler(rot, "XYZ")
    obj.data.materials.append(mat)
    return register_obj(obj, group, parent)


def create_lightning_arc(name, p0_local, p1_local, seed, mat, thickness=0.036, segs=7, parent=None):
    """Build a jagged multi-segment electric lightning bolt mesh."""
    a = Vector(p0_local)
    b = Vector(p1_local)
    pts = [a]
    for i in range(1, segs):
        t = i / segs
        base = a.lerp(b, t)
        envelope = math.sin(t * math.pi)
        jx = math.sin(i * 4.7 + seed * 1.9) * 0.24 * envelope
        jy = math.cos(i * 5.3 - seed * 2.3) * 0.24 * envelope
        jz = math.sin(i * 3.9 + seed * 0.8) * 0.16 * envelope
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
        verts = ret["verts"]
        for v in verts:
            v.co.x *= thickness
            v.co.y *= thickness
            v.co.z *= length * 1.08
            v.co = quat @ v.co + mid
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    return register_obj(obj, None, parent)


def build_terrain_mesh(mats):
    # mats: [0: BasinDeck, 1: PlateauPlate, 2: RampGrate, 3: BasaltCliff, 4: DirtGround]
    nx, ny = 208, 160
    x_min, x_max = -104.0, 104.0
    y_min, y_max = -82.0, 82.0

    mesh = bpy.data.meshes.new("Sector09_TerrainMesh")
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    grid = []
    for j in range(ny + 1):
        row = []
        y_sim = y_min + (y_max - y_min) * (j / ny)
        for i in range(nx + 1):
            x_sim = x_min + (x_max - x_min) * (i / nx)
            h = surrounding_terrain_height(x_sim, y_sim)

            # Displace steep non-walkable interior cliff faces (|x| in (39.0, 43.2) outside ramps)
            ax = abs(x_sim)
            ay = abs(y_sim)
            in_ramp = 17.8 <= ay <= 28.2
            in_playable = ax <= 80.0 and ay <= 60.0
            if in_playable and (39.0 <= ax <= 43.2) and not in_ramp:
                strata = fbm2(x_sim * 0.75, y_sim * 0.65, 3) * 0.24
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
                (x0 * 0.10, y0 * 0.10),
                (x1 * 0.10, y0 * 0.10),
                (x1 * 0.10, y1 * 0.10),
                (x0 * 0.10, y1 * 0.10),
            ]
            for loop, uv in zip(face.loops, uvs):
                loop[uv_layer].uv = uv

            avg_h = 0.25 * (h00 + h10 + h11 + h01)
            max_dh = max(h00, h10, h11, h01) - min(h00, h10, h11, h01)
            mid_x = 0.5 * (x0 + x1)
            mid_y = 0.5 * (y0 + y1)
            ax = abs(mid_x)
            ay = abs(mid_y)
            oct_d = max(ax * 0.96, ay * 0.88, (ax + ay) * 0.66)
            in_exp = (abs(ax - 24.0) <= 9.0) and (abs(ay - 44.0) <= 8.5)

            if max_dh > 0.34:
                face.material_index = 3  # BasaltCliff
            elif 37.8 <= ax <= 44.2 and 17.8 <= ay <= 28.2:
                face.material_index = 2  # RampGrate
            elif 44.0 <= ax <= 78.5 and ay <= 56.5:
                face.material_index = 1  # PlateauPlate
            elif in_exp:
                face.material_index = 1  # Natural expansion pad plate
            elif ax <= 38.0 and oct_d <= 28.0 and ay <= 28.0:
                face.material_index = 0  # BasinDeck (central octagonal platform)
            elif ax <= 38.0 and 17.6 <= ay <= 28.4:
                face.material_index = 0  # BasinDeck approach lanes to ramps
            elif avg_h > 3.6:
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
    mast_h = 4.6
    half_w = 0.42
    # 4 corner column legs
    corners = [(-half_w, -half_w), (half_w, -half_w), (half_w, half_w), (-half_w, half_w)]
    for ox, oy in corners:
        add_beam(
            f"CraneLeg_{idx}_{ox}_{oy}",
            (cx + ox, cy + oy, z0),
            (cx + ox, cy + oy, z0 + mast_h),
            0.09,
            m_steel,
            group=group,
        )
    # Horizontal & X-bracing tiers on all 4 faces
    tiers = [z0 + 0.15, z0 + 1.3, z0 + 2.45, z0 + 3.6, z0 + mast_h]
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

    # Pedestal & operator cab
    add_box(f"CraneBase_{idx}", (1.25, 1.25, 0.28), (cx, cy, z0 + 0.14), mat=m_steel, bevel=0.04, group=group)
    add_box(
        f"CraneCab_{idx}",
        (0.95, 0.85, 0.85),
        (cx - side_sign * 0.55, cy + 0.35, z0 + mast_h + 0.25),
        mat=m_trim,
        bevel=0.05,
        group=group,
    )
    # Counterweight & spire
    add_box(
        f"CraneCW_{idx}",
        (1.1, 0.9, 0.65),
        (cx + side_sign * 1.15, cy, z0 + mast_h + 0.35),
        mat=m_steel,
        bevel=0.04,
        group=group,
    )
    spire_top = (cx, cy, z0 + mast_h + 1.55)
    add_beam(f"CraneSpire_{idx}", (cx, cy, z0 + mast_h), spire_top, 0.09, m_trim, group=group)

    # Angled open-truss jib boom extending inward over landing bay
    jib_len = 4.6
    jib_end = (cx - side_sign * jib_len, cy, z0 + mast_h + 1.05)
    jib_start = (cx + side_sign * 1.4, cy, z0 + mast_h + 0.35)
    for oy in (-0.24, 0.24):
        add_beam(
            f"CraneBoomLo_{idx}_{oy}",
            (jib_start[0], jib_start[1] + oy, jib_start[2]),
            (jib_end[0], jib_end[1] + oy, jib_end[2]),
            0.065,
            m_steel,
            group=group,
        )
    add_beam(
        f"CraneBoomTop_{idx}",
        (jib_start[0], jib_start[1], jib_start[2] + 0.42),
        (jib_end[0], jib_end[1], jib_end[2] + 0.34),
        0.06,
        m_trim,
        group=group,
    )
    # Truss struts along boom
    for s in range(6):
        t = s / 5.0
        bx = jib_start[0] + (jib_end[0] - jib_start[0]) * t
        bz = jib_start[2] + (jib_end[2] - jib_start[2]) * t
        add_beam(f"CraneJibV_{idx}_{s}", (bx, cy - 0.24, bz), (bx, cy, bz + 0.38), 0.04, m_trim, group=group)
        add_beam(f"CraneJibV2_{idx}_{s}", (bx, cy + 0.24, bz), (bx, cy, bz + 0.38), 0.04, m_trim, group=group)

    # Stay cables from spire top to boom tip & counterweight
    add_beam(f"CraneStayA_{idx}", spire_top, (jib_end[0], cy, jib_end[2] + 0.30), 0.032, m_trim, group=group)
    add_beam(f"CraneStayB_{idx}", spire_top, (cx + side_sign * 1.4, cy, z0 + mast_h + 0.60), 0.032, m_trim, group=group)

    # Suspended cable + hook block + tiny beacon light
    hook_x = jib_end[0] + side_sign * 0.65
    hook_z = jib_end[2] - 1.75
    add_beam(f"CraneCable_{idx}", (hook_x, cy, jib_end[2]), (hook_x, cy, hook_z), 0.025, m_steel, group=group)
    add_box(f"CraneHook_{idx}", (0.34, 0.26, 0.32), (hook_x, cy, hook_z - 0.14), mat=m_trim, bevel=0.03, group=group)
    add_sphere(f"CraneBulb_{idx}", 0.08, (jib_end[0], cy, jib_end[2] - 0.06), mat=m_amber, segs=8, rings=6, group=group)


def build_radar_station(idx, cx, cy, z_base, aim_sign, m_concrete, m_steel, m_trim, group):
    """Build detailed parabolic orbital radar dish assembly on mesa."""
    add_cyl(f"RadarPlinth_{idx}", 2.2, 1.9, 0.9, 8, (cx, cy, z_base + 0.45), mat=m_concrete, group=group)
    add_cyl(f"RadarPedestal_{idx}", 1.15, 0.85, 2.1, 10, (cx, cy, z_base + 1.85), mat=m_steel, group=group)

    # Tilted parabolic dish built from stepped concentric rings + radial ribs
    dish_center = Vector((cx, -cy, z_base + 3.45))
    dish_rot = Euler((0.52, aim_sign * 0.28, -0.35 * aim_sign), "XYZ")
    dish_mat_rot = dish_rot.to_matrix()

    for ring_idx, (r_in, r_out, z_off, h_seg) in enumerate(
        [(0.1, 0.95, 0.0, 0.22), (0.90, 1.85, 0.28, 0.24), (1.80, 2.65, 0.72, 0.22)]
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
    # 3-strut feed horn tripod
    focal = dish_center + dish_mat_rot @ Vector((0, 0, 2.35))
    for k in range(3):
        ang = (math.pi * 2.0 * k) / 3.0
        rim = dish_center + dish_mat_rot @ Vector((math.cos(ang) * 2.35, math.sin(ang) * 2.35, 0.78))
        add_beam(
            f"DishStrut_{idx}_{k}",
            (rim.x, -rim.y, rim.z),
            (focal.x, -focal.y, focal.z),
            0.07,
            m_steel,
            group=group,
        )
    add_cyl(
        f"DishFeed_{idx}",
        0.22,
        0.12,
        0.48,
        8,
        (focal.x, -focal.y, focal.z),
        rot=dish_rot,
        mat=m_trim,
        group=group,
    )


def build_lattice_tower(idx, cx, cy, z_base, height, m_steel, m_trim, group):
    """Build tapered open-lattice comms tower with crossbars."""
    b_w = 0.85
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
                0.08,
                m_steel,
                group=group,
            )
        for a, b in [(0, 1), (1, 2), (2, 3), (3, 0)]:
            p0 = (cx + corners[a][0] * w0, cy + corners[a][1] * w0, z0)
            p1 = (cx + corners[b][0] * w0, cy + corners[b][1] * w0, z0)
            p2 = (cx + corners[b][0] * w1, cy + corners[b][1] * w1, z1)
            add_beam(f"TowerH_{idx}_{t_i}_{a}", p0, p1, 0.055, m_trim, group=group)
            add_beam(f"TowerD_{idx}_{t_i}_{a}", p0, p2, 0.045, m_trim, group=group)
    # Crossbar antenna array at top
    top_z = z_base + height
    add_beam(f"TowerCrossA_{idx}", (cx - 1.1, cy, top_z - 0.5), (cx + 1.1, cy, top_z - 0.5), 0.07, m_trim, group=group)
    add_beam(f"TowerCrossB_{idx}", (cx, cy - 0.9, top_z - 1.2), (cx, cy + 0.9, top_z - 1.2), 0.06, m_trim, group=group)
    add_beam(f"TowerSpire_{idx}", (cx, cy, top_z), (cx, cy, top_z + 1.4), 0.055, m_steel, group=group)


def build_sector09():
    clear_scene()

    # Materials (UE5-compatible material names + new matte/detail shaders)
    m_basin = make_mat("BasinDeck", (0.10, 0.115, 0.135), metallic=0.26, roughness=0.78)
    m_plateau = make_mat("PlateauPlate", (0.145, 0.155, 0.17), metallic=0.16, roughness=0.84)
    m_ramp = make_mat("RampGrate", (0.115, 0.125, 0.14), metallic=0.62, roughness=0.50)
    m_cliff = make_mat("BasaltCliff", (0.055, 0.058, 0.066), metallic=0.06, roughness=0.92)
    m_dirt = make_mat("DirtGround", (0.105, 0.095, 0.088), metallic=0.04, roughness=0.94)
    m_rock = make_mat("StructBasalt", (0.062, 0.065, 0.075), metallic=0.08, roughness=0.90)
    m_concrete = make_mat("StructConcrete", (0.175, 0.18, 0.19), metallic=0.08, roughness=0.86)
    m_steel = make_mat("StructSteel", (0.11, 0.12, 0.135), metallic=0.78, roughness=0.48)
    m_trim = make_mat("StructTrim", (0.21, 0.225, 0.245), metallic=0.66, roughness=0.42)
    m_obsidian = make_mat("StructObsidian", (0.04, 0.05, 0.068), metallic=0.36, roughness=0.34)
    m_stencil = make_mat("PadStencil", (0.45, 0.47, 0.50), metallic=0.05, roughness=0.88)
    m_cyan = make_mat(
        "GlowCyan",
        (0.12, 0.85, 1.0),
        metallic=0.1,
        roughness=0.15,
        emission=(0.18, 0.90, 1.0),
        emission_strength=2.2,
    )
    m_arc = make_mat(
        "RelayArc",
        (0.55, 0.96, 1.0),
        metallic=0.05,
        roughness=0.1,
        emission=(0.45, 0.95, 1.0),
        emission_strength=3.0,
    )
    m_amber = make_mat(
        "GlowAmber",
        (1.0, 0.68, 0.28),
        metallic=0.05,
        roughness=0.2,
        emission=(1.0, 0.60, 0.18),
        emission_strength=1.8,
    )

    # 1. Terrain mesh
    build_terrain_mesh([m_basin, m_plateau, m_ramp, m_cliff, m_dirt])

    basin_objs = []
    ramp_objs = []
    plateau_objs = []
    cliff_objs = []
    skyline_objs = []

    # 2. Central Octagonal Platform Perimeter Curbs & Recessed Floor Energy Conduits (z = 0.0)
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
        add_box(
            f"OctCurb_{k}",
            (seg_len + 0.4, 0.52, 0.12),
            (mx, my, 0.06),
            rot=(0, 0, ang),
            mat=m_concrete,
            bevel=0.03,
            group=basin_objs,
        )
        add_box(
            f"OctAbut_{k}",
            (1.1, 1.1, 0.20),
            (p0[0], p0[1], 0.10),
            rot=(0, 0, k * math.pi / 4.0),
            mat=m_steel,
            bevel=0.04,
            group=basin_objs,
        )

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
        add_box(f"InnerRingFrame_{k}", (seg_len, 0.44, 0.03), (mx, my, 0.015), rot=(0, 0, ang), mat=m_steel, group=basin_objs)
        add_box(f"InnerRingGlow_{k}", (seg_len - 0.12, 0.10, 0.042), (mx, my, 0.021), rot=(0, 0, ang), mat=m_cyan, group=basin_objs)

    # 8 radial recessed floor energy conduit channels (toward ramps, pylons & flanks)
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
        add_box(
            f"ConduitFrame_{idx}",
            (c_len, 0.65, 0.03),
            (ux * rm, uy * rm, 0.015),
            rot=(0, 0, ang),
            mat=m_steel,
            group=basin_objs,
        )
        add_box(
            f"ConduitGlow_{idx}",
            (c_len - 0.2, 0.12, 0.044),
            (ux * rm, uy * rm, 0.022),
            rot=(0, 0, ang),
            mat=m_cyan,
            group=basin_objs,
        )
        for b_i in range(6):
            rb = r_start + c_len * (0.10 + b_i * 0.16)
            add_box(
                f"ConduitBridge_{idx}_{b_i}",
                (0.32, 0.72, 0.055),
                (ux * rb, uy * rb, 0.028),
                rot=(0, 0, ang),
                mat=m_trim,
                bevel=0.01,
                group=basin_objs,
            )

    # 3. Hero Central Fractured Orbital Relay Core at (0, 0) (within obstacle radius 4.2)
    add_cyl("Relay_PedestalLo", 4.15, 3.65, 0.50, 8, (0, 0, 0.25), mat=m_concrete, group=basin_objs)
    add_cyl("Relay_PedestalMid", 3.45, 2.95, 0.54, 8, (0, 0, 0.76), mat=m_steel, group=basin_objs)
    add_cyl("Relay_EmitterRing", 2.75, 2.62, 0.10, 16, (0, 0, 1.08), mat=m_cyan, group=basin_objs)
    add_cyl("Relay_EmitterCap", 2.45, 2.05, 0.34, 8, (0, 0, 1.30), mat=m_obsidian, group=basin_objs)

    for k in range(8):
        ang = (math.pi * 2.0 * k) / 8.0
        add_box(
            f"Relay_Rib_{k}",
            (0.85, 0.42, 1.00),
            (math.cos(ang) * 3.4, math.sin(ang) * 3.4, 0.56),
            rot=(0, 0.28, ang),
            mat=m_trim,
            bevel=0.04,
            group=basin_objs,
        )
    for k in range(4):
        ang = (math.pi * 2.0 * k) / 4.0 + math.pi * 0.25
        cx, cy = math.cos(ang), math.sin(ang)
        add_box(
            f"Relay_ClawLo_{k}",
            (0.55, 0.62, 1.55),
            (cx * 2.75, cy * 2.75, 1.65),
            rot=(0, -0.32, ang),
            mat=m_steel,
            bevel=0.04,
            group=basin_objs,
        )
        add_box(
            f"Relay_ClawHi_{k}",
            (0.42, 0.46, 1.35),
            (cx * 2.92, cy * 2.92, 2.75),
            rot=(0, 0.36, ang),
            mat=m_trim,
            bevel=0.03,
            group=basin_objs,
        )
        add_box(
            f"Relay_ClawTip_{k}",
            (0.18, 0.25, 0.34),
            (cx * 2.55, cy * 2.55, 3.25),
            rot=(0, 0.36, ang),
            mat=m_cyan,
            group=basin_objs,
        )

    relay_float = bpy.data.objects.new("RelayCore_Float", None)
    relay_float.location = (0, 0, 3.45)
    bpy.context.collection.objects.link(relay_float)
    add_sphere("RelayCore_Orb", 0.96, (0, 0, 0), mat=m_cyan, segs=18, rings=12, parent=relay_float)

    create_craggy_monolith(
        "RelayMonolith_L",
        (0.72, 0.92, 2.45),
        (-1.18, 0.10, 0.42),
        (0.08, 0.22, 0.25),
        seed=17,
        mat=m_obsidian,
        parent=relay_float,
    )
    create_craggy_monolith(
        "RelayMonolith_R",
        (0.68, 0.86, 2.35),
        (1.14, -0.08, 0.35),
        (-0.08, -0.24, -0.30),
        seed=43,
        mat=m_obsidian,
        parent=relay_float,
    )
    for k in range(10):
        ang = (math.pi * 2.0 * k) / 10.0 + 0.15
        r = 1.40 + (k % 3) * 0.28
        z_off = -0.95 + (k % 5) * 0.52
        create_craggy_monolith(
            f"RelayShard_{k}",
            (0.32 + (k % 2) * 0.10, 0.26, 0.72 + (k % 3) * 0.34),
            (math.cos(ang) * r, math.sin(ang) * r, z_off),
            (0.22 * math.sin(ang), -0.22 * math.cos(ang), ang),
            seed=101 + k * 19,
            mat=m_obsidian,
            parent=relay_float,
        )

    relay_arcs = bpy.data.objects.new("RelayCore_Arcs", None)
    relay_arcs.location = (0, 0, 3.45)
    bpy.context.collection.objects.link(relay_arcs)
    for k in range(12):
        ang = (math.pi * 2.0 * k) / 12.0
        if k < 4:
            p0 = (math.cos(ang + 0.78) * 2.45, math.sin(ang + 0.78) * 2.45, -0.1)
            p1 = (math.cos(ang + 0.4) * 0.62, math.sin(ang + 0.4) * 0.62, 0.20)
        elif k < 9:
            a2 = ang + 0.9
            p0 = (math.cos(ang) * 1.42, math.sin(ang) * 1.42, -0.70 + (k % 3) * 0.45)
            p1 = (math.cos(a2) * 1.46, math.sin(a2) * 1.46, 0.70 + (k % 2) * 0.55)
        else:
            p0 = (math.cos(ang) * 0.46, math.sin(ang) * 0.46, 0.62)
            p1 = (math.cos(ang + 0.3) * 0.36, math.sin(ang + 0.3) * 0.36, 3.45 + (k % 2) * 0.85)
        create_lightning_arc(f"RelayArc_{k}", p0, p1, seed=211 + k * 31, mat=m_arc, thickness=0.045, parent=relay_arcs)

    # 4. Flanking Armored Relay Junction Pylons at (0, -24) and (0, +24) (radius <= 2.4)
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
        add_sphere(f"PylonTip_{py}", 0.13, (0, py, 5.52), mat=m_cyan, segs=8, rings=6, group=basin_objs)

    # 4 Diagonal Basalt Tactical Cover Pillars at (±20, ±14) (obstacle radius 2.0)
    for (ox, oy) in [(-20.0, -14.0), (-20.0, 14.0), (20.0, -14.0), (20.0, 14.0)]:
        create_rock_cluster(f"BasinCoverRock_{ox}_{oy}", (ox, oy, 1.15), (1.75, 1.75, 1.85), int(abs(ox) + abs(oy)), m_rock, subdivs=3, group=basin_objs)

    # 5. Four Detailed Wide Armored Bridge Ramps (|x| in [38.0, 44.0], |y| in [18.0, 28.0])
    ramp_slope = math.atan2(2.4, 6.0)
    for sx in (-1, 1):
        tilt = -ramp_slope * sx
        for ry in (-23.0, 23.0):
            for lane_y in (-2.0, 2.0):
                add_box(
                    f"RampLane_{sx}_{ry}_{lane_y}",
                    (6.45, 0.18, 0.04),
                    (sx * 41.0, ry + lane_y, 1.21),
                    rot=(0, tilt, 0),
                    mat=m_steel,
                    group=ramp_objs,
                )
            for edge in (-5.15, 5.15):
                ey = ry + edge
                add_box(
                    f"RampGirder_{sx}_{ry}_{edge}",
                    (6.65, 0.44, 0.38),
                    (sx * 41.0, ey, 1.32),
                    rot=(0, tilt, 0),
                    mat=m_steel,
                    bevel=0.03,
                    group=ramp_objs,
                )
                for r_h in (0.36, 0.68):
                    add_box(
                        f"RampRail_{sx}_{ry}_{edge}_{r_h}",
                        (6.55, 0.09, 0.08),
                        (sx * 41.0, ey, 1.32 + r_h),
                        rot=(0, tilt, 0),
                        mat=m_trim,
                        group=ramp_objs,
                    )
                for p_i in range(7):
                    t = p_i / 6.0
                    px = sx * (38.1 + t * 5.8)
                    pz = t * 2.4
                    add_box(
                        f"RampPost_{sx}_{ry}_{edge}_{p_i}",
                        (0.12, 0.12, 0.78),
                        (px, ey, pz + 0.44),
                        mat=m_steel,
                        group=ramp_objs,
                    )
                for end_x, end_z in [(sx * 38.05, 0.0), (sx * 43.95, 2.4)]:
                    add_box(f"RampLampPost_{sx}_{ry}_{edge}_{end_x}", (0.20, 0.20, 1.02), (end_x, ey, end_z + 0.51), mat=m_steel, bevel=0.02, group=ramp_objs)
                    add_sphere(f"RampLampBulb_{sx}_{ry}_{edge}_{end_x}", 0.095, (end_x, ey, end_z + 1.08), mat=m_amber, segs=8, rings=6, group=ramp_objs)

    # 6. Natural Expansion Landing Pads at (±24, ±44) (z = 0.0) + West/East Main Base Plateaus (|x| >= 44.0, z = 2.4)
    for sx in (-1, 1):
        for sy in (-1, 1):
            ex, ey = sx * 24.0, sy * 44.0
            for k in range(8):
                a0 = (k + 0.5) * (math.pi / 4.0)
                a1 = (k + 1.5) * (math.pi / 4.0)
                p0 = (ex + math.cos(a0) * 5.0, ey + math.sin(a0) * 5.0)
                p1 = (ex + math.cos(a1) * 5.0, ey + math.sin(a1) * 5.0)
                mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
                seg_l = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                ang = math.atan2(-(p1[1] - p0[1]), p1[0] - p0[0])
                add_box(f"ExpPadStencil_{sx}_{sy}_{k}", (seg_l + 0.06, 0.16, 0.016), (mx, my, 0.008), rot=(0, 0, ang), mat=m_stencil, group=basin_objs)

        # Main HQ Landing Pad Stencil at (±62.0, 0.0)
        bx, bay_y = sx * 62.0, 0.0
        r_outer = 5.4
        for k in range(8):
            a0 = (k + 0.5) * (math.pi / 4.0)
            a1 = (k + 1.5) * (math.pi / 4.0)
            p0 = (bx + math.cos(a0) * r_outer, bay_y + math.sin(a0) * r_outer)
            p1 = (bx + math.cos(a1) * r_outer, bay_y + math.sin(a1) * r_outer)
            mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
            seg_l = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            ang = math.atan2(-(p1[1] - p0[1]), p1[0] - p0[0])
            add_box(f"HqPadStencilOut_{sx}_{k}", (seg_l + 0.08, 0.18, 0.016), (mx, my, 2.408), rot=(0, 0, ang), mat=m_stencil, group=plateau_objs)

        # Secondary Staging Pads on Plateaus (|x| = 52, y = ±18)
        for bay_y in (-18.0, 18.0):
            sbx = sx * 52.0
            for k in range(8):
                a0 = (k + 0.5) * (math.pi / 4.0)
                a1 = (k + 1.5) * (math.pi / 4.0)
                p0 = (sbx + math.cos(a0) * 3.8, bay_y + math.sin(a0) * 3.8)
                p1 = (sbx + math.cos(a1) * 3.8, bay_y + math.sin(a1) * 3.8)
                mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
                seg_l = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                ang = math.atan2(-(p1[1] - p0[1]), p1[0] - p0[0])
                add_box(f"StageStencil_{sx}_{bay_y}_{k}", (seg_l + 0.06, 0.15, 0.016), (mx, my, 2.408), rot=(0, 0, ang), mat=m_stencil, group=plateau_objs)

        # Continuous Fortified Cliff-Edge Parapet Walls along |x| = 43.7 (outside ramp mouths)
        parapet_spans = [(-56.0, -28.4), (-17.6, 17.6), (28.4, 56.0)]
        for sp_i, (y0, y1) in enumerate(parapet_spans):
            ym = 0.5 * (y0 + y1)
            ylen = y1 - y0
            px = sx * 43.7
            add_box(f"ParapetWall_{sx}_{sp_i}", (0.62, ylen, 0.80), (px, ym, 2.75), mat=m_concrete, bevel=0.05, group=plateau_objs)
            add_box(f"ParapetCap_{sx}_{sp_i}", (0.72, ylen + 0.1, 0.10), (px, ym, 3.18), mat=m_steel, bevel=0.02, group=plateau_objs)
            add_box(f"ParapetRail_{sx}_{sp_i}", (0.09, ylen, 0.08), (px + sx * 0.22, ym, 3.46), mat=m_trim, group=plateau_objs)

            steps = max(3, int(round(ylen / 7.5)) + 1)
            for b_i in range(steps):
                by = y0 + 0.6 + (ylen - 1.2) * (b_i / max(1, steps - 1))
                add_box(f"CliffButtress_{sx}_{sp_i}_{b_i}", (0.95, 0.58, 2.85), (px - sx * 0.40, by, 1.55), mat=m_concrete, bevel=0.04, group=plateau_objs)
                add_box(f"ParapetPost_{sx}_{sp_i}_{b_i}", (0.18, 0.18, 0.64), (px, by, 3.46), mat=m_steel, group=plateau_objs)
                add_sphere(f"ParapetBulb_{sx}_{sp_i}_{b_i}", 0.085, (px, by, 3.82), mat=m_amber, segs=8, rings=6, group=plateau_objs)

        # Back-perimeter concrete retaining curb along plateau rear (|x| = 78.2) & N/S sides (|y| = 56.5)
        add_box(f"RearCurb_{sx}", (0.65, 113.0, 0.52), (sx * 78.2, 0.0, 2.66), mat=m_concrete, bevel=0.04, group=plateau_objs)
        for sy in (-1, 1):
            add_box(f"SideCurb_{sx}_{sy}", (34.5, 0.65, 0.52), (sx * 61.0, sy * 56.5, 2.66), mat=m_concrete, bevel=0.04, group=plateau_objs)

        # Detailed Ribbed Armored Hangar Bunkers at back rear edges (clear of resource arc at |x|=71)
        hangar_spots = [(sx * 76.5, -36.0), (sx * 76.5, 36.0), (sx * 77.0, 0.0)]
        for h_i, (hx, hy) in enumerate(hangar_spots):
            add_box(f"HangarHull_{sx}_{h_i}", (3.8, 5.6, 2.15), (hx, hy, 3.45), mat=m_concrete, bevel=0.10, group=plateau_objs)
            add_box(f"HangarCap_{sx}_{h_i}", (3.2, 4.9, 0.58), (hx, hy, 4.75), mat=m_steel, bevel=0.06, group=plateau_objs)
            for r_i in range(4):
                ry_off = hy - 1.80 + r_i * 1.20
                add_box(f"HangarRib_{sx}_{h_i}_{r_i}", (4.05, 0.36, 2.35), (hx, ry_off, 3.55), mat=m_trim, bevel=0.04, group=plateau_objs)
            door_x = hx - sx * 1.88
            add_box(f"HangarDoorFrame_{sx}_{h_i}", (0.32, 2.8, 1.54), (door_x, hy, 3.15), mat=m_steel, bevel=0.04, group=plateau_objs)
            add_box(f"HangarDoor_{sx}_{h_i}", (0.16, 2.3, 1.28), (door_x + sx * 0.04, hy, 3.04), mat=m_obsidian, group=plateau_objs)
            for s_y in (-1.55, 1.55):
                add_sphere(f"HangarSconce_{sx}_{h_i}_{s_y}", 0.08, (door_x - sx * 0.14, hy + s_y, 3.72), mat=m_amber, segs=8, rings=6, group=plateau_objs)

        # 2 Open-Lattice Steel Truss Gantry Cranes per plateau (|x|=75.2, |y|=20)
        for c_i, cy in enumerate((-20.0, 20.0)):
            build_gantry_crane(f"{sx}_{c_i}", sx * 75.2, cy, sx, m_steel, m_trim, m_amber, plateau_objs)

        # Weathered Shipping Containers, Crates, Fuel Drums & Barriers along outer edges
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

    # 7. Stratified Volcanic Basalt Cliff Formations along Interior Ridges & Basin Canyon Margins
    interior_cliffs = [
        (-41.0, -52.0, (2.2, 2.8, 2.0), 11),
        (-41.2, -38.0, (2.4, 3.0, 2.1), 23),
        (-41.0, -8.0, (2.1, 2.6, 2.0), 37),
        (-41.1, 8.0, (2.1, 2.6, 2.0), 41),
        (-41.2, 38.0, (2.4, 3.0, 2.1), 53),
        (-41.0, 52.0, (2.2, 2.8, 2.0), 67),
        (41.0, -52.0, (2.2, 2.8, 2.0), 73),
        (41.2, -38.0, (2.4, 3.0, 2.1), 89),
        (41.0, -8.0, (2.1, 2.6, 2.0), 97),
        (41.1, 8.0, (2.1, 2.6, 2.0), 103),
        (41.2, 38.0, (2.4, 3.0, 2.1), 113),
        (41.0, 52.0, (2.2, 2.8, 2.0), 127),
        # Outer canyon corner outcrops clear of natural expansions (±24, ±44)
        (-8.0, -55.0, (3.2, 2.4, 1.9), 141),
        (8.0, -55.0, (3.2, 2.4, 1.9), 153),
        (-8.0, 55.0, (3.0, 2.2, 1.6), 167),
        (8.0, 55.0, (3.0, 2.2, 1.6), 179),
    ]
    for idx, (rx, ry, sc, sd) in enumerate(interior_cliffs):
        create_rock_cluster(f"CliffRock_{idx}", (rx, ry, 1.20), sc, sd, m_rock, subdivs=3, group=cliff_objs)

    # 8. Skyline Orbital Radar Dishes & Lattice Comms Towers on NW & NE Terraced Mesas
    nw_z = surrounding_terrain_height(-46.0, -70.0)
    ne_z = surrounding_terrain_height(46.0, -70.0)
    build_radar_station("NW_Main", -46.0, -70.0, nw_z, 1, m_concrete, m_steel, m_trim, skyline_objs)
    build_radar_station("NE_Main", 46.0, -70.0, ne_z, -1, m_concrete, m_steel, m_trim, skyline_objs)

    for side, sx, mz in [("W", -1, nw_z), ("E", 1, ne_z)]:
        t_z = surrounding_terrain_height(sx * 64.0, -68.0)
        build_lattice_tower(f"MesaTower_{side}", sx * 64.0, -68.0, t_z - 0.1, 7.8, m_steel, m_trim, skyline_objs)
        on_z = surrounding_terrain_height(sx * 86.0, -52.0)
        os_z = surrounding_terrain_height(sx * 86.0, 32.0)
        build_lattice_tower(f"OuterTowerN_{side}", sx * 86.0, -52.0, on_z - 0.1, 8.2, m_steel, m_trim, skyline_objs)
        build_lattice_tower(f"OuterTowerS_{side}", sx * 86.0, 32.0, os_z - 0.1, 6.8, m_steel, m_trim, skyline_objs)
        sd_z = surrounding_terrain_height(sx * 34.0, -70.0)
        add_cyl(f"SecDishPed_{side}", 0.85, 0.65, 1.7, 8, (sx * 34.0, -70.0, sd_z + 0.75), mat=m_steel, group=skyline_objs)
        add_cyl(f"SecDishBowl_{side}", 0.12, 1.65, 0.42, 12, (sx * 34.0, -70.0, sd_z + 1.85), rot=(0.55, -0.35 * sx, 0), mat=m_trim, group=skyline_objs)

    # Batch static mesh groups cleanly to minimize draw calls
    join_group("Sector09_BasinArch", basin_objs)
    join_group("Sector09_Ramps", ramp_objs)
    join_group("Sector09_PlateauProps", plateau_objs)
    join_group("Sector09_Cliffs", cliff_objs)
    join_group("Sector09_Skyline", skyline_objs)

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


if __name__ == "__main__":
    build_sector09()
