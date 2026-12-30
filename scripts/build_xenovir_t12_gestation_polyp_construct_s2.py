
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
remove_by_prefix(["hanging_pod_", "floating_spores", "gestation_sac_back_", "gestation_sac_right_"])

for name in ["chitin_spine_arch", "spine_intervertebral_flesh", "inner_rib_tendons"]:
    obj = bpy.data.objects.get(name)
    if obj:
        obj.scale = (0.88, 0.88, 0.68)
        obj.location.z -= 0.02

# Rich translucent teal-cyan mid-growth bio-sac dome (no white blowout!)
mat_sac = make_pbr_mat("Mat_XenoS2Sac", (0.16, 0.54, 0.64), metallic=0.05, roughness=0.16, emission=(0.10, 0.46, 0.56), emission_strength=0.45, alpha=0.82)
bpy.ops.mesh.primitive_uv_sphere_add(segments=28, ring_count=18, radius=0.40, location=(-0.12, 0.0, 0.38))
dome = bpy.context.active_object; dome.name = "Xeno_S2_BioDome"; dome.scale = (1.08, 1.0, 0.88); dome.data.materials.append(mat_sac)

mat_maw = make_pbr_mat("Mat_XenoMawGlow", (0.20, 0.72, 0.80), metallic=0.0, roughness=0.2, emission=(0.18, 0.70, 0.78), emission_strength=1.4)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.10, location=(0.24, 0.0, 0.25))
bpy.context.active_object.data.materials.append(mat_maw)

finalize_and_export("/workspace/starsim-99/building_states/xenovir/final/xenovir_t12_gestation_polyp_construct_s2.glb", decimate_ratio=0.75)
