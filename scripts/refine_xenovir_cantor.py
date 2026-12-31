import bpy, math, os, sys
import numpy as np
from PIL import Image

argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb = argv[0], argv[1]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)

# 1. Subtle rest-pose silhouette refinement on geometry_0 (preserves armature, bone weights, animations, grounding)
obj = bpy.data.objects.get("geometry_0")
me = obj.data
verts = me.vertices
cos = np.array([v.co for v in verts], dtype=np.float64)
z_min_orig = cos[:, 2].min()
z_max_orig = cos[:, 2].max()

# Smooth FFD-style adjustments matching concept turnaround:
# - Upper dorsal fin (z > 1.45, x < 0.15): expand slightly rearward (-X) and upward (+Z) to match concept crest sweep
z = cos[:, 2]
x = cos[:, 0]
y = cos[:, 1]

w_fin = np.clip((z - 1.35) / 0.85, 0.0, 1.0) ** 1.4 * np.clip((0.18 - x) / 0.55, 0.0, 1.0)
cos[:, 0] -= 0.065 * w_fin
cos[:, 2] += 0.045 * w_fin * np.clip((z - 1.75) / 0.65, 0.0, 1.0)

# - Upper head/neck front curve (z in 1.5..2.3, x > 0.15): slight forward extension (+X) for sharper serpent snout
w_snout = np.exp(-((z - 1.92) / 0.32) ** 2) * np.clip((x - 0.10) / 0.45, 0.0, 1.0)
cos[:, 0] += 0.040 * w_snout

# - Lower coiled base (z < 0.55): slightly wider/fuller coil to match concept base spread
w_base = np.clip((0.55 - z) / 0.55, 0.0, 1.0) ** 1.5
cx_b, cy_b = -0.05, -0.25
cos[:, 0] = cx_b + (cos[:, 0] - cx_b) * (1.0 + 0.045 * w_base)
cos[:, 1] = cy_b + (cos[:, 1] - cy_b) * (1.0 + 0.045 * w_base)

# Re-ground strictly at original z_min_orig (0.0)
cos[:, 2] -= (cos[:, 2].min() - z_min_orig)
for i, v in enumerate(verts):
    v.co = (cos[i, 0], cos[i, 1], cos[i, 2])
me.update()

# 2. PBR Albedo & Emissive color regrade directly from concept turnaround palette
tmp_dir = "/tmp/cantor_refine3"
os.makedirs(tmp_dir, exist_ok=True)

for img in list(bpy.data.images):
    nm = img.name.lower()
    if "albedo" in nm:
        w, h = img.size[:]
        px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
        rgb = px[:, :, :3].copy()
        lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]

        # Bright fin / rib / ridge pixels: shift stark blue-white -> concept rose-violet translucent membrane
        hi = np.clip((lum - 0.42) / 0.42, 0.0, 1.0)
        # Mid/dark chitin pixels: deepen into rich muted plum-charcoal (#362c3c)
        lo = 1.0 - hi

        r = rgb[:, :, 0] * (lo * 0.86 + hi * 0.96) + hi * 0.04
        g = rgb[:, :, 1] * (lo * 0.74 + hi * 0.74)
        b = rgb[:, :, 2] * (lo * 0.90 + hi * 0.92) + hi * 0.02

        # Slight contrast S-curve on dark chitin for crisper segment crevices
        out = np.stack([r, g, b], axis=-1)
        out = np.clip((out - 0.02) * 1.06, 0.0, 0.92)
        px[:, :, :3] = out
        img.pixels.foreach_set(px.ravel())
        img.pack()
        print("Regraded albedo:", img.name)

    elif "emissive" in nm:
        w, h = img.size[:]
        px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
        rgb = px[:, :, :3].copy()
        lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
        # Shift overly cyan/white emissive toward concept magenta-violet chest glow + soft cyan rim
        # Suppress faint noisy emissive (< 0.12) that washed out dorsal ridge
        mask = np.clip((lum - 0.10) / 0.25, 0.0, 1.0)
        r = np.clip(rgb[:, :, 0] * 1.25 + rgb[:, :, 2] * 0.28, 0.0, 1.0) * mask
        g = np.clip(rgb[:, :, 1] * 0.62, 0.0, 1.0) * mask
        b = np.clip(rgb[:, :, 2] * 1.05, 0.0, 1.0) * mask
        px[:, :, :3] = np.stack([r, g, b], axis=-1)
        img.pixels.foreach_set(px.ravel())
        img.pack()
        print("Regraded emissive:", img.name)

for mat in bpy.data.materials:
    if mat.use_nodes:
        for n in mat.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED":
                n.inputs["Emission Strength"].default_value = 0.95

# Verify animations
for act in bpy.data.actions:
    print(f"ANIM_CHECK {act.name}: frames {int(act.frame_range[0])}..{int(act.frame_range[1])}, fcurves={len(act.fcurves)}")

os.makedirs(os.path.dirname(out_glb), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', export_animations=True, export_yup=True, export_materials='EXPORT', export_image_format='JPEG', export_image_quality=90)
print("EXPORTED CANTOR:", out_glb, os.path.getsize(out_glb))
