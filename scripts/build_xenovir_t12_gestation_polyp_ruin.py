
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
remove_by_prefix(["floating_spores", "hanging_pod_", "maw_saliva_strands",
                  "gestation_sac_back_embryo", "gestation_sac_back_yolk",
                  "gestation_sac_left_embryo", "gestation_sac_left_yolk",
                  "gestation_sac_right_embryo", "gestation_sac_right_yolk"])

for name in ["chitin_spine_arch", "spine_intervertebral_flesh", "inner_rib_tendons"]:
    obj = bpy.data.objects.get(name)
    if obj and obj.type == 'MESH':
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        mw = obj.matrix_world
        mwi = mw.inverted()
        del_f = [f for f in bm.faces if 0.16 < (mw @ f.calc_center_median()).x < 0.34 and (mw @ f.calc_center_median()).z > 0.68]
        if del_f:
            bmesh.ops.delete(bm, geom=del_f, context='FACES')
        for v in bm.verts:
            w = mw @ v.co
            if w.x >= 0.34 and w.z > 0.55:
                w.z = w.z * 0.52 + 0.08
                w.x += 0.12
            else:
                w.z = w.z * 0.58
            v.co = mwi @ w
        bm.normal_update()
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()

mat_husk = make_pbr_mat("Mat_DryHusk", (0.28, 0.25, 0.20), metallic=0.04, roughness=0.92)
for name in ["gestation_sac_back_membrane", "gestation_sac_left_membrane", "gestation_sac_right_membrane"]:
    obj = bpy.data.objects.get(name)
    if obj and obj.type == 'MESH':
        obj.data.materials.clear()
        obj.data.materials.append(mat_husk)
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        mw = obj.matrix_world
        mwi = mw.inverted()
        zs = [(mw @ v.co).z for v in bm.verts]
        zmin_s, zmax_s = min(zs), max(zs)
        del_f = [f for f in bm.faces if (mw @ f.calc_center_median()).z > zmin_s + (zmax_s - zmin_s) * 0.55]
        if del_f:
            bmesh.ops.delete(bm, geom=del_f, context='FACES')
        for v in bm.verts:
            w = mw @ v.co
            w.z = zmin_s + (w.z - zmin_s) * 0.55 + 0.02 * math.sin(w.x * 35.0 + w.y * 35.0)
            v.co = mwi @ w
        bm.normal_update()
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()

for mat in bpy.data.materials:
    if not mat.use_nodes or mat.name == "Mat_DryHusk":
        continue
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if not bsdf: continue
    bsdf.inputs["Emission Strength"].default_value = 0.0
    bc = bsdf.inputs["Base Color"]
    if bc.is_linked:
        link = bc.links[0]; src = link.from_socket; nt.links.remove(link)
        mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'
        mix.inputs["Factor"].default_value = 1.0; mix.inputs[7].default_value = (0.46, 0.40, 0.38, 1.0)
        nt.links.new(src, mix.inputs[6]); nt.links.new(mix.outputs[2], bc)
    else:
        c = bc.default_value
        bc.default_value = (c[0]*0.32, c[1]*0.28, c[2]*0.28, 1.0)
    if not bsdf.inputs["Roughness"].is_linked:
        bsdf.inputs["Roughness"].default_value = 0.88

# Tight scattered dark chitin shards & rocks around base (NO giant flat disc!)
mat_shard = make_pbr_mat("Mat_ChitinShard", (0.14, 0.10, 0.13), metallic=0.12, roughness=0.80)
rng = random.Random(77)
for i in range(28):
    ang = rng.uniform(-math.pi, math.pi); rad = rng.uniform(0.55, 0.92)
    bpy.ops.mesh.primitive_cone_add(vertices=5, radius1=rng.uniform(0.04, 0.09), radius2=0.01, depth=rng.uniform(0.04, 0.11),
        location=(rad*math.cos(ang), rad*math.sin(ang), 0.03))
    sh = bpy.context.active_object; sh.rotation_euler = Euler((rng.uniform(0.8, 1.6), rng.uniform(-0.5, 0.5), ang), 'XYZ')
    sh.data.materials.append(mat_shard)

finalize_and_export("/workspace/starsim-99/building_states/xenovir/final/xenovir_t12_gestation_polyp_ruin.glb", decimate_ratio=0.70)
