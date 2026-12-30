import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Vector, Matrix

SRC_GLB = "/workspace/starsim-99/resource_resonance_crystal/candidates/trellis2_1536_s137.glb"
WORK_DIR = "/workspace/starsim-99/resource_resonance_crystal/work"
OUT_GLB = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else os.path.join(WORK_DIR, "crystal_v7.glb")
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
TEX_DIR = os.path.join(WORK_DIR, "tex_v7")
os.makedirs(TEX_DIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.render.threads_mode = 'FIXED'
bpy.context.scene.render.threads = 2

bpy.ops.import_scene.gltf(filepath=SRC_GLB)

meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
bpy.ops.object.select_all(action='DESELECT')
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
if len(meshes) > 1:
    bpy.ops.object.join()
obj = bpy.context.view_layer.objects.active
obj.parent = None
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

for o in list(bpy.context.scene.objects):
    if o != obj:
        bpy.data.objects.remove(o, do_unlink=True)

# Normalize: center X/Y (glTF X/Z), ground Z-min == 0 (glTF Y-min == 0), max horizontal extent = 2.0
verts_world = np.array([v.co[:] for v in obj.data.vertices], dtype=np.float64)
xmin, ymin, zmin = verts_world.min(axis=0)
xmax, ymax, zmax = verts_world.max(axis=0)
cx, cy = 0.5 * (xmin + xmax), 0.5 * (ymin + ymax)
scale = 2.0 / max(xmax - xmin, ymax - ymin)

# Vertical proportion match: TRELLIS.2 foreshortened the tall crystal spires slightly;
# gently restore vertical stature (1.17x Z) so crystals match the concept plate's exact H/W silhouette!
Z_STRETCH = 1.04
for v in obj.data.vertices:
    v.co.x = (v.co.x - cx) * scale
    v.co.y = (v.co.y - cy) * scale
    v.co.z = (v.co.z - zmin) * scale * Z_STRETCH
obj.data.update()

tri_count = sum(len(p.vertices) - 2 for p in obj.data.polygons)
if tri_count > 60000:
    dec = obj.modifiers.new("Decimate", 'DECIMATE')
    dec.ratio = 58000.0 / tri_count
    dec.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier="Decimate")

mat = obj.data.materials[0]
nt = mat.node_tree
base_img = None
mr_img = None
for n in nt.nodes:
    if n.type == 'TEX_IMAGE' and n.image:
        for out in n.outputs:
            for link in out.links:
                if link.to_node.type == 'BSDF_PRINCIPLED' and link.to_socket.name == 'Base Color':
                    base_img = n.image
                elif link.to_node.type == 'SEPARATE_COLOR' or link.to_socket.name in ('Roughness', 'Metallic'):
                    mr_img = n.image
assert base_img is not None

W, H = base_img.size[0], base_img.size[1]
albedo = np.array(base_img.pixels[:], dtype=np.float32).reshape(H, W, 4)[:, :, :3]
mr = np.array(mr_img.pixels[:], dtype=np.float32).reshape(H, W, 4) if mr_img is not None else np.ones((H, W, 4), dtype=np.float32) * 0.5

# Smooth bilinear-upsampled 3D position map
uv_layer = obj.data.uv_layers.active.data
S = 256
pos_sum = np.zeros((S, S, 3), dtype=np.float32)
pos_cnt = np.zeros((S, S), dtype=np.float32)
mesh = obj.data
for poly in mesh.polygons:
    for li in poly.loop_indices:
        vi = mesh.loops[li].vertex_index
        uv = uv_layer[li].uv
        co = mesh.vertices[vi].co
        px = int(np.clip(uv.x * (S - 1), 0, S - 1))
        py = int(np.clip(uv.y * (S - 1), 0, S - 1))
        pos_sum[py, px] += (co.x, co.y, co.z)
        pos_cnt[py, px] += 1.0

pos_map = np.zeros((S, S, 3), dtype=np.float32)
valid = pos_cnt > 0
pos_map[valid] = pos_sum[valid] / pos_cnt[valid, None]
for _ in range(14):
    if valid.all(): break
    acc = np.zeros_like(pos_map)
    cnt = np.zeros((S, S), dtype=np.float32)
    for dy, dx in [(-1,0),(1,0),(0,-1),(0,1),(-1,-1),(1,1),(-1,1),(1,-1)]:
        sv = np.roll(np.roll(valid, dy, axis=0), dx, axis=1)
        sp = np.roll(np.roll(pos_map, dy, axis=0), dx, axis=1)
        acc += sp * sv[:, :, None]
        cnt += sv
    fill = (~valid) & (cnt > 0)
    pos_map[fill] = acc[fill] / cnt[fill, None]
    valid = valid | fill

for _ in range(2):
    pos_map = (pos_map + np.roll(pos_map, 1, 0) + np.roll(pos_map, -1, 0) + np.roll(pos_map, 1, 1) + np.roll(pos_map, -1, 1)) * 0.2

gy = np.linspace(0, S - 1, H, dtype=np.float32)
gx = np.linspace(0, S - 1, W, dtype=np.float32)
y0 = np.floor(gy).astype(np.int32); y1 = np.minimum(y0 + 1, S - 1); wy = (gy - y0)[:, None, None]
x0 = np.floor(gx).astype(np.int32); x1 = np.minimum(x0 + 1, S - 1); wx = (gx - x0)[None, :, None]
pos_hi = ((pos_map[y0[:, None], x0[None, :]] * (1 - wx) + pos_map[y0[:, None], x1[None, :]] * wx) * (1 - wy) +
          (pos_map[y1[:, None], x0[None, :]] * (1 - wx) + pos_map[y1[:, None], x1[None, :]] * wx) * wy)
px3, py3, pz3 = pos_hi[:, :, 0], pos_hi[:, :, 1], pos_hi[:, :, 2]
r_horiz = np.sqrt(px3**2 + py3**2)
pz_unscaled = pz3 / Z_STRETCH

R, G, B = albedo[:, :, 0], albedo[:, :, 1], albedo[:, :, 2]
mx = np.maximum(np.maximum(R, G), B)
mn = np.minimum(np.minimum(R, G), B)
sat = (mx - mn) / np.maximum(mx, 1e-4)
luma = 0.299 * R + 0.587 * G + 0.114 * B

purple_diff = (R + B) * 0.5 - G
purple_mask = np.clip((purple_diff - 0.025) * 9.0, 0.0, 1.0) * np.clip((sat - 0.14) * 5.0, 0.0, 1.0)
high_mask = np.clip((pz_unscaled - 0.68) / 0.10, 0.0, 1.0)
crystal_mask = np.clip(np.maximum(purple_mask, high_mask), 0.0, 1.0)

# Central energy crater
crater_mask = np.clip(np.exp(-((r_horiz / 0.14) ** 2)) * np.exp(-(((pz_unscaled - 0.50) / 0.09) ** 2)) * 1.35, 0.0, 1.0)

# Glowing basalt fissures radiating down central mound
crack_zone = np.clip((0.58 - r_horiz) / 0.36, 0.0, 1.0) * np.clip((pz_unscaled - 0.10) / 0.18, 0.0, 1.0) * (1.0 - crystal_mask * 0.75)
crack_mask = np.clip(crack_zone * np.clip((purple_diff - 0.008) * 18.0, 0.0, 1.0), 0.0, 1.0)

# 1. Albedo
c_val = np.power(np.clip(luma * 1.55 + 0.06, 0.0, 1.0), 0.88)
c_R = np.clip(c_val * 0.88 + 0.08, 0.0, 1.0)
c_G = np.clip(np.power(c_val, 2.2) * 0.52 + 0.02, 0.0, 1.0)
c_B = np.clip(c_val * 0.94 + 0.12, 0.0, 1.0)
edge_hi = np.clip((luma - 0.40) / 0.32, 0.0, 1.0)
c_R = np.clip(c_R + edge_hi * 0.25, 0.0, 1.0)
c_G = np.clip(c_G + edge_hi * 0.40, 0.0, 1.0)
c_B = np.clip(c_B + edge_hi * 0.26, 0.0, 1.0)

rock_gray = luma[:, :, None]
rock_alb = np.clip(albedo * 0.78 + rock_gray * 0.22, 0.0, 1.0)
rock_alb = np.clip((rock_alb - 0.18) * 1.15 + 0.18, 0.02, 0.95)

new_albedo = np.empty_like(albedo)
new_albedo[:, :, 0] = rock_alb[:, :, 0] * (1.0 - crystal_mask) + c_R * crystal_mask
new_albedo[:, :, 1] = rock_alb[:, :, 1] * (1.0 - crystal_mask) + c_G * crystal_mask
new_albedo[:, :, 2] = rock_alb[:, :, 2] * (1.0 - crystal_mask) + c_B * crystal_mask

new_albedo[:, :, 0] = np.clip(new_albedo[:, :, 0] * (1.0 - crater_mask * 0.8) + 1.00 * crater_mask * 0.8, 0.0, 1.0)
new_albedo[:, :, 1] = np.clip(new_albedo[:, :, 1] * (1.0 - crater_mask * 0.8) + 0.72 * crater_mask * 0.8, 0.0, 1.0)
new_albedo[:, :, 2] = np.clip(new_albedo[:, :, 2] * (1.0 - crater_mask * 0.8) + 0.98 * crater_mask * 0.8, 0.0, 1.0)

# 2. Emissive
emissive = np.zeros((H, W, 3), dtype=np.float32)
base_grad = np.clip(1.0 - np.maximum(pz_unscaled - 0.62, 0.0) / 0.78, 0.25, 1.0)
em_c = crystal_mask * (0.24 + 0.42 * c_val) * base_grad
emissive[:, :, 0] += em_c * 0.88
emissive[:, :, 1] += em_c * (0.10 + 0.30 * np.power(c_val, 1.8))
emissive[:, :, 2] += em_c * 0.86

emissive[:, :, 0] += crater_mask * 1.15
emissive[:, :, 1] += crater_mask * 0.72
emissive[:, :, 2] += crater_mask * 1.10

emissive[:, :, 0] += crack_mask * 0.90
emissive[:, :, 1] += crack_mask * 0.16
emissive[:, :, 2] += crack_mask * 0.95
emissive = np.clip(emissive, 0.0, 1.0)

# 3. ORM
orig_rough = mr[:, :, 1]
rough = (0.86 + (orig_rough - 0.5) * 0.14) * (1.0 - crystal_mask) + (0.18 + (orig_rough - 0.5) * 0.10) * crystal_mask
rough = np.clip(rough, 0.12, 0.96)
metal = 0.04 * (1.0 - crystal_mask) + 0.05 * crystal_mask
ao = np.clip(0.55 + luma * 0.55, 0.35, 1.0)

# 4. Normal map
gray = 0.299 * new_albedo[:, :, 0] + 0.587 * new_albedo[:, :, 1] + 0.114 * new_albedo[:, :, 2]
dx = np.roll(gray, -1, axis=1) - np.roll(gray, 1, axis=1)
dy = np.roll(gray, -1, axis=0) - np.roll(gray, 1, axis=0)
strength = 2.2 * (1.0 - crystal_mask * 0.55)
nx, ny, nz = -dx * strength, -dy * strength, np.ones_like(gray)
nlen = np.sqrt(nx*nx + ny*ny + nz*nz)
norm_rgb = np.stack([0.5 + 0.5*(nx/nlen), 0.5 + 0.5*(ny/nlen), 0.5 + 0.5*(nz/nlen)], axis=-1)

def save_img(arr_rgb, name, is_srgb=True):
    path = os.path.join(TEX_DIR, name)
    im = bpy.data.images.new(name, width=W, height=H, alpha=False)
    im.colorspace_settings.name = 'sRGB' if is_srgb else 'Non-Color'
    rgba = np.ones((H, W, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(arr_rgb, 0.0, 1.0)
    im.pixels.foreach_set(rgba.ravel())
    im.filepath_raw = path
    im.file_format = 'PNG'
    im.save()
    return im

im_alb = save_img(new_albedo, "albedo.png", True)
im_em  = save_img(emissive, "emissive.png", True)
im_orm = save_img(np.stack([ao, rough, metal], axis=-1), "orm.png", False)
im_nrm = save_img(norm_rgb, "normal.png", False)

new_mat = bpy.data.materials.new("resource_resonance_crystal_PBR")
new_mat.use_nodes = True
nt = new_mat.node_tree
nt.nodes.clear()
out_n = nt.nodes.new("ShaderNodeOutputMaterial")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

t_alb = nt.nodes.new("ShaderNodeTexImage"); t_alb.image = im_alb
t_orm = nt.nodes.new("ShaderNodeTexImage"); t_orm.image = im_orm
t_nrm = nt.nodes.new("ShaderNodeTexImage"); t_nrm.image = im_nrm
t_em  = nt.nodes.new("ShaderNodeTexImage"); t_em.image = im_em

sep = nt.nodes.new("ShaderNodeSeparateColor")
nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])
nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

nmap = nt.nodes.new("ShaderNodeNormalMap")
nmap.inputs["Strength"].default_value = 0.65
nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
bsdf.inputs["Emission Strength"].default_value = 1.15

obj.data.materials.clear()
obj.data.materials.append(new_mat)

# Lightning arcs scaled cleanly to Z_STRETCH
bolt_mat = bpy.data.materials.new("Resonance_Lightning_Emissive")
bolt_mat.use_nodes = True
bbsdf = bolt_mat.node_tree.nodes["Principled BSDF"]
bbsdf.inputs["Base Color"].default_value = (1.0, 0.90, 1.0, 1.0)
bbsdf.inputs["Emission Color"].default_value = (1.0, 0.78, 1.0, 1.0)
bbsdf.inputs["Emission Strength"].default_value = 3.2
bbsdf.inputs["Roughness"].default_value = 0.2

rng = np.random.default_rng(137)
bm = bmesh.new()
bolt_specs = [
    ((-0.09, -0.04, 0.53 * Z_STRETCH), (-0.11, -0.02, 0.76 * Z_STRETCH), 0.0055),
    (( 0.09, -0.03, 0.52 * Z_STRETCH), ( 0.11, -0.01, 0.75 * Z_STRETCH), 0.0055),
    ((-0.03, -0.08, 0.52 * Z_STRETCH), (-0.04, -0.05, 0.73 * Z_STRETCH), 0.0065),
    (( 0.04, -0.07, 0.52 * Z_STRETCH), ( 0.05, -0.04, 0.74 * Z_STRETCH), 0.0055),
    (( 0.00,  0.07, 0.53 * Z_STRETCH), ( 0.01,  0.05, 0.75 * Z_STRETCH), 0.0050),
    ((-0.07,  0.05, 0.53 * Z_STRETCH), (-0.08,  0.03, 0.74 * Z_STRETCH), 0.0050),
]
for p0, p1, rad in bolt_specs:
    v0 = Vector(p0); v1 = Vector(p1)
    segs = 9
    pts = [v0.lerp(v1, i / segs) + (Vector((rng.uniform(-0.024, 0.024), rng.uniform(-0.024, 0.024), rng.uniform(-0.008, 0.008))) if 0 < i < segs else Vector()) for i in range(segs + 1)]
    rings = []
    for i, p in enumerate(pts):
        tang = (pts[min(i+1, len(pts)-1)] - pts[max(i-1, 0)]).normalized()
        up = Vector((0, 0, 1)) if abs(tang.z) < 0.9 else Vector((1, 0, 0))
        u = tang.cross(up).normalized()
        w = tang.cross(u).normalized()
        r_i = rad * (1.15 - 0.35 * (i / segs))
        rings.append([bm.verts.new(p + (u * math.cos(a) + w * math.sin(a)) * r_i) for a in [k * 2 * math.pi / 5 for k in range(5)]])
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i+1]
        for k in range(5):
            bm.faces.new((r0[k], r0[(k+1)%5], r1[(k+1)%5], r1[k]))

bolt_mesh = bpy.data.meshes.new("Resonance_Lightning_Mesh")
bm.to_mesh(bolt_mesh)
bm.free()
bolt_obj = bpy.data.objects.new("Resonance_Lightning", bolt_mesh)
bolt_obj.data.materials.append(bolt_mat)
bpy.context.collection.objects.link(bolt_obj)

bpy.ops.object.select_all(action='DESELECT')
obj.select_set(True)
bolt_obj.select_set(True)
bpy.context.view_layer.objects.active = obj
bpy.ops.object.join()
obj.name = "resource_resonance_crystal"
obj.data.name = "resource_resonance_crystal"

bpy.ops.export_scene.gltf(
    filepath=OUT_GLB, export_format='GLB', use_selection=False,
    export_yup=True, export_apply=True, export_materials='EXPORT',
    export_image_format='JPEG', export_jpeg_quality=92,
)
print(f"[crystal] Exported {OUT_GLB} ({os.path.getsize(OUT_GLB):,} bytes)")
