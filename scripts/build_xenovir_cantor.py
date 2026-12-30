import bpy, os, sys, math
import numpy as np
from PIL import Image, ImageFilter

argv = sys.argv[sys.argv.index("--") + 1:]
in_glb, out_glb = argv[0], argv[1]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
bpy.context.view_layer.update()

mesh_objs = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.name == 'geometry_0']

# 1. Precision analytic silhouette refinement in glTF Y-up space (X=fwd, Y=up, Z=left-in-front-view)
# - Shift upper trunk/chest/head slightly toward +Z (screen-left in front view) to align trunk with concept
# - Gently tighten overly-wide right coil (-Z) & flatten overly-thick bottom coil (h < 0.22) in Y
# - Gently curve upper dorsal fin (X < -0.10, h > 0.50) toward -Z (screen-left in back view, screen-right in front view)
# - Keep exact Y-min == 0.0 grounding!
all_y = []
for obj in mesh_objs:
    me = obj.data
    if len(me.vertices) == 0: continue
    mw = np.array(obj.matrix_world, dtype=np.float64)
    co = np.empty((len(me.vertices), 3), dtype=np.float64)
    me.vertices.foreach_get("co", co.ravel())
    w_bl = (co @ mw[:3, :3].T) + mw[:3, 3]
    all_y.append(w_bl[:, 2])
y_min_orig = float(np.concatenate(all_y).min())
y_max_orig = float(np.concatenate(all_y).max())
H_total = max(y_max_orig - y_min_orig, 1e-4)

def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / max(edge1 - edge0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)

new_min_y = 1e9
deformed = {}
for obj in mesh_objs:
    me = obj.data
    n = len(me.vertices)
    if n == 0: continue
    mw = np.array(obj.matrix_world, dtype=np.float64)
    co = np.empty((n, 3), dtype=np.float64)
    me.vertices.foreach_get("co", co.ravel())
    w_bl = (co @ mw[:3, :3].T) + mw[:3, 3]
    # Convert to glTF Y-up: X=bl_x, Y=bl_z, Z=-bl_y
    x = w_bl[:, 0].copy()
    y = w_bl[:, 2].copy()
    z = -w_bl[:, 1].copy()
    h = (y - y_min_orig) / H_total

    # A) Gently flatten overly-thick bottom coil in side/front view (h < 0.24)
    coil_w = 1.0 - smoothstep(0.05, 0.28, h)
    y = y - coil_w * (y - y_min_orig) * 0.20

    # B) Shift ONLY upright trunk, chest & head (h > 0.18) toward +Z (screen-LEFT in front view, screen-RIGHT in back view)
    # without disturbing the outer coil tips so bbox stays centered!
    trunk_w = smoothstep(0.16, 0.36, h)
    z = z + trunk_w * 0.022

    # C) Gently pull back-facing dorsal fin toward -Z (left in back view) so fin sweeps left cleanly in back view
    fin_w = smoothstep(-0.12, -0.40, x) * smoothstep(0.50, 0.76, h)
    z = z + fin_w * 0.00

    # E) Slightly stretch head/neck forward (+X) to fill the front-left red nose/tongue tip in side view
    neck_w = smoothstep(0.62, 0.80, h) * smoothstep(0.0, 0.35, x)
    x = x + neck_w * 0.00

    w_gl_new = np.stack([x, y, z], axis=-1)
    new_min_y = min(new_min_y, float(y.min()))
    deformed[obj.name] = (w_gl_new, mw)

dy = 0.0 - new_min_y  # exact Y-min == 0.0
for obj in mesh_objs:
    if obj.name not in deformed: continue
    w_gl_new, mw = deformed[obj.name]
    w_gl_new[:, 1] += dy
    w_bl_new = np.stack([w_gl_new[:, 0], -w_gl_new[:, 2], w_gl_new[:, 1]], axis=-1)
    mwi = np.linalg.inv(mw)
    co_new = ((w_bl_new - mw[:3, 3]) @ mwi[:3, :3].T)
    obj.data.vertices.foreach_set("co", co_new.ravel())
    obj.data.update()

# 2. Build 3D-position-to-UV zone masks (chest ribcage, heart, dorsal fin)
UZ = 512
chest_mask_s = np.zeros((UZ, UZ), dtype=np.float32)
fin_mask_s   = np.zeros((UZ, UZ), dtype=np.float32)
heart_mask_s = np.zeros((UZ, UZ), dtype=np.float32)

main_obj = bpy.data.objects.get("geometry_0")
if main_obj and main_obj.data.uv_layers.active:
    me = main_obj.data
    uv_layer = me.uv_layers.active.data
    mw = np.array(main_obj.matrix_world, dtype=np.float64)
    verts_co = np.empty((len(me.vertices), 3), dtype=np.float64)
    me.vertices.foreach_get("co", verts_co.ravel())
    w_bl = (verts_co @ mw[:3, :3].T) + mw[:3, 3]
    z_min, z_max = float(w_bl[:, 2].min()), float(w_bl[:, 2].max())
    H = max(z_max - z_min, 1e-4)

    for poly in me.polygons:
        l_idx = poly.loop_indices
        v_idx = [me.loops[li].vertex_index for li in l_idx]
        p = w_bl[v_idx].mean(axis=0)
        h = (p[2] - z_min) / H
        uvs = np.array([uv_layer[li].uv[:] for li in l_idx], dtype=np.float32)
        u_px = np.clip((uvs[:, 0] * UZ).astype(np.int32), 0, UZ - 1)
        v_px = np.clip(((1.0 - uvs[:, 1]) * UZ).astype(np.int32), 0, UZ - 1)
        u0, u1 = max(0, int(u_px.min()) - 1), min(UZ, int(u_px.max()) + 2)
        v0, v1 = max(0, int(v_px.min()) - 1), min(UZ, int(v_px.max()) + 2)

        if p[0] > -0.05 and 0.49 <= h <= 0.72 and abs(p[1]) < 0.45:
            chest_mask_s[v0:v1, u0:u1] = 1.0
            if h < 0.57 and abs(p[1]) < 0.16:
                heart_mask_s[v0:v1, u0:u1] = 1.0
        if p[0] < -0.06 and 0.42 <= h <= 0.99 and abs(p[1]) < 0.35:
            fin_mask_s[v0:v1, u0:u1] = 1.0

def blur_mask(m, r=3.0):
    im = Image.fromarray(np.clip(m * 255.0, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=r))
    return np.clip(np.array(im, dtype=np.float32) / 255.0 * 1.35, 0.0, 1.0)

chest_mask_s = blur_mask(chest_mask_s, 3.0)
fin_mask_s   = blur_mask(fin_mask_s,   3.0)
heart_mask_s = blur_mask(heart_mask_s, 3.0)

def img_to_np(img):
    W, H = img.size
    px = np.empty(W * H * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    return px.reshape(H, W, 4)[::-1, :, :]

tex_dir = "/tmp/cantor_v7_tex"
os.makedirs(tex_dir, exist_ok=True)

alb_img = next((im for im in bpy.data.images if "albedo" in im.name.lower()), None)
emi_img = next((im for im in bpy.data.images if "emissive" in im.name.lower()), None)

if alb_img:
    W, H = alb_img.size
    cm = np.array(Image.fromarray((chest_mask_s * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR), dtype=np.float32) / 255.0
    fm = np.array(Image.fromarray((fin_mask_s * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR), dtype=np.float32) / 255.0
    hm = np.array(Image.fromarray((heart_mask_s * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR), dtype=np.float32) / 255.0

    alb = img_to_np(alb_img)
    rgb = alb[:, :, :3].copy()
    luma = 0.299*rgb[:,:,0] + 0.587*rgb[:,:,1] + 0.114*rgb[:,:,2]

    # A) Subtle charcoal-plum chitin lift (richer & darker than V2, matching concept's warm charcoal-violet!)
    lifted = np.power(np.clip(rgb, 1e-4, 1.0), 0.85)
    # Desaturate slightly toward charcoal-plum so it's not neon purple
    l_lift = 0.299*lifted[:,:,0] + 0.587*lifted[:,:,1] + 0.114*lifted[:,:,2]
    desat = lifted * 0.78 + l_lift[:,:,None] * 0.22
    chitin_w = np.clip(1.0 - np.maximum(cm, fm * 0.7), 0.0, 1.0)
    rgb_chitin = np.stack([
        desat[:,:,0] * 0.98 + 0.016,
        desat[:,:,1] * 0.92 + 0.012,
        desat[:,:,2] * 1.02 + 0.020,
    ], axis=-1)
    rgb = rgb * (1.0 - chitin_w[:,:,None]) + rgb_chitin * chitin_w[:,:,None]

    # B) Chest ribcage: cool cyan-teal glowing ribs + soft lavender heart
    magenta_score = np.clip((rgb[:,:,0] - rgb[:,:,1]) * 2.2, 0.0, 1.0) * cm
    cyan_target = np.stack([0.16 + 0.22 * luma, 0.76 + 0.18 * luma, 0.90 + 0.10 * luma], axis=-1)
    heart_target = np.stack([0.58 + 0.20 * luma, 0.44 + 0.22 * luma, 0.92 + 0.08 * luma], axis=-1)
    chest_target = cyan_target * (1.0 - hm[:,:,None]) + heart_target * hm[:,:,None]
    rgb = rgb * (1.0 - magenta_score[:,:,None] * 0.92) + chest_target * (magenta_score[:,:,None] * 0.92)

    # C) Dorsal fin: translucent pale ice-cyan / soft lavender membrane
    fin_bright = np.clip((luma - 0.15) / 0.35, 0.0, 1.0) * fm
    fin_target = np.stack([0.62 + 0.20 * luma, 0.80 + 0.14 * luma, 0.90 + 0.08 * luma], axis=-1)
    rgb = rgb * (1.0 - fin_bright[:,:,None] * 0.65) + fin_target * (fin_bright[:,:,None] * 0.65)

    alb[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    alb_path = os.path.join(tex_dir, "cantor_albedo_v3.jpg")
    Image.fromarray((alb[:,:,:3] * 255).astype(np.uint8)).save(alb_path, quality=92)
    alb_img.filepath = alb_path
    alb_img.reload()
    alb_img.pack()

    if emi_img:
        EW, EH = emi_img.size
        cm_e = np.array(Image.fromarray((chest_mask_s * 255).astype(np.uint8)).resize((EW, EH), Image.BILINEAR), dtype=np.float32) / 255.0
        hm_e = np.array(Image.fromarray((heart_mask_s * 255).astype(np.uint8)).resize((EW, EH), Image.BILINEAR), dtype=np.float32) / 255.0
        emi = img_to_np(emi_img)
        er = emi[:, :, :3].copy()
        eluma = np.maximum(er[:,:,0], np.maximum(er[:,:,1], er[:,:,2]))
        chest_e = np.stack([
            eluma * (0.20 * (1.0 - hm_e) + 0.62 * hm_e),
            eluma * (0.82 * (1.0 - hm_e) + 0.46 * hm_e),
            eluma * 0.96,
        ], axis=-1) * 0.68
        er = er * (1.0 - cm_e[:,:,None]) + chest_e * cm_e[:,:,None]
        fin_luma = np.array(Image.fromarray((fin_bright * 255).astype(np.uint8)).resize((EW, EH), Image.BILINEAR), dtype=np.float32) / 255.0
        fin_e = np.stack([fin_luma * 0.18, fin_luma * 0.26, fin_luma * 0.32], axis=-1)
        er = np.maximum(er, fin_e)
        emi_path = os.path.join(tex_dir, "cantor_emissive_v3.jpg")
        Image.fromarray((np.clip(er, 0.0, 1.0) * 255).astype(np.uint8)).save(emi_path, quality=90)
        emi_img.filepath = emi_path
        emi_img.reload()
        emi_img.pack()

for m in bpy.data.materials:
    if m.use_nodes:
        bsdf = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if bsdf and 'Emission Strength' in bsdf.inputs:
            bsdf.inputs['Emission Strength'].default_value = 0.80

os.makedirs(os.path.dirname(out_glb), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', export_animations=True, export_yup=True, export_image_format='AUTO')
print("EXPORTED CANTOR V7:", out_glb, os.path.getsize(out_glb))
