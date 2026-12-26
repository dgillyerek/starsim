#!/usr/bin/env python3
"""
Procedural Blender 4.2.3 builder + 2K Cycles PBR/AO/Emissive baker for
harvest/vanguard_rig_resonance.glb (Vanguard Resonance Harvesting Rig) - v3 (final).

Preserves 100% renderer.ts compatibility:
  - FaradayCage (root group)
      - FaradayCage_Frame (deep weathered oxidized bronze angle-iron frame, bolted
        dark gunmetal corner gusset brackets, steel containment tray, dense fine
        copper wire mesh on all 4 sides + top lid, grounding lugs)
      - Shard_0, Shard_1, Shard_2 (base-pivoted faceted royal-amethyst/electric-magenta
        crystal clusters that spin on Y and scale from 0..1 cleanly inside the cage)
  - FaradayGrapple (root group)
      - FaradayGrapple_Body (Vanguard mounting yoke, weathered off-white/khaki armor
        cheek plates with Vanguard tactical blue-grey stripe, 10-turn wound copper
        electromagnetic coil with protective gunmetal guard rails, twin armored conduit
        hoses, bolted circular wrist turret, C-curved gunmetal pinch claws with
        burnished copper inner contact pads)
      - FaradayGrapple_Crystal (gripped faceted royal-amethyst/magenta crystal shard)
      - FaradayGrapple_Spark (crisp electric cyan-white resonance discharge spark)
"""

import os
import sys
import math
import random
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

OUT_GLB = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "/workspace/starsim-all-assets/vanguard_rig_resonance/work/vanguard_rig_resonance_v3.glb"
TEX_DIR = os.path.join(os.path.dirname(OUT_GLB), "textures_v3")
os.makedirs(TEX_DIR, exist_ok=True)

def s2l(c):
    return tuple((v / 12.92) if v <= 0.04045 else (((v + 0.055) / 1.055) ** 2.4) for v in c)

def hex2l(h):
    h = h.lstrip('#')
    return s2l((int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0))

def g2b(gx, gy, gz):
    return Vector((gx, -gz, gy))

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)

def add_obj(name, mesh, parent=None, location=(0, 0, 0)):
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    if parent is not None:
        obj.parent = parent
    return obj

def add_empty(name, location=(0, 0, 0), parent=None):
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = location
    if parent is not None:
        obj.parent = parent
    return obj

def bm_box(bm, center, size, rot_euler=(0, 0, 0), mat_idx=0, bevel=0.0):
    m = Matrix.Translation(center) @ Euler(rot_euler, 'XYZ').to_matrix().to_4x4() @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    verts = res['verts']
    edges = list({e for v in verts for e in v.link_edges})
    faces = list({f for v in verts for f in v.link_faces})
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
    if bevel > 0.0:
        bres = bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=2, affect='EDGES', clamp_overlap=True)
        for f in bres.get('faces', []):
            f.material_index = mat_idx
            f.smooth = False
    return verts

def bm_cyl(bm, p0, p1, r0, r1=None, segs=16, cap=True, mat_idx=0, smooth=True):
    if r1 is None:
        r1 = r0
    v0 = Vector(p0)
    v1 = Vector(p1)
    d = v1 - v0
    length = d.length
    if length < 1e-6:
        return []
    mid = (v0 + v1) * 0.5
    q = Vector((0, 0, 1)).rotation_difference(d.normalized())
    m = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
    res = bmesh.ops.create_cone(
        bm, cap_ends=cap, cap_tris=False, segments=segs,
        radius1=r0, radius2=r1, depth=length, matrix=m
    )
    verts = res['verts']
    faces = list({f for v in verts for f in v.link_faces})
    for f in faces:
        f.material_index = mat_idx
        f.smooth = smooth
    return verts

def bm_hex_bolt(bm, pos, normal, radius=0.008, height=0.0055, mat_idx=0):
    n = Vector(normal).normalized()
    p0 = Vector(pos)
    p1 = p0 + n * height
    return bm_cyl(bm, p0, p1, radius, radius * 0.96, segs=6, cap=True, mat_idx=mat_idx, smooth=False)

def bm_torus(bm, center, axis, major_r, minor_r, seg_maj=28, seg_min=10, mat_idx=0, smooth=True):
    c = Vector(center)
    q = Vector((0, 0, 1)).rotation_difference(Vector(axis).normalized())
    rot = q.to_matrix().to_4x4()
    rings = []
    for i in range(seg_maj):
        a = 2.0 * math.pi * i / seg_maj
        ca, sa = math.cos(a), math.sin(a)
        ring = []
        for j in range(seg_min):
            b = 2.0 * math.pi * j / seg_min
            cb, sb = math.cos(b), math.sin(b)
            rr = major_r + minor_r * cb
            local = Vector((rr * ca, rr * sa, minor_r * sb))
            pt = c + (rot @ local)
            ring.append(bm.verts.new(pt))
        rings.append(ring)
    for i in range(seg_maj):
        rA = rings[i]
        rB = rings[(i + 1) % seg_maj]
        for j in range(seg_min):
            jn = (j + 1) % seg_min
            f = bm.faces.new((rA[j], rB[j], rB[jn], rA[jn]))
            f.material_index = mat_idx
            f.smooth = smooth

def bm_tube_along_points(bm, pts, radius, segs=10, mat_idx=0, cap=True, smooth=True):
    vecs = [Vector(p) for p in pts]
    rings = []
    for idx, p in enumerate(vecs):
        if idx == 0:
            t = (vecs[1] - vecs[0]).normalized()
        elif idx == len(vecs) - 1:
            t = (vecs[-1] - vecs[-2]).normalized()
        else:
            t = ((vecs[idx + 1] - vecs[idx]).normalized() + (vecs[idx] - vecs[idx - 1]).normalized()).normalized()
        up = Vector((0, 0, 1)) if abs(t.z) < 0.92 else Vector((1, 0, 0))
        u = t.cross(up).normalized()
        v = t.cross(u).normalized()
        ring = []
        for j in range(segs):
            a = 2.0 * math.pi * j / segs
            pt = p + (u * math.cos(a) + v * math.sin(a)) * radius
            ring.append(bm.verts.new(pt))
        rings.append(ring)
    for i in range(len(rings) - 1):
        rA, rB = rings[i], rings[i + 1]
        for j in range(segs):
            jn = (j + 1) % segs
            f = bm.faces.new((rA[j], rB[j], rB[jn], rA[jn]))
            f.material_index = mat_idx
            f.smooth = smooth
    if cap and len(rings) >= 2:
        f0 = bm.faces.new(list(reversed(rings[0])))
        f0.material_index = mat_idx
        f1 = bm.faces.new(rings[-1])
        f1.material_index = mat_idx

def bm_crystal_spire(bm, base_pos, direction, height, radius, sides=6, twist=0.0, taper=0.84, tip_frac=0.33, mat_idx=0, seed=0):
    rng = random.Random(seed)
    d = Vector(direction).normalized()
    q = Vector((0, 0, 1)).rotation_difference(d)
    rot = q.to_matrix().to_4x4()
    base = Vector(base_pos)

    radii_mult = [rng.uniform(0.84, 1.16) for _ in range(sides)]
    angles = [2.0 * math.pi * i / sides + rng.uniform(-0.07, 0.07) for i in range(sides)]

    z0 = 0.0
    z1 = height * (1.0 - tip_frac)
    z2 = height
    tip_off = Vector((rng.uniform(-0.10, 0.10) * radius, rng.uniform(-0.10, 0.10) * radius, z2))

    ring0 = []
    ring1 = []
    for i in range(sides):
        a0 = angles[i]
        a1 = angles[i] + twist
        r_b = radius * radii_mult[i]
        r_t = r_b * taper
        p0 = base + (rot @ Vector((math.cos(a0) * r_b, math.sin(a0) * r_b, z0)))
        p1 = base + (rot @ Vector((math.cos(a1) * r_t, math.sin(a1) * r_t, z1)))
        ring0.append(bm.verts.new(p0))
        ring1.append(bm.verts.new(p1))

    v_tip = bm.verts.new(base + (rot @ tip_off))
    v_bot = bm.verts.new(base)

    new_faces = []
    for i in range(sides):
        inext = (i + 1) % sides
        new_faces.append(bm.faces.new((ring0[i], ring0[inext], ring1[inext], ring1[i])))
        new_faces.append(bm.faces.new((ring1[i], ring1[inext], v_tip)))
        new_faces.append(bm.faces.new((ring0[inext], ring0[i], v_bot)))

    for f in new_faces:
        f.material_index = mat_idx
        f.smooth = False

    edges = list({e for f in new_faces for e in f.edges})
    bres = bmesh.ops.bevel(bm, geom=edges, offset=radius * 0.042, segments=1, affect='EDGES', clamp_overlap=True)
    for f in bres.get('faces', []):
        f.material_index = mat_idx
        f.smooth = False
    for f in bm.faces:
        f.smooth = False

def make_noise_pbr_mat(name, col_a, col_b, col_crevice, metallic, rough_a, rough_b, noise_scale=28.0, bump_strength=0.14):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    geom = nt.nodes.new("ShaderNodeNewGeometry")

    noise1 = nt.nodes.new("ShaderNodeTexNoise")
    noise1.inputs["Scale"].default_value = noise_scale
    noise1.inputs["Detail"].default_value = 9.0
    noise1.inputs["Roughness"].default_value = 0.65
    nt.links.new(tex_coord.outputs["Object"], noise1.inputs["Vector"])

    noise2 = nt.nodes.new("ShaderNodeTexNoise")
    noise2.inputs["Scale"].default_value = noise_scale * 3.8
    noise2.inputs["Detail"].default_value = 5.0
    nt.links.new(tex_coord.outputs["Object"], noise2.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.09

    mix_col = nt.nodes.new("ShaderNodeMix")
    mix_col.data_type = 'RGBA'
    mix_col.inputs["A"].default_value = (*col_a, 1.0)
    mix_col.inputs["B"].default_value = (*col_b, 1.0)
    nt.links.new(noise1.outputs["Fac"], mix_col.inputs["Factor"])

    pt_ramp = nt.nodes.new("ShaderNodeValToRGB")
    pt_ramp.color_ramp.elements[0].position = 0.52
    pt_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    pt_ramp.color_ramp.elements[1].position = 0.62
    pt_ramp.color_ramp.elements[1].color = (0.35, 0.35, 0.35, 1.0)
    nt.links.new(geom.outputs["Pointiness"], pt_ramp.inputs["Fac"])

    edge_col = tuple(min(1.0, c * 1.45 + 0.03) for c in col_b)
    mix_edge = nt.nodes.new("ShaderNodeMix")
    mix_edge.data_type = 'RGBA'
    mix_edge.inputs["B"].default_value = (*edge_col, 1.0)
    nt.links.new(pt_ramp.outputs["Color"], mix_edge.inputs["Factor"])
    nt.links.new(mix_col.outputs["Result"], mix_edge.inputs["A"])

    ao_ramp = nt.nodes.new("ShaderNodeValToRGB")
    ao_ramp.color_ramp.elements[0].position = 0.22
    ao_ramp.color_ramp.elements[1].position = 0.88
    nt.links.new(ao.outputs["AO"], ao_ramp.inputs["Fac"])

    mix_crev = nt.nodes.new("ShaderNodeMix")
    mix_crev.data_type = 'RGBA'
    mix_crev.inputs["A"].default_value = (*col_crevice, 1.0)
    nt.links.new(ao_ramp.outputs["Color"], mix_crev.inputs["Factor"])
    nt.links.new(mix_edge.outputs["Result"], mix_crev.inputs["B"])
    nt.links.new(mix_crev.outputs["Result"], bsdf.inputs["Base Color"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = rough_a
    mr.inputs["To Max"].default_value = rough_b
    nt.links.new(noise1.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    bsdf.inputs["Metallic"].default_value = metallic

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.004
    nt.links.new(noise2.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat

def make_crystal_procedural_mat(name="CrystalProc"):
    """
    High-contrast jewel-like faceted amethyst/electric-magenta crystal shader:
    - Alternating dark royal-amethyst vs vibrant orchid facet shading driven by
      true surface normal orientation + internal voronoi crystal fracture veins
    - Hot electric-magenta & lilac-white glow concentrated on beveled facet
      ridges and internal fracture cores so flat facets preserve crisp dark-purple
      mineral depth!
    """
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])

    # Facet orientation contrast: dot(Normal, (0.65, -0.55, 0.52)) mapped 0..1
    vmath = nt.nodes.new("ShaderNodeVectorMath")
    vmath.operation = 'DOT_PRODUCT'
    vmath.inputs[1].default_value = (0.65, -0.55, 0.52)
    nt.links.new(geom.outputs["Normal"], vmath.inputs[0])

    facet_range = nt.nodes.new("ShaderNodeMapRange")
    facet_range.inputs["From Min"].default_value = -0.85
    facet_range.inputs["From Max"].default_value = 0.95
    facet_range.inputs["To Min"].default_value = 0.0
    facet_range.inputs["To Max"].default_value = 1.0
    nt.links.new(vmath.outputs["Value"], facet_range.inputs["Value"])

    # Internal voronoi mineral fracture planes
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.feature = 'DISTANCE_TO_EDGE'
    vor.inputs["Scale"].default_value = 16.0
    nt.links.new(tex_coord.outputs["Object"], vor.inputs["Vector"])

    vein_ramp = nt.nodes.new("ShaderNodeValToRGB")
    vein_ramp.color_ramp.elements[0].position = 0.0
    vein_ramp.color_ramp.elements[0].color = (1.0, 1.0, 1.0, 1.0)
    vein_ramp.color_ramp.elements[1].position = 0.14
    vein_ramp.color_ramp.elements[1].color = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(vor.outputs["Distance"], vein_ramp.inputs["Fac"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 22.0
    noise.inputs["Detail"].default_value = 6.0
    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])

    # Combine Z height (55%) + facet angle (45%) for dramatic light/dark mineral faces
    m_z = nt.nodes.new("ShaderNodeMath")
    m_z.operation = 'MULTIPLY'
    m_z.inputs[1].default_value = 0.55
    nt.links.new(sep.outputs["Z"], m_z.inputs[0])

    m_f = nt.nodes.new("ShaderNodeMath")
    m_f.operation = 'MULTIPLY_ADD'
    m_f.inputs[1].default_value = 0.45
    nt.links.new(facet_range.outputs["Result"], m_f.inputs[0])
    nt.links.new(m_z.outputs["Value"], m_f.inputs[2])

    # Deep jewel BaseColor ramp: dark royal amethyst -> rich violet -> vivid magenta
    z_ramp = nt.nodes.new("ShaderNodeValToRGB")
    z_ramp.color_ramp.elements[0].position = 0.12
    z_ramp.color_ramp.elements[0].color = (*hex2l("#28044a"), 1.0)
    e1 = z_ramp.color_ramp.elements.new(0.45)
    e1.color = (*hex2l("#6a0da8"), 1.0)
    e2 = z_ramp.color_ramp.elements.new(0.75)
    e2.color = (*hex2l("#c91ce0"), 1.0)
    z_ramp.color_ramp.elements[1].position = 0.96
    z_ramp.color_ramp.elements[1].color = (*hex2l("#f558ff"), 1.0)
    nt.links.new(m_f.outputs["Value"], z_ramp.inputs["Fac"])

    # Sharp crystal bevel edge highlight from Pointiness
    pt_ramp = nt.nodes.new("ShaderNodeValToRGB")
    pt_ramp.color_ramp.elements[0].position = 0.53
    pt_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    pt_ramp.color_ramp.elements[1].position = 0.62
    pt_ramp.color_ramp.elements[1].color = (0.85, 0.85, 0.85, 1.0)
    nt.links.new(geom.outputs["Pointiness"], pt_ramp.inputs["Fac"])

    mix_edge = nt.nodes.new("ShaderNodeMix")
    mix_edge.data_type = 'RGBA'
    mix_edge.inputs["B"].default_value = (*hex2l("#ffadff"), 1.0)
    nt.links.new(pt_ramp.outputs["Color"], mix_edge.inputs["Factor"])
    nt.links.new(z_ramp.outputs["Color"], mix_edge.inputs["A"])
    nt.links.new(mix_edge.outputs["Result"], bsdf.inputs["Base Color"])

    # High-contrast Emissive: dark violet on shadow faces, bright electric magenta on lit faces, veins & edges!
    em_ramp = nt.nodes.new("ShaderNodeValToRGB")
    em_ramp.color_ramp.elements[0].position = 0.15
    em_ramp.color_ramp.elements[0].color = (*hex2l("#1a0233"), 1.0)
    em1 = em_ramp.color_ramp.elements.new(0.50)
    em1.color = (*hex2l("#780db8"), 1.0)
    em2 = em_ramp.color_ramp.elements.new(0.80)
    em2.color = (*hex2l("#e022f0"), 1.0)
    em_ramp.color_ramp.elements[1].position = 0.98
    em_ramp.color_ramp.elements[1].color = (*hex2l("#ff78ff"), 1.0)
    nt.links.new(m_f.outputs["Value"], em_ramp.inputs["Fac"])

    # Add subtle glowing internal fracture veins
    mix_vein = nt.nodes.new("ShaderNodeMix")
    mix_vein.data_type = 'RGBA'
    mix_vein.inputs["B"].default_value = (*hex2l("#ff5cff"), 1.0)
    vein_scale = nt.nodes.new("ShaderNodeMath")
    vein_scale.operation = 'MULTIPLY'
    vein_scale.inputs[1].default_value = 0.42
    nt.links.new(vein_ramp.outputs["Color"], vein_scale.inputs[0])
    nt.links.new(vein_scale.outputs["Value"], mix_vein.inputs["Factor"])
    nt.links.new(em_ramp.outputs["Color"], mix_vein.inputs["A"])

    # Add crisp bright ridge emission on crystal edges
    mix_em = nt.nodes.new("ShaderNodeMix")
    mix_em.data_type = 'RGBA'
    mix_em.inputs["B"].default_value = (*hex2l("#ffc2ff"), 1.0)
    nt.links.new(pt_ramp.outputs["Color"], mix_em.inputs["Factor"])
    nt.links.new(mix_vein.outputs["Result"], mix_em.inputs["A"])
    nt.links.new(mix_em.outputs["Result"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 1.0

    bsdf.inputs["Metallic"].default_value = 0.22
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = 0.08
    mr.inputs["To Max"].default_value = 0.18
    nt.links.new(noise.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat

def make_spark_mat(name="ArcSpark"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*hex2l("#a8f4ff"), 1.0)
    bsdf.inputs["Emission Color"].default_value = (*hex2l("#7aeaff"), 1.0)
    bsdf.inputs["Emission Strength"].default_value = 2.8
    bsdf.inputs["Roughness"].default_value = 0.1
    bsdf.inputs["Metallic"].default_value = 0.0
    return mat

def build_faraday_cage_frame(materials):
    bm = bmesh.new()

    x0, x1 = -0.88, -0.28
    y0, y1 = 0.56, 0.99
    z0, z1 = -0.275, 0.275
    cx, cz = (x0 + x1) * 0.5, (z0 + z1) * 0.5
    sx, sy, sz = (x1 - x0), (y1 - y0), (z1 - z0)

    frame_t = 0.027
    wire_r  = 0.0032

    bm_box(bm, g2b(cx, y0 + 0.012, cz), (sx - 0.02, sz - 0.02, 0.024), mat_idx=2, bevel=0.003)
    for rx in (x0 + 0.16, x1 - 0.16):
        bm_box(bm, g2b(rx, y0 + 0.024, cz), (0.022, sz - 0.04, 0.012), mat_idx=2, bevel=0.002)

    corners_xz = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
    for px, pz in corners_xz:
        bm_box(bm, g2b(px, (y0 + y1) * 0.5, pz), (frame_t, frame_t, sy), mat_idx=0, bevel=0.0035)

    for ry in (y0 + frame_t * 0.5, y1 - frame_t * 0.5):
        for rz in (z0, z1):
            bm_box(bm, g2b(cx, ry, rz), (sx + frame_t * 0.5, frame_t, frame_t), mat_idx=0, bevel=0.0035)
        for rx in (x0, x1):
            bm_box(bm, g2b(rx, ry, cz), (frame_t, sz + frame_t * 0.5, frame_t), mat_idx=0, bevel=0.0035)

    bm_box(bm, g2b(cx, y1 - frame_t * 0.45, cz), (0.016, sz - frame_t, 0.014), mat_idx=0, bevel=0.002)

    gus_len = 0.062
    gus_t = frame_t + 0.010
    for px, pz in corners_xz:
        sx_dir = 1.0 if px == x0 else -1.0
        sz_dir = 1.0 if pz == z0 else -1.0
        for py, sy_dir in ((y0 + 0.015, 1.0), (y1 - 0.015, -1.0)):
            bm_box(bm, g2b(px, py, pz), (gus_t, gus_t, gus_t), mat_idx=2, bevel=0.003)
            bm_box(bm, g2b(px + sx_dir * gus_len * 0.45, py, pz), (gus_len, gus_t * 0.92, gus_t * 0.88), mat_idx=2, bevel=0.002)
            bm_box(bm, g2b(px, py, pz + sz_dir * gus_len * 0.45), (gus_t * 0.92, gus_len, gus_t * 0.88), mat_idx=2, bevel=0.002)
            bm_box(bm, g2b(px, py + sy_dir * gus_len * 0.45, pz), (gus_t * 0.92, gus_t * 0.92, gus_len), mat_idx=2, bevel=0.002)
            out_z = -1.0 if pz == z0 else 1.0
            out_x = -1.0 if px == x0 else 1.0
            bm_hex_bolt(bm, g2b(px + sx_dir * 0.038, py, pz + out_z * (gus_t * 0.46)), g2b(0, 0, out_z), radius=0.0068, height=0.0045, mat_idx=0)
            bm_hex_bolt(bm, g2b(px + out_x * (gus_t * 0.46), py, pz + sz_dir * 0.038), g2b(out_x, 0, 0), radius=0.0068, height=0.0045, mat_idx=0)
            bm_hex_bolt(bm, g2b(px, py + sy_dir * 0.038, pz + out_z * (gus_t * 0.46)), g2b(0, 0, out_z), radius=0.0068, height=0.0045, mat_idx=0)

    nx_wires = 13
    ny_wires = 9
    nz_wires = 11

    for rz in (z0, z1):
        for i in range(1, nx_wires):
            wx = x0 + sx * (i / nx_wires)
            bm_cyl(bm, g2b(wx, y0 + frame_t * 0.5, rz), g2b(wx, y1 - frame_t * 0.5, rz), wire_r, segs=6, cap=False, mat_idx=1, smooth=False)
        for j in range(1, ny_wires):
            wy = y0 + sy * (j / ny_wires)
            bm_cyl(bm, g2b(x0 + frame_t * 0.5, wy, rz), g2b(x1 - frame_t * 0.5, wy, rz), wire_r, segs=6, cap=False, mat_idx=1, smooth=False)

    for rx in (x0, x1):
        for i in range(1, nz_wires):
            wz = z0 + sz * (i / nz_wires)
            bm_cyl(bm, g2b(rx, y0 + frame_t * 0.5, wz), g2b(rx, y1 - frame_t * 0.5, wz), wire_r, segs=6, cap=False, mat_idx=1, smooth=False)
        for j in range(1, ny_wires):
            wy = y0 + sy * (j / ny_wires)
            bm_cyl(bm, g2b(rx, wy, z0 + frame_t * 0.5), g2b(rx, wy, z1 - frame_t * 0.5), wire_r, segs=6, cap=False, mat_idx=1, smooth=False)

    top_y = y1 - frame_t * 0.35
    for i in range(1, nx_wires):
        wx = x0 + sx * (i / nx_wires)
        bm_cyl(bm, g2b(wx, top_y, z0 + frame_t * 0.5), g2b(wx, top_y, z1 - frame_t * 0.5), wire_r, segs=6, cap=False, mat_idx=1, smooth=False)
    for j in range(1, nz_wires):
        wz = z0 + sz * (j / nz_wires)
        bm_cyl(bm, g2b(x0 + frame_t * 0.5, top_y, wz), g2b(x1 - frame_t * 0.5, top_y, wz), wire_r, segs=6, cap=False, mat_idx=1, smooth=False)

    for px, pz in corners_xz:
        out_z = -1.0 if pz == z0 else 1.0
        bm_cyl(bm, g2b(px, y0 + 0.24, pz), g2b(px, y0 + 0.24, pz + out_z * 0.024), 0.011, 0.009, segs=10, mat_idx=3, smooth=True)

    mesh = bpy.data.meshes.new("FaradayCage_Frame")
    bm.to_mesh(mesh)
    bm.free()
    for m in materials:
        mesh.materials.append(m)
    return mesh

def build_crystal_cluster_mesh(name, spires, crystal_mat):
    bm = bmesh.new()
    for (bpos, bdir, h, r, seed) in spires:
        bm_crystal_spire(bm, bpos, bdir, h, r, sides=6, twist=0.04, taper=0.82, tip_frac=0.33, mat_idx=0, seed=seed)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(crystal_mat)
    return mesh

def build_faraday_grapple(materials, crystal_mat, spark_mat):
    bm = bmesh.new()
    # Slots: 0=BronzeFrame, 1=CopperMesh, 2=Gunmetal, 3=CopperCoil, 4=VanguardArmor, 5=RubberConduit, 6=VanguardStripe
    cy = 0.455

    # 1. Rear mounting yoke / clamp sleeve + lower cradle
    bm_box(bm, g2b(0.845, cy, 0.0), (0.098, 0.114, 0.096), mat_idx=2, bevel=0.006)
    bm_box(bm, g2b(0.855, cy - 0.056, 0.0), (0.088, 0.082, 0.042), mat_idx=2, bevel=0.005)
    for sz in (-0.058, 0.058):
        bm_box(bm, g2b(0.885, cy + 0.006, sz), (0.128, 0.020, 0.088), mat_idx=4, bevel=0.005)
        # Vanguard tactical blue-grey accent stripe matching Scavenger hull markings!
        bm_box(bm, g2b(0.885, cy - 0.016, sz + (0.0105 if sz > 0 else -0.0105)), (0.116, 0.003, 0.015), mat_idx=6, bevel=0.001)
        bm_hex_bolt(bm, g2b(0.845, cy + 0.024, sz + (0.011 if sz > 0 else -0.011)), g2b(0, 0, 1 if sz > 0 else -1), radius=0.007, height=0.004, mat_idx=2)
        bm_hex_bolt(bm, g2b(0.915, cy + 0.024, sz + (0.011 if sz > 0 else -0.011)), g2b(0, 0, 1 if sz > 0 else -1), radius=0.007, height=0.004, mat_idx=2)

    bm_box(bm, g2b(0.885, cy + 0.055, 0.0), (0.112, 0.096, 0.024), mat_idx=4, bevel=0.005)

    # 2. Inner steel core barrel + insulator flanges
    bm_cyl(bm, g2b(0.90, cy, 0.0), g2b(1.14, cy, 0.0), 0.043, 0.043, segs=20, mat_idx=2, smooth=True)
    for fx in (0.935, 1.105):
        bm_cyl(bm, g2b(fx - 0.012, cy, 0.0), g2b(fx + 0.012, cy, 0.0), 0.064, 0.064, segs=20, mat_idx=2, smooth=True)
        bm_cyl(bm, g2b(fx - 0.004, cy, 0.0), g2b(fx + 0.004, cy, 0.0), 0.067, 0.067, segs=20, mat_idx=0, smooth=True)

    # 3. Wound Copper Electromagnetic Coil (10 crisp rich copper windings)
    n_coils = 10
    for i in range(n_coils):
        tx = 0.948 + (1.092 - 0.948) * (i / (n_coils - 1))
        bm_torus(bm, g2b(tx, cy, 0.0), g2b(1, 0, 0), major_r=0.052, minor_r=0.0086, seg_maj=28, seg_min=10, mat_idx=3, smooth=True)

    # Protective gunmetal guard rails framing coil top/bottom/sides
    bm_box(bm, g2b(1.02, cy - 0.058, 0.0), (0.20, 0.048, 0.022), mat_idx=2, bevel=0.004)
    for sz in (-0.054, 0.054):
        bm_cyl(bm, g2b(0.92, cy - 0.038, sz), g2b(1.13, cy - 0.038, sz), 0.0085, 0.0085, segs=10, mat_idx=2, smooth=True)
        bm_cyl(bm, g2b(0.92, cy + 0.044, sz), g2b(1.13, cy + 0.044, sz), 0.0070, 0.0070, segs=10, mat_idx=2, smooth=True)

    # Twin curved dark armored power conduit hoses
    hose_pts = [
        g2b(0.82, cy + 0.04, 0.028),
        g2b(0.86, cy + 0.095, 0.024),
        g2b(0.95, cy + 0.105, 0.016),
        g2b(1.06, cy + 0.095, 0.012),
        g2b(1.13, cy + 0.068, 0.012),
    ]
    bm_tube_along_points(bm, hose_pts, radius=0.010, segs=10, mat_idx=5, cap=True, smooth=True)
    hose_pts2 = [
        g2b(0.83, cy + 0.035, -0.028),
        g2b(0.88, cy + 0.082, -0.025),
        g2b(0.99, cy + 0.088, -0.020),
        g2b(1.12, cy + 0.062, -0.015),
    ]
    bm_tube_along_points(bm, hose_pts2, radius=0.0075, segs=8, mat_idx=5, cap=True, smooth=True)

    # 4. Heavy Bolted Circular Wrist Actuator Turret
    bm_cyl(bm, g2b(1.115, cy, 0.0), g2b(1.192, cy, 0.0), 0.062, 0.056, segs=24, mat_idx=2, smooth=True)
    bm_cyl(bm, g2b(1.145, cy, -0.066), g2b(1.145, cy, 0.066), 0.054, 0.054, segs=20, mat_idx=2, smooth=True)
    for sz in (-0.066, 0.066):
        bm_cyl(bm, g2b(1.145, cy, sz), g2b(1.145, cy, sz + (0.010 if sz > 0 else -0.010)), 0.032, 0.028, segs=16, mat_idx=0, smooth=True)
        for k in range(6):
            ang = 2.0 * math.pi * k / 6.0
            bx = 1.145 + math.cos(ang) * 0.043
            by = cy + math.sin(ang) * 0.043
            bm_hex_bolt(bm, g2b(bx, by, sz), g2b(0, 0, 1 if sz > 0 else -1), radius=0.005, height=0.004, mat_idx=2)

    # 5. Sleek C-Curved 3-Segment Vertical Faraday Pinch Claws
    for sign in (1.0, -1.0):
        bm_cyl(bm, g2b(1.185, cy + sign * 0.040, -0.046), g2b(1.185, cy + sign * 0.040, 0.046), 0.017, 0.017, segs=14, mat_idx=2, smooth=True)
        pts = [
            Vector((1.185, cy + sign * 0.040, 0.0)),
            Vector((1.242, cy + sign * 0.088, 0.0)),
            Vector((1.305, cy + sign * 0.082, 0.0)),
            Vector((1.352, cy + sign * 0.038, 0.0)),
        ]
        widths = [0.050, 0.044, 0.036]
        thicks = [0.028, 0.024, 0.020]
        for seg_i in range(3):
            p0, p1 = pts[seg_i], pts[seg_i + 1]
            mid = (p0 + p1) * 0.5
            ang = math.atan2(p1.y - p0.y, p1.x - p0.x)
            slen = (p1 - p0).length + 0.014
            bm_box(bm, g2b(mid.x, mid.y, 0.0), (slen, widths[seg_i], thicks[seg_i]), rot_euler=(0, -ang, 0), mat_idx=2, bevel=0.0035)
            if seg_i == 0:
                for sz in (-0.027, 0.027):
                    bm_box(bm, g2b(mid.x, mid.y, sz), (slen * 0.68, 0.007, 0.018), rot_euler=(0, -ang, 0), mat_idx=4, bevel=0.002)
            if seg_i >= 1:
                pad_off = Vector((0.0, -sign * 0.013, 0.0))
                bm_box(bm, g2b(mid.x + pad_off.x, mid.y + pad_off.y, 0.0), (slen * 0.80, widths[seg_i] * 0.72, 0.010), rot_euler=(0, -ang, 0), mat_idx=3, bevel=0.002)
        for jpt in pts[1:3]:
            bm_cyl(bm, g2b(jpt.x, jpt.y, -0.028), g2b(jpt.x, jpt.y, 0.028), 0.011, 0.011, segs=12, mat_idx=0, smooth=True)

    body_mesh = bpy.data.meshes.new("FaradayGrapple_Body")
    bm.to_mesh(body_mesh)
    bm.free()
    for m in materials:
        body_mesh.materials.append(m)

    # 6. Gripped Resonance Crystal Shard (double-terminated main crystal + 2 tiny side mineral facets)
    bm_c = bmesh.new()
    bm_crystal_spire(bm_c, g2b(1.275, cy, 0.0), g2b(1, 0, 0), height=0.148, radius=0.044, sides=6, twist=0.03, taper=0.78, tip_frac=0.45, mat_idx=0, seed=101)
    bm_crystal_spire(bm_c, g2b(1.280, cy, 0.0), g2b(-1, 0, 0), height=0.072, radius=0.042, sides=6, twist=0.0, taper=0.70, tip_frac=0.55, mat_idx=0, seed=102)
    bm_crystal_spire(bm_c, g2b(1.275, cy + 0.012, 0.018), g2b(0.95, 0.22, 0.28), height=0.095, radius=0.022, sides=6, twist=0.0, taper=0.74, tip_frac=0.42, mat_idx=0, seed=103)
    bm_crystal_spire(bm_c, g2b(1.275, cy - 0.010, -0.016), g2b(0.94, -0.20, -0.26), height=0.088, radius=0.020, sides=6, twist=0.0, taper=0.74, tip_frac=0.42, mat_idx=0, seed=104)
    crys_mesh = bpy.data.meshes.new("FaradayGrapple_Crystal")
    bm_c.to_mesh(crys_mesh)
    bm_c.free()
    crys_mesh.materials.append(crystal_mat)

    # 7. Crisp delicate cyan-white resonance discharge spark at crystal tip
    bm_s = bmesh.new()
    bmesh.ops.create_icosphere(bm_s, subdivisions=2, radius=0.010, matrix=Matrix.Translation(g2b(1.425, cy, 0.0)))
    for ang in (0.32, -0.32, 0.95, -0.95, 1.55, -1.55):
        d = Vector((math.cos(ang) * 0.026, math.sin(ang) * 0.020, 0.0))
        bm_cyl(bm_s, g2b(1.422, cy, 0.0), g2b(1.422 + d.x, cy + d.y, d.z), 0.0024, 0.0006, segs=6, mat_idx=0, smooth=False)
    for f in bm_s.faces:
        f.material_index = 0
    spark_mesh = bpy.data.meshes.new("FaradayGrapple_Spark")
    bm_s.to_mesh(spark_mesh)
    bm_s.free()
    spark_mesh.materials.append(spark_mat)

    return body_mesh, crys_mesh, spark_mesh

def smart_uv_unwrap(objs, margin=0.012):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=margin, area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode='OBJECT')

def setup_cycles_bake(samples=24):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.render.bake.use_clear = True
    scene.render.bake.margin = 4
    scene.render.bake.margin_type = 'ADJACENT_FACES'

def bake_group_maps(objs, prefix, res, bake_emissive=False):
    def set_bake_target(img):
        for o in objs:
            for slot in o.material_slots:
                mat = slot.material
                if not mat or not mat.use_nodes:
                    continue
                nt = mat.node_tree
                node = nt.nodes.get("__BAKE_TARGET__")
                if node is None:
                    node = nt.nodes.new("ShaderNodeTexImage")
                    node.name = "__BAKE_TARGET__"
                node.image = img
                nt.nodes.active = node

    def do_bake(bake_type, img_name, color_space='sRGB', pass_filter=None):
        img = bpy.data.images.new(img_name, width=res, height=res, alpha=False)
        img.colorspace_settings.name = color_space
        set_bake_target(img)
        bpy.ops.object.select_all(action='DESELECT')
        for o in objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]
        kwargs = {'type': bake_type}
        if pass_filter is not None:
            kwargs['pass_filter'] = pass_filter
        bpy.ops.object.bake(**kwargs)
        path = os.path.join(TEX_DIR, f"{img_name}.png")
        img.filepath_raw = path
        img.file_format = 'PNG'
        img.save()
        return img, path

    orig_metallics = {}
    for o in objs:
        for slot in o.material_slots:
            mat = slot.material
            if mat and mat.use_nodes:
                bsdf = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
                if bsdf:
                    orig_metallics[mat.name] = bsdf.inputs["Metallic"].default_value
                    bsdf.inputs["Metallic"].default_value = 0.0

    col_img, col_path = do_bake('DIFFUSE', f"{prefix}_basecolor", 'sRGB', pass_filter={'COLOR'})

    orig_em = {}
    for o in objs:
        for slot in o.material_slots:
            mat = slot.material
            if mat and mat.use_nodes:
                bsdf = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
                if bsdf:
                    mval = orig_metallics.get(mat.name, 0.0)
                    bsdf.inputs["Metallic"].default_value = mval
                    em_in = bsdf.inputs["Emission Color"]
                    em_str = bsdf.inputs["Emission Strength"]
                    orig_em[mat.name] = (
                        [l.from_socket for l in em_in.links],
                        tuple(em_in.default_value),
                        em_str.default_value,
                    )
                    for l in list(em_in.links):
                        mat.node_tree.links.remove(l)
                    em_in.default_value = (mval, mval, mval, 1.0)
                    em_str.default_value = 1.0

    met_img, met_path = do_bake('EMIT', f"{prefix}_metallic", 'Non-Color')

    for o in objs:
        for slot in o.material_slots:
            mat = slot.material
            if mat and mat.use_nodes and mat.name in orig_em:
                bsdf = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
                if bsdf:
                    from_socks, def_col, def_str = orig_em[mat.name]
                    bsdf.inputs["Emission Color"].default_value = def_col
                    bsdf.inputs["Emission Strength"].default_value = def_str
                    for sock in from_socks:
                        mat.node_tree.links.new(sock, bsdf.inputs["Emission Color"])

    rough_img, rough_path = do_bake('ROUGHNESS', f"{prefix}_roughness", 'Non-Color')
    ao_img, ao_path = do_bake('AO', f"{prefix}_ao", 'Non-Color')
    norm_img, norm_path = do_bake('NORMAL', f"{prefix}_normal", 'Non-Color')

    emit_path = None
    if bake_emissive:
        _, emit_path = do_bake('EMIT', f"{prefix}_emissive", 'sRGB')

    orm_path = os.path.join(TEX_DIR, f"{prefix}_orm.png")
    from PIL import Image
    im_ao = Image.open(ao_path).convert('L')
    im_rg = Image.open(rough_path).convert('L')
    im_mt = Image.open(met_path).convert('L')
    Image.merge('RGB', (im_ao, im_rg, im_mt)).save(orm_path, optimize=True)

    return {
        "basecolor": col_path,
        "orm": orm_path,
        "normal": norm_path,
        "emissive": emit_path,
    }

def make_baked_gltf_material(name, maps, emissive_strength=1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    t_col = nt.nodes.new("ShaderNodeTexImage")
    t_col.image = bpy.data.images.load(maps["basecolor"])
    t_col.image.colorspace_settings.name = 'sRGB'
    nt.links.new(t_col.outputs["Color"], bsdf.inputs["Base Color"])

    t_orm = nt.nodes.new("ShaderNodeTexImage")
    t_orm.image = bpy.data.images.load(maps["orm"])
    t_orm.image.colorspace_settings.name = 'Non-Color'
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    gltf_ao_grp = bpy.data.node_groups.get("glTF Material Output")
    if gltf_ao_grp is None:
        gltf_ao_grp = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        gltf_ao_grp.interface.new_socket(name="Occlusion", in_out='INPUT', socket_type='NodeSocketFloat')
    ao_node = nt.nodes.new("ShaderNodeGroup")
    ao_node.node_tree = gltf_ao_grp
    nt.links.new(sep.outputs["Red"], ao_node.inputs["Occlusion"])

    t_norm = nt.nodes.new("ShaderNodeTexImage")
    t_norm.image = bpy.data.images.load(maps["normal"])
    t_norm.image.colorspace_settings.name = 'Non-Color'
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 0.85
    nt.links.new(t_norm.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if maps.get("emissive"):
        t_em = nt.nodes.new("ShaderNodeTexImage")
        t_em.image = bpy.data.images.load(maps["emissive"])
        t_em.image.colorspace_settings.name = 'sRGB'
        nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emissive_strength

    return mat

def assign_single_mat(objs, mat):
    for o in objs:
        o.data.materials.clear()
        o.data.materials.append(mat)

def main():
    clear_scene()
    setup_cycles_bake(samples=24)

    # Deeper oxidized bronze cage frame + exact Scavenger Vanguard armor & tactical stripe!
    mat_bronze_frame = make_noise_pbr_mat(
        "WeatheredBronzeFrame",
        col_a=hex2l("#542d19"), col_b=hex2l("#754226"), col_crevice=hex2l("#211007"),
        metallic=0.78, rough_a=0.46, rough_b=0.62, noise_scale=26.0, bump_strength=0.16
    )
    mat_copper_mesh = make_noise_pbr_mat(
        "CopperWireMesh",
        col_a=hex2l("#6a3b20"), col_b=hex2l("#915330"), col_crevice=hex2l("#2d170b"),
        metallic=0.84, rough_a=0.42, rough_b=0.56, noise_scale=42.0, bump_strength=0.10
    )
    mat_gunmetal = make_noise_pbr_mat(
        "DarkGunmetal",
        col_a=hex2l("#292e36"), col_b=hex2l("#3f4650"), col_crevice=hex2l("#101317"),
        metallic=0.85, rough_a=0.38, rough_b=0.54, noise_scale=32.0, bump_strength=0.15
    )
    mat_copper_coil = make_noise_pbr_mat(
        "WoundCopperCoil",
        col_a=hex2l("#944920"), col_b=hex2l("#c76e38"), col_crevice=hex2l("#381808"),
        metallic=0.90, rough_a=0.30, rough_b=0.44, noise_scale=58.0, bump_strength=0.14
    )
    mat_vanguard_armor = make_noise_pbr_mat(
        "VanguardArmor",
        col_a=hex2l("#8d8b81"), col_b=hex2l("#aba89d"), col_crevice=hex2l("#42413c"),
        metallic=0.18, rough_a=0.52, rough_b=0.68, noise_scale=24.0, bump_strength=0.14
    )
    mat_conduit = make_noise_pbr_mat(
        "RubberConduit",
        col_a=hex2l("#1a1d22"), col_b=hex2l("#2b2f36"), col_crevice=hex2l("#0a0b0d"),
        metallic=0.10, rough_a=0.68, rough_b=0.84, noise_scale=62.0, bump_strength=0.18
    )
    mat_vanguard_stripe = make_noise_pbr_mat(
        "VanguardStripe",
        col_a=hex2l("#33465c"), col_b=hex2l("#48607a"), col_crevice=hex2l("#1a2430"),
        metallic=0.22, rough_a=0.48, rough_b=0.62, noise_scale=30.0, bump_strength=0.10
    )
    metal_mats = [mat_bronze_frame, mat_copper_mesh, mat_gunmetal, mat_copper_coil, mat_vanguard_armor, mat_conduit, mat_vanguard_stripe]

    mat_crystal_proc = make_crystal_procedural_mat("CrystalProc")
    mat_spark = make_spark_mat("ArcSpark")

    cage_root = add_empty("FaradayCage", location=(0, 0, 0))
    grapple_root = add_empty("FaradayGrapple", location=(0, 0, 0))

    cage_mesh = build_faraday_cage_frame(metal_mats)
    cage_obj = add_obj("FaradayCage_Frame", cage_mesh, parent=cage_root)

    # Rich, bold faceted amethyst crystal clusters inside FaradayCage (pivots at y=0.58)
    shard_specs = [
        ("Shard_0", g2b(-0.44, 0.58, -0.060), [
            ((0.0, 0.0, 0.0),      (0.10, -0.08, 1.0), 0.31, 0.068, 11),
            ((0.048, 0.025, 0.0),  (0.32, 0.20, 1.0),  0.24, 0.050, 12),
            ((-0.044, -0.032, 0.0),(-0.28, -0.22, 1.0),0.21, 0.046, 13),
            ((0.012, -0.048, 0.0), (0.08, -0.34, 1.0), 0.18, 0.040, 14),
        ]),
        ("Shard_1", g2b(-0.72, 0.58, 0.058), [
            ((0.0, 0.0, 0.0),      (-0.12, 0.10, 1.0), 0.30, 0.066, 21),
            ((-0.046, -0.028, 0.0),(-0.34, -0.18, 1.0),0.23, 0.048, 22),
            ((0.040, 0.034, 0.0),  (0.28, 0.24, 1.0),  0.20, 0.044, 23),
            ((-0.014, 0.046, 0.0), (-0.10, 0.35, 1.0), 0.17, 0.038, 24),
        ]),
        ("Shard_2", g2b(-0.58, 0.58, 0.004), [
            ((0.0, 0.0, 0.0),      (0.03, 0.02, 1.0),  0.40, 0.082, 31),
            ((0.054, -0.036, 0.0), (0.28, -0.24, 1.0), 0.28, 0.056, 32),
            ((-0.052, 0.034, 0.0), (-0.28, 0.22, 1.0), 0.27, 0.054, 33),
            ((0.024, 0.054, 0.0),  (0.16, 0.30, 1.0),  0.23, 0.046, 34),
            ((-0.026, -0.050, 0.0),(-0.18, -0.28, 1.0),0.22, 0.044, 35),
        ]),
    ]
    shard_objs = []
    for sname, sloc, spires in shard_specs:
        smesh = build_crystal_cluster_mesh(sname, spires, mat_crystal_proc)
        sobj = add_obj(sname, smesh, parent=cage_root, location=sloc)
        shard_objs.append(sobj)

    grap_body_mesh, grap_crys_mesh, grap_spark_mesh = build_faraday_grapple(metal_mats, mat_crystal_proc, mat_spark)
    grap_body_obj = add_obj("FaradayGrapple_Body", grap_body_mesh, parent=grapple_root)
    grap_crys_obj = add_obj("FaradayGrapple_Crystal", grap_crys_mesh, parent=grapple_root)
    grap_spark_obj = add_obj("FaradayGrapple_Spark", grap_spark_mesh, parent=grapple_root)

    metal_objs = [cage_obj, grap_body_obj]
    crystal_objs = shard_objs + [grap_crys_obj]

    smart_uv_unwrap(metal_objs, margin=0.008)
    smart_uv_unwrap(crystal_objs, margin=0.015)

    metal_maps = bake_group_maps(metal_objs, "faraday_metal", res=2048, bake_emissive=False)
    crystal_maps = bake_group_maps(crystal_objs, "resonance_crystal", res=1024, bake_emissive=True)

    baked_metal_mat = make_baked_gltf_material("FaradayMetal_Baked", metal_maps, emissive_strength=0.0)
    baked_crystal_mat = make_baked_gltf_material("ResonanceCrystal_Baked", crystal_maps, emissive_strength=1.08)
    assign_single_mat(metal_objs, baked_metal_mat)
    assign_single_mat(crystal_objs, baked_crystal_mat)

    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format='GLB',
        export_apply=False,
        export_yup=True,
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
        export_image_format='AUTO',
        export_jpeg_quality=90,
        export_extras=False,
        export_cameras=False,
        export_lights=False,
    )
    print("Exported:", OUT_GLB, "size:", os.path.getsize(OUT_GLB), "bytes")

if __name__ == "__main__":
    main()
