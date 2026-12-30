import bpy, sys, os
args = sys.argv[sys.argv.index('--')+1:]
SRC, OUT = args[0], args[1]
BODY = float(args[2]); SAC = float(args[3]); COC = float(args[4])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
def scale_mat(m, f, ef=None):
    if not m.use_nodes: return
    nt = m.node_tree; b = nt.nodes.get("Principled BSDF")
    if not b: return
    bc = b.inputs["Base Color"]
    if bc.is_linked:
        src = bc.links[0].from_socket; nt.links.remove(bc.links[0])
        mix = nt.nodes.new("ShaderNodeMix"); mix.data_type='RGBA'; mix.blend_type='MULTIPLY'
        mix.inputs["Factor"].default_value = 1.0
        mix.inputs[7].default_value = (f, f, f, 1)
        nt.links.new(src, mix.inputs[6]); nt.links.new(mix.outputs[2], bc)
    else:
        c = bc.default_value; bc.default_value = (c[0]*f, c[1]*f, c[2]*f, c[3])
    e = ef if ef is not None else f
    b.inputs["Emission Strength"].default_value *= e
for m in bpy.data.materials:
    n = m.name
    if n.startswith("Xenovir_Polyp_PBR"): scale_mat(m, BODY)
    elif n.startswith(("Mat_Sac", "Mat_Embryo")): scale_mat(m, SAC)
    elif n.startswith("Mat_Cocoon"): scale_mat(m, COC)
    elif n.startswith("Mat_LeakedIchor"): scale_mat(m, SAC)
    print("MAT", n)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_extras=True)
print("EXPORTED", OUT)
