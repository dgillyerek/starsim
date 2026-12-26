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
OUT_GLB = argv[0] if len(argv) > 0 else "/workspace/starsim-all-assets/env_relay_core/final/env_relay_core.glb"
TEX_DIR = argv[1] if len(argv) > 1 else "/workspace/starsim-all-assets/env_relay_core/work/tex_final"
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

TARGET_HEIGHT = 12.0620
ORB_CENTER = Vector((0.0, 0.0, 7.02))
ORB_RADIUS = 0.72

# ==============================================================================
# BMESH HELPERS
# ==============================================================================
def merge_bm(dst, src):
    vmap = {}
    for v in src.verts:
        vmap[v] = dst.verts.new(v.co)
    for f in src.faces:
        try:
            nf = dst.faces.new([vmap[v] for v in f.verts])
            nf.smooth = f.smooth
        except ValueError:
            pass
    src.free()

def add_box(bm, size, center=(0,0,0), rot=(0,0,0), bevel_w=0.0):
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    sx, sy, sz = size
    for v in tmp.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    if bevel_w > 0.0:
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=bevel_w, segments=2, affect='EDGES', clamp_overlap=True)
    M = Matrix.Translation(Vector(center)) @ Euler(rot, 'XYZ').to_matrix().to_4x4()
    bmesh.ops.transform(tmp, matrix=M, verts=tmp.verts)
    merge_bm(bm, tmp)

def add_cyl(bm, r1, r2, depth, segs=24, center=(0,0,0), rot=(0,0,0), cap=True):
    tmp = bmesh.new()
    bmesh.ops.create_cone(tmp, cap_ends=cap, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth)
    M = Matrix.Translation(Vector(center)) @ Euler(rot, 'XYZ').to_matrix().to_4x4()
    bmesh.ops.transform(tmp, matrix=M, verts=tmp.verts)
    merge_bm(bm, tmp)

def add_ring(bm, r_in, r_out, z_bot, z_top, segs=36, rot_z=0.0):
    tmp = bmesh.new()
    v_bi, v_bo, v_ti, v_to = [], [], [], []
    for i in range(segs):
        a = rot_z + i * (2.0 * math.pi / segs)
        ca, sa = math.cos(a), math.sin(a)
        v_bi.append(tmp.verts.new((ca * r_in,  sa * r_in,  z_bot)))
        v_bo.append(tmp.verts.new((ca * r_out, sa * r_out, z_bot)))
        v_ti.append(tmp.verts.new((ca * r_in,  sa * r_in,  z_top)))
        v_to.append(tmp.verts.new((ca * r_out, sa * r_out, z_top)))
    for i in range(segs):
        j = (i + 1) % segs
        tmp.faces.new([v_ti[i], v_to[i], v_to[j], v_ti[j]])
        tmp.faces.new([v_bi[j], v_bo[j], v_bo[i], v_bi[i]])
        tmp.faces.new([v_bo[i], v_bo[j], v_to[j], v_to[i]])
        tmp.faces.new([v_bi[j], v_bi[i], v_ti[i], v_ti[j]])
    bmesh.ops.recalc_face_normals(tmp, faces=list(tmp.faces))
    merge_bm(bm, tmp)

def add_beam(bm, p0, p1, w, h, bevel_w=0.02):
    p0 = Vector(p0)
    p1 = Vector(p1)
    d = p1 - p0
    L = d.length
    if L < 1e-5:
        return
    z_axis = d.normalized()
    ref = Vector((0, 0, 1)) if abs(z_axis.z) < 0.95 else Vector((1, 0, 0))
    x_axis = ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot_m = Matrix((x_axis, y_axis, z_axis)).transposed().to_4x4()
    mid = (p0 + p1) * 0.5
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    for v in tmp.verts:
        v.co.x *= w
        v.co.y *= h
        v.co.z *= L
    if bevel_w > 0.0:
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=bevel_w, segments=1, affect='EDGES', clamp_overlap=True)
    bmesh.ops.transform(tmp, matrix=Matrix.Translation(mid) @ rot_m, verts=tmp.verts)
    merge_bm(bm, tmp)

# ==============================================================================
# 1. 12-SIDED DODECAGONAL INDUSTRIAL BASE PLATFORM
# ==============================================================================
bm_base = bmesh.new()
bm_arms = bmesh.new()
bm_dark = bmesh.new()
bm_stone = bmesh.new()
bm_vents = bmesh.new()
bm_conduit = bmesh.new()

N_SIDES = 12
R_OUTER = 4.62
R_DECK_OUT = 4.34
R_DECK_IN = 2.52
Z_SKIRT_TOP = 0.96
Z_DECK_TOP = 1.66

# Lower core dodecagon drum
add_cyl(bm_dark, R_OUTER - 0.24, R_OUTER - 0.16, Z_SKIRT_TOP - 0.06, segs=N_SIDES,
        center=(0, 0, (Z_SKIRT_TOP - 0.06) * 0.5 + 0.03), rot=(0, 0, math.pi / N_SIDES))

# Bottom plinth ring
add_cyl(bm_base, R_OUTER - 0.05, R_OUTER - 0.07, 0.22, segs=N_SIDES,
        center=(0, 0, 0.11), rot=(0, 0, math.pi / N_SIDES))

# Upper rim overhang lip above vent bays
add_cyl(bm_base, R_OUTER, R_DECK_OUT, 0.24, segs=N_SIDES,
        center=(0, 0, Z_SKIRT_TOP + 0.04), rot=(0, 0, math.pi / N_SIDES))

# Sloped upper deck dark under-shell
add_cyl(bm_dark, R_DECK_OUT - 0.02, R_DECK_IN - 0.02, Z_DECK_TOP - (Z_SKIRT_TOP + 0.14), segs=N_SIDES,
        center=(0, 0, (Z_DECK_TOP + Z_SKIRT_TOP + 0.14) * 0.5), rot=(0, 0, math.pi / N_SIDES))

# 12 double-ribbed vertical buttress bumpers at corners k*30 deg (-90 deg is dead front-center!)
for k in range(N_SIDES):
    ang = math.radians(k * 30.0 - 90.0)
    ca, sa = math.cos(ang), math.sin(ang)
    r_b = R_OUTER - 0.04
    add_box(bm_base, (0.64, 0.62, 1.12),
            center=(ca * r_b, sa * r_b, 0.56),
            rot=(0, 0, ang - math.pi / 2), bevel_w=0.04)
    for side in (-0.20, 0.20):
        tx, ty = -sa * side, ca * side
        add_box(bm_base, (0.18, 0.38, 1.18),
                center=(ca * (r_b + 0.20) + tx, sa * (r_b + 0.20) + ty, 0.59),
                rot=(0, 0, ang - math.pi / 2), bevel_w=0.025)
    r_cap = (R_DECK_OUT + R_DECK_IN) * 0.5 + 0.18
    add_box(bm_base, (0.28, 1.64, 0.22),
            center=(ca * r_cap, sa * r_cap, 1.40),
            rot=(0.31, 0, ang - math.pi / 2), bevel_w=0.03)

# 12 recessed vent bays + 6 glowing cyan vertical LED bars + beveled trapezoidal armor plates
for k in range(N_SIDES):
    ang = math.radians(k * 30.0 - 90.0 + 15.0)
    ca, sa = math.cos(ang), math.sin(ang)
    tx, ty = -sa, ca

    r_v = R_OUTER - 0.22
    add_box(bm_dark, (1.32, 0.20, 0.48),
            center=(ca * r_v, sa * r_v, 0.51),
            rot=(0, 0, ang - math.pi / 2), bevel_w=0.02)
    for dz in (-0.21, 0.21):
        add_box(bm_base, (1.40, 0.24, 0.08),
                center=(ca * (r_v + 0.04), sa * (r_v + 0.04), 0.51 + dz),
                rot=(0, 0, ang - math.pi / 2), bevel_w=0.015)
    for j in range(6):
        off = (j - 2.5) * 0.168
        add_box(bm_vents, (0.075, 0.08, 0.27),
                center=(ca * (r_v + 0.08) + tx * off, sa * (r_v + 0.08) + ty * off, 0.51),
                rot=(0, 0, ang - math.pi / 2), bevel_w=0.008)

    r_p = (R_DECK_OUT + R_DECK_IN) * 0.5
    add_box(bm_base, (1.36, 1.56, 0.16),
            center=(ca * r_p, sa * r_p, 1.43),
            rot=(0.31, 0, ang - math.pi / 2), bevel_w=0.035)
    for ro in (-0.42, 0.42):
        add_cyl(bm_dark, 0.055, 0.055, 0.06, segs=8,
                center=(ca * (r_p + 0.34) + tx * ro, sa * (r_p + 0.34) + ty * ro, 1.41),
                rot=(0.31, 0, ang - math.pi / 2))

# True recessed central circular emitter well
add_ring(bm_base, 2.28, 2.64, Z_DECK_TOP - 0.12, Z_DECK_TOP + 0.16, segs=36)
add_ring(bm_dark, 1.94, 2.29, Z_DECK_TOP - 0.15, Z_DECK_TOP + 0.05, segs=36)
add_ring(bm_arms, 1.62, 1.96, Z_DECK_TOP - 0.16, Z_DECK_TOP + 0.07, segs=36)
add_cyl(bm_dark, 1.64, 1.64, 0.20, segs=36, center=(0, 0, Z_DECK_TOP - 0.10))
add_ring(bm_arms, 1.08, 1.22, Z_DECK_TOP - 0.06, Z_DECK_TOP + 0.03, segs=32)
add_ring(bm_dark, 0.56, 0.68, Z_DECK_TOP - 0.04, Z_DECK_TOP + 0.02, segs=24)

for k in range(N_SIDES):
    ang = math.radians(k * 30.0 - 90.0)
    ca, sa = math.cos(ang), math.sin(ang)
    add_box(bm_base, (0.34, 0.44, 0.22),
            center=(ca * 2.44, sa * 2.44, Z_DECK_TOP + 0.16),
            rot=(0, 0, ang - math.pi / 2), bevel_w=0.025)

# ==============================================================================
# 2. FOUR ARTICULATED ROBOTIC CLAMPING ARMS (TIGHTLY LOCKED ONTO MONOLITHS!)
# ==============================================================================
def build_clamping_arm(angle_deg, r_mnt, elbow_r, elbow_z, clamp_pos, clamp_yaw_deg, has_cyan_strut=False, jaw_width=1.24, jaw_depth=1.18):
    ang = math.radians(angle_deg)
    ca, sa = math.cos(ang), math.sin(ang)
    tx, ty = -sa, ca

    z_mnt = 1.44
    p_mnt = Vector((ca * r_mnt, sa * r_mnt, z_mnt))
    p_elb = Vector((ca * elbow_r, sa * elbow_r, elbow_z))
    p_clp = Vector(clamp_pos)

    # Heavy clevis base mounting pedestal
    add_box(bm_arms, (1.06, 0.94, 0.72),
            center=(ca * (r_mnt + 0.08), sa * (r_mnt + 0.08), z_mnt + 0.10),
            rot=(0, 0, ang - math.pi / 2), bevel_w=0.04)
    for side in (-0.33, 0.33):
        add_box(bm_arms, (0.23, 0.78, 0.92),
                center=(ca * r_mnt + tx * side, sa * r_mnt + ty * side, z_mnt + 0.45),
                rot=(0, 0, ang - math.pi / 2), bevel_w=0.03)
    add_cyl(bm_dark, 0.23, 0.23, 1.02, segs=16,
            center=(ca * r_mnt, sa * r_mnt, z_mnt + 0.50),
            rot=(0, math.pi / 2, ang - math.pi / 2))

    # Lower arm segment
    p_l0 = p_mnt + Vector((0, 0, 0.48))
    for side in (-0.29, 0.29):
        off = Vector((tx * side, ty * side, 0))
        add_beam(bm_arms, p_l0 + off, p_elb + off, w=0.21, h=0.44, bevel_w=0.025)
    add_beam(bm_dark, p_l0, p_elb, w=0.33, h=0.26, bevel_w=0.015)

    # Subtle recessed cyan hydraulic strip on inner face of side/rear lower arms
    if has_cyan_strut:
        inward = Vector((-ca * 0.20, -sa * 0.20, 0.0))
        add_beam(bm_conduit, p_l0 + inward + Vector((0,0,0.40)), p_elb + inward - Vector((0,0,0.40)),
                 w=0.09, h=0.07, bevel_w=0.005)

    # Prominent circular mechanical elbow joint hub
    add_cyl(bm_arms, 0.50, 0.50, 0.90, segs=24,
            center=p_elb, rot=(0, math.pi / 2, ang - math.pi / 2))
    add_cyl(bm_dark, 0.34, 0.34, 0.98, segs=20,
            center=p_elb, rot=(0, math.pi / 2, ang - math.pi / 2))
    add_cyl(bm_arms, 0.20, 0.20, 1.04, segs=16,
            center=p_elb, rot=(0, math.pi / 2, ang - math.pi / 2))

    # Upper forearm segment: bold dual armored girders sweeping smoothly into clamp collar
    for side in (-0.29, 0.29):
        off = Vector((tx * side, ty * side, 0))
        add_beam(bm_arms, p_elb + off, p_clp + off, w=0.23, h=0.44, bevel_w=0.025)
    add_beam(bm_dark, p_elb, p_clp, w=0.33, h=0.26, bevel_w=0.015)
    mid_u = (p_elb + p_clp) * 0.5
    add_box(bm_arms, (0.90, 0.40, 0.26), center=mid_u, rot=(0, 0, ang - math.pi / 2), bevel_w=0.025)

    # Heavy wrap-around horizontal clamping cradle firmly locking onto the monolith!
    cyaw = math.radians(clamp_yaw_deg)
    cc, cs = math.cos(cyaw), math.sin(cyaw)
    ctx, cty = -cs, cc
    add_box(bm_arms, (1.12, 0.48, 1.18),
            center=p_clp, rot=(0, 0, cyaw - math.pi / 2), bevel_w=0.035)
    for side in (-0.30, 0.30):
        add_box(bm_arms, (0.24, 0.58, 1.34),
                center=(p_clp.x + ctx * side, p_clp.y + cty * side, p_clp.z + 0.05),
                rot=(0, 0, cyaw - math.pi / 2), bevel_w=0.02)
    # Horizontal ribbed collar band hugging monolith tightly
    for side in (-1.0, 1.0):
        side_off = side * (jaw_width * 0.50)
        jaw_c = Vector((p_clp.x - cc * (jaw_depth * 0.46) + ctx * side_off,
                        p_clp.y - cs * (jaw_depth * 0.46) + cty * side_off,
                        p_clp.z))
        add_box(bm_arms, (0.26, jaw_depth, 0.76),
                center=jaw_c, rot=(0, 0, cyaw - math.pi / 2), bevel_w=0.025)
        add_box(bm_dark, (0.30, jaw_depth * 0.88, 0.16),
                center=(jaw_c.x, jaw_c.y, jaw_c.z),
                rot=(0, 0, cyaw - math.pi / 2), bevel_w=0.012)

# Front-left (-124 deg) & Front-right (-56 deg) arms — locked cleanly onto front monoliths with ZERO gap!
build_clamping_arm(-124.0, r_mnt=3.02, elbow_r=3.62, elbow_z=3.95, clamp_pos=(-1.98, -1.86, 5.72), clamp_yaw_deg=-124.0, has_cyan_strut=False, jaw_width=1.34, jaw_depth=1.18)
build_clamping_arm( -56.0, r_mnt=3.02, elbow_r=3.62, elbow_z=3.95, clamp_pos=( 1.98, -1.86, 5.72), clamp_yaw_deg= -56.0, has_cyan_strut=False, jaw_width=1.34, jaw_depth=1.18)

# Side/rear-left (+168 deg) & Side/rear-right (+12 deg) arms — exact silhouette elbow height!
build_clamping_arm( 168.0, r_mnt=3.14, elbow_r=3.74, elbow_z=5.28, clamp_pos=(-2.56,  0.65, 6.78), clamp_yaw_deg= 170.0, has_cyan_strut=True,  jaw_width=1.42, jaw_depth=1.24)
build_clamping_arm(  12.0, r_mnt=3.14, elbow_r=3.74, elbow_z=5.28, clamp_pos=( 2.56,  0.65, 6.78), clamp_yaw_deg=  10.0, has_cyan_strut=True,  jaw_width=1.42, jaw_depth=1.24)

# ==============================================================================
# 3. FOUR CHISELED DARK BASALT/OBSIDIAN MONOLITH SLABS
# ==============================================================================
def make_monolith(bm, center_xy, z_bot, z_top, sx, sy, yaw_deg, seed=1, inward_sign_x=1.0, top_lean_x=0.22):
    rng = random.Random(seed)
    tmp = bmesh.new()
    h = z_top - z_bot
    z_mid = (z_bot + z_top) * 0.5

    bmesh.ops.create_cube(tmp, size=2.4)

    planes = []
    # Chiseled crown facets
    planes.append((Vector((0.0, 0.0, 1.0)).normalized(), 0.99))
    planes.append((Vector((-0.60 * inward_sign_x, -0.15, 0.78)).normalized(), 0.82))
    planes.append((Vector(( 0.24 * inward_sign_x,  0.18, 0.95)).normalized(), 0.95))
    planes.append((Vector((-0.24 * inward_sign_x,  0.50, 0.84)).normalized(), 0.88))
    planes.append((Vector(( 0.15 * inward_sign_x, -0.45, 0.88)).normalized(), 0.90))
    # Tapered bottom keel facets
    planes.append((Vector((0.0, 0.0, -1.0)).normalized(), 0.96))
    planes.append((Vector((-0.55 * inward_sign_x, -0.30, -0.78)).normalized(), 0.82))
    planes.append((Vector(( 0.42 * inward_sign_x,  0.32, -0.82)).normalized(), 0.84))
    planes.append((Vector(( 0.0, -0.58, -0.76)).normalized(), 0.84))

    for i in range(12):
        a = i * (2.0 * math.pi / 12.0) + rng.uniform(-0.09, 0.09)
        tilt = rng.uniform(-0.12, 0.12)
        n = Vector((math.cos(a), math.sin(a), tilt)).normalized()
        d = rng.uniform(0.82, 0.96)
        planes.append((n, d))

    for i in range(10):
        a = (i + 0.5) * (2.0 * math.pi / 10.0) + rng.uniform(-0.14, 0.14)
        elev = rng.choice([-0.38, 0.38]) + rng.uniform(-0.10, 0.10)
        n = Vector((math.cos(a) * math.cos(elev), math.sin(a) * math.cos(elev), math.sin(elev))).normalized()
        d = rng.uniform(0.86, 0.99)
        planes.append((n, d))

    for n, d in planes:
        geom = list(tmp.verts) + list(tmp.edges) + list(tmp.faces)
        bmesh.ops.bisect_plane(
            tmp, geom=geom, plane_co=n * d, plane_no=n,
            use_snap_center=False, clear_outer=True, clear_inner=False
        )
        open_edges = [e for e in tmp.edges if e.is_boundary]
        if open_edges:
            bmesh.ops.holes_fill(tmp, edges=open_edges, sides=0)

    bmesh.ops.triangulate(tmp, faces=list(tmp.faces))
    bmesh.ops.subdivide_edges(tmp, edges=list(tmp.edges), cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(tmp, faces=list(tmp.faces))

    yaw = math.radians(yaw_deg)
    R_yaw = Matrix.Rotation(yaw, 4, 'Z')
    T_pos = Matrix.Translation(Vector((center_xy[0], center_xy[1], z_mid)))

    for v in tmp.verts:
        zn = max(-1.0, min(1.0, v.co.z))
        # Natural chiseled taper at top crown and bottom keel
        taper = 1.0 - 0.16 * max(0.0, zn - 0.40) ** 1.35 - 0.28 * max(0.0, -zn - 0.30) ** 1.35
        vx = v.co.x * sx * taper
        vy = v.co.y * sy * taper
        vz = v.co.z * (h * 0.5)
        p_world = T_pos @ R_yaw @ Vector((vx, vy, vz))

        if zn > 0.12:
            p_world.x += inward_sign_x * top_lean_x * ((zn - 0.12) / 0.88) ** 1.5

        nv = noise.noise(p_world * 0.85 + Vector((seed * 7.3, seed * 3.1, 1.7)))
        radial = Vector((p_world.x - center_xy[0], p_world.y - center_xy[1], 0.0))
        if radial.length > 1e-4:
            radial.normalize()
            p_world += radial * (nv * 0.12)

        # Carve concave glowing inner cradle facing ORB_CENTER
        to_orb = p_world - ORB_CENTER
        dist_orb = to_orb.length
        if dist_orb < 2.45:
            push = (1.0 - dist_orb / 2.45) ** 1.55 * 0.50
            if dist_orb > 1e-4:
                p_world += to_orb.normalized() * push

        v.co = p_world

    bmesh.ops.recalc_face_normals(tmp, faces=list(tmp.faces))
    for f in tmp.faces:
        f.smooth = False
    merge_bm(bm, tmp)

# Front pair of monoliths
make_monolith(bm_stone, center_xy=(-1.46, -0.96), z_bot=2.15, z_top=10.65, sx=1.10, sy=1.32, yaw_deg= -12.0, seed=11, inward_sign_x= 1.0, top_lean_x=0.22)
make_monolith(bm_stone, center_xy=( 1.46, -0.96), z_bot=2.15, z_top=10.50, sx=1.10, sy=1.32, yaw_deg=  12.0, seed=23, inward_sign_x=-1.0, top_lean_x=0.22)

# Rear pair of monoliths (tightened outer upper flanks to match concept crown silhouette!)
make_monolith(bm_stone, center_xy=(-1.56,  0.98), z_bot=2.40, z_top=12.06, sx=1.22, sy=1.44, yaw_deg=   8.0, seed=37, inward_sign_x= 1.0, top_lean_x=0.24)
make_monolith(bm_stone, center_xy=( 1.56,  0.98), z_bot=2.40, z_top=11.84, sx=1.22, sy=1.44, yaw_deg=  -8.0, seed=53, inward_sign_x=-1.0, top_lean_x=0.24)

# ==============================================================================
# 4. PROCEDURAL CYCLES MATERIALS FOR 2K PBR BAKING
# ==============================================================================
def make_metal_material(name, base_dark, base_mid, base_edge, metallic=0.38, rough_min=0.46, rough_max=0.68, dish_cyan=False):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.95

    n_scuff = nt.nodes.new("ShaderNodeTexNoise")
    n_scuff.inputs["Scale"].default_value = 3.5
    n_scuff.inputs["Detail"].default_value = 8.0
    n_scuff.inputs["Roughness"].default_value = 0.65
    nt.links.new(tex_coord.outputs["Object"], n_scuff.inputs["Vector"])

    n_fine = nt.nodes.new("ShaderNodeTexNoise")
    n_fine.inputs["Scale"].default_value = 24.0
    n_fine.inputs["Detail"].default_value = 6.0
    n_fine.inputs["Roughness"].default_value = 0.58
    nt.links.new(tex_coord.outputs["Object"], n_fine.inputs["Vector"])

    pt_map = nt.nodes.new("ShaderNodeMapRange")
    pt_map.clamp = True
    pt_map.inputs["From Min"].default_value = 0.506
    pt_map.inputs["From Max"].default_value = 0.580
    pt_map.inputs["To Min"].default_value = 0.0
    pt_map.inputs["To Max"].default_value = 0.52
    nt.links.new(geom.outputs["Pointiness"], pt_map.inputs["Value"])

    mix_noise = nt.nodes.new("ShaderNodeMix")
    mix_noise.data_type = 'FLOAT'
    mix_noise.inputs["Factor"].default_value = 0.40
    nt.links.new(n_scuff.outputs["Fac"], mix_noise.inputs["A"])
    nt.links.new(n_fine.outputs["Fac"], mix_noise.inputs["B"])

    add_edge = nt.nodes.new("ShaderNodeMath")
    add_edge.operation = 'ADD'
    nt.links.new(mix_noise.outputs["Result"], add_edge.inputs[0])
    nt.links.new(pt_map.outputs["Result"], add_edge.inputs[1])

    mul_ao = nt.nodes.new("ShaderNodeMath")
    mul_ao.operation = 'MULTIPLY'
    nt.links.new(add_edge.outputs["Value"], mul_ao.inputs[0])
    nt.links.new(ao.outputs["AO"], mul_ao.inputs[1])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.14
    ramp.color_ramp.elements[0].color = (*base_dark, 1.0)
    ramp.color_ramp.elements[1].position = 0.90
    ramp.color_ramp.elements[1].color = (*base_edge, 1.0)
    emid = ramp.color_ramp.elements.new(0.50)
    emid.color = (*base_mid, 1.0)
    nt.links.new(mul_ao.outputs["Value"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = metallic

    rmap = nt.nodes.new("ShaderNodeMapRange")
    rmap.clamp = True
    rmap.inputs["From Min"].default_value = 0.25
    rmap.inputs["From Max"].default_value = 0.78
    rmap.inputs["To Min"].default_value = rough_min
    rmap.inputs["To Max"].default_value = rough_max
    nt.links.new(n_scuff.outputs["Fac"], rmap.inputs["Value"])
    nt.links.new(rmap.outputs["Result"], bsdf.inputs["Roughness"])

    bump1 = nt.nodes.new("ShaderNodeBump")
    bump1.inputs["Strength"].default_value = 0.26
    bump1.inputs["Distance"].default_value = 0.015
    nt.links.new(n_fine.outputs["Fac"], bump1.inputs["Height"])

    bump2 = nt.nodes.new("ShaderNodeBump")
    bump2.inputs["Strength"].default_value = 0.18
    bump2.inputs["Distance"].default_value = 0.025
    nt.links.new(n_scuff.outputs["Fac"], bump2.inputs["Height"])
    nt.links.new(bump1.outputs["Normal"], bump2.inputs["Normal"])
    nt.links.new(bump2.outputs["Normal"], bsdf.inputs["Normal"])

    if dish_cyan:
        sep_p = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(geom.outputs["Position"], sep_p.inputs["Vector"])
        v_xy = nt.nodes.new("ShaderNodeCombineXYZ")
        nt.links.new(sep_p.outputs["X"], v_xy.inputs["X"])
        nt.links.new(sep_p.outputs["Y"], v_xy.inputs["Y"])
        v_len = nt.nodes.new("ShaderNodeVectorMath")
        v_len.operation = 'LENGTH'
        nt.links.new(v_xy.outputs["Vector"], v_len.inputs[0])

        r_fall = nt.nodes.new("ShaderNodeMapRange")
        r_fall.clamp = True
        r_fall.inputs["From Min"].default_value = 0.25
        r_fall.inputs["From Max"].default_value = 2.65
        r_fall.inputs["To Min"].default_value = 0.24
        r_fall.inputs["To Max"].default_value = 0.0
        nt.links.new(v_len.outputs["Value"], r_fall.inputs["Value"])

        z_gate = nt.nodes.new("ShaderNodeMapRange")
        z_gate.clamp = True
        z_gate.inputs["From Min"].default_value = 1.15
        z_gate.inputs["From Max"].default_value = 1.85
        z_gate.inputs["To Min"].default_value = 0.0
        z_gate.inputs["To Max"].default_value = 1.0
        nt.links.new(sep_p.outputs["Z"], z_gate.inputs["Value"])

        glow_m = nt.nodes.new("ShaderNodeMath")
        glow_m.operation = 'MULTIPLY'
        nt.links.new(r_fall.outputs["Result"], glow_m.inputs[0])
        nt.links.new(z_gate.outputs["Result"], glow_m.inputs[1])

        gcol = nt.nodes.new("ShaderNodeMix")
        gcol.data_type = 'RGBA'
        gcol.inputs["A"].default_value = (0.0, 0.0, 0.0, 1.0)
        gcol.inputs["B"].default_value = (0.03, 0.42, 0.58, 1.0)
        nt.links.new(glow_m.outputs["Value"], gcol.inputs["Factor"])
        nt.links.new(gcol.outputs["Result"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 0.45

    return mat

def make_basalt_material():
    mat = bpy.data.materials.new("Mat_BasaltStone")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 1.3

    n_rock = nt.nodes.new("ShaderNodeTexNoise")
    n_rock.inputs["Scale"].default_value = 2.4
    n_rock.inputs["Detail"].default_value = 10.0
    n_rock.inputs["Roughness"].default_value = 0.72
    nt.links.new(tex_coord.outputs["Object"], n_rock.inputs["Vector"])

    n_grit = nt.nodes.new("ShaderNodeTexNoise")
    n_grit.inputs["Scale"].default_value = 20.0
    n_grit.inputs["Detail"].default_value = 8.0
    n_grit.inputs["Roughness"].default_value = 0.72
    nt.links.new(tex_coord.outputs["Object"], n_grit.inputs["Vector"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = 'DISTANCE_TO_EDGE'
    vor.inputs["Scale"].default_value = 3.2
    nt.links.new(tex_coord.outputs["Object"], vor.inputs["Vector"])

    pt_map = nt.nodes.new("ShaderNodeMapRange")
    pt_map.clamp = True
    pt_map.inputs["From Min"].default_value = 0.515
    pt_map.inputs["From Max"].default_value = 0.595
    pt_map.inputs["To Min"].default_value = 0.0
    pt_map.inputs["To Max"].default_value = 0.45
    nt.links.new(geom.outputs["Pointiness"], pt_map.inputs["Value"])

    up_map = nt.nodes.new("ShaderNodeMapRange")
    up_map.clamp = True
    up_map.inputs["From Min"].default_value = 0.40
    up_map.inputs["From Max"].default_value = 0.95
    up_map.inputs["To Min"].default_value = 0.0
    up_map.inputs["To Max"].default_value = 0.07
    nt.links.new(sep_n.outputs["Z"], up_map.inputs["Value"])

    rock_mix = nt.nodes.new("ShaderNodeMix")
    rock_mix.data_type = 'FLOAT'
    rock_mix.inputs["Factor"].default_value = 0.45
    nt.links.new(n_rock.outputs["Fac"], rock_mix.inputs["A"])
    nt.links.new(n_grit.outputs["Fac"], rock_mix.inputs["B"])

    add1 = nt.nodes.new("ShaderNodeMath")
    add1.operation = 'ADD'
    nt.links.new(rock_mix.outputs["Result"], add1.inputs[0])
    nt.links.new(pt_map.outputs["Result"], add1.inputs[1])

    add2 = nt.nodes.new("ShaderNodeMath")
    add2.operation = 'ADD'
    nt.links.new(add1.outputs["Value"], add2.inputs[0])
    nt.links.new(up_map.outputs["Result"], add2.inputs[1])

    mul_ao = nt.nodes.new("ShaderNodeMath")
    mul_ao.operation = 'MULTIPLY'
    nt.links.new(add2.outputs["Value"], mul_ao.inputs[0])
    nt.links.new(ao.outputs["AO"], mul_ao.inputs[1])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.18
    ramp.color_ramp.elements[0].color = (0.003, 0.004, 0.005, 1.0)
    ramp.color_ramp.elements[1].position = 0.90
    ramp.color_ramp.elements[1].color = (0.058, 0.062, 0.068, 1.0)
    emid = ramp.color_ramp.elements.new(0.55)
    emid.color = (0.011, 0.012, 0.014, 1.0)
    nt.links.new(mul_ao.outputs["Value"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = 0.06

    rmap = nt.nodes.new("ShaderNodeMapRange")
    rmap.clamp = True
    rmap.inputs["From Min"].default_value = 0.2
    rmap.inputs["From Max"].default_value = 0.8
    rmap.inputs["To Min"].default_value = 0.48
    rmap.inputs["To Max"].default_value = 0.84
    nt.links.new(n_grit.outputs["Fac"], rmap.inputs["Value"])
    nt.links.new(rmap.outputs["Result"], bsdf.inputs["Roughness"])

    b_grit = nt.nodes.new("ShaderNodeBump")
    b_grit.inputs["Strength"].default_value = 0.82
    b_grit.inputs["Distance"].default_value = 0.05
    nt.links.new(n_grit.outputs["Fac"], b_grit.inputs["Height"])

    b_vor = nt.nodes.new("ShaderNodeBump")
    b_vor.inputs["Strength"].default_value = 0.95
    b_vor.inputs["Distance"].default_value = 0.11
    nt.links.new(vor.outputs["Distance"], b_vor.inputs["Height"])
    nt.links.new(b_grit.outputs["Normal"], b_vor.inputs["Normal"])

    b_rock = nt.nodes.new("ShaderNodeBump")
    b_rock.inputs["Strength"].default_value = 0.68
    b_rock.inputs["Distance"].default_value = 0.10
    nt.links.new(n_rock.outputs["Fac"], b_rock.inputs["Height"])
    nt.links.new(b_vor.outputs["Normal"], b_rock.inputs["Normal"])
    nt.links.new(b_rock.outputs["Normal"], bsdf.inputs["Normal"])

    to_orb = nt.nodes.new("ShaderNodeVectorMath")
    to_orb.operation = 'SUBTRACT'
    to_orb.inputs[0].default_value = (ORB_CENTER.x, ORB_CENTER.y, ORB_CENTER.z)
    nt.links.new(geom.outputs["Position"], to_orb.inputs[1])

    dist_orb = nt.nodes.new("ShaderNodeVectorMath")
    dist_orb.operation = 'LENGTH'
    nt.links.new(to_orb.outputs["Vector"], dist_orb.inputs[0])

    dir_orb = nt.nodes.new("ShaderNodeVectorMath")
    dir_orb.operation = 'NORMALIZE'
    nt.links.new(to_orb.outputs["Vector"], dir_orb.inputs[0])

    facing = nt.nodes.new("ShaderNodeVectorMath")
    facing.operation = 'DOT_PRODUCT'
    nt.links.new(geom.outputs["Normal"], facing.inputs[0])
    nt.links.new(dir_orb.outputs["Vector"], facing.inputs[1])

    facing_cl = nt.nodes.new("ShaderNodeMapRange")
    facing_cl.clamp = True
    facing_cl.inputs["From Min"].default_value = 0.02
    facing_cl.inputs["From Max"].default_value = 0.78
    facing_cl.inputs["To Min"].default_value = 0.0
    facing_cl.inputs["To Max"].default_value = 1.0
    nt.links.new(facing.outputs["Value"], facing_cl.inputs["Value"])

    dist_fall = nt.nodes.new("ShaderNodeMapRange")
    dist_fall.clamp = True
    dist_fall.inputs["From Min"].default_value = 0.85
    dist_fall.inputs["From Max"].default_value = 3.65
    dist_fall.inputs["To Min"].default_value = 1.0
    dist_fall.inputs["To Max"].default_value = 0.0
    nt.links.new(dist_orb.outputs["Value"], dist_fall.inputs["Value"])

    glow_fac = nt.nodes.new("ShaderNodeMath")
    glow_fac.operation = 'MULTIPLY'
    nt.links.new(facing_cl.outputs["Result"], glow_fac.inputs[0])
    nt.links.new(dist_fall.outputs["Result"], glow_fac.inputs[1])

    gcol = nt.nodes.new("ShaderNodeMix")
    gcol.data_type = 'RGBA'
    gcol.inputs["A"].default_value = (0.0, 0.0, 0.0, 1.0)
    gcol.inputs["B"].default_value = (0.05, 0.68, 0.98, 1.0)
    nt.links.new(glow_fac.outputs["Value"], gcol.inputs["Factor"])
    nt.links.new(gcol.outputs["Result"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 1.15

    return mat

mat_base = make_metal_material("Mat_BaseMetal", (0.020, 0.020, 0.021), (0.068, 0.069, 0.072), (0.145, 0.147, 0.152), metallic=0.38, rough_min=0.46, rough_max=0.68, dish_cyan=True)
mat_arms = make_metal_material("Mat_ArmMetal",  (0.016, 0.016, 0.017), (0.052, 0.053, 0.056), (0.125, 0.127, 0.132), metallic=0.42, rough_min=0.42, rough_max=0.64, dish_cyan=False)
mat_dark = make_metal_material("Mat_DarkSteel", (0.007, 0.007, 0.008), (0.019, 0.020, 0.022), (0.048, 0.050, 0.054), metallic=0.40, rough_min=0.50, rough_max=0.70, dish_cyan=True)
mat_stone = make_basalt_material()

def link_bm(name, bm, mat, flat=False):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if flat:
        for p in me.polygons:
            p.use_smooth = False
    obj = bpy.data.objects.new(name, me)
    scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj

obj_base = link_bm("base", bm_base, mat_base)
obj_arms = link_bm("arms", bm_arms, mat_arms)
obj_dark = link_bm("dark", bm_dark, mat_dark)
obj_stone = link_bm("stone", bm_stone, mat_stone, flat=True)

bpy.ops.object.select_all(action='DESELECT')
for o in (obj_base, obj_arms, obj_dark, obj_stone):
    o.select_set(True)
bpy.context.view_layer.objects.active = obj_base
bpy.ops.object.join()
baked_obj = bpy.context.view_layer.objects.active
baked_obj.name = "RelayCore_Body"

# Direct-PBR emissive meshes: base cyan vents, subtle arm conduits, 3-layer plasma orb
mat_cyan_vent = bpy.data.materials.new("Mat_CyanVent")
mat_cyan_vent.use_nodes = True
bsdf_v = mat_cyan_vent.node_tree.nodes.get("Principled BSDF")
bsdf_v.inputs["Base Color"].default_value = (0.08, 0.78, 1.0, 1.0)
bsdf_v.inputs["Roughness"].default_value = 0.25
bsdf_v.inputs["Metallic"].default_value = 0.0
bsdf_v.inputs["Emission Color"].default_value = (0.06, 0.78, 1.0, 1.0)
bsdf_v.inputs["Emission Strength"].default_value = 1.40
obj_vents = link_bm("RelayCore_Vents", bm_vents, mat_cyan_vent)

mat_conduit = bpy.data.materials.new("Mat_CyanConduit")
mat_conduit.use_nodes = True
bsdf_cd = mat_conduit.node_tree.nodes.get("Principled BSDF")
bsdf_cd.inputs["Base Color"].default_value = (0.03, 0.20, 0.30, 1.0)
bsdf_cd.inputs["Roughness"].default_value = 0.38
bsdf_cd.inputs["Emission Color"].default_value = (0.04, 0.34, 0.52, 1.0)
bsdf_cd.inputs["Emission Strength"].default_value = 0.52
obj_conduit = link_bm("RelayCore_Conduit", bm_conduit, mat_conduit)

# Procedural wispy cyan plasma texture for outer orb shell
orb_tex_path = os.path.join(TEX_DIR, "orb_plasma.png")
yy, xx = np.mgrid[0:256, 0:256].astype(np.float32) / 256.0
u = xx * 2.0 * math.pi
v = yy * math.pi
swirl = (
    0.50
    + 0.22 * np.sin(3.0 * u + 4.0 * v + 1.2 * np.cos(5.0 * v))
    + 0.16 * np.cos(5.0 * u - 6.0 * v + 0.8 * np.sin(7.0 * u))
    + 0.12 * np.sin(9.0 * u + 11.0 * v)
)
swirl = np.clip(swirl, 0.15, 1.0)
orb_rgb = np.zeros((256, 256, 4), dtype=np.uint8)
orb_rgb[:, :, 0] = np.clip(15 + 100 * swirl**2, 0, 255).astype(np.uint8)
orb_rgb[:, :, 1] = np.clip(165 + 88 * swirl, 0, 255).astype(np.uint8)
orb_rgb[:, :, 2] = np.clip(225 + 30 * swirl, 0, 255).astype(np.uint8)
orb_rgb[:, :, 3] = np.clip(55 + 105 * swirl, 0, 255).astype(np.uint8)
Image.fromarray(orb_rgb, mode="RGBA").save(orb_tex_path, optimize=True)

bm_core = bmesh.new()
bmesh.ops.create_uvsphere(bm_core, u_segments=32, v_segments=20, radius=ORB_RADIUS * 0.27)
bmesh.ops.translate(bm_core, vec=ORB_CENTER, verts=bm_core.verts)
mat_orb_core = bpy.data.materials.new("Mat_OrbCore")
mat_orb_core.use_nodes = True
bsdf_c = mat_orb_core.node_tree.nodes.get("Principled BSDF")
bsdf_c.inputs["Base Color"].default_value = (0.96, 1.0, 1.0, 1.0)
bsdf_c.inputs["Roughness"].default_value = 0.1
bsdf_c.inputs["Emission Color"].default_value = (0.94, 0.99, 1.0, 1.0)
bsdf_c.inputs["Emission Strength"].default_value = 1.95
obj_orb_core = link_bm("RelayCore_OrbCore", bm_core, mat_orb_core)

bm_mid = bmesh.new()
bmesh.ops.create_uvsphere(bm_mid, u_segments=36, v_segments=24, radius=ORB_RADIUS * 0.64)
bmesh.ops.translate(bm_mid, vec=ORB_CENTER, verts=bm_mid.verts)
mat_orb_mid = bpy.data.materials.new("Mat_OrbMid")
mat_orb_mid.use_nodes = True
mat_orb_mid.blend_method = 'BLEND'
bsdf_m = mat_orb_mid.node_tree.nodes.get("Principled BSDF")
bsdf_m.inputs["Base Color"].default_value = (0.04, 0.68, 0.96, 1.0)
bsdf_m.inputs["Alpha"].default_value = 0.42
bsdf_m.inputs["Roughness"].default_value = 0.12
bsdf_m.inputs["Emission Color"].default_value = (0.04, 0.68, 0.96, 1.0)
bsdf_m.inputs["Emission Strength"].default_value = 0.88
obj_orb_mid = link_bm("RelayCore_OrbMid", bm_mid, mat_orb_mid)

bm_shell = bmesh.new()
bmesh.ops.create_uvsphere(bm_shell, u_segments=36, v_segments=24, radius=ORB_RADIUS * 1.04)
bmesh.ops.translate(bm_shell, vec=ORB_CENTER, verts=bm_shell.verts)
obj_orb_shell = link_bm("RelayCore_OrbShell", bm_shell, bpy.data.materials.new("Mat_OrbShell"))
bpy.ops.object.select_all(action='DESELECT')
obj_orb_shell.select_set(True)
bpy.context.view_layer.objects.active = obj_orb_shell
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.sphere_project()
bpy.ops.object.mode_set(mode='OBJECT')

mat_orb_shell = obj_orb_shell.data.materials[0]
mat_orb_shell.use_nodes = True
mat_orb_shell.blend_method = 'BLEND'
nt_s = mat_orb_shell.node_tree
nt_s.nodes.clear()
out_s = nt_s.nodes.new("ShaderNodeOutputMaterial")
bsdf_s = nt_s.nodes.new("ShaderNodeBsdfPrincipled")
nt_s.links.new(bsdf_s.outputs["BSDF"], out_s.inputs["Surface"])
tex_s = nt_s.nodes.new("ShaderNodeTexImage")
im_s = bpy.data.images.load(orb_tex_path)
im_s.colorspace_settings.name = 'sRGB'
im_s.pack()
tex_s.image = im_s
nt_s.links.new(tex_s.outputs["Color"], bsdf_s.inputs["Base Color"])
nt_s.links.new(tex_s.outputs["Color"], bsdf_s.inputs["Emission Color"])
nt_s.links.new(tex_s.outputs["Alpha"], bsdf_s.inputs["Alpha"])
bsdf_s.inputs["Emission Strength"].default_value = 0.92
bsdf_s.inputs["Roughness"].default_value = 0.15

all_objs = [baked_obj, obj_vents, obj_conduit, obj_orb_core, obj_orb_mid, obj_orb_shell]
xs, ys, zs = [], [], []
for o in all_objs:
    for v in o.data.vertices:
        xs.append(v.co.x); ys.append(v.co.y); zs.append(v.co.z)
cx = (min(xs) + max(xs)) * 0.5
cy = (min(ys) + max(ys)) * 0.5
min_z, max_z = min(zs), max(zs)
scale_fac = TARGET_HEIGHT / max(max_z - min_z, 1e-5)

for o in all_objs:
    for v in o.data.vertices:
        v.co = Vector(((v.co.x - cx) * scale_fac,
                       (v.co.y - cy) * scale_fac,
                       (v.co.z - min_z) * scale_fac))
    o.data.update()

print(f"Normalized Relay Core: scale_fac={scale_fac:.5f}, body_verts={len(baked_obj.data.vertices)}, body_polys={len(baked_obj.data.polygons)}")

bpy.ops.object.select_all(action='DESELECT')
baked_obj.select_set(True)
bpy.context.view_layer.objects.active = baked_obj
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.005, area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
bpy.ops.object.mode_set(mode='OBJECT')

for o in (obj_vents, obj_conduit, obj_orb_core, obj_orb_mid, obj_orb_shell):
    o.hide_render = True

def bake_channel(channel_name, out_path, colorspace='sRGB'):
    img = bpy.data.images.new(f"bake_{channel_name}", width=TEX_SIZE, height=TEX_SIZE, alpha=False)
    img.colorspace_settings.name = colorspace
    img.filepath_raw = out_path
    img.file_format = 'PNG'
    orig_links, temp_nodes = [], []
    used_mats = [slot.material for slot in baked_obj.material_slots if slot.material]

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
    baked_obj.select_set(True)
    bpy.context.view_layer.objects.active = baked_obj
    scene.render.bake.margin = 8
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

for o in (obj_vents, obj_conduit, obj_orb_core, obj_orb_mid, obj_orb_shell):
    o.hide_render = False

ao_im = np.array(Image.open(os.path.join(TEX_DIR, "ao.png")).convert("L"))
r_im = np.array(Image.open(os.path.join(TEX_DIR, "rough.png")).convert("L"))
m_im = np.array(Image.open(os.path.join(TEX_DIR, "metal.png")).convert("L"))
orm = np.stack([ao_im, r_im, m_im], axis=-1)
orm_path = os.path.join(TEX_DIR, "orm.png")
Image.fromarray(orm, mode="RGB").save(orm_path, optimize=True, compress_level=9)

for fn in ["albedo.png", "emissive.png", "normal.png"]:
    p = os.path.join(TEX_DIR, fn)
    Image.open(p).convert("RGB").save(p, optimize=True, compress_level=9)

baked_mat = bpy.data.materials.new("env_relay_core_PBR")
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
bsdf.inputs["Emission Strength"].default_value = 1.25

nrm_map = nt.nodes.new("ShaderNodeNormalMap")
nrm_map.inputs["Strength"].default_value = 1.0
nt.links.new(t_nrm.outputs["Color"], nrm_map.inputs["Color"])
nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

baked_obj.data.materials.clear()
baked_obj.data.materials.append(baked_mat)

root_empty = bpy.data.objects.new("env_relay_core", None)
scene.collection.objects.link(root_empty)
for o in all_objs:
    o.parent = root_empty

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
assert fsize <= 8 * 1024 * 1024, f"GLB exceeds 8 MB limit: {fsize}"
print(f"EXPORTED OK: {OUT_GLB} ({fsize:,} bytes, {fsize/1024/1024:.2f} MiB, header verified)")
