import bpy, bmesh, math, os
import numpy as np
from mathutils import Vector, Euler, Matrix
from pathlib import Path

SRC_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "axiom_tessera.glb")
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "axiom_tessera_wreck.glb")

def smoothstep(edge0, edge1, x):
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0 + 1e-8)))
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
        char = np.clip(1.0 - noise_char * (0.5 + 0.5 * n), 0.18, 1.0)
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

def ground_and_center(center_xy=True):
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
    return mins + Vector((dx, dy, dz)), maxs + Vector((dx, dy, dz))

def decimate_to_budget(max_tris=13500):
    objs = [o for o in bpy.data.objects if o.type == 'MESH']
    counts = []
    for o in objs:
        o.data.calc_loop_triangles()
        counts.append((len(o.data.loop_triangles), o))
    total = sum(t for t, _ in counts)
    if total <= max_tris:
        return total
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

def add_back_fin(name, base_loc, rot, length, width, thick, mat_dark, mat_gold, mat_cyan):
    for suf, sx, sy, sz, z0, mat in [
        ("", 1.0, 1.0, 1.0, 0.0, mat_dark),
        ("_gold", 0.72, 1.14, 1.03, 0.0, mat_gold),
        ("_cyan", 1.18, 0.40, 0.68, 0.14 * length, mat_cyan),
    ]:
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            t = (v.co.z + 0.5)
            v.co.x *= thick * sx * (1.0 - 0.30 * t)
            v.co.y *= width * sy * (1.0 - 0.50 * t)
            v.co.z = z0 + t * (length * sz)
        me = bpy.data.meshes.new(name + suf); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name + suf, me); bpy.context.collection.objects.link(o)
        o.location = base_loc; o.rotation_euler = rot; o.data.materials.append(mat)

def add_energy_lance(name, loc, rot, length, radius, mat_dark, mat_cyan):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=6, radius1=radius, radius2=0.004, depth=length)
    for v in bm.verts:
        v.co.z += length * 0.5
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    o.location = loc; o.rotation_euler = rot; o.data.materials.append(mat_cyan)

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
            regrade_image(img, scale_rgb=(0.76, 0.94, 1.0), sat=1.08, gamma=1.05, noise_char=0.18, max_res=768, seed=31)
        elif "albedo" in n or "base" in n or "color" in n:
            regrade_image(img, scale_rgb=(0.74, 0.76, 0.80), sat=0.86, gamma=1.10, noise_char=0.24, max_res=768, seed=33)
        elif "orm" in n or "rough" in n:
            regrade_image(img, scale_rgb=(1.0, 1.08, 0.90), sat=1.0, gamma=1.0, noise_char=0.0, max_res=768, seed=35)
        else:
            regrade_image(img, max_res=768)

    # True reclining seated slump matching concept plate FROM THE FRONT (+X forward):
    hip_z = 0.59
    for o in meshes:
        for v in o.data.vertices:
            p = v.co.copy()
            # 1) Legs bent almost flat forward (+X) and splayed slightly apart
            if p.z < 0.63:
                w_hip = smoothstep(0.63, 0.48, p.z)
                side = 1.0 if p.y >= 0.0 else -1.0
                piv = Vector((0.0, side * 0.14, hip_z))
                ang_y = math.radians(-78.0 if side > 0 else -84.0) * w_hip
                ang_z = math.radians(24.0 * side) * w_hip
                R = Euler((0.0, ang_y, ang_z), 'XYZ').to_matrix()
                p = piv + R @ (p - piv)
                if v.co.z < 0.36:
                    w_knee = smoothstep(0.36, 0.22, v.co.z)
                    kpiv = Vector((0.28, side * 0.19, 0.52))
                    Rk = Euler((0.0, math.radians(16.0) * w_knee, 0.0), 'XYZ').to_matrix()
                    p = kpiv + Rk @ (p - kpiv)
            # 2) Arms: right arm (y < 0, lance) splayed wide out-forward; left arm (y > 0) drooping down-right beside crystal!
            elif abs(p.y) > 0.20 and p.z > 0.48 and p.z < 1.15:
                side = 1.0 if p.y > 0 else -1.0
                w_arm = smoothstep(0.20, 0.30, abs(p.y)) * smoothstep(1.15, 0.98, p.z)
                spiv = Vector((0.0, side * 0.25, 1.02))
                if side < 0:
                    # Right arm (lance): splay outward (-Y) and forward (+X)
                    Ra = Euler((math.radians(-58.0)*w_arm, math.radians(-28.0)*w_arm, math.radians(-32.0)*w_arm), 'XYZ').to_matrix()
                else:
                    # Left arm: droop down-out toward fallen crystal cube
                    Ra = Euler((math.radians(34.0)*w_arm, math.radians(-18.0)*w_arm, math.radians(16.0)*w_arm), 'XYZ').to_matrix()
                p = spiv + Ra @ (p - spiv)
            v.co = p
        # Recline whole seated body back -46 deg into slumped posture on the ground!
        R_slump = Euler((0.0, math.radians(-46.0), 0.0), 'XYZ').to_matrix().to_4x4()
        o.data.transform(R_slump)
        o.data.update()

    mins, maxs = ground_and_center(True)

    mat_dark = make_mat("TesseraFinDark", (0.14, 0.15, 0.18), metallic=0.68, roughness=0.44)
    mat_gold = make_mat("TesseraFinGold", (0.64, 0.50, 0.24), metallic=0.84, roughness=0.34)
    mat_cyan = make_mat("TesseraCyanCore", (0.24, 0.72, 0.94), metallic=0.06, roughness=0.20, emission=(0.22, 0.74, 0.98), emission_strength=0.50)
    mat_char = make_mat("TesseraDebris", (0.11, 0.12, 0.14), metallic=0.5, roughness=0.65)

    # 6 wide fanned gold-trimmed cyan back fins behind upper back (matching concept crown!)
    bx = mins.x + (maxs.x - mins.x) * 0.28
    bz = maxs.z * 0.58
    for i, (loc, rot, l, w, t) in enumerate([
        ((bx - 0.04,  0.00, bz + 0.08), (math.radians(0),   math.radians(-42), 0), 0.44, 0.100, 0.032),
        ((bx - 0.02,  0.14, bz + 0.05), (math.radians(28),  math.radians(-46), 0), 0.44, 0.095, 0.030),
        ((bx - 0.02, -0.14, bz + 0.05), (math.radians(-28), math.radians(-46), 0), 0.44, 0.095, 0.030),
        ((bx + 0.02,  0.24, bz - 0.02), (math.radians(56),  math.radians(-50), 0), 0.40, 0.088, 0.028),
        ((bx + 0.02, -0.24, bz - 0.02), (math.radians(-56), math.radians(-50), 0), 0.40, 0.088, 0.028),
        ((bx + 0.06,  0.28, bz - 0.10), (math.radians(80),  math.radians(-55), 0), 0.34, 0.078, 0.026),
        ((bx + 0.06, -0.28, bz - 0.10), (math.radians(-80), math.radians(-55), 0), 0.34, 0.078, 0.026),
    ]):
        add_back_fin(f"BackFin_{i}", loc, rot, l, w, t, mat_dark, mat_gold, mat_cyan)

    # Prominent glowing cyan energy lance blade extending from right forearm (-Y, +X)
    add_energy_lance("RightEnergyLance", (maxs.x * 0.18, maxs.y * 0.68, 0.22),
                     (math.radians(-68), math.radians(78), math.radians(18)), 0.44, 0.052, mat_dark, mat_cyan)

    # Fallen glowing cyan crystal cube on the ground in front-left of Tessera (+X, +Y)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=0.145)
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.014, segments=2, affect='EDGES')
    me = bpy.data.meshes.new("FallenCrystalCube"); bm.to_mesh(me); bm.free()
    cube = bpy.data.objects.new("FallenCrystalCube", me); bpy.context.collection.objects.link(cube)
    cube.location = (maxs.x * 0.40, -0.22, 0.076)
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
    print(f"BUILT axiom_tessera_wreck v5b tris={tris}")

if __name__ == "__main__":
    main()
