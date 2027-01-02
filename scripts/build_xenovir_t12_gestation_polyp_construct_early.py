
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
    if o.name not in ("base_basalt_rocks", "bioluminescent_mycelium"):
        bpy.data.objects.remove(o, do_unlink=True)

for img in bpy.data.images:
    n = img.name.lower()
    if "albedo" in n:
        regrade_image(img, scale_rgb=(0.68, 0.66, 0.72), sat=0.80, gamma=1.18, max_res=1024, seed=21)
    elif "emissive" in n:
        regrade_image(img, scale_rgb=(0.85, 1.05, 1.12), max_res=1024, seed=22)
    else:
        regrade_image(img, max_res=1024)

M_MOUND = make_pbr_mat("Mat_XenoEarlyMound", (0.080, 0.048, 0.090), metallic=0.14, roughness=0.56)
M_CHITIN = make_pbr_mat("Mat_XenoEarlyChitin", (0.100, 0.058, 0.110), metallic=0.24, roughness=0.38)
M_SAC_BRIGHT = make_pbr_mat("Mat_XenoEarlySac", (0.026, 0.13, 0.17), metallic=0.04, roughness=0.20, emission=(0.028, 0.22, 0.27), emission_strength=0.26, alpha=0.93)
M_SAC_DEEP = make_pbr_mat("Mat_XenoEarlySacDeep", (0.016, 0.085, 0.12), metallic=0.04, roughness=0.24, emission=(0.016, 0.14, 0.19), emission_strength=0.16, alpha=0.95)
M_CORE = make_pbr_mat("Mat_XenoEarlyCore", (0.08, 0.44, 0.50), metallic=0.0, roughness=0.16, emission=(0.10, 0.56, 0.62), emission_strength=0.72)
M_MYC = make_pbr_mat("Mat_XenoEarlyMyc", (0.10, 0.52, 0.60), metallic=0.0, roughness=0.30, emission=(0.10, 0.60, 0.68), emission_strength=1.05)

rng = random.Random(514)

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

# Compact base mound tucked INSIDE the eggs so the glossy teal bubbles bulge outward!
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.36, location=(0.0, 0.0, 0.22))
mound = bpy.context.active_object; mound.name = "XenoEarly_Mound"; mound.scale = (1.14, 1.00, 0.72)
bpy.ops.object.shade_smooth()
mound.data.materials.append(M_MOUND)

eggs = [
    (0.00, 0.00, 0.46, 0.23, (1.05, 1.02, 0.90), True),
    (-0.20, 0.12, 0.40, 0.19, (1.02, 0.98, 0.88), True),
    (0.20, -0.10, 0.40, 0.19, (1.00, 1.04, 0.88), True),
    (-0.14, -0.20, 0.38, 0.18, (1.04, 0.96, 0.88), False),
    (0.16, 0.18, 0.39, 0.18, (0.98, 1.04, 0.88), True),
    (-0.34, -0.04, 0.29, 0.17, (1.04, 0.96, 0.86), False),
    (0.34, 0.06, 0.29, 0.17, (1.02, 0.98, 0.86), False),
    (0.02, 0.32, 0.30, 0.17, (1.06, 0.94, 0.86), True),
    (-0.02, -0.32, 0.29, 0.17, (1.06, 0.94, 0.86), False),
    (-0.28, 0.26, 0.26, 0.15, (1.00, 1.00, 0.85), False),
    (0.28, -0.24, 0.26, 0.15, (1.00, 1.00, 0.85), False),
    (-0.26, -0.26, 0.25, 0.15, (1.02, 0.98, 0.84), False),
    (0.26, 0.26, 0.25, 0.15, (1.02, 0.98, 0.84), False),
    (0.06, 0.04, 0.56, 0.14, (1.04, 1.00, 0.86), True),
    (-0.12, 0.02, 0.54, 0.13, (1.00, 1.04, 0.86), True),
]
for idx, (ex, ey, ez, r, sc, bright) in enumerate(eggs):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=r, location=(ex, ey, ez))
    o = bpy.context.active_object; o.name = f"XenoEarly_Egg_{idx}"; o.scale = sc
    bpy.ops.object.shade_smooth()
    o.data.materials.append(M_SAC_BRIGHT if bright else M_SAC_DEEP)
    if bright and idx < 5:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=r * 0.42, location=(ex, ey, ez - 0.01))
        c = bpy.context.active_object; c.name = f"XenoEarly_Core_{idx}"
        bpy.ops.object.shade_smooth()
        c.data.materials.append(M_CORE)

center = Vector((0.0, 0.0, 0.25))
for i in range(18):
    a0 = (i / 18.0) * 2.0 * math.pi + rng.uniform(-0.10, 0.10)
    pts = []
    for k in range(9):
        t = k / 8.0
        el = 0.0 + t * 1.46
        ang = a0 + 0.34 * math.sin(t * 4.5 + i)
        r = 0.49 * math.cos(el)
        pts.append(center + Vector((r * math.cos(ang), r * 0.92 * math.sin(ang), 0.40 * math.sin(el))))
    add_smooth_tube(f"XenoEarly_Vein_{i}", pts, 0.022, 0.007, M_CHITIN, res=2)

for i in range(10):
    a = (i / 10.0) * 2.0 * math.pi + 0.22
    r0 = 0.41 + (0.04 if i % 2 else 0.0)
    h = 0.62 + (0.10 if i in (1, 4, 7) else 0.0)
    v0 = Vector((r0 * math.cos(a), r0 * 0.90 * math.sin(a), 0.16))
    v1 = Vector(((r0 + 0.05) * math.cos(a), (r0 + 0.05) * 0.90 * math.sin(a), h * 0.62))
    v2 = Vector(((r0 - 0.07) * math.cos(a + 0.12), (r0 - 0.07) * 0.90 * math.sin(a + 0.12), h))
    pts = [v0.lerp(v1, t).lerp(v1.lerp(v2, t), t) for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
    add_smooth_tube(f"XenoEarly_Horn_{i}", pts, 0.034, 0.004, M_CHITIN, res=2)

for i in range(14):
    a = (i / 14.0) * 2.0 * math.pi + rng.uniform(-0.08, 0.08)
    pts = []
    for k in range(7):
        t = k / 6.0
        r = 0.34 + t * 0.46
        ang = a + 0.18 * math.sin(t * 4.0 + i)
        z = max(0.015, 0.18 * (1.0 - t) ** 1.4)
        pts.append(Vector((r * math.cos(ang), r * 0.84 * math.sin(ang), z)))
    add_smooth_tube(f"XenoEarly_Root_{i}", pts, 0.032, 0.006, M_MOUND, res=2)

for i in range(16):
    a = (i / 16.0) * 2.0 * math.pi + rng.uniform(-0.10, 0.10)
    pts = []
    for k in range(7):
        t = k / 6.0
        r = 0.38 + t * 0.44
        ang = a + 0.20 * math.sin(t * 5.0 + i)
        pts.append(Vector((r * math.cos(ang), r * 0.82 * math.sin(ang), max(0.010, 0.05 * (1.0 - t)))))
    add_smooth_tube(f"XenoEarly_Myc_{i}", pts, 0.006, 0.002, M_MYC, res=1)

ground_and_export(OUT_GLB, max_tris=26000)
