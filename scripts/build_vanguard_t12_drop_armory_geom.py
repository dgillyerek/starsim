import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Vector

# ==============================================================================
# Vanguard Drop Armory (T1/T2) — Tall Cylindrical Silo Remodel (Round 3, v2)
# Preserves main bunker, underground stairwell (dropArmoryStairs.ts), node names,
# footprint, +X forward, Y=0 ground plane, <20k tris.
# ==============================================================================

def hex_srgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i+2], 16) / 255.0 for i in (0, 2, 4))

def regrade_hull_albedo(img):
    """Deepen washed-out pale blue into rich Vanguard cobalt and add crisp industrial contrast in numpy."""
    w, h = img.size[0], img.size[1]
    if w == 0 or h == 0:
        return
    arr = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    arr = arr.reshape((h, w, 4))
    rgb = np.clip(arr[:, :, :3], 0.0, 1.0)

    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    blue_excess = np.clip((b - r - 0.03) / 0.14, 0.0, 1.0) * np.clip((b - g * 0.96) / 0.10, 0.0, 1.0)

    # Richer contrast & slightly warmer weathered ceramic
    rgb_graded = np.power(np.clip(rgb, 1e-6, 1.0), 1.12)
    rgb_graded[:, :, 0] *= 0.90
    rgb_graded[:, :, 1] *= 0.86
    rgb_graded[:, :, 2] *= 0.79

    # Deepen cobalt trim toward plate's industrial cobalt (#416b9c)
    cobalt_r = rgb_graded[:, :, 0] * 0.68
    cobalt_g = rgb_graded[:, :, 1] * 0.85
    cobalt_b = np.clip(rgb_graded[:, :, 2] * 0.95, 0.0, 1.0)

    rgb_out = rgb_graded.copy()
    rgb_out[:, :, 0] = rgb_graded[:, :, 0] * (1.0 - blue_excess) + cobalt_r * blue_excess
    rgb_out[:, :, 1] = rgb_graded[:, :, 1] * (1.0 - blue_excess) + cobalt_g * blue_excess
    rgb_out[:, :, 2] = rgb_graded[:, :, 2] * (1.0 - blue_excess) + cobalt_b * blue_excess

    arr[:, :, :3] = np.clip(rgb_out, 0.0, 1.0)
    img.pixels.foreach_set(arr.ravel())
    img.pack()

def make_silo_liner_mat(name="Mat_SiloScorchedLiner", res=512):
    """Weathered scorched gunmetal chute interior with vertical seams & warm top-rim soot/rust (sRGB image)."""
    img = bpy.data.images.new(name + "_Albedo", width=res, height=res, alpha=False)
    yy, xx = np.mgrid[0:res, 0:res].astype(np.float32)
    u = xx / float(res)
    v = yy / float(res)  # 0=bottom, 1=top

    base = np.array(hex_srgb("#4c5056"), dtype=np.float32)
    rust = np.array(hex_srgb("#664e3e"), dtype=np.float32)
    soot = np.array(hex_srgb("#282a2e"), dtype=np.float32)

    vseam = (np.abs((u * 8.0) % 1.0 - 0.5) > 0.475).astype(np.float32)
    hseam = (np.abs((v * 4.0) % 1.0 - 0.5) > 0.478).astype(np.float32)
    seam = np.clip(vseam + hseam, 0.0, 1.0)

    n = (0.45 * np.sin(u * 25.1 + 1.3) * np.cos(v * 18.8 - 0.7)
       + 0.35 * np.sin(u * 56.5 - v * 31.4 + 2.1)
       + 0.20 * np.cos(u * 100.5 + v * 62.8))

    top_rust = np.clip((v - 0.50) / 0.50, 0.0, 1.0) * (0.45 + 0.35 * np.clip(n + 0.3, 0.0, 1.0))
    bot_soot = np.clip((0.45 - v) / 0.45, 0.0, 1.0) * 0.50

    rgb = base[None, None, :] * (0.88 + 0.16 * n[:, :, None])
    rgb = rgb * (1.0 - top_rust[:, :, None]) + rust[None, None, :] * top_rust[:, :, None]
    rgb = rgb * (1.0 - bot_soot[:, :, None]) + soot[None, None, :] * bot_soot[:, :, None]
    rgb *= (1.0 - 0.35 * seam[:, :, None])

    rgba = np.ones((res, res, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()

    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = 0.55
    bsdf.inputs["Roughness"].default_value = 0.56
    return mat

def make_weathered_mat(name, base_hex, edge_hex, metallic=0.35, roughness=0.48, res=256, seed=7):
    """Weathered PBR material using sRGB values directly into an sRGB image (no double-gamma!)."""
    img = bpy.data.images.new(name + "_Albedo", width=res, height=res, alpha=False)
    yy, xx = np.mgrid[0:res, 0:res].astype(np.float32)
    u = xx / float(res)
    v = yy / float(res)
    b = np.array(hex_srgb(base_hex), dtype=np.float32)
    e = np.array(hex_srgb(edge_hex), dtype=np.float32)
    n1 = np.sin(u * 18.8 + seed) * np.cos(v * 18.8 - seed * 0.7)
    n2 = np.sin(u * 50.2 - v * 37.7 + seed * 1.4)
    grime = np.clip(0.5 + 0.28 * n1 + 0.18 * n2, 0.0, 1.0)
    seam = ((np.abs(u - 0.5) > 0.47) | (np.abs(v - 0.5) > 0.47)).astype(np.float32)
    rgb = b[None, None, :] * (0.90 + 0.14 * grime[:, :, None])
    rgb = rgb * (1.0 - 0.28 * seam[:, :, None]) + e[None, None, :] * (0.28 * seam[:, :, None])
    rgba = np.ones((res, res, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb, 0.0, 1.0)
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

def apply_box_uvs(obj, scale=1.5):
    """Assign clean box-projected UVs directly in bmesh (works headless without view3d context)."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            co = lp.vert.co
            if az >= ax and az >= ay:
                lp[uv_layer].uv = (co.x * scale, co.y * scale)
            elif ax >= ay:
                lp[uv_layer].uv = (co.y * scale, co.z * scale)
            else:
                lp[uv_layer].uv = (co.x * scale, co.z * scale)
    bm.to_mesh(obj.data)
    bm.free()

def add_box(name, loc, dims, mat, rot=(0.0, 0.0, 0.0), bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    o.scale = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel > 0.0:
        mod = o.modifiers.new("Bev", 'BEVEL')
        mod.width = bevel
        mod.segments = 1
        bpy.ops.object.modifier_apply(modifier=mod.name)
    apply_box_uvs(o, scale=1.6)
    o.data.materials.append(mat)
    return o

def add_cyl_between(name, p0, p1, r0, r1, mat, verts=14):
    v0, v1 = Vector(p0), Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
        return None
    mid = (v0 + v1) * 0.5
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r0, radius2=r1, depth=length, location=mid)
    o = bpy.context.active_object
    o.name = name
    o.rotation_mode = 'QUATERNION'
    o.rotation_quaternion = dv.normalized().to_track_quat('Z', 'Y')
    bpy.ops.object.shade_smooth()
    apply_box_uvs(o, scale=2.0)
    o.data.materials.append(mat)
    return o

def add_open_silo_shell(name, cx, cy, z0, z1, r_in, r_out, open_half_deg, segs, mat):
    mesh = bpy.data.meshes.new(name + "_Mesh")
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    a_start = math.radians(open_half_deg)
    a_end = math.radians(360.0 - open_half_deg)
    z_levels = [z0, z0 + 0.05, z1 - 0.05, z1]
    n_z = len(z_levels)
    n_a = segs + 1

    in_v, out_v = [], []
    for iz, zv in enumerate(z_levels):
        ri = r_in + (0.006 if iz == n_z - 1 else 0.0)
        ro = r_out + (0.010 if iz == n_z - 2 else (0.003 if iz == n_z - 1 else 0.0))
        row_i, row_o = [], []
        for ia in range(n_a):
            t = ia / float(segs)
            ang = a_start + t * (a_end - a_start)
            ca, sa = math.cos(ang), math.sin(ang)
            row_i.append(bm.verts.new((cx + ca * ri, cy + sa * ri, zv)))
            row_o.append(bm.verts.new((cx + ca * ro, cy + sa * ro, zv)))
        in_v.append(row_i)
        out_v.append(row_o)

    def set_uv(face, u0, u1, v0, v1):
        for lp, uv in zip(face.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
            lp[uv_layer].uv = uv

    for iz in range(n_z - 1):
        v0 = (z_levels[iz] - z0) / (z1 - z0)
        v1 = (z_levels[iz + 1] - z0) / (z1 - z0)
        for ia in range(segs):
            u0 = ia / float(segs); u1 = (ia + 1) / float(segs)
            set_uv(bm.faces.new((out_v[iz][ia], out_v[iz][ia+1], out_v[iz+1][ia+1], out_v[iz+1][ia])), u0, u1, v0, v1)
            set_uv(bm.faces.new((in_v[iz][ia+1], in_v[iz][ia], in_v[iz+1][ia], in_v[iz+1][ia+1])), u0, u1, v0, v1)

    for ia in range(segs):
        u0 = ia / float(segs); u1 = (ia + 1) / float(segs)
        set_uv(bm.faces.new((out_v[-1][ia], out_v[-1][ia+1], in_v[-1][ia+1], in_v[-1][ia])), u0, u1, 0.95, 1.0)
        set_uv(bm.faces.new((in_v[0][ia], in_v[0][ia+1], out_v[0][ia+1], out_v[0][ia])), u0, u1, 0.0, 0.05)

    for iz in range(n_z - 1):
        v0 = (z_levels[iz] - z0) / (z1 - z0)
        v1 = (z_levels[iz + 1] - z0) / (z1 - z0)
        set_uv(bm.faces.new((in_v[iz][0], out_v[iz][0], out_v[iz+1][0], in_v[iz+1][0])), 0.0, 0.05, v0, v1)
        set_uv(bm.faces.new((out_v[iz][-1], in_v[iz][-1], in_v[iz+1][-1], out_v[iz+1][-1])), 0.95, 1.0, v0, v1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    mesh.materials.append(mat)
    return obj

def build(src_glb, out_glb):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src_glb)
    bpy.context.view_layer.update()

    # 1. Regrade main bunker hull albedo AND calibrate metallic-roughness in numpy
    #    (cuts harsh specular glare on ceramic armor so PBR response matches concept plate's matte-satin finish!)
    for img in bpy.data.images:
        nl = img.name.lower()
        if "albedo" in nl:
            regrade_hull_albedo(img)
        elif "normal" in nl:
            w, h = img.size[0], img.size[1]
            if w > 0 and h > 0:
                arr = np.empty(w * h * 4, dtype=np.float32)
                img.pixels.foreach_get(arr)
                arr = arr.reshape((h, w, 4))
                # Dampen noisy high-frequency micro-crumple while keeping clean panel bevels
                nx = (arr[:, :, 0] * 2.0 - 1.0) * 0.25
                ny = (arr[:, :, 1] * 2.0 - 1.0) * 0.25
                nz = np.sqrt(np.clip(1.0 - nx * nx - ny * ny, 0.0, 1.0))
                arr[:, :, 0] = nx * 0.5 + 0.5
                arr[:, :, 1] = ny * 0.5 + 0.5
                arr[:, :, 2] = nz * 0.5 + 0.5
                img.pixels.foreach_set(arr.ravel())
                img.pack()
        elif "roughness" in nl or "metallic" in nl:
            w, h = img.size[0], img.size[1]
            if w > 0 and h > 0:
                arr = np.empty(w * h * 4, dtype=np.float32)
                img.pixels.foreach_get(arr)
                arr = arr.reshape((h, w, 4))
                arr[:, :, 1] = np.clip(arr[:, :, 1], 0.54, 0.92)
                arr[:, :, 2] = np.clip(arr[:, :, 2] * 0.85, 0.0, 0.82)
                img.pixels.foreach_set(arr.ravel())
                img.pack()
    # Tame blown-out CyanGlow emission so left-wall & lintel vents are crisp concept teal-cyan
    for mat in bpy.data.materials:
        if "cyan" in mat.name.lower() and mat.use_nodes:
            bs = mat.node_tree.nodes.get("Principled BSDF")
            if bs:
                bs.inputs["Base Color"].default_value = (0.14, 0.68, 0.86, 1.0)
                bs.inputs["Emission Color"].default_value = (0.18, 0.76, 0.92, 1.0)
                bs.inputs["Emission Strength"].default_value = min(float(bs.inputs["Emission Strength"].default_value), 1.35)

    # 1b. Lower radar dish slightly (Z>0.64, X>-0.25) by 0.052 to match concept plate radar silhouette
    #     and warm Mat_BayLight for rich golden-amber doorway interior contrast!
    hull_pre = bpy.data.objects.get("VanguardArmory_Hull")
    if hull_pre:
        mw = hull_pre.matrix_world
        mwi = mw.inverted()
        for v in hull_pre.data.vertices:
            w = mw @ v.co
            if w.x > -0.25 and w.z > 0.64:
                t_r = min(1.0, (w.z - 0.64) / 0.12)
                w.z -= 0.055 * t_r
                v.co = mwi @ w
        hull_pre.data.update()
    for m in bpy.data.materials:
        if m and "BayLight" in m.name and m.use_nodes:
            bsdf = m.node_tree.nodes.get("Principled BSDF")
            if bsdf:
                bsdf.inputs["Base Color"].default_value = (0.76, 0.48, 0.18, 1.0)
                if "Emission Color" in bsdf.inputs:
                    bsdf.inputs["Emission Color"].default_value = (0.95, 0.62, 0.22, 1.0)
                if "Emission Strength" in bsdf.inputs:
                    bsdf.inputs["Emission Strength"].default_value = 0.55

    # 2. Cleanly remove old short rear chute, clamps, pistons, exhaust (preserving rear pad Z <= 0.115 & main bunker)
    hull = bpy.data.objects.get("VanguardArmory_Hull")
    if hull:
        bm = bmesh.new()
        bm.from_mesh(hull.data)
        mw = hull.matrix_world
        del_f = []
        for f in bm.faces:
            c = mw @ f.calc_center_median()
            ws = [mw @ v.co for v in f.verts]
            # Everything behind X=-0.34 above the rear pad
            if c.x < -0.34 and c.z > 0.115:
                del_f.append(f)
            # Old clamp stubs protruding to X=-0.26 above bunker roof shoulder
            elif c.x < -0.255 and c.z > 0.42 and abs(c.y) < 0.40:
                del_f.append(f)
            elif any(w.x < -0.35 and w.z > 0.13 for w in ws) and c.x < -0.29:
                del_f.append(f)
        if del_f:
            bmesh.ops.delete(bm, geom=del_f, context='FACES')
        bm.normal_update()
        bm.to_mesh(hull.data)
        bm.free()
        hull.data.update()

    # 3. Materials for the tall cylindrical silo (sRGB-calibrated to match concept plate!)
    M_LINER   = make_silo_liner_mat("Mat_SiloScorchedLiner", res=512)
    M_CERAMIC = make_weathered_mat("Mat_SiloCeramic",  "#d4d8dd", "#8b9198", metallic=0.12, roughness=0.48, seed=13)
    M_GUNMET  = make_weathered_mat("Mat_SiloGunmetal", "#6a7078", "#8f969e", metallic=0.52, roughness=0.46, seed=29)
    M_DARK    = make_weathered_mat("Mat_SiloDark",     "#4c525a", "#6e757e", metallic=0.58, roughness=0.50, seed=41)
    M_STEEL   = make_weathered_mat("Mat_SiloSteelRod", "#bcc4cd", "#e0e5eb", metallic=0.76, roughness=0.26, seed=53)
    M_COBALT  = make_weathered_mat("Mat_SiloCobalt",   "#446fa2", "#2d4c72", metallic=0.32, roughness=0.44, seed=67)

    # 4. Build Tall Cylindrical Receiving Silo (center X=-0.535, Y=0.00, Z=0.095..1.180)
    cx, cy = -0.448, 0.112
    z_base = 0.095
    z_top  = 0.908   # Tall cylindrical silo rising cleanly above lowered radar dish, pixel-matched to plate!
    r_in   = 0.138
    r_out  = 0.172

    silo_objs = []

    # 4a. Base collar & open-front tall cylindrical chute
    silo_objs.append(add_box("Silo_BasePedestal", (cx - 0.02, cy, z_base + 0.04), (0.48, 0.58, 0.08), M_DARK, bevel=0.010))
    silo_objs.append(add_open_silo_shell("Silo_Cylinder", cx, cy, z_base + 0.04, z_top, r_in, r_out, open_half_deg=56.0, segs=24, mat=M_LINER))

    # Stepped top rim armor collar
    silo_objs.append(add_open_silo_shell("Silo_TopCollar", cx, cy, z_top - 0.08, z_top + 0.005, r_out - 0.004, r_out + 0.014, open_half_deg=68.0, segs=20, mat=M_GUNMET))

    # Front-edge vertical lip rails
    for side in (-1, 1):
        ang = math.radians(56.0 * side)
        ex = cx + math.cos(ang) * (r_in + r_out) * 0.5
        ey = cy + math.sin(ang) * (r_in + r_out) * 0.5
        silo_objs.append(add_box(f"Silo_FrontLip_{side}", (ex, ey, (z_base + 0.08 + z_top) * 0.5), (0.042, 0.036, z_top - z_base - 0.08), M_GUNMET, bevel=0.005))

    # 4b. Armored Ceramic-White Buttress Cheeks (left & right sides)
    cheek_h = 0.60
    cheek_zc = z_base + 0.05 + cheek_h * 0.5  # reaches Z=1.025
    for side in (-1, 1):
        sy = cy + side * 0.190
        silo_objs.append(add_box(f"Silo_CheekMain_{side}", (cx - 0.02, sy, cheek_zc), (0.195, 0.094, cheek_h), M_CERAMIC, bevel=0.016))
        silo_objs.append(add_box(f"Silo_CheekCap_{side}", (cx - 0.03, sy - side * 0.012, z_base + 0.05 + cheek_h + 0.032), (0.155, 0.076, 0.052), M_CERAMIC, bevel=0.012))
        silo_objs.append(add_box(f"Silo_CheekTrimF_{side}", (cx + 0.09, sy, cheek_zc - 0.02), (0.034, 0.132, cheek_h - 0.04), M_GUNMET, bevel=0.005))
        silo_objs.append(add_box(f"Silo_CheekTrimB_{side}", (cx - 0.13, sy, cheek_zc - 0.02), (0.034, 0.132, cheek_h - 0.04), M_GUNMET, bevel=0.005))
        silo_objs.append(add_box(f"Silo_CheekRecess_{side}", (cx - 0.02, sy + side * 0.055, cheek_zc + 0.02), (0.12, 0.014, cheek_h * 0.68), M_GUNMET))
        silo_objs.append(add_box(f"Silo_CheekFoot_{side}", (cx - 0.02, sy + side * 0.018, z_base + 0.09), (0.31, 0.16, 0.14), M_GUNMET, bevel=0.010))

    # 4c. Three Heavy Horizontal C-Clamp Jaw Pairs wrapping the open chute front
    for side in (-1, 1):
        for ci, cz in enumerate((0.37, 0.51, 0.65)):
            silo_objs.append(add_box(
                f"Silo_ClampArm_{side}_{ci}",
                (cx + 0.115, cy + side * 0.175, cz),
                (0.14, 0.060, 0.074),
                M_GUNMET, bevel=0.008,
            ))
            silo_objs.append(add_box(
                f"Silo_ClampJaw_{side}_{ci}",
                (cx + 0.160, cy + side * 0.132, cz),
                (0.058, 0.105, 0.076),
                M_DARK, rot=(0.0, 0.0, side * 0.42), bevel=0.008,
            ))
            silo_objs.append(add_box(
                f"Silo_ClampBolt_{side}_{ci}",
                (cx + 0.155, cy + side * 0.182, cz),
                (0.028, 0.028, 0.038),
                M_STEEL,
            ))

    # 4d. Two Heavy Angled Hydraulic Piston Struts anchored to rear base pad
    for side in (-1, 1):
        base_pt = (-0.87, cy + side * 0.30, z_base + 0.06)
        top_pt  = (cx - 0.04, cy + side * 0.24, 0.56)
        mid_pt  = tuple(base_pt[k] * 0.44 + top_pt[k] * 0.56 for k in range(3))

        silo_objs.append(add_box(f"Silo_ClevisBase_{side}", (-0.87, cy + side * 0.30, z_base + 0.05), (0.14, 0.13, 0.11), M_DARK, bevel=0.008))
        silo_objs.append(add_cyl_between(f"Silo_ClevisPin_{side}", (-0.87, cy + side * 0.23, z_base + 0.06), (-0.87, cy + side * 0.37, z_base + 0.06), 0.034, 0.034, M_GUNMET, verts=12))

        silo_objs.append(add_box(f"Silo_Knuckle_{side}", (cx - 0.04, cy + side * 0.24, 0.56), (0.11, 0.10, 0.12), M_GUNMET, bevel=0.010))
        silo_objs.append(add_cyl_between(f"Silo_KnucklePin_{side}", (cx - 0.04, cy + side * 0.18, 0.56), (cx - 0.04, cy + side * 0.30, 0.56), 0.028, 0.028, M_DARK, verts=12))

        silo_objs.append(add_cyl_between(f"Silo_PistonBarrel_{side}", base_pt, mid_pt, 0.058, 0.055, M_GUNMET, verts=12))
        collar_a = tuple(base_pt[k] * 0.47 + top_pt[k] * 0.53 for k in range(3))
        collar_b = tuple(base_pt[k] * 0.41 + top_pt[k] * 0.59 for k in range(3))
        silo_objs.append(add_cyl_between(f"Silo_PistonCollar_{side}", collar_a, collar_b, 0.058, 0.058, M_DARK, verts=12))
        silo_objs.append(add_cyl_between(f"Silo_PistonRod_{side}", mid_pt, top_pt, 0.030, 0.030, M_STEEL, verts=10))

    # 4e. Rear Exhaust Louver Vent Stack & Blue-Banded Coolant Canister (back-left)
    vx, vy = cx - 0.17, cy - 0.17
    silo_objs.append(add_cyl_between("Silo_RearCanister", (vx, vy, 0.46), (vx, vy, 0.74), 0.066, 0.066, M_COBALT, verts=12))
    silo_objs.append(add_cyl_between("Silo_RearCanBand",  (vx, vy, 0.56), (vx, vy, 0.65), 0.070, 0.070, M_CERAMIC, verts=12))
    silo_objs.append(add_box("Silo_ExhaustHood", (vx - 0.01, vy, 0.82), (0.11, 0.10, 0.12), M_GUNMET, rot=(0.0, -0.25, 0.0), bevel=0.008))
    for li in range(4):
        silo_objs.append(add_box(f"Silo_Louver_{li}", (vx - 0.06, vy, 0.782 + li * 0.020), (0.020, 0.080, 0.011), M_DARK, rot=(0.0, -0.25, 0.0)))

    # 4e2. Rear-left hydraulic anchor pad extension (fills rear_piston_pad silhouette corner)
    silo_objs.append(add_box("Silo_RearPadExtL", (-0.81, cy - 0.40, 0.042), (0.24, 0.46, 0.084), M_GUNMET, bevel=0.012))
    silo_objs.append(add_box("Silo_RearPadApronL", (-0.42, -0.55, 0.036), (0.56, 0.26, 0.072), M_GUNMET, bevel=0.012))
    # Front-right amber warning beacon mast (fills silhouette beacon nub beside radar dish)
    M_BEAC_AMBER = bpy.data.materials.new("Mat_R5BeaconAmber")
    M_BEAC_AMBER.use_nodes = True
    _bs = M_BEAC_AMBER.node_tree.nodes.get("Principled BSDF")
    _bs.inputs["Base Color"].default_value = (1.0, 0.62, 0.18, 1.0)
    _bs.inputs["Emission Color"].default_value = (1.0, 0.68, 0.22, 1.0)
    _bs.inputs["Emission Strength"].default_value = 1.15
    silo_objs.append(add_cyl_between("BeaconR_Mast", (0.34, 0.38, 0.54), (0.34, 0.38, 0.66), 0.015, 0.012, M_DARK, verts=8))
    silo_objs.append(add_cyl_between("BeaconR_Lamp", (0.34, 0.38, 0.66), (0.34, 0.38, 0.705), 0.021, 0.018, M_BEAC_AMBER, verts=10))
    # Doorway interior kept completely clear for spawning units; warm interior contrast comes from Mat_BayLight

    # 4f. Rear spine structural brace behind cylinder
    silo_objs.append(add_box("Silo_RearSpine", (cx - 0.22, cy, (z_base + 0.06 + z_top - 0.08) * 0.5), (0.07, 0.20, z_top - z_base - 0.16), M_GUNMET, bevel=0.008))

    # Join all new silo meshes into VanguardArmory_Hull
    bpy.ops.object.select_all(action='DESELECT')
    for so in silo_objs:
        if so is not None:
            so.select_set(True)
    if hull:
        hull.select_set(True)
        bpy.context.view_layer.objects.active = hull
        bpy.ops.object.join()

    bpy.ops.object.select_all(action='DESELECT')
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    total_tris = 0
    mn = [1e9]*3; mx = [-1e9]*3
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.data.calc_loop_triangles()
            total_tris += len(o.data.loop_triangles)
            for v in o.data.vertices:
                w = o.matrix_world @ v.co
                for k in range(3):
                    mn[k] = min(mn[k], w[k]); mx[k] = max(mx[k], w[k])

    os.makedirs(os.path.dirname(out_glb), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_glb,
        export_format='GLB',
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
    )
    print(f"EXPORTED {out_glb} tris={total_tris} X=[{mn[0]:.3f},{mx[0]:.3f}] Y=[{mn[1]:.3f},{mx[1]:.3f}] Z=[{mn[2]:.3f},{mx[2]:.3f}]")

if __name__ == "__main__":
    argv = sys.argv[sys.argv.index('--') + 1:]
    build(argv[0], argv[1])
