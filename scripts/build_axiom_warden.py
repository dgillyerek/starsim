#!/usr/bin/env python3
"""
Procedural Blender 4.2.3 builder for StarSim's Axiom Sanctum Warden (axiom_warden.glb).
Final (v6):
  - Wide floating 6-fold hexagonal obsidian-slate armored chassis with stepped deck,
    machined radial panel seams, double-band brushed-gold perimeter trim, mid-edge
    armor clamps, corner buttresses, and 6 recessed side emitter bays with stepped
    brushed-gold arches and glowing cyan emitter dishes.
  - Central recessed cyan-lit hexagonal well housing a 6-fold faceted geodesic crystal
    dome (rich electric turquoise-cyan facets + luminous crown + crisp glowing ribs)
    and a delicate translucent outer hexagonal energy aura shell.
  - 6 detached floating faceted hexagonal armored shield plates with sleek beveled
    brushed-gold rims, machined outer armor ridge seams, recessed inner cyan emitter
    bays, and 4-strand branching electric-cyan lightning arcs.
  - Grounded hover stance (Y-min == 0.0), +X forward, real 2K Cycles AO baked onto
    UVMap_AO (TEXCOORD_1 -> glTF Occlusion), and Idle / Walk / Attack animation clips.
"""
import bpy
import bmesh
import math
import os
import sys
import random
import numpy as np
from mathutils import Vector, Matrix, Euler
from PIL import Image, ImageDraw, ImageFilter

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
FAST_MODE = "--fast" in argv
NO_BAKE = "--nobake" in argv
OUT_GLB = "/workspace/starsim-all-assets/axiom_warden/final/axiom_warden.glb"
TEX_DIR = "/workspace/starsim-all-assets/axiom_warden/work/textures_v6"
AO_SAMPLES = 16 if FAST_MODE else 48

for i, a in enumerate(argv):
    if a == "--out" and i + 1 < len(argv):
        OUT_GLB = argv[i + 1]
    elif a == "--texdir" and i + 1 < len(argv):
        TEX_DIR = argv[i + 1]
    elif a == "--samples" and i + 1 < len(argv):
        AO_SAMPLES = int(argv[i + 1])

os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(TEX_DIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = AO_SAMPLES
scene.cycles.use_denoising = False

# ---------------------------------------------------------------------------
# 1. PROCEDURAL PBR TEXTURES
# ---------------------------------------------------------------------------
TEX_SIZE = 1024

def make_fbm(h, w, seed=42, octaves=(6, 18, 54, 160)):
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    weight = 1.0
    total_w = 0.0
    for sc in octaves:
        gh = max(2, h // sc)
        gw = max(2, w // sc)
        grid = rng.random((gh, gw), dtype=np.float32)
        im = Image.fromarray((grid * 255).astype(np.uint8), mode='L').resize((w, h), Image.BICUBIC)
        acc += (np.array(im, dtype=np.float32) / 255.0) * weight
        total_w += weight
        weight *= 0.55
    return acc / max(total_w, 1e-6)

def save_png(im, path):
    im.save(path, format="PNG", optimize=True, compress_level=9)

def height_to_normal(height_arr, strength=1.8):
    gx = np.roll(height_arr, -1, axis=1) - np.roll(height_arr, 1, axis=1)
    gy = np.roll(height_arr, -1, axis=0) - np.roll(height_arr, 1, axis=0)
    nx = -gx * strength
    ny = -gy * strength
    nz = np.ones_like(height_arr)
    norm = np.sqrt(nx*nx + ny*ny + nz*nz) + 1e-8
    rgb = np.stack([(nx/norm)*0.5 + 0.5, (ny/norm)*0.5 + 0.5, (nz/norm)*0.5 + 0.5], axis=-1)
    return Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8), mode='RGB')

# A) Obsidian-Slate Armor PBR (satin dark charcoal-slate with subtle panel seams)
n1 = make_fbm(TEX_SIZE, TEX_SIZE, seed=101, octaves=(6, 18, 56, 160))
n2 = make_fbm(TEX_SIZE, TEX_SIZE, seed=202, octaves=(4, 12, 36, 96))
seam = np.ones((TEX_SIZE, TEX_SIZE), dtype=np.float32)
step = TEX_SIZE // 6
for k in range(0, TEX_SIZE, step):
    seam[max(0, k-1):min(TEX_SIZE, k+2), :] *= 0.52
    seam[:, max(0, k-1):min(TEX_SIZE, k+2)] *= 0.52

slate_r = np.clip((0.125 + 0.052 * n1 + 0.022 * n2) * seam, 0.042, 0.26)
slate_g = np.clip((0.138 + 0.056 * n1 + 0.024 * n2) * seam, 0.046, 0.28)
slate_b = np.clip((0.158 + 0.062 * n1 + 0.028 * n2) * seam, 0.052, 0.32)
slate_alb_p = os.path.join(TEX_DIR, "slate_albedo.png")
save_png(Image.fromarray((np.stack([slate_r, slate_g, slate_b], axis=-1) * 255).astype(np.uint8), mode='RGB'), slate_alb_p)

slate_rough = np.clip(0.38 + 0.16 * (1.0 - n1) + 0.10 * (1.0 - seam), 0.26, 0.68)
slate_metal = np.clip(0.42 + 0.12 * n2, 0.32, 0.58)
slate_orm_p = os.path.join(TEX_DIR, "slate_orm.png")
save_png(Image.fromarray((np.stack([np.ones_like(slate_rough), slate_rough, slate_metal], axis=-1) * 255).astype(np.uint8), mode='RGB'), slate_orm_p)

slate_nrm_p = os.path.join(TEX_DIR, "slate_normal.png")
save_png(height_to_normal(n1 * 0.35 + n2 * 0.25 + seam * 0.45, strength=1.4), slate_nrm_p)

# B) Warm Brushed Antique Gold Trim PBR
rng_g = np.random.default_rng(303)
streak = rng_g.normal(0.5, 0.12, (TEX_SIZE, TEX_SIZE // 16)).astype(np.float32)
streak_im = Image.fromarray(np.clip(streak * 255, 0, 255).astype(np.uint8), mode='L').resize((TEX_SIZE, TEX_SIZE), Image.BILINEAR)
st = np.array(streak_im, dtype=np.float32) / 255.0
ng = make_fbm(TEX_SIZE, TEX_SIZE, seed=304, octaves=(8, 24, 96))

gold_r = np.clip(0.60 + 0.11 * st + 0.05 * ng, 0.42, 0.82)
gold_g = np.clip(0.50 + 0.09 * st + 0.04 * ng, 0.34, 0.70)
gold_b = np.clip(0.29 + 0.06 * st + 0.03 * ng, 0.18, 0.46)
gold_alb_p = os.path.join(TEX_DIR, "gold_albedo.png")
save_png(Image.fromarray((np.stack([gold_r, gold_g, gold_b], axis=-1) * 255).astype(np.uint8), mode='RGB'), gold_alb_p)

gold_rough = np.clip(0.28 + 0.14 * (1.0 - st) + 0.06 * ng, 0.20, 0.46)
gold_metal = np.clip(0.86 + 0.08 * st, 0.78, 0.94)
gold_orm_p = os.path.join(TEX_DIR, "gold_orm.png")
save_png(Image.fromarray((np.stack([np.ones_like(gold_rough), gold_rough, gold_metal], axis=-1) * 255).astype(np.uint8), mode='RGB'), gold_orm_p)

gold_nrm_p = os.path.join(TEX_DIR, "gold_normal.png")
save_png(height_to_normal(st * 0.6 + ng * 0.4, strength=0.9), gold_nrm_p)

# C) Geodesic Crystal Facet Atlas (deep saturated turquoise-cyan facets + crisp luminous crown!)
AT_S = 512
cell = AT_S // 4
atlas = np.zeros((AT_S, AT_S, 3), dtype=np.float32)

def edge_dist(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    l2 = dx*dx + dy*dy + 1e-12
    t = np.clip(((px - x1)*dx + (py - y1)*dy) / l2, 0.0, 1.0)
    cx, cy = x1 + t*dx, y1 + t*dy
    return np.sqrt((px - cx)**2 + (py - cy)**2)

yy_c, xx_c = np.mgrid[0:cell, 0:cell]
ux = (xx_c + 0.5) / cell
uy = 1.0 - (yy_c + 0.5) / cell

d1 = edge_dist(ux, uy, 0.50, 0.94, 0.06, 0.08)
d2 = edge_dist(ux, uy, 0.06, 0.08, 0.94, 0.08)
d3 = edge_dist(ux, uy, 0.94, 0.08, 0.50, 0.94)
d_min = np.minimum(np.minimum(d1, d2), d3)
edge_glow = np.exp(- (d_min / 0.044) ** 1.65)
inner_core = np.exp(- ((ux - 0.5)**2 + (uy - 0.38)**2) / 0.16)

for row in range(4):
    tier = 1.0 - row / 3.0  # 1.0 at crown, 0.0 at base
    for col in range(4):
        facet_var = [-0.16, 0.06, -0.06, 0.16][col]
        # Rich deep electric cyan-blue on lower/mid tiers; luminous icy cyan only on crown facets!
        base_r = np.clip(0.002 + 0.12 * (tier ** 2.8) + 0.03 * facet_var, 0.001, 0.20)
        base_g = np.clip(0.24 + 0.46 * (tier ** 1.05) + 0.13 * facet_var, 0.14, 0.80)
        base_b = np.clip(0.46 + 0.44 * (tier ** 0.75) + 0.12 * facet_var, 0.34, 0.96)

        # Crisp luminous cyan-white facet edges
        r = np.clip(base_r + 0.05 * inner_core * (tier ** 2.4) + 0.26 * edge_glow, 0.0, 0.58)
        g = np.clip(base_g + 0.08 * inner_core + 0.40 * edge_glow, 0.0, 0.96)
        b = np.clip(base_b + 0.06 * inner_core + 0.30 * edge_glow, 0.0, 1.00)

        y0, y1 = row * cell, (row + 1) * cell
        x0, x1 = col * cell, (col + 1) * cell
        atlas[y0:y1, x0:x1, 0] = r
        atlas[y0:y1, x0:x1, 1] = g
        atlas[y0:y1, x0:x1, 2] = b

dome_em_p = os.path.join(TEX_DIR, "dome_emissive.png")
save_png(Image.fromarray((atlas * 255).astype(np.uint8), mode='RGB'), dome_em_p)

# ---------------------------------------------------------------------------
# 2. MATERIALS
# ---------------------------------------------------------------------------
def load_img(path, colorspace='sRGB'):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = colorspace
    return img

def make_pbr_mat(name, alb_p, orm_p, nrm_p, receive_ao=True, nrm_strength=0.35):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat["receive_ao"] = receive_ao
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.image = load_img(alb_p, 'sRGB')
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    t_orm = nt.nodes.new("ShaderNodeTexImage")
    t_orm.image = load_img(orm_p, 'Non-Color')
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    t_nrm = nt.nodes.new("ShaderNodeTexImage")
    t_nrm.image = load_img(nrm_p, 'Non-Color')
    nrm = nt.nodes.new("ShaderNodeNormalMap")
    nrm.inputs["Strength"].default_value = nrm_strength
    nt.links.new(t_nrm.outputs["Color"], nrm.inputs["Color"])
    nt.links.new(nrm.outputs["Normal"], bsdf.inputs["Normal"])
    return mat

mat_slate = make_pbr_mat("Mat_ObsidianSlate", slate_alb_p, slate_orm_p, slate_nrm_p, receive_ao=True, nrm_strength=0.35)
mat_gold  = make_pbr_mat("Mat_BrushedGold", gold_alb_p, gold_orm_p, gold_nrm_p, receive_ao=True, nrm_strength=0.25)

def make_solid_mat(name, color, metallic=0.65, roughness=0.45, receive_ao=True, emission=None, em_strength=0.0, alpha=1.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat["receive_ao"] = receive_ao
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission is not None and em_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = em_strength
    if alpha < 0.999:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = 'BLEND'
    return mat

mat_dark_mech = make_solid_mat("Mat_DarkMech", (0.044, 0.054, 0.068), metallic=0.55, roughness=0.48, receive_ao=True)
mat_well_glow = make_solid_mat("Mat_WellGlow", (0.02, 0.14, 0.22), metallic=0.25, roughness=0.48, receive_ao=True, emission=(0.02, 0.46, 0.76), em_strength=0.38)
mat_bay_dish  = make_solid_mat("Mat_BayDish",  (0.02, 0.16, 0.26), metallic=0.20, roughness=0.40, receive_ao=False, emission=(0.02, 0.56, 0.92), em_strength=0.76)
mat_emitter_core = make_solid_mat("Mat_EmitterCore", (0.03, 0.20, 0.28), metallic=0.0, roughness=0.20, receive_ao=False, emission=(0.08, 0.78, 1.0), em_strength=1.42)
mat_lightning = make_solid_mat("Mat_Lightning", (0.04, 0.22, 0.32), metallic=0.0, roughness=0.15, receive_ao=False, emission=(0.14, 0.84, 1.0), em_strength=1.55)
mat_lightning_halo = make_solid_mat("Mat_LightningHalo", (0.02, 0.18, 0.28), metallic=0.0, roughness=0.2, receive_ao=False, emission=(0.03, 0.62, 0.98), em_strength=0.62, alpha=0.24)
mat_dome_ribs = make_solid_mat("Mat_DomeRibs", (0.04, 0.24, 0.34), metallic=0.0, roughness=0.15, receive_ao=False, emission=(0.18, 0.88, 1.0), em_strength=1.18)
mat_aura_shell = make_solid_mat("Mat_AuraShell", (0.02, 0.42, 0.72), metallic=0.0, roughness=0.20, receive_ao=False, emission=(0.03, 0.60, 0.94), em_strength=0.24, alpha=0.055)
mat_aura_wire = make_solid_mat("Mat_AuraWire", (0.04, 0.36, 0.52), metallic=0.0, roughness=0.20, receive_ao=False, emission=(0.08, 0.76, 1.0), em_strength=0.74, alpha=0.35)

# Dome Core material: dark-teal BaseColor + rich saturated electric turquoise-cyan Emission!
mat_dome_core = bpy.data.materials.new("Mat_DomeCore")
mat_dome_core.use_nodes = True
mat_dome_core["receive_ao"] = False
nt = mat_dome_core.node_tree
bsdf = nt.nodes.get("Principled BSDF")
bsdf.inputs["Base Color"].default_value = (0.006, 0.055, 0.095, 1.0)
bsdf.inputs["Metallic"].default_value = 0.05
bsdf.inputs["Roughness"].default_value = 0.34
t_dome = nt.nodes.new("ShaderNodeTexImage")
t_dome.image = load_img(dome_em_p, 'sRGB')
nt.links.new(t_dome.outputs["Color"], bsdf.inputs["Emission Color"])
bsdf.inputs["Emission Strength"].default_value = 0.96

# ---------------------------------------------------------------------------
# 3. GEOMETRY HELPERS
# ---------------------------------------------------------------------------
def hex_ring(r, z, angle_offset=0.0):
    return [Vector((r * math.cos(angle_offset + k * math.pi / 3.0),
                    r * math.sin(angle_offset + k * math.pi / 3.0),
                    z)) for k in range(6)]

def create_mesh_obj(name, bm, mat, parent=None, smooth=False):
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    if parent is not None:
        obj.parent = parent
    if smooth:
        for p in obj.data.polygons:
            p.use_smooth = True
    uv_layer = obj.data.uv_layers.new(name="UVMap")
    obj.data.uv_layers.active = uv_layer
    for poly in obj.data.polygons:
        n = poly.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for li in poly.loop_indices:
            v = obj.data.vertices[obj.data.loops[li].vertex_index].co
            if az >= ax and az >= ay:
                uv_layer.data[li].uv = (v.x * 0.85 + 0.5, v.y * 0.85 + 0.5)
            elif ax >= ay:
                uv_layer.data[li].uv = (v.y * 0.85 + 0.5, v.z * 0.85 + 0.5)
            else:
                uv_layer.data[li].uv = (v.x * 0.85 + 0.5, v.z * 0.85 + 0.5)
    return obj

def make_hex_profile_solid(name, profile_rz, mat, parent=None, cap_bottom=True, cap_top=True, angle_offset=0.0):
    bm = bmesh.new()
    rings = []
    for r, z in profile_rz:
        pts = hex_ring(r, z, angle_offset=angle_offset)
        rings.append([bm.verts.new(p) for p in pts])
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(6):
            kn = (k + 1) % 6
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    if cap_bottom:
        bm.faces.new(list(reversed(rings[0])))
    if cap_top:
        bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return create_mesh_obj(name, bm, mat, parent=parent)

def make_hex_annulus(name, r_in, r_out, z_bot, z_top, mat, parent=None, bevel_top=0.009, angle_offset=0.0):
    bm = bmesh.new()
    b = bevel_top
    sec = [
        (r_in, z_bot),
        (r_out, z_bot),
        (r_out, z_top - b),
        (r_out - b, z_top),
        (r_in + b, z_top),
        (r_in, z_top - b),
    ]
    rings = []
    for r, z in sec:
        rings.append([bm.verts.new(p) for p in hex_ring(r, z, angle_offset=angle_offset)])
    ns = len(sec)
    for s in range(ns):
        sn = (s + 1) % ns
        r0, r1 = rings[s], rings[sn]
        for k in range(6):
            kn = (k + 1) % 6
            bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return create_mesh_obj(name, bm, mat, parent=parent)

def make_tube_along_points(bm, pts, radius, segs=6):
    rings = []
    for idx, p in enumerate(pts):
        if idx == 0:
            tang = (pts[1] - pts[0]).normalized()
        elif idx == len(pts) - 1:
            tang = (pts[-1] - pts[-2]).normalized()
        else:
            tang = (pts[idx + 1] - pts[idx - 1]).normalized()
        up = Vector((0, 0, 1)) if abs(tang.z) < 0.92 else Vector((1, 0, 0))
        u = tang.cross(up).normalized()
        v = tang.cross(u).normalized()
        ring = []
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            off = (u * math.cos(ang) + v * math.sin(ang)) * radius
            ring.append(bm.verts.new(p + off))
        rings.append(ring)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])

# ---------------------------------------------------------------------------
# 4. BUILD SANCTUM WARDEN HIERARCHY
# ---------------------------------------------------------------------------
Root = bpy.data.objects.new("Warden_Root", None)
scene.collection.objects.link(Root)

Chassis = bpy.data.objects.new("Chassis_Group", None)
scene.collection.objects.link(Chassis)
Chassis.parent = Root

# ---- 4A. MAIN HEXAGONAL CHASSIS BODY ----
hull_profile = [
    (0.68, 0.08),   # underbelly base
    (0.92, 0.16),   # lower bevel flare
    (1.01, 0.24),   # lower main belt
    (1.03, 0.37),   # upper main belt
    (0.97, 0.44),   # outer deck chamfer
    (0.85, 0.465),  # outer armor terrace
    (0.62, 0.475),  # inner deck terrace
]
make_hex_profile_solid("Chassis_MainHull", hull_profile, mat_slate, parent=Chassis, cap_bottom=True, cap_top=True)

# Recessed central hexagonal well (dark cyan-lit moat around the dome)
well_profile = [
    (0.51, 0.28),
    (0.57, 0.40),
    (0.618, 0.478),
]
make_hex_profile_solid("Chassis_WellInterior", well_profile, mat_well_glow, parent=Chassis, cap_bottom=True, cap_top=False)

# Recessed dark channel between the two concentric brushed-gold bands
make_hex_annulus("Chassis_MidDeckTrack", 0.678, 0.778, 0.458, 0.480, mat_dark_mech, parent=Chassis, bevel_top=0.006)

# Signature Double-Band Brushed-Gold Perimeter Trim
make_hex_annulus("Gold_OuterDeckBand", 0.776, 0.818, 0.452, 0.492, mat_gold, parent=Chassis, bevel_top=0.008)
make_hex_annulus("Gold_InnerDeckBand", 0.635, 0.678, 0.460, 0.498, mat_gold, parent=Chassis, bevel_top=0.008)
# Thin inner well lip brushed-gold bezel around the dome base
make_hex_annulus("Gold_WellBaseBezel", 0.458, 0.500, 0.340, 0.366, mat_gold, parent=Chassis, bevel_top=0.006)

# 6 Corner Armor Buttresses & machined radial panel seam grooves on outer deck
bm_butt = bmesh.new()
bm_ribs = bmesh.new()
bm_seams = bmesh.new()
for k in range(6):
    ang = k * math.pi / 3.0
    rot = Matrix.Rotation(ang, 4, 'Z')
    mat_box = rot @ Matrix.Translation((0.99, 0.0, 0.310)) @ Matrix.Diagonal((0.095, 0.145, 0.165, 1.0))
    bmesh.ops.create_cube(bm_butt, size=1.0, matrix=mat_box)
    mat_rib = rot @ Matrix.Translation((0.895, 0.0, 0.466)) @ Matrix.Diagonal((0.125, 0.052, 0.022, 1.0))
    bmesh.ops.create_cube(bm_ribs, size=1.0, matrix=mat_rib)
    for sgn in (-1.0, 1.0):
        rot_s = Matrix.Rotation(ang + sgn * math.radians(14.0), 4, 'Z')
        m_seam = rot_s @ Matrix.Translation((0.875, 0.0, 0.456)) @ Matrix.Diagonal((0.14, 0.012, 0.012, 1.0))
        bmesh.ops.create_cube(bm_seams, size=1.0, matrix=m_seam)
bmesh.ops.bevel(bm_butt, geom=list(bm_butt.edges), offset=0.015, segments=1, affect='EDGES')
bmesh.ops.bevel(bm_ribs, geom=list(bm_ribs.edges), offset=0.005, segments=1, affect='EDGES')
create_mesh_obj("Chassis_CornerButtresses", bm_butt, mat_slate, parent=Chassis)
create_mesh_obj("Chassis_CornerDeckBridges", bm_ribs, mat_slate, parent=Chassis)
create_mesh_obj("Chassis_DeckPanelSeams", bm_seams, mat_dark_mech, parent=Chassis)

# ---- 4B. 6 RECESSED SIDE EMITTER BAYS + STEPPED GOLD ARCHES + CYAN GLOW DISHES ----
bm_bays = bmesh.new()
bm_bay_gold = bmesh.new()
bm_bay_dish = bmesh.new()
bm_bay_glow = bmesh.new()
bm_edge_clamps = bmesh.new()

apothem = 0.892
for k in range(6):
    ang = (k * 60.0 + 30.0) * math.pi / 180.0
    rot = Matrix.Rotation(ang, 4, 'Z')

    m_bay = rot @ Matrix.Translation((apothem - 0.012, 0.0, 0.295)) @ Matrix.Diagonal((0.085, 0.34, 0.140, 1.0))
    bmesh.ops.create_cube(bm_bays, size=1.0, matrix=m_bay)

    m_top = rot @ Matrix.Translation((apothem + 0.018, 0.0, 0.375)) @ Matrix.Diagonal((0.056, 0.38, 0.028, 1.0))
    bmesh.ops.create_cube(bm_bay_gold, size=1.0, matrix=m_top)
    m_bot = rot @ Matrix.Translation((apothem + 0.014, 0.0, 0.215)) @ Matrix.Diagonal((0.050, 0.38, 0.022, 1.0))
    bmesh.ops.create_cube(bm_bay_gold, size=1.0, matrix=m_bot)
    for side in (-1.0, 1.0):
        m_pil = rot @ Matrix.Translation((apothem + 0.014, side * 0.180, 0.295)) @ Matrix.Diagonal((0.054, 0.032, 0.165, 1.0))
        bmesh.ops.create_cube(bm_bay_gold, size=1.0, matrix=m_pil)

    m_dish = rot @ Matrix.Translation((apothem + 0.022, 0.0, 0.295)) @ Matrix.Rotation(math.pi / 2.0, 4, 'Y')
    bmesh.ops.create_cone(bm_bay_dish, cap_ends=True, cap_tris=False, segments=10, radius1=0.098, radius2=0.078, depth=0.018, matrix=m_dish)
    m_core = rot @ Matrix.Translation((apothem + 0.032, 0.0, 0.295)) @ Matrix.Rotation(math.pi / 2.0, 4, 'Y')
    bmesh.ops.create_cone(bm_bay_glow, cap_ends=True, cap_tris=False, segments=8, radius1=0.050, radius2=0.035, depth=0.028, matrix=m_core)

    m_clamp = rot @ Matrix.Translation((0.742, 0.0, 0.484)) @ Matrix.Diagonal((0.135, 0.120, 0.024, 1.0))
    bmesh.ops.create_cube(bm_edge_clamps, size=1.0, matrix=m_clamp)

bmesh.ops.bevel(bm_bay_gold, geom=list(bm_bay_gold.edges), offset=0.005, segments=1, affect='EDGES')
bmesh.ops.bevel(bm_edge_clamps, geom=list(bm_edge_clamps.edges), offset=0.005, segments=1, affect='EDGES')
create_mesh_obj("Chassis_EmitterBays", bm_bays, mat_dark_mech, parent=Chassis)
create_mesh_obj("Chassis_EmitterGoldArch", bm_bay_gold, mat_gold, parent=Chassis)
create_mesh_obj("Chassis_EmitterGlowDishes", bm_bay_dish, mat_bay_dish, parent=Chassis)
create_mesh_obj("Chassis_EmitterCores", bm_bay_glow, mat_emitter_core, parent=Chassis)
create_mesh_obj("Chassis_MidEdgeClamps", bm_edge_clamps, mat_slate, parent=Chassis)

# ---- 4C. TRUE 6-FOLD SYMMETRIC GEODESIC CYAN ENERGY DOME + WIREFRAME RIBS + OUTER HEX AURA ----
DomeGroup = bpy.data.objects.new("Dome_Group", None)
scene.collection.objects.link(DomeGroup)
DomeGroup.parent = Chassis

def build_hex_geodesic_dome(r_xy, z_base, height, rings_spec):
    verts = [Vector((0.0, 0.0, z_base + height))]
    ring_indices = []
    for n, rf, zf, aoff in rings_spec:
        idxs = []
        for k in range(n):
            ang = math.radians(aoff) + 2.0 * math.pi * k / n
            hex_mod = 1.0 + 0.032 * math.cos(6.0 * ang) * (rf ** 1.5)
            r = r_xy * rf * hex_mod
            verts.append(Vector((r * math.cos(ang), r * math.sin(ang), z_base + height * zf)))
            idxs.append(len(verts) - 1)
        ring_indices.append(idxs)

    tris = []
    r0 = ring_indices[0]
    for k in range(len(r0)):
        tris.append((0, r0[k], r0[(k + 1) % len(r0)]))

    for ti in range(len(ring_indices) - 1):
        ra = ring_indices[ti]
        rb = ring_indices[ti + 1]
        na, nb = len(ra), len(rb)
        if nb == na * 2:
            for k in range(na):
                a0, a1 = ra[k], ra[(k + 1) % na]
                b0, b1, b2 = rb[(2*k)%nb], rb[(2*k+1)%nb], rb[(2*k+2)%nb]
                tris.append((a0, b0, b1))
                tris.append((a0, b1, a1))
                tris.append((a1, b1, b2))
        elif nb == na:
            for k in range(na):
                a0, a1 = ra[k], ra[(k + 1) % na]
                b0, b1 = rb[k], rb[(k + 1) % nb]
                tris.append((a0, b0, b1))
                tris.append((a0, b1, a1))
        else:
            for sec in range(6):
                ia0, ia1, ia2 = ra[(2*sec)%na], ra[(2*sec+1)%na], ra[(2*sec+2)%na]
                ib0, ib1, ib2, ib3 = rb[(3*sec)%nb], rb[(3*sec+1)%nb], rb[(3*sec+2)%nb], rb[(3*sec+3)%nb]
                tris.append((ia0, ib0, ib1))
                tris.append((ia0, ib1, ia1))
                tris.append((ia1, ib1, ib2))
                tris.append((ia1, ib2, ia2))
                tris.append((ia2, ib2, ib3))

    edges = set()
    for a, b, c in tris:
        for u, v in ((a, b), (b, c), (c, a)):
            edges.add((min(u, v), max(u, v)))
    return verts, tris, edges

# Broad jewel-crowned geodesic dome seated inside the recessed hexagonal well
dome_z_base = 0.35
dome_r_xy = 0.455
dome_h = 0.305
dome_rings = [
    (6,  0.35, 0.94, 0.0),
    (12, 0.67, 0.72, 0.0),
    (18, 0.91, 0.36, 0.0),
    (18, 1.00, 0.00, 10.0),
]
d_verts, d_tris, d_edges = build_hex_geodesic_dome(dome_r_xy, dome_z_base, dome_h, dome_rings)

bm_dome = bmesh.new()
bm_verts = [bm_dome.verts.new(v) for v in d_verts]
for a, b, c in d_tris:
    bm_dome.faces.new((bm_verts[a], bm_verts[b], bm_verts[c]))
bmesh.ops.recalc_face_normals(bm_dome, faces=bm_dome.faces)

dome_mesh = bpy.data.meshes.new("Dome_Core_Mesh")
bm_dome.normal_update()
bm_dome.to_mesh(dome_mesh)
bm_dome.free()
dome_obj = bpy.data.objects.new("Dome_Core", dome_mesh)
scene.collection.objects.link(dome_obj)
dome_obj.data.materials.append(mat_dome_core)
dome_obj.parent = DomeGroup

uv_d = dome_obj.data.uv_layers.new(name="UVMap")
dome_obj.data.uv_layers.active = uv_d
for p_idx, poly in enumerate(dome_obj.data.polygons):
    poly.use_smooth = False
    z_avg = sum(dome_obj.data.vertices[dome_obj.data.loops[li].vertex_index].co.z for li in poly.loop_indices) / len(poly.loop_indices)
    zh = max(0.0, min(0.999, (z_avg - dome_z_base) / dome_h))
    row = min(3, max(0, int((1.0 - zh) * 4.0)))
    col = (p_idx * 3 + row) % 4
    u0 = col * 0.25
    v0 = (3 - row) * 0.25
    tri_uvs = [
        (u0 + 0.50 * 0.25, v0 + 0.94 * 0.25),
        (u0 + 0.06 * 0.25, v0 + 0.08 * 0.25),
        (u0 + 0.94 * 0.25, v0 + 0.08 * 0.25),
    ]
    for li_i, li in enumerate(poly.loop_indices):
        uv_d.data[li].uv = tri_uvs[li_i % 3]

bm_dribs = bmesh.new()
for u, v in d_edges:
    p0, p1 = d_verts[u], d_verts[v]
    n0 = Vector((p0.x, p0.y, p0.z - dome_z_base)).normalized()
    n1 = Vector((p1.x, p1.y, p1.z - dome_z_base)).normalized()
    make_tube_along_points(bm_dribs, [p0 + n0 * 0.0035, p1 + n1 * 0.0035], radius=0.0048, segs=4)
create_mesh_obj("Dome_GeodesicRibs", bm_dribs, mat_dome_ribs, parent=DomeGroup)

# Subtle outer translucent hexagonal energy shell + wispy cage
aura_rings = [
    (6,  0.46, 0.95, 30.0),
    (12, 0.86, 0.56, 15.0),
    (12, 1.00, 0.08, 15.0),
]
a_verts, a_tris, a_edges = build_hex_geodesic_dome(dome_r_xy * 1.18, dome_z_base + 0.02, dome_h * 1.14, aura_rings)
bm_aura = bmesh.new()
av_bm = [bm_aura.verts.new(v) for v in a_verts]
for a, b, c in a_tris:
    bm_aura.faces.new((av_bm[a], av_bm[b], av_bm[c]))
bmesh.ops.recalc_face_normals(bm_aura, faces=bm_aura.faces)
create_mesh_obj("Dome_OuterAuraShell", bm_aura, mat_aura_shell, parent=DomeGroup, smooth=False)

bm_awire = bmesh.new()
for u, v in a_edges:
    make_tube_along_points(bm_awire, [a_verts[u], a_verts[v]], radius=0.0036, segs=4)
create_mesh_obj("Dome_OuterAuraWire", bm_awire, mat_aura_wire, parent=DomeGroup)

# ---- 4D. 6 DETACHED FLOATING ARMORED SHIELD PLATES + LIGHTNING TETHERS ----
shield_pivots = []

def build_shield_plate_local(name_prefix, parent):
    """Sculpted faceted hexagonal shield plate with sleek beveled gold rim, outer seam & inner cyan emitter."""
    hw = 0.340
    hm = 0.200
    hh = 0.210
    hz = 0.075

    outline_yz = [
        ( hm,  hh),
        ( hw,  hz),
        ( hw, -hz),
        ( hm, -hh),
        (-hm, -hh),
        (-hw, -hz),
        (-hw,  hz),
        (-hm,  hh),
    ]
    n = len(outline_yz)

    # 1) Sleek Beveled Brushed-Gold Rim Frame
    bm_g = bmesh.new()
    r_back_out  = [bm_g.verts.new(Vector((-0.044, y, z))) for y, z in outline_yz]
    r_front_out = [bm_g.verts.new(Vector(( 0.022, y, z))) for y, z in outline_yz]
    r_front_in  = [bm_g.verts.new(Vector(( 0.040, y * 0.88, z * 0.85))) for y, z in outline_yz]
    r_back_in   = [bm_g.verts.new(Vector((-0.044, y * 0.86, z * 0.82))) for y, z in outline_yz]
    r_back_lip  = [bm_g.verts.new(Vector((-0.030, y * 0.82, z * 0.78))) for y, z in outline_yz]

    for i in range(n):
        j = (i + 1) % n
        bm_g.faces.new((r_back_out[i], r_back_out[j], r_front_out[j], r_front_out[i]))
        bm_g.faces.new((r_front_out[i], r_front_out[j], r_front_in[j], r_front_in[i]))
        bm_g.faces.new((r_back_in[i], r_back_in[j], r_back_out[j], r_back_out[i]))
        bm_g.faces.new((r_back_lip[i], r_back_lip[j], r_back_in[j], r_back_in[i]))
    bmesh.ops.recalc_face_normals(bm_g, faces=bm_g.faces)
    create_mesh_obj(name_prefix + "_GoldRim", bm_g, mat_gold, parent=parent)

    # 2) Faceted Obsidian-Slate Outer Armor Core with bold central beveled ridge
    bm_s = bmesh.new()
    base_ring = [bm_s.verts.new(Vector((0.028, y * 0.89, z * 0.86))) for y, z in outline_yz]
    mid_ring  = [bm_s.verts.new(Vector((0.098, y * 0.48, z * 0.34))) for y, z in outline_yz]
    for i in range(n):
        j = (i + 1) % n
        bm_s.faces.new((base_ring[i], base_ring[j], mid_ring[j], mid_ring[i]))
    bm_s.faces.new(mid_ring)
    back_ring = [bm_s.verts.new(Vector((-0.032, y * 0.84, z * 0.80))) for y, z in outline_yz]
    for i in range(n):
        j = (i + 1) % n
        bm_s.faces.new((back_ring[j], back_ring[i], base_ring[i], base_ring[j]))
    bm_s.faces.new(list(reversed(back_ring)))
    bmesh.ops.recalc_face_normals(bm_s, faces=bm_s.faces)
    create_mesh_obj(name_prefix + "_ArmorCore", bm_s, mat_slate, parent=parent)

    # 3) Inner Recessed Mechanical Bay + Cyan Glow Dish + Emitter Pad
    bm_in = bmesh.new()
    m_pad = Matrix.Translation((-0.042, 0.0, 0.0)) @ Matrix.Diagonal((0.024, 0.30, 0.17, 1.0))
    bmesh.ops.create_cube(bm_in, size=1.0, matrix=m_pad)
    create_mesh_obj(name_prefix + "_InnerBay", bm_in, mat_dark_mech, parent=parent)

    bm_dish = bmesh.new()
    m_dish = Matrix.Translation((-0.052, 0.0, 0.0)) @ Matrix.Rotation(-math.pi / 2.0, 4, 'Y')
    bmesh.ops.create_cone(bm_dish, cap_ends=True, cap_tris=False, segments=10, radius1=0.098, radius2=0.074, depth=0.016, matrix=m_dish)
    create_mesh_obj(name_prefix + "_InnerGlowDish", bm_dish, mat_bay_dish, parent=parent)

    bm_em = bmesh.new()
    m_em = Matrix.Translation((-0.060, 0.0, 0.0)) @ Matrix.Rotation(-math.pi / 2.0, 4, 'Y')
    bmesh.ops.create_cone(bm_em, cap_ends=True, cap_tris=False, segments=8, radius1=0.052, radius2=0.036, depth=0.024, matrix=m_em)
    create_mesh_obj(name_prefix + "_InnerEmitter", bm_em, mat_emitter_core, parent=parent)

# Refined shield elevation & 17 deg upward-catching flare
shield_radius = 1.24
shield_z = 0.352
shield_tilt = math.radians(17.0)

for k in range(6):
    ang = (k * 60.0 + 30.0) * math.pi / 180.0
    piv = bpy.data.objects.new(f"Shield_Pivot_{k}", None)
    scene.collection.objects.link(piv)
    piv.parent = Chassis
    piv.location = Vector((shield_radius * math.cos(ang), shield_radius * math.sin(ang), shield_z))
    piv.rotation_euler = Euler((0.0, -shield_tilt, ang), 'XYZ')
    shield_pivots.append((piv, ang))

    build_shield_plate_local(f"Shield_{k}", piv)

    # 4-strand branching electric-cyan lightning arcs
    rng_l = random.Random(700 + k * 43)
    p_start = Vector((apothem + 0.028, 0.0, 0.295))
    m_piv = Matrix.Translation(piv.location) @ piv.rotation_euler.to_matrix().to_4x4()
    p_end = m_piv @ Vector((-0.062, 0.0, 0.0))
    p_start_rot = Matrix.Rotation(ang, 4, 'Z') @ p_start

    bm_l = bmesh.new()
    bm_lh = bmesh.new()
    strands = [
        (0.0082, 0.035, 10,  0.00),
        (0.0060, 0.055, 11,  0.030),
        (0.0055, 0.052, 9,  -0.030),
        (0.0042, 0.072, 10,  0.015),
    ]
    dvec = (p_end - p_start_rot).normalized()
    side_u = dvec.cross(Vector((0, 0, 1))).normalized()
    side_v = dvec.cross(side_u).normalized()

    for s_idx, (rad, amp, nseg, bias) in enumerate(strands):
        pts = []
        for si in range(nseg + 1):
            t = si / nseg
            base = p_start_rot.lerp(p_end, t)
            env = math.sin(math.pi * t)
            if si == 0 or si == nseg:
                off = Vector((0, 0, 0))
            else:
                off = side_u * (rng_l.uniform(-amp, amp) * env + bias * env) + side_v * (rng_l.uniform(-amp * 0.85, amp * 0.85) * env)
            pts.append(base + off)
        make_tube_along_points(bm_l, pts, radius=rad, segs=5)
        if s_idx <= 1:
            make_tube_along_points(bm_lh, pts, radius=rad * 2.5, segs=6)

    create_mesh_obj(f"Lightning_Core_{k}", bm_l, mat_lightning, parent=Chassis)
    create_mesh_obj(f"Lightning_Halo_{k}", bm_lh, mat_lightning_halo, parent=Chassis)

# ---------------------------------------------------------------------------
# 5. GROUNDING CHECK (Exact Y-min == 0.0 in glTF <=> Z-min == 0.0 in Blender)
# ---------------------------------------------------------------------------
bpy.context.view_layer.update()
min_z = 1e9
for obj in bpy.data.objects:
    if obj.type == 'MESH':
        mw = obj.matrix_world
        for v in obj.data.vertices:
            wz = (mw @ v.co).z
            if wz < min_z:
                min_z = wz
Root.location.z -= min_z
bpy.context.view_layer.update()

min_v = Vector((1e9, 1e9, 1e9))
max_v = Vector((-1e9, -1e9, -1e9))
for obj in bpy.data.objects:
    if obj.type == 'MESH':
        mw = obj.matrix_world
        for v in obj.data.vertices:
            wc = mw @ v.co
            min_v.x = min(min_v.x, wc.x); max_v.x = max(max_v.x, wc.x)
            min_v.y = min(min_v.y, wc.y); max_v.y = max(max_v.y, wc.y)
            min_v.z = min(min_v.z, wc.z); max_v.z = max(max_v.z, wc.z)
print(f"Meshes: {len([o for o in bpy.data.objects if o.type == 'MESH'])} | Exact BBox: min=({min_v.x:.4f}, {min_v.y:.4f}, {min_v.z:.4f}) max=({max_v.x:.4f}, {max_v.y:.4f}, {max_v.z:.4f})")

# ---------------------------------------------------------------------------
# 6. CYCLES 2K AMBIENT OCCLUSION BAKE (UVMap_AO -> glTF OcclusionTexture)
# ---------------------------------------------------------------------------
if not NO_BAKE:
    AO_SIZE = 1024 if FAST_MODE else 2048
    ao_path = os.path.join(TEX_DIR, "baked_ao.png")
    ao_img = bpy.data.images.new("BakedAO", width=AO_SIZE, height=AO_SIZE, alpha=False)
    ao_img.colorspace_settings.name = 'Non-Color'

    ao_meshes = [o for o in bpy.data.objects if o.type == 'MESH' and o.data.materials and any(m.get("receive_ao", False) for m in o.data.materials if m)]
    bpy.ops.object.select_all(action='DESELECT')
    for o in ao_meshes:
        uv_ao = o.data.uv_layers.new(name="UVMap_AO")
        o.data.uv_layers.active = uv_ao
        o.select_set(True)
    bpy.context.view_layer.objects.active = ao_meshes[0]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.008)
    bpy.ops.object.mode_set(mode='OBJECT')

    bake_nodes = []
    for mat in bpy.data.materials:
        if mat.get("receive_ao", False) and mat.use_nodes:
            nt = mat.node_tree
            node = nt.nodes.new("ShaderNodeTexImage")
            node.image = ao_img
            node.select = True
            nt.nodes.active = node
            bake_nodes.append((mat, node))

    scene.cycles.bake_type = 'AO'
    scene.render.bake.margin = 4
    scene.render.bake.use_clear = True
    if not scene.world:
        scene.world = bpy.data.worlds.new("World")
    scene.world.light_settings.distance = 0.35
    print(f"Baking {AO_SIZE}x{AO_SIZE} Cycles AO ({scene.cycles.samples} samples) across {len(ao_meshes)} meshes...")
    bpy.ops.object.bake(type='AO')
    ao_img.filepath_raw = ao_path
    ao_img.file_format = 'PNG'
    ao_img.save()

    im_ao = Image.open(ao_path).convert("L")
    arr_ao = np.array(im_ao, dtype=np.float32) / 255.0
    arr_ao = np.clip(np.power(arr_ao, 1.30) * 0.88 + 0.12, 0.12, 1.0)
    save_png(Image.fromarray((arr_ao * 255).astype(np.uint8), mode='L'), ao_path)
    ao_img.reload()
    print(f"Saved Cycles AO: {ao_path} ({os.path.getsize(ao_path):,} bytes)")

    gltf_grp = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    gltf_grp.interface.new_socket(name="Occlusion", in_out='INPUT', socket_type='NodeSocketFloat')

    for mat, bnode in bake_nodes:
        nt = mat.node_tree
        uv_ao_node = nt.nodes.new("ShaderNodeUVMap")
        uv_ao_node.uv_map = "UVMap_AO"
        nt.links.new(uv_ao_node.outputs["UV"], bnode.inputs["Vector"])
        gnode = nt.nodes.new("ShaderNodeGroup")
        gnode.node_tree = gltf_grp
        nt.links.new(bnode.outputs["Color"], gnode.inputs["Occlusion"])

    for o in ao_meshes:
        o.data.uv_layers.active = o.data.uv_layers["UVMap"]

# ---------------------------------------------------------------------------
# 7. STAR-SIM GLTF ANIMATIONS (Idle, Walk, Attack)
# ---------------------------------------------------------------------------
root_z0 = Root.location.z
base_shield_locs = [(piv, piv.location.copy(), piv.rotation_euler.copy(), ang) for piv, ang in shield_pivots]

def kf_loc(obj, f): obj.keyframe_insert(data_path="location", frame=f)
def kf_rot(obj, f): obj.keyframe_insert(data_path="rotation_euler", frame=f)
def kf_scale(obj, f): obj.keyframe_insert(data_path="scale", frame=f)

def make_clip(clip_name, n_frames, pose_fn):
    for o in bpy.data.objects:
        if o.animation_data:
            o.animation_data.action = None
    touched = set()
    for f in range(1, n_frames + 1):
        t = (f - 1) / max(n_frames - 1, 1)
        objs = pose_fn(t, f)
        touched.update(objs)
    for o in touched:
        if o.animation_data and o.animation_data.action:
            act = o.animation_data.action
            act.name = f"{clip_name}_{o.name}"
            track = o.animation_data.nla_tracks.new()
            track.name = clip_name
            strip = track.strips.new(clip_name, 1, act)
            strip.action_frame_start = 1
            strip.action_frame_end = n_frames
            track.mute = True
            o.animation_data.action = None

def idle_pose(t, f):
    s = 0.5 - 0.5 * math.cos(2.0 * math.pi * t)
    Root.location.z = root_z0 + 0.055 * s
    kf_loc(Root, f)
    sc = 1.0 + 0.022 * math.sin(2.0 * math.pi * t)
    DomeGroup.scale = (sc, sc, 1.0 + 0.03 * s)
    kf_scale(DomeGroup, f)
    out = [Root, DomeGroup]
    for piv, loc0, rot0, ang in base_shield_locs:
        dr = 0.028 * s
        piv.location = Vector((loc0.x + dr * math.cos(ang), loc0.y + dr * math.sin(ang), loc0.z + 0.012 * math.sin(2.0 * math.pi * t + ang)))
        kf_loc(piv, f)
        out.append(piv)
    return out

def walk_pose(t, f):
    s = 0.5 - 0.5 * math.cos(2.0 * math.pi * t)
    Root.location.z = root_z0 + 0.145 + 0.025 * s
    Chassis.rotation_euler = Euler((0.0, math.radians(5.5 + 1.2 * math.sin(2.0 * math.pi * t)), 0.0), 'XYZ')
    kf_loc(Root, f); kf_rot(Chassis, f)
    out = [Root, Chassis]
    for piv, loc0, rot0, ang in base_shield_locs:
        dr = 0.018 * math.sin(2.0 * math.pi * t)
        piv.location = Vector((loc0.x + dr * math.cos(ang), loc0.y + dr * math.sin(ang), loc0.z))
        piv.rotation_euler = Euler((rot0.x, rot0.y + math.radians(3.5), rot0.z), 'XYZ')
        kf_loc(piv, f); kf_rot(piv, f)
        out.append(piv)
    return out

def attack_pose(t, f):
    surge = math.sin(math.pi * t) ** 1.4
    Root.location.z = root_z0 + 0.075 * surge
    DomeGroup.scale = (1.0 + 0.08 * surge, 1.0 + 0.08 * surge, 1.0 + 0.12 * surge)
    kf_loc(Root, f); kf_scale(DomeGroup, f)
    out = [Root, DomeGroup]
    for piv, loc0, rot0, ang in base_shield_locs:
        dr = 0.16 * surge
        piv.location = Vector((loc0.x + dr * math.cos(ang), loc0.y + dr * math.sin(ang), loc0.z + 0.04 * surge))
        piv.rotation_euler = Euler((rot0.x, rot0.y - math.radians(12.0 * surge), rot0.z), 'XYZ')
        kf_loc(piv, f); kf_rot(piv, f)
        out.append(piv)
    return out

make_clip("Idle", 49, idle_pose)
make_clip("Walk", 33, walk_pose)
make_clip("Attack", 25, attack_pose)

Root.location.z = root_z0
Chassis.rotation_euler = Euler((0.0, 0.0, 0.0), 'XYZ')
DomeGroup.scale = (1.0, 1.0, 1.0)
for piv, loc0, rot0, ang in base_shield_locs:
    piv.location = loc0.copy()
    piv.rotation_euler = rot0.copy()
bpy.context.view_layer.update()

# ---------------------------------------------------------------------------
# 8. EXPORT GLB
# ---------------------------------------------------------------------------
scene.frame_set(1)
bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format='GLB',
    export_yup=True,
    export_apply=False,
    export_animations=True,
    export_animation_mode='NLA_TRACKS',
    export_materials='EXPORT',
    export_image_format='AUTO',
    export_texcoords=True,
    export_normals=True,
)
print(f"EXPORTED: {OUT_GLB} ({os.path.getsize(OUT_GLB):,} bytes)")
