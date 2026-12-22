use crate::fixed::Fx;
use crate::steering::MoveIntent;
use crate::terrain::{steer_waypoint_for_cliffs, terrain_height};
use crate::types::{
    Building, BuildingKind, Faction, GroundZone, MeshLink, Order, ResourceKind, ResourceNode,
    SimEvent, SimEventKind, TeamEconomy, Unit, UnitKind, ZoneKind,
};

#[inline]
pub fn find_node_idx_by_id(nodes: &[ResourceNode], id: u32) -> Option<usize> {
    nodes.iter().position(|n| n.id == id)
}

#[inline]
pub fn find_building_idx_by_id(buildings: &[Building], id: u32) -> Option<usize> {
    buildings.iter().position(|b| b.id == id)
}

pub fn find_nearest_hq(buildings: &[Building], team: u8, ux: Fx, uy: Fx) -> Option<usize> {
    let mut best: Option<usize> = None;
    let mut best_d2 = i64::MAX;
    for (bi, b) in buildings.iter().enumerate() {
        if b.alive && b.team == team && b.kind == BuildingKind::CommandHQ {
            let d2 = Fx::dist_sq_i64(b.x.sub(ux), b.y.sub(uy));
            if d2 < best_d2 {
                best_d2 = d2;
                best = Some(bi);
            }
        }
    }
    best
}

pub fn find_nearest_non_depleted_node(
    nodes: &[ResourceNode],
    ux: Fx,
    uy: Fx,
    prefer_kind: Option<ResourceKind>,
    max_dist: Fx,
    exclude_claimed: bool,
) -> Option<usize> {
    let mut best: Option<usize> = None;
    let mut best_d2 = i64::MAX;
    for (ni, n) in nodes.iter().enumerate() {
        if n.amount <= 0 {
            continue;
        }
        if exclude_claimed && n.claimed_by_building.is_some() {
            continue;
        }
        if let Some(pk) = prefer_kind {
            if n.kind != pk {
                continue;
            }
        }
        let dx = n.x.sub(ux);
        let dy = n.y.sub(uy);
        if max_dist.0 > 0 && !Fx::within_dist(dx, dy, max_dist) {
            continue;
        }
        let d2 = Fx::dist_sq_i64(dx, dy);
        if d2 < best_d2 {
            best_d2 = d2;
            best = Some(ni);
        }
    }
    best
}

fn steer_to(ux: Fx, uy: Fx, tx: Fx, ty: Fx, hovers: bool) -> MoveIntent {
    let (wx, wy) = if hovers {
        (tx, ty)
    } else {
        steer_waypoint_for_cliffs(ux, uy, tx, ty)
    };
    let (nx, ny) = Fx::normalize(wx.sub(ux), wy.sub(uy));
    MoveIntent {
        active: true,
        dir_x: nx,
        dir_y: ny,
        target_x: wx,
        target_y: wy,
        is_attacking_move: false,
    }
}

/// Sit an extractor on the node's outer rim, away from the HQ, so the HQ-facing
/// lane stays open for harvesters and neighboring patches are not blocked.
fn pick_build_pos_near_node(node: &ResourceNode, hq_opt: Option<(Fx, Fx)>, offset: Fx) -> (Fx, Fx) {
    if let Some((hx, hy)) = hq_opt {
        let (dx, dy) = Fx::normalize(node.x.sub(hx), node.y.sub(hy));
        if dx.0 != 0 || dy.0 != 0 {
            return (node.x.add(dx.mul(offset)), node.y.add(dy.mul(offset)));
        }
    }
    (node.x.add(offset), node.y)
}

pub fn step_economy(
    tick: u32,
    units: &mut Vec<Unit>,
    resources: &mut [ResourceNode],
    buildings: &mut Vec<Building>,
    zones: &mut Vec<GroundZone>,
    mesh_links: &mut Vec<MeshLink>,
    economies: &mut [TeamEconomy; 2],
    next_unit_id: &mut u32,
    next_building_id: &mut u32,
    intents: &mut Vec<MoveIntent>,
    events: &mut Vec<SimEvent>,
) {
    // 1. Clean up stale resource claims if owning SiphonPylon / BloomTendril was destroyed
    for node in resources.iter_mut() {
        if let Some(bid) = node.claimed_by_building {
            let alive = find_building_idx_by_id(buildings, bid)
                .map(|bi| buildings[bi].alive)
                .unwrap_or(false);
            if !alive {
                node.claimed_by_building = None;
            }
        }
    }

    // 2. Step harvester unit gather orders
    let u_len = units.len();
    for i in 0..u_len {
        if !units[i].alive || !units[i].kind.is_harvester() {
            continue;
        }
        let Order::Gather { node_id } = units[i].order else {
            continue;
        };

        let ux = units[i].x;
        let uy = units[i].y;
        let ur = units[i].kind.stats().radius;
        let uteam = units[i].team;
        let uk = units[i].kind;
        let hovers = uk.hovers();

        let hq_idx = find_nearest_hq(buildings, uteam, ux, uy);
        let hq_pos = hq_idx.map(|bi| (buildings[bi].x, buildings[bi].y, buildings[bi].radius));

        // Ensure target node exists and is not depleted (unless carrying cargo back to HQ)
        let mut cur_node_idx = find_node_idx_by_id(resources, node_id);
        let node_depleted = cur_node_idx
            .map(|ni| resources[ni].amount <= 0)
            .unwrap_or(true);
        if node_depleted && units[i].carry_amount == 0 {
            let old_kind = cur_node_idx.map(|ni| resources[ni].kind);
            let next_ni = old_kind
                .and_then(|pk| {
                    find_nearest_non_depleted_node(
                        resources,
                        ux,
                        uy,
                        Some(pk),
                        Fx::from_int(45),
                        false,
                    )
                })
                .or_else(|| {
                    find_nearest_non_depleted_node(resources, ux, uy, None, Fx::from_int(45), false)
                });
            if let Some(ni) = next_ni {
                units[i].order = Order::Gather {
                    node_id: resources[ni].id,
                };
                units[i].harvest_node_id = Some(resources[ni].id);
                units[i].harvest_ticks = 0;
                cur_node_idx = Some(ni);
            } else {
                units[i].order = Order::Idle;
                units[i].harvest_ticks = 0;
                intents[i].active = false;
                continue;
            }
        }

        // Handle returning manual cargo (Vanguard shuttle or Axiom/Xenovir low-Alloy fallback)
        if units[i].carry_amount > 0 {
            if let Some((hx, hy, hr)) = hq_pos {
                let dx = hx.sub(ux);
                let dy = hy.sub(uy);
                let drop_dist = hr.add(ur).add(Fx::from_ratio(50, 100));
                if Fx::within_dist(dx, dy, drop_dist) {
                    let kind = units[i].carry_kind.unwrap_or(ResourceKind::Alloy);
                    let amt = units[i].carry_amount;
                    economies[uteam as usize].add_resource(kind, amt);
                    units[i].carry_amount = 0;
                    units[i].carry_kind = None;
                    units[i].harvest_ticks = 0;
                    intents[i].active = false;
                    events.push(SimEvent {
                        kind: SimEventKind::HarvestPulse,
                        team: uteam,
                        x: ux,
                        y: uy,
                        tx: hx,
                        ty: hy,
                        radius: Fx::from_int(kind as i32),
                        value: Fx::from_int(amt),
                    });
                } else {
                    intents[i] = steer_to(ux, uy, hx, hy, hovers);
                }
            } else {
                intents[i].active = false;
            }
            continue;
        }

        let Some(ni) = cur_node_idx else {
            units[i].order = Order::Idle;
            intents[i].active = false;
            continue;
        };

        let nx = resources[ni].x;
        let ny = resources[ni].y;
        let nr = resources[ni].radius;
        let nkind = resources[ni].kind;
        let claim_bid = resources[ni].claimed_by_building;

        match uk {
            // VANGUARD: Shuttle Mining Rig
            UnitKind::ScavengerRig => {
                let gather_dist = nr.add(ur).add(Fx::from_ratio(42, 100));
                let dx = nx.sub(ux);
                let dy = ny.sub(uy);
                if Fx::within_dist(dx, dy, gather_dist) {
                    intents[i].active = false;
                    units[i].facing = Fx::angle_from_vec(dx, dy);
                    units[i].harvest_ticks = units[i].harvest_ticks.saturating_add(1);
                    if units[i].harvest_ticks % 28 == 12 {
                        events.push(SimEvent {
                            kind: SimEventKind::HarvestPulse,
                            team: uteam,
                            x: ux,
                            y: uy,
                            tx: nx,
                            ty: ny,
                            radius: Fx::from_int(nkind as i32),
                            value: Fx::ONE,
                        });
                    }
                    if units[i].harvest_ticks >= 90 {
                        let want = nkind.shuttle_payload();
                        let taken = resources[ni].amount.min(want);
                        if taken > 0 {
                            resources[ni].amount -= taken;
                            units[i].carry_kind = Some(nkind);
                            units[i].carry_amount = taken;
                        }
                        units[i].harvest_ticks = 0;
                    }
                } else {
                    units[i].harvest_ticks = 0;
                    intents[i] = steer_to(ux, uy, nx, ny, false);
                }
            }

            // AXIOM: Hovering FabricatorDrone deploys wireless SiphonPylon beside node
            UnitKind::FabricatorDrone => {
                let allied_pylon_idx = claim_bid.and_then(|bid| {
                    find_building_idx_by_id(buildings, bid).filter(|&bi| {
                        buildings[bi].alive
                            && buildings[bi].team == uteam
                            && buildings[bi].kind == BuildingKind::SiphonPylon
                    })
                });

                if allied_pylon_idx.is_some() {
                    // Node already has our wireless SiphonPylon; move on to next unclaimed node if nearby
                    if let Some(next_ni) = find_nearest_non_depleted_node(
                        resources,
                        ux,
                        uy,
                        None,
                        Fx::from_int(26),
                        true,
                    ) {
                        units[i].order = Order::Gather {
                            node_id: resources[next_ni].id,
                        };
                        units[i].harvest_node_id = Some(resources[next_ni].id);
                        units[i].harvest_ticks = 0;
                    } else {
                        // Orbit near current node until another node needs a pylon
                        let wait_dist = nr.add(ur).add(Fx::from_ratio(11, 10));
                        if !Fx::within_dist(nx.sub(ux), ny.sub(uy), wait_dist) {
                            intents[i] = steer_to(ux, uy, nx, ny, true);
                        } else {
                            intents[i].active = false;
                        }
                    }
                    continue;
                }

                // If claimed by enemy structure or another race's structure, skip to unclaimed node if available
                if claim_bid.is_some() {
                    if let Some(next_ni) = find_nearest_non_depleted_node(
                        resources,
                        ux,
                        uy,
                        Some(nkind),
                        Fx::from_int(32),
                        true,
                    )
                    .or_else(|| {
                        find_nearest_non_depleted_node(
                            resources,
                            ux,
                            uy,
                            None,
                            Fx::from_int(32),
                            true,
                        )
                    }) {
                        units[i].order = Order::Gather {
                            node_id: resources[next_ni].id,
                        };
                        units[i].harvest_node_id = Some(resources[next_ni].id);
                        units[i].harvest_ticks = 0;
                        continue;
                    }
                }

                let work_dist = nr.add(ur).add(Fx::from_ratio(62, 100));
                let dx = nx.sub(ux);
                let dy = ny.sub(uy);
                if Fx::within_dist(dx, dy, work_dist) {
                    intents[i].active = false;
                    units[i].facing = Fx::angle_from_vec(dx, dy);
                    units[i].harvest_ticks = units[i].harvest_ticks.saturating_add(1);
                    if units[i].harvest_ticks % 28 == 10 {
                        events.push(SimEvent {
                            kind: SimEventKind::HarvestPulse,
                            team: uteam,
                            x: ux,
                            y: uy,
                            tx: nx,
                            ty: ny,
                            radius: Fx::from_int(nkind as i32),
                            value: Fx::ONE,
                        });
                    }
                    let can_build = resources[ni].claimed_by_building.is_none()
                        && economies[uteam as usize].alloy >= 35;
                    if can_build && units[i].harvest_ticks >= 90 {
                        economies[uteam as usize].alloy -= 35;
                        let (bx, by) = pick_build_pos_near_node(
                            &resources[ni],
                            hq_pos.map(|(x, y, _)| (x, y)),
                            nr.mul(Fx::from_ratio(55, 100)),
                        );
                        let bz = terrain_height(bx, by);
                        let bid = *next_building_id;
                        *next_building_id = next_building_id.wrapping_add(1);
                        buildings.push(Building {
                            id: bid,
                            team: uteam,
                            faction: Faction::Axiom,
                            kind: BuildingKind::SiphonPylon,
                            x: bx,
                            y: by,
                            z: bz,
                            radius: BuildingKind::SiphonPylon.stats(Faction::Axiom).radius,
                            hp: Fx::from_int(220),
                            max_hp: Fx::from_int(220),
                            shield: Fx::from_int(140),
                            max_shield: Fx::from_int(140),
                            shield_regen_delay: 0,
                            target_node_id: Some(resources[ni].id),
                            harvest_timer: 30,
                            bloom_timer: 0,
                            train_queue: Vec::new(),
                            train_ticks_left: 0,
                            train_total_ticks: 0,
                            alive: true,
                        });
                        resources[ni].claimed_by_building = Some(bid);
                        units[i].harvest_ticks = 0;
                        events.push(SimEvent {
                            kind: SimEventKind::BuildingPlaced,
                            team: uteam,
                            x: bx,
                            y: by,
                            tx: nx,
                            ty: ny,
                            radius: BuildingKind::SiphonPylon.stats(Faction::Axiom).radius,
                            value: Fx::from_int(BuildingKind::SiphonPylon as i32),
                        });
                    } else if !can_build && units[i].harvest_ticks >= 75 {
                        // Manual fallback when below 35 Alloy so Axiom can never stall
                        let taken = resources[ni].amount.min(8);
                        if taken > 0 {
                            resources[ni].amount -= taken;
                            units[i].carry_kind = Some(nkind);
                            units[i].carry_amount = taken;
                        }
                        units[i].harvest_ticks = 0;
                    }
                } else {
                    units[i].harvest_ticks = 0;
                    intents[i] = steer_to(ux, uy, nx, ny, true);
                }
            }

            // XENVIR: SporeForager roots living BloomTendril & tends it for +40% symbiosis
            UnitKind::SporeForager => {
                let allied_tendril = claim_bid.and_then(|bid| {
                    find_building_idx_by_id(buildings, bid).filter(|&bi| {
                        buildings[bi].alive
                            && buildings[bi].team == uteam
                            && buildings[bi].kind == BuildingKind::BloomTendril
                    })
                });

                if let Some(bi) = allied_tendril {
                    // Stay beside Tendril to provide +40% symbiosis bonus
                    let tx = buildings[bi].x;
                    let ty = buildings[bi].y;
                    let tend_dist = buildings[bi].radius.add(ur).add(Fx::from_ratio(35, 100));
                    let dx = tx.sub(ux);
                    let dy = ty.sub(uy);
                    if Fx::within_dist(dx, dy, tend_dist) {
                        intents[i].active = false;
                        units[i].facing = Fx::angle_from_vec(nx.sub(ux), ny.sub(uy));
                    } else {
                        intents[i] = steer_to(ux, uy, tx, ty, false);
                    }
                    continue;
                }

                let work_dist = nr.add(ur).add(Fx::from_ratio(58, 100));
                let dx = nx.sub(ux);
                let dy = ny.sub(uy);
                if Fx::within_dist(dx, dy, work_dist) {
                    intents[i].active = false;
                    units[i].facing = Fx::angle_from_vec(dx, dy);
                    units[i].harvest_ticks = units[i].harvest_ticks.saturating_add(1);
                    if units[i].harvest_ticks % 28 == 10 {
                        events.push(SimEvent {
                            kind: SimEventKind::HarvestPulse,
                            team: uteam,
                            x: ux,
                            y: uy,
                            tx: nx,
                            ty: ny,
                            radius: Fx::from_int(nkind as i32),
                            value: Fx::ONE,
                        });
                    }
                    let can_root = resources[ni].claimed_by_building.is_none()
                        && economies[uteam as usize].alloy >= 25;
                    if can_root && units[i].harvest_ticks >= 75 {
                        economies[uteam as usize].alloy -= 25;
                        let (bx, by) = pick_build_pos_near_node(
                            &resources[ni],
                            hq_pos.map(|(x, y, _)| (x, y)),
                            nr.mul(Fx::from_ratio(55, 100)),
                        );
                        let bz = terrain_height(bx, by);
                        let bid = *next_building_id;
                        *next_building_id = next_building_id.wrapping_add(1);
                        buildings.push(Building {
                            id: bid,
                            team: uteam,
                            faction: Faction::Xenovir,
                            kind: BuildingKind::BloomTendril,
                            x: bx,
                            y: by,
                            z: bz,
                            radius: BuildingKind::BloomTendril.stats(Faction::Xenovir).radius,
                            hp: Fx::from_int(280),
                            max_hp: Fx::from_int(280),
                            shield: Fx::ZERO,
                            max_shield: Fx::ZERO,
                            shield_regen_delay: 0,
                            target_node_id: Some(resources[ni].id),
                            harvest_timer: 30,
                            bloom_timer: 0,
                            train_queue: Vec::new(),
                            train_ticks_left: 0,
                            train_total_ticks: 0,
                            alive: true,
                        });
                        resources[ni].claimed_by_building = Some(bid);
                        units[i].harvest_ticks = 0;
                        events.push(SimEvent {
                            kind: SimEventKind::BuildingPlaced,
                            team: uteam,
                            x: bx,
                            y: by,
                            tx: nx,
                            ty: ny,
                            radius: BuildingKind::BloomTendril.stats(Faction::Xenovir).radius,
                            value: Fx::from_int(BuildingKind::BloomTendril as i32),
                        });
                    } else if !can_root && units[i].harvest_ticks >= 75 {
                        let taken = resources[ni].amount.min(8);
                        if taken > 0 {
                            resources[ni].amount -= taken;
                            units[i].carry_kind = Some(nkind);
                            units[i].carry_amount = taken;
                        }
                        units[i].harvest_ticks = 0;
                    }
                } else {
                    units[i].harvest_ticks = 0;
                    intents[i] = steer_to(ux, uy, nx, ny, false);
                }
            }

            _ => {}
        }
    }

    // 3. Step Buildings (SiphonPylon wireless extraction, BloomTendril BioBloom & harvest, CommandHQ training)
    let mut trained_spawns: Vec<(u8, UnitKind, Fx, Fx, i32)> = Vec::new();
    let b_len = buildings.len();
    for bi in 0..b_len {
        if !buildings[bi].alive {
            continue;
        }

        // Building passive shields & Xenovir BioBloom regeneration
        if buildings[bi].max_shield.0 > 0 {
            if buildings[bi].shield_regen_delay > 0 {
                buildings[bi].shield_regen_delay -= 1;
            } else if buildings[bi].shield < buildings[bi].max_shield {
                buildings[bi].shield = buildings[bi]
                    .shield
                    .add(Fx::from_ratio(3, 60))
                    .min(buildings[bi].max_shield);
            }
        }
        if buildings[bi].kind == BuildingKind::BloomTendril
            || (buildings[bi].kind == BuildingKind::CommandHQ
                && buildings[bi].faction == Faction::Xenovir)
        {
            if tick % 30 == 0 && buildings[bi].hp < buildings[bi].max_hp {
                buildings[bi].hp = buildings[bi].hp.add(Fx::ONE).min(buildings[bi].max_hp);
            }
        }

        match buildings[bi].kind {
            BuildingKind::SiphonPylon => {
                let team = buildings[bi].team;
                let bx = buildings[bi].x;
                let by = buildings[bi].y;
                let bz = buildings[bi].z;
                let hq = find_nearest_hq(buildings, team, bx, by)
                    .map(|hi| (buildings[hi].x, buildings[hi].y, buildings[hi].z));

                // Emit live wireless beam tether toward node & HQ on Mesh-Link cadence
                if tick % 6 == 1 {
                    if let Some((hx, hy, hz)) = hq {
                        if mesh_links.len() < 126 {
                            mesh_links.push(MeshLink {
                                team,
                                x0: bx,
                                y0: by,
                                z0: bz.add(Fx::from_ratio(11, 10)),
                                x1: hx,
                                y1: hy,
                                z1: hz.add(Fx::from_ratio(18, 10)),
                            });
                        }
                    }
                    if let Some(nid) = buildings[bi].target_node_id {
                        if let Some(ni) = find_node_idx_by_id(resources, nid) {
                            if resources[ni].amount > 0 && mesh_links.len() < 126 {
                                mesh_links.push(MeshLink {
                                    team,
                                    x0: bx,
                                    y0: by,
                                    z0: bz.add(Fx::from_ratio(8, 10)),
                                    x1: resources[ni].x,
                                    y1: resources[ni].y,
                                    z1: resources[ni].z.add(Fx::from_ratio(5, 10)),
                                });
                            }
                        }
                    }
                }

                buildings[bi].harvest_timer = buildings[bi].harvest_timer.saturating_add(1);
                if buildings[bi].harvest_timer >= 60 {
                    buildings[bi].harvest_timer = 0;
                    if hq.is_some() {
                        if let Some(nid) = buildings[bi].target_node_id {
                            if let Some(ni) = find_node_idx_by_id(resources, nid) {
                                let nkind = resources[ni].kind;
                                let want = nkind.pylon_rate_per_sec();
                                let taken = resources[ni].amount.min(want);
                                if taken > 0 {
                                    resources[ni].amount -= taken;
                                    economies[team as usize].add_resource(nkind, taken);
                                    events.push(SimEvent {
                                        kind: SimEventKind::HarvestPulse,
                                        team,
                                        x: resources[ni].x,
                                        y: resources[ni].y,
                                        tx: bx,
                                        ty: by,
                                        radius: Fx::from_int(nkind as i32),
                                        value: Fx::from_int(taken),
                                    });
                                } else {
                                    buildings[bi].target_node_id = None;
                                }
                            }
                        }
                    }
                }
            }

            BuildingKind::BloomTendril => {
                let team = buildings[bi].team;
                let bx = buildings[bi].x;
                let by = buildings[bi].y;
                let bz = buildings[bi].z;

                // Spread protective BioBloom zone around the Tendril
                if buildings[bi].bloom_timer == 0 {
                    buildings[bi].bloom_timer = 24;
                    if zones.len() < 64 {
                        zones.push(GroundZone {
                            kind: ZoneKind::BioBloom,
                            team,
                            x: bx,
                            y: by,
                            z: bz,
                            radius: Fx::from_ratio(55, 10),
                            ticks_left: 36,
                        });
                    }
                } else {
                    buildings[bi].bloom_timer -= 1;
                }

                buildings[bi].harvest_timer = buildings[bi].harvest_timer.saturating_add(1);
                if buildings[bi].harvest_timer >= 60 {
                    buildings[bi].harvest_timer = 0;
                    if let Some(nid) = buildings[bi].target_node_id {
                        if let Some(ni) = find_node_idx_by_id(resources, nid) {
                            let tended = units.iter().any(|u| {
                                u.alive
                                    && u.team == team
                                    && u.kind == UnitKind::SporeForager
                                    && Fx::within_dist(
                                        u.x.sub(bx),
                                        u.y.sub(by),
                                        Fx::from_ratio(35, 10),
                                    )
                            });
                            let nkind = resources[ni].kind;
                            let want = nkind.tendril_rate_per_sec(tended);
                            let taken = resources[ni].amount.min(want);
                            if taken > 0 {
                                resources[ni].amount -= taken;
                                economies[team as usize].add_resource(nkind, taken);
                                events.push(SimEvent {
                                    kind: SimEventKind::HarvestPulse,
                                    team,
                                    x: resources[ni].x,
                                    y: resources[ni].y,
                                    tx: bx,
                                    ty: by,
                                    radius: Fx::from_int(nkind as i32),
                                    value: Fx::from_int(taken),
                                });
                            } else {
                                buildings[bi].target_node_id = None;
                            }
                        }
                    }
                }
            }

            BuildingKind::CommandHQ
            | BuildingKind::DropArmory
            | BuildingKind::StriderGantry
            | BuildingKind::ChassisCompiler
            | BuildingKind::SingularityForge
            | BuildingKind::GestationPolyp
            | BuildingKind::ChrysalisPit => {
                if !buildings[bi].train_queue.is_empty() {
                    if buildings[bi].train_ticks_left == 0 {
                        let next_k = buildings[bi].train_queue[0];
                        let tt = next_k.cost().train_ticks;
                        buildings[bi].train_ticks_left = tt;
                        buildings[bi].train_total_ticks = tt;
                    }
                    if buildings[bi].train_ticks_left <= 1 {
                        let kind = buildings[bi].train_queue.remove(0);
                        buildings[bi].train_ticks_left = 0;
                        buildings[bi].train_total_ticks = 0;
                        let team = buildings[bi].team;
                        let sign = if buildings[bi].x.0 < 0 {
                            Fx::ONE
                        } else {
                            Fx::ONE.neg()
                        };
                        let pop = buildings[bi].radius.add(Fx::from_ratio(135, 100));
                        let sx = buildings[bi].x.add(sign.mul(pop));
                        let lane = ((*next_unit_id % 5) as i32) - 2;
                        let sy = buildings[bi]
                            .y
                            .add(Fx::from_int(lane).mul(Fx::from_ratio(9, 10)));
                        let facing = if team == 0 { 0 } else { 2048 };
                        trained_spawns.push((team, kind, sx, sy, facing));
                    } else {
                        buildings[bi].train_ticks_left -= 1;
                    }
                }
            }
        }
    }

    // 4. Spawn newly trained units & auto-assign harvesters
    for (team, kind, sx, sy, facing) in trained_spawns {
        let sz = terrain_height(sx, sy);
        let id = *next_unit_id;
        *next_unit_id = next_unit_id.wrapping_add(1);
        let mut u = Unit::new(id, team, kind, sx, sy, sz, facing);
        if kind.is_harvester() {
            let prefer_unclaimed =
                kind == UnitKind::FabricatorDrone || kind == UnitKind::SporeForager;
            let node_opt = find_nearest_non_depleted_node(
                resources,
                sx,
                sy,
                None,
                Fx::from_int(38),
                prefer_unclaimed,
            )
            .or_else(|| find_nearest_non_depleted_node(resources, sx, sy, None, Fx::ZERO, false));
            if let Some(ni) = node_opt {
                u.order = Order::Gather {
                    node_id: resources[ni].id,
                };
                u.harvest_node_id = Some(resources[ni].id);
            }
        }
        units.push(u);
        intents.push(MoveIntent {
            active: false,
            dir_x: Fx::ZERO,
            dir_y: Fx::ZERO,
            target_x: sx,
            target_y: sy,
            is_attacking_move: false,
        });
        events.push(SimEvent {
            kind: SimEventKind::UnitTrained,
            team,
            x: sx,
            y: sy,
            tx: sx,
            ty: sy,
            radius: kind.stats().radius,
            value: Fx::from_int(kind as i32),
        });
    }
}
