use crate::terrain::terrain_height;
use crate::types::{Building, BuildingKind, UnitKind};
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

fn spawn_complete_turret(sim: &mut Simulation, kind: BuildingKind, x: i32, y: i32) -> u32 {
    let faction = kind.faction().unwrap();
    let id = sim
        .buildings
        .iter()
        .map(|b| b.id)
        .max()
        .unwrap_or(0)
        .wrapping_add(1);
    let fx = Fx::from_int(x);
    let fy = Fx::from_int(y);
    sim.buildings.push(Building::completed(
        id,
        0,
        faction,
        kind,
        fx,
        fy,
        terrain_height(fx, fy),
    ));
    id
}

#[test]
fn test_faction_turrets_construct_from_workers() {
    let mut sim = Simulation::new(0, 2, 901);
    sim.economies[0].alloy = 2000;
    sim.economies[0].flux = 800;
    sim.economies[0].resonance = 200;
    assert!(sim.cmd_build(
        0,
        BuildingKind::VanguardBastion as u8,
        Fx::from_int(-40),
        Fx::from_int(12)
    ));
    finish_latest_construction(&mut sim, BuildingKind::VanguardBastion);
    let bastion = sim
        .buildings
        .iter()
        .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::VanguardBastion)
        .expect("bastion");
    assert!(bastion.is_complete());
    assert_eq!(bastion.max_hp, Fx::from_int(780));
    assert!(bastion.nav_stamped);

    let mut axiom = Simulation::new(1, 0, 902);
    axiom.economies[0].alloy = 2000;
    axiom.economies[0].flux = 800;
    assert!(axiom.cmd_build(
        0,
        BuildingKind::AxiomSentinel as u8,
        Fx::from_int(-40),
        Fx::from_int(18)
    ));
    finish_latest_construction(&mut axiom, BuildingKind::AxiomSentinel);

    let mut xeno = Simulation::new(2, 0, 903);
    xeno.economies[0].alloy = 2000;
    xeno.economies[0].flux = 800;
    assert!(xeno.cmd_build(
        0,
        BuildingKind::XenovirSpine as u8,
        Fx::from_int(-40),
        Fx::from_int(18)
    ));
    finish_latest_construction(&mut xeno, BuildingKind::XenovirSpine);
}

#[test]
fn test_turret_tech_requirement_blocks_without_t12() {
    let mut sim = Simulation::new(1, 0, 904);
    sim.economies[0].alloy = 2000;
    sim.economies[0].flux = 800;
    for b in &mut sim.buildings {
        if b.kind == BuildingKind::ChassisCompiler {
            b.alive = false;
        }
    }
    assert!(!sim.cmd_build(
        0,
        BuildingKind::AxiomSentinel as u8,
        Fx::from_int(-40),
        Fx::from_int(18)
    ));
}

#[test]
fn test_sentinel_hits_ground_and_air_in_range() {
    let mut sim = Simulation::new(1, 0, 905);
    sim.units.clear();
    sim.projectiles.clear();
    let _ = spawn_complete_turret(&mut sim, BuildingKind::AxiomSentinel, -20, 0);

    let mut ranger = Unit::new(
        11,
        1,
        UnitKind::Ranger,
        Fx::from_int(-14),
        Fx::ZERO,
        terrain_height(Fx::from_int(-14), Fx::ZERO),
        0,
    );
    ranger.order = Order::HoldPosition;
    sim.units.push(ranger);
    let ranger_hp = sim.units[0].hp;
    for _ in 0..90 {
        sim.step();
    }
    assert!(
        sim.units.iter().any(|u| u.id == 11 && u.hp < ranger_hp)
            || sim.units.iter().all(|u| u.id != 11 || !u.alive),
        "Sentinel should damage ground targets in range"
    );

    sim.units.clear();
    let mut drone = Unit::new(
        12,
        1,
        UnitKind::VectorDrone,
        Fx::from_int(-20),
        Fx::from_int(6),
        terrain_height(Fx::from_int(-20), Fx::from_int(6)),
        0,
    );
    drone.order = Order::HoldPosition;
    sim.units.push(drone);
    let drone_hp = sim.units[0].hp;
    let drone_sh = sim.units[0].shield;
    if let Some(t) = sim
        .buildings
        .iter_mut()
        .find(|b| b.kind == BuildingKind::AxiomSentinel)
    {
        t.weapon_cooldown = 0;
        t.turret_target_id = 0;
    }
    for _ in 0..90 {
        sim.step();
    }
    let drone_after = sim.units.iter().find(|u| u.id == 12);
    assert!(
        drone_after
            .map(|u| !u.alive || u.hp < drone_hp || u.shield < drone_sh)
            .unwrap_or(true),
        "Sentinel should hit hovering air targets"
    );
}

#[test]
fn test_bastion_ignores_air_and_respects_range() {
    let mut sim = Simulation::new(0, 1, 906);
    sim.units.clear();
    sim.projectiles.clear();
    let _ = spawn_complete_turret(&mut sim, BuildingKind::VanguardBastion, -20, 0);

    let mut drone = Unit::new(
        21,
        1,
        UnitKind::VectorDrone,
        Fx::from_int(-16),
        Fx::ZERO,
        terrain_height(Fx::from_int(-16), Fx::ZERO),
        0,
    );
    drone.order = Order::HoldPosition;
    sim.units.push(drone);
    let drone_hp = sim.units[0].hp;
    let drone_sh = sim.units[0].shield;
    for _ in 0..120 {
        sim.step();
    }
    let drone_after = sim.units.iter().find(|u| u.id == 21).unwrap();
    assert_eq!(drone_after.hp, drone_hp);
    assert_eq!(drone_after.shield, drone_sh);

    let mut far = Unit::new(
        22,
        1,
        UnitKind::Ranger,
        Fx::from_int(-4),
        Fx::ZERO,
        terrain_height(Fx::from_int(-4), Fx::ZERO),
        0,
    );
    far.order = Order::HoldPosition;
    sim.units.push(far);
    let far_hp = sim.units.iter().find(|u| u.id == 22).unwrap().hp;
    for _ in 0..90 {
        sim.step();
    }
    assert_eq!(
        sim.units.iter().find(|u| u.id == 22).unwrap().hp,
        far_hp,
        "Bastion should not fire beyond attack range"
    );

    let mut near = Unit::new(
        23,
        1,
        UnitKind::Ranger,
        Fx::from_int(-15),
        Fx::ZERO,
        terrain_height(Fx::from_int(-15), Fx::ZERO),
        0,
    );
    near.order = Order::HoldPosition;
    sim.units.push(near);
    let near_hp = sim.units.iter().find(|u| u.id == 23).unwrap().hp;
    for _ in 0..150 {
        sim.step();
    }
    let near_after = sim.units.iter().find(|u| u.id == 23).unwrap();
    assert!(
        !near_after.alive || near_after.hp < near_hp,
        "Bastion should damage ground units inside range"
    );
}

#[test]
fn test_spine_applies_slow_and_dot() {
    let mut sim = Simulation::new(2, 0, 907);
    sim.units.clear();
    sim.projectiles.clear();
    let _ = spawn_complete_turret(&mut sim, BuildingKind::XenovirSpine, -20, 0);
    let mut ranger = Unit::new(
        31,
        1,
        UnitKind::Ranger,
        Fx::from_int(-15),
        Fx::ZERO,
        terrain_height(Fx::from_int(-15), Fx::ZERO),
        0,
    );
    ranger.order = Order::HoldPosition;
    sim.units.push(ranger);
    let mut slowed = false;
    let mut dotted = false;
    for _ in 0..180 {
        sim.step();
        if let Some(u) = sim.units.iter().find(|u| u.id == 31) {
            if u.spine_slow_ticks > 0 {
                slowed = true;
            }
            if u.spine_dot_ticks > 0 {
                dotted = true;
            }
        }
    }
    assert!(slowed, "Spine hits should slow the target");
    assert!(dotted, "Spine hits should apply damage over time");
}

#[test]
fn test_turret_destruction_releases_nav_footprint() {
    let mut sim = Simulation::new(0, 2, 908);
    sim.economies[0].alloy = 2000;
    sim.economies[0].flux = 800;
    assert!(sim.cmd_build(
        0,
        BuildingKind::VanguardBastion as u8,
        Fx::from_int(-40),
        Fx::from_int(12)
    ));
    finish_latest_construction(&mut sim, BuildingKind::VanguardBastion);
    let (bx, by, br) = {
        let b = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.kind == BuildingKind::VanguardBastion && b.team == 0)
            .unwrap();
        (b.x, b.y, b.radius)
    };
    assert!(!sim.map.is_walkable(bx, by) || !sim.map.is_buildable(bx, by));
    if let Some(b) = sim
        .buildings
        .iter_mut()
        .find(|b| b.alive && b.kind == BuildingKind::VanguardBastion && b.team == 0)
    {
        b.hp = Fx::ZERO;
        b.alive = false;
    }
    sim.step();
    let still = sim
        .buildings
        .iter()
        .any(|b| b.alive && b.kind == BuildingKind::VanguardBastion && b.team == 0);
    assert!(!still);
    assert!(
        sim.map.is_walkable(bx, by),
        "Destroyed turret should free its nav footprint"
    );
    let _ = br;
}
