import os
import unreal

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEVEL_GLB = os.path.join(PROJECT_DIR, "Content", "Levels", "sector09.glb")
MODELS_DIR = os.path.join(PROJECT_DIR, "Content", "Models")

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

# BuildingKind -> normalized faction production GLBs.
# CommandHQ (0) is Vanguard in this map; Axiom/Xenovir HQs are wired separately.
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
# ResourceKind -> normalized resource node GLBs
RESOURCE_NAMES = [
    (0, "resource_ferrite_alloy"),
    (1, "resource_plasma_flux"),
    (2, "resource_resonance_crystal"),
]


def import_glb(filepath, dest_path, dest_name=None):
    task = unreal.AssetImportTask()
    task.filename = filepath
    task.destination_path = dest_path
    if dest_name:
        task.destination_name = dest_name
    task.automated = True
    task.replace_existing = True
    task.save = True

    asset_tools = unreal.AssetToolsHelpers.get_asset_tools()
    asset_tools.import_asset_tasks([task])
    unreal.log(f"Imported {filepath} -> {dest_path} (objects={len(task.imported_object_paths)})")
    return task.imported_object_paths


def find_static_meshes_in_path(package_prefix):
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    assets = reg.get_assets_by_path(package_prefix, recursive=True)
    meshes = []
    for a in assets:
        if str(a.asset_class_path.asset_name) == "StaticMesh":
            obj = a.get_asset()
            if obj:
                meshes.append(obj)
    return meshes


def setup_level():
    unreal.log("=== StarSim Sector 09 UE5 Auto-Setup Starting ===")

    # 1. Import Sector 09 level GLB & 10 Character GLBs
    if unreal.EditorAssetLibrary.does_directory_exist("/Game/Levels/sector09"):
        unreal.EditorAssetLibrary.delete_directory("/Game/Levels/sector09")
    import_glb(LEVEL_GLB, "/Game/Levels")
    for _, uname in UNIT_NAMES:
        glb = os.path.join(MODELS_DIR, f"{uname}.glb")
        if os.path.isfile(glb):
            import_glb(glb, f"/Game/Models/{uname}", uname)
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

    # Save all newly imported assets
    unreal.EditorAssetLibrary.save_directory("/Game/Levels", only_if_is_dirty=False, recursive=True)
    unreal.EditorAssetLibrary.save_directory("/Game/Models", only_if_is_dirty=False, recursive=True)

    # 2. Reset /Game/Maps/Sector09 cleanly (destroy any existing actors if level already exists)
    unreal.EditorAssetLibrary.make_directory("/Game/Maps")
    level_sub = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    editor_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    if unreal.EditorAssetLibrary.does_asset_exist("/Game/Maps/Sector09"):
        level_sub.load_level("/Game/Maps/Sector09")
        for existing in list(editor_sub.get_all_level_actors()):
            editor_sub.destroy_actor(existing)
    elif not level_sub.new_level("/Game/Maps/Sector09"):
        unreal.log_warning("new_level returned False, continuing in current world")

    # 3. Spawn Orbital Twilight Lighting & Volumetric Atmospheric Fog (matching sector09_keyart.jpg)
    sun = editor_sub.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 0, 2400), unreal.Rotator(-38, -32, 0))
    sun.set_actor_label("TwilightSun")
    sun_comp = sun.light_component
    sun_comp.set_intensity(2.6)
    sun_comp.set_light_color(unreal.LinearColor(0.72, 0.84, 1.0, 1.0))
    sun_comp.set_atmosphere_sun_light(True)

    sky = editor_sub.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 1200), unreal.Rotator(0, 0, 0))
    sky.set_actor_label("TwilightSkyLight")
    sky.light_component.set_intensity(0.95)
    sky.light_component.set_light_color(unreal.LinearColor(0.55, 0.68, 0.96, 1.0))

    editor_sub.spawn_actor_from_class(unreal.SkyAtmosphere, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))

    fog = editor_sub.spawn_actor_from_class(unreal.ExponentialHeightFog, unreal.Vector(0, 0, 180), unreal.Rotator(0, 0, 0))
    fog.set_actor_label("BasinAtmosphericFog")
    fog_comp = fog.component
    fog_comp.set_fog_density(0.012)
    fog_comp.set_fog_inscattering_color(unreal.LinearColor(0.055, 0.11, 0.24, 1.0))

    ppv = editor_sub.spawn_actor_from_class(unreal.PostProcessVolume, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    ppv.set_actor_label("Sector09_PostProcess")
    ppv.unbound = True

    # Central glowing cyan Orbital Relay Core point lights + warm amber diagonal bridge & bastion lights (120x84 concept layout)
    relay_light = editor_sub.spawn_actor_from_class(unreal.PointLight, unreal.Vector(0, 0, 460), unreal.Rotator(0, 0, 0))
    relay_light.set_actor_label("RelayCore_CyanLight")
    relay_light.light_component.set_intensity(48000.0)
    relay_light.light_component.set_attenuation_radius(4200.0)
    relay_light.light_component.set_light_color(unreal.LinearColor(0.14, 0.90, 1.0, 1.0))

    relay_chasm = editor_sub.spawn_actor_from_class(unreal.PointLight, unreal.Vector(0, 0, 120), unreal.Rotator(0, 0, 0))
    relay_chasm.set_actor_label("RelayCore_ChasmBounce")
    relay_chasm.light_component.set_intensity(18000.0)
    relay_chasm.light_component.set_attenuation_radius(3400.0)
    relay_chasm.light_component.set_light_color(unreal.LinearColor(0.10, 0.82, 1.0, 1.0))

    for sx in (-1, 1):
        for sy in (-1, 1):
            rl = editor_sub.spawn_actor_from_class(
                unreal.PointLight,
                unreal.Vector(sx * 1840.0, sy * 1840.0, 380.0),
                unreal.Rotator(0, 0, 0),
            )
            rl.set_actor_label(f"DiagBridgeLight_{sx}_{sy}")
            rl.light_component.set_intensity(18000.0)
            rl.light_component.set_attenuation_radius(2200.0)
            rl.light_component.set_light_color(unreal.LinearColor(1.0, 0.54, 0.14, 1.0))
        pl = editor_sub.spawn_actor_from_class(
            unreal.PointLight,
            unreal.Vector(sx * 3200.0, 0.0, 460.0),
            unreal.Rotator(0, 0, 0),
        )
        pl.set_actor_label(f"BastionParapetLight_{sx}")
        pl.light_component.set_intensity(14000.0)
        pl.light_component.set_attenuation_radius(1900.0)
        pl.light_component.set_light_color(unreal.LinearColor(1.0, 0.56, 0.16, 1.0))
        for sy in (-1, 1):
            bl = editor_sub.spawn_actor_from_class(
                unreal.PointLight,
                unreal.Vector(sx * 3200.0, sy * 2400.0, 460.0),
                unreal.Rotator(0, 0, 0),
            )
            bl.set_actor_label(f"BastionCornerLight_{sx}_{sy}")
            bl.light_component.set_intensity(11000.0)
            bl.light_component.set_attenuation_radius(1700.0)
            bl.light_component.set_light_color(unreal.LinearColor(1.0, 0.56, 0.16, 1.0))

    # 4. Spawn imported Sector 09 meshes
    level_meshes = find_static_meshes_in_path("/Game/Levels")
    unreal.log(f"Found {len(level_meshes)} StaticMeshes in /Game/Levels")
    for idx, sm in enumerate(level_meshes):
        actor = editor_sub.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
        actor.set_actor_label(f"Sector09_Mesh_{idx}_{sm.get_name()}")
        smc = actor.static_mesh_component
        smc.set_static_mesh(sm)
        origin, extent = sm.get_bounds().origin, sm.get_bounds().box_extent
        unreal.log(f"  Placed {sm.get_name()}: origin={origin}, extent={extent}")

    # 5. Spawn AStarSimManager & wire UnitStaticMeshes
    mgr_class = unreal.load_class(None, "/Script/StarSim.StarSimManager")
    if mgr_class:
        mgr = editor_sub.spawn_actor_from_class(mgr_class, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
        mgr.set_actor_label("StarSimManager")
        mesh_map = {}
        for kind_id, uname in UNIT_NAMES:
            unit_meshes = find_static_meshes_in_path(f"/Game/Models/{uname}")
            if unit_meshes:
                mesh_map[kind_id] = unit_meshes[0]
                unreal.log(f"  Wired UnitKind {kind_id} ({uname}) -> {unit_meshes[0].get_path_name()} ({len(unit_meshes)} submeshes)")
        mgr.set_editor_property("UnitStaticMeshes", mesh_map)
        building_map = {}
        for kind_id, bname in BUILDING_NAMES:
            bld_meshes = find_static_meshes_in_path(f"/Game/Models/{bname}")
            if bld_meshes:
                building_map[kind_id] = bld_meshes[0]
                unreal.log(f"  Wired BuildingKind {kind_id} ({bname}) -> {bld_meshes[0].get_path_name()} ({len(bld_meshes)} submeshes)")
        mgr.set_editor_property("BuildingStaticMeshes", building_map)
        for prop_name, bname in FACTION_HQ_NAMES:
            hq_meshes = find_static_meshes_in_path(f"/Game/Models/{bname}")
            if hq_meshes:
                mgr.set_editor_property(prop_name, hq_meshes[0])
                unreal.log(f"  Wired {prop_name} ({bname}) -> {hq_meshes[0].get_path_name()}")
        resource_map = {}
        for kind_id, rname in RESOURCE_NAMES:
            res_meshes = find_static_meshes_in_path(f"/Game/Models/{rname}")
            if res_meshes:
                resource_map[kind_id] = res_meshes[0]
                unreal.log(f"  Wired ResourceKind {kind_id} ({rname}) -> {res_meshes[0].get_path_name()} ({len(res_meshes)} submeshes)")
        mgr.set_editor_property("ResourceStaticMeshes", resource_map)
    else:
        unreal.log_error("Could not find /Script/StarSim.StarSimManager! Make sure StarSimEditor compiled first.")

    # 6. Spawn PlayerStart
    ps = editor_sub.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(0, 0, 200), unreal.Rotator(0, 0, 0))
    ps.set_actor_label("Sector09_PlayerStart")

    # 7. Save Sector09.umap
    level_sub.save_current_level()
    unreal.log("=== Saved /Game/Maps/Sector09.umap successfully! ===")


if __name__ == "__main__":
    setup_level()
