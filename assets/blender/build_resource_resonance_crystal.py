import bpy
import bmesh
import math
import os
import random
import struct
import numpy as np
from PIL import Image
from mathutils import Vector, Matrix, Euler

# ==============================================================================
# Resonance Crystal Resource Node — v5 Master 2K Cycles PBR Builder
# ==============================================================================
WORK_DIR = "/workspace/starsim-all-assets/resource_resonance_crystal/work"
VERSION = os.environ.get("CRYSTAL_VERSION", "v6")
TEX_DIR = os.path.join(WORK_DIR, f"tex_{VERSION}")
OUT_GLB = os.environ.get("CRYSTAL_OUT_GLB", os.path.join(WORK_DIR, f"resonance_{VERSION}.glb"))
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)

TARGET_HEIGHT = 2.2969
TEX_SIZE = int(os.environ.get("CRYSTAL_TEX_SIZE", "2048"))
BAKE_SAMPLES = int(os.environ.get("CRYSTAL_BAKE_SAMPLES", "24"))
BAKE_EMIT_MAX = 2.0

rng = random.Random(42)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = BAKE_SAMPLES
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 2
scene.cycles.ao_bounces = 2

# ==============================================================================
# 1. GEOMETRY BUILDERS
# ==============================================================================
def make_crystal(
    name,
    base_pos,
    length,
    radius,
    tilt_x_deg=0.0,
    tilt_y_deg=0.0,
    spin_z_deg=0.0,
    sides=6,
    tip_ratio=0.28,
    double_terminated=False,
    bottom_tip_ratio=0.16,
    taper_top=0.95,
    taper_bot=0.86,
    bevel_width=0.0085,
    mat=None,
    seed=0,
):
    """Crisp faceted hexagonal crystal prism with beveled ridges & internal facet attributes."""
    r_local = random.Random(seed + 100)
    bm = bmesh.new()

    ang_offsets = [r_local.uniform(-0.07, 0.07) for _ in range(sides)]
    rad_scales = [r_local.uniform(0.92, 1.09) for _ in range(sides)]

    def ring_pts(z, r_scale, twist=0.0):
        pts = []
        for i in range(sides):
            a = (2.0 * math.pi * i / sides) + ang_offsets[i] + twist
            rr = radius * r_scale * rad_scales[i]
            pts.append(Vector((rr * math.cos(a), rr * math.sin(a), z)))
        return pts

    z_bot = 0.0
    z_low = length * (bottom_tip_ratio if double_terminated else 0.0)
    z_mid = length * 0.48
    z_sh = length * (1.0 - tip_ratio)
    z_top = length

    rings = []
    if double_terminated:
        v_bot_tip = bm.verts.new(Vector((r_local.uniform(-0.015, 0.015)*radius, r_local.uniform(-0.015, 0.015)*radius, z_bot)))
        rings.append([bm.verts.new(p) for p in ring_pts(z_low, taper_bot, 0.0)])
    else:
        rings.append([bm.verts.new(p) for p in ring_pts(z_bot, taper_bot * 1.04, 0.0)])

    rings.append([bm.verts.new(p) for p in ring_pts(z_mid, 1.0, 0.015)])
    rings.append([bm.verts.new(p) for p in ring_pts(z_sh, taper_top, 0.03)])

    v_top_tip = bm.verts.new(Vector((r_local.uniform(-0.025, 0.025)*radius, r_local.uniform(-0.025, 0.025)*radius, z_top)))

    for ri in range(len(rings) - 1):
        r0, r1 = rings[ri], rings[ri + 1]
        for i in range(sides):
            ni = (i + 1) % sides
            bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))

    r_top = rings[-1]
    for i in range(sides):
        ni = (i + 1) % sides
        bm.faces.new((r_top[i], r_top[ni], v_top_tip))

    r_bot = rings[0]
    if double_terminated:
        for i in range(sides):
            ni = (i + 1) % sides
            bm.faces.new((r_bot[ni], r_bot[i], v_bot_tip))
    else:
        bm.faces.new(list(reversed(r_bot)))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    sharp_edges = [e for e in bm.edges if e.calc_face_angle(0.0) > math.radians(16.0)]
    if bevel_width > 0.0 and sharp_edges:
        res = bmesh.ops.bevel(
            bm,
            geom=sharp_edges,
            offset=min(bevel_width, radius * 0.11),
            segments=1,
            profile=0.5,
            affect='EDGES',
            clamp_overlap=True,
        )
        bevel_faces = set(res.get("faces", []))
    else:
        bevel_faces = set()

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    # Attr "c_data": R = h_norm (0=base, 1=tip), G = ridge bevel mask, B = per-face contrast, A = crown_up
    col_layer = bm.loops.layers.color.new("c_data")
    face_rand = {}
    for f in bm.faces:
        ang = math.atan2(f.normal.y, f.normal.x)
        # Dramatic alternating amethyst-vs-orchid facet contrast
        base_f = 0.52 + 0.46 * math.sin(ang * 3.0 + seed * 1.9)
        face_rand[f] = max(0.02, min(0.98, base_f + r_local.uniform(-0.10, 0.10)))

    for f in bm.faces:
        is_bevel = 1.0 if f in bevel_faces else 0.0
        fr = face_rand[f]
        crown_up = max(0.0, min(1.0, (f.normal.z - 0.16) * 1.75))
        for loop in f.loops:
            h_norm = max(0.0, min(1.0, loop.vert.co.z / max(length, 1e-5)))
            loop[col_layer] = (h_norm, is_bevel, fr, crown_up)

    rot = Euler((math.radians(tilt_x_deg), math.radians(tilt_y_deg), math.radians(spin_z_deg)), 'XYZ').to_matrix().to_4x4()
    mat_w = Matrix.Translation(Vector(base_pos)) @ rot
    bmesh.ops.transform(bm, matrix=mat_w, verts=bm.verts)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    for p in mesh.polygons:
        p.use_smooth = False

    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    if mat:
        obj.data.materials.append(mat)
    return obj


def make_basalt_rock(
    name,
    center,
    scale_xyz,
    rot_deg=(0, 0, 0),
    bevel_width=0.010,
    top_taper=0.84,
    crag_amp=0.14,
    chisel_cuts=3,
    mat=None,
    seed=0,
):
    """Build a craggy, chiseled, flat-faceted volcanic basalt slab/crag."""
    r_local = random.Random(seed + 500)
    bm = bmesh.new()

    sides = r_local.choice([5, 6, 7])
    sx, sy, sz = scale_xyz

    def make_ring(z_frac, r_mult, jitter_z):
        pts = []
        for i in range(sides):
            a = (2.0 * math.pi * i / sides) + r_local.uniform(-0.20, 0.20)
            rr = r_mult * r_local.uniform(0.80, 1.20)
            x = math.cos(a) * sx * rr
            y = math.sin(a) * sy * rr
            z = z_frac * sz + r_local.uniform(-jitter_z, jitter_z) * sz
            if z_frac == 0.0:
                z = 0.0
            pts.append(bm.verts.new(Vector((x, y, z))))
        return pts

    r0 = make_ring(0.0, 1.06, 0.0)
    r1 = make_ring(0.55, 1.02, crag_amp * 0.45)
    r2 = make_ring(0.96, top_taper, crag_amp * 0.65)

    for i in range(sides):
        ni = (i + 1) % sides
        bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
        bm.faces.new((r1[i], r1[ni], r2[ni], r2[i]))

    top_center = bm.verts.new(Vector((
        r_local.uniform(-0.20, 0.20) * sx,
        r_local.uniform(-0.20, 0.20) * sy,
        sz * (1.0 + r_local.uniform(-0.06, 0.12)),
    )))
    for i in range(sides):
        ni = (i + 1) % sides
        bm.faces.new((r2[i], r2[ni], top_center))

    bm.faces.new(list(reversed(r0)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    for _ in range(chisel_cuts):
        ang = r_local.uniform(0, 2.0 * math.pi)
        nz = r_local.uniform(0.28, 0.72)
        n_xy = math.sqrt(max(1.0 - nz * nz, 0.01))
        plane_no = Vector((math.cos(ang) * n_xy, math.sin(ang) * n_xy, nz)).normalized()
        plane_co = Vector((
            math.cos(ang) * sx * r_local.uniform(0.40, 0.72),
            math.sin(ang) * sy * r_local.uniform(0.40, 0.72),
            sz * r_local.uniform(0.58, 0.88),
        ))
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(
            bm,
            geom=geom,
            plane_co=plane_co,
            plane_no=plane_no,
            clear_outer=True,
            clear_inner=False,
        )
        boundary_edges = [e for e in bm.edges if e.is_boundary]
        if boundary_edges:
            bmesh.ops.contextual_create(bm, geom=boundary_edges)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    sharp_edges = [e for e in bm.edges if e.calc_face_angle(0.0) > math.radians(24.0)]
    if bevel_width > 0.0 and sharp_edges:
        res = bmesh.ops.bevel(
            bm,
            geom=sharp_edges,
            offset=bevel_width,
            segments=1,
            profile=0.5,
            affect='EDGES',
            clamp_overlap=True,
        )
        bevel_faces = set(res.get("faces", []))
    else:
        bevel_faces = set()

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    col_layer = bm.loops.layers.color.new("c_data")
    min_z = min((v.co.z for v in bm.verts), default=0.0)
    max_z = max((v.co.z for v in bm.verts), default=1.0)
    span_z = max(max_z - min_z, 1e-4)

    for f in bm.faces:
        is_bevel = 1.0 if f in bevel_faces else 0.0
        up_fac = max(0.0, f.normal.z)
        for loop in f.loops:
            h_norm = max(0.0, min(1.0, (loop.vert.co.z - min_z) / span_z))
            loop[col_layer] = (h_norm, is_bevel, up_fac, 0.0)

    rot = Euler([math.radians(a) for a in rot_deg], 'XYZ').to_matrix().to_4x4()
    mat_w = Matrix.Translation(Vector(center)) @ rot
    bmesh.ops.transform(bm, matrix=mat_w, verts=bm.verts)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    for p in mesh.polygons:
        p.use_smooth = False

    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    if mat:
        obj.data.materials.append(mat)
    return obj


def make_lightning_arc(name, p_start, p_end, radius=0.0068, segments=12, jitter=0.044, mat=None, seed=0):
    """Build a crisp jagged 3D emissive electric arc between two points."""
    r_local = random.Random(seed + 900)
    p0 = Vector(p_start)
    p1 = Vector(p_end)
    axis = (p1 - p0)
    fwd = axis.normalized()
    up_ref = Vector((0, 1, 0)) if abs(fwd.y) < 0.9 else Vector((1, 0, 0))
    side1 = fwd.cross(up_ref).normalized()
    side2 = fwd.cross(side1).normalized()

    pts = []
    for i in range(segments + 1):
        t = i / segments
        p = p0.lerp(p1, t)
        if 0 < i < segments:
            env = math.sin(math.pi * t)
            p += side1 * r_local.uniform(-jitter, jitter) * env
            p += side2 * r_local.uniform(-jitter, jitter) * env
        pts.append(p)

    bm = bmesh.new()
    rings = []
    n_circ = 5
    for idx, p in enumerate(pts):
        t = idx / segments
        rad = radius * (1.15 - 0.25 * math.sin(math.pi * t))
        tang = (pts[idx + 1] - p).normalized() if idx < len(pts) - 1 else (p - pts[idx - 1]).normalized()
        u = tang.cross(Vector((0, 1, 0)) if abs(tang.y) < 0.9 else Vector((1, 0, 0))).normalized()
        v = tang.cross(u).normalized()
        ring = []
        for k in range(n_circ):
            ang = 2.0 * math.pi * k / n_circ
            ring.append(bm.verts.new(p + (u * math.cos(ang) + v * math.sin(ang)) * rad))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(n_circ):
            nk = (k + 1) % n_circ
            bm.faces.new((r0[k], r0[nk], r1[nk], r1[k]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    col_layer = bm.loops.layers.color.new("c_data")
    for f in bm.faces:
        for loop in f.loops:
            loop[col_layer] = (1.0, 1.0, 1.0, 1.0)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    if mat:
        obj.data.materials.append(mat)
    return obj


# ==============================================================================
# 2. PROCEDURAL CYCLES MATERIALS (RICH ROYAL AMETHYST + LUMINOUS CORE + BASALT)
# ==============================================================================
def make_crystal_material():
    mat = bpy.data.materials.new("Crystal_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # R=h_norm (0=base, 1=tip), G=ridge_bevel, B=facet_contrast, A=crown_up
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "c_data"
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(attr.outputs["Color"], sep.inputs["Color"])

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")

    # Smooth diagonal internal refraction streaks (gives authentic translucent crystal depth)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (2.8, 2.8, 1.05)
    mapping.inputs["Rotation"].default_value = (0.35, 0.55, 0.40)
    nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])

    n_int = nt.nodes.new("ShaderNodeTexNoise")
    n_int.inputs["Scale"].default_value = 2.8
    n_int.inputs["Detail"].default_value = 4.0
    n_int.inputs["Roughness"].default_value = 0.42
    nt.links.new(mapping.outputs["Vector"], n_int.inputs["Vector"])

    m_noise = nt.nodes.new("ShaderNodeMath")
    m_noise.operation = 'MULTIPLY_ADD'
    m_noise.inputs[1].default_value = 0.30
    nt.links.new(n_int.outputs["Fac"], m_noise.inputs[0])
    nt.links.new(sep.outputs["Red"], m_noise.inputs[2])

    m_facet = nt.nodes.new("ShaderNodeMath")
    m_facet.operation = 'MULTIPLY_ADD'
    m_facet.inputs[1].default_value = 0.40
    nt.links.new(sep.outputs["Blue"], m_facet.inputs[0])
    nt.links.new(m_noise.outputs["Value"], m_facet.inputs[2])

    norm_f = nt.nodes.new("ShaderNodeMapRange")
    norm_f.clamp = True
    norm_f.inputs["From Min"].default_value = 0.14
    norm_f.inputs["From Max"].default_value = 1.42
    norm_f.inputs["To Min"].default_value = 0.0
    norm_f.inputs["To Max"].default_value = 1.0
    nt.links.new(m_facet.outputs["Value"], norm_f.inputs["Value"])

    # Deep, jewel-toned royal amethyst albedo ramp (rich dark purple upper facets -> luminous hot pink base)
    ramp_alb = nt.nodes.new("ShaderNodeValToRGB")
    ramp_alb.color_ramp.elements[0].position = 0.04
    ramp_alb.color_ramp.elements[0].color = (1.0, 0.28, 0.78, 1.0)    # hot luminous pink base
    ramp_alb.color_ramp.elements[1].position = 0.96
    ramp_alb.color_ramp.elements[1].color = (0.055, 0.008, 0.16, 1.0) # deep royal amethyst shadow
    e1 = ramp_alb.color_ramp.elements.new(0.22)
    e1.color = (0.62, 0.06, 0.56, 1.0)   # vivid magenta-orchid
    e2 = ramp_alb.color_ramp.elements.new(0.46)
    e2.color = (0.20, 0.020, 0.38, 1.0)  # rich violet
    e3 = ramp_alb.color_ramp.elements.new(0.72)
    e3.color = (0.10, 0.012, 0.26, 1.0)  # deep purple facet
    nt.links.new(norm_f.outputs["Result"], ramp_alb.inputs["Fac"])

    # Bright pale-lavender sheen on upper pyramid crown facets
    mix_crown = nt.nodes.new("ShaderNodeMix")
    mix_crown.data_type = 'RGBA'
    mix_crown.blend_type = 'SCREEN'
    mix_crown.inputs["B"].default_value = (0.48, 0.26, 0.65, 1.0)
    nt.links.new(attr.outputs["Alpha"], mix_crown.inputs["Factor"])
    nt.links.new(ramp_alb.outputs["Color"], mix_crown.inputs["A"])

    # Razor-clean bright lavender-white highlights on straight beveled crystal ridges
    mix_ridge = nt.nodes.new("ShaderNodeMix")
    mix_ridge.data_type = 'RGBA'
    mix_ridge.inputs["B"].default_value = (0.95, 0.76, 1.0, 1.0)
    nt.links.new(sep.outputs["Green"], mix_ridge.inputs["Factor"])
    nt.links.new(mix_crown.outputs["Result"], mix_ridge.inputs["A"])
    nt.links.new(mix_ridge.outputs["Result"], bsdf.inputs["Base Color"])

    r_map = nt.nodes.new("ShaderNodeMapRange")
    r_map.inputs["From Min"].default_value = 0.2
    r_map.inputs["From Max"].default_value = 0.8
    r_map.inputs["To Min"].default_value = 0.08
    r_map.inputs["To Max"].default_value = 0.19
    nt.links.new(n_int.outputs["Fac"], r_map.inputs["Value"])

    r_ridge = nt.nodes.new("ShaderNodeMix")
    r_ridge.data_type = 'FLOAT'
    r_ridge.inputs["B"].default_value = 0.04
    nt.links.new(sep.outputs["Green"], r_ridge.inputs["Factor"])
    nt.links.new(r_map.outputs["Result"], r_ridge.inputs["A"])
    nt.links.new(r_ridge.outputs["Result"], bsdf.inputs["Roughness"])

    bsdf.inputs["Metallic"].default_value = 0.20

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.035
    bump.inputs["Distance"].default_value = 0.004
    nt.links.new(n_int.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Concentrated hot-pink base glow + deep royal purple upper body + crisp ridge rim
    base_glow = nt.nodes.new("ShaderNodeMapRange")
    base_glow.clamp = True
    base_glow.inputs["From Min"].default_value = 0.0
    base_glow.inputs["From Max"].default_value = 0.48
    base_glow.inputs["To Min"].default_value = 1.0
    base_glow.inputs["To Max"].default_value = 0.03
    nt.links.new(sep.outputs["Red"], base_glow.inputs["Value"])

    pow_glow = nt.nodes.new("ShaderNodeMath")
    pow_glow.operation = 'POWER'
    pow_glow.inputs[1].default_value = 1.95
    nt.links.new(base_glow.outputs["Result"], pow_glow.inputs[0])

    n_mod = nt.nodes.new("ShaderNodeMapRange")
    n_mod.clamp = True
    n_mod.inputs["From Min"].default_value = 0.22
    n_mod.inputs["From Max"].default_value = 0.78
    n_mod.inputs["To Min"].default_value = 0.50
    n_mod.inputs["To Max"].default_value = 1.40
    nt.links.new(n_int.outputs["Fac"], n_mod.inputs["Value"])

    mod_glow = nt.nodes.new("ShaderNodeMath")
    mod_glow.operation = 'MULTIPLY'
    nt.links.new(pow_glow.outputs["Value"], mod_glow.inputs[0])
    nt.links.new(n_mod.outputs["Result"], mod_glow.inputs[1])

    ridge_add = nt.nodes.new("ShaderNodeMath")
    ridge_add.operation = 'MULTIPLY_ADD'
    ridge_add.inputs[1].default_value = 0.28
    nt.links.new(sep.outputs["Green"], ridge_add.inputs[0])
    nt.links.new(mod_glow.outputs["Value"], ridge_add.inputs[2])

    em_ramp = nt.nodes.new("ShaderNodeValToRGB")
    em_ramp.color_ramp.elements[0].position = 0.04
    em_ramp.color_ramp.elements[0].color = (0.035, 0.005, 0.09, 1.0)
    em_ramp.color_ramp.elements[1].position = 0.96
    em_ramp.color_ramp.elements[1].color = (1.0, 0.44, 0.88, 1.0)
    ee1 = em_ramp.color_ramp.elements.new(0.30)
    ee1.color = (0.36, 0.035, 0.40, 1.0)
    ee2 = em_ramp.color_ramp.elements.new(0.66)
    ee2.color = (0.94, 0.17, 0.75, 1.0)
    nt.links.new(ridge_add.outputs["Value"], em_ramp.inputs["Fac"])

    nt.links.new(em_ramp.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.58
    return mat


def make_basalt_material():
    mat = bpy.data.materials.new("Basalt_Mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "c_data"
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(attr.outputs["Color"], sep.inputs["Color"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = 0.30

    n_rock = nt.nodes.new("ShaderNodeTexNoise")
    n_rock.inputs["Scale"].default_value = 12.0
    n_rock.inputs["Detail"].default_value = 9.0
    n_rock.inputs["Roughness"].default_value = 0.68
    nt.links.new(tex_coord.outputs["Object"], n_rock.inputs["Vector"])

    warp = nt.nodes.new("ShaderNodeMix")
    warp.data_type = 'VECTOR'
    warp.inputs["Factor"].default_value = 0.16
    nt.links.new(tex_coord.outputs["Object"], warp.inputs["A"])
    nt.links.new(n_rock.outputs["Color"], warp.inputs["B"])

    vor_crack = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_crack.feature = 'DISTANCE_TO_EDGE'
    vor_crack.inputs["Scale"].default_value = 8.5
    nt.links.new(warp.outputs["Result"], vor_crack.inputs["Vector"])

    crack_ramp = nt.nodes.new("ShaderNodeValToRGB")
    crack_ramp.color_ramp.elements[0].position = 0.0
    crack_ramp.color_ramp.elements[0].color = (0.28, 0.28, 0.28, 1.0)
    crack_ramp.color_ramp.elements[1].position = 0.06
    crack_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(vor_crack.outputs["Distance"], crack_ramp.inputs["Fac"])

    val_mix = nt.nodes.new("ShaderNodeMath")
    val_mix.operation = 'MULTIPLY_ADD'
    val_mix.inputs[1].default_value = 0.32
    nt.links.new(n_rock.outputs["Fac"], val_mix.inputs[0])
    nt.links.new(sep.outputs["Blue"], val_mix.inputs[2])

    add_edge = nt.nodes.new("ShaderNodeMath")
    add_edge.operation = 'MULTIPLY_ADD'
    add_edge.inputs[1].default_value = 0.56
    nt.links.new(sep.outputs["Green"], add_edge.inputs[0])
    nt.links.new(val_mix.outputs["Value"], add_edge.inputs[2])

    mul_ao = nt.nodes.new("ShaderNodeMath")
    mul_ao.operation = 'MULTIPLY'
    nt.links.new(add_edge.outputs["Value"], mul_ao.inputs[0])
    nt.links.new(ao.outputs["AO"], mul_ao.inputs[1])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.12
    ramp.color_ramp.elements[0].color = (0.008, 0.009, 0.012, 1.0)
    ramp.color_ramp.elements[1].position = 0.95
    ramp.color_ramp.elements[1].color = (0.138, 0.145, 0.164, 1.0)
    em = ramp.color_ramp.elements.new(0.48)
    em.color = (0.036, 0.039, 0.047, 1.0)
    nt.links.new(mul_ao.outputs["Value"], ramp.inputs["Fac"])

    mix_crk = nt.nodes.new("ShaderNodeMix")
    mix_crk.data_type = 'RGBA'
    mix_crk.blend_type = 'MULTIPLY'
    mix_crk.inputs["Factor"].default_value = 0.40
    nt.links.new(ramp.outputs["Color"], mix_crk.inputs["A"])
    nt.links.new(crack_ramp.outputs["Color"], mix_crk.inputs["B"])
    nt.links.new(mix_crk.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Metallic"].default_value = 0.05
    r_map = nt.nodes.new("ShaderNodeMapRange")
    r_map.inputs["From Min"].default_value = 0.2
    r_map.inputs["From Max"].default_value = 0.8
    r_map.inputs["To Min"].default_value = 0.70
    r_map.inputs["To Max"].default_value = 0.93
    nt.links.new(n_rock.outputs["Fac"], r_map.inputs["Value"])
    nt.links.new(r_map.outputs["Result"], bsdf.inputs["Roughness"])

    b1 = nt.nodes.new("ShaderNodeBump")
    b1.inputs["Strength"].default_value = 0.65
    b1.inputs["Distance"].default_value = 0.016
    nt.links.new(n_rock.outputs["Fac"], b1.inputs["Height"])

    b2 = nt.nodes.new("ShaderNodeBump")
    b2.inputs["Strength"].default_value = 0.45
    b2.inputs["Distance"].default_value = 0.012
    nt.links.new(crack_ramp.outputs["Color"], b2.inputs["Height"])
    nt.links.new(b1.outputs["Normal"], b2.inputs["Normal"])
    nt.links.new(b2.outputs["Normal"], bsdf.inputs["Normal"])

    v_dist = nt.nodes.new("ShaderNodeVectorMath")
    v_dist.operation = 'DISTANCE'
    v_dist.inputs[1].default_value = (0.0, 0.0, 0.66)
    nt.links.new(geom.outputs["Position"], v_dist.inputs[0])

    crater_falloff = nt.nodes.new("ShaderNodeMapRange")
    crater_falloff.clamp = True
    crater_falloff.inputs["From Min"].default_value = 0.05
    crater_falloff.inputs["From Max"].default_value = 0.28
    crater_falloff.inputs["To Min"].default_value = 0.95
    crater_falloff.inputs["To Max"].default_value = 0.0
    nt.links.new(v_dist.outputs["Value"], crater_falloff.inputs["Value"])

    ao_crev = nt.nodes.new("ShaderNodeMapRange")
    ao_crev.clamp = True
    ao_crev.inputs["From Min"].default_value = 0.04
    ao_crev.inputs["From Max"].default_value = 0.25
    ao_crev.inputs["To Min"].default_value = 0.64
    ao_crev.inputs["To Max"].default_value = 0.0
    nt.links.new(ao.outputs["AO"], ao_crev.inputs["Value"])

    glow_add = nt.nodes.new("ShaderNodeMath")
    glow_add.operation = 'MAXIMUM'
    nt.links.new(crater_falloff.outputs["Result"], glow_add.inputs[0])
    nt.links.new(ao_crev.outputs["Result"], glow_add.inputs[1])

    em_ramp = nt.nodes.new("ShaderNodeValToRGB")
    em_ramp.color_ramp.elements[0].position = 0.06
    em_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    em_ramp.color_ramp.elements[1].position = 0.95
    em_ramp.color_ramp.elements[1].color = (0.98, 0.30, 0.92, 1.0)
    ee = em_ramp.color_ramp.elements.new(0.45)
    ee.color = (0.58, 0.06, 0.56, 1.0)
    nt.links.new(glow_add.outputs["Value"], em_ramp.inputs["Fac"])

    nt.links.new(em_ramp.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.95
    return mat


def make_energy_material(name, color_rgb, strength=2.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (*color_rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.25
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Emission Color"].default_value = (*color_rgb, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat


mat_crystal = make_crystal_material()
mat_basalt = make_basalt_material()
mat_crater = make_energy_material("Crater_Energy_Mat", (1.0, 0.72, 1.0), strength=2.0)
mat_fissure = make_energy_material("Fissure_Energy_Mat", (0.98, 0.24, 0.92), strength=1.55)
mat_arc = make_energy_material("Lightning_Arc_Mat", (1.0, 0.86, 1.0), strength=2.0)

parts = []

# ==============================================================================
# 3. ASSEMBLE THE RESONANCE CRYSTAL NODE (PRECISION SILHOUETTE LOCK)
# ==============================================================================
# --- A. FLOATING CENTRAL HERO CRYSTAL ---
parts.append(make_crystal(
    "Hero_Crystal",
    base_pos=(0.0, 0.0, 1.13),
    length=1.18,
    radius=0.228,
    tilt_x_deg=0.0,
    tilt_y_deg=0.0,
    spin_z_deg=54.0,
    sides=6,
    tip_ratio=0.29,
    double_terminated=True,
    bottom_tip_ratio=0.15,
    taper_top=0.95,
    taper_bot=0.86,
    bevel_width=0.0085,
    mat=mat_crystal,
    seed=1,
))

# --- B. FLANKING & SUPPORTING CRYSTALS (TILTED +6 DEG TO LOCK CONCEPT SILHOUETTE!) ---
parts.append(make_crystal(
    "Crystal_Right_Large",
    base_pos=(0.25, 0.08, 0.32),
    length=1.24,
    radius=0.196,
    tilt_x_deg=4.0,
    tilt_y_deg=34.0,
    spin_z_deg=44.0,
    sides=6,
    tip_ratio=0.25,
    bevel_width=0.008,
    mat=mat_crystal,
    seed=2,
))

parts.append(make_crystal(
    "Crystal_Left_Large",
    base_pos=(-0.25, 0.06, 0.30),
    length=1.09,
    radius=0.184,
    tilt_x_deg=3.0,
    tilt_y_deg=-37.0,
    spin_z_deg=-42.0,
    sides=6,
    tip_ratio=0.26,
    bevel_width=0.008,
    mat=mat_crystal,
    seed=3,
))

parts.append(make_crystal(
    "Crystal_Right_Low",
    base_pos=(0.35, -0.02, 0.22),
    length=0.76,
    radius=0.130,
    tilt_x_deg=-3.0,
    tilt_y_deg=56.0,
    spin_z_deg=28.0,
    sides=6,
    tip_ratio=0.28,
    bevel_width=0.006,
    mat=mat_crystal,
    seed=4,
))

parts.append(make_crystal(
    "Crystal_Left_Low",
    base_pos=(-0.35, -0.06, 0.20),
    length=0.70,
    radius=0.122,
    tilt_x_deg=-4.0,
    tilt_y_deg=-60.0,
    spin_z_deg=-25.0,
    sides=6,
    tip_ratio=0.28,
    bevel_width=0.006,
    mat=mat_crystal,
    seed=5,
))

# Front-right prominent crystal (cleanly unobstructed by front basalt blocks!)
parts.append(make_crystal(
    "Crystal_Front_Right",
    base_pos=(0.26, -0.50, 0.18),
    length=0.60,
    radius=0.120,
    tilt_x_deg=-10.0,
    tilt_y_deg=25.0,
    spin_z_deg=40.0,
    sides=6,
    tip_ratio=0.27,
    bevel_width=0.006,
    mat=mat_crystal,
    seed=6,
))

parts.append(make_crystal(
    "Crystal_Front_Left",
    base_pos=(-0.18, -0.46, 0.18),
    length=0.44,
    radius=0.088,
    tilt_x_deg=-14.0,
    tilt_y_deg=-28.0,
    spin_z_deg=-35.0,
    sides=6,
    tip_ratio=0.30,
    bevel_width=0.0055,
    mat=mat_crystal,
    seed=7,
))

parts.append(make_crystal(
    "Crystal_Rear_Left",
    base_pos=(-0.22, 0.24, 0.34),
    length=0.72,
    radius=0.106,
    tilt_x_deg=10.0,
    tilt_y_deg=-17.0,
    spin_z_deg=18.0,
    sides=6,
    tip_ratio=0.28,
    bevel_width=0.0055,
    mat=mat_crystal,
    seed=8,
))

parts.append(make_crystal(
    "Crystal_Rear_Right",
    base_pos=(0.22, 0.26, 0.34),
    length=0.74,
    radius=0.106,
    tilt_x_deg=12.0,
    tilt_y_deg=17.0,
    spin_z_deg=-15.0,
    sides=6,
    tip_ratio=0.28,
    bevel_width=0.0055,
    mat=mat_crystal,
    seed=9,
))

parts.append(make_crystal(
    "Crystal_Back_Center",
    base_pos=(0.0, 0.42, 0.22),
    length=0.58,
    radius=0.102,
    tilt_x_deg=24.0,
    tilt_y_deg=4.0,
    spin_z_deg=5.0,
    sides=6,
    tip_ratio=0.28,
    bevel_width=0.0055,
    mat=mat_crystal,
    seed=10,
))

# --- C. FLOATING CRYSTAL SHARDS ---
shards = [
    ("Shard_L1", (-0.38, -0.02, 1.38), 0.20, 0.052, -4, -26, 15, 11),
    ("Shard_L2", (-0.33, 0.04, 1.59),  0.082, 0.022, 2, -16, 30, 12),
    ("Shard_R1", (0.33, -0.04, 1.24),  0.20, 0.052, -3, 28, -20, 13),
    ("Shard_R2", (0.37, 0.04, 1.60),   0.120, 0.032, 4, 22, 10, 14),
    ("Shard_L3", (-0.25, -0.08, 1.20), 0.052, 0.014, 5, -35, 0, 15),
    ("Shard_R3", (0.28, 0.10, 1.46),   0.052, 0.014, -6, 18, 25, 16),
]
for sname, pos, slen, srad, tx, ty, sz, sseed in shards:
    parts.append(make_crystal(
        sname,
        base_pos=pos,
        length=slen,
        radius=srad,
        tilt_x_deg=tx,
        tilt_y_deg=ty,
        spin_z_deg=sz,
        sides=5,
        tip_ratio=0.38,
        double_terminated=True,
        bottom_tip_ratio=0.34,
        bevel_width=0.0035,
        mat=mat_crystal,
        seed=sseed,
    ))

# --- D. CENTRAL CRAGGY BASALT CRATER SPIRE ---
crater_peaks = [
    (-90,  0.23, (0.17, 0.16, 0.72), 11, 0.12, 20),
    (-132, 0.25, (0.19, 0.17, 0.76), 14, 0.12, 21),
    (-48,  0.22, (0.18, 0.16, 0.70), 14, 0.12, 22),
    (175,  0.26, (0.20, 0.18, 0.85), 13, 0.12, 23),
    (5,    0.26, (0.20, 0.18, 0.87), 13, 0.12, 24),
    (132,  0.25, (0.20, 0.18, 0.86), 14, 0.12, 25),
    (48,   0.25, (0.20, 0.18, 0.88), 14, 0.12, 26),
    (90,   0.25, (0.19, 0.17, 0.84), 12, 0.12, 27),
]
for idx, (ang, dist, sc, tilt_in, zb, sd) in enumerate(crater_peaks):
    ar = math.radians(ang)
    cx, cy = math.cos(ar) * dist, math.sin(ar) * dist
    rx = -math.sin(ar) * tilt_in
    ry = math.cos(ar) * tilt_in
    parts.append(make_basalt_rock(
        f"Crater_Peak_{idx}",
        center=(cx, cy, zb),
        scale_xyz=sc,
        rot_deg=(rx, ry, ang + 22),
        bevel_width=0.010,
        top_taper=0.36,
        crag_amp=0.22,
        chisel_cuts=3,
        mat=mat_basalt,
        seed=sd,
    ))

# --- E. INTERLOCKING CHISELED BASALT BASE SLABS (TIGHTENED FOOTPRINT) ---
outer_slabs = [
    (-0.22, -0.56, 0.0, 0.24, 0.21, 0.24, 16, 30),
    (0.18,  -0.59, 0.0, 0.25, 0.22, 0.23, -14, 31),
    (-0.02, -0.44, 0.0, 0.17, 0.16, 0.34, 8, 32),
    (-0.52, -0.40, 0.0, 0.25, 0.22, 0.24, 32, 33),
    (0.52,  -0.40, 0.0, 0.25, 0.22, 0.25, -28, 34),
    (-0.76, -0.12, 0.0, 0.25, 0.23, 0.21, 14, 35),
    (0.76,  -0.12, 0.0, 0.25, 0.23, 0.22, -18, 36),
    (-0.60,  0.24, 0.0, 0.25, 0.23, 0.27, -22, 37),
    (0.60,   0.24, 0.0, 0.25, 0.23, 0.27, 20, 38),
    (-0.32,  0.56, 0.0, 0.26, 0.24, 0.28, 15, 39),
    (0.32,   0.56, 0.0, 0.26, 0.24, 0.28, -12, 40),
    (0.0,    0.66, 0.0, 0.25, 0.23, 0.26, 4, 41),
    (-0.36, -0.22, 0.04, 0.19, 0.18, 0.44, 24, 42),
    (0.36,  -0.22, 0.04, 0.19, 0.18, 0.40, -20, 43),
    (-0.44,  0.08, 0.04, 0.18, 0.18, 0.36, -10, 44),
    (0.44,   0.08, 0.04, 0.18, 0.18, 0.36, 12, 45),
]
for idx, (x, y, z, sx, sy, sz, rz, sd) in enumerate(outer_slabs):
    parts.append(make_basalt_rock(
        f"Basalt_Slab_{idx}",
        center=(x, y, z),
        scale_xyz=(sx, sy, sz),
        rot_deg=(rng.uniform(-4, 4), rng.uniform(-4, 4), rz),
        bevel_width=0.010,
        top_taper=0.80,
        crag_amp=0.12,
        chisel_cuts=3,
        mat=mat_basalt,
        seed=sd,
    ))

# --- F. RECESSED JAGGED CRATER ENERGY CORE & MAGENTA FISSURE BED ---
bm_c = bmesh.new()
bmesh.ops.create_icosphere(bm_c, subdivisions=2, radius=0.13)
for v in bm_c.verts:
    v.co.z = v.co.z * 0.24 + 0.59
m_c = bpy.data.meshes.new("Crater_Core")
bm_c.to_mesh(m_c)
bm_c.free()
o_c = bpy.data.objects.new("Crater_Core", m_c)
scene.collection.objects.link(o_c)
o_c.data.materials.append(mat_crater)
parts.append(o_c)

bm_f = bmesh.new()
bmesh.ops.create_cone(bm_f, cap_ends=True, cap_tris=False, segments=20, radius1=0.70, radius2=0.45, depth=0.10)
for v in bm_f.verts:
    v.co.z += 0.075
m_f = bpy.data.meshes.new("Fissure_Bed")
bm_f.to_mesh(m_f)
bm_f.free()
o_f = bpy.data.objects.new("Fissure_Bed", m_f)
scene.collection.objects.link(o_f)
o_f.data.materials.append(mat_fissure)
parts.append(o_f)

# Crisp glowing energy veins snaking down front crater cracks & between outer rock blocks
fissure_veins = [
    ((-0.02, -0.06, 0.72), (-0.18, -0.36, 0.24), 0.008, 101),
    ((0.02,  -0.06, 0.72), (0.17,  -0.34, 0.26), 0.008, 102),
    ((-0.04, -0.08, 0.68), (-0.02, -0.58, 0.14), 0.007, 103),
    ((0.08,  -0.10, 0.66), (0.36,  -0.54, 0.12), 0.0065, 104),
    ((-0.10, -0.10, 0.66), (-0.36, -0.54, 0.12), 0.0065, 105),
    ((-0.02, -0.52, 0.14), (-0.04, -0.72, 0.09), 0.007, 106),
    ((0.28,  -0.44, 0.14), (0.42,  -0.60, 0.09), 0.007, 107),
    ((-0.28, -0.44, 0.14), (-0.42, -0.58, 0.09), 0.007, 108),
    ((0.42,  -0.28, 0.14), (0.62,  -0.34, 0.09), 0.006, 109),
    ((-0.42, -0.28, 0.14), (-0.62, -0.34, 0.09), 0.006, 110),
]
for idx, (ps, pe, rad, sd) in enumerate(fissure_veins):
    parts.append(make_lightning_arc(f"Crater_Vein_{idx}", ps, pe, radius=rad, segments=9, jitter=0.020, mat=mat_fissure, seed=sd))

# --- G. CRISP, BRANCHING 3D ELECTRIC LIGHTNING ARCS ---
arcs = [
    ((-0.04, -0.05, 0.62), (-0.15, -0.07, 1.24), 0.0072, 11, 0.048, 201),
    ((0.04,  -0.05, 0.62), (0.15,  -0.07, 1.26), 0.0072, 11, 0.052, 202),
    ((0.0,   -0.07, 0.64), (-0.03, -0.09, 1.16), 0.0082, 10, 0.038, 203),
    ((0.02,  -0.03, 0.62), (0.10,   0.03, 1.22), 0.0064, 10, 0.042, 204),
    ((-0.06,  0.02, 0.62), (-0.14,  0.05, 1.28), 0.0064, 11, 0.044, 205),
    ((0.06,   0.03, 0.62), (0.13,  -0.02, 1.32), 0.0060, 12, 0.048, 206),
    ((-0.08, -0.08, 0.66), (-0.22, -0.05, 1.02), 0.0052, 7,  0.032, 207),
    ((0.08,  -0.08, 0.66), (0.22,  -0.04, 1.04), 0.0052, 7,  0.032, 208),
]
for idx, (ps, pe, rad, segs, jit, sd) in enumerate(arcs):
    parts.append(make_lightning_arc(f"Lightning_Arc_{idx}", ps, pe, radius=rad, segments=segs, jitter=jit, mat=mat_arc, seed=sd))

# ==============================================================================
# 4. JOIN, NORMALIZE TO EXACT BASELINE HEIGHT, SMART UV PROJECT
# ==============================================================================
bpy.ops.object.select_all(action='DESELECT')
for o in parts:
    o.select_set(True)
bpy.context.view_layer.objects.active = parts[0]
bpy.ops.object.join()

root_obj = bpy.context.active_object
root_obj.name = "resource_resonance_crystal"
root_obj.data.name = "resource_resonance_crystal"

verts = root_obj.data.vertices
xs = [v.co.x for v in verts]
ys = [v.co.y for v in verts]
zs = [v.co.z for v in verts]
cx = 0.5 * (min(xs) + max(xs))
cy = 0.5 * (min(ys) + max(ys))
min_z = min(zs)
max_z = max(zs)
scale_fac = TARGET_HEIGHT / max(max_z - min_z, 1e-5)

for v in verts:
    v.co = Vector(((v.co.x - cx) * scale_fac,
                   (v.co.y - cy) * scale_fac,
                   (v.co.z - min_z) * scale_fac))
root_obj.data.update()

nxs = [v.co.x for v in verts]
nys = [v.co.y for v in verts]
nzs = [v.co.z for v in verts]
print(f"Normalized mesh: verts={len(verts)}, polys={len(root_obj.data.polygons)}, "
      f"size=({max(nxs)-min(nxs):.4f}, {max(nys)-min(nys):.4f}, {max(nzs)-min(nzs):.4f})")

bpy.ops.object.select_all(action='DESELECT')
root_obj.select_set(True)
bpy.context.view_layer.objects.active = root_obj
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(
    angle_limit=math.radians(66),
    island_margin=0.004,
    area_weight=0.0,
    correct_aspect=True,
    scale_to_bounds=True,
)
bpy.ops.object.mode_set(mode='OBJECT')

# ==============================================================================
# 5. 2K CYCLES PBR BAKING (EMIT TRICK + AO + NORMAL)
# ==============================================================================
def bake_channel(channel_name, out_path, colorspace='sRGB'):
    img = bpy.data.images.new(f"bake_{channel_name}", width=TEX_SIZE, height=TEX_SIZE, alpha=False)
    img.colorspace_settings.name = colorspace
    img.filepath_raw = out_path
    img.file_format = 'PNG'
    orig_links, temp_nodes = [], []
    used_mats = [slot.material for slot in root_obj.material_slots if slot.material]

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
            inp_c = bsdf.inputs["Emission Color"]
            inp_s = bsdf.inputs["Emission Strength"]
            if inp_s.default_value > 0.001:
                if inp_c.is_linked:
                    nt.links.new(inp_c.links[0].from_socket, em.inputs["Color"])
                else:
                    em.inputs["Color"].default_value = inp_c.default_value
                em.inputs["Strength"].default_value = min(inp_s.default_value / BAKE_EMIT_MAX, 1.0)
            else:
                em.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
        nt.links.new(em.outputs["Emission"], out_node.inputs["Surface"])

    bpy.ops.object.select_all(action='DESELECT')
    root_obj.select_set(True)
    bpy.context.view_layer.objects.active = root_obj
    scene.render.bake.margin = 6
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
    ('AO', 'ao.png', 'Non-Color'),
    ('ROUGH', 'rough.png', 'Non-Color'),
    ('METAL', 'metal.png', 'Non-Color'),
    ('EMISSIVE', 'emissive.png', 'sRGB'),
    ('NORMAL', 'normal.png', 'Non-Color'),
]:
    print(f"Baking {ch} ({TEX_SIZE}x{TEX_SIZE}, {BAKE_SAMPLES} samples)...")
    bake_channel(ch, os.path.join(TEX_DIR, fn), cs)

ao_im = np.array(Image.open(os.path.join(TEX_DIR, "ao.png")).convert("L"))
r_im = np.array(Image.open(os.path.join(TEX_DIR, "rough.png")).convert("L"))
m_im = np.array(Image.open(os.path.join(TEX_DIR, "metal.png")).convert("L"))
orm = np.stack([ao_im, r_im, m_im], axis=-1)
orm_path = os.path.join(TEX_DIR, "orm.png")
Image.fromarray(orm, mode="RGB").save(orm_path, optimize=True, compress_level=9)

alb_jpg = os.path.join(TEX_DIR, "albedo.jpg")
em_jpg = os.path.join(TEX_DIR, "emissive.jpg")
Image.open(os.path.join(TEX_DIR, "albedo.png")).convert("RGB").save(alb_jpg, quality=85, optimize=True)
Image.open(os.path.join(TEX_DIR, "emissive.png")).convert("RGB").save(em_jpg, quality=85, optimize=True)
nrm_png = os.path.join(TEX_DIR, "normal.png")
Image.open(nrm_png).convert("RGB").save(nrm_png, optimize=True, compress_level=9)

baked_mat = bpy.data.materials.new("resource_resonance_crystal_PBR")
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

t_alb = add_tex(alb_jpg, 'sRGB')
t_orm = add_tex(orm_path, 'Non-Color')
t_em  = add_tex(em_jpg, 'sRGB')
t_nrm = add_tex(nrm_png, 'Non-Color')

nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])
sep = nt.nodes.new("ShaderNodeSeparateColor")
nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
nt.links.new(sep.outputs["Red"], gltf_out_node.inputs["Occlusion"])
nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
bsdf.inputs["Emission Strength"].default_value = BAKE_EMIT_MAX

nrm_map = nt.nodes.new("ShaderNodeNormalMap")
nrm_map.inputs["Strength"].default_value = 1.0
nt.links.new(t_nrm.outputs["Color"], nrm_map.inputs["Color"])
nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

root_obj.data.materials.clear()
root_obj.data.materials.append(baked_mat)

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
print(f"EXPORTED OK: {OUT_GLB} ({fsize:,} bytes, header verified)")
