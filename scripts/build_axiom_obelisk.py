import bpy, math, sys, os
argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb = argv[0], argv[1]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)

for obj in bpy.context.scene.objects:
    if obj.type != 'MESH':
        continue
    name = obj.name
    mw = obj.matrix_world
    mwi = mw.inverted()
    me = obj.data
    if 'Prism' in name or 'Crystal' in name:
        for v in me.vertices:
            wp = mw @ v.co
            wp.x *= 0.84
            wp.y *= 0.84
            v.co = mwi @ wp
        me.update()
    elif 'Halo' in name or 'Ring' in name:
        zs = [(mw @ v.co).z for v in me.vertices]
        cz = 0.5 * (min(zs) + max(zs))
        for v in me.vertices:
            wp = mw @ v.co
            r = math.hypot(wp.x, wp.y)
            if r > 1e-4:
                wp.x *= 0.90
                wp.y *= 0.90
            wp.z = cz + (wp.z - cz) * 0.92 + 0.04
            v.co = mwi @ wp
        me.update()
    elif 'Pylon' in name:
        zs = [(mw @ v.co).z for v in me.vertices]
        zmin, zmax = min(zs), max(zs)
        zspan = max(zmax - zmin, 1e-4)
        for v in me.vertices:
            wp = mw @ v.co
            t = (wp.z - zmin) / zspan
            rad_mul = 0.92 if t < 0.15 else (0.94 if t > 0.78 else 1.00)
            wp.x *= rad_mul
            wp.y *= rad_mul
            v.co = mwi @ wp
        me.update()

for mat in bpy.data.materials:
    if not mat.use_nodes:
        continue
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if not bsdf:
        continue
    mn = mat.name.lower()
    if 'crystal' in mn or 'prism' in mn or 'emiss' in mn or 'glow' in mn:
        if 'Emission Strength' in bsdf.inputs:
            bsdf.inputs['Emission Strength'].default_value = max(bsdf.inputs['Emission Strength'].default_value, 1.35)
    elif 'gold' not in mn:
        bc = bsdf.inputs['Base Color']
        if not bc.is_linked:
            c = list(bc.default_value)
            bc.default_value = (min(1.0, c[0] + 0.04), min(1.0, c[1] + 0.042), min(1.0, c[2] + 0.048), c[3])

bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', export_animations=True, export_yup=True)
print("EXPORTED OBELISK V4:", out_glb, os.path.getsize(out_glb))
