#!/usr/bin/env python3
"""
Closed-loop de-lit BVH reprojection onto BOTH Base Color AND Emission Color for StarSim turrets.
- Preserves full node hierarchy (Base -> TurretYaw -> TurretPitch, etc.) and Idle/Attack animations!
- Builds a single unified world-space BVH across all meshes for exact cross-part occlusion.
- Supports Pass 1 (initial de-lit reprojection) AND Pass 2+ (closed-loop BRDF residual calibration
  comparing the actual Three.js ACESFilmic render vs concept plate!).
- Also calibrates untextured emissive materials (e.g. Bastion's CyanSlit & AntennaBeacon).
"""
import sys, os, json, math
import numpy as np
from PIL import Image
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:]
in_glb       = argv[0]
cfg_json     = argv[1]
concept_png  = argv[2]
render_png   = argv[3]
out_glb      = argv[4]
strength     = float(argv[5]) if len(argv) > 5 else 0.85
emi_gain     = float(argv[6]) if len(argv) > 6 else 0.55
tex_res      = int(argv[7])   if len(argv) > 7 else 1024

cfg = json.load(open(cfg_json))
cam = cfg["camera"]
fov_deg = float(cam["fov"])
az = math.radians(float(cam["azimuthDeg"]))
el = math.radians(float(cam["elevationDeg"]))
dist = float(cam["distance"])
target = np.array(cam["target"], dtype=np.float64)

cam_pos = target + np.array([
    dist * math.cos(el) * math.sin(az),
    dist * math.sin(el),
    dist * math.cos(el) * math.cos(az),
], dtype=np.float64)
fwd = target - cam_pos; fwd /= np.linalg.norm(fwd)
right = np.cross(fwd, np.array([0.0, 1.0, 0.0])); right /= np.linalg.norm(right)
up = np.cross(right, fwd); up /= np.linalg.norm(up)

W, H = 1024, 1024
f_px = (H * 0.5) / math.tan(math.radians(fov_deg) * 0.5)

c_img = np.array(Image.open(concept_png).convert("RGB").resize((W, H), Image.LANCZOS), dtype=np.float32) / 255.0
r_img = np.array(Image.open(render_png).convert("RGB").resize((W, H), Image.LANCZOS), dtype=np.float32) / 255.0

def b2three(v):
    return np.array([v[0], v[2], -v[1]], dtype=np.float64)

def three2b(v):
    return Vector((v[0], -v[2], v[1]))

def sample_bilinear(img, u, v):
    u = np.clip(u, 0.0, W - 1.001)
    v = np.clip(v, 0.0, H - 1.001)
    x0 = int(u); y0 = int(v)
    fx = u - x0; fy = v - y0
    return (
        img[y0, x0]     * (1 - fx) * (1 - fy) +
        img[y0, x0 + 1] * fx       * (1 - fy) +
        img[y0 + 1, x0] * (1 - fx) * fy +
        img[y0 + 1, x0 + 1] * fx   * fy
    )

def dilate_rgb(arr, mask, iters=6):
    out = arr.copy()
    m = mask.copy()
    for _ in range(iters):
        acc = np.zeros_like(out)
        cnt = np.zeros(m.shape, dtype=np.float32)
        for dy, dx in ((-1,0),(1,0),(0,-1),(0,1)):
            ms = np.roll(np.roll(m, dy, axis=0), dx, axis=1)
            as_ = np.roll(np.roll(out, dy, axis=0), dx, axis=1)
            acc += as_ * ms[:, :, None]
            cnt += ms.astype(np.float32)
        fill = (~m) & (cnt > 0)
        if not np.any(fill):
            break
        out[fill] = acc[fill] / cnt[fill, None]
        m[fill] = True
    return out

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_glb)
bpy.context.view_layer.update()

mesh_objs = [o for o in bpy.data.objects if o.type == "MESH"]

# Build unified world-space BVH (in Blender coords)
all_verts = []
all_polys = []
v_off = 0
for obj in mesh_objs:
    me = obj.data
    mw = obj.matrix_world
    for v in me.vertices:
        all_verts.append(mw @ v.co)
    for p in me.polygons:
        if len(p.vertices) == 3:
            all_polys.append((p.vertices[0]+v_off, p.vertices[1]+v_off, p.vertices[2]+v_off))
        else:
            for k in range(1, len(p.vertices)-1):
                all_polys.append((p.vertices[0]+v_off, p.vertices[k]+v_off, p.vertices[k+1]+v_off))
    v_off += len(me.vertices)

bvh = BVHTree.FromPolygons(all_verts, all_polys)
cam_b = three2b(cam_pos)

def get_mat_images(mat):
    alb_img = None
    emi_img = None
    bsdf = None
    if mat.use_nodes and mat.node_tree:
        for n in mat.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED":
                bsdf = n
                break
        if bsdf:
            bc = bsdf.inputs.get("Base Color")
            if bc and bc.is_linked:
                src = bc.links[0].from_node
                if src.type == "TEX_IMAGE" and src.image:
                    alb_img = src.image
                elif src.type == "MIX" or src.type == "MIX_RGB":
                    for inp in src.inputs:
                        if inp.is_linked and inp.links[0].from_node.type == "TEX_IMAGE":
                            alb_img = inp.links[0].from_node.image
                            break
            ec = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
            if ec and ec.is_linked:
                src = ec.links[0].from_node
                if src.type == "TEX_IMAGE" and src.image:
                    emi_img = src.image
    return bsdf, alb_img, emi_img

# Collect texture buffers per Blender Image
img_bufs = {}   # img.name -> dict(orig, acc_rgb, acc_w, is_emi)
untex_acc = {}  # mat.name -> dict(c_sum, r_sum, cnt, bsdf)

for mat in bpy.data.materials:
    bsdf, alb_img, emi_img = get_mat_images(mat)
    if alb_img is not None:
        if alb_img.name not in img_bufs:
            if alb_img.size[0] < tex_res or alb_img.size[1] < tex_res:
                alb_img.scale(tex_res, tex_res)
            tw, th = alb_img.size[0], alb_img.size[1]
            # Blender img.pixels is already in sRGB for sRGB images, bottom-up RGBA
            px = np.array(alb_img.pixels[:], dtype=np.float32).reshape(th, tw, 4)
            img_bufs[alb_img.name] = {
                "img": alb_img, "tw": tw, "th": th, "orig": px.copy(),
                "acc_c": np.zeros((th, tw, 3), dtype=np.float32),
                "acc_r": np.zeros((th, tw, 3), dtype=np.float32),
                "acc_w": np.zeros((th, tw), dtype=np.float32),
                "kind": "albedo",
            }
    elif bsdf is not None:
        untex_acc[mat.name] = {"bsdf": bsdf, "c_sum": np.zeros(3), "r_sum": np.zeros(3), "cnt": 0}

    if emi_img is not None and emi_img.name not in img_bufs:
        if emi_img.size[0] < tex_res or emi_img.size[1] < tex_res:
            emi_img.scale(tex_res, tex_res)
        tw, th = emi_img.size[0], emi_img.size[1]
        px = np.array(emi_img.pixels[:], dtype=np.float32).reshape(th, tw, 4)
        img_bufs[emi_img.name] = {
            "img": emi_img, "tw": tw, "th": th, "orig": px.copy(),
            "acc_c": np.zeros((th, tw, 3), dtype=np.float32),
            "acc_r": np.zeros((th, tw, 3), dtype=np.float32),
            "acc_w": np.zeros((th, tw), dtype=np.float32),
            "kind": "emissive",
        }

# Rasterize UV triangles for every mesh object and accumulate visible (C_rgb, R_rgb) per texel
for obj in mesh_objs:
    me = obj.data
    if not me.uv_layers:
        # Still sample untextured emissive meshes at polygon centers!
        mw = obj.matrix_world
        for poly in me.polygons:
            if poly.material_index >= len(obj.material_slots):
                continue
            mat = obj.material_slots[poly.material_index].material
            if not mat or mat.name not in untex_acc:
                continue
            pw_b = mw @ poly.center
            ray_d = pw_b - cam_b
            ray_len = ray_d.length
            if ray_len < 1e-4:
                continue
            hit, _, _, hit_d = bvh.ray_cast(cam_b, ray_d / ray_len, ray_len)
            if hit is not None and hit_d < ray_len - 0.015:
                continue
            pt = b2three(pw_b)
            rel = pt - cam_pos
            zc = float(np.dot(rel, fwd))
            if zc <= 0.1:
                continue
            u = W * 0.5 + (float(np.dot(rel, right)) / zc) * f_px
            vp = H * 0.5 - (float(np.dot(rel, up)) / zc) * f_px
            if 1 <= u < W - 1 and 1 <= vp < H - 1:
                untex_acc[mat.name]["c_sum"] += sample_bilinear(c_img, u, vp)
                untex_acc[mat.name]["r_sum"] += sample_bilinear(r_img, u, vp)
                untex_acc[mat.name]["cnt"] += 1
        continue

    uv_data = me.uv_layers.active.data
    mw = obj.matrix_world
    mw_n = mw.to_3x3().inverted().transposed()
    me.calc_loop_triangles()

    # Pre-resolve material -> (alb_buf, emi_buf, untex_entry)
    slot_info = []
    for slot in obj.material_slots:
        m = slot.material
        if not m:
            slot_info.append((None, None, None))
            continue
        _, ai, ei = get_mat_images(m)
        slot_info.append((
            img_bufs.get(ai.name) if ai else None,
            img_bufs.get(ei.name) if ei else None,
            untex_acc.get(m.name),
        ))

    for tri in me.loop_triangles:
        if tri.material_index >= len(slot_info):
            continue
        abuf, ebuf, uent = slot_info[tri.material_index]
        if abuf is None and ebuf is None and uent is None:
            continue

        vi = tri.vertices
        li = tri.loops
        p0_b = mw @ me.vertices[vi[0]].co
        p1_b = mw @ me.vertices[vi[1]].co
        p2_b = mw @ me.vertices[vi[2]].co

        # Quick backface & visibility pre-check using triangle centroid
        pc_b = (p0_b + p1_b + p2_b) / 3.0
        n_b = (p1_b - p0_b).cross(p2_b - p0_b)
        if n_b.length < 1e-10:
            continue
        n_b.normalize()
        vdir_b = (cam_b - pc_b).normalized()
        ndv = float(n_b.dot(vdir_b))
        if ndv <= 0.02:
            continue

        if uent is not None and abuf is None and ebuf is None:
            ray_d = pc_b - cam_b
            ray_len = ray_d.length
            hit, _, _, hit_d = bvh.ray_cast(cam_b, ray_d / ray_len, ray_len)
            if hit is None or hit_d >= ray_len - 0.015:
                pt = b2three(pc_b)
                rel = pt - cam_pos
                zc = float(np.dot(rel, fwd))
                if zc > 0.1:
                    u = W * 0.5 + (float(np.dot(rel, right)) / zc) * f_px
                    vp = H * 0.5 - (float(np.dot(rel, up)) / zc) * f_px
                    if 1 <= u < W - 1 and 1 <= vp < H - 1:
                        uent["c_sum"] += sample_bilinear(c_img, u, vp)
                        uent["r_sum"] += sample_bilinear(r_img, u, vp)
                        uent["cnt"] += 1
            continue

        # Rasterize triangle in UV space of primary buffer
        ref_buf = abuf if abuf is not None else ebuf
        tw, th = ref_buf["tw"], ref_buf["th"]
        uv0 = uv_data[li[0]].uv
        uv1 = uv_data[li[1]].uv
        uv2 = uv_data[li[2]].uv

        x0, y0 = (uv0.x % 1.0) * (tw - 1), (uv0.y % 1.0) * (th - 1)
        x1, y1 = (uv1.x % 1.0) * (tw - 1), (uv1.y % 1.0) * (th - 1)
        x2, y2 = (uv2.x % 1.0) * (tw - 1), (uv2.y % 1.0) * (th - 1)

        # Skip wrapped triangles across UV border
        if max(abs(x0-x1), abs(x1-x2), abs(x0-x2)) > tw * 0.5 or max(abs(y0-y1), abs(y1-y2), abs(y0-y2)) > th * 0.5:
            continue

        min_x = max(0, int(math.floor(min(x0, x1, x2))))
        max_x = min(tw - 1, int(math.ceil(max(x0, x1, x2))))
        min_y = max(0, int(math.floor(min(y0, y1, y2))))
        max_y = min(th - 1, int(math.ceil(max(y0, y1, y2))))

        denom = (y1 - y2)*(x0 - x2) + (x2 - x1)*(y0 - y2)
        if abs(denom) < 1e-6:
            continue
        inv_d = 1.0 / denom

        # Smooth facing weight
        w_face = min(1.0, max(0.0, (ndv - 0.04) / 0.35))
        if w_face <= 0.0:
            continue

        # For small triangles (<= 6 px), check occlusion once at centroid; for larger, per-texel
        area_px = (max_x - min_x + 1) * (max_y - min_y + 1)
        check_per_texel = (area_px > 9)
        if not check_per_texel:
            ray_d = pc_b - cam_b
            ray_len = ray_d.length
            hit, _, _, hit_d = bvh.ray_cast(cam_b, ray_d / ray_len, ray_len)
            if hit is not None and hit_d < ray_len - 0.012:
                continue

        for py in range(min_y, max_y + 1):
            for px_i in range(min_x, max_x + 1):
                b0 = ((y1 - y2)*(px_i - x2) + (x2 - x1)*(py - y2)) * inv_d
                b1 = ((y2 - y0)*(px_i - x2) + (x0 - x2)*(py - y2)) * inv_d
                b2 = 1.0 - b0 - b1
                if b0 < -0.02 or b1 < -0.02 or b2 < -0.02:
                    continue
                pw_b = p0_b * b0 + p1_b * b1 + p2_b * b2
                if check_per_texel:
                    ray_d = pw_b - cam_b
                    ray_len = ray_d.length
                    hit, _, _, hit_d = bvh.ray_cast(cam_b, ray_d / ray_len, ray_len)
                    if hit is not None and hit_d < ray_len - 0.012:
                        continue
                pt = b2three(pw_b)
                rel = pt - cam_pos
                zc = float(np.dot(rel, fwd))
                if zc <= 0.1:
                    continue
                u = W * 0.5 + (float(np.dot(rel, right)) / zc) * f_px
                vp = H * 0.5 - (float(np.dot(rel, up)) / zc) * f_px
                if u < 1 or u >= W - 1 or vp < 1 or vp >= H - 1:
                    continue
                c_val = sample_bilinear(c_img, u, vp)
                r_val = sample_bilinear(r_img, u, vp)
                if abuf is not None:
                    abuf["acc_c"][py, px_i] += c_val * w_face
                    abuf["acc_r"][py, px_i] += r_val * w_face
                    abuf["acc_w"][py, px_i] += w_face
                if ebuf is not None:
                    ey = min(ebuf["th"] - 1, int(py * ebuf["th"] / th))
                    ex = min(ebuf["tw"] - 1, int(px_i * ebuf["tw"] / tw))
                    ebuf["acc_c"][ey, ex] += c_val * w_face
                    ebuf["acc_r"][ey, ex] += r_val * w_face
                    ebuf["acc_w"][ey, ex] += w_face

# Apply closed-loop de-lit updates to each texture!
for name, buf in img_bufs.items():
    w = buf["acc_w"]
    hit_m = w > 1e-4
    n_hit = int(hit_m.sum())
    if n_hit == 0:
        print(f"TEX {name} ({buf['kind']}): 0 visible texels, skipped")
        continue

    c_avg = np.zeros((buf["th"], buf["tw"], 3), dtype=np.float32)
    r_avg = np.zeros((buf["th"], buf["tw"], 3), dtype=np.float32)
    c_avg[hit_m] = buf["acc_c"][hit_m] / w[hit_m, None]
    r_avg[hit_m] = buf["acc_r"][hit_m] / w[hit_m, None]
    orig_rgb = buf["orig"][:, :, :3].copy()
    new_rgb = orig_rgb.copy()

    if buf["kind"] == "albedo":
        # Closed-loop de-lit residual:
        #   ratio = (C + 0.03) / (R + 0.03)  -> exact inverse of Three.js ACESFilmic lighting on this surface!
        #   For very dark crushed texels (orig < 0.04 or R < 0.04), blend additive residual so black chrome/blades can recover gold/cyan trims!
        ratio = np.clip((c_avg[hit_m] + 0.035) / (r_avg[hit_m] + 0.035), 0.22, 3.8)
        mult_target = np.clip(orig_rgb[hit_m] * ratio, 0.0, 1.0)
        add_target  = np.clip(orig_rgb[hit_m] + (c_avg[hit_m] - r_avg[hit_m]) * 0.95, 0.0, 1.0)
        # Weight toward additive when orig is very dark so black surfaces can pick up bright trim detail
        dark_w = np.clip((0.12 - orig_rgb[hit_m].max(axis=-1, keepdims=True)) / 0.12, 0.0, 0.75)
        target_rgb = mult_target * (1.0 - dark_w) + add_target * dark_w

        # Smooth confidence blend based on facing weight
        conf = np.clip(w[hit_m], 0.0, 1.0)[:, None] * strength
        new_rgb[hit_m] = np.clip(orig_rgb[hit_m] * (1.0 - conf) + target_rgb * conf, 0.0, 1.0)
        # Dilate 6px into UV gutters so no seam bleeding
        new_rgb = dilate_rgb(new_rgb, hit_m, iters=6)
        # Keep non-hit backfaces harmonized (do NOT overwrite unhit backfaces with dilated far pixels)
        # Only use dilated pixels within 6px of hit_m; actually dilate_rgb already only fills ~hit_m!
        # Wait: keep orig_rgb on pixels that weren't hit AND had non-black orig texture!
        orig_luma = orig_rgb.mean(axis=-1)
        preserve_back = (~hit_m) & (orig_luma > 0.02)
        new_rgb[preserve_back] = orig_rgb[preserve_back]

    elif buf["kind"] == "emissive":
        # Update emissive ONLY where concept is noticeably brighter/more luminous than render
        # or already emissive in orig!
        diff = c_avg[hit_m] - r_avg[hit_m]
        c_luma = 0.299*c_avg[hit_m,0] + 0.587*c_avg[hit_m,1] + 0.114*c_avg[hit_m,2]
        c_sat  = c_avg[hit_m].max(axis=-1) - c_avg[hit_m].min(axis=-1)
        # Emissive gate: either already emissive OR (concept bright/saturated AND brighter than render)
        orig_e = orig_rgb[hit_m]
        is_glow = (orig_e.max(axis=-1) > 0.04) | ((c_luma > 0.38) & (c_sat > 0.14) & (diff.mean(axis=-1) > 0.04)) | ((c_luma > 0.55) & (diff.mean(axis=-1) > 0.08))
        target_e = orig_e.copy()
        target_e[is_glow] = np.clip(orig_e[is_glow] + diff[is_glow] * emi_gain, 0.0, 1.0)
        # Damp over-bright emissive if render is way brighter than concept
        over_e = (orig_e.max(axis=-1) > 0.05) & (diff.mean(axis=-1) < -0.05)
        target_e[over_e] = np.clip(orig_e[over_e] + diff[over_e] * emi_gain, 0.0, 1.0)

        new_rgb[hit_m] = target_e

    out_px = buf["orig"].copy()
    out_px[:, :, :3] = new_rgb
    buf["img"].pixels[:] = out_px.reshape(-1).tolist()
    buf["img"].pack()
    print(f"TEX {name} ({buf['kind']}): updated {n_hit}/{buf['tw']*buf['th']} texels ({100*n_hit/(buf['tw']*buf['th']):.1f}%)")

# Calibrate untextured emissive materials (e.g. VanguardCyanSlitEmissive, VanguardBeaconEmissive)
for mname, info in untex_acc.items():
    if info["cnt"] > 0:
        c_m = info["c_sum"] / info["cnt"]
        r_m = info["r_sum"] / info["cnt"]
        bsdf = info["bsdf"]
        ec = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
        es = bsdf.inputs.get("Emission Strength")
        bc = bsdf.inputs.get("Base Color")
        if ec and not ec.is_linked:
            ec.default_value = (float(c_m[0]), float(c_m[1]), float(c_m[2]), 1.0)
        if bc and not bc.is_linked:
            bc.default_value = (float(c_m[0]), float(c_m[1]), float(c_m[2]), 1.0)
        if es:
            cur_s = float(es.default_value)
            ratio_l = float((c_m.mean() + 0.05) / (r_m.mean() + 0.05))
            es.default_value = float(np.clip(cur_s * ratio_l, 0.35, 3.5))
        print(f"UNTEX {mname}: cnt={info['cnt']} C={c_m.round(3)} R={r_m.round(3)} -> emi_str={es.default_value if es else 'N/A'}")

bpy.ops.export_scene.gltf(
    filepath=out_glb,
    export_format="GLB",
    export_animations=True,
    export_image_format="WEBP",
    export_image_quality=92,
)
print(f"EXPORTED: {out_glb}")
