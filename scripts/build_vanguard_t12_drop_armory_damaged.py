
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

SRC_GLB = "/workspace/starsim-99/repo/assets/models/vanguard_t12_drop_armory.glb"
OUT_GLB = sys.argv[sys.argv.index('--')+1]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC_GLB)
bpy.context.view_layer.update()

# Remove blown-out white-yellow side blobs from AmberGlow
for o in list(bpy.data.objects):
    if "AmberGlow" in o.name:
        bpy.data.objects.remove(o, do_unlink=True)

# Regrade hull albedo directly: weathered off-white/steel-blue with realistic dark scorch streaks!
for img in bpy.data.images:
    n = img.name.lower()
    if "albedo" in n:
        regrade_image(img, scale_rgb=(0.68, 0.68, 0.70), sat=0.86, gamma=1.18, noise_char=0.22, max_res=1024, seed=55)
    else:
        regrade_image(img, max_res=1024)

# Trim subterranean z < -0.02 and front floating apron x > 0.82; dent roof & rear tower slightly for blast damage
hull = bpy.data.objects.get("VanguardArmory_Hull")
if hull:
    bm = bmesh.new(); bm.from_mesh(hull.data)
    mw = hull.matrix_world; mwi = mw.inverted()
    del_f = []
    for f in bm.faces:
        ws = [mw @ v.co for v in f.verts]
        if any(w.z < -0.02 or w.x > 0.82 for w in ws):
            del_f.append(f)
    if del_f: bmesh.ops.delete(bm, geom=del_f, context='FACES')
    for v in bm.verts:
        w = mw @ v.co
        # Dent right-front roof corner & rear tower rim
        if w.x > 0.30 and w.y < -0.15 and w.z > 0.42:
            w.z -= 0.055 * (1.0 + 0.4 * math.sin(w.x * 23.0))
        if w.x < -0.35 and w.z > 0.86:
            w.z = 0.86 + 0.04 * math.sin(w.y * 19.0)
        v.co = mwi @ w
    bm.normal_update(); bm.to_mesh(hull.data); bm.free(); hull.data.update()

M_SCORCH = make_pbr_mat("Mat_VangDmgScorch", (0.04, 0.038, 0.038), metallic=0.25, roughness=0.92)
M_STEEL  = make_pbr_mat("Mat_VangDmgSteel",  (0.09, 0.095, 0.105), metallic=0.80, roughness=0.58)
M_FIRE   = make_pbr_mat("Mat_VangDmgFire",   (1.0, 0.36, 0.04),    metallic=0.0,  roughness=0.18, emission=(1.0, 0.40, 0.05), emission_strength=6.5)

# Scorched blast patches & bent steel on roof/corners + interior warm fire glow inside doorway & rear tower
for idx, (loc, sc) in enumerate([
    ((0.46, -0.26, 0.50), (0.20, 0.18, 0.035)),
    ((0.08,  0.14, 0.56), (0.22, 0.16, 0.030)),
    ((-0.18, -0.20, 0.54), (0.18, 0.16, 0.030)),
]):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.5, location=loc)
    o = bpy.context.active_object; o.name = f"BlastScorch_{idx}"; o.scale = sc
    bpy.ops.object.shade_smooth(); o.data.materials.append(M_SCORCH)

# Warm interior fire glow inside front doorway bay & rear damaged launch tower (matching concept!)
for idx, (loc, r) in enumerate([
    ((0.50, 0.02, 0.16), 0.08),
    ((0.46, -0.24, 0.51), 0.04),
    ((-0.52, 0.14, 0.62), 0.07),
]):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=r, location=loc)
    f = bpy.context.active_object; f.name = f"DmgFire_{idx}"; f.scale = (1.2, 1.0, 0.7)
    bpy.ops.object.shade_smooth(); f.data.materials.append(M_FIRE)

ground_and_export(OUT_GLB, max_tris=30000)
