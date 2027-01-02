use crate::fixed::Fx;
use crate::map::MapData;
use crate::pathfinding::FlowFieldCache;
use crate::spatial::SpatialGrid;
use crate::terrain::{resolve_cliff_collision, slide_tangential, terrain_height};
use crate::types::{
    AttackPhase, Building, BuildingKind, Obstacle, Order, ResourceNode, TeamEconomy, TuningParams,
    Unit, ARENA_HALF_H, ARENA_HALF_W, DT,
};

#[derive(Copy, Clone)]
pub struct MoveIntent {
    pub active: bool,
    pub dir_x: Fx,
    pub dir_y: Fx,
    pub target_x: Fx,
    pub target_y: Fx,
    pub is_attacking_move: bool,
}

const PBD_ITERS: usize = 3;

fn inv_mass(unit: &Unit, intent: &MoveIntent) -> Fx {
    if matches!(unit.order, Order::HoldPosition) {
        Fx::from_ratio(1, 10)
    } else if intent.active {
        // Moving / ramp-climbing units keep their lane; idle allies yield.
        Fx::from_ratio(28, 100)
    } else {
        Fx::ONE
    }
}

fn push_out_of_circle(
    nx: Fx,
    ny: Fx,
    prev_x: Fx,
    prev_y: Fx,
    cx: Fx,
    cy: Fx,
    min_r: Fx,
) -> (Fx, Fx) {
    let dx = nx.sub(cx);
    let dy = ny.sub(cy);
    if !Fx::within_dist(dx, dy, min_r) {
        return (nx, ny);
    }
    let d = Fx::len(dx, dy);
    let (rx, ry) = if d.0 <= 2 {
        (cx.add(min_r), cy)
    } else {
        let push = min_r.sub(d);
        (nx.add(dx.mul(push).div(d)), ny.add(dy.mul(push).div(d)))
    };
    slide_tangential(prev_x, prev_y, nx, ny, rx, ry)
}

fn push_out_of_gantry_supports(
    nx: Fx,
    ny: Fx,
    prev_x: Fx,
    prev_y: Fx,
    b: &Building,
    radius: Fx,
) -> (Fx, Fx) {
    let support_off = b.radius.mul(Fx::from_ratio(76, 100));
    let support_r = b.radius.mul(Fx::from_ratio(22, 100));
    let min_r = support_r.add(radius);
    let (sx, sy) = push_out_of_circle(nx, ny, prev_x, prev_y, b.x.sub(support_off), b.y, min_r);
    push_out_of_circle(sx, sy, prev_x, prev_y, b.x.add(support_off), b.y, min_r)
}

fn push_out_of_gantry_supports_hard(nx: Fx, ny: Fx, b: &Building, radius: Fx) -> (Fx, Fx) {
    let support_off = b.radius.mul(Fx::from_ratio(76, 100));
    let support_r = b.radius.mul(Fx::from_ratio(22, 100));
    let min_r = support_r.add(radius);
    let (sx, sy) = push_out_of_circle_hard(nx, ny, b.x.sub(support_off), b.y, min_r);
    push_out_of_circle_hard(sx, sy, b.x.add(support_off), b.y, min_r)
}

fn resolve_static_contacts(
    x: Fx,
    y: Fx,
    prev_x: Fx,
    prev_y: Fx,
    radius: Fx,
    hovers: bool,
    pouncing: bool,
    map: &MapData,
    pathfinder: &mut FlowFieldCache,
    obstacles: &[Obstacle],
    buildings: &[Building],
    resources: &[ResourceNode],
    ignore_building_id: Option<u32>,
) -> (Fx, Fx) {
    let mut nx = x;
    let mut ny = y;

    for obs in obstacles {
        let (sx, sy) =
            push_out_of_circle(nx, ny, prev_x, prev_y, obs.x, obs.y, obs.radius.add(radius));
        nx = sx;
        ny = sy;
    }
    for b in buildings {
        if !b.alive {
            continue;
        }
        if ignore_building_id == Some(b.id) {
            if b.kind == BuildingKind::StriderGantry {
                let (sx, sy) = push_out_of_gantry_supports(nx, ny, prev_x, prev_y, b, radius);
                nx = sx;
                ny = sy;
            }
            continue;
        }
        let (sx, sy) = push_out_of_circle(nx, ny, prev_x, prev_y, b.x, b.y, b.radius.add(radius));
        nx = sx;
        ny = sy;
    }
    // Live mineral / gas / crystal footprints are hard solids at the rendered
    // mound radius. Depleted nodes drop out so units can cross the cleared pad.
    for node in resources {
        if node.amount <= 0 {
            continue;
        }
        let (sx, sy) = push_out_of_circle(
            nx,
            ny,
            prev_x,
            prev_y,
            node.x,
            node.y,
            node.radius.add(radius),
        );
        nx = sx;
        ny = sy;
    }

    let inside_exit_parent = ignore_building_id
        .and_then(|id| buildings.iter().find(|b| b.alive && b.id == id))
        .map(|b| Fx::within_dist(nx.sub(b.x), ny.sub(b.y), b.radius.add(radius)))
        .unwrap_or(false);

    if !hovers && !pouncing {
        if map.custom_terrain {
            if inside_exit_parent {
                // Building stamps would otherwise eject a unit that is still in the bay.
                if !map.is_terrain_walkable_at(nx, ny) {
                    nx = prev_x;
                    ny = prev_y;
                }
            } else {
                let (rx, ry) = pathfinder.resolve_world_collision(map, nx, ny, radius);
                let (sx, sy) = slide_tangential(prev_x, prev_y, nx, ny, rx, ry);
                let (rx2, ry2) = pathfinder.resolve_world_collision(map, sx, sy, radius);
                nx = rx2;
                ny = ry2;
            }
        } else if map.props_provide_deck(nx, ny) {
            // 2D nav cannot represent a raised deck over a chasm, so a walkable
            // bridge deck overrides analytic Sector 09 cliff collision.
        } else {
            let (rx, ry) = resolve_cliff_collision(nx, ny, radius);
            let (sx, sy) = slide_tangential(prev_x, prev_y, nx, ny, rx, ry);
            let (rx2, ry2) = resolve_cliff_collision(sx, sy, radius);
            nx = rx2;
            ny = ry2;
        }
    }

    if !pouncing {
        let (px, py) = map.resolve_prop_collision(nx, ny, radius);
        nx = px;
        ny = py;
    }

    // Sequential slides can shove a unit from one solid into another. Finish
    // with hard radial push-outs so the resolved pose sits outside every live
    // resource, building, and obstacle, exiting early once clean.
    for _ in 0..4 {
        let before_x = nx;
        let before_y = ny;
        for obs in obstacles {
            (nx, ny) = push_out_of_circle_hard(nx, ny, obs.x, obs.y, obs.radius.add(radius));
        }
        for b in buildings {
            if !b.alive {
                continue;
            }
            if ignore_building_id == Some(b.id) {
                if b.kind == BuildingKind::StriderGantry {
                    (nx, ny) = push_out_of_gantry_supports_hard(nx, ny, b, radius);
                }
                continue;
            }
            (nx, ny) = push_out_of_circle_hard(nx, ny, b.x, b.y, b.radius.add(radius));
        }
        for node in resources {
            if node.amount <= 0 {
                continue;
            }
            (nx, ny) = push_out_of_circle_hard(nx, ny, node.x, node.y, node.radius.add(radius));
        }
        if nx == before_x && ny == before_y {
            break;
        }
    }

    let lim_x = ARENA_HALF_W.sub(radius);
    let lim_y = ARENA_HALF_H.sub(radius);
    nx = nx.clamp(lim_x.neg(), lim_x);
    ny = ny.clamp(lim_y.neg(), lim_y);
    (nx, ny)
}

fn push_out_of_circle_hard(nx: Fx, ny: Fx, cx: Fx, cy: Fx, min_r: Fx) -> (Fx, Fx) {
    let dx = nx.sub(cx);
    let dy = ny.sub(cy);
    if !Fx::within_dist(dx, dy, min_r) {
        return (nx, ny);
    }
    let d = Fx::len(dx, dy);
    if d.0 <= 2 {
        (cx.add(min_r), cy)
    } else {
        let push = min_r.sub(d);
        (nx.add(dx.mul(push).div(d)), ny.add(dy.mul(push).div(d)))
    }
}

/// Integrate desired velocity, then run a deterministic PBD crowd solve with
/// priority pushing, tangent sliding, and stuck recovery.
pub fn step_movement(
    units: &mut [Unit],
    intents: &[MoveIntent],
    grid: &mut SpatialGrid,
    obstacles: &[Obstacle],
    buildings: &[Building],
    resources: &[ResourceNode],
    economies: &[TeamEconomy],
    tuning: &TuningParams,
    scratch_neighbors: &mut Vec<usize>,
    dirty: &mut Vec<bool>,
    map: &MapData,
    pathfinder: &mut FlowFieldCache,
) {
    let n = units.len();

    for i in 0..n {
        let u = &mut units[i];
        if !u.alive {
            continue;
        }

        u.prev_x = u.x;
        u.prev_y = u.y;
        u.prev_z = u.z;

        let stats = u.kind.stats();
        let locked_in_attack = !matches!(u.attack_phase, AttackPhase::Ready);
        let waiting_in_bay = u.is_exiting_building() && u.exit_wait_ticks > 0;
        let overdrive = economies[u.team as usize].overdrive_level;
        let scaled_speed = u
            .effective_speed_with_overdrive(overdrive)
            .mul(tuning.move_speed_scale);

        let (mut desired_vx, mut desired_vy) = if intents[i].active && !locked_in_attack {
            (
                intents[i].dir_x.mul(scaled_speed),
                intents[i].dir_y.mul(scaled_speed),
            )
        } else {
            (Fx::ZERO, Fx::ZERO)
        };

        if intents[i].active && !locked_in_attack && (desired_vx.0 != 0 || desired_vy.0 != 0) {
            let target_angle = Fx::angle_from_vec(desired_vx, desired_vy);
            let diff = Fx::angle_diff(u.facing, target_angle);
            let spawn_turn_hold = u.is_exiting_building()
                && u.exit_ticks_left == crate::economy::BUILDING_EXIT_TIMEOUT_TICKS
                && diff.abs() > 16;
            if !spawn_turn_hold {
                let turn_rate = if u.is_exiting_building() {
                    stats.turn_per_tick.min(110)
                } else {
                    stats.turn_per_tick
                };
                let step = diff.clamp(-turn_rate, turn_rate);
                u.facing = (u.facing + step) & Fx::ANGLE_MASK;
            }
            let remaining_diff = Fx::angle_diff(u.facing, target_angle);
            // While exiting a production bay (e.g. Strider Gantry or Singularity Forge), wait or turn in place before moving out.
            if u.is_exiting_building()
                && (waiting_in_bay || spawn_turn_hold || remaining_diff.abs() > 512)
            {
                desired_vx = Fx::ZERO;
                desired_vy = Fx::ZERO;
            }
        }

        let accel_ticks = stats.accel_ticks.max(1);
        let base_alpha = Fx::from_ratio(1, accel_ticks).mul(tuning.accel_scale);
        let alpha = base_alpha.clamp(Fx::from_ratio(8, 100), Fx::ONE);

        if desired_vx.0 == 0 && desired_vy.0 == 0 {
            let stop_alpha = alpha.mul(Fx::from_ratio(3, 2)).min(Fx::ONE);
            u.vx = u.vx.add(desired_vx.sub(u.vx).mul(stop_alpha));
            u.vy = u.vy.add(desired_vy.sub(u.vy).mul(stop_alpha));
            if u.vx.abs().0 < 16 && u.vy.abs().0 < 16 {
                u.vx = Fx::ZERO;
                u.vy = Fx::ZERO;
            }
        } else {
            u.vx = u.vx.add(desired_vx.sub(u.vx).mul(alpha));
            u.vy = u.vy.add(desired_vy.sub(u.vy).mul(alpha));
        }

        let mut total_vx = u.vx;
        let mut total_vy = u.vy;

        // Mild obstacle look-ahead so the PBD solve starts from a sliding trajectory.
        if intents[i].active && !locked_in_attack && !waiting_in_bay {
            let apply_slide = |tvx: &mut Fx, tvy: &mut Fx, cx: Fx, cy: Fx, cr: Fx| {
                let dx = u.x.sub(cx);
                let dy = u.y.sub(cy);
                let avoid_r = cr.add(stats.radius).add(Fx::from_ratio(9, 10));
                if !Fx::within_dist(dx, dy, avoid_r) {
                    return;
                }
                let dist = Fx::len(dx, dy).max(Fx::from_ratio(1, 10));
                let nx = dx.div(dist);
                let ny = dy.div(dist);
                let t1x = ny.neg();
                let dot = t1x.mul(intents[i].dir_x).add(nx.mul(intents[i].dir_y));
                let (tx, ty) = if dot.0 >= 0 { (t1x, nx) } else { (ny, nx.neg()) };
                let slide = scaled_speed.mul(Fx::from_ratio(45, 100));
                *tvx = tvx.add(tx.mul(slide));
                *tvy = tvy.add(ty.mul(slide));
            };
            for obs in obstacles {
                apply_slide(&mut total_vx, &mut total_vy, obs.x, obs.y, obs.radius);
            }
            for node in resources {
                if node.amount > 0 {
                    apply_slide(&mut total_vx, &mut total_vy, node.x, node.y, node.radius);
                }
            }
        }

        let max_total_spd = scaled_speed.mul(Fx::from_ratio(16, 10));
        let cur_spd = Fx::len(total_vx, total_vy);
        if cur_spd > max_total_spd && cur_spd.0 > 0 {
            total_vx = total_vx.mul(max_total_spd).div(cur_spd);
            total_vy = total_vy.mul(max_total_spd).div(cur_spd);
        }

        u.x = u.x.add(total_vx.mul(DT));
        u.y = u.y.add(total_vy.mul(DT));
        u.vx = total_vx;
        u.vy = total_vy;
    }

    // Position-based crowd solve. Pair order is canonical (i < j) so the
    // result stays bit-identical across native and WASM.
    // `dirty` tracks units that actually moved or were pushed so stationary units
    // skip redundant 15× static obstacle/building/resource scans.
    dirty.resize(n, false);
    dirty.fill(false);
    for i in 0..n {
        if units[i].alive && (units[i].x != units[i].prev_x || units[i].y != units[i].prev_y) {
            dirty[i] = true;
        }
    }

    for iter in 0..PBD_ITERS {
        let mut any_push = false;
        for i in 0..n {
            if !units[i].alive {
                continue;
            }
            let ux = units[i].x;
            let uy = units[i].y;
            let ur = units[i].kind.stats().radius;
            grid.query_radius(ux, uy, Fx::from_ratio(28, 10), scratch_neighbors);
            let wi = inv_mass(&units[i], &intents[i]);

            for &j in scratch_neighbors.iter() {
                if j <= i || !units[j].alive {
                    continue;
                }
                if units[i].kind.can_stack() && units[j].kind.can_stack() {
                    continue;
                }
                let dx = units[i].x.sub(units[j].x);
                let dy = units[i].y.sub(units[j].y);
                let min_dist = ur.add(units[j].kind.stats().radius);
                if !Fx::within_dist(dx, dy, min_dist) {
                    continue;
                }
                let dist = Fx::len(dx, dy);
                let (nx, ny) = if dist.0 <= 4 {
                    (Fx::ONE, Fx::ZERO)
                } else {
                    (dx.div(dist), dy.div(dist))
                };
                let overlap = min_dist.sub(dist).max(Fx::ZERO);
                let wj = inv_mass(&units[j], &intents[j]);
                let wsum = wi.add(wj);
                if wsum.0 <= 0 {
                    continue;
                }
                let ci = overlap.mul(wi).div(wsum);
                let cj = overlap.mul(wj).div(wsum);
                units[i].x = units[i].x.add(nx.mul(ci));
                units[i].y = units[i].y.add(ny.mul(ci));
                units[j].x = units[j].x.sub(nx.mul(cj));
                units[j].y = units[j].y.sub(ny.mul(cj));
                dirty[i] = true;
                dirty[j] = true;
                any_push = true;
            }
        }

        let mut any_static = false;
        for i in 0..n {
            if !units[i].alive || (!dirty[i] && iter > 0) {
                continue;
            }
            if !dirty[i] {
                continue;
            }
            let ox = units[i].x;
            let oy = units[i].y;
            let radius = units[i].kind.stats().radius;
            let hovers = units[i].kind.hovers();
            let pouncing = units[i].pounce_ticks > 0;
            let (nx, ny) = resolve_static_contacts(
                ox,
                oy,
                units[i].prev_x,
                units[i].prev_y,
                radius,
                hovers,
                pouncing,
                map,
                pathfinder,
                obstacles,
                buildings,
                resources,
                units[i].exiting_building_id,
            );
            units[i].x = nx;
            units[i].y = ny;
            if nx != ox || ny != oy {
                any_static = true;
            } else {
                dirty[i] = false;
            }
        }
        if !any_push && !any_static {
            break;
        }
    }

    for i in 0..n {
        let u = &mut units[i];
        if !u.alive {
            continue;
        }
        let stats = u.kind.stats();
        let ground_z = if map.custom_terrain {
            map.terrain_height_at(u.x, u.y)
        } else {
            terrain_height(u.x, u.y)
        };
        u.z = if u.pounce_ticks > 0 {
            let p = u.pounce_ticks as i32;
            let arc_norm = Fx::from_ratio(p * (15 - p), 56);
            ground_z.add(arc_norm.mul(Fx::from_ratio(22, 10)))
        } else if u.kind.hovers() {
            ground_z.add(Fx::from_ratio(45, 100))
        } else {
            ground_z
        };

        if u.vx.abs().0 > 200 || u.vy.abs().0 > 200 {
            u.anim_phase = u.anim_phase.wrapping_add(1);
        }

        if intents[i].active && !(u.is_exiting_building() && u.exit_wait_ticks > 0) {
            let dist = Fx::len(intents[i].target_x.sub(u.x), intents[i].target_y.sub(u.y));
            if dist.add(Fx::from_ratio(12, 100)) < u.progress_dist {
                u.progress_dist = dist;
                u.stuck_ticks = 0;
            } else {
                u.stuck_ticks = u.stuck_ticks.saturating_add(1);
            }
            if u.stuck_ticks > 48 {
                // Orbit the nearest live mineral so a worker wedged on a
                // neighbor's rim can slide around to its assigned node.
                let mut nearest: Option<(Fx, Fx, Fx)> = None;
                let mut nearest_d2 = i64::MAX;
                for node in resources {
                    if node.amount <= 0 {
                        continue;
                    }
                    let dx = u.x.sub(node.x);
                    let dy = u.y.sub(node.y);
                    let reach = node.radius.add(stats.radius).add(Fx::from_ratio(55, 100));
                    if !Fx::within_dist(dx, dy, reach) {
                        continue;
                    }
                    let d2 = Fx::dist_sq_i64(dx, dy);
                    if d2 < nearest_d2 {
                        nearest_d2 = d2;
                        nearest = Some((node.x, node.y, node.radius));
                    }
                }
                if let Some((nx0, ny0, _)) = nearest {
                    let rx = u.x.sub(nx0);
                    let ry = u.y.sub(ny0);
                    let (tx, ty) = Fx::normalize(ry.neg(), rx);
                    let to_tx = intents[i].target_x.sub(u.x);
                    let to_ty = intents[i].target_y.sub(u.y);
                    let (ox, oy) = if tx.mul(to_tx).add(ty.mul(to_ty)).0 >= 0 {
                        (tx, ty)
                    } else {
                        (tx.neg(), ty.neg())
                    };
                    let orbit = Fx::from_ratio(38, 100);
                    u.x = u.x.add(ox.mul(orbit));
                    u.y = u.y.add(oy.mul(orbit));
                }
                // Deterministic unstick: keep the commanded heading and add a
                // small clearance / side step so packed ramp mouths drain.
                let (cx, cy) = pathfinder.clearance_dir(map, u.x, u.y);
                let side = if (u.id & 1) == 0 {
                    Fx::ONE
                } else {
                    Fx::ONE.neg()
                };
                let nudge = Fx::from_ratio(22, 100);
                u.x = u.x.add(intents[i].dir_x.mul(nudge)).add(cx.mul(nudge)).add(
                    intents[i]
                        .dir_y
                        .neg()
                        .mul(side)
                        .mul(Fx::from_ratio(12, 100)),
                );
                u.y =
                    u.y.add(intents[i].dir_y.mul(nudge))
                        .add(cy.mul(nudge))
                        .add(intents[i].dir_x.mul(side).mul(Fx::from_ratio(12, 100)));
                let (rx, ry) = resolve_static_contacts(
                    u.x,
                    u.y,
                    u.prev_x,
                    u.prev_y,
                    stats.radius,
                    u.kind.hovers(),
                    u.pounce_ticks > 0,
                    map,
                    pathfinder,
                    obstacles,
                    buildings,
                    resources,
                    u.exiting_building_id,
                );
                u.x = rx;
                u.y = ry;
                u.stuck_ticks = 12;
            }
        } else {
            u.stuck_ticks = 0;
            u.progress_dist = Fx::from_int(9999);
        }
    }
}
