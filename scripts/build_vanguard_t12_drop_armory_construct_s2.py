import bpy, bmesh, math, sys, os
from mathutils import Vector, Euler
args = sys.argv[sys.argv.index('--')+1:]
SRC, OUT = args[0], args[1]
OPEN = len(args) > 2 and args[2] == 'open'
ZT = float(args[3]) if len(args) > 3 else 0.34
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
bpy.context.view_layer.update()
if OPEN:
    for o in bpy.data.objects:
        if o.type!='MESH' or 'Hull' not in o.name: continue
        bm=bmesh.new(); bm.from_mesh(o.data); mw=o.matrix_world
        dele=[f for f in bm.faces if min((mw @ v.co).z for v in f.verts) > ZT]
        bmesh.ops.delete(bm, geom=dele, context='FACES')
        bm.to_mesh(o.data); bm.free(); o.data.update()

def mat(name, color, metallic=0.6, rough=0.45, emis=None, es=0.0, alpha=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = rough
    if emis is not None:
        b.inputs["Emission Color"].default_value = (*emis, 1)
        b.inputs["Emission Strength"].default_value = es
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        m.blend_method = 'BLEND'
    return m
M_DARK = mat("Mat_PodDark", (0.10, 0.105, 0.115), 0.75, 0.45)
M_STEEL = mat("Mat_PodSteel", (0.22, 0.23, 0.25), 0.8, 0.4)
M_GLASS = mat("Mat_PodGlass", (0.10, 0.30, 0.38), 0.1, 0.2, (0.15, 0.55, 0.70), 1.2, 0.75)
M_YEL = mat("Mat_PodYellow", (0.75, 0.52, 0.10), 0.35, 0.42)

def box(name, loc, scale, m, rot=(0,0,0)):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    o=bpy.context.active_object; o.name=name; o.scale=scale; o.rotation_euler=Euler(rot,'XYZ'); o.data.materials.append(m); return o
def cyl(name, loc, r, depth, m, verts=24, rot=(0,0,0)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=loc, rotation=rot)
    o=bpy.context.active_object; o.name=name; o.data.materials.append(m); bpy.ops.object.shade_smooth(); return o

# rear drop-pod cradle: blender coords, rear is -X, y = -gltf z
cx, cy = -0.76, -0.02
# base plinth
cyl("VG_S2_PodBase", (cx, cy, 0.05), 0.15, 0.10, M_DARK, 12)
# angled support legs
for i, a in enumerate([0.6, 2.5, 4.2]):
    lx, ly = cx + 0.13*math.cos(a), cy + 0.13*math.sin(a)
    box(f"VG_S2_PodLeg_{i}", (lx, ly, 0.16), (0.05, 0.05, 0.26), M_STEEL, rot=(0.25*math.sin(a), -0.25*math.cos(a), 0))
# pod body: glass cylinder with steel rings, slightly tilted
tilt = math.radians(6)
cyl("VG_S2_PodGlass", (cx, cy, 0.52), 0.105, 0.52, M_GLASS, 28, rot=(tilt, 0, 0))
for i, z in enumerate([0.27, 0.40, 0.64, 0.77]):
    cyl(f"VG_S2_PodRing_{i}", (cx, cy, z), 0.118, 0.035, M_STEEL, 28, rot=(tilt, 0, 0))
cyl("VG_S2_PodCap", (cx, cy, 0.81), 0.09, 0.06, M_DARK, 28, rot=(tilt, 0, 0))
cyl("VG_S2_PodCollar", (cx, cy, 0.25), 0.125, 0.05, M_DARK, 28, rot=(tilt, 0, 0))
# vertical ribs
for i in range(4):
    a = i*math.pi/2 + 0.4
    box(f"VG_S2_PodRib_{i}", (cx + 0.112*math.cos(a), cy + 0.112*math.sin(a), 0.52), (0.018, 0.018, 0.50), M_STEEL, rot=(tilt, 0, 0))

bpy.ops.object.select_all(action='DESELECT')
meshes=[o for o in bpy.data.objects if o.type=='MESH']
for o in meshes: o.select_set(True)
bpy.context.view_layer.objects.active=meshes[0]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_extras=True)
print('EXPORTED', OUT)
