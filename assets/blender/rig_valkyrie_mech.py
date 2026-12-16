import os
import math
import shutil
import tempfile
import bpy
from mathutils import Matrix, Vector

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC_GLB = os.path.join(REPO_ROOT, "assets", "models", "highpoly", "vanguard_valkyrie.glb")
OUT_GLB = os.path.join(REPO_ROOT, "assets", "models", "vanguard_valkyrie.glb")
SCRATCH = r"C:\Users\derek\.gemini\antigravity\brain\111407cb-c6c9-4edd-b05c-463e50703127\scratch"
os.makedirs(SCRATCH, exist_ok=True)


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


def assign_mech_weights(mesh_obj, arm_obj):
    # Ensure vertex groups exist for all deforming bones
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

        # 1. Upper hull & shoulder railguns (z >= 1.31): 100% rigid Torso
        if z >= 1.31:
            weights["Torso"] = 1.0
        # 2. Arms & fists (|y| >= 0.385, z >= 0.42) - slice z=0.4-0.5 has legs inside |y|<=0.36
        elif ay >= 0.385 and z >= 0.42:
            if z >= 1.20:
                t = smooth01((z - 1.20) / (1.31 - 1.20))
                weights["Torso"] = t
                weights[f"UpperArm_{side}"] = 1.0 - t
            elif z >= 0.94:
                weights[f"UpperArm_{side}"] = 1.0
            elif z >= 0.87:
                t = smooth01((z - 0.87) / (0.94 - 0.87))
                weights[f"UpperArm_{side}"] = t
                weights[f"Forearm_{side}"] = 1.0 - t
            else:
                weights[f"Forearm_{side}"] = 1.0
        # 3. Torso & waist blend (|y| < 0.385, z >= 0.88)
        elif z >= 0.95:
            weights["Torso"] = 1.0
        elif z >= 0.88:
            t = smooth01((z - 0.88) / (0.95 - 0.88))
            weights["Torso"] = t
            weights["Pelvis"] = 1.0 - t
        # 4. Pelvis & hip-to-thigh blend (0.66 <= z < 0.88, center |y| < 0.20)
        elif z >= 0.66 and ay <= 0.14:
            weights["Pelvis"] = 1.0
        elif z >= 0.66 and ay < 0.20:
            t = smooth01((ay - 0.14) / (0.20 - 0.14))
            weights["Pelvis"] = 1.0 - t
            weights[f"Thigh_{side}"] = t
        # 5. Legs: Thigh -> Knee -> Shin -> Ankle -> Foot
        else:
            if z >= 0.53:
                weights[f"Thigh_{side}"] = 1.0
            elif z >= 0.48:
                t = smooth01((z - 0.48) / (0.53 - 0.48))
                weights[f"Thigh_{side}"] = t
                weights[f"Shin_{side}"] = 1.0 - t
            elif z >= 0.14:
                weights[f"Shin_{side}"] = 1.0
            elif z >= 0.115:
                t = smooth01((z - 0.115) / (0.14 - 0.115))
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

    # Set linear/cyclic extrapolation cleanly
    track = arm_obj.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, 0, action)
    strip.action_frame_start = 0
    strip.action_frame_end = frame_end
    arm_obj.animation_data.action = None
    return action


def build_idle(pb):
    # Subtle reactor breathing (0..48 @ 30fps)
    for f, dz, pitch in [(0, 0.0, 0.0), (24, -0.014, 1.8), (48, 0.0, 0.0)]:
        key_bone(pb["Pelvis"], f, loc=(0.0, dz, 0.0), rot_deg=(0.0, 0.0, 0.0))
        key_bone(pb["Torso"], f, rot_deg=(pitch, 0.0, 0.0))
        key_bone(pb["UpperArm_L"], f, rot_deg=(-pitch * 0.8, 0.0, 0.0))
        key_bone(pb["UpperArm_R"], f, rot_deg=(-pitch * 0.8, 0.0, 0.0))
        key_bone(pb["Forearm_L"], f, rot_deg=(3.0 + pitch, 0.0, 0.0))
        key_bone(pb["Forearm_R"], f, rot_deg=(3.0 + pitch, 0.0, 0.0))


def build_walk(pb):
    # Heavy stomping bipedal mech stride (0..32 @ 30fps)
    # Local +X = -Y, so +rot_deg[0] pitches downward limb FORWARD (+X)
    frames = [0, 8, 16, 24, 32]
    # L stride: 0=passing back->fwd, 8=L plant forward, 16=passing fwd->back, 24=L push-off back
    thigh_L = [3.0, 17.0, 2.0, -14.0, 3.0]
    shin_L  = [-12.0, -13.0, 4.0, 11.0, -12.0]
    foot_L  = [6.0, -4.0, -6.0, 2.0, 6.0]

    thigh_R = [2.0, -14.0, 3.0, 17.0, 2.0]
    shin_R  = [4.0, 11.0, -12.0, -13.0, 4.0]
    foot_R  = [-6.0, 2.0, 6.0, -4.0, -6.0]

    pelvis_dz = [0.014, -0.024, 0.014, -0.024, 0.014]
    pelvis_dy = [0.0, 0.018, 0.0, -0.018, 0.0]
    torso_yaw = [0.0, -5.0, 0.0, 5.0, 0.0]
    torso_pitch = [4.5, 7.0, 4.5, 7.0, 4.5]
    arm_L = [0.0, -13.0, 0.0, 11.0, 0.0]
    arm_R = [0.0, 11.0, 0.0, -13.0, 0.0]

    for idx, f in enumerate(frames):
        # Pelvis head->tail is world +Z, so local +Y is +Z and local +X is -Y
        key_bone(pb["Pelvis"], f, loc=(pelvis_dy[idx], pelvis_dz[idx], 0.0), rot_deg=(2.0, 0.0, 0.0))
        key_bone(pb["Torso"], f, rot_deg=(torso_pitch[idx], torso_yaw[idx], 0.0))
        key_bone(pb["Thigh_L"], f, rot_deg=(thigh_L[idx], 0.0, 0.0))
        key_bone(pb["Shin_L"], f, rot_deg=(shin_L[idx], 0.0, 0.0))
        key_bone(pb["Foot_L"], f, rot_deg=(foot_L[idx], 0.0, 0.0))
        key_bone(pb["Thigh_R"], f, rot_deg=(thigh_R[idx], 0.0, 0.0))
        key_bone(pb["Shin_R"], f, rot_deg=(shin_R[idx], 0.0, 0.0))
        key_bone(pb["Foot_R"], f, rot_deg=(foot_R[idx], 0.0, 0.0))
        key_bone(pb["UpperArm_L"], f, rot_deg=(arm_L[idx], 0.0, 4.0))
        key_bone(pb["UpperArm_R"], f, rot_deg=(arm_R[idx], 0.0, -4.0))
        key_bone(pb["Forearm_L"], f, rot_deg=(8.0 + arm_L[idx] * 0.35, 0.0, 0.0))
        key_bone(pb["Forearm_R"], f, rot_deg=(8.0 + arm_R[idx] * 0.35, 0.0, 0.0))


def build_attack(pb):
    # Sharp railgun firing kickback & recovery (0..18 @ 30fps)
    for f, tp, pz, ap in [(0, 0.0, 0.0, 0.0), (3, -10.5, -0.025, 10.0), (10, -4.0, -0.01, 4.0), (18, 0.0, 0.0, 0.0)]:
        key_bone(pb["Pelvis"], f, loc=(0.0, pz, 0.0), rot_deg=(0.0, 0.0, 0.0))
        key_bone(pb["Torso"], f, rot_deg=(tp, 0.0, 0.0))
        key_bone(pb["UpperArm_L"], f, rot_deg=(ap, 0.0, 0.0))
        key_bone(pb["UpperArm_R"], f, rot_deg=(ap, 0.0, 0.0))
        key_bone(pb["Forearm_L"], f, rot_deg=(12.0 + ap * 0.5, 0.0, 0.0))
        key_bone(pb["Forearm_R"], f, rot_deg=(12.0 + ap * 0.5, 0.0, 0.0))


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

    target = Vector((0.0, 0.0, 0.85))
    # Side-front 3/4 view (+X, -Y, +Z) so forward stride is unmistakable
    cam.location = Vector((1.75, -2.35, 1.35))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()

    for f in (0, 8, 24):
        scene.frame_set(f)
        bpy.context.view_layer.update()
        scene.render.filepath = os.path.join(SCRATCH, f"valkyrie_walk_f{f}.png")
        bpy.ops.render.render(write_still=True)

    bpy.data.objects.remove(cam, do_unlink=True)
    arm_obj.animation_data.action = None
    reset_pose(arm_obj)


def main():
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mesh_obj = meshes[0]
    mesh_obj.name = "vanguard_valkyrie_mesh"

    # Clear parent ("world" empty from glTF), bake transforms, then rotate +90 deg around +Z into +X forward
    bpy.ops.object.select_all(action="DESELECT")
    mesh_obj.select_set(True)
    bpy.context.view_layer.objects.active = mesh_obj
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    for empty in [o for o in list(bpy.data.objects) if o != mesh_obj]:
        bpy.data.objects.remove(empty, do_unlink=True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    mesh_obj.data.transform(Matrix.Rotation(math.radians(90.0), 4, "Z"))
    mesh_obj.data.update()

    xs = [v.co.x for v in mesh_obj.data.vertices]
    ys = [v.co.y for v in mesh_obj.data.vertices]
    zs = [v.co.z for v in mesh_obj.data.vertices]
    scale = 1.75 / max(0.001, max(zs) - min(zs))
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    mat_norm = Matrix.Scale(scale, 4) @ Matrix.Translation((-cx, -cy, -min(zs)))
    mesh_obj.data.transform(mat_norm)
    mesh_obj.data.update()

    foot_ys = [v.co.y for v in mesh_obj.data.vertices if v.co.z < 0.12]
    foot_xs = [v.co.x for v in mesh_obj.data.vertices if v.co.z < 0.12]
    print(f"Normalized bounds: x=[{min(xs)*scale - cx*scale:.3f},{max(xs)*scale - cx*scale:.3f}] foot_x=[{min(foot_xs):.3f},{max(foot_xs):.3f}] foot_y=[{min(foot_ys):.3f},{max(foot_ys):.3f}]")

    # Decimate 286k -> ~51k tris while preserving UVs and crisp armor details
    if len(mesh_obj.data.polygons) > 60000:
        dec = mesh_obj.modifiers.new("Decimate", "DECIMATE")
        dec.decimate_type = "COLLAPSE"
        dec.ratio = 0.18
        bpy.ops.object.modifier_apply(modifier=dec.name)
    print(f"Decimated mesh: verts={len(mesh_obj.data.vertices)}, polys={len(mesh_obj.data.polygons)}")

    # Build Mech Armature
    arm_data = bpy.data.armatures.new("ValkyrieRig")
    arm_obj = bpy.data.objects.new("ValkyrieRig", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    set_bone(arm_data, "Root", (0.0, 0.0, 0.0), (0.0, 0.0, 0.20), None, (1, 0, 0))
    set_bone(arm_data, "Pelvis", (-0.02, 0.0, 0.78), (-0.02, 0.0, 0.92), "Root", (1, 0, 0))
    set_bone(arm_data, "Torso", (-0.03, 0.0, 0.92), (-0.03, 0.0, 1.48), "Pelvis", (1, 0, 0))

    for s, sy in [("L", 1.0), ("R", -1.0)]:
        set_bone(arm_data, f"Thigh_{s}", (-0.02, sy * 0.26, 0.78), (0.07, sy * 0.27, 0.50), "Pelvis", (1, 0, 0))
        set_bone(arm_data, f"Shin_{s}", (0.07, sy * 0.27, 0.50), (-0.02, sy * 0.30, 0.14), f"Thigh_{s}", (1, 0, 0))
        set_bone(arm_data, f"Foot_{s}", (-0.02, sy * 0.30, 0.14), (0.02, sy * 0.32, 0.0), f"Shin_{s}", (1, 0, 0))

        set_bone(arm_data, f"UpperArm_{s}", (-0.06, sy * 0.40, 1.20), (-0.10, sy * 0.46, 0.90), "Torso", (1, 0, 0))
        set_bone(arm_data, f"Forearm_{s}", (-0.10, sy * 0.46, 0.90), (0.02, sy * 0.46, 0.60), f"UpperArm_{s}", (1, 0, 0))

    bpy.ops.object.mode_set(mode="OBJECT")
    assign_mech_weights(mesh_obj, arm_obj)

    bpy.context.scene.render.fps = 30
    setup_pose_modes(arm_obj)
    create_action_and_push_nla(arm_obj, "Idle", 48, build_idle)
    walk_act = create_action_and_push_nla(arm_obj, "Walk", 32, build_walk)
    create_action_and_push_nla(arm_obj, "Attack", 18, build_attack)

    bpy.ops.object.mode_set(mode="OBJECT")
    render_walk_verification(arm_obj, walk_act)

    # Convert any WebP images to PNG so UE5 Interchange remains happy
    with tempfile.TemporaryDirectory() as tmpdir:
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
        os.path.join("web-client", "public", "assets", "models", "vanguard_valkyrie.glb"),
        os.path.join("unreal-client", "Content", "Models", "vanguard_valkyrie.glb"),
        os.path.join("unity-client", "Assets", "Models", "vanguard_valkyrie.glb"),
    ]:
        dst = os.path.join(REPO_ROOT, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(OUT_GLB, dst)
        print(f"Deployed -> {dst}")


if __name__ == "__main__":
    main()
