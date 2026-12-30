import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Vector, Matrix

SRC_GLB = "/workspace/starsim-99/vanguard_supply_depot/candidates/trellis2_1024_s42.glb"
WORK_DIR = "/workspace/starsim-99/vanguard_supply_depot/work"
OUT_GLB = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else os.path.join(WORK_DIR, "depot_v7.glb")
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

# Rotate +90 deg around Blender Z so front ramp door faces +X
obj.data.transform(Matrix.Rotation(math.radians(90.0), 4, 'Z'))

# Normalize: center X/Y, ground Z-min == 0, max horizontal extent = 2.0
verts_world = np.array([v.co[:] for v in obj.data.vertices], dtype=np.float64)
xmin, ymin, zmin = verts_world.min(axis=0)
xmax, ymax, zmax = verts_world.max(axis=0)
cx, cy = 0.5 * (xmin + xmax), 0.5 * (ymin + ymax)
scale = 2.0 / max(xmax - xmin, ymax - ymin)

for v in obj.data.vertices:
    v.co.x = (v.co.x - cx) * scale
    v.co.y = (v.co.y - cy) * scale
    v.co.z = (v.co.z - zmin) * scale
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

R, G, B = albedo[:, :, 0], albedo[:, :, 1], albedo[:, :, 2]
luma = 0.299 * R + 0.587 * G + 0.114 * B

# 1. Crisp cyan LED strips on upper walls
cyan_score = np.clip((np.minimum(G, B) - R - 0.04) * 7.5, 0.0, 1.0) * np.clip((luma - 0.42) * 3.0, 0.0, 1.0)
cyan_mask = cyan_score * np.clip((pz3 - 0.36) / 0.12, 0.0, 1.0) * np.clip((0.72 - pz3) / 0.12, 0.0, 1.0)

# 2. Tight interior bay mask (strictly inside the doorway & under the hatches, ZERO spill onto exterior jambs or ramp!)
in_bay = (
    np.clip((0.36 - np.abs(py3)) / 0.06, 0.0, 1.0)
    * np.clip((0.54 - px3) / 0.08, 0.0, 1.0)
    * np.clip((px3 + 0.44) / 0.12, 0.0, 1.0)
    * np.clip((0.50 - pz3) / 0.08, 0.0, 1.0)
    * np.clip((pz3 - 0.05) / 0.04, 0.0, 1.0)
)
warm_score = np.clip((R - B - 0.01) * 5.0, 0.0, 1.0)
interior_mask = in_bay * np.clip(0.30 + 0.70 * warm_score, 0.0, 1.0)

# Regrade albedo: crisp cool-neutral military white/cobalt exterior, warm golden-amber interior
new_albedo = np.clip(albedo * 1.02, 0.0, 1.0)
# Slightly cool/clean exterior white panels where warm rust crept in (outside interior)
ext_mask = 1.0 - interior_mask
# Subtle cool balance on exterior
new_albedo[:, :, 2] = np.clip(new_albedo[:, :, 2] + ext_mask * 0.012, 0.0, 1.0)
# Warm golden-amber inside interior bay
new_albedo[:, :, 0] = np.clip(new_albedo[:, :, 0] * (1.0 - interior_mask * 0.42) + 0.90 * interior_mask * 0.42, 0.0, 1.0)
new_albedo[:, :, 1] = np.clip(new_albedo[:, :, 1] * (1.0 - interior_mask * 0.42) + 0.62 * interior_mask * 0.42, 0.0, 1.0)
new_albedo[:, :, 2] = np.clip(new_albedo[:, :, 2] * (1.0 - interior_mask * 0.42) + 0.24 * interior_mask * 0.42, 0.0, 1.0)

# Emissive map: subtle warm amber interior + bright crisp cyan LED strips
emissive = np.zeros((H, W, 3), dtype=np.float32)
emissive[:, :, 0] += interior_mask * 0.34
emissive[:, :, 1] += interior_mask * 0.19
emissive[:, :, 2] += interior_mask * 0.04
emissive[:, :, 0] += cyan_mask * 0.50
emissive[:, :, 1] += cyan_mask * 0.98
emissive[:, :, 2] += cyan_mask * 1.00
emissive = np.clip(emissive, 0.0, 1.0)

# Calibrated ORM
orig_rough = mr[:, :, 1]
orig_metal = mr[:, :, 2]
rough = np.clip(0.50 + (orig_rough - 0.5) * 0.30, 0.34, 0.84)
metal = np.clip(orig_metal * 0.50 + 0.14, 0.08, 0.50)
ao = np.clip(0.58 + luma * 0.48, 0.40, 1.0)

# Normal map
gray = 0.299 * new_albedo[:, :, 0] + 0.587 * new_albedo[:, :, 1] + 0.114 * new_albedo[:, :, 2]
dx = np.roll(gray, -1, axis=1) - np.roll(gray, 1, axis=1)
dy = np.roll(gray, -1, axis=0) - np.roll(gray, 1, axis=0)
nx, ny, nz = -dx * 1.5, -dy * 1.5, np.ones_like(gray)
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

new_mat = bpy.data.materials.new("Vanguard_Supply_Depot_PBR")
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
nmap.inputs["Strength"].default_value = 0.50
nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
bsdf.inputs["Emission Strength"].default_value = 1.25

obj.data.materials.clear()
obj.data.materials.append(new_mat)

root = bpy.data.objects.new("vanguard_supply_depot", None)
bpy.context.collection.objects.link(root)

obj.name = "vault_hull"
obj.data.name = "vault_hull"
obj.parent = root

# Crisp amber antenna beacons aligned directly onto the concept's two roof beacon pedestals!
beacon_metal_mat = bpy.data.materials.new("Beacon_Metal")
beacon_metal_mat.use_nodes = True
bm_bsdf = beacon_metal_mat.node_tree.nodes["Principled BSDF"]
bm_bsdf.inputs["Base Color"].default_value = (0.18, 0.20, 0.22, 1.0)
bm_bsdf.inputs["Metallic"].default_value = 0.75
bm_bsdf.inputs["Roughness"].default_value = 0.35

beacon_glow_mat = bpy.data.materials.new("Beacon_Amber_Emissive")
beacon_glow_mat.use_nodes = True
bg_bsdf = beacon_glow_mat.node_tree.nodes["Principled BSDF"]
bg_bsdf.inputs["Base Color"].default_value = (1.0, 0.65, 0.14, 1.0)
bg_bsdf.inputs["Emission Color"].default_value = (1.0, 0.55, 0.08, 1.0)
bg_bsdf.inputs["Emission Strength"].default_value = 3.8
bg_bsdf.inputs["Roughness"].default_value = 0.2

bm_metal = bmesh.new()
bm_glow = bmesh.new()

# Exact pedestal positions on roof corners
beacon_positions = [
    (-0.40, -0.46, 0.725),  # rear-left roof corner
    ( 0.14,  0.52, 0.725),  # front-right roof corner
]
for bx, by, bz in beacon_positions:
    bmesh.ops.create_cone(bm_metal, cap_ends=True, cap_tris=False, segments=12, radius1=0.022, radius2=0.017, depth=0.026, matrix=Matrix.Translation((bx, by, bz + 0.013)))
    bmesh.ops.create_cone(bm_metal, cap_ends=True, cap_tris=False, segments=10, radius1=0.009, radius2=0.007, depth=0.068, matrix=Matrix.Translation((bx, by, bz + 0.058)))
    bmesh.ops.create_uvsphere(bm_glow, u_segments=12, v_segments=8, radius=0.019, matrix=Matrix.Translation((bx, by, bz + 0.102)) @ Matrix.Scale(1.35, 4, (0, 0, 1)))
    bmesh.ops.create_cone(bm_metal, cap_ends=True, cap_tris=False, segments=8, radius1=0.0045, radius2=0.002, depth=0.145, matrix=Matrix.Translation((bx - 0.024, by + 0.014, bz + 0.085)))

bm_all = bmesh.new()
for src_bm, mat_idx in [(bm_metal, 0), (bm_glow, 1)]:
    v_map = {v.index: bm_all.verts.new(v.co) for v in src_bm.verts}
    for f in src_bm.faces:
        nf = bm_all.faces.new([v_map[v.index] for v in f.verts])
        nf.material_index = mat_idx
bm_metal.free(); bm_glow.free()
m_beacons = bpy.data.meshes.new("roof_beacons")
bm_all.to_mesh(m_beacons)
bm_all.free()

beacons_obj = bpy.data.objects.new("roof_beacons", m_beacons)
beacons_obj.data.materials.append(beacon_metal_mat)
beacons_obj.data.materials.append(beacon_glow_mat)
beacons_obj.parent = root
bpy.context.collection.objects.link(beacons_obj)

for nname in ["foundation_plinth", "cobalt_straps", "cargo_crates"]:
    emp = bpy.data.objects.new(nname, None)
    emp.parent = root
    bpy.context.collection.objects.link(emp)

bpy.ops.export_scene.gltf(
    filepath=OUT_GLB, export_format='GLB', use_selection=False,
    export_yup=True, export_apply=True, export_materials='EXPORT',
    export_image_format='JPEG', export_jpeg_quality=92,
)
print(f"[depot] Exported {OUT_GLB} ({os.path.getsize(OUT_GLB):,} bytes)")
