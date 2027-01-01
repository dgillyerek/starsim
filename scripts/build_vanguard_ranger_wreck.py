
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

def make_ichor_mat(name, core_rgb=(0.06, 0.025, 0.09), vein_rgb=(0.03, 0.16, 0.18), peak_alpha=0.52, seed=11):
    res = 256
    img = bpy.data.images.new(name + "_tex", width=res, height=res, alpha=True)
    yy, xx = np.mgrid[0:res, 0:res].astype(np.float32)
    u = (xx / (res - 1.0)) * 2.0 - 1.0
    v = (yy / (res - 1.0)) * 2.0 - 1.0
    ang = np.arctan2(v, u)
    r = np.sqrt(u * u + v * v)
    wob = (0.14 * np.sin(ang * 3.0 + seed)
         + 0.10 * np.cos(ang * 5.0 - seed * 0.6)
         + 0.06 * np.sin(ang * 7.0 + seed * 1.4))
    rw = r / np.maximum(0.45, 0.85 + wob)
    t = np.clip((0.96 - rw) / 0.58, 0.0, 1.0)
    alpha = (t * t * (3.0 - 2.0 * t)) * peak_alpha
    # Subtle organic vein modulation
    vn = 0.5 + 0.5 * np.sin(u * 9.0 + np.cos(v * 7.0 + seed)) * np.cos(v * 8.0 - u * 5.0)
    arr = np.zeros((res, res, 4), dtype=np.float32)
    for c in range(3):
        arr[:, :, c] = core_rgb[c] * (1.0 - 0.45 * vn) + vein_rgb[c] * (0.45 * vn)
    arr[:, :, 3] = np.clip(alpha, 0.0, 1.0)
    img.pixels.foreach_set(arr.ravel())
    img.pack()

    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.blend_method = 'BLEND'
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Metallic"].default_value = 0.04
    bsdf.inputs["Roughness"].default_value = 0.28
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    return mat

def add_ichor_puddle(name, cx, cy, rx, ry, mat, z=0.005, yaw=0.0):
    bm = bmesh.new()
    segs = 20
    uv_layer = bm.loops.layers.uv.new("UVMap")
    center = bm.verts.new((0.0, 0.0, 0.0))
    ring = []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ring.append(bm.verts.new((math.cos(a) * rx, math.sin(a) * ry, 0.0)))
    for i in range(segs):
        f = bm.faces.new((center, ring[i], ring[(i + 1) % segs]))
        for loop in f.loops:
            co = loop.vert.co
            loop[uv_layer].uv = (0.5 + co.x / (2.0 * rx), 0.5 + co.y / (2.0 * ry))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    o.location = (cx, cy, z)
    o.rotation_euler = (0.0, 0.0, yaw)
    o.data.materials.append(mat)
    return o

def freeze_and_strip_rigs():
    bpy.context.view_layer.update()
    for o in list(bpy.data.objects):
        if o.type == 'MESH':
            for mod in list(o.modifiers):
                if mod.type == 'ARMATURE':
                    o.modifiers.remove(mod)
            mw = o.matrix_world.copy()
            o.parent = None
            o.data.transform(mw)
            o.matrix_world = Matrix.Identity(4)
            o.vertex_groups.clear()
    for o in list(bpy.data.objects):
        if o.type in ('ARMATURE', 'EMPTY', 'LIGHT', 'CAMERA'):
            bpy.data.objects.remove(o, do_unlink=True)
    for act in list(bpy.data.actions):
        bpy.data.actions.remove(act)

def bake_and_ground(center_xy=False):
    bpy.context.view_layer.update()
    meshes = [o for o in bpy.data.objects if o.type == 'MESH' and len(o.data.vertices) > 0]
    for o in meshes:
        mw = o.matrix_world.copy()
        if mw != Matrix.Identity(4):
            o.parent = None
            o.data.transform(mw)
            o.matrix_world = Matrix.Identity(4)
    all_pts = [v.co for o in meshes for v in o.data.vertices]
    min_x = min(p.x for p in all_pts); max_x = max(p.x for p in all_pts)
    min_y = min(p.y for p in all_pts); max_y = max(p.y for p in all_pts)
    min_z = min(p.z for p in all_pts); max_z = max(p.z for p in all_pts)
    dx = -(min_x + max_x) * 0.5 if center_xy else 0.0
    dy = -(min_y + max_y) * 0.5 if center_xy else 0.0
    dz = -min_z
    for o in meshes:
        for v in o.data.vertices:
            v.co.x += dx
            v.co.y += dy
            v.co.z += dz
            if v.co.z < 0.0:
                v.co.z = 0.0
        o.data.update()
    return Vector((min_x + dx, min_y + dy, 0.0)), Vector((max_x + dx, max_y + dy, max_z + dz))

def decimate_to_budget(max_tris=13500):
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    total = sum(sum(max(0, len(p.vertices) - 2) for p in o.data.polygons) for o in meshes)
    if total <= max_tris:
        return total
    # Only decimate heavy meshes (>500 tris) so low-poly puddles/debris stay intact
    heavy = [o for o in meshes if sum(max(0, len(p.vertices) - 2) for p in o.data.polygons) > 500]
    light_tris = total - sum(sum(max(0, len(p.vertices) - 2) for p in o.data.polygons) for o in heavy)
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

SRC_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "vanguard_ranger.glb")
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "vanguard_ranger_wreck.glb")

def add_rifle(loc, rot, mat_gun, mat_dark):
    objs = []
    parts = [
        ("RifleBody",   (0.0, 0.0, 0.0),      (0.30, 0.040, 0.062), mat_gun),
        ("RifleBarrel", (0.20, 0.0, 0.010),   (0.17, 0.020, 0.020), mat_dark),
        ("RifleStock",  (-0.18, 0.0, -0.006), (0.14, 0.034, 0.056), mat_dark),
        ("RifleMag",    (0.04, 0.0, -0.064),  (0.038, 0.024, 0.088), mat_dark),
        ("RifleGrip",   (-0.07, 0.0, -0.054), (0.030, 0.024, 0.064), mat_dark),
        ("RifleScope",  (0.02, 0.0, 0.046),   (0.10, 0.024, 0.024), mat_gun),
    ]
    for pname, ploc, pdim, pmat in parts:
        b2 = bmesh.new()
        bmesh.ops.create_cube(b2, size=1.0)
        for v in b2.verts:
            v.co.x = v.co.x * pdim[0] + ploc[0]
            v.co.y = v.co.y * pdim[1] + ploc[1]
            v.co.z = v.co.z * pdim[2] + ploc[2]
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
            regrade_image(img, scale_rgb=(0.90, 0.72, 0.35), sat=1.05, gamma=1.05, noise_char=0.10, max_res=768, seed=41)
        elif "albedo" in n or "base" in n or "color" in n:
            regrade_image(img, scale_rgb=(0.86, 0.85, 0.84), sat=0.86, gamma=1.06, noise_char=0.30, max_res=768, seed=43)
        elif "orm" in n or "rough" in n:
            regrade_image(img, scale_rgb=(1.0, 1.12, 0.88), sat=1.0, gamma=1.0, noise_char=0.0, max_res=768, seed=45)
        else:
            regrade_image(img, max_res=768)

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
            if p.z < 0.48:
                w = smoothstep(0.48, 0.30, p.z)
                side = 1.0 if p.y > 0 else -1.0
                piv = Vector((0.0, side * 0.09, 0.46))
                Rl = Euler((math.radians(3.5 * side) * w, math.radians(-10.0 if side > 0 else -4.0) * w, 0.0), 'XYZ').to_matrix()
                p = piv + Rl @ (p - piv)
                if p.z < 0.28:
                    ws = smoothstep(0.28, 0.12, p.z)
                    kpiv = Vector((0.02, side * 0.11, 0.26))
                    Rk = Euler((0.0, math.radians(14.0 if side > 0 else 6.0) * ws, 0.0), 'XYZ').to_matrix()
                    p = kpiv + Rk @ (p - kpiv)
            if p.z > 0.48 and p.z < 0.90 and abs(p.y) > 0.12:
                side = 1.0 if p.y > 0 else -1.0
                wa = smoothstep(0.12, 0.19, abs(p.y))
                spiv = Vector((0.0, side * 0.16, 0.82))
                out_deg = 28.0 if side > 0 else 10.0
                Ra = Euler((math.radians(out_deg * side) * wa, math.radians(-8.0) * wa, 0.0), 'XYZ').to_matrix()
                p = spiv + Ra @ (p - spiv)
                if p.x > 0.05:
                    p.x = 0.05 + (p.x - 0.05) * 0.30
            if p.z > 0.87:
                wh = smoothstep(0.87, 0.93, p.z)
                hpiv = Vector((0.0, 0.0, 0.88))
                Rh = Euler((0.0, math.radians(6.0) * wh, math.radians(15.0) * wh), 'XYZ').to_matrix()
                p = hpiv + Rh @ (p - hpiv)
            v.co = p
        R_lay = Euler((math.radians(4.0), math.radians(-86.0), 0.0), 'XYZ').to_matrix().to_4x4()
        o.data.transform(R_lay)
        o.data.update()

    bake_and_ground(True)

    mat_gun  = make_mat("DroppedRifleGunmetal", (0.08, 0.085, 0.095), metallic=0.55, roughness=0.52)
    mat_dark = make_mat("DroppedRifleDark", (0.045, 0.05, 0.055), metallic=0.45, roughness=0.62)
    mat_ember = make_mat("VanguardEmber", (1.0, 0.45, 0.10), metallic=0.0, roughness=0.25, emission=(1.0, 0.45, 0.10), emission_strength=2.2)

    # Dropped assault rifle aligned directly onto concept rifle position (slightly back & closer to left leg!)
    add_rifle((-0.02, 0.21, 0.024), (math.radians(88), math.radians(0), math.radians(-2)), mat_gun, mat_dark)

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
    print(f"BUILT vanguard_ranger_wreck v2d tris={tris}")

if __name__ == "__main__":
    main()
