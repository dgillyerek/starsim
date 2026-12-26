import bpy
import bmesh
import math
import os
import sys
import numpy as np
from mathutils import Vector
from PIL import Image, ImageFilter

OUT_GLB = sys.argv[-1] if len(sys.argv) > 1 and sys.argv[-1].endswith(".glb") else "/workspace/starsim-all-assets/xenovir_rig_harvest/work/xenovir_rig_harvest_v4.glb"
TEX_DIR = os.path.join(os.path.dirname(OUT_GLB), "tex_v4")
os.makedirs(TEX_DIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = 48
scene.cycles.use_denoising = False

# glTF (x, y, z) -> Blender (x, -z, y)
def g2b(x, y, z):
    return Vector((x, -z, y))

# ============================================================================
# 1. ABDOMEN SACS (glTF translation = [-0.56, 0.52, 0] -> Blender (-0.56, 0, 0.52))
# ============================================================================
abdomen_root = bpy.data.objects.new("AbdomenSacs", None)
abdomen_root.location = g2b(-0.56, 0.52, 0.0)
scene.collection.objects.link(abdomen_root)

def abd_center_world(t):
    x = -0.80 + 0.52 * t
    y = 0.345 + 0.148 * math.sin(t * math.pi * 0.72) + 0.020 * t
    return x, y

def abd_radii(t):
    t_c = max(0.0, min(1.0, t))
    env = math.sin(math.pow(t_c, 0.66) * math.pi * 0.90)
    rz = 0.015 + 0.172 * env
    ry = 0.018 + 0.136 * env
    return ry, rz

def world_to_abd_local(gx, gy, gz):
    return g2b(gx - (-0.56), gy - 0.52, gz)

# --- 1A. Sculpted Abdomen Chitin Exoskeleton + Solid Inner Core + Dorsal Crest + Almond Socket Cage ---
def build_abdomen_chitin():
    bm = bmesh.new()

    def add_tube(pts, segs=12, cap=True, ridge_profile=0.14):
        rings = []
        n = len(pts)
        for i, (gx, gy, gz, rad) in enumerate(pts):
            p = world_to_abd_local(gx, gy, gz)
            if i == 0:
                tang = (world_to_abd_local(*pts[1][:3]) - p).normalized()
            elif i == n - 1:
                tang = (p - world_to_abd_local(*pts[-2][:3])).normalized()
            else:
                tang = (world_to_abd_local(*pts[i+1][:3]) - world_to_abd_local(*pts[i-1][:3])).normalized()
            if tang.length < 1e-6:
                tang = Vector((1, 0, 0))
            up = Vector((0, 0, 1)) if abs(tang.z) < 0.9 else Vector((1, 0, 0))
            binorm = tang.cross(up).normalized()
            norm = binorm.cross(tang).normalized()
            ring = []
            for s in range(segs):
                a = 2.0 * math.pi * s / segs
                r_mod = rad * (1.0 + ridge_profile * math.cos(2.0 * a))
                vpos = p + (binorm * math.cos(a) + norm * math.sin(a)) * r_mod
                ring.append(bm.verts.new(vpos))
            rings.append(ring)
        for i in range(n - 1):
            for s in range(segs):
                sn = (s + 1) % segs
                bm.faces.new((rings[i][s], rings[i+1][s], rings[i+1][sn], rings[i][sn]))
        if cap and len(rings) >= 2:
            bm.faces.new(list(reversed(rings[0])))
            bm.faces.new(rings[-1])

    # 0) Solid dark obsidian-violet inner abdomen body core (seals tail cone & backs up every pod socket!)
    cnu, cnv = 32, 20
    cgrid = []
    for iu in range(cnu):
        t = iu / (cnu - 1)
        cx, cy = abd_center_world(t)
        ry, rz = abd_radii(t)
        # Slightly smaller than pod surface in mid-body, full thickness near tail tip & waist
        shrink = 0.80 + 0.16 * (1.0 - math.sin(t * math.pi))
        row = []
        for iv in range(cnv):
            ang = 2.0 * math.pi * iv / cnv
            gx = cx
            gy = cy + (ry * shrink) * math.cos(ang)
            gz = (rz * shrink) * math.sin(ang)
            row.append(bm.verts.new(world_to_abd_local(gx, gy, gz)))
        cgrid.append(row)
    for iu in range(cnu - 1):
        for iv in range(cnv):
            ivn = (iv + 1) % cnv
            bm.faces.new((cgrid[iu][iv], cgrid[iu+1][iv], cgrid[iu+1][ivn], cgrid[iu][ivn]))
    bm.faces.new(list(reversed(cgrid[0])))
    bm.faces.new(cgrid[-1])

    # 1) Sleek segmented dorsal carapace cap (covering top -48..+48 deg)
    nu = 52
    nv = 22
    outer_grid = []
    inner_grid = []
    for iu in range(nu):
        t = iu / (nu - 1)
        cx, cy = abd_center_world(t)
        ry, rz = abd_radii(t)
        seg_phase = (t * 7.0) % 1.0
        seg = 0.011 * (seg_phase ** 0.65) * math.sin(t * math.pi)
        orow, irow = [], []
        for iv in range(nv):
            vf = iv / (nv - 1)
            ang = (vf - 0.5) * 2.0 * math.radians(48.0)
            edge_t = abs(vf - 0.5) * 2.0
            scallop = 0.014 * (0.5 + 0.5 * math.cos(t * math.pi * 8.0)) * (edge_t ** 1.8)
            spine_ridge = 0.016 * math.exp(-((ang / 0.22) ** 2)) * math.sin(t * math.pi)
            tail_curve = -0.024 * max(0.0, (0.14 - t) / 0.14) ** 2
            ogx = cx
            ogy = cy + (ry + 0.014 + seg) * math.cos(ang) - scallop + spine_ridge + tail_curve
            ogz = (rz + 0.010 + seg) * math.sin(ang)
            orow.append(bm.verts.new(world_to_abd_local(ogx, ogy, ogz)))

            igx = cx
            igy = cy + (ry - 0.018) * math.cos(ang) + tail_curve
            igz = (rz - 0.018) * math.sin(ang)
            irow.append(bm.verts.new(world_to_abd_local(igx, igy, igz)))
        outer_grid.append(orow)
        inner_grid.append(irow)

    for iu in range(nu - 1):
        for iv in range(nv - 1):
            bm.faces.new((outer_grid[iu][iv], outer_grid[iu+1][iv], outer_grid[iu+1][iv+1], outer_grid[iu][iv+1]))
            bm.faces.new((inner_grid[iu][iv], inner_grid[iu][iv+1], inner_grid[iu+1][iv+1], inner_grid[iu+1][iv]))
    for iu in range(nu - 1):
        bm.faces.new((outer_grid[iu][0], inner_grid[iu][0], inner_grid[iu+1][0], outer_grid[iu+1][0]))
        bm.faces.new((outer_grid[iu][-1], outer_grid[iu+1][-1], inner_grid[iu+1][-1], inner_grid[iu][-1]))
    for iv in range(nv - 1):
        bm.faces.new((outer_grid[0][iv], outer_grid[0][iv+1], inner_grid[0][iv+1], inner_grid[0][iv]))
        bm.faces.new((outer_grid[-1][iv], inner_grid[-1][iv], inner_grid[-1][iv+1], outer_grid[-1][iv+1]))

    # 2) Bold, gracefully swept-back dorsal crest spines
    spine_ts = [0.10, 0.21, 0.33, 0.46, 0.59, 0.72, 0.84, 0.93]
    for st in spine_ts:
        cx, cy = abd_center_world(st)
        ry, rz = abd_radii(st)
        h = 0.038 + 0.034 * math.sin(st * math.pi)
        base_r = 0.018 + 0.007 * math.sin(st * math.pi)
        pts = []
        for k in range(8):
            f = k / 7.0
            sx = cx - 0.050 * (f ** 1.4)
            sy = cy + ry + 0.012 + h * f - 0.010 * (f ** 2)
            sr = base_r * ((1.0 - f) ** 0.82) + 0.0018
            pts.append((sx, sy, 0.0, sr))
        add_tube(pts, segs=8, cap=True, ridge_profile=0.26)

    # Secondary paired dorsolateral chitin ridges
    for side in (-1.0, 1.0):
        for st in [0.22, 0.39, 0.57, 0.75]:
            cx, cy = abd_center_world(st)
            ry, rz = abd_radii(st)
            pts = []
            for k in range(6):
                f = k / 5.0
                ang = math.radians(26.0 + 18.0 * f)
                sx = cx - 0.030 * f
                sy = cy + (ry + 0.019) * math.cos(ang) + 0.008 * math.sin(f * math.pi)
                sz = side * (rz + 0.015) * math.sin(ang)
                pts.append((sx, sy, sz, 0.012 * (1.0 - 0.60 * f)))
            add_tube(pts, segs=7, cap=True)

    # Sharp curved downward-hooked rear tail stinger
    stinger_pts = []
    for k in range(9):
        f = k / 8.0
        sx = -0.78 - 0.108 * f
        sy = 0.348 - 0.058 * (f ** 1.75)
        sr = 0.028 * ((1.0 - f) ** 0.86) + 0.0015
        stinger_pts.append((sx, sy, 0.0, sr))
    add_tube(stinger_pts, segs=10, cap=True)

    # 3) Sculpted organic chitin socket webbing framing BOTH tall upper & plump lower sac rows!
    for side in (-1.0, 1.0):
        pts_top, pts_mid, pts_bot = [], [], []
        for k in range(28):
            t = 0.06 + 0.88 * (k / 27.0)
            cx, cy = abd_center_world(t)
            ry, rz = abd_radii(t)
            scale = 0.68 + 0.32 * math.sin(t * math.pi)
            # Upper brow arch (ang ~ 47 deg)
            a_top = math.radians(47.0)
            pts_top.append((cx, cy + (ry + 0.018) * math.cos(a_top), side * (rz + 0.024) * math.sin(a_top), 0.0175 * scale))
            # Mid-flank horizontal chitin keel (ang ~ 94 deg so lower pods have generous room!)
            a_mid = math.radians(94.0)
            pts_mid.append((cx, cy + (ry + 0.018) * math.cos(a_mid), side * (rz + 0.027) * math.sin(a_mid), 0.0170 * scale))
            # Lower ventral rim rib (ang ~ 146 deg)
            a_bot = math.radians(146.0)
            pts_bot.append((cx, cy + (ry + 0.015) * math.cos(a_bot), side * (rz + 0.022) * math.sin(a_bot), 0.0145 * scale))
        add_tube(pts_top, segs=12, cap=True, ridge_profile=0.16)
        add_tube(pts_mid, segs=12, cap=True, ridge_profile=0.18)
        add_tube(pts_bot, segs=10, cap=True, ridge_profile=0.14)

        # 5 curved organic vertical chitin ribs with flared almond socket junctions
        rib_ts = [0.14, 0.33, 0.54, 0.74, 0.90]
        for rt in rib_ts:
            rpts = []
            for k in range(17):
                f = k / 16.0
                ang = math.radians(44.0 + 104.0 * f)
                t_cur = rt + 0.032 * math.sin(f * math.pi) - 0.020 * f
                cx, cy = abd_center_world(t_cur)
                ry, rz = abd_radii(t_cur)
                junc = 1.0 + 0.25 * (math.exp(-((f - 0.50)/0.14)**2) + math.exp(-((f - 0.05)/0.14)**2))
                rad_thick = 0.0155 * junc * (0.72 + 0.28 * math.sin(rt * math.pi))
                rpts.append((cx, cy + (ry + 0.020) * math.cos(ang), side * (rz + 0.028) * math.sin(ang), rad_thick))
            add_tube(rpts, segs=12, cap=True, ridge_profile=0.18)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("AbdomenChitinRibs")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("AbdomenChitinRibs", mesh)
    obj.parent = abdomen_root
    scene.collection.objects.link(obj)
    for p in mesh.polygons:
        p.use_smooth = True
    return obj

# --- 1B. Plump, Jewel-like Bioluminescent Abdomen Sac Pods (Upper 4 + Lower 3 per side) ---
def build_abdomen_sacs():
    bm = bmesh.new()

    def add_sac_pod(t_center, ang_deg, side, len_x, rad_y, rad_z, tilt_z_deg=0.0, z_inset=-0.018):
        cx, cy = abd_center_world(t_center)
        ry, rz = abd_radii(t_center)
        ang = math.radians(ang_deg)
        px = cx
        py = cy + (ry - 0.008) * math.cos(ang)
        pz = side * (rz + z_inset) * math.sin(ang)

        ret = bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=18, radius=1.0)
        tilt = math.radians(tilt_z_deg)
        cos_t, sin_t = math.cos(tilt), math.sin(tilt)
        for v in ret['verts']:
            x, y, z = v.co.x, v.co.y, v.co.z
            almond = 1.0 - 0.14 * (y * y)
            lx = x * len_x * almond
            ly = y * rad_y
            lz = z * rad_z
            rx = lx * cos_t - ly * sin_t
            ry_v = lx * sin_t + ly * cos_t
            if side * lz > 0:
                lz *= 1.10
            v.co = world_to_abd_local(px + rx, py + ry_v, pz + lz)

    # 4 tall, plump upper-flank pods (ang ~ 71 deg)
    upper_pods = [
        (0.23, 71.0, 0.048, 0.068, 0.065, 18.0, -0.018),
        (0.43, 71.0, 0.060, 0.088, 0.078, 12.0, -0.018),
        (0.64, 71.0, 0.062, 0.092, 0.080, 5.0,  -0.018),
        (0.82, 71.0, 0.048, 0.068, 0.064, -5.0, -0.018),
    ]
    # 3 plump, prominent lower-flank pods (ang ~ 121 deg, fuller & prouder like concept art!)
    lower_pods = [
        (0.32, 121.0, 0.055, 0.066, 0.068, 14.0, -0.008),
        (0.53, 121.0, 0.066, 0.078, 0.076, 7.0,  -0.008),
        (0.72, 121.0, 0.058, 0.070, 0.070, -2.0, -0.008),
    ]
    for side in (-1.0, 1.0):
        for t, ang, lx, ry_p, rz_p, tilt, zin in upper_pods:
            add_sac_pod(t, ang, side, lx, ry_p, rz_p, tilt, zin)
        for t, ang, lx, ry_p, rz_p, tilt, zin in lower_pods:
            add_sac_pod(t, ang, side, lx, ry_p, rz_p, tilt, zin)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("AbdomenMembrane")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("AbdomenMembrane", mesh)
    obj.parent = abdomen_root
    scene.collection.objects.link(obj)
    for p in mesh.polygons:
        p.use_smooth = True
    return obj

# ============================================================================
# 2. GILL VENTS (glTF origin [0, 0, 0], nestled flush in Forager neck crease!)
# ============================================================================
gill_root = bpy.data.objects.new("GillVents", None)
gill_root.location = Vector((0.0, 0.0, 0.0))
scene.collection.objects.link(gill_root)

def neck_surface(u, v_row):
    gx = 0.295 + 0.160 * u
    gy_mid = 0.598 - 0.042 * u - 0.008 * math.sin(u * math.pi)
    height_env = math.sin(max(0.0, min(1.0, u)) * math.pi) ** 0.55
    row_sep = 0.018 * (0.18 + 0.82 * height_env)
    gy = gy_mid + v_row * row_sep
    gz_base = 0.164 * ((1.0 - u) ** 1.15) + 0.104 * (1.0 - (1.0 - u) ** 1.15)
    gz = gz_base - 0.004 * v_row
    return gx, gy, gz

def build_gill_chitin():
    bm = bmesh.new()

    def add_gill_tube(pts, segs=8, cap=True):
        rings = []
        n = len(pts)
        for i, (gx, gy, gz, rad) in enumerate(pts):
            p = g2b(gx, gy, gz)
            if i == 0:
                tang = (g2b(*pts[1][:3]) - p).normalized()
            elif i == n - 1:
                tang = (p - g2b(*pts[-2][:3])).normalized()
            else:
                tang = (g2b(*pts[i+1][:3]) - g2b(*pts[i-1][:3])).normalized()
            if tang.length < 1e-6:
                tang = Vector((1, 0, 0))
            up = Vector((0, 0, 1)) if abs(tang.z) < 0.9 else Vector((1, 0, 0))
            binorm = tang.cross(up).normalized()
            norm = binorm.cross(tang).normalized()
            ring = []
            for s in range(segs):
                a = 2.0 * math.pi * s / segs
                vpos = p + (binorm * math.cos(a) + norm * math.sin(a)) * rad
                ring.append(bm.verts.new(vpos))
            rings.append(ring)
        for i in range(n - 1):
            for s in range(segs):
                sn = (s + 1) % segs
                bm.faces.new((rings[i][s], rings[i+1][s], rings[i+1][sn], rings[i][sn]))
        if cap and len(rings) >= 2:
            bm.faces.new(list(reversed(rings[0])))
            bm.faces.new(rings[-1])

    for side in (-1.0, 1.0):
        nu, nv = 18, 10
        pgrid = []
        for iu in range(nu):
            u = iu / (nu - 1)
            row = []
            for iv in range(nv):
                v = -1.55 + 3.10 * (iv / (nv - 1))
                gx, gy, gz = neck_surface(u, v * 0.85)
                row.append(bm.verts.new(g2b(gx, gy, side * (gz - 0.007))))
            pgrid.append(row)
        for iu in range(nu - 1):
            for iv in range(nv - 1):
                if side > 0:
                    bm.faces.new((pgrid[iu][iv], pgrid[iu+1][iv], pgrid[iu+1][iv+1], pgrid[iu][iv+1]))
                else:
                    bm.faces.new((pgrid[iu][iv], pgrid[iu][iv+1], pgrid[iu+1][iv+1], pgrid[iu+1][iv]))

        for v_val, r_base in [(1.55, 0.0082), (0.0, 0.0062), (-1.55, 0.0072)]:
            pts = []
            for k in range(18):
                u = k / 17.0
                gx, gy, gz = neck_surface(u, v_val * 0.88)
                taper = 0.40 + 0.60 * math.sin(u * math.pi)
                pts.append((gx, gy, side * (gz + 0.004), r_base * taper))
            add_gill_tube(pts, segs=8, cap=True)

        for ci in range(1, 7):
            u = ci / 7.0
            pts = []
            for k in range(7):
                v = -1.50 + 3.00 * (k / 6.0)
                gx, gy, gz = neck_surface(u, v * 0.88)
                gx += 0.003 * v
                taper = 0.65 + 0.35 * math.sin(u * math.pi)
                pts.append((gx, gy, side * (gz + 0.005), 0.0042 * taper))
            add_gill_tube(pts, segs=6, cap=True)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("GillChitinHousing")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("GillChitinHousing", mesh)
    obj.parent = gill_root
    scene.collection.objects.link(obj)
    for p in mesh.polygons:
        p.use_smooth = True
    return obj

def build_gill_slits():
    bm = bmesh.new()
    for side in (-1.0, 1.0):
        for row_v in (-0.75, 0.75):
            for ci in range(6):
                u = 0.12 + 0.76 * (ci / 5.0)
                gx, gy, gz = neck_surface(u, row_v)
                gx2, gy2, gz2 = neck_surface(min(1.0, u + 0.04), row_v)
                yaw = math.atan2(side * (gz2 - gz), gx2 - gx)
                env = 0.58 + 0.42 * math.sin(u * math.pi)
                rx = 0.0085 * env
                ry = 0.0112 * env
                rz = 0.0068 * env

                ret = bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=10, radius=1.0)
                cyaw, syaw = math.cos(yaw), math.sin(yaw)
                for v in ret['verts']:
                    lx = v.co.x * rx
                    ly = v.co.y * ry
                    lz = v.co.z * rz
                    wx = lx * cyaw - lz * syaw
                    wz = lx * syaw + lz * cyaw
                    v.co = g2b(gx + wx, gy + ly, side * (gz + 0.001) + wz)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("GillMembrane")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("GillMembrane", mesh)
    obj.parent = gill_root
    scene.collection.objects.link(obj)
    for p in mesh.polygons:
        p.use_smooth = True
    return obj

chitin_abd = build_abdomen_chitin()
sacs_abd = build_abdomen_sacs()
chitin_gill = build_gill_chitin()
slits_gill = build_gill_slits()

# ============================================================================
# 3. SMART UV UNWRAP + CYCLES AO BAKING
# ============================================================================
def smart_uv(obj, margin=0.02):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=margin, correct_aspect=True)
    bpy.ops.object.mode_set(mode='OBJECT')

for o in [chitin_abd, sacs_abd, chitin_gill, slits_gill]:
    smart_uv(o, margin=0.02)

def bake_channel(obj, size, out_path, mode):
    img = bpy.data.images.new(f"{mode}_{obj.name}", width=size, height=size, alpha=False)
    img.colorspace_settings.name = 'Non-Color'
    mat = bpy.data.materials.new(f"Bake_{mode}_{obj.name}")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    em_n = nt.nodes.new("ShaderNodeEmission")
    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.image = img
    tex_n.select = True
    nt.nodes.active = tex_n

    if mode == "AO":
        ao_n = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao_n.samples = 16
        ao_n.inputs["Distance"].default_value = 0.045 if "Gill" in obj.name else 0.11
        nt.links.new(ao_n.outputs["AO"], em_n.inputs["Color"])
    else:
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        src = geom.outputs["Position"] if mode == "POS" else geom.outputs["Normal"]
        vec_add = nt.nodes.new("ShaderNodeVectorMath")
        vec_add.operation = 'ADD'
        vec_add.inputs[1].default_value = (1.0, 1.0, 1.0)
        vec_mul = nt.nodes.new("ShaderNodeVectorMath")
        vec_mul.operation = 'SCALE'
        vec_mul.inputs["Scale"].default_value = 0.5
        nt.links.new(src, vec_add.inputs[0])
        nt.links.new(vec_add.outputs["Vector"], vec_mul.inputs[0])
        nt.links.new(vec_mul.outputs["Vector"], em_n.inputs["Color"])

    nt.links.new(em_n.outputs["Emission"], out_n.inputs["Surface"])
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.bake(type='EMIT', margin=8, use_clear=True)
    img.filepath_raw = out_path
    img.file_format = 'PNG'
    img.save()
    return out_path

print("Baking Cycles AO & geometry maps...")
bake_specs = [
    (chitin_abd,  1024, "abd_chitin"),
    (sacs_abd,    1024, "abd_sacs"),
    (chitin_gill,  512, "gill_chitin"),
    (slits_gill,   512, "gill_slits"),
]
bakes = {}
for obj, sz, pref in bake_specs:
    bakes[pref] = {
        "ao":  bake_channel(obj, sz, os.path.join(TEX_DIR, f"ao_{pref}.png"), "AO"),
        "pos": bake_channel(obj, sz, os.path.join(TEX_DIR, f"pos_{pref}.png"), "POS"),
        "nrm": bake_channel(obj, sz, os.path.join(TEX_DIR, f"nrm_{pref}.png"), "NORM"),
    }

# ============================================================================
# 4. SYNTHESIZE RICH OBSIDIAN-VIOLET CHITIN + JEWEL-LIKE BIOLUMINESCENT PBR
# ============================================================================
def load_f32(path):
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.float32) / 255.0

def save_rgb(arr, path):
    Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), "RGB").save(path, optimize=True)

def fbm_3d(pos, freq=26.0):
    x, y, z = pos[..., 0] * freq, pos[..., 1] * freq, pos[..., 2] * freq
    n1 = np.sin(x * 1.3 + np.cos(y * 1.7 + z * 0.9)) * np.cos(z * 1.5 + np.sin(x * 1.1))
    n2 = np.sin(x * 2.9 - y * 2.3 + np.sin(z * 3.1)) * np.cos(y * 2.7 + z * 2.1)
    n3 = np.sin(x * 6.1 + z * 5.7 + np.cos(y * 6.3))
    return (0.55 * n1 + 0.30 * n2 + 0.15 * n3) * 0.5 + 0.5

def make_tangent_normal_from_height(h, strength=1.1):
    gx = np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)
    gy = np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)
    nx = -gx * strength
    ny = -gy * strength
    nz = np.ones_like(h)
    ln = np.sqrt(nx*nx + ny*ny + nz*nz) + 1e-6
    return np.stack([nx/ln * 0.5 + 0.5, ny/ln * 0.5 + 0.5, nz/ln * 0.5 + 0.5], axis=-1)

def synth_chitin_pbr(prefix, b, dorsal_spine_tips=True, darker=False):
    ao = load_f32(b["ao"])[..., 0]
    pos = load_f32(b["pos"]) * 2.0 - 1.0
    nrm = load_f32(b["nrm"]) * 2.0 - 1.0
    noise = fbm_3d(pos, freq=24.0)
    fine = fbm_3d(pos, freq=58.0)

    if darker:
        crevice_col = np.array([0.016, 0.011, 0.028], dtype=np.float32)
        mid_col     = np.array([0.062, 0.046, 0.098], dtype=np.float32)
        crest_col   = np.array([0.155, 0.125, 0.225], dtype=np.float32)
    else:
        # Rich obsidian-violet / dark amethyst-charcoal matching Xenovir concept art!
        crevice_col = np.array([0.024, 0.015, 0.042], dtype=np.float32)
        mid_col     = np.array([0.096, 0.068, 0.145], dtype=np.float32)
        crest_col   = np.array([0.220, 0.172, 0.305], dtype=np.float32)
    plum_tip = np.array([0.440, 0.110, 0.265], dtype=np.float32)

    ao_c = np.clip((ao - 0.14) / 0.86, 0.0, 1.0)
    up_mask = np.clip(nrm[..., 2] * 0.5 + 0.5, 0.0, 1.0)
    ridge = np.clip(ao_c * 0.65 + up_mask * 0.35 + (noise - 0.5) * 0.08, 0.0, 1.0)

    col = crevice_col * (1.0 - ao_c[..., None]) + mid_col * ao_c[..., None]
    col = col * (1.0 - (ridge ** 2.5)[..., None]) + crest_col * (ridge ** 2.5)[..., None]

    if dorsal_spine_tips:
        spine_mask = np.clip((pos[..., 2] - 0.63) / 0.045, 0.0, 1.0) * np.clip(1.0 - np.abs(pos[..., 1]) / 0.028, 0.0, 1.0) * ao_c
        col = col * (1.0 - spine_mask[..., None] * 0.70) + plum_tip * (spine_mask[..., None] * 0.70)

    col *= (0.93 + 0.14 * noise[..., None])

    # Smooth glossy chitin armor crests with matte dark crevices
    rough = np.clip(0.54 - 0.34 * ao_c - 0.10 * (ridge ** 1.6) + (fine - 0.5) * 0.04, 0.15, 0.68)
    metal = np.clip(0.10 + 0.18 * (ao_c * ridge), 0.06, 0.30)
    orm = np.stack([np.clip(ao, 0.0, 1.0), rough, metal], axis=-1)

    height = 0.65 * noise + 0.35 * fine
    tnrm = make_tangent_normal_from_height(height, strength=1.05)

    bc_p = os.path.join(TEX_DIR, f"{prefix}_basecolor.png")
    orm_p = os.path.join(TEX_DIR, f"{prefix}_orm.png")
    nrm_p = os.path.join(TEX_DIR, f"{prefix}_normal.png")
    save_rgb(col, bc_p); save_rgb(orm, orm_p); save_rgb(tnrm, nrm_p)
    return bc_p, orm_p, nrm_p

abd_chitin_maps = synth_chitin_pbr("abd_chitin", bakes["abd_chitin"], dorsal_spine_tips=True, darker=False)
gill_chitin_maps = synth_chitin_pbr("gill_chitin", bakes["gill_chitin"], dorsal_spine_tips=False, darker=True)

def synth_sac_pbr(b):
    ao = load_f32(b["ao"])[..., 0]
    pos = load_f32(b["pos"]) * 2.0 - 1.0
    nrm = load_f32(b["nrm"]) * 2.0 - 1.0
    ao_im = Image.fromarray(np.clip(ao * 255, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=3))
    ao_s = np.asarray(ao_im, dtype=np.float32) / 255.0

    vein = fbm_3d(pos, freq=38.0)
    fine = fbm_3d(pos, freq=82.0)
    outward = np.clip(np.abs(nrm[..., 1]) * 0.86 + np.clip(nrm[..., 2], -0.2, 1.0) * 0.14, 0.0, 1.0)

    core = np.clip((ao_s - 0.30) / 0.64, 0.0, 1.0) * (0.28 + 0.72 * (outward ** 1.45))
    core = np.clip(core + (vein - 0.5) * 0.14, 0.0, 1.0)

    rim_col = np.array([0.008, 0.048, 0.078], dtype=np.float32)
    mid_col = np.array([0.022, 0.480, 0.465], dtype=np.float32)
    hot_col = np.array([0.420, 0.960, 0.910], dtype=np.float32)

    t1 = np.clip(core * 1.45, 0.0, 1.0)[..., None]
    t2 = (np.clip((core - 0.64) / 0.36, 0.0, 1.0) ** 1.75)[..., None]

    base_col = rim_col * (1.0 - t1) + mid_col * t1
    base_col = base_col * (1.0 - t2) + hot_col * t2
    base_col *= (0.86 + 0.28 * vein[..., None])

    em_mask = (np.clip((core - 0.20) / 0.80, 0.0, 1.0) ** 1.55)[..., None]
    em_col = (mid_col * (1.0 - t2) + hot_col * t2) * em_mask * (0.85 + 0.25 * vein[..., None])

    rough = np.clip(0.12 + 0.26 * (1.0 - core) + (fine - 0.5) * 0.04, 0.10, 0.44)
    orm = np.stack([np.clip(ao_s, 0.0, 1.0), rough, np.full_like(rough, 0.02)], axis=-1)
    tnrm = make_tangent_normal_from_height(0.65 * vein + 0.35 * fine, strength=0.95)

    bc_p = os.path.join(TEX_DIR, "abd_sac_basecolor.png")
    em_p = os.path.join(TEX_DIR, "abd_sac_emissive.png")
    orm_p = os.path.join(TEX_DIR, "abd_sac_orm.png")
    nrm_p = os.path.join(TEX_DIR, "abd_sac_normal.png")
    save_rgb(base_col, bc_p); save_rgb(em_col, em_p); save_rgb(orm, orm_p); save_rgb(tnrm, nrm_p)
    return bc_p, em_p, orm_p, nrm_p

abd_sac_maps = synth_sac_pbr(bakes["abd_sacs"])

def synth_gill_pbr(b):
    ao = load_f32(b["ao"])[..., 0]
    nrm = load_f32(b["nrm"]) * 2.0 - 1.0
    outward = np.clip(np.abs(nrm[..., 1]), 0.0, 1.0)
    core = np.clip(((ao - 0.26) / 0.68) * (0.28 + 0.72 * (outward ** 1.3)), 0.0, 1.0)

    rim_col = np.array([0.008, 0.075, 0.130], dtype=np.float32)
    mid_col = np.array([0.040, 0.660, 0.880], dtype=np.float32)
    hot_col = np.array([0.560, 0.960, 1.000], dtype=np.float32)

    t1 = np.clip(core * 1.4, 0.0, 1.0)[..., None]
    t2 = (np.clip((core - 0.52) / 0.48, 0.0, 1.0) ** 1.6)[..., None]
    base_col = rim_col * (1.0 - t1) + mid_col * t1
    base_col = base_col * (1.0 - t2) + hot_col * t2

    em_mask = (np.clip((core - 0.16) / 0.84, 0.0, 1.0) ** 1.4)[..., None]
    em_col = (mid_col * (1.0 - t2) + hot_col * t2) * em_mask

    rough = np.clip(0.15 + 0.22 * (1.0 - core), 0.14, 0.42)
    orm = np.stack([np.clip(ao, 0.0, 1.0), rough, np.full_like(rough, 0.02)], axis=-1)

    bc_p = os.path.join(TEX_DIR, "gill_basecolor.png")
    em_p = os.path.join(TEX_DIR, "gill_emissive.png")
    orm_p = os.path.join(TEX_DIR, "gill_orm.png")
    save_rgb(base_col, bc_p); save_rgb(em_col, em_p); save_rgb(orm, orm_p)
    return bc_p, em_p, orm_p

gill_slit_maps = synth_gill_pbr(bakes["gill_slits"])

# ============================================================================
# 5. WIRE GLTF PBR MATERIALS
# ============================================================================
def build_pbr_mat(name, bc_path, orm_path, nrm_path=None, em_path=None, em_strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

    bc_tex = nt.nodes.new("ShaderNodeTexImage")
    bc_tex.image = bpy.data.images.load(bc_path)
    nt.links.new(bc_tex.outputs["Color"], bsdf.inputs["Base Color"])

    orm_img = bpy.data.images.load(orm_path)
    orm_img.colorspace_settings.name = 'Non-Color'
    orm_tex = nt.nodes.new("ShaderNodeTexImage")
    orm_tex.image = orm_img
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(orm_tex.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    ng = bpy.data.node_groups.get("glTF Material Output") or bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    if "Occlusion" not in [i.name for i in ng.interface.items_tree]:
        ng.interface.new_socket(name="Occlusion", in_out='INPUT', socket_type='NodeSocketFloat')
    gltf_out = nt.nodes.new("ShaderNodeGroup")
    gltf_out.node_tree = ng
    nt.links.new(sep.outputs["Red"], gltf_out.inputs["Occlusion"])

    if nrm_path:
        nrm_img = bpy.data.images.load(nrm_path)
        nrm_img.colorspace_settings.name = 'Non-Color'
        nrm_tex = nt.nodes.new("ShaderNodeTexImage")
        nrm_tex.image = nrm_img
        nrm_map = nt.nodes.new("ShaderNodeNormalMap")
        nrm_map.inputs["Strength"].default_value = 0.78
        nt.links.new(nrm_tex.outputs["Color"], nrm_map.inputs["Color"])
        nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

    if em_path and em_strength > 0:
        em_tex = nt.nodes.new("ShaderNodeTexImage")
        em_tex.image = bpy.data.images.load(em_path)
        nt.links.new(em_tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = em_strength

    return mat

mat_abd_chitin = build_pbr_mat("VioletChitin", abd_chitin_maps[0], abd_chitin_maps[1], abd_chitin_maps[2])
mat_gill_chitin = build_pbr_mat("GillVioletChitin", gill_chitin_maps[0], gill_chitin_maps[1], gill_chitin_maps[2])
mat_abd_sac = build_pbr_mat("AbdomenSacMat", abd_sac_maps[0], abd_sac_maps[2], abd_sac_maps[3], em_path=abd_sac_maps[1], em_strength=0.78)
mat_gill_slit = build_pbr_mat("GillMembrane", gill_slit_maps[0], gill_slit_maps[2], None, em_path=gill_slit_maps[1], em_strength=1.40)

chitin_abd.data.materials.clear(); chitin_abd.data.materials.append(mat_abd_chitin)
sacs_abd.data.materials.clear(); sacs_abd.data.materials.append(mat_abd_sac)
chitin_gill.data.materials.clear(); chitin_gill.data.materials.append(mat_gill_chitin)
slits_gill.data.materials.clear(); slits_gill.data.materials.append(mat_gill_slit)

# ============================================================================
# 6. EXPORT GLB
# ============================================================================
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format='GLB',
    use_selection=True,
    export_apply=False,
    export_yup=True,
    export_normals=True,
    export_texcoords=True,
    export_materials='EXPORT',
    export_image_format='AUTO',
)
print("EXPORTED:", OUT_GLB, "SIZE:", os.path.getsize(OUT_GLB))
