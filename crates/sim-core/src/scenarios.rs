use crate::economy::find_nearest_non_depleted_node;
use crate::fixed::{Fx, Rng32};
use crate::terrain::terrain_height;
use crate::types::{
    Building, BuildingKind, Faction, Obstacle, Order, ResourceKind, ResourceNode, TeamEconomy,
    TuningParams, Unit, UnitKind,
};

/// Sets up expanded Sector 09 (160×120) — Orbital Relay Basin for any `player_faction` vs `enemy_faction` matchup.
pub fn setup_matchup(
    player_faction: Faction,
    enemy_faction: Faction,
    seed: u32,
    units: &mut Vec<Unit>,
    obstacles: &mut Vec<Obstacle>,
    resources: &mut Vec<ResourceNode>,
    buildings: &mut Vec<Building>,
    economies: &mut [TeamEconomy; 2],
    next_unit_id: &mut u32,
    next_building_id: &mut u32,
    next_node_id: &mut u32,
) {
    units.clear();
    obstacles.clear();
    resources.clear();
    buildings.clear();
    *economies = [TeamEconomy::default(), TeamEconomy::default()];
    *next_unit_id = 1;
    *next_building_id = 1;
    *next_node_id = 1;
    let mut rng = Rng32::new(seed);

    // 1. Obstacles: Central Fractured Orbital Relay Core, 2 Relay Pylons, 4 Diagonal Cover Pillars
    obstacles.push(Obstacle {
        x: Fx::ZERO,
        y: Fx::ZERO,
        radius: Fx::from_ratio(42, 10),
        height: Fx::from_ratio(55, 10),
    });
    for py in [-24, 24] {
        obstacles.push(Obstacle {
            x: Fx::ZERO,
            y: Fx::from_int(py),
            radius: Fx::from_ratio(24, 10),
            height: Fx::from_ratio(38, 10),
        });
    }
    for (px, py) in [(-20, -14), (-20, 14), (20, -14), (20, 14)] {
        obstacles.push(Obstacle {
            x: Fx::from_int(px),
            y: Fx::from_int(py),
            radius: Fx::from_int(2),
            height: Fx::from_ratio(32, 10),
        });
    }

    // 2. Resource Nodes (34 nodes: West Main, East Main, 4 Natural Expansions, Central Contested Basin)
    let mut add_node = |kind: ResourceKind, x_i: i32, y_i: i32, amount: i32, radius_num: i32| {
        let x = Fx::from_int(x_i);
        let y = Fx::from_int(y_i);
        let z = terrain_height(x, y);
        let id = *next_node_id;
        *next_node_id = next_node_id.wrapping_add(1);
        resources.push(ResourceNode {
            id,
            kind,
            x,
            y,
            z,
            radius: Fx::from_ratio(radius_num, 100),
            amount,
            max_amount: amount,
            claimed_by_building: None,
        });
    };

    // West & East Main Base Resource Arcs
    for sx in [-1, 1] {
        for wy in [-10, -5, 5, 10] {
            add_node(ResourceKind::Alloy, sx * 71, wy, 1500, 95);
        }
        for fy in [-12, 12] {
            add_node(ResourceKind::Flux, sx * 65, fy, 1100, 100);
        }
        let res_y = if sx < 0 { -13 } else { 13 };
        add_node(ResourceKind::Resonance, sx * 67, res_y, 650, 95);
    }

    // 4 Natural Expansion Coves at (±24, ±44)
    for sx in [-1, 1] {
        for sy in [-1, 1] {
            let ex = sx * 24;
            let ey = sy * 44;
            add_node(ResourceKind::Alloy, ex - sx * 4, ey - sy * 3, 1400, 95);
            add_node(ResourceKind::Alloy, ex - sx * 4, ey + sy * 3, 1400, 95);
            add_node(ResourceKind::Flux, ex + sx * 4, ey, 1000, 100);
            add_node(ResourceKind::Resonance, ex, ey + sy * 5, 900, 105);
        }
    }

    // 4 High-Yield Central Orbital Relay Basin Contested Resonance Spires
    for (cx, cy) in [(-10, -10), (-10, 10), (10, -10), (10, 10)] {
        add_node(ResourceKind::Resonance, cx, cy, 1800, 115);
    }

    // 3. Command HQs on West (-62, 0) & East (+62, 0) High-Ground Plateaus
    for (team, faction, hq_x) in [
        (0u8, player_faction, -62),
        (1u8, enemy_faction, 62),
    ] {
        let x = Fx::from_int(hq_x);
        let y = Fx::ZERO;
        let z = terrain_height(x, y);
        let bid = *next_building_id;
        *next_building_id = next_building_id.wrapping_add(1);
        let max_hp = Fx::from_int(1800);
        let max_shield = if faction == Faction::Axiom {
            Fx::from_int(500)
        } else {
            Fx::ZERO
        };
        buildings.push(Building {
            id: bid,
            team,
            faction,
            kind: BuildingKind::CommandHQ,
            x,
            y,
            z,
            radius: Fx::from_ratio(32, 10),
            hp: max_hp,
            max_hp,
            shield: max_shield,
            max_shield,
            shield_regen_delay: 0,
            target_node_id: None,
            harvest_timer: 0,
            bloom_timer: 0,
            train_queue: Vec::new(),
            train_ticks_left: 0,
            train_total_ticks: 0,
            alive: true,
        });
    }

    // 4. Starting Harvesters (already gathering 1 Alloy, 1 Flux, 1 Resonance) + Starter Combat Force
    spawn_faction_force(units, resources, next_unit_id, 0, player_faction, Fx::from_int(-1), 0);
    spawn_faction_force(units, resources, next_unit_id, 1, enemy_faction, Fx::from_int(1), 2048);

    // Micro organic jitter on Team 1 combat spawn positions
    for u in units.iter_mut() {
        if u.team == 1 && !u.kind.is_harvester() {
            let jx = rng.next_signed_fx().mul(Fx::from_ratio(6, 100));
            let jy = rng.next_signed_fx().mul(Fx::from_ratio(6, 100));
            u.x = u.x.add(jx);
            u.y = u.y.add(jy);
            u.prev_x = u.x;
            u.prev_y = u.y;
        }
    }
}

fn spawn_faction_force(
    units: &mut Vec<Unit>,
    resources: &[ResourceNode],
    next_id: &mut u32,
    team: u8,
    faction: Faction,
    side_sign: Fx, // -1 for West (Team 0), +1 for East (Team 1)
    facing: i32,
) {
    // 3 Starting Harvesters around HQ (positioned cleanly on the side of their node)
    let harvester_kind = UnitKind::harvester_for(faction);
    let hx = side_sign.mul(Fx::from_ratio(665, 10));
    let targets = [
        (
            side_sign.mul(Fx::from_int(67)),
            if side_sign.0 < 0 { Fx::from_int(-13) } else { Fx::from_int(-12) },
            Fx::from_int(-5),
            if side_sign.0 < 0 { ResourceKind::Resonance } else { ResourceKind::Flux },
        ),
        (
            side_sign.mul(Fx::from_int(71)),
            Fx::from_int(-5),
            Fx::ZERO,
            ResourceKind::Alloy,
        ),
        (
            side_sign.mul(Fx::from_int(65)),
            if side_sign.0 < 0 { Fx::from_int(12) } else { Fx::from_int(13) },
            Fx::from_int(5),
            if side_sign.0 < 0 { ResourceKind::Flux } else { ResourceKind::Resonance },
        ),
    ];
    for (tx, ty, wy, pref_kind) in targets.iter() {
        let wz = terrain_height(hx, *wy);
        let id = *next_id;
        *next_id = next_id.wrapping_add(1);
        let mut u = Unit::new(id, team, harvester_kind, hx, *wy, wz, facing);
        if let Some(ni) = find_nearest_non_depleted_node(resources, *tx, *ty, Some(*pref_kind), Fx::from_int(12), false) {
            u.order = Order::Gather { node_id: resources[ni].id };
            u.harvest_node_id = Some(resources[ni].id);
        }
        units.push(u);
    }

    // Starter Combat Force near West/East Plateau Lip
    let front_x = side_sign.mul(Fx::from_int(48));
    let mid_x = side_sign.mul(Fx::from_int(51));
    let back_x = side_sign.mul(Fx::from_int(54));

    match faction {
        Faction::Vanguard => {
            spawn_grid(units, next_id, team, UnitKind::Aegis, 1, 2, front_x, Fx::ZERO, Fx::from_ratio(26, 10), facing);
            spawn_grid(units, next_id, team, UnitKind::Ranger, 2, 3, mid_x, Fx::ZERO, Fx::from_ratio(18, 10), facing);
            spawn_grid(units, next_id, team, UnitKind::Valkyrie, 1, 1, back_x, Fx::ZERO, Fx::from_int(4), facing);
        }
        Faction::Axiom => {
            spawn_grid(units, next_id, team, UnitKind::VectorDrone, 2, 3, front_x, Fx::ZERO, Fx::from_ratio(18, 10), facing);
            spawn_grid(units, next_id, team, UnitKind::Tessera, 1, 2, mid_x, Fx::ZERO, Fx::from_ratio(30, 10), facing);
            spawn_grid(units, next_id, team, UnitKind::NaniteWeaver, 1, 1, back_x, Fx::ZERO, Fx::from_int(4), facing);
        }
        Faction::Xenovir => {
            spawn_grid(units, next_id, team, UnitKind::NyxLasher, 2, 3, front_x, Fx::ZERO, Fx::from_ratio(18, 10), facing);
            spawn_grid(units, next_id, team, UnitKind::MawLeviathan, 1, 1, front_x.add(side_sign.mul(Fx::from_int(2))), Fx::ZERO, Fx::from_int(4), facing);
            spawn_grid(units, next_id, team, UnitKind::VesperSlinger, 1, 2, back_x, Fx::ZERO, Fx::from_ratio(26, 10), facing);
        }
    }
}

fn spawn_grid(
    units: &mut Vec<Unit>,
    next_id: &mut u32,
    team: u8,
    kind: UnitKind,
    cols: usize,
    rows: usize,
    cx: Fx,
    cy: Fx,
    spacing: Fx,
    facing: i32,
) {
    let half_w = spacing.mul(Fx::from_int((cols as i32) - 1)).mul(Fx::HALF);
    let half_h = spacing.mul(Fx::from_int((rows as i32) - 1)).mul(Fx::HALF);

    for r in 0..rows {
        for c in 0..cols {
            let x = cx.sub(half_w).add(spacing.mul(Fx::from_int(c as i32)));
            let y = cy.sub(half_h).add(spacing.mul(Fx::from_int(r as i32)));
            let z = terrain_height(x, y);
            let id = *next_id;
            *next_id = next_id.wrapping_add(1);
            units.push(Unit::new(id, team, kind, x, y, z, facing));
        }
    }
}

/// Deterministic AI Director for Team 1: manages Team 1 economy (training + upgrades + idle harvesters),
/// routes combat units down the N/S ramps into the Central Orbital Relay Basin, and triggers tactical abilities.
pub fn step_ai_director(
    tick: u32,
    enemy_faction: Faction,
    units: &mut [Unit],
    resources: &[ResourceNode],
    buildings: &mut [Building],
    economies: &mut [TeamEconomy; 2],
    tuning: &TuningParams,
) -> Option<(Vec<u32>, Fx, Fx)> {
    // AI Macro economy management every 60 ticks (even if aggressiveness is moderate)
    if tick % 60 == 15 {
        let harvester_count = units
            .iter()
            .filter(|u| u.alive && u.team == 1 && u.kind.is_harvester())
            .count();
        let combat_count = units
            .iter()
            .filter(|u| u.alive && u.team == 1 && !u.kind.is_harvester())
            .count();

        // Keep idle Team 1 harvesters working
        for u in units.iter_mut() {
            if u.alive && u.team == 1 && u.kind.is_harvester() && matches!(u.order, Order::Idle) {
                let pref_unclaimed =
                    u.kind == UnitKind::FabricatorDrone || u.kind == UnitKind::SporeForager;
                if let Some(ni) =
                    find_nearest_non_depleted_node(resources, u.x, u.y, None, Fx::ZERO, pref_unclaimed)
                        .or_else(|| {
                            find_nearest_non_depleted_node(resources, u.x, u.y, None, Fx::ZERO, false)
                        })
                {
                    u.order = Order::Gather { node_id: resources[ni].id };
                    u.harvest_node_id = Some(resources[ni].id);
                }
            }
        }

        // Train units & research upgrades from Team 1 HQ
        if let Some(hq) = buildings
            .iter_mut()
            .find(|b| b.alive && b.team == 1 && b.kind == BuildingKind::CommandHQ)
        {
            if hq.train_queue.len() < 3 && combat_count < 28 {
                let roster = UnitKind::trainable_roster(enemy_faction);
                let queued_harvesters = hq.train_queue.iter().filter(|k| k.is_harvester()).count();
                let desired = if harvester_count + queued_harvesters < 4 {
                    roster[0]
                } else if (tick / 60) % 5 == 0 {
                    roster[3] // T3 elite
                } else if (tick / 60) % 2 == 0 {
                    roster[2] // T2 tech
                } else {
                    roster[1] // T1 core
                };
                let c = desired.cost();
                if economies[1].spend(c.alloy, c.flux, c.resonance) {
                    hq.train_queue.push(desired);
                } else if economies[1].can_afford(roster[1].cost().alloy, 0, 0) && economies[1].alloy > 120 {
                    let c1 = roster[1].cost();
                    if economies[1].spend(c1.alloy, c1.flux, c1.resonance) {
                        hq.train_queue.push(roster[1]);
                    }
                }
            }

            // Research tech upgrades when floating Resonance
            if economies[1].resonance >= 95 {
                let upg_id = ((tick / 60) % 3) as u8;
                let lvl = economies[1].level_of(upg_id);
                if let Some((ca, cf, cr)) = TeamEconomy::upgrade_cost(upg_id, lvl) {
                    if economies[1].spend(ca, cf, cr) {
                        match upg_id {
                            0 => economies[1].weapon_level += 1,
                            1 => economies[1].armor_level += 1,
                            _ => economies[1].overdrive_level += 1,
                        }
                    }
                }
            }
        }
    }

    if tuning.ai_aggressiveness.0 <= 20 {
        return None;
    }
    // Wait 1 minute (60s * 60 ticks/s = 3600 ticks) before launching enemy attacks in the test scene
    const AI_ATTACK_DELAY_TICKS: u32 = 3600;
    if tick < AI_ATTACK_DELAY_TICKS || (tick % 24 != 0) {
        return None;
    }

    let mut sum_x = Fx::ZERO;
    let mut sum_y = Fx::ZERO;
    let mut count = 0i32;
    for u in units.iter() {
        if u.alive && u.team == 0 {
            sum_x = sum_x.add(u.x);
            sum_y = sum_y.add(u.y);
            count += 1;
        }
    }
    if count == 0 {
        return None;
    }
    let com_x = sum_x.div(Fx::from_int(count));
    let com_y = sum_y.div(Fx::from_int(count));

    let mut ability_ids = Vec::new();
    let ai_combat_alive = units
        .iter()
        .filter(|u| u.alive && u.team == 1 && !u.kind.is_harvester())
        .count();

    for (idx, u) in units.iter_mut().enumerate() {
        if !u.alive || u.team != 1 || u.kind.is_harvester() {
            continue;
        }

        // Wait until first wave has >= 6 combat units or 12 seconds elapsed before pushing across the center
        let aggro_push = tick >= 720 || ai_combat_alive >= 6;
        let (target_x, target_y) = if !aggro_push {
            // Contest central Resonance basin first
            (Fx::from_int(14), if idx % 2 == 0 { Fx::from_int(-14) } else { Fx::from_int(14) })
        } else if u.x > Fx::from_int(38) && tuning.ai_aggressiveness > Fx::from_ratio(7, 10) {
            (
                Fx::from_int(14),
                if idx % 2 == 0 { Fx::from_int(-23) } else { Fx::from_int(23) },
            )
        } else {
            (com_x, com_y)
        };

        u.order = Order::AttackMove {
            x: target_x,
            y: target_y,
        };

        // Trigger AI abilities once close to enemy force
        if u.ability_cooldown == 0
            && u.emp_silenced_ticks == 0
            && Fx::within_dist(com_x.sub(u.x), com_y.sub(u.y), Fx::from_int(10))
        {
            ability_ids.push(u.id);
        }
    }

    if ability_ids.is_empty() {
        None
    } else {
        Some((ability_ids, com_x, com_y))
    }
}
