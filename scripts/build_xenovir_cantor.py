"""Reproducible Blender 4.2.3 builder for Xenovir Veil Cantor (xenovir_cantor.glb).

Takes the high-detail TRELLIS.2 (1536) neural sculpt, orients +X forward, scales to
in-game height (2.08m) grounded at Y-min == 0, cleanly decimates to game budget,
synthesizes 3D-spatial UV-mapped PBR albedo / metallic-roughness / emissive textures
matching the concept art, rigs an organic spine + dorsal-fin armature with smooth
blended weights, bakes Idle / Walk / Attack animations, and exports xenovir_cantor.glb.
"""

import os
import math
import bpy
import numpy as np
from mathutils import Vector
from PIL import Image

BASE_GLB = "/workspace/starsim-all-assets/xenovir_cantor_v2/candidates/trellis2_1536.glb"
WORK_DIR = "/workspace/starsim-all-assets/xenovir_cantor_v2/work"
OUT_GLB = "/workspace/starsim-all-assets/xenovir_cantor_v2/final/xenovir_cantor.glb"
TARGET_HEIGHT = 2.082
DECIMATE_RATIO = 0.45  # ~64k tris: preserves razor-sharp whiskers, roots, scales, fin rays

os.makedirs(WORK_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)

# 1. Clean scene & import base GLB
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=BASE_GLB)

meshes = [o for o in bpy.data.objects if o.type == "MESH"]
assert len(meshes) >= 1, "No mesh found in base GLB"
obj = meshes[0]

bpy.context.view_layer.objects.active = obj
obj.select_set(True)
bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
for o in list(bpy.data.objects):
    if o != obj:
        bpy.data.objects.remove(o, do_unlink=True)

# Apply all transforms directly to vertex coordinates
mw = obj.matrix_world.copy()
obj.matrix_world.identity()
for v in obj.data.vertices:
    v.co = mw @ v.co

# 2. Orient +X forward, scale to TARGET_HEIGHT, ground at Z-min == 0 (glTF Y-min == 0)
# Raw trellis2_1536.glb faces glTF +Z -> Blender -Y. Rotate +90 deg around Z: (-y, x, z) -> +X forward.
for v in obj.data.vertices:
    ox, oy, oz = v.co.x, v.co.y, v.co.z
    v.co.x = -oy
    v.co.y = ox
    v.co.z = oz

coords = np.array([v.co[:] for v in obj.data.vertices], dtype=np.float64)
mins = coords.min(axis=0)
maxs = coords.max(axis=0)
scale_f = TARGET_HEIGHT / (maxs[2] - mins[2])
cx = 0.5 * (mins[0] + maxs[0])
cy = 0.5 * (mins[1] + maxs[1])
cz = mins[2]

for v in obj.data.vertices:
    v.co.x = (v.co.x - cx) * scale_f
    v.co.y = (v.co.y - cy) * scale_f
    v.co.z = (v.co.z - cz) * scale_f
obj.data.update()

coords = np.array([v.co[:] for v in obj.data.vertices], dtype=np.float64)
print(f"[build] Bounds X:[{coords[:,0].min():.3f},{coords[:,0].max():.3f}] "
      f"Y:[{coords[:,1].min():.3f},{coords[:,1].max():.3f}] "
      f"Z:[{coords[:,2].min():.3f},{coords[:,2].max():.3f}]", flush=True)

# 3. Clean decimation preserving UVs and silhouette
dec = obj.modifiers.new(name="Decimate", type="DECIMATE")
dec.decimate_type = "COLLAPSE"
dec.ratio = DECIMATE_RATIO
dec.use_collapse_triangulate = True
bpy.ops.object.modifier_apply(modifier=dec.name)
print(f"[build] Post-decimate verts={len(obj.data.vertices)} polys={len(obj.data.polygons)}", flush=True)

for p in obj.data.polygons:
    p.use_smooth = True

# 4. Extract raw albedo & synthesize 3D-spatial UV-mapped PBR + Emissive maps
mat = obj.data.materials[0]
mat.name = "XenovirCantorPBR"
nodes = mat.node_tree.nodes
links = mat.node_tree.links

raw_albedo_img = None
for n in nodes:
    if n.type == "TEX_IMAGE" and n.image is not None:
        for out in n.outputs:
            for l in out.links:
                if l.to_socket.name == "Base Color":
                    raw_albedo_img = n.image
assert raw_albedo_img is not None, "Base Color image not found"

raw_albedo_path = os.path.join(WORK_DIR, "blender_raw_albedo.png")
raw_albedo_img.filepath_raw = raw_albedo_path
raw_albedo_img.file_format = "PNG"
raw_albedo_img.save()

alb_im = Image.open(raw_albedo_path).convert("RGB")
TEX_W, TEX_H = alb_im.size
alb = np.array(alb_im, dtype=np.float32) / 255.0

# Rasterize 3D (x, y, z) onto a 256x256 UV grid
S = 256
uv_layer = obj.data.uv_layers.active.data
verts = obj.data.vertices
sum_xyz = np.zeros((S, S, 3), dtype=np.float32)
cnt = np.zeros((S, S), dtype=np.float32)

u_list, v_list, xyz_list = [], [], []
for poly in obj.data.polygons:
    l_indices = poly.loop_indices
    p_xyz = np.zeros(3, dtype=np.float32)
    p_uv = np.zeros(2, dtype=np.float32)
    for li in l_indices:
        vi = obj.data.loops[li].vertex_index
        co = verts[vi].co
        uv = uv_layer[li].uv
        u_list.append(uv.x)
        v_list.append(uv.y)
        xyz_list.append((co.x, co.y, co.z))
        p_xyz += (co.x, co.y, co.z)
        p_uv += (uv.x, uv.y)
    n_l = len(l_indices)
    u_list.append(p_uv[0] / n_l)
    v_list.append(p_uv[1] / n_l)
    xyz_list.append(tuple(p_xyz / n_l))

u_arr = np.clip((np.array(u_list) * (S - 1)).astype(np.int32), 0, S - 1)
v_arr = np.clip(((1.0 - np.array(v_list)) * (S - 1)).astype(np.int32), 0, S - 1)
xyz_arr = np.array(xyz_list, dtype=np.float32)

np.add.at(sum_xyz, (v_arr, u_arr), xyz_arr)
np.add.at(cnt, (v_arr, u_arr), 1.0)

valid = cnt > 0
xyz_grid = np.zeros((S, S, 3), dtype=np.float32)
xyz_grid[valid] = sum_xyz[valid] / cnt[valid, None]

# Iterative 4-neighbor dilation to fill UV gutters cleanly
xyz_filled = xyz_grid.copy()
m_valid = valid.copy()
for _ in range(28):
    if m_valid.all():
        break
    acc = np.zeros_like(xyz_filled)
    wgt = np.zeros((S, S), dtype=np.float32)
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        sv = np.roll(m_valid, (dy, dx), axis=(0, 1))
        sx = np.roll(xyz_filled, (dy, dx), axis=(0, 1))
        acc += sx * sv[:, :, None]
        wgt += sv.astype(np.float32)
    fill = (~m_valid) & (wgt > 0)
    if not fill.any():
        break
    xyz_filled[fill] = acc[fill] / wgt[fill, None]
    m_valid[fill] = True

def upsample_chan(ch):
    return np.array(Image.fromarray(ch, mode="F").resize((TEX_W, TEX_H), Image.BILINEAR), dtype=np.float32)

X = upsample_chan(xyz_filled[:, :, 0])
Y = upsample_chan(xyz_filled[:, :, 1])
Z = upsample_chan(xyz_filled[:, :, 2])

def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)

lum = 0.299 * alb[:, :, 0] + 0.587 * alb[:, :, 1] + 0.114 * alb[:, :, 2]
sat = (alb.max(axis=2) - alb.min(axis=2)) / (alb.max(axis=2) + 1e-5)

# ---- Tight Anatomical Masks in +X-Forward Space ----
# 1) Ribcage acoustic heart: front of chest (X > 0.00, Z in [1.08, 1.52], |Y| < 0.22)
m_chest_box = (
    smoothstep(1.02, 1.10, Z) * (1.0 - smoothstep(1.42, 1.50, Z)) *
    smoothstep(0.00, 0.09, X) * (1.0 - smoothstep(0.32, 0.40, X)) *
    (1.0 - smoothstep(0.16, 0.24, np.abs(Y)))
)
m_heart_glow = m_chest_box * smoothstep(0.15, 0.32, lum + 0.22 * sat)

# 2) Dorsal fin membrane: behind spine (X < -0.02, Z > 0.90) where pixels are bright pastel
m_fin_box = (
    smoothstep(0.90, 1.04, Z) *
    (1.0 - smoothstep(-0.08, 0.06, X)) *
    (1.0 - smoothstep(0.14, 0.24, np.abs(Y)))
)
m_fin_mem = m_fin_box * smoothstep(0.30, 0.52, lum)

# 3) Curling whiskers: forward of head (X > 0.26, Z > 1.05) or far lateral near head
m_whisker = (
    smoothstep(1.05, 1.16, Z) *
    np.clip(smoothstep(0.28, 0.40, X) + smoothstep(0.22, 0.34, np.abs(Y)) * smoothstep(1.30, 1.44, Z), 0.0, 1.0)
)
m_whisker_glow = m_whisker * smoothstep(0.20, 0.40, lum + 0.15 * sat)

# ---- 1. Color-Grade Albedo ----
alb_out = alb.copy()

# Chitin: deep dark plum-charcoal with lavender rim highlights
m_chitin = np.clip(1.0 - np.maximum(m_heart_glow, m_fin_mem), 0.0, 1.0)
ch_base = np.power(np.clip(alb, 0.0, 1.0), 1.18) * 0.72
ch_gray = (0.299 * ch_base[:, :, 0] + 0.587 * ch_base[:, :, 1] + 0.114 * ch_base[:, :, 2])[:, :, None]
chitin_graded = ch_gray * 0.32 + ch_base * 0.68
chitin_graded[:, :, 0] *= 1.08
chitin_graded[:, :, 1] *= 1.00
chitin_graded[:, :, 2] *= 0.96
alb_out = alb_out * (1.0 - m_chitin[:, :, None]) + chitin_graded * m_chitin[:, :, None]

# Dorsal fin membrane: iridescent opal cyan-aqua outer edge + soft rose-magenta inner core
fin_outer = np.clip((-X - 0.12) / 0.48, 0.0, 1.0)
fin_z = np.clip((Z - 1.05) / 0.85, 0.0, 1.0)
cyan_w = np.clip(0.35 + 0.55 * fin_outer + 0.20 * fin_z, 0.0, 1.0)
opal_col = np.stack([
    0.66 * cyan_w + 0.98 * (1.0 - cyan_w),
    0.96 * cyan_w + 0.68 * (1.0 - cyan_w),
    0.98 * cyan_w + 0.94 * (1.0 - cyan_w),
], axis=-1)
alb_fin = np.clip((alb * 0.52 + opal_col * 0.48) * 0.94, 0.0, 1.0)
alb_out = alb_out * (1.0 - m_fin_mem[:, :, None]) + alb_fin * m_fin_mem[:, :, None]

# Ribcage acoustic heart: crisp upper electric cyan (#24f2ff) -> lower vibrant magenta (#ea30ff)
heart_t = smoothstep(1.14, 1.28, Z)
heart_col = np.stack([
    0.14 * heart_t + 0.94 * (1.0 - heart_t),
    0.96 * heart_t + 0.20 * (1.0 - heart_t),
    1.00 * heart_t + 0.98 * (1.0 - heart_t),
], axis=-1)
alb_out = alb_out * (1.0 - 0.92 * m_heart_glow[:, :, None]) + heart_col * (0.92 * m_heart_glow[:, :, None])

# Whisker tips: soft cyan-to-magenta pastel
w_t = np.clip((Z - 1.15) / 0.65, 0.0, 1.0)
w_col = np.stack([
    0.58 * w_t + 0.94 * (1.0 - w_t),
    0.94 * w_t + 0.48 * (1.0 - w_t),
    1.00 * np.ones_like(w_t),
], axis=-1)
alb_out = alb_out * (1.0 - 0.65 * m_whisker_glow[:, :, None]) + w_col * (0.65 * m_whisker_glow[:, :, None])
alb_out = np.clip(alb_out, 0.0, 1.0)

# ---- 2. Metallic-Roughness Map (Satin Bio-Chitin, fixing TRELLIS.2's 85% metallic) ----
rough = np.clip(0.64 - 0.28 * lum, 0.34, 0.68)
rough = rough * (1.0 - 0.40 * m_fin_mem) + 0.30 * (0.40 * m_fin_mem)
rough = rough * (1.0 - 0.60 * m_heart_glow) + 0.24 * (0.60 * m_heart_glow)

metal = np.clip(0.12 + 0.08 * lum, 0.10, 0.22)
metal = metal * (1.0 - m_fin_mem) + 0.04 * m_fin_mem
metal = metal * (1.0 - m_heart_glow) + 0.02 * m_heart_glow

mr_rgb = np.stack([np.ones_like(rough), rough, metal], axis=-1)

# ---- 3. Controlled 2K Emissive Map ----
em = np.zeros((TEX_H, TEX_W, 3), dtype=np.float32)
em += heart_col * (m_heart_glow[:, :, None] * 1.05)
em += alb_fin * (m_fin_mem[:, :, None] * 0.24)
em += w_col * (m_whisker_glow[:, :, None] * 0.78)
em = np.clip(em, 0.0, 1.0)

alb_path = os.path.join(WORK_DIR, "cantor_albedo.png")
mr_path = os.path.join(WORK_DIR, "cantor_mr.png")
em_path = os.path.join(WORK_DIR, "cantor_emissive.png")

Image.fromarray((alb_out * 255).astype(np.uint8)).save(alb_path, optimize=True)
Image.fromarray((mr_rgb * 255).astype(np.uint8)).save(mr_path, optimize=True)
Image.fromarray((em * 255).astype(np.uint8)).save(em_path, optimize=True)
print("[build] Synthesized 2K Albedo, MR, and Emissive maps", flush=True)

# Rebuild clean Principled BSDF material
nodes.clear()
out_n = nodes.new("ShaderNodeOutputMaterial")
bsdf = nodes.new("ShaderNodeBsdfPrincipled")
bsdf.inputs["Emission Strength"].default_value = 1.15
links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

tex_alb = nodes.new("ShaderNodeTexImage")
tex_alb.image = bpy.data.images.load(alb_path)
tex_alb.image.colorspace_settings.name = "sRGB"
links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

tex_mr = nodes.new("ShaderNodeTexImage")
tex_mr.image = bpy.data.images.load(mr_path)
tex_mr.image.colorspace_settings.name = "Non-Color"
sep = nodes.new("ShaderNodeSeparateColor")
links.new(tex_mr.outputs["Color"], sep.inputs["Color"])
links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

tex_em = nodes.new("ShaderNodeTexImage")
tex_em.image = bpy.data.images.load(em_path)
tex_em.image.colorspace_settings.name = "sRGB"
links.new(tex_em.outputs["Color"], bsdf.inputs["Emission Color"])

mat.use_backface_culling = False

# 5. Build Organic Armature + Smooth Height/Region Blended Weights
arm_data = bpy.data.armatures.new("CantorArmature")
arm_obj = bpy.data.objects.new("CantorArmature", arm_data)
bpy.context.collection.objects.link(arm_obj)
bpy.context.view_layer.objects.active = arm_obj
bpy.ops.object.mode_set(mode="EDIT")

def add_bone(name, head, tail, parent=None):
    b = arm_data.edit_bones.new(name)
    b.head = Vector(head)
    b.tail = Vector(tail)
    if parent is not None:
        b.parent = parent
    return b

b_root  = add_bone("Root", (0.0, 0.0, 0.0), (0.0, 0.0, 0.16))
b_coil  = add_bone("CoilBase", (0.0, 0.0, 0.16), (0.04, 0.0, 0.42), b_root)
b_sp1   = add_bone("Spine1", (0.04, 0.0, 0.42), (0.08, 0.0, 0.80), b_coil)
b_sp2   = add_bone("Spine2", (0.08, 0.0, 0.80), (0.06, 0.0, 1.15), b_sp1)
b_ch    = add_bone("Chest", (0.06, 0.0, 1.15), (0.02, 0.0, 1.48), b_sp2)
b_neck  = add_bone("Neck", (0.02, 0.0, 1.48), (0.14, 0.0, 1.78), b_ch)
b_head  = add_bone("Head", (0.14, 0.0, 1.78), (0.38, 0.0, 1.70), b_neck)
b_fin_l = add_bone("DorsalLower", (-0.08, 0.0, 1.24), (-0.42, 0.0, 1.20), b_ch)
b_fin_u = add_bone("DorsalUpper", (-0.06, 0.0, 1.62), (-0.42, 0.0, 1.78), b_neck)

bpy.ops.object.mode_set(mode="OBJECT")

obj.parent = arm_obj
arm_mod = obj.modifiers.new(name="Armature", type="ARMATURE")
arm_mod.object = arm_obj

bone_names = ["CoilBase", "Spine1", "Spine2", "Chest", "Neck", "Head", "DorsalLower", "DorsalUpper"]
vgs = {n: obj.vertex_groups.new(name=n) for n in bone_names}

spine_z = [
    ("CoilBase", 0.14, 0.22),
    ("Spine1",   0.56, 0.22),
    ("Spine2",   0.96, 0.22),
    ("Chest",    1.30, 0.22),
    ("Neck",     1.60, 0.22),
    ("Head",     1.80, 0.24),
]

for v in obj.data.vertices:
    x, y, z = v.co.x, v.co.y, v.co.z
    ws = {}
    if z < 0.24:
        ws["CoilBase"] = 1.0
    else:
        for bn, zc, sig in spine_z:
            w = math.exp(-0.5 * ((z - zc) / sig) ** 2)
            if bn == "Head" and x > 0.16 and z > 1.05:
                w *= 2.2
            if bn == "CoilBase" and z > 0.55:
                w = 0.0
            ws[bn] = w
        if x < -0.10 and z > 0.95:
            fin_w = min(1.0, (-x - 0.10) / 0.25) * 0.45
            if z < 1.45:
                ws["DorsalLower"] = fin_w
            else:
                ws["DorsalUpper"] = fin_w
    tot = sum(ws.values())
    if tot <= 1e-8:
        vgs["CoilBase"].add([v.index], 1.0, "REPLACE")
    else:
        for bn, w in ws.items():
            nw = w / tot
            if nw > 0.005:
                vgs[bn].add([v.index], nw, "REPLACE")

# 6. Bake Idle, Walk, and Attack animations as NLA tracks
bpy.context.scene.render.fps = 30
bpy.context.view_layer.objects.active = arm_obj
bpy.ops.object.mode_set(mode="POSE")
for pb in arm_obj.pose.bones:
    pb.rotation_mode = "XYZ"

def make_action(name, n_frames, pose_fn):
    act = bpy.data.actions.new(name=name)
    arm_obj.animation_data_create()
    arm_obj.animation_data.action = act
    for f in range(n_frames + 1):
        t = (f / n_frames) * 2.0 * math.pi
        for pb in arm_obj.pose.bones:
            pb.location = (0.0, 0.0, 0.0)
            pb.rotation_euler = (0.0, 0.0, 0.0)
            pb.scale = (1.0, 1.0, 1.0)
        pose_fn(arm_obj.pose.bones, t)
        for pb in arm_obj.pose.bones:
            pb.keyframe_insert(data_path="rotation_euler", frame=f)
            if pb.name == "CoilBase":
                pb.keyframe_insert(data_path="location", frame=f)
    track = arm_obj.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, 0, act)
    strip.name = name
    arm_obj.animation_data.action = None
    return act

def idle_pose(pb, t):
    pb["Spine1"].rotation_euler = (0.02 * math.sin(t), 0.03 * math.cos(t), 0.04 * math.sin(t))
    pb["Spine2"].rotation_euler = (-0.02 * math.sin(t), 0.04 * math.sin(t), -0.03 * math.cos(t))
    pb["Chest"].rotation_euler  = (0.03 * math.cos(t), 0.04 * math.sin(t - 0.5), 0.02 * math.sin(t))
    pb["Neck"].rotation_euler   = (-0.03 * math.sin(t), 0.05 * math.cos(t - 0.6), 0.03 * math.sin(t))
    pb["Head"].rotation_euler   = (0.04 * math.sin(t - 0.8), 0.04 * math.sin(t), -0.04 * math.cos(t))
    pb["DorsalLower"].rotation_euler = (0.0, 0.0, 0.08 * math.sin(t - 0.4))
    pb["DorsalUpper"].rotation_euler = (0.0, 0.0, 0.10 * math.sin(t - 1.0))

def walk_pose(pb, t):
    pb["CoilBase"].location = (0.0, 0.04 * math.sin(t), 0.0)
    pb["CoilBase"].rotation_euler = (0.0, 0.0, 0.10 * math.sin(t))
    pb["Spine1"].rotation_euler = (0.0, 0.06, -0.14 * math.sin(t - 0.5))
    pb["Spine2"].rotation_euler = (0.0, 0.05, 0.14 * math.sin(t - 1.0))
    pb["Chest"].rotation_euler  = (0.0, 0.04 * math.cos(t), -0.10 * math.sin(t - 1.5))
    pb["Neck"].rotation_euler   = (0.0, -0.05 + 0.04 * math.sin(t), 0.08 * math.sin(t - 2.0))
    pb["Head"].rotation_euler   = (0.0, -0.04 * math.sin(t), -0.05 * math.sin(t - 2.2))
    pb["DorsalLower"].rotation_euler = (0.0, 0.0, 0.16 * math.sin(t - 1.2))
    pb["DorsalUpper"].rotation_euler = (0.0, 0.0, 0.20 * math.sin(t - 1.8))

def attack_pose(pb, t):
    u = t / (2.0 * math.pi)
    if u < 0.35:
        s = math.sin((u / 0.35) * math.pi * 0.5)
        pitch = -0.18 * s
        flare = 0.12 * s
    elif u < 0.65:
        s = math.sin(((u - 0.35) / 0.30) * math.pi)
        pitch = -0.18 * (1.0 - s) + 0.24 * s
        flare = 0.12 + 0.16 * s
    else:
        s = 1.0 - ((u - 0.65) / 0.35)
        pitch = 0.06 * s
        flare = 0.12 * s
    pb["Spine1"].rotation_euler = (0.0, pitch * 0.35, 0.0)
    pb["Spine2"].rotation_euler = (0.0, pitch * 0.50, 0.0)
    pb["Chest"].rotation_euler  = (0.0, pitch * 0.70, 0.0)
    pb["Neck"].rotation_euler   = (0.0, pitch * 0.55, 0.0)
    pb["Head"].rotation_euler   = (0.0, -pitch * 0.35, 0.0)
    pb["DorsalLower"].rotation_euler = (0.0, -flare, 0.14 * math.sin(t * 3.0))
    pb["DorsalUpper"].rotation_euler = (0.0, -flare * 1.2, 0.18 * math.sin(t * 3.0 - 0.5))

make_action("Idle", 60, idle_pose)
make_action("Walk", 40, walk_pose)
make_action("Attack", 45, attack_pose)

for pb in arm_obj.pose.bones:
    pb.location = (0.0, 0.0, 0.0)
    pb.rotation_euler = (0.0, 0.0, 0.0)
    pb.scale = (1.0, 1.0, 1.0)
bpy.ops.object.mode_set(mode="OBJECT")

# 7. Export GLB
bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format="GLB",
    export_texcoords=True,
    export_normals=True,
    export_materials="EXPORT",
    export_image_format="WEBP",
    export_image_quality=90,
    export_animations=True,
    export_nla_strips=True,
    export_skins=True,
    export_yup=True,
)
print(f"[build] Exported {OUT_GLB} ({os.path.getsize(OUT_GLB):,} bytes)", flush=True)
