import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb = argv[0], argv[1]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)

hull = bpy.data.objects.get("Mite_Hull")
visor = bpy.data.objects.get("Mite_Visor")
arm = bpy.data.objects.get("axiom_mite")

# 1. Rest-pose proportion refinement: sleeker elongated carapace (+4.5% X, -3.5% Y) matching concept Top/Side/Front
z_min_orig = min(v.co.z for v in hull.data.vertices)
for obj in (hull, visor):
    if not obj or obj.type != "MESH": continue
    me = obj.data
    cos = np.array([v.co for v in me.vertices], dtype=np.float64)
    cos[:, 0] *= 1.045
    cos[:, 1] *= 0.965
    # Gently recess the old blocky white top crystal bump so our crisp faceted hexagonal gem sits cleanly
    if obj == hull:
        r_top = np.sqrt((cos[:, 0] + 0.02)**2 + cos[:, 1]**2)
        w_crys = np.clip((cos[:, 2] - 0.56) / 0.16, 0.0, 1.0) * np.clip((0.16 - r_top) / 0.08, 0.0, 1.0)
        cos[:, 2] -= 0.045 * w_crys
        cos[:, 2] -= (cos[:, 2].min() - z_min_orig)
    for i, v in enumerate(me.vertices):
        v.co = (cos[i, 0], cos[i, 1], cos[i, 2])
    me.update()

# 2. Add a crisp faceted icosahedral/hexagonal electric-cyan Dorsal Crystal + dark circular bezel ring (fixes Top view white square!)
mat_gem = bpy.data.materials.new("Mite_FacetedCrystal")
mat_gem.use_nodes = True
bsdf_g = mat_gem.node_tree.nodes["Principled BSDF"]
bsdf_g.inputs["Base Color"].default_value = (0.14, 0.76, 1.0, 1.0)
bsdf_g.inputs["Metallic"].default_value = 0.05
bsdf_g.inputs["Roughness"].default_value = 0.14
bsdf_g.inputs["Emission Color"].default_value = (0.16, 0.78, 1.0, 1.0)
bsdf_g.inputs["Emission Strength"].default_value = 1.15

mat_bezel = bpy.data.materials.new("Mite_CrystalBezel")
mat_bezel.use_nodes = True
bsdf_b = mat_bezel.node_tree.nodes["Principled BSDF"]
bsdf_b.inputs["Base Color"].default_value = (0.08, 0.10, 0.13, 1.0)
bsdf_b.inputs["Metallic"].default_value = 0.55
bsdf_b.inputs["Roughness"].default_value = 0.36

bm = bmesh.new()
# Faceted geodesic gem centered at (-0.01, 0.0, 0.62)
res_gem = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.115)
for v in res_gem["verts"]:
    v.co.z *= 1.18
    v.co += Vector((-0.01, 0.0, 0.615))
    for f in v.link_faces:
        f.material_index = 0
# Dark circular bezel ring around crystal base
segs = 24
r_in, r_out, z0, z1 = 0.108, 0.148, 0.565, 0.605
rings = []
for r, zc in [(r_in, z0), (r_out, z0), (r_out, z1), (r_in, z1)]:
    rings.append([bm.verts.new((-0.01 + r*math.cos(2*math.pi*i/segs), r*math.sin(2*math.pi*i/segs), zc)) for i in range(segs)])
for i in range(segs):
    i2 = (i+1) % segs
    for k in range(4):
        k2 = (k+1) % 4
        bm.faces.new((rings[k][i], rings[k][i2], rings[k2][i2], rings[k2][i])).material_index = 1

gem_me = bpy.data.meshes.new("Mite_DorsalCrystal_Mesh")
gem_me.materials.append(mat_gem)
gem_me.materials.append(mat_bezel)
bm.normal_update(); bm.to_mesh(gem_me); bm.free()
gem_obj = bpy.data.objects.new("Mite_DorsalCrystal", gem_me)
bpy.context.scene.collection.objects.link(gem_obj)
gem_obj.parent = arm
mod = gem_obj.modifiers.new("Armature", "ARMATURE")
mod.object = arm
vg = gem_obj.vertex_groups.new(name="Body")
vg.add(list(range(len(gem_me.vertices))), 1.0, 'REPLACE')

# 3. PBR Albedo & Emissive polish: deeper satin charcoal-obsidian, crisp antique gold trim, vivid electric cyan visor
for mat in bpy.data.materials:
    if mat.name == "Mite_CyanVisor" and mat.use_nodes:
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (0.16, 0.82, 1.0, 1.0)
            bsdf.inputs["Emission Color"].default_value = (0.16, 0.82, 1.0, 1.0)
            bsdf.inputs["Emission Strength"].default_value = 1.65

for img in list(bpy.data.images):
    nm = img.name.lower()
    if "base" in nm:
        w, h = img.size[:]
        px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
        rgb = px[:, :, :3].copy()
        lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
        # Detect gold trim (R > B * 1.18) vs dark obsidian armor
        is_gold = np.clip((rgb[:, :, 0] - rgb[:, :, 2]) * 4.0, 0.0, 1.0)
        is_cyan = np.clip((rgb[:, :, 2] - rgb[:, :, 0]) * 3.5, 0.0, 1.0) * np.clip((lum - 0.35) * 3.0, 0.0, 1.0)
        # Deepen grey-blue obsidian armor slightly toward rich concept charcoal-slate
        obs_mask = (1.0 - is_gold) * (1.0 - is_cyan)
        scale = 1.0 - 0.16 * obs_mask
        out = rgb * scale[:, :, None]
        # Slightly warm antique gold trim
        out[:, :, 0] = np.clip(out[:, :, 0] + 0.03 * is_gold, 0.0, 1.0)
        out[:, :, 1] = np.clip(out[:, :, 1] + 0.015 * is_gold, 0.0, 1.0)
        px[:, :, :3] = np.clip(out, 0.0, 0.96)
        img.pixels.foreach_set(px.ravel())
        img.pack()
        print("Regraded mite base:", img.name)

for act in bpy.data.actions:
    print(f"ANIM_CHECK {act.name}: frames {int(act.frame_range[0])}..{int(act.frame_range[1])}, fcurves={len(act.fcurves)}")

os.makedirs(os.path.dirname(out_glb), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', export_animations=True, export_yup=True, export_materials='EXPORT', export_image_format='JPEG', export_image_quality=90)
print("EXPORTED MITE:", out_glb, os.path.getsize(out_glb))
