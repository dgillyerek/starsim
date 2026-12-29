use crate::economy::{
    assign_harvester_at, assign_harvester_node, find_nearest_node_by_targets,
    find_nearest_non_depleted_node,
};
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

    // 2. Resource nodes. Coordinates are tenths of a world unit.
    // Main-base alloy forms a tight SC2 crescent just behind each HQ; flux and
    // resonance sit on the shoulders of that arc instead of stretching down the plateau.
    let mut add_node = |kind: ResourceKind, x_t: i32, y_t: i32, amount: i32, radius_num: i32| {
        let x = Fx::from_ratio(x_t, 10);
        let y = Fx::from_ratio(y_t, 10);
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
            occupied_by: None,
        });
    };

    // West & East main-base crescents behind each Command HQ at (±46, 0).
    // Alloy patches nearly touch (center gap ~0.1–0.2); flux vents cap the arc; one crystal sits in the back corner.
    for sx in [-1, 1] {
        add_node(ResourceKind::Alloy, sx * 514, -22, 1500, 78);
        add_node(ResourceKind::Alloy, sx * 526, -8, 1500, 78);
        add_node(ResourceKind::Alloy, sx * 526, 8, 1500, 78);
        add_node(ResourceKind::Alloy, sx * 514, 22, 1500, 78);
        add_node(ResourceKind::Flux, sx * 506, -42, 1100, 90);
        add_node(ResourceKind::Flux, sx * 506, 42, 1100, 90);
        add_node(ResourceKind::Resonance, sx * 544, -26, 650, 86);
    }

    // Four bastion expansion pads, each a compact 2-alloy + flux + crystal cluster.
    for sx in [-1, 1] {
        for sy in [-1, 1] {
            add_node(ResourceKind::Alloy, sx * 412, sy * 248, 1400, 78);
            add_node(ResourceKind::Alloy, sx * 426, sy * 262, 1400, 78);
            add_node(ResourceKind::Flux, sx * 404, sy * 268, 1000, 90);
            add_node(ResourceKind::Resonance, sx * 442, sy * 246, 900, 86);
        }
    }

    // 4 high-yield contested resonance spires on the sunken octagonal deck.
    for (cx, cy) in [(-110, 0), (110, 0), (0, -110), (0, 110)] {
        add_node(ResourceKind::Resonance, cx, cy, 1800, 100);
    }

    // 3. Command HQs on West (-46, 0) & East (+46, 0) Twin-Bastion Plateaus
    for (team, faction, hq_x) in [(0u8, player_faction, -46), (1u8, enemy_faction, 46)] {
        let x = Fx::from_int(hq_x);
        let y = Fx::ZERO;
        let z = terrain_height(x, y);
        let bid = *next_building_id;
        *next_building_id = next_building_id.wrapping_add(1);
        buildings.push(Building::completed(
            bid,
            team,
            faction,
            BuildingKind::CommandHQ,
            x,
            y,
            z,
        ));

        // T1/T2 production (north) and T3 production (south), beside the HQ toward the basin.
        // Offsets are tenths: ~1.2u of clear ground between footprints.
        let toward_center = if hq_x < 0 { 1 } else { -1 };
        let (t12, t3) = match faction {
            Faction::Vanguard => (BuildingKind::DropArmory, BuildingKind::StriderGantry),
            Faction::Axiom => (
                BuildingKind::ChassisCompiler,
                BuildingKind::SingularityForge,
            ),
            Faction::Xenovir => (BuildingKind::GestationPolyp, BuildingKind::ChrysalisPit),
        };
        // Drop Armory is scaled so Rangers and Aegis fit the doorway; park it farther
        // north so the larger footprint stays clear of the HQ and mineral line.
        let t12_y = if matches!(faction, Faction::Vanguard) { 100 } else { 50 };
        spawn_production_building(
            buildings,
            next_building_id,
            team,
            faction,
            t12,
            hq_x * 10 + toward_center * 38,
            t12_y,
        );
        spawn_production_building(
            buildings,
            next_building_id,
            team,
            faction,
            t3,
            hq_x * 10 + toward_center * 40,
            -53,
        );
    }

    // 4. Starting Harvesters (already gathering 1 Alloy, 1 Flux, 1 Resonance) + Starter Combat Force
    spawn_faction_force(
        units,
        resources,
        next_unit_id,
        0,
        player_faction,
        Fx::from_int(-1),
        0,
    );
    spawn_faction_force(
        units,
        resources,
        next_unit_id,
        1,
        enemy_faction,
        Fx::from_int(1),
        2048,
    );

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
    x_t: i32,
    y_t: i32,
) {
    let x = Fx::from_ratio(x_t, 10);
    let y = Fx::from_ratio(y_t, 10);
    let z = terrain_height(x, y);
    let bid = *next_building_id;
    *next_building_id = next_building_id.wrapping_add(1);
    buildings.push(Building::completed(bid, team, faction, kind, x, y, z));
}

fn team_supply_used(units: &[Unit], buildings: &[Building], team: u8) -> i32 {
    let mut used = 0i32;
    for u in units {
        if u.alive && u.team == team {
            used += u.kind.supply_cost();
        }
    }
    for b in buildings {
        if b.alive && b.team == team {
            for k in &b.train_queue {
                used += k.supply_cost();
            }
        }
    }
    used
}

fn team_supply_cap(buildings: &[Building], team: u8) -> i32 {
    let mut cap = 0i32;
    for b in buildings {
        if b.is_operational() && b.team == team {
            cap += b.kind.supply_provided();
        }
    }
    cap.min(crate::types::SUPPLY_MAX)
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
        if !b.is_operational() || b.team != team || b.kind != producer {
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
            .position(|b| b.is_operational() && b.team == team && b.kind == BuildingKind::CommandHQ)
    } else {
        None
    }
}

fn try_queue_ai_unit(
    units: &[Unit],
    buildings: &mut [Building],
    economies: &mut [TeamEconomy; 2],
    faction: Faction,
    desired: UnitKind,
    fallback: UnitKind,
) {
    let used = team_supply_used(units, buildings, 1);
    let cap = team_supply_cap(buildings, 1);
    let Some(bi) = find_producer_idx(buildings, 1, faction, desired) else {
        return;
    };
    if buildings[bi].train_queue.len() >= 3 {
        return;
    }
    let c = desired.cost();
    if used + desired.supply_cost() <= cap && economies[1].spend(c.alloy, c.flux, c.resonance) {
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
        if used + fallback.supply_cost() > cap {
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
    resources: &mut [ResourceNode],
    next_id: &mut u32,
    team: u8,
    faction: Faction,
    side_sign: Fx, // -1 for West (Team 0), +1 for East (Team 1)
    facing: i32,
) {
    // 3 starting harvesters in the lane between the HQ and the mineral crescent.
    let harvester_kind = UnitKind::harvester_for(faction);
    let targets = [
        (
            side_sign.mul(Fx::from_ratio(544, 10)),
            Fx::from_ratio(-26, 10),
            side_sign.mul(Fx::from_ratio(496, 10)),
            Fx::from_ratio(-28, 10),
            ResourceKind::Resonance,
        ),
        (
            side_sign.mul(Fx::from_ratio(526, 10)),
            Fx::from_ratio(8, 10),
            side_sign.mul(Fx::from_ratio(502, 10)),
            Fx::from_ratio(4, 10),
            ResourceKind::Alloy,
        ),
        (
            side_sign.mul(Fx::from_ratio(506, 10)),
            Fx::from_ratio(42, 10),
            side_sign.mul(Fx::from_ratio(490, 10)),
            Fx::from_ratio(42, 10),
            ResourceKind::Flux,
        ),
    ];
    for (tx, ty, hx, hy, pref_kind) in targets.iter() {
        let wz = terrain_height(*hx, *hy);
        let id = *next_id;
        *next_id = next_id.wrapping_add(1);
        let mut u = Unit::new(id, team, harvester_kind, *hx, *hy, wz, facing);
        if let Some(ni) = find_nearest_non_depleted_node(
            resources,
            *tx,
            *ty,
            Some(*pref_kind),
            Fx::from_int(12),
            false,
        ) {
            assign_harvester_node(units, resources, &mut u, resources[ni].id);
        }
        units.push(u);
    }

    // Starter Combat Force staged forward on West/East Bastion lip overlooking the chasm
    let front_x = side_sign.mul(Fx::from_int(35));
    let mid_x = side_sign.mul(Fx::from_int(38));
    let back_x = side_sign.mul(Fx::from_int(41));

    match faction {
        Faction::Vanguard => {
            spawn_grid(
                units,
                next_id,
                team,
                UnitKind::Aegis,
                1,
                2,
                front_x,
                Fx::ZERO,
                Fx::from_ratio(155, 100),
                facing,
            );
            spawn_grid(
                units,
                next_id,
                team,
                UnitKind::Ranger,
                2,
                3,
                mid_x,
                Fx::ZERO,
                Fx::from_ratio(115, 100),
                facing,
            );
            spawn_grid(
                units,
                next_id,
                team,
                UnitKind::Valkyrie,
                1,
                1,
                back_x,
                Fx::ZERO,
                Fx::from_ratio(22, 10),
                facing,
            );
        }
        Faction::Axiom => {
            spawn_grid(
                units,
                next_id,
                team,
                UnitKind::VectorDrone,
                2,
                3,
                front_x,
                Fx::ZERO,
                Fx::from_ratio(115, 100),
                facing,
            );
            spawn_grid(
                units,
                next_id,
                team,
                UnitKind::Tessera,
                1,
                2,
                mid_x,
                Fx::ZERO,
                Fx::from_ratio(155, 100),
                facing,
            );
            spawn_grid(
                units,
                next_id,
                team,
                UnitKind::NaniteWeaver,
                1,
                1,
                back_x,
                Fx::ZERO,
                Fx::from_ratio(21, 10),
                facing,
            );
        }
        Faction::Xenovir => {
            spawn_grid(
                units,
                next_id,
                team,
                UnitKind::NyxLasher,
                2,
                3,
                front_x,
                Fx::ZERO,
                Fx::from_ratio(115, 100),
                facing,
            );
            spawn_grid(
                units,
                next_id,
                team,
                UnitKind::MawLeviathan,
                1,
                1,
                front_x.add(side_sign.mul(Fx::from_int(2))),
                Fx::ZERO,
                Fx::from_ratio(22, 10),
                facing,
            );
            spawn_grid(
                units,
                next_id,
                team,
                UnitKind::VesperSlinger,
                1,
                2,
                back_x,
                Fx::ZERO,
                Fx::from_ratio(155, 100),
                facing,
            );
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
    resources: &mut [ResourceNode],
    buildings: &mut [Building],
    economies: &mut [TeamEconomy; 2],
    tuning: &TuningParams,
    attacks_unlocked: bool,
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
        let mut idle_harvesters: Vec<usize> = units
            .iter()
            .enumerate()
            .filter(|(_, u)| {
                u.alive && u.team == 1 && u.kind.is_harvester() && matches!(u.order, Order::Idle)
            })
            .map(|(i, _)| i)
            .collect();
        idle_harvesters.sort_by_key(|&i| units[i].id);
        for idx in idle_harvesters {
            let pref_unclaimed = units[idx].kind == UnitKind::FabricatorDrone
                || units[idx].kind == UnitKind::SporeForager;
            let ux = units[idx].x;
            let uy = units[idx].y;
            let uid = units[idx].id;
            if let Some(ni) =
                find_nearest_node_by_targets(units, resources, ux, uy, None, Fx::ZERO, 0, uid, None)
                    .or_else(|| {
                        find_nearest_node_by_targets(
                            units,
                            resources,
                            ux,
                            uy,
                            None,
                            Fx::ZERO,
                            1,
                            uid,
                            None,
                        )
                    })
                    .or_else(|| {
                        find_nearest_non_depleted_node(
                            resources,
                            ux,
                            uy,
                            None,
                            Fx::ZERO,
                            pref_unclaimed,
                        )
                    })
                    .or_else(|| {
                        find_nearest_non_depleted_node(resources, ux, uy, None, Fx::ZERO, false)
                    })
            {
                let nid = resources[ni].id;
                assign_harvester_at(units, idx, resources, nid);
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
            let t3_count = roster.len().saturating_sub(3).max(1);
            let t3_kind =
                roster[3 + ((tick / 60) as usize % t3_count).min(roster.len().saturating_sub(4))];
            let desired = if harvester_count + queued_harvesters < 4 {
                roster[0]
            } else if (tick / 60) % 5 == 0 {
                t3_kind // T3 elite (Vanguard cycles Valkyrie / Vulcan / Argus; Axiom cycles Weaver / Obelisk / Warden; Xenovir cycles Maw / Cantor / Bombard)
            } else if (tick / 60) % 2 == 0 {
                roster[2] // T2 tech
            } else {
                roster[1] // T1 core
            };
            if combat_count < 28 || desired.is_harvester() {
                try_queue_ai_unit(
                    units,
                    buildings,
                    economies,
                    enemy_faction,
                    desired,
                    roster[1],
                );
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
    if (!attacks_unlocked && tick < AI_ATTACK_DELAY_TICKS) || (tick % 24 != 0) {
        return None;
    }

    let launched = launch_ai_attack_wave(tick, units, tuning, false);
    if launched.ability_ids.is_empty() {
        None
    } else {
        Some((launched.ability_ids, launched.com_x, launched.com_y))
    }
}

/// 1 minute at 60 Hz. Automatic AI waves wait until this tick unless a launch is forced.
pub const AI_ATTACK_DELAY_TICKS: u32 = 3600;

pub struct AiAttackLaunch {
    pub units_ordered: u32,
    pub ability_ids: Vec<u32>,
    pub com_x: Fx,
    pub com_y: Fx,
}

/// Rally living Team 1 combat units toward the player force.
///
/// `force` skips the early "contest the basin" staging so a manual launch always
/// sends the wave at the player, even at tick 0.
pub fn launch_ai_attack_wave(
    tick: u32,
    units: &mut [Unit],
    tuning: &TuningParams,
    force: bool,
) -> AiAttackLaunch {
    let mut empty = AiAttackLaunch {
        units_ordered: 0,
        ability_ids: Vec::new(),
        com_x: Fx::ZERO,
        com_y: Fx::ZERO,
    };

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
        return empty;
    }
    let com_x = sum_x.div(Fx::from_int(count));
    let com_y = sum_y.div(Fx::from_int(count));
    empty.com_x = com_x;
    empty.com_y = com_y;

    let mut ability_ids = Vec::new();
    let mut units_ordered = 0u32;
    let ai_combat_alive = units
        .iter()
        .filter(|u| u.alive && u.team == 1 && !u.kind.is_harvester())
        .count();

    for (idx, u) in units.iter_mut().enumerate() {
        if !u.alive || u.team != 1 || u.kind.is_harvester() {
            continue;
        }

        // Wait until first wave has >= 6 combat units or 12 seconds elapsed before pushing across the center
        let aggro_push = force || tick >= 720 || ai_combat_alive >= 6;
        let (target_x, target_y) = if !aggro_push {
            // Contest central Resonance basin first
            (Fx::from_int(10), Fx::ZERO)
        } else if u.x > Fx::from_int(32) && tuning.ai_aggressiveness > Fx::from_ratio(7, 10) {
            (
                Fx::from_int(18),
                if idx % 2 == 0 {
                    Fx::from_int(-18)
                } else {
                    Fx::from_int(18)
                },
            )
        } else {
            (com_x, com_y)
        };

        u.order = Order::AttackMove {
            x: target_x,
            y: target_y,
        };
        units_ordered += 1;

        // Trigger AI abilities once close to enemy force
        if u.ability_cooldown == 0
            && u.emp_silenced_ticks == 0
            && Fx::within_dist(com_x.sub(u.x), com_y.sub(u.y), Fx::from_int(10))
        {
            ability_ids.push(u.id);
        }
    }

    AiAttackLaunch {
        units_ordered,
        ability_ids,
        com_x,
        com_y,
    }
}
