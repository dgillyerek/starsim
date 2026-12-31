import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb = argv[0], argv[1]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)

hull = bpy.data.objects.get("Argus_Hull")
ring = bpy.data.objects.get("Ring")
arm = bpy.data.objects.get("vanguard_argus")

# 1. Slim dorsal radar Ring cleanly inside the dish
if ring and ring.type == "MESH":
    me = ring.data
    cos = np.array([v.co for v in me.vertices], dtype=np.float64)
    cx, cy, cz = cos.mean(axis=0)
    cos[:, 0] = cx + (cos[:, 0] - cx) * 0.90
    cos[:, 1] = cy + (cos[:, 1] - cy) * 0.90
    cos[:, 2] = cz + (cos[:, 2] - cz) * 0.78
    for i, v in enumerate(me.vertices):
        v.co = (cos[i, 0], cos[i, 1], cos[i, 2])
    me.update()

# 2. Slight inner-leg stance widening (+2.5% Y on lower legs/ankles) to better match concept front/back silhouette
if hull and hull.type == "MESH":
    me = hull.data
    cos = np.array([v.co for v in me.vertices], dtype=np.float64)
    z_min_orig = cos[:, 2].min()
    # Slight forward stretch on lower feet toe tips (+X) to fill Side-view red foot tip
    w_toe = np.clip((0.18 - cos[:, 2]) / 0.14, 0.0, 1.0) * np.clip((cos[:, 0] - 0.02) / 0.15, 0.0, 1.0)
    cos[:, 0] += 0.032 * w_toe
    cos[:, 2] -= (cos[:, 2].min() - z_min_orig)
    for i, v in enumerate(me.vertices):
        v.co = (cos[i, 0], cos[i, 1], cos[i, 2])
    me.update()

# 3. Sleek dark-steel twin rotary Minigun barrel clusters tucked inside existing forearm X-bounds (no bbox shift!)
mat_gun = bpy.data.materials.new("Argus_MinigunSteel")
mat_gun.use_nodes = True
bsdf_g = mat_gun.node_tree.nodes["Principled BSDF"]
bsdf_g.inputs["Base Color"].default_value = (0.14, 0.15, 0.17, 1.0)
bsdf_g.inputs["Metallic"].default_value = 0.78
bsdf_g.inputs["Roughness"].default_value = 0.36

bm = bmesh.new()
rot_x = Matrix.Rotation(math.radians(90), 4, 'Y')
for sgn in (-1.0, 1.0):
    yc = sgn * 0.560
    zc = 1.035
    for k in range(6):
        ang = math.radians(k * 60.0)
        by = yc + 0.022 * math.cos(ang)
        bz = zc + 0.022 * math.sin(ang)
        res = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=8, radius1=0.008, radius2=0.008, depth=0.26)
        bmesh.ops.transform(bm, matrix=Matrix.Translation((0.52, by, bz)) @ rot_x, verts=res["verts"])
    for xc in (0.45, 0.62):
        res_c = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=0.034, radius2=0.034, depth=0.024)
        bmesh.ops.transform(bm, matrix=Matrix.Translation((xc, yc, zc)) @ rot_x, verts=res_c["verts"])

mg_me = bpy.data.meshes.new("Argus_Miniguns_Mesh")
mg_me.materials.append(mat_gun)
bm.normal_update(); bm.to_mesh(mg_me); bm.free()
mg_obj = bpy.data.objects.new("Argus_Miniguns", mg_me)
bpy.context.scene.collection.objects.link(mg_obj)
mg_obj.parent = arm
mod = mg_obj.modifiers.new("Armature", "ARMATURE")
mod.object = arm
vg = mg_obj.vertex_groups.new(name="UpperBody")
vg.add(list(range(len(mg_me.vertices))), 1.0, 'REPLACE')

# 4. Fix blinding pure-white Argus_RadarCyan torus -> sleek electric cyan
for mat in bpy.data.materials:
    if mat.name == "Argus_RadarCyan" and mat.use_nodes:
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (0.14, 0.74, 0.98, 1.0)
            bsdf.inputs["Emission Color"].default_value = (0.14, 0.74, 0.98, 1.0)
            bsdf.inputs["Emission Strength"].default_value = 1.05

# 5. Regrade albedo: warmer Vanguard off-white ceramic + tone down bright sky-blue shoulder smudges to navy-slate
for img in list(bpy.data.images):
    nm = img.name.lower()
    if "regraded_base" in nm:
        w, h = img.size[:]
        px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
        rgb = px[:, :, :3].copy()
        sky = np.clip((rgb[:, :, 2] - rgb[:, :, 0]) * 3.5, 0.0, 1.0) * np.clip((rgb[:, :, 1] - rgb[:, :, 0]) * 3.0, 0.0, 1.0)
        r = rgb[:, :, 0] * (1.02 - 0.35 * sky)
        g = rgb[:, :, 1] * (1.00 - 0.42 * sky)
        b = rgb[:, :, 2] * (0.96 - 0.30 * sky)
        px[:, :, :3] = np.clip(np.stack([r, g, b], axis=-1), 0.0, 0.94)
        img.pixels.foreach_set(px.ravel())
        img.pack()

os.makedirs(os.path.dirname(out_glb), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', export_animations=True, export_yup=True, export_materials='EXPORT', export_image_format='JPEG', export_image_quality=90)
print("EXPORTED ARGUS V5:", out_glb, os.path.getsize(out_glb))
