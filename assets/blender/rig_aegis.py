import math
import os
import shutil
import tempfile
import bpy
import numpy as np
from mathutils import Matrix, Vector

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC_GLB = os.path.join(REPO_ROOT, "assets", "models", "highpoly", "vanguard_aegis.glb")
OUT_GLB = os.path.join(REPO_ROOT, "assets", "models", "vanguard_aegis.glb")
SCRATCH = os.path.join(tempfile.gettempdir(), "starsim_rig_aegis")
os.makedirs(SCRATCH, exist_ok=True)


def _rasterize_triangle_mask(mask, uv_a, uv_b, uv_c, w, h):
    x0, y0 = uv_a[0] * (w - 1), uv_a[1] * (h - 1)
    x1, y1 = uv_b[0] * (w - 1), uv_b[1] * (h - 1)
    x2, y2 = uv_c[0] * (w - 1), uv_c[1] * (h - 1)
    min_x = max(0, int(math.floor(min(x0, x1, x2))))
    max_x = min(w - 1, int(math.ceil(max(x0, x1, x2))))
    min_y = max(0, int(math.floor(min(y0, y1, y2))))
    max_y = min(h - 1, int(math.ceil(max(y0, y1, y2))))
    if max_x < min_x or max_y < min_y:
        return
    denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
    if abs(denom) < 1e-8:
        mask[min_y : max_y + 1, min_x : max_x + 1] = True
        return
    xs = np.arange(min_x, max_x + 1, dtype=np.float32) + 0.5
    ys = np.arange(min_y, max_y + 1, dtype=np.float32) + 0.5
    gx, gy = np.meshgrid(xs, ys)
    a = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / denom
    b = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / denom
    c = 1.0 - a - b
    inside = (a >= -0.05) & (b >= -0.05) & (c >= -0.05)
    mask[min_y : max_y + 1, min_x : max_x + 1] |= inside


def enhance_shield_cyan_glow(mesh_obj, tmpdir):
    """Boost cyan energy-glass panels on the right-arm shield (cy < -0.27) and add an emissive map."""
    if not mesh_obj.data.materials:
        print("[GLOW] No material on mesh_obj; skipping.")
        return
    mat = mesh_obj.data.materials[0]
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    base_node = next((n for n in nt.nodes if n.type == "TEX_IMAGE" and n.outputs["Color"].is_linked and n.image), None)
    if bsdf is None or base_node is None:
        print("[GLOW] Missing BSDF or Base Color image node; skipping.")
        return

    base_img = base_node.image
    w, h = int(base_img.size[0]), int(base_img.size[1])
    if w <= 0 or h <= 0:
        print("[GLOW] Invalid base texture size; skipping.")
        return

    uv_layer = mesh_obj.data.uv_layers.active
    if uv_layer is None:
        print("[GLOW] Missing active UV layer; skipping.")
        return
    uv_data = uv_layer.data

    shield_mask = np.zeros((h, w), dtype=bool)
    shield_polys = 0
    for poly in mesh_obj.data.polygons:
        c = poly.center
        if c.y < -0.27 and 0.22 <= c.z <= 1.04:
            lids = poly.loop_indices
            if len(lids) >= 3:
                uv0 = uv_data[lids[0]].uv
                for k in range(1, len(lids) - 1):
                    _rasterize_triangle_mask(shield_mask, uv0, uv_data[lids[k]].uv, uv_data[lids[k + 1]].uv, w, h)
                shield_polys += 1

    # Read linear RGBA pixels from Base Color image
    px = np.empty(w * h * 4, dtype=np.float32)
    base_img.pixels.foreach_get(px)
    px = px.reshape((h, w, 4))
    r = px[:, :, 0]
    g = px[:, :, 1]
    b = px[:, :, 2]

    # Select cyan/blue glass panel pixels inside the shield UV mask (avoid dark gunmetal frame & grey center boss)
    cyan_mask = shield_mask & (b > r + 0.03) & (b > 0.25)
    matched = int(cyan_mask.sum())
    if matched < 2000:
        cyan_mask = shield_mask & (b > r + 0.015) & (b > 0.20)
        matched = int(cyan_mask.sum())
    print(f"[GLOW] shield_polys={shield_polys} shield_uv_px={int(shield_mask.sum())} cyan_matched_px={matched}")
    if matched == 0:
        return

    # Slight luminance preservation so cracks/scratches inside the cyan glass remain visible
    lum = np.clip(0.2126 * r + 0.7152 * g + 0.0722 * b, 0.15, 1.0)
    detail = np.clip(lum / np.maximum(0.01, float(np.median(lum[cyan_mask]))), 0.75, 1.35)

    # Boost Base Color toward vibrant luminous cyan (linear RGB corresponding roughly to sRGB (45, 210, 255))
    target_r = 0.025 * detail
    target_g = 0.640 * detail
    target_b = 1.000 * detail
    blend = 0.82
    px[cyan_mask, 0] = np.clip((1.0 - blend) * r[cyan_mask] + blend * target_r[cyan_mask], 0.0, 1.0)
    px[cyan_mask, 1] = np.clip((1.0 - blend) * g[cyan_mask] + blend * target_g[cyan_mask], 0.0, 1.0)
    px[cyan_mask, 2] = np.clip((1.0 - blend) * b[cyan_mask] + blend * target_b[cyan_mask], 0.0, 1.0)

    updated_base_path = os.path.join(tmpdir, "aegis_base_cyan.png")
    base_img.pixels.foreach_set(px.ravel())
    base_img.filepath_raw = updated_base_path
    base_img.file_format = "PNG"
    base_img.save()
    base_img.filepath = updated_base_path
    base_img.reload()
    base_img.pack()

    # Build matching RGB emissive texture (black everywhere except cyan shield glass)
    em_px = np.zeros((h, w, 4), dtype=np.float32)
    em_px[:, :, 3] = 1.0
    em_px[cyan_mask, 0] = np.clip(0.010 * detail[cyan_mask], 0.0, 1.0)
    em_px[cyan_mask, 1] = np.clip(0.550 * detail[cyan_mask], 0.0, 1.0)
    em_px[cyan_mask, 2] = np.clip(0.920 * detail[cyan_mask], 0.0, 1.0)

    em_img = bpy.data.images.new("aegis_shield_emissive", width=w, height=h, alpha=False)
    em_img.pixels.foreach_set(em_px.ravel())
    em_path = os.path.join(tmpdir, "tex_emissive.png")
    em_img.filepath_raw = em_path
    em_img.file_format = "PNG"
    em_img.save()
    em_img.filepath = em_path
    em_img.reload()
    em_img.pack()

    em_node = nt.nodes.new(type="ShaderNodeTexImage")
    em_node.name = "ShieldEmissive"
    em_node.image = em_img
    nt.links.new(em_node.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 1.6
    print(f"[GLOW] Applied cyan Base Color + Emission Strength=1.6 ({matched} pixels).")


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_bone(arm_data, name, head, tail, parent_name=None, roll_vec=(1, 0, 0)):
    eb = arm_data.edit_bones.new(name)
    eb.head = Vector(head)
    eb.tail = Vector(tail)
    if parent_name:
        eb.parent = arm_data.edit_bones[parent_name]
        eb.use_connect = False
    eb.align_roll(Vector(roll_vec))
    return eb


def is_arm_or_weapon(x, ay, z):
    if z < 0.14:
        return False
    if z < 0.37:
        # Empty gap [0.263 .. 0.302] separates both shins cleanly from shield and shotgun muzzle
        return ay >= 0.280
    if z < 0.48:
        # Empty gap [0.240 .. 0.263] separates thighs cleanly from shield and shotgun receiver
        return ay >= 0.252
    # Waist/torso zone: outer arms/shield plus shield edge protruding forward (x >= 0.175)
    return ay >= 0.245 or (ay >= 0.185 and x >= 0.175)


def assign_aegis_weights(mesh_obj, arm_obj):
    bones = [
        "Pelvis", "Torso",
        "Thigh_L", "Shin_L", "Foot_L",
        "Thigh_R", "Shin_R", "Foot_R",
        "UpperArm_L", "Forearm_L",
        "UpperArm_R", "Forearm_R",
    ]
    vgroups = {b: mesh_obj.vertex_groups.new(name=b) for b in bones}

    def smooth01(t):
        t = max(0.0, min(1.0, t))
        return t * t * (3.0 - 2.0 * t)

    for v in mesh_obj.data.vertices:
        p = v.co
        x, y, z = p.x, p.y, p.z
        ay = abs(y)
        side = "L" if y >= 0.0 else "R"
        weights = {}

        # 1. Head & upper shoulders (z >= 1.00): 100% Torso
        if z >= 1.00:
            weights["Torso"] = 1.0
        # 2. Arms, riot shield, and shotgun cleanly separated across leg gap
        elif is_arm_or_weapon(x, ay, z):
            if z >= 0.92:
                t = smooth01((z - 0.92) / (1.00 - 0.92))
                weights["Torso"] = t
                weights[f"UpperArm_{side}"] = 1.0 - t
            elif z >= 0.74:
                weights[f"UpperArm_{side}"] = 1.0
            elif z >= 0.68:
                t = smooth01((z - 0.68) / (0.74 - 0.68))
                weights[f"UpperArm_{side}"] = t
                weights[f"Forearm_{side}"] = 1.0 - t
            else:
                weights[f"Forearm_{side}"] = 1.0
        # 3. Torso & waist blend inside arm gap
        elif z >= 0.69:
            weights["Torso"] = 1.0
        elif z >= 0.62:
            t = smooth01((z - 0.62) / (0.69 - 0.62))
            weights["Torso"] = t
            weights["Pelvis"] = 1.0 - t
        # 4. Pelvis & hip-to-thigh blend (0.48 <= z < 0.62)
        elif z >= 0.48:
            if ay <= 0.11:
                weights["Pelvis"] = 1.0
            elif ay < 0.16:
                t = smooth01((ay - 0.11) / (0.16 - 0.11))
                weights["Pelvis"] = 1.0 - t
                weights[f"Thigh_{side}"] = t
            else:
                weights[f"Thigh_{side}"] = 1.0
        # 5. Legs: Thigh -> Knee -> Shin -> Ankle -> Foot
        else:
            if z >= 0.36:
                weights[f"Thigh_{side}"] = 1.0
            elif z >= 0.32:
                t = smooth01((z - 0.32) / (0.36 - 0.32))
                weights[f"Thigh_{side}"] = t
                weights[f"Shin_{side}"] = 1.0 - t
            elif z >= 0.11:
                weights[f"Shin_{side}"] = 1.0
            elif z >= 0.085:
                t = smooth01((z - 0.085) / (0.11 - 0.085))
                weights[f"Shin_{side}"] = t
                weights[f"Foot_{side}"] = 1.0 - t
            else:
                weights[f"Foot_{side}"] = 1.0

        total = sum(weights.values())
        if total <= 0.0:
            weights = {"Pelvis": 1.0}
            total = 1.0
        for bname, w in weights.items():
            if w > 1e-4:
                vgroups[bname].add([v.index], w / total, "REPLACE")

    mod = mesh_obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj
    mesh_obj.parent = arm_obj


def setup_pose_modes(arm_obj):
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "XYZ"


def reset_pose(arm_obj):
    for pb in arm_obj.pose.bones:
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)


def key_bone(pb, frame, loc=None, rot_deg=None):
    if loc is not None:
        pb.location = Vector(loc)
        pb.keyframe_insert(data_path="location", frame=frame)
    if rot_deg is not None:
        pb.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        pb.keyframe_insert(data_path="rotation_euler", frame=frame)


def create_action_and_push_nla(arm_obj, name, frame_end, build_fn):
    if not arm_obj.animation_data:
        arm_obj.animation_data_create()
    action = bpy.data.actions.new(name=name)
    arm_obj.animation_data.action = action
    reset_pose(arm_obj)
    build_fn(arm_obj.pose.bones)

    track = arm_obj.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, 0, action)
    strip.action_frame_start = 0
    strip.action_frame_end = frame_end
    arm_obj.animation_data.action = None
    return action


def build_idle(pb):
    # Steady heavy-armor breathing (0..48 @ 30fps)
    for f, dz, pitch in [(0, 0.0, 0.0), (24, -0.010, 1.5), (48, 0.0, 0.0)]:
        key_bone(pb["Pelvis"], f, loc=(0.0, dz, 0.0), rot_deg=(0.0, 0.0, 0.0))
        key_bone(pb["Torso"], f, rot_deg=(pitch, 0.0, 0.0))
        key_bone(pb["UpperArm_L"], f, rot_deg=(-pitch * 0.8, 0.0, 0.0))
        key_bone(pb["UpperArm_R"], f, rot_deg=(-pitch * 0.8, 0.0, 0.0))
        key_bone(pb["Forearm_L"], f, rot_deg=(2.0 + pitch * 0.5, 0.0, 0.0))
        key_bone(pb["Forearm_R"], f, rot_deg=(2.0 + pitch * 0.5, 0.0, 0.0))


def build_walk(pb):
    # Bold 24-frame (0.80s @ 30fps) heavy-armor march with strict backward knee flexion
    poses = [
        # Frame 0: L heel-strike forward, R push-off back
        (0,  (+0.022, -0.034, 0.0), (3.5, 10.0, -2.5), (7.0, -12.0, 0.0),
             (+36.0, 0.0, 0.0), (-4.0, 0.0, 0.0), (+16.0, 0.0, 0.0),
             (-30.0, 0.0, 0.0), (-20.0, 0.0, 0.0), (-22.0, 0.0, 0.0),
             (-24.0, 0.0, 3.0), (18.0, 0.0, 0.0), (14.0, 0.0, -3.0), (10.0, 0.0, 0.0)),
        # Frame 6: L weight-bearing mid-stance, R high knee-lift swing-through
        (6,  (0.0, +0.024, 0.0),    (1.0, 0.0, 3.0),   (4.0, 0.0, 0.0),
             (+4.0, 0.0, 0.0),  (-8.0, 0.0, 0.0), (+4.0, 0.0, 0.0),
             (+20.0, 0.0, 0.0), (-56.0, 0.0, 0.0), (-12.0, 0.0, 0.0),
             (0.0, 0.0, 3.0),   (12.0, 0.0, 0.0), (2.0, 0.0, -3.0),  (10.0, 0.0, 0.0)),
        # Frame 12: R heel-strike forward, L push-off back
        (12, (-0.022, -0.034, 0.0), (3.5, -10.0, 2.5), (7.0, 12.0, 0.0),
             (-30.0, 0.0, 0.0), (-20.0, 0.0, 0.0), (-22.0, 0.0, 0.0),
             (+36.0, 0.0, 0.0), (-4.0, 0.0, 0.0), (+16.0, 0.0, 0.0),
             (22.0, 0.0, 3.0),  (24.0, 0.0, 0.0), (-12.0, 0.0, -3.0), (8.0, 0.0, 0.0)),
        # Frame 18: R weight-bearing mid-stance, L high knee-lift swing-through
        (18, (0.0, +0.024, 0.0),    (1.0, 0.0, -3.0),  (4.0, 0.0, 0.0),
             (+20.0, 0.0, 0.0), (-56.0, 0.0, 0.0), (-12.0, 0.0, 0.0),
             (+4.0, 0.0, 0.0),  (-8.0, 0.0, 0.0), (+4.0, 0.0, 0.0),
             (0.0, 0.0, 3.0),   (12.0, 0.0, 0.0), (2.0, 0.0, -3.0),  (10.0, 0.0, 0.0)),
        # Frame 24: exact copy of Frame 0 for seamless looping
        (24, (+0.022, -0.034, 0.0), (3.5, 10.0, -2.5), (7.0, -12.0, 0.0),
             (+36.0, 0.0, 0.0), (-4.0, 0.0, 0.0), (+16.0, 0.0, 0.0),
             (-30.0, 0.0, 0.0), (-20.0, 0.0, 0.0), (-22.0, 0.0, 0.0),
             (-24.0, 0.0, 3.0), (18.0, 0.0, 0.0), (14.0, 0.0, -3.0), (10.0, 0.0, 0.0)),
    ]
    for f, p_loc, p_rot, t_rot, thL, shL, ftL, thR, shR, ftR, uaL, faL, uaR, faR in poses:
        key_bone(pb["Pelvis"], f, loc=p_loc, rot_deg=p_rot)
        key_bone(pb["Torso"], f, rot_deg=t_rot)
        key_bone(pb["Thigh_L"], f, rot_deg=thL)
        key_bone(pb["Shin_L"], f, rot_deg=shL)
        key_bone(pb["Foot_L"], f, rot_deg=ftL)
        key_bone(pb["Thigh_R"], f, rot_deg=thR)
        key_bone(pb["Shin_R"], f, rot_deg=shR)
        key_bone(pb["Foot_R"], f, rot_deg=ftR)
        key_bone(pb["UpperArm_L"], f, rot_deg=uaL)
        key_bone(pb["Forearm_L"], f, rot_deg=faL)
        key_bone(pb["UpperArm_R"], f, rot_deg=uaR)
        key_bone(pb["Forearm_R"], f, rot_deg=faR)


def build_attack(pb):
    # Braced shield & shotgun recoil kickback (0..18 @ 30fps)
    for f, tp, pz, ap in [(0, 0.0, 0.0, 0.0), (3, -7.0, -0.018, 9.0), (10, -2.5, -0.008, 3.5), (18, 0.0, 0.0, 0.0)]:
        key_bone(pb["Pelvis"], f, loc=(0.0, pz, 0.0), rot_deg=(0.0, 0.0, 0.0))
        key_bone(pb["Torso"], f, rot_deg=(tp, 0.0, 0.0))
        key_bone(pb["UpperArm_L"], f, rot_deg=(ap * 0.4, 0.0, 0.0))
        key_bone(pb["UpperArm_R"], f, rot_deg=(ap, 0.0, 0.0))
        key_bone(pb["Forearm_L"], f, rot_deg=(8.0 + ap * 0.25, 0.0, 0.0))
        key_bone(pb["Forearm_R"], f, rot_deg=(14.0 + ap * 0.5, 0.0, 0.0))


def render_walk_verification(arm_obj, walk_action):
    arm_obj.animation_data.action = walk_action
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "TEXTURE"
    scene.render.resolution_x = 768
    scene.render.resolution_y = 768

    cam_data = bpy.data.cameras.new("VerifyCam")
    cam = bpy.data.objects.new("VerifyCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    target = Vector((0.0, 0.0, 0.62))
    # Side-front 3/4 view (+X, -Y, +Z) so facing (+X) and full stride are unmistakable
    cam.location = Vector((1.15, -2.05, 0.90))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()

    for f in (0, 6, 12, 18):
        scene.frame_set(f)
        bpy.context.view_layer.update()
        scene.render.filepath = os.path.join(SCRATCH, f"aegis_walk_f{f}.png")
        bpy.ops.render.render(write_still=True)

    bpy.data.objects.remove(cam, do_unlink=True)
    arm_obj.animation_data.action = None
    reset_pose(arm_obj)


def main():
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mesh_obj = meshes[0]
    mesh_obj.name = "vanguard_aegis_mesh"

    # Clear glTF parent empty and bake world transform
    bpy.ops.object.select_all(action="DESELECT")
    mesh_obj.select_set(True)
    bpy.context.view_layer.objects.active = mesh_obj
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    for empty in [o for o in list(bpy.data.objects) if o != mesh_obj]:
        bpy.data.objects.remove(empty, do_unlink=True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Rotate +90 deg around +Z so front faces +X
    mesh_obj.data.transform(Matrix.Rotation(math.radians(90.0), 4, "Z"))
    mesh_obj.data.update()

    # Scale uniformly to 1.25m tall with min(z) == 0.0, then center X/Y on the boots slice (z < 0.12)
    zs = [v.co.z for v in mesh_obj.data.vertices]
    scale = 1.25 / max(0.001, max(zs) - min(zs))
    minz = min(zs)
    mesh_obj.data.transform(Matrix.Scale(scale, 4) @ Matrix.Translation((0.0, 0.0, -minz)))
    mesh_obj.data.update()

    boots = [v.co for v in mesh_obj.data.vertices if v.co.z < 0.12]
    bxs = [p.x for p in boots]
    bys = [p.y for p in boots]
    cx = 0.5 * (min(bxs) + max(bxs))
    cy = 0.5 * (min(bys) + max(bys))
    mesh_obj.data.transform(Matrix.Translation((-cx, -cy, 0.0)))
    mesh_obj.data.update()

    boots_centered = [v.co for v in mesh_obj.data.vertices if v.co.z < 0.12]
    boot_max_ay = max(abs(p.y) for p in boots_centered)
    leg_y_limit = max(0.295, boot_max_ay + 0.015)
    arms_zone = [v.co for v in mesh_obj.data.vertices if 0.16 <= v.co.z <= 0.95]
    print(
        f"Boot-centered bounds: boot_x=[{min(p.x for p in boots_centered):.3f},{max(p.x for p in boots_centered):.3f}] "
        f"boot_y=[{min(p.y for p in boots_centered):.3f},{max(p.y for p in boots_centered):.3f}] "
        f"arms_y=[{min(p.y for p in arms_zone):.3f},{max(p.y for p in arms_zone):.3f}] leg_y_limit={leg_y_limit:.3f}"
    )

    # Decimate ~297k -> ~50k tris
    if len(mesh_obj.data.polygons) > 60000:
        dec = mesh_obj.modifiers.new("Decimate", "DECIMATE")
        dec.decimate_type = "COLLAPSE"
        dec.ratio = 0.17
        bpy.ops.object.modifier_apply(modifier=dec.name)
    print(f"Decimated mesh: verts={len(mesh_obj.data.vertices)}, polys={len(mesh_obj.data.polygons)}")

    # Build Aegis Armature (12 deforming bones + Root, 1.25m)
    arm_data = bpy.data.armatures.new("AegisRig")
    arm_obj = bpy.data.objects.new("AegisRig", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    set_bone(arm_data, "Root", (0.0, 0.0, 0.0), (0.0, 0.0, 0.16), None, (1, 0, 0))
    set_bone(arm_data, "Pelvis", (0.0, 0.0, 0.54), (0.0, 0.0, 0.66), "Root", (1, 0, 0))
    set_bone(arm_data, "Torso", (0.0, 0.0, 0.66), (0.0, 0.0, 1.12), "Pelvis", (1, 0, 0))

    for s, sy in [("L", 1.0), ("R", -1.0)]:
        set_bone(arm_data, f"Thigh_{s}", (0.0, sy * 0.16, 0.54), (0.02, sy * 0.18, 0.34), "Pelvis", (1, 0, 0))
        set_bone(arm_data, f"Shin_{s}", (0.02, sy * 0.18, 0.34), (-0.01, sy * 0.20, 0.10), f"Thigh_{s}", (1, 0, 0))
        set_bone(arm_data, f"Foot_{s}", (-0.01, sy * 0.20, 0.10), (0.03, sy * 0.21, 0.0), f"Shin_{s}", (1, 0, 0))

        set_bone(arm_data, f"UpperArm_{s}", (-0.02, sy * 0.28, 0.94), (-0.03, sy * 0.34, 0.72), "Torso", (1, 0, 0))
        set_bone(arm_data, f"Forearm_{s}", (-0.03, sy * 0.34, 0.72), (0.04, sy * 0.36, 0.48), f"UpperArm_{s}", (1, 0, 0))

    bpy.ops.object.mode_set(mode="OBJECT")
    assign_aegis_weights(mesh_obj, arm_obj)

    bpy.context.scene.render.fps = 30
    setup_pose_modes(arm_obj)
    create_action_and_push_nla(arm_obj, "Idle", 48, build_idle)
    walk_act = create_action_and_push_nla(arm_obj, "Walk", 24, build_walk)
    create_action_and_push_nla(arm_obj, "Attack", 18, build_attack)

    bpy.ops.object.mode_set(mode="OBJECT")
    render_walk_verification(arm_obj, walk_act)

    # Keep TemporaryDirectory open across export_scene.gltf so packed PNGs export cleanly
    with tempfile.TemporaryDirectory() as tmpdir:
        enhance_shield_cyan_glow(mesh_obj, tmpdir)
        for idx, img in enumerate(bpy.data.images):
            if img.type == "IMAGE" and img.size[0] > 0 and img.file_format not in ("PNG", "JPEG"):
                tmp_png = os.path.join(tmpdir, f"tex_{idx}.png")
                img.filepath_raw = tmp_png
                img.file_format = "PNG"
                img.save()
                img.filepath = tmp_png
                img.reload()
                img.pack()

        bpy.ops.object.select_all(action="DESELECT")
        arm_obj.select_set(True)
        mesh_obj.select_set(True)
        bpy.context.view_layer.objects.active = arm_obj

        bpy.ops.export_scene.gltf(
            filepath=OUT_GLB,
            export_format="GLB",
            export_image_format="AUTO",
            use_selection=True,
            export_yup=True,
            export_apply=False,
            export_animations=True,
            export_animation_mode="NLA_TRACKS",
            export_nla_strips=True,
        )
    print(f"Exported rigged+animated GLB -> {OUT_GLB} ({os.path.getsize(OUT_GLB)} bytes)")

    for rel in [
        os.path.join("web-client", "public", "assets", "models", "vanguard_aegis.glb"),
        os.path.join("unreal-client", "Content", "Models", "vanguard_aegis.glb"),
        os.path.join("unity-client", "Assets", "Models", "vanguard_aegis.glb"),
    ]:
        dst = os.path.join(REPO_ROOT, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(OUT_GLB, dst)
        print(f"Deployed -> {dst}")


if __name__ == "__main__":
    main()
