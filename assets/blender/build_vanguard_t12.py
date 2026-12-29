import bpy
import bmesh
import math
import os
import sys
import struct
from mathutils import Vector, Matrix, Euler


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    out_path = "/workspace/vanguard-t12-match/renders/vanguard_t12_v5.glb"
    bake_samples = 24
    hull_res = 2048
    do_bake = False
    i = 0
    while i < len(argv):
        if argv[i] == "--out" and i + 1 < len(argv):
            out_path = argv[i + 1]; i += 2
        elif argv[i] == "--samples" and i + 1 < len(argv):
            bake_samples = int(argv[i + 1]); i += 2
        elif argv[i] == "--res" and i + 1 < len(argv):
            hull_res = int(argv[i + 1]); i += 2
        elif argv[i] == "--bake":
            do_bake = True; i += 1
        elif argv[i] == "--fast":
            do_bake = False; i += 1
        else:
            i += 1
    return out_path, bake_samples, hull_res, do_bake


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_flat(mesh):
    for p in mesh.polygons:
        p.use_smooth = False


def set_smooth(mesh):
    for p in mesh.polygons:
        p.use_smooth = True


def add_obj(name, mesh, parent=None, mat=None):
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    if mat is not None:
        obj.data.materials.append(mat)
    return obj


# ==============================================================================
# PROCEDURAL PBR MATERIALS (Cycles EMIT-bakeable)
# ==============================================================================
def make_pbr_mat(name, base_col, dark_col, rough=0.52, metallic=0.15,
                 noise_scale=18.0, ao_strength=0.52, edge_wear=0.10, fast=False):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat["baked_metallic"] = float(metallic)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = metallic
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if fast:
        bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
        bsdf.inputs["Roughness"].default_value = rough
        return mat

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")

    noise1 = nt.nodes.new("ShaderNodeTexNoise")
    noise1.inputs["Scale"].default_value = noise_scale
    noise1.inputs["Detail"].default_value = 9.0
    noise1.inputs["Roughness"].default_value = 0.65
    nt.links.new(tex_coord.outputs["Object"], noise1.inputs["Vector"])

    noise2 = nt.nodes.new("ShaderNodeTexNoise")
    noise2.inputs["Scale"].default_value = noise_scale * 0.28
    noise2.inputs["Detail"].default_value = 5.0
    noise2.inputs["Roughness"].default_value = 0.60
    nt.links.new(tex_coord.outputs["Object"], noise2.inputs["Vector"])

    mix_n = nt.nodes.new("ShaderNodeMath")
    mix_n.operation = "MULTIPLY_ADD"
    mix_n.inputs[1].default_value = 0.55
    nt.links.new(noise1.outputs["Fac"], mix_n.inputs[0])
    nt.links.new(noise2.outputs["Fac"], mix_n.inputs[2])

    col_mix = nt.nodes.new("ShaderNodeMix")
    col_mix.data_type = "RGBA"
    col_mix.inputs[6].default_value = (*base_col, 1.0)
    col_mix.inputs[7].default_value = (*dark_col, 1.0)
    ramp_n = nt.nodes.new("ShaderNodeValToRGB")
    ramp_n.color_ramp.elements[0].position = 0.34
    ramp_n.color_ramp.elements[1].position = 0.84
    nt.links.new(mix_n.outputs["Value"], ramp_n.inputs["Fac"])
    nt.links.new(ramp_n.outputs["Color"], col_mix.inputs[0])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.085
    nt.links.new(col_mix.outputs[2], ao.inputs["Color"])

    ao_ramp = nt.nodes.new("ShaderNodeValToRGB")
    ao_ramp.color_ramp.elements[0].position = 0.20
    ao_ramp.color_ramp.elements[0].color = (1.0 - ao_strength, 1.0 - ao_strength, 1.0 - ao_strength, 1.0)
    ao_ramp.color_ramp.elements[1].position = 0.88
    ao_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(ao.outputs["AO"], ao_ramp.inputs["Fac"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    pt_ramp = nt.nodes.new("ShaderNodeValToRGB")
    pt_ramp.color_ramp.elements[0].position = 0.515
    pt_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    pt_ramp.color_ramp.elements[1].position = 0.585
    pt_ramp.color_ramp.elements[1].color = (edge_wear, edge_wear, edge_wear, 1.0)
    nt.links.new(geom.outputs["Pointiness"], pt_ramp.inputs["Fac"])

    albedo_ao = nt.nodes.new("ShaderNodeMix")
    albedo_ao.data_type = "RGBA"
    albedo_ao.blend_type = "MULTIPLY"
    albedo_ao.inputs[0].default_value = 1.0
    nt.links.new(col_mix.outputs[2], albedo_ao.inputs[6])
    nt.links.new(ao_ramp.outputs["Color"], albedo_ao.inputs[7])

    albedo_final = nt.nodes.new("ShaderNodeMix")
    albedo_final.name = "__ALBEDO_FINAL__"
    albedo_final.data_type = "RGBA"
    albedo_final.blend_type = "ADD"
    albedo_final.inputs[0].default_value = 1.0
    nt.links.new(albedo_ao.outputs[2], albedo_final.inputs[6])
    nt.links.new(pt_ramp.outputs["Color"], albedo_final.inputs[7])

    nt.links.new(albedo_final.outputs[2], bsdf.inputs["Base Color"])

    r_map = nt.nodes.new("ShaderNodeMapRange")
    r_map.name = "__ROUGH_FINAL__"
    r_map.inputs["From Min"].default_value = 0.25
    r_map.inputs["From Max"].default_value = 0.85
    r_map.inputs["To Min"].default_value = max(0.08, rough - 0.12)
    r_map.inputs["To Max"].default_value = min(0.95, rough + 0.14)
    nt.links.new(noise1.outputs["Fac"], r_map.inputs["Value"])
    nt.links.new(r_map.outputs["Result"], bsdf.inputs["Roughness"])

    return mat


def make_emissive_mat(name, color, strength=2.4):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.2
    bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def create_materials(fast=False):
    return {
        "white":       make_pbr_mat("Mat_White",      (0.54, 0.53, 0.50), (0.28, 0.27, 0.25), rough=0.54, metallic=0.12, noise_scale=16.0, ao_strength=0.64, edge_wear=0.07, fast=fast),
        "white_inset": make_pbr_mat("Mat_WhiteInset", (0.42, 0.41, 0.39), (0.21, 0.20, 0.19), rough=0.58, metallic=0.15, noise_scale=18.0, ao_strength=0.64, edge_wear=0.06, fast=fast),
        "blue":        make_pbr_mat("Mat_Blue",       (0.085, 0.185, 0.36), (0.035, 0.085, 0.19), rough=0.52, metallic=0.14, noise_scale=16.0, ao_strength=0.60, edge_wear=0.11, fast=fast),
        "gunmetal":    make_pbr_mat("Mat_Gunmetal",   (0.11, 0.12, 0.13), (0.045, 0.05, 0.055), rough=0.44, metallic=0.68, noise_scale=22.0, ao_strength=0.56, edge_wear=0.14, fast=fast),
        "steel":       make_pbr_mat("Mat_Steel",      (0.19, 0.20, 0.20), (0.09, 0.095, 0.10), rough=0.42, metallic=0.58, noise_scale=20.0, ao_strength=0.54, edge_wear=0.14, fast=fast),
        "chrome":      make_pbr_mat("Mat_Chrome",     (0.68, 0.70, 0.72), (0.42, 0.45, 0.50), rough=0.20, metallic=0.90, noise_scale=30.0, ao_strength=0.30, edge_wear=0.05, fast=fast),
        "concrete":    make_pbr_mat("Mat_Concrete",   (0.28, 0.27, 0.26), (0.13, 0.13, 0.12), rough=0.74, metallic=0.10, noise_scale=22.0, ao_strength=0.62, edge_wear=0.07, fast=fast),
        "scorched":    make_pbr_mat("Mat_Scorched",   (0.065, 0.036, 0.022), (0.012, 0.008, 0.006), rough=0.68, metallic=0.42, noise_scale=12.0, ao_strength=0.76, edge_wear=0.04, fast=fast),
        "copper":      make_pbr_mat("Mat_Copper",     (0.50, 0.30, 0.17), (0.24, 0.13, 0.07), rough=0.44, metallic=0.46, noise_scale=46.0, ao_strength=0.42, edge_wear=0.10, fast=fast),
        "bay_warm":    make_pbr_mat("Mat_BayWarm",    (0.42, 0.30, 0.15), (0.17, 0.11, 0.055), rough=0.50, metallic=0.42, noise_scale=20.0, ao_strength=0.48, edge_wear=0.06, fast=fast),
        "olive":       make_pbr_mat("Mat_Olive",      (0.18, 0.21, 0.14), (0.09, 0.11, 0.07), rough=0.56, metallic=0.22, noise_scale=22.0, ao_strength=0.50, edge_wear=0.08, fast=fast),
        "hazard_y":    make_pbr_mat("Mat_HazardY",    (0.62, 0.44, 0.07), (0.38, 0.26, 0.04), rough=0.52, metallic=0.10, noise_scale=25.0, ao_strength=0.35, edge_wear=0.06, fast=fast),
        "hazard_b":    make_pbr_mat("Mat_HazardB",    (0.045, 0.045, 0.05), (0.02, 0.02, 0.025), rough=0.55, metallic=0.15, noise_scale=25.0, ao_strength=0.35, edge_wear=0.04, fast=fast),
        "cyan_glow":   make_emissive_mat("Mat_CyanGlow",  (0.14, 0.86, 1.00), strength=2.2),
        "amber_glow":  make_emissive_mat("Mat_AmberGlow", (1.00, 0.58, 0.10), strength=4.4),
        "bay_light":   make_emissive_mat("Mat_BayLight",  (1.00, 0.68, 0.22), strength=2.8),
    }


# ==============================================================================
# GEOMETRY HELPERS
# ==============================================================================
def chamfer_rect_pts(x0, x1, y0, y1, ch):
    return [
        (x0 + ch, y0), (x1 - ch, y0),
        (x1, y0 + ch), (x1, y1 - ch),
        (x1 - ch, y1), (x0 + ch, y1),
        (x0, y1 - ch), (x0, y0 + ch),
    ]


def make_chamfer_prism(name, x0, x1, y0, y1, z0, z1, ch, mat, bevel=0.006, top_inset=0.0):
    bm = bmesh.new()
    pts_bot = chamfer_rect_pts(x0, x1, y0, y1, ch)
    pts_top = chamfer_rect_pts(x0 + top_inset, x1 - top_inset, y0 + top_inset, y1 - top_inset, max(0.01, ch - top_inset * 0.6))
    vb = [bm.verts.new((px, py, z0)) for px, py in pts_bot]
    vt = [bm.verts.new((px, py, z1)) for px, py in pts_top]
    n = len(vb)
    bm.faces.new(list(reversed(vb)))
    bm.faces.new(vt)
    for i in range(n):
        ni = (i + 1) % n
        bm.faces.new([vb[i], vb[ni], vt[ni], vt[i]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh); bm.free(); set_flat(mesh)
    return add_obj(name, mesh, None, mat)


def make_box(name, x0, x1, y0, y1, z0, z1, mat, bevel=0.004):
    bm = bmesh.new()
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    sx, sy, sz = (x1 - x0), (y1 - y0), (z1 - z0)
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0)))
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh); bm.free(); set_flat(mesh)
    return add_obj(name, mesh, None, mat)


def make_cyl(name, p0, p1, r0, r1, segs, mat, cap=True, smooth=True):
    p0 = Vector(p0); p1 = Vector(p1)
    axis = p1 - p0
    length = axis.length
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=cap, cap_tris=False, segments=segs, radius1=r0, radius2=r1, depth=length)
    mid = 0.5 * (p0 + p1)
    rot = Vector((0, 0, 1)).rotation_difference(axis.normalized()).to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=Matrix.Translation(mid) @ rot, verts=bm.verts)
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh); bm.free()
    if smooth: set_smooth(mesh)
    else: set_flat(mesh)
    return add_obj(name, mesh, None, mat)


def make_rib_strap(name, pts_xz, y_center, half_w, thickness, mat):
    bm = bmesh.new()
    rings = []
    n = len(pts_xz)
    for i, (px, pz) in enumerate(pts_xz):
        if i == 0: tx, tz = pts_xz[1][0] - px, pts_xz[1][1] - pz
        elif i == n - 1: tx, tz = px - pts_xz[i-1][0], pz - pts_xz[i-1][1]
        else: tx, tz = pts_xz[i+1][0] - pts_xz[i-1][0], pts_xz[i+1][1] - pts_xz[i-1][1]
        ln = math.hypot(tx, tz) + 1e-9
        nx, nz = -tz / ln, tx / ln
        v0 = bm.verts.new((px, y_center - half_w, pz))
        v1 = bm.verts.new((px, y_center + half_w, pz))
        v2 = bm.verts.new((px + nx * thickness, y_center + half_w, pz + nz * thickness))
        v3 = bm.verts.new((px + nx * thickness, y_center - half_w, pz + nz * thickness))
        rings.append((v0, v1, v2, v3))
    for i in range(n - 1):
        a, b = rings[i], rings[i+1]
        for k in range(4):
            nk = (k + 1) % 4
            bm.faces.new([a[k], a[nk], b[nk], b[k]])
    bm.faces.new(list(reversed(rings[0]))); bm.faces.new(list(rings[-1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.003, segments=1, affect="EDGES", clamp_overlap=True)
    m = bpy.data.meshes.new(name + "_Mesh"); bm.to_mesh(m); bm.free(); set_flat(m)
    return add_obj(name, m, None, mat)


def make_rib_strap_y(name, pts_yz, x_center, half_w, thickness, mat):
    bm = bmesh.new()
    rings = []
    n = len(pts_yz)
    for i, (py, pz) in enumerate(pts_yz):
        if i == 0: ty, tz = pts_yz[1][0] - py, pts_yz[1][1] - pz
        elif i == n - 1: ty, tz = py - pts_yz[i-1][0], pz - pts_yz[i-1][1]
        else: ty, tz = pts_yz[i+1][0] - pts_yz[i-1][0], pts_yz[i+1][1] - pts_yz[i-1][1]
        ln = math.hypot(ty, tz) + 1e-9
        ny, nz = -tz / ln, ty / ln
        v0 = bm.verts.new((x_center - half_w, py, pz))
        v1 = bm.verts.new((x_center + half_w, py, pz))
        v2 = bm.verts.new((x_center + half_w, py + ny * thickness, pz + nz * thickness))
        v3 = bm.verts.new((x_center - half_w, py + ny * thickness, pz + nz * thickness))
        rings.append((v0, v1, v2, v3))
    for i in range(n - 1):
        a, b = rings[i], rings[i+1]
        for k in range(4):
            nk = (k + 1) % 4
            bm.faces.new([a[k], a[nk], b[nk], b[k]])
    bm.faces.new(list(reversed(rings[0]))); bm.faces.new(list(rings[-1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.003, segments=1, affect="EDGES", clamp_overlap=True)
    m = bpy.data.meshes.new(name + "_Mesh"); bm.to_mesh(m); bm.free(); set_flat(m)
    return add_obj(name, m, None, mat)


# ==============================================================================
# MASTER BUNKER CONSTANTS (0.96 deep in X x 1.38 wide in Y — exact concept aspect!)
# ==============================================================================
BX0, BX1 = -0.36, 0.60   # depth = 0.96 (X)
BY0, BY1 = -0.60, 0.78   # width = 1.38 (Y), centered at Y = +0.09
BAY_CY   =  0.10         # center of open armory bay on +X face
BAY_HW   =  0.280        # half-width of doorway (total opening = 0.56)
PIT_Z    = -0.400        # sunken stairwell floor, below terrain
STAIR_X0 =  0.920        # climb starts after a unit's whole body clears the lintel
STAIR_X1 =  1.610        # 1.45 world units of run at radius 2.10
N_STEPS  =  10
LINTEL_Z =  0.320        # original header underside; roof stays low


# ==============================================================================
# 1. BASE FOUNDATION PAD + DEPLOYMENT RAMP
# ==============================================================================
def build_foundation(hull, mats):
    hull.append(make_chamfer_prism("Base_Main_Lower", BX0 - 0.10, BX1 + 0.08, BY0 - 0.09, BY1 + 0.09, 0.000, 0.028, 0.15, mats["concrete"], bevel=0.005))
    hull.append(make_chamfer_prism("Base_Main_Upper", BX0 - 0.07, BX1 + 0.05, BY0 - 0.06, BY1 + 0.06, 0.028, 0.054, 0.14, mats["concrete"], bevel=0.004, top_inset=0.010))
    hull.append(make_chamfer_prism("Base_Trim_Dark",  BX0 - 0.03, BX1 + 0.03, BY0 - 0.02, BY1 + 0.02, 0.046, 0.070, 0.13, mats["gunmetal"], bevel=0.003))

    # Rear-left catcher tower L-shaped foundation pad extension
    hull.append(make_chamfer_prism("Base_Catcher_Lower", -0.92, BX0 + 0.02, -0.58, 0.26, 0.000, 0.028, 0.10, mats["concrete"], bevel=0.005))
    hull.append(make_chamfer_prism("Base_Catcher_Upper", -0.89, BX0 + 0.02, -0.55, 0.23, 0.028, 0.054, 0.09, mats["concrete"], bevel=0.004, top_inset=0.008))

    # Cut the foundation so the sunken stairwell can drop through the front pad.
    bay_y0, bay_y1 = BAY_CY - BAY_HW, BAY_CY + BAY_HW
    cutter = make_box(
        "Stairwell_FoundationCut",
        0.10,
        STAIR_X1 + 0.01,
        bay_y0 - 0.004,
        bay_y1 + 0.004,
        PIT_Z - 0.02,
        0.080,
        mats["concrete"],
        bevel=0.0,
    )
    for target_name in ("Base_Main_Lower", "Base_Main_Upper", "Base_Trim_Dark"):
        target = bpy.data.objects[target_name]
        mod = target.modifiers.new("StairCut", "BOOLEAN")
        mod.operation = "DIFFERENCE"
        mod.object = cutter
        mod.solver = "EXACT"
        bpy.context.view_layer.objects.active = target
        bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(cutter, do_unlink=True)

    # Sunken armored stairwell: pit floor, treads, and side walls in the bunker style.
    hull.append(make_box("Stair_PitFloor", 0.12, STAIR_X0, bay_y0, bay_y1, PIT_Z - 0.018, PIT_Z, mats["concrete"], bevel=0.002))
    hull.append(make_box("Stair_PitBed", 0.12, STAIR_X1, bay_y0 - 0.018, bay_y1 + 0.018, PIT_Z - 0.034, PIT_Z - 0.016, mats["gunmetal"], bevel=0.002))

    rise = (0.0 - PIT_Z) / N_STEPS
    run = (STAIR_X1 - STAIR_X0) / N_STEPS
    for i in range(N_STEPS):
        z_top = PIT_Z + (i + 1) * rise
        x0 = STAIR_X0 + i * run
        x1 = STAIR_X0 + (i + 1) * run
        hull.append(make_box(f"Stair_Tread_{i}", x0, x1 + 0.004, bay_y0 + 0.006, bay_y1 - 0.006, PIT_Z - 0.012, z_top, mats["white_inset"], bevel=0.002))
        hull.append(make_box(f"Stair_Riser_{i}", x0, x0 + 0.010, bay_y0 + 0.008, bay_y1 - 0.008, z_top - rise, z_top, mats["gunmetal"], bevel=0.001))
        hull.append(make_box(f"Stair_Nosing_{i}", x1 - 0.010, x1 + 0.004, bay_y0 + 0.008, bay_y1 - 0.008, z_top - 0.008, z_top + 0.004, mats["steel"], bevel=0.001))

    for sgn, tag in ((-1, "L"), (1, "R")):
        y_in = BAY_CY + sgn * BAY_HW
        y_out = BAY_CY + sgn * (BAY_HW + 0.034)
        y0, y1 = (y_out, y_in) if sgn < 0 else (y_in, y_out)
        hull.append(make_box(f"Stair_Wall_{tag}", 0.12, STAIR_X1, y0, y1, PIT_Z - 0.034, 0.028, mats["white"], bevel=0.003))
        hull.append(make_box(f"Stair_WallCap_{tag}", 0.12, STAIR_X1 + 0.006, y0 - 0.004, y1 + 0.004, 0.022, 0.042, mats["gunmetal"], bevel=0.002))
        hull.append(make_box(f"Stair_WallBlue_{tag}", 0.18, STAIR_X1 - 0.02, y0 + 0.006, y1 - 0.006, PIT_Z + 0.04, PIT_Z + 0.09, mats["blue"], bevel=0.002))

    hull.append(make_box("Stair_HeadWall", 0.10, 0.13, bay_y0 - 0.034, bay_y1 + 0.034, PIT_Z - 0.034, 0.054, mats["gunmetal"], bevel=0.002))
    hull.append(make_box("Stair_Lip", STAIR_X1 - 0.01, STAIR_X1 + 0.028, bay_y0 - 0.034, bay_y1 + 0.034, -0.012, 0.010, mats["gunmetal"], bevel=0.002))

    # Hazard marks sit on the stairwell rim, clear of the walking path.
    n_stripes = 8
    for sgn, tag in ((-1, "L"), (1, "R")):
        y_c = BAY_CY + sgn * (BAY_HW + 0.017)
        for k in range(n_stripes):
            mat_h = mats["hazard_y"] if k % 2 == 0 else mats["hazard_b"]
            x0 = STAIR_X0 + 0.02 + k * 0.064
            hull.append(make_box(f"Stair_Hazard_{tag}_{k}", x0, x0 + 0.028, y_c - 0.010, y_c + 0.010, 0.040, 0.046, mat_h, bevel=0.001))


# ==============================================================================
# 2. MAIN ARMORED BUNKER BODY, HOLLOW ARMORY BAY & BLUE SHOULDER FASCIA
# ==============================================================================
def build_main_bunker(hull, emiss_cyan, emiss_amber, mats):
    ch = 0.13
    # 1. Rear solid bunker block (behind the recessed bay interior)
    hull.append(make_chamfer_prism("Bunker_RearCore", BX0, 0.12, BY0, BY1, 0.054, 0.360, ch, mats["white"], bevel=0.006))

    # 2. Front-left and front-right wings flanking the open armory bay
    bay_y0, bay_y1 = BAY_CY - BAY_HW, BAY_CY + BAY_HW
    for tag, pts in (
        ("FrontLeft",  [(0.10, BY0), (BX1 - ch, BY0), (BX1, BY0 + ch), (BX1, bay_y0), (0.10, bay_y0)]),
        ("FrontRight", [(0.10, bay_y1), (BX1, bay_y1), (BX1, BY1 - ch), (BX1 - ch, BY1), (0.10, BY1)]),
    ):
        bm = bmesh.new()
        vb = [bm.verts.new((px, py, 0.054)) for px, py in pts]
        vt = [bm.verts.new((px, py, 0.360)) for px, py in pts]
        bm.faces.new(list(reversed(vb))); bm.faces.new(vt)
        for i in range(len(vb)):
            ni = (i + 1) % len(vb)
            bm.faces.new([vb[i], vb[ni], vt[ni], vt[i]])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.006, segments=1, affect="EDGES", clamp_overlap=True)
        m = bpy.data.meshes.new(f"Bunker_{tag}_Mesh"); bm.to_mesh(m); bm.free(); set_flat(m)
        hull.append(add_obj(f"Bunker_{tag}", m, None, mats["white"]))

    # Front-left chamfer recessed armor inset panel + dark vertical seam border
    ch_frame = make_box("Chamfer_Frame_FL", -0.056, 0.056, -0.006, 0.006, 0.150, 0.320, mats["gunmetal"], bevel=0.002)
    ch_frame.location = (BX1 - ch * 0.5, BY0 + ch * 0.5, 0.0)
    ch_frame.rotation_euler = (0.0, 0.0, math.radians(45.0))
    hull.append(ch_frame)
    ch_panel = make_box("Chamfer_Inset_FL", -0.046, 0.046, -0.010, 0.010, 0.160, 0.310, mats["white_inset"], bevel=0.003)
    ch_panel.location = (BX1 - ch * 0.5, BY0 + ch * 0.5, 0.0)
    ch_panel.rotation_euler = (0.0, 0.0, math.radians(45.0))
    hull.append(ch_panel)
    # Dark horizontal trim band around base of blue shoulder fascia (frames LED strips!)
    hull.append(make_chamfer_prism("Shoulder_TrimDark", BX0 - 0.004, BX1 + 0.004, BY0 - 0.004, BY1 + 0.004, 0.344, 0.362, ch, mats["gunmetal"], bevel=0.002))

    # Header lintel above armory bay opening
    hull.append(make_box("Bunker_BayHeader", 0.12, BX1, bay_y0 - 0.01, bay_y1 + 0.01, 0.320, 0.362, mats["gunmetal"], bevel=0.004))

    # 3. Sloped 45-degree Shoulder Fascia (z = 0.355 -> 0.468)
    bm = bmesh.new()
    pb = chamfer_rect_pts(BX0, BX1, BY0, BY1, ch)
    pt = chamfer_rect_pts(BX0 + 0.10, BX1 - 0.10, BY0 + 0.10, BY1 - 0.10, ch - 0.03)
    vb = [bm.verts.new((px, py, 0.355)) for px, py in pb]
    vt = [bm.verts.new((px, py, 0.468)) for px, py in pt]
    bm.faces.new(list(reversed(vb)))
    f_top = bm.faces.new(vt); f_top.material_index = 0
    for i in range(8):
        ni = (i + 1) % 8
        f = bm.faces.new([vb[i], vb[ni], vt[ni], vt[i]])
        f.material_index = 1 if (i % 2 == 0) else 0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.006, segments=1, affect="EDGES", clamp_overlap=True)
    mf = bpy.data.meshes.new("Bunker_Shoulder_Mesh"); bm.to_mesh(mf); bm.free(); set_flat(mf)
    sh_obj = add_obj("Bunker_Shoulder", mf, None, None)
    sh_obj.data.materials.append(mats["white"])
    sh_obj.data.materials.append(mats["blue"])
    hull.append(sh_obj)

    # 4. Stepped Upper Roof Tier (z = 0.465 -> 0.558)
    rx0, rx1 = BX0 + 0.12, BX1 - 0.18
    ry0, ry1 = BY0 + 0.13, BY1 - 0.13
    bm = bmesh.new()
    rpb = chamfer_rect_pts(rx0, rx1, ry0, ry1, 0.10)
    rpt = chamfer_rect_pts(rx0 + 0.08, rx1 - 0.08, ry0 + 0.08, ry1 - 0.08, 0.075)
    vb = [bm.verts.new((px, py, 0.465)) for px, py in rpb]
    vt = [bm.verts.new((px, py, 0.558)) for px, py in rpt]
    bm.faces.new(list(reversed(vb)))
    f_top = bm.faces.new(vt); f_top.material_index = 0
    for i in range(8):
        ni = (i + 1) % 8
        f = bm.faces.new([vb[i], vb[ni], vt[ni], vt[i]])
        f.material_index = 1 if i in (0, 6) else 0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.005, segments=1, affect="EDGES", clamp_overlap=True)
    mrf = bpy.data.meshes.new("Bunker_UpperRoof_Mesh"); bm.to_mesh(mrf); bm.free(); set_flat(mrf)
    urf_obj = add_obj("Bunker_UpperRoof", mrf, None, None)
    urf_obj.data.materials.append(mats["white"])
    urf_obj.data.materials.append(mats["blue"])
    hull.append(urf_obj)

    # Roof armor detail plates + dark recessed panel seam lines
    hull.append(make_box("Roof_Plate_1", rx0 + 0.10, rx1 - 0.10, ry0 + 0.20, BAY_CY - 0.04, 0.556, 0.566, mats["white_inset"], bevel=0.003))
    hull.append(make_box("Roof_Plate_2", rx0 + 0.10, rx1 - 0.10, BAY_CY + 0.04, ry1 - 0.20, 0.556, 0.565, mats["white_inset"], bevel=0.003))
    hull.append(make_box("Roof_Seam_Mid", rx0 + 0.08, rx1 - 0.08, BAY_CY - 0.006, BAY_CY + 0.006, 0.555, 0.561, mats["gunmetal"], bevel=0.001))
    hull.append(make_box("Roof_Vent_Center", -0.02, 0.12, -0.02, 0.14, 0.556, 0.576, mats["gunmetal"], bevel=0.003))
    hull.append(make_box("Roof_Pad_BackR",  -0.14, -0.02, 0.44, 0.56, 0.556, 0.572, mats["steel"], bevel=0.003))
    # Dark vertical panel seams on front chamfer & side walls
    hull.append(make_box("Wall_Seam_Left1", -0.02, 0.00, BY0 - 0.006, BY0 + 0.006, 0.070, 0.348, mats["gunmetal"], bevel=0.001))
    hull.append(make_box("Wall_Seam_Left2",  0.34, 0.36, BY0 - 0.006, BY0 + 0.006, 0.070, 0.348, mats["gunmetal"], bevel=0.001))
    # Dark panel seam frames on front-left and front-right +X walls
    hull.append(make_box("FrontL_WallTrim", BX1 - 0.004, BX1 + 0.008, bay_y0 - 0.28, bay_y0 - 0.05, 0.175, 0.186, mats["gunmetal"], bevel=0.001))
    hull.append(make_box("FrontR_WallTrim", BX1 - 0.004, BX1 + 0.008, bay_y1 + 0.05, bay_y1 + 0.28, 0.175, 0.186, mats["gunmetal"], bevel=0.001))

    # 5. Seamless Over-Arching Dark Gunmetal Structural Ribs!
    pts_x_arch = [
        (BX0 - 0.002, 0.054), (BX0 - 0.002, 0.356), (BX0 + 0.098, 0.468),
        (rx0, 0.468), (rx0 + 0.08, 0.559), (rx1 - 0.08, 0.559),
        (rx1, 0.468), (BX1 - 0.098, 0.468), (BX1 + 0.002, 0.356), (BX1 + 0.002, 0.054),
    ]
    for ry, tag in ((bay_y0 - 0.015, "L"), (bay_y1 + 0.015, "R")):
        hull.append(make_rib_strap(f"ArchRibX_{tag}", pts_x_arch, ry, half_w=0.025, thickness=0.022, mat=mats["gunmetal"]))

    pts_y_arch = [
        (BY0 - 0.002, 0.054), (BY0 - 0.002, 0.356), (BY0 + 0.098, 0.468),
        (ry0, 0.468), (ry0 + 0.08, 0.559), (ry1 - 0.08, 0.559),
        (ry1, 0.468), (BY1 - 0.098, 0.468), (BY1 + 0.002, 0.356), (BY1 + 0.002, 0.054),
    ]
    for rx, tag in ((-0.04, "B"), (0.28, "F")):
        hull.append(make_rib_strap_y(f"ArchRibY_{tag}", pts_y_arch, rx, half_w=0.024, thickness=0.022, mat=mats["gunmetal"]))

    # Recessed horizontal ribbed pipe/conduit on +X upper roof bevel (above bay door)
    hull.append(make_box("Roof_ConduitRecess", rx1 - 0.07, rx1 + 0.005, bay_y0 + 0.03, bay_y1 - 0.03, 0.475, 0.525, mats["gunmetal"], bevel=0.003))
    hull.append(make_cyl("Roof_ConduitPipe", (rx1 - 0.012, bay_y0 + 0.04, 0.502), (rx1 - 0.012, bay_y1 - 0.04, 0.502), 0.017, 0.017, 12, mats["steel"], smooth=True))
    for k in range(-4, 5):
        cy_k = BAY_CY + k * 0.038
        hull.append(make_cyl(f"Roof_ConduitRing_{k}", (rx1 - 0.012, cy_k - 0.005, 0.502), (rx1 - 0.012, cy_k + 0.005, 0.502), 0.022, 0.022, 12, mats["gunmetal"], smooth=False))

    # Thin Cyan LED accent strips along shoulder fascia
    emiss_cyan.append(make_box("LED_BayCenter", BX1 - 0.005, BX1 + 0.008, BAY_CY - 0.10, BAY_CY + 0.10, 0.358, 0.371, mats["cyan_glow"], bevel=0.001))
    emiss_cyan.append(make_box("LED_FrontL",    BX1 - 0.005, BX1 + 0.008, bay_y0 - 0.19, bay_y0 - 0.08, 0.358, 0.371, mats["cyan_glow"], bevel=0.001))
    emiss_cyan.append(make_box("LED_FrontR",    BX1 - 0.005, BX1 + 0.008, bay_y1 + 0.08, bay_y1 + 0.19, 0.358, 0.371, mats["cyan_glow"], bevel=0.001))
    emiss_cyan.append(make_box("LED_LeftF",     0.04, 0.20,  BY0 - 0.008, BY0 + 0.005, 0.358, 0.371, mats["cyan_glow"], bevel=0.001))
    emiss_cyan.append(make_box("LED_LeftB",    -0.25, -0.11, BY0 - 0.008, BY0 + 0.005, 0.358, 0.371, mats["cyan_glow"], bevel=0.001))

    # Heavy dark-metal corner buttress feet + vertical chamfer fins
    buttress_coords = [
        (BX1 - 0.06, BY0 + 0.06, -math.pi/4),
        (BX1 - 0.06, BY1 - 0.06,  math.pi/4),
        (BX0 + 0.06, BY0 + 0.06, -3*math.pi/4),
        (BX0 + 0.06, BY1 - 0.06,  3*math.pi/4),
    ]
    for idx, (bx, by, ang) in enumerate(buttress_coords):
        b = make_box(f"Corner_Buttress_{idx}", -0.042, 0.042, -0.052, 0.052, 0.054, 0.165, mats["gunmetal"], bevel=0.005)
        b.location = (bx, by, 0.0); b.rotation_euler = (0.0, 0.0, ang)
        hull.append(b)
        if idx == 0:
            for d_off in (-0.085, 0.085):
                bf = make_box(f"Corner_Fin_{d_off:.2f}", -0.020, 0.020, -0.026, 0.026, 0.054, 0.145, mats["steel"], bevel=0.004)
                bf.location = (bx + d_off * math.cos(ang + math.pi/2), by + d_off * math.sin(ang + math.pi/2), 0.0)
                bf.rotation_euler = (0.0, 0.0, ang)
                hull.append(bf)

    # ==========================================================================
    # ARMORY BAY INTERIOR + RIFLE RACKS + DOUBLE HINGED BLAST DOORS
    # ==========================================================================
    hull.append(make_box("Bay_Floor",    0.12, BX1 - 0.03, bay_y0, bay_y1, PIT_Z, PIT_Z + 0.012, mats["bay_warm"], bevel=0.002))
    hull.append(make_box("Bay_BackWall", 0.12, 0.15,       bay_y0, bay_y1, PIT_Z, 0.320, mats["bay_warm"], bevel=0.003))
    hull.append(make_box("Bay_WallL",    0.12, BX1 - 0.03, bay_y0, bay_y0 + 0.02, PIT_Z, 0.320, mats["bay_warm"], bevel=0.002))
    hull.append(make_box("Bay_WallR",    0.12, BX1 - 0.03, bay_y1 - 0.02, bay_y1, PIT_Z, 0.320, mats["bay_warm"], bevel=0.002))
    for k in range(5):
        fx = 0.18 + k * 0.090
        hull.append(make_box(f"Bay_FloorRib_{k}", fx, fx + 0.014, bay_y0 + 0.02, bay_y1 - 0.02, PIT_Z + 0.010, PIT_Z + 0.016, mats["gunmetal"], bevel=0.001))

    emiss_amber.append(make_box("Bay_CeilingLight1", 0.22, BX1 - 0.06, BAY_CY - 0.14, BAY_CY + 0.14, 0.312, 0.321, mats["bay_light"], bevel=0.001))

    # Rifle racks along inside of left & right bay walls
    for sgn, tag in ((-1, "L"), (1, "R")):
        wy = BAY_CY + sgn * (BAY_HW - 0.008)
        hull.append(make_box(f"Bay_RackRail_{tag}", 0.18, BX1 - 0.06, wy - 0.006, wy + 0.006, 0.145, 0.165, mats["gunmetal"], bevel=0.002))
        hull.append(make_box(f"Bay_RackBase_{tag}", 0.18, BX1 - 0.06, wy - 0.007, wy + 0.007, PIT_Z + 0.012, PIT_Z + 0.043, mats["gunmetal"], bevel=0.002))
        for k in range(6):
            rx = 0.21 + k * 0.058
            hull.append(make_box(f"Bay_Rifle_{tag}_{k}", rx - 0.005, rx + 0.005, wy - 0.005, wy + 0.005, PIT_Z + 0.043, PIT_Z + 0.203, mats["gunmetal"], bevel=0.002))

    # Doorway dark bevel jambs, extended down into the sunken stairwell
    hull.append(make_box("Bay_JambL", BX1 - 0.04, BX1 + 0.008, bay_y0 - 0.015, bay_y0 + 0.015, PIT_Z, 0.325, mats["gunmetal"], bevel=0.003))
    hull.append(make_box("Bay_JambR", BX1 - 0.04, BX1 + 0.008, bay_y1 - 0.015, bay_y1 + 0.015, PIT_Z, 0.325, mats["gunmetal"], bevel=0.003))

    # Double Hinged Heavy Blast Doors swung open outward
    for sgn, tag in ((-1, "L"), (1, "R")):
        hinge_y = BAY_CY + sgn * (BAY_HW - 0.005)
        hinge_x = BX1 + 0.008
        d_slab    = make_box(f"Bay_Door_{tag}",   0.00, 0.235, -0.015, 0.015, 0.060, 0.318, mats["steel"], bevel=0.004)
        d_frame_t = make_box(f"Bay_DoorFT_{tag}", 0.01, 0.228, -0.024, 0.024, 0.285, 0.315, mats["gunmetal"], bevel=0.002)
        d_frame_b = make_box(f"Bay_DoorFB_{tag}", 0.01, 0.228, -0.024, 0.024, 0.063, 0.093, mats["gunmetal"], bevel=0.002)
        d_frame_m = make_box(f"Bay_DoorFM_{tag}", 0.01, 0.228, -0.024, 0.024, 0.175, 0.205, mats["gunmetal"], bevel=0.002)
        d_frame_e = make_box(f"Bay_DoorFE_{tag}", 0.205, 0.235, -0.024, 0.024, 0.060, 0.318, mats["gunmetal"], bevel=0.002)
        d_frame_h = make_box(f"Bay_DoorFH_{tag}", 0.00, 0.032, -0.024, 0.024, 0.060, 0.318, mats["gunmetal"], bevel=0.002)
        d_blue    = make_box(f"Bay_DoorBlue_{tag}", 0.04, 0.180, -0.020, 0.020, 0.215, 0.275, mats["blue"], bevel=0.002)
        d_white   = make_box(f"Bay_DoorWhite_{tag}", 0.04, 0.180, -0.019, 0.019, 0.100, 0.168, mats["white_inset"], bevel=0.002)
        d_diag1   = make_cyl(f"Bay_DoorD1_{tag}", (0.025, 0.0, 0.085), (0.205, 0.0, 0.295), 0.012, 0.012, 4, mats["gunmetal"], smooth=False)
        d_diag2   = make_cyl(f"Bay_DoorD2_{tag}", (0.025, 0.0, 0.295), (0.205, 0.0, 0.085), 0.012, 0.012, 4, mats["gunmetal"], smooth=False)
        rot_z = math.radians(-10.0 if sgn < 0 else 10.0)
        for part in (d_slab, d_frame_t, d_frame_b, d_frame_m, d_frame_e, d_frame_h, d_blue, d_white, d_diag1, d_diag2):
            part.location = (hinge_x, hinge_y, 0.0)
            part.rotation_euler = (0.0, 0.0, rot_z)
            hull.append(part)

    # Front +X flanking equipment boxes & conduit cable (now plenty of room on both sides of doorway!)
    hull.append(make_box("FrontL_Crate", BX1 - 0.02, BX1 + 0.072, bay_y0 - 0.25, bay_y0 - 0.07, 0.054, 0.168, mats["steel"], bevel=0.005))
    hull.append(make_box("FrontL_JBox",  BX1 - 0.02, BX1 + 0.055, bay_y0 - 0.23, bay_y0 - 0.10, 0.195, 0.298, mats["steel"], bevel=0.005))
    hull.append(make_cyl("FrontL_Cable", (BX1 + 0.025, bay_y0 - 0.23, 0.245), (BX1 + 0.025, bay_y0 - 0.26, 0.165), 0.007, 0.007, 8, mats["gunmetal"]))
    hull.append(make_box("FrontR_CrateBot", BX1 - 0.02, BX1 + 0.072, bay_y1 + 0.07, bay_y1 + 0.25, 0.054, 0.168, mats["steel"], bevel=0.005))
    hull.append(make_box("FrontR_CrateTop", BX1 - 0.02, BX1 + 0.062, bay_y1 + 0.08, bay_y1 + 0.24, 0.185, 0.295, mats["steel"], bevel=0.005))

    # Back (-X) armored olive personnel door + far-right (+Y) vents (turnaround accuracy)
    hull.append(make_box("Back_DoorFrame", BX0 - 0.025, BX0 + 0.005, 0.15, 0.37, 0.054, 0.295, mats["gunmetal"], bevel=0.004))
    hull.append(make_box("Back_DoorSlab",  BX0 - 0.032, BX0 + 0.000, 0.17, 0.35, 0.064, 0.285, mats["olive"], bevel=0.004))
    hull.append(make_box("Right_VentFrame", -0.02, 0.22, BY1 - 0.010, BY1 + 0.028, 0.18, 0.31, mats["gunmetal"], bevel=0.004))
    hull.append(make_box("Right_LowerBox",  -0.04, 0.22, BY1 - 0.010, BY1 + 0.045, 0.054, 0.155, mats["steel"], bevel=0.005))


# ==============================================================================
# 3. FRONT-LEFT FLANK: TWIN TANKS & 2x4 GLOWING CYAN CELL RACK (-Y wall)
# ==============================================================================
def build_left_flank_props(hull, emiss_cyan, mats):
    # Twin vertical white-and-blue tanks near front-left (x = 0.20 and 0.08, y = BY0 - 0.035)
    for idx, tx in enumerate((0.20, 0.08)):
        ty = BY0 - 0.035
        hull.append(make_box(f"Tank_Base_{idx}", tx - 0.046, tx + 0.046, ty - 0.048, BY0 + 0.01, 0.054, 0.106, mats["gunmetal"], bevel=0.004))
        hull.append(make_cyl(f"Tank_Body_{idx}", (tx, ty, 0.106), (tx, ty, 0.302), 0.048, 0.048, 20, mats["white"]))
        hull.append(make_cyl(f"Tank_Dome_{idx}", (tx, ty, 0.302), (tx, ty, 0.328), 0.048, 0.028, 20, mats["white"]))
        hull.append(make_cyl(f"Tank_Cap_{idx}",  (tx, ty, 0.328), (tx, ty, 0.348), 0.019, 0.016, 14, mats["gunmetal"]))
        hull.append(make_cyl(f"Tank_Blue1_{idx}", (tx, ty, 0.130), (tx, ty, 0.168), 0.0495, 0.0495, 20, mats["blue"]))
        hull.append(make_cyl(f"Tank_Blue2_{idx}", (tx, ty, 0.248), (tx, ty, 0.286), 0.0495, 0.0495, 20, mats["blue"]))
        for sz in (0.180, 0.238):
            hull.append(make_cyl(f"Tank_Strap_{idx}_{sz:.2f}", (tx, ty, sz - 0.007), (tx, ty, sz + 0.007), 0.052, 0.052, 20, mats["gunmetal"], smooth=False))

    # 2x4 Glowing Cyan Power Cell Rack
    rx0, rx1 = -0.31, -0.09
    ry_back, ry_front = BY0 + 0.005, BY0 - 0.072
    hull.append(make_box("CellRack_Back", rx0, rx1, ry_back - 0.015, ry_back + 0.010, 0.090, 0.335, mats["gunmetal"], bevel=0.003))
    for sz, nm in ((0.098, "Bot"), (0.212, "Mid"), (0.326, "Top")):
        hull.append(make_box(f"CellRack_Shelf_{nm}", rx0 - 0.010, rx1 + 0.010, ry_front, ry_back, sz - 0.012, sz + 0.012, mats["gunmetal"], bevel=0.003))
    for sx, nm in ((rx0 - 0.008, "L"), (rx1 + 0.008, "R")):
        hull.append(make_box(f"CellRack_Post_{nm}", sx - 0.010, sx + 0.010, ry_front, ry_back, 0.090, 0.335, mats["gunmetal"], bevel=0.003))
    for bz in (0.135, 0.248):
        hull.append(make_box(f"CellRack_Bar_{bz:.2f}", rx0 - 0.006, rx1 + 0.006, ry_front - 0.006, ry_front + 0.010, bz - 0.006, bz + 0.006, mats["gunmetal"], bevel=0.001))

    for row, (z0, z1) in enumerate(((0.114, 0.194), (0.228, 0.308))):
        for col in range(4):
            cx = rx0 + 0.028 + col * 0.054
            cy = BY0 - 0.038
            hull.append(make_cyl(f"Cell_CapB_{row}_{col}", (cx, cy, z0 - 0.007), (cx, cy, z0 + 0.010), 0.018, 0.018, 12, mats["gunmetal"]))
            hull.append(make_cyl(f"Cell_CapT_{row}_{col}", (cx, cy, z1 - 0.010), (cx, cy, z1 + 0.007), 0.018, 0.018, 12, mats["gunmetal"]))
            emiss_cyan.append(make_cyl(f"Cell_Glow_{row}_{col}", (cx, cy, z0 + 0.009), (cx, cy, z1 - 0.009), 0.0135, 0.0135, 14, mats["cyan_glow"]))
            if col < 3:
                dx = cx + 0.027
                hull.append(make_box(f"Cell_Div_{row}_{col}", dx - 0.004, dx + 0.004, ry_front + 0.004, ry_back, z0 - 0.006, z1 + 0.006, mats["gunmetal"], bevel=0.001))


# ==============================================================================
# 4. ROOF RADAR DISH, HATCH, SENSOR POD & AMBER BEACONS
# ==============================================================================
def build_roof_props(hull, emiss_amber, mats):
    z_roof = 0.558

    # Small white/blue equipment hatch on left-center roof
    hull.append(make_chamfer_prism("Roof_HatchBase", -0.02, 0.14, -0.28, -0.14, z_roof, z_roof + 0.048, 0.022, mats["white"], bevel=0.004, top_inset=0.012))
    hull.append(make_box("Roof_HatchBlue", 0.01, 0.08, -0.275, -0.145, z_roof + 0.015, z_roof + 0.050, mats["blue"], bevel=0.003))

    # Small twin-lens sensor pod near front-right of roof
    hull.append(make_box("Roof_SensorBox", 0.18, 0.27, 0.24, 0.35, z_roof, z_roof + 0.040, mats["steel"], bevel=0.004))
    for sy in (0.265, 0.320):
        hull.append(make_cyl(f"Roof_Lens_{sy:.2f}", (0.265, sy, z_roof + 0.020), (0.285, sy, z_roof + 0.020), 0.013, 0.013, 12, mats["blue"]))

    # Two rooftop amber warning beacons + thin vertical whip antennas
    beacon_locs = [
        (-0.14, -0.34, "BackL"),
        ( 0.24,  0.50, "FrontR"),
    ]
    for bx, by, tag in beacon_locs:
        hull.append(make_cyl(f"Beacon_Base_{tag}", (bx, by, z_roof), (bx, by, z_roof + 0.058), 0.015, 0.011, 10, mats["gunmetal"]))
        emiss_amber.append(make_cyl(f"Beacon_Lamp_{tag}", (bx, by, z_roof + 0.058), (bx, by, z_roof + 0.092), 0.013, 0.010, 12, mats["amber_glow"]))
        hull.append(make_cyl(f"Beacon_Whip_{tag}", (bx - 0.022, by - 0.010, z_roof), (bx - 0.022, by - 0.010, z_roof + 0.155), 0.0035, 0.002, 6, mats["gunmetal"]))

    # ROOF RADAR DISH ASSEMBLY (centered at x = 0.02, y = 0.25)
    rx, ry = 0.01, 0.37
    hull.append(make_cyl("Radar_Ped1", (rx, ry, z_roof), (rx, ry, z_roof + 0.028), 0.115, 0.105, 24, mats["gunmetal"]))
    hull.append(make_cyl("Radar_Ped2", (rx, ry, z_roof + 0.028), (rx, ry, z_roof + 0.072), 0.082, 0.068, 24, mats["steel"]))
    hull.append(make_cyl("Radar_Neck", (rx, ry, z_roof + 0.072), (rx, ry, z_roof + 0.125), 0.042, 0.036, 16, mats["gunmetal"]))
    hull.append(make_box("Radar_Yoke", rx - 0.055, rx + 0.055, ry - 0.025, ry + 0.025, z_roof + 0.110, z_roof + 0.165, mats["gunmetal"], bevel=0.004))

    dish_center = Vector((rx + 0.01, ry - 0.01, z_roof + 0.215))
    dish_yaw = math.radians(-42.0)
    dish_pitch = math.radians(-10.0)
    dish_rot = Euler((0.0, dish_pitch, dish_yaw), "XYZ").to_matrix().to_4x4()
    dish_mat = Matrix.Translation(dish_center) @ dish_rot

    bm = bmesh.new()
    ny, nz = 12, 8
    W_d, H_d = 0.31, 0.155
    grid = []
    for iz in range(nz + 1):
        row = []
        vz = (iz / nz - 0.5) * H_d
        for iy in range(ny + 1):
            vy = (iy / ny - 0.5) * W_d
            vx = 0.040 * ((vy / (W_d * 0.5))**2 + 0.65 * (vz / (H_d * 0.5))**2)
            if (abs(vy) > W_d * 0.37) and (abs(vz) > H_d * 0.33):
                vy *= 0.87; vz *= 0.85
            row.append(bm.verts.new((vx, vy, vz)))
        grid.append(row)
    for iz in range(nz):
        for iy in range(ny):
            bm.faces.new([grid[iz][iy], grid[iz][iy+1], grid[iz+1][iy+1], grid[iz+1][iy]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ret = bmesh.ops.extrude_face_region(bm, geom=list(bm.faces))
    extr_verts = [e for e in ret["geom"] if isinstance(e, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=extr_verts, vec=(-0.010, 0.0, 0.0))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.transform(bm, matrix=dish_mat, verts=bm.verts)
    md = bpy.data.meshes.new("Radar_Dish_Mesh"); bm.to_mesh(md); bm.free(); set_smooth(md)
    hull.append(add_obj("Radar_Dish", md, None, mats["copper"]))

    for fy in (-W_d*0.46, -W_d*0.31, -W_d*0.16, 0.0, W_d*0.16, W_d*0.31, W_d*0.46):
        r_bar = 0.006 if abs(fy) > W_d*0.40 else 0.0032
        p0 = dish_mat @ Vector((0.040*(fy/(W_d*0.5))**2 + 0.005, fy, -H_d*0.45))
        p1 = dish_mat @ Vector((0.040*(fy/(W_d*0.5))**2 + 0.005, fy,  H_d*0.45))
        hull.append(make_cyl(f"Radar_VBar_{fy:.3f}", p0, p1, r_bar, r_bar, 6, mats["gunmetal"], smooth=False))
    for fz in (-H_d*0.46, -H_d*0.23, 0.0, H_d*0.23, H_d*0.46):
        r_bar = 0.006 if abs(fz) > H_d*0.40 else 0.0032
        p0 = dish_mat @ Vector((0.026, -W_d*0.44, fz))
        p1 = dish_mat @ Vector((0.026,  W_d*0.44, fz))
        hull.append(make_cyl(f"Radar_HBar_{fz:.3f}", p0, p1, r_bar, r_bar, 6, mats["gunmetal"], smooth=False))

    fh0 = dish_mat @ Vector((0.00, 0.0, 0.0))
    fh1 = dish_mat @ Vector((0.105, 0.0, 0.0))
    hull.append(make_cyl("Radar_FeedHorn", fh0, fh1, 0.013, 0.020, 12, mats["gunmetal"]))
    st0 = dish_mat @ Vector((0.018, -W_d*0.26, H_d*0.44))
    st1 = dish_mat @ Vector((0.018, -W_d*0.26, H_d*0.44 + 0.072))
    hull.append(make_cyl("Radar_Stub", st0, st1, 0.004, 0.002, 6, mats["gunmetal"]))


# ==============================================================================
# 5. REAR-LEFT DROP-POD CATCHER / LAUNCH CRADLE TOWER
# ==============================================================================
def build_drop_pod_catcher(hull, mats):
    cx, cy = -0.43, 0.005
    z_bot, z_top = 0.054, 0.950
    r_in, r_out = 0.145, 0.195

    ang_start = math.radians(34.0)
    ang_end   = math.radians(290.0)
    segs = 28

    bm = bmesh.new()
    rings_in_b, rings_out_b = [], []
    rings_in_t, rings_out_t = [], []
    for i in range(segs + 1):
        a = ang_start + (ang_end - ang_start) * (i / segs)
        ca, sa = math.cos(a), math.sin(a)
        rings_in_b.append(bm.verts.new((cx + r_in * ca, cy + r_in * sa, z_bot)))
        rings_out_b.append(bm.verts.new((cx + r_out * ca, cy + r_out * sa, z_bot)))
        zt = z_top if (0.16 <= i/segs <= 0.84) else (z_top - 0.036)
        rings_in_t.append(bm.verts.new((cx + r_in * ca, cy + r_in * sa, zt)))
        rings_out_t.append(bm.verts.new((cx + r_out * ca, cy + r_out * sa, zt)))

    for i in range(segs):
        f_in = bm.faces.new([rings_in_b[i+1], rings_in_b[i], rings_in_t[i], rings_in_t[i+1]])
        f_in.material_index = 0
        f_out = bm.faces.new([rings_out_b[i], rings_out_b[i+1], rings_out_t[i+1], rings_out_t[i]])
        f_out.material_index = 1
        f_top = bm.faces.new([rings_in_t[i], rings_out_t[i], rings_out_t[i+1], rings_in_t[i+1]])
        f_top.material_index = 1
        bm.faces.new([rings_out_b[i], rings_in_b[i], rings_in_b[i+1], rings_out_b[i+1]])

    f_c0 = bm.faces.new([rings_in_b[0], rings_out_b[0], rings_out_t[0], rings_in_t[0]])
    f_c0.material_index = 1
    f_c1 = bm.faces.new([rings_out_b[-1], rings_in_b[-1], rings_in_t[-1], rings_out_t[-1]])
    f_c1.material_index = 1

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mc = bpy.data.meshes.new("Catcher_Chute_Mesh"); bm.to_mesh(mc); bm.free(); set_smooth(mc)
    ch_obj = add_obj("Catcher_Chute", mc, None, None)
    ch_obj.data.materials.append(mats["scorched"])
    ch_obj.data.materials.append(mats["steel"])
    hull.append(ch_obj)

    # White armored outer collar/housing + dark trim band
    hull.append(make_chamfer_prism("Catcher_WhiteL",    cx - 0.14, cx + 0.06, cy - 0.250, cy - 0.155, 0.054, 0.780, 0.035, mats["white"], bevel=0.007))
    hull.append(make_box("Catcher_TrimL", cx - 0.145, cx + 0.065, cy - 0.256, cy - 0.242, 0.28, 0.32, mats["gunmetal"], bevel=0.003))
    hull.append(make_chamfer_prism("Catcher_WhiteR",    cx - 0.14, cx + 0.06, cy + 0.155, cy + 0.250, 0.054, 0.780, 0.035, mats["white"], bevel=0.007))
    hull.append(make_chamfer_prism("Catcher_WhiteBack", cx - 0.255, cx - 0.10, cy - 0.21, cy + 0.21, 0.054, 0.800, 0.045, mats["white"], bevel=0.007))

    # 3 Snug Dark-Gunmetal Clamping Jaws gripping both front lips
    for j_idx, jz in enumerate((0.465, 0.575, 0.685)):
        hull.append(make_box(f"Catcher_JawL_Side_{j_idx}", cx + 0.00, cx + 0.150, cy - 0.220, cy - 0.155, jz - 0.025, jz + 0.025, mats["gunmetal"], bevel=0.005))
        hull.append(make_box(f"Catcher_JawL_Tip_{j_idx}",  cx + 0.105, cx + 0.175, cy - 0.185, cy - 0.052, jz - 0.023, jz + 0.023, mats["steel"], bevel=0.005))
        hull.append(make_box(f"Catcher_JawR_Side_{j_idx}", cx + 0.00, cx + 0.150, cy + 0.155, cy + 0.220, jz - 0.025, jz + 0.025, mats["gunmetal"], bevel=0.005))
        hull.append(make_box(f"Catcher_JawR_Tip_{j_idx}",  cx + 0.105, cx + 0.175, cy + 0.052, cy + 0.185, jz - 0.023, jz + 0.023, mats["steel"], bevel=0.005))

    # 2 Bold Angled Telescoping Hydraulic Piston Struts
    struts = [
        ("L", (cx - 0.04, cy - 0.250, 0.645), (-0.82, -0.44, 0.085)),
        ("R", (cx - 0.04, cy + 0.250, 0.635), (-0.59,  0.26, 0.085)),
    ]
    for tag, p_top, p_bot in struts:
        pt = Vector(p_top); pb = Vector(p_bot)
        pm = pt.lerp(pb, 0.45)
        hull.append(make_box(f"Strut_TopClevis_{tag}", pt.x - 0.042, pt.x + 0.042, pt.y - 0.038, pt.y + 0.038, pt.z - 0.050, pt.z + 0.050, mats["gunmetal"], bevel=0.005))
        hull.append(make_box(f"Strut_BotAnchor_{tag}", pb.x - 0.068, pb.x + 0.068, pb.y - 0.068, pb.y + 0.068, 0.054, pb.z + 0.058, mats["gunmetal"], bevel=0.006))
        hull.append(make_cyl(f"Strut_Rod_{tag}", pt, pm, 0.024, 0.024, 16, mats["chrome"]))
        hull.append(make_cyl(f"Strut_Cyl_{tag}", pm, pb, 0.045, 0.049, 16, mats["steel"]))
        hull.append(make_cyl(f"Strut_Collar_{tag}", pt.lerp(pb, 0.43), pt.lerp(pb, 0.49), 0.056, 0.056, 16, mats["gunmetal"], smooth=False))

    # Rear-left Exhaust Stack / Louvered Vent Hood
    ex, ey = cx - 0.21, cy - 0.18
    hull.append(make_cyl("Exhaust_Canister", (ex, ey, 0.56), (ex, ey, 0.78), 0.048, 0.044, 16, mats["blue"]))
    hull.append(make_cyl("Exhaust_Neck",     (ex, ey, 0.76), (ex, ey, 0.83), 0.040, 0.038, 12, mats["gunmetal"]))
    hood = make_box("Exhaust_Hood", -0.048, 0.048, -0.052, 0.052, -0.045, 0.045, mats["steel"], bevel=0.005)
    hood.location = (ex, ey, 0.865)
    hood.rotation_euler = (math.radians(16.0), math.radians(-14.0), 0.0)
    hull.append(hood)
    for lz in (-0.022, 0.0, 0.022):
        lf = make_box(f"Exhaust_Louver_{lz:.3f}", 0.036, 0.056, -0.042, 0.042, lz - 0.005, lz + 0.005, mats["gunmetal"], bevel=0.001)
        lf.location = (ex, ey, 0.865)
        lf.rotation_euler = (math.radians(16.0), math.radians(-14.0), 0.0)
        hull.append(lf)


# ==============================================================================
# JOIN, CYCLES EMIT BAKE & EXPORT
# ==============================================================================
def join_objects(objs, new_name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    joined = bpy.context.active_object
    joined.name = new_name
    return joined


def bake_pbr_atlas(obj, atlas_name, res=2048, samples=24):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.003)
    bpy.ops.object.mode_set(mode="OBJECT")

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 4

    img_alb = bpy.data.images.new(f"{atlas_name}_Albedo", width=res, height=res, alpha=False)
    img_rgh = bpy.data.images.new(f"{atlas_name}_Roughness", width=res, height=res, alpha=False)
    img_rgh.colorspace_settings.name = "Non-Color"
    img_met = bpy.data.images.new(f"{atlas_name}_Metallic", width=res, height=res, alpha=False)
    img_met.colorspace_settings.name = "Non-Color"

    def set_bake_target(img):
        for mat in obj.data.materials:
            nt = mat.node_tree
            node = nt.nodes.get("__BAKE_TARGET__")
            if node is None:
                node = nt.nodes.new("ShaderNodeTexImage")
                node.name = "__BAKE_TARGET__"
            node.image = img
            for n in nt.nodes:
                n.select = False
            node.select = True
            nt.nodes.active = node

    def wire_emit(mode):
        for mat in obj.data.materials:
            nt = mat.node_tree
            out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
            em = nt.nodes.get("__BAKE_EMIT__")
            if em is None:
                em = nt.nodes.new("ShaderNodeEmission")
                em.name = "__BAKE_EMIT__"
            em.inputs["Strength"].default_value = 1.0
            for lk in list(em.inputs["Color"].links):
                nt.links.remove(lk)
            if mode == "albedo":
                src = nt.nodes["__ALBEDO_FINAL__"].outputs[2]
                nt.links.new(src, em.inputs["Color"])
            elif mode == "roughness":
                src = nt.nodes["__ROUGH_FINAL__"].outputs["Result"]
                nt.links.new(src, em.inputs["Color"])
            elif mode == "metallic":
                m_val = float(mat.get("baked_metallic", 0.2))
                em.inputs["Color"].default_value = (m_val, m_val, m_val, 1.0)
            nt.links.new(em.outputs["Emission"], out.inputs["Surface"])

    scene.cycles.samples = samples
    wire_emit("albedo")
    set_bake_target(img_alb)
    bpy.ops.object.bake(type="EMIT")
    img_alb.pack()

    scene.cycles.samples = 4
    wire_emit("roughness")
    set_bake_target(img_rgh)
    bpy.ops.object.bake(type="EMIT")
    img_rgh.pack()

    scene.cycles.samples = 1
    wire_emit("metallic")
    set_bake_target(img_met)
    bpy.ops.object.bake(type="EMIT")
    img_met.pack()

    for mat in obj.data.materials:
        nt = mat.node_tree
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        em = nt.nodes.get("__BAKE_EMIT__")
        if em is not None:
            nt.nodes.remove(em)

    final_mat = bpy.data.materials.new(name=f"{atlas_name}_BakedPBR")
    final_mat.use_nodes = True
    nt = final_mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.image = img_alb
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    t_rgh = nt.nodes.new("ShaderNodeTexImage")
    t_rgh.image = img_rgh
    nt.links.new(t_rgh.outputs["Color"], bsdf.inputs["Roughness"])

    t_met = nt.nodes.new("ShaderNodeTexImage")
    t_met.image = img_met
    nt.links.new(t_met.outputs["Color"], bsdf.inputs["Metallic"])

    obj.data.materials.clear()
    obj.data.materials.append(final_mat)
    print(f"Baked {atlas_name} ({res}x{res}, {samples} samples) cleanly via EMIT!")


def verify_glb(path):
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        magic, ver, length = struct.unpack("<III", f.read(12))
    assert magic == 0x46546C67, f"Bad GLB magic: {hex(magic)}"
    assert length == size, f"Truncated GLB: header={length} != file={size}"
    print(f"Verified GLB header OK: {path} ({size:,} bytes)")


def main():
    out_path, bake_samples, hull_res, do_bake = parse_args()
    clear_scene()
    mats = create_materials(fast=(not do_bake))

    root = bpy.data.objects.new("vanguard_t12_drop_armory", None)
    bpy.context.scene.collection.objects.link(root)

    hull = []
    emiss_cyan = []
    emiss_amber = []

    build_foundation(hull, mats)
    build_main_bunker(hull, emiss_cyan, emiss_amber, mats)
    build_left_flank_props(hull, emiss_cyan, mats)
    build_roof_props(hull, emiss_amber, mats)
    build_drop_pod_catcher(hull, mats)

    hull_mesh = join_objects(hull, "VanguardArmory_Hull")
    cyan_mesh = join_objects(emiss_cyan, "VanguardArmory_CyanGlow")
    amber_mesh = join_objects(emiss_amber, "VanguardArmory_AmberGlow")

    for ob in (hull_mesh, cyan_mesh, amber_mesh):
        ob.parent = root
    bpy.context.view_layer.update()

    if do_bake:
        bake_pbr_atlas(hull_mesh, "VanguardArmory_Hull", res=hull_res, samples=bake_samples)

    bpy.context.view_layer.update()
    for ob in bpy.data.objects:
        if ob.type == "MESH":
            pts = [ob.matrix_world @ v.co for v in ob.data.vertices]
            xs, ys, zs = [p.x for p in pts], [p.y for p in pts], [p.z for p in pts]
            print(f"  Mesh {ob.name:26s}: x=[{min(xs):.3f},{max(xs):.3f}] y=[{min(ys):.3f},{max(ys):.3f}] z=[{min(zs):.3f},{max(zs):.3f}]")

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        export_apply=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
    )
    verify_glb(out_path)


if __name__ == "__main__":
    main()
