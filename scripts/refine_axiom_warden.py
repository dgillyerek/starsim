import bpy, math, os, sys
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb = argv[0], argv[1]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)

# 1. Flatten the overly tall central geodesic dome (Dome_Core, Dome_GeodesicRibs, Dome_OuterAuraShell, Dome_OuterAuraWire)
# In concept, the dome sits snugly inside the hexagonal deck (~0.52x the height of current dome!)
z_base = 0.50
for obj in bpy.data.objects:
    if obj.type == "MESH" and obj.name.startswith("Dome_"):
        me = obj.data
        cos = np.array([v.co for v in me.vertices], dtype=np.float64)
        # Flatten Z above z_base by 0.52x; also slightly reduce outer aura shell XY radius so it hugs the dome
        scale_z = 0.48 if "Aura" in obj.name else 0.54
        scale_xy = 0.90 if "Aura" in obj.name else 0.96
        above = np.maximum(0.0, cos[:, 2] - z_base)
        cos[:, 2] = np.where(cos[:, 2] > z_base, z_base + above * scale_z, cos[:, 2])
        cos[:, 0] *= scale_xy
        cos[:, 1] *= scale_xy
        for i, v in enumerate(me.vertices):
            v.co = (cos[i, 0], cos[i, 1], cos[i, 2])
        me.update()
        print(f"Flattened {obj.name}: new z_max={cos[:, 2].max():.3f}")

# 2. Polish dome & emissive materials for richer electric-cyan (less washed-out white)
for mat in bpy.data.materials:
    if not mat.use_nodes: continue
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not bsdf: continue
    if mat.name == "Mat_DomeCore":
        bsdf.inputs["Emission Strength"].default_value = 1.15
    elif mat.name == "Mat_DomeRibs":
        bsdf.inputs["Base Color"].default_value = (0.35, 0.85, 1.0, 1.0)
        bsdf.inputs["Emission Color"].default_value = (0.28, 0.82, 1.0, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 1.10
    elif mat.name == "Mat_AuraWire":
        bsdf.inputs["Base Color"].default_value = (0.20, 0.78, 1.0, 1.0)
        bsdf.inputs["Emission Color"].default_value = (0.18, 0.76, 1.0, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 0.85

# Regrade dome_emissive image to richer electric cyan core
for img in list(bpy.data.images):
    if "dome_emissive" in img.name.lower():
        w, h = img.size[:]
        px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
        rgb = px[:, :, :3].copy()
        # Reduce white clipping -> deeper electric cyan-blue with bright icy center
        rgb[:, :, 0] = np.clip(rgb[:, :, 0] * 0.65, 0.0, 0.88)
        rgb[:, :, 1] = np.clip(rgb[:, :, 1] * 0.94, 0.0, 0.98)
        rgb[:, :, 2] = np.clip(rgb[:, :, 2] * 1.05, 0.0, 1.0)
        px[:, :, :3] = rgb
        img.pixels.foreach_set(px.ravel())
        img.pack()
        print("Regraded dome_emissive")

for act in bpy.data.actions:
    print(f"ANIM_CHECK {act.name}: frames {int(act.frame_range[0])}..{int(act.frame_range[1])}, fcurves={len(act.fcurves)}")

os.makedirs(os.path.dirname(out_glb), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', export_animations=True, export_yup=True, export_materials='EXPORT', export_image_format='JPEG', export_image_quality=90)
print("EXPORTED WARDEN:", out_glb, os.path.getsize(out_glb))
