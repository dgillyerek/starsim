use crate::fixed::Fx;

/// Sector 09 — Orbital Relay Basin deterministic 2.5D terrain heightmap.
/// Playable bounds: x in [-32, 32], y in [-24, 24].
///
/// Layout:
/// - Central sunken relay basin: |x| <= 14.5 -> height 0.0
/// - West & East high-ground plateaus: |x| >= 19.5 -> height 2.4
/// - North ramp: y in [-11.5, -4.5], |x| in [14.5, 19.5] -> linear slope 0.0..2.4
/// - South ramp: y in [4.5, 11.5], |x| in [14.5, 19.5] -> linear slope 0.0..2.4
/// - Cliff ridges: |x| in (14.5, 19.5) outside the two ramp bands.

pub const PLATEAU_HEIGHT: Fx = Fx::from_ratio(24, 10); // 2.4
pub const BASIN_EDGE_X: Fx = Fx::from_ratio(145, 10); // 14.5
pub const PLATEAU_EDGE_X: Fx = Fx::from_ratio(195, 10); // 19.5
pub const RAMP_SPAN_X: Fx = Fx::from_int(5); // 19.5 - 14.5 = 5.0
pub const RAMP_Y_MIN: Fx = Fx::from_ratio(45, 10); // 4.5
pub const RAMP_Y_MAX: Fx = Fx::from_ratio(115, 10); // 11.5

#[inline]
pub fn in_ramp_band(y: Fx) -> bool {
    let ay = y.abs();
    ay >= RAMP_Y_MIN && ay <= RAMP_Y_MAX
}

/// Deterministic height at `(x, y)` matching `sector09.glb` geometry identically.
pub fn terrain_height(x: Fx, y: Fx) -> Fx {
    let ax = x.abs();
    if ax <= BASIN_EDGE_X {
        return Fx::ZERO;
    }
    if ax >= PLATEAU_EDGE_X {
        return PLATEAU_HEIGHT;
    }
    if in_ramp_band(y) {
        let t = ax.sub(BASIN_EDGE_X).div(RAMP_SPAN_X);
        return PLATEAU_HEIGHT.mul(t);
    }
    // Outside ramp bands: steep cliff face centered at |x| = 17.0
    let cliff_mid = Fx::from_int(17);
    if ax >= cliff_mid {
        PLATEAU_HEIGHT
    } else {
        Fx::ZERO
    }
}

/// Returns true if `(x, y)` lies on an impassable cliff wall (between basin and plateau outside ramps).
#[inline]
pub fn is_cliff_blocked(x: Fx, y: Fx) -> bool {
    let ax = x.abs();
    let cliff_lo = Fx::from_ratio(155, 10); // 15.5
    let cliff_hi = Fx::from_ratio(190, 10); // 19.0
    if ax > cliff_lo && ax < cliff_hi {
        return !in_ramp_band(y);
    }
    false
}

/// Push a ground unit cleanly out of cliff strips onto the nearest valid side (basin, plateau, or ramp).
pub fn resolve_cliff_collision(x: Fx, y: Fx, radius: Fx) -> (Fx, Fx) {
    let ax = x.abs();
    let cliff_lo = Fx::from_ratio(155, 10).sub(radius);
    let cliff_hi = Fx::from_ratio(190, 10).add(radius);
    if ax <= cliff_lo || ax >= cliff_hi {
        return (x, y);
    }
    let ay = y.abs();
    // If comfortably inside ramp width, allow passage and keep within ramp rails if near edge
    let inner_min = RAMP_Y_MIN.add(radius);
    let inner_max = RAMP_Y_MAX.sub(radius);
    if ay >= inner_min && ay <= inner_max {
        return (x, y);
    }
    // Check if closer to ramp opening in Y vs pushing out in X
    let d_ramp_lo = (ay.sub(inner_min)).abs();
    let d_ramp_hi = (ay.sub(inner_max)).abs();
    let d_x_lo = (ax.sub(cliff_lo)).abs();
    let d_x_hi = (cliff_hi.sub(ax)).abs();

    let sign_x = if x.0 >= 0 { Fx::ONE } else { Fx::ONE.neg() };
    let sign_y = if y.0 >= 0 { Fx::ONE } else { Fx::ONE.neg() };

    let min_x = d_x_lo.min(d_x_hi);
    let min_y = d_ramp_lo.min(d_ramp_hi);

    if min_y < min_x && ay > Fx::from_ratio(30, 10) && ay < Fx::from_ratio(130, 10) {
        let clamped_ay = if d_ramp_lo < d_ramp_hi {
            inner_min
        } else {
            inner_max
        };
        (x, clamped_ay.mul(sign_y))
    } else {
        let clamped_ax = if d_x_lo < d_x_hi { cliff_lo } else { cliff_hi };
        (clamped_ax.mul(sign_x), y)
    }
}

/// If unit `(ux, uy)` and destination `(tx, ty)` are separated by a cliff ridge,
/// steer smoothly through the nearer ramp mouth `(±17.0, ±8.0)`.
pub fn steer_waypoint_for_cliffs(ux: Fx, uy: Fx, tx: Fx, ty: Fx) -> (Fx, Fx) {
    let u_side = zone_side(ux);
    let t_side = zone_side(tx);
    if u_side == t_side {
        return (tx, ty);
    }

    // Determine which cliff bridge (West -17.0 or East +17.0) must be crossed next
    let bridge_x = if u_side == -1 || (u_side == 0 && t_side == -1) {
        Fx::from_int(-17)
    } else {
        Fx::from_int(17)
    };

    // Already near bridge_x inside ramp band? Go straight across!
    if (ux.sub(bridge_x)).abs() <= Fx::from_ratio(28, 10) && in_ramp_band(uy) {
        return (tx, ty);
    }

    // Pick nearer ramp (North y = -8.0 vs South y = +8.0) weighted by both unit & target Y
    let north_y = Fx::from_int(-8);
    let south_y = Fx::from_int(8);
    let cost_north = uy.sub(north_y).abs().add(ty.sub(north_y).abs());
    let cost_south = uy.sub(south_y).abs().add(ty.sub(south_y).abs());
    let ramp_y = if cost_north <= cost_south {
        north_y
    } else {
        south_y
    };

    // Approach the ramp mouth on our side of the ridge first if we're far in Y
    if !in_ramp_band(uy) {
        let mouth_x = if u_side == -1 {
            Fx::from_ratio(-205, 10)
        } else if u_side == 1 {
            Fx::from_ratio(205, 10)
        } else if bridge_x.0 < 0 {
            Fx::from_ratio(-138, 10)
        } else {
            Fx::from_ratio(138, 10)
        };
        if (ux.sub(mouth_x)).abs() > Fx::from_ratio(15, 10) || (uy.sub(ramp_y)).abs() > Fx::from_ratio(25, 10) {
            return (mouth_x, ramp_y);
        }
    }

    (bridge_x, ramp_y)
}

#[inline]
fn zone_side(x: Fx) -> i8 {
    if x < Fx::from_ratio(-175, 10) {
        -1
    } else if x > Fx::from_ratio(175, 10) {
        1
    } else {
        0
    }
}
