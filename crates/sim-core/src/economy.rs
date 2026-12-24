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

fn team_can_spawn_trained(units: &[Unit], buildings: &[Building], team: u8, kind: UnitKind) -> bool {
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
    // The finishing unit is still in the queue, so `used` already includes it.
    let mut cap = 0i32;
    for b in buildings {
        if b.is_operational() && b.team == team {
            cap += b.kind.supply_provided();
        }
    }
    let _ = kind;
    used <= cap.min(crate::types::SUPPLY_MAX)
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

/// Same-base cluster. Main-base flux vents are ~8.4 apart; expansions sit ~25 away.
pub const HARVEST_CLUSTER_RADIUS: Fx = Fx::from_int(12);

/// Distance at which a harvester of `kind` counts as attached to `node`.
pub fn attach_radius(kind: UnitKind, node: &ResourceNode) -> Fx {
    let nr = node.radius;
    match kind {
        UnitKind::ScavengerRig => match node.kind {
            ResourceKind::Flux => Fx::from_ratio(50, 100),
            ResourceKind::Alloy => nr.add(Fx::from_ratio(28, 100)),
            ResourceKind::Resonance => nr.add(Fx::from_ratio(42, 100)),
        },
        UnitKind::FabricatorDrone => match node.kind {
            ResourceKind::Flux => Fx::from_ratio(25, 100),
            ResourceKind::Alloy => nr.add(Fx::from_ratio(72, 100)),
            ResourceKind::Resonance => nr.add(Fx::from_ratio(82, 100)),
        },
        UnitKind::SporeForager => match node.kind {
            ResourceKind::Flux => Fx::from_ratio(20, 100),
            ResourceKind::Alloy => nr.add(Fx::from_ratio(24, 100)),
            ResourceKind::Resonance => nr.add(Fx::from_ratio(30, 100)),
        },
        _ => nr.add(kind.stats().radius),
    }
}

pub fn release_harvester_claim(nodes: &mut [ResourceNode], unit_id: u32) {
    for node in nodes.iter_mut() {
        if node.occupied_by == Some(unit_id) {
            node.occupied_by = None;
        }
    }
}

/// Nearest non-depleted node that no other harvester currently holds.
/// Ties break toward the lower node id.
pub fn find_nearest_open_node(
    nodes: &[ResourceNode],
    ux: Fx,
    uy: Fx,
    prefer_kind: Option<ResourceKind>,
    max_dist: Fx,
) -> Option<usize> {
    let mut best: Option<usize> = None;
    let mut best_d2 = i64::MAX;
    let mut best_id = u32::MAX;
    for (ni, n) in nodes.iter().enumerate() {
        if n.amount <= 0 || n.occupied_by.is_some() {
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
        if d2 < best_d2 || (d2 == best_d2 && n.id < best_id) {
            best_d2 = d2;
            best_id = n.id;
            best = Some(ni);
        }
    }
    best
}

fn try_claim_node(nodes: &mut [ResourceNode], ni: usize, unit_id: u32) -> bool {
    if nodes[ni].amount <= 0 {
        return false;
    }
    match nodes[ni].occupied_by {
        None => {
            nodes[ni].occupied_by = Some(unit_id);
            true
        }
        Some(id) if id == unit_id => true,
        Some(_) => false,
    }
}

/// Assign `unit` to `preferred_id`, or redirect / queue if that node is taken.
/// Callers that assign several harvesters should process them in ascending unit id.
pub fn assign_harvester_node(nodes: &mut [ResourceNode], unit: &mut Unit, preferred_id: u32) {
    let held = nodes
        .iter()
        .find(|n| n.occupied_by == Some(unit.id))
        .map(|n| n.id);
    let prev_order = match unit.order {
        Order::Gather { node_id } => Some(node_id),
        _ => None,
    };
    let prev_ticks = unit.harvest_ticks;

    release_harvester_claim(nodes, unit.id);
    unit.harvest_ticks = 0;
    unit.harvest_node_id = None;
    unit.harvest_wait_angle = -1;

    let Some(pref_ni) = find_node_idx_by_id(nodes, preferred_id) else {
        unit.order = Order::Idle;
        return;
    };
    let kind = nodes[pref_ni].kind;
    let px = nodes[pref_ni].x;
    let py = nodes[pref_ni].y;

    let chosen = if try_claim_node(nodes, pref_ni, unit.id) {
        Some(pref_ni)
    } else {
        find_nearest_open_node(nodes, px, py, Some(kind), HARVEST_CLUSTER_RADIUS).and_then(|ni| {
            if try_claim_node(nodes, ni, unit.id) {
                Some(ni)
            } else {
                None
            }
        })
    };

    if let Some(ni) = chosen {
        let nid = nodes[ni].id;
        unit.order = Order::Gather { node_id: nid };
        unit.harvest_node_id = Some(nid);
        if prev_order == Some(nid) && held == Some(nid) {
            unit.harvest_ticks = prev_ticks;
        }
    } else {
        unit.order = Order::Gather {
            node_id: preferred_id,
        };
        unit.harvest_node_id = None;
    }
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

enum SlotAction {
    Idle,
    Wait { ni: usize },
    Harvest { ni: usize },
}

fn reconcile_harvester_occupancy(units: &[Unit], resources: &mut [ResourceNode]) {
    for node in resources.iter_mut() {
        let Some(uid) = node.occupied_by else {
            continue;
        };
        let valid = units.iter().any(|u| {
            u.id == uid
                && u.alive
                && u.carry_amount == 0
                && matches!(u.order, Order::Gather { node_id } if node_id == node.id)
        });
        if !valid {
            node.occupied_by = None;
        }
    }
}

fn release_after_cargo(resources: &mut [ResourceNode], unit: &mut Unit, ni: usize) {
    if resources[ni].occupied_by == Some(unit.id) {
        resources[ni].occupied_by = None;
    }
    unit.harvest_node_id = None;
    unit.harvest_wait_angle = -1;
}

fn resolve_harvest_slot(
    units: &mut [Unit],
    i: usize,
    resources: &mut [ResourceNode],
) -> SlotAction {
    let uid = units[i].id;
    let ux = units[i].x;
    let uy = units[i].y;
    let Order::Gather { node_id } = units[i].order else {
        return SlotAction::Idle;
    };

    for node in resources.iter_mut() {
        if node.occupied_by == Some(uid) && node.id != node_id {
            node.occupied_by = None;
        }
    }

    let mut cur = find_node_idx_by_id(resources, node_id);
    let depleted = cur.map(|ni| resources[ni].amount <= 0).unwrap_or(true);
    if depleted {
        let old_kind = cur.map(|ni| resources[ni].kind);
        let search = Fx::from_int(45);
        let next_ni = old_kind
            .and_then(|pk| find_nearest_open_node(resources, ux, uy, Some(pk), search))
            .or_else(|| find_nearest_open_node(resources, ux, uy, None, search))
            .or_else(|| {
                old_kind.and_then(|pk| {
                    find_nearest_non_depleted_node(resources, ux, uy, Some(pk), search, false)
                })
            })
            .or_else(|| find_nearest_non_depleted_node(resources, ux, uy, None, search, false));
        if let Some(ni) = next_ni {
            units[i].order = Order::Gather {
                node_id: resources[ni].id,
            };
            units[i].harvest_ticks = 0;
            units[i].harvest_wait_angle = -1;
            cur = Some(ni);
        } else {
            release_harvester_claim(resources, uid);
            units[i].order = Order::Idle;
            units[i].harvest_ticks = 0;
            units[i].harvest_node_id = None;
            units[i].harvest_wait_angle = -1;
            return SlotAction::Idle;
        }
    }

    let Some(mut ni) = cur else {
        units[i].order = Order::Idle;
        units[i].harvest_node_id = None;
        return SlotAction::Idle;
    };

    if try_claim_node(resources, ni, uid) {
        units[i].harvest_node_id = Some(resources[ni].id);
        units[i].harvest_wait_angle = -1;
        return SlotAction::Harvest { ni };
    }

    // Occupied by another harvester: redirect to the nearest free node of the same type nearby.
    let kind = resources[ni].kind;
    let nx = resources[ni].x;
    let ny = resources[ni].y;
    if let Some(alt) = find_nearest_open_node(resources, nx, ny, Some(kind), HARVEST_CLUSTER_RADIUS) {
        if try_claim_node(resources, alt, uid) {
            let aid = resources[alt].id;
            units[i].order = Order::Gather { node_id: aid };
            units[i].harvest_node_id = Some(aid);
            units[i].harvest_ticks = 0;
            units[i].harvest_wait_angle = -1;
            ni = alt;
            return SlotAction::Harvest { ni };
        }
    }

    units[i].harvest_node_id = None;
    units[i].harvest_ticks = 0;
    SlotAction::Wait { ni }
}

fn waiter_slot(units: &[Unit], node_id: u32, self_id: u32, occupant: Option<u32>) -> u32 {
    let mut slot = 0u32;
    for u in units {
        if !u.alive || u.id == self_id || Some(u.id) == occupant || u.carry_amount > 0 {
            continue;
        }
        if u.id < self_id {
            if let Order::Gather { node_id: nid } = u.order {
                if nid == node_id {
                    slot += 1;
                }
            }
        }
    }
    slot
}

fn steer_waiter(
    units: &mut [Unit],
    i: usize,
    resources: &[ResourceNode],
    intents: &mut [MoveIntent],
    ni: usize,
    hovers: bool,
) {
    let nx = resources[ni].x;
    let ny = resources[ni].y;
    let nr = resources[ni].radius;
    let node_id = resources[ni].id;
    let occupant = resources[ni].occupied_by;
    let kind = units[i].kind;
    let ur = kind.stats().radius;
    let ux = units[i].x;
    let uy = units[i].y;
    let attach = attach_radius(kind, &resources[ni]);
    let gap = ur.add(ur).add(Fx::from_ratio(28, 100));
    let outside_node = nr.add(ur).add(Fx::from_ratio(20, 100));
    let wait_dist = attach.add(gap).max(outside_node);

    let slot = waiter_slot(units, node_id, units[i].id, occupant);
    if units[i].harvest_wait_angle < 0 {
        let on_node = Fx::within_dist(ux.sub(nx), uy.sub(ny), Fx::from_ratio(8, 100));
        let approach = if on_node {
            ((units[i].id as i32).wrapping_mul(256)) & Fx::ANGLE_MASK
        } else {
            Fx::angle_from_vec(ux.sub(nx), uy.sub(ny))
        };
        let spread = (slot as i32).wrapping_mul(Fx::ANGLE_FULL / 8);
        units[i].harvest_wait_angle = (approach + spread) & Fx::ANGLE_MASK;
    }

    let ring = slot / 8;
    let dist = wait_dist.add(Fx::from_ratio(95, 100).mul(Fx::from_int(ring as i32)));
    let (sy, cx) = Fx::sin_cos(units[i].harvest_wait_angle);
    let wx = nx.add(cx.mul(dist));
    let wy = ny.add(sy.mul(dist));
    let dx = wx.sub(ux);
    let dy = wy.sub(uy);
    if Fx::within_dist(dx, dy, Fx::from_ratio(22, 100)) {
        intents[i].active = false;
        let face_dx = nx.sub(ux);
        let face_dy = ny.sub(uy);
        if face_dx.0 != 0 || face_dy.0 != 0 {
            units[i].facing = Fx::angle_from_vec(face_dx, face_dy);
        }
    } else {
        intents[i] = steer_to(ux, uy, wx, wy, hovers);
    }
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

    // 2. Release harvester occupancy the moment the holder leaves, dies, or turns in cargo.
    reconcile_harvester_occupancy(units, resources);

    // 3. Step harvester unit gather orders
    let u_len = units.len();
    for i in 0..u_len {
        if !units[i].alive || !units[i].kind.is_harvester() {
            continue;
        }

        let ux = units[i].x;
        let uy = units[i].y;
        let ur = units[i].kind.stats().radius;
        let uteam = units[i].team;
        let uk = units[i].kind;
        let hovers = uk.hovers();

        let hq_idx = find_nearest_hq(buildings, uteam, ux, uy);
        let hq_pos = hq_idx.map(|bi| (buildings[bi].x, buildings[bi].y, buildings[bi].radius));

        let Order::Gather { .. } = units[i].order else {
            continue;
        };

        // Handle returning manual cargo (Vanguard shuttle or Axiom/Xenovir deposit)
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

        let ni = match resolve_harvest_slot(units, i, resources) {
            SlotAction::Idle => {
                intents[i].active = false;
                continue;
            }
            SlotAction::Wait { ni } => {
                steer_waiter(units, i, resources, intents, ni, hovers);
                continue;
            }
            SlotAction::Harvest { ni } => ni,
        };

        let nx = resources[ni].x;
        let ny = resources[ni].y;
        let nkind = resources[ni].kind;
        let _claim_bid = resources[ni].claimed_by_building;

        match uk {
            // VANGUARD: Modular Shuttle Mining Rig (Rock Drill / Geothermal Siphon / Faraday Cage)
            UnitKind::ScavengerRig => {
                let gather_dist = attach_radius(uk, &resources[ni]);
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
                        release_after_cargo(resources, &mut units[i], ni);
                    }
                } else {
                    units[i].harvest_ticks = 0;
                    intents[i] = steer_to(ux, uy, nx, ny, false);
                }
            }

            // AXIOM: Surgical Field Extraction & Return-to-Base Deposit
            UnitKind::FabricatorDrone => {
                let is_flux = nkind == ResourceKind::Flux;
                let gather_dist = attach_radius(uk, &resources[ni]);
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

                    if units[i].harvest_ticks >= 120 {
                        let want = nkind.shuttle_payload();
                        let taken = resources[ni].amount.min(want);
                        if taken > 0 {
                            resources[ni].amount -= taken;
                            units[i].carry_kind = Some(nkind);
                            units[i].carry_amount = taken;
                        }
                        units[i].harvest_ticks = 0;
                        release_after_cargo(resources, &mut units[i], ni);
                    }
                } else {
                    units[i].harvest_ticks = 0;
                    intents[i] = steer_to(ux, uy, nx, ny, true);
                }
            }

            // XENOVIR: Direct Organic Digestion / Gill-Siphon / Mycelial Feeding + BioBloom Seeding
            UnitKind::SporeForager => {
                let gather_dist = attach_radius(uk, &resources[ni]);
                let dx = nx.sub(ux);
                let dy = ny.sub(uy);
                if Fx::within_dist(dx, dy, gather_dist) {
                    intents[i].active = false;
                    if dx.0 != 0 || dy.0 != 0 {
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
                        release_after_cargo(resources, &mut units[i], ni);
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
    let mut trained_spawns: Vec<(u8, UnitKind, Fx, Fx, i32, Option<(bool, Fx, Fx, Option<u32>)>)> =
        Vec::new();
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
                if buildings[bi].is_complete() && !buildings[bi].train_queue.is_empty() {
                    if buildings[bi].train_ticks_left == 0 {
                        let next_k = buildings[bi].train_queue[0];
                        let tt = next_k.cost().train_ticks;
                        buildings[bi].train_ticks_left = tt;
                        buildings[bi].train_total_ticks = tt;
                    }
                    if buildings[bi].train_ticks_left <= 1 {
                        let kind = buildings[bi].train_queue[0];
                        let team = buildings[bi].team;
                        if !team_can_spawn_trained(units, buildings, team, kind) {
                            // Cap dropped (e.g. a supply building died): hold the finished unit.
                            buildings[bi].train_ticks_left = 1;
                        } else {
                            buildings[bi].train_queue.remove(0);
                            buildings[bi].train_ticks_left = 0;
                            buildings[bi].train_total_ticks = 0;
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
                            let rally = Some((
                                buildings[bi].rally_set,
                                buildings[bi].rally_x,
                                buildings[bi].rally_y,
                                buildings[bi].rally_node_id,
                            ));
                            trained_spawns.push((team, kind, sx, sy, facing, rally));
                        }
                    } else {
                        buildings[bi].train_ticks_left -= 1;
                    }
                }
            }
        }
    }

    // 4. Spawn newly trained units, apply rally points, then auto-assign harvesters
    for (team, kind, sx, sy, facing, rally) in trained_spawns {
        let sz = terrain_height(sx, sy);
        let id = *next_unit_id;
        *next_unit_id = next_unit_id.wrapping_add(1);
        let mut u = Unit::new(id, team, kind, sx, sy, sz, facing);
        let mut rallied = false;
        if let Some((rally_set, rx, ry, rally_node)) = rally {
            if kind.is_harvester() {
                if let Some(nid) = rally_node {
                    if find_node_idx_by_id(resources, nid)
                        .map(|ni| resources[ni].amount > 0)
                        .unwrap_or(false)
                    {
                        assign_harvester_node(resources, &mut u, nid);
                        rallied = true;
                    }
                }
            }
            if !rallied && rally_set {
                u.order = Order::Move { x: rx, y: ry };
                rallied = true;
            }
        }
        if !rallied && kind.is_harvester() {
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
                assign_harvester_node(resources, &mut u, resources[ni].id);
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
