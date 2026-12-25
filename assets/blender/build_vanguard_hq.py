import bpy
import bmesh
import math
import os
import struct
from mathutils import Vector, Matrix, Euler

OUT_GLB = "/workspace/vanguard-hq-match/final/vanguard_hq_ares_lander.glb"
TEX_DIR = "/workspace/vanguard-hq-match/work/tex_v7"
BAKE_RES = 2048
BAKE_SAMPLES = 24
os.makedirs(TEX_DIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = BAKE_SAMPLES
scene.cycles.use_denoising = False

root = bpy.data.objects.new("vanguard_hq_ares_lander", None)
scene.collection.objects.link(root)

# -------------------------------------------------------------------------
# Geometry helpers
# -------------------------------------------------------------------------
def new_mesh_obj(name, bm, parent=root):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.parent = parent
    return obj

def add_box(bm, center, size, rot=(0, 0, 0), bevel=0.0, segs=1, mat_idx=0):
    m = Matrix.Translation(center) @ Euler(rot, 'XYZ').to_matrix().to_4x4() @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    verts = ret['verts']
    for f in {f for v in verts for f in v.link_faces}:
        f.material_index = mat_idx
    if bevel > 0:
        edges = list({e for v in verts for e in v.link_edges})
        res = bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=segs, affect='EDGES', clamp_overlap=True)
        for f in res.get('faces', []):
            f.material_index = mat_idx
    return verts

def add_framed_plate(bm, center, size, rot=(0, 0, 0), bevel=0.011, mat_plate=0, mat_frame=3, add_bolts=True, add_seam=False, add_louvers=False):
    add_box(bm, center, (size[0] + 0.024, size[1] * 0.65, size[2] + 0.024), rot=rot, bevel=0.004, mat_idx=mat_frame)
    rm = Euler(rot, 'XYZ').to_matrix()
    c_out = Vector(center) + rm @ Vector((0, size[1] * 0.28, 0))
    add_box(bm, c_out, size, rot=rot, bevel=bevel, mat_idx=mat_plate)
    if add_seam and size[0] > 0.20:
        add_box(bm, c_out + rm @ Vector((0, size[1] * 0.48, 0)), (size[0] * 0.84, 0.006, 0.009), rot=rot, mat_idx=mat_frame)
    if add_louvers and size[0] > 0.18 and size[2] > 0.20:
        for li in range(3):
            lp = c_out + rm @ Vector((0, size[1] * 0.50, -size[2] * 0.22 + li * 0.024))
            add_box(bm, lp, (size[0] * 0.45, 0.008, 0.010), rot=rot, mat_idx=mat_frame)
    if add_bolts and size[0] > 0.14 and size[2] > 0.14:
        for bx in (-1, 1):
            for bz in (-1, 1):
                bp = c_out + rm @ Vector((bx * (size[0] * 0.40), size[1] * 0.52, bz * (size[2] * 0.40)))
                add_box(bm, bp, (0.015, 0.008, 0.015), rot=rot, mat_idx=mat_frame)

def add_cyl(bm, center, r1, r2, depth, segs=20, rot=(0, 0, 0), cap=True, mat_idx=0):
    m = Matrix.Translation(center) @ Euler(rot, 'XYZ').to_matrix().to_4x4()
    ret = bmesh.ops.create_cone(bm, cap_ends=cap, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth, matrix=m)
    for f in {f for v in ret['verts'] for f in v.link_faces}:
        f.material_index = mat_idx
    return ret['verts']

def add_octa_prism(bm, z0, z1, rx0, ry0, ch0, rx1, ry1, ch1, mat_idx=0, cap_bot=True, cap_top=True):
    def ring(z, rx, ry, ch):
        pts = [
            ( rx - ch, -ry, z),
            ( rx, -ry + ch, z),
            ( rx,  ry - ch, z),
            ( rx - ch,  ry, z),
            (-rx + ch,  ry, z),
            (-rx,  ry - ch, z),
            (-rx, -ry + ch, z),
            (-rx + ch, -ry, z),
        ]
        return [bm.verts.new(p) for p in pts]
    v0 = ring(z0, rx0, ry0, ch0)
    v1 = ring(z1, rx1, ry1, ch1)
    n = len(v0)
    for i in range(n):
        f = bm.faces.new((v0[i], v0[(i+1)%n], v1[(i+1)%n], v1[i]))
        f.material_index = mat_idx
    if cap_bot:
        f = bm.faces.new(list(reversed(v0)))
        f.material_index = mat_idx
    if cap_top:
        f = bm.faces.new(v1)
        f.material_index = mat_idx
    return v0, v1

def add_strut(bm, p0, p1, r0, r1=None, segs=14, mat_idx=0):
    if r1 is None:
        r1 = r0
    v0, v1 = Vector(p0), Vector(p1)
    d = v1 - v0
    L = d.length
    if L < 1e-5:
        return
    q = Vector((0, 0, 1)).rotation_difference(d.normalized())
    m = Matrix.Translation((v0 + v1) * 0.5) @ q.to_matrix().to_4x4()
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=L, matrix=m)
    for f in {f for v in ret['verts'] for f in v.link_faces}:
        f.material_index = mat_idx

def add_box_between(bm, p0, p1, wx, wy, mat_idx=0, bevel=0.0):
    v0, v1 = Vector(p0), Vector(p1)
    d = v1 - v0
    L = d.length
    if L < 1e-5:
        return
    q = Vector((0, 0, 1)).rotation_difference(d.normalized())
    m = Matrix.Translation((v0 + v1) * 0.5) @ q.to_matrix().to_4x4() @ Matrix.Diagonal((wx, wy, L, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    verts = ret['verts']
    for f in {f for v in verts for f in v.link_faces}:
        f.material_index = mat_idx
    if bevel > 0:
        edges = list({e for v in verts for e in v.link_edges})
        res = bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=1, affect='EDGES', clamp_overlap=True)
        for f in res.get('faces', []):
            f.material_index = mat_idx

# -------------------------------------------------------------------------
# Procedural Weathered Materials + Micro-Bump Normal Map
# -------------------------------------------------------------------------
def make_weathered_mat(name, base_rgb, dirt_rgb, rough_base, rough_var, metallic,
                       noise_scale=13.0, ao_dist=0.28, ao_strength=0.82,
                       emissive_rgb=(0, 0, 0), emissive_strength=0.0,
                       hazard=False, copper_grid=False, grime_mix=0.75, bump_strength=0.14):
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
    noise1.inputs['Detail'].default_value = 9.0
    noise1.inputs['Roughness'].default_value = 0.68
    nt.links.new(tex_coord.outputs['Object'], noise1.inputs['Vector'])

    mapping = nt.nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (1.8, 1.8, 0.48)
    nt.links.new(tex_coord.outputs['Object'], mapping.inputs['Vector'])

    noise2 = nt.nodes.new('ShaderNodeTexNoise')
    noise2.inputs['Scale'].default_value = noise_scale * 3.0
    noise2.inputs['Detail'].default_value = 7.0
    noise2.inputs['Roughness'].default_value = 0.76
    nt.links.new(mapping.outputs['Vector'], noise2.inputs['Vector'])

    ao = nt.nodes.new('ShaderNodeAmbientOcclusion')
    ao.samples = 16
    ao.inputs['Distance'].default_value = ao_dist

    mix_n = nt.nodes.new('ShaderNodeMath')
    mix_n.operation = 'MULTIPLY'
    nt.links.new(noise1.outputs['Fac'], mix_n.inputs[0])
    nt.links.new(noise2.outputs['Fac'], mix_n.inputs[1])

    ramp_dirt = nt.nodes.new('ShaderNodeValToRGB')
    ramp_dirt.color_ramp.elements[0].position = 0.10
    ramp_dirt.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp_dirt.color_ramp.elements[1].position = 0.40
    ramp_dirt.color_ramp.elements[1].color = (grime_mix, grime_mix, grime_mix, 1.0)
    nt.links.new(mix_n.outputs['Value'], ramp_dirt.inputs['Fac'])

    col_mix = nt.nodes.new('ShaderNodeMix')
    col_mix.data_type = 'RGBA'
    col_mix.inputs['A'].default_value = (*base_rgb, 1.0)
    col_mix.inputs['B'].default_value = (*dirt_rgb, 1.0)
    nt.links.new(ramp_dirt.outputs['Color'], col_mix.inputs['Factor'])

    if hazard:
        wave = nt.nodes.new('ShaderNodeTexWave')
        wave.wave_type = 'BANDS'
        wave.bands_direction = 'DIAGONAL'
        wave.inputs['Scale'].default_value = 10.5
        wave.inputs['Distortion'].default_value = 0.12
        nt.links.new(tex_coord.outputs['Object'], wave.inputs['Vector'])
        ramp_h = nt.nodes.new('ShaderNodeValToRGB')
        ramp_h.color_ramp.interpolation = 'CONSTANT'
        ramp_h.color_ramp.elements[0].position = 0.0
        ramp_h.color_ramp.elements[0].color = (0.030, 0.032, 0.036, 1.0)
        ramp_h.color_ramp.elements[1].position = 0.50
        ramp_h.color_ramp.elements[1].color = (0.54, 0.37, 0.040, 1.0)
        nt.links.new(wave.outputs['Fac'], ramp_h.inputs['Fac'])
        h_mix = nt.nodes.new('ShaderNodeMix')
        h_mix.data_type = 'RGBA'
        h_mix.inputs['B'].default_value = (*dirt_rgb, 1.0)
        nt.links.new(ramp_h.outputs['Color'], h_mix.inputs['A'])
        nt.links.new(ramp_dirt.outputs['Color'], h_mix.inputs['Factor'])
        base_col_out = h_mix.outputs['Result']
    elif copper_grid:
        vor = nt.nodes.new('ShaderNodeTexBrick')
        vor.inputs['Scale'].default_value = 54.0
        vor.inputs['Mortar Size'].default_value = 0.16
        vor.inputs['Color1'].default_value = (0.76, 0.50, 0.24, 1.0)
        vor.inputs['Color2'].default_value = (0.58, 0.36, 0.16, 1.0)
        vor.inputs['Mortar'].default_value = (0.16, 0.10, 0.05, 1.0)
        nt.links.new(tex_coord.outputs['Object'], vor.inputs['Vector'])
        base_col_out = vor.outputs['Color']
    else:
        base_col_out = col_mix.outputs['Result']

    ao_pow = nt.nodes.new('ShaderNodeMath')
    ao_pow.operation = 'POWER'
    ao_pow.inputs[1].default_value = 1.80
    nt.links.new(ao.outputs['AO'], ao_pow.inputs[0])

    ao_lerp = nt.nodes.new('ShaderNodeMix')
    ao_lerp.data_type = 'RGBA'
    ao_lerp.inputs['Factor'].default_value = ao_strength
    ao_lerp.inputs['A'].default_value = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(ao_pow.outputs['Value'], ao_lerp.inputs['B'])

    final_col = nt.nodes.new('ShaderNodeMix')
    final_col.data_type = 'RGBA'
    final_col.blend_type = 'MULTIPLY'
    final_col.inputs['Factor'].default_value = 1.0
    nt.links.new(base_col_out, final_col.inputs['A'])
    nt.links.new(ao_lerp.outputs['Result'], final_col.inputs['B'])
    nt.links.new(final_col.outputs['Result'], bsdf.inputs['Base Color'])

    r_map = nt.nodes.new('ShaderNodeMapRange')
    r_map.inputs['From Min'].default_value = 0.0
    r_map.inputs['From Max'].default_value = 1.0
    r_map.inputs['To Min'].default_value = max(0.08, rough_base - rough_var)
    r_map.inputs['To Max'].default_value = min(0.95, rough_base + rough_var)
    nt.links.new(noise1.outputs['Fac'], r_map.inputs['Value'])
    nt.links.new(r_map.outputs['Result'], bsdf.inputs['Roughness'])

    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Emission Color'].default_value = (*emissive_rgb, 1.0)
    bsdf.inputs['Emission Strength'].default_value = emissive_strength

    if bump_strength > 0:
        bump = nt.nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = bump_strength
        bump.inputs['Distance'].default_value = 0.006
        nt.links.new(noise2.outputs['Fac'], bump.inputs['Height'])
        nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])

    mat['_col_node'] = final_col.name
    mat['_rough_node'] = r_map.name
    mat['_bsdf_node'] = bsdf.name
    mat['_metal_val'] = metallic
    mat['_emissive_rgb'] = emissive_rgb
    mat['_emissive_str'] = emissive_strength
    return mat

MAT_WHITE   = make_weathered_mat("M_ArmorWhite",   (0.45, 0.46, 0.45), (0.13, 0.105, 0.085), 0.56, 0.16, 0.09, noise_scale=10.0, ao_dist=0.30, ao_strength=0.84, grime_mix=0.78, bump_strength=0.14)
MAT_BLUE    = make_weathered_mat("M_ArmorBlue",    (0.072, 0.130, 0.208), (0.028, 0.044, 0.068), 0.54, 0.15, 0.18, noise_scale=12.0, ao_dist=0.28, ao_strength=0.82, grime_mix=0.70, bump_strength=0.14)
MAT_GUNM    = make_weathered_mat("M_Gunmetal",     (0.140, 0.146, 0.158), (0.042, 0.042, 0.046), 0.46, 0.14, 0.60, noise_scale=16.0, ao_dist=0.26, ao_strength=0.78, bump_strength=0.16)
MAT_DARK    = make_weathered_mat("M_DarkSteel",    (0.046, 0.050, 0.058), (0.016, 0.018, 0.022), 0.50, 0.12, 0.66, noise_scale=18.0, ao_dist=0.24, ao_strength=0.82, bump_strength=0.14)
MAT_CHROME  = make_weathered_mat("M_Chrome",       (0.62, 0.64, 0.66), (0.22, 0.22, 0.24), 0.20, 0.08, 0.92, noise_scale=22.0, ao_dist=0.14, ao_strength=0.45, bump_strength=0.04)
MAT_THRUST  = make_weathered_mat("M_Thruster",     (0.24, 0.15, 0.095), (0.04, 0.03, 0.022), 0.44, 0.16, 0.68, noise_scale=18.0, ao_dist=0.18, ao_strength=0.70, bump_strength=0.16)
MAT_DECK    = make_weathered_mat("M_Deck",         (0.120, 0.125, 0.135), (0.038, 0.038, 0.042), 0.60, 0.14, 0.44, noise_scale=20.0, ao_dist=0.26, ao_strength=0.82, bump_strength=0.20)
MAT_RAMP    = make_weathered_mat("M_Ramp",         (0.112, 0.108, 0.102), (0.045, 0.042, 0.038), 0.58, 0.16, 0.50, noise_scale=14.0, ao_dist=0.22, ao_strength=0.74, bump_strength=0.18)
MAT_HAZARD  = make_weathered_mat("M_Hazard",       (0.54, 0.37, 0.040), (0.08, 0.07, 0.05), 0.56, 0.12, 0.12, noise_scale=16.0, ao_dist=0.16, ao_strength=0.62, hazard=True, bump_strength=0.10)
MAT_COPPER  = make_weathered_mat("M_CopperRadar",  (0.76, 0.50, 0.24), (0.18, 0.10, 0.05), 0.38, 0.12, 0.42, noise_scale=24.0, ao_dist=0.14, ao_strength=0.35, copper_grid=True, bump_strength=0.16)
MAT_GLASS   = make_weathered_mat("M_BridgeGlass",  (0.14, 0.10, 0.04), (0.06, 0.04, 0.018), 0.14, 0.05, 0.10, noise_scale=10.0, ao_dist=0.10, ao_strength=0.45,
                                 emissive_rgb=(0.96, 0.64, 0.20), emissive_strength=0.95, bump_strength=0.0)
MAT_AMBER   = make_weathered_mat("M_AmberLight",   (1.0, 0.74, 0.26), (0.9, 0.55, 0.15), 0.20, 0.04, 0.0, noise_scale=8.0, ao_dist=0.05, ao_strength=0.1,
                                 emissive_rgb=(1.0, 0.68, 0.22), emissive_strength=3.6, bump_strength=0.0)
MAT_CYAN    = make_weathered_mat("M_CyanLED",      (0.22, 0.90, 1.0), (0.15, 0.7, 0.9), 0.20, 0.04, 0.0, noise_scale=8.0, ao_dist=0.05, ao_strength=0.1,
                                 emissive_rgb=(0.22, 0.90, 1.0), emissive_strength=3.0, bump_strength=0.0)
MAT_BAYINT  = make_weathered_mat("M_BayInterior",  (0.20, 0.14, 0.08), (0.06, 0.04, 0.025), 0.56, 0.14, 0.45, noise_scale=14.0, ao_dist=0.22, ao_strength=0.58,
                                 emissive_rgb=(0.68, 0.36, 0.09), emissive_strength=0.40, bump_strength=0.12)

ALL_MATS = [MAT_WHITE, MAT_BLUE, MAT_GUNM, MAT_DARK, MAT_CHROME, MAT_THRUST, MAT_DECK,
            MAT_RAMP, MAT_HAZARD, MAT_COPPER, MAT_GLASS, MAT_AMBER, MAT_CYAN, MAT_BAYINT]
M = {m.name: i for i, m in enumerate(ALL_MATS)}

def assign_all_mats(obj):
    for m in ALL_MATS:
        obj.data.materials.append(m)

# -------------------------------------------------------------------------
# 1. WIDE-STANCE OCTAGONAL ARMORED HULL
# -------------------------------------------------------------------------
bm_hull = bmesh.new()

add_octa_prism(bm_hull, 0.23, 0.37, 0.90, 0.90, 0.35, 1.12, 1.12, 0.44, mat_idx=M["M_DarkSteel"])
add_octa_prism(bm_hull, 0.37, 0.77, 1.12, 1.12, 0.44, 1.12, 1.12, 0.44, mat_idx=M["M_ArmorBlue"])
add_octa_prism(bm_hull, 0.77, 0.98, 1.12, 1.12, 0.44, 0.78, 0.78, 0.305, mat_idx=M["M_ArmorBlue"])
add_octa_prism(bm_hull, 0.98, 1.005, 0.77, 0.77, 0.30, 0.75, 0.75, 0.29, mat_idx=M["M_Deck"])
add_octa_prism(bm_hull, 0.975, 1.002, 0.795, 0.795, 0.312, 0.785, 0.785, 0.308, mat_idx=M["M_Gunmetal"], cap_bot=False, cap_top=False)

diag_r_mid = 1.080
diag_z_mid = 0.878
diag_tilt = math.atan2(0.3854, 0.21)
for ang_deg in [45, 135, 225, 315]:
    ang = math.radians(ang_deg)
    ca, sa = math.cos(ang), math.sin(ang)
    rot_z = ang - math.pi / 2
    e = (Euler((0, 0, rot_z), 'XYZ').to_matrix() @ Euler((diag_tilt, 0, 0), 'XYZ').to_matrix()).to_euler('XYZ')
    add_framed_plate(bm_hull, (ca * diag_r_mid, sa * diag_r_mid, diag_z_mid), (0.50, 0.034, 0.36),
                     rot=(e.x, e.y, e.z), bevel=0.013, mat_plate=M["M_ArmorWhite"], mat_frame=M["M_DarkSteel"], add_seam=True)
    add_box(bm_hull, (ca * 1.23, sa * 1.23, 0.705), (0.35, 0.095, 0.115), rot=(0, 0, rot_z), bevel=0.015, mat_idx=M["M_ArmorBlue"])
    for side in (-1, 1):
        tx, ty = -sa * side * 0.28, ca * side * 0.28
        add_framed_plate(bm_hull, (ca * 1.255 + tx, sa * 1.255 + ty, 0.565), (0.18, 0.034, 0.35),
                         rot=(0, 0, rot_z), bevel=0.008, mat_plate=M["M_ArmorWhite"], mat_frame=M["M_DarkSteel"], add_bolts=False)
        add_box(bm_hull, (ca * 1.280 + tx * 0.94, sa * 1.280 + ty * 0.94, 0.425), (0.022, 0.018, 0.044),
                rot=(0, 0, rot_z), mat_idx=M["M_CyanLED"])

card_tilt = math.atan2(0.34, 0.21)
for name_f, ang_deg in [("front", -90), ("right", 0), ("back", 90), ("left", 180)]:
    ang = math.radians(ang_deg)
    ca, sa = math.cos(ang), math.sin(ang)
    rot_z = ang - math.pi / 2
    e = (Euler((0, 0, rot_z), 'XYZ').to_matrix() @ Euler((card_tilt, 0, 0), 'XYZ').to_matrix()).to_euler('XYZ')

    if name_f == "front":
        add_framed_plate(bm_hull, (ca * 0.955, sa * 0.955, 0.878), (0.38, 0.034, 0.31),
                         rot=(e.x, e.y, e.z), bevel=0.011, mat_plate=M["M_ArmorWhite"], mat_frame=M["M_DarkSteel"])
        for side in (-1, 1):
            tx, ty = -sa * side * 0.51, ca * side * 0.51
            add_framed_plate(bm_hull, (ca * 1.125 + tx, sa * 1.125 + ty, 0.565), (0.30, 0.034, 0.355),
                             rot=(0, 0, rot_z), bevel=0.010, mat_plate=M["M_ArmorWhite"], mat_frame=M["M_DarkSteel"], add_louvers=True)
            tx2, ty2 = -sa * side * 0.465, ca * side * 0.465
            add_framed_plate(bm_hull, (ca * 0.955 + tx2, sa * 0.955 + ty2, 0.878), (0.21, 0.030, 0.295),
                             rot=(e.x, e.y, e.z), bevel=0.009, mat_plate=M["M_ArmorWhite"], mat_frame=M["M_DarkSteel"], add_bolts=False)
    else:
        for side in (-1, 1):
            tx, ty = -sa * side * 0.46, ca * side * 0.46
            add_framed_plate(bm_hull, (ca * 1.125 + tx, sa * 1.125 + ty, 0.565), (0.34, 0.034, 0.355),
                             rot=(0, 0, rot_z), bevel=0.010, mat_plate=M["M_ArmorWhite"], mat_frame=M["M_DarkSteel"], add_louvers=True)
            add_framed_plate(bm_hull, (ca * 0.955 + tx * 0.86, sa * 0.955 + ty * 0.86, 0.878), (0.27, 0.030, 0.30),
                             rot=(e.x, e.y, e.z), bevel=0.009, mat_plate=M["M_ArmorWhite"], mat_frame=M["M_DarkSteel"], add_bolts=False)
        add_box(bm_hull, (ca * 1.115, sa * 1.115, 0.565), (0.44, 0.028, 0.37), rot=(0, 0, rot_z), mat_idx=M["M_Gunmetal"])

for sx in (-1, 1):
    for sy in (-1, 1):
        add_box(bm_hull, (sx * 0.48, sy * 0.28, 1.010), (0.20, 0.22, 0.018), bevel=0.004, mat_idx=M["M_DarkSteel"])
        for k in range(7):
            add_box(bm_hull, (sx * 0.48, sy * 0.28 - 0.075 + k * 0.025, 1.022), (0.18, 0.010, 0.007), mat_idx=M["M_Gunmetal"])
for ang_deg in range(0, 360, 45):
    a = math.radians(ang_deg)
    add_box(bm_hull, (math.cos(a) * 0.59, math.sin(a) * 0.59, 1.012), (0.28, 0.030, 0.018), rot=(0, 0, a), mat_idx=M["M_Gunmetal"])
    a2 = math.radians(ang_deg + 22.5)
    add_box(bm_hull, (math.cos(a2) * 0.62, math.sin(a2) * 0.62, 1.010), (0.04, 0.14, 0.016), rot=(0, 0, a2), mat_idx=M["M_DarkSteel"])

for i in range(20):
    a = i * math.pi * 2 / 20
    if abs(math.degrees(a) - 270) < 22:
        continue
    add_box(bm_hull, (math.cos(a) * 1.01, math.sin(a) * 1.01, 0.305), (0.052, 0.075, 0.130), rot=(0, 0, a), mat_idx=M["M_Gunmetal"])

hull_obj = new_mesh_obj("hull_structure", bm_hull)
assign_all_mats(hull_obj)

cutter_bm = bmesh.new()
add_box(cutter_bm, (0, -0.88, 0.475), (0.58, 0.66, 0.355))
cutter_obj = new_mesh_obj("_bay_cutter", cutter_bm, parent=None)
bool_mod = hull_obj.modifiers.new("CutBay", 'BOOLEAN')
bool_mod.operation = 'DIFFERENCE'
bool_mod.object = cutter_obj
bpy.context.view_layer.objects.active = hull_obj
bpy.ops.object.modifier_apply(modifier="CutBay")
bpy.data.objects.remove(cutter_obj, do_unlink=True)

# -------------------------------------------------------------------------
# 2. RECESSED FRONT CARGO BAY + RAMP + OPEN-TRUSS TWIN HOIST CRANES
# -------------------------------------------------------------------------
bm_bay = bmesh.new()

add_box(bm_bay, (0, -1.13, 0.678), (0.70, 0.072, 0.068), bevel=0.008, mat_idx=M["M_ArmorBlue"])
add_box(bm_bay, (0, -1.168, 0.675), (0.13, 0.012, 0.016), mat_idx=M["M_CyanLED"])
for sx in (-1, 1):
    add_box(bm_bay, (sx * 0.318, -1.12, 0.480), (0.062, 0.085, 0.39), bevel=0.006, mat_idx=M["M_Gunmetal"])
    add_box(bm_bay, (sx * 0.278, -1.07, 0.585), (0.020, 0.028, 0.085), mat_idx=M["M_AmberLight"])
    add_box(bm_bay, (sx * 0.278, -0.86, 0.585), (0.020, 0.028, 0.075), mat_idx=M["M_AmberLight"])

add_box(bm_bay, (0, -0.84, 0.298), (0.60, 0.58, 0.024), mat_idx=M["M_BayInterior"])
add_box(bm_bay, (0, -0.84, 0.650), (0.60, 0.58, 0.024), mat_idx=M["M_DarkSteel"])
add_box(bm_bay, (0, -0.57, 0.474), (0.60, 0.030, 0.355), mat_idx=M["M_BayInterior"])
for sx in (-1, 1):
    add_box(bm_bay, (sx * 0.296, -0.84, 0.474), (0.028, 0.58, 0.355), mat_idx=M["M_BayInterior"])
    for iy in range(4):
        add_box(bm_bay, (sx * 0.274, -1.02 + iy * 0.125, 0.474), (0.028, 0.030, 0.33), mat_idx=M["M_Gunmetal"])
add_box(bm_bay, (0, -1.00, 0.632), (0.38, 0.048, 0.018), mat_idx=M["M_AmberLight"])
add_box(bm_bay, (0, -0.78, 0.632), (0.32, 0.048, 0.018), mat_idx=M["M_AmberLight"])
for iy in range(7):
    add_box(bm_bay, (0, -1.07 + iy * 0.072, 0.314), (0.54, 0.018, 0.009), mat_idx=M["M_Gunmetal"])

ramp_p0 = Vector((0, -1.10, 0.300))
ramp_p1 = Vector((0, -1.44, 0.036))
ramp_len = (ramp_p1 - ramp_p0).length
ramp_mid = (ramp_p0 + ramp_p1) * 0.5
ramp_pitch = math.atan2(ramp_p0.z - ramp_p1.z, ramp_p0.y - ramp_p1.y)
add_box(bm_bay, ramp_mid, (0.55, ramp_len, 0.030), rot=(ramp_pitch, 0, 0), bevel=0.006, mat_idx=M["M_Ramp"])
for sx in (-1, 1):
    add_box(bm_bay, (sx * 0.236, ramp_mid.y, ramp_mid.z + 0.013), (0.075, ramp_len * 0.96, 0.012), rot=(ramp_pitch, 0, 0), mat_idx=M["M_Hazard"])
    add_box(bm_bay, (sx * 0.282, ramp_mid.y, ramp_mid.z + 0.018), (0.026, ramp_len * 1.01, 0.046), rot=(ramp_pitch, 0, 0), bevel=0.004, mat_idx=M["M_Gunmetal"])
add_box(bm_bay, (0, ramp_mid.y, ramp_mid.z + 0.016), (0.018, ramp_len * 0.94, 0.008), rot=(ramp_pitch, 0, 0), mat_idx=M["M_DarkSteel"])
for k in range(5):
    t = (k + 0.5) / 5.0
    pt = ramp_p0.lerp(ramp_p1, t)
    add_box(bm_bay, (0, pt.y, pt.z + 0.016), (0.38, 0.020, 0.007), rot=(ramp_pitch, 0, 0), mat_idx=M["M_Gunmetal"])

lip_p0 = Vector((0, -1.43, 0.033))
lip_p1 = Vector((0, -1.61, 0.010))
lip_mid = (lip_p0 + lip_p1) * 0.5
lip_len = (lip_p1 - lip_p0).length
lip_pitch = math.atan2(lip_p0.z - lip_p1.z, lip_p0.y - lip_p1.y)
add_box(bm_bay, lip_mid, (0.51, lip_len, 0.022), rot=(lip_pitch, 0, 0), bevel=0.005, mat_idx=M["M_Ramp"])
for sx in (-1, 1):
    add_box(bm_bay, (sx * 0.216, lip_mid.y, lip_mid.z + 0.009), (0.070, lip_len * 0.92, 0.010), rot=(lip_pitch, 0, 0), mat_idx=M["M_Hazard"])
    add_cyl(bm_bay, (sx * 0.17, -1.44, 0.042), 0.019, 0.019, 0.058, segs=12, rot=(0, math.pi/2, 0), mat_idx=M["M_Gunmetal"])

for sx in (-1, 1):
    add_strut(bm_bay, (sx * 0.295, -1.10, 0.58), (sx * 0.282, -1.25, 0.24), 0.019, 0.019, segs=12, mat_idx=M["M_Gunmetal"])
    add_strut(bm_bay, (sx * 0.282, -1.23, 0.27), (sx * 0.282, -1.36, 0.105), 0.012, 0.012, segs=12, mat_idx=M["M_Chrome"])

for sx in (-1, 1):
    cx = sx * 0.255
    add_box(bm_bay, (cx, -0.97, 0.865), (0.106, 0.18, 0.125), rot=(0.55, 0, 0), bevel=0.008, mat_idx=M["M_DarkSteel"])
    p_base_top = Vector((cx, -0.97, 0.885))
    p_tip_top  = Vector((cx, -1.37, 0.745))
    p_base_bot = Vector((cx, -0.97, 0.822))
    p_tip_bot  = Vector((cx, -1.37, 0.692))
    for sside in (-1, 1):
        ox = Vector((sside * 0.028, 0, 0))
        add_box_between(bm_bay, p_base_top + ox, p_tip_top + ox, 0.017, 0.019, mat_idx=M["M_Gunmetal"])
        add_box_between(bm_bay, p_base_bot + ox, p_tip_bot + ox, 0.017, 0.019, mat_idx=M["M_Gunmetal"])
        for ti in range(4):
            t0 = ti / 4.0
            t1 = (ti + 1) / 4.0
            add_strut(bm_bay, p_base_top.lerp(p_tip_top, t0) + ox, p_base_bot.lerp(p_tip_bot, t1) + ox, 0.007, 0.007, segs=6, mat_idx=M["M_DarkSteel"])
    add_box_between(bm_bay, p_base_top, p_tip_top, 0.068, 0.012, mat_idx=M["M_Gunmetal"])
    add_strut(bm_bay, (cx, -1.06, 0.74), (cx, -1.26, 0.71), 0.015, 0.015, segs=10, mat_idx=M["M_Chrome"])
    p_tip = (p_tip_top + p_tip_bot) * 0.5
    add_box(bm_bay, p_tip, (0.074, 0.076, 0.088), bevel=0.006, mat_idx=M["M_Gunmetal"])
    add_cyl(bm_bay, p_tip + Vector((0, 0, -0.028)), 0.033, 0.033, 0.024, segs=14, rot=(0, math.pi/2, 0), mat_idx=M["M_DarkSteel"])
    hook_top = p_tip + Vector((0, 0, -0.038))
    hook_bot = p_tip + Vector((0, 0, -0.170))
    add_strut(bm_bay, hook_top, hook_bot, 0.006, 0.006, segs=8, mat_idx=M["M_DarkSteel"])
    add_box(bm_bay, hook_bot, (0.046, 0.036, 0.054), bevel=0.005, mat_idx=M["M_Gunmetal"])
    add_cyl(bm_bay, hook_bot + Vector((0, 0, -0.038)), 0.018, 0.009, 0.046, segs=10, mat_idx=M["M_Gunmetal"])

bay_obj = new_mesh_obj("cargo_bay_ramp_cranes", bm_bay)
assign_all_mats(bay_obj)

# -------------------------------------------------------------------------
# 3. FOUR WIDE-SPLAYED HYDRAULIC LANDING LEGS
# -------------------------------------------------------------------------
bm_legs = bmesh.new()

for ang_deg in [45, 135, 225, 315]:
    ang = math.radians(ang_deg)
    ca, sa = math.cos(ang), math.sin(ang)
    rot_z = ang - math.pi / 2

    def rp(r, t, z):
        return Vector((ca * r - sa * t, sa * r + ca * t, z))

    add_cyl(bm_legs, rp(1.18, 0, 0.56), 0.125, 0.125, 0.30, segs=18, rot=(0, math.pi/2, rot_z), mat_idx=M["M_DarkSteel"])
    add_cyl(bm_legs, rp(1.18, 0, 0.56), 0.150, 0.150, 0.20, segs=18, rot=(0, math.pi/2, rot_z), mat_idx=M["M_Gunmetal"])

    p_hip  = rp(1.26, 0, 0.56)
    p_knee = rp(1.45, 0, 0.28)
    add_box_between(bm_legs, p_hip, p_hip.lerp(p_knee, 0.72), 0.245, 0.190, mat_idx=M["M_ArmorBlue"], bevel=0.017)
    add_box_between(bm_legs, p_hip.lerp(p_knee, 0.58), p_knee, 0.222, 0.175, mat_idx=M["M_ArmorWhite"], bevel=0.012)
    add_box_between(bm_legs, rp(1.14, 0, 0.52), rp(1.37, 0, 0.25), 0.155, 0.155, mat_idx=M["M_DarkSteel"])

    p_ankle = rp(1.55, 0, 0.08)
    add_strut(bm_legs, p_knee, p_ankle, 0.056, 0.056, segs=16, mat_idx=M["M_Chrome"])
    for side in (-1, 1):
        add_strut(bm_legs, rp(1.42, side * 0.090, 0.34), rp(1.54, side * 0.082, 0.09), 0.028, 0.024, segs=12, mat_idx=M["M_Gunmetal"])
        add_strut(bm_legs, rp(1.42, side * 0.090, 0.31), rp(1.49, side * 0.086, 0.16), 0.036, 0.036, segs=12, mat_idx=M["M_DarkSteel"])

    add_strut(bm_legs, rp(0.90, 0, 0.29), rp(1.46, 0, 0.125), 0.038, 0.032, segs=12, mat_idx=M["M_Gunmetal"])
    add_strut(bm_legs, rp(1.20, 0, 0.205), rp(1.46, 0, 0.125), 0.023, 0.023, segs=12, mat_idx=M["M_Chrome"])

    add_box(bm_legs, rp(1.55, 0, 0.080), (0.195, 0.185, 0.095), rot=(0, 0, rot_z), bevel=0.010, mat_idx=M["M_Gunmetal"])
    add_cyl(bm_legs, rp(1.55, 0, 0.080), 0.050, 0.050, 0.24, segs=14, rot=(0, math.pi/2, rot_z), mat_idx=M["M_DarkSteel"])
    add_box(bm_legs, rp(1.56, 0, 0.025), (0.26, 0.26, 0.050), rot=(0, 0, rot_z), bevel=0.010, mat_idx=M["M_Gunmetal"])
    add_box(bm_legs, rp(1.72, 0, 0.020), (0.175, 0.15, 0.040), rot=(0, 0, rot_z), bevel=0.008, mat_idx=M["M_Gunmetal"])
    for side in (-1, 1):
        add_box(bm_legs, rp(1.56, side * 0.19, 0.020), (0.135, 0.16, 0.040), rot=(0, 0, rot_z + side * 0.35), bevel=0.008, mat_idx=M["M_Gunmetal"])

legs_obj = new_mesh_obj("landing_legs", bm_legs)
assign_all_mats(legs_obj)

# -------------------------------------------------------------------------
# 4. UNDERSIDE RE-ENTRY THRUSTER BELLS (clearly visible under belly!)
# -------------------------------------------------------------------------
bm_thr = bmesh.new()
for ang_deg in [20, 70, 110, 160, 200, 250, 290, 340]:
    ang = math.radians(ang_deg)
    tx, ty = math.cos(ang) * 0.88, math.sin(ang) * 0.88
    add_cyl(bm_thr, (tx, ty, 0.195), 0.125, 0.078, 0.150, segs=18, mat_idx=M["M_Thruster"])
    for rz, rr in [(0.130, 0.130), (0.175, 0.112), (0.220, 0.094)]:
        add_cyl(bm_thr, (tx, ty, rz), rr, rr, 0.018, segs=18, mat_idx=M["M_DarkSteel"])
    add_cyl(bm_thr, (tx, ty, 0.122), 0.098, 0.064, 0.02, segs=16, mat_idx=M["M_DarkSteel"])

add_cyl(bm_thr, (0, 0, 0.19), 0.22, 0.16, 0.11, segs=20, mat_idx=M["M_DarkSteel"])
thr_obj = new_mesh_obj("thruster_bells", bm_thr)
assign_all_mats(thr_obj)

# -------------------------------------------------------------------------
# 5. SIDE & REAR FUEL / OXYGEN TANK PODS
# -------------------------------------------------------------------------
bm_pods = bmesh.new()

for sx in (-1, 1):
    add_cyl(bm_pods, (sx * 0.99, 0.0, 0.895), 0.084, 0.084, 0.38, segs=18, rot=(math.pi/2, 0, 0), mat_idx=M["M_ArmorWhite"])
    for sy in (-1, 1):
        add_cyl(bm_pods, (sx * 0.99, sy * 0.212, 0.895), 0.084, 0.052, 0.046, segs=18, rot=(sy * math.pi/2, 0, 0), mat_idx=M["M_Gunmetal"])
    for sy in (-0.115, 0.115):
        add_cyl(bm_pods, (sx * 0.99, sy, 0.895), 0.094, 0.094, 0.032, segs=18, rot=(math.pi/2, 0, 0), mat_idx=M["M_DarkSteel"])
        add_box(bm_pods, (sx * 0.94, sy, 0.868), (0.105, 0.038, 0.105), mat_idx=M["M_DarkSteel"])

    add_box(bm_pods, (sx * 1.18, 0.0, 0.56), (0.142, 0.30, 0.265), bevel=0.016, mat_idx=M["M_ArmorWhite"])
    # Recessed center access panel on lower canister pod
    add_box(bm_pods, (sx * 1.252, 0.0, 0.56), (0.014, 0.16, 0.17), bevel=0.004, mat_idx=M["M_Gunmetal"])
    for sy in (-1, 1):
        add_cyl(bm_pods, (sx * 1.18, sy * 0.185, 0.56), 0.078, 0.078, 0.248, segs=16, mat_idx=M["M_ArmorWhite"])
        for sz in (-0.114, 0.114):
            add_cyl(bm_pods, (sx * 1.18, sy * 0.185, 0.56 + sz), 0.083, 0.083, 0.026, segs=16, mat_idx=M["M_Gunmetal"])
    for sy in (-0.110, 0.110):
        add_box(bm_pods, (sx * 1.188, sy, 0.56), (0.158, 0.028, 0.280), bevel=0.004, mat_idx=M["M_DarkSteel"])

add_box(bm_pods, (0.0, 1.18, 0.56), (0.30, 0.142, 0.265), bevel=0.016, mat_idx=M["M_ArmorWhite"])
for sx in (-1, 1):
    add_cyl(bm_pods, (sx * 0.185, 1.18, 0.56), 0.078, 0.078, 0.248, segs=16, mat_idx=M["M_ArmorWhite"])
    for sz in (-0.114, 0.114):
        add_cyl(bm_pods, (sx * 0.185, 1.18, 0.56 + sz), 0.083, 0.083, 0.026, segs=16, mat_idx=M["M_Gunmetal"])
for sx in (-0.110, 0.110):
    add_box(bm_pods, (sx, 1.188, 0.56), (0.028, 0.158, 0.280), bevel=0.004, mat_idx=M["M_DarkSteel"])

pods_obj = new_mesh_obj("fuel_pods", bm_pods)
assign_all_mats(pods_obj)

# -------------------------------------------------------------------------
# 6. UPPER FORTIFIED COMMAND BRIDGE (heavily detailed paneled brow + roof!)
# -------------------------------------------------------------------------
bm_br = bmesh.new()

add_octa_prism(bm_br, 1.00, 1.065, 0.43, 0.40, 0.14, 0.415, 0.385, 0.135, mat_idx=M["M_DarkSteel"])
add_octa_prism(bm_br, 1.065, 1.205, 0.405, 0.375, 0.13, 0.365, 0.335, 0.118, mat_idx=M["M_ArmorWhite"])

# Recessed wrap-around 5-pane amber-tinted cockpit bridge windows
add_box(bm_br, (0, -0.355, 1.140), (0.44, 0.045, 0.102), rot=(0.20, 0, 0), bevel=0.006, mat_idx=M["M_DarkSteel"])
add_box(bm_br, (0, -0.360, 1.140), (0.40, 0.022, 0.072), rot=(0.20, 0, 0), mat_idx=M["M_BridgeGlass"])
for mx in (-0.128, 0.0, 0.128):
    add_box(bm_br, (mx, -0.370, 1.140), (0.024, 0.034, 0.100), rot=(0.20, 0, 0), mat_idx=M["M_ArmorWhite"])

for sx in (-1, 1):
    rot_z = sx * math.radians(45)
    add_box(bm_br, (sx * 0.292, -0.268, 1.140), (0.195, 0.040, 0.098), rot=(0.20, 0, rot_z), bevel=0.005, mat_idx=M["M_DarkSteel"])
    add_box(bm_br, (sx * 0.297, -0.273, 1.140), (0.158, 0.022, 0.068), rot=(0.20, 0, rot_z), mat_idx=M["M_BridgeGlass"])

# Overhanging beveled armored brow + dark panel seam dividers + stepped roof
add_octa_prism(bm_br, 1.200, 1.238, 0.395, 0.365, 0.128, 0.375, 0.345, 0.122, mat_idx=M["M_ArmorWhite"])
add_octa_prism(bm_br, 1.238, 1.285, 0.355, 0.325, 0.115, 0.285, 0.255, 0.095, mat_idx=M["M_ArmorWhite"])
add_octa_prism(bm_br, 1.282, 1.298, 0.275, 0.245, 0.092, 0.265, 0.235, 0.088, mat_idx=M["M_Deck"])
# Dark recessed panel seam ribs across bridge front brow
for bx in (-0.12, 0.12):
    add_box(bm_br, (bx, -0.325, 1.258), (0.016, 0.11, 0.055), rot=(0.68, 0, 0), mat_idx=M["M_DarkSteel"])

# Rich bridge roof mechanical details
add_box(bm_br, (0.04, 0.02, 1.312), (0.20, 0.19, 0.042), bevel=0.006, mat_idx=M["M_Gunmetal"])
add_box(bm_br, (0.04, 0.02, 1.335), (0.145, 0.135, 0.022), bevel=0.004, mat_idx=M["M_ArmorWhite"])
add_box(bm_br, (-0.01, -0.16, 1.300), (0.23, 0.078, 0.026), bevel=0.004, mat_idx=M["M_DarkSteel"])
for rx in (-0.07, 0.0, 0.07):
    add_box(bm_br, (rx, -0.16, 1.314), (0.016, 0.064, 0.010), mat_idx=M["M_Gunmetal"])
add_box(bm_br, (0.0, 0.34, 1.15), (0.36, 0.11, 0.20), bevel=0.008, mat_idx=M["M_Gunmetal"])
for kx in (-0.115, 0.0, 0.115):
    add_box(bm_br, (kx, 0.382, 1.15), (0.058, 0.048, 0.185), bevel=0.005, mat_idx=M["M_ArmorWhite"])
for sx in (-1, 1):
    for py in (-0.05, 0.04, 0.13):
        add_strut(bm_br, (sx * 0.40, py, 1.04), (sx * 0.38, py, 1.21), 0.015, 0.015, segs=8, mat_idx=M["M_Thruster"])

bridge_obj = new_mesh_obj("command_bridge", bm_br)
assign_all_mats(bridge_obj)

# -------------------------------------------------------------------------
# 7. ROOF RADAR (physical copper mesh ribs!), PARABOLIC DISHES & ANTENNAS
# -------------------------------------------------------------------------
bm_com = bmesh.new()

# 7a. Air-gapped analog copper-coil radar mast (X=-0.21, Y=-0.02, Z_center=1.455)
add_cyl(bm_com, (-0.26, 0.03, 1.32), 0.085, 0.076, 0.075, segs=18, mat_idx=M["M_Thruster"])
add_cyl(bm_com, (-0.26, 0.03, 1.368), 0.056, 0.050, 0.040, segs=16, mat_idx=M["M_DarkSteel"])
add_cyl(bm_com, (-0.26, 0.03, 1.402), 0.034, 0.034, 0.042, segs=14, mat_idx=M["M_Gunmetal"])
dish_center = Vector((-0.26, 0.03, 1.462))
dish_rot = Euler((math.radians(-4), 0, math.radians(24)), 'XYZ')
for dx, dy, yaw in [(-0.110, -0.016, 0.18), (0.0, 0.0, 0.0), (0.110, -0.016, -0.18)]:
    m_local = dish_rot.to_matrix() @ Vector((dx, dy, 0))
    er = (dish_rot.to_matrix() @ Euler((0, 0, yaw), 'XYZ').to_matrix()).to_euler('XYZ')
    add_box(bm_com, dish_center + m_local, (0.112, 0.014, 0.128), rot=(er.x, er.y, er.z), bevel=0.003, mat_idx=M["M_CopperRadar"])
# Crisp perimeter frame + vertical/horizontal radar ribs
add_box(bm_com, dish_center + dish_rot.to_matrix() @ Vector((0, 0.011, 0)), (0.33, 0.012, 0.136),
        rot=(dish_rot.x, dish_rot.y, dish_rot.z), bevel=0.003, mat_idx=M["M_DarkSteel"])
for rx in (-0.11, -0.055, 0.0, 0.055, 0.11):
    add_box(bm_com, dish_center + dish_rot.to_matrix() @ Vector((rx, -0.012, 0)), (0.007, 0.010, 0.124),
            rot=(dish_rot.x, dish_rot.y, dish_rot.z), mat_idx=M["M_Gunmetal"])
add_strut(bm_com, dish_center, dish_center + dish_rot.to_matrix() @ Vector((0, -0.070, 0)), 0.010, 0.006, segs=8, mat_idx=M["M_Gunmetal"])

# 7b. Tall thin vertical whip antennas (normalized to exact 1.5356 m)
antennas = [
    (-0.045,  0.125, 1.28, 1.725, 0.0056),
    ( 0.175,  0.110, 1.28, 1.695, 0.0056),
    ( 0.225,  0.145, 1.28, 1.585, 0.0050),
    (-0.005,  0.165, 1.28, 1.485, 0.0060),
]
for ax, ay, az0, az1, ar in antennas:
    add_cyl(bm_com, (ax, ay, az0 + 0.025), 0.020, 0.015, 0.055, segs=10, mat_idx=M["M_DarkSteel"])
    add_strut(bm_com, (ax, ay, az0 + 0.04), (ax, ay, az1), ar, ar * 0.55, segs=8, mat_idx=M["M_Gunmetal"])

# 7c. Compact crisp parabolic dishes aimed UP & FRONT-RIGHT toward camera!
def add_parabolic_dish(bm, base_pos, scale, aim_euler):
    bp = Vector(base_pos)
    add_cyl(bm, bp + Vector((0, 0, 0.065 * scale)), 0.052 * scale, 0.038 * scale, 0.130 * scale, segs=14, mat_idx=M["M_DarkSteel"])
    pivot = bp + Vector((0, 0, 0.160 * scale))
    add_box(bm, pivot, (0.048 * scale, 0.048 * scale, 0.060 * scale), mat_idx=M["M_Gunmetal"])
    rot_m = Euler(aim_euler, 'XYZ').to_matrix()
    d1 = pivot + rot_m @ Vector((0, 0, 0.024 * scale))
    d2 = pivot + rot_m @ Vector((0, 0, 0.048 * scale))
    add_cyl(bm, d1, 0.030 * scale, 0.092 * scale, 0.020 * scale, segs=20, rot=aim_euler, mat_idx=M["M_Gunmetal"])
    add_cyl(bm, d2, 0.092 * scale, 0.142 * scale, 0.020 * scale, segs=20, rot=aim_euler, cap=False, mat_idx=M["M_ArmorWhite"])
    tip = pivot + rot_m @ Vector((0, 0, 0.148 * scale))
    add_strut(bm, d1, tip, 0.008 * scale, 0.004 * scale, segs=8, mat_idx=M["M_DarkSteel"])
    for k in range(3):
        ka = k * 2 * math.pi / 3
        rim_pt = d2 + rot_m @ Vector((math.cos(ka) * 0.132 * scale, math.sin(ka) * 0.132 * scale, 0.008 * scale))
        add_strut(bm, rim_pt, tip, 0.004 * scale, 0.004 * scale, segs=6, mat_idx=M["M_DarkSteel"])

add_parabolic_dish(bm_com, (0.26, 0.14, 1.28), 0.68, (math.radians(14), math.radians(38), 0))
add_parabolic_dish(bm_com, (0.54, 0.16, 1.005), 0.96, (math.radians(18), math.radians(42), 0))

# 7d. Blocky optical sensor turret on front-left of upper deck
add_cyl(bm_com, (-0.49, -0.31, 1.035), 0.066, 0.056, 0.062, segs=14, mat_idx=M["M_DarkSteel"])
add_box(bm_com, (-0.49, -0.31, 1.112), (0.112, 0.126, 0.106), rot=(0, 0, math.radians(-24)), bevel=0.009, mat_idx=M["M_Gunmetal"])
add_cyl(bm_com, (-0.516, -0.375, 1.112), 0.039, 0.039, 0.028, segs=14, rot=(math.pi/2, 0, math.radians(-24)), mat_idx=M["M_DarkSteel"])
add_cyl(bm_com, (-0.522, -0.388, 1.112), 0.029, 0.029, 0.010, segs=14, rot=(math.pi/2, 0, math.radians(-24)), mat_idx=M["M_BridgeGlass"])

comms_obj = new_mesh_obj("comms_radar_array", bm_com)
assign_all_mats(comms_obj)

# -------------------------------------------------------------------------
# Uniform scale normalization to exact baseline height (1.5356 m), grounded at Z=0
# -------------------------------------------------------------------------
MESH_OBJS = [hull_obj, bay_obj, legs_obj, thr_obj, pods_obj, bridge_obj, comms_obj]
z_min = min(min((obj.matrix_world @ v.co).z for v in obj.data.vertices) for obj in MESH_OBJS)
z_max = max(max((obj.matrix_world @ v.co).z for v in obj.data.vertices) for obj in MESH_OBJS)
scale_f = 1.5356 / (z_max - z_min)
for obj in MESH_OBJS:
    for v in obj.data.vertices:
        v.co = Vector((v.co.x * scale_f, v.co.y * scale_f, (v.co.z - z_min) * scale_f))
    obj.data.update()
    for p in obj.data.polygons:
        p.use_smooth = False

# -------------------------------------------------------------------------
# Shared 2K UV Atlas + Cycles Baking (24 samples)
# -------------------------------------------------------------------------
bpy.ops.object.select_all(action='DESELECT')
for obj in MESH_OBJS:
    obj.select_set(True)
bpy.context.view_layer.objects.active = hull_obj
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.006, area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
bpy.ops.object.mode_set(mode='OBJECT')

def bake_normal(out_path):
    img = bpy.data.images.new("BakeNormal", width=BAKE_RES, height=BAKE_RES, alpha=False)
    img.colorspace_settings.name = 'Non-Color'
    temp_nodes = []
    for mat in ALL_MATS:
        nt = mat.node_tree
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = img
        nt.nodes.active = tex
        temp_nodes.append((mat, tex))
    scene.render.bake.use_selected_to_active = False
    scene.render.bake.margin = 6
    bpy.ops.object.select_all(action='DESELECT')
    for obj in MESH_OBJS:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = hull_obj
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
    for mat in ALL_MATS:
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
    for obj in MESH_OBJS:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = hull_obj
    bpy.ops.object.bake(type='EMIT')
    img.filepath_raw = out_path
    img.file_format = 'PNG'
    img.save()
    for mat, tex, emit in temp_nodes:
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
    scale = min(1.0, es / 3.6) if es > 0 else 0.0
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

baked_mat = bpy.data.materials.new("Vanguard_Ares_Lander_PBR")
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
nmap.inputs['Strength'].default_value = 0.78
nt.links.new(t_nrm.outputs['Color'], nmap.inputs['Color'])
nt.links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])

img_emi = bpy.data.images.load(emissive_path); img_emi.colorspace_settings.name = 'sRGB'
t_emi = nt.nodes.new('ShaderNodeTexImage'); t_emi.image = img_emi
nt.links.new(t_emi.outputs['Color'], bsdf.inputs['Emission Color'])
bsdf.inputs['Emission Strength'].default_value = 3.0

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
print(f"EXPORTED OK: {OUT_GLB} ({fsize:,} bytes, header verified, scale_f={scale_f:.4f})")
