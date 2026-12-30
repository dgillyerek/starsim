import bpy, bmesh, math, random, os, sys
from mathutils import Vector, Euler

args = sys.argv[sys.argv.index('--')+1:]
OUT = args[0]
SRC = "/workspace/starsim-99/building_states/xenovir/final/xenovir_t12_gestation_polyp_construct_s1.glb"

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
bpy.context.view_layer.update()

for o in list(bpy.data.objects):
    if o.name.startswith(("Torus", "Cone", "Xeno_S1_BioDome", "Xeno_S1_BioCore", "central_body_core", "chitin_forelegs")):
        bpy.data.objects.remove(o, do_unlink=True)

def mat(name, color, metallic=0.1, rough=0.5, emis=None, es=0.0, alpha=1.0):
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

# darken the slab forelegs? removed. Darken rocks slightly to match basalt
M_SAC = mat("Mat_XenoEggSac", (0.05, 0.30, 0.38), 0.0, 0.10, (0.04, 0.42, 0.50), 0.55, 0.9)
M_SAC2 = mat("Mat_XenoEggSacDeep", (0.04, 0.22, 0.32), 0.0, 0.12, (0.03, 0.32, 0.42), 0.45, 0.92)
M_WEB = mat("Mat_XenoChitinWeb", (0.07, 0.025, 0.08), 0.25, 0.32)
M_HORN = mat("Mat_XenoHorn", (0.09, 0.035, 0.10), 0.25, 0.35)
M_ROOT = mat("Mat_XenoRoot", (0.06, 0.03, 0.07), 0.1, 0.5)
M_MYC = mat("Mat_XenoMycelium", (0.15, 0.55, 0.62), 0.0, 0.3, (0.12, 0.65, 0.72), 1.6)
M_MEM = mat("Mat_XenoMembrane", (0.09, 0.03, 0.10), 0.05, 0.45)

# Egg sacs: (x, y_blender, z, radius, scale)
sacs = [
    (0.02, 0.02, 0.38, 0.28, (1.1, 1.0, 0.85)),
    (-0.28, 0.10, 0.34, 0.22, (1.0, 1.0, 0.85)),
    (0.30, -0.06, 0.33, 0.22, (1.0, 0.95, 0.85)),
    (0.05, -0.27, 0.32, 0.21, (1.05, 1.0, 0.82)),
    (-0.12, 0.29, 0.33, 0.20, (1.0, 1.0, 0.85)),
    (0.34, 0.20, 0.31, 0.18, (1.0, 1.0, 0.85)),
    (-0.36, -0.13, 0.30, 0.18, (1.0, 1.0, 0.85)),
    (0.20, 0.26, 0.44, 0.16, (1.0, 1.0, 0.85)),
    (-0.18, -0.22, 0.42, 0.16, (1.0, 1.0, 0.85)),
]
for i, (x, y, z, r, s) in enumerate(sacs):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=r, location=(x, y, z))
    o = bpy.context.active_object; o.name = f"Xeno_S1_Egg_{i}"
    o.scale = s
    o.data.materials.append(M_SAC if i % 3 else M_SAC2)
    bpy.ops.object.shade_smooth()

# base membrane skirt joining eggs to ground
bpy.ops.mesh.primitive_uv_sphere_add(segments=28, ring_count=14, radius=0.46, location=(0.0, 0.0, 0.25))
o = bpy.context.active_object; o.name = "Xeno_S1_MembraneBase"; o.scale = (1.15, 1.05, 0.32)
o.data.materials.append(M_MEM); bpy.ops.object.shade_smooth()

def tube(name, pts, radius, m, res=3):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'
    sp = cu.splines.new('BEZIER'); sp.bezier_points.add(len(pts) - 1)
    for bp, p in zip(sp.bezier_points, pts):
        bp.co = Vector(p); bp.handle_left_type = 'AUTO'; bp.handle_right_type = 'AUTO'
        bp.radius = 1.0
    cu.bevel_depth = radius; cu.bevel_resolution = res; cu.use_fill_caps = True
    ob = bpy.data.objects.new(name, cu); bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(m)
    return ob

# webbing: net of veins over the cluster, following an ellipsoid shell
rng = random.Random(7)
C = Vector((0.0, 0.0, 0.30)); RX, RY, RZ = 0.56, 0.50, 0.37
def shell_pt(theta, phi, k=1.02):
    # theta azimuth, phi elevation from top
    return C + Vector((RX * k * math.sin(phi) * math.cos(theta), RY * k * math.sin(phi) * math.sin(theta), RZ * k * math.cos(phi)))

# meridians
for i in range(9):
    th = i * 2 * math.pi / 9 + 0.2
    pts = []
    for j in range(6):
        phi = 0.15 + j * (1.35 / 5)
        p = shell_pt(th + 0.12 * math.sin(j * 1.7 + i), phi)
        pts.append(p)
    tube(f"Xeno_S1_WebMer_{i}", pts, 0.024, M_WEB, 2)
# parallels
for j, phi in enumerate([0.55, 0.95, 1.3]):
    pts = []
    for i in range(19):
        th = i * 2 * math.pi / 18
        pts.append(shell_pt(th, phi + 0.06 * math.sin(3 * th + j)))
    tube(f"Xeno_S1_WebPar_{j}", pts, 0.022, M_WEB, 2)
# diagonals
for i in range(7):
    th = i * 2 * math.pi / 7
    pts = [shell_pt(th + 0.25 * j, 0.3 + 0.25 * j) for j in range(5)]
    tube(f"Xeno_S1_WebDiag_{i}", pts, 0.018, M_WEB, 2)


gaps = [(0.13, 0.08, 0.50), (-0.12, 0.06, 0.52), (0.02, -0.12, 0.52), (-0.02, 0.16, 0.50), (0.20, -0.14, 0.44), (-0.22, -0.06, 0.46), (0.16, 0.16, 0.52), (-0.18, 0.18, 0.46)]
for i,(x,y,z) in enumerate(gaps):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.075, location=(x, y, z))
    o = bpy.context.active_object; o.name = f"Xeno_S1_Flesh_{i}"; o.scale=(1.2,1.0,0.6)
    o.data.materials.append(M_WEB); bpy.ops.object.shade_smooth()

# horns: curved tapered horns around the cluster
def horn(name, base, direction, length, r0, curve):
    bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=r0, radius2=0.004, depth=length, location=(0, 0, 0))
    o = bpy.context.active_object; o.name = name
    # bend
    for v in o.data.vertices:
        t = (v.co.z + length / 2) / length
        v.co.x += curve * t * t * length
    d = Vector(direction).normalized()
    o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
    o.location = Vector(base) + d * length * 0.5
    o.data.materials.append(M_HORN)
    bpy.ops.object.shade_smooth()
    return o

horns = [
    ((-0.30, 0.22, 0.42), (-0.5, 0.3, 1.0), 0.34, 0.055, 0.25),
    ((0.30, 0.24, 0.40), (0.55, 0.35, 0.9), 0.32, 0.05, -0.25),
    ((-0.40, -0.10, 0.36), (-0.9, -0.2, 0.6), 0.30, 0.05, 0.3),
    ((0.40, -0.16, 0.36), (0.9, -0.25, 0.55), 0.30, 0.05, -0.3),
    ((0.02, 0.36, 0.42), (0.0, 0.7, 0.8), 0.26, 0.045, 0.2),
]
for i, (b, d, L, r0, c) in enumerate(horns):
    horn(f"Xeno_S1_Horn_{i}", b, d, L, r0, c)

# roots: thick tendrils from base outward, tapering, branching, reaching ground
roots = [
    [(0.30, -0.25, 0.26), (0.46, -0.34, 0.20), (0.58, -0.40, 0.17), (0.66, -0.46, 0.16)],
    [(-0.30, -0.25, 0.26), (-0.46, -0.34, 0.20), (-0.56, -0.42, 0.17), (-0.60, -0.50, 0.16)],
    [(0.05, -0.36, 0.26), (0.08, -0.46, 0.19), (0.02, -0.54, 0.16)],
    [(-0.42, 0.05, 0.26), (-0.62, 0.10, 0.20), (-0.80, 0.18, 0.17)],
    [(0.42, 0.08, 0.26), (0.62, 0.14, 0.20), (0.82, 0.10, 0.17)],
    [(0.20, 0.34, 0.26), (0.30, 0.48, 0.20), (0.36, 0.58, 0.17)],
    [(-0.22, 0.34, 0.26), (-0.34, 0.48, 0.20), (-0.30, 0.58, 0.17)],
]
for i, pts in enumerate(roots):
    ob = tube(f"Xeno_S1_Root_{i}", pts, 0.026, M_ROOT, 3)
    # taper via point radius
    sp = ob.data.splines[0]
    n = len(sp.bezier_points)
    for k, bp in enumerate(sp.bezier_points):
        bp.radius = 1.0 - 0.85 * k / (n - 1)
    # branch
    mid = Vector(pts[1]); end = mid + Vector((rng.uniform(-0.15, 0.15), rng.uniform(-0.15, 0.15), -0.08))
    tube(f"Xeno_S1_RootBranch_{i}", [mid, (mid + end) / 2, end], 0.012, M_ROOT, 2)

# fine cyan mycelium threads spreading on the ground
for i in range(26):
    a = rng.uniform(0, 2 * math.pi)
    r0 = rng.uniform(0.40, 0.55)
    r1 = rng.uniform(0.65, 0.92)
    p0 = Vector((r0 * math.cos(a), r0 * math.sin(a) * 0.9, 0.20))
    p1 = Vector((r1 * math.cos(a + rng.uniform(-0.2, 0.2)), r1 * math.sin(a + rng.uniform(-0.2, 0.2)) * 0.85, 0.20))
    pm = (p0 + p1) / 2 + Vector((rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05), 0.0))
    # clamp to footprint
    for p in (p0, p1, pm):
        p.x = max(-0.95, min(0.90, p.x)); p.y = max(-0.77, min(0.77, p.y))
    tube(f"Xeno_S1_Thread_{i}", [p0, pm, p1], 0.0045, M_MYC, 1)

# convert curves to mesh
for o in list(bpy.data.objects):
    if o.type == 'CURVE':
        bpy.context.view_layer.objects.active = o
        o.select_set(True)
        bpy.ops.object.convert(target='MESH')
        o.select_set(False)

# grounding: ensure min z == 0 by adding nothing; check
zs = [(o.matrix_world @ v.co).z for o in bpy.data.objects if o.type == 'MESH' for v in o.data.vertices]
print("ZMIN", min(zs), "ZMAX", max(zs))

bpy.ops.mesh.primitive_cube_add(size=0.004, location=(0.0, 0.0, 0.002))
ga = bpy.context.active_object; ga.name = "Xeno_S1_GroundAnchor"; ga.data.materials.append(M_ROOT)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_extras=True, export_apply=True)
print("EXPORTED", OUT, os.path.getsize(OUT))
