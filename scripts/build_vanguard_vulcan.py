import bpy, os, sys
import numpy as np
from PIL import Image

argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb = argv[0], argv[1]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
bpy.context.view_layer.update()

def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / max(e1 - e0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)

obj = bpy.data.objects.get("Vulcan_Hull")
if obj:
    me = obj.data
    mw = np.array(obj.matrix_world, dtype=np.float64)
    co = np.empty((len(me.vertices), 3), dtype=np.float64)
    me.vertices.foreach_get("co", co.ravel())
    w = (co @ mw[:3, :3].T) + mw[:3, 3]
    # Blender Z-up: x=fwd, y=left/right, z=up
    x, y, z = w[:, 0].copy(), w[:, 1].copy(), w[:, 2].copy()
    x_min, x_max = float(x.min()), float(x.max())
    z_max = float(z.max())

    # 1. Strictly interior underbelly lift (clears green belly slab in front, side, back without altering bbox!)
    belly_w = (1.0 - smoothstep(0.45, 0.85, np.abs(y))) * smoothstep(0.06, 0.20, z) * (1.0 - smoothstep(0.62, 0.92, z))
    z += belly_w * 0.14

    # 2. Lift drooping rear cannon breech (x < -0.25, z in [1.30, 2.25]) into barrel alignment (clamped to original bbox)
    breech_w = smoothstep(-0.20, -0.75, x) * smoothstep(1.30, 1.65, z) * (1.0 - smoothstep(2.10, 2.50, z))
    z = np.minimum(z + breech_w * 0.14, z_max)

    # 3. Gently push outer knee elbows outward in X (clamped strictly inside [x_min, x_max]) to fill red knee gaps in side view
    knee_w = smoothstep(0.65, 1.15, np.abs(y)) * smoothstep(0.30, 0.65, z) * (1.0 - smoothstep(1.05, 1.35, z))
    x = np.clip(x + knee_w * np.sign(x) * smoothstep(0.20, 0.70, np.abs(x)) * 0.10, x_min, x_max)

    # Exact Y-min == 0.0
    z -= float(z.min())

    w_new = np.stack([x, y, z], axis=-1)
    mwi = np.linalg.inv(mw)
    co_new = (w_new - mw[:3, 3]) @ mwi[:3, :3].T
    me.vertices.foreach_set("co", co_new.ravel())
    me.update()

# Subtle crisp warm ceramic regrade + clean JPEG packing
tex_dir = "/tmp/vulcan_v4_tex"
os.makedirs(tex_dir, exist_ok=True)
alb_img = next((im for im in bpy.data.images if "base" in im.name.lower() or "albedo" in im.name.lower()), None)
if alb_img:
    W, H = alb_img.size
    px = np.empty(W * H * 4, dtype=np.float32)
    alb_img.pixels.foreach_get(px)
    rgb = px.reshape(H, W, 4)[::-1, :, :3].copy()
    luma = 0.299*rgb[:,:,0] + 0.587*rgb[:,:,1] + 0.114*rgb[:,:,2]
    cer_w = smoothstep(0.35, 0.65, luma)
    lifted = np.clip(rgb * np.array([1.05, 1.04, 1.02])[None, None, :] + 0.01, 0.0, 1.0)
    rgb = rgb * (1.0 - cer_w[:,:,None]) + lifted * cer_w[:,:,None]
    p = os.path.join(tex_dir, "vulcan_base_v4.jpg")
    Image.fromarray((np.clip(rgb, 0.0, 1.0) * 255).astype(np.uint8)).save(p, quality=92)
    alb_img.filepath = p
    alb_img.reload()
    alb_img.pack()

os.makedirs(os.path.dirname(out_glb), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', export_animations=True, export_yup=True, export_image_format='AUTO')
print("EXPORTED VULCAN V4:", out_glb, os.path.getsize(out_glb))
