use crate::fixed::{Fx, Rng32};
use crate::terrain::terrain_height;
use crate::types::{Faction, Obstacle, Order, TuningParams, Unit, UnitKind};

/// Sets up Sector 09 — Orbital Relay Basin for any `player_faction` vs `enemy_faction` matchup.
pub fn setup_matchup(
    player_faction: Faction,
    enemy_faction: Faction,
    seed: u32,
    units: &mut Vec<Unit>,
    obstacles: &mut Vec<Obstacle>,
    next_unit_id: &mut u32,
) {
    units.clear();
    obstacles.clear();
    *next_unit_id = 1;
    let mut rng = Rng32::new(seed);

    // Sector 09 Obstacles: Central Fractured Orbital Relay Core + 2 Flanking Relay Pylons
    obstacles.push(Obstacle {
        x: Fx::ZERO,
        y: Fx::ZERO,
        radius: Fx::from_ratio(30, 10),
        height: Fx::from_ratio(42, 10),
    });
    obstacles.push(Obstacle {
        x: Fx::ZERO,
        y: Fx::from_int(-13),
        radius: Fx::from_ratio(18, 10),
        height: Fx::from_ratio(28, 10),
    });
    obstacles.push(Obstacle {
        x: Fx::ZERO,
        y: Fx::from_int(13),
        radius: Fx::from_ratio(18, 10),
        height: Fx::from_ratio(28, 10),
    });

    // Team 0 spawns on West High-Ground Plateau (x = -26..-21)
    spawn_faction_force(units, next_unit_id, 0, player_faction, Fx::from_int(-1), 0);

    // Team 1 spawns on East High-Ground Plateau (x = +21..+26)
    spawn_faction_force(units, next_unit_id, 1, enemy_faction, Fx::from_int(1), 2048);

    // Micro organic jitter on Team 1 spawn positions
    for u in units.iter_mut() {
        if u.team == 1 {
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
    next_id: &mut u32,
    team: u8,
    faction: Faction,
    side_sign: Fx, // -1 for West (Team 0), +1 for East (Team 1)
    facing: i32,
) {
    let front_x = side_sign.mul(Fx::from_ratio(215, 10));
    let mid_x = side_sign.mul(Fx::from_ratio(238, 10));
    let back_x = side_sign.mul(Fx::from_ratio(262, 10));

    match faction {
        Faction::Vanguard => {
            // 4 Aegis Enforcers frontline, 10 Rangers mid, 2 Valkyrie Walkers back
            spawn_grid(units, next_id, team, UnitKind::Aegis, 1, 4, front_x, Fx::ZERO, Fx::from_ratio(22, 10), facing);
            spawn_grid(units, next_id, team, UnitKind::Ranger, 2, 5, mid_x, Fx::ZERO, Fx::from_ratio(15, 10), facing);
            spawn_grid(units, next_id, team, UnitKind::Valkyrie, 1, 2, back_x, Fx::ZERO, Fx::from_int(5), facing);
        }
        Faction::Axiom => {
            // 10 Vector Drones frontline/mid, 3 Tesseras, 2 Nanite Weavers back
            spawn_grid(units, next_id, team, UnitKind::VectorDrone, 2, 5, front_x, Fx::ZERO, Fx::from_ratio(16, 10), facing);
            spawn_grid(units, next_id, team, UnitKind::Tessera, 1, 3, mid_x, Fx::ZERO, Fx::from_ratio(30, 10), facing);
            spawn_grid(units, next_id, team, UnitKind::NaniteWeaver, 1, 2, back_x, Fx::ZERO, Fx::from_int(5), facing);
        }
        Faction::Xenovir => {
            // 10 Nyx Lashers frontline, 2 Maw Leviathans tanking, 4 Vesper Slingers back
            spawn_grid(units, next_id, team, UnitKind::NyxLasher, 2, 5, front_x, Fx::ZERO, Fx::from_ratio(16, 10), facing);
            spawn_grid(units, next_id, team, UnitKind::MawLeviathan, 1, 2, mid_x, Fx::ZERO, Fx::from_int(5), facing);
            spawn_grid(units, next_id, team, UnitKind::VesperSlinger, 1, 4, back_x, Fx::ZERO, Fx::from_ratio(24, 10), facing);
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

/// Deterministic AI Director for Team 1: routes forces down North/South ramps into Sector 09 basin
/// and triggers race abilities tactically when engaged.
pub fn step_ai_director(
    tick: u32,
    units: &mut [Unit],
    tuning: &TuningParams,
) -> Option<(Vec<u32>, Fx, Fx)> {
    if tuning.ai_aggressiveness.0 <= 20 {
        return None;
    }
    if tick < 30 || (tick % 18 != 0) {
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

    for (idx, u) in units.iter_mut().enumerate() {
        if !u.alive || u.team != 1 {
            continue;
        }
        // Split initial advance slightly across North & South ramps before converging
        let target_y = if u.x > Fx::from_int(14) && tuning.ai_aggressiveness > Fx::from_ratio(7, 10) {
            if idx % 2 == 0 {
                Fx::from_int(-8)
            } else {
                Fx::from_int(8)
            }
        } else {
            com_y
        };
        let target_x = if u.x > Fx::from_int(14) {
            Fx::from_int(4)
        } else {
            com_x
        };

        u.order = Order::AttackMove {
            x: target_x,
            y: target_y,
        };

        // Trigger AI abilities once close to enemy force
        if u.ability_cooldown == 0
            && u.emp_silenced_ticks == 0
            && Fx::within_dist(com_x.sub(u.x), com_y.sub(u.y), Fx::from_int(9))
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
