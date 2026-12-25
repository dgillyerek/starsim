import bpy, bmesh, math, os, sys, struct
from mathutils import Vector, Matrix, Euler

OUT_GLB = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "/workspace/vanguard-depot-match/work/vanguard_depot_v5.glb"
TEX_DIR = sys.argv[sys.argv.index("--") + 2] if "--" in sys.argv and len(sys.argv) > sys.argv.index("--") + 2 else "/workspace/vanguard-depot-match/work/tex_v5"
BAKE_RES = int(sys.argv[sys.argv.index("--") + 3]) if "--" in sys.argv and len(sys.argv) > sys.argv.index("--") + 3 else 2048
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---------------------------------------------------------------------------
# Procedural Material Library (Rich Multi-Scale Grime, Vertical Soot, Edge Wear)
# ---------------------------------------------------------------------------
def make_pbr_mat(name, base_rgb, dark_rgb, rough_base=0.54, rough_var=0.16, metal=0.0,
                 noise_scale=9.0, bump_str=0.10, streak_z=False, z_grime=0.0, ao_fac=0.38,
                 grunge_mix=0.48, emissive_rgb=(0,0,0), emissive_str=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    texc = nt.nodes.new('ShaderNodeTexCoord')

    # Broad mottled surface weathering
    n1 = nt.nodes.new('ShaderNodeTexNoise')
    n1.inputs['Scale'].default_value = noise_scale
    n1.inputs['Detail'].default_value = 10.0
    n1.inputs['Roughness'].default_value = 0.68
    nt.links.new(texc.outputs['Object'], n1.inputs['Vector'])

    # Vertical rain/soot streaking OR fine micro-pitting
    if streak_z:
        mp = nt.nodes.new('ShaderNodeMapping')
        mp.inputs['Scale'].default_value = (5.2, 5.2, 0.38)
        nt.links.new(texc.outputs['Object'], mp.inputs['Vector'])
        n2 = nt.nodes.new('ShaderNodeTexNoise')
        n2.inputs['Scale'].default_value = noise_scale * 1.45
        n2.inputs['Detail'].default_value = 9.0
        n2.inputs['Roughness'].default_value = 0.65
        nt.links.new(mp.outputs['Vector'], n2.inputs['Vector'])
    else:
        n2 = nt.nodes.new('ShaderNodeTexNoise')
        n2.inputs['Scale'].default_value = noise_scale * 3.4
        n2.inputs['Detail'].default_value = 7.0
        nt.links.new(texc.outputs['Object'], n2.inputs['Vector'])

    # Fine scratch / speckle layer
    n3 = nt.nodes.new('ShaderNodeTexNoise')
    n3.inputs['Scale'].default_value = noise_scale * 6.0
    n3.inputs['Detail'].default_value = 6.0
    n3.inputs['Roughness'].default_value = 0.72
    nt.links.new(texc.outputs['Object'], n3.inputs['Vector'])

    mix_12 = nt.nodes.new('ShaderNodeMix')
    mix_12.data_type = 'FLOAT'
    mix_12.inputs['Factor'].default_value = grunge_mix
    nt.links.new(n1.outputs['Fac'], mix_12.inputs['A'])
    nt.links.new(n2.outputs['Fac'], mix_12.inputs['B'])

    mix_n = nt.nodes.new('ShaderNodeMix')
    mix_n.data_type = 'FLOAT'
    mix_n.inputs['Factor'].default_value = 0.24
    nt.links.new(mix_12.outputs['Result'], mix_n.inputs['A'])
    nt.links.new(n3.outputs['Fac'], mix_n.inputs['B'])

    ao = nt.nodes.new('ShaderNodeAmbientOcclusion')
    ao.samples = 10
    ao.inputs['Distance'].default_value = 0.16

    base_mix = nt.nodes.new('ShaderNodeMix')
    base_mix.data_type = 'RGBA'
    base_mix.inputs['A'].default_value = (*dark_rgb, 1.0)
    base_mix.inputs['B'].default_value = (*base_rgb, 1.0)

    mr = nt.nodes.new('ShaderNodeMapRange')
    mr.inputs['From Min'].default_value = 0.33
    mr.inputs['From Max'].default_value = 0.68
    mr.inputs['To Min'].default_value = 0.12
    mr.inputs['To Max'].default_value = 0.97
    nt.links.new(mix_n.outputs['Result'], mr.inputs['Value'])
    nt.links.new(mr.outputs['Result'], base_mix.inputs['Factor'])

    pre_ao_sock = base_mix.outputs['Result']
    if z_grime > 0.0:
        sep_xyz = nt.nodes.new('ShaderNodeSeparateXYZ')
        nt.links.new(texc.outputs['Object'], sep_xyz.inputs['Vector'])
        z_map = nt.nodes.new('ShaderNodeMapRange')
        z_map.inputs['From Min'].default_value = 0.12
        z_map.inputs['From Max'].default_value = 0.68
        z_map.inputs['To Min'].default_value = 1.0 - z_grime
        z_map.inputs['To Max'].default_value = 1.0
        nt.links.new(sep_xyz.outputs['Z'], z_map.inputs['Value'])
        z_mul = nt.nodes.new('ShaderNodeMix')
        z_mul.data_type = 'RGBA'
        z_mul.blend_type = 'MULTIPLY'
        z_mul.inputs['Factor'].default_value = 1.0
        nt.links.new(pre_ao_sock, z_mul.inputs['A'])
        nt.links.new(z_map.outputs['Result'], z_mul.inputs['B'])
        pre_ao_sock = z_mul.outputs['Result']

    col_node = nt.nodes.new('ShaderNodeMix')
    col_node.data_type = 'RGBA'
    col_node.blend_type = 'MULTIPLY'
    col_node.name = 'COL_OUT'
    col_node.inputs['Factor'].default_value = ao_fac
    nt.links.new(pre_ao_sock, col_node.inputs['A'])
    nt.links.new(ao.outputs['Color'], col_node.inputs['B'])
    nt.links.new(col_node.outputs['Result'], bsdf.inputs['Base Color'])

    rough_node = nt.nodes.new('ShaderNodeMapRange')
    rough_node.name = 'ROUGH_OUT'
    rough_node.inputs['From Min'].default_value = 0.22
    rough_node.inputs['From Max'].default_value = 0.78
    rough_node.inputs['To Min'].default_value = max(0.06, rough_base - rough_var)
    rough_node.inputs['To Max'].default_value = min(0.98, rough_base + rough_var)
    nt.links.new(mix_n.outputs['Result'], rough_node.inputs['Value'])
    nt.links.new(rough_node.outputs['Result'], bsdf.inputs['Roughness'])

    bsdf.inputs['Metallic'].default_value = metal

    if bump_str > 0:
        bump = nt.nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = bump_str
        bump.inputs['Distance'].default_value = 0.012
        nt.links.new(mix_n.outputs['Result'], bump.inputs['Height'])
        nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])

    if emissive_str > 0:
        bsdf.inputs['Emission Color'].default_value = (*emissive_rgb, 1.0)
        bsdf.inputs['Emission Strength'].default_value = emissive_str

    mat['_col_node'] = col_node.name
    mat['_rough_node'] = rough_node.name
    mat['_metal_val'] = metal
    mat['_emissive_rgb'] = emissive_rgb
    mat['_emissive_str'] = emissive_str
    return mat

# Weathered warm-ivory ceramic, steel-cobalt, dark tactical gunmetal, hazard
MAT_CERAMIC     = make_pbr_mat("CeramicWhite",  (0.47, 0.47, 0.45), (0.145, 0.15, 0.158), rough_base=0.60, rough_var=0.18, metal=0.06, noise_scale=6.5, bump_str=0.16, streak_z=True, z_grime=0.40, ao_fac=0.40)
MAT_CERAMIC_LT  = make_pbr_mat("CeramicLight",  (0.52, 0.52, 0.50), (0.19, 0.195, 0.202), rough_base=0.54, rough_var=0.16, metal=0.08, noise_scale=7.5, bump_str=0.14, streak_z=True, z_grime=0.28, ao_fac=0.38)
MAT_CERAMIC_MD  = make_pbr_mat("CeramicMid",    (0.32, 0.33, 0.34), (0.14, 0.148, 0.155), rough_base=0.58, rough_var=0.14, metal=0.24, noise_scale=9.5, bump_str=0.11, streak_z=True, z_grime=0.26, ao_fac=0.38)
MAT_COBALT      = make_pbr_mat("CobaltBlue",    (0.085, 0.17, 0.33), (0.032, 0.065, 0.14), rough_base=0.52, rough_var=0.14, metal=0.18, noise_scale=8.5, bump_str=0.10, streak_z=True, z_grime=0.32, ao_fac=0.38)
MAT_GUNMETAL    = make_pbr_mat("Gunmetal",      (0.16, 0.17, 0.18), (0.055, 0.060, 0.068), rough_base=0.54, rough_var=0.14, metal=0.54, noise_scale=11.0, bump_str=0.12, streak_z=True, z_grime=0.22, ao_fac=0.40)
MAT_DARK_STEEL  = make_pbr_mat("DarkSteel",     (0.075, 0.082, 0.090), (0.024, 0.027, 0.032), rough_base=0.58, rough_var=0.14, metal=0.62, noise_scale=13.0, bump_str=0.12, ao_fac=0.42)
MAT_CAP_STEEL   = make_pbr_mat("CapSteel",      (0.34, 0.36, 0.37), (0.12, 0.135, 0.145), rough_base=0.32, rough_var=0.10, metal=0.78, noise_scale=11.0, bump_str=0.06, ao_fac=0.32)
MAT_PLINTH      = make_pbr_mat("PlinthSlate",   (0.14, 0.148, 0.158), (0.050, 0.055, 0.062), rough_base=0.66, rough_var=0.14, metal=0.24, noise_scale=10.0, bump_str=0.14, ao_fac=0.42)
MAT_RAMP        = make_pbr_mat("RampMetal",     (0.175, 0.185, 0.195), (0.075, 0.080, 0.088), rough_base=0.58, rough_var=0.14, metal=0.38, noise_scale=12.0, bump_str=0.11, ao_fac=0.38)
MAT_HAZ_YEL     = make_pbr_mat("HazardYellow",  (0.56, 0.34, 0.04), (0.20, 0.115, 0.015), rough_base=0.50, rough_var=0.12, metal=0.16, noise_scale=12.0, bump_str=0.08, ao_fac=0.36)
MAT_HAZ_BLK     = make_pbr_mat("HazardBlack",   (0.050, 0.054, 0.060), (0.018, 0.020, 0.024), rough_base=0.56, rough_var=0.10, metal=0.28, noise_scale=14.0, bump_str=0.07, ao_fac=0.40)
MAT_AMBER_TRIM  = make_pbr_mat("AmberTrim",     (0.42, 0.25, 0.045), (0.14, 0.085, 0.018), rough_base=0.48, rough_var=0.12, metal=0.46, noise_scale=14.0, bump_str=0.09, ao_fac=0.36)
MAT_AMBER_GLOW  = make_pbr_mat("AmberBeacon",   (1.0, 0.74, 0.28),  (0.95, 0.54, 0.16), rough_base=0.16, rough_var=0.04, metal=0.0, noise_scale=8.0, bump_str=0.0, ao_fac=0.0, emissive_rgb=(1.0, 0.66, 0.20), emissive_str=4.2)

ALL_MATS = [MAT_CERAMIC, MAT_CERAMIC_LT, MAT_CERAMIC_MD, MAT_COBALT, MAT_GUNMETAL, MAT_DARK_STEEL,
            MAT_CAP_STEEL, MAT_PLINTH, MAT_RAMP, MAT_HAZ_YEL, MAT_HAZ_BLK, MAT_AMBER_TRIM, MAT_AMBER_GLOW]

I_CER = 0; I_CERL = 1; I_CERM = 2; I_COB = 3; I_GUN = 4; I_DST = 5; I_CAP = 6
I_PLI = 7; I_RMP = 8; I_HYEL = 9; I_HBLK = 10; I_AMB = 11; I_GLO = 12

# ---------------------------------------------------------------------------
# Geometry Helpers
# ---------------------------------------------------------------------------
def add_box(bm, center, size, mat_idx=0, bevel=0.0, segs=2, rot_euler=(0,0,0)):
    b2 = bmesh.new()
    bmesh.ops.create_cube(b2, size=1.0)
    bmesh.ops.scale(b2, vec=size, verts=b2.verts)
    if bevel > 0.0:
        bmesh.ops.bevel(b2, geom=list(b2.edges), offset=bevel, segments=segs, affect='EDGES', clamp_overlap=True)
    if any(abs(a) > 1e-6 for a in rot_euler):
        rot_m = Euler(rot_euler, 'XYZ').to_matrix().to_4x4()
        bmesh.ops.transform(b2, matrix=rot_m, verts=b2.verts)
    bmesh.ops.translate(b2, vec=center, verts=b2.verts)
    for f in b2.faces:
        f.material_index = mat_idx
        f.smooth = True if bevel > 0.008 else False
    vmap = {v: bm.verts.new(v.co) for v in b2.verts}
    for f in b2.faces:
        try:
            nf = bm.faces.new([vmap[v] for v in f.verts])
            nf.material_index = f.material_index
            nf.smooth = f.smooth
        except ValueError:
            pass
    b2.free()

def add_hazard_panel(bm, center, width, height, depth, face='x+', n_stripes=3, flip=False):
    cx, cy, cz = center
    sign_u = -1.0 if flip else 1.0
    if face in ('x+', 'x-'):
        s = 1.0 if face == 'x+' else -1.0
        add_box(bm, (cx, cy, cz), (depth, width, height), mat_idx=I_HBLK, bevel=0.003)
        step = (width + height) / (n_stripes * 2.0)
        hw, hh = width * 0.47, height * 0.47
        x0 = cx + s * (depth * 0.46)
        x1 = cx + s * (depth * 0.56 + 0.004)
        for k in range(-n_stripes, n_stripes + 1):
            c0 = k * step * 2.0 - step * 0.46
            c1 = k * step * 2.0 + step * 0.46
            poly = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
            for sign, bound in [(1.0, c0), (-1.0, -c1)]:
                out = []
                for i in range(len(poly)):
                    p1 = poly[i]; p2 = poly[(i+1) % len(poly)]
                    v1 = sign * (sign_u * p1[0] + p1[1]) - bound
                    v2 = sign * (sign_u * p2[0] + p2[1]) - bound
                    if v1 >= 0:
                        out.append(p1)
                        if v2 < 0:
                            t = v1 / (v1 - v2)
                            out.append((p1[0] + t*(p2[0]-p1[0]), p1[1] + t*(p2[1]-p1[1])))
                    elif v2 >= 0:
                        t = v1 / (v1 - v2)
                        out.append((p1[0] + t*(p2[0]-p1[0]), p1[1] + t*(p2[1]-p1[1])))
                poly = out
            if len(poly) >= 3:
                b2 = bmesh.new()
                vs0 = [b2.verts.new((x0, cy + u, cz + v)) for u, v in poly]
                vs1 = [b2.verts.new((x1, cy + u, cz + v)) for u, v in poly]
                b2.faces.new(vs1)
                b2.faces.new(list(reversed(vs0)))
                m = len(poly)
                for i in range(m):
                    j = (i+1) % m
                    b2.faces.new([vs0[i], vs0[j], vs1[j], vs1[i]])
                bmesh.ops.recalc_face_normals(b2, faces=b2.faces)
                vmap = {v: bm.verts.new(v.co) for v in b2.verts}
                for f in b2.faces:
                    try:
                        nf = bm.faces.new([vmap[v] for v in f.verts])
                        nf.material_index = I_HYEL
                        nf.smooth = False
                    except ValueError:
                        pass
                b2.free()
    else:
        s = 1.0 if face == 'y+' else -1.0
        add_box(bm, (cx, cy, cz), (width, depth, height), mat_idx=I_HBLK, bevel=0.003)
        step = (width + height) / (n_stripes * 2.0)
        hw, hh = width * 0.47, height * 0.47
        y0 = cy + s * (depth * 0.46)
        y1 = cy + s * (depth * 0.56 + 0.004)
        for k in range(-n_stripes, n_stripes + 1):
            c0 = k * step * 2.0 - step * 0.46
            c1 = k * step * 2.0 + step * 0.46
            poly = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
            for sign, bound in [(1.0, c0), (-1.0, -c1)]:
                out = []
                for i in range(len(poly)):
                    p1 = poly[i]; p2 = poly[(i+1) % len(poly)]
                    v1 = sign * (sign_u * p1[0] + p1[1]) - bound
                    v2 = sign * (sign_u * p2[0] + p2[1]) - bound
                    if v1 >= 0:
                        out.append(p1)
                        if v2 < 0:
                            t = v1 / (v1 - v2)
                            out.append((p1[0] + t*(p2[0]-p1[0]), p1[1] + t*(p2[1]-p1[1])))
                    elif v2 >= 0:
                        t = v1 / (v1 - v2)
                        out.append((p1[0] + t*(p2[0]-p1[0]), p1[1] + t*(p2[1]-p1[1])))
                poly = out
            if len(poly) >= 3:
                b2 = bmesh.new()
                vs0 = [b2.verts.new((cx + u, y0, cz + v)) for u, v in poly]
                vs1 = [b2.verts.new((cx + u, y1, cz + v)) for u, v in poly]
                b2.faces.new(vs1)
                b2.faces.new(list(reversed(vs0)))
                m = len(poly)
                for i in range(m):
                    j = (i+1) % m
                    b2.faces.new([vs0[i], vs0[j], vs1[j], vs1[i]])
                bmesh.ops.recalc_face_normals(b2, faces=b2.faces)
                vmap = {v: bm.verts.new(v.co) for v in b2.verts}
                for f in b2.faces:
                    try:
                        nf = bm.faces.new([vmap[v] for v in f.verts])
                        nf.material_index = I_HYEL
                        nf.smooth = False
                    except ValueError:
                        pass
                b2.free()

def add_rounded_slab(bm, cx, cy, z0, z1, wx, wy, corner_r=0.14, segs=6, top_bevel=0.018, mat_idx=0):
    hx, hy = wx * 0.5, wy * 0.5
    r = min(corner_r, hx * 0.45, hy * 0.45)
    pts = []
    corners = [
        (cx + hx - r, cy + hy - r, 0.0),
        (cx - hx + r, cy + hy - r, math.pi * 0.5),
        (cx - hx + r, cy - hy + r, math.pi),
        (cx + hx - r, cy - hy + r, math.pi * 1.5),
    ]
    for ccx, ccy, ang0 in corners:
        for i in range(segs + 1):
            a = ang0 + (math.pi * 0.5) * (i / segs)
            pts.append((ccx + r * math.cos(a), ccy + r * math.sin(a)))
    n = len(pts)
    b2 = bmesh.new()
    bot_v = [b2.verts.new((px, py, z0)) for px, py in pts]
    if top_bevel > 0.002 and (z1 - z0) > top_bevel * 1.5:
        mid_v = [b2.verts.new((px, py, z1 - top_bevel)) for px, py in pts]
        top_v = []
        for px, py in pts:
            dx, dy = px - cx, py - cy
            L = max(math.hypot(dx, dy), 1e-6)
            top_v.append(b2.verts.new((px - (dx/L)*top_bevel*0.9, py - (dy/L)*top_bevel*0.9, z1)))
        for i in range(n):
            j = (i + 1) % n
            b2.faces.new([bot_v[i], bot_v[j], mid_v[j], mid_v[i]])
            b2.faces.new([mid_v[i], mid_v[j], top_v[j], top_v[i]])
        b2.faces.new(top_v)
        b2.faces.new(list(reversed(bot_v)))
    else:
        top_v = [b2.verts.new((px, py, z1)) for px, py in pts]
        for i in range(n):
            j = (i + 1) % n
            b2.faces.new([bot_v[i], bot_v[j], top_v[j], top_v[i]])
        b2.faces.new(top_v)
        b2.faces.new(list(reversed(bot_v)))
    bmesh.ops.recalc_face_normals(b2, faces=b2.faces)
    vmap = {v: bm.verts.new(v.co) for v in b2.verts}
    for f in b2.faces:
        try:
            nf = bm.faces.new([vmap[v] for v in f.verts])
            nf.material_index = mat_idx
            nf.smooth = False
        except ValueError:
            pass
    b2.free()

def add_wedge_ramp(bm, cx, y_back, y_front, z_bot, z_top, width, mat_idx=0):
    hw = width * 0.5
    b2 = bmesh.new()
    v0 = b2.verts.new((cx - hw, y_back,  z_bot))
    v1 = b2.verts.new((cx + hw, y_back,  z_bot))
    v2 = b2.verts.new((cx + hw, y_front, z_bot))
    v3 = b2.verts.new((cx - hw, y_front, z_bot))
    v4 = b2.verts.new((cx - hw, y_back,  z_top))
    v5 = b2.verts.new((cx + hw, y_back,  z_top))
    v6 = b2.verts.new((cx + hw, y_front, z_bot + 0.015))
    v7 = b2.verts.new((cx - hw, y_front, z_bot + 0.015))
    b2.faces.new([v4, v5, v6, v7])
    b2.faces.new([v0, v3, v2, v1])
    b2.faces.new([v0, v1, v5, v4])
    b2.faces.new([v3, v7, v6, v2])
    b2.faces.new([v0, v4, v7, v3])
    b2.faces.new([v1, v2, v6, v5])
    bmesh.ops.recalc_face_normals(b2, faces=b2.faces)
    vmap = {v: bm.verts.new(v.co) for v in b2.verts}
    for f in b2.faces:
        nf = bm.faces.new([vmap[v] for v in f.verts])
        nf.material_index = mat_idx
        nf.smooth = False
    b2.free()

def finish_mesh(bm, name):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    for m in ALL_MATS:
        obj.data.materials.append(m)
    return obj

# ===========================================================================
# 1. FOUNDATION PLINTH + WEATHERED STEEL LOADING RAMP + DECK DETAILS
# ===========================================================================
bm_base = bmesh.new()
add_rounded_slab(bm_base, 0, 0, 0.0, 0.095, 2.02, 2.02, corner_r=0.18, segs=6, top_bevel=0.025, mat_idx=I_PLI)
add_rounded_slab(bm_base, 0, 0, 0.092, 0.118, 1.86, 1.86, corner_r=0.14, segs=6, top_bevel=0.010, mat_idx=I_GUN)
# Transverse deck grate strips along +X walkway between Crate 3 and Crate 4
for yy in (-0.10, 0.02, 0.14, 0.26):
    add_box(bm_base, (0.85, yy, 0.119), (0.16, 0.014, 0.005), mat_idx=I_DST)
# Subtle weathered amber-rust curb accent strips (flush, industrial, NO bright yellow floor sticker!)
add_box(bm_base, (0.935, 0.08, 0.103), (0.012, 0.58, 0.009), mat_idx=I_AMB, bevel=0.002)
add_box(bm_base, (0.64, -0.935, 0.103), (0.32, 0.012, 0.009), mat_idx=I_AMB, bevel=0.002)
add_box(bm_base, (0.86, -0.82, 0.117), (0.016, 0.16, 0.006), mat_idx=I_AMB, bevel=0.002)

# Clean weathered steel Loading Ramp on -Y face
add_wedge_ramp(bm_base, -0.02, -0.94, -1.19, 0.0, 0.116, 0.54, mat_idx=I_RMP)
for sx in (-0.295, 0.255):
    add_wedge_ramp(bm_base, sx, -0.94, -1.185, 0.0, 0.128, 0.026, mat_idx=I_GUN)
add_box(bm_base, (-0.02, -0.84, 0.116), (0.56, 0.24, 0.012), mat_idx=I_RMP, bevel=0.004)
# Subtle dark recessed threshold groove between ramp and deck
add_box(bm_base, (-0.02, -0.94, 0.119), (0.52, 0.010, 0.006), mat_idx=I_DST)

obj_base = finish_mesh(bm_base, "foundation_plinth")

# ===========================================================================
# 2. MAIN ARMORED VAULT HULL (1.58 x 1.58, z=0.12..1.05)
# ===========================================================================
bm_hull = bmesh.new()

# Dark recessed lower armored skirt collar: z=0.12..0.28
add_box(bm_hull, (0, 0, 0.20), (1.54, 1.54, 0.16), mat_idx=I_DST, bevel=0.038, segs=2)
# Flush lower corner guards with subtle warm-amber lower edge trim
for sx in (-1, 1):
    for sy in (-1, 1):
        add_box(bm_hull, (sx * 0.685, sy * 0.685, 0.205), (0.135, 0.135, 0.15), mat_idx=I_GUN, bevel=0.022, segs=2)
        add_box(bm_hull, (sx * 0.695, sy * 0.695, 0.162), (0.122, 0.122, 0.022), mat_idx=I_AMB, bevel=0.005)

# Main ceramic-white armored cube: 1.58 x 1.58, z=0.25..1.05
add_box(bm_hull, (0, 0, 0.65), (1.58, 1.58, 0.80), mat_idx=I_CER, bevel=0.088, segs=4)

# Tightly fitted beveled ceramic roof panels + subtle longitudinal stiffener ribs
for ry in (-0.42, 0.0, 0.42):
    add_box(bm_hull, (0.0, ry, 1.049), (0.436, 0.412, 0.009), mat_idx=I_CERL, bevel=0.003, segs=2)
    for sx in (-1, 1):
        add_box(bm_hull, (sx * 0.585, ry, 1.048), (0.278, 0.412, 0.008), mat_idx=I_CER, bevel=0.003, segs=2)
# Subtle roof armor tie-down brackets & low hatch seams along center strip
for ry in (-0.21, 0.21):
    add_box(bm_hull, (0.0, ry, 1.054), (0.36, 0.012, 0.006), mat_idx=I_GUN)
for sx in (-1, 1):
    add_box(bm_hull, (sx * 0.56, 0.0, 1.054), (0.016, 1.18, 0.006), mat_idx=I_CERM, bevel=0.002)

# Tightly fitted beveled ceramic wall panels
for sy in (-1, 1):
    for sx in (-1, 1):
        add_box(bm_hull, (sx * 0.595, sy * 0.788, 0.73), (0.28, 0.009, 0.46), mat_idx=I_CERL, bevel=0.003, segs=2)
        add_box(bm_hull, (sx * 0.595, sy * 0.788, 0.39), (0.28, 0.009, 0.21), mat_idx=I_CER, bevel=0.003, segs=2)
    # Center upper bulkhead overhanging the loading bay with crisp horizontal mechanical seam + bolt strips
    add_box(bm_hull, (0.0, sy * 0.790, 0.79), (0.435, 0.012, 0.38), mat_idx=I_CERL, bevel=0.005, segs=2)
    add_box(bm_hull, (0.0, sy * 0.796, 0.75), (0.40, 0.006, 0.012), mat_idx=I_GUN)
    for bx in (-0.16, 0.16):
        add_box(bm_hull, (bx, sy * 0.796, 0.85), (0.022, 0.008, 0.055), mat_idx=I_GUN, bevel=0.002)

for sx in (-1, 1):
    # Upper armor panels above the horizontal cobalt band
    for cy_p, wy_p in [(-0.48, 0.35), (-0.09, 0.41), (0.25, 0.24), (0.64, 0.19)]:
        add_box(bm_hull, (sx * 0.788, cy_p, 0.83), (0.009, wy_p, 0.29), mat_idx=I_CERL, bevel=0.003, segs=2)
    # Subtle stepped horizontal trim ledge just above the horizontal cobalt band
    add_box(bm_hull, (sx * 0.793, -0.04, 0.69), (0.010, 1.12, 0.016), mat_idx=I_CERM, bevel=0.002)
    # Lower armor panels below the horizontal cobalt band
    for cy_p, wy_p in [(-0.48, 0.35), (-0.06, 0.46), (0.64, 0.19)]:
        add_box(bm_hull, (sx * 0.788, cy_p, 0.42), (0.009, wy_p, 0.24), mat_idx=I_CER, bevel=0.003, segs=2)

# Sleek FLUSH Brushed-Steel Upper Corner Armor Helmets (tucked cleanly into corner — ZERO mushroom bumps!)
for sx in (-1, 1):
    for sy in (-1, 1):
        # Flush corner steel armor wrap right above the hazard plates, NEVER protruding above roof!
        add_box(bm_hull, (sx * 0.678, sy * 0.678, 0.955), (0.150, 0.150, 0.095), mat_idx=I_CAP, bevel=0.042, segs=3)
        # Crisp 45-deg diagonal yellow-black hazard chevron plates on BOTH faces directly below cap
        add_hazard_panel(bm_hull, (sx * 0.790, sy * 0.670, 0.882), width=0.148, height=0.130, depth=0.014,
                         face=('x+' if sx > 0 else 'x-'), n_stripes=3, flip=(sx*sy > 0))
        add_hazard_panel(bm_hull, (sx * 0.670, sy * 0.790, 0.882), width=0.148, height=0.130, depth=0.014,
                         face=('y+' if sy > 0 else 'y-'), n_stripes=3, flip=(sx*sy < 0))

# Front-left (-Y) Loading Bay / Recessed Blast Door
add_box(bm_hull, (0.0, -0.786, 0.35), (0.48, 0.052, 0.44), mat_idx=I_GUN, bevel=0.010)
add_box(bm_hull, (0.0, -0.794, 0.31), (0.38, 0.052, 0.38), mat_idx=I_DST)
for rx in (-0.125, -0.042, 0.042, 0.125):
    add_box(bm_hull, (rx, -0.808, 0.30), (0.032, 0.028, 0.34), mat_idx=I_GUN, bevel=0.004)
add_box(bm_hull, (0.0, -0.796, 0.56), (0.48, 0.046, 0.044), mat_idx=I_CERL, bevel=0.008)

# Front-right (+X) & Back-left (-X) Lower Recessed Utility Bay with Diagonal Hazard Accent
for sx in (-1, 1):
    add_box(bm_hull, (sx * 0.786, 0.06, 0.27), (0.034, 0.56, 0.24), mat_idx=I_DST, bevel=0.005)
    add_hazard_panel(bm_hull, (sx * 0.792, 0.22, 0.25), width=0.22, height=0.15, depth=0.014,
                     face=('x+' if sx > 0 else 'x-'), n_stripes=3)
    # Small dark vent louvers on upper right of +X wall
    add_box(bm_hull, (sx * 0.793, 0.63, 0.80), (0.014, 0.068, 0.072), mat_idx=I_DST, bevel=0.003)

# Back-right (+Y) Secondary Maintenance Bay
add_box(bm_hull, (0.0, 0.786, 0.34), (0.44, 0.040, 0.40), mat_idx=I_GUN, bevel=0.008)
add_box(bm_hull, (0.0, 0.794, 0.31), (0.34, 0.040, 0.34), mat_idx=I_DST)

obj_hull = finish_mesh(bm_hull, "vault_hull")

# ===========================================================================
# 3. COBALT-BLUE STRUCTURAL STRAPS (Flush, wide, weathered steel-cobalt!)
# ===========================================================================
bm_cobalt = bmesh.new()

for cx in (-0.335, 0.335):
    add_box(bm_cobalt, (cx, -0.792, 0.58), (0.20, 0.020, 0.90), mat_idx=I_COB, bevel=0.008, segs=2)
    add_box(bm_cobalt, (cx,  0.792, 0.58), (0.20, 0.020, 0.90), mat_idx=I_COB, bevel=0.008, segs=2)
    add_box(bm_cobalt, (cx,  0.0,   1.053), (0.20, 1.55, 0.018), mat_idx=I_COB, bevel=0.008, segs=2)
    for sy in (-1, 1):
        add_box(bm_cobalt, (cx, sy * 0.752, 1.012), (0.20, 0.096, 0.096), mat_idx=I_COB, bevel=0.032, segs=3)

# Side faces (+X front-right and -X back-left): horizontal mid-wall blue band + vertical rib
for sx in (-1, 1):
    add_box(bm_cobalt, (sx * 0.792, -0.04, 0.60), (0.018, 1.14, 0.145), mat_idx=I_COB, bevel=0.006, segs=2)
    add_box(bm_cobalt, (sx * 0.801, -0.04, 0.60), (0.005, 1.10, 0.010), mat_idx=I_DST)
    add_box(bm_cobalt, (sx * 0.792,  0.47, 0.58), (0.020, 0.150, 0.90), mat_idx=I_COB, bevel=0.008, segs=2)
    add_box(bm_cobalt, (sx * 0.752,  0.47, 1.012), (0.096, 0.150, 0.096), mat_idx=I_COB, bevel=0.030, segs=3)

obj_cobalt = finish_mesh(bm_cobalt, "cobalt_straps")

# ===========================================================================
# 4. EXTERNAL ARMORED SUPPLY CRATES (Matched dark/light contrast & bold vertical ribs!)
# ===========================================================================
bm_crates = bmesh.new()

def add_crate(bm, cx, cy, z0, wx, wy, h, top_mat=I_GUN, body_mat=I_DST, hazard_faces=(), amber_trim=False, ribs_axis='x'):
    # Main ribbed lower body
    add_box(bm, (cx, cy, z0 + h * 0.43), (wx, wy, h * 0.86), mat_idx=body_mat, bevel=0.014, segs=2)
    # Crisp beveled top armored lid
    add_box(bm, (cx, cy, z0 + h * 0.86), (wx * 0.96, wy * 0.96, h * 0.24), mat_idx=top_mat, bevel=0.016, segs=2)
    # Two horizontal strapping bands
    add_box(bm, (cx, cy, z0 + h * 0.48), (wx + 0.012, wy + 0.012, h * 0.075), mat_idx=I_DST, bevel=0.003)
    add_box(bm, (cx, cy, z0 + h * 0.22), (wx + 0.010, wy + 0.010, h * 0.055), mat_idx=I_DST, bevel=0.003)
    # 3 bold vertical reinforcement ribs running up walls and across top lid!
    if ribs_axis == 'x':
        for t in (-0.30, 0.0, 0.30):
            add_box(bm, (cx + wx * t, cy, z0 + h * 0.51), (0.018, wy + 0.014, h * 0.97), mat_idx=I_DST, bevel=0.003)
    else:
        for t in (-0.30, 0.0, 0.30):
            add_box(bm, (cx, cy + wy * t, z0 + h * 0.51), (wx + 0.014, 0.018, h * 0.97), mat_idx=I_DST, bevel=0.003)
    if amber_trim:
        add_box(bm, (cx, cy, z0 + h * 0.74), (wx + 0.008, wy + 0.008, 0.014), mat_idx=I_AMB, bevel=0.002)
    for hf in hazard_faces:
        if hf == 'x+':
            add_hazard_panel(bm, (cx + wx * 0.502, cy, z0 + h * 0.36), width=wy * 0.80, height=h * 0.54, depth=0.012, face='x+', n_stripes=3)
        elif hf == 'y-':
            add_hazard_panel(bm, (cx, cy - wy * 0.502, z0 + h * 0.36), width=wx * 0.80, height=h * 0.54, depth=0.012, face='y-', n_stripes=3)

# Crate 1: Front-left outer (-X, -Y) dark weathered gunmetal stacked ribbed crate
add_crate(bm_crates, -0.66, -0.81, 0.118, 0.36, 0.26, 0.44, top_mat=I_GUN, body_mat=I_DST, ribs_axis='x')

# Crate 2: Front-center-left (+X, -Y) beside ramp — medium-light ribbed ceramic-slate supply crate with amber edge trim!
add_crate(bm_crates,  0.52, -0.82, 0.118, 0.36, 0.28, 0.44, top_mat=I_CERM, body_mat=I_GUN, amber_trim=True, ribs_axis='x')

# Crate 3: Front-right near-corner (+X, near -Y) compact dark gunmetal beveled crate with subtle amber top trim
add_crate(bm_crates,  0.83, -0.30, 0.118, 0.26, 0.32, 0.34, top_mat=I_GUN, body_mat=I_DST, amber_trim=True, ribs_axis='y')

# Crate 4: Front-right far-corner (+X, near +Y) tall dark gunmetal crate with framed diagonal hazard stripes!
add_crate(bm_crates,  0.83,  0.56, 0.118, 0.28, 0.38, 0.46, top_mat=I_GUN, body_mat=I_DST, hazard_faces=('x+', 'y-'), ribs_axis='y')

# Back-side crates for full 360-deg RTS completeness
add_crate(bm_crates, -0.83,  0.46, 0.118, 0.26, 0.34, 0.38, top_mat=I_GUN, body_mat=I_DST, ribs_axis='y')
add_crate(bm_crates, -0.52,  0.83, 0.118, 0.32, 0.26, 0.36, top_mat=I_GUN, body_mat=I_DST, ribs_axis='x')
add_crate(bm_crates,  0.52,  0.83, 0.118, 0.32, 0.26, 0.38, top_mat=I_CERM, body_mat=I_GUN, amber_trim=True, ribs_axis='x')

obj_crates = finish_mesh(bm_crates, "cargo_crates")

# ===========================================================================
# 5. ROOF CORNER BEACONS (Back, Left, Right corners ONLY — glowing warm amber!)
# ===========================================================================
bm_beacons = bmesh.new()
for sx, sy in [(-1, 1), (1, 1), (-1, -1)]:
    bx, by = sx * 0.69, sy * 0.69
    add_box(bm_beacons, (bx, by, 1.050), (0.054, 0.054, 0.016), mat_idx=I_GUN, bevel=0.005)
    add_box(bm_beacons, (bx, by, 1.072), (0.024, 0.024, 0.032), mat_idx=I_GLO, bevel=0.008, segs=2)

# Tiny glowing amber pip on Crate 4's upper front-right corner
add_box(bm_beacons, (0.97, 0.56, 0.44), (0.014, 0.018, 0.016), mat_idx=I_GLO, bevel=0.003)

# Subtle low-profile roof tie-down clamps along the blue straps
for cx in (-0.335, 0.335):
    for ry in (-0.38, 0.38):
        add_box(bm_beacons, (cx, ry, 1.062), (0.205, 0.030, 0.008), mat_idx=I_GUN, bevel=0.002)

obj_beacons = finish_mesh(bm_beacons, "roof_beacons")

MESH_OBJS = [obj_base, obj_hull, obj_cobalt, obj_crates, obj_beacons]

# ===========================================================================
# Normalize Scale: max horizontal extent = 2.0, min_z = 0.0
# ===========================================================================
all_pts = []
for obj in MESH_OBJS:
    for v in obj.data.vertices:
        all_pts.append(obj.matrix_world @ v.co)
min_x = min(p.x for p in all_pts); max_x = max(p.x for p in all_pts)
min_y = min(p.y for p in all_pts); max_y = max(p.y for p in all_pts)
min_z = min(p.z for p in all_pts); max_z = max(p.z for p in all_pts)
cx = 0.5 * (min_x + max_x)
cy = 0.5 * (min_y + max_y)
ext_xy = max(max_x - min_x, max_y - min_y)
scale_f = 2.0 / ext_xy

root = bpy.data.objects.new("vanguard_supply_depot", None)
scene.collection.objects.link(root)

for obj in MESH_OBJS:
    for v in obj.data.vertices:
        v.co.x = (v.co.x - cx) * scale_f
        v.co.y = (v.co.y - cy) * scale_f
        v.co.z = (v.co.z - min_z) * scale_f
    obj.data.update()
    obj.parent = root

print(f"Normalized depot: scale_f={scale_f:.4f}, ext_xy={(ext_xy*scale_f):.3f}, height={(max_z-min_z)*scale_f:.4f}")

# ===========================================================================
# Smart UV Project + 2K Cycles EMIT + AO + NORMAL Bake
# ===========================================================================
bpy.ops.object.select_all(action='DESELECT')
for obj in MESH_OBJS:
    obj.select_set(True)
bpy.context.view_layer.objects.active = obj_hull
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.006, area_weight=0.0, correct_aspect=True, scale_to_bounds=False)
bpy.ops.object.mode_set(mode='OBJECT')

scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 24
scene.cycles.use_denoising = False
scene.render.bake.use_selected_to_active = False
scene.render.bake.margin = 6

def bake_type(img_name, out_path, btype, colorspace='Non-Color'):
    img = bpy.data.images.new(img_name, width=BAKE_RES, height=BAKE_RES, alpha=False)
    img.colorspace_settings.name = colorspace
    temp = []
    for mat in ALL_MATS:
        nt = mat.node_tree
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = img
        nt.nodes.active = tex
        temp.append((mat, tex))
    bpy.ops.object.select_all(action='DESELECT')
    for obj in MESH_OBJS:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = obj_hull
    bpy.ops.object.bake(type=btype)
    img.filepath_raw = out_path
    img.file_format = 'PNG'
    img.save()
    for mat, tex in temp:
        mat.node_tree.nodes.remove(tex)
    return img

def bake_emit_channel(img_name, out_path, colorspace, setup_fn):
    img = bpy.data.images.new(img_name, width=BAKE_RES, height=BAKE_RES, alpha=False)
    img.colorspace_settings.name = colorspace
    temp = []
    for mat in ALL_MATS:
        nt = mat.node_tree
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = img
        nt.nodes.active = tex
        emit = nt.nodes.new('ShaderNodeEmission')
        out = [n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'][0]
        setup_fn(mat, nt, emit)
        nt.links.new(emit.outputs['Emission'], out.inputs['Surface'])
        temp.append((mat, tex, emit))
    bpy.ops.object.select_all(action='DESELECT')
    for obj in MESH_OBJS:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = obj_hull
    bpy.ops.object.bake(type='EMIT')
    img.filepath_raw = out_path
    img.file_format = 'PNG'
    img.save()
    for mat, tex, emit in temp:
        nt = mat.node_tree
        nt.nodes.remove(tex)
        nt.nodes.remove(emit)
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
    scale = min(1.0, es / 4.2) if es > 0 else 0.0
    emit.inputs['Color'].default_value = (er[0] * scale, er[1] * scale, er[2] * scale, 1.0)
    emit.inputs['Strength'].default_value = 1.0

albedo_path   = os.path.join(TEX_DIR, "albedo.png")
rough_path    = os.path.join(TEX_DIR, "rough.png")
metal_path    = os.path.join(TEX_DIR, "metal.png")
emissive_path = os.path.join(TEX_DIR, "emissive.png")
normal_path   = os.path.join(TEX_DIR, "normal.png")
ao_path       = os.path.join(TEX_DIR, "ao.png")
orm_path      = os.path.join(TEX_DIR, "orm.png")

bake_type("BakeNormal", normal_path, 'NORMAL', 'Non-Color')
bake_type("BakeAO", ao_path, 'AO', 'Non-Color')
bake_emit_channel("BakeAlbedo", albedo_path, 'sRGB', setup_albedo)
bake_emit_channel("BakeRough", rough_path, 'Non-Color', setup_rough)
bake_emit_channel("BakeMetal", metal_path, 'Non-Color', setup_metal)
bake_emit_channel("BakeEmissive", emissive_path, 'sRGB', setup_emissive)

import numpy as np
from PIL import Image
ao_im = np.array(Image.open(ao_path).convert('L'))
r_im  = np.array(Image.open(rough_path).convert('L'))
m_im  = np.array(Image.open(metal_path).convert('L'))
orm = np.zeros((BAKE_RES, BAKE_RES, 3), dtype=np.uint8)
orm[:, :, 0] = ao_im
orm[:, :, 1] = r_im
orm[:, :, 2] = m_im
Image.fromarray(orm, 'RGB').save(orm_path)

alb_im = np.array(Image.open(albedo_path).convert('RGB'), dtype=np.float32)
ao_f = (ao_im.astype(np.float32) / 255.0)[:, :, None]
alb_grounded = np.clip(alb_im * (0.76 + 0.24 * ao_f), 0, 255).astype(np.uint8)
Image.fromarray(alb_grounded, 'RGB').save(albedo_path)

baked_mat = bpy.data.materials.new("Vanguard_Supply_Depot_PBR")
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
nmap.inputs['Strength'].default_value = 0.88
nt.links.new(t_nrm.outputs['Color'], nmap.inputs['Color'])
nt.links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])

img_emi = bpy.data.images.load(emissive_path); img_emi.colorspace_settings.name = 'sRGB'
t_emi = nt.nodes.new('ShaderNodeTexImage'); t_emi.image = img_emi
nt.links.new(t_emi.outputs['Color'], bsdf.inputs['Emission Color'])
bsdf.inputs['Emission Strength'].default_value = 3.6

for obj in MESH_OBJS:
    obj.data.materials.clear()
    obj.data.materials.append(baked_mat)

bpy.ops.object.select_all(action='DESELECT')
root.select_set(True)
for obj in MESH_OBJS:
    obj.select_set(True)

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
print(f"EXPORTED OK: {OUT_GLB} ({fsize:,} bytes, header verified, height={(max_z-min_z)*scale_f:.4f})")
