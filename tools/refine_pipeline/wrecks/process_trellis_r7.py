import bpy, bmesh, math, os, sys, json, argparse
from collections import deque, defaultdict
import numpy as np
from mathutils import Vector, Matrix

def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit", required=True)
    ap.add_argument("--raw-glb", required=True)
    ap.add_argument("--out-glb", required=True)
    ap.add_argument("--target-span", type=float, required=True)
    ap.add_argument("--ransac-band", type=float, default=0.28)
    ap.add_argument("--ransac-tol", type=float, default=0.015)
    ap.add_argument("--slab-cut", type=float, default=0.030)
    ap.add_argument("--slab-grow", type=float, default=0.055)
    ap.add_argument("--min-inlier-frac", type=float, default=0.06)
    ap.add_argument("--force-z-cut", type=float, default=None)
    ap.add_argument("--no-floor-cut", action="store_true")
    ap.add_argument("--scale-rgb", type=str, default="0.96,0.96,0.97")
    ap.add_argument("--sat", type=float, default=0.98)
    ap.add_argument("--gamma", type=float, default=1.02)
    ap.add_argument("--max-res", type=int, default=768)
    ap.add_argument("--target-tris", type=int, default=13000)
    ap.add_argument("--rot-z-deg", type=float, default=0.0)
    ap.add_argument("--rot-x-deg", type=float, default=0.0)
    ap.add_argument("--rot-y-deg", type=float, default=0.0)
    return ap.parse_args(argv)

def fit_floor_plane_ransac(coords, band_frac=0.28, tol_frac=0.015, n_iters=500, seed=7):
    zmin, zmax = float(coords[:, 2].min()), float(coords[:, 2].max())
    H = max(zmax - zmin, 1e-5)
    low_mask = coords[:, 2] <= (zmin + band_frac * H)
    low_pts = coords[low_mask]
    if len(low_pts) < 30:
        return None
    rng = np.random.default_rng(seed)
    sample_pts = low_pts if len(low_pts) <= 6000 else low_pts[rng.choice(len(low_pts), 6000, replace=False)]
    tol = tol_frac * H
    best_inliers = -1
    best_plane = None
    n = len(sample_pts)
    for _ in range(n_iters):
        idx = rng.choice(n, 3, replace=False)
        p0, p1, p2 = sample_pts[idx[0]], sample_pts[idx[1]], sample_pts[idx[2]]
        normal = np.cross(p1 - p0, p2 - p0)
        norm_len = np.linalg.norm(normal)
        if norm_len < 1e-8:
            continue
        normal = normal / norm_len
        if abs(normal[2]) < 0.88:
            continue
        if normal[2] < 0:
            normal = -normal
        d = -float(np.dot(normal, p0))
        dists = np.abs(sample_pts @ normal + d)
        cnt = int(np.sum(dists <= tol))
        if cnt > best_inliers:
            best_inliers = cnt
            best_plane = (normal, d)
    if best_plane is None:
        return None
    normal, d = best_plane
    dists_all = np.abs(low_pts @ normal + d)
    inliers = low_pts[dists_all <= tol]
    if len(inliers) >= 10:
        centroid = inliers.mean(axis=0)
        _, _, vt = np.linalg.svd(inliers - centroid, full_matrices=False)
        ref_n = vt[-1]
        if ref_n[2] < 0:
            ref_n = -ref_n
        if abs(ref_n[2]) >= 0.85:
            normal = ref_n
            d = -float(np.dot(normal, centroid))
    total_inliers = int(np.sum(np.abs(coords @ normal + d) <= tol))
    frac_total = total_inliers / float(len(coords))
    frac_low = int(np.sum(np.abs(low_pts @ normal + d) <= tol)) / float(len(low_pts))
    return {
        "normal": normal,
        "d": d,
        "H": H,
        "zmin": zmin,
        "zmax": zmax,
        "total_inliers": total_inliers,
        "frac_total": frac_total,
        "frac_low": frac_low,
    }

def vkey(co, q=10000.0):
    return (int(round(co.x * q)), int(round(co.y * q)), int(round(co.z * q)))

def remove_floor_ransac_and_components(obj, args):
    coords = np.array([[v.co.x, v.co.y, v.co.z] for v in obj.data.vertices], dtype=np.float64)
    zmin, zmax = float(coords[:, 2].min()), float(coords[:, 2].max())
    H = max(zmax - zmin, 1e-5)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    if args.force_z_cut is not None:
        to_del = [v for v in bm.verts if v.co.z < args.force_z_cut]
        print(f"[{args.unit}] EXPLICIT force_z_cut={args.force_z_cut:.4f} deleting {len(to_del)}/{len(bm.verts)} verts")
        if len(to_del) < len(bm.verts) * 0.80:
            bmesh.ops.delete(bm, geom=to_del, context='VERTS')
    elif not args.no_floor_cut:
        plane = fit_floor_plane_ransac(coords, band_frac=args.ransac_band, tol_frac=args.ransac_tol)
        if plane is not None:
            n_vec = plane["normal"]
            d_val = plane["d"]
            print(f"[{args.unit}] RANSAC plane normal=({n_vec[0]:.3f},{n_vec[1]:.3f},{n_vec[2]:.3f}) d={d_val:.4f} inliers={plane['total_inliers']} ({plane['frac_total']*100:.1f}% total, {plane['frac_low']*100:.1f}% low)")
            if plane["frac_total"] >= args.min_inlier_frac:
                slab_cut = args.slab_cut * H
                slab_grow = args.slab_grow * H
                n_bm = Vector((float(n_vec[0]), float(n_vec[1]), float(n_vec[2])))
                # Spatial vertex->faces map so floor BFS crosses UV seams cleanly
                pos_to_faces = defaultdict(list)
                for f in bm.faces:
                    for v in f.verts:
                        pos_to_faces[vkey(v.co)].append(f)
                seed_faces = set()
                growable_faces = set()
                for f in bm.faces:
                    c = f.calc_center_median()
                    sdist = c.dot(n_bm) + d_val
                    flat = abs(f.normal.dot(n_bm))
                    if sdist <= 0.012 * H or (sdist <= slab_cut and flat > 0.65):
                        seed_faces.add(f)
                    if sdist <= slab_grow and (flat > 0.60 or sdist <= slab_cut):
                        growable_faces.add(f)
                floor_faces = set(seed_faces)
                q = deque(seed_faces)
                while q:
                    f = q.popleft()
                    for v in f.verts:
                        for nf in pos_to_faces[vkey(v.co)]:
                            if nf not in floor_faces and nf in growable_faces:
                                floor_faces.add(nf)
                                q.append(nf)
                for f in bm.faces:
                    if f not in floor_faces:
                        if all((v.co.dot(n_bm) + d_val) <= slab_cut for v in f.verts):
                            floor_faces.add(f)
                print(f"[{args.unit}] Floor component faces to delete: {len(floor_faces)}/{len(bm.faces)} (seeds={len(seed_faces)})")
                if len(floor_faces) < len(bm.faces) * 0.78:
                    bmesh.ops.delete(bm, geom=list(floor_faces), context='FACES')
                    loose = [v for v in bm.verts if not v.link_faces]
                    if loose:
                        bmesh.ops.delete(bm, geom=loose, context='VERTS')
            else:
                print(f"[{args.unit}] RANSAC plane below threshold ({plane['frac_total']*100:.1f}% < {args.min_inlier_frac*100:.1f}%), no floor slab cut")

    # Spatial connected-component cleanup (UV-seam safe!)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    pos_to_verts = defaultdict(list)
    for v in bm.verts:
        pos_to_verts[vkey(v.co)].append(v)
    visited = set()
    comps = []
    for v in bm.verts:
        if v.index in visited:
            continue
        comp = []
        q = deque([v])
        visited.add(v.index)
        while q:
            cur = q.popleft()
            comp.append(cur)
            # Traverse both mesh edges and colocated UV-seam vertices
            for sv in pos_to_verts[vkey(cur.co)]:
                if sv.index not in visited:
                    visited.add(sv.index)
                    q.append(sv)
            for e in cur.link_edges:
                ov = e.other_vert(cur)
                if ov.index not in visited:
                    visited.add(ov.index)
                    q.append(ov)
        comps.append(comp)
    comps.sort(key=len, reverse=True)
    total_v = max(1, len(bm.verts))
    rem_zmin = min(v.co.z for v in bm.verts)
    rem_zmax = max(v.co.z for v in bm.verts)
    rem_H = max(rem_zmax - rem_zmin, 1e-5)
    del_verts = []
    kept_comps = 0
    for idx, comp in enumerate(comps):
        xs = [v.co.x for v in comp]; ys = [v.co.y for v in comp]; zs = [v.co.z for v in comp]
        dx, dy, dz = max(xs)-min(xs), max(ys)-min(ys), max(zs)-min(zs)
        flatness = dz / max(dx, dy, 1e-5)
        frac = len(comp) / float(total_v)
        is_tiny = (idx > 0 and frac < 0.005)
        is_flat_sheet = (idx > 0 and flatness < 0.07 and max(zs) < rem_zmin + 0.18 * rem_H)
        if is_tiny or is_flat_sheet:
            del_verts.extend(comp)
        else:
            kept_comps += 1
    if del_verts and len(del_verts) < total_v * 0.5:
        bmesh.ops.delete(bm, geom=del_verts, context='VERTS')
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context='VERTS')
    print(f"[{args.unit}] Spatial components: {len(comps)} total -> {kept_comps} kept (deleted {len(del_verts)}/{total_v} sliver/sheet verts)")
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()

def regrade_image(img, scale_rgb=(1.0,1.0,1.0), sat=1.0, gamma=1.0, max_res=768):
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
    if gamma != 1.0: rgb = np.power(np.clip(rgb, 1e-6, 1.0), gamma)
    if sat != 1.0:
        luma = 0.2126 * rgb[:, :, 0:1] + 0.7152 * rgb[:, :, 1:2] + 0.0722 * rgb[:, :, 2:3]
        rgb = luma + (rgb - luma) * sat
    rgb[:, :, 0] *= scale_rgb[0]; rgb[:, :, 1] *= scale_rgb[1]; rgb[:, :, 2] *= scale_rgb[2]
    arr[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    img.pixels.foreach_set(arr.ravel())
    img.pack()

def main():
    args = parse_args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=args.raw_glb)
    for obj in list(bpy.data.objects):
        if obj.type != 'MESH':
            bpy.data.objects.remove(obj, do_unlink=True)
    bpy.context.view_layer.update()
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    for o in meshes:
        mw = o.matrix_world.copy(); o.parent = None; o.data.transform(mw); o.matrix_world = Matrix.Identity(4); o.data.update()
    if len(meshes) > 1:
        bpy.ops.object.select_all(action='DESELECT')
        for o in meshes: o.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        bpy.ops.object.join()
    obj = [o for o in bpy.data.objects if o.type == 'MESH'][0]
    obj.name = f"{args.unit}_wreck"

    remove_floor_ransac_and_components(obj, args)

    if abs(args.rot_x_deg) > 1e-3:
        obj.data.transform(Matrix.Rotation(math.radians(args.rot_x_deg), 4, 'X'))
    if abs(args.rot_y_deg) > 1e-3:
        obj.data.transform(Matrix.Rotation(math.radians(args.rot_y_deg), 4, 'Y'))
    if abs(args.rot_z_deg) > 1e-3:
        obj.data.transform(Matrix.Rotation(math.radians(args.rot_z_deg), 4, 'Z'))
    obj.data.update()

    pts = [v.co for v in obj.data.vertices]
    span_xy = max(max(p.x for p in pts) - min(p.x for p in pts), max(p.y for p in pts) - min(p.y for p in pts))
    obj.data.transform(Matrix.Scale(args.target_span / max(span_xy, 1e-4), 4))
    obj.data.update()

    obj.data.calc_loop_triangles()
    cur_tris = len(obj.data.loop_triangles)
    if cur_tris > args.target_tris + 500:
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True); bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new(name="Decim", type='DECIMATE')
        mod.ratio = max(0.02, min(0.95, float(args.target_tris) / float(cur_tris)))
        bpy.ops.object.modifier_apply(modifier=mod.name)

    bm = bmesh.new(); bm.from_mesh(obj.data)
    loose = [v for v in bm.verts if not v.link_faces]
    if loose: bmesh.ops.delete(bm, geom=loose, context='VERTS')
    bm.to_mesh(obj.data); bm.free(); obj.data.update()

    pts = [v.co for v in obj.data.vertices]
    cx = (min(p.x for p in pts) + max(p.x for p in pts)) * 0.5
    cy = (min(p.y for p in pts) + max(p.y for p in pts)) * 0.5
    mz = min(p.z for p in pts)
    obj.data.transform(Matrix.Translation((-cx, -cy, -mz)))
    obj.data.update()

    srgb = tuple(float(x) for x in args.scale_rgb.split(","))
    for img in bpy.data.images:
        regrade_image(img, scale_rgb=srgb, sat=args.sat, gamma=args.gamma, max_res=args.max_res)

    obj.data.calc_loop_triangles()
    tris = len(obj.data.loop_triangles)
    os.makedirs(os.path.dirname(args.out_glb), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=args.out_glb, export_format='GLB', export_apply=True, export_animations=False, export_skins=False, export_yup=True)
    print(f"BUILT {args.unit}_wreck R7 tris={tris} out={args.out_glb}")

if __name__ == "__main__":
    main()
