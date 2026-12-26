import bpy
import bmesh
import math
import os
import sys
from mathutils import Vector, Matrix
import numpy as np
from PIL import Image, ImageDraw

OUT_DIR = "/workspace/starsim-all-assets/vanguard_rig_plasma/work"
OUT_GLB = sys.argv[-1] if sys.argv[-1].endswith(".glb") else os.path.join(OUT_DIR, "vanguard_rig_plasma_v3.glb")
TEX_DIR = os.path.join(OUT_DIR, "tex_v3")
os.makedirs(TEX_DIR, exist_ok=True)

def g2b(x, y, z):
    """Convert glTF/Three.js (X fwd, Y up, Z right) -> Blender (X fwd, Y -right, Z up)."""
    return Vector((x, -z, y))

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)

def ensure_cycles():
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 24
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.view_settings.view_transform = 'Standard'

def set_smooth_with_edgesplit(obj, split_angle_deg=38.0):
    mesh = obj.data
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()
    mod = obj.modifiers.new("EdgeSplit", 'EDGE_SPLIT')
    mod.split_angle = math.radians(split_angle_deg)
    mod.use_edge_angle = True
    mod.use_edge_sharp = True
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)

def make_obj(name, bm, mat=None, split_angle=38.0):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    if split_angle is not None:
        set_smooth_with_edgesplit(obj, split_angle)
    else:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        mesh.update()
    return obj

# ==============================================================================
# PROCEDURAL CYCLES MATERIALS (refined v2 for 9.5/10 concept fidelity)
# ==============================================================================
def build_materials():
    mats = {}

    def new_mat(name):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        return m, nt, bsdf, out

    # 1. Frosted Cryo-Tank Steel (cohesive brushed pale steel-blue with subtle icy rime & AO grime)
    m, nt, bsdf, _ = new_mat("Mat_FrostedSteel")
    tc = nt.nodes.new("ShaderNodeTexCoord")

    # Fine brushed metal streaks stretched along cylinder axis
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (12.0, 55.0, 55.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    n_brush = nt.nodes.new("ShaderNodeTexNoise")
    n_brush.inputs["Scale"].default_value = 3.2
    n_brush.inputs["Detail"].default_value = 10.0
    n_brush.inputs["Roughness"].default_value = 0.65
    nt.links.new(mp.outputs["Vector"], n_brush.inputs["Vector"])

    # Fine crystalline frost / rime micro-texture (NOT big camo clouds!)
    n_frost = nt.nodes.new("ShaderNodeTexNoise")
    n_frost.inputs["Scale"].default_value = 32.0
    n_frost.inputs["Detail"].default_value = 12.0
    n_frost.inputs["Roughness"].default_value = 0.78
    nt.links.new(tc.outputs["Object"], n_frost.inputs["Vector"])

    # Broad subtle weathering variation
    n_macro = nt.nodes.new("ShaderNodeTexNoise")
    n_macro.inputs["Scale"].default_value = 4.5
    n_macro.inputs["Detail"].default_value = 5.0
    n_macro.inputs["Roughness"].default_value = 0.55
    nt.links.new(tc.outputs["Object"], n_macro.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.14

    # Base cryo-steel: cool pale weathered steel-blue (#60788a -> #92aec0)
    steel_ramp = nt.nodes.new("ShaderNodeValToRGB")
    steel_ramp.color_ramp.elements[0].position = 0.25
    steel_ramp.color_ramp.elements[0].color = (0.30, 0.39, 0.46, 1)
    steel_ramp.color_ramp.elements[1].position = 0.78
    steel_ramp.color_ramp.elements[1].color = (0.56, 0.68, 0.76, 1)
    nt.links.new(n_brush.outputs["Fac"], steel_ramp.inputs["Fac"])

    # Subtle frosty rime dusting (concentrated gently via macro*micro)
    frost_mul = nt.nodes.new("ShaderNodeMath")
    frost_mul.operation = 'MULTIPLY'
    nt.links.new(n_frost.outputs["Fac"], frost_mul.inputs[0])
    nt.links.new(n_macro.outputs["Fac"], frost_mul.inputs[1])

    frost_ramp = nt.nodes.new("ShaderNodeValToRGB")
    frost_ramp.color_ramp.elements[0].position = 0.22
    frost_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1)
    frost_ramp.color_ramp.elements[1].position = 0.55
    frost_ramp.color_ramp.elements[1].color = (0.58, 0.58, 0.58, 1)
    nt.links.new(frost_mul.outputs["Value"], frost_ramp.inputs["Fac"])

    mix_frost = nt.nodes.new("ShaderNodeMix")
    mix_frost.data_type = 'RGBA'
    nt.links.new(frost_ramp.outputs["Color"], mix_frost.inputs["Factor"])
    nt.links.new(steel_ramp.outputs["Color"], mix_frost.inputs["A"])
    mix_frost.inputs["B"].default_value = (0.74, 0.86, 0.94, 1.0)

    # Crevice AO grime
    ao_ramp = nt.nodes.new("ShaderNodeValToRGB")
    ao_ramp.color_ramp.elements[0].position = 0.12
    ao_ramp.color_ramp.elements[0].color = (0.20, 0.24, 0.28, 1)
    ao_ramp.color_ramp.elements[1].position = 0.88
    ao_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1)
    nt.links.new(ao.outputs["AO"], ao_ramp.inputs["Fac"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.blend_type = 'MULTIPLY'
    mix_ao.inputs["Factor"].default_value = 0.82
    nt.links.new(mix_frost.outputs["Result"], mix_ao.inputs["A"])
    nt.links.new(ao_ramp.outputs["Color"], mix_ao.inputs["B"])
    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    # Metallic: 0.72 on brushed steel, 0.35 on frosty rime
    mix_met = nt.nodes.new("ShaderNodeMapRange")
    mix_met.inputs["To Min"].default_value = 0.74
    mix_met.inputs["To Max"].default_value = 0.34
    nt.links.new(frost_ramp.outputs["Color"], mix_met.inputs["Value"])
    nt.links.new(mix_met.outputs["Result"], bsdf.inputs["Metallic"])

    # Roughness: 0.34 on steel, 0.62 on frost
    mix_rgh = nt.nodes.new("ShaderNodeMapRange")
    mix_rgh.inputs["To Min"].default_value = 0.34
    mix_rgh.inputs["To Max"].default_value = 0.62
    nt.links.new(frost_ramp.outputs["Color"], mix_rgh.inputs["Value"])
    nt.links.new(mix_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.14
    bump.inputs["Distance"].default_value = 0.004
    nt.links.new(n_frost.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mats["frosted_steel"] = m

    # 2. Structural Tank Bands (weathered medium-dark steel-blue gunmetal, cohesive with tank!)
    m, nt, bsdf, _ = new_mat("Mat_TankBand")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 34.0
    n1.inputs["Detail"].default_value = 10.0
    n1.inputs["Roughness"].default_value = 0.68
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.08

    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.22
    cr.color_ramp.elements[0].color = (0.16, 0.20, 0.24, 1)
    cr.color_ramp.elements[1].position = 0.80
    cr.color_ramp.elements[1].color = (0.36, 0.42, 0.48, 1)
    nt.links.new(n1.outputs["Fac"], cr.inputs["Fac"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.blend_type = 'MULTIPLY'
    mix_ao.inputs["Factor"].default_value = 0.78
    nt.links.new(cr.outputs["Color"], mix_ao.inputs["A"])
    nt.links.new(ao.outputs["Color"], mix_ao.inputs["B"])
    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = 0.82
    rgh = nt.nodes.new("ShaderNodeMapRange")
    rgh.inputs["To Min"].default_value = 0.30
    rgh.inputs["To Max"].default_value = 0.50
    nt.links.new(n1.outputs["Fac"], rgh.inputs["Value"])
    nt.links.new(rgh.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.14
    bump.inputs["Distance"].default_value = 0.004
    nt.links.new(n1.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mats["tank_band"] = m

    # 3. Dark Forged Gunmetal (sight frame, bell flange, ribs, roof clamps, arm socket)
    m, nt, bsdf, _ = new_mat("Mat_DarkGunmetal")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 36.0
    n1.inputs["Detail"].default_value = 10.0
    n1.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.08

    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.22
    cr.color_ramp.elements[0].color = (0.11, 0.13, 0.15, 1)
    cr.color_ramp.elements[1].position = 0.80
    cr.color_ramp.elements[1].color = (0.28, 0.31, 0.35, 1)
    nt.links.new(n1.outputs["Fac"], cr.inputs["Fac"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.blend_type = 'MULTIPLY'
    mix_ao.inputs["Factor"].default_value = 0.78
    nt.links.new(cr.outputs["Color"], mix_ao.inputs["A"])
    nt.links.new(ao.outputs["Color"], mix_ao.inputs["B"])
    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = 0.82
    rgh = nt.nodes.new("ShaderNodeMapRange")
    rgh.inputs["To Min"].default_value = 0.30
    rgh.inputs["To Max"].default_value = 0.50
    nt.links.new(n1.outputs["Fac"], rgh.inputs["Value"])
    nt.links.new(rgh.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.14
    bump.inputs["Distance"].default_value = 0.004
    nt.links.new(n1.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mats["gunmetal"] = m

    # 4. Aged Industrial Brass / Bronze (valves, elbows, hose fittings, bolts)
    m, nt, bsdf, _ = new_mat("Mat_AgedBrass")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 30.0
    n1.inputs["Detail"].default_value = 8.0
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.06

    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.22
    cr.color_ramp.elements[0].color = (0.30, 0.22, 0.11, 1)
    cr.color_ramp.elements[1].position = 0.78
    cr.color_ramp.elements[1].color = (0.64, 0.47, 0.24, 1)
    nt.links.new(n1.outputs["Fac"], cr.inputs["Fac"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.blend_type = 'MULTIPLY'
    mix_ao.inputs["Factor"].default_value = 0.68
    nt.links.new(cr.outputs["Color"], mix_ao.inputs["A"])
    nt.links.new(ao.outputs["Color"], mix_ao.inputs["B"])
    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = 0.85
    rgh = nt.nodes.new("ShaderNodeMapRange")
    rgh.inputs["To Min"].default_value = 0.26
    rgh.inputs["To Max"].default_value = 0.46
    nt.links.new(n1.outputs["Fac"], rgh.inputs["Value"])
    nt.links.new(rgh.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.10
    bump.inputs["Distance"].default_value = 0.003
    nt.links.new(n1.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mats["brass"] = m

    # 5. Armored Corrugated Siphon Hose (weathered steel-bronze bellows with bright ridge wear)
    m, nt, bsdf, _ = new_mat("Mat_CorrugatedHose")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 40.0
    n1.inputs["Detail"].default_value = 8.0
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.042

    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.20
    cr.color_ramp.elements[0].color = (0.16, 0.155, 0.15, 1)
    cr.color_ramp.elements[1].position = 0.80
    cr.color_ramp.elements[1].color = (0.38, 0.36, 0.33, 1)
    nt.links.new(n1.outputs["Fac"], cr.inputs["Fac"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.blend_type = 'MULTIPLY'
    mix_ao.inputs["Factor"].default_value = 0.88
    nt.links.new(cr.outputs["Color"], mix_ao.inputs["A"])
    nt.links.new(ao.outputs["Color"], mix_ao.inputs["B"])
    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = 0.72
    rgh = nt.nodes.new("ShaderNodeMapRange")
    rgh.inputs["To Min"].default_value = 0.30
    rgh.inputs["To Max"].default_value = 0.56
    nt.links.new(n1.outputs["Fac"], rgh.inputs["Value"])
    nt.links.new(rgh.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.12
    bump.inputs["Distance"].default_value = 0.003
    nt.links.new(n1.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mats["hose"] = m

    # 6. Capture Bell Weathered Brushed Steel (lighter industrial brushed steel matching concept!)
    m, nt, bsdf, _ = new_mat("Mat_BellSteel")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 28.0
    n1.inputs["Detail"].default_value = 10.0
    n1.inputs["Roughness"].default_value = 0.68
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.10

    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.22
    cr.color_ramp.elements[0].color = (0.28, 0.31, 0.35, 1)
    cr.color_ramp.elements[1].position = 0.80
    cr.color_ramp.elements[1].color = (0.58, 0.63, 0.68, 1)
    nt.links.new(n1.outputs["Fac"], cr.inputs["Fac"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = 'RGBA'
    mix_ao.blend_type = 'MULTIPLY'
    mix_ao.inputs["Factor"].default_value = 0.80
    nt.links.new(cr.outputs["Color"], mix_ao.inputs["A"])
    nt.links.new(ao.outputs["Color"], mix_ao.inputs["B"])
    nt.links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = 0.80
    rgh = nt.nodes.new("ShaderNodeMapRange")
    rgh.inputs["To Min"].default_value = 0.28
    rgh.inputs["To Max"].default_value = 0.48
    nt.links.new(n1.outputs["Fac"], rgh.inputs["Value"])
    nt.links.new(rgh.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.15
    bump.inputs["Distance"].default_value = 0.004
    nt.links.new(n1.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mats["bell_steel"] = m

    # 7. Pressure Gauge Dial
    dial_path = os.path.join(TEX_DIR, "gauge_dial.png")
    img = Image.new("RGB", (256, 256), (226, 224, 212))
    d = ImageDraw.Draw(img)
    cx, cy, r = 128, 128, 118
    d.ellipse([cx-r, cy-r, cx+r, cy+r], fill=(224, 221, 206), outline=(45, 48, 52), width=8)
    d.arc([cx-96, cy-96, cx+96, cy+96], start=-30, end=40, fill=(190, 42, 32), width=12)
    for deg in range(-220, 45, 15):
        ang = math.radians(deg)
        r0 = 78 if deg % 45 == 0 else 88
        r1 = 104
        w = 4 if deg % 45 == 0 else 2
        d.line([(cx + r0*math.cos(ang), cy + r0*math.sin(ang)),
                (cx + r1*math.cos(ang), cy + r1*math.sin(ang))], fill=(30, 34, 38), width=w)
    nang = math.radians(-35)
    d.line([(cx - 18*math.cos(nang), cy - 18*math.sin(nang)),
            (cx + 88*math.cos(nang), cy + 88*math.sin(nang))], fill=(22, 24, 28), width=7)
    d.ellipse([cx-12, cy-12, cx+12, cy+12], fill=(55, 58, 62))
    img.save(dial_path)

    m, nt, bsdf, _ = new_mat("Mat_GaugeDial")
    tex_node = nt.nodes.new("ShaderNodeTexImage")
    tex_node.image = bpy.data.images.load(dial_path)
    nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = 0.05
    bsdf.inputs["Roughness"].default_value = 0.25
    mats["gauge_dial"] = m

    # 8. Electric Cyan Plasma Intake Glow (deep saturated electric-cyan under ACES tone mapping!)
    m, nt, bsdf, _ = new_mat("Mat_PlasmaGlow")
    bsdf.inputs["Base Color"].default_value = (0.04, 0.86, 1.0, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.14
    bsdf.inputs["Emission Color"].default_value = (0.01, 0.78, 1.0, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 2.0
    mats["plasma_glow"] = m

    # 9. PlasmaFluid Material
    m, nt, bsdf, _ = new_mat("Mat_PlasmaFluid")
    bsdf.inputs["Base Color"].default_value = (0.23, 0.93, 1.0, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.15
    bsdf.inputs["Emission Color"].default_value = (0.23, 0.93, 1.0, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 2.0
    mats["plasma_fluid"] = m

    return mats

# ==============================================================================
# GEOMETRY HELPERS
# ==============================================================================
def add_cylinder_between(bm, p0, p1, r0, r1=None, segs=24, cap=True):
    if r1 is None:
        r1 = r0
    v = p1 - p0
    length = v.length
    if length < 1e-6:
        return
    z_axis = v.normalized()
    up = Vector((0, 0, 1)) if abs(z_axis.z) < 0.95 else Vector((1, 0, 0))
    x_axis = up.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot = Matrix((x_axis, y_axis, z_axis)).transposed().to_4x4()
    mid = (p0 + p1) * 0.5
    mat = Matrix.Translation(mid) @ rot
    bmesh.ops.create_cone(
        bm, cap_ends=cap, cap_tris=False, segments=segs,
        radius1=r0, radius2=r1, depth=length, matrix=mat
    )

def add_hex_bolt(bm, center, normal, radius=0.011, height=0.012):
    n = normal.normalized()
    up = Vector((0, 0, 1)) if abs(n.z) < 0.95 else Vector((1, 0, 0))
    x_axis = up.cross(n).normalized()
    y_axis = n.cross(x_axis).normalized()
    rot = Matrix((x_axis, y_axis, n)).transposed().to_4x4()
    mat_w = Matrix.Translation(center + n * (height * 0.15)) @ rot
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=12,
                          radius1=radius*1.28, radius2=radius*1.28, depth=height*0.3, matrix=mat_w)
    mat_h = Matrix.Translation(center + n * (height * 0.65)) @ rot
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=6,
                          radius1=radius, radius2=radius*0.95, depth=height*0.7, matrix=mat_h)

def add_torus_ring(bm, center, axis, major_r, minor_r, maj_segs=36, min_segs=12):
    n = axis.normalized()
    up = Vector((0, 0, 1)) if abs(n.z) < 0.95 else Vector((1, 0, 0))
    x_axis = up.cross(n).normalized()
    y_axis = n.cross(x_axis).normalized()
    rings = []
    for i in range(maj_segs):
        theta = 2 * math.pi * i / maj_segs
        radial = x_axis * math.cos(theta) + y_axis * math.sin(theta)
        ring_c = center + radial * major_r
        ring_verts = []
        for j in range(min_segs):
            phi = 2 * math.pi * j / min_segs
            pt = ring_c + (radial * math.cos(phi) + n * math.sin(phi)) * minor_r
            ring_verts.append(bm.verts.new(pt))
        rings.append(ring_verts)
    for i in range(maj_segs):
        rA = rings[i]
        rB = rings[(i + 1) % maj_segs]
        for j in range(min_segs):
            jn = (j + 1) % min_segs
            bm.faces.new((rA[j], rB[j], rB[jn], rA[jn]))

def eval_catmull_rom(pts, samples_per_seg=18):
    ext = [pts[0] + (pts[0] - pts[1])] + list(pts) + [pts[-1] + (pts[-1] - pts[-2])]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i-1], ext[i], ext[i+1], ext[i+2]
        for s in range(samples_per_seg):
            t = s / samples_per_seg
            t2, t3 = t*t, t*t*t
            pt = 0.5 * (
                (2 * p1) +
                (-p0 + p2) * t +
                (2*p0 - 5*p1 + 4*p2 - p3) * t2 +
                (-p0 + 3*p1 - 3*p2 + p3) * t3
            )
            out.append(pt)
    out.append(pts[-1].copy())
    return out

def resample_polyline(pts, num_points):
    dists = [0.0]
    for i in range(1, len(pts)):
        dists.append(dists[-1] + (pts[i] - pts[i-1]).length)
    total = dists[-1]
    res = []
    for k in range(num_points):
        target = total * k / (num_points - 1)
        idx = 0
        while idx < len(dists) - 2 and dists[idx+1] < target:
            idx += 1
        seg_len = max(1e-8, dists[idx+1] - dists[idx])
        frac = (target - dists[idx]) / seg_len
        res.append(pts[idx].lerp(pts[idx+1], frac))
    return res

def add_swept_corrugated_hose(bm, ctrl_pts, base_r=0.036, rib_amp=0.008, num_ribs=60, segs=18):
    dense = eval_catmull_rom(ctrl_pts, samples_per_seg=20)
    num_samples = num_ribs * 4 + 1
    spine = resample_polyline(dense, num_samples)
    tangents = []
    for i in range(len(spine)):
        if i == 0:
            t = (spine[1] - spine[0]).normalized()
        elif i == len(spine) - 1:
            t = (spine[-1] - spine[-2]).normalized()
        else:
            t = (spine[i+1] - spine[i-1]).normalized()
        tangents.append(t)

    up0 = Vector((0, 0, 1)) if abs(tangents[0].z) < 0.9 else Vector((0, 1, 0))
    n_vec = tangents[0].cross(up0).normalized()
    b_vec = tangents[0].cross(n_vec).normalized()

    rings = []
    for i, p in enumerate(spine):
        if i > 0:
            t_prev, t_cur = tangents[i-1], tangents[i]
            axis = t_prev.cross(t_cur)
            if axis.length > 1e-6:
                angle = t_prev.angle(t_cur)
                rot = Matrix.Rotation(angle, 3, axis.normalized())
                n_vec = (rot @ n_vec).normalized()
                b_vec = t_cur.cross(n_vec).normalized()
        u = i / (len(spine) - 1)
        end_fade = min(1.0, min(u, 1.0 - u) / 0.025)
        phase = (i % 4) / 4.0 * 2.0 * math.pi
        r = base_r + rib_amp * math.sin(phase - math.pi * 0.5) * end_fade
        ring = []
        for j in range(segs):
            ang = 2.0 * math.pi * j / segs
            pt = p + (n_vec * math.cos(ang) + b_vec * math.sin(ang)) * r
            ring.append(bm.verts.new(pt))
        rings.append(ring)

    for i in range(len(rings) - 1):
        rA, rB = rings[i], rings[i+1]
        for j in range(segs):
            jn = (j + 1) % segs
            bm.faces.new((rA[j], rB[j], rB[jn], rA[jn]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    return spine, tangents

def add_curved_sight_bar(bm, x0, x1, TY, TZ, r_in, r_out, ang0, ang1, segs_ang=10):
    """Build a curved cylindrical arc bar hugging the tank contour (glTF X in [x0,x1], angle around X)."""
    # ang=0 is +Z, ang=pi/2 is +Y; for -Z side use ang around pi
    rings = []
    for k in range(segs_ang + 1):
        a = ang0 + (ang1 - ang0) * k / segs_ang
        ca, sa = math.cos(a), math.sin(a)
        v0 = bm.verts.new(g2b(x0, TY + r_in*sa,  TZ + r_in*ca))
        v1 = bm.verts.new(g2b(x1, TY + r_in*sa,  TZ + r_in*ca))
        v2 = bm.verts.new(g2b(x1, TY + r_out*sa, TZ + r_out*ca))
        v3 = bm.verts.new(g2b(x0, TY + r_out*sa, TZ + r_out*ca))
        rings.append((v0, v1, v2, v3))
    for k in range(segs_ang):
        a0, a1, a2, a3 = rings[k]
        b0, b1, b2, b3 = rings[k+1]
        bm.faces.new((a0, a1, b1, b0))
        bm.faces.new((a1, a2, b2, b1))
        bm.faces.new((a2, a3, b3, b2))
        bm.faces.new((a3, a0, b0, b3))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])

# ==============================================================================
# BUILD PLASMA TANK + SIPHON HOSE (under PlasmaTank)
# ==============================================================================
def build_plasma_tank(mats):
    objs_to_join = []

    TX, TY, TZ = -0.60, 0.76, 0.0
    TR = 0.185
    HALF_LEN = 0.215
    DOME_LEN = 0.125

    # 1. Tank Vessel Body + Domed End-Caps (frosted_steel)
    bm = bmesh.new()
    profile = []
    n_dome = 14
    for i in range(n_dome + 1):
        a = math.pi * 0.5 * i / n_dome
        x = TX - HALF_LEN - DOME_LEN * math.cos(a)
        r = TR * math.sin(a)
        profile.append((x, r))
    profile.append((TX - HALF_LEN + 0.012, TR))
    profile.append((TX + HALF_LEN - 0.012, TR))
    for i in range(n_dome + 1):
        a = math.pi * 0.5 * (1.0 - i / n_dome)
        x = TX + HALF_LEN + DOME_LEN * math.cos(a)
        r = TR * math.sin(a)
        profile.append((x, r))

    segs = 48
    rings = []
    for x, r in profile:
        if r < 1e-4:
            rings.append([bm.verts.new(g2b(x, TY, TZ))])
        else:
            ring = []
            for j in range(segs):
                ang = 2.0 * math.pi * j / segs
                y = TY + r * math.cos(ang)
                z = TZ + r * math.sin(ang)
                ring.append(bm.verts.new(g2b(x, y, z)))
            rings.append(ring)

    for i in range(len(rings) - 1):
        rA, rB = rings[i], rings[i+1]
        if len(rA) == 1 and len(rB) > 1:
            c = rA[0]
            for j in range(segs):
                bm.faces.new((c, rB[(j+1)%segs], rB[j]))
        elif len(rA) > 1 and len(rB) == 1:
            c = rB[0]
            for j in range(segs):
                bm.faces.new((rA[j], rA[(j+1)%segs], c))
        elif len(rA) > 1 and len(rB) > 1:
            for j in range(segs):
                jn = (j + 1) % segs
                bm.faces.new((rA[j], rA[jn], rB[jn], rB[j]))

    # Rear end-cap boss
    add_cylinder_between(bm, g2b(TX - HALF_LEN - DOME_LEN - 0.022, TY, TZ),
                         g2b(TX - HALF_LEN - DOME_LEN + 0.015, TY, TZ), 0.048, 0.056, segs=18)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs_to_join.append(make_obj("Tank_Body", bm, mats["frosted_steel"], split_angle=None))

    # 2. Structural Clamping Bands & Dome Flanges (tank_band - weathered blue-steel gunmetal)
    bm = bmesh.new()
    for bx, bw, br_add in [
        (TX - HALF_LEN - 0.005, 0.032, 0.015),
        (TX - 0.145, 0.024, 0.011),
        (TX + 0.145, 0.024, 0.011),
        (TX + HALF_LEN + 0.005, 0.032, 0.015),
    ]:
        add_cylinder_between(bm, g2b(bx - bw*0.5, TY, TZ), g2b(bx + bw*0.5, TY, TZ),
                             TR + br_add, TR + br_add, segs=44)
        n_riv = 14
        for k in range(n_riv):
            ang = 2.0 * math.pi * k / n_riv
            ny, nz = math.cos(ang), math.sin(ang)
            pos = g2b(bx, TY + (TR + br_add) * ny, TZ + (TR + br_add) * nz)
            nrm = g2b(0, ny, nz)
            add_hex_bolt(bm, pos, nrm, radius=0.0075, height=0.0085)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs_to_join.append(make_obj("Tank_Bands", bm, mats["tank_band"], split_angle=35.0))

    # 3. Curved Sight-Glass Armored Bezel, Saddle Mounts, Roof Clamps, & Lower Pipes (gunmetal)
    bm = bmesh.new()
    # Heavy steel saddle cradles down to Scavenger bed floor (Y=0.45)
    for sx in [TX - 0.145, TX + 0.145]:
        mat_s = Matrix.Translation(g2b(sx, 0.54, 0.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=mat_s @ Matrix.Diagonal((0.045, 0.34, 0.18, 1.0)))

    # Curved Sight-Glass Frame hugging the tank curvature on BOTH sides (+Z and -Z)!
    # Window angular span around cylinder axis: ±24 deg (~±0.075m in Y)
    wx_half = 0.132
    ang_span = math.radians(24.5)
    ang_bar = math.radians(4.8)
    r_in = TR - 0.004
    r_out = TR + 0.018
    for side_ang in (0.0, math.pi):
        # Top and bottom curved rails
        add_curved_sight_bar(bm, TX - wx_half - 0.014, TX + wx_half + 0.014, TY, TZ, r_in, r_out,
                             side_ang + ang_span, side_ang + ang_span + ang_bar, segs_ang=3)
        add_curved_sight_bar(bm, TX - wx_half - 0.014, TX + wx_half + 0.014, TY, TZ, r_in, r_out,
                             side_ang - ang_span - ang_bar, side_ang - ang_span, segs_ang=3)
        # 4 vertical curved posts/mullions (2 outer + 2 inner creating 3 crisp panes!)
        for mx, hw in [
            (TX - wx_half - 0.006, 0.009),
            (TX - wx_half / 3.0,   0.0065),
            (TX + wx_half / 3.0,   0.0065),
            (TX + wx_half + 0.006, 0.009),
        ]:
            add_curved_sight_bar(bm, mx - hw, mx + hw, TY, TZ, r_in, r_out,
                                 side_ang - ang_span - ang_bar, side_ang + ang_span + ang_bar, segs_ang=10)
        # Corner rivets on curved bezel
        for bx in (TX - wx_half - 0.006, TX, TX + wx_half + 0.006):
            for ba in (side_ang + ang_span + ang_bar*0.5, side_ang - ang_span - ang_bar*0.5):
                ca, sa = math.cos(ba), math.sin(ba)
                add_hex_bolt(bm, g2b(bx, TY + r_out*sa, TZ + r_out*ca), g2b(0, sa, ca), radius=0.006, height=0.007)

    # Cab Roof Clamps (2 heavy bolted brackets strapping the hose flush onto the Scavenger roof rack!)
    for rx, ry in [(-0.08, 0.948), (0.14, 0.948)]:
        m_base = Matrix.Translation(g2b(rx, ry - 0.014, 0.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=m_base @ Matrix.Diagonal((0.052, 0.125, 0.028, 1.0)))
        add_torus_ring(bm, g2b(rx, ry + 0.031, 0.0), g2b(1, 0, 0), 0.048, 0.0095, maj_segs=20, min_segs=8)

    # Lower side auxiliary drain/intake pipes
    for side in (1.0, -1.0):
        for px in (TX - 0.13, TX + 0.06):
            p_in = g2b(px, TY - 0.12, side * (TR * 0.65))
            p_out = g2b(px, TY - 0.19, side * (TR * 1.08))
            add_cylinder_between(bm, p_in, p_out, 0.018, 0.018, segs=12)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs_to_join.append(make_obj("Tank_Gunmetal", bm, mats["gunmetal"], split_angle=35.0))

    # 4. Aged Brass / Bronze Valves, Pressure Gauge Housing, Outlet Elbow, & Lower Collars
    bm = bmesh.new()
    gx, gy = TX - 0.09, TY + TR + 0.086
    add_cylinder_between(bm, g2b(gx, TY + TR - 0.01, 0), g2b(gx, gy - 0.038, 0), 0.014, 0.014, segs=12)
    add_cylinder_between(bm, g2b(gx, TY + TR + 0.008, 0), g2b(gx, TY + TR + 0.032, 0), 0.024, 0.024, segs=6)
    add_cylinder_between(bm, g2b(gx, gy, -0.020), g2b(gx, gy, 0.020), 0.046, 0.046, segs=24)
    add_torus_ring(bm, g2b(gx, gy, 0.018), g2b(0, 0, 1), 0.044, 0.006, maj_segs=24, min_segs=8)
    add_torus_ring(bm, g2b(gx, gy, -0.018), g2b(0, 0, 1), 0.044, 0.006, maj_segs=24, min_segs=8)

    # T-Valve / Stopcock Assembly
    vx = TX - 0.165
    add_cylinder_between(bm, g2b(vx, TY + TR - 0.01, 0), g2b(vx, TY + TR + 0.085, 0), 0.013, 0.013, segs=12)
    add_cylinder_between(bm, g2b(vx, TY + TR + 0.005, 0), g2b(vx, TY + TR + 0.028, 0), 0.022, 0.022, segs=6)
    add_cylinder_between(bm, g2b(vx - 0.028, TY + TR + 0.052, 0), g2b(vx + 0.028, TY + TR + 0.052, 0), 0.016, 0.016, segs=12)
    add_torus_ring(bm, g2b(vx, TY + TR + 0.089, 0), g2b(0, 1, 0), 0.038, 0.007, maj_segs=20, min_segs=8)
    for k in range(4):
        a = k * math.pi * 0.5
        add_cylinder_between(bm, g2b(vx, TY + TR + 0.089, 0),
                             g2b(vx + 0.038*math.cos(a), TY + TR + 0.089, 0.038*math.sin(a)), 0.005, 0.005, segs=8)

    # Front-Top Heavy Curved Bronze Outlet Elbow
    elbow_pts = [
        g2b(TX + HALF_LEN + 0.03, TY + 0.075, 0.0),
        g2b(TX + HALF_LEN + 0.06, TY + 0.145, 0.0),
        g2b(TX + HALF_LEN + 0.11, TY + 0.185, 0.0),
        g2b(TX + HALF_LEN + 0.16, TY + 0.195, 0.0),
    ]
    e_dense = eval_catmull_rom(elbow_pts, samples_per_seg=8)
    for i in range(len(e_dense) - 1):
        add_cylinder_between(bm, e_dense[i], e_dense[i+1], 0.050, 0.050, segs=18, cap=(i==0 or i==len(e_dense)-2))
    add_cylinder_between(bm, g2b(TX + HALF_LEN + 0.015, TY + 0.055, 0.0),
                         g2b(TX + HALF_LEN + 0.052, TY + 0.115, 0.0), 0.064, 0.062, segs=18)
    add_cylinder_between(bm, g2b(TX + HALF_LEN + 0.135, TY + 0.192, 0.0),
                         g2b(TX + HALF_LEN + 0.185, TY + 0.198, 0.0), 0.056, 0.056, segs=18)

    for side in (1.0, -1.0):
        for px in (TX - 0.13, TX + 0.06):
            p0 = g2b(px, TY - 0.135, side * (TR * 0.78))
            p1 = g2b(px, TY - 0.165, side * (TR * 0.94))
            add_cylinder_between(bm, p0, p1, 0.025, 0.025, segs=12)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs_to_join.append(make_obj("Tank_Brass", bm, mats["brass"], split_angle=38.0))

    # 5. Pressure Gauge Dial Faces (+Z and -Z with planar UVs)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for side in (1.0, -1.0):
        z_face = side * 0.021
        rad = 0.040
        n_seg = 24
        center_v = bm.verts.new(g2b(gx, gy, z_face))
        ring_v = []
        for k in range(n_seg):
            ang = 2.0 * math.pi * k / n_seg
            ring_v.append(bm.verts.new(g2b(gx + rad*math.cos(ang), gy + rad*math.sin(ang), z_face)))
        for k in range(n_seg):
            kn = (k + 1) % n_seg
            verts = (center_v, ring_v[k], ring_v[kn]) if side > 0 else (center_v, ring_v[kn], ring_v[k])
            f = bm.faces.new(verts)
            for l in f.loops:
                u = 0.5 + (l.vert.co.x - gx) / (2.0 * rad) * (1.0 if side > 0 else -1.0)
                v = 0.5 + (l.vert.co.z - gy) / (2.0 * rad)
                l[uv_layer].uv = (u, v)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs_to_join.append(make_obj("Tank_GaugeDial", bm, mats["gauge_dial"], split_angle=None))

    # 6. Armored Corrugated Siphon Hose (smoothly entering CaptureBell intake collar!)
    hose_ctrl = [
        g2b(TX + HALF_LEN + 0.16, TY + 0.195, 0.0),   # exits tank brass elbow
        g2b(-0.10, 0.980, 0.0),                       # cab roof rear
        g2b( 0.12, 0.980, 0.0),                       # cab roof front
        g2b( 0.29, 0.935, 0.0),                       # cab brow
        g2b( 0.45, 0.790, 0.0),                       # drops cleanly along boom
        g2b( 0.66, 0.665, 0.0),                       # rides tight above boom arm
        g2b( 0.87, 0.585, 0.0),                       # approaches bell wrist
        g2b( 1.04, 0.515, 0.0),                       # arches over bell
        g2b( 1.135, 0.425, 0.0),                      # curves vertically down
        g2b( 1.140, 0.345, 0.0),                      # straight into CaptureBell brass intake!
    ]
    bm = bmesh.new()
    spine, tangents = add_swept_corrugated_hose(bm, hose_ctrl, base_r=0.035, rib_amp=0.008, num_ribs=60, segs=18)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs_to_join.append(make_obj("Tank_SiphonHose", bm, mats["hose"], split_angle=None))

    # Machined brass reinforcement collars along hose
    bm = bmesh.new()
    for frac in (0.30, 0.64, 0.95):
        idx = int(frac * (len(spine) - 1))
        p = spine[idx]
        t = tangents[idx]
        add_cylinder_between(bm, p - t * 0.022, p + t * 0.022, 0.046, 0.046, segs=18)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs_to_join.append(make_obj("Tank_HoseCollars", bm, mats["brass"], split_angle=38.0))

    # Join static PlasmaTank parts
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs_to_join:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs_to_join[0]
    bpy.ops.object.join()
    tank_mesh_obj = bpy.context.active_object
    tank_mesh_obj.name = "PlasmaTankMesh"

    # 7. Separate PlasmaFluid mesh (exact child of PlasmaTank, local half-height = 0.071!)
    # Curved cylindrical core matching the curved sight glass window so it sits cleanly inside the bezel!
    bm = bmesh.new()
    # Build cylinder-segment box: glTF X in [-0.128, 0.128], Y in [-0.071, 0.071], Z in [-0.194, 0.194]
    # Curved outer Z faces at radius TR + 0.008 = 0.193 so they peek flush behind the curved mullions!
    n_y = 8
    y_vals = [-0.071 + 0.142 * k / n_y for k in range(n_y + 1)]
    r_fl = TR + 0.007
    for side in (1.0, -1.0):
        # Create curved front panel on +Z or -Z
        cols = []
        for x_end in (-0.128, 0.128):
            col = []
            for yv in y_vals:
                zv = side * math.sqrt(max(0.01, r_fl*r_fl - yv*yv))
                col.append(bm.verts.new(g2b(x_end, yv, zv)))
            cols.append(col)
        for k in range(n_y):
            v00, v01 = cols[0][k], cols[0][k+1]
            v10, v11 = cols[1][k], cols[1][k+1]
            if side > 0:
                bm.faces.new((v00, v10, v11, v01))
            else:
                bm.faces.new((v00, v01, v11, v10))
    # Also inner solid block so fill looks solid from oblique angles
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((0.254, 0.360, 0.142, 1.0)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    fluid_obj = make_obj("PlasmaFluid", bm, mats["plasma_fluid"], split_angle=None)
    fluid_obj.location = g2b(TX, TY, TZ)

    return tank_mesh_obj, fluid_obj

# ==============================================================================
# BUILD CAPTURE BELL (under CaptureBell)
# ==============================================================================
def build_capture_bell(mats):
    objs_to_join = []
    BX, BZ = 1.06, 0.0

    # 1. Main Bell Dome Body (bell_steel - lighter brushed weathered steel)
    bm = bmesh.new()
    bell_profile = [
        (0.115, 0.244),
        (0.135, 0.238),
        (0.165, 0.220),
        (0.205, 0.192),
        (0.245, 0.160),
        (0.278, 0.132),
        (0.300, 0.120),
        (0.305, 0.105),
        (0.305, 0.000),
    ]
    segs = 44
    rings = []
    for y, r in bell_profile:
        if r < 1e-4:
            rings.append([bm.verts.new(g2b(BX, y, BZ))])
        else:
            ring = []
            for j in range(segs):
                a = 2.0 * math.pi * j / segs
                ring.append(bm.verts.new(g2b(BX + r*math.cos(a), y, BZ + r*math.sin(a))))
            rings.append(ring)
    for i in range(len(rings) - 1):
        rA, rB = rings[i], rings[i+1]
        if len(rB) == 1:
            c = rB[0]
            for j in range(segs):
                bm.faces.new((rA[j], rA[(j+1)%segs], c))
        else:
            for j in range(segs):
                jn = (j + 1) % segs
                bm.faces.new((rA[j], rA[jn], rB[jn], rB[j]))
    inner_bot, inner_top = [], []
    for j in range(segs):
        a = 2.0 * math.pi * j / segs
        inner_bot.append(bm.verts.new(g2b(BX + 0.215*math.cos(a), 0.115, BZ + 0.215*math.sin(a))))
        inner_top.append(bm.verts.new(g2b(BX + 0.120*math.cos(a), 0.240, BZ + 0.120*math.sin(a))))
    for j in range(segs):
        jn = (j + 1) % segs
        bm.faces.new((rings[0][j], inner_bot[j], inner_bot[jn], rings[0][jn]))
        bm.faces.new((inner_bot[j], inner_top[j], inner_top[jn], inner_bot[jn]))
    bm.faces.new(inner_top[::-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs_to_join.append(make_obj("Bell_Body", bm, mats["bell_steel"], split_angle=42.0))

    # 2. Heavy Flanged Skirt, Stepped Collar, 8 Bolted Gusset Straps, & Crisp Arm Knuckle (gunmetal)
    bm = bmesh.new()
    # Heavy stepped lower flange ring
    add_cylinder_between(bm, g2b(BX, 0.106, BZ), g2b(BX, 0.144, BZ), 0.274, 0.270, segs=44)
    # Recessed lower dark armor collar above glow ring
    add_cylinder_between(bm, g2b(BX, 0.092, BZ), g2b(BX, 0.108, BZ), 0.256, 0.262, segs=44)
    # Upper stepped collar turret
    add_cylinder_between(bm, g2b(BX, 0.295, BZ), g2b(BX, 0.345, BZ), 0.132, 0.126, segs=36)
    add_cylinder_between(bm, g2b(BX, 0.342, BZ), g2b(BX, 0.388, BZ), 0.104, 0.098, segs=32)
    add_torus_ring(bm, g2b(BX, 0.296, BZ), g2b(0, 1, 0), 0.124, 0.013, maj_segs=36, min_segs=10)

    # Crisp Articulated Arm Knuckle with flanged mounting boss & end-caps
    add_cylinder_between(bm, g2b(BX - 0.132, 0.352, BZ), g2b(BX - 0.015, 0.352, BZ), 0.046, 0.052, segs=20)
    add_cylinder_between(bm, g2b(BX - 0.125, 0.352, BZ - 0.064), g2b(BX - 0.125, 0.352, BZ + 0.064), 0.044, 0.044, segs=20)
    add_cylinder_between(bm, g2b(BX - 0.125, 0.352, BZ - 0.072), g2b(BX - 0.125, 0.352, BZ + 0.072), 0.024, 0.024, segs=12)

    # 8 Heavy Bolted Industrial Gusset Straps around the Bell Dome
    n_ribs = 8
    for k in range(n_ribs):
        ang = 2.0 * math.pi * k / n_ribs + math.pi / 8.0
        ca, sa = math.cos(ang), math.sin(ang)
        rib_pts = [
            (0.256, 0.118),
            (0.280, 0.118),
            (0.280, 0.156),
            (0.240, 0.175),
            (0.184, 0.246),
            (0.142, 0.305),
            (0.116, 0.305),
            (0.156, 0.232),
        ]
        hw = 0.017
        tx, tz = -sa, ca
        front_v, back_v = [], []
        for r_pt, y_pt in rib_pts:
            cx_ = BX + r_pt * ca
            cz_ = BZ + r_pt * sa
            front_v.append(bm.verts.new(g2b(cx_ + tx*hw, y_pt, cz_ + tz*hw)))
            back_v.append(bm.verts.new(g2b(cx_ - tx*hw, y_pt, cz_ - tz*hw)))
        bm.faces.new(front_v)
        bm.faces.new(back_v[::-1])
        for i in range(len(rib_pts)):
            in_ = (i + 1) % len(rib_pts)
            bm.faces.new((front_v[i], back_v[i], back_v[in_], front_v[in_]))

        add_hex_bolt(bm, g2b(BX + 0.264*ca, 0.156, BZ + 0.264*sa), g2b(0, 1, 0), radius=0.010, height=0.012)
        add_hex_bolt(bm, g2b(BX + 0.138*ca, 0.312, BZ + 0.138*sa), g2b(ca, 0.4, sa), radius=0.009, height=0.010)

    # 8 flange bolts between ribs
    for k in range(n_ribs):
        ang = 2.0 * math.pi * k / n_ribs
        ca, sa = math.cos(ang), math.sin(ang)
        add_hex_bolt(bm, g2b(BX + 0.252*ca, 0.144, BZ + 0.252*sa), g2b(0, 1, 0), radius=0.009, height=0.010)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs_to_join.append(make_obj("Bell_Gunmetal", bm, mats["gunmetal"], split_angle=35.0))

    # 3. Seamless Brass Side Intake Elbow (aligned directly with hose termination at X=1.14, Y=0.345)
    bm = bmesh.new()
    add_cylinder_between(bm, g2b(BX + 0.02, 0.318, BZ), g2b(1.140, 0.322, BZ), 0.046, 0.046, segs=18)
    add_cylinder_between(bm, g2b(1.140, 0.315, BZ), g2b(1.140, 0.375, BZ), 0.050, 0.054, segs=20)
    add_torus_ring(bm, g2b(1.140, 0.362, BZ), g2b(0, 1, 0), 0.052, 0.009, maj_segs=20, min_segs=8)
    for k in range(6):
        ang = 2.0 * math.pi * k / 6
        add_hex_bolt(bm, g2b(BX + 0.104*math.cos(ang), 0.388, BZ + 0.104*math.sin(ang)),
                     g2b(0, 1, 0), radius=0.008, height=0.009)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs_to_join.append(make_obj("Bell_Brass", bm, mats["brass"], split_angle=35.0))

    # 4. Luminous Electric-Cyan Plasma Intake Ring & Core (visibly glowing right under bell lip!)
    bm = bmesh.new()
    # Vivid electric-cyan intake ring peeking cleanly beneath the dark bell flange
    add_torus_ring(bm, g2b(BX, 0.084, BZ), g2b(0, 1, 0), 0.243, 0.013, maj_segs=44, min_segs=12)
    # Inner glowing plasma siphon vortex disc
    add_cylinder_between(bm, g2b(BX, 0.080, BZ), g2b(BX, 0.112, BZ), 0.232, 0.195, segs=36)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    objs_to_join.append(make_obj("Bell_Glow", bm, mats["plasma_glow"], split_angle=None))

    bpy.ops.object.select_all(action='DESELECT')
    for o in objs_to_join:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs_to_join[0]
    bpy.ops.object.join()
    bell_mesh_obj = bpy.context.active_object
    bell_mesh_obj.name = "CaptureBellMesh"
    return bell_mesh_obj

# ==============================================================================
# UV UNWRAP & 2K CYCLES PBR BAKE (with size-optimized glTF textures <= 4 MB!)
# ==============================================================================
def unwrap_smart(obj, island_margin=0.008):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    uv = obj.data.uv_layers.get("BakeUV") or obj.data.uv_layers.new(name="BakeUV")
    obj.data.uv_layers.active = uv
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=island_margin, area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode='OBJECT')

def bake_object_pbr(obj, prefix, res=2048, aux_res=1024):
    """Bake crisp BaseColor (res, JPEG q=92), ORM (aux_res, PNG), Normal (aux_res, PNG), Emissive (aux_res, JPEG q=90)."""
    scene = bpy.context.scene
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    bake_uv = obj.data.uv_layers["BakeUV"]
    bake_uv.active = True
    bake_uv.active_render = False
    if "UVMap" in obj.data.uv_layers:
        obj.data.uv_layers["UVMap"].active_render = True
    else:
        bake_uv.active_render = True

    def make_bake_img(name, r, is_data=False):
        img = bpy.data.images.new(name, width=r, height=r, alpha=False)
        img.colorspace_settings.name = 'Non-Color' if is_data else 'sRGB'
        return img

    def set_target_image(img):
        for mat in obj.data.materials:
            if not mat or not mat.use_nodes:
                continue
            nt = mat.node_tree
            node = nt.nodes.get("__BAKE_TARGET__") or nt.nodes.new("ShaderNodeTexImage")
            node.name = "__BAKE_TARGET__"
            node.image = img
            for n in nt.nodes:
                n.select = False
            node.select = True
            nt.nodes.active = node

    # 1. Base Color
    img_col = make_bake_img(f"{prefix}_col", res, is_data=False)
    set_target_image(img_col)
    scene.render.bake.use_pass_direct = False
    scene.render.bake.use_pass_indirect = False
    scene.render.bake.use_pass_color = True
    scene.render.bake.margin = 8
    scene.cycles.samples = 16
    bpy.ops.object.bake(type='DIFFUSE')
    col_raw = os.path.join(TEX_DIR, f"{prefix}_basecolor_raw.png")
    img_col.filepath_raw = col_raw
    img_col.file_format = 'PNG'
    img_col.save()

    # 2. Roughness
    img_rgh = make_bake_img(f"{prefix}_rgh", aux_res, is_data=True)
    set_target_image(img_rgh)
    scene.cycles.samples = 8
    bpy.ops.object.bake(type='ROUGHNESS')
    rgh_path = os.path.join(TEX_DIR, f"{prefix}_roughness.png")
    img_rgh.filepath_raw = rgh_path
    img_rgh.file_format = 'PNG'
    img_rgh.save()

    # 3. AO
    img_ao = make_bake_img(f"{prefix}_ao", aux_res, is_data=True)
    set_target_image(img_ao)
    scene.cycles.samples = 24
    bpy.ops.object.bake(type='AO')
    ao_path = os.path.join(TEX_DIR, f"{prefix}_ao.png")
    img_ao.filepath_raw = ao_path
    img_ao.file_format = 'PNG'
    img_ao.save()

    # 4. Normal
    img_nrm = make_bake_img(f"{prefix}_nrm", aux_res, is_data=True)
    set_target_image(img_nrm)
    scene.cycles.samples = 8
    bpy.ops.object.bake(type='NORMAL')
    nrm_path = os.path.join(TEX_DIR, f"{prefix}_normal.png")
    img_nrm.filepath_raw = nrm_path
    img_nrm.file_format = 'PNG'
    img_nrm.save()

    # 5. Emissive
    img_emi = make_bake_img(f"{prefix}_emi", aux_res, is_data=False)
    set_target_image(img_emi)
    scene.cycles.samples = 8
    bpy.ops.object.bake(type='EMIT')
    emi_raw = os.path.join(TEX_DIR, f"{prefix}_emissive_raw.png")
    img_emi.filepath_raw = emi_raw
    img_emi.file_format = 'PNG'
    img_emi.save()

    # 6. Metallic
    saved_links = []
    for mat in obj.data.materials:
        if not mat or not mat.use_nodes:
            continue
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        out = next((n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'), None)
        if not bsdf or not out:
            continue
        emi_node = nt.nodes.new("ShaderNodeEmission")
        emi_node.name = "__TMP_MET_EMI__"
        met_in = bsdf.inputs["Metallic"]
        if met_in.is_linked:
            nt.links.new(met_in.links[0].from_socket, emi_node.inputs["Color"])
        else:
            v = met_in.default_value
            emi_node.inputs["Color"].default_value = (v, v, v, 1.0)
        old_link = out.inputs["Surface"].links[0].from_socket
        saved_links.append((nt, out, old_link, emi_node))
        nt.links.new(emi_node.outputs["Emission"], out.inputs["Surface"])

    img_met = make_bake_img(f"{prefix}_met", aux_res, is_data=True)
    set_target_image(img_met)
    scene.cycles.samples = 4
    bpy.ops.object.bake(type='EMIT')
    met_path = os.path.join(TEX_DIR, f"{prefix}_metallic.png")
    img_met.filepath_raw = met_path
    img_met.file_format = 'PNG'
    img_met.save()

    for nt, out, old_link, emi_node in saved_links:
        nt.links.new(old_link, out.inputs["Surface"])
        nt.nodes.remove(emi_node)

    # Pack AO (R), Roughness (G), Metallic (B) into compact ORM PNG
    ao_img = Image.open(ao_path).convert("L")
    rgh_img = Image.open(rgh_path).convert("L")
    met_img = Image.open(met_path).convert("L")
    orm_arr = np.stack([np.array(ao_img), np.array(rgh_img), np.array(met_img)], axis=-1)
    orm_path = os.path.join(TEX_DIR, f"{prefix}_orm.png")
    Image.fromarray(orm_arr, mode="RGB").save(orm_path, optimize=True)

    # Blend subtle AO into BaseColor and save as crisp JPEG q=92
    col_arr = np.array(Image.open(col_raw).convert("RGB"), dtype=np.float32)
    ao_up = np.array(ao_img.resize((res, res), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    col_arr = np.clip(col_arr * (0.78 + 0.22 * ao_up[..., None]), 0, 255).astype(np.uint8)
    col_jpg = os.path.join(TEX_DIR, f"{prefix}_basecolor.jpg")
    Image.fromarray(col_arr, mode="RGB").save(col_jpg, quality=92, subsampling=0)

    # Emissive check & JPEG save
    emi_arr = np.array(Image.open(emi_raw).convert("RGB"), dtype=np.uint8)
    has_emissive = int(emi_arr.max()) > 5
    emi_jpg = os.path.join(TEX_DIR, f"{prefix}_emissive.jpg")
    if has_emissive:
        Image.fromarray(emi_arr, mode="RGB").save(emi_jpg, quality=90)

    # Optimize Normal PNG
    Image.open(nrm_path).convert("RGB").save(nrm_path, optimize=True)

    # Replace materials with single clean glTF PBR material using BakeUV
    for uv_name in list(obj.data.uv_layers.keys()):
        if uv_name != "BakeUV":
            obj.data.uv_layers.remove(obj.data.uv_layers[uv_name])
    obj.data.uv_layers["BakeUV"].name = "UVMap"

    mat = bpy.data.materials.new(f"Mat_{prefix}_Baked")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    t_col = nt.nodes.new("ShaderNodeTexImage")
    t_col.image = bpy.data.images.load(col_jpg)
    t_col.image.colorspace_settings.name = 'sRGB'
    nt.links.new(t_col.outputs["Color"], bsdf.inputs["Base Color"])

    t_orm = nt.nodes.new("ShaderNodeTexImage")
    t_orm.image = bpy.data.images.load(orm_path)
    t_orm.image.colorspace_settings.name = 'Non-Color'
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    gltf_grp = bpy.data.node_groups.get("glTF Material Output")
    if gltf_grp is None:
        gltf_grp = bpy.data.node_groups.new("glTF Material Output", 'ShaderNodeTree')
        gltf_grp.interface.new_socket("Occlusion", in_out='INPUT', socket_type='NodeSocketFloat')
    g_node = nt.nodes.new("ShaderNodeGroup")
    g_node.node_tree = gltf_grp
    nt.links.new(sep.outputs["Red"], g_node.inputs["Occlusion"])

    t_nrm = nt.nodes.new("ShaderNodeTexImage")
    t_nrm.image = bpy.data.images.load(nrm_path)
    t_nrm.image.colorspace_settings.name = 'Non-Color'
    nrm_map = nt.nodes.new("ShaderNodeNormalMap")
    nrm_map.inputs["Strength"].default_value = 0.85
    nt.links.new(t_nrm.outputs["Color"], nrm_map.inputs["Color"])
    nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

    if has_emissive:
        t_emi = nt.nodes.new("ShaderNodeTexImage")
        t_emi.image = bpy.data.images.load(emi_jpg)
        t_emi.image.colorspace_settings.name = 'sRGB'
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 2.0

    obj.data.materials.clear()
    obj.data.materials.append(mat)
    print(f"Baked {prefix} (base={res}, aux={aux_res}, has_emissive={has_emissive})")

def main():
    clear_scene()
    ensure_cycles()
    mats = build_materials()

    tank_mesh, fluid_mesh = build_plasma_tank(mats)
    bell_mesh = build_capture_bell(mats)

    unwrap_smart(tank_mesh, island_margin=0.008)
    unwrap_smart(bell_mesh, island_margin=0.010)

    bake_object_pbr(tank_mesh, "plasma_tank", res=2048, aux_res=1024)
    bake_object_pbr(bell_mesh, "capture_bell", res=1024, aux_res=1024)

    tank_empty = bpy.data.objects.new("PlasmaTank", None)
    bpy.context.scene.collection.objects.link(tank_empty)
    tank_mesh.parent = tank_empty
    fluid_mesh.parent = tank_empty

    bell_empty = bpy.data.objects.new("CaptureBell", None)
    bpy.context.scene.collection.objects.link(bell_empty)
    bell_mesh.parent = bell_empty

    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format='GLB',
        export_yup=True,
        export_apply=False,
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
        export_image_format='AUTO',
        export_jpeg_quality=92,
    )
    print("EXPORTED:", OUT_GLB, "SIZE:", os.path.getsize(OUT_GLB))

if __name__ == "__main__":
    main()
