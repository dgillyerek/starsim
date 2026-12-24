use crate::fixed::Fx;

/// Sector 09 — Orbital Relay Basin exact concept-art 2.5D terrain heightmap.
/// Playable bounds: x in [-60, 60], y in [-42, 42] (clipped to fortified bastion walls |x|<=56.5, |y|<=36.5).
///
/// Exact Layout (matching assets/concept/sector09_keyart.jpg):
/// - Central sunken octagonal Relay Platform: oct_dist(x, y) <= 20.0 -> height 0.0
/// - 360° Volcanic Chasm Moat: 20.0 < oct_dist(x, y) < 32.0 (impassable outside the 4 diagonal bridges)
/// - 4 Diagonal 45° Armored Bridges (NW, NE, SW, SE): diag_u in [20.0, 32.0], |diag_v| <= 4.2 -> slope 0.0..3.2
/// - West & East C-Shaped Twin-Bastion High-Ground Plateaus: oct_dist >= 32.0 && |x| >= 20.0 -> height 3.2
/// - N/S Crater Void (between West & East twin bastions): |x| < 20.0 && oct_dist > 20.0 -> impassable chasm

pub const PLATEAU_HEIGHT: Fx = Fx::from_ratio(32, 10); // 3.2
pub const BASIN_EDGE_X: Fx = Fx::from_int(20); // Central octagon apothem R_OCT = 20.0
pub const PLATEAU_EDGE_X: Fx = Fx::from_int(32); // Outer chasm crater apothem R_CRATER = 32.0
pub const RAMP_SPAN_X: Fx = Fx::from_int(12); // 32 - 20 = 12 along 45° diagonal
pub const RAMP_Y_MIN: Fx = Fx::from_int(14);
pub const RAMP_Y_MAX: Fx = Fx::from_int(24);
pub const BRIDGE_HALF_W: Fx = Fx::from_ratio(42, 10); // 4.2 -> 8.4 wide diagonal bridges
pub const OUTER_WALL_X: Fx = Fx::from_ratio(565, 10); // 56.5
pub const OUTER_WALL_Y: Fx = Fx::from_ratio(365, 10); // 36.5
const INV_SQRT2: Fx = Fx::from_ratio(707, 1000); // ~1/sqrt(2)
const SQRT2_HALF: Fx = Fx::from_ratio(707, 1000);

/// Regular octagonal distance (apothem = 1.0 on cardinal & 45° diagonal faces).
#[inline]
pub fn oct_dist(x: Fx, y: Fx) -> Fx {
    let ax = x.abs();
    let ay = y.abs();
    ax.max(ay).max(ax.add(ay).mul(INV_SQRT2))
}

/// Longitudinal coordinate along the nearest 45° diagonal bridge axis.
#[inline]
pub fn diag_u(x: Fx, y: Fx) -> Fx {
    x.abs().add(y.abs()).mul(INV_SQRT2)
}

/// Transverse distance from the nearest 45° diagonal bridge centerline.
#[inline]
pub fn diag_v(x: Fx, y: Fx) -> Fx {
    x.abs().sub(y.abs()).abs().mul(INV_SQRT2)
}

/// True when `(x, y)` lies on one of the 4 diagonal 45° armored bridges.
#[inline]
pub fn in_diagonal_bridge(x: Fx, y: Fx) -> bool {
    let u = diag_u(x, y);
    let v = diag_v(x, y);
    u >= BASIN_EDGE_X && u <= PLATEAU_EDGE_X && v <= BRIDGE_HALF_W
}

/// Compatibility helper for sim-abi queries.
#[inline]
pub fn in_ramp_band(y: Fx) -> bool {
    let ay = y.abs();
    ay >= RAMP_Y_MIN && ay <= RAMP_Y_MAX
}

/// Deterministic height at `(x, y)` matching `sector09.glb` walkable surfaces identically.
pub fn terrain_height(x: Fx, y: Fx) -> Fx {
    let od = oct_dist(x, y);
    if od <= BASIN_EDGE_X {
        return Fx::ZERO;
    }
    if in_diagonal_bridge(x, y) {
        let t = diag_u(x, y)
            .sub(BASIN_EDGE_X)
            .div(RAMP_SPAN_X)
            .clamp(Fx::ZERO, Fx::ONE);
        return PLATEAU_HEIGHT.mul(t);
    }
    if od >= PLATEAU_EDGE_X && x.abs() >= BASIN_EDGE_X {
        return PLATEAU_HEIGHT;
    }
    // Chasm mid-lip split
    if od >= Fx::from_int(26) && x.abs() >= BASIN_EDGE_X {
        PLATEAU_HEIGHT
    } else {
        Fx::ZERO
    }
}

/// Returns true if `(x, y)` lies outside bastion walls or inside the impassable 360° volcanic chasm.
#[inline]
pub fn is_cliff_blocked(x: Fx, y: Fx) -> bool {
    let ax = x.abs();
    let ay = y.abs();
    if ax > OUTER_WALL_X || ay > OUTER_WALL_Y {
        return true;
    }
    let od = oct_dist(x, y);
    if od > BASIN_EDGE_X && !in_diagonal_bridge(x, y) {
        if od < PLATEAU_EDGE_X || ax < BASIN_EDGE_X {
            return true;
        }
    }
    false
}

/// Push a ground unit cleanly out of chasm walls, N/S crater void, and outer bastion retaining walls.
pub fn resolve_cliff_collision(x: Fx, y: Fx, radius: Fx) -> (Fx, Fx) {
    let max_x = OUTER_WALL_X.sub(radius);
    let max_y = OUTER_WALL_Y.sub(radius);
    let mut cx = x.clamp(max_x.neg(), max_x);
    let mut cy = y.clamp(max_y.neg(), max_y);

    let od = oct_dist(cx, cy);
    // Inside central sunken octagon comfortably
    if od <= BASIN_EDGE_X.sub(radius) {
        return (cx, cy);
    }

    let u = diag_u(cx, cy);
    let v = diag_v(cx, cy);
    let inner_hw = BRIDGE_HALF_W.sub(radius).max(Fx::from_ratio(4, 10));

    // Check diagonal bridge corridor (with generous end margin so transitions are seamless)
    if u >= Fx::from_int(19) && u <= Fx::from_int(33) {
        if v <= inner_hw {
            return (cx, cy);
        }
        // Keep unit smoothly inside bridge guardrails if near edge while crossing
        if v < Fx::from_ratio(66, 10)
            && u >= BASIN_EDGE_X.sub(Fx::from_ratio(5, 10))
            && u <= PLATEAU_EDGE_X.add(Fx::from_ratio(5, 10))
        {
            let sx = if cx.0 >= 0 { Fx::ONE } else { Fx::ONE.neg() };
            let sy = if cy.0 >= 0 { Fx::ONE } else { Fx::ONE.neg() };
            let (target_ax, target_ay) = if cx.abs() >= cy.abs() {
                (
                    u.add(inner_hw).mul(SQRT2_HALF),
                    u.sub(inner_hw).max(Fx::ZERO).mul(SQRT2_HALF),
                )
            } else {
                (
                    u.sub(inner_hw).max(Fx::ZERO).mul(SQRT2_HALF),
                    u.add(inner_hw).mul(SQRT2_HALF),
                )
            };
            cx = target_ax.mul(sx).clamp(max_x.neg(), max_x);
            cy = target_ay.mul(sy).clamp(max_y.neg(), max_y);
            return (cx, cy);
        }
    }

    // N/S crater void between West & East twin bastions
    if cx.abs() < BASIN_EDGE_X.add(radius) && cy.abs() > BASIN_EDGE_X.sub(radius) {
        let d_oct = cy.abs().sub(BASIN_EDGE_X.sub(radius)).abs();
        let d_side = BASIN_EDGE_X.add(radius).sub(cx.abs()).abs();
        if d_oct <= d_side {
            let sy = if cy.0 >= 0 { Fx::ONE } else { Fx::ONE.neg() };
            return (cx, BASIN_EDGE_X.sub(radius).mul(sy));
        } else {
            let sx = if cx.0 >= 0 { Fx::ONE } else { Fx::ONE.neg() };
            let pushed_x = BASIN_EDGE_X.add(radius).mul(sx);
            let pushed_od = oct_dist(pushed_x, cy);
            if pushed_od < PLATEAU_EDGE_X.add(radius) {
                let target_od = PLATEAU_EDGE_X.add(radius);
                let scale = target_od.div(pushed_od.max(Fx::from_ratio(1, 10)));
                cx = pushed_x.mul(scale).clamp(max_x.neg(), max_x);
                cy = cy.mul(scale).clamp(max_y.neg(), max_y);
                return (cx, cy);
            }
            return (pushed_x, cy);
        }
    }

    // 360° Chasm moat between R_OCT (20) and R_CRATER (32)
    let r_in = BASIN_EDGE_X.sub(radius);
    let r_out = PLATEAU_EDGE_X.add(radius);
    if od > r_in && od < r_out {
        let mid = Fx::from_int(26);
        let target_od = if od < mid { r_in } else { r_out };
        let scale = target_od.div(od.max(Fx::from_ratio(1, 10)));
        cx = cx.mul(scale).clamp(max_x.neg(), max_x);
        cy = cy.mul(scale).clamp(max_y.neg(), max_y);
        // Ensure pushed-out units also satisfy |x| >= BASIN_EDGE_X on twin bastions
        if target_od == r_out && cx.abs() < BASIN_EDGE_X.add(radius) {
            let sx = if cx.0 >= 0 { Fx::ONE } else { Fx::ONE.neg() };
            cx = BASIN_EDGE_X.add(radius).mul(sx);
        }
    }

    (cx, cy)
}

/// After a positional wall resolve, restore tangential progress so units slide
/// along cliff lips and ramp rails instead of dead-stopping.
pub fn slide_tangential(
    prev_x: Fx,
    prev_y: Fx,
    intended_x: Fx,
    intended_y: Fx,
    resolved_x: Fx,
    resolved_y: Fx,
) -> (Fx, Fx) {
    let corr_x = resolved_x.sub(intended_x);
    let corr_y = resolved_y.sub(intended_y);
    if corr_x.0 == 0 && corr_y.0 == 0 {
        return (resolved_x, resolved_y);
    }
    let (nx, ny) = Fx::normalize(corr_x, corr_y);
    if nx.0 == 0 && ny.0 == 0 {
        return (resolved_x, resolved_y);
    }
    let step_x = intended_x.sub(prev_x);
    let step_y = intended_y.sub(prev_y);
    let into = step_x.mul(nx).add(step_y.mul(ny));
    // `n` points from the blocked intended point back toward free space.
    // Incoming motion into the wall is opposite that normal.
    if into.0 >= 0 {
        return (resolved_x, resolved_y);
    }
    let tan_x = step_x.sub(nx.mul(into));
    let tan_y = step_y.sub(ny.mul(into));
    (resolved_x.add(tan_x), resolved_y.add(tan_y))
}

/// If unit `(ux, uy)` and destination `(tx, ty)` are separated by the chasm,
/// steer smoothly through the nearer 45° diagonal bridge (inner mouth <-> bridge center <-> outer mouth).
pub fn steer_waypoint_for_cliffs(ux: Fx, uy: Fx, tx: Fx, ty: Fx) -> (Fx, Fx) {
    let u_side = zone_side(ux, uy);
    let t_side = zone_side(tx, ty);
    if u_side == t_side {
        return (tx, ty);
    }

    // Which bastion side's bridge must be crossed next (-1 West, +1 East)
    let sx = if u_side == -1 || (u_side == 0 && t_side == -1) {
        Fx::ONE.neg()
    } else {
        Fx::ONE
    };
    // Pick North (-1) vs South (+1) diagonal bridge
    let sy = if uy.add(ty).0 <= 0 {
        Fx::ONE.neg()
    } else {
        Fx::ONE
    };

    let inner_m = (
        sx.mul(Fx::from_ratio(130, 10)),
        sy.mul(Fx::from_ratio(130, 10)),
    );
    let bridge_c = (
        sx.mul(Fx::from_ratio(184, 10)),
        sy.mul(Fx::from_ratio(184, 10)),
    );
    let outer_m = (
        sx.mul(Fx::from_ratio(245, 10)),
        sy.mul(Fx::from_ratio(245, 10)),
    );

    let u_diag = diag_u(ux, uy);
    let v_diag = diag_v(ux, uy);

    // Already aligned on the target diagonal bridge? Go straight to target or far mouth!
    if u_diag >= Fx::from_int(17)
        && u_diag <= Fx::from_int(35)
        && v_diag <= BRIDGE_HALF_W
        && (ux.0 >= 0) == (sx.0 >= 0)
        && (uy.0 >= 0) == (sy.0 >= 0)
    {
        return if u_side == 0 { outer_m } else { (tx, ty) };
    }

    if u_side == 0 {
        // Leaving central octagon toward West/East bastion
        if Fx::within_dist(ux.sub(inner_m.0), uy.sub(inner_m.1), Fx::from_ratio(35, 10)) {
            bridge_c
        } else {
            inner_m
        }
    } else {
        // Leaving West/East bastion into central octagon
        if Fx::within_dist(ux.sub(outer_m.0), uy.sub(outer_m.1), Fx::from_ratio(40, 10)) {
            bridge_c
        } else {
            outer_m
        }
    }
}

#[inline]
fn zone_side(x: Fx, y: Fx) -> i8 {
    let od = oct_dist(x, y);
    if od <= Fx::from_ratio(205, 10) {
        0
    } else if x.0 < 0 {
        -1
    } else {
        1
    }
}
