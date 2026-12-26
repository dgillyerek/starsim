import bpy
import bmesh
import math
import os
import sys
import numpy as np
from mathutils import Vector, Matrix, Euler
from PIL import Image, ImageDraw, ImageFilter

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
FAST_MODE = "--fast" in argv
NO_BAKE = "--nobake" in argv
OUT_GLB = "/workspace/starsim-all-assets/vanguard_argus/work/vanguard_argus_v4.glb"
TEX_DIR = "/workspace/starsim-all-assets/vanguard_argus/work/textures_v4"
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
# Procedural High-Detail PBR Textures (optimized PNGs so GLB stays <= 6.5 MB!)
# ---------------------------------------------------------------------------
def make_noise(h, w, seed=42, scales=(4, 16, 64, 192)):
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    weight = 1.0
    wsum = 0.0
    for s in scales:
        gh = max(2, h // s)
        gw = max(2, w // s)
        grid = rng.random((gh, gw), dtype=np.float32)
        im = Image.fromarray((grid * 255).astype(np.uint8), mode='L').resize((w, h), Image.BICUBIC)
        acc += (np.array(im, dtype=np.float32) / 255.0) * weight
        wsum += weight
        weight *= 0.55
    return acc / wsum

def save_opt(im, path):
    im.save(path, format="PNG", optimize=True, compress_level=9)

def generate_textures():
    S = 1024  # crisp 1K tiled PBR maps + 2K Cycles AO atlas keeps GLB ~4-5 MB and razor sharp!
    paths = {}

    # 1. Weathered Vanguard Warm Off-White Armor (rich industrial grime, panel seams, rivets, chips)
    n1 = make_noise(S, S, seed=101, scales=(8, 24, 64, 192))
    n2 = make_noise(S, S, seed=202, scales=(4, 12, 32, 96))
    n3 = make_noise(S, S, seed=309, scales=(2, 6, 18))
    grime = np.clip((n2 - 0.53) * 2.2, 0.0, 1.0) * 0.24 + np.clip((n3 - 0.65) * 2.5, 0.0, 1.0) * 0.16
    base_r = np.clip(0.74 + (n1 - 0.5) * 0.14 - grime, 0.24, 0.85)
    base_g = np.clip(0.74 + (n1 - 0.5) * 0.14 - grime * 1.02, 0.24, 0.85)
    base_b = np.clip(0.71 + (n1 - 0.5) * 0.13 - grime * 1.08, 0.22, 0.82)

    alb = np.stack([base_r, base_g, base_b], axis=-1)
    img_alb = Image.fromarray((alb * 255).astype(np.uint8), mode='RGB')
    draw = ImageDraw.Draw(img_alb)
    step = S // 8
    lw = 2
    for k in range(1, 8):
        p = k * step
        draw.line([(0, p), (S, p)], fill=(66, 68, 65), width=lw)
        draw.line([(p, 0), (p, S)], fill=(66, 68, 65), width=lw)
        draw.line([(0, p + lw), (S, p + lw)], fill=(210, 210, 204), width=1)
        draw.line([(p + lw, 0), (p + lw, S)], fill=(210, 210, 204), width=1)
        for rpos in range(step // 4, S, step // 2):
            rad = 2
            draw.ellipse([p + 9 - rad, rpos - rad, p + 9 + rad, rpos + rad], fill=(58, 60, 58))
            draw.ellipse([rpos - rad, p + 9 - rad, rpos + rad, p + 9 + rad], fill=(58, 60, 58))
    rng = np.random.default_rng(77)
    for _ in range(520):
        x0 = int(rng.integers(0, S)); y0 = int(rng.integers(0, S))
        dx = int(rng.integers(-34, 35)); dy = int(rng.integers(-34, 35))
        cval = int(rng.integers(58, 110))
        draw.line([(x0, y0), (x0 + dx, y0 + dy)], fill=(cval, cval, cval - 2), width=1)
    for _ in range(280):
        x0 = int(rng.integers(0, S)); y0 = int(rng.integers(0, S))
        rr = int(rng.integers(1, 3))
        cval = int(rng.integers(50, 88))
        draw.ellipse([x0 - rr, y0 - rr, x0 + rr, y0 + rr], fill=(cval, cval + 1, cval + 3))

    p_armor_alb = os.path.join(TEX_DIR, "armor_white_alb.png")
    save_opt(img_alb, p_armor_alb)
    paths["armor_white_alb"] = p_armor_alb

    rough = np.clip(0.49 + (n2 - 0.5) * 0.26 + grime * 0.40, 0.24, 0.85)
    p_armor_rough = os.path.join(TEX_DIR, "armor_white_rough.png")
    save_opt(Image.fromarray((rough * 255).astype(np.uint8), mode='L'), p_armor_rough)
    paths["armor_white_rough"] = p_armor_rough

    # 2. Vanguard Steel-Blue Accent Armor
    BS = 512
    bn1 = make_noise(BS, BS, seed=105, scales=(4, 16, 48))
    bn2 = make_noise(BS, BS, seed=205, scales=(4, 12, 32))
    bgr = np.clip((bn2 - 0.54) * 2.0, 0.0, 1.0) * 0.18
    b_r = np.clip(0.24 + (bn1 - 0.5) * 0.09 - bgr, 0.09, 0.40)
    b_g = np.clip(0.35 + (bn1 - 0.5) * 0.10 - bgr, 0.14, 0.50)
    b_b = np.clip(0.48 + (bn1 - 0.5) * 0.11 - bgr, 0.20, 0.62)
    p_blue_alb = os.path.join(TEX_DIR, "armor_blue_alb.png")
    save_opt(Image.fromarray((np.stack([b_r, b_g, b_b], axis=-1) * 255).astype(np.uint8), mode='RGB'), p_blue_alb)
    paths["armor_blue_alb"] = p_blue_alb

    # 3. Crisp Fine Weathered Yellow & Black Diagonal Hazard Stripes
    HS = 512
    yy, xx = np.mgrid[0:HS, 0:HS]
    stripe = (((xx + yy) // 26) % 2 == 0)
    hn = make_noise(HS, HS, seed=303, scales=(4, 16, 48))
    hgrime = np.clip((hn - 0.54) * 2.0, 0, 1) * 0.22
    hr = np.where(stripe, 0.75, 0.10) + (hn - 0.5) * 0.10 - hgrime
    hg = np.where(stripe, 0.55, 0.10) + (hn - 0.5) * 0.09 - hgrime
    hb = np.where(stripe, 0.15, 0.11) + (hn - 0.5) * 0.05 - hgrime * 0.5
    haz = np.clip(np.stack([hr, hg, hb], axis=-1), 0.04, 0.86)
    p_haz_alb = os.path.join(TEX_DIR, "armor_hazard_alb.png")
    save_opt(Image.fromarray((haz * 255).astype(np.uint8), mode='RGB'), p_haz_alb)
    paths["armor_hazard_alb"] = p_haz_alb

    # 4. Gunmetal / Forged Steel
    GS = 512
    gn = make_noise(GS, GS, seed=404, scales=(4, 16, 48))
    gm_r = np.clip(0.24 + (gn - 0.5) * 0.11, 0.11, 0.42)
    gm_g = np.clip(0.255 + (gn - 0.5) * 0.11, 0.12, 0.44)
    gm_b = np.clip(0.275 + (gn - 0.5) * 0.11, 0.13, 0.46)
    p_gun_alb = os.path.join(TEX_DIR, "gunmetal_alb.png")
    save_opt(Image.fromarray((np.stack([gm_r, gm_g, gm_b], axis=-1) * 255).astype(np.uint8), mode='RGB'), p_gun_alb)
    paths["gunmetal_alb"] = p_gun_alb

    gm_rough = np.clip(0.36 + (gn - 0.5) * 0.20, 0.18, 0.62)
    p_gun_rough = os.path.join(TEX_DIR, "gunmetal_rough.png")
    save_opt(Image.fromarray((gm_rough * 255).astype(np.uint8), mode='L'), p_gun_rough)
    paths["gunmetal_rough"] = p_gun_rough

    # 5. Weathered Copper / Bronze
    cn = make_noise(512, 512, seed=505, scales=(4, 16, 48))
    cp_r = np.clip(0.68 + (cn - 0.5) * 0.16, 0.36, 0.85)
    cp_g = np.clip(0.42 + (cn - 0.5) * 0.12, 0.22, 0.58)
    cp_b = np.clip(0.25 + (cn - 0.5) * 0.08, 0.12, 0.38)
    p_cop_alb = os.path.join(TEX_DIR, "copper_alb.png")
    save_opt(Image.fromarray((np.stack([cp_r, cp_g, cp_b], axis=-1) * 255).astype(np.uint8), mode='RGB'), p_cop_alb)
    paths["copper_alb"] = p_cop_alb

    # 6. HIGH-CONTRAST Copper Diamond Wire Mesh
    MS = 512
    my, mx = np.mgrid[0:MS, 0:MS]
    freq_x = 18.0
    freq_y = 6.0
    u1 = ((mx / (MS / freq_x)) + (my / (MS / freq_y))) % 1.0
    u2 = ((mx / (MS / freq_x)) - (my / (MS / freq_y))) % 1.0
    d1 = np.abs(u1 - 0.5)
    d2 = np.abs(u2 - 0.5)
    wire = (d1 > 0.34) | (d2 > 0.34)
    wire_core = (d1 > 0.41) | (d2 > 0.41)
    v_glow = np.clip(1.0 - np.abs((my / MS) - 0.48) * 1.65, 0.15, 1.0)
    mr = np.where(wire_core, 0.92, np.where(wire, 0.68, 0.03))
    mg = np.where(wire_core, 0.62, np.where(wire, 0.42, 0.14 * v_glow))
    mb = np.where(wire_core, 0.38, np.where(wire, 0.26, 0.24 * v_glow))
    p_mesh_alb = os.path.join(TEX_DIR, "copper_mesh_alb.png")
    save_opt(Image.fromarray((np.stack([mr, mg, mb], axis=-1) * 255).astype(np.uint8), mode='RGB'), p_mesh_alb)
    paths["copper_mesh_alb"] = p_mesh_alb

    em_r = np.where(wire, 0.0, 0.03 * v_glow)
    em_g = np.where(wire, 0.0, 0.34 * v_glow)
    em_b = np.where(wire, 0.0, 0.52 * v_glow)
    p_mesh_em = os.path.join(TEX_DIR, "copper_mesh_em.png")
    save_opt(Image.fromarray((np.stack([em_r, em_g, em_b], axis=-1) * 255).astype(np.uint8), mode='RGB'), p_mesh_em)
    paths["copper_mesh_em"] = p_mesh_em

    m_rough = np.where(wire, 0.28, 0.88)
    p_mesh_rough = os.path.join(TEX_DIR, "copper_mesh_rough.png")
    save_opt(Image.fromarray((m_rough * 255).astype(np.uint8), mode='L'), p_mesh_rough)
    paths["copper_mesh_rough"] = p_mesh_rough

    return paths

TEX = generate_textures()

# ---------------------------------------------------------------------------
# Material Builders
# ---------------------------------------------------------------------------
def load_img(path, non_color=False):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = 'Non-Color' if non_color else 'sRGB'
    return img

def make_pbr_mat(name, alb_path=None, color=(0.68, 0.68, 0.65, 1.0),
                 rough_path=None, roughness=0.48, metallic=0.14,
                 em_path=None, em_color=None, em_strength=0.0,
                 uv_scale=1.0, receive_ao=True):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness

    uv_node = nt.nodes.new("ShaderNodeUVMap")
    uv_node.uv_map = "UVMap"
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (uv_scale, uv_scale, uv_scale)
    nt.links.new(uv_node.outputs["UV"], mp.inputs["Vector"])

    if alb_path:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.name = "BaseColorTex"
        tex.image = load_img(alb_path, False)
        nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = color

    if rough_path:
        rtex = nt.nodes.new("ShaderNodeTexImage")
        rtex.image = load_img(rough_path, True)
        nt.links.new(mp.outputs["Vector"], rtex.inputs["Vector"])
        nt.links.new(rtex.outputs["Color"], bsdf.inputs["Roughness"])

    if em_path and em_strength > 0:
        etex = nt.nodes.new("ShaderNodeTexImage")
        etex.image = load_img(em_path, False)
        nt.links.new(mp.outputs["Vector"], etex.inputs["Vector"])
        nt.links.new(etex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = em_strength
    elif em_color and em_strength > 0:
        bsdf.inputs["Emission Color"].default_value = em_color
        bsdf.inputs["Emission Strength"].default_value = em_strength

    mat["receive_ao"] = receive_ao
    return mat

MAT_WHITE = make_pbr_mat("Mat_Armor_White", alb_path=TEX["armor_white_alb"], rough_path=TEX["armor_white_rough"], metallic=0.14, uv_scale=1.5)
MAT_GREY  = make_pbr_mat("Mat_Armor_Grey",  color=(0.35, 0.36, 0.38, 1.0), rough_path=TEX["armor_white_rough"], metallic=0.38, uv_scale=1.4)
MAT_BLUE  = make_pbr_mat("Mat_Armor_Blue",  alb_path=TEX["armor_blue_alb"],  rough_path=TEX["armor_white_rough"], metallic=0.18, uv_scale=1.4)
MAT_HAZ   = make_pbr_mat("Mat_Armor_Hazard", alb_path=TEX["armor_hazard_alb"], roughness=0.50, metallic=0.12, uv_scale=1.0)
MAT_GUN   = make_pbr_mat("Mat_Gunmetal",    alb_path=TEX["gunmetal_alb"],    rough_path=TEX["gunmetal_rough"], metallic=0.72, uv_scale=2.0)
MAT_STEEL = make_pbr_mat("Mat_Steel_Chrome", color=(0.56, 0.59, 0.64, 1.0), roughness=0.25, metallic=0.90)
MAT_DARK  = make_pbr_mat("Mat_Dark_Frame",  color=(0.11, 0.12, 0.135, 1.0), roughness=0.48, metallic=0.65)
MAT_COP   = make_pbr_mat("Mat_Copper",      alb_path=TEX["copper_alb"],      roughness=0.34, metallic=0.82, uv_scale=1.8)
MAT_MESH  = make_pbr_mat("Mat_Copper_Mesh", alb_path=TEX["copper_mesh_alb"], rough_path=TEX["copper_mesh_rough"], metallic=0.75, em_path=TEX["copper_mesh_em"], em_strength=1.15, uv_scale=1.0, receive_ao=False)
MAT_BRASS = make_pbr_mat("Mat_Brass_Ammo",  color=(0.72, 0.55, 0.24, 1.0), roughness=0.30, metallic=0.88)
MAT_DECAL_W = make_pbr_mat("Mat_Decal_White", color=(0.82, 0.83, 0.80, 1.0), roughness=0.52, metallic=0.05)

# Saturated, non-clipping emissives so ACES Filmic preserves rich orange-amber and electric cyan!
MAT_EM_VISOR = make_pbr_mat("Mat_Emissive_Visor", color=(1.0, 0.34, 0.01, 1.0), roughness=0.15, metallic=0.0, em_color=(1.0, 0.32, 0.01, 1.0), em_strength=3.0, receive_ao=False)
MAT_EM_LIGHT = make_pbr_mat("Mat_Emissive_Headlight", color=(1.0, 0.54, 0.08, 1.0), roughness=0.15, metallic=0.0, em_color=(1.0, 0.52, 0.08, 1.0), em_strength=3.4, receive_ao=False)
MAT_EM_CYAN  = make_pbr_mat("Mat_Emissive_Cyan", color=(0.10, 0.84, 1.0, 1.0), roughness=0.1, metallic=0.0, em_color=(0.08, 0.82, 1.0, 1.0), em_strength=3.2, receive_ao=False)
MAT_EM_CYAN_DISH = make_pbr_mat("Mat_Sensor_Dish", color=(0.02, 0.06, 0.09, 1.0), roughness=0.85, metallic=0.12, em_color=(0.02, 0.14, 0.22, 1.0), em_strength=0.35, receive_ao=False)

# ---------------------------------------------------------------------------
# Modeling Helpers
# ---------------------------------------------------------------------------
def make_empty(name, loc=(0, 0, 0), rot=(0, 0, 0), parent=None):
    obj = bpy.data.objects.new(name, None)
    scene.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = rot
    if parent:
        obj.parent = parent
    return obj

def finalize_mesh(name, bm, mat, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), bevel_w=0.0, bevel_seg=2, smooth=False):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel_w > 0:
        edges = [e for e in bm.edges if e.is_manifold]
        if edges:
            bmesh.ops.bevel(bm, geom=edges, offset=bevel_w, segments=bevel_seg, affect='EDGES', clamp_overlap=True)
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x, co.y
            elif ax >= ay and ax >= az:
                u, v = co.y, co.z
            else:
                u, v = co.x, co.z
            loop[uv_layer].uv = (u * 1.4 + 0.5, v * 1.4 + 0.5)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        for p in mesh.polygons:
            p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    obj.location = loc
    obj.rotation_euler = rot
    if parent:
        obj.parent = parent
    return obj

def add_box(name, size, loc=(0, 0, 0), rot=(0, 0, 0), mat=MAT_WHITE, parent=None, bevel_w=0.008, bevel_seg=2, taper_top=(1.0, 1.0), taper_front=1.0, taper_bot=(1.0, 1.0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    sx, sy, sz = size
    for v in bm.verts:
        x, y, z = v.co.x * sx, v.co.y * sy, v.co.z * sz
        if v.co.z > 0:
            x *= taper_top[0]
            y *= taper_top[1]
        else:
            x *= taper_bot[0]
            y *= taper_bot[1]
        if v.co.x > 0:
            y *= taper_front
        v.co = Vector((x, y, z))
    return finalize_mesh(name, bm, mat, parent=parent, loc=loc, rot=rot, bevel_w=bevel_w, bevel_seg=bevel_seg)

def add_cyl(name, r1, r2, depth, segs=24, loc=(0, 0, 0), rot=(0, 0, 0), mat=MAT_GUN, parent=None, bevel_w=0.004, smooth=True):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth)
    return finalize_mesh(name, bm, mat, parent=parent, loc=loc, rot=rot, bevel_w=bevel_w, bevel_seg=2, smooth=smooth)

def add_torus(name, major_r, minor_r, maj_seg=48, min_seg=14, loc=(0, 0, 0), rot=(0, 0, 0), mat=MAT_COP, parent=None, smooth=True):
    bm = bmesh.new()
    verts_grid = []
    for i in range(maj_seg):
        theta = 2.0 * math.pi * i / maj_seg
        ct, st = math.cos(theta), math.sin(theta)
        ring = []
        for j in range(min_seg):
            phi = 2.0 * math.pi * j / min_seg
            r = major_r + minor_r * math.cos(phi)
            z = minor_r * math.sin(phi)
            ring.append(bm.verts.new((r * ct, r * st, z)))
        verts_grid.append(ring)
    for i in range(maj_seg):
        ni = (i + 1) % maj_seg
        for j in range(min_seg):
            nj = (j + 1) % min_seg
            bm.faces.new((verts_grid[i][j], verts_grid[ni][j], verts_grid[ni][nj], verts_grid[i][nj]))
    return finalize_mesh(name, bm, mat, parent=parent, loc=loc, rot=rot, bevel_w=0.0, smooth=smooth)

def add_tube_along_points(name, pts, radius=0.015, segs=12, ribbed=True, mat=MAT_COP, parent=None):
    bm = bmesh.new()
    rings = []
    n_pts = len(pts)
    for idx, p in enumerate(pts):
        p = Vector(p)
        if idx == 0:
            tangent = (Vector(pts[1]) - p).normalized()
        elif idx == n_pts - 1:
            tangent = (p - Vector(pts[idx - 1])).normalized()
        else:
            tangent = (Vector(pts[idx + 1]) - Vector(pts[idx - 1])).normalized()
        up = Vector((0, 0, 1)) if abs(tangent.z) < 0.9 else Vector((1, 0, 0))
        side = tangent.cross(up).normalized()
        binorm = side.cross(tangent).normalized()
        rad = radius * (1.16 if (ribbed and idx % 2 == 1) else 0.92) if ribbed else radius
        ring = []
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            offset = (side * math.cos(ang) + binorm * math.sin(ang)) * rad
            ring.append(bm.verts.new(p + offset))
        rings.append(ring)
    for i in range(n_pts - 1):
        for s in range(segs):
            ns = (s + 1) % segs
            bm.faces.new((rings[i][s], rings[i + 1][s], rings[i + 1][ns], rings[i][ns]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    return finalize_mesh(name, bm, mat, parent=parent, bevel_w=0.0, smooth=True)

def sample_bezier(p0, p1, p2, p3, steps=22):
    p0, p1, p2, p3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
    out = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        pt = (mt**3)*p0 + 3*(mt**2)*t*p1 + 3*mt*(t**2)*p2 + (t**3)*p3
        out.append(pt)
    return out

# ===========================================================================
# BUILD VANGUARD ARGUS MECH v4 (Z_min = 0.0, +X = Forward, +Y = Left, +Z = Up)
# Sculpted torso cowl, stockier muscular legs, crisp dark feet, vivid cyan & amber!
# ===========================================================================
Pelvis = make_empty("Pelvis", loc=(0.0, 0.0, 0.64))

# ---------------------------------------------------------------------------
# 1. PELVIS & WAIST
# ---------------------------------------------------------------------------
add_box("Pelvis_Core", (0.24, 0.24, 0.15), loc=(-0.02, 0.0, 0.01), mat=MAT_DARK, parent=Pelvis, bevel_w=0.007)
add_box("Pelvis_FrontArmor", (0.17, 0.185, 0.185), loc=(0.075, 0.0, -0.02), rot=(0, 0.16, 0), mat=MAT_WHITE, parent=Pelvis, bevel_w=0.011, taper_top=(1.08, 1.15), taper_bot=(0.82, 0.66), taper_front=0.72)
add_box("Pelvis_LowerGuard", (0.115, 0.115, 0.085), loc=(0.06, 0.0, -0.112), rot=(0, 0.28, 0), mat=MAT_GREY, parent=Pelvis, bevel_w=0.006)
add_box("Pelvis_RearArmor", (0.15, 0.22, 0.15), loc=(-0.14, 0.0, 0.02), mat=MAT_WHITE, parent=Pelvis, bevel_w=0.009)
add_cyl("Waist_Turntable", 0.15, 0.16, 0.13, segs=24, loc=(-0.02, 0.0, 0.13), mat=MAT_DARK, parent=Pelvis)
for sgn in (1, -1):
    add_cyl(f"Waist_Piston_{sgn}", 0.019, 0.019, 0.14, segs=12, loc=(0.07, sgn * 0.105, 0.11), rot=(0, -0.18, 0), mat=MAT_STEEL, parent=Pelvis, bevel_w=0.002)
add_cyl("Hip_Axle", 0.070, 0.070, 0.56, segs=20, loc=(-0.01, 0.0, -0.01), rot=(math.pi / 2, 0, 0), mat=MAT_GUN, parent=Pelvis)
for side, sgn in (("L", 1), ("R", -1)):
    add_cyl(f"Hip_Drum_{side}", 0.102, 0.102, 0.105, segs=20, loc=(-0.01, sgn * 0.215, -0.01), rot=(math.pi / 2, 0, 0), mat=MAT_DARK, parent=Pelvis)

# ---------------------------------------------------------------------------
# 2. STOCKY MUSCULAR BIPEDAL MECH LEGS (rounded hip joint, sculpted shins, compact dark claws)
# ---------------------------------------------------------------------------
for side, sgn in (("L", 1), ("R", -1)):
    Thigh = make_empty(f"Thigh_{side}", loc=(-0.01, sgn * 0.315, -0.01), parent=Pelvis)
    # Visible dark gunmetal hip drum on outer thigh (exact concept detail!)
    add_cyl(f"Thigh_HipJoint_{side}", 0.088, 0.088, 0.14, segs=20, loc=(-0.01, sgn * 0.03, 0.01), rot=(math.pi / 2, 0, 0), mat=MAT_GUN, parent=Thigh)
    add_box(f"Thigh_Frame_{side}", (0.14, 0.12, 0.25), loc=(0.06, 0.0, -0.09), rot=(0, -0.46, 0), mat=MAT_DARK, parent=Thigh, bevel_w=0.006)
    # Stocky, chunky beveled white thigh armor
    add_box(f"Thigh_OuterPlate_{side}", (0.24, 0.185, 0.265), loc=(0.07, sgn * 0.025, -0.095), rot=(0, -0.42, 0), mat=MAT_WHITE, parent=Thigh, bevel_w=0.014, taper_top=(1.06, 0.90), taper_bot=(0.88, 0.92), taper_front=0.80)
    add_box(f"Thigh_FrontPlate_{side}", (0.125, 0.16, 0.22), loc=(0.15, sgn * 0.005, -0.105), rot=(0, -0.34, 0), mat=MAT_WHITE, parent=Thigh, bevel_w=0.010, taper_front=0.78)
    add_box(f"Thigh_ArmorRidge_{side}", (0.06, 0.195, 0.08), loc=(0.06, sgn * 0.025, -0.02), rot=(0, -0.42, 0), mat=MAT_GREY, parent=Thigh, bevel_w=0.006)
    add_cyl(f"Thigh_Piston_{side}", 0.019, 0.019, 0.19, segs=12, loc=(0.01, sgn * 0.115, -0.105), rot=(0, -0.44, 0), mat=MAT_STEEL, parent=Thigh, bevel_w=0.002)

    # Knee pivot at local (+0.13, sgn*0.025, -0.21) -> world (+0.12, sgn*0.32, 0.42)
    Shin = make_empty(f"Shin_{side}", loc=(0.115, sgn * 0.032, -0.21), parent=Thigh)
    add_cyl(f"Knee_Drum_{side}", 0.090, 0.090, 0.195, segs=22, loc=(0.0, 0.0, 0.0), rot=(math.pi / 2, 0, 0), mat=MAT_DARK, parent=Shin)
    add_cyl(f"Knee_Bolt_{side}", 0.050, 0.050, 0.21, segs=16, loc=(0.0, 0.0, 0.0), rot=(math.pi / 2, 0, 0), mat=MAT_GUN, parent=Shin)
    add_box(f"Knee_Cap_{side}", (0.095, 0.135, 0.115), loc=(0.075, 0.0, 0.015), rot=(0, 0.22, 0), mat=MAT_WHITE, parent=Shin, bevel_w=0.010, taper_front=0.76)

    # Sculpted flared armored shin greave
    add_box(f"Shin_Frame_{side}", (0.125, 0.125, 0.29), loc=(-0.03, 0.0, -0.145), rot=(0, 0.18, 0), mat=MAT_DARK, parent=Shin, bevel_w=0.006)
    add_box(f"Shin_Armor_{side}", (0.195, 0.185, 0.26), loc=(-0.005, sgn * 0.01, -0.155), rot=(0, 0.15, 0), mat=MAT_WHITE, parent=Shin, bevel_w=0.013, taper_top=(0.94, 0.88), taper_bot=(1.08, 1.04), taper_front=0.80)
    add_box(f"Shin_SideBox_{side}", (0.11, 0.20, 0.135), loc=(-0.03, sgn * 0.008, -0.175), rot=(0, 0.15, 0), mat=MAT_GUN, parent=Shin, bevel_w=0.005)
    add_cyl(f"Shin_Hyd1_{side}", 0.017, 0.017, 0.22, segs=12, loc=(0.055, sgn * 0.048, -0.155), rot=(0, 0.14, 0), mat=MAT_STEEL, parent=Shin, bevel_w=0.002)
    add_cyl(f"Shin_Hyd2_{side}", 0.017, 0.017, 0.22, segs=12, loc=(0.055, -sgn * 0.048, -0.155), rot=(0, 0.14, 0), mat=MAT_STEEL, parent=Shin, bevel_w=0.002)
    add_box(f"Shin_Calf_{side}", (0.105, 0.15, 0.19), loc=(-0.09, 0.0, -0.135), rot=(0, 0.14, 0), mat=MAT_GREY, parent=Shin, bevel_w=0.008)
    add_box(f"Shin_AnkleCuff_{side}", (0.165, 0.19, 0.065), loc=(-0.055, sgn * 0.008, -0.245), rot=(0, 0.14, 0), mat=MAT_GREY, parent=Shin, bevel_w=0.007)

    # Compact heavy dark gunmetal 3-toed mech feet
    Foot = make_empty(f"Foot_{side}", loc=(-0.085, sgn * 0.015, -0.295), parent=Shin)
    Foot.rotation_euler = (0, 0, sgn * 0.07)
    add_cyl(f"Ankle_Drum_{side}", 0.062, 0.062, 0.165, segs=16, loc=(0.0, 0.0, 0.0), rot=(math.pi / 2, 0, 0), mat=MAT_DARK, parent=Foot)
    add_box(f"Foot_Base_{side}", (0.18, 0.175, 0.088), loc=(0.015, 0.0, -0.068), mat=MAT_DARK, parent=Foot, bevel_w=0.008)
    add_box(f"Foot_AnkleGuard_{side}", (0.13, 0.14, 0.055), loc=(0.03, 0.0, -0.008), rot=(0, 0.26, 0), mat=MAT_GUN, parent=Foot, bevel_w=0.007)
    for tidx, ty in enumerate((-0.066, 0.066)):
        yaw = -0.16 if tidx == 0 else 0.16
        add_box(f"Foot_ToeKnuckle_{side}_{tidx}", (0.105, 0.072, 0.062), loc=(0.105, ty, -0.076), rot=(0, 0.22, yaw), mat=MAT_GUN, parent=Foot, bevel_w=0.006)
        add_box(f"Foot_ToePad_{side}_{tidx}", (0.125, 0.080, 0.055), loc=(0.155, ty * 1.14, -0.094), rot=(0, 0.0, yaw), mat=MAT_DARK, parent=Foot, bevel_w=0.006, taper_front=0.78)
        add_box(f"Foot_ToeRidge_{side}_{tidx}", (0.088, 0.052, 0.022), loc=(0.142, ty * 1.10, -0.058), rot=(0, 0.12, yaw), mat=MAT_GUN, parent=Foot, bevel_w=0.004)
    add_box(f"Foot_SideToe_{side}", (0.082, 0.082, 0.055), loc=(0.005, sgn * 0.115, -0.094), rot=(0, 0, sgn * 0.35), mat=MAT_DARK, parent=Foot, bevel_w=0.006)
    add_box(f"Foot_Heel_{side}", (0.12, 0.11, 0.058), loc=(-0.098, 0.0, -0.092), mat=MAT_DARK, parent=Foot, bevel_w=0.006, taper_top=(0.82, 0.85))

# ---------------------------------------------------------------------------
# 3. SCULPTED ARMORED TORSO, WIDE SLOPED COWL, CRISP AMBER VISOR & HEADLIGHTS
# ---------------------------------------------------------------------------
Torso = make_empty("Torso", loc=(-0.02, 0.0, 0.175), parent=Pelvis)  # world Z = 0.815

# Tucked dark chassis core (never pokes out as a flat dark cube!)
add_box("Torso_InnerCore", (0.40, 0.44, 0.28), loc=(-0.03, 0.0, 0.17), mat=MAT_DARK, parent=Torso, bevel_w=0.010)
add_box("Torso_LowerChest", (0.38, 0.44, 0.15), loc=(0.05, 0.0, 0.08), rot=(0, 0.08, 0), mat=MAT_GREY, parent=Torso, bevel_w=0.010, taper_front=0.80)

# Sculpted multi-layered upper shoulder-collar arches (sleek bevels, stepped plates, recessed vents!)
for side, sgn in (("L", 1), ("R", -1)):
    add_box(f"Torso_CollarArch_{side}", (0.43, 0.185, 0.21), loc=(-0.03, sgn * 0.215, 0.29), rot=(sgn * 0.14, 0.20, 0), mat=MAT_WHITE, parent=Torso, bevel_w=0.016, taper_top=(0.82, 0.78), taper_front=0.72)
    add_box(f"Torso_CollarStep_{side}", (0.24, 0.145, 0.065), loc=(-0.02, sgn * 0.22, 0.385), rot=(sgn * 0.14, 0.20, 0), mat=MAT_GREY, parent=Torso, bevel_w=0.008, taper_front=0.78)
    add_box(f"Torso_CollarFront_{side}", (0.17, 0.125, 0.11), loc=(0.13, sgn * 0.20, 0.255), rot=(sgn * 0.10, 0.32, -sgn * 0.14), mat=MAT_WHITE, parent=Torso, bevel_w=0.011, taper_front=0.78)
    add_box(f"Torso_Cheek_{side}", (0.24, 0.135, 0.155), loc=(0.06, sgn * 0.215, 0.155), rot=(0, 0.16, -sgn * 0.12), mat=MAT_WHITE, parent=Torso, bevel_w=0.011)
    # Recessed dark cooling vent & intake slats on collar shoulder
    add_box(f"Torso_Vent_{side}", (0.095, 0.045, 0.048), loc=(0.09, sgn * 0.278, 0.245), rot=(0, 0.22, -sgn * 0.12), mat=MAT_DARK, parent=Torso, bevel_w=0.003)
    add_box(f"Torso_SeamStrip_{side}", (0.30, 0.018, 0.018), loc=(0.04, sgn * 0.145, 0.355), rot=(0, 0.28, 0), mat=MAT_DARK, parent=Torso, bevel_w=0.002)

# Central Forward-Sloping Armored NOSE / HOOD (broad, beveled, cohesive!)
add_box("Nose_MainHood", (0.48, 0.32, 0.23), loc=(0.16, 0.0, 0.27), rot=(0, 0.32, 0), mat=MAT_WHITE, parent=Torso, bevel_w=0.016, taper_top=(0.84, 0.78), taper_front=0.72)
add_box("Nose_TopPlate", (0.38, 0.22, 0.060), loc=(0.135, 0.0, 0.375), rot=(0, 0.31, 0), mat=MAT_WHITE, parent=Torso, bevel_w=0.010, taper_front=0.80)
# Twin dark intake grilles on upper hood slope
for sgn in (1, -1):
    add_box(f"Nose_TopIntake_{sgn}", (0.09, 0.055, 0.022), loc=(0.05, sgn * 0.065, 0.412), rot=(0, 0.30, 0), mat=MAT_DARK, parent=Torso, bevel_w=0.003)

# Sharp overhanging Brow + sleek saturated AMBER-ORANGE horizontal visor slit!
add_box("Nose_Brow", (0.16, 0.245, 0.050), loc=(0.365, 0.0, 0.215), rot=(0, 0.28, 0), mat=MAT_WHITE, parent=Torso, bevel_w=0.008, taper_front=0.86)
add_box("Visor_Housing", (0.085, 0.232, 0.052), loc=(0.368, 0.0, 0.172), rot=(0, 0.14, 0), mat=MAT_DARK, parent=Torso, bevel_w=0.003)
add_box("Visor_Glow_Center", (0.032, 0.165, 0.019), loc=(0.415, 0.0, 0.172), rot=(0, 0.12, 0), mat=MAT_EM_VISOR, parent=Torso, bevel_w=0.002)
for side, sgn in (("L", 1), ("R", -1)):
    add_box(f"Visor_Glow_Wing_{side}", (0.032, 0.058, 0.018), loc=(0.401, sgn * 0.098, 0.176), rot=(0, 0.12, -sgn * 0.36), mat=MAT_EM_VISOR, parent=Torso, bevel_w=0.002)

# Armored Chin / Lower Jaw
add_box("Nose_Chin", (0.20, 0.205, 0.115), loc=(0.295, 0.0, 0.098), rot=(0, 0.20, 0), mat=MAT_WHITE, parent=Torso, bevel_w=0.010, taper_front=0.76)
add_box("Nose_ChinSub", (0.14, 0.145, 0.062), loc=(0.305, 0.0, 0.032), rot=(0, 0.15, 0), mat=MAT_GREY, parent=Torso, bevel_w=0.007, taper_front=0.78)

# TWIN RECESSED CAGED HEADLIGHTS (100% unobstructed, proud beveled housing + glowing golden-amber lens + 3x3 grille!)
for side, sgn in (("L", 1), ("R", -1)):
    hl_parent = make_empty(f"Headlight_Grp_{side}", loc=(0.315, sgn * 0.172, 0.102), rot=(0, 0.08, -sgn * 0.12), parent=Torso)
    add_box(f"Headlight_Pod_{side}", (0.14, 0.118, 0.116), loc=(-0.015, 0.0, 0.0), mat=MAT_WHITE, parent=hl_parent, bevel_w=0.009)
    add_box(f"Headlight_Bezel_{side}", (0.030, 0.098, 0.096), loc=(0.048, 0.0, 0.0), mat=MAT_DARK, parent=hl_parent, bevel_w=0.003)
    add_box(f"Headlight_Lens_{side}", (0.018, 0.078, 0.076), loc=(0.064, 0.0, 0.0), mat=MAT_EM_LIGHT, parent=hl_parent, bevel_w=0.002)
    for bi, off in enumerate((-0.023, 0.0, 0.023)):
        add_box(f"Headlight_VBar_{side}_{bi}", (0.007, 0.005, 0.084), loc=(0.077, off, 0.0), mat=MAT_DARK, parent=hl_parent, bevel_w=0.001)
        add_box(f"Headlight_HBar_{side}_{bi}", (0.007, 0.084, 0.005), loc=(0.077, 0.0, off), mat=MAT_DARK, parent=hl_parent, bevel_w=0.001)

# Rear Backpack / Power Unit
add_box("Backpack_Main", (0.27, 0.44, 0.30), loc=(-0.29, 0.0, 0.24), mat=MAT_WHITE, parent=Torso, bevel_w=0.012, taper_top=(0.90, 0.92))
add_box("Backpack_Core", (0.23, 0.34, 0.22), loc=(-0.33, 0.0, 0.21), mat=MAT_GUN, parent=Torso, bevel_w=0.008)
for vz in (0.16, 0.205, 0.25, 0.295):
    add_box(f"Backpack_Louvre_{vz:.3f}", (0.04, 0.25, 0.020), loc=(-0.435, 0.0, vz), rot=(0, 0.3, 0), mat=MAT_DARK, parent=Torso, bevel_w=0.002)

for side, sgn in (("L", 1), ("R", -1)):
    add_cyl(f"Shoulder_Mount_{side}", 0.135, 0.135, 0.17, segs=24, loc=(-0.03, sgn * 0.33, 0.22), rot=(math.pi / 2, 0, 0), mat=MAT_DARK, parent=Torso)
    add_cyl(f"Torso_Exhaust_{side}", 0.048, 0.058, 0.13, segs=16, loc=(-0.06, sgn * 0.24, 0.07), rot=(0, 0.55, 0), mat=MAT_GUN, parent=Torso)

# ---------------------------------------------------------------------------
# 4. SIGNATURE TOP CIRCULAR SENSOR / HOLOGRAPHIC ARRAY
# ---------------------------------------------------------------------------
SensorArray = make_empty("SensorArray", loc=(-0.085, 0.0, 0.412), parent=Torso)

add_cyl("Sensor_Pedestal", 0.278, 0.268, 0.062, segs=40, loc=(0, 0, 0.022), mat=MAT_GUN, parent=SensorArray)
# Dark matte recessed interior dish so the bright hollow cyan ring pops dramatically!
add_cyl("Sensor_InnerFloor", 0.232, 0.232, 0.025, segs=40, loc=(0, 0, 0.060), mat=MAT_EM_CYAN_DISH, parent=SensorArray)

# Copper/Bronze bottom and top rings
add_torus("Sensor_CopperBotRing", 0.258, 0.023, maj_seg=48, min_seg=14, loc=(0, 0, 0.068), mat=MAT_COP, parent=SensorArray)
add_torus("Sensor_CopperTopRing", 0.258, 0.025, maj_seg=48, min_seg=14, loc=(0, 0, 0.224), mat=MAT_COP, parent=SensorArray)
add_torus("Sensor_CopperInnerLip", 0.228, 0.013, maj_seg=48, min_seg=10, loc=(0, 0, 0.228), mat=MAT_GUN, parent=SensorArray)

# Cylindrical Copper Wire-Mesh Screen Wall (double-sided)
bm_mesh = bmesh.new()
segs_m = 48
r_out, r_in = 0.255, 0.246
z0_m, z1_m = 0.072, 0.220
uv_l = bm_mesh.loops.layers.uv.new("UVMap")
for r_cur, flip in ((r_out, False), (r_in, True)):
    bot_v = [bm_mesh.verts.new((r_cur * math.cos(2*math.pi*i/segs_m), r_cur * math.sin(2*math.pi*i/segs_m), z0_m)) for i in range(segs_m)]
    top_v = [bm_mesh.verts.new((r_cur * math.cos(2*math.pi*i/segs_m), r_cur * math.sin(2*math.pi*i/segs_m), z1_m)) for i in range(segs_m)]
    for i in range(segs_m):
        ni = (i + 1) % segs_m
        verts_f = (bot_v[i], bot_v[ni], top_v[ni], top_v[i]) if not flip else (bot_v[ni], bot_v[i], top_v[i], top_v[ni])
        f = bm_mesh.faces.new(verts_f)
        u0 = i / segs_m * 3.0
        u1 = (i + 1) / segs_m * 3.0
        uvs = [(u0, 0.0), (u1, 0.0), (u1, 1.0), (u0, 1.0)] if not flip else [(u1, 0.0), (u0, 0.0), (u0, 1.0), (u1, 1.0)]
        for lp, uv in zip(f.loops, uvs):
            lp[uv_l].uv = uv
mesh_wall = bpy.data.meshes.new("Sensor_MeshWall")
bm_mesh.to_mesh(mesh_wall)
bm_mesh.free()
for p in mesh_wall.polygons:
    p.use_smooth = True
obj_mw = bpy.data.objects.new("Sensor_MeshWall", mesh_wall)
scene.collection.objects.link(obj_mw)
obj_mw.data.materials.append(MAT_MESH)
obj_mw.parent = SensorArray

# 8 Vertical Dark Gunmetal Structural Clamp Ribs
for k in range(8):
    ang = k * (math.pi / 4.0) + math.pi / 8.0
    rx = 0.268 * math.cos(ang); ry = 0.268 * math.sin(ang)
    add_box(f"Sensor_Clamp_{k}", (0.034, 0.028, 0.194), loc=(rx, ry, 0.150), rot=(0, 0, ang), mat=MAT_GUN, parent=SensorArray, bevel_w=0.004)
    rx_in = 0.246 * math.cos(ang); ry_in = 0.246 * math.sin(ang)
    add_box(f"Sensor_ClampTop_{k}", (0.068, 0.038, 0.030), loc=(rx_in, ry_in, 0.244), rot=(0, 0, ang), mat=MAT_GUN, parent=SensorArray, bevel_w=0.004)

# CRISP HOLLOW ELECTRIC-CYAN HOLOGRAPHIC RING & RETICLE
HoloRing = make_empty("Sensor_HoloRing", loc=(0, 0, 0.192), parent=SensorArray)
add_torus("Holo_MainRing", 0.175, 0.0068, maj_seg=48, min_seg=12, loc=(0, 0, 0.0), mat=MAT_EM_CYAN, parent=HoloRing)
add_torus("Holo_InnerRing", 0.142, 0.004, maj_seg=48, min_seg=10, loc=(0, 0, -0.024), mat=MAT_EM_CYAN, parent=HoloRing)
for k in range(4):
    ang = k * (math.pi / 2.0) + math.pi / 4.0
    add_box(f"Holo_Tick_{k}", (0.032, 0.008, 0.007), loc=(0.155 * math.cos(ang), 0.155 * math.sin(ang), 0.0), rot=(0, 0, ang), mat=MAT_EM_CYAN, parent=HoloRing, bevel_w=0.001)

# RIBBED COPPER CONDUIT CABLES
for side, sgn in (("L", 1), ("R", -1)):
    for hi, (dx_off, dy_off, dz_off) in enumerate(((0.035, 0.0, 0.015), (-0.015, 0.028, -0.015))):
        pts = sample_bezier(
            (0.03 + dx_off, sgn * (0.240 + dy_off), 0.412 + 0.095 + dz_off),
            (0.08 + dx_off, sgn * (0.310 + dy_off), 0.412 + 0.065 + dz_off),
            (0.11 + dx_off, sgn * (0.292 + dy_off), 0.412 - 0.02),
            (0.08 + dx_off, sgn * (0.230 + dy_off), 0.412 - 0.07),
            steps=20
        )
        add_tube_along_points(f"CopperHose_Front_{side}_{hi}", pts, radius=0.0155, segs=12, ribbed=True, mat=MAT_COP, parent=Torso)
        add_cyl(f"HosePort_Front_{side}_{hi}", 0.024, 0.026, 0.028, segs=12, loc=(0.08 + dx_off, sgn * (0.230 + dy_off), 0.348), mat=MAT_GUN, parent=Torso)

    for hi, (dy_off, dz_off) in enumerate(((0.0, 0.015), (0.045, -0.015))):
        pts = sample_bezier(
            (-0.25, sgn * (0.15 + dy_off), 0.412 + 0.095 + dz_off),
            (-0.33, sgn * (0.19 + dy_off), 0.412 + 0.075 + dz_off),
            (-0.36, sgn * (0.18 + dy_off), 0.412 - 0.02),
            (-0.31, sgn * (0.15 + dy_off), 0.412 - 0.08),
            steps=18
        )
        add_tube_along_points(f"CopperHose_Rear_{side}_{hi}", pts, radius=0.0145, segs=12, ribbed=True, mat=MAT_COP, parent=Torso)

# ---------------------------------------------------------------------------
# 5. HEAVY PAULDRONS, ARMS & DUAL 6-BARREL ROTARY MINIGUNS
# ---------------------------------------------------------------------------
for side, sgn in (("L", 1), ("R", -1)):
    UpperArm = make_empty(f"UpperArm_{side}", loc=(-0.04, sgn * 0.435, 0.225), parent=Torso)

    add_box(f"Pauldron_Main_{side}", (0.30, 0.21, 0.22), loc=(0.01, sgn * 0.035, 0.05), rot=(sgn * 0.18, 0.08, 0), mat=MAT_WHITE, parent=UpperArm, bevel_w=0.014, taper_top=(0.86, 0.80))
    add_box(f"Pauldron_BlueBand_{side}", (0.13, 0.222, 0.15), loc=(0.01, sgn * 0.04, 0.094), rot=(sgn * 0.18, 0.08, 0), mat=MAT_BLUE, parent=UpperArm, bevel_w=0.008, taper_top=(0.88, 0.84))
    if side == "L":
        add_box("Pauldron_Chevron_L1", (0.042, 0.008, 0.011), loc=(0.022, 0.149, 0.092), rot=(0.18, -0.58, 0), mat=MAT_DECAL_W, parent=UpperArm, bevel_w=0.001)
        add_box("Pauldron_Chevron_L2", (0.042, 0.008, 0.011), loc=(-0.005, 0.149, 0.092), rot=(0.18, 0.58, 0), mat=MAT_DECAL_W, parent=UpperArm, bevel_w=0.001)
        add_box("Pauldron_Chevron_Dot", (0.012, 0.008, 0.024), loc=(0.008, 0.148, 0.122), rot=(0.18, 0.0, 0), mat=MAT_DECAL_W, parent=UpperArm, bevel_w=0.001)
    add_box(f"Pauldron_Hazard_{side}", (0.16, 0.052, 0.080), loc=(0.068, sgn * 0.126, -0.022), rot=(sgn * 0.20, 0.08, 0), mat=MAT_HAZ, parent=UpperArm, bevel_w=0.005)
    add_box(f"Pauldron_HazardFront_{side}", (0.042, 0.16, 0.078), loc=(0.146, sgn * 0.048, -0.022), rot=(sgn * 0.16, 0.08, 0), mat=MAT_HAZ, parent=UpperArm, bevel_w=0.005)
    if side == "R":
        pts_h = [
            Vector((-0.07, -0.025, 0.155)),
            Vector((-0.07, -0.025, 0.20)),
            Vector((0.06, -0.025, 0.20)),
            Vector((0.06, -0.025, 0.155)),
        ]
        add_tube_along_points("Pauldron_GrabHandle_R", pts_h, radius=0.0095, segs=10, ribbed=False, mat=MAT_GUN, parent=UpperArm)

    add_cyl(f"Shoulder_Joint_{side}", 0.090, 0.090, 0.16, segs=20, loc=(0.0, 0.0, -0.03), rot=(math.pi / 2, 0, 0), mat=MAT_DARK, parent=UpperArm)
    add_box(f"Bicep_Frame_{side}", (0.098, 0.098, 0.23), loc=(-0.02, sgn * 0.065, -0.15), rot=(sgn * 0.15, 0, 0), mat=MAT_DARK, parent=UpperArm, bevel_w=0.006)
    add_box(f"Bicep_Armor_{side}", (0.135, 0.118, 0.165), loc=(-0.02, sgn * 0.092, -0.14), rot=(sgn * 0.15, 0, 0), mat=MAT_WHITE, parent=UpperArm, bevel_w=0.009)

    Forearm = make_empty(f"Forearm_{side}", loc=(-0.03, sgn * 0.095, -0.275), parent=UpperArm)
    Forearm.rotation_euler = (0.0, 0.17, -sgn * 0.04)

    add_cyl(f"Elbow_Drum_{side}", 0.072, 0.072, 0.155, segs=18, loc=(0.0, 0.0, 0.0), rot=(math.pi / 2, 0, 0), mat=MAT_GUN, parent=Forearm)
    add_box(f"Forearm_Cuff_{side}", (0.20, 0.145, 0.15), loc=(0.088, sgn * 0.005, -0.01), mat=MAT_WHITE, parent=Forearm, bevel_w=0.010, taper_front=0.88)
    add_box(f"Forearm_TopRail_{side}", (0.175, 0.075, 0.044), loc=(0.108, sgn * 0.005, 0.070), mat=MAT_GREY, parent=Forearm, bevel_w=0.005)

    Weapon = make_empty(f"Weapon_{side}", loc=(0.165, sgn * 0.005, -0.018), parent=Forearm)

    add_box(f"Minigun_Receiver_{side}", (0.22, 0.135, 0.15), loc=(0.04, 0.0, 0.0), mat=MAT_GUN, parent=Weapon, bevel_w=0.008)
    add_cyl(f"Minigun_FrontShroud_{side}", 0.066, 0.070, 0.088, segs=20, loc=(0.16, 0.0, 0.0), rot=(0, math.pi / 2, 0), mat=MAT_DARK, parent=Weapon)

    Barrels = make_empty(f"Minigun_Barrels_{side}", loc=(0.18, 0.0, 0.0), parent=Weapon)
    add_cyl(f"Minigun_Shaft_{side}", 0.016, 0.016, 0.35, segs=12, loc=(0.175, 0.0, 0.0), rot=(0, math.pi / 2, 0), mat=MAT_DARK, parent=Barrels, bevel_w=0.001)
    for bi in range(6):
        ang = bi * (math.pi / 3.0)
        by = 0.040 * math.cos(ang); bz = 0.040 * math.sin(ang)
        add_cyl(f"Minigun_Barrel_{side}_{bi}", 0.0135, 0.0135, 0.36, segs=12, loc=(0.18, by, bz), rot=(0, math.pi / 2, 0), mat=MAT_GUN, parent=Barrels, bevel_w=0.001)
        add_cyl(f"Minigun_Bore_{side}_{bi}", 0.0085, 0.0085, 0.01, segs=10, loc=(0.361, by, bz), rot=(0, math.pi / 2, 0), mat=MAT_DARK, parent=Barrels, bevel_w=0.0)
    add_cyl(f"Minigun_ClampMid_{side}", 0.062, 0.062, 0.040, segs=20, loc=(0.14, 0.0, 0.0), rot=(0, math.pi / 2, 0), mat=MAT_DARK, parent=Barrels)
    add_cyl(f"Minigun_ClampFront_{side}", 0.064, 0.064, 0.046, segs=20, loc=(0.315, 0.0, 0.0), rot=(0, math.pi / 2, 0), mat=MAT_GUN, parent=Barrels)

    add_cyl(f"AmmoDrum_{side}", 0.105, 0.105, 0.145, segs=24, loc=(0.005, 0.0, -0.148), rot=(math.pi / 2, 0, 0), mat=MAT_GUN, parent=Weapon)
    add_cyl(f"AmmoDrum_Cap_{side}", 0.072, 0.072, 0.155, segs=20, loc=(0.005, 0.0, -0.148), rot=(math.pi / 2, 0, 0), mat=MAT_DARK, parent=Weapon)
    belt_pts = sample_bezier(
        (0.015, sgn * 0.078, -0.132),
        (0.035, sgn * 0.122, -0.082),
        (0.045, sgn * 0.115, -0.02),
        (0.045, sgn * 0.070, 0.015),
        steps=10
    )
    for k in range(len(belt_pts) - 1):
        p_mid = (belt_pts[k] + belt_pts[k + 1]) * 0.5
        tang = (belt_pts[k + 1] - belt_pts[k]).normalized()
        rot_x = math.atan2(tang.y, tang.z)
        add_box(f"AmmoLink_{side}_{k}", (0.046, 0.025, 0.017), loc=p_mid, rot=(rot_x, 0, 0), mat=MAT_BRASS if k % 2 == 0 else MAT_DARK, parent=Weapon, bevel_w=0.002)

# ---------------------------------------------------------------------------
# 6. EXACT VERTEX-ACCURATE GROUNDING (Z_min == 0.0000) & MERGE PER BONE
# ---------------------------------------------------------------------------
bpy.context.view_layer.update()
for side in ("L", "R"):
    hl_g = bpy.data.objects.get(f"Headlight_Grp_{side}")
    if hl_g:
        for ch in list(hl_g.children):
            mw = ch.matrix_world.copy()
            ch.parent = Torso
            ch.matrix_world = mw
        bpy.data.objects.remove(hl_g, do_unlink=True)

def merge_children_per_bone():
    empties = [o for o in bpy.data.objects if o.type == 'EMPTY']
    for emp in empties:
        kids = [c for c in emp.children if c.type == 'MESH']
        if len(kids) <= 1:
            continue
        bpy.ops.object.select_all(action='DESELECT')
        for k in kids:
            k.select_set(True)
        bpy.context.view_layer.objects.active = kids[0]
        bpy.ops.object.join()
        joined = bpy.context.view_layer.objects.active
        joined.name = f"{emp.name}_Mesh"
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bpy.context.view_layer.update()

merge_children_per_bone()

# Exact vertex-level grounding so Three.js Box3().min.y == 0.0000!
bpy.context.view_layer.update()
min_z = 1e9
for obj in bpy.data.objects:
    if obj.type == 'MESH':
        mw = obj.matrix_world
        for v in obj.data.vertices:
            wz = (mw @ v.co).z
            if wz < min_z:
                min_z = wz
Pelvis.location.z -= min_z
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
print(f"Merged meshes: {len([o for o in bpy.data.objects if o.type == 'MESH'])} | Exact Vertex BBox: min=({min_v.x:.4f}, {min_v.y:.4f}, {min_v.z:.4f}) max=({max_v.x:.4f}, {max_v.y:.4f}, {max_v.z:.4f})")

# ---------------------------------------------------------------------------
# 7. CYCLES 2K AMBIENT OCCLUSION BAKE (UVMap_AO -> glTF OcclusionTexture!)
# ---------------------------------------------------------------------------
if not NO_BAKE:
    AO_SIZE = 1024 if FAST_MODE else 2048
    ao_path = os.path.join(TEX_DIR, "baked_ao.png")
    ao_img = bpy.data.images.new("BakedAO", width=AO_SIZE, height=AO_SIZE, alpha=False)
    ao_img.colorspace_settings.name = 'Non-Color'

    ao_meshes = [o for o in bpy.data.objects if o.type == 'MESH' and o.data.materials and any(m.get("receive_ao", True) for m in o.data.materials if m)]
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
    scene.world.light_settings.distance = 0.28
    print(f"Baking {AO_SIZE}x{AO_SIZE} Cycles AO ({scene.cycles.samples} samples) across {len(ao_meshes)} meshes...")
    bpy.ops.object.bake(type='AO')
    ao_img.filepath_raw = ao_path
    ao_img.file_format = 'PNG'
    ao_img.save()

    im_ao = Image.open(ao_path).convert("L")
    arr_ao = np.array(im_ao, dtype=np.float32) / 255.0
    arr_ao = np.clip(np.power(arr_ao, 1.32) * 0.90 + 0.10, 0.10, 1.0)
    save_opt(Image.fromarray((arr_ao * 255).astype(np.uint8), mode='L'), ao_path)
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
# 8. STAR-SIM GLTF ANIMATIONS (Idle, Walk, Attack)
# ---------------------------------------------------------------------------
pelvis_z0 = Pelvis.location.z
holo_obj = bpy.data.objects["Sensor_HoloRing"]
thigh_l = bpy.data.objects["Thigh_L"]
thigh_r = bpy.data.objects["Thigh_R"]
shin_l = bpy.data.objects["Shin_L"]
shin_r = bpy.data.objects["Shin_R"]
barrels_l = bpy.data.objects["Minigun_Barrels_L"]
barrels_r = bpy.data.objects["Minigun_Barrels_R"]
weapon_l = bpy.data.objects["Weapon_L"]
weapon_r = bpy.data.objects["Weapon_R"]

def kf_loc(obj, frame):
    if not obj.animation_data: obj.animation_data_create()
    if not obj.animation_data.action: obj.animation_data.action = bpy.data.actions.new(name="tmp")
    obj.keyframe_insert(data_path="location", frame=frame)

def kf_rot(obj, frame):
    if not obj.animation_data: obj.animation_data_create()
    if not obj.animation_data.action: obj.animation_data.action = bpy.data.actions.new(name="tmp")
    obj.keyframe_insert(data_path="rotation_euler", frame=frame)

def make_clip(clip_name, length, set_pose):
    touched = set()
    for f in range(1, length + 1):
        t = (f - 1) / (length - 1)
        touched.update(set_pose(t, f))
    for obj in touched:
        act = obj.animation_data.action
        act.name = f"{clip_name}_{obj.name}"
        track = obj.animation_data.nla_tracks.new()
        track.name = clip_name
        strip = track.strips.new(clip_name, 1, act)
        strip.frame_end = length
        obj.animation_data.action = None

def idle_pose(t, f):
    Pelvis.location.z = pelvis_z0 + 0.012 * math.sin(2 * math.pi * t)
    Torso.rotation_euler = (0.0, 0.015 * math.sin(2 * math.pi * t), 0.0)
    holo_obj.rotation_euler = (0.0, 0.0, 2 * math.pi * t)
    kf_loc(Pelvis, f); kf_rot(Torso, f); kf_rot(holo_obj, f)
    return [Pelvis, Torso, holo_obj]

def walk_pose(t, f):
    s = math.sin(2 * math.pi * t)
    c = math.cos(2 * math.pi * t)
    Pelvis.location.z = pelvis_z0 + 0.024 * abs(s)
    Torso.rotation_euler = (0.025 * s, 0.03, 0.04 * s)
    thigh_l.rotation_euler = (0.0, 0.34 * s, 0.0)
    thigh_r.rotation_euler = (0.0, -0.34 * s, 0.0)
    shin_l.rotation_euler = (0.0, max(0.0, -0.32 * c), 0.0)
    shin_r.rotation_euler = (0.0, max(0.0, 0.32 * c), 0.0)
    holo_obj.rotation_euler = (0.0, 0.0, 2 * math.pi * t)
    for o in (Pelvis, Torso, thigh_l, thigh_r, shin_l, shin_r, holo_obj):
        if o is Pelvis: kf_loc(o, f)
        else: kf_rot(o, f)
    return [Pelvis, Torso, thigh_l, thigh_r, shin_l, shin_r, holo_obj]

def attack_pose(t, f):
    recoil = 0.025 * (0.5 + 0.5 * math.sin(8 * math.pi * t))
    weapon_l.location.x = 0.165 - recoil
    weapon_r.location.x = 0.165 - recoil
    barrels_l.rotation_euler = (6 * math.pi * t, 0.0, 0.0)
    barrels_r.rotation_euler = (-6 * math.pi * t, 0.0, 0.0)
    Torso.rotation_euler = (0.0, -0.02 - 0.015 * math.sin(8 * math.pi * t), 0.0)
    holo_obj.rotation_euler = (0.0, 0.0, 4 * math.pi * t)
    kf_loc(weapon_l, f); kf_loc(weapon_r, f)
    kf_rot(barrels_l, f); kf_rot(barrels_r, f)
    kf_rot(Torso, f); kf_rot(holo_obj, f)
    return [weapon_l, weapon_r, barrels_l, barrels_r, Torso, holo_obj]

make_clip("Idle", 49, idle_pose)
make_clip("Walk", 33, walk_pose)
make_clip("Attack", 25, attack_pose)

Pelvis.location.z = pelvis_z0
Torso.rotation_euler = (0, 0, 0)
thigh_l.rotation_euler = (0, 0, 0)
thigh_r.rotation_euler = (0, 0, 0)
shin_l.rotation_euler = (0, 0, 0)
shin_r.rotation_euler = (0, 0, 0)
weapon_l.location.x = 0.165
weapon_r.location.x = 0.165
barrels_l.rotation_euler = (0, 0, 0)
barrels_r.rotation_euler = (0, 0, 0)
holo_obj.rotation_euler = (0, 0, 0)
bpy.context.view_layer.update()

# ---------------------------------------------------------------------------
# 9. EXPORT GLB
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
