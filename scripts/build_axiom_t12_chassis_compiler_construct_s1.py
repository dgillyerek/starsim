
import bpy, bmesh, math, random, os
from mathutils import Vector, Matrix, Euler

SRC_GLB = "/workspace/starsim-99/repo/assets/models/axiom_t12_chassis_compiler.glb"

def reset_and_import():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)
    bpy.context.view_layer.update()

def make_pbr_mat(name, base_color, metallic=0.7, roughness=0.35, emission=None, emission_strength=0.0, alpha=1.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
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

def darken_baked_materials(factor=0.62, roughness_add=0.18):
    for mat in bpy.data.materials:
        if not mat.use_nodes or "Cyan" in mat.name or "Holo" in mat.name:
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
            mix.inputs[7].default_value = (factor, factor * 0.98, factor * 0.96, 1.0)
            nt.links.new(src_sock, mix.inputs[6])
            nt.links.new(mix.outputs[2], bc)
        if not bsdf.inputs["Roughness"].is_linked:
            bsdf.inputs["Roughness"].default_value = min(0.95, bsdf.inputs["Roughness"].default_value + roughness_add)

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
    return emp

def ground_all():
    bpy.context.view_layer.update()
    zmin = 1e9
    for obj in bpy.data.objects:
        if obj.type == 'MESH':
            for v in obj.data.vertices:
                wz = (obj.matrix_world @ v.co).z
                if wz < zmin:
                    zmin = wz
    if zmin < 1e8 and abs(zmin) > 1e-4:
        for obj in bpy.data.objects:
            if obj.parent is None:
                obj.location.z -= zmin
    bpy.context.view_layer.update()

def clip_mesh_z(obj, z_cut, jitter=0.0, seed=1):
    # Clean clip without giant holes_fill bridging across the whole platform!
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

def export_glb(out_path):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp = out_path + ".tmp.glb"
    bpy.ops.export_scene.gltf(
        filepath=tmp,
        export_format='GLB',
        export_extras=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
        export_image_format='AUTO',
    )
    os.replace(tmp, out_path)
    print("EXPORTED:", out_path, os.path.getsize(out_path))

reset_and_import()
for obj in list(bpy.data.objects):
    if "HoloRings" in obj.name:
        bpy.data.objects.remove(obj, do_unlink=True)
for obj in bpy.data.objects:
    if obj.type == 'MESH':
        clip_mesh_z(obj, z_cut=0.22, jitter=0.0, seed=1)
add_holo_empty("HologramVolume", [-0.88, -0.82, 0.22], [0.88, 0.82, 1.40], stage=1)
ground_all()
export_glb("/workspace/starsim-99/building_states/axiom/final/axiom_t12_chassis_compiler_construct_s1.glb")
