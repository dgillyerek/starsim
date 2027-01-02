import sys, bpy, bmesh
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=argv[0])
tot_small = 0; tot_small_f = 0; tot_isl = 0
for o in [o for o in bpy.data.objects if o.type == "MESH"]:
    bm = bmesh.new(); bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.faces.ensure_lookup_table()
    seen = set(); comps = []
    for f in bm.faces:
        if f.index in seen: continue
        st = [f]; seen.add(f.index); c = 0
        while st:
            g = st.pop(); c += 1
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index); st.append(h)
        comps.append(c)
    comps.sort(reverse=True)
    sm = [c for c in comps if c <= 6]
    tot_small += len(sm); tot_small_f += sum(sm); tot_isl += len(comps)
    print("POS", o.name, "islands", len(comps), "small<=6", len(sm), "smallfaces", sum(sm), "top", comps[:4])
    bm.free()
print("POSTOTAL islands", tot_isl, "small", tot_small, "smallfaces", tot_small_f)
