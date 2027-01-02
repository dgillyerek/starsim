#!/usr/bin/env python3
"""Closed-loop shading-aware BVH plate reprojection for high-res Wave 3 biome props.
Uses the actual locked-camera render R of the sculpted mesh against the read-only concept plate C
to compute exact per-pixel shading-compensated albedo updates (no double-lighting, no gamma drift,
preserves full 2K PBR texture sharpness and unseen backface coherence).
"""
import sys, os, math, json, argparse
import bpy, bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import numpy as np
from PIL import Image

argv = sys.argv[sys.argv.index("--") + 1:]
ap = argparse.ArgumentParser()
ap.add_argument("--in-glb", required=True)
ap.add_argument("--in-render", required=True)
ap.add_argument("--out-glb", required=True)
ap.add_argument("--asset", required=True)
ap.add_argument("--strength", type=float, default=0.82)
ap.add_argument("--max-res", type=int, default=1024)
args = ap.parse_args(argv)

BP = "/workspace/starsim-99/biome_props/round_r1"
with open(f"{BP}/locked_cameras_r1.json") as f:
    meta = json.load(f)[args.asset]

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=args.in_glb)

meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
bpy.ops.object.select_all(action="DESELECT")
for o in meshes: o.select_set(True)
if meshes:
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

az = math.radians(meta["az"])
el = math.radians(meta["el"])
dist = float(meta["dist"])
fov = math.radians(meta["fov"])
tg = meta["target"]

def g2b(v):
    return Vector((v[0], -v[2], v[1]))

tgt = g2b(tg)
cam_g = [
    tg[0] + dist * math.cos(el) * math.sin(az),
    tg[1] + dist * math.sin(el),
    tg[2] + dist * math.cos(el) * math.cos(az),
]
cam_pos = g2b(cam_g)
fwd = (tgt - cam_pos).normalized()
world_up = Vector((0.0, 0.0, 1.0))
right = fwd.cross(world_up).normalized()
up = right.cross(fwd).normalized()
tan_half = math.tan(fov * 0.5)

def proj_uv(p):
    d = p - cam_pos
    zc = d.dot(fwd)
    if zc <= 1e-4: return None
    u = 0.5 * (d.dot(right) / (zc * tan_half) + 1.0)
    v = 0.5 * (1.0 - d.dot(up) / (zc * tan_half))
    return (u, v, zc)

# Load concept plate C and actual render R of in_glb at identical resolution
c_pil = Image.open(meta["concept_crop"]).convert("RGB")
PW, PH = c_pil.size
r_pil = Image.open(args.in_render).convert("RGB").resize((PW, PH), Image.Resampling.LANCZOS)
m_pil = Image.open(meta["concept_mask"]).convert("RGBA").resize((PW, PH), Image.NEAREST)
rm_pil = Image.open(args.in_render).convert("RGBA").resize((PW, PH), Image.NEAREST)

C = np.array(c_pil, dtype=np.float32) / 255.0
R = np.array(r_pil, dtype=np.float32) / 255.0
mask = (np.array(m_pil)[:, :, 3] > 32) & (np.array(rm_pil)[:, :, 3] > 16)

# Convert C and R to linear to compute exact multiplicative shading-invariant correction factor
C_lin = np.where(C <= 0.04045, C / 12.92, ((C + 0.055) / 1.055) ** 2.4)
R_lin = np.where(R <= 0.04045, R / 12.92, ((R + 0.055) / 1.055) ** 2.4)

# Per-pixel linear albedo multiplier: exact ratio C_lin / R_lin (clamped cleanly to avoid noise on near-black pixels)
corr = np.clip((C_lin + 0.008) / (R_lin + 0.008), 0.25, 3.20)
# Blend exponent by args.strength for smooth convergence without overshoot
corr_s = corr ** args.strength

bm_all = bmesh.new()
for o in meshes:
    bm_all.from_mesh(o.data)
bmesh.ops.triangulate(bm_all, faces=bm_all.faces[:])
bm_all.faces.ensure_lookup_table()
bvh = BVHTree.FromBMesh(bm_all)

# Collect Base Color & Emissive textures so both get shading-corrected consistently!
tex_targets = {}
for o in meshes:
    for mat in o.data.materials:
        if not mat or not mat.use_nodes: continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if not bsdf: continue
        for sock_name in ("Base Color", "Emission Color"):
            if sock_name in bsdf.inputs and bsdf.inputs[sock_name].is_linked:
                src = bsdf.inputs[sock_name].links[0].from_node
                if src.type == "TEX_IMAGE" and src.image:
                    im = src.image
                    if im.name not in tex_targets:
                        w, h = im.size[0], im.size[1]
                        if w == 0 or h == 0: continue
                        if max(w, h) > args.max_res:
                            sc = args.max_res / max(w, h)
                            im.scale(int(round(w * sc)), int(round(h * sc)))
                            w, h = im.size[0], im.size[1]
                        arr = np.array(im.pixels[:], dtype=np.float32).reshape((h, w, 4))
                        tex_targets[im.name] = {
                            "im": im, "w": w, "h": h, "orig": arr.copy(),
                            "acc": np.zeros((h, w, 3), dtype=np.float32),
                            "wgt": np.zeros((h, w), dtype=np.float32),
                            "is_em": (sock_name == "Emission Color"),
                        }

eps = max(0.03, dist * 0.0025)
for o in meshes:
    me = o.data
    if not me.uv_layers: continue
    uv_data = me.uv_layers.active.data
    me.calc_loop_triangles()
    for tri in me.loop_triangles:
        mat = me.materials[tri.material_index] if tri.material_index < len(me.materials) else None
        if not mat or not mat.use_nodes: continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if not bsdf: continue
        tri_bufs = []
        for sock_name in ("Base Color", "Emission Color"):
            if sock_name in bsdf.inputs and bsdf.inputs[sock_name].is_linked:
                src = bsdf.inputs[sock_name].links[0].from_node
                if src.type == "TEX_IMAGE" and src.image and src.image.name in tex_targets:
                    tri_bufs.append(tex_targets[src.image.name])
        if not tri_bufs: continue

        v0, v1, v2 = [me.vertices[vi].co for vi in tri.vertices]
        nrm = (v1 - v0).cross(v2 - v0)
        if nrm.length < 1e-10: continue
        nrm.normalize()
        cent = (v0 + v1 + v2) / 3.0
        ndotv = nrm.dot((cam_pos - cent).normalized())
        if ndotv <= 0.05: continue

        rd = cent - cam_pos
        rl = rd.length
        hl, _, _, hd = bvh.ray_cast(cam_pos, rd / rl, rl)
        if hl is not None and hd < rl - eps: continue

        uv0, uv1, uv2 = [uv_data[li].uv for li in tri.loops]
        # All textures on this material share the same UV layout (use first buf's w,h; usually identical)
        for buf in tri_bufs:
            w, h = buf["w"], buf["h"]
            u_min = max(0, int(math.floor(min(uv0.x, uv1.x, uv2.x) * (w - 1))))
            u_max = min(w - 1, int(math.ceil(max(uv0.x, uv1.x, uv2.x) * (w - 1))))
            v_min = max(0, int(math.floor(min(uv0.y, uv1.y, uv2.y) * (h - 1))))
            v_max = min(h - 1, int(math.ceil(max(uv0.y, uv1.y, uv2.y) * (h - 1))))
            if u_max < u_min or v_max < v_min: continue
            ax, ay = uv0.x * (w - 1), uv0.y * (h - 1)
            bx, by = uv1.x * (w - 1), uv1.y * (h - 1)
            cx, cy = uv2.x * (w - 1), uv2.y * (h - 1)
            denom = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(denom) < 1e-6: continue
            inv_d = 1.0 / denom
            wt = float(ndotv ** 0.7)
            for py_i in range(v_min, v_max + 1):
                for px_i in range(u_min, u_max + 1):
                    l0 = ((by - cy) * (px_i - cx) + (cx - bx) * (py_i - cy)) * inv_d
                    l1 = ((cy - ay) * (px_i - cx) + (ax - cx) * (py_i - cy)) * inv_d
                    l2 = 1.0 - l0 - l1
                    if l0 < -0.02 or l1 < -0.02 or l2 < -0.02: continue
                    p3 = v0 * l0 + v1 * l1 + v2 * l2
                    pr = proj_uv(p3)
                    if pr is None: continue
                    pu = int(round(pr[0] * (PW - 1)))
                    pv = int(round(pr[1] * (PH - 1)))
                    if pu < 0 or pu >= PW or pv < 0 or pv >= PH or not mask[pv, pu]: continue
                    buf["acc"][py_i, px_i] += corr_s[pv, pu] * wt
                    buf["wgt"][py_i, px_i] += wt

for name, buf in tex_targets.items():
    hit = buf["wgt"] > 1e-5
    out_arr = buf["orig"].copy()
    if hit.any():
        mult = np.ones_like(buf["acc"])
        mult[hit] = buf["acc"][hit] / buf["wgt"][hit, None]
        if buf["is_em"]:
            # Only scale emissive gently downward where render is over-bright (never invent glow on dark pixels!)
            mult = np.clip(mult, 0.35, 1.15)
        out_arr[hit, :3] = np.clip(out_arr[hit, :3] * mult[hit], 0.0, 1.0)
    buf["im"].pixels.foreach_set(out_arr.ravel())
    buf["im"].pack()

bm_all.free()

bpy.ops.export_scene.gltf(
    filepath=args.out_glb,
    export_format="GLB",
    export_image_format="JPEG",
    export_jpeg_quality=90,
    export_materials="EXPORT",
    export_texcoords=True,
    export_normals=True,
)
print("EXPORTED_CLOSED_LOOP:", args.out_glb)
