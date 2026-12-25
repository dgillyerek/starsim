import bpy
import bmesh
import math
import os
import sys
import random
import struct
from mathutils import Vector, Matrix, Euler

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT_GLB = "/workspace/xenovir-hq-match/work/iter7.glb"
TEX_DIR = "/workspace/xenovir-hq-match/work/tex_v7"
BAKE_RES = 1024
ORB_RES = 1024
BAKE_SAMPLES = 10

for i, a in enumerate(argv):
    if a == "--out" and i + 1 < len(argv):
        OUT_GLB = argv[i + 1]
    elif a == "--tex-dir" and i + 1 < len(argv):
        TEX_DIR = argv[i + 1]
    elif a == "--res" and i + 1 < len(argv):
        BAKE_RES = int(argv[i + 1])
    elif a == "--orb-res" and i + 1 < len(argv):
        ORB_RES = int(argv[i + 1])
    elif a == "--samples" and i + 1 < len(argv):
        BAKE_SAMPLES = int(argv[i + 1])

os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(TEX_DIR, exist_ok=True)
random.seed(42)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = BAKE_SAMPLES
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 2

root = bpy.data.objects.new("xenovir_hq_brood_ark", None)
scene.collection.objects.link(root)

def new_mesh_obj(name, bm, mat):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.parent = root
    if mat is not None:
        obj.data.materials.append(mat)
    return obj

def catmull_rom(pts, n_per_seg=8):
    if len(pts) < 2:
        return list(pts)
    ext = [pts[0] + (pts[0] - pts[1])] + list(pts) + [pts[-1] + (pts[-1] - pts[-2])]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        steps = n_per_seg if i < len(ext) - 3 else n_per_seg + 1
        for s in range(steps):
            t = s / float(n_per_seg)
            t2 = t * t
            t3 = t2 * t
            p = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            out.append(p)
    return out

def add_tube_to_bm(bm, pts, radii, sides=8, cap_start=True, cap_end=True, flatten_z=1.0, ridge_amp=0.0):
    n = len(pts)
    if n < 2:
        return
    rings = []
    prev_nrm = None
    for i in range(n):
        p = pts[i]
        if i == 0:
            tang = (pts[1] - pts[0]).normalized()
        elif i == n - 1:
            tang = (pts[-1] - pts[-2]).normalized()
        else:
            tang = (pts[i + 1] - pts[i - 1]).normalized()
        if tang.length < 1e-6:
            tang = Vector((0, 0, 1))
        if prev_nrm is None:
            up = Vector((0, 0, 1)) if abs(tang.z) < 0.92 else Vector((1, 0, 0))
            nrm = tang.cross(up).normalized()
        else:
            nrm = (prev_nrm - tang * prev_nrm.dot(tang))
            if nrm.length < 1e-6:
                up = Vector((0, 0, 1)) if abs(tang.z) < 0.92 else Vector((1, 0, 0))
                nrm = tang.cross(up).normalized()
            else:
                nrm.normalize()
        prev_nrm = nrm
        binrm = tang.cross(nrm).normalized()
        r = radii[i]
        ring = []
        for s in range(sides):
            ang = 2.0 * math.pi * s / sides
            ca, sa = math.cos(ang), math.sin(ang)
            rad_mod = 1.0 + ridge_amp * math.cos(3.0 * ang)
            offset = (nrm * ca + binrm * (sa * flatten_z)) * (r * rad_mod)
            ring.append(bm.verts.new(p + offset))
        rings.append(ring)

    for i in range(n - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(sides):
            sn = (s + 1) % sides
            try:
                bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            except ValueError:
                pass
    if cap_start:
        try:
            bm.faces.new(list(reversed(rings[0])))
        except ValueError:
            pass
    if cap_end:
        try:
            bm.faces.new(rings[-1])
        except ValueError:
            pass

ORGANIC_MATS = []
ORB_MATS = []

def make_chitin_mat():
    mat = bpy.data.materials.new("Mat_Chitin")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    texcoord = nt.nodes.new('ShaderNodeTexCoord')
    geom = nt.nodes.new('ShaderNodeNewGeometry')
    ao = nt.nodes.new('ShaderNodeAmbientOcclusion')
    ao.samples = 16
    ao.inputs['Distance'].default_value = 0.25

    mapping = nt.nodes.new('ShaderNodeMapping')
    mapping.inputs['Scale'].default_value = (24.0, 24.0, 3.0)
    nt.links.new(texcoord.outputs['Object'], mapping.inputs['Vector'])

    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 5.0
    noise.inputs['Detail'].default_value = 10.0
    noise.inputs['Roughness'].default_value = 0.68
    nt.links.new(mapping.outputs['Vector'], noise.inputs['Vector'])

    noise2 = nt.nodes.new('ShaderNodeTexNoise')
    noise2.inputs['Scale'].default_value = 6.5
    noise2.inputs['Detail'].default_value = 5.0
    nt.links.new(texcoord.outputs['Object'], noise2.inputs['Vector'])

    ramp_pt = nt.nodes.new('ShaderNodeValToRGB')
    ramp_pt.color_ramp.elements[0].position = 0.49
    ramp_pt.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp_pt.color_ramp.elements[1].position = 0.585
    ramp_pt.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(geom.outputs['Pointiness'], ramp_pt.inputs['Fac'])

    mix_base = nt.nodes.new('ShaderNodeMix')
    mix_base.data_type = 'RGBA'
    mix_base.inputs['A'].default_value = (0.016, 0.011, 0.022, 1.0)
    mix_base.inputs['B'].default_value = (0.052, 0.036, 0.056, 1.0)
    nt.links.new(noise2.outputs['Fac'], mix_base.inputs['Factor'])

    mix_edge = nt.nodes.new('ShaderNodeMix')
    mix_edge.data_type = 'RGBA'
    mix_edge.inputs['B'].default_value = (0.200, 0.148, 0.188, 1.0)
    nt.links.new(ramp_pt.outputs['Color'], mix_edge.inputs['Factor'])
    nt.links.new(mix_base.outputs['Result'], mix_edge.inputs['A'])

    ao_pow = nt.nodes.new('ShaderNodeMapRange')
    ao_pow.inputs['From Min'].default_value = 0.10
    ao_pow.inputs['From Max'].default_value = 1.0
    ao_pow.inputs['To Min'].default_value = 0.15
    ao_pow.inputs['To Max'].default_value = 1.0
    nt.links.new(ao.outputs['AO'], ao_pow.inputs['Value'])

    col_final = nt.nodes.new('ShaderNodeMix')
    col_final.name = "COL_OUT"
    col_final.data_type = 'RGBA'
    col_final.blend_type = 'MULTIPLY'
    col_final.inputs['Factor'].default_value = 1.0
    nt.links.new(mix_edge.outputs['Result'], col_final.inputs['A'])
    nt.links.new(ao_pow.outputs['Result'], col_final.inputs['B'])
    nt.links.new(col_final.outputs['Result'], bsdf.inputs['Base Color'])

    rough_out = nt.nodes.new('ShaderNodeMapRange')
    rough_out.name = "ROUGH_OUT"
    rough_out.inputs['From Min'].default_value = 0.2
    rough_out.inputs['From Max'].default_value = 0.8
    rough_out.inputs['To Min'].default_value = 0.24
    rough_out.inputs['To Max'].default_value = 0.46
    nt.links.new(noise.outputs['Fac'], rough_out.inputs['Value'])
    nt.links.new(rough_out.outputs['Result'], bsdf.inputs['Roughness'])

    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.65
    bump.inputs['Distance'].default_value = 0.012
    nt.links.new(noise.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])

    mat['_col_node'] = "COL_OUT"
    mat['_col_sock'] = "Result"
    mat['_rough_node'] = "ROUGH_OUT"
    mat['_rough_sock'] = "Result"
    mat['_metal_val'] = 0.08
    mat['_emit_node'] = None
    ORGANIC_MATS.append(mat)
    return mat

def make_sinew_mat():
    mat = bpy.data.materials.new("Mat_Sinew")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    texcoord = nt.nodes.new('ShaderNodeTexCoord')
    ao = nt.nodes.new('ShaderNodeAmbientOcclusion')
    ao.samples = 16
    ao.inputs['Distance'].default_value = 0.16

    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 16.0
    noise.inputs['Detail'].default_value = 7.0
    nt.links.new(texcoord.outputs['Object'], noise.inputs['Vector'])

    mix_base = nt.nodes.new('ShaderNodeMix')
    mix_base.data_type = 'RGBA'
    mix_base.inputs['A'].default_value = (0.115, 0.068, 0.082, 1.0)
    mix_base.inputs['B'].default_value = (0.345, 0.248, 0.262, 1.0)
    nt.links.new(noise.outputs['Fac'], mix_base.inputs['Factor'])

    ao_map = nt.nodes.new('ShaderNodeMapRange')
    ao_map.inputs['From Min'].default_value = 0.10
    ao_map.inputs['From Max'].default_value = 1.0
    ao_map.inputs['To Min'].default_value = 0.18
    ao_map.inputs['To Max'].default_value = 1.0
    nt.links.new(ao.outputs['AO'], ao_map.inputs['Value'])

    col_final = nt.nodes.new('ShaderNodeMix')
    col_final.name = "COL_OUT"
    col_final.data_type = 'RGBA'
    col_final.blend_type = 'MULTIPLY'
    col_final.inputs['Factor'].default_value = 1.0
    nt.links.new(mix_base.outputs['Result'], col_final.inputs['A'])
    nt.links.new(ao_map.outputs['Result'], col_final.inputs['B'])
    nt.links.new(col_final.outputs['Result'], bsdf.inputs['Base Color'])

    rough_out = nt.nodes.new('ShaderNodeMapRange')
    rough_out.name = "ROUGH_OUT"
    rough_out.inputs['To Min'].default_value = 0.20
    rough_out.inputs['To Max'].default_value = 0.36
    nt.links.new(noise.outputs['Fac'], rough_out.inputs['Value'])
    nt.links.new(rough_out.outputs['Result'], bsdf.inputs['Roughness'])

    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.36
    bump.inputs['Distance'].default_value = 0.008
    nt.links.new(noise.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])

    mat['_col_node'] = "COL_OUT"
    mat['_col_sock'] = "Result"
    mat['_rough_node'] = "ROUGH_OUT"
    mat['_rough_sock'] = "Result"
    mat['_metal_val'] = 0.02
    mat['_emit_node'] = None
    ORGANIC_MATS.append(mat)
    return mat

def make_membrane_mat():
    mat = bpy.data.materials.new("Mat_Membrane")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    texcoord = nt.nodes.new('ShaderNodeTexCoord')
    ao = nt.nodes.new('ShaderNodeAmbientOcclusion')
    ao.samples = 16
    ao.inputs['Distance'].default_value = 0.20

    vor = nt.nodes.new('ShaderNodeTexVoronoi')
    vor.feature = 'F1'
    vor.inputs['Scale'].default_value = 10.0
    nt.links.new(texcoord.outputs['Object'], vor.inputs['Vector'])

    pocket = nt.nodes.new('ShaderNodeMapRange')
    pocket.interpolation_type = 'SMOOTHSTEP'
    pocket.inputs['From Min'].default_value = 0.16
    pocket.inputs['From Max'].default_value = 0.56
    pocket.inputs['To Min'].default_value = 0.0
    pocket.inputs['To Max'].default_value = 1.0
    nt.links.new(vor.outputs['Distance'], pocket.inputs['Value'])

    mix_base = nt.nodes.new('ShaderNodeMix')
    mix_base.data_type = 'RGBA'
    mix_base.inputs['A'].default_value = (0.032, 0.030, 0.044, 1.0)
    mix_base.inputs['B'].default_value = (0.190, 0.205, 0.238, 1.0)
    nt.links.new(pocket.outputs['Result'], mix_base.inputs['Factor'])

    ao_map = nt.nodes.new('ShaderNodeMapRange')
    ao_map.inputs['From Min'].default_value = 0.10
    ao_map.inputs['From Max'].default_value = 1.0
    ao_map.inputs['To Min'].default_value = 0.20
    ao_map.inputs['To Max'].default_value = 1.0
    nt.links.new(ao.outputs['AO'], ao_map.inputs['Value'])

    col_final = nt.nodes.new('ShaderNodeMix')
    col_final.name = "COL_OUT"
    col_final.data_type = 'RGBA'
    col_final.blend_type = 'MULTIPLY'
    col_final.inputs['Factor'].default_value = 1.0
    nt.links.new(mix_base.outputs['Result'], col_final.inputs['A'])
    nt.links.new(ao_map.outputs['Result'], col_final.inputs['B'])
    nt.links.new(col_final.outputs['Result'], bsdf.inputs['Base Color'])

    rough_out = nt.nodes.new('ShaderNodeMapRange')
    rough_out.name = "ROUGH_OUT"
    rough_out.inputs['To Min'].default_value = 0.14
    rough_out.inputs['To Max'].default_value = 0.30
    nt.links.new(pocket.outputs['Result'], rough_out.inputs['Value'])
    nt.links.new(rough_out.outputs['Result'], bsdf.inputs['Roughness'])

    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.26
    bump.inputs['Distance'].default_value = 0.008
    nt.links.new(pocket.outputs['Result'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])

    mat['_col_node'] = "COL_OUT"
    mat['_col_sock'] = "Result"
    mat['_rough_node'] = "ROUGH_OUT"
    mat['_rough_sock'] = "Result"
    mat['_metal_val'] = 0.0
    mat['_emit_node'] = None
    ORGANIC_MATS.append(mat)
    return mat

def make_root_mat():
    mat = bpy.data.materials.new("Mat_Roots")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    texcoord = nt.nodes.new('ShaderNodeTexCoord')
    geom = nt.nodes.new('ShaderNodeNewGeometry')
    ao = nt.nodes.new('ShaderNodeAmbientOcclusion')
    ao.samples = 16
    ao.inputs['Distance'].default_value = 0.16

    noise = nt.nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 18.0
    noise.inputs['Detail'].default_value = 8.0
    nt.links.new(texcoord.outputs['Object'], noise.inputs['Vector'])

    sep_nrm = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(geom.outputs['Normal'], sep_nrm.inputs['Vector'])
    up_fac = nt.nodes.new('ShaderNodeMapRange')
    up_fac.interpolation_type = 'SMOOTHSTEP'
    up_fac.inputs['From Min'].default_value = 0.22
    up_fac.inputs['From Max'].default_value = 0.90
    up_fac.inputs['To Min'].default_value = 0.0
    up_fac.inputs['To Max'].default_value = 1.0
    nt.links.new(sep_nrm.outputs['Z'], up_fac.inputs['Value'])

    mix_base = nt.nodes.new('ShaderNodeMix')
    mix_base.data_type = 'RGBA'
    mix_base.inputs['A'].default_value = (0.018, 0.013, 0.018, 1.0)
    mix_base.inputs['B'].default_value = (0.052, 0.038, 0.044, 1.0)
    nt.links.new(noise.outputs['Fac'], mix_base.inputs['Factor'])

    mix_top = nt.nodes.new('ShaderNodeMix')
    mix_top.data_type = 'RGBA'
    mix_top.inputs['B'].default_value = (0.085, 0.064, 0.072, 1.0)
    nt.links.new(up_fac.outputs['Result'], mix_top.inputs['Factor'])
    nt.links.new(mix_base.outputs['Result'], mix_top.inputs['A'])

    ao_map = nt.nodes.new('ShaderNodeMapRange')
    ao_map.inputs['From Min'].default_value = 0.08
    ao_map.inputs['From Max'].default_value = 1.0
    ao_map.inputs['To Min'].default_value = 0.24
    ao_map.inputs['To Max'].default_value = 1.0
    nt.links.new(ao.outputs['AO'], ao_map.inputs['Value'])

    col_final = nt.nodes.new('ShaderNodeMix')
    col_final.name = "COL_OUT"
    col_final.data_type = 'RGBA'
    col_final.blend_type = 'MULTIPLY'
    col_final.inputs['Factor'].default_value = 1.0
    nt.links.new(mix_top.outputs['Result'], col_final.inputs['A'])
    nt.links.new(ao_map.outputs['Result'], col_final.inputs['B'])
    nt.links.new(col_final.outputs['Result'], bsdf.inputs['Base Color'])

    rough_out = nt.nodes.new('ShaderNodeMapRange')
    rough_out.name = "ROUGH_OUT"
    rough_out.inputs['To Min'].default_value = 0.34
    rough_out.inputs['To Max'].default_value = 0.58
    nt.links.new(noise.outputs['Fac'], rough_out.inputs['Value'])
    nt.links.new(rough_out.outputs['Result'], bsdf.inputs['Roughness'])

    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.45
    bump.inputs['Distance'].default_value = 0.008
    nt.links.new(noise.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])

    mat['_col_node'] = "COL_OUT"
    mat['_col_sock'] = "Result"
    mat['_rough_node'] = "ROUGH_OUT"
    mat['_rough_sock'] = "Result"
    mat['_metal_val'] = 0.02
    mat['_emit_node'] = None
    ORGANIC_MATS.append(mat)
    return mat

def make_root_vein_mat():
    mat = bpy.data.materials.new("Mat_RootVein")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    col = nt.nodes.new('ShaderNodeRGB')
    col.name = "COL_OUT"
    col.outputs['Color'].default_value = (0.03, 0.56, 0.74, 1.0)
    nt.links.new(col.outputs['Color'], bsdf.inputs['Base Color'])

    rough = nt.nodes.new('ShaderNodeValue')
    rough.name = "ROUGH_OUT"
    rough.outputs['Value'].default_value = 0.22
    nt.links.new(rough.outputs['Value'], bsdf.inputs['Roughness'])

    emit_col = nt.nodes.new('ShaderNodeRGB')
    emit_col.name = "EMIT_OUT"
    emit_col.outputs['Color'].default_value = (0.04, 0.80, 0.96, 1.0)

    mat['_col_node'] = "COL_OUT"
    mat['_col_sock'] = "Color"
    mat['_rough_node'] = "ROUGH_OUT"
    mat['_rough_sock'] = "Value"
    mat['_metal_val'] = 0.0
    mat['_emit_node'] = "EMIT_OUT"
    mat['_emit_sock'] = "Color"
    ORGANIC_MATS.append(mat)
    return mat

def make_tendril_mat():
    mat = bpy.data.materials.new("Mat_Tendril")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    vcol = nt.nodes.new('ShaderNodeVertexColor')
    vcol.layer_name = "tip_fac"

    ramp = nt.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.48, 0.20, 0.52, 1.0)
    e1 = ramp.color_ramp.elements.new(0.18)
    e1.color = (0.14, 0.58, 0.76, 1.0)
    e2 = ramp.color_ramp.elements.new(0.76)
    e2.color = (0.45, 0.62, 0.88, 1.0)
    ramp.color_ramp.elements[3].position = 0.86
    ramp.color_ramp.elements[3].color = (1.0, 0.28, 0.84, 1.0)
    nt.links.new(vcol.outputs['Color'], ramp.inputs['Fac'])

    col_out = nt.nodes.new('ShaderNodeMix')
    col_out.name = "COL_OUT"
    col_out.data_type = 'RGBA'
    col_out.inputs['Factor'].default_value = 0.0
    nt.links.new(ramp.outputs['Color'], col_out.inputs['A'])
    nt.links.new(col_out.outputs['Result'], bsdf.inputs['Base Color'])

    emit_ramp = nt.nodes.new('ShaderNodeValToRGB')
    emit_ramp.color_ramp.elements[0].position = 0.0
    emit_ramp.color_ramp.elements[0].color = (0.28, 0.12, 0.34, 1.0)
    e_m1 = emit_ramp.color_ramp.elements.new(0.20)
    e_m1.color = (0.12, 0.54, 0.72, 1.0)
    emit_ramp.color_ramp.elements[2].position = 0.82
    emit_ramp.color_ramp.elements[2].color = (1.0, 0.26, 0.86, 1.0)
    nt.links.new(vcol.outputs['Color'], emit_ramp.inputs['Fac'])

    emit_out = nt.nodes.new('ShaderNodeMix')
    emit_out.name = "EMIT_OUT"
    emit_out.data_type = 'RGBA'
    emit_out.inputs['Factor'].default_value = 0.0
    nt.links.new(emit_ramp.outputs['Color'], emit_out.inputs['A'])

    rough = nt.nodes.new('ShaderNodeValue')
    rough.name = "ROUGH_OUT"
    rough.outputs['Value'].default_value = 0.14
    nt.links.new(rough.outputs['Value'], bsdf.inputs['Roughness'])

    mat['_col_node'] = "COL_OUT"
    mat['_col_sock'] = "Result"
    mat['_rough_node'] = "ROUGH_OUT"
    mat['_rough_sock'] = "Value"
    mat['_metal_val'] = 0.0
    mat['_emit_node'] = "EMIT_OUT"
    mat['_emit_sock'] = "Result"
    ORGANIC_MATS.append(mat)
    return mat

def make_orb_mat():
    """Dedicated high-res hero cellular bioluminescent orb (crisp dark-indigo veins + glossy aqua/magenta blisters!)."""
    mat = bpy.data.materials.new("Mat_BroodOrb")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    texcoord = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    nt.links.new(texcoord.outputs['Object'], sep.inputs['Vector'])

    z_grad = nt.nodes.new('ShaderNodeMapRange')
    z_grad.interpolation_type = 'SMOOTHSTEP'
    z_grad.inputs['From Min'].default_value = 0.44
    z_grad.inputs['From Max'].default_value = 0.72
    z_grad.inputs['To Min'].default_value = 0.0
    z_grad.inputs['To Max'].default_value = 1.0
    nt.links.new(sep.outputs['Z'], z_grad.inputs['Value'])

    # Subtle organic noise warp so Voronoi veins curve like living bio-membranes
    warp_noise = nt.nodes.new('ShaderNodeTexNoise')
    warp_noise.inputs['Scale'].default_value = 5.0
    warp_noise.inputs['Detail'].default_value = 3.0
    nt.links.new(texcoord.outputs['Object'], warp_noise.inputs['Vector'])
    warp_mix = nt.nodes.new('ShaderNodeMix')
    warp_mix.data_type = 'VECTOR'
    warp_mix.inputs['Factor'].default_value = 0.045
    nt.links.new(texcoord.outputs['Object'], warp_mix.inputs['A'])
    nt.links.new(warp_noise.outputs['Color'], warp_mix.inputs['B'])

    vor = nt.nodes.new('ShaderNodeTexVoronoi')
    vor.feature = 'DISTANCE_TO_EDGE'
    vor.inputs['Scale'].default_value = 6.2
    vor.inputs['Randomness'].default_value = 0.85
    nt.links.new(warp_mix.outputs['Result'], vor.inputs['Vector'])

    # Soft translucent bubble gradient (rich dark-violet vein -> glowing rounded blister dome!)
    cell_mask = nt.nodes.new('ShaderNodeMapRange')
    cell_mask.interpolation_type = 'SMOOTHSTEP'
    cell_mask.inputs['From Min'].default_value = 0.028
    cell_mask.inputs['From Max'].default_value = 0.300
    cell_mask.inputs['To Min'].default_value = 0.0
    cell_mask.inputs['To Max'].default_value = 1.0
    nt.links.new(vor.outputs['Distance'], cell_mask.inputs['Value'])

    ramp_alb = nt.nodes.new('ShaderNodeValToRGB')
    ramp_alb.color_ramp.elements[0].position = 0.0
    ramp_alb.color_ramp.elements[0].color = (0.34, 0.03, 0.25, 1.0)
    e1 = ramp_alb.color_ramp.elements.new(0.45)
    e1.color = (0.20, 0.08, 0.34, 1.0)
    e2 = ramp_alb.color_ramp.elements.new(0.72)
    e2.color = (0.03, 0.28, 0.40, 1.0)
    ramp_alb.color_ramp.elements[3].position = 1.0
    ramp_alb.color_ramp.elements[3].color = (0.06, 0.42, 0.50, 1.0)
    nt.links.new(z_grad.outputs['Result'], ramp_alb.inputs['Fac'])

    col_final = nt.nodes.new('ShaderNodeMix')
    col_final.name = "COL_OUT"
    col_final.data_type = 'RGBA'
    col_final.inputs['A'].default_value = (0.075, 0.080, 0.190, 1.0)  # crisp translucent dark violet-blue cell ribs!
    nt.links.new(cell_mask.outputs['Result'], col_final.inputs['Factor'])
    nt.links.new(ramp_alb.outputs['Color'], col_final.inputs['B'])
    nt.links.new(col_final.outputs['Result'], bsdf.inputs['Base Color'])

    ramp_emi = nt.nodes.new('ShaderNodeValToRGB')
    ramp_emi.color_ramp.elements[0].position = 0.0
    ramp_emi.color_ramp.elements[0].color = (0.88, 0.07, 0.58, 1.0)
    em1 = ramp_emi.color_ramp.elements.new(0.44)
    em1.color = (0.58, 0.15, 0.70, 1.0)
    em2 = ramp_emi.color_ramp.elements.new(0.70)
    em2.color = (0.04, 0.62, 0.80, 1.0)
    ramp_emi.color_ramp.elements[3].position = 0.96
    ramp_emi.color_ramp.elements[3].color = (0.10, 0.82, 0.90, 1.0)
    nt.links.new(z_grad.outputs['Result'], ramp_emi.inputs['Fac'])

    emit_final = nt.nodes.new('ShaderNodeMix')
    emit_final.name = "EMIT_OUT"
    emit_final.data_type = 'RGBA'
    emit_final.inputs['A'].default_value = (0.015, 0.025, 0.075, 1.0)
    nt.links.new(cell_mask.outputs['Result'], emit_final.inputs['Factor'])
    nt.links.new(ramp_emi.outputs['Color'], emit_final.inputs['B'])

    rough_out = nt.nodes.new('ShaderNodeMapRange')
    rough_out.name = "ROUGH_OUT"
    rough_out.inputs['To Min'].default_value = 0.28
    rough_out.inputs['To Max'].default_value = 0.05
    nt.links.new(cell_mask.outputs['Result'], rough_out.inputs['Value'])
    nt.links.new(rough_out.outputs['Result'], bsdf.inputs['Roughness'])

    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.18
    bump.inputs['Distance'].default_value = 0.005
    nt.links.new(cell_mask.outputs['Result'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])

    mat['_col_node'] = "COL_OUT"
    mat['_col_sock'] = "Result"
    mat['_rough_node'] = "ROUGH_OUT"
    mat['_rough_sock'] = "Result"
    mat['_metal_val'] = 0.0
    mat['_emit_node'] = "EMIT_OUT"
    mat['_emit_sock'] = "Result"
    ORB_MATS.append(mat)
    return mat

mat_chitin   = make_chitin_mat()
mat_sinew    = make_sinew_mat()
mat_membrane = make_membrane_mat()
mat_roots    = make_root_mat()
mat_veins    = make_root_vein_mat()
mat_tendril  = make_tendril_mat()
mat_orb      = make_orb_mat()

def build_chitin_claws():
    bm = bmesh.new()
    num_claws = 8
    claw_spines = []

    for k in range(num_claws):
        ang = math.radians(-90.0 + 22.5 + k * 45.0)
        ca, sa = math.cos(ang), math.sin(ang)
        rad_dir = Vector((ca, sa, 0.0))

        back_boost = 0.08 * max(0.0, sa)
        h_top = 1.12 + back_boost
        r_shoulder = 0.745 + 0.032 * abs(ca)

        ctrl = [
            Vector((ca * 0.25, sa * 0.25, 0.16)),
            Vector((ca * 0.51, sa * 0.51, 0.30)),
            Vector((ca * (r_shoulder - 0.03), sa * (r_shoulder - 0.03), 0.54)),
            Vector((ca * (r_shoulder + 0.032), sa * (r_shoulder + 0.032), 0.79)),
            Vector((ca * (r_shoulder - 0.085), sa * (r_shoulder - 0.085), h_top)),
        ]
        spine = catmull_rom(ctrl, n_per_seg=9)
        claw_spines.append((ang, spine))

        n_pts = len(spine)
        seg_ranges = [
            (0,  8,  0.092, 0.108, 0.084),
            (5,  13, 0.090, 0.104, 0.080),
            (10, 18, 0.084, 0.096, 0.074),
            (15, 23, 0.078, 0.088, 0.068),
            (20, 27, 0.074, 0.082, 0.062),
            (24, n_pts - 1, 0.080, 0.006, 0.062),
        ]
        sides = 16
        for seg_idx, (i0, i1, w_start, w_end, depth_rad) in enumerate(seg_ranges):
            rings = []
            seg_len = max(1, i1 - i0)
            is_tip = (seg_idx == len(seg_ranges) - 1)
            for idx in range(i0, i1 + 1):
                t = (idx - i0) / float(seg_len)
                p = spine[idx]
                if idx < n_pts - 1:
                    tang = (spine[idx + 1] - spine[max(0, idx - 1)]).normalized()
                else:
                    tang = (spine[-1] - spine[-2]).normalized()
                out_n = (rad_dir - tang * rad_dir.dot(tang)).normalized()
                side_n = tang.cross(out_n).normalized()

                if not is_tip:
                    flare = 1.0 + 0.25 * (t ** 1.8)
                    if t > 0.90:
                        flare *= 0.91
                    half_w = (w_start + (w_end - w_start) * t) * flare
                    d_out = depth_rad * (1.0 + 0.26 * t) * flare
                    d_in = depth_rad * 0.55
                else:
                    taper = (1.0 - t) ** 0.55
                    half_w = max(0.005, w_start * taper)
                    d_out = max(0.005, depth_rad * 1.18 * taper)
                    d_in = max(0.004, depth_rad * 0.58 * taper)

                ring = []
                for s in range(sides):
                    phi = 2.0 * math.pi * s / sides
                    cp, sp = math.cos(phi), math.sin(phi)
                    if cp > 0:
                        keel = 1.0 + 0.62 * (cp ** 3.2)
                        r_o = d_out * cp * keel
                    else:
                        r_o = d_in * cp
                    r_s = half_w * sp * (1.0 - 0.16 * max(0.0, cp))
                    flute = 1.0 + 0.05 * math.cos(6.0 * phi) * max(0.0, cp)
                    pt = p + out_n * (r_o * flute) + side_n * r_s
                    ring.append(bm.verts.new(pt))
                rings.append(ring)

            for r_i in range(len(rings) - 1):
                r0, r1 = rings[r_i], rings[r_i + 1]
                for s in range(sides):
                    sn = (s + 1) % sides
                    bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            bm.faces.new(list(reversed(rings[0])))
            bm.faces.new(rings[-1])

    obj = new_mesh_obj("ChitinClaws", bm, mat_chitin)
    return obj, claw_spines

def build_sinew_and_membranes(claw_spines):
    bm_sinew = bmesh.new()
    bm_mem = bmesh.new()
    num_claws = len(claw_spines)

    u_steps = 48
    v_steps = 12
    bowl_rings = []
    for vi in range(v_steps + 1):
        tv = vi / float(v_steps)
        r = 0.14 + 0.52 * (tv ** 0.85)
        z = 0.22 + 0.24 * (tv ** 1.30)
        ring = []
        for ui in range(u_steps):
            ang = 2.0 * math.pi * ui / u_steps
            und = 0.022 * math.cos(8.0 * (ang + math.radians(90.0 - 22.5)))
            rr = r + und * tv
            zz = z + 0.015 * math.sin(16.0 * ang) * tv
            ring.append(bm_mem.verts.new(Vector((rr * math.cos(ang), rr * math.sin(ang), zz))))
        bowl_rings.append(ring)
    for vi in range(v_steps):
        r0, r1 = bowl_rings[vi], bowl_rings[vi + 1]
        for ui in range(u_steps):
            un = (ui + 1) % u_steps
            bm_mem.faces.new((r0[ui], r0[un], r1[un], r1[ui]))
    bm_mem.faces.new(list(reversed(bowl_rings[0])))

    for k in range(num_claws):
        ang0, sp0 = claw_spines[k]
        ang1, sp1 = claw_spines[(k + 1) % num_claws]

        def sample_claw(sp, frac):
            idx = min(len(sp) - 1, max(0, int(round(frac * (len(sp) - 1)))))
            return sp[idx]

        u_m, v_m = 10, 9
        mem_grid = []
        for vi in range(v_m + 1):
            fv = 0.16 + 0.66 * (vi / float(v_m))
            p0 = sample_claw(sp0, fv)
            p1 = sample_claw(sp1, fv)
            row = []
            for ui in range(u_m + 1):
                fu = ui / float(u_m)
                arch = 4.0 * fu * (1.0 - fu)
                sag = 0.145 * (vi / float(v_m)) * arch
                p = p0.lerp(p1, fu)
                xy = Vector((p.x, p.y, 0.0))
                if xy.length > 1e-4:
                    p -= xy.normalized() * (0.044 + 0.062 * arch)
                p.z -= sag
                row.append(bm_mem.verts.new(p))
            mem_grid.append(row)
        for vi in range(v_m):
            for ui in range(u_m):
                bm_mem.faces.new((
                    mem_grid[vi][ui],
                    mem_grid[vi][ui + 1],
                    mem_grid[vi + 1][ui + 1],
                    mem_grid[vi + 1][ui],
                ))

        # Sculpted V/X-braided organic ligaments (no rigid parallel rope stacking!)
        band_specs = [
            # Top sweeping catenary arch & secondary scalloped rim
            (0.82, 0.82, 0.145, 0.048, 0.034, 0.015),
            (0.68, 0.68, 0.115, 0.058, 0.026, 0.013),
            # Dramatic V-arches & X-braids forming organic oval fenestrations!
            (0.78, 0.44, 0.065, 0.050, 0.024, 0.013),
            (0.44, 0.78, 0.065, 0.050, 0.024, 0.013),
            (0.62, 0.28, 0.050, 0.045, 0.025, 0.014),
            (0.28, 0.62, 0.050, 0.045, 0.025, 0.014),
            (0.50, 0.22, 0.035, 0.038, 0.026, 0.016),
            (0.22, 0.50, 0.035, 0.038, 0.026, 0.016),
            # Upward-bowed lower arch bridging the base of the fenestration
            (0.32, 0.32, -0.025, 0.035, 0.028, 0.016),
            (0.54, 0.54,  0.065, 0.055, 0.022, 0.012),
        ]
        for f0, f1, sag, pull, r_end, r_mid in band_specs:
            p0 = sample_claw(sp0, f0)
            p1 = sample_claw(sp1, f1)
            pts = []
            rads = []
            steps = 14
            for s in range(steps + 1):
                u = s / float(steps)
                arch = 4.0 * u * (1.0 - u)
                p = p0.lerp(p1, u)
                xy = Vector((p.x, p.y, 0.0))
                if xy.length > 1e-4:
                    p -= xy.normalized() * (0.028 + pull * arch)
                p.z -= sag * arch + 0.010 * math.sin(u * math.pi * 2.5)
                pts.append(p)
                # Flare smoothly wider where tendons fuse into the chitin claws
                rads.append(r_end * (1.0 - arch) + r_mid * arch)
            add_tube_to_bm(bm_sinew, pts, rads, sides=7, cap_start=True, cap_end=True)

        for frac_c, z_in, r_in, rad, twist in [
            (0.68, 0.50, 0.29, 0.020,  0.14),
            (0.68, 0.48, 0.30, 0.018, -0.16),
            (0.54, 0.45, 0.27, 0.022,  0.18),
            (0.54, 0.44, 0.27, 0.020, -0.18),
            (0.39, 0.40, 0.25, 0.024,  0.12),
            (0.26, 0.36, 0.24, 0.026, -0.10),
        ]:
            p_out = sample_claw(sp0, frac_c)
            mid_ang = ang0 + twist * 0.5
            p_mid = Vector((math.cos(mid_ang) * 0.47, math.sin(mid_ang) * 0.47, 0.5 * (p_out.z + z_in) - 0.035))
            p_in  = Vector((math.cos(ang0 + twist) * r_in, math.sin(ang0 + twist) * r_in, z_in))
            pts = catmull_rom([p_out, p_mid, p_in], n_per_seg=6)
            rads = [rad * (0.85 + 0.32 * abs(i / len(pts) - 0.5)) for i in range(len(pts))]
            add_tube_to_bm(bm_sinew, pts, rads, sides=7)

    for r_ring, z_ring, tube_r, amp in [
        (0.53, 0.46, 0.019, 0.024),
        (0.44, 0.42, 0.020, 0.020),
        (0.36, 0.43, 0.021, 0.016),
    ]:
        pts = []
        rads = []
        steps = 48
        for s in range(steps + 1):
            a = 2.0 * math.pi * s / steps
            rr = r_ring + amp * math.sin(8.0 * a + r_ring * 10.0)
            zz = z_ring + 0.018 * math.cos(8.0 * a)
            pts.append(Vector((rr * math.cos(a), rr * math.sin(a), zz)))
            rads.append(tube_r * (0.82 + 0.28 * math.sin(16.0 * a)))
        add_tube_to_bm(bm_sinew, pts, rads, sides=7, cap_start=False, cap_end=False)

    for j in range(28):
        a0 = 2.0 * math.pi * j / 28.0
        a1 = a0 + 0.44
        pts = [
            Vector((0.41 * math.cos(a0), 0.41 * math.sin(a0), 0.42)),
            Vector((0.31 * math.cos(a0 + 0.18), 0.31 * math.sin(a0 + 0.18), 0.52)),
            Vector((0.36 * math.cos(a1), 0.36 * math.sin(a1), 0.44)),
        ]
        sp = catmull_rom(pts, n_per_seg=5)
        rads = [0.020 - 0.005 * math.sin(math.pi * i / len(sp)) for i in range(len(sp))]
        add_tube_to_bm(bm_sinew, sp, rads, sides=7)

    sinew_obj = new_mesh_obj("SinewWebbing", bm_sinew, mat_sinew)
    mem_obj = new_mesh_obj("WebMembranes", bm_mem, mat_membrane)
    mod = mem_obj.modifiers.new("Solidify", 'SOLIDIFY')
    mod.thickness = 0.010
    mod.offset = 0.0
    bpy.context.view_layer.objects.active = mem_obj
    bpy.ops.object.modifier_apply(modifier="Solidify")
    return sinew_obj, mem_obj

def build_roots_and_veins():
    bm_roots = bmesh.new()
    bm_veins = bmesh.new()

    trunk_rings = []
    for vi in range(8):
        tv = vi / 7.0
        z = 0.02 + 0.27 * tv
        r = 0.38 + 0.12 * (tv ** 1.15) - 0.03 * math.sin(math.pi * tv)
        ring = []
        for ui in range(32):
            ang = 2.0 * math.pi * ui / 32.0
            rr = r * (1.0 + 0.12 * math.cos(8.0 * ang) + 0.05 * math.sin(13.0 * ang + tv * 3.0))
            ring.append(bm_roots.verts.new(Vector((rr * math.cos(ang), rr * math.sin(ang), z))))
        trunk_rings.append(ring)
    for vi in range(7):
        r0, r1 = trunk_rings[vi], trunk_rings[vi + 1]
        for ui in range(32):
            un = (ui + 1) % 32
            bm_roots.faces.new((r0[ui], r0[un], r1[un], r1[ui]))
    bm_roots.faces.new(list(reversed(trunk_rings[0])))
    bm_roots.faces.new(trunk_rings[-1])

    # 30 primary roots + 4 targeted extra roots in the front-left (7-8 o'clock) & front-right (4-5 o'clock) wedges
    root_angles = [math.radians(-90.0 + (i + 0.25) * (360.0 / 30.0)) + random.uniform(-0.04, 0.04) for i in range(30)]
    extra_deg = [-148, -134, -108, -94, -80, -56, -44, -30]  # full lush mycelial root skirt!
    root_angles += [math.radians(d) for d in extra_deg]

    for i, base_ang in enumerate(root_angles):
        side_bonus = 0.015 * abs(math.cos(base_ang))
        front_bonus = 0.04 * max(0.0, -math.sin(base_ang))
        reach = random.uniform(0.88, 0.99) + side_bonus + front_bonus
        w1 = random.uniform(-0.18, 0.18)
        w2 = w1 + random.uniform(-0.20, 0.20)
        w3 = w2 + random.uniform(-0.16, 0.16)

        p0 = Vector((0.30 * math.cos(base_ang), 0.30 * math.sin(base_ang), 0.26))
        p1 = Vector((0.47 * math.cos(base_ang + w1 * 0.4), 0.47 * math.sin(base_ang + w1 * 0.4), 0.120))
        p2 = Vector((0.67 * math.cos(base_ang + w1), 0.67 * math.sin(base_ang + w1), 0.048))
        p3 = Vector((reach * 0.84 * math.cos(base_ang + w2), reach * 0.84 * math.sin(base_ang + w2), 0.020))
        p4 = Vector((reach * math.cos(base_ang + w3), reach * math.sin(base_ang + w3), 0.006))

        sp = catmull_rom([p0, p1, p2, p3, p4], n_per_seg=6)
        rads = [0.066 * ((1.0 - idx / float(len(sp))) ** 1.05) + 0.004 for idx in range(len(sp))]
        add_tube_to_bm(bm_roots, sp, rads, sides=8, flatten_z=0.72, ridge_amp=0.14)

        if i % 3 == 0 and i < 30:
            v_start, v_end = 4, 18
            vein_pts = []
            vein_rads = []
            for idx in range(v_start, v_end):
                u = (idx - v_start) / float(v_end - v_start - 1)
                lat = 0.014 * math.sin(u * math.pi * 4.0 + i)
                perp = Vector((-math.sin(base_ang), math.cos(base_ang), 0.0))
                vein_pts.append(sp[idx] + Vector((0, 0, rads[idx] * 0.68)) + perp * lat)
                vein_rads.append(max(0.003, rads[idx] * 0.20 * math.sin(math.pi * u)))
            add_tube_to_bm(bm_veins, vein_pts, vein_rads, sides=6)

        for fork_idx, fork_side in [(7, -1), (12, 1), (16, -1)]:
            if fork_idx >= len(sp) - 2:
                continue
            origin = sp[fork_idx]
            f_ang = base_ang + w1 + fork_side * random.uniform(0.30, 0.55)
            f_len = random.uniform(0.24, 0.36)
            mid_ang = f_ang + fork_side * random.uniform(-0.18, 0.25)
            fp1 = origin + Vector((math.cos(f_ang) * f_len * 0.48, math.sin(f_ang) * f_len * 0.48, -origin.z * 0.52 + 0.013))
            fp2 = origin + Vector((math.cos(mid_ang) * f_len, math.sin(mid_ang) * f_len, -origin.z + 0.005))
            fsp = catmull_rom([origin, fp1, fp2], n_per_seg=5)
            frads = [0.029 * ((1.0 - j / float(len(fsp))) ** 1.08) + 0.003 for j in range(len(fsp))]
            add_tube_to_bm(bm_roots, fsp, frads, sides=6, flatten_z=0.72)

            t_orig = fsp[len(fsp) // 2]
            t_ang = mid_ang - fork_side * random.uniform(0.32, 0.58)
            t_len = random.uniform(0.15, 0.24)
            tp1 = t_orig + Vector((math.cos(t_ang) * t_len, math.sin(t_ang) * t_len, -t_orig.z + 0.004))
            tsp = catmull_rom([t_orig, t_orig.lerp(tp1, 0.5) + Vector((0, 0, 0.005)), tp1], n_per_seg=4)
            trads = [0.014 * (1.0 - j / float(len(tsp))) + 0.002 for j in range(len(tsp))]
            add_tube_to_bm(bm_roots, tsp, trads, sides=5, flatten_z=0.75)

    roots_obj = new_mesh_obj("RootButtresses", bm_roots, mat_roots)
    veins_obj = new_mesh_obj("RootBioVeins", bm_veins, mat_veins)
    return roots_obj, veins_obj

def build_brood_orb():
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0)

    n_cells = 26
    golden = math.pi * (3.0 - math.sqrt(5.0))
    seeds = []
    for i in range(n_cells):
        y = 1.0 - (i / float(n_cells - 1)) * 2.0
        rad = math.sqrt(max(0.0, 1.0 - y * y))
        theta = golden * i
        v = Vector((math.cos(theta) * rad, math.sin(theta) * rad, y))
        v += Vector((random.uniform(-0.10, 0.10), random.uniform(-0.10, 0.10), random.uniform(-0.10, 0.10)))
        seeds.append(v.normalized())

    for v in bm.verts:
        p = v.co.normalized()
        dists = sorted([(p - s).length for s in seeds])
        edge_d = dists[1] - dists[0]
        blister = min(1.0, edge_d / 0.25)
        blister = blister * blister * (3.0 - 2.0 * blister)
        disp = 1.0 + 0.044 * blister - 0.009 * (1.0 - blister)
        v.co = Vector((p.x * 0.312 * disp, p.y * 0.312 * disp, 0.61 + p.z * 0.260 * disp))

    orb_obj = new_mesh_obj("BroodOrb", bm, mat_orb)
    return orb_obj

def build_spore_tendrils():
    bm = bmesh.new()
    vcol_layer = bm.loops.layers.color.new("tip_fac")

    specs = [
        (-18, 0.27, 0.50, 0.22,  0.03, -0.02, -0.05, -0.08, 0.014),
        ( 22, 0.27, 0.51, 0.25,  0.04,  0.00,  0.04,  0.08, 0.015),
        (-54, 0.29, 0.53, 0.31,  0.14,  0.05, -0.06, -0.11, 0.015),
        ( 56, 0.29, 0.53, 0.32,  0.15,  0.06,  0.07,  0.12, 0.015),
        (-86, 0.30, 0.55, 0.38,  0.20,  0.09, -0.05, -0.10, 0.016),
        ( 88, 0.30, 0.55, 0.40,  0.21,  0.10,  0.06,  0.11, 0.016),
        (-132, 0.28, 0.58, 0.46, 0.14,  0.03,  0.10,  0.18, 0.017),
        ( 128, 0.28, 0.58, 0.44, 0.16,  0.05, -0.09, -0.17, 0.017),
        (-162, 0.26, 0.60, 0.53, 0.04, -0.08,  0.10,  0.20, 0.017),
        ( 164, 0.26, 0.60, 0.48, 0.06, -0.05, -0.09, -0.17, 0.017),
        (-108, 0.29, 0.55, 0.30, 0.12,  0.05,  0.05,  0.09, 0.014),
        ( 106, 0.29, 0.55, 0.31, 0.13,  0.06, -0.05, -0.08, 0.014),
    ]

    for ang_deg, br, bz, h, lean_m, lean_t, curl_m, curl_t, tip_r in specs:
        ang = math.radians(-90.0 + ang_deg)
        rad_d = Vector((math.cos(ang), math.sin(ang), 0.0))
        tan_d = Vector((-math.sin(ang), math.cos(ang), 0.0))

        p0 = rad_d * br + Vector((0, 0, bz))
        p1 = rad_d * (br + lean_m * 0.78) + tan_d * (curl_m * 0.4) + Vector((0, 0, bz + h * 0.32))
        p2 = rad_d * (br + lean_m * 1.12) + tan_d * (curl_m * 1.0) + Vector((0, 0, bz + h * 0.70))
        p3 = rad_d * (br + lean_t)        + tan_d * (curl_t)       + Vector((0, 0, bz + h))

        sp = catmull_rom([p0, p1, p2, p3], n_per_seg=6)
        n = len(sp)
        sides = 10
        rings = []
        prev_nrm = None
        for i in range(n):
            t = i / float(n - 1)
            if t < 0.14:
                r = 0.019 * (1.0 - t / 0.14) + 0.010 * (t / 0.14)
            elif t < 0.80:
                r = 0.010 - 0.0030 * ((t - 0.14) / 0.66)
            else:
                u = (t - 0.80) / 0.20
                r = 0.0070 + (tip_r - 0.0070) * math.sin(math.pi * min(1.0, u * 0.92))
                if u > 0.95:
                    r = 0.003

            p = sp[i]
            tang = (sp[min(n - 1, i + 1)] - sp[max(0, i - 1)]).normalized()
            if prev_nrm is None:
                up = Vector((0, 0, 1)) if abs(tang.z) < 0.92 else Vector((1, 0, 0))
                nrm = tang.cross(up).normalized()
            else:
                nrm = (prev_nrm - tang * prev_nrm.dot(tang)).normalized()
            prev_nrm = nrm
            binrm = tang.cross(nrm).normalized()
            ring = []
            for s in range(sides):
                a = 2.0 * math.pi * s / sides
                ring.append((bm.verts.new(p + (nrm * math.cos(a) + binrm * math.sin(a)) * r), t))
            rings.append(ring)

        for i in range(n - 1):
            r0, r1 = rings[i], rings[i + 1]
            for s in range(sides):
                sn = (s + 1) % sides
                f = bm.faces.new((r0[s][0], r0[sn][0], r1[sn][0], r1[s][0]))
                for loop in f.loops:
                    tv = r0[s][1] if loop.vert in (r0[s][0], r0[sn][0]) else r1[s][1]
                    loop[vcol_layer] = (tv, tv, tv, 1.0)
        f_cap = bm.faces.new([v for v, _ in rings[-1]])
        for loop in f_cap.loops:
            loop[vcol_layer] = (1.0, 1.0, 1.0, 1.0)

    obj = new_mesh_obj("SporeTendrils", bm, mat_tendril)
    return obj

claws_obj, claw_spines = build_chitin_claws()
sinew_obj, mem_obj = build_sinew_and_membranes(claw_spines)
roots_obj, veins_obj = build_roots_and_veins()
orb_obj = build_brood_orb()
tendrils_obj = build_spore_tendrils()

ORGANIC_OBJS = [claws_obj, sinew_obj, mem_obj, roots_obj, veins_obj, tendrils_obj]
ORB_OBJS = [orb_obj]
ALL_OBJS = ORGANIC_OBJS + ORB_OBJS

bpy.context.view_layer.update()
min_z = min((obj.matrix_world @ Vector(c)).z for obj in ALL_OBJS for c in obj.bound_box)
max_z = max((obj.matrix_world @ Vector(c)).z for obj in ALL_OBJS for c in obj.bound_box)
cur_h = max_z - min_z
scale_f = 1.0837 / max(cur_h, 1e-4)

for obj in ALL_OBJS:
    for v in obj.data.vertices:
        v.co.z -= min_z
        v.co *= scale_f
    obj.data.update()

# Smart UV project organic meshes into atlas 1 (BroodOrb already has clean equirectangular UVs!)
bpy.ops.object.select_all(action='DESELECT')
for obj in ORGANIC_OBJS:
    obj.select_set(True)
bpy.context.view_layer.objects.active = claws_obj
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.004, area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
bpy.ops.object.mode_set(mode='OBJECT')

# Dedicated clean UV unwrap for BroodOrb on its own 1K atlas
bpy.ops.object.select_all(action='DESELECT')
orb_obj.select_set(True)
bpy.context.view_layer.objects.active = orb_obj
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.010, area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
bpy.ops.object.mode_set(mode='OBJECT')

# ---------------------------------------------------------------------------
# Generic Bake Helper for a group of objects & materials
# ---------------------------------------------------------------------------
import numpy as np
from PIL import Image

def bake_group(prefix, objs, mats, res, emit_strength, normal_strength, mat_name):
    active_obj = objs[0]

    def bake_normal(out_path):
        img = bpy.data.images.new(f"{prefix}_Nrm", width=res, height=res, alpha=False)
        img.colorspace_settings.name = 'Non-Color'
        temp = []
        for m in mats:
            nt = m.node_tree
            tex = nt.nodes.new('ShaderNodeTexImage')
            tex.image = img
            nt.nodes.active = tex
            temp.append((m, tex))
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.margin = 12
        bpy.ops.object.select_all(action='DESELECT')
        for o in objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = active_obj
        bpy.ops.object.bake(type='NORMAL')
        img.filepath_raw = out_path
        img.file_format = 'PNG'
        img.save()
        for m, tex in temp:
            m.node_tree.nodes.remove(tex)

    def bake_emit(tag, out_path, colorspace, setup_fn):
        img = bpy.data.images.new(f"{prefix}_{tag}", width=res, height=res, alpha=False)
        img.colorspace_settings.name = colorspace
        temp = []
        for m in mats:
            nt = m.node_tree
            tex = nt.nodes.new('ShaderNodeTexImage')
            tex.image = img
            nt.nodes.active = tex
            emit = nt.nodes.new('ShaderNodeEmission')
            out = [n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'][0]
            setup_fn(m, nt, emit)
            nt.links.new(emit.outputs['Emission'], out.inputs['Surface'])
            temp.append((m, tex, emit))
        scene.render.bake.use_selected_to_active = False
        scene.render.bake.margin = 12
        bpy.ops.object.select_all(action='DESELECT')
        for o in objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = active_obj
        bpy.ops.object.bake(type='EMIT')
        img.filepath_raw = out_path
        img.file_format = 'PNG'
        img.save()
        for m, tex, emit in temp:
            m.node_tree.nodes.remove(tex)
            m.node_tree.nodes.remove(emit)

    def s_alb(m, nt, emit):
        nt.links.new(nt.nodes[m['_col_node']].outputs[m['_col_sock']], emit.inputs['Color'])
        emit.inputs['Strength'].default_value = 1.0
    def s_rgh(m, nt, emit):
        nt.links.new(nt.nodes[m['_rough_node']].outputs[m['_rough_sock']], emit.inputs['Color'])
        emit.inputs['Strength'].default_value = 1.0
    def s_met(m, nt, emit):
        mv = m['_metal_val']
        emit.inputs['Color'].default_value = (mv, mv, mv, 1.0)
        emit.inputs['Strength'].default_value = 1.0
    def s_emi(m, nt, emit):
        if m.get('_emit_node'):
            nt.links.new(nt.nodes[m['_emit_node']].outputs[m['_emit_sock']], emit.inputs['Color'])
            emit.inputs['Strength'].default_value = 1.0
        else:
            emit.inputs['Color'].default_value = (0.0, 0.0, 0.0, 1.0)
            emit.inputs['Strength'].default_value = 0.0

    alb_p = os.path.join(TEX_DIR, f"{prefix}_albedo.png")
    rgh_p = os.path.join(TEX_DIR, f"{prefix}_rough.png")
    met_p = os.path.join(TEX_DIR, f"{prefix}_metal.png")
    emi_p = os.path.join(TEX_DIR, f"{prefix}_emissive.png")
    nrm_p = os.path.join(TEX_DIR, f"{prefix}_normal.png")
    orm_p = os.path.join(TEX_DIR, f"{prefix}_orm.png")

    bake_normal(nrm_p)
    bake_emit("Alb", alb_p, 'sRGB', s_alb)
    bake_emit("Rgh", rgh_p, 'Non-Color', s_rgh)
    bake_emit("Met", met_p, 'Non-Color', s_met)
    bake_emit("Emi", emi_p, 'sRGB', s_emi)
    for p_opt in (alb_p, nrm_p, emi_p):
        Image.open(p_opt).save(p_opt, optimize=True)

    r_im = np.array(Image.open(rgh_p).convert('L'))
    m_im = np.array(Image.open(met_p).convert('L'))
    orm = np.zeros((res, res, 3), dtype=np.uint8)
    orm[:, :, 0] = 255
    orm[:, :, 1] = r_im
    orm[:, :, 2] = m_im
    Image.fromarray(orm, 'RGB').save(orm_p, optimize=True)

    bmat = bpy.data.materials.new(mat_name)
    bmat.use_nodes = True
    nt = bmat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])

    img_alb = bpy.data.images.load(alb_p); img_alb.colorspace_settings.name = 'sRGB'
    t_alb = nt.nodes.new('ShaderNodeTexImage'); t_alb.image = img_alb
    nt.links.new(t_alb.outputs['Color'], bsdf.inputs['Base Color'])

    img_orm = bpy.data.images.load(orm_p); img_orm.colorspace_settings.name = 'Non-Color'
    t_orm = nt.nodes.new('ShaderNodeTexImage'); t_orm.image = img_orm
    sep = nt.nodes.new('ShaderNodeSeparateColor')
    nt.links.new(t_orm.outputs['Color'], sep.inputs['Color'])
    nt.links.new(sep.outputs['Green'], bsdf.inputs['Roughness'])
    nt.links.new(sep.outputs['Blue'], bsdf.inputs['Metallic'])

    img_nrm = bpy.data.images.load(nrm_p); img_nrm.colorspace_settings.name = 'Non-Color'
    t_nrm = nt.nodes.new('ShaderNodeTexImage'); t_nrm.image = img_nrm
    nmap = nt.nodes.new('ShaderNodeNormalMap')
    nmap.inputs['Strength'].default_value = normal_strength
    nt.links.new(t_nrm.outputs['Color'], nmap.inputs['Color'])
    nt.links.new(nmap.outputs['Normal'], bsdf.inputs['Normal'])

    img_emi = bpy.data.images.load(emi_p); img_emi.colorspace_settings.name = 'sRGB'
    t_emi = nt.nodes.new('ShaderNodeTexImage'); t_emi.image = img_emi
    nt.links.new(t_emi.outputs['Color'], bsdf.inputs['Emission Color'])
    bsdf.inputs['Emission Strength'].default_value = emit_strength

    for o in objs:
        o.data.materials.clear()
        o.data.materials.append(bmat)

bake_group("org", ORGANIC_OBJS, ORGANIC_MATS, BAKE_RES, emit_strength=0.92, normal_strength=0.80, mat_name="Xenovir_Brood_Ark_Organic_PBR")
bake_group("orb", ORB_OBJS, ORB_MATS, ORB_RES, emit_strength=0.85, normal_strength=0.65, mat_name="Xenovir_Brood_Ark_Orb_PBR")

bpy.ops.object.select_all(action='DESELECT')
root.select_set(True)
for obj in ALL_OBJS:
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
