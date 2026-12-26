import bpy, bmesh, math, os, struct
from mathutils import Vector, Matrix, Euler

# ============================================================
# VANGUARD T3 STRIDER GANTRY — v4 HERO 2K CYCLES PBR BUILD
# ============================================================
OUT_GLB = os.environ.get("OUT_GLB", "/workspace/vanguard-t3-match/work/vanguard_t3_v4.glb")
TEX_DIR = os.environ.get("TEX_DIR", "/workspace/vanguard-t3-match/work/tex_v4")
BAKE_RES = int(os.environ.get("BAKE_RES", "2048"))
BAKE_SAMPLES = int(os.environ.get("BAKE_SAMPLES", "24"))
os.makedirs(TEX_DIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = BAKE_SAMPLES
scene.cycles.use_denoising = False

root = bpy.data.objects.new("vanguard_t3_strider_gantry", None)
scene.collection.objects.link(root)

# ============================================================
# PROCEDURAL MATERIALS (Weathered Vanguard Palette + Cycles AO)
# ============================================================
ALL_OPAQUE_MATS = []

def make_pbr_mat(name, base_rgb, dark_rgb, rough_base, rough_var, metal_val,
                 noise_scale=14.0, bump_str=0.18, ao_dark=0.35, ao_dist=0.28,
                 emissive_rgb=(0.0, 0.0, 0.0), emissive_str=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    tex_coord = nt.nodes.new('ShaderNodeTexCoord')
    noise1 = nt.nodes.new('ShaderNodeTexNoise')
    noise1.inputs['Scale'].default_value = noise_scale
    noise1.inputs['Detail'].default_value = 10.0
    noise1.inputs['Roughness'].default_value = 0.68
    nt.links.new(tex_coord.outputs['Object'], noise1.inputs['Vector'])

    noise2 = nt.nodes.new('ShaderNodeTexNoise')
    noise2.inputs['Scale'].default_value = noise_scale * 3.8
    noise2.inputs['Detail'].default_value = 7.0
    noise2.inputs['Roughness'].default_value = 0.62
    nt.links.new(tex_coord.outputs['Object'], noise2.inputs['Vector'])

    wear_mix = nt.nodes.new('ShaderNodeMix')
    wear_mix.data_type = 'FLOAT'
    wear_mix.inputs['Factor'].default_value = 0.45
    nt.links.new(noise1.outputs['Fac'], wear_mix.inputs['A'])
    nt.links.new(noise2.outputs['Fac'], wear_mix.inputs['B'])

    col_base = nt.nodes.new('ShaderNodeMix')
    col_base.data_type = 'RGBA'
    col_base.inputs['A'].default_value = (*base_rgb, 1.0)
    col_base.inputs['B'].default_value = (*dark_rgb, 1.0)
    nt.links.new(wear_mix.outputs['Result'], col_base.inputs['Factor'])

    ao = nt.nodes.new('ShaderNodeAmbientOcclusion')
    ao.samples = 12
    ao.inputs['Distance'].default_value = ao_dist
    nt.links.new(col_base.outputs['Result'], ao.inputs['Color'])

    ao_ramp = nt.nodes.new('ShaderNodeValToRGB')
    ao_ramp.color_ramp.elements[0].position = 0.10
    ao_ramp.color_ramp.elements[0].color = (ao_dark, ao_dark, ao_dark, 1.0)
    ao_ramp.color_ramp.elements[1].position = 0.88
    ao_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(ao.outputs['AO'], ao_ramp.inputs['Fac'])

    col_final = nt.nodes.new('ShaderNodeMix')
    col_final.name = "ColFinal"
    col_final.data_type = 'RGBA'
    col_final.blend_type = 'MULTIPLY'
    col_final.inputs['Factor'].default_value = 1.0
    nt.links.new(col_base.outputs['Result'], col_final.inputs['A'])
    nt.links.new(ao_ramp.outputs['Color'], col_final.inputs['B'])
    nt.links.new(col_final.outputs['Result'], bsdf.inputs['Base Color'])

    r_lo = max(0.05, rough_base - rough_var)
    r_hi = min(0.98, rough_base + rough_var)
    r_mix = nt.nodes.new('ShaderNodeMix')
    r_mix.name = "RoughFinal"
    r_mix.data_type = 'RGBA'
    r_mix.inputs['A'].default_value = (r_lo, r_lo, r_lo, 1.0)
    r_mix.inputs['B'].default_value = (r_hi, r_hi, r_hi, 1.0)
    nt.links.new(wear_mix.outputs['Result'], r_mix.inputs['Factor'])
    nt.links.new(r_mix.outputs['Result'], bsdf.inputs['Roughness'])

    bsdf.inputs['Metallic'].default_value = metal_val

    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = bump_str
    bump.inputs['Distance'].default_value = 0.004
    nt.links.new(noise2.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])

    if emissive_str > 0.0:
        bsdf.inputs['Emission Color'].default_value = (*emissive_rgb, 1.0)
        bsdf.inputs['Emission Strength'].default_value = emissive_str

    mat['_col_node'] = col_final.name
    mat['_rough_node'] = r_mix.name
    mat['_metal_val'] = metal_val
    mat['_emissive_rgb'] = emissive_rgb
    mat['_emissive_str'] = emissive_str
    ALL_OPAQUE_MATS.append(mat)
    return mat

# Hero-grade weathered Vanguard Coalition Palette
mat_white   = make_pbr_mat("CeramicWhite",   (0.53, 0.54, 0.53), (0.25, 0.25, 0.24), 0.64, 0.16, 0.08, noise_scale=8.0,  bump_str=0.18, ao_dark=0.30)
mat_blue    = make_pbr_mat("CobaltBlue",     (0.14, 0.25, 0.40), (0.065,0.12, 0.20), 0.55, 0.15, 0.18, noise_scale=10.0, bump_str=0.17, ao_dark=0.30)
mat_steel   = make_pbr_mat("GunmetalSteel",  (0.21, 0.23, 0.26), (0.085,0.095,0.11), 0.45, 0.14, 0.78, noise_scale=13.0, bump_str=0.20, ao_dark=0.26)
mat_dark    = make_pbr_mat("DarkIron",       (0.080,0.090,0.105),(0.032,0.036,0.044),0.50, 0.12, 0.72, noise_scale=18.0, bump_str=0.16, ao_dark=0.22)
mat_concr   = make_pbr_mat("BaseConcrete",   (0.165,0.170,0.175),(0.070,0.072,0.076),0.82, 0.14, 0.12, noise_scale=6.0,  bump_str=0.28, ao_dark=0.22, ao_dist=0.34)
mat_grate   = make_pbr_mat("DeckGrating",    (0.21, 0.22, 0.24), (0.080,0.085,0.095),0.42, 0.12, 0.80, noise_scale=22.0, bump_str=0.16, ao_dark=0.20)
mat_pit     = make_pbr_mat("SubDeckPit",     (0.022,0.025,0.030),(0.008,0.010,0.013),0.92, 0.05, 0.10, noise_scale=12.0, bump_str=0.05, ao_dark=0.16)
mat_yellow  = make_pbr_mat("HazardYellow",   (0.68, 0.49, 0.075),(0.32, 0.21, 0.025),0.50, 0.14, 0.14, noise_scale=12.0, bump_str=0.15, ao_dark=0.36)
mat_copper  = make_pbr_mat("ConduitCopper",  (0.28, 0.17, 0.10), (0.12, 0.068,0.040),0.48, 0.14, 0.56, noise_scale=15.0, bump_str=0.18, ao_dark=0.28)
mat_cable   = make_pbr_mat("RubberCable",    (0.060,0.065,0.070),(0.025,0.028,0.032),0.82, 0.10, 0.05, noise_scale=22.0, bump_str=0.10, ao_dark=0.30)
mat_amber   = make_pbr_mat("AmberBeacon",    (1.00, 0.64, 0.16), (0.95, 0.52, 0.10), 0.20, 0.05, 0.0,  noise_scale=6.0,  bump_str=0.0,  ao_dark=0.92, emissive_rgb=(1.0, 0.56, 0.12), emissive_str=3.4)
mat_window  = make_pbr_mat("CabinWindow",    (0.095,0.082,0.062),(0.048,0.042,0.034),0.13, 0.05, 0.34, noise_scale=6.0,  bump_str=0.0,  ao_dark=0.60, emissive_rgb=(0.58, 0.36, 0.12), emissive_str=0.11)
mat_win_hi  = make_pbr_mat("CabinInterior",  (0.28, 0.20, 0.10), (0.16, 0.11, 0.06), 0.22, 0.06, 0.15, noise_scale=6.0,  bump_str=0.0,  ao_dark=0.75, emissive_rgb=(0.72, 0.46, 0.16), emissive_str=0.32)
mat_cyan    = make_pbr_mat("CyanCore",       (0.18, 0.80, 0.98), (0.08, 0.58, 0.82), 0.16, 0.05, 0.0,  noise_scale=8.0,  bump_str=0.0,  ao_dark=0.95, emissive_rgb=(0.16, 0.82, 0.98), emissive_str=2.0)

# Delicate translucent electric-cyan holographic calibration rings
mat_holo = bpy.data.materials.new("Vanguard_Holo_Rings")
mat_holo.use_nodes = True
mat_holo.blend_method = 'BLEND'
nt_h = mat_holo.node_tree
nt_h.nodes.clear()
h_out = nt_h.nodes.new('ShaderNodeOutputMaterial')
h_bsdf = nt_h.nodes.new('ShaderNodeBsdfPrincipled')
h_bsdf.inputs['Base Color'].default_value = (0.18, 0.84, 1.0, 1.0)
h_bsdf.inputs['Emission Color'].default_value = (0.18, 0.84, 1.0, 1.0)
h_bsdf.inputs['Emission Strength'].default_value = 1.05
h_bsdf.inputs['Roughness'].default_value = 0.2
h_bsdf.inputs['Alpha'].default_value = 0.34
nt_h.links.new(h_bsdf.outputs['BSDF'], h_out.inputs['Surface'])

# ============================================================
# BMESH HELPERS
# ============================================================
class PartBuilder:
    def __init__(self, name):
        self.name = name
        self.bm = bmesh.new()
        self.mats = []
        self.mat_idx = {}

    def get_mi(self, mat):
        if mat.name not in self.mat_idx:
            self.mat_idx[mat.name] = len(self.mats)
            self.mats.append(mat)
        return self.mat_idx[mat.name]

    def _tag_new(self, old_faces, mat):
        mi = self.get_mi(mat)
        for f in self.bm.faces:
            if f not in old_faces:
                f.material_index = mi

    def add_box(self, center, size, mat, rot=(0,0,0), bevel=0.0):
        old = set(self.bm.faces)
        mat_t = Matrix.Translation(center) @ Euler(rot, 'XYZ').to_matrix().to_4x4() @ Matrix.Diagonal((*size, 1.0))
        res = bmesh.ops.create_cube(self.bm, size=1.0, matrix=mat_t)
        if bevel > 0.0:
            verts = set(res['verts'])
            edges = [e for e in self.bm.edges if e.verts[0] in verts and e.verts[1] in verts]
            bmesh.ops.bevel(self.bm, geom=edges, offset=bevel, segments=2, affect='EDGES', clamp_overlap=True)
        self._tag_new(old, mat)

    def add_tapered_box(self, center, size_bot, size_top, h, mat, rot=(0,0,0)):
        old = set(self.bm.faces)
        R = Euler(rot, 'XYZ').to_matrix().to_4x4()
        M = Matrix.Translation(center) @ R
        xb, yb = size_bot[0]*0.5, size_bot[1]*0.5
        xt, yt = size_top[0]*0.5, size_top[1]*0.5
        hz = h * 0.5
        pts_b = [(-xb,-yb,-hz), (xb,-yb,-hz), (xb,yb,-hz), (-xb,yb,-hz)]
        pts_t = [(-xt,-yt, hz), (xt,-yt, hz), (xt,yt, hz), (-xt,yt, hz)]
        vb = [self.bm.verts.new(M @ Vector(p)) for p in pts_b]
        vt = [self.bm.verts.new(M @ Vector(p)) for p in pts_t]
        for i in range(4):
            j = (i+1)%4
            self.bm.faces.new([vb[i], vb[j], vt[j], vt[i]])
        self.bm.faces.new(list(reversed(vb)))
        self.bm.faces.new(vt)
        self._tag_new(old, mat)

    def add_strut(self, p1, p2, w, h, mat, bevel=0.0):
        v1, v2 = Vector(p1), Vector(p2)
        d = v2 - v1
        L = d.length
        if L < 1e-5:
            return
        mid = (v1 + v2) * 0.5
        q = Vector((0, 0, 1)).rotation_difference(d.normalized())
        old = set(self.bm.faces)
        mat_t = Matrix.Translation(mid) @ q.to_matrix().to_4x4() @ Matrix.Diagonal((w, h, L, 1.0))
        res = bmesh.ops.create_cube(self.bm, size=1.0, matrix=mat_t)
        if bevel > 0.0:
            verts = set(res['verts'])
            edges = [e for e in self.bm.edges if e.verts[0] in verts and e.verts[1] in verts]
            bmesh.ops.bevel(self.bm, geom=edges, offset=bevel, segments=1, affect='EDGES', clamp_overlap=True)
        self._tag_new(old, mat)

    def add_cyl_between(self, p1, p2, r1, r2, mat, segs=12):
        v1, v2 = Vector(p1), Vector(p2)
        d = v2 - v1
        L = d.length
        if L < 1e-5:
            return
        mid = (v1 + v2) * 0.5
        q = Vector((0, 0, 1)).rotation_difference(d.normalized())
        old = set(self.bm.faces)
        mat_t = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
        bmesh.ops.create_cone(self.bm, cap_ends=True, cap_tris=False, segments=segs,
                              radius1=r1, radius2=r2, depth=L, matrix=mat_t)
        self._tag_new(old, mat)

    def add_cyl(self, center, r1, r2, depth, mat, rot=(0,0,0), segs=16):
        old = set(self.bm.faces)
        mat_t = Matrix.Translation(center) @ Euler(rot, 'XYZ').to_matrix().to_4x4()
        bmesh.ops.create_cone(self.bm, cap_ends=True, cap_tris=False, segments=segs,
                              radius1=r1, radius2=r2, depth=depth, matrix=mat_t)
        self._tag_new(old, mat)

    def add_oct_prism(self, z0, z1, hx0, hy0, c0, hx1, hy1, c1, mat):
        old = set(self.bm.faces)
        def oct_pts(hx, hy, c, z):
            return [
                Vector((-hx + c, -hy, z)), Vector(( hx - c, -hy, z)),
                Vector(( hx, -hy + c, z)), Vector(( hx,  hy - c, z)),
                Vector(( hx - c,  hy, z)), Vector((-hx + c,  hy, z)),
                Vector((-hx,  hy - c, z)), Vector((-hx, -hy + c, z)),
            ]
        b_verts = [self.bm.verts.new(p) for p in oct_pts(hx0, hy0, c0, z0)]
        t_verts = [self.bm.verts.new(p) for p in oct_pts(hx1, hy1, c1, z1)]
        for i in range(8):
            j = (i + 1) % 8
            self.bm.faces.new([b_verts[i], b_verts[j], t_verts[j], t_verts[i]])
        self.bm.faces.new(list(reversed(b_verts)))
        self.bm.faces.new(t_verts)
        self._tag_new(old, mat)

    def add_tube_path(self, pts, radius, mat, segs=8):
        for i in range(len(pts) - 1):
            self.add_cyl_between(pts[i], pts[i+1], radius, radius, mat, segs=segs)

    def add_arc_strip(self, center, radius, width, thick, a0, a1, axis_rot, mat, segs=12):
        old = set(self.bm.faces)
        R = Euler(axis_rot, 'XYZ').to_matrix().to_4x4()
        M = Matrix.Translation(center) @ R
        r_in = radius - thick * 0.5
        r_out = radius + thick * 0.5
        hw = width * 0.5
        rings = []
        for i in range(segs + 1):
            ang = a0 + (a1 - a0) * (i / segs)
            ca, sa = math.cos(ang), math.sin(ang)
            v0 = self.bm.verts.new(M @ Vector((r_in * ca,  -hw, r_in * sa)))
            v1 = self.bm.verts.new(M @ Vector((r_out * ca, -hw, r_out * sa)))
            v2 = self.bm.verts.new(M @ Vector((r_out * ca,  hw, r_out * sa)))
            v3 = self.bm.verts.new(M @ Vector((r_in * ca,   hw, r_in * sa)))
            rings.append((v0, v1, v2, v3))
        for i in range(segs):
            a, b = rings[i], rings[i+1]
            self.bm.faces.new([a[0], a[1], b[1], b[0]])
            self.bm.faces.new([a[1], a[2], b[2], b[1]])
            self.bm.faces.new([a[2], a[3], b[3], b[2]])
            self.bm.faces.new([a[3], a[0], b[0], b[3]])
        self.bm.faces.new([rings[0][3], rings[0][2], rings[0][1], rings[0][0]])
        self.bm.faces.new([rings[-1][0], rings[-1][1], rings[-1][2], rings[-1][3]])
        self._tag_new(old, mat)

    def build(self, parent):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        mesh = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(mesh)
        self.bm.free()
        for m in self.mats:
            mesh.materials.append(m)
        obj = bpy.data.objects.new(self.name, mesh)
        scene.collection.objects.link(obj)
        obj.parent = parent
        return obj

# ============================================================
# 1. OCTAGONAL ARMORED BASE PLATFORM + FINE 3D STEEL GRATING
# ============================================================
base = PartBuilder("Base_Platform")

base.add_oct_prism(0.0, 0.055, 0.97, 0.97, 0.35, 0.97, 0.97, 0.35, mat_concr)
base.add_oct_prism(0.055, 0.125, 0.965, 0.965, 0.345, 0.85, 0.85, 0.29, mat_concr)

# Heavy armor bumper blocks & recessed dark concrete expansion seam grooves
for sx in (-1, 1):
    for sy in (-1, 1):
        ang = math.atan2(sy, sx)
        cx, cy = sx * 0.765, sy * 0.765
        base.add_box((cx, cy, 0.068), (0.145, 0.082, 0.078), mat_steel, rot=(0, 0, ang - math.pi/4), bevel=0.007)

for side in (-1, 1):
    for pos in (-0.40, -0.14, 0.14, 0.40):
        base.add_box((pos, side * 0.915, 0.068), (0.028, 0.12, 0.088), mat_dark, bevel=0.003)
        base.add_box((side * 0.915, pos, 0.068), (0.12, 0.028, 0.088), mat_dark, bevel=0.003)
        # Top concrete deck seam strips
        base.add_box((pos, side * 0.78, 0.126), (0.018, 0.12, 0.008), mat_dark)
        base.add_box((side * 0.78, pos, 0.126), (0.12, 0.018, 0.008), mat_dark)

# Dark recessed sub-deck pit floor
base.add_box((0.0, 0.0, 0.127), (1.30, 1.40, 0.006), mat_pit)

# Raised perimeter steel curb frame around recessed grating
base.add_box(( 0.00, -0.72, 0.142), (1.34, 0.058, 0.034), mat_steel, bevel=0.004)
base.add_box(( 0.00,  0.72, 0.142), (1.34, 0.058, 0.034), mat_steel, bevel=0.004)
base.add_box((-0.66,  0.00, 0.142), (0.058, 1.46, 0.034), mat_steel, bevel=0.004)
base.add_box(( 0.66,  0.00, 0.142), (0.058, 1.46, 0.034), mat_steel, bevel=0.004)

# Crisp 4x4 Industrial Steel Grating Bays (13 fine slats per bay)
grate_z = 0.149
for gx in (-0.63, -0.315, 0.0, 0.315, 0.63):
    base.add_box((gx, 0.0, grate_z), (0.032, 1.40, 0.026), mat_steel, bevel=0.003)
for gy in (-0.69, -0.345, 0.0, 0.345, 0.69):
    base.add_box((0.0, gy, grate_z), (1.28, 0.032, 0.026), mat_steel, bevel=0.003)

for ix in range(4):
    x0 = -0.63 + ix * 0.315 + 0.018
    x1 = -0.63 + (ix + 1) * 0.315 - 0.018
    xm = (x0 + x1) * 0.5
    bw = x1 - x0
    for iy in range(4):
        y0 = -0.69 + iy * 0.345 + 0.018
        y1 = -0.69 + (iy + 1) * 0.345 - 0.018
        ym = (y0 + y1) * 0.5
        for k in range(13):
            sy = y0 + (k + 0.5) * (y1 - y0) / 13.0
            base.add_box((xm, sy, grate_z + 0.004), (bw, 0.0095, 0.014), mat_grate)
        for k in range(3):
            sx = x0 + (k + 0.5) * bw / 3.0
            base.add_box((sx, ym, grate_z - 0.003), (0.009, y1 - y0, 0.010), mat_dark)

# Perimeter weathered copper/bronze power conduits + bolted clamp brackets
conduit_loops = [
    [(-0.55, -0.87, 0.114), (-0.12, -0.88, 0.114), (0.34, -0.88, 0.114),
     (0.61, -0.86, 0.114), (0.85, -0.61, 0.114), (0.88, -0.22, 0.114)],
    [(-0.51, -0.90, 0.097), (-0.08, -0.91, 0.097), (0.36, -0.91, 0.097),
     (0.64, -0.88, 0.097), (0.88, -0.63, 0.097), (0.91, -0.20, 0.097)],
    [(0.88, 0.10, 0.114), (0.86, 0.57, 0.114), (0.59, 0.86, 0.114)],
    [(-0.86, -0.57, 0.114), (-0.88, -0.10, 0.114), (-0.86, 0.51, 0.114)],
]
for path in conduit_loops:
    base.add_tube_path(path, 0.012, mat_copper, segs=8)

for cx in (-0.34, 0.06, 0.44):
    base.add_box((cx, -0.89, 0.108), (0.028, 0.056, 0.032), mat_steel, bevel=0.003)

# 4 Corner Amber Work-Light Bollards
beacon_coords = [(-0.66, -0.58), (0.66, -0.58), (-0.66, 0.58), (0.66, 0.58)]
for bx, by in beacon_coords:
    base.add_box((bx, by, 0.148), (0.068, 0.068, 0.044), mat_dark, bevel=0.005)
    base.add_cyl((bx, by, 0.186), 0.021, 0.018, 0.042, mat_amber, segs=12)
    base.add_cyl((bx, by, 0.210), 0.023, 0.020, 0.010, mat_dark, segs=12)

base_obj = base.build(root)

# ============================================================
# 2. TALL, COMMANDING A-FRAME GANTRY TOWERS
# ============================================================
towers = PartBuilder("Gantry_Towers")

def build_tower(sx):
    p_fb = Vector((sx * 0.68, -0.45, 0.16))
    p_ft = Vector((sx * 0.58, -0.15, 1.43))
    p_rb = Vector((sx * 0.68,  0.45, 0.16))
    p_rt = Vector((sx * 0.58,  0.15, 1.43))

    for py in (-0.45, 0.45):
        towers.add_box((sx * 0.68, py, 0.158), (0.18, 0.17, 0.068), mat_steel, bevel=0.009)
        towers.add_box((sx * 0.68, py, 0.205), (0.13, 0.125, 0.065), mat_dark, bevel=0.007)
        towers.add_cyl((sx * 0.68, py, 0.222), 0.028, 0.028, 0.19, mat_steel, rot=(0, math.pi/2, 0), segs=14)

    # Exposed Gunmetal Side-Truss Lattice
    off_a = Vector((-sx * 0.048, 0.046, 0.0))
    off_b = Vector(( sx * 0.048, 0.046, 0.0))
    off_c = Vector((-sx * 0.048, -0.022, 0.0))
    towers.add_strut(p_fb + off_a, p_ft + off_a, 0.032, 0.032, mat_steel, bevel=0.003)
    towers.add_strut(p_fb + off_b, p_ft + off_b, 0.032, 0.032, mat_steel, bevel=0.003)
    towers.add_strut(p_fb + off_c, p_ft + off_c, 0.028, 0.028, mat_steel, bevel=0.003)

    n_bays = 8
    for i in range(n_bays):
        t0, t1 = i / n_bays, (i + 1) / n_bays
        c0, c1 = p_fb.lerp(p_ft, t0) + off_c, p_fb.lerp(p_ft, t1) + off_c
        a0, a1 = p_fb.lerp(p_ft, t0) + off_a, p_fb.lerp(p_ft, t1) + off_a
        b0, b1 = p_fb.lerp(p_ft, t0) + off_b, p_fb.lerp(p_ft, t1) + off_b
        towers.add_strut(c0, a1, 0.015, 0.015, mat_dark)
        towers.add_strut(a0, c1, 0.015, 0.015, mat_dark)
        towers.add_strut(a0, b1, 0.015, 0.015, mat_dark)
        towers.add_strut(b0, a1, 0.015, 0.015, mat_dark)
        towers.add_strut(c0, a0, 0.018, 0.018, mat_steel)

    # Segmented front ceramic-white & cobalt-blue armor with dark panel seam bands
    segments = [
        (0.02, 0.19, 0.108, 0.072, mat_blue),
        (0.19, 0.34, 0.098, 0.065, mat_white),
        (0.34, 0.352,0.095, 0.062, mat_dark),
        (0.352,0.50, 0.096, 0.064, mat_white),
        (0.50, 0.565,0.108, 0.075, mat_blue),
        (0.565,0.71, 0.092, 0.061, mat_white),
        (0.71, 0.722,0.089, 0.058, mat_dark),
        (0.722,0.85, 0.090, 0.060, mat_white),
        (0.85, 1.00, 0.104, 0.070, mat_blue),
    ]
    for t0, t1, w_seg, d_seg, m_seg in segments:
        pa = p_fb.lerp(p_ft, t0) + Vector((sx * 0.014, -0.042, 0.0))
        pb = p_fb.lerp(p_ft, t1) + Vector((sx * 0.014, -0.042, 0.0))
        towers.add_strut(pa, pb, w_seg, d_seg, m_seg, bevel=0.008)

    # Rear Leg
    towers.add_strut(p_rb + Vector((-sx*0.042, 0, 0)), p_rt + Vector((-sx*0.042, 0, 0)), 0.036, 0.036, mat_steel, bevel=0.003)
    towers.add_strut(p_rb + Vector(( sx*0.042, 0, 0)), p_rt + Vector(( sx*0.042, 0, 0)), 0.036, 0.036, mat_steel, bevel=0.003)
    towers.add_strut(p_rb + Vector((0, 0.025, 0)), p_rb.lerp(p_rt, 0.20) + Vector((0, 0.025, 0)), 0.11, 0.085, mat_blue, bevel=0.009)
    for i in range(n_bays):
        t0, t1 = i / n_bays, (i + 1) / n_bays
        a0 = p_rb.lerp(p_rt, t0) + Vector((-sx*0.042, 0, 0))
        a1 = p_rb.lerp(p_rt, t1) + Vector((-sx*0.042, 0, 0))
        b0 = p_rb.lerp(p_rt, t0) + Vector(( sx*0.042, 0, 0))
        b1 = p_rb.lerp(p_rt, t1) + Vector(( sx*0.042, 0, 0))
        towers.add_strut(a0, b1, 0.017, 0.017, mat_dark)
        towers.add_strut(b0, a1, 0.017, 0.017, mat_dark)
        towers.add_strut(a0, b0, 0.020, 0.020, mat_steel)

    # A-Frame Central Structural Web
    web_levels = [0.14, 0.42, 0.70, 0.94]
    for i, t in enumerate(web_levels):
        pf = p_fb.lerp(p_ft, t)
        pr = p_rb.lerp(p_rt, t)
        towers.add_strut(pf, pr, 0.052, 0.045, mat_steel, bevel=0.004)
        if i < len(web_levels) - 1:
            t_next = web_levels[i + 1]
            pf2 = p_fb.lerp(p_ft, t_next)
            pr2 = p_rb.lerp(p_rt, t_next)
            towers.add_strut(pf, pr2, 0.032, 0.032, mat_dark, bevel=0.003)
            towers.add_strut(pr, pf2, 0.032, 0.032, mat_dark, bevel=0.003)
            mid = (pf + pr + pf2 + pr2) * 0.25
            towers.add_box(mid, (0.040, 0.12, 0.11), mat_steel, bevel=0.005)

    # Sculpted Beveled Tower Crown / Shoulder Arch
    cx = sx * 0.58
    towers.add_box((cx, 0.0, 1.44), (0.16, 0.37, 0.15), mat_white, bevel=0.020)
    towers.add_tapered_box((cx, 0.0, 1.525), (0.13, 0.31), (0.09, 0.22), 0.042, mat_white)
    towers.add_box((cx, -0.17, 1.43), (0.17, 0.095, 0.14), mat_blue, bevel=0.012)
    towers.add_box((cx,  0.17, 1.43), (0.17, 0.095, 0.14), mat_blue, bevel=0.012)
    towers.add_box((cx - sx * 0.09, 0.0, 1.40), (0.045, 0.34, 0.19), mat_steel, bevel=0.006)
    # Shoulder pipe conduits
    towers.add_tube_path([(cx + sx*0.05, -0.06, 1.52), (cx + sx*0.05, 0.06, 1.52), (cx + sx*0.08, 0.06, 1.42)], 0.012, mat_dark, segs=6)

build_tower(-1)
build_tower(1)

# Outer Catwalks & Ladder
towers.add_box((-0.78, 0.0, 1.04), (0.16, 0.30, 0.022), mat_grate, bevel=0.003)
towers.add_strut((-0.65, -0.12, 0.92), (-0.85, -0.12, 1.04), 0.020, 0.020, mat_steel)
towers.add_strut((-0.65,  0.12, 0.92), (-0.85,  0.12, 1.04), 0.020, 0.020, mat_steel)
for rz in (1.09, 1.15):
    towers.add_strut((-0.86, -0.14, rz), (-0.86,  0.14, rz), 0.010, 0.010, mat_steel)
    towers.add_strut((-0.86, -0.14, rz), (-0.69, -0.14, rz), 0.010, 0.010, mat_steel)
    towers.add_strut((-0.86,  0.14, rz), (-0.69,  0.14, rz), 0.010, 0.010, mat_steel)
for ry in (-0.14, 0.0, 0.14):
    towers.add_strut((-0.86, ry, 1.04), (-0.86, ry, 1.16), 0.012, 0.012, mat_steel)

lad_x, lad_y = 0.73, 0.28
for dy in (-0.045, 0.045):
    towers.add_strut((lad_x, lad_y + dy, 0.16), (lad_x - 0.055, lad_y + dy, 1.06), 0.012, 0.012, mat_steel)
for i in range(16):
    t = (i + 0.5) / 16.0
    lx = lad_x - 0.055 * t
    lz = 0.16 + 0.90 * t
    towers.add_strut((lx, lad_y - 0.045, lz), (lx, lad_y + 0.045, lz), 0.009, 0.009, mat_steel)

towers.add_box((0.81, 0.25, 0.49), (0.14, 0.20, 0.020), mat_grate)
for rz in (0.54, 0.60):
    towers.add_strut((0.88, 0.15, rz), (0.88, 0.35, rz), 0.009, 0.009, mat_steel)
    towers.add_strut((0.88, 0.15, rz), (0.74, 0.15, rz), 0.009, 0.009, mat_steel)
    towers.add_strut((0.88, 0.35, rz), (0.74, 0.35, rz), 0.009, 0.009, mat_steel)
for ry in (0.15, 0.35):
    towers.add_strut((0.88, ry, 0.49), (0.88, ry, 0.61), 0.010, 0.010, mat_steel)

# Telescoping vertical jacking collar housings & guide sleeves on tower heads
for sx in (-1, 1):
    # Heavy top jacking collar housing seated at tower crown (z=1.34..1.45)
    towers.add_box((sx * 0.565, 0.0, 1.405), (0.115, 0.34, 0.095), mat_dark, bevel=0.008)
    towers.add_box((sx * 0.565, 0.0, 1.448), (0.128, 0.355, 0.026), mat_blue, bevel=0.005)
    for sy in (-1, 1):
        # Outer guide sleeve housing & inner vertical guide track down into A-frame web
        towers.add_box((sx * 0.565, sy * 0.135, 1.06), (0.066, 0.066, 0.68), mat_dark, bevel=0.005)
        towers.add_box((sx * 0.565, sy * 0.135, 1.41), (0.078, 0.078, 0.055), mat_steel, bevel=0.005)
        # Hydraulic cylinder barrel seated inside tower head
        towers.add_cyl((sx * 0.545, sy * 0.062, 1.04), 0.028, 0.028, 0.72, mat_dark, segs=12)
        towers.add_cyl((sx * 0.545, sy * 0.062, 1.415), 0.034, 0.034, 0.036, mat_steel, segs=12)

towers_obj = towers.build(root)

# ============================================================
# 3. OVERHEAD BRIDGE TRUSS, FRAMED 45-DEG HAZARD CHEVRONS & HOIST
# ============================================================
bridge = PartBuilder("Overhead_Bridge")

bx0, bx1 = -0.52, 0.52
bz_lo, bz_hi = 1.32, 1.47
by_f, by_r = -0.145, 0.145

for by in (by_f, by_r):
    for bz in (bz_lo, bz_hi):
        bridge.add_strut((bx0, by, bz), (bx1, by, bz), 0.030, 0.030, mat_steel, bevel=0.003)

xs = [bx0, -0.39, -0.12, 0.0, 0.12, 0.39, bx1]
for x in xs:
    bridge.add_strut((x, by_f, bz_lo), (x, by_f, bz_hi), 0.024, 0.024, mat_steel)
    bridge.add_strut((x, by_r, bz_lo), (x, by_r, bz_hi), 0.024, 0.024, mat_steel)
    bridge.add_strut((x, by_f, bz_hi), (x, by_r, bz_hi), 0.022, 0.022, mat_steel)
    bridge.add_strut((x, by_f, bz_lo), (x, by_r, bz_lo), 0.020, 0.020, mat_dark)

for i in range(len(xs) - 1):
    xa, xb = xs[i], xs[i+1]
    bridge.add_strut((xa, by_r, bz_lo), (xb, by_r, bz_hi), 0.015, 0.015, mat_dark)
    bridge.add_strut((xa, by_r, bz_hi), (xb, by_r, bz_lo), 0.015, 0.015, mat_dark)
    bridge.add_strut((xa, by_f, bz_hi), (xb, by_r, bz_hi), 0.015, 0.015, mat_dark)
    bridge.add_strut((xa, by_r, bz_hi), (xb, by_f, bz_hi), 0.015, 0.015, mat_dark)
    if i not in (1, 4):
        bridge.add_strut((xa, by_f, bz_lo), (xb, by_f, bz_hi), 0.017, 0.017, mat_dark)
        bridge.add_strut((xa, by_f, bz_hi), (xb, by_f, bz_lo), 0.017, 0.017, mat_dark)

# Framed 45-degree yellow/black hazard chevron plates on bays 1 and 4
for bay_i in (1, 4):
    xa, xb = xs[bay_i] + 0.010, xs[bay_i+1] - 0.010
    xm = (xa + xb) * 0.5
    bw = xb - xa
    bh = (bz_hi - bz_lo) - 0.024
    zm = (bz_lo + bz_hi) * 0.5
    bridge.add_box((xm, by_f - 0.010, zm), (bw, 0.016, bh), mat_dark, bevel=0.002)
    # Thin steel top/bottom frame trim
    bridge.add_box((xm, by_f - 0.018, zm + bh*0.48), (bw, 0.008, 0.010), mat_steel)
    bridge.add_box((xm, by_f - 0.018, zm - bh*0.48), (bw, 0.008, 0.010), mat_steel)
    n_stripes = 6
    for s in range(n_stripes):
        sx_s = xa + (s + 0.5) * (bw / n_stripes)
        x_lo = max(xa + 0.006, sx_s - 0.034)
        x_hi = min(xb - 0.006, sx_s + 0.034)
        p1 = (x_lo, by_f - 0.018, zm - bh * 0.40)
        p2 = (x_hi, by_f - 0.018, zm + bh * 0.40)
        bridge.add_strut(p1, p2, 0.019, 0.009, mat_yellow)

for wx in (-0.17, 0.15):
    bridge.add_cyl((wx, 0.0, 1.495), 0.055, 0.055, 0.21, mat_steel, rot=(math.pi/2, 0, 0), segs=18)
    for dy in (-0.095, -0.048, 0.0, 0.048, 0.095):
        bridge.add_cyl((wx, dy, 1.495), 0.062, 0.062, 0.012, mat_dark, rot=(math.pi/2, 0, 0), segs=18)
    bridge.add_box((wx, -0.125, 1.485), (0.075, 0.025, 0.075), mat_steel, bevel=0.004)
    bridge.add_box((wx,  0.125, 1.485), (0.075, 0.025, 0.075), mat_steel, bevel=0.004)

bridge.add_box((0.0, 0.0, 1.27), (0.20, 0.19, 0.088), mat_steel, bevel=0.008)
bridge.add_cyl((0.0, 0.0, 1.24), 0.042, 0.042, 0.22, mat_dark, rot=(math.pi/2, 0, 0), segs=16)

for sx in (-1, 1):
    pts = []
    for k in range(9):
        t = k / 8.0
        cx = sx * (0.51 - 0.31 * t)
        cz = 1.315 - 0.10 * math.sin(t * math.pi)
        pts.append((cx, by_f + 0.02, cz))
    bridge.add_tube_path(pts, 0.006, mat_cable, segs=6)

# Telescoping vertical steel guide struts & hydraulic piston rams attached to Overhead_Bridge
# Extend down to z=0.52 so even at +0.72 Blender-unit lift they stay deeply seated inside tower collars
for sx in (-1, 1):
    # Bridge end-cap saddle plates resting on the telescoping columns
    bridge.add_box((sx * 0.565, 0.0, 1.395), (0.095, 0.32, 0.155), mat_steel, bevel=0.006)
    bridge.add_box((sx * 0.565, 0.0, 1.468), (0.105, 0.33, 0.024), mat_white, bevel=0.004)
    for sy in (-1, 1):
        # Inner telescoping square steel guide column (slides vertically out of tower sleeve)
        bridge.add_box((sx * 0.565, sy * 0.135, 0.96), (0.046, 0.046, 0.88), mat_steel, bevel=0.004)
        # Machined locking collar ribs along telescoping column
        for rz in (0.62, 0.78, 0.94, 1.10, 1.26):
            bridge.add_box((sx * 0.565, sy * 0.135, rz), (0.053, 0.053, 0.022), mat_dark, bevel=0.002)
        # Paired brushed-steel hydraulic piston ram
        bridge.add_cyl((sx * 0.545, sy * 0.062, 0.96), 0.019, 0.019, 0.86, mat_white, segs=12)

bridge_obj = bridge.build(root)

# Separate Hoist_Rig (cables & yellow hook blocks) so idle railgun rigging clears out during unit construction
hoist_rig = PartBuilder("Hoist_Rig")
hoist_ys = [-0.14, 0.18]
for hy in hoist_ys:
    hx = 0.0
    hoist_rig.add_cyl_between((hx - 0.015, hy, 1.30), (hx - 0.015, hy, 0.96), 0.0048, 0.0048, mat_dark, segs=6)
    hoist_rig.add_cyl_between((hx + 0.015, hy, 1.30), (hx + 0.015, hy, 0.96), 0.0048, 0.0048, mat_dark, segs=6)
    hoist_rig.add_box((hx, hy, 0.935), (0.048, 0.042, 0.062), mat_yellow, bevel=0.005)
    hoist_rig.add_box((hx, hy, 0.935), (0.052, 0.018, 0.028), mat_dark, bevel=0.003)
    hoist_rig.add_cyl((hx, hy, 0.890), 0.010, 0.010, 0.036, mat_steel, segs=8)
    hoist_rig.add_cyl_between((hx, hy, 0.880), (-0.108, hy, 0.715), 0.0055, 0.0055, mat_dark, segs=6)
    hoist_rig.add_cyl_between((hx, hy, 0.880), ( 0.108, hy, 0.715), 0.0055, 0.0055, mat_dark, segs=6)

hoist_obj = hoist_rig.build(root)

# ============================================================
# 4. DETAILED TRAPEZOIDAL OPERATOR CONTROL BOOTH
# ============================================================
booth = PartBuilder("Control_Booth")

booth.add_box((0.80, -0.02, 1.07), (0.28, 0.34, 0.024), mat_grate, bevel=0.003)
booth.add_strut((0.63, -0.14, 0.92), (0.89, -0.14, 1.07), 0.026, 0.026, mat_steel)
booth.add_strut((0.63,  0.10, 0.92), (0.89,  0.10, 1.07), 0.026, 0.026, mat_steel)

for rz in (1.12, 1.17):
    booth.add_strut((0.66, -0.19, rz), (0.94, -0.19, rz), 0.009, 0.009, mat_steel)
    booth.add_strut((0.94, -0.19, rz), (0.94, -0.05, rz), 0.009, 0.009, mat_steel)
for px in (0.66, 0.80, 0.94):
    booth.add_strut((px, -0.19, 1.07), (px, -0.19, 1.18), 0.011, 0.011, mat_steel)

# Lower armored cabin hull with recessed sill band
booth.add_tapered_box((0.82, 0.00, 1.130), (0.185, 0.195), (0.245, 0.255), 0.095, mat_white)
booth.add_tapered_box((0.82, 0.00, 1.090), (0.192, 0.202), (0.21, 0.22), 0.022, mat_blue)
# Horizontal window sill ledge
booth.add_box((0.825, -0.005, 1.178), (0.260, 0.268, 0.014), mat_steel, bevel=0.003)

# Taller panoramic smoked amber-tinted glass + subtle warm interior console accent
booth.add_tapered_box((0.83, -0.01, 1.232), (0.238, 0.238), (0.262, 0.262), 0.104, mat_window)
# Subtle warm amber interior highlight on left-front pane
booth.add_box((0.77, -0.130, 1.228), (0.075, 0.008, 0.068), mat_win_hi)

# Sleek dark steel mullions
for mx in (0.705, 0.83, 0.955):
    for my in (-0.134, 0.114):
        booth.add_strut((mx, my, 1.180), (mx + (0.01 if mx > 0.83 else 0.0), my, 1.286), 0.013, 0.013, mat_dark)
booth.add_strut((0.958, -0.01, 1.180), (0.966, -0.01, 1.286), 0.013, 0.013, mat_dark)

# Chamfered armored roof cap + vent
booth.add_tapered_box((0.825, -0.005, 1.304), (0.278, 0.278), (0.215, 0.215), 0.042, mat_white)
booth.add_box((0.81, 0.01, 1.334), (0.14, 0.15, 0.022), mat_steel, bevel=0.005)

# Warm amber rotating beacon
booth.add_cyl((0.915, -0.08, 1.334), 0.013, 0.013, 0.024, mat_dark, segs=10)
booth.add_cyl((0.915, -0.08, 1.360), 0.018, 0.015, 0.032, mat_amber, segs=12)

booth.add_tube_path([(0.64, 0.04, 1.41), (0.73, 0.04, 1.40), (0.76, 0.04, 1.32)], 0.014, mat_steel, segs=8)

booth_obj = booth.build(root)

# ============================================================
# 5. FOUR ARTICULATED SIDE-MOUNTED CONCEPT-ART ROBOTIC WELDING ARMS
# ============================================================
ARM_SPECS = [
    ((-0.59, -0.22, 0.74), (-0.39, -0.17, 0.81), (-0.24, -0.15, 0.71), (-0.17, -0.14, 0.67)),
    ((-0.59,  0.16, 0.88), (-0.40,  0.20, 0.96), (-0.25,  0.22, 0.83), (-0.17,  0.23, 0.75)),
    (( 0.57, -0.30, 0.44), ( 0.36, -0.33, 0.58), ( 0.21, -0.28, 0.54), ( 0.14, -0.24, 0.59)),
    (( 0.59,  0.16, 0.78), ( 0.40,  0.20, 0.82), ( 0.25,  0.23, 0.74), ( 0.17,  0.25, 0.70)),
]

arm_mounts = PartBuilder("Arm_Mounts")
ARM_RECORDS = []
ARM_MESH_OBJS = []
for idx, (mount_pt, elbow_pt, wrist_pt, tip_pt) in enumerate(ARM_SPECS):
    p0, p1, p2, p3 = map(Vector, (mount_pt, elbow_pt, wrist_pt, tip_pt))
    # Fixed shoulder mount bracket on tower side (built into Arm_Mounts)
    arm_mounts.add_box(p0, (0.078, 0.078, 0.078), mat_dark, bevel=0.007)

    lower_pb = PartBuilder(f"GantryArm_{idx}_Shoulder")
    lower_pb.add_cyl(p0, 0.034, 0.034, 0.068, mat_steel, rot=(0, math.pi/2, 0), segs=12)
    lower_pb.add_strut(p0, p1, 0.044, 0.048, mat_yellow, bevel=0.005)
    lower_pb.add_cyl_between(p0 + Vector((0, 0, -0.04)), p0.lerp(p1, 0.68) + Vector((0, 0, -0.03)), 0.013, 0.011, mat_steel, segs=8)
    lower_pb.add_cyl(p1, 0.032, 0.032, 0.064, mat_dark, rot=(math.pi/2, 0, 0), segs=12)
    lower_obj = lower_pb.build(root)

    upper_pb = PartBuilder(f"GantryArm_{idx}_Elbow")
    upper_pb.add_strut(p1, p2, 0.034, 0.038, mat_yellow, bevel=0.004)
    upper_pb.add_cyl(p2, 0.022, 0.022, 0.046, mat_dark, rot=(0, math.pi/2, 0), segs=10)
    d = (p3 - p2).normalized()
    side = d.cross(Vector((0, 0, 1)))
    if side.length < 1e-4:
        side = Vector((1, 0, 0))
    side.normalize()
    upper_pb.add_strut(p2, p3 + side * 0.024, 0.014, 0.014, mat_steel)
    upper_pb.add_strut(p2, p3 - side * 0.024, 0.014, 0.014, mat_steel)
    upper_obj = upper_pb.build(root)

    ARM_MESH_OBJS.extend([lower_obj, upper_obj])
    ARM_RECORDS.append((idx, lower_obj, upper_obj, p0, p1, p3))
arm_mounts_obj = arm_mounts.build(root)

# ============================================================
# 6. SUSPENDED PAYLOAD: LAYERED TWIN-BARREL STRIDER RAILGUN
# ============================================================
weapon = PartBuilder("Suspended_Payload")
wz = 0.66

weapon.add_box((0.0, 0.22, wz), (0.28, 0.42, 0.130), mat_steel, bevel=0.012)
for sx in (-1, 1):
    weapon.add_box((sx * 0.108, 0.20, wz + 0.015), (0.100, 0.39, 0.120), mat_steel, bevel=0.010)
    weapon.add_box((sx * 0.108, 0.24, wz + 0.058), (0.082, 0.27, 0.044), mat_white, bevel=0.008)
    weapon.add_box((sx * 0.150, 0.18, wz + 0.010), (0.032, 0.29, 0.078), mat_blue, bevel=0.006)
    weapon.add_cyl((sx * 0.108, 0.44, wz + 0.010), 0.040, 0.034, 0.075, mat_dark, rot=(math.pi/2, 0, 0), segs=14)
    weapon.add_cyl((sx * 0.108, 0.48, wz + 0.010), 0.028, 0.023, 0.025, mat_cyan, rot=(math.pi/2, 0, 0), segs=14)

for hy in hoist_ys:
    for sx in (-1, 1):
        weapon.add_box((sx * 0.108, hy, wz + 0.070), (0.038, 0.048, 0.038), mat_dark, bevel=0.004)

for sx in (-1, 1):
    bx = sx * 0.108
    weapon.add_cyl_between((bx, 0.06, wz + 0.024), (bx, -0.78, wz + 0.024), 0.033, 0.027, mat_steel, segs=16)
    weapon.add_cyl_between((bx, 0.06, wz - 0.028), (bx, -0.72, wz - 0.028), 0.025, 0.020, mat_dark, segs=14)
    weapon.add_box((bx, -0.16, wz), (0.070, 0.36, 0.084), mat_steel, bevel=0.006)
    for cy in (-0.02, -0.14, -0.26, -0.44, -0.62):
        weapon.add_box((bx, cy, wz), (0.080, 0.034, 0.094), mat_white if cy == -0.26 else mat_dark, bevel=0.005)
    weapon.add_cyl((bx, -0.78, wz + 0.024), 0.033, 0.030, 0.082, mat_dark, rot=(math.pi/2, 0, 0), segs=14)
    weapon.add_cyl((bx, -0.825, wz + 0.024), 0.018, 0.018, 0.018, mat_pit, rot=(math.pi/2, 0, 0), segs=12)

weapon.add_box((0.0, -0.14, wz), (0.23, 0.072, 0.058), mat_steel, bevel=0.006)
weapon.add_box((0.0, -0.44, wz), (0.21, 0.044, 0.044), mat_dark, bevel=0.004)

weapon_obj = weapon.build(root)

# ============================================================
# 7. DELICATE TRANSLUCENT ELECTRIC-CYAN HOLOGRAPHIC CALIBRATION RINGS
# ============================================================
holo = PartBuilder("Holo_Calibration_Rings")

ring_specs = [
    (-0.24, 0.225, 0.007, 0.0045, 4, 0.28),
    (-0.24, 0.248, 0.004, 0.0035, 6, 0.70),
    ( 0.06, 0.235, 0.007, 0.0045, 4, 0.85),
    ( 0.34, 0.225, 0.006, 0.0040, 4, 0.18),
]
for ry, rad, wid, thk, narcs, ph in ring_specs:
    step = (2.0 * math.pi) / narcs
    for k in range(narcs):
        a0 = ph + k * step + 0.18
        a1 = ph + (k + 1) * step - 0.18
        holo.add_arc_strip((0.0, ry, wz), rad, wid, thk, a0, a1, (0, 0, 0), mat_holo, segs=10)

holo_obj = holo.build(root)

# ============================================================
# NORMALIZE SCALE TO EXACT STARSIM HEIGHT (1.38)
# ============================================================
OPAQUE_OBJS = [base_obj, towers_obj, bridge_obj, hoist_obj, booth_obj, arm_mounts_obj, weapon_obj] + ARM_MESH_OBJS
ALL_OBJS = OPAQUE_OBJS + [holo_obj]

bpy.context.view_layer.update()
min_z = min((o.matrix_world @ Vector(b)).z for o in OPAQUE_OBJS for b in o.bound_box)
max_z = max((o.matrix_world @ Vector(b)).z for o in OPAQUE_OBJS for b in o.bound_box)
cur_h = max_z - min_z
target_h = 1.38
scale_f = target_h / cur_h
for o in ALL_OBJS:
    o.location.z -= min_z
    o.scale = (scale_f, scale_f, scale_f)
bpy.ops.object.select_all(action='DESELECT')
for o in ALL_OBJS:
    o.select_set(True)
bpy.context.view_layer.objects.active = base_obj
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

# ============================================================
# SMART UV UNWRAP + 2K CYCLES EMIT PBR + NORMAL BAKE
# ============================================================
bpy.ops.object.select_all(action='DESELECT')
for o in OPAQUE_OBJS:
    o.select_set(True)
bpy.context.view_layer.objects.active = base_obj
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.005, area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
bpy.ops.object.mode_set(mode='OBJECT')

def bake_normal(out_path):
    img = bpy.data.images.new("BakeNormal", width=BAKE_RES, height=BAKE_RES, alpha=False)
    img.colorspace_settings.name = 'Non-Color'
    temp_nodes = []
    for mat in ALL_OPAQUE_MATS:
        nt = mat.node_tree
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = img
        nt.nodes.active = tex
        temp_nodes.append((mat, tex))
    scene.render.bake.use_selected_to_active = False
    scene.render.bake.margin = 6
    bpy.ops.object.select_all(action='DESELECT')
    for o in OPAQUE_OBJS:
        o.select_set(True)
    bpy.context.view_layer.objects.active = base_obj
    bpy.ops.object.bake(type='NORMAL')
    img.filepath_raw = out_path
    img.file_format = 'PNG'
    img.save()
    for mat, tex in temp_nodes:
        mat.node_tree.nodes.remove(tex)
    return img

def bake_emit_channel(img_name, out_path, colorspace, setup_fn):
    img = bpy.data.images.new(img_name, width=BAKE_RES, height=BAKE_RES, alpha=False)
    img.colorspace_settings.name = colorspace
    temp_nodes = []
    for mat in ALL_OPAQUE_MATS:
        nt = mat.node_tree
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = img
        nt.nodes.active = tex
        emit = nt.nodes.new('ShaderNodeEmission')
        out = [n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'][0]
        setup_fn(mat, nt, emit)
        nt.links.new(emit.outputs['Emission'], out.inputs['Surface'])
        temp_nodes.append((mat, tex, emit))
    scene.render.bake.use_selected_to_active = False
    scene.render.bake.margin = 6
    bpy.ops.object.select_all(action='DESELECT')
    for o in OPAQUE_OBJS:
        o.select_set(True)
    bpy.context.view_layer.objects.active = base_obj
    bpy.ops.object.bake(type='EMIT')
    img.filepath_raw = out_path
    img.file_format = 'PNG'
    img.save()
    for mat, tex, emit in temp_nodes:
        mat.node_tree.nodes.remove(tex)
        mat.node_tree.nodes.remove(emit)
    return img

def setup_albedo(mat, nt, emit):
    nt.links.new(nt.nodes[mat['_col_node']].outputs['Result'], emit.inputs['Color'])
    emit.inputs['Strength'].default_value = 1.0

def setup_rough(mat, nt, emit):
    nt.links.new(nt.nodes[mat['_rough_node']].outputs['Result'], emit.inputs['Color'])
    emit.inputs['Strength'].default_value = 1.0

def setup_metal(mat, nt, emit):
    mv = mat['_metal_val']
    emit.inputs['Color'].default_value = (mv, mv, mv, 1.0)
    emit.inputs['Strength'].default_value = 1.0

def setup_emissive(mat, nt, emit):
    er, es = mat['_emissive_rgb'], mat['_emissive_str']
    scale = min(1.0, es / 3.4) if es > 0 else 0.0
    emit.inputs['Color'].default_value = (er[0] * scale, er[1] * scale, er[2] * scale, 1.0)
    emit.inputs['Strength'].default_value = 1.0

albedo_path   = os.path.join(TEX_DIR, "albedo.png")
rough_path    = os.path.join(TEX_DIR, "rough.png")
metal_path    = os.path.join(TEX_DIR, "metal.png")
emissive_path = os.path.join(TEX_DIR, "emissive.png")
normal_path   = os.path.join(TEX_DIR, "normal.png")
orm_path      = os.path.join(TEX_DIR, "orm.png")

bake_normal(normal_path)
bake_emit_channel("BakeAlbedo", albedo_path, 'sRGB', setup_albedo)
bake_emit_channel("BakeRough", rough_path, 'Non-Color', setup_rough)
bake_emit_channel("BakeMetal", metal_path, 'Non-Color', setup_metal)
bake_emit_channel("BakeEmissive", emissive_path, 'sRGB', setup_emissive)

import numpy as np
from PIL import Image
r_im = np.array(Image.open(rough_path).convert('L'))
m_im = np.array(Image.open(metal_path).convert('L'))
orm = np.zeros((BAKE_RES, BAKE_RES, 3), dtype=np.uint8)
orm[:, :, 0] = 255
orm[:, :, 1] = r_im
orm[:, :, 2] = m_im
Image.fromarray(orm, 'RGB').save(orm_path)

baked_mat = bpy.data.materials.new("Vanguard_Strider_Gantry_PBR")
baked_mat.use_nodes = True
nt = baked_mat.node_tree
nt.nodes.clear()
out = nt.nodes.new('ShaderNodeOutputMaterial')
bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

img_alb = bpy.data.images.load(albedo_path); img_alb.colorspace_settings.name = 'sRGB'
t_alb = nt.nodes.new('ShaderNodeTexImage'); t_alb.image = img_alb
nt.links.new(t_alb.outputs['Color'], bsdf.inputs['Base Color'])

img_orm = bpy.data.images.load(orm_path); img_orm.colorspace_settings.name = 'Non-Color'
t_orm = nt.nodes.new('ShaderNodeTexImage'); t_orm.image = img_orm
sep = nt.nodes.new('ShaderNodeSeparateColor')
nt.links.new(t_orm.outputs['Color'], sep.inputs['Color'])
nt.links.new(sep.outputs['Green'], bsdf.inputs['Roughness'])
nt.links.new(sep.outputs['Blue'], bsdf.inputs['Metallic'])

img_nrm = bpy.data.images.load(normal_path); img_nrm.colorspace_settings.name = 'Non-Color'
t_nrm = nt.nodes.new('ShaderNodeTexImage'); t_nrm.image = img_nrm
nmap = nt.nodes.new('ShaderNodeNormalMap')
nmap.inputs['Strength'].default_value = 0.72
nt.links.new(t_nrm.outputs['Color'], nmap.inputs['Color'])
nt.links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])

img_emi = bpy.data.images.load(emissive_path); img_emi.colorspace_settings.name = 'sRGB'
t_emi = nt.nodes.new('ShaderNodeTexImage'); t_emi.image = img_emi
nt.links.new(t_emi.outputs['Color'], bsdf.inputs['Emission Color'])
bsdf.inputs['Emission Strength'].default_value = 3.2

for o in OPAQUE_OBJS:
    o.data.materials.clear()
    o.data.materials.append(baked_mat)

# ============================================================
# ASSEMBLE ARTICULATED HIERARCHY (GantryBridge_Lift + GantryArm_0..3)
# Done AFTER Cycles baking so UVs/normals stay 100% intact and idle pose is exact!
# ============================================================
EXTRA_EMPTY_OBJS = []

bridge_lift = bpy.data.objects.new("GantryBridge_Lift", None)
scene.collection.objects.link(bridge_lift)
bridge_lift.parent = root
bridge_lift.location = (0.0, 0.0, 0.0)
bridge_obj.parent = bridge_lift
EXTRA_EMPTY_OBJS.append(bridge_lift)

def repivot_mesh_object(obj, world_origin, parent_obj, parent_world_origin):
    for v in obj.data.vertices:
        v.co -= world_origin
    obj.data.update()
    obj.parent = parent_obj
    obj.location = world_origin - parent_world_origin

for idx, lower_obj, upper_obj, p0, p1, p3 in ARM_RECORDS:
    p0_n = Vector((p0.x * scale_f, p0.y * scale_f, (p0.z - min_z) * scale_f))
    p1_n = Vector((p1.x * scale_f, p1.y * scale_f, (p1.z - min_z) * scale_f))
    p3_n = Vector((p3.x * scale_f, p3.y * scale_f, (p3.z - min_z) * scale_f))

    repivot_mesh_object(lower_obj, p0_n, root, Vector((0.0, 0.0, 0.0)))
    repivot_mesh_object(upper_obj, p1_n, lower_obj, p0_n)

    tip_empty = bpy.data.objects.new(f"GantryArm_{idx}_Tip", None)
    scene.collection.objects.link(tip_empty)
    tip_empty.parent = upper_obj
    tip_empty.location = p3_n - p1_n
    EXTRA_EMPTY_OBJS.append(tip_empty)

bpy.context.view_layer.update()

bpy.ops.object.select_all(action='DESELECT')
root.select_set(True)
for o in ALL_OBJS:
    o.select_set(True)
for o in EXTRA_EMPTY_OBJS:
    o.select_set(True)

bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format='GLB',
    use_selection=True,
    export_apply=True,
    export_image_format='AUTO',
    export_texcoords=True,
    export_normals=True,
    export_materials='EXPORT',
)

fsize = os.path.getsize(OUT_GLB)
with open(OUT_GLB, 'rb') as f:
    magic, ver, length = struct.unpack('<III', f.read(12))
assert magic == 0x46546C67 and length == fsize, f"GLB header mismatch: {magic:#x} {length} != {fsize}"
print(f"EXPORTED OK: {OUT_GLB} ({fsize:,} bytes, header verified, scale_f={scale_f:.4f})")
