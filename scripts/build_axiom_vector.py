import os, sys, math
import numpy as np
from PIL import Image, ImageFilter

ROOT = "/workspace/starsim-all-assets/axiom_vector"
TEX_IN = f"{ROOT}/work/baseline_tex/tex_0.png"
AO_IN = f"{ROOT}/work/bakes/baked_ao.png"
CURV_IN = f"{ROOT}/work/bakes/baked_curv.png"
POS_IN = f"{ROOT}/work/bakes/baked_pos_1k.npy"
OUT_TEX_DIR = f"{ROOT}/work/pbr_v5"
OUT_GLB = sys.argv[-1] if sys.argv[-1].endswith(".glb") else f"{ROOT}/final/axiom_vector.glb"

os.makedirs(OUT_TEX_DIR, exist_ok=True)

def build_pbr_textures():
    W = H = 2048
    t0 = np.array(Image.open(TEX_IN).convert("RGB").resize((W, H), Image.LANCZOS), dtype=np.float32) / 255.0
    ao = np.array(Image.open(AO_IN).convert("L").resize((W, H), Image.LANCZOS), dtype=np.float32) / 255.0
    curv = np.array(Image.open(CURV_IN).convert("L").resize((W, H), Image.LANCZOS), dtype=np.float32) / 255.0

    pos_1k = np.load(POS_IN).astype(np.float32)
    pos = np.empty((H, W, 3), dtype=np.float32)
    for c in range(3):
        ch = Image.fromarray(pos_1k[:, :, c], mode="F").resize((W, H), Image.BILINEAR)
        pos[:, :, c] = np.array(ch, dtype=np.float32)
    px, py, pz = pos[:, :, 0], pos[:, :, 1], pos[:, :, 2]

    lum = 0.299 * t0[:, :, 0] + 0.587 * t0[:, :, 1] + 0.114 * t0[:, :, 2]

    silver_mask = np.clip((lum - 0.32) / 0.20, 0.0, 1.0)
    crevice_mask = np.clip((0.11 - lum) / 0.08, 0.0, 1.0) * 0.55 + np.clip((0.42 - ao) / 0.35, 0.0, 1.0) * 0.60
    crevice_mask = np.clip(crevice_mask, 0.0, 1.0)
    armor_mask = np.clip(1.0 - silver_mask - crevice_mask * 0.72, 0.0, 1.0)

    # Crisp 3D diagonal carbon-fiber micro-weave
    freq = 94.0
    u_w = (px + pz * 0.85) * freq
    v_w = (py + pz * 0.45) * freq
    diag1 = np.sin((u_w + v_w) * math.pi)
    diag2 = np.sin((u_w - v_w) * math.pi)
    weave = 0.5 + 0.5 * (0.65 * diag1 * diag2 + 0.35 * np.sin((u_w * 2.0 + v_w) * math.pi))
    weave_centered = (weave - 0.5) * armor_mask

    edge_hi = np.clip((curv - 0.535) / 0.21, 0.0, 1.0) * (0.35 + 0.65 * ao)
    lum_blur = np.array(Image.fromarray((lum * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=3)), dtype=np.float32) / 255.0
    seam_delta = lum - lum_blur

    # --- 1. ALBEDO (2048x2048) ---
    # Balanced neutral-charcoal gunmetal (matching Concept p25=43, p50=72, p90=145!)
    base_dark = np.power(np.clip(t0, 0.0, 1.0), 0.88)
    b_lum = (0.299 * base_dark[:, :, 0] + 0.587 * base_dark[:, :, 1] + 0.114 * base_dark[:, :, 2])[:, :, None]
    base_neutral = base_dark * 0.40 + b_lum * 0.60

    armor_col = np.stack([
        base_neutral[:, :, 0] * 0.96 + 0.036,
        base_neutral[:, :, 1] * 0.98 + 0.038,
        base_neutral[:, :, 2] * 0.99 + 0.039,
    ], axis=2)

    # Satin brushed titanium-silver trim (controlled cap at 0.69 so highlights match Concept p90/p95!)
    silver_col = np.stack([
        np.clip(base_neutral[:, :, 0] * 1.12 + 0.045, 0.0, 0.66),
        np.clip(base_neutral[:, :, 1] * 1.14 + 0.050, 0.0, 0.68),
        np.clip(base_neutral[:, :, 2] * 1.16 + 0.054, 0.0, 0.70),
    ], axis=2)

    albedo = armor_col * (1.0 - silver_mask[:, :, None]) + silver_col * silver_mask[:, :, None]

    # Carbon-weave + crisp panel seam contrast + subtle gunmetal bevel highlights
    albedo += (weave_centered[:, :, None] * 0.056)
    albedo += np.clip(seam_delta[:, :, None] * 0.52, -0.09, 0.10)
    albedo += (edge_hi[:, :, None] * 0.095) * np.array([0.96, 0.98, 1.00], dtype=np.float32)

    # Controlled AO floor (0.42) so shadows stay rich & readable without crushing below concept p25
    ao_factor = 0.42 + 0.58 * np.power(np.clip(ao, 0.0, 1.0), 0.88)
    albedo *= ao_factor[:, :, None]

    # --- 2. EMISSIVE BOUNCE MAP (2048x2048) ---
    emissive = np.zeros((H, W, 3), dtype=np.float32)

    # A. Cockpit optic bay rich cyan bounce on recessed inner walls
    cockpit_dist = np.sqrt(((px - 0.50) / 0.18) ** 2 + (py / 0.15) ** 2 + ((pz - 0.470) / 0.15) ** 2)
    cockpit_bounce = np.clip(1.0 - cockpit_dist, 0.0, 1.0) ** 1.85
    cockpit_bounce *= np.clip((0.56 - pz) / 0.045, 0.0, 1.0) * np.clip((pz - 0.29) / 0.05, 0.0, 1.0)
    emissive += cockpit_bounce[:, :, None] * np.array([0.02, 0.60, 0.90], dtype=np.float32)

    # B. Twin railgun open channel cyan glow spill
    ay = np.abs(py)
    rail_x = np.clip((px - 0.62) / 0.08, 0.0, 1.0) * np.clip((1.43 - px) / 0.04, 0.0, 1.0)
    z_rail = 0.218 + np.clip((px - 0.65) / 0.72, 0.0, 1.0) * 0.042
    y_rail = 0.325 - np.clip((px - 0.65) / 0.72, 0.0, 1.0) * 0.048
    rail_z = np.clip(1.0 - np.abs(pz - z_rail) / 0.052, 0.0, 1.0)
    rail_y = np.clip(1.0 - np.abs(ay - y_rail) / 0.080, 0.0, 1.0)
    rail_bounce = (rail_x * rail_z * rail_y) ** 1.35
    emissive += rail_bounce[:, :, None] * np.array([0.04, 0.62, 0.92], dtype=np.float32)

    # C. Wing underside recessed LED slot subtle cyan glow spill
    wing_x = np.clip((px + 0.08) / 0.07, 0.0, 1.0) * np.clip((0.28 - px) / 0.07, 0.0, 1.0)
    y_wing_slot = 0.79 - px * 0.60
    wing_y = np.clip(1.0 - np.abs(ay - y_wing_slot) / 0.075, 0.0, 1.0)
    wing_z = np.clip(1.0 - np.abs(pz - 0.324) / 0.042, 0.0, 1.0)
    wing_bounce = (wing_x * wing_y * wing_z) ** 1.5
    emissive += wing_bounce[:, :, None] * np.array([0.02, 0.48, 0.76], dtype=np.float32)

    albedo = np.clip(albedo + emissive * 0.14, 0.0, 1.0)

    # --- 3. ORM MAP (R=AO, G=Roughness, B=Metallic) ---
    ao_ch = np.clip(0.32 + 0.68 * np.power(ao, 0.90), 0.0, 1.0)
    rough_ch = (
        0.46 * armor_mask
        + 0.36 * silver_mask
        + 0.76 * crevice_mask
    ) / np.maximum(armor_mask + silver_mask + crevice_mask, 1e-4)
    rough_ch = np.clip(rough_ch - weave_centered * 0.06 - edge_hi * 0.06, 0.28, 0.88)

    metal_ch = (
        0.42 * armor_mask
        + 0.72 * silver_mask
        + 0.14 * crevice_mask
    ) / np.maximum(armor_mask + silver_mask + crevice_mask, 1e-4)
    metal_ch = np.clip(metal_ch + edge_hi * 0.06, 0.08, 0.84)

    orm = np.stack([ao_ch, rough_ch, metal_ch], axis=2)

    # --- 4. NORMAL MAP ---
    height = lum * 0.74 + weave_centered * 0.16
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

    Image.fromarray((np.clip(albedo, 0, 1) * 255).astype(np.uint8)).save(albedo_p, quality=92)
    Image.fromarray((np.clip(orm, 0, 1) * 255).astype(np.uint8)).save(orm_p, quality=90)
    Image.fromarray((np.clip(normal, 0, 1) * 255).astype(np.uint8)).save(normal_p, quality=92)
    Image.fromarray((np.clip(emissive, 0, 1) * 255).astype(np.uint8)).save(emissive_p, quality=90)
    return albedo_p, orm_p, normal_p, emissive_p


def run_blender(albedo_p, orm_p, normal_p, emissive_p):
    import bpy, bmesh, mathutils

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=f"{ROOT}/ref/axiom_vector_baseline.glb")

    if "Icosphere" in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects["Icosphere"], do_unlink=True)

    rig = bpy.data.objects["axiom_vector_mesh_Rig"]
    hull_mesh = bpy.data.objects["axiom_vector_mesh"]

    z_min = min(v.co.z for v in hull_mesh.data.vertices)
    z_shift = -z_min
    for v in hull_mesh.data.vertices:
        v.co.z += z_shift
    hull_mesh.data.update()

    mat = hull_mesh.data.materials[0]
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
    nrm_node.inputs["Strength"].default_value = 0.65
    nt.links.new(tex_nrm.outputs["Color"], nrm_node.inputs["Color"])
    nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])

    tex_emi = nt.nodes.new("ShaderNodeTexImage")
    tex_emi.image = bpy.data.images.load(emissive_p)
    tex_emi.image.colorspace_settings.name = "sRGB"
    nt.links.new(tex_emi.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 1.25

    def make_emissive_mat(name, base_col, emi_col, emi_strength, rough=0.14, metal=0.1):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*base_col, 1.0)
        b.inputs["Roughness"].default_value = rough
        b.inputs["Metallic"].default_value = metal
        b.inputs["Emission Color"].default_value = (*emi_col, 1.0)
        b.inputs["Emission Strength"].default_value = emi_strength
        return m

    mat_optic_core = make_emissive_mat("OpticCore", (0.68, 0.98, 1.0), (0.36, 0.95, 1.0), 3.1, rough=0.05)
    mat_optic_iris = make_emissive_mat("OpticIris", (0.04, 0.76, 1.0), (0.02, 0.72, 1.0), 1.95, rough=0.12)
    mat_optic_bezel = make_emissive_mat("OpticBezel", (0.10, 0.14, 0.19), (0.01, 0.24, 0.36), 0.55, rough=0.28, metal=0.80)
    mat_rail_coil = make_emissive_mat("RailCoil", (0.52, 0.95, 1.0), (0.20, 0.88, 1.0), 2.65, rough=0.10)
    mat_rail_glow = make_emissive_mat("RailGlow", (0.03, 0.66, 0.96), (0.02, 0.60, 0.96), 1.65, rough=0.18)
    mat_led_cyan = make_emissive_mat("WingLED", (0.36, 0.92, 1.0), (0.14, 0.82, 1.0), 2.35, rough=0.12)

    def skin_to_hull(obj):
        obj.parent = rig
        vg = obj.vertex_groups.new(name="Hull")
        vg.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
        mod = obj.modifiers.new(name="Armature", type="ARMATURE")
        mod.object = rig

    # ==========================================================
    # 1. CENTRAL COCKPIT OPTIC ASSEMBLY
    # ==========================================================
    optic_x, optic_z = 0.496, 0.476 + z_shift
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=0.033, location=(optic_x + 0.018, 0.0, optic_z))
    core = bpy.context.active_object
    core.name = "Optic_Core"
    core.scale = (0.52, 1.0, 0.95)
    core.rotation_euler = (0.0, math.radians(-14), 0.0)
    bpy.ops.object.transform_apply(scale=True, rotation=True)
    core.data.materials.append(mat_optic_core)
    skin_to_hull(core)

    bpy.ops.mesh.primitive_torus_add(
        major_segments=28, minor_segments=12,
        major_radius=0.058, minor_radius=0.016,
        location=(optic_x + 0.005, 0.0, optic_z),
        rotation=(0.0, math.radians(76), 0.0),
    )
    iris = bpy.context.active_object
    iris.name = "Optic_Iris"
    bpy.ops.object.transform_apply(rotation=True)
    iris.data.materials.append(mat_optic_iris)
    skin_to_hull(iris)

    bpy.ops.mesh.primitive_torus_add(
        major_segments=28, minor_segments=12,
        major_radius=0.078, minor_radius=0.012,
        location=(optic_x - 0.005, 0.0, optic_z),
        rotation=(0.0, math.radians(76), 0.0),
    )
    bezel = bpy.context.active_object
    bezel.name = "Optic_Bezel"
    bpy.ops.object.transform_apply(rotation=True)
    bezel.data.materials.append(mat_optic_bezel)
    skin_to_hull(bezel)

    # ==========================================================
    # 2. TWIN RAILGUN PLASMA COILS & MUZZLE EMITTERS (+Y and -Y)
    # ==========================================================
    bm_coils = bmesh.new()
    bm_rails = bmesh.new()
    bm_leds = bmesh.new()

    def add_box(bm, center, size, rot_euler=(0, 0, 0)):
        mat_r = mathutils.Euler(rot_euler, 'XYZ').to_matrix().to_4x4()
        mat_s = mathutils.Matrix.Diagonal((size[0], size[1], size[2], 1.0))
        mat_t = mathutils.Matrix.Translation(center)
        bmesh.ops.create_cube(bm, size=1.0, matrix=mat_t @ mat_r @ mat_s)

    for sign in (+1.0, -1.0):
        # 14 distinct crisp glowing plasma teeth exposed cleanly on BOTH prongs, zero protrusion!
        n_teeth = 14
        for i in range(n_teeth):
            t = i / (n_teeth - 1)
            tx = 0.72 + t * 0.56
            y_outer = 0.363 - t * 0.056
            y_inner = 0.178
            ty = sign * 0.5 * (y_outer + y_inner)
            wy = (y_outer - y_inner)
            tz = 0.222 + t * 0.038 + z_shift
            add_box(bm_coils, (tx, ty, tz), (0.020, wy, 0.018), (0.0, math.radians(-3.5), 0.0))

        # Slim glowing cyan plasma rail tucked cleanly behind teeth
        add_box(bm_rails, (1.00, sign * 0.250, 0.236 + z_shift), (0.58, 0.115, 0.010), (0.0, math.radians(-3.5), 0.0))

        # Front lower-jaw glowing cyan muzzle emitter node
        add_box(bm_coils, (1.395, sign * 0.236, 0.240 + z_shift), (0.052, 0.068, 0.024), (0.0, math.radians(-4.0), 0.0))

        # Outer-front barrel bevel subtle cyan slit
        add_box(bm_leds, (1.275, sign * 0.308, 0.314 + z_shift), (0.054, 0.014, 0.012), (0.0, math.radians(-8.0), sign * math.radians(-6.0)))

        # Mid-barrel collar subtle cyan indicator light
        add_box(bm_leds, (0.56, sign * 0.380, 0.266 + z_shift), (0.048, 0.018, 0.014), (0.0, 0.0, sign * math.radians(-12.0)))

        # ==========================================================
        # 3. WING UNDERSIDE SEGMENTED LED ARRAY & WINGTIP ACCENTS
        # ==========================================================
        # 9 sleek glowing LED bars tucked cleanly inside the wing leading-edge underside recess!
        n_leds = 9
        for i in range(n_leds):
            t = i / (n_leds - 1)
            lx = 0.21 - t * 0.23
            ly = sign * (0.680 + t * 0.172)
            lz = 0.329 + t * 0.008 + z_shift
            add_box(bm_leds, (lx, ly, lz), (0.015, 0.024, 0.013), (0.0, 0.0, sign * math.radians(-35.0)))

        # Wingtip outer-edge glowing cyan strip
        add_box(bm_leds, (-0.23, sign * 1.032, 0.372 + z_shift), (0.13, 0.015, 0.013), (0.0, math.radians(4.0), sign * math.radians(-12.0)))

        # Engine nacelle side small cyan indicator
        add_box(bm_leds, (-0.52, sign * 0.726, 0.456 + z_shift), (0.050, 0.016, 0.014), (0.0, 0.0, 0.0))

    def finish_bmesh(bm, name, mat):
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        obj = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(obj)
        obj.data.materials.append(mat)
        skin_to_hull(obj)
        return obj

    finish_bmesh(bm_coils, "Railgun_Coils", mat_rail_coil)
    finish_bmesh(bm_rails, "Railgun_GlowStrip", mat_rail_glow)
    finish_bmesh(bm_leds, "Wing_LEDs", mat_led_cyan)

    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format='GLB',
        export_image_format='JPEG',
        export_jpeg_quality=86,
        export_animations=True,
        export_skins=True,
        export_apply=False,
    )
    sz = os.path.getsize(OUT_GLB)
    print(f"Exported {OUT_GLB}: {sz / (1024*1024):.2f} MiB ({sz} bytes)")

if __name__ == "__main__":
    maps = build_pbr_textures()
    run_blender(*maps)
