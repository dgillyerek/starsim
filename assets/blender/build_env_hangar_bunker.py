import bpy, bmesh, math, os, sys, struct
from mathutils import Vector, Matrix
import numpy as np
from PIL import Image

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT_GLB = "/workspace/starsim-all-assets/env_hangar_bunker/final/env_hangar_bunker.glb"
TEX_DIR = "/workspace/starsim-all-assets/env_hangar_bunker/work/tex_final_2k"
TEX_SIZE = 2048
BAKE_SAMPLES = 20
TARGET_HEIGHT = 3.4500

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

os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = BAKE_SAMPLES
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 2
scene.cycles.diffuse_bounces = 1
scene.cycles.glossy_bounces = 1
scene.cycles.ao_bounces = 2
scene.world = bpy.data.worlds.new("BakeWorld")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (1.0, 1.0, 1.0, 1.0)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 1.0

# ---------------------------------------------------------------------------
# Procedural Materials (Tuned for photoreal weathered concrete & gunmetal)
# ---------------------------------------------------------------------------
def make_concrete_mat(name, base_rgb, dark_rgb, dirt_rgb, rough_lo=0.84, rough_hi=0.95, bump_str=0.30, z_dirt_max=1.35):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep_xyz = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep_xyz.inputs["Vector"])

    # Macro concrete mottling
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 1.30
    n1.inputs["Detail"].default_value = 10.0
    n1.inputs["Roughness"].default_value = 0.70
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    # Medium concrete weathering blotches
    n_med = nt.nodes.new("ShaderNodeTexNoise")
    n_med.inputs["Scale"].default_value = 4.8
    n_med.inputs["Detail"].default_value = 9.0
    n_med.inputs["Roughness"].default_value = 0.68
    nt.links.new(tc.outputs["Object"], n_med.inputs["Vector"])

    # Fine pitting
    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 22.0
    n2.inputs["Detail"].default_value = 10.0
    n2.inputs["Roughness"].default_value = 0.74
    nt.links.new(tc.outputs["Object"], n2.inputs["Vector"])

    # Vertical rain streaking
    mp_streak = nt.nodes.new("ShaderNodeMapping")
    mp_streak.inputs["Scale"].default_value = (2.9, 2.9, 0.32)
    nt.links.new(tc.outputs["Object"], mp_streak.inputs["Vector"])
    n_streak = nt.nodes.new("ShaderNodeTexNoise")
    n_streak.inputs["Scale"].default_value = 2.3
    n_streak.inputs["Detail"].default_value = 7.0
    n_streak.inputs["Roughness"].default_value = 0.65
    nt.links.new(mp_streak.outputs["Vector"], n_streak.inputs["Vector"])

    mix_noise = nt.nodes.new("ShaderNodeMix")
    mix_noise.data_type = 'FLOAT'
    mix_noise.inputs["Factor"].default_value = 0.50
    nt.links.new(n1.outputs["Fac"], mix_noise.inputs["A"])
    nt.links.new(n_streak.outputs["Fac"], mix_noise.inputs["B"])

    cr1 = nt.nodes.new("ShaderNodeValToRGB")
    cr1.color_ramp.elements[0].position = 0.28
    cr1.color_ramp.elements[0].color = (*dark_rgb, 1.0)
    cr1.color_ramp.elements[1].position = 0.72
    cr1.color_ramp.elements[1].color = (*base_rgb, 1.0)
    nt.links.new(mix_noise.outputs["Result"], cr1.inputs["Fac"])

    # Lower-wall warm brownish-tan dirt/grime gradient
    mr_z = nt.nodes.new("ShaderNodeMapRange")
    mr_z.inputs["From Min"].default_value = 0.14
    mr_z.inputs["From Max"].default_value = z_dirt_max
    mr_z.inputs["To Min"].default_value = 0.54
    mr_z.inputs["To Max"].default_value = 0.0
    mr_z.clamp = True
    nt.links.new(sep_xyz.outputs["Z"], mr_z.inputs["Value"])

    mix_dirt = nt.nodes.new("ShaderNodeMix")
    mix_dirt.data_type = 'RGBA'
    nt.links.new(mr_z.outputs["Result"], mix_dirt.inputs["Factor"])
    nt.links.new(cr1.outputs["Color"], mix_dirt.inputs["A"])
    mix_dirt.inputs["B"].default_value = (*dirt_rgb, 1.0)

    # Edge wear lightening on sharp concrete bevels
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    cr_edge = nt.nodes.new("ShaderNodeValToRGB")
    cr_edge.color_ramp.elements[0].position = 0.512
    cr_edge.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cr_edge.color_ramp.elements[1].position = 0.560
    cr_edge.color_ramp.elements[1].color = (0.38, 0.38, 0.38, 1.0)
    nt.links.new(geom.outputs["Pointiness"], cr_edge.inputs["Fac"])
    mix_e = nt.nodes.new("ShaderNodeMix")
    mix_e.data_type = 'RGBA'
    nt.links.new(cr_edge.outputs["Color"], mix_e.inputs["Factor"])
    nt.links.new(mix_dirt.outputs["Result"], mix_e.inputs["A"])
    mix_e.inputs["B"].default_value = (base_rgb[0]*1.48, base_rgb[1]*1.48, base_rgb[2]*1.44, 1.0)

    # Medium blotch multiply for authentic cast concrete texture
    mix_fine = nt.nodes.new("ShaderNodeMix")
    mix_fine.data_type = 'RGBA'
    mix_fine.blend_type = 'MULTIPLY'
    mix_fine.inputs["Factor"].default_value = 0.32
    nt.links.new(mix_e.outputs["Result"], mix_fine.inputs["A"])
    nt.links.new(n_med.outputs["Color"], mix_fine.inputs["B"])

    # Strong crevice AO baked into albedo
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.62
    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.blend_type = 'MULTIPLY'
    mix_ao.inputs["Factor"].default_value = 0.56
    nt.links.new(mix_fine.outputs["Result"], mix_ao.inputs["A"])
    nt.links.new(ao.outputs["AO"], mix_ao.inputs["B"])

    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.inputs["From Min"].default_value = 0.25
    mr_r.inputs["From Max"].default_value = 0.78
    mr_r.inputs["To Min"].default_value = rough_lo
    mr_r.inputs["To Max"].default_value = rough_hi
    mr_r.clamp = True
    nt.links.new(n1.outputs["Fac"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])
    bsdf.inputs["Metallic"].default_value = 0.0

    mix_b = nt.nodes.new("ShaderNodeMix")
    mix_b.data_type = 'FLOAT'
    mix_b.inputs["Factor"].default_value = 0.62
    nt.links.new(n1.outputs["Fac"], mix_b.inputs["A"])
    nt.links.new(n2.outputs["Fac"], mix_b.inputs["B"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_str
    bump.inputs["Distance"].default_value = 0.020
    nt.links.new(mix_b.outputs["Result"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

def make_steel_mat(name, base_rgb, dark_rgb, edge_rgb, metallic=0.38, rough_lo=0.48, rough_hi=0.66, bump_str=0.18):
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
    n1.inputs["Detail"].default_value = 9.0
    n1.inputs["Roughness"].default_value = 0.66
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 20.0
    n2.inputs["Detail"].default_value = 8.0
    n2.inputs["Roughness"].default_value = 0.68
    nt.links.new(tc.outputs["Object"], n2.inputs["Vector"])

    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.28
    cr.color_ramp.elements[0].color = (*dark_rgb, 1.0)
    cr.color_ramp.elements[1].position = 0.74
    cr.color_ramp.elements[1].color = (*base_rgb, 1.0)
    nt.links.new(n1.outputs["Fac"], cr.inputs["Fac"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    cr_edge = nt.nodes.new("ShaderNodeValToRGB")
    cr_edge.color_ramp.elements[0].position = 0.510
    cr_edge.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cr_edge.color_ramp.elements[1].position = 0.556
    cr_edge.color_ramp.elements[1].color = (0.50, 0.50, 0.50, 1.0)
    nt.links.new(geom.outputs["Pointiness"], cr_edge.inputs["Fac"])

    mix_e = nt.nodes.new("ShaderNodeMix")
    mix_e.data_type = 'RGBA'
    nt.links.new(cr_edge.outputs["Color"], mix_e.inputs["Factor"])
    nt.links.new(cr.outputs["Color"], mix_e.inputs["A"])
    mix_e.inputs["B"].default_value = (*edge_rgb, 1.0)

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.42
    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.blend_type = 'MULTIPLY'
    mix_ao.inputs["Factor"].default_value = 0.50
    nt.links.new(mix_e.outputs["Result"], mix_ao.inputs["A"])
    nt.links.new(ao.outputs["AO"], mix_ao.inputs["B"])

    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.inputs["From Min"].default_value = 0.25
    mr_r.inputs["From Max"].default_value = 0.78
    mr_r.inputs["To Min"].default_value = rough_lo
    mr_r.inputs["To Max"].default_value = rough_hi
    mr_r.clamp = True
    nt.links.new(n1.outputs["Fac"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])
    bsdf.inputs["Metallic"].default_value = metallic

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_str
    bump.inputs["Distance"].default_value = 0.012
    nt.links.new(n2.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

def make_hazard_mat(name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (math.radians(45), math.radians(45), 0.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = 'BANDS'
    wave.bands_direction = 'X'
    wave.inputs["Scale"].default_value = 6.2
    wave.inputs["Distortion"].default_value = 0.0
    nt.links.new(mp.outputs["Vector"], wave.inputs["Vector"])

    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.interpolation = 'CONSTANT'
    cr.color_ramp.elements[0].position = 0.0
    cr.color_ramp.elements[0].color = (0.020, 0.022, 0.024, 1.0)
    cr.color_ramp.elements[1].position = 0.50
    cr.color_ramp.elements[1].color = (0.56, 0.36, 0.042, 1.0)
    nt.links.new(wave.outputs["Fac"], cr.inputs["Fac"])

    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 9.0
    n1.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])
    mix_d = nt.nodes.new("ShaderNodeMix")
    mix_d.data_type = 'RGBA'
    mix_d.blend_type = 'MULTIPLY'
    mix_d.inputs["Factor"].default_value = 0.22
    nt.links.new(cr.outputs["Color"], mix_d.inputs["A"])
    nt.links.new(n1.outputs["Color"], mix_d.inputs["B"])

    nt.links.new(mix_d.outputs["Result"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.64
    bsdf.inputs["Metallic"].default_value = 0.06
    return mat

def make_dark_recess_mat(name, rgb=(0.020, 0.022, 0.024)):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.85
    bsdf.inputs["Metallic"].default_value = 0.18
    return mat

mat_concrete  = make_concrete_mat("Concrete_Main",  (0.195, 0.198, 0.190), (0.092, 0.096, 0.092), (0.142, 0.122, 0.098), 0.84, 0.95, 0.30, 1.35)
mat_apron     = make_concrete_mat("Concrete_Apron", (0.125, 0.110, 0.092), (0.072, 0.064, 0.054), (0.105, 0.086, 0.066), 0.89, 0.97, 0.28, 0.55)
mat_ribs      = make_steel_mat("Steel_Ribs",   (0.128, 0.134, 0.142), (0.064, 0.068, 0.074), (0.26, 0.27, 0.28), metallic=0.38, rough_lo=0.48, rough_hi=0.66, bump_str=0.16)
mat_door      = make_steel_mat("Steel_Door",   (0.134, 0.134, 0.128), (0.072, 0.072, 0.068), (0.24, 0.24, 0.23), metallic=0.40, rough_lo=0.48, rough_hi=0.64, bump_str=0.18)
mat_door_dark = make_steel_mat("Steel_Door_Dark", (0.092, 0.092, 0.088), (0.052, 0.052, 0.050), (0.15, 0.15, 0.14), metallic=0.40, rough_lo=0.54, rough_hi=0.70, bump_str=0.20)
mat_crates    = make_steel_mat("Steel_Crates", (0.135, 0.140, 0.146), (0.070, 0.074, 0.078), (0.25, 0.26, 0.27), metallic=0.36, rough_lo=0.50, rough_hi=0.66, bump_str=0.16)
mat_hazard    = make_hazard_mat("Hazard_Stripes")
mat_recess    = make_dark_recess_mat("Dark_Recess", (0.020, 0.022, 0.024))
mat_seam      = make_dark_recess_mat("Concrete_Seam", (0.055, 0.053, 0.048))

ALL_BAKED_MATS = [mat_concrete, mat_apron, mat_ribs, mat_door, mat_door_dark, mat_crates, mat_hazard, mat_recess, mat_seam]
MAT_IDX = {m.name: idx for idx, m in enumerate(ALL_BAKED_MATS)}

bm = bmesh.new()

def tag_faces(faces, mat_name):
    idx = MAT_IDX[mat_name]
    for f in faces:
        if f.is_valid:
            f.material_index = idx
            f.smooth = False

def add_box(cx, cy, cz, sx, sy, sz, mat_name, bevel_w=0.0, rot=(0, 0, 0)):
    mat_t = Matrix.Translation((cx, cy, cz))
    mat_r = Matrix.Rotation(rot[2], 4, 'Z') @ Matrix.Rotation(rot[1], 4, 'Y') @ Matrix.Rotation(rot[0], 4, 'X')
    mat_s = Matrix.Diagonal((sx, sy, sz, 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=mat_t @ mat_r @ mat_s)
    verts = res["verts"]
    faces = list({f for v in verts for f in v.link_faces})
    edges = list({e for v in verts for e in v.link_edges})
    if bevel_w > 0:
        b = bmesh.ops.bevel(bm, geom=edges, offset=bevel_w, segments=1, affect='EDGES', clamp_overlap=True)
        faces = list(set(faces) | set(b["faces"]))
    tag_faces(faces, mat_name)
    return faces

def add_prism_xz(profile_xz, y0, y1, mat_name, bevel_w=0.0):
    v0 = [bm.verts.new((x, y0, z)) for (x, z) in profile_xz]
    v1 = [bm.verts.new((x, y1, z)) for (x, z) in profile_xz]
    n = len(profile_xz)
    faces = []
    for k in range(n):
        kn = (k + 1) % n
        faces.append(bm.faces.new((v0[k], v0[kn], v1[kn], v1[k])))
    faces.append(bm.faces.new(list(reversed(v0))))
    faces.append(bm.faces.new(v1))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    if bevel_w > 0:
        edges = list({e for f in faces for e in f.edges})
        b = bmesh.ops.bevel(bm, geom=edges, offset=bevel_w, segments=1, affect='EDGES', clamp_overlap=True)
        faces = list(set(faces) | set(b["faces"]))
    tag_faces(faces, mat_name)
    return faces

def add_prism_xy(profile_xy, z0, z1, mat_name, bevel_w=0.0):
    v0 = [bm.verts.new((x, y, z0)) for (x, y) in profile_xy]
    v1 = [bm.verts.new((x, y, z1)) for (x, y) in profile_xy]
    n = len(profile_xy)
    faces = []
    for k in range(n):
        kn = (k + 1) % n
        faces.append(bm.faces.new((v0[k], v0[kn], v1[kn], v1[k])))
    faces.append(bm.faces.new(list(reversed(v0))))
    faces.append(bm.faces.new(v1))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    if bevel_w > 0:
        edges = list({e for f in faces for e in f.edges})
        b = bmesh.ops.bevel(bm, geom=edges, offset=bevel_w, segments=1, affect='EDGES', clamp_overlap=True)
        faces = list(set(faces) | set(b["faces"]))
    tag_faces(faces, mat_name)
    return faces

def add_cyl(p0, p1, radius, segs, mat_name):
    v0, v1 = Vector(p0), Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
        return
    mid = (v0 + v1) * 0.5
    q = Vector((0, 0, 1)).rotation_difference(dv.normalized())
    mat = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
    res = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius, depth=length, matrix=mat)
    faces = list({f for v in res["verts"] for f in v.link_faces})
    tag_faces(faces, mat_name)

# ---------------------------------------------------------------------------
# PROPORTIONS: Exact concept art silhouette (10.20 x 9.65 x 3.45)
# ---------------------------------------------------------------------------
PAD_W = 5.10
PAD_Y_FRONT = -4.70
PAD_Y_BACK  =  4.94
PAD_CH = 0.72
PAD_H = 0.24

# 1. CHAMFERED CONCRETE FOUNDATION PAD + WARM WEATHERED DRIVEWAY APRON
pad_poly = [
    (-PAD_W + PAD_CH, PAD_Y_FRONT),
    ( PAD_W - PAD_CH, PAD_Y_FRONT),
    ( PAD_W,          PAD_Y_FRONT + PAD_CH),
    ( PAD_W,          PAD_Y_BACK  - PAD_CH),
    ( PAD_W - PAD_CH, PAD_Y_BACK),
    (-PAD_W + PAD_CH, PAD_Y_BACK),
    (-PAD_W,          PAD_Y_BACK  - PAD_CH),
    (-PAD_W,          PAD_Y_FRONT + PAD_CH),
]
add_prism_xy(pad_poly, 0.0, 0.18, "Concrete_Main", bevel_w=0.018)

APRON_X = 2.94
APRON_Y_BACK = -3.10
add_prism_xy([
    (-PAD_W + PAD_CH, PAD_Y_FRONT),
    (-APRON_X,        PAD_Y_FRONT),
    (-APRON_X,        APRON_Y_BACK),
    (-PAD_W,          APRON_Y_BACK),
    (-PAD_W,          PAD_Y_FRONT + PAD_CH),
], 0.16, PAD_H, "Concrete_Main", bevel_w=0.02)
add_prism_xy([
    ( APRON_X,        PAD_Y_FRONT),
    ( PAD_W - PAD_CH, PAD_Y_FRONT),
    ( PAD_W,          PAD_Y_FRONT + PAD_CH),
    ( PAD_W,          APRON_Y_BACK),
    ( APRON_X,        APRON_Y_BACK),
], 0.16, PAD_H, "Concrete_Main", bevel_w=0.02)
add_prism_xy([
    (-PAD_W,          APRON_Y_BACK),
    ( PAD_W,          APRON_Y_BACK),
    ( PAD_W,          PAD_Y_BACK - PAD_CH),
    ( PAD_W - PAD_CH, PAD_Y_BACK),
    (-PAD_W + PAD_CH, PAD_Y_BACK),
    (-PAD_W,          PAD_Y_BACK - PAD_CH),
], 0.16, PAD_H, "Concrete_Main", bevel_w=0.02)

# Driveway apron slab (warmer dusty concrete, subtle weathered expansion joints)
add_box(0.0, -3.90, 0.175, APRON_X * 2.0 - 0.02, 1.60, 0.03, "Concrete_Apron", bevel_w=0.008)
for sx in (-1.02, 1.02):
    add_box(sx, -3.90, 0.191, 0.018, 1.56, 0.006, "Concrete_Seam")
# Curb hazard stripe strips right along the driveway curb step
for sx in (-1, 1):
    add_box(sx * (APRON_X + 0.07), -4.35, PAD_H + 0.006, 0.15, 0.58, 0.015, "Hazard_Stripes")

# ---------------------------------------------------------------------------
# 2. MAIN CONCRETE BUNKER SHELL & FRONT PORTAL
# ---------------------------------------------------------------------------
BW = 3.88
BS_Z = 2.00
BR_X = 2.66
BR_Z = 3.08
Y_FRONT = -3.72
Y_RECESS = -2.98
Y_BACK = 4.18

shell_profile = [
    (-BW,   0.20),
    ( BW,   0.20),
    ( BW,   BS_Z),
    ( BR_X, BR_Z),
    (-BR_X, BR_Z),
    (-BW,   BS_Z),
]
add_prism_xz(shell_profile, Y_RECESS, Y_BACK, "Concrete_Main", bevel_w=0.045)

BAY_X = 2.94
BAY_Z = 2.38
for sx in (-1, 1):
    pts = [
        (sx * BAY_X, 0.20),
        (sx * BW,    0.20),
        (sx * BW,    BS_Z),
        (sx * BR_X,  BR_Z),
        (sx * (BAY_X - 0.36), BR_Z),
        (sx * (BAY_X - 0.36), BAY_Z),
        (sx * BAY_X, BAY_Z - 0.36),
    ]
    if sx < 0:
        pts = list(reversed(pts))
    add_prism_xz(pts, Y_FRONT, Y_RECESS + 0.08, "Concrete_Main", bevel_w=0.045)

brow_pts = [
    (-BR_X, BR_Z),
    ( BR_X, BR_Z),
    ( BAY_X - 0.32, BAY_Z),
    (-BAY_X + 0.32, BAY_Z),
]
add_prism_xz(brow_pts, Y_FRONT, Y_RECESS + 0.08, "Concrete_Main", bevel_w=0.045)

# Two bold dark metallic trim ribs wrapping over the front brow flanking the blast door
for sx in (-1, 1):
    # Top strap on roof from front brow back to Rib 1
    add_box(sx * 2.18, -3.02, BR_Z + 0.055, 0.26, 1.48, 0.12, "Steel_Ribs", bevel_w=0.022)
    # Front brow vertical strap wrapping down to door lintel
    add_box(sx * 2.18, Y_FRONT - 0.045, 2.74, 0.26, 0.14, 0.78, "Steel_Ribs", bevel_w=0.022)
    # Subtle segment seam on front brow trim rib
    add_box(sx * 2.18, Y_FRONT - 0.06, 2.74, 0.27, 0.05, 0.03, "Dark_Recess")

# Subtle concrete roof panel seam lines
for y_seam in (-0.95, 1.85):
    add_box(0.0, y_seam, BR_Z + 0.008, 5.05, 0.028, 0.014, "Concrete_Seam")
add_box(0.0, 0.50, BR_Z + 0.008, 0.028, 5.40, 0.014, "Concrete_Seam")

# ---------------------------------------------------------------------------
# 3. THREE MASSIVE MODULAR STRUCTURAL ARCH RIBS WITH SPLAYED BUTTRESSES
# ---------------------------------------------------------------------------
RIB_YS = [-2.32, 0.50, 3.28]

def build_arch_rib(yc):
    off = 0.25
    rib_outer = [
        (-(BW + off), 0.22),
        (-(BW + off), BS_Z + 0.10),
        (-(BR_X + 0.08), BR_Z + off),
        ( (BR_X + 0.08), BR_Z + off),
        ( (BW + off), BS_Z + 0.10),
        ( (BW + off), 0.22),
        ( (BW - 0.06), 0.22),
        ( (BW - 0.06), BS_Z - 0.02),
        ( (BR_X - 0.04), BR_Z - 0.04),
        (-(BR_X - 0.04), BR_Z - 0.04),
        (-(BW - 0.06), BS_Z - 0.02),
        (-(BW - 0.06), 0.22),
    ]
    add_prism_xz(rib_outer, yc - 0.24, yc + 0.24, "Steel_Ribs", bevel_w=0.028)

    off2 = 0.35
    rib_spine = [
        (-(BW + off2), 1.48),
        (-(BW + off2), BS_Z + 0.14),
        (-(BR_X + 0.12), BR_Z + off2),
        ( (BR_X + 0.12), BR_Z + off2),
        ( (BW + off2), BS_Z + 0.14),
        ( (BW + off2), 1.48),
        ( (BW + 0.10), 1.48),
        ( (BW + 0.10), BS_Z + 0.04),
        ( (BR_X + 0.02), BR_Z + 0.12),
        (-(BR_X + 0.02), BR_Z + 0.12),
        (-(BW + 0.10), BS_Z + 0.04),
        (-(BW + 0.10), 1.48),
    ]
    add_prism_xz(rib_spine, yc - 0.12, yc + 0.12, "Steel_Ribs", bevel_w=0.022)

    # Modular recessed transverse joint seams on top & sloped flanks of arch rib
    for sx_j in (-1.45, 0.0, 1.45):
        add_box(sx_j, yc, BR_Z + off2 + 0.005, 0.04, 0.49, 0.04, "Dark_Recess")
    for sx in (-1, 1):
        # Shoulder bend joint seam
        add_box(sx * (BR_X + 0.10), yc, BR_Z + 0.22, 0.18, 0.49, 0.04, "Dark_Recess", rot=(0, sx * math.radians(42), 0))
        add_box(sx * (BW + 0.28), yc, BS_Z + 0.08, 0.18, 0.49, 0.04, "Dark_Recess")

    for sx in (-1, 1):
        foot_pts = [
            (sx * (BW - 0.02), 0.20),
            (sx * (BW + 0.64), 0.20),
            (sx * (BW + 0.64), 0.36),
            (sx * (BW + 0.35), 1.56),
            (sx * (BW - 0.02), 1.56),
        ]
        if sx < 0:
            foot_pts = list(reversed(foot_pts))
        add_prism_xz(foot_pts, yc - 0.26, yc + 0.26, "Steel_Ribs", bevel_w=0.024)
        add_box(sx * (BW + 0.34), yc, 0.26, 0.70, 0.64, 0.10, "Steel_Ribs", bevel_w=0.016)

for yc in RIB_YS:
    build_arch_rib(yc)

# Longitudinal roof edge rails & pipes connecting the 3 ribs
for sx in (-1, 1):
    add_box(sx * (BR_X + 0.04), 0.48, BR_Z + 0.12, 0.24, 5.75, 0.16, "Steel_Ribs", bevel_w=0.022)
    add_cyl((sx * (BR_X + 0.20), -2.32, BR_Z + 0.01), (sx * (BR_X + 0.20), 3.28, BR_Z + 0.01), 0.062, 10, "Steel_Crates")
    for yp in (-1.35, -0.35, 1.40, 2.40):
        add_cyl((sx * (BR_X + 0.20), yp - 0.045, BR_Z + 0.01), (sx * (BR_X + 0.20), yp + 0.045, BR_Z + 0.01), 0.085, 10, "Steel_Ribs")

# ---------------------------------------------------------------------------
# 4. RECESSED DOUBLE BLAST DOORS (CRISP 2x2 OCTAGONAL PANELS!) & HAZARD JAMBS
# ---------------------------------------------------------------------------
DOOR_Y = -3.04
frame_outer = [
    (-2.68, 0.20), (-2.68, 2.00), (-2.28, 2.36), (2.28, 2.36), (2.68, 2.00), (2.68, 0.20),
    ( 2.32, 0.20), ( 2.32, 1.88), ( 2.02, 2.18), (-2.02, 2.18), (-2.32, 1.88), (-2.32, 0.20),
]
add_prism_xz(frame_outer, DOOR_Y - 0.24, DOOR_Y + 0.08, "Steel_Ribs", bevel_w=0.024)

# Prominent diagonal yellow-and-black hazard stripe vertical jamb panels on BOTH sides!
for sx in (-1, 1):
    add_box(sx * 2.50, DOOR_Y - 0.29, 1.08, 0.23, 0.065, 1.70, "Hazard_Stripes", bevel_w=0.008, rot=(0, 0, sx * math.radians(-12)))

# Wide Double Blast Doors: clean 2x2 octagonal recessed armor panels per half + paired center lock handles
for sx in (-1, 1):
    cx = sx * 1.16
    dw = 2.26
    dh = 2.00
    cz = 0.20 + dh * 0.5
    # Back recessed panel plate
    add_box(cx, DOOR_Y + 0.03, cz, dw, 0.10, dh, "Steel_Door_Dark", bevel_w=0.01)

    bar_t = 0.14
    bar_d = 0.09
    fy = DOOR_Y - 0.045
    # Outer perimeter frame bars
    add_box(cx, fy, 0.20 + bar_t * 0.5, dw, bar_d, bar_t, "Steel_Door", bevel_w=0.016)
    add_box(cx, fy, 0.20 + dh - bar_t * 0.5, dw, bar_d, bar_t, "Steel_Door", bevel_w=0.016)
    add_box(cx - dw * 0.5 + bar_t * 0.5, fy, cz, bar_t, bar_d, dh, "Steel_Door", bevel_w=0.016)
    add_box(cx + dw * 0.5 - bar_t * 0.5, fy, cz, bar_t, bar_d, dh, "Steel_Door", bevel_w=0.016)
    # Central horizontal & vertical structural cross-bars dividing into 2x2 bays
    add_box(cx, fy, cz, dw - 0.04, bar_d, 0.15, "Steel_Door", bevel_w=0.016)
    add_box(cx, fy, cz, 0.15, bar_d, dh - 0.04, "Steel_Door", bevel_w=0.016)

    # Inside each of the 4 rectangular sub-panels, add clean triangular/beveled corner gussets to create crisp octagonal recesses!
    for dx in (-1, 1):
        for dz in (-1, 1):
            px = cx + dx * 0.52
            pz = cz + dz * 0.46
            # 4 small diagonal corner chamfers around the perimeter of each sub-panel
            for cdx in (-1, 1):
                for cdz in (-1, 1):
                    ang = math.radians(45) if (cdx * cdz > 0) else math.radians(-45)
                    add_box(px + cdx * 0.34, fy, pz + cdz * 0.30, 0.22, bar_d * 0.92, 0.08, "Steel_Door", bevel_w=0.01, rot=(0, ang, 0))

    # Paired vertical center door lock / handle housing right near x = 0 seam
    add_box(sx * 0.15, fy - 0.03, cz, 0.16, 0.09, 0.54, "Steel_Door", bevel_w=0.018)
    add_box(sx * 0.15, fy - 0.06, cz, 0.07, 0.05, 0.32, "Steel_Ribs", bevel_w=0.01)

# Center vertical seam recess + bottom sliding track rail
add_box(0.0, DOOR_Y - 0.02, 1.20, 0.045, 0.14, 2.00, "Dark_Recess")
add_box(0.0, DOOR_Y - 0.14, 0.21, 4.68, 0.18, 0.04, "Steel_Ribs")

# ---------------------------------------------------------------------------
# 5. CAGED ENTRANCE SCONCES, KEYPADS & FRONT CORNER BUMPERS
# ---------------------------------------------------------------------------
for sx in (-1, 1):
    wx = sx * (BAY_X - 0.04)
    wy = -3.46
    wz = 1.56
    add_box(wx, wy, wz, 0.09, 0.17, 0.26, "Steel_Ribs", bevel_w=0.01)
    add_box(wx - sx * 0.06, wy, wz + 0.11, 0.15, 0.17, 0.045, "Steel_Ribs", bevel_w=0.008)
    add_box(wx - sx * 0.06, wy, wz - 0.11, 0.13, 0.15, 0.038, "Steel_Ribs", bevel_w=0.008)
    # Protective vertical cage bars around bulb
    for dy_bar in (-0.05, 0.05):
        add_box(wx - sx * 0.145, wy + dy_bar, wz, 0.018, 0.018, 0.19, "Steel_Ribs")
    # Control keypad box below sconce
    add_box(wx - sx * 0.03, wy + 0.12, 1.00, 0.08, 0.16, 0.36, "Steel_Ribs", bevel_w=0.01)

    # Outer front corner armored ribbed bumpers
    bx = sx * 3.74
    by = -3.96
    add_box(bx, by, 0.46, 0.50, 0.50, 0.56, "Steel_Crates", bevel_w=0.026)
    for rx in (-0.14, 0.0, 0.14):
        add_box(bx + rx, by - 0.26, 0.46, 0.062, 0.08, 0.52, "Steel_Ribs", bevel_w=0.01)
    add_box(bx, by + 0.04, 0.76, 0.48, 0.38, 0.16, "Steel_Crates", bevel_w=0.02, rot=(math.radians(22), 0, 0))

    # Inner corner curb bumper just inside front arch
    add_box(sx * 3.02, -3.60, 0.44, 0.26, 0.36, 0.48, "Steel_Ribs", bevel_w=0.02)

# ---------------------------------------------------------------------------
# 6. ROOF EQUIPMENT: DUAL-FAN HVAC UNITS & SQUARE ACCESS HATCHES
# ---------------------------------------------------------------------------
def add_hvac_unit(cx, cy, z_base, flip_pipes=1):
    add_box(cx, cy, z_base + 0.15, 1.54, 1.06, 0.30, "Steel_Crates", bevel_w=0.032)
    add_box(cx, cy - 0.54, z_base + 0.15, 1.18, 0.03, 0.16, "Dark_Recess")
    add_box(cx, cy + 0.54, z_base + 0.15, 1.18, 0.03, 0.16, "Dark_Recess")
    for dx in (-0.38, 0.38):
        fx = cx + dx
        add_cyl((fx, cy, z_base + 0.30), (fx, cy, z_base + 0.345), 0.31, 18, "Steel_Ribs")
        add_cyl((fx, cy, z_base + 0.31), (fx, cy, z_base + 0.35), 0.25, 18, "Dark_Recess")
        add_cyl((fx, cy, z_base + 0.30), (fx, cy, z_base + 0.355), 0.088, 12, "Steel_Crates")
        add_box(fx, cy, z_base + 0.345, 0.52, 0.028, 0.02, "Steel_Ribs")
        add_box(fx, cy, z_base + 0.345, 0.028, 0.52, 0.02, "Steel_Ribs")
    for dy in (-0.18, 0.18):
        px0 = cx + flip_pipes * 0.74
        px1 = cx + flip_pipes * 0.98
        py = cy + dy
        add_cyl((px0, py, z_base + 0.17), (px1, py, z_base + 0.17), 0.062, 10, "Steel_Ribs")
        add_cyl((px1, py, z_base + 0.17), (px1, py, z_base - 0.02), 0.062, 10, "Steel_Ribs")

def add_roof_hatch(cx, cy, z_base):
    add_box(cx, cy, z_base + 0.05, 1.06, 0.98, 0.10, "Steel_Ribs", bevel_w=0.022)
    add_box(cx, cy, z_base + 0.11, 0.90, 0.82, 0.06, "Steel_Crates", bevel_w=0.02)
    for dx in (-0.25, 0.25):
        add_box(cx + dx, cy + 0.45, z_base + 0.11, 0.12, 0.09, 0.06, "Steel_Ribs", bevel_w=0.01)
    add_box(cx, cy - 0.28, z_base + 0.15, 0.25, 0.055, 0.04, "Steel_Ribs", bevel_w=0.008)

add_hvac_unit(-1.24, -0.92, BR_Z, flip_pipes=1)
add_roof_hatch( 1.20, -0.92, BR_Z)
add_roof_hatch(-1.20,  1.88, BR_Z)
add_hvac_unit( 1.24,  1.88, BR_Z, flip_pipes=-1)

add_cyl((-0.40, 1.88, BR_Z + 0.05), (-0.40, 3.06, BR_Z + 0.05), 0.046, 8, "Steel_Ribs")
add_cyl((-0.25, 1.88, BR_Z + 0.05), (-0.25, 3.06, BR_Z + 0.05), 0.046, 8, "Steel_Ribs")

# ---------------------------------------------------------------------------
# 7. SIDE WALL LOUVERED VENTS, PIPES & EXTERIOR CARGO CRATES
# ---------------------------------------------------------------------------
slope_dx = BW - BR_X
slope_dz = BR_Z - BS_Z
slope_ang = math.atan2(slope_dz, slope_dx)
mid_sx = (BW + BR_X) * 0.5
mid_sz = (BS_Z + BR_Z) * 0.5

def add_sloped_vent(sx, yc):
    rot_y = -sx * (math.pi * 0.5 - slope_ang)
    add_box(sx * (mid_sx + 0.03), yc, mid_sz + 0.03, 0.13, 1.04, 0.72, "Steel_Ribs", bevel_w=0.016, rot=(0, rot_y, 0))
    add_box(sx * (mid_sx + 0.04), yc, mid_sz + 0.04, 0.08, 0.90, 0.60, "Dark_Recess", rot=(0, rot_y, 0))
    for k in range(-3, 4):
        off_t = k * 0.078
        tx = -sx * math.cos(slope_ang) * off_t
        tz = math.sin(slope_ang) * off_t
        add_box(sx * (mid_sx + 0.06) + tx, yc, mid_sz + 0.06 + tz, 0.075, 0.88, 0.038, "Steel_Crates", bevel_w=0.004, rot=(0, rot_y + sx * 0.28, 0))

for sx in (-1, 1):
    for yc in (-0.92, 1.88):
        add_sloped_vent(sx, yc)

def add_crate_x(cx, cy, sx_w, sy_l, sz_h, mat_name="Steel_Crates"):
    cz = PAD_H + sz_h * 0.5
    add_box(cx, cy, cz, sx_w, sy_l, sz_h, mat_name, bevel_w=0.022)
    add_box(cx, cy, PAD_H + sz_h - 0.03, sx_w + 0.035, sy_l + 0.035, 0.075, "Steel_Ribs", bevel_w=0.012)
    side = 1 if cx > 0 else -1
    fx = cx + side * (sx_w * 0.5 + 0.01)
    add_box(fx, cy, cz, 0.032, sy_l * 0.85, 0.05, "Steel_Ribs", rot=(math.radians(42), 0, 0))
    add_box(fx, cy, cz, 0.032, sy_l * 0.85, 0.05, "Steel_Ribs", rot=(math.radians(-42), 0, 0))

def add_crate_slats(cx, cy, sx_w, sy_l, sz_h, mat_name="Steel_Crates"):
    cz = PAD_H + sz_h * 0.5
    add_box(cx, cy, cz, sx_w, sy_l, sz_h, mat_name, bevel_w=0.022)
    add_box(cx, cy, PAD_H + sz_h - 0.03, sx_w + 0.035, sy_l + 0.035, 0.075, "Steel_Ribs", bevel_w=0.012)
    side = 1 if cx > 0 else -1
    fx = cx + side * (sx_w * 0.5 + 0.01)
    for kz in (-0.17, 0.0, 0.17):
        add_box(fx, cy, cz + kz, 0.032, sy_l * 0.84, 0.045, "Steel_Ribs")

def add_long_container(cx, cy, sx_w, sy_l, sz_h):
    cz = PAD_H + sz_h * 0.5
    add_box(cx, cy, cz, sx_w, sy_l, sz_h, "Steel_Crates", bevel_w=0.024)
    for f in (-0.46, -0.15, 0.15, 0.46):
        add_box(cx, cy + f * sy_l, cz, sx_w + 0.055, 0.08, sz_h + 0.03, "Steel_Ribs", bevel_w=0.01)
    add_box(cx, cy, PAD_H + sz_h + 0.01, sx_w * 0.78, sy_l * 0.92, 0.045, "Steel_Ribs", bevel_w=0.01)

# Right side (+X) crates & wall pipes
add_crate_slats(4.28, -3.18, 0.56, 0.88, 0.48)
add_crate_x(    4.32, -1.34, 0.68, 0.78, 0.72)
add_crate_slats(4.30, -0.46, 0.66, 0.78, 0.70)
add_long_container(4.30, 1.88, 0.66, 1.78, 0.62)
add_crate_slats(4.26,  3.96, 0.56, 0.66, 0.52)

for dy in (-0.09, 0.09):
    add_cyl((BW + 0.07, -0.90 + dy, 0.24), (BW + 0.07, -0.90 + dy, 1.96), 0.048, 8, "Steel_Ribs")
    add_cyl((BW + 0.07, -0.90 + dy, 1.96), (BW - 0.05, -0.90 + dy, 1.96), 0.048, 8, "Steel_Ribs")
add_cyl((BW + 0.08, 0.82, 1.50), (BW + 0.08, 2.98, 1.50), 0.052, 8, "Steel_Ribs")
for yp in (1.20, 1.88, 2.58):
    add_cyl((BW + 0.08, yp - 0.035, 1.50), (BW + 0.08, yp + 0.035, 1.50), 0.075, 8, "Steel_Crates")

# Left side (-X) symmetric crates & pipes
add_crate_slats(-4.28, -3.26, 0.56, 0.86, 0.52)
add_crate_x(    -4.32, -1.34, 0.68, 0.78, 0.72)
add_crate_slats(-4.30, -0.46, 0.66, 0.78, 0.70)
add_long_container(-4.30, 1.88, 0.66, 1.78, 0.62)
add_crate_slats(-4.26,  3.96, 0.56, 0.66, 0.52)
add_cyl((-BW - 0.08, 0.82, 1.50), (-BW - 0.08, 2.98, 1.50), 0.052, 8, "Steel_Ribs")

# ---------------------------------------------------------------------------
# Finalize Baked Body Mesh
# ---------------------------------------------------------------------------
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
body_mesh = bpy.data.meshes.new("env_hangar_bunker_body_mesh")
bm.to_mesh(body_mesh)
bm.free()

baked_obj = bpy.data.objects.new("env_hangar_bunker_body", body_mesh)
scene.collection.objects.link(baked_obj)
for m in ALL_BAKED_MATS:
    baked_obj.data.materials.append(m)

# ---------------------------------------------------------------------------
# Direct glTF PBR Emissive Submeshes (Forward Sconces + Lintel Strip)
# ---------------------------------------------------------------------------
def make_emissive_obj(name, boxes, base_rgba, emit_rgba, emit_strength):
    bm_e = bmesh.new()
    for (cx, cy, cz, sx, sy, sz) in boxes:
        mat_t = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0))
        bmesh.ops.create_cube(bm_e, size=1.0, matrix=mat_t)
    bmesh.ops.recalc_face_normals(bm_e, faces=bm_e.faces)
    m_e = bpy.data.meshes.new(name + "_mesh")
    bm_e.to_mesh(m_e)
    bm_e.free()
    obj_e = bpy.data.objects.new(name, m_e)
    scene.collection.objects.link(obj_e)

    mat = bpy.data.materials.new(name + "_mat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = base_rgba
    bsdf.inputs["Emission Color"].default_value = emit_rgba
    bsdf.inputs["Emission Strength"].default_value = emit_strength
    bsdf.inputs["Roughness"].default_value = 0.25
    obj_e.data.materials.append(mat)
    return obj_e

obj_sconces = make_emissive_obj(
    "env_hangar_bunker_sconce_lights",
    [
        (-(BAY_X - 0.10), -3.46, 1.56, 0.07, 0.085, 0.135),
        ( (BAY_X - 0.10), -3.46, 1.56, 0.07, 0.085, 0.135),
    ],
    base_rgba=(1.0, 0.92, 0.68, 1.0),
    emit_rgba=(1.0, 0.72, 0.30, 1.0),
    emit_strength=3.2,
)

obj_lintel = make_emissive_obj(
    "env_hangar_bunker_lintel_light",
    [
        (0.0, -3.18, BAY_Z - 0.03, 1.48, 0.10, 0.045),
    ],
    base_rgba=(1.0, 0.95, 0.82, 1.0),
    emit_rgba=(1.0, 0.90, 0.70, 1.0),
    emit_strength=2.9,
)

# ---------------------------------------------------------------------------
# Exact Scale Normalization (Height = 3.4500, Centered X/Y = 0, Grounded Z = 0)
# ---------------------------------------------------------------------------
all_objs = [baked_obj, obj_sconces, obj_lintel]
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

print(f"Normalized Hangar Bunker: scale_fac={scale_fac:.5f}, body_verts={len(baked_obj.data.vertices)}, body_polys={len(baked_obj.data.polygons)}")

# ---------------------------------------------------------------------------
# Smart UV Project & Cycles PBR EMIT Baking
# ---------------------------------------------------------------------------
bpy.ops.object.select_all(action='DESELECT')
baked_obj.select_set(True)
bpy.context.view_layer.objects.active = baked_obj
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.004, area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
bpy.ops.object.mode_set(mode='OBJECT')

for o in (obj_sconces, obj_lintel):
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

for o in (obj_sconces, obj_lintel):
    o.hide_render = False

ao_im = np.array(Image.open(os.path.join(TEX_DIR, "ao.png")).convert("L"))
r_im  = np.array(Image.open(os.path.join(TEX_DIR, "rough.png")).convert("L"))
m_im  = np.array(Image.open(os.path.join(TEX_DIR, "metal.png")).convert("L"))
orm = np.stack([ao_im, r_im, m_im], axis=-1)
orm_path = os.path.join(TEX_DIR, "orm.png")
Image.fromarray(orm, mode="RGB").save(orm_path, optimize=True, compress_level=9)

for fn in ["albedo.png", "normal.png"]:
    p = os.path.join(TEX_DIR, fn)
    Image.open(p).convert("RGB").save(p, optimize=True, compress_level=9)

baked_mat = bpy.data.materials.new("env_hangar_bunker_PBR")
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

root_empty = bpy.data.objects.new("env_hangar_bunker", None)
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
if fsize > int(7.8 * 1024 * 1024):
    print(f"PNG GLB was {fsize/1024/1024:.2f} MiB (>7.8 MiB); re-packing albedo as Q92 JPEG to keep crisp 2K under 8 MB...")
    alb_jpg = os.path.join(TEX_DIR, "albedo.jpg")
    Image.open(os.path.join(TEX_DIR, "albedo.png")).convert("RGB").save(alb_jpg, format="JPEG", quality=92, optimize=True)
    im_jpg = bpy.data.images.load(alb_jpg)
    im_jpg.colorspace_settings.name = 'sRGB'
    im_jpg.pack()
    t_alb.image = im_jpg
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
