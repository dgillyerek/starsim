
import bpy, bmesh, math, random, os
from mathutils import Vector, Matrix, Euler

SRC_GLB = "/workspace/starsim-99/repo/assets/models/axiom_t12_chassis_compiler.glb"
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC_GLB)
bpy.context.view_layer.update()

for obj in list(bpy.data.objects):
    if "HoloRings" in obj.name:
        bpy.data.objects.remove(obj, do_unlink=True)

def make_pbr_mat(name, base_color, metallic=0.7, roughness=0.35, emission=None, emission_strength=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission is not None and emission_strength > 0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat

def clip_mesh_z(obj, z_cut, jitter=0.0, seed=1):
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    mw = obj.matrix_world
    mwi = mw.inverted()
    del_faces = []
    for f in bm.faces:
        c = mw @ f.calc_center_median()
        dz = jitter * (math.sin(c.x * 17.0 + seed) * math.cos(c.y * 19.0 + seed) + 0.5 * math.sin((c.x + c.y) * 31.0))
        if c.z > z_cut + dz:
            del_faces.append(f)
    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context='FACES')
    for v in bm.verts:
        w = mw @ v.co
        dz = jitter * (math.sin(w.x * 17.0 + seed) * math.cos(w.y * 19.0 + seed) + 0.5 * math.sin((w.x + w.y) * 31.0))
        if w.z > z_cut + dz:
            w.z = z_cut + dz
            v.co = mwi @ w
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    me.update()

hull = bpy.data.objects.get("AxiomCompiler_Hull")
cyan = bpy.data.objects.get("AxiomCompiler_Cyan")

# Extract clean severed upper pylon and lay it flat on the floor using PCA/longest-axis horizontal!
severed = hull.copy()
severed.data = hull.data.copy()
severed.name = "Axiom_ToppledPylon"
bpy.context.scene.collection.objects.link(severed)
bm = bmesh.new()
bm.from_mesh(severed.data)
mw = severed.matrix_world
del_f = []
for f in bm.faces:
    c = mw @ f.calc_center_median()
    ang = math.degrees(math.atan2(c.y, c.x))
    da = abs((ang - 0.0 + 180) % 360 - 180)
    rad = math.hypot(c.x, c.y)
    if not (0.48 < c.z < 1.18 and da < 32.0 and rad > 0.38):
        del_f.append(f)
bmesh.ops.delete(bm, geom=del_f, context='FACES')
bm.normal_update()
bm.to_mesh(severed.data)
bm.free()
severed.data.update()

clip_mesh_z(hull, z_cut=0.40, jitter=0.055, seed=7)
clip_mesh_z(cyan, z_cut=0.30, jitter=0.02, seed=7)
bm = bmesh.new()
bm.from_mesh(cyan.data)
mw = cyan.matrix_world
del_c = [f for f in bm.faces if (mw @ f.calc_center_median()).z < 0.24]
if del_c:
    bmesh.ops.delete(bm, geom=del_c, context='FACES')
bm.normal_update()
bm.to_mesh(cyan.data)
bm.free()
cyan.data.update()

# Shatter front-right base quadrant
bm = bmesh.new()
bm.from_mesh(hull.data)
mw = hull.matrix_world
mwi = mw.inverted()
for v in bm.verts:
    w = mw @ v.co
    if w.x > 0.02 and w.y < -0.18 and w.z < 0.24:
        n = math.sin(w.x * 23.0) * math.cos(w.y * 27.0)
        w.z = max(0.015, w.z - 0.075 + n * 0.03)
        v.co = mwi @ w
bm.normal_update()
bm.to_mesh(hull.data)
bm.free()
hull.data.update()

# Darken hull baked material for scorch/ash
for mat in bpy.data.materials:
    if mat.use_nodes and "Cyan" not in mat.name:
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        if bsdf and bsdf.inputs["Base Color"].is_linked:
            link = bsdf.inputs["Base Color"].links[0]
            src_sock = link.from_socket
            nt.links.remove(link)
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = 'RGBA'
            mix.blend_type = 'MULTIPLY'
            mix.inputs["Factor"].default_value = 1.0
            mix.inputs[7].default_value = (0.48, 0.46, 0.45, 1.0)
            nt.links.new(src_sock, mix.inputs[6])
            nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])

# Repose severed pylon FLAT diagonally across the circular center (Z ~ 0.14..0.32)
bpy.context.view_layer.update()
bpy.ops.object.select_all(action='DESELECT')
severed.select_set(True)
bpy.context.view_layer.objects.active = severed
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY', center='BOUNDS')
# Pylon originally ran mostly along +Z (tilted slightly toward -X); rotating 90 deg around Y lays it flat along X!
severed.rotation_euler = Euler((math.radians(8), math.radians(96), math.radians(42)), 'XYZ')
severed.location = (0.14, 0.10, 0.19)

mat_dark = make_pbr_mat("Mat_RuinObsidian", (0.075, 0.08, 0.092), metallic=0.55, roughness=0.76)
mat_slab = make_pbr_mat("Mat_FracturedSlab", (0.10, 0.105, 0.12), metallic=0.42, roughness=0.80)
mat_dirt = make_pbr_mat("Mat_CraterDirt", (0.085, 0.070, 0.058), metallic=0.04, roughness=0.96)
mat_gold = make_pbr_mat("Mat_BrokenGold", (0.56, 0.44, 0.22), metallic=0.82, roughness=0.46)
mat_arc  = make_pbr_mat("Mat_ResidualArc", (0.28, 0.82, 1.0), metallic=0.0, roughness=0.1, emission=(0.30, 0.85, 1.0), emission_strength=4.5)

rng = random.Random(99)
for ang_deg in [0, 62, 180]:
    a = math.radians(ang_deg)
    bx, by = 0.66 * math.cos(a), 0.66 * math.sin(a) - 0.05
    for k in range(5):
        bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.009, depth=rng.uniform(0.08, 0.17),
            location=(bx + rng.uniform(-0.07, 0.07), by + rng.uniform(-0.07, 0.07), 0.42))
        r = bpy.context.active_object
        r.rotation_euler = Euler((rng.uniform(-0.32, 0.32), rng.uniform(-0.32, 0.32), 0), 'XYZ')
        r.data.materials.append(mat_dark)

# Dark ash/soil rubble bed under shattered front-right
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.52, location=(0.28, -0.38, 0.02))
dirt = bpy.context.active_object; dirt.scale = (1.15, 0.92, 0.06); dirt.data.materials.append(mat_dirt)

# 65 dense dark fractured obsidian/metal slabs & jagged debris chunks
for i in range(65):
    ang = rng.uniform(-math.pi * 0.95, math.pi * 0.22)
    rad = rng.uniform(0.12, 0.96)
    px = rad * math.cos(ang) + 0.10
    py = rad * math.sin(ang) - 0.12
    sx, sy, sz = rng.uniform(0.05, 0.18), rng.uniform(0.04, 0.15), rng.uniform(0.025, 0.065)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(px, py, sz * 0.55 + 0.015))
    s = bpy.context.active_object
    s.scale = (sx, sy, sz)
    s.rotation_euler = Euler((rng.uniform(-0.32, 0.32), rng.uniform(-0.32, 0.32), rng.uniform(0, 3.14)), 'XYZ')
    s.data.materials.append(mat_slab if i % 3 != 0 else mat_dark)

for i, (px, py, rz) in enumerate([(0.56, -0.28, 0.5), (-0.42, -0.78, -0.8), (0.04, -0.16, 1.2)]):
    bpy.ops.mesh.primitive_torus_add(major_radius=0.17, minor_radius=0.013, major_segments=14, minor_segments=6, location=(px, py, 0.05))
    g = bpy.context.active_object; g.scale = (1.0, 0.45, 0.7); g.rotation_euler = Euler((0.1, -0.15, rz), 'XYZ'); g.data.materials.append(mat_gold)

for i, pos in enumerate([(-0.22, 0.24, 0.17), (0.28, -0.32, 0.12), (0.48, -0.20, 0.10)]):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.020, location=pos)
    a = bpy.context.active_object; a.scale = (1.5, 0.7, 0.5); a.data.materials.append(mat_arc)

# Apply all mesh transforms and ground strictly to Z_min == 0.000
bpy.ops.object.select_all(action='DESELECT')
for obj in bpy.data.objects:
    if obj.type == 'MESH':
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
zmin = min((obj.matrix_world @ v.co).z for obj in bpy.data.objects if obj.type == 'MESH' for v in obj.data.vertices)
for obj in bpy.data.objects:
    if obj.type == 'MESH':
        for v in obj.data.vertices:
            v.co.z -= zmin
        obj.data.update()

out_path = "/workspace/starsim-99/building_states/axiom/final/axiom_t12_chassis_compiler_ruin.glb"
tmp = out_path + ".tmp.glb"
bpy.ops.export_scene.gltf(filepath=tmp, export_format='GLB', export_extras=True, export_apply=True, export_texcoords=True, export_normals=True, export_materials='EXPORT', export_image_format='AUTO')
os.replace(tmp, out_path)
print("EXPORTED:", out_path, os.path.getsize(out_path))
