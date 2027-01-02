#!/usr/bin/env python3
import bpy, bmesh, math, os, sys, argparse
import numpy as np
from mathutils import Euler, Matrix

def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--in-glb", required=True)
    ap.add_argument("--out-glb", required=True)
    ap.add_argument("--concept", required=True)
    ap.add_argument("--cmask", required=True)
    ap.add_argument("--blend", type=float, default=0.65)
    ap.add_argument("--scale-rgb", type=str, default="1.0,1.0,1.0")
    ap.add_argument("--sat", type=float, default=1.0)
    ap.add_argument("--gamma", type=float, default=1.0)
    ap.add_argument("--rot-x-deg", type=float, default=0.0)
    ap.add_argument("--rot-y-deg", type=float, default=0.0)
    ap.add_argument("--rot-z-deg", type=float, default=0.0)
    ap.add_argument("--scale-xyz", type=str, default="1.0,1.0,1.0")
    ap.add_argument("--max-res", type=int, default=768)
    return ap.parse_args(argv)

def load_plate_stats(cpath, mpath):
    ci = bpy.data.images.load(cpath)
    mi = bpy.data.images.load(mpath)
    cw, ch = ci.size[0], ci.size[1]
    c_arr = np.empty(cw * ch * 4, dtype=np.float32); ci.pixels.foreach_get(c_arr)
    c_rgb = c_arr.reshape((ch, cw, 4))[:, :, :3]
    mw, mh = mi.size[0], mi.size[1]
    m_arr = np.empty(mw * mh * 4, dtype=np.float32); mi.pixels.foreach_get(m_arr)
    m_l = m_arr.reshape((mh, mw, 4))[:, :, 0] > 0.5
    if (mw, mh) != (cw, ch):
        mi.scale(cw, ch)
        m_arr = np.empty(cw * ch * 4, dtype=np.float32); mi.pixels.foreach_get(m_arr)
        m_l = m_arr.reshape((ch, cw, 4))[:, :, 0] > 0.5
    fg = c_rgb[m_l]
    mean = fg.mean(axis=0)
    std = np.maximum(fg.std(axis=0), 0.03)
    bpy.data.images.remove(ci); bpy.data.images.remove(mi)
    return mean, std

def match_albedo(img, tgt_mean, tgt_std, blend=0.65, scale_rgb=(1,1,1), sat=1.0, gamma=1.0, max_res=768):
    w, h = img.size[0], img.size[1]
    if w == 0 or h == 0: return
    if max(w, h) > max_res:
        s = max_res / float(max(w, h))
        img.scale(max(1, int(w * s)), max(1, int(h * s)))
        w, h = img.size[0], img.size[1]
    arr = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    arr = arr.reshape((h, w, 4))
    rgb = np.clip(arr[:, :, :3], 0.0, 1.0)

    # Match stats over non-padding pixels (luma > 0.015)
    luma_raw = 0.2126 * rgb[:,:,0] + 0.7152 * rgb[:,:,1] + 0.0722 * rgb[:,:,2]
    valid = luma_raw > 0.015
    if np.sum(valid) > 100 and blend > 0.0:
        cur_mean = rgb[valid].mean(axis=0)
        cur_std = np.maximum(rgb[valid].std(axis=0), 0.03)
        # Note: Three.js lighting attenuates albedo slightly, so target albedo is ~1.35x rendered plate luminance
        adj_mean = tgt_mean * 0.86
        adj_std = tgt_std * 0.92
        matched = (rgb - cur_mean) * (adj_std / cur_std) + adj_mean
        matched = np.clip(matched, 0.0, 1.0)
        rgb = rgb * (1.0 - blend) + matched * blend

    if gamma != 1.0:
        rgb = np.power(np.clip(rgb, 1e-6, 1.0), gamma)
    if sat != 1.0:
        luma = 0.2126 * rgb[:,:,0:1] + 0.7152 * rgb[:,:,1:2] + 0.0722 * rgb[:,:,2:3]
        rgb = luma + (rgb - luma) * sat
    rgb[:,:,0] *= scale_rgb[0]
    rgb[:,:,1] *= scale_rgb[1]
    rgb[:,:,2] *= scale_rgb[2]
    arr[:,:,:3] = np.clip(rgb, 0.0, 1.0)
    img.pixels.foreach_set(arr.ravel())
    img.pack()

def main():
    args = parse_args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    tgt_mean, tgt_std = load_plate_stats(args.concept, args.cmask)
    bpy.ops.import_scene.gltf(filepath=args.in_glb)
    for o in list(bpy.data.objects):
        if o.type != 'MESH': bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.view_layer.update()
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    for o in meshes:
        mw = o.matrix_world.copy(); o.parent = None; o.data.transform(mw); o.matrix_world = Matrix.Identity(4)

    sx, sy, sz = [float(x) for x in args.scale_xyz.split(",")]
    if (sx, sy, sz) != (1.0, 1.0, 1.0):
        M_s = Matrix.Diagonal((sx, sy, sz, 1.0))
        for o in meshes: o.data.transform(M_s)
    if args.rot_x_deg or args.rot_y_deg or args.rot_z_deg:
        R = Euler((math.radians(args.rot_x_deg), math.radians(args.rot_y_deg), math.radians(args.rot_z_deg)), 'XYZ').to_matrix().to_4x4()
        for o in meshes: o.data.transform(R)

    all_pts = [v.co for o in meshes for v in o.data.vertices]
    cx = (min(p.x for p in all_pts) + max(p.x for p in all_pts)) * 0.5
    cy = (min(p.y for p in all_pts) + max(p.y for p in all_pts)) * 0.5
    mz = min(p.z for p in all_pts)
    for o in meshes:
        for v in o.data.vertices:
            v.co.x -= cx; v.co.y -= cy; v.co.z = max(0.0, v.co.z - mz)
        o.data.update()

    sr = tuple(float(x) for x in args.scale_rgb.split(","))
    for img in bpy.data.images:
        n = img.name.lower()
        if "normal" in n or "rough" in n or "metal" in n or "orm" in n:
            continue
        match_albedo(img, tgt_mean, tgt_std, blend=args.blend, scale_rgb=sr, sat=args.sat, gamma=args.gamma, max_res=args.max_res)

    os.makedirs(os.path.dirname(args.out_glb), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=args.out_glb, export_format='GLB', export_apply=True, export_animations=False, export_skins=False, export_yup=True)
    print("REGRADED:", args.out_glb, "tgt_mean=", [round(float(x),3) for x in tgt_mean])

if __name__ == "__main__":
    main()
