
import bpy, bmesh, math, random, os
from mathutils import Vector, Euler

SRC_GLB = "/workspace/starsim-99/repo/assets/models/xenovir_t12_gestation_polyp.glb"

def reset_and_import():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)
    bpy.context.view_layer.update()

def make_pbr_mat(name, base_color, metallic=0.1, roughness=0.5, emission=None, emission_strength=0.0, alpha=1.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = 'BLEND'
    if emission is not None and emission_strength > 0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat

def remove_by_prefix(prefixes):
    for obj in list(bpy.data.objects):
        if any(obj.name.startswith(p) for p in prefixes):
            bpy.data.objects.remove(obj, do_unlink=True)

def finalize_and_export(out_path, decimate_ratio=None):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in bpy.data.objects:
        if obj.type == 'MESH':
            if decimate_ratio and len(obj.data.polygons) > 4000:
                mod = obj.modifiers.new("Dec", 'DECIMATE')
                mod.ratio = decimate_ratio
                bpy.context.view_layer.objects.active = obj
                bpy.ops.object.modifier_apply(modifier=mod.name)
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
# Damaged standing Gestation Polyp: outer bio-sacs visibly burst/ruptured open with jagged torn rims!
remove_by_prefix(["floating_spores", "gestation_sac_left_embryo", "gestation_sac_right_embryo", "gestation_sac_left_yolk", "gestation_sac_right_yolk"])

# Slice open the top of left & right bio-sac membranes with a jagged burst wave!
for name in ["gestation_sac_left_membrane", "gestation_sac_right_membrane"]:
    obj = bpy.data.objects.get(name)
    if obj and obj.type == 'MESH':
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        mw = obj.matrix_world
        zs = [(mw @ v.co).z for v in bm.verts]
        z_mid = (min(zs) + max(zs)) * 0.52
        cx = sum((mw @ v.co).x for v in bm.verts) / len(bm.verts)
        cy = sum((mw @ v.co).y for v in bm.verts) / len(bm.verts)
        del_f = []
        for f in bm.faces:
            c = mw @ f.calc_center_median()
            ang = math.atan2(c.y - cy, c.x - cx)
            rim = z_mid + 0.045 * math.sin(ang * 7.0) + 0.02 * math.cos(ang * 11.0)
            if c.z > rim:
                del_f.append(f)
        if del_f:
            bmesh.ops.delete(bm, geom=del_f, context='FACES')
        bm.normal_update()
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()

# Add glowing interior maw core & pale ichor leaks under the burst sacs
mat_ichor = make_pbr_mat("Mat_LeakedIchor", (0.45, 0.88, 0.92), metallic=0.0, roughness=0.15, emission=(0.35, 0.85, 0.90), emission_strength=2.5, alpha=0.78)
for pos in [(-0.22, 0.0, 0.52), (0.54, 0.0, 0.52)]:
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.08, location=pos)
    s = bpy.context.active_object; s.scale = (1.1, 1.1, 0.5); s.data.materials.append(mat_ichor)

finalize_and_export("/workspace/starsim-99/building_states/xenovir/final/xenovir_t12_gestation_polyp_damaged.glb", decimate_ratio=0.72)
