"""Reproducible Blender 4.2.3 builder for Axiom Sentinel Turret (axiom_turret_sentinel.glb)."""
import os, math
import bpy, bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from PIL import Image, ImageFilter

BASE_GLB = "/workspace/starsim-99/axiom_turret_sentinel/candidates/trellis2_1536_s42.glb"
WORK_DIR = "/workspace/starsim-99/axiom_turret_sentinel/work"
OUT_GLB  = "/workspace/starsim-99/axiom_turret_sentinel/work/axiom_turret_sentinel.glb"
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

# Subtle silhouette match to concept plate
for v in obj.data.vertices:
    r = math.hypot(v.co.x, v.co.y)
    z = v.co.z
    if z > 1.12 and r > 0.17:
        t = min(1.0, max(0.0, (z - 1.12) / 0.85))
        t_sm = t * t * (3.0 - 2.0 * t)
        flare = 1.0 + 0.090 * t_sm
        v.co.x *= flare
        v.co.y *= flare
    if 1.32 < z < 1.66 and r > 0.28:
        v.co.z += 0.032
        v.co.x *= 1.035
        v.co.y *= 1.035
obj.data.update()

dec = obj.modifiers.new(name="Decimate", type="DECIMATE")
dec.decimate_type = "COLLAPSE"
dec.ratio = DECIMATE_RATIO
dec.use_collapse_triangulate = True
bpy.ops.object.modifier_apply(modifier=dec.name)
for p in obj.data.polygons:
    p.use_smooth = True

# Extract native 2K textures
orig_mat = obj.data.materials[0]
raw_alb_img, raw_mr_img = None, None
for n in orig_mat.node_tree.nodes:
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
    mr = np.full((H_tex, W_tex, 3), [1.0, 0.45, 0.50], dtype=np.float32)

# Fast BVHTree raytraced hemisphere AO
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
AO_DIST = 0.45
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
    vert_ao[i] = max(0.28, 1.0 - hits / N_RAYS)
bm.free()

S = 256
uv_layer = obj.data.uv_layers.active.data
ao_grid = np.zeros((S, S), dtype=np.float32)
ao_cnt = np.zeros((S, S), dtype=np.float32)
for poly in obj.data.polygons:
    for li in poly.loop_indices:
        vi = obj.data.loops[li].vertex_index
        uv = uv_layer[li].uv
        px = int(np.clip(uv.x * (S - 1), 0, S - 1))
        py = int(np.clip((1.0 - uv.y) * (S - 1), 0, S - 1))
        ao_grid[py, px] += vert_ao[vi]
        ao_cnt[py, px] += 1.0
valid = ao_cnt > 0
ao_grid[valid] /= ao_cnt[valid]
for _ in range(10):
    inv = ~valid
    if not inv.any(): break
    acc = np.zeros_like(ao_grid)
    cnt = np.zeros((S, S), dtype=np.float32)
    for dy, dx in ((-1,0),(1,0),(0,-1),(0,1)):
        sv = np.roll(valid, (dy, dx), axis=(0, 1))
        acc += np.roll(ao_grid, (dy, dx), axis=(0, 1)) * sv
        cnt += sv
    fill = inv & (cnt > 0)
    ao_grid[fill] = acc[fill] / cnt[fill]
    valid |= fill
ao_baked = np.array(Image.fromarray(np.clip(ao_grid * 255.0, 0, 255).astype(np.uint8)).resize((W_tex, H_tex), Image.BILINEAR).filter(ImageFilter.GaussianBlur(radius=1.5)), dtype=np.float32) / 255.0

r_c, g_c, b_c = alb[:, :, 0], alb[:, :, 1], alb[:, :, 2]
lum = 0.299 * r_c + 0.587 * g_c + 0.114 * b_c
raw_gold = np.clip((r_c - b_c - 0.012) * 6.5, 0.0, 1.0) * np.clip((g_c - b_c - 0.004) * 5.5, 0.0, 1.0) * np.clip((lum - 0.13) * 3.5, 0.0, 1.0)
raw_cyan = np.clip((b_c - r_c - 0.08) * 5.5, 0.0, 1.0) * np.clip((g_c - r_c - 0.03) * 5.5, 0.0, 1.0) * np.clip((b_c - 0.28) * 4.5, 0.0, 1.0)

def make_pbr_mat(name, alb_arr, orm_arr, emi_arr=None, emi_strength=1.5, tex_sz=2048):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nds = m.node_tree.nodes
    lks = m.node_tree.links
    nds.clear()
    out_n = nds.new("ShaderNodeOutputMaterial")
    bsdf = nds.new("ShaderNodeBsdfPrincipled")
    lks.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

    ap = os.path.join(WORK_DIR, f"{name}_alb.png")
    op = os.path.join(WORK_DIR, f"{name}_orm.png")
    im_a = Image.fromarray(np.clip(alb_arr * 255, 0, 255).astype(np.uint8))
    im_o = Image.fromarray(np.clip(orm_arr * 255, 0, 255).astype(np.uint8))
    if tex_sz < im_a.width:
        im_a = im_a.resize((tex_sz, tex_sz), Image.LANCZOS)
        im_o = im_o.resize((tex_sz, tex_sz), Image.LANCZOS)
    im_a.save(ap)
    im_o.save(op)

    t_a = nds.new("ShaderNodeTexImage")
    t_a.image = bpy.data.images.load(ap)
    lks.new(t_a.outputs["Color"], bsdf.inputs["Base Color"])

    t_o = nds.new("ShaderNodeTexImage")
    t_o.image = bpy.data.images.load(op)
    t_o.image.colorspace_settings.name = "Non-Color"
    sep = nds.new("ShaderNodeSeparateColor")
    lks.new(t_o.outputs["Color"], sep.inputs["Color"])
    lks.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    lks.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    grp = bpy.data.node_groups.get("glTF Settings")
    if grp is None:
        grp = bpy.data.node_groups.new("glTF Settings", "ShaderNodeTree")
        grp.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    gn = nds.new("ShaderNodeGroup")
    gn.node_tree = grp
    lks.new(sep.outputs["Red"], gn.inputs["Occlusion"])

    if emi_arr is not None:
        ep = os.path.join(WORK_DIR, f"{name}_emi.png")
        im_e = Image.fromarray(np.clip(emi_arr * 255, 0, 255).astype(np.uint8))
        if tex_sz < im_e.width: im_e = im_e.resize((tex_sz, tex_sz), Image.LANCZOS)
        im_e.save(ep)
        t_e = nds.new("ShaderNodeTexImage")
        t_e.image = bpy.data.images.load(ep)
        lks.new(t_e.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_strength
    return m

ao_ch = np.clip(0.60 + 0.40 * ao_baked, 0.52, 1.0)
gold_rgb = np.stack([
    np.clip(0.68 + lum * 0.30, 0.0, 1.0),
    np.clip(0.55 + lum * 0.26, 0.0, 1.0),
    np.clip(0.27 + lum * 0.18, 0.0, 1.0),
], axis=-1)

# Material 0: Base (dark obsidian + crisp gold trim + crisp cyan conduits & well)
obs_base_l = np.clip(np.power(np.clip(lum, 1e-4, 1.0), 0.90) * 0.80 + 0.025, 0.0, 1.0)
base_alb = np.stack([obs_base_l * 0.96, obs_base_l * 1.00, obs_base_l * 1.05], axis=-1)
base_alb = base_alb * (1.0 - raw_gold[:, :, None] * 0.85) + gold_rgb * (raw_gold[:, :, None] * 0.85)
base_alb[:, :, 0] = np.clip(base_alb[:, :, 0] * (1.0 - raw_cyan * 0.6) + 0.22 * raw_cyan, 0.0, 1.0)
base_alb[:, :, 1] = np.clip(base_alb[:, :, 1] * (1.0 - raw_cyan * 0.4) + 0.84 * raw_cyan, 0.0, 1.0)
base_alb[:, :, 2] = np.clip(base_alb[:, :, 2] * (1.0 - raw_cyan * 0.2) + 0.98 * raw_cyan, 0.0, 1.0)
base_orm = np.stack([ao_ch, np.clip(mr[:,:,1]*0.85 - raw_gold*0.20, 0.18, 0.78), np.clip(mr[:,:,2]*0.72 + raw_gold*0.50 + 0.15, 0.10, 0.92)], axis=-1)
base_emi = np.stack([raw_cyan * 0.22, raw_cyan * 0.84, raw_cyan * 1.00], axis=-1)
mat_base = make_pbr_mat("AxiomBase", base_alb, base_orm, base_emi, 1.6)

# Material 1: Pylon Blades (100% CLEAN dark charcoal obsidian + warm brushed gold bevels/tips, ZERO cyan blotches!)
obs_bl_l = np.clip(np.power(np.clip(lum, 1e-4, 1.0), 0.92) * 0.72 + 0.022, 0.0, 1.0)
blade_alb = np.stack([obs_bl_l * 0.96, obs_bl_l * 0.99, obs_bl_l * 1.04], axis=-1)
blade_alb = blade_alb * (1.0 - raw_gold[:, :, None] * 0.88) + gold_rgb * (raw_gold[:, :, None] * 0.88)
blade_orm = np.stack([ao_ch, np.clip(mr[:,:,1]*0.78 - raw_gold*0.22, 0.18, 0.72), np.clip(mr[:,:,2]*0.70 + raw_gold*0.55 + 0.18, 0.15, 0.92)], axis=-1)
mat_blades = make_pbr_mat("AxiomBlades", blade_alb, blade_orm, None, 0.0)

# Material 2: Brushed Antique Gold Halo Ring
halo_gold_rgb = np.stack([np.clip(0.72 + lum * 0.26, 0.0, 1.0), np.clip(0.58 + lum * 0.24, 0.0, 1.0), np.clip(0.30 + lum * 0.16, 0.0, 1.0)], axis=-1)
halo_alb = halo_gold_rgb * 0.92 + alb * 0.08
halo_orm = np.stack([ao_ch, np.full_like(ao_ch, 0.34), np.full_like(ao_ch, 0.72)], axis=-1)
halo_emi = np.stack([raw_cyan * 0.18, raw_cyan * 0.72, raw_cyan * 0.95], axis=-1)
mat_halo = make_pbr_mat("AxiomGoldHalo", halo_alb, halo_orm, halo_emi, 1.2, tex_sz=1024)

# Material 3: Faceted Icy-Cyan Central Crystal (clean faceted contrast, no white blowout!)
cryst_f = np.clip((lum - 0.10) * 1.30, 0.22, 0.92)
cryst_alb = np.stack([0.16 * cryst_f, 0.68 * cryst_f, 0.96 * cryst_f], axis=-1)
cryst_orm = np.stack([np.ones_like(ao_ch), np.full_like(ao_ch, 0.14), np.full_like(ao_ch, 0.08)], axis=-1)
em_c = np.clip(0.18 + 0.42 * cryst_f, 0.16, 0.62)
cryst_emi = np.stack([em_c * 0.22, em_c * 0.82, em_c * 1.00], axis=-1)
mat_crystal = make_pbr_mat("AxiomCrystal", cryst_alb, cryst_orm, cryst_emi, 1.75, tex_sz=1024)

# Assign 4 clean material slots directly by 3D polygon center (ZERO UV bleed!)
obj.data.materials.clear()
obj.data.materials.append(mat_base)     # 0
obj.data.materials.append(mat_blades)   # 1
obj.data.materials.append(mat_halo)     # 2
obj.data.materials.append(mat_crystal)  # 3

for p in obj.data.polygons:
    c = p.center
    r = math.hypot(c.x, c.y)
    if 0.96 <= c.z <= 1.72 and r < 0.215:
        p.material_index = 3  # Crystal
    elif 1.34 <= c.z <= 1.68 and r >= 0.275:
        p.material_index = 2  # Gold Halo
    elif c.z >= 0.46:
        p.material_index = 1  # Clean Obsidian Blades + Gold Tips
    else:
        p.material_index = 0  # Octagonal Base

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
    lambda x, y, z: (0.96 <= z <= 1.72) and (math.hypot(x, y) < 0.215),
    pivot=(0.0, 0.0, 1.38)
)
yaw_obj = split_by_pred(
    obj, "TurretYaw",
    lambda x, y, z: z >= 0.46,
    pivot=(0.0, 0.0, 0.46)
)
obj.name = "Base"

if yaw_obj:
    yaw_obj.rotation_mode = "XYZ"
    yaw_obj.parent = obj
    yaw_obj.location = Vector((0.0, 0.0, 0.46))
if pitch_obj and yaw_obj:
    pitch_obj.rotation_mode = "XYZ"
    pitch_obj.parent = yaw_obj
    pitch_obj.location = Vector((0.0, 0.0, 1.38 - 0.46))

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
        strip.action_frame_end = n_frames
        ob.animation_data.action = None

base_yaw_z = 0.46
base_pitch_z = 1.38 - 0.46

def idle_keys(f, t):
    s = math.sin(2.0 * math.pi * t)
    if yaw_obj:
        yaw_obj.location = Vector((0.0, 0.0, base_yaw_z + 0.025 * s))
        yaw_obj.rotation_euler = (0.0, 0.0, 0.06 * s)
        yaw_obj.keyframe_insert("location", frame=f)
        yaw_obj.keyframe_insert("rotation_euler", frame=f)
    if pitch_obj:
        sc_p = 1.0 + 0.03 * s
        pitch_obj.location = Vector((0.0, 0.0, base_pitch_z + 0.015 * math.sin(4.0 * math.pi * t)))
        pitch_obj.scale = Vector((sc_p, sc_p, sc_p))
        pitch_obj.keyframe_insert("location", frame=f)
        pitch_obj.keyframe_insert("scale", frame=f)

def attack_keys(f, t):
    pulse = math.exp(-((t - 0.35) / 0.12) ** 2)
    recoil = math.exp(-((t - 0.42) / 0.15) ** 2)
    if yaw_obj:
        yaw_obj.location = Vector((-0.03 * recoil, 0.0, base_yaw_z + 0.04 * pulse))
        yaw_obj.rotation_euler = (0.0, 0.0, 0.0)
        yaw_obj.keyframe_insert("location", frame=f)
        yaw_obj.keyframe_insert("rotation_euler", frame=f)
    if pitch_obj:
        sc_p = 1.0 + 0.14 * pulse
        pitch_obj.location = Vector((0.02 * pulse, 0.0, base_pitch_z))
        pitch_obj.scale = Vector((sc_p, sc_p, sc_p))
        pitch_obj.keyframe_insert("location", frame=f)
        pitch_obj.keyframe_insert("scale", frame=f)

bake_clip("Idle", 60, idle_keys)
bake_clip("Attack", 30, attack_keys)

if yaw_obj:
    yaw_obj.location = Vector((0.0, 0.0, base_yaw_z))
    yaw_obj.rotation_euler = (0.0, 0.0, 0.0)
if pitch_obj:
    pitch_obj.location = Vector((0.0, 0.0, base_pitch_z))
    pitch_obj.scale = Vector((1.0, 1.0, 1.0))

# Remove unused material slots per object so GLB stays compact (<= 8 MiB!)
for ob in (obj, yaw_obj, pitch_obj):
    if ob is None or ob.type != "MESH": continue
    used = {p.material_index for p in ob.data.polygons}
    old_mats = list(ob.data.materials)
    remap = {}
    new_mats = []
    for idx, m in enumerate(old_mats):
        if idx in used:
            remap[idx] = len(new_mats)
            new_mats.append(m)
    old_indices = [p.material_index for p in ob.data.polygons]
    ob.data.materials.clear()
    for m in new_mats:
        ob.data.materials.append(m)
    for p, oi in zip(ob.data.polygons, old_indices):
        p.material_index = remap[oi]

bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format="GLB",
    export_apply=False,
    export_animations=True,
    export_animation_mode="NLA_TRACKS",
    export_nla_strips_merged_animation_name="",
    export_yup=True,
    export_image_format="WEBP",
    export_image_quality=88,
)
total_tris = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
print(f"[axiom_turret_sentinel_v7] EXPORTED {OUT_GLB} ({os.path.getsize(OUT_GLB):,} bytes, {total_tris} tris)")
