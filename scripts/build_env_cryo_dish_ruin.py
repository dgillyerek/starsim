import os, sys, math, struct, json
import bpy, bmesh
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

RAW_GLB = "/workspace/starsim-99/env_cryo_dish_ruin/candidates/trellis2_1536_s42.glb"
WORK_DIR = "/workspace/starsim-99/env_cryo_dish_ruin/work"
OUT_GLB = "/workspace/starsim-99/env_cryo_dish_ruin/final/env_cryo_dish_ruin.glb"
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
for o in meshes: o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
if len(meshes) > 1: bpy.ops.object.join()
obj = bpy.context.view_layer.objects.active
obj.name = "EnvCryoDishRuin"
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

# 2. Orient dish forward face to +X (rotate +30 deg around Blender Z)
obj.rotation_mode = 'XYZ'
obj.rotation_euler = (0.0, 0.0, math.radians(30.0))
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

# 3. Gentle decimation to ~65k tris (preserves every icicle, tripod strut, and wreckage beam)
mod = obj.modifiers.new("Decimate", 'DECIMATE')
mod.ratio = 0.56
mod.use_collapse_triangulate = True
bpy.ops.object.modifier_apply(modifier=mod.name)

# 4. Scale to StarSim landmark sim units (~10.6 x 8.7 x 10.6) and ground strictly at Z-min == 0
vw = [v.co for v in obj.data.vertices]
min_x, max_x = min(v.x for v in vw), max(v.x for v in vw)
min_y, max_y = min(v.y for v in vw), max(v.y for v in vw)
min_z, max_z = min(v.z for v in vw), max(v.z for v in vw)
target_footprint = 10.6
sf = target_footprint / max(max_x - min_x, max_y - min_y)

obj.location = (-0.5*(min_x+max_x)*sf, -0.5*(min_y+max_y)*sf, -min_z*sf)
obj.scale = (sf, sf, sf)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
for v in obj.data.vertices:
    if v.co.z < 0.0: v.co.z = 0.0
obj.data.update()

# 5. Extract original 2K textures
mat = obj.data.materials[0]
nt = mat.node_tree
albedo_img = None; mr_img = None
for n in nt.nodes:
    if n.type == 'TEX_IMAGE' and n.image:
        for out in n.outputs:
            for lnk in out.links:
                if lnk.to_socket.name == 'Base Color': albedo_img = n.image
                elif lnk.to_socket.name in ('Roughness', 'Metallic') or lnk.to_node.type == 'SEPARATE_COLOR': mr_img = n.image

raw_albedo_path = os.path.join(WORK_DIR, "raw_albedo.png")
raw_mr_path = os.path.join(WORK_DIR, "raw_mr.png")
if albedo_img: albedo_img.filepath_raw = raw_albedo_path; albedo_img.file_format = 'PNG'; albedo_img.save()
if mr_img: mr_img.filepath_raw = raw_mr_path; mr_img.file_format = 'PNG'; mr_img.save()

# 6. Bake real Cycles Ambient Occlusion on UV_AO (TEXCOORD_1)
if len(obj.data.uv_layers) < 2: uv_ao = obj.data.uv_layers.new(name="UV_AO")
else: uv_ao = obj.data.uv_layers[1]
uv0 = obj.data.uv_layers[0]
for i in range(len(uv0.data)): uv_ao.data[i].uv = uv0.data[i].uv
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

# 7. PBR Regrade: crisp weathered dish metal, neutral-cool white snow, rich icy-cyan crystal shards, rusted debris
alb = np.array(Image.open(raw_albedo_path).convert("RGB"), dtype=np.float32) / 255.0
ao = np.array(Image.open(ao_path).convert("L").resize((alb.shape[1], alb.shape[0]), Image.BILINEAR), dtype=np.float32) / 255.0
H_t, W_t, _ = alb.shape

lum = 0.299*alb[:,:,0] + 0.587*alb[:,:,1] + 0.114*alb[:,:,2]
sat = alb.max(axis=2) - alb.min(axis=2)
is_ice = (alb[:,:,2] - alb[:,:,0] > 0.14) & (alb[:,:,1] - alb[:,:,0] > 0.08) & (lum > 0.28)
is_snow = (lum > 0.65) & (sat < 0.14) & (~is_ice)

ice_mask = np.array(Image.fromarray((is_ice * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5)), dtype=np.float32) / 255.0
snow_mask = np.array(Image.fromarray((is_snow * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5)), dtype=np.float32) / 255.0

# Metal/dish/wreckage: neutralize excess cyan cast, enrich contrast & weathering
metal = alb.copy()
metal[:,:,0] = np.clip(metal[:,:,0] * 0.98 + 0.018, 0, 1)
metal[:,:,1] = np.clip(metal[:,:,1] * 0.92 + 0.012, 0, 1)
metal[:,:,2] = np.clip(metal[:,:,2] * 0.82 + 0.005, 0, 1)
metal = np.clip((metal - 0.35) * 1.24 + 0.35, 0, 1)

# Snow: clean bright frost-white
snow = alb.copy()
snow[:,:,0] = np.clip(snow[:,:,0] * 1.03 + 0.02, 0, 1)
snow[:,:,1] = np.clip(snow[:,:,1] * 1.00 + 0.02, 0, 1)
snow[:,:,2] = np.clip(snow[:,:,2] * 0.95 + 0.01, 0, 1)

# Glacial ice shards: rich translucent-looking glacial teal-blue
ice = alb.copy()
ice[:,:,0] = np.clip(ice[:,:,0] * 0.82, 0, 1)
ice[:,:,1] = np.clip(ice[:,:,1] * 0.98 + 0.02, 0, 1)
ice[:,:,2] = np.clip(ice[:,:,2] * 1.06 + 0.03, 0, 1)
ice = np.clip((ice - 0.40) * 1.22 + 0.40, 0, 1)

base_m = np.clip(1.0 - snow_mask - ice_mask, 0.0, 1.0)
regraded = metal * base_m[:,:,None] + snow * snow_mask[:,:,None] + ice * ice_mask[:,:,None]
ao_clean = np.clip(ao, 0.32, 1.0)
regraded = np.clip(regraded * (0.74 + 0.26 * ao_clean)[:,:,None], 0, 1)

alb_pil = Image.fromarray((regraded * 255).astype(np.uint8))
alb_pil = ImageEnhance.Sharpness(alb_pil).enhance(1.35)
final_alb_path = os.path.join(WORK_DIR, "final_albedo.png")
alb_pil.save(final_alb_path, optimize=True)

# Subtle icy subsurface sheen in emissive map (very gentle, just for glacial translucency)
emissive = np.zeros_like(alb)
emissive[:,:,0] = ice_mask * 0.04
emissive[:,:,1] = ice_mask * 0.14
emissive[:,:,2] = ice_mask * 0.18
final_em_path = os.path.join(WORK_DIR, "final_emissive.png")
Image.fromarray((np.clip(emissive, 0, 1) * 255).astype(np.uint8)).save(final_em_path, optimize=True)

# Roughness / Metallic + AO: glossy glacial ice (0.24), matte snow (0.86), semi-metallic weathered dish steel
if os.path.exists(raw_mr_path):
    mr = np.array(Image.open(raw_mr_path).convert("RGB").resize((W_t, H_t), Image.BILINEAR), dtype=np.float32) / 255.0
else:
    mr = np.zeros((H_t, W_t, 3), dtype=np.float32); mr[:,:,1] = 0.62; mr[:,:,2] = 0.22
mr_out = mr.copy()
mr_out[:,:,0] = ao_clean
mr_out[:,:,1] = np.clip(mr[:,:,1] * base_m * 0.90 + 0.86 * snow_mask + 0.24 * ice_mask, 0.20, 0.95)
mr_out[:,:,2] = np.clip(mr[:,:,2] * base_m * 1.15 + 0.05 * ice_mask, 0.0, 0.72)
final_mr_path = os.path.join(WORK_DIR, "final_mr.png")
Image.fromarray((mr_out * 255).astype(np.uint8)).save(final_mr_path, optimize=True)

# Normal map
gray = np.array(alb_pil.convert("L"), dtype=np.float32) / 255.0
gx_n = np.roll(gray, -1, axis=1) - np.roll(gray, 1, axis=1)
gy_n = np.roll(gray, -1, axis=0) - np.roll(gray, 1, axis=0)
nx_n = -gx_n * 2.1; ny_n = gy_n * 2.1; nz_n = np.ones_like(gray)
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
nrm_node.inputs["Strength"].default_value = 0.55
nt.links.new(t_nrm.outputs["Color"], nrm_node.inputs["Color"])
nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])

t_em = nt.nodes.new("ShaderNodeTexImage")
t_em.image = bpy.data.images.load(final_em_path)
nt.links.new(t_em.outputs["Color"], bsdf.inputs["Emission Color"])
bsdf.inputs["Emission Strength"].default_value = 0.22

# 9. Export GLB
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
