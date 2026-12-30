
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

for obj in bpy.data.objects:
    if obj.type != 'MESH': continue
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    mw = obj.matrix_world
    mwi = mw.inverted()
    del_f = [f for f in bm.faces if any((mw @ v.co).z > 0.48 for v in f.verts)]
    if del_f:
        bmesh.ops.delete(bm, geom=del_f, context='FACES')
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()

mat_steel  = make_pbr_mat("Mat_RoofTruss", (0.18, 0.19, 0.21), metallic=0.80, roughness=0.45)
mat_yellow = make_pbr_mat("Mat_CraneYellow", (0.80, 0.56, 0.11), metallic=0.35, roughness=0.42)
mat_dark   = make_pbr_mat("Mat_JointDark", (0.11, 0.12, 0.14), metallic=0.75, roughness=0.50)
mat_pad    = make_pbr_mat("Mat_RampPad", (0.24, 0.25, 0.27), metallic=0.38, roughness=0.68)
mat_spark  = make_pbr_mat("Mat_WeldSpark", (1.0, 0.68, 0.22), metallic=0.0, roughness=0.1, emission=(1.0, 0.65, 0.18), emission_strength=8.0)

add_entry_ramp(mat_pad, mat_yellow)

for x in [-0.46, -0.18, 0.10, 0.38, 0.62]:
    add_beam(f"TrussArch_{x:.2f}", (x, -0.48, 0.44), (x, 0.50, 0.44), 0.030, mat_steel)
    add_beam(f"TrussTop_{x:.2f}",  (x, -0.34, 0.56), (x, 0.36, 0.56), 0.026, mat_steel)
    add_beam(f"TrussL_{x:.2f}",    (x, -0.48, 0.44), (x, -0.34, 0.56), 0.024, mat_steel)
    add_beam(f"TrussR_{x:.2f}",    (x,  0.50, 0.44), (x,  0.36, 0.56), 0.024, mat_steel)
for y in [-0.34, 0.0, 0.36]:
    add_beam(f"TrussLong_{y:.2f}", (-0.46, y, 0.56), (0.62, y, 0.56), 0.024, mat_steel)

def add_weld_arm(idx, base_pos, aim_pos):
    bx, by, bz = base_pos
    ax, ay, az = aim_pos
    add_box(f"WeldBase_{idx}", (bx, by, 0.05), (0.13, 0.13, 0.09), mat_yellow)
    j1 = Vector((bx, by, 0.11))
    j2 = Vector((bx + (ax - bx)*0.25, by + (ay - by)*0.25, 0.33))
    j3 = Vector((ax, ay, az))
    add_beam(f"WeldSeg1_{idx}", j1, j2, 0.044, mat_yellow)
    add_beam(f"WeldSeg2_{idx}", j2, j3, 0.036, mat_yellow)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=8, radius=0.038, location=j2)
    bpy.context.active_object.data.materials.append(mat_dark)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.026, location=j3)
    bpy.context.active_object.data.materials.append(mat_spark)

add_weld_arm(1, (-0.18, -0.74, 0.0), (-0.10, -0.50, 0.35))
add_weld_arm(2, ( 0.40, -0.72, 0.0), ( 0.36, -0.46, 0.31))
add_weld_arm(3, ( 0.70,  0.52, 0.0), ( 0.52,  0.38, 0.36))

cx, cy = 0.28, 0.76
add_box("CraneBase", (cx, cy, 0.07), (0.18, 0.18, 0.14), mat_yellow)
for dx in [-0.04, 0.04]:
    for dy in [-0.04, 0.04]:
        add_beam("CraneMast", (cx+dx, cy+dy, 0.13), (cx+dx, cy+dy, 0.80), 0.015, mat_yellow)
for z in [0.24, 0.38, 0.52, 0.66]:
    add_beam("CraneCross", (cx-0.04, cy-0.04, z), (cx+0.04, cy+0.04, z+0.12), 0.011, mat_yellow)
add_beam("CraneJib1", (cx, cy, 0.78), (cx - 0.44, cy - 0.38, 0.78), 0.028, mat_yellow)
add_beam("CraneJib2", (cx, cy, 0.84), (cx - 0.44, cy - 0.38, 0.78), 0.014, mat_yellow)
add_beam("CraneCable", (cx - 0.32, cy - 0.26, 0.77), (cx - 0.32, cy - 0.26, 0.55), 0.008, mat_dark)

add_holo_empty("HologramVolume", [-0.90, -0.60, 0.46], [0.74, 0.66, 0.95], stage=2)
finalize_and_export("/workspace/starsim-99/building_states/vanguard/final/vanguard_t12_drop_armory_construct_s2.glb")
