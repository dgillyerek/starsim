import os
import unreal

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS_DIR = os.path.join(PROJECT_DIR, "Content", "Models")
HIGHPOLY_DIR = os.path.join(os.path.dirname(PROJECT_DIR), "assets", "models", "highpoly")

UNIT_NAMES = [
    (0, "vanguard_ranger"),
    (1, "vanguard_aegis"),
    (2, "vanguard_valkyrie"),
    (3, "axiom_vector"),
    (4, "axiom_tessera"),
    (5, "axiom_weaver"),
    (6, "axiom_mite"),
    (7, "xenovir_nyx"),
    (8, "xenovir_vesper"),
    (9, "xenovir_maw"),
    (10, "vanguard_scavenger"),
    (11, "axiom_fabricator"),
    (12, "xenovir_forager"),
    (13, "vanguard_vulcan"),
    (14, "vanguard_argus"),
    (15, "axiom_obelisk"),
    (16, "axiom_warden"),
    (17, "xenovir_cantor"),
    (18, "xenovir_bombard"),
]

BUILDING_NAMES = [
    (0, "vanguard_hq_ares_lander"),
    (3, "vanguard_t12_drop_armory"),
    (4, "vanguard_t3_strider_gantry"),
    (5, "axiom_t12_chassis_compiler"),
    (6, "axiom_t3_singularity_forge"),
    (7, "xenovir_t12_gestation_polyp"),
    (8, "xenovir_t3_chrysalis_pit"),
    (12, "vanguard_supply_depot"),
    (13, "axiom_supply_capacitor"),
    (14, "xenovir_supply_node"),
]
FACTION_HQ_NAMES = [
    ("AxiomHqStaticMesh", "axiom_hq_consensus_spire"),
    ("XenovirHqStaticMesh", "xenovir_hq_brood_ark"),
]
RESOURCE_NAMES = [
    (0, "resource_ferrite_alloy"),
    (1, "resource_plasma_flux"),
    (2, "resource_resonance_crystal"),
]

TEX_DIR = os.path.join(PROJECT_DIR, "Content", "Textures", "Sector09")


def import_texture_png(filepath, dest_name, is_normal=False, is_linear=False):
    pkg = f"/Game/Textures/Sector09/{dest_name}"
    unreal.EditorAssetLibrary.make_directory("/Game/Textures/Sector09")
    if unreal.EditorAssetLibrary.does_asset_exist(pkg):
        tex = unreal.EditorAssetLibrary.load_asset(pkg)
    else:
        task = unreal.AssetImportTask()
        task.filename = filepath
        task.destination_path = "/Game/Textures/Sector09"
        task.destination_name = dest_name
        task.automated = True
        task.replace_existing = True
        task.save = True
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
        tex = unreal.EditorAssetLibrary.load_asset(pkg)
    if tex:
        try:
            if is_normal:
                tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
                tex.set_editor_property("srgb", False)
            elif is_linear:
                tex.set_editor_property("srgb", False)
            unreal.EditorAssetLibrary.save_loaded_asset(tex)
        except Exception as exc:
            unreal.log_warning(f"Texture property skipped on {dest_name}: {exc}")
    return tex


def build_photogrammetry_material(mat_name, tex_slug, uv_tile=0.0022, metallic_val=0.08, normal_str=1.0, rough_mult=1.0):
    mat = get_or_create_material(mat_name)
    albedo_p = os.path.join(TEX_DIR, f"{tex_slug}_albedo.png")
    normal_p = os.path.join(TEX_DIR, f"{tex_slug}_normal_dx.png")
    rough_p = os.path.join(TEX_DIR, f"{tex_slug}_roughness.png")

    t_alb = import_texture_png(albedo_p, f"T_{tex_slug}_Albedo") if os.path.isfile(albedo_p) else None
    t_nor = import_texture_png(normal_p, f"T_{tex_slug}_Normal", is_normal=True) if os.path.isfile(normal_p) else None
    t_rgh = import_texture_png(rough_p, f"T_{tex_slug}_Roughness", is_linear=True) if os.path.isfile(rough_p) else None

    tc = expr(mat, unreal.MaterialExpressionTextureCoordinate, -920, -40, u_tiling=uv_tile, v_tiling=uv_tile)

    if t_alb:
        s_alb = expr(mat, unreal.MaterialExpressionTextureSample, -560, -280, texture=t_alb)
        conn(tc, "", s_alb, "UVs")
        conn_prop(s_alb, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    else:
        c = expr(mat, unreal.MaterialExpressionConstant3Vector, -420, -280, constant=unreal.LinearColor(0.08, 0.09, 0.11, 1.0))
        conn_prop(c, "", unreal.MaterialProperty.MP_BASE_COLOR)

    if t_nor:
        s_nor = expr(mat, unreal.MaterialExpressionTextureSample, -560, 20, texture=t_nor, sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
        conn(tc, "", s_nor, "UVs")
        if abs(normal_str - 1.0) > 0.05:
            fn = expr(mat, unreal.MaterialExpressionFlattenNormal, -280, 20)
            c_flat = expr(mat, unreal.MaterialExpressionConstant, -500, 180, r=1.0 - normal_str)
            conn(s_nor, "RGB", fn, "Normal")
            conn(c_flat, "", fn, "Flatness")
            conn_prop(fn, "", unreal.MaterialProperty.MP_NORMAL)
        else:
            conn_prop(s_nor, "RGB", unreal.MaterialProperty.MP_NORMAL)

    if t_rgh:
        s_rgh = expr(mat, unreal.MaterialExpressionTextureSample, -560, 300, texture=t_rgh, sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
        conn(tc, "", s_rgh, "UVs")
        if abs(rough_mult - 1.0) > 0.05:
            rm = expr(mat, unreal.MaterialExpressionMultiply, -280, 300)
            rc = expr(mat, unreal.MaterialExpressionConstant, -500, 440, r=rough_mult)
            conn(s_rgh, "R", rm, "A")
            conn(rc, "", rm, "B")
            conn_prop(rm, "", unreal.MaterialProperty.MP_ROUGHNESS)
        else:
            conn_prop(s_rgh, "R", unreal.MaterialProperty.MP_ROUGHNESS)

    metal = expr(mat, unreal.MaterialExpressionConstant, -280, -120, r=metallic_val)
    conn_prop(metal, "", unreal.MaterialProperty.MP_METALLIC)

    unreal.MaterialEditingLibrary.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def import_glb(filepath, dest_path, dest_name):
    task = unreal.AssetImportTask()
    task.filename = filepath
    task.destination_path = dest_path
    task.destination_name = dest_name
    task.automated = True
    task.replace_existing = True
    task.save = True
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    unreal.log(f"Imported {filepath} -> {dest_path} (objects={len(task.imported_object_paths)})")


def find_assets_by_class(package_prefix, class_name):
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    assets = reg.get_assets_by_path(package_prefix, recursive=True)
    out = []
    for a in assets:
        if str(a.asset_class_path.asset_name) == class_name:
            obj = a.get_asset()
            if obj:
                out.append(obj)
    return out


def find_static_meshes(package_prefix):
    return find_assets_by_class(package_prefix, "StaticMesh")


def enable_nanite_on_path(package_prefix):
    meshes = find_static_meshes(package_prefix)
    enabled_count = 0
    already_count = 0
    for sm in meshes:
        try:
            ns = sm.get_editor_property("nanite_settings")
            if ns is not None:
                if ns.get_editor_property("enabled"):
                    already_count += 1
                else:
                    ns.set_editor_property("enabled", True)
                    sm.set_editor_property("nanite_settings", ns)
                    if hasattr(sm, "post_edit_change"):
                        sm.post_edit_change()
                    unreal.EditorAssetLibrary.save_loaded_asset(sm)
                    enabled_count += 1
        except Exception as exc:
            unreal.log_warning(f"Nanite toggle skipped on {sm.get_name()}: {exc}")
    unreal.log(f"Nanite on {package_prefix}: newly_enabled={enabled_count}, already_enabled={already_count}, total={len(meshes)}")


def get_or_create_material(name):
    pkg = f"/Game/Materials/{name}"
    unreal.EditorAssetLibrary.make_directory("/Game/Materials")
    if unreal.EditorAssetLibrary.does_asset_exist(pkg):
        mat = unreal.EditorAssetLibrary.load_asset(pkg)
    else:
        tools = unreal.AssetToolsHelpers.get_asset_tools()
        mat = tools.create_asset(name, "/Game/Materials", unreal.Material, unreal.MaterialFactoryNew())
    unreal.MaterialEditingLibrary.delete_all_material_expressions(mat)
    return mat


def expr(mat, cls, x, y, **props):
    node = unreal.MaterialEditingLibrary.create_material_expression(mat, cls, x, y)
    for k, v in props.items():
        node.set_editor_property(k, v)
    return node


def conn(src, src_out, dst, dst_in):
    unreal.MaterialEditingLibrary.connect_material_expressions(src, src_out, dst, dst_in)


def conn_prop(src, src_out, prop):
    unreal.MaterialEditingLibrary.connect_material_property(src, src_out, prop)


def build_basalt_cliff_material():
    mat = get_or_create_material("M_Sector09_BasaltCliff")
    wp = expr(mat, unreal.MaterialExpressionWorldPosition, -1100, -100)

    macro_noise = expr(
        mat, unreal.MaterialExpressionNoise, -820, -240,
        scale=0.0045, levels=5, turbulence=True, output_min=0.0, output_max=1.0
    )
    fine_noise = expr(
        mat, unreal.MaterialExpressionNoise, -820, 40,
        scale=0.042, levels=4, turbulence=False, output_min=0.0, output_max=1.0
    )
    conn(wp, "", macro_noise, "Position")
    conn(wp, "", fine_noise, "Position")

    blend_n = expr(mat, unreal.MaterialExpressionLinearInterpolate, -520, -140)
    conn(macro_noise, "", blend_n, "A")
    conn(fine_noise, "", blend_n, "B")
    c_alpha = expr(mat, unreal.MaterialExpressionConstant, -760, 260, r=0.45)
    conn(c_alpha, "", blend_n, "Alpha")

    col_dark = expr(mat, unreal.MaterialExpressionConstant3Vector, -520, -380, constant=unreal.LinearColor(0.024, 0.027, 0.035, 1.0))
    col_slate = expr(mat, unreal.MaterialExpressionConstant3Vector, -520, -260, constant=unreal.LinearColor(0.11, 0.125, 0.155, 1.0))
    col_lerp = expr(mat, unreal.MaterialExpressionLinearInterpolate, -240, -240)
    conn(col_dark, "", col_lerp, "A")
    conn(col_slate, "", col_lerp, "B")
    conn(blend_n, "", col_lerp, "Alpha")
    conn_prop(col_lerp, "", unreal.MaterialProperty.MP_BASE_COLOR)

    r_min = expr(mat, unreal.MaterialExpressionConstant, -520, 120, r=0.48)
    r_max = expr(mat, unreal.MaterialExpressionConstant, -520, 210, r=0.95)
    r_lerp = expr(mat, unreal.MaterialExpressionLinearInterpolate, -240, 120)
    conn(r_min, "", r_lerp, "A")
    conn(r_max, "", r_lerp, "B")
    conn(fine_noise, "", r_lerp, "Alpha")
    conn_prop(r_lerp, "", unreal.MaterialProperty.MP_ROUGHNESS)

    metal = expr(mat, unreal.MaterialExpressionConstant, -240, 20, r=0.07)
    conn_prop(metal, "", unreal.MaterialProperty.MP_METALLIC)

    unreal.MaterialEditingLibrary.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def build_armored_deck_material():
    mat = get_or_create_material("M_Sector09_ArmoredDeck")
    wp = expr(mat, unreal.MaterialExpressionWorldPosition, -1100, -100)

    grime_noise = expr(
        mat, unreal.MaterialExpressionNoise, -820, -240,
        scale=0.009, levels=4, turbulence=False, output_min=0.0, output_max=1.0
    )
    micro_noise = expr(
        mat, unreal.MaterialExpressionNoise, -820, 40,
        scale=0.065, levels=3, turbulence=False, output_min=0.0, output_max=1.0
    )
    conn(wp, "", grime_noise, "Position")
    conn(wp, "", micro_noise, "Position")

    # World-space 200 cm tactical panel grid seams
    div_grid = expr(mat, unreal.MaterialExpressionDivide, -820, 280)
    grid_scale = expr(mat, unreal.MaterialExpressionConstant, -1040, 320, r=200.0)
    conn(wp, "", div_grid, "A")
    conn(grid_scale, "", div_grid, "B")
    frac_grid = expr(mat, unreal.MaterialExpressionFrac, -640, 280)
    conn(div_grid, "", frac_grid, "")
    mask_x = expr(mat, unreal.MaterialExpressionComponentMask, -480, 260, r=True, g=False, b=False, a=False)
    conn(frac_grid, "", mask_x, "")

    blend_n = expr(mat, unreal.MaterialExpressionLinearInterpolate, -520, -120)
    conn(grime_noise, "", blend_n, "A")
    conn(micro_noise, "", blend_n, "B")
    conn(mask_x, "", blend_n, "Alpha")

    col_a = expr(mat, unreal.MaterialExpressionConstant3Vector, -520, -380, constant=unreal.LinearColor(0.055, 0.068, 0.092, 1.0))
    col_b = expr(mat, unreal.MaterialExpressionConstant3Vector, -520, -260, constant=unreal.LinearColor(0.155, 0.185, 0.23, 1.0))
    col_lerp = expr(mat, unreal.MaterialExpressionLinearInterpolate, -240, -240)
    conn(col_a, "", col_lerp, "A")
    conn(col_b, "", col_lerp, "B")
    conn(blend_n, "", col_lerp, "Alpha")
    conn_prop(col_lerp, "", unreal.MaterialProperty.MP_BASE_COLOR)

    r_min = expr(mat, unreal.MaterialExpressionConstant, -520, 100, r=0.20)
    r_max = expr(mat, unreal.MaterialExpressionConstant, -520, 190, r=0.62)
    r_lerp = expr(mat, unreal.MaterialExpressionLinearInterpolate, -240, 100)
    conn(r_min, "", r_lerp, "A")
    conn(r_max, "", r_lerp, "B")
    conn(grime_noise, "", r_lerp, "Alpha")
    conn_prop(r_lerp, "", unreal.MaterialProperty.MP_ROUGHNESS)

    metal = expr(mat, unreal.MaterialExpressionConstant, -240, 10, r=0.80)
    conn_prop(metal, "", unreal.MaterialProperty.MP_METALLIC)

    unreal.MaterialEditingLibrary.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def build_obsidian_armor_material():
    mat = get_or_create_material("M_Sector09_ObsidianArmor")
    wp = expr(mat, unreal.MaterialExpressionWorldPosition, -900, -80)
    noise = expr(mat, unreal.MaterialExpressionNoise, -680, -80, scale=0.035, levels=4, output_min=0.0, output_max=1.0)
    conn(wp, "", noise, "Position")

    col_a = expr(mat, unreal.MaterialExpressionConstant3Vector, -500, -280, constant=unreal.LinearColor(0.032, 0.038, 0.052, 1.0))
    col_b = expr(mat, unreal.MaterialExpressionConstant3Vector, -500, -170, constant=unreal.LinearColor(0.095, 0.115, 0.15, 1.0))
    col_lerp = expr(mat, unreal.MaterialExpressionLinearInterpolate, -240, -200)
    conn(col_a, "", col_lerp, "A")
    conn(col_b, "", col_lerp, "B")
    conn(noise, "", col_lerp, "Alpha")
    conn_prop(col_lerp, "", unreal.MaterialProperty.MP_BASE_COLOR)

    r_min = expr(mat, unreal.MaterialExpressionConstant, -500, 80, r=0.16)
    r_max = expr(mat, unreal.MaterialExpressionConstant, -500, 170, r=0.42)
    r_lerp = expr(mat, unreal.MaterialExpressionLinearInterpolate, -240, 80)
    conn(r_min, "", r_lerp, "A")
    conn(r_max, "", r_lerp, "B")
    conn(noise, "", r_lerp, "Alpha")
    conn_prop(r_lerp, "", unreal.MaterialProperty.MP_ROUGHNESS)

    metal = expr(mat, unreal.MaterialExpressionConstant, -240, -10, r=0.88)
    conn_prop(metal, "", unreal.MaterialProperty.MP_METALLIC)

    unreal.MaterialEditingLibrary.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def build_relay_core_material():
    mat = get_or_create_material("M_Sector09_RelayCore")
    base = expr(mat, unreal.MaterialExpressionConstant3Vector, -300, -240, constant=unreal.LinearColor(0.05, 0.45, 0.65, 1.0))
    conn_prop(base, "", unreal.MaterialProperty.MP_BASE_COLOR)
    rough = expr(mat, unreal.MaterialExpressionConstant, -300, -120, r=0.10)
    conn_prop(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    metal = expr(mat, unreal.MaterialExpressionConstant, -300, -40, r=0.15)
    conn_prop(metal, "", unreal.MaterialProperty.MP_METALLIC)

    tm = expr(mat, unreal.MaterialExpressionTime, -980, 120)
    spd = expr(mat, unreal.MaterialExpressionConstant, -980, 220, r=2.6)
    tmul = expr(mat, unreal.MaterialExpressionMultiply, -780, 150)
    conn(tm, "", tmul, "A")
    conn(spd, "", tmul, "B")
    sin_node = expr(mat, unreal.MaterialExpressionSine, -600, 150)
    conn(tmul, "", sin_node, "")

    p_lo = expr(mat, unreal.MaterialExpressionConstant, -600, 250, r=0.75)
    p_hi = expr(mat, unreal.MaterialExpressionConstant, -600, 330, r=1.45)
    p_lerp = expr(mat, unreal.MaterialExpressionLinearInterpolate, -400, 200)
    conn(p_lo, "", p_lerp, "A")
    conn(p_hi, "", p_lerp, "B")
    conn(sin_node, "", p_lerp, "Alpha")

    fresnel = expr(mat, unreal.MaterialExpressionFresnel, -600, 420)
    f_boost = expr(mat, unreal.MaterialExpressionAdd, -400, 380)
    c_one = expr(mat, unreal.MaterialExpressionConstant, -600, 500, r=0.65)
    conn(fresnel, "", f_boost, "A")
    conn(c_one, "", f_boost, "B")

    hdr_cyan = expr(mat, unreal.MaterialExpressionConstant3Vector, -400, 40, constant=unreal.LinearColor(0.35, 4.2, 7.0, 1.0))
    em_mul1 = expr(mat, unreal.MaterialExpressionMultiply, -220, 120)
    conn(hdr_cyan, "", em_mul1, "A")
    conn(p_lerp, "", em_mul1, "B")
    em_mul2 = expr(mat, unreal.MaterialExpressionMultiply, -80, 200)
    conn(em_mul1, "", em_mul2, "A")
    conn(f_boost, "", em_mul2, "B")
    conn_prop(em_mul2, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    unreal.MaterialEditingLibrary.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def build_hazard_amber_material():
    mat = get_or_create_material("M_Sector09_HazardAmber")
    base = expr(mat, unreal.MaterialExpressionConstant3Vector, -300, -180, constant=unreal.LinearColor(0.12, 0.08, 0.04, 1.0))
    conn_prop(base, "", unreal.MaterialProperty.MP_BASE_COLOR)
    rough = expr(mat, unreal.MaterialExpressionConstant, -300, -60, r=0.22)
    conn_prop(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    metal = expr(mat, unreal.MaterialExpressionConstant, -300, 20, r=0.45)
    conn_prop(metal, "", unreal.MaterialProperty.MP_METALLIC)
    em = expr(mat, unreal.MaterialExpressionConstant3Vector, -300, 140, constant=unreal.LinearColor(6.0, 2.3, 0.22, 1.0))
    conn_prop(em, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    unreal.MaterialEditingLibrary.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def build_vfx_emissive_material():
    mat = get_or_create_material("M_VFX_Emissive")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property("two_sided", True)

    v_col = expr(mat, unreal.MaterialExpressionVectorParameter, -480, -60, parameter_name="Color", default_value=unreal.LinearColor(0.3, 0.9, 1.0, 1.0))
    s_int = expr(mat, unreal.MaterialExpressionScalarParameter, -480, 120, parameter_name="Intensity", default_value=6.0)
    mul = expr(mat, unreal.MaterialExpressionMultiply, -200, 20)
    conn(v_col, "", mul, "A")
    conn(s_int, "", mul, "B")
    conn_prop(mul, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    s_opa = expr(mat, unreal.MaterialExpressionScalarParameter, -240, 180, parameter_name="Opacity", default_value=0.92)
    conn_prop(s_opa, "", unreal.MaterialProperty.MP_OPACITY)

    unreal.MaterialEditingLibrary.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def build_weathered_unit_material(name, col_a_rgb, col_b_rgb, metallic_val, rough_min, rough_max, noise_scale=0.065):
    mat = get_or_create_material(name)
    wp = expr(mat, unreal.MaterialExpressionWorldPosition, -1000, -80)
    macro_n = expr(mat, unreal.MaterialExpressionNoise, -740, -180, scale=noise_scale, levels=4, turbulence=True, output_min=0.0, output_max=1.0)
    micro_n = expr(mat, unreal.MaterialExpressionNoise, -740, 80, scale=noise_scale * 4.5, levels=3, turbulence=False, output_min=0.0, output_max=1.0)
    conn(wp, "", macro_n, "Position")
    conn(wp, "", micro_n, "Position")

    blend_n = expr(mat, unreal.MaterialExpressionLinearInterpolate, -480, -60)
    conn(macro_n, "", blend_n, "A")
    conn(micro_n, "", blend_n, "B")
    c_alpha = expr(mat, unreal.MaterialExpressionConstant, -700, 260, r=0.4)
    conn(c_alpha, "", blend_n, "Alpha")

    col_a = expr(mat, unreal.MaterialExpressionConstant3Vector, -480, -320, constant=unreal.LinearColor(*col_a_rgb, 1.0))
    col_b = expr(mat, unreal.MaterialExpressionConstant3Vector, -480, -210, constant=unreal.LinearColor(*col_b_rgb, 1.0))
    col_lerp = expr(mat, unreal.MaterialExpressionLinearInterpolate, -220, -220)
    conn(col_a, "", col_lerp, "A")
    conn(col_b, "", col_lerp, "B")
    conn(blend_n, "", col_lerp, "Alpha")
    conn_prop(col_lerp, "", unreal.MaterialProperty.MP_BASE_COLOR)

    r_min = expr(mat, unreal.MaterialExpressionConstant, -480, 100, r=rough_min)
    r_max = expr(mat, unreal.MaterialExpressionConstant, -480, 190, r=rough_max)
    r_lerp = expr(mat, unreal.MaterialExpressionLinearInterpolate, -220, 110)
    conn(r_min, "", r_lerp, "A")
    conn(r_max, "", r_lerp, "B")
    conn(blend_n, "", r_lerp, "Alpha")
    conn_prop(r_lerp, "", unreal.MaterialProperty.MP_ROUGHNESS)

    metal = expr(mat, unreal.MaterialExpressionConstant, -220, 10, r=metallic_val)
    conn_prop(metal, "", unreal.MaterialProperty.MP_METALLIC)

    unreal.MaterialEditingLibrary.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def build_unit_visor_material():
    mat = get_or_create_material("M_Unit_VanVisor")
    base = expr(mat, unreal.MaterialExpressionConstant3Vector, -300, -160, constant=unreal.LinearColor(0.25, 0.12, 0.02, 1.0))
    conn_prop(base, "", unreal.MaterialProperty.MP_BASE_COLOR)
    rough = expr(mat, unreal.MaterialExpressionConstant, -300, -40, r=0.12)
    conn_prop(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    em = expr(mat, unreal.MaterialExpressionConstant3Vector, -300, 100, constant=unreal.LinearColor(8.5, 3.4, 0.25, 1.0))
    conn_prop(em, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

    unreal.MaterialEditingLibrary.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def main():
    unreal.log("=== StarSim Sector 09 AAA Upgrade Starting ===")

    # 1. Re-import any updated unit GLBs (especially Sculta axiom_mite.glb / vanguard_valkyrie.glb and any highpoly drops)
    for _, uname in UNIT_NAMES:
        glb = os.path.join(MODELS_DIR, f"{uname}.glb")
        hp_glb = os.path.join(HIGHPOLY_DIR, f"{uname}.glb")
        if os.path.isfile(hp_glb) and os.path.isfile(glb):
            pkg_dir = f"/Game/Models/{uname}"
            if unreal.EditorAssetLibrary.does_directory_exist(pkg_dir):
                unreal.EditorAssetLibrary.delete_directory(pkg_dir)
            import_glb(glb, pkg_dir, uname)
    for _, bname in BUILDING_NAMES:
        glb = os.path.join(MODELS_DIR, f"{bname}.glb")
        if os.path.isfile(glb):
            import_glb(glb, f"/Game/Models/{bname}", bname)
    for _, bname in FACTION_HQ_NAMES:
        glb = os.path.join(MODELS_DIR, f"{bname}.glb")
        if os.path.isfile(glb):
            import_glb(glb, f"/Game/Models/{bname}", bname)
    for _, rname in RESOURCE_NAMES:
        glb = os.path.join(MODELS_DIR, f"{rname}.glb")
        if os.path.isfile(glb):
            import_glb(glb, f"/Game/Models/{rname}", rname)
    unreal.EditorAssetLibrary.save_directory("/Game/Models", only_if_is_dirty=False, recursive=True)

    # 2. Enable Nanite on Sector 09 meshes and unit models
    enable_nanite_on_path("/Game/Levels/sector09/StaticMeshes")
    enable_nanite_on_path("/Game/Models")

    # 3. Build real 2K photogrammetry PBR Master Materials & VFX materials
    m_basalt = build_photogrammetry_material("M_Sector09_BasaltCliff", "basalt_cliff", uv_tile=1.0, metallic_val=0.05, normal_str=1.0, rough_mult=1.02)
    m_dirt = build_photogrammetry_material("M_Sector09_VolcanicDirt", "volcanic_dirt", uv_tile=1.0, metallic_val=0.04, normal_str=1.0, rough_mult=1.04)
    m_plateau = build_photogrammetry_material("M_Sector09_PlateauPlate", "plateau_plate", uv_tile=1.0, metallic_val=0.12, normal_str=1.0, rough_mult=1.0)
    m_basin = build_photogrammetry_material("M_Sector09_BasinDeck", "basin_deck", uv_tile=1.0, metallic_val=0.26, normal_str=1.0, rough_mult=0.92)
    m_ramp = build_photogrammetry_material("M_Sector09_RampGrate", "ramp_grate", uv_tile=1.0, metallic_val=0.68, normal_str=1.0, rough_mult=0.84)
    m_concrete = build_photogrammetry_material("M_Sector09_StructConcrete", "struct_concrete", uv_tile=1.0, metallic_val=0.10, normal_str=1.0, rough_mult=0.98)
    m_steel = build_photogrammetry_material("M_Sector09_StructSteel", "struct_steel", uv_tile=1.0, metallic_val=0.78, normal_str=1.0, rough_mult=0.86)
    m_obsidian = build_obsidian_armor_material()
    m_cyan = build_relay_core_material()
    m_amber = build_hazard_amber_material()
    build_vfx_emissive_material()

    m_van_ceramic = build_weathered_unit_material("M_Unit_VanCeramic", (0.34, 0.36, 0.40), (0.76, 0.78, 0.80), 0.15, 0.28, 0.68, 0.055)
    m_van_steel = build_weathered_unit_material("M_Unit_VanSteel", (0.09, 0.105, 0.125), (0.22, 0.25, 0.29), 0.88, 0.22, 0.52, 0.075)
    m_van_cobalt = build_weathered_unit_material("M_Unit_VanCobalt", (0.09, 0.24, 0.50), (0.18, 0.40, 0.72), 0.28, 0.28, 0.58, 0.065)
    m_van_visor = build_unit_visor_material()

    unit_mat_lookup = {
        "VanCeramic": m_van_ceramic,
        "VanSteel": m_van_steel,
        "VanDark": m_obsidian,
        "VanCobalt": m_van_cobalt,
        "VanVisor": m_van_visor,
    }
    unit_slots_upgraded = 0
    for _, uname in UNIT_NAMES:
        if not uname.startswith("vanguard_"):
            continue
        for sm in find_static_meshes(f"/Game/Models/{uname}"):
            changed = False
            static_mats = list(sm.get_editor_property("static_materials"))
            for idx, smat in enumerate(static_mats):
                slot_name = str(smat.get_editor_property("material_slot_name"))
                mat_iface = smat.get_editor_property("material_interface")
                cur_name = mat_iface.get_name() if mat_iface else ""
                for key, target_mat in unit_mat_lookup.items():
                    if key.lower() in cur_name.lower() or key.lower() in slot_name.lower():
                        sm.set_material(idx, target_mat)
                        unit_slots_upgraded += 1
                        changed = True
                        break
            if changed:
                if hasattr(sm, "post_edit_change"):
                    sm.post_edit_change()
                unreal.EditorAssetLibrary.save_loaded_asset(sm)
    unreal.log(f"Upgraded {unit_slots_upgraded} weathered PBR material slots across Vanguard StaticMeshes")

    mat_lookup = {
        "BasaltCliff": m_basalt,
        "StructBasalt": m_basalt,
        "DirtGround": m_dirt,
        "BasinDeck": m_basin,
        "PlateauPlate": m_plateau,
        "RampGrate": m_ramp,
        "StructConcrete": m_concrete,
        "PadStencil": m_plateau,
        "StructSteel": m_steel,
        "StructTrim": m_steel,
        "StructObsidian": m_obsidian,
        "RelayObsidian": m_obsidian,
        "GlowCyan": m_cyan,
        "RelayArc": m_cyan,
        "GlowAmber": m_amber,
    }

    # 4. Load /Game/Maps/Sector09 and apply upgraded materials + Volumetric Fog + PostProcess
    level_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    level_sub.load_level("/Game/Maps/Sector09")
    editor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    actors = editor_sub.get_all_level_actors()

    reassigned = 0
    for act in actors:
        if isinstance(act, unreal.StaticMeshActor):
            smc = act.static_mesh_component
            if not smc:
                continue
            num_mats = smc.get_num_materials()
            for idx in range(num_mats):
                cur = smc.get_material(idx)
                cur_name = cur.get_name() if cur else ""
                # Preserve imported baked PBR materials on real 3D photogrammetry cliff/boulder scans
                if cur_name.startswith("HeroEnv_"):
                    continue
                for key, target_mat in mat_lookup.items():
                    if key.lower() in cur_name.lower():
                        smc.set_material(idx, target_mat)
                        reassigned += 1
                        break
        elif isinstance(act, unreal.ExponentialHeightFog):
            fc = act.component
            try:
                if hasattr(fc, "set_volumetric_fog"):
                    fc.set_volumetric_fog(True)
                else:
                    fc.set_editor_property("enable_volumetric_fog", True)
                fc.set_editor_property("volumetric_fog_scattering_distribution", 0.45)
                fc.set_editor_property("volumetric_fog_extinction_scale", 1.6)
            except Exception as exc:
                unreal.log_warning(f"Volumetric fog property skipped: {exc}")
            fc.set_fog_density(0.012)
        elif isinstance(act, unreal.PostProcessVolume):
            try:
                settings = act.settings
                settings.set_editor_property("override_bloom_intensity", True)
                settings.set_editor_property("bloom_intensity", 0.85)
                settings.set_editor_property("override_vignette_intensity", True)
                settings.set_editor_property("vignette_intensity", 0.35)
                settings.set_editor_property("override_ambient_occlusion_intensity", True)
                settings.set_editor_property("ambient_occlusion_intensity", 0.75)
                act.settings = settings
            except Exception as exc:
                unreal.log_warning(f"PostProcess property skipped: {exc}")
        elif act.get_class().get_name() == "StarSimManager":
            mesh_map = {}
            skel_map = {}
            idle_map = {}
            walk_map = {}
            attack_map = {}
            for kind_id, uname in UNIT_NAMES:
                pkg = f"/Game/Models/{uname}"
                unit_meshes = find_static_meshes(pkg)
                if unit_meshes:
                    mesh_map[kind_id] = unit_meshes[0]
                skel_meshes = find_assets_by_class(pkg, "SkeletalMesh")
                if skel_meshes:
                    skel_map[kind_id] = skel_meshes[0]
                    anims = find_assets_by_class(pkg, "AnimSequence")
                    for anim in anims:
                        aname = anim.get_name().lower()
                        if "attack" in aname:
                            attack_map[kind_id] = anim
                        elif "walk" in aname:
                            walk_map[kind_id] = anim
                        elif "idle" in aname:
                            idle_map[kind_id] = anim
                    if kind_id not in idle_map and anims:
                        idle_map[kind_id] = anims[0]
                    unreal.log(f"  Wired Skeletal UnitKind {kind_id} ({uname}) -> {skel_meshes[0].get_name()} (anims={len(anims)})")
            if mesh_map:
                act.set_editor_property("UnitStaticMeshes", mesh_map)
                unreal.log(f"Re-wired StarSimManager.UnitStaticMeshes ({len(mesh_map)} entries)")
            act.set_editor_property("UnitSkeletalMeshes", skel_map)
            act.set_editor_property("UnitIdleAnims", idle_map)
            act.set_editor_property("UnitWalkAnims", walk_map)
            act.set_editor_property("UnitAttackAnims", attack_map)
            unreal.log(f"Re-wired StarSimManager Skeletal ({len(skel_map)} meshes, idle={len(idle_map)}, walk={len(walk_map)}, attack={len(attack_map)})")
            building_map = {}
            for kind_id, bname in BUILDING_NAMES:
                bld_meshes = find_static_meshes(f"/Game/Models/{bname}")
                if bld_meshes:
                    building_map[kind_id] = bld_meshes[0]
            if building_map:
                act.set_editor_property("BuildingStaticMeshes", building_map)
                unreal.log(f"Re-wired StarSimManager.BuildingStaticMeshes ({len(building_map)} entries)")
            for prop_name, bname in FACTION_HQ_NAMES:
                hq_meshes = find_static_meshes(f"/Game/Models/{bname}")
                if hq_meshes:
                    act.set_editor_property(prop_name, hq_meshes[0])
                    unreal.log(f"Re-wired StarSimManager.{prop_name} -> {hq_meshes[0].get_name()}")
            resource_map = {}
            for kind_id, rname in RESOURCE_NAMES:
                res_meshes = find_static_meshes(f"/Game/Models/{rname}")
                if res_meshes:
                    resource_map[kind_id] = res_meshes[0]
            if resource_map:
                act.set_editor_property("ResourceStaticMeshes", resource_map)
                unreal.log(f"Re-wired StarSimManager.ResourceStaticMeshes ({len(resource_map)} entries)")

    unreal.log(f"Reassigned {reassigned} material slots across Sector 09 StaticMeshActors")
    level_sub.save_current_level()
    unreal.EditorAssetLibrary.save_directory("/Game/Materials", only_if_is_dirty=False, recursive=True)
    unreal.log("=== StarSim Sector 09 AAA Upgrade Complete! ===")


if __name__ == "__main__":
    main()
