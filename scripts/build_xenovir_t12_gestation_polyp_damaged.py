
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

SRC_GLB = "/workspace/starsim-99/repo/assets/models/xenovir_t12_gestation_polyp.glb"
OUT_GLB = sys.argv[sys.argv.index('--')+1]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC_GLB)
bpy.context.view_layer.update()

# Regrade intact polyp textures directly (slightly darker & scarred)
for img in bpy.data.images:
    n = img.name.lower()
    if "albedo" in n:
        regrade_image(img, scale_rgb=(0.76, 0.72, 0.80), sat=0.88, gamma=1.12, noise_char=0.18, max_res=1024, seed=71)
    elif "emissive" in n:
        regrade_image(img, scale_rgb=(0.65, 0.80, 0.85), max_res=1024, seed=72)
    else:
        regrade_image(img, max_res=1024)

# Rupture & deflate gestation sacs so they look torn & leaking instead of intact bright neon balls!
for o in bpy.data.objects:
    if o.type != 'MESH': continue
    if o.name.startswith("gestation_sac_") and "membrane" in o.name:
        bm = bmesh.new(); bm.from_mesh(o.data)
        mw = o.matrix_world; mwi = mw.inverted()
        for v in bm.verts:
            w = mw @ v.co
            # Dent upper-front faces inward to simulate ruptured/deflated sac
            if w.z > 0.45:
                w.z -= 0.08 + 0.04 * math.sin(w.x * 19.0 + w.y * 17.0)
            v.co = mwi @ w
        bm.normal_update(); bm.to_mesh(o.data); bm.free(); o.data.update()
    elif o.name.startswith("gestation_sac_") and ("embryo" in o.name or "yolk" in o.name):
        o.scale = (0.75, 0.75, 0.75)

# Darken sac, embryo, and cocoon materials cleanly (non-linked Principled BSDF inputs!)
for m in bpy.data.materials:
    if not m.use_nodes: continue
    b = m.node_tree.nodes.get("Principled BSDF")
    if not b: continue
    if m.name.startswith(("Mat_Sac", "Mat_Embryo")):
        if not b.inputs["Base Color"].is_linked:
            c = b.inputs["Base Color"].default_value
            b.inputs["Base Color"].default_value = (c[0]*0.35, c[1]*0.48, c[2]*0.52, c[3])
        b.inputs["Emission Strength"].default_value = min(b.inputs["Emission Strength"].default_value * 0.35, 0.45)
        b.inputs["Roughness"].default_value = 0.28
    elif m.name.startswith("Mat_Cocoon"):
        if not b.inputs["Base Color"].is_linked:
            c = b.inputs["Base Color"].default_value
            b.inputs["Base Color"].default_value = (c[0]*0.52, c[1]*0.48, c[2]*0.56, c[3])
        b.inputs["Emission Strength"].default_value *= 0.45

# Add dark scorch/ichor rupture flaps & leaking cyan droplets around the ruptured sacs
M_ICHOR = make_pbr_mat("Mat_XenoDmgIchor", (0.04, 0.36, 0.42), metallic=0.0, roughness=0.14, emission=(0.06, 0.48, 0.56), emission_strength=0.95, alpha=0.88)
M_TORN  = make_pbr_mat("Mat_XenoDmgTorn",  (0.065, 0.035, 0.075), metallic=0.15, roughness=0.62)
rng = random.Random(818)
for i in range(10):
    px = rng.uniform(-0.32, 0.24)
    py = rng.uniform(-0.32, 0.32)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=rng.uniform(0.03, 0.065), location=(px, py, 0.05))
    dr = bpy.context.active_object; dr.name = f"IchorPool_{i}"; dr.scale = (1.4, 1.1, 0.25)
    bpy.ops.object.shade_smooth(); dr.data.materials.append(M_ICHOR)

ground_and_export(OUT_GLB, max_tris=35000)
