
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

# Regrade Axiom hull albedo directly to rich dark obsidian + gold!
for img in bpy.data.images:
    n = img.name.lower()
    if "albedo" in n:
        regrade_image(img, scale_rgb=(0.48, 0.48, 0.50), sat=0.88, gamma=1.26, max_res=1024, seed=75)
    else:
        regrade_image(img, max_res=1024)

M_HOLO = make_pbr_mat("Mat_AxiomMidHolo", (0.025, 0.22, 0.36), metallic=0.05, roughness=0.22, emission=(0.06, 0.42, 0.68), emission_strength=0.62, alpha=0.34)

hull = bpy.data.objects.get("AxiomCompiler_Hull")
if hull:
    # Duplicate upper pylon tips (z > 0.72) as glowing translucent cyan hologram!
    holo = hull.copy(); holo.data = hull.data.copy(); holo.name = "AxiomMid_HoloPylonTips"
    bpy.context.scene.collection.objects.link(holo)
    bm = bmesh.new(); bm.from_mesh(holo.data); mw = holo.matrix_world
    del_lo = [f for f in bm.faces if (mw @ f.calc_center_median()).z <= 0.70]
    bmesh.ops.delete(bm, geom=del_lo, context='FACES')
    bm.normal_update(); bm.to_mesh(holo.data); bm.free(); holo.data.update()
    holo.data.materials.clear(); holo.data.materials.append(M_HOLO)

    # Clip physical hull pylons at z = 0.72
    bm = bmesh.new(); bm.from_mesh(hull.data); mw = hull.matrix_world
    del_hi = [f for f in bm.faces if (mw @ f.calc_center_median()).z > 0.72]
    bmesh.ops.delete(bm, geom=del_hi, context='FACES')
    bm.normal_update(); bm.to_mesh(hull.data); bm.free(); hull.data.update()

# Tone down cyan crystal to clean glowing cyan
for m in bpy.data.materials:
    if m.use_nodes and ("Cyan" in m.name or "HoloRing" in m.name):
        b = m.node_tree.nodes.get("Principled BSDF")
        if b:
            b.inputs["Emission Strength"].default_value = 1.25

# Add interlocking gold gimbal rings & translucent cyan crystal at center (matches concept!)
M_GOLD = make_pbr_mat("Mat_AxiomMidGold", (0.52, 0.40, 0.16), metallic=0.88, roughness=0.32)
M_CRYS = make_pbr_mat("Mat_AxiomMidCrys", (0.05, 0.38, 0.58), metallic=0.05, roughness=0.14, emission=(0.10, 0.58, 0.85), emission_strength=1.15, alpha=0.80)
for idx, (r, rot) in enumerate([(0.24, (0.55, 0.25, 0.1)), (0.20, (-0.45, 0.75, 0.4)), (0.16, (1.15, -0.35, 0.2))]):
    bpy.ops.mesh.primitive_torus_add(major_segments=28, minor_segments=10, major_radius=r, minor_radius=0.016, location=(0.0, 0.0, 0.68), rotation=rot)
    g = bpy.context.active_object; g.name = f"AxiomMid_Gimbal_{idx}"; bpy.ops.object.shade_smooth(); g.data.materials.append(M_GOLD)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.11, location=(0.0, 0.0, 0.68))
cr = bpy.context.active_object; cr.name = "AxiomMid_Crystal"; cr.scale = (0.72, 0.72, 1.45); cr.data.materials.append(M_CRYS)
ground_and_export(OUT_GLB, max_tris=35000)
