import bpy, math, os, sys
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb = argv[0], argv[1]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)

# 1. Rest-pose silhouette refinement on Bombard_Hull (preserves armature, weights, animations, grounding)
hull = bpy.data.objects.get("Bombard_Hull")
me = hull.data
cos = np.array([v.co for v in me.vertices], dtype=np.float64)
z_min_orig = cos[:, 2].min()

x, y, z = cos[:, 0], cos[:, 1], cos[:, 2]

# Stretch front snout (+X) and rear tail (-X) to match concept Side & Top silhouette
w_front = np.clip((x - 0.75) / 1.25, 0.0, 1.0) ** 1.3 * np.clip((z - 0.50) / 0.80, 0.0, 1.0)
cos[:, 0] += 0.24 * w_front

w_rear = np.clip((-0.75 - x) / 1.25, 0.0, 1.0) ** 1.3 * np.clip((z - 0.80) / 0.80, 0.0, 1.0)
cos[:, 0] -= 0.20 * w_rear

# Slightly extend front & rear lower feet outward along X for cleaner side stance
w_feet = np.clip((0.85 - z) / 0.85, 0.0, 1.0) ** 1.2
cos[:, 0] *= (1.0 + 0.065 * w_feet)

# Slightly heighten the dorsal ridge spines around the mortar rim (z > 2.25)
w_spines = np.clip((z - 2.20) / 0.90, 0.0, 1.0) ** 1.4
cos[:, 2] += 0.10 * w_spines

# Re-ground strictly at z_min_orig
cos[:, 2] -= (cos[:, 2].min() - z_min_orig)
for i, v in enumerate(me.vertices):
    v.co = (cos[i, 0], cos[i, 1], cos[i, 2])
me.update()

# Slightly tighten Plasma Sac horizontally so it sits deeper inside the dorsal spine crown
sac = bpy.data.objects.get("Sac")
if sac and sac.type == "MESH":
    sc = np.array([v.co for v in sac.data.vertices], dtype=np.float64)
    cx, cy, cz = sc.mean(axis=0)
    sc[:, 0] = cx + (sc[:, 0] - cx) * 0.88
    sc[:, 1] = cy + (sc[:, 1] - cy) * 0.88
    for i, v in enumerate(sac.data.vertices):
        v.co = (sc[i, 0], sc[i, 1], sc[i, 2])
    sac.data.update()

# 2. PBR Albedo + Emissive regrade: deepen chitin contrast & wake up magenta seam/joint bioluminescence
base_rgb_small = None
for img in list(bpy.data.images):
    nm = img.name.lower()
    if "bombard_base" in nm:
        w, h = img.size[:]
        px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
        rgb = px[:, :, :3].copy()
        # Deepen pale purple-grey chitin into richer armored plum-charcoal with sharper crevices
        lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
        # Detect magenta/pink seam pixels in albedo (R > G*1.18 and B > G*1.12)
        pinkness = np.clip((rgb[:, :, 0] - rgb[:, :, 1]) * 3.5, 0.0, 1.0) * np.clip((rgb[:, :, 2] - rgb[:, :, 1]) * 3.0, 0.0, 1.0)
        # Keep pink seams vivid, deepen surrounding dark chitin
        dark_scale = 0.82 + 0.22 * np.clip((lum - 0.18) / 0.45, 0.0, 1.0)
        out = rgb * dark_scale[:, :, None]
        out[:, :, 0] = np.clip(out[:, :, 0] + pinkness * 0.14, 0.0, 1.0)
        out[:, :, 2] = np.clip(out[:, :, 2] + pinkness * 0.10, 0.0, 1.0)
        px[:, :, :3] = np.clip(out, 0.0, 1.0)
        img.pixels.foreach_set(px.ravel())
        img.pack()
        # Downsample pinkness mask to 1024 for emissive enhancement
        base_rgb_small = (rgb[::2, ::2, :], pinkness[::2, ::2])
        print("Regraded bombard albedo:", img.name)

for img in list(bpy.data.images):
    nm = img.name.lower()
    if "emissive" in nm:
        w, h = img.size[:]
        px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
        rgb = px[:, :, :3].copy()
        if base_rgb_small is not None and base_rgb_small[1].shape == (h, w):
            _, pink = base_rgb_small
            seam_glow = np.clip((pink - 0.18) / 0.35, 0.0, 1.0) ** 1.5
            rgb[:, :, 0] = np.clip(rgb[:, :, 0] * 1.15 + seam_glow * 0.58, 0.0, 1.0)
            rgb[:, :, 1] = np.clip(rgb[:, :, 1] * 0.85 + seam_glow * 0.10, 0.0, 1.0)
            rgb[:, :, 2] = np.clip(rgb[:, :, 2] * 1.15 + seam_glow * 0.48, 0.0, 1.0)
        px[:, :, :3] = rgb
        img.pixels.foreach_set(px.ravel())
        img.pack()
        print("Enhanced bombard emissive:", img.name)
    elif "bombard_sac" in nm:
        w, h = img.size[:]
        px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
        rgb = px[:, :, :3].copy()
        # Richer white-hot center + vivid magenta-violet outer rim
        lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
        rgb[:, :, 0] = np.clip(rgb[:, :, 0] * 1.05, 0.0, 1.0)
        rgb[:, :, 1] = np.clip(rgb[:, :, 1] * (0.65 + 0.35 * lum), 0.0, 1.0)
        rgb[:, :, 2] = np.clip(rgb[:, :, 2] * 1.02, 0.0, 1.0)
        px[:, :, :3] = rgb
        img.pixels.foreach_set(px.ravel())
        img.pack()

for act in bpy.data.actions:
    print(f"ANIM_CHECK {act.name}: frames {int(act.frame_range[0])}..{int(act.frame_range[1])}, fcurves={len(act.fcurves)}")

os.makedirs(os.path.dirname(out_glb), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', export_animations=True, export_yup=True, export_materials='EXPORT', export_image_format='JPEG', export_image_quality=90)
print("EXPORTED BOMBARD:", out_glb, os.path.getsize(out_glb))
