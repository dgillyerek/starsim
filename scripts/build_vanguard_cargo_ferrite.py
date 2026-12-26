import bpy
import bmesh
import math
import os
import sys
import random
from mathutils import Vector, Matrix, Euler, noise
import numpy as np
from PIL import Image

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT_GLB = argv[0] if len(argv) > 0 else "/workspace/starsim-all-assets/vanguard_cargo_ferrite/work/vanguard_cargo_ferrite_v2.glb"
TEX_DIR = argv[1] if len(argv) > 1 else "/workspace/starsim-all-assets/vanguard_cargo_ferrite/work/tex_v2"
TEX_SIZE = int(argv[2]) if len(argv) > 2 else 2048
BAKE_SAMPLES = int(argv[3]) if len(argv) > 3 else 24

os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(TEX_DIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 2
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

def gltf_to_bl(x, y, z):
    return Vector((x, -z, y))

# ==============================================================================
# 1. CRISP FACETED POLYHEDRAL FERRITE BOULDER & FRACTURED SLAG GEOMETRY
# ==============================================================================
def make_faceted_ore(bm, center_local, radii, rot_euler, seed=1, n_planes=11,
                     subdiv_cuts=2, crack_amp=0.016, rough_amp=0.010,
                     flat_top=True, top_tilt=(0.0, 0.0), top_dist=0.82, mat_idx=0):
    rng = random.Random(seed)
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=2.4)

    planes = []
    if flat_top:
        tn = Vector((top_tilt[0], top_tilt[1], 1.0)).normalized()
        planes.append((tn, top_dist))
    planes.append((Vector((0.0, 0.0, -1.0)), 0.88))

    n_sides = rng.randint(5, 6)
    base_ang = rng.uniform(0.0, math.pi / 3.0)
    for i in range(n_sides):
        ang = base_ang + i * (2.0 * math.pi / n_sides) + rng.uniform(-0.18, 0.18)
        tilt = rng.uniform(-0.18, 0.20)
        n = Vector((math.cos(ang), math.sin(ang), tilt)).normalized()
        d = rng.uniform(0.78, 0.94)
        planes.append((n, d))

    n_up = max(4, n_planes - n_sides - 2)
    for i in range(n_up):
        ang = base_ang + (i + 0.5) * (2.0 * math.pi / n_up) + rng.uniform(-0.22, 0.22)
        elev = rng.uniform(0.50, 0.86)
        n = Vector((math.cos(ang) * math.cos(elev), math.sin(ang) * math.cos(elev), math.sin(elev))).normalized()
        d = rng.uniform(0.82, 0.96)
        planes.append((n, d))

    for i in range(4):
        ang = base_ang + (i + 0.25) * (2.0 * math.pi / 4.0) + rng.uniform(-0.22, 0.22)
        elev = rng.uniform(-0.72, -0.40)
        n = Vector((math.cos(ang) * math.cos(elev), math.sin(ang) * math.cos(elev), math.sin(elev))).normalized()
        d = rng.uniform(0.84, 0.98)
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

    # Mark sharp facet ridges BEFORE subdividing so facets stay razor-crisp!
    bmesh.ops.triangulate(tmp, faces=tmp.faces[:])
    # Record original sharp face normals per vertex/face by keeping flat-shaded macro facets
    for _ in range(subdiv_cuts):
        bmesh.ops.subdivide_edges(tmp, edges=tmp.edges[:], cuts=1, use_grid_fill=True, smooth=0.0)

    seed_vec = Vector((seed * 13.7, seed * 7.3, seed * 19.1))
    tmp.verts.ensure_lookup_table()
    tmp.normal_update()
    v_norms = [v.normal.copy() for v in tmp.verts]
    for v, vn in zip(tmp.verts, v_norms):
        p = v.co + seed_vec
        n1 = noise.noise(p * 3.0)
        n2 = noise.noise(p * 7.5 + Vector((4.1, 1.7, 2.9)))
        c_raw = abs(noise.noise(p * 3.8 + Vector((9.2, -3.4, 5.1))))
        crack = -max(0.0, 0.11 - c_raw) * 4.5
        n3 = noise.noise(p * 14.0)
        disp = (n1 * 0.45 + n2 * 0.37 + n3 * 0.18) * rough_amp + crack * crack_amp
        v.co += vn * disp

    rx, ry, rz = radii
    rot_m = Euler(rot_euler, 'XYZ').to_matrix().to_4x4()
    scale_m = Matrix.Diagonal((rx, ry, rz, 1.0))
    xf = Matrix.Translation(Vector(center_local)) @ rot_m @ scale_m

    vert_map = {}
    for v in tmp.verts:
        vert_map[v.index] = bm.verts.new(xf @ v.co)
    for f in tmp.faces:
        try:
            nf = bm.faces.new([vert_map[v.index] for v in f.verts])
            nf.smooth = True
            nf.material_index = mat_idx
        except ValueError:
            pass
    tmp.free()


def make_slag_rock(bm, center_local, radii, rot_euler, seed=100, subdiv_cuts=1, mat_idx=1):
    rng = random.Random(seed)
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=2.2)
    planes = [
        (Vector((rng.uniform(-0.22, 0.22), rng.uniform(-0.22, 0.22), 1.0)).normalized(), 0.84),
        (Vector((0.0, 0.0, -1.0)), 0.90),
    ]
    n_sides = rng.randint(5, 7)
    base_ang = rng.uniform(0.0, math.pi)
    for i in range(n_sides):
        ang = base_ang + i * (2.0 * math.pi / n_sides) + rng.uniform(-0.26, 0.26)
        tilt = rng.uniform(-0.15, 0.26)
        n = Vector((math.cos(ang), math.sin(ang), tilt)).normalized()
        planes.append((n, rng.uniform(0.72, 0.92)))
    for i in range(4):
        ang = base_ang + (i + 0.35) * (2.0 * math.pi / 4.0) + rng.uniform(-0.3, 0.3)
        n = Vector((math.cos(ang) * 0.65, math.sin(ang) * 0.65, 0.76)).normalized()
        planes.append((n, rng.uniform(0.80, 0.96)))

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
        bmesh.ops.subdivide_edges(tmp, edges=tmp.edges[:], cuts=1, use_grid_fill=True, smooth=0.0)

    seed_vec = Vector((seed * 11.3, seed * 5.9, seed * 17.7))
    tmp.verts.ensure_lookup_table()
    tmp.normal_update()
    v_norms = [v.normal.copy() for v in tmp.verts]
    for v, vn in zip(tmp.verts, v_norms):
        p = v.co + seed_vec
        disp = (noise.noise(p * 3.5) * 0.55 + noise.noise(p * 9.0) * 0.45) * 0.042
        v.co += vn * disp

    rx, ry, rz = radii
    rot_m = Euler(rot_euler, 'XYZ').to_matrix().to_4x4()
    scale_m = Matrix.Diagonal((rx, ry, rz, 1.0))
    xf = Matrix.Translation(Vector(center_local)) @ rot_m @ scale_m

    vert_map = {}
    for v in tmp.verts:
        vert_map[v.index] = bm.verts.new(xf @ v.co)
    for f in tmp.faces:
        try:
            nf = bm.faces.new([vert_map[v.index] for v in f.verts])
            nf.smooth = False
            nf.material_index = mat_idx
        except ValueError:
            pass
    tmp.free()


def make_ember_sliver(bm, center_local, radii, seed=500, mat_idx=2):
    tmp = bmesh.new()
    bmesh.ops.create_icosphere(tmp, subdivisions=1, radius=1.0)
    for v in tmp.verts:
        p = v.co.copy()
        n = noise.noise(p * 3.0 + Vector((seed * 3.1, 1.2, 2.7))) * 0.16
        v.co = Vector((
            (p.x * (1 + n)) * radii[0] + center_local[0],
            (p.y * (1 + n)) * radii[1] + center_local[1],
            (p.z * (1 + n)) * radii[2] + center_local[2],
        ))
    vert_map = {}
    for v in tmp.verts:
        vert_map[v.index] = bm.verts.new(v.co)
    for f in tmp.faces:
        try:
            nf = bm.faces.new([vert_map[v.index] for v in f.verts])
            nf.smooth = True
            nf.material_index = mat_idx
        except ValueError:
            pass
    tmp.free()


# ==============================================================================
# 2. PROCEDURAL PBR MATERIALS — RICH BURNISHED COPPER-BRONZE & DARK CHARCOAL SLAG
# ==============================================================================
def make_ore_material():
    mat = bpy.data.materials.new("Mat_Ferrite_Ore")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")

    pos_scaled = nt.nodes.new("ShaderNodeVectorMath")
    pos_scaled.operation = 'SCALE'
    pos_scaled.inputs["Scale"].default_value = 4.6
    nt.links.new(geom.outputs["Position"], pos_scaled.inputs[0])

    n_warp = nt.nodes.new("ShaderNodeTexNoise")
    n_warp.inputs["Scale"].default_value = 9.0
    n_warp.inputs["Detail"].default_value = 8.0
    nt.links.new(pos_scaled.outputs["Vector"], n_warp.inputs["Vector"])

    vec_mix = nt.nodes.new("ShaderNodeMix")
    vec_mix.data_type = 'VECTOR'
    vec_mix.inputs["Factor"].default_value = 0.08
    nt.links.new(pos_scaled.outputs["Vector"], vec_mix.inputs["A"])
    nt.links.new(n_warp.outputs["Color"], vec_mix.inputs["B"])

    n_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_macro.inputs["Scale"].default_value = 4.5
    n_macro.inputs["Detail"].default_value = 10.0
    n_macro.inputs["Roughness"].default_value = 0.68
    nt.links.new(pos_scaled.outputs["Vector"], n_macro.inputs["Vector"])

    n_med = nt.nodes.new("ShaderNodeTexNoise")
    n_med.inputs["Scale"].default_value = 19.0
    n_med.inputs["Detail"].default_value = 12.0
    n_med.inputs["Roughness"].default_value = 0.74
    nt.links.new(pos_scaled.outputs["Vector"], n_med.inputs["Vector"])

    n_fine = nt.nodes.new("ShaderNodeTexNoise")
    n_fine.inputs["Scale"].default_value = 52.0
    n_fine.inputs["Detail"].default_value = 12.0
    n_fine.inputs["Roughness"].default_value = 0.76
    nt.links.new(pos_scaled.outputs["Vector"], n_fine.inputs["Vector"])

    vor_chip = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_chip.feature = 'F1'
    vor_chip.inputs["Scale"].default_value = 15.0
    nt.links.new(vec_mix.outputs["Result"], vor_chip.inputs["Vector"])

    vor_edge = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_edge.feature = 'DISTANCE_TO_EDGE'
    vor_edge.inputs["Scale"].default_value = 5.6
    nt.links.new(vec_mix.outputs["Result"], vor_edge.inputs["Vector"])

    crack_ramp = nt.nodes.new("ShaderNodeValToRGB")
    crack_ramp.color_ramp.elements[0].position = 0.0
    crack_ramp.color_ramp.elements[0].color = (0.24, 0.24, 0.24, 1.0)
    crack_ramp.color_ramp.elements[1].position = 0.052
    crack_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(vor_edge.outputs["Distance"], crack_ramp.inputs["Fac"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.14

    # Crisp bright metallic edge highlight on facet ridges via Pointiness
    pt_map = nt.nodes.new("ShaderNodeMapRange")
    pt_map.clamp = True
    pt_map.inputs["From Min"].default_value = 0.506
    pt_map.inputs["From Max"].default_value = 0.585
    pt_map.inputs["To Min"].default_value = 0.0
    pt_map.inputs["To Max"].default_value = 0.24
    nt.links.new(geom.outputs["Pointiness"], pt_map.inputs["Value"])

    n_comb = nt.nodes.new("ShaderNodeMix")
    n_comb.data_type = 'FLOAT'
    n_comb.inputs["Factor"].default_value = 0.36
    nt.links.new(n_macro.outputs["Fac"], n_comb.inputs["A"])
    nt.links.new(n_med.outputs["Fac"], n_comb.inputs["B"])

    add_pt = nt.nodes.new("ShaderNodeMath")
    add_pt.operation = 'ADD'
    nt.links.new(n_comb.outputs["Result"], add_pt.inputs[0])
    nt.links.new(pt_map.outputs["Result"], add_pt.inputs[1])

    mix_noise_ao = nt.nodes.new("ShaderNodeMix")
    mix_noise_ao.data_type = 'FLOAT'
    mix_noise_ao.blend_type = 'MULTIPLY'
    mix_noise_ao.inputs["Factor"].default_value = 0.72
    nt.links.new(add_pt.outputs["Value"], mix_noise_ao.inputs["A"])
    nt.links.new(ao.outputs["AO"], mix_noise_ao.inputs["B"])

    # Deep rich antique burnished copper-bronze (matching resource_ferrite_alloy & concept art!)
    col_ramp = nt.nodes.new("ShaderNodeValToRGB")
    elems = col_ramp.color_ramp.elements
    elems[0].position = 0.14
    elems[0].color = (0.044, 0.013, 0.004, 1.0)  # Deep oxidized espresso-copper
    elems[1].position = 0.86
    elems[1].color = (0.48, 0.232, 0.078, 1.0)   # Warm rich hammered bronze-gold highlight
    e_mid = col_ramp.color_ramp.elements.new(0.48)
    e_mid.color = (0.22, 0.092, 0.027, 1.0)      # Rich antique copper-bronze midtone
    nt.links.new(mix_noise_ao.outputs["Result"], col_ramp.inputs["Fac"])

    mix_crack_col = nt.nodes.new("ShaderNodeMix")
    mix_crack_col.data_type = 'RGBA'
    mix_crack_col.blend_type = 'MULTIPLY'
    mix_crack_col.inputs["Factor"].default_value = 0.44
    nt.links.new(col_ramp.outputs["Color"], mix_crack_col.inputs["A"])
    nt.links.new(crack_ramp.outputs["Color"], mix_crack_col.inputs["B"])
    nt.links.new(mix_crack_col.outputs["Result"], bsdf.inputs["Base Color"])

    met_map = nt.nodes.new("ShaderNodeMapRange")
    met_map.inputs["From Min"].default_value = 0.24
    met_map.inputs["From Max"].default_value = 1.0
    met_map.inputs["To Min"].default_value = 0.72
    met_map.inputs["To Max"].default_value = 0.94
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
    rough_map.inputs["To Min"].default_value = 0.25
    rough_map.inputs["To Max"].default_value = 0.50
    nt.links.new(rough_mix.outputs["Result"], rough_map.inputs["Value"])
    nt.links.new(rough_map.outputs["Result"], bsdf.inputs["Roughness"])

    bump_fine = nt.nodes.new("ShaderNodeBump")
    bump_fine.inputs["Strength"].default_value = 0.34
    bump_fine.inputs["Distance"].default_value = 0.003
    nt.links.new(n_fine.outputs["Fac"], bump_fine.inputs["Height"])

    bump_chip = nt.nodes.new("ShaderNodeBump")
    bump_chip.inputs["Strength"].default_value = 0.44
    bump_chip.inputs["Distance"].default_value = 0.006
    nt.links.new(vor_chip.outputs["Distance"], bump_chip.inputs["Height"])
    nt.links.new(bump_fine.outputs["Normal"], bump_chip.inputs["Normal"])

    bump_med = nt.nodes.new("ShaderNodeBump")
    bump_med.inputs["Strength"].default_value = 0.42
    bump_med.inputs["Distance"].default_value = 0.007
    nt.links.new(n_med.outputs["Fac"], bump_med.inputs["Height"])
    nt.links.new(bump_chip.outputs["Normal"], bump_med.inputs["Normal"])

    bump_crack = nt.nodes.new("ShaderNodeBump")
    bump_crack.inputs["Strength"].default_value = 0.38
    bump_crack.inputs["Distance"].default_value = 0.005
    nt.links.new(crack_ramp.outputs["Color"], bump_crack.inputs["Height"])
    nt.links.new(bump_med.outputs["Normal"], bump_crack.inputs["Normal"])
    nt.links.new(bump_crack.outputs["Normal"], bsdf.inputs["Normal"])

    # Tight, subtle deep-crevice ember glow ONLY where boulders nearly touch (AO < 0.20)
    sep_pos = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Position"], sep_pos.inputs["Vector"])

    z_low = nt.nodes.new("ShaderNodeMapRange")
    z_low.clamp = True
    z_low.inputs["From Min"].default_value = 0.62
    z_low.inputs["From Max"].default_value = 0.68
    z_low.inputs["To Min"].default_value = 0.0
    z_low.inputs["To Max"].default_value = 1.0
    nt.links.new(sep_pos.outputs["Z"], z_low.inputs["Value"])

    z_high = nt.nodes.new("ShaderNodeMapRange")
    z_high.clamp = True
    z_high.inputs["From Min"].default_value = 0.75
    z_high.inputs["From Max"].default_value = 0.81
    z_high.inputs["To Min"].default_value = 1.0
    z_high.inputs["To Max"].default_value = 0.0
    nt.links.new(sep_pos.outputs["Z"], z_high.inputs["Value"])

    z_band = nt.nodes.new("ShaderNodeMath")
    z_band.operation = 'MULTIPLY'
    nt.links.new(z_low.outputs["Result"], z_band.inputs[0])
    nt.links.new(z_high.outputs["Result"], z_band.inputs[1])

    sep_nrm = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Normal"], sep_nrm.inputs["Vector"])

    up_mask = nt.nodes.new("ShaderNodeMapRange")
    up_mask.clamp = True
    up_mask.inputs["From Min"].default_value = 0.02
    up_mask.inputs["From Max"].default_value = 0.35
    up_mask.inputs["To Min"].default_value = 0.0
    up_mask.inputs["To Max"].default_value = 1.0
    nt.links.new(sep_nrm.outputs["Z"], up_mask.inputs["Value"])

    ao_inv = nt.nodes.new("ShaderNodeMapRange")
    ao_inv.clamp = True
    ao_inv.inputs["From Min"].default_value = 0.02
    ao_inv.inputs["From Max"].default_value = 0.16
    ao_inv.inputs["To Min"].default_value = 1.0
    ao_inv.inputs["To Max"].default_value = 0.0
    nt.links.new(ao.outputs["AO"], ao_inv.inputs["Value"])

    glow_za = nt.nodes.new("ShaderNodeMath")
    glow_za.operation = 'MULTIPLY'
    nt.links.new(z_band.outputs["Value"], glow_za.inputs[0])
    nt.links.new(ao_inv.outputs["Result"], glow_za.inputs[1])

    glow_fac = nt.nodes.new("ShaderNodeMath")
    glow_fac.operation = 'MULTIPLY'
    nt.links.new(glow_za.outputs["Value"], glow_fac.inputs[0])
    nt.links.new(up_mask.outputs["Result"], glow_fac.inputs[1])

    glow_col = nt.nodes.new("ShaderNodeMix")
    glow_col.data_type = 'RGBA'
    glow_col.inputs["A"].default_value = (0.0, 0.0, 0.0, 1.0)
    glow_col.inputs["B"].default_value = (1.0, 0.24, 0.015, 1.0)
    nt.links.new(glow_fac.outputs["Value"], glow_col.inputs["Factor"])
    nt.links.new(glow_col.outputs["Result"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.45

    return mat


def make_slag_material():
    mat = bpy.data.materials.new("Mat_Iron_Slag")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    pos_scaled = nt.nodes.new("ShaderNodeVectorMath")
    pos_scaled.operation = 'SCALE'
    pos_scaled.inputs["Scale"].default_value = 4.8
    nt.links.new(geom.outputs["Position"], pos_scaled.inputs[0])

    n_rock = nt.nodes.new("ShaderNodeTexNoise")
    n_rock.inputs["Scale"].default_value = 14.0
    n_rock.inputs["Detail"].default_value = 14.0
    n_rock.inputs["Roughness"].default_value = 0.80
    nt.links.new(pos_scaled.outputs["Vector"], n_rock.inputs["Vector"])

    n_grit = nt.nodes.new("ShaderNodeTexNoise")
    n_grit.inputs["Scale"].default_value = 58.0
    n_grit.inputs["Detail"].default_value = 12.0
    n_grit.inputs["Roughness"].default_value = 0.84
    nt.links.new(pos_scaled.outputs["Vector"], n_grit.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.14

    pt_map = nt.nodes.new("ShaderNodeMapRange")
    pt_map.clamp = True
    pt_map.inputs["From Min"].default_value = 0.505
    pt_map.inputs["From Max"].default_value = 0.60
    pt_map.inputs["To Min"].default_value = 0.0
    pt_map.inputs["To Max"].default_value = 0.42
    nt.links.new(geom.outputs["Pointiness"], pt_map.inputs["Value"])

    rock_grit = nt.nodes.new("ShaderNodeMix")
    rock_grit.data_type = 'FLOAT'
    rock_grit.inputs["Factor"].default_value = 0.50
    nt.links.new(n_rock.outputs["Fac"], rock_grit.inputs["A"])
    nt.links.new(n_grit.outputs["Fac"], rock_grit.inputs["B"])

    add_pt = nt.nodes.new("ShaderNodeMath")
    add_pt.operation = 'ADD'
    nt.links.new(rock_grit.outputs["Result"], add_pt.inputs[0])
    nt.links.new(pt_map.outputs["Result"], add_pt.inputs[1])

    mul_ao = nt.nodes.new("ShaderNodeMath")
    mul_ao.operation = 'MULTIPLY'
    nt.links.new(add_pt.outputs["Value"], mul_ao.inputs[0])
    nt.links.new(ao.outputs["AO"], mul_ao.inputs[1])

    # Deep dark fractured charcoal-iron slag matching resource_ferrite_alloy & concept art
    col_ramp = nt.nodes.new("ShaderNodeValToRGB")
    col_ramp.color_ramp.elements[0].position = 0.16
    col_ramp.color_ramp.elements[0].color = (0.008, 0.010, 0.013, 1.0)
    col_ramp.color_ramp.elements[1].position = 0.90
    col_ramp.color_ramp.elements[1].color = (0.075, 0.082, 0.094, 1.0)
    e_mid = col_ramp.color_ramp.elements.new(0.50)
    e_mid.color = (0.022, 0.025, 0.030, 1.0)
    nt.links.new(mul_ao.outputs["Value"], col_ramp.inputs["Fac"])
    nt.links.new(col_ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = 0.08

    rough_map = nt.nodes.new("ShaderNodeMapRange")
    rough_map.inputs["From Min"].default_value = 0.2
    rough_map.inputs["From Max"].default_value = 0.8
    rough_map.inputs["To Min"].default_value = 0.68
    rough_map.inputs["To Max"].default_value = 0.92
    nt.links.new(n_grit.outputs["Fac"], rough_map.inputs["Value"])
    nt.links.new(rough_map.outputs["Result"], bsdf.inputs["Roughness"])

    bump_grit = nt.nodes.new("ShaderNodeBump")
    bump_grit.inputs["Strength"].default_value = 0.78
    bump_grit.inputs["Distance"].default_value = 0.005
    nt.links.new(n_grit.outputs["Fac"], bump_grit.inputs["Height"])

    bump_rock = nt.nodes.new("ShaderNodeBump")
    bump_rock.inputs["Strength"].default_value = 0.82
    bump_rock.inputs["Distance"].default_value = 0.010
    nt.links.new(n_rock.outputs["Fac"], bump_rock.inputs["Height"])
    nt.links.new(bump_grit.outputs["Normal"], bump_rock.inputs["Normal"])
    nt.links.new(bump_rock.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def make_ember_material():
    mat = bpy.data.materials.new("Mat_Ember_Core")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (0.14, 0.03, 0.005, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.05
    bsdf.inputs["Roughness"].default_value = 0.8
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.24, 0.015, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 1.45
    return mat


mat_ore = make_ore_material()
mat_slag = make_slag_material()
mat_ember = make_ember_material()

# ==============================================================================
# 3. BUILD THE 5 OreChunk_0..4 NODES FITTED TO SCAVENGER DUMP BED
#    Rich, tightly packed heap of ~12 faceted bronze nuggets + angular dark slag
# ==============================================================================
chunk_specs = [
    # OreChunk_0: Front-Left Hero Boulder + companion nugget + dark slag bed
    {
        "name": "OreChunk_0",
        "origin_gltf": (-0.43, 0.56, -0.09),
        "ores": [
            ((0.00, 0.19, 0.01), (0.115, 0.108, 0.118), (14, -16, 26), 101, (0.20, -0.14)),
            ((0.07, 0.15, -0.08), (0.076, 0.070, 0.080), (-20, 24, 68), 102, (-0.18, 0.22)),
            ((-0.08, 0.13, -0.11), (0.072, 0.068, 0.076), (26, 15, -42), 103, (0.12, 0.20)),
        ],
        "slags": [
            ((0.02, 0.02, -0.04), (0.11, 0.075, 0.095), (8, -6, 15), 201),
            ((0.09, 0.01, 0.05), (0.09, 0.068, 0.082), (-10, 12, 50), 202),
        ],
        "embers": [
            ((-0.04, 0.13, 0.04), (0.020, 0.016, 0.014), 301),
        ],
    },
    # OreChunk_1: Central-Rear Crown Hero Boulder (tallest, crisp polyhedral peak!)
    {
        "name": "OreChunk_1",
        "origin_gltf": (-0.61, 0.58, 0.01),
        "ores": [
            ((0.00, 0.21, -0.01), (0.132, 0.124, 0.135), (-12, 16, -24), 111, (-0.18, 0.16)),
            ((0.09, 0.17, 0.10), (0.086, 0.080, 0.088), (20, -22, 46), 112, (0.22, 0.12)),
            ((-0.11, 0.16, 0.03), (0.082, 0.076, 0.085), (-24, -14, 88), 113, (-0.14, -0.20)),
        ],
        "slags": [
            ((0.00, 0.01, 0.00), (0.13, 0.075, 0.11), (5, 8, -18), 211),
            ((-0.07, 0.01, -0.07), (0.095, 0.068, 0.088), (-6, -10, 35), 212),
        ],
        "embers": [
            ((0.03, 0.14, -0.03), (0.022, 0.018, 0.016), 311),
            ((-0.04, 0.13, 0.04), (0.018, 0.016, 0.014), 312),
        ],
    },
    # OreChunk_2: Rear-Left Corner Cluster
    {
        "name": "OreChunk_2",
        "origin_gltf": (-0.76, 0.56, -0.11),
        "ores": [
            ((0.01, 0.18, 0.00), (0.112, 0.104, 0.116), (18, 20, 112), 121, (0.16, 0.18)),
            ((-0.06, 0.14, 0.09), (0.074, 0.068, 0.076), (-16, 26, -52), 122, (-0.20, 0.14)),
        ],
        "slags": [
            ((0.00, 0.02, 0.00), (0.105, 0.072, 0.095), (10, -8, 25), 221),
            ((-0.05, 0.01, -0.05), (0.085, 0.065, 0.078), (-8, 6, -30), 222),
        ],
        "embers": [
            ((0.04, 0.13, 0.05), (0.018, 0.015, 0.014), 321),
        ],
    },
    # OreChunk_3: Front-Right Corner Cluster
    {
        "name": "OreChunk_3",
        "origin_gltf": (-0.42, 0.57, 0.13),
        "ores": [
            ((0.00, 0.18, -0.01), (0.114, 0.106, 0.118), (-16, -20, 148), 131, (-0.16, -0.18)),
            ((0.05, 0.15, 0.06), (0.074, 0.068, 0.076), (24, -14, -72), 132, (0.18, -0.16)),
            ((-0.07, 0.13, 0.09), (0.064, 0.060, 0.068), (-12, 18, 18), 133, (-0.14, 0.16)),
        ],
        "slags": [
            ((0.00, 0.02, 0.00), (0.11, 0.072, 0.095), (-5, 9, 42), 231),
            ((0.07, 0.01, -0.05), (0.085, 0.065, 0.078), (11, -7, -20), 232),
        ],
        "embers": [
            ((-0.04, 0.14, -0.04), (0.020, 0.016, 0.014), 331),
        ],
    },
    # OreChunk_4: Rear-Right Corner Cluster
    {
        "name": "OreChunk_4",
        "origin_gltf": (-0.73, 0.56, 0.13),
        "ores": [
            ((0.00, 0.18, -0.01), (0.112, 0.104, 0.115), (22, -18, -128), 141, (0.20, -0.14)),
            ((-0.07, 0.14, -0.06), (0.076, 0.070, 0.078), (-20, 16, 36), 142, (-0.16, 0.20)),
        ],
        "slags": [
            ((0.00, 0.02, 0.00), (0.105, 0.072, 0.095), (7, 11, -48), 241),
            ((-0.05, 0.01, 0.05), (0.085, 0.065, 0.078), (-9, -5, 18), 242),
        ],
        "embers": [
            ((0.04, 0.13, -0.04), (0.018, 0.015, 0.014), 341),
        ],
    },
]

chunk_objs = []
for spec in chunk_specs:
    bm = bmesh.new()
    for (off_g, rad_g, rot_d, seed, tilt) in spec["ores"]:
        c_bl = gltf_to_bl(*off_g)
        r_bl = (rad_g[0], rad_g[2], rad_g[1])
        rot_r = tuple(math.radians(a) for a in rot_d)
        make_faceted_ore(bm, c_bl, r_bl, rot_r, seed=seed, n_planes=11, subdiv_cuts=2,
                         crack_amp=0.016, rough_amp=0.010, flat_top=True, top_tilt=tilt, mat_idx=0)
    for (off_g, rad_g, rot_d, seed) in spec["slags"]:
        c_bl = gltf_to_bl(*off_g)
        r_bl = (rad_g[0], rad_g[2], rad_g[1])
        rot_r = tuple(math.radians(a) for a in rot_d)
        make_slag_rock(bm, c_bl, r_bl, rot_r, seed=seed, subdiv_cuts=1, mat_idx=1)
    for (off_g, rad_g, seed) in spec["embers"]:
        c_bl = gltf_to_bl(*off_g)
        r_bl = (rad_g[0], rad_g[2], rad_g[1])
        make_ember_sliver(bm, c_bl, r_bl, seed=seed, mat_idx=2)

    mesh = bpy.data.meshes.new(spec["name"] + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(spec["name"], mesh)
    obj.location = gltf_to_bl(*spec["origin_gltf"])
    scene.collection.objects.link(obj)
    obj.data.materials.append(mat_ore)
    obj.data.materials.append(mat_slag)
    obj.data.materials.append(mat_ember)
    chunk_objs.append(obj)

# ==============================================================================
# 4. SHARED NON-OVERLAPPING UV ATLAS ACROSS ALL 5 CHUNKS
# ==============================================================================
bpy.ops.object.select_all(action='DESELECT')
for obj in chunk_objs:
    obj.select_set(True)
bpy.context.view_layer.objects.active = chunk_objs[0]

bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(58), island_margin=0.012, area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
bpy.ops.object.mode_set(mode='OBJECT')

# ==============================================================================
# 5. FAST 2K CYCLES PBR BAKE (2 SAMPLES FOR DETERMINISTIC MAPS, 24 FOR AO)
# ==============================================================================
def new_bake_image(name, size, is_data=False):
    img = bpy.data.images.new(name, width=size, height=size, alpha=False, float_buffer=False)
    img.colorspace_settings.name = 'Non-Color' if is_data else 'sRGB'
    return img

img_albedo = new_bake_image("bake_albedo", TEX_SIZE, is_data=False)
img_normal = new_bake_image("bake_normal", TEX_SIZE, is_data=True)
img_ao     = new_bake_image("bake_ao",     TEX_SIZE, is_data=True)
img_rough  = new_bake_image("bake_rough",  TEX_SIZE, is_data=True)
img_metal  = new_bake_image("bake_metal",  TEX_SIZE, is_data=True)
img_emit   = new_bake_image("bake_emit",   TEX_SIZE, is_data=False)

all_proc_mats = [mat_ore, mat_slag, mat_ember]
bake_nodes = {}
for m in all_proc_mats:
    tn = m.node_tree.nodes.new("ShaderNodeTexImage")
    tn.select = True
    m.node_tree.nodes.active = tn
    bake_nodes[m.name] = tn

def set_target_image(img):
    for tn in bake_nodes.values():
        tn.image = img

def bake_all_chunks(bake_type, img, samples=2, clear_color=(0,0,0,1)):
    scene.cycles.samples = samples
    arr = np.zeros((TEX_SIZE * TEX_SIZE, 4), dtype=np.float32)
    arr[:, :] = clear_color
    img.pixels.foreach_set(arr.ravel())
    set_target_image(img)
    scene.render.bake.margin = 10
    scene.render.bake.use_clear = False
    scene.render.bake.use_selected_to_active = False
    for obj in chunk_objs:
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.bake(type=bake_type)

def bake_bsdf_input(input_name, img, is_color=False, samples=2, clear_color=(0,0,0,1)):
    saved_links = []
    for m in all_proc_mats:
        nt = m.node_tree
        out = [n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'][0]
        bsdf = [n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'][0]
        orig_link = out.inputs["Surface"].links[0] if out.inputs["Surface"].links else None
        saved_links.append((m, out, bsdf, orig_link.from_socket if orig_link else None))

        em = nt.nodes.new("ShaderNodeEmission")
        em.name = "__TMP_EMIT__"
        inp = bsdf.inputs[input_name]
        if inp.is_linked:
            nt.links.new(inp.links[0].from_socket, em.inputs["Color"])
        else:
            val = inp.default_value
            if is_color:
                em.inputs["Color"].default_value = (val[0], val[1], val[2], 1.0)
            else:
                em.inputs["Color"].default_value = (val, val, val, 1.0)
        nt.links.new(em.outputs["Emission"], out.inputs["Surface"])

    bake_all_chunks('EMIT', img, samples=samples, clear_color=clear_color)

    for (m, out, bsdf, orig_sock) in saved_links:
        nt = m.node_tree
        em = nt.nodes.get("__TMP_EMIT__")
        if em:
            nt.nodes.remove(em)
        if orig_sock:
            nt.links.new(orig_sock, out.inputs["Surface"])

print("Baking Albedo...")
bake_bsdf_input("Base Color", img_albedo, is_color=True, samples=2, clear_color=(0.12, 0.05, 0.015, 1.0))

print("Baking Metallic...")
bake_bsdf_input("Metallic", img_metal, is_color=False, samples=2, clear_color=(0.0, 0.0, 0.0, 1.0))

print("Baking Roughness...")
bake_bsdf_input("Roughness", img_rough, is_color=False, samples=2, clear_color=(0.5, 0.5, 0.5, 1.0))

print("Baking Normal...")
scene.render.bake.normal_space = 'TANGENT'
bake_all_chunks('NORMAL', img_normal, samples=2, clear_color=(0.5, 0.5, 1.0, 1.0))

print("Baking AO...")
bake_all_chunks('AO', img_ao, samples=BAKE_SAMPLES, clear_color=(1.0, 1.0, 1.0, 1.0))

print("Baking Emissive...")
bake_all_chunks('EMIT', img_emit, samples=2, clear_color=(0.0, 0.0, 0.0, 1.0))

# ==============================================================================
# 6. PACK TEXTURES TO DISK (NO DOUBLE-GAMMA!) & BUILD FINAL SINGLE PBR MATERIAL
# ==============================================================================
def img_to_np(img):
    arr = np.empty(TEX_SIZE * TEX_SIZE * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    arr = arr.reshape((TEX_SIZE, TEX_SIZE, 4))
    arr = np.flipud(arr)
    return np.clip(arr, 0.0, 1.0)

# NOTE: 8-bit sRGB Blender images already store sRGB-encoded values in img.pixels!
albedo_np = (img_to_np(img_albedo)[:, :, :3] * 255.0 + 0.5).astype(np.uint8)
normal_np = (img_to_np(img_normal)[:, :, :3] * 255.0 + 0.5).astype(np.uint8)
ao_np     = img_to_np(img_ao)[:, :, 0]
rough_np  = img_to_np(img_rough)[:, :, 0]
metal_np  = img_to_np(img_metal)[:, :, 0]
emit_np   = (img_to_np(img_emit)[:, :, :3] * 255.0 + 0.5).astype(np.uint8)

orm_np = np.stack([
    (np.clip(ao_np, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8),
    (np.clip(rough_np, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8),
    (np.clip(metal_np, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8),
], axis=-1)

p_albedo = os.path.join(TEX_DIR, "albedo.jpg")
p_normal = os.path.join(TEX_DIR, "normal.png")
p_orm    = os.path.join(TEX_DIR, "orm.jpg")
p_emit   = os.path.join(TEX_DIR, "emissive.jpg")

Image.fromarray(albedo_np, mode="RGB").save(p_albedo, quality=92, optimize=True)
Image.fromarray(normal_np, mode="RGB").save(p_normal, optimize=True)
Image.fromarray(orm_np, mode="RGB").save(p_orm, quality=92, optimize=True)
Image.fromarray(emit_np, mode="RGB").save(p_emit, quality=90, optimize=True)

final_mat = bpy.data.materials.new("Mat_Vanguard_Ferrite_Cargo")
final_mat.use_nodes = True
nt = final_mat.node_tree
nt.nodes.clear()
out = nt.nodes.new("ShaderNodeOutputMaterial")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

def load_tex(path, non_color=False):
    im = bpy.data.images.load(path)
    im.colorspace_settings.name = 'Non-Color' if non_color else 'sRGB'
    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = im
    return tn

tn_alb  = load_tex(p_albedo, non_color=False)
tn_norm = load_tex(p_normal, non_color=True)
tn_orm  = load_tex(p_orm, non_color=True)
tn_emit = load_tex(p_emit, non_color=False)

nt.links.new(tn_alb.outputs["Color"], bsdf.inputs["Base Color"])

sep_orm = nt.nodes.new("ShaderNodeSeparateColor")
nt.links.new(tn_orm.outputs["Color"], sep_orm.inputs["Color"])
nt.links.new(sep_orm.outputs["Green"], bsdf.inputs["Roughness"])
nt.links.new(sep_orm.outputs["Blue"], bsdf.inputs["Metallic"])

gltf_grp = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
gltf_grp.interface.new_socket(name="Occlusion", in_out='INPUT', socket_type='NodeSocketFloat')
gltf_out = nt.nodes.new("ShaderNodeGroup")
gltf_out.node_tree = gltf_grp
nt.links.new(sep_orm.outputs["Red"], gltf_out.inputs["Occlusion"])

nmap = nt.nodes.new("ShaderNodeNormalMap")
nmap.inputs["Strength"].default_value = 1.0
nt.links.new(tn_norm.outputs["Color"], nmap.inputs["Color"])
nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

nt.links.new(tn_emit.outputs["Color"], bsdf.inputs["Emission Color"])
bsdf.inputs["Emission Strength"].default_value = 1.15

for obj in chunk_objs:
    obj.data.materials.clear()
    obj.data.materials.append(final_mat)

bpy.ops.object.select_all(action='DESELECT')
for obj in chunk_objs:
    obj.select_set(True)

bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format='GLB',
    use_selection=True,
    export_apply=False,
    export_yup=True,
    export_texcoords=True,
    export_normals=True,
    export_tangents=False,
    export_materials='EXPORT',
    export_image_format='AUTO',
    export_jpeg_quality=90,
)
print("EXPORTED:", OUT_GLB, "SIZE:", os.path.getsize(OUT_GLB))
