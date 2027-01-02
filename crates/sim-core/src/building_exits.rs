use crate::economy::{
    assign_harvester_at, find_building_idx_by_id, find_nearest_node_by_targets,
    find_nearest_non_depleted_node, find_node_idx_by_id, EXIT_MARGIN,
};
use crate::fixed::Fx;
use crate::map::MapData;
use crate::types::{
    Building, BuildingKind, Obstacle, Order, ResourceNode, Unit, UnitKind, ARENA_HALF_H,
    ARENA_HALF_W,
};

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
        BuildingKind::DropArmory => Fx::from_ratio(161, 100),
        BuildingKind::GestationPolyp => Fx::from_ratio(36, 100),
        BuildingKind::StriderGantry => Fx::ZERO,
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
    let mut exit_dist = building.radius.add(unit_radius).add(EXIT_MARGIN);
    if building.kind == BuildingKind::DropArmory {
        let stair_exit = bay_spawn_inset(building.kind, building.radius)
            .add(unit_radius)
            .add(EXIT_MARGIN);
        if stair_exit.0 > exit_dist.0 {
            exit_dist = stair_exit;
        }
    }

    // Strider Gantry support towers block +/-X (angles 0 / 2048). Units spawn centered
    // on the bay pad facing the gantry axis and rotate out either adjacent open side (+/-Y)
    // chosen from the rally point.
    if building.kind == BuildingKind::StriderGantry {
        let primary = if building.rally_set {
            if building.rally_y >= building.y {
                1024
            } else {
                3072
            }
        } else if building.y > Fx::ZERO {
            3072
        } else {
            1024
        };
        let secondary = if primary == 1024 { 3072 } else { 1024 };
        let candidates = [
            primary,
            secondary,
            (primary + 256) & Fx::ANGLE_MASK,
            (primary - 256) & Fx::ANGLE_MASK,
            (secondary + 256) & Fx::ANGLE_MASK,
            (secondary - 256) & Fx::ANGLE_MASK,
        ];
        let mut chosen = primary;
        for angle in candidates {
            let (sy, cx) = Fx::sin_cos(angle);
            let ex = building.x.add(cx.mul(exit_dist));
            let ey = building.y.add(sy.mul(exit_dist));
            if exit_point_clear(
                ex,
                ey,
                unit_radius,
                building.id,
                buildings,
                obstacles,
                resources,
                map,
            ) {
                chosen = angle;
                break;
            }
        }
        let (sy, cx) = Fx::sin_cos(chosen);
        let exit_x = building.x.add(cx.mul(exit_dist));
        let exit_y = building.y.add(sy.mul(exit_dist));
        return (
            building.x,
            building.y,
            exit_x,
            exit_y,
            preferred_exit_angle(building.team),
        );
    }

    // Gestation Polyp units squeeze out the fanged mouth doorway near the bottom-right
    // of the model (local +0.36 X, +0.45 Y, facing ~(0.364, 0.931) = 781 for team 0).
    if building.kind == BuildingKind::GestationPolyp {
        let maw_angle = if building.team == 0 { 781 } else { 2829 };
        let sign = if building.team == 0 {
            Fx::ONE
        } else {
            Fx::ONE.neg()
        };
        let maw_x = building
            .x
            .add(building.radius.mul(Fx::from_ratio(45, 100)).mul(sign));
        let maw_y = building
            .y
            .add(building.radius.mul(Fx::from_ratio(67, 100)).mul(sign));
        let offsets = [0, 256, -256, 512, -512, 1024, -1024, 1536, -1536, 2048];
        let mut chosen = maw_angle;
        for off in offsets {
            let angle = (maw_angle + off) & Fx::ANGLE_MASK;
            let (sy, cx) = Fx::sin_cos(angle);
            let ex = building.x.add(cx.mul(exit_dist));
            let ey = building.y.add(sy.mul(exit_dist));
            if exit_point_clear(
                ex,
                ey,
                unit_radius,
                building.id,
                buildings,
                obstacles,
                resources,
                map,
            ) {
                chosen = angle;
                break;
            }
        }
        let (sy, cx) = Fx::sin_cos(chosen);
        let spawn_dist = bay_spawn_inset(building.kind, building.radius);
        let (spawn_x, spawn_y) = if map.is_terrain_walkable_at(maw_x, maw_y) {
            (maw_x, maw_y)
        } else {
            (
                building.x.add(cx.mul(spawn_dist)),
                building.y.add(sy.mul(spawn_dist)),
            )
        };
        let exit_x = building.x.add(cx.mul(exit_dist));
        let exit_y = building.y.add(sy.mul(exit_dist));
        return (spawn_x, spawn_y, exit_x, exit_y, chosen);
    }

    let preferred = preferred_exit_angle(building.team);
    let offsets = [0, 512, -512, 1024, -1024, 1536, -1536, 2048];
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
    let mut spawn_y = building.y.add(sy.mul(spawn_dist));
    let exit_x = building.x.add(cx.mul(exit_dist));
    let mut exit_y = building.y.add(sy.mul(exit_dist));
    // Drop Armory doorway sits slightly off the building centerline (GLB z = -0.10).
    // Team 1 is mirrored, so the lateral shift flips with facing.
    if building.kind == BuildingKind::DropArmory && chosen == preferred {
        let door_lat = building.radius.mul(Fx::from_ratio(10, 100));
        let lat = if building.team == 0 {
            Fx::ZERO.sub(door_lat)
        } else {
            door_lat
        };
        spawn_y = spawn_y.add(lat);
        exit_y = exit_y.add(lat);
    }
    (spawn_x, spawn_y, exit_x, exit_y, chosen)
}

/// Choose a clear point just outside a newly placed building footprint for a unit
/// standing inside it to walk out to.
pub(crate) fn choose_displacement_exit(
    unit_x: Fx,
    unit_y: Fx,
    unit_id: u32,
    unit_radius: Fx,
    building: &Building,
    buildings: &[Building],
    obstacles: &[Obstacle],
    resources: &[ResourceNode],
    map: &MapData,
) -> (Fx, Fx) {
    let dx = unit_x.sub(building.x);
    let dy = unit_y.sub(building.y);
    let base_angle = if dx.0.abs() > 4 || dy.0.abs() > 4 {
        Fx::angle_from_vec(dx, dy)
    } else {
        ((unit_id as i32).wrapping_mul(512)) & Fx::ANGLE_MASK
    };
    let base_dist = building.radius.add(unit_radius).add(Fx::from_ratio(45, 100));
    const ANGLE_OFFSETS: [i32; 16] = [
        0, 256, -256, 512, -512, 768, -768, 1024, -1024, 1280, -1280, 1536, -1536, 1792, -1792,
        2048,
    ];
    for dist in [base_dist, base_dist.add(Fx::from_ratio(80, 100))] {
        for offset in ANGLE_OFFSETS {
            let ang = (base_angle + offset) & Fx::ANGLE_MASK;
            let (sy, cx_dir) = Fx::sin_cos(ang);
            let cx = building.x.add(cx_dir.mul(dist));
            let cy = building.y.add(sy.mul(dist));
            if exit_point_clear(
                cx,
                cy,
                unit_radius,
                building.id,
                buildings,
                obstacles,
                resources,
                map,
            ) {
                return (cx, cy);
            }
        }
    }
    let lim_x = ARENA_HALF_W.sub(unit_radius);
    let lim_y = ARENA_HALF_H.sub(unit_radius);
    let (sy, cx_dir) = Fx::sin_cos(base_angle);
    let fx = building
        .x
        .add(cx_dir.mul(base_dist))
        .clamp(lim_x.neg(), lim_x);
    let fy = building
        .y
        .add(sy.mul(base_dist))
        .clamp(lim_y.neg(), lim_y);
    (fx, fy)
}

fn unit_cleared_parent(unit: &Unit, building: &Building) -> bool {
    let unit_r = unit.kind.stats().radius;
    // Drop Armory stairs extend past the body radius, so emergence ends at the stair lip.
    let parent_r = if building.kind == BuildingKind::DropArmory {
        bay_spawn_inset(building.kind, building.radius)
    } else {
        building.radius
    };
    let clear_r = parent_r.add(unit_r).sub(Fx::from_ratio(6, 100));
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
        if units[i].exit_wait_ticks > 0 {
            units[i].exit_wait_ticks -= 1;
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
            if !matches!(units[i].pending_exit_order, Order::Idle) || units[i].pending_auto_gather {
                apply_pending_exit_behavior(units, i, resources);
                units[i].pending_exit_order = Order::Idle;
                units[i].pending_auto_gather = false;
            } else if !units[i].order_queue.is_empty() {
                units[i].order = units[i].order_queue.remove(0);
                units[i].pending_exit_order = Order::Idle;
                units[i].pending_auto_gather = false;
            } else {
                units[i].order = Order::Idle;
                units[i].leash_x = units[i].x;
                units[i].leash_y = units[i].y;
            }
        } else {
            units[i].pending_exit_order = Order::Idle;
            units[i].pending_auto_gather = false;
        }
    }
}
