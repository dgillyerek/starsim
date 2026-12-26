"""Build Sector 09 — Orbital Relay Basin 1:1 with assets/concept/sector09_keyart.jpg.

Exact match to crates/sim-core/src/terrain.rs:
  - Central sunken octagonal Relay Platform: oct_dist <= 20.0 -> z = 0.0
  - 360° deep volcanic chasm moat (z = -9.5): 20.0 < oct_dist < 32.0 + N/S crater void
  - 4 diagonal 45° armored steel-grate bridges: diag_u in [20.0, 32.0], |diag_v| <= 4.2 -> z = 0.0..3.2
  - West & East C-shaped Twin-Bastion fortified plateaus: oct_dist >= 32.0, |x| in [20.0, 56.5], |y| <= 36.5 -> z = 3.2
  - Towering sheer NW/NE terraced basalt mesas (z = 17.5) with orbital radar dish complexes
"""

import math
import os
import shutil

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_DIR = os.path.join(REPO_ROOT, "assets", "levels")
TEX_DIR = os.path.join(REPO_ROOT, "web-client", "public", "assets", "textures", "sector09")
PREVIEW_PATH = os.environ.get(
    "STARSIM_PREVIEW_PATH",
    os.path.join(REPO_ROOT, "assets", "levels", "sector09_cycles_preview.png"),
)

os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(TEX_DIR, exist_ok=True)
if os.path.dirname(PREVIEW_PATH):
    os.makedirs(os.path.dirname(PREVIEW_PATH), exist_ok=True)

INV_SQRT2 = 0.7071067811865476
R_OCT = 20.0
R_CRATER = 32.0
PLAT_Z = 3.2
BRIDGE_HW = 4.2
CHASM_Z = -9.5


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_mat(name, base_color, metallic=0.25, roughness=0.65, emission=None, emission_strength=0.0):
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
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a, b = hash2(ix, iy), hash2(ix + 1, iy)
    c, d = hash2(ix, iy + 1), hash2(ix + 1, iy + 1)
    return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy


def fbm2(x, y, octaves=4):
    val, amp, freq = 0.0, 0.5, 1.0
    for _ in range(octaves):
        val += amp * (value_noise(x * freq, y * freq) * 2.0 - 1.0)
        freq *= 2.03
        amp *= 0.5
    return val


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / max(1e-6, e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def oct_dist(x, y):
    ax, ay = abs(x), abs(y)
    return max(ax, ay, (ax + ay) * INV_SQRT2)


def diag_uv(x, y):
    ax, ay = abs(x), abs(y)
    return (ax + ay) * INV_SQRT2, abs(ax - ay) * INV_SQRT2


def terrain_height_sim(x, y):
    od = oct_dist(x, y)
    if od <= R_OCT:
        return 0.0
    u, v = diag_uv(x, y)
    if R_OCT <= u <= R_CRATER and v <= BRIDGE_HW:
        return PLAT_Z * ((u - R_OCT) / (R_CRATER - R_OCT))
    if od >= R_CRATER and abs(x) >= R_OCT:
        return PLAT_Z
    return PLAT_Z if (od >= 26.0 and abs(x) >= R_OCT) else 0.0


def visual_terrain_height(x, y):
    """Exact walkable surface on central octagon & twin bastions,
    dramatic 360° volcanic chasm (z=-9.5) surrounding the octagon & beneath all 4 diagonal bridges,
    dusty northern canyon pass, and towering sheer NW/NE radar mesas (z=17.5).
    """
    ax, ay = abs(x), abs(y)
    od = oct_dist(x, y)

    # 1. Central sunken octagonal platform (exact flat 0.0 walkable deck)
    if od <= R_OCT + 0.15:
        return 0.0

    # 2. Deep 360° volcanic chasm moat surrounding the central octagon (INCLUDING under all 4 diagonal bridges!)
    if od < R_CRATER - 0.15:
        t_in = smoothstep(R_OCT + 0.15, R_OCT + 1.4, od)
        t_out = 1.0 - smoothstep(R_CRATER - 1.6, R_CRATER - 0.15, od)
        depth_w = t_in * t_out
        rock_floor = CHASM_Z + fbm2(x * 0.35, y * 0.35, 3) * 1.4
        base_edge = 0.0 if od < 26.0 else PLAT_Z
        return base_edge * (1.0 - depth_w) + rock_floor * depth_w

    # 3. N/S crater chasm notches separating West & East twin bastions
    if ax < R_OCT + 0.25 and ay <= 36.2:
        edge_x = smoothstep(R_OCT + 0.25, R_OCT - 1.6, ax)
        edge_y = 1.0 - smoothstep(32.5, 36.2, ay)
        notch = max(0.0, min(1.0, edge_x * edge_y))
        if y < -20.0:
            # North crater notch opens into the dramatic central canyon dirt floor (z = 2.6..3.2)
            north_blend = smoothstep(-27.0, -35.0, y)
            chasm_h = (CHASM_Z + fbm2(x * 0.32, y * 0.32, 3) * 1.2) * (1.0 - north_blend) + 2.8 * north_blend
            return PLAT_Z * (1.0 - notch) + chasm_h * notch
        chasm_h = CHASM_Z + fbm2(x * 0.32, y * 0.32, 3) * 1.2
        return PLAT_Z * (1.0 - notch) + chasm_h * notch

    # 4. Walkable West & East C-shaped Twin-Bastion plateaus (exact flat 3.2)
    if R_OCT <= ax <= 56.8 and ay <= 36.8:
        return PLAT_Z

    # 5. Towering North & NW/NE sheer terraced basalt mesas (z = 17.5 for radar complexes)
    pass_factor = 1.0 - smoothstep(6.5, 16.0, ax)
    if y < -36.8:
        canyon_t = smoothstep(-36.8, -44.5, y)
        # Dusty canyon floor between bastions and towering mesa cliffs
        road_h = 3.0 + fbm2(x * 0.09, y * 0.09, 3) * 0.45
        if y < -44.5:
            mesa_t = smoothstep(-44.5, -50.0, y)
            radar_flat = smoothstep(16.0, 22.0, ax) * smoothstep(-48.0, -51.5, y)
            raw_m = 17.5 + fbm2(x * 0.08 + 2.4, y * 0.08 - 1.3, 4) * 3.2
            terraced = round(raw_m * 1.1) / 1.1
            mesa_h = terraced * (1.0 - radar_flat) + 17.5 * radar_flat
            # Dramatic central canyon pass opening to distant misty vista
            target_h = road_h * (1.0 - mesa_t) + mesa_h * mesa_t
            pass_h = 2.6 + abs(fbm2(x * 0.12, y * 0.12, 3)) * 0.9
            return target_h * (1.0 - pass_factor * 0.88) + pass_h * (pass_factor * 0.88)
        return PLAT_Z * (1.0 - canyon_t) + road_h * canyon_t

    # 6. Far West & East outer canyon walls
    if ax > 56.8:
        sx = smoothstep(56.8, 69.0, ax)
        rim = 3.2 + sx * (8.5 + fbm2(x * 0.08 - 3.0, y * 0.08 + 1.5, 4) * 3.0)
        south_fade = 1.0 - 0.65 * smoothstep(16.0, 44.0, y)
        return 3.2 + (rim - 3.2) * south_fade

    # 7. Foreground South crater rim (kept rugged & low so camera never clips)
    if y > 36.8:
        sy = smoothstep(36.8, 46.0, y)
        rough = 0.6 + fbm2(x * 0.14, y * 0.14, 3) * 0.85
        return max(-1.2, (2.2 * (1.0 - sy * 0.65) + rough * 0.9) * (0.55 + 0.45 * smoothstep(10.0, 26.0, ax)))

    return PLAT_Z


def apply_box_uvs(bm, scale=0.22):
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


def register_obj(obj, group_list=None, parent=None):
    bpy.context.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    if group_list is not None:
        group_list.append(obj)
    return obj


def add_box(name, size, loc_sim, rot=(0, 0, 0), mat=None, bevel=0.0, parent=None, group=None):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    if bevel > 0.0:
        bw = min(bevel, min(size) * 0.28)
        if bw > 0.004:
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bw, segments=1, affect="EDGES", clamp_overlap=True)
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


def add_cyl(name, r1, r2, depth, segs, loc_sim, rot=(0, 0, 0), mat=None, parent=None, group=None, smooth=False):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth)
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


def add_oct_wedge(name, r_in, r_out, a0, a1, z_bot, z_top, mat, group=None):
    """Build a beveled trapezoidal pie-wedge armored deck slab in sim coordinates (x, -y, z)."""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    pts_xy = [
        (math.cos(a0) * r_in, -math.sin(a0) * r_in),
        (math.cos(a0) * r_out, -math.sin(a0) * r_out),
        (math.cos(a1) * r_out, -math.sin(a1) * r_out),
        (math.cos(a1) * r_in, -math.sin(a1) * r_in),
    ]
    v_bot = [bm.verts.new((px, py, z_bot)) for px, py in pts_xy]
    v_top = [bm.verts.new((px, py, z_top)) for px, py in pts_xy]
    bm.faces.new(v_bot[::-1])
    bm.faces.new(v_top)
    for i in range(4):
        ni = (i + 1) % 4
        bm.faces.new((v_bot[i], v_bot[ni], v_top[ni], v_top[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    top_edges = [e for e in bm.edges if all(v.co.z > (z_bot + z_top) * 0.5 for v in e.verts)]
    if top_edges:
        bmesh.ops.bevel(bm, geom=top_edges, offset=0.028, segments=1, affect="EDGES", clamp_overlap=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_box_uvs(bm, 0.22)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    if mat:
        obj.data.materials.append(mat)
    return register_obj(obj, group, None)


def add_sphere(name, radius, loc_sim, mat=None, segs=18, rings=12, parent=None, group=None):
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


def add_beam(name, p0_sim, p1_sim, thickness, mat, parent=None, group=None):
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


def create_lightning_arc(name, p0_local, p1_local, seed, mat, thickness=0.055, segs=8, parent=None):
    a, b = Vector(p0_local), Vector(p1_local)
    pts = [a]
    for i in range(1, segs):
        t = i / segs
        base = a.lerp(b, t)
        env = math.sin(t * math.pi)
        pts.append(base + Vector((
            math.sin(i * 4.7 + seed * 1.9) * 0.34 * env,
            math.cos(i * 5.3 - seed * 2.3) * 0.34 * env,
            math.sin(i * 3.9 + seed * 0.8) * 0.22 * env,
        )))
    pts.append(b)
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    for i in range(len(pts) - 1):
        delta = pts[i + 1] - pts[i]
        L = delta.length
        if L < 1e-4:
            continue
        mid = (pts[i] + pts[i + 1]) * 0.5
        quat = Vector((0, 0, 1)).rotation_difference(delta.normalized())
        ret = bmesh.ops.create_cube(bm, size=1.0)
        for v in ret["verts"]:
            v.co.x *= thickness
            v.co.y *= thickness
            v.co.z *= L * 1.12
            v.co = quat @ v.co + mid
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    return register_obj(obj, None, parent)


def build_terrain_mesh(mats):
    nx, ny = 240, 184
    x_min, x_max = -88.0, 88.0
    y_min, y_max = -68.0, 68.0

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
            h = visual_terrain_height(x_sim, y_sim)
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
            uvs = [(x0 * 0.085, y0 * 0.085), (x1 * 0.085, y0 * 0.085), (x1 * 0.085, y1 * 0.085), (x0 * 0.085, y1 * 0.085)]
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
            mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
            od = oct_dist(mx, my)

            if avg_h < -0.6 or max_dh > 0.36 or avg_h > 4.2:
                face.material_index = 3  # BasaltCliff
            elif od <= R_OCT + 0.2:
                face.material_index = 0  # BasinDeck
            elif R_OCT <= abs(mx) <= 57.0 and abs(my) <= 37.0 and od >= R_CRATER - 0.2:
                face.material_index = 1  # PlateauPlate (aerospace concrete)
            else:
                face.material_index = 4  # DirtGround

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("Sector09_Terrain", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    return obj


def build_fortified_wall_span(tag, p0_sim, p1_sim, z_top, z_bot, m_concrete, m_steel, m_trim, m_amber, group, lamps_out, lamp_step=5.2, add_rail=True, inner_side=1.0, add_end_pylons=True):
    """Multi-tiered concept sci-fi fortress retaining wall with sloped lower seawall,
    recessed louver/vent armor panels between beveled buttresses every 2.8u,
    horizontal trim belt, chamfered parapet, double tubular safety rails, corner pillboxes & lantern-cap amber bollards.
    """
    dx = p1_sim[0] - p0_sim[0]
    dy = p1_sim[1] - p0_sim[1]
    seg_len = math.hypot(dx, dy)
    if seg_len < 0.5:
        return
    mx, my = 0.5 * (p0_sim[0] + p1_sim[0]), 0.5 * (p0_sim[1] + p1_sim[1])
    ang = math.atan2(-dy, dx)
    ux, uy = dx / seg_len, dy / seg_len
    nx, ny = -uy * inner_side, ux * inner_side

    wall_h = z_top - z_bot
    # Sloped heavy lower seawall skirt anchoring into chasm floor
    add_box(f"{tag}_Seawall", (seg_len + 0.45, 1.55, wall_h * 0.48), (mx + nx * 0.25, my + ny * 0.25, z_bot + wall_h * 0.24), rot=(0, 0, ang), mat=m_concrete, bevel=0.06, group=group)
    # Main deep retaining wall core
    add_box(f"{tag}_Core", (seg_len + 0.35, 0.96, wall_h), (mx, my, z_bot + wall_h * 0.5), rot=(0, 0, ang), mat=m_concrete, bevel=0.05, group=group)
    # Horizontal steel trim belt halfway down & recessed dark armor louver bay near top
    add_box(f"{tag}_Belt", (seg_len + 0.45, 1.28, 0.32), (mx + nx * 0.14, my + ny * 0.14, z_top - 2.05), rot=(0, 0, ang), mat=m_trim, bevel=0.04, group=group)
    add_box(f"{tag}_Bay", (seg_len + 0.15, 1.04, 1.48), (mx, my, z_top - 0.88), rot=(0, 0, ang), mat=m_steel, bevel=0.03, group=group)
    # Upper chamfered fortified parapet wall + steel coping cap
    add_box(f"{tag}_Parapet", (seg_len + 0.35, 0.82, 0.88), (mx, my, z_top + 0.44), rot=(0, 0, ang), mat=m_concrete, bevel=0.06, group=group)
    add_box(f"{tag}_Cap", (seg_len + 0.45, 0.98, 0.16), (mx, my, z_top + 0.92), rot=(0, 0, ang), mat=m_trim, bevel=0.02, group=group)

    # Double tubular safety guardrail + stanchion posts every ~2.2u
    if add_rail:
        add_box(f"{tag}_RailTop", (seg_len + 0.1, 0.08, 0.08), (mx, my, z_top + 1.42), rot=(0, 0, ang), mat=m_trim, group=group)
        add_box(f"{tag}_RailMid", (seg_len + 0.1, 0.07, 0.07), (mx, my, z_top + 1.18), rot=(0, 0, ang), mat=m_trim, group=group)
        n_posts = max(2, int(round(seg_len / 2.2)) + 1)
        for pi in range(n_posts):
            pt = pi / max(1, n_posts - 1)
            px = p0_sim[0] + dx * pt
            py = p0_sim[1] + dy * pt
            add_box(f"{tag}_RailPost_{pi}", (0.11, 0.11, 0.56), (px, py, z_top + 1.22), rot=(0, 0, ang), mat=m_steel, group=group)

    # Heavy vertical chamfered buttresses every ~2.8 units + recessed louver vent bars between them
    n_but = max(2, int(round(seg_len / 2.8)) + 1)
    for bi in range(n_but):
        t = bi / max(1, n_but - 1)
        bx = p0_sim[0] + dx * t
        by = p0_sim[1] + dy * t
        add_box(f"{tag}_But_{bi}", (0.56, 1.56, wall_h + 0.85), (bx + nx * 0.24, by + ny * 0.24, z_bot + (wall_h + 0.85) * 0.5), rot=(0, 0, ang), mat=m_trim, bevel=0.06, group=group)
        add_box(f"{tag}_Brace_{bi}", (0.42, 1.05, 2.35), (bx + nx * 0.72, by + ny * 0.72, z_top - 1.38), rot=(0.26 * inner_side, 0, ang), mat=m_concrete, bevel=0.04, group=group)
        # Horizontal louver slats in bay between consecutive buttresses
        if bi < n_but - 1:
            t_mid = (bi + 0.5) / max(1, n_but - 1)
            lx = p0_sim[0] + dx * t_mid + nx * 0.48
            ly = p0_sim[1] + dy * t_mid + ny * 0.48
            louver_w = max(0.6, (seg_len / max(1, n_but - 1)) - 0.78)
            for lv_i in range(3):
                add_box(f"{tag}_Louver_{bi}_{lv_i}", (louver_w, 0.24, 0.12), (lx, ly, z_top - 0.55 - lv_i * 0.34), rot=(0, 0, ang), mat=m_trim, group=group)

    # Corner armored pillbox pylons anchoring wall endpoints
    if add_end_pylons and seg_len > 3.5:
        for ei, (ex, ey) in enumerate((p0_sim, p1_sim)):
            add_box(f"{tag}_Pylon_{ei}", (1.35, 1.65, wall_h + 1.35), (ex, ey, z_bot + (wall_h + 1.35) * 0.5), rot=(0, 0, ang), mat=m_concrete, bevel=0.08, group=group)
            add_box(f"{tag}_PylonCap_{ei}", (1.48, 1.78, 0.28), (ex, ey, z_top + 1.28), rot=(0, 0, ang), mat=m_trim, bevel=0.04, group=group)

    # Warm amber lantern-cap bollards spaced tightly along parapet (crisp warm golden pools!)
    n_lamps = max(2, int(round(seg_len / lamp_step)) + 1)
    for li in range(n_lamps):
        t = li / max(1, n_lamps - 1)
        lx = p0_sim[0] + dx * t
        ly = p0_sim[1] + dy * t
        add_box(f"{tag}_LampPost_{li}", (0.24, 0.24, 0.78), (lx, ly, z_top + 1.28), mat=m_steel, bevel=0.02, group=group)
        add_box(f"{tag}_LampCap_{li}", (0.38, 0.38, 0.10), (lx, ly, z_top + 1.82), mat=m_trim, bevel=0.02, group=group)
        add_sphere(f"{tag}_LampBulb_{li}", 0.12, (lx, ly, z_top + 1.68), mat=m_amber, segs=8, rings=6, group=group)
        lamps_out.append((lx, ly, z_top + 1.70))


def build_gantry_crane(idx, cx, cy, z0, yaw_rad, m_steel, m_trim, m_amber, group, lamps_out):
    """Open-lattice steel truss gantry crane perched overlooking chasm/canyon."""
    mast_h = 6.2
    half_w = 0.52
    corners = [(-half_w, -half_w), (half_w, -half_w), (half_w, half_w), (-half_w, half_w)]
    ca, sa = math.cos(yaw_rad), math.sin(yaw_rad)

    def xform(lx, ly, lz):
        return (cx + lx * ca - ly * sa, cy + lx * sa + ly * ca, z0 + lz)

    add_box(f"CraneBase_{idx}", (1.65, 1.65, 0.38), (cx, cy, z0 + 0.19), rot=(0, 0, -yaw_rad), mat=m_steel, bevel=0.05, group=group)
    for ox, oy in corners:
        add_beam(f"CraneLeg_{idx}_{ox}_{oy}", xform(ox, oy, 0.0), xform(ox, oy, mast_h), 0.11, m_steel, group=group)
    tiers = [0.2, 1.7, 3.2, 4.7, mast_h]
    for ti in range(len(tiers) - 1):
        za, zb = tiers[ti], tiers[ti + 1]
        for a, b in [(0, 1), (1, 2), (2, 3), (3, 0)]:
            p0, p1 = xform(*corners[a], za), xform(*corners[b], za)
            p2, p3 = xform(*corners[b], zb), xform(*corners[a], zb)
            add_beam(f"CraneH_{idx}_{ti}_{a}", p0, p1, 0.07, m_trim, group=group)
            add_beam(f"CraneX1_{idx}_{ti}_{a}", p0, p2, 0.05, m_trim, group=group)
            add_beam(f"CraneX2_{idx}_{ti}_{a}", p1, p3, 0.05, m_trim, group=group)

    add_box(f"CraneCab_{idx}", (1.25, 1.05, 1.05), xform(0.7, 0.4, mast_h + 0.35), rot=(0, 0, -yaw_rad), mat=m_trim, bevel=0.05, group=group)
    add_box(f"CraneCW_{idx}", (1.45, 1.15, 0.82), xform(-1.55, 0, mast_h + 0.42), rot=(0, 0, -yaw_rad), mat=m_steel, bevel=0.04, group=group)
    spire = xform(0, 0, mast_h + 2.1)
    add_beam(f"CraneSpire_{idx}", xform(0, 0, mast_h), spire, 0.11, m_trim, group=group)
    jib_s = xform(-1.8, 0, mast_h + 0.45)
    jib_e = xform(6.4, 0, mast_h + 1.35)
    for oy in (-0.30, 0.30):
        add_beam(f"CraneJibLo_{idx}_{oy}", xform(-1.8, oy, mast_h + 0.45), xform(6.4, oy, mast_h + 1.35), 0.08, m_steel, group=group)
    add_beam(f"CraneJibTop_{idx}", xform(-1.8, 0, mast_h + 0.98), xform(6.4, 0, mast_h + 1.78), 0.07, m_trim, group=group)
    add_beam(f"CraneStayA_{idx}", spire, jib_e, 0.04, m_trim, group=group)
    add_beam(f"CraneStayB_{idx}", spire, jib_s, 0.04, m_trim, group=group)
    hx_p = xform(5.4, 0, mast_h + 1.25)
    add_beam(f"CraneCable_{idx}", hx_p, (hx_p[0], hx_p[1], hx_p[2] - 2.3), 0.03, m_steel, group=group)
    add_box(f"CraneHook_{idx}", (0.42, 0.32, 0.38), (hx_p[0], hx_p[1], hx_p[2] - 2.45), mat=m_trim, bevel=0.03, group=group)
    add_sphere(f"CraneBulb_{idx}", 0.12, (jib_e[0], jib_e[1], jib_e[2] - 0.08), mat=m_amber, segs=8, rings=6, group=group)
    lamps_out.append((jib_e[0], jib_e[1], jib_e[2] - 0.08))


def build_lattice_tower(idx, cx, cy, z_base, height, m_steel, m_trim, m_amber, group, lamps_out):
    b_w, t_w, tiers = 1.05, 0.25, 5
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    for ti in range(tiers):
        f0, f1 = ti / tiers, (ti + 1) / tiers
        w0, w1 = b_w + (t_w - b_w) * f0, b_w + (t_w - b_w) * f1
        z0, z1 = z_base + height * f0, z_base + height * f1
        for k, (sx, sy) in enumerate(corners):
            add_beam(f"TowerLeg_{idx}_{ti}_{k}", (cx + sx * w0, cy + sy * w0, z0), (cx + sx * w1, cy + sy * w1, z1), 0.10, m_steel, group=group)
        for a, b in [(0, 1), (1, 2), (2, 3), (3, 0)]:
            add_beam(f"TowerH_{idx}_{ti}_{a}", (cx + corners[a][0] * w0, cy + corners[a][1] * w0, z0), (cx + corners[b][0] * w0, cy + corners[b][1] * w0, z0), 0.065, m_trim, group=group)
            add_beam(f"TowerD_{idx}_{ti}_{a}", (cx + corners[a][0] * w0, cy + corners[a][1] * w0, z0), (cx + corners[b][0] * w1, cy + corners[b][1] * w1, z1), 0.05, m_trim, group=group)
    top_z = z_base + height
    add_beam(f"TowerCrossA_{idx}", (cx - 1.5, cy, top_z - 0.6), (cx + 1.5, cy, top_z - 0.6), 0.08, m_trim, group=group)
    add_beam(f"TowerCrossB_{idx}", (cx, cy - 1.2, top_z - 1.5), (cx, cy + 1.2, top_z - 1.5), 0.07, m_trim, group=group)
    add_beam(f"TowerSpire_{idx}", (cx, cy, top_z), (cx, cy, top_z + 1.9), 0.06, m_steel, group=group)
    add_sphere(f"TowerBeacon_{idx}", 0.15, (cx, cy, top_z + 1.98), mat=m_amber, segs=8, rings=6, group=group)
    lamps_out.append((cx, cy, top_z + 1.98))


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


def add_uv2_atlas(objs):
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
    img.pixels.foreach_set([color[0], color[1], color[2], 1.0] * (size * size))
    return img


def wire_pbr_tex_for_bake(mat, tex_slug):
    albedo_p = os.path.join(TEX_DIR, f"{tex_slug}_albedo.png")
    normal_p = os.path.join(TEX_DIR, f"{tex_slug}_normal.png")
    if not os.path.isfile(albedo_p):
        return []
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if not bsdf:
        return []
    added = []
    tex_a = nt.nodes.new("ShaderNodeTexImage")
    tex_a.image = bpy.data.images.load(albedo_p, check_existing=True)
    nt.links.new(tex_a.outputs["Color"], bsdf.inputs["Base Color"])
    added.append((nt, tex_a))
    if os.path.isfile(normal_p):
        img_n = bpy.data.images.load(normal_p, check_existing=True)
        img_n.colorspace_settings.name = "Non-Color"
        tex_n = nt.nodes.new("ShaderNodeTexImage")
        tex_n.image = img_n
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = 0.85
        nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
        added += [(nt, tex_n), (nt, nmap)]
    return added


def import_env_glb_template(slug):
    glb_path = os.path.join(REPO_ROOT, "assets", "models", "env", f"{slug}.glb")
    if not os.path.isfile(glb_path):
        print(f"  [WARN] Missing hero env GLB: {glb_path}")
        return None
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=glb_path)
    added = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in added if o.type == "MESH"]
    if not meshes:
        return None
    # Upgraded hero env GLBs (relay core, radar dish, hangar bunker) are multi-part
    # hierarchies: a root empty plus several mesh children (PBR body + emissive
    # lights/orbs). Merge every mesh part, with its world transform applied, into one
    # shared multi-material mesh so no part is dropped. Single-mesh assets (cliffs,
    # boulders) pass through unchanged apart from the world-transform bake.
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    parts = []
    for src in meshes:
        eval_src = src.evaluated_get(depsgraph)
        part_data = bpy.data.meshes.new_from_object(eval_src, preserve_all_data_layers=True, depsgraph=depsgraph)
        part_data.transform(src.matrix_world)
        part = bpy.data.objects.new(f"_HeroEnvPart_{src.name}", part_data)
        bpy.context.collection.objects.link(part)
        parts.append(part)
    for o in added:
        bpy.data.objects.remove(o, do_unlink=True)

    if len(parts) > 1:
        bpy.ops.object.select_all(action="DESELECT")
        for part in parts:
            part.select_set(True)
        bpy.context.view_layer.objects.active = parts[0]
        bpy.ops.object.join()
    joined = parts[0]
    mesh_data = joined.data
    mesh_data.name = f"HeroEnv_{slug}_SharedMesh"
    mesh_data.use_fake_user = True
    bpy.data.objects.remove(joined, do_unlink=True)
    print(f"  Imported hero env {slug}: {len(meshes)} mesh part(s), {len(mesh_data.vertices)} verts, materials={[m.name if m else None for m in mesh_data.materials]}")
    return mesh_data


def spawn_env_instance(name, mesh_data, loc_sim, rot=(0, 0, 0), scale=(1, 1, 1), out_list=None):
    obj = bpy.data.objects.new(name, mesh_data)
    obj.location = (loc_sim[0], -loc_sim[1], loc_sim[2])
    obj.rotation_euler = Euler(rot, "XYZ")
    obj.scale = scale
    bpy.context.collection.objects.link(obj)
    if out_list is not None:
        out_list.append(obj)
    return obj


def setup_cycles_lighting(lights_list, amber_lamps):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 1
    scene.cycles.samples = 28
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0

    world = bpy.data.worlds.new("Sector09_Twilight")
    scene.world = world
    world.use_nodes = True
    wnodes, wlinks = world.node_tree.nodes, world.node_tree.links
    wnodes.clear()
    bg = wnodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.045, 0.070, 0.145, 1.0)
    bg.inputs["Strength"].default_value = 0.58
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
    sun_d.energy = 0.82
    sun_d.angle = math.radians(5.5)
    sun_o = bpy.data.objects.new("BakeSun", sun_d)
    sun_o.rotation_euler = Euler((math.radians(40.0), math.radians(18.0), math.radians(-35.0)), "XYZ")
    bpy.context.collection.objects.link(sun_o)
    lights_list.append(sun_o)

    # Controlled central cyan Relay Core lighting (dark charcoal-slate deck contrast matching sector09_keyart.jpg)
    add_point("CoreCyanMain", (0.0, 0.0, 4.6), (0.10, 0.78, 1.0), 10500.0, radius=1.9)
    add_point("CoreCyanLow", (0.0, 0.0, 1.4), (0.12, 0.80, 1.0), 3400.0, radius=1.4)
    # Subtle radial conduit rim glow (doesn't flood the dark octagonal deck)
    for k in range(8):
        ang = k * (math.pi / 4.0)
        add_point(f"ConduitGlowPt_{k}", (math.cos(ang) * 12.2, math.sin(ang) * 12.2, 0.85), (0.10, 0.78, 1.0), 150.0, radius=0.55)

    # Warm amber pools at EVERY fortified parapet, bridge sconce, & cliff-base tunnel alcove
    amber_col = (1.0, 0.54, 0.16)
    for idx, (lx, ly, lz) in enumerate(amber_lamps):
        pwr = 1400.0 if ly < -41.0 and lz < 7.5 else 540.0
        add_point(f"AmberLamp_{idx}", (lx, ly, lz + 0.12), amber_col, pwr, radius=0.28)


def bake_ao_pass(terrain_obj, arch_objs):
    scene = bpy.context.scene
    scene.cycles.samples = 16
    scene.cycles.bake_type = "EMIT"
    ao_mat = bpy.data.materials.new("TempBake_AO")
    ao_mat.use_nodes = True
    nodes, links = ao_mat.node_tree.nodes, ao_mat.node_tree.links
    nodes.clear()
    ao_node = nodes.new("ShaderNodeAmbientOcclusion")
    ao_node.samples = 12
    ao_node.inputs["Distance"].default_value = 5.0
    emit = nodes.new("ShaderNodeEmission")
    out = nodes.new("ShaderNodeOutputMaterial")
    tex_node = nodes.new("ShaderNodeTexImage")
    links.new(ao_node.outputs["AO"], emit.inputs["Color"])
    links.new(emit.outputs["Emission"], out.inputs["Surface"])
    nodes.active = tex_node

    all_objs = [terrain_obj] + arch_objs
    saved = {o: list(o.data.materials) for o in all_objs}
    saved_mat_idx = {}
    for o in all_objs:
        idxs = [0] * len(o.data.polygons)
        o.data.polygons.foreach_get("material_index", idxs)
        saved_mat_idx[o] = idxs
        o.data.materials.clear()
        o.data.materials.append(ao_mat)

    t_img = create_blank_image("sector09_terrain_ao.png", 2048, (1.0, 1.0, 1.0), is_data=True)
    tex_node.image = t_img
    bpy.ops.object.select_all(action="DESELECT")
    terrain_obj.select_set(True)
    bpy.context.view_layer.objects.active = terrain_obj
    terrain_obj.data.uv_layers["LightMap"].active = True
    bpy.ops.object.bake(type="EMIT", use_clear=True, margin=6)
    t_img.filepath_raw = os.path.join(TEX_DIR, "sector09_terrain_ao.png")
    t_img.file_format = "PNG"
    t_img.save()
    bpy.data.images.remove(t_img)

    a_img = create_blank_image("sector09_arch_ao.png", 2048, (1.0, 1.0, 1.0), is_data=True)
    tex_node.image = a_img
    for idx, o in enumerate(arch_objs):
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        o.data.uv_layers["LightMap"].active = True
        bpy.ops.object.bake(type="EMIT", use_clear=(idx == 0), margin=3)
    a_img.filepath_raw = os.path.join(TEX_DIR, "sector09_arch_ao.png")
    a_img.file_format = "PNG"
    a_img.save()
    bpy.data.images.remove(a_img)

    for o, mats in saved.items():
        o.data.materials.clear()
        for m in mats:
            o.data.materials.append(m)
        o.data.polygons.foreach_set("material_index", saved_mat_idx[o])
        o.data.update()
    bpy.data.materials.remove(ao_mat)


def bake_lightmap_pass(terrain_obj, arch_objs):
    scene = bpy.context.scene
    scene.cycles.samples = 28
    scene.cycles.bake_type = "DIFFUSE"
    scene.render.bake.use_pass_direct = True
    scene.render.bake.use_pass_indirect = True
    scene.render.bake.use_pass_color = False

    all_objs = [terrain_obj] + arch_objs
    used_mats = {m for o in all_objs for m in o.data.materials if m}
    bake_nodes = {}
    for m in used_mats:
        tn = m.node_tree.nodes.new("ShaderNodeTexImage")
        m.node_tree.nodes.active = tn
        bake_nodes[m] = tn

    t_img = create_blank_image("sector09_terrain_lightmap.png", 2048, (0.0, 0.0, 0.0), is_data=False)
    for tn in bake_nodes.values():
        tn.image = t_img
    bpy.ops.object.select_all(action="DESELECT")
    terrain_obj.select_set(True)
    bpy.context.view_layer.objects.active = terrain_obj
    terrain_obj.data.uv_layers["LightMap"].active = True
    bpy.ops.object.bake(type="DIFFUSE", use_clear=True, margin=6)
    t_img.filepath_raw = os.path.join(TEX_DIR, "sector09_terrain_lightmap.png")
    t_img.file_format = "PNG"
    t_img.save()
    bpy.data.images.remove(t_img)

    a_img = create_blank_image("sector09_arch_lightmap.png", 2048, (0.0, 0.0, 0.0), is_data=False)
    for tn in bake_nodes.values():
        tn.image = a_img
    for idx, o in enumerate(arch_objs):
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        o.data.uv_layers["LightMap"].active = True
        bpy.ops.object.bake(type="DIFFUSE", use_clear=(idx == 0), margin=3)
    a_img.filepath_raw = os.path.join(TEX_DIR, "sector09_arch_lightmap.png")
    a_img.file_format = "PNG"
    a_img.save()
    bpy.data.images.remove(a_img)

    for m, tn in bake_nodes.items():
        m.node_tree.nodes.remove(tn)


def render_preview():
    scene = bpy.context.scene
    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_data.lens = 26.0
    cam_obj = bpy.data.objects.new("PreviewCam", cam_data)
    # Key-art hero framing!
    cam_obj.location = (0.0, -56.0, 32.0)
    direction = Vector((0.0, 0.0, 2.5)) - cam_obj.location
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

    m_basin = make_mat("BasinDeck", (0.16, 0.18, 0.21), metallic=0.30, roughness=0.68)
    m_plateau = make_mat("PlateauPlate", (0.22, 0.23, 0.25), metallic=0.14, roughness=0.82)
    m_ramp = make_mat("RampGrate", (0.34, 0.37, 0.41), metallic=0.62, roughness=0.46)
    m_cliff = make_mat("BasaltCliff", (0.07, 0.072, 0.080), metallic=0.06, roughness=0.92)
    m_dirt = make_mat("DirtGround", (0.18, 0.15, 0.12), metallic=0.04, roughness=0.94)
    m_concrete = make_mat("StructConcrete", (0.21, 0.22, 0.23), metallic=0.08, roughness=0.84)
    m_steel = make_mat("StructSteel", (0.14, 0.155, 0.175), metallic=0.78, roughness=0.44)
    m_trim = make_mat("StructTrim", (0.26, 0.28, 0.31), metallic=0.68, roughness=0.38)
    m_obsidian = make_mat("StructObsidian", (0.04, 0.05, 0.068), metallic=0.38, roughness=0.32)
    m_relay_obs = make_mat("RelayObsidian", (0.035, 0.045, 0.065), metallic=0.45, roughness=0.26)
    m_cyan = make_mat("GlowCyan", (0.10, 0.78, 1.0), metallic=0.1, roughness=0.12, emission=(0.10, 0.78, 1.0), emission_strength=1.8)
    m_arc = make_mat("RelayArc", (0.42, 0.92, 1.0), metallic=0.05, roughness=0.1, emission=(0.35, 0.90, 1.0), emission_strength=2.6)
    m_amber = make_mat("GlowAmber", (1.0, 0.68, 0.26), metallic=0.05, roughness=0.2, emission=(1.0, 0.56, 0.18), emission_strength=4.2)

    temp_tex_nodes = []
    temp_tex_nodes += wire_pbr_tex_for_bake(m_basin, "basin_deck")
    temp_tex_nodes += wire_pbr_tex_for_bake(m_plateau, "plateau_plate")
    temp_tex_nodes += wire_pbr_tex_for_bake(m_ramp, "ramp_grate")
    temp_tex_nodes += wire_pbr_tex_for_bake(m_cliff, "basalt_cliff")
    temp_tex_nodes += wire_pbr_tex_for_bake(m_dirt, "volcanic_dirt")
    temp_tex_nodes += wire_pbr_tex_for_bake(m_concrete, "struct_concrete")
    temp_tex_nodes += wire_pbr_tex_for_bake(m_steel, "struct_steel")
    temp_tex_nodes += wire_pbr_tex_for_bake(m_trim, "struct_steel")

    env_relay_mesh = import_env_glb_template("env_relay_core")
    env_hangar_mesh = import_env_glb_template("env_hangar_bunker")
    env_radar_mesh = import_env_glb_template("env_radar_dish")
    env_cliff_a_mesh = import_env_glb_template("env_cliff_wall_a")
    env_cliff_b_mesh = import_env_glb_template("env_cliff_wall_b")
    env_boulder_mesh = import_env_glb_template("env_boulder_cluster")
    hero_env_instances = []
    amber_lamps = []

    terrain_obj = build_terrain_mesh([m_basin, m_plateau, m_ramp, m_cliff, m_dirt])

    basin_objs, ramp_deck_objs, ramp_objs, plateau_objs, skyline_objs = [], [], [], [], []

    # 1. Central Sunken Octagonal Relay Platform (R_OCT = 20.0, plunging to z = -9.5)
    t_oct = R_OCT * math.tan(math.pi / 8.0)  # 8.284
    oct_pts = [
        (R_OCT, -t_oct), (R_OCT, t_oct), (t_oct, R_OCT), (-t_oct, R_OCT),
        (-R_OCT, t_oct), (-R_OCT, -t_oct), (-t_oct, -R_OCT), (t_oct, -R_OCT),
    ]
    for k in range(8):
        p0, p1 = oct_pts[k], oct_pts[(k + 1) % 8]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        seg_len = math.hypot(dx, dy)
        mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
        ang = math.atan2(-dy, dx)
        # Deep stepped ribbed octagonal armored skirt plunging straight into chasm
        add_box(f"OctSkirt_{k}", (seg_len + 0.5, 1.10, 9.6), (mx, my, -4.75), rot=(0, 0, ang), mat=m_concrete, bevel=0.05, group=basin_objs)
        add_box(f"OctWallBelt_{k}", (seg_len + 0.6, 1.38, 0.44), (mx * 1.01, my * 1.01, -1.65), rot=(0, 0, ang), mat=m_trim, bevel=0.04, group=basin_objs)
        add_box(f"OctCurb_{k}", (seg_len + 0.6, 0.92, 0.46), (mx, my, 0.18), rot=(0, 0, ang), mat=m_trim, bevel=0.04, group=basin_objs)
        add_box(f"OctCyanEdge_{k}", (seg_len * 0.78, 0.09, 0.07), (mx * 0.955, my * 0.955, 0.34), rot=(0, 0, ang), mat=m_cyan, group=basin_objs)
        # Vertical concrete/steel ribs + glowing cyan recessed chasm vents between ribs
        for rb in range(7):
            rt = (rb + 0.5) / 7.0
            rx, ry = p0[0] + dx * rt, p0[1] + dy * rt
            add_box(f"OctRib_{k}_{rb}", (0.46, 1.62, 9.8), (rx * 1.02, ry * 1.02, -4.75), rot=(0, 0, ang), mat=m_steel, bevel=0.04, group=basin_objs)
            if rb < 6:
                vt = (rb + 1.0) / 7.0
                vx, vy = p0[0] + dx * vt, p0[1] + dy * vt
                add_box(f"OctVentFrame_{k}_{rb}", (1.18, 0.42, 0.95), (vx * 1.032, vy * 1.032, -0.78), rot=(0, 0, ang), mat=m_steel, group=basin_objs)
                add_box(f"OctVentGlow_{k}_{rb}", (0.86, 0.20, 0.42), (vx * 1.042, vy * 1.042, -0.78), rot=(0, 0, ang), mat=m_cyan, group=basin_objs)
        add_box(f"OctCorner_{k}", (1.78, 1.78, 10.2), (p0[0], p0[1], -4.65), rot=(0, 0, k * math.pi / 4.0), mat=m_trim, bevel=0.06, group=basin_objs)

    # Recessed central south service stairway & maintenance hatchway at (0, +19.2)
    add_box("SouthStairHead", (4.2, 2.2, 0.38), (0.0, 19.3, 0.19), mat=m_steel, bevel=0.04, group=basin_objs)
    for si in range(7):
        add_box(f"SouthStair_{si}", (2.6, 0.52, 0.32), (0.0, 18.6 + si * 0.46, -0.10 - si * 0.34), mat=m_trim, bevel=0.02, group=basin_objs)
    for sx_s in (-1.45, 1.45):
        add_beam(f"SouthStairRail_{sx_s}", (sx_s, 18.5, 0.72), (sx_s, 21.6, -1.65), 0.10, m_trim, group=basin_objs)
        add_box(f"SouthStairPost_{sx_s}", (0.28, 0.28, 1.05), (sx_s, 18.5, 0.52), mat=m_steel, group=basin_objs)
        add_sphere(f"SouthStairBulb_{sx_s}", 0.10, (sx_s, 18.5, 1.12), mat=m_amber, segs=8, rings=6, group=basin_objs)
        amber_lamps.append((sx_s, 18.5, 1.14))

    # 8 True trapezoidal pie-wedge armored deck slabs cleanly framing the 8 twin-rail radial conduits
    for k in range(8):
        a_start = k * (math.pi / 4.0) + 0.105
        a_end = (k + 1) * (math.pi / 4.0) - 0.105
        ang_w = (k + 0.5) * (math.pi / 4.0)
        uw, vw = math.cos(ang_w), math.sin(ang_w)
        add_oct_wedge(f"OctWedgeIn_{k}", 7.1, 12.6, a_start, a_end, 0.0, 0.08, m_basin, group=basin_objs)
        add_oct_wedge(f"OctWedgeOut_{k}", 13.0, 18.7, a_start, a_end, 0.0, 0.085, m_basin, group=basin_objs)
        # Outer rim trim strip on cardinal/flat sides
        if k % 2 == 0:
            add_box(f"OctDeckStrip_{k}", (0.42, 4.4, 0.09), (uw * 17.9, vw * 17.9, 0.045), rot=(0, 0, -ang_w), mat=m_trim, group=basin_objs)

    # Inner octagonal glowing circuit trench (radius ~6.4) — twin-rail neon-cyan glow!
    for k in range(8):
        a0, a1 = (k + 0.5) * (math.pi / 4.0), (k + 1.5) * (math.pi / 4.0)
        p0 = (math.cos(a0) * 6.4, math.sin(a0) * 6.4)
        p1 = (math.cos(a1) * 6.4, math.sin(a1) * 6.4)
        mx, my = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
        seg_len = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        ang = math.atan2(-(p1[1] - p0[1]), p1[0] - p0[0])
        tx, ty = -math.sin(ang), math.cos(ang)
        add_box(f"InnerRingFrame_{k}", (seg_len + 0.1, 1.12, 0.08), (mx, my, 0.04), rot=(0, 0, ang), mat=m_steel, group=basin_objs)
        for roff in (-0.24, 0.24):
            add_box(f"InnerRingGlow_{k}_{roff}", (seg_len - 0.14, 0.14, 0.095), (mx + tx * roff, my - ty * roff, 0.048), rot=(0, 0, ang), mat=m_cyan, group=basin_objs)

    # 8 Wide Recessed Twin-Rail Cyan Energy Conduit Channels (4 cardinal + 4 diagonal into bridges!)
    for k in range(8):
        ang_sim = k * (math.pi / 4.0)
        ux, uy = math.cos(ang_sim), math.sin(ang_sim)
        tx, ty = -uy, ux
        r0, r1 = 4.6, R_OCT - 0.65
        c_len, rm = r1 - r0, 0.5 * (r0 + r1)
        rot_z = -ang_sim
        # Armored recessed steel trench bed & raised beveled side lips
        add_box(f"CondFrame_{k}", (c_len, 1.62, 0.07), (ux * rm, uy * rm, 0.035), rot=(0, 0, rot_z), mat=m_steel, group=basin_objs)
        for side_c in (-0.72, 0.72):
            add_box(f"CondLip_{k}_{side_c}", (c_len, 0.22, 0.12), (ux * rm + tx * side_c, uy * rm + ty * side_c, 0.06), rot=(0, 0, rot_z), mat=m_trim, bevel=0.02, group=basin_objs)
        # Twin glowing cyan rails separated by dark center steel spine
        for rail_o in (-0.28, 0.28):
            add_box(f"CondGlow_{k}_{rail_o}", (c_len - 0.18, 0.17, 0.092), (ux * rm + tx * rail_o, uy * rm + ty * rail_o, 0.046), rot=(0, 0, rot_z), mat=m_cyan, group=basin_objs)
        # Cross-grate clamps + outer armored junction box cap
        for bi in range(5):
            rb = r0 + c_len * (0.12 + bi * 0.19)
            add_box(f"CondGrate_{k}_{bi}", (0.34, 1.72, 0.12), (ux * rb, uy * rb, 0.06), rot=(0, 0, rot_z), mat=m_trim, bevel=0.02, group=basin_objs)
        add_box(f"CondCap_{k}", (1.05, 1.92, 0.18), (ux * (r1 + 0.1), uy * (r1 + 0.1), 0.09), rot=(0, 0, rot_z), mat=m_concrete, bevel=0.03, group=basin_objs)

    # Hero Fractured Obsidian Relay Core at (0, 0) — open plasma cavity centered at z = 4.6
    if env_relay_mesh is not None:
        spawn_env_instance("HeroEnv_RelayCore_Main", env_relay_mesh, (0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1), out_list=hero_env_instances)
    relay_float = bpy.data.objects.new("RelayCore_Float", None)
    relay_float.location = (0, 0, 4.6)
    bpy.context.collection.objects.link(relay_float)
    add_sphere("RelayCore_Orb", 0.92, (0, 0, 0), mat=m_cyan, segs=18, rings=12, parent=relay_float)

    relay_arcs = bpy.data.objects.new("RelayCore_Arcs", None)
    relay_arcs.location = (0, 0, 4.6)
    bpy.context.collection.objects.link(relay_arcs)
    # 34 ultra-thin jagged electric lightning arcs (12 claw->core, 14 wing/shard arcs, 8 skyward spears!)
    for k in range(34):
        ang = (math.pi * 2.0 * k) / 34.0
        if k < 12:
            claw_a = math.pi * 0.25 + (k % 4) * (math.pi * 0.5)
            p0 = (math.cos(claw_a) * 2.22, math.sin(claw_a) * 2.22, 0.45 + (k // 4) * 0.32)
            p1 = (math.cos(claw_a + 0.18 * (k % 3 - 1)) * 0.52, math.sin(claw_a + 0.18 * (k % 3 - 1)) * 0.52, -0.15 + (k // 4) * 0.28)
            th = 0.036
        elif k < 26:
            a2 = ang + 1.15
            p0 = (math.cos(ang) * 1.65, math.sin(ang) * 1.65, -1.6 + (k % 5) * 0.95)
            p1 = (math.cos(a2) * 1.72, math.sin(a2) * 1.72, -0.4 + (k % 5) * 0.95)
            th = 0.034
        else:
            # 8 soaring jagged lightning arcs shooting skyward to z = 12.2!
            p0 = (math.cos(ang) * 0.42, math.sin(ang) * 0.42, 0.8 + (k % 2) * 0.6)
            p1 = (math.cos(ang + 0.35) * (0.28 + (k % 3) * 0.22), math.sin(ang + 0.35) * (0.28 + (k % 3) * 0.22), 5.8 + (k % 4) * 0.65)
            th = 0.042
        create_lightning_arc(f"RelayArc_{k}", p0, p1, seed=211 + k * 37, mat=m_arc, thickness=th, segs=9, parent=relay_arcs)

    # 2. Four Iconic Diagonal 45° Armored Steel-Grate Bridges (EXACT match to terrain.rs!)
    bridge_len_flat = R_CRATER - R_OCT  # 12.0
    bridge_slope = math.atan2(PLAT_Z, bridge_len_flat)
    deck_len = math.hypot(bridge_len_flat, PLAT_Z) + 0.85
    bridge_w = BRIDGE_HW * 2.0  # 8.4
    u_mid = 0.5 * (R_OCT + R_CRATER)  # 26.0
    cos_b = math.cos(bridge_slope)

    for sx in (-1, 1):
        for sy in (-1, 1):
            cx = sx * u_mid * INV_SQRT2
            cy = sy * u_mid * INV_SQRT2
            ux, uy = sx * INV_SQRT2, sy * INV_SQRT2
            tx, ty = -uy, ux
            yaw_bl = math.atan2(-uy, ux)
            pitch_bl = -bridge_slope

            # Solid walkable steel-grate deck slab (raycast target!)
            add_box(
                f"DiagBridgeDeck_{sx}_{sy}",
                (deck_len, bridge_w, 0.48),
                (cx, cy, PLAT_Z * 0.5 - 0.24 * cos_b),
                rot=(0, pitch_bl, yaw_bl),
                mat=m_ramp,
                bevel=0.03,
                group=ramp_deck_objs,
            )
            # 20 crisp transverse steel grate ribs + heavy mid-span expansion rib
            for ri in range(20):
                t = (ri + 0.5) / 20.0
                ur = R_OCT + t * bridge_len_flat
                zr = t * PLAT_Z
                is_exp = (ri == 9 or ri == 10)
                add_box(
                    f"DiagRib_{sx}_{sy}_{ri}",
                    (0.28 if is_exp else 0.14, bridge_w - 0.30, 0.08 if is_exp else 0.055),
                    (ux * ur, uy * ur, zr + (0.028 if is_exp else 0.015)),
                    rot=(0, pitch_bl, yaw_bl),
                    mat=m_trim if not is_exp else m_steel,
                    group=ramp_objs,
                )
            # Central longitudinal divider spine beam splitting bridge into twin lanes
            add_box(f"DiagRunner_{sx}_{sy}", (deck_len - 0.2, 0.42, 0.09), (cx, cy, PLAT_Z * 0.5 + 0.03), rot=(0, pitch_bl, yaw_bl), mat=m_trim, bevel=0.02, group=ramp_objs)
            for l_off in (-2.05, 2.05):
                add_box(f"DiagSubRunner_{sx}_{sy}_{l_off}", (deck_len - 0.3, 0.18, 0.06), (cx + tx * l_off, cy + ty * l_off, PLAT_Z * 0.5 + 0.015), rot=(0, pitch_bl, yaw_bl), mat=m_steel, group=ramp_objs)

            # Heavy stepped armored concrete/steel side girders + bolted stanchions + double tubular guardrails
            for side_s in (-1, 1):
                gy = side_s * (BRIDGE_HW + 0.34)
                gx_w, gy_w = cx + tx * gy, cy + ty * gy
                add_box(f"DiagGirder_{sx}_{sy}_{side_s}", (deck_len + 0.25, 0.78, 1.12), (gx_w, gy_w, PLAT_Z * 0.5 + 0.06), rot=(0, pitch_bl, yaw_bl), mat=m_steel, bevel=0.04, group=ramp_objs)
                add_box(f"DiagCurbCap_{sx}_{sy}_{side_s}", (deck_len + 0.2, 0.92, 0.16), (gx_w, gy_w, PLAT_Z * 0.5 + 0.56), rot=(0, pitch_bl, yaw_bl), mat=m_trim, bevel=0.02, group=ramp_objs)
                add_box(f"DiagRailHi_{sx}_{sy}_{side_s}", (deck_len, 0.11, 0.11), (gx_w, gy_w, PLAT_Z * 0.5 + 1.04), rot=(0, pitch_bl, yaw_bl), mat=m_trim, group=ramp_objs)
                add_box(f"DiagRailMid_{sx}_{sy}_{side_s}", (deck_len, 0.09, 0.09), (gx_w, gy_w, PLAT_Z * 0.5 + 0.78), rot=(0, pitch_bl, yaw_bl), mat=m_trim, group=ramp_objs)
                for pi in range(9):
                    pt = pi / 8.0
                    up = R_OCT + pt * bridge_len_flat
                    zp = pt * PLAT_Z
                    add_box(f"DiagPost_{sx}_{sy}_{side_s}_{pi}", (0.20, 0.22, 0.96), (ux * up + tx * gy, uy * up + ty * gy, zp + 0.58), rot=(0, 0, yaw_bl), mat=m_steel, group=ramp_objs)

                # Warm amber bridge lamps: 4 corners + 2 mid-span sconces (24 total!)
                for u_end, z_end in [(R_OCT - 0.12, 0.0), (u_mid, PLAT_Z * 0.5), (R_CRATER + 0.12, PLAT_Z)]:
                    lx = ux * u_end + tx * (side_s * (BRIDGE_HW + 0.40))
                    ly = uy * u_end + ty * (side_s * (BRIDGE_HW + 0.40))
                    add_box(f"DiagLampPost_{sx}_{sy}_{side_s}_{u_end:.0f}", (0.28, 0.28, 1.18), (lx, ly, z_end + 0.59), rot=(0, 0, yaw_bl), mat=m_steel, bevel=0.03, group=ramp_objs)
                    add_box(f"DiagLampCap_{sx}_{sy}_{side_s}_{u_end:.0f}", (0.42, 0.42, 0.10), (lx, ly, z_end + 1.32), rot=(0, 0, yaw_bl), mat=m_trim, bevel=0.02, group=ramp_objs)
                    add_sphere(f"DiagLampBulb_{sx}_{sy}_{side_s}_{u_end:.0f}", 0.12, (lx, ly, z_end + 1.20), mat=m_amber, segs=8, rings=6, group=ramp_objs)
                    amber_lamps.append((lx, ly, z_end + 1.22))

            # Massive under-bridge concrete abutment piers & steel X-trusses descending to z = -9.5
            for u_pier, z_top_p in [(R_OCT + 1.2, 0.1), (u_mid, 1.4), (R_CRATER - 1.2, 2.75)]:
                for p_off in (-3.6, 0.0, 3.6):
                    px = ux * u_pier + tx * p_off
                    py = uy * u_pier + ty * p_off
                    ph = z_top_p - CHASM_Z
                    add_box(f"DiagPier_{sx}_{sy}_{u_pier:.0f}_{p_off}", (1.30, 1.30, ph), (px, py, CHASM_Z + ph * 0.5), rot=(0, 0, yaw_bl), mat=m_concrete, bevel=0.04, group=ramp_objs)
            for u_x in (23.5, 28.5):
                zx_top = PLAT_Z * ((u_x - R_OCT) / bridge_len_flat) - 0.6
                pa = (ux * u_x - tx * 3.6, uy * u_x - ty * 3.6, zx_top)
                pb = (ux * u_x + tx * 3.6, uy * u_x + ty * 3.6, zx_top - 6.0)
                pc = (ux * u_x + tx * 3.6, uy * u_x + ty * 3.6, zx_top)
                pd = (ux * u_x - tx * 3.6, uy * u_x - ty * 3.6, zx_top - 6.0)
                add_beam(f"DiagTrussA_{sx}_{sy}_{u_x}", pa, pb, 0.30, m_steel, group=ramp_objs)
                add_beam(f"DiagTrussB_{sx}_{sy}_{u_x}", pc, pd, 0.30, m_steel, group=ramp_objs)

    # 3. Massive Fortified Twin-Bastion Retaining Walls (exact C-shaped octagon hug!)
    t_crater = R_CRATER * math.tan(math.pi / 8.0)  # 13.255
    for sx in (-1, 1):
        build_fortified_wall_span(
            f"BastionInner_{sx}", (sx * R_CRATER, -t_crater), (sx * R_CRATER, t_crater),
            PLAT_Z, CHASM_Z, m_concrete, m_steel, m_trim, m_amber, plateau_objs, amber_lamps,
            lamp_step=5.2, inner_side=-sx,
        )
        for sy in (-1, 1):
            p_b_outer = (sx * (R_CRATER * INV_SQRT2 - (BRIDGE_HW + 0.4) * INV_SQRT2), sy * (R_CRATER * INV_SQRT2 + (BRIDGE_HW + 0.4) * INV_SQRT2))
            p_b_inner = (sx * (R_CRATER * INV_SQRT2 + (BRIDGE_HW + 0.4) * INV_SQRT2), sy * (R_CRATER * INV_SQRT2 - (BRIDGE_HW + 0.4) * INV_SQRT2))
            p_corner_mid = (sx * R_CRATER, sy * t_crater)
            p_corner_ns = (sx * R_OCT, sy * R_CRATER)
            build_fortified_wall_span(
                f"BastionDiagLo_{sx}_{sy}", p_corner_mid, p_b_inner,
                PLAT_Z, CHASM_Z, m_concrete, m_steel, m_trim, m_amber, plateau_objs, amber_lamps,
                lamp_step=4.2, inner_side=-sx * sy,
            )
            build_fortified_wall_span(
                f"BastionDiagHi_{sx}_{sy}", p_b_outer, p_corner_ns,
                PLAT_Z, CHASM_Z, m_concrete, m_steel, m_trim, m_amber, plateau_objs, amber_lamps,
                lamp_step=4.2, inner_side=-sx * sy,
            )
            build_fortified_wall_span(
                f"BastionSide_{sx}_{sy}", (sx * R_OCT, sy * R_CRATER), (sx * R_OCT, sy * 36.5),
                PLAT_Z, CHASM_Z, m_concrete, m_steel, m_trim, m_amber, plateau_objs, amber_lamps,
                lamp_step=4.2, inner_side=-sx,
            )
            # Outer N/S perimeter fortress wall chamfered smoothly into rear wall
            build_fortified_wall_span(
                f"BastionOuterNS_{sx}_{sy}", (sx * R_OCT, sy * 36.5), (sx * 52.5, sy * 36.5),
                PLAT_Z, -2.5, m_concrete, m_steel, m_trim, m_amber, plateau_objs, amber_lamps,
                lamp_step=6.2, inner_side=sy,
            )
            build_fortified_wall_span(
                f"BastionChamfer_{sx}_{sy}", (sx * 52.5, sy * 36.5), (sx * 56.5, sy * 32.5),
                PLAT_Z, -2.5, m_concrete, m_steel, m_trim, m_amber, plateau_objs, amber_lamps,
                lamp_step=5.0, inner_side=sx * sy, add_end_pylons=False,
            )
        build_fortified_wall_span(
            f"BastionRear_{sx}", (sx * 56.5, -32.5), (sx * 56.5, 32.5),
            PLAT_Z, -2.5, m_concrete, m_steel, m_trim, m_amber, plateau_objs, amber_lamps,
            lamp_step=7.8, inner_side=sx,
        )

    # 4. Dense Concept Hero Props (Hangars + Silos/Pipes/HVAC, Cranes, Stacked Containers, Barriers, Comms!)
    for sx in (-1, 1):
        yaw_in = 0.0 if sx < 0 else math.pi
        if env_hangar_mesh is not None:
            spawn_env_instance(f"HeroEnv_HangarNW_{sx}", env_hangar_mesh, (sx * 51.4, -24.0, PLAT_Z), rot=(0, 0, yaw_in - sx * 0.42), scale=(1.45, 1.45, 1.45), out_list=hero_env_instances)
            spawn_env_instance(f"HeroEnv_HangarSW_{sx}", env_hangar_mesh, (sx * 52.2, 24.0, PLAT_Z), rot=(0, 0, yaw_in + sx * 0.35), scale=(1.22, 1.22, 1.22), out_list=hero_env_instances)
        # Flanking horizontal cylindrical fuel silos, pipes & rooftop/side HVAC vents near hangars
        for sy_h in (-1, 1):
            add_cyl(f"FuelSiloA_{sx}_{sy_h}", 0.85, 0.85, 4.4, 14, (sx * 45.8, sy_h * 32.2, PLAT_Z + 1.15), rot=(0, math.pi * 0.5, 0), mat=m_trim, group=plateau_objs, smooth=True)
            add_cyl(f"FuelSiloB_{sx}_{sy_h}", 0.85, 0.85, 4.4, 14, (sx * 45.8, sy_h * 34.1, PLAT_Z + 1.15), rot=(0, math.pi * 0.5, 0), mat=m_concrete, group=plateau_objs, smooth=True)
            for cr_o in (-1.4, 1.4):
                add_box(f"SiloCradle_{sx}_{sy_h}_{cr_o}", (0.38, 3.2, 0.65), (sx * (45.8 + cr_o), sy_h * 33.15, PLAT_Z + 0.32), mat=m_steel, group=plateau_objs)
            add_beam(f"FuelPipe_{sx}_{sy_h}", (sx * 43.4, sy_h * 32.2, PLAT_Z + 0.65), (sx * 39.2, sy_h * 33.6, PLAT_Z + 0.65), 0.22, m_trim, group=plateau_objs)
            # HVAC condenser box + exhaust stack flanking apron
            add_box(f"HVAC_{sx}_{sy_h}", (1.8, 1.2, 1.15), (sx * 54.0, sy_h * 15.2, PLAT_Z + 0.58), mat=m_steel, bevel=0.05, group=plateau_objs)
            add_cyl(f"ExhaustStack_{sx}_{sy_h}", 0.24, 0.20, 2.8, 10, (sx * 54.2, sy_h * 14.0, PLAT_Z + 1.4), mat=m_trim, group=plateau_objs)
            # Amber doorway beacon on hangar apron
            amber_lamps.append((sx * 48.0, sy_h * 22.8, PLAT_Z + 2.6))

        # Twin open-lattice gantry cranes perched on northern chasm rim overlooking dirt canyon
        build_gantry_crane(f"N_{sx}_0", sx * 27.8, -33.4, PLAT_Z, math.pi * 0.25 if sx < 0 else math.pi * 0.75, m_steel, m_trim, m_amber, plateau_objs, amber_lamps)
        build_gantry_crane(f"N_{sx}_1", sx * 41.2, -34.2, PLAT_Z, math.pi * 0.45 if sx < 0 else math.pi * 0.55, m_steel, m_trim, m_amber, plateau_objs, amber_lamps)

        # Dense clustered shipping containers, crate pallets, drums, cable reels & jersey barriers along bastion edges
        for sy in (-1, 1):
            cx_c, cy_c = sx * 35.0, sy * 34.4
            add_box(f"ContainerA_{sx}_{sy}", (2.8, 1.35, 1.28), (cx_c, cy_c, PLAT_Z + 0.64), rot=(0, 0, 0.14 * sx * sy), mat=m_steel, bevel=0.05, group=plateau_objs)
            add_box(f"ContainerB_{sx}_{sy}", (2.6, 1.28, 1.20), (cx_c + sx * 0.45, cy_c - sy * 0.18, PLAT_Z + 1.88), rot=(0, 0, -0.08 * sx * sy), mat=m_trim, bevel=0.04, group=plateau_objs)
            add_box(f"ContainerC_{sx}_{sy}", (2.4, 1.25, 1.18), (sx * 23.6, sy * 34.2, PLAT_Z + 0.59), rot=(0, 0, 0.04), mat=m_concrete, bevel=0.04, group=plateau_objs)
            # Ribbed cargo crates & ammo pallet stacks
            add_box(f"CrateA_{sx}_{sy}", (1.15, 1.05, 0.85), (sx * 48.2, sy * 15.8, PLAT_Z + 0.42), rot=(0, 0, 0.28), mat=m_trim, bevel=0.04, group=plateau_objs)
            add_box(f"CrateB_{sx}_{sy}", (0.88, 0.88, 0.68), (sx * 46.9, sy * 16.3, PLAT_Z + 0.34), rot=(0, 0, -0.35), mat=m_concrete, bevel=0.03, group=plateau_objs)
            add_box(f"CrateC_{sx}_{sy}", (0.72, 0.72, 0.58), (sx * 47.7, sy * 15.7, PLAT_Z + 1.12), rot=(0, 0, 0.55), mat=m_steel, bevel=0.03, group=plateau_objs)
            # Fuel drums + cable reels
            for di, (dx_o, dy_o) in enumerate([(0.0, 0.0), (0.62, -0.45), (-0.52, -0.58)]):
                add_cyl(f"Drum_{sx}_{sy}_{di}", 0.28, 0.28, 0.82, 10, (sx * 33.8 + dx_o, sy * 13.5 + dy_o, PLAT_Z + 0.41), mat=m_trim if di % 2 == 0 else m_steel, group=plateau_objs)
            add_cyl(f"Reel_{sx}_{sy}", 0.56, 0.56, 0.48, 12, (sx * 53.8, sy * 10.5, PLAT_Z + 0.56), rot=(math.pi * 0.5, 0, 0.4), mat=m_steel, group=plateau_objs)
            # Concrete jersey barriers positioned cleanly on West/East bastion deck beside BastionInner
            for bi in range(2):
                add_box(f"Barrier_{sx}_{sy}_{bi}", (1.8, 0.46, 0.62), (sx * 33.8, sy * (8.2 + bi * 2.4), PLAT_Z + 0.31), rot=(0, 0, math.pi * 0.5 + 0.06 * sx), mat=m_concrete, bevel=0.06, group=plateau_objs)
            # Perimeter comms antenna pole
            add_cyl(f"CommsPole_{sx}_{sy}", 0.09, 0.05, 4.8, 8, (sx * 54.8, sy * 30.2, PLAT_Z + 2.4), mat=m_trim, group=plateau_objs)
            add_sphere(f"CommsBeacon_{sx}_{sy}", 0.11, (sx * 54.8, sy * 30.2, PLAT_Z + 4.86), mat=m_amber, segs=8, rings=6, group=plateau_objs)
            amber_lamps.append((sx * 54.8, sy * 30.2, PLAT_Z + 4.88))

    # 5. Monumental Overlapping 3D Photogrammetry Basalt Cliffs (ZERO stretched heightmap strips!)
    cliff_placements = []
    # Tight 360° chasm crater wall wrapping all 8 sides beneath twin bastions & right alongside bridges
    for k in range(28):
        ang = (k / 28.0) * math.pi * 2.0
        ca, sa = math.cos(ang), math.sin(ang)
        u_t, v_t = diag_uv(ca * 27.5, sa * 27.5)
        if R_OCT < u_t < R_CRATER and v_t < 4.8:
            continue
        r_c = 28.8 if (k % 2 == 0) else 31.2
        cliff_placements.append((ca * r_c, sa * r_c, -6.8 if k % 2 == 0 else -5.4, (1.28, 1.18, 1.38), k * 0.62, "a" if k % 2 == 0 else "b"))
    # Complete multi-tier North & South chasm crater wall coverage (completely hides vertical heightmap drop at y=-21..-34!)
    for cx_n in (-18.0, -12.0, -6.0, 0.0, 6.0, 12.0, 18.0):
        cliff_placements.append((cx_n, -27.2, -3.8, (1.78, 1.55, 2.08), cx_n * 0.29, "a" if int(abs(cx_n)) % 2 == 0 else "b"))
        cliff_placements.append((cx_n, -31.8, -1.6, (1.88, 1.65, 2.18), -cx_n * 0.23, "b" if int(abs(cx_n)) % 2 == 0 else "a"))
    for cx_s in (-18.0, -12.5, -6.5, 0.0, 6.5, 12.5, 18.0):
        cliff_placements.append((cx_s, 28.8, -6.4, (1.35, 1.20, 1.44), -cx_s * 0.33, "b" if int(abs(cx_s)) % 2 == 0 else "a"))
    # East & West inner chasm rock shelves directly beneath BastionInner seawall skirts
    for sx in (-1, 1):
        for cy in (-10.5, -3.5, 3.5, 10.5):
            cliff_placements.append((sx * 28.8, cy, -6.2, (1.42, 1.38, 1.56), sx * 1.4 + cy * 0.17, "a" if cy in (-10.5, 3.5) else "b"))

    # Towering sheer North-West & North-East Mesa escarpments (flat top at z=17.5 so radar dishes silhouette cleanly!)
    for mx_p in (-58, -46, -34, -22, 22, 34, 46, 58):
        if mx_p in (-34, -22, 22, 34):
            cliff_placements.append((mx_p, -46.2, -1.2, (2.10, 1.60, 2.15), mx_p * 0.21, "a" if (abs(mx_p) % 24 == 10) else "b"))
            cliff_placements.append((mx_p + (2.5 if mx_p < 0 else -2.5), -52.2, 1.6, (2.05, 1.70, 2.10), mx_p * 0.37, "b"))
        else:
            cliff_placements.append((mx_p, -46.5, 0.8, (2.15, 1.65, 2.55), mx_p * 0.21, "a" if (abs(mx_p) % 24 == 10) else "b"))
            cliff_placements.append((mx_p + (2.5 if mx_p < 0 else -2.5), -51.8, 4.2, (2.10, 1.75, 2.75), mx_p * 0.37, "b"))

    # Warm-amber cliff-base service tunnel / bunker alcoves recessed into NW & NE mesa cliffs!
    for sx in (-1, 1):
        ax_t, ay_t = sx * 24.5, -43.6
        add_box(f"CliffAlcoveFrame_{sx}", (5.6, 2.6, 4.2), (ax_t, ay_t, 4.9), mat=m_concrete, bevel=0.14, group=skyline_objs)
        add_box(f"CliffAlcoveRecess_{sx}", (3.4, 2.2, 2.8), (ax_t, ay_t + 0.45, 4.3), mat=m_steel, group=skyline_objs)
        add_box(f"CliffAlcoveGlow_{sx}", (2.6, 0.45, 1.6), (ax_t, ay_t + 1.15, 4.2), mat=m_amber, group=skyline_objs)
        add_box(f"CliffAlcoveAwning_{sx}", (5.8, 1.8, 0.36), (ax_t, ay_t + 1.35, 6.4), mat=m_trim, bevel=0.05, group=skyline_objs)
        amber_lamps.append((ax_t, ay_t + 2.2, 4.8))

    # Outer East & West canyon framing walls
    for sx in (-1, 1):
        for my_p in (-34, -14, 8, 28):
            cliff_placements.append((sx * 64.5, my_p, 0.8, (1.85, 1.65, 1.85), my_p * 0.19, "a"))

    for idx, (rx, ry, rz, sc, yaw, ab) in enumerate(cliff_placements):
        tmpl = env_cliff_a_mesh if (ab == "a" and env_cliff_a_mesh) else env_cliff_b_mesh
        if tmpl is not None:
            spawn_env_instance(f"HeroEnv_Cliff_{idx}", tmpl, (rx, ry, rz), rot=(0, 0, yaw), scale=sc, out_list=hero_env_instances)

    # Rugged photogrammetry basalt boulders framing the foreground South rim & chasm lips
    if env_boulder_mesh is not None:
        rim_boulders = [
            (-42, 39.2, 1.55), (-32, 38.8, 1.48), (-22, 38.5, 1.62), (-12, 38.2, 1.58),
            (-3, 39.4, 1.48), (6, 38.8, 1.56), (15, 38.4, 1.52), (25, 38.7, 1.60), (35, 39.0, 1.46), (44, 39.4, 1.52),
            (-20, -24.0, 1.08), (20, -24.0, 1.08), (-18, 25.5, 1.05), (18, 25.5, 1.05),
        ]
        for bi, (bx, by, bs) in enumerate(rim_boulders):
            spawn_env_instance(f"HeroEnv_RimBoulder_{bi}", env_boulder_mesh, (bx, by, -0.8 if by < 30 else 0.75), rot=(0, 0, bi * 1.3), scale=(bs, bs, bs * 0.92), out_list=hero_env_instances)

    # 6. Massive Orbital Radar Dish Complexes + Control Bunkers perched prominently on NW & NE Mesas!
    for side, sx in [("W", -1), ("E", 1)]:
        mz_main = visual_terrain_height(sx * 27.0, -53.5)
        mz_sec1 = visual_terrain_height(sx * 19.5, -52.5)
        mz_sec2 = visual_terrain_height(sx * 36.0, -54.0)
        if env_radar_mesh is not None:
            spawn_env_instance(f"HeroEnv_RadarMain_{side}", env_radar_mesh, (sx * 27.0, -53.5, mz_main - 0.2), rot=(0, 0, -0.75 if sx < 0 else math.pi + 0.75), scale=(1.85, 1.85, 1.85), out_list=hero_env_instances)
            spawn_env_instance(f"HeroEnv_RadarSecA_{side}", env_radar_mesh, (sx * 19.5, -52.5, mz_sec1 - 0.2), rot=(0, 0, -0.2 * sx if sx < 0 else math.pi + 0.2), scale=(1.05, 1.05, 1.05), out_list=hero_env_instances)
            spawn_env_instance(f"HeroEnv_RadarSecB_{side}", env_radar_mesh, (sx * 36.0, -54.0, mz_sec2 - 0.2), rot=(0, 0, 0.25 * sx if sx < 0 else math.pi - 0.25), scale=(0.90, 0.90, 0.90), out_list=hero_env_instances)
        # Radar control bunker shack with glowing amber slit window beside primary dish
        bz_m = visual_terrain_height(sx * 31.8, -50.8)
        add_box(f"RadarBunker_{side}", (4.4, 3.2, 2.2), (sx * 31.8, -50.8, bz_m + 0.95), mat=m_concrete, bevel=0.10, group=skyline_objs)
        add_box(f"RadarBunkerRoof_{side}", (4.6, 3.4, 0.35), (sx * 31.8, -50.8, bz_m + 2.15), mat=m_trim, bevel=0.04, group=skyline_objs)
        add_box(f"RadarBunkerWin_{side}", (2.4, 0.22, 0.42), (sx * 31.8, -49.18, bz_m + 1.35), mat=m_amber, group=skyline_objs)
        tz_m = visual_terrain_height(sx * 44.0, -52.0)
        build_lattice_tower(f"MesaTowerA_{side}", sx * 44.0, -52.0, tz_m - 0.2, 12.2, m_steel, m_trim, m_amber, skyline_objs, amber_lamps)
        tz_m2 = visual_terrain_height(sx * 16.5, -53.2)
        build_lattice_tower(f"MesaTowerB_{side}", sx * 16.5, -53.2, tz_m2 - 0.2, 9.8, m_steel, m_trim, m_amber, skyline_objs, amber_lamps)
        tz_o = visual_terrain_height(sx * 64.0, -34.0)
        build_lattice_tower(f"OuterTower_{side}", sx * 64.0, -34.0, tz_o - 0.2, 11.0, m_steel, m_trim, m_amber, skyline_objs, amber_lamps)

    # Batch static architecture (NOT HeroEnv_ linked instances so glTF exports shared buffers once!)
    arch_objs = [
        join_group("Sector09_BasinArch", basin_objs),
        join_group("Sector09_RampDeck", ramp_deck_objs),
        join_group("Sector09_Ramps", ramp_objs),
        join_group("Sector09_PlateauProps", plateau_objs),
        join_group("Sector09_Skyline", skyline_objs),
    ]
    arch_objs = [o for o in arch_objs if o is not None]
    add_uv2_atlas(arch_objs)

    temp_lights = []
    if os.environ.get("STARSIM_SKIP_BAKE") != "1":
        setup_cycles_lighting(temp_lights, amber_lamps)
        bake_ao_pass(terrain_obj, arch_objs)
        bake_lightmap_pass(terrain_obj, arch_objs)
        render_preview()
    else:
        print("STARSIM_SKIP_BAKE=1 -> skipping Cycles bake.")

    for lo in temp_lights:
        ldata = lo.data
        bpy.data.objects.remove(lo, do_unlink=True)
        bpy.data.lights.remove(ldata)
    for nt, node in temp_tex_nodes:
        nt.nodes.remove(node)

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
