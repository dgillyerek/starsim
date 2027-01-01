#!/usr/bin/env python3
"""High-precision procedural builder for axiom_supply_capacitor (final_gen3)."""
import os, sys, math, argparse
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--texdir", default="/workspace/starsim-99/supply_turnaround/axiom_tex_v7")
args = ap.parse_args(argv)
os.makedirs(args.texdir, exist_ok=True)

def make_deck_textures(texdir):
    S = 2048; cx = cy = S // 2
    def w2p(x, y): return (int(round(cx + x * (S * 0.5))), int(round(cy - y * (S * 0.5))))
    def r2p(r): return int(round(r * (S * 0.5)))

    alb = Image.new("RGB", (S, S), (24, 27, 32))
    em = Image.new("RGB", (S, S), (0, 0, 0))
    mr = Image.new("RGB", (S, S), (0, 152, 120))
    da = ImageDraw.Draw(alb); de = ImageDraw.Draw(em); dm = ImageDraw.Draw(mr)

    GOLD = (132, 108, 62); GOLD_DARK = (88, 72, 42); GOLD_MR = (0, 105, 210)
    DARK_PANEL = (21, 24, 29); MID_PANEL = (29, 33, 39); DARK_SEAM = (12, 14, 17)
    CYAN_ALB = (110, 224, 248); CYAN_EM = (72, 216, 248); CYAN_MR = (0, 48, 24)

    def hex_pts(rad):
        return [w2p(rad * math.cos(math.radians(a)), rad * math.sin(math.radians(a))) for a in range(0, 360, 60)]

    da.polygon(hex_pts(0.96), fill=MID_PANEL)
    da.polygon(hex_pts(0.885), fill=DARK_SEAM)
    da.polygon(hex_pts(0.875), fill=GOLD); dm.polygon(hex_pts(0.875), fill=GOLD_MR)
    da.polygon(hex_pts(0.852), fill=DARK_PANEL); dm.polygon(hex_pts(0.852), fill=(0, 152, 120))
    da.polygon(hex_pts(0.750), outline=DARK_SEAM, width=6)

    for a in range(0, 360, 60):
        rad = math.radians(a)
        da.line([w2p(0.36 * math.cos(rad), 0.36 * math.sin(rad)),
                 w2p(0.845 * math.cos(rad), 0.845 * math.sin(rad))], fill=DARK_SEAM, width=7)

    r_arc = r2p(0.585)
    bbox_arc = [cx - r_arc, cy - r_arc, cx + r_arc, cy + r_arc]
    for center_deg in [0, 120, 240]:
        a0 = -center_deg - 42; a1 = -center_deg + 42
        da.arc(bbox_arc, a0 - 3, a1 + 3, fill=(13, 22, 28), width=44)
        da.arc(bbox_arc, a0, a1, fill=CYAN_ALB, width=24)
        de.arc(bbox_arc, a0, a1, fill=CYAN_EM, width=26)
        dm.arc(bbox_arc, a0, a1, fill=CYAN_MR, width=24)

    for deg in [0, 120, 240]:
        rad = math.radians(deg); nx, ny = -math.sin(rad), math.cos(rad); ux, uy = math.cos(rad), math.sin(rad)
        da.line([w2p(0.85 * ux, 0.85 * uy), w2p(0.36 * ux, 0.36 * uy)], fill=DARK_SEAM, width=36)
        for side in (-1, 1):
            off = 0.025 * side
            da.line([w2p(0.855 * ux + off * nx, 0.855 * uy + off * ny), w2p(0.365 * ux + off * nx, 0.365 * uy + off * ny)], fill=GOLD, width=9)
            dm.line([w2p(0.855 * ux + off * nx, 0.855 * uy + off * ny), w2p(0.365 * ux + off * nx, 0.365 * uy + off * ny)], fill=GOLD_MR, width=9)
            p1 = w2p(0.78 * ux + 0.08 * side * nx, 0.78 * uy + 0.08 * side * ny)
            p2 = w2p(0.70 * ux + 0.14 * side * nx, 0.70 * uy + 0.14 * side * ny)
            p3 = w2p(0.70 * ux + 0.25 * side * nx, 0.70 * uy + 0.25 * side * ny)
            da.line([p1, p2, p3], fill=GOLD_DARK, width=6); dm.line([p1, p2, p3], fill=GOLD_MR, width=6)

    for deg in [60, 180, 300]:
        rad = math.radians(deg); ux, uy = math.cos(rad), math.sin(rad); nx, ny = -math.sin(rad), math.cos(rad)
        for side in (-1, 1):
            off = 0.048 * side
            da.line([w2p(0.83 * ux + off * nx, 0.83 * uy + off * ny), w2p(0.36 * ux + off * nx, 0.36 * uy + off * ny)], fill=GOLD, width=9)
            dm.line([w2p(0.83 * ux + off * nx, 0.83 * uy + off * ny), w2p(0.36 * ux + off * nx, 0.36 * uy + off * ny)], fill=GOLD_MR, width=9)

    for r_val, col, w_px, is_gold in [
        (0.368, DARK_SEAM, 22, False), (0.360, GOLD, 10, True), (0.328, DARK_PANEL, 24, False),
        (0.298, GOLD, 9, True), (0.268, DARK_PANEL, 24, False), (0.238, GOLD, 9, True), (0.195, (14, 26, 34), 34, False),
    ]:
        rr = r2p(r_val); bb = [cx - rr, cy - rr, cx + rr, cy + rr]
        da.ellipse(bb, outline=col, width=w_px)
        if is_gold: dm.ellipse(bb, outline=GOLD_MR, width=w_px)

    rr_well = r2p(0.185)
    da.ellipse([cx - rr_well, cy - rr_well, cx + rr_well, cy + rr_well], fill=(13, 22, 28))
    rr_c = r2p(0.162)
    da.ellipse([cx - rr_c, cy - rr_c, cx + rr_c, cy + rr_c], outline=CYAN_ALB, width=12)
    de.ellipse([cx - rr_c, cy - rr_c, cx + rr_c, cy + rr_c], outline=CYAN_EM, width=14)

    rng = np.random.default_rng(42)
    alb = Image.fromarray(np.clip(np.array(alb, dtype=np.int16) + rng.integers(-3, 4, size=(S, S, 1)), 0, 255).astype(np.uint8))
    em_blur = em.filter(ImageFilter.GaussianBlur(radius=10))
    em = Image.fromarray(np.clip(np.array(em, float) + 0.40 * np.array(em_blur, float), 0, 255).astype(np.uint8))

    p_alb = os.path.join(texdir, "deck_albedo.png")
    p_em  = os.path.join(texdir, "deck_emissive.png")
    p_mr  = os.path.join(texdir, "deck_mr.png")
    alb.save(p_alb); em.save(p_em); mr.save(p_mr)
    return p_alb, p_em, p_mr

def make_crystal_textures(texdir):
    S = 1024
    y, x = np.mgrid[0:S, 0:S].astype(np.float32) / S
    face_u = (x * 6.0) % 1.0
    edge_u = np.minimum(face_u, 1.0 - face_u)
    edge_hi = np.exp(-edge_u * 28.0)
    edge_v = np.exp(-np.abs(y - 0.28) * 32.0) + np.exp(-np.abs(y - 0.72) * 32.0)
    core = np.exp(-((y - 0.50) / 0.28) ** 2)
    frac = 0.5 + 0.5 * np.sin((x * 18.0 + y * 9.0) * math.pi) * np.cos((x * 12.0 - y * 15.0) * math.pi)
    frac = np.clip((frac - 0.65) * 3.0, 0.0, 1.0) * core
    hi = np.clip(0.55 * edge_hi + 0.45 * edge_v + 0.30 * frac, 0.0, 1.0)

    alb = np.stack([np.clip(0.14 + 0.18 * core + 0.48 * hi, 0, 1),
                    np.clip(0.52 + 0.24 * core + 0.26 * hi, 0, 1),
                    np.clip(0.74 + 0.16 * core + 0.16 * hi, 0, 1)], axis=-1)
    em = np.stack([np.clip(0.08 + 0.16 * core + 0.46 * hi, 0, 1),
                   np.clip(0.42 + 0.24 * core + 0.34 * hi, 0, 1),
                   np.clip(0.66 + 0.18 * core + 0.22 * hi, 0, 1)], axis=-1)
    p_alb = os.path.join(texdir, "crys_albedo.png")
    p_em  = os.path.join(texdir, "crys_emissive.png")
    Image.fromarray((alb * 255).astype(np.uint8)).save(p_alb)
    Image.fromarray((em * 255).astype(np.uint8)).save(p_em)
    return p_alb, p_em

p_alb, p_em, p_mr = make_deck_textures(args.texdir)
p_calb, p_cem = make_crystal_textures(args.texdir)

import bpy, bmesh
from mathutils import Vector, Matrix, Euler

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

def make_mat(name, base_color, metallic=0.6, roughness=0.45, emissive=(0,0,0), emissive_strength=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emissive_strength > 0:
        bsdf.inputs["Emission Color"].default_value = (*emissive, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emissive_strength
    return m

mat_metal      = make_mat("AxiomGunmetal", (0.030, 0.034, 0.041), metallic=0.55, roughness=0.48)
mat_metal_dark = make_mat("AxiomGunmetalDark", (0.017, 0.020, 0.025), metallic=0.50, roughness=0.54)
mat_gold       = make_mat("AxiomGold", (0.28, 0.215, 0.102), metallic=0.84, roughness=0.40)
mat_cyan       = make_mat("AxiomCyanGlow", (0.26, 0.82, 0.96), metallic=0.04, roughness=0.22, emissive=(0.22, 0.80, 0.98), emissive_strength=1.18)

def add_img_node(nt, path, cs="sRGB"):
    n = nt.nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.load(path); img.colorspace_settings.name = cs; n.image = img
    return n

mat_deck = bpy.data.materials.new("AxiomDeckTop"); mat_deck.use_nodes = True
nt = mat_deck.node_tree; bsdf = nt.nodes.get("Principled BSDF")
t_alb = add_img_node(nt, p_alb, "sRGB"); t_em = add_img_node(nt, p_em, "sRGB"); t_mr = add_img_node(nt, p_mr, "Non-Color")
sep = nt.nodes.new("ShaderNodeSeparateColor")
nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])
nt.links.new(t_mr.outputs["Color"], sep.inputs["Color"])
nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
bsdf.inputs["Emission Strength"].default_value = 1.40

mat_crystal = bpy.data.materials.new("AxiomCrystal"); mat_crystal.use_nodes = True
ntc = mat_crystal.node_tree; bsdfc = ntc.nodes.get("Principled BSDF")
tc_alb = add_img_node(ntc, p_calb, "sRGB"); tc_em = add_img_node(ntc, p_cem, "sRGB")
ntc.links.new(tc_alb.outputs["Color"], bsdfc.inputs["Base Color"])
ntc.links.new(tc_em.outputs["Color"], bsdfc.inputs["Emission Color"])
bsdfc.inputs["Metallic"].default_value = 0.06; bsdfc.inputs["Roughness"].default_value = 0.16
bsdfc.inputs["Emission Strength"].default_value = 0.90

root = bpy.data.objects.new("axiom_supply_capacitor", None)
scene.collection.objects.link(root)

def new_mesh_obj(name, mats):
    me = bpy.data.meshes.new(name); obj = bpy.data.objects.new(name, me)
    scene.collection.objects.link(obj); obj.parent = root
    for m in mats: me.materials.append(m)
    return obj, me

# ---------- BASE ----------
base_obj, base_me = new_mesh_obj("capacitor_base", [mat_metal, mat_metal_dark, mat_gold, mat_cyan, mat_deck])
bm = bmesh.new()

def add_hex_frustum(bm, r_bot, r_top, z_bot, z_top, mat_side, mat_top=None, cap_bot=False):
    v_bot = [bm.verts.new((r_bot * math.cos(math.radians(i*60)), r_bot * math.sin(math.radians(i*60)), z_bot)) for i in range(6)]
    v_top = [bm.verts.new((r_top * math.cos(math.radians(i*60)), r_top * math.sin(math.radians(i*60)), z_top)) for i in range(6)]
    for i in range(6):
        j = (i + 1) % 6
        bm.faces.new([v_bot[i], v_bot[j], v_top[j], v_top[i]]).material_index = mat_side
    if mat_top is not None: bm.faces.new(v_top).material_index = mat_top
    if cap_bot: bm.faces.new(list(reversed(v_bot))).material_index = mat_side

add_hex_frustum(bm, 1.000, 1.000, 0.000, 0.030, 1, cap_bot=True)
add_hex_frustum(bm, 1.000, 0.980, 0.030, 0.115, 0)
add_hex_frustum(bm, 0.980, 0.945, 0.115, 0.155, 0, mat_top=4)

for i in range(6):
    a0 = math.radians(i * 60); a1 = math.radians((i + 1) * 60)
    p0 = Vector((math.cos(a0), math.sin(a0), 0)); p1 = Vector((math.cos(a1), math.sin(a1), 0))
    tangent = (p1 - p0).normalized(); normal = ((p0 + p1) * 0.5).normalized()
    half_len = 0.295; r_face = 0.864; z0, z1 = 0.044, 0.060
    c_in = normal * (r_face - 0.015); c_out = normal * (r_face + 0.002)
    pts = [
        c_in - tangent*half_len + Vector((0,0,z0)), c_in + tangent*half_len + Vector((0,0,z0)),
        c_out + tangent*half_len + Vector((0,0,z0)), c_out - tangent*half_len + Vector((0,0,z0)),
        c_in - tangent*half_len + Vector((0,0,z1)), c_in + tangent*half_len + Vector((0,0,z1)),
        c_out + tangent*half_len + Vector((0,0,z1)), c_out - tangent*half_len + Vector((0,0,z1)),
    ]
    vs = [bm.verts.new(p) for p in pts]
    for quad in [(0,1,2,3),(4,7,6,5),(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)]:
        bm.faces.new([vs[k] for k in quad]).material_index = 3

N_RING = 48
for r_in, r_out, z0, z1, mi in [
    (0.354, 0.365, 0.155, 0.163, 2), (0.290, 0.299, 0.155, 0.162, 2), (0.232, 0.241, 0.155, 0.161, 2),
]:
    rings = [[bm.verts.new((r * math.cos(2*math.pi*k/N_RING), r * math.sin(2*math.pi*k/N_RING), z)) for k in range(N_RING)]
             for z in (z0, z1) for r in (r_in, r_out)]
    bi, bo, ti, to = rings
    for k in range(N_RING):
        kn = (k + 1) % N_RING
        for quad in [(ti[k], to[k], to[kn], ti[kn]), (bo[k], bo[kn], to[kn], to[k]), (bi[kn], bi[k], ti[k], ti[kn])]:
            bm.faces.new(quad).material_index = mi

uv_layer = bm.loops.layers.uv.new("UVMap")
for f in bm.faces:
    for l in f.loops:
        co = l.vert.co; l[uv_layer].uv = (0.5 + co.x * 0.5, 0.5 + co.y * 0.5)

bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.to_mesh(base_me); bm.free()

# ---------- PYLONS: Straight angular knee -> straight diagonal upper arm (matches concept silhouette!) ----------
pylon_obj, pylon_me = new_mesh_obj("capacitor_pylons", [mat_metal, mat_metal_dark, mat_gold, mat_cyan])
bm = bmesh.new()

def add_box_local(bm, mat_xform, x0, x1, y0, y1, z0, z1, mat_idx, tx=0.0, ty=0.0):
    pts = [
        Vector((x0, y0, z0)), Vector((x1, y0, z0)), Vector((x1, y1, z0)), Vector((x0, y1, z0)),
        Vector((x0+tx, y0+ty, z1)), Vector((x1-tx, y0+ty, z1)), Vector((x1-tx, y1-ty, z1)), Vector((x0+tx, y1-ty, z1)),
    ]
    vs = [bm.verts.new(mat_xform @ p) for p in pts]
    for q in [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]:
        bm.faces.new([vs[k] for k in q]).material_index = mat_idx

def add_swept_arm(bm, mat_xform, sections, mat_body=0, mat_gold=2):
    rings = []
    for (ri, ro, z, wi, wo) in sections:
        wm = (wi + wo) * 0.5 + 0.014; rm = (ri + ro) * 0.5
        pts = [Vector((ri,-wi,z)),Vector((rm,-wm,z)),Vector((ro,-wo,z)),Vector((ro,wo,z)),Vector((rm,wm,z)),Vector((ri,wi,z))]
        rings.append([bm.verts.new(mat_xform @ p) for p in pts])
    n = len(rings[0])
    for s in range(len(rings) - 1):
        r0, r1 = rings[s], rings[s + 1]
        for k in range(n):
            kn = (k + 1) % n
            f = bm.faces.new([r0[k], r0[kn], r1[kn], r1[k]])
            if k in (1, 3) and s >= 1: f.material_index = mat_gold
            elif k == 2 and s in (2, 5): f.material_index = mat_gold
            else: f.material_index = mat_body
    bm.faces.new(rings[-1]).material_index = mat_gold
    bm.faces.new(list(reversed(rings[0]))).material_index = mat_body

for deg in [60, 180, 300]:
    M = Matrix.Rotation(math.radians(deg), 4, 'Z')
    # Straight lower leg (r_outer=0.95 -> 0.87 at z=0.68), sharp knee, STRAIGHT diagonal upper arm (no outward bulge!)
    sections = [
        (0.62, 0.945, 0.00, 0.120, 0.088),
        (0.63, 0.915, 0.28, 0.104, 0.076),
        (0.64, 0.840, 0.72, 0.086, 0.066),
        (0.59, 0.780, 0.84, 0.082, 0.064),
        (0.42, 0.560, 1.22, 0.064, 0.050),
        (0.29, 0.410, 1.50, 0.052, 0.038),
        (0.24, 0.345, 1.58, 0.044, 0.032),
    ]
    add_swept_arm(bm, M, sections, mat_body=0, mat_gold=2)

    add_box_local(bm, M, 0.82, 0.955, -0.072, 0.072, 0.00, 0.250, 1, tx=0.014, ty=0.012)
    add_box_local(bm, M, 0.910, 0.960, -0.044, 0.044, 0.042, 0.210, 2, tx=0.005, ty=0.004)
    add_box_local(bm, M, 0.928, 0.965, -0.019, 0.019, 0.066, 0.186, 3, tx=0.002, ty=0.002)

    for side in (-1, 1):
        add_box_local(bm, M, 0.64, 0.86, side * 0.070, side * 0.150, 0.145, 0.200, 2, tx=0.012, ty=0.012)
    add_box_local(bm, M, 0.74, 0.845, -0.064, 0.064, 0.68, 0.83, 2, tx=0.008, ty=0.006)

    inner_pts = [(0.618, 0.16), (0.632, 0.72), (0.415, 1.22), (0.255, 1.52)]
    for k in range(len(inner_pts) - 1):
        r0, z0 = inner_pts[k]; r1, z1 = inner_pts[k + 1]
        v0 = Vector((r0, 0, z0)); v1 = Vector((r1, 0, z1))
        d = (v1 - v0).normalized(); n_in = Vector((-d.z, 0, d.x)).normalized()
        w_c = 0.011; t_c = 0.009
        pts = [
            v0 + Vector((0,-w_c,0)) - n_in*0.004, v0 + Vector((0,w_c,0)) - n_in*0.004,
            v0 + Vector((0,w_c,0)) + n_in*t_c,    v0 + Vector((0,-w_c,0)) + n_in*t_c,
            v1 + Vector((0,-w_c,0)) - n_in*0.004, v1 + Vector((0,w_c,0)) - n_in*0.004,
            v1 + Vector((0,w_c,0)) + n_in*t_c,    v1 + Vector((0,-w_c,0)) + n_in*t_c,
        ]
        vs = [bm.verts.new(M @ p) for p in pts]
        for q in [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]:
            bm.faces.new([vs[idx] for idx in q]).material_index = 3

bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.to_mesh(pylon_me); bm.free()

# ---------- CRYSTAL ----------
crys_obj, crys_me = new_mesh_obj("capacitor_crystal", [mat_crystal])
bm = bmesh.new()
z_bot, z_lo, z_hi, z_top = 0.30, 0.58, 1.06, 1.34
r_crys = 0.165
v_bot = bm.verts.new((0, 0, z_bot)); v_top = bm.verts.new((0, 0, z_top))
ring_lo = [bm.verts.new((r_crys * math.cos(math.radians(i*60)), r_crys * math.sin(math.radians(i*60)), z_lo)) for i in range(6)]
ring_hi = [bm.verts.new((r_crys * math.cos(math.radians(i*60)), r_crys * math.sin(math.radians(i*60)), z_hi)) for i in range(6)]
for i in range(6):
    j = (i + 1) % 6
    bm.faces.new([v_bot, ring_lo[j], ring_lo[i]]).material_index = 0
    bm.faces.new([ring_lo[i], ring_lo[j], ring_hi[j], ring_hi[i]]).material_index = 0
    bm.faces.new([ring_hi[i], ring_hi[j], v_top]).material_index = 0
uv_c = bm.loops.layers.uv.new("UVMap")
for f in bm.faces:
    for l in f.loops:
        co = l.vert.co; l[uv_c].uv = ((math.atan2(co.y, co.x) / (2 * math.pi)) % 1.0, (co.z - z_bot) / (z_top - z_bot))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.to_mesh(crys_me); bm.free()

# ---------- FLOATING TILTED GOLD RING (tilted +18 deg so Front slopes UP left-to-right!) ----------
ring_obj, ring_me = new_mesh_obj("capacitor_glow", [mat_gold, mat_cyan])
bm = bmesh.new()
N_SEG = 64; R_MAJ = 0.355
prof = [(-0.045,-0.032),(0.035,-0.036),(0.046,-0.010),(0.046,0.010),(0.035,0.036),(-0.045,0.032)]
M_tilt = Matrix.Translation((0, 0, 0.790)) @ Euler((math.radians(20.0), math.radians(-2.0), 0.0), 'XYZ').to_matrix().to_4x4()
rings = [[bm.verts.new(M_tilt @ Vector(((R_MAJ + dr) * math.cos(2*math.pi*s/N_SEG), (R_MAJ + dr) * math.sin(2*math.pi*s/N_SEG), dz))) for (dr, dz) in prof] for s in range(N_SEG)]
for s in range(N_SEG):
    sn = (s + 1) % N_SEG
    for k in range(len(prof)):
        kn = (k + 1) % len(prof)
        bm.faces.new([rings[s][k], rings[sn][k], rings[sn][kn], rings[s][kn]]).material_index = 1 if k == 2 else 0
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.to_mesh(ring_me); bm.free()

for obj, bw in [(base_obj, 0.006), (pylon_obj, 0.006), (ring_obj, 0.004)]:
    mod = obj.modifiers.new("Bevel", 'BEVEL')
    mod.width = bw; mod.segments = 2; mod.angle_limit = math.radians(32); mod.limit_method = 'ANGLE'
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)

bpy.context.view_layer.update()
xs, ys, zs = [], [], []
for obj in [base_obj, pylon_obj, crys_obj, ring_obj]:
    for v in obj.data.vertices:
        p = obj.matrix_world @ v.co; xs.append(p.x); ys.append(p.y); zs.append(p.z)
scale = 2.0 / max(max(xs)-min(xs), max(ys)-min(ys), max(zs)-min(zs))
cx_m = (min(xs)+max(xs))*0.5; cy_m = (min(ys)+max(ys))*0.5; z_min = min(zs)
for obj in [base_obj, pylon_obj, crys_obj, ring_obj]:
    for v in obj.data.vertices:
        v.co.x = (v.co.x - cx_m) * scale; v.co.y = (v.co.y - cy_m) * scale; v.co.z = (v.co.z - z_min) * scale
    obj.data.update()

bpy.ops.export_scene.gltf(filepath=args.out, export_format='GLB', export_materials='EXPORT', export_normals=True, export_texcoords=True, export_apply=True)
print("EXPORTED", args.out, os.path.getsize(args.out))
