
import bpy, bmesh, math, random, os, sys
import numpy as np
from mathutils import Vector, Euler, Matrix

def regrade_image(img, scale_rgb=(1.0,1.0,1.0), sat=1.0, gamma=1.0, noise_char=0.0, max_res=1024, seed=42):
    w, h = img.size[0], img.size[1]
    if w == 0 or h == 0:
        return
    if max(w, h) > max_res:
        s = max_res / float(max(w, h))
        img.scale(max(1, int(w * s)), max(1, int(h * s)))
        w, h = img.size[0], img.size[1]
    arr = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    arr = arr.reshape((h, w, 4))
    rgb = np.clip(arr[:, :, :3], 0.0, 1.0)
    if gamma != 1.0:
        rgb = np.power(np.clip(rgb, 1e-6, 1.0), gamma)
    if sat != 1.0:
        luma = 0.2126 * rgb[:, :, 0:1] + 0.7152 * rgb[:, :, 1:2] + 0.0722 * rgb[:, :, 2:3]
        rgb = luma + (rgb - luma) * sat
    rgb[:, :, 0] *= scale_rgb[0]
    rgb[:, :, 1] *= scale_rgb[1]
    rgb[:, :, 2] *= scale_rgb[2]
    if noise_char > 0.0:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        u = xx / float(w) * 6.283185
        v = yy / float(h) * 6.283185
        n = (0.50 * np.sin(u * 3.0 + seed) * np.cos(v * 3.0 - seed * 0.7)
           + 0.30 * np.sin(u * 7.0 - v * 5.0 + seed * 1.3)
           + 0.20 * np.cos(u * 13.0 + v * 11.0 - seed * 2.1))
        char = np.clip(1.0 - noise_char * (0.5 + 0.5 * n), 0.12, 1.0)
        rgb *= char[:, :, None]
    arr[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    img.pixels.foreach_set(arr.ravel())
    img.pack()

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

def decimate_to_budget(max_tris=35000):
    objs = [o for o in bpy.data.objects if o.type == 'MESH']
    total = 0
    counts = []
    for o in objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total += t
        counts.append((t, o))
    if total <= max_tris:
        return total
    heavy = [(t, o) for t, o in counts if t > 250]
    heavy_sum = sum(t for t, _ in heavy)
    light_sum = total - heavy_sum
    if heavy_sum <= 0:
        return total
    ratio = max(0.12, min(0.95, (max_tris - light_sum) / float(heavy_sum)))
    for t, o in heavy:
        mod = o.modifiers.new("Gen3Dec", 'DECIMATE')
        mod.ratio = ratio
        mod.use_collapse_triangulate = True
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=mod.name)
    new_total = 0
    for o in objs:
        o.data.calc_loop_triangles()
        new_total += len(o.data.loop_triangles)
    return new_total

def ground_and_export(out_path, max_tris=35000):
    bpy.ops.object.select_all(action='DESELECT')
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    tris = decimate_to_budget(max_tris=max_tris)
    zmin = min((o.matrix_world @ v.co).z for o in bpy.data.objects if o.type == 'MESH' for v in o.data.vertices)
    for o in bpy.data.objects:
        if o.type == 'MESH':
            for v in o.data.vertices:
                v.co.z -= zmin
            o.data.update()
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=out_path, export_format='GLB', export_texcoords=True, export_normals=True, export_materials='EXPORT')
    print(f"EXPORTED {out_path} tris={tris}")

SRC_GLB = "/workspace/starsim-99/repo/assets/models/axiom_t12_chassis_compiler.glb"
OUT_GLB = sys.argv[sys.argv.index('--')+1]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC_GLB)
bpy.context.view_layer.update()

# Regrade Axiom hull albedo directly to rich dark obsidian + gold with battle scorch!
for img in bpy.data.images:
    n = img.name.lower()
    if "albedo" in n:
        regrade_image(img, scale_rgb=(0.50, 0.49, 0.50), sat=0.86, gamma=1.26, noise_char=0.18, max_res=1024, seed=65)
    else:
        regrade_image(img, max_res=1024)

# Jaggedly fracture upper tip of one pylon (matching concept's broken right-side pylon!)
hull = bpy.data.objects.get("AxiomCompiler_Hull")
if hull:
    bm = bmesh.new(); bm.from_mesh(hull.data)
    mw = hull.matrix_world; mwi = mw.inverted()
    del_f = []
    for f in bm.faces:
        c = mw @ f.calc_center_median()
        ang = math.degrees(math.atan2(c.y, c.x))
        # Break the right-side pylon around ang ~ 0 deg above z=0.92
        if abs((ang - 0.0 + 180) % 360 - 180) < 35.0 and c.z > 0.92 + 0.04 * math.sin(c.y * 23.0):
            del_f.append(f)
    if del_f: bmesh.ops.delete(bm, geom=del_f, context='FACES')
    bm.normal_update(); bm.to_mesh(hull.data); bm.free(); hull.data.update()

# Tone down central cyan crystal from blown-out white to translucent faceted cyan-blue!
for m in bpy.data.materials:
    if m.use_nodes and ("Cyan" in m.name or "Holo" in m.name):
        b = m.node_tree.nodes.get("Principled BSDF")
        if b:
            b.inputs["Base Color"].default_value = (0.06, 0.42, 0.62, 1.0)
            b.inputs["Emission Color"].default_value = (0.10, 0.62, 0.88, 1.0)
            b.inputs["Emission Strength"].default_value = 1.15

M_SCORCH = make_pbr_mat("Mat_AxiomDmgScorch", (0.03, 0.03, 0.032), metallic=0.20, roughness=0.92)
M_SPARK  = make_pbr_mat("Mat_AxiomDmgSpark",  (1.0, 0.42, 0.06),   metallic=0.0,  roughness=0.15, emission=(1.0, 0.48, 0.08), emission_strength=7.0)
M_ARC    = make_pbr_mat("Mat_AxiomDmgArc",    (0.18, 0.78, 1.0),   metallic=0.0,  roughness=0.10, emission=(0.22, 0.85, 1.0), emission_strength=3.8)

# Scorch marks & warm orange ember sparks around the base rim (matching concept!)
for idx, (lx, ly, lz) in enumerate([
    (0.58, -0.34, 0.14), (-0.52, -0.44, 0.14), (0.20, 0.62, 0.14), (-0.42, 0.52, 0.14)
]):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.09, location=(lx, ly, lz))
    sc = bpy.context.active_object; sc.name = f"AxiomScorch_{idx}"; sc.scale = (1.3, 1.0, 0.25)
    bpy.ops.object.shade_smooth(); sc.data.materials.append(M_SCORCH)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.024, location=(lx, ly, lz + 0.02))
    sp = bpy.context.active_object; sp.name = f"AxiomSpark_{idx}"; sp.data.materials.append(M_SPARK)

# Cyan electrical arcs sparking off the broken pylon tip!
for idx, (p1, p2) in enumerate([
    ((0.46, 0.04, 0.92), (0.30, 0.02, 0.82)),
    ((0.44, -0.04, 0.90), (0.28, -0.06, 0.84)),
]):
    v1, v2 = Vector(p1), Vector(p2); diff = v2 - v1
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(v1+v2)*0.5)
    o = bpy.context.active_object; o.name = f"AxiomArc_{idx}"; o.scale = (0.012, 0.012, diff.length)
    o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = diff.normalized().to_track_quat('Z', 'Y')
    o.data.materials.append(M_ARC)

# Add faceted translucent cyan central crystal (matches concept!)
M_CRYS = make_pbr_mat("Mat_AxiomDmgCrystal", (0.06, 0.42, 0.62), metallic=0.05, roughness=0.14, emission=(0.12, 0.62, 0.88), emission_strength=1.25, alpha=0.82)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.14, location=(0.0, 0.0, 0.74))
cr = bpy.context.active_object; cr.name = "AxiomDmg_Crystal"; cr.scale = (0.72, 0.72, 1.55); cr.data.materials.append(M_CRYS)
ground_and_export(OUT_GLB, max_tris=35000)
