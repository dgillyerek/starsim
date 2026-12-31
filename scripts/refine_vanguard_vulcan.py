import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb = argv[0], argv[1]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)

hull = bpy.data.objects.get("Vulcan_Hull")
arm = bpy.data.objects.get("vanguard_vulcan")

# 1. Clean hard-surface cylindrical Cannon Barrel + Solid Rear Breech Drum (exact muzzle & breech bounds so zero Top-view overhang!)
mat_steel = bpy.data.materials.new("Vulcan_CannonSteel")
mat_steel.use_nodes = True
bsdf = mat_steel.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (0.20, 0.21, 0.22, 1.0)
bsdf.inputs["Metallic"].default_value = 0.74
bsdf.inputs["Roughness"].default_value = 0.38

mat_dark = bpy.data.materials.new("Vulcan_BreechDark")
mat_dark.use_nodes = True
bsdf2 = mat_dark.node_tree.nodes["Principled BSDF"]
bsdf2.inputs["Base Color"].default_value = (0.11, 0.12, 0.13, 1.0)
bsdf2.inputs["Metallic"].default_value = 0.65
bsdf2.inputs["Roughness"].default_value = 0.46

bm = bmesh.new()
p_rear = Vector((-0.78, 0.0, 1.84))
p_front = Vector((1.38, 0.0, 2.70))
axis = (p_front - p_rear).normalized()
q = Vector((0, 0, 1)).rotation_difference(axis).to_matrix().to_4x4()

def add_cyl(t_center, length, r1, r2, mat_idx=0, segs=24):
    res = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=length)
    pos = p_rear.lerp(p_front, t_center)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(pos) @ q, verts=res["verts"])
    for v in res["verts"]:
        for f in v.link_faces:
            f.material_index = mat_idx

# Solid rear breech drum (closes Back hollow cavity without extending past existing rear hull bound)
add_cyl(0.05, 0.38, 0.25, 0.25, mat_idx=0, segs=28)
add_cyl(-0.02, 0.08, 0.19, 0.23, mat_idx=1, segs=24)
# Heavy mid-barrel recoil jacket
add_cyl(0.55, 0.80, 0.156, 0.146, mat_idx=0, segs=24)
# Forward barrel tube & muzzle collar
add_cyl(0.84, 0.60, 0.124, 0.118, mat_idx=0, segs=24)
add_cyl(0.97, 0.11, 0.142, 0.138, mat_idx=1, segs=24)

gun_me = bpy.data.meshes.new("Vulcan_HardSurfaceGun_Mesh")
gun_me.materials.append(mat_steel)
gun_me.materials.append(mat_dark)
bm.normal_update(); bm.to_mesh(gun_me); bm.free()
gun_obj = bpy.data.objects.new("Vulcan_HardSurfaceGun", gun_me)
bpy.context.scene.collection.objects.link(gun_obj)
gun_obj.parent = arm
mod = gun_obj.modifiers.new("Armature", "ARMATURE")
mod.object = arm
vg_name = "Weapon" if "Weapon" in [g.name for g in hull.vertex_groups] else "Turret"
vg = gun_obj.vertex_groups.new(name=vg_name)
vg.add(list(range(len(gun_me.vertices))), 1.0, 'REPLACE')

# 2. PBR Albedo & Emissive polish
for img in list(bpy.data.images):
    nm = img.name.lower()
    if "vulcan_base" in nm:
        w, h = img.size[:]
        px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
        rgb = px[:, :, :3].copy()
        lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
        lo = np.clip((0.30 - lum) / 0.26, 0.0, 1.0)
        r = rgb[:, :, 0] * (1.01 - 0.08 * lo)
        g = rgb[:, :, 1] * (1.00 - 0.08 * lo)
        b = rgb[:, :, 2] * (0.97 - 0.07 * lo)
        px[:, :, :3] = np.clip(np.stack([r, g, b], axis=-1), 0.0, 0.94)
        img.pixels.foreach_set(px.ravel())
        img.pack()
    elif "emissive" in nm:
        w, h = img.size[:]
        px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
        rgb = px[:, :, :3].copy()
        rgb[:, :, 0] = np.clip(rgb[:, :, 0] * 1.40, 0.0, 1.0)
        rgb[:, :, 1] = np.clip(rgb[:, :, 1] * 1.15, 0.0, 1.0)
        rgb[:, :, 2] = np.clip(rgb[:, :, 2] * 0.65, 0.0, 1.0)
        px[:, :, :3] = rgb
        img.pixels.foreach_set(px.ravel())
        img.pack()

for act in bpy.data.actions:
    print(f"ANIM_CHECK {act.name}: frames {int(act.frame_range[0])}..{int(act.frame_range[1])}, fcurves={len(act.fcurves)}")

os.makedirs(os.path.dirname(out_glb), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', export_animations=True, export_yup=True, export_materials='EXPORT', export_image_format='JPEG', export_image_quality=90)
print("EXPORTED VULCAN V5:", out_glb, os.path.getsize(out_glb))
