import bpy, bmesh, math, os
import numpy as np
from mathutils import Vector, Euler, Matrix
from pathlib import Path

RAW_GLB = "/workspace/starsim-99/wrecks/xenovir_nyx_wreck/v6_work/trellis_raw_s42.glb"
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "xenovir_nyx_wreck.glb")
TARGET_SPAN = 1.36
EXPLICIT_Z_CUT = -0.05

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
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=RAW_GLB)
    for obj in list(bpy.data.objects):
        if obj.type != 'MESH': bpy.data.objects.remove(obj, do_unlink=True)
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
    obj.name = "xenovir_nyx_wreck"

    # Auto-detect and strip flat TRELLIS floor slab (if bottom 25% of Z has a sharp >4x median density spike)
    zs = np.array([v.co.z for v in obj.data.vertices])
    zmin, zmax = float(zs.min()), float(zs.max())
    hist, edges = np.histogram(zs, bins=40, range=(zmin, zmax))
    med_h = float(np.median(hist[hist > 0])) if np.any(hist > 0) else 1.0
    z_cut = EXPLICIT_Z_CUT
    if z_cut is None:
        # Check bottom 10 bins (25% of height) for flat floor slab spike
        spike_bins = [i for i in range(10) if hist[i] > med_h * 3.8]
        if spike_bins:
            last_spike = max(spike_bins)
            z_cut = float(edges[last_spike + 1]) + (zmax - zmin) * 0.005
    print(f"UNIT xenovir_nyx: zmin={zmin:.4f} zmax={zmax:.4f} med_h={med_h:.0f} z_cut={z_cut} top_low_bins={[(i, round(edges[i],4), int(hist[i])) for i in range(10)]}")
    if z_cut is not None:
        bm = bmesh.new(); bm.from_mesh(obj.data)
        to_del = [v for v in bm.verts if v.co.z < z_cut]
        if len(to_del) < len(bm.verts) * 0.75:
            bmesh.ops.delete(bm, geom=to_del, context='VERTS')
            loose = [v for v in bm.verts if not v.link_faces]
            if loose: bmesh.ops.delete(bm, geom=loose, context='VERTS')
        bm.to_mesh(obj.data); bm.free(); obj.data.update()

    # Scale uniformly to match live unit wreck footprint
    pts = [v.co for v in obj.data.vertices]
    span_xy = max(max(p.x for p in pts) - min(p.x for p in pts), max(p.y for p in pts) - min(p.y for p in pts))
    obj.data.transform(Matrix.Scale(TARGET_SPAN / max(span_xy, 1e-4), 4))
    obj.data.update()

    # Decimate cleanly to < 13,500 tris
    obj.data.calc_loop_triangles()
    cur_tris = len(obj.data.loop_triangles)
    if cur_tris > 13500:
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True); bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new(name="Decim", type='DECIMATE')
        mod.ratio = max(0.02, min(0.95, 13000.0 / float(cur_tris)))
        bpy.ops.object.modifier_apply(modifier=mod.name)

    # Strip loose vertices & strictly center XY + ground Z-min == 0.0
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

    for img in bpy.data.images:
        regrade_image(img, scale_rgb=(0.94, 0.94, 0.96), sat=0.98, gamma=1.02, max_res=768)

    obj.data.calc_loop_triangles()
    tris = len(obj.data.loop_triangles)
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format='GLB', export_apply=True, export_animations=False, export_skins=False, export_yup=True)
    print(f"BUILT xenovir_nyx_wreck v6t3 tris={tris}")

if __name__ == "__main__":
    main()
