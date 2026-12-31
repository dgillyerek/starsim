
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
    heavy = [(t, o) for t, o in counts if t > 1200]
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

for obj in list(bpy.data.objects):
    if "AmberGlow" in obj.name or "CyanGlow" in obj.name:
        bpy.data.objects.remove(obj, do_unlink=True)

for img in bpy.data.images:
    n = img.name.lower()
    if "albedo" in n:
        regrade_image(img, scale_rgb=(0.52, 0.49, 0.48), sat=0.72, gamma=1.22, noise_char=0.38, max_res=1024, seed=41)
    else:
        regrade_image(img, max_res=1024)

hull = bpy.data.objects.get("VanguardArmory_Hull")
if hull:
    bm = bmesh.new(); bm.from_mesh(hull.data)
    mw = hull.matrix_world; mwi = mw.inverted()
    del_f = []
    for f in bm.faces:
        ws = [mw @ v.co for v in f.verts]
        if any(w.x > 0.78 or w.z < -0.02 for w in ws):
            del_f.append(f); continue
        cx = sum(w.x for w in ws) / len(ws)
        cy = sum(w.y for w in ws) / len(ws)
        cz = sum(w.z for w in ws) / len(ws)
        if cx > -0.26 and cz > 0.44 + 0.07 * math.sin(cx * 9.0 + cy * 11.0):
            del_f.append(f); continue
        if cx > -0.20 and cx < 0.56 and abs(cy - 0.04) < 0.34 and cz > 0.16:
            del_f.append(f); continue
        if cx > 0.42 and abs(cy - 0.04) < 0.30 and cz > 0.14:
            del_f.append(f); continue
    if del_f:
        bmesh.ops.delete(bm, geom=del_f, context='FACES')
    for v in bm.verts:
        w = mw @ v.co
        if w.z < 0.0: w.z = 0.0
        if w.x <= -0.28:
            cap = 0.80 + 0.09 * math.sin(w.y * 17.0 + w.x * 13.0)
            if w.z > cap: w.z = cap
        elif w.z > 0.34:
            w.z -= 0.04 * max(0.0, 1.0 - abs(w.y) * 1.4)
        v.co = mwi @ w
    bm.normal_update(); bm.to_mesh(hull.data); bm.free(); hull.data.update()

mat_steel  = make_pbr_mat("Mat_CharSteel", (0.11, 0.115, 0.125), metallic=0.78, roughness=0.62)
mat_rust   = make_pbr_mat("Mat_RustSteel", (0.18, 0.105, 0.075), metallic=0.60, roughness=0.74)
mat_slab   = make_pbr_mat("Mat_CharConcrete", (0.16, 0.155, 0.150), metallic=0.12, roughness=0.88)
mat_blue   = make_pbr_mat("Mat_ScorchArmor", (0.14, 0.21, 0.30), metallic=0.45, roughness=0.68)
mat_ash    = make_pbr_mat("Mat_ScorchAsh", (0.06, 0.055, 0.052), metallic=0.05, roughness=0.96)
mat_ember  = make_pbr_mat("Mat_EmberHot", (1.0, 0.38, 0.05), metallic=0.0, roughness=0.18, emission=(1.0, 0.42, 0.05), emission_strength=9.0)
mat_glow   = make_pbr_mat("Mat_EmberWarm", (0.55, 0.16, 0.03), metallic=0.0, roughness=0.55, emission=(0.95, 0.28, 0.04), emission_strength=3.2)

def add_beam(name, p1, p2, thick, mat):
    v1, v2 = Vector(p1), Vector(p2)
    diff = v2 - v1
    if diff.length < 1e-4: return
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(v1+v2)*0.5)
    o = bpy.context.active_object; o.name = name; o.scale = (thick, thick * 0.65, diff.length)
    o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = diff.normalized().to_track_quat('Z', 'Y')
    o.data.materials.append(mat)

def add_rubble(name, loc, scale, mat, rot=(0,0,0)):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    o = bpy.context.active_object; o.name = name; o.scale = scale; o.rotation_euler = Euler(rot, 'XYZ')
    o.data.materials.append(mat)

rng = random.Random(308)

# Scorched ash crater bed
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.44, location=(0.14, 0.04, 0.08))
pit = bpy.context.active_object; pit.name = "Ruin_AshBed"; pit.scale = (1.22, 0.90, 0.28)
bpy.ops.object.shade_smooth()
pit.data.materials.append(mat_ash)

# EXPOSED glowing orange fire pit in the center (NOT buried under plates!)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.22, location=(0.12, 0.04, 0.16))
gbed = bpy.context.active_object; gbed.name = "Ruin_WarmGlowBed"; gbed.scale = (1.15, 0.85, 0.30)
bpy.ops.object.shade_smooth()
gbed.data.materials.append(mat_glow)

for i in range(18):
    ex = rng.uniform(-0.08, 0.36)
    ey = rng.uniform(-0.16, 0.24)
    ez = rng.uniform(0.18, 0.28)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=rng.uniform(0.024, 0.055), location=(ex, ey, ez))
    em = bpy.context.active_object; em.name = f"Ruin_Ember_{i}"
    em.scale = (rng.uniform(0.8, 1.5), rng.uniform(0.7, 1.3), rng.uniform(0.45, 0.9))
    em.data.materials.append(mat_ember)

# Twisted girders framing the fire crater (kept slightly around rim so embers stay visible!)
for i in range(26):
    p1 = (rng.uniform(-0.28, 0.54), rng.uniform(-0.42, 0.48), rng.uniform(0.20, 0.46))
    p2 = (p1[0] + rng.uniform(-0.34, 0.34), p1[1] + rng.uniform(-0.34, 0.34), rng.uniform(0.14, 0.42))
    add_beam(f"Ruin_Beam_{i}", p1, p2, rng.uniform(0.016, 0.032), mat_steel if i % 3 else mat_rust)

# Collapsed armor plates on the rim only (leaving fire center visible!)
for i in range(14):
    ang = (i / 14.0) * 2.0 * math.pi
    px = 0.14 + 0.34 * math.cos(ang)
    py = 0.04 + 0.30 * math.sin(ang)
    pz = rng.uniform(0.22, 0.38)
    sc = (rng.uniform(0.14, 0.26), rng.uniform(0.10, 0.20), rng.uniform(0.016, 0.028))
    rot = (rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6), rng.uniform(0, 3.14))
    add_rubble(f"Ruin_Plate_{i}", (px, py, pz), sc, mat_blue if i % 3 == 0 else mat_steel, rot)

# Tight perimeter rubble chunks
for i in range(24):
    ang = (i / 24.0) * 2.0 * math.pi + rng.uniform(-0.1, 0.1)
    r = rng.uniform(0.58, 0.80)
    px = 0.08 + r * math.cos(ang) * 1.02
    py = 0.02 + r * math.sin(ang) * 0.85
    sc = (rng.uniform(0.06, 0.16), rng.uniform(0.05, 0.13), rng.uniform(0.022, 0.065))
    add_rubble(f"Ruin_Chunk_{i}", (px, py, sc[2] * 0.45), sc, mat_slab if i % 2 else mat_ash,
               (rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), rng.uniform(0, 3.14)))

for i in range(8):
    ang = rng.uniform(-1.2, 1.2)
    p1 = (-0.52 + 0.16 * math.cos(ang), 0.14 + 0.16 * math.sin(ang), 0.64)
    p2 = (p1[0] + rng.uniform(-0.07, 0.07), p1[1] + rng.uniform(-0.07, 0.07), rng.uniform(0.76, 0.90))
    add_beam(f"Ruin_TowerRib_{i}", p1, p2, 0.022, mat_steel)

ground_and_export(OUT_GLB, max_tris=35000)
