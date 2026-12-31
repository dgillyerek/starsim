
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

# Regrade hull albedo directly to concept's weathered charcoal-steel & muted off-white!
for img in bpy.data.images:
    n = img.name.lower()
    if "albedo" in n:
        regrade_image(img, scale_rgb=(0.56, 0.57, 0.60), sat=0.78, gamma=1.18, noise_char=0.12, max_res=1024, seed=81)
    else:
        regrade_image(img, max_res=1024)

# Trim upper roof of main bay above z=0.46 so open truss + glowing cyan hologram roof shows cleanly!
hull = bpy.data.objects.get("VanguardArmory_Hull")
if hull:
    bm = bmesh.new(); bm.from_mesh(hull.data)
    mw = hull.matrix_world
    del_f = []
    for f in bm.faces:
        c = mw @ f.calc_center_median()
        # Keep rear tower (x <= -0.32), trim main bay roof cap
        ws = [mw @ v.co for v in f.verts]
        if any(w.z < -0.02 or w.x > 0.82 for w in ws):
            del_f.append(f)
        elif c.x > -0.30 and c.z > 0.48:
            del_f.append(f)
    if del_f:
        bmesh.ops.delete(bm, geom=del_f, context='FACES')
    bm.normal_update(); bm.to_mesh(hull.data); bm.free(); hull.data.update()

M_DARK   = make_pbr_mat("Mat_VangMidSteel", (0.14, 0.145, 0.16), metallic=0.80, roughness=0.42)
M_LIGHT  = make_pbr_mat("Mat_VangMidArmor", (0.28, 0.29, 0.31), metallic=0.60, roughness=0.46)
M_YEL    = make_pbr_mat("Mat_VangMidCrane", (0.76, 0.54, 0.10), metallic=0.38, roughness=0.40)
M_HOLO   = make_pbr_mat("Mat_VangMidHolo", (0.03, 0.24, 0.36), metallic=0.05, roughness=0.20, emission=(0.06, 0.42, 0.62), emission_strength=0.65, alpha=0.45)
M_HOLO_E = make_pbr_mat("Mat_VangMidHoloEdge", (0.10, 0.55, 0.78), metallic=0.0, roughness=0.15, emission=(0.14, 0.65, 0.88), emission_strength=1.35, alpha=0.80)
M_SPARK  = make_pbr_mat("Mat_VangMidSpark", (1.0, 0.55, 0.12), metallic=0.0, roughness=0.10, emission=(1.0, 0.60, 0.15), emission_strength=8.5)

def add_box(name, loc, scale, mat, rot=(0,0,0)):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    o = bpy.context.active_object; o.name = name; o.scale = scale; o.rotation_euler = Euler(rot, 'XYZ')
    o.data.materials.append(mat); return o

def add_beam(name, p1, p2, thick, mat):
    v1, v2 = Vector(p1), Vector(p2)
    diff = v2 - v1
    if diff.length < 1e-4: return
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(v1+v2)*0.5)
    o = bpy.context.active_object; o.name = name; o.scale = (thick, thick, diff.length)
    o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = diff.normalized().to_track_quat('Z', 'Y')
    o.data.materials.append(mat); return o

# Open steel roof trusswork over main bay (x: -0.26..0.64, y: -0.46..0.48, z: 0.46..0.55)
xs = [-0.26, -0.04, 0.18, 0.40, 0.62]
ys = [-0.46, -0.15, 0.16, 0.46]
for i, x in enumerate(xs):
    add_beam(f"RoofTruss_X_{i}", (x, ys[0], 0.50), (x, ys[-1], 0.50), 0.028, M_DARK)
for j, y in enumerate(ys):
    add_beam(f"RoofTruss_Y_{j}", (xs[0], y, 0.50), (xs[-1], y, 0.50), 0.028, M_DARK)
# Diagonal X-braces on front & side roof trusses
for i in range(len(xs)-1):
    add_beam(f"RoofDiagA_{i}", (xs[i], ys[0], 0.47), (xs[i+1], ys[1], 0.53), 0.016, M_DARK)
    add_beam(f"RoofDiagB_{i}", (xs[i], ys[-1], 0.47), (xs[i+1], ys[-2], 0.53), 0.016, M_DARK)

# Translucent glowing cyan holographic blueprint roof + radar mount (matches concept's cyan holo roof!)
add_box("Holo_RoofSlab", (0.18, 0.0, 0.53), (0.86, 0.88, 0.055), M_HOLO)
add_box("Holo_RoofCore", (0.16, 0.0, 0.59), (0.44, 0.44, 0.08), M_HOLO)
# Glowing cyan hologram edge frames around the roof
for x in (-0.25, 0.61):
    add_beam(f"HoloEdgeX_{x:.2f}", (x, -0.44, 0.56), (x, 0.44, 0.56), 0.016, M_HOLO_E)
for y in (-0.44, 0.44):
    add_beam(f"HoloEdgeY_{y:.2f}", (-0.25, y, 0.56), (0.61, y, 0.56), 0.016, M_HOLO_E)

# Translucent cyan holographic blueprint shell on rear drop-pod launch tower (x ~ -0.54, y ~ 0.14, z ~ 0.62..1.04)
bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.20, depth=0.34, location=(-0.54, 0.14, 0.72))
ht = bpy.context.active_object; ht.name = "Holo_TowerCyl"; bpy.ops.object.shade_smooth(); ht.data.materials.append(M_HOLO)
for k in range(4):
    ang = k * math.pi * 0.5 + 0.4
    p1 = (-0.54 + 0.22 * math.cos(ang), 0.14 + 0.22 * math.sin(ang), 0.58)
    p2 = (-0.54 + 0.20 * math.cos(ang), 0.14 + 0.20 * math.sin(ang), 0.90)
    add_beam(f"Holo_TowerRib_{k}", p1, p2, 0.018, M_HOLO_E)

# Yellow lattice tower crane on rear-right (x=0.52, y=-0.52)
cx, cy = 0.48, -0.44
for dx in (-0.035, 0.035):
    for dy in (-0.035, 0.035):
        add_beam(f"CraneMast_{dx:.2f}_{dy:.2f}", (cx+dx, cy+dy, 0.02), (cx+dx, cy+dy, 0.78), 0.014, M_YEL)
for z in (0.18, 0.38, 0.58, 0.78):
    add_beam(f"CraneBrace_{z:.2f}", (cx-0.035, cy-0.035, z), (cx+0.035, cy+0.035, z+0.18), 0.010, M_YEL)
# Crane boom extending over the roof
add_beam("CraneBoomA", (cx, cy, 0.76), (0.06, -0.10, 0.74), 0.024, M_YEL)
add_beam("CraneBoomB", (cx, cy, 0.80), (0.06, -0.10, 0.77), 0.016, M_YEL)
add_beam("CraneCounter", (cx, cy, 0.76), (cx+0.14, cy-0.10, 0.76), 0.024, M_YEL)
add_box("CraneWeight", (cx+0.14, cy-0.10, 0.74), (0.09, 0.07, 0.07), M_DARK)

# 4 articulated yellow welding arms around the perimeter with glowing orange welding sparks!
arm_specs = [
    ((0.72, 0.42, 0.06), (0.76, 0.34, 0.30), (0.60, 0.24, 0.38)),
    ((0.72, -0.36, 0.06), (0.76, -0.28, 0.30), (0.60, -0.20, 0.38)),
    ((0.18, 0.58, 0.06), (0.20, 0.54, 0.32), (0.18, 0.40, 0.40)),
    ((-0.16, 0.58, 0.06), (-0.14, 0.54, 0.32), (-0.12, 0.40, 0.40)),
]
for idx, (p0, p1, p2) in enumerate(arm_specs):
    add_box(f"WeldBase_{idx}", p0, (0.11, 0.11, 0.10), M_DARK)
    add_beam(f"WeldArmA_{idx}", p0, p1, 0.036, M_YEL)
    add_beam(f"WeldArmB_{idx}", p1, p2, 0.028, M_YEL)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.026, location=p2)
    sp = bpy.context.active_object; sp.name = f"WeldSpark_{idx}"; sp.data.materials.append(M_SPARK)

ground_and_export(OUT_GLB, max_tris=35000)
