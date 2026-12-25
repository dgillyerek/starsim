#!/usr/bin/env python3
"""
Procedural Blender 4.2.3 builder for StarSim Xenovir T3 Chrysalis Pit (v9 — Final 2K PBR)
Matches canonical concept art: /workspace/starsim/concept/xenovir_t3_chrysalis_pit.png
Target scale (Blender Z-up): height Z = 0.7320, X ~ 1.91, Y ~ 1.75, centered X/Y around 0, grounded at Z = 0.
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
OUT_GLB = argv[0] if len(argv) > 0 else "/workspace/xenovir-t3-match/work/xenovir_t3_v9.glb"
TEX_DIR = argv[1] if len(argv) > 1 else "/workspace/xenovir-t3-match/work/tex_v9"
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

root = bpy.data.objects.new("xenovir_t3_chrysalis_pit", None)
scene.collection.objects.link(root)

# ==============================================================================
# GEOMETRY HELPERS
# ==============================================================================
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

def bezier_quad(p0, p1, p2, steps=14):
    p0, p1, p2 = Vector(p0), Vector(p1), Vector(p2)
    return [((1-t)**2)*p0 + 2*(1-t)*t*p1 + (t**2)*p2 for t in [i/steps for i in range(steps+1)]]

def bezier_cubic(p0, p1, p2, p3, steps=18):
    p0, p1, p2, p3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
    return [((1-t)**3)*p0 + 3*((1-t)**2)*t*p1 + 3*(1-t)*(t**2)*p2 + (t**3)*p3 for t in [i/steps for i in range(steps+1)]]

def make_tube_bm(bm, pts, radii, segs=10, cap_start=True, cap_end=True, twist=0.0,
                 oval_y=1.0, flute_n=0, flute_amp=0.0, noise_amp=0.0, noise_freq=4.0, ref_vec=None):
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
        frac = i / max(n - 1, 1)
        ang_off = twist * frac
        for j in range(segs):
            a = 2.0 * math.pi * j / segs + ang_off
            ca, sa = math.cos(a), math.sin(a)
            rr = r
            if flute_n > 0 and flute_amp > 0.0:
                rr *= (1.0 + flute_amp * math.cos(a * flute_n) * (1.0 - 0.35 * frac))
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

def angle_diff_deg(a, b):
    return (a - b + 180.0) % 360.0 - 180.0

def add_angular_plate(bm, center, tang, rad, w, length, h, tilt=-0.045, keel=0.030, seed=0.0):
    ring_uv = [
        (-0.58, -0.95), ( 0.00, -1.06), ( 0.58, -0.95),
        ( 0.96, -0.20), ( 1.02,  0.45), ( 0.58,  1.00),
        ( 0.00,  1.12), (-0.58,  1.00), (-1.02,  0.45), (-0.96, -0.20)
    ]
    bot_verts, mid_verts, top_verts = [], [], []
    for lu, lv in ring_uv:
        nv = noise.noise(Vector((lu*2.2 + seed, lv*2.2, seed*0.5)))
        u_s = lu * w * (1.0 + 0.14 * lv) * (1.0 + 0.07 * nv)
        v_s = lv * length * (1.0 + 0.07 * nv)
        z_tilt = tilt * lv
        p_base = center + tang * u_s + rad * v_s
        bot_verts.append(bm.verts.new(p_base + Vector((0, 0, -h * 0.45 + z_tilt))))
        mid_verts.append(bm.verts.new(p_base + Vector((0, 0,  h * 0.22 + z_tilt + 0.007 * nv))))
        p_in = center + tang * (u_s * 0.62) + rad * (v_s * 0.66)
        keel_z = keel * max(0.0, 1.0 - abs(lu) * 1.1)
        top_verts.append(bm.verts.new(p_in + Vector((0, 0, h * 0.65 + z_tilt + keel_z + 0.009 * nv))))

    c_top = bm.verts.new(center + Vector((0, 0, h * 0.82 + keel * 1.18)))
    c_bot = bm.verts.new(center + Vector((0, 0, -h * 0.50)))
    n = len(ring_uv)
    for i in range(n):
        inext = (i + 1) % n
        bm.faces.new((bot_verts[i], bot_verts[inext], mid_verts[inext], mid_verts[i]))
        bm.faces.new((mid_verts[i], mid_verts[inext], top_verts[inext], top_verts[i]))
        bm.faces.new((top_verts[i], top_verts[inext], c_top))
        bm.faces.new((bot_verts[inext], bot_verts[i], c_bot))

# ==============================================================================
# PROCEDURAL SOURCE MATERIALS (Final Calibrated Concept Art Palette)
# ==============================================================================
def make_chitin_mat(name="Mat_Chitin", base_col=(0.130, 0.098, 0.128),
                    ridge_col=(0.33, 0.26, 0.305), crevice_col=(0.022, 0.015, 0.025),
                    rough_base=0.48, metal_val=0.05, bump_str=0.72, use_pointiness=True):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.18

    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 18.0
    n1.inputs["Detail"].default_value = 8.0
    n1.inputs["Roughness"].default_value = 0.68
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = 'DISTANCE_TO_EDGE'
    vor.inputs["Scale"].default_value = 14.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])

    ramp_cr = nt.nodes.new("ShaderNodeValToRGB")
    ramp_cr.color_ramp.elements[0].position = 0.0
    ramp_cr.color_ramp.elements[0].color = (0, 0, 0, 1)
    ramp_cr.color_ramp.elements[1].position = 0.10
    ramp_cr.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(vor.outputs["Distance"], ramp_cr.inputs["Fac"])

    mix_n = nt.nodes.new("ShaderNodeMix")
    mix_n.data_type = 'RGBA'
    mix_n.inputs["A"].default_value = (*base_col, 1.0)
    mix_n.inputs["B"].default_value = (*ridge_col, 1.0)
    if use_pointiness:
        ramp_pt = nt.nodes.new("ShaderNodeValToRGB")
        ramp_pt.color_ramp.elements[0].position = 0.542
        ramp_pt.color_ramp.elements[0].color = (0, 0, 0, 1)
        ramp_pt.color_ramp.elements[1].position = 0.635
        ramp_pt.color_ramp.elements[1].color = (0.55, 0.55, 0.55, 1)
        nt.links.new(geom.outputs["Pointiness"], ramp_pt.inputs["Fac"])
        math_m = nt.nodes.new("ShaderNodeMath")
        math_m.operation = 'MULTIPLY_ADD'
        math_m.inputs[1].default_value = 0.45
        nt.links.new(n1.outputs["Fac"], math_m.inputs[0])
        nt.links.new(ramp_pt.outputs["Color"], math_m.inputs[2])
        nt.links.new(math_m.outputs["Value"], mix_n.inputs["Factor"])
    else:
        nt.links.new(n1.outputs["Fac"], mix_n.inputs["Factor"])

    mix_cr = nt.nodes.new("ShaderNodeMix")
    mix_cr.data_type = 'RGBA'
    mix_cr.inputs["A"].default_value = (*crevice_col, 1.0)
    nt.links.new(ramp_cr.outputs["Color"], mix_cr.inputs["Factor"])
    nt.links.new(mix_n.outputs["Result"], mix_cr.inputs["B"])

    map_ao = nt.nodes.new("ShaderNodeMapRange")
    map_ao.inputs["To Min"].default_value = 0.36
    map_ao.inputs["To Max"].default_value = 1.0
    nt.links.new(ao.outputs["AO"], map_ao.inputs["Value"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.inputs["A"].default_value = (*crevice_col, 1.0)
    nt.links.new(map_ao.outputs["Result"], mix_ao.inputs["Factor"])
    nt.links.new(mix_cr.outputs["Result"], mix_ao.inputs["B"])
    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    map_r = nt.nodes.new("ShaderNodeMapRange")
    map_r.inputs["From Min"].default_value = 0.2
    map_r.inputs["From Max"].default_value = 0.8
    map_r.inputs["To Min"].default_value = max(0.32, rough_base - 0.12)
    map_r.inputs["To Max"].default_value = min(0.88, rough_base + 0.18)
    nt.links.new(n1.outputs["Fac"], map_r.inputs["Value"])
    nt.links.new(map_r.outputs["Result"], bsdf.inputs["Roughness"])
    bsdf.inputs["Metallic"].default_value = metal_val

    math_b = nt.nodes.new("ShaderNodeMath")
    math_b.operation = 'MULTIPLY_ADD'
    math_b.inputs[1].default_value = 0.72
    nt.links.new(n1.outputs["Fac"], math_b.inputs[0])
    nt.links.new(ramp_cr.outputs["Color"], math_b.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_str
    bump.inputs["Distance"].default_value = 0.016
    nt.links.new(math_b.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

def make_flesh_mat(name="Mat_Flesh", base_col=(0.075, 0.022, 0.036),
                   highlight_col=(0.175, 0.056, 0.088), dark_col=(0.014, 0.004, 0.008),
                   rough_base=0.42, bump_str=0.58, emissive_col=None, emissive_str=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.16

    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 20.0
    n1.inputs["Detail"].default_value = 7.0
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    mix1 = nt.nodes.new("ShaderNodeMix")
    mix1.data_type = 'RGBA'
    mix1.inputs["A"].default_value = (*base_col, 1.0)
    mix1.inputs["B"].default_value = (*highlight_col, 1.0)
    nt.links.new(n1.outputs["Fac"], mix1.inputs["Factor"])

    map_ao = nt.nodes.new("ShaderNodeMapRange")
    map_ao.inputs["To Min"].default_value = 0.25
    map_ao.inputs["To Max"].default_value = 1.0
    nt.links.new(ao.outputs["AO"], map_ao.inputs["Value"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.inputs["A"].default_value = (*dark_col, 1.0)
    nt.links.new(map_ao.outputs["Result"], mix_ao.inputs["Factor"])
    nt.links.new(mix1.outputs["Result"], mix_ao.inputs["B"])
    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = rough_base
    bsdf.inputs["Metallic"].default_value = 0.02

    if emissive_col is not None and emissive_str > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emissive_col, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emissive_str

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_str
    bump.inputs["Distance"].default_value = 0.012
    nt.links.new(n1.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

def make_emissive_mat(name, col, strength=1.0, rough=0.22):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (*col, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Emission Color"].default_value = (*col, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat

mat_chitin = make_chitin_mat(
    "Mat_Chitin",
    base_col=(0.132, 0.100, 0.130),
    ridge_col=(0.33, 0.26, 0.305),
    crevice_col=(0.022, 0.015, 0.025),
    rough_base=0.48, metal_val=0.05, bump_str=0.72, use_pointiness=True
)
mat_horn = make_chitin_mat(
    "Mat_Horn",
    base_col=(0.068, 0.046, 0.068),
    ridge_col=(0.195, 0.145, 0.180),
    crevice_col=(0.015, 0.010, 0.018),
    rough_base=0.46, metal_val=0.06, bump_str=0.68, use_pointiness=False
)
# Darker matte-chitin mandible jaws & claws (eliminates pale tip glare!)
mat_jaw = make_chitin_mat(
    "Mat_Jaw",
    base_col=(0.078, 0.056, 0.076),
    ridge_col=(0.215, 0.165, 0.195),
    crevice_col=(0.016, 0.011, 0.018),
    rough_base=0.55, metal_val=0.04, bump_str=0.72, use_pointiness=False
)
# Deep brooding burgundy-crimson inner cavern flesh
mat_inner_flesh = make_flesh_mat(
    "Mat_InnerFlesh",
    base_col=(0.068, 0.020, 0.034),
    highlight_col=(0.165, 0.054, 0.084),
    dark_col=(0.012, 0.004, 0.007),
    rough_base=0.42, bump_str=0.64
)
mat_ramp_rib = make_flesh_mat(
    "Mat_RampRib",
    base_col=(0.068, 0.022, 0.036),
    highlight_col=(0.150, 0.058, 0.080),
    dark_col=(0.014, 0.004, 0.008),
    rough_base=0.36, bump_str=0.58
)
mat_tendril = make_flesh_mat(
    "Mat_Tendril",
    base_col=(0.145, 0.044, 0.086),
    highlight_col=(0.31, 0.110, 0.195),
    dark_col=(0.036, 0.010, 0.024),
    rough_base=0.30, bump_str=0.34,
    emissive_col=(0.18, 0.03, 0.14), emissive_str=0.02
)
mat_root = make_flesh_mat(
    "Mat_Root",
    base_col=(0.032, 0.017, 0.016),
    highlight_col=(0.082, 0.046, 0.040),
    dark_col=(0.009, 0.004, 0.005),
    rough_base=0.50, bump_str=0.68
)
mat_creep = make_flesh_mat(
    "Mat_Creep",
    base_col=(0.028, 0.016, 0.017),
    highlight_col=(0.062, 0.036, 0.036),
    dark_col=(0.008, 0.005, 0.006),
    rough_base=0.34, bump_str=0.52
)
mat_tooth = make_flesh_mat(
    "Mat_Tooth",
    base_col=(0.50, 0.42, 0.26),
    highlight_col=(0.74, 0.66, 0.44),
    dark_col=(0.16, 0.12, 0.07),
    rough_base=0.32, bump_str=0.15
)
mat_cyan_vein = make_emissive_mat("Mat_CyanVein", (0.14, 0.88, 0.98), strength=0.92)
mat_magenta_fissure = make_emissive_mat("Mat_MagentaFissure", (0.96, 0.15, 0.92), strength=0.96)

# ==============================================================================
# 1. CRATER BASE, DEEP RIBBED INNER CAVERN BOWL & CARVED ENTRANCE RAMP
# ==============================================================================
RAMP_ANG = -64.0
RAMP_HALF = 18.0

def ramp_factor(ang_deg):
    d = abs(angle_diff_deg(ang_deg, RAMP_ANG))
    if d >= RAMP_HALF + 8.0:
        return 0.0
    if d <= RAMP_HALF - 4.0:
        return 1.0
    t = (d - (RAMP_HALF - 4.0)) / 12.0
    return 1.0 - (3*t*t - 2*t*t*t)

bm_bowl = bmesh.new()
N_ANG = 88
profile_pts = [
    (0.06, 0.055, 0.0),
    (0.24, 0.065, 0.0),
    (0.42, 0.080, 0.0),
    (0.49, 0.150, 0.70),
    (0.54, 0.240, 0.88),
    (0.57, 0.295, 0.96),
    (0.62, 0.300, 1.0),
    (0.68, 0.245, 1.0),
    (0.73, 0.160, 0.92),
    (0.78, 0.078, 0.75),
    (0.83, 0.020, 0.45),
    (0.87, 0.000, 0.0),
]

rings_bowl = []
for pi, (r_base, z_base, rf_w) in enumerate(profile_pts):
    ring = []
    for ai in range(N_ANG):
        ang_deg = -180.0 + 360.0 * ai / N_ANG
        a = math.radians(ang_deg)
        rf = ramp_factor(ang_deg)
        oval = 1.0 + 0.055 * math.cos(2.0 * a)
        r = r_base * oval
        z = z_base
        if rf > 0.0 and rf_w > 0.0:
            t_r = max(0.0, min(1.0, (r_base - 0.38) / 0.47))
            z_ramp = 0.110 * (1.0 - t_r) + 0.010 * t_r
            z = z * (1.0 - rf * rf_w) + z_ramp * (rf * rf_w)
        nv = noise.noise(Vector((math.cos(a)*r*3.0, math.sin(a)*r*3.0, z*2.5)))
        if 3 <= pi <= 5 and rf < 0.5:
            r += 0.028 * math.sin(a * 22.0 + nv * 1.4)
        if 7 <= pi <= 9 and rf < 0.5:
            r += 0.022 * math.sin(a * 28.0)
        r += 0.016 * nv * (0.3 if pi == 0 or pi == len(profile_pts)-1 else 1.0)
        z = max(0.0, z + 0.010 * nv * (0.0 if pi == len(profile_pts)-1 else 1.0))
        ring.append(bm_bowl.verts.new(Vector((math.cos(a)*r, math.sin(a)*r, z))))
    rings_bowl.append(ring)

for pi in range(len(rings_bowl) - 1):
    r0, r1 = rings_bowl[pi], rings_bowl[pi + 1]
    for ai in range(N_ANG):
        an = (ai + 1) % N_ANG
        bm_bowl.faces.new((r0[ai], r0[an], r1[an], r1[ai]))

c_top = bm_bowl.verts.new(Vector((0, 0, 0.055)))
for ai in range(N_ANG):
    an = (ai + 1) % N_ANG
    bm_bowl.faces.new((rings_bowl[0][an], rings_bowl[0][ai], c_top))
c_bot = bm_bowl.verts.new(Vector((0, 0, 0.0)))
for ai in range(N_ANG):
    an = (ai + 1) % N_ANG
    bm_bowl.faces.new((rings_bowl[-1][ai], rings_bowl[-1][an], c_bot))

obj_bowl = link_mesh("pit_inner_flesh_bowl", bm_bowl, mat_inner_flesh, subdiv=1)

# Organic Wavy Transverse Fleshy Ribs across Entrance Ramp + Deep Inner Cavern Vault Ribs
bm_ramp_ribs = bmesh.new()
for ri in range(11):
    t = ri / 10.0
    rr = 0.47 + 0.45 * t
    z_mid = 0.114 * (1.0 - t) + 0.018 * t
    wob = 1.8 * math.sin(ri * 2.3)
    a_left  = math.radians(RAMP_ANG - 20.0 + 3.0 * t + wob)
    a_mid   = math.radians(RAMP_ANG + wob * 0.5)
    a_right = math.radians(RAMP_ANG + 20.0 - 3.0 * t - wob)
    p0 = Vector((math.cos(a_left)*rr, math.sin(a_left)*rr, z_mid + 0.058 * (1.0 - 0.5*t)))
    p1 = Vector((math.cos(a_mid)*(rr + 0.028), math.sin(a_mid)*(rr + 0.028), z_mid + 0.004))
    p2 = Vector((math.cos(a_right)*rr, math.sin(a_right)*rr, z_mid + 0.058 * (1.0 - 0.5*t)))
    pts = bezier_quad(p0, p1, p2, steps=10)
    rad_r = (0.015 + 0.003 * (ri % 2)) * (1.0 - 0.20 * t)
    rads = [rad_r * (0.72 + 0.40 * math.sin(math.pi * k / 10.0)) for k in range(11)]
    make_tube_bm(bm_ramp_ribs, pts, rads, segs=6, noise_amp=0.14)

for i in range(18):
    ang_deg = -180.0 + i * (360.0 / 18.0)
    if abs(angle_diff_deg(ang_deg, RAMP_ANG)) < 22.0:
        continue
    a = math.radians(ang_deg)
    oval = 1.0 + 0.055 * math.cos(2.0 * a)
    p0 = Vector((math.cos(a)*0.56*oval, math.sin(a)*0.56*oval, 0.295))
    p1 = Vector((math.cos(a)*0.50*oval, math.sin(a)*0.50*oval, 0.190))
    p2 = Vector((math.cos(a)*0.44*oval, math.sin(a)*0.44*oval, 0.090))
    pts = bezier_quad(p0, p1, p2, steps=8)
    rads = [0.028, 0.024, 0.021, 0.019, 0.020, 0.022, 0.025, 0.028, 0.030]
    make_tube_bm(bm_ramp_ribs, pts, rads, segs=6, noise_amp=0.08)

obj_ramp_ribs = link_mesh("pit_ramp_and_cavern_ribs", bm_ramp_ribs, mat_ramp_rib, subdiv=1)

# ==============================================================================
# 2. OVERHANGING CHITINOUS RIM PLATES & DELICATE CYAN CRACKS
# ==============================================================================
bm_plates = bmesh.new()
bm_cyan = bmesh.new()

plate_angles = []
for i in range(22):
    ang = -180.0 + i * (360.0 / 22.0)
    if abs(angle_diff_deg(ang, RAMP_ANG)) > 20.0:
        plate_angles.append(ang)

for idx, ang_deg in enumerate(plate_angles):
    a = math.radians(ang_deg)
    ca, sa = math.cos(a), math.sin(a)
    oval = 1.0 + 0.055 * math.cos(2.0 * a)
    tang = Vector((-sa, ca, 0.0))
    rad = Vector((ca, sa, 0.0))

    r_center = 0.625 * oval
    z_center = 0.292 + 0.012 * math.sin(idx * 1.9)
    p_w = 0.132 + 0.016 * (idx % 3)
    p_len = 0.180 + 0.018 * (idx % 2)
    p_h = 0.070 + 0.012 * ((idx + 1) % 2)

    add_angular_plate(bm_plates, Vector((ca*r_center, sa*r_center, z_center)),
                      tang, rad, p_w, p_len, p_h, tilt=-0.050, keel=0.028, seed=idx * 2.7)

    r_out = 0.728 * oval
    add_angular_plate(bm_plates, Vector((ca*r_out, sa*r_out, 0.200)),
                      tang, rad, p_w * 0.90, p_len * 0.74, p_h * 0.70, tilt=-0.070, keel=0.022, seed=idx * 4.1 + 10.0)

    a0 = math.radians(ang_deg - 6.8)
    a1 = math.radians(ang_deg + (1.8 if idx % 2 == 0 else -1.8))
    a2 = math.radians(ang_deg + 6.8)
    r_v0 = (0.59 + 0.025 * (idx % 2)) * oval
    r_v1 = (0.64 - 0.020 * (idx % 2)) * oval
    r_v2 = (0.61 + 0.020 * ((idx + 1) % 2)) * oval
    z_top = z_center + p_h * 0.90 + 0.018
    p0 = Vector((math.cos(a0)*r_v0, math.sin(a0)*r_v0, z_top - 0.008))
    p1 = Vector((math.cos(a1)*r_v1, math.sin(a1)*r_v1, z_top + 0.005))
    p2 = Vector((math.cos(a2)*r_v2, math.sin(a2)*r_v2, z_top - 0.008))
    pts = bezier_quad(p0, p1, p2, steps=7)
    rads = [0.0050 * (0.45 + 0.65 * math.sin(math.pi * k / 7.0)) for k in range(8)]
    make_tube_bm(bm_cyan, pts, rads, segs=4)
    pb = pts[3]
    a_br = math.radians(ang_deg + (5.5 if idx % 2 == 0 else -5.5))
    pe = Vector((math.cos(a_br)*0.72*oval, math.sin(a_br)*0.72*oval, z_center + 0.022))
    make_tube_bm(bm_cyan, [pb, pb.lerp(pe, 0.5) + Vector((0,0,0.012)), pe], [0.0044, 0.0032, 0.0014], segs=4)

obj_plates = link_mesh("rim_chitin_plates", bm_plates, mat_chitin, subdiv=0, smooth=False)
obj_cyan = link_mesh("rim_cyan_veins", bm_cyan, mat_cyan_vein, subdiv=0)

# ==============================================================================
# 3. FRONT-RIGHT ARMORED MANDIBLE JAWS
# ==============================================================================
bm_jaws = bmesh.new()
bm_teeth = bmesh.new()

def build_mandible_jaw(side_sign, base_ang_deg, tip_ang_deg, crest_z=0.47):
    a_base = math.radians(base_ang_deg)
    a_tip = math.radians(tip_ang_deg)
    p_top = Vector((math.cos(a_base)*0.56, math.sin(a_base)*0.56, 0.27))
    p_mid = Vector((math.cos((a_base+a_tip)*0.5)*0.74, math.sin((a_base+a_tip)*0.5)*0.74, 0.18))
    p_bot = Vector((math.cos(a_tip)*0.91, math.sin(a_tip)*0.91, 0.055))

    horn_pts = bezier_quad(
        p_top + Vector((0, 0, -0.04)),
        p_top + Vector((math.cos(a_base)*0.03, math.sin(a_base)*0.03, 0.10)),
        p_top + Vector((-math.cos(a_base)*0.04, -math.sin(a_base)*0.04, crest_z - 0.27)),
        steps=10
    )
    horn_r = [0.095 * ((1.0 - k/10.0)**0.88) + 0.006 for k in range(11)]
    make_tube_bm(bm_jaws, horn_pts, horn_r, segs=8, flute_n=4, flute_amp=0.14, oval_y=1.22)

    ridge_pts = bezier_quad(p_top + Vector((0,0,0.02)), p_mid + Vector((0,0,0.03)), p_bot, steps=12)
    for pi in range(4):
        idx = int((0.14 + 0.23 * pi) * (len(ridge_pts) - 1))
        pt = ridge_pts[idx]
        nxt = ridge_pts[min(idx + 2, len(ridge_pts) - 1)]
        fwd = (nxt - pt)
        fwd.z = 0.0
        fwd = fwd.normalized() if fwd.length > 1e-4 else Vector((1, 0, 0))
        side_v = Vector((-fwd.y, fwd.x, 0.0))
        sc = 1.0 - 0.13 * pi
        add_angular_plate(bm_jaws, pt + Vector((0, 0, 0.024 * sc)),
                          side_v, fwd, 0.104 * sc, 0.128 * sc, 0.082 * sc,
                          tilt=-0.055, keel=0.038 * sc, seed=pi * 5.3 + side_sign * 7.0)

    dir_end = (ridge_pts[-1] - ridge_pts[-3]).normalized()
    claw_pts = bezier_quad(
        p_bot + Vector((0, 0, 0.022)),
        p_bot + dir_end * 0.10 + Vector((0, 0, 0.00)),
        p_bot + dir_end * 0.19 + Vector((0, 0, -0.040)),
        steps=8
    )
    claw_r = [0.054 * ((1.0 - k/8.0)**0.92) + 0.003 for k in range(9)]
    make_tube_bm(bm_jaws, claw_pts, claw_r, segs=8, flute_n=4, flute_amp=0.10)

    inward_ang = math.radians(RAMP_ANG)
    for ti in range(4):
        frac = 0.20 + 0.18 * ti
        idx = int(frac * (len(ridge_pts) - 1))
        pt = ridge_pts[idx]
        t_dir = (Vector((math.cos(inward_ang)*pt.xy.length, math.sin(inward_ang)*pt.xy.length, pt.z)) - pt)
        t_dir = t_dir.normalized() if t_dir.length > 1e-4 else Vector((0, 0, 1))
        t_start = pt + t_dir * 0.042 + Vector((0, 0, -0.01))
        t_end = t_start + t_dir * 0.058 + Vector((0, 0, 0.012))
        make_tube_bm(bm_teeth, [t_start, t_start.lerp(t_end, 0.5) + Vector((0,0,0.006)), t_end],
                     [0.014, 0.0085, 0.002], segs=6)

build_mandible_jaw(-1, -86.0, -73.0, crest_z=0.48)
build_mandible_jaw(+1, -42.0, -51.0, crest_z=0.45)

obj_jaws = link_mesh("mandible_jaws", bm_jaws, mat_jaw, subdiv=0, smooth=False)
obj_teeth = link_mesh("jaw_teeth", bm_teeth, mat_tooth, subdiv=0)

# ==============================================================================
# 4. PIXEL-ALIGNED SICKLE HORNS & GLOWING MAGENTA FISSURES
# ==============================================================================
bm_horns = bmesh.new()
bm_fissures = bmesh.new()

# Fine-tuned back crown: 133° & 38° tallest (h=0.54), 74° slightly lower (h=0.43) -> exact concept crown!
horn_specs = [
    (-124.0, 0.64, 0.25, 0.42, 0.106, 0.08, -0.06, -0.05, True),
    (-105.0, 0.65, 0.26, 0.16, 0.046, 0.02, -0.02,  0.00, False),
    (-150.0, 0.65, 0.26, 0.18, 0.048, 0.04, -0.01,  0.00, False),
    ( 172.0, 0.65, 0.25, 0.44, 0.104, 0.15, -0.08,  0.05, True),
    ( 150.0, 0.64, 0.26, 0.35, 0.078, 0.09, -0.05,  0.04, True),
    ( 136.0, 0.65, 0.27, 0.58, 0.118, 0.14, -0.20,  0.12, True),
    ( 113.0, 0.63, 0.27, 0.22, 0.048, 0.03, -0.02,  0.00, False),
    (  95.0, 0.63, 0.28, 0.44, 0.090, 0.03, -0.05,  0.02, True),
    (  74.0, 0.63, 0.28, 0.49, 0.096, 0.04, -0.08, -0.04, True),
    (  57.0, 0.63, 0.27, 0.21, 0.046, 0.03, -0.02,  0.00, False),
    (  36.0, 0.65, 0.27, 0.57, 0.116, 0.14, -0.20, -0.12, True),
    (  21.0, 0.64, 0.26, 0.34, 0.076, 0.09, -0.05, -0.04, True),
    (   0.0, 0.65, 0.25, 0.43, 0.102, 0.15, -0.08, -0.05, True),
    ( -20.0, 0.65, 0.25, 0.22, 0.058, 0.05, -0.03,  0.00, False),
]

for (ang_deg, r_pos, bz, h, br, lean_out, tip_in, tip_tang, has_fis) in horn_specs:
    a = math.radians(ang_deg)
    oval = 1.0 + 0.055 * math.cos(2.0 * a)
    r_p = r_pos * oval
    rad = Vector((math.cos(a), math.sin(a), 0.0))
    tang = Vector((-math.sin(a), math.cos(a), 0.0))
    p0 = rad * r_p + Vector((0, 0, bz - 0.05))
    p1 = rad * (r_p + lean_out * 0.90) + Vector((0, 0, bz + h * 0.36))
    p2 = rad * (r_p + lean_out * 0.52 + tip_in * 0.50) + tang * (tip_tang * 0.5) + Vector((0, 0, bz + h * 0.74))
    p3 = rad * (r_p + lean_out * 0.10 + tip_in) + tang * tip_tang + Vector((0, 0, bz + h))
    pts = bezier_cubic(p0, p1, p2, p3, steps=14)
    rads = [br * ((1.0 - (k / 14.0)) ** 0.95) + 0.004 for k in range(15)]
    rads[0] *= 1.18
    rads[1] *= 1.08
    make_tube_bm(bm_horns, pts, rads, segs=12, flute_n=6, flute_amp=0.17, noise_amp=0.05, twist=0.22)

    if has_fis:
        cam_dir = Vector((0.0, -1.0, 0.15)).normalized()
        f_dir = (rad * 0.55 + cam_dir * 0.65).normalized()
        f_dir.z = 0.0
        if f_dir.length > 1e-4:
            f_dir.normalize()
        f_pts = [pts[2] + f_dir * (rads[2] * 0.84),
                 pts[4] + f_dir * (rads[4] * 0.88),
                 pts[6] + f_dir * (rads[6] * 0.84),
                 pts[8] + f_dir * (rads[8] * 0.76)]
        f_rads = [0.008, 0.020, 0.014, 0.003]
        make_tube_bm(bm_fissures, f_pts, f_rads, segs=6, oval_y=0.45)

obj_horns = link_mesh("rim_horns", bm_horns, mat_horn, subdiv=1)
obj_fissures = link_mesh("horn_magenta_fissures", bm_fissures, mat_magenta_fissure, subdiv=0)

# ==============================================================================
# 5. ORGANIC DRAPED FLESHY TENDRILS HUGGING THE CAVERN WALLS
# ==============================================================================
bm_tendrils = bmesh.new()

major_tendrils = [
    (168, 0.30, 0.028, 10.0),
    (142, 0.31, 0.036, -8.0),
    (114, 0.35, 0.026,  6.0),
    ( 82, 0.31, 0.038, -6.0),
    ( 52, 0.34, 0.028,  8.0),
    ( 24, 0.30, 0.032, -10.0),
    ( -8, 0.34, 0.024,  6.0),
    (-144, 0.32, 0.028, -6.0),
    (-118, 0.35, 0.024, 5.0),
]
for ang_deg, r_bot, thick, drift in major_tendrils:
    a0 = math.radians(ang_deg)
    a1 = math.radians(ang_deg + drift)
    oval0 = 1.0 + 0.055 * math.cos(2.0 * a0)
    r_top = 0.53 * oval0
    p0 = Vector((math.cos(a0)*r_top, math.sin(a0)*r_top, 0.292))
    p1 = Vector((math.cos((a0+a1)*0.5)*(r_top*0.78 + r_bot*0.22),
                 math.sin((a0+a1)*0.5)*(r_top*0.78 + r_bot*0.22), 0.170))
    p2 = Vector((math.cos(a1)*r_bot, math.sin(a1)*r_bot, 0.092))
    pts = bezier_quad(p0, p1, p2, steps=12)
    rads = [thick * (0.42 + 1.15 * ((2.0*(k/12.0) - 1.0)**2)) for k in range(13)]
    make_tube_bm(bm_tendrils, pts, rads, segs=8, oval_y=0.68, noise_amp=0.06)

    for sgn in (-1, 1):
        a_f = math.radians(ang_deg + drift + sgn * 15.0)
        pf_start = pts[6]
        pf_end = Vector((math.cos(a_f)*(r_bot + 0.08), math.sin(a_f)*(r_bot + 0.08), 0.092))
        fpts = bezier_quad(pf_start, pf_start.lerp(pf_end, 0.5) + Vector((0,0,-0.015)), pf_end, steps=8)
        frads = [thick * 0.48 * (0.42 + 0.85 * ((2.0*(k/8.0) - 1.0)**2)) for k in range(9)]
        make_tube_bm(bm_tendrils, fpts, frads, segs=6)

        a_u = math.radians(ang_deg + sgn * 13.0)
        pu_end = Vector((math.cos(a_u)*r_top, math.sin(a_u)*r_top, 0.288))
        upts = bezier_quad(pts[3], pts[3].lerp(pu_end, 0.5) + Vector((0,0,0.010)), pu_end, steps=6)
        urads = [thick * 0.46 * (0.44 + 0.80 * ((2.0*(k/6.0) - 1.0)**2)) for k in range(7)]
        make_tube_bm(bm_tendrils, upts, urads, segs=6)

obj_tendrils = link_mesh("pit_sinewy_tendrils", bm_tendrils, mat_tendril, subdiv=1)

# ==============================================================================
# 6. GNARLED DARK MAHOGANY ROOTS & WET CREEP SKIRT
# ==============================================================================
bm_roots = bmesh.new()
bm_creep = bmesh.new()

ret_c = bmesh.ops.create_cone(bm_creep, cap_ends=True, cap_tris=False, segments=56,
                              radius1=0.91, radius2=0.68, depth=0.055)
for v in ret_c["verts"]:
    a = math.atan2(v.co.y, v.co.x)
    ang_deg = math.degrees(a)
    rf = ramp_factor(ang_deg)
    oval = 1.0 + 0.055 * math.cos(2.0 * a)
    nv = noise.noise(Vector((v.co.x*3.5, v.co.y*3.5, 1.2)))
    rad_scale = oval * (1.0 + 0.08 * nv - 0.10 * rf)
    v.co.x *= rad_scale
    v.co.y *= rad_scale
    v.co.z = max(0.0, v.co.z + 0.022)
obj_creep = link_mesh("base_creep_skirt", bm_creep, mat_creep, subdiv=1)

for i in range(32):
    ang_deg = -180.0 + i * (360.0 / 32.0) + random.uniform(-2.0, 2.0)
    if abs(angle_diff_deg(ang_deg, RAMP_ANG)) < 15.0:
        continue
    a = math.radians(ang_deg)
    oval = 1.0 + 0.055 * math.cos(2.0 * a)
    r0 = 0.65 * oval
    r1 = 0.77 * oval
    r2 = (0.89 + 0.05 * (i % 3)) * oval
    r3 = (0.99 + 0.09 * ((i * 5) % 4) / 3.0) * oval
    curl1 = 0.18 if (i % 2 == 0) else -0.18
    curl2 = -0.26 if (i % 2 == 0) else 0.26
    p0 = Vector((math.cos(a)*r0, math.sin(a)*r0, 0.205))
    p1 = Vector((math.cos(a + curl1*0.35)*r1, math.sin(a + curl1*0.35)*r1, 0.096))
    p2 = Vector((math.cos(a + curl1)*r2, math.sin(a + curl1)*r2, 0.032))
    p3 = Vector((math.cos(a + curl1 + curl2)*r3, math.sin(a + curl1 + curl2)*r3, 0.008))
    pts = bezier_cubic(p0, p1, p2, p3, steps=12)
    r_base = 0.068 + 0.015 * (i % 2)
    rads = [r_base * ((1.0 - k/12.0) ** 0.88) + 0.004 for k in range(13)]
    make_tube_bm(bm_roots, pts, rads, segs=7, oval_y=0.72, noise_amp=0.14)

    for sgn in (-1, 1):
        p_fork = pts[6 if sgn > 0 else 4]
        a_f1 = a + curl1 * 0.6 + sgn * random.uniform(0.20, 0.34)
        a_f2 = a_f1 + sgn * random.uniform(-0.22, 0.22)
        r_fm = r2 * random.uniform(0.95, 1.04)
        r_fe = r3 * random.uniform(0.94, 1.06)
        pf1 = Vector((math.cos(a_f1)*r_fm, math.sin(a_f1)*r_fm, 0.024))
        pf2 = Vector((math.cos(a_f2)*r_fe, math.sin(a_f2)*r_fe, 0.006))
        fpts = bezier_quad(p_fork, pf1, pf2, steps=7)
        frads = [rads[5] * 0.72 * ((1.0 - k/7.0)**0.90) + 0.0025 for k in range(8)]
        make_tube_bm(bm_roots, fpts, frads, segs=5, oval_y=0.74, noise_amp=0.10)

obj_roots = link_mesh("base_gnarled_roots", bm_roots, mat_root, subdiv=1)

# ==============================================================================
# 7. BIOLUMINESCENT PIT POOL (Deep Saturated Magenta Core + Electric Cyan Lagoons)
# ==============================================================================
bm_pool = bmesh.new()
POOL_R = 0.50
POOL_Z = 0.095
N_PRING = 14
N_PSEG = 48
p_rings = []
for ri in range(1, N_PRING + 1):
    rr = POOL_R * (ri / N_PRING)
    ring = []
    for si in range(N_PSEG):
        a = 2.0 * math.pi * si / N_PSEG
        oval = 1.0 + 0.055 * math.cos(2.0 * a)
        z = POOL_Z + 0.003 * noise.noise(Vector((math.cos(a)*rr*6.0, math.sin(a)*rr*6.0, 0.5)))
        ring.append(bm_pool.verts.new(Vector((math.cos(a)*rr*oval, math.sin(a)*rr*oval, z))))
    p_rings.append(ring)

c_pool = bm_pool.verts.new(Vector((0, 0, POOL_Z + 0.004)))
for si in range(N_PSEG):
    sn = (si + 1) % N_PSEG
    bm_pool.faces.new((c_pool, p_rings[0][si], p_rings[0][sn]))
for ri in range(N_PRING - 1):
    r0, r1 = p_rings[ri], p_rings[ri + 1]
    for si in range(N_PSEG):
        sn = (si + 1) % N_PSEG
        bm_pool.faces.new((r0[si], r1[si], r1[sn], r0[sn]))

uv_layer = bm_pool.loops.layers.uv.new("UVMap")
for f in bm_pool.faces:
    for loop in f.loops:
        co = loop.vert.co
        u = 0.5 + co.x / (2.0 * POOL_R * 1.055)
        v = 0.5 + co.y / (2.0 * POOL_R * 1.055)
        loop[uv_layer].uv = (u, v)

from PIL import Image
import numpy as np

P_SZ = 1024
yy, xx = np.mgrid[0:P_SZ, 0:P_SZ]
ux = (xx / (P_SZ - 1) - 0.5) * 2.0
uy = (yy / (P_SZ - 1) - 0.5) * 2.0
ux_c = ux + 0.03
uy_c = uy + 0.14
rr = np.sqrt(ux*ux + uy*uy)
rr_c = np.sqrt(ux_c*ux_c + uy_c*uy_c)
ang = np.arctan2(uy, ux)

# Multi-scale organic mottled plasma ripples (NO white spiral ring!)
w1 = np.sin(ux * 10.0 + 1.5 * np.cos(uy * 9.0)) * np.cos(uy * 11.0 - 1.5 * np.sin(ux * 8.0))
w2 = np.sin((ux * 1.3 + uy * 0.8) * 14.0 + 1.6 * w1)
w3 = np.cos((ux * 0.7 - uy * 1.4) * 19.0 - 1.4 * w2)
mottle = np.clip(0.45 + 0.28 * w1 + 0.20 * w2 + 0.15 * w3, 0.0, 1.0) ** 1.5
filaments = np.clip(1.0 - np.abs(w2 * 0.6 + w3 * 0.4), 0.0, 1.0) ** 4.5

# Concept art palette: deep indigo-violet liquid -> vivid hot neon-magenta core -> glowing cyan outer lagoons
core_pin = np.exp(-((rr_c / 0.14) ** 2.4))
mag_glow = np.exp(-((rr_c / 0.52) ** 1.75))
cyan_band = np.clip((rr - 0.46) / 0.30, 0.0, 1.0) * np.clip((1.02 - rr) / 0.16, 0.0, 1.0)
cyan_pockets = cyan_band * (0.42 + 0.58 * np.clip(0.5 + 0.5 * np.sin(ang * 7.0 + w1 * 2.0), 0.0, 1.0))
dark_ripple = 0.36 + 0.64 * mottle

col_r = np.clip(0.10 + 0.78 * mag_glow + 0.24 * core_pin + 0.16 * filaments * mag_glow - 0.08 * cyan_pockets, 0.0, 1.0)
col_g = np.clip(0.03 + 0.04 * mag_glow + 0.28 * core_pin + 0.76 * cyan_pockets + 0.10 * filaments * cyan_band, 0.0, 1.0)
col_b = np.clip(0.20 + 0.56 * mag_glow + 0.24 * core_pin + 0.84 * cyan_pockets + 0.14 * filaments, 0.0, 1.0)

pool_rgb = np.stack([
    np.clip(col_r * dark_ripple, 0, 1),
    np.clip(col_g * dark_ripple, 0, 1),
    np.clip(col_b * dark_ripple, 0, 1)
], axis=-1)
pool_tex_path = os.path.join(TEX_DIR, "pool_emissive.png")
Image.fromarray((pool_rgb * 255).astype(np.uint8), mode="RGB").save(pool_tex_path)

mat_pool = bpy.data.materials.new("Xenovir_Pool_Glow")
mat_pool.use_nodes = True
nt_p = mat_pool.node_tree
nt_p.nodes.clear()
p_out = nt_p.nodes.new("ShaderNodeOutputMaterial")
p_bsdf = nt_p.nodes.new("ShaderNodeBsdfPrincipled")
nt_p.links.new(p_bsdf.outputs["BSDF"], p_out.inputs["Surface"])
p_tex = nt_p.nodes.new("ShaderNodeTexImage")
p_im = bpy.data.images.load(pool_tex_path)
p_im.colorspace_settings.name = 'sRGB'
p_im.pack()
p_tex.image = p_im
# Dark glossy liquid Base Color + pure Emissive glow (prevents pastel washout!)
p_bsdf.inputs["Base Color"].default_value = (0.03, 0.015, 0.045, 1.0)
nt_p.links.new(p_tex.outputs["Color"], p_bsdf.inputs["Emission Color"])
p_bsdf.inputs["Emission Strength"].default_value = 1.45
p_bsdf.inputs["Roughness"].default_value = 0.62
p_bsdf.inputs["Metallic"].default_value = 0.0

obj_pool = link_mesh("pit_bioluminescent_pool", bm_pool, mat_pool, subdiv=0, smooth=True)

# ==============================================================================
# NORMALIZE EXACT SCALE TO Z_height = 0.7320
# ==============================================================================
bpy.context.view_layer.update()
all_meshes = [o for o in scene.objects if o.type == 'MESH']
mins = Vector((1e9, 1e9, 1e9))
maxs = Vector((-1e9, -1e9, -1e9))
for o in all_meshes:
    for bb in o.bound_box:
        w = o.matrix_world @ Vector(bb)
        mins.x = min(mins.x, w.x); mins.y = min(mins.y, w.y); mins.z = min(mins.z, w.z)
        maxs.x = max(maxs.x, w.x); maxs.y = max(maxs.y, w.y); maxs.z = max(maxs.z, w.z)

TARGET_HEIGHT = 0.7320
scale_fac = TARGET_HEIGHT / max(maxs.z - mins.z, 1e-5)
cx, cy = (mins.x + maxs.x) * 0.5, (mins.y + maxs.y) * 0.5
for o in all_meshes:
    for v in o.data.vertices:
        v.co = Vector(((v.co.x - cx) * scale_fac, (v.co.y - cy) * scale_fac, (v.co.z - mins.z) * scale_fac))
    o.data.update()

print(f"Normalized bbox: X={(maxs.x-mins.x)*scale_fac:.4f}, Y={(maxs.y-mins.y)*scale_fac:.4f}, Z={(maxs.z-mins.z)*scale_fac:.4f}")

# ==============================================================================
# 2K CYCLES PBR ATLAS BAKING (EMIT trick + AO + Normal)
# ==============================================================================
opaque_objs = [
    obj_bowl, obj_ramp_ribs, obj_plates, obj_cyan, obj_jaws, obj_teeth,
    obj_horns, obj_fissures, obj_tendrils, obj_creep, obj_roots
]

bpy.ops.object.select_all(action='DESELECT')
for o in opaque_objs:
    o.select_set(True)
bpy.context.view_layer.objects.active = opaque_objs[0]
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.010,
                         area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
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
            inp_c, inp_s = bsdf.inputs["Emission Color"], bsdf.inputs["Emission Strength"]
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
    for o in opaque_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = opaque_objs[0]
    scene.render.bake.margin = 4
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
    ('ALBEDO',   'albedo.png',   'sRGB'),
    ('AO',       'ao.png',       'Non-Color'),
    ('ROUGH',    'rough.png',    'Non-Color'),
    ('METAL',    'metal.png',    'Non-Color'),
    ('EMISSIVE', 'emissive.png', 'sRGB'),
    ('NORMAL',   'normal.png',   'Non-Color'),
]:
    print(f"Baking {ch}...")
    bake_channel(ch, os.path.join(TEX_DIR, fn), cs)

ao_im = np.array(Image.open(os.path.join(TEX_DIR, "ao.png")).convert("L"))
ao_soft = np.clip(0.46 * 255 + 0.54 * ao_im, 0, 255).astype(np.uint8)
r_im  = np.array(Image.open(os.path.join(TEX_DIR, "rough.png")).convert("L"))
m_im  = np.array(Image.open(os.path.join(TEX_DIR, "metal.png")).convert("L"))
Image.fromarray(np.stack([ao_soft, r_im, m_im], axis=-1), mode="RGB").save(os.path.join(TEX_DIR, "orm.png"))

baked_mat = bpy.data.materials.new("Xenovir_ChrysalisPit_PBR")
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

gltf_grp = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
gltf_grp.interface.new_socket("Occlusion", in_out='INPUT', socket_type='NodeSocketFloat')
gltf_node = nt.nodes.new("ShaderNodeGroup")
gltf_node.node_tree = gltf_grp
nt.links.new(sep.outputs["Red"], gltf_node.inputs["Occlusion"])

nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
bsdf.inputs["Emission Strength"].default_value = 2.0
nrm_map = nt.nodes.new("ShaderNodeNormalMap")
nrm_map.inputs["Strength"].default_value = 1.0
nt.links.new(t_nrm.outputs["Color"], nrm_map.inputs["Color"])
nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

for o in opaque_objs:
    o.data.materials.clear()
    o.data.materials.append(baked_mat)

bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format='GLB',
    export_texcoords=True,
    export_normals=True,
    export_materials='EXPORT',
    export_image_format='AUTO',
    export_yup=True
)

fsize = os.path.getsize(OUT_GLB)
with open(OUT_GLB, "rb") as f:
    magic, ver, hdr_len = struct.unpack("<III", f.read(12))
assert magic == 0x46546C67 and hdr_len == fsize, f"GLB header mismatch: {hdr_len} vs {fsize}"
print(f"EXPORTED OK: {OUT_GLB} ({fsize:,} bytes, header verified)")
