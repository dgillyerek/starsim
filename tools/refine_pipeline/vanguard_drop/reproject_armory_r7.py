#!/workspace/starsim-99/.venv/bin/python
"""Round 5 High-Res Two-Pass Per-Texel BVH Plate Reprojector with De-Lighting,
Cross-Boundary Chroma Guard, Unsharp-Mask Detail Sharpening, and Clamped BRDF Residual Calibration."""
import os, sys, json, math, argparse
import numpy as np
from PIL import Image, ImageFilter
import bpy, bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

R = "/workspace/starsim-99"
PLATE_ARMORY = f"{R}/repo/assets/concept/buildings/vanguard_t12_drop_armory.png"
LOCKED_CAM   = f"{R}/vanguard_drop/round3/locked_cam.json"

def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--in-glb", required=True)
    ap.add_argument("--out-glb", required=True)
    ap.add_argument("--render-mask", required=True)
    ap.add_argument("--blend", type=float, default=0.90)
    ap.add_argument("--delight", type=float, default=0.45)
    ap.add_argument("--gain", type=float, default=0.94)
    ap.add_argument("--shadow-lift", type=float, default=0.03)
    ap.add_argument("--sigma", type=float, default=26.0)
    ap.add_argument("--sharpen", type=float, default=0.32, help="Unsharp-mask detail sharpening on reprojected texels")
    ap.add_argument("--residual-render", default="")
    ap.add_argument("--res-power", type=float, default=0.80)
    ap.add_argument("--second-pass", action="store_true", help="Enable second projection pass on grazing/missed faces with per-texel BVH")
    ap.add_argument("--proj-emissive", action="store_true")
    ap.add_argument("--cyan-emissive", type=float, default=0.45)
    ap.add_argument("--amber-emissive", type=float, default=0.55)
    ap.add_argument("--unproj-darken", type=float, default=1.0)
    return ap.parse_args(argv)

def mask_crop_box(mask, pad_frac=0.06):
    ys, xs = np.where(mask)
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    bw, bh = x1 - x0 + 1, y1 - y0 + 1
    side = float(int(round(max(bw, bh) * (1.0 + 2 * pad_frac))))
    cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
    return cx - side * 0.5, cy - side * 0.5, side

def delight_plate(plate_rgb_u8, mask_bool, strength=0.45, sigma=26.0, shadow_lift=0.03):
    arr = plate_rgb_u8.astype(np.float32) / 255.0
    if strength <= 1e-4 and shadow_lift <= 1e-4:
        return arr
    luma = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
    m_f = mask_bool.astype(np.float32)
    h, w = luma.shape
    scale = 512.0 / float(max(h, w))
    sw, sh = max(16, int(round(w * scale))), max(16, int(round(h * scale)))
    luma_m_im = Image.fromarray(np.clip(luma * m_f * 255.0, 0, 255).astype(np.uint8)).resize((sw, sh), Image.BILINEAR)
    mask_im   = Image.fromarray((m_f * 255.0).astype(np.uint8)).resize((sw, sh), Image.BILINEAR)
    blur_f = ImageFilter.GaussianBlur(radius=sigma)
    num = np.asarray(luma_m_im.filter(blur_f), dtype=np.float32) / 255.0
    den = np.asarray(mask_im.filter(blur_f), dtype=np.float32) / 255.0
    y_low_small = num / np.maximum(den, 0.05)
    y_low = np.asarray(Image.fromarray(np.clip(y_low_small * 255.0, 0, 255).astype(np.uint8)).resize((w, h), Image.BILINEAR), dtype=np.float32) / 255.0
    med_y = float(np.median(luma[mask_bool]))
    ratio = np.clip(med_y / np.maximum(y_low, 0.14), 0.74, 1.38)
    factor = (1.0 - strength) + strength * ratio
    out = np.clip(arr * factor[:, :, None], 0.0, 1.0)
    if shadow_lift > 0.0:
        out = np.clip(out + shadow_lift * np.power(1.0 - out, 1.5), 0.0, 1.0)
    return out

def sharpen_rgb(arr_srgb, mask_hit, amount=0.32):
    """Subtle unsharp mask on reprojected texels only to keep panel seams & rivets crisp."""
    if amount <= 1e-4:
        return arr_srgb
    im = Image.fromarray(np.clip(arr_srgb * 255.0, 0, 255).astype(np.uint8))
    blurred = np.asarray(im.filter(ImageFilter.GaussianBlur(radius=1.1)), dtype=np.float32) / 255.0
    sharp = np.clip(arr_srgb + amount * (arr_srgb - blurred), 0.0, 1.0)
    return np.where(mask_hit[:, :, None], sharp, arr_srgb)

def main():
    args = parse_args()
    cam = json.load(open(LOCKED_CAM))["camera"]

    sys.path.insert(0, f"{R}/vanguard_drop/round3")
    import eval_armory as ev
    plate_im = Image.open(PLATE_ARMORY).convert("RGB")
    p_mask = (np.array(Image.open("/workspace/starsim-99/vanguard_drop/round6/audit/concept_rembg.png").convert("RGBA"))[:, :, 3] > 128)
    c_sx0, c_sy0, c_side = mask_crop_box(p_mask, pad_frac=0.06)

    rm_im = Image.open(args.render_mask).convert("RGBA")
    rm_w, rm_h = rm_im.size
    rm_raw = np.asarray(rm_im)[:, :, 3] > 20
    r_sx0, r_sy0, r_side = mask_crop_box(rm_raw, pad_frac=0.06)

    residual_mode = bool(args.residual_render and os.path.isfile(args.residual_render))
    if residual_mode:
        res_size = rm_w  # 1024x1024 high-res residual calibration!
        c_im_r, c_m_r = ev.crop_to_mask(plate_im, p_mask, out_size=res_size)
        r_im_r, r_m_r = ev.crop_to_mask(Image.open(args.residual_render).convert("RGB"), rm_raw, out_size=res_size)
        ca = np.asarray(c_im_r, dtype=np.float32) / 255.0
        ra = np.asarray(r_im_r, dtype=np.float32) / 255.0
        # Clamped per-channel multiplicative residual (automatically fixes blue cast & local brightness!)
        ratio = np.power(np.clip((ca + 0.030) / (ra + 0.030), 0.44, 1.65), args.res_power)
        plate_src = ratio
        p_mask_proj = c_m_r & r_m_r
        ph, pw = res_size, res_size
    else:
        plate_src = delight_plate(
            np.asarray(plate_im, dtype=np.uint8),
            p_mask,
            strength=args.delight,
            sigma=args.sigma,
            shadow_lift=args.shadow_lift,
        )
        p_mask_proj = p_mask
        ph, pw = plate_src.shape[:2]

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=args.in_glb)
    bpy.context.view_layer.update()

    az = math.radians(float(cam["az"]))
    el = math.radians(float(cam["el"]))
    dist = float(cam["dist"])
    tgt_t = cam["target"]
    pos_t = [
        tgt_t[0] + dist * math.cos(el) * math.sin(az),
        tgt_t[1] + dist * math.sin(el),
        tgt_t[2] + dist * math.cos(el) * math.cos(az),
    ]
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

    # Bake non-overlapping 1024x1024 silo UV atlas on Pass 1 only (never overwrite Mat_SiloBakedPBR!)
    hull = bpy.data.objects.get("VanguardArmory_Hull")
    if hull:
        already_baked = any(mat and mat.name == "Mat_SiloBakedPBR" for mat in hull.data.materials)
        silo_mat_indices = set()
        if not already_baked:
            for idx, mat in enumerate(hull.data.materials):
                if mat and mat.name.startswith("Mat_Silo"):
                    silo_mat_indices.add(idx)
        if silo_mat_indices:
            bpy.ops.object.select_all(action='DESELECT')
            hull.select_set(True)
            bpy.context.view_layer.objects.active = hull
            bpy.ops.object.mode_set(mode='EDIT')
            bm_h = bmesh.from_edit_mesh(hull.data)
            for f in bm_h.faces:
                f.select = (f.material_index in silo_mat_indices)
            bmesh.update_edit_mesh(hull.data)
            bpy.ops.mesh.separate(type='SELECTED')
            bpy.ops.object.mode_set(mode='OBJECT')

            silo_part = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o != hull and o.name.startswith("VanguardArmory_Hull")][0]
            bpy.ops.object.select_all(action='DESELECT')
            silo_part.select_set(True)
            bpy.context.view_layer.objects.active = silo_part
            slot_colors = {}
            for idx, mat in enumerate(silo_part.data.materials):
                col = np.array([0.35, 0.37, 0.40], dtype=np.float32)
                if mat and mat.use_nodes:
                    for n in mat.node_tree.nodes:
                        if n.type == 'TEX_IMAGE' and n.image and n.image.size[0] > 0:
                            iw, ih = n.image.size[0], n.image.size[1]
                            pa = np.empty(iw * ih * 4, dtype=np.float32)
                            n.image.pixels.foreach_get(pa)
                            col = pa.reshape((ih, iw, 4))[:, :, :3].mean(axis=(0, 1))
                            break
                slot_colors[idx] = col

            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.uv.smart_project(angle_limit=math.radians(60.0), island_margin=0.012, area_weight=0.5, scale_to_bounds=True)
            bpy.ops.object.mode_set(mode='OBJECT')

            res = 1024
            silo_img = bpy.data.images.new("VanguardArmory_Silo_Atlas", width=res, height=res, alpha=False)
            silo_arr = np.ones((res, res, 4), dtype=np.float32)
            silo_arr[:, :, :3] = 0.25
            bm_s = bmesh.new()
            bm_s.from_mesh(silo_part.data)
            bmesh.ops.triangulate(bm_s, faces=bm_s.faces[:])
            uv_l = bm_s.loops.layers.uv.active
            for f in bm_s.faces:
                c = slot_colors.get(f.material_index, np.array([0.25, 0.27, 0.30], dtype=np.float32))
                uvs = [lp[uv_l].uv for lp in f.loops]
                u0 = max(0, int(math.floor(min(u.x for u in uvs) * res)) - 1)
                u1 = min(res - 1, int(math.ceil(max(u.x for u in uvs) * res)) + 1)
                v0 = max(0, int(math.floor(min(u.y for u in uvs) * res)) - 1)
                v1 = min(res - 1, int(math.ceil(max(u.y for u in uvs) * res)) + 1)
                if u1 >= u0 and v1 >= v0:
                    silo_arr[v0:v1+1, u0:u1+1, :3] = c[None, None, :]
            bm_s.free()
            silo_img.pixels.foreach_set(silo_arr.ravel())
            silo_img.pack()

            silo_mat = bpy.data.materials.new("Mat_SiloBakedPBR")
            silo_mat.use_nodes = True
            nt = silo_mat.node_tree
            bsdf = nt.nodes.get("Principled BSDF")
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = silo_img
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
            bsdf.inputs["Metallic"].default_value = 0.28
            bsdf.inputs["Roughness"].default_value = 0.54
            silo_part.data.materials.clear()
            silo_part.data.materials.append(silo_mat)

            bpy.ops.object.select_all(action='DESELECT')
            silo_part.select_set(True)
            hull.select_set(True)
            bpy.context.view_layer.objects.active = hull
            bpy.ops.object.join()

    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]

    # Combined above-ground BVH
    bm_all = bmesh.new()
    for o in meshes:
        bm_tmp = bmesh.new()
        bm_tmp.from_mesh(o.data)
        del_f = [f for f in bm_tmp.faces if any(v.co.z < -0.02 or v.co.x > 0.90 for v in f.verts)]
        if del_f:
            bmesh.ops.delete(bm_tmp, geom=del_f, context='FACES')
        bmesh.ops.triangulate(bm_tmp, faces=bm_tmp.faces[:])
        vmap = [bm_all.verts.new(v.co) for v in bm_tmp.verts]
        for f in bm_tmp.faces:
            try:
                bm_all.faces.new([vmap[v.index] for v in f.verts])
            except ValueError:
                pass
        bm_tmp.free()
    bvh = BVHTree.FromBMesh(bm_all)

    img_buffers = {}
    for mat in bpy.data.materials:
        if not mat.use_nodes or "Glow" in mat.name or "BayLight" in mat.name:
            continue
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if not bsdf or not bsdf.inputs["Base Color"].is_linked:
            continue
        src = bsdf.inputs["Base Color"].links[0].from_node
        if src.type == 'TEX_IMAGE' and src.image and src.image.size[0] > 0:
            im = src.image
            if im.name not in img_buffers:
                iw, ih = im.size[0], im.size[1]
                arr = np.empty(iw * ih * 4, dtype=np.float32)
                im.pixels.foreach_get(arr)
                arr = arr.reshape((ih, iw, 4))
                img_buffers[im.name] = {
                    "im": im, "w": iw, "h": ih, "orig": arr.copy(),
                    "acc": np.zeros((ih, iw, 3), dtype=np.float32),
                    "wgt": np.zeros((ih, iw), dtype=np.float32),
                }

    def project_faces(ndv_min, ndv_max, per_texel_bvh, weight_scale, only_unhit=False):
        hit_faces = 0
        for o in meshes:
            if "Glow" in o.name:
                continue
            bm = bmesh.new()
            bm.from_mesh(o.data)
            bmesh.ops.triangulate(bm, faces=bm.faces[:])
            uv_l = bm.loops.layers.uv.active
            if not uv_l:
                bm.free()
                continue

            for f in bm.faces:
                if any(v.co.z < -0.02 or v.co.x > 0.90 for v in f.verts):
                    continue
                mat = o.data.materials[f.material_index] if f.material_index < len(o.data.materials) else None
                if not mat or not mat.use_nodes:
                    continue
                bsdf = mat.node_tree.nodes.get("Principled BSDF")
                if not bsdf or not bsdf.inputs["Base Color"].is_linked:
                    continue
                src = bsdf.inputs["Base Color"].links[0].from_node
                if src.type != 'TEX_IMAGE' or not src.image or src.image.name not in img_buffers:
                    continue
                buf = img_buffers[src.image.name]
                iw, ih = buf["w"], buf["h"]

                p0, p1, p2 = [lp.vert.co for lp in f.loops]
                c3 = (p0 + p1 + p2) / 3.0
                view_dir = (pos_b - c3).normalized()
                ndv = f.normal.dot(view_dir)
                if ndv <= ndv_min or ndv > ndv_max:
                    continue

                # Check 4 sample points (center + 3 midpoints) to see if face is fully occluded, fully visible, or partial
                samples = [c3, (p0 + c3) * 0.5, (p1 + c3) * 0.5, (p2 + c3) * 0.5]
                vis_count = 0
                for sp in samples:
                    rd = sp - pos_b
                    rl = rd.length
                    hl, _, _, hd = bvh.ray_cast(pos_b, rd / rl, rl + 0.02)
                    if hl is None or hd >= rl - 0.032:
                        vis_count += 1
                if vis_count == 0:
                    continue  # completely occluded!
                need_texel_ray = per_texel_bvh and (vis_count < 4)

                u0, u1, u2 = [lp[uv_l].uv for lp in f.loops]
                ax, ay = u0.x * iw, u0.y * ih
                bx, by = u1.x * iw, u1.y * ih
                cx_u, cy_u = u2.x * iw, u2.y * ih
                denom = (by - cy_u) * (ax - cx_u) + (cx_u - bx) * (ay - cy_u)
                if abs(denom) < 1e-6:
                    continue

                x_min = max(0, int(math.floor(min(ax, bx, cx_u))))
                x_max = min(iw - 1, int(math.ceil(max(ax, bx, cx_u))))
                y_min = max(0, int(math.floor(min(ay, by, cy_u))))
                y_max = min(ih - 1, int(math.ceil(max(ay, by, cy_u))))
                if x_max < x_min or y_max < y_min:
                    continue

                xs = np.arange(x_min, x_max + 1, dtype=np.float32) + 0.5
                ys = np.arange(y_min, y_max + 1, dtype=np.float32) + 0.5
                gx, gy = np.meshgrid(xs, ys)
                l0 = ((by - cy_u) * (gx - cx_u) + (cx_u - bx) * (gy - cy_u)) / denom
                l1 = ((cy_u - ay) * (gx - cx_u) + (ax - cx_u) * (gy - cy_u)) / denom
                l2 = 1.0 - l0 - l1
                inside = (l0 >= -0.01) & (l1 >= -0.01) & (l2 >= -0.01)
                if not inside.any():
                    continue

                l0f, l1f, l2f = l0[inside], l1[inside], l2[inside]
                px_f = (gx[inside] - 0.5).astype(np.int32)
                py_f = (gy[inside] - 0.5).astype(np.int32)

                if only_unhit:
                    unhit_m = buf["wgt"][py_f, px_f] <= 1e-4
                    if not unhit_m.any():
                        continue
                    l0f, l1f, l2f = l0f[unhit_m], l1f[unhit_m], l2f[unhit_m]
                    px_f, py_f = px_f[unhit_m], py_f[unhit_m]

                wx = l0f * p0.x + l1f * p1.x + l2f * p2.x
                wy = l0f * p0.y + l1f * p1.y + l2f * p2.y
                wz = l0f * p0.z + l1f * p1.z + l2f * p2.z

                if need_texel_ray and len(wx) <= 2500:
                    vis_t = np.zeros(len(wx), dtype=bool)
                    for k in range(len(wx)):
                        pt = Vector((float(wx[k]), float(wy[k]), float(wz[k])))
                        rd = pt - pos_b
                        rl = rd.length
                        hl, _, _, hd = bvh.ray_cast(pos_b, rd / rl, rl + 0.02)
                        if hl is None or hd >= rl - 0.030:
                            vis_t[k] = True
                    if not vis_t.any():
                        continue
                    wx, wy, wz = wx[vis_t], wy[vis_t], wz[vis_t]
                    px_f, py_f = px_f[vis_t], py_f[vis_t]

                rx_rel = wx - pos_b.x; ry_rel = wy - pos_b.y; rz_rel = wz - pos_b.z
                depth = rx_rel * fwd.x + ry_rel * fwd.y + rz_rel * fwd.z
                valid_d = depth > 1e-4
                if not valid_d.any():
                    continue

                ndc_x = (rx_rel * right.x + ry_rel * right.y + rz_rel * right.z) / (depth * tan_half)
                ndc_y = (rx_rel * up.x    + ry_rel * up.y    + rz_rel * up.z)    / (depth * tan_half)

                r_px = (ndc_x + 1.0) * (rm_w * 0.5)
                r_py = (1.0 - ndc_y) * (rm_h * 0.5)

                u_crop = (r_px - r_sx0) / r_side
                v_crop = (r_py - r_sy0) / r_side
                if residual_mode:
                    p_px = np.round(u_crop * pw).astype(np.int32)
                    p_py = np.round(v_crop * ph).astype(np.int32)
                else:
                    p_px = np.round(c_sx0 + u_crop * c_side).astype(np.int32)
                    p_py = np.round(c_sy0 + v_crop * c_side).astype(np.int32)

                in_b = valid_d & (p_px >= 0) & (p_px < pw) & (p_py >= 0) & (p_py < ph)
                if not in_b.any():
                    continue

                fg_ok = np.zeros_like(in_b)
                fg_ok[in_b] = p_mask_proj[p_py[in_b], p_px[in_b]]
                if not fg_ok.any():
                    continue

                col_srgb = plate_src[p_py[fg_ok], p_px[fg_ok]]
                w_ang = float(min(1.0, max(0.18, (ndv - ndv_min) / 0.25))) * weight_scale
                buf["acc"][py_f[fg_ok], px_f[fg_ok]] += col_srgb * w_ang
                buf["wgt"][py_f[fg_ok], px_f[fg_ok]] += w_ang
                hit_faces += 1
            bm.free()
        return hit_faces

    # Pass A: primary front-facing faces with per-texel BVH on partially occluded triangles
    n_a = project_faces(0.08, 1.01, per_texel_bvh=True, weight_scale=1.0, only_unhit=False)
    # Pass B: second projection pass on grazing & previously missed faces (side tanks, pistons, radar struts!)
    n_b = 0
    if args.second_pass:
        n_b = project_faces(0.012, 0.16, per_texel_bvh=True, weight_scale=0.75, only_unhit=True)
    # Plate-project emissive bars & doorway interior (Base Color + Emission Color at calibrated strength!)
    if args.proj_emissive and not residual_mode:
        c_em_im, c_em_m = ev.crop_to_mask(plate_im, p_mask, out_size=1024)
        pl_em = np.asarray(c_em_im, dtype=np.float32) / 255.0
        filled = c_em_m.copy()
        pl_dil = pl_em.copy()
        for _ in range(10):
            miss = ~filled
            if not miss.any(): break
            for dy, dx in ((-1,0),(1,0),(0,-1),(0,1)):
                sh_f = np.roll(np.roll(filled, dy, axis=0), dx, axis=1)
                sh_c = np.roll(np.roll(pl_dil, dy, axis=0), dx, axis=1)
                take = miss & sh_f
                if take.any():
                    pl_dil[take] = sh_c[take]
                    filled[take] = True
                    miss = ~filled
        em_tex = bpy.data.images.new("Armory_EmissiveProj_R7", width=1024, height=1024, alpha=True)
        em_tex.colorspace_settings.name = "sRGB"
        em_arr = np.ones((1024, 1024, 4), dtype=np.float32)
        em_arr[:, :, :3] = np.clip(pl_dil[::-1, :, :] * 0.90, 0.0, 1.0)
        em_tex.pixels.foreach_set(em_arr.ravel())
        em_tex.pack()

        em_mats = {}
        for o in bpy.context.scene.objects:
            if o.type != "MESH": continue
            onl = o.name.lower()
            is_em_obj = ("cyan" in onl) or ("amber" in onl)
            for slot in o.material_slots:
                m = slot.material
                if not m or not m.use_nodes: continue
                mnl = m.name.lower()
                if is_em_obj or ("baylight" in mnl) or ("beaconamber" in mnl):
                    em_mats[m] = ("cyan" in onl or "cyan" in mnl)

        for o in bpy.context.scene.objects:
            if o.type != "MESH": continue
            if not any(slot.material in em_mats for slot in o.material_slots): continue
            mw_o = o.matrix_world.copy()
            me = o.data
            if not me.uv_layers:
                me.uv_layers.new(name="UVMap")
            uv_layer = me.uv_layers.active.data
            for poly in me.polygons:
                mat_p = me.materials[poly.material_index] if poly.material_index < len(me.materials) else None
                if mat_p not in em_mats: continue
                for li in poly.loop_indices:
                    wp = mw_o @ me.vertices[me.loops[li].vertex_index].co
                    rel_v = wp - pos_b
                    dep_v = rel_v.dot(fwd)
                    if dep_v <= 1e-4: continue
                    nx_v = rel_v.dot(right) / (dep_v * tan_half)
                    ny_v = rel_v.dot(up)    / (dep_v * tan_half)
                    rpx_v = (nx_v + 1.0) * (rm_w * 0.5)
                    rpy_v = (1.0 - ny_v) * (rm_h * 0.5)
                    uc_v = float(np.clip((rpx_v - r_sx0) / r_side, 0.002, 0.998))
                    vc_v = float(np.clip(1.0 - (rpy_v - r_sy0) / r_side, 0.002, 0.998))
                    uv_layer[li].uv = (uc_v, vc_v)

        for mat, is_cyan in em_mats.items():
            nt = mat.node_tree
            bs = nt.nodes.get("Principled BSDF")
            if not bs: continue
            tn = nt.nodes.new("ShaderNodeTexImage")
            tn.image = em_tex
            nt.links.new(tn.outputs["Color"], bs.inputs["Base Color"])
            if "Emission Color" in bs.inputs:
                nt.links.new(tn.outputs["Color"], bs.inputs["Emission Color"])
            if "Emission Strength" in bs.inputs:
                bs.inputs["Emission Strength"].default_value = args.cyan_emissive if is_cyan else args.amber_emissive
        print(f"PROJECTED EMISSIVE MATS: {[m.name for m in em_mats]}")
    bm_all.free()
    print(f"PROJECTED faces: passA={n_a}, passB_missed={n_b} (res={rm_w}x{rm_h})")

    for name, buf in img_buffers.items():
        wgt = buf["wgt"]
        hit = wgt > 1e-4
        if not hit.any():
            continue
        proj = np.zeros_like(buf["acc"])
        proj[hit] = buf["acc"][hit] / wgt[hit, None]
        dil_hit = hit.copy()
        dil_col = proj.copy()
        for _ in range(3):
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
        orig_srgb = np.clip(buf["orig"][:, :, :3], 0.0, 1.0)
        if residual_mode:
            mult = np.clip(dil_col, 0.30, 1.85)
            alpha = np.clip(wgt, 0.0, 1.0) * args.blend
            eff_mult = 1.0 + (mult - 1.0) * alpha[:, :, None]
            blended_srgb = np.clip(orig_srgb * eff_mult, 0.0, 1.0)
            if args.sharpen > 0.0:
                blended_srgb = sharpen_rgb(blended_srgb, hit_f, amount=args.sharpen)
        else:
            proj_srgb = np.clip(dil_col * args.gain, 0.0, 1.0)
            orig_blue = orig_srgb[:, :, 2] - orig_srgb[:, :, 0]
            proj_warm = proj_srgb[:, :, 0] - proj_srgb[:, :, 2]
            cross_bleed = (orig_blue > 0.08) & (proj_warm > 0.06)
            guard = np.where(cross_bleed, 0.12, 1.0).astype(np.float32)
            alpha = np.clip(wgt, 0.0, 1.0) * args.blend * guard
            blended_srgb = orig_srgb * (1.0 - alpha[:, :, None]) + proj_srgb * alpha[:, :, None]
            if args.sharpen > 0.0:
                blended_srgb = sharpen_rgb(blended_srgb, hit_f, amount=args.sharpen)

        out = buf["orig"].copy()
        if (not residual_mode) and args.unproj_darken < 0.999:
            out[~hit_f, :3] = np.clip(out[~hit_f, :3] * args.unproj_darken, 0.0, 1.0)
        out[hit_f, :3] = np.clip(blended_srgb[hit_f], 0.0, 1.0)
        buf["im"].pixels.foreach_set(out.ravel())
        buf["im"].pack()
        print(f"REPROJ [{name}]: {hit_f.mean()*100:.1f}% texels reprojected")

    os.makedirs(os.path.dirname(args.out_glb), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=args.out_glb,
        export_format='GLB',
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
    )
    print(f"EXPORTED {args.out_glb}")

if __name__ == "__main__":
    main()
