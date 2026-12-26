import os, sys, math
import numpy as np
from PIL import Image, ImageFilter

ROOT = "/workspace/starsim-all-assets/axiom_weaver"
TEX_IN = f"{ROOT}/work/baseline_tex/tex_0.png"
AO_IN = f"{ROOT}/work/bakes/baked_ao.png"
CURV_IN = f"{ROOT}/work/bakes/baked_curv.png"
POS_IN = f"{ROOT}/work/bakes/baked_pos_1k.npy"
NRM_IN = f"{ROOT}/work/bakes/baked_nrm_1k.npy"
OUT_TEX_DIR = f"{ROOT}/work/pbr_final"
OUT_GLB = sys.argv[-1] if sys.argv[-1].endswith(".glb") else f"{ROOT}/work/../final/axiom_weaver.glb"

os.makedirs(OUT_TEX_DIR, exist_ok=True)


def upsample_vec3(arr_1k, W, H):
    out = np.empty((H, W, 3), dtype=np.float32)
    for c in range(3):
        ch = Image.fromarray(arr_1k[:, :, c], mode="F").resize((W, H), Image.BILINEAR)
        out[:, :, c] = np.array(ch, dtype=np.float32)
    return out


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / max(edge1 - edge0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def build_pbr_textures():
    W = H = 2048
    t0 = np.array(Image.open(TEX_IN).convert("RGB").resize((W, H), Image.LANCZOS), dtype=np.float32) / 255.0
    ao = np.array(Image.open(AO_IN).convert("L").resize((W, H), Image.LANCZOS), dtype=np.float32) / 255.0
    curv = np.array(Image.open(CURV_IN).convert("L").resize((W, H), Image.LANCZOS), dtype=np.float32) / 255.0

    pos = upsample_vec3(np.load(POS_IN).astype(np.float32), W, H)
    px, py, pz = pos[:, :, 0], pos[:, :, 1], pos[:, :, 2]
    r_xy = np.sqrt(px * px + py * py)
    theta = np.arctan2(py, px)

    r, g, b = t0[:, :, 0], t0[:, :, 1], t0[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    # 1. Brass orbital rings mask (warm yellow-gold on outer rings)
    warmth = np.minimum(r - b, (g - b) * 1.45)
    ring_zone = smoothstep(0.45, 0.51, r_xy)
    brass_mask = smoothstep(0.038, 0.105, warmth) * ring_zone

    # 2. Orbital ring cyan channels & ALL circular emitter lenses
    cyan_chroma = np.minimum(b - r, (g - r) * 1.35)
    ring_cyan_channel = smoothstep(0.055, 0.14, cyan_chroma) * smoothstep(0.32, 0.56, b) * ring_zone

    hub_centers = [
        ( 0.462,  0.464, 0.650, 0.043),  # front-bottom-left visible node
        (-0.462, -0.464, 0.650, 0.043),  # opposite back node
        ( 0.545, -0.362, 0.662, 0.043),  # far-left lower node
        (-0.545,  0.362, 0.662, 0.043),  # far-right lower node
    ]
    hub_lens_mask = np.zeros((H, W), dtype=np.float32)
    for hx, hy, hz, hrad in hub_centers:
        d = np.sqrt((px - hx) ** 2 + (py - hy) ** 2 + (pz - hz) ** 2)
        m = (1.0 - smoothstep(hrad * 0.56, hrad * 0.96, d)) * (1.0 - brass_mask) * smoothstep(0.615, 0.645, r_xy)
        hub_lens_mask = np.maximum(hub_lens_mask, m)

    ring_cyan_mask = np.clip(ring_cyan_channel + hub_lens_mask * 1.15, 0.0, 1.0)

    # 3. 4 UPPER PYRAMID DIAMOND CENTER CORES & 4 APEX CYAN VENTS
    abs_x, abs_y = np.abs(px), np.abs(py)
    tang_upper = np.minimum(abs_x, abs_y)
    body_zone = 1.0 - ring_zone

    d_core = tang_upper / 0.039 + np.abs(pz - 1.045) / 0.048
    upper_core_mask = (1.0 - smoothstep(0.64, 0.98, d_core)) * body_zone * smoothstep(0.23, 0.29, r_xy)
    upper_core_hot = (1.0 - smoothstep(0.18, 0.58, d_core)) * body_zone * smoothstep(0.23, 0.29, r_xy)
    upper_core_bezel_dark = smoothstep(0.92, 1.08, d_core) * (1.0 - smoothstep(1.20, 1.44, d_core)) * body_zone * smoothstep(0.23, 0.29, r_xy)

    d_apex = tang_upper / 0.026 + np.abs(pz - 1.372) / 0.035
    upper_apex_mask = (1.0 - smoothstep(0.60, 0.98, d_apex)) * body_zone * smoothstep(0.06, 0.10, r_xy)

    upper_cyan_mask = np.clip(upper_core_mask + upper_apex_mask, 0.0, 1.0)

    # 4. 4 LOWER PYRAMID LUMINOUS ICY-CYAN NANITE WINDOWS
    sin2 = np.abs(np.sin(2.0 * theta))
    win_ang = smoothstep(0.55, 0.72, sin2)
    win_z = smoothstep(0.18, 0.24, pz) * (1.0 - smoothstep(0.68, 0.75, pz))
    lower_nanite_mask = win_ang * win_z * body_zone * smoothstep(0.06, 0.11, r_xy)

    bottom_cyan_mask = smoothstep(0.74, 0.90, sin2) * smoothstep(0.06, 0.10, pz) * (1.0 - smoothstep(0.14, 0.18, pz)) * body_zone

    # --- ORGANIC ISOTROPIC 3D NANITE-SWARM ENERGY PATTERN (no regular scanlines!) ---
    # Domain-warped 3D multi-octave interference for organic lightning/webbing + crystalline nanite cloud
    p1 = pos * 16.0
    warp_x = np.sin(p1[:, :, 1] * 1.3 + p1[:, :, 2] * 1.1) * np.cos(p1[:, :, 0] * 0.9 - p1[:, :, 2] * 1.4)
    warp_y = np.cos(p1[:, :, 0] * 1.2 - p1[:, :, 2] * 1.3) * np.sin(p1[:, :, 1] * 1.1 + p1[:, :, 0] * 0.8)
    warp_z = np.sin(p1[:, :, 0] * 1.4 + p1[:, :, 1] * 1.2) * np.cos(p1[:, :, 2] * 1.0 - p1[:, :, 1] * 0.9)

    wx = p1[:, :, 0] + warp_x * 1.45
    wy = p1[:, :, 1] + warp_y * 1.45
    wz = p1[:, :, 2] + warp_z * 1.45

    f_a = np.sin(wx * 1.9 + wy * 1.5 - wz * 1.3) * np.cos(wx * 1.2 - wy * 2.1 + wz * 1.7)
    f_b = np.sin(wx * 3.7 - wy * 3.1 + wz * 2.9 + f_a * 2.2)
    f_c = np.cos(wx * 7.1 + wy * 6.4 - wz * 5.8 + f_b * 1.5)
    f_d = np.sin(wx * 14.5 - wy * 13.2 + wz * 12.8)

    veins1 = np.clip(1.0 - np.abs(f_b) * 3.8, 0.0, 1.0) ** 1.5
    veins2 = np.clip(1.0 - np.abs(f_c) * 3.4, 0.0, 1.0) ** 1.7
    swarm = (np.clip(0.5 + 0.5 * f_d, 0.0, 1.0) ** 2.6) * (0.45 + 0.55 * np.clip(0.5 + 0.5 * f_a, 0.0, 1.0))

    # Brightest icy-white-cyan core in upper-center of each lower window (matching concept!)
    core_glow = np.exp(-((pz - 0.53) / 0.17) ** 2) * (sin2 ** 1.8)
    edge_depth = smoothstep(0.55, 0.85, sin2) * smoothstep(0.18, 0.32, pz) * (1.0 - smoothstep(0.62, 0.74, pz))

    nanite_energy = np.clip(
        0.18 * edge_depth
        + 0.56 * core_glow
        + 0.40 * veins1
        + 0.26 * veins2
        + 0.36 * swarm,
        0.0,
        1.30,
    )

    any_cyan = np.clip(ring_cyan_mask + upper_cyan_mask + lower_nanite_mask + bottom_cyan_mask, 0.0, 1.0)
    non_metal_mask = np.clip(brass_mask + any_cyan, 0.0, 1.0)
    neutral_zone = np.clip(1.0 - non_metal_mask, 0.0, 1.0)

    # 5. Armor vs Titanium-Silver Bevel separation (Concept neutral p25=48, p50=68, p75=103, p90=144!)
    lum_blur = np.array(
        Image.fromarray((np.clip(lum, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=3)),
        dtype=np.float32,
    ) / 255.0
    seam_delta = lum - lum_blur
    edge_hi = np.clip((curv - 0.512) / 0.135, 0.0, 1.0) * (0.45 + 0.55 * ao)

    ao_clean = np.where(pz < 0.78, np.maximum(ao, 0.46), np.maximum(ao, 0.30))

    silver_mask = np.clip((lum - 0.42) / 0.18, 0.0, 1.0) * 0.80 + edge_hi * 0.62
    silver_mask = np.clip(silver_mask, 0.0, 1.0) * neutral_zone
    crevice_mask = np.clip((0.26 - lum) / 0.14, 0.0, 1.0) * 0.55 + np.clip((0.46 - ao_clean) / 0.32, 0.0, 1.0) * 0.48
    crevice_mask = np.clip(crevice_mask, 0.0, 1.0) * neutral_zone
    armor_mask = np.clip(neutral_zone - silver_mask * 0.85 - crevice_mask * 0.48, 0.0, 1.0)

    # --- 1. ALBEDO (2048x2048) ---
    b_lum = lum[:, :, None]
    t0_neut = t0 * 0.16 + b_lum * 0.84

    # Calibrated charcoal-gunmetal armor plates (exact Concept FG lum match: p25=55, p50=84!)
    armor_col = np.stack([
        np.clip(t0_neut[:, :, 0] * 0.52 + 0.048, 0.042, 0.38),
        np.clip(t0_neut[:, :, 1] * 0.56 + 0.054, 0.048, 0.41),
        np.clip(t0_neut[:, :, 2] * 0.59 + 0.058, 0.052, 0.43),
    ], axis=2)

    # Crisp brushed titanium-silver bevels (Concept neutral p90=144, FG p90=171)
    silver_col = np.stack([
        np.clip(t0_neut[:, :, 0] * 1.04 + 0.13, 0.27, 0.73),
        np.clip(t0_neut[:, :, 1] * 1.07 + 0.14, 0.29, 0.75),
        np.clip(t0_neut[:, :, 2] * 1.11 + 0.15, 0.31, 0.77),
    ], axis=2)

    # Satin antique brass (Concept brass median [133, 119, 88])
    brass_l = np.clip(lum * 0.98 + 0.085, 0.27, 0.82)
    brass_col = np.stack([
        np.clip(brass_l * 0.96, 0.18, 0.75),
        np.clip(brass_l * 0.85, 0.15, 0.67),
        np.clip(brass_l * 0.61, 0.10, 0.49),
    ], axis=2)

    # Icy pale-cyan glass base for lower windows, bright ice-cyan for cores/ring emitters
    e_norm = np.clip(nanite_energy, 0.0, 1.0)
    cyan_col = np.stack([
        (0.14 + 0.44 * e_norm) * lower_nanite_mask + 0.42 * (upper_cyan_mask + ring_cyan_mask + bottom_cyan_mask),
        (0.42 + 0.48 * e_norm) * lower_nanite_mask + 0.88 * (upper_cyan_mask + ring_cyan_mask + bottom_cyan_mask),
        (0.50 + 0.46 * e_norm) * lower_nanite_mask + 0.96 * (upper_cyan_mask + ring_cyan_mask + bottom_cyan_mask),
    ], axis=2)

    albedo = armor_col * (1.0 - silver_mask[:, :, None]) + silver_col * silver_mask[:, :, None]
    albedo = albedo * (1.0 - brass_mask[:, :, None]) + brass_col * brass_mask[:, :, None]
    albedo = albedo * (1.0 - any_cyan[:, :, None]) + cyan_col * any_cyan[:, :, None]

    # Crisp panel seam contrast & bevel edge highlights on body
    albedo += np.clip(seam_delta[:, :, None] * 0.78, -0.13, 0.14) * neutral_zone[:, :, None]
    albedo += (edge_hi[:, :, None] * 0.18) * neutral_zone[:, :, None] * np.array([0.95, 0.98, 1.0], dtype=np.float32)

    # Darken recessed bezel rim immediately around upper diamond core
    albedo *= (1.0 - upper_core_bezel_dark[:, :, None] * 0.58)

    # Controlled AO modulation
    ao_body = 0.54 + 0.46 * np.power(np.clip(ao_clean, 0.0, 1.0), 0.82)
    ao_brass = 0.68 + 0.32 * np.power(np.clip(ao_clean, 0.0, 1.0), 0.72)
    ao_eff = ao_body * neutral_zone + ao_brass * brass_mask + 1.0 * any_cyan
    albedo *= np.clip(ao_eff, 0.46, 1.0)[:, :, None]

    # --- 2. EMISSIVE MAP (2048x2048) ---
    emissive = np.zeros((H, W, 3), dtype=np.float32)

    # A. Lower nanite windows: icy pale-cyan luminous energy chamber (matching Concept cyan p75=[119,177,189], p95=[184,236,242]!)
    em_lower = (lower_nanite_mask * nanite_energy)[:, :, None] * np.array([0.32, 0.80, 0.92], dtype=np.float32)
    hot_lower = (lower_nanite_mask * np.clip(nanite_energy - 0.58, 0.0, 1.0))[:, :, None] * np.array([0.66, 0.92, 0.98], dtype=np.float32)
    emissive += em_lower + hot_lower

    # B. Upper diamond center cores & apex vents
    emissive += upper_core_mask[:, :, None] * np.array([0.34, 0.88, 1.00], dtype=np.float32) * 1.02
    emissive += upper_core_hot[:, :, None] * np.array([0.68, 0.96, 1.00], dtype=np.float32) * 0.68
    emissive += upper_apex_mask[:, :, None] * np.array([0.38, 0.90, 1.00], dtype=np.float32) * 1.02

    # C. Ring inner cyan channels & ALL circular emitter lenses
    emissive += ring_cyan_channel[:, :, None] * np.array([0.24, 0.76, 0.90], dtype=np.float32) * 0.74
    emissive += hub_lens_mask[:, :, None] * np.array([0.50, 0.94, 1.00], dtype=np.float32) * 1.12

    # D. Bottom tip cyan accents
    emissive += bottom_cyan_mask[:, :, None] * np.array([0.22, 0.78, 0.94], dtype=np.float32) * 0.88

    # E. Soft icy-cyan bounce onto lower gunmetal frame adjacent to windows
    lower_frame = smoothstep(0.08, 0.18, pz) * (1.0 - smoothstep(0.68, 0.78, pz)) * neutral_zone
    frame_near_win = smoothstep(0.30, 0.60, sin2) * lower_frame
    emissive += frame_near_win[:, :, None] * np.array([0.06, 0.22, 0.28], dtype=np.float32)

    albedo = np.clip(albedo + emissive * 0.08, 0.0, 1.0)

    # --- 3. ORM MAP (R=AO, G=Roughness, B=Metallic) ---
    ao_ch = np.clip(0.48 + 0.52 * np.power(ao_clean, 0.82), 0.0, 1.0)
    ao_ch = ao_ch * (1.0 - any_cyan) + 1.0 * any_cyan

    rough_ch = (
        0.45 * armor_mask
        + 0.23 * silver_mask
        + 0.74 * crevice_mask
        + 0.34 * brass_mask
        + 0.15 * any_cyan
    ) / np.maximum(armor_mask + silver_mask + crevice_mask + brass_mask + any_cyan, 1e-4)
    rough_ch = np.clip(rough_ch - edge_hi * 0.06, 0.14, 0.85)

    metal_ch = (
        0.40 * armor_mask
        + 0.76 * silver_mask
        + 0.16 * crevice_mask
        + 0.74 * brass_mask
        + 0.08 * any_cyan
    ) / np.maximum(armor_mask + silver_mask + crevice_mask + brass_mask + any_cyan, 1e-4)
    metal_ch = np.clip(metal_ch + edge_hi * 0.07 * neutral_zone, 0.05, 0.86)

    orm = np.stack([ao_ch, rough_ch, metal_ch], axis=2)

    # --- 4. NORMAL MAP ---
    height = lum * 0.76 + (veins1 * 0.12 + veins2 * 0.08) * lower_nanite_mask
    gx = np.zeros_like(height)
    gy = np.zeros_like(height)
    gx[:, 1:-1] = (height[:, 2:] - height[:, :-2]) * 0.5
    gy[1:-1, :] = (height[2:, :] - height[:-2, :]) * 0.5
    strength = 2.6
    nx = -gx * strength
    ny = -gy * strength
    nz = np.ones_like(height)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    normal = np.stack([
        (nx * inv_len) * 0.5 + 0.5,
        (ny * inv_len) * 0.5 + 0.5,
        (nz * inv_len) * 0.5 + 0.5,
    ], axis=2)

    albedo_p = f"{OUT_TEX_DIR}/albedo_2k.jpg"
    orm_p = f"{OUT_TEX_DIR}/orm_2k.jpg"
    normal_p = f"{OUT_TEX_DIR}/normal_2k.jpg"
    emissive_p = f"{OUT_TEX_DIR}/emissive_2k.jpg"

    Image.fromarray((np.clip(albedo, 0, 1) * 255).astype(np.uint8)).save(albedo_p, quality=88)
    Image.fromarray((np.clip(orm, 0, 1) * 255).astype(np.uint8)).save(orm_p, quality=86)
    Image.fromarray((np.clip(normal, 0, 1) * 255).astype(np.uint8)).save(normal_p, quality=88)
    Image.fromarray((np.clip(emissive, 0, 1) * 255).astype(np.uint8)).save(emissive_p, quality=88)
    return albedo_p, orm_p, normal_p, emissive_p


def run_blender(albedo_p, orm_p, normal_p, emissive_p):
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=f"{ROOT}/ref/axiom_weaver_baseline.glb")

    if "Icosphere" in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects["Icosphere"], do_unlink=True)

    mesh_obj = bpy.data.objects["axiom_weaver_mesh"]
    z_min = min(v.co.z for v in mesh_obj.data.vertices)
    if z_min < 0.0:
        for v in mesh_obj.data.vertices:
            v.co.z -= z_min
        mesh_obj.data.update()
    mat = mesh_obj.data.materials[0]
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = bpy.data.images.load(albedo_p)
    tex_alb.image.colorspace_settings.name = "sRGB"
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.image = bpy.data.images.load(orm_p)
    tex_orm.image.colorspace_settings.name = "Non-Color"
    sep_orm = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tex_orm.outputs["Color"], sep_orm.inputs["Color"])
    nt.links.new(sep_orm.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep_orm.outputs["Blue"], bsdf.inputs["Metallic"])

    gltf_ao_grp = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    gltf_ao_grp.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    ao_node = nt.nodes.new("ShaderNodeGroup")
    ao_node.node_tree = gltf_ao_grp
    nt.links.new(sep_orm.outputs["Red"], ao_node.inputs["Occlusion"])

    tex_nrm = nt.nodes.new("ShaderNodeTexImage")
    tex_nrm.image = bpy.data.images.load(normal_p)
    tex_nrm.image.colorspace_settings.name = "Non-Color"
    nrm_node = nt.nodes.new("ShaderNodeNormalMap")
    nrm_node.inputs["Strength"].default_value = 0.70
    nt.links.new(tex_nrm.outputs["Color"], nrm_node.inputs["Color"])
    nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])

    tex_emi = nt.nodes.new("ShaderNodeTexImage")
    tex_emi.image = bpy.data.images.load(emissive_p)
    tex_emi.image.colorspace_settings.name = "sRGB"
    nt.links.new(tex_emi.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 1.35

    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        export_image_format="JPEG",
        export_jpeg_quality=88,
        export_animations=True,
        export_skins=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
    )
    print(f"Exported {OUT_GLB}: {os.path.getsize(OUT_GLB)/1024/1024:.2f} MB")


if __name__ == "__main__":
    paths = build_pbr_textures()
    run_blender(*paths)
