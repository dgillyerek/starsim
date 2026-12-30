import bpy, bmesh, math, random, sys, os
from mathutils import Vector
from mathutils.bvhtree import BVHTree
args = sys.argv[sys.argv.index('--')+1:]
SRC, OUT = args[0], args[1]
TINT = float(args[2]) if len(args) > 2 else 1.0
NW = int(args[3]) if len(args) > 3 else 14
RAD = float(args[4]) if len(args) > 4 else 0.012
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
bpy.context.view_layer.update()
dome = bpy.data.objects.get("Xeno_S2_BioDome")
if TINT != 1.0:
    m = dome.data.materials[0]
    b = m.node_tree.nodes.get("Principled BSDF")
    c = b.inputs["Base Color"].default_value
    b.inputs["Base Color"].default_value = (c[0]*TINT, c[1]*TINT, c[2]*TINT, c[3])
    b.inputs["Emission Strength"].default_value *= TINT

dg = bpy.context.evaluated_depsgraph_get()
bvh = BVHTree.FromObject(dome, dg)
cs = [dome.matrix_world @ Vector(c) for c in dome.bound_box]
center = sum(cs, Vector()) / 8

mat = bpy.data.materials.new("Mat_XenoS2Web"); mat.use_nodes = True
b = mat.node_tree.nodes.get("Principled BSDF")
b.inputs["Base Color"].default_value = (0.09, 0.03, 0.10, 1)
b.inputs["Metallic"].default_value = 0.2
b.inputs["Roughness"].default_value = 0.35

rng = random.Random(3)
def surf(d):
    d = d.normalized()
    hit = bvh.ray_cast(center + d * 3.0, -d)
    if hit[0] is None:
        return None
    return hit[0] + hit[1] * 0.003

def tube(name, pts, radius):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'
    sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts):
        p.co = (*q, 1)
    cu.bevel_depth = radius; cu.bevel_resolution = 2; cu.use_fill_caps = True
    ob = bpy.data.objects.new(name, cu); bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat)

made = 0
# veins: random walks across dome surface, biased to stay on upper/front
for i in range(NW):
    a = rng.uniform(0, 2*math.pi)
    el = rng.uniform(-0.1, 1.2)
    d = Vector((math.cos(a)*math.cos(el), math.sin(a)*math.cos(el), math.sin(el)))
    step = Vector((rng.uniform(-1,1), rng.uniform(-1,1), rng.uniform(-0.6,0.6)))
    step = (step - d * step.dot(d)).normalized() * 0.16
    pts = []
    for k in range(9):
        p = surf(d)
        if p is not None and p.z > 0.12:
            pts.append(p)
        d = (d + step + Vector((rng.uniform(-0.05,0.05),)*3)).normalized()
        if rng.random() < 0.25:
            step = (step + Vector((rng.uniform(-0.1,0.1), rng.uniform(-0.1,0.1), rng.uniform(-0.05,0.05))))
            step = (step - d*step.dot(d)).normalized() * 0.16
    if len(pts) > 2:
        tube(f"Xeno_S2_Web_{i}", pts, RAD); made += 1
print("WEBS", made)
for o in list(bpy.data.objects):
    if o.type == 'CURVE':
        bpy.context.view_layer.objects.active = o
        o.select_set(True); bpy.ops.object.convert(target='MESH'); o.select_set(False)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_extras=True)
print("EXPORTED", OUT)
