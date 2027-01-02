
import bpy, bmesh
from mathutils import Vector

REPO = "/workspace/starsim-99/repo/assets/models"
for u in ["xenovir_maw", "vanguard_ranger", "xenovir_nyx", "axiom_tessera", "vanguard_aegis"]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=f"{REPO}/{u}.glb")
    bpy.context.view_layer.update()
    o = [x for x in bpy.data.objects if x.type == 'MESH' and len(x.data.vertices) > 100][0]
    mw = o.matrix_world
    # Print bbox of each vertex group
    vg_names = {g.index: g.name for g in o.vertex_groups}
    vg_pts = {g.name: [] for g in o.vertex_groups}
    for v in o.data.vertices:
        if v.groups:
            best_g = max(v.groups, key=lambda g: g.weight)
            if best_g.weight > 0.3:
                vg_pts[vg_names[best_g.group]].append(mw @ v.co)
    print(f"=== {u} vertex group bboxes (world X,Y,Z) ===")
    for name, pts in vg_pts.items():
        if not pts: continue
        mn = [round(min(p[i] for p in pts), 2) for i in range(3)]
        mx = [round(max(p[i] for p in pts), 2) for i in range(3)]
        print(f"  {name:14s} n={len(pts):5d} min={mn} max={mx}")
