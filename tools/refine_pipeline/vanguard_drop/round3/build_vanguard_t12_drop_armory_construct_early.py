import bpy, bmesh, math, random, os, sys
import numpy as np
from mathutils import Vector, Euler, Matrix

# ==============================================================================
# Vanguard Drop Armory — Construct Early (Gen4 v3 — Zero Holograms)
# Palette from DESIGN_SPEC 2.1:
#   Dark gunmetal steel (#262b33-#383c3a), weathered matte-grey primer (#4d5560 / #575a55),
#   industrial yellow-black hazard trim (#d49b2a), warm amber beacons (#ff9d2e / #fff2cc)
# ==============================================================================

def srgb_to_lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

def hex_lin(h):
    h = h.lstrip('#')
    return tuple(srgb_to_lin(int(h[i:i+2], 16) / 255.0) for i in (0, 2, 4))

def make_pbr_mat(name, base_color, metallic=0.5, roughness=0.5, emission=None, emission_strength=0.0):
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

def make_weathered_tex_mat(name, base_hex, edge_hex, metallic=0.55, roughness=0.55, res=512, seed=11, hazard=False):
    img = bpy.data.images.new(name + "_Albedo", width=res, height=res, alpha=False)
    yy, xx = np.mgrid[0:res, 0:res].astype(np.float32)
    u = xx / float(res)
    v = yy / float(res)
    b = np.array(hex_lin(base_hex), dtype=np.float32)
    e = np.array(hex_lin(edge_hex), dtype=np.float32)

    if hazard:
        stripe = (((u * 14.0 + v * 14.0) % 1.0) > 0.48).astype(np.float32)
        rgb = b[None, None, :] * (1.0 - stripe[:, :, None]) + e[None, None, :] * stripe[:, :, None]
        n = 0.08 * np.sin(u * 41.0 + seed) * np.cos(v * 37.0 - seed)
        rgb = np.clip(rgb * (0.90 + n[:, :, None]), 0.0, 1.0)
    else:
        n1 = np.sin(u * 18.8 + seed) * np.cos(v * 18.8 - seed * 0.7)
        n2 = np.sin(u * 43.9 - v * 31.4 + seed * 1.3)
        n3 = np.cos(u * 87.9 + v * 75.3 - seed * 2.1)
        grain = 0.5 + 0.25 * n1 + 0.15 * n2 + 0.10 * n3
        seam = ((np.abs((u * 4.0) % 1.0 - 0.5) > 0.482) | (np.abs((v * 4.0) % 1.0 - 0.5) > 0.482)).astype(np.float32)
        rgb = b[None, None, :] * (0.74 + 0.42 * grain[:, :, None]) + (e - b)[None, None, :] * (0.32 * np.clip(grain - 0.50, 0.0, 1.0)[:, :, None])
        rgb *= (1.0 - 0.42 * seam[:, :, None])
        rgb = np.clip(rgb, 0.0, 1.0)

    srgb = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * np.power(np.clip(rgb, 1e-6, 1.0), 1.0 / 2.4) - 0.055)
    rgba = np.ones((res, res, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(srgb, 0.0, 1.0)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()

    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    return mat

def add_box(name, loc, scale, mat, rot=(0,0,0), bevel=0.0, segs=2):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    o = bpy.context.active_object; o.name = name; o.scale = scale; o.rotation_euler = Euler(rot, 'XYZ')
    o.data.materials.append(mat)
    if bevel > 0:
        bpy.ops.object.transform_apply(scale=True)
        m = o.modifiers.new("Bev", 'BEVEL'); m.width = bevel; m.segments = segs
        bpy.ops.object.modifier_apply(modifier=m.name)
    return o

def add_chamfer_pad(name, cx, cy, z0, z1, sx, sy, chamfer, mat):
    hx, hy = sx * 0.5, sy * 0.5
    c = min(chamfer, hx * 0.45, hy * 0.45)
    pts = [
        (cx - hx + c, cy - hy), (cx + hx - c, cy - hy),
        (cx + hx, cy - hy + c), (cx + hx, cy + hy - c),
        (cx + hx - c, cy + hy), (cx - hx + c, cy + hy),
        (cx - hx, cy + hy - c), (cx - hx, cy - hy + c),
    ]
    bm = bmesh.new()
    bot = [bm.verts.new((x, y, z0)) for (x, y) in pts]
    top = [bm.verts.new((x, y, z1)) for (x, y) in pts]
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new([bot[i], bot[j], top[j], top[i]])
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(0.012, (z1 - z0) * 0.25), segments=2, affect='EDGES', clamp_overlap=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh); bm.free()
    o = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(mat)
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

def add_cyl(name, p1, p2, r1, r2, mat, verts=14):
    v1, v2 = Vector(p1), Vector(p2)
    diff = v2 - v1
    if diff.length < 1e-4: return None
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r1, radius2=r2, depth=diff.length, location=(v1 + v2) * 0.5)
    o = bpy.context.active_object; o.name = name
    o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = diff.normalized().to_track_quat('Z', 'Y')
    bpy.ops.object.shade_smooth()
    o.data.materials.append(mat)
    return o

def ground_and_export(out_path, max_tris=30000):
    bpy.ops.object.select_all(action='DESELECT')
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for o in bpy.data.objects:
        if o.type == 'MESH' and not o.data.uv_layers:
            bm = bmesh.new(); bm.from_mesh(o.data)
            uv_layer = bm.loops.layers.uv.new("UVMap")
            for f in bm.faces:
                n = f.normal
                ax = max(range(3), key=lambda k: abs(n[k]))
                for loop in f.loops:
                    co = loop.vert.co
                    if ax == 2:   loop[uv_layer].uv = (co.x * 0.9 + 0.5, co.y * 0.9 + 0.5)
                    elif ax == 0: loop[uv_layer].uv = (co.y * 0.9 + 0.5, co.z * 0.9 + 0.5)
                    else:         loop[uv_layer].uv = (co.x * 0.9 + 0.5, co.z * 0.9 + 0.5)
            bm.to_mesh(o.data); bm.free(); o.data.update()
    zmin = min((o.matrix_world @ v.co).z for o in bpy.data.objects if o.type == 'MESH' for v in o.data.vertices)
    for o in bpy.data.objects:
        if o.type == 'MESH':
            for v in o.data.vertices:
                v.co.z -= zmin
            o.data.update()
    tris = sum(len(o.data.loop_triangles) for o in bpy.data.objects if o.type == 'MESH' and (o.data.calc_loop_triangles() or True))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=out_path, export_format='GLB', export_texcoords=True, export_normals=True, export_materials='EXPORT')
    print(f"EXPORTED {out_path} tris={tris}")

OUT_GLB = sys.argv[sys.argv.index('--') + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)

# Warm weathered olive-gunmetal / matte-grey primer steel palette (ZERO cyan/blue!)
M_PAD    = make_weathered_tex_mat("Mat_VangPad",    "#4c4d47", "#696a62", metallic=0.28, roughness=0.70, seed=11)
M_DECK   = make_weathered_tex_mat("Mat_VangDeck",   "#4a4b45", "#65665e", metallic=0.34, roughness=0.68, seed=23)
M_STEEL  = make_weathered_tex_mat("Mat_VangSteel",  "#393b37", "#565852", metallic=0.58, roughness=0.52, seed=37)
M_DARK   = make_weathered_tex_mat("Mat_VangDark",   "#252726", "#3a3d3b", metallic=0.68, roughness=0.58, seed=53)
M_TRIM   = make_weathered_tex_mat("Mat_VangTrim",   "#5f6159", "#7d7f76", metallic=0.50, roughness=0.48, seed=71)
M_HAZARD = make_weathered_tex_mat("Mat_VangHazard", "#d49b2a", "#1e2022", metallic=0.25, roughness=0.54, seed=91, hazard=True)
M_PISTON = make_pbr_mat("Mat_VangPiston", hex_lin("#8d949c"), metallic=0.88, roughness=0.24)
M_BEACON = make_pbr_mat("Mat_VangBeacon", hex_lin("#ff9d2e"), metallic=0.0, roughness=0.14, emission=hex_lin("#ff9d2e"), emission_strength=7.5)
M_HOT    = make_pbr_mat("Mat_VangHot",    hex_lin("#fff2cc"), metallic=0.0, roughness=0.10, emission=hex_lin("#fff2cc"), emission_strength=10.5)

# Aligned to concept & intact Drop Armory footprint!
xc, yc = 0.04, 0.12

# 1. Chamfered main foundation pad + rear drop-pod tower extension pad
add_chamfer_pad("Found_MainLower",  xc,        yc,        0.00, 0.060, 1.06, 1.28, 0.13, M_PAD)
add_chamfer_pad("Found_MainUpper",  xc,        yc,        0.060, 0.098, 0.98, 1.20, 0.11, M_DECK)
add_chamfer_pad("Found_RearLower",  xc - 0.62, yc - 0.04, 0.00, 0.060, 0.56, 0.90, 0.11, M_PAD)
add_chamfer_pad("Found_RearUpper",  xc - 0.62, yc - 0.04, 0.060, 0.098, 0.48, 0.82, 0.09, M_STEEL)

# 2. Central rollout lane & textured deck plates
add_box("Lane_Center", (xc, yc, 0.104), (0.90, 0.42, 0.016), M_DECK, bevel=0.004)
add_box("Lane_CenterRecess", (xc - 0.02, yc, 0.112), (0.34, 0.36, 0.008), M_PAD, bevel=0.003)
for dx in (-0.28, 0.02, 0.28):
    add_box(f"Lane_Seam_{dx:.2f}", (xc + dx, yc, 0.114), (0.028, 0.42, 0.008), M_TRIM)
for sgn in (-1.0, 1.0):
    add_box(f"Lane_Hazard_{sgn:.0f}", (xc, yc + sgn * 0.225, 0.110), (0.86, 0.028, 0.010), M_HAZARD)
    add_box(f"Lane_Curb_{sgn:.0f}",   (xc, yc + sgn * 0.254, 0.118), (0.90, 0.034, 0.024), M_STEEL, bevel=0.004)

# 3. Recessed mechanical conduit pits on left (-Y) and right (+Y)
for side, pyc in (("L", yc - 0.41), ("R", yc + 0.41)):
    add_box(f"Pit_Floor_{side}", (xc, pyc, 0.096), (0.84, 0.28, 0.012), M_DARK)
    for dx in (-0.18, 0.18):
        add_box(f"Pit_Div_{side}_{dx:.2f}", (xc + dx, pyc, 0.110), (0.038, 0.30, 0.022), M_STEEL)
    for k in range(3):
        py = pyc + (k - 1) * 0.062
        add_cyl(f"Pit_PipeA_{side}_{k}", (xc - 0.35, py, 0.108), (xc + 0.02, py + (0.025 if k == 1 else -0.018), 0.108), 0.012, 0.012, M_TRIM, verts=10)
        add_cyl(f"Pit_PipeB_{side}_{k}", (xc + 0.02, py + (0.025 if k == 1 else -0.018), 0.108), (xc + 0.36, py, 0.108), 0.011, 0.011, M_STEEL, verts=10)
    add_box(f"Pit_Grate_{side}", (xc + 0.28, pyc, 0.108), (0.14, 0.18, 0.010), M_STEEL)
    for g in range(5):
        add_box(f"Pit_Rib_{side}_{g}", (xc + 0.23 + g * 0.025, pyc, 0.114), (0.009, 0.16, 0.006), M_DARK)

# 4. Front loading ramp (+X front, grounded cleanly to z=0)
rx_ramp = xc + 0.60
add_box("Front_Ramp",      (rx_ramp - 0.01, yc, 0.046), (0.22, 0.42, 0.024), M_DECK, rot=(0.0, 0.32, 0.0), bevel=0.004)
add_box("Front_RampEdgeL", (rx_ramp - 0.01, yc - 0.22, 0.051), (0.22, 0.028, 0.030), M_TRIM, rot=(0.0, 0.32, 0.0))
add_box("Front_RampEdgeR", (rx_ramp - 0.01, yc + 0.22, 0.051), (0.22, 0.028, 0.030), M_TRIM, rot=(0.0, 0.32, 0.0))
add_box("Front_BumperL",   (xc + 0.48, yc - 0.25, 0.118), (0.08, 0.075, 0.050), M_STEEL, bevel=0.008)
add_box("Front_BumperR",   (xc + 0.48, yc + 0.25, 0.118), (0.08, 0.075, 0.050), M_STEEL, bevel=0.008)

# 5. Low perimeter steel foundation curb
x_back, x_front = xc - 0.43, xc + 0.47
y_left, y_right = yc - 0.54, yc + 0.54
add_beam("Curb_Left",   (x_back, y_left, 0.116),  (x_front, y_left, 0.116),  0.044, M_STEEL)
add_beam("Curb_Right",  (x_back, y_right, 0.116), (x_front, y_right, 0.116), 0.044, M_STEEL)
add_beam("Curb_FrontL", (x_front, y_left, 0.116), (x_front, yc - 0.27, 0.116), 0.044, M_STEEL)
add_beam("Curb_FrontR", (x_front, yc + 0.27, 0.116), (x_front, y_right, 0.116), 0.044, M_STEEL)

# 6. Solid Gunmetal Steel Perimeter Structural Frame
zh = 0.44
back_ys = [y_left, yc - 0.21, yc + 0.21, y_right]
for i, py in enumerate(back_ys):
    add_box(f"BackPost_{i}", (x_back, py, (0.10 + zh) * 0.5), (0.060, 0.060, zh - 0.10), M_STEEL, bevel=0.007)
    add_box(f"BackPostFlange_{i}", (x_back, py, (0.10 + zh) * 0.5), (0.072, 0.020, zh - 0.11), M_TRIM)
    add_box(f"BackPostFoot_{i}", (x_back, py, 0.124), (0.090, 0.090, 0.040), M_TRIM, bevel=0.005)
add_beam("BackRail_Top", (x_back, y_left, zh), (x_back, y_right, zh), 0.046, M_TRIM)
add_beam("BackRail_Bot", (x_back, y_left, 0.14), (x_back, y_right, 0.14), 0.034, M_STEEL)
for k in range(3):
    ya, yb = back_ys[k], back_ys[k + 1]
    add_beam(f"BackX_A_{k}", (x_back, ya, 0.14), (x_back, yb, zh - 0.01), 0.024, M_STEEL)
    add_beam(f"BackX_B_{k}", (x_back, yb, 0.14), (x_back, ya, zh - 0.01), 0.024, M_STEEL)
    if k == 1:
        add_cyl("BackX_Hub", (x_back - 0.022, (ya + yb) * 0.5, (0.14 + zh) * 0.5), (x_back + 0.022, (ya + yb) * 0.5, (0.14 + zh) * 0.5), 0.048, 0.048, M_TRIM, verts=12)

# LEFT (-Y): short 2-post rail + open front-left corner
x_mid_l = xc - 0.05
add_box("LeftMidPost", (x_mid_l, y_left, (0.10 + zh) * 0.5), (0.060, 0.060, zh - 0.10), M_STEEL, bevel=0.007)
add_box("LeftMidFoot", (x_mid_l, y_left, 0.124), (0.090, 0.090, 0.040), M_TRIM, bevel=0.005)
add_beam("LeftRail_Top", (x_back, y_left, zh), (x_mid_l, y_left, zh), 0.044, M_TRIM)
add_beam("LeftDiag_A", (x_back, y_left, 0.14), (x_mid_l, y_left, zh - 0.01), 0.022, M_STEEL)
add_beam("LeftDiag_B", (x_mid_l, y_left, 0.14), (x_back, y_left, zh - 0.01), 0.022, M_STEEL)

# RIGHT (+Y): 2-post rail + long sloping diagonal strut to front-right corner
x_mid_r = xc + 0.10
add_box("RightMidPost", (x_mid_r, y_right, (0.10 + zh) * 0.5), (0.060, 0.060, zh - 0.10), M_STEEL, bevel=0.007)
add_box("RightMidFoot", (x_mid_r, y_right, 0.124), (0.090, 0.090, 0.040), M_TRIM, bevel=0.005)
add_beam("RightRail_Top", (x_back, y_right, zh), (x_mid_r, y_right, zh), 0.044, M_TRIM)
add_beam("RightDiag_A", (x_back, y_right, 0.14), (x_mid_r, y_right, zh - 0.01), 0.022, M_STEEL)
add_beam("RightDiag_B", (x_mid_r, y_right, 0.14), (x_back, y_right, zh - 0.01), 0.022, M_STEEL)
add_beam("RightFrontSlope", (x_mid_r, y_right, zh - 0.01), (x_front - 0.04, y_right, 0.13), 0.034, M_TRIM)
add_box("RightSlopeFoot",   (x_front - 0.04, y_right, 0.126), (0.075, 0.075, 0.040), M_STEEL, bevel=0.005)

# 7. Tall Solid Gunmetal Rear Drop-Pod Launch Tower Skeletal Frame (centered onto concept rear tower!)
rx = xc - 0.64
ryc = yc + 0.02
rw = 0.29
tz_top = 0.82
for side, sgn in (("L", -1.0), ("R", 1.0)):
    cy = ryc + sgn * rw
    add_box(f"TowerColLower_{side}", (rx, cy, 0.28), (0.16, 0.13, 0.36), M_STEEL, bevel=0.009)
    add_box(f"TowerColUpper_{side}", (rx, cy, 0.59), (0.13, 0.10, 0.37), M_STEEL, bevel=0.009)
    add_box(f"TowerColCap_{side}",   (rx, cy - sgn * 0.02, 0.77), (0.12, 0.08, 0.07), M_TRIM, rot=(sgn * 0.35, 0.0, 0.0), bevel=0.006)
    add_box(f"TowerColRib_{side}",   (rx + 0.055, cy, 0.48), (0.035, 0.07, 0.68), M_TRIM, bevel=0.004)
    p_base = (rx - 0.11, cy + sgn * 0.22, 0.13)
    p_mid  = (rx - 0.05, cy + sgn * 0.13, 0.45)
    p_top  = (rx + 0.01, cy + sgn * 0.05, 0.72)
    add_box(f"StrutClevisBase_{side}", (p_base[0], p_base[1], 0.13), (0.16, 0.13, 0.13), M_STEEL, bevel=0.009)
    add_cyl(f"StrutPivot_{side}", (p_base[0], p_base[1] - 0.07, 0.14), (p_base[0], p_base[1] + 0.07, 0.14), 0.042, 0.042, M_TRIM, verts=14)
    add_cyl(f"StrutOuter_{side}", p_base, p_mid, 0.054, 0.046, M_STEEL, verts=14)
    add_cyl(f"StrutCollar_{side}", p_mid, (p_mid[0] + 0.012, p_mid[1] - sgn * 0.018, p_mid[2] + 0.045), 0.052, 0.052, M_TRIM, verts=14)
    add_cyl(f"StrutPiston_{side}", p_mid, p_top, 0.030, 0.030, M_PISTON, verts=14)
    add_box(f"StrutTopEar_{side}", p_top, (0.09, 0.08, 0.09), M_TRIM, bevel=0.007)

add_box("TowerCrown", (rx, ryc, tz_top), (0.13, rw * 2.0 + 0.06, 0.070), M_TRIM, bevel=0.008)
for tz in (0.28, 0.48, 0.80):
    add_beam(f"TowerCross_{tz:.2f}", (rx, ryc - rw + 0.04, tz), (rx, ryc + rw - 0.04, tz), 0.034, M_STEEL)
add_beam("TowerX1", (rx, ryc - rw + 0.05, 0.49), (rx, ryc + rw - 0.05, 0.80), 0.026, M_TRIM)
add_beam("TowerX2", (rx, ryc + rw - 0.05, 0.49), (rx, ryc - rw + 0.05, 0.80), 0.026, M_TRIM)
add_cyl("TowerXHub", (rx - 0.022, ryc, 0.645), (rx + 0.022, ryc, 0.645), 0.054, 0.054, M_TRIM, verts=14)
# Recessed dark gunmetal inner backing ribs inside the rear tower frame
add_box("TowerInnerBack", (rx - 0.035, ryc, 0.46), (0.026, rw * 1.82, 0.64), M_DARK)
# Subtle glowing warm amber weld-tack points at key frame joints
M_TACK = make_pbr_mat("Mat_VangWeldTack", hex_lin("#ff9d2e"), metallic=0.0, roughness=0.16, emission=hex_lin("#ff9d2e"), emission_strength=4.5)
for ti, (tx, ty, tz) in enumerate([(x_back, y_left, 0.14), (x_back, y_right, 0.14), (x_mid_r, y_right, 0.14)]):
    add_box(f"WeldTack_{ti}", (tx, ty, tz), (0.035, 0.035, 0.012), M_TACK)

# 8. Four Warm Amber Corner Beacons (#ff9d2e body + #fff2cc hot core)
beacon_locs = [
    (x_front - 0.02, y_left + 0.02,  0.135),
    (x_front - 0.01, y_right + 0.02, 0.135),
    (x_back,         y_left,         zh + 0.042),
    (x_back,         y_right,        zh + 0.042),
]
for i, (bx, by, bz) in enumerate(beacon_locs):
    add_cyl(f"BeaconBase_{i}", (bx, by, bz - 0.030), (bx, by, bz - 0.004), 0.035, 0.027, M_DARK, verts=10)
    add_cyl(f"BeaconLamp_{i}", (bx, by, bz - 0.004), (bx, by, bz + 0.044), 0.020, 0.016, M_BEACON, verts=12)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.014, location=(bx, by, bz + 0.028))
    hc = bpy.context.active_object; hc.name = f"BeaconCore_{i}"; bpy.ops.object.shade_smooth(); hc.data.materials.append(M_HOT)

# 7b. Partial Cylindrical Silo Frame (coherent with tall Drop Armory silo; zero holograms!)
silo_cx, silo_cy = -0.485, 0.082
silo_r = 0.188
for rib_i, rz in enumerate((0.34, 0.58, 0.82)):
    segs_arc = 10
    a0, a1 = math.radians(62.0), math.radians(298.0)
    for si in range(segs_arc):
        ta = a0 + (si / float(segs_arc)) * (a1 - a0)
        tb = a0 + ((si + 1) / float(segs_arc)) * (a1 - a0)
        pa = (silo_cx + math.cos(ta) * silo_r, silo_cy + math.sin(ta) * silo_r, rz)
        pb = (silo_cx + math.cos(tb) * silo_r, silo_cy + math.sin(tb) * silo_r, rz)
        add_beam(f"SiloFrame_Arc_{rib_i}_{si}", pa, pb, 0.022 if rib_i < 2 else 0.018, M_STEEL if rib_i < 2 else M_TRIM)
for pi, pdeg in enumerate((64.0, 138.0, 222.0, 296.0)):
    pa = math.radians(pdeg)
    px = silo_cx + math.cos(pa) * silo_r
    py = silo_cy + math.sin(pa) * silo_r
    add_beam(f"SiloFrame_Post_{pi}", (px, py, 0.12), (px, py, 0.92), 0.026, M_TRIM)
    add_box(f"SiloFrame_Tack_{pi}", (px, py, 0.82), (0.028, 0.028, 0.012), M_TACK)

ground_and_export(OUT_GLB, max_tris=30000)
