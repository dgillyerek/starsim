"""Reproducible Blender 4.2.3 builder for Vanguard Bastion Turret (vanguard_turret_bastion.glb)."""
import os, math
import bpy, bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from PIL import Image, ImageFilter

BASE_GLB = "/workspace/starsim-99/vanguard_turret_bastion/candidates/trellis2_1536_s42.glb"
WORK_DIR = "/workspace/starsim-99/vanguard_turret_bastion/work"
OUT_GLB  = "/workspace/starsim-99/vanguard_turret_bastion/work/vanguard_turret_bastion.glb"
TARGET_XY_EXTENT = 2.0
DECIMATE_RATIO = 0.42

os.makedirs(WORK_DIR, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=BASE_GLB)

meshes = [o for o in bpy.data.objects if o.type == "MESH"]
obj = meshes[0]
bpy.context.view_layer.objects.active = obj
obj.select_set(True)
bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
for o in list(bpy.data.objects):
    if o != obj:
        bpy.data.objects.remove(o, do_unlink=True)

mw = obj.matrix_world.copy()
obj.matrix_world.identity()
for v in obj.data.vertices:
    c = mw @ v.co
    v.co = Vector((-c.y, c.x, c.z))

coords = np.array([v.co[:] for v in obj.data.vertices], dtype=np.float64)
mins, maxs = coords.min(axis=0), coords.max(axis=0)
ext_xy = max(maxs[0] - mins[0], maxs[1] - mins[1])
sc = TARGET_XY_EXTENT / ext_xy
cx = 0.5 * (mins[0] + maxs[0])
cy = 0.5 * (mins[1] + maxs[1])
cz = mins[2]
for v in obj.data.vertices:
    v.co.x = (v.co.x - cx) * sc
    v.co.y = (v.co.y - cy) * sc
    v.co.z = (v.co.z - cz) * sc
obj.data.update()

dec = obj.modifiers.new(name="Decimate", type="DECIMATE")
dec.decimate_type = "COLLAPSE"
dec.ratio = DECIMATE_RATIO
dec.use_collapse_triangulate = True
bpy.ops.object.modifier_apply(modifier=dec.name)
for p in obj.data.polygons:
    p.use_smooth = True

mat = obj.data.materials[0]
mat.name = "VanguardBastionPBR"
nodes = mat.node_tree.nodes
links = mat.node_tree.links

raw_alb_img, raw_mr_img = None, None
for n in nodes:
    if n.type == "TEX_IMAGE" and n.image is not None:
        for out in n.outputs:
            for l in out.links:
                if l.to_socket.name == "Base Color":
                    raw_alb_img = n.image
                elif l.to_socket.name in ("Roughness", "Metallic") or l.to_node.type == "SEPARATE_COLOR":
                    raw_mr_img = n.image
assert raw_alb_img is not None

raw_alb_path = os.path.join(WORK_DIR, "raw_albedo.png")
raw_alb_img.filepath_raw = raw_alb_path
raw_alb_img.file_format = "PNG"
raw_alb_img.save()
alb = np.array(Image.open(raw_alb_path).convert("RGB"), dtype=np.float32) / 255.0
H_tex, W_tex, _ = alb.shape

if raw_mr_img is not None:
    raw_mr_path = os.path.join(WORK_DIR, "raw_mr.png")
    raw_mr_img.filepath_raw = raw_mr_path
    raw_mr_img.file_format = "PNG"
    raw_mr_img.save()
    mr = np.array(Image.open(raw_mr_path).convert("RGB").resize((W_tex, H_tex), Image.BILINEAR), dtype=np.float32) / 255.0
else:
    mr = np.full((H_tex, W_tex, 3), [1.0, 0.55, 0.35], dtype=np.float32)

# Fast BVHTree raytraced hemisphere AO (16 rays/vert)
bm = bmesh.new()
bm.from_mesh(obj.data)
bm.verts.ensure_lookup_table()
bm.normal_update()
bvh = BVHTree.FromBMesh(bm)
N_RAYS = 16
rays_local = []
ga = math.pi * (3.0 - math.sqrt(5.0))
for k in range(N_RAYS):
    z_r = (k + 0.5) / N_RAYS
    r_r = math.sqrt(max(0.0, 1.0 - z_r * z_r))
    th = ga * k
    rays_local.append((r_r * math.cos(th), r_r * math.sin(th), z_r))

vert_ao = np.ones(len(bm.verts), dtype=np.float32)
AO_DIST = 0.40
for i, v in enumerate(bm.verts):
    n = v.normal
    if n.length < 1e-6: continue
    up = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    t1 = n.cross(up).normalized()
    t2 = n.cross(t1)
    orig = v.co + n * 0.004
    hits = 0.0
    for rx, ry, rz in rays_local:
        d = t1 * rx + t2 * ry + n * rz
        loc, _, _, dist = bvh.ray_cast(orig, d, AO_DIST)
        if loc is not None:
            hits += 1.0 - (dist / AO_DIST) * 0.5
        elif orig.z + d.z * AO_DIST < 0.0:
            gd = -orig.z / min(d.z, -1e-4)
            if 0.0 < gd < AO_DIST:
                hits += (1.0 - (gd / AO_DIST) * 0.5) * 0.55
    vert_ao[i] = max(0.25, 1.0 - hits / N_RAYS)
bm.free()

S = 256
uv_layer = obj.data.uv_layers.active.data
grid_xyz = np.zeros((S, S, 3), dtype=np.float32)
ao_grid = np.zeros((S, S), dtype=np.float32)
grid_cnt = np.zeros((S, S), dtype=np.float32)
for poly in obj.data.polygons:
    for li in poly.loop_indices:
        vi = obj.data.loops[li].vertex_index
        v = obj.data.vertices[vi].co
        uv = uv_layer[li].uv
        px = int(np.clip(uv.x * (S - 1), 0, S - 1))
        py = int(np.clip((1.0 - uv.y) * (S - 1), 0, S - 1))
        grid_xyz[py, px] += (v.x, v.y, v.z)
        ao_grid[py, px] += vert_ao[vi]
        grid_cnt[py, px] += 1.0
valid = grid_cnt > 0
grid_xyz[valid] /= grid_cnt[valid, None]
ao_grid[valid] /= grid_cnt[valid]
for _ in range(10):
    inv = ~valid
    if not inv.any(): break
    acc_x = np.zeros_like(grid_xyz)
    acc_a = np.zeros_like(ao_grid)
    cnt = np.zeros((S, S), dtype=np.float32)
    for dy, dx in ((-1,0),(1,0),(0,-1),(0,1)):
        sv = np.roll(valid, (dy, dx), axis=(0, 1))
        acc_x += np.roll(grid_xyz, (dy, dx), axis=(0, 1)) * sv[:, :, None]
        acc_a += np.roll(ao_grid, (dy, dx), axis=(0, 1)) * sv
        cnt += sv
    fill = inv & (cnt > 0)
    grid_xyz[fill] = acc_x[fill] / cnt[fill, None]
    ao_grid[fill] = acc_a[fill] / cnt[fill]
    valid |= fill

xyz_full = np.array(Image.fromarray(np.clip((grid_xyz + 1.5) / 4.0 * 255.0, 0, 255).astype(np.uint8)).resize((W_tex, H_tex), Image.BILINEAR), dtype=np.float32) / 255.0 * 4.0 - 1.5
gx, gy, gz = xyz_full[:, :, 0], xyz_full[:, :, 1], xyz_full[:, :, 2]
ao_baked = np.array(Image.fromarray(np.clip(ao_grid * 255.0, 0, 255).astype(np.uint8)).resize((W_tex, H_tex), Image.BILINEAR).filter(ImageFilter.GaussianBlur(radius=1.5)), dtype=np.float32) / 255.0

r_c, g_c, b_c = alb[:, :, 0], alb[:, :, 1], alb[:, :, 2]
lum = 0.299 * r_c + 0.587 * g_c + 0.114 * b_c
sat = np.maximum(np.maximum(r_c, g_c), b_c) - np.minimum(np.minimum(r_c, g_c), b_c)

white_armor = np.clip((lum - 0.36) * 2.8, 0.0, 1.0) * np.clip((0.18 - sat) * 7.0, 0.0, 1.0)
cobalt = np.clip((b_c - r_c - 0.06) * 4.5, 0.0, 1.0) * np.clip((b_c - g_c - 0.01) * 4.5, 0.0, 1.0)
dark_metal = np.clip((0.35 - lum) * 3.5, 0.0, 1.0) * (1.0 - cobalt)

# Clean weathered warm military off-white & steel-slate blue (no double-AO darkening!)
alb_out = alb.copy()
warm_scale = np.stack([
    1.0 - white_armor * 0.09,
    1.0 - white_armor * 0.10,
    1.0 - white_armor * 0.14,
], axis=-1)
alb_out *= warm_scale

# Slightly desaturate cobalt blue toward concept's weathered steel-slate blue
blue_lum = 0.30 * alb_out[:, :, 0] + 0.55 * alb_out[:, :, 1] + 0.15 * alb_out[:, :, 2]
alb_out[:, :, 0] = alb_out[:, :, 0] * (1.0 - cobalt * 0.16) + blue_lum * (cobalt * 0.14)
alb_out[:, :, 1] = alb_out[:, :, 1] * (1.0 - cobalt * 0.12) + blue_lum * (cobalt * 0.12)
alb_out[:, :, 2] = alb_out[:, :, 2] * (1.0 - cobalt * 0.22) + blue_lum * (cobalt * 0.10)

# Subtle warm base dust
base_dust = np.clip((0.22 - gz) / 0.22, 0.0, 1.0) * 0.10
alb_out[:, :, 0] = alb_out[:, :, 0] * (1.0 - base_dust) + 0.28 * base_dust
alb_out[:, :, 1] = alb_out[:, :, 1] * (1.0 - base_dust) + 0.26 * base_dust
alb_out[:, :, 2] = alb_out[:, :, 2] * (1.0 - base_dust) + 0.23 * base_dust
alb_out = np.clip(alb_out, 0.0, 1.0)

# Emissive: crisp cyan bunker rim slits + warm amber interior ports (antenna beacon is its own emissive mesh!)
cyan_slit = np.clip((g_c - r_c - 0.02) * 7.0, 0.0, 1.0) * np.clip((b_c - r_c - 0.04) * 7.0, 0.0, 1.0) * np.clip((lum - 0.34) * 3.5, 0.0, 1.0)
cyan_slit *= np.where((gz > 0.48) & (gz < 0.68), 1.25, 0.15)
cyan_slit = np.clip(cyan_slit, 0.0, 1.0)
amber_glow = np.clip((r_c - b_c - 0.15) * 4.0, 0.0, 1.0) * np.clip((g_c - b_c - 0.04) * 4.0, 0.0, 1.0) * np.clip((lum - 0.32) * 2.5, 0.0, 1.0)
amber_win = np.where((gz > 0.18) & (gz < 0.56), amber_glow * 0.70, 0.0)

emis = np.zeros_like(alb)
emis[:, :, 0] = np.clip(cyan_slit * 0.25 + amber_win * 1.00, 0.0, 1.0)
emis[:, :, 1] = np.clip(cyan_slit * 0.90 + amber_win * 0.55, 0.0, 1.0)
emis[:, :, 2] = np.clip(cyan_slit * 1.00 + amber_win * 0.10, 0.0, 1.0)

# ORM: real BVHTree AO in Red, matte armor roughness in Green, metallic in Blue
ao = np.clip(0.58 + 0.42 * ao_baked, 0.50, 1.0)
rough = np.clip(mr[:, :, 1] * 0.92 + white_armor * 0.20 + cobalt * 0.16 - dark_metal * 0.12, 0.28, 0.88)
metal = np.clip(mr[:, :, 2] * 0.72 - white_armor * 0.28 - cobalt * 0.20 + dark_metal * 0.26, 0.04, 0.86)
orm = np.stack([ao, rough, metal], axis=-1)

alb_path = os.path.join(WORK_DIR, "vanguard_albedo_v3.png")
orm_path = os.path.join(WORK_DIR, "vanguard_orm_v3.png")
emi_path = os.path.join(WORK_DIR, "vanguard_emissive_v3.png")
Image.fromarray(np.clip(alb_out * 255, 0, 255).astype(np.uint8)).save(alb_path)
Image.fromarray(np.clip(orm * 255, 0, 255).astype(np.uint8)).save(orm_path)
Image.fromarray(np.clip(emis * 255, 0, 255).astype(np.uint8)).save(emi_path)

nodes.clear()
out_n = nodes.new("ShaderNodeOutputMaterial")
bsdf = nodes.new("ShaderNodeBsdfPrincipled")
links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

t_alb = nodes.new("ShaderNodeTexImage")
t_alb.image = bpy.data.images.load(alb_path)
links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

t_orm = nodes.new("ShaderNodeTexImage")
t_orm.image = bpy.data.images.load(orm_path)
t_orm.image.colorspace_settings.name = "Non-Color"
sep = nodes.new("ShaderNodeSeparateColor")
links.new(t_orm.outputs["Color"], sep.inputs["Color"])
links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

gltf_ao_grp = bpy.data.node_groups.new("glTF Settings", "ShaderNodeTree")
gltf_ao_grp.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
gn = nodes.new("ShaderNodeGroup")
gn.node_tree = gltf_ao_grp
links.new(sep.outputs["Red"], gn.inputs["Occlusion"])

t_emi = nodes.new("ShaderNodeTexImage")
t_emi.image = bpy.data.images.load(emi_path)
links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
bsdf.inputs["Emission Strength"].default_value = 2.0

def split_by_pred(src_obj, name, pred_fn, pivot):
    bpy.ops.object.select_all(action="DESELECT")
    src_obj.select_set(True)
    bpy.context.view_layer.objects.active = src_obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.object.mode_set(mode="OBJECT")
    mesh = src_obj.data
    cnt = 0
    for p in mesh.polygons:
        c = p.center
        if pred_fn(c.x, c.y, c.z):
            p.select = True
            cnt += 1
    if cnt == 0:
        return None
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.separate(type="SELECTED")
    bpy.ops.object.mode_set(mode="OBJECT")
    new_obj = [o for o in bpy.context.selected_objects if o != src_obj][0]
    new_obj.name = name
    px, py, pz = pivot
    for v in new_obj.data.vertices:
        v.co.x -= px
        v.co.y -= py
        v.co.z -= pz
    new_obj.data.update()
    new_obj.location = Vector((px, py, pz))
    return new_obj

pitch_obj = split_by_pred(
    obj, "TurretPitch",
    lambda x, y, z: (z >= 0.78) and (x >= 0.24) and (abs(y) <= 0.34),
    pivot=(0.24, 0.0, 0.96)
)
yaw_obj = split_by_pred(
    obj, "TurretYaw",
    lambda x, y, z: z >= 0.73,
    pivot=(0.0, 0.0, 0.73)
)
obj.name = "Base"

# Add crisp glowing orange-amber beacon light at the exact tip of the rear-left antenna (-0.35, -0.314, 1.258)
bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.015, location=(-0.35, -0.314, 1.258))
beacon = bpy.context.active_object
beacon.name = "AntennaBeacon"
bmat = bpy.data.materials.new("VanguardBeaconEmissive")
bmat.use_nodes = True
bbsdf = bmat.node_tree.nodes.get("Principled BSDF")
bbsdf.inputs["Base Color"].default_value = (1.0, 0.62, 0.14, 1.0)
bbsdf.inputs["Emission Color"].default_value = (1.0, 0.55, 0.10, 1.0)
bbsdf.inputs["Emission Strength"].default_value = 3.5
bbsdf.inputs["Roughness"].default_value = 0.2
beacon.data.materials.append(bmat)

# Add crisp glowing cyan bunker-rim slit lights (3 on +Z left-front wall, 2 on +X right-front wall)
cmat = bpy.data.materials.new("VanguardCyanSlitEmissive")
cmat.use_nodes = True
cbsdf = cmat.node_tree.nodes.get("Principled BSDF")
cbsdf.inputs["Base Color"].default_value = (0.35, 0.90, 1.0, 1.0)
cbsdf.inputs["Emission Color"].default_value = (0.30, 0.88, 1.0, 1.0)
cbsdf.inputs["Emission Strength"].default_value = 2.6
cbsdf.inputs["Roughness"].default_value = 0.2

slit_specs = [
    # (+Z left-front wall slits at y ~ 0.84, z ~ 0.56)
    ((-0.44, 0.845, 0.565), (0.13, 0.015, 0.022)),
    (( 0.00, 0.855, 0.565), (0.14, 0.015, 0.022)),
    (( 0.44, 0.845, 0.565), (0.13, 0.015, 0.022)),
    # (+X right-front wall slits at x ~ 0.85, z ~ 0.56)
    ((0.855,  0.34, 0.565), (0.015, 0.14, 0.022)),
    ((0.855, -0.34, 0.565), (0.015, 0.14, 0.022)),
]
for idx, (loc, sc_s) in enumerate(slit_specs):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    sl = bpy.context.active_object
    sl.name = f"CyanSlit_{idx}"
    sl.scale = sc_s
    bpy.ops.object.transform_apply(scale=True)
    sl.data.materials.append(cmat)
    sl.parent = obj

if yaw_obj:
    yaw_obj.rotation_mode = "XYZ"
    yaw_obj.parent = obj
    yaw_obj.location = Vector((0.0, 0.0, 0.73))
    beacon.parent = yaw_obj
    beacon.location = Vector((-0.35, -0.314, 1.258 - 0.73))
if pitch_obj and yaw_obj:
    pitch_obj.rotation_mode = "XYZ"
    pitch_obj.parent = yaw_obj
    pitch_obj.location = Vector((0.24, 0.0, 0.96 - 0.73))

# Bake Idle and Attack clips — ensure BOTH tracks export cleanly in Blender 4.2 glTF!
bpy.context.scene.render.fps = 30
def bake_clip(clip_name, n_frames, key_fn):
    for ob in (yaw_obj, pitch_obj):
        if ob is None: continue
        if not ob.animation_data: ob.animation_data_create()
        act = bpy.data.actions.new(name=f"{clip_name}_{ob.name}")
        ob.animation_data.action = act
    for f in range(n_frames + 1):
        t = f / n_frames
        key_fn(f, t)
    for ob in (yaw_obj, pitch_obj):
        if ob is None: continue
        act = ob.animation_data.action
        track = ob.animation_data.nla_tracks.new()
        track.name = clip_name
        strip = track.strips.new(clip_name, 0, act)
        strip.action_frame_start = 0
        strip.action_frame_end = n_frames
        ob.animation_data.action = None

pitch_rest = Vector((0.24, 0.0, 0.96 - 0.73))
yaw_rest = Vector((0.0, 0.0, 0.73))

def idle_keys(f, t):
    s = math.sin(2.0 * math.pi * t)
    if yaw_obj:
        yaw_obj.location = yaw_rest
        yaw_obj.rotation_euler = (0.0, 0.0, 0.12 * s)
        yaw_obj.keyframe_insert("location", frame=f)
        yaw_obj.keyframe_insert("rotation_euler", frame=f)
    if pitch_obj:
        pitch_obj.location = pitch_rest
        pitch_obj.rotation_euler = (0.0, 0.025 * math.sin(4.0 * math.pi * t), 0.0)
        pitch_obj.keyframe_insert("location", frame=f)
        pitch_obj.keyframe_insert("rotation_euler", frame=f)

def attack_keys(f, t):
    r1 = math.exp(-((t - 0.20) / 0.09) ** 2)
    r2 = math.exp(-((t - 0.60) / 0.09) ** 2)
    rec = max(r1, r2)
    if yaw_obj:
        yaw_obj.location = yaw_rest + Vector((-0.015 * rec, 0.0, 0.0))
        yaw_obj.rotation_euler = (0.0, 0.0, 0.0)
        yaw_obj.keyframe_insert("location", frame=f)
        yaw_obj.keyframe_insert("rotation_euler", frame=f)
    if pitch_obj:
        pitch_obj.location = pitch_rest + Vector((-0.09 * rec, 0.0, 0.0))
        pitch_obj.rotation_euler = (0.0, -0.04 * rec, 0.0)
        pitch_obj.keyframe_insert("location", frame=f)
        pitch_obj.keyframe_insert("rotation_euler", frame=f)

bake_clip("Idle", 60, idle_keys)
bake_clip("Attack", 24, attack_keys)

if yaw_obj:
    yaw_obj.location = yaw_rest
    yaw_obj.rotation_euler = (0.0, 0.0, 0.0)
if pitch_obj:
    pitch_obj.location = pitch_rest
    pitch_obj.rotation_euler = (0.0, 0.0, 0.0)

bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format="GLB",
    export_apply=False,
    export_animations=True,
    export_animation_mode="NLA_TRACKS",
    export_nla_strips_merged_animation_name="",
    export_yup=True,
    export_image_format="WEBP",
    export_image_quality=92,
)
total_tris = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
print(f"[vanguard_turret_bastion_v5] EXPORTED {OUT_GLB} ({os.path.getsize(OUT_GLB):,} bytes, {total_tris} tris)")
