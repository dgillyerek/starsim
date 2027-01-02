#!/usr/bin/env python3
import sys, os, math, json, argparse
import bpy, bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np
from PIL import Image, ImageFilter

argv = sys.argv[sys.argv.index("--") + 1:]
ap = argparse.ArgumentParser()
ap.add_argument("--in-glb", required=True)
ap.add_argument("--out-glb", required=True)
ap.add_argument("--asset", required=True)
ap.add_argument("--sdf-npz", default="")
ap.add_argument("--sdf-strength", type=float, default=1.0)
ap.add_argument("--reproject", action="store_true")
ap.add_argument("--project-untextured", action="store_true")
ap.add_argument("--project-blend-sacs", action="store_true")
ap.add_argument("--reproj-alpha", type=float, default=0.80)
ap.add_argument("--fg-gain", type=float, default=1.0)
ap.add_argument("--delight", type=float, default=0.45)
ap.add_argument("--sac-darken", type=float, default=1.0, help="Scale baseColor & emissive on BLEND sac/core materials (e.g. 0.45 for Xenovir early/mid)")
ap.add_argument("--max-res", type=int, default=1024)
args = ap.parse_args(argv)

R1 = "/workspace/starsim-99/building_states/round_r1"
with open(f"{R1}/locked_cameras_r1.json") as f:
    meta = json.load(f)[args.asset]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=args.in_glb)

meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
if meshes:
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

# Camera in glTF Y-up -> Blender Z-up: (x, y, z)_gltf = (x, -z, y)_blender => (x, y, z)_blender = (x, -z_g, y_g)
# Wait: let's verify exact Three.js -> Blender mapping used in sculpt_and_reproject_r14.py:
# In Three.js capture.mjs:
#   az_rad = deg(az), el_rad = deg(el)
#   cam_g = target + dist * (cos(el)*sin(az), sin(el), cos(el)*cos(az))
# In Blender glTF importer (Y-up -> Z-up): (xg, yg, zg) -> (xg, -zg, yg)
az = math.radians(meta["az"])
el = math.radians(meta["el"])
dist = float(meta["dist"])
fov = math.radians(meta["fov"])
tg = meta["target"]

def g2b(v):
    return Vector((v[0], -v[2], v[1]))

tgt = g2b(tg)
cam_g = [
    tg[0] + dist * math.cos(el) * math.sin(az),
    tg[1] + dist * math.sin(el),
    tg[2] + dist * math.cos(el) * math.cos(az),
]
cam_pos = g2b(cam_g)
fwd = (tgt - cam_pos).normalized()
world_up = Vector((0.0, 0.0, 1.0))
right = fwd.cross(world_up).normalized()
up = right.cross(fwd).normalized()
tan_half = math.tan(fov * 0.5)

def proj_uv(p):
    d = p - cam_pos
    zc = d.dot(fwd)
    if zc <= 1e-4:
        return None
    xc = d.dot(right)
    yc = d.dot(up)
    ndc_x = xc / (zc * tan_half)
    ndc_y = yc / (zc * tan_half)
    u = 0.5 * (ndc_x + 1.0)
    v = 0.5 * (1.0 - ndc_y)
    return (u, v, zc)

# 1. Watertight SDF silhouette sculpt
if args.sdf_npz and os.path.exists(args.sdf_npz) and args.sdf_strength > 0.0:
    dat = np.load(args.sdf_npz)
    dx_map = dat["dx"]
    dy_map = dat["dy"]
    H, W = dx_map.shape
    for o in meshes:
        me = o.data
        for v in me.vertices:
            pr = proj_uv(v.co)
            if pr is None:
                continue
            u, vv, zc = pr
            px = int(np.clip(round(u * (W - 1)), 0, W - 1))
            py = int(np.clip(round(vv * (H - 1)), 0, H - 1))
            dpx = float(dx_map[py, px]) * args.sdf_strength
            dpy = float(dy_map[py, px]) * args.sdf_strength
            if abs(dpx) < 1e-4 and abs(dpy) < 1e-4:
                continue
            # Pixel delta to world delta at depth zc
            world_per_px = (2.0 * zc * tan_half) / float(W)
            delta = right * (dpx * world_per_px) - up * (dpy * world_per_px)
            v.co = v.co + delta
        me.update()

    # Clamp floor Z_min == 0.0 in Blender (= Y_min == 0.0 in glTF)
    zmin = min((v.co.z for o in meshes for v in o.data.vertices), default=0.0)
    if abs(zmin) > 1e-5:
        for o in meshes:
            for v in o.data.vertices:
                v.co.z -= zmin
            o.data.update()

# 2. Optional sac/core darken for Xenovir overly bright procedural cyan sacs
if args.sac_darken != 1.0:
    for mat in bpy.data.materials:
        if not mat or not mat.use_nodes:
            continue
        lname = mat.name.lower()
        if any(k in lname for k in ("sac", "core", "myc")):
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if not bsdf:
                continue
            if not bsdf.inputs["Base Color"].is_linked:
                c = list(bsdf.inputs["Base Color"].default_value)
                # Shift overly bright cyan toward concept's dark organic purple-teal
                bsdf.inputs["Base Color"].default_value = (
                    min(1.0, c[0] * args.sac_darken * 1.15),
                    c[1] * args.sac_darken * 0.72,
                    c[2] * args.sac_darken * 0.85,
                    c[3],
                )
            if "Emission Color" in bsdf.inputs and not bsdf.inputs["Emission Color"].is_linked:
                ec = list(bsdf.inputs["Emission Color"].default_value)
                bsdf.inputs["Emission Color"].default_value = (
                    ec[0] * args.sac_darken,
                    ec[1] * args.sac_darken * 0.70,
                    ec[2] * args.sac_darken * 0.85,
                    ec[3],
                )
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value *= args.sac_darken

# 3. De-lit BVH depth-tested plate reprojection
if args.reproject:
    c_im = Image.open(meta["concept_crop"]).convert("RGB")
    m_im = Image.open(meta["concept_mask"]).convert("RGBA").resize(c_im.size, Image.NEAREST)
    plate = np.array(c_im, dtype=np.float32) / 255.0
    mask = np.array(m_im)[:, :, 3] > 32
    PH, PW = plate.shape[:2]

    # De-light plate so baked lighting doesn't double-shadow in-game
    if args.delight > 0.0:
        luma = 0.2126 * plate[:, :, 0] + 0.7152 * plate[:, :, 1] + 0.0722 * plate[:, :, 2]
        fg_vals = luma[mask]
        mean_l = float(np.clip(np.median(fg_vals), 0.14, 0.82)) if fg_vals.size > 0 else 0.42
        l_fill = np.where(mask, luma, mean_l)
        l_blur = np.array(
            Image.fromarray(np.clip(l_fill * 255.0, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=32)),
            dtype=np.float32,
        ) / 255.0
        ratio = np.clip(mean_l / np.clip(l_blur, mean_l * 0.42, mean_l * 1.9), 0.65, 1.85)
        plate = np.clip(plate * (ratio[:, :, None] ** args.delight), 0.0, 1.0)

    if args.fg_gain != 1.0:
        plate = np.clip(plate * args.fg_gain, 0.0, 1.0)

    # Optionally convert untextured opaque non-emissive materials to a clean projected texture
    if args.project_untextured:
        skip_kw = ("fire", "glow", "holo", "crack", "saliva", "core", "myc")
        untex_mats = []
        for mat in bpy.data.materials:
            if not mat or not mat.use_nodes:
                continue
            if mat.blend_method == "BLEND" and not (args.project_blend_sacs and "sac" in mat.name.lower()):
                continue
            lname = mat.name.lower()
            if any(k in lname for k in skip_kw):
                continue
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if not bsdf or bsdf.inputs["Base Color"].is_linked:
                continue
            untex_mats.append((mat, bsdf))

        # Assign planar camera-projected UVs + baked color texture to untextured opaque meshes!
        if untex_mats:
            tex_im = bpy.data.images.new(name="BS_Projected_Untex", width=args.max_res, height=args.max_res, alpha=True)
            # Fill default with concept mean fg color
            fg_rgb = plate[mask].mean(axis=0) if mask.any() else np.array([0.35, 0.35, 0.38], dtype=np.float32)
            base_arr = np.zeros((args.max_res, args.max_res, 4), dtype=np.float32)
            base_arr[:, :, :3] = fg_rgb
            base_arr[:, :, 3] = 1.0
            # Direct plate copy into UV [0,1]x[0,1] (flipped Y for Blender image origin bottom-left)
            pl_res = np.array(
                Image.fromarray(np.clip(plate * 255.0, 0, 255).astype(np.uint8)).resize((args.max_res, args.max_res), Image.Resampling.LANCZOS),
                dtype=np.float32,
            ) / 255.0
            mk_res = np.array(
                Image.fromarray((mask.astype(np.uint8) * 255)).resize((args.max_res, args.max_res), Image.NEAREST)
            ) > 127
            # Pure-numpy iterative dilation of plate into non-mask pixels (no scipy in Blender)
            pl_dil = pl_res.copy()
            filled = mk_res.copy()
            pl_dil[~filled] = fg_rgb
            for _ in range(16):
                miss = ~filled
                if not miss.any():
                    break
                for dy, dx in ((-1,0),(1,0),(0,-1),(0,1)):
                    sh_f = np.roll(np.roll(filled, dy, axis=0), dx, axis=1)
                    take = miss & sh_f
                    if take.any():
                        pl_dil[take] = np.roll(np.roll(pl_dil, dy, axis=0), dx, axis=1)[take]
                        filled[take] = True
                        miss = ~filled
            # Convert sRGB -> linear for Blender image pixels
            lin = np.where(pl_dil <= 0.04045, pl_dil / 12.92, ((pl_dil + 0.055) / 1.055) ** 2.4)
            base_arr[:, :, :3] = lin[::-1, :, :]
            tex_im.pixels.foreach_set(base_arr.ravel())
            tex_im.pack()

            untex_set = {m for m, _ in untex_mats}
            for o in meshes:
                has_u = any(m in untex_set for m in o.data.materials)
                if not has_u:
                    continue
                me = o.data
                if not me.uv_layers:
                    me.uv_layers.new(name="UVMap")
                uv_layer = me.uv_layers.active.data
                for poly in me.polygons:
                    mat = me.materials[poly.material_index] if poly.material_index < len(me.materials) else None
                    if mat not in untex_set:
                        continue
                    for li in poly.loop_indices:
                        vco = me.vertices[me.loops[li].vertex_index].co
                        pr = proj_uv(vco)
                        if pr is not None:
                            uv_layer[li].uv = (float(np.clip(pr[0], 0.002, 0.998)), float(np.clip(1.0 - pr[1], 0.002, 0.998)))

            for mat, bsdf in untex_mats:
                orig_col = list(bsdf.inputs["Base Color"].default_value)[:3]
                nt = mat.node_tree
                tex_node = nt.nodes.new("ShaderNodeTexImage")
                tex_node.image = tex_im
                mix_node = nt.nodes.new("ShaderNodeMix")
                mix_node.data_type = "RGBA"
                mix_node.inputs["Factor"].default_value = args.reproj_alpha
                mix_node.inputs["A"].default_value = (orig_col[0], orig_col[1], orig_col[2], 1.0)
                nt.links.new(tex_node.outputs["Color"], mix_node.inputs["B"])
                nt.links.new(mix_node.outputs["Result"], bsdf.inputs["Base Color"])

    # Build combined BVH for accurate front-surface visibility test
    bm_all = bmesh.new()
    for o in meshes:
        bm_all.from_mesh(o.data)
    bmesh.ops.triangulate(bm_all, faces=bm_all.faces[:])
    bm_all.faces.ensure_lookup_table()
    bvh = BVHTree.FromBMesh(bm_all)

    def find_base_tex(mat):
        if not mat or not mat.use_nodes:
            return None
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if not bsdf or not bsdf.inputs["Base Color"].is_linked:
            return None
        src = bsdf.inputs["Base Color"].links[0].from_node
        if src.type == "TEX_IMAGE" and src.image:
            return src.image
        if src.type in ("MIX", "MIX_RGB"):
            for inp in src.inputs:
                if inp.is_linked and inp.links[0].from_node.type == "TEX_IMAGE" and inp.links[0].from_node.image:
                    return inp.links[0].from_node.image
        return None

    # Collect existing Base Color image textures (including behind ShaderNodeMix)
    img_buffers = {}
    for o in meshes:
        for mat in o.data.materials:
            im = find_base_tex(mat)
            if not im:
                continue
            if im.name not in img_buffers:
                w, h = im.size[0], im.size[1]
                if w == 0 or h == 0:
                    continue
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

    # Rasterize visible triangles into existing UV textures
    if img_buffers:
        plate_lin = np.where(plate <= 0.04045, plate / 12.92, ((plate + 0.055) / 1.055) ** 2.4)
        for o in meshes:
            me = o.data
            if not me.uv_layers:
                continue
            uv_data = me.uv_layers.active.data
            me.calc_loop_triangles()
            for tri in me.loop_triangles:
                mat = me.materials[tri.material_index] if tri.material_index < len(me.materials) else None
                im = find_base_tex(mat)
                if not im or im.name not in img_buffers:
                    continue
                buf = img_buffers[im.name]
                w, h = buf["w"], buf["h"]

                v0, v1, v2 = [me.vertices[vi].co for vi in tri.vertices]
                nrm = (v1 - v0).cross(v2 - v0)
                if nrm.length < 1e-10:
                    continue
                nrm.normalize()
                cent = (v0 + v1 + v2) / 3.0
                view_dir = (cam_pos - cent).normalized()
                ndotv = nrm.dot(view_dir)
                if ndotv <= 0.05:
                    continue

                # BVH depth test from camera to triangle centroid
                ray_dir = (cent - cam_pos)
                ray_len = ray_dir.length
                hit_loc, _, _, hit_dist = bvh.ray_cast(cam_pos, ray_dir / ray_len, ray_len)
                if hit_loc is not None and hit_dist < ray_len - 0.025:
                    continue

                uv0, uv1, uv2 = [uv_data[li].uv for li in tri.loops]
                u_min = max(0, int(math.floor(min(uv0.x, uv1.x, uv2.x) * (w - 1))))
                u_max = min(w - 1, int(math.ceil(max(uv0.x, uv1.x, uv2.x) * (w - 1))))
                v_min = max(0, int(math.floor(min(uv0.y, uv1.y, uv2.y) * (h - 1))))
                v_max = min(h - 1, int(math.ceil(max(uv0.y, uv1.y, uv2.y) * (h - 1))))
                if u_max < u_min or v_max < v_min:
                    continue

                # Barycentric rasterization inside triangle UV bbox
                ax, ay = uv0.x * (w - 1), uv0.y * (h - 1)
                bx, by = uv1.x * (w - 1), uv1.y * (h - 1)
                cx, cy = uv2.x * (w - 1), uv2.y * (h - 1)
                denom = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
                if abs(denom) < 1e-6:
                    continue
                inv_d = 1.0 / denom
                wt = float(ndotv ** 0.7)

                for py_i in range(v_min, v_max + 1):
                    for px_i in range(u_min, u_max + 1):
                        l0 = ((by - cy) * (px_i - cx) + (cx - bx) * (py_i - cy)) * inv_d
                        l1 = ((cy - ay) * (px_i - cx) + (ax - cx) * (py_i - cy)) * inv_d
                        l2 = 1.0 - l0 - l1
                        if l0 < -0.02 or l1 < -0.02 or l2 < -0.02:
                            continue
                        p3 = v0 * l0 + v1 * l1 + v2 * l2
                        pr = proj_uv(p3)
                        if pr is None:
                            continue
                        pu = int(round(pr[0] * (PW - 1)))
                        pv = int(round(pr[1] * (PH - 1)))
                        if pu < 0 or pu >= PW or pv < 0 or pv >= PH or not mask[pv, pu]:
                            continue
                        buf["acc"][py_i, px_i] += plate_lin[pv, pu] * wt
                        buf["wgt"][py_i, px_i] += wt

        for name, buf in img_buffers.items():
            hit = buf["wgt"] > 1e-5
            out_arr = buf["orig"].copy()
            if hit.any():
                proj_rgb = np.zeros_like(buf["acc"])
                proj_rgb[hit] = buf["acc"][hit] / buf["wgt"][hit, None]
                a = args.reproj_alpha
                out_arr[hit, :3] = out_arr[hit, :3] * (1.0 - a) + proj_rgb[hit] * a
                # Gentle harmonic gain on non-hit backfaces so 360 views stay cohesive
                if args.fg_gain != 1.0:
                    back = ~hit
                    out_arr[back, :3] = np.clip(out_arr[back, :3] * (1.0 + 0.5 * (args.fg_gain - 1.0)), 0.0, 1.0)
            buf["im"].pixels.foreach_set(out_arr.ravel())
            buf["im"].pack()

    bm_all.free()

# Export clean glTF binary (preserving exact materials & tri count)
bpy.ops.export_scene.gltf(
    filepath=args.out_glb,
    export_format="GLB",
    export_image_format="JPEG",
    export_jpeg_quality=88,
    export_materials="EXPORT",
    export_texcoords=True,
    export_normals=True,
)
print("EXPORTED:", args.out_glb)
