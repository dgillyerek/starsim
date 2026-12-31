import bpy, bmesh, math, os, sys, random
import numpy as np
from mathutils import Vector, Matrix
from PIL import Image, ImageDraw, ImageFilter

argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb = argv[0], argv[1]

tex_dir = "/tmp/obelisk_v11_tex"
os.makedirs(tex_dir, exist_ok=True)

def make_obsidian_textures():
    S = 1024
    rng = np.random.default_rng(42)
    noise = rng.normal(0, 1.0, (S, S)).astype(np.float32)
    im_n = Image.fromarray(np.clip((noise * 10 + 128), 0, 255).astype(np.uint8))
    im_n = im_n.filter(ImageFilter.GaussianBlur(radius=1.5))
    n = (np.array(im_n, dtype=np.float32) - 128.0) / 128.0

    r = np.clip(38 + n * 5, 26, 52)
    g = np.clip(45 + n * 6, 32, 60)
    b = np.clip(56 + n * 7, 40, 74)
    albedo = np.stack([r, g, b], axis=-1).astype(np.uint8)
    im_a = Image.fromarray(albedo)
    draw_a = ImageDraw.Draw(im_a)

    rough = np.clip(104 + n * 14, 78, 140).astype(np.uint8)
    im_r = Image.fromarray(rough)
    draw_r = ImageDraw.Draw(im_r)

    height = np.clip(128 + n * 8, 100, 155).astype(np.uint8)
    im_h = Image.fromarray(height)
    draw_h = ImageDraw.Draw(im_h)

    for y in range(128, S, 256):
        draw_a.line([(0, y), (S, y)], fill=(25, 30, 39), width=2)
        draw_r.line([(0, y), (S, y)], fill=165, width=2)
        draw_h.line([(0, y), (S, y)], fill=68, width=2)
    for x in range(192, S, 384):
        draw_a.line([(x, 0), (x, S)], fill=(25, 30, 39), width=2)
        draw_h.line([(x, 0), (x, S)], fill=68, width=2)
    for k in range(-1, 4):
        x0 = k * 320
        draw_a.line([(x0, 0), (x0 + 140, 140), (x0 + 140, 512), (x0 + 40, 612), (x0 + 40, S)], fill=(27, 33, 43), width=2)
        draw_h.line([(x0, 0), (x0 + 140, 140), (x0 + 140, 512), (x0 + 40, 612), (x0 + 40, S)], fill=74, width=2)

    a_path = os.path.join(tex_dir, "obsidian_albedo.png")
    r_path = os.path.join(tex_dir, "obsidian_rough.png")
    h_path = os.path.join(tex_dir, "obsidian_bump.png")
    im_a.save(a_path); im_r.save(r_path); im_h.save(h_path)
    return a_path, r_path, h_path

def make_gold_textures():
    S = 512
    rng = np.random.default_rng(7)
    streak = rng.normal(0, 1.0, (S, 32)).astype(np.float32)
    im_s = Image.fromarray(np.clip(streak * 18 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR)
    s = (np.array(im_s, dtype=np.float32) - 128.0) / 128.0
    # Warm antique brushed champagne-bronze
    r = np.clip(154 + s * 10, 122, 178)
    g = np.clip(130 + s * 9, 102, 154)
    b = np.clip(88 + s * 7, 66, 110)
    albedo = np.stack([r, g, b], axis=-1).astype(np.uint8)
    rough = np.clip(96 + s * 16, 66, 132).astype(np.uint8)
    a_path = os.path.join(tex_dir, "gold_albedo.png")
    r_path = os.path.join(tex_dir, "gold_rough.png")
    Image.fromarray(albedo).save(a_path); Image.fromarray(rough).save(r_path)
    return a_path, r_path

def make_crystal_textures():
    S = 1024
    y = np.linspace(0.0, 1.0, S, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, S, dtype=np.float32)[None, :]
    # Electric cyan crystal with bright icy-cyan vertical core (never clips to flat white)
    core_v = np.exp(-((y - 0.50) / 0.24) ** 2)
    facet_stripe = 0.5 + 0.5 * np.cos(x * 12.0 * math.pi)
    rng = np.random.default_rng(13)
    cracks = rng.normal(0, 1.0, (256, 256)).astype(np.float32)
    cracks_im = Image.fromarray(np.clip(cracks * 28 + 128, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=2.0)).resize((S, S), Image.BILINEAR)
    c_n = (np.array(cracks_im, dtype=np.float32) - 128.0) / 128.0
    hot = np.clip(0.18 + 0.58 * core_v + 0.16 * facet_stripe + 0.08 * c_n, 0.0, 1.0)
    r = np.clip(18 + 155 * (hot ** 1.85), 0, 225)
    g = np.clip(138 + 108 * (hot ** 1.15), 0, 248)
    b = np.clip(225 + 30 * hot, 0, 255)
    albedo = np.stack([r, g, b], axis=-1).astype(np.uint8)
    a_path = os.path.join(tex_dir, "crystal_albedo.png")
    Image.fromarray(albedo).save(a_path)
    return a_path

obs_a, obs_r, obs_h = make_obsidian_textures()
gold_a, gold_r = make_gold_textures()
crys_a = make_crystal_textures()

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)

def load_img(path, colorspace='sRGB'):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = colorspace
    img.pack()
    return img

def make_mat_obsidian():
    mat = bpy.data.materials.new("Axiom_Obsidian_V11")
    mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.28
    ta = nt.nodes.new("ShaderNodeTexImage"); ta.image = load_img(obs_a, 'sRGB')
    tr = nt.nodes.new("ShaderNodeTexImage"); tr.image = load_img(obs_r, 'Non-Color')
    th = nt.nodes.new("ShaderNodeTexImage"); th.image = load_img(obs_h, 'Non-Color')
    bump = nt.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.28; bump.inputs["Distance"].default_value = 0.008
    nt.links.new(ta.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tr.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(th.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat

def make_mat_gold():
    mat = bpy.data.materials.new("Axiom_Gold_V11")
    mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.80
    ta = nt.nodes.new("ShaderNodeTexImage"); ta.image = load_img(gold_a, 'sRGB')
    tr = nt.nodes.new("ShaderNodeTexImage"); tr.image = load_img(gold_r, 'Non-Color')
    nt.links.new(ta.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tr.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat

def make_mat_dark_core():
    mat = bpy.data.materials.new("Axiom_DarkCore_V11")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.07, 0.09, 0.12, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.42
    bsdf.inputs["Roughness"].default_value = 0.46
    return mat

def make_mat_cyan_emissive(name, color, strength):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.02
    bsdf.inputs["Roughness"].default_value = 0.18
    bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat

def make_mat_crystal():
    mat = bpy.data.materials.new("Axiom_Crystal_V11")
    mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.04
    bsdf.inputs["Roughness"].default_value = 0.15
    bsdf.inputs["Emission Strength"].default_value = 0.92
    tc = nt.nodes.new("ShaderNodeTexImage"); tc.image = load_img(crys_a, 'sRGB')
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat

mat_obs = make_mat_obsidian()
mat_gold = make_mat_gold()
mat_core = make_mat_dark_core()
mat_cyan_inlay = make_mat_cyan_emissive("Axiom_CyanInlay_V11", (0.10, 0.68, 0.98), 0.95)
mat_cyan_orb = make_mat_cyan_emissive("Axiom_CyanOrb_V11", (0.20, 0.80, 1.0), 1.15)
mat_cyan_arc = make_mat_cyan_emissive("Axiom_CyanArc_V11", (0.24, 0.84, 1.0), 1.45)
mat_crystal = make_mat_crystal()

def assign_box_uv(bm, scale=0.85):
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            u, v = (co.x*scale, co.y*scale) if (az>=ax and az>=ay) else ((co.y*scale, co.z*scale) if (ax>=ay and ax>=az) else (co.x*scale, co.z*scale))
            loop[uv_layer].uv = (u, v)

def replace_mesh_data(obj_name, bm, materials):
    obj = bpy.data.objects.get(obj_name)
    me = bpy.data.meshes.new(obj_name + "_V11Data")
    for m in materials: me.materials.append(m)
    bm.normal_update(); bm.to_mesh(me); bm.free()
    old_me = obj.data; obj.data = me
    if old_me and old_me.users == 0: bpy.data.meshes.remove(old_me)
    return obj

H = 2.126

def add_lofted_prism(bm, sections, mat_idx, cap_ends=True):
    rings = [[bm.verts.new((x, y, z)) for (x, y) in pts] for (z, pts) in sections]
    n = len(rings[0])
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for j in range(n):
            j2 = (j + 1) % n
            bm.faces.new((r0[j], r0[j2], r1[j2], r1[j])).material_index = mat_idx
    if cap_ends:
        bm.faces.new(list(reversed(rings[0]))).material_index = mat_idx
        bm.faces.new(rings[-1]).material_index = mat_idx

def hex_blade_pts(r_in, r_out, half_w_in, half_w_mid, half_w_out):
    r_mid = r_in + 0.50 * (r_out - r_in)
    return [
        (r_in,  -half_w_in),
        (r_mid, -half_w_mid),
        (r_out, -half_w_out),
        (r_out, +half_w_out),
        (r_mid, +half_w_mid),
        (r_in,  +half_w_in),
    ]

def add_strut_3d(bm, p0, p1, half_w, half_t, mat_idx):
    v0, v1 = Vector(p0), Vector(p1)
    d = v1 - v0
    if d.length < 1e-5: return
    u = d.normalized()
    ref = Vector((0, 1, 0)) if abs(u.y) < 0.85 else Vector((1, 0, 0))
    n = u.cross(ref).normalized()
    side = n.cross(u).normalized()
    c = [
        v0 - n*half_t - side*half_w, v0 + n*half_t - side*half_w,
        v0 + n*half_t + side*half_w, v0 - n*half_t + side*half_w,
        v1 - n*half_t - side*half_w, v1 + n*half_t - side*half_w,
        v1 + n*half_t + side*half_w, v1 - n*half_t + side*half_w,
    ]
    vs = [bm.verts.new(p) for p in c]
    for fidx in [(0,3,2,1), (4,5,6,7), (0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7)]:
        bm.faces.new([vs[k] for k in fidx]).material_index = mat_idx

def build_pylon_bm():
    bm = bmesh.new()
    # Materials: 0=obsidian, 1=gold, 2=dark_core, 3=cyan_inlay

    # --- A. Lower Prong (sleeker, sharper taper matching concept) ---
    lower_secs = [
        (0.000 * H, hex_blade_pts(0.118, 0.146, 0.007, 0.011, 0.005)),
        (0.085 * H, hex_blade_pts(0.136, 0.212, 0.015, 0.025, 0.011)),
        (0.185 * H, hex_blade_pts(0.168, 0.322, 0.028, 0.048, 0.022)),
        (0.258 * H, hex_blade_pts(0.196, 0.422, 0.042, 0.068, 0.032)),
        (0.288 * H, hex_blade_pts(0.208, 0.452, 0.046, 0.074, 0.036)),
        (0.308 * H, hex_blade_pts(0.218, 0.405, 0.040, 0.062, 0.028)),
    ]
    add_lofted_prism(bm, lower_secs, mat_idx=0)

    for sgn in (-1.0, 1.0):
        add_strut_3d(bm, (0.145, sgn * 0.009, 0.006*H), (0.448, sgn * 0.036, 0.280*H), half_w=0.014, half_t=0.013, mat_idx=1)
        add_strut_3d(bm, (0.448, sgn * 0.036, 0.280*H), (0.390, sgn * 0.032, 0.308*H), half_w=0.014, half_t=0.013, mat_idx=1)
        add_strut_3d(bm, (0.128, sgn * 0.010, 0.008*H), (0.204, sgn * 0.044, 0.278*H), half_w=0.011, half_t=0.010, mat_idx=1)
        add_strut_3d(bm, (0.278, sgn * 0.066, 0.236*H), (0.380, sgn * 0.058, 0.205*H), half_w=0.0045, half_t=0.0045, mat_idx=3)
        add_strut_3d(bm, (0.278, sgn * 0.066, 0.236*H), (0.210, sgn * 0.036, 0.105*H), half_w=0.0045, half_t=0.0045, mat_idx=3)
    add_strut_3d(bm, (0.272, 0, 0.105*H), (0.398, 0, 0.228*H), half_w=0.008, half_t=0.008, mat_idx=3)

    # --- B. Recessed Waist Joint ---
    waist_secs = [
        (0.296 * H, hex_blade_pts(0.216, 0.365, 0.032, 0.050, 0.024)),
        (0.320 * H, hex_blade_pts(0.212, 0.338, 0.030, 0.046, 0.022)),
        (0.344 * H, hex_blade_pts(0.216, 0.378, 0.034, 0.054, 0.026)),
    ]
    add_lofted_prism(bm, waist_secs, mat_idx=2)

    # --- C. Upper Main Blade ---
    upper_secs = [
        (0.326 * H, hex_blade_pts(0.202, 0.432, 0.044, 0.072, 0.034)),
        (0.354 * H, hex_blade_pts(0.212, 0.478, 0.048, 0.082, 0.040)),
        (0.435 * H, hex_blade_pts(0.208, 0.450, 0.046, 0.078, 0.038)),
        (0.555 * H, hex_blade_pts(0.200, 0.410, 0.042, 0.072, 0.034)),
        (0.680 * H, hex_blade_pts(0.192, 0.368, 0.038, 0.064, 0.030)),
        (0.790 * H, hex_blade_pts(0.184, 0.332, 0.034, 0.056, 0.026)),
        (0.855 * H, hex_blade_pts(0.180, 0.310, 0.032, 0.052, 0.024)),
        (0.940 * H, hex_blade_pts(0.176, 0.274, 0.028, 0.044, 0.020)),
        (0.992 * H, hex_blade_pts(0.172, 0.226, 0.022, 0.034, 0.015)),
        (1.000 * H, hex_blade_pts(0.172, 0.204, 0.018, 0.026, 0.012)),
    ]
    add_lofted_prism(bm, upper_secs, mat_idx=0)

    for sgn in (-1.0, 1.0):
        add_strut_3d(bm, (0.382, sgn * 0.034, 0.328*H), (0.482, sgn * 0.040, 0.356*H), half_w=0.015, half_t=0.014, mat_idx=1)
        add_strut_3d(bm, (0.482, sgn * 0.040, 0.356*H), (0.366, sgn * 0.034, 0.720*H), half_w=0.014, half_t=0.013, mat_idx=1)
        add_strut_3d(bm, (0.206, sgn * 0.042, 0.345*H), (0.184, sgn * 0.034, 0.765*H), half_w=0.012, half_t=0.011, mat_idx=1)
        add_strut_3d(bm, (0.380, sgn * 0.078, 0.372*H), (0.278, sgn * 0.074, 0.468*H), half_w=0.010, half_t=0.010, mat_idx=1)
        add_strut_3d(bm, (0.278, sgn * 0.074, 0.468*H), (0.248, sgn * 0.062, 0.680*H), half_w=0.010, half_t=0.010, mat_idx=1)
        add_strut_3d(bm, (0.172, sgn * 0.026, 0.840*H), (0.170, sgn * 0.018, 0.995*H), half_w=0.009, half_t=0.010, mat_idx=1)
        add_strut_3d(bm, (0.278, sgn * 0.022, 0.935*H), (0.206, sgn * 0.014, 0.997*H), half_w=0.010, half_t=0.011, mat_idx=1)
        add_strut_3d(bm, (0.382, sgn * 0.074, 0.435*H), (0.335, sgn * 0.064, 0.655*H), half_w=0.0045, half_t=0.0045, mat_idx=3)
        add_strut_3d(bm, (0.312, sgn * 0.058, 0.720*H), (0.238, sgn * 0.052, 0.785*H), half_w=0.0045, half_t=0.0045, mat_idx=3)
        add_strut_3d(bm, (0.245, sgn * 0.048, 0.855*H), (0.226, sgn * 0.042, 0.945*H), half_w=0.0045, half_t=0.0045, mat_idx=3)
        add_strut_3d(bm, (0.456, sgn * 0.020, 0.385*H), (0.376, sgn * 0.016, 0.680*H), half_w=0.005, half_t=0.005, mat_idx=3)

    add_strut_3d(bm, (0.402, 0, 0.668*H), (0.388, 0, 0.708*H), half_w=0.032, half_t=0.012, mat_idx=1)
    add_strut_3d(bm, (0.198, 0, 0.375*H), (0.180, 0, 0.710*H), half_w=0.012, half_t=0.008, mat_idx=3)
    add_strut_3d(bm, (0.458, 0, 0.415*H), (0.386, 0, 0.655*H), half_w=0.008, half_t=0.007, mat_idx=3)
    add_strut_3d(bm, (0.362, 0, 0.720*H), (0.334, 0, 0.795*H), half_w=0.007, half_t=0.007, mat_idx=3)

    assign_box_uv(bm, scale=0.85)
    return bm

pylon_mats = [mat_obs, mat_gold, mat_core, mat_cyan_inlay]
replace_mesh_data("Pylon_0_Mesh", build_pylon_bm(), pylon_mats)
replace_mesh_data("Pylon_1_Mesh", build_pylon_bm(), pylon_mats)
replace_mesh_data("Pylon_2_Mesh", build_pylon_bm(), pylon_mats)

def build_crystal_bm():
    bm = bmesh.new()
    R = 0.114
    z_bot_tip = -0.515
    z_bot_sh  = -0.360
    z_top_sh  = +0.360
    z_top_tip = +0.515
    def hex_bevel_pts(rad, bevel_frac=0.06):
        pts = []
        for k in range(6):
            a = math.radians(k * 60.0 + 30.0)
            da = math.radians(bevel_frac * 60.0)
            pts.append((rad * math.cos(a - da), rad * math.sin(a - da)))
            pts.append((rad * math.cos(a + da), rad * math.sin(a + da)))
        return pts

    r_bot = [bm.verts.new((x, y, z_bot_sh)) for (x, y) in hex_bevel_pts(R)]
    r_mid = [bm.verts.new((x, y, 0.0))      for (x, y) in hex_bevel_pts(R * 1.03)]
    r_top = [bm.verts.new((x, y, z_top_sh)) for (x, y) in hex_bevel_pts(R)]
    v_btip = bm.verts.new((0.0, 0.0, z_bot_tip))
    v_ttip = bm.verts.new((0.0, 0.0, z_top_tip))

    n = len(r_bot)
    for j in range(n):
        j2 = (j + 1) % n
        bm.faces.new((r_bot[j], r_bot[j2], r_mid[j2], r_mid[j])).material_index = 0
        bm.faces.new((r_mid[j], r_mid[j2], r_top[j2], r_top[j])).material_index = 0
        bm.faces.new((v_btip, r_bot[j2], r_bot[j])).material_index = 0
        bm.faces.new((r_top[j], r_top[j2], v_ttip)).material_index = 0

    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        for loop in f.loops:
            co = loop.vert.co
            u = (math.atan2(co.y, co.x) / (2.0 * math.pi)) % 1.0
            v = (co.z - z_bot_tip) / (z_top_tip - z_bot_tip)
            loop[uv_layer].uv = (u, v)
    return bm

replace_mesh_data("Prism_Crystal_Mesh", build_crystal_bm(), [mat_crystal])

def build_halo_bm():
    bm = bmesh.new()
    segs = 72
    R_in, R_out = 0.348, 0.436
    H_half = 0.044
    prof = [
        (R_in,          -H_half * 0.85),
        (R_in + 0.012,  -H_half),
        (R_out - 0.012, -H_half),
        (R_out,         -H_half * 0.70),
        (R_out - 0.008, -H_half * 0.28),
        (R_out - 0.008, +H_half * 0.28),
        (R_out,         +H_half * 0.70),
        (R_out - 0.012, +H_half),
        (R_out - 0.022, +H_half),
        (R_out - 0.024, +H_half * 0.72),
        (R_in + 0.024,  +H_half * 0.72),
        (R_in + 0.022,  +H_half),
        (R_in + 0.012,  +H_half),
        (R_in,          +H_half * 0.85),
    ]
    rings = [[bm.verts.new((r*math.cos(2*math.pi*i/segs), r*math.sin(2*math.pi*i/segs), z)) for (r,z) in prof] for i in range(segs)]
    np_ = len(prof)
    for i in range(segs):
        i2 = (i+1) % segs
        for j in range(np_):
            j2 = (j+1) % np_
            mi = 1 if j in (4, 8, 9, 10) else 0
            bm.faces.new((rings[i][j], rings[i2][j], rings[i2][j2], rings[i][j2])).material_index = mi

    for k in range(6):
        a = math.radians(k * 60.0)
        m = Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((0.392, 0.0, 0.0))
        res = bmesh.ops.create_cube(bm, size=1.0)
        for v in res["verts"]:
            v.co.x *= 0.094; v.co.y *= 0.036; v.co.z *= 0.092
            v.co = m @ v.co
            for f in v.link_faces: f.material_index = 0

    for k in range(6):
        a = math.radians(k * 60.0 + 30.0)
        m_out = Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((R_out + 0.002, 0.0, 0.0))
        res1 = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.016)
        for v in res1["verts"]:
            v.co.x *= 0.65; v.co = m_out @ v.co
            for f in v.link_faces: f.material_index = 3
        m_top = Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((0.392, 0.0, H_half * 0.85))
        res2 = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.015)
        for v in res2["verts"]:
            v.co.z *= 0.55; v.co = m_top @ v.co
            for f in v.link_faces: f.material_index = 3

    assign_box_uv(bm, scale=1.2)
    return bm

replace_mesh_data("Halo_Ring_Mesh", build_halo_bm(), [mat_gold, mat_obs, mat_core, mat_cyan_orb])

def add_tube_chain(bm, pts, radius, mat_idx, segs=6):
    rings = []
    for i, p in enumerate(pts):
        t = (pts[min(i+1, len(pts)-1)] - pts[max(i-1, 0)]).normalized()
        ref = Vector((0, 0, 1)) if abs(t.z) < 0.85 else Vector((1, 0, 0))
        b1 = t.cross(ref).normalized()
        b2 = t.cross(b1).normalized()
        r = radius * (0.65 if i in (0, len(pts)-1) else 1.0)
        rings.append([bm.verts.new(p + (b1*math.cos(2*math.pi*k/segs) + b2*math.sin(2*math.pi*k/segs))*r) for k in range(segs)])
    for i in range(len(rings)-1):
        for k in range(segs):
            k2 = (k+1) % segs
            bm.faces.new((rings[i][k], rings[i][k2], rings[i+1][k2], rings[i+1][k])).material_index = mat_idx

def build_lightning_bm():
    bm = bmesh.new()
    rng = random.Random(99)
    for ang_deg in [180.0, 60.0, -60.0]:
        ang = math.radians(ang_deg)
        rad_dir = Vector((math.cos(ang), math.sin(ang), 0.0))
        tan_dir = Vector((-math.sin(ang), math.cos(ang), 0.0))
        for zl in [-0.40, -0.20, 0.00, +0.20, +0.38]:
            p0 = rad_dir * 0.105 + Vector((0, 0, zl + rng.uniform(-0.03, 0.03)))
            p1 = rad_dir * 0.212 + Vector((0, 0, zl + rng.uniform(-0.06, 0.06)))
            pts = [p0]
            for s in range(1, 6):
                t = s / 6.0
                pts.append(p0.lerp(p1, t) + tan_dir * rng.uniform(-0.04, 0.04) + Vector((0, 0, rng.uniform(-0.04, 0.04))))
            pts.append(p1)
            add_tube_chain(bm, pts, radius=0.0072, mat_idx=0)
            fs = pts[2]
            fe = rad_dir * 0.202 + tan_dir * rng.uniform(-0.06, 0.06) + Vector((0, 0, zl + rng.uniform(-0.09, 0.09)))
            fm = fs.lerp(fe, 0.5) + tan_dir * rng.uniform(-0.028, 0.028) + Vector((0, 0, rng.uniform(-0.028, 0.028)))
            add_tube_chain(bm, [fs, fm, fe], radius=0.0045, mat_idx=0)
    return bm

replace_mesh_data("Lightning_Arcs_Node_Mesh", build_lightning_bm(), [mat_cyan_arc])

for m in list(bpy.data.materials):
    if m.users == 0: bpy.data.materials.remove(m)

# Verify animations play cleanly
for act in bpy.data.actions:
    f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
    print(f"ANIM_CHECK {act.name}: frames {f0}..{f1}, fcurves={len(act.fcurves)}")

os.makedirs(os.path.dirname(out_glb), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', export_animations=True, export_yup=True, export_materials='EXPORT', export_image_format='AUTO')
print("EXPORTED OBELISK V11:", out_glb, os.path.getsize(out_glb))
