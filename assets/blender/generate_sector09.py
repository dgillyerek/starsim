import math
import os
import bpy
import bmesh
from mathutils import Euler, Vector

OUT_DIR = r"D:\Development\StarSim\assets\levels"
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
    """Exact match to crates/sim-core/src/terrain.rs inside playable bounds |x|<=32, |y|<=24."""
    ax = abs(x)
    if ax <= 14.5:
        return 0.0
    if ax >= 19.5:
        return 2.4
    ay = abs(y)
    if 4.5 <= ay <= 11.5:
        return 2.4 * ((ax - 14.5) / 5.0)
    return 2.4 if ax >= 17.0 else 0.0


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
    """Extended volcanic canyon & mesa height outside playable arena (|x|>32 or |y|>24)."""
    ax = abs(x)
    base_h = terrain_height_sim(x, y)

    # Playable core must stay strictly untouched
    if ax <= 32.0 and abs(y) <= 24.0:
        # Outer basin chasm pockets outside central octagon (but within |x|<=14.5, |y|>=14.2)
        oct_d = max(ax * 0.96, abs(y) * 0.88, (ax + abs(y)) * 0.66)
        if ax <= 14.4 and oct_d > 14.0 and abs(y) > 13.8:
            chasm_t = smoothstep(14.0, 18.5, oct_d)
            rock_var = fbm2(x * 0.32, y * 0.32, 3) * 0.25
            return -0.55 * chasm_t + rock_var * chasm_t
        return base_h

    # Blend edge right outside playable zone
    ex = max(0.0, ax - 32.0)
    ey_north = max(0.0, -24.0 - y)
    ey_south = max(0.0, y - 24.0)
    out_t = smoothstep(0.0, 3.0, max(ex, ey_north, ey_south))

    # Central canyon pass running north along |x| < 7.5 (matches key art distant chasm)
    pass_factor = 1.0 - smoothstep(4.5, 11.5, ax)

    # North and NW/NE flat-topped terraced basalt mesas (clean summit at z=7.8 for radar stations)
    north_mesa = 0.0
    if y < -24.0:
        ny = smoothstep(-25.0, -30.5, y)
        radar_plateau_w = smoothstep(11.0, 15.5, ax) * smoothstep(-26.5, -29.0, y)
        raw_m = 7.8 + fbm2(x * 0.14 + 3.1, y * 0.14 - 1.7, 4) * 2.2
        terraced = round(raw_m * 1.4) / 1.4
        mesa_h = terraced * (1.0 - radar_plateau_w) + 7.8 * radar_plateau_w
        north_mesa = (2.4 * (1.0 - ny) + mesa_h * ny) * (1.0 - 0.85 * pass_factor)

    # Far West & East outer canyon rims behind plateaus
    side_rim = 0.0
    if ax > 32.0:
        sx = smoothstep(32.5, 42.0, ax)
        rim_n = 4.2 + fbm2(x * 0.14 - 4.0, y * 0.14 + 2.0, 4) * 1.8
        # Lower toward South foreground so RTS camera view stays unobstructed
        south_fade = 1.0 - 0.72 * smoothstep(10.0, 32.0, y)
        side_rim = (2.4 + sx * rim_n) * south_fade

    # South foreground low rugged volcanic rim (kept low so camera from +Z is never occluded)
    south_rim = 0.0
    if y > 24.0:
        sy = smoothstep(24.5, 34.0, y)
        rough_s = 0.7 + fbm2(x * 0.22, y * 0.22, 3) * 0.55
        if ax < 14.5:
            south_rim = sy * (0.35 + rough_s * 0.65)
        else:
            south_rim = 2.4 * (1.0 - sy * 0.45) + sy * (rough_s * 0.45)

    outer_target = max(north_mesa, side_rim, south_rim)
    h = base_h * (1.0 - out_t) + outer_target * out_t
    if y < -24.0 and pass_factor > 0.35 and ax < 12.0:
        h = min(h, 0.35 + abs(fbm2(x * 0.18, y * 0.18, 3)) * 0.65)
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
    nx, ny = 192, 152
    x_min, x_max = -48.0, 48.0
    y_min, y_max = -38.0, 38.0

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

            # Displace steep non-walkable interior cliff faces (|x| in (15.4, 18.9) outside ramps)
            ax = abs(x_sim)
            ay = abs(y_sim)
            in_ramp = 4.35 <= ay <= 11.65
            in_playable = ax <= 32.0 and ay <= 24.0
            if in_playable and (15.3 <= ax <= 18.8) and not in_ramp:
                strata = fbm2(x_sim * 1.1, y_sim * 0.9, 3) * 0.24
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
                (x0 * 0.14, y0 * 0.14),
                (x1 * 0.14, y0 * 0.14),
                (x1 * 0.14, y1 * 0.14),
                (x0 * 0.14, y1 * 0.14),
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

            if max_dh > 0.34:
                face.material_index = 3  # BasaltCliff
            elif 14.35 <= ax <= 19.65 and 4.4 <= ay <= 11.6:
                face.material_index = 2  # RampGrate
            elif 19.5 <= ax <= 30.8 and ay <= 21.0:
                face.material_index = 1  # PlateauPlate
            elif ax <= 14.5 and oct_d <= 14.0 and ay <= 14.2:
                face.material_index = 0  # BasinDeck (central octagonal platform)
            elif ax <= 14.5 and 4.4 <= ay <= 11.6:
                face.material_index = 0  # BasinDeck approach lanes to ramps
            elif avg_h > 3.6:
                face.material_index = 3  # BasaltCliff mesas
            else:
                face.material_index = 4  # DirtGround (outer canyon/apron volcanic earth)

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
        (13.6, -5.6),
        (13.6, 5.6),
        (5.6, 13.6),
        (-5.6, 13.6),
        (-13.6, 5.6),
        (-13.6, -5.6),
        (-5.6, -13.6),
        (5.6, -13.6),
    ]
    for k in range(8):
        p0 = oct_pts[k]
        p1 = oct_pts[(k + 1) % 8]
        # Skip curb where diagonal ramp exits connect cleanly
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        seg_len = math.hypot(dx, dy)
        mx = 0.5 * (p0[0] + p1[0])
        my = 0.5 * (p0[1] + p1[1])
        ang = math.atan2(-dy, dx)
        # Low outer bevel curb + abutment lip (flush enough not to block units, 0.10m height)
        add_box(
            f"OctCurb_{k}",
            (seg_len + 0.3, 0.42, 0.12),
            (mx, my, 0.06),
            rot=(0, 0, ang),
            mat=m_concrete,
            bevel=0.03,
            group=basin_objs,
        )
        # Corner abutment plinth
        add_box(
            f"OctAbut_{k}",
            (0.85, 0.85, 0.18),
            (p0[0], p0[1], 0.09),
            rot=(0, 0, k * math.pi / 4.0),
            mat=m_steel,
            bevel=0.04,
            group=basin_objs,
        )

    # Inner octagonal circuit trench around Relay Core (radius ~4.4)
    for k in range(8):
        a0 = (k + 0.5) * (math.pi / 4.0)
        a1 = (k + 1.5) * (math.pi / 4.0)
        r_ring = 4.45
        p0 = (math.cos(a0) * r_ring, math.sin(a0) * r_ring)
        p1 = (math.cos(a1) * r_ring, math.sin(a1) * r_ring)
        mx = 0.5 * (p0[0] + p1[0])
        my = 0.5 * (p0[1] + p1[1])
        seg_len = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        ang = math.atan2(-(p1[1] - p0[1]), p1[0] - p0[0])
        add_box(f"InnerRingFrame_{k}", (seg_len, 0.38, 0.03), (mx, my, 0.015), rot=(0, 0, ang), mat=m_steel, group=basin_objs)
        add_box(f"InnerRingGlow_{k}", (seg_len - 0.1, 0.08, 0.042), (mx, my, 0.021), rot=(0, 0, ang), mat=m_cyan, group=basin_objs)

    # 8 radial recessed floor energy conduit channels (4 diagonal toward ramps + N/S/E/W)
    radial_dirs = [
        (14.0, 7.6),
        (14.0, -7.6),
        (-14.0, 7.6),
        (-14.0, -7.6),
        (13.2, 0.0),
        (-13.2, 0.0),
        (0.0, 11.2),
        (0.0, -11.2),
    ]
    for idx, (ex, ey) in enumerate(radial_dirs):
        dist = math.hypot(ex, ey)
        ux, uy = ex / dist, ey / dist
        r_start = 2.9
        r_end = dist - 0.4
        c_len = r_end - r_start
        rm = 0.5 * (r_start + r_end)
        ang = math.atan2(-uy, ux)
        add_box(
            f"ConduitFrame_{idx}",
            (c_len, 0.58, 0.03),
            (ux * rm, uy * rm, 0.015),
            rot=(0, 0, ang),
            mat=m_steel,
            group=basin_objs,
        )
        add_box(
            f"ConduitGlow_{idx}",
            (c_len - 0.2, 0.10, 0.044),
            (ux * rm, uy * rm, 0.022),
            rot=(0, 0, ang),
            mat=m_cyan,
            group=basin_objs,
        )
        # Periodic steel cross-grate bridges over glowing trench
        for b_i in range(5):
            rb = r_start + c_len * (0.12 + b_i * 0.19)
            add_box(
                f"ConduitBridge_{idx}_{b_i}",
                (0.28, 0.64, 0.055),
                (ux * rb, uy * rb, 0.028),
                rot=(0, 0, ang),
                mat=m_trim,
                bevel=0.01,
                group=basin_objs,
            )

    # 3. Hero Central Fractured Orbital Relay Core at (0, 0) (within obstacle radius 3.0)
    add_cyl("Relay_PedestalLo", 3.05, 2.72, 0.42, 8, (0, 0, 0.21), mat=m_concrete, group=basin_objs)
    add_cyl("Relay_PedestalMid", 2.60, 2.28, 0.44, 8, (0, 0, 0.62), mat=m_steel, group=basin_objs)
    add_cyl("Relay_EmitterRing", 2.05, 1.96, 0.08, 16, (0, 0, 0.86), mat=m_cyan, group=basin_objs)
    add_cyl("Relay_EmitterCap", 1.85, 1.55, 0.28, 8, (0, 0, 1.04), mat=m_obsidian, group=basin_objs)

    # 8 radial chamfered buttress ribs around pedestal
    for k in range(8):
        ang = (math.pi * 2.0 * k) / 8.0
        add_box(
            f"Relay_Rib_{k}",
            (0.65, 0.34, 0.82),
            (math.cos(ang) * 2.55, math.sin(ang) * 2.55, 0.46),
            rot=(0, 0.28, ang),
            mat=m_trim,
            bevel=0.04,
            group=basin_objs,
        )
    # 4 heavy curved containment claws cradling the floating core
    for k in range(4):
        ang = (math.pi * 2.0 * k) / 4.0 + math.pi * 0.25
        cx, cy = math.cos(ang), math.sin(ang)
        add_box(
            f"Relay_ClawLo_{k}",
            (0.42, 0.48, 1.25),
            (cx * 2.05, cy * 2.05, 1.32),
            rot=(0, -0.32, ang),
            mat=m_steel,
            bevel=0.04,
            group=basin_objs,
        )
        add_box(
            f"Relay_ClawHi_{k}",
            (0.32, 0.36, 1.10),
            (cx * 2.18, cy * 2.18, 2.25),
            rot=(0, 0.36, ang),
            mat=m_trim,
            bevel=0.03,
            group=basin_objs,
        )
        add_box(
            f"Relay_ClawTip_{k}",
            (0.14, 0.20, 0.28),
            (cx * 1.92, cy * 1.92, 2.68),
            rot=(0, 0.36, ang),
            mat=m_cyan,
            group=basin_objs,
        )

    # Floating plasma sphere + 2 large craggy obsidian monolith shells + 10 fractured rock shards
    relay_float = bpy.data.objects.new("RelayCore_Float", None)
    relay_float.location = (0, 0, 2.75)
    bpy.context.collection.objects.link(relay_float)
    add_sphere("RelayCore_Orb", 0.72, (0, 0, 0), mat=m_cyan, segs=18, rings=12, parent=relay_float)

    # 2 large curved obsidian monolith shells flanking the plasma orb
    create_craggy_monolith(
        "RelayMonolith_L",
        (0.55, 0.72, 1.95),
        (-0.88, 0.08, 0.35),
        (0.08, 0.22, 0.25),
        seed=17,
        mat=m_obsidian,
        parent=relay_float,
    )
    create_craggy_monolith(
        "RelayMonolith_R",
        (0.52, 0.68, 1.85),
        (0.86, -0.06, 0.28),
        (-0.08, -0.24, -0.30),
        seed=43,
        mat=m_obsidian,
        parent=relay_float,
    )
    # 10 smaller angular fractured obsidian rock shards orbiting the core
    for k in range(10):
        ang = (math.pi * 2.0 * k) / 10.0 + 0.15
        r = 1.05 + (k % 3) * 0.22
        z_off = -0.75 + (k % 5) * 0.42
        create_craggy_monolith(
            f"RelayShard_{k}",
            (0.24 + (k % 2) * 0.08, 0.20, 0.55 + (k % 3) * 0.28),
            (math.cos(ang) * r, math.sin(ang) * r, z_off),
            (0.22 * math.sin(ang), -0.22 * math.cos(ang), ang),
            seed=101 + k * 19,
            mat=m_obsidian,
            parent=relay_float,
        )

    # Named RelayCore_Arcs parent for 12 jagged cyan lightning bolts around the core
    relay_arcs = bpy.data.objects.new("RelayCore_Arcs", None)
    relay_arcs.location = (0, 0, 2.75)
    bpy.context.collection.objects.link(relay_arcs)
    for k in range(12):
        ang = (math.pi * 2.0 * k) / 12.0
        if k < 4:
            # Pedestal claws up to plasma core
            p0 = (math.cos(ang + 0.78) * 1.85, math.sin(ang + 0.78) * 1.85, -0.1)
            p1 = (math.cos(ang + 0.4) * 0.45, math.sin(ang + 0.4) * 0.45, 0.15)
        elif k < 9:
            # Orbiting arcs around monolith shells
            a2 = ang + 0.9
            p0 = (math.cos(ang) * 1.05, math.sin(ang) * 1.05, -0.55 + (k % 3) * 0.35)
            p1 = (math.cos(a2) * 1.08, math.sin(a2) * 1.08, 0.55 + (k % 2) * 0.45)
        else:
            # Upward plasma discharge arcs from crown
            p0 = (math.cos(ang) * 0.35, math.sin(ang) * 0.35, 0.45)
            p1 = (math.cos(ang + 0.3) * 0.28, math.sin(ang + 0.3) * 0.28, 2.65 + (k % 2) * 0.65)
        create_lightning_arc(f"RelayArc_{k}", p0, p1, seed=211 + k * 31, mat=m_arc, thickness=0.036, parent=relay_arcs)

    # 4. Flanking Armored Relay Junction Pylons at (0, -13) and (0, +13) (radius <= 1.8)
    for py in (-13.0, 13.0):
        add_cyl(f"PylonPlinth_{py}", 1.75, 1.55, 0.42, 8, (0, py, 0.21), mat=m_concrete, group=basin_objs)
        add_cyl(f"PylonBody_{py}", 1.18, 0.95, 2.25, 8, (0, py, 1.52), mat=m_steel, group=basin_objs)
        add_cyl(f"PylonCap_{py}", 1.24, 0.88, 0.38, 8, (0, py, 2.82), mat=m_trim, group=basin_objs)
        for k in range(4):
            ang = math.pi * 0.25 + k * math.pi * 0.5
            bx, by = math.cos(ang) * 1.08, py + math.sin(ang) * 1.08
            add_box(f"PylonButtress_{py}_{k}", (0.28, 0.28, 2.35), (bx, by, 1.55), rot=(0, 0, ang), mat=m_trim, bevel=0.02, group=basin_objs)
            # Subtle recessed vertical cyan slit
            sx_s, sy_s = math.cos(ang + math.pi * 0.25) * 1.02, py + math.sin(ang + math.pi * 0.25) * 1.02
            add_box(f"PylonSlit_{py}_{k}", (0.06, 0.08, 1.25), (sx_s, sy_s, 1.55), rot=(0, 0, ang + math.pi * 0.25), mat=m_cyan, group=basin_objs)
        add_beam(f"PylonMast_{py}", (0, py, 3.0), (0, py, 4.45), 0.11, m_steel, group=basin_objs)
        add_sphere(f"PylonTip_{py}", 0.10, (0, py, 4.50), mat=m_cyan, segs=8, rings=6, group=basin_objs)

    # 5. Four Detailed Industrial Bridge Ramps (|x| in [14.5, 19.5], |y| in [4.5, 11.5])
    ramp_slope = math.atan2(2.4, 5.0)  # +Y rotation in Blender tilts +X downward, so East (+1) uses -slope
    for sx in (-1, 1):
        tilt = -ramp_slope * sx
        for ry in (-8.0, 8.0):
            # Flush longitudinal lane divider steel strips on ramp deck
            for lane_y in (-1.4, 1.4):
                add_box(
                    f"RampLane_{sx}_{ry}_{lane_y}",
                    (5.35, 0.14, 0.04),
                    (sx * 17.0, ry + lane_y, 1.21),
                    rot=(0, tilt, 0),
                    mat=m_steel,
                    group=ramp_objs,
                )
            for edge in (-3.65, 3.65):
                ey = ry + edge
                # Heavy concrete-steel side girder curb
                add_box(
                    f"RampGirder_{sx}_{ry}_{edge}",
                    (5.55, 0.36, 0.34),
                    (sx * 17.0, ey, 1.32),
                    rot=(0, tilt, 0),
                    mat=m_steel,
                    bevel=0.03,
                    group=ramp_objs,
                )
                # Double open steel guardrail bars
                for r_h in (0.34, 0.62):
                    add_box(
                        f"RampRail_{sx}_{ry}_{edge}_{r_h}",
                        (5.45, 0.08, 0.07),
                        (sx * 17.0, ey, 1.32 + r_h),
                        rot=(0, tilt, 0),
                        mat=m_trim,
                        group=ramp_objs,
                    )
                # Vertical guardrail stanchion posts along the ramp slope
                for p_i in range(6):
                    t = p_i / 5.0
                    px = sx * (14.6 + t * 4.8)
                    pz = t * 2.4
                    add_box(
                        f"RampPost_{sx}_{ry}_{edge}_{p_i}",
                        (0.11, 0.11, 0.72),
                        (px, ey, pz + 0.42),
                        mat=m_steel,
                        group=ramp_objs,
                    )
                # Corner bollard post lamp (ONLY at ramp top & bottom corners, NO bright strip!)
                for end_x, end_z in [(sx * 14.55, 0.0), (sx * 19.45, 2.4)]:
                    add_box(f"RampLampPost_{sx}_{ry}_{edge}_{end_x}", (0.18, 0.18, 0.96), (end_x, ey, end_z + 0.48), mat=m_steel, bevel=0.02, group=ramp_objs)
                    add_sphere(f"RampLampBulb_{sx}_{ry}_{edge}_{end_x}", 0.085, (end_x, ey, end_z + 1.00), mat=m_amber, segs=8, rings=6, group=ramp_objs)

    # 6. West & East High-Ground Fortified Plateaus (|x| >= 19.5, z = 2.4)
    for sx in (-1, 1):
        # Matte painted octagonal landing-pad stencil markings (ZERO emission, flush at z=2.408)
        for bay_y in (-6.2, 6.2):
            bx = sx * 24.8
            r_outer = 4.15
            for k in range(8):
                a0 = (k + 0.5) * (math.pi / 4.0)
                a1 = (k + 1.5) * (math.pi / 4.0)
                p0 = (bx + math.cos(a0) * r_outer, bay_y + math.sin(a0) * r_outer)
                p1 = (bx + math.cos(a1) * r_outer, bay_y + math.sin(a1) * r_outer)
                mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
                seg_l = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                ang = math.atan2(-(p1[1] - p0[1]), p1[0] - p0[0])
                add_box(f"PadStencilOut_{sx}_{bay_y}_{k}", (seg_l + 0.06, 0.16, 0.016), (mx, my, 2.408), rot=(0, 0, ang), mat=m_stencil, group=plateau_objs)
            # Inner square tactical bay stencil
            r_in = 1.95
            for k in range(4):
                a0 = (k + 0.5) * (math.pi / 2.0)
                a1 = (k + 1.5) * (math.pi / 2.0)
                p0 = (bx + math.cos(a0) * r_in, bay_y + math.sin(a0) * r_in)
                p1 = (bx + math.cos(a1) * r_in, bay_y + math.sin(a1) * r_in)
                mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
                seg_l = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                ang = math.atan2(-(p1[1] - p0[1]), p1[0] - p0[0])
                add_box(f"PadStencilIn_{sx}_{bay_y}_{k}", (seg_l + 0.04, 0.12, 0.016), (mx, my, 2.408), rot=(0, 0, ang), mat=m_stencil, group=plateau_objs)

        # Continuous Fortified Cliff-Edge Parapet Walls along |x| = 19.25 (outside ramp mouths)
        parapet_spans = [(-20.8, -11.75), (-4.25, 4.25), (11.75, 20.8)]
        for sp_i, (y0, y1) in enumerate(parapet_spans):
            ym = 0.5 * (y0 + y1)
            ylen = y1 - y0
            px = sx * 19.28
            # Main poured concrete battlement wall
            add_box(f"ParapetWall_{sx}_{sp_i}", (0.58, ylen, 0.78), (px, ym, 2.74), mat=m_concrete, bevel=0.05, group=plateau_objs)
            # Steel top coping & handrail
            add_box(f"ParapetCap_{sx}_{sp_i}", (0.66, ylen + 0.1, 0.10), (px, ym, 3.16), mat=m_steel, bevel=0.02, group=plateau_objs)
            add_box(f"ParapetRail_{sx}_{sp_i}", (0.08, ylen, 0.07), (px + sx * 0.20, ym, 3.44), mat=m_trim, group=plateau_objs)

            # Exterior cliff buttress piers descending down the cliff wall + perimeter warm post lamps
            steps = max(2, int(round(ylen / 4.4)) + 1)
            for b_i in range(steps):
                by = y0 + 0.4 + (ylen - 0.8) * (b_i / max(1, steps - 1))
                add_box(f"CliffButtress_{sx}_{sp_i}_{b_i}", (0.85, 0.52, 2.85), (px - sx * 0.35, by, 1.55), mat=m_concrete, bevel=0.04, group=plateau_objs)
                add_box(f"ParapetPost_{sx}_{sp_i}_{b_i}", (0.16, 0.16, 0.62), (px, by, 3.45), mat=m_steel, group=plateau_objs)
                add_sphere(f"ParapetBulb_{sx}_{sp_i}_{b_i}", 0.08, (px, by, 3.80), mat=m_amber, segs=8, rings=6, group=plateau_objs)

        # Back-perimeter concrete retaining curb along plateau rear (|x| = 30.8) & N/S sides (|y| = 21.0)
        add_box(f"RearCurb_{sx}", (0.55, 42.0, 0.48), (sx * 30.8, 0.0, 2.64), mat=m_concrete, bevel=0.04, group=plateau_objs)
        for sy in (-1, 1):
            add_box(f"SideCurb_{sx}_{sy}", (11.6, 0.55, 0.48), (sx * 25.0, sy * 21.0, 2.64), mat=m_concrete, bevel=0.04, group=plateau_objs)

        # Detailed Ribbed Armored Hangar Bunkers at back corners & rear-center (outside unit spawn zone)
        hangar_spots = [(sx * 30.1, -15.6), (sx * 30.1, 15.6), (sx * 31.3, 0.0)]
        for h_i, (hx, hy) in enumerate(hangar_spots):
            add_box(f"HangarHull_{sx}_{h_i}", (3.8, 5.2, 2.05), (hx, hy, 3.42), mat=m_concrete, bevel=0.10, group=plateau_objs)
            add_box(f"HangarCap_{sx}_{h_i}", (3.2, 4.5, 0.55), (hx, hy, 4.65), mat=m_steel, bevel=0.06, group=plateau_objs)
            # 4 Heavy roof structural ribs
            for r_i in range(4):
                ry_off = hy - 1.65 + r_i * 1.10
                add_box(f"HangarRib_{sx}_{h_i}_{r_i}", (4.05, 0.34, 2.25), (hx, ry_off, 3.52), mat=m_trim, bevel=0.04, group=plateau_objs)
            # Dark recessed corrugated steel blast door (NOT glowing orange!)
            door_x = hx - sx * 1.88
            add_box(f"HangarDoorFrame_{sx}_{h_i}", (0.32, 2.6, 1.48), (door_x, hy, 3.12), mat=m_steel, bevel=0.04, group=plateau_objs)
            add_box(f"HangarDoor_{sx}_{h_i}", (0.16, 2.1, 1.24), (door_x + sx * 0.04, hy, 3.02), mat=m_obsidian, group=plateau_objs)
            # Tiny warm doorway sconce bulbs
            for s_y in (-1.45, 1.45):
                add_sphere(f"HangarSconce_{sx}_{h_i}_{s_y}", 0.075, (door_x - sx * 0.14, hy + s_y, 3.68), mat=m_amber, segs=8, rings=6, group=plateau_objs)

        # 2 Open-Lattice Steel Truss Gantry Cranes per plateau (|x|=29.2, |y|=9.2)
        for c_i, cy in enumerate((-9.2, 9.2)):
            build_gantry_crane(f"{sx}_{c_i}", sx * 29.2, cy, sx, m_steel, m_trim, m_amber, plateau_objs)

        # Weathered Shipping Containers, Crates, Fuel Drums & Barriers along outer edges
        for sy in (-1, 1):
            # Ribbed shipping container
            cx_c, cy_c = sx * 28.4, sy * 13.2
            add_box(f"Container_{sx}_{sy}", (2.1, 1.15, 1.05), (cx_c, cy_c, 2.92), rot=(0, 0, 0.18 * sx * sy), mat=m_steel, bevel=0.04, group=plateau_objs)
            for rib_k in range(4):
                rx = cx_c + (-0.75 + rib_k * 0.50)
                add_box(f"ContainerRib_{sx}_{sy}_{rib_k}", (0.10, 1.22, 1.08), (rx, cy_c, 2.92), rot=(0, 0, 0.18 * sx * sy), mat=m_trim, group=plateau_objs)
            # Cargo crates + fuel drums
            add_box(f"CrateA_{sx}_{sy}", (0.95, 0.85, 0.72), (sx * 26.2, sy * 14.4, 2.76), rot=(0, 0, -0.22), mat=m_trim, bevel=0.04, group=plateau_objs)
            add_box(f"CrateB_{sx}_{sy}", (0.72, 0.72, 0.56), (sx * 25.1, sy * 15.1, 2.68), rot=(0, 0, 0.35), mat=m_concrete, bevel=0.03, group=plateau_objs)
            add_cyl(f"DrumA_{sx}_{sy}", 0.24, 0.24, 0.72, 10, (sx * 28.1, sy * 5.2, 2.76), mat=m_trim, group=plateau_objs)
            add_cyl(f"DrumB_{sx}_{sy}", 0.24, 0.24, 0.72, 10, (sx * 28.5, sy * 4.7, 2.76), mat=m_steel, group=plateau_objs)
            # Low concrete Jersey barriers near plateau corners
            add_box(f"Barrier_{sx}_{sy}", (0.48, 1.9, 0.52), (sx * 22.8, sy * 14.8, 2.66), rot=(0, 0, 0.4 * sy * sx), mat=m_concrete, bevel=0.05, group=plateau_objs)

    # 7. Stratified Volcanic Basalt Cliff Formations along Interior Ridges & Canyon Margins
    interior_cliffs = [
        (-16.9, -20.8, (1.8, 2.2, 1.9), 11),
        (-17.2, -15.4, (2.0, 2.4, 2.1), 23),
        (-16.9, -2.0, (1.6, 1.8, 1.9), 37),
        (-17.1, 2.0, (1.7, 1.9, 1.9), 41),
        (-17.1, 15.4, (2.0, 2.4, 2.0), 53),
        (-16.9, 20.8, (1.8, 2.1, 1.9), 67),
        (16.9, -20.8, (1.8, 2.2, 1.9), 73),
        (17.2, -15.4, (2.0, 2.4, 2.0), 89),
        (16.9, -2.0, (1.6, 1.9, 1.9), 97),
        (17.1, 2.0, (1.7, 1.8, 1.9), 103),
        (17.2, 15.4, (2.0, 2.4, 2.1), 113),
        (16.8, 20.8, (1.8, 2.1, 1.9), 127),
        # Chasm margin outcrops flanking North & South edges of central basin (clear of pylons/ramps)
        (-11.4, -18.2, (2.4, 2.0, 1.7), 141),
        (11.4, -18.2, (2.4, 2.0, 1.7), 153),
        (-11.2, 18.2, (2.3, 1.9, 1.4), 167),
        (11.2, 18.2, (2.3, 1.9, 1.4), 179),
    ]
    for idx, (rx, ry, sc, sd) in enumerate(interior_cliffs):
        create_rock_cluster(f"CliffRock_{idx}", (rx, ry, 1.20), sc, sd, m_rock, subdivs=3, group=cliff_objs)

    # 8. Skyline Orbital Radar Dishes & Lattice Comms Towers cleanly perched on NW & NE Terraced Mesas
    nw_z = surrounding_terrain_height(-20.0, -31.0)
    ne_z = surrounding_terrain_height(20.0, -31.0)
    build_radar_station("NW_Main", -20.0, -31.0, nw_z, 1, m_concrete, m_steel, m_trim, skyline_objs)
    build_radar_station("NE_Main", 20.0, -31.0, ne_z, -1, m_concrete, m_steel, m_trim, skyline_objs)

    # Secondary smaller dish + lattice comms towers flanking the mesas
    for side, sx, mz in [("W", -1, nw_z), ("E", 1, ne_z)]:
        t_z = surrounding_terrain_height(sx * 26.5, -29.5)
        build_lattice_tower(f"MesaTower_{side}", sx * 26.5, -29.5, t_z - 0.1, 6.2, m_steel, m_trim, skyline_objs)
        on_z = surrounding_terrain_height(sx * 35.5, -24.5)
        os_z = surrounding_terrain_height(sx * 36.2, 14.5)
        build_lattice_tower(f"OuterTowerN_{side}", sx * 35.5, -24.5, on_z - 0.1, 6.6, m_steel, m_trim, skyline_objs)
        build_lattice_tower(f"OuterTowerS_{side}", sx * 36.2, 14.5, os_z - 0.1, 5.4, m_steel, m_trim, skyline_objs)
        # Small secondary dish
        sd_z = surrounding_terrain_height(sx * 14.8, -30.5)
        add_cyl(f"SecDishPed_{side}", 0.7, 0.5, 1.4, 8, (sx * 14.8, -30.5, sd_z + 0.6), mat=m_steel, group=skyline_objs)
        add_cyl(f"SecDishBowl_{side}", 0.1, 1.35, 0.35, 12, (sx * 14.8, -30.5, sd_z + 1.5), rot=(0.55, -0.35 * sx, 0), mat=m_trim, group=skyline_objs)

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
