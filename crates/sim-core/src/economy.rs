use crate::fixed::Fx;
use crate::steering::MoveIntent;
use crate::terrain::{steer_waypoint_for_cliffs, terrain_height};
use crate::types::{
    Building, BuildingKind, Faction, GroundZone, MeshLink, Order, ResourceKind, ResourceNode,
    SimEvent, SimEventKind, TeamEconomy, Unit, UnitKind, ZoneKind,
};

#[inline]
fn encode_harvest_meta(faction: Faction, kind: ResourceKind) -> Fx {
    Fx::from_int((faction as i32) * 10 + (kind as i32))
}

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
/// lane stays open. Direct harvesters no longer call this.
#[allow(dead_code)]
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
    _next_building_id: &mut u32,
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
                        radius: encode_harvest_meta(units[i].kind.faction(), kind),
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
        let _claim_bid = resources[ni].claimed_by_building;

        match uk {
            // VANGUARD: Modular Shuttle Mining Rig (Rock Drill / Geothermal Siphon / Faraday Cage)
            UnitKind::ScavengerRig => {
                // 0.42 standoff: the scaled shuttle's drill reaches a 0.78-radius patch.
                let gather_dist = nr.add(ur).add(Fx::from_ratio(42, 100));
                let dx = nx.sub(ux);
                let dy = ny.sub(uy);
                if Fx::within_dist(dx, dy, gather_dist) {
                    intents[i].active = false;
                    units[i].facing = Fx::angle_from_vec(dx, dy);
                    units[i].harvest_ticks = units[i].harvest_ticks.saturating_add(1);
                    if units[i].harvest_ticks % 24 == 10 {
                        events.push(SimEvent {
                            kind: SimEventKind::HarvestPulse,
                            team: uteam,
                            x: ux,
                            y: uy,
                            tx: nx,
                            ty: ny,
                            radius: encode_harvest_meta(Faction::Vanguard, nkind),
                            value: Fx::ONE,
                        });
                    }
                    if units[i].harvest_ticks >= 135 {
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

            // AXIOM: Direct Surgical Field Extraction & Wireless Mesh-Link Streaming (no SiphonPylon)
            UnitKind::FabricatorDrone => {
                let is_flux = nkind == ResourceKind::Flux;
                let gather_dist = if is_flux {
                    Fx::from_ratio(45, 100)
                } else {
                    // Scaled drone: close enough for the siphon beams to meet the patch.
                    nr.add(ur).add(Fx::from_ratio(55, 100))
                };
                let dx = nx.sub(ux);
                let dy = ny.sub(uy);
                if Fx::within_dist(dx, dy, gather_dist) {
                    intents[i].active = false;
                    if !is_flux {
                        units[i].facing = Fx::angle_from_vec(dx, dy);
                    }
                    if units[i].harvest_ticks == 0 {
                        units[i].harvest_ticks = 1;
                    } else {
                        units[i].harvest_ticks = units[i].harvest_ticks.saturating_add(1);
                    }

                    // Live wireless Mesh-Link telemetry beam straight from dorsal crystal to Command HQ
                    if tick % 6 == 1 {
                        if let Some((hx, hy, _)) = hq_pos {
                            if mesh_links.len() < 126 {
                                let uz = units[i].z;
                                let hz = terrain_height(hx, hy);
                                mesh_links.push(MeshLink {
                                    team: uteam,
                                    x0: ux,
                                    y0: uy,
                                    z0: uz.add(Fx::from_ratio(12, 10)),
                                    x1: hx,
                                    y1: hy,
                                    z1: hz.add(Fx::from_ratio(18, 10)),
                                });
                            }
                        }
                    }

                    if units[i].harvest_ticks % 24 == 10 {
                        events.push(SimEvent {
                            kind: SimEventKind::HarvestPulse,
                            team: uteam,
                            x: ux,
                            y: uy,
                            tx: nx,
                            ty: ny,
                            radius: encode_harvest_meta(Faction::Axiom, nkind),
                            value: Fx::ONE,
                        });
                    }

                    if units[i].harvest_ticks >= 60 {
                        if let Some((hx, hy, _)) = hq_pos {
                            let want = nkind.pylon_rate_per_sec();
                            let taken = resources[ni].amount.min(want);
                            if taken > 0 {
                                resources[ni].amount -= taken;
                                economies[uteam as usize].add_resource(nkind, taken);
                                events.push(SimEvent {
                                    kind: SimEventKind::HarvestPulse,
                                    team: uteam,
                                    x: ux,
                                    y: uy,
                                    tx: hx,
                                    ty: hy,
                                    radius: encode_harvest_meta(Faction::Axiom, nkind),
                                    value: Fx::from_int(taken),
                                });
                            }
                        }
                        units[i].harvest_ticks = 1;
                    }
                } else {
                    units[i].harvest_ticks = 0;
                    intents[i] = steer_to(ux, uy, nx, ny, true);
                }
            }

            // XENOVIR: Direct Organic Digestion / Gill-Siphon / Mycelial Feeding + BioBloom Seeding
            UnitKind::SporeForager => {
                let is_flux = nkind == ResourceKind::Flux;
                let gather_dist = if is_flux {
                    Fx::from_ratio(55, 100)
                } else {
                    nr.add(ur).add(Fx::from_ratio(50, 100))
                };
                let dx = nx.sub(ux);
                let dy = ny.sub(uy);
                if Fx::within_dist(dx, dy, gather_dist) {
                    intents[i].active = false;
                    if !is_flux {
                        units[i].facing = Fx::angle_from_vec(dx, dy);
                    }
                    units[i].harvest_ticks = units[i].harvest_ticks.saturating_add(1);
                    if units[i].harvest_ticks % 24 == 10 {
                        events.push(SimEvent {
                            kind: SimEventKind::HarvestPulse,
                            team: uteam,
                            x: ux,
                            y: uy,
                            tx: nx,
                            ty: ny,
                            radius: encode_harvest_meta(Faction::Xenovir, nkind),
                            value: Fx::ONE,
                        });
                        if zones.len() < 64 {
                            let nz = terrain_height(nx, ny);
                            zones.push(GroundZone {
                                kind: ZoneKind::BioBloom,
                                team: uteam,
                                x: nx,
                                y: ny,
                                z: nz,
                                radius: Fx::from_ratio(42, 10),
                                ticks_left: 48,
                            });
                        }
                    }
                    if units[i].harvest_ticks >= 120 {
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
                                        radius: encode_harvest_meta(Faction::Axiom, nkind),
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
                                    radius: encode_harvest_meta(Faction::Xenovir, nkind),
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
