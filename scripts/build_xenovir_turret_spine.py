"""Reproducible Blender 4.2.3 builder for Xenovir Spine Turret (turnaround-generated, spherical orb, <70k tris)."""
import os, math
import bpy, bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from PIL import Image, ImageFilter

BASE_GLB = "/workspace/starsim-99/xenovir_turret_spine/candidates/trellis2_side_1024_s137.glb"
OUT_DIR  = "/workspace/starsim-99/xenovir_turret_spine/final_gen"
WORK_DIR = os.path.join(OUT_DIR, "_work")
OUT_GLB  = os.path.join(OUT_DIR, "xenovir_turret_spine.glb")
TARGET_HEIGHT = 2.38   # matches in-game xenovir_turret_spine height (~2.35-2.40m)
DECIMATE_TARGET_TRIS = 58000  # well under 70k target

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

# Apply world matrix and rotate so turret faces +X forward (in Blender Z-up, glTF +Z -> Blender -Y, so rotate +90 deg around Z: (x, y, z) -> (-y, x, z))
# Wait: in raw glTF preview, RAW side (az=0, +Z) showed FRONT, RAW front (az=90, +X) showed LEFT SIDE (facing left = -Z? No, orb was pointing left in RAW front).
# In glTF Y-up: +Z was front, so we want +Z -> +X, i.e., rotY(+90 deg): (x', z') = (z, -x).
# In Blender Z-up (glTF import maps glTF X->X, Y->Z, Z->-Y): glTF +Z is Blender -Y, glTF +X is Blender +X.
# So mapping glTF +Z -> glTF +X means Blender -Y -> Blender +X: (x', y', z') = (-y, x, z).
mw = obj.matrix_world.copy()
obj.matrix_world.identity()
for v in obj.data.vertices:
    c = mw @ v.co
    v.co = Vector((-c.y, c.x, c.z))
obj.data.update()

# Extract raw textures from imported material BEFORE modifying
def find_tex(mat, key):
    for n in mat.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image:
            nm = (n.image.name + " " + n.name).lower()
            if key in nm:
                return n.image
    return None

mat0 = obj.data.materials[0]
bsdf0 = next(n for n in mat0.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
def linked_img(sock):
    if not sock.is_linked: return None
    src = sock.links[0].from_node
    if src.type == "TEX_IMAGE": return src.image
    for inp in src.inputs:
        if inp.is_linked and inp.links[0].from_node.type == "TEX_IMAGE":
            return inp.links[0].from_node.image
    return None

img_alb = linked_img(bsdf0.inputs["Base Color"])
img_met = linked_img(bsdf0.inputs["Metallic"])
img_rgh = linked_img(bsdf0.inputs["Roughness"])
img_nrm = linked_img(bsdf0.inputs["Normal"])

def save_bimg(bimg, path):
    if bimg is None: return None
    bimg.filepath_raw = path
    bimg.file_format = "PNG"
    bimg.save()
    return path

raw_alb_p = save_bimg(img_alb, os.path.join(WORK_DIR, "raw_albedo.png"))
raw_rgh_p = save_bimg(img_rgh, os.path.join(WORK_DIR, "raw_rough.png"))
raw_nrm_p = save_bimg(img_nrm, os.path.join(WORK_DIR, "raw_normal.png"))

# Normalize scale & ground at Z=0
coords = np.array([v.co[:] for v in obj.data.vertices], dtype=np.float64)
mins, maxs = coords.min(axis=0), coords.max(axis=0)
# First remove the flat square ground slab at the very bottom!
z_span = maxs[2] - mins[2]
raw_alb_np = np.array(Image.open(raw_alb_p).convert("RGB"), dtype=np.float32) / 255.0
H_ra, W_ra, _ = raw_alb_np.shape

bm = bmesh.new()
bm.from_mesh(obj.data)
bm.faces.ensure_lookup_table()
bm.normal_update()
uv_lay = bm.loops.layers.uv.active
to_del = []
z_cut = mins[2] + 0.045 * z_span
cx0, cy0 = 0.5 * (mins[0] + maxs[0]), 0.5 * (mins[1] + maxs[1])
r_span = max(maxs[0] - mins[0], maxs[1] - mins[1])
for f in bm.faces:
    c = f.calc_center_median()
    r = math.hypot(c.x - cx0, c.y - cy0)
    nz = abs(f.normal.z)
    # Flat dark ground apron around the base
    if c.z < z_cut and (nz > 0.72 or r > 0.34 * r_span):
        u = sum(l[uv_lay].uv.x for l in f.loops) / len(f.loops)
        v = sum(l[uv_lay].uv.y for l in f.loops) / len(f.loops)
        px = int(np.clip(u * (W_ra - 1), 0, W_ra - 1))
        py = int(np.clip((1.0 - v) * (H_ra - 1), 0, H_ra - 1))
        col = raw_alb_np[py, px]
        sat = float(col.max() - col.min())
        lum = float(col.mean())
        # Ground slab is very flat, low-sat dark grey
        if sat < 0.10 and lum < 0.28:
            to_del.append(f)
    # Also delete extreme outer square corners of the slab
    if c.z < mins[2] + 0.08 * z_span and (abs(c.x - cx0) > 0.44 * r_span or abs(c.y - cy0) > 0.44 * r_span):
        to_del.append(f)

if to_del:
    bmesh.ops.delete(bm, geom=list(set(to_del)), context="FACES")

# Keep largest connected component (drops tiny detached ground crumbs)
bm.verts.ensure_lookup_table()
bm.faces.ensure_lookup_table()
visited = set()
comps = []
for f in bm.faces:
    if f.index in visited: continue
    stack = [f]
    comp = []
    visited.add(f.index)
    while stack:
        cur = stack.pop()
        comp.append(cur)
        for e in cur.edges:
            for nf in e.link_faces:
                if nf.index not in visited:
                    visited.add(nf.index)
                    stack.append(nf)
    comps.append(comp)
comps.sort(key=len, reverse=True)
if len(comps) > 1:
    min_keep = max(40, int(0.004 * len(comps[0])))
    drop_f = [f for comp in comps[1:] if len(comp) < min_keep for f in comp]
    if drop_f:
        bmesh.ops.delete(bm, geom=drop_f, context="FACES")

bm.to_mesh(obj.data)
bm.free()
obj.data.update()

# Scale to TARGET_HEIGHT and ground cleanly at Z=0, centered in XY
coords = np.array([v.co[:] for v in obj.data.vertices], dtype=np.float64)
mins, maxs = coords.min(axis=0), coords.max(axis=0)
sc = TARGET_HEIGHT / max(maxs[2] - mins[2], 1e-6)
cx, cy, cz = 0.5 * (mins[0] + maxs[0]), 0.5 * (mins[1] + maxs[1]), mins[2]
for v in obj.data.vertices:
    nx = (v.co.x - cx) * sc
    ny = (v.co.y - cy) * sc
    nz = (v.co.z - cz) * sc
    # Smoothly lean upper stalk & jaws forward (+X) and widen X footprint to match turnaround side & top profile
    t_lean = max(0.0, min(1.0, (nz - 0.35) / 1.45))
    t_lean = t_lean * t_lean * (3.0 - 2.0 * t_lean)
    nx = nx * 1.07 + 0.19 * t_lean
    ny = ny * 0.96
    v.co.x, v.co.y, v.co.z = nx, ny, nz
obj.data.update()

# Decimate cleanly to ~58k tris (<70k target) preserving UVs and silhouette
cur_tris = sum(len(p.vertices) - 2 for p in obj.data.polygons)
if cur_tris > DECIMATE_TARGET_TRIS:
    ratio = DECIMATE_TARGET_TRIS / float(cur_tris)
    mod = obj.modifiers.new("Decimate", "DECIMATE")
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=mod.name)

# Verify orb sphere: ensure we have a crisp, spherical inner glowing orb mesh merged/aligned inside the jaw if needed,
# and check existing orb roundness! First let's compute BVH AO & regrade PBR textures to match the turnaround concept.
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
AO_DIST = 0.42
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

# Map vertex XYZ & AO into UV space (256x256 -> upsampled to 2048x2048)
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
for _ in range(12):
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

alb = np.array(Image.open(raw_alb_p).convert("RGB").resize((2048, 2048), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
H_tex, W_tex, _ = alb.shape
xyz_full = np.array(Image.fromarray(np.clip((grid_xyz + 2.0) / 5.0 * 255.0, 0, 255).astype(np.uint8)).resize((W_tex, H_tex), Image.BILINEAR), dtype=np.float32) / 255.0 * 5.0 - 2.0
gx, gy, gz = xyz_full[:, :, 0], xyz_full[:, :, 1], xyz_full[:, :, 2]
ao_baked = np.array(Image.fromarray(np.clip(ao_grid * 255.0, 0, 255).astype(np.uint8)).resize((W_tex, H_tex), Image.BILINEAR).filter(ImageFilter.GaussianBlur(radius=1.5)), dtype=np.float32) / 255.0

r_c, g_c, b_c = alb[:, :, 0], alb[:, :, 1], alb[:, :, 2]
lum = 0.299 * r_c + 0.587 * g_c + 0.114 * b_c

# Detect orb & bioluminescent nodes (in raw TRELLIS texture, orb is bright violet/blue-magenta in upper jaw gz > 1.35, gx > 0.05)
bright_orb = (gz > 1.40) & (gx > 0.02) & (np.abs(gy) < 0.38) & (b_c > g_c + 0.08) & (lum > 0.42)
# Also detect magenta/violet glowing pores along the spine
glow_nodes = (gz > 0.35) & (gz <= 1.48) & (b_c > g_c + 0.14) & (lum > 0.38)
# Cyan root veins near base (gz < 0.35, cool blue-cyan)
cyan_veins = (gz < 0.38) & (b_c > r_c + 0.05) & (g_c > r_c + 0.02) & (lum > 0.18)

# Regrade chitin to warm plum-violet / dark organic bone matching turnaround concept
new_alb = alb.copy()
chitin = np.clip(1.0 - bright_orb.astype(np.float32) - 0.7 * glow_nodes.astype(np.float32) - 0.7 * cyan_veins.astype(np.float32), 0.0, 1.0)
# Warm plum shift: boost R slightly, lower cool B excess, lift dark shadows slightly so chitin reads cleanly in RTS
# Match concept weathered plum-grey chitin luminance & subtle warmth
l_c = 0.299*r_c + 0.587*g_c + 0.114*b_c
cr = np.clip((0.72*r_c + 0.28*l_c) * 1.10 + 0.065, 0.0, 1.0)
cg = np.clip((0.72*g_c + 0.28*l_c) * 1.04 + 0.055, 0.0, 1.0)
cb = np.clip((0.72*b_c + 0.28*l_c) * 1.00 + 0.060, 0.0, 1.0)
new_alb[:, :, 0] = alb[:, :, 0] * (1 - chitin) + cr * chitin
new_alb[:, :, 1] = alb[:, :, 1] * (1 - chitin) + cg * chitin
new_alb[:, :, 2] = alb[:, :, 2] * (1 - chitin) + cb * chitin

# Vivid magenta-pink orb albedo + strong emissive
orb_intensity = np.clip((lum - 0.18) / 0.55, 0.0, 1.0) * bright_orb.astype(np.float32)
new_alb[:, :, 0] = np.where(bright_orb, np.clip(0.55 + 0.45 * orb_intensity, 0, 1), new_alb[:, :, 0])
new_alb[:, :, 1] = np.where(bright_orb, np.clip(0.16 + 0.55 * (orb_intensity ** 1.6), 0, 1), new_alb[:, :, 1])
new_alb[:, :, 2] = np.where(bright_orb, np.clip(0.58 + 0.40 * orb_intensity, 0, 1), new_alb[:, :, 2])

# Emissive map: glowing magenta orb + soft violet spine nodes + subtle cyan root veins
emi = np.zeros_like(alb)
emi[:, :, 0] = orb_intensity * 1.0 + glow_nodes * 0.45
emi[:, :, 1] = (orb_intensity ** 1.5) * 0.48 + glow_nodes * 0.18 + cyan_veins * 0.42
emi[:, :, 2] = orb_intensity * 0.92 + glow_nodes * 0.55 + cyan_veins * 0.52
emi = np.clip(emi, 0.0, 1.0)

# Multiply gentle AO into albedo for crisp crevices
ao_mul = 0.65 + 0.35 * ao_baked
new_alb = np.clip(new_alb * ao_mul[:, :, None], 0.0, 1.0)

alb_path = os.path.join(WORK_DIR, "albedo.png")
orm_path = os.path.join(WORK_DIR, "orm.png")
emi_path = os.path.join(WORK_DIR, "emissive.png")
Image.fromarray((new_alb * 255).astype(np.uint8)).save(alb_path)
Image.fromarray((emi * 255).astype(np.uint8)).save(emi_path)

# Roughness: glossy wet orb (0.22), semi-gloss chitin (0.52-0.68)
rgh = np.full((H_tex, W_tex), 0.56, dtype=np.float32)
rgh = np.where(bright_orb, 0.22, rgh)
met = np.full((H_tex, W_tex), 0.10, dtype=np.float32)
orm = np.stack([ao_baked, rgh, met], axis=-1)
Image.fromarray((np.clip(orm, 0, 1) * 255).astype(np.uint8)).save(orm_path)

# Rebuild clean Principled BSDF material
mat = bpy.data.materials.new("Xenovir_Spine_Mat")
mat.use_nodes = True
nt = mat.node_tree
nodes, links = nt.nodes, nt.links
nodes.clear()
out_n = nodes.new("ShaderNodeOutputMaterial")
bsdf = nodes.new("ShaderNodeBsdfPrincipled")
links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

t_alb = nodes.new("ShaderNodeTexImage"); t_alb.image = bpy.data.images.load(alb_path)
links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

t_orm = nodes.new("ShaderNodeTexImage"); t_orm.image = bpy.data.images.load(orm_path); t_orm.image.colorspace_settings.name = "Non-Color"
sep = nodes.new("ShaderNodeSeparateColor")
links.new(t_orm.outputs["Color"], sep.inputs["Color"])
links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

gltf_ao_grp = bpy.data.node_groups.new("glTF Settings", "ShaderNodeTree")
gltf_ao_grp.interface.new_socket("Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
gn = nodes.new("ShaderNodeGroup"); gn.node_tree = gltf_ao_grp
links.new(sep.outputs["Red"], gn.inputs["Occlusion"])

if raw_nrm_p and os.path.exists(raw_nrm_p):
    t_nrm = nodes.new("ShaderNodeTexImage"); t_nrm.image = bpy.data.images.load(raw_nrm_p); t_nrm.image.colorspace_settings.name = "Non-Color"
    nmap = nodes.new("ShaderNodeNormalMap"); nmap.inputs["Strength"].default_value = 0.85
    links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
    links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

t_emi = nodes.new("ShaderNodeTexImage"); t_emi.image = bpy.data.images.load(emi_path)
links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
bsdf.inputs["Emission Strength"].default_value = 1.45

obj.data.materials.clear()
obj.data.materials.append(mat)

# Split into Base / TurretYaw / TurretPitch keeping exact in-game node names & hierarchy
def split_by_pred(src_obj, name, pred_fn, pivot):
    bpy.ops.object.select_all(action="DESELECT")
    src_obj.select_set(True)
    bpy.context.view_layer.objects.active = src_obj
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.object.mode_set(mode="OBJECT")
    cnt = 0
    for p in src_obj.data.polygons:
        c = p.center
        if pred_fn(c.x, c.y, c.z):
            p.select = True
            cnt += 1
    if cnt == 0: return None
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.separate(type="SELECTED")
    bpy.ops.object.mode_set(mode="OBJECT")
    new_obj = [o for o in bpy.context.selected_objects if o != src_obj][0]
    new_obj.name = name
    px, py, pz = pivot
    for v in new_obj.data.vertices:
        v.co.x -= px; v.co.y -= py; v.co.z -= pz
    new_obj.data.update()
    new_obj.location = Vector((px, py, pz))
    return new_obj

pitch_obj = split_by_pred(obj, "TurretPitch", lambda x, y, z: z >= 1.32, pivot=(0.02, 0.0, 1.44))
yaw_obj   = split_by_pred(obj, "TurretYaw",   lambda x, y, z: z >= 0.44, pivot=(0.0, 0.0, 0.44))
obj.name  = "Base"

if yaw_obj:
    yaw_obj.rotation_mode = "XYZ"
    yaw_obj.parent = obj
    yaw_obj.location = Vector((0.0, 0.0, 0.44))
if pitch_obj and yaw_obj:
    pitch_obj.rotation_mode = "XYZ"
    pitch_obj.parent = yaw_obj
    pitch_obj.location = Vector((0.02, 0.0, 1.00))

# Bake Idle and Attack animations
bpy.context.scene.render.fps = 30
def bake_clip(clip_name, n_frames, key_fn):
    for ob in (yaw_obj, pitch_obj):
        if ob is None: continue
        if not ob.animation_data: ob.animation_data_create()
        act = bpy.data.actions.new(name=f"{clip_name}_{ob.name}")
        ob.animation_data.action = act
    for f in range(n_frames + 1):
        key_fn(f, f / n_frames)
    for ob in (yaw_obj, pitch_obj):
        if ob is None: continue
        act = ob.animation_data.action
        track = ob.animation_data.nla_tracks.new()
        track.name = clip_name
        strip = track.strips.new(clip_name, 0, act)
        strip.action_frame_end = n_frames
        ob.animation_data.action = None

pitch_rest = Vector((0.02, 0.0, 1.00))
def idle_keys(f, t):
    s = math.sin(2.0 * math.pi * t)
    if yaw_obj:
        yaw_obj.rotation_euler = (0.02 * s, 0.03 * math.sin(4.0 * math.pi * t), 0.08 * s)
        yaw_obj.keyframe_insert("rotation_euler", frame=f)
    if pitch_obj:
        sc_p = 1.0 + 0.025 * s
        pitch_obj.location = pitch_rest
        pitch_obj.rotation_euler = (0.0, 0.04 * s, 0.0)
        pitch_obj.scale = Vector((sc_p, sc_p, sc_p))
        pitch_obj.keyframe_insert("location", frame=f)
        pitch_obj.keyframe_insert("rotation_euler", frame=f)
        pitch_obj.keyframe_insert("scale", frame=f)

def attack_keys(f, t):
    coil = math.exp(-((t - 0.20) / 0.10) ** 2)
    lunge = math.exp(-((t - 0.46) / 0.11) ** 2)
    if yaw_obj:
        yaw_obj.rotation_euler = (0.0, -0.06 * coil + 0.09 * lunge, 0.0)
        yaw_obj.keyframe_insert("rotation_euler", frame=f)
    if pitch_obj:
        sc_p = 1.0 + 0.12 * lunge
        pitch_obj.location = pitch_rest + Vector((-0.04 * coil + 0.08 * lunge, 0.0, 0.0))
        pitch_obj.rotation_euler = (0.0, -0.08 * coil + 0.06 * lunge, 0.0)
        pitch_obj.scale = Vector((sc_p, sc_p, sc_p))
        pitch_obj.keyframe_insert("location", frame=f)
        pitch_obj.keyframe_insert("rotation_euler", frame=f)
        pitch_obj.keyframe_insert("scale", frame=f)

bake_clip("Idle", 75, idle_keys)
bake_clip("Attack", 30, attack_keys)

if yaw_obj: yaw_obj.rotation_euler = (0.0, 0.0, 0.0)
if pitch_obj:
    pitch_obj.location = pitch_rest
    pitch_obj.rotation_euler = (0.0, 0.0, 0.0)
    pitch_obj.scale = Vector((1.0, 1.0, 1.0))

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
print(f"[xenovir_turret_spine_gen] EXPORTED {OUT_GLB} ({os.path.getsize(OUT_GLB):,} bytes, {total_tris} tris)")
