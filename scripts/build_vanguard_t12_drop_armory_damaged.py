
import bpy, bmesh, math, random, os
from mathutils import Vector, Matrix, Euler

SRC_GLB = "/workspace/starsim-99/repo/assets/models/vanguard_t12_drop_armory.glb"

def reset_and_import():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)
    bpy.context.view_layer.update()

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

def darken_baked_materials(factor=0.72, roughness_add=0.14):
    for mat in bpy.data.materials:
        if not mat.use_nodes or "Glow" in mat.name or "Light" in mat.name:
            continue
        nt = mat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        if not bsdf: continue
        bc = bsdf.inputs["Base Color"]
        if bc.is_linked:
            link = bc.links[0]
            src_sock = link.from_socket
            nt.links.remove(link)
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = 'RGBA'
            mix.blend_type = 'MULTIPLY'
            mix.inputs["Factor"].default_value = 1.0
            mix.inputs[7].default_value = (factor, factor * 0.96, factor * 0.92, 1.0)
            nt.links.new(src_sock, mix.inputs[6])
            nt.links.new(mix.outputs[2], bc)
        if not bsdf.inputs["Roughness"].is_linked:
            bsdf.inputs["Roughness"].default_value = min(0.95, bsdf.inputs["Roughness"].default_value + roughness_add)

def add_beam(name, p1, p2, thick, mat):
    v1, v2 = Vector(p1), Vector(p2)
    mid = (v1 + v2) * 0.5
    diff = v2 - v1
    L = diff.length
    if L < 1e-4: return None
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=mid)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = (thick, thick, L)
    obj.rotation_mode = 'QUATERNION'
    obj.rotation_quaternion = diff.normalized().to_track_quat('Z', 'Y')
    obj.data.materials.append(mat)
    return obj

def add_box(name, loc, scale, mat, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    obj.rotation_euler = Euler(rot, 'XYZ')
    obj.data.materials.append(mat)
    return obj

def add_holo_empty(name, bmin, bmax, stage):
    emp = bpy.data.objects.new(name, None)
    emp.empty_display_type = 'CUBE'
    emp.location = ((bmin[0]+bmax[0])*0.5, (bmin[1]+bmax[1])*0.5, (bmin[2]+bmax[2])*0.5)
    emp.scale = ((bmax[0]-bmin[0])*0.5, (bmax[1]-bmin[1])*0.5, (bmax[2]-bmin[2])*0.5)
    emp["hologramVolume"] = True
    emp["stage"] = stage
    emp["boundsMin"] = list(bmin)
    emp["boundsMax"] = list(bmax)
    bpy.context.scene.collection.objects.link(emp)

def trim_underground_and_ramp(max_x=0.76):
    # Strictly remove any face with ANY vertex beyond max_x or below Z=-0.01 (eliminates stairwell rails!)
    for obj in bpy.data.objects:
        if obj.type != 'MESH': continue
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        mw = obj.matrix_world
        mwi = mw.inverted()
        del_f = []
        for f in bm.faces:
            if any((mw @ v.co).x > max_x or (mw @ v.co).z < -0.01 for v in f.verts):
                del_f.append(f)
        if del_f:
            bmesh.ops.delete(bm, geom=del_f, context='FACES')
        for v in bm.verts:
            w = mw @ v.co
            if w.z < 0.0:
                w.z = 0.0
                v.co = mwi @ w
        bm.normal_update()
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()

def add_entry_ramp(mat_ramp, mat_stripe):
    add_box("Vanguard_EntryRamp", (0.85, 0.02, 0.028), (0.30, 0.42, 0.032), mat_ramp, rot=(0, math.radians(10), 0))
    add_box("Vanguard_RampStripe", (0.71, 0.02, 0.052), (0.035, 0.40, 0.010), mat_stripe)

def finalize_and_export(out_path):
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
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp = out_path + ".tmp.glb"
    bpy.ops.export_scene.gltf(filepath=tmp, export_format='GLB', export_extras=True, export_apply=True, export_texcoords=True, export_normals=True, export_materials='EXPORT', export_image_format='AUTO')
    os.replace(tmp, out_path)
    print("EXPORTED:", out_path, os.path.getsize(out_path))

reset_and_import()
trim_underground_and_ramp(max_x=0.75)
darken_baked_materials(factor=0.78, roughness_add=0.10)

hull = bpy.data.objects.get("VanguardArmory_Hull")
if hull:
    bm = bmesh.new()
    bm.from_mesh(hull.data)
    mw = hull.matrix_world
    mwi = mw.inverted()
    craters = [
        (Vector((0.20, 0.08, 0.66)), 0.14, Vector((0, 0, -0.10))),
        (Vector((0.52, 0.32, 0.56)), 0.14, Vector((-0.04, -0.04, -0.10))),
        (Vector((-0.10, -0.45, 0.42)), 0.12, Vector((0, 0.08, -0.03))),
        (Vector((0.36, -0.35, 0.32)), 0.11, Vector((-0.05, 0.07, -0.02))),
    ]
    for v in bm.verts:
        w = mw @ v.co
        for center, rad, push in craters:
            d = (w - center).length
            if d < rad:
                t = (1.0 - d / rad)
                w += push * (t * t * (1.0 + 0.3 * math.sin(w.x * 41.0 + w.y * 37.0)))
                v.co = mwi @ w
    bm.normal_update()
    bm.to_mesh(hull.data)
    bm.free()
    hull.data.update()

mat_pad    = make_pbr_mat("Mat_RampPad", (0.24, 0.25, 0.26), metallic=0.38, roughness=0.72)
mat_stripe = make_pbr_mat("Mat_HazardYellow", (0.70, 0.48, 0.10), metallic=0.25, roughness=0.55)
mat_fire   = make_pbr_mat("Mat_FireGlow", (1.0, 0.42, 0.06), metallic=0.0, roughness=0.15, emission=(1.0, 0.44, 0.06), emission_strength=7.0)
add_entry_ramp(mat_pad, mat_stripe)

# Recessed interior fire glows (inside open doorway, inside rear drop-pod bay, and top-right roof breach — NO protruding grey spheres!)
for idx, (pos, sc) in enumerate([
    ((0.52, 0.02, 0.14), (0.14, 0.18, 0.12)),
    ((-0.60, 0.0, 0.42), (0.12, 0.14, 0.12)),
    ((0.48, 0.34, 0.52), (0.09, 0.09, 0.07)),
]):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=1.0, location=pos)
    f = bpy.context.active_object; f.name = f"Fire_{idx}"; f.scale = sc; f.data.materials.append(mat_fire)

finalize_and_export("/workspace/starsim-99/building_states/vanguard/final/vanguard_t12_drop_armory_damaged.glb")
