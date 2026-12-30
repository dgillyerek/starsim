import bpy, bmesh, math, os, sys
from mathutils import Vector, Euler
args = sys.argv[sys.argv.index('--')+1:]
OUT = args[0]
SRC = "/workspace/starsim-99/building_states/vanguard/final/vanguard_t12_drop_armory_construct_s1.glb"
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
bpy.context.view_layer.update()

def mat(name, color, metallic=0.7, rough=0.45, emis=None, es=0.0):
    m = bpy.data.materials.get(name)
    if m: return m
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = rough
    if emis:
        b.inputs["Emission Color"].default_value = (*emis, 1)
        b.inputs["Emission Strength"].default_value = es
    return m

# darken existing materials toward gunmetal
for m in bpy.data.materials:
    if not m.use_nodes: continue
    b = m.node_tree.nodes.get("Principled BSDF")
    if not b: continue
    if "Beacon" in m.name: continue
    bc = b.inputs["Base Color"]
    if not bc.is_linked:
        c = bc.default_value
        bc.default_value = (c[0]*0.16, c[1]*0.165, c[2]*0.18, 1)
    b.inputs["Metallic"].default_value = max(b.inputs["Metallic"].default_value, 0.7)
    b.inputs["Roughness"].default_value = 0.42

M_STEEL = mat("Mat_DarkSteel", (0.075, 0.08, 0.09), 0.82, 0.40)
M_PLATE = mat("Mat_DarkPlate", (0.10, 0.105, 0.115), 0.75, 0.48)
M_EDGE = mat("Mat_EdgeSteel", (0.16, 0.165, 0.175), 0.8, 0.38)
M_YEL = mat("Mat_HazardYellow", (0.62, 0.44, 0.08), 0.3, 0.5)
M_CABLE = mat("Mat_CableBlack", (0.02, 0.02, 0.022), 0.1, 0.7)
M_PISTON = mat("Mat_PistonChrome", (0.45, 0.46, 0.48), 0.95, 0.2)

def box(name, loc, scale, m, rot=(0,0,0)):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    o = bpy.context.active_object; o.name = name; o.scale = scale
    o.rotation_euler = Euler(rot, 'XYZ'); o.data.materials.append(m)
    return o

def beam(name, p1, p2, thick, m):
    v1, v2 = Vector(p1), Vector(p2)
    d = v2 - v1; L = d.length
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(v1+v2)/2)
    o = bpy.context.active_object; o.name = name
    o.scale = (thick, thick, L)
    o.rotation_mode = 'QUATERNION'
    o.rotation_quaternion = d.normalized().to_track_quat('Z', 'Y')
    o.data.materials.append(m)
    return o

def cyl(name, p1, p2, r, m, verts=12):
    v1, v2 = Vector(p1), Vector(p2); d = v2-v1
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=d.length, location=(v1+v2)/2)
    o = bpy.context.active_object; o.name = name
    o.rotation_mode = 'QUATERNION'
    o.rotation_quaternion = d.normalized().to_track_quat('Z', 'Y')
    o.data.materials.append(m)
    return o

# Rear drop-pod support: tall door slab with X bracing, framed, sitting behind the gantry (blender -X)
# existing gantry at x=-0.74, z up to 0.77. Door behind it.
dx = -0.765
box("VG_S1_DoorSlab", (dx, 0.02, 0.41), (0.035, 0.50, 0.64), M_PLATE)
box("VG_S1_DoorFrameL", (dx, -0.25, 0.42), (0.06, 0.05, 0.68), M_STEEL)
box("VG_S1_DoorFrameR", (dx, 0.29, 0.42), (0.06, 0.05, 0.68), M_STEEL)
box("VG_S1_DoorFrameTop", (dx, 0.02, 0.735), (0.06, 0.60, 0.05), M_STEEL)
box("VG_S1_DoorFrameMid", (dx - 0.022, 0.02, 0.42), (0.02, 0.52, 0.035), M_EDGE)
beam("VG_S1_DoorX1", (dx - 0.025, -0.22, 0.12), (dx - 0.025, 0.26, 0.72), 0.028, M_EDGE)
beam("VG_S1_DoorX2", (dx - 0.025, 0.26, 0.12), (dx - 0.025, -0.22, 0.72), 0.028, M_EDGE)
bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.045, depth=0.03, location=(dx - 0.03, 0.02, 0.42), rotation=(0, math.radians(90), 0))
bpy.context.active_object.name = "VG_S1_DoorHub"; bpy.context.active_object.data.materials.append(M_EDGE)
# hydraulic pistons flanking the door, angled
for i, yy in enumerate([-0.36, 0.40]):
    cyl(f"VG_S1_PistonBody_{i}", (-0.83, yy, 0.08), (-0.79, yy, 0.40), 0.035, M_STEEL)
    cyl(f"VG_S1_PistonRod_{i}", (-0.79, yy, 0.40), (-0.75, yy, 0.66), 0.018, M_PISTON)
    box(f"VG_S1_PistonFoot_{i}", (-0.83, yy, 0.07), (0.10, 0.12, 0.06), M_STEEL)

# foundation greebles: cable trenches, circular recesses, hazard stripes along deck edges
for i, yy in enumerate([-0.40, 0.44]):
    box(f"VG_S1_Trench_{i}", (0.02, yy, 0.088), (1.10, 0.05, 0.012), M_STEEL)
    for k in range(9):
        box(f"VG_S1_TrenchRib_{i}_{k}", (-0.48 + k*0.125, yy, 0.096), (0.025, 0.06, 0.008), M_EDGE)
for i, (cx, cy) in enumerate([(-0.30, -0.12), (0.28, 0.18)]):
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.13, depth=0.012, location=(cx, cy, 0.088))
    o = bpy.context.active_object; o.name = f"VG_S1_RoundPad_{i}"; o.data.materials.append(M_STEEL)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.13, minor_radius=0.012, major_segments=24, minor_segments=6, location=(cx, cy, 0.094))
    o = bpy.context.active_object; o.name = f"VG_S1_RoundRim_{i}"; o.data.materials.append(M_EDGE)
    for k in range(4):
        a = k * math.pi / 2 + 0.4
        beam(f"VG_S1_RoundSpoke_{i}_{k}", (cx, cy, 0.095), (cx + 0.12*math.cos(a), cy + 0.12*math.sin(a), 0.095), 0.012, M_EDGE)
# hazard stripes along front and side edges of the deck
for k in range(10):
    x = -0.50 + k * 0.115
    box(f"VG_S1_HazardF_{k}", (x, -0.50, 0.083), (0.055, 0.035, 0.006), M_YEL, rot=(0, 0, math.radians(35)))
for k in range(6):
    y = -0.30 + k * 0.13
    box(f"VG_S1_HazardS_{k}", (0.62, y, 0.083), (0.035, 0.055, 0.006), M_YEL, rot=(0, 0, math.radians(35)))

# cables: black cable runs from corners across the pad and to the frame
def cable(name, pts, r=0.009):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'
    sp = cu.splines.new('BEZIER'); sp.bezier_points.add(len(pts)-1)
    for bp, p in zip(sp.bezier_points, pts):
        bp.co = Vector(p); bp.handle_left_type = 'AUTO'; bp.handle_right_type = 'AUTO'
    cu.bevel_depth = r; cu.bevel_resolution = 2; cu.use_fill_caps = True
    ob = bpy.data.objects.new(name, cu); bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(M_CABLE)
    return ob
cable("VG_S1_Cable_0", [(-0.56, -0.52, 0.10), (-0.30, -0.56, 0.085), (0.10, -0.55, 0.085), (0.40, -0.57, 0.085), (0.64, -0.52, 0.10)])
cable("VG_S1_Cable_1", [(0.64, -0.52, 0.10), (0.70, -0.20, 0.085), (0.68, 0.20, 0.085), (0.64, 0.56, 0.10)])
cable("VG_S1_Cable_2", [(-0.52, 0.52, 0.10), (-0.20, 0.58, 0.085), (0.20, 0.57, 0.085), (0.62, 0.56, 0.10)])
cable("VG_S1_Cable_3", [(-0.56, -0.52, 0.10), (-0.66, -0.40, 0.085), (-0.74, -0.26, 0.12)])
cable("VG_S1_Cable_4", [(-0.30, -0.12, 0.095), (-0.05, -0.30, 0.09), (0.25, -0.40, 0.09), (0.40, -0.56, 0.088)])
for o in list(bpy.data.objects):
    if o.type == 'CURVE':
        bpy.context.view_layer.objects.active = o
        o.select_set(True); bpy.ops.object.convert(target='MESH'); o.select_set(False)

# small foundation boxes / equipment at corners
for i, (x, y) in enumerate([(-0.62, -0.50), (0.66, 0.50), (-0.62, 0.50)]):
    box(f"VG_S1_Equip_{i}", (x, y, 0.11), (0.10, 0.08, 0.07), M_PLATE)
    box(f"VG_S1_EquipTop_{i}", (x, y, 0.15), (0.07, 0.05, 0.012), M_EDGE)

bpy.ops.object.select_all(action='DESELECT')
for o in bpy.data.objects:
    if o.type == 'MESH': o.select_set(True)
bpy.context.view_layer.objects.active = [o for o in bpy.data.objects if o.type == 'MESH'][0]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_extras=True, export_apply=True)
print("EXPORTED", OUT, os.path.getsize(OUT))
