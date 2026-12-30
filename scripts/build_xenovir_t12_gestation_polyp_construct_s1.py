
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
remove_by_prefix(["chitin_spine_arch", "spine_intervertebral_flesh", "inner_rib_tendons", "floating_spores",
                  "hanging_pod_", "gestation_sac_", "maw_", "central_carapace_hood", "right_chitin_cradle"])

mat_chitin = make_pbr_mat("Mat_XenoChitinWeb", (0.14, 0.085, 0.14), metallic=0.15, roughness=0.45)
mat_sac    = make_pbr_mat("Mat_XenoEggSac", (0.16, 0.52, 0.62), metallic=0.05, roughness=0.16, emission=(0.10, 0.48, 0.58), emission_strength=0.48, alpha=0.82)
mat_core   = make_pbr_mat("Mat_XenoEggCore", (0.28, 0.72, 0.80), metallic=0.0, roughness=0.22, emission=(0.22, 0.70, 0.78), emission_strength=0.95)

# Compact translucent glowing teal-cyan bio-sac dome
bpy.ops.mesh.primitive_uv_sphere_add(segments=28, ring_count=18, radius=0.38, location=(0.0, 0.0, 0.28))
dome = bpy.context.active_object; dome.name = "Xeno_S1_BioDome"; dome.scale = (1.12, 1.05, 0.85); dome.data.materials.append(mat_sac)

bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.24, location=(0.0, 0.0, 0.26))
core = bpy.context.active_object; core.name = "Xeno_S1_BioCore"; core.data.materials.append(mat_core)

# Dark purple organic chitin veins & curved base spikes
rng = random.Random(11)
for i in range(8):
    ang = i * (2 * math.pi / 8.0)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.39, minor_radius=0.024, major_segments=28, minor_segments=8, location=(0.0, 0.0, 0.25))
    rib = bpy.context.active_object
    rib.rotation_euler = Euler((math.radians(74), rng.uniform(-0.22, 0.22), ang), 'XYZ')
    rib.scale = (1.08, 1.0, 0.80)
    rib.data.materials.append(mat_chitin)

for i in range(10):
    ang = i * (2 * math.pi / 10.0) + 0.15
    rx, ry = 0.36 * math.cos(ang), 0.34 * math.sin(ang)
    bpy.ops.mesh.primitive_cone_add(vertices=8, radius1=0.055, radius2=0.006, depth=0.28, location=(rx, ry, 0.34))
    sp = bpy.context.active_object
    sp.rotation_euler = Euler((math.sin(ang)*0.38, -math.cos(ang)*0.38, ang), 'XYZ')
    sp.data.materials.append(mat_chitin)

finalize_and_export("/workspace/starsim-99/building_states/xenovir/final/xenovir_t12_gestation_polyp_construct_s1.glb")
