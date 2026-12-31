use crate::economy::find_building_idx_by_id;
use crate::fixed::Fx;
use crate::spatial::SpatialGrid;
use crate::steering::MoveIntent;
use crate::terrain::{steer_waypoint_for_cliffs, terrain_height};
use crate::types::{
    AttackPhase, Building, Faction, GroundZone, MeshLink, Order, Projectile, SimEvent,
    SimEventKind, TeamEconomy, TuningParams, Unit, UnitKind, ZoneKind, DT, SUPPLY_MAX,
};

fn cliff_aware_intent(
    ux: Fx,
    uy: Fx,
    dest_x: Fx,
    dest_y: Fx,
    can_fly_cliffs: bool,
    attacking: bool,
) -> MoveIntent {
    let (wx, wy) = if can_fly_cliffs {
        (dest_x, dest_y)
    } else {
        steer_waypoint_for_cliffs(ux, uy, dest_x, dest_y)
    };
    let (nx, ny) = Fx::normalize(wx.sub(ux), wy.sub(uy));
    MoveIntent {
        active: true,
        dir_x: nx,
        dir_y: ny,
        // True destination: flow-field steering in the sim tick routes around cliffs.
        target_x: dest_x,
        target_y: dest_y,
        is_attacking_move: attacking,
    }
}

pub fn step_combat_and_orders(
    tick: u32,
    units: &mut Vec<Unit>,
    buildings: &mut [Building],
    projectiles: &mut Vec<Projectile>,
    zones: &mut Vec<GroundZone>,
    mesh_links: &mut Vec<MeshLink>,
    economies: &[TeamEconomy],
    next_unit_id: &mut u32,
    next_proj_id: &mut u32,
    grid: &SpatialGrid,
    tuning: &TuningParams,
    events: &mut Vec<SimEvent>,
    intents: &mut Vec<MoveIntent>,
    scratch_neighbors: &mut Vec<usize>,
    chosen_targets: &mut Vec<Option<usize>>,
    chosen_building_targets: &mut Vec<Option<usize>>,
    pending_hits: &mut Vec<(usize, Fx, u32)>,
    pending_building_hits: &mut Vec<(usize, Fx)>,
    mites_to_spawn: &mut Vec<(u8, Fx, Fx, i32)>,
    kill_counts: &mut [u32],
) {
    let n = units.len();

    // 0. Update GroundZones & per-unit aura flags (BioBloom, PhalanxAura, RelayAura, FaradayAura, SanctuaryAura)
    zones.retain_mut(|z| {
        if z.ticks_left <= 1 {
            false
        } else {
            z.ticks_left -= 1;
            true
        }
    });

    for u in units.iter_mut() {
        u.in_bloom = false;
        u.in_enemy_bloom = false;
        u.in_phalanx_aura = false;
        u.in_relay_aura = false;
        u.in_faraday_aura = false;
        u.in_sanctuary_aura = false;
    }

    for z in zones.iter() {
        grid.query_radius(z.x, z.y, z.radius.add(Fx::ONE), scratch_neighbors);
        for &ui in scratch_neighbors.iter() {
            let u = &mut units[ui];
            if !u.alive {
                continue;
            }
            let dx = u.x.sub(z.x);
            let dy = u.y.sub(z.y);
            if Fx::within_dist(dx, dy, z.radius) {
                match z.kind {
                    ZoneKind::BioBloom => {
                        if u.team == z.team && u.faction == Faction::Xenovir {
                            u.in_bloom = true;
                        } else if u.team != z.team {
                            u.in_enemy_bloom = true;
                        }
                    }
                    ZoneKind::PhalanxAura => {
                        if u.team == z.team {
                            u.in_phalanx_aura = true;
                        }
                    }
                    ZoneKind::RelayAura => {
                        if u.team == z.team && u.faction == Faction::Axiom {
                            u.in_relay_aura = true;
                        }
                    }
                    ZoneKind::FaradayAura => {
                        if u.team == z.team {
                            u.in_faraday_aura = true;
                        }
                    }
                    ZoneKind::SanctuaryAura => {
                        if u.team == z.team && u.faction == Faction::Axiom {
                            u.in_sanctuary_aura = true;
                        }
                    }
                }
            }
        }
    }

    // 0b. Refresh Axiom Mesh-Links every 6 ticks via SpatialGrid (O(N))
    if tick % 6 == 1 {
        mesh_links.clear();
        let link_range = Fx::from_ratio(58, 10);
        let has_faraday = zones.iter().any(|z| z.kind == ZoneKind::FaradayAura);
        for i in 0..n {
            if !units[i].alive {
                continue;
            }
            if units[i].faction != Faction::Axiom {
                units[i].mesh_links = 0;
                continue;
            }
            let ux = units[i].x;
            let uy = units[i].y;
            let uteam = units[i].team;
            if has_faraday
                && zones.iter().any(|z| {
                    z.kind == ZoneKind::FaradayAura
                        && z.team != uteam
                        && Fx::within_dist(ux.sub(z.x), uy.sub(z.y), z.radius)
                })
            {
                units[i].mesh_links = 0;
                continue;
            }
            grid.query_radius(ux, uy, link_range.add(Fx::ONE), scratch_neighbors);
            let mut count: u8 = 0;
            for &j in scratch_neighbors.iter() {
                if i == j
                    || !units[j].alive
                    || units[j].team != uteam
                    || units[j].faction != Faction::Axiom
                {
                    continue;
                }
                if has_faraday
                    && zones.iter().any(|z| {
                        z.kind == ZoneKind::FaradayAura
                            && z.team != uteam
                            && Fx::within_dist(units[j].x.sub(z.x), units[j].y.sub(z.y), z.radius)
                    })
                {
                    continue;
                }
                let dx = units[j].x.sub(ux);
                let dy = units[j].y.sub(uy);
                if Fx::within_dist(dx, dy, link_range) {
                    count = count.saturating_add(1);
                }
            }
            units[i].mesh_links = count.min(6);
        }
    }

    // 1. Tick unit timers, shield/bloom regen, orders, and target acquisition
    chosen_targets.resize(n, None);
    chosen_targets.fill(None);
    chosen_building_targets.resize(n, None);
    chosen_building_targets.fill(None);
    mites_to_spawn.clear();
    let has_buffed_cantor = units
        .iter()
        .any(|c| c.alive && c.kind == UnitKind::VeilCantor && c.buff_ticks > 0);

    for i in 0..n {
        if !units[i].alive {
            intents[i] = empty_intent();
            continue;
        }

        if units[i].weapon_cooldown > 0 {
            units[i].weapon_cooldown -= 1;
        }
        if units[i].buff_ticks > 0 {
            units[i].buff_ticks -= 1;
            if units[i].buff_ticks == 0 && units[i].kind == UnitKind::PrismObelisk {
                units[i].form_mode = 0;
            }
        }
        if units[i].emp_silenced_ticks > 0 {
            units[i].emp_silenced_ticks -= 1;
        }
        if units[i].ability_cooldown > 0 {
            units[i].ability_cooldown -= 1;
        }
        if units[i].pounce_ticks > 0 {
            units[i].pounce_ticks -= 1;
        }

        // Refresh passive/active aura zones periodically
        if tick % 12 == 0 {
            if units[i].kind == UnitKind::Aegis && units[i].buff_ticks > 0 {
                zones.push(GroundZone {
                    kind: ZoneKind::PhalanxAura,
                    team: units[i].team,
                    x: units[i].x,
                    y: units[i].y,
                    z: units[i].z,
                    radius: Fx::from_int(3),
                    ticks_left: 16,
                });
            }
            if units[i].kind == UnitKind::Argus && units[i].buff_ticks > 0 {
                zones.push(GroundZone {
                    kind: ZoneKind::FaradayAura,
                    team: units[i].team,
                    x: units[i].x,
                    y: units[i].y,
                    z: units[i].z,
                    radius: Fx::from_ratio(34, 10),
                    ticks_left: 16,
                });
            }
            if units[i].kind == UnitKind::Tessera && units[i].form_mode == 1 {
                zones.push(GroundZone {
                    kind: ZoneKind::RelayAura,
                    team: units[i].team,
                    x: units[i].x,
                    y: units[i].y,
                    z: units[i].z,
                    radius: Fx::from_ratio(42, 10),
                    ticks_left: 16,
                });
            }
            if units[i].kind == UnitKind::SanctumWarden && units[i].buff_ticks > 0 {
                zones.push(GroundZone {
                    kind: ZoneKind::SanctuaryAura,
                    team: units[i].team,
                    x: units[i].x,
                    y: units[i].y,
                    z: units[i].z,
                    radius: Fx::from_ratio(36, 10),
                    ticks_left: 16,
                });
            }
            if units[i].kind == UnitKind::VeilCantor && units[i].buff_ticks > 0 {
                zones.push(GroundZone {
                    kind: ZoneKind::BioBloom,
                    team: units[i].team,
                    x: units[i].x,
                    y: units[i].y,
                    z: units[i].z,
                    radius: Fx::from_ratio(36, 10),
                    ticks_left: 16,
                });
            }
        }

        // Shield regen (boosted by RelayAura, SanctuaryAura, and Axiom Mesh-Links!)
        let max_shield = units[i].kind.stats().max_shield;
        if max_shield.0 > 0 {
            if units[i].shield_regen_delay > 0 {
                units[i].shield_regen_delay -= 1;
            } else if units[i].shield < max_shield {
                let rate = if units[i].in_relay_aura || units[i].in_sanctuary_aura {
                    6
                } else {
                    2
                };
                units[i].shield = units[i]
                    .shield
                    .add(Fx::from_ratio(rate, 60))
                    .min(max_shield);
            }
        }

        // Xenovir BioBloom healing & Enemy Corrosive Bloom DoT
        if units[i].in_bloom {
            let max_hp = units[i].kind.stats().max_hp;
            units[i].hp = units[i].hp.add(Fx::from_ratio(3, 60)).min(max_hp);
        }
        if has_buffed_cantor && units[i].alive && units[i].faction == Faction::Xenovir {
            let ux = units[i].x;
            let uy = units[i].y;
            let team = units[i].team;
            let choir_r = Fx::from_ratio(36, 10);
            grid.query_radius(ux, uy, choir_r, scratch_neighbors);
            let in_choir = scratch_neighbors.iter().any(|&ci| {
                let c = &units[ci];
                c.alive
                    && c.team == team
                    && c.kind == UnitKind::VeilCantor
                    && c.buff_ticks > 0
                    && Fx::within_dist(c.x.sub(ux), c.y.sub(uy), choir_r)
            });
            if in_choir {
                let max_hp = units[i].kind.stats().max_hp;
                units[i].hp = units[i].hp.add(Fx::from_ratio(3, 60)).min(max_hp);
            }
        }
        if units[i].in_enemy_bloom && tick % 15 == 0 {
            // 4 DPS -> 1 damage every 15 ticks
            units[i].hp = units[i].hp.sub(Fx::ONE).max(Fx::ONE);
        }

        let ux = units[i].x;
        let uy = units[i].y;
        let uz = units[i].z;
        let uteam = units[i].team;
        let stats = units[i].kind.stats();
        let can_fly_cliffs = units[i].kind.hovers() || units[i].pounce_ticks > 0;

        // NaniteWeaver auto-fabrication of Razor-Mites when executing an attack/patrol order and enemies are nearby
        if units[i].kind == UnitKind::NaniteWeaver
            && units[i].emp_silenced_ticks == 0
            && matches!(
                units[i].order,
                Order::AttackMove { .. }
                    | Order::AttackTarget { .. }
                    | Order::AttackBuilding { .. }
                    | Order::Patrol { .. }
            )
        {
            if units[i].spawn_timer > 0 {
                units[i].spawn_timer -= 1;
            } else if team_has_supply_for(
                units,
                buildings,
                uteam,
                UnitKind::RazorMite.supply_cost(),
            ) {
                if find_best_enemy(
                    ux,
                    uy,
                    uteam,
                    Fx::from_int(15),
                    Fx::ZERO,
                    units,
                    grid,
                    scratch_neighbors,
                )
                .is_some()
                {
                    units[i].spawn_timer = 210; // 3.5s
                    mites_to_spawn.push((uteam, ux, uy, units[i].facing));
                }
            }
        }

        let base_range = if units[i].kind == UnitKind::Tessera && units[i].form_mode == 1 {
            Fx::from_ratio(85, 10)
        } else {
            stats.range
        };

        match units[i].order {
            Order::Move { x, y } => {
                let dx = x.sub(ux);
                let dy = y.sub(uy);
                if Fx::within_dist(dx, dy, Fx::from_ratio(40, 100)) {
                    units[i].order = Order::Idle;
                    units[i].leash_x = ux;
                    units[i].leash_y = uy;
                    intents[i].active = false;
                } else {
                    intents[i] = cliff_aware_intent(ux, uy, x, y, can_fly_cliffs, false);
                }
            }
            Order::Idle => {
                intents[i].active = false;
                // Combat units that are idle (not HoldPosition) auto-acquire enemies
                // in acquisition range and retaliate against whoever last hit them.
                if !units[i].kind.is_harvester() {
                    let target_idx = idle_combat_target(
                        i,
                        ux,
                        uy,
                        uteam,
                        stats.aggro_range,
                        stats.min_range,
                        units,
                        grid,
                        scratch_neighbors,
                    );
                    if let Some(ti) = target_idx {
                        chase_or_hold_vs_unit(
                            i,
                            ti,
                            units,
                            intents,
                            chosen_targets,
                            ux,
                            uy,
                            uz,
                            base_range,
                            stats.radius,
                            stats.min_range,
                            can_fly_cliffs,
                        );
                    }
                }
            }
            Order::HoldPosition => {
                intents[i].active = false;
            }
            Order::AttackMove { x, y } => {
                let target_idx = find_best_enemy(
                    ux,
                    uy,
                    uteam,
                    stats.aggro_range,
                    stats.min_range,
                    units,
                    grid,
                    scratch_neighbors,
                );
                chosen_targets[i] = target_idx;
                if let Some(ti) = target_idx {
                    let tx = units[ti].x;
                    let ty = units[ti].y;
                    let eff_range = compute_eff_range(
                        base_range,
                        stats.radius,
                        units[ti].kind.stats().radius,
                        uz,
                        units[ti].z,
                    );
                    let dx = tx.sub(ux);
                    let dy = ty.sub(uy);
                    if Fx::within_dist(dx, dy, eff_range)
                        && is_above_min_range(dx, dy, stats.min_range)
                    {
                        intents[i].active = false;
                    } else {
                        intents[i] = cliff_aware_intent(ux, uy, tx, ty, can_fly_cliffs, true);
                    }
                } else {
                    let enemy_b = if !units[i].kind.is_harvester() {
                        find_best_enemy_building(ux, uy, uteam, stats.aggro_range, buildings)
                    } else {
                        None
                    };
                    if let Some(bi) = enemy_b {
                        chosen_building_targets[i] = Some(bi);
                        let tx = buildings[bi].x;
                        let ty = buildings[bi].y;
                        let eff_range = compute_eff_range(
                            base_range,
                            stats.radius,
                            buildings[bi].radius,
                            uz,
                            buildings[bi].z,
                        );
                        let dx = tx.sub(ux);
                        let dy = ty.sub(uy);
                        if Fx::within_dist(dx, dy, eff_range) {
                            intents[i].active = false;
                        } else {
                            intents[i] = cliff_aware_intent(ux, uy, tx, ty, can_fly_cliffs, true);
                        }
                    } else {
                        let dx = x.sub(ux);
                        let dy = y.sub(uy);
                        if Fx::within_dist(dx, dy, Fx::from_ratio(50, 100)) {
                            units[i].order = Order::Idle;
                            intents[i].active = false;
                        } else {
                            intents[i] = cliff_aware_intent(ux, uy, x, y, can_fly_cliffs, true);
                        }
                    }
                }
            }
            Order::AttackTarget { target_id } => {
                if let Some(ti) = find_unit_idx_by_id(units, target_id) {
                    if units[ti].alive && units[ti].team != uteam {
                        chosen_targets[i] = Some(ti);
                        let tx = units[ti].x;
                        let ty = units[ti].y;
                        let eff_range = compute_eff_range(
                            base_range,
                            stats.radius,
                            units[ti].kind.stats().radius,
                            uz,
                            units[ti].z,
                        );
                        let dx = tx.sub(ux);
                        let dy = ty.sub(uy);
                        if Fx::within_dist(dx, dy, eff_range)
                            && is_above_min_range(dx, dy, stats.min_range)
                        {
                            intents[i].active = false;
                        } else {
                            intents[i] = cliff_aware_intent(ux, uy, tx, ty, can_fly_cliffs, true);
                        }
                    } else {
                        units[i].order = Order::Idle;
                        intents[i].active = false;
                    }
                } else {
                    units[i].order = Order::Idle;
                    intents[i].active = false;
                }
            }
            Order::Patrol {
                ax,
                ay,
                bx,
                by,
                to_b,
            } => {
                let target_idx = find_best_enemy(
                    ux,
                    uy,
                    uteam,
                    stats.aggro_range,
                    stats.min_range,
                    units,
                    grid,
                    scratch_neighbors,
                );
                chosen_targets[i] = target_idx;
                if let Some(ti) = target_idx {
                    let tx = units[ti].x;
                    let ty = units[ti].y;
                    let eff_range = compute_eff_range(
                        base_range,
                        stats.radius,
                        units[ti].kind.stats().radius,
                        uz,
                        units[ti].z,
                    );
                    let dx = tx.sub(ux);
                    let dy = ty.sub(uy);
                    if Fx::within_dist(dx, dy, eff_range)
                        && is_above_min_range(dx, dy, stats.min_range)
                    {
                        intents[i].active = false;
                    } else {
                        intents[i] = cliff_aware_intent(ux, uy, tx, ty, can_fly_cliffs, true);
                    }
                } else {
                    let (dest_x, dest_y) = if to_b { (bx, by) } else { (ax, ay) };
                    if Fx::within_dist(dest_x.sub(ux), dest_y.sub(uy), Fx::from_ratio(5, 10)) {
                        units[i].order = Order::Patrol {
                            ax,
                            ay,
                            bx,
                            by,
                            to_b: !to_b,
                        };
                    }
                    intents[i] = cliff_aware_intent(ux, uy, dest_x, dest_y, can_fly_cliffs, true);
                }
            }
            Order::Gather { .. } => {
                // Movement and harvesting loop handled by economy::step_economy
                intents[i].active = false;
            }
            Order::Build { building_id } => {
                if let Some(bi) = find_building_idx_by_id(buildings, building_id) {
                    if buildings[bi].alive
                        && buildings[bi].team == uteam
                        && !buildings[bi].is_complete()
                    {
                        let tx = buildings[bi].x;
                        let ty = buildings[bi].y;
                        let arrive = buildings[bi]
                            .radius
                            .add(stats.radius)
                            .add(Fx::from_ratio(55, 100));
                        let dx = tx.sub(ux);
                        let dy = ty.sub(uy);
                        if Fx::within_dist(dx, dy, arrive) {
                            intents[i].active = false;
                            if dx.0 != 0 || dy.0 != 0 {
                                units[i].facing = Fx::angle_from_vec(dx, dy);
                            }
                        } else {
                            intents[i] = cliff_aware_intent(ux, uy, tx, ty, can_fly_cliffs, false);
                        }
                    } else {
                        units[i].order = Order::Idle;
                        intents[i].active = false;
                    }
                } else {
                    units[i].order = Order::Idle;
                    intents[i].active = false;
                }
            }
            Order::AttackBuilding { building_id } => {
                if let Some(bi) = find_building_idx_by_id(buildings, building_id) {
                    if buildings[bi].alive && buildings[bi].team != uteam {
                        chosen_building_targets[i] = Some(bi);
                        let tx = buildings[bi].x;
                        let ty = buildings[bi].y;
                        let eff_range = compute_eff_range(
                            base_range,
                            stats.radius,
                            buildings[bi].radius,
                            uz,
                            buildings[bi].z,
                        );
                        let dx = tx.sub(ux);
                        let dy = ty.sub(uy);
                        if Fx::within_dist(dx, dy, eff_range) {
                            intents[i].active = false;
                        } else {
                            intents[i] = cliff_aware_intent(ux, uy, tx, ty, can_fly_cliffs, true);
                        }
                    } else {
                        units[i].order = Order::Idle;
                        intents[i].active = false;
                    }
                } else {
                    units[i].order = Order::Idle;
                    intents[i].active = false;
                }
            }
        }

        if matches!(units[i].order, Order::Idle) && !units[i].order_queue.is_empty() {
            units[i].order = units[i].order_queue.remove(0);
        }
    }

    // 2. Step Attack State Machine (Windup -> Damage Point -> Backswing)
    pending_hits.clear();
    pending_building_hits.clear();

    for i in 0..n {
        if !units[i].alive {
            continue;
        }
        let stats = units[i].kind.stats();
        let base_range = if units[i].kind == UnitKind::Tessera && units[i].form_mode == 1 {
            Fx::from_ratio(85, 10)
        } else {
            stats.range
        };

        match units[i].attack_phase {
            AttackPhase::Backswing { ticks_left } => {
                if ticks_left <= 1 {
                    units[i].attack_phase = AttackPhase::Ready;
                } else {
                    units[i].attack_phase = AttackPhase::Backswing {
                        ticks_left: ticks_left - 1,
                    };
                }
            }
            AttackPhase::Windup {
                ticks_left,
                target_id,
            } => {
                if matches!(units[i].order, Order::Move { .. }) {
                    units[i].attack_phase = AttackPhase::Ready;
                    continue;
                }
                let target_idx = find_unit_idx_by_id(units, target_id);
                let valid = if let Some(ti) = target_idx {
                    if units[ti].alive {
                        let dx = units[ti].x.sub(units[i].x);
                        let dy = units[ti].y.sub(units[i].y);
                        let eff_r = compute_eff_range(
                            base_range,
                            stats.radius,
                            units[ti].kind.stats().radius,
                            units[i].z,
                            units[ti].z,
                        )
                        .add(Fx::from_ratio(4, 10));
                        Fx::within_dist(dx, dy, eff_r)
                    } else {
                        false
                    }
                } else {
                    false
                };

                if !valid {
                    units[i].attack_phase = AttackPhase::Ready;
                    continue;
                }

                let ti = target_idx.unwrap();
                units[i].facing =
                    Fx::angle_from_vec(units[ti].x.sub(units[i].x), units[ti].y.sub(units[i].y));

                if ticks_left <= 1 {
                    fire_weapon(
                        i,
                        ti,
                        units,
                        economies,
                        projectiles,
                        next_proj_id,
                        events,
                        pending_hits,
                        grid,
                        scratch_neighbors,
                    );
                    if units[i].kind == UnitKind::PrismObelisk && units[i].buff_ticks > 0 {
                        units[i].form_mode = units[i].form_mode.saturating_add(1).min(4);
                    }
                    units[i].weapon_cooldown = units[i].effective_cooldown();
                    units[i].attack_phase = if stats.backswing > 0 {
                        AttackPhase::Backswing {
                            ticks_left: stats.backswing,
                        }
                    } else {
                        AttackPhase::Ready
                    };
                } else {
                    units[i].attack_phase = AttackPhase::Windup {
                        ticks_left: ticks_left - 1,
                        target_id,
                    };
                }
            }
            AttackPhase::Ready => {
                if units[i].weapon_cooldown == 0 {
                    if let Some(ti) = chosen_targets[i] {
                        if units[ti].alive {
                            let dx = units[ti].x.sub(units[i].x);
                            let dy = units[ti].y.sub(units[i].y);
                            let eff_r = compute_eff_range(
                                base_range,
                                stats.radius,
                                units[ti].kind.stats().radius,
                                units[i].z,
                                units[ti].z,
                            );
                            if Fx::within_dist(dx, dy, eff_r)
                                && is_above_min_range(dx, dy, stats.min_range)
                            {
                                units[i].facing = Fx::angle_from_vec(dx, dy);
                                let scaled_dp = Fx::from_int(stats.damage_point as i32)
                                    .mul(tuning.damage_point_scale)
                                    .to_int_trunc()
                                    .max(1) as u16;
                                units[i].attack_phase = AttackPhase::Windup {
                                    ticks_left: scaled_dp,
                                    target_id: units[ti].id,
                                };
                            }
                        }
                    } else if let Some(bi) = chosen_building_targets[i] {
                        if buildings[bi].alive {
                            let dx = buildings[bi].x.sub(units[i].x);
                            let dy = buildings[bi].y.sub(units[i].y);
                            let eff_r = compute_eff_range(
                                base_range,
                                stats.radius,
                                buildings[bi].radius,
                                units[i].z,
                                buildings[bi].z,
                            );
                            if Fx::within_dist(dx, dy, eff_r) {
                                units[i].facing = Fx::angle_from_vec(dx, dy);
                                let dmg = scaled_unit_damage(&units[i], economies);
                                if units[i].kind == UnitKind::Valkyrie {
                                    events.push(SimEvent {
                                        kind: SimEventKind::RailBeam,
                                        team: units[i].team,
                                        x: units[i].x,
                                        y: units[i].y,
                                        tx: buildings[bi].x,
                                        ty: buildings[bi].y,
                                        radius: units[i].z.add(Fx::from_ratio(6, 10)),
                                        value: dmg,
                                    });
                                } else {
                                    events.push(SimEvent {
                                        kind: SimEventKind::ShotFired,
                                        team: units[i].team,
                                        x: units[i].x,
                                        y: units[i].y,
                                        tx: buildings[bi].x,
                                        ty: buildings[bi].y,
                                        radius: Fx::from_int(units[i].kind as i32),
                                        value: dmg,
                                    });
                                }
                                events.push(SimEvent {
                                    kind: SimEventKind::HitImpact,
                                    team: units[i].team,
                                    x: buildings[bi].x,
                                    y: buildings[bi].y,
                                    tx: units[i].x,
                                    ty: units[i].y,
                                    radius: Fx::from_ratio(45, 100),
                                    value: dmg,
                                });
                                pending_building_hits.push((bi, dmg));
                                if units[i].kind == UnitKind::PrismObelisk && units[i].buff_ticks > 0 {
                                    units[i].form_mode = units[i].form_mode.saturating_add(1).min(4);
                                }
                                units[i].weapon_cooldown = units[i].effective_cooldown();
                                units[i].attack_phase = if stats.backswing > 0 {
                                    AttackPhase::Backswing {
                                        ticks_left: stats.backswing,
                                    }
                                } else {
                                    AttackPhase::Ready
                                };
                            }
                        }
                    }
                }
            }
        }
    }

    step_defense_turrets(
        units,
        buildings,
        projectiles,
        economies,
        next_proj_id,
        events,
        kill_counts,
        grid,
        scratch_neighbors,
    );
    tick_spine_status(units);

    // 3. Step Projectiles
    for p in projectiles.iter_mut() {
        if !p.alive {
            continue;
        }
        p.prev_x = p.x;
        p.prev_y = p.y;
        p.prev_z = p.z;

        if let Some(ti) = find_unit_idx_by_id(units, p.target_id) {
            if units[ti].alive {
                p.target_x = units[ti].x;
                p.target_y = units[ti].y;
            }
        }

        let dx = p.target_x.sub(p.x);
        let dy = p.target_y.sub(p.y);
        let dist = Fx::len(dx, dy);
        let step_dist = p.speed.mul(DT);

        if dist <= step_dist || dist.0 <= 64 {
            p.x = p.target_x;
            p.y = p.target_y;
            p.z = terrain_height(p.x, p.y).add(Fx::from_ratio(45, 100));
            p.alive = false;

            if p.splash_radius.0 > 0 {
                events.push(SimEvent {
                    kind: SimEventKind::SplashExplosion,
                    team: p.team,
                    x: p.x,
                    y: p.y,
                    tx: p.x,
                    ty: p.y,
                    radius: p.splash_radius,
                    // Encode shooter kind so the client can pick T3 splash VFX.
                    // Values >= 1000 mean `1000 + UnitKind`; damage stays on HitImpact.
                    value: Fx::from_int(
                        1000
                            + if p.spine_payload {
                                211
                            } else if p.kind == crate::types::UnitKind::Aegis {
                                210
                            } else {
                                p.kind as i32
                            },
                    ),
                });
                grid.query_radius(p.x, p.y, p.splash_radius.add(Fx::ONE), scratch_neighbors);
                for &ti in scratch_neighbors.iter() {
                    if !units[ti].alive || units[ti].team == p.team {
                        continue;
                    }
                    let udx = units[ti].x.sub(p.x);
                    let udy = units[ti].y.sub(p.y);
                    let eff_sr = p.splash_radius.add(units[ti].kind.stats().radius);
                    if Fx::within_dist(udx, udy, eff_sr) {
                        pending_hits.push((ti, p.damage, p.attacker_id));
                        if p.spine_payload {
                            apply_spine_payload(&mut units[ti]);
                        }
                    }
                }
                if p.spawn_bloom && zones.len() < 48 {
                    zones.push(GroundZone {
                        kind: ZoneKind::BioBloom,
                        team: p.team,
                        x: p.x,
                        y: p.y,
                        z: terrain_height(p.x, p.y),
                        radius: p.bloom_radius,
                        ticks_left: 270, // 4.5s Bio-Bloom pool
                    });
                }
            } else {
                if let Some(ti) = find_unit_idx_by_id(units, p.target_id) {
                    if units[ti].alive {
                        pending_hits.push((ti, p.damage, p.attacker_id));
                        if p.spine_payload {
                            apply_spine_payload(&mut units[ti]);
                        }
                    }
                }
                events.push(SimEvent {
                    kind: SimEventKind::HitImpact,
                    team: p.team,
                    x: p.x,
                    y: p.y,
                    tx: p.x,
                    ty: p.y,
                    radius: Fx::from_ratio(35, 100),
                    value: p.damage,
                });
            }
        } else {
            let (nx, ny) = Fx::normalize(dx, dy);
            p.x = p.x.add(nx.mul(step_dist));
            p.y = p.y.add(ny.mul(step_dist));
            p.z = terrain_height(p.x, p.y).add(Fx::from_ratio(55, 100));
        }
    }
    projectiles.retain(|p| p.alive);

    // 4. Apply Damage (including Armor upgrades & Building damage)
    for &(ti, dmg, attacker_id) in pending_hits.iter() {
        apply_damage(ti, dmg, units, economies, events, kill_counts, attacker_id);
    }
    for &(bi, dmg) in pending_building_hits.iter() {
        if !buildings[bi].alive {
            continue;
        }
        let armor = buildings[bi]
            .kind
            .stats(buildings[bi].faction)
            .armor;
        let mut rem = if armor.0 > 0 {
            dmg.sub(armor).max(Fx::HALF)
        } else {
            dmg
        };
        if buildings[bi].shield.0 > 0 {
            buildings[bi].shield_regen_delay = 240;
            if buildings[bi].shield >= rem {
                buildings[bi].shield = buildings[bi].shield.sub(rem);
                continue;
            } else {
                rem = rem.sub(buildings[bi].shield);
                buildings[bi].shield = Fx::ZERO;
            }
        }
        buildings[bi].hp = buildings[bi].hp.sub(rem);
        if buildings[bi].hp.0 <= 0 {
            buildings[bi].hp = Fx::ZERO;
            buildings[bi].alive = false;
            events.push(SimEvent {
                kind: SimEventKind::SplashExplosion,
                team: buildings[bi].team,
                x: buildings[bi].x,
                y: buildings[bi].y,
                tx: buildings[bi].x,
                ty: buildings[bi].y,
                radius: buildings[bi].radius.add(Fx::from_ratio(12, 10)),
                value: Fx::from_int(50),
            });
        }
    }

    // 5. Spawn fabricated Razor-Mites
    for &(team, wx, wy, facing) in mites_to_spawn.iter() {
        let off_x = wx.add(Fx::from_ratio(if team == 0 { 9 } else { -9 }, 10));
        let gz = terrain_height(off_x, wy);
        let id = *next_unit_id;
        *next_unit_id = next_unit_id.wrapping_add(1);
        units.push(Unit::new(
            id,
            team,
            UnitKind::RazorMite,
            off_x,
            wy,
            gz,
            facing,
        ));
        intents.push(empty_intent());
        events.push(SimEvent {
            kind: SimEventKind::PounceOrShift,
            team,
            x: off_x,
            y: wy,
            tx: off_x,
            ty: wy,
            radius: Fx::from_ratio(4, 10),
            value: Fx::from_int(UnitKind::RazorMite as i32),
        });
    }
}

fn scaled_unit_damage(att: &Unit, economies: &[TeamEconomy]) -> Fx {
    let stats = att.kind.stats();
    let mut dmg = stats.damage;
    if att.kind == UnitKind::VectorDrone && att.mesh_links >= 3 {
        dmg = dmg.add(Fx::from_int(3)); // Axiom Harmonic Link bonus
    }
    if att.kind == UnitKind::Tessera && att.form_mode == 1 {
        dmg = dmg.add(Fx::from_int(4)); // Relay Disruptor Lance bonus
    }
    if att.kind == UnitKind::PrismObelisk && att.buff_ticks > 0 {
        let stacks = att.form_mode.max(1) as i32;
        dmg = dmg.add(Fx::from_int(3 * stacks)); // escalating Refraction Beam
    }
    let w_lvl = economies[att.team as usize].weapon_level as i32;
    if w_lvl > 0 {
        dmg = dmg.mul(Fx::from_ratio(100 + w_lvl * 15, 100));
    }
    dmg
}

fn fire_weapon(
    attacker_idx: usize,
    target_idx: usize,
    units: &[Unit],
    economies: &[TeamEconomy],
    projectiles: &mut Vec<Projectile>,
    next_proj_id: &mut u32,
    events: &mut Vec<SimEvent>,
    pending_hits: &mut Vec<(usize, Fx, u32)>,
    grid: &SpatialGrid,
    scratch_neighbors: &mut Vec<usize>,
) {
    let att = &units[attacker_idx];
    let tgt = &units[target_idx];
    let stats = att.kind.stats();
    let dmg = scaled_unit_damage(att, economies);

    // Special Weapon: Vanguard Valkyrie piercing hyper-velocity rail slug!
    if att.kind == UnitKind::Valkyrie {
        let beam_len = Fx::from_ratio(115, 10);
        let (dx, dy) = Fx::normalize(tgt.x.sub(att.x), tgt.y.sub(att.y));
        let end_x = att.x.add(dx.mul(beam_len));
        let end_y = att.y.add(dy.mul(beam_len));
        let half_width = Fx::from_ratio(88, 100);

        events.push(SimEvent {
            kind: SimEventKind::RailBeam,
            team: att.team,
            x: att.x,
            y: att.y,
            tx: end_x,
            ty: end_y,
            radius: att.z.add(Fx::from_ratio(6, 10)),
            value: dmg,
        });

        let mid_x = att.x.add(end_x).mul(Fx::HALF);
        let mid_y = att.y.add(end_y).mul(Fx::HALF);
        let query_r = beam_len.mul(Fx::HALF).add(half_width).add(Fx::from_int(2));
        grid.query_radius(mid_x, mid_y, query_r, scratch_neighbors);
        scratch_neighbors.sort_unstable();
        for &ei in scratch_neighbors.iter() {
            let e = &units[ei];
            if !e.alive || e.team == att.team {
                continue;
            }
            if point_within_segment(
                e.x,
                e.y,
                att.x,
                att.y,
                end_x,
                end_y,
                half_width.add(e.kind.stats().radius),
            ) {
                pending_hits.push((ei, dmg, att.id));
                events.push(SimEvent {
                    kind: SimEventKind::HitImpact,
                    team: att.team,
                    x: e.x,
                    y: e.y,
                    tx: att.x,
                    ty: att.y,
                    radius: Fx::from_ratio(35, 100),
                    value: dmg,
                });
            }
        }
        return;
    }

    events.push(SimEvent {
        kind: SimEventKind::ShotFired,
        team: att.team,
        x: att.x,
        y: att.y,
        tx: tgt.x,
        ty: tgt.y,
        radius: Fx::from_int(att.kind as i32),
        value: dmg,
    });

    if stats.projectile_speed.0 == 0 {
        pending_hits.push((target_idx, dmg, att.id));
        events.push(SimEvent {
            kind: SimEventKind::HitImpact,
            team: att.team,
            x: tgt.x,
            y: tgt.y,
            tx: att.x,
            ty: att.y,
            radius: Fx::from_ratio(25, 100),
            value: dmg,
        });
    } else {
        let pid = *next_proj_id;
        *next_proj_id = next_proj_id.wrapping_add(1);
        let is_vesper = att.kind == UnitKind::VesperSlinger;
        projectiles.push(Projectile {
            id: pid,
            team: att.team,
            kind: att.kind,
            target_id: tgt.id,
            x: att.x,
            y: att.y,
            z: att.z.add(Fx::from_ratio(4, 10)),
            prev_x: att.x,
            prev_y: att.y,
            prev_z: att.z.add(Fx::from_ratio(4, 10)),
            target_x: tgt.x,
            target_y: tgt.y,
            speed: stats.projectile_speed,
            damage: dmg,
            splash_radius: if att.kind == UnitKind::Vulcan && att.buff_ticks > 0 {
                stats.splash_radius.add(Fx::from_ratio(6, 10))
            } else if att.kind == UnitKind::UmbraBombard && att.buff_ticks > 0 {
                stats.splash_radius.add(Fx::from_ratio(55, 100))
            } else if att.kind == UnitKind::PrismObelisk && att.buff_ticks > 0 {
                stats.splash_radius.add(Fx::from_ratio(55, 100))
            } else {
                stats.splash_radius
            },
            radius: if is_vesper {
                Fx::from_ratio(22, 100)
            } else if att.kind == UnitKind::UmbraBombard {
                Fx::from_ratio(24, 100)
            } else {
                Fx::from_ratio(16, 100)
            },
            spawn_bloom: is_vesper || att.kind == UnitKind::UmbraBombard,
            bloom_radius: if att.kind == UnitKind::UmbraBombard && att.buff_ticks > 0 {
                Fx::from_ratio(28, 10)
            } else if att.kind == UnitKind::UmbraBombard {
                Fx::from_ratio(22, 10)
            } else {
                Fx::from_ratio(24, 10)
            },
            alive: true,
            attacker_id: att.id,
            spine_payload: false,
        });
    }
}

pub fn apply_damage(
    unit_idx: usize,
    raw_damage: Fx,
    units: &mut [Unit],
    economies: &[TeamEconomy],
    events: &mut Vec<SimEvent>,
    kill_counts: &mut [u32],
    attacker_id: u32,
) {
    let (refraction_melt, cauterize_melt) = if attacker_id != 0 {
        units
            .binary_search_by_key(&attacker_id, |a| a.id)
            .ok()
            .map(|ai| {
                let att = &units[ai];
                (
                    att.kind == UnitKind::PrismObelisk && att.buff_ticks > 0,
                    att.kind == UnitKind::UmbraBombard && att.buff_ticks > 0,
                )
            })
            .unwrap_or((false, false))
    } else {
        (false, false)
    };

    let u = &mut units[unit_idx];
    if !u.alive {
        return;
    }
    if attacker_id != 0 && attacker_id != u.id {
        u.last_attacker_id = attacker_id;
    }

    // Phalanx damage reduction (Aegis active or nearby Aegis Phalanx aura)
    let mut mod_dmg = raw_damage;
    if refraction_melt {
        let armored = u.kind.stats().armor.0 > 0 || u.faction == Faction::Xenovir;
        if armored {
            mod_dmg = mod_dmg.add(Fx::from_int(8)); // melt strider armor / Xenovir carapace
        }
    }
    if cauterize_melt {
        let armored = u.kind.stats().armor.0 > 0 || u.faction == Faction::Xenovir;
        if armored {
            mod_dmg = mod_dmg.add(Fx::from_int(6)); // cauterize fortified armor / carapace
        }
        if u.shield.0 > 0 {
            mod_dmg = mod_dmg.add(Fx::from_int(8)); // scour Axiom shield lattice
        }
    }
    if u.kind == UnitKind::Aegis && u.buff_ticks > 0 {
        mod_dmg = mod_dmg.mul(Fx::from_ratio(55, 100));
    } else if u.in_phalanx_aura {
        mod_dmg = mod_dmg.mul(Fx::from_ratio(72, 100));
    }
    if u.in_sanctuary_aura {
        mod_dmg = mod_dmg.mul(Fx::from_ratio(70, 100)); // Harmonic Sanctuary absorbs incoming fire
    }

    let mut rem = mod_dmg;
    if u.shield.0 > 0 {
        u.shield_regen_delay = 240; // 4s regen delay
        if u.shield >= rem {
            u.shield = u.shield.sub(rem);
            return;
        } else {
            rem = rem.sub(u.shield);
            u.shield = Fx::ZERO;
        }
    }

    let armor_bonus = Fx::from_int(economies[u.team as usize].armor_level as i32);
    let armor = u.kind.stats().armor.add(armor_bonus);
    let dmg = rem.sub(armor).max(Fx::HALF);
    u.hp = u.hp.sub(dmg);

    if u.hp.0 <= 0 {
        u.hp = Fx::ZERO;
        u.alive = false;
        let killer_team = if u.team == 0 { 1 } else { 0 };
        kill_counts[killer_team] += 1;
        events.push(SimEvent {
            kind: SimEventKind::UnitDied,
            team: u.team,
            x: u.x,
            y: u.y,
            tx: u.z,
            ty: Fx::ZERO,
            radius: u.kind.stats().radius,
            value: Fx::from_int(u.kind as i32),
        });
    }
}

#[inline]
fn compute_eff_range(base: Fx, r_self: Fx, r_target: Fx, z_self: Fx, z_target: Fx) -> Fx {
    let mut r = base.add(r_self).add(r_target);
    // High ground range edge (+1.25 when shooting downhill from plateau into basin)
    if z_self > z_target.add(Fx::ONE) {
        r = r.add(Fx::from_ratio(125, 100));
    }
    r
}

#[inline]
fn is_above_min_range(dx: Fx, dy: Fx, min_range: Fx) -> bool {
    if min_range.0 <= 0 {
        return true;
    }
    !Fx::within_dist(dx, dy, min_range)
}

/// Deterministic point-to-segment distance check without floats.
fn point_within_segment(px: Fx, py: Fx, ax: Fx, ay: Fx, bx: Fx, by: Fx, max_dist: Fx) -> bool {
    let abx = bx.sub(ax);
    let aby = by.sub(ay);
    let len_sq = Fx::dist_sq_i64(abx, aby);
    if len_sq == 0 {
        return Fx::within_dist(px.sub(ax), py.sub(ay), max_dist);
    }
    let apx = px.sub(ax);
    let apy = py.sub(ay);
    let dot = (apx.0 as i64) * (abx.0 as i64) + (apy.0 as i64) * (aby.0 as i64);
    // Clamp t in [0, 1024]
    let t_q10 = ((dot << 10) / len_sq).clamp(0, 1024);
    let proj_x = ax.add(Fx(((abx.0 as i64 * t_q10) >> 10) as i32));
    let proj_y = ay.add(Fx(((aby.0 as i64 * t_q10) >> 10) as i32));
    Fx::within_dist(px.sub(proj_x), py.sub(proj_y), max_dist)
}

fn find_best_enemy_building(
    ux: Fx,
    uy: Fx,
    uteam: u8,
    scan_radius: Fx,
    buildings: &[Building],
) -> Option<usize> {
    let mut best_idx: Option<usize> = None;
    let mut best_score = i64::MAX;
    for (bi, b) in buildings.iter().enumerate() {
        if !b.alive || b.team == uteam {
            continue;
        }
        let dx = b.x.sub(ux);
        let dy = b.y.sub(uy);
        let eff_scan = scan_radius.add(b.radius);
        if !Fx::within_dist(dx, dy, eff_scan) {
            continue;
        }
        let d2 = Fx::dist_sq_i64(dx, dy);
        if d2 < best_score {
            best_score = d2;
            best_idx = Some(bi);
        }
    }
    best_idx
}

fn idle_combat_target(
    unit_idx: usize,
    ux: Fx,
    uy: Fx,
    uteam: u8,
    aggro_range: Fx,
    min_range: Fx,
    units: &mut [Unit],
    grid: &SpatialGrid,
    scratch: &mut Vec<usize>,
) -> Option<usize> {
    let attacker_id = units[unit_idx].last_attacker_id;
    if attacker_id != 0 {
        if let Some(ti) = find_unit_idx_by_id(units, attacker_id) {
            if units[ti].alive && units[ti].team != uteam {
                return Some(ti);
            }
        }
        units[unit_idx].last_attacker_id = 0;
    }
    find_best_enemy(ux, uy, uteam, aggro_range, min_range, units, grid, scratch)
}

fn chase_or_hold_vs_unit(
    i: usize,
    ti: usize,
    units: &[Unit],
    intents: &mut [MoveIntent],
    chosen_targets: &mut [Option<usize>],
    ux: Fx,
    uy: Fx,
    uz: Fx,
    base_range: Fx,
    self_radius: Fx,
    min_range: Fx,
    can_fly_cliffs: bool,
) {
    chosen_targets[i] = Some(ti);
    let tx = units[ti].x;
    let ty = units[ti].y;
    let eff_range = compute_eff_range(
        base_range,
        self_radius,
        units[ti].kind.stats().radius,
        uz,
        units[ti].z,
    );
    let dx = tx.sub(ux);
    let dy = ty.sub(uy);
    if Fx::within_dist(dx, dy, eff_range) && is_above_min_range(dx, dy, min_range) {
        intents[i].active = false;
    } else {
        intents[i] = cliff_aware_intent(ux, uy, tx, ty, can_fly_cliffs, true);
    }
}

fn find_best_enemy(
    ux: Fx,
    uy: Fx,
    uteam: u8,
    scan_radius: Fx,
    min_range: Fx,
    units: &[Unit],
    grid: &SpatialGrid,
    scratch: &mut Vec<usize>,
) -> Option<usize> {
    grid.query_radius(ux, uy, scan_radius.add(Fx::ONE), scratch);
    let mut best_idx: Option<usize> = None;
    let mut best_score = i64::MAX;

    for &j in scratch.iter() {
        let e = &units[j];
        if !e.alive || e.team == uteam {
            continue;
        }
        let dx = e.x.sub(ux);
        let dy = e.y.sub(uy);
        let eff_scan = scan_radius.add(e.kind.stats().radius);
        if !Fx::within_dist(dx, dy, eff_scan) {
            continue;
        }
        if !is_above_min_range(dx, dy, min_range) {
            continue;
        }
        let d2 = Fx::dist_sq_i64(dx, dy);
        if d2 < best_score {
            best_score = d2;
            best_idx = Some(j);
        }
    }
    best_idx
}

fn team_has_supply_for(units: &[Unit], buildings: &[Building], team: u8, cost: i32) -> bool {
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
    let mut cap = 0i32;
    for b in buildings {
        if b.is_operational() && b.team == team {
            cap += b.kind.supply_provided();
        }
    }
    used + cost <= cap.min(SUPPLY_MAX)
}

#[inline]
pub fn find_unit_idx_by_id(units: &[Unit], id: u32) -> Option<usize> {
    if let Ok(idx) = units.binary_search_by_key(&id, |u| u.id) {
        return Some(idx);
    }
    units.iter().position(|u| u.id == id)
}

#[inline]
fn apply_spine_payload(unit: &mut Unit) {
    if !unit.alive {
        return;
    }
    unit.spine_slow_ticks = unit.spine_slow_ticks.max(120);
    unit.spine_dot_ticks = unit.spine_dot_ticks.max(180);
}

fn tick_spine_status(units: &mut [Unit]) {
    for u in units.iter_mut() {
        if !u.alive {
            u.spine_slow_ticks = 0;
            u.spine_dot_ticks = 0;
            continue;
        }
        if u.spine_slow_ticks > 0 {
            u.spine_slow_ticks -= 1;
        }
        if u.spine_dot_ticks > 0 {
            u.spine_dot_ticks -= 1;
            if u.spine_dot_ticks % 15 == 0 {
                u.hp = u.hp.sub(Fx::ONE);
                if u.hp.0 <= 0 {
                    u.hp = Fx::ZERO;
                    u.alive = false;
                }
            }
        }
    }
}

fn step_defense_turrets(
    units: &mut [Unit],
    buildings: &mut [Building],
    projectiles: &mut Vec<Projectile>,
    economies: &[TeamEconomy],
    next_proj_id: &mut u32,
    events: &mut Vec<SimEvent>,
    kill_counts: &mut [u32],
    grid: &SpatialGrid,
    scratch_neighbors: &mut Vec<usize>,
) {
    let b_len = buildings.len();
    for bi in 0..b_len {
        if buildings[bi].weapon_cooldown > 0 {
            buildings[bi].weapon_cooldown -= 1;
        }
        if buildings[bi].attack_flash_ticks > 0 {
            buildings[bi].attack_flash_ticks -= 1;
        }
        if !buildings[bi].is_operational() {
            buildings[bi].turret_target_id = 0;
            continue;
        }
        let Some(stats) = buildings[bi].kind.turret_stats() else {
            continue;
        };
        let team = buildings[bi].team;
        let bx = buildings[bi].x;
        let by = buildings[bi].y;
        let bz = buildings[bi].z;
        let br = buildings[bi].radius;
        let current = buildings[bi].turret_target_id;

        let mut best_idx: Option<usize> = None;
        let mut best_score = i64::MAX;
        if current != 0 {
            if let Some(ti) = find_unit_idx_by_id(units, current) {
                if turret_can_engage(units, ti, team, bx, by, bz, br, &stats) {
                    best_idx = Some(ti);
                }
            }
        }
        if best_idx.is_none() {
            let query_r = stats.range.add(br).add(Fx::from_int(2));
            grid.query_radius(bx, by, query_r, scratch_neighbors);
            for &ti in scratch_neighbors.iter() {
                if !turret_can_engage(units, ti, team, bx, by, bz, br, &stats) {
                    continue;
                }
                let dx = units[ti].x.sub(bx);
                let dy = units[ti].y.sub(by);
                let dist_sq = Fx::dist_sq_i64(dx, dy);
                if dist_sq < best_score {
                    best_score = dist_sq;
                    best_idx = Some(ti);
                }
            }
        }
        let Some(ti) = best_idx else {
            buildings[bi].turret_target_id = 0;
            continue;
        };
        buildings[bi].turret_target_id = units[ti].id;
        if buildings[bi].weapon_cooldown > 0 {
            continue;
        }

        let mut dmg = stats.damage;
        let w_lvl = economies[(team as usize).min(economies.len() - 1)].weapon_level as i32;
        if w_lvl > 0 {
            dmg = dmg.mul(Fx::from_ratio(100 + w_lvl * 15, 100));
        }
        let tgt_x = units[ti].x;
        let tgt_y = units[ti].y;
        events.push(SimEvent {
            kind: SimEventKind::ShotFired,
            team,
            x: bx,
            y: by,
            tx: tgt_x,
            ty: tgt_y,
            radius: Fx::from_int(stats.shot_code),
            value: dmg,
        });
        buildings[bi].weapon_cooldown = stats.cooldown;
        buildings[bi].attack_flash_ticks = 18;

        if stats.projectile_speed.0 == 0 {
            apply_damage(ti, dmg, units, economies, events, kill_counts, 0);
            events.push(SimEvent {
                kind: SimEventKind::HitImpact,
                team,
                x: tgt_x,
                y: tgt_y,
                tx: bx,
                ty: by,
                radius: Fx::from_ratio(25, 100),
                value: dmg,
            });
        } else {
            let pid = *next_proj_id;
            *next_proj_id = next_proj_id.wrapping_add(1);
            projectiles.push(Projectile {
                id: pid,
                team,
                kind: stats.projectile_kind,
                target_id: units[ti].id,
                x: bx,
                y: by,
                z: bz.add(Fx::from_ratio(8, 10)),
                prev_x: bx,
                prev_y: by,
                prev_z: bz.add(Fx::from_ratio(8, 10)),
                target_x: tgt_x,
                target_y: tgt_y,
                speed: stats.projectile_speed,
                damage: dmg,
                splash_radius: stats.splash_radius,
                radius: if stats.slow_ticks > 0 || stats.dot_ticks > 0 {
                    Fx::from_ratio(22, 100)
                } else {
                    Fx::from_ratio(18, 100)
                },
                spawn_bloom: false,
                bloom_radius: Fx::ZERO,
                alive: true,
                attacker_id: 0,
                spine_payload: stats.slow_ticks > 0 || stats.dot_ticks > 0,
            });
        }
    }
}

fn turret_can_engage(
    units: &[Unit],
    ti: usize,
    team: u8,
    bx: Fx,
    by: Fx,
    bz: Fx,
    br: Fx,
    stats: &crate::types::TurretStats,
) -> bool {
    let u = &units[ti];
    if !u.alive || u.team == team {
        return false;
    }
    if u.kind.hovers() {
        if !stats.hits_air {
            return false;
        }
    } else if !stats.hits_ground {
        return false;
    }
    let dx = u.x.sub(bx);
    let dy = u.y.sub(by);
    if !is_above_min_range(dx, dy, stats.min_range) {
        return false;
    }
    let range = compute_eff_range(stats.range, br, u.kind.stats().radius, bz, u.z);
    Fx::within_dist(dx, dy, range)
}

pub fn empty_intent() -> MoveIntent {
    MoveIntent {
        active: false,
        dir_x: Fx::ZERO,
        dir_y: Fx::ZERO,
        target_x: Fx::ZERO,
        target_y: Fx::ZERO,
        is_attacking_move: false,
    }
}
