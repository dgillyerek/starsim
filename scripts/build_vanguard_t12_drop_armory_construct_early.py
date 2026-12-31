
import bpy, bmesh, math, random, os, sys
import numpy as np
from mathutils import Vector, Euler, Matrix

def regrade_image(img, scale_rgb=(1.0,1.0,1.0), sat=1.0, gamma=1.0, noise_char=0.0, max_res=1024, seed=42):
    w, h = img.size[0], img.size[1]
    if w == 0 or h == 0:
        return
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
        n = (0.50 * np.sin(u * 3.0 + seed) * np.cos(v * 3.0 - seed * 0.7)
           + 0.30 * np.sin(u * 7.0 - v * 5.0 + seed * 1.3)
           + 0.20 * np.cos(u * 13.0 + v * 11.0 - seed * 2.1))
        char = np.clip(1.0 - noise_char * (0.5 + 0.5 * n), 0.12, 1.0)
        rgb *= char[:, :, None]
    arr[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    img.pixels.foreach_set(arr.ravel())
    img.pack()

def make_pbr_mat(name, base_color, metallic=0.1, roughness=0.5, emission=None, emission_strength=0.0, alpha=1.0):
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

def decimate_to_budget(max_tris=35000):
    objs = [o for o in bpy.data.objects if o.type == 'MESH']
    total = 0
    counts = []
    for o in objs:
        o.data.calc_loop_triangles()
        t = len(o.data.loop_triangles)
        total += t
        counts.append((t, o))
    if total <= max_tris:
        return total
    heavy = [(t, o) for t, o in counts if t > 250]
    heavy_sum = sum(t for t, _ in heavy)
    light_sum = total - heavy_sum
    if heavy_sum <= 0:
        return total
    ratio = max(0.12, min(0.95, (max_tris - light_sum) / float(heavy_sum)))
    for t, o in heavy:
        mod = o.modifiers.new("Gen3Dec", 'DECIMATE')
        mod.ratio = ratio
        mod.use_collapse_triangulate = True
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=mod.name)
    new_total = 0
    for o in objs:
        o.data.calc_loop_triangles()
        new_total += len(o.data.loop_triangles)
    return new_total

def ground_and_export(out_path, max_tris=35000):
    bpy.ops.object.select_all(action='DESELECT')
    for o in bpy.data.objects:
        if o.type == 'MESH':
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    tris = decimate_to_budget(max_tris=max_tris)
    zmin = min((o.matrix_world @ v.co).z for o in bpy.data.objects if o.type == 'MESH' for v in o.data.vertices)
    for o in bpy.data.objects:
        if o.type == 'MESH':
            for v in o.data.vertices:
                v.co.z -= zmin
            o.data.update()
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=out_path, export_format='GLB', export_texcoords=True, export_normals=True, export_materials='EXPORT')
    print(f"EXPORTED {out_path} tris={tris}")

OUT_GLB = sys.argv[sys.argv.index('--')+1]
bpy.ops.wm.read_factory_settings(use_empty=True)

# Weathered olive-gunmetal industrial steel palette matching concept (NOT flat black!)
M_DECK   = make_pbr_mat("Mat_VangEarlyDeck",  (0.085, 0.088, 0.084), metallic=0.45, roughness=0.62)
M_STEEL  = make_pbr_mat("Mat_VangEarlySteel", (0.068, 0.072, 0.070), metallic=0.68, roughness=0.52)
M_DARK   = make_pbr_mat("Mat_VangEarlyDark",  (0.036, 0.038, 0.040), metallic=0.75, roughness=0.58)
M_EDGE   = make_pbr_mat("Mat_VangEarlyEdge",  (0.125, 0.128, 0.122), metallic=0.58, roughness=0.48)
M_PISTON = make_pbr_mat("Mat_VangEarlyChrome",(0.55, 0.56, 0.58),  metallic=0.92, roughness=0.22)
M_BEACON = make_pbr_mat("Mat_VangEarlyBeacon",(1.0, 0.52, 0.10),   metallic=0.0,  roughness=0.15, emission=(1.0, 0.55, 0.12), emission_strength=7.5)

def add_box(name, loc, scale, mat, rot=(0,0,0), bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    o = bpy.context.active_object; o.name = name; o.scale = scale; o.rotation_euler = Euler(rot, 'XYZ')
    o.data.materials.append(mat)
    if bevel > 0:
        bpy.ops.object.transform_apply(scale=True)
        m = o.modifiers.new("Bev", 'BEVEL'); m.width = bevel; m.segments = 2
        bpy.ops.object.modifier_apply(modifier=m.name)
    return o

def add_beam(name, p1, p2, thick, mat):
    v1, v2 = Vector(p1), Vector(p2)
    diff = v2 - v1
    if diff.length < 1e-4: return
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(v1+v2)*0.5)
    o = bpy.context.active_object; o.name = name; o.scale = (thick, thick, diff.length)
    o.rotation_mode = 'QUATERNION'; o.rotation_quaternion = diff.normalized().to_track_quat('Z', 'Y')
    o.data.materials.append(mat); return o

# Main beveled foundation platform (matching vanguard_t12_drop_armory footprint!)
add_box("Found_BaseLower", (0.04, 0.0, 0.04), (1.36, 1.12, 0.08), M_STEEL, bevel=0.015)
add_box("Found_BaseDeck",  (0.06, 0.0, 0.095), (1.24, 1.02, 0.045), M_DECK, bevel=0.01)

# Recessed floor grating bays & armored deck strips
for x in (-0.34, 0.06, 0.44):
    add_box(f"DeckStrip_{x:.2f}", (x, 0.0, 0.122), (0.055, 0.96, 0.016), M_EDGE)
for y in (-0.28, 0.28):
    add_box(f"DeckPit_{y:.2f}", (0.06, y, 0.118), (1.06, 0.30, 0.012), M_DARK)
    # Grating ribs inside pit
    for k in range(8):
        gx = -0.40 + k * 0.13
        add_box(f"Grate_{y:.2f}_{k}", (gx, y, 0.123), (0.018, 0.28, 0.010), M_STEEL)

# Front loading ramp (+X front, grounded cleanly!)
add_box("Front_Ramp", (0.76, 0.0, 0.055), (0.28, 0.42, 0.032), M_EDGE, rot=(0.0, 0.28, 0.0))
add_box("Front_RampTrimL", (0.76, 0.22, 0.062), (0.28, 0.035, 0.042), M_STEEL, rot=(0.0, 0.28, 0.0))
add_box("Front_RampTrimR", (0.76, -0.22, 0.062), (0.28, 0.035, 0.042), M_STEEL, rot=(0.0, 0.28, 0.0))

# Perimeter steel girder frame with corner posts & X-bracing (z=0.11..0.44)
x0, x1 = -0.48, 0.62
y0, y1 = -0.46, 0.46
zh = 0.42
posts = [(x0, y0), (x0, y1), (x1, y0), (x1, y1), (0.06, y0), (0.06, y1)]
for i, (px, py) in enumerate(posts):
    add_box(f"Post_{i}", (px, py, (0.11 + zh) * 0.5), (0.065, 0.065, zh - 0.11), M_STEEL, bevel=0.008)
    add_box(f"PostFoot_{i}", (px, py, 0.13), (0.10, 0.10, 0.04), M_EDGE)

# Top perimeter girders (leaving front bay open on +X like concept!)
add_beam("Girder_Left",  (x0, y1, zh), (x1, y1, zh), 0.044, M_STEEL)
add_beam("Girder_Right", (x0, y0, zh), (x1, y0, zh), 0.044, M_STEEL)
add_beam("Girder_Back",  (x0, y0, zh), (x0, y1, zh), 0.044, M_STEEL)
# Side X-braces
for (xa, xb) in ((x0, 0.06), (0.06, x1)):
    for y in (y0, y1):
        add_beam(f"BraceA_{xa:.2f}_{y:.2f}", (xa, y, 0.13), (xb, y, zh-0.02), 0.022, M_STEEL)
        add_beam(f"BraceB_{xa:.2f}_{y:.2f}", (xb, y, 0.13), (xa, y, zh-0.02), 0.022, M_STEEL)
# Front diagonal corner struts (sloping down to front corners like concept!)
add_beam("FrontSlopeL", (0.06, y1, zh), (x1, y1, 0.14), 0.032, M_EDGE)
add_beam("FrontSlopeR", (0.06, y0, zh), (x1, y0, 0.14), 0.032, M_EDGE)

# Braced rear launch-bay gantry wall (x = -0.64, taller z = 0.08..0.76, matching concept silhouette!)
rx = -0.64
add_box("RearWall_Base",  (rx, 0.0, 0.10), (0.22, 0.62, 0.14), M_STEEL, bevel=0.01)
add_box("RearWall_PostL", (rx, 0.24, 0.44), (0.11, 0.10, 0.66), M_STEEL, bevel=0.01)
add_box("RearWall_PostR", (rx, -0.24, 0.44), (0.11, 0.10, 0.66), M_STEEL, bevel=0.01)
add_box("RearWall_Top",   (rx, 0.0, 0.75), (0.12, 0.56, 0.09), M_EDGE, bevel=0.01)
add_box("RearWall_Panel", (rx - 0.02, 0.0, 0.43), (0.04, 0.42, 0.58), M_DARK)
add_beam("RearX1", (rx+0.02, -0.20, 0.16), (rx+0.02, 0.20, 0.70), 0.026, M_EDGE)
add_beam("RearX2", (rx+0.02,  0.20, 0.16), (rx+0.02, -0.20, 0.70), 0.026, M_EDGE)

# Twin diagonal hydraulic piston struts bracing the rear gantry
for sgn in (-1.0, 1.0):
    add_beam(f"RearStrut_{sgn:.0f}", (rx-0.14, sgn*0.28, 0.09), (rx+0.02, sgn*0.24, 0.58), 0.042, M_STEEL)
    add_beam(f"RearPiston_{sgn:.0f}", (rx-0.10, sgn*0.27, 0.22), (rx+0.02, sgn*0.24, 0.62), 0.024, M_PISTON)

# 4 glowing orange corner hazard beacons (matching concept!)
for i, (bx, by, bz) in enumerate([(x1, y1, 0.16), (x1, y0, 0.16), (x0, y1, zh+0.04), (x0, y0, zh+0.04)]):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.028, location=(bx, by, bz))
    b = bpy.context.active_object; b.name = f"Beacon_{i}"; bpy.ops.object.shade_smooth(); b.data.materials.append(M_BEACON)

ground_and_export(OUT_GLB, max_tris=20000)
