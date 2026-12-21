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

    // 1. Obstacles: Hero Central Fractured Orbital Relay Core at (0, 0) (clean iconic octagonal deck)
    obstacles.push(Obstacle {
        x: Fx::ZERO,
        y: Fx::ZERO,
        radius: Fx::from_ratio(44, 10),
        height: Fx::from_ratio(85, 10),
    });

    // 2. Resource Nodes (26 nodes: West Main, East Main, 4 Bastion Expansion Pads, 4 Central Contested Spires)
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

    // West & East Main Base Resource Arcs tucked cleanly behind each Command HQ at (±46, 0)
    for sx in [-1, 1] {
        for wy in [-8, -4, 4, 8] {
            add_node(ResourceKind::Alloy, sx * 53, wy, 1500, 95);
        }
        for fy in [-11, 11] {
            add_node(ResourceKind::Flux, sx * 49, fy, 1100, 100);
        }
        let res_y = if sx < 0 { -10 } else { 10 };
        add_node(ResourceKind::Resonance, sx * 52, res_y, 650, 95);
    }

    // 4 Bastion Expansion Pads (NW/SW/NE/SE) placed cleanly around outer rim of each octagonal helipad
    for sx in [-1, 1] {
        for sy in [-1, 1] {
            add_node(ResourceKind::Alloy, sx * 47, sy * 29, 1400, 95);
            add_node(ResourceKind::Alloy, sx * 41, sy * 32, 1400, 95);
            add_node(ResourceKind::Flux, sx * 30, sy * 31, 1000, 100);
            add_node(ResourceKind::Resonance, sx * 48, sy * 20, 900, 105);
        }
    }

    // 4 High-Yield Central Contested Resonance Spires on the sunken octagonal deck
    for (cx, cy) in [(-11, 0), (11, 0), (0, -11), (0, 11)] {
        add_node(ResourceKind::Resonance, cx, cy, 1800, 110);
    }

    // 3. Command HQs on West (-46, 0) & East (+46, 0) Twin-Bastion Plateaus
    for (team, faction, hq_x) in [
        (0u8, player_faction, -46),
        (1u8, enemy_faction, 46),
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

        // T1/T2 production (north) and T3 production (south), facing the basin.
        let toward_center = if hq_x < 0 { 1 } else { -1 };
        let (t12, t3) = match faction {
            Faction::Vanguard => (BuildingKind::DropArmory, BuildingKind::StriderGantry),
            Faction::Axiom => (BuildingKind::ChassisCompiler, BuildingKind::SingularityForge),
            Faction::Xenovir => (BuildingKind::GestationPolyp, BuildingKind::ChrysalisPit),
        };
        spawn_production_building(
            buildings,
            next_building_id,
            team,
            faction,
            t12,
            hq_x + toward_center * 5,
            9,
        );
        spawn_production_building(
            buildings,
            next_building_id,
            team,
            faction,
            t3,
            hq_x + toward_center * 5,
            -9,
        );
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

fn spawn_production_building(
    buildings: &mut Vec<Building>,
    next_building_id: &mut u32,
    team: u8,
    faction: Faction,
    kind: BuildingKind,
    x_i: i32,
    y_i: i32,
) {
    let stats = kind.stats(faction);
    let x = Fx::from_int(x_i);
    let y = Fx::from_int(y_i);
    let z = terrain_height(x, y);
    let bid = *next_building_id;
    *next_building_id = next_building_id.wrapping_add(1);
    buildings.push(Building {
        id: bid,
        team,
        faction,
        kind,
        x,
        y,
        z,
        radius: stats.radius,
        hp: stats.max_hp,
        max_hp: stats.max_hp,
        shield: stats.max_shield,
        max_shield: stats.max_shield,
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

fn find_producer_idx(
    buildings: &[Building],
    team: u8,
    faction: Faction,
    kind: UnitKind,
) -> Option<usize> {
    let producer = BuildingKind::producer_for(faction, kind);
    let mut best: Option<usize> = None;
    let mut best_len = usize::MAX;
    let mut best_id = u32::MAX;
    let mut matching_alive = false;
    for (i, b) in buildings.iter().enumerate() {
        if !b.alive || b.team != team || b.kind != producer {
            continue;
        }
        matching_alive = true;
        let qlen = b.train_queue.len();
        if qlen < best_len || (qlen == best_len && b.id < best_id) {
            best = Some(i);
            best_len = qlen;
            best_id = b.id;
        }
    }
    if matching_alive {
        return best;
    }
    if producer != BuildingKind::CommandHQ {
        buildings
            .iter()
            .position(|b| b.alive && b.team == team && b.kind == BuildingKind::CommandHQ)
    } else {
        None
    }
}

fn try_queue_ai_unit(
    buildings: &mut [Building],
    economies: &mut [TeamEconomy; 2],
    faction: Faction,
    desired: UnitKind,
    fallback: UnitKind,
) {
    let Some(bi) = find_producer_idx(buildings, 1, faction, desired) else {
        return;
    };
    if buildings[bi].train_queue.len() >= 3 {
        return;
    }
    let c = desired.cost();
    if economies[1].spend(c.alloy, c.flux, c.resonance) {
        buildings[bi].train_queue.push(desired);
        return;
    }
    if economies[1].can_afford(fallback.cost().alloy, 0, 0) && economies[1].alloy > 120 {
        let Some(fbi) = find_producer_idx(buildings, 1, faction, fallback) else {
            return;
        };
        if buildings[fbi].train_queue.len() >= 3 {
            return;
        }
        let c1 = fallback.cost();
        if economies[1].spend(c1.alloy, c1.flux, c1.resonance) {
            buildings[fbi].train_queue.push(fallback);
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
    // 3 Starting Harvesters around HQ (positioned cleanly behind HQ toward resources)
    let harvester_kind = UnitKind::harvester_for(faction);
    let hx = side_sign.mul(Fx::from_ratio(495, 10));
    let targets = [
        (
            side_sign.mul(Fx::from_int(52)),
            if side_sign.0 < 0 { Fx::from_int(-10) } else { Fx::from_int(-11) },
            Fx::from_int(-4),
            if side_sign.0 < 0 { ResourceKind::Resonance } else { ResourceKind::Flux },
        ),
        (
            side_sign.mul(Fx::from_int(53)),
            Fx::from_int(-4),
            Fx::ZERO,
            ResourceKind::Alloy,
        ),
        (
            side_sign.mul(Fx::from_int(49)),
            if side_sign.0 < 0 { Fx::from_int(11) } else { Fx::from_int(10) },
            Fx::from_int(4),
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

    // Starter Combat Force staged forward on West/East Bastion lip overlooking the chasm
    let front_x = side_sign.mul(Fx::from_int(35));
    let mid_x = side_sign.mul(Fx::from_int(38));
    let back_x = side_sign.mul(Fx::from_int(41));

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

        // Train units from the matching producer (T1/T2 + T3 buildings, harvesters on HQ)
        // and research upgrades from Team 1 HQ.
        {
            let roster = UnitKind::trainable_roster(enemy_faction);
            let queued_harvesters: usize = buildings
                .iter()
                .filter(|b| b.alive && b.team == 1)
                .map(|b| b.train_queue.iter().filter(|k| k.is_harvester()).count())
                .sum();
            let desired = if harvester_count + queued_harvesters < 4 {
                roster[0]
            } else if (tick / 60) % 5 == 0 {
                roster[3] // T3 elite
            } else if (tick / 60) % 2 == 0 {
                roster[2] // T2 tech
            } else {
                roster[1] // T1 core
            };
            if combat_count < 28 || desired.is_harvester() {
                try_queue_ai_unit(buildings, economies, enemy_faction, desired, roster[1]);
            }

            if buildings
                .iter()
                .any(|b| b.alive && b.team == 1 && b.kind == BuildingKind::CommandHQ)
            {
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
            (Fx::from_int(10), Fx::ZERO)
        } else if u.x > Fx::from_int(32) && tuning.ai_aggressiveness > Fx::from_ratio(7, 10) {
            (
                Fx::from_int(18),
                if idx % 2 == 0 { Fx::from_int(-18) } else { Fx::from_int(18) },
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
