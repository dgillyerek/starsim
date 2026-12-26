use super::combat::isolate_combat_sim;
use crate::types::UnitKind;
use crate::*;

    #[test]
    fn test_vanguard_shuttle_harvesting() {
        let mut sim = Simulation::new(0, 2, 101);
        let init_alloy = sim.economies[0].alloy;
        let init_flux = sim.economies[0].flux;
        let init_res = sim.economies[0].resonance;
        for _ in 0..600 {
            sim.step();
        }
        assert!(
            sim.economies[0].alloy > init_alloy,
            "Vanguard should harvest Alloy"
        );
        assert!(
            sim.economies[0].flux > init_flux,
            "Vanguard should harvest Flux"
        );
        assert!(
            sim.economies[0].resonance > init_res,
            "Vanguard should harvest Resonance"
        );
    }

    #[test]
    fn test_axiom_wireless_siphon_harvesting() {
        let mut sim = Simulation::new(1, 0, 202);
        let init_flux = sim.economies[0].flux;
        for _ in 0..600 {
            sim.step();
        }
        assert!(
            sim.economies[0].flux > init_flux,
            "FabricatorDrones should harvest Flux and return it to HQ"
        );
    }

    #[test]
    fn test_xenovir_bloom_tendril_harvesting() {
        let mut sim = Simulation::new(2, 1, 303);
        let init_res = sim.economies[0].resonance;
        for _ in 0..480 {
            sim.step();
        }
        assert!(
            sim.economies[0].resonance > init_res,
            "SporeForagers should directly harvest & return Resonance"
        );
        assert!(
            !sim.zones.is_empty(),
            "SporeForagers should seed BioBloom zones while feeding"
        );
    }


    pub(super) fn clear_units_and_occupancy(sim: &mut Simulation) {
        sim.units.clear();
        for node in &mut sim.resources {
            node.occupied_by = None;
        }
    }

    pub(super) fn push_harvester(sim: &mut Simulation, id: u32, kind: UnitKind, x: Fx, y: Fx) {
        let z = crate::terrain::terrain_height(x, y);
        sim.units.push(Unit::new(id, 0, kind, x, y, z, 0));
    }

    pub(super) fn west_node(sim: &Simulation, kind: crate::types::ResourceKind) -> u32 {
        sim.resources
            .iter()
            .find(|n| n.kind == kind && n.x.0 < 0 && n.amount > 0)
            .expect("west resource node")
            .id
    }

    fn assert_one_harvester_per_node(sim: &Simulation) {
        let mut seen = std::collections::BTreeSet::new();
        for u in &sim.units {
            if !u.alive || u.harvest_ticks == 0 {
                continue;
            }
            let nid = u
                .harvest_node_id
                .expect("an attached harvester must name its node");
            assert!(
                seen.insert(nid),
                "two harvesters attached to node {nid} at tick {}",
                sim.tick
            );
            let node = sim.resources.iter().find(|n| n.id == nid).unwrap();
            assert_eq!(
                node.occupied_by,
                Some(u.id),
                "node {nid} occupancy must match the attached harvester"
            );
        }
        for node in &sim.resources {
            let Some(uid) = node.occupied_by else {
                continue;
            };
            let holder = sim.units.iter().find(|u| u.id == uid);
            assert!(
                holder
                    .map(|u| u.alive && u.carry_amount == 0)
                    .unwrap_or(false),
                "node {} held by missing or departed harvester {uid}",
                node.id
            );
        }
    }

    #[test]
    fn test_second_harvester_redirects_to_free_node() {
        let mut sim = Simulation::new(0, 2, 11);
        clear_units_and_occupancy(&mut sim);
        let clicked = west_node(&sim, crate::types::ResourceKind::Alloy);
        push_harvester(
            &mut sim,
            21,
            UnitKind::ScavengerRig,
            Fx::from_int(-48),
            Fx::from_ratio(-20, 10),
        );
        push_harvester(
            &mut sim,
            20,
            UnitKind::ScavengerRig,
            Fx::from_int(-48),
            Fx::from_ratio(4, 10),
        );
        // Selection order is reversed; assignment still follows unit id.
        sim.cmd_gather(0, &[21, 20], clicked);

        let owner = sim
            .resources
            .iter()
            .find(|n| n.id == clicked)
            .unwrap()
            .occupied_by;
        assert_eq!(
            owner,
            Some(20),
            "lowest unit id should claim the clicked node"
        );
        let other = sim.units.iter().find(|u| u.id == 21).unwrap();
        match other.order {
            Order::Gather { node_id } => {
                assert_ne!(
                    node_id, clicked,
                    "second harvester should redirect to a free alloy node"
                );
                let node = sim.resources.iter().find(|n| n.id == node_id).unwrap();
                assert_eq!(node.kind, crate::types::ResourceKind::Alloy);
                assert_eq!(node.occupied_by, Some(21));
            }
            other_order => {
                panic!("redirected harvester should keep gathering, got {other_order:?}")
            }
        }

        let mut saw_first = false;
        let mut saw_second = false;
        for _ in 0..220 {
            sim.step();
            assert_one_harvester_per_node(&sim);
            if sim.units.iter().any(|u| u.id == 20 && u.harvest_ticks > 0) {
                saw_first = true;
            }
            if sim.units.iter().any(|u| u.id == 21 && u.harvest_ticks > 0) {
                saw_second = true;
            }
        }
        assert!(
            saw_first && saw_second,
            "both harvesters should attach to their own nodes"
        );
    }

    #[test]
    fn test_second_harvester_waits_then_takes_freed_node() {
        let mut sim = Simulation::new(0, 2, 13);
        clear_units_and_occupancy(&mut sim);
        let only = west_node(&sim, crate::types::ResourceKind::Alloy);
        for node in &mut sim.resources {
            if node.kind == crate::types::ResourceKind::Alloy && node.id != only {
                node.amount = 0;
            }
        }
        push_harvester(
            &mut sim,
            30,
            UnitKind::ScavengerRig,
            Fx::from_int(-48),
            Fx::from_ratio(-16, 10),
        );
        push_harvester(
            &mut sim,
            31,
            UnitKind::ScavengerRig,
            Fx::from_int(-48),
            Fx::from_ratio(2, 10),
        );
        sim.cmd_gather(0, &[30, 31], only);
        assert_eq!(
            sim.resources
                .iter()
                .find(|n| n.id == only)
                .unwrap()
                .occupied_by,
            Some(30)
        );
        let waiter = sim.units.iter().find(|u| u.id == 31).unwrap();
        assert!(matches!(waiter.order, Order::Gather { node_id } if node_id == only));
        assert_eq!(waiter.harvest_node_id, None);

        let node = sim.resources.iter().find(|n| n.id == only).unwrap().clone();
        let attach = crate::economy::attach_radius(UnitKind::ScavengerRig, &node);
        let mut occupant_attached = false;
        let mut settled = 0u32;
        for _ in 0..240 {
            sim.step();
            assert_one_harvester_per_node(&sim);
            let a = sim.units.iter().find(|u| u.id == 30).unwrap();
            let b = sim.units.iter().find(|u| u.id == 31).unwrap();
            if a.harvest_ticks > 0 {
                occupant_attached = true;
                assert_eq!(b.harvest_ticks, 0, "waiting harvester must not extract");
                settled += 1;
                if settled >= 40 {
                    break;
                }
            }
        }
        assert!(occupant_attached, "first harvester should attach");

        let b = sim.units.iter().find(|u| u.id == 31).unwrap();
        let dx = b.x.sub(node.x);
        let dy = b.y.sub(node.y);
        let queue_reach = attach.add(Fx::from_ratio(45, 100));
        assert!(
            Fx::within_dist(dx, dy, queue_reach),
            "queued harvester should wait at the node rim for an immediate handoff"
        );
        assert_eq!(b.harvest_ticks, 0, "queued harvester must not extract");
        assert!(
            UnitKind::ScavengerRig.can_stack(),
            "harvesters use the reusable stacking property"
        );

        sim.cmd_move(0, &[30], Fx::from_int(-40), Fx::ZERO);
        assert_eq!(
            sim.resources
                .iter()
                .find(|n| n.id == only)
                .unwrap()
                .occupied_by,
            None,
            "redirecting the occupant must free the node immediately"
        );

        let mut waiter_attached = false;
        for _ in 0..180 {
            sim.step();
            assert_one_harvester_per_node(&sim);
            if sim
                .units
                .iter()
                .any(|u| u.id == 31 && u.harvest_ticks > 0 && u.harvest_node_id == Some(only))
            {
                waiter_attached = true;
                break;
            }
        }
        assert!(
            waiter_attached,
            "waiter should attach after the occupant leaves"
        );
    }

    #[test]
    fn test_occupancy_releases_on_cargo_and_death() {
        let mut sim = Simulation::new(0, 2, 17);
        clear_units_and_occupancy(&mut sim);
        let only = west_node(&sim, crate::types::ResourceKind::Flux);
        for node in &mut sim.resources {
            if node.kind == crate::types::ResourceKind::Flux && node.id != only {
                node.amount = 0;
            }
        }
        let node = sim.resources.iter().find(|n| n.id == only).unwrap();
        let nx = node.x;
        let ny = node.y;
        push_harvester(
            &mut sim,
            40,
            UnitKind::ScavengerRig,
            nx.sub(Fx::from_int(3)),
            ny,
        );
        push_harvester(
            &mut sim,
            41,
            UnitKind::ScavengerRig,
            nx.sub(Fx::from_int(3)),
            ny.add(Fx::from_ratio(12, 10)),
        );
        sim.cmd_gather(0, &[40, 41], only);

        let mut released_for_cargo = false;
        for _ in 0..360 {
            sim.step();
            assert_one_harvester_per_node(&sim);
            let holder = sim.units.iter().find(|u| u.id == 40).unwrap();
            if holder.carry_amount > 0 {
                assert_ne!(
                    sim.resources
                        .iter()
                        .find(|n| n.id == only)
                        .unwrap()
                        .occupied_by,
                    Some(40),
                    "departing with cargo must release occupancy"
                );
                released_for_cargo = true;
                break;
            }
        }
        assert!(
            released_for_cargo,
            "first harvester should finish a cargo trip"
        );

        let mut waiter_took_slot = false;
        for _ in 0..180 {
            sim.step();
            assert_one_harvester_per_node(&sim);
            if sim
                .units
                .iter()
                .any(|u| u.id == 41 && u.harvest_ticks > 0 && u.harvest_node_id == Some(only))
            {
                waiter_took_slot = true;
                break;
            }
        }
        assert!(
            waiter_took_slot,
            "waiter should attach once the cargo carrier leaves"
        );

        // Kill the new occupant and confirm the slot opens for the survivor.
        if let Some(u) = sim.units.iter_mut().find(|u| u.id == 41) {
            u.alive = false;
            u.hp = Fx::ZERO;
        }
        sim.step();
        assert_ne!(
            sim.resources
                .iter()
                .find(|n| n.id == only)
                .unwrap()
                .occupied_by,
            Some(41),
            "a destroyed harvester must release occupancy"
        );
    }

    #[test]
    fn test_one_harvester_per_node_all_factions_and_resources() {
        let matchups = [(0u32, 2u32), (1, 0), (2, 1)];
        let kinds = [
            crate::types::ResourceKind::Alloy,
            crate::types::ResourceKind::Flux,
            crate::types::ResourceKind::Resonance,
        ];
        for (pf, ef) in matchups {
            for kind in kinds {
                let mut sim = Simulation::new(pf, ef, 19 + pf);
                clear_units_and_occupancy(&mut sim);
                let only = west_node(&sim, kind);
                for node in &mut sim.resources {
                    if node.kind == kind && node.id != only {
                        node.amount = 0;
                    }
                }
                let harvester = UnitKind::harvester_for(sim.player_faction);
                let node = sim.resources.iter().find(|n| n.id == only).unwrap();
                let nx = node.x;
                let ny = node.y;
                push_harvester(&mut sim, 50, harvester, nx.sub(Fx::from_int(3)), ny);
                push_harvester(
                    &mut sim,
                    51,
                    harvester,
                    nx.sub(Fx::from_int(3)),
                    ny.add(Fx::from_ratio(14, 10)),
                );
                sim.cmd_gather(0, &[51, 50], only);
                let mut attached = false;
                for _ in 0..200 {
                    sim.step();
                    assert_one_harvester_per_node(&sim);
                    let active = sim
                        .units
                        .iter()
                        .filter(|u| u.alive && u.harvest_ticks > 0)
                        .count();
                    assert!(
                        active <= 1,
                        "faction {pf:?} {kind:?} had {active} harvesters extracting at once"
                    );
                    if active == 1 {
                        attached = true;
                    }
                    let occupant_busy = sim.units.iter().any(|u| u.id == 50 && u.harvest_ticks > 0);
                    let waiter = sim.units.iter().find(|u| u.id == 51).unwrap();
                    if occupant_busy {
                        assert_eq!(
                            waiter.harvest_ticks, 0,
                            "queued harvester extracted while the node was occupied"
                        );
                    }
                }
                assert!(
                    attached,
                    "faction {pf:?} should attach one harvester to {kind:?}"
                );
            }
        }
    }

    #[test]
    fn test_gather_slot_assignment_is_deterministic() {
        let mut a = Simulation::new(0, 2, 23);
        let mut b = Simulation::new(0, 2, 23);
        clear_units_and_occupancy(&mut a);
        clear_units_and_occupancy(&mut b);
        let clicked = west_node(&a, crate::types::ResourceKind::Alloy);
        for sim in [&mut a, &mut b] {
            push_harvester(
                sim,
                60,
                UnitKind::ScavengerRig,
                Fx::from_int(-48),
                Fx::from_ratio(-10, 10),
            );
            push_harvester(
                sim,
                61,
                UnitKind::ScavengerRig,
                Fx::from_int(-48),
                Fx::from_ratio(10, 10),
            );
            sim.cmd_gather(0, &[61, 60], clicked);
        }
        for tick in 0..180 {
            a.step();
            b.step();
            assert_eq!(a.state_hash(), b.state_hash(), "diverged at tick {tick}");
            assert_one_harvester_per_node(&a);
        }
    }


    fn gather_target(sim: &Simulation, unit_id: u32) -> Option<u32> {
        sim.units
            .iter()
            .find(|u| u.id == unit_id)
            .and_then(|u| match u.order {
                Order::Gather { node_id } => Some(node_id),
                _ => None,
            })
    }

    fn count_gather_targets(sim: &Simulation, node_id: u32) -> usize {
        sim.units
            .iter()
            .filter(|u| {
                u.alive && matches!(u.order, Order::Gather { node_id: nid } if nid == node_id)
            })
            .count()
    }

    fn west_nodes_of_kind(sim: &Simulation, kind: crate::types::ResourceKind) -> Vec<u32> {
        sim.resources
            .iter()
            .filter(|n| {
                n.kind == kind
                    && n.amount > 0
                    && n.x.0 < Fx::from_int(-48).0
                    && n.x.0 > Fx::from_int(-58).0
            })
            .map(|n| n.id)
            .collect()
    }

    #[test]
    fn test_harvest_queue_two_targets_and_immediate_handoff() {
        let mut sim = Simulation::new(0, 2, 51);
        clear_units_and_occupancy(&mut sim);
        let only = west_node(&sim, crate::types::ResourceKind::Alloy);
        for node in &mut sim.resources {
            if node.kind == crate::types::ResourceKind::Alloy && node.id != only {
                node.amount = 0;
            }
        }
        let node = sim.resources.iter().find(|n| n.id == only).unwrap().clone();
        push_harvester(
            &mut sim,
            70,
            UnitKind::ScavengerRig,
            node.x.sub(Fx::from_int(3)),
            node.y,
        );
        push_harvester(
            &mut sim,
            71,
            UnitKind::ScavengerRig,
            node.x.sub(Fx::from_int(3)),
            node.y.add(Fx::from_ratio(8, 10)),
        );
        sim.cmd_gather(0, &[70, 71], only);
        assert_eq!(count_gather_targets(&sim, only), 2);
        assert_eq!(gather_target(&sim, 70), Some(only));
        assert_eq!(gather_target(&sim, 71), Some(only));

        let attach = crate::economy::attach_radius(UnitKind::ScavengerRig, &node);
        let mut waiter_ready = false;
        for _ in 0..240 {
            sim.step();
            assert_one_harvester_per_node(&sim);
            let miner = sim.units.iter().find(|u| u.id == 70).unwrap();
            let waiter = sim.units.iter().find(|u| u.id == 71).unwrap();
            if miner.harvest_ticks > 0 {
                assert_eq!(waiter.harvest_ticks, 0);
                if Fx::within_dist(
                    waiter.x.sub(node.x),
                    waiter.y.sub(node.y),
                    attach.add(Fx::from_ratio(45, 100)),
                ) {
                    waiter_ready = true;
                    break;
                }
            }
        }
        assert!(waiter_ready, "queued harvester should wait at the node rim");

        let mut released = false;
        for _ in 0..240 {
            sim.step();
            assert_one_harvester_per_node(&sim);
            if sim.units.iter().any(|u| u.id == 70 && u.carry_amount > 0) {
                released = true;
                break;
            }
        }
        assert!(released, "miner should finish a cargo cycle");

        let mut handoff_ticks = 0u32;
        let mut handed_off = false;
        for _ in 0..12 {
            sim.step();
            handoff_ticks += 1;
            assert_one_harvester_per_node(&sim);
            if sim
                .units
                .iter()
                .any(|u| u.id == 71 && u.harvest_ticks > 0 && u.harvest_node_id == Some(only))
            {
                handed_off = true;
                break;
            }
        }
        assert!(
            handed_off,
            "queued harvester should begin mining within {handoff_ticks} ticks of the occupant leaving"
        );
    }

    #[test]
    fn test_third_harvester_redirects_when_node_queue_is_full() {
        let mut sim = Simulation::new(0, 2, 53);
        clear_units_and_occupancy(&mut sim);
        let alloys = west_nodes_of_kind(&sim, crate::types::ResourceKind::Alloy);
        assert!(alloys.len() >= 2, "west base needs two alloy nodes");
        let first = alloys[0];
        let second = alloys[1];
        for node in &mut sim.resources {
            if node.kind == crate::types::ResourceKind::Alloy
                && node.id != first
                && node.id != second
            {
                node.amount = 0;
            }
        }
        let n0 = sim
            .resources
            .iter()
            .find(|n| n.id == first)
            .unwrap()
            .clone();
        push_harvester(
            &mut sim,
            80,
            UnitKind::ScavengerRig,
            n0.x.sub(Fx::from_int(3)),
            n0.y,
        );
        push_harvester(
            &mut sim,
            81,
            UnitKind::ScavengerRig,
            n0.x.sub(Fx::from_int(3)),
            n0.y.add(Fx::from_ratio(6, 10)),
        );
        push_harvester(
            &mut sim,
            82,
            UnitKind::ScavengerRig,
            n0.x.sub(Fx::from_int(3)),
            n0.y.sub(Fx::from_ratio(6, 10)),
        );
        sim.cmd_gather(0, &[82, 81, 80], first);
        assert_eq!(gather_target(&sim, 80), Some(first));
        assert_eq!(
            gather_target(&sim, 81),
            Some(second),
            "second harvester should take the free nearby node"
        );
        assert_eq!(
            gather_target(&sim, 82),
            Some(first),
            "third harvester should queue on the preferred node once every nearby node has a miner"
        );
        assert_eq!(count_gather_targets(&sim, first), 2);
        assert_eq!(count_gather_targets(&sim, second), 1);
        assert!(count_gather_targets(&sim, first) <= 2);
        assert!(count_gather_targets(&sim, second) <= 2);
    }

    #[test]
    fn test_timed_bounce_to_unmined_nearby_node() {
        let mut sim = Simulation::new(0, 2, 57);
        clear_units_and_occupancy(&mut sim);
        let alloys = west_nodes_of_kind(&sim, crate::types::ResourceKind::Alloy);
        assert!(alloys.len() >= 2);
        let node_a = alloys[0];
        let node_b = alloys[1];
        for node in &mut sim.resources {
            if node.kind == crate::types::ResourceKind::Alloy
                && node.id != node_a
                && node.id != node_b
            {
                node.amount = 0;
            }
        }
        let a = sim
            .resources
            .iter()
            .find(|n| n.id == node_a)
            .unwrap()
            .clone();
        let b = sim
            .resources
            .iter()
            .find(|n| n.id == node_b)
            .unwrap()
            .clone();
        push_harvester(
            &mut sim,
            90,
            UnitKind::ScavengerRig,
            a.x.sub(Fx::from_int(3)),
            a.y,
        );
        push_harvester(
            &mut sim,
            91,
            UnitKind::ScavengerRig,
            b.x.sub(Fx::from_int(3)),
            b.y,
        );
        push_harvester(
            &mut sim,
            92,
            UnitKind::ScavengerRig,
            a.x.sub(Fx::from_int(3)),
            a.y.add(Fx::from_ratio(7, 10)),
        );
        sim.cmd_gather(0, &[90], node_a);
        sim.cmd_gather(0, &[91], node_b);
        sim.cmd_gather(0, &[92], node_a);
        assert_eq!(gather_target(&sim, 92), Some(node_a));
        assert_eq!(count_gather_targets(&sim, node_a), 2);
        assert_eq!(count_gather_targets(&sim, node_b), 1);

        sim.cmd_move(0, &[91], Fx::from_int(-40), Fx::ZERO);
        assert_eq!(
            gather_target(&sim, 92),
            Some(node_a),
            "waiter should keep its node until the bounce cadence fires"
        );

        let mut bounced = false;
        let mut saw_hold = false;
        for _ in 0..(crate::economy::HARVEST_BOUNCE_INTERVAL_TICKS + 4) {
            let before = gather_target(&sim, 92);
            sim.step();
            assert_one_harvester_per_node(&sim);
            let after = gather_target(&sim, 92);
            if before == Some(node_a) && after == Some(node_a) {
                saw_hold = true;
            }
            if after == Some(node_b) {
                bounced = true;
                break;
            }
        }
        assert!(saw_hold, "bounce must not retarget on every tick");
        assert!(
            bounced,
            "queued harvester should bounce to the freed nearby node within the bounce interval"
        );
        assert_eq!(count_gather_targets(&sim, node_b), 1);
    }

    #[test]
    fn test_harvesters_spread_across_arc_with_two_per_node() {
        let mut sim = Simulation::new(0, 2, 59);
        clear_units_and_occupancy(&mut sim);
        let alloys = west_nodes_of_kind(&sim, crate::types::ResourceKind::Alloy);
        assert_eq!(alloys.len(), 4, "main base keeps a 4-node alloy crescent");
        let clicked = alloys[0];
        for i in 0..8u32 {
            push_harvester(
                &mut sim,
                100 + i,
                UnitKind::ScavengerRig,
                Fx::from_int(-48),
                Fx::from_ratio((i as i32) - 4, 2),
            );
        }
        let ids: Vec<u32> = (100..108).collect();
        sim.cmd_gather(0, &ids, clicked);
        for nid in &alloys {
            let n = count_gather_targets(&sim, *nid);
            assert!(
                n <= 2,
                "node {nid} has {n} targeting harvesters; cap is 2 while nodes remain"
            );
        }
        let assigned: usize = alloys
            .iter()
            .map(|nid| count_gather_targets(&sim, *nid))
            .sum();
        assert_eq!(
            assigned, 8,
            "every harvester should target a west alloy node"
        );
        let used = alloys
            .iter()
            .filter(|nid| count_gather_targets(&sim, **nid) > 0)
            .count();
        assert_eq!(used, 4, "harvesters should fan out across the alloy arc");
    }

    #[test]
    fn test_can_stack_property_allows_overlap_and_preserves_separation() {
        assert!(UnitKind::ScavengerRig.stats().can_stack);
        assert!(UnitKind::FabricatorDrone.stats().can_stack);
        assert!(UnitKind::SporeForager.stats().can_stack);
        assert!(!UnitKind::Ranger.stats().can_stack);
        assert!(!UnitKind::NyxLasher.stats().can_stack);

        let mut stacked = isolate_combat_sim();
        stacked.units.push(Unit::new(
            1,
            0,
            UnitKind::ScavengerRig,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        stacked.units.push(Unit::new(
            2,
            0,
            UnitKind::ScavengerRig,
            Fx::from_ratio(4, 100),
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        stacked.intents.resize(stacked.units.len(), empty_intent());
        for _ in 0..20 {
            stacked.step();
        }
        let h0 = stacked.units.iter().find(|u| u.id == 1).unwrap();
        let h1 = stacked.units.iter().find(|u| u.id == 2).unwrap();
        let stacked_sep = Fx::len(h0.x.sub(h1.x), h0.y.sub(h1.y));
        let hull = UnitKind::ScavengerRig
            .stats()
            .radius
            .add(UnitKind::ScavengerRig.stats().radius);
        assert!(
            stacked_sep < hull.sub(Fx::from_ratio(20, 100)),
            "stackable harvesters should be allowed to overlap, sep={:?}",
            stacked_sep.to_f32()
        );

        let mut separated = isolate_combat_sim();
        separated.units.push(Unit::new(
            1,
            0,
            UnitKind::Ranger,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        separated.units.push(Unit::new(
            2,
            0,
            UnitKind::Ranger,
            Fx::from_ratio(4, 100),
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        separated
            .intents
            .resize(separated.units.len(), empty_intent());
        for _ in 0..30 {
            separated.step();
        }
        let r0 = separated.units.iter().find(|u| u.id == 1).unwrap();
        let r1 = separated.units.iter().find(|u| u.id == 2).unwrap();
        let ranger_sep = Fx::len(r0.x.sub(r1.x), r0.y.sub(r1.y));
        let ranger_hull = UnitKind::Ranger
            .stats()
            .radius
            .add(UnitKind::Ranger.stats().radius)
            .sub(Fx::from_ratio(6, 100));
        assert!(
            ranger_sep >= ranger_hull,
            "non-stacking units must still separate, sep={:?}",
            ranger_sep.to_f32()
        );

        let mut mixed = isolate_combat_sim();
        mixed.units.push(Unit::new(
            1,
            0,
            UnitKind::ScavengerRig,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        mixed.units.push(Unit::new(
            2,
            0,
            UnitKind::Ranger,
            Fx::from_ratio(4, 100),
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        mixed.intents.resize(mixed.units.len(), empty_intent());
        for _ in 0..30 {
            mixed.step();
        }
        let mh = mixed.units.iter().find(|u| u.id == 1).unwrap();
        let mr = mixed.units.iter().find(|u| u.id == 2).unwrap();
        let mixed_sep = Fx::len(mh.x.sub(mr.x), mh.y.sub(mr.y));
        let mixed_hull = UnitKind::ScavengerRig
            .stats()
            .radius
            .add(UnitKind::Ranger.stats().radius)
            .sub(Fx::from_ratio(6, 100));
        assert!(
            mixed_sep >= mixed_hull,
            "stackable units still separate from non-stacking units"
        );

        let mut solid = isolate_combat_sim();
        let node_r = Fx::from_ratio(78, 100);
        solid.resources.push(crate::types::ResourceNode {
            id: 1,
            kind: crate::types::ResourceKind::Alloy,
            x: Fx::ZERO,
            y: Fx::ZERO,
            z: Fx::ZERO,
            radius: node_r,
            amount: 100,
            max_amount: 100,
            claimed_by_building: None,
            occupied_by: None,
        });
        solid.units.push(Unit::new(
            3,
            0,
            UnitKind::ScavengerRig,
            Fx::from_ratio(10, 100),
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        solid.intents.resize(solid.units.len(), empty_intent());
        for _ in 0..12 {
            solid.step();
        }
        let hu = solid.units.iter().find(|u| u.id == 3).unwrap();
        let clear = node_r
            .add(UnitKind::ScavengerRig.stats().radius)
            .sub(Fx::from_ratio(4, 100));
        assert!(
            !Fx::within_dist(hu.x, hu.y, clear),
            "stackable harvesters must still collide with resource nodes"
        );
    }

