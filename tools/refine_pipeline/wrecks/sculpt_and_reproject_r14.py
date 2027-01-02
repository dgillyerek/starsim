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
    ap.add_argument("--field-npz", required=True)
    ap.add_argument("--out-glb", required=True)
    ap.add_argument("--step", type=float, default=0.72, help="Strength of smooth SDF boundary sculpt (0..1)")
    ap.add_argument("--max-px", type=float, default=38.0, help="Max 2D pixel shift clamped for 3D cleanliness")
    ap.add_argument("--sigma", type=float, default=16.0, help="Gaussian smoothing radius in px")
    ap.add_argument("--smooth-iters", type=int, default=2, help="Gentle Laplacian smooth passes on moved verts")
    ap.add_argument("--blend", type=float, default=0.82)
    ap.add_argument("--gain", type=float, default=1.40)
    ap.add_argument("--delight", type=float, default=0.45)
    ap.add_argument("--shadow-lift", type=float, default=0.06)
    ap.add_argument("--tame-emissive", type=float, default=0.0)
    ap.add_argument("--delete-objs", type=str, default="")
    ap.add_argument("--fix-tessera-cube", action="store_true")
    ap.add_argument("--fix-nyx-ichor", action="store_true")
    ap.add_argument("--ndotv-min", type=float, default=0.12)
    ap.add_argument("--ndotv-full", type=float, default=0.35)
    ap.add_argument("--erode-px", type=int, default=2)
    ap.add_argument("--max-res", type=int, default=1024)
    return ap.parse_args(argv)

def srgb_to_lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)

def lin_to_srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * (c ** (1.0 / 2.4)) - 0.055)

def compute_sdf_field(render_png, mask_png, bg_hex, max_px, sigma):
    """Pure-numpy/PIL smooth 2D silhouette boundary displacement field (dx, dy) in pixels."""
    # Use multi-scale blurred indicator fields (works in Blender's Python without scipy!)
    bg = np.array([int(bg_hex[1:3], 16), int(bg_hex[3:5], 16), int(bg_hex[5:7], 16)], dtype=np.float32)
    r_rgb = np.array(Image.open(render_png).convert("RGB"), dtype=np.float32)
    R = (np.abs(r_rgb - bg).max(axis=2) > 12.0).astype(np.float32)
    C = (np.array(Image.open(mask_png).convert("L")) > 127).astype(np.float32)

    # Signed error: +1 where concept needs expansion (FN), -1 where render needs shrinking (FP)
    # The gradient of blurred(C) points toward C's interior (pulling FP inward AND pulling R's boundary outward into FN!)
    H, W_im = C.shape
    dx_total = np.zeros((H, W_im), dtype=np.float32)
    dy_total = np.zeros((H, W_im), dtype=np.float32)

    # Multi-scale attraction toward C's mask weighted by |C - R| (exact silhouette mismatch!)
    err_mask = np.abs(C - R)
    # Dilate err_mask slightly so boundary vertices of R adjacent to FN feel the pull!
    err_img = Image.fromarray((err_mask * 255).astype(np.uint8))
    err_band = np.array(err_img.filter(ImageFilter.GaussianBlur(radius=14)), dtype=np.float32) / 255.0
    err_band = np.clip(err_band * 2.2, 0.0, 1.0)

    for rad, wt in [(8, 0.45), (20, 0.35), (42, 0.20)]:
        # Potential P = blur(C - R): gradient of P points FROM FP (-1) TOWARD FN (+1) and C interior!
        c_blur = np.array(Image.fromarray((C * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=rad)), dtype=np.float32) / 255.0
        r_blur = np.array(Image.fromarray((R * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=rad)), dtype=np.float32) / 255.0
        # Pull FP inward along +grad(c_blur), push R boundary outward into FN along +grad(c_blur - r_blur)
        pot = c_blur - 0.55 * r_blur
        gy, gx = np.gradient(pot)
        mag = np.sqrt(gx * gx + gy * gy) + 1e-6
        # Scale step proportional to radius * mismatch strength
        step_r = rad * 1.45 * np.clip(mag * rad * 1.8, 0.0, 1.0)
        dx_total += wt * (gx / mag) * step_r
        dy_total += wt * (gy / mag) * step_r

    # Weight by error band so well-aligned interior stays rock-solid!
    dx_total *= err_band
    dy_total *= err_band

    # Smooth the displacement field with Gaussian sigma so 3D mesh stays 100% smooth & manifold
    def blur_f(a, s):
        lo, hi = -max_px * 2.0, max_px * 2.0
        u8 = np.clip((a - lo) / (hi - lo) * 255.0, 0, 255).astype(np.uint8)
        b = np.array(Image.fromarray(u8).filter(ImageFilter.GaussianBlur(radius=s)), dtype=np.float32) / 255.0
        return b * (hi - lo) + lo

    dx_s = blur_f(dx_total, sigma)
    dy_s = blur_f(dy_total, sigma)
    mag_s = np.sqrt(dx_s * dx_s + dy_s * dy_s)
    scale = np.where(mag_s > max_px, max_px / (mag_s + 1e-6), 1.0)
    return dx_s * scale, dy_s * scale

def main():
    args = parse_args()
    W = "/workspace/starsim-99/wrecks"
    cam = json.load(open(f"{W}/locked_cameras_r10.json"))[args.unit]
    bgs = json.load(open(f"{W}/_crop_bgs.json"))
    bg_hex = bgs.get(args.unit, "#30343a")

    fld = np.load(args.field_npz)
    dx_f, dy_f = fld["dx"], fld["dy"]
    H_f, W_f = dx_f.shape

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=args.in_glb)
    if args.delete_objs:
        del_names = {s.strip() for s in args.delete_objs.split(",") if s.strip()}
        for o in list(bpy.data.objects):
            if o.name in del_names:
                nm = o.name
                bpy.data.objects.remove(o, do_unlink=True)
                print(f"DELETED OBJ: {nm}")
    bpy.context.view_layer.update()

    # Exact Three.js camera -> Blender Z-up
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

    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    for o in meshes:
        mw = o.matrix_world.copy()
        o.data.transform(mw)
        o.matrix_world = Matrix.Identity(4)

    # Apply smooth 3D SDF-guided boundary sculpt!
    moved_total = 0
    for o in meshes:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        moved_verts = []
        for v in bm.verts:
            rel = v.co - pos_b
            depth = rel.dot(fwd)
            if depth <= 1e-4: continue
            px = ((rel.dot(right) / (depth * tan_half)) + 1.0) * 0.5 * (W_f - 1)
            py = (1.0 - (rel.dot(up) / (depth * tan_half))) * 0.5 * (H_f - 1)
            ix = int(round(px)); iy = int(round(py))
            if ix < 0 or ix >= W_f or iy < 0 or iy >= H_f: continue
            ddx = float(dx_f[iy, ix]) * args.step
            ddy = float(dy_f[iy, ix]) * args.step
            if abs(ddx) + abs(ddy) < 0.25: continue
            # Convert 2D pixel shift to exact 3D world displacement perpendicular to view ray
            scale_3d = (depth * tan_half) / (0.5 * W_f)
            dvec = right * (ddx * scale_3d) - up * (ddy * scale_3d)
            v.co.x += dvec.x
            v.co.y += dvec.y
            v.co.z = max(0.0, v.co.z + dvec.z * 0.65)
            moved_verts.append(v)
        if False: # keep UV seams 100% watertight; Gaussian field is already smooth!
            for _ in range(args.smooth_iters):
                bmesh.ops.smooth_vert(bm, verts=moved_verts, factor=0.22, use_axis_x=True, use_axis_y=True, use_axis_z=True)
            for v in bm.verts:
                if v.co.z < 0.0: v.co.z = 0.0
        moved_total += len(moved_verts)
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()

    # Enforce strict Y-min == 0.0 (Blender Z-min == 0.0)
    min_z = min((v.co.z for o in meshes for v in o.data.vertices), default=0.0)
    if abs(min_z) > 1e-6:
        for o in meshes:
            for v in o.data.vertices:
                v.co.z -= min_z
            o.data.update()
    print(f"SCULPT {args.unit}: moved {moved_total} verts (step={args.step}, max_px={args.max_px})")

    # Now run BVH depth-tested de-lit plate reprojection (hidden faces untouched!)
    plate = np.array(Image.open(f"{W}/{args.unit}_wreck/concept_crop.png").convert("RGB"), dtype=np.float32) / 255.0
    mask_img = Image.open(f"{W}/{args.unit}_wreck/concept_mask_v4.png").convert("L")
    if args.erode_px > 0:
        mask_img = mask_img.filter(ImageFilter.MinFilter(size=2 * args.erode_px + 1))
    mask = np.array(mask_img) > 127
    H_p, W_p = plate.shape[:2]

    if args.delight > 0.0:
        luma = 0.2126 * plate[:,:,0] + 0.7152 * plate[:,:,1] + 0.0722 * plate[:,:,2]
        fg_vals = luma[mask]
        mean_l = float(np.clip(np.median(fg_vals), 0.15, 0.85)) if fg_vals.size > 0 else 0.45
        l_fill = np.where(mask, luma, mean_l)
        l_blur = np.array(Image.fromarray(np.clip(l_fill * 255.0, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=32)), dtype=np.float32) / 255.0
        ratio = np.clip(mean_l / np.clip(l_blur, mean_l * 0.42, mean_l * 1.9), 0.65, 1.85)
        plate = np.clip(plate * (ratio[:, :, None] ** args.delight), 0.0, 1.0)

    bm_all = bmesh.new()
    for o in meshes:
        bm_all.from_mesh(o.data)
    bmesh.ops.triangulate(bm_all, faces=bm_all.faces[:])
    bm_all.faces.ensure_lookup_table()
    bvh = BVHTree.FromBMesh(bm_all)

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
                    sc = args.max_res / max(w, h)
                    im.scale(int(round(w * sc)), int(round(h * sc)))
                    w, h = im.size[0], im.size[1]
                arr = np.array(im.pixels[:], dtype=np.float32).reshape((h, w, 4))
                img_buffers[im.name] = {
                    "im": im, "w": w, "h": h, "orig": arr.copy(),
                    "acc": np.zeros((h, w, 3), dtype=np.float32),
                    "wgt": np.zeros((h, w), dtype=np.float32),
                }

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
            if ndotv <= args.ndotv_min: continue
            hit_loc, _, _, hit_dist = bvh.ray_cast(pos_b, -vdir, cdist - 1.5e-2)
            if hit_loc is not None and hit_dist < cdist - 1.5e-2: continue

            uv0, uv1, uv2 = f.loops[0][uv_layer].uv, f.loops[1][uv_layer].uv, f.loops[2][uv_layer].uv
            x0, y0 = (uv0.x % 1.0) * (w - 1), (uv0.y % 1.0) * (h - 1)
            x1, y1 = (uv1.x % 1.0) * (w - 1), (uv1.y % 1.0) * (h - 1)
            x2, y2 = (uv2.x % 1.0) * (w - 1), (uv2.y % 1.0) * (h - 1)
            if max(abs(x1 - x0), abs(x2 - x0), abs(x2 - x1)) > w * 0.45: continue
            if max(abs(y1 - y0), abs(y2 - y0), abs(y2 - y1)) > h * 0.45: continue

            bx0, bx1 = max(0, int(math.floor(min(x0, x1, x2)))), min(w - 1, int(math.ceil(max(x0, x1, x2))))
            by0, by1 = max(0, int(math.floor(min(y0, y1, y2)))), min(h - 1, int(math.ceil(max(y0, y1, y2))))
            denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(denom) < 1e-6: continue
            gx, gy = np.meshgrid(np.arange(bx0, bx1 + 1, dtype=np.float32), np.arange(by0, by1 + 1, dtype=np.float32))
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

    for name, buf in img_buffers.items():
        wgt = buf["wgt"]
        hit = wgt > 1e-4
        if not hit.any(): continue
        proj = np.zeros_like(buf["acc"])
        proj[hit] = buf["acc"][hit] / wgt[hit, None]
        dil_hit = hit.copy(); dil_col = proj.copy()
        for _ in range(2):
            acc_n = np.zeros_like(dil_col); cnt_n = np.zeros_like(wgt)
            for dy, dx in ((-1,0),(1,0),(0,-1),(0,1)):
                sh_h = np.roll(np.roll(dil_hit, dy, axis=0), dx, axis=1)
                sh_c = np.roll(np.roll(dil_col, dy, axis=0), dx, axis=1)
                acc_n += sh_c * sh_h[:, :, None]; cnt_n += sh_h.astype(np.float32)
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

    if args.fix_nyx_ichor:
        mat = bpy.data.materials.get("NyxIchorMatte")
        if mat and mat.use_nodes:
            bsdf = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
            if bsdf:
                bsdf.inputs['Base Color'].default_value = (0.15, 0.15, 0.18, 1.0)
                bsdf.inputs['Roughness'].default_value = 0.88
                print("FIXED NyxIchorMatte material")
    if args.fix_tessera_cube:
        mat = bpy.data.materials.get("TesseraEnergyCube")
        if mat and mat.use_nodes:
            bsdf = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
            if bsdf:
                bsdf.inputs['Base Color'].default_value = (0.05, 0.14, 0.24, 1.0)
                bsdf.inputs['Emission Color'].default_value = (0.02, 0.08, 0.14, 1.0)
                bsdf.inputs['Emission Strength'].default_value = 0.05
                bsdf.inputs['Metallic'].default_value = 0.25
                bsdf.inputs['Roughness'].default_value = 0.32
                print("FIXED TesseraEnergyCube material")
    bpy.ops.export_scene.gltf(
        filepath=args.out_glb, export_format="GLB", export_apply=True,
        export_texcoords=True, export_normals=True, export_materials="EXPORT",
        export_animations=False, export_skins=False,
    )

if __name__ == "__main__":
    main()
