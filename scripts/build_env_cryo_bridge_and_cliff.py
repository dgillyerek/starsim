import os, sys, math, struct, json
import bpy
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

RAW_GLB = "/workspace/starsim-99/env_cryo_bridge_and_cliff/candidates/trellis1_s42.glb"
WORK_DIR = "/workspace/starsim-99/env_cryo_bridge_and_cliff/work"
OUT_GLB = "/workspace/starsim-99/env_cryo_bridge_and_cliff/final/env_cryo_bridge_and_cliff.glb"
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

# 1. Import TRELLIS candidate
bpy.ops.import_scene.gltf(filepath=RAW_GLB)
meshes = [o for o in bpy.data.objects if o.type == 'MESH']
bpy.ops.object.select_all(action='DESELECT')
for o in meshes: o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
if len(meshes) > 1: bpy.ops.object.join()
obj = bpy.context.view_layer.objects.active
obj.name = "EnvCryoBridgeAndCliff"
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

# 2. Orient bridge span along +X (rotate +90 deg around Blender Z)
obj.rotation_mode = 'XYZ'
obj.rotation_euler = (0.0, 0.0, math.radians(90.0))
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

# 3. Gentle decimation to ~58k tris (RTS-friendly, keeps all railings, lamps, pipes, crates, icicles)
if len(obj.data.polygons) > 50000:
    mod = obj.modifiers.new("Decimate", 'DECIMATE')
    mod.ratio = 48000.0 / max(len(obj.data.polygons), 1)
    mod.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=mod.name)

# 4. Scale to StarSim sim units (16.0 along bridge +X) and ground strictly at Z-min == 0
vw = [v.co for v in obj.data.vertices]
min_x, max_x = min(v.x for v in vw), max(v.x for v in vw)
min_y, max_y = min(v.y for v in vw), max(v.y for v in vw)
min_z, max_z = min(v.z for v in vw), max(v.z for v in vw)
target_span_x = 16.0
sf = target_span_x / (max_x - min_x)

obj.location = (-0.5*(min_x+max_x)*sf, -0.5*(min_y+max_y)*sf, -min_z*sf)
obj.scale = (sf, sf, sf)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
for v in obj.data.vertices:
    if v.co.z < 0.0: v.co.z = 0.0
obj.data.update()

# 5. Extract original textures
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

# 6. Reuse or bake Cycles AO on UV_AO (TEXCOORD_1)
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

# 7. 2K PBR Regrade matched closely to concept plate
W_t, H_t = 2048, 2048
alb_raw = Image.open(raw_albedo_path).convert("RGB").resize((W_t, H_t), Image.LANCZOS)
alb = np.array(alb_raw, dtype=np.float32) / 255.0
ao = np.array(Image.open(ao_path).convert("L").resize((W_t, H_t), Image.BILINEAR), dtype=np.float32) / 255.0

lum = 0.299*alb[:,:,0] + 0.587*alb[:,:,1] + 0.114*alb[:,:,2]
sat = alb.max(axis=2) - alb.min(axis=2)

# Material masks
is_lamp = (alb[:,:,0] - alb[:,:,2] > 0.20) & (alb[:,:,0] > 0.62) & (alb[:,:,1] > 0.42)
is_ice = (alb[:,:,2] - alb[:,:,0] > 0.11) & (alb[:,:,1] - alb[:,:,0] > 0.05) & (lum > 0.18) & (~is_lamp)
is_chasm_glow = is_ice & (lum > 0.42)
is_snow = (lum > 0.62) & (sat < 0.14) & (~is_ice) & (~is_lamp)

lamp_mask = np.array(Image.fromarray((is_lamp * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5)), dtype=np.float32) / 255.0
ice_mask = np.array(Image.fromarray((is_ice * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.0)), dtype=np.float32) / 255.0
chasm_mask = np.array(Image.fromarray((is_chasm_glow * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(3.0)), dtype=np.float32) / 255.0
snow_mask = np.array(Image.fromarray((is_snow * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2.0)), dtype=np.float32) / 255.0

# Steel bridge grating & dark grey basalt rock: keep rich dark gunmetal value, lift only deepest shadows
base = np.power(np.clip(alb, 0.0, 1.0), 0.94)
base[:,:,0] = np.clip(base[:,:,0] * 0.94 + 0.015, 0, 1)
base[:,:,1] = np.clip(base[:,:,1] * 0.95 + 0.018, 0, 1)
base[:,:,2] = np.clip(base[:,:,2] * 0.97 + 0.022, 0, 1)
base = np.clip((base - 0.34) * 1.18 + 0.34, 0, 1)

# Snow: clean neutral-cool white matching concept
snow = alb.copy()
snow[:,:,0] = np.clip(snow[:,:,0] * 0.98 + 0.02, 0, 1)
snow[:,:,1] = np.clip(snow[:,:,1] * 0.99 + 0.02, 0, 1)
snow[:,:,2] = np.clip(snow[:,:,2] * 1.00 + 0.02, 0, 1)

# Glacial ice: pale frosty cyan-blue (not oversaturated)
ice = np.power(np.clip(alb, 0.0, 1.0), 0.90)
ice[:,:,0] = np.clip(ice[:,:,0] * 0.88 + 0.03, 0, 1)
ice[:,:,1] = np.clip(ice[:,:,1] * 0.98 + 0.03, 0, 1)
ice[:,:,2] = np.clip(ice[:,:,2] * 1.01 + 0.03, 0, 1)

# Warm amber lanterns
lamp = alb.copy()
lamp[:,:,0] = np.clip(lamp[:,:,0] * 1.15 + 0.14, 0, 1)
lamp[:,:,1] = np.clip(lamp[:,:,1] * 1.04 + 0.05, 0, 1)
lamp[:,:,2] = np.clip(lamp[:,:,2] * 0.70, 0, 1)

base_m = np.clip(1.0 - snow_mask - ice_mask - lamp_mask, 0.0, 1.0)
regraded = base * base_m[:,:,None] + snow * snow_mask[:,:,None] + ice * ice_mask[:,:,None] + lamp * lamp_mask[:,:,None]
ao_clean = np.clip(ao, 0.36, 1.0)
regraded = np.clip(regraded * (0.78 + 0.22 * ao_clean)[:,:,None], 0, 1)

alb_pil = Image.fromarray((regraded * 255).astype(np.uint8))
alb_pil = ImageEnhance.Sharpness(alb_pil).enhance(1.38)
final_alb_path = os.path.join(WORK_DIR, "final_albedo.png")
alb_pil.save(final_alb_path, optimize=True)

# Emissive (1K): warm amber lamp lanterns + soft cyan chasm bounce
emissive = np.zeros_like(alb)
emissive[:,:,0] = np.clip(lamp_mask * 1.0 + chasm_mask * 0.05, 0, 1)
emissive[:,:,1] = np.clip(lamp_mask * 0.68 + chasm_mask * 0.18, 0, 1)
emissive[:,:,2] = np.clip(lamp_mask * 0.22 + chasm_mask * 0.22, 0, 1)
final_em_path = os.path.join(WORK_DIR, "final_emissive.png")
Image.fromarray((np.clip(emissive, 0, 1) * 255).astype(np.uint8)).resize((1024, 1024), Image.LANCZOS).save(final_em_path, optimize=True)

# Roughness / Metallic / AO (1K)
if os.path.exists(raw_mr_path):
    mr = np.array(Image.open(raw_mr_path).convert("RGB").resize((W_t, H_t), Image.BILINEAR), dtype=np.float32) / 255.0
else:
    mr = np.zeros((H_t, W_t, 3), dtype=np.float32); mr[:,:,1] = 0.72; mr[:,:,2] = 0.22
mr_out = mr.copy()
mr_out[:,:,0] = ao_clean
mr_out[:,:,1] = np.clip(0.72 * base_m + 0.88 * snow_mask + 0.26 * ice_mask + 0.20 * lamp_mask, 0.20, 0.95)
mr_out[:,:,2] = np.clip(mr[:,:,2] * base_m * 0.95 + 0.05 * ice_mask, 0.0, 0.55)
final_mr_path = os.path.join(WORK_DIR, "final_mr.png")
Image.fromarray((mr_out * 255).astype(np.uint8)).resize((1024, 1024), Image.LANCZOS).save(final_mr_path, optimize=True)

# 2K Normal map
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
bsdf.inputs["Emission Strength"].default_value = 0.85

# 9. Export GLB (<= 8 MiB)
bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format='GLB',
    export_image_format='JPEG',
    export_jpeg_quality=85,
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
print("BUILD_STATS:", json.dumps({
    "magic": magic.decode("ascii"), "version": ver, "bytes": sz, "mib": round(sz/1048576, 3),
    "tris": tris, "min": [round(x, 4) for x in mins], "max": [round(x, 4) for x in maxs],
    "span": [round(maxs[i]-mins[i], 4) for i in range(3)]
}))
