
import bpy, bmesh, math, random, os
from mathutils import Vector, Euler

SRC_GLB = "/workspace/starsim-99/repo/assets/models/vanguard_t12_drop_armory.glb"
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC_GLB)
bpy.context.view_layer.update()

for obj in list(bpy.data.objects):
    if "AmberGlow" in obj.name or "CyanGlow" in obj.name:
        bpy.data.objects.remove(obj, do_unlink=True)

def make_pbr_mat(name, base_color, metallic=0.7, roughness=0.4, emission=None, emission_strength=0.0):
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

def add_beam(name, p1, p2, thick, mat):
    v1, v2 = Vector(p1), Vector(p2)
    diff = v2 - v1
    if diff.length < 1e-4: return
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(v1+v2)*0.5)
    o = bpy.context.active_object; o.name = name; o.scale = (thick, thick, diff.length)
    o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = diff.normalized().to_track_quat('Z', 'Y')
    o.data.materials.append(mat)

def add_box(name, loc, scale, mat, rot=(0,0,0)):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    o = bpy.context.active_object; o.name = name; o.scale = scale; o.rotation_euler = Euler(rot, 'XYZ')
    o.data.materials.append(mat)

hull = bpy.data.objects.get("VanguardArmory_Hull")
if hull:
    bm = bmesh.new()
    bm.from_mesh(hull.data)
    mw = hull.matrix_world
    mwi = mw.inverted()
    del_f = []
    for f in bm.faces:
        ws = [mw @ v.co for v in f.verts]
        if any(w.x > 0.75 or w.z < -0.01 for w in ws):
            del_f.append(f); continue
        cx = sum(w.x for w in ws) / len(ws)
        cy = sum(w.y for w in ws) / len(ws)
        cz = sum(w.z for w in ws) / len(ws)
        maxz = max(w.z for w in ws)
        jag = 0.05 * math.sin(cx * 17.0 + cy * 21.0)
        # Keep rear drop-pod bay (cx <= -0.30) up to Z ~ 0.82 (clamping vertices above 0.78 instead of deleting whole wall!)
        if cx > -0.30 and cy > -0.36 and maxz > 0.28 + jag:
            del_f.append(f)
        elif cx > -0.30 and maxz > 0.44 + jag:
            del_f.append(f)
    if del_f:
        bmesh.ops.delete(bm, geom=del_f, context='FACES')
    # Clamp rear drop-pod tower top jaggedly at Z ~ 0.76 (no spikes, keeps tower intact!)
    for v in bm.verts:
        w = mw @ v.co
        if w.z < 0.0: w.z = 0.0
        if w.x <= -0.30:
            cap = 0.76 + 0.06 * math.sin(w.y * 19.0 + w.x * 13.0)
            if w.z > cap: w.z = cap
        v.co = mwi @ w
    bm.normal_update()
    bm.to_mesh(hull.data)
    bm.free()
    hull.data.update()

for mat in bpy.data.materials:
    if mat.use_nodes:
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        if bsdf and bsdf.inputs["Base Color"].is_linked:
            link = bsdf.inputs["Base Color"].links[0]; src = link.from_socket; nt.links.remove(link)
            mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'
            mix.inputs["Factor"].default_value = 1.0; mix.inputs[7].default_value = (0.55, 0.52, 0.50, 1.0)
            nt.links.new(src, mix.inputs[6]); nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])

mat_girder = make_pbr_mat("Mat_TwistedSteel", (0.12, 0.125, 0.14), metallic=0.78, roughness=0.64)
mat_slab   = make_pbr_mat("Mat_BrokenConcrete", (0.16, 0.165, 0.175), metallic=0.25, roughness=0.86)
mat_armor  = make_pbr_mat("Mat_ShatteredBlue", (0.18, 0.26, 0.38), metallic=0.45, roughness=0.70)
mat_ash    = make_pbr_mat("Mat_RubbleAsh", (0.08, 0.076, 0.072), metallic=0.08, roughness=0.96)
mat_ember  = make_pbr_mat("Mat_RuinEmber", (1.0, 0.38, 0.05), metallic=0.0, roughness=0.15, emission=(1.0, 0.40, 0.05), emission_strength=6.5)

rng = random.Random(108)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.48, location=(0.14, 0.06, 0.10))
pit = bpy.context.active_object; pit.scale = (1.15, 0.92, 0.38); pit.data.materials.append(mat_ash)

for i in range(24):
    p1 = (rng.uniform(-0.28, 0.56), rng.uniform(-0.34, 0.46), rng.uniform(0.14, 0.42))
    p2 = (p1[0] + rng.uniform(-0.42, 0.42), p1[1] + rng.uniform(-0.42, 0.42), rng.uniform(0.10, 0.44))
    add_beam(f"RuinGirder_{i}", p1, p2, rng.uniform(0.020, 0.038), mat_girder)

for idx, (pos, sc) in enumerate([
    ((0.18, 0.08, 0.19), (0.15, 0.13, 0.09)),
    ((0.34, 0.12, 0.15), (0.11, 0.10, 0.07)),
    ((-0.02, 0.04, 0.22), (0.11, 0.11, 0.07)),
]):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=1.0, location=pos)
    e = bpy.context.active_object; e.scale = sc; e.data.materials.append(mat_ember)

for i in range(52):
    if i < 28:
        px, py, pz = rng.uniform(-0.24, 0.62), rng.uniform(-0.34, 0.44), rng.uniform(0.11, 0.32)
    else:
        ang = rng.uniform(-math.pi, math.pi); rad = rng.uniform(0.62, 0.88)
        px, py, pz = rad * math.cos(ang) + 0.02, rad * math.sin(ang), 0.028
    add_box(f"RuinDebris_{i}", (px, py, pz), (rng.uniform(0.05, 0.17), rng.uniform(0.04, 0.14), rng.uniform(0.02, 0.055)),
            mat_armor if i % 5 == 0 else mat_slab, rot=(rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4), rng.uniform(0, 3.14)))

bpy.ops.object.select_all(action='DESELECT')
for obj in bpy.data.objects:
    if obj.type == 'MESH': obj.select_set(True); bpy.context.view_layer.objects.active = obj
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
zmin = min((obj.matrix_world @ v.co).z for obj in bpy.data.objects if obj.type == 'MESH' for v in obj.data.vertices)
for obj in bpy.data.objects:
    if obj.type == 'MESH':
        for v in obj.data.vertices: v.co.z -= zmin
        obj.data.update()

out_path = "/workspace/starsim-99/building_states/vanguard/final/vanguard_t12_drop_armory_ruin.glb"
tmp = out_path + ".tmp.glb"
bpy.ops.export_scene.gltf(filepath=tmp, export_format='GLB', export_extras=True, export_apply=True, export_texcoords=True, export_normals=True, export_materials='EXPORT', export_image_format='AUTO')
os.replace(tmp, out_path)
print("EXPORTED:", out_path, os.path.getsize(out_path))
