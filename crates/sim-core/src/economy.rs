use crate::fixed::Fx;
use crate::map::MapData;
use crate::steering::MoveIntent;
use crate::terrain::{steer_waypoint_for_cliffs, terrain_height};
use crate::types::{
    Building, BuildingKind, Faction, GroundZone, MeshLink, Obstacle, Order, ResourceKind,
    ResourceNode, SimEvent, SimEventKind, TeamEconomy, Unit, UnitKind, ZoneKind, ARENA_HALF_H,
    ARENA_HALF_W,
};

/// Safety timeout so a unit can never remain wedged inside its parent building.
pub const BUILDING_EXIT_TIMEOUT_TICKS: u16 = 240;
const EXIT_MARGIN: Fx = Fx::from_ratio(38, 100);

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

fn team_can_spawn_trained(
    units: &[Unit],
    buildings: &[Building],
    team: u8,
    kind: UnitKind,
) -> bool {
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

/// One miner plus one queued waiter may target a live node when other nodes exist.
pub const HARVEST_NODE_TARGET_CAP: u32 = 2;

/// Waiters re-evaluate nearby nodes on this cadence so bouncing stays deterministic
/// and does not thrash every tick. 24 ticks = 0.4s at 60 Hz.
pub const HARVEST_BOUNCE_INTERVAL_TICKS: u32 = 24;

/// Distance at which a harvester of `kind` counts as attached to `node`.
/// Live nodes are solid at `node.radius` (matching the rendered mound), so
/// harvesters mine from the outer rim: node radius + hull + a small slack.
pub fn attach_radius(kind: UnitKind, node: &ResourceNode) -> Fx {
    node.radius
        .add(kind.stats().radius)
        .add(Fx::from_ratio(22, 100))
}

pub fn release_harvester_claim(nodes: &mut [ResourceNode], unit_id: u32) {
    for node in nodes.iter_mut() {
        if node.occupied_by == Some(unit_id) {
            node.occupied_by = None;
        }
    }
}

/// Count living harvesters whose gather order currently targets `node_id`.
/// Cargo carriers still count: they remain assigned to the node until retargeted.
pub fn node_harvester_target_count(units: &[Unit], node_id: u32, exclude_id: u32) -> u32 {
    let mut n = 0u32;
    for u in units {
        if !u.alive || u.id == exclude_id || !u.kind.is_harvester() {
            continue;
        }
        if matches!(u.order, Order::Gather { node_id: nid } if nid == node_id) {
            n += 1;
        }
    }
    n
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

/// Nearest live node whose current gather-target count is `<= max_targets`.
/// `max_targets == 0` finds a completely free node; `== 1` finds an open queue slot.
pub fn find_nearest_node_by_targets(
    units: &[Unit],
    nodes: &[ResourceNode],
    ux: Fx,
    uy: Fx,
    prefer_kind: Option<ResourceKind>,
    max_dist: Fx,
    max_targets: u32,
    exclude_id: u32,
    exclude_node_id: Option<u32>,
) -> Option<usize> {
    let mut best: Option<usize> = None;
    let mut best_d2 = i64::MAX;
    let mut best_id = u32::MAX;
    for (ni, n) in nodes.iter().enumerate() {
        if n.amount <= 0 {
            continue;
        }
        if exclude_node_id == Some(n.id) {
            continue;
        }
        if let Some(pk) = prefer_kind {
            if n.kind != pk {
                continue;
            }
        }
        if node_harvester_target_count(units, n.id, exclude_id) > max_targets {
            continue;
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

fn pick_cluster_node(
    units: &[Unit],
    nodes: &[ResourceNode],
    ux: Fx,
    uy: Fx,
    kind: ResourceKind,
    exclude_id: u32,
    exclude_node_id: Option<u32>,
) -> Option<usize> {
    find_nearest_node_by_targets(
        units,
        nodes,
        ux,
        uy,
        Some(kind),
        HARVEST_CLUSTER_RADIUS,
        0,
        exclude_id,
        exclude_node_id,
    )
    .or_else(|| {
        find_nearest_node_by_targets(
            units,
            nodes,
            ux,
            uy,
            Some(kind),
            HARVEST_CLUSTER_RADIUS,
            1,
            exclude_id,
            exclude_node_id,
        )
    })
}

fn should_bounce_now(tick: u32, unit_id: u32) -> bool {
    tick.wrapping_add(unit_id) % HARVEST_BOUNCE_INTERVAL_TICKS == 0
}

fn retarget_harvester(unit: &mut Unit, node_id: u32) {
    unit.order = Order::Gather { node_id };
    unit.harvest_ticks = 0;
    unit.harvest_wait_angle = -1;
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

fn commit_harvester_target(
    nodes: &mut [ResourceNode],
    unit: &mut Unit,
    ni: usize,
    prev_order: Option<u32>,
    held: Option<u32>,
    prev_ticks: u16,
) {
    let nid = nodes[ni].id;
    unit.order = Order::Gather { node_id: nid };
    if try_claim_node(nodes, ni, unit.id) {
        unit.harvest_node_id = Some(nid);
        if prev_order == Some(nid) && held == Some(nid) {
            unit.harvest_ticks = prev_ticks;
        }
    } else {
        unit.harvest_node_id = None;
    }
}

fn choose_harvester_node(
    units: &[Unit],
    nodes: &[ResourceNode],
    uid: u32,
    preferred_id: u32,
) -> Option<usize> {
    let pref_ni = find_node_idx_by_id(nodes, preferred_id)?;
    if nodes[pref_ni].amount <= 0 {
        return None;
    }
    let kind = nodes[pref_ni].kind;
    let px = nodes[pref_ni].x;
    let py = nodes[pref_ni].y;
    let pref_targets = node_harvester_target_count(units, preferred_id, uid);

    if pref_targets == 0 {
        Some(pref_ni)
    } else if let Some(free) = find_nearest_node_by_targets(
        units,
        nodes,
        px,
        py,
        Some(kind),
        HARVEST_CLUSTER_RADIUS,
        0,
        uid,
        Some(preferred_id),
    ) {
        Some(free)
    } else if pref_targets < HARVEST_NODE_TARGET_CAP {
        Some(pref_ni)
    } else {
        pick_cluster_node(units, nodes, px, py, kind, uid, Some(preferred_id)).or(Some(pref_ni))
    }
}

fn reset_harvester_assign_state(
    nodes: &mut [ResourceNode],
    unit: &mut Unit,
) -> (Option<u32>, Option<u32>, u16) {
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
    (held, prev_order, prev_ticks)
}

/// Assign `unit` to `preferred_id`, queue as the 2nd target, or redirect.
/// `units` is the live roster used to count gather targets; `unit` may be absent
/// from that slice (spawn) or present (reassignment). Callers that assign several
/// harvesters should process them in ascending unit id.
pub fn assign_harvester_node(
    units: &[Unit],
    nodes: &mut [ResourceNode],
    unit: &mut Unit,
    preferred_id: u32,
) {
    let uid = unit.id;
    let (held, prev_order, prev_ticks) = reset_harvester_assign_state(nodes, unit);
    if let Some(ni) = choose_harvester_node(units, nodes, uid, preferred_id) {
        commit_harvester_target(nodes, unit, ni, prev_order, held, prev_ticks);
    } else {
        unit.order = Order::Idle;
    }
}

/// In-place assignment for a harvester already stored in `units`.
pub fn assign_harvester_at(
    units: &mut [Unit],
    idx: usize,
    nodes: &mut [ResourceNode],
    preferred_id: u32,
) {
    let uid = units[idx].id;
    let (held, prev_order, prev_ticks) = reset_harvester_assign_state(nodes, &mut units[idx]);
    if let Some(ni) = choose_harvester_node(units, nodes, uid, preferred_id) {
        commit_harvester_target(nodes, &mut units[idx], ni, prev_order, held, prev_ticks);
    } else {
        units[idx].order = Order::Idle;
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
        target_x: tx,
        target_y: ty,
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
    tick: u32,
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
            .and_then(|pk| {
                find_nearest_node_by_targets(
                    units,
                    resources,
                    ux,
                    uy,
                    Some(pk),
                    search,
                    0,
                    uid,
                    None,
                )
            })
            .or_else(|| {
                old_kind.and_then(|pk| {
                    find_nearest_node_by_targets(
                        units,
                        resources,
                        ux,
                        uy,
                        Some(pk),
                        search,
                        1,
                        uid,
                        None,
                    )
                })
            })
            .or_else(|| {
                find_nearest_node_by_targets(units, resources, ux, uy, None, search, 0, uid, None)
            })
            .or_else(|| {
                old_kind.and_then(|pk| {
                    find_nearest_non_depleted_node(resources, ux, uy, Some(pk), search, false)
                })
            })
            .or_else(|| find_nearest_non_depleted_node(resources, ux, uy, None, search, false));
        if let Some(ni) = next_ni {
            retarget_harvester(&mut units[i], resources[ni].id);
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

    // Occupied by another harvester. Queue at the node, and on a deterministic
    // cadence bounce to a nearby same-kind node that is free or has an open slot.
    let kind = resources[ni].kind;
    let nx = resources[ni].x;
    let ny = resources[ni].y;
    let current_id = resources[ni].id;
    if should_bounce_now(tick, uid) {
        let current_targets = node_harvester_target_count(units, current_id, 0);
        let bounce_ni = find_nearest_node_by_targets(
            units,
            resources,
            nx,
            ny,
            Some(kind),
            HARVEST_CLUSTER_RADIUS,
            0,
            uid,
            Some(current_id),
        )
        .or_else(|| {
            if current_targets > HARVEST_NODE_TARGET_CAP {
                find_nearest_node_by_targets(
                    units,
                    resources,
                    nx,
                    ny,
                    Some(kind),
                    HARVEST_CLUSTER_RADIUS,
                    1,
                    uid,
                    Some(current_id),
                )
            } else {
                None
            }
        });
        if let Some(alt) = bounce_ni {
            let aid = resources[alt].id;
            release_harvester_claim(resources, uid);
            retarget_harvester(&mut units[i], aid);
            ni = alt;
            if try_claim_node(resources, ni, uid) {
                units[i].harvest_node_id = Some(aid);
                return SlotAction::Harvest { ni };
            }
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
    let outside_node = nr.add(ur).add(Fx::from_ratio(20, 100));
    // Queue right on the mining rim so the waiter can start the instant the
    // occupant leaves. Stackable harvesters may overlap the active miner.
    let wait_dist = attach.max(outside_node);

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

fn preferred_exit_angle(team: u8) -> i32 {
    if team == 0 {
        0
    } else {
        2048
    }
}

/// Spawn inset along the bay axis: HQ ramps sit near the mouth, T3 pads are more central.
fn bay_spawn_inset(kind: BuildingKind, radius: Fx) -> Fx {
    let frac = match kind {
        BuildingKind::CommandHQ => Fx::from_ratio(56, 100),
        BuildingKind::DropArmory | BuildingKind::ChassisCompiler | BuildingKind::GestationPolyp => {
            Fx::from_ratio(36, 100)
        }
        _ => Fx::from_ratio(16, 100),
    };
    radius.mul(frac)
}

fn point_in_arena(x: Fx, y: Fx) -> bool {
    x.abs() <= ARENA_HALF_W && y.abs() <= ARENA_HALF_H
}

fn exit_point_clear(
    x: Fx,
    y: Fx,
    unit_radius: Fx,
    parent_id: u32,
    buildings: &[Building],
    obstacles: &[Obstacle],
    resources: &[ResourceNode],
    map: &MapData,
) -> bool {
    if !point_in_arena(x, y) || !map.is_terrain_walkable_at(x, y) {
        return false;
    }
    for obs in obstacles {
        if Fx::within_dist(x.sub(obs.x), y.sub(obs.y), obs.radius.add(unit_radius)) {
            return false;
        }
    }
    for b in buildings {
        if !b.alive || b.id == parent_id {
            continue;
        }
        if Fx::within_dist(x.sub(b.x), y.sub(b.y), b.radius.add(unit_radius)) {
            return false;
        }
    }
    for node in resources {
        if node.amount <= 0 {
            continue;
        }
        if Fx::within_dist(x.sub(node.x), y.sub(node.y), node.radius.add(unit_radius)) {
            return false;
        }
    }
    true
}

/// Choose a bay exit. Preferred axis matches the rendered doorway (`+X` west, `-X` east).
/// If that mouth faces a cliff, map edge, or another structure, sweep nearby angles.
pub fn choose_building_exit(
    building: &Building,
    unit_radius: Fx,
    buildings: &[Building],
    obstacles: &[Obstacle],
    resources: &[ResourceNode],
    map: &MapData,
) -> (Fx, Fx, Fx, Fx, i32) {
    let preferred = preferred_exit_angle(building.team);
    let offsets = [0, 512, -512, 1024, -1024, 1536, -1536, 2048];
    let exit_dist = building.radius.add(unit_radius).add(EXIT_MARGIN);
    let spawn_dist = bay_spawn_inset(building.kind, building.radius);
    let mut chosen = preferred;
    for off in offsets {
        let angle = (preferred + off) & Fx::ANGLE_MASK;
        let (sy, cx) = Fx::sin_cos(angle);
        let ex = building.x.add(cx.mul(exit_dist));
        let ey = building.y.add(sy.mul(exit_dist));
        let sx = building.x.add(cx.mul(spawn_dist));
        let syw = building.y.add(sy.mul(spawn_dist));
        if exit_point_clear(
            ex,
            ey,
            unit_radius,
            building.id,
            buildings,
            obstacles,
            resources,
            map,
        ) && map.is_terrain_walkable_at(sx, syw)
        {
            chosen = angle;
            break;
        }
    }
    let (sy, cx) = Fx::sin_cos(chosen);
    let spawn_x = building.x.add(cx.mul(spawn_dist));
    let spawn_y = building.y.add(sy.mul(spawn_dist));
    let exit_x = building.x.add(cx.mul(exit_dist));
    let exit_y = building.y.add(sy.mul(exit_dist));
    (spawn_x, spawn_y, exit_x, exit_y, chosen)
}

fn unit_cleared_parent(unit: &Unit, building: &Building) -> bool {
    let clear_r = building
        .radius
        .add(unit.kind.stats().radius)
        .sub(Fx::from_ratio(6, 100));
    !Fx::within_dist(unit.x.sub(building.x), unit.y.sub(building.y), clear_r)
}

fn following_exit_move(unit: &Unit) -> bool {
    matches!(
        unit.order,
        Order::Move { x, y } if x == unit.exit_target_x && y == unit.exit_target_y
    )
}

fn apply_pending_exit_behavior(units: &mut [Unit], idx: usize, resources: &mut [ResourceNode]) {
    if units[idx].pending_auto_gather && units[idx].kind.is_harvester() {
        let prefer_unclaimed = units[idx].kind == UnitKind::FabricatorDrone
            || units[idx].kind == UnitKind::SporeForager;
        let ux = units[idx].x;
        let uy = units[idx].y;
        let uid = units[idx].id;
        let node_opt = find_nearest_node_by_targets(
            units,
            resources,
            ux,
            uy,
            None,
            Fx::from_int(38),
            0,
            uid,
            None,
        )
        .or_else(|| {
            find_nearest_node_by_targets(
                units,
                resources,
                ux,
                uy,
                None,
                Fx::from_int(38),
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
                Fx::from_int(38),
                prefer_unclaimed,
            )
        })
        .or_else(|| find_nearest_non_depleted_node(resources, ux, uy, None, Fx::ZERO, false));
        if let Some(ni) = node_opt {
            let nid = resources[ni].id;
            assign_harvester_at(units, idx, resources, nid);
        } else {
            units[idx].order = Order::Idle;
        }
        return;
    }
    match units[idx].pending_exit_order {
        Order::Gather { node_id } if units[idx].kind.is_harvester() => {
            if find_node_idx_by_id(resources, node_id)
                .map(|ni| resources[ni].amount > 0)
                .unwrap_or(false)
            {
                assign_harvester_at(units, idx, resources, node_id);
            } else {
                units[idx].order = Order::Idle;
            }
        }
        Order::Idle => {
            units[idx].order = Order::Idle;
        }
        other => {
            units[idx].order = other;
        }
    }
}

/// Advance units that are walking/driving out of a production bay.
pub fn step_building_exits(
    units: &mut [Unit],
    buildings: &[Building],
    resources: &mut [ResourceNode],
) {
    let n = units.len();
    for i in 0..n {
        if !units[i].alive || !units[i].is_exiting_building() {
            continue;
        }
        if units[i].exit_ticks_left > 0 {
            units[i].exit_ticks_left -= 1;
        }
        let parent_id = units[i].exiting_building_id.unwrap();
        let parent = find_building_idx_by_id(buildings, parent_id).and_then(|bi| {
            if buildings[bi].alive {
                Some(&buildings[bi])
            } else {
                None
            }
        });
        let reached = Fx::within_dist(
            units[i].exit_target_x.sub(units[i].x),
            units[i].exit_target_y.sub(units[i].y),
            Fx::from_ratio(28, 100),
        );
        let cleared = parent
            .map(|b| unit_cleared_parent(&units[i], b))
            .unwrap_or(true);
        let timed_out = units[i].exit_ticks_left == 0;
        if !(cleared || reached || timed_out || parent.is_none()) {
            continue;
        }
        let resume = following_exit_move(&units[i]);
        units[i].exiting_building_id = None;
        units[i].exit_ticks_left = 0;
        if resume {
            if !units[i].order_queue.is_empty() {
                units[i].order = units[i].order_queue.remove(0);
                units[i].pending_exit_order = Order::Idle;
                units[i].pending_auto_gather = false;
            } else {
                apply_pending_exit_behavior(units, i, resources);
                units[i].pending_exit_order = Order::Idle;
                units[i].pending_auto_gather = false;
            }
        } else {
            units[i].pending_exit_order = Order::Idle;
            units[i].pending_auto_gather = false;
        }
    }
}

pub fn step_economy(
    tick: u32,
    units: &mut Vec<Unit>,
    resources: &mut [ResourceNode],
    buildings: &mut Vec<Building>,
    zones: &mut Vec<GroundZone>,
    mesh_links: &mut Vec<MeshLink>,
    economies: &mut [TeamEconomy],
    next_unit_id: &mut u32,
    _next_building_id: &mut u32,
    intents: &mut Vec<MoveIntent>,
    events: &mut Vec<SimEvent>,
    map: &MapData,
    obstacles: &[Obstacle],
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

        let ni = match resolve_harvest_slot(tick, units, i, resources) {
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
    let mut trained_spawns: Vec<(
        u8,
        UnitKind,
        Fx,
        Fx,
        i32,
        u32,
        Fx,
        Fx,
        Option<(bool, Fx, Fx, Option<u32>)>,
    )> = Vec::new();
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
                            let unit_radius = kind.stats().radius;
                            let producer = buildings[bi].clone();
                            let (sx, sy, exit_x, exit_y, facing) = choose_building_exit(
                                &producer,
                                unit_radius,
                                buildings,
                                obstacles,
                                resources,
                                map,
                            );
                            let building_id = buildings[bi].id;
                            let rally = Some((
                                buildings[bi].rally_set,
                                buildings[bi].rally_x,
                                buildings[bi].rally_y,
                                buildings[bi].rally_node_id,
                            ));
                            trained_spawns.push((
                                team,
                                kind,
                                sx,
                                sy,
                                facing,
                                building_id,
                                exit_x,
                                exit_y,
                                rally,
                            ));
                        }
                    } else {
                        buildings[bi].train_ticks_left -= 1;
                    }
                }
            }
        }
    }

    // 4. Spawn newly trained units inside the bay; rally / gather waits until they emerge.
    for (team, kind, sx, sy, facing, building_id, exit_x, exit_y, rally) in trained_spawns {
        let sz = terrain_height(sx, sy);
        let id = *next_unit_id;
        *next_unit_id = next_unit_id.wrapping_add(1);
        let mut u = Unit::new(id, team, kind, sx, sy, sz, facing);
        u.exiting_building_id = Some(building_id);
        u.exit_target_x = exit_x;
        u.exit_target_y = exit_y;
        u.exit_ticks_left = BUILDING_EXIT_TIMEOUT_TICKS;
        u.order = Order::Move {
            x: exit_x,
            y: exit_y,
        };
        let mut rallied = false;
        if let Some((rally_set, rx, ry, rally_node)) = rally {
            if kind.is_harvester() {
                if let Some(nid) = rally_node {
                    if find_node_idx_by_id(resources, nid)
                        .map(|ni| resources[ni].amount > 0)
                        .unwrap_or(false)
                    {
                        u.pending_exit_order = Order::Gather { node_id: nid };
                        rallied = true;
                    }
                }
            }
            if !rallied && rally_set {
                u.pending_exit_order = Order::Move { x: rx, y: ry };
                rallied = true;
            }
        }
        if !rallied && kind.is_harvester() {
            u.pending_auto_gather = true;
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
