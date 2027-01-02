import bpy, bmesh, math, os
import numpy as np
from mathutils import Vector, Euler, Matrix
from pathlib import Path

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
        char = np.clip(1.0 - noise_char * (0.5 + 0.5 * n), 0.25, 1.0)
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

def add_rifle(loc, rot, mat_gun, mat_dark, mat_rail):
    objs = []
    # Detailed futuristic carbine matching concept plate (X = barrel->stock, Z = up)
    parts = [
        ("RifleUpper",    (0.00, 0.0,  0.014), (0.24, 0.036, 0.036), mat_gun),
        ("RifleLower",    (-0.02, 0.0, -0.012),(0.18, 0.032, 0.024), mat_dark),
        ("RifleHandguard",(0.15, 0.0,  0.008), (0.14, 0.034, 0.038), mat_gun),
        ("RifleBarrel",   (0.26, 0.0,  0.010), (0.11, 0.016, 0.016), mat_dark),
        ("RifleMuzzle",   (0.32, 0.0,  0.010), (0.032,0.022, 0.022), mat_rail),
        ("RifleStockTop", (-0.17, 0.0, 0.010), (0.14, 0.028, 0.032), mat_gun),
        ("RifleStockPad", (-0.23, 0.0,-0.008), (0.028,0.030, 0.072), mat_dark),
        ("RifleStockStrut",(-0.17,0.0,-0.028), (0.11, 0.020, 0.016), mat_dark),
        ("RifleMag",      (0.05, 0.0, -0.068), (0.044, 0.024, 0.098), mat_dark),
        ("RifleGrip",     (-0.07, 0.0,-0.058), (0.032, 0.024, 0.068), mat_dark),
        ("RifleRail",     (0.02, 0.0,  0.038), (0.22, 0.022, 0.014), mat_rail),
        ("RifleOptic",    (-0.01, 0.0, 0.056), (0.095, 0.026, 0.026), mat_dark),
    ]
    for pname, ploc, pdim, pmat in parts:
        b2 = bmesh.new()
        bmesh.ops.create_cube(b2, size=1.0)
        bmesh.ops.bevel(b2, geom=list(b2.edges), offset=0.06, segments=1, affect='EDGES')
        for v in b2.verts:
            v.co.x = (v.co.x * pdim[0] + ploc[0]) * 0.86
            v.co.y = (v.co.y * pdim[1] + ploc[1]) * 0.90
            v.co.z = (v.co.z * pdim[2] + ploc[2]) * 0.90
        me = bpy.data.meshes.new(pname); b2.to_mesh(me); b2.free()
        o = bpy.data.objects.new(pname, me); bpy.context.collection.objects.link(o)
        o.data.materials.append(pmat)
        objs.append(o)
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    rifle = bpy.context.view_layer.objects.active
    rifle.name = "DroppedRifle"
    rifle.location = loc
    rifle.rotation_euler = rot
    return rifle

SRC_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "vanguard_ranger.glb")
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "vanguard_ranger_wreck.glb")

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
            regrade_image(img, scale_rgb=(0.95, 0.76, 0.36), sat=1.08, gamma=1.02, noise_char=0.08, max_res=768, seed=41)
        elif "albedo" in n or "base" in n or "color" in n:
            # Brighter crisp weathered white-grey armor matching concept plate
            regrade_image(img, scale_rgb=(0.66, 0.67, 0.70), sat=0.84, gamma=1.14, noise_char=0.24, max_res=768, seed=43)
        elif "orm" in n or "rough" in n:
            regrade_image(img, scale_rgb=(1.0, 1.08, 0.90), sat=1.0, gamma=1.0, noise_char=0.0, max_res=768, seed=45)
        else:
            regrade_image(img, max_res=768)

    # Remove held rifle from hands cleanly
    for o in meshes:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        to_del = [v for v in bm.verts if v.co.x > 0.13 and 0.48 < v.co.z < 0.88]
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context='VERTS')
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()

    for o in meshes:
        for v in o.data.vertices:
            p = v.co.copy()
            # Legs: bend left leg (y > 0) knee more so boot pulls back cleanly to concept position
            if p.z < 0.48:
                p.z = 0.48 - (0.48 - p.z) * 0.78
                w = smoothstep(0.48, 0.30, p.z)
                side = 1.0 if p.y > 0 else -1.0
                piv = Vector((0.0, side * 0.09, 0.46))
                Rl = Euler((math.radians(2.0 * side) * w, math.radians(-16.0 if side > 0 else -8.0) * w, math.radians(-6.0) * w), 'XYZ').to_matrix()
                p = piv + Rl @ (p - piv)
                if p.z < 0.28:
                    ws = smoothstep(0.28, 0.10, p.z)
                    kpiv = Vector((0.02, side * 0.11, 0.26))
                    Rk = Euler((0.0, math.radians(34.0 if side > 0 else 18.0) * ws, 0.0), 'XYZ').to_matrix()
                    p.z += 0.045 * ws
                    p = kpiv + Rk @ (p - kpiv)
            # Arms: pull left arm (y > 0) forward-down onto ground instead of splayed up behind head!
            if p.z > 0.48 and p.z < 0.90 and abs(p.y) > 0.12:
                side = 1.0 if p.y > 0 else -1.0
                wa = smoothstep(0.12, 0.19, abs(p.y))
                spiv = Vector((0.0, side * 0.16, 0.82))
                if side > 0:
                    # Left arm rests down-out toward rifle/ground
                    Ra = Euler((math.radians(14.0) * wa, math.radians(14.0) * wa, math.radians(-10.0) * wa), 'XYZ').to_matrix()
                else:
                    # Right arm draped gently down along right hip/thigh
                    Ra = Euler((math.radians(-6.0) * wa, math.radians(6.0) * wa, 0.0), 'XYZ').to_matrix()
                p = spiv + Ra @ (p - spiv)
                if p.x > 0.05:
                    p.x = 0.05 + (p.x - 0.05) * 0.35
            # Head: turn slightly toward viewer (+Z yaw, slight chin tuck)
            if p.z > 0.87:
                wh = smoothstep(0.87, 0.93, p.z)
                hpiv = Vector((0.0, 0.0, 0.88))
                Rh = Euler((0.0, math.radians(10.0) * wh, math.radians(18.0) * wh), 'XYZ').to_matrix()
                p = hpiv + Rh @ (p - hpiv)
            v.co = p
        R_lay = Euler((math.radians(4.0), math.radians(-84.0), math.radians(-6.0)), 'XYZ').to_matrix().to_4x4()
        o.data.transform(R_lay)
        o.data.update()

    bake_and_ground(True)

    mat_gun  = make_mat("DroppedRifleGunmetal", (0.032, 0.036, 0.044), metallic=0.65, roughness=0.45)
    mat_dark = make_mat("DroppedRifleDark", (0.022, 0.025, 0.032), metallic=0.55, roughness=0.52)
    mat_rail = make_mat("DroppedRifleRail", (0.11, 0.12, 0.13), metallic=0.60, roughness=0.48)
    mat_ember = make_mat("VanguardEmber", (1.0, 0.45, 0.10), metallic=0.0, roughness=0.25, emission=(1.0, 0.45, 0.10), emission_strength=2.2)

    # Shift rifle back toward head (-X) and slightly outward (+Y) to match concept rifle silhouette!
    add_rifle((-0.10, 0.27, 0.024), (math.radians(88), math.radians(0), math.radians(-9)), mat_gun, mat_dark, mat_rail)

    for i, loc in enumerate([(-0.18, 0.22, 0.008), (-0.28, -0.20, 0.008)]):
        bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.008)
        me = bpy.data.meshes.new(f"Ember_{i}"); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(f"Ember_{i}", me); bpy.context.collection.objects.link(o)
        o.location = loc; o.data.materials.append(mat_ember)

    bake_and_ground(False)
    tris = decimate_to_budget(13500)
    bake_and_ground(False)
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format='GLB', export_apply=True, export_animations=False, export_skins=False, export_yup=True)
    print(f"BUILT vanguard_ranger_wreck v4d tris={tris}")

if __name__ == "__main__":
    main()
