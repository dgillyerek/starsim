import bpy, bmesh, os, sys, json, math, argparse
import numpy as np
from mathutils import Vector, Matrix

def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--in-glb", required=True)
    ap.add_argument("--field-npz", required=True)
    ap.add_argument("--out-glb", required=True)
    ap.add_argument("--step", type=float, default=0.68)
    return ap.parse_args(argv)

def main():
    args = parse_args()
    cam = json.load(open("/workspace/starsim-99/vanguard_drop/round3/locked_cam.json"))["camera"]
    fld = np.load(args.field_npz)
    dx_f, dy_f = fld["dx"], fld["dy"]
    sx0, sy0, side = float(fld["sx0"]), float(fld["sy0"]), float(fld["side"])
    scale_c2r = float(fld["scale_crop_to_raw"])
    rm_w, rm_h = int(fld["rm_w"]), int(fld["rm_h"])
    H_f, W_f = dx_f.shape

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=args.in_glb)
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
    # Keep original node hierarchy intact (do not destroy parent transforms; transform in local space via mw / mw_inv!)
    moved_total = 0
    for o in meshes:
        mw = o.matrix_world.copy()
        mw_inv = mw.inverted()
        bm = bmesh.new()
        bm.from_mesh(o.data)
        for v in bm.verts:
            wp = mw @ v.co
            # Lock underground stairwell (Z <= 0.012) and front stairwell doorway cutout (X > 0.78 and Z < 0.05)
            if wp.z <= 0.008:
                continue
            rel = wp - pos_b
            depth = rel.dot(fwd)
            if depth <= 1e-4:
                continue
            ndc_x = rel.dot(right) / (depth * tan_half)
            ndc_y = rel.dot(up)    / (depth * tan_half)
            r_px = (ndc_x + 1.0) * (rm_w * 0.5)
            r_py = (1.0 - ndc_y) * (rm_h * 0.5)
            u_crop = (r_px - sx0) / side
            v_crop = (r_py - sy0) / side
            ix = int(round(u_crop * (W_f - 1)))
            iy = int(round(v_crop * (H_f - 1)))
            if ix < 0 or ix >= W_f or iy < 0 or iy >= H_f:
                continue
            ddx_raw = float(dx_f[iy, ix]) * scale_c2r * args.step
            ddy_raw = float(dy_f[iy, ix]) * scale_c2r * args.step
            if abs(ddx_raw) + abs(ddy_raw) < 0.15:
                continue
            # Smoothly ramp out near ground plane (0.012..0.06) so Y=0 base stays flat & grounded
            z_ramp = min(1.0, max(0.0, (wp.z - 0.008) / 0.025))
            scale_3d = (depth * tan_half) / (0.5 * rm_w)
            dvec = (right * (ddx_raw * scale_3d) - up * (ddy_raw * scale_3d)) * z_ramp
            wp.x = min(1.638, max(-0.940, wp.x + dvec.x))
            wp.y = min(0.870, max(-0.690, wp.y + dvec.y))
            wp.z = max(0.008, wp.z + dvec.z * 0.85)
            v.co = mw_inv @ wp
            moved_total += 1
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()

    os.makedirs(os.path.dirname(args.out_glb), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=args.out_glb,
        export_format='GLB',
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
    )
    print(f"SCULPTED {args.out_glb} moved_verts={moved_total}")

if __name__ == "__main__":
    main()
