import os
import math
import bpy
import bmesh
from mathutils import Euler, Vector

OUT_DIR = r"D:\Development\StarSim\assets\levels"
os.makedirs(OUT_DIR, exist_ok=True)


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


def terrain_height_sim(x, y):
    """Exact match to crates/sim-core/src/terrain.rs.
    Note: y is sim Y; in Blender we place vertices at (x, -y, h).
    """
    ax = abs(x)
    if ax <= 14.5:
        return 0.0
    if ax >= 19.5:
        return 2.4
    ay = abs(y)
    if 4.5 <= ay <= 11.5:
        return 2.4 * ((ax - 14.5) / 5.0)
    return 2.4 if ax >= 17.0 else 0.0


def add_box(name, size, loc_sim, rot=(0, 0, 0), mat=None, bevel=0.04, parent=None):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (loc_sim[0], -loc_sim[1], loc_sim[2]) if parent is None else loc_sim
    obj.rotation_euler = Euler(rot, "XYZ")
    if mat:
        obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    if parent:
        obj.parent = parent
    if bevel > 0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 2
        mod.limit_method = "ANGLE"
    return obj


def add_cyl(name, r1, r2, depth, segs, loc_sim, rot=(0, 0, 0), mat=None, parent=None):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth
    )
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (loc_sim[0], -loc_sim[1], loc_sim[2]) if parent is None else loc_sim
    obj.rotation_euler = Euler(rot, "XYZ")
    if mat:
        obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    if parent:
        obj.parent = parent
    return obj


def add_sphere(name, radius, loc_sim, mat=None, segs=18, rings=12, parent=None):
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
    bpy.context.collection.objects.link(obj)
    if parent:
        obj.parent = parent
    return obj


def create_rock_cluster(name, loc_sim, scale_xyz, seed, mat):
    """Sculpt angular faceted basalt cliff rock formation using deterministic vertex displacement."""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    for idx, v in enumerate(bm.verts):
        n = (
            math.sin(v.co.x * 3.1 + seed) * 0.24
            + math.cos(v.co.y * 4.3 + seed * 1.7) * 0.22
            + math.sin(v.co.z * 2.7 - seed) * 0.18
        )
        factor = 1.0 + n
        v.co.x *= scale_xyz[0] * factor
        v.co.y *= scale_xyz[1] * factor
        v.co.z *= scale_xyz[2] * factor
        if v.co.z < -0.2 * scale_xyz[2]:
            v.co.z = -0.2 * scale_xyz[2]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (loc_sim[0], -loc_sim[1], loc_sim[2])
    obj.rotation_euler = Euler((0, 0, (seed % 7) * 0.45), "XYZ")
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    return obj


def create_crystal_shard(name, scale_xyz, loc_local, rot, mat, parent=None):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    for v in bm.verts:
        v.co.x *= scale_xyz[0] * (0.65 if v.co.z > 0.2 else 1.0)
        v.co.y *= scale_xyz[1] * (0.65 if v.co.z > 0.2 else 1.0)
        v.co.z *= scale_xyz[2]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc_local
    obj.rotation_euler = Euler(rot, "XYZ")
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    if parent:
        obj.parent = parent
    return obj


def build_terrain_mesh(mats):
    nx, ny = 144, 112
    x_min, x_max = -36.0, 36.0
    y_min, y_max = -28.0, 28.0

    mesh = bpy.data.meshes.new("Sector09_TerrainMesh")
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    grid = []
    for j in range(ny + 1):
        row = []
        y_sim = y_min + (y_max - y_min) * (j / ny)
        for i in range(nx + 1):
            x_sim = x_min + (x_max - x_min) * (i / nx)
            h = terrain_height_sim(x_sim, y_sim)
            if abs(x_sim) > 32.5 or abs(y_sim) > 24.5:
                h -= 0.45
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
                (x0 * 0.1, y0 * 0.1),
                (x1 * 0.1, y0 * 0.1),
                (x1 * 0.1, y1 * 0.1),
                (x0 * 0.1, y1 * 0.1),
            ]
            for loop, uv in zip(face.loops, uvs):
                loop[uv_layer].uv = uv

            avg_h = 0.25 * (h00 + h10 + h11 + h01)
            max_dh = max(h00, h10, h11, h01) - min(h00, h10, h11, h01)
            mid_x = 0.5 * (x0 + x1)
            mid_y = 0.5 * (y0 + y1)

            if max_dh > 0.35:
                face.material_index = 3
            elif 14.3 <= abs(mid_x) <= 19.7 and 4.4 <= abs(mid_y) <= 11.6:
                face.material_index = 2
            elif avg_h > 1.8:
                face.material_index = 1
            else:
                face.material_index = 0

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("Sector09_Terrain", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    return obj


def build_sector09():
    clear_scene()

    m_basin = make_mat("BasinDeck", (0.075, 0.098, 0.145), metallic=0.30, roughness=0.70)
    m_plateau = make_mat("PlateauPlate", (0.098, 0.125, 0.180), metallic=0.38, roughness=0.60)
    m_ramp = make_mat("RampGrate", (0.125, 0.145, 0.195), metallic=0.58, roughness=0.46)
    m_cliff = make_mat("BasaltCliff", (0.055, 0.068, 0.095), metallic=0.14, roughness=0.86)
    m_rock = make_mat("StructBasalt", (0.075, 0.088, 0.118), metallic=0.16, roughness=0.82)
    m_steel = make_mat("StructSteel", (0.14, 0.18, 0.25), metallic=0.80, roughness=0.36)
    m_trim = make_mat("StructTrim", (0.24, 0.30, 0.42), metallic=0.74, roughness=0.30)
    m_obsidian = make_mat("StructObsidian", (0.06, 0.08, 0.12), metallic=0.55, roughness=0.28)
    m_cyan = make_mat("GlowCyan", (0.05, 0.68, 0.95), metallic=0.1, roughness=0.15, emission=(0.06, 0.80, 1.0), emission_strength=1.45)
    m_amber = make_mat("GlowAmber", (0.92, 0.48, 0.06), metallic=0.1, roughness=0.15, emission=(1.0, 0.56, 0.08), emission_strength=1.35)

    build_terrain_mesh([m_basin, m_plateau, m_ramp, m_cliff])

    # 1. Ramp Side-Rails & Amber Guide Strips on all 4 Ramps
    for sx in (-1, 1):
        for ry in (-8.0, 8.0):
            for edge in (-3.6, 3.6):
                tilt = math.atan2(2.4, 5.0) * sx
                add_box(
                    f"RampRail_{sx}_{ry}_{edge}",
                    (5.6, 0.38, 0.44),
                    (sx * 17.0, ry + edge, 1.32),
                    rot=(0, tilt, 0),
                    mat=m_steel,
                    bevel=0.03,
                )
                add_box(
                    f"RampGuide_{sx}_{ry}_{edge}",
                    (5.2, 0.11, 0.08),
                    (sx * 17.0, ry + edge * 0.92, 1.24),
                    rot=(0, tilt, 0),
                    mat=m_amber,
                    bevel=0,
                )

    # 2. Jagged Sculpted Basalt Cliff Rock Formations along West & East Ridges (outside ramps!)
    cliff_spots = [
        (-16.8, -21.5, (1.8, 2.2, 1.9), 11),
        (-17.2, -16.2, (2.1, 2.5, 2.2), 23),
        (-16.7, -2.2, (1.7, 1.9, 1.8), 37),
        (-17.1, 1.9, (1.9, 2.1, 2.1), 41),
        (-17.0, 16.0, (2.0, 2.4, 2.0), 53),
        (-16.8, 21.2, (1.8, 2.1, 1.8), 67),
        (16.8, -21.2, (1.9, 2.3, 1.9), 73),
        (17.1, -15.8, (2.2, 2.4, 2.1), 89),
        (16.9, -2.0, (1.8, 2.0, 2.0), 97),
        (17.0, 2.2, (1.8, 2.0, 1.9), 103),
        (17.2, 16.2, (2.1, 2.4, 2.2), 113),
        (16.7, 21.5, (1.9, 2.2, 1.8), 127),
    ]
    for idx, (rx, ry, sc, sd) in enumerate(cliff_spots):
        create_rock_cluster(f"CliffRock_{idx}", (rx, ry, 1.25), sc, sd, m_rock)

    # 3. Fractured Floating Crystal Orbital Relay Core at (0, 0)
    add_cyl("Relay_BaseOuter", 3.35, 2.95, 0.45, 16, (0, 0, 0.22), mat=m_steel)
    add_cyl("Relay_BaseInner", 2.65, 2.35, 0.45, 12, (0, 0, 0.62), mat=m_trim)
    add_cyl("Relay_GlowRing", 2.45, 2.30, 0.16, 16, (0, 0, 0.90), mat=m_cyan)
    for k in range(6):
        ang = (math.pi * 2.0 * k) / 6.0
        add_box(
            f"Relay_CradleClaw_{k}",
            (0.45, 0.52, 1.55),
            (math.cos(ang) * 2.05, math.sin(ang) * 2.05, 1.45),
            rot=(0, -0.35, ang),
            mat=m_steel,
            bevel=0.04,
        )

    # Floating glowing orb + fractured crystal crown (named so renderer animates gentle hover!)
    relay_float = bpy.data.objects.new("RelayCore_Float", None)
    relay_float.location = (0, 0, 2.55)
    bpy.context.collection.objects.link(relay_float)
    add_sphere("RelayCore_Orb", 0.88, (0, 0, 0), mat=m_cyan, parent=relay_float)
    for k in range(7):
        ang = (math.pi * 2.0 * k) / 7.0
        r = 1.15 if k % 2 == 0 else 0.92
        z_off = 0.25 if k % 2 == 0 else -0.15
        create_crystal_shard(
            f"RelayCrystal_{k}",
            (0.36, 0.32, 1.35 if k % 2 == 0 else 1.05),
            (math.cos(ang) * r, math.sin(ang) * r, z_off),
            (0.18 * math.sin(ang), -0.18 * math.cos(ang), ang),
            m_obsidian,
            parent=relay_float,
        )

    # Recessed glowing floor conduit trenches radiating from center basin toward all 4 ramps
    for sx in (-1, 1):
        for sy in (-1, 1):
            ang = math.atan2(-sy * 8.0, sx * 14.5)
            add_box(
                f"ConduitTrench_{sx}_{sy}",
                (14.2, 0.56, 0.04),
                (sx * 7.8, sy * 4.2, 0.02),
                rot=(0, 0, ang),
                mat=m_steel,
                bevel=0.01,
            )
            add_box(
                f"ConduitGlow_{sx}_{sy}",
                (14.0, 0.24, 0.06),
                (sx * 7.8, sy * 4.2, 0.03),
                rot=(0, 0, ang),
                mat=m_cyan,
                bevel=0,
            )

    # 4. Flanking Relay Pylons at (0, -13) and (0, +13)
    for py in (-13.0, 13.0):
        add_cyl(f"PylonBase_{py}", 1.95, 1.70, 0.55, 8, (0, py, 0.28), mat=m_steel)
        add_cyl(f"PylonShaft_{py}", 1.45, 1.08, 2.45, 8, (0, py, 1.65), mat=m_trim)
        add_cyl(f"PylonGlow_{py}", 1.22, 1.22, 0.22, 8, (0, py, 2.25), mat=m_cyan)
        add_box(f"PylonSpire_{py}", (0.22, 0.22, 1.45), (0, py, 3.45), mat=m_steel, bevel=0.02)
        add_box(f"PylonBeacon_{py}", (0.26, 0.26, 0.22), (0, py, 4.20), mat=m_cyan, bevel=0.01)

    # 5. West & East High-Ground Command Landing Pads, Bunkers, Gantry Cranes & Cargo Crates
    for sx in (-1, 1):
        add_cyl(f"Pad_{sx}", 4.7, 4.4, 0.16, 8, (sx * 24.5, 0, 2.46), mat=m_steel)
        add_cyl(f"PadRing_{sx}", 3.85, 3.85, 0.06, 8, (sx * 24.5, 0, 2.55), mat=m_amber)

        # Plateau tactical bunkers (far back corners, outside unit spawn/movement)
        for sy in (-1, 1):
            bx, by = sx * 29.8, sy * 18.2
            add_box(f"BunkerBody_{sx}_{sy}", (3.4, 4.2, 1.7), (bx, by, 3.25), mat=m_steel, bevel=0.08)
            add_box(f"BunkerRoof_{sx}_{sy}", (2.6, 3.4, 0.55), (bx, by, 4.25), mat=m_trim, bevel=0.05)
            add_box(f"BunkerDoor_{sx}_{sy}", (0.25, 1.8, 1.1), (bx - sx * 1.68, by, 2.95), mat=m_amber, bevel=0.02)

            # Industrial Gantry Crane beside landing pads
            cx, cy = sx * 29.2, sy * 7.8
            add_box(f"CraneMast_{sx}_{sy}", (0.55, 0.55, 4.2), (cx, cy, 4.5), mat=m_trim, bevel=0.03)
            add_box(f"CraneBoom_{sx}_{sy}", (3.8, 0.42, 0.42), (cx - sx * 1.4, cy, 6.4), rot=(0, 0.14 * sx, 0), mat=m_steel, bevel=0.03)
            add_box(f"CraneLight_{sx}_{sy}", (0.22, 0.22, 0.22), (cx - sx * 3.1, cy, 6.1), mat=m_amber, bevel=0)

            # Cargo Crate clusters
            add_box(f"CrateA_{sx}_{sy}", (1.1, 0.85, 0.75), (sx * 28.4, sy * 12.6, 2.78), rot=(0, 0, 0.25), mat=m_trim, bevel=0.04)
            add_box(f"CrateB_{sx}_{sy}", (0.85, 0.85, 0.62), (sx * 27.1, sy * 13.4, 2.71), rot=(0, 0, -0.3), mat=m_steel, bevel=0.04)

        # Cliffside retaining wall bollards along plateau edges outside ramps
        for by in (-20.0, -15.0, -2.5, 2.5, 15.0, 20.0):
            add_box(f"Bollard_{sx}_{by}", (0.55, 0.55, 0.85), (sx * 19.3, by, 2.82), mat=m_steel, bevel=0.04)
            add_box(f"BollardTip_{sx}_{by}", (0.30, 0.30, 0.14), (sx * 19.3, by, 3.28), mat=m_amber, bevel=0)

    # 6. Atmospheric Perimeter Orbital Dishes & Cliff Towers (outside playable arena)
    for sx, sy in [(-34.5, -21.0), (34.5, 21.0), (-34.5, 21.0), (34.5, -21.0)]:
        add_cyl(f"DishTower_{sx}_{sy}", 1.7, 1.15, 6.0, 8, (sx, sy, 2.4), mat=m_steel)
        add_cyl(f"DishBowl_{sx}_{sy}", 2.8, 0.55, 0.85, 12, (sx, sy, 5.8), rot=(0.45, -0.45 * (1 if sx > 0 else -1), 0), mat=m_trim)
        add_cyl(f"DishBeacon_{sx}_{sy}", 0.3, 0.3, 0.4, 8, (sx, sy, 6.3), mat=m_cyan)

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
