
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

def strip_loose_verts(o):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    loose = [v for v in bm.verts if len(v.link_faces) == 0]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context='VERTS')
        bm.to_mesh(o.data)
    bm.free()
    o.data.update()

def bake_and_ground(center_xy=False):
    bpy.context.view_layer.update()
    meshes = [o for o in bpy.data.objects if o.type == 'MESH' and len(o.data.vertices) > 0]
    for o in meshes:
        mw = o.matrix_world.copy()
        if mw != Matrix.Identity(4):
            o.parent = None
            o.data.transform(mw)
            o.matrix_world = Matrix.Identity(4)
    for o in meshes:
        strip_loose_verts(o)
    meshes = [o for o in meshes if len(o.data.polygons) > 0]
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

SRC_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "vanguard_aegis.glb")
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "vanguard_aegis_wreck.glb")



def add_detached_helmet(loc, rot, mat_armor, mat_dark, mat_visor):
    objs = []
    # Main helmet dome
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.108)
    for v in bm.verts:
        v.co.x *= 1.12
        v.co.y *= 0.96
        v.co.z *= 0.98
        if v.co.z < -0.04:
            v.co.z = -0.04 + (v.co.z + 0.04) * 0.35
    me = bpy.data.meshes.new("HelmDome"); bm.to_mesh(me); bm.free()
    o0 = bpy.data.objects.new("HelmDome", me); bpy.context.collection.objects.link(o0)
    o0.data.materials.append(mat_armor); objs.append(o0)
    # Visor band
    b2 = bmesh.new(); bmesh.ops.create_cube(b2, size=1.0)
    for v in b2.verts:
        v.co.x = v.co.x * 0.045 + 0.095
        v.co.y *= 0.135
        v.co.z = v.co.z * 0.036 + 0.005
    m2 = bpy.data.meshes.new("HelmVisor"); b2.to_mesh(m2); b2.free()
    o1 = bpy.data.objects.new("HelmVisor", m2); bpy.context.collection.objects.link(o1)
    o1.data.materials.append(mat_visor); objs.append(o1)
    # Chin guard
    b3 = bmesh.new(); bmesh.ops.create_cube(b3, size=1.0)
    for v in b3.verts:
        v.co.x = v.co.x * 0.055 + 0.082
        v.co.y *= 0.11
        v.co.z = v.co.z * 0.038 - 0.036
    m3 = bpy.data.meshes.new("HelmChin"); b3.to_mesh(m3); b3.free()
    o2 = bpy.data.objects.new("HelmChin", m3); bpy.context.collection.objects.link(o2)
    o2.data.materials.append(mat_dark); objs.append(o2)
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    h = bpy.context.view_layer.objects.active
    h.name = "AegisDetachedHelmet"
    h.location = loc; h.rotation_euler = rot
    return h

def make_cracked_shield_mat(name):
    res = 256
    img = bpy.data.images.new(name + "_tex", width=res, height=res, alpha=False)
    yy, xx = np.mgrid[0:res, 0:res].astype(np.float32)
    u = xx / (res - 1.0)
    v = yy / (res - 1.0)
    # Dark steel-navy interior with thin bright cyan border & jagged crack lines
    edge = np.minimum(np.minimum(u, 1.0 - u), np.minimum(v, 1.0 - v))
    border = np.clip((0.11 - edge) / 0.06, 0.0, 1.0)
    # Crack lines
    c1 = np.exp(-((v - (0.35 + 0.35 * u + 0.06 * np.sin(u * 18.0))) / 0.018) ** 2)
    c2 = np.exp(-((v - (0.70 - 0.45 * u + 0.05 * np.cos(u * 15.0))) / 0.016) ** 2)
    glow = np.clip(border * 0.75 + (c1 + c2) * 0.90, 0.0, 1.0)
    arr = np.ones((res, res, 4), dtype=np.float32)
    arr[:, :, 0] = 0.045 * (1.0 - glow) + 0.22 * glow
    arr[:, :, 1] = 0.115 * (1.0 - glow) + 0.72 * glow
    arr[:, :, 2] = 0.165 * (1.0 - glow) + 0.92 * glow
    img.pixels.foreach_set(arr.ravel())
    img.pack()
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Metallic"].default_value = 0.12
    bsdf.inputs["Roughness"].default_value = 0.30
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.36
    return mat

def make_cracked_shield(loc, rot):
    mat_frame = make_mat("ShieldFrame", (0.09, 0.10, 0.12), metallic=0.58, roughness=0.50)
    mat_armor = make_mat("ShieldArmor", (0.24, 0.24, 0.23), metallic=0.28, roughness=0.58)
    mat_cyan  = make_cracked_shield_mat("ShieldCyanCracked")

    objs = []
    bm = bmesh.new()
    pts = [(-0.33, -0.12), (-0.22, -0.21), (0.22, -0.21), (0.33, -0.12), (0.33, 0.12), (0.22, 0.21), (-0.22, 0.21), (-0.33, 0.12)]
    bot = [bm.verts.new((x, y, 0.0)) for x, y in pts]
    top = [bm.verts.new((x*0.96, y*0.96, 0.036)) for x, y in pts]
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        bm.faces.new((bot[i], bot[j], top[j], top[i]))
    me = bpy.data.meshes.new("ShieldBase"); bm.to_mesh(me); bm.free()
    o0 = bpy.data.objects.new("ShieldBase", me); bpy.context.collection.objects.link(o0)
    o0.data.materials.append(mat_frame); objs.append(o0)

    b2 = bmesh.new(); bmesh.ops.create_cube(b2, size=1.0)
    for v in b2.verts:
        v.co.x *= 0.21; v.co.y *= 0.24; v.co.z = v.co.z * 0.022 + 0.042
    m2 = bpy.data.meshes.new("ShieldCenter"); b2.to_mesh(m2); b2.free()
    o1 = bpy.data.objects.new("ShieldCenter", m2); bpy.context.collection.objects.link(o1)
    o1.data.materials.append(mat_armor); objs.append(o1)

    for idx, sx in enumerate([-0.175, 0.175]):
        b3 = bmesh.new()
        uv_layer = b3.loops.layers.uv.new("UVMap")
        bmesh.ops.create_cube(b3, size=1.0)
        for v in b3.verts:
            v.co.x = v.co.x * 0.145 + sx; v.co.y *= 0.23; v.co.z = v.co.z * 0.014 + 0.039
        for f in b3.faces:
            for loop in f.loops:
                co = loop.vert.co
                loop[uv_layer].uv = ((co.x - (sx - 0.0725)) / 0.145, (co.y + 0.115) / 0.23)
        m3 = bpy.data.meshes.new(f"ShieldGlow_{idx}"); b3.to_mesh(m3); b3.free()
        og = bpy.data.objects.new(f"ShieldGlow_{idx}", m3); bpy.context.collection.objects.link(og)
        og.data.materials.append(mat_cyan); objs.append(og)

    bpy.ops.object.select_all(action='DESELECT')
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    sh = bpy.context.view_layer.objects.active
    sh.name = "DroppedAegisShield"
    sh.location = loc
    sh.rotation_euler = rot
    return sh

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
            regrade_image(img, scale_rgb=(0.45, 0.85, 1.0), sat=1.05, gamma=1.05, noise_char=0.12, max_res=768, seed=51)
        elif "albedo" in n or "base" in n or "color" in n:
            regrade_image(img, scale_rgb=(0.72, 0.72, 0.70), sat=0.84, gamma=1.10, noise_char=0.22, max_res=768, seed=53)
        elif "orm" in n or "rough" in n:
            regrade_image(img, scale_rgb=(1.0, 1.14, 0.88), sat=1.0, gamma=1.0, noise_char=0.0, max_res=768, seed=55)
        else:
            regrade_image(img, max_res=768)

    helmet_obj = None
    for o in meshes:
        bm_h = bmesh.new()
        bm_h.from_mesh(o.data)
        non_helm = [v for v in bm_h.verts if v.co.z <= 1.03]
        if len(non_helm) < len(bm_h.verts):
            bmesh.ops.delete(bm_h, geom=non_helm, context='VERTS')
            me_h = bpy.data.meshes.new("DetachedHelmet")
            bm_h.to_mesh(me_h); bm_h.free()
            helmet_obj = bpy.data.objects.new("DetachedHelmet", me_h)
            bpy.context.collection.objects.link(helmet_obj)
            for m in o.data.materials:
                helmet_obj.data.materials.append(m)
        else:
            bm_h.free()

        # Remove helmet (Z > 1.03) AND held shield on right arm (Y < -0.23 and Z < 0.88)
        bm = bmesh.new()
        bm.from_mesh(o.data)
        to_del = [v for v in bm.verts if v.co.z > 1.03 or (v.co.y < -0.19 and v.co.z < 1.22 and v.co.x > 0.06) or (v.co.y < -0.24 and v.co.z < 1.18)]
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context='VERTS')
        bm.to_mesh(o.data); bm.free(); o.data.update()

    for o in meshes:
        for v in o.data.vertices:
            p = v.co.copy()
            if p.z < 0.56:
                p.z = 0.56 - (0.56 - p.z) * 0.88
                w = smoothstep(0.56, 0.36, p.z)
                side = 1.0 if p.y > 0 else -1.0
                piv = Vector((0.0, side * 0.12, 0.54))
                Rl = Euler((math.radians(8.0 if side < 0 else 2.0) * w, math.radians(-14.0) * w, math.radians(-10.0 if side < 0 else -4.0) * w), 'XYZ').to_matrix()
                p = piv + Rl @ (p - piv)
                if p.z < 0.32:
                    ws = smoothstep(0.32, 0.12, p.z)
                    kpiv = Vector((0.02, side * 0.12, 0.30))
                    Rk = Euler((0.0, math.radians(14.0) * ws, 0.0), 'XYZ').to_matrix()
                    p = kpiv + Rk @ (p - kpiv)
            v.co = p
        R_lay = Euler((math.radians(3.0), math.radians(-86.0), 0.0), 'XYZ').to_matrix().to_4x4()
        o.data.transform(R_lay)
        o.data.update()

    body_pts = [v.co for o in meshes for v in o.data.vertices]
    cx = (min(p.x for p in body_pts) + max(p.x for p in body_pts)) * 0.5
    cy = (min(p.y for p in body_pts) + max(p.y for p in body_pts)) * 0.5
    mz = min(p.z for p in body_pts)
    for o in meshes:
        for v in o.data.vertices:
            v.co.x -= cx; v.co.y -= cy; v.co.z -= mz
        o.data.update()

    if helmet_obj is not None:
        bpy.data.objects.remove(helmet_obj, do_unlink=True)
    mat_ha = make_mat("HelmArmor", (0.44, 0.44, 0.43), metallic=0.24, roughness=0.52)
    mat_hd = make_mat("HelmDark", (0.11, 0.12, 0.14), metallic=0.45, roughness=0.55)
    mat_hv = make_mat("HelmVisor", (0.06, 0.10, 0.14), metallic=0.65, roughness=0.28)
    add_detached_helmet((-0.44, 0.24, 0.075), (math.radians(6), math.radians(-6), math.radians(32)), mat_ha, mat_hd, mat_hv)

    make_cracked_shield((-0.08, 0.29, 0.0), (0.0, 0.0, math.radians(-14)))

    bake_and_ground(False)
    tris = decimate_to_budget(13500)
    bake_and_ground(False)
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format='GLB', export_apply=True, export_animations=False, export_skins=False, export_yup=True)
    print(f"BUILT vanguard_aegis_wreck v5b tris={tris}")

if __name__ == "__main__":
    main()
