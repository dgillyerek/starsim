import os, sys, math, random, struct
import bpy
import bmesh
from mathutils import Vector, Matrix, noise
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT_GLB = os.environ.get("OUT_GLB", "/workspace/starsim-all-assets/resource_plasma_flux/final/resource_plasma_flux.glb")
WORK_DIR = os.environ.get("WORK_DIR", "/workspace/starsim-all-assets/resource_plasma_flux/work/final_tex")
TEX_SIZE = int(os.environ.get("TEX_SIZE", "2048"))
SAMPLES = int(os.environ.get("SAMPLES", "24"))
os.makedirs(WORK_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.device = 'CPU'
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 2
scene.cycles.glossy_bounces = 1

# -------------------------------------------------------------------------
# 1. Razor-Sharp 2048px Branching Electric-Cyan Fissure Layout
# -------------------------------------------------------------------------
# Blender XY -> Three.js (X, -Z). Camera is at +Z Three.js => -Y Blender.
MAP_EXT = 1.05

CLEFT_SPECS = [
    # (angle_deg, strength, reach, branches[(ddeg, start_t, reach)])
    (-118, 1.00, 0.93, [(-26, 0.46, 0.90), (14, 0.58, 0.91), (-10, 0.70, 0.94)]), # Front-left lightning fork
    (-56,  1.00, 0.92, [(24, 0.48, 0.90), (-15, 0.62, 0.87), (7, 0.74, 0.92)]),   # Front-right lightning fork
    (-154, 0.96, 0.90, [(-16, 0.52, 0.87), (16, 0.64, 0.84)]),                    # Left-front glow
    (168,  0.84, 0.85, [(-14, 0.58, 0.80)]),                                      # Left-mid
    (-20,  0.58, 0.80, [(14, 0.56, 0.76)]),                                       # Right-front subtle
    (18,   0.72, 0.82, [(-14, 0.58, 0.78)]),                                      # Right-mid crack
    (58,   0.85, 0.74, []),                                                       # Back-right
    (96,   0.90, 0.72, []),                                                       # Back-center
    (132,  0.88, 0.74, []),                                                       # Back-left
]

rng = random.Random(108)

def make_jagged_path(start_xy, end_xy, steps=32, jitter=0.023):
    pts = []
    sx, sy = start_xy
    ex, ey = end_xy
    dx, dy = ex - sx, ey - sy
    dist = math.hypot(dx, dy) + 1e-6
    nx, ny = -dy / dist, dx / dist
    for i in range(steps + 1):
        t = i / steps
        x = sx + dx * t
        y = sy + dy * t
        if 0 < i < steps:
            env = math.sin(t * math.pi)
            off = rng.uniform(-1.0, 1.0) * jitter * env
            x += nx * off
            y += ny * off
        pts.append((x, y))
    return pts

ALL_FISSURE_PATHS = []
for ang_deg, strength, reach, branches in CLEFT_SPECS:
    ang = math.radians(ang_deg)
    r0 = 0.22
    p0 = (r0 * math.cos(ang), r0 * math.sin(ang))
    p1 = (reach * math.cos(ang), reach * math.sin(ang))
    main_pts = make_jagged_path(p0, p1, steps=32, jitter=0.023)
    ALL_FISSURE_PATHS.append((main_pts, strength, 1.0))
    for b_ddeg, b_start_t, b_reach in branches:
        idx = max(1, min(len(main_pts) - 2, int(b_start_t * len(main_pts))))
        bp0 = main_pts[idx]
        bang = math.radians(ang_deg + b_ddeg)
        bp1 = (b_reach * math.cos(bang), b_reach * math.sin(bang))
        b_pts = make_jagged_path(bp0, bp1, steps=18, jitter=0.019)
        ALL_FISSURE_PATHS.append((b_pts, strength * 0.82, 0.62))

def world_to_px(x, y, sz):
    u = (x + MAP_EXT) / (2.0 * MAP_EXT)
    v = (y + MAP_EXT) / (2.0 * MAP_EXT)
    return (u * sz, (1.0 - v) * sz)

def generate_fissure_maps(sz=2048):
    core_im = Image.new("L", (sz, sz), 0)
    halo_im = Image.new("L", (sz, sz), 0)
    draw_c = ImageDraw.Draw(core_im)
    draw_h = ImageDraw.Draw(halo_im)

    for pts, strength, wscale in ALL_FISSURE_PATHS:
        px_pts = [world_to_px(x, y, sz) for x, y in pts]
        n = len(px_pts)
        for i in range(n - 1):
            t = i / max(1, n - 2)
            taper = (1.0 - 0.60 * t) * wscale
            # Razor-thin electric cyan lightning veins (not overly thick white blobs!)
            w_core = max(2, int(round(sz * 0.0017 * taper)))
            w_halo = max(3, int(round(sz * 0.0074 * taper)))
            val_c = int(min(255, 255 * strength * (1.0 - 0.16 * t)))
            val_h = int(min(255, 230 * strength * (1.0 - 0.24 * t)))
            draw_c.line([px_pts[i], px_pts[i + 1]], fill=val_c, width=w_core)
            draw_h.line([px_pts[i], px_pts[i + 1]], fill=val_h, width=w_halo)

    core_arr = np.array(core_im.filter(ImageFilter.GaussianBlur(radius=sz * 0.0007)), dtype=np.float32) / 255.0
    halo_arr = np.array(halo_im.filter(ImageFilter.GaussianBlur(radius=sz * 0.0044)), dtype=np.float32) / 255.0

    ys, xs = np.mgrid[0:sz, 0:sz]
    wx = (xs / sz) * (2.0 * MAP_EXT) - MAP_EXT
    wy = (1.0 - ys / sz) * (2.0 * MAP_EXT) - MAP_EXT
    r = np.sqrt(wx * wx + wy * wy)
    pit_core = np.clip((0.26 - r) / 0.12, 0.0, 1.0) ** 1.6
    pit_wall = np.clip((0.43 - r) / 0.17, 0.0, 1.0) ** 2.1 * 0.60

    # Keep veins saturated electric cyan (#10ccff -> #8ef0ff) while pit floor burns bright white-cyan!
    vein_c = np.clip(core_arr * 1.35, 0.0, 1.0)
    vein_h = np.clip(halo_arr * 1.10 + pit_wall, 0.0, 1.0)

    R = np.clip(pit_core * 0.94 + vein_c * 0.52 + vein_h * 0.01, 0.0, 1.0)
    G = np.clip(pit_core * 0.99 + vein_c * 0.94 + vein_h * 0.68, 0.0, 1.0)
    B = np.clip(pit_core * 1.00 + vein_c * 1.00 + vein_h * 1.00, 0.0, 1.0)

    em_rgb = np.stack([R, G, B], axis=-1)
    em_path = os.path.join(WORK_DIR, "fissure_emissive_topdown.png")
    Image.fromarray((em_rgb * 255).astype(np.uint8), mode="RGB").save(em_path)

    carve = np.clip(core_arr * 1.25 + halo_arr * 0.45, 0.0, 1.0)[::2, ::2]
    return em_path, carve

FISSURE_MAP_PATH, CARVE_GRID = generate_fissure_maps(2048)

def sample_carve(x, y):
    sz = CARVE_GRID.shape[0]
    u = (x + MAP_EXT) / (2.0 * MAP_EXT)
    v = 1.0 - (y + MAP_EXT) / (2.0 * MAP_EXT)
    ix = max(0, min(sz - 1, int(u * sz)))
    iy = max(0, min(sz - 1, int(v * sz)))
    return float(CARVE_GRID[iy, ix])

# -------------------------------------------------------------------------
# 2. Dramatic Two-Tier Volcanic Basalt Crater (Cohesive Slabs + Crisp Rim)
# -------------------------------------------------------------------------
PRIMARY_CLEFT_ANGLES = sorted([math.radians(c[0]) for c in CLEFT_SPECS])

def angle_diff(a, b):
    return (a - b + math.pi) % (2.0 * math.pi) - math.pi

def nearest_cleft_dist(theta):
    return min(abs(angle_diff(theta, ca)) for ca in PRIMARY_CLEFT_ANGLES)

def outer_radius_at(theta):
    base = 0.93
    aspect = 0.030 * math.cos(2.0 * theta) + 0.022 * math.sin(theta)
    lobe = (
        0.044 * math.cos(10.0 * theta + 0.4)
        + 0.026 * math.sin(6.0 * theta - 0.8)
        + 0.018 * math.cos(14.0 * theta + 1.5)
    )
    n = noise.noise(Vector((math.cos(theta) * 2.8, math.sin(theta) * 2.8, 2.1)))
    r = base + aspect + lobe + 0.030 * n
    cd = nearest_cleft_dist(theta)
    if cd < 0.13:
        r -= (1.0 - cd / 0.13) ** 1.5 * 0.048
    return r

def build_base_volcanic_blockout():
    bm = bmesh.new()
    n_ang = 160
    n_rad = 54

    cv = bm.verts.new((0.0, 0.0, 0.035))
    rings = []
    for ir in range(1, n_rad + 1):
        t = ir / n_rad
        ring = []
        for ia in range(n_ang):
            th = (ia / n_ang) * 2.0 * math.pi
            r_out = outer_radius_at(th)
            if ir == n_rad:
                r = r_out
                x, y, z = r * math.cos(th), r * math.sin(th), 0.0
            elif ir == n_rad - 1:
                r = r_out * 0.996
                x, y = r * math.cos(th), r * math.sin(th)
                z = 0.095
            elif ir == n_rad - 2:
                r = r_out * 0.985
                x, y = r * math.cos(th), r * math.sin(th)
                z = 0.155
            else:
                r = (t * 0.975) * r_out
                x, y = r * math.cos(th), r * math.sin(th)
                cd = nearest_cleft_dist(th)
                cf = min(1.0, (cd / 0.135) ** 0.80)

                back_f = 0.5 + 0.5 * math.sin(th)
                rim_peak = 0.435 + 0.095 * back_f + 0.030 * math.sin(7.0 * th + 1.1)
                if r < 0.28:
                    pit_t = max(0.0, (0.28 - r) / 0.13)
                    rim_h = 0.035 + 0.055 * (1.0 - min(1.0, pit_t))
                elif r < 0.36:
                    wt = (r - 0.28) / 0.08
                    rim_h = 0.09 + (rim_peak - 0.09) * (wt ** 0.70)
                elif r < 0.49:
                    rim_h = rim_peak - 0.025 * ((r - 0.36) / 0.13)
                else:
                    st = (r - 0.49) / max(0.15, r_out - 0.49)
                    rim_h = rim_peak * max(0.0, 1.0 - st * 1.65) ** 1.12

                if r > 0.26:
                    rim_h *= (0.34 + 0.66 * cf)

                ap_t = max(0.0, (r - 0.48) / max(0.1, r_out - 0.48))
                apron_h = 0.205 - 0.048 * ap_t
                apron_h *= (0.76 + 0.24 * cf)

                z = max(rim_h, apron_h if r > 0.34 else 0.0)
                if r > 0.24:
                    z -= sample_carve(x, y) * 0.036
                z = max(0.0, z)
            ring.append(bm.verts.new((x, y, z)))
        rings.append(ring)

    for ia in range(n_ang):
        ia2 = (ia + 1) % n_ang
        bm.faces.new((cv, rings[0][ia], rings[0][ia2]))
    for ir in range(len(rings) - 1):
        for ia in range(n_ang):
            ia2 = (ia + 1) % n_ang
            bm.faces.new((rings[ir][ia], rings[ir + 1][ia], rings[ir + 1][ia2], rings[ir][ia2]))
    bc = bm.verts.new((0.0, 0.0, 0.0))
    for ia in range(n_ang):
        ia2 = (ia + 1) % n_ang
        bm.faces.new((bc, rings[-1][ia2], rings[-1][ia]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("VolcanicCraterMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("CraterRock", mesh)
    scene.collection.objects.link(obj)
    return obj

rock_obj = build_base_volcanic_blockout()

# Voxel Remesh
bpy.ops.object.select_all(action='DESELECT')
rock_obj.select_set(True)
bpy.context.view_layer.objects.active = rock_obj
mod_rem = rock_obj.modifiers.new("Remesh", 'REMESH')
mod_rem.mode = 'VOXEL'
mod_rem.voxel_size = 0.0155
mod_rem.use_smooth_shade = False
bpy.ops.object.modifier_apply(modifier="Remesh")

# Multi-scale 3D Voronoi Basalt Block Stepping + Sharp Chiseled Crag Sculpting!
rng_v = random.Random(314)
v_centers = []
for _ in range(135):
    ang = rng_v.uniform(0, 2.0 * math.pi)
    rr = rng_v.uniform(0.26, 1.05)
    zz = rng_v.uniform(0.02, 0.56)
    v_centers.append(Vector((rr * math.cos(ang), rr * math.sin(ang), zz)))

mesh = rock_obj.data
n_v = len(mesh.vertices)
co = np.empty(n_v * 3, dtype=np.float32)
nrm = np.empty(n_v * 3, dtype=np.float32)
mesh.vertices.foreach_get("co", co)
mesh.vertices.foreach_get("normal", nrm)
co = co.reshape((-1, 3))
nrm = nrm.reshape((-1, 3))

vc = np.array([[c.x, c.y, c.z] for c in v_centers], dtype=np.float32)
f1 = np.empty(n_v, dtype=np.float32)
f2 = np.empty(n_v, dtype=np.float32)
cell_id = np.empty(n_v, dtype=np.int32)
chunk = 4096
for i0 in range(0, n_v, chunk):
    i1 = min(n_v, i0 + chunk)
    diff = co[i0:i1, None, :] - vc[None, :, :]
    diff[:, :, 2] *= 1.45
    d2 = np.sum(diff * diff, axis=2)
    idx2 = np.argpartition(d2, 2, axis=1)[:, :2]
    d_a = np.sqrt(d2[np.arange(i1 - i0), idx2[:, 0]])
    d_b = np.sqrt(d2[np.arange(i1 - i0), idx2[:, 1]])
    swap = d_a > d_b
    f1[i0:i1] = np.where(swap, d_b, d_a)
    f2[i0:i1] = np.where(swap, d_a, d_b)
    cell_id[i0:i1] = np.where(swap, idx2[:, 1], idx2[:, 0])

edge_dist = f2 - f1
crack_groove = np.clip(1.0 - edge_dist / 0.026, 0.0, 1.0) ** 2.2
cell_step = np.array([rng_v.uniform(-1.0, 1.0) for _ in range(len(v_centers))], dtype=np.float32)[cell_id]

for i in range(n_v):
    x, y, z = float(co[i, 0]), float(co[i, 1]), float(co[i, 2])
    if z < 0.008:
        co[i, 2] = 0.0
        continue
    r = math.hypot(x, y)
    pit_damp = min(1.0, max(0.0, (r - 0.18) / 0.14))
    z_damp = min(1.0, z / 0.035)
    w = pit_damp * z_damp

    p = Vector((x, y, z))
    n1 = noise.noise(p * 5.2 + Vector((1.3, 2.7, 0.5)))
    r1 = 1.0 - abs(noise.noise(p * 8.8 + Vector((4.1, 1.2, 3.3))))
    r2 = 1.0 - abs(noise.noise(p * 19.0 + Vector((8.2, 5.4, 2.1))))
    strata = math.sin(z * 58.0 + n1 * 3.8) * 0.007

    apron_calm = 0.65 if r > 0.58 else 1.0
    disp = (
        0.018 * apron_calm * cell_step[i] * (1.0 - crack_groove[i])
        - 0.020 * apron_calm * crack_groove[i]
        + 0.025 * (r1 ** 1.45 - 0.45)
        + 0.013 * (r2 ** 1.75 - 0.45)
        + strata
    ) * w

    carve = sample_carve(x, y)
    disp -= 0.015 * carve * w

    co[i, 0] = x + nrm[i, 0] * disp
    co[i, 1] = y + nrm[i, 1] * disp
    co[i, 2] = max(0.0, z + nrm[i, 2] * disp * 0.85)

# Normalize exact XY footprint to match baseline X=1.9433, Z=2.0000 and ground Y=0
xmin, xmax = float(co[:, 0].min()), float(co[:, 0].max())
ymin, ymax = float(co[:, 1].min()), float(co[:, 1].max())
cx_mid, cy_mid = 0.5 * (xmin + xmax), 0.5 * (ymin + ymax)
sx_fit = 1.9433 / (xmax - xmin)
sy_fit = 2.0000 / (ymax - ymin)
co[:, 0] = (co[:, 0] - cx_mid) * sx_fit
co[:, 1] = (co[:, 1] - cy_mid) * sy_fit
co[:, 2] = np.maximum(0.0, co[:, 2])

mesh.vertices.foreach_set("co", co.ravel())
mesh.update()

# Decimate cleanly to ~15k polys & split crisp rock facet edges (> 30 deg)
mod_dec = rock_obj.modifiers.new("Decimate", 'DECIMATE')
mod_dec.ratio = 0.22
bpy.ops.object.modifier_apply(modifier="Decimate")
mod_es = rock_obj.modifiers.new("EdgeSplit", 'EDGE_SPLIT')
mod_es.split_angle = math.radians(30.0)
mod_es.use_edge_angle = True
bpy.ops.object.modifier_apply(modifier="EdgeSplit")
for v in rock_obj.data.vertices:
    if v.co.z < 0.0:
        v.co.z = 0.0
rock_obj.data.update()
for p in rock_obj.data.polygons:
    p.use_smooth = True
print(f"Final Rock Mesh: {len(rock_obj.data.vertices)} verts, {len(rock_obj.data.polygons)} polys")

# -------------------------------------------------------------------------
# 3. Hyper-Detailed Distorted-Voronoi Volcanic Basalt Shader
# -------------------------------------------------------------------------
rock_mat = bpy.data.materials.new("BasaltRockProcedural")
rock_mat.use_nodes = True
nt = rock_mat.node_tree
nt.nodes.clear()

out_n = nt.nodes.new("ShaderNodeOutputMaterial")
bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

tex_coord = nt.nodes.new("ShaderNodeTexCoord")
geom = nt.nodes.new("ShaderNodeNewGeometry")
sep_xyz = nt.nodes.new("ShaderNodeSeparateXYZ")
nt.links.new(tex_coord.outputs["Object"], sep_xyz.inputs["Vector"])

def make_map_range(val_sock, fmin, fmax, tmin, tmax, clamp=True):
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = clamp
    mr.inputs["From Min"].default_value = fmin
    mr.inputs["From Max"].default_value = fmax
    mr.inputs["To Min"].default_value = tmin
    mr.inputs["To Max"].default_value = tmax
    nt.links.new(val_sock, mr.inputs["Value"])
    return mr.outputs["Result"]

u_sock = make_map_range(sep_xyz.outputs["X"], -MAP_EXT, MAP_EXT, 0.0, 1.0)
v_sock = make_map_range(sep_xyz.outputs["Y"], -MAP_EXT, MAP_EXT, 0.0, 1.0)
comb_uv = nt.nodes.new("ShaderNodeCombineXYZ")
nt.links.new(u_sock, comb_uv.inputs["X"])
nt.links.new(v_sock, comb_uv.inputs["Y"])

fis_tex = nt.nodes.new("ShaderNodeTexImage")
fis_img = bpy.data.images.load(FISSURE_MAP_PATH)
fis_img.colorspace_settings.name = 'sRGB'
fis_tex.image = fis_img
fis_tex.extension = 'CLIP'
nt.links.new(comb_uv.outputs["Vector"], fis_tex.inputs["Vector"])

n_warp = nt.nodes.new("ShaderNodeTexNoise")
n_warp.inputs["Scale"].default_value = 7.5
n_warp.inputs["Detail"].default_value = 8.0
n_warp.inputs["Roughness"].default_value = 0.65
nt.links.new(tex_coord.outputs["Object"], n_warp.inputs["Vector"])

mix_warp = nt.nodes.new("ShaderNodeMix")
mix_warp.data_type = 'VECTOR'
mix_warp.inputs["Factor"].default_value = 0.16
nt.links.new(tex_coord.outputs["Object"], mix_warp.inputs["A"])
nt.links.new(n_warp.outputs["Color"], mix_warp.inputs["B"])

vor_facet = nt.nodes.new("ShaderNodeTexVoronoi")
vor_facet.feature = 'F1'
vor_facet.inputs["Scale"].default_value = 18.0
vor_facet.inputs["Randomness"].default_value = 0.88
nt.links.new(mix_warp.outputs["Result"], vor_facet.inputs["Vector"])

vor_crack = nt.nodes.new("ShaderNodeTexVoronoi")
vor_crack.feature = 'DISTANCE_TO_EDGE'
vor_crack.inputs["Scale"].default_value = 14.0
vor_crack.inputs["Randomness"].default_value = 0.90
nt.links.new(mix_warp.outputs["Result"], vor_crack.inputs["Vector"])

n_macro = nt.nodes.new("ShaderNodeTexNoise")
n_macro.inputs["Scale"].default_value = 5.0
n_macro.inputs["Detail"].default_value = 12.0
n_macro.inputs["Roughness"].default_value = 0.72
n_macro.inputs["Distortion"].default_value = 0.40
nt.links.new(tex_coord.outputs["Object"], n_macro.inputs["Vector"])

n_grit = nt.nodes.new("ShaderNodeTexNoise")
n_grit.inputs["Scale"].default_value = 85.0
n_grit.inputs["Detail"].default_value = 14.0
n_grit.inputs["Roughness"].default_value = 0.88
nt.links.new(tex_coord.outputs["Object"], n_grit.inputs["Vector"])

map_strata = nt.nodes.new("ShaderNodeMapping")
map_strata.inputs["Scale"].default_value = (2.2, 2.2, 14.0)
nt.links.new(tex_coord.outputs["Object"], map_strata.inputs["Vector"])
n_strata = nt.nodes.new("ShaderNodeTexNoise")
n_strata.inputs["Scale"].default_value = 4.5
n_strata.inputs["Detail"].default_value = 10.0
n_strata.inputs["Roughness"].default_value = 0.72
nt.links.new(map_strata.outputs["Vector"], n_strata.inputs["Vector"])

ramp_base = nt.nodes.new("ShaderNodeValToRGB")
ramp_base.color_ramp.elements[0].position = 0.24
ramp_base.color_ramp.elements[0].color = (0.016, 0.014, 0.013, 1.0)
e1 = ramp_base.color_ramp.elements.new(0.54)
e1.color = (0.062, 0.052, 0.043, 1.0)
ramp_base.color_ramp.elements[1].position = 0.86
ramp_base.color_ramp.elements[1].color = (0.125, 0.112, 0.098, 1.0)
nt.links.new(n_macro.outputs["Fac"], ramp_base.inputs["Fac"])

mix_rust = nt.nodes.new("ShaderNodeMix")
mix_rust.data_type = 'RGBA'
mix_rust.inputs["B"].default_value = (0.115, 0.068, 0.038, 1.0)
mr_rust = make_map_range(vor_facet.outputs["Distance"], 0.45, 0.82, 0.0, 0.48)
nt.links.new(mr_rust, mix_rust.inputs["Factor"])
nt.links.new(ramp_base.outputs["Color"], mix_rust.inputs["A"])

sep_nrm = nt.nodes.new("ShaderNodeSeparateXYZ")
nt.links.new(geom.outputs["Normal"], sep_nrm.inputs["Vector"])
z_rim = make_map_range(sep_xyz.outputs["Z"], 0.36, 0.50, 0.0, 0.72)
up_nrm = make_map_range(sep_nrm.outputs["Z"], 0.65, 0.95, 0.0, 1.0)
crest_f = nt.nodes.new("ShaderNodeMath")
crest_f.operation = 'MULTIPLY'
nt.links.new(z_rim, crest_f.inputs[0])
nt.links.new(up_nrm, crest_f.inputs[1])

mix_crest = nt.nodes.new("ShaderNodeMix")
mix_crest.data_type = 'RGBA'
mix_crest.inputs["B"].default_value = (0.21, 0.23, 0.24, 1.0)
nt.links.new(crest_f.outputs["Value"], mix_crest.inputs["Factor"])
nt.links.new(mix_rust.outputs["Result"], mix_crest.inputs["A"])

pt_ramp = nt.nodes.new("ShaderNodeValToRGB")
pt_ramp.color_ramp.elements[0].position = 0.512
pt_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
pt_ramp.color_ramp.elements[1].position = 0.60
pt_ramp.color_ramp.elements[1].color = (0.75, 0.75, 0.75, 1.0)
nt.links.new(geom.outputs["Pointiness"], pt_ramp.inputs["Fac"])

mix_edge = nt.nodes.new("ShaderNodeMix")
mix_edge.data_type = 'RGBA'
mix_edge.inputs["B"].default_value = (0.21, 0.20, 0.185, 1.0)
nt.links.new(pt_ramp.outputs["Color"], mix_edge.inputs["Factor"])
nt.links.new(mix_crest.outputs["Result"], mix_edge.inputs["A"])

crack_ramp = nt.nodes.new("ShaderNodeValToRGB")
crack_ramp.color_ramp.elements[0].position = 0.0
crack_ramp.color_ramp.elements[0].color = (0.22, 0.22, 0.22, 1.0)
crack_ramp.color_ramp.elements[1].position = 0.055
crack_ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
nt.links.new(vor_crack.outputs["Distance"], crack_ramp.inputs["Fac"])

mix_mc = nt.nodes.new("ShaderNodeMix")
mix_mc.data_type = 'RGBA'
mix_mc.blend_type = 'MULTIPLY'
mix_mc.inputs["Factor"].default_value = 0.75
nt.links.new(mix_edge.outputs["Result"], mix_mc.inputs["A"])
nt.links.new(crack_ramp.outputs["Color"], mix_mc.inputs["B"])

mix_grit = nt.nodes.new("ShaderNodeMix")
mix_grit.data_type = 'RGBA'
mix_grit.blend_type = 'MULTIPLY'
mix_grit.inputs["Factor"].default_value = 0.42
nt.links.new(mix_mc.outputs["Result"], mix_grit.inputs["A"])
nt.links.new(n_grit.outputs["Color"], mix_grit.inputs["B"])

nt.links.new(mix_grit.outputs["Result"], bsdf.inputs["Base Color"])

mr_rough = make_map_range(vor_facet.outputs["Distance"], 0.15, 0.85, 0.54, 0.90)
nt.links.new(mr_rough, bsdf.inputs["Roughness"])
bsdf.inputs["Metallic"].default_value = 0.07

z_em_mask = make_map_range(sep_xyz.outputs["Z"], 0.36, 0.52, 1.0, 0.15)
mul_x2 = nt.nodes.new("ShaderNodeMath"); mul_x2.operation = 'MULTIPLY'
nt.links.new(sep_xyz.outputs["X"], mul_x2.inputs[0]); nt.links.new(sep_xyz.outputs["X"], mul_x2.inputs[1])
mul_y2 = nt.nodes.new("ShaderNodeMath"); mul_y2.operation = 'MULTIPLY'
nt.links.new(sep_xyz.outputs["Y"], mul_y2.inputs[0]); nt.links.new(sep_xyz.outputs["Y"], mul_y2.inputs[1])
add_r2 = nt.nodes.new("ShaderNodeMath"); add_r2.operation = 'ADD'
nt.links.new(mul_x2.outputs["Value"], add_r2.inputs[0]); nt.links.new(mul_y2.outputs["Value"], add_r2.inputs[1])
pit_mask = make_map_range(add_r2.outputs["Value"], 0.09, 0.21, 1.0, 0.0)
em_mask = nt.nodes.new("ShaderNodeMath"); em_mask.operation = 'MAXIMUM'
nt.links.new(z_em_mask, em_mask.inputs[0]); nt.links.new(pit_mask, em_mask.inputs[1])

mix_em = nt.nodes.new("ShaderNodeMix")
mix_em.data_type = 'RGBA'
mix_em.inputs["A"].default_value = (0.0, 0.0, 0.0, 1.0)
nt.links.new(em_mask.outputs["Value"], mix_em.inputs["Factor"])
nt.links.new(fis_tex.outputs["Color"], mix_em.inputs["B"])

nt.links.new(mix_em.outputs["Result"], bsdf.inputs["Emission Color"])
bsdf.inputs["Emission Strength"].default_value = 1.0

bump0 = nt.nodes.new("ShaderNodeBump")
bump0.inputs["Strength"].default_value = 0.85
bump0.inputs["Distance"].default_value = 0.020
nt.links.new(crack_ramp.outputs["Color"], bump0.inputs["Height"])

bump1 = nt.nodes.new("ShaderNodeBump")
bump1.inputs["Strength"].default_value = 0.78
bump1.inputs["Distance"].default_value = 0.018
nt.links.new(vor_facet.outputs["Distance"], bump1.inputs["Height"])
nt.links.new(bump0.outputs["Normal"], bump1.inputs["Normal"])

bump2 = nt.nodes.new("ShaderNodeBump")
bump2.inputs["Strength"].default_value = 0.65
bump2.inputs["Distance"].default_value = 0.014
nt.links.new(n_strata.outputs["Fac"], bump2.inputs["Height"])
nt.links.new(bump1.outputs["Normal"], bump2.inputs["Normal"])

bump3 = nt.nodes.new("ShaderNodeBump")
bump3.inputs["Strength"].default_value = 0.55
bump3.inputs["Distance"].default_value = 0.006
nt.links.new(n_grit.outputs["Fac"], bump3.inputs["Height"])
nt.links.new(bump2.outputs["Normal"], bump3.inputs["Normal"])

nt.links.new(bump3.outputs["Normal"], bsdf.inputs["Normal"])
rock_obj.data.materials.append(rock_mat)

# -------------------------------------------------------------------------
# 4. UV Unwrap & 2K Cycles PBR Bake (EMIT trick + AO + Tangent Normal)
# -------------------------------------------------------------------------
bpy.ops.object.select_all(action='DESELECT')
rock_obj.select_set(True)
bpy.context.view_layer.objects.active = rock_obj
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.005, area_weight=0.0, correct_aspect=True, scale_to_bounds=True)
bpy.ops.object.mode_set(mode='OBJECT')

def bake_channel(channel_name, out_path, colorspace='sRGB'):
    img = bpy.data.images.new(f"bake_{channel_name}", width=TEX_SIZE, height=TEX_SIZE, alpha=False)
    img.colorspace_settings.name = colorspace
    img.filepath_raw = out_path
    img.file_format = 'PNG'

    orig_links, temp_nodes = [], []
    mat = rock_mat
    nt_b = mat.node_tree
    out_node = next(n for n in nt_b.nodes if n.type == 'OUTPUT_MATERIAL')
    bsdf_n = next(n for n in nt_b.nodes if n.type == 'BSDF_PRINCIPLED')
    img_node = nt_b.nodes.new("ShaderNodeTexImage")
    img_node.image = img
    for n in nt_b.nodes: n.select = False
    img_node.select = True
    nt_b.nodes.active = img_node
    temp_nodes.append((nt_b, img_node))

    if channel_name not in ('NORMAL', 'AO'):
        old_link = out_node.inputs["Surface"].links[0] if out_node.inputs["Surface"].links else None
        if old_link:
            orig_links.append((nt_b, old_link.from_socket, out_node.inputs["Surface"]))
            nt_b.links.remove(old_link)
        em = nt_b.nodes.new("ShaderNodeEmission")
        temp_nodes.append((nt_b, em))
        if channel_name == 'ALBEDO':
            inp = bsdf_n.inputs["Base Color"]
            if inp.is_linked: nt_b.links.new(inp.links[0].from_socket, em.inputs["Color"])
            else: em.inputs["Color"].default_value = inp.default_value
        elif channel_name == 'ROUGH':
            inp = bsdf_n.inputs["Roughness"]
            if inp.is_linked: nt_b.links.new(inp.links[0].from_socket, em.inputs["Color"])
            else:
                v = inp.default_value; em.inputs["Color"].default_value = (v, v, v, 1.0)
        elif channel_name == 'METAL':
            inp = bsdf_n.inputs["Metallic"]
            if inp.is_linked: nt_b.links.new(inp.links[0].from_socket, em.inputs["Color"])
            else:
                v = inp.default_value; em.inputs["Color"].default_value = (v, v, v, 1.0)
        elif channel_name == 'EMISSIVE':
            inp_c = bsdf_n.inputs["Emission Color"]
            if inp_c.is_linked: nt_b.links.new(inp_c.links[0].from_socket, em.inputs["Color"])
            else: em.inputs["Color"].default_value = inp_c.default_value
        nt_b.links.new(em.outputs["Emission"], out_node.inputs["Surface"])

    bpy.ops.object.select_all(action='DESELECT')
    rock_obj.select_set(True)
    bpy.context.view_layer.objects.active = rock_obj
    scene.render.bake.margin = 4
    scene.render.bake.use_clear = True
    if channel_name == 'NORMAL':
        bpy.ops.object.bake(type='NORMAL', normal_space='TANGENT')
    elif channel_name == 'AO':
        bpy.ops.object.bake(type='AO')
    else:
        bpy.ops.object.bake(type='EMIT')
    img.save()

    for nt_r, n_r in temp_nodes: nt_r.nodes.remove(n_r)
    for nt_r, from_s, to_s in orig_links: nt_r.links.new(from_s, to_s)
    bpy.data.images.remove(img)

for ch, fn, cs in [
    ('ALBEDO', 'albedo.png', 'sRGB'),
    ('AO', 'ao.png', 'Non-Color'),
    ('ROUGH', 'rough.png', 'Non-Color'),
    ('METAL', 'metal.png', 'Non-Color'),
    ('EMISSIVE', 'emissive.png', 'sRGB'),
    ('NORMAL', 'normal.png', 'Non-Color'),
]:
    print(f"Baking {ch} ({TEX_SIZE}px, {SAMPLES} samples)...")
    bake_channel(ch, os.path.join(WORK_DIR, fn), cs)

ao_im = np.array(Image.open(os.path.join(WORK_DIR, "ao.png")).convert("L"))
r_im = np.array(Image.open(os.path.join(WORK_DIR, "rough.png")).convert("L"))
m_im = np.array(Image.open(os.path.join(WORK_DIR, "metal.png")).convert("L"))
ao_adj = np.clip((ao_im.astype(np.float32) / 255.0) ** 1.45 * 245.0 + 10.0, 0, 255).astype(np.uint8)
Image.fromarray(np.stack([ao_adj, r_im, m_im], axis=-1), mode="RGB").save(os.path.join(WORK_DIR, "orm.png"), optimize=True, compress_level=9)

# Save Albedo & Emissive as visually lossless Q92 2K JPEG (keeps 2K GLB crisp & well under 8 MB!)
# Keep Normal & ORM as lossless 2K PNG for zero tangent-space/channel artifacts!
alb_jpg = os.path.join(WORK_DIR, "albedo.jpg")
em_jpg = os.path.join(WORK_DIR, "emissive.jpg")
Image.open(os.path.join(WORK_DIR, "albedo.png")).convert("RGB").save(alb_jpg, "JPEG", quality=92, subsampling=0)
Image.open(os.path.join(WORK_DIR, "emissive.png")).convert("RGB").save(em_jpg, "JPEG", quality=92, subsampling=0)
Image.open(os.path.join(WORK_DIR, "normal.png")).save(os.path.join(WORK_DIR, "normal.png"), optimize=True, compress_level=9)

baked_mat = bpy.data.materials.new("PlasmaFlux_Basalt_PBR")
baked_mat.use_nodes = True
bnt = baked_mat.node_tree
bnt.nodes.clear()
b_out = bnt.nodes.new("ShaderNodeOutputMaterial")
b_bsdf = bnt.nodes.new("ShaderNodeBsdfPrincipled")
bnt.links.new(b_bsdf.outputs["BSDF"], b_out.inputs["Surface"])

def add_tex(nt_target, path, colorspace):
    n = nt_target.nodes.new("ShaderNodeTexImage")
    im = bpy.data.images.load(path)
    im.colorspace_settings.name = colorspace
    im.pack()
    n.image = im
    return n

t_alb = add_tex(bnt, alb_jpg, 'sRGB')
t_orm = add_tex(bnt, os.path.join(WORK_DIR, "orm.png"), 'Non-Color')
t_em  = add_tex(bnt, em_jpg, 'sRGB')
t_nrm = add_tex(bnt, os.path.join(WORK_DIR, "normal.png"), 'Non-Color')

bnt.links.new(t_alb.outputs["Color"], b_bsdf.inputs["Base Color"])
sep = bnt.nodes.new("ShaderNodeSeparateColor")
bnt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
bnt.links.new(sep.outputs["Green"], b_bsdf.inputs["Roughness"])
bnt.links.new(sep.outputs["Blue"], b_bsdf.inputs["Metallic"])

gltf_grp = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
gltf_grp.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
gltf_node = bnt.nodes.new("ShaderNodeGroup")
gltf_node.node_tree = gltf_grp
bnt.links.new(sep.outputs["Red"], gltf_node.inputs["Occlusion"])

bnt.links.new(t_em.outputs["Color"], b_bsdf.inputs["Emission Color"])
b_bsdf.inputs["Emission Strength"].default_value = 2.40

nrm_map = bnt.nodes.new("ShaderNodeNormalMap")
nrm_map.inputs["Strength"].default_value = 1.0
bnt.links.new(t_nrm.outputs["Color"], nrm_map.inputs["Color"])
bnt.links.new(nrm_map.outputs["Normal"], b_bsdf.inputs["Normal"])

rock_obj.data.materials.clear()
rock_obj.data.materials.append(baked_mat)

# -------------------------------------------------------------------------
# 5. Sleek Curling Translucent Cyan Smoke Plume & Pinpoint Sparks
# -------------------------------------------------------------------------
def fbm_2d(u, v, seed=0):
    out = np.zeros(np.broadcast_shapes(u.shape, v.shape), dtype=np.float32)
    amp = 0.5
    freq = 1.0
    for oct_i in range(4):
        uu = u * freq + seed * 3.17 + oct_i * 1.9
        vv = v * freq + seed * 5.41 + oct_i * 2.7
        val = (
            np.sin(uu * 6.2831 + np.cos(vv * 5.1 + oct_i)) * 0.5
            + np.cos(vv * 6.2831 - np.sin(uu * 4.7 - oct_i)) * 0.5
        ) * 0.5 + 0.5
        out += val * amp
        freq *= 1.95
        amp *= 0.48
    return out

def generate_sleek_plume_texture(path, seed=1, is_core=True):
    W, H = 384, 768
    y = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
    h_frac = 1.0 - y  # 0 = crater floor, 1 = plume tip (Y = 1.0301)

    # Graceful curling S-curve centerline matching concept art's delicate rising smoke!
    cx = 0.50 + 0.13 * np.sin(h_frac * 6.6 + seed * 1.1) * (h_frac ** 0.55)
    half_w = (0.31 if is_core else 0.30) * (1.0 - 0.14 * h_frac)
    dx = (x - cx) / np.maximum(0.06, half_w)

    # Smooth lower-frequency curling filaments (sleek wispy smoke curls, not fuzzy static noise!)
    wx = x * 1.5 + 0.46 * fbm_2d(x * 1.3, y * 2.2, seed + 10)
    wy = y * 2.4 + 0.38 * fbm_2d(x * 1.6, y * 1.8, seed + 20)
    w1 = fbm_2d(wx, wy, seed)
    w2 = fbm_2d(wx * 1.7 + 0.6, wy * 1.8 - 0.4, seed + 33)

    fil1 = (1.0 - np.abs(w1 * 2.0 - 1.0)) ** 4.4
    fil2 = (1.0 - np.abs(w2 * 2.0 - 1.0)) ** 3.8
    wisps = np.clip(fil1 * 0.95 + fil2 * 0.42, 0.0, 1.0)

    rad_env = np.exp(-(dx * dx) * 2.3)
    edge_x = np.clip(np.minimum(x, 1.0 - x) / 0.14, 0.0, 1.0)
    edge_top = np.clip((1.0 - h_frac) / 0.10, 0.0, 1.0) ** 1.15
    edge_bot = np.clip(h_frac / 0.06, 0.0, 1.0)

    if is_core:
        base_flame = np.exp(-((h_frac / 0.20) ** 2)) * 0.58
        upper_wisps = wisps * (0.40 * (1.0 - 0.10 * h_frac))
        alpha = (upper_wisps + base_flame * (0.18 + 0.82 * wisps)) * rad_env * edge_x * edge_top * edge_bot
    else:
        alpha = (wisps * 0.34 * (1.0 - 0.08 * h_frac)) * rad_env * edge_x * edge_top * edge_bot
    alpha = np.clip(alpha, 0.0, 0.58)

    hot = np.clip(np.exp(-((h_frac / 0.16) ** 2)) * rad_env * 1.15, 0.0, 1.0) if is_core else np.zeros_like(alpha)
    R = np.clip(0.14 + 0.82 * hot, 0.0, 1.0)
    G = np.clip(0.74 + 0.26 * hot, 0.0, 1.0)
    B = np.clip(0.95 + 0.05 * hot, 0.0, 1.0)

    rgba = np.stack([R, G, B, alpha], axis=-1)
    Image.fromarray((rgba * 255).astype(np.uint8), mode="RGBA").save(path, optimize=True, compress_level=9)

plume_tex1 = os.path.join(WORK_DIR, "plume_core.png")
plume_tex2 = os.path.join(WORK_DIR, "plume_wisp.png")
generate_sleek_plume_texture(plume_tex1, seed=7, is_core=True)
generate_sleek_plume_texture(plume_tex2, seed=23, is_core=False)

def make_plume_material(name, tex_path, em_strength=1.05):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.blend_method = 'BLEND'
    nt_p = mat.node_tree
    nt_p.nodes.clear()
    out = nt_p.nodes.new("ShaderNodeOutputMaterial")
    bsdf_p = nt_p.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf_p.inputs["Roughness"].default_value = 1.0
    bsdf_p.inputs["Metallic"].default_value = 0.0
    bsdf_p.inputs["Specular IOR Level"].default_value = 0.0
    nt_p.links.new(bsdf_p.outputs["BSDF"], out.inputs["Surface"])

    tex = add_tex(nt_p, tex_path, 'sRGB')
    nt_p.links.new(tex.outputs["Color"], bsdf_p.inputs["Base Color"])
    nt_p.links.new(tex.outputs["Color"], bsdf_p.inputs["Emission Color"])
    bsdf_p.inputs["Emission Strength"].default_value = em_strength
    nt_p.links.new(tex.outputs["Alpha"], bsdf_p.inputs["Alpha"])
    return mat

mat_plume_1 = make_plume_material("PlasmaPlume_Core", plume_tex1, em_strength=1.15)
mat_plume_2 = make_plume_material("PlasmaPlume_Wisp", plume_tex2, em_strength=0.98)

def create_plume_ribbon(name, mat, z0, z1, width, az_rad, curve_amp, curve_phase, twist_rad):
    bm = bmesh.new()
    segs_v = 20
    segs_u = 6
    uv_layer = bm.loops.layers.uv.new("UVMap")
    grid = []
    for iv in range(segs_v + 1):
        vf = iv / segs_v
        z = z0 + (z1 - z0) * vf
        sway = curve_amp * math.sin(vf * 5.2 + curve_phase) * (vf ** 0.7)
        ang = az_rad + twist_rad * vf
        ca, sa = math.cos(ang), math.sin(ang)
        row = []
        for iu in range(segs_u + 1):
            uf = iu / segs_u
            local_x = (uf - 0.5) * width
            local_y = sway + 0.04 * math.sin(uf * math.pi)
            wx = local_x * ca - local_y * sa
            wy = local_x * sa + local_y * ca
            row.append(bm.verts.new((wx, wy, z)))
        grid.append(row)
    for iv in range(segs_v):
        for iu in range(segs_u):
            bm.faces.new((grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]))
    bm.faces.ensure_lookup_table()
    for iv in range(segs_v):
        for iu in range(segs_u):
            f = bm.faces[iv * segs_u + iu]
            uvs = [
                (iu / segs_u, iv / segs_v),
                ((iu + 1) / segs_u, iv / segs_v),
                ((iu + 1) / segs_u, (iv + 1) / segs_v),
                (iu / segs_u, (iv + 1) / segs_v),
            ]
            for loop, uv in zip(f.loops, uvs):
                loop[uv_layer].uv = uv

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    for p in mesh.polygons:
        p.use_smooth = True
    return obj

plume_objs = []
ribbon_specs = [
    ("Plume_A", mat_plume_1, 0.06, 1.0301, 0.62, math.radians(8),   0.06, 0.3,  0.50),
    ("Plume_B", mat_plume_1, 0.06, 1.022,  0.58, math.radians(68),  0.05, 1.6, -0.45),
    ("Plume_C", mat_plume_2, 0.14, 1.029,  0.66, math.radians(128), 0.07, 2.9,  0.55),
    ("Plume_D", mat_plume_2, 0.14, 1.012,  0.62, math.radians(38),  0.06, 1.0, -0.55),
]
for spec in ribbon_specs:
    plume_objs.append(create_plume_ribbon(*spec))

# Subtle pinpoint floating plasma sparks
mat_spark = bpy.data.materials.new("PlasmaSparks")
mat_spark.use_nodes = True
snt = mat_spark.node_tree
sbsdf = next(n for n in snt.nodes if n.type == 'BSDF_PRINCIPLED')
sbsdf.inputs["Base Color"].default_value = (0.55, 0.90, 1.0, 1.0)
sbsdf.inputs["Emission Color"].default_value = (0.45, 0.88, 1.0, 1.0)
sbsdf.inputs["Emission Strength"].default_value = 1.60
sbsdf.inputs["Roughness"].default_value = 0.2

bm_sp = bmesh.new()
rng_sp = random.Random(77)
for i in range(44):
    ang = rng_sp.uniform(0, 2.0 * math.pi)
    z_sp = rng_sp.uniform(0.42, 0.99)
    r_sp = rng_sp.uniform(0.08, 0.34) * (1.0 - 0.15 * (z_sp - 0.42))
    rad = rng_sp.uniform(0.0018, 0.0030)
    mat_t = Matrix.Translation((r_sp * math.cos(ang), r_sp * math.sin(ang), z_sp))
    bmesh.ops.create_icosphere(bm_sp, subdivisions=1, radius=rad, matrix=mat_t)
sp_mesh = bpy.data.meshes.new("PlasmaSparksMesh")
bm_sp.to_mesh(sp_mesh)
bm_sp.free()
sparks_obj = bpy.data.objects.new("PlasmaSparks", sp_mesh)
scene.collection.objects.link(sparks_obj)
sparks_obj.data.materials.append(mat_spark)

# -------------------------------------------------------------------------
# 6. Parent under root node 'resource_plasma_flux' & Export GLB
# -------------------------------------------------------------------------
root = bpy.data.objects.new("resource_plasma_flux", None)
scene.collection.objects.link(root)
for o in [rock_obj, sparks_obj] + plume_objs:
    o.parent = root

bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format='GLB',
    export_texcoords=True,
    export_normals=True,
    export_materials='EXPORT',
    export_image_format='AUTO',
    export_yup=True,
)

fsize = os.path.getsize(OUT_GLB)
with open(OUT_GLB, "rb") as f:
    magic, ver, hdr_len = struct.unpack("<III", f.read(12))
assert magic == 0x46546C67 and hdr_len == fsize, f"GLB header mismatch: {hdr_len} vs {fsize}"
assert fsize <= 8 * 1024 * 1024, f"GLB exceeds 8 MB limit: {fsize:,} bytes"
print(f"EXPORTED OK: {OUT_GLB} ({fsize:,} bytes = {fsize/(1024*1024):.2f} MB, header verified)")
