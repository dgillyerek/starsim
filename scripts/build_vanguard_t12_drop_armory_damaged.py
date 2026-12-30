import bpy, sys, os
args = sys.argv[sys.argv.index('--')+1:]
SRC, OUT = args[0], args[1]
# pairs name_prefix=factor
spec = dict(a.split('=') for a in args[2:])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
for m in bpy.data.materials:
    for pre, f in spec.items():
        if not m.name.startswith(pre): continue
        f = float(f)
        if not m.use_nodes: continue
        nt = m.node_tree; b = nt.nodes.get("Principled BSDF")
        bc = b.inputs["Base Color"]
        if bc.is_linked:
            src = bc.links[0].from_socket; nt.links.remove(bc.links[0])
            mix = nt.nodes.new("ShaderNodeMix"); mix.data_type='RGBA'; mix.blend_type='MULTIPLY'
            mix.inputs["Factor"].default_value = 1.0
            mix.inputs[7].default_value = (f, f, f, 1)
            nt.links.new(src, mix.inputs[6]); nt.links.new(mix.outputs[2], bc)
        else:
            c = bc.default_value; bc.default_value = (c[0]*f, c[1]*f, c[2]*f, c[3])
        print("SCALED", m.name, f)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_extras=True)
print("EXPORTED", OUT)
