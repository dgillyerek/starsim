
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
hull = bpy.data.objects.get("AxiomCompiler_Hull")
cyan = bpy.data.objects.get("AxiomCompiler_Cyan")

# Fracture the front-right (+X) pylon higher up (Z=0.98) and bend only ~20 deg inward (matching concept plate!)
def fracture_pylon(obj):
    if obj is None: return
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    mw = obj.matrix_world
    mwi = mw.inverted()
    pivot = Vector((0.46, -0.02, 0.98))
    rot_mat = Matrix.Rotation(math.radians(-20.0), 3, Vector((0.15, 1.0, 0.0)).normalized())
    for v in bm.verts:
        w = mw @ v.co
        ang = math.degrees(math.atan2(w.y, w.x))
        da = abs((ang - 0.0 + 180) % 360 - 180)
        if w.z > 0.98 and da < 36.0:
            rel = w - pivot
            w2 = pivot + (rot_mat @ rel) + Vector((-0.03, 0.01, -0.02))
            v.co = mwi @ w2
        elif 0.65 < w.z < 0.88 and abs((ang - 180.0 + 180) % 360 - 180) < 35.0:
            d = (w - Vector((-0.62, 0.0, 0.76))).length
            if d < 0.14:
                w.x += (1.0 - d / 0.14) * 0.08
                v.co = mwi @ w
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    me.update()

fracture_pylon(hull)
fracture_pylon(cyan)
darken_baked_materials(factor=0.82, roughness_add=0.08)

mat_cable = make_pbr_mat("Mat_BurntCable", (0.07, 0.07, 0.08), metallic=0.6, roughness=0.65)
mat_arc   = make_pbr_mat("Mat_AxiomArc", (0.35, 0.88, 1.0), metallic=0.0, roughness=0.1, emission=(0.4, 0.92, 1.0), emission_strength=6.5)
mat_cryst = make_pbr_mat("Mat_AxiomCrystal", (0.30, 0.86, 1.0), metallic=0.05, roughness=0.10, emission=(0.35, 0.90, 1.0), emission_strength=3.6, alpha=0.85)
mat_fire  = make_pbr_mat("Mat_DamageFire", (1.0, 0.42, 0.08), metallic=0.0, roughness=0.2, emission=(1.0, 0.45, 0.08), emission_strength=5.5)
mat_char  = make_pbr_mat("Mat_Scorch", (0.04, 0.04, 0.05), metallic=0.2, roughness=0.92)

# Central faceted glowing crystal (matching concept plate!)
bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.13, radius2=0.0, depth=0.23, location=(0.0, -0.05, 0.815))
c1 = bpy.context.active_object; c1.name = "Axiom_CrystalTop"; c1.data.materials.append(mat_cryst)
bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.13, radius2=0.0, depth=0.23, location=(0.0, -0.05, 0.585))
c2 = bpy.context.active_object; c2.name = "Axiom_CrystalBot"; c2.rotation_euler = Euler((math.pi, 0, 0), 'XYZ'); c2.data.materials.append(mat_cryst)

rng = random.Random(42)
for i in range(6):
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.007, depth=0.14, location=(0.44 + rng.uniform(-0.04, 0.04), rng.uniform(-0.05, 0.05), 0.98 + rng.uniform(-0.02, 0.03)))
    c = bpy.context.active_object
    c.name = f"Axiom_FractureCable_{i}"
    c.rotation_euler = Euler((rng.uniform(-0.7, 0.7), rng.uniform(-0.8, 0.8), 0), 'XYZ')
    c.data.materials.append(mat_cable if i % 2 == 0 else mat_arc)

for idx, pos in enumerate([(-0.68, -0.35, 0.14), (0.28, -0.62, 0.12), (0.64, -0.25, 0.14)]):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.06, location=pos)
    s = bpy.context.active_object; s.scale = (1.3, 1.1, 0.3); s.data.materials.append(mat_char)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.028, location=(pos[0], pos[1], pos[2] + 0.015))
    f = bpy.context.active_object; f.scale = (1.0, 1.0, 1.3); f.data.materials.append(mat_fire)

ground_all()
export_glb("/workspace/starsim-99/building_states/axiom/final/axiom_t12_chassis_compiler_damaged.glb")
