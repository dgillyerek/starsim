import sys, bpy
argv = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=argv[0])
for o in bpy.data.objects:
    if o.type == "MESH":
        me = o.data
        me.calc_loop_triangles()
        import bmesh
        bm = bmesh.new(); bm.from_mesh(me)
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
        print("MESH", o.name, "parent", o.parent.name if o.parent else None, "verts", len(me.vertices), "tris", len(me.loop_triangles), "uvs", [u.name for u in me.uv_layers], "islands", len(comps), "small<=6", sum(1 for c in comps if c <= 6), "smallfaces", sum(c for c in comps if c <= 6))
    else:
        print("NODE", o.name, o.type)
for m in bpy.data.materials:
    if m.use_nodes:
        b = m.node_tree.nodes.get("Principled BSDF")
        if b:
            print("MAT", m.name, "emis", tuple(round(x,3) for x in b.inputs["Emission Color"].default_value), "estr", b.inputs["Emission Strength"].default_value, "metal", b.inputs["Metallic"].default_value, "rough", b.inputs["Roughness"].default_value)
        for n in m.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                print("  TEX", n.image.name, n.image.size[:], [l.from_node.name + ":" + l.from_socket.name + "->" + l.to_socket.name for l in n.outputs[0].links])
for a in bpy.data.actions:
    print("ACTION", a.name)
