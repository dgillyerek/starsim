import sys, bpy
from mathutils import Vector
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=sys.argv[sys.argv.index("--")+1])
bpy.context.view_layer.update()
allp = []
for o in bpy.data.objects:
    if o.type != "MESH": continue
    pts = [o.matrix_world @ v.co for v in o.data.vertices]
    t = [(p.x, p.z, -p.y) for p in pts]
    allp += t
    hi = sorted(t, key=lambda p: -p[0])[:3]
    print("B", o.name, "min", [round(min(p[i] for p in t),3) for i in range(3)], "max", [round(max(p[i] for p in t),3) for i in range(3)], "frontmost", [(round(a,3),round(b,3),round(c,3)) for a,b,c in hi])
print("ALL min", [round(min(p[i] for p in allp),3) for i in range(3)], "max", [round(max(p[i] for p in allp),3) for i in range(3)])
