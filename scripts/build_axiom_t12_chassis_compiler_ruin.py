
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

for obj in list(bpy.data.objects):
    if "HoloRings" in obj.name:
        bpy.data.objects.remove(obj, do_unlink=True)

# Regrade Axiom hull albedo pixels directly to dark scorched obsidian + aged gold!
for img in bpy.data.images:
    n = img.name.lower()
    if "albedo" in n:
        regrade_image(img, scale_rgb=(0.40, 0.38, 0.37), sat=0.68, gamma=1.34, noise_char=0.34, max_res=1024, seed=91)
    else:
        regrade_image(img, max_res=1024)

def clip_mesh_z(obj, z_cut, jitter=0.0, seed=1):
    me = obj.data; bm = bmesh.new(); bm.from_mesh(me)
    mw = obj.matrix_world; mwi = mw.inverted()
    del_faces = []
    for f in bm.faces:
        c = mw @ f.calc_center_median()
        dz = jitter * (math.sin(c.x * 17.0 + seed) * math.cos(c.y * 19.0 + seed) + 0.5 * math.sin((c.x + c.y) * 31.0))
        if c.z > z_cut + dz: del_faces.append(f)
    if del_faces: bmesh.ops.delete(bm, geom=del_faces, context='FACES')
    for v in bm.verts:
        w = mw @ v.co
        dz = jitter * (math.sin(w.x * 17.0 + seed) * math.cos(w.y * 19.0 + seed) + 0.5 * math.sin((w.x + w.y) * 31.0))
        if w.z > z_cut + dz:
            w.z = z_cut + dz; v.co = mwi @ w
    bm.normal_update(); bm.to_mesh(me); bm.free(); me.update()

hull = bpy.data.objects.get("AxiomCompiler_Hull")
cyan = bpy.data.objects.get("AxiomCompiler_Cyan")

# Extract severed pylon before clipping
severed = hull.copy(); severed.data = hull.data.copy(); severed.name = "Axiom_ToppledPylon"
bpy.context.scene.collection.objects.link(severed)
bm = bmesh.new(); bm.from_mesh(severed.data); mw = severed.matrix_world
del_f = []
for f in bm.faces:
    c = mw @ f.calc_center_median()
    ang = math.degrees(math.atan2(c.y, c.x))
    da = abs((ang - 0.0 + 180) % 360 - 180)
    rad = math.hypot(c.x, c.y)
    if not (0.44 < c.z < 1.15 and da < 32.0 and rad > 0.36): del_f.append(f)
bmesh.ops.delete(bm, geom=del_f, context='FACES')
bm.normal_update(); bm.to_mesh(severed.data); bm.free(); severed.data.update()

clip_mesh_z(hull, z_cut=0.46, jitter=0.055, seed=7)
if cyan:
    bpy.data.objects.remove(cyan, do_unlink=True)

# Crack and sink the front-right & right dais slabs!
bm = bmesh.new(); bm.from_mesh(hull.data); mw = hull.matrix_world; mwi = mw.inverted()
for v in bm.verts:
    w = mw @ v.co
    if w.z < 0.26 and (w.x > 0.05 or w.y < -0.15):
        n = math.sin(w.x * 21.0) * math.cos(w.y * 23.0)
        w.z = max(0.01, w.z - 0.065 + n * 0.032)
        v.co = mwi @ w
bm.normal_update(); bm.to_mesh(hull.data); bm.free(); hull.data.update()

# Lay toppled pylon flat across center-back dais (matching concept!)
bpy.context.view_layer.objects.active = severed; severed.select_set(True)
bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY', center='BOUNDS')
# Replace vertical severed shard with a clean fallen broken obsidian-and-gold obelisk beam lying flat on the dais!
bpy.data.objects.remove(severed, do_unlink=True)
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-0.10, -0.06, 0.21))
beam = bpy.context.active_object; beam.name = "Axiom_FallenObelisk"
beam.scale = (0.64, 0.15, 0.13); beam.rotation_euler = Euler((0.06, 0.14, 0.62), 'XYZ')
beam.data.materials.append(make_pbr_mat("Mat_FallenObs", (0.035, 0.038, 0.044), metallic=0.55, roughness=0.52))
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-0.10, -0.06, 0.275))
trim = bpy.context.active_object; trim.name = "Axiom_FallenGoldTrim"
trim.scale = (0.60, 0.035, 0.018); trim.rotation_euler = Euler((0.06, 0.14, 0.62), 'XYZ')
trim.data.materials.append(make_pbr_mat("Mat_FallenGold", (0.42, 0.34, 0.15), metallic=0.82, roughness=0.42))


M_OBS   = make_pbr_mat("Mat_AxiomObsidian", (0.032, 0.034, 0.040), metallic=0.50, roughness=0.62)
M_SLAB  = make_pbr_mat("Mat_AxiomCrackedSlab", (0.048, 0.048, 0.052), metallic=0.28, roughness=0.80)
M_GOLD  = make_pbr_mat("Mat_AxiomAgedGold", (0.45, 0.36, 0.16), metallic=0.82, roughness=0.44)
M_ASH   = make_pbr_mat("Mat_AxiomScorchAsh", (0.025, 0.023, 0.022), metallic=0.06, roughness=0.96)
M_CRACK = make_pbr_mat("Mat_AxiomCyanCrack", (0.12, 0.72, 0.92), metallic=0.0, roughness=0.18, emission=(0.14, 0.78, 1.0), emission_strength=3.2)

rng = random.Random(904)

# Shattered angular obsidian slabs & rubble across the dais and front-right perimeter
for i in range(40):
    ang = rng.uniform(-math.pi, math.pi)
    r = rng.uniform(0.15, 0.88)
    px = r * math.cos(ang)
    py = r * math.sin(ang)
    # Bias heavier rubble toward front/right where concept is shattered
    sc = (rng.uniform(0.08, 0.22), rng.uniform(0.06, 0.18), rng.uniform(0.025, 0.075))
    pz = 0.05 if r > 0.65 else 0.13
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(px, py, pz))
    o = bpy.context.active_object; o.name = f"AxiomRuin_Slab_{i}"
    o.scale = sc
    o.rotation_euler = Euler((rng.uniform(-0.35, 0.35), rng.uniform(-0.35, 0.35), rng.uniform(0, 3.14)), 'XYZ')
    o.data.materials.append(M_OBS if i % 3 == 0 else (M_SLAB if i % 3 == 1 else M_ASH))

# Twisted rebar/conduit spikes on the 3 broken pylon stubs
for idx, ang_deg in enumerate((0, 120, 240)):
    a = math.radians(ang_deg)
    bx, by = 0.68 * math.cos(a), 0.68 * math.sin(a)
    for k in range(5):
        sx = bx + rng.uniform(-0.08, 0.08)
        sy = by + rng.uniform(-0.08, 0.08)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, sy, 0.44))
        sp = bpy.context.active_object; sp.name = f"AxiomStubSpike_{idx}_{k}"
        sp.scale = (0.014, 0.014, rng.uniform(0.10, 0.22))
        sp.rotation_euler = Euler((rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4), 0), 'XYZ')
        sp.data.materials.append(M_GOLD if k == 0 else M_OBS)

# Subtle glowing cyan energy cracks in the shattered floor
for i in range(6):
    ang = rng.uniform(-1.6, 1.2)
    r = rng.uniform(0.28, 0.62)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(r*math.cos(ang), r*math.sin(ang), 0.145))
    cr = bpy.context.active_object; cr.name = f"AxiomCrack_{i}"
    cr.scale = (rng.uniform(0.06, 0.14), 0.014, 0.012)
    cr.rotation_euler = Euler((0, 0, rng.uniform(0, 3.14)), 'XYZ')
    cr.data.materials.append(M_CRACK)

ground_and_export(OUT_GLB, max_tris=35000)
