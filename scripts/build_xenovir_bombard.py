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
OUT_GLB = "/workspace/starsim-all-assets/xenovir_bombard/final/xenovir_bombard.glb"
TEX_DIR = "/workspace/starsim-all-assets/xenovir_bombard/work/textures_final"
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
# 1. PROCEDURAL ORGANIC PBR TEXTURES (Rich Dark Plum Chitin + Cyan Shin Veins)
# ---------------------------------------------------------------------------
def make_noise(h, w, seed=42, scales=(12, 32, 80, 192)):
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
        weight *= 0.48
    return acc / wsum

def height_to_normal(height_map, strength=2.2):
    gx = np.roll(height_map, -1, axis=1) - np.roll(height_map, 1, axis=1)
    gy = np.roll(height_map, -1, axis=0) - np.roll(height_map, 1, axis=0)
    nx = -gx * strength
    ny = -gy * strength
    nz = np.ones_like(height_map)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-8
    rgb = np.stack([(nx / ln) * 0.5 + 0.5, (ny / ln) * 0.5 + 0.5, (nz / ln) * 0.5 + 0.5], axis=-1)
    return Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8), mode='RGB')

def save_opt(im, path):
    im.save(path, format="PNG", optimize=True, compress_level=9)

def generate_textures():
    S = 512
    paths = {}
    y_grid, x_grid = np.mgrid[0:S, 0:S].astype(np.float32) / S

    # A. Rich dark plum-charcoal chitin with organic striations & weathered sheen
    n_broad = make_noise(S, S, seed=101, scales=(20, 48, 112, 224))
    n_med = make_noise(S, S, seed=202, scales=(12, 28, 64))
    stria = 0.5 + 0.5 * np.sin((x_grid * 16.0 + n_broad * 2.4) * 2.0 * math.pi)
    growth = 0.5 + 0.5 * np.sin((y_grid * 9.0 + n_med * 1.3) * 2.0 * math.pi)
    chitin_h = np.clip(0.45 * n_broad + 0.35 * stria + 0.20 * growth, 0.0, 1.0)
    chitin_h = np.array(Image.fromarray((chitin_h * 255).astype(np.uint8), mode='L').filter(ImageFilter.GaussianBlur(radius=1.2)), dtype=np.float32) / 255.0

    # Balanced base so dry-brush vertex colors produce rich obsidian-plum valleys & crisp dusty lilac-grey ridges!
    r = np.clip(0.16 + 0.26 * chitin_h, 0.09, 0.52)
    g = np.clip(0.13 + 0.24 * chitin_h, 0.08, 0.49)
    b = np.clip(0.20 + 0.28 * chitin_h, 0.11, 0.58)
    paths["chitin_alb"] = os.path.join(TEX_DIR, "chitin_alb.png")
    save_opt(Image.fromarray((np.stack([r, g, b], axis=-1) * 255).astype(np.uint8), mode='RGB'), paths["chitin_alb"])

    chitin_rough = np.clip(0.54 - 0.26 * chitin_h, 0.24, 0.64)
    paths["chitin_rough"] = os.path.join(TEX_DIR, "chitin_rough.png")
    save_opt(Image.fromarray((chitin_rough * 255).astype(np.uint8), mode='L'), paths["chitin_rough"])

    paths["chitin_nrm"] = os.path.join(TEX_DIR, "chitin_nrm.png")
    save_opt(height_to_normal(chitin_h, strength=2.2), paths["chitin_nrm"])

    # B. Delicate branching cyan-teal bio-veins along lower shin
    vein_img = Image.new("L", (S, S), 0)
    draw = ImageDraw.Draw(vein_img)
    rng = np.random.default_rng(77)
    for vx0 in np.linspace(0.08, 0.92, 6):
        pts = []
        cx = vx0 * S
        for step in range(18):
            vy = (0.08 + 0.44 * (step / 17.0)) * S
            cx += rng.uniform(-7.0, 7.0)
            pts.append((cx % S, vy))
        for k in range(len(pts) - 1):
            if abs(pts[k + 1][0] - pts[k][0]) < S * 0.4:
                draw.line([pts[k], pts[k + 1]], fill=230, width=2)
                if k in (5, 10):
                    fx = pts[k][0] + rng.choice([-1, 1]) * rng.uniform(12, 24)
                    fy = pts[k][1] + rng.uniform(12, 22)
                    draw.line([pts[k], (fx, fy)], fill=160, width=1)
    vein_arr = np.array(vein_img.filter(ImageFilter.GaussianBlur(radius=1.1)), dtype=np.float32) / 255.0
    v_env = np.clip(1.0 - np.abs(y_grid - 0.28) / 0.24, 0.0, 1.0)
    vein_g = vein_arr * v_env
    vein_rgb = np.stack([vein_g * 0.85, vein_g * 0.16, vein_g * 0.80], axis=-1)
    paths["shin_emissive"] = os.path.join(TEX_DIR, "shin_emissive.png")
    save_opt(Image.fromarray((np.clip(vein_rgb, 0, 1) * 255).astype(np.uint8), mode='RGB'), paths["shin_emissive"])

    # C. Organic wrinkled dark plum-magenta crater rim flesh
    nf = make_noise(S, S, seed=303, scales=(12, 32, 80))
    wrinkles = 0.5 + 0.5 * np.sin((x_grid * 16.0 + nf * 2.8) * 2.0 * math.pi)
    flesh_h = np.clip(0.50 * nf + 0.50 * wrinkles, 0.0, 1.0)
    flesh_h = np.array(Image.fromarray((flesh_h * 255).astype(np.uint8), mode='L').filter(ImageFilter.GaussianBlur(radius=1.2)), dtype=np.float32) / 255.0
    fr = np.clip(0.22 + 0.28 * flesh_h, 0.09, 0.56)
    fg = np.clip(0.08 + 0.12 * flesh_h, 0.04, 0.28)
    fb = np.clip(0.22 + 0.26 * flesh_h, 0.09, 0.54)
    paths["flesh_alb"] = os.path.join(TEX_DIR, "flesh_alb.png")
    save_opt(Image.fromarray((np.stack([fr, fg, fb], axis=-1) * 255).astype(np.uint8), mode='RGB'), paths["flesh_alb"])
    paths["flesh_nrm"] = os.path.join(TEX_DIR, "flesh_nrm.png")
    save_opt(height_to_normal(flesh_h, strength=2.6), paths["flesh_nrm"])

    # D. Crater inner luminous magenta-pink throat (concentrated pink-white core -> bruised magenta walls)
    cx, cy = (x_grid - 0.5) * 2.0, (y_grid - 0.5) * 2.0
    rad = np.sqrt(cx * cx + cy * cy)
    ang = np.arctan2(cy, cx)
    swirl = 0.5 + 0.5 * np.sin(rad * 14.0 - ang * 3.0 + nf * 3.0)
    core = np.clip(1.0 - rad * 1.25, 0.0, 1.0) ** 1.4
    mid = np.clip(1.0 - rad * 0.86, 0.0, 1.0) ** 1.3
    cr_r = np.clip(0.18 + 0.82 * mid + 0.16 * swirl * mid, 0.0, 1.0)
    cr_g = np.clip(0.04 + 0.84 * core + 0.10 * swirl * core, 0.0, 1.0)
    cr_b = np.clip(0.18 + 0.82 * mid + 0.14 * swirl * mid, 0.0, 1.0)
    paths["crater_glow"] = os.path.join(TEX_DIR, "crater_glow.png")
    save_opt(Image.fromarray((np.stack([cr_r, cr_g, cr_b], axis=-1) * 255).astype(np.uint8), mode='RGB'), paths["crater_glow"])

    # E. Weathered dark bone-grey claws & spines
    nb = make_noise(S, S, seed=404, scales=(14, 36, 96))
    horn_stria = 0.5 + 0.5 * np.sin((x_grid * 26.0 + nb * 1.8) * 2.0 * math.pi)
    bh = np.clip(0.45 * nb + 0.55 * horn_stria, 0.0, 1.0)
    br = np.clip(0.19 + 0.22 * bh + 0.14 * y_grid, 0.10, 0.58)
    bg = np.clip(0.18 + 0.21 * bh + 0.14 * y_grid, 0.10, 0.56)
    bb = np.clip(0.21 + 0.22 * bh + 0.14 * y_grid, 0.12, 0.60)
    paths["bone_alb"] = os.path.join(TEX_DIR, "bone_alb.png")
    save_opt(Image.fromarray((np.stack([br, bg, bb], axis=-1) * 255).astype(np.uint8), mode='RGB'), paths["bone_alb"])
    paths["bone_nrm"] = os.path.join(TEX_DIR, "bone_nrm.png")
    save_opt(height_to_normal(bh, strength=2.0), paths["bone_nrm"])

    return paths

TEX = generate_textures()

def load_img(path, colorspace='sRGB'):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = colorspace
    return img

# ---------------------------------------------------------------------------
# 2. MATERIALS
# ---------------------------------------------------------------------------
def build_chitin_mat(name, shin_veins=False, metallic=0.22):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Specular IOR Level"].default_value = 0.68

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = load_img(TEX["chitin_alb"], 'sRGB')
    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = "Col"
    mix_mul = nt.nodes.new("ShaderNodeMix")
    mix_mul.data_type = 'RGBA'
    mix_mul.blend_type = 'MULTIPLY'
    mix_mul.inputs["Factor"].default_value = 1.0
    nt.links.new(tex_alb.outputs["Color"], mix_mul.inputs[6])
    nt.links.new(vcol.outputs["Color"], mix_mul.inputs[7])
    nt.links.new(mix_mul.outputs[2], bsdf.inputs["Base Color"])

    tex_r = nt.nodes.new("ShaderNodeTexImage")
    tex_r.image = load_img(TEX["chitin_rough"], 'Non-Color')
    nt.links.new(tex_r.outputs["Color"], bsdf.inputs["Roughness"])

    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.image = load_img(TEX["chitin_nrm"], 'Non-Color')
    nrm = nt.nodes.new("ShaderNodeNormalMap")
    nrm.inputs["Strength"].default_value = 0.75
    nt.links.new(tex_n.outputs["Color"], nrm.inputs["Color"])
    nt.links.new(nrm.outputs["Normal"], bsdf.inputs["Normal"])

    if shin_veins:
        tex_e = nt.nodes.new("ShaderNodeTexImage")
        tex_e.image = load_img(TEX["shin_emissive"], 'sRGB')
        nt.links.new(tex_e.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 1.65

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat

def build_flesh_mat(name):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.04
    bsdf.inputs["Roughness"].default_value = 0.46

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = load_img(TEX["flesh_alb"], 'sRGB')
    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = "Col"
    mix_mul = nt.nodes.new("ShaderNodeMix")
    mix_mul.data_type = 'RGBA'
    mix_mul.blend_type = 'MULTIPLY'
    mix_mul.inputs["Factor"].default_value = 1.0
    nt.links.new(tex_alb.outputs["Color"], mix_mul.inputs[6])
    nt.links.new(vcol.outputs["Color"], mix_mul.inputs[7])
    nt.links.new(mix_mul.outputs[2], bsdf.inputs["Base Color"])

    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.image = load_img(TEX["flesh_nrm"], 'Non-Color')
    nrm = nt.nodes.new("ShaderNodeNormalMap")
    nrm.inputs["Strength"].default_value = 0.85
    nt.links.new(tex_n.outputs["Color"], nrm.inputs["Color"])
    nt.links.new(nrm.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Emission Color"].default_value = (0.55, 0.10, 0.50, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 0.18

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat

def build_emissive_mat(name, color, strength, tex_path=None):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.25
    bsdf.inputs["Emission Strength"].default_value = strength
    if tex_path:
        tex_e = nt.nodes.new("ShaderNodeTexImage")
        tex_e.image = load_img(tex_path, 'sRGB')
        nt.links.new(tex_e.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(tex_e.outputs["Color"], bsdf.inputs["Emission Color"])
    else:
        bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat

def build_bone_mat(name):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.15
    bsdf.inputs["Roughness"].default_value = 0.42

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = load_img(TEX["bone_alb"], 'sRGB')
    vcol = nt.nodes.new("ShaderNodeVertexColor")
    vcol.layer_name = "Col"
    mix_mul = nt.nodes.new("ShaderNodeMix")
    mix_mul.data_type = 'RGBA'
    mix_mul.blend_type = 'MULTIPLY'
    mix_mul.inputs["Factor"].default_value = 1.0
    nt.links.new(tex_alb.outputs["Color"], mix_mul.inputs[6])
    nt.links.new(vcol.outputs["Color"], mix_mul.inputs[7])
    nt.links.new(mix_mul.outputs[2], bsdf.inputs["Base Color"])

    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.image = load_img(TEX["bone_nrm"], 'Non-Color')
    nrm = nt.nodes.new("ShaderNodeNormalMap")
    nrm.inputs["Strength"].default_value = 0.72
    nt.links.new(tex_n.outputs["Color"], nrm.inputs["Color"])
    nt.links.new(nrm.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat

MAT_CHITIN = build_chitin_mat("Chitin_Carapace", shin_veins=False, metallic=0.22)
MAT_SHIN = build_chitin_mat("Chitin_LegShin", shin_veins=True, metallic=0.22)
MAT_FLESH = build_flesh_mat("Flesh_CraterRim")
MAT_FISSURE = build_emissive_mat("Bio_FissureGlow", (0.95, 0.16, 0.86), strength=2.4)
MAT_CRATER = build_emissive_mat("Crater_CoreGlow", (1.0, 0.46, 0.96), strength=3.8, tex_path=TEX["crater_glow"])
MAT_EYE = build_emissive_mat("Eye_Glow", (1.0, 0.26, 0.92), strength=4.5)
MAT_BONE = build_bone_mat("Bone_Claws")
MAT_VEIN = build_emissive_mat("Bio_VeinGlow", (0.62, 0.10, 0.62), strength=1.9)

# ---------------------------------------------------------------------------
# 3. MESH UTILITIES, EDGE-SPLIT BEVELS & DRY-BRUSH VERTEX COLORING
# ---------------------------------------------------------------------------
def apply_drybrush_vcol(obj, dark_col=(0.11, 0.07, 0.16), light_col=(1.0, 0.98, 1.0), edge_boost=1.65, z_lift=0.14):
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    bm.normal_update()

    curv = np.zeros(len(bm.verts), dtype=np.float32)
    zs = np.array([v.co.z for v in bm.verts], dtype=np.float32)
    z_min, z_max = float(zs.min()), float(zs.max())
    z_span = max(z_max - z_min, 1e-4)

    for i, v in enumerate(bm.verts):
        nbrs = [e.other_vert(v).co for e in v.link_edges]
        if not nbrs:
            continue
        avg = sum(nbrs, Vector((0, 0, 0))) / len(nbrs)
        curv[i] = (v.co - avg).dot(v.normal)

    med = float(np.median(curv))
    std = float(np.std(curv)) + 1e-5
    c_norm = np.clip((curv - med) / (std * 1.18) * 0.5 + 0.34, 0.0, 1.0)
    z_norm = (zs - z_min) / z_span

    if "Col" in mesh.color_attributes:
        col_attr = mesh.color_attributes["Col"]
    else:
        col_attr = mesh.color_attributes.new(name="Col", type='BYTE_COLOR', domain='CORNER')

    v_colors = []
    for i, v in enumerate(bm.verts):
        up_fac = max(0.0, v.normal.z) * 0.24
        t = np.clip(c_norm[i] * edge_boost + up_fac + z_norm[i] * z_lift, 0.0, 1.0)
        t_hi = t ** 2.15
        r = dark_col[0] + (light_col[0] - dark_col[0]) * t_hi
        g = dark_col[1] + (light_col[1] - dark_col[1]) * t_hi
        b = dark_col[2] + (light_col[2] - dark_col[2]) * t_hi
        v_colors.append((min(1.0, r), min(1.0, g), min(1.0, b), 1.0))

    bm.free()
    for poly in mesh.polygons:
        for li in poly.loop_indices:
            vi = mesh.loops[li].vertex_index
            col_attr.data[li].color = v_colors[vi]

def finalize_mesh(name, bm, mat, parent, loc=(0,0,0), rot=(0,0,0), drybrush=True,
                  dark_col=(0.11,0.07,0.16), light_col=(1.0,0.98,1.0), edge_boost=1.65, uv_scale=1.5,
                  split_angle_deg=36.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))

    if not mesh.uv_layers:
        uv_layer = mesh.uv_layers.new(name="UVMap")
        for poly in mesh.polygons:
            n = poly.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for li in poly.loop_indices:
                co = mesh.vertices[mesh.loops[li].vertex_index].co
                if az >= ax and az >= ay:
                    u, v = co.x * uv_scale, co.y * uv_scale
                elif ax >= ay and ax >= az:
                    u, v = co.y * uv_scale, co.z * uv_scale
                else:
                    u, v = co.x * uv_scale, co.z * uv_scale
                uv_layer.data[li].uv = (u, v)

    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.parent = parent
    obj.location = loc
    obj.rotation_euler = rot
    obj.data.materials.append(mat)
    if drybrush:
        apply_drybrush_vcol(obj, dark_col=dark_col, light_col=light_col, edge_boost=edge_boost)

    if split_angle_deg is not None and split_angle_deg > 0:
        mod = obj.modifiers.new("SharpArmor", 'EDGE_SPLIT')
        mod.split_angle = math.radians(split_angle_deg)
        mod.use_edge_angle = True
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier="SharpArmor")

    return obj

def make_loft_tube(points, radii_x, radii_y=None, segs=16, cap_start=True, cap_end=True,
                   flutes=0, flute_amp=0.0, sharp_flutes=False, uv_v_from_t=True):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    n_pts = len(points)
    if radii_y is None:
        radii_y = radii_x

    rings = []
    prev_up = Vector((0, 0, 1))
    for i, p in enumerate(points):
        if i == 0:
            tang = (points[1] - points[0]).normalized()
        elif i == n_pts - 1:
            tang = (points[-1] - points[-2]).normalized()
        else:
            tang = (points[i + 1] - points[i - 1]).normalized()
        if abs(tang.dot(prev_up)) > 0.96:
            prev_up = Vector((0, 1, 0)) if abs(tang.y) < 0.9 else Vector((1, 0, 0))
        side = tang.cross(prev_up).normalized()
        up = side.cross(tang).normalized()
        prev_up = up

        rx = radii_x[i]
        ry = radii_y[i]
        ring = []
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            if flutes > 0:
                c = math.cos(flutes * ang)
                f_mul = 1.0 + flute_amp * (abs(c) * 2.0 - 1.0 if sharp_flutes else c)
            else:
                f_mul = 1.0
            ca, sa = math.cos(ang), math.sin(ang)
            vpos = p + side * (ca * rx * f_mul) + up * (sa * ry * f_mul)
            ring.append(bm.verts.new(vpos))
        rings.append(ring)

    for i in range(n_pts - 1):
        v0 = i / max(n_pts - 1, 1)
        v1 = (i + 1) / max(n_pts - 1, 1)
        for s in range(segs):
            sn = (s + 1) % segs
            u0 = s / segs
            u1 = (s + 1) / segs
            f = bm.faces.new((rings[i][s], rings[i][sn], rings[i + 1][sn], rings[i + 1][s]))
            if uv_v_from_t:
                for loop, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                    loop[uv_layer].uv = uv

    if cap_start:
        c0 = bm.verts.new(points[0])
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((rings[0][sn], rings[0][s], c0))
    if cap_end:
        c1 = bm.verts.new(points[-1])
        for s in range(segs):
            sn = (s + 1) % segs
            bm.faces.new((rings[-1][s], rings[-1][sn], c1))

    return bm

def build_carapace_plate(x_front, x_back, z_top_front, z_top_back, half_width_front, half_width_back, arch_drop,
                         thickness=0.078, n_u=11, n_v=38, scallop_amp=0.075, scallop_freq=5, rib_amp=0.044, rib_freq=7,
                         keel_amp=0.062, flare_out=0.092, crater_cutout=None):
    bm = bmesh.new()
    outer = []
    inner = []

    for iu in range(n_u):
        u = iu / (n_u - 1)
        row_o = []
        row_i = []
        hw = half_width_front + (half_width_back - half_width_front) * u
        for iv in range(n_v):
            v = -1.0 + 2.0 * iv / (n_v - 1)
            av = abs(v)

            scallop = scallop_amp * (0.5 + 0.5 * math.cos(v * scallop_freq * math.pi)) * (u ** 1.15)
            x = x_front + (x_back - x_front) * u - scallop - 0.14 * (av ** 1.55) * (0.25 + 0.75 * u)

            w_flare = 1.0 + 0.16 * (u ** 1.25)
            ang = v * (math.pi * 0.56)
            y = math.sin(ang) * hw * w_flare

            z_base = z_top_front + (z_top_back - z_top_front) * u
            z = z_base - (1.0 - math.cos(ang)) * arch_drop * (0.86 + 0.20 * u)

            keel = keel_amp * math.exp(-((av * 4.8) ** 2)) * (0.45 + 0.55 * math.sin(u * math.pi))
            rib_wave = abs(math.cos(v * rib_freq * math.pi))
            ribs = rib_amp * (rib_wave ** 1.45 - 0.35) * (0.30 + 0.70 * math.sin(u * math.pi)) * (0.22 + 0.78 * av)
            lip = flare_out * (u ** 2.0) + 0.028 * math.exp(-(((u - 0.06) / 0.08) ** 2))

            if crater_cutout is not None:
                cx, cy, crx, cry = crater_cutout
                dx = (x - cx) / crx
                dy = (y - cy) / cry
                dist = math.sqrt(dx * dx + dy * dy)
                if dist < 1.38:
                    z += 0.062 * math.exp(-((dist - 1.02) * 3.8) ** 2)
                    if dist < 0.94:
                        z -= (0.94 - dist) * 0.42

            out_dir = Vector((0.20 * (u - 0.35), math.sin(ang), max(0.18, math.cos(ang)))).normalized()
            disp = keel + ribs + lip
            p_out = Vector((x, y, z)) + out_dir * disp
            p_in = p_out - out_dir * thickness

            row_o.append(bm.verts.new(p_out))
            row_i.append(bm.verts.new(p_in))
        outer.append(row_o)
        inner.append(row_i)

    for iu in range(n_u - 1):
        for iv in range(n_v - 1):
            bm.faces.new((outer[iu][iv], outer[iu + 1][iv], outer[iu + 1][iv + 1], outer[iu][iv + 1]))
            bm.faces.new((inner[iu][iv], inner[iu][iv + 1], inner[iu + 1][iv + 1], inner[iu + 1][iv]))

    for iv in range(n_v - 1):
        bm.faces.new((outer[0][iv], outer[0][iv + 1], inner[0][iv + 1], inner[0][iv]))
        bm.faces.new((outer[-1][iv], inner[-1][iv], inner[-1][iv + 1], outer[-1][iv + 1]))
    for iu in range(n_u - 1):
        bm.faces.new((outer[iu][0], inner[iu][0], inner[iu + 1][0], outer[iu + 1][0]))
        bm.faces.new((outer[iu][-1], outer[iu + 1][-1], inner[iu + 1][-1], inner[iu][-1]))

    return bm

# ---------------------------------------------------------------------------
# 4. BUILD HIERARCHY & ANATOMY
# ---------------------------------------------------------------------------
Root = bpy.data.objects.new("Root", None)
scene.collection.objects.link(Root)

Body = bpy.data.objects.new("Body_Main", None)
scene.collection.objects.link(Body)
Body.parent = Root

# A. Deep Ribbed Organic Underbody / Belly (hangs low between FL and ML to match concept bulk!)
body_spine = [
    Vector((0.56, 0.0, 0.44)),
    Vector((0.32, 0.0, 0.50)),
    Vector((0.02, 0.0, 0.58)),
    Vector((-0.30, 0.0, 0.64)),
    Vector((-0.64, 0.0, 0.66)),
    Vector((-0.94, 0.0, 0.62)),
    Vector((-1.14, 0.0, 0.58)),
]
body_rx = [0.16, 0.28, 0.42, 0.48, 0.44, 0.32, 0.12]
body_ry = [0.16, 0.26, 0.36, 0.40, 0.36, 0.26, 0.12]
bm_core = make_loft_tube(body_spine, body_rx, body_ry, segs=22, flutes=12, flute_amp=0.06)
finalize_mesh("Underbody_Core", bm_core, MAT_CHITIN, Body,
              dark_col=(0.08, 0.05, 0.12), light_col=(0.38, 0.30, 0.44), edge_boost=0.85, split_angle_deg=55.0)

# Sculpted Lower Lateral Ribbed Armor Plates
for side in (1, -1):
    flank_specs = [
        ( 0.32, -0.02, 0.56, 0.60, 0.48, 0.15),
        (-0.04, -0.38, 0.62, 0.62, 0.54, 0.16),
        (-0.38, -0.74, 0.62, 0.58, 0.50, 0.15),
        (-0.72, -1.06, 0.56, 0.48, 0.38, 0.13),
    ]
    for fi, (xf, xb, zf, zb, yoff, rad) in enumerate(flank_specs):
        pts = [
            Vector((xf, side * (yoff - 0.02), zf)),
            Vector(((xf + xb) * 0.5, side * (yoff + 0.06), (zf + zb) * 0.5 + 0.02)),
            Vector((xb, side * (yoff - 0.01), zb - 0.02)),
        ]
        bm_fl = make_loft_tube(pts, [rad * 0.65, rad, rad * 0.72], [rad * 0.48, rad * 0.74, rad * 0.52],
                               segs=12, flutes=6, flute_amp=0.14, sharp_flutes=True)
        finalize_mesh(f"LowerFlank_{'L' if side>0 else 'R'}_{fi}", bm_fl, MAT_CHITIN, Body,
                      dark_col=(0.11, 0.07, 0.16), light_col=(0.96, 0.92, 1.0), edge_boost=1.60, split_angle_deg=35.0)

# B. Boldly Scalloped, Deeply Ribbed Overlapping Dorsal Carapace Plates
CRATER_CENTER = (-0.24, 0.0, 1.18)
crater_cut = (-0.24, 0.0, 0.34, 0.24)

plate_specs = [
    # (name, x_f, x_b, z_f, z_b, hwf, hwb, drop, thick, scallop, rib, keel, flare, cutout)
    ("Plate_0_Collar",      0.60,  0.34, 0.62, 0.86, 0.25, 0.35, 0.30, 0.066, 0.060, 0.042, 0.068, 0.082, None),
    ("Plate_1_Shoulder",    0.36,  0.04, 0.82, 1.09, 0.38, 0.49, 0.42, 0.076, 0.078, 0.050, 0.056, 0.104, crater_cut),
    ("Plate_2_CraterFront", 0.06, -0.30, 1.11, 1.25, 0.53, 0.59, 0.52, 0.080, 0.088, 0.054, 0.028, 0.112, crater_cut),
    ("Plate_3_CraterRear", -0.30, -0.66, 1.22, 1.19, 0.59, 0.56, 0.52, 0.080, 0.088, 0.054, 0.032, 0.112, crater_cut),
    ("Plate_4_Abdomen",    -0.66, -0.98, 1.14, 0.98, 0.53, 0.45, 0.44, 0.076, 0.076, 0.048, 0.052, 0.096, None),
    ("Plate_5_TailCap",    -0.98, -1.28, 0.92, 0.70, 0.41, 0.27, 0.30, 0.066, 0.052, 0.036, 0.054, 0.068, None),
]

for (pname, xf, xb, zf, zb, hwf, hwb, drop, th, sc, rb, kl, fl, cut) in plate_specs:
    bm_p = build_carapace_plate(xf, xb, zf, zb, hwf, hwb, drop, thickness=th,
                                rib_amp=rb * 1.9, keel_amp=kl, flare_out=fl * 1.25, crater_cutout=cut, scallop_amp=sc * 1.35)
    finalize_mesh(pname, bm_p, MAT_CHITIN, Body,
                  dark_col=(0.07, 0.04, 0.12), light_col=(0.86, 0.80, 0.94), edge_boost=1.50, uv_scale=1.5, split_angle_deg=30.0)

# C. Segmented organic vertical/diagonal magenta-pink glowing vents tucked between overlapping ribs
def plate_surface_point(spec, u, v, lift=0.0):
    (pname, xf, xb, zf, zb, hwf, hwb, drop, th, sc, rb, kl, fl, cut) = spec
    sc = sc * 1.35
    rb = rb * 1.9
    fl = fl * 1.25
    av = abs(v)
    scallop = sc * (0.5 + 0.5 * math.cos(v * 5 * math.pi)) * (u ** 1.15)
    x = xf + (xb - xf) * u - scallop - 0.14 * (av ** 1.55) * (0.25 + 0.75 * u)
    hw = hwf + (hwb - hwf) * u
    w_flare = 1.0 + 0.16 * (u ** 1.25)
    ang = v * (math.pi * 0.56)
    y = math.sin(ang) * hw * w_flare
    z = zf + (zb - zf) * u - (1.0 - math.cos(ang)) * drop * (0.86 + 0.20 * u)
    keel = kl * math.exp(-((av * 4.8) ** 2)) * (0.45 + 0.55 * math.sin(u * math.pi))
    rib_wave = abs(math.cos(v * 7 * math.pi))
    ribs = rb * (rib_wave ** 1.45 - 0.35) * (0.30 + 0.70 * math.sin(u * math.pi)) * (0.22 + 0.78 * av)
    lip = fl * (u ** 2.0) + 0.028 * math.exp(-(((u - 0.06) / 0.08) ** 2))
    if cut is not None:
        cx, cy, crx, cry = cut
        dist = math.sqrt(((x - cx) / crx) ** 2 + ((y - cy) / cry) ** 2)
        if dist < 1.38:
            z += 0.062 * math.exp(-((dist - 1.02) * 3.8) ** 2)
            if dist < 0.94:
                z -= (0.94 - dist) * 0.42
    out_dir = Vector((0.20 * (u - 0.35), math.sin(ang), max(0.18, math.cos(ang)))).normalized()
    return Vector((x, y, z)) + out_dir * (keel + ribs + lip + lift), out_dir

for pi, spec in enumerate(plate_specs):
    for side in (1, -1):
        pts = []
        rads = []
        n_s = 22
        for k in range(n_s):
            v = side * (0.06 + 0.90 * k / (n_s - 1))
            p, od = plate_surface_point(spec, 0.97, v, lift=0.004)
            pts.append(p)
            rads.append(0.013)
        bm_rg = make_loft_tube(pts, rads, [r * 0.55 for r in rads], segs=6)
        finalize_mesh(f"PlateLipRidge_{pi}_{'L' if side>0 else 'R'}", bm_rg, MAT_CHITIN, Body,
                      dark_col=(0.30, 0.26, 0.38), light_col=(1.0, 0.97, 1.0), edge_boost=1.9, split_angle_deg=28.0)

for pi, spec in enumerate(plate_specs):
    for side in (1, -1):
        for rj, vv in enumerate((0.20, 0.36, 0.52, 0.68, 0.84)):
            pts = []
            rads = []
            n_s = 7
            for k in range(n_s):
                u = 0.18 + 0.70 * k / (n_s - 1)
                p, od = plate_surface_point(spec, u, side * vv, lift=0.006)
                pts.append(p)
                rads.append(0.012 * (0.55 + 0.45 * math.sin((k / (n_s - 1)) * math.pi)))
            bm_rb = make_loft_tube(pts, rads, [r * 0.6 for r in rads], segs=6)
            finalize_mesh(f"PlateRib_{pi}_{'L' if side>0 else 'R'}_{rj}", bm_rb, MAT_CHITIN, Body,
                          dark_col=(0.10, 0.07, 0.15), light_col=(0.98, 0.94, 1.0), edge_boost=1.85, split_angle_deg=28.0)

vent_specs = [(1, 0.86), (2, 0.86), (3, 0.86), (4, 0.86)]
for idx, (pi, u0) in enumerate(vent_specs):
    spec = plate_specs[pi]
    for side in (1, -1):
        for vj, vv in enumerate((0.27, 0.43, 0.59, 0.75)):
            pts = []
            rads = []
            n_s = 5
            for k in range(n_s):
                t = k / (n_s - 1)
                u = u0 - 0.16 + 0.20 * t
                v = side * (vv + 0.035 * (t - 0.5))
                p, od = plate_surface_point(spec, u, v, lift=-0.004)
                pts.append(p)
                rads.append(0.0095 * (0.35 + 0.65 * math.sin(t * math.pi)))
            bm_f = make_loft_tube(pts, rads, segs=7)
            finalize_mesh(f"Bio_Vent_{idx}_{'L' if side>0 else 'R'}_{vj}", bm_f, MAT_FISSURE, Body, drybrush=False, split_angle_deg=None)

# D. Spined Dorsal Mortar Crater (Deep Sunken Luminous Pink Well + Organic Horn Crown)
Crater = bpy.data.objects.new("Crater_Assembly", None)
scene.collection.objects.link(Crater)
Crater.parent = Body
Crater.location = CRATER_CENTER
Crater.rotation_euler = (0.0, 0.24, 0.0)

bm_rim = bmesh.new()
n_maj = 36
n_min = 14
rx_maj, ry_maj = 0.28, 0.20
r_tube = 0.072
rings_rim = []
for i in range(n_maj):
    th = 2.0 * math.pi * i / n_maj
    cx_p = rx_maj * math.cos(th)
    cy_p = ry_maj * math.sin(th)
    rad_dir = Vector((math.cos(th), math.sin(th), 0.0)).normalized()
    ring = []
    lump = 1.0 + 0.22 * math.sin(th * 10.0) + 0.14 * math.cos(th * 6.0)
    for j in range(n_min):
        ph = 2.0 * math.pi * j / n_min
        rt = r_tube * lump * (1.0 + 0.15 * math.sin(ph * 3.0 + th * 5.0))
        p = Vector((cx_p, cy_p, -0.02)) + rad_dir * (math.cos(ph) * rt * 1.15) + Vector((0, 0, math.sin(ph) * rt * 0.76))
        ring.append(bm_rim.verts.new(p))
    rings_rim.append(ring)
for i in range(n_maj):
    inext = (i + 1) % n_maj
    for j in range(n_min):
        jnext = (j + 1) % n_min
        bm_rim.faces.new((rings_rim[i][j], rings_rim[inext][j], rings_rim[inext][jnext], rings_rim[i][jnext]))

finalize_mesh("Crater_FleshyRim", bm_rim, MAT_FLESH, Crater,
              dark_col=(0.16, 0.05, 0.18), light_col=(0.86, 0.44, 0.84), edge_boost=1.25, split_angle_deg=55.0)

bm_throat = bmesh.new()
uv_t = bm_throat.loops.layers.uv.new("UVMap")
n_ang = 32
n_rad = 8
throat_rings = []
for ir in range(n_rad):
    t = ir / (n_rad - 1)
    rr = 0.02 + 0.98 * t
    z_val = -0.20 + 0.18 * (t ** 1.50) + 0.010 * math.sin(t * 5.0 * math.pi)
    ring = []
    for ia in range(n_ang):
        ang = 2.0 * math.pi * ia / n_ang
        px = rx_maj * 0.90 * rr * math.cos(ang)
        py = ry_maj * 0.90 * rr * math.sin(ang)
        ring.append(bm_throat.verts.new((px, py, z_val)))
    throat_rings.append(ring)
center_v = bm_throat.verts.new((0.0, 0.0, -0.22))
for ia in range(n_ang):
    inext = (ia + 1) % n_ang
    f = bm_throat.faces.new((center_v, throat_rings[0][ia], throat_rings[0][inext]))
    for lp in f.loops:
        lp[uv_t].uv = (0.5, 0.5)
for ir in range(n_rad - 1):
    for ia in range(n_ang):
        inext = (ia + 1) % n_ang
        f = bm_throat.faces.new((throat_rings[ir][ia], throat_rings[ir + 1][ia], throat_rings[ir + 1][inext], throat_rings[ir][inext]))
        for lp in f.loops:
            co = lp.vert.co
            lp[uv_t].uv = (0.5 + co.x / (rx_maj * 1.8), 0.5 + co.y / (ry_maj * 1.8))

CraterThroat = finalize_mesh("Crater_Throat", bm_throat, MAT_CRATER, Crater, drybrush=False, split_angle_deg=None)

# Fierce curved bone-chitin horn crown around the dorsal mortar crater!
for side in (1, -1):
    spine_specs = [
        ( 0.28, 0.15, 0.18, 0.042, -0.04, 0.06, 0.03),
        ( 0.15, 0.23, 0.30, 0.054, -0.09, 0.11, 0.05),
        (-0.01, 0.27, 0.36, 0.058, -0.12, 0.14, 0.06),
        (-0.17, 0.26, 0.34, 0.054, -0.12, 0.13, 0.06),
        (-0.33, 0.23, 0.29, 0.048, -0.11, 0.10, 0.05),
        (-0.47, 0.18, 0.23, 0.042, -0.10, 0.07, 0.04),
        (-0.59, 0.12, 0.16, 0.034, -0.08, 0.05, 0.02),
    ]
    for si, (sx, sy, sh, brad, lback, cin, splay) in enumerate(spine_specs):
        pts = []
        rads = []
        for k in range(9):
            t = k / 8.0
            px = sx + lback * (t ** 1.65)
            py = side * (sy + splay * math.sin(t * math.pi) - cin * (t ** 2.0))
            pz = -0.05 + sh * 1.28 * t - 0.03 * (t ** 2.6)
            pts.append(Vector((px, py, pz)))
            rads.append(max(0.004, brad * ((1.0 - t) ** 0.90) * (1.35 if k == 0 else 1.0)))
        bm_sp = make_loft_tube(pts, rads, segs=12, flutes=6, flute_amp=0.14, sharp_flutes=True)
        finalize_mesh(f"Crater_Spine_{'L' if side>0 else 'R'}_{si}", bm_sp, MAT_BONE, Crater,
                      dark_col=(0.12, 0.08, 0.16), light_col=(0.94, 0.90, 0.96), edge_boost=1.45, split_angle_deg=42.0)

# E. Compact, Fierce Chevron-Plated Insectoid Head
Head = bpy.data.objects.new("Head_Assembly", None)
scene.collection.objects.link(Head)
Head.parent = Body
Head.location = (0.52, 0.0, 0.50)
Head.rotation_euler = (0.0, 0.34, 0.0)
Head.scale = (1.04, 1.04, 1.04)

bm_h1 = build_carapace_plate(0.26, -0.04, -0.05, 0.15, 0.12, 0.22, arch_drop=0.16,
                             thickness=0.042, n_u=8, n_v=18, scallop_amp=0.024, scallop_freq=4,
                             rib_amp=0.024, rib_freq=5, keel_amp=0.070, flare_out=0.034)
for v in bm_h1.verts:
    if v.co.x > 0.04:
        taper = max(0.14, 1.0 - (v.co.x - 0.04) * 2.7)
        v.co.y *= taper
finalize_mesh("Head_FrontShield", bm_h1, MAT_CHITIN, Head,
              dark_col=(0.10, 0.06, 0.15), light_col=(1.0, 0.98, 1.0), edge_boost=1.65, split_angle_deg=34.0)

bm_h2 = build_carapace_plate(0.05, -0.22, 0.08, 0.23, 0.21, 0.27, arch_drop=0.20,
                             thickness=0.046, n_u=8, n_v=18, scallop_amp=0.028, scallop_freq=4,
                             rib_amp=0.024, rib_freq=5, keel_amp=0.062, flare_out=0.040)
finalize_mesh("Head_RearCrest", bm_h2, MAT_CHITIN, Head,
              dark_col=(0.10, 0.06, 0.15), light_col=(1.0, 0.98, 1.0), edge_boost=1.65, split_angle_deg=34.0)

bm_hcore = make_loft_tube(
    [Vector((-0.14, 0, 0.02)), Vector((0.04, 0, -0.04)), Vector((0.17, 0, -0.07))],
    [0.15, 0.14, 0.07], [0.11, 0.10, 0.06], segs=14, flutes=6, flute_amp=0.06
)
finalize_mesh("Head_Core", bm_hcore, MAT_CHITIN, Head, dark_col=(0.08, 0.05, 0.12), light_col=(0.48, 0.42, 0.56))

for side in (1, -1):
    cpts = [Vector((0.02, side * 0.12, 0.00)), Vector((0.07, side * 0.22, -0.02)), Vector((0.01, side * 0.26, -0.05))]
    bm_ck = make_loft_tube(cpts, [0.046, 0.028, 0.005], segs=10, flutes=4, flute_amp=0.12, sharp_flutes=True)
    finalize_mesh(f"Head_CheekBlade_{'L' if side>0 else 'R'}", bm_ck, MAT_CHITIN, Head, edge_boost=1.55, split_angle_deg=36.0)

for side in (1, -1):
    eye_specs = [
        ((0.15, side * 0.088, -0.035), (0.016, 0.012, 0.011)),
        ((0.12, side * 0.125, -0.016), (0.010, 0.008, 0.008)),
        ((0.18, side * 0.058, -0.048), (0.010, 0.008, 0.008)),
    ]
    for ei, (epos, esc) in enumerate(eye_specs):
        bm_e = bmesh.new()
        bmesh.ops.create_icosphere(bm_e, subdivisions=2, radius=1.0)
        for v in bm_e.verts:
            v.co = Vector((v.co.x * esc[0], v.co.y * esc[1], v.co.z * esc[2])) + Vector(epos)
        finalize_mesh(f"Eye_{'L' if side>0 else 'R'}_{ei}", bm_e, MAT_EYE, Head, drybrush=False, split_angle_deg=None)

mandibles = []
for side in (1, -1):
    Mand = bpy.data.objects.new(f"Mandible_{'L' if side>0 else 'R'}", None)
    scene.collection.objects.link(Mand)
    Mand.parent = Head
    Mand.location = (0.11, side * 0.095, -0.075)
    mandibles.append(Mand)

    mpts = [
        Vector((0.00, 0.00, 0.00)),
        Vector((0.07, side * 0.052, -0.035)),
        Vector((0.14, side * 0.042, -0.080)),
        Vector((0.18, -side * 0.01, -0.105)),
        Vector((0.16, -side * 0.055, -0.105)),
    ]
    bm_m = make_loft_tube(mpts, [0.026, 0.021, 0.015, 0.009, 0.003], segs=10, flutes=4, flute_amp=0.12, sharp_flutes=True)
    finalize_mesh(f"MandibleOuter_{'L' if side>0 else 'R'}", bm_m, MAT_CHITIN, Mand,
                  dark_col=(0.10, 0.07, 0.16), light_col=(0.76, 0.70, 0.84), edge_boost=1.35, split_angle_deg=40.0)

    ipts = [
        Vector((0.03, -side * 0.028, -0.02)),
        Vector((0.09, -side * 0.028, -0.06)),
        Vector((0.12, -side * 0.055, -0.09)),
    ]
    bm_im = make_loft_tube(ipts, [0.016, 0.011, 0.004], segs=8)
    finalize_mesh(f"MandibleInner_{'L' if side>0 else 'R'}", bm_im, MAT_BONE, Mand,
                  dark_col=(0.14, 0.11, 0.20), light_col=(0.90, 0.86, 0.95))

# ---------------------------------------------------------------------------
# 5. 6 SCULPTED ARACHNID HEXAPOD LEGS (OUTWARD-SPLAYED SIEGE STANCE!)
# ---------------------------------------------------------------------------
leg_rigs = {}

# Precision-tuned outward siege brace:
# FL/FR: knee tucked slightly inward/lower (0.44, ±0.78, 0.58), foot splayed wider (0.50, ±1.14, 0.0) -> FR reaches far left!
# ML/MR: knee (-0.22, ±0.88, 0.64), foot (-0.34, ±1.16, 0.0)
# RL/RR: knee tightened (-0.84, ±0.70, 0.58), foot (-1.08, ±0.90, 0.0) -> kills green wing on right!
leg_specs = [
    ("FL",  1, 0, ( 0.34,  0.34, 0.46), ( 0.50,  0.66, 0.54), ( 0.60,  0.86, 0.0), 1.10, 1.02, 1.05),
    ("FR", -1, 0, ( 0.34, -0.34, 0.46), ( 0.50, -0.66, 0.54), ( 0.60, -0.86, 0.0), 1.10, 1.02, 1.05),
    ("ML",  1, 1, (-0.04,  0.42, 0.48), (-0.12,  0.80, 0.56), (-0.26,  1.08, 0.0), 1.16, 1.00, 1.05),
    ("MR", -1, 1, (-0.04, -0.42, 0.48), (-0.06, -0.80, 0.56), (-0.10, -1.08, 0.0), 1.16, 1.00, 1.05),
    ("RL",  1, 2, (-0.52,  0.36, 0.50), (-0.78,  0.70, 0.54), (-1.06,  0.92, 0.0), 1.04, 0.94, 1.02),
    ("RR", -1, 2, (-0.52, -0.36, 0.50), (-0.72, -0.70, 0.54), (-0.92, -0.92, 0.0), 1.04, 0.94, 1.02),
]

for (lname, side, idx, hp, kp, fp, fsc, ssc, csc) in leg_specs:
    v_hip = Vector(hp)
    v_knee = Vector(kp)
    v_foot = Vector(fp)

    HipNode = bpy.data.objects.new(f"Leg_{lname}_Hip", None)
    scene.collection.objects.link(HipNode)
    HipNode.parent = Root
    HipNode.location = v_hip

    k_loc = v_knee - v_hip
    fem_pts = [
        Vector((0, 0, 0)),
        k_loc * 0.25 + Vector((0, 0, 0.05)),
        k_loc * 0.58 + Vector((0, 0, 0.09)),
        k_loc * 0.84 + Vector((0, 0, 0.05)),
        k_loc,
    ]
    bm_fem = make_loft_tube(
        fem_pts,
        [0.092 * fsc, 0.114 * fsc, 0.108 * fsc, 0.092 * fsc, 0.082 * fsc],
        [0.082 * fsc, 0.102 * fsc, 0.098 * fsc, 0.088 * fsc, 0.078 * fsc],
        segs=12, flutes=6, flute_amp=0.14, sharp_flutes=True
    )
    finalize_mesh(f"Leg_{lname}_Femur", bm_fem, MAT_CHITIN, HipNode,
                  dark_col=(0.11, 0.07, 0.16), light_col=(1.0, 0.97, 1.0), edge_boost=1.60, split_angle_deg=35.0)

    cdir = k_loc.normalized()
    bm_hseam = make_loft_tube([cdir * 0.04, cdir * 0.09], [0.090 * fsc, 0.086 * fsc], segs=10)
    finalize_mesh(f"Leg_{lname}_HipGlow", bm_hseam, MAT_FISSURE, HipNode, drybrush=False, split_angle_deg=None)

    KneeNode = bpy.data.objects.new(f"Leg_{lname}_Knee", None)
    scene.collection.objects.link(KneeNode)
    KneeNode.parent = HipNode
    KneeNode.location = k_loc

    f_loc = v_foot - v_knee
    out_xy = Vector((f_loc.x, f_loc.y, 0.0))
    if out_xy.length < 1e-4:
        out_xy = Vector((0.0, side, 0.0))
    out_xy.normalize()
    side_xy = Vector((-out_xy.y, out_xy.x, 0.0))

    # Tall pointed spearhead knee shield + downward greave plate
    crest_pts = [
        out_xy * 0.05 + Vector((0, 0, -0.18 * ssc)),
        out_xy * 0.06 + Vector((0, 0, -0.04)),
        out_xy * 0.05 + Vector((0, 0, 0.12 * ssc)),
        out_xy * 0.02 + Vector((0, 0, 0.23 * ssc)),
        -out_xy * 0.02 + Vector((0, 0, 0.29 * ssc)),
    ]
    bm_crest = make_loft_tube(
        crest_pts,
        [0.062 * ssc, 0.100 * ssc, 0.084 * ssc, 0.042 * ssc, 0.008 * ssc],
        [0.052 * ssc, 0.088 * ssc, 0.068 * ssc, 0.032 * ssc, 0.006 * ssc],
        segs=10, flutes=5, flute_amp=0.16, sharp_flutes=True
    )
    finalize_mesh(f"Leg_{lname}_KneeCrest", bm_crest, MAT_CHITIN, KneeNode,
                  dark_col=(0.11, 0.07, 0.16), light_col=(1.0, 0.98, 1.0), edge_boost=1.65, split_angle_deg=34.0)

    # Crisp Glowing Magenta V-Crevice nestled on the outer front face of every knee!
    for k_side in (-1, 1):
        kg_pts = [
            out_xy * 0.130 + side_xy * (k_side * 0.042) + Vector((0, 0, 0.03)),
            out_xy * 0.142 + side_xy * (k_side * 0.017) + Vector((0, 0, -0.06)),
            out_xy * 0.130 + Vector((0, 0, -0.15)),
        ]
        bm_kg = make_loft_tube(kg_pts, [0.011 * ssc, 0.014 * ssc, 0.009 * ssc], segs=8)
        finalize_mesh(f"Leg_{lname}_KneeGlow_{k_side}", bm_kg, MAT_FISSURE, KneeNode, drybrush=False, split_angle_deg=None)

    # Sculpted Faceted Shin (with clean branching cyan-teal veins on lower shin!)
    ankle_pt = f_loc + Vector((0, 0, 0.075))
    shin_pts = [
        ankle_pt,
        f_loc * 0.76 + out_xy * 0.015,
        f_loc * 0.48 + out_xy * 0.045,
        f_loc * 0.20 + out_xy * 0.060,
        Vector((0, 0, 0.02)),
    ]
    bm_shin = make_loft_tube(
        shin_pts,
        [0.064 * ssc, 0.072 * ssc, 0.088 * ssc, 0.104 * ssc, 0.096 * ssc],
        [0.060 * ssc, 0.068 * ssc, 0.082 * ssc, 0.094 * ssc, 0.088 * ssc],
        segs=12, flutes=6, flute_amp=0.14, sharp_flutes=True, uv_v_from_t=True
    )
    finalize_mesh(f"Leg_{lname}_Shin", bm_shin, MAT_SHIN, KneeNode,
                  dark_col=(0.11, 0.07, 0.16), light_col=(1.0, 0.97, 1.0), edge_boost=1.60, split_angle_deg=35.0)

    # Sculpted Knuckled Foot + 3 Heavy Downward-Hooked Dark Bone Talons!
    claw_angles = [0.0, 0.72, -0.72]
    claw_lens = [0.22 * csc, 0.16 * csc, 0.16 * csc]
    claw_rads = [0.034 * csc, 0.026 * csc, 0.026 * csc]
    for ci, (ang_off, clen, crad) in enumerate(zip(claw_angles, claw_lens, claw_rads)):
        ca, sa = math.cos(ang_off), math.sin(ang_off)
        cdir_xy = Vector((out_xy.x * ca - out_xy.y * sa, out_xy.x * sa + out_xy.y * ca, 0.0)).normalized()
        kpts = [
            f_loc + Vector((0, 0, 0.125)),
            f_loc + cdir_xy * 0.055 + Vector((0, 0, 0.100)),
            f_loc + cdir_xy * 0.105 + Vector((0, 0, 0.070)),
        ]
        bm_kn = make_loft_tube(kpts, [crad * 1.15, crad * 1.18, crad * 0.95], segs=8, flutes=4, flute_amp=0.12, sharp_flutes=True)
        finalize_mesh(f"Leg_{lname}_Knuckle_{ci}", bm_kn, MAT_CHITIN, KneeNode,
                      dark_col=(0.11, 0.07, 0.16), light_col=(0.98, 0.95, 1.0), edge_boost=1.55, split_angle_deg=35.0)
        cpts = [
            f_loc + cdir_xy * 0.075 + Vector((0, 0, 0.085)),
            f_loc + cdir_xy * (clen * 0.56) + Vector((0, 0, 0.068)),
            f_loc + cdir_xy * (clen * 0.86) + Vector((0, 0, 0.026)),
            f_loc + cdir_xy * clen + Vector((0, 0, 0.004)),
        ]
        bm_cl = make_loft_tube(cpts, [crad, crad * 0.82, crad * 0.44, 0.005], segs=10, flutes=4, flute_amp=0.10, sharp_flutes=True)
        finalize_mesh(f"Leg_{lname}_Claw_{ci}", bm_cl, MAT_CHITIN, KneeNode,
                      dark_col=(0.05, 0.04, 0.07), light_col=(0.42, 0.38, 0.46), edge_boost=1.40, split_angle_deg=40.0)

    # Sculpted chitin ridge armor plates riding the outer faces of femur and shin
    fem_dir = k_loc.normalized()
    fem_side = Vector((-fem_dir.y, fem_dir.x, 0.0))
    if fem_side.length < 1e-4:
        fem_side = Vector((1, 0, 0))
    fem_side.normalize()
    if fem_side.y * side < 0:
        fem_side = -fem_side
    fem_up = fem_side.cross(fem_dir).normalized()
    if fem_up.z < 0:
        fem_up = -fem_up
    for pi, (t0, t1, wsc) in enumerate(((0.18, 0.52, 1.0), (0.50, 0.86, 0.92))):
        base = k_loc * ((t0 + t1) * 0.5) + Vector((0, 0, 0.07))
        half_len = k_loc.length * (t1 - t0) * 0.5
        nrm = (fem_up * 0.8 + fem_side * 0.6).normalized()
        c0 = base + nrm * (0.085 * fsc)
        ppts = [c0 - fem_dir * half_len, c0 + nrm * 0.012, c0 + fem_dir * half_len * 0.9 - nrm * 0.01]
        bm_pl = make_loft_tube(ppts, [0.030, 0.070 * wsc, 0.040], [0.012, 0.022, 0.014], segs=8, flutes=4, flute_amp=0.18, sharp_flutes=True)
        finalize_mesh(f"Leg_{lname}_FemurPlate_{pi}", bm_pl, MAT_CHITIN, HipNode,
                      dark_col=(0.10, 0.07, 0.15), light_col=(1.0, 0.96, 1.0), edge_boost=1.8, split_angle_deg=30.0)
    # bony knee knuckle
    bm_kn2 = bmesh.new()
    bmesh.ops.create_icosphere(bm_kn2, subdivisions=2, radius=1.0)
    kc = out_xy * 0.07 + Vector((0, 0, 0.06))
    for v in bm_kn2.verts:
        v.co = Vector((v.co.x * 0.075, v.co.y * 0.075, v.co.z * 0.060)) + kc
    finalize_mesh(f"Leg_{lname}_KneeKnuckle", bm_kn2, MAT_CHITIN, KneeNode,
                  dark_col=(0.07, 0.05, 0.11), light_col=(0.95, 0.90, 1.0), edge_boost=1.7, split_angle_deg=32.0)
    # shin ridge plates
    for pi, tt in enumerate((0.62, 0.36)):
        c0 = f_loc * tt + out_xy * 0.085
        sdir = (f_loc - Vector((0, 0, 0))).normalized()
        ppts = [c0 - sdir * 0.09, c0 + out_xy * 0.012, c0 + sdir * 0.08]
        bm_sp2 = make_loft_tube(ppts, [0.030, 0.062, 0.034], [0.012, 0.020, 0.012], segs=8, flutes=4, flute_amp=0.18, sharp_flutes=True)
        finalize_mesh(f"Leg_{lname}_ShinPlate_{pi}", bm_sp2, MAT_CHITIN, KneeNode,
                      dark_col=(0.10, 0.07, 0.15), light_col=(1.0, 0.96, 1.0), edge_boost=1.8, split_angle_deg=30.0)
    # dark magenta-violet glowing crevice veins along the upper leg seams
    for vi, off in enumerate((-0.045, 0.045)):
        vpts = []
        vrads = []
        for k in range(6):
            t = 0.22 + 0.62 * k / 5.0
            wob = 0.012 * math.sin(k * 2.1 + vi)
            vpts.append(k_loc * t + fem_up * (0.075 * fsc) + fem_side * (off + wob) + Vector((0, 0, 0.02)))
            vrads.append(0.0075 * (0.6 + 0.4 * math.sin(k / 5.0 * math.pi)))
        bm_v = make_loft_tube(vpts, vrads, segs=6)
        finalize_mesh(f"Leg_{lname}_FemurVein_{vi}", bm_v, MAT_VEIN, HipNode, drybrush=False, split_angle_deg=None)
    sv = []
    sr = []
    for k in range(6):
        t = 0.30 + 0.55 * k / 5.0
        sv.append(f_loc * t + out_xy * 0.07 + side_xy * (0.03 * math.sin(k * 1.7)))
        sr.append(0.007 * (0.6 + 0.4 * math.sin(k / 5.0 * math.pi)))
    bm_sv = make_loft_tube(sv, sr, segs=6)
    finalize_mesh(f"Leg_{lname}_ShinVein", bm_sv, MAT_VEIN, KneeNode, drybrush=False, split_angle_deg=None)

    leg_rigs[lname] = {"hip": HipNode, "knee": KneeNode, "side": side, "idx": idx}

# ---------------------------------------------------------------------------
# 6. EXACT GROUNDING (Z-min == 0.0000 -> glTF Y-min == 0.0000)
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
print(f"Grounded Root.location.z = {Root.location.z:.5f} (was min_z={min_z:.5f})")

# ---------------------------------------------------------------------------
# 7. BAKE REAL 2K CYCLES AO ONTO TEXCOORD_1 (UVMap_AO)
# ---------------------------------------------------------------------------
if not NO_BAKE:
    AO_SIZE = 2048
    ao_path = os.path.join(TEX_DIR, "baked_ao_2k.png")
    emissive_mats = {MAT_FISSURE, MAT_CRATER, MAT_EYE}
    ao_meshes = [o for o in bpy.data.objects if o.type == 'MESH' and o.data.materials and o.data.materials[0] not in emissive_mats]

    ao_img = bpy.data.images.new("Baked_AO", width=AO_SIZE, height=AO_SIZE, alpha=False)
    ao_img.colorspace_settings.name = 'Non-Color'

    for o in ao_meshes:
        if "UVMap_AO" not in o.data.uv_layers:
            o.data.uv_layers.new(name="UVMap_AO")
        o.data.uv_layers.active = o.data.uv_layers["UVMap_AO"]

    bpy.ops.object.select_all(action='DESELECT')
    for o in ao_meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = ao_meshes[0]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.008)
    bpy.ops.object.mode_set(mode='OBJECT')

    bake_mats = list({o.data.materials[0] for o in ao_meshes})
    bake_nodes = []
    for mat in bake_mats:
        nt = mat.node_tree
        bnode = nt.nodes.new("ShaderNodeTexImage")
        bnode.image = ao_img
        nt.nodes.active = bnode
        bake_nodes.append((mat, bnode))

    if not scene.world:
        scene.world = bpy.data.worlds.new("World")
    scene.world.light_settings.distance = 0.45
    scene.render.bake.margin = 4
    print(f"Baking {AO_SIZE}x{AO_SIZE} Cycles AO ({scene.cycles.samples} samples) across {len(ao_meshes)} meshes...")
    bpy.ops.object.bake(type='AO')
    ao_img.filepath_raw = ao_path
    ao_img.file_format = 'PNG'
    ao_img.save()

    im_ao = Image.open(ao_path).convert("L")
    arr_ao = np.array(im_ao, dtype=np.float32) / 255.0
    arr_ao = np.clip(np.power(arr_ao, 1.32) * 0.88 + 0.12, 0.12, 1.0)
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
# 8. ANIMATIONS: Idle, Walk (Hexapod Tripod Gait), Attack (Hunkered Mortar Fire)
# ---------------------------------------------------------------------------
def kf(obj, data_path, frame):
    if not obj.animation_data:
        obj.animation_data_create()
    if not obj.animation_data.action:
        obj.animation_data.action = bpy.data.actions.new(name="tmp")
    obj.keyframe_insert(data_path=data_path, frame=frame)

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
        strip.extrapolation = 'NOTHING'
        obj.animation_data.action = None

body_z0 = Body.location.z
head_rot0 = Head.rotation_euler.copy()

def idle_pose(t, f):
    s = math.sin(2 * math.pi * t)
    s2 = math.sin(4 * math.pi * t)
    Body.location.z = body_z0 + 0.016 * s
    Body.rotation_euler = (0.0, 0.015 * s, 0.0)
    Crater.scale = (1.0 + 0.035 * s, 1.0 + 0.035 * s, 1.0 + 0.055 * s)
    Head.rotation_euler = (head_rot0.x, head_rot0.y + 0.025 * s, 0.02 * s2)
    mandibles[0].rotation_euler = (0.0, 0.0, 0.07 * s)
    mandibles[1].rotation_euler = (0.0, 0.0, -0.07 * s)
    kf(Body, "location", f); kf(Body, "rotation_euler", f)
    kf(Crater, "scale", f); kf(Head, "rotation_euler", f)
    kf(mandibles[0], "rotation_euler", f); kf(mandibles[1], "rotation_euler", f)
    return [Body, Crater, Head, mandibles[0], mandibles[1]]

def walk_pose(t, f):
    ph = 2 * math.pi * t
    Body.location.z = body_z0 + 0.018 * abs(math.sin(ph))
    Body.rotation_euler = (0.022 * math.sin(ph), 0.018 * math.cos(2 * ph), 0.025 * math.sin(ph))
    kf(Body, "location", f); kf(Body, "rotation_euler", f)
    objs = [Body]
    tripod_a = {"FL", "MR", "RL"}
    for lname, rig in leg_rigs.items():
        p = ph if lname in tripod_a else ph + math.pi
        swing = math.sin(p)
        lift = max(0.0, math.cos(p))
        side = rig["side"]
        rig["hip"].rotation_euler = (-side * 0.14 * lift, 0.0, side * 0.18 * swing)
        rig["knee"].rotation_euler = (side * 0.18 * lift, 0.0, 0.0)
        kf(rig["hip"], "rotation_euler", f)
        kf(rig["knee"], "rotation_euler", f)
        objs.extend([rig["hip"], rig["knee"]])
    return objs

def attack_pose(t, f):
    if t < 0.35:
        u = t / 0.35
        crouch = -0.08 * math.sin(u * math.pi * 0.5)
        pitch = -0.05 * u
        swell = 1.0 + 0.14 * u
    elif t < 0.52:
        u = (t - 0.35) / 0.17
        crouch = -0.08 - 0.07 * math.sin(u * math.pi)
        pitch = -0.05 + 0.11 * math.sin(u * math.pi)
        swell = 1.14 + 0.16 * math.sin(u * math.pi)
    else:
        u = (t - 0.52) / 0.48
        crouch = -0.08 * (1.0 - u)
        pitch = -0.05 * (1.0 - u)
        swell = 1.14 - 0.14 * u

    Body.location.z = body_z0 + crouch
    Body.rotation_euler = (0.0, pitch, 0.0)
    Crater.scale = (swell, swell, 1.0 + (swell - 1.0) * 1.4)
    Head.rotation_euler = (head_rot0.x, head_rot0.y - pitch * 0.8, 0.0)
    mandibles[0].rotation_euler = (0.0, 0.0, 0.20 * (swell - 1.0) * 4.0)
    mandibles[1].rotation_euler = (0.0, 0.0, -0.20 * (swell - 1.0) * 4.0)
    kf(Body, "location", f); kf(Body, "rotation_euler", f)
    kf(Crater, "scale", f); kf(Head, "rotation_euler", f)
    kf(mandibles[0], "rotation_euler", f); kf(mandibles[1], "rotation_euler", f)
    return [Body, Crater, Head, mandibles[0], mandibles[1]]

make_clip("Idle", 49, idle_pose)
make_clip("Walk", 33, walk_pose)
make_clip("Attack", 25, attack_pose)

Body.location.z = body_z0
Body.rotation_euler = (0, 0, 0)
Crater.scale = (1, 1, 1)
Head.rotation_euler = head_rot0
mandibles[0].rotation_euler = (0, 0, 0)
mandibles[1].rotation_euler = (0, 0, 0)
for rig in leg_rigs.values():
    rig["hip"].rotation_euler = (0, 0, 0)
    rig["knee"].rotation_euler = (0, 0, 0)
bpy.context.view_layer.update()

# ---------------------------------------------------------------------------
# 9. EXPORT GLB
# ---------------------------------------------------------------------------
scene.frame_set(0)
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
