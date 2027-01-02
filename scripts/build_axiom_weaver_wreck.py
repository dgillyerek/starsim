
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

SRC_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "axiom_weaver.glb")
OUT_GLB = str(Path(__file__).resolve().parent.parent / "assets" / "models" / "axiom_weaver_wreck.glb")

def add_broken_ring_arc(loc, rot, r, tube, arc_deg, mat):
    bm = bmesh.new()
    segs = 14
    rings = []
    for i in range(segs + 1):
        a = math.radians(arc_deg * i / float(segs))
        cx, cy = math.cos(a) * r, math.sin(a) * r
        nx, ny = math.cos(a), math.sin(a)
        ring = []
        for j in range(6):
            b = 2.0 * math.pi * j / 6.0
            rx = cx + nx * math.cos(b) * tube
            ry = cy + ny * math.cos(b) * tube
            rz = math.sin(b) * tube * 0.7
            ring.append(bm.verts.new((rx, ry, rz)))
        rings.append(ring)
    for i in range(segs):
        for j in range(6):
            jn = (j + 1) % 6
            bm.faces.new((rings[i][j], rings[i][jn], rings[i+1][jn], rings[i+1][j]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    me = bpy.data.meshes.new("BrokenGoldRing"); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("BrokenGoldRing", me); bpy.context.collection.objects.link(o)
    o.location = loc; o.rotation_euler = rot; o.data.materials.append(mat)
    return o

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
            regrade_image(img, scale_rgb=(0.35, 0.70, 0.88), sat=1.00, gamma=1.24, noise_char=0.25, max_res=768, seed=21)
        elif "albedo" in n or "base" in n or "color" in n:
            regrade_image(img, scale_rgb=(0.64, 0.66, 0.70), sat=0.84, gamma=1.14, noise_char=0.22, max_res=768, seed=23)
        elif "orm" in n or "rough" in n:
            regrade_image(img, scale_rgb=(1.0, 1.08, 0.92), sat=1.0, gamma=1.0, noise_char=0.0, max_res=768, seed=25)
        else:
            regrade_image(img, max_res=768)

    # Collapse outer gold gimbal rings downward around the grounded octahedron, keeping apex upright!
    for o in meshes:
        pts = [v.co for v in o.data.vertices]
        cz = (min(p.z for p in pts) + max(p.z for p in pts)) * 0.5
        for v in o.data.vertices:
            p = v.co.copy()
            dz = p.z - cz
            r3 = math.sqrt(p.x*p.x + p.y*p.y + dz*dz)
            if r3 > 0.46:
                w = smoothstep(0.46, 0.54, r3)
                p.z = p.z * (1.0 - 0.42 * w) + 0.06 * w
            v.co = p
        # Subtle crash tilt (+8 deg X, -10 deg Y) so pointed octahedral apex stays proudly on top!
        R_crash = Euler((math.radians(8.0), math.radians(-10.0), 0.0), 'XYZ').to_matrix().to_4x4()
        o.data.transform(R_crash)
        o.data.update()

    bake_and_ground(True)

    mat_gold  = make_mat("BrokenRingGold", (0.58, 0.48, 0.26), metallic=0.72, roughness=0.42)
    mat_shard = make_mat("WeaverShardDark", (0.18, 0.20, 0.23), metallic=0.55, roughness=0.52)
    mat_crys  = make_mat("WeaverCrystal", (0.20, 0.58, 0.80), metallic=0.10, roughness=0.24, emission=(0.16, 0.55, 0.80), emission_strength=0.35)

    # Compact broken gold gimbal arc tucked right beside lower-right base
    add_broken_ring_arc((0.01, 0.02, 0.024), (0.0, 0.0, math.radians(28)), 0.39, 0.028, 92.0, mat_gold)

    for i, (loc, rad, mat) in enumerate([
        ((0.40, -0.32, 0.016), 0.048, mat_shard),
        ((-0.38, -0.34, 0.014), 0.044, mat_shard),
        ((0.32, 0.36, 0.015), 0.038, mat_crys),
    ]):
        bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=rad)
        for v in bm.verts: v.co.z *= 0.42
        me = bpy.data.meshes.new(f"Shard_{i}"); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(f"Shard_{i}", me); bpy.context.collection.objects.link(o)
        o.location = loc; o.rotation_euler = (0, 0, i * 1.1); o.data.materials.append(mat)

    bake_and_ground(False)
    tris = decimate_to_budget(13500)
    bake_and_ground(False)
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format='GLB', export_apply=True, export_animations=False, export_skins=False, export_yup=True)
    print(f"BUILT axiom_weaver_wreck v6b tris={tris}")

if __name__ == "__main__":
    main()
