use crate::types::BuildingKind;
use crate::*;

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

fn assert_faction_can_build_supply(
    player_faction: u32,
    enemy_faction: u32,
    seed: u32,
    kind: BuildingKind,
    expected_hp: i32,
) {
    let mut sim = Simulation::new(player_faction, enemy_faction, seed);
    sim.tuning.ai_aggressiveness = Fx::ZERO;
    sim.economies[0].alloy = 2000;
    sim.economies[0].flux = 800;
    sim.economies[0].resonance = 200;
    let cap_before = sim.supply_cap(0);
    // (-40, 12) sits within Vanguard Drop Armory sight, Axiom HQ Mesh-Link, and Xenovir HQ BioBloom.
    assert!(
        sim.cmd_build(0, kind as u8, Fx::from_int(-40), Fx::from_int(12)),
        "{:?} should be buildable for its faction",
        kind
    );
    assert_eq!(
        sim.supply_cap(0),
        cap_before,
        "unfinished supply buildings must not grant supply"
    );
    finish_latest_construction(&mut sim, kind);
    let built = sim
        .buildings
        .iter()
        .find(|b| b.alive && b.team == 0 && b.kind == kind)
        .expect("supply building");
    assert!(built.is_complete());
    assert_eq!(built.max_hp, Fx::from_int(expected_hp));
    assert_eq!(built.kind.supply_provided(), 8);
    assert_eq!(sim.supply_cap(0), cap_before + 8);
}

#[test]
fn test_each_faction_can_build_its_supply_building() {
    assert_faction_can_build_supply(0, 2, 1201, BuildingKind::VanguardSupplyDepot, 600);
    assert_faction_can_build_supply(1, 0, 1202, BuildingKind::AxiomSupplyCapacitor, 440);
    assert_faction_can_build_supply(2, 0, 1203, BuildingKind::XenovirSupplyNode, 520);
}

#[test]
fn test_supply_buildings_are_faction_locked() {
    let mut sim = Simulation::new(0, 2, 1204);
    sim.economies[0].alloy = 2000;
    assert!(!sim.cmd_build(
        0,
        BuildingKind::AxiomSupplyCapacitor as u8,
        Fx::from_int(-40),
        Fx::from_int(18)
    ));
    assert!(!sim.cmd_build(
        0,
        BuildingKind::XenovirSupplyNode as u8,
        Fx::from_int(-40),
        Fx::from_int(18)
    ));
}
