#!/usr/bin/env python3
"""
Procedural Blender 4.2.3 builder for StarSim Xenovir T1/T2 Chitin Gestation Polyp (v6)
Matches canonical concept art: /workspace/starsim/concept/xenovir_t12_gestation_polyp.png
Target scale (Blender Z-up): X ~ 1.78, Y ~ 2.00, Z_height ~ 1.493
"""
import bpy
import bmesh
import math
import os
import sys
import struct
import random
from mathutils import Vector, Matrix, Euler, noise

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT_GLB = argv[0] if len(argv) > 0 else "/workspace/xenovir-t12-match/work/xenovir_t12_v7.glb"
TEX_DIR = argv[1] if len(argv) > 1 else "/workspace/xenovir-t12-match/work/tex_v7"
TEX_SIZE = int(argv[2]) if len(argv) > 2 else 2048
BAKE_SAMPLES = int(argv[3]) if len(argv) > 3 else 24

os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(TEX_DIR, exist_ok=True)
random.seed(42)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = BAKE_SAMPLES
scene.cycles.use_denoising = False
scene.view_settings.view_transform = 'Standard'
scene.view_settings.look = 'None'

root = bpy.data.objects.new("xenovir_t12_gestation_polyp", None)
scene.collection.objects.link(root)

def set_smooth(obj, smooth=True):
    if obj.type == 'MESH' and obj.data.polygons:
        obj.data.polygons.foreach_set('use_smooth', [smooth] * len(obj.data.polygons))
        obj.data.update()

def link_mesh(name, bm, mat=None, parent=root, subdiv=0, smooth=True):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.parent = parent
    if mat is not None:
        obj.data.materials.append(mat)
    if subdiv > 0:
        mod = obj.modifiers.new("Subsurf", 'SUBSURF')
        mod.levels = subdiv
        mod.render_levels = subdiv
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=mod.name)
    set_smooth(obj, smooth)
    return obj

def make_tube_bm(bm, pts, radii, segs=12, cap_start=True, cap_end=True, twist=0.0, oval_y=1.0, noise_amp=0.0, noise_freq=4.0, ref_vec=None):
    n = len(pts)
    if n < 2:
        return []
    rings = []
    prev_u = None
    for i, (p, r) in enumerate(zip(pts, radii)):
        p = Vector(p)
        if i == 0:
            t = (Vector(pts[1]) - p).normalized()
        elif i == n - 1:
            t = (p - Vector(pts[n - 2])).normalized()
        else:
            t = (Vector(pts[i + 1]) - Vector(pts[i - 1])).normalized()
        if t.length < 1e-6:
            t = Vector((0, 0, 1))
        if prev_u is None:
            ref = Vector(ref_vec) if ref_vec is not None else (Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0)))
            u = t.cross(ref)
            if u.length < 1e-5:
                u = t.cross(Vector((0, 1, 0)))
            u.normalize()
        else:
            u = (prev_u - t * prev_u.dot(t))
            if u.length < 1e-6:
                ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
                u = t.cross(ref).normalized()
            else:
                u.normalize()
        v = t.cross(u).normalized()
        prev_u = u
        ring = []
        ang_off = twist * (i / max(n - 1, 1))
        for j in range(segs):
            a = 2.0 * math.pi * j / segs + ang_off
            ca, sa = math.cos(a), math.sin(a)
            rr = r
            if noise_amp > 0.0:
                nv = noise.noise(p * noise_freq + Vector((ca * 0.5, sa * 0.5, 0.0)))
                rr *= (1.0 + noise_amp * nv)
            pos = p + (u * ca + v * (sa * oval_y)) * rr
            ring.append(bm.verts.new(pos))
        rings.append(ring)
    for i in range(n - 1):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(segs):
            jn = (j + 1) % segs
            try:
                bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            except ValueError:
                pass
    if cap_start and len(rings[0]) >= 3:
        c0 = bm.verts.new(Vector(pts[0]))
        for j in range(segs):
            jn = (j + 1) % segs
            try:
                bm.faces.new((rings[0][jn], rings[0][j], c0))
            except ValueError:
                pass
    if cap_end and len(rings[-1]) >= 3:
        c1 = bm.verts.new(Vector(pts[-1]))
        for j in range(segs):
            jn = (j + 1) % segs
            try:
                bm.faces.new((rings[-1][j], rings[-1][jn], c1))
            except ValueError:
                pass
    return rings

def catmull_rom(pts, samples_per_seg=8):
    pts = [Vector(p) for p in pts]
    if len(pts) < 2:
        return pts
    ext = [pts[0] + (pts[0] - pts[1])] + pts + [pts[-1] + (pts[-1] - pts[-2])]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i-1], ext[i], ext[i+1], ext[i+2]
        steps = samples_per_seg if i < len(ext) - 3 else samples_per_seg + 1
        for s in range(steps):
            t = s / samples_per_seg
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2*p0 - 5*p1 + 4*p2 - p3) * t2 + (-p0 + 3*p1 - 3*p2 + p3) * t3))
    return out

def bezier_quad(p0, p1, p2, steps=16):
    p0, p1, p2 = Vector(p0), Vector(p1), Vector(p2)
    return [((1-t)**2)*p0 + 2*(1-t)*t*p1 + (t**2)*p2 for t in [i/steps for i in range(steps+1)]]

def bezier_cubic(p0, p1, p2, p3, steps=20):
    p0, p1, p2, p3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
    return [((1-t)**3)*p0 + 3*((1-t)**2)*t*p1 + 3*(1-t)*(t**2)*p2 + (t**3)*p3 for t in [i/steps for i in range(steps+1)]]

# ==============================================================================
# PROCEDURAL SOURCE MATERIALS
# ==============================================================================
def make_chitin_mat(name="Mat_Chitin", base_col=(0.025, 0.017, 0.032), ridge_col=(0.165, 0.130, 0.195),
                    crevice_col=(0.007, 0.005, 0.011), rough_base=0.28, metal_val=0.14, bump_str=0.45):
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
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.25

    ramp_pt = nt.nodes.new("ShaderNodeValToRGB")
    ramp_pt.color_ramp.elements[0].position = 0.520
    ramp_pt.color_ramp.elements[0].color = (0, 0, 0, 1)
    ramp_pt.color_ramp.elements[1].position = 0.592
    ramp_pt.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(geom.outputs["Pointiness"], ramp_pt.inputs["Fac"])

    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 22.0
    n1.inputs["Detail"].default_value = 7.0
    n1.inputs["Roughness"].default_value = 0.62
    nt.links.new(tex_coord.outputs["Object"], n1.inputs["Vector"])

    w1 = nt.nodes.new("ShaderNodeTexWave")
    w1.wave_type = 'BANDS'
    w1.bands_direction = 'DIAGONAL'
    w1.inputs["Scale"].default_value = 15.0
    w1.inputs["Distortion"].default_value = 5.0
    w1.inputs["Detail"].default_value = 4.0
    nt.links.new(tex_coord.outputs["Object"], w1.inputs["Vector"])

    mix_var = nt.nodes.new("ShaderNodeMix")
    mix_var.data_type = 'RGBA'
    mix_var.inputs["A"].default_value = (*base_col, 1.0)
    mix_var.inputs["B"].default_value = (base_col[0]*1.85, base_col[1]*1.65, base_col[2]*1.95, 1.0)
    nt.links.new(n1.outputs["Fac"], mix_var.inputs["Factor"])

    mix_ridge = nt.nodes.new("ShaderNodeMix")
    mix_ridge.data_type = 'RGBA'
    mix_ridge.inputs["B"].default_value = (*ridge_col, 1.0)
    nt.links.new(mix_var.outputs["Result"], mix_ridge.inputs["A"])
    nt.links.new(ramp_pt.outputs["Color"], mix_ridge.inputs["Factor"])

    ramp_ao = nt.nodes.new("ShaderNodeValToRGB")
    ramp_ao.color_ramp.elements[0].position = 0.14
    ramp_ao.color_ramp.elements[0].color = (0, 0, 0, 1)
    ramp_ao.color_ramp.elements[1].position = 0.85
    ramp_ao.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(ao.outputs["AO"], ramp_ao.inputs["Fac"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.inputs["A"].default_value = (*crevice_col, 1.0)
    nt.links.new(mix_ridge.outputs["Result"], mix_ao.inputs["B"])
    nt.links.new(ramp_ao.outputs["Color"], mix_ao.inputs["Factor"])

    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    map_r = nt.nodes.new("ShaderNodeMapRange")
    map_r.inputs["From Min"].default_value = 0.0
    map_r.inputs["From Max"].default_value = 1.0
    map_r.inputs["To Min"].default_value = min(0.80, rough_base + 0.26)
    map_r.inputs["To Max"].default_value = max(0.16, rough_base - 0.06)
    nt.links.new(ramp_ao.outputs["Color"], map_r.inputs["Value"])
    nt.links.new(map_r.outputs["Result"], bsdf.inputs["Roughness"])

    bsdf.inputs["Metallic"].default_value = metal_val

    mix_b = nt.nodes.new("ShaderNodeMath")
    mix_b.operation = 'MULTIPLY_ADD'
    mix_b.inputs[1].default_value = 0.65
    nt.links.new(n1.outputs["Fac"], mix_b.inputs[0])
    nt.links.new(w1.outputs["Fac"], mix_b.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_str
    bump.inputs["Distance"].default_value = 0.012
    nt.links.new(mix_b.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

def make_flesh_mat(name="Mat_Flesh", base_col=(0.10, 0.034, 0.060), ridge_col=(0.22, 0.095, 0.145)):
    return make_chitin_mat(name, base_col=base_col, ridge_col=ridge_col,
                           crevice_col=(0.030, 0.010, 0.020), rough_base=0.32, metal_val=0.04, bump_str=0.45)

def make_tooth_mat(name="Mat_Tooth"):
    return make_chitin_mat(name, base_col=(0.50, 0.44, 0.36), ridge_col=(0.84, 0.78, 0.68),
                           crevice_col=(0.14, 0.09, 0.08), rough_base=0.20, metal_val=0.02, bump_str=0.10)

def make_rock_mat(name="Mat_Rock"):
    return make_chitin_mat(name, base_col=(0.012, 0.012, 0.016), ridge_col=(0.050, 0.048, 0.058),
                           crevice_col=(0.004, 0.004, 0.006), rough_base=0.82, metal_val=0.01, bump_str=0.80)

def make_throat_glow_mat(name="Mat_ThroatGlow"):
    """Rich dark mauve-pink outer concentric rings transitioning sharply to glowing cyan-teal deep throat core!"""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = "throat_glow"
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.14

    ramp_col = nt.nodes.new("ShaderNodeValToRGB")
    ramp_col.color_ramp.elements[0].position = 0.0
    ramp_col.color_ramp.elements[0].color = (0.12, 0.052, 0.072, 1.0)
    e_mid = ramp_col.color_ramp.elements.new(0.46)
    e_mid.color = (0.15, 0.068, 0.090, 1.0)
    ramp_col.color_ramp.elements[2].position = 0.88
    ramp_col.color_ramp.elements[2].color = (0.14, 0.78, 0.76, 1.0)
    nt.links.new(vcol.outputs["Color"], ramp_col.inputs["Fac"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.blend_type = 'MULTIPLY'
    mix_ao.inputs["Factor"].default_value = 0.80
    nt.links.new(ramp_col.outputs["Color"], mix_ao.inputs["A"])
    nt.links.new(ao.outputs["AO"], mix_ao.inputs["B"])
    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.25
    bsdf.inputs["Metallic"].default_value = 0.0

    # Deep concentrated cyan-teal glow only in inner 50% of gullet!
    ramp_em = nt.nodes.new("ShaderNodeValToRGB")
    ramp_em.color_ramp.elements[0].position = 0.30
    ramp_em.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    e1 = ramp_em.color_ramp.elements.new(0.64)
    e1.color = (0.14, 0.78, 0.78, 1.0)
    ramp_em.color_ramp.elements[2].position = 1.0
    ramp_em.color_ramp.elements[2].color = (0.44, 0.98, 0.94, 1.0)
    nt.links.new(vcol.outputs["Color"], ramp_em.inputs["Fac"])

    nt.links.new(ramp_em.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 2.65

    tc = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 30.0
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.36
    nt.links.new(n1.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

def make_mycelium_mat(name="Mat_Mycelium"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (0.04, 0.20, 0.24, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.38
    bsdf.inputs["Emission Color"].default_value = (0.07, 0.44, 0.52, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 0.58
    return mat

def make_saliva_mat(name="Mat_Saliva"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (0.30, 0.42, 0.48, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.08
    bsdf.inputs["Alpha"].default_value = 0.32
    mat.blend_method = 'BLEND'
    return mat

def make_sac_membrane_mat(name="Mat_SacMembrane", base_col=(0.12, 0.44, 0.58), em_col=(0.04, 0.18, 0.28), em_str=0.24, alpha=0.38):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.10
    bsdf.inputs["Metallic"].default_value = 0.08
    bsdf.inputs["Emission Color"].default_value = (*em_col, 1.0)
    bsdf.inputs["Emission Strength"].default_value = em_str
    bsdf.inputs["Alpha"].default_value = alpha
    mat.blend_method = 'BLEND'
    return mat

def make_embryo_glow_mat(name="Mat_EmbryoGlow", col=(0.34, 0.85, 0.90), em_str=0.84):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (*col, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.28
    bsdf.inputs["Emission Color"].default_value = (*col, 1.0)
    bsdf.inputs["Emission Strength"].default_value = em_str
    return mat

def make_cocoon_outer_mat(name="Mat_CocoonOuter"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (0.46, 0.40, 0.60, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.16
    bsdf.inputs["Metallic"].default_value = 0.04
    bsdf.inputs["Emission Color"].default_value = (0.20, 0.18, 0.34, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 0.32
    bsdf.inputs["Alpha"].default_value = 0.56
    mat.blend_method = 'BLEND'
    return mat

mat_chitin = make_chitin_mat("Mat_Chitin")
mat_chitin_dark = make_chitin_mat("Mat_ChitinDark", base_col=(0.018, 0.013, 0.025), ridge_col=(0.135, 0.105, 0.165), rough_base=0.26, metal_val=0.16)
mat_flesh = make_flesh_mat("Mat_Flesh")
mat_tooth = make_tooth_mat("Mat_Tooth")
mat_rock = make_rock_mat("Mat_Rock")
mat_throat = make_throat_glow_mat("Mat_ThroatGlow")
mat_mycelium = make_mycelium_mat("Mat_Mycelium")
mat_saliva = make_saliva_mat("Mat_Saliva")
mat_sac_outer = make_sac_membrane_mat("Mat_SacMembrane")
mat_sac_yolk = make_sac_membrane_mat("Mat_SacYolk", base_col=(0.10, 0.42, 0.54), em_col=(0.07, 0.30, 0.40), em_str=0.30, alpha=0.26)
mat_sac_back = make_sac_membrane_mat("Mat_SacBack", base_col=(0.09, 0.36, 0.48), em_col=(0.04, 0.18, 0.28), em_str=0.22, alpha=0.40)
mat_embryo = make_embryo_glow_mat("Mat_EmbryoGlow", col=(0.36, 0.86, 0.90), em_str=0.84)
mat_embryo_dim = make_embryo_glow_mat("Mat_EmbryoDim", col=(0.22, 0.62, 0.72), em_str=0.64)
mat_cocoon_outer = make_cocoon_outer_mat("Mat_CocoonOuter")
mat_cocoon_core = make_embryo_glow_mat("Mat_CocoonCore", col=(0.76, 0.86, 0.94), em_str=1.12)

# ==============================================================================
# 1. C-SHAPED SEGMENTED CHITIN SPINE ARCH (Asymmetric: wider lower-left, tight right hook!)
# ==============================================================================
ARCH_CX, ARCH_CY, ARCH_CZ = -0.15, 0.12, 0.64
ARCH_RX_L, ARCH_RX_R, ARCH_RZ = 0.70, 0.62, 0.64

def arch_point(u):
    # Sweeps from 242 deg (deep lower-left!) clockwise over top to -4 deg (tight right hook)
    deg = 242.0 - u * 246.0
    rad = math.radians(deg)
    ca, sa = math.cos(rad), math.sin(rad)
    # Asymmetric X radius: wider on left (ca < 0), tighter on right (ca > 0)
    rx = ARCH_RX_L if ca < 0 else ARCH_RX_R
    rz = ARCH_RZ * (1.0 + 0.03 * math.sin(u * math.pi))
    x = ARCH_CX + ca * rx
    z = ARCH_CZ + sa * rz
    y = ARCH_CY + 0.10 * math.cos(u * math.pi) - 0.04 * math.sin(u * math.pi)
    return Vector((x, y, z))

def arch_frame(u):
    p = arch_point(u)
    du = 0.005
    tang = (arch_point(min(1.0, u + du)) - arch_point(max(0.0, u - du))).normalized()
    out = Vector((p.x - ARCH_CX, 0.0, p.z - ARCH_CZ))
    if out.length < 1e-5: out = Vector((0, 0, 1))
    out.normalize()
    side = tang.cross(out).normalized()
    out = side.cross(tang).normalized()
    return p, tang, out, side

bm_spine_flesh = bmesh.new()
core_pts = [arch_point(i / 48.0) for i in range(49)]
core_rads = [0.124 * (1.0 - 0.52 * (i / 48.0)**1.6) * (0.90 + 0.18 * math.sin((i/48.0)*math.pi)) for i in range(49)]
make_tube_bm(bm_spine_flesh, core_pts, core_rads, segs=14, oval_y=0.84, noise_amp=0.06, noise_freq=10.0)
obj_spine_flesh = link_mesh("spine_intervertebral_flesh", bm_spine_flesh, mat_flesh, subdiv=1)

bm_spine_chitin = bmesh.new()
NUM_VERTS = 18
for idx in range(NUM_VERTS):
    u = 0.02 + (idx / (NUM_VERTS - 1)) * 0.95
    p, tang, out, side = arch_frame(u)
    arch_scale = (0.88 + 0.32 * math.sin(u * math.pi)) * (1.0 - 0.50 * max(0.0, u - 0.64) / 0.36)

    v_bm = bmesh.new()
    collar_pts, collar_rads = [], []
    for dt, rr in [(-0.050, 0.156), (-0.019, 0.126), (0.0, 0.142), (0.019, 0.126), (0.050, 0.156)]:
        collar_pts.append(p + tang * (dt * arch_scale) + out * (0.020 * arch_scale))
        collar_rads.append(rr * arch_scale)
    make_tube_bm(v_bm, collar_pts, collar_rads, segs=14, oval_y=1.24, noise_amp=0.04, noise_freq=12.0)

    for sgn in (-1.0, 1.0):
        wing_pts = [
            p + side * (sgn * 0.065 * arch_scale),
            p + side * (sgn * 0.152 * arch_scale) + out * (0.028 * arch_scale),
            p + side * (sgn * 0.192 * arch_scale) + out * (0.062 * arch_scale) - tang * (0.022 * arch_scale),
        ]
        make_tube_bm(v_bm, wing_pts, [0.074*arch_scale, 0.054*arch_scale, 0.018*arch_scale], segs=8)

    if idx == NUM_VERTS - 1:
        h_pts = bezier_quad(p, p + tang * 0.14 - out * 0.02, p + tang * 0.25 - out * 0.13, steps=8)
        make_tube_bm(v_bm, h_pts, [0.066 * ((1.0 - t)**0.9) + 0.005 for t in [k/8 for k in range(9)]], segs=10)
    else:
        crest_boost = 1.0 + 0.44 * math.exp(-((u - 0.48) / 0.15) ** 2)
        horn_len = (0.102 + 0.078 * math.sin(min(1.0, u * 1.08) * math.pi)) * arch_scale * crest_boost
        sweep = -0.30 if u < 0.24 else (0.55 if u < 0.62 else -0.25)
        b_base = p + out * (0.055 * arch_scale)
        b_mid  = b_base + out * (horn_len * 0.56) + tang * (sweep * horn_len * 0.25)
        b_tip  = b_base + out * (horn_len * 0.95) + tang * (sweep * horn_len * 0.92)
        h_pts = bezier_quad(b_base, b_mid, b_tip, steps=8)
        h_rads = [(0.068 * arch_scale) * ((1.0 - t)**0.72) + 0.006 for t in [k/8 for k in range(9)]]
        make_tube_bm(v_bm, h_pts, h_rads, segs=10, oval_y=0.40, ref_vec=side)

    tmp_mesh = bpy.data.meshes.new("tmp_v")
    v_bm.to_mesh(tmp_mesh); v_bm.free()
    bm_spine_chitin.from_mesh(tmp_mesh)
    bpy.data.meshes.remove(tmp_mesh)

obj_spine_chitin = link_mesh("chitin_spine_arch", bm_spine_chitin, mat_chitin, subdiv=1)

# ==============================================================================
# 2. INNER BRANCHING RIB-TENDON STRUTS + LOWER-LEFT BASAL SKIRT WEBBING
# ==============================================================================
bm_ribs = bmesh.new()
trunk_base = Vector((-0.06, -0.06, 0.46))
trunk_mid = Vector((-0.18, 0.02, 0.76))
for k, u in enumerate([0.22, 0.30, 0.38, 0.46, 0.55, 0.66, 0.78]):
    p_arch, tang, out, side = arch_frame(u)
    p_start = p_arch - out * 0.08
    if k <= 4:
        p_end = trunk_base + Vector(((k - 2) * 0.08, -0.06 + (k % 2) * 0.04, -0.04))
        ctrl1 = p_start.lerp(trunk_mid, 0.55) - out * 0.08
        ctrl2 = trunk_mid + Vector(((k - 2) * 0.04, -0.03, -0.05))
        pts = bezier_cubic(p_start, ctrl1, ctrl2, p_end, steps=14)
        rads = [(0.040 - 0.011 * math.sin(t * math.pi)) * (1.28 if k in (2, 3) else 1.0) for t in [i/14 for i in range(15)]]
        make_tube_bm(bm_ribs, pts, rads, segs=8, noise_amp=0.05)
    else:
        p_end = Vector((0.18 + (k - 5) * 0.16, 0.10, 0.42))
        ctrl = p_start.lerp(p_end, 0.5) - out * 0.10
        pts = bezier_quad(p_start, ctrl, p_end, steps=12)
        make_tube_bm(bm_ribs, pts, [0.026 - 0.008 * math.sin(t * math.pi) for t in [i/12 for i in range(13)]], segs=8)

web_pairs = [
    (Vector((-0.62, 0.08, 0.60)), Vector((-0.22, -0.02, 0.70)), Vector((-0.42, 0.02, 0.76))),
    (Vector((-0.48, 0.02, 0.36)), Vector((-0.14, -0.10, 0.46)), Vector((-0.32, -0.04, 0.52))),
    (Vector((-0.18, 0.02, 0.76)), Vector((0.18, 0.02, 0.90)), Vector((0.00, 0.04, 0.96))),
    (Vector((0.04, 0.02, 0.94)), Vector((0.40, -0.02, 0.86)), Vector((0.22, 0.02, 0.98))),
    # Left sac clutching tendon fingers
    (Vector((-0.76, 0.06, 0.42)), Vector((-0.22, -0.18, 0.36)), Vector((-0.50, -0.12, 0.30))),
    (Vector((-0.72, 0.04, 0.56)), Vector((-0.24, -0.16, 0.44)), Vector((-0.48, -0.15, 0.40))),
    (Vector((-0.64, -0.06, 0.44)), Vector((-0.32, -0.22, 0.52)), Vector((-0.48, -0.20, 0.46))),
    (Vector((-0.22, -0.16, 0.44)), Vector((-0.34, -0.18, 0.66)), Vector((-0.26, -0.19, 0.56))),
    # Right sac clutching tendon fingers
    (Vector((0.24, -0.16, 0.42)), Vector((0.36, -0.18, 0.64)), Vector((0.28, -0.19, 0.54))),
    (Vector((0.64, -0.04, 0.46)), Vector((0.34, -0.18, 0.40)), Vector((0.50, -0.16, 0.38))),
    # Dense lower-left fleshy webbing draping from C-arch base down onto basalt rocks!
    (Vector((-0.86, 0.06, 0.42)), Vector((-1.08, -0.06, 0.08)), Vector((-0.98, 0.00, 0.25))),
    (Vector((-0.82, 0.02, 0.36)), Vector((-0.98, -0.22, 0.08)), Vector((-0.90, -0.10, 0.22))),
    (Vector((-0.76, -0.06, 0.30)), Vector((-0.84, -0.34, 0.08)), Vector((-0.80, -0.20, 0.20))),
    (Vector((-0.64, -0.10, 0.26)), Vector((-0.68, -0.40, 0.08)), Vector((-0.66, -0.25, 0.18))),
    (Vector((-0.52, -0.14, 0.24)), Vector((-0.50, -0.46, 0.07)), Vector((-0.51, -0.30, 0.17))),
    # Right-side webbing anchoring right cradle down to rocks
    (Vector((0.66, -0.08, 0.26)), Vector((0.76, -0.24, 0.07)), Vector((0.72, -0.16, 0.17))),
]
for p0, p2, pm in web_pairs:
    pts = bezier_quad(p0, pm, p2, steps=10)
    make_tube_bm(bm_ribs, pts, [0.020 * (1.0 - 0.40 * math.sin(t * math.pi)) for t in [i/10 for i in range(11)]], segs=6)
obj_ribs = link_mesh("inner_rib_tendons", bm_ribs, mat_chitin_dark, subdiv=1)

# ==============================================================================
# 3. TIERED TRILOBITE CARAPACE HOOD & GAPING FANGED MAW
# ==============================================================================
bm_body = bmesh.new()
bmesh.ops.create_icosphere(bm_body, subdivisions=3, radius=1.0)
for v in bm_body.verts:
    x = v.co.x * 0.50 + 0.00
    y = v.co.y * 0.34 + 0.10
    z = v.co.z * 0.24 + 0.26
    if z < 0.05: z = 0.05 + (z - 0.05) * 0.25
    v.co = Vector((x, y, z)) + v.normal * (0.018 * noise.noise(Vector((x*5.0, y*5.0, z*5.0))))
obj_body = link_mesh("central_body_core", bm_body, mat_flesh, subdiv=0)

bm_hood = bmesh.new()
for ti, (yf, zt, wx, dy, ah) in enumerate([
    (0.08,  0.60, 0.38, 0.20, 0.17),
    (-0.07, 0.55, 0.44, 0.20, 0.18),
    (-0.22, 0.49, 0.45, 0.20, 0.18),
    (-0.37, 0.44, 0.36, 0.17, 0.15),
]):
    segs_u, segs_v = 18, 5
    grid = []
    for iv in range(segs_v):
        fv = iv / (segs_v - 1)
        row = []
        for iu in range(segs_u):
            fu = (iu / (segs_u - 1)) * 2.0 - 1.0
            ang = fu * (math.pi * 0.54)
            scallop = 0.026 * math.cos(fu * math.pi * 4.0) * (1.0 - 0.30 * abs(fu))
            px = math.sin(ang) * wx * (1.0 - 0.08 * fv) + 0.12
            pz = zt - (1.0 - math.cos(ang)) * ah + scallop - fv * 0.032
            py = yf - fv * dy + 0.055 * (fu * fu)
            row.append(bm_hood.verts.new(Vector((px, py, pz))))
        grid.append(row)
    for iv in range(segs_v - 1):
        for iu in range(segs_u - 1):
            bm_hood.faces.new((grid[iv][iu], grid[iv][iu+1], grid[iv+1][iu+1], grid[iv+1][iu]))
    crest_p = Vector((0.12, yf - dy*0.35, zt + 0.015))
    make_tube_bm(bm_hood, [crest_p, crest_p + Vector((0.0, 0.03, 0.078 - ti*0.010))], [0.030, 0.007], segs=6)

obj_hood = link_mesh("central_carapace_hood", bm_hood, mat_chitin, subdiv=0)
mod_sol = obj_hood.modifiers.new("Solidify", 'SOLIDIFY')
mod_sol.thickness = 0.042
mod_sol.offset = -1.0
bpy.context.view_layer.objects.active = obj_hood
bpy.ops.object.modifier_apply(modifier=mod_sol.name)
mod_sub = obj_hood.modifiers.new("Subsurf", 'SUBSURF')
mod_sub.levels = 1; mod_sub.render_levels = 1
bpy.ops.object.modifier_apply(modifier=mod_sub.name)
set_smooth(obj_hood)

# GAPING FANGED MAW positioned slightly forward & right to nail bottom-right silhouette!
MAW_POS = Vector((0.22, -0.56, 0.22))
MAW_DIR = Vector((0.36, -0.92, -0.08)).normalized()
MAW_RIGHT = MAW_DIR.cross(Vector((0, 0, 1))).normalized()
MAW_UP = MAW_RIGHT.cross(MAW_DIR).normalized()

bm_maw = bmesh.new()
THROAT_RINGS, THROAT_SEGS = 18, 26
throat_verts = []
for ri in range(THROAT_RINGS):
    t = ri / (THROAT_RINGS - 1)
    depth = t * 0.50
    rib_wave = 0.022 * math.sin(t * math.pi * 13.0) * (1.0 - 0.16 * t)
    rx = 0.182 * (1.0 - 0.56 * t) + rib_wave
    rz = 0.198 * (1.0 - 0.52 * t) + rib_wave
    if ri == 0:
        rx *= 1.10; rz *= 1.08
    ring = []
    for sj in range(THROAT_SEGS):
        a = 2.0 * math.pi * sj / THROAT_SEGS
        ca, sa = math.cos(a), math.sin(a)
        arch_mod = 1.0 + 0.12 * sa
        jaw_flare = 0.065 * max(0.0, -sa) * (1.0 - t)
        p = MAW_POS - MAW_DIR * (depth - jaw_flare) + MAW_RIGHT * (ca * rx) + MAW_UP * (sa * rz * arch_mod)
        if p.z < 0.030: p.z = 0.030
        ring.append(bm_maw.verts.new(p))
    throat_verts.append(ring)

for ri in range(THROAT_RINGS - 1):
    r0, r1 = throat_verts[ri], throat_verts[ri + 1]
    axis_pt = MAW_POS - MAW_DIR * ((ri + 0.5) / (THROAT_RINGS - 1) * 0.50)
    for sj in range(THROAT_SEGS):
        sjn = (sj + 1) % THROAT_SEGS
        f = bm_maw.faces.new((r0[sj], r0[sjn], r1[sjn], r1[sj]))
        f.normal_update()
        if f.normal.dot(axis_pt - f.calc_center_median()) < 0:
            f.normal_flip()

back_center = bm_maw.verts.new(MAW_POS - MAW_DIR * 0.52)
for sj in range(THROAT_SEGS):
    sjn = (sj + 1) % THROAT_SEGS
    f = bm_maw.faces.new((throat_verts[-1][sj], throat_verts[-1][sjn], back_center))
    f.normal_update()
    if f.normal.dot(MAW_DIR) < 0:
        f.normal_flip()

lip_outer = []
for sj in range(THROAT_SEGS):
    a = 2.0 * math.pi * sj / THROAT_SEGS
    p = MAW_POS - MAW_DIR * 0.18 + MAW_RIGHT * (math.cos(a) * 0.23) + MAW_UP * (math.sin(a) * 0.22)
    if p.z < 0.025: p.z = 0.025
    lip_outer.append(bm_maw.verts.new(p))
for sj in range(THROAT_SEGS):
    sjn = (sj + 1) % THROAT_SEGS
    f = bm_maw.faces.new((throat_verts[0][sj], lip_outer[sj], lip_outer[sjn], throat_verts[0][sjn]))
    f.normal_update()
    if f.normal.dot(f.calc_center_median() - MAW_POS) < 0:
        f.normal_flip()

color_layer = bm_maw.loops.layers.color.new("throat_glow")
v_glow_map = {back_center: 1.0}
for ri, ring in enumerate(throat_verts):
    val = (ri / (THROAT_RINGS - 1)) ** 1.15
    for v in ring: v_glow_map[v] = val
for v in lip_outer: v_glow_map[v] = 0.0
for f in bm_maw.faces:
    for loop in f.loops:
        g = v_glow_map.get(loop.vert, 0.0)
        loop[color_layer] = (g, g, g, 1.0)
obj_maw = link_mesh("maw_ribbed_throat", bm_maw, mat_throat, subdiv=1)

bm_jaw_rim = bmesh.new()
rim_pts = [MAW_POS - MAW_DIR * 0.02 + MAW_RIGHT * (math.cos(math.radians(-10 + i * 16.6)) * 0.205) + MAW_UP * (math.sin(math.radians(-10 + i * 16.6)) * 0.215) for i in range(13)]
make_tube_bm(bm_jaw_rim, rim_pts, [0.040 + 0.012 * math.sin(i/12*math.pi) for i in range(13)], segs=8, noise_amp=0.06)
obj_jaw_rim = link_mesh("maw_chitin_brow", bm_jaw_rim, mat_chitin_dark, subdiv=1)

bm_teeth = bmesh.new()
for i in range(9):
    a = math.radians(16 + i * 18.5)
    ca, sa = math.cos(a), math.sin(a)
    base = MAW_POS - MAW_DIR * 0.008 + MAW_RIGHT * (ca * 0.180) + MAW_UP * (sa * 0.200)
    flen = 0.064 + 0.026 * abs(ca)
    tip = base + MAW_DIR * (flen * 0.42) - MAW_UP * (flen * 0.86) - MAW_RIGHT * (ca * flen * 0.24)
    make_tube_bm(bm_teeth, [base, base.lerp(tip, 0.5) + MAW_DIR * 0.012, tip], [0.016, 0.010, 0.002], segs=6)
for i in range(7):
    a = math.radians(208 + i * 20.5)
    ca, sa = math.cos(a), math.sin(a)
    base = MAW_POS + MAW_DIR * 0.040 + MAW_RIGHT * (ca * 0.172) + MAW_UP * (sa * 0.165)
    if base.z < 0.048: base.z = 0.048
    flen = 0.050 + 0.018 * abs(ca)
    tip = base + MAW_DIR * (flen * 0.36) + MAW_UP * (flen * 0.88) - MAW_RIGHT * (ca * flen * 0.20)
    make_tube_bm(bm_teeth, [base, base.lerp(tip, 0.5) + MAW_DIR * 0.010, tip], [0.014, 0.009, 0.002], segs=6)
obj_teeth = link_mesh("maw_fangs", bm_teeth, mat_tooth, subdiv=0)

bm_tusks = bmesh.new()
for sgn in (-1.0, 1.0):
    b = MAW_POS + MAW_DIR * 0.04 + MAW_RIGHT * (sgn * 0.115) - MAW_UP * 0.145
    b.z = max(b.z, 0.052)
    m = b + MAW_DIR * 0.10 + MAW_RIGHT * (sgn * 0.03) - MAW_UP * 0.025
    t = b + MAW_DIR * 0.20 + MAW_RIGHT * (sgn * 0.06) - MAW_UP * 0.04
    t.z = max(t.z, 0.02)
    make_tube_bm(bm_tusks, [b, m, t], [0.035, 0.020, 0.004], segs=8)
obj_tusks = link_mesh("maw_chin_tusks", bm_tusks, mat_chitin_dark, subdiv=1)

bm_saliva = bmesh.new()
for s_ang in [26, 154]:
    a = math.radians(s_ang)
    p_top = MAW_POS + MAW_DIR * 0.01 + MAW_RIGHT * (math.cos(a) * 0.15) + MAW_UP * (math.sin(a) * 0.14)
    p_bot = Vector((p_top.x + 0.01, p_top.y - 0.01, 0.042))
    make_tube_bm(bm_saliva, [p_top, p_top.lerp(p_bot, 0.5), p_bot], [0.0030, 0.0015, 0.0026], segs=5)
obj_saliva = link_mesh("maw_saliva_strands", bm_saliva, mat_saliva, subdiv=0)

# ==============================================================================
# 4. MULTI-HORNED RIGHT-SIDE CHITIN CRADLE
# ==============================================================================
bm_cradle = bmesh.new()
cradle_pts = bezier_cubic(Vector((0.22, -0.05, 0.24)), Vector((0.50, -0.06, 0.20)), Vector((0.78, -0.02, 0.36)), Vector((0.91, 0.04, 0.72)), steps=18)
make_tube_bm(bm_cradle, cradle_pts, [0.168 * (1.0 - 0.90 * (i/18)**1.1) + 0.008 for i in range(19)], segs=12, oval_y=0.62, noise_amp=0.07, noise_freq=9.0, ref_vec=(0,1,0))
make_tube_bm(bm_cradle, bezier_quad(Vector((0.46, 0.06, 0.26)), Vector((0.66, 0.10, 0.46)), Vector((0.75, 0.13, 0.69)), steps=10), [0.090 * (1.0 - (i/10)**1.05) + 0.005 for i in range(11)], segs=8, oval_y=0.44, ref_vec=(0,1,0))
make_tube_bm(bm_cradle, bezier_quad(Vector((0.52, -0.11, 0.22)), Vector((0.72, -0.13, 0.34)), Vector((0.82, -0.09, 0.54)), steps=8), [0.066 * (1.0 - i/8) + 0.004 for i in range(9)], segs=8, oval_y=0.46, ref_vec=(0,1,0))
for px, py, pz in [(0.30, -0.18, 0.46), (0.46, -0.16, 0.48), (0.60, -0.08, 0.50), (0.46, 0.16, 0.50)]:
    base_p = Vector((px * 0.80, py * 0.70, 0.22))
    top_p = Vector((px, py, pz))
    make_tube_bm(bm_cradle, [base_p, base_p.lerp(top_p, 0.5) + Vector((0.04, -0.04 if py < 0 else 0.04, 0.0)), top_p], [0.026, 0.017, 0.007], segs=6)
obj_cradle = link_mesh("right_chitin_cradle", bm_cradle, mat_chitin, subdiv=1)

# ==============================================================================
# 5. THREE TRANSLUCENT CYAN GESTATION SACS
# ==============================================================================
def build_gestation_sac(name, center, scale_xyz, rot_euler, outer_mat, yolk_mat, embryo_mat):
    xf = Matrix.Translation(Vector(center)) @ Euler(rot_euler).to_matrix().to_4x4()
    bm_out = bmesh.new()
    bmesh.ops.create_icosphere(bm_out, subdivisions=3, radius=1.0)
    for v in bm_out.verts:
        nv = noise.noise(v.co * 2.2 + Vector(center)) * 0.045
        v.co = Vector((v.co.x * scale_xyz[0] * (1.0 + nv), v.co.y * scale_xyz[1] * (1.0 + nv), v.co.z * scale_xyz[2] * (1.0 + nv)))
    bmesh.ops.transform(bm_out, matrix=xf, verts=bm_out.verts)
    link_mesh(f"{name}_membrane", bm_out, outer_mat, subdiv=1)

    bm_yolk = bmesh.new()
    bmesh.ops.create_icosphere(bm_yolk, subdivisions=2, radius=1.0)
    for v in bm_yolk.verts:
        v.co = Vector((v.co.x * scale_xyz[0] * 0.68, v.co.y * scale_xyz[1] * 0.68, v.co.z * scale_xyz[2] * 0.68))
    bmesh.ops.transform(bm_yolk, matrix=xf, verts=bm_yolk.verts)
    link_mesh(f"{name}_yolk", bm_yolk, yolk_mat, subdiv=0)

    bm_emb = bmesh.new()
    emb_pts, emb_rads = [], []
    r_avg = (scale_xyz[0] + scale_xyz[2]) * 0.21
    for i in range(18):
        t = i / 17.0
        ang = t * math.pi * 1.50 - 0.4
        emb_pts.append(Vector((math.cos(ang)*r_avg*(1.0-0.20*t), math.sin(t*math.pi*2.0)*r_avg*0.15, math.sin(ang)*r_avg*(1.0-0.16*t))))
        seg_bump = 1.0 + 0.12 * math.sin(t * math.pi * 10.0)
        rad = r_avg * (0.42 + 0.14 * math.sin(t / 0.25 * math.pi)) if t < 0.25 else r_avg * (0.36 * (1.0 - (t - 0.25) / 0.85) + 0.06) * seg_bump
        emb_rads.append(rad)
    make_tube_bm(bm_emb, emb_pts, emb_rads, segs=10)
    bmesh.ops.transform(bm_emb, matrix=xf, verts=bm_emb.verts)
    link_mesh(f"{name}_embryo", bm_emb, embryo_mat, subdiv=1)

build_gestation_sac("gestation_sac_left",  (-0.46, -0.02, 0.54), (0.205, 0.175, 0.175), (0.1, 0.2, -0.2), mat_sac_outer, mat_sac_yolk, mat_embryo)
build_gestation_sac("gestation_sac_back",  (-0.14,  0.26, 0.72), (0.165, 0.155, 0.150), (0.0, -0.1, 0.3), mat_sac_back,  mat_sac_yolk, mat_embryo_dim)
build_gestation_sac("gestation_sac_right", ( 0.42, -0.02, 0.54), (0.195, 0.175, 0.168), (-0.1, -0.2, 0.2), mat_sac_outer, mat_sac_yolk, mat_embryo)

# ==============================================================================
# 6. TWO HANGING COCOON PODS
# ==============================================================================
def build_hanging_pod(name, arch_u, drop_len, pod_scale, y_shift=-0.06):
    p_top, tang, out, side = arch_frame(arch_u)
    p_anchor = p_top - out * 0.07
    p_pod = Vector((p_anchor.x, p_anchor.y + y_shift, p_anchor.z - drop_len))

    bm_stalk = bmesh.new()
    stalk_pts = bezier_quad(p_anchor, p_anchor.lerp(p_pod, 0.5) + Vector((0.015, -0.01, 0.0)), p_pod + Vector((0, 0, pod_scale*0.85)), steps=8)
    make_tube_bm(bm_stalk, stalk_pts, [0.015, 0.011, 0.008, 0.007, 0.007, 0.009, 0.013, 0.018, 0.024], segs=6)
    for vi in range(4):
        va = vi * (math.pi * 0.5) + 0.3
        v_pts = []
        for k in range(7):
            zn = 0.9 - (k / 6.0) * 1.65
            taper = 1.0 - 0.38 * max(0.0, zn)
            rr = pod_scale * 0.72 * taper * math.sqrt(max(0.05, 1.0 - (zn/1.05)**2))
            v_pts.append(p_pod + Vector((math.cos(va)*rr, math.sin(va)*rr, zn*pod_scale)))
        make_tube_bm(bm_stalk, v_pts, [0.0065 * (1.0 - 0.5*k/6) for k in range(7)], segs=4)
    make_tube_bm(bm_stalk, [p_pod - Vector((0, 0, pod_scale*0.90)), p_pod - Vector((0, 0, pod_scale*1.50))], [0.009, 0.002], segs=5)
    link_mesh(f"{name}_stalk", bm_stalk, mat_flesh, subdiv=0)

    bm_pod = bmesh.new()
    bmesh.ops.create_icosphere(bm_pod, subdivisions=2, radius=1.0)
    for v in bm_pod.verts:
        taper = 1.0 - 0.38 * max(0.0, v.co.z)
        v.co = Vector((v.co.x * pod_scale * 0.70 * taper, v.co.y * pod_scale * 0.70 * taper, v.co.z * pod_scale * 1.08)) + p_pod
    link_mesh(f"{name}_membrane", bm_pod, mat_cocoon_outer, subdiv=1)

    bm_eggs = bmesh.new()
    for ex, ey, ez, er in [
        (0.0, 0.0, -0.15 * pod_scale, 0.36 * pod_scale),
        (0.18 * pod_scale, -0.10 * pod_scale, 0.14 * pod_scale, 0.23 * pod_scale),
        (-0.16 * pod_scale, 0.08 * pod_scale, 0.18 * pod_scale, 0.21 * pod_scale),
    ]:
        ret = bmesh.ops.create_icosphere(bm_eggs, subdivisions=2, radius=er)
        bmesh.ops.translate(bm_eggs, verts=ret["verts"], vec=p_pod + Vector((ex, ey, ez)))
    link_mesh(f"{name}_eggs", bm_eggs, mat_cocoon_core, subdiv=0)

build_hanging_pod("hanging_pod_left",  0.57, 0.36, 0.108, y_shift=-0.07)
build_hanging_pod("hanging_pod_right", 0.72, 0.28, 0.096, y_shift=-0.06)

# ==============================================================================
# 7. FORELEG ROOTS, LAYERED DARK ANGULAR BASALT ROCKS & DELICATE MYCELIUM
# ==============================================================================
bm_legs = bmesh.new()
for lpts in [
    [Vector((-0.20, -0.26, 0.25)), Vector((-0.30, -0.44, 0.22)), Vector((-0.36, -0.56, 0.10)), Vector((-0.40, -0.64, 0.02))],
    [Vector((0.40, -0.20, 0.23)), Vector((0.50, -0.32, 0.20)), Vector((0.56, -0.44, 0.09)), Vector((0.60, -0.50, 0.02))],
    [Vector((-0.74, 0.08, 0.28)), Vector((-0.94, 0.08, 0.16)), Vector((-1.14, 0.06, 0.025))],
    [Vector((0.52, 0.16, 0.22)), Vector((0.64, 0.20, 0.13)), Vector((0.72, 0.22, 0.02))],
]:
    s_pts = catmull_rom(lpts, samples_per_seg=6)
    n_s = len(s_pts)
    rads = [0.072 * (1.0 - 0.62 * (i / max(n_s-1, 1))) + 0.013 * math.sin((i / max(n_s-1, 1)) * math.pi * 4.0) for i in range(n_s)]
    make_tube_bm(bm_legs, s_pts, rads, segs=10, noise_amp=0.06)
    foot = s_pts[-1]
    dir_f = (s_pts[-1] - s_pts[-2]).normalized()
    side_f = dir_f.cross(Vector((0, 0, 1))).normalized()
    for ang_deg in (-36, 0, 36):
        a = math.radians(ang_deg)
        td = (dir_f * math.cos(a) + side_f * math.sin(a)).normalized()
        make_tube_bm(bm_legs, [foot + Vector((0, 0, 0.028)), foot + td * 0.07 + Vector((0, 0, 0.014)), foot + td * 0.13], [0.022, 0.012, 0.003], segs=6)
obj_legs = link_mesh("chitin_forelegs", bm_legs, mat_chitin_dark, subdiv=1)

# RICH LAYERED DARK BASALT ROCKS (filling lower-left shelf, tucked cleanly on right!)
bm_rocks = bmesh.new()
for pos, sc, seed in [
    # Expanded lower-left cluster under C-arch base
    ((-0.64, -0.34, 0.12), (0.21, 0.18, 0.13), 11),
    ((-0.86, -0.16, 0.11), (0.23, 0.19, 0.12), 22),
    ((-1.10, -0.04, 0.08), (0.22, 0.17, 0.09), 27),
    ((-0.94, -0.30, 0.07), (0.18, 0.15, 0.08), 29),
    ((-0.40, -0.58, 0.07), (0.16, 0.14, 0.08), 33),
    # Tucked right-side cluster under horned cradle
    (( 0.64, -0.20, 0.09), (0.16, 0.14, 0.10), 44),
    (( 0.74, -0.06, 0.07), (0.13, 0.12, 0.08), 49),
    (( 0.52, -0.44, 0.06), (0.13, 0.11, 0.07), 55),
    # Rear grounding rocks
    ((-0.48,  0.34, 0.07), (0.15, 0.13, 0.08), 66),
    (( 0.38,  0.34, 0.07), (0.14, 0.12, 0.08), 77),
]:
    ret = bmesh.ops.create_icosphere(bm_rocks, subdivisions=2, radius=1.0)
    for v in ret["verts"]:
        nv = noise.noise(v.co * 1.8 + Vector((seed, seed*0.7, 0.0)))
        fac = 0.85 + 0.42 * abs(nv)
        vx = v.co.x * sc[0] * fac + pos[0]
        vy = v.co.y * sc[1] * fac + pos[1]
        vz = max(0.0, v.co.z * sc[2] * fac + pos[2])
        if vz > pos[2] + sc[2] * 0.70:
            vz = pos[2] + sc[2] * 0.70 + (vz - (pos[2] + sc[2] * 0.70)) * 0.22
        v.co = Vector((vx, vy, vz))
obj_rocks = link_mesh("base_basalt_rocks", bm_rocks, mat_rock, subdiv=0, smooth=False)

bm_myc = bmesh.new()
for i, deg in enumerate([-165, -148, -132, -116, -98, -76, -54, -30, 6, 42, 88, 134, 165]):
    a = math.radians(deg)
    r_start = 0.46 + 0.06 * (i % 3)
    r_end = (0.68 if -40 <= deg <= 45 else 0.76) + 0.08 * ((i * 7) % 3)
    p0 = Vector((math.cos(a) * r_start, math.sin(a) * r_start, 0.08))
    p1 = Vector((math.cos(a + 0.12) * (r_start + r_end)*0.48, math.sin(a + 0.12) * (r_start + r_end)*0.48, 0.020))
    p2 = Vector((math.cos(a - 0.10) * r_end, math.sin(a - 0.10) * r_end, 0.005))
    pts = bezier_quad(p0, p1, p2, steps=8)
    make_tube_bm(bm_myc, pts, [0.0055 * (1.0 - 0.74 * k/8) for k in range(9)], segs=5)
    p_fork = pts[4]
    a2 = a + (0.30 if i % 2 == 0 else -0.30)
    p_fend = Vector((math.cos(a2) * (r_end * 1.04), math.sin(a2) * (r_end * 1.04), 0.004))
    make_tube_bm(bm_myc, [p_fork, p_fork.lerp(p_fend, 0.5) + Vector((0,0,0.004)), p_fend], [0.0038, 0.0022, 0.0012], segs=4)
obj_myc = link_mesh("bioluminescent_mycelium", bm_myc, mat_mycelium, subdiv=0)

# Two subtle floating bioluminescent jellyfish spores aligned right on concept sky spots!
bm_spores = bmesh.new()
for sp_pos, sp_r in [(Vector((0.24, -0.04, 1.46)), 0.030), (Vector((0.45, -0.06, 1.25)), 0.018)]:
    ret = bmesh.ops.create_icosphere(bm_spores, subdivisions=2, radius=sp_r)
    for v in ret["verts"]:
        v.co = Vector((v.co.x, v.co.y, v.co.z * 0.72)) + sp_pos
    for ti in range(3):
        ta = ti * 2.1
        t0 = sp_pos + Vector((math.cos(ta)*sp_r*0.4, math.sin(ta)*sp_r*0.4, -sp_r*0.4))
        t1 = t0 + Vector((math.cos(ta)*0.012, math.sin(ta)*0.012, -sp_r*1.8))
        make_tube_bm(bm_spores, [t0, t0.lerp(t1, 0.5) + Vector((0.006, 0, 0)), t1], [sp_r*0.10, sp_r*0.06, 0.001], segs=4)
obj_spores = link_mesh("floating_spores", bm_spores, mat_embryo_dim, subdiv=0)

# NORMALIZE EXACT SCALE TO Z_height = 1.4932
bpy.context.view_layer.update()
all_meshes = [o for o in scene.objects if o.type == 'MESH']
mins = Vector((1e9, 1e9, 1e9))
maxs = Vector((-1e9, -1e9, -1e9))
for o in all_meshes:
    for bb in o.bound_box:
        w = o.matrix_world @ Vector(bb)
        mins.x = min(mins.x, w.x); mins.y = min(mins.y, w.y); mins.z = min(mins.z, w.z)
        maxs.x = max(maxs.x, w.x); maxs.y = max(maxs.y, w.y); maxs.z = max(maxs.z, w.z)

scale_fac = 1.4932 / max(maxs.z - mins.z, 1e-5)
cx, cy = (mins.x + maxs.x) * 0.5, (mins.y + maxs.y) * 0.5
for o in all_meshes:
    for v in o.data.vertices:
        v.co = Vector(((v.co.x - cx) * scale_fac, (v.co.y - cy) * scale_fac, (v.co.z - mins.z) * scale_fac))
    o.data.update()

# SHARED PBR ATLAS BAKING
opaque_objs = [
    obj_spine_flesh, obj_spine_chitin, obj_ribs, obj_body, obj_hood,
    obj_maw, obj_jaw_rim, obj_teeth, obj_tusks, obj_cradle, obj_legs, obj_rocks, obj_myc
]
for o in scene.objects:
    if o.type == 'MESH' and o.name.endswith("_stalk"):
        opaque_objs.append(o)

bpy.ops.object.select_all(action='DESELECT')
for o in opaque_objs: o.select_set(True)
bpy.context.view_layer.objects.active = opaque_objs[0]
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.012, area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
bpy.ops.object.mode_set(mode='OBJECT')

def bake_channel(channel_name, out_path, colorspace='sRGB'):
    img = bpy.data.images.new(f"bake_{channel_name}", width=TEX_SIZE, height=TEX_SIZE, alpha=False)
    img.colorspace_settings.name = colorspace
    img.filepath_raw = out_path
    img.file_format = 'PNG'
    orig_links, temp_nodes = [], []
    used_mats = {slot.material for o in opaque_objs for slot in o.material_slots if slot.material}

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
        if channel_name == 'NORMAL': continue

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
            else:
                v = inp.default_value; em.inputs["Color"].default_value = (v, v, v, 1.0)
        elif channel_name == 'METAL':
            inp = bsdf.inputs["Metallic"]
            if inp.is_linked: nt.links.new(inp.links[0].from_socket, em.inputs["Color"])
            else:
                v = inp.default_value; em.inputs["Color"].default_value = (v, v, v, 1.0)
        elif channel_name == 'EMISSIVE':
            inp_c, inp_s = bsdf.inputs["Emission Color"], bsdf.inputs["Emission Strength"]
            if inp_s.default_value > 0.001:
                if inp_c.is_linked: nt.links.new(inp_c.links[0].from_socket, em.inputs["Color"])
                else: em.inputs["Color"].default_value = inp_c.default_value
                em.inputs["Strength"].default_value = min(inp_s.default_value, 1.0)
            else:
                em.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
        nt.links.new(em.outputs["Emission"], out_node.inputs["Surface"])

    bpy.ops.object.select_all(action='DESELECT')
    for o in opaque_objs: o.select_set(True)
    bpy.context.view_layer.objects.active = opaque_objs[0]
    scene.render.bake.margin = 4
    scene.render.bake.use_clear = True
    if channel_name == 'NORMAL': bpy.ops.object.bake(type='NORMAL', normal_space='TANGENT')
    else: bpy.ops.object.bake(type='EMIT')
    img.save()

    for nt, n in temp_nodes: nt.nodes.remove(n)
    for nt, from_s, to_s in orig_links: nt.links.new(from_s, to_s)
    bpy.data.images.remove(img)

for ch, fn, cs in [('ALBEDO','albedo.png','sRGB'),('ROUGH','rough.png','Non-Color'),('METAL','metal.png','Non-Color'),('EMISSIVE','emissive.png','sRGB'),('NORMAL','normal.png','Non-Color')]:
    print(f"Baking {ch}...")
    bake_channel(ch, os.path.join(TEX_DIR, fn), cs)

from PIL import Image
import numpy as np
r_im = np.array(Image.open(os.path.join(TEX_DIR, "rough.png")).convert("L"))
m_im = np.array(Image.open(os.path.join(TEX_DIR, "metal.png")).convert("L"))
Image.fromarray(np.stack([np.full_like(r_im, 255), r_im, m_im], axis=-1), mode="RGB").save(os.path.join(TEX_DIR, "orm.png"))

baked_mat = bpy.data.materials.new("Xenovir_Polyp_PBR")
baked_mat.use_nodes = True
nt = baked_mat.node_tree
nt.nodes.clear()
out = nt.nodes.new("ShaderNodeOutputMaterial")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

def add_tex(path, colorspace):
    n = nt.nodes.new("ShaderNodeTexImage")
    im = bpy.data.images.load(path)
    im.colorspace_settings.name = colorspace
    im.pack()
    n.image = im
    return n

t_alb = add_tex(os.path.join(TEX_DIR, "albedo.png"), 'sRGB')
t_orm = add_tex(os.path.join(TEX_DIR, "orm.png"), 'Non-Color')
t_em  = add_tex(os.path.join(TEX_DIR, "emissive.png"), 'sRGB')
t_nrm = add_tex(os.path.join(TEX_DIR, "normal.png"), 'Non-Color')

nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])
sep = nt.nodes.new("ShaderNodeSeparateColor")
nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
bsdf.inputs["Emission Strength"].default_value = 2.35
nrm_map = nt.nodes.new("ShaderNodeNormalMap")
nrm_map.inputs["Strength"].default_value = 1.0
nt.links.new(t_nrm.outputs["Color"], nrm_map.inputs["Color"])
nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

for o in opaque_objs:
    o.data.materials.clear()
    o.data.materials.append(baked_mat)

bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format='GLB', export_texcoords=True, export_normals=True, export_materials='EXPORT', export_image_format='AUTO', export_yup=True)

fsize = os.path.getsize(OUT_GLB)
with open(OUT_GLB, "rb") as f:
    magic, ver, hdr_len = struct.unpack("<III", f.read(12))
assert magic == 0x46546C67 and hdr_len == fsize, f"GLB header mismatch: {hdr_len} vs {fsize}"
print(f"EXPORTED OK: {OUT_GLB} ({fsize:,} bytes, header verified)")
