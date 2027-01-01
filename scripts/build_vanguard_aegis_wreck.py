
import bpy, bmesh, math, random, os
import numpy as np
from mathutils import Vector, Euler, Matrix
from pathlib import Path

SRC_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "vanguard_aegis.glb")
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "vanguard_aegis_wreck.glb")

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

def add_cracked_shield(loc, rot, mat_frame, mat_plate, mat_cyan):
    R = Euler(rot, 'XYZ').to_matrix().to_4x4()
    T = Matrix.Translation(loc)
    # Beveled octagonal tower shield frame
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= 0.62; v.co.y *= 0.34; v.co.z *= 0.048
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.035, segments=2, affect='EDGES')
    me = bpy.data.meshes.new("ShieldFrame"); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("ShieldFrame", me); bpy.context.collection.objects.link(o)
    o.data.transform(T @ R); o.data.materials.append(mat_frame)

    # Glowing cracked cyan energy pane recessed in shield
    bm2 = bmesh.new(); bmesh.ops.create_cube(bm2, size=1.0)
    for v in bm2.verts:
        v.co.x *= 0.54; v.co.y *= 0.27; v.co.z *= 0.054
    me2 = bpy.data.meshes.new("ShieldCyanGlow"); bm2.to_mesh(me2); bm2.free()
    o2 = bpy.data.objects.new("ShieldCyanGlow", me2); bpy.context.collection.objects.link(o2)
    o2.data.transform(T @ R); o2.data.materials.append(mat_cyan)

    # Center armored boss plate across the middle of the shield (just like the concept plate!)
    bm3 = bmesh.new(); bmesh.ops.create_cube(bm3, size=1.0)
    for v in bm3.verts:
        v.co.x *= 0.20; v.co.y *= 0.22; v.co.z *= 0.068
    bmesh.ops.bevel(bm3, geom=list(bm3.edges), offset=0.02, segments=2, affect='EDGES')
    me3 = bpy.data.meshes.new("ShieldBoss"); bm3.to_mesh(me3); bm3.free()
    o3 = bpy.data.objects.new("ShieldBoss", me3); bpy.context.collection.objects.link(o3)
    o3.data.transform(T @ R); o3.data.materials.append(mat_plate)

def add_rolled_helmet(loc, rot, mat_white, mat_visor):
    R = Euler(rot, 'XYZ').to_matrix().to_4x4()
    T = Matrix.Translation(loc)
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.095)
    for v in bm.verts:
        v.co.x *= 1.12; v.co.y *= 0.94; v.co.z *= 0.98
    me = bpy.data.meshes.new("RolledHelmet"); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("RolledHelmet", me); bpy.context.collection.objects.link(o)
    o.data.transform(T @ R); o.data.materials.append(mat_white)

    bm2 = bmesh.new(); bmesh.ops.create_cube(bm2, size=1.0)
    for v in bm2.verts:
        v.co.x = v.co.x * 0.06 + 0.075
        v.co.y = v.co.y * 0.11
        v.co.z = v.co.z * 0.045 - 0.01
    me2 = bpy.data.meshes.new("HelmetVisor"); bm2.to_mesh(me2); bm2.free()
    o2 = bpy.data.objects.new("HelmetVisor", me2); bpy.context.collection.objects.link(o2)
    o2.data.transform(T @ R); o2.data.materials.append(mat_visor)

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
            regrade_image(img, scale_rgb=(0.55, 0.85, 1.0), sat=1.0, gamma=1.1, noise_char=0.30, max_res=768, seed=51)
        elif "albedo" in n or "base" in n or "color" in n:
            regrade_image(img, scale_rgb=(0.92, 0.91, 0.90), sat=0.86, gamma=1.05, noise_char=0.26, max_res=768, seed=53)
        elif "orm" in n or "rough" in n:
            regrade_image(img, scale_rgb=(1.0, 1.15, 0.88), sat=1.0, gamma=1.0, noise_char=0.0, max_res=768, seed=55)
        else:
            regrade_image(img, max_res=768)

    # Relax limbs slightly, lay supine flat on back (-85 deg around Y)
    for o in meshes:
        for v in o.data.vertices:
            p = v.co.copy()
            if p.z < 0.56:
                w = smoothstep(0.56, 0.42, p.z)
                side = 1.0 if p.y >= 0 else -1.0
                piv = Vector((0.0, side * 0.14, 0.54))
                R = Euler((math.radians(8.0*side)*w, math.radians(-8.0)*w, math.radians(8.0*side)*w), 'XYZ').to_matrix()
                p = piv + R @ (p - piv)
            v.co = p
        R_lay = Euler((math.radians(-6.0), math.radians(-85.0), 0.0), 'XYZ').to_matrix().to_4x4()
        o.data.transform(R_lay)
        o.data.update()

    mins, maxs = ground_and_center(True)

    mat_frame = make_mat("ShieldDarkFrame", (0.20, 0.22, 0.25), metallic=0.68, roughness=0.45)
    mat_plate = make_mat("ShieldCeramic", (0.64, 0.65, 0.64), metallic=0.25, roughness=0.52)
    mat_cyan  = make_mat("ShieldCrackedCyan", (0.32, 0.84, 1.0), metallic=0.05, roughness=0.18, emission=(0.24, 0.82, 1.0), emission_strength=2.2)
    mat_visor = make_mat("HelmetDarkVisor", (0.12, 0.14, 0.18), metallic=0.6, roughness=0.25)

    # Cracked glowing cyan tower shield lying face-up beside Aegis's left side/legs
    # Keep Aegis's own real sculpted cyan tower shield!
    # Detached helmet rolled off near left shoulder
    add_rolled_helmet((-0.46, -0.26, 0.086), (math.radians(12), math.radians(18), math.radians(-35)), mat_plate, mat_visor)

    # Small scattered armor chips
    for i, loc in enumerate([(0.42, 0.24, 0.015), (-0.18, 0.36, 0.015), (0.32, -0.18, 0.014)]):
        bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.028)
        for v in bm.verts: v.co.z *= 0.4
        me = bpy.data.meshes.new(f"Chip_{i}"); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(f"Chip_{i}", me); bpy.context.collection.objects.link(o)
        o.location = loc; o.data.materials.append(mat_plate)

    ground_and_center(False)
    tris = decimate_to_budget(13500)
    ground_and_center(False)
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format='GLB', export_apply=True, export_animations=False, export_skins=False, export_yup=True)
    print(f"BUILT vanguard_aegis_wreck tris={tris}")

if __name__ == "__main__":
    main()
