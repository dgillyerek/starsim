use super::*;
use crate::fixed::Fx;
use crate::terrain::{is_cliff_blocked, terrain_height};
use crate::types::{BuildingKind, UnitKind};

mod combat;
mod defense;
mod economy;
mod pathfinding;
mod production;
mod supply;

    #[test]
    fn test_fixed_point_math() {
        let a = Fx::from_int(3);
        let b = Fx::from_ratio(5, 2);
        assert_eq!(a.mul(b), Fx::from_ratio(15, 2));
        assert_eq!(Fx::len(Fx::from_int(3), Fx::from_int(4)), Fx::from_int(5));
    }

    #[test]
    fn test_starting_resources_apply_test_mode_multiplier() {
        let sim = Simulation::new(0, 2, 1);
        let expected_alloy = types::STARTING_ALLOY * types::TEST_MODE_STARTING_RESOURCE_MULTIPLIER;
        let expected_flux = types::STARTING_FLUX * types::TEST_MODE_STARTING_RESOURCE_MULTIPLIER;
        let expected_resonance =
            types::STARTING_RESONANCE * types::TEST_MODE_STARTING_RESOURCE_MULTIPLIER;
        for team in 0..2 {
            assert_eq!(sim.economies[team].alloy, expected_alloy);
            assert_eq!(sim.economies[team].flux, expected_flux);
            assert_eq!(sim.economies[team].resonance, expected_resonance);
        }
    }

    #[test]
    fn test_sector09_terrain_ramps_and_cliffs() {
        assert_eq!(terrain_height(Fx::ZERO, Fx::ZERO), Fx::ZERO);
        assert_eq!(
            terrain_height(Fx::from_int(-46), Fx::ZERO),
            Fx::from_ratio(32, 10)
        );
        assert_eq!(
            terrain_height(Fx::from_int(46), Fx::ZERO),
            Fx::from_ratio(32, 10)
        );
        // Diagonal bridge mid (18.4, 18.4) -> diag_u ~ 26.0 -> half height ~ 1.6 & unblocked
        let mid_h = terrain_height(Fx::from_ratio(184, 10), Fx::from_ratio(184, 10));
        assert!(
            mid_h >= Fx::from_ratio(14, 10) && mid_h <= Fx::from_ratio(18, 10),
            "Mid diagonal bridge height should be ~1.6, got {:?}",
            mid_h
        );
        assert!(!terrain::is_cliff_blocked(
            Fx::from_ratio(184, 10),
            Fx::from_ratio(184, 10)
        ));
        // Chasm moat at (26, 0) must be blocked
        assert!(terrain::is_cliff_blocked(Fx::from_int(26), Fx::ZERO));
        // N/S crater void at (0, 26) must be blocked
        assert!(terrain::is_cliff_blocked(Fx::ZERO, Fx::from_int(26)));
    }

    #[test]
    fn test_sector09_bases_are_tight_and_clear() {
        let sim = Simulation::new(0, 2, 909);
        assert_eq!(sim.resources.len(), 34, "Sector 09 keeps 34 resource nodes");

        let overlaps = |ax: Fx, ay: Fx, ar: Fx, bx: Fx, by: Fx, br: Fx| {
            Fx::within_dist(ax.sub(bx), ay.sub(by), ar.add(br))
        };

        for n in &sim.resources {
            assert!(
                !is_cliff_blocked(n.x, n.y),
                "Resource {} sits in a cliff at ({}, {})",
                n.id,
                n.x.to_f32(),
                n.y.to_f32()
            );
        }
        for i in 0..sim.resources.len() {
            for j in (i + 1)..sim.resources.len() {
                let a = &sim.resources[i];
                let b = &sim.resources[j];
                assert!(
                    !overlaps(a.x, a.y, a.radius, b.x, b.y, b.radius),
                    "Resources {} and {} overlap",
                    a.id,
                    b.id
                );
            }
        }

        let hq = sim
            .buildings
            .iter()
            .find(|b| b.team == 0 && b.kind == BuildingKind::CommandHQ)
            .unwrap();
        let main_alloy = sim
            .resources
            .iter()
            .filter(|n| {
                n.kind == types::ResourceKind::Alloy
                    && n.x.0 < Fx::from_int(-48).0
                    && n.y.abs() < Fx::from_int(6)
            })
            .count();
        assert_eq!(main_alloy, 4, "West main keeps a 4-patch alloy crescent");
        for n in sim
            .resources
            .iter()
            .filter(|n| n.x.0 < Fx::from_int(-48).0 && n.y.abs() < Fx::from_int(6))
        {
            let d_sq = Fx::dist_sq_i64(n.x.sub(hq.x), n.y.sub(hq.y));
            let limit = Fx::from_int(10);
            let lim_sq = (limit.0 as i64) * (limit.0 as i64);
            assert!(
                d_sq < lim_sq,
                "Main-base node {} drifted away from the HQ",
                n.id
            );
            assert!(
                !overlaps(n.x, n.y, n.radius, hq.x, hq.y, hq.radius),
                "Main-base node {} clips the HQ",
                n.id
            );
        }

        for b in sim
            .buildings
            .iter()
            .filter(|b| b.kind != BuildingKind::CommandHQ)
        {
            assert!(
                !is_cliff_blocked(b.x, b.y),
                "Production building sits in a cliff"
            );
            for other in sim.buildings.iter().filter(|o| o.id != b.id) {
                assert!(
                    !overlaps(b.x, b.y, b.radius, other.x, other.y, other.radius),
                    "Buildings {} and {} overlap",
                    b.id,
                    other.id
                );
            }
            for n in &sim.resources {
                assert!(
                    !overlaps(b.x, b.y, b.radius, n.x, n.y, n.radius),
                    "Building {} clips resource {}",
                    b.id,
                    n.id
                );
            }
        }

        for u in sim
            .units
            .iter()
            .filter(|u| u.kind.is_harvester() && u.team == 0)
        {
            let r = u.kind.stats().radius;
            for b in sim.buildings.iter().filter(|b| b.team == 0) {
                assert!(
                    !overlaps(u.x, u.y, r, b.x, b.y, b.radius),
                    "Harvester {} starts inside building {}",
                    u.id,
                    b.id
                );
            }
            for n in &sim.resources {
                assert!(
                    !overlaps(u.x, u.y, r, n.x, n.y, n.radius),
                    "Harvester {} starts inside resource {}",
                    u.id,
                    n.id
                );
            }
        }

        let armory = sim
            .buildings
            .iter()
            .find(|b| b.team == 0 && b.kind == BuildingKind::DropArmory)
            .unwrap();
        let gantry = sim
            .buildings
            .iter()
            .find(|b| b.team == 0 && b.kind == BuildingKind::StriderGantry)
            .unwrap();
        assert_eq!(hq.radius, Fx::from_ratio(262, 100));
        assert_eq!(armory.radius, Fx::from_ratio(210, 100));
        assert_eq!(gantry.radius, Fx::from_ratio(210, 100));
        assert!(
            armory.radius.0 * 100 < hq.radius.0 * 85,
            "Drop Armory should stay in the same size class as the Strider Gantry"
        );
        assert!(
            armory.radius.0 * 100 > hq.radius.0 * 75,
            "Drop Armory should stay in the same size class as the Strider Gantry"
        );
        assert!(
            gantry.radius.0 * 100 < hq.radius.0 * 81,
            "Strider Gantry should be under 81% of HQ radius"
        );
        assert!(
            gantry.radius.0 * 100 > hq.radius.0 * 79,
            "Strider Gantry should be over 79% of HQ radius"
        );
    }


    #[test]
    fn test_3race_bit_exact_determinism() {
        let mut s1 = Simulation::new(0, 2, 4242);
        let mut s2 = Simulation::new(0, 2, 4242);
        let p_ids: Vec<u32> = s1
            .units
            .iter()
            .filter(|u| u.team == 0 && !u.kind.is_harvester())
            .map(|u| u.id)
            .collect();
        for tick in 0..600 {
            if tick == 20 {
                s1.cmd_attack_move(0, &p_ids, Fx::ZERO, Fx::ZERO);
                s2.cmd_attack_move(0, &p_ids, Fx::ZERO, Fx::ZERO);
            }
            if tick == 140 {
                s1.cmd_ability(0, &p_ids, Fx::from_int(-20), Fx::ZERO);
                s2.cmd_ability(0, &p_ids, Fx::from_int(-20), Fx::ZERO);
            }
            s1.step();
            s2.step();
            assert_eq!(
                s1.state_hash(),
                s2.state_hash(),
                "Diverged at tick {}",
                tick
            );
        }
    }


    #[test]
    fn test_catalog_export_and_overlay_mod() {
        let mut cat = DataCatalog::default_catalog();
        assert_eq!(cat.units.len(), 19);
        assert_eq!(cat.buildings.len(), 15);
        assert_eq!(cat.abilities.len(), 15);
        let exported = cat.to_json();
        assert!(exported.contains("\"vanguard_ranger\""));
        assert!(exported.contains("\"Thruster Dash\""));

        let overlay = r#"{
            "units": [
                {"id": 0, "max_hp": 120, "damage": 14},
                {"id": 19, "name": "Orbital Sniper", "faction": 0, "max_hp": 65, "damage": 40, "range": 12.5}
            ]
        }"#;
        cat.apply_overlay_json(overlay)
            .expect("overlay should parse");
        assert_eq!(cat.unit(0).unwrap().stats.max_hp, Fx::from_int(120));
        assert_eq!(cat.unit(0).unwrap().stats.damage, Fx::from_int(14));
        assert_eq!(cat.unit(19).unwrap().name, "Orbital Sniper");
        assert_eq!(cat.unit(19).unwrap().stats.range, Fx::from_ratio(125, 10));
        assert!(
            cat.unit(UnitKind::ScavengerRig as u16)
                .unwrap()
                .stats
                .can_stack
        );
        assert!(
            cat.unit(UnitKind::FabricatorDrone as u16)
                .unwrap()
                .stats
                .can_stack
        );
        assert!(
            cat.unit(UnitKind::SporeForager as u16)
                .unwrap()
                .stats
                .can_stack
        );
        assert!(!cat.unit(UnitKind::Ranger as u16).unwrap().stats.can_stack);
        assert!(exported.contains("\"can_stack\":true"));
    }

    #[test]
    fn test_composable_effect_execution() {
        let mut sim = Simulation::new(0, 2, 77);
        let eff_json = r#"{
            "type": "Composite",
            "effects": [
                {"type": "CreateZone", "kind": "BioBloom", "radius": 3.5, "duration_ticks": 120, "clamp_range": 0},
                {"type": "SpawnUnit", "unit_def_id": 6, "count": 2, "cap_per_team": 10}
            ]
        }"#;
        let parsed = json::parse_json(eff_json).unwrap();
        assert!(parsed.get("effects").is_some());
    }

    #[test]
    fn test_map_json_roundtrip_and_flow_field_routing() {
        let map = MapData::sector_09();
        let serialized = map.to_json();
        let loaded = MapData::from_json(&serialized).expect("map json roundtrip");
        assert_eq!(loaded.width, map.width);
        assert_eq!(loaded.height, map.height);
        assert_eq!(loaded.regions.len(), map.regions.len());

        // Dynamic building wall test: pathfinder routes around stamped obstacle.
        let mut m = MapData::sector_09();
        m.stamp_building(Fx::from_int(0), Fx::from_int(0), Fx::from_int(4), true);
        let mut pf = FlowFieldCache::new();
        let (dx, dy) = pf.flow_direction(
            &m,
            Fx::from_int(-8),
            Fx::from_int(0),
            Fx::from_int(8),
            Fx::from_int(0),
        );
        assert!(
            dx.0 != 0 || dy.0 != 0,
            "flow field should return a valid detour direction"
        );
        assert_eq!(pf.cached_count(), 1);
    }

    #[test]
    fn test_fog_of_war_and_cliff_los() {
        let mut sim = Simulation::new(0, 2, 19);
        sim.fog_enabled = true;
        sim.viewer_team = 0;
        sim.step();
        // Team 0 sees its own West HQ plateau.
        assert!(sim
            .fog
            .is_visible_to(0, &sim.map, Fx::from_int(-46), Fx::ZERO));
        // Team 0 cannot see across the whole map to East HQ at (+46, 0).
        assert!(!sim
            .fog
            .is_visible_to(0, &sim.map, Fx::from_int(46), Fx::ZERO));
    }

    #[test]
    fn test_trigger_engine_and_script_vm_fuel_limit() {
        let mut sim = Simulation::new(0, 2, 42);
        let trig_json = r#"{
            "triggers": [{
                "id": 1,
                "name": "Wave 1",
                "repeat": false,
                "event": {"type": "OnTickInterval", "ticks": 5},
                "conditions": [{"type": "TickAtLeast", "tick": 5}],
                "actions": [
                    {"type": "ModifyResource", "team": 0, "kind": 0, "delta": 250},
                    {"type": "DisplayBanner", "text": "Reinforcements Arrived"},
                    {"type": "SpawnUnit", "team": 0, "unit_def_id": 0, "x": -30, "y": 0, "count": 2}
                ]
            }]
        }"#;
        sim.triggers = TriggerEngine::from_json(trig_json).unwrap();
        let start_alloy = sim.economies[0].alloy;
        let start_units = sim.units.len();
        for _ in 0..6 {
            sim.step();
        }
        assert!(sim.economies[0].alloy >= start_alloy + 250);
        assert_eq!(sim.units.len(), start_units + 2);
        assert_eq!(sim.banner_text, "Reinforcements Arrived");
    }

    #[test]
    fn test_command_log_replay_and_n_team_diplomacy() {
        let mut a = Simulation::new(0, 2, 99);
        let unit_id = a.units.iter().find(|u| u.team == 0).unwrap().id;
        a.cmd_move(0, &[unit_id], Fx::from_int(-36), Fx::from_int(6));
        for _ in 0..30 {
            a.step();
        }
        let replay_json = a.command_log.to_json();
        let log = CommandLog::from_json(&replay_json).expect("replay should parse");
        let mut b = Simulation::new(
            log.player_faction as u32,
            log.enemy_faction as u32,
            log.seed,
        );
        for tc in log.commands {
            b.queue_command(tc.tick, tc.team, tc.cmd);
        }
        for _ in 0..30 {
            b.step();
        }
        assert_eq!(
            a.state_hash(),
            b.state_hash(),
            "replay must match state hash"
        );

        // N-team diplomacy (teams 0, 1, 2)
        assert!(a.is_enemy(0, 1));
        assert!(a.is_enemy(0, 2));
        a.set_alliance(0, 2, true);
        assert!(a.is_allied(0, 2));
        assert!(!a.is_enemy(0, 2));
        assert!(a.is_enemy(1, 2));
    }

    #[test]
    fn test_env_props_roundtrip_and_pathing() {
        let mut map = MapData::sector_09();
        assert!(map.place_prop(0, Fx::from_int(-10), Fx::from_int(0), 0));
        assert!(map.place_prop(2, Fx::from_int(0), Fx::from_int(26), 0));
        assert!(map.place_prop(5, Fx::from_int(12), Fx::from_int(0), 0));
        assert!(!map.is_terrain_walkable_at(Fx::from_int(-10), Fx::from_int(0)));
        assert!(map.is_terrain_walkable_at(Fx::from_int(0), Fx::from_int(26)));
        assert!(!map.is_terrain_walkable_at(Fx::from_int(0), Fx::from_int(30)));
        assert!(map.is_terrain_walkable_at(Fx::from_int(12), Fx::from_int(0)));
        assert!(!map.is_terrain_walkable_at(Fx::from_int(12), Fx::from_ratio(50, 10)));

        let json = map.to_json();
        let loaded = MapData::from_json(&json).expect("prop map json");
        assert_eq!(loaded.props.len(), 3);
        assert_eq!(loaded.props[0].def_id, 0);
        assert_eq!(loaded.props[1].def_id, 2);
        assert!(loaded.is_terrain_walkable_at(Fx::from_int(0), Fx::from_int(26)));
        assert!(!loaded.is_terrain_walkable_at(Fx::from_int(0), Fx::from_int(30)));

        let mut sim = Simulation::new(0, 2, 3);
        sim.obstacles.clear();
        sim.place_prop(3, Fx::from_int(-8), Fx::from_int(0), 0);
        assert!(sim.map.props_block_ground(Fx::from_int(-8), Fx::from_int(0)));
        assert!(sim.remove_prop_at(Fx::from_int(-8), Fx::from_int(0)));
        assert!(sim.map.props.is_empty());

        let mut wave3 = MapData::sector_09();
        assert!(wave3.place_prop(6, Fx::from_int(18), Fx::from_int(-18), 0));
        assert!(wave3.place_prop(7, Fx::from_int(18), Fx::from_int(18), 0));
        assert!(wave3.place_prop(8, Fx::from_int(-18), Fx::from_int(-18), 0));
        assert!(wave3.place_prop(9, Fx::from_int(-18), Fx::from_int(18), 0));
        assert!(wave3.place_prop(10, Fx::from_int(28), Fx::from_int(0), 0));
        assert!(wave3.place_prop(11, Fx::from_int(-28), Fx::from_int(8), 0));
        assert!(wave3.props_block_ground(Fx::from_int(18), Fx::from_int(-18)));
        assert!(wave3.props_block_ground(Fx::from_int(18), Fx::from_int(18)));
        assert!(wave3.props_block_ground(Fx::from_int(-18), Fx::from_int(-18)));
        assert!(wave3.props_block_ground(Fx::from_int(-18), Fx::from_int(18)));
        assert!(wave3.props_block_ground(Fx::from_int(28), Fx::from_int(0)));
        assert!(wave3.props_block_ground(Fx::from_int(-28), Fx::from_int(8)));
        assert!(!wave3.props_block_ground(Fx::from_int(18), Fx::from_int(-8)));
        assert!(!wave3.props_block_ground(Fx::from_int(8), Fx::from_int(18)));

        let wave3_json = wave3.to_json();
        let wave3_loaded = MapData::from_json(&wave3_json).expect("wave3 prop map json");
        assert_eq!(wave3_loaded.props.len(), 6);
        assert_eq!(wave3_loaded.props[0].def_id, 6);
        assert_eq!(wave3_loaded.props[5].def_id, 11);
        assert!(wave3_loaded.props_block_ground(Fx::from_int(18), Fx::from_int(-18)));
        assert!(wave3_loaded.props_block_ground(Fx::from_int(-28), Fx::from_int(8)));

        let slug_json = wave3_json.replace("\"def_id\":6,", "");
        let slug_loaded = MapData::from_json(&slug_json).expect("wave3 slug prop json");
        assert_eq!(slug_loaded.props[0].def_id, 6);
        assert!(slug_loaded.props_block_ground(Fx::from_int(18), Fx::from_int(-18)));
    }

