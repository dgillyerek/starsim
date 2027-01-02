import bpy, bmesh, math, random, os, sys
import numpy as np
from mathutils import Vector, Euler, Matrix

# ==============================================================================
# Vanguard Drop Armory — Construct Mid (Gen4 v3 — Zero Holograms)
# ==============================================================================

def srgb_to_lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

def hex_lin(h):
    h = h.lstrip('#')
    return tuple(srgb_to_lin(int(h[i:i+2], 16) / 255.0) for i in (0, 2, 4))

def regrade_image(img, scale_rgb=(1.0,1.0,1.0), sat=1.0, gamma=1.0, noise_char=0.0, max_res=1024, seed=42):
    w, h = img.size[0], img.size[1]
    if w == 0 or h == 0:
        return
    if max(w, h) > max_res:
        s = max_res / float(max(w, h))
        img.scale(max(1, int(w * s)), max(1, int(h * s)))
        w, h = img.size[0], img.size[1]
    arr = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    arr = arr.reshape((h, w, 4))
    rgb = np.clip(arr[:, :, :3], 0.0, 1.0)
    if gamma != 1.0:
        rgb = np.power(np.clip(rgb, 1e-6, 1.0), gamma)
    if sat != 1.0:
        luma = 0.2126 * rgb[:, :, 0:1] + 0.7152 * rgb[:, :, 1:2] + 0.0722 * rgb[:, :, 2:3]
        rgb = luma + (rgb - luma) * sat
    rgb[:, :, 0] *= scale_rgb[0]
    rgb[:, :, 1] *= scale_rgb[1]
    rgb[:, :, 2] *= scale_rgb[2]
    if noise_char > 0.0:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        u = xx / float(w) * 6.283185
        v = yy / float(h) * 6.283185
        n = (0.50 * np.sin(u * 3.0 + seed) * np.cos(v * 3.0 - seed * 0.7)
           + 0.30 * np.sin(u * 7.0 - v * 5.0 + seed * 1.3)
           + 0.20 * np.cos(u * 13.0 + v * 11.0 - seed * 2.1))
        char = np.clip(1.0 - noise_char * (0.5 + 0.5 * n), 0.15, 1.0)
        rgb *= char[:, :, None]
    arr[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    img.pixels.foreach_set(arr.ravel())
    img.pack()

def make_pbr_mat(name, base_color, metallic=0.1, roughness=0.5, emission=None, emission_strength=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission is not None and emission_strength > 0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat

def add_box(name, loc, scale, mat, rot=(0,0,0), bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    o = bpy.context.active_object; o.name = name; o.scale = scale; o.rotation_euler = Euler(rot, 'XYZ')
    o.data.materials.append(mat)
    if bevel > 0:
        bpy.ops.object.transform_apply(scale=True)
        m = o.modifiers.new("Bev", 'BEVEL'); m.width = bevel; m.segments = 2
        bpy.ops.object.modifier_apply(modifier=m.name)
    return o

def add_beam(name, p1, p2, thick_x, mat, thick_y=None):
    if thick_y is None: thick_y = thick_x
    v1, v2 = Vector(p1), Vector(p2)
    diff = v2 - v1
    if diff.length < 1e-4: return None
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(v1 + v2) * 0.5)
    o = bpy.context.active_object; o.name = name; o.scale = (thick_x, thick_y, diff.length)
    o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = diff.normalized().to_track_quat('Z', 'Y')
    o.data.materials.append(mat)
    return o

def add_cyl(name, p1, p2, r1, r2, mat, verts=12):
    v1, v2 = Vector(p1), Vector(p2)
    diff = v2 - v1
    if diff.length < 1e-4: return None
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r1, radius2=r2, depth=diff.length, location=(v1 + v2) * 0.5)
    o = bpy.context.active_object; o.name = name
    o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = diff.normalized().to_track_quat('Z', 'Y')
    bpy.ops.object.shade_smooth()
    o.data.materials.append(mat)
    return o

def decimate_to_budget(max_tris=35000):
    objs = [o for o in bpy.data.objects if o.type == 'MESH']
    total = 0; counts = []
    for o in objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total += t; counts.append((t, o))
    if total <= max_tris:
        return total
    heavy = [(t, o) for t, o in counts if t > 300]
    heavy_sum = sum(t for t, _ in heavy)
    light_sum = total - heavy_sum
    if heavy_sum <= 0:
        return total
    ratio = max(0.15, min(0.95, (max_tris - light_sum) / float(heavy_sum)))
    for t, o in heavy:
        mod = o.modifiers.new("Gen4Dec", 'DECIMATE')
        mod.ratio = ratio; mod.use_collapse_triangulate = True
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=mod.name)
    new_total = 0
    for o in objs:
        o.data.calc_loop_triangles()
        new_total += len(o.data.loop_triangles)
    return new_total

def ground_and_export(out_path, max_tris=35000):
    bpy.ops.object.select_all(action='DESELECT')
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    tris = decimate_to_budget(max_tris=max_tris)
    zmin = min((o.matrix_world @ v.co).z for o in bpy.data.objects if o.type == 'MESH' for v in o.data.vertices)
    for o in bpy.data.objects:
        if o.type == 'MESH':
            for v in o.data.vertices:
                v.co.z -= zmin
            o.data.update()
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=out_path, export_format='GLB', export_texcoords=True, export_normals=True, export_materials='EXPORT')
    print(f"EXPORTED {out_path} tris={tris}")

argv = sys.argv[sys.argv.index('--') + 1:]
if len(argv) >= 2:
    SRC_GLB, OUT_GLB = argv[0], argv[1]
else:
    SRC_GLB = "/workspace/starsim-99/repo/assets/models/vanguard_t12_drop_armory.glb"
    OUT_GLB = argv[0]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC_GLB)
bpy.context.view_layer.update()

# 1. Remove ALL cyan glow objects & materials (ZERO cyan in Vanguard construction!)
for o in list(bpy.data.objects):
    if "Cyan" in o.name:
        bpy.data.objects.remove(o, do_unlink=True)
for m in list(bpy.data.materials):
    if "Cyan" in m.name:
        bpy.data.materials.remove(m, do_unlink=True)

# 2. Regrade hull albedo in numpy — weathered ceramic-white, cobalt, dark gunmetal
for img in bpy.data.images:
    n = img.name.lower()
    if "albedo" in n:
        regrade_image(img, scale_rgb=(0.80, 0.81, 0.82), sat=0.88, gamma=1.10, noise_char=0.08, max_res=1024, seed=81)
    else:
        regrade_image(img, max_res=1024)

# 3. Trim main bay roof cap AND hollow out internal ceiling faces
hull = bpy.data.objects.get("VanguardArmory_Hull")
if hull:
    bm = bmesh.new(); bm.from_mesh(hull.data)
    mw = hull.matrix_world
    rot_m = mw.to_3x3()
    del_f = []
    for f in bm.faces:
        c = mw @ f.calc_center_median()
        ws = [mw @ v.co for v in f.verts]
        wn = (rot_m @ f.normal).normalized()
        if any(w.z < -0.02 or w.x > 0.84 for w in ws):
            del_f.append(f)
        elif c.x > -0.30 and c.z > 0.44:
            del_f.append(f)
        elif -0.24 < c.x < 0.56 and -0.44 < c.y < 0.52 and c.z > 0.24 and abs(wn.z) > 0.55:
            del_f.append(f)
    if del_f:
        bmesh.ops.delete(bm, geom=del_f, context='FACES')
    bm.normal_update(); bm.to_mesh(hull.data); bm.free(); hull.data.update()

amber_obj = bpy.data.objects.get("VanguardArmory_AmberGlow")
if amber_obj:
    bm = bmesh.new(); bm.from_mesh(amber_obj.data)
    mw = amber_obj.matrix_world
    del_f = [f for f in bm.faces if (mw @ f.calc_center_median()).z > 0.44]
    if del_f:
        bmesh.ops.delete(bm, geom=del_f, context='FACES')
    bm.normal_update(); bm.to_mesh(amber_obj.data); bm.free(); amber_obj.data.update()
    for m in amber_obj.data.materials:
        if m and m.use_nodes:
            bsdf = m.node_tree.nodes.get("Principled BSDF")
            if bsdf and "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = 0.30

# Materials — strict Vanguard DESIGN_SPEC 2.1 palette (ZERO cyan!)
M_GUNMETAL = make_pbr_mat("Mat_VangMidGunmetal", hex_lin("#2c3138"), metallic=0.76, roughness=0.46)
M_PRIMER   = make_pbr_mat("Mat_VangMidPrimer",   hex_lin("#4d5560"), metallic=0.56, roughness=0.50)
M_DARK     = make_pbr_mat("Mat_VangMidDark",     hex_lin("#1e2228"), metallic=0.78, roughness=0.54)
M_DECK     = make_pbr_mat("Mat_VangMidDeck",     hex_lin("#565a5e"), metallic=0.35, roughness=0.62)
M_CERAMIC  = make_pbr_mat("Mat_VangMidCeramic",  hex_lin("#9fa5ad"), metallic=0.14, roughness=0.56)
M_COBALT   = make_pbr_mat("Mat_VangMidCobalt",   hex_lin("#3868a8"), metallic=0.34, roughness=0.44)
M_CRANE    = make_pbr_mat("Mat_VangMidCraneYel", hex_lin("#cfa028"), metallic=0.38, roughness=0.40)
M_CABLE    = make_pbr_mat("Mat_VangMidCable",    hex_lin("#1b1e23"), metallic=0.65, roughness=0.55)
M_WELD     = make_pbr_mat("Mat_VangMidWeldCore", hex_lin("#ff9d2e"), metallic=0.0,  roughness=0.14, emission=hex_lin("#ff9d2e"), emission_strength=6.8)
M_WELD_HOT = make_pbr_mat("Mat_VangMidWeldHot",  hex_lin("#fff2cc"), metallic=0.0,  roughness=0.08, emission=hex_lin("#fff2cc"), emission_strength=11.5)
M_BAY_GLOW = make_pbr_mat("Mat_VangMidBayGlow",  hex_lin("#5c3412"), metallic=0.1,  roughness=0.65, emission=hex_lin("#d47a20"), emission_strength=0.22)
M_BAY_WALL = make_pbr_mat("Mat_VangMidBayWall",  hex_lin("#342d24"), metallic=0.60, roughness=0.60, emission=hex_lin("#ff9d2e"), emission_strength=0.22)

# 4. Deep hollowed interior hangar bay with subtle warm amber lighting & steel ribs
add_box("Interior_Floor",     (0.16, 0.04, 0.10), (0.76, 0.72, 0.025), M_BAY_WALL)
add_box("Interior_GlowStrip", (0.20, 0.04, 0.118), (0.54, 0.34, 0.012), M_BAY_GLOW)
# Dark steel floor ribs across the glow so it reads as deep industrial grating, not flat neon
for kx in range(5):
    add_box(f"Interior_FloorRib_{kx}", (-0.02 + kx * 0.11, 0.04, 0.128), (0.028, 0.42, 0.016), M_DARK)
add_box("Interior_BackWall",  (-0.20, 0.04, 0.28), (0.04, 0.68, 0.32), M_BAY_WALL)
for k in range(5):
    iy = -0.26 + k * 0.15
    add_box(f"Interior_BackRib_{k}", (-0.17, iy, 0.28), (0.035, 0.03, 0.30), M_DARK)

# Front loading ramp (+X front, matching concept & construct_early!)
add_box("Mid_FrontRamp",  (0.75, 0.06, 0.048), (0.26, 0.42, 0.024), M_DECK, rot=(0.0, 0.30, 0.0), bevel=0.004)
add_box("Mid_RampEdgeL",  (0.75, -0.16, 0.053), (0.26, 0.026, 0.030), M_PRIMER, rot=(0.0, 0.30, 0.0))
add_box("Mid_RampEdgeR",  (0.75,  0.28, 0.053), (0.26, 0.026, 0.030), M_PRIMER, rot=(0.0, 0.30, 0.0))
add_box("Mid_Threshold",  (0.62,  0.06, 0.095), (0.045, 0.42, 0.014), M_CRANE)

# 5. Heavy Solid Gunmetal & Matte-Grey Primer Roof Truss Cage
x0, x1 = -0.28, 0.64
y0, y1 = -0.54, 0.66
z_base = 0.44
z_top  = 0.59
inset  = 0.15

add_beam("RoofRing_Back",  (x0, y0, z_base), (x0, y1, z_base), 0.040, M_GUNMETAL)
add_beam("RoofRing_Front", (x1, y0, z_base), (x1, y1, z_base), 0.044, M_PRIMER)
add_beam("RoofRing_Left",  (x0, y0, z_base), (x1, y0, z_base), 0.040, M_GUNMETAL)
add_beam("RoofRing_Right", (x0, y1, z_base), (x1, y1, z_base), 0.040, M_GUNMETAL)

tx0, tx1 = x0 + inset, x1 - inset * 0.65
ty0, ty1 = y0 + inset, y1 - inset
add_beam("Crown_Back",  (tx0, ty0, z_top), (tx0, ty1, z_top), 0.040, M_PRIMER)
add_beam("Crown_Front", (tx1, ty0, z_top), (tx1, ty1, z_top), 0.040, M_PRIMER)
add_beam("Crown_Left",  (tx0, ty0, z_top), (tx1, ty0, z_top), 0.040, M_PRIMER)
add_beam("Crown_Right", (tx0, ty1, z_top), (tx1, ty1, z_top), 0.040, M_PRIMER)

cx_mid = (tx0 + tx1) * 0.5
cy_mid = (ty0 + ty1) * 0.5
add_beam("Crown_CrossX", (tx0, cy_mid, z_top), (tx1, cy_mid, z_top), 0.034, M_GUNMETAL)
add_beam("Crown_CrossY", (cx_mid, ty0, z_top), (cx_mid, ty1, z_top), 0.034, M_GUNMETAL)
add_box("Crown_Hub", (cx_mid, cy_mid, z_top), (0.12, 0.12, 0.038), M_PRIMER, bevel=0.006)
add_beam("Crown_Diag1", (tx0, ty0, z_top), (cx_mid, cy_mid, z_top), 0.022, M_GUNMETAL)
add_beam("Crown_Diag2", (tx0, ty1, z_top), (cx_mid, cy_mid, z_top), 0.022, M_GUNMETAL)
add_beam("Crown_Diag3", (tx1, ty0, z_top), (cx_mid, cy_mid, z_top), 0.022, M_GUNMETAL)
add_beam("Crown_Diag4", (tx1, ty1, z_top), (cx_mid, cy_mid, z_top), 0.022, M_GUNMETAL)

rib_xs = [x0 + 0.06, x0 + 0.28, x0 + 0.50, x0 + 0.72, x1 - 0.06]
for i, rx in enumerate(rib_xs):
    trx = max(tx0, min(tx1, rx))
    add_beam(f"HaunchL_{i}", (rx, y0, z_base), (trx, ty0, z_top), 0.032, M_PRIMER)
    add_beam(f"HaunchR_{i}", (rx, y1, z_base), (trx, ty1, z_top), 0.032, M_PRIMER)
    if i < len(rib_xs) - 1:
        nx = rib_xs[i + 1]
        tnx = max(tx0, min(tx1, nx))
        add_beam(f"WebL_{i}", (rx, y0, z_base), (tnx, ty0, z_top), 0.018, M_GUNMETAL)
        add_beam(f"WebR_{i}", (rx, y1, z_base), (tnx, ty1, z_top), 0.018, M_GUNMETAL)

front_ys = [y0 + 0.10, y0 + 0.36, y0 + 0.62, y0 + 0.88, y1 - 0.10]
for i, fy in enumerate(front_ys):
    tfy = max(ty0, min(ty1, fy))
    add_beam(f"FrontTrussRib_{i}", (x1, fy, z_base), (tx1, tfy, z_top), 0.028, M_PRIMER)
    if i < len(front_ys) - 1:
        nfy = front_ys[i + 1]
        tnfy = max(ty0, min(ty1, nfy))
        add_beam(f"FrontTrussWeb_{i}", (x1, fy, z_base), (tx1, tnfy, z_top), 0.018, M_GUNMETAL)

# Glowing warm amber weld seams along roof-to-wall joints
add_beam("WeldSeam_Left",  (0.06, y0 + 0.01, z_base - 0.005), (0.42, y0 + 0.01, z_base - 0.005), 0.013, M_WELD)
add_beam("WeldSeam_Right", (0.06, y1 - 0.01, z_base - 0.005), (0.42, y1 - 0.01, z_base - 0.005), 0.013, M_WELD)
add_beam("WeldSeam_Front", (x1 - 0.01, -0.14, z_base - 0.005), (x1 - 0.01, 0.22, z_base - 0.005), 0.013, M_WELD)

# 6. Tall Yellow Lattice Tower Crane — snapped to EXACT concept position on +Y (top-right)!
cx, cy = 0.24, 0.86
z_mast = 1.04
add_box("CraneBaseBox", (cx + 0.16, cy + 0.06, 0.075), (0.18, 0.15, 0.15), M_PRIMER, bevel=0.008)
add_box("CraneFoot",    (cx, cy, 0.04), (0.15, 0.15, 0.08), M_DARK, bevel=0.006)

hw = 0.036
for dx in (-hw, hw):
    for dy in (-hw, hw):
        add_beam(f"CranePost_{dx:.2f}_{dy:.2f}", (cx + dx, cy + dy, 0.06), (cx + dx, cy + dy, z_mast), 0.014, M_CRANE)
n_bays = 10
for k in range(n_bays):
    za = 0.08 + k * ((z_mast - 0.10) / n_bays)
    zb = 0.08 + (k + 1) * ((z_mast - 0.10) / n_bays)
    add_beam(f"CraneBrF_{k}", (cx - hw, cy + hw, za), (cx + hw, cy + hw, zb), 0.009, M_CRANE)
    add_beam(f"CraneBrB_{k}", (cx + hw, cy - hw, za), (cx - hw, cy - hw, zb), 0.009, M_CRANE)
    add_beam(f"CraneBrL_{k}", (cx - hw, cy - hw, za), (cx - hw, cy + hw, zb), 0.009, M_CRANE)
    add_beam(f"CraneBrR_{k}", (cx + hw, cy + hw, za), (cx + hw, cy - hw, zb), 0.009, M_CRANE)
    add_beam(f"CraneHor_{k}", (cx - hw, cy - hw, zb), (cx + hw, cy + hw, zb), 0.008, M_CRANE)

# Operator cab + slew unit + counterweight jib
add_box("CraneCab",      (cx + 0.03, cy - 0.05, 0.80), (0.085, 0.085, 0.085), M_CRANE, bevel=0.007)
add_box("CraneCabGlass", (cx + 0.06, cy - 0.07, 0.81), (0.03, 0.050, 0.050), M_DARK)
p_slew = Vector((cx, cy, 0.86))
p_cw   = Vector((cx + 0.14, cy + 0.14, 0.86))
add_beam("CraneCW_Arm", p_slew, p_cw, 0.024, M_CRANE)
add_box("CraneCW_Block", tuple(p_cw), (0.095, 0.085, 0.075), M_PRIMER, bevel=0.006)

# Angled yellow lattice jib boom reaching left/back over the open roof bay
p_jib_tip = Vector((0.04, 0.32, 1.16))
p_apex    = Vector((cx, cy, z_mast + 0.07))
add_beam("CraneJib_BotL", p_slew + Vector((0.020, 0, -0.018)), p_jib_tip + Vector((0.016, 0, -0.014)), 0.014, M_CRANE)
add_beam("CraneJib_BotR", p_slew + Vector((-0.020, 0, -0.018)), p_jib_tip + Vector((-0.016, 0, -0.014)), 0.014, M_CRANE)
add_beam("CraneJib_Top",  p_slew + Vector((0, 0, 0.032)), p_jib_tip + Vector((0, 0, 0.022)), 0.014, M_CRANE)
for k in range(7):
    t0, t1 = k / 7.0, (k + 1) / 7.0
    a = p_slew.lerp(p_jib_tip, t0)
    b = p_slew.lerp(p_jib_tip, t1)
    add_beam(f"JibWebL_{k}", a + Vector((0.018, 0, -0.016)), b + Vector((0, 0, 0.024)), 0.008, M_CRANE)
    add_beam(f"JibWebR_{k}", a + Vector((-0.018, 0, -0.016)), b + Vector((0, 0, 0.024)), 0.008, M_CRANE)
add_cyl("CraneTie_Front", p_apex, p_jib_tip + Vector((0, 0, 0.022)), 0.0055, 0.0055, M_CABLE, verts=8)
add_cyl("CraneTie_Back",  p_apex, p_cw + Vector((0, 0, 0.036)), 0.0055, 0.0055, M_CABLE, verts=8)

# 7. Hoisted Curved Ceramic-White & Cobalt-Blue Roof Armor Panel hanging right above open roof!
p_hook = p_jib_tip + Vector((0.0, 0.0, -0.13))
add_cyl("HoistMainCable", p_jib_tip, p_hook, 0.0065, 0.0065, M_CABLE, verts=8)
add_box("HoistHookBlock", tuple(p_hook), (0.040, 0.040, 0.050), M_CRANE, bevel=0.005)

pan_c = Vector((0.04, 0.32, 0.75))
add_box("HoistPanel_Under", (pan_c.x, pan_c.y, pan_c.z - 0.018), (0.34, 0.40, 0.022), M_GUNMETAL, rot=(-0.05, 0.05, 0.0), bevel=0.005)
add_box("HoistPanel_Main",  (pan_c.x, pan_c.y, pan_c.z + 0.004), (0.32, 0.38, 0.026), M_CERAMIC,  rot=(-0.05, 0.05, 0.0), bevel=0.007)
add_box("HoistPanel_Blue",  (pan_c.x + 0.08, pan_c.y, pan_c.z + 0.012), (0.12, 0.36, 0.022), M_COBALT, rot=(-0.05, 0.05, 0.0), bevel=0.005)
add_box("HoistPanel_RibA",  (pan_c.x - 0.04, pan_c.y, pan_c.z + 0.016), (0.022, 0.39, 0.012), M_GUNMETAL, rot=(-0.05, 0.05, 0.0))
add_box("HoistPanel_RibB",  (pan_c.x, pan_c.y - 0.14, pan_c.z + 0.016), (0.33, 0.022, 0.012), M_GUNMETAL, rot=(-0.05, 0.05, 0.0))
add_box("HoistPanel_RibC",  (pan_c.x, pan_c.y + 0.14, pan_c.z + 0.016), (0.33, 0.022, 0.012), M_GUNMETAL, rot=(-0.05, 0.05, 0.0))
add_box("HoistPanel_WingL", (pan_c.x, pan_c.y - 0.22, pan_c.z - 0.020), (0.30, 0.09, 0.024), M_CERAMIC, rot=( 0.45, 0.05, 0.0), bevel=0.005)
add_box("HoistPanel_WingR", (pan_c.x, pan_c.y + 0.22, pan_c.z - 0.020), (0.30, 0.09, 0.024), M_CERAMIC, rot=(-0.45, 0.05, 0.0), bevel=0.005)
for i, (dx, dy) in enumerate(((-0.12, -0.14), (-0.12, 0.14), (0.12, -0.14), (0.12, 0.14))):
    add_cyl(f"RigCable_{i}", p_hook + Vector((0, 0, -0.022)), pan_c + Vector((dx, dy, 0.014)), 0.0045, 0.0045, M_CABLE, verts=6)

# 8. Three Articulated Yellow/Gunmetal Robotic Welding Arms + Blazing Amber Sparks!
arm_specs = [
    (Vector((-0.12, -0.82, 0.00)), Vector((-0.16, -0.84, 0.27)), Vector((0.02, -0.60, 0.35))),
    (Vector(( 0.72, -0.44, 0.00)), Vector(( 0.76, -0.44, 0.24)), Vector((0.60, -0.32, 0.28))),
    (Vector(( 0.58,  0.72, 0.00)), Vector(( 0.62,  0.74, 0.26)), Vector((0.50,  0.54, 0.33))),
]
for idx, (p0, p1, p2) in enumerate(arm_specs):
    add_cyl(f"WeldPedBase_{idx}", p0, p0 + Vector((0, 0, 0.065)), 0.098, 0.076, M_GUNMETAL, verts=8)
    add_cyl(f"WeldPedMid_{idx}",  p0 + Vector((0, 0, 0.065)), p0 + Vector((0, 0, 0.125)), 0.062, 0.056, M_CRANE, verts=10)
    p_sh = p0 + Vector((0, 0, 0.115))
    add_cyl(f"WeldShoulder_{idx}", p_sh + Vector((0, -0.04, 0)), p_sh + Vector((0, 0.04, 0)), 0.036, 0.036, M_DARK, verts=10)
    add_beam(f"WeldBoomA_{idx}", p_sh, p1, 0.042, M_CRANE)
    add_cyl(f"WeldElbow_{idx}", p1 + Vector((-0.03, 0, 0)), p1 + Vector((0.03, 0, 0)), 0.034, 0.034, M_DARK, verts=10)
    p_wrist = p1.lerp(p2, 0.80)
    add_beam(f"WeldBoomB_{idx}", p1, p_wrist, 0.029, M_CRANE)
    add_cyl(f"WeldTorch_{idx}", p_wrist, p2, 0.017, 0.009, M_DARK, verts=8)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.022, location=tuple(p2))
    hc = bpy.context.active_object; hc.name = f"WeldFlashHot_{idx}"; bpy.ops.object.shade_smooth(); hc.data.materials.append(M_WELD_HOT)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.038, location=tuple(p2))
    fc = bpy.context.active_object; fc.name = f"WeldFlashCore_{idx}"; bpy.ops.object.shade_smooth(); fc.data.materials.append(M_WELD)
    rng = random.Random(100 + idx)
    for s in range(6):
        ang1 = rng.uniform(0, 6.283)
        ang2 = rng.uniform(-0.7, 0.7)
        d = Vector((math.cos(ang1) * math.cos(ang2), math.sin(ang1) * math.cos(ang2), math.sin(ang2))) * rng.uniform(0.055, 0.095)
        add_beam(f"WeldSparkRay_{idx}_{s}", p2, p2 + d, 0.006, M_WELD if s % 2 == 0 else M_WELD_HOT)

# Power cables snaking on the ground between welding arm 0 and arm 1 (-Y side)
add_cyl("WeldCable_01", Vector((-0.06, -0.78, 0.016)), Vector((0.34, -0.76, 0.016)), 0.012, 0.012, M_CABLE, verts=8)
add_cyl("WeldCable_02", Vector(( 0.34, -0.76, 0.016)), Vector((0.68, -0.48, 0.016)), 0.012, 0.012, M_CABLE, verts=8)

# Partial upper-silo construction collar & amber weld-tack points (stage coherence with tall silo)
silo_cx, silo_cy = -0.448, 0.112
for si, sdeg in enumerate((70.0, 145.0, 215.0, 290.0)):
    sa = math.radians(sdeg)
    sx = silo_cx + math.cos(sa) * 0.195
    sy = silo_cy + math.sin(sa) * 0.195
    add_box(f"SiloMid_Bracket_{si}", (sx, sy, 0.90), (0.036, 0.036, 0.070), M_PRIMER)
    if si in (0, 3):
        add_box(f"SiloMid_WeldTack_{si}", (sx, sy, 0.92), (0.026, 0.026, 0.016), M_WELD)

ground_and_export(OUT_GLB, max_tris=35000)
