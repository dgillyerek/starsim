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
ap.add_argument("--sdf-strength", type=float, default=0.0)
ap.add_argument("--reproject", action="store_true")
ap.add_argument("--reproj-alpha", type=float, default=0.72)
ap.add_argument("--fg-gain", type=float, default=1.0)
ap.add_argument("--emissive-scale", type=float, default=1.0)
ap.add_argument("--delight", type=float, default=0.32)
ap.add_argument("--max-res", type=int, default=1024)
args = ap.parse_args(argv)

BP = "/workspace/starsim-99/biome_props/round_r1"
with open(f"{BP}/locked_cameras_r1.json") as f:
    meta = json.load(f)[args.asset]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=args.in_glb)

meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
bpy.ops.object.select_all(action="DESELECT")
for o in meshes: o.select_set(True)
if meshes:
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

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
    u = 0.5 * (xc / (zc * tan_half) + 1.0)
    v = 0.5 * (1.0 - yc / (zc * tan_half))
    return (u, v, zc)

# 1. Watertight SDF silhouette sculpt
if args.sdf_npz and os.path.exists(args.sdf_npz) and args.sdf_strength > 0.0:
    dat = np.load(args.sdf_npz)
    dx_map, dy_map = dat["dx"], dat["dy"]
    H, W = dx_map.shape
    for o in meshes:
        me = o.data
        for v in me.vertices:
            pr = proj_uv(v.co)
            if pr is None: continue
            u, vv, zc = pr
            px = int(np.clip(round(u * (W - 1)), 0, W - 1))
            py = int(np.clip(round(vv * (H - 1)), 0, H - 1))
            dpx = float(dx_map[py, px]) * args.sdf_strength
            dpy = float(dy_map[py, px]) * args.sdf_strength
            if abs(dpx) < 1e-4 and abs(dpy) < 1e-4: continue
            world_per_px = (2.0 * zc * tan_half) / float(W)
            v.co = v.co + right * (dpx * world_per_px) - up * (dpy * world_per_px)
        me.update()

    # Clamp floor Z_min == 0.0 in Blender (= Y_min == 0.0 in glTF)
    zmin = min((v.co.z for o in meshes for v in o.data.vertices), default=0.0)
    if abs(zmin) > 1e-5:
        for o in meshes:
            for v in o.data.vertices:
                v.co.z -= zmin
            o.data.update()

# Optional emissive scale (e.g. tame over-bright bloom on axiom_spire core)
if args.emissive_scale != 1.0:
    for mat in bpy.data.materials:
        if not mat or not mat.use_nodes: continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf and "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value *= args.emissive_scale

# 2. De-lit BVH depth-tested plate reprojection
if args.reproject:
    c_im = Image.open(meta["concept_crop"]).convert("RGB")
    m_im = Image.open(meta["concept_mask"]).convert("RGBA").resize(c_im.size, Image.NEAREST)
    plate = np.array(c_im, dtype=np.float32) / 255.0
    mask = np.array(m_im)[:, :, 3] > 32
    PH, PW = plate.shape[:2]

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

    if img_buffers:
        plate_lin = np.where(plate <= 0.04045, plate / 12.92, ((plate + 0.055) / 1.055) ** 2.4)
        # Scale BVH tolerance proportionally to prop world size (~0.0025 * dist)
        eps = max(0.03, dist * 0.0025)
        for o in meshes:
            me = o.data
            if not me.uv_layers: continue
            uv_data = me.uv_layers.active.data
            me.calc_loop_triangles()
            for tri in me.loop_triangles:
                mat = me.materials[tri.material_index] if tri.material_index < len(me.materials) else None
                if not mat or not mat.use_nodes: continue
                bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if not bsdf or not bsdf.inputs["Base Color"].is_linked: continue
                src = bsdf.inputs["Base Color"].links[0].from_node
                if src.type != "TEX_IMAGE" or not src.image or src.image.name not in img_buffers: continue
                buf = img_buffers[src.image.name]
                w, h = buf["w"], buf["h"]

                v0, v1, v2 = [me.vertices[vi].co for vi in tri.vertices]
                nrm = (v1 - v0).cross(v2 - v0)
                if nrm.length < 1e-10: continue
                nrm.normalize()
                cent = (v0 + v1 + v2) / 3.0
                ndotv = nrm.dot((cam_pos - cent).normalized())
                if ndotv <= 0.05: continue

                uv0, uv1, uv2 = [uv_data[li].uv for li in tri.loops]
                u_min = max(0, int(math.floor(min(uv0.x, uv1.x, uv2.x) * (w - 1))))
                u_max = min(w - 1, int(math.ceil(max(uv0.x, uv1.x, uv2.x) * (w - 1))))
                v_min = max(0, int(math.floor(min(uv0.y, uv1.y, uv2.y) * (h - 1))))
                v_max = min(h - 1, int(math.ceil(max(uv0.y, uv1.y, uv2.y) * (h - 1))))
                if u_max < u_min or v_max < v_min: continue

                bbox_span = max(u_max - u_min, v_max - v_min)
                per_texel = bbox_span >= 6
                if not per_texel:
                    rd = cent - cam_pos
                    rl = rd.length
                    hl, _, _, hd = bvh.ray_cast(cam_pos, rd / rl, rl)
                    if hl is not None and hd < rl - eps: continue

                ax, ay = uv0.x * (w - 1), uv0.y * (h - 1)
                bx, by = uv1.x * (w - 1), uv1.y * (h - 1)
                cx, cy = uv2.x * (w - 1), uv2.y * (h - 1)
                denom = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
                if abs(denom) < 1e-6: continue
                inv_d = 1.0 / denom
                wt = float(ndotv ** 0.7)

                for py_i in range(v_min, v_max + 1):
                    for px_i in range(u_min, u_max + 1):
                        l0 = ((by - cy) * (px_i - cx) + (cx - bx) * (py_i - cy)) * inv_d
                        l1 = ((cy - ay) * (px_i - cx) + (ax - cx) * (py_i - cy)) * inv_d
                        l2 = 1.0 - l0 - l1
                        if l0 < -0.02 or l1 < -0.02 or l2 < -0.02: continue
                        p3 = v0 * l0 + v1 * l1 + v2 * l2
                        if per_texel:
                            rd = p3 - cam_pos
                            rl = rd.length
                            hl, _, _, hd = bvh.ray_cast(cam_pos, rd / rl, rl)
                            if hl is not None and hd < rl - eps: continue
                        pr = proj_uv(p3)
                        if pr is None: continue
                        pu = int(round(pr[0] * (PW - 1)))
                        pv = int(round(pr[1] * (PH - 1)))
                        if pu < 0 or pu >= PW or pv < 0 or pv >= PH or not mask[pv, pu]: continue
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
                if args.fg_gain != 1.0:
                    back = ~hit
                    out_arr[back, :3] = np.clip(out_arr[back, :3] * (1.0 + 0.40 * (args.fg_gain - 1.0)), 0.0, 1.0)
            buf["im"].pixels.foreach_set(out_arr.ravel())
            buf["im"].pack()
    bm_all.free()

bpy.ops.export_scene.gltf(
    filepath=args.out_glb,
    export_format="GLB",
    export_image_format="JPEG",
    export_jpeg_quality=90,
    export_materials="EXPORT",
    export_texcoords=True,
    export_normals=True,
)
print("EXPORTED_BP:", args.out_glb)
