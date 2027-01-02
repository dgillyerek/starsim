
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

for o in list(bpy.data.objects):
    if any(o.name.startswith(p) for p in ("gestation_sac_", "hanging_pod_", "floating_spores")):
        bpy.data.objects.remove(o, do_unlink=True)

for img in bpy.data.images:
    n = img.name.lower()
    if "albedo" in n:
        regrade_image(img, scale_rgb=(0.78, 0.74, 0.82), sat=0.90, gamma=1.10, noise_char=0.12, max_res=1024, seed=11)
    elif "emissive" in n:
        regrade_image(img, scale_rgb=(0.85, 1.05, 1.10), max_res=1024, seed=12)
    else:
        regrade_image(img, max_res=1024)

# Fit dorsal spine arch tightly to the concept crest height (~1.05m, no tall green overshoot!)
for name in ("chitin_spine_arch", "inner_rib_tendons", "spine_intervertebral_flesh"):
    o = bpy.data.objects.get(name)
    if o:
        o.scale = (0.94, 0.94, 0.72)
        o.location.z -= 0.02

M_SAC_OUT = make_pbr_mat("Mat_XenoMidSac", (0.028, 0.14, 0.18), metallic=0.04, roughness=0.20, emission=(0.028, 0.22, 0.27), emission_strength=0.26, alpha=0.94)
M_SAC_DEEP = make_pbr_mat("Mat_XenoMidSacDeep", (0.018, 0.09, 0.13), metallic=0.04, roughness=0.24, emission=(0.018, 0.15, 0.20), emission_strength=0.18, alpha=0.96)
M_SAC_CORE = make_pbr_mat("Mat_XenoMidCore", (0.08, 0.45, 0.52), metallic=0.0, roughness=0.16, emission=(0.10, 0.58, 0.65), emission_strength=0.75)
M_CHITIN = make_pbr_mat("Mat_XenoMidChitin", (0.085, 0.052, 0.095), metallic=0.22, roughness=0.44)
M_VEIN = make_pbr_mat("Mat_XenoMidVein", (0.070, 0.040, 0.082), metallic=0.18, roughness=0.48)
M_MYC = make_pbr_mat("Mat_XenoMidMyc", (0.10, 0.50, 0.58), metallic=0.0, roughness=0.32, emission=(0.10, 0.58, 0.66), emission_strength=1.05)

rng = random.Random(205)

# Compact inner dark core (tucked INSIDE the cells so cells bulge cleanly!)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.40, location=(-0.10, 0.02, 0.34))
cushion = bpy.context.active_object; cushion.name = "XenoMid_CoreMound"
cushion.scale = (1.15, 0.98, 0.75)
bpy.ops.object.shade_smooth()
cushion.data.materials.append(M_CHITIN)

cell_specs = [
    (-0.10, 0.02, 0.62, 0.25, (1.14, 1.04, 0.86), True),
    (-0.34, 0.14, 0.54, 0.22, (1.06, 0.98, 0.88), True),
    (0.14, -0.10, 0.54, 0.21, (1.02, 1.06, 0.86), True),
    (-0.24, -0.22, 0.52, 0.22, (1.06, 0.96, 0.86), False),
    (0.08, 0.24, 0.52, 0.20, (1.00, 1.05, 0.86), True),
    (-0.48, -0.04, 0.42, 0.20, (1.05, 0.95, 0.86), False),
    (-0.42, 0.28, 0.40, 0.19, (1.00, 1.02, 0.85), False),
    (-0.10, 0.38, 0.40, 0.20, (1.08, 0.92, 0.86), True),
    (0.24, 0.24, 0.39, 0.18, (1.02, 0.96, 0.84), False),
    (-0.38, -0.32, 0.38, 0.19, (1.02, 1.00, 0.85), False),
    (-0.06, -0.38, 0.39, 0.20, (1.06, 0.94, 0.86), True),
    (0.28, -0.26, 0.38, 0.18, (1.00, 1.02, 0.84), False),
    (-0.56, 0.14, 0.28, 0.16, (1.05, 0.95, 0.82), False),
    (-0.52, -0.20, 0.27, 0.16, (1.02, 0.98, 0.82), False),
    (-0.24, 0.46, 0.27, 0.16, (1.06, 0.92, 0.80), False),
    (-0.22, -0.46, 0.26, 0.16, (1.04, 0.94, 0.80), False),
]
for idx, (cx, cy, cz, r, sc, bright) in enumerate(cell_specs):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=r, location=(cx, cy, cz))
    o = bpy.context.active_object; o.name = f"XenoMid_Cell_{idx}"; o.scale = sc
    bpy.ops.object.shade_smooth()
    o.data.materials.append(M_SAC_OUT if bright else M_SAC_DEEP)
    if bright and idx < 6:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=r * 0.42, location=(cx, cy, cz - 0.01))
        core = bpy.context.active_object; core.name = f"XenoMid_CellCore_{idx}"
        bpy.ops.object.shade_smooth()
        core.data.materials.append(M_SAC_CORE)

def add_smooth_tube(name, pts, r_start, r_end, mat, res=2):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'
    sp = cu.splines.new('NURBS'); sp.points.add(len(pts) - 1)
    for i, (p, q) in enumerate(zip(sp.points, pts)):
        p.co = (*q, 1.0)
        t = i / max(1, len(pts) - 1)
        p.radius = r_start * (1.0 - t) + r_end * t
    sp.use_endpoint_u = True; sp.order_u = min(4, len(pts))
    cu.bevel_depth = 1.0; cu.bevel_resolution = res; cu.use_fill_caps = True
    ob = bpy.data.objects.new(name, cu); bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(mat)
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    bpy.ops.object.convert(target='MESH'); bpy.ops.object.shade_smooth(); ob.select_set(False)

dome_c = Vector((-0.10, 0.02, 0.34))
for i in range(18):
    ang0 = (i / 18.0) * 2.0 * math.pi + rng.uniform(-0.08, 0.08)
    pts = []
    for k in range(9):
        t = k / 8.0
        el = 0.05 + t * 1.42
        ang = ang0 + 0.30 * math.sin(t * 4.2 + i)
        p = dome_c + Vector((0.63 * math.cos(el) * math.cos(ang), 0.53 * math.cos(el) * math.sin(ang), 0.50 * math.sin(el)))
        pts.append(p)
    add_smooth_tube(f"XenoMid_Web_{i}", pts, 0.024, 0.008, M_VEIN, res=2)

# Subtle flank horns matching concept
for idx, (p0, p1, p2, r0) in enumerate([
    ((-0.60, 0.20, 0.20), (-0.74, 0.30, 0.38), (-0.80, 0.36, 0.58), 0.048),
    ((-0.56, -0.26, 0.20), (-0.70, -0.34, 0.36), (-0.76, -0.40, 0.55), 0.046),
    ((0.44, 0.34, 0.20), (0.56, 0.42, 0.38), (0.64, 0.48, 0.56), 0.044),
    ((0.44, -0.34, 0.20), (0.56, -0.42, 0.36), (0.64, -0.48, 0.54), 0.042),
]):
    v0, v1, v2 = Vector(p0), Vector(p1), Vector(p2)
    pts = [v0.lerp(v1, t).lerp(v1.lerp(v2, t), t) for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
    add_smooth_tube(f"XenoMid_Horn_{idx}", pts, r0, 0.004, M_CHITIN, res=2)

ground_and_export(OUT_GLB, max_tris=35000)
