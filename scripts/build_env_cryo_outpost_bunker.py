import os, sys, math, struct, json
from collections import deque
import bpy, bmesh
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

RAW_GLB = "/workspace/starsim-99/env_cryo_outpost_bunker/candidates/trellis2_1536_s42.glb"
CONCEPT = "/workspace/starsim-99/repo-props/assets/concept/env/env_cryo_outpost_bunker.jpg"
WORK_DIR = "/workspace/starsim-99/env_cryo_outpost_bunker/work"
OUT_GLB = "/workspace/starsim-99/env_cryo_outpost_bunker/final/env_cryo_outpost_bunker.glb"
os.makedirs(WORK_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.render.threads_mode = 'FIXED'
scene.render.threads = 2
scene.cycles.samples = 16
scene.cycles.use_denoising = False

# 1. Import TRELLIS.2 1536 candidate
bpy.ops.import_scene.gltf(filepath=RAW_GLB)
meshes = [o for o in bpy.data.objects if o.type == 'MESH']
bpy.ops.object.select_all(action='DESELECT')
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
if len(meshes) > 1:
    bpy.ops.object.join()
obj = bpy.context.view_layer.objects.active
obj.name = "EnvCryoOutpostBunker"
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

# 2. Orient front blast door to +X (rotate +90 deg around Blender Z)
obj.rotation_mode = 'XYZ'
obj.rotation_euler = (0.0, 0.0, math.pi * 0.5)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

# 3. Compute exact concept foreground mask so we trim ONLY the excess flat TRELLIS snow apron (nz < 0.055)
# that lies outside the concept's organic snow drifts!
W_c, H_c = 512, 512
c_im = Image.open(CONCEPT).convert("RGB").resize((W_c, H_c), Image.LANCZOS)
cs = np.array(c_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32)
corners = np.concatenate([cs[:24,:24].reshape(-1,3), cs[:24,-24:].reshape(-1,3), cs[-24:,:24].reshape(-1,3), cs[-24:,-24:].reshape(-1,3)], axis=0)
bg_col = np.median(corners, axis=0)
dist_bg = np.linalg.norm(cs - bg_col, axis=2)
chroma = cs.max(axis=2) - cs.min(axis=2)
gx = np.abs(np.diff(cs, axis=1, prepend=cs[:,:1,:])).mean(axis=2)
gy = np.abs(np.diff(cs, axis=0, prepend=cs[:1,:,:])).mean(axis=2)
grad = gx + gy
bg_m = np.zeros((H_c, W_c), dtype=bool)
q = deque()
for x in range(W_c):
    for y in (0, H_c-1): bg_m[y,x]=True; q.append((y,x))
for y in range(H_c):
    for x in (0, W_c-1):
        if not bg_m[y,x]: bg_m[y,x]=True; q.append((y,x))
while q:
    y, x = q.popleft()
    for dy, dx in ((-1,0),(1,0),(0,-1),(0,1)):
        ny, nx = y+dy, x+dx
        if 0<=ny<H_c and 0<=nx<W_c and not bg_m[ny,nx]:
            if dist_bg[ny,nx]<24.0 and grad[ny,nx]<4.5 and chroma[ny,nx]<16.0:
                bg_m[ny,nx]=True; q.append((ny,nx))
cm = ~bg_m

# First normalize & scale to sim units (~10.8 before apron trim so trimmed bunker is ~10.2)
bm = bmesh.new()
bm.from_mesh(obj.data)
bm.verts.ensure_lookup_table()
xs = [v.co.x for v in bm.verts]; ys = [v.co.y for v in bm.verts]; zs = [v.co.z for v in bm.verts]
cx, cy, z_min = 0.5*(min(xs)+max(xs)), 0.5*(min(ys)+max(ys)), min(zs)
span_xy = max(max(xs)-min(xs), max(ys)-min(ys))
scale_pre = 11.4 / span_xy
for v in bm.verts:
    v.co.x = (v.co.x - cx) * scale_pre
    v.co.y = (v.co.y - cy) * scale_pre
    v.co.z = (v.co.z - z_min) * scale_pre * 0.96

# Project each low snow-apron vertex (z < 0.42) through the concept isometric camera (az=135, el=34, fov=20, dist=37.0, tgt=[0,2.25,0])
# glTF coords from Blender coords: gx = x, gy = z, gz = -y
az_r = math.radians(135.0); el_r = math.radians(34.0); dist_c = 36.8; fov_r = math.radians(20.0)
tgt = np.array([0.0, 2.25, 0.0])
cam_pos = tgt + dist_c * np.array([math.cos(el_r)*math.sin(az_r), math.sin(el_r), math.cos(el_r)*math.cos(az_r)])
fwd = tgt - cam_pos; fwd /= np.linalg.norm(fwd)
right = np.cross(fwd, np.array([0.0, 1.0, 0.0])); right /= np.linalg.norm(right)
up = np.cross(right, fwd)
f_px = (H_c * 0.5) / math.tan(fov_r * 0.5)

to_del = []
for v in bm.verts:
    if v.co.z < 0.45:
        p = np.array([v.co.x, v.co.z, -v.co.y]) - cam_pos
        pz = float(np.dot(p, fwd))
        if pz > 0.1:
            px = int(round(W_c * 0.5 + (float(np.dot(p, right)) / pz) * f_px))
            py = int(round(H_c * 0.5 - (float(np.dot(p, up)) / pz) * f_px))
            inside = (0 <= px < W_c and 0 <= py < H_c and cm[py, px])
            if not inside:
                to_del.append(v)

if to_del:
    bmesh.ops.delete(bm, geom=to_del, context='VERTS')

# Ground boundary snow edge gently to z=0
bm.verts.ensure_lookup_table()
z_min_new = min(v.co.z for v in bm.verts)
for v in bm.verts:
    v.co.z -= z_min_new
    if v.is_boundary and v.co.z < 0.35:
        v.co.z = 0.0

bm.to_mesh(obj.data)
bm.free()
obj.data.update()

# 4. Gentle decimation to ~62k tris
mod = obj.modifiers.new("Decimate", 'DECIMATE')
mod.ratio = 0.58
mod.use_collapse_triangulate = True
bpy.ops.object.modifier_apply(modifier=mod.name)

# Re-center X/Y and ensure exact Z-min == 0 and ~10.2 footprint
vw = [v.co for v in obj.data.vertices]
min_x, max_x = min(v.x for v in vw), max(v.x for v in vw)
min_y, max_y = min(v.y for v in vw), max(v.y for v in vw)
min_z, max_z = min(v.z for v in vw), max(v.z for v in vw)
sf = 10.2 / max(max_x - min_x, max_y - min_y)
obj.location = (-0.5*(min_x+max_x)*sf, -0.5*(min_y+max_y)*sf, -min_z*sf)
obj.scale = (sf, sf, sf)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
for v in obj.data.vertices:
    if v.co.z < 0.0: v.co.z = 0.0
obj.data.update()
bz1 = max(v.co.z for v in obj.data.vertices)

# 5. Extract original 2K textures
mat = obj.data.materials[0]
nt = mat.node_tree
albedo_img = None; mr_img = None
for n in nt.nodes:
    if n.type == 'TEX_IMAGE' and n.image:
        for out in n.outputs:
            for lnk in out.links:
                if lnk.to_socket.name == 'Base Color':
                    albedo_img = n.image
                elif lnk.to_socket.name in ('Roughness', 'Metallic') or lnk.to_node.type == 'SEPARATE_COLOR':
                    mr_img = n.image

raw_albedo_path = os.path.join(WORK_DIR, "raw_albedo.png")
raw_mr_path = os.path.join(WORK_DIR, "raw_mr.png")
if albedo_img:
    albedo_img.filepath_raw = raw_albedo_path; albedo_img.file_format = 'PNG'; albedo_img.save()
if mr_img:
    mr_img.filepath_raw = raw_mr_path; mr_img.file_format = 'PNG'; mr_img.save()

# 6. Bake real Cycles Ambient Occlusion on UV_AO (TEXCOORD_1)
if len(obj.data.uv_layers) < 2:
    uv_ao = obj.data.uv_layers.new(name="UV_AO")
else:
    uv_ao = obj.data.uv_layers[1]
uv0 = obj.data.uv_layers[0]
for i in range(len(uv0.data)):
    uv_ao.data[i].uv = uv0.data[i].uv
obj.data.uv_layers.active = uv_ao

ao_path = os.path.join(WORK_DIR, "baked_ao.png")
ao_img = bpy.data.images.new("BakedAO", width=1024, height=1024, alpha=False)
ao_node = nt.nodes.new("ShaderNodeTexImage")
ao_node.image = ao_img
nt.nodes.active = ao_node
bpy.ops.object.bake(type='AO', margin=6, use_clear=True)
ao_img.filepath_raw = ao_path; ao_img.file_format = 'PNG'; ao_img.save()
nt.nodes.remove(ao_node)
obj.data.uv_layers.active = uv0

# 7. PBR Regrade calibrated to concept plate
alb = np.array(Image.open(raw_albedo_path).convert("RGB"), dtype=np.float32) / 255.0
ao = np.array(Image.open(ao_path).convert("L").resize((alb.shape[1], alb.shape[0]), Image.BILINEAR), dtype=np.float32) / 255.0
H_t, W_t, _ = alb.shape

lum = 0.299 * alb[:,:,0] + 0.587 * alb[:,:,1] + 0.114 * alb[:,:,2]
sat = alb.max(axis=2) - alb.min(axis=2)
is_snow = (lum > 0.62) & (sat < 0.16) & (alb[:,:,2] >= alb[:,:,0] - 0.03)

conc = alb.copy()
conc[:,:,0] = np.clip(conc[:,:,0] * 0.85 + 0.015, 0, 1)
conc[:,:,1] = np.clip(conc[:,:,1] * 0.82 + 0.012, 0, 1)
conc[:,:,2] = np.clip(conc[:,:,2] * 0.78 + 0.010, 0, 1)
conc = np.clip((conc - 0.36) * 1.24 + 0.36, 0, 1)

snow = alb.copy()
snow[:,:,0] = np.clip(snow[:,:,0] * 0.98 + 0.015, 0, 1)
snow[:,:,1] = np.clip(snow[:,:,1] * 1.01 + 0.015, 0, 1)
snow[:,:,2] = np.clip(snow[:,:,2] * 1.05 + 0.015, 0, 1)

snow_mask = np.array(Image.fromarray((is_snow * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5)), dtype=np.float32) / 255.0
regraded = conc * (1.0 - snow_mask[:,:,None]) + snow * snow_mask[:,:,None]

ao_clean = np.clip(ao, 0.35, 1.0)
ao_factor = 0.76 + 0.24 * ao_clean
regraded = np.clip(regraded * ao_factor[:,:,None], 0, 1)

alb_pil = Image.fromarray((regraded * 255).astype(np.uint8))
alb_pil = ImageEnhance.Sharpness(alb_pil).enhance(1.32)
final_alb_path = os.path.join(WORK_DIR, "final_albedo.png")
alb_pil.save(final_alb_path, optimize=True)

warm_score = np.clip((alb[:,:,0] - alb[:,:,2] - 0.06) * 6.0, 0.0, 1.0) * np.clip((lum - 0.42) * 3.5, 0.0, 1.0)
emissive = np.zeros_like(alb)
emissive[:,:,0] = np.clip(warm_score * 1.0, 0, 1)
emissive[:,:,1] = np.clip(warm_score * 0.65, 0, 1)
emissive[:,:,2] = np.clip(warm_score * 0.18, 0, 1)
em_pil = Image.fromarray((emissive * 255).astype(np.uint8))
em_blur = em_pil.filter(ImageFilter.GaussianBlur(2.5))
em_comb = np.clip(np.array(em_pil, dtype=np.float32) + np.array(em_blur, dtype=np.float32) * 0.6, 0, 255).astype(np.uint8)
final_em_path = os.path.join(WORK_DIR, "final_emissive.png")
Image.fromarray(em_comb).save(final_em_path, optimize=True)

if os.path.exists(raw_mr_path):
    mr = np.array(Image.open(raw_mr_path).convert("RGB").resize((W_t, H_t), Image.BILINEAR), dtype=np.float32) / 255.0
else:
    mr = np.zeros((H_t, W_t, 3), dtype=np.float32)
    mr[:,:,1] = 0.68; mr[:,:,2] = 0.15
mr_out = mr.copy()
mr_out[:,:,0] = ao_clean
mr_out[:,:,1] = np.clip(mr[:,:,1] * (1.0 - snow_mask) * 0.90 + 0.85 * snow_mask, 0.30, 0.95)
mr_out[:,:,2] = np.clip(mr[:,:,2] * (1.0 - snow_mask) * 1.10, 0.0, 0.68)
final_mr_path = os.path.join(WORK_DIR, "final_mr.png")
Image.fromarray((mr_out * 255).astype(np.uint8)).save(final_mr_path, optimize=True)

gray = np.array(alb_pil.convert("L"), dtype=np.float32) / 255.0
gx_n = np.roll(gray, -1, axis=1) - np.roll(gray, 1, axis=1)
gy_n = np.roll(gray, -1, axis=0) - np.roll(gray, 1, axis=0)
nx_n = -gx_n * 1.9; ny_n = gy_n * 1.9; nz_n = np.ones_like(gray)
inv_len = 1.0 / np.sqrt(nx_n*nx_n + ny_n*ny_n + nz_n*nz_n)
nrm = np.stack([(nx_n*inv_len)*0.5+0.5, (ny_n*inv_len)*0.5+0.5, (nz_n*inv_len)*0.5+0.5], axis=2)
final_nrm_path = os.path.join(WORK_DIR, "final_normal.png")
Image.fromarray((np.clip(nrm, 0, 1) * 255).astype(np.uint8)).save(final_nrm_path, optimize=True)

# 8. Rebuild Principled BSDF
nt.nodes.clear()
out_node = nt.nodes.new("ShaderNodeOutputMaterial")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
nt.links.new(bsdf.outputs["BSDF"], out_node.inputs["Surface"])

t_alb = nt.nodes.new("ShaderNodeTexImage")
t_alb.image = bpy.data.images.load(final_alb_path)
nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

t_mr = nt.nodes.new("ShaderNodeTexImage")
t_mr.image = bpy.data.images.load(final_mr_path)
t_mr.image.colorspace_settings.name = 'Non-Color'
sep = nt.nodes.new("ShaderNodeSeparateColor")
nt.links.new(t_mr.outputs["Color"], sep.inputs["Color"])
nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

gltf_grp = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
gltf_grp.interface.new_socket("Occlusion", in_out='INPUT', socket_type='NodeSocketFloat')
gltf_out = nt.nodes.new("ShaderNodeGroup")
gltf_out.node_tree = gltf_grp
nt.links.new(sep.outputs["Red"], gltf_out.inputs["Occlusion"])

t_nrm = nt.nodes.new("ShaderNodeTexImage")
t_nrm.image = bpy.data.images.load(final_nrm_path)
t_nrm.image.colorspace_settings.name = 'Non-Color'
nrm_node = nt.nodes.new("ShaderNodeNormalMap")
nrm_node.inputs["Strength"].default_value = 0.50
nt.links.new(t_nrm.outputs["Color"], nrm_node.inputs["Color"])
nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])

t_em = nt.nodes.new("ShaderNodeTexImage")
t_em.image = bpy.data.images.load(final_em_path)
nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
bsdf.inputs["Emission Strength"].default_value = 3.8

# 9. Kitbash crisp glowing amber sconces + overhead door light bar + comms-tower amber beacon
em_mat = bpy.data.materials.new("BunkerAmberGlow")
em_mat.use_nodes = True
eb = em_mat.node_tree.nodes["Principled BSDF"]
eb.inputs["Base Color"].default_value = (1.0, 0.72, 0.25, 1.0)
eb.inputs["Emission Color"].default_value = (1.0, 0.58, 0.12, 1.0)
eb.inputs["Emission Strength"].default_value = 5.8
eb.inputs["Roughness"].default_value = 0.25

tower_verts = [v.co for v in obj.data.vertices if v.co.z > bz1 * 0.75]
if tower_verts:
    tx = sum(v.x for v in tower_verts) / len(tower_verts)
    ty = sum(v.y for v in tower_verts) / len(tower_verts)
    tz = bz1 * 0.835
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.085, location=(tx - 0.18, ty + 0.34, tz - 0.04))
    b_obj = bpy.context.active_object
    b_obj.name = "TowerBeaconAmber"
    b_obj.scale = (1.0, 1.0, 1.35)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    b_obj.data.materials.append(em_mat)

door_wall_verts = [v.co for v in obj.data.vertices if v.co.x > 2.2 and abs(v.co.y) < 1.5 and 1.1 < v.co.z < 2.2]
if door_wall_verts:
    wx = float(np.percentile([v.x for v in door_wall_verts], 75)) + 0.02
    for sy, nm in [(-1.30, "DoorSconceRight"), (1.30, "DoorSconceLeft")]:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.11, location=(wx, sy, 1.65))
        s_obj = bpy.context.active_object
        s_obj.name = nm
        s_obj.scale = (0.75, 0.75, 1.55)
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        s_obj.data.materials.append(em_mat)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(wx - 0.05, 0.0, 2.38))
    bar = bpy.context.active_object
    bar.name = "DoorOverheadBar"
    bar.scale = (0.09, 0.92, 0.075)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bar.data.materials.append(em_mat)

bpy.ops.object.select_all(action='DESELECT')
for o in bpy.data.objects:
    if o.type == 'MESH': o.select_set(True)
bpy.context.view_layer.objects.active = obj
bpy.ops.object.join()
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

# 10. Export GLB
bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format='GLB',
    export_image_format='JPEG',
    export_jpeg_quality=92,
    export_texcoords=True,
    export_normals=True,
    export_materials='EXPORT',
)

sz = os.path.getsize(OUT_GLB)
with open(OUT_GLB, "rb") as f:
    magic, ver, length = struct.unpack("<4sII", f.read(12))
    clen, _ = struct.unpack("<II", f.read(8))
    gltf = json.loads(f.read(clen))
mins = [1e9]*3; maxs = [-1e9]*3; tris = 0
for m in gltf.get("meshes", []):
    for prim in m.get("primitives", []):
        acc = gltf["accessors"][prim["attributes"]["POSITION"]]
        for i in range(3):
            mins[i] = min(mins[i], acc["min"][i]); maxs[i] = max(maxs[i], acc["max"][i])
        if "indices" in prim: tris += gltf["accessors"][prim["indices"]]["count"] // 3
print(json.dumps({
    "magic": magic.decode("ascii"), "version": ver, "bytes": sz, "mib": round(sz/1048576, 3),
    "tris": tris, "min": [round(x, 4) for x in mins], "max": [round(x, 4) for x in maxs],
    "span": [round(maxs[i]-mins[i], 4) for i in range(3)]
}))
