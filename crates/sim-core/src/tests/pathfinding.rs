use super::economy::{clear_units_and_occupancy, push_harvester};
use crate::map::MapCell;
use crate::terrain::terrain_height;
use crate::types::UnitKind;
use crate::*;

    fn isolate_path_sim() -> Simulation {
        let mut sim = Simulation::new(0, 2, 17);
        sim.units.clear();
        sim.buildings.clear();
        sim.obstacles.clear();
        sim.resources.clear();
        sim.projectiles.clear();
        sim.map = MapData::sector_09();
        sim.pathfinder.clear();
        sim.fog_enabled = false;
        sim.intents.clear();
        sim
    }

    fn mixed_ground_kinds() -> [UnitKind; 16] {
        [
            UnitKind::Ranger,
            UnitKind::Aegis,
            UnitKind::Valkyrie,
            UnitKind::NyxLasher,
            UnitKind::MawLeviathan,
            UnitKind::ScavengerRig,
            UnitKind::Ranger,
            UnitKind::Aegis,
            UnitKind::Valkyrie,
            UnitKind::NyxLasher,
            UnitKind::MawLeviathan,
            UnitKind::SporeForager,
            UnitKind::Ranger,
            UnitKind::Aegis,
            UnitKind::NyxLasher,
            UnitKind::MawLeviathan,
        ]
    }

    fn spawn_squad(
        sim: &mut Simulation,
        team: u8,
        origin_x: Fx,
        origin_y: Fx,
        kinds: &[UnitKind],
    ) -> Vec<u32> {
        let mut ids = Vec::new();
        for (i, kind) in kinds.iter().enumerate() {
            let col = (i % 4) as i32;
            let row = (i / 4) as i32;
            let x = origin_x.add(Fx::from_ratio(col * 12 - 18, 10));
            let y = origin_y.add(Fx::from_ratio(row * 12 - 18, 10));
            let id = 1000 + sim.units.len() as u32 + 1;
            let z = terrain_height(x, y);
            sim.units.push(Unit::new(id, team, *kind, x, y, z, 0));
            ids.push(id);
        }
        sim.intents.resize(sim.units.len(), empty_intent());
        ids
    }

    fn units_arrived(sim: &Simulation, ids: &[u32], tx: Fx, ty: Fx, radius: Fx) -> bool {
        ids.iter().all(|id| {
            sim.units.iter().any(|u| {
                u.id == *id
                    && u.alive
                    && Fx::within_dist(u.x.sub(tx), u.y.sub(ty), radius)
                    && !terrain::is_cliff_blocked(u.x, u.y)
            })
        })
    }

    fn step_until_arrived(
        sim: &mut Simulation,
        ids: &[u32],
        tx: Fx,
        ty: Fx,
        radius: Fx,
        budget: u32,
    ) -> bool {
        for _ in 0..budget {
            if units_arrived(sim, ids, tx, ty, radius) {
                return true;
            }
            sim.step();
        }
        units_arrived(sim, ids, tx, ty, radius)
    }

    fn report_unarrived(sim: &Simulation, ids: &[u32], tx: Fx, ty: Fx) -> String {
        let mut out = String::new();
        for id in ids {
            if let Some(u) = sim.units.iter().find(|u| u.id == *id) {
                let d = Fx::len(u.x.sub(tx), u.y.sub(ty));
                out.push_str(&format!(
                    " id{} {:?} ({:.2},{:.2}) dist={:.2} stuck={}",
                    u.id,
                    u.kind,
                    u.x.to_f32(),
                    u.y.to_f32(),
                    d.to_f32(),
                    u.stuck_ticks
                ));
            }
        }
        out
    }

    #[test]
    fn test_mixed_squads_traverse_all_sector09_ramps() {
        let ramps = [
            (
                "NW",
                Fx::from_ratio(-120, 10),
                Fx::from_ratio(-120, 10),
                Fx::from_int(-38),
                Fx::from_int(-22),
            ),
            (
                "NE",
                Fx::from_ratio(120, 10),
                Fx::from_ratio(-120, 10),
                Fx::from_int(38),
                Fx::from_int(-22),
            ),
            (
                "SW",
                Fx::from_ratio(-120, 10),
                Fx::from_ratio(120, 10),
                Fx::from_int(-38),
                Fx::from_int(22),
            ),
            (
                "SE",
                Fx::from_ratio(120, 10),
                Fx::from_ratio(120, 10),
                Fx::from_int(38),
                Fx::from_int(22),
            ),
        ];
        let basin_home = (Fx::from_int(-6), Fx::from_int(-6));
        for (name, bx, by, px, py) in ramps {
            let mut sim = isolate_path_sim();
            let ids = spawn_squad(&mut sim, 0, bx, by, &mixed_ground_kinds());
            sim.cmd_move(0, &ids, px, py);
            assert!(
                step_until_arrived(&mut sim, &ids, px, py, Fx::from_int(8), 3600),
                "{name} climb failed:{}",
                report_unarrived(&sim, &ids, px, py)
            );

            sim.cmd_move(0, &ids, basin_home.0, basin_home.1);
            assert!(
                step_until_arrived(
                    &mut sim,
                    &ids,
                    basin_home.0,
                    basin_home.1,
                    Fx::from_int(8),
                    3600
                ),
                "{name} descent failed:{}",
                report_unarrived(&sim, &ids, basin_home.0, basin_home.1)
            );
        }
    }

    #[test]
    fn test_enemy_attack_wave_crosses_ramps_into_player_base() {
        let mut sim = isolate_path_sim();
        let ids = spawn_squad(
            &mut sim,
            1,
            Fx::from_int(42),
            Fx::from_int(-8),
            &mixed_ground_kinds(),
        );
        sim.cmd_attack_move(1, &ids, Fx::from_int(-40), Fx::ZERO);
        let arrived = step_until_arrived(
            &mut sim,
            &ids,
            Fx::from_int(-40),
            Fx::ZERO,
            Fx::from_int(10),
            7200,
        );
        assert!(
            arrived,
            "enemy wave stalled before player base:{}",
            report_unarrived(&sim, &ids, Fx::from_int(-40), Fx::ZERO)
        );
        let on_west = ids.iter().all(|id| {
            sim.units
                .iter()
                .any(|u| u.id == *id && u.x < Fx::from_int(-28))
        });
        assert!(on_west, "enemy wave never climbed onto the west plateau");
    }

    #[test]
    fn test_movers_part_idle_blockers_at_ramp_mouth() {
        let mut sim = isolate_path_sim();
        // Idle friendlies packed across the NW inner ramp mouth.
        let mut blocker_ids = Vec::new();
        for i in 0..6 {
            let id = 50 + i as u32;
            let x = Fx::from_ratio(-128 + i * 3, 10);
            let y = Fx::from_ratio(-128 + (i % 2) * 3, 10);
            sim.units.push(Unit::new(
                id,
                0,
                UnitKind::Aegis,
                x,
                y,
                terrain_height(x, y),
                0,
            ));
            blocker_ids.push(id);
        }
        let mover_ids = spawn_squad(
            &mut sim,
            0,
            Fx::from_int(-8),
            Fx::from_int(-8),
            &[
                UnitKind::Ranger,
                UnitKind::Aegis,
                UnitKind::Valkyrie,
                UnitKind::MawLeviathan,
                UnitKind::NyxLasher,
                UnitKind::Ranger,
                UnitKind::Aegis,
                UnitKind::Valkyrie,
            ],
        );
        sim.intents.resize(sim.units.len(), empty_intent());
        sim.cmd_hold(0, &blocker_ids);
        let tx = Fx::from_int(-36);
        let ty = Fx::from_int(-22);
        sim.cmd_move(0, &mover_ids, tx, ty);
        assert!(
            step_until_arrived(&mut sim, &mover_ids, tx, ty, Fx::from_int(8), 3600),
            "movers failed to part idle ramp blockers:{}",
            report_unarrived(&sim, &mover_ids, tx, ty)
        );
    }

    #[test]
    fn test_custom_painted_walls_and_ramps_route_cleanly() {
        let mut sim = isolate_path_sim();
        // Paint a custom wall across the west plateau with a single-cell gap,
        // then send a mixed squad through the gap.
        sim.map.custom_terrain = true;
        for gy in 0..sim.map.height {
            for gx in 0..12 {
                let mut cell = sim.map.cells[sim.map.idx(gx, gy)];
                cell.walkable = false;
                cell.buildable = false;
                cell.terrain_type = 1;
                sim.map.set_cell(gx, gy, cell);
            }
        }
        // Re-open a corridor around y≈0 (grid rows near the midline).
        let mid = sim.map.height / 2;
        for gy in (mid - 2)..=(mid + 2) {
            for gx in 0..12 {
                let (cx, cy) = sim.map.cell_center(gx, gy);
                let h = terrain_height(cx, cy);
                sim.map.set_cell(
                    gx,
                    gy,
                    MapCell {
                        height: h,
                        cliff_level: 2,
                        walkable: true,
                        buildable: true,
                        terrain_type: 3,
                    },
                );
            }
        }
        sim.pathfinder.clear();

        let ids = spawn_squad(
            &mut sim,
            0,
            Fx::from_int(-36),
            Fx::ZERO,
            &[
                UnitKind::Ranger,
                UnitKind::Aegis,
                UnitKind::Valkyrie,
                UnitKind::MawLeviathan,
                UnitKind::NyxLasher,
                UnitKind::ScavengerRig,
            ],
        );
        let tx = Fx::from_int(-50);
        let ty = Fx::ZERO;
        sim.cmd_move(0, &ids, tx, ty);
        assert!(
            step_until_arrived(&mut sim, &ids, tx, ty, Fx::from_int(6), 2400),
            "custom painted corridor routing failed:{}",
            report_unarrived(&sim, &ids, tx, ty)
        );
        for id in &ids {
            let u = sim.units.iter().find(|u| u.id == *id).unwrap();
            assert!(
                sim.map.is_terrain_walkable(u.x, u.y),
                "unit {} ended on painted unwalkable terrain",
                id
            );
        }
    }

    fn assert_units_clear_of_live_resources(sim: &Simulation) {
        for u in &sim.units {
            if !u.alive {
                continue;
            }
            let ur = u.kind.stats().radius;
            for n in &sim.resources {
                if n.amount <= 0 {
                    continue;
                }
                let min_r = n.radius.add(ur).sub(Fx::from_ratio(4, 100));
                assert!(
                    !Fx::within_dist(u.x.sub(n.x), u.y.sub(n.y), min_r),
                    "unit {} {:?} overlapped live resource {} at tick {} (dist {:.3} < {:.3})",
                    u.id,
                    u.kind,
                    n.id,
                    sim.tick,
                    Fx::len(u.x.sub(n.x), u.y.sub(n.y)).to_f32(),
                    n.radius.add(ur).to_f32()
                );
            }
        }
    }

    fn push_resource_node(sim: &mut Simulation, x: Fx, y: Fx, radius: Fx) -> u32 {
        let id = 9000 + sim.resources.len() as u32;
        sim.resources.push(ResourceNode {
            id,
            kind: types::ResourceKind::Alloy,
            x,
            y,
            z: terrain_height(x, y),
            radius,
            amount: 1500,
            max_amount: 1500,
            claimed_by_building: None,
            occupied_by: None,
        });
        id
    }

    #[test]
    fn test_unit_routes_around_resource_node_without_overlap() {
        let mut sim = isolate_path_sim();
        let nx = Fx::from_int(-40);
        let ny = Fx::from_int(12);
        let radius = Fx::from_ratio(78, 100);
        push_resource_node(&mut sim, nx, ny, radius);

        let start_x = Fx::from_int(-36);
        let goal_x = Fx::from_int(-44);
        let id = 70;
        sim.units.push(Unit::new(
            id,
            0,
            UnitKind::Ranger,
            start_x,
            ny,
            terrain_height(start_x, ny),
            0,
        ));
        sim.intents.resize(sim.units.len(), empty_intent());
        sim.cmd_move(0, &[id], goal_x, ny);

        let ur = UnitKind::Ranger.stats().radius;
        let mut arrived = false;
        for _ in 0..900 {
            sim.step();
            assert_units_clear_of_live_resources(&sim);
            let u = sim.units.iter().find(|u| u.id == id).unwrap();
            if Fx::within_dist(u.x.sub(goal_x), u.y.sub(ny), Fx::from_ratio(8, 10)) {
                arrived = true;
                break;
            }
        }
        assert!(arrived, "ranger should route around the mineral mound");
        let u = sim.units.iter().find(|u| u.id == id).unwrap();
        assert!(
            !Fx::within_dist(u.x.sub(nx), u.y.sub(ny), radius.add(ur)),
            "ranger finished inside the resource footprint"
        );
    }

    #[test]
    fn test_cargo_harvester_routes_around_resource_node() {
        let mut sim = Simulation::new(0, 2, 31);
        clear_units_and_occupancy(&mut sim);
        let node = sim
            .resources
            .iter()
            .find(|n| n.kind == types::ResourceKind::Alloy && n.x.0 < 0)
            .unwrap()
            .clone();
        // Park the loaded harvester on the far side of the alloy crescent so the
        // HQ return lane runs through the mineral mound.
        let hx = node.x.sub(Fx::from_int(3));
        let hy = node.y;
        push_harvester(&mut sim, 80, UnitKind::ScavengerRig, hx, hy);
        {
            let u = sim.units.iter_mut().find(|u| u.id == 80).unwrap();
            u.order = Order::Gather { node_id: node.id };
            u.harvest_node_id = Some(node.id);
            u.carry_kind = Some(types::ResourceKind::Alloy);
            u.carry_amount = 14;
        }
        sim.cmd_gather(0, &[80], node.id);
        {
            let u = sim.units.iter_mut().find(|u| u.id == 80).unwrap();
            u.carry_kind = Some(types::ResourceKind::Alloy);
            u.carry_amount = 14;
        }

        let start_alloy = sim.economies[0].alloy;
        let mut delivered = false;
        for _ in 0..900 {
            sim.step();
            assert_units_clear_of_live_resources(&sim);
            if sim.economies[0].alloy > start_alloy {
                delivered = true;
                break;
            }
        }
        assert!(
            delivered,
            "cargo harvester should route around minerals and deposit at the HQ"
        );
    }

    #[test]
    fn test_harvesters_work_tight_resource_arcs_all_factions() {
        let matchups = [(0u32, 2u32), (1, 0), (2, 1)];
        for (pf, ef) in matchups {
            let mut sim = Simulation::new(pf, ef, 41 + pf);
            let start_alloy = sim.economies[0].alloy;
            let mut mined = false;
            let mut returned = false;
            for _ in 0..1200 {
                sim.step();
                assert_units_clear_of_live_resources(&sim);
                if sim
                    .units
                    .iter()
                    .any(|u| u.alive && u.team == 0 && u.kind.is_harvester() && u.harvest_ticks > 0)
                {
                    mined = true;
                }
                if sim.economies[0].alloy > start_alloy {
                    returned = true;
                }
                if mined && returned {
                    break;
                }
            }
            assert!(
                mined,
                "faction {pf} harvesters should attach and mine a node in the arc"
            );
            assert!(
                returned,
                "faction {pf} harvesters should return cargo without getting stuck"
            );

            // Every live node in the west arc must remain reachable.
            clear_units_and_occupancy(&mut sim);
            let harvester = UnitKind::harvester_for(sim.player_faction);
            let west_ids: Vec<u32> = sim
                .resources
                .iter()
                .filter(|n| {
                    n.amount > 0 && n.x.0 < Fx::from_int(-35).0 && n.x.0 > Fx::from_int(-58).0
                })
                .map(|n| n.id)
                .collect();
            assert!(
                west_ids.len() >= 4,
                "west base should keep a packed resource arc"
            );
            for (i, nid) in west_ids.iter().enumerate() {
                let uid = 200 + i as u32;
                // Start on the basin side of the HQ so the worker paths around the packed arc.
                push_harvester(&mut sim, uid, harvester, Fx::from_int(-40), Fx::ZERO);
                sim.cmd_gather(0, &[uid], *nid);
                let mut attached = false;
                for _ in 0..900 {
                    sim.step();
                    assert_units_clear_of_live_resources(&sim);
                    if sim.units.iter().any(|u| {
                        u.id == uid && u.harvest_ticks > 0 && u.harvest_node_id == Some(*nid)
                    }) {
                        attached = true;
                        break;
                    }
                }
                assert!(
                    attached,
                    "faction {pf} harvester could not reach west node {nid}"
                );
                clear_units_and_occupancy(&mut sim);
            }
        }
    }

    #[test]
    fn test_depleted_resource_node_stops_blocking_movement() {
        let mut sim = isolate_path_sim();
        let nx = Fx::from_int(-40);
        let ny = Fx::from_int(12);
        let radius = Fx::from_ratio(78, 100);
        let nid = push_resource_node(&mut sim, nx, ny, radius);
        if let Some(node) = sim.resources.iter_mut().find(|n| n.id == nid) {
            node.amount = 0;
        }

        let id = 90;
        sim.units.push(Unit::new(
            id,
            0,
            UnitKind::Ranger,
            nx.sub(Fx::from_int(3)),
            ny,
            terrain_height(nx.sub(Fx::from_int(3)), ny),
            0,
        ));
        sim.intents.resize(sim.units.len(), empty_intent());
        sim.cmd_move(0, &[id], nx, ny);

        let mut crossed = false;
        for _ in 0..600 {
            sim.step();
            let u = sim.units.iter().find(|u| u.id == id).unwrap();
            if Fx::within_dist(u.x.sub(nx), u.y.sub(ny), Fx::from_ratio(50, 100)) {
                crossed = true;
                break;
            }
        }
        assert!(
            crossed,
            "units should walk through a depleted resource node's former footprint"
        );
    }
