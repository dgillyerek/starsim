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

targets = [o for o in bpy.data.objects if o.type == 'MESH' and o.name in ('Bombard_Hull', 'Sac')]
all_z_min = 1e9
deformed = {}
for obj in targets:
    me = obj.data
    mw = np.array(obj.matrix_world, dtype=np.float64)
    co = np.empty((len(me.vertices), 3), dtype=np.float64)
    me.vertices.foreach_get("co", co.ravel())
    w = (co @ mw[:3, :3].T) + mw[:3, 3]
    x, y, z = w[:, 0].copy(), w[:, 1].copy(), w[:, 2].copy()

    if obj.name == 'Bombard_Hull':
        # 1. Gentle underbelly lift (clears front green without carving red arch in side/back)
        belly_w = (1.0 - smoothstep(0.65, 1.25, np.abs(y))) * smoothstep(0.05, 0.22, z) * (1.0 - smoothstep(0.55, 0.88, z))
        z += belly_w * 0.065

        # 2. Subtle front nose / rear tail taper strictly inside existing bbox (preserves top_down & side alignment)
        nose_w = smoothstep(0.90, 1.65, x) * smoothstep(0.50, 1.10, z) * (1.0 - smoothstep(0.55, 1.05, np.abs(y)))
        tail_w = smoothstep(-0.90, -1.65, x) * smoothstep(0.75, 1.30, z) * (1.0 - smoothstep(0.55, 1.05, np.abs(y)))
        x += nose_w * 0.08 - tail_w * 0.08

    all_z_min = min(all_z_min, float(z.min()))
    deformed[obj.name] = (np.stack([x, y, z], axis=-1), mw)

for obj in targets:
    w_new, mw = deformed[obj.name]
    w_new[:, 2] -= all_z_min
    mwi = np.linalg.inv(mw)
    co_new = (w_new - mw[:3, 3]) @ mwi[:3, :3].T
    obj.data.vertices.foreach_set("co", co_new.ravel())
    obj.data.update()

# Rich radial orchid-magenta Bombard_PlasmaSac (fixes blown-out white blob in top view!)
tex_dir = "/tmp/bombard_v6_tex"
os.makedirs(tex_dir, exist_ok=True)
S = 512
yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / S
rr = np.hypot((xx - 0.5) * 2.0, (yy - 0.5) * 2.0)
core = np.clip(1.0 - rr * 0.92, 0.0, 1.0)
r = np.clip(72 + 183 * (core ** 0.75), 50, 255)
g = np.clip(22 + 168 * (core ** 1.65), 18, 220)
b = np.clip(68 + 178 * (core ** 0.85), 55, 248)
sac_path = os.path.join(tex_dir, "bombard_sac_v3.png")
Image.fromarray(np.stack([r, g, b], axis=-1).astype(np.uint8)).save(sac_path)

sac_mat = bpy.data.materials.get("Bombard_PlasmaSac")
if sac_mat and sac_mat.use_nodes:
    nt = sac_mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.25
    bsdf.inputs["Emission Strength"].default_value = 1.05
    tex = nt.nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.load(sac_path, check_existing=True)
    img.colorspace_settings.name = 'sRGB'
    img.pack()
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

sac_obj = bpy.data.objects.get("Sac")
if sac_obj:
    me = sac_obj.data
    if not me.uv_layers: me.uv_layers.new(name="UVMap")
    uv_layer = me.uv_layers.active.data
    xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]
    cx, cy = 0.5*(min(xs)+max(xs)), 0.5*(min(ys)+max(ys))
    rx, ry = max(0.5*(max(xs)-min(xs)), 1e-4), max(0.5*(max(ys)-min(ys)), 1e-4)
    for poly in me.polygons:
        for li in poly.loop_indices:
            v = me.vertices[me.loops[li].vertex_index]
            uv_layer[li].uv = (0.5 + 0.48*(v.co.x - cx)/rx, 0.5 + 0.48*(v.co.y - cy)/ry)

alb_img = next((im for im in bpy.data.images if "base" in im.name.lower()), None)
if alb_img:
    W, H = alb_img.size
    px = np.empty(W * H * 4, dtype=np.float32)
    alb_img.pixels.foreach_get(px)
    rgb = px.reshape(H, W, 4)[::-1, :, :3]
    p = os.path.join(tex_dir, "bombard_base_v3.jpg")
    Image.fromarray((np.clip(rgb, 0.0, 1.0) * 255).astype(np.uint8)).save(p, quality=92)
    alb_img.filepath = p
    alb_img.reload()
    alb_img.pack()

os.makedirs(os.path.dirname(out_glb), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=out_glb, export_format='GLB', export_animations=True, export_yup=True, export_image_format='AUTO')
print("EXPORTED BOMBARD V6:", out_glb, os.path.getsize(out_glb))
