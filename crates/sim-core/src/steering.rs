use crate::fixed::Fx;
use crate::spatial::SpatialGrid;
use crate::terrain::{resolve_cliff_collision, terrain_height};
use crate::types::{
    ARENA_HALF_H, ARENA_HALF_W, AttackPhase, Building, DT, Obstacle, Order, TeamEconomy,
    TuningParams, Unit,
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

/// Update unit velocity, facing, soft boid separation, obstacle & cliff collision, and 2.5D terrain elevation `z`.
pub fn step_movement(
    units: &mut [Unit],
    intents: &[MoveIntent],
    grid: &SpatialGrid,
    obstacles: &[Obstacle],
    buildings: &[Building],
    economies: &[TeamEconomy; 2],
    tuning: &TuningParams,
    scratch_neighbors: &mut Vec<usize>,
) {
    let n = units.len();
    let mut sep_x = vec![Fx::ZERO; n];
    let mut sep_y = vec![Fx::ZERO; n];

    let sep_query_radius = Fx::from_ratio(24, 10);

    for i in 0..n {
        if !units[i].alive {
            continue;
        }
        let ux = units[i].x;
        let uy = units[i].y;
        let ur = units[i].kind.stats().radius;
        let u_moving = intents[i].active;
        let u_hold = matches!(units[i].order, Order::HoldPosition);

        grid.query_radius(ux, uy, sep_query_radius, scratch_neighbors);

        let mut acc_sx = Fx::ZERO;
        let mut acc_sy = Fx::ZERO;

        for &j in scratch_neighbors.iter() {
            if i == j || !units[j].alive {
                continue;
            }
            let dx = ux.sub(units[j].x);
            let dy = uy.sub(units[j].y);
            let min_dist = ur.add(units[j].kind.stats().radius);
            let soft_dist = min_dist.add(Fx::from_ratio(10, 100));

            if !Fx::within_dist(dx, dy, soft_dist) {
                continue;
            }

            let dist = Fx::len(dx, dy);
            let (nx, ny) = if dist.0 <= 4 {
                if i < j {
                    (Fx::ONE, Fx::ZERO)
                } else {
                    (Fx::ONE.neg(), Fx::ZERO)
                }
            } else {
                (dx.div(dist), dy.div(dist))
            };

            let overlap = soft_dist.sub(dist);
            let other_moving = intents[j].active;
            let other_hold = matches!(units[j].order, Order::HoldPosition);

            let weight = if u_hold && !other_hold {
                Fx::from_ratio(3, 10)
            } else if !u_moving && other_moving && units[i].team == units[j].team {
                Fx::from_ratio(16, 10)
            } else if u_moving && !other_moving && units[i].team == units[j].team {
                Fx::from_ratio(7, 10)
            } else if u_moving && other_moving && units[i].team == units[j].team {
                Fx::from_ratio(55, 100)
            } else {
                Fx::ONE
            };

            let push = overlap.mul(weight).mul(Fx::from_int(7));
            acc_sx = acc_sx.add(nx.mul(push));
            acc_sy = acc_sy.add(ny.mul(push));
        }

        sep_x[i] = acc_sx.mul(tuning.separation_strength);
        sep_y[i] = acc_sy.mul(tuning.separation_strength);
    }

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
        let overdrive = economies[u.team as usize].overdrive_level;
        let scaled_speed = u
            .effective_speed_with_overdrive(overdrive)
            .mul(tuning.move_speed_scale);

        let (desired_vx, desired_vy) = if intents[i].active && !locked_in_attack {
            (intents[i].dir_x.mul(scaled_speed), intents[i].dir_y.mul(scaled_speed))
        } else {
            (Fx::ZERO, Fx::ZERO)
        };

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

        if intents[i].active && !locked_in_attack && (desired_vx.0 != 0 || desired_vy.0 != 0) {
            let target_angle = Fx::angle_from_vec(desired_vx, desired_vy);
            let diff = Fx::angle_diff(u.facing, target_angle);
            let step = diff.clamp(-stats.turn_per_tick, stats.turn_per_tick);
            u.facing = (u.facing + step) & Fx::ANGLE_MASK;
        }

        let mut total_vx = u.vx.add(sep_x[i]);
        let mut total_vy = u.vy.add(sep_y[i]);

        let max_total_spd = scaled_speed.mul(Fx::from_ratio(16, 10));
        let cur_spd = Fx::len(total_vx, total_vy);
        if cur_spd > max_total_spd && cur_spd.0 > 0 {
            total_vx = total_vx.mul(max_total_spd).div(cur_spd);
            total_vy = total_vy.mul(max_total_spd).div(cur_spd);
        }

        // Obstacle avoidance tangential steering nudge
        if intents[i].active && !locked_in_attack {
            for obs in obstacles {
                let dx = u.x.sub(obs.x);
                let dy = u.y.sub(obs.y);
                let avoid_r = obs.radius.add(stats.radius).add(Fx::from_ratio(9, 10));
                if Fx::within_dist(dx, dy, avoid_r) {
                    let dist = Fx::len(dx, dy).max(Fx::from_ratio(1, 10));
                    let nx = dx.div(dist);
                    let ny = dy.div(dist);
                    let t1x = ny.neg();
                    let t1y = nx;
                    let dot = t1x.mul(intents[i].dir_x).add(t1y.mul(intents[i].dir_y));
                    let (tx, ty) = if dot.0 >= 0 {
                        (t1x, t1y)
                    } else {
                        (ny, nx.neg())
                    };
                    let slide = scaled_speed.mul(Fx::from_ratio(65, 100));
                    total_vx = total_vx.add(tx.mul(slide));
                    total_vy = total_vy.add(ty.mul(slide));
                }
            }
        }

        let mut nx = u.x.add(total_vx.mul(DT));
        let mut ny = u.y.add(total_vy.mul(DT));

        // Obstacle & building collision
        for obs in obstacles {
            let dx = nx.sub(obs.x);
            let dy = ny.sub(obs.y);
            let min_r = obs.radius.add(stats.radius);
            if Fx::within_dist(dx, dy, min_r) {
                let d = Fx::len(dx, dy);
                if d.0 <= 2 {
                    nx = obs.x.add(min_r);
                } else {
                    let push = min_r.sub(d);
                    nx = nx.add(dx.mul(push).div(d));
                    ny = ny.add(dy.mul(push).div(d));
                }
            }
        }
        for b in buildings {
            if !b.alive {
                continue;
            }
            let dx = nx.sub(b.x);
            let dy = ny.sub(b.y);
            let min_r = b.radius.add(stats.radius);
            if Fx::within_dist(dx, dy, min_r) {
                let d = Fx::len(dx, dy);
                if d.0 <= 2 {
                    nx = b.x.add(min_r);
                } else {
                    let push = min_r.sub(d);
                    nx = nx.add(dx.mul(push).div(d));
                    ny = ny.add(dy.mul(push).div(d));
                }
            }
        }

        // Cliff wall collision for ground-bound units (hover units & pouncing Nyx fly cleanly over cliffs)
        if !u.kind.hovers() && u.pounce_ticks == 0 {
            let (cx, cy) = resolve_cliff_collision(nx, ny, stats.radius);
            nx = cx;
            ny = cy;
        }

        let lim_x = ARENA_HALF_W.sub(stats.radius);
        let lim_y = ARENA_HALF_H.sub(stats.radius);
        u.x = nx.clamp(lim_x.neg(), lim_x);
        u.y = ny.clamp(lim_y.neg(), lim_y);

        // Compute deterministic 2.5D terrain elevation + hover / pounce height
        let ground_z = terrain_height(u.x, u.y);
        u.z = if u.pounce_ticks > 0 {
            // Smooth parabolic leap arc up to +2.4 above terrain
            let p = u.pounce_ticks as i32; // 1..=14
            let arc_norm = Fx::from_ratio(p * (15 - p), 56); // peaks ~1.0 at mid-air
            ground_z.add(arc_norm.mul(Fx::from_ratio(22, 10)))
        } else if u.kind.hovers() {
            ground_z.add(Fx::from_ratio(45, 100))
        } else {
            ground_z
        };

        if total_vx.abs().0 > 200 || total_vy.abs().0 > 200 {
            u.anim_phase = u.anim_phase.wrapping_add(1);
        }
    }

    // Gentle inter-unit core separation pass
    for i in 0..n {
        if !units[i].alive {
            continue;
        }
        let ux = units[i].x;
        let uy = units[i].y;
        let ur = units[i].kind.stats().radius;
        grid.query_radius(ux, uy, Fx::from_int(2), scratch_neighbors);
        let mut corr_x = Fx::ZERO;
        let mut corr_y = Fx::ZERO;
        for &j in scratch_neighbors.iter() {
            if i == j || !units[j].alive {
                continue;
            }
            let dx = ux.sub(units[j].x);
            let dy = uy.sub(units[j].y);
            let min_r = ur.add(units[j].kind.stats().radius).mul(Fx::from_ratio(82, 100));
            if Fx::within_dist(dx, dy, min_r) {
                let d = Fx::len(dx, dy);
                let overlap = min_r.sub(d);
                if d.0 <= 2 {
                    let sign = if i < j { Fx::ONE } else { Fx::ONE.neg() };
                    corr_x = corr_x.add(sign.mul(Fx::from_ratio(5, 100)));
                } else {
                    let half_overlap = overlap.mul(Fx::from_ratio(35, 100));
                    corr_x = corr_x.add(dx.mul(half_overlap).div(d));
                    corr_y = corr_y.add(dy.mul(half_overlap).div(d));
                }
            }
        }
        let lim_x = ARENA_HALF_W.sub(ur);
        let lim_y = ARENA_HALF_H.sub(ur);
        let mut nx = units[i].x.add(corr_x).clamp(lim_x.neg(), lim_x);
        let mut ny = units[i].y.add(corr_y).clamp(lim_y.neg(), lim_y);
        if !units[i].kind.hovers() && units[i].pounce_ticks == 0 {
            (nx, ny) = resolve_cliff_collision(nx, ny, ur);
        }
        units[i].x = nx;
        units[i].y = ny;
    }
}
