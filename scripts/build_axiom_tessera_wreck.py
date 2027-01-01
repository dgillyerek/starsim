
import bpy, bmesh, math, random, os
import numpy as np
from mathutils import Vector, Euler, Matrix
from pathlib import Path

SRC_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "axiom_tessera.glb")
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "axiom_tessera_wreck.glb")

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


def smoothstep(edge0, edge1, x):
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)

def add_back_fin(name, base_loc, rot, length, width, thick, mat_dark, mat_gold, mat_cyan):
    for suf, sx, sy, sz, z0, mat in [
        ("", 1.0, 1.0, 1.0, 0.0, mat_dark),
        ("_gold", 0.72, 1.12, 1.03, 0.0, mat_gold),
        ("_cyan", 1.18, 0.38, 0.66, 0.14 * length, mat_cyan),
    ]:
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            t = (v.co.z + 0.5)
            v.co.x *= thick * sx * (1.0 - 0.30 * t)
            v.co.y *= width * sy * (1.0 - 0.52 * t)
            v.co.z = z0 + t * (length * sz)
        me = bpy.data.meshes.new(name + suf); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name + suf, me); bpy.context.collection.objects.link(o)
        o.location = base_loc; o.rotation_euler = rot; o.data.materials.append(mat)

def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)

    for o in list(bpy.data.objects):
        if o.type == 'MESH' and len(o.data.vertices) < 100 and len(o.vertex_groups) == 0:
            bpy.data.objects.remove(o, do_unlink=True)

    # Freeze cleanly in rest pose first (ZERO rig stretch!), then apply smooth spatial posing!
    freeze_and_strip_rigs()
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']

    for img in bpy.data.images:
        n = img.name.lower()
        if "emissive" in n:
            regrade_image(img, scale_rgb=(0.72, 0.90, 1.0), sat=1.05, gamma=1.1, noise_char=0.22, max_res=768, seed=31)
        elif "albedo" in n or "base" in n or "color" in n:
            regrade_image(img, scale_rgb=(0.76, 0.78, 0.82), sat=0.86, gamma=1.10, noise_char=0.26, max_res=768, seed=33)
        elif "orm" in n or "rough" in n:
            regrade_image(img, scale_rgb=(1.0, 1.12, 0.90), sat=1.0, gamma=1.0, noise_char=0.0, max_res=768, seed=35)
        else:
            regrade_image(img, max_res=768)

    # Smooth spatial pose into seated slump:
    # Standing Tessera: Z=0..1.35, hips at Z=0.59, knees at Z=0.34, shoulders at Z=1.05, Y=±0.28
    hip_z = 0.59
    knee_z = 0.34
    for o in meshes:
        for v in o.data.vertices:
            p = v.co.copy()
            # 1) Bend legs forward at hips (z < 0.62) and splay slightly outward
            if p.z < 0.63:
                w_hip = smoothstep(0.63, 0.50, p.z)
                # Left leg (y > 0) vs Right leg (y < 0)
                side = 1.0 if p.y >= 0.0 else -1.0
                piv = Vector((0.0, side * 0.14, hip_z))
                # Rotate forward (-58 deg around Y) and splay out slightly
                ang_y = math.radians(-58.0 if side > 0 else -66.0) * w_hip
                ang_z = math.radians(14.0 * side) * w_hip
                R = Euler((0.0, ang_y, ang_z), 'XYZ').to_matrix()
                p = piv + R @ (p - piv)
                # Slight knee bend below original knee_z
                if v.co.z < 0.36:
                    w_knee = smoothstep(0.36, 0.24, v.co.z)
                    kpiv = Vector((0.22, side * 0.18, 0.42))
                    Rk = Euler((0.0, math.radians(22.0) * w_knee, 0.0), 'XYZ').to_matrix()
                    p = kpiv + Rk @ (p - kpiv)
            # 2) Arms (|y| > 0.22 and z > 0.52 and z < 1.12): splay out and slightly forward/down
            elif abs(p.y) > 0.22 and p.z > 0.52 and p.z < 1.14:
                side = 1.0 if p.y > 0 else -1.0
                w_arm = smoothstep(0.22, 0.32, abs(p.y)) * smoothstep(1.14, 1.00, p.z)
                spiv = Vector((0.0, side * 0.26, 1.02))
                # Right arm (lance, y < 0): extend out-forward; Left arm (y > 0): droop down-out
                if side < 0:
                    Ra = Euler((math.radians(-14.0)*w_arm, math.radians(18.0)*w_arm, math.radians(-18.0)*w_arm), 'XYZ').to_matrix()
                else:
                    Ra = Euler((math.radians(22.0)*w_arm, math.radians(12.0)*w_arm, math.radians(10.0)*w_arm), 'XYZ').to_matrix()
                p = spiv + Ra @ (p - spiv)
            v.co = p
        # Lean whole seated body back -36 deg into slumped posture
        R_slump = Euler((0.0, math.radians(-28.0), 0.0), 'XYZ').to_matrix().to_4x4()
        o.data.transform(R_slump)
        o.data.update()

    mins, maxs = ground_and_center(True)

    mat_dark = make_mat("TesseraFinDark", (0.14, 0.15, 0.18), metallic=0.68, roughness=0.45)
    mat_gold = make_mat("TesseraFinGold", (0.58, 0.46, 0.22), metallic=0.84, roughness=0.36)
    mat_cyan = make_mat("TesseraCyanCore", (0.20, 0.64, 0.86), metallic=0.08, roughness=0.22, emission=(0.18, 0.66, 0.92), emission_strength=0.75)
    mat_char = make_mat("TesseraDebris", (0.11, 0.12, 0.14), metallic=0.5, roughness=0.65)

    # 5 fanned gold-trimmed cyan back fins behind upper back (matching the concept plate!)
    bx = mins.x + (maxs.x - mins.x) * 0.24
    bz = maxs.z * 0.64
    for i, (loc, rot, l, w, t) in enumerate([
        ((bx - 0.02,  0.00, bz + 0.06), (math.radians(0),   math.radians(-26), 0), 0.42, 0.095, 0.030),
        ((bx - 0.01,  0.11, bz + 0.03), (math.radians(30),  math.radians(-30), 0), 0.40, 0.090, 0.028),
        ((bx - 0.01, -0.11, bz + 0.03), (math.radians(-30), math.radians(-30), 0), 0.40, 0.090, 0.028),
        ((bx + 0.01,  0.19, bz - 0.04), (math.radians(58),  math.radians(-34), 0), 0.35, 0.082, 0.026),
        ((bx + 0.01, -0.19, bz - 0.04), (math.radians(-58), math.radians(-34), 0), 0.35, 0.082, 0.026),
    ]):
        add_back_fin(f"BackFin_{i}", loc, rot, l, w, t, mat_dark, mat_gold, mat_cyan)

    # Fallen glowing cyan crystal cube on the ground in front-left of Tessera
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=0.13)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.012, segments=2, affect='EDGES')
    me = bpy.data.meshes.new("FallenCrystalCube"); bm.to_mesh(me); bm.free()
    cube = bpy.data.objects.new("FallenCrystalCube", me); bpy.context.collection.objects.link(cube)
    cube.location = (maxs.x * 0.46, 0.20, 0.068)
    cube.rotation_euler = (math.radians(16), math.radians(14), math.radians(32))
    cube.data.materials.append(mat_cyan)

    for i, (dx, dy) in enumerate([(0.10, 0.05), (-0.08, 0.07), (0.04, -0.09)]):
        bm_s = bmesh.new(); bmesh.ops.create_icosphere(bm_s, subdivisions=1, radius=0.022)
        for v in bm_s.verts: v.co.z *= 0.45
        me_s = bpy.data.meshes.new(f"Debris_{i}"); bm_s.to_mesh(me_s); bm_s.free()
        o_s = bpy.data.objects.new(f"Debris_{i}", me_s); bpy.context.collection.objects.link(o_s)
        o_s.location = (cube.location.x + dx, cube.location.y + dy, 0.011)
        o_s.data.materials.append(mat_char)

    ground_and_center(False)
    tris = decimate_to_budget(13500)
    ground_and_center(False)
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format='GLB', export_apply=True, export_animations=False, export_skins=False, export_yup=True)
    print(f"BUILT axiom_tessera_wreck tris={tris}")

if __name__ == "__main__":
    main()
