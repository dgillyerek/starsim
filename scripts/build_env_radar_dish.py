import bpy
import bmesh
import math
import os
import struct
import numpy as np
from PIL import Image
from mathutils import Vector, Matrix, Euler

# ==============================================================================
# StarSim — env_radar_dish.glb Procedural Blender 4.2.3 + Cycles 2K PBR Builder
# ==============================================================================
WORK_DIR = "/workspace/starsim-all-assets/env_radar_dish/work"
OUT_GLB = os.environ.get("OUT_GLB", "/workspace/starsim-all-assets/env_radar_dish/final/env_radar_dish.glb")
TEX_DIR = os.path.join(WORK_DIR, "textures")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)

TEX_SIZE = int(os.environ.get("TEX_SIZE", "2048"))
BAKE_SAMPLES = int(os.environ.get("BAKE_SAMPLES", "24"))

# Exact main baseline Three.js Y-up height = 6.9544
TARGET_HEIGHT = 6.9544

# Dish orientation parameters (Blender Z-up, camera sits along -Y looking toward +Y)
DISH_YAW_DEG  = float(os.environ.get("DISH_YAW_DEG", "-35.0"))
DISH_TILT_DEG = float(os.environ.get("DISH_TILT_DEG", "54.0"))

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = BAKE_SAMPLES
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 2

# ------------------------------------------------------------------------------
# BMesh Geometry Helpers
# ------------------------------------------------------------------------------
def merge_bm(dst, src):
    vert_map = {}
    for v in src.verts:
        vert_map[v.index] = dst.verts.new(v.co)
    dst.verts.ensure_lookup_table()
    for f in src.faces:
        try:
            dst.faces.new([vert_map[v.index] for v in f.verts])
        except ValueError:
            pass
    src.free()

def add_box(bm, size, center=(0,0,0), rot=(0,0,0), bevel_w=0.0, mat_xform=None):
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    M = Matrix.Translation(center) @ Euler(rot, 'XYZ').to_matrix().to_4x4() @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    if mat_xform is not None:
        M = mat_xform @ M
    bmesh.ops.transform(tmp, matrix=M, verts=tmp.verts)
    if bevel_w > 0.0:
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=bevel_w, segments=2, affect='EDGES', clamp_overlap=True)
    merge_bm(bm, tmp)

def add_cyl(bm, r1, r2, depth, segs=24, center=(0,0,0), rot=(0,0,0), cap=True, mat_xform=None):
    tmp = bmesh.new()
    bmesh.ops.create_cone(tmp, cap_ends=cap, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth)
    M = Matrix.Translation(center) @ Euler(rot, 'XYZ').to_matrix().to_4x4()
    if mat_xform is not None:
        M = mat_xform @ M
    bmesh.ops.transform(tmp, matrix=M, verts=tmp.verts)
    merge_bm(bm, tmp)

def add_tube_segment(bm, p0, p1, r0, r1=None, segs=12, cap=True, mat_xform=None):
    if r1 is None:
        r1 = r0
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
        return
    mid = (v0 + v1) * 0.5
    q = Vector((0, 0, 1)).rotation_difference(dv.normalized())
    tmp = bmesh.new()
    bmesh.ops.create_cone(tmp, cap_ends=cap, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=length)
    M = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
    if mat_xform is not None:
        M = mat_xform @ M
    bmesh.ops.transform(tmp, matrix=M, verts=tmp.verts)
    merge_bm(bm, tmp)

def add_beam(bm, p0, p1, w, h, bevel_w=0.0, mat_xform=None):
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
        return
    mid = (v0 + v1) * 0.5
    q = Vector((0, 0, 1)).rotation_difference(dv.normalized())
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    M = Matrix.Translation(mid) @ q.to_matrix().to_4x4() @ Matrix.Diagonal((w, h, length, 1.0))
    if mat_xform is not None:
        M = mat_xform @ M
    bmesh.ops.transform(tmp, matrix=M, verts=tmp.verts)
    if bevel_w > 0.0:
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=bevel_w, segments=1, affect='EDGES', clamp_overlap=True)
    merge_bm(bm, tmp)

def add_torus_ring(bm, major_r, minor_r, major_segs=48, minor_segs=12, z_off=0.0, mat_xform=None):
    tmp = bmesh.new()
    rings = []
    for i in range(major_segs):
        a = 2.0 * math.pi * i / major_segs
        ca, sa = math.cos(a), math.sin(a)
        ring = []
        for j in range(minor_segs):
            b = 2.0 * math.pi * j / minor_segs
            r = major_r + minor_r * math.cos(b)
            z = z_off + minor_r * math.sin(b)
            ring.append(tmp.verts.new((r * ca, r * sa, z)))
        rings.append(ring)
    for i in range(major_segs):
        rA = rings[i]
        rB = rings[(i + 1) % major_segs]
        for j in range(minor_segs):
            jn = (j + 1) % minor_segs
            tmp.faces.new((rA[j], rB[j], rB[jn], rA[jn]))
    if mat_xform is not None:
        bmesh.ops.transform(tmp, matrix=mat_xform, verts=tmp.verts)
    merge_bm(bm, tmp)

def add_gear(bm, r_root, r_tip, width, teeth=28, center=(0,0,0), rot=(0,0,0), mat_xform=None):
    tmp = bmesh.new()
    bmesh.ops.create_cone(tmp, cap_ends=True, cap_tris=False, segments=teeth, radius1=r_root, radius2=r_root, depth=width)
    tooth_w = (2.0 * math.pi * r_root / teeth) * 0.48
    tooth_h = r_tip - r_root
    for i in range(teeth):
        ang = 2.0 * math.pi * i / teeth
        tx = (r_root + tooth_h * 0.45) * math.cos(ang)
        ty = (r_root + tooth_h * 0.45) * math.sin(ang)
        tbm = bmesh.new()
        bmesh.ops.create_cube(tbm, size=1.0)
        Mt = Matrix.Translation((tx, ty, 0)) @ Matrix.Rotation(ang, 4, 'Z') @ Matrix.Diagonal((tooth_h * 1.1, tooth_w, width * 0.96, 1.0))
        bmesh.ops.transform(tbm, matrix=Mt, verts=tbm.verts)
        merge_bm(tmp, tbm)
    M = Matrix.Translation(center) @ Euler(rot, 'XYZ').to_matrix().to_4x4()
    if mat_xform is not None:
        M = mat_xform @ M
    bmesh.ops.transform(tmp, matrix=M, verts=tmp.verts)
    merge_bm(bm, tmp)

# ------------------------------------------------------------------------------
# Material Pools
# ------------------------------------------------------------------------------
bm_concrete   = bmesh.new()
bm_dark_steel = bmesh.new()
bm_olive_dish = bmesh.new()
bm_dish_ribs  = bmesh.new()
bm_trim_steel = bmesh.new()
bm_chrome     = bmesh.new()
bm_hazard     = bmesh.new()
bm_amber_glow = bmesh.new()

# ==============================================================================
# 1. OCTAGONAL CONCRETE PEDESTAL BASE (z = 0.00 .. 0.84)
# ==============================================================================
R_BASE_OUT = 2.42
R_BASE_TOP = 1.68
Z_SKIRT    = 0.31
Z_BASE_TOP = 0.84

def build_octagon_pedestal():
    tmp = bmesh.new()
    segs = 8
    rot0 = math.pi / 8.0
    v_bot, v_mid, v_top = [], [], []
    for i in range(segs):
        a = rot0 + 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        v_bot.append(tmp.verts.new((R_BASE_OUT * ca, R_BASE_OUT * sa, 0.0)))
        v_mid.append(tmp.verts.new((R_BASE_OUT * ca, R_BASE_OUT * sa, Z_SKIRT)))
        v_top.append(tmp.verts.new((R_BASE_TOP * ca, R_BASE_TOP * sa, Z_BASE_TOP)))
    tmp.faces.new(list(reversed(v_bot)))
    tmp.faces.new(v_top)
    for i in range(segs):
        jn = (i + 1) % segs
        tmp.faces.new((v_bot[i], v_bot[jn], v_mid[jn], v_mid[i]))
        tmp.faces.new((v_mid[i], v_mid[jn], v_top[jn], v_top[i]))
    bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=0.028, segments=2, affect='EDGES', clamp_overlap=True)
    merge_bm(bm_concrete, tmp)

    # 8 recessed square steel anchor / tie-down plates flush on each chamfer face
    r_mid_flat = 0.5 * (R_BASE_OUT + R_BASE_TOP) * math.cos(math.pi / 8.0)
    z_mid_chamfer = 0.5 * (Z_SKIRT + Z_BASE_TOP)
    dr_flat = (R_BASE_OUT - R_BASE_TOP) * math.cos(math.pi / 8.0)
    dz_ch   = Z_BASE_TOP - Z_SKIRT
    tilt_from_z = math.atan2(dz_ch, dr_flat)
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        nx, ny = math.cos(a), math.sin(a)
        n_vec = Vector((nx * math.sin(tilt_from_z), ny * math.sin(tilt_from_z), math.cos(tilt_from_z))).normalized()
        t_x   = Vector((-ny, nx, 0.0)).normalized()
        t_y   = n_vec.cross(t_x).normalized()
        pos   = Vector((r_mid_flat * nx, r_mid_flat * ny, z_mid_chamfer)) + n_vec * 0.005
        M_face = Matrix((
            (t_x.x, t_y.x, n_vec.x, pos.x),
            (t_x.y, t_y.y, n_vec.y, pos.y),
            (t_x.z, t_y.z, n_vec.z, pos.z),
            (0.0,   0.0,   0.0,     1.0),
        ))
        fw, fh, ft = 0.37, 0.33, 0.068
        bar = 0.074
        add_box(bm_trim_steel, (fw, bar, ft), center=(0, (fh-bar)*0.5, ft*0.45), bevel_w=0.008, mat_xform=M_face)
        add_box(bm_trim_steel, (fw, bar, ft), center=(0, -(fh-bar)*0.5, ft*0.45), bevel_w=0.008, mat_xform=M_face)
        add_box(bm_trim_steel, (bar, fh - 2*bar + 0.01, ft), center=((fw-bar)*0.5, 0, ft*0.45), bevel_w=0.008, mat_xform=M_face)
        add_box(bm_trim_steel, (bar, fh - 2*bar + 0.01, ft), center=(-(fw-bar)*0.5, 0, ft*0.45), bevel_w=0.008, mat_xform=M_face)
        add_box(bm_dark_steel, (fw - 1.5*bar, fh - 1.5*bar, 0.025), center=(0, 0, 0.01), mat_xform=M_face)
        for sx in (-1, 1):
            for sy in (-1, 1):
                add_cyl(bm_trim_steel, 0.018, 0.018, 0.028, segs=6, center=(sx*(fw*0.5-0.037), sy*(fh*0.5-0.037), ft*0.92), mat_xform=M_face)

build_octagon_pedestal()

# ==============================================================================
# 2. CYLINDRICAL ARMORED TURRET / DRUM BASE (z = 0.84 .. 2.18)
# ==============================================================================
Z_DRUM_BOT = Z_BASE_TOP
R_DRUM = 1.12

def build_armored_drum():
    add_cyl(bm_dark_steel, 1.30, 1.28, 0.10, segs=32, center=(0, 0, Z_DRUM_BOT + 0.05))
    add_cyl(bm_dark_steel, R_DRUM, R_DRUM, 0.92, segs=40, center=(0, 0, Z_DRUM_BOT + 0.55))
    add_cyl(bm_hazard, R_DRUM + 0.014, R_DRUM + 0.014, 0.21, segs=48, center=(0, 0, Z_DRUM_BOT + 0.205), cap=False)

    # 8 heavy trapezoidal buttress gussets at 22.5 + k*45 deg
    for i in range(8):
        a = math.pi / 8.0 + 2.0 * math.pi * i / 8.0
        M_g = Matrix.Rotation(a, 4, 'Z')
        add_box(bm_trim_steel, (0.29, 0.165, 0.64), center=(R_DRUM + 0.08, 0, Z_DRUM_BOT + 0.33), bevel_w=0.012, mat_xform=M_g)
        add_beam(bm_trim_steel, (R_DRUM + 0.02, 0, Z_DRUM_BOT + 0.66), (R_DRUM + 0.29, 0, Z_DRUM_BOT + 0.09), 0.135, 0.165, bevel_w=0.01, mat_xform=M_g)
        add_box(bm_dark_steel, (0.29, 0.26, 0.08), center=(R_DRUM + 0.22, 0, Z_DRUM_BOT + 0.04), bevel_w=0.008, mat_xform=M_g)
        for sy in (-0.078, 0.078):
            add_cyl(bm_trim_steel, 0.022, 0.022, 0.032, segs=6, center=(R_DRUM + 0.28, sy, Z_DRUM_BOT + 0.09), mat_xform=M_g)

    # Twin vertical pipes/conduits at front (-Y = -90 deg) and left (180 deg)
    for pipe_ang in (-math.pi/2.0, math.pi):
        M_p = Matrix.Rotation(pipe_ang, 4, 'Z')
        for sy in (-0.070, 0.070):
            add_cyl(bm_trim_steel, 0.038, 0.038, 0.86, segs=12, center=(R_DRUM + 0.084, sy, Z_DRUM_BOT + 0.47), mat_xform=M_p)
            add_cyl(bm_trim_steel, 0.038, 0.038, 0.11, segs=12, center=(R_DRUM + 0.04, sy, Z_DRUM_BOT + 0.88), rot=(0, math.pi/2, 0), mat_xform=M_p)
            add_cyl(bm_dark_steel, 0.056, 0.056, 0.07, segs=12, center=(R_DRUM + 0.084, sy, Z_DRUM_BOT + 0.035), mat_xform=M_p)
        for cz in (Z_DRUM_BOT + 0.28, Z_DRUM_BOT + 0.64):
            add_box(bm_dark_steel, (0.08, 0.25, 0.052), center=(R_DRUM + 0.076, 0, cz), bevel_w=0.005, mat_xform=M_p)

    # Hinged inspection doors on remaining 6 faces
    for i in range(8):
        a = 2.0 * math.pi * i / 8.0
        if i in (4, 6):
            continue
        M_d = Matrix.Rotation(a, 4, 'Z')
        add_box(bm_trim_steel, (0.06, 0.42, 0.40), center=(R_DRUM + 0.018, 0, Z_DRUM_BOT + 0.59), bevel_w=0.008, mat_xform=M_d)
        add_box(bm_dark_steel, (0.08, 0.045, 0.08), center=(R_DRUM + 0.032, -0.19, Z_DRUM_BOT + 0.70), mat_xform=M_d)
        add_box(bm_dark_steel, (0.08, 0.045, 0.08), center=(R_DRUM + 0.032, -0.19, Z_DRUM_BOT + 0.49), mat_xform=M_d)
        add_box(bm_dark_steel, (0.08, 0.055, 0.09), center=(R_DRUM + 0.032, 0.16, Z_DRUM_BOT + 0.59), mat_xform=M_d)

    # Upper stepped slewing collar & bolt rings
    add_cyl(bm_trim_steel, 1.22, 1.22, 0.12, segs=40, center=(0, 0, Z_DRUM_BOT + 1.03))
    add_cyl(bm_dark_steel, 1.15, 1.13, 0.09, segs=40, center=(0, 0, Z_DRUM_BOT + 1.13))
    add_cyl(bm_trim_steel, 1.08, 1.04, 0.13, segs=40, center=(0, 0, Z_DRUM_BOT + 1.24))
    for i in range(24):
        a = 2.0 * math.pi * i / 24.0
        add_cyl(bm_dark_steel, 0.024, 0.024, 0.038, segs=6, center=(1.16 * math.cos(a), 1.16 * math.sin(a), Z_DRUM_BOT + 1.10))
    for i in range(20):
        a = 2.0 * math.pi * i / 20.0
        add_cyl(bm_dark_steel, 0.022, 0.022, 0.038, segs=6, center=(0.98 * math.cos(a), 0.98 * math.sin(a), Z_DRUM_BOT + 1.31))

build_armored_drum()
Z_TURNTABLE_TOP = Z_DRUM_BOT + 1.30  # 2.14

# ==============================================================================
# 3. ELEVATION YOKE, GEARED TRUNNION AXLE & HYDRAULIC ACTUATORS
# ==============================================================================
yaw_rad = math.radians(DISH_YAW_DEG)
M_yoke = Matrix.Translation((0, 0, Z_TURNTABLE_TOP)) @ Matrix.Rotation(yaw_rad, 4, 'Z')

Z_AXLE = 0.58
ARM_X  = 0.88          # widened to fill left/right yoke silhouette cleanly
UP_Y   = 0.90          # leaned slightly further back-right to match concept arm angle
UP_Z   = 1.84

def build_elevation_yoke():
    add_box(bm_dark_steel, (1.74, 1.14, 0.12), center=(0, 0.04, 0.06), bevel_w=0.015, mat_xform=M_yoke)

    # Central horizontal ribbed motor/gearbox housing
    add_cyl(bm_dark_steel, 0.35, 0.35, 0.92, segs=24, center=(0, 0, Z_AXLE), rot=(0, math.pi/2, 0), mat_xform=M_yoke)
    for i in range(14):
        ang = 2.0 * math.pi * i / 14.0
        ry = 0.355 * math.cos(ang)
        rz = Z_AXLE + 0.355 * math.sin(ang)
        add_box(bm_trim_steel, (0.54, 0.036, 0.036), center=(0, ry, rz), rot=(ang, 0, 0), mat_xform=M_yoke)

    # Two toothed elevation gear rings flanking the gearbox
    for sx in (-1, 1):
        add_gear(bm_trim_steel, 0.39, 0.46, 0.105, teeth=28, center=(sx * 0.35, 0, Z_AXLE), rot=(0, math.pi/2, 0), mat_xform=M_yoke)
        add_box(bm_dark_steel, (0.16, 0.82, 0.54), center=(sx * 0.49, 0, 0.29), bevel_w=0.015, mat_xform=M_yoke)
        add_cyl(bm_dark_steel, 0.43, 0.43, 0.18, segs=24, center=(sx * 0.49, 0, Z_AXLE), rot=(0, math.pi/2, 0), mat_xform=M_yoke)
        add_cyl(bm_trim_steel, 0.33, 0.33, 0.28, segs=24, center=(sx * 0.66, 0, Z_AXLE), rot=(0, math.pi/2, 0), mat_xform=M_yoke)

    p_lo = Vector((0, 0, Z_AXLE))
    p_hi = Vector((0, UP_Y, UP_Z))
    arm_vec = p_hi - p_lo
    arm_len = arm_vec.length
    arm_pitch = math.atan2(arm_vec.y, arm_vec.z)

    for sx in (-1, 1):
        ax = sx * ARM_X
        # Lower circular hub boss + bolt ring
        add_cyl(bm_trim_steel, 0.42, 0.42, 0.28, segs=24, center=(ax, 0, Z_AXLE), rot=(0, math.pi/2, 0), mat_xform=M_yoke)
        add_cyl(bm_dark_steel, 0.23, 0.23, 0.31, segs=20, center=(ax, 0, Z_AXLE), rot=(0, math.pi/2, 0), mat_xform=M_yoke)
        add_cyl(bm_trim_steel, 0.115, 0.115, 0.35, segs=16, center=(ax, 0, Z_AXLE), rot=(0, math.pi/2, 0), mat_xform=M_yoke)
        for bi in range(8):
            ba = 2.0 * math.pi * bi / 8.0
            add_cyl(bm_dark_steel, 0.025, 0.025, 0.29, segs=6, center=(ax, 0.31*math.cos(ba), Z_AXLE + 0.31*math.sin(ba)), rot=(0, math.pi/2, 0), mat_xform=M_yoke)

        # Upper circular hub boss + bolt ring
        add_cyl(bm_trim_steel, 0.37, 0.37, 0.26, segs=24, center=(ax, UP_Y, UP_Z), rot=(0, math.pi/2, 0), mat_xform=M_yoke)
        add_cyl(bm_dark_steel, 0.21, 0.21, 0.31, segs=20, center=(ax, UP_Y, UP_Z), rot=(0, math.pi/2, 0), mat_xform=M_yoke)
        add_cyl(bm_trim_steel, 0.105, 0.105, 0.35, segs=16, center=(ax, UP_Y, UP_Z), rot=(0, math.pi/2, 0), mat_xform=M_yoke)
        for bi in range(8):
            ba = 2.0 * math.pi * bi / 8.0
            add_cyl(bm_dark_steel, 0.023, 0.023, 0.29, segs=6, center=(ax, UP_Y + 0.28*math.cos(ba), UP_Z + 0.28*math.sin(ba)), rot=(0, math.pi/2, 0), mat_xform=M_yoke)

        # Heavy box-section structural arm
        arm_mid = (Vector((ax, 0, Z_AXLE)) + Vector((ax, UP_Y, UP_Z))) * 0.5
        M_arm = M_yoke @ Matrix.Translation(arm_mid) @ Matrix.Rotation(-arm_pitch, 4, 'X')
        add_box(bm_trim_steel, (0.23, 0.58, arm_len), center=(0, 0, 0), bevel_w=0.018, mat_xform=M_arm)
        add_box(bm_dark_steel, (0.25, 0.28, arm_len * 0.60), center=(0, 0, 0), bevel_w=0.010, mat_xform=M_arm)
        add_box(bm_trim_steel, (0.27, 0.09, arm_len * 0.84), center=(0, 0.22, 0), bevel_w=0.008, mat_xform=M_arm)
        add_box(bm_trim_steel, (0.27, 0.09, arm_len * 0.84), center=(0, -0.22, 0), bevel_w=0.008, mat_xform=M_arm)

        # Hydraulic elevation actuator behind each arm
        h_bot = Vector((ax * 0.94, 0.44, Z_AXLE + 0.04))
        h_top = Vector((ax * 0.94, UP_Y + 0.34, UP_Z - 0.14))
        h_mid = h_bot.lerp(h_top, 0.56)
        add_box(bm_dark_steel, (0.16, 0.26, 0.18), center=(ax * 0.94, 0.32, Z_AXLE + 0.02), bevel_w=0.01, mat_xform=M_yoke)
        add_box(bm_dark_steel, (0.16, 0.30, 0.18), center=(ax * 0.94, UP_Y + 0.22, UP_Z - 0.10), bevel_w=0.01, mat_xform=M_yoke)
        add_tube_segment(bm_dark_steel, h_bot, h_mid, 0.108, 0.108, segs=16, mat_xform=M_yoke)
        add_tube_segment(bm_trim_steel, h_mid - (h_top - h_bot).normalized()*0.05, h_mid + (h_top - h_bot).normalized()*0.03, 0.126, 0.126, segs=16, mat_xform=M_yoke)
        add_tube_segment(bm_chrome, h_mid, h_top, 0.062, 0.062, segs=14, mat_xform=M_yoke)

    # Upper cross-axle & rear dish cradle drum
    add_cyl(bm_dark_steel, 0.30, 0.30, ARM_X * 2.0, segs=24, center=(0, UP_Y, UP_Z), rot=(0, math.pi/2, 0), mat_xform=M_yoke)
    add_cyl(bm_trim_steel, 0.65, 0.58, 0.72, segs=24, center=(0, UP_Y - 0.14, UP_Z + 0.16), rot=(math.radians(90 - DISH_TILT_DEG), 0, 0), mat_xform=M_yoke)

build_elevation_yoke()

# ==============================================================================
# 4. LARGE PARABOLIC DISH, 16 RADIAL RIBS, 2 RING SEAMS & REAR SPACE-FRAME TRUSS
# ==============================================================================
tilt_from_vert = math.radians(90.0 - DISH_TILT_DEG)
DISH_VERTEX_LOCAL = Vector((-0.24, UP_Y - 0.90 * math.cos(math.radians(DISH_TILT_DEG)) - 0.24, UP_Z + 0.58 * math.sin(math.radians(DISH_TILT_DEG)) + 0.08))
M_dish = M_yoke @ Matrix.Translation(DISH_VERTEX_LOCAL) @ Matrix.Rotation(tilt_from_vert, 4, 'X')

R_DISH = 2.28
DISH_DEPTH = 0.84
K_PARAB = DISH_DEPTH / (R_DISH ** 2)
SHELL_THICK = 0.055

def z_parab(r):
    return K_PARAB * (r * r)

def build_parabolic_dish():
    tmp = bmesh.new()
    n_ang = 64
    n_rad = 18
    front_rings = []
    back_rings = []
    v_fc = tmp.verts.new((0, 0, 0))
    v_bc = tmp.verts.new((0, 0, -SHELL_THICK))
    for ir in range(1, n_rad + 1):
        r = R_DISH * (ir / n_rad)
        zf = z_parab(r)
        zb = zf - SHELL_THICK
        fr, br = [], []
        for ia in range(n_ang):
            a = 2.0 * math.pi * ia / n_ang
            ca, sa = math.cos(a), math.sin(a)
            fr.append(tmp.verts.new((r * ca, r * sa, zf)))
            br.append(tmp.verts.new((r * ca, r * sa, zb)))
        front_rings.append(fr)
        back_rings.append(br)

    for ia in range(n_ang):
        ian = (ia + 1) % n_ang
        tmp.faces.new((v_fc, front_rings[0][ia], front_rings[0][ian]))
        tmp.faces.new((v_bc, back_rings[0][ian], back_rings[0][ia]))
    for ir in range(len(front_rings) - 1):
        fA, fB = front_rings[ir], front_rings[ir + 1]
        bA, bB = back_rings[ir], back_rings[ir + 1]
        for ia in range(n_ang):
            ian = (ia + 1) % n_ang
            tmp.faces.new((fA[ia], fB[ia], fB[ian], fA[ian]))
            tmp.faces.new((bA[ian], bB[ian], bB[ia], bA[ia]))
    fL, bL = front_rings[-1], back_rings[-1]
    for ia in range(n_ang):
        ian = (ia + 1) % n_ang
        tmp.faces.new((fL[ia], bL[ia], bL[ian], fL[ian]))
    bmesh.ops.transform(tmp, matrix=M_dish, verts=tmp.verts)
    merge_bm(bm_olive_dish, tmp)

    # Central circular bolted hub plate on dish interior
    R_HUB = 0.44
    add_cyl(bm_olive_dish, R_HUB, R_HUB * 0.96, 0.055, segs=32, center=(0, 0, z_parab(R_HUB*0.5) + 0.022), mat_xform=M_dish)
    add_torus_ring(bm_dish_ribs, R_HUB, 0.022, major_segs=32, minor_segs=8, z_off=z_parab(R_HUB) + 0.016, mat_xform=M_dish)
    for i in range(16):
        a = 2.0 * math.pi * i / 16.0
        rr = R_HUB - 0.052
        add_cyl(bm_dish_ribs, 0.014, 0.014, 0.020, segs=6, center=(rr*math.cos(a), rr*math.sin(a), z_parab(rr) + 0.046), mat_xform=M_dish)

    # 16 radial raised structural seam ribs + rivets (crisp & sleek like concept)
    N_RIBS = 16
    for i in range(N_RIBS):
        a = 2.0 * math.pi * i / N_RIBS
        ca, sa = math.cos(a), math.sin(a)
        segs_rib = 8
        for s in range(segs_rib):
            r0 = R_HUB + (R_DISH - R_HUB) * (s / segs_rib)
            r1 = R_HUB + (R_DISH - R_HUB) * ((s + 1) / segs_rib)
            p0 = (r0 * ca, r0 * sa, z_parab(r0) + 0.014)
            p1 = (r1 * ca, r1 * sa, z_parab(r1) + 0.014)
            add_beam(bm_dish_ribs, p0, p1, 0.022, 0.018, bevel_w=0.003, mat_xform=M_dish)
        for rr in (0.72, 0.96, 1.32, 1.60, 1.96, 2.20):
            add_cyl(bm_dish_ribs, 0.011, 0.011, 0.018, segs=6, center=(rr*ca, rr*sa, z_parab(rr) + 0.024), mat_xform=M_dish)

    # 2 concentric raised ring seams
    for rr in (1.12, 1.74):
        add_torus_ring(bm_dish_ribs, rr, 0.016, major_segs=64, minor_segs=8, z_off=z_parab(rr) + 0.010, mat_xform=M_dish)
        for j in range(32):
            a = 2.0 * math.pi * (j + 0.5) / 32.0
            add_cyl(bm_dish_ribs, 0.011, 0.011, 0.016, segs=6, center=(rr*math.cos(a), rr*math.sin(a), z_parab(rr) + 0.022), mat_xform=M_dish)

    # Thick rolled tubular outer rim lip + 16 perimeter clamp straps
    Z_RIM = z_parab(R_DISH)
    add_torus_ring(bm_dish_ribs, R_DISH, 0.070, major_segs=64, minor_segs=14, z_off=Z_RIM, mat_xform=M_dish)
    for i in range(N_RIBS):
        a = 2.0 * math.pi * i / N_RIBS
        M_cl = M_dish @ Matrix.Rotation(a, 4, 'Z')
        add_box(bm_trim_steel, (0.175, 0.098, 0.165), center=(R_DISH, 0, Z_RIM - 0.01), bevel_w=0.010, mat_xform=M_cl)

    # REAR TUBULAR SPACE-FRAME TRUSS RING
    R_BACK_RING = R_DISH - 0.11
    Z_BACK_RING = Z_RIM - 0.44
    add_torus_ring(bm_trim_steel, R_BACK_RING, 0.054, major_segs=64, minor_segs=10, z_off=Z_BACK_RING, mat_xform=M_dish)
    R_INNER_BACK = 1.32
    Z_INNER_BACK = z_parab(R_INNER_BACK) - 0.32
    add_torus_ring(bm_dark_steel, R_INNER_BACK, 0.046, major_segs=48, minor_segs=10, z_off=Z_INNER_BACK, mat_xform=M_dish)

    for i in range(N_RIBS):
        a0 = 2.0 * math.pi * i / N_RIBS
        a1 = 2.0 * math.pi * (i + 1) / N_RIBS
        am = 0.5 * (a0 + a1)
        p_rim0 = Vector((R_DISH * math.cos(a0), R_DISH * math.sin(a0), Z_RIM - 0.02))
        p_rimM = Vector((R_DISH * math.cos(am), R_DISH * math.sin(am), Z_RIM - 0.02))
        p_bk0  = Vector((R_BACK_RING * math.cos(a0), R_BACK_RING * math.sin(a0), Z_BACK_RING))
        p_bk1  = Vector((R_BACK_RING * math.cos(a1), R_BACK_RING * math.sin(a1), Z_BACK_RING))
        p_in0  = Vector((R_INNER_BACK * math.cos(a0), R_INNER_BACK * math.sin(a0), Z_INNER_BACK))
        p_hub0 = Vector((0.48 * math.cos(a0), 0.48 * math.sin(a0), -0.25))

        add_tube_segment(bm_trim_steel, p_rim0, p_bk0, 0.042, 0.042, segs=10, mat_xform=M_dish)
        add_tube_segment(bm_trim_steel, p_bk0, p_rimM, 0.034, 0.034, segs=8, mat_xform=M_dish)
        add_tube_segment(bm_trim_steel, p_rimM, p_bk1, 0.034, 0.034, segs=8, mat_xform=M_dish)
        add_tube_segment(bm_dark_steel, p_bk0, p_in0, 0.042, 0.042, segs=10, mat_xform=M_dish)
        add_tube_segment(bm_dark_steel, p_in0, p_hub0, 0.048, 0.048, segs=10, mat_xform=M_dish)

    add_cyl(bm_dark_steel, 0.60, 0.66, 0.38, segs=24, center=(0, 0, -0.23), mat_xform=M_dish)

build_parabolic_dish()

# ==============================================================================
# 5. TRIPOD FEED HORN & GLOWING AMBER EMITTER DOME
# ==============================================================================
Z_HORN = 2.02
R_STRUT_FOOT = 1.28

def build_feed_horn():
    add_cyl(bm_dark_steel, 0.22, 0.20, 0.44, segs=24, center=(0, 0, Z_HORN), mat_xform=M_dish)
    add_cyl(bm_trim_steel, 0.26, 0.26, 0.075, segs=24, center=(0, 0, Z_HORN - 0.14), mat_xform=M_dish)
    add_cyl(bm_trim_steel, 0.25, 0.23, 0.085, segs=24, center=(0, 0, Z_HORN + 0.16), mat_xform=M_dish)
    add_cyl(bm_dark_steel, 0.175, 0.138, 0.085, segs=24, center=(0, 0, Z_HORN + 0.235), mat_xform=M_dish)
    for i in range(12):
        a = 2.0 * math.pi * i / 12.0
        add_cyl(bm_dark_steel, 0.014, 0.014, 0.025, segs=6, center=(0.23*math.cos(a), 0.23*math.sin(a), Z_HORN + 0.21), mat_xform=M_dish)

    # Warm glowing copper-amber dome
    tmp_glow = bmesh.new()
    bmesh.ops.create_uvsphere(tmp_glow, u_segments=20, v_segments=14, radius=0.094)
    M_glow = M_dish @ Matrix.Translation((0, 0, Z_HORN + 0.27)) @ Matrix.Diagonal((1.0, 1.0, 0.82, 1.0))
    bmesh.ops.transform(tmp_glow, matrix=M_glow, verts=tmp_glow.verts)
    merge_bm(bm_amber_glow, tmp_glow)

    # 3 tripod struts rotated to match concept art (right-upper, bottom-center, left-lower)
    strut_angles_deg = [0.0, 120.0, 240.0]
    for adeg in strut_angles_deg:
        a = math.radians(adeg)
        ca, sa = math.cos(a), math.sin(a)
        p_foot = Vector((R_STRUT_FOOT * ca, R_STRUT_FOOT * sa, z_parab(R_STRUT_FOOT) + 0.03))
        p_top  = Vector((0.21 * ca, 0.21 * sa, Z_HORN + 0.10))
        add_beam(bm_trim_steel, p_foot, p_top, 0.075, 0.075, bevel_w=0.008, mat_xform=M_dish)
        slope = math.atan(2.0 * K_PARAB * R_STRUT_FOOT)
        M_ft = M_dish @ Matrix.Translation(p_foot) @ Matrix.Rotation(a, 4, 'Z') @ Matrix.Rotation(-slope, 4, 'Y')
        add_box(bm_dark_steel, (0.25, 0.21, 0.06), center=(0, 0, 0.01), bevel_w=0.008, mat_xform=M_ft)
        for sx in (-0.088, 0.088):
            for sy in (-0.068, 0.068):
                add_cyl(bm_trim_steel, 0.014, 0.014, 0.025, segs=6, center=(sx, sy, 0.045), mat_xform=M_ft)
        add_box(bm_dark_steel, (0.125, 0.115, 0.145), center=(0.22*ca, 0.22*sa, Z_HORN + 0.09), rot=(0, 0, a), bevel_w=0.008, mat_xform=M_dish)

build_feed_horn()

# ==============================================================================
# 6. PROCEDURAL CYCLES PBR MATERIALS (Tuned to Concept Art Palette)
# ==============================================================================
def make_concrete_mat():
    mat = bpy.data.materials.new("RadarConcrete")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 4.2
    n1.inputs["Detail"].default_value = 12.0
    n1.inputs["Roughness"].default_value = 0.74
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 26.0
    n2.inputs["Detail"].default_value = 10.0
    n2.inputs["Roughness"].default_value = 0.78
    nt.links.new(tc.outputs["Object"], n2.inputs["Vector"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = 'DISTANCE_TO_EDGE'
    vor.inputs["Scale"].default_value = 3.2
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])

    cr_crk = nt.nodes.new("ShaderNodeValToRGB")
    cr_crk.color_ramp.elements[0].position = 0.0
    cr_crk.color_ramp.elements[0].color = (0.14, 0.135, 0.115, 1.0)
    cr_crk.color_ramp.elements[1].position = 0.055
    cr_crk.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(vor.outputs["Distance"], cr_crk.inputs["Fac"])

    mix_n = nt.nodes.new("ShaderNodeMix")
    mix_n.data_type = 'FLOAT'
    mix_n.inputs["Factor"].default_value = 0.48
    nt.links.new(n1.outputs["Fac"], mix_n.inputs["A"])
    nt.links.new(n2.outputs["Fac"], mix_n.inputs["B"])

    # Gritty warm-taupe weathered concrete matching concept [140, 138, 126]
    cr_col = nt.nodes.new("ShaderNodeValToRGB")
    cr_col.color_ramp.elements[0].position = 0.24
    cr_col.color_ramp.elements[0].color = (0.095, 0.092, 0.078, 1.0)
    cr_col.color_ramp.elements[1].position = 0.76
    cr_col.color_ramp.elements[1].color = (0.205, 0.198, 0.170, 1.0)
    nt.links.new(mix_n.outputs["Result"], cr_col.inputs["Fac"])

    # Subtle vertical darkening near ground (z=0..0.35)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    mr_z = nt.nodes.new("ShaderNodeMapRange")
    mr_z.inputs["From Min"].default_value = 0.0
    mr_z.inputs["From Max"].default_value = 0.45
    mr_z.inputs["To Min"].default_value = 0.65
    mr_z.inputs["To Max"].default_value = 1.0
    nt.links.new(sep.outputs["Z"], mr_z.inputs["Value"])

    mix_z = nt.nodes.new("ShaderNodeMix")
    mix_z.data_type = 'RGBA'
    mix_z.blend_type = 'MULTIPLY'
    mix_z.inputs["Factor"].default_value = 0.85
    nt.links.new(cr_col.outputs["Color"], mix_z.inputs["A"])
    nt.links.new(mr_z.outputs["Result"], mix_z.inputs["B"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.52
    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.blend_type = 'MULTIPLY'
    mix_ao.inputs["Factor"].default_value = 0.72
    nt.links.new(mix_z.outputs["Result"], mix_ao.inputs["A"])
    nt.links.new(ao.outputs["AO"], mix_ao.inputs["B"])

    mix_crk = nt.nodes.new("ShaderNodeMix")
    mix_crk.data_type = 'RGBA'
    mix_crk.blend_type = 'MULTIPLY'
    mix_crk.inputs["Factor"].default_value = 0.45
    nt.links.new(mix_ao.outputs["Result"], mix_crk.inputs["A"])
    nt.links.new(cr_crk.outputs["Color"], mix_crk.inputs["B"])
    nt.links.new(mix_crk.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = 0.0
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.2
    mr.inputs["From Max"].default_value = 0.8
    mr.inputs["To Min"].default_value = 0.84
    mr.inputs["To Max"].default_value = 0.96
    nt.links.new(mix_n.outputs["Result"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.55
    bump.inputs["Distance"].default_value = 0.032
    nt.links.new(mix_n.outputs["Result"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

def make_metal_mat(name, col_dark, col_mid, col_wear, metallic=0.55, r_min=0.42, r_max=0.68, bump_str=0.18, rust_amt=0.22, ao_fac=0.45):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 2.8
    n1.inputs["Detail"].default_value = 10.0
    n1.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 16.0
    n2.inputs["Detail"].default_value = 7.0
    n2.inputs["Roughness"].default_value = 0.68
    nt.links.new(tc.outputs["Object"], n2.inputs["Vector"])

    mix_n = nt.nodes.new("ShaderNodeMix")
    mix_n.data_type = 'FLOAT'
    mix_n.inputs["Factor"].default_value = 0.35
    nt.links.new(n1.outputs["Fac"], mix_n.inputs["A"])
    nt.links.new(n2.outputs["Fac"], mix_n.inputs["B"])

    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.24
    cr.color_ramp.elements[0].color = (*col_dark, 1.0)
    e1 = cr.color_ramp.elements.new(0.55)
    e1.color = (*col_mid, 1.0)
    cr.color_ramp.elements[2].position = 0.84
    cr.color_ramp.elements[2].color = (*col_wear, 1.0)
    nt.links.new(mix_n.outputs["Result"], cr.inputs["Fac"])

    n_rust = nt.nodes.new("ShaderNodeTexNoise")
    n_rust.inputs["Scale"].default_value = 4.6
    n_rust.inputs["Detail"].default_value = 8.0
    nt.links.new(tc.outputs["Object"], n_rust.inputs["Vector"])
    cr_rust = nt.nodes.new("ShaderNodeValToRGB")
    cr_rust.color_ramp.elements[0].position = 0.58
    cr_rust.color_ramp.elements[0].color = (0, 0, 0, 1)
    cr_rust.color_ramp.elements[1].position = 0.82
    cr_rust.color_ramp.elements[1].color = (rust_amt, rust_amt, rust_amt, 1)
    nt.links.new(n_rust.outputs["Fac"], cr_rust.inputs["Fac"])

    mix_r = nt.nodes.new("ShaderNodeMix")
    mix_r.data_type = 'RGBA'
    nt.links.new(cr_rust.outputs["Color"], mix_r.inputs["Factor"])
    nt.links.new(cr.outputs["Color"], mix_r.inputs["A"])
    mix_r.inputs["B"].default_value = (0.145, 0.090, 0.042, 1.0)

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    cr_pt = nt.nodes.new("ShaderNodeValToRGB")
    cr_pt.color_ramp.elements[0].position = 0.506
    cr_pt.color_ramp.elements[0].color = (0, 0, 0, 1)
    cr_pt.color_ramp.elements[1].position = 0.580
    cr_pt.color_ramp.elements[1].color = (0.42, 0.42, 0.42, 1)
    nt.links.new(geom.outputs["Pointiness"], cr_pt.inputs["Fac"])

    mix_edge = nt.nodes.new("ShaderNodeMix")
    mix_edge.data_type = 'RGBA'
    nt.links.new(cr_pt.outputs["Color"], mix_edge.inputs["Factor"])
    nt.links.new(mix_r.outputs["Result"], mix_edge.inputs["A"])
    mix_edge.inputs["B"].default_value = (*col_wear, 1.0)

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.34
    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.blend_type = 'MULTIPLY'
    mix_ao.inputs["Factor"].default_value = ao_fac
    nt.links.new(mix_edge.outputs["Result"], mix_ao.inputs["A"])
    nt.links.new(ao.outputs["AO"], mix_ao.inputs["B"])
    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = metallic
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.25
    mr.inputs["From Max"].default_value = 0.78
    mr.inputs["To Min"].default_value = r_min
    mr.inputs["To Max"].default_value = r_max
    nt.links.new(mix_n.outputs["Result"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_str
    bump.inputs["Distance"].default_value = 0.015
    nt.links.new(mix_n.outputs["Result"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

def make_hazard_mat():
    mat = bpy.data.materials.new("RadarHazard")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])

    atan2 = nt.nodes.new("ShaderNodeMath")
    atan2.operation = 'ARCTAN2'
    nt.links.new(sep.outputs["Y"], atan2.inputs[0])
    nt.links.new(sep.outputs["X"], atan2.inputs[1])

    mul_a = nt.nodes.new("ShaderNodeMath")
    mul_a.operation = 'MULTIPLY'
    mul_a.inputs[1].default_value = 16.0
    nt.links.new(atan2.outputs["Value"], mul_a.inputs[0])

    mul_z = nt.nodes.new("ShaderNodeMath")
    mul_z.operation = 'MULTIPLY'
    mul_z.inputs[1].default_value = 28.0
    nt.links.new(sep.outputs["Z"], mul_z.inputs[0])

    add_az = nt.nodes.new("ShaderNodeMath")
    add_az.operation = 'ADD'
    nt.links.new(mul_a.outputs["Value"], add_az.inputs[0])
    nt.links.new(mul_z.outputs["Value"], add_az.inputs[1])

    sin_n = nt.nodes.new("ShaderNodeMath")
    sin_n.operation = 'SINE'
    nt.links.new(add_az.outputs["Value"], sin_n.inputs[0])

    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.interpolation = 'CONSTANT'
    cr.color_ramp.elements[0].position = 0.0
    cr.color_ramp.elements[0].color = (0.032, 0.034, 0.028, 1.0)
    cr.color_ramp.elements[1].position = 0.50
    cr.color_ramp.elements[1].color = (0.44, 0.31, 0.078, 1.0)
    nt.links.new(sin_n.outputs["Value"], cr.inputs["Fac"])

    n_g = nt.nodes.new("ShaderNodeTexNoise")
    n_g.inputs["Scale"].default_value = 9.0
    n_g.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], n_g.inputs["Vector"])
    mix_g = nt.nodes.new("ShaderNodeMix")
    mix_g.data_type = 'RGBA'
    mix_g.blend_type = 'MULTIPLY'
    mix_g.inputs["Factor"].default_value = 0.40
    nt.links.new(cr.outputs["Color"], mix_g.inputs["A"])
    nt.links.new(n_g.outputs["Color"], mix_g.inputs["B"])
    nt.links.new(mix_g.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = 0.22
    bsdf.inputs["Roughness"].default_value = 0.64
    return mat

def make_amber_glow_mat():
    mat = bpy.data.materials.new("RadarAmberEmitter")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (0.78, 0.38, 0.10, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.25
    bsdf.inputs["Roughness"].default_value = 0.18
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.42, 0.10, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 1.45
    return mat

mat_concrete   = make_concrete_mat()
mat_dark_steel = make_metal_mat("RadarDarkSteel",  (0.032, 0.035, 0.028), (0.064, 0.068, 0.056), (0.148, 0.152, 0.130), metallic=0.60, r_min=0.44, r_max=0.68, bump_str=0.16, rust_amt=0.22, ao_fac=0.52)
mat_trim_steel = make_metal_mat("RadarTrimSteel",  (0.056, 0.061, 0.050), (0.112, 0.118, 0.098), (0.220, 0.228, 0.196), metallic=0.62, r_min=0.40, r_max=0.64, bump_str=0.14, rust_amt=0.22, ao_fac=0.46)
mat_olive_dish = make_metal_mat("RadarOliveDish",  (0.072, 0.078, 0.060), (0.132, 0.140, 0.112), (0.225, 0.236, 0.198), metallic=0.46, r_min=0.44, r_max=0.68, bump_str=0.16, rust_amt=0.32, ao_fac=0.34)
mat_dish_ribs  = make_metal_mat("RadarDishRibs",   (0.075, 0.082, 0.064), (0.132, 0.140, 0.114), (0.232, 0.242, 0.205), metallic=0.54, r_min=0.38, r_max=0.60, bump_str=0.12, rust_amt=0.24, ao_fac=0.28)
mat_chrome     = make_metal_mat("RadarChrome",     (0.28, 0.29, 0.30),    (0.48, 0.50, 0.52),    (0.68, 0.70, 0.72),   metallic=0.90, r_min=0.20, r_max=0.35, bump_str=0.05, rust_amt=0.04, ao_fac=0.25)
mat_hazard     = make_hazard_mat()
mat_amber_glow = make_amber_glow_mat()

# ==============================================================================
# 7. LINK OBJECTS, NORMALIZE TO EXACT BASELINE HEIGHT (6.9544), GROUND AT Z=0
# ==============================================================================
def link_bm(name, bm, mat, flat=False):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    for p in mesh.polygons:
        p.use_smooth = not flat
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    return obj

obj_concrete   = link_bm("ConcreteBase", bm_concrete, mat_concrete, flat=True)
obj_dark_steel = link_bm("DarkSteel", bm_dark_steel, mat_dark_steel, flat=False)
obj_trim_steel = link_bm("TrimSteel", bm_trim_steel, mat_trim_steel, flat=False)
obj_olive_dish = link_bm("OliveDish", bm_olive_dish, mat_olive_dish, flat=False)
obj_dish_ribs  = link_bm("DishRibs", bm_dish_ribs, mat_dish_ribs, flat=False)
obj_chrome     = link_bm("ChromePistons", bm_chrome, mat_chrome, flat=False)
obj_hazard     = link_bm("HazardBand", bm_hazard, mat_hazard, flat=False)
obj_amber      = link_bm("AmberEmitter", bm_amber_glow, mat_amber_glow, flat=False)

body_parts = [obj_concrete, obj_dark_steel, obj_trim_steel, obj_olive_dish, obj_dish_ribs, obj_chrome, obj_hazard]
bpy.ops.object.select_all(action='DESELECT')
for o in body_parts:
    o.select_set(True)
bpy.context.view_layer.objects.active = obj_dark_steel
bpy.ops.object.join()
baked_obj = bpy.context.active_object
baked_obj.name = "RadarDishBody"

all_objs = [baked_obj, obj_amber]

min_x = min_y = min_z = 1e9
max_x = max_y = max_z = -1e9
for o in all_objs:
    for v in o.data.vertices:
        min_x = min(min_x, v.co.x); max_x = max(max_x, v.co.x)
        min_y = min(min_y, v.co.y); max_y = max(max_y, v.co.y)
        min_z = min(min_z, v.co.z); max_z = max(max_z, v.co.z)

cx = 0.5 * (min_x + max_x)
cy = 0.5 * (min_y + max_y)
raw_h = max_z - min_z
scale_fac = TARGET_HEIGHT / max(raw_h, 1e-5)
for o in all_objs:
    for v in o.data.vertices:
        v.co = Vector(((v.co.x - cx) * scale_fac, (v.co.y - cy) * scale_fac, (v.co.z - min_z) * scale_fac))
    o.data.update()

print(f"Normalized Radar Dish: raw_h={raw_h:.4f}, scale_fac={scale_fac:.5f}, verts={len(baked_obj.data.vertices)}, polys={len(baked_obj.data.polygons)}")

# ==============================================================================
# 8. SMART UV PROJECT + CYCLES PBR BAKING
# ==============================================================================
bpy.ops.object.select_all(action='DESELECT')
baked_obj.select_set(True)
bpy.context.view_layer.objects.active = baked_obj
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.004, area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
bpy.ops.object.mode_set(mode='OBJECT')

obj_amber.hide_render = True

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
    ('AO',     'ao.png',     'Non-Color'),
    ('ROUGH',  'rough.png',  'Non-Color'),
    ('METAL',  'metal.png',  'Non-Color'),
    ('NORMAL', 'normal.png', 'Non-Color'),
]:
    print(f"Baking {ch} ({TEX_SIZE}x{TEX_SIZE}, {BAKE_SAMPLES} samples)...")
    bake_channel(ch, os.path.join(TEX_DIR, fn), cs)

obj_amber.hide_render = False

ao_im = np.array(Image.open(os.path.join(TEX_DIR, "ao.png")).convert("L"))
r_im  = np.array(Image.open(os.path.join(TEX_DIR, "rough.png")).convert("L"))
m_im  = np.array(Image.open(os.path.join(TEX_DIR, "metal.png")).convert("L"))
orm_path = os.path.join(TEX_DIR, "orm.png")
Image.fromarray(np.stack([ao_im, r_im, m_im], axis=-1), mode="RGB").save(orm_path, optimize=True, compress_level=9)

for fn in ("albedo.png", "normal.png"):
    p = os.path.join(TEX_DIR, fn)
    Image.open(p).convert("RGB").save(p, optimize=True, compress_level=9)

baked_mat = bpy.data.materials.new("env_radar_dish_PBR")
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
t_nrm = add_tex(os.path.join(TEX_DIR, "normal.png"), 'Non-Color')

nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])
sep = nt.nodes.new("ShaderNodeSeparateColor")
nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
nt.links.new(sep.outputs["Red"], gltf_out_node.inputs["Occlusion"])
nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

nrm_map = nt.nodes.new("ShaderNodeNormalMap")
nrm_map.inputs["Strength"].default_value = 1.0
nt.links.new(t_nrm.outputs["Color"], nrm_map.inputs["Color"])
nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

baked_obj.data.materials.clear()
baked_obj.data.materials.append(baked_mat)

root_empty = bpy.data.objects.new("env_radar_dish", None)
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
assert magic == 0x46546C67 and ver == 2 and hdr_len == fsize, f"GLB header mismatch: {hdr_len} vs {fsize}"
assert fsize <= 8 * 1024 * 1024, f"GLB exceeds 8 MB limit: {fsize}"
print(f"EXPORTED OK: {OUT_GLB} ({fsize:,} bytes, {fsize/1024/1024:.2f} MiB, header verified)")
