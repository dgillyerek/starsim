#!/usr/bin/env python3
import bpy, bmesh, math, os, sys, json, argparse
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit", required=True)
    ap.add_argument("--in-glb", required=True)
    ap.add_argument("--out-glb", required=True)
    ap.add_argument("--blend", type=float, default=0.72)
    ap.add_argument("--gain", type=float, default=1.08)
    ap.add_argument("--gamma", type=float, default=1.00)
    ap.add_argument("--ndotv-min", type=float, default=0.14)
    ap.add_argument("--ndotv-full", type=float, default=0.42)
    ap.add_argument("--erode-px", type=int, default=3)
    ap.add_argument("--scale-xyz", type=str, default="1.0,1.0,1.0")
    ap.add_argument("--shift-screen", type=str, default="0.0,0.0")
    ap.add_argument("--max-res", type=int, default=768)
    return ap.parse_args(argv)

def erode_mask(m, r=3):
    if r <= 0: return m
    out = m.copy()
    for _ in range(r):
        p = np.pad(out, 1, mode='constant', constant_values=False)
        out = p[1:-1,1:-1] & p[:-2,1:-1] & p[2:,1:-1] & p[1:-1,:-2] & p[1:-1,2:]
    return out

def load_concept_and_mask(cpath, mpath, erode_px=3):
    ci = bpy.data.images.load(cpath)
    mi = bpy.data.images.load(mpath)
    if (ci.size[0], ci.size[1]) != (1024, 1024): ci.scale(1024, 1024)
    if (mi.size[0], mi.size[1]) != (1024, 1024): mi.scale(1024, 1024)
    c_arr = np.empty(1024 * 1024 * 4, dtype=np.float32); ci.pixels.foreach_get(c_arr)
    # Blender image pixels are bottom-to-top; flip vertically so row 0 = top of image!
    c_rgb = c_arr.reshape((1024, 1024, 4))[::-1, :, :3].copy()
    m_arr = np.empty(1024 * 1024 * 4, dtype=np.float32); mi.pixels.foreach_get(m_arr)
    m_a = m_arr.reshape((1024, 1024, 4))[::-1, :, 3] > (32.0 / 255.0)
    m_a = erode_mask(m_a, erode_px)
    bpy.data.images.remove(ci); bpy.data.images.remove(mi)
    return c_rgb, m_a

def get_albedo_image_for_mat(mat):
    if not mat or not mat.use_nodes: return None
    for node in mat.node_tree.nodes:
        if node.type == 'BSDF_PRINCIPLED':
            bc = node.inputs.get('Base Color')
            if bc and bc.is_linked:
                src = bc.links[0].from_node
                if src.type == 'TEX_IMAGE' and src.image:
                    return src.image
                # Follow one hop (e.g. MixRGB / HueSat)
                for inp in src.inputs:
                    if inp.is_linked and inp.links[0].from_node.type == 'TEX_IMAGE' and inp.links[0].from_node.image:
                        return inp.links[0].from_node.image
    return None

def main():
    args = parse_args()
    W = "/workspace/starsim-99/wrecks"
    with open(f"{W}/locked_cameras_r10.json") as f:
        cam = json.load(f)[args.unit]

    bpy.ops.wm.read_factory_settings(use_empty=True)
    c_rgb, c_mask = load_concept_and_mask(
        f"{W}/{args.unit}_wreck/concept_crop.png",
        f"{W}/{args.unit}_wreck/concept_mask_v4.png",
        erode_px=args.erode_px,
    )

    bpy.ops.import_scene.gltf(filepath=args.in_glb)
    for o in list(bpy.data.objects):
        if o.type != 'MESH': bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.view_layer.update()
    meshes = [o for o in bpy.data.objects if o.type == 'MESH' and len(o.data.vertices) > 0]
    for o in meshes:
        mw = o.matrix_world.copy(); o.parent = None; o.data.transform(mw); o.matrix_world = Matrix.Identity(4)

    sx, sy, sz = [float(x) for x in args.scale_xyz.split(",")]
    if (sx, sy, sz) != (1.0, 1.0, 1.0):
        M_s = Matrix.Diagonal((sx, sy, sz, 1.0))
        for o in meshes: o.data.transform(M_s)
        all_pts = [v.co for o in meshes for v in o.data.vertices]
        mz = min(p.z for p in all_pts)
        for o in meshes:
            for v in o.data.vertices: v.co.z = max(0.0, v.co.z - mz)
            o.data.update()

    # Exact Three.js camera converted to Blender Z-up: Three(X,Y,Z) -> Blender(X,-Z,Y)
    az = math.radians(cam["az"]); el = math.radians(cam["el"])
    dist = cam["dist"]; fov = cam["fov"]
    tx, ty, tz = cam["target"]
    px_t = tx + dist * math.cos(el) * math.sin(az)
    py_t = ty + dist * math.sin(el)
    pz_t = tz + dist * math.cos(el) * math.cos(az)

    pos_b = Vector((px_t, -pz_t, py_t))
    tgt_b = Vector((tx, -tz, ty))
    fwd = (tgt_b - pos_b).normalized()
    right = fwd.cross(Vector((0.0, 0.0, 1.0))).normalized()
    up = right.cross(fwd).normalized()
    tan_half = math.tan(math.radians(fov) * 0.5)

    # Apply optional locked-camera screen-plane floor shift (sx=+screen-right, sy=+screen-up projected onto XY floor)
    ssx, ssy = [float(x) for x in args.shift_screen.split(",")]
    if ssx != 0.0 or ssy != 0.0:
        r_xy = Vector((right.x, right.y, 0.0)).normalized()
        u_xy = Vector((fwd.x, fwd.y, 0.0)).normalized()
        dvec = r_xy * ssx + u_xy * ssy
        for o in meshes:
            for v in o.data.vertices:
                v.co.x += dvec.x; v.co.y += dvec.y
            o.data.update()

    # Build combined BVH across ALL meshes for exact occlusion depth testing!
    bm_all = bmesh.new()
    for o in meshes:
        bm_all.from_mesh(o.data)
    bmesh.ops.triangulate(bm_all, faces=bm_all.faces[:])
    bvh = BVHTree.FromBMesh(bm_all)
    bm_all.free()

    # Collect unique albedo images to reproject
    img_bufs = {}
    for o in meshes:
        me = o.data
        if not me.uv_layers.active: continue
        uv_data = me.uv_layers.active.data
        me.calc_loop_triangles()
        mats = me.materials

        for tri in me.loop_triangles:
            mat = mats[tri.material_index] if (mats and tri.material_index < len(mats)) else None
            img = get_albedo_image_for_mat(mat)
            if img is None or img.size[0] == 0: continue
            if img.name not in img_bufs:
                if max(img.size[0], img.size[1]) > args.max_res:
                    s = args.max_res / float(max(img.size[0], img.size[1]))
                    img.scale(max(1, int(img.size[0]*s)), max(1, int(img.size[1]*s)))
                iw, ih = img.size[0], img.size[1]
                arr = np.empty(iw * ih * 4, dtype=np.float32)
                img.pixels.foreach_get(arr)
                arr = arr.reshape((ih, iw, 4))
                img_bufs[img.name] = {
                    "img": img, "w": iw, "h": ih, "orig": arr.copy(),
                    "acc": np.zeros((ih, iw, 3), dtype=np.float32),
                    "wgt": np.zeros((ih, iw), dtype=np.float32),
                }
            buf = img_bufs[img.name]
            iw, ih = buf["w"], buf["h"]

            v0, v1, v2 = [me.vertices[vi].co for vi in tri.vertices]
            n_tri = (v1 - v0).cross(v2 - v0)
            if n_tri.length < 1e-10: continue
            n_tri.normalize()
            cent = (v0 + v1 + v2) * (1.0 / 3.0)
            vdir = (pos_b - cent)
            cdist = vdir.length
            if cdist < 1e-5: continue
            vdir /= cdist
            ndotv = n_tri.dot(vdir)
            if ndotv <= args.ndotv_min: continue

            # Fast triangle-level occlusion check at centroid + 3 vertices (reject fully occluded early)
            u0, u1, u2 = [uv_data[li].uv for li in tri.loops]
            # Wrap UVs into [0,1)
            ux0, uy0 = (u0.x % 1.0) * (iw - 1), (u0.y % 1.0) * (ih - 1)
            ux1, uy1 = (u1.x % 1.0) * (iw - 1), (u1.y % 1.0) * (ih - 1)
            ux2, uy2 = (u2.x % 1.0) * (iw - 1), (u2.y % 1.0) * (ih - 1)

            min_u = max(0, int(math.floor(min(ux0, ux1, ux2))))
            max_u = min(iw - 1, int(math.ceil(max(ux0, ux1, ux2))))
            min_v = max(0, int(math.floor(min(uy0, uy1, uy2))))
            max_v = min(ih - 1, int(math.ceil(max(uy0, uy1, uy2))))
            if max_u < min_u or max_v < min_v: continue
            # Skip seam-wrapping giant UV triangles
            if (max_u - min_u) > iw * 0.4 or (max_v - min_v) > ih * 0.4: continue

            denom = (uy1 - uy2) * (ux0 - ux2) + (ux2 - ux1) * (uy0 - uy2)
            if abs(denom) < 1e-6: continue

            # Grazing weight
            t_ang = max(0.0, min(1.0, (ndotv - args.ndotv_min) / max(1e-4, args.ndotv_full - args.ndotv_min)))
            w_ang = t_ang * t_ang * (3.0 - 2.0 * t_ang)

            # Check centroid depth first; for tiny tris (<=16 texels), reuse centroid occlusion!
            area_px = (max_u - min_u + 1) * (max_v - min_v + 1)
            hit_loc, _, _, hit_dist = bvh.ray_cast(pos_b, (cent - pos_b).normalized(), cdist - 2e-3)
            cent_occ = (hit_loc is not None)
            if cent_occ and area_px <= 25: continue

            us = np.arange(min_u, max_u + 1, dtype=np.float32)
            vs = np.arange(min_v, max_v + 1, dtype=np.float32)
            UU, VV = np.meshgrid(us, vs)
            b0 = ((uy1 - uy2) * (UU - ux2) + (ux2 - ux1) * (VV - uy2)) / denom
            b1 = ((uy2 - uy0) * (UU - ux2) + (ux0 - ux2) * (VV - uy2)) / denom
            b2 = 1.0 - b0 - b1
            inside = (b0 >= -0.02) & (b1 >= -0.02) & (b2 >= -0.02)
            if not np.any(inside): continue

            ys_i, xs_i = np.where(inside)
            for idx in range(len(ys_i)):
                iy = min_v + int(ys_i[idx]); ix = min_u + int(xs_i[idx])
                w0, w1, w2 = float(b0[ys_i[idx], xs_i[idx]]), float(b1[ys_i[idx], xs_i[idx]]), float(b2[ys_i[idx], xs_i[idx]])
                P = v0 * w0 + v1 * w1 + v2 * w2
                vp = P - pos_b
                zc = vp.dot(fwd)
                if zc <= 0.05: continue
                if area_px > 25:
                    pdist = vp.length
                    hl, _, _, _ = bvh.ray_cast(pos_b, vp / pdist, pdist - 2e-3)
                    if hl is not None: continue
                ndc_x = vp.dot(right) / (zc * tan_half)
                ndc_y = vp.dot(up) / (zc * tan_half)
                px = int(round((ndc_x * 0.5 + 0.5) * 1023.0))
                py = int(round((0.5 - ndc_y * 0.5) * 1023.0))
                if 0 <= px < 1024 and 0 <= py < 1024 and c_mask[py, px]:
                    buf["acc"][iy, ix] += c_rgb[py, px] * w_ang
                    buf["wgt"][iy, ix] += w_ang

    # Apply blended reprojection & pack
    for name, buf in img_bufs.items():
        wgt = buf["wgt"]
        hit = wgt > 1e-4
        hit_pct = 100.0 * hit.sum() / max(1, wgt.size)
        out_arr = buf["orig"].copy()
        if np.any(hit):
            proj_rgb = buf["acc"][hit] / wgt[hit, None]
            # Convert plate sRGB -> slightly lifted albedo to compensate for Three.js PBR shading
            proj_rgb = np.clip(proj_rgb * args.gain, 0.0, 1.0)
            if args.gamma != 1.0:
                proj_rgb = np.power(np.clip(proj_rgb, 1e-6, 1.0), args.gamma)
            eff_b = np.clip(args.blend * np.minimum(1.0, wgt[hit]), 0.0, 1.0)[:, None]
            out_arr[hit, :3] = out_arr[hit, :3] * (1.0 - eff_b) + proj_rgb * eff_b
        buf["img"].pixels.foreach_set(out_arr.ravel())
        buf["img"].pack()
        print(f"REPROJ {args.unit} [{name}]: {hit_pct:.1f}% texels reprojected (hidden faces untouched)")

    os.makedirs(os.path.dirname(args.out_glb), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=args.out_glb, export_format='GLB', export_apply=True, export_animations=False, export_skins=False, export_yup=True)
    print("SAVED REPROJ:", args.out_glb)

if __name__ == "__main__":
    main()
