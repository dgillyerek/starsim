
import bpy, bmesh, math, random, os
import numpy as np
from mathutils import Vector, Euler, Matrix
from pathlib import Path

SRC_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "axiom_weaver.glb")
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "axiom_weaver_wreck.glb")

def regrade_image(img, scale_rgb=(1.0,1.0,1.0), sat=1.0, gamma=1.0, noise_char=0.0, max_res=768, seed=42):
    w, h = img.size[0], img.size[1]
    if w == 0 or h == 0: return
    if max(w, h) > max_res:
        s = max_res / float(max(w, h))
        img.scale(max(1, int(w * s)), max(1, int(h * s)))
        w, h = img.size[0], img.size[1]
    arr = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    arr = arr.reshape((h, w, 4))
    rgb = np.clip(arr[:, :, :3], 0.0, 1.0)
    if gamma != 1.0:
        rgb = np.power(np.clip(rgb, 1e-6, 1.0), gamma)
    if sat != 1.0:
        luma = 0.2126 * rgb[:, :, 0:1] + 0.7152 * rgb[:, :, 1:2] + 0.0722 * rgb[:, :, 2:3]
        rgb = luma + (rgb - luma) * sat
    rgb[:, :, 0] *= scale_rgb[0]
    rgb[:, :, 1] *= scale_rgb[1]
    rgb[:, :, 2] *= scale_rgb[2]
    if noise_char > 0.0:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        u = xx / float(w) * 6.283185
        v = yy / float(h) * 6.283185
        n = (0.45 * np.sin(u * 3.0 + seed) * np.cos(v * 3.0 - seed * 0.7)
           + 0.35 * np.sin(u * 8.0 - v * 6.0 + seed * 1.3)
           + 0.20 * np.cos(u * 15.0 + v * 13.0 - seed * 2.1))
        char = np.clip(1.0 - noise_char * (0.5 + 0.5 * n), 0.18, 1.0)
        rgb *= char[:, :, None]
    arr[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    img.pixels.foreach_set(arr.ravel())
    img.pack()

def make_mat(name, base_color, metallic=0.2, roughness=0.5, emission=None, emission_strength=0.0, alpha=1.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = 'BLEND'
    if emission is not None and emission_strength > 0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat

def bake_meshes_world():
    bpy.context.view_layer.update()
    for o in list(bpy.data.objects):
        if o.type == 'MESH':
            mw = o.matrix_world.copy()
            o.parent = None
            o.data.transform(mw)
            o.matrix_world = Matrix.Identity(4)
            o.data.update()

def freeze_and_strip_rigs():
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in list(bpy.data.objects):
        if obj.type == 'MESH':
            eval_obj = obj.evaluated_get(depsgraph)
            new_me = bpy.data.meshes.new_from_object(eval_obj, preserve_all_data_layers=True, depsgraph=depsgraph)
            mw = obj.matrix_world.copy()
            obj.modifiers.clear()
            obj.vertex_groups.clear()
            obj.parent = None
            obj.data = new_me
            obj.data.transform(mw)
            obj.matrix_world = Matrix.Identity(4)
            if obj.animation_data:
                obj.animation_data_clear()
    for obj in list(bpy.data.objects):
        if obj.type in ('ARMATURE', 'EMPTY', 'LIGHT', 'CAMERA'):
            bpy.data.objects.remove(obj, do_unlink=True)
    for act in list(bpy.data.actions):
        bpy.data.actions.remove(act, do_unlink=True)

def world_bbox(objs):
    mins = Vector((1e9, 1e9, 1e9))
    maxs = Vector((-1e9, -1e9, -1e9))
    for o in objs:
        if o.type != 'MESH': continue
        for v in o.data.vertices:
            c = o.matrix_world @ v.co
            if c.x < mins.x: mins.x = c.x
            if c.y < mins.y: mins.y = c.y
            if c.z < mins.z: mins.z = c.z
            if c.x > maxs.x: maxs.x = c.x
            if c.y > maxs.y: maxs.y = c.y
            if c.z > maxs.z: maxs.z = c.z
    return mins, maxs

def ground_and_center(center_xy=True):
    bake_meshes_world()
    objs = [o for o in bpy.data.objects if o.type == 'MESH']
    mins, maxs = world_bbox(objs)
    dx = -0.5 * (mins.x + maxs.x) if center_xy else 0.0
    dy = -0.5 * (mins.y + maxs.y) if center_xy else 0.0
    dz = -mins.z
    T = Matrix.Translation((dx, dy, dz))
    for o in objs:
        o.data.transform(T)
        o.data.update()
    return world_bbox(objs)

def pose_world(arm, bone_name, rx=0.0, ry=0.0, rz=0.0):
    pb = arm.pose.bones.get(bone_name)
    if not pb: return
    bpy.context.view_layer.update()
    R = Euler((math.radians(rx), math.radians(ry), math.radians(rz)), 'XYZ').to_matrix().to_4x4()
    head = pb.matrix.translation.copy()
    pb.matrix = Matrix.Translation(head) @ R @ Matrix.Translation(-head) @ pb.matrix
    bpy.context.view_layer.update()

def decimate_to_budget(max_tris=13500):
    objs = [o for o in bpy.data.objects if o.type == 'MESH']
    total = 0; counts = []
    for o in objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total += t; counts.append((t, o))
    if total <= max_tris: return total
    small_tris = sum(t for t, _ in counts if t < 500)
    big_tris = total - small_tris
    target_big = max(2000, max_tris - small_tris)
    ratio = max(0.08, min(0.95, target_big / float(max(1, big_tris))))
    bpy.ops.object.select_all(action='DESELECT')
    for t, o in counts:
        if t >= 500:
            bpy.context.view_layer.objects.active = o
            mod = o.modifiers.new("Decimate", 'DECIMATE')
            mod.ratio = ratio
            bpy.ops.object.modifier_apply(modifier=mod.name)
    return sum(len(o.data.loop_triangles) for o in objs if (o.data.calc_loop_triangles() or True))


def add_broken_ring_arc(name, radius, tube_r, start_deg, end_deg, loc, rot, mat_gold, mat_cyan):
    bm = bmesh.new(); steps = 18; segs = 8; rings = []
    for i in range(steps + 1):
        a = math.radians(start_deg + (end_deg - start_deg) * i / steps)
        p = Vector((math.cos(a) * radius, math.sin(a) * radius, 0.0))
        rad_dir = Vector((math.cos(a), math.sin(a), 0.0)); up = Vector((0, 0, 1))
        rings.append([bm.verts.new(p + (rad_dir*math.cos(2*math.pi*s/segs) + up*math.sin(2*math.pi*s/segs))*tube_r) for s in range(segs)])
    for i in range(steps):
        for s in range(segs):
            s2 = (s + 1) % segs
            bm.faces.new((rings[i][s], rings[i][s2], rings[i+1][s2], rings[i+1][s]))
    bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    obj = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(obj)
    obj.location = loc; obj.rotation_euler = rot; obj.data.materials.append(mat_gold)

    mid_a = math.radians(0.5 * (start_deg + end_deg))
    wp = Matrix.Translation(loc) @ Euler(rot, 'XYZ').to_matrix().to_4x4() @ Vector((math.cos(mid_a)*radius, math.sin(mid_a)*radius, 0.0))
    bm2 = bmesh.new(); bmesh.ops.create_icosphere(bm2, subdivisions=2, radius=tube_r * 1.4)
    me2 = bpy.data.meshes.new(name + "_orb"); bm2.to_mesh(me2); bm2.free()
    orb = bpy.data.objects.new(name + "_orb", me2); bpy.context.collection.objects.link(orb)
    orb.location = wp; orb.data.materials.append(mat_cyan)

def add_shard(name, loc, scale, rot, mat, seed=1):
    rng = random.Random(seed)
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    for v in bm.verts:
        v.co.x *= scale[0] * rng.uniform(0.7, 1.3)
        v.co.y *= scale[1] * rng.uniform(0.7, 1.3)
        v.co.z *= scale[2] * rng.uniform(0.6, 1.2)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    o.location = loc; o.rotation_euler = rot; o.data.materials.append(mat)

def add_arc(name, pts, radius, mat):
    bm = bmesh.new(); segs = 6; rings = []
    for i, p in enumerate(pts):
        p = Vector(p)
        t = (Vector(pts[1]) - p).normalized() if i == 0 else ((p - Vector(pts[-2])).normalized() if i == len(pts)-1 else (Vector(pts[i+1]) - Vector(pts[i-1])).normalized())
        up = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
        u = t.cross(up).normalized(); v = t.cross(u).normalized()
        r = radius * (0.6 if (i == 0 or i == len(pts)-1) else 1.0)
        rings.append([bm.verts.new(p + (u*math.cos(2*math.pi*s/segs) + v*math.sin(2*math.pi*s/segs))*r) for s in range(segs)])
    for i in range(len(rings)-1):
        for s in range(segs):
            s2 = (s + 1) % segs
            bm.faces.new((rings[i][s], rings[i][s2], rings[i+1][s2], rings[i+1][s]))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    o.data.materials.append(mat)

def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)
    freeze_and_strip_rigs()
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']

    for img in bpy.data.images:
        n = img.name.lower()
        if "emissive" in n:
            regrade_image(img, scale_rgb=(0.68, 0.90, 1.0), sat=1.05, gamma=1.1, noise_char=0.28, max_res=768, seed=21)
        elif "albedo" in n or "base" in n or "color" in n:
            regrade_image(img, scale_rgb=(0.82, 0.84, 0.88), sat=0.84, gamma=1.10, noise_char=0.32, max_res=768, seed=23)
        elif "orm" in n or "rough" in n:
            regrade_image(img, scale_rgb=(1.0, 1.15, 0.90), sat=1.0, gamma=1.0, noise_char=0.0, max_res=768, seed=25)
        else:
            regrade_image(img, max_res=768)

    # Tilt core ~16 deg, sink bottom 32% below ground and cleanly DELETE faces below Z=0 so it embeds like the plate!
    tilt = Euler((math.radians(16.0), math.radians(-12.0), math.radians(10.0)), 'XYZ').to_matrix().to_4x4()
    for o in meshes:
        o.data.transform(tilt)
        o.data.update()

    mins, maxs = world_bbox(meshes)
    cx = 0.5 * (mins.x + maxs.x); cy = 0.5 * (mins.y + maxs.y)
    sink_z = mins.z + (maxs.z - mins.z) * 0.34
    T = Matrix.Translation((-cx, -cy, -sink_z))
    for o in meshes:
        o.data.transform(T)
        # Snap open a chunk of the outer ring (r > 0.45 in front-left quadrant) AND trim submerged vertices cleanly
        bm = bmesh.new(); bm.from_mesh(o.data)
        to_del = []
        for f in bm.faces:
            fc = f.calc_center_median()
            r_xy = math.hypot(fc.x, fc.y)
            if fc.z < -0.02 or (r_xy > 0.46 and fc.x > 0.15 and fc.y < 0.0 and fc.z > 0.12):
                to_del.append(f)
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context='FACES')
        for v in bm.verts:
            if v.co.z < 0.0: v.co.z = 0.0
        bm.to_mesh(o.data); bm.free(); o.data.update()

    mat_gold = make_mat("BrokenGoldRing", (0.55, 0.44, 0.23), metallic=0.84, roughness=0.40)
    mat_cyan = make_mat("ShatteredCyanCrystal", (0.35, 0.88, 1.0), metallic=0.1, roughness=0.16, emission=(0.25, 0.88, 1.0), emission_strength=2.4)
    mat_obs  = make_mat("BrokenObsidian", (0.14, 0.15, 0.18), metallic=0.58, roughness=0.55)
    mat_arc  = make_mat("CyanArc", (0.5, 0.95, 1.0), metallic=0.0, roughness=0.1, emission=(0.35, 0.92, 1.0), emission_strength=3.2)

    # One broken snapped gold ring arc fallen flat on the ground in front-right (matching the plate!)
    add_broken_ring_arc("BrokenRing_Ground", 0.56, 0.030, -55, 65, (0.14, -0.10, 0.032), (math.radians(4), math.radians(-5), math.radians(10)), mat_gold, mat_cyan)

    # Shattered glowing cyan crystal shards & obsidian chunks scattered around base
    add_shard("Crystal_1", (0.68, -0.28, 0.035), (0.085, 0.055, 0.045), (0.3, 0.5, 0.8), mat_cyan, 11)
    add_shard("Crystal_2", (-0.58, -0.32, 0.032), (0.08, 0.05, 0.04), (0.6, 0.2, 1.5), mat_cyan, 12)
    add_shard("Crystal_3", (0.18, 0.64, 0.035), (0.08, 0.05, 0.04), (0.2, 0.8, 2.2), mat_cyan, 13)
    add_shard("ObsShard_1", (0.72, 0.14, 0.025), (0.085, 0.055, 0.025), (0.1, 0.2, 0.5), mat_obs, 21)
    add_shard("ObsShard_2", (-0.52, -0.54, 0.025), (0.08, 0.05, 0.025), (0.2, 0.1, 1.8), mat_obs, 22)
    add_shard("ObsShard_3", (-0.66, 0.08, 0.025), (0.075, 0.048, 0.025), (0.15, 0.25, 2.7), mat_obs, 23)
    add_arc("Arc_1", [(0.38, -0.22, 0.12), (0.48, -0.15, 0.06), (0.56, -0.24, 0.03), (0.64, -0.18, 0.015)], 0.007, mat_arc)

    ground_and_center(False)
    tris = decimate_to_budget(13500)
    ground_and_center(False)
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format='GLB', export_apply=True, export_animations=False, export_skins=False, export_yup=True)
    print(f"BUILT axiom_weaver_wreck tris={tris}")

if __name__ == "__main__":
    main()
