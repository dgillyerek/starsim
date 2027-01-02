use super::economy::west_node;
use crate::terrain::terrain_height;
use crate::types::{UnitKind, ZoneKind, CONSTRUCT_START_HP_PCT, TRAIN_QUEUE_CAP};
use crate::*;

    #[test]
    fn test_hq_training_and_3resource_upgrades() {
        let mut sim = Simulation::new(0, 2, 404);
        let before_units = sim.alive_counts().0;
        assert!(sim.cmd_train(0, UnitKind::Ranger as u8));
        assert!(
            sim.cmd_upgrade(0, 0),
            "Should afford Lv1 Weapons upgrade (70 Alloy, 45 Flux, 35 Res)"
        );
        assert_eq!(sim.economies[0].weapon_level, 1);
        for _ in 0..240 {
            sim.step();
        }
        assert!(
            sim.alive_counts().0 > before_units,
            "HQ should spawn newly trained unit"
        );
    }

    #[test]
    fn test_vanguard_production_buildings_in_sector09() {
        let sim = Simulation::new(0, 2, 505);
        let hq = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::CommandHQ)
            .expect("Vanguard HQ");
        let armory = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::DropArmory)
            .expect("Vanguard Drop Armory");
        let gantry = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::StriderGantry)
            .expect("Vanguard Strider Gantry");
        assert_eq!(
            hq.radius,
            BuildingKind::CommandHQ.stats(Faction::Vanguard).radius
        );
        assert_eq!(armory.max_hp, Fx::from_int(1100));
        assert_eq!(gantry.max_hp, Fx::from_int(1300));
        assert!(armory.y.0 > 0, "Drop Armory should sit north of HQ");
        assert!(gantry.y.0 < 0, "Strider Gantry should sit south of HQ");

        let mut sim = sim;
        assert!(sim.cmd_train(0, UnitKind::Ranger as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::DropArmory && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "T1 Ranger should queue on the Drop Armory"
        );
        sim.economies[0].alloy = 400;
        sim.economies[0].flux = 200;
        sim.economies[0].resonance = 80;
        assert!(sim.cmd_train(0, UnitKind::Valkyrie as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::StriderGantry && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "T3 Valkyrie should queue on the Strider Gantry"
        );
        assert!(sim.cmd_train(0, UnitKind::ScavengerRig as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::CommandHQ && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "Harvesters should still queue on Command HQ"
        );
    }

    #[test]
    fn test_axiom_production_buildings_in_sector09() {
        let sim = Simulation::new(1, 0, 606);
        let hq = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::CommandHQ)
            .expect("Axiom HQ");
        let compiler = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::ChassisCompiler)
            .expect("Axiom Chassis Compiler");
        let forge = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::SingularityForge)
            .expect("Axiom Singularity Forge");
        assert_eq!(
            hq.radius,
            BuildingKind::CommandHQ.stats(Faction::Axiom).radius
        );
        assert_eq!(compiler.max_hp, Fx::from_int(1100));
        assert_eq!(compiler.max_shield, Fx::from_int(280));
        assert_eq!(forge.max_hp, Fx::from_int(1300));
        assert_eq!(forge.max_shield, Fx::from_int(320));
        assert!(compiler.y.0 > 0, "Chassis Compiler should sit north of HQ");
        assert!(forge.y.0 < 0, "Singularity Forge should sit south of HQ");

        let mut sim = sim;
        assert!(sim.cmd_train(0, UnitKind::VectorDrone as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::ChassisCompiler && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "T1 Vector Drone should queue on the Chassis Compiler"
        );
        sim.economies[0].alloy = 600;
        sim.economies[0].flux = 240;
        sim.economies[0].resonance = 160;
        assert!(sim.cmd_train(0, UnitKind::NaniteWeaver as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::SingularityForge && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "T3 Nanite Weaver should queue on the Singularity Forge"
        );
        assert!(sim.cmd_train(0, UnitKind::PrismObelisk as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::SingularityForge && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            2,
            "T3 Prism Obelisk should queue on the Singularity Forge"
        );
        assert!(sim.cmd_train(0, UnitKind::FabricatorDrone as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::CommandHQ && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "Harvesters should still queue on Command HQ"
        );

        if let Some(compiler) = sim
            .buildings
            .iter_mut()
            .find(|b| b.kind == BuildingKind::ChassisCompiler && b.team == 0)
        {
            compiler.alive = false;
        }
        sim.economies[0].alloy = 600;
        sim.economies[0].flux = 240;
        sim.economies[0].resonance = 160;
        assert!(sim.cmd_train(0, UnitKind::Tessera as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::CommandHQ && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            2,
            "T2 Tessera should fall back to Command HQ when the Chassis Compiler is destroyed"
        );
    }

    #[test]
    fn test_xenovir_production_buildings_in_sector09() {
        let sim = Simulation::new(2, 1, 707);
        let hq = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::CommandHQ)
            .expect("Xenovir HQ");
        let polyp = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::GestationPolyp)
            .expect("Xenovir Gestation Polyp");
        let pit = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::ChrysalisPit)
            .expect("Xenovir Chrysalis Pit");
        assert_eq!(
            hq.radius,
            BuildingKind::CommandHQ.stats(Faction::Xenovir).radius
        );
        assert_eq!(polyp.max_hp, Fx::from_int(1100));
        assert_eq!(pit.max_hp, Fx::from_int(1300));
        assert!(polyp.y.0 > 0, "Gestation Polyp should sit north of HQ");
        assert!(pit.y.0 < 0, "Chrysalis Pit should sit south of HQ");

        let mut sim = sim;
        assert!(sim.cmd_train(0, UnitKind::NyxLasher as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::GestationPolyp && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "T1 Nyx Lasher should queue on the Gestation Polyp"
        );
        sim.economies[0].alloy = 600;
        sim.economies[0].flux = 240;
        sim.economies[0].resonance = 160;
        assert!(sim.cmd_train(0, UnitKind::MawLeviathan as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::ChrysalisPit && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "T3 Maw Leviathan should queue on the Chrysalis Pit"
        );
        assert!(sim.cmd_train(0, UnitKind::VeilCantor as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::ChrysalisPit && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            2,
            "T3 Veil Cantor should queue on the Chrysalis Pit"
        );
        assert!(sim.cmd_train(0, UnitKind::SporeForager as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::CommandHQ && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "Harvesters should still queue on Command HQ"
        );

        if let Some(polyp) = sim
            .buildings
            .iter_mut()
            .find(|b| b.kind == BuildingKind::GestationPolyp && b.team == 0)
        {
            polyp.alive = false;
        }
        assert!(sim.cmd_train(0, UnitKind::VesperSlinger as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::CommandHQ && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            2,
            "T2 Vesper Slinger should fall back to Command HQ when the Gestation Polyp is destroyed"
        );
    }


    fn finish_latest_construction(sim: &mut Simulation, kind: BuildingKind) {
        let id = sim
            .buildings
            .iter()
            .filter(|b| b.alive && b.team == 0 && b.kind == kind)
            .map(|b| b.id)
            .max()
            .expect("constructed building");
        for _ in 0..2400 {
            if sim.buildings.iter().any(|b| b.id == id && b.is_complete()) {
                return;
            }
            sim.step();
        }
        panic!("construction of {:?} did not finish", kind);
    }

    fn player_building_id(sim: &Simulation, kind: BuildingKind) -> u32 {
        sim.buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == kind)
            .unwrap_or_else(|| panic!("missing player building {:?}", kind))
            .id
    }

    #[test]
    fn test_per_building_multi_unit_queue_and_completion_order() {
        let mut sim = Simulation::new(0, 2, 808);
        sim.economies[0].alloy = 800;
        sim.economies[0].flux = 200;
        let armory_id = player_building_id(&sim, BuildingKind::DropArmory);

        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id));
        assert!(sim.cmd_train_at(0, UnitKind::Aegis as u8, armory_id));
        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id));
        {
            let armory = sim.buildings.iter().find(|b| b.id == armory_id).unwrap();
            assert_eq!(armory.train_queue.len(), 3);
            assert_eq!(armory.train_queue[0], UnitKind::Ranger);
            assert_eq!(armory.train_queue[1], UnitKind::Aegis);
            assert_eq!(armory.train_queue[2], UnitKind::Ranger);
        }

        let rangers_before = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind == UnitKind::Ranger)
            .count();
        let aegis_before = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind == UnitKind::Aegis)
            .count();

        for _ in 0..UnitKind::Ranger.cost().train_ticks {
            sim.step();
        }
        let rangers_mid = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind == UnitKind::Ranger)
            .count();
        assert_eq!(
            rangers_mid,
            rangers_before + 1,
            "First queued Ranger should finish first"
        );
        {
            let armory = sim.buildings.iter().find(|b| b.id == armory_id).unwrap();
            assert_eq!(armory.train_queue.first().copied(), Some(UnitKind::Aegis));
        }

        for _ in 0..UnitKind::Aegis.cost().train_ticks {
            sim.step();
        }
        let aegis_after = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind == UnitKind::Aegis)
            .count();
        assert_eq!(
            aegis_after,
            aegis_before + 1,
            "Aegis should complete second"
        );
        {
            let armory = sim.buildings.iter().find(|b| b.id == armory_id).unwrap();
            assert_eq!(armory.train_queue.first().copied(), Some(UnitKind::Ranger));
        }
    }

    #[test]
    fn test_train_at_selected_building_and_shortest_queue_routing() {
        let mut sim = Simulation::new(0, 2, 809);
        sim.economies[0].alloy = 1200;
        sim.economies[0].flux = 400;
        sim.economies[0].resonance = 80;
        let first_armory = player_building_id(&sim, BuildingKind::DropArmory);
        assert!(sim.cmd_build(
            0,
            BuildingKind::DropArmory as u8,
            Fx::from_int(-40),
            Fx::from_int(12)
        ));
        finish_latest_construction(&mut sim, BuildingKind::DropArmory);
        let second_armory = sim
            .buildings
            .iter()
            .filter(|b| b.alive && b.team == 0 && b.kind == BuildingKind::DropArmory)
            .map(|b| b.id)
            .find(|id| *id != first_armory)
            .expect("second Drop Armory");

        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, second_armory));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.id == first_armory)
                .unwrap()
                .train_queue
                .len(),
            0,
            "Selected-building train must not leak onto the other Armory"
        );
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.id == second_armory)
                .unwrap()
                .train_queue
                .len(),
            1
        );

        assert!(!sim.cmd_train_at(0, UnitKind::Valkyrie as u8, second_armory));
        assert!(!sim.cmd_train_at(0, UnitKind::ScavengerRig as u8, second_armory));

        assert!(sim.cmd_train(0, UnitKind::Ranger as u8));
        let first_len = sim
            .buildings
            .iter()
            .find(|b| b.id == first_armory)
            .unwrap()
            .train_queue
            .len();
        let second_len = sim
            .buildings
            .iter()
            .find(|b| b.id == second_armory)
            .unwrap()
            .train_queue
            .len();
        assert_eq!(first_len, 1, "Global train should pick the empty Armory");
        assert_eq!(second_len, 1);
    }

    #[test]
    fn test_cancel_train_refunds_and_advances_queue() {
        let mut sim = Simulation::new(0, 2, 810);
        sim.economies[0].alloy = 400;
        let armory_id = player_building_id(&sim, BuildingKind::DropArmory);
        let alloy_before = sim.economies[0].alloy;
        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id));
        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id));
        assert_eq!(sim.economies[0].alloy, alloy_before - 130);
        assert!(sim.cmd_cancel_train(0, armory_id, 0));
        assert_eq!(sim.economies[0].alloy, alloy_before - 65);
        let armory = sim.buildings.iter().find(|b| b.id == armory_id).unwrap();
        assert_eq!(armory.train_queue.len(), 1);
        assert_eq!(armory.train_ticks_left, 0);
    }

    #[test]
    fn test_build_extra_production_buildings() {
        let mut sim = Simulation::new(0, 2, 811);
        sim.economies[0].alloy = 800;
        sim.economies[0].flux = 400;
        sim.economies[0].resonance = 120;
        let before = sim
            .buildings
            .iter()
            .filter(|b| b.alive && b.team == 0 && b.kind == BuildingKind::DropArmory)
            .count();
        assert!(sim.cmd_build(
            0,
            BuildingKind::DropArmory as u8,
            Fx::from_int(-40),
            Fx::from_int(12)
        ));
        let unfinished = sim
            .buildings
            .iter()
            .find(|b| {
                b.alive
                    && b.team == 0
                    && b.kind == BuildingKind::DropArmory
                    && b.x == Fx::from_int(-40)
                    && b.y == Fx::from_int(12)
            })
            .expect("placed extra armory site");
        assert!(
            !unfinished.is_complete(),
            "new production buildings must start under construction"
        );
        assert!(
            unfinished.hp < unfinished.max_hp,
            "under-construction buildings start below max HP"
        );
        assert!(
            !sim.cmd_train_at(0, UnitKind::Aegis as u8, unfinished.id),
            "unfinished buildings cannot train"
        );
        finish_latest_construction(&mut sim, BuildingKind::DropArmory);
        let after = sim
            .buildings
            .iter()
            .filter(|b| b.alive && b.team == 0 && b.kind == BuildingKind::DropArmory)
            .count();
        assert_eq!(after, before + 1);
        assert!(!sim.cmd_build(
            0,
            BuildingKind::ChassisCompiler as u8,
            Fx::from_int(-40),
            Fx::from_int(-12)
        ));
        assert!(!sim.cmd_build(
            0,
            BuildingKind::CommandHQ as u8,
            Fx::from_int(-40),
            Fx::from_int(-12)
        ));
        assert!(!sim.cmd_build(0, BuildingKind::DropArmory as u8, Fx::ZERO, Fx::ZERO));

        let extra_id = sim
            .buildings
            .iter()
            .find(|b| {
                b.alive
                    && b.team == 0
                    && b.kind == BuildingKind::DropArmory
                    && b.y == Fx::from_int(12)
                    && b.x == Fx::from_int(-40)
            })
            .expect("placed extra armory")
            .id;
        assert!(sim.cmd_train_at(0, UnitKind::Aegis as u8, extra_id));
        assert!(sim.cmd_build(
            0,
            BuildingKind::StriderGantry as u8,
            Fx::from_int(-40),
            Fx::from_int(-12)
        ));
        finish_latest_construction(&mut sim, BuildingKind::StriderGantry);
        let gantry_id = sim
            .buildings
            .iter()
            .find(|b| {
                b.alive
                    && b.team == 0
                    && b.kind == BuildingKind::StriderGantry
                    && b.y == Fx::from_int(-12)
                    && b.x == Fx::from_int(-40)
            })
            .expect("placed extra gantry")
            .id;
        assert!(sim.cmd_train_at(0, UnitKind::Valkyrie as u8, gantry_id));
    }


    #[test]
    fn test_worker_construction_and_hp_ramp() {
        // Axiom uses FabricatorDrone fire-and-forget beacon seeding + HP ramp while self-compiling.
        let mut sim = Simulation::new(1, 0, 901);
        sim.economies[0].alloy = 800;
        sim.economies[0].flux = 400;
        let worker_id = sim
            .units
            .iter()
            .find(|u| u.alive && u.team == 0 && u.kind == UnitKind::FabricatorDrone)
            .unwrap()
            .id;
        assert!(sim.cmd_build_with_workers(
            0,
            BuildingKind::ChassisCompiler as u8,
            Fx::from_int(-40),
            Fx::from_int(12),
            &[worker_id]
        ));
        let site = sim
            .buildings
            .iter()
            .find(|b| b.team == 0 && b.kind == BuildingKind::ChassisCompiler && !b.is_complete())
            .cloned()
            .expect("construction site");
        assert_eq!(site.builder_id, Some(worker_id));
        assert!(!site.build_seeded);
        let start_hp = site.max_hp.mul(Fx::from_ratio(CONSTRUCT_START_HP_PCT, 100));
        assert_eq!(site.hp, start_hp);
        assert!(matches!(
            sim.units.iter().find(|u| u.id == worker_id).unwrap().order,
            Order::Build { building_id } if building_id == site.id
        ));

        let mut saw_ramp = false;
        let mut saw_released_early = false;
        let mut finished = false;
        for _ in 0..2400 {
            sim.step();
            let b = sim.buildings.iter().find(|b| b.id == site.id).unwrap();
            if b.build_seeded && !b.is_complete() {
                let w = sim.units.iter().find(|u| u.id == worker_id).unwrap();
                if matches!(w.order, Order::Idle) {
                    saw_released_early = true;
                }
            }
            if !b.is_complete() && b.hp > start_hp && b.hp < b.max_hp {
                saw_ramp = true;
            }
            if b.is_complete() {
                finished = true;
                assert_eq!(b.hp, b.max_hp);
                break;
            }
        }
        assert!(
            saw_released_early,
            "Axiom FabricatorDrone should be released immediately after seeding"
        );
        assert!(saw_ramp, "construction HP should ramp between 10% and 100%");
        assert!(finished, "Chassis Compiler should self-compile to completion");
        assert!(sim.cmd_train_at(0, UnitKind::VectorDrone as u8, site.id));
    }

    #[test]
    fn test_cancel_construction_refunds_and_releases_worker() {
        let mut sim = Simulation::new(1, 0, 902);
        sim.economies[0].alloy = 400;
        sim.economies[0].flux = 80;
        let alloy_before = sim.economies[0].alloy;
        let flux_before = sim.economies[0].flux;
        assert!(sim.cmd_build(
            0,
            BuildingKind::ChassisCompiler as u8,
            Fx::from_int(-40),
            Fx::from_int(12)
        ));
        let site_id = sim
            .buildings
            .iter()
            .find(|b| b.team == 0 && b.kind == BuildingKind::ChassisCompiler && !b.is_complete())
            .unwrap()
            .id;
        let builder = sim
            .buildings
            .iter()
            .find(|b| b.id == site_id)
            .unwrap()
            .builder_id
            .unwrap();
        assert_eq!(sim.economies[0].alloy, alloy_before - 150);
        assert!(sim.cmd_cancel_build(0, site_id));
        assert!(
            !sim.buildings.iter().any(|b| b.id == site_id && b.alive),
            "canceled site must be removed"
        );
        assert_eq!(sim.economies[0].alloy, alloy_before - 150 + 112);
        assert_eq!(sim.economies[0].flux, flux_before - 40 + 30);
        let worker = sim.units.iter().find(|u| u.id == builder).unwrap();
        assert!(
            !matches!(worker.order, Order::Build { .. }),
            "cancel must release the builder"
        );
    }

    #[test]
    fn test_shift_command_queue_advances_in_order() {
        let mut sim = Simulation::new(0, 2, 903);
        sim.units.clear();
        sim.obstacles.clear();
        sim.buildings.clear();
        sim.units.push(Unit::new(
            1,
            0,
            UnitKind::Ranger,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        sim.cmd_move(0, &[1], Fx::from_int(4), Fx::ZERO);
        sim.cmd_move_queued(0, &[1], Fx::from_int(4), Fx::from_int(4), true);
        sim.cmd_attack_move_queued(0, &[1], Fx::from_int(-3), Fx::from_int(4), true);
        {
            let u = &sim.units[0];
            assert!(
                matches!(u.order, Order::Move { x, y } if x == Fx::from_int(4) && y == Fx::ZERO)
            );
            assert_eq!(u.order_queue.len(), 2);
        }

        let mut reached_second = false;
        for _ in 0..240 {
            sim.step();
            let u = &sim.units[0];
            if matches!(u.order, Order::Move { x, y } if x == Fx::from_int(4) && y == Fx::from_int(4))
            {
                reached_second = true;
                break;
            }
        }
        assert!(
            reached_second,
            "unit should advance to the second queued waypoint"
        );

        sim.cmd_move(0, &[1], Fx::from_int(-2), Fx::ZERO);
        assert!(
            sim.units[0].order_queue.is_empty(),
            "an unshifted order must clear the queue"
        );
    }

    #[test]
    fn test_building_rally_and_harvester_resource_rally() {
        let mut sim = Simulation::new(0, 2, 904);
        sim.economies[0].alloy = 400;
        let hq_id = player_building_id(&sim, BuildingKind::CommandHQ);
        let armory_id = player_building_id(&sim, BuildingKind::DropArmory);
        assert!(sim.cmd_set_rally(0, armory_id, Fx::from_int(-30), Fx::from_int(6), 0));
        {
            let armory = sim.buildings.iter().find(|b| b.id == armory_id).unwrap();
            assert!(armory.rally_set);
            assert_eq!(armory.rally_x, Fx::from_int(-30));
            assert_eq!(armory.rally_y, Fx::from_int(6));
        }
        let ranger_ids_before: Vec<u32> = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind == UnitKind::Ranger)
            .map(|u| u.id)
            .collect();
        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id));
        for _ in 0..UnitKind::Ranger.cost().train_ticks {
            sim.step();
        }
        let trained_id = sim
            .units
            .iter()
            .find(|u| {
                u.alive
                    && u.team == 0
                    && u.kind == UnitKind::Ranger
                    && !ranger_ids_before.contains(&u.id)
            })
            .expect("trained ranger")
            .id;
        wait_until_unit_emerged(&mut sim, trained_id);
        let trained = sim.units.iter().find(|u| u.id == trained_id).unwrap();
        assert!(
            matches!(trained.order, Order::Move { x, y } if x == Fx::from_int(-30) && y == Fx::from_int(6)),
            "newly trained combat unit should follow the building rally, got {:?}",
            trained.order
        );

        let node_id = west_node(&sim, crate::types::ResourceKind::Alloy);
        let node = sim.resources.iter().find(|n| n.id == node_id).unwrap();
        let nx = node.x;
        let ny = node.y;
        assert!(sim.cmd_set_rally(0, hq_id, nx, ny, node_id));
        let harvesters_before: Vec<u32> = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind.is_harvester())
            .map(|u| u.id)
            .collect();
        assert!(sim.cmd_train_at(0, UnitKind::ScavengerRig as u8, hq_id));
        for _ in 0..UnitKind::ScavengerRig.cost().train_ticks {
            sim.step();
        }
        let new_harvester_id = sim
            .units
            .iter()
            .find(|u| {
                u.alive
                    && u.team == 0
                    && u.kind.is_harvester()
                    && !harvesters_before.contains(&u.id)
            })
            .expect("trained harvester")
            .id;
        wait_until_unit_emerged(&mut sim, new_harvester_id);
        let new_harvester = sim.units.iter().find(|u| u.id == new_harvester_id).unwrap();
        match new_harvester.order {
            Order::Gather { node_id: nid } => {
                let assigned = sim.resources.iter().find(|n| n.id == nid).unwrap();
                assert_eq!(
                    assigned.kind,
                    crate::types::ResourceKind::Alloy,
                    "harvester rallied onto an alloy node should gather alloy"
                );
            }
            other => panic!("rallied harvester should gather, got {other:?}"),
        }
    }

    fn wait_until_unit_emerged(sim: &mut Simulation, unit_id: u32) {
        for _ in 0..crate::economy::BUILDING_EXIT_TIMEOUT_TICKS + 8 {
            let done = sim
                .units
                .iter()
                .find(|u| u.id == unit_id)
                .map(|u| u.alive && !u.is_exiting_building())
                .unwrap_or(false);
            if done {
                return;
            }
            sim.step();
        }
        panic!("unit {unit_id} did not finish emerging from its production building");
    }

    #[test]
    fn test_valkyrie_walks_out_of_strider_gantry() {
        let mut sim = Simulation::new(0, 2, 1201);
        sim.economies[0].alloy = 800;
        sim.economies[0].flux = 400;
        sim.economies[0].resonance = 120;
        let gantry_id = player_building_id(&sim, BuildingKind::StriderGantry);
        let gantry = sim.buildings.iter().find(|b| b.id == gantry_id).unwrap();
        let gx = gantry.x;
        let gy = gantry.y;
        let gr = gantry.radius;
        let before: Vec<u32> = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind == UnitKind::Valkyrie)
            .map(|u| u.id)
            .collect();
        assert!(sim.cmd_train_at(0, UnitKind::Valkyrie as u8, gantry_id));
        for _ in 0..UnitKind::Valkyrie.cost().train_ticks {
            sim.step();
        }
        let valk = sim
            .units
            .iter()
            .find(|u| {
                u.alive && u.team == 0 && u.kind == UnitKind::Valkyrie && !before.contains(&u.id)
            })
            .expect("trained valkyrie");
        let valk_id = valk.id;
        assert_eq!(valk.exiting_building_id, Some(gantry_id));
        assert!(
            Fx::within_dist(valk.x.sub(gx), valk.y.sub(gy), Fx::from_ratio(5, 100)),
            "Valkyrie should spawn centered on the Strider Gantry bay pad"
        );
        assert!(
            valk.exit_target_x == gx && valk.exit_target_y != gy,
            "Valkyrie should exit along an open +/-Y gantry side, got ({}, {}) vs gantry ({}, {})",
            valk.exit_target_x.to_f32(),
            valk.exit_target_y.to_f32(),
            gx.to_f32(),
            gy.to_f32()
        );
        assert_eq!(valk.facing, 0);

        let mut last_dist = Fx::len(valk.x.sub(gx), valk.y.sub(gy));
        let mut walked_out = false;
        for _ in 0..crate::economy::BUILDING_EXIT_TIMEOUT_TICKS {
            sim.step();
            let u = sim.units.iter().find(|u| u.id == valk_id).unwrap();
            assert!(u.alive, "emerging Valkyrie must not die or despawn");
            let dist = Fx::len(u.x.sub(gx), u.y.sub(gy));
            if u.is_exiting_building() {
                assert!(
                    dist.0 + 8 >= last_dist.0,
                    "Valkyrie should walk outward while exiting, dist {} -> {}",
                    last_dist.to_f32(),
                    dist.to_f32()
                );
            }
            last_dist = dist;
            if !u.is_exiting_building() {
                walked_out = true;
                assert!(
                    !Fx::within_dist(
                        u.x.sub(gx),
                        u.y.sub(gy),
                        gr.add(UnitKind::Valkyrie.stats().radius)
                            .sub(Fx::from_ratio(8, 100))
                    ),
                    "Valkyrie should finish outside the gantry collision ring"
                );
                break;
            }
        }
        assert!(walked_out, "Valkyrie never cleared the Strider Gantry");
    }

    #[test]
    fn test_strider_gantry_rally_chooses_open_side_and_blocks_supports() {
        let mut sim = Simulation::new(0, 2, 1204);
        sim.economies[0].alloy = 1600;
        sim.economies[0].flux = 800;
        sim.economies[0].resonance = 300;
        let gantry_id = player_building_id(&sim, BuildingKind::StriderGantry);
        let (gx, gy, gr) = {
            let g = sim.buildings.iter().find(|b| b.id == gantry_id).unwrap();
            (g.x, g.y, g.radius)
        };

        // Rally to +Y side -> unit should exit toward +Y
        assert!(sim.cmd_set_rally(0, gantry_id, gx.add(Fx::from_int(8)), gy.add(Fx::from_int(10)), 0));
        let before: Vec<u32> = sim.units.iter().map(|u| u.id).collect();
        assert!(sim.cmd_train_at(0, UnitKind::Valkyrie as u8, gantry_id));
        for _ in 0..UnitKind::Valkyrie.cost().train_ticks {
            sim.step();
        }
        let u_pos = sim.units.iter().find(|u| !before.contains(&u.id)).unwrap();
        assert!(
            u_pos.exit_target_y > gy,
            "expected +Y exit for north rally, got {}",
            u_pos.exit_target_y.to_f32()
        );
        let u_pos_id = u_pos.id;

        // Command unit directly into the +X gantry support; it must not clip through.
        let support_x = gx.add(gr.mul(Fx::from_ratio(76, 100)));
        let support_r = gr.mul(Fx::from_ratio(22, 100));
        let min_sep = support_r
            .add(UnitKind::Valkyrie.stats().radius)
            .sub(Fx::from_ratio(4, 100));
        sim.cmd_move(0, &[u_pos_id], gx.add(Fx::from_int(10)), gy);
        for _ in 0..20 {
            sim.step();
            let u = sim.units.iter().find(|u| u.id == u_pos_id).unwrap();
            if u.exiting_building_id == Some(gantry_id) {
                assert!(
                    !Fx::within_dist(u.x.sub(support_x), u.y.sub(gy), min_sep),
                    "unit clipped through +X Strider Gantry support"
                );
            }
        }

        // Rally to -Y side -> next unit should exit toward -Y
        assert!(sim.cmd_set_rally(0, gantry_id, gx.add(Fx::from_int(8)), gy.sub(Fx::from_int(10)), 0));
        let before2: Vec<u32> = sim.units.iter().map(|u| u.id).collect();
        assert!(sim.cmd_train_at(0, UnitKind::Argus as u8, gantry_id));
        for _ in 0..UnitKind::Argus.cost().train_ticks {
            sim.step();
        }
        let u_neg = sim.units.iter().find(|u| !before2.contains(&u.id)).unwrap();
        assert!(
            u_neg.exit_target_y < gy,
            "expected -Y exit for south rally, got {}",
            u_neg.exit_target_y.to_f32()
        );
    }

    #[test]
    fn test_axiom_harvester_drives_out_of_hq_ramp_and_gathers() {
        let mut sim = Simulation::new(1, 0, 1202);
        sim.economies[0].alloy = 400;
        let hq_id = player_building_id(&sim, BuildingKind::CommandHQ);
        let hq = sim.buildings.iter().find(|b| b.id == hq_id).unwrap();
        let hx = hq.x;
        let hy = hq.y;
        let hr = hq.radius;
        let before: Vec<u32> = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind == UnitKind::FabricatorDrone)
            .map(|u| u.id)
            .collect();
        assert!(sim.cmd_train_at(0, UnitKind::FabricatorDrone as u8, hq_id));
        for _ in 0..UnitKind::FabricatorDrone.cost().train_ticks {
            sim.step();
        }
        let drone = sim
            .units
            .iter()
            .find(|u| {
                u.alive
                    && u.team == 0
                    && u.kind == UnitKind::FabricatorDrone
                    && !before.contains(&u.id)
            })
            .expect("trained fabricator");
        let drone_id = drone.id;
        assert_eq!(drone.exiting_building_id, Some(hq_id));
        assert!(
            Fx::within_dist(drone.x.sub(hx), drone.y.sub(hy), hr),
            "Axiom harvester should spawn on the Consensus Spire ramp"
        );
        assert!(
            drone.x > hx,
            "west-team Axiom harvester should spawn toward the +X HQ ramp"
        );

        wait_until_unit_emerged(&mut sim, drone_id);
        let drone = sim.units.iter().find(|u| u.id == drone_id).unwrap();
        assert!(
            !Fx::within_dist(
                drone.x.sub(hx),
                drone.y.sub(hy),
                hr.add(UnitKind::FabricatorDrone.stats().radius)
                    .sub(Fx::from_ratio(8, 100))
            ),
            "Axiom harvester should drive clear of the HQ ramp"
        );
        match drone.order {
            Order::Gather { node_id } => {
                let node = sim.resources.iter().find(|n| n.id == node_id).unwrap();
                assert!(
                    node.amount > 0,
                    "auto-gather should pick a live resource node"
                );
            }
            other => panic!(
                "Axiom harvester should gather after emerging from the HQ ramp, got {other:?}"
            ),
        }
    }

    #[test]
    fn test_rally_orders_apply_after_building_exit() {
        let mut sim = Simulation::new(0, 2, 1203);
        sim.economies[0].alloy = 400;
        let armory_id = player_building_id(&sim, BuildingKind::DropArmory);
        assert!(sim.cmd_set_rally(0, armory_id, Fx::from_int(-28), Fx::from_int(4), 0));
        let before: Vec<u32> = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind == UnitKind::Ranger)
            .map(|u| u.id)
            .collect();
        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id));
        for _ in 0..UnitKind::Ranger.cost().train_ticks {
            sim.step();
        }
        let ranger_id = sim
            .units
            .iter()
            .find(|u| {
                u.alive && u.team == 0 && u.kind == UnitKind::Ranger && !before.contains(&u.id)
            })
            .expect("trained ranger")
            .id;
        {
            let ranger = sim.units.iter().find(|u| u.id == ranger_id).unwrap();
            assert!(ranger.is_exiting_building());
            assert!(
                matches!(ranger.order, Order::Move { x, y } if x == ranger.exit_target_x && y == ranger.exit_target_y),
                "while emerging, the unit should walk the bay exit first"
            );
        }
        wait_until_unit_emerged(&mut sim, ranger_id);
        let ranger = sim.units.iter().find(|u| u.id == ranger_id).unwrap();
        assert!(
            matches!(ranger.order, Order::Move { x, y } if x == Fx::from_int(-28) && y == Fx::from_int(4)),
            "rally Move should apply after the unit emerges, got {:?}",
            ranger.order
        );

        sim.cmd_attack_move(0, &[ranger_id], Fx::from_int(-20), Fx::from_int(2));
        assert!(matches!(
            sim.units.iter().find(|u| u.id == ranger_id).unwrap().order,
            Order::AttackMove { .. }
        ));
    }

    #[test]
    fn test_supply_enforcement_and_release() {
        let mut sim = Simulation::new(0, 2, 905);
        // This supply scenario runs well past the 1-minute AI attack timer.
        // Keep enemy waves from interrupting the construction half of the test.
        sim.tuning.ai_aggressiveness = Fx::ZERO;
        assert_eq!(sim.supply_cap(0), 36, "HQ 20 + T1/T2 8 + T3 8");
        let start_used = sim.supply_used(0);
        assert!(start_used > 0);
        assert!(start_used <= sim.supply_cap(0));

        sim.economies[0].alloy = 4000;
        sim.economies[0].flux = 2000;
        sim.economies[0].resonance = 800;
        let armory_id = player_building_id(&sim, BuildingKind::DropArmory);

        // Fill remaining supply with 1-supply Rangers.
        let mut guard = 0;
        while sim.supply_used(0) < sim.supply_cap(0) && guard < 40 {
            if !sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id) {
                // Queue may be full; finish a unit and keep going.
                for _ in 0..UnitKind::Ranger.cost().train_ticks {
                    sim.step();
                }
            }
            guard += 1;
        }
        assert_eq!(sim.supply_used(0), sim.supply_cap(0));
        assert!(
            !sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id),
            "training must fail when supply is full"
        );

        // Drain the armory queue so a later train is not blocked by TRAIN_QUEUE_CAP.
        for _ in 0..UnitKind::Ranger.cost().train_ticks * (TRAIN_QUEUE_CAP as u16 + 1) {
            sim.step();
        }
        assert_eq!(sim.supply_used(0), sim.supply_cap(0));

        let victim = sim
            .units
            .iter()
            .find(|u| u.alive && u.team == 0 && u.kind == UnitKind::Ranger)
            .unwrap()
            .id;
        if let Some(u) = sim.units.iter_mut().find(|u| u.id == victim) {
            u.alive = false;
            u.hp = Fx::ZERO;
        }
        assert!(
            sim.supply_used(0) < sim.supply_cap(0),
            "unit death must free supply"
        );
        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id));
        let used_after_queue = sim.supply_used(0);
        assert!(sim.cmd_cancel_train(0, armory_id, 0));
        assert_eq!(
            sim.supply_used(0),
            used_after_queue - UnitKind::Ranger.supply_cost(),
            "canceling a queued unit must release reserved supply"
        );

        // Completing an extra production building raises the cap.
        let cap_before = sim.supply_cap(0);
        assert!(sim.cmd_build(
            0,
            BuildingKind::DropArmory as u8,
            Fx::from_int(-40),
            Fx::from_int(12)
        ));
        assert_eq!(
            sim.supply_cap(0),
            cap_before,
            "unfinished buildings must not grant supply"
        );
        finish_latest_construction(&mut sim, BuildingKind::DropArmory);
        assert_eq!(sim.supply_cap(0), cap_before + 8);
    }

    #[test]
    fn test_strider_gantry_trains_vulcan_and_argus() {
        let mut sim = Simulation::new(0, 2, 909);
        sim.economies[0].alloy = 800;
        sim.economies[0].flux = 400;
        sim.economies[0].resonance = 200;
        let gantry_id = sim
            .buildings
            .iter()
            .find(|b| b.kind == BuildingKind::StriderGantry && b.team == 0)
            .expect("Vanguard starts with a Strider Gantry")
            .id;
        let armory_id = sim
            .buildings
            .iter()
            .find(|b| b.kind == BuildingKind::DropArmory && b.team == 0)
            .expect("Vanguard starts with a Drop Armory")
            .id;

        assert!(sim.cmd_train_at(0, UnitKind::Vulcan as u8, gantry_id));
        assert!(sim.cmd_train_at(0, UnitKind::Argus as u8, gantry_id));
        assert!(
            !sim.cmd_train_at(0, UnitKind::Vulcan as u8, armory_id),
            "Vulcan must not queue on the Drop Armory while the Gantry is alive"
        );
        assert!(
            !sim.cmd_train_at(0, UnitKind::Argus as u8, armory_id),
            "Argus must not queue on the Drop Armory while the Gantry is alive"
        );
        assert!(
            sim.cmd_train(0, UnitKind::Vulcan as u8),
            "global train should route Vulcan onto the Strider Gantry"
        );

        let gantry = sim
            .buildings
            .iter()
            .find(|b| b.id == gantry_id)
            .unwrap();
        assert_eq!(gantry.train_queue[0], UnitKind::Vulcan);
        assert_eq!(gantry.train_queue[1], UnitKind::Argus);
        assert!(gantry.train_queue.iter().any(|k| *k == UnitKind::Vulcan));
        assert_eq!(
            BuildingKind::producer_for(Faction::Vanguard, UnitKind::Vulcan),
            BuildingKind::StriderGantry
        );
        assert_eq!(
            BuildingKind::producer_for(Faction::Vanguard, UnitKind::Argus),
            BuildingKind::StriderGantry
        );
    }

    #[test]
    fn test_singularity_forge_trains_prism_obelisk() {
        let mut sim = Simulation::new(1, 0, 808);
        sim.economies[0].alloy = 800;
        sim.economies[0].flux = 400;
        sim.economies[0].resonance = 200;
        let forge_id = sim
            .buildings
            .iter()
            .find(|b| b.kind == BuildingKind::SingularityForge && b.team == 0)
            .expect("Axiom starts with a Singularity Forge")
            .id;
        let compiler_id = sim
            .buildings
            .iter()
            .find(|b| b.kind == BuildingKind::ChassisCompiler && b.team == 0)
            .expect("Axiom starts with a Chassis Compiler")
            .id;

        assert!(sim.cmd_train_at(0, UnitKind::PrismObelisk as u8, forge_id));
        assert!(
            !sim.cmd_train_at(0, UnitKind::PrismObelisk as u8, compiler_id),
            "Prism Obelisk must not queue on the Chassis Compiler while the Forge is alive"
        );
        assert!(
            sim.cmd_train(0, UnitKind::PrismObelisk as u8),
            "global train should route Prism Obelisk onto the Singularity Forge"
        );

        let forge = sim.buildings.iter().find(|b| b.id == forge_id).unwrap();
        assert_eq!(forge.train_queue[0], UnitKind::PrismObelisk);
        assert!(forge
            .train_queue
            .iter()
            .any(|k| *k == UnitKind::PrismObelisk));
        let compiler = sim
            .buildings
            .iter()
            .find(|b| b.id == compiler_id)
            .unwrap();
        assert!(
            compiler.train_queue.is_empty(),
            "Chassis Compiler must stay empty when only Prism Obelisk is trained"
        );
        assert_eq!(
            BuildingKind::producer_for(Faction::Axiom, UnitKind::PrismObelisk),
            BuildingKind::SingularityForge
        );
        assert_eq!(
            BuildingKind::producer_for(Faction::Axiom, UnitKind::NaniteWeaver),
            BuildingKind::SingularityForge
        );
        assert_eq!(UnitKind::PrismObelisk.cost().alloy, 140);
        assert_eq!(UnitKind::PrismObelisk.cost().flux, 80);
        assert_eq!(UnitKind::PrismObelisk.cost().resonance, 55);
        assert_eq!(UnitKind::PrismObelisk.cost().train_ticks, 420);
        assert_eq!(UnitKind::PrismObelisk.supply_cost(), 4);
    }

    #[test]
    fn test_singularity_forge_trains_sanctum_warden() {
        let mut sim = Simulation::new(1, 0, 809);
        sim.economies[0].alloy = 800;
        sim.economies[0].flux = 400;
        sim.economies[0].resonance = 200;
        let forge_id = sim
            .buildings
            .iter()
            .find(|b| b.kind == BuildingKind::SingularityForge && b.team == 0)
            .expect("Axiom starts with a Singularity Forge")
            .id;
        let compiler_id = sim
            .buildings
            .iter()
            .find(|b| b.kind == BuildingKind::ChassisCompiler && b.team == 0)
            .expect("Axiom starts with a Chassis Compiler")
            .id;

        assert!(sim.cmd_train_at(0, UnitKind::SanctumWarden as u8, forge_id));
        assert!(
            !sim.cmd_train_at(0, UnitKind::SanctumWarden as u8, compiler_id),
            "Sanctum Warden must not queue on the Chassis Compiler while the Forge is alive"
        );
        assert!(
            sim.cmd_train(0, UnitKind::SanctumWarden as u8),
            "global train should route Sanctum Warden onto the Singularity Forge"
        );

        let forge = sim
            .buildings
            .iter()
            .find(|b| b.id == forge_id)
            .unwrap();
        assert_eq!(forge.train_queue[0], UnitKind::SanctumWarden);
        assert!(forge.train_queue.iter().any(|k| *k == UnitKind::SanctumWarden));
        assert_eq!(
            BuildingKind::producer_for(Faction::Axiom, UnitKind::SanctumWarden),
            BuildingKind::SingularityForge
        );
        assert_eq!(UnitKind::SanctumWarden.cost().alloy, 140);
        assert_eq!(UnitKind::SanctumWarden.cost().flux, 80);
        assert_eq!(UnitKind::SanctumWarden.cost().resonance, 55);
        assert_eq!(UnitKind::SanctumWarden.cost().train_ticks, 420);
        assert_eq!(UnitKind::SanctumWarden.supply_cost(), 4);
    }

    #[test]
    fn test_chrysalis_pit_trains_veil_cantor() {
        let mut sim = Simulation::new(2, 1, 810);
        sim.economies[0].alloy = 800;
        sim.economies[0].flux = 400;
        sim.economies[0].resonance = 200;
        let pit_id = sim
            .buildings
            .iter()
            .find(|b| b.kind == BuildingKind::ChrysalisPit && b.team == 0)
            .expect("Xenovir starts with a Chrysalis Pit")
            .id;
        let polyp_id = sim
            .buildings
            .iter()
            .find(|b| b.kind == BuildingKind::GestationPolyp && b.team == 0)
            .expect("Xenovir starts with a Gestation Polyp")
            .id;

        assert!(sim.cmd_train_at(0, UnitKind::VeilCantor as u8, pit_id));
        assert!(
            !sim.cmd_train_at(0, UnitKind::VeilCantor as u8, polyp_id),
            "Veil Cantor must not queue on the Gestation Polyp while the Pit is alive"
        );
        assert!(
            sim.cmd_train(0, UnitKind::VeilCantor as u8),
            "global train should route Veil Cantor onto the Chrysalis Pit"
        );

        let pit = sim.buildings.iter().find(|b| b.id == pit_id).unwrap();
        assert_eq!(pit.train_queue[0], UnitKind::VeilCantor);
        assert!(pit.train_queue.iter().any(|k| *k == UnitKind::VeilCantor));
        assert_eq!(
            BuildingKind::producer_for(Faction::Xenovir, UnitKind::VeilCantor),
            BuildingKind::ChrysalisPit
        );
        assert_eq!(UnitKind::VeilCantor.cost().alloy, 140);
        assert_eq!(UnitKind::VeilCantor.cost().flux, 80);
        assert_eq!(UnitKind::VeilCantor.cost().resonance, 55);
        assert_eq!(UnitKind::VeilCantor.cost().train_ticks, 420);
        assert_eq!(UnitKind::VeilCantor.supply_cost(), 4);
    }

    #[test]
    fn test_chrysalis_pit_trains_umbra_bombard() {
        let mut sim = Simulation::new(2, 1, 811);
        sim.economies[0].alloy = 800;
        sim.economies[0].flux = 400;
        sim.economies[0].resonance = 200;
        let pit_id = sim
            .buildings
            .iter()
            .find(|b| b.kind == BuildingKind::ChrysalisPit && b.team == 0)
            .expect("Xenovir starts with a Chrysalis Pit")
            .id;
        let polyp_id = sim
            .buildings
            .iter()
            .find(|b| b.kind == BuildingKind::GestationPolyp && b.team == 0)
            .expect("Xenovir starts with a Gestation Polyp")
            .id;

        assert!(sim.cmd_train_at(0, UnitKind::UmbraBombard as u8, pit_id));
        assert!(
            !sim.cmd_train_at(0, UnitKind::UmbraBombard as u8, polyp_id),
            "Umbra Bombard must not queue on the Gestation Polyp while the Pit is alive"
        );
        assert!(
            sim.cmd_train(0, UnitKind::UmbraBombard as u8),
            "global train should route Umbra Bombard onto the Chrysalis Pit"
        );

        let pit = sim.buildings.iter().find(|b| b.id == pit_id).unwrap();
        assert_eq!(pit.train_queue[0], UnitKind::UmbraBombard);
        assert!(pit.train_queue.iter().any(|k| *k == UnitKind::UmbraBombard));
        assert_eq!(
            BuildingKind::producer_for(Faction::Xenovir, UnitKind::UmbraBombard),
            BuildingKind::ChrysalisPit
        );
        assert_eq!(UnitKind::UmbraBombard.cost().alloy, 140);
        assert_eq!(UnitKind::UmbraBombard.cost().flux, 80);
        assert_eq!(UnitKind::UmbraBombard.cost().resonance, 55);
        assert_eq!(UnitKind::UmbraBombard.cost().train_ticks, 420);
        assert_eq!(UnitKind::UmbraBombard.supply_cost(), 4);
        assert!(UnitKind::UmbraBombard.is_xenovir_pit_unit());
        assert_eq!(UnitKind::UmbraBombard.stats().min_range, Fx::from_int(3));
    }

    #[test]
    fn test_gestation_polyp_units_exit_through_maw() {
        let mut sim = Simulation::new(2, 0, 1210);
        sim.economies[0].alloy = 800;
        sim.economies[0].flux = 400;
        sim.economies[0].resonance = 120;
        let polyp_id = player_building_id(&sim, BuildingKind::GestationPolyp);
        let (px, py, pr) = {
            let p = sim.buildings.iter().find(|b| b.id == polyp_id).unwrap();
            (p.x, p.y, p.radius)
        };

        for kind in [UnitKind::NyxLasher, UnitKind::VesperSlinger] {
            let before: Vec<u32> = sim.units.iter().map(|u| u.id).collect();
            assert!(sim.cmd_train_at(0, kind as u8, polyp_id));
            for _ in 0..kind.cost().train_ticks {
                sim.step();
            }
            let u = sim
                .units
                .iter()
                .find(|u| u.alive && u.team == 0 && u.kind == kind && !before.contains(&u.id))
                .expect("trained gestation unit");
            let unit_id = u.id;
            assert_eq!(u.exiting_building_id, Some(polyp_id));
            assert!(
                u.x > px && u.y > py,
                "{kind:?} should spawn at the bottom-right maw of the polyp, got ({}, {}) vs ({}, {})",
                u.x.to_f32(),
                u.y.to_f32(),
                px.to_f32(),
                py.to_f32()
            );
            assert!(
                u.exit_target_x > px && u.exit_target_y > py,
                "{kind:?} should exit out the bottom-right maw, got ({}, {}) vs ({}, {})",
                u.exit_target_x.to_f32(),
                u.exit_target_y.to_f32(),
                px.to_f32(),
                py.to_f32()
            );
            let facing_diff = (u.facing - 781).abs();
            assert!(
                facing_diff <= 256,
                "{kind:?} facing should align with maw angle 781, got {}",
                u.facing
            );

            wait_until_unit_emerged(&mut sim, unit_id);
            let emerged = sim.units.iter().find(|u| u.id == unit_id).unwrap();
            assert!(emerged.alive, "{kind:?} should still be alive after exiting");
            assert!(
                !Fx::within_dist(
                    emerged.x.sub(px),
                    emerged.y.sub(py),
                    pr.add(kind.stats().radius).sub(Fx::from_ratio(8, 100))
                ),
                "{kind:?} should clear the Gestation Polyp collision ring"
            );
        }
    }

    #[test]
    fn test_enemy_unit_blocks_building_placement() {
        let mut sim = Simulation::new(0, 2, 1301);
        sim.economies[0].alloy = 500;
        sim.economies[0].flux = 200;
        let site_x = Fx::from_int(-40);
        let site_y = Fx::from_int(18);
        let enemy_id = sim
            .units
            .iter()
            .find(|u| u.alive && u.team == 1 && !u.kind.is_harvester())
            .expect("enemy unit")
            .id;
        {
            let enemy = sim.units.iter_mut().find(|u| u.id == enemy_id).unwrap();
            enemy.x = site_x;
            enemy.y = site_y;
            enemy.prev_x = site_x;
            enemy.prev_y = site_y;
            enemy.order = Order::Idle;
        }
        let before_buildings = sim.buildings.len();
        let before_alloy = sim.economies[0].alloy;
        assert!(
            !sim.cmd_build(0, BuildingKind::VanguardSupplyDepot as u8, site_x, site_y),
            "idle enemy unit on site must block building placement"
        );
        assert_eq!(sim.buildings.len(), before_buildings);
        assert_eq!(sim.economies[0].alloy, before_alloy);

        // Moving enemy unit also blocks placement.
        sim.units.iter_mut().find(|u| u.id == enemy_id).unwrap().order = Order::Move {
            x: Fx::from_int(-20),
            y: Fx::from_int(18),
        };
        assert!(
            !sim.cmd_build(0, BuildingKind::VanguardSupplyDepot as u8, site_x, site_y),
            "moving enemy unit on site must block building placement"
        );
        assert_eq!(sim.buildings.len(), before_buildings);
        assert_eq!(sim.economies[0].alloy, before_alloy);
    }

    #[test]
    fn test_friendly_hold_position_unit_blocks_building_placement() {
        let mut sim = Simulation::new(0, 2, 1302);
        sim.economies[0].alloy = 500;
        sim.economies[0].flux = 200;
        let site_x = Fx::from_int(-40);
        let site_y = Fx::from_int(18);
        let unit_id = sim
            .units
            .iter()
            .find(|u| u.alive && u.team == 0 && !u.kind.is_harvester())
            .expect("player combat unit")
            .id;
        {
            let u = sim.units.iter_mut().find(|u| u.id == unit_id).unwrap();
            u.x = site_x;
            u.y = site_y;
            u.prev_x = site_x;
            u.prev_y = site_y;
            u.order = Order::HoldPosition;
        }
        let before_buildings = sim.buildings.len();
        assert!(
            !sim.cmd_build(0, BuildingKind::VanguardSupplyDepot as u8, site_x, site_y),
            "friendly unit on HoldPosition must block building placement"
        );
        assert_eq!(sim.buildings.len(), before_buildings);
    }

    #[test]
    fn test_friendly_idle_unit_displaced_by_building_placement() {
        let mut sim = Simulation::new(0, 2, 1303);
        sim.economies[0].alloy = 500;
        sim.economies[0].flux = 200;
        let site_x = Fx::from_int(-40);
        let site_y = Fx::from_int(18);
        let unit_id = sim
            .units
            .iter()
            .find(|u| u.alive && u.team == 0 && !u.kind.is_harvester())
            .expect("player combat unit")
            .id;
        {
            let u = sim.units.iter_mut().find(|u| u.id == unit_id).unwrap();
            u.x = site_x;
            u.y = site_y;
            u.prev_x = site_x;
            u.prev_y = site_y;
            u.order = Order::Idle;
        }
        assert!(
            sim.cmd_build(0, BuildingKind::VanguardSupplyDepot as u8, site_x, site_y),
            "friendly idle unit should allow placement and step aside"
        );
        let b = sim.buildings.last().unwrap();
        let bx = b.x;
        let by = b.y;
        let br = b.radius;
        let bid = b.id;

        wait_until_unit_emerged(&mut sim, unit_id);
        let u = sim.units.iter().find(|u| u.id == unit_id).unwrap();
        let ur = u.kind.stats().radius;
        assert!(
            !Fx::within_dist(u.x.sub(bx), u.y.sub(by), br.add(ur).sub(Fx::from_ratio(8, 100))),
            "displaced idle unit should end outside building footprint (dist={} vs min={})",
            Fx::len(u.x.sub(bx), u.y.sub(by)).to_f32(),
            br.add(ur).to_f32()
        );
        assert_eq!(u.exiting_building_id, None);
        assert!(matches!(u.order, Order::Idle), "expected Idle after displacement, got {:?}", u.order);
        let _ = bid;
    }

    #[test]
    fn test_friendly_moving_unit_exits_and_resumes_order() {
        let mut sim = Simulation::new(0, 2, 1304);
        sim.economies[0].alloy = 500;
        sim.economies[0].flux = 200;
        let site_x = Fx::from_int(-40);
        let site_y = Fx::from_int(18);
        let dest_x = Fx::from_int(-25);
        let dest_y = Fx::from_int(18);
        let unit_id = sim
            .units
            .iter()
            .find(|u| u.alive && u.team == 0 && !u.kind.is_harvester())
            .expect("player combat unit")
            .id;
        {
            let u = sim.units.iter_mut().find(|u| u.id == unit_id).unwrap();
            u.x = site_x;
            u.y = site_y;
            u.prev_x = site_x;
            u.prev_y = site_y;
            u.order = Order::Move {
                x: dest_x,
                y: dest_y,
            };
        }
        assert!(
            sim.cmd_build(0, BuildingKind::VanguardSupplyDepot as u8, site_x, site_y),
            "friendly moving unit should allow placement"
        );
        let b = sim.buildings.last().unwrap();
        let bx = b.x;
        let by = b.y;
        let br = b.radius;

        wait_until_unit_emerged(&mut sim, unit_id);
        let u = sim.units.iter().find(|u| u.id == unit_id).unwrap();
        let ur = u.kind.stats().radius;
        assert!(
            !Fx::within_dist(u.x.sub(bx), u.y.sub(by), br.add(ur).sub(Fx::from_ratio(8, 100))),
            "displaced moving unit should clear building footprint"
        );
        assert!(
            matches!(u.order, Order::Move { x, y } if x == dest_x && y == dest_y),
            "expected unit to resume Move to ({}, {}), got {:?}",
            dest_x.to_f32(),
            dest_y.to_f32(),
            u.order
        );
    }

    #[test]
    fn test_builder_standing_on_site_exits_and_completes_construction() {
        // Test with Axiom FabricatorDrone seeding a Supply Capacitor while standing on the site.
        let mut sim = Simulation::new(1, 0, 1305);
        sim.economies[0].alloy = 500;
        sim.economies[0].flux = 200;
        let site_x = Fx::from_int(-40);
        let site_y = Fx::from_int(12);
        let worker_id = sim
            .units
            .iter()
            .find(|u| u.alive && u.team == 0 && u.kind == UnitKind::FabricatorDrone)
            .expect("player harvester")
            .id;
        {
            let w = sim.units.iter_mut().find(|u| u.id == worker_id).unwrap();
            w.x = site_x;
            w.y = site_y;
            w.prev_x = site_x;
            w.prev_y = site_y;
            w.order = Order::Idle;
        }
        assert!(
            sim.cmd_build_with_workers(
                0,
                BuildingKind::AxiomSupplyCapacitor as u8,
                site_x,
                site_y,
                &[worker_id],
            ),
            "builder standing on site should be allowed to place building"
        );
        let bid = sim.buildings.last().unwrap().id;
        let total = sim.buildings.last().unwrap().construct_total_ticks;
        let bx = sim.buildings.last().unwrap().x;
        let by = sim.buildings.last().unwrap().y;
        let br = sim.buildings.last().unwrap().radius;

        for _ in 0..(total + 400) {
            sim.step();
            let b = sim.buildings.iter().find(|b| b.id == bid).unwrap();
            if b.is_complete() {
                break;
            }
        }
        let b = sim.buildings.iter().find(|b| b.id == bid).unwrap();
        assert!(b.is_complete(), "builder should exit footprint and complete construction");
        let w = sim.units.iter().find(|u| u.id == worker_id).unwrap();
        let wr = w.kind.stats().radius;
        assert!(
            !Fx::within_dist(w.x.sub(bx), w.y.sub(by), br.add(wr).sub(Fx::from_ratio(8, 100))),
            "builder should remain outside completed building footprint"
        );
    }

    #[test]
    fn test_vanguard_orbital_drop_in_requires_vision_no_worker() {
        let mut sim = Simulation::new(0, 2, 1401);
        sim.tuning.ai_aggressiveness = Fx::ZERO;
        sim.economies[0].alloy = 1000;
        sim.economies[0].flux = 500;
        // Kill all ScavengerRigs to prove no worker is needed.
        for u in &mut sim.units {
            if u.team == 0 && u.kind == UnitKind::ScavengerRig {
                u.alive = false;
            }
        }
        // Use (5, 5) in the open sunken basin (away from the central Relay Core obstacle at (0, 0)).
        let fx = Fx::from_int(5);
        let fy = Fx::from_int(5);
        // Outside active vision should be rejected.
        assert!(
            !sim.cmd_build(0, BuildingKind::VanguardBastion as u8, fx, fy),
            "Vanguard orbital drop-in must be rejected outside vision"
        );
        // Move a Ranger to spot (5, 5), then drop-in succeeds with no worker.
        let spotter = sim
            .units
            .iter_mut()
            .find(|u| u.alive && u.team == 0 && u.kind == UnitKind::Ranger)
            .expect("starting ranger");
        spotter.x = Fx::from_int(1);
        spotter.y = Fx::from_int(5);
        spotter.order = Order::HoldPosition;
        assert!(
            sim.cmd_build(0, BuildingKind::VanguardBastion as u8, fx, fy),
            "Vanguard orbital drop-in should succeed in Ranger vision without workers"
        );
        let site = sim.buildings.last().cloned().unwrap();
        assert_eq!(site.builder_id, None);
        assert!(site.build_seeded);
        finish_latest_construction(&mut sim, BuildingKind::VanguardBastion);
        let done = sim.buildings.iter().find(|b| b.id == site.id).unwrap();
        assert!(done.is_complete());
        assert_eq!(done.hp, done.max_hp);
    }

    #[test]
    fn test_axiom_mesh_link_field_and_relay_tessera() {
        let mut sim = Simulation::new(1, 0, 1402);
        sim.tuning.ai_aggressiveness = Fx::ZERO;
        sim.economies[0].alloy = 1000;
        sim.economies[0].flux = 500;

        let fx = Fx::from_int(5);
        let fy = Fx::from_int(5);
        // AxiomSentinel cannot be placed at (5, 5) outside Mesh-Link field.
        assert!(
            !sim.cmd_build(0, BuildingKind::AxiomSentinel as u8, fx, fy),
            "AxiomSentinel must require Mesh-Link build field"
        );
        // AxiomSupplyCapacitor CAN be placed outside Mesh-Link field to expand the grid.
        assert!(
            sim.cmd_build(
                0,
                BuildingKind::AxiomSupplyCapacitor as u8,
                Fx::from_int(5),
                Fx::from_int(12)
            ),
            "AxiomSupplyCapacitor should be placeable outside Mesh-Link field"
        );

        // Spawn a Tessera at (2, 5) in Relay Form (form_mode == 1) and a drone next to (5, 5).
        let tid = sim.next_unit_id;
        sim.next_unit_id += 1;
        let mut tessera = Unit::new(
            tid,
            0,
            UnitKind::Tessera,
            Fx::from_int(2),
            fy,
            terrain_height(Fx::from_int(2), fy),
            0,
        );
        tessera.form_mode = 1;
        tessera.order = Order::HoldPosition;
        sim.units.push(tessera);

        let drone_id = sim
            .units
            .iter()
            .find(|u| u.alive && u.team == 0 && u.kind == UnitKind::FabricatorDrone)
            .unwrap()
            .id;
        if let Some(d) = sim.units.iter_mut().find(|u| u.id == drone_id) {
            d.x = Fx::from_int(3);
            d.y = Fx::from_int(7);
            d.order = Order::Idle;
        }

        assert!(
            sim.cmd_build_with_workers(
                0,
                BuildingKind::AxiomSentinel as u8,
                fx,
                fy,
                &[drone_id],
            ),
            "Relay-form Tessera should project a Mesh-Link build field for AxiomSentinel"
        );
        let site_id = sim.buildings.last().unwrap().id;
        // Let the drone arrive and seed the beacon.
        for _ in 0..120 {
            sim.step();
            if sim.buildings.iter().any(|b| b.id == site_id && b.build_seeded) {
                break;
            }
        }
        let ticks_after_seed = sim
            .buildings
            .iter()
            .find(|b| b.id == site_id)
            .unwrap()
            .construct_ticks_left;
        assert!(
            sim.buildings.iter().find(|b| b.id == site_id).unwrap().build_seeded,
            "drone should seed the AxiomSentinel beacon"
        );

        // Shifting Tessera out of Relay Form pauses self-compilation.
        if let Some(t) = sim.units.iter_mut().find(|u| u.id == tid) {
            t.form_mode = 0;
        }
        for _ in 0..30 {
            sim.step();
        }
        let ticks_paused = sim
            .buildings
            .iter()
            .find(|b| b.id == site_id)
            .unwrap()
            .construct_ticks_left;
        assert_eq!(
            ticks_paused, ticks_after_seed,
            "Axiom compilation must pause when Mesh-Link field is lost"
        );

        // Re-entering Relay Form resumes self-compilation.
        if let Some(t) = sim.units.iter_mut().find(|u| u.id == tid) {
            t.form_mode = 1;
        }
        finish_latest_construction(&mut sim, BuildingKind::AxiomSentinel);
        assert!(sim.buildings.iter().find(|b| b.id == site_id).unwrap().is_complete());
    }

    #[test]
    fn test_xenovir_biobloom_growth_and_pause_without_worker() {
        let mut sim = Simulation::new(2, 0, 1403);
        sim.tuning.ai_aggressiveness = Fx::ZERO;
        sim.economies[0].alloy = 1000;
        sim.economies[0].flux = 500;
        // Kill all SporeForagers to prove no worker is needed.
        for u in &mut sim.units {
            if u.team == 0 && u.kind == UnitKind::SporeForager {
                u.alive = false;
            }
        }
        let fx = Fx::from_int(5);
        let fy = Fx::from_int(5);
        // Bare ground outside BioBloom must be rejected.
        assert!(
            !sim.cmd_build(0, BuildingKind::XenovirSpine as u8, fx, fy),
            "Xenovir structures must require friendly BioBloom"
        );
        // Seed a temporary BioBloom zone at (5, 5).
        sim.zones.push(GroundZone {
            kind: ZoneKind::BioBloom,
            team: 0,
            x: fx,
            y: fy,
            z: terrain_height(fx, fy),
            radius: Fx::from_int(6),
            ticks_left: 20,
        });
        assert!(
            sim.cmd_build(0, BuildingKind::XenovirSpine as u8, fx, fy),
            "XenovirSpine should sprout on combat-seeded BioBloom without workers"
        );
        let site = sim.buildings.last().cloned().unwrap();
        assert_eq!(site.builder_id, None);
        assert!(site.build_seeded);

        // Advance past the temporary bloom expiry (20 ticks).
        for _ in 0..25 {
            sim.step();
        }
        let ticks_when_expired = sim
            .buildings
            .iter()
            .find(|b| b.id == site.id)
            .unwrap()
            .construct_ticks_left;
        assert!(ticks_when_expired < site.construct_total_ticks);

        // Growth must pause while no BioBloom covers the site.
        for _ in 0..30 {
            sim.step();
        }
        let ticks_while_paused = sim
            .buildings
            .iter()
            .find(|b| b.id == site.id)
            .unwrap()
            .construct_ticks_left;
        assert_eq!(
            ticks_while_paused, ticks_when_expired,
            "Xenovir growth must pause when temporary BioBloom expires"
        );

        // Re-seeding BioBloom resumes growth to completion.
        sim.zones.push(GroundZone {
            kind: ZoneKind::BioBloom,
            team: 0,
            x: fx,
            y: fy,
            z: terrain_height(fx, fy),
            radius: Fx::from_int(6),
            ticks_left: 1200,
        });
        finish_latest_construction(&mut sim, BuildingKind::XenovirSpine);
        assert!(sim.buildings.iter().find(|b| b.id == site.id).unwrap().is_complete());
    }
