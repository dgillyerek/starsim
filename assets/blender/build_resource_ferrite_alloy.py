import bpy
import bmesh
import math
import os
import sys
import struct
import random
from mathutils import Vector, Matrix, Euler, noise
import numpy as np
from PIL import Image

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT_GLB = argv[0] if len(argv) > 0 else "/workspace/starsim-all-assets/resource_ferrite_alloy/final/resource_ferrite_alloy.glb"
TEX_DIR = argv[1] if len(argv) > 1 else "/workspace/starsim-all-assets/resource_ferrite_alloy/work/tex_v5"
TEX_SIZE = int(argv[2]) if len(argv) > 2 else 2048
BAKE_SAMPLES = int(argv[3]) if len(argv) > 3 else 24

os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(TEX_DIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = BAKE_SAMPLES
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 2
scene.cycles.ao_bounces = 2

world = bpy.data.worlds.new("BakeWorld")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
if bg:
    bg.inputs[0].default_value = (1.0, 1.0, 1.0, 1.0)
    bg.inputs[1].default_value = 1.0

TARGET_HEIGHT = 1.1921

# ==============================================================================
# PROCEDURAL GEOMETRY HELPERS
# ==============================================================================
def make_faceted_polyhedron(bm, center, radii, rot_euler, seed=1, n_planes=14,
                            subdiv_cuts=2, crack_amp=0.026, rough_amp=0.019,
                            flat_top=True, top_tilt=(0.0, 0.0), top_dist=0.88, elongate_z=1.0):
    rng = random.Random(seed)
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=2.4)

    planes = []
    if flat_top:
        tn = Vector((top_tilt[0], top_tilt[1], 1.0)).normalized()
        planes.append((tn, top_dist))
    planes.append((Vector((0.0, 0.0, -1.0)), 0.94))

    n_sides = 6
    base_ang = rng.uniform(0.0, math.pi / 3.0)
    for i in range(n_sides):
        ang = base_ang + i * (2.0 * math.pi / n_sides) + rng.uniform(-0.14, 0.14)
        tilt = rng.uniform(-0.15, 0.17)
        n = Vector((math.cos(ang), math.sin(ang), tilt)).normalized()
        d = rng.uniform(0.84, 0.97)
        planes.append((n, d))

    n_up = max(4, n_planes - n_sides - 2)
    for i in range(n_up):
        ang = base_ang + (i + 0.5) * (2.0 * math.pi / n_up) + rng.uniform(-0.20, 0.20)
        elev = rng.uniform(0.55, 0.92)
        n = Vector((math.cos(ang) * math.cos(elev), math.sin(ang) * math.cos(elev), math.sin(elev))).normalized()
        d = rng.uniform(0.86, 1.00)
        planes.append((n, d))

    for i in range(4):
        ang = base_ang + (i + 0.25) * (2.0 * math.pi / 4.0) + rng.uniform(-0.2, 0.2)
        elev = rng.uniform(-0.75, -0.45)
        n = Vector((math.cos(ang) * math.cos(elev), math.sin(ang) * math.cos(elev), math.sin(elev))).normalized()
        d = rng.uniform(0.88, 1.04)
        planes.append((n, d))

    for n, d in planes:
        geom = tmp.verts[:] + tmp.edges[:] + tmp.faces[:]
        bmesh.ops.bisect_plane(
            tmp, geom=geom, dist=1e-4,
            plane_co=n * d, plane_no=n,
            use_snap_center=False, clear_outer=True, clear_inner=False
        )
        boundary = [e for e in tmp.edges if e.is_boundary]
        if boundary:
            try:
                bmesh.ops.contextual_create(tmp, geom=boundary)
            except Exception:
                pass

    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces[:])
    bmesh.ops.triangulate(tmp, faces=tmp.faces[:])

    for _ in range(subdiv_cuts):
        bmesh.ops.subdivide_edges(
            tmp, edges=tmp.edges[:], cuts=1,
            use_grid_fill=True, smooth=0.0
        )

    seed_vec = Vector((seed * 13.7, seed * 7.3, seed * 19.1))
    tmp.verts.ensure_lookup_table()
    tmp.normal_update()
    v_norms = [v.normal.copy() for v in tmp.verts]
    for v, vn in zip(tmp.verts, v_norms):
        p = v.co + seed_vec
        n1 = noise.noise(p * 2.6)
        n2 = noise.noise(p * 6.4 + Vector((4.1, 1.7, 2.9)))
        c_raw = abs(noise.noise(p * 3.2 + Vector((9.2, -3.4, 5.1))))
        crack = -max(0.0, 0.13 - c_raw) * 5.2
        n3 = noise.noise(p * 13.0)
        disp = (n1 * 0.48 + n2 * 0.35 + n3 * 0.17) * rough_amp + crack * crack_amp
        v.co += vn * disp

    rx, ry, rz = radii
    rot_m = Euler(rot_euler, 'XYZ').to_matrix().to_4x4()
    scale_m = Matrix.Diagonal((rx, ry, rz * elongate_z, 1.0))
    xf = Matrix.Translation(Vector(center)) @ rot_m @ scale_m

    vert_map = {}
    for v in tmp.verts:
        nv = bm.verts.new(xf @ v.co)
        vert_map[v.index] = nv
    for f in tmp.faces:
        try:
            nf = bm.faces.new([vert_map[v.index] for v in f.verts])
            nf.smooth = True
        except ValueError:
            pass
    tmp.free()


def make_basalt_block(bm, center, size_xyz, rot_euler, seed=100, subdiv_cuts=2,
                      crack_amp=0.050, rough_amp=0.038, top_bevel=0.14):
    rng = random.Random(seed)
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=2.0)

    planes = []
    tn = Vector((rng.uniform(-0.14, 0.14), rng.uniform(-0.14, 0.14), 1.0)).normalized()
    planes.append((tn, 0.90))
    planes.append((Vector((0.0, 0.0, -1.0)), 0.98))

    n_sides = rng.randint(5, 7)
    base_ang = rng.uniform(0.0, math.pi)
    for i in range(n_sides):
        ang = base_ang + i * (2.0 * math.pi / n_sides) + rng.uniform(-0.22, 0.22)
        tilt = rng.uniform(-0.08, 0.22)
        n = Vector((math.cos(ang), math.sin(ang), tilt)).normalized()
        d = rng.uniform(0.76, 0.96)
        planes.append((n, d))

    for i in range(3):
        ang = base_ang + (i + 0.4) * (2.0 * math.pi / 3.0) + rng.uniform(-0.3, 0.3)
        n = Vector((math.cos(ang) * 0.65, math.sin(ang) * 0.65, 0.76)).normalized()
        d = rng.uniform(0.95 - top_bevel, 1.04)
        planes.append((n, d))

    for n, d in planes:
        geom = tmp.verts[:] + tmp.edges[:] + tmp.faces[:]
        bmesh.ops.bisect_plane(
            tmp, geom=geom, dist=1e-4,
            plane_co=n * d, plane_no=n,
            use_snap_center=False, clear_outer=True, clear_inner=False
        )
        boundary = [e for e in tmp.edges if e.is_boundary]
        if boundary:
            try:
                bmesh.ops.contextual_create(tmp, geom=boundary)
            except Exception:
                pass

    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces[:])
    bmesh.ops.triangulate(tmp, faces=tmp.faces[:])

    for _ in range(subdiv_cuts):
        bmesh.ops.subdivide_edges(
            tmp, edges=tmp.edges[:], cuts=1,
            use_grid_fill=True, smooth=0.0
        )

    seed_vec = Vector((seed * 11.3, seed * 5.9, seed * 17.7))
    tmp.verts.ensure_lookup_table()
    tmp.normal_update()
    v_norms = [v.normal.copy() for v in tmp.verts]
    for v, vn in zip(tmp.verts, v_norms):
        p = v.co + seed_vec
        n1 = noise.noise(p * 3.0)
        n2 = noise.noise(p * 7.2 + Vector((3.2, -1.8, 4.4)))
        n3 = noise.noise(p * 15.0)
        c_raw = abs(noise.noise(p * 3.0 + Vector((-5.1, 7.2, 2.3))))
        crack = -max(0.0, 0.14 - c_raw) * 6.5
        strata = math.sin(v.co.z * 10.0 + n1 * 3.0) * 0.022 * (1.0 - abs(vn.z))
        disp = (n1 * 0.45 + n2 * 0.36 + n3 * 0.19) * rough_amp + crack * crack_amp + strata
        if v.co.z < -0.80:
            disp *= 0.2
        v.co += vn * disp

    sx, sy, sz = size_xyz
    rot_m = Euler(rot_euler, 'XYZ').to_matrix().to_4x4()
    scale_m = Matrix.Diagonal((sx * 0.5, sy * 0.5, sz * 0.5, 1.0))
    xf = Matrix.Translation(Vector(center)) @ rot_m @ scale_m

    vert_map = {}
    for v in tmp.verts:
        p_w = xf @ v.co
        if p_w.z < 0.0:
            p_w.z = 0.0
        nv = bm.verts.new(p_w)
        vert_map[v.index] = nv
    for f in tmp.faces:
        try:
            nf = bm.faces.new([vert_map[v.index] for v in f.verts])
            nf.smooth = True
        except ValueError:
            pass
    tmp.free()


# ==============================================================================
# 1. BUILD METALLIC FERRITE ORE BLOCKS
# ==============================================================================
bm_ore = bmesh.new()

ore_blocks = [
    # 1. Tallest Hero Prism (slightly broader right shoulder to match concept peak!)
    ((0.16, 0.22, 0.68), (0.27, 0.24, 0.41), (-11, 16, -10), 101, 14, 3, 0.028, 0.022, (-0.16, -0.15), 0.84, 1.02),
    # 2. Upper-Left Back Ore Block
    ((-0.18, 0.29, 0.69), (0.22, 0.21, 0.26), (-10, -14, 18), 102, 14, 2, 0.026, 0.020, (-0.20, -0.15), 0.88, 1.0),
    # 3. Mid-Left Prominent Ore Block
    ((-0.46, 0.09, 0.56), (0.22, 0.21, 0.25), (-18, -24, 22), 103, 14, 2, 0.026, 0.020, (-0.15, -0.10), 0.86, 1.0),
    # 4. Big Center-Front Hero Ore Block
    ((-0.21, -0.24, 0.45), (0.28, 0.26, 0.28), (18, -16, 12), 104, 14, 3, 0.028, 0.022, (-0.12, -0.22), 0.86, 1.0),
    # 5. Big Center-Right Hero Ore Block
    ((0.31, -0.19, 0.43), (0.25, 0.24, 0.26), (14, 20, -18), 105, 14, 3, 0.026, 0.020, (0.12, -0.20), 0.86, 1.0),
    # 6. Center V-Notch Vertical Wedge Prism
    ((0.08, -0.02, 0.54), (0.12, 0.12, 0.21), (8, 14, -8), 106, 12, 2, 0.020, 0.015, (0.05, -0.15), 0.88, 1.12),
    # 7. Far-Right Upper Flank Block
    ((0.50, 0.12, 0.51), (0.20, 0.19, 0.22), (-8, 25, -22), 107, 14, 2, 0.024, 0.018, (0.20, -0.12), 0.88, 1.0),
    # 8. Small Slender Wedge between Tall Peak and Far-Right
    ((0.35, 0.12, 0.58), (0.095, 0.095, 0.175), (-10, 20, -15), 108, 12, 1, 0.018, 0.013, (0.10, -0.10), 0.90, 1.1),
    # 9. Front-Center-Low Dodecahedron
    ((0.08, -0.43, 0.26), (0.15, 0.145, 0.145), (22, 6, 14), 109, 14, 2, 0.022, 0.017, (-0.10, -0.18), 0.88, 1.0),
    # 10. Left-Mid Small Ore Block
    ((-0.57, -0.12, 0.34), (0.13, 0.12, 0.13), (12, -24, 28), 110, 12, 2, 0.020, 0.015, (-0.15, -0.12), 0.90, 1.0),
    # 11. Front-Left-Mid Small Ore Block
    ((-0.44, -0.43, 0.25), (0.10, 0.10, 0.10), (20, -18, 16), 111, 12, 1, 0.018, 0.014, (-0.10, -0.15), 0.90, 1.0),
    # 12. Small Upper-Left Wedge
    ((-0.30, 0.14, 0.65), (0.08, 0.08, 0.13), (-14, -20, 10), 112, 12, 1, 0.016, 0.012, (-0.10, -0.10), 0.90, 1.0),
    # Back-side filler ore blocks
    ((-0.04, 0.43, 0.45), (0.24, 0.22, 0.27), (-22, -8, 14), 113, 12, 2, 0.022, 0.016, (0.0, 0.15), 0.90, 1.0),
    ((0.34, 0.37, 0.41), (0.21, 0.20, 0.23), (-18, 22, -16), 114, 12, 2, 0.022, 0.016, (0.1, 0.15), 0.90, 1.0),
    ((-0.41, 0.33, 0.39), (0.20, 0.19, 0.21), (-20, -24, 20), 115, 12, 2, 0.022, 0.016, (-0.1, 0.15), 0.90, 1.0),

    # Tiny accent ore chips on basalt shelves
    ((-0.08, -0.54, 0.22), (0.044, 0.042, 0.042), (15, -10, 25), 120, 10, 1, 0.014, 0.012, (0, 0), 0.92, 1.0),
    ((0.24, -0.51, 0.22), (0.044, 0.042, 0.042), (18, 12, -18), 121, 10, 1, 0.014, 0.012, (0, 0), 0.92, 1.0),
    ((0.57, -0.22, 0.31), (0.050, 0.048, 0.048), (14, 20, -10), 122, 10, 1, 0.014, 0.012, (0, 0), 0.92, 1.0),
    ((-0.34, -0.55, 0.21), (0.028, 0.028, 0.026), (10, -12, 30), 123, 10, 1, 0.012, 0.010, (0, 0), 0.92, 1.0),

    # Scattered ground satellite ore nuggets (tucked cleanly onto concept positions!)
    ((-0.85, 0.18, 0.14), (0.140, 0.132, 0.140), (10, -20, 18), 130, 12, 2, 0.020, 0.016, (-0.15, -0.10), 0.90, 1.0),
    ((-0.71, -0.61, 0.13), (0.145, 0.14, 0.14), (18, -14, 22), 131, 14, 2, 0.022, 0.016, (-0.12, -0.15), 0.88, 1.0),
    ((0.48, -0.71, 0.155), (0.168, 0.160, 0.160), (16, 18, -16), 132, 14, 2, 0.022, 0.017, (0.10, -0.15), 0.88, 1.0),
    ((0.28, -0.87, 0.064), (0.070, 0.068, 0.066), (14, 10, 28), 133, 12, 1, 0.015, 0.012, (0, -0.10), 0.90, 1.0),
    ((0.79, 0.10, 0.125), (0.132, 0.122, 0.128), (12, 24, -22), 134, 12, 2, 0.020, 0.015, (0.15, -0.10), 0.90, 1.0),
    ((0.86, -0.40, 0.075), (0.080, 0.076, 0.076), (16, 18, 12), 135, 12, 1, 0.015, 0.012, (0.10, -0.10), 0.90, 1.0),
    ((-1.03, -0.16, 0.024), (0.032, 0.028, 0.025), (10, -8, 40), 136, 10, 1, 0.010, 0.010, (0, 0), 0.92, 1.0),
]

for (c, rad, rot_deg, seed, np_, sub, cr, rg, tt, td, ez) in ore_blocks:
    rot_r = tuple(math.radians(a) for a in rot_deg)
    make_faceted_polyhedron(bm_ore, c, rad, rot_r, seed=seed, n_planes=np_,
                            subdiv_cuts=sub, crack_amp=cr, rough_amp=rg,
                            flat_top=True, top_tilt=tt, top_dist=td, elongate_z=ez)

# ==============================================================================
# 2. BUILD DARK FRACTURED BASALT ROCK BASE
# ==============================================================================
bm_basalt = bmesh.new()

basalt_blocks = [
    ((-0.42, -0.49, 0.135), (0.50, 0.45, 0.28), (4, -6, 18), 201, 2, 0.050, 0.038),
    ((-0.17, -0.70, 0.115), (0.29, 0.29, 0.24), (8, -4, -14), 202, 2, 0.042, 0.032),
    ((0.14, -0.53, 0.14), (0.54, 0.44, 0.28), (6, 5, -10), 203, 2, 0.050, 0.038),
    ((-0.70, -0.22, 0.15), (0.44, 0.44, 0.30), (6, -12, 26), 204, 2, 0.044, 0.034),
    ((-0.66, 0.16, 0.16), (0.42, 0.42, 0.32), (-8, -10, 12), 205, 2, 0.042, 0.032),
    ((0.55, -0.34, 0.15), (0.44, 0.42, 0.30), (6, 10, -22), 206, 2, 0.046, 0.034),
    ((0.67, -0.02, 0.16), (0.40, 0.42, 0.32), (-4, 12, -16), 207, 2, 0.044, 0.032),
    ((0.58, 0.31, 0.16), (0.40, 0.42, 0.32), (-10, 12, -8), 208, 2, 0.040, 0.030),
    ((0.0, 0.45, 0.17), (0.94, 0.46, 0.34), (-6, 0, 5), 209, 2, 0.040, 0.030),
    ((0.0, -0.16, 0.12), (0.96, 0.80, 0.22), (0, 0, 0), 210, 2, 0.032, 0.024),

    ((-0.86, -0.38, 0.075), (0.19, 0.18, 0.16), (8, -12, 32), 220, 2, 0.030, 0.024),
    ((-0.41, -0.81, 0.06), (0.15, 0.14, 0.13), (10, -8, -20), 221, 1, 0.024, 0.018),
    ((0.05, -0.81, 0.08), (0.19, 0.17, 0.16), (12, 6, 15), 222, 2, 0.028, 0.022),
    ((0.85, -0.15, 0.065), (0.16, 0.15, 0.14), (6, 14, -28), 223, 1, 0.024, 0.018),
    ((0.75, -0.57, 0.055), (0.14, 0.13, 0.12), (8, 12, 18), 224, 1, 0.022, 0.018),

    ((-0.94, -0.10, 0.022), (0.062, 0.052, 0.046), (5, -5, 14), 230, 1, 0.014, 0.012),
    ((-0.90, -0.55, 0.024), (0.068, 0.058, 0.050), (4, -8, 42), 231, 1, 0.014, 0.012),
    ((-0.55, -0.79, 0.020), (0.052, 0.048, 0.040), (6, -4, -15), 232, 1, 0.012, 0.010),
    ((-0.23, -0.91, 0.022), (0.058, 0.050, 0.044), (8, 5, 22), 233, 1, 0.012, 0.010),
    ((0.68, -0.69, 0.018), (0.048, 0.044, 0.036), (5, 8, -30), 234, 1, 0.012, 0.010),
    ((-0.76, -0.08, 0.25), (0.044, 0.040, 0.036), (12, -10, 18), 235, 1, 0.010, 0.010),
]

for (c, sz, rot_deg, seed, sub, cr, rg) in basalt_blocks:
    rot_r = tuple(math.radians(a) for a in rot_deg)
    make_basalt_block(bm_basalt, c, sz, rot_r, seed=seed, subdiv_cuts=sub, crack_amp=cr, rough_amp=rg)

# ==============================================================================
# 3. BUILD RAZOR-THIN DEEP EMBER FISSURE STRIPS
# ==============================================================================
bm_ember = bmesh.new()
ember_spots = [
    ((0.05, -0.16, 0.29), (0.035, 0.040, 0.095)),
    ((-0.14, -0.49, 0.09), (0.028, 0.095, 0.045)),
    ((0.39, -0.43, 0.09), (0.028, 0.070, 0.042)),
]
for idx, (ec, er) in enumerate(ember_spots):
    ret = bmesh.ops.create_icosphere(bm_ember, subdivisions=1, radius=1.0)
    for v in ret["verts"]:
        p = v.co * 1.0
        n = noise.noise(p * 3.0 + Vector((idx * 5.0, 1.0, 2.0))) * 0.15
        v.co = Vector(((p.x * (1 + n)) * er[0] + ec[0],
                       (p.y * (1 + n)) * er[1] + ec[1],
                       (p.z * (1 + n)) * er[2] + ec[2]))

# ==============================================================================
# 4. PROCEDURAL PBR MATERIALS
# ==============================================================================
def make_ore_material():
    mat = bpy.data.materials.new("Mat_Ferrite_Ore")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    geom = nt.nodes.new("ShaderNodeNewGeometry")

    n_warp = nt.nodes.new("ShaderNodeTexNoise")
    n_warp.inputs["Scale"].default_value = 9.5
    n_warp.inputs["Detail"].default_value = 8.0
    nt.links.new(tex_coord.outputs["Object"], n_warp.inputs["Vector"])

    vec_mix = nt.nodes.new("ShaderNodeMix")
    vec_mix.data_type = 'VECTOR'
    vec_mix.inputs["Factor"].default_value = 0.09
    nt.links.new(tex_coord.outputs["Object"], vec_mix.inputs["A"])
    nt.links.new(n_warp.outputs["Color"], vec_mix.inputs["B"])

    n_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_macro.inputs["Scale"].default_value = 4.8
    n_macro.inputs["Detail"].default_value = 10.0
    n_macro.inputs["Roughness"].default_value = 0.68
    nt.links.new(tex_coord.outputs["Object"], n_macro.inputs["Vector"])

    n_med = nt.nodes.new("ShaderNodeTexNoise")
    n_med.inputs["Scale"].default_value = 20.0
    n_med.inputs["Detail"].default_value = 12.0
    n_med.inputs["Roughness"].default_value = 0.74
    nt.links.new(tex_coord.outputs["Object"], n_med.inputs["Vector"])

    n_fine = nt.nodes.new("ShaderNodeTexNoise")
    n_fine.inputs["Scale"].default_value = 54.0
    n_fine.inputs["Detail"].default_value = 12.0
    n_fine.inputs["Roughness"].default_value = 0.76
    nt.links.new(tex_coord.outputs["Object"], n_fine.inputs["Vector"])

    vor_chip = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_chip.feature = 'F1'
    vor_chip.inputs["Scale"].default_value = 16.0
    nt.links.new(vec_mix.outputs["Result"], vor_chip.inputs["Vector"])

    vor_edge = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_edge.feature = 'DISTANCE_TO_EDGE'
    vor_edge.inputs["Scale"].default_value = 5.4
    nt.links.new(vec_mix.outputs["Result"], vor_edge.inputs["Vector"])

    crack_ramp = nt.nodes.new("ShaderNodeValToRGB")
    crack_ramp.color_ramp.elements[0].position = 0.0
    crack_ramp.color_ramp.elements[0].color = (0.28, 0.28, 0.28, 1.0)
    crack_ramp.color_ramp.elements[1].position = 0.058
    crack_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(vor_edge.outputs["Distance"], crack_ramp.inputs["Fac"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.45

    n_comb = nt.nodes.new("ShaderNodeMix")
    n_comb.data_type = 'FLOAT'
    n_comb.inputs["Factor"].default_value = 0.35
    nt.links.new(n_macro.outputs["Fac"], n_comb.inputs["A"])
    nt.links.new(n_med.outputs["Fac"], n_comb.inputs["B"])

    mix_noise_ao = nt.nodes.new("ShaderNodeMix")
    mix_noise_ao.data_type = 'FLOAT'
    mix_noise_ao.blend_type = 'MULTIPLY'
    mix_noise_ao.inputs["Factor"].default_value = 0.70
    nt.links.new(n_comb.outputs["Result"], mix_noise_ao.inputs["A"])
    nt.links.new(ao.outputs["AO"], mix_noise_ao.inputs["B"])

    # Antique burnished copper-bronze matching concept art!
    col_ramp = nt.nodes.new("ShaderNodeValToRGB")
    elems = col_ramp.color_ramp.elements
    elems[0].position = 0.14
    elems[0].color = (0.082, 0.029, 0.010, 1.0)  # Deep dark oxidized copper
    elems[1].position = 0.82
    elems[1].color = (0.56, 0.315, 0.138, 1.0)   # Warm hammered bronze-gold
    e_mid = col_ramp.color_ramp.elements.new(0.47)
    e_mid.color = (0.29, 0.138, 0.052, 1.0)      # Rich antique bronze-copper midtone
    nt.links.new(mix_noise_ao.outputs["Result"], col_ramp.inputs["Fac"])

    mix_crack_col = nt.nodes.new("ShaderNodeMix")
    mix_crack_col.data_type = 'RGBA'
    mix_crack_col.blend_type = 'MULTIPLY'
    mix_crack_col.inputs["Factor"].default_value = 0.42
    nt.links.new(col_ramp.outputs["Color"], mix_crack_col.inputs["A"])
    nt.links.new(crack_ramp.outputs["Color"], mix_crack_col.inputs["B"])
    nt.links.new(mix_crack_col.outputs["Result"], bsdf.inputs["Base Color"])

    met_map = nt.nodes.new("ShaderNodeMapRange")
    met_map.inputs["From Min"].default_value = 0.28
    met_map.inputs["From Max"].default_value = 1.0
    met_map.inputs["To Min"].default_value = 0.68
    met_map.inputs["To Max"].default_value = 0.93
    nt.links.new(crack_ramp.outputs["Color"], met_map.inputs["Value"])
    nt.links.new(met_map.outputs["Result"], bsdf.inputs["Metallic"])

    rough_mix = nt.nodes.new("ShaderNodeMix")
    rough_mix.data_type = 'FLOAT'
    rough_mix.inputs["Factor"].default_value = 0.45
    nt.links.new(n_med.outputs["Fac"], rough_mix.inputs["A"])
    nt.links.new(vor_chip.outputs["Distance"], rough_mix.inputs["B"])

    rough_map = nt.nodes.new("ShaderNodeMapRange")
    rough_map.inputs["From Min"].default_value = 0.18
    rough_map.inputs["From Max"].default_value = 0.82
    rough_map.inputs["To Min"].default_value = 0.27
    rough_map.inputs["To Max"].default_value = 0.55
    nt.links.new(rough_mix.outputs["Result"], rough_map.inputs["Value"])
    nt.links.new(rough_map.outputs["Result"], bsdf.inputs["Roughness"])

    bump_fine = nt.nodes.new("ShaderNodeBump")
    bump_fine.inputs["Strength"].default_value = 0.48
    bump_fine.inputs["Distance"].default_value = 0.008
    nt.links.new(n_fine.outputs["Fac"], bump_fine.inputs["Height"])

    bump_chip = nt.nodes.new("ShaderNodeBump")
    bump_chip.inputs["Strength"].default_value = 0.60
    bump_chip.inputs["Distance"].default_value = 0.015
    nt.links.new(vor_chip.outputs["Distance"], bump_chip.inputs["Height"])
    nt.links.new(bump_fine.outputs["Normal"], bump_chip.inputs["Normal"])

    bump_med = nt.nodes.new("ShaderNodeBump")
    bump_med.inputs["Strength"].default_value = 0.58
    bump_med.inputs["Distance"].default_value = 0.018
    nt.links.new(n_med.outputs["Fac"], bump_med.inputs["Height"])
    nt.links.new(bump_chip.outputs["Normal"], bump_med.inputs["Normal"])

    bump_crack = nt.nodes.new("ShaderNodeBump")
    bump_crack.inputs["Strength"].default_value = 0.50
    bump_crack.inputs["Distance"].default_value = 0.014
    nt.links.new(crack_ramp.outputs["Color"], bump_crack.inputs["Height"])
    nt.links.new(bump_med.outputs["Normal"], bump_crack.inputs["Normal"])
    nt.links.new(bump_crack.outputs["Normal"], bsdf.inputs["Normal"])

    v_dist = nt.nodes.new("ShaderNodeVectorMath")
    v_dist.operation = 'DISTANCE'
    v_dist.inputs[1].default_value = (0.04, -0.22, 0.24)
    nt.links.new(geom.outputs["Position"], v_dist.inputs[0])

    dist_falloff = nt.nodes.new("ShaderNodeMapRange")
    dist_falloff.clamp = True
    dist_falloff.inputs["From Min"].default_value = 0.08
    dist_falloff.inputs["From Max"].default_value = 0.30
    dist_falloff.inputs["To Min"].default_value = 1.0
    dist_falloff.inputs["To Max"].default_value = 0.0
    nt.links.new(v_dist.outputs["Value"], dist_falloff.inputs["Value"])

    ao_inv = nt.nodes.new("ShaderNodeMapRange")
    ao_inv.clamp = True
    ao_inv.inputs["From Min"].default_value = 0.08
    ao_inv.inputs["From Max"].default_value = 0.34
    ao_inv.inputs["To Min"].default_value = 1.0
    ao_inv.inputs["To Max"].default_value = 0.0
    nt.links.new(ao.outputs["AO"], ao_inv.inputs["Value"])

    glow_fac = nt.nodes.new("ShaderNodeMath")
    glow_fac.operation = 'MULTIPLY'
    nt.links.new(dist_falloff.outputs["Result"], glow_fac.inputs[0])
    nt.links.new(ao_inv.outputs["Result"], glow_fac.inputs[1])

    glow_col = nt.nodes.new("ShaderNodeMix")
    glow_col.data_type = 'RGBA'
    glow_col.inputs["A"].default_value = (0.0, 0.0, 0.0, 1.0)
    glow_col.inputs["B"].default_value = (0.75, 0.20, 0.02, 1.0)
    nt.links.new(glow_fac.outputs["Value"], glow_col.inputs["Factor"])
    nt.links.new(glow_col.outputs["Result"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.40

    return mat


def make_basalt_material():
    mat = bpy.data.materials.new("Mat_Fractured_Basalt")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    geom = nt.nodes.new("ShaderNodeNewGeometry")

    n_warp = nt.nodes.new("ShaderNodeTexNoise")
    n_warp.inputs["Scale"].default_value = 12.0
    n_warp.inputs["Detail"].default_value = 9.0
    n_warp.inputs["Roughness"].default_value = 0.76
    nt.links.new(tex_coord.outputs["Object"], n_warp.inputs["Vector"])

    vec_mix = nt.nodes.new("ShaderNodeMix")
    vec_mix.data_type = 'VECTOR'
    vec_mix.inputs["Factor"].default_value = 0.16
    nt.links.new(tex_coord.outputs["Object"], vec_mix.inputs["A"])
    nt.links.new(n_warp.outputs["Color"], vec_mix.inputs["B"])

    n_rock = nt.nodes.new("ShaderNodeTexNoise")
    n_rock.inputs["Scale"].default_value = 12.0
    n_rock.inputs["Detail"].default_value = 14.0
    n_rock.inputs["Roughness"].default_value = 0.80
    nt.links.new(tex_coord.outputs["Object"], n_rock.inputs["Vector"])

    n_grit = nt.nodes.new("ShaderNodeTexNoise")
    n_grit.inputs["Scale"].default_value = 65.0
    n_grit.inputs["Detail"].default_value = 14.0
    n_grit.inputs["Roughness"].default_value = 0.84
    nt.links.new(tex_coord.outputs["Object"], n_grit.inputs["Vector"])

    vor_chip = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_chip.feature = 'F1'
    vor_chip.inputs["Scale"].default_value = 20.0
    nt.links.new(vec_mix.outputs["Result"], vor_chip.inputs["Vector"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = 'DISTANCE_TO_EDGE'
    vor.inputs["Scale"].default_value = 7.0
    nt.links.new(vec_mix.outputs["Result"], vor.inputs["Vector"])

    crack_ramp = nt.nodes.new("ShaderNodeValToRGB")
    crack_ramp.color_ramp.elements[0].position = 0.0
    crack_ramp.color_ramp.elements[0].color = (0.18, 0.18, 0.18, 1.0)
    crack_ramp.color_ramp.elements[1].position = 0.042
    crack_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(vor.outputs["Distance"], crack_ramp.inputs["Fac"])

    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.42

    pt_map = nt.nodes.new("ShaderNodeMapRange")
    pt_map.clamp = True
    pt_map.inputs["From Min"].default_value = 0.505
    pt_map.inputs["From Max"].default_value = 0.60
    pt_map.inputs["To Min"].default_value = 0.0
    pt_map.inputs["To Max"].default_value = 0.48
    nt.links.new(geom.outputs["Pointiness"], pt_map.inputs["Value"])

    up_map = nt.nodes.new("ShaderNodeMapRange")
    up_map.clamp = True
    up_map.inputs["From Min"].default_value = 0.42
    up_map.inputs["From Max"].default_value = 0.94
    up_map.inputs["To Min"].default_value = 0.0
    up_map.inputs["To Max"].default_value = 0.24
    nt.links.new(sep_n.outputs["Z"], up_map.inputs["Value"])

    up_grit = nt.nodes.new("ShaderNodeMath")
    up_grit.operation = 'MULTIPLY'
    nt.links.new(up_map.outputs["Result"], up_grit.inputs[0])
    nt.links.new(n_grit.outputs["Fac"], up_grit.inputs[1])

    rock_grit = nt.nodes.new("ShaderNodeMix")
    rock_grit.data_type = 'FLOAT'
    rock_grit.inputs["Factor"].default_value = 0.50
    nt.links.new(n_rock.outputs["Fac"], rock_grit.inputs["A"])
    nt.links.new(n_grit.outputs["Fac"], rock_grit.inputs["B"])

    add_up = nt.nodes.new("ShaderNodeMath")
    add_up.operation = 'ADD'
    nt.links.new(rock_grit.outputs["Result"], add_up.inputs[0])
    nt.links.new(up_grit.outputs["Value"], add_up.inputs[1])

    add_pt = nt.nodes.new("ShaderNodeMath")
    add_pt.operation = 'ADD'
    nt.links.new(add_up.outputs["Value"], add_pt.inputs[0])
    nt.links.new(pt_map.outputs["Result"], add_pt.inputs[1])

    mul_ao = nt.nodes.new("ShaderNodeMath")
    mul_ao.operation = 'MULTIPLY'
    nt.links.new(add_pt.outputs["Value"], mul_ao.inputs[0])
    nt.links.new(ao.outputs["AO"], mul_ao.inputs[1])

    col_ramp = nt.nodes.new("ShaderNodeValToRGB")
    col_ramp.color_ramp.elements[0].position = 0.16
    col_ramp.color_ramp.elements[0].color = (0.008, 0.010, 0.013, 1.0)
    col_ramp.color_ramp.elements[1].position = 0.90
    col_ramp.color_ramp.elements[1].color = (0.095, 0.104, 0.118, 1.0)
    e_mid = col_ramp.color_ramp.elements.new(0.50)
    e_mid.color = (0.024, 0.027, 0.032, 1.0)
    nt.links.new(mul_ao.outputs["Value"], col_ramp.inputs["Fac"])

    mix_crack = nt.nodes.new("ShaderNodeMix")
    mix_crack.data_type = 'RGBA'
    mix_crack.blend_type = 'MULTIPLY'
    mix_crack.inputs["Factor"].default_value = 0.48
    nt.links.new(col_ramp.outputs["Color"], mix_crack.inputs["A"])
    nt.links.new(crack_ramp.outputs["Color"], mix_crack.inputs["B"])
    nt.links.new(mix_crack.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = 0.06

    rough_map = nt.nodes.new("ShaderNodeMapRange")
    rough_map.inputs["From Min"].default_value = 0.2
    rough_map.inputs["From Max"].default_value = 0.8
    rough_map.inputs["To Min"].default_value = 0.64
    rough_map.inputs["To Max"].default_value = 0.92
    nt.links.new(n_grit.outputs["Fac"], rough_map.inputs["Value"])
    nt.links.new(rough_map.outputs["Result"], bsdf.inputs["Roughness"])

    bump_grit = nt.nodes.new("ShaderNodeBump")
    bump_grit.inputs["Strength"].default_value = 0.82
    bump_grit.inputs["Distance"].default_value = 0.012
    nt.links.new(n_grit.outputs["Fac"], bump_grit.inputs["Height"])

    bump_chip = nt.nodes.new("ShaderNodeBump")
    bump_chip.inputs["Strength"].default_value = 0.78
    bump_chip.inputs["Distance"].default_value = 0.018
    nt.links.new(vor_chip.outputs["Distance"], bump_chip.inputs["Height"])
    nt.links.new(bump_grit.outputs["Normal"], bump_chip.inputs["Normal"])

    bump_rock = nt.nodes.new("ShaderNodeBump")
    bump_rock.inputs["Strength"].default_value = 0.85
    bump_rock.inputs["Distance"].default_value = 0.028
    nt.links.new(n_rock.outputs["Fac"], bump_rock.inputs["Height"])
    nt.links.new(bump_chip.outputs["Normal"], bump_rock.inputs["Normal"])

    bump_crack = nt.nodes.new("ShaderNodeBump")
    bump_crack.inputs["Strength"].default_value = 0.55
    bump_crack.inputs["Distance"].default_value = 0.015
    nt.links.new(crack_ramp.outputs["Color"], bump_crack.inputs["Height"])
    nt.links.new(bump_rock.outputs["Normal"], bump_crack.inputs["Normal"])
    nt.links.new(bump_crack.outputs["Normal"], bsdf.inputs["Normal"])

    v_dist = nt.nodes.new("ShaderNodeVectorMath")
    v_dist.operation = 'DISTANCE'
    v_dist.inputs[1].default_value = (0.02, -0.46, 0.11)
    nt.links.new(geom.outputs["Position"], v_dist.inputs[0])

    dist_falloff = nt.nodes.new("ShaderNodeMapRange")
    dist_falloff.clamp = True
    dist_falloff.inputs["From Min"].default_value = 0.06
    dist_falloff.inputs["From Max"].default_value = 0.30
    dist_falloff.inputs["To Min"].default_value = 1.0
    dist_falloff.inputs["To Max"].default_value = 0.0
    nt.links.new(v_dist.outputs["Value"], dist_falloff.inputs["Value"])

    ao_inv = nt.nodes.new("ShaderNodeMapRange")
    ao_inv.clamp = True
    ao_inv.inputs["From Min"].default_value = 0.06
    ao_inv.inputs["From Max"].default_value = 0.26
    ao_inv.inputs["To Min"].default_value = 1.0
    ao_inv.inputs["To Max"].default_value = 0.0
    nt.links.new(ao.outputs["AO"], ao_inv.inputs["Value"])

    glow_fac = nt.nodes.new("ShaderNodeMath")
    glow_fac.operation = 'MULTIPLY'
    nt.links.new(dist_falloff.outputs["Result"], glow_fac.inputs[0])
    nt.links.new(ao_inv.outputs["Result"], glow_fac.inputs[1])

    glow_col = nt.nodes.new("ShaderNodeMix")
    glow_col.data_type = 'RGBA'
    glow_col.inputs["A"].default_value = (0.0, 0.0, 0.0, 1.0)
    glow_col.inputs["B"].default_value = (0.85, 0.24, 0.025, 1.0)
    nt.links.new(glow_fac.outputs["Value"], glow_col.inputs["Factor"])
    nt.links.new(glow_col.outputs["Result"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.48

    return mat


def make_ember_material():
    mat = bpy.data.materials.new("Mat_Ember_Core")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (0.18, 0.035, 0.006, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.9
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Emission Color"].default_value = (0.88, 0.26, 0.03, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 0.95
    return mat


mat_ore = make_ore_material()
mat_basalt = make_basalt_material()
mat_ember = make_ember_material()

def link_bm(name, bm, mat):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj

obj_ore = link_bm("ore_cluster", bm_ore, mat_ore)
obj_basalt = link_bm("basalt_base", bm_basalt, mat_basalt)
obj_ember = link_bm("ember_core", bm_ember, mat_ember)

bpy.ops.object.select_all(action='DESELECT')
obj_ore.select_set(True)
obj_basalt.select_set(True)
obj_ember.select_set(True)
bpy.context.view_layer.objects.active = obj_ore
bpy.ops.object.join()
root_obj = bpy.context.view_layer.objects.active
root_obj.name = "resource_ferrite_alloy"
root_obj.data.name = "resource_ferrite_alloy"

es_mod = root_obj.modifiers.new("EdgeSplit", 'EDGE_SPLIT')
es_mod.split_angle = math.radians(28.0)
bpy.ops.object.modifier_apply(modifier="EdgeSplit")

# Normalize exact height to TARGET_HEIGHT = 1.1921, center X/Y around 0, ground Z = 0
bpy.context.view_layer.update()
verts = root_obj.data.vertices
xs = [v.co.x for v in verts]
ys = [v.co.y for v in verts]
zs = [v.co.z for v in verts]
min_x, max_x = min(xs), max(xs)
min_y, max_y = min(ys), max(ys)
min_z, max_z = min(zs), max(zs)
cx = (min_x + max_x) * 0.5
cy = (min_y + max_y) * 0.5
scale_fac = TARGET_HEIGHT / max(max_z - min_z, 1e-5)

for v in verts:
    v.co = Vector(((v.co.x - cx) * scale_fac,
                   (v.co.y - cy) * scale_fac,
                   (v.co.z - min_z) * scale_fac))
root_obj.data.update()
print(f"Normalized mesh: verts={len(verts)}, polys={len(root_obj.data.polygons)}, scale_fac={scale_fac:.4f}")

# Smart UV Project
bpy.ops.object.select_all(action='DESELECT')
root_obj.select_set(True)
bpy.context.view_layer.objects.active = root_obj
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.006, area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
bpy.ops.object.mode_set(mode='OBJECT')

# ==============================================================================
# 5. 2K CYCLES PBR BAKING (EMIT TRICK + AO + NORMAL)
# ==============================================================================
def bake_channel(channel_name, out_path, colorspace='sRGB'):
    img = bpy.data.images.new(f"bake_{channel_name}", width=TEX_SIZE, height=TEX_SIZE, alpha=False)
    img.colorspace_settings.name = colorspace
    img.filepath_raw = out_path
    img.file_format = 'PNG'
    orig_links, temp_nodes = [], []
    used_mats = [slot.material for slot in root_obj.material_slots if slot.material]

    for mat in used_mats:
        nt = mat.node_tree
        out_node = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
        bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        img_node = nt.nodes.new("ShaderNodeTexImage")
        img_node.image = img
        for n in nt.nodes:
            n.select = False
        img_node.select = True
        nt.nodes.active = img_node
        temp_nodes.append((nt, img_node))

        if channel_name in ('NORMAL', 'AO'):
            continue

        old_link = out_node.inputs["Surface"].links[0] if out_node.inputs["Surface"].links else None
        if old_link:
            orig_links.append((nt, old_link.from_socket, out_node.inputs["Surface"]))
            nt.links.remove(old_link)
        em = nt.nodes.new("ShaderNodeEmission")
        temp_nodes.append((nt, em))

        if channel_name == 'ALBEDO':
            inp = bsdf.inputs["Base Color"]
            if inp.is_linked:
                nt.links.new(inp.links[0].from_socket, em.inputs["Color"])
            else:
                em.inputs["Color"].default_value = inp.default_value
        elif channel_name == 'ROUGH':
            inp = bsdf.inputs["Roughness"]
            if inp.is_linked:
                nt.links.new(inp.links[0].from_socket, em.inputs["Color"])
            else:
                v = inp.default_value
                em.inputs["Color"].default_value = (v, v, v, 1.0)
        elif channel_name == 'METAL':
            inp = bsdf.inputs["Metallic"]
            if inp.is_linked:
                nt.links.new(inp.links[0].from_socket, em.inputs["Color"])
            else:
                v = inp.default_value
                em.inputs["Color"].default_value = (v, v, v, 1.0)
        elif channel_name == 'EMISSIVE':
            inp_c = bsdf.inputs["Emission Color"]
            inp_s = bsdf.inputs["Emission Strength"]
            if inp_s.default_value > 0.001:
                if inp_c.is_linked:
                    nt.links.new(inp_c.links[0].from_socket, em.inputs["Color"])
                else:
                    em.inputs["Color"].default_value = inp_c.default_value
                em.inputs["Strength"].default_value = min(inp_s.default_value, 1.0)
            else:
                em.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
        nt.links.new(em.outputs["Emission"], out_node.inputs["Surface"])

    bpy.ops.object.select_all(action='DESELECT')
    root_obj.select_set(True)
    bpy.context.view_layer.objects.active = root_obj
    scene.render.bake.margin = 6
    scene.render.bake.use_clear = True

    if channel_name == 'NORMAL':
        bpy.ops.object.bake(type='NORMAL', normal_space='TANGENT')
    elif channel_name == 'AO':
        bpy.ops.object.bake(type='AO')
    else:
        bpy.ops.object.bake(type='EMIT')

    img.save()
    for nt, n in temp_nodes:
        nt.nodes.remove(n)
    for nt, from_s, to_s in orig_links:
        nt.links.new(from_s, to_s)
    bpy.data.images.remove(img)

for ch, fn, cs in [
    ('ALBEDO', 'albedo.png', 'sRGB'),
    ('AO', 'ao.png', 'Non-Color'),
    ('ROUGH', 'rough.png', 'Non-Color'),
    ('METAL', 'metal.png', 'Non-Color'),
    ('EMISSIVE', 'emissive.png', 'sRGB'),
    ('NORMAL', 'normal.png', 'Non-Color'),
]:
    print(f"Baking {ch} ({TEX_SIZE}x{TEX_SIZE}, {BAKE_SAMPLES} samples)...")
    bake_channel(ch, os.path.join(TEX_DIR, fn), cs)

# Pack ORM (R=AO, G=Roughness, B=Metallic) and losslessly optimize all final PNGs
ao_im = np.array(Image.open(os.path.join(TEX_DIR, "ao.png")).convert("L"))
r_im = np.array(Image.open(os.path.join(TEX_DIR, "rough.png")).convert("L"))
m_im = np.array(Image.open(os.path.join(TEX_DIR, "metal.png")).convert("L"))
orm = np.stack([ao_im, r_im, m_im], axis=-1)
orm_path = os.path.join(TEX_DIR, "orm.png")
Image.fromarray(orm, mode="RGB").save(orm_path, optimize=True, compress_level=9)

for fn in ["albedo.png", "emissive.png", "normal.png"]:
    p = os.path.join(TEX_DIR, fn)
    Image.open(p).convert("RGB").save(p, optimize=True, compress_level=9)

baked_mat = bpy.data.materials.new("resource_ferrite_alloy_PBR")
baked_mat.use_nodes = True
nt = baked_mat.node_tree
nt.nodes.clear()
out = nt.nodes.new("ShaderNodeOutputMaterial")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

gltf_group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
gltf_group.interface.new_socket(name="Occlusion", in_out='INPUT', socket_type='NodeSocketFloat')
gltf_out_node = nt.nodes.new("ShaderNodeGroup")
gltf_out_node.node_tree = gltf_group

def add_tex(path, colorspace):
    n = nt.nodes.new("ShaderNodeTexImage")
    im = bpy.data.images.load(path)
    im.colorspace_settings.name = colorspace
    im.pack()
    n.image = im
    return n

t_alb = add_tex(os.path.join(TEX_DIR, "albedo.png"), 'sRGB')
t_orm = add_tex(orm_path, 'Non-Color')
t_em  = add_tex(os.path.join(TEX_DIR, "emissive.png"), 'sRGB')
t_nrm = add_tex(os.path.join(TEX_DIR, "normal.png"), 'Non-Color')

nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])
sep = nt.nodes.new("ShaderNodeSeparateColor")
nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
nt.links.new(sep.outputs["Red"], gltf_out_node.inputs["Occlusion"])
nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
bsdf.inputs["Emission Strength"].default_value = 1.15

nrm_map = nt.nodes.new("ShaderNodeNormalMap")
nrm_map.inputs["Strength"].default_value = 1.0
nt.links.new(t_nrm.outputs["Color"], nrm_map.inputs["Color"])
nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

root_obj.data.materials.clear()
root_obj.data.materials.append(baked_mat)

bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format='GLB',
    export_texcoords=True,
    export_normals=True,
    export_materials='EXPORT',
    export_image_format='AUTO',
    export_yup=True,
)

fsize = os.path.getsize(OUT_GLB)
with open(OUT_GLB, "rb") as f:
    magic, ver, hdr_len = struct.unpack("<III", f.read(12))
assert magic == 0x46546C67 and hdr_len == fsize, f"GLB header mismatch: {hdr_len} vs {fsize}"
print(f"EXPORTED OK: {OUT_GLB} ({fsize:,} bytes, header verified)")
