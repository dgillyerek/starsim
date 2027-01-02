import bpy, bmesh, math, os
import numpy as np
from mathutils import Vector, Euler, Matrix
from pathlib import Path

SRC_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "vanguard_valkyrie.glb")
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "vanguard_valkyrie_wreck.glb")

def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0 + 1e-8)))
    return t * t * (3.0 - 2.0 * t)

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
        char = np.clip(1.0 - noise_char * (0.5 + 0.5 * n), 0.30, 1.0)
        rgb *= char[:, :, None]
    arr[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    img.pixels.foreach_set(arr.ravel())
    img.pack()

def make_mat(name, base_color, metallic=0.2, roughness=0.5, emission=None, emission_strength=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission is not None and emission_strength > 0:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat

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
            obj.data.update()
    for obj in list(bpy.data.objects):
        if obj.type != 'MESH':
            bpy.data.objects.remove(obj, do_unlink=True)
    for arm in list(bpy.data.armatures): bpy.data.armatures.remove(arm)
    for act in list(bpy.data.actions): bpy.data.actions.remove(act)

def bake_and_ground(center_xy=True):
    bpy.context.view_layer.update()
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    for o in meshes:
        mw = o.matrix_world.copy()
        o.parent = None
        o.data.transform(mw)
        o.matrix_world = Matrix.Identity(4)
        o.data.update()
    all_v = [v.co for o in meshes for v in o.data.vertices]
    mins = Vector((min(p.x for p in all_v), min(p.y for p in all_v), min(p.z for p in all_v)))
    maxs = Vector((max(p.x for p in all_v), max(p.y for p in all_v), max(p.z for p in all_v)))
    dx = -(mins.x + maxs.x) * 0.5 if center_xy else 0.0
    dy = -(mins.y + maxs.y) * 0.5 if center_xy else 0.0
    dz = -mins.z
    T = Matrix.Translation((dx, dy, dz))
    for o in meshes:
        o.data.transform(T)
        o.data.update()
    return mins, maxs

def decimate_to_budget(max_tris=13500):
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    total = sum(sum(max(0, len(p.vertices) - 2) for p in o.data.polygons) for o in meshes)
    if total <= max_tris:
        return total
    light_tris = 0
    heavy = []
    for o in meshes:
        t = sum(max(0, len(p.vertices) - 2) for p in o.data.polygons)
        if t < 600: light_tris += t
        else: heavy.append(o)
    heavy_tris = max(1, total - light_tris)
    ratio = max(0.05, min(0.99, (max_tris - light_tris) / float(heavy_tris) * 0.96))
    for o in heavy:
        bpy.ops.object.select_all(action='DESELECT')
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        mod = o.modifiers.new(name="Decim", type='DECIMATE')
        mod.ratio = ratio
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return sum(sum(max(0, len(p.vertices) - 2) for p in o.data.polygons) for o in meshes)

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
            regrade_image(img, scale_rgb=(0.95, 0.58, 0.16), sat=1.08, gamma=1.02, noise_char=0.10, max_res=768, seed=61)
        elif "albedo" in n or "base" in n or "color" in n:
            # Bright weathered white-grey mech armor matching concept plate!
            regrade_image(img, scale_rgb=(0.74, 0.73, 0.71), sat=0.84, gamma=1.08, noise_char=0.22, max_res=768, seed=63)
        elif "orm" in n or "rough" in n:
            regrade_image(img, scale_rgb=(1.0, 1.05, 0.92), sat=1.0, gamma=1.0, noise_char=0.0, max_res=768, seed=65)
        else:
            regrade_image(img, max_res=768)

    # Structural kneeling/squatting pose using exact rig joint pivots:
    # Pelvis=(-0.02,0,0.78), Thigh=(-0.02,±0.26,0.78), Shin=(0.07,±0.27,0.50), UpperArm=(-0.06,±0.40,1.20)
    for o in meshes:
        for v in o.data.vertices:
            p = v.co.copy()
            # 1) Compact dorsal fin tips slightly (Z > 1.30) and shorten long autocannon barrels (X > 0.26, Z > 0.96)
            if p.z > 1.30:
                p.z = 1.30 + (p.z - 1.30) * 0.68
            if p.x > 0.26 and p.z > 0.96:
                p.x = 0.26 + (p.x - 0.26) * 0.48
            # 2) Deep kneeling/squatting legs (Z < 0.80): push knees wide forward-outward, compress height deeply!
            if p.z < 0.80:
                side = 1.0 if p.y >= 0.0 else -1.0
                if p.z > 0.12:
                    t = (p.z - 0.12) / (0.80 - 0.12)
                    knee_bump = math.sin(t * math.pi)
                    p.x += 0.24 * knee_bump
                    p.y += side * 0.10 * knee_bump
                    p.z = 0.12 + (p.z - 0.12) * 0.46
                else:
                    # Keep feet planted wide and slightly forward
                    p.x += 0.06
                    p.y += side * 0.05
            else:
                # 3) Drop torso deeply into squat (-0.37 Z) and tilt forward +13 deg
                p.z -= 0.37
                # Hang arms limply down beside splayed knees
                if abs(p.y) > 0.34 and p.z < 0.88:
                    wa = smoothstep(0.34, 0.44, abs(p.y)) * smoothstep(0.88, 0.68, p.z)
                    side = 1.0 if p.y > 0 else -1.0
                    apiv = Vector((-0.06, side * 0.40, 0.82))
                    Ra = Euler((math.radians(-10.0 * side) * wa, math.radians(14.0) * wa, 0.0), 'XYZ').to_matrix()
                    p = apiv + Ra @ (p - apiv)
                    p.z -= 0.14 * wa
                piv = Vector((-0.02, 0.0, 0.46))
                R_slump = Euler((0.0, math.radians(13.0), 0.0), 'XYZ').to_matrix()
                p = piv + R_slump @ (p - piv)
            v.co = p
        o.data.update()

    bake_and_ground(True)

    mat_plate = make_mat("ValkDebrisPlate", (0.32, 0.32, 0.31), metallic=0.28, roughness=0.62)
    mat_ember = make_mat("ValkEmber", (1.0, 0.48, 0.10), metallic=0.0, roughness=0.22, emission=(1.0, 0.48, 0.10), emission_strength=2.0)

    # Small fallen armor plate at front-right matching concept
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= 0.11; v.co.y *= 0.08; v.co.z *= 0.024
    me = bpy.data.meshes.new("Debris_0"); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("Debris_0", me); bpy.context.collection.objects.link(o)
    o.location = (0.36, 0.24, 0.012); o.rotation_euler = (0, 0, 0.4); o.data.materials.append(mat_plate)

    pass

    bake_and_ground(False)
    tris = decimate_to_budget(13500)
    bake_and_ground(False)
    # Ensure Spark/Debris sit strictly >= 0 and lowest vertex is exactly 0.0
    for o in [x for x in bpy.data.objects if x.type == "MESH"]:
        o.data.transform(o.matrix_world)
        o.matrix_world = Matrix.Identity(4)
        o.data.update()
    _ms = [o for o in bpy.data.objects if o.type == "MESH"]
    _mz = min(o.data.vertices[vi].co.z for o in _ms for p in o.data.polygons for vi in p.vertices)
    print("VALK_PRE_MZ:", _mz, [(o.name, round(min(v.co.z for v in o.data.vertices), 5)) for o in _ms])
    for o in _ms:
        for v in o.data.vertices: v.co.z -= _mz
        o.data.update()
    bpy.context.view_layer.update()
    _ms = [o for o in bpy.data.objects if o.type == "MESH"]
    for o in _ms:
        mw = o.matrix_world.copy(); o.parent = None; o.data.transform(mw); o.matrix_world = Matrix.Identity(4); o.data.update()
    _mz = min(v.co.z for o in _ms for v in o.data.vertices)
    for o in _ms:
        for v in o.data.vertices: v.co.z -= _mz
        o.data.update()
    for o in [x for x in bpy.data.objects if x.type == "MESH"]:
        bm = bmesh.new(); bm.from_mesh(o.data)
        loose = [v for v in bm.verts if not v.link_faces]
        if loose: bmesh.ops.delete(bm, geom=loose, context='VERTS')
        bm.to_mesh(o.data); bm.free(); o.data.update()
    _ms2 = [o for o in bpy.data.objects if o.type == "MESH"]
    _mz2 = min(v.co.z for o in _ms2 for v in o.data.vertices)
    for o in _ms2:
        for v in o.data.vertices: v.co.z -= _mz2
        o.data.update()
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format='GLB', export_apply=True, export_animations=False, export_skins=False, export_yup=True)
    print(f"BUILT vanguard_valkyrie_wreck v5c tris={tris}")

if __name__ == "__main__":
    main()
