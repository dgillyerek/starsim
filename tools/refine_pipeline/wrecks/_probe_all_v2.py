
import bpy, os
from mathutils import Vector

REPO = "/workspace/starsim-99/repo/assets/models"
units = [
    "xenovir_maw", "vanguard_ranger", "xenovir_nyx", "axiom_tessera",
    "vanguard_valkyrie", "vanguard_aegis", "xenovir_vesper", "axiom_weaver", "axiom_vector"
]
for u in units:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=f"{REPO}/{u}.glb")
    bpy.context.view_layer.update()
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    arms = [o for o in bpy.data.objects if o.type == 'ARMATURE']
    print(f"=== {u} (meshes={len(meshes)}, arms={len(arms)}) ===")
    for o in meshes:
        if len(o.data.vertices) < 100: continue
        mw = o.matrix_world
        pts = [mw @ v.co for v in o.data.vertices]
        mn = [round(min(p[i] for p in pts), 2) for i in range(3)]
        mx = [round(max(p[i] for p in pts), 2) for i in range(3)]
        vgs = [g.name for g in o.vertex_groups]
        mats = [m.name for m in o.data.materials if m]
        print(f"  mesh={o.name} verts={len(o.data.vertices)} min={mn} max={mx} mats={mats[:4]} vgroups({len(vgs)})={vgs[:12]}")
