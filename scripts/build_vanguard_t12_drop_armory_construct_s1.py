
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

bpy.ops.wm.read_factory_settings(use_empty=True)
mat_pad    = make_pbr_mat("Mat_FoundationPad", (0.17, 0.175, 0.185), metallic=0.40, roughness=0.72)
mat_deck   = make_pbr_mat("Mat_DeckPlate", (0.13, 0.135, 0.145), metallic=0.58, roughness=0.62)
mat_rib    = make_pbr_mat("Mat_DeckRib", (0.22, 0.225, 0.235), metallic=0.65, roughness=0.50)
mat_steel  = make_pbr_mat("Mat_StructSteel", (0.14, 0.148, 0.16), metallic=0.80, roughness=0.46)
mat_stripe = make_pbr_mat("Mat_HazardYellow", (0.76, 0.54, 0.12), metallic=0.25, roughness=0.50)
mat_beacon = make_pbr_mat("Mat_BeaconAmber", (1.0, 0.55, 0.12), metallic=0.0, roughness=0.15, emission=(1.0, 0.52, 0.10), emission_strength=6.0)

add_box("Vanguard_S1_BasePad", (-0.06, 0.02, 0.032), (1.46, 1.24, 0.064), mat_pad)
add_box("Vanguard_S1_Deck",    (0.02, 0.02, 0.068), (1.24, 1.06, 0.022), mat_deck)
add_box("Vanguard_S1_RearPad", (-0.70, 0.02, 0.042), (0.38, 0.80, 0.084), mat_pad)
# Deck floor structural panel grid ribs
for x in [-0.36, -0.02, 0.32]:
    add_box(f"DeckRibX_{x:.2f}", (x, 0.02, 0.080), (0.03, 1.02, 0.012), mat_rib)
for y in [-0.26, 0.30]:
    add_box(f"DeckRibY_{y:.2f}", (0.02, y, 0.080), (1.20, 0.03, 0.012), mat_rib)
add_entry_ramp(mat_pad, mat_stripe)

corners = [(-0.52, -0.48), (0.60, -0.48), (0.60, 0.52), (-0.52, 0.52)]
H = 0.40
for i, (cx, cy) in enumerate(corners):
    add_beam(f"Post_{i}", (cx, cy, 0.06), (cx, cy, H), 0.052, mat_steel)
for (p1, p2) in [
    ((-0.52, -0.48, H), (0.60, -0.48, H)),
    ((-0.52,  0.52, H), (0.60,  0.52, H)),
    ((-0.52, -0.48, H), (-0.52, 0.52, H)),
    ((0.60, -0.48, H),  (0.60, -0.20, H)),
    ((0.60,  0.24, H),  (0.60,  0.52, H)),
    ((0.60, -0.20, 0.06), (0.60, -0.20, H)),
    ((0.60,  0.24, 0.06), (0.60,  0.24, H)),
]:
    add_beam("Rail", p1, p2, 0.040, mat_steel)
for y_side in [-0.48, 0.52]:
    for x0, x1 in [(-0.52, 0.04), (0.04, 0.60)]:
        add_beam("MidPost", (x0, y_side, 0.06), (x0, y_side, H), 0.034, mat_steel)
        add_beam("DiagA", (x0, y_side, 0.08), (x1, y_side, H - 0.02), 0.022, mat_steel)
        add_beam("DiagB", (x1, y_side, 0.08), (x0, y_side, H - 0.02), 0.022, mat_steel)

add_beam("GantryL", (-0.74, -0.26, 0.08), (-0.74, -0.26, 0.74), 0.072, mat_steel)
add_beam("GantryR", (-0.74,  0.30, 0.08), (-0.74,  0.30, 0.74), 0.072, mat_steel)
add_beam("GantryTop", (-0.74, -0.28, 0.72), (-0.74, 0.32, 0.72), 0.068, mat_steel)
add_beam("GantryMid", (-0.74, -0.26, 0.42), (-0.74, 0.30, 0.42), 0.048, mat_steel)
add_beam("GantryX1", (-0.74, -0.24, 0.12), (-0.74, 0.28, 0.70), 0.030, mat_steel)
add_beam("GantryX2", (-0.74,  0.28, 0.12), (-0.74, -0.24, 0.70), 0.030, mat_steel)
add_beam("BraceL", (-0.82, -0.40, 0.08), (-0.74, -0.26, 0.54), 0.052, mat_steel)
add_beam("BraceR", (-0.82,  0.44, 0.08), (-0.74,  0.30, 0.54), 0.052, mat_steel)

for idx, (bx, by, bz) in enumerate([(-0.56, -0.52, 0.10), (0.64, -0.52, 0.10), (0.64, 0.56, 0.10), (-0.52, 0.52, 0.43)]):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=8, radius=0.024, location=(bx, by, bz))
    b = bpy.context.active_object; b.data.materials.append(mat_beacon)

add_holo_empty("HologramVolume", [-0.88, -0.62, 0.40], [0.74, 0.64, 0.95], stage=1)
finalize_and_export("/workspace/starsim-99/building_states/vanguard/final/vanguard_t12_drop_armory_construct_s1.glb")
