
import bpy, bmesh, math, random, os
import numpy as np
from mathutils import Vector, Euler, Matrix
from pathlib import Path

SRC_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "vanguard_valkyrie.glb")
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "vanguard_valkyrie_wreck.glb")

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


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)

def add_wire(name, pts, r, mat):
    bm = bmesh.new(); segs = 5; rings = []
    for i, p in enumerate(pts):
        p = Vector(p)
        t = (Vector(pts[1]) - p).normalized() if i == 0 else ((p - Vector(pts[-2])).normalized() if i == len(pts)-1 else (Vector(pts[i+1]) - Vector(pts[i-1])).normalized())
        up = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
        u = t.cross(up).normalized(); v = t.cross(u).normalized()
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
    for o in list(bpy.data.objects):
        if o.type == 'MESH' and len(o.data.vertices) < 100 and len(o.vertex_groups) == 0:
            bpy.data.objects.remove(o, do_unlink=True)
    freeze_and_strip_rigs()
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']

    for img in bpy.data.images:
        n = img.name.lower()
        if "emissive" in n:
            regrade_image(img, scale_rgb=(0.95, 0.55, 0.18), sat=1.05, gamma=1.15, noise_char=0.20, max_res=768, seed=61)
        elif "albedo" in n or "base" in n or "color" in n:
            regrade_image(img, scale_rgb=(0.94, 0.93, 0.91), sat=0.88, gamma=1.04, noise_char=0.26, max_res=768, seed=63)
        elif "orm" in n or "rough" in n:
            regrade_image(img, scale_rgb=(1.0, 1.18, 0.86), sat=1.0, gamma=1.0, noise_char=0.0, max_res=768, seed=65)
        else:
            regrade_image(img, max_res=768)

    # Collapse Valkyrie into kneeling/crouched hunched slump (matching the concept plate!)
    # Standing Valkyrie: Z=0..1.75, hips Z=0.78, knees Z=0.50, torso Z=0.92..1.75
    for o in meshes:
        for v in o.data.vertices:
            p = v.co.copy()
            # 1) Upper body (z > 0.78): drop down -0.34m and hunch forward +18 deg around Y + slight damaged roll +5 deg
            if p.z > 0.76:
                w = smoothstep(0.76, 0.94, p.z)
                piv = Vector((0.0, 0.0, 0.88))
                R = Euler((math.radians(5.0)*w, math.radians(18.0)*w, 0.0), 'XYZ').to_matrix()
                p = piv + R @ (p - piv)
                p.z -= 0.34 * w
                p.x += 0.08 * w
            # 2) Knees/legs (z <= 0.78): splay knees outward & forward into crouched/kneeling stance
            else:
                w_mid = smoothstep(0.10, 0.48, p.z) * smoothstep(0.82, 0.50, p.z)
                side = 1.0 if p.y >= 0 else -1.0
                p.x += 0.16 * w_mid
                p.y += 0.10 * side * w_mid
                p.z *= (1.0 - 0.36 * smoothstep(0.12, 0.76, p.z))
            v.co = p
        o.data.update()

    mins, maxs = ground_and_center(True)

    mat_ember = make_mat("ValkEmber", (1.0, 0.50, 0.14), metallic=0.0, roughness=0.2, emission=(1.0, 0.48, 0.12), emission_strength=3.6)
    mat_wire  = make_mat("DanglingWire", (0.14, 0.12, 0.12), metallic=0.4, roughness=0.65)
    mat_redw  = make_mat("RedWire", (0.55, 0.12, 0.08), metallic=0.2, roughness=0.55)
    mat_chip  = make_mat("ArmorPlate", (0.64, 0.63, 0.61), metallic=0.25, roughness=0.58)

    # Dangling wires & orange spark clusters at damaged left knee and arm
    add_wire("Wire_1", [(0.24, 0.30, 0.32), (0.28, 0.36, 0.18), (0.26, 0.40, 0.06), (0.30, 0.44, 0.015)], 0.008, mat_wire)
    add_wire("Wire_2", [(0.20, 0.28, 0.28), (0.24, 0.34, 0.14), (0.20, 0.38, 0.02)], 0.007, mat_redw)
    for i, loc in enumerate([(0.30, 0.32, 0.14), (0.26, 0.34, 0.18), (0.34, -0.34, 0.44)]):
        bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.020)
        me = bpy.data.meshes.new(f"Spark_{i}"); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(f"Spark_{i}", me); bpy.context.collection.objects.link(o)
        o.location = loc; o.data.materials.append(mat_ember)

    # Small fallen armor fragments on the ground around its feet
    for i, (loc, sc) in enumerate([((0.46, 0.18, 0.02), (0.07, 0.05, 0.02)), ((0.38, -0.44, 0.02), (0.08, 0.055, 0.02)), ((-0.32, 0.46, 0.018), (0.065, 0.045, 0.018))]):
        bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
        for v in bm.verts: v.co.x *= sc[0]; v.co.y *= sc[1]; v.co.z *= sc[2]
        me = bpy.data.meshes.new(f"Frag_{i}"); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(f"Frag_{i}", me); bpy.context.collection.objects.link(o)
        o.location = loc; o.data.materials.append(mat_chip)

    ground_and_center(False)
    tris = decimate_to_budget(13500)
    ground_and_center(False)
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format='GLB', export_apply=True, export_animations=False, export_skins=False, export_yup=True)
    print(f"BUILT vanguard_valkyrie_wreck tris={tris}")

if __name__ == "__main__":
    main()
