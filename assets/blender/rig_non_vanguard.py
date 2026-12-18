import argparse
import heapq
import math
import os
import shutil
import sys
import tempfile
import bpy
from mathutils import Matrix, Vector

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HIGHPOLY_DIR = os.path.join(REPO_ROOT, "assets", "models", "highpoly")
OUT_DIR = os.path.join(REPO_ROOT, "assets", "models")
SCRATCH = r"C:\Users\derek\.gemini\antigravity\brain\111407cb-c6c9-4edd-b05c-463e50703127\scratch"
os.makedirs(SCRATCH, exist_ok=True)

UNIT_SPECS = {
    "axiom_vector": {
        "height": 0.95,
        "archetype": "hover_craft",
        "yaw_deg": 90.0,
        "boot_center": False,
    },
    "axiom_tessera": {
        "height": 1.35,
        "archetype": "hover_biped",
        "yaw_deg": 90.0,
        "boot_center": False,
    },
    "axiom_weaver": {
        "height": 1.55,
        "archetype": "hover_construct",
        "yaw_deg": 90.0,
        "boot_center": False,
    },
    "xenovir_nyx": {
        "height": 1.00,
        "archetype": "biped_predator",
        "yaw_deg": 0.0,
        "boot_center": True,
    },
    "xenovir_vesper": {
        "height": 1.35,
        "archetype": "jellyfish",
        "yaw_deg": 90.0,
        "boot_center": False,
    },
    "xenovir_maw": {
        "height": 1.70,
        "archetype": "biped_heavy",
        "yaw_deg": 0.0,
        "boot_center": True,
    },
}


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


def key_bone(pb, frame, loc=None, rot_deg=None, scale=None):
    if loc is not None:
        pb.location = Vector(loc)
        pb.keyframe_insert(data_path="location", frame=frame)
    if rot_deg is not None:
        pb.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        pb.keyframe_insert(data_path="rotation_euler", frame=frame)
    if scale is not None:
        pb.scale = Vector(scale)
        pb.keyframe_insert(data_path="scale", frame=frame)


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


def smooth01(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def add_weights_dict(vgroups, v_idx, weights):
    total = sum(weights.values())
    if total <= 0.0:
        first = next(iter(vgroups.values()))
        first.add([v_idx], 1.0, "REPLACE")
        return
    for bname, w in weights.items():
        if w > 1e-4:
            vgroups[bname].add([v_idx], w / total, "REPLACE")


# ---------------------------------------------------------------------------
# Archetype Builders & Animations
# ---------------------------------------------------------------------------

def rig_hover_craft(mesh_obj, h):
    arm_data = bpy.data.armatures.new(f"{mesh_obj.name}_Rig")
    arm_obj = bpy.data.objects.new(f"{mesh_obj.name}_Rig", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    set_bone(arm_data, "Root", (0.0, 0.0, 0.0), (0.0, 0.0, h * 0.2), None, (1, 0, 0))
    set_bone(arm_data, "Hull", (0.0, 0.0, h * 0.35), (0.0, 0.0, h * 0.78), "Root", (1, 0, 0))
    bpy.ops.object.mode_set(mode="OBJECT")

    vg = mesh_obj.vertex_groups.new(name="Hull")
    vg.add([v.index for v in mesh_obj.data.vertices], 1.0, "REPLACE")
    mod = mesh_obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj
    mesh_obj.parent = arm_obj

    def b_idle(pb):
        for f, dz, p, r in [
            (0, 0.0, 0.0, 0.0),
            (12, 0.018, 1.8, 2.2),
            (24, 0.028, 0.0, 0.0),
            (36, 0.012, -1.5, -2.2),
            (48, 0.0, 0.0, 0.0),
        ]:
            key_bone(pb["Hull"], f, loc=(0.0, dz, 0.0), rot_deg=(p, 0.0, r))

    def b_walk(pb):
        # Forward flight pitch (+10 deg nose down) + dynamic bank oscillation
        for f, dz, p, r in [
            (0, 0.0, 9.5, 0.0),
            (6, 0.016, 11.0, 4.5),
            (12, 0.0, 9.5, 0.0),
            (18, -0.014, 11.0, -4.5),
            (24, 0.0, 9.5, 0.0),
        ]:
            key_bone(pb["Hull"], f, loc=(0.0, dz, 0.0), rot_deg=(p, 0.0, r))

    def b_attack(pb):
        for f, bx, p in [(0, 0.0, 0.0), (3, -0.045, -8.5), (10, -0.015, -3.0), (18, 0.0, 0.0)]:
            key_bone(pb["Hull"], f, loc=(0.0, 0.0, bx), rot_deg=(p, 0.0, 0.0))

    return arm_obj, (b_idle, b_walk, b_attack), (48, 24, 18)


def rig_hover_construct(mesh_obj, h):
    arm_data = bpy.data.armatures.new(f"{mesh_obj.name}_Rig")
    arm_obj = bpy.data.objects.new(f"{mesh_obj.name}_Rig", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    set_bone(arm_data, "Root", (0.0, 0.0, 0.0), (0.0, 0.0, h * 0.2), None, (1, 0, 0))
    set_bone(arm_data, "Core", (0.0, 0.0, h * 0.45), (0.0, 0.0, h * 0.85), "Root", (1, 0, 0))
    bpy.ops.object.mode_set(mode="OBJECT")

    vg = mesh_obj.vertex_groups.new(name="Core")
    vg.add([v.index for v in mesh_obj.data.vertices], 1.0, "REPLACE")
    mod = mesh_obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj
    mesh_obj.parent = arm_obj

    def b_idle(pb):
        for idx, (f, yaw) in enumerate([(0, 0.0), (15, 90.0), (30, 180.0), (45, 270.0), (60, 360.0)]):
            dz = 0.024 * math.sin(idx * math.pi * 0.5)
            key_bone(pb["Core"], f, loc=(0.0, dz, 0.0), rot_deg=(2.5, yaw, 0.0))

    def b_walk(pb):
        for idx, (f, yaw) in enumerate([(0, 0.0), (8, 90.0), (16, 180.0), (24, 270.0), (32, 360.0)]):
            dz = 0.018 * math.sin(idx * math.pi * 0.5)
            key_bone(pb["Core"], f, loc=(0.0, dz, 0.0), rot_deg=(9.0, yaw, 0.0))

    def b_attack(pb):
        for f, p, sc in [(0, 0.0, 1.0), (3, -8.0, 1.08), (10, 4.0, 1.03), (18, 0.0, 1.0)]:
            key_bone(pb["Core"], f, rot_deg=(p, 0.0, 0.0), scale=(sc, sc, sc))

    return arm_obj, (b_idle, b_walk, b_attack), (60, 32, 18)


def rig_jellyfish(mesh_obj, h):
    arm_data = bpy.data.armatures.new(f"{mesh_obj.name}_Rig")
    arm_obj = bpy.data.objects.new(f"{mesh_obj.name}_Rig", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    set_bone(arm_data, "Root", (0.0, 0.0, 0.0), (0.0, 0.0, h * 0.15), None, (1, 0, 0))
    set_bone(arm_data, "Bell", (0.0, 0.0, h * 0.72), (0.0, 0.0, h * 0.98), "Root", (1, 0, 0))
    set_bone(arm_data, "Tendril_Upper", (0.0, 0.0, h * 0.72), (0.0, 0.0, h * 0.50), "Bell", (1, 0, 0))
    set_bone(arm_data, "Tendril_Mid", (0.0, 0.0, h * 0.50), (0.0, 0.0, h * 0.25), "Tendril_Upper", (1, 0, 0))
    set_bone(arm_data, "Tendril_Lower", (0.0, 0.0, h * 0.25), (0.0, 0.0, 0.02), "Tendril_Mid", (1, 0, 0))
    bpy.ops.object.mode_set(mode="OBJECT")

    bones = ["Bell", "Tendril_Upper", "Tendril_Mid", "Tendril_Lower"]
    vgroups = {b: mesh_obj.vertex_groups.new(name=b) for b in bones}
    for v in mesh_obj.data.vertices:
        z_norm = v.co.z / max(0.001, h)
        w = {}
        if z_norm >= 0.74:
            w["Bell"] = 1.0
        elif z_norm >= 0.66:
            t = smooth01((z_norm - 0.66) / 0.08)
            w["Bell"] = t
            w["Tendril_Upper"] = 1.0 - t
        elif z_norm >= 0.52:
            w["Tendril_Upper"] = 1.0
        elif z_norm >= 0.44:
            t = smooth01((z_norm - 0.44) / 0.08)
            w["Tendril_Upper"] = t
            w["Tendril_Mid"] = 1.0 - t
        elif z_norm >= 0.28:
            w["Tendril_Mid"] = 1.0
        elif z_norm >= 0.20:
            t = smooth01((z_norm - 0.20) / 0.08)
            w["Tendril_Mid"] = t
            w["Tendril_Lower"] = 1.0 - t
        else:
            w["Tendril_Lower"] = 1.0
        add_weights_dict(vgroups, v.index, w)

    mod = mesh_obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj
    mesh_obj.parent = arm_obj

    def b_idle(pb):
        for f, dz, tu, tm, tl, sc in [
            (0,  0.00,  0.0,   0.0,   0.0,  1.00),
            (12, 0.03, -6.0,   5.0,  -4.0,  1.04),
            (24, 0.05,  0.0,  -7.0,   8.0,  1.01),
            (36, 0.02,  6.0,   4.0,  -8.0,  0.97),
            (48, 0.00,  0.0,   0.0,   0.0,  1.00),
        ]:
            key_bone(pb["Bell"], f, loc=(0.0, dz, 0.0), rot_deg=(2.0, 0.0, 0.0), scale=(sc, 1.0 / math.sqrt(sc), sc))
            key_bone(pb["Tendril_Upper"], f, rot_deg=(tu, 0.0, tu * 0.4))
            key_bone(pb["Tendril_Mid"], f, rot_deg=(tm, 0.0, -tm * 0.5))
            key_bone(pb["Tendril_Lower"], f, rot_deg=(tl, 0.0, tl * 0.6))

    def b_walk(pb):
        # Forward jet-propulsion tilt (+12 deg) + trailing undulating tentacles
        for f, dz, tu, tm, tl in [
            (0,  0.00, -14.0, -18.0, -12.0),
            (6,  0.03,  -8.0, -24.0, -22.0),
            (12, 0.01, -16.0, -14.0, -10.0),
            (18, -0.02, -22.0, -20.0, -24.0),
            (24, 0.00, -14.0, -18.0, -12.0),
        ]:
            key_bone(pb["Bell"], f, loc=(0.0, dz, 0.0), rot_deg=(12.0, 0.0, 0.0))
            key_bone(pb["Tendril_Upper"], f, rot_deg=(tu, 0.0, 0.0))
            key_bone(pb["Tendril_Mid"], f, rot_deg=(tm, 0.0, 0.0))
            key_bone(pb["Tendril_Lower"], f, rot_deg=(tl, 0.0, 0.0))

    def b_attack(pb):
        for f, bp, tu, tm, sc in [
            (0,  0.0,   0.0,   0.0,  1.00),
            (4, -9.0,  14.0,  16.0,  1.09),
            (10, 8.0, -18.0, -22.0,  0.96),
            (18, 0.0,   0.0,   0.0,  1.00),
        ]:
            key_bone(pb["Bell"], f, rot_deg=(bp, 0.0, 0.0), scale=(sc, 1.0 / math.sqrt(sc), sc))
            key_bone(pb["Tendril_Upper"], f, rot_deg=(tu, 0.0, 0.0))
            key_bone(pb["Tendril_Mid"], f, rot_deg=(tm, 0.0, 0.0))
            key_bone(pb["Tendril_Lower"], f, rot_deg=(-tm * 0.6, 0.0, 0.0))

    return arm_obj, (b_idle, b_walk, b_attack), (48, 24, 18)


def _point_seg_dist(pt, a, b):
    px, py, pz = pt
    ax, ay, az = a
    bx, by, bz = b
    vx, vy, vz = bx - ax, by - ay, bz - az
    vv = vx * vx + vy * vy + vz * vz
    if vv <= 1e-12:
        return math.sqrt((px - ax) ** 2 + (py - ay) ** 2 + (pz - az) ** 2)
    t = ((px - ax) * vx + (py - ay) * vy + (pz - az) * vz) / vv
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    dx = px - (ax + t * vx)
    dy = py - (ay + t * vy)
    dz = pz - (az + t * vz)
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def assign_geodesic_biped_weights(mesh_obj, arm_obj, vgroups, bones, h, archetype):
    """Weld UV seams into a topological surface graph and run multi-bone Dijkstra geodesic skinning."""
    verts = mesh_obj.data.vertices
    n_verts = len(verts)
    weld_map = {}
    v_to_nid = [0] * n_verts
    nid_sum = []
    nid_cnt = []
    nid_verts = []

    for v in verts:
        co = v.co
        key = (round(co.x * 200.0), round(co.y * 200.0), round(co.z * 200.0))
        nid = weld_map.get(key)
        if nid is None:
            nid = len(nid_sum)
            weld_map[key] = nid
            nid_sum.append([co.x, co.y, co.z])
            nid_cnt.append(1)
            nid_verts.append([v.index])
        else:
            s = nid_sum[nid]
            s[0] += co.x
            s[1] += co.y
            s[2] += co.z
            nid_cnt[nid] += 1
            nid_verts[nid].append(v.index)
        v_to_nid[v.index] = nid

    n_nodes = len(nid_sum)
    nid_pos = [(s[0] / c, s[1] / c, s[2] / c) for s, c in zip(nid_sum, nid_cnt)]
    adj = [{} for _ in range(n_nodes)]
    for poly in mesh_obj.data.polygons:
        pvs = poly.vertices
        m = len(pvs)
        for i in range(m):
            na = v_to_nid[pvs[i]]
            nb = v_to_nid[pvs[(i + 1) % m]]
            if na == nb:
                continue
            pa = nid_pos[na]
            pb = nid_pos[nb]
            w = math.sqrt((pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2 + (pa[2] - pb[2]) ** 2)
            prev = adj[na].get(nb)
            if prev is None or w < prev:
                adj[na][nb] = w
                adj[nb][na] = w
    adj_list = [list(d.items()) for d in adj]

    segs = {
        b: (tuple(arm_obj.data.bones[b].head_local), tuple(arm_obj.data.bones[b].tail_local))
        for b in bones
    }

    def nearest_k(cand_indices, seg, k):
        if not cand_indices:
            cand_indices = list(range(n_nodes))
        scored = [(_point_seg_dist(nid_pos[idx], seg[0], seg[1]), idx) for idx in cand_indices]
        scored.sort(key=lambda x: x[0])
        return [idx for _, idx in scored[:k]]

    foot_y_lim = (0.30 * h) if archetype == "biped_predator" else (0.42 * h)
    inf = 1e18
    gd = {}

    for b in bones:
        seg = segs[b]
        seeds = []
        if b == "Torso":
            cands = [i for i, (x, y, z) in enumerate(nid_pos) if z >= 0.62 * h and abs(y) <= 0.16 * h]
            seeds = nearest_k(cands, seg, 25)
        elif b == "Pelvis":
            cands = [i for i, (x, y, z) in enumerate(nid_pos) if 0.42 * h <= z <= 0.56 * h and abs(y) <= 0.12 * h]
            tail_seeds = [i for i, (x, y, z) in enumerate(nid_pos) if x < -0.35 * h]
            seeds = list(set(nearest_k(cands, seg, 25)) | set(tail_seeds))
        elif b.startswith("Thigh_"):
            sy = 1.0 if b.endswith("_L") else -1.0
            cands = [i for i, (x, y, z) in enumerate(nid_pos) if y * sy > 0.04 * h and 0.26 * h <= z <= 0.48 * h and abs(x) <= 0.22 * h]
            seeds = nearest_k(cands, seg, 20)
        elif b.startswith("Shin_"):
            sy = 1.0 if b.endswith("_L") else -1.0
            cands = [i for i, (x, y, z) in enumerate(nid_pos) if y * sy > 0.04 * h and 0.09 * h <= z <= 0.28 * h and abs(x) <= 0.22 * h]
            seeds = nearest_k(cands, seg, 20)
        elif b.startswith("Foot_"):
            sy = 1.0 if b.endswith("_L") else -1.0
            cands = [
                i for i, (x, y, z) in enumerate(nid_pos)
                if y * sy > 0.04 * h and z <= 0.09 * h and x >= -0.28 * h and abs(y) <= foot_y_lim
            ]
            seeds = nearest_k(cands, seg, 20)
        elif b.startswith("UpperArm_"):
            sy = 1.0 if b.endswith("_L") else -1.0
            cands = [i for i, (x, y, z) in enumerate(nid_pos) if y * sy >= 0.16 * h and 0.55 * h <= z <= 0.80 * h]
            seeds = nearest_k(cands, seg, 25)
        elif b.startswith("Forearm_"):
            sy = 1.0 if b.endswith("_L") else -1.0
            cands = [
                i for i, (x, y, z) in enumerate(nid_pos)
                if y * sy >= 0.18 * h and 0.22 * h <= z <= 0.56 * h and x >= -0.22 * h
            ]
            seeds = nearest_k(cands, seg, 25)
            if archetype == "biped_predator":
                claw_seeds = [
                    i for i, (x, y, z) in enumerate(nid_pos)
                    if y * sy >= 0.0 and 0.15 * h <= z <= 0.48 * h and x >= 0.24 * h
                ]
                seeds = list(set(seeds) | set(claw_seeds))

        dist_arr = [inf] * n_nodes
        pq = []
        for s in seeds:
            dist_arr[s] = 0.0
            heapq.heappush(pq, (0.0, s))
        while pq:
            d, u = heapq.heappop(pq)
            if d > dist_arr[u]:
                continue
            for v_n, ew in adj_list[u]:
                nd = d + ew
                if nd < dist_arr[v_n]:
                    dist_arr[v_n] = nd
                    heapq.heappush(pq, (nd, v_n))
        gd[b] = dist_arr

    sigma = 0.045 * h
    inv_sig2 = 1.0 / max(1e-8, sigma * sigma)

    for nid in range(n_nodes):
        d_vals = {b: gd[b][nid] for b in bones}
        d_min = min(d_vals.values())
        if d_min >= inf * 0.5:
            p = nid_pos[nid]
            d_vals = {b: _point_seg_dist(p, segs[b][0], segs[b][1]) for b in bones}
            d_min = min(d_vals.values())

        raw = []
        for b in bones:
            dd = d_vals[b] - d_min
            if dd < 4.0 * sigma:
                wt = math.exp(-(dd * dd) * inv_sig2)
                if wt >= 0.03:
                    raw.append((wt, b))
        raw.sort(key=lambda x: x[0], reverse=True)
        top3 = raw[:3]
        if not top3:
            best_b = min(bones, key=lambda b: d_vals[b])
            top3 = [(1.0, best_b)]
        tot = sum(wt for wt, _ in top3)
        v_indices = nid_verts[nid]
        for wt, b in top3:
            vgroups[b].add(v_indices, wt / tot, "REPLACE")

    print(f"[{mesh_obj.name}] Geodesic skinning applied: {n_nodes} welded nodes across {len(bones)} bones")


def rig_biped_unit(mesh_obj, h, archetype):
    arm_data = bpy.data.armatures.new(f"{mesh_obj.name}_Rig")
    arm_obj = bpy.data.objects.new(f"{mesh_obj.name}_Rig", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    if archetype == "hover_biped":
        hip_z, waist_z, torso_top = 0.44 * h, 0.56 * h, 0.90 * h
        hip_y, knee_z, ankle_z = 0.12 * h, 0.25 * h, 0.05 * h
        sh_z, elb_z, wr_z, arm_y = 0.78 * h, 0.58 * h, 0.40 * h, 0.22 * h
    else:
        hip_z, waist_z, torso_top = 0.44 * h, 0.54 * h, 0.89 * h
        hip_y, knee_z, ankle_z = 0.12 * h, 0.26 * h, 0.075 * h
        sh_z, elb_z, wr_z, arm_y = 0.75 * h, 0.56 * h, 0.36 * h, 0.23 * h

    set_bone(arm_data, "Root", (0.0, 0.0, 0.0), (0.0, 0.0, 0.12 * h), None, (1, 0, 0))
    set_bone(arm_data, "Pelvis", (0.0, 0.0, hip_z), (0.0, 0.0, waist_z), "Root", (1, 0, 0))
    set_bone(arm_data, "Torso", (0.0, 0.0, waist_z), (0.0, 0.0, torso_top), "Pelvis", (1, 0, 0))

    for s, sy in [("L", 1.0), ("R", -1.0)]:
        set_bone(arm_data, f"Thigh_{s}", (0.0, sy * hip_y, hip_z), (0.02 * h, sy * hip_y, knee_z), "Pelvis", (1, 0, 0))
        set_bone(arm_data, f"Shin_{s}", (0.02 * h, sy * hip_y, knee_z), (-0.01 * h, sy * (hip_y + 0.01 * h), ankle_z), f"Thigh_{s}", (1, 0, 0))
        set_bone(arm_data, f"Foot_{s}", (-0.01 * h, sy * (hip_y + 0.01 * h), ankle_z), (0.03 * h, sy * (hip_y + 0.01 * h), 0.0), f"Shin_{s}", (1, 0, 0))

        set_bone(arm_data, f"UpperArm_{s}", (-0.02 * h, sy * arm_y, sh_z), (-0.02 * h, sy * (arm_y + 0.05 * h), elb_z), "Torso", (1, 0, 0))
        set_bone(arm_data, f"Forearm_{s}", (-0.02 * h, sy * (arm_y + 0.05 * h), elb_z), (0.04 * h, sy * (arm_y + 0.06 * h), wr_z), f"UpperArm_{s}", (1, 0, 0))

    bpy.ops.object.mode_set(mode="OBJECT")

    bones = [
        "Pelvis", "Torso",
        "Thigh_L", "Shin_L", "Foot_L",
        "Thigh_R", "Shin_R", "Foot_R",
        "UpperArm_L", "Forearm_L",
        "UpperArm_R", "Forearm_R",
    ]
    vgroups = {b: mesh_obj.vertex_groups.new(name=b) for b in bones}

    if archetype == "hover_biped":
        for v in mesh_obj.data.vertices:
            x, y, z = v.co.x, v.co.y, v.co.z
            zn = z / max(0.001, h)
            ay = abs(y)
            side = "L" if y >= 0.0 else "R"
            w = {}

            if zn >= 0.80:
                w["Torso"] = 1.0
            elif zn >= 0.12 and (ay >= 0.25 or x >= 0.07):
                if zn >= 0.74:
                    t = smooth01((zn - 0.74) / 0.06)
                    w["Torso"] = t
                    w[f"UpperArm_{side}"] = 1.0 - t
                elif zn >= 0.58:
                    w[f"UpperArm_{side}"] = 1.0
                elif zn >= 0.53:
                    t = smooth01((zn - 0.53) / 0.05)
                    w[f"UpperArm_{side}"] = t
                    w[f"Forearm_{side}"] = 1.0 - t
                else:
                    w[f"Forearm_{side}"] = 1.0
            elif zn >= 0.56:
                w["Torso"] = 1.0
            elif zn >= 0.50:
                t = smooth01((zn - 0.50) / 0.06)
                w["Torso"] = t
                w["Pelvis"] = 1.0 - t
            elif zn >= 0.40:
                if ay <= 0.075 * h:
                    w["Pelvis"] = 1.0
                elif ay < 0.115 * h:
                    t = smooth01((ay - 0.075 * h) / (0.04 * h))
                    w["Pelvis"] = 1.0 - t
                    w[f"Thigh_{side}"] = t
                else:
                    w[f"Thigh_{side}"] = 1.0
            else:
                if zn >= 0.28:
                    w[f"Thigh_{side}"] = 1.0
                elif zn >= 0.24:
                    t = smooth01((zn - 0.24) / 0.04)
                    w[f"Thigh_{side}"] = t
                    w[f"Shin_{side}"] = 1.0 - t
                elif zn >= 0.085:
                    w[f"Shin_{side}"] = 1.0
                elif zn >= 0.065:
                    t = smooth01((zn - 0.065) / 0.02)
                    w[f"Shin_{side}"] = t
                    w[f"Foot_{side}"] = 1.0 - t
                else:
                    w[f"Foot_{side}"] = 1.0

            add_weights_dict(vgroups, v.index, w)
    else:
        assign_geodesic_biped_weights(mesh_obj, arm_obj, vgroups, bones, h, archetype)

    mod = mesh_obj.modifiers.new("Armature", "ARMATURE")
    mod.object = arm_obj
    mesh_obj.parent = arm_obj

    if archetype == "hover_biped":
        def b_idle(pb):
            for f, dz, pitch in [(0, 0.0, 0.0), (24, 0.028, 2.5), (48, 0.0, 0.0)]:
                key_bone(pb["Pelvis"], f, loc=(0.0, dz, 0.0), rot_deg=(2.0, 0.0, 0.0))
                key_bone(pb["Torso"], f, rot_deg=(pitch, 0.0, 0.0))
                key_bone(pb["Thigh_L"], f, rot_deg=(10.0, 0.0, 0.0))
                key_bone(pb["Shin_L"], f, rot_deg=(-22.0, 0.0, 0.0))
                key_bone(pb["Thigh_R"], f, rot_deg=(14.0, 0.0, 0.0))
                key_bone(pb["Shin_R"], f, rot_deg=(-28.0, 0.0, 0.0))

        def b_walk(pb):
            # Forward hover-glide (+14 deg) with swept-back trailing legs
            for f, dz, tl, tr in [(0, 0.0, -16.0, -22.0), (12, 0.024, -24.0, -14.0), (24, 0.0, -16.0, -22.0)]:
                key_bone(pb["Pelvis"], f, loc=(0.0, dz, 0.0), rot_deg=(8.0, 0.0, 0.0))
                key_bone(pb["Torso"], f, rot_deg=(6.0, 0.0, 0.0))
                key_bone(pb["Thigh_L"], f, rot_deg=(tl, 0.0, 0.0))
                key_bone(pb["Shin_L"], f, rot_deg=(-24.0, 0.0, 0.0))
                key_bone(pb["Thigh_R"], f, rot_deg=(tr, 0.0, 0.0))
                key_bone(pb["Shin_R"], f, rot_deg=(-28.0, 0.0, 0.0))
                key_bone(pb["UpperArm_L"], f, rot_deg=(-8.0, 0.0, 4.0))
                key_bone(pb["UpperArm_R"], f, rot_deg=(10.0, 0.0, -4.0))

        def b_attack(pb):
            for f, tp, ty, ar in [(0, 0.0, 0.0, 0.0), (4, 9.0, 14.0, 28.0), (11, 3.0, 4.0, 10.0), (18, 0.0, 0.0, 0.0)]:
                key_bone(pb["Torso"], f, rot_deg=(tp, ty, 0.0))
                key_bone(pb["UpperArm_R"], f, rot_deg=(ar, 0.0, 0.0))
                key_bone(pb["Forearm_R"], f, rot_deg=(ar * 0.7, 0.0, 0.0))
                key_bone(pb["UpperArm_L"], f, rot_deg=(-ar * 0.4, 0.0, 0.0))

        return arm_obj, (b_idle, b_walk, b_attack), (48, 24, 18)

    # Predator (Nyx) or Heavy Juggernaut (Maw)
    th_f, th_b, kn_l = (30.0, -24.0, -48.0) if archetype == "biped_predator" else (28.0, -22.0, -42.0)
    lean = 9.0 if archetype == "biped_predator" else 5.0
    bounce_scale = h / 1.25

    def b_idle(pb):
        for f, dz, pitch in [(0, 0.0, 0.0), (24, -0.015 * bounce_scale, 2.5), (48, 0.0, 0.0)]:
            key_bone(pb["Pelvis"], f, loc=(0.0, dz, 0.0), rot_deg=(lean * 0.2, 0.0, 0.0))
            key_bone(pb["Torso"], f, rot_deg=(pitch + lean * 0.3, 0.0, 0.0))
            key_bone(pb["UpperArm_L"], f, rot_deg=(-pitch * 0.8, 0.0, 3.0))
            key_bone(pb["UpperArm_R"], f, rot_deg=(-pitch * 0.8, 0.0, -3.0))

    def b_walk(pb):
        poses = [
            (0,  (+0.016 * bounce_scale, -0.026 * bounce_scale, 0.0), (2.5, 4.0, -1.5), (lean, -6.0, 0.0),
                 (th_f, 0.0, 0.0), (-4.0, 0.0, 0.0), (12.0, 0.0, 0.0),
                 (th_b, 0.0, 0.0), (-16.0, 0.0, 0.0), (-16.0, 0.0, 0.0),
                 (-8.0, 0.0, 2.0), (8.0, 0.0, 0.0), (8.0, 0.0, -2.0), (8.0, 0.0, 0.0)),
            (6,  (0.0, +0.018 * bounce_scale, 0.0), (1.0, 0.0, 2.0), (lean * 0.7, 0.0, 0.0),
                 (4.0, 0.0, 0.0), (-8.0, 0.0, 0.0), (4.0, 0.0, 0.0),
                 (16.0, 0.0, 0.0), (kn_l, 0.0, 0.0), (-10.0, 0.0, 0.0),
                 (0.0, 0.0, 2.0), (6.0, 0.0, 0.0), (0.0, 0.0, -2.0), (6.0, 0.0, 0.0)),
            (12, (-0.016 * bounce_scale, -0.026 * bounce_scale, 0.0), (2.5, -4.0, 1.5), (lean, 6.0, 0.0),
                 (th_b, 0.0, 0.0), (-16.0, 0.0, 0.0), (-16.0, 0.0, 0.0),
                 (th_f, 0.0, 0.0), (-4.0, 0.0, 0.0), (12.0, 0.0, 0.0),
                 (8.0, 0.0, 2.0), (8.0, 0.0, 0.0), (-8.0, 0.0, -2.0), (8.0, 0.0, 0.0)),
            (18, (0.0, +0.018 * bounce_scale, 0.0), (1.0, 0.0, -2.0), (lean * 0.7, 0.0, 0.0),
                 (16.0, 0.0, 0.0), (kn_l, 0.0, 0.0), (-10.0, 0.0, 0.0),
                 (4.0, 0.0, 0.0), (-8.0, 0.0, 0.0), (4.0, 0.0, 0.0),
                 (0.0, 0.0, 2.0), (6.0, 0.0, 0.0), (0.0, 0.0, -2.0), (6.0, 0.0, 0.0)),
            (24, (+0.016 * bounce_scale, -0.026 * bounce_scale, 0.0), (2.5, 4.0, -1.5), (lean, -6.0, 0.0),
                 (th_f, 0.0, 0.0), (-4.0, 0.0, 0.0), (12.0, 0.0, 0.0),
                 (th_b, 0.0, 0.0), (-16.0, 0.0, 0.0), (-16.0, 0.0, 0.0),
                 (-8.0, 0.0, 2.0), (8.0, 0.0, 0.0), (8.0, 0.0, -2.0), (8.0, 0.0, 0.0)),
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

    def b_attack(pb):
        if archetype == "biped_predator":
            for f, tp, ty, al, ar in [(0, 4.0, 0.0, 0.0, 0.0), (4, -4.0, -14.0, 34.0, -10.0), (9, 12.0, 16.0, 18.0, 38.0), (18, 4.0, 0.0, 0.0, 0.0)]:
                key_bone(pb["Torso"], f, rot_deg=(tp, ty, 0.0))
                key_bone(pb["UpperArm_L"], f, rot_deg=(al, 0.0, 6.0))
                key_bone(pb["Forearm_L"], f, rot_deg=(24.0 + al * 0.4, 0.0, 0.0))
                key_bone(pb["UpperArm_R"], f, rot_deg=(ar, 0.0, -6.0))
                key_bone(pb["Forearm_R"], f, rot_deg=(24.0 + ar * 0.4, 0.0, 0.0))
        else:
            # Heavy overhead double-smash
            for f, tp, arm in [(0, 0.0, 0.0), (5, -10.0, 42.0), (10, 16.0, -18.0), (18, 0.0, 0.0)]:
                key_bone(pb["Torso"], f, rot_deg=(tp, 0.0, 0.0))
                key_bone(pb["UpperArm_L"], f, rot_deg=(arm, 0.0, 5.0))
                key_bone(pb["UpperArm_R"], f, rot_deg=(arm, 0.0, -5.0))
                key_bone(pb["Forearm_L"], f, rot_deg=(18.0, 0.0, 0.0))
                key_bone(pb["Forearm_R"], f, rot_deg=(18.0, 0.0, 0.0))

    return arm_obj, (b_idle, b_walk, b_attack), (48, 24, 18)


def render_preview(arm_obj, walk_action, slug, h, extra_f12=False):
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

    s = max(h / 1.25, 1.45 if slug == "axiom_vector" else 0.0)
    target = Vector((0.0, 0.0, 0.50 * h))
    cam.location = Vector((1.65 * s, -2.35 * s, 0.85 * h))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()

    scene.frame_set(0)
    bpy.context.view_layer.update()
    scene.render.filepath = os.path.join(SCRATCH, f"preview_{slug}.png")
    bpy.ops.render.render(write_still=True)

    if extra_f12:
        scene.frame_set(12)
        bpy.context.view_layer.update()
        scene.render.filepath = os.path.join(SCRATCH, f"preview_{slug}_f12.png")
        bpy.ops.render.render(write_still=True)

    bpy.data.objects.remove(cam, do_unlink=True)
    arm_obj.animation_data.action = None
    reset_pose(arm_obj)


def process_unit(slug, cfg):
    src_glb = os.path.join(HIGHPOLY_DIR, f"{slug}.glb")
    out_glb = os.path.join(OUT_DIR, f"{slug}.glb")
    if not os.path.isfile(src_glb):
        raise FileNotFoundError(f"Missing highpoly source GLB: {src_glb}")

    clear_scene()
    bpy.ops.import_scene.gltf(filepath=src_glb)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    if len(meshes) > 1:
        bpy.ops.object.join()
    mesh_obj = bpy.context.view_layer.objects.active
    mesh_obj.name = f"{slug}_mesh"

    yaw = cfg["yaw_deg"]
    if abs(yaw) > 1e-4:
        mesh_obj.data.transform(Matrix.Rotation(math.radians(yaw), 4, "Z"))
        mesh_obj.data.update()

    h = cfg["height"]
    zs = [v.co.z for v in mesh_obj.data.vertices]
    scale = h / max(0.001, max(zs) - min(zs))
    minz = min(zs)
    mesh_obj.data.transform(Matrix.Scale(scale, 4) @ Matrix.Translation((0.0, 0.0, -minz)))
    mesh_obj.data.update()

    if cfg["boot_center"] or cfg["archetype"] == "hover_biped":
        # Center on upper torso/hip slice so long tails (Nyx/Maw) or extended spears (Tessera) never shift root off-center
        core = [v.co for v in mesh_obj.data.vertices if 0.48 * h <= v.co.z <= 0.78 * h]
        cxs = sorted(p.x for p in core)
        cx = cxs[len(cxs) // 2]
        cy = 0.5 * (min(p.y for p in core) + max(p.y for p in core))
    else:
        pts = [v.co for v in mesh_obj.data.vertices]
        cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
        cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
    mesh_obj.data.transform(Matrix.Translation((-cx, -cy, 0.0)))
    mesh_obj.data.update()

    low = [v.co for v in mesh_obj.data.vertices if v.co.z < 0.05]
    print(
        f"[{slug}] pre-decimate verts={len(mesh_obj.data.vertices)} polys={len(mesh_obj.data.polygons)} "
        f"lowX=[{min((p.x for p in low), default=0):.3f},{max((p.x for p in low), default=0):.3f}] "
        f"lowY=[{min((p.y for p in low), default=0):.3f},{max((p.y for p in low), default=0):.3f}]"
    )

    if len(mesh_obj.data.polygons) > 55000:
        dec = mesh_obj.modifiers.new("Decimate", "DECIMATE")
        dec.decimate_type = "COLLAPSE"
        dec.ratio = 45000.0 / float(len(mesh_obj.data.polygons))
        bpy.ops.object.modifier_apply(modifier=dec.name)
    print(f"[{slug}] post-decimate verts={len(mesh_obj.data.vertices)} polys={len(mesh_obj.data.polygons)}")

    arch = cfg["archetype"]
    if arch == "hover_craft":
        arm_obj, fns, ends = rig_hover_craft(mesh_obj, h)
    elif arch == "hover_construct":
        arm_obj, fns, ends = rig_hover_construct(mesh_obj, h)
    elif arch == "jellyfish":
        arm_obj, fns, ends = rig_jellyfish(mesh_obj, h)
    else:
        arm_obj, fns, ends = rig_biped_unit(mesh_obj, h, arch)

    bpy.context.scene.render.fps = 30
    setup_pose_modes(arm_obj)
    create_action_and_push_nla(arm_obj, "Idle", ends[0], fns[0])
    walk_act = create_action_and_push_nla(arm_obj, "Walk", ends[1], fns[1])
    create_action_and_push_nla(arm_obj, "Attack", ends[2], fns[2])

    bpy.ops.object.mode_set(mode="OBJECT")
    render_preview(arm_obj, walk_act, slug, h, extra_f12=(arch in ("biped_predator", "biped_heavy")))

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
            filepath=out_glb,
            export_format="GLB",
            export_image_format="AUTO",
            use_selection=True,
            export_yup=True,
            export_apply=False,
            export_animations=True,
            export_animation_mode="NLA_TRACKS",
            export_nla_strips=True,
        )
    print(f"[{slug}] Exported -> {out_glb} ({os.path.getsize(out_glb)} bytes)")

    for rel in [
        os.path.join("web-client", "public", "assets", "models", f"{slug}.glb"),
        os.path.join("unreal-client", "Content", "Models", f"{slug}.glb"),
        os.path.join("unity-client", "Assets", "Models", f"{slug}.glb"),
    ]:
        dst = os.path.join(REPO_ROOT, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(out_glb, dst)
        print(f"[{slug}] Deployed -> {dst}")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="", help="Comma-separated slugs to process")
    args = parser.parse_args(argv)
    only_set = {s.strip() for s in args.only.split(",") if s.strip()} if args.only else None

    for slug, cfg in UNIT_SPECS.items():
        if only_set is not None and slug not in only_set:
            continue
        process_unit(slug, cfg)


if __name__ == "__main__":
    main()
