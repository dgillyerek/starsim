import bpy, bmesh, os, sys, json, math, argparse
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from PIL import Image, ImageFilter

def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit", required=True)
    ap.add_argument("--in-glb", required=True)
    ap.add_argument("--out-glb", required=True)
    ap.add_argument("--blend", type=float, default=0.82)
    ap.add_argument("--gain", type=float, default=1.08)
    ap.add_argument("--ndotv-min", type=float, default=0.12)
    ap.add_argument("--ndotv-full", type=float, default=0.35)
    ap.add_argument("--erode-px", type=int, default=2)
    ap.add_argument("--part-shift", action="append", default=[], help="prefix:sx,sy in meters along locked camera floor right/up")
    ap.add_argument("--part-scale", action="append", default=[], help="prefix:sx,sy,sz around part centroid")
    ap.add_argument("--add-blobs", type=str, default="", help="JSON list of {px,py,rx,ry,h,style,color} placed at exact locked-cam ray-floor hit")
    ap.add_argument("--local-warp", type=str, default="", help="JSON list of {px,py,rad_px,dsx,dsy} smooth 2D-guided 3D vertex nudge")
    ap.add_argument("--max-res", type=int, default=1024)
    ap.add_argument("--delight", type=float, default=0.0, help="0..1 strength of low-freq shadow de-lighting on the plate")
    ap.add_argument("--shadow-lift", type=float, default=0.0, help="0..0.2 gentle physical albedo floor lift to prevent double-shaded crushed blacks")
    return ap.parse_args(argv)

def srgb_to_lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)

def lin_to_srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * (c ** (1.0 / 2.4)) - 0.055)

def ray_floor_hit(px, py, pos_b, fwd, right, up, tan_half, z_floor=0.0):
    ndc_x = (px / 512.0) - 1.0
    ndc_y = 1.0 - (py / 512.0)
    rd = (fwd + right * (ndc_x * tan_half) + up * (ndc_y * tan_half)).normalized()
    if abs(rd.z) < 1e-6:
        return Vector((0.0, 0.0, z_floor))
    t = (z_floor - pos_b.z) / rd.z
    return pos_b + rd * t

def create_part_mesh(name, center, rx, ry, h, style, color_rgb, yaw_rad=0.0):
    mesh = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bm = bmesh.new()
    if style == "crystal":
        # Faceted hexagonal crystal shard lying at a low angle on the floor
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
        for v in bm.verts:
            v.co.x *= rx
            v.co.y *= ry
            v.co.z = max(0.0, (v.co.z + 0.65) * 0.55 * h)
    elif style == "tail":
        # Tapered segmented chitinous tail / claw curving gently on the floor
        segs = 8
        ring = 8
        rings = []
        for i in range(segs + 1):
            t = i / segs
            r = (1.0 - 0.78 * t)
            cx = (t - 0.4) * 2.0 * rx
            cy = math.sin(t * math.pi * 0.9) * ry * 0.55
            cz = (0.38 * (1.0 - t) + 0.04) * h
            r_verts = []
            for j in range(ring):
                a = 2.0 * math.pi * j / ring
                vx = cx
                vy = cy + math.cos(a) * ry * 0.55 * r
                vz = max(0.0, cz + math.sin(a) * h * 0.45 * r)
                r_verts.append(bm.verts.new((vx, vy, vz)))
            rings.append(r_verts)
        for i in range(segs):
            for j in range(ring):
                jn = (j + 1) % ring
                bm.faces.new((rings[i][j], rings[i][jn], rings[i+1][jn], rings[i+1][j]))
        bm.faces.new(rings[0][::-1])
        bm.faces.new(rings[-1])
    else:
        # Low-profile angled armor / arc debris fragment
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
        for v in bm.verts:
            v.co.x *= rx
            v.co.y *= ry
            v.co.z = max(0.0, (v.co.z + 0.7) * 0.5 * h)
    # Rotate by yaw and translate to center
    rot = Matrix.Rotation(yaw_rad, 4, 'Z')
    for v in bm.verts:
        p = rot @ v.co
        v.co = Vector((center.x + p.x, center.y + p.y, max(0.0, center.z + p.z)))
    # Simple planar UV map so plate reprojection paints it directly!
    uv_layer = bm.loops.layers.uv.new("UVMap")
    xs = [v.co.x for v in bm.verts]; ys = [v.co.y for v in bm.verts]
    x0, x1 = min(xs), max(xs) + 1e-6
    y0, y1 = min(ys), max(ys) + 1e-6
    for f in bm.faces:
        for l in f.loops:
            l[uv_layer].uv = (0.05 + 0.9 * (l.vert.co.x - x0) / (x1 - x0),
                              0.05 + 0.9 * (l.vert.co.y - y0) / (y1 - y0))
    bm.to_mesh(mesh)
    bm.free()

    # Dedicated small 128x128 albedo image initialized to base color (then painted by plate reprojection!)
    img = bpy.data.images.new(f"{name}_tex", width=128, height=128, alpha=False)
    arr = np.zeros((128, 128, 4), dtype=np.float32)
    arr[:, :, 0] = color_rgb[0]
    arr[:, :, 1] = color_rgb[1]
    arr[:, :, 2] = color_rgb[2]
    arr[:, :, 3] = 1.0
    img.pixels.foreach_set(arr.ravel())
    img.pack()

    mat = bpy.data.materials.new(f"{name}_mat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.45 if style == "crystal" else 0.62
    bsdf.inputs["Metallic"].default_value = 0.25 if style == "debris" else 0.08
    mesh.materials.append(mat)
    return obj

def main():
    args = parse_args()
    W = "/workspace/starsim-99/wrecks"
    cam = json.load(open(f"{W}/locked_cameras_r10.json"))[args.unit]

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=args.in_glb)
    bpy.context.view_layer.update()

    # Exact Three.js camera converted to Blender Z-up: Three(X,Y,Z) -> Blender(X,-Z,Y)
    az = math.radians(float(cam["az"])); el = math.radians(float(cam["el"]))
    dist = float(cam["dist"])
    tgt_t = cam["target"]
    pos_t = [tgt_t[0] + dist*math.cos(el)*math.sin(az), tgt_t[1] + dist*math.sin(el), tgt_t[2] + dist*math.cos(el)*math.cos(az)]
    pos_b = Vector((pos_t[0], -pos_t[2], pos_t[1]))
    tgt_b = Vector((tgt_t[0], -tgt_t[2], tgt_t[1]))
    fov_rad = math.radians(float(cam["fov"]))
    tan_half = math.tan(fov_rad * 0.5)
    fwd = (tgt_b - pos_b).normalized()
    right = fwd.cross(Vector((0.0, 0.0, 1.0))).normalized()
    up = right.cross(fwd).normalized()
    r_xy = Vector((right.x, right.y, 0.0)).normalized()
    u_xy = Vector((fwd.x, fwd.y, 0.0)).normalized()

    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    # Bake transforms into vertex coords
    for o in meshes:
        mw = o.matrix_world.copy()
        o.data.transform(mw)
        o.matrix_world = Matrix.Identity(4)

    # 1. Optional targeted part shifts (ONLY matching mesh prefixes — main body stays locked!)
    for spec in args.part_shift:
        pref, coords = spec.split(":")
        sx, sy = [float(x) for x in coords.split(",")]
        dvec = r_xy * sx + u_xy * sy
        for o in meshes:
            if o.name.startswith(pref):
                for v in o.data.vertices:
                    v.co.x += dvec.x; v.co.y += dvec.y
                o.data.update()

    # 2. Optional targeted part scale around centroid
    for spec in args.part_scale:
        pref, coords = spec.split(":")
        sx, sy, sz = [float(x) for x in coords.split(",")]
        for o in meshes:
            if o.name.startswith(pref):
                cs = np.array([[v.co.x, v.co.y, v.co.z] for v in o.data.vertices])
                c = cs.mean(axis=0)
                for v in o.data.vertices:
                    v.co.x = c[0] + (v.co.x - c[0]) * sx
                    v.co.y = c[1] + (v.co.y - c[1]) * sy
                    v.co.z = max(0.0, c[2] + (v.co.z - c[2]) * sz)
                o.data.update()

    # 3. Optional smooth local 2D-guided 3D vertex warp (e.g., nudge rear tail/wing toward red FN!)
    if args.local_warp:
        warps = json.loads(args.local_warp)
        for o in meshes:
            for v in o.data.vertices:
                rel = v.co - pos_b
                depth = rel.dot(fwd)
                if depth <= 1e-4: continue
                px = ((rel.dot(right) / (depth * tan_half)) + 1.0) * 512.0
                py = (1.0 - (rel.dot(up) / (depth * tan_half))) * 512.0
                for w in warps:
                    d2 = ((px - w["px"])**2 + (py - w["py"])**2)
                    rad = w["rad_px"]
                    if d2 < rad * rad:
                        t = 0.5 * (1.0 + math.cos(math.pi * math.sqrt(d2) / rad))
                        dvec = r_xy * (w["dsx"] * t) + u_xy * (w["dsy"] * t)
                        v.co.x += dvec.x; v.co.y += dvec.y
                        if "dsz" in w:
                            v.co.z = max(0.0, v.co.z + w["dsz"] * t)
            o.data.update()

    # 4. Optional new procedural parts placed at EXACT locked-camera ray-floor intersections!
    if args.add_blobs:
        blobs = json.loads(args.add_blobs)
        for idx, b in enumerate(blobs):
            hit = ray_floor_hit(b["px"], b["py"], pos_b, fwd, right, up, tan_half, z_floor=b.get("z0", 0.0))
            obj = create_part_mesh(
                f"R11Part_{idx}", hit, b["rx"], b["ry"], b["h"],
                b.get("style", "debris"), b.get("color", [0.35, 0.45, 0.55]),
                yaw_rad=math.radians(b.get("yaw", 0.0))
            )
            meshes.append(obj)

    # Enforce strict Y-min == 0.0 (Blender Z-min == 0.0) without disturbing XY alignment
    min_z = min((v.co.z for o in meshes for v in o.data.vertices), default=0.0)
    if abs(min_z) > 1e-6:
        for o in meshes:
            for v in o.data.vertices:
                v.co.z -= min_z
            o.data.update()

    # Load concept plate & eroded honest v4 mask
    plate = np.array(Image.open(f"{W}/{args.unit}_wreck/concept_crop.png").convert("RGB"), dtype=np.float32) / 255.0
    mask_img = Image.open(f"{W}/{args.unit}_wreck/concept_mask_v4.png").convert("L")
    if args.erode_px > 0:
        mask_img = mask_img.filter(ImageFilter.MinFilter(size=2 * args.erode_px + 1))
    mask = np.array(mask_img) > 127
    H_p, W_p = plate.shape[:2]
    if args.delight > 0.0:
        # Smooth low-frequency foreground luminance normalization to avoid double-shading under game lights
        luma = 0.2126 * plate[:,:,0] + 0.7152 * plate[:,:,1] + 0.0722 * plate[:,:,2]
        fg_vals = luma[mask]
        mean_l = float(np.clip(np.median(fg_vals), 0.15, 0.85)) if fg_vals.size > 0 else 0.45
        l_fill = np.where(mask, luma, mean_l)
        l_img = Image.fromarray(np.clip(l_fill * 255.0, 0, 255).astype(np.uint8))
        l_blur = np.array(l_img.filter(ImageFilter.GaussianBlur(radius=32)), dtype=np.float32) / 255.0
        ratio = np.clip(mean_l / np.clip(l_blur, mean_l * 0.42, mean_l * 1.9), 0.65, 1.85)
        plate = np.clip(plate * (ratio[:, :, None] ** args.delight), 0.0, 1.0)

    # Build combined BVH across ALL meshes for exact occlusion depth testing!
    bm_all = bmesh.new()
    for o in meshes:
        bm_all.from_mesh(o.data)
    bmesh.ops.triangulate(bm_all, faces=bm_all.faces[:])
    bm_all.faces.ensure_lookup_table()
    bvh = BVHTree.FromBMesh(bm_all)

    # Collect unique base-color images
    img_buffers = {}
    for o in meshes:
        for mat in o.data.materials:
            if not mat or not mat.use_nodes: continue
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if not bsdf or not bsdf.inputs["Base Color"].is_linked: continue
            src = bsdf.inputs["Base Color"].links[0].from_node
            if src.type != "TEX_IMAGE" or not src.image: continue
            im = src.image
            if im.name not in img_buffers:
                w, h = im.size[0], im.size[1]
                if w == 0 or h == 0: continue
                if max(w, h) > args.max_res:
                    scale = args.max_res / max(w, h)
                    im.scale(int(round(w * scale)), int(round(h * scale)))
                    w, h = im.size[0], im.size[1]
                arr = np.array(im.pixels[:], dtype=np.float32).reshape((h, w, 4))
                img_buffers[im.name] = {
                    "im": im, "w": w, "h": h, "orig": arr.copy(),
                    "acc": np.zeros((h, w, 3), dtype=np.float32),
                    "wgt": np.zeros((h, w), dtype=np.float32),
                }

    # Reproject visible triangles onto UV texels (exact BVH depth test + back-face culling)
    for o in meshes:
        me = o.data
        if not me.uv_layers: continue
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        uv_layer = bm.loops.layers.uv.active
        for f in bm.faces:
            if f.material_index >= len(me.materials): continue
            mat = me.materials[f.material_index]
            if not mat or not mat.use_nodes: continue
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if not bsdf or not bsdf.inputs["Base Color"].is_linked: continue
            src = bsdf.inputs["Base Color"].links[0].from_node
            if src.type != "TEX_IMAGE" or not src.image or src.image.name not in img_buffers: continue
            buf = img_buffers[src.image.name]
            w, h = buf["w"], buf["h"]

            v0, v1, v2 = f.loops[0].vert.co, f.loops[1].vert.co, f.loops[2].vert.co
            centroid = (v0 + v1 + v2) / 3.0
            to_cam = pos_b - centroid
            cdist = to_cam.length
            if cdist < 1e-4: continue
            vdir = to_cam / cdist
            ndotv = f.normal.dot(vdir)
            if ndotv <= args.ndotv_min:
                continue  # Back-facing / hidden: untouched!

            # BVH depth test with 1.5cm self-hit margin so thin double-sided shells don't falsely self-occlude
            hit_loc, _, _, hit_dist = bvh.ray_cast(pos_b, -vdir, cdist - 1.5e-2)
            if hit_loc is not None and hit_dist < cdist - 1.5e-2:
                continue  # Occluded by another part: untouched!

            uv0 = f.loops[0][uv_layer].uv
            uv1 = f.loops[1][uv_layer].uv
            uv2 = f.loops[2][uv_layer].uv
            x0, y0 = (uv0.x % 1.0) * (w - 1), (uv0.y % 1.0) * (h - 1)
            x1, y1 = (uv1.x % 1.0) * (w - 1), (uv1.y % 1.0) * (h - 1)
            x2, y2 = (uv2.x % 1.0) * (w - 1), (uv2.y % 1.0) * (h - 1)
            # Skip UV seam-wrapping triangles
            if max(abs(x1 - x0), abs(x2 - x0), abs(x2 - x1)) > w * 0.45: continue
            if max(abs(y1 - y0), abs(y2 - y0), abs(y2 - y1)) > h * 0.45: continue

            bx0, bx1 = max(0, int(math.floor(min(x0, x1, x2)))), min(w - 1, int(math.ceil(max(x0, x1, x2))))
            by0, by1 = max(0, int(math.floor(min(y0, y1, y2)))), min(h - 1, int(math.ceil(max(y0, y1, y2))))
            denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(denom) < 1e-6: continue

            gx, gy = np.meshgrid(np.arange(bx0, bx1 + 1, dtype=np.float32),
                                 np.arange(by0, by1 + 1, dtype=np.float32))
            l0 = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / denom
            l1 = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / denom
            l2 = 1.0 - l0 - l1
            inside = (l0 >= -0.05) & (l1 >= -0.05) & (l2 >= -0.05)
            if not inside.any(): continue

            iy, ix = np.where(inside)
            px_u = bx0 + ix; py_u = by0 + iy
            a0, a1, a2 = l0[iy, ix], l1[iy, ix], l2[iy, ix]

            wx = a0 * v0.x + a1 * v1.x + a2 * v2.x
            wy = a0 * v0.y + a1 * v1.y + a2 * v2.y
            wz = a0 * v0.z + a1 * v1.z + a2 * v2.z

            rx_c = wx - pos_b.x; ry_c = wy - pos_b.y; rz_c = wz - pos_b.z
            depth = rx_c * fwd.x + ry_c * fwd.y + rz_c * fwd.z
            valid = depth > 1e-4
            if not valid.any(): continue

            ndc_x = (rx_c * right.x + ry_c * right.y + rz_c * right.z) / (depth * tan_half)
            ndc_y = (rx_c * up.x + ry_c * up.y + rz_c * up.z) / (depth * tan_half)
            img_x = np.round((ndc_x + 1.0) * 0.5 * (W_p - 1)).astype(np.int32)
            img_y = np.round((1.0 - ndc_y) * 0.5 * (H_p - 1)).astype(np.int32)
            in_b = valid & (img_x >= 0) & (img_x < W_p) & (img_y >= 0) & (img_y < H_p)
            if not in_b.any(): continue

            ix_m = img_x[in_b]; iy_m = img_y[in_b]
            in_m = mask[iy_m, ix_m]
            if not in_m.any(): continue

            px_f = px_u[in_b][in_m]; py_f = py_u[in_b][in_m]
            col_srgb = plate[iy_m[in_m], ix_m[in_m]]
            w_ang = min(1.0, max(0.0, (ndotv - args.ndotv_min) / max(1e-4, args.ndotv_full - args.ndotv_min)))
            buf["acc"][py_f, px_f] += col_srgb * w_ang
            buf["wgt"][py_f, px_f] += w_ang
        bm.free()
    bm_all.free()

    # Smooth 2px border dilation on reprojected texels only (eliminates UV seam cracks!) + blend
    for name, buf in img_buffers.items():
        wgt = buf["wgt"]
        hit = wgt > 1e-4
        if not hit.any():
            continue
        proj = np.zeros_like(buf["acc"])
        proj[hit] = buf["acc"][hit] / wgt[hit, None]
        # 2-pass 1px neighbor dilation into unhit border texels only (keeps hidden UV islands untouched!)
        dil_hit = hit.copy()
        dil_col = proj.copy()
        for _ in range(2):
            acc_n = np.zeros_like(dil_col)
            cnt_n = np.zeros_like(wgt)
            for dy, dx in ((-1,0),(1,0),(0,-1),(0,1)):
                sh_h = np.roll(np.roll(dil_hit, dy, axis=0), dx, axis=1)
                sh_c = np.roll(np.roll(dil_col, dy, axis=0), dx, axis=1)
                acc_n += sh_c * sh_h[:, :, None]
                cnt_n += sh_h.astype(np.float32)
            fill = (~dil_hit) & (cnt_n > 0)
            dil_col[fill] = acc_n[fill] / cnt_n[fill, None]
            dil_hit[fill] = True
            wgt = np.where(fill, 0.55, wgt)

        hit_f = wgt > 1e-4
        orig_srgb = lin_to_srgb(buf["orig"][:, :, :3])
        proj_srgb = np.clip(dil_col * args.gain, 0.0, 1.0)
        if args.shadow_lift > 0.0:
            proj_srgb = np.clip(proj_srgb + args.shadow_lift * (1.0 - proj_srgb), 0.0, 1.0)
        alpha = np.clip(wgt, 0.0, 1.0) * args.blend
        blended_srgb = orig_srgb * (1.0 - alpha[:, :, None]) + proj_srgb * alpha[:, :, None]
        out = buf["orig"].copy()
        out[hit_f, :3] = srgb_to_lin(blended_srgb[hit_f])
        buf["im"].pixels.foreach_set(out.ravel())
        buf["im"].pack()
        print(f"REPROJ {args.unit} [{name}]: {hit_f.mean()*100:.1f}% texels reprojected (hidden faces untouched)")

    bpy.ops.export_scene.gltf(
        filepath=args.out_glb,
        export_format="GLB",
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_animations=False,
        export_skins=False,
    )

if __name__ == "__main__":
    main()
