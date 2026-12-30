import bpy, bmesh, math, os, sys, random
import numpy as np
from mathutils import Vector, Matrix
from PIL import Image, ImageDraw, ImageFilter

argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb = argv[0], argv[1]

tex_dir = "/tmp/obelisk_v9_tex"
os.makedirs(tex_dir, exist_ok=True)

def make_obsidian_textures():
    S = 1024
    rng = np.random.default_rng(42)
    noise = rng.normal(0, 1.0, (S, S)).astype(np.float32)
    im_n = Image.fromarray(np.clip((noise * 12 + 128), 0, 255).astype(np.uint8))
    im_n = im_n.filter(ImageFilter.GaussianBlur(radius=1.5))
    n = (np.array(im_n, dtype=np.float32) - 128.0) / 128.0

    # Rich satin charcoal-slate (#38404e) - reads crisply under Three.js studio lighting
    r = np.clip(42 + n * 6, 28, 58)
    g = np.clip(48 + n * 7, 32, 66)
    b = np.clip(58 + n * 8, 40, 78)
    albedo = np.stack([r, g, b], axis=-1).astype(np.uint8)
    im_a = Image.fromarray(albedo)
    draw_a = ImageDraw.Draw(im_a)

    rough = np.clip(115 + n * 16, 86, 152).astype(np.uint8)
    im_r = Image.fromarray(rough)
    draw_r = ImageDraw.Draw(im_r)

    height = np.clip(128 + n * 8, 100, 155).astype(np.uint8)
    im_h = Image.fromarray(height)
    draw_h = ImageDraw.Draw(im_h)

    for y in range(128, S, 256):
        draw_a.line([(0, y), (S, y)], fill=(30, 35, 44), width=2)
        draw_r.line([(0, y), (S, y)], fill=172, width=2)
        draw_h.line([(0, y), (S, y)], fill=70, width=2)
    for x in range(192, S, 384):
        draw_a.line([(x, 0), (x, S)], fill=(30, 35, 44), width=2)
        draw_h.line([(x, 0), (x, S)], fill=70, width=2)
    for k in range(-1, 4):
        x0 = k * 320
        draw_a.line([(x0, 0), (x0 + 140, 140), (x0 + 140, 512), (x0 + 40, 612), (x0 + 40, S)], fill=(32, 37, 46), width=2)
        draw_h.line([(x0, 0), (x0 + 140, 140), (x0 + 140, 512), (x0 + 40, 612), (x0 + 40, S)], fill=76, width=2)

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
    # Warm antique brushed bronze-gold (#c2a266)
    r = np.clip(168 + s * 12, 132, 196)
    g = np.clip(136 + s * 10, 104, 162)
    b = np.clip(82 + s * 8, 58, 108)
    albedo = np.stack([r, g, b], axis=-1).astype(np.uint8)
    rough = np.clip(86 + s * 16, 54, 124).astype(np.uint8)
    a_path = os.path.join(tex_dir, "gold_albedo.png")
    r_path = os.path.join(tex_dir, "gold_rough.png")
    Image.fromarray(albedo).save(a_path); Image.fromarray(rough).save(r_path)
    return a_path, r_path

def make_crystal_textures():
    S = 1024
    rng = np.random.default_rng(13)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / S
    facet_u = (xx * 6.0) % 1.0
    edge_dist = np.minimum(facet_u, 1.0 - facet_u)
    # Distinct facet shading so 6 hexagonal sides clearly read as faceted crystal
    facet_shade = 0.45 + 0.55 * (np.sin(facet_u * math.pi) ** 0.7)
    edge_hi = np.exp(-(edge_dist / 0.04) ** 2) * 0.32
    v_core = np.exp(-((yy - 0.5) / 0.28) ** 2)

    n1 = rng.normal(0, 1.0, (S//8, S//8)).astype(np.float32)
    im_n1 = Image.fromarray(np.clip(n1 * 42 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BICUBIC)
    n = (np.array(im_n1, dtype=np.float32) - 128.0) / 128.0

    core = np.clip(0.20 + 0.58 * v_core * facet_shade + edge_hi + n * 0.12, 0.0, 1.0)
    # Deep saturated ice-cyan (matches concept's luminous cyan-blue core + deeper teal edges)
    r = np.clip(16 + 110 * (core ** 2.4), 10, 165)
    g = np.clip(120 + 125 * (core ** 1.15), 95, 248)
    b = np.clip(195 + 60 * core, 170, 255)
    albedo = np.stack([r, g, b], axis=-1).astype(np.uint8)
    im_c = Image.fromarray(albedo)
    draw = ImageDraw.Draw(im_c)
    for _ in range(32):
        x0 = random.randint(0, S-1)
        y0 = random.randint(int(S*0.20), int(S*0.80))
        dx = random.randint(-70, 70)
        dy = random.randint(-110, 110)
        draw.line([(x0, y0), (x0+dx, y0+dy)], fill=(150, 238, 255), width=2)
    im_c = im_c.filter(ImageFilter.GaussianBlur(radius=0.8))
    c_path = os.path.join(tex_dir, "crystal_albedo.png")
    im_c.save(c_path)
    return c_path

obs_a, obs_r, obs_h = make_obsidian_textures()
gold_a, gold_r = make_gold_textures()
crys_a = make_crystal_textures()

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
bpy.context.view_layer.update()

def load_img(path, colorspace='sRGB'):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = colorspace
    img.pack()
    return img

def make_mat_obsidian():
    mat = bpy.data.materials.new("Axiom_Obsidian_V9")
    mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.24
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.55
    ta = nt.nodes.new("ShaderNodeTexImage"); ta.image = load_img(obs_a, 'sRGB')
    tr = nt.nodes.new("ShaderNodeTexImage"); tr.image = load_img(obs_r, 'Non-Color')
    th = nt.nodes.new("ShaderNodeTexImage"); th.image = load_img(obs_h, 'Non-Color')
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.16
    bump.inputs["Distance"].default_value = 0.008
    nt.links.new(ta.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tr.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(th.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat

def make_mat_gold():
    mat = bpy.data.materials.new("Axiom_Gold_V9")
    mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.72
    ta = nt.nodes.new("ShaderNodeTexImage"); ta.image = load_img(gold_a, 'sRGB')
    tr = nt.nodes.new("ShaderNodeTexImage"); tr.image = load_img(gold_r, 'Non-Color')
    nt.links.new(ta.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tr.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat

def make_mat_dark_core():
    mat = bpy.data.materials.new("Axiom_DarkCore_V9")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.09, 0.11, 0.14, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.45
    bsdf.inputs["Roughness"].default_value = 0.50
    return mat

def make_mat_cyan_emissive(name, color, strength):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.05
    bsdf.inputs["Roughness"].default_value = 0.22
    bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat

def make_mat_crystal():
    mat = bpy.data.materials.new("Axiom_Crystal_V9")
    mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Metallic"].default_value = 0.05
    bsdf.inputs["Roughness"].default_value = 0.18
    bsdf.inputs["Emission Strength"].default_value = 0.72
    tc = nt.nodes.new("ShaderNodeTexImage"); tc.image = load_img(crys_a, 'sRGB')
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tc.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat

mat_obs = make_mat_obsidian()
mat_gold = make_mat_gold()
mat_core = make_mat_dark_core()
mat_cyan_inlay = make_mat_cyan_emissive("Axiom_CyanInlay_V9", (0.10, 0.64, 0.96), 0.78)
mat_cyan_orb = make_mat_cyan_emissive("Axiom_CyanOrb_V9", (0.28, 0.84, 1.0), 1.05)
mat_cyan_arc = make_mat_cyan_emissive("Axiom_CyanArc_V9", (0.24, 0.82, 1.0), 1.25)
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
    me = bpy.data.meshes.new(obj_name + "_V9Data")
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
    """3D rectangular strip from p0 to p1 with thickness half_t along radial/normal and width half_w."""
    v0, v1 = Vector(p0), Vector(p1)
    d = v1 - v0
    if d.length < 1e-5: return
    u = d.normalized()
    # local basis: side roughly along Y, normal perpendicular to u and side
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

    # --- A. Lower Prong (h = 0.00 .. 0.302) - sleeker lower taper matching concept ---
    lower_secs = [
        (0.000 * H, hex_blade_pts(0.130, 0.162, 0.009, 0.014, 0.007)),
        (0.095 * H, hex_blade_pts(0.148, 0.228, 0.018, 0.030, 0.014)),
        (0.195 * H, hex_blade_pts(0.178, 0.332, 0.034, 0.056, 0.026)),
        (0.265 * H, hex_blade_pts(0.202, 0.435, 0.048, 0.078, 0.038)),
        (0.296 * H, hex_blade_pts(0.212, 0.462, 0.054, 0.086, 0.042)),
        (0.310 * H, hex_blade_pts(0.222, 0.428, 0.046, 0.072, 0.034)),
    ]
    add_lofted_prism(bm, lower_secs, mat_idx=0)

    # Lower Gold Chevron Collar (proud +0.014 around the knuckle!)
    gold_lower = [
        (0.260 * H, hex_blade_pts(0.204, 0.462, 0.058, 0.094, 0.050)),
        (0.288 * H, hex_blade_pts(0.214, 0.492, 0.062, 0.098, 0.054)),
        (0.304 * H, hex_blade_pts(0.224, 0.448, 0.054, 0.084, 0.044)),
    ]
    add_lofted_prism(bm, gold_lower, mat_idx=1)

    # Proud Gold outer edge & inner edge trim on lower prong
    add_strut_3d(bm, (0.178, 0, 0.004*H), (0.458, 0, 0.270*H), half_w=0.026, half_t=0.014, mat_idx=1)
    add_strut_3d(bm, (0.144, 0, 0.006*H), (0.214, 0, 0.282*H), half_w=0.042, half_t=0.012, mat_idx=1)

    # Proud Cyan circuit inlays on BOTH side faces of lower prong (sit clearly proud of sloped surface!)
    for sgn in (-1.0, 1.0):
        # Upper chevron branch
        add_strut_3d(bm, (0.295, sgn * 0.082, 0.238*H), (0.395, sgn * 0.074, 0.210*H), half_w=0.0045, half_t=0.0045, mat_idx=3)
        # Lower diagonal branch down toward tip
        add_strut_3d(bm, (0.295, sgn * 0.082, 0.238*H), (0.225, sgn * 0.046, 0.110*H), half_w=0.0045, half_t=0.0045, mat_idx=3)
    # Outer spine cyan slit
    add_strut_3d(bm, (0.300, 0, 0.100*H), (0.405, 0, 0.215*H), half_w=0.008, half_t=0.008, mat_idx=3)

    # --- B. Recessed Waist Joint ---
    waist_secs = [
        (0.296 * H, hex_blade_pts(0.220, 0.375, 0.036, 0.058, 0.028)),
        (0.320 * H, hex_blade_pts(0.216, 0.352, 0.034, 0.054, 0.026)),
        (0.344 * H, hex_blade_pts(0.220, 0.392, 0.038, 0.060, 0.030)),
    ]
    add_lofted_prism(bm, waist_secs, mat_idx=2)

    # --- C. Upper Main Blade (h = 0.335 .. 1.000) ---
    upper_secs = [
        (0.326 * H, hex_blade_pts(0.204, 0.442, 0.048, 0.078, 0.038)),
        (0.356 * H, hex_blade_pts(0.215, 0.484, 0.054, 0.092, 0.046)),
        (0.435 * H, hex_blade_pts(0.212, 0.460, 0.052, 0.088, 0.044)),
        (0.555 * H, hex_blade_pts(0.205, 0.420, 0.048, 0.080, 0.040)),
        (0.680 * H, hex_blade_pts(0.196, 0.376, 0.044, 0.072, 0.036)),
        (0.790 * H, hex_blade_pts(0.188, 0.340, 0.040, 0.064, 0.032)),
        (0.855 * H, hex_blade_pts(0.184, 0.318, 0.038, 0.060, 0.030)),
        (0.940 * H, hex_blade_pts(0.180, 0.282, 0.032, 0.050, 0.024)),
        (0.992 * H, hex_blade_pts(0.176, 0.232, 0.026, 0.038, 0.018)),
        (1.000 * H, hex_blade_pts(0.176, 0.210, 0.022, 0.030, 0.014)),
    ]
    add_lofted_prism(bm, upper_secs, mat_idx=0)

    # Upper Gold Shoulder Flare (bold, proud!)
    gold_shoulder = [
        (0.328 * H, hex_blade_pts(0.200, 0.456, 0.054, 0.086, 0.046)),
        (0.356 * H, hex_blade_pts(0.210, 0.502, 0.060, 0.100, 0.054)),
        (0.382 * H, hex_blade_pts(0.208, 0.488, 0.058, 0.096, 0.050)),
    ]
    add_lofted_prism(bm, gold_shoulder, mat_idx=1)

    # Proud Gold outer spine trim + mid collar + inner edge trim + top bevel + dorsal clasp
    add_strut_3d(bm, (0.486, 0, 0.365*H), (0.378, 0, 0.715*H), half_w=0.030, half_t=0.015, mat_idx=1)
    gold_mid = [
        (0.672 * H, hex_blade_pts(0.192, 0.390, 0.050, 0.080, 0.042)),
        (0.698 * H, hex_blade_pts(0.190, 0.382, 0.050, 0.080, 0.042)),
    ]
    add_lofted_prism(bm, gold_mid, mat_idx=1)
    # Inner edge gold trim framing the crystal
    add_strut_3d(bm, (0.210, 0, 0.350*H), (0.188, 0, 0.760*H), half_w=0.044, half_t=0.013, mat_idx=1)
    # Angled side gold rib from shoulder up along inner-mid face (very distinctive in concept!)
    for sgn in (-1.0, 1.0):
        add_strut_3d(bm, (0.390, sgn * 0.090, 0.375*H), (0.285, sgn * 0.086, 0.470*H), half_w=0.010, half_t=0.010, mat_idx=1)
        add_strut_3d(bm, (0.285, sgn * 0.086, 0.470*H), (0.255, sgn * 0.072, 0.680*H), half_w=0.010, half_t=0.010, mat_idx=1)
    # Top tip gold bevel
    add_strut_3d(bm, (0.174, 0, 0.840*H), (0.172, 0, 0.996*H), half_w=0.032, half_t=0.012, mat_idx=1)
    add_strut_3d(bm, (0.286, 0, 0.935*H), (0.210, 0, 0.998*H), half_w=0.030, half_t=0.014, mat_idx=1)
    # Dorsal gold clasp on back spine
    add_strut_3d(bm, (0.475, 0, 0.355*H), (0.452, 0, 0.448*H), half_w=0.056, half_t=0.022, mat_idx=1)

    # Proud Cyan circuit inlays on upper blade
    for sgn in (-1.0, 1.0):
        add_strut_3d(bm, (0.395, sgn * 0.084, 0.440*H), (0.345, sgn * 0.074, 0.650*H), half_w=0.0045, half_t=0.0045, mat_idx=3)
        add_strut_3d(bm, (0.320, sgn * 0.068, 0.720*H), (0.245, sgn * 0.060, 0.785*H), half_w=0.0045, half_t=0.0045, mat_idx=3)
        add_strut_3d(bm, (0.252, sgn * 0.056, 0.855*H), (0.232, sgn * 0.048, 0.945*H), half_w=0.0045, half_t=0.0045, mat_idx=3)
    # Inner crystal-facing glowing cyan conduit + outer dorsal glowing cyan rib
    add_strut_3d(bm, (0.204, 0, 0.380*H), (0.186, 0, 0.700*H), half_w=0.012, half_t=0.008, mat_idx=3)
    add_strut_3d(bm, (0.455, 0, 0.465*H), (0.395, 0, 0.665*H), half_w=0.010, half_t=0.008, mat_idx=3)
    add_strut_3d(bm, (0.365, 0, 0.720*H), (0.340, 0, 0.790*H), half_w=0.009, half_t=0.008, mat_idx=3)

    assign_box_uv(bm, scale=0.85)
    return bm

pylon_mats = [mat_obs, mat_gold, mat_core, mat_cyan_inlay]
replace_mesh_data("Pylon_0_Mesh", build_pylon_bm(), pylon_mats)
replace_mesh_data("Pylon_1_Mesh", build_pylon_bm(), pylon_mats)
replace_mesh_data("Pylon_2_Mesh", build_pylon_bm(), pylon_mats)

# --- Exact-proportioned Faceted Hexagonal Crystal ---
def build_crystal_bm():
    bm = bmesh.new()
    R = 0.110
    z_bot_tip = -0.505
    z_bot_sh  = -0.355
    z_top_sh  = +0.355
    z_top_tip = +0.505
    def hex_bevel_pts(rad, bevel_frac=0.06):
        pts = []
        for k in range(6):
            a = math.radians(k * 60.0 + 30.0)
            da = math.radians(bevel_frac * 60.0)
            pts.append((rad * math.cos(a - da), rad * math.sin(a - da)))
            pts.append((rad * math.cos(a + da), rad * math.sin(a + da)))
        return pts

    r_bot = [bm.verts.new((x, y, z_bot_sh)) for (x, y) in hex_bevel_pts(R)]
    r_mid = [bm.verts.new((x, y, 0.0))      for (x, y) in hex_bevel_pts(R * 1.02)]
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

# --- Halo Ring (chunkier antique-gold flanges + 6 brackets + 6 cyan orbs + cyan groove) ---
def build_halo_ring_bm():
    bm = bmesh.new()
    R_in = 0.346
    R_out = 0.436
    H_half = 0.036
    segs = 72
    prof = [
        (R_in,         -H_half * 0.85),
        (R_in + 0.012, -H_half),
        (R_out - 0.012,-H_half),
        (R_out,        -H_half * 0.72),
        (R_out - 0.009,-H_half * 0.28),
        (R_out - 0.009,+H_half * 0.28),
        (R_out,        +H_half * 0.72),
        (R_out - 0.012,+H_half),
        (R_in + 0.012, +H_half),
        (R_in,         +H_half * 0.85),
    ]
    rings = [[bm.verts.new((r*math.cos(2*math.pi*i/segs), r*math.sin(2*math.pi*i/segs), z)) for (r,z) in prof] for i in range(segs)]
    np_ = len(prof)
    for i in range(segs):
        i2 = (i+1) % segs
        for j in range(np_):
            j2 = (j+1) % np_
            bm.faces.new((rings[i][j], rings[i2][j], rings[i2][j2], rings[i][j2])).material_index = (2 if j==4 else 0)

    r_c0, r_c1, z_ct = 0.387, 0.397, H_half + 0.002
    c_rings = [[bm.verts.new((r_c0*math.cos(2*math.pi*i/segs), r_c0*math.sin(2*math.pi*i/segs), z_ct)),
                bm.verts.new((r_c1*math.cos(2*math.pi*i/segs), r_c1*math.sin(2*math.pi*i/segs), z_ct))] for i in range(segs)]
    for i in range(segs):
        i2 = (i+1) % segs
        bm.faces.new((c_rings[i][0], c_rings[i][1], c_rings[i2][1], c_rings[i2][0])).material_index = 2

    for k in range(6):
        a = math.radians(k * 60.0)
        m = Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((0.393, 0.0, 0.0))
        res = bmesh.ops.create_cube(bm, size=1.0)
        for v in res["verts"]:
            v.co.x *= 0.098; v.co.y *= 0.044; v.co.z *= 0.094
            v.co = m @ v.co
            for f in v.link_faces: f.material_index = 0

    for k in range(6):
        a = math.radians(k * 60.0 + 30.0)
        m_out = Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((R_out + 0.002, 0.0, 0.0))
        res1 = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.019)
        for v in res1["verts"]:
            v.co.x *= 0.65; v.co = m_out @ v.co
            for f in v.link_faces: f.material_index = 3
        m_top = Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation((0.393, 0.0, H_half + 0.005))
        res2 = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.019)
        for v in res2["verts"]:
            v.co.z *= 0.55; v.co = m_top @ v.co
            for f in v.link_faces: f.material_index = 3

    m_front = Matrix.Translation((R_out + 0.012, 0.0, 0.0))
    res_f = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.022)
    for v in res_f["verts"]:
        v.co.x *= 0.6; v.co = m_front @ v.co
        for f in v.link_faces: f.material_index = 3

    assign_box_uv(bm, scale=2.0)
    return bm

replace_mesh_data("Halo_Ring_Mesh", build_halo_ring_bm(), [mat_gold, mat_obs, mat_cyan_inlay, mat_cyan_orb])

# --- Lightning Arcs ---
def add_tube_chain(bm, pts, radius, mat_idx):
    segs = 6
    rings = []
    for i, p in enumerate(pts):
        t = (pts[1]-pts[0]).normalized() if i==0 else ((pts[-1]-pts[-2]).normalized() if i==len(pts)-1 else (pts[i+1]-pts[i-1]).normalized())
        up = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
        b1 = t.cross(up).normalized(); b2 = t.cross(b1).normalized()
        r = radius * (0.75 if i in (0, len(pts)-1) else 1.0)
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
        for zl in [-0.38, -0.16, +0.10, +0.32]:
            p0 = rad_dir * 0.102 + Vector((0, 0, zl + rng.uniform(-0.03, 0.03)))
            p1 = rad_dir * 0.205 + Vector((0, 0, zl + rng.uniform(-0.05, 0.05)))
            pts = [p0]
            for s in range(1, 5):
                t = s / 5.0
                pts.append(p0.lerp(p1, t) + tan_dir * rng.uniform(-0.035, 0.035) + Vector((0, 0, rng.uniform(-0.035, 0.035))))
            pts.append(p1)
            add_tube_chain(bm, pts, radius=0.0055, mat_idx=0)
            fs = pts[2]
            fe = rad_dir * 0.200 + tan_dir * rng.uniform(-0.06, 0.06) + Vector((0, 0, zl + rng.uniform(-0.08, 0.08)))
            fm = fs.lerp(fe, 0.5) + tan_dir * rng.uniform(-0.025, 0.025) + Vector((0, 0, rng.uniform(-0.025, 0.025)))
            add_tube_chain(bm, [fs, fm, fe], radius=0.0036, mat_idx=0)
    return bm

replace_mesh_data("Lightning_Arcs_Node_Mesh", build_lightning_bm(), [mat_cyan_arc])

for m in list(bpy.data.materials):
    if m.users == 0: bpy.data.materials.remove(m)

os.makedirs(os.path.dirname(out_glb), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', export_animations=True, export_yup=True, export_materials='EXPORT', export_image_format='AUTO')
print("EXPORTED OBELISK V9:", out_glb, os.path.getsize(out_glb))
