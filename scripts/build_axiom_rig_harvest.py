#!/usr/bin/env python3
"""
Procedural + Cycles 2K PBR/AO/Emissive builder for StarSim Axiom Harvest Rig
(assets/models/harvest/axiom_rig_harvest.glb) — v2.

Preserves 100% renderer.ts compatibility:
  - Root Empty: FerriteHalo     (rotates around Y in Three.js)
  - Root Empty: PlasmaRings     (direct children pulsed via scale(rp, rp, 1))
  - Root Empty: ResonanceCradle (positioned & spun around Y in Three.js)
"""

import bpy
import bmesh
import math
import os
import sys
import random
import numpy as np
from mathutils import Vector, Matrix, Euler

OUT_GLB = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "/workspace/starsim-all-assets/axiom_rig_harvest/work/axiom_rig_harvest_v2.glb"
TEX_DIR = os.path.join(os.path.dirname(OUT_GLB), "textures")
os.makedirs(TEX_DIR, exist_ok=True)

random.seed(42)

# ---------------------------------------------------------------------------
# Clean scene & configure Cycles CPU baker
# ---------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 32
scene.cycles.use_denoising = False

def link_obj(obj, parent=None):
    scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj

def make_empty(name, loc=(0.0, 0.0, 0.0)):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = 'PLAIN_AXES'
    e.location = Vector(loc)
    return link_obj(e)

def make_mesh_obj(name, bm, mats=None, parent=None, loc=(0.0, 0.0, 0.0), smooth=True):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
    obj = bpy.data.objects.new(name, me)
    obj.location = Vector(loc)
    if mats:
        for m in (mats if isinstance(mats, (list, tuple)) else [mats]):
            obj.data.materials.append(m)
    return link_obj(obj, parent=parent)

def add_tube_between(bm, p0, p1, radius, segs=8, mat_idx=0):
    v0 = Vector(p0)
    v1 = Vector(p1)
    diff = v1 - v0
    length = diff.length
    if length < 1e-6:
        return
    z_axis = diff.normalized()
    up = Vector((0, 0, 1)) if abs(z_axis.z) < 0.95 else Vector((1, 0, 0))
    x_axis = up.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()

    ring0 = []
    ring1 = []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        off = (x_axis * math.cos(a) + y_axis * math.sin(a)) * radius
        ring0.append(bm.verts.new(v0 + off))
        ring1.append(bm.verts.new(v1 + off))
    for i in range(segs):
        ni = (i + 1) % segs
        f = bm.faces.new((ring0[i], ring0[ni], ring1[ni], ring1[i]))
        f.material_index = mat_idx

def add_torus(bm, major_r, minor_r, major_segs=64, minor_segs=14, z_off=0.0,
              start_ang=0.0, end_ang=2.0 * math.pi, mat_idx=0):
    full = abs((end_ang - start_ang) - 2.0 * math.pi) < 1e-4
    steps = major_segs if full else major_segs + 1
    rings = []
    for i in range(steps):
        t = i / major_segs
        ang = start_ang + t * (end_ang - start_ang)
        ca, sa = math.cos(ang), math.sin(ang)
        ring = []
        for j in range(minor_segs):
            b = 2.0 * math.pi * j / minor_segs
            cb, sb = math.cos(b), math.sin(b)
            r = major_r + minor_r * cb
            v = bm.verts.new((r * ca, r * sa, z_off + minor_r * sb))
            ring.append(v)
        rings.append(ring)
    n_rings = len(rings)
    for i in range(major_segs):
        r0 = rings[i]
        r1 = rings[(i + 1) % n_rings] if full else rings[i + 1]
        for j in range(minor_segs):
            nj = (j + 1) % minor_segs
            f = bm.faces.new((r0[j], r1[j], r1[nj], r0[nj]))
            f.material_index = mat_idx
    if not full:
        f0 = bm.faces.new(list(reversed(rings[0])))
        f0.material_index = mat_idx
        f1 = bm.faces.new(rings[-1])
        f1.material_index = mat_idx

def add_helix_ribbon(bm, r_bot, r_top, z_bot, z_top, turns, width, start_ang=0.0, steps=36, mat_idx=0):
    prev_a = None
    prev_b = None
    for i in range(steps + 1):
        t = i / steps
        ang = start_ang + t * turns * 2.0 * math.pi
        r = r_bot + (r_top - r_bot) * t
        z = z_bot + (z_top - z_bot) * t
        w = width * (0.2 + 0.8 * math.sin(t * math.pi))
        ca, sa = math.cos(ang), math.sin(ang)
        va = bm.verts.new((r * ca, r * sa, z - w * 0.5))
        vb = bm.verts.new(((r + w * 0.25) * ca, (r + w * 0.25) * sa, z + w * 0.5))
        if prev_a is not None:
            f = bm.faces.new((prev_a, va, vb, prev_b))
            f.material_index = mat_idx
        prev_a, prev_b = va, vb

# ---------------------------------------------------------------------------
# Materials (ACES-calibrated: saturated hues, no white blowout!)
# ---------------------------------------------------------------------------
def make_pbr_mat(name, base_color, metallic=0.0, roughness=0.35,
                 emissive_color=(0.0, 0.0, 0.0), emissive_strength=0.0,
                 alpha=1.0, double_sided=False):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Emission Color"].default_value = (*emissive_color, 1.0)
    bsdf.inputs["Emission Strength"].default_value = emissive_strength
    bsdf.inputs["Alpha"].default_value = alpha
    if alpha < 0.999:
        mat.blend_method = 'BLEND'
    mat.use_backface_culling = not double_sided
    return mat

mat_obsidian = make_pbr_mat(
    "AxiomObsidian", base_color=(0.038, 0.044, 0.058), metallic=0.65, roughness=0.32
)
mat_gold = make_pbr_mat(
    "AxiomBrushedGold", base_color=(0.82, 0.63, 0.26), metallic=0.92, roughness=0.24
)
mat_ferrite_track = make_pbr_mat(
    "FerriteTrackGold", base_color=(0.76, 0.54, 0.18), metallic=0.92, roughness=0.24,
    emissive_color=(0.88, 0.54, 0.10), emissive_strength=0.24
)
mat_ferrite_dust = make_pbr_mat(
    "FerriteMicroGold", base_color=(0.90, 0.66, 0.22), metallic=0.94, roughness=0.20,
    emissive_color=(0.95, 0.60, 0.12), emissive_strength=0.38
)
# Saturated electric-cyan plasma materials (low R so ACES keeps vivid cyan!)
mat_cyan_ring = make_pbr_mat(
    "AxiomPlasmaCyan", base_color=(0.02, 0.64, 1.0), metallic=0.0, roughness=0.14,
    emissive_color=(0.01, 0.64, 1.0), emissive_strength=1.25
)
mat_cyan_core = make_pbr_mat(
    "AxiomPlasmaCore", base_color=(0.18, 0.86, 1.0), metallic=0.0, roughness=0.10,
    emissive_color=(0.12, 0.84, 1.0), emissive_strength=1.60
)
mat_cyan_halo = make_pbr_mat(
    "AxiomPlasmaHalo", base_color=(0.02, 0.66, 1.0), metallic=0.0, roughness=0.18,
    emissive_color=(0.02, 0.68, 1.0), emissive_strength=1.05, alpha=0.50, double_sided=True
)
mat_cyan_vortex = make_pbr_mat(
    "AxiomPlasmaVortex", base_color=(0.05, 0.76, 1.0), metallic=0.0, roughness=0.16,
    emissive_color=(0.04, 0.76, 1.0), emissive_strength=1.15, alpha=0.44, double_sided=True
)
# Delicate golden-cyan wireframe lattice for ResonanceCradle (controlled emissive, no white blowout!)
mat_gold_lattice = make_pbr_mat(
    "AxiomGoldLattice", base_color=(0.88, 0.68, 0.26), metallic=0.92, roughness=0.22,
    emissive_color=(0.96, 0.70, 0.20), emissive_strength=0.38
)
mat_gold_node = make_pbr_mat(
    "AxiomGoldNode", base_color=(1.0, 0.82, 0.40), metallic=0.86, roughness=0.16,
    emissive_color=(1.0, 0.78, 0.30), emissive_strength=0.88
)
mat_cyan_lattice = make_pbr_mat(
    "AxiomCyanLattice", base_color=(0.05, 0.76, 1.0), metallic=0.0, roughness=0.14,
    emissive_color=(0.04, 0.76, 1.0), emissive_strength=0.62
)

# ---------------------------------------------------------------------------
# 1. FERRITE HALO (Concentrically mounted around dorsal gimbal_h at Z=0.695)
# ---------------------------------------------------------------------------
ferrite_root = make_empty("FerriteHalo", loc=(0.018, -0.002, 0.695))

# 1A. Sleek brushed-gold orbital ring + 4 subtle Axiom obsidian/gold stabilizers
bm_track = bmesh.new()
add_torus(bm_track, major_r=0.256, minor_r=0.0038, major_segs=64, minor_segs=10, z_off=0.0, mat_idx=0)
# Delicate secondary parallel golden wire slightly below
add_torus(bm_track, major_r=0.250, minor_r=0.0018, major_segs=64, minor_segs=8, z_off=-0.010, mat_idx=2)

for i in range(4):
    ang = i * math.pi * 0.5 + math.pi * 0.25
    ca, sa = math.cos(ang), math.sin(ang)
    rot_m = Matrix.Rotation(ang, 4, 'Z')
    res = bmesh.ops.create_cube(bm_track, size=1.0)
    bmesh.ops.scale(bm_track, vec=(0.014, 0.020, 0.010), verts=res["verts"])
    bev_b = bmesh.ops.bevel(bm_track, geom=res["verts"] + list({e for v in res["verts"] for e in v.link_edges}),
                            offset=0.002, segments=1, affect='EDGES')
    b_verts = [v for v in set(list(res["verts"]) + list(bev_b["verts"])) if v.is_valid]
    bmesh.ops.transform(bm_track, matrix=Matrix.Translation((0.254 * ca, 0.254 * sa, 0.0)) @ rot_m, verts=b_verts)
    for v in b_verts:
        for f in v.link_faces:
            f.material_index = 1
    res_g = bmesh.ops.create_cube(bm_track, size=1.0)
    bmesh.ops.scale(bm_track, vec=(0.021, 0.014, 0.005), verts=res_g["verts"])
    bmesh.ops.transform(bm_track, matrix=Matrix.Translation((0.254 * ca, 0.254 * sa, 0.0075)) @ rot_m, verts=res_g["verts"])
    for v in res_g["verts"]:
        for f in v.link_faces:
            f.material_index = 2

make_mesh_obj("HaloTrack", bm_track, mats=[mat_ferrite_track, mat_obsidian, mat_gold], parent=ferrite_root, smooth=True)

# 1B. 20 Beaded Burnished Bronze-Gold Ferrite Ore Cubes & Nuggets (Cycles AO + PBR)
bm_ore = bmesh.new()
n_hero = 24
for i in range(n_hero):
    ang = (2.0 * math.pi * i) / n_hero
    is_major = (i % 2 == 0)
    r = 0.260 + (0.006 if is_major else -0.004) + random.uniform(-0.003, 0.003)
    z = 0.012 * math.sin(ang * 3.0) + random.uniform(-0.003, 0.003)
    sz = random.uniform(0.028, 0.036) if is_major else random.uniform(0.016, 0.022)

    res = bmesh.ops.create_cube(bm_ore, size=sz)
    verts = list(res["verts"])
    bmesh.ops.scale(bm_ore, vec=(random.uniform(0.88, 1.16), random.uniform(0.86, 1.14), random.uniform(0.86, 1.18)), verts=verts)
    for v in verts:
        v.co.x += random.uniform(-0.002, 0.002)
        v.co.y += random.uniform(-0.002, 0.002)
        v.co.z += random.uniform(-0.002, 0.002)
    edges = list({e for v in verts for e in v.link_edges})
    bev = bmesh.ops.bevel(bm_ore, geom=verts + edges, offset=sz * 0.15, segments=2, affect='EDGES')
    all_v = [v for v in set(verts + list(bev["verts"])) if v.is_valid]
    rot = Euler((random.uniform(0, 6.28), random.uniform(0, 6.28), random.uniform(0, 6.28)), 'XYZ').to_matrix().to_4x4()
    bmesh.ops.transform(bm_ore, matrix=Matrix.Translation((r * math.cos(ang), r * math.sin(ang), z)) @ rot, verts=all_v)

ore_obj = make_mesh_obj("FerriteOreRing", bm_ore, parent=ferrite_root, smooth=False)

# 1C. 36 Fine Golden Micro-Beads & Floating Cubelets (matching concept's beaded halo!)
bm_dust = bmesh.new()
for i in range(36):
    ang = (2.0 * math.pi * i) / 36.0 + random.uniform(-0.06, 0.06)
    r = 0.258 + random.uniform(-0.024, 0.028)
    z = random.uniform(-0.022, 0.024)
    sz = random.uniform(0.006, 0.011)
    if i % 3 == 0:
        res = bmesh.ops.create_icosphere(bm_dust, subdivisions=1, radius=sz * 0.58)
    else:
        res = bmesh.ops.create_cube(bm_dust, size=sz)
    rot = Euler((random.uniform(0, 6.28), random.uniform(0, 6.28), random.uniform(0, 6.28)), 'XYZ').to_matrix().to_4x4()
    bmesh.ops.transform(bm_dust, matrix=Matrix.Translation((r * math.cos(ang), r * math.sin(ang), z)) @ rot, verts=res["verts"])

make_mesh_obj("FerriteMicroDust", bm_dust, mats=mat_ferrite_dust, parent=ferrite_root, smooth=False)

# ---------------------------------------------------------------------------
# 2. PLASMA RINGS (4 crisp saturated electric-cyan induction tiers + inner vortex)
# ---------------------------------------------------------------------------
plasma_root = make_empty("PlasmaRings", loc=(0.0, 0.0, 0.0))

tier_specs = [
    ("PlasmaRing_0", -0.02, 0.132, 0.0068, True),
    ("PlasmaRing_1", -0.22, 0.184, 0.0074, True),
    ("PlasmaRing_2", -0.44, 0.236, 0.0078, True),
    ("PlasmaRing_3", -0.66, 0.288, 0.0084, False),
]

for idx, (tname, tz, tr, tube_r, has_helix) in enumerate(tier_specs):
    bm_r = bmesh.new()
    # mat 0: cyan_ring, 1: cyan_core, 2: cyan_halo, 3: obsidian, 4: gold, 5: cyan_vortex
    add_torus(bm_r, major_r=tr, minor_r=tube_r, major_segs=72, minor_segs=14, z_off=0.0, mat_idx=0)
    add_torus(bm_r, major_r=tr - tube_r * 0.55, minor_r=tube_r * 0.34, major_segs=72, minor_segs=10, z_off=0.0015, mat_idx=1)

    for k in range(3):
        a0 = k * (2.0 * math.pi / 3.0) + 0.16 + idx * 0.35
        a1 = a0 + (2.0 * math.pi / 3.0) - 0.32
        add_torus(bm_r, major_r=tr + 0.018, minor_r=tube_r * 0.30, major_segs=24, minor_segs=8,
                  z_off=0.010, start_ang=a0, end_ang=a1, mat_idx=2)
        add_torus(bm_r, major_r=tr - 0.016, minor_r=tube_r * 0.26, major_segs=24, minor_segs=8,
                  z_off=-0.012, start_ang=a0 + 0.28, end_ang=a1 + 0.28, mat_idx=2)

    for k in range(3):
        ang = k * (2.0 * math.pi / 3.0) + idx * (math.pi / 3.0)
        ca, sa = math.cos(ang), math.sin(ang)
        rot_m = Matrix.Rotation(ang, 4, 'Z')
        res_o = bmesh.ops.create_cube(bm_r, size=1.0)
        bmesh.ops.scale(bm_r, vec=(0.016, 0.024, 0.011), verts=res_o["verts"])
        bmesh.ops.transform(bm_r, matrix=Matrix.Translation(((tr + 0.012) * ca, (tr + 0.012) * sa, 0.0)) @ rot_m, verts=res_o["verts"])
        for v in res_o["verts"]:
            for f in v.link_faces:
                f.material_index = 3
        res_g = bmesh.ops.create_cube(bm_r, size=1.0)
        bmesh.ops.scale(bm_r, vec=(0.018, 0.012, 0.0045), verts=res_g["verts"])
        bmesh.ops.transform(bm_r, matrix=Matrix.Translation(((tr + 0.013) * ca, (tr + 0.013) * sa, 0.007)) @ rot_m, verts=res_g["verts"])
        for v in res_g["verts"]:
            for f in v.link_faces:
                f.material_index = 4

    # Internal swirling cyan plasma vortex ribbons connecting each tier downward
    if has_helix:
        next_r = tier_specs[idx + 1][2]
        dz = tier_specs[idx + 1][1] - tz
        for h in range(3):
            # Outer spiral wisp
            add_helix_ribbon(
                bm_r,
                r_bot=next_r * 0.44,
                r_top=tr * 0.46,
                z_bot=dz * 0.92,
                z_top=0.02,
                turns=0.78,
                width=0.016,
                start_ang=h * (2.0 * math.pi / 3.0) + idx * 0.85,
                steps=28,
                mat_idx=5,
            )
            # Tight inner core helix
            if h < 2:
                add_helix_ribbon(
                    bm_r,
                    r_bot=next_r * 0.20,
                    r_top=tr * 0.22,
                    z_bot=dz * 0.95,
                    z_top=0.03,
                    turns=1.15,
                    width=0.014,
                    start_ang=h * math.pi + idx * 1.2,
                    steps=28,
                    mat_idx=2,
                )

    make_mesh_obj(
        tname, bm_r,
        mats=[mat_cyan_ring, mat_cyan_core, mat_cyan_halo, mat_obsidian, mat_gold, mat_cyan_vortex],
        parent=plasma_root, loc=(0.0, 0.0, tz), smooth=True
    )

# ---------------------------------------------------------------------------
# 3. RESONANCE CRADLE (Hero vivid magenta crystal + open delicate gold/cyan lattice)
# ---------------------------------------------------------------------------
res_root = make_empty("ResonanceCradle", loc=(0.92, 0.0, 0.46))

def build_crystal_shard(bm, radius, mid_half_h, tip_h, sides=6, mat_transform=Matrix.Identity(4)):
    bot_tip = bm.verts.new(mat_transform @ Vector((0, 0, -mid_half_h - tip_h)))
    top_tip = bm.verts.new(mat_transform @ Vector((0, 0, mid_half_h + tip_h)))
    bot_ring = []
    top_ring = []
    for i in range(sides):
        a = 2.0 * math.pi * i / sides
        r_mod = radius * (1.0 + 0.09 * math.sin(a * 2.0 + 0.5))
        x, y = r_mod * math.cos(a), r_mod * math.sin(a)
        bot_ring.append(bm.verts.new(mat_transform @ Vector((x * 0.92, y * 0.92, -mid_half_h))))
        top_ring.append(bm.verts.new(mat_transform @ Vector((x * 1.03, y * 1.03, mid_half_h))))
    for i in range(sides):
        ni = (i + 1) % sides
        bm.faces.new((bot_ring[i], bot_ring[ni], top_ring[ni], top_ring[i]))
        bm.faces.new((top_ring[i], top_ring[ni], top_tip))
        bm.faces.new((bot_ring[ni], bot_ring[i], bot_tip))

bm_crys = bmesh.new()
# Bold, elongated hero hexagonal resonance crystal tilted dynamically like concept!
main_xform = Euler((0.24, -0.18, 0.30), 'XYZ').to_matrix().to_4x4()
build_crystal_shard(bm_crys, radius=0.094, mid_half_h=0.088, tip_h=0.122, sides=6, mat_transform=main_xform)
# Two crisply angled secondary shoulder prisms
sub1_xform = main_xform @ Matrix.Translation((0.052, 0.024, -0.028)) @ Euler((0.12, 0.16, 0.6), 'XYZ').to_matrix().to_4x4()
build_crystal_shard(bm_crys, radius=0.040, mid_half_h=0.046, tip_h=0.062, sides=6, mat_transform=sub1_xform)
sub2_xform = main_xform @ Matrix.Translation((-0.048, -0.022, 0.020)) @ Euler((-0.14, -0.12, 1.15), 'XYZ').to_matrix().to_4x4()
build_crystal_shard(bm_crys, radius=0.036, mid_half_h=0.040, tip_h=0.055, sides=6, mat_transform=sub2_xform)

# Crisp narrow facet bevel so specular & ridge highlights sparkle
bmesh.ops.bevel(bm_crys, geom=list(bm_crys.edges), offset=0.0024, segments=1, affect='EDGES', clamp_overlap=True)
crystal_obj = make_mesh_obj("ResonanceCrystal", bm_crys, parent=res_root, smooth=False)

# 3B. Open, Ultra-Delicate Geometric Golden-Cyan Containment Cage (so crystal is the star!)
bm_lat_gold = bmesh.new()
bm_lat_cyan = bmesh.new()
bm_nodes = bmesh.new()
bm_clasps = bmesh.new()

p_top = Vector((0.0, 0.0, 0.272))
p_bot = Vector((0.0, 0.0, -0.272))

# Clean 4-point primary octahedral diamond equator (wide open sightlines to crystal!)
eq_pts = []
for i in range(4):
    a = i * math.pi * 0.5 + math.pi * 0.25
    z_alt = 0.024 if (i % 2 == 0) else -0.024
    eq_pts.append(Vector((0.205 * math.cos(a), 0.205 * math.sin(a), z_alt)))

# Secondary upper/lower diamond harmonic vertices (rotated 45 deg, r=0.128, z=±0.148)
up_pts = []
lo_pts = []
for i in range(4):
    a = i * math.pi * 0.5
    up_pts.append(Vector((0.128 * math.cos(a), 0.128 * math.sin(a), 0.148)))
    lo_pts.append(Vector((0.128 * math.cos(a), 0.128 * math.sin(a), -0.148)))

# Razor-delicate golden wireframe (r=0.0024!)
gold_edges = []
for i in range(4):
    ni = (i + 1) % 4
    gold_edges.append((eq_pts[i], eq_pts[ni]))
    gold_edges.append((eq_pts[i], p_top))
    gold_edges.append((eq_pts[i], p_bot))
    gold_edges.append((up_pts[i], eq_pts[i]))
    gold_edges.append((up_pts[i], eq_pts[(i - 1) % 4]))
    gold_edges.append((lo_pts[i], eq_pts[i]))
    gold_edges.append((lo_pts[i], eq_pts[(i - 1) % 4]))

for p0, p1 in gold_edges:
    add_tube_between(bm_lat_gold, p0, p1, radius=0.0019, segs=8)

# Ultra-fine electric-cyan harmonic triangulation filaments (r=0.0017!)
cyan_edges = []
for i in range(4):
    ni = (i + 1) % 4
    cyan_edges.append((up_pts[i], up_pts[ni]))
    cyan_edges.append((lo_pts[i], lo_pts[ni]))
    cyan_edges.append((up_pts[i], p_top))
    cyan_edges.append((lo_pts[i], p_bot))
    cyan_edges.append((up_pts[i], lo_pts[ni]))

for p0, p1 in cyan_edges:
    add_tube_between(bm_lat_cyan, p0, p1, radius=0.00135, segs=6)

# Tiny crisp golden pinpoint vertex nodes (r=0.0062)
for pt in [p_top, p_bot] + eq_pts + up_pts + lo_pts:
    res_n = bmesh.ops.create_icosphere(bm_nodes, subdivisions=1, radius=0.0054)
    bmesh.ops.transform(bm_nodes, matrix=Matrix.Translation(pt), verts=res_n["verts"])

# Sleek Axiom obsidian & brushed-gold hexagonal pole clasps
for z_sign in (1.0, -1.0):
    z_pos = z_sign * 0.264
    res_c = bmesh.ops.create_cone(bm_clasps, cap_ends=True, cap_tris=False, segments=6,
                                  radius1=0.032, radius2=0.018, depth=0.020)
    if z_sign < 0:
        bmesh.ops.rotate(bm_clasps, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi, 3, 'X'), verts=res_c["verts"])
    bmesh.ops.transform(bm_clasps, matrix=Matrix.Translation((0, 0, z_pos)), verts=res_c["verts"])
    for v in res_c["verts"]:
        for f in v.link_faces:
            f.material_index = 0
    add_torus(bm_clasps, major_r=0.032, minor_r=0.0038, major_segs=18, minor_segs=8, z_off=z_pos - z_sign * 0.007, mat_idx=1)

make_mesh_obj("CradleGoldLattice", bm_lat_gold, mats=mat_gold_lattice, parent=res_root, smooth=True)
make_mesh_obj("CradleCyanLattice", bm_lat_cyan, mats=mat_cyan_lattice, parent=res_root, smooth=True)
make_mesh_obj("CradleVertexNodes", bm_nodes, mats=mat_gold_node, parent=res_root, smooth=True)
make_mesh_obj("CradlePoleClasps", bm_clasps, mats=[mat_obsidian, mat_gold], parent=res_root, smooth=False)

# ---------------------------------------------------------------------------
# 4. CYCLES AO + NORMAL/FACET BAKE -> 2K PBR & EMISSIVE TEXTURES
# ---------------------------------------------------------------------------
def smart_uv_and_bake(obj, tex_name, res=1024, bake_normal=False):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(55.0), island_margin=0.025)
    bpy.ops.object.mode_set(mode='OBJECT')

    tmp_mat = bpy.data.materials.new(f"_bake_{tex_name}")
    tmp_mat.use_nodes = True
    nt = tmp_mat.node_tree
    ao_img = bpy.data.images.new(f"{tex_name}_ao", width=res, height=res)
    img_node = nt.nodes.new("ShaderNodeTexImage")
    img_node.image = ao_img
    nt.nodes.active = img_node

    obj.data.materials.clear()
    obj.data.materials.append(tmp_mat)

    bpy.ops.object.bake(type='AO', margin=8)
    ao_arr = np.array(ao_img.pixels[:], dtype=np.float32).reshape((res, res, 4))[:, :, 0].copy()

    nrm_arr = None
    if bake_normal:
        nrm_img = bpy.data.images.new(f"{tex_name}_nrm", width=res, height=res)
        img_node.image = nrm_img
        bpy.ops.object.bake(type='NORMAL', normal_space='OBJECT', margin=8)
        nrm_arr = np.array(nrm_img.pixels[:], dtype=np.float32).reshape((res, res, 4))[:, :, :3].copy()

    bpy.data.materials.remove(tmp_mat)
    return ao_arr, nrm_arr

def save_np_image(name, rgb_arr, is_srgb=True):
    h, w, c = rgb_arr.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :c] = np.clip(rgb_arr, 0.0, 1.0)
    img = bpy.data.images.new(name, width=w, height=h, alpha=False)
    img.colorspace_settings.name = 'sRGB' if is_srgb else 'Non-Color'
    img.pixels.foreach_set(rgba.ravel())
    path = os.path.join(TEX_DIR, f"{name}.png")
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    img.pack()
    return img

def build_textured_material(name, albedo_img, orm_img, emissive_img=None, emissive_strength=1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.image = albedo_img
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    t_orm = nt.nodes.new("ShaderNodeTexImage")
    t_orm.image = orm_img
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    if emissive_img is not None:
        t_em = nt.nodes.new("ShaderNodeTexImage")
        t_em.image = emissive_img
        nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emissive_strength
    return mat

# --- FerriteOreRing 1K Cycles AO + Rich Burnished Bronze-Gold PBR ---
print("Baking Cycles AO for FerriteOreRing (1K)...")
ao_fer, _ = smart_uv_and_bake(ore_obj, "ferrite_ore", res=1024, bake_normal=False)
ao_f = np.clip((ao_fer - 0.12) / 0.88, 0.0, 1.0) ** 0.80
yy, xx = np.mgrid[0:1024, 0:1024].astype(np.float32) / 1024.0
grain = 0.90 + 0.10 * (0.5 + 0.5 * np.sin(xx * 240.0 + np.sin(yy * 60.0) * 2.5) * np.cos(yy * 180.0))

alb_f = np.zeros((1024, 1024, 3), dtype=np.float32)
alb_f[:, :, 0] = (0.28 + 0.62 * ao_f) * grain
alb_f[:, :, 1] = (0.14 + 0.48 * ao_f) * grain
alb_f[:, :, 2] = (0.02 + 0.16 * ao_f) * grain

orm_f = np.zeros((1024, 1024, 3), dtype=np.float32)
orm_f[:, :, 0] = ao_f
orm_f[:, :, 1] = 0.38 - 0.18 * ao_f + 0.04 * (1.0 - grain)
orm_f[:, :, 2] = 0.90 + 0.06 * ao_f

em_f = np.zeros((1024, 1024, 3), dtype=np.float32)
em_f[:, :, 0] = 0.90 * (0.25 + 0.75 * ao_f)
em_f[:, :, 1] = 0.48 * (0.20 + 0.80 * ao_f)
em_f[:, :, 2] = 0.06 * ao_f

mat_fer_pbr = build_textured_material(
    "FerriteOrePBR",
    save_np_image("ferrite_ore_albedo", alb_f, is_srgb=True),
    save_np_image("ferrite_ore_orm", orm_f, is_srgb=False),
    save_np_image("ferrite_ore_emissive", em_f, is_srgb=True),
    emissive_strength=0.22,
)
ore_obj.data.materials.clear()
ore_obj.data.materials.append(mat_fer_pbr)

# --- ResonanceCrystal 2K Cycles AO + Object-Normal Facet Contrast PBR/Emissive ---
print("Baking Cycles AO + Object-Normal for ResonanceCrystal (2K)...")
ao_crys, nrm_crys = smart_uv_and_bake(crystal_obj, "resonance_crystal", res=2048, bake_normal=True)
ao_c = np.clip((ao_crys - 0.08) / 0.92, 0.0, 1.0) ** 0.70

# Use baked object-space normals to give every crystal facet distinct jewel-like internal refraction contrast!
n_vec = nrm_crys * 2.0 - 1.0  # -1..1
# Directional internal prism refraction & facet stepping
facet_luma = np.clip(0.42 + 0.52 * n_vec[:, :, 0] + 0.44 * n_vec[:, :, 2] - 0.38 * n_vec[:, :, 1], 0.04, 1.0)
# Quantize/step facet contrast slightly for dramatic jewel-like amethyst-to-magenta plane separation
facet_step = np.clip((facet_luma - 0.06) / 0.94, 0.0, 1.0) ** 1.45
gnx = np.abs(np.gradient(n_vec[:, :, 0], axis=1)) + np.abs(np.gradient(n_vec[:, :, 0], axis=0))
gny = np.abs(np.gradient(n_vec[:, :, 1], axis=1)) + np.abs(np.gradient(n_vec[:, :, 1], axis=0))
gnz = np.abs(np.gradient(n_vec[:, :, 2], axis=1)) + np.abs(np.gradient(n_vec[:, :, 2], axis=0))
ridge = np.clip((gnx + gny + gnz) * 4.5, 0.0, 1.0)

# Deep royal amethyst shadow facets (#22043c) -> rich vivid magenta (#cc12e2) -> blazing lavender ridges (#ffc8ff)
f_val = facet_step * (0.35 + 0.65 * ao_c)
alb_c = np.zeros((2048, 2048, 3), dtype=np.float32)
alb_c[:, :, 0] = np.clip(0.10 + 0.78 * f_val + 0.38 * ridge, 0.0, 1.0)
alb_c[:, :, 1] = np.clip(0.01 + 0.08 * (f_val ** 2.4) + 0.52 * ridge, 0.0, 1.0)
alb_c[:, :, 2] = np.clip(0.20 + 0.72 * f_val + 0.34 * ridge, 0.0, 1.0)

orm_c = np.zeros((2048, 2048, 3), dtype=np.float32)
orm_c[:, :, 0] = ao_c
orm_c[:, :, 1] = np.clip(0.24 - 0.16 * f_val - 0.06 * ridge, 0.04, 0.24)
orm_c[:, :, 2] = 0.16 + 0.16 * ridge

# High-contrast internal jewel glow: dark facets stay deep violet, lit facets blaze vivid magenta, ridges sparkle!
em_c = np.zeros((2048, 2048, 3), dtype=np.float32)
em_c[:, :, 0] = np.clip(0.92 * (f_val ** 1.55) + 0.62 * ridge, 0.0, 1.0)
em_c[:, :, 1] = np.clip(0.04 * (f_val ** 2.8) + 0.60 * ridge, 0.0, 1.0)
em_c[:, :, 2] = np.clip(0.86 * (f_val ** 1.45) + 0.56 * ridge, 0.0, 1.0)

mat_crys_pbr = build_textured_material(
    "ResonanceCrystalPBR",
    save_np_image("resonance_crystal_albedo", alb_c, is_srgb=True),
    save_np_image("resonance_crystal_orm", orm_c, is_srgb=False),
    save_np_image("resonance_crystal_emissive", em_c, is_srgb=True),
    emissive_strength=0.68,
)
crystal_obj.data.materials.clear()
crystal_obj.data.materials.append(mat_crys_pbr)

# ---------------------------------------------------------------------------
# 5. Export GLB with high-quality JPEG textures (core glTF 2.0, < 3 MB!)
# ---------------------------------------------------------------------------
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format='GLB',
    export_apply=False,
    export_yup=True,
    export_materials='EXPORT',
    export_image_format='JPEG',
    export_image_quality=92,
    export_texcoords=True,
    export_normals=True,
    export_tangents=False,
    export_draco_mesh_compression_enable=False,
)
print(f"EXPORTED: {OUT_GLB} ({os.path.getsize(OUT_GLB):,} bytes)")
