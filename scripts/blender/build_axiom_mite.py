import bpy, bmesh, math, os, sys, struct
import numpy as np
from mathutils import Vector, Matrix, Euler
from PIL import Image

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT_GLB = "/workspace/starsim-all-assets/axiom_mite/work/axiom_mite_v6.glb"
TEX_DIR = "/workspace/starsim-all-assets/axiom_mite/work/tex"
TEX_SIZE = 1024
BAKE_SAMPLES = 12

i = 0
while i < len(argv):
    if argv[i] == "--out" and i + 1 < len(argv):
        OUT_GLB = argv[i + 1]; i += 2
    elif argv[i] == "--tex-dir" and i + 1 < len(argv):
        TEX_DIR = argv[i + 1]; i += 2
    elif argv[i] == "--tex-size" and i + 1 < len(argv):
        TEX_SIZE = int(argv[i + 1]); i += 2
    elif argv[i] == "--samples" and i + 1 < len(argv):
        BAKE_SAMPLES = int(argv[i + 1]); i += 2
    else:
        i += 1

os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(TEX_DIR, exist_ok=True)

TARGET_HEIGHT = 0.4500  # Exact main baseline height

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = BAKE_SAMPLES
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 2

# ==============================================================================
# BMESH HELPERS
# ==============================================================================
def merge_bm(dst, src):
    me = bpy.data.meshes.new("_tmp")
    src.to_mesh(me)
    src.free()
    dst.from_mesh(me)
    bpy.data.meshes.remove(me)

def add_box(bm, size, center=(0,0,0), rot=(0,0,0), bevel_w=0.0, bevel_segs=2, mat_xform=None):
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    bmesh.ops.scale(tmp, vec=size, verts=tmp.verts)
    if bevel_w > 0:
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=bevel_w, segments=bevel_segs, affect='EDGES', clamp_overlap=True)
    M = Matrix.Translation(center) @ Euler(rot, 'XYZ').to_matrix().to_4x4()
    if mat_xform is not None:
        M = mat_xform @ M
    bmesh.ops.transform(tmp, matrix=M, verts=tmp.verts)
    merge_bm(bm, tmp)

def add_cyl(bm, r1, r2, depth, segs=24, center=(0,0,0), rot=(0,0,0), bevel_w=0.0, mat_xform=None):
    tmp = bmesh.new()
    bmesh.ops.create_cone(tmp, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth)
    if bevel_w > 0:
        cap_edges = [e for e in tmp.edges if len(e.link_faces) == 2 and abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-4]
        if cap_edges:
            bmesh.ops.bevel(tmp, geom=cap_edges, offset=bevel_w, segments=2, affect='EDGES', clamp_overlap=True)
    M = Matrix.Translation(center) @ Euler(rot, 'XYZ').to_matrix().to_4x4()
    if mat_xform is not None:
        M = mat_xform @ M
    bmesh.ops.transform(tmp, matrix=M, verts=tmp.verts)
    merge_bm(bm, tmp)

def add_loft(bm, rings, cap_start=True, cap_end=True, mat_xform=None):
    tmp = bmesh.new()
    n_rings = len(rings)
    n_pts = len(rings[0])
    v_rings = [[tmp.verts.new(Vector(p)) for p in ring] for ring in rings]
    for ri in range(n_rings - 1):
        r0, r1 = v_rings[ri], v_rings[ri + 1]
        for pi in range(n_pts):
            pj = (pi + 1) % n_pts
            try: tmp.faces.new((r0[pi], r0[pj], r1[pj], r1[pi]))
            except ValueError: pass
    if cap_start:
        try: tmp.faces.new(list(reversed(v_rings[0])))
        except ValueError: pass
    if cap_end:
        try: tmp.faces.new(v_rings[-1])
        except ValueError: pass
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    if mat_xform is not None:
        bmesh.ops.transform(tmp, matrix=mat_xform, verts=tmp.verts)
    merge_bm(bm, tmp)

def add_tube_along_path(bm, pts, widths, heights, mat_xform=None):
    rings = []
    n = len(pts)
    for idx in range(n):
        p = Vector(pts[idx])
        if idx == 0:
            t = (Vector(pts[1]) - p).normalized()
        elif idx == n - 1:
            t = (p - Vector(pts[idx - 1])).normalized()
        else:
            t1 = (p - Vector(pts[idx - 1])).normalized()
            t2 = (Vector(pts[idx + 1]) - p).normalized()
            t = (t1 + t2).normalized()
            if t.length < 1e-4: t = t1
        up = Vector((0, 0, 1))
        if abs(t.dot(up)) > 0.92: up = Vector((1, 0, 0))
        side = t.cross(up).normalized()
        nrm = side.cross(t).normalized()
        w = widths[idx] * 0.5
        h = heights[idx] * 0.5
        c = min(w, h) * 0.28
        prof = [
            (-w + c, -h), (w - c, -h), (w, -h + c), (w, h - c),
            (w - c, h), (-w + c, h), (-w, h - c), (-w, -h + c)
        ]
        rings.append([tuple(p + side * u + nrm * v) for (u, v) in prof])
    add_loft(bm, rings, cap_start=True, cap_end=True, mat_xform=mat_xform)

def add_extruded_poly_y(bm, pts_xz, y_center, thickness, bevel_w=0.004, mat_xform=None):
    tmp = bmesh.new()
    y0 = y_center - thickness * 0.5
    y1 = y_center + thickness * 0.5
    v0 = [tmp.verts.new((x, y0, z)) for (x, z) in pts_xz]
    v1 = [tmp.verts.new((x, y1, z)) for (x, z) in pts_xz]
    n = len(pts_xz)
    tmp.faces.new(list(reversed(v0)))
    tmp.faces.new(v1)
    for i in range(n):
        j = (i + 1) % n
        tmp.faces.new((v0[i], v0[j], v1[j], v1[i]))
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    if bevel_w > 0:
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=bevel_w, segments=2, affect='EDGES', clamp_overlap=True)
    if mat_xform is not None:
        bmesh.ops.transform(tmp, matrix=mat_xform, verts=tmp.verts)
    merge_bm(bm, tmp)

bm_armor      = bmesh.new()
bm_armor_dark = bmesh.new()
bm_gunmetal   = bmesh.new()
bm_gold       = bmesh.new()
bm_blade      = bmesh.new()
bm_cyan_core  = bmesh.new()
bm_crystal    = bmesh.new()
bm_crystal_ed = bmesh.new()

# ==============================================================================
# 1. SLEEKER TAPERED SCARAB CARAPACE & CRISP PANEL SEAMS
# ==============================================================================
def carapace_ring(x, hw, z_bot, z_mid, z_top, crown_w, chine_z, flat_top=0.0):
    z_c = z_top - flat_top
    return [
        (x,  0.0,            z_bot),
        (x,  hw * 0.56,      z_bot + 0.015),
        (x,  hw * 0.90,      z_mid - 0.040),
        (x,  hw,             z_mid),
        (x,  hw * 0.95,      chine_z),
        (x,  hw * 0.72,      (chine_z + z_c) * 0.52),
        (x,  crown_w,        z_c),
        (x,  crown_w * 0.44, z_top),
        (x,  0.0,            z_top + 0.006),
        (x, -crown_w * 0.44, z_top),
        (x, -crown_w,        z_c),
        (x, -hw * 0.72,      (chine_z + z_c) * 0.52),
        (x, -hw * 0.95,      chine_z),
        (x, -hw,             z_mid),
        (x, -hw * 0.90,      z_mid - 0.040),
        (x, -hw * 0.56,      z_bot + 0.015),
    ]

# Sleek, athletic scarab carapace (tucked tighter over legs, smooth tapered rear!)
stations = [
    # x,     hw,    z_bot, z_mid, z_top, crown_w, chine_z, flat_top
    (-0.378, 0.102, 0.304, 0.348, 0.434, 0.072,   0.402,   0.008),
    (-0.325, 0.144, 0.264, 0.334, 0.462, 0.100,   0.418,   0.010),
    (-0.245, 0.168, 0.232, 0.320, 0.466, 0.114,   0.414,   0.012),
    (-0.150, 0.176, 0.218, 0.310, 0.468, 0.118,   0.412,   0.014),
    (-0.045, 0.176, 0.218, 0.300, 0.462, 0.118,   0.402,   0.016),
    ( 0.060, 0.160, 0.222, 0.286, 0.438, 0.104,   0.376,   0.015),
    ( 0.148, 0.136, 0.230, 0.272, 0.396, 0.084,   0.336,   0.013),
    ( 0.205, 0.118, 0.258, 0.280, 0.340, 0.064,   0.298,   0.010),
    ( 0.246, 0.090, 0.266, 0.280, 0.296, 0.044,   0.280,   0.006),
    ( 0.266, 0.056, 0.268, 0.276, 0.280, 0.026,   0.274,   0.004),
]
add_loft(bm_armor, [carapace_ring(*s) for s in stations], cap_start=True, cap_end=True)

# Raised dorsal center hood plate
hood_st = [
    ( 0.070, 0.076, 0.430, 0.448),
    ( 0.132, 0.070, 0.392, 0.414),
    ( 0.188, 0.056, 0.346, 0.366),
    ( 0.232, 0.042, 0.298, 0.314),
    ( 0.264, 0.026, 0.272, 0.284),
]
add_loft(bm_armor, [[(x,-hw,zb),(x,hw,zb),(x,hw*0.70,zt),(x,0,zt+0.007),(x,-hw*0.70,zt)] for (x,hw,zb,zt) in hood_st])

# Swept dorsal side-cheek armor plates
for sy in (-1.0, 1.0):
    cheek_st = [
        (-0.318, 0.088, 0.142, 0.415, 0.450),
        (-0.215, 0.114, 0.168, 0.428, 0.464),
        (-0.060, 0.118, 0.176, 0.424, 0.464),
        ( 0.062, 0.104, 0.164, 0.394, 0.436),
        ( 0.150, 0.078, 0.140, 0.348, 0.388),
        ( 0.216, 0.050, 0.108, 0.298, 0.328),
    ]
    cheek_rings = []
    for (x, yi, yo, zb, zt) in cheek_st:
        ring = [(x, sy*yi, zb), (x, sy*yo, zb - 0.032), (x, sy*(yo+0.008), zb - 0.014), (x, sy*(yo-0.010), zt - 0.020), (x, sy*yi, zt)]
        if sy < 0: ring = list(reversed(ring))
        cheek_rings.append(ring)
    add_loft(bm_armor, cheek_rings, cap_start=True, cap_end=True)

add_box(bm_armor_dark, (0.34, 0.17, 0.052), center=(-0.10, 0.0, 0.236), bevel_w=0.014)

# Crisp recessed dark panel seam lines
for sy in (-1.0, 1.0):
    add_tube_along_path(bm_armor_dark,
        [(0.070, sy*0.076, 0.436), (0.140, sy*0.068, 0.394), (0.205, sy*0.050, 0.336), (0.254, sy*0.030, 0.284)],
        [0.0075]*4, [0.0075]*4)
    add_tube_along_path(bm_armor_dark,
        [(-0.215, sy*0.130, 0.452), (-0.230, sy*0.194, 0.398), (-0.222, sy*0.198, 0.304)],
        [0.0065]*3, [0.0065]*3)
    add_tube_along_path(bm_armor_dark,
        [(-0.085, sy*0.146, 0.466), (-0.095, sy*0.218, 0.402), (-0.085, sy*0.222, 0.294)],
        [0.0065]*3, [0.0065]*3)
    add_tube_along_path(bm_armor_dark,
        [(0.052, sy*0.128, 0.438), (0.045, sy*0.206, 0.376), (0.055, sy*0.212, 0.276)],
        [0.0065]*3, [0.0065]*3)
    add_tube_along_path(bm_armor_dark,
        [(0.150, sy*0.095, 0.386), (0.146, sy*0.178, 0.326)],
        [0.006]*2, [0.006]*2)

# ==============================================================================
# 2. STEPPED GOLD TRIM LINES & SLEEK DORSAL GOLD FINS
# ==============================================================================
for sy in (-1.0, 1.0):
    gold_main = [
        ( 0.168, sy * 0.136, 0.264),
        ( 0.110, sy * 0.158, 0.302),
        ( 0.048, sy * 0.172, 0.322),
        (-0.012, sy * 0.180, 0.338),
        (-0.062, sy * 0.180, 0.392),
        (-0.142, sy * 0.176, 0.414),
        (-0.245, sy * 0.168, 0.414),
        (-0.325, sy * 0.144, 0.416),
        (-0.368, sy * 0.108, 0.380),
    ]
    add_tube_along_path(bm_gold, gold_main, [0.011]*len(gold_main), [0.012]*len(gold_main))

    gold_low = [
        ( 0.050, sy * 0.170, 0.252),
        (-0.030, sy * 0.178, 0.244),
        (-0.130, sy * 0.176, 0.260),
        (-0.245, sy * 0.166, 0.302),
        (-0.325, sy * 0.140, 0.348),
        (-0.366, sy * 0.106, 0.376),
    ]
    add_tube_along_path(bm_gold, gold_low, [0.0085]*len(gold_low), [0.0085]*len(gold_low))

    # Sleeker, sharper brushed-gold dorsal fins (matching exact concept L-rail silhouette!)
    fin_poly = [
        (-0.095, 0.448),
        (-0.142, 0.444),
        (-0.158, 0.502),
        (-0.242, 0.556),
        (-0.268, 0.556),
        (-0.268, 0.522),
        (-0.196, 0.478),
        (-0.196, 0.438),
        (-0.142, 0.444),
    ]
    # Clean sleek swept L-handle gold fin shifted slightly back
    fin_poly = [
        (-0.124, 0.455),
        (-0.178, 0.450),
        (-0.198, 0.494),
        (-0.286, 0.536),
        (-0.292, 0.560),
        (-0.208, 0.560),
        (-0.136, 0.512),
        (-0.124, 0.478),
    ]
    add_extruded_poly_y(bm_gold, fin_poly, sy * 0.090, 0.026, bevel_w=0.004)
    fin_in = [
        (-0.128, 0.455),
        (-0.172, 0.452),
        (-0.230, 0.496),
        (-0.230, 0.514),
        (-0.182, 0.534),
        (-0.132, 0.498),
    ]
    add_extruded_poly_y(bm_armor_dark, fin_in, sy * 0.077, 0.012, bevel_w=0.002)

add_box(bm_gold, (0.044, 0.038, 0.015), center=(0.088, 0.0, 0.446), rot=(0, 0.24, 0), bevel_w=0.003)
add_box(bm_gold, (0.048, 0.155, 0.015), center=(-0.192, 0.0, 0.464), rot=(0, -0.05, 0), bevel_w=0.003)

# ==============================================================================
# 3. DORSAL CRYSTAL WELL & FACETED ICY-CYAN OCTAHEDRON
# ==============================================================================
M_well = Matrix.Translation((-0.018, 0.0, 0.448)) @ Matrix.Rotation(math.radians(8.0), 4, 'Y')

add_cyl(bm_gunmetal, 0.124, 0.118, 0.046, segs=32, center=(0, 0, -0.008), bevel_w=0.005, mat_xform=M_well)
add_cyl(bm_armor_dark, 0.102, 0.098, 0.050, segs=32, center=(0, 0, -0.004), bevel_w=0.003, mat_xform=M_well)
add_cyl(bm_gunmetal, 0.082, 0.078, 0.030, segs=24, center=(0, 0, 0.001), bevel_w=0.002, mat_xform=M_well)
add_cyl(bm_cyan_core, 0.066, 0.066, 0.010, segs=24, center=(0, 0, 0.004), mat_xform=M_well)
for k in range(8):
    a = k * math.pi / 4.0 + math.pi / 8.0
    add_box(bm_gunmetal, (0.023, 0.014, 0.021), center=(0.106*math.cos(a), 0.106*math.sin(a), 0.010),
            rot=(0, 0, a), bevel_w=0.002, mat_xform=M_well)

def build_octahedron(bm, r_xy, h_top, h_bot, mat_xform):
    tmp = bmesh.new()
    v_top = tmp.verts.new((0, 0, h_top))
    v_bot = tmp.verts.new((0, 0, -h_bot))
    eq = [
        tmp.verts.new(( r_xy,  0.0,  0.0)),
        tmp.verts.new(( 0.0,  r_xy,  0.0)),
        tmp.verts.new((-r_xy,  0.0,  0.0)),
        tmp.verts.new(( 0.0, -r_xy,  0.0)),
    ]
    for k in range(4):
        kn = (k + 1) % 4
        tmp.faces.new((eq[k], eq[kn], v_top))
        tmp.faces.new((eq[kn], eq[k], v_bot))
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    bmesh.ops.transform(tmp, matrix=mat_xform, verts=tmp.verts)
    merge_bm(bm, tmp)

M_crys = M_well @ Matrix.Translation((0, 0, 0.046)) @ Matrix.Rotation(math.radians(42.0), 4, 'Z')
build_octahedron(bm_crystal, r_xy=0.064, h_top=0.086, h_bot=0.056, mat_xform=M_crys)

eq_pts = [Vector((0.065,0,0)), Vector((0,0.065,0)), Vector((-0.065,0,0)), Vector((0,-0.065,0))]
top_p = Vector((0, 0, 0.087))
bot_p = Vector((0, 0, -0.057))
for k in range(4):
    kn = (k + 1) % 4
    add_tube_along_path(bm_crystal_ed, [eq_pts[k], top_p], [0.0034, 0.0020], [0.0034, 0.0020], mat_xform=M_crys)
    add_tube_along_path(bm_crystal_ed, [eq_pts[k], eq_pts[kn]], [0.0034, 0.0034], [0.0034, 0.0034], mat_xform=M_crys)
    add_tube_along_path(bm_crystal_ed, [eq_pts[k], bot_p], [0.0028, 0.0016], [0.0028, 0.0016], mat_xform=M_crys)

# ==============================================================================
# 4. RAZOR-SHARP GULL-WING V-CHEVRON CYAN VISOR & CHIN PLATE
# ==============================================================================
add_box(bm_armor_dark, (0.068, 0.188, 0.084), center=(0.194, 0.0, 0.232), rot=(0, 0.16, 0), bevel_w=0.012)

chin_rings = [
    [(0.176, -0.082, 0.196), (0.176, 0.082, 0.196), (0.176, 0.098, 0.226), (0.176, -0.098, 0.226)],
    [(0.224, -0.062, 0.196), (0.224, 0.062, 0.196), (0.234, 0.076, 0.222), (0.234, -0.076, 0.222)],
    [(0.254, -0.030, 0.198), (0.254, 0.030, 0.198), (0.260, 0.040, 0.212), (0.260, -0.040, 0.212)],
]
add_loft(bm_armor, chin_rings, cap_start=True, cap_end=True)

visor_pts = [
    (0.222, -0.110, 0.256),
    (0.254, -0.074, 0.246),
    (0.272, -0.028, 0.234),
    (0.280,  0.000, 0.196),
    (0.272,  0.028, 0.234),
    (0.254,  0.074, 0.246),
    (0.222,  0.110, 0.256),
]
add_tube_along_path(bm_cyan_core, visor_pts,
                    [0.0065, 0.009, 0.010, 0.011, 0.010, 0.009, 0.0065],
                    [0.007, 0.0095, 0.0105, 0.0115, 0.0105, 0.0095, 0.007])

visor_bezel = [(x - 0.010, y, z + 0.007) for (x, y, z) in visor_pts]
add_tube_along_path(bm_armor_dark, visor_bezel, [0.015]*len(visor_bezel), [0.015]*len(visor_bezel))

# ==============================================================================
# 5. TWIN FORWARD SPLIT-BLADE RAZOR PINCERS (CLOSER, SLEEKER, 16-DEG PITCH!)
# ==============================================================================
for sy in (-1.0, 1.0):
    M_arm = (Matrix.Translation((0.158, sy * 0.142, 0.226))
             @ Matrix.Rotation(math.radians(sy * 1.0), 4, 'Z')
             @ Matrix.Rotation(math.radians(14.5), 4, 'Y'))

    add_box(bm_armor_dark, (0.175, 0.070, 0.070), center=(0.012, 0.0, -0.015), bevel_w=0.008, mat_xform=M_arm)

    sh_poly = [
        (-0.092,  0.002),
        ( 0.086,  0.000),
        ( 0.098,  0.025),
        ( 0.034,  0.054),
        (-0.078,  0.058),
        (-0.100,  0.030),
    ]
    add_extruded_poly_y(bm_gold, sh_poly, 0.0, 0.076, bevel_w=0.006, mat_xform=M_arm)

    add_cyl(bm_gunmetal, 0.030, 0.030, 0.082, segs=20, center=(0.082, 0.0, -0.015),
            rot=(math.pi/2, 0, 0), bevel_w=0.003, mat_xform=M_arm)
    add_cyl(bm_armor_dark, 0.017, 0.017, 0.088, segs=16, center=(0.082, 0.0, -0.015),
            rot=(math.pi/2, 0, 0), mat_xform=M_arm)

    up_spine_rings = [
        [(0.088, -0.026,  0.006), (0.088, 0.026,  0.006), (0.088, 0.020, 0.050), (0.088, -0.020, 0.050)],
        [(0.170, -0.020,  0.007), (0.170, 0.020,  0.007), (0.170, 0.015, 0.044), (0.170, -0.015, 0.044)],
        [(0.232, -0.012,  0.008), (0.232, 0.012,  0.008), (0.232, 0.008, 0.028), (0.232, -0.008, 0.028)],
        [(0.274, -0.003,  0.009), (0.274, 0.003,  0.009), (0.274, 0.002, 0.013), (0.274, -0.002, 0.013)],
    ]
    add_loft(bm_armor, up_spine_rings, cap_start=True, cap_end=True, mat_xform=M_arm)

    up_edge_rings = [
        [(0.104, -0.015, 0.044), (0.104, 0.015, 0.044), (0.104, 0.004, 0.064), (0.104, -0.004, 0.064)],
        [(0.192, -0.011, 0.037), (0.192, 0.011, 0.037), (0.192, 0.003, 0.054), (0.192, -0.003, 0.054)],
        [(0.246, -0.006, 0.022), (0.246, 0.006, 0.022), (0.246, 0.002, 0.032), (0.246, -0.002, 0.032)],
        [(0.288, -0.001, 0.009), (0.288, 0.001, 0.009), (0.288, 0.001, 0.012), (0.288, -0.001, 0.012)],
    ]
    add_loft(bm_blade, up_edge_rings, cap_start=True, cap_end=True, mat_xform=M_arm)

    lo_spine_rings = [
        [(0.086, -0.024, -0.060), (0.086, 0.024, -0.060), (0.086, 0.019, -0.024), (0.086, -0.019, -0.024)],
        [(0.166, -0.018, -0.054), (0.166, 0.018, -0.054), (0.166, 0.013, -0.022), (0.166, -0.013, -0.022)],
        [(0.224, -0.010, -0.038), (0.224, 0.010, -0.038), (0.224, 0.007, -0.018), (0.224, -0.007, -0.018)],
        [(0.264, -0.002, -0.024), (0.264, 0.002, -0.024), (0.264, 0.002, -0.016), (0.264, -0.002, -0.016)],
    ]
    add_loft(bm_armor, lo_spine_rings, cap_start=True, cap_end=True, mat_xform=M_arm)

    lo_edge_rings = [
        [(0.118, -0.011, -0.057), (0.118, 0.011, -0.057), (0.118, 0.003, -0.068), (0.118, -0.003, -0.068)],
        [(0.200, -0.008, -0.048), (0.200, 0.008, -0.048), (0.200, 0.002, -0.058), (0.200, -0.002, -0.058)],
        [(0.274, -0.001, -0.022), (0.274, 0.001, -0.022), (0.274, 0.001, -0.025), (0.274, -0.001, -0.025)],
    ]
    add_loft(bm_blade, lo_edge_rings, cap_start=True, cap_end=True, mat_xform=M_arm)

    for c_side in (-1.0, 1.0):
        slit_pts = [
            (0.106, c_side * 0.020,  0.002),
            (0.180, c_side * 0.016,  0.004),
            (0.232, c_side * 0.009,  0.006),
            (0.268, c_side * 0.003,  0.008),
        ]
        add_tube_along_path(bm_cyan_core, slit_pts, [0.007, 0.0065, 0.0055, 0.0035], [0.007, 0.0065, 0.0055, 0.0035], mat_xform=M_arm)

# ==============================================================================
# 6. ARTICULATED INSECTOID UNDER-LEGS (TUCKED HIGHER & TIGHTER UNDER HULL!)
# ==============================================================================
for sy in (-1.0, 1.0):
    # --- FRONT-MID LEG (dead-on concept talon) ---
    add_cyl(bm_gunmetal, 0.028, 0.028, 0.034, segs=16, center=(0.032, sy*0.150, 0.208), rot=(math.pi/2, 0, 0))
    fem1 = [
        (0.032, sy*0.150, 0.208),
        (0.036, sy*0.196, 0.196),
        (0.040, sy*0.214, 0.174),
    ]
    add_tube_along_path(bm_armor_dark, fem1, [0.040, 0.038, 0.034], [0.040, 0.038, 0.034])
    for t in (0.35, 0.65):
        p = Vector(fem1[0]).lerp(Vector(fem1[2]), t)
        add_cyl(bm_gunmetal, 0.023, 0.023, 0.013, segs=16, center=tuple(p), rot=(math.pi/2, 0, sy*0.25))
    add_cyl(bm_gunmetal, 0.024, 0.024, 0.034, segs=16, center=(0.040, sy*0.216, 0.170), rot=(0, math.pi/2, 0))
    tib1 = [
        (0.040, sy*0.216, 0.172),
        (0.050, sy*0.208, 0.136),
        (0.060, sy*0.196, 0.098),
        (0.068, sy*0.184, 0.068),
    ]
    add_tube_along_path(bm_armor, tib1, [0.042, 0.036, 0.024, 0.009], [0.036, 0.030, 0.018, 0.008])

    # --- REAR-MID LEG (raised onto concept diagonal rear talon) ---
    add_cyl(bm_gunmetal, 0.028, 0.028, 0.034, segs=16, center=(-0.105, sy*0.160, 0.238), rot=(math.pi/2, 0, 0))
    fem2 = [
        (-0.105, sy*0.160, 0.238),
        (-0.146, sy*0.204, 0.228),
        (-0.182, sy*0.228, 0.206),
    ]
    add_tube_along_path(bm_armor_dark, fem2, [0.044, 0.040, 0.036], [0.042, 0.038, 0.034])
    add_cyl(bm_gunmetal, 0.024, 0.024, 0.034, segs=16, center=(-0.182, sy*0.228, 0.204), rot=(0, math.pi/2, 0))
    tib2 = [
        (-0.182, sy*0.228, 0.206),
        (-0.220, sy*0.242, 0.170),
        (-0.256, sy*0.248, 0.132),
        (-0.288, sy*0.246, 0.098),
    ]
    add_tube_along_path(bm_armor, tib2, [0.048, 0.042, 0.028, 0.010], [0.042, 0.036, 0.022, 0.008])

# ==============================================================================
# 7. REAR THRUSTER / ENGINE POD (LOWERED TO DEAD-CENTER CONCEPT POSITION!)
# ==============================================================================
M_thr = Matrix.Translation((-0.436, 0.0, 0.218)) @ Matrix.Rotation(math.radians(-92.0), 4, 'Y')

add_cyl(bm_gunmetal, 0.104, 0.104, 0.070, segs=24, center=(0, 0, 0.030), bevel_w=0.005, mat_xform=M_thr)
for k in range(14):
    a = 2.0 * math.pi * k / 14.0
    add_box(bm_armor_dark, (0.020, 0.012, 0.064), center=(0.104*math.cos(a), 0.104*math.sin(a), 0.030),
            rot=(0, 0, a), bevel_w=0.002, mat_xform=M_thr)

add_cyl(bm_armor, 0.112, 0.072, 0.154, segs=8, center=(0, 0, 0.132), bevel_w=0.006, mat_xform=M_thr)
for k in range(8):
    a = 2.0 * math.pi * k / 8.0
    add_box(bm_armor_dark, (0.015, 0.015, 0.124), center=(0.094*math.cos(a), 0.094*math.sin(a), 0.122),
            rot=(0, -0.26, a), bevel_w=0.002, mat_xform=M_thr)

add_cyl(bm_gunmetal, 0.062, 0.042, 0.052, segs=16, center=(0, 0, 0.212), bevel_w=0.004, mat_xform=M_thr)
add_cyl(bm_armor_dark, 0.036, 0.032, 0.016, segs=16, center=(0, 0, 0.236), mat_xform=M_thr)

for sy in (-1.0, 1.0):
    add_box(bm_cyan_core, (0.011, 0.013, 0.046), center=(-0.038, sy*0.088, 0.128),
            rot=(0, 0, 0), mat_xform=M_thr)

# ==============================================================================
# 8. PROCEDURAL CYCLES PBR MATERIALS
# ==============================================================================
def make_axiom_mat(name, col_dark, col_mid, col_edge, metallic=0.32, r_min=0.44, r_max=0.58, bump_str=0.06, ao_fac=0.62):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 22.0
    n1.inputs["Detail"].default_value = 8.0
    n1.inputs["Roughness"].default_value = 0.62
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 75.0
    n2.inputs["Detail"].default_value = 6.0
    n2.inputs["Roughness"].default_value = 0.68
    nt.links.new(tc.outputs["Object"], n2.inputs["Vector"])

    mix_n = nt.nodes.new("ShaderNodeMix")
    mix_n.data_type = 'FLOAT'
    mix_n.inputs["Factor"].default_value = 0.35
    nt.links.new(n1.outputs["Fac"], mix_n.inputs["A"])
    nt.links.new(n2.outputs["Fac"], mix_n.inputs["B"])

    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.25
    cr.color_ramp.elements[0].color = (*col_dark, 1.0)
    e1 = cr.color_ramp.elements.new(0.55)
    e1.color = (*col_mid, 1.0)
    cr.color_ramp.elements[2].position = 0.85
    cr.color_ramp.elements[2].color = (*col_edge, 1.0)
    nt.links.new(mix_n.outputs["Result"], cr.inputs["Fac"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    cr_pt = nt.nodes.new("ShaderNodeValToRGB")
    cr_pt.color_ramp.elements[0].position = 0.506
    cr_pt.color_ramp.elements[0].color = (0, 0, 0, 1)
    cr_pt.color_ramp.elements[1].position = 0.568
    cr_pt.color_ramp.elements[1].color = (0.60, 0.60, 0.60, 1)
    nt.links.new(geom.outputs["Pointiness"], cr_pt.inputs["Fac"])

    mix_edge = nt.nodes.new("ShaderNodeMix")
    mix_edge.data_type = 'RGBA'
    nt.links.new(cr_pt.outputs["Color"], mix_edge.inputs["Factor"])
    nt.links.new(cr.outputs["Color"], mix_edge.inputs["A"])
    mix_edge.inputs["B"].default_value = (*col_edge, 1.0)

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.085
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
    bump.inputs["Distance"].default_value = 0.004
    nt.links.new(mix_n.outputs["Result"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

def make_emissive_mat(name, base_col, em_col, em_str=2.0, metallic=0.08, rough=0.14):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Emission Color"].default_value = (*em_col, 1.0)
    bsdf.inputs["Emission Strength"].default_value = em_str
    return mat

def make_crystal_proc_mat():
    mat = bpy.data.materials.new("AxiomCrystalProc")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = 'F1'
    vor.inputs["Scale"].default_value = 34.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])

    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 48.0
    n1.inputs["Detail"].default_value = 8.0
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    mix_f = nt.nodes.new("ShaderNodeMix")
    mix_f.data_type = 'FLOAT'
    mix_f.inputs["Factor"].default_value = 0.45
    nt.links.new(vor.outputs["Distance"], mix_f.inputs["A"])
    nt.links.new(n1.outputs["Fac"], mix_f.inputs["B"])

    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.16
    cr.color_ramp.elements[0].color = (0.015, 0.22, 0.54, 1.0)
    e1 = cr.color_ramp.elements.new(0.55)
    e1.color = (0.07, 0.50, 0.86, 1.0)
    cr.color_ramp.elements[2].position = 0.86
    cr.color_ramp.elements[2].color = (0.36, 0.84, 1.0, 1.0)
    nt.links.new(mix_f.outputs["Result"], cr.inputs["Fac"])
    nt.links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = 0.08
    bsdf.inputs["Roughness"].default_value = 0.16
    return mat

mat_armor      = make_axiom_mat("AxiomArmor",      (0.007, 0.009, 0.012), (0.013, 0.016, 0.020), (0.048, 0.056, 0.068), metallic=0.32, r_min=0.44, r_max=0.58, bump_str=0.06, ao_fac=0.64)
mat_armor_dark = make_axiom_mat("AxiomArmorDark",  (0.004, 0.005, 0.007), (0.008, 0.010, 0.013), (0.026, 0.032, 0.040), metallic=0.42, r_min=0.44, r_max=0.58, bump_str=0.07, ao_fac=0.68)
mat_gunmetal   = make_axiom_mat("AxiomGunmetal",   (0.012, 0.015, 0.019), (0.026, 0.031, 0.039), (0.075, 0.084, 0.098), metallic=0.72, r_min=0.32, r_max=0.46, bump_str=0.06, ao_fac=0.54)
mat_gold       = make_axiom_mat("AxiomGold",       (0.240, 0.165, 0.058), (0.430, 0.310, 0.118), (0.620, 0.475, 0.210), metallic=0.82, r_min=0.30, r_max=0.40, bump_str=0.04, ao_fac=0.36)
mat_blade      = make_axiom_mat("AxiomBlade",      (0.140, 0.160, 0.188), (0.280, 0.315, 0.365), (0.520, 0.570, 0.640), metallic=0.88, r_min=0.20, r_max=0.30, bump_str=0.03, ao_fac=0.28)

mat_cyan_core  = make_emissive_mat("AxiomCyanOptic",   (0.06, 0.82, 1.0), (0.06, 0.82, 1.0), em_str=2.0, metallic=0.05, rough=0.10)
mat_crystal_p  = make_crystal_proc_mat()
mat_crystal_ed = make_emissive_mat("AxiomCrystalEdge", (0.56, 0.94, 1.0), (0.46, 0.90, 1.0), em_str=1.40, metallic=0.05, rough=0.08)

# ==============================================================================
# 9. LINK, NORMALIZE TO EXACT BASELINE HEIGHT (0.4500), CENTER X/Y, GROUND Z=0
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

obj_armor      = link_bm("Armor",      bm_armor,      mat_armor,      flat=True)
obj_armor_dark = link_bm("ArmorDark",  bm_armor_dark, mat_armor_dark, flat=False)
obj_gunmetal   = link_bm("Gunmetal",   bm_gunmetal,   mat_gunmetal,   flat=False)
obj_gold       = link_bm("Gold",       bm_gold,       mat_gold,       flat=True)
obj_blade      = link_bm("Blade",      bm_blade,      mat_blade,      flat=True)
obj_cyan       = link_bm("CyanOptics", bm_cyan_core,  mat_cyan_core,  flat=False)
obj_crystal    = link_bm("Crystal",    bm_crystal,    mat_crystal_p,  flat=True)
obj_crys_ed    = link_bm("CrystalEd",  bm_crystal_ed, mat_crystal_ed, flat=False)

body_parts = [obj_armor, obj_armor_dark, obj_gunmetal, obj_gold, obj_blade]
bpy.ops.object.select_all(action='DESELECT')
for o in body_parts:
    o.select_set(True)
bpy.context.view_layer.objects.active = obj_armor
bpy.ops.object.join()
baked_obj = bpy.context.active_object
baked_obj.name = "AxiomMiteBody"

emissive_objs = [obj_cyan, obj_crystal, obj_crys_ed]
all_objs = [baked_obj] + emissive_objs

# Apply subtle 5.5-deg forward-hover pitch (like concept art!) BEFORE normalizing to Z=0 & exact height 0.4500!
M_hover = Matrix.Identity(4)
for o in all_objs:
    for v in o.data.vertices:
        v.co = M_hover @ v.co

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

print(f"Normalized Axiom Mite v15: raw_size=({max_x-min_x:.4f}, {max_y-min_y:.4f}, {raw_h:.4f}), scale={scale_fac:.5f}")

# ==============================================================================
# 10. SMART UV PROJECT + CYCLES PBR BAKING
# ==============================================================================
def smart_uv(obj):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.004, area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode='OBJECT')

smart_uv(baked_obj)
smart_uv(obj_crystal)

def bake_channel_for(target_obj, channel_name, out_path, tex_sz, colorspace='sRGB'):
    img = bpy.data.images.new(f"bake_{target_obj.name}_{channel_name}", width=tex_sz, height=tex_sz, alpha=False)
    img.colorspace_settings.name = colorspace
    img.filepath_raw = out_path
    img.file_format = 'PNG'
    orig_links, temp_nodes = [], []
    used_mats = [slot.material for slot in target_obj.material_slots if slot.material]

    for mat in used_mats:
        nt = mat.node_tree
        out_node = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
        bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
        img_node = nt.nodes.new("ShaderNodeTexImage")
        img_node.image = img
        for n in nt.nodes: n.select = False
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
            if inp.is_linked: nt.links.new(inp.links[0].from_socket, em.inputs["Color"])
            else: em.inputs["Color"].default_value = inp.default_value
        elif channel_name == 'ROUGH':
            inp = bsdf.inputs["Roughness"]
            if inp.is_linked: nt.links.new(inp.links[0].from_socket, em.inputs["Color"])
            else: v = inp.default_value; em.inputs["Color"].default_value = (v, v, v, 1.0)
        elif channel_name == 'METAL':
            inp = bsdf.inputs["Metallic"]
            if inp.is_linked: nt.links.new(inp.links[0].from_socket, em.inputs["Color"])
            else: v = inp.default_value; em.inputs["Color"].default_value = (v, v, v, 1.0)
        nt.links.new(em.outputs["Emission"], out_node.inputs["Surface"])

    bpy.ops.object.select_all(action='DESELECT')
    target_obj.select_set(True)
    bpy.context.view_layer.objects.active = target_obj
    scene.render.bake.margin = 8
    scene.render.bake.use_clear = True

    if channel_name == 'NORMAL':
        bpy.ops.object.bake(type='NORMAL', normal_space='TANGENT')
    elif channel_name == 'AO':
        bpy.ops.object.bake(type='AO')
    else:
        bpy.ops.object.bake(type='EMIT')

    img.save()
    for nt, n in temp_nodes: nt.nodes.remove(n)
    for nt, from_s, to_s in orig_links: nt.links.new(from_s, to_s)
    bpy.data.images.remove(img)

for eo in emissive_objs: eo.hide_render = True
for ch, fn, cs in [
    ('ALBEDO', 'albedo.png', 'sRGB'),
    ('AO',     'ao.png',     'Non-Color'),
    ('ROUGH',  'rough.png',  'Non-Color'),
    ('METAL',  'metal.png',  'Non-Color'),
    ('NORMAL', 'normal.png', 'Non-Color'),
]:
    bake_channel_for(baked_obj, ch, os.path.join(TEX_DIR, fn), TEX_SIZE, cs)

baked_obj.hide_render = True
obj_crystal.hide_render = False
bake_channel_for(obj_crystal, 'ALBEDO', os.path.join(TEX_DIR, 'crystal_albedo.png'), 512, 'sRGB')
baked_obj.hide_render = False
for eo in emissive_objs: eo.hide_render = False

ao_im = np.array(Image.open(os.path.join(TEX_DIR, "ao.png")).convert("L"))
r_im  = np.array(Image.open(os.path.join(TEX_DIR, "rough.png")).convert("L"))
m_im  = np.array(Image.open(os.path.join(TEX_DIR, "metal.png")).convert("L"))
orm_path = os.path.join(TEX_DIR, "orm.png")
Image.fromarray(np.stack([ao_im, r_im, m_im], axis=-1), mode="RGB").save(orm_path, optimize=True, compress_level=9)

for fn in ("albedo.png", "normal.png", "crystal_albedo.png"):
    p = os.path.join(TEX_DIR, fn)
    Image.open(p).convert("RGB").save(p, optimize=True, compress_level=9)

def add_tex(nt, path, colorspace):
    n = nt.nodes.new("ShaderNodeTexImage")
    im = bpy.data.images.load(path)
    im.colorspace_settings.name = colorspace
    im.pack()
    n.image = im
    return n

baked_mat = bpy.data.materials.new("axiom_mite_PBR")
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

t_alb = add_tex(nt, os.path.join(TEX_DIR, "albedo.png"), 'sRGB')
t_orm = add_tex(nt, orm_path, 'Non-Color')
t_nrm = add_tex(nt, os.path.join(TEX_DIR, "normal.png"), 'Non-Color')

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

crys_mat = bpy.data.materials.new("AxiomCyanCrystal")
crys_mat.use_nodes = True
cnt = crys_mat.node_tree
cnt.nodes.clear()
c_out = cnt.nodes.new("ShaderNodeOutputMaterial")
c_bsdf = cnt.nodes.new("ShaderNodeBsdfPrincipled")
cnt.links.new(c_bsdf.outputs["BSDF"], c_out.inputs["Surface"])
t_calb = add_tex(cnt, os.path.join(TEX_DIR, "crystal_albedo.png"), 'sRGB')
cnt.links.new(t_calb.outputs["Color"], c_bsdf.inputs["Base Color"])
cnt.links.new(t_calb.outputs["Color"], c_bsdf.inputs["Emission Color"])
c_bsdf.inputs["Emission Strength"].default_value = 0.18
c_bsdf.inputs["Metallic"].default_value = 0.12
c_bsdf.inputs["Roughness"].default_value = 0.16
obj_crystal.data.materials.clear()
obj_crystal.data.materials.append(crys_mat)

bpy.ops.object.select_all(action='DESELECT')
for o in all_objs:
    o.select_set(True)
bpy.context.view_layer.objects.active = baked_obj
bpy.ops.object.join()
final_obj = bpy.context.active_object
final_obj.name = "axiom_mite"
final_obj.data.name = "axiom_mite"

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
