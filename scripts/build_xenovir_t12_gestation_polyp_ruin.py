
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
    if any(o.name.startswith(p) for p in ("gestation_sac_", "hanging_pod_", "floating_spores", "maw_saliva")):
        bpy.data.objects.remove(o, do_unlink=True)

for img in bpy.data.images:
    n = img.name.lower()
    if "albedo" in n:
        regrade_image(img, scale_rgb=(0.76, 0.70, 0.78), sat=0.52, gamma=1.10, noise_char=0.20, max_res=1024, seed=61)
    elif "emissive" in n:
        regrade_image(img, scale_rgb=(0.15, 0.22, 0.25), sat=0.75, gamma=1.35, max_res=1024, seed=62)
    else:
        regrade_image(img, max_res=1024)

# Raise roughness on dead chitin materials so it looks dry & matte instead of wet shiny black
for m in bpy.data.materials:
    if m.use_nodes:
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        if bsdf and not bsdf.inputs["Roughness"].is_linked:
            bsdf.inputs["Roughness"].default_value = 0.78

# Deflate & fracture dorsal spine arch (break only right-side flank, keep top arch silhouette!)
for name in ("chitin_spine_arch", "inner_rib_tendons", "spine_intervertebral_flesh"):
    o = bpy.data.objects.get(name)
    if not o: continue
    bm = bmesh.new(); bm.from_mesh(o.data)
    mw = o.matrix_world; mwi = mw.inverted()
    del_f = []
    for f in bm.faces:
        c = mw @ f.calc_center_median()
        if c.x > 0.44 and c.z > 0.68:
            del_f.append(f)
    if del_f:
        bmesh.ops.delete(bm, geom=del_f, context='FACES')
    for v in bm.verts:
        w = mw @ v.co
        w.z = w.z * 0.64 - 0.025 * math.sin(w.x * 7.0 + w.y * 5.0)
        if w.z < 0.02: w.z = 0.02
        v.co = mwi @ w
    bm.normal_update(); bm.to_mesh(o.data); bm.free(); o.data.update()

for name in ("central_carapace_hood", "maw_chin_tusks", "maw_chitin_brow", "maw_fangs", "maw_ribbed_throat", "right_chitin_cradle", "central_body_core"):
    o = bpy.data.objects.get(name)
    if o:
        o.scale = (1.0, 1.0, 0.84)
        o.location.z -= 0.03

M_DEAD = make_pbr_mat("Mat_XenoDeadChitin", (0.042, 0.032, 0.048), metallic=0.10, roughness=0.90)
M_MUD = make_pbr_mat("Mat_XenoRuinMud", (0.085, 0.075, 0.080), metallic=0.04, roughness=0.92)
M_DYING = make_pbr_mat("Mat_XenoDyingMyc", (0.08, 0.30, 0.35), metallic=0.0, roughness=0.45, emission=(0.08, 0.38, 0.44), emission_strength=0.60)

rng = random.Random(709)

# Compact rubble inside the hollow sac cavity only (NO oversized perimeter disc!)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.44, location=(-0.12, 0.0, 0.24))
husk = bpy.context.active_object; husk.name = "XenoRuin_DeflatedCavity"; husk.scale = (1.14, 0.92, 0.56)
for v in husk.data.vertices:
    w = 1.0 + 0.16 * math.sin(v.co.x * 18.0 + v.co.y * 14.0) * math.cos(v.co.z * 21.0)
    v.co.x *= w; v.co.y *= w
    if v.co.z > 0.05: v.co.z *= 0.85 - 0.18 * abs(math.sin(v.co.x * 11.0))
bpy.ops.object.shade_smooth(); husk.data.materials.append(M_DEAD)
for i in range(20):
    ang = (i / 20.0) * 2.0 * math.pi + rng.uniform(-0.12, 0.12)
    r = rng.uniform(0.08, 0.48)
    px = -0.08 + r * math.cos(ang) * 1.05
    py = r * math.sin(ang) * 0.85
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=rng.uniform(0.06, 0.14), location=(px, py, 0.10))
    sh = bpy.context.active_object; sh.name = f"XenoRuin_Debris_{i}"
    sh.scale = (rng.uniform(0.9, 1.5), rng.uniform(0.7, 1.2), rng.uniform(0.32, 0.62))
    sh.rotation_euler = Euler((rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(0, 3.14)), 'XYZ')
    bpy.ops.object.shade_smooth()
    sh.data.materials.append(M_DEAD if i % 2 == 0 else M_MUD)

ground_and_export(OUT_GLB, max_tris=35000)
