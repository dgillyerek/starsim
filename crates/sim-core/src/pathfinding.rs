//! Clearance-aware continuous flow-field pathfinding.
//!
//! Navigation runs on a 2× subsampled grid derived from `MapData` so ramp
//! geometry is represented at ~1.0 world units while the editor/JSON ABI stays
//! on the original coarse cells. Each cached field stores an integer
//! integration (Eikonal/Dijkstra) cost that penalizes hugging cliffs, plus
//! per-cell flow vectors sampled with bilinear interpolation.

use crate::fixed::Fx;
use crate::map::MapData;
use crate::terrain::{diag_v, in_diagonal_bridge};
use crate::types::{ResourceNode, Unit};

const MAX_CACHED_FIELDS: usize = 96;
const INF_DIST: u32 = u32::MAX / 4;
const ORTHO_COST: u32 = 10;
const DIAG_COST: u32 = 14;
/// Power-of-two ring-buffer bucket count for Dial's Dijkstra.
/// Must strictly exceed the maximum single-edge cost (14 + 4 * 7 = 42).
const DIAL_BUCKETS: usize = 64;
const DIAL_MASK: usize = DIAL_BUCKETS - 1;
/// Desired clearance in nav cells (~2 world units) so large hulls stay off lips.
const DESIRED_CLEARANCE: u16 = 4;
const CLEARANCE_PENALTY: u32 = 7;
const DENSITY_WEIGHT: i32 = 180;

/// Slack so a harvester parked on the rim still occupies a walkable nav cell.
const RESOURCE_NAV_PAD: Fx = Fx::from_ratio(8, 100);

#[derive(Copy, Clone)]
struct ResourceBlock {
    x: Fx,
    y: Fx,
    radius: Fx,
}

fn live_resource_blocks(resources: &[ResourceNode]) -> Vec<ResourceBlock> {
    let mut blocks = Vec::with_capacity(resources.len());
    for n in resources {
        if n.amount > 0 {
            blocks.push(ResourceBlock {
                x: n.x,
                y: n.y,
                radius: n.radius,
            });
        }
    }
    blocks
}

fn resource_signature_from_nodes(resources: &[ResourceNode]) -> u64 {
    let mut sig = 0xcbf29ce484222325u64;
    let mut live_count = 0u64;
    for n in resources {
        if n.amount <= 0 {
            continue;
        }
        sig ^= n.x.0 as u32 as u64;
        sig = sig.wrapping_mul(0x100000001b3);
        sig ^= n.y.0 as u32 as u64;
        sig = sig.wrapping_mul(0x100000001b3);
        sig ^= n.radius.0 as u32 as u64;
        sig = sig.wrapping_mul(0x100000001b3);
        live_count += 1;
    }
    sig ^ live_count
}

fn nav_cell_overlaps_circle(map: &MapData, nx: usize, ny: usize, block: &ResourceBlock) -> bool {
    // Block by cell center so rim lanes beside a tight mineral arc stay open
    // for harvesters, while PBD still enforces the true circular footprint.
    let (wx, wy) = map.nav_cell_center(nx, ny);
    Fx::within_dist(
        wx.sub(block.x),
        wy.sub(block.y),
        block.radius.add(RESOURCE_NAV_PAD),
    )
}

fn segment_hits_circle(x0: Fx, y0: Fx, x1: Fx, y1: Fx, block: &ResourceBlock) -> bool {
    let dx = x1.sub(x0);
    let dy = y1.sub(y0);
    let fx = x0.sub(block.x);
    let fy = y0.sub(block.y);
    let a = dx.mul(dx).add(dy.mul(dy));
    if a.0 <= 0 {
        return Fx::within_dist(fx, fy, block.radius);
    }
    let fd = fx.mul(dx).add(fy.mul(dy));
    let t = fd.neg().div(a).clamp(Fx::ZERO, Fx::ONE);
    let px = x0.add(dx.mul(t));
    let py = y0.add(dy.mul(t));
    Fx::within_dist(px.sub(block.x), py.sub(block.y), block.radius)
}

const DIRS_8: [(i32, i32, u32); 8] = [
    (1, 0, ORTHO_COST),
    (-1, 0, ORTHO_COST),
    (0, 1, ORTHO_COST),
    (0, -1, ORTHO_COST),
    (1, 1, DIAG_COST),
    (1, -1, DIAG_COST),
    (-1, 1, DIAG_COST),
    (-1, -1, DIAG_COST),
];

struct NavLayer {
    version: u32,
    width: usize,
    height: usize,
    walkable: Vec<u8>,
    /// Distance to nearest unwalkable cell, in nav cells (0 = blocked).
    clearance: Vec<u16>,
    density: Vec<u16>,
    clearance_dist: Vec<u32>,
    clearance_buckets: Vec<Vec<u32>>,
}

impl NavLayer {
    fn new() -> Self {
        Self {
            version: 0,
            width: 0,
            height: 0,
            walkable: Vec::new(),
            clearance: Vec::new(),
            density: Vec::new(),
            clearance_dist: Vec::new(),
            clearance_buckets: (0..DIAL_BUCKETS).map(|_| Vec::new()).collect(),
        }
    }

    fn idx(&self, nx: usize, ny: usize) -> usize {
        ny * self.width + nx
    }

    fn in_bounds(&self, nx: i32, ny: i32) -> bool {
        nx >= 0 && ny >= 0 && (nx as usize) < self.width && (ny as usize) < self.height
    }

    fn is_walkable(&self, nx: i32, ny: i32) -> bool {
        self.in_bounds(nx, ny) && self.walkable[self.idx(nx as usize, ny as usize)] != 0
    }

    fn rebuild(&mut self, map: &MapData, resources: &[ResourceBlock]) {
        let w = map.nav_width();
        let h = map.nav_height();
        let total = w * h;
        self.width = w;
        self.height = h;
        self.walkable.resize(total, 0);
        self.clearance.resize(total, 0);
        self.density.resize(total, 0);
        for ny in 0..h {
            for nx in 0..w {
                let (wx, wy) = map.nav_cell_center(nx, ny);
                let i = self.idx(nx, ny);
                self.walkable[i] = if map.is_nav_walkable_world(wx, wy) {
                    1
                } else {
                    0
                };
            }
        }
        // Clearance stays terrain/building based so mineral rims do not look
        // like cliff lips and pull harvesters onto long detours.
        self.recompute_clearance();
        for ny in 0..h {
            for nx in 0..w {
                let i = self.idx(nx, ny);
                if self.walkable[i] == 0 {
                    continue;
                }
                for block in resources {
                    if nav_cell_overlaps_circle(map, nx, ny, block) {
                        self.walkable[i] = 0;
                        break;
                    }
                }
            }
        }
        self.version = map.version;
    }

    fn recompute_clearance(&mut self) {
        let total = self.width * self.height;
        self.clearance_dist.resize(total, INF_DIST);
        self.clearance_dist.fill(INF_DIST);
        for b in &mut self.clearance_buckets {
            b.clear();
        }
        let mut remaining = 0usize;
        let w = self.width;
        for ny in 0..self.height {
            let row = ny * w;
            for nx in 0..w {
                let i = row + nx;
                if self.walkable[i] == 0 {
                    self.clearance_dist[i] = 0;
                    self.clearance_buckets[0].push(i as u32);
                    remaining += 1;
                }
            }
        }
        // Map edges act as walls so paths stay inside the arena.
        let mut cur_d = 0usize;
        while remaining > 0 {
            let bi = cur_d & DIAL_MASK;
            let Some(cell_idx) = self.clearance_buckets[bi].pop() else {
                cur_d += 1;
                continue;
            };
            remaining -= 1;
            let ci = cell_idx as usize;
            let cur = self.clearance_dist[ci];
            if cur_d as u32 > cur {
                continue;
            }
            let cx = (ci % w) as i32;
            let cy = (ci / w) as i32;
            for &(dx, dy, cost) in &DIRS_8 {
                let nx = cx + dx;
                let ny = cy + dy;
                if !self.in_bounds(nx, ny) {
                    continue;
                }
                let ni = (ny as usize) * w + (nx as usize);
                let nd = cur.saturating_add(cost);
                if nd < self.clearance_dist[ni] {
                    self.clearance_dist[ni] = nd;
                    self.clearance_buckets[(nd as usize) & DIAL_MASK].push(ni as u32);
                    remaining += 1;
                }
            }
        }
        for i in 0..total {
            // Convert 10/14 chamfer units back to approximate nav-cell clearance.
            self.clearance[i] = if self.walkable[i] == 0 {
                0
            } else {
                ((self.clearance_dist[i] + 5) / 10).min(u16::MAX as u32) as u16
            };
        }
    }

    fn clear_density(&mut self) {
        self.density.fill(0);
    }

    fn splat_density(&mut self, map: &MapData, units: &[Unit]) {
        self.clear_density();
        for u in units {
            if !u.alive {
                continue;
            }
            let (cx, cy) = map.world_to_nav(u.x, u.y);
            let rad_cells = 1
                + (u.kind
                    .stats()
                    .radius
                    .mul(Fx::from_int(2))
                    .to_int_trunc()
                    .max(0) as i32);
            for dy in -rad_cells..=rad_cells {
                for dx in -rad_cells..=rad_cells {
                    let nx = cx + dx;
                    let ny = cy + dy;
                    if !self.in_bounds(nx, ny) {
                        continue;
                    }
                    let i = self.idx(nx as usize, ny as usize);
                    self.density[i] = self.density[i].saturating_add(1);
                }
            }
        }
    }

    fn clearance_at(&self, nx: i32, ny: i32) -> u16 {
        if !self.in_bounds(nx, ny) {
            0
        } else {
            self.clearance[self.idx(nx as usize, ny as usize)]
        }
    }

    fn density_at(&self, nx: i32, ny: i32) -> u16 {
        if !self.in_bounds(nx, ny) {
            0
        } else {
            self.density[self.idx(nx as usize, ny as usize)]
        }
    }

    /// World-space push that walks a circle of `radius` out of blocked cells.
    fn resolve_collision(&self, map: &MapData, x: Fx, y: Fx, radius: Fx) -> (Fx, Fx) {
        let mut cx = x;
        let mut cy = y;
        for _ in 0..4 {
            let (nx, ny) = map.world_to_nav(cx, cy);
            let clear = self.clearance_at(nx, ny);
            let need = radius_to_clearance(map, radius);
            if self.is_walkable(nx, ny) && clear >= need {
                // Also reject if a nearby blocked cell overlaps the hull.
                if !self.hull_overlaps_wall(map, cx, cy, radius) {
                    return (cx, cy);
                }
            }
            let (gx, gy) = self.clearance_gradient(nx, ny);
            if gx.0 == 0 && gy.0 == 0 {
                // Search the nearest walkable neighbor deterministically.
                if let Some((wx, wy)) = self.nearest_walkable_world(map, nx, ny) {
                    let (dx, dy) = Fx::normalize(wx.sub(cx), wy.sub(cy));
                    cx = cx.add(dx.mul(Fx::from_ratio(35, 100)));
                    cy = cy.add(dy.mul(Fx::from_ratio(35, 100)));
                    continue;
                }
                return (cx, cy);
            }
            let step = radius.mul(Fx::HALF).max(Fx::from_ratio(12, 100));
            cx = cx.add(gx.mul(step));
            cy = cy.add(gy.mul(step));
        }
        (cx, cy)
    }

    fn hull_overlaps_wall(&self, map: &MapData, x: Fx, y: Fx, radius: Fx) -> bool {
        let samples = [
            (radius, Fx::ZERO),
            (radius.neg(), Fx::ZERO),
            (Fx::ZERO, radius),
            (Fx::ZERO, radius.neg()),
            (
                radius.mul(Fx::from_ratio(7, 10)),
                radius.mul(Fx::from_ratio(7, 10)),
            ),
            (
                radius.mul(Fx::from_ratio(7, 10)),
                radius.mul(Fx::from_ratio(7, 10)).neg(),
            ),
            (
                radius.mul(Fx::from_ratio(7, 10)).neg(),
                radius.mul(Fx::from_ratio(7, 10)),
            ),
            (
                radius.mul(Fx::from_ratio(7, 10)).neg(),
                radius.mul(Fx::from_ratio(7, 10)).neg(),
            ),
        ];
        for (dx, dy) in samples {
            let (nx, ny) = map.world_to_nav(x.add(dx), y.add(dy));
            if !self.is_walkable(nx, ny) {
                return true;
            }
        }
        false
    }

    fn nearest_walkable_world(&self, map: &MapData, gx: i32, gy: i32) -> Option<(Fx, Fx)> {
        if self.is_walkable(gx, gy) {
            return Some(map.nav_cell_center(gx as usize, gy as usize));
        }
        for radius in 1..=10i32 {
            for dy in -radius..=radius {
                for dx in -radius..=radius {
                    if dx.abs() != radius && dy.abs() != radius {
                        continue;
                    }
                    let nx = gx + dx;
                    let ny = gy + dy;
                    if self.is_walkable(nx, ny) {
                        return Some(map.nav_cell_center(nx as usize, ny as usize));
                    }
                }
            }
        }
        None
    }

    fn clearance_gradient(&self, nx: i32, ny: i32) -> (Fx, Fx) {
        let l = self.clearance_at(nx - 1, ny) as i32;
        let r = self.clearance_at(nx + 1, ny) as i32;
        let d = self.clearance_at(nx, ny - 1) as i32;
        let u = self.clearance_at(nx, ny + 1) as i32;
        Fx::normalize(Fx::from_int(r - l), Fx::from_int(u - d))
    }

    fn density_gradient(&self, nx: i32, ny: i32) -> (Fx, Fx) {
        let l = self.density_at(nx - 1, ny) as i32;
        let r = self.density_at(nx + 1, ny) as i32;
        let d = self.density_at(nx, ny - 1) as i32;
        let u = self.density_at(nx, ny + 1) as i32;
        (Fx::from_int(r - l), Fx::from_int(u - d))
    }
}

fn radius_to_clearance(map: &MapData, radius: Fx) -> u16 {
    let cs = map.nav_cell_size();
    let cells = radius.div(cs).to_int_trunc().max(0) as u16;
    cells.max(1)
}

struct FlowField {
    goal_nx: i32,
    goal_ny: i32,
    map_version: u32,
    last_used: u64,
    flow_x: Vec<Fx>,
    flow_y: Vec<Fx>,
}

pub struct FlowFieldCache {
    fields: Vec<FlowField>,
    clock: u64,
    density_tick: u32,
    nav: NavLayer,
    resource_blocks: Vec<ResourceBlock>,
    resource_sig: u64,
    scratch_dist: Vec<u32>,
    scratch_buckets: Vec<Vec<u32>>,
}

impl Default for FlowFieldCache {
    fn default() -> Self {
        Self::new()
    }
}

impl FlowFieldCache {
    pub fn new() -> Self {
        Self {
            fields: Vec::with_capacity(MAX_CACHED_FIELDS),
            clock: 0,
            density_tick: 0,
            nav: NavLayer::new(),
            resource_blocks: Vec::new(),
            resource_sig: 0,
            scratch_dist: Vec::new(),
            scratch_buckets: (0..DIAL_BUCKETS).map(|_| Vec::new()).collect(),
        }
    }

    pub fn clear(&mut self) {
        self.fields.clear();
        self.nav.version = 0;
        self.density_tick = 0;
        self.resource_blocks.clear();
        self.resource_sig = 0;
    }

    pub fn begin_tick(&mut self, map: &MapData, units: &[Unit], resources: &[ResourceNode]) {
        self.sync_resource_blocks(resources);
        self.ensure_nav(map);
        if (self.density_tick & 3) == 0 {
            self.nav.splat_density(map, units);
        }
        self.density_tick = self.density_tick.wrapping_add(1);
    }

    /// Refresh live mineral footprints after harvest depletion this tick (zero-alloc when unchanged).
    pub fn sync_resource_blocks(&mut self, resources: &[ResourceNode]) {
        let sig = resource_signature_from_nodes(resources);
        if sig != self.resource_sig {
            self.resource_blocks = live_resource_blocks(resources);
            self.resource_sig = sig;
            self.nav.version = 0;
            self.fields.clear();
        }
    }

    fn ensure_nav(&mut self, map: &MapData) {
        if self.nav.version != map.version
            || self.nav.width != map.nav_width()
            || self.nav.height != map.nav_height()
        {
            self.nav.rebuild(map, &self.resource_blocks);
            self.fields.clear();
        }
    }

    fn segment_hits_foreign_resource(
        &self,
        x0: Fx,
        y0: Fx,
        x1: Fx,
        y1: Fx,
        tx: Fx,
        ty: Fx,
    ) -> bool {
        for block in &self.resource_blocks {
            // Approaching a node's own rim is allowed; other patches stay solid.
            if Fx::within_dist(tx.sub(block.x), ty.sub(block.y), block.radius.add(Fx::ONE)) {
                continue;
            }
            let inflated = ResourceBlock {
                x: block.x,
                y: block.y,
                radius: block.radius.add(Fx::from_ratio(6, 10)),
            };
            if segment_hits_circle(x0, y0, x1, y1, &inflated) {
                return true;
            }
        }
        false
    }

    pub fn resolve_world_collision(&mut self, map: &MapData, x: Fx, y: Fx, radius: Fx) -> (Fx, Fx) {
        self.ensure_nav(map);
        self.nav.resolve_collision(map, x, y, radius)
    }

    pub fn clearance_dir(&mut self, map: &MapData, x: Fx, y: Fx) -> (Fx, Fx) {
        self.ensure_nav(map);
        let (nx, ny) = map.world_to_nav(x, y);
        self.nav.clearance_gradient(nx, ny)
    }

    /// Return a deterministic unit-length steering vector `(dir_x, dir_y)` toward `(tx, ty)`.
    pub fn flow_direction(&mut self, map: &MapData, ux: Fx, uy: Fx, tx: Fx, ty: Fx) -> (Fx, Fx) {
        self.flow_direction_for_unit(map, ux, uy, tx, ty, 0, Fx::from_ratio(4, 10), 0)
    }

    pub fn flow_direction_for_unit(
        &mut self,
        map: &MapData,
        ux: Fx,
        uy: Fx,
        tx: Fx,
        ty: Fx,
        unit_id: u32,
        radius: Fx,
        stuck_ticks: u16,
    ) -> (Fx, Fx) {
        self.ensure_nav(map);

        let (unx, uny) = map.world_to_nav(ux, uy);
        let (tnx, tny) = map.world_to_nav(tx, ty);

        // Local seek: harvest, deposit, and construction all finish inside a
        // few units of a node or building whose center cell is blocked.
        let dist = Fx::len(tx.sub(ux), ty.sub(uy));
        if dist <= Fx::from_int(7)
            && map.terrain_segment_clear(ux, uy, tx, ty)
            && !self.segment_hits_foreign_resource(ux, uy, tx, ty, tx, ty)
        {
            return self.finish_dir(map, ux, uy, tx.sub(ux), ty.sub(uy), unit_id, stuck_ticks);
        }

        if (unx - tnx).abs() <= 1
            && (uny - tny).abs() <= 1
            && self.nav.is_walkable(tnx, tny)
            && line_walkable(&self.nav, unx, uny, tnx, tny)
        {
            return self.finish_dir(map, ux, uy, tx.sub(ux), ty.sub(uy), unit_id, stuck_ticks);
        }

        // Quantize distant goals onto a 2x2 nav-cell stride to cut cache churn on moving targets.
        let (q_tnx, q_tny) = if dist > Fx::from_int(10) {
            (tnx & !1, tny & !1)
        } else {
            (tnx, tny)
        };
        let (goal_nx, goal_ny) = find_approach_walkable(&self.nav, q_tnx, q_tny, unx, uny);
        self.clock = self.clock.wrapping_add(1);
        let clock = self.clock;

        let found_idx = self.fields.iter().position(|f| {
            f.goal_nx == goal_nx && f.goal_ny == goal_ny && f.map_version == map.version
        });

        let idx = if let Some(i) = found_idx {
            self.fields[i].last_used = clock;
            i
        } else if self.fields.len() >= MAX_CACHED_FIELDS {
            let mut oldest_i = 0usize;
            let mut oldest_t = u64::MAX;
            for (i, f) in self.fields.iter().enumerate() {
                if f.last_used < oldest_t {
                    oldest_t = f.last_used;
                    oldest_i = i;
                }
            }
            let target = &mut self.fields[oldest_i];
            compute_flow_field_into(
                &self.nav,
                map,
                goal_nx,
                goal_ny,
                clock,
                target,
                &mut self.scratch_dist,
                &mut self.scratch_buckets,
            );
            oldest_i
        } else {
            let total = self.nav.width * self.nav.height;
            let mut field = FlowField {
                goal_nx,
                goal_ny,
                map_version: map.version,
                last_used: clock,
                flow_x: vec![Fx::ZERO; total],
                flow_y: vec![Fx::ZERO; total],
            };
            compute_flow_field_into(
                &self.nav,
                map,
                goal_nx,
                goal_ny,
                clock,
                &mut field,
                &mut self.scratch_dist,
                &mut self.scratch_buckets,
            );
            self.fields.push(field);
            self.fields.len() - 1
        };

        let (mut dx, mut dy) = sample_flow_bilinear(map, &self.fields[idx], ux, uy);
        if dx.0 == 0 && dy.0 == 0 {
            let cell_i = self.nav.idx(unx as usize, uny as usize);
            dx = self.fields[idx].flow_x[cell_i];
            dy = self.fields[idx].flow_y[cell_i];
        }
        if dx.0 == 0 && dy.0 == 0 {
            dx = tx.sub(ux);
            dy = ty.sub(uy);
        }

        // Never steer into an unwalkable cell: fall back to clearance ascent.
        let look = radius.add(Fx::from_ratio(35, 100));
        let (pnx, pny) = map.world_to_nav(ux.add(dx.mul(look)), uy.add(dy.mul(look)));
        if !self.nav.is_walkable(pnx, pny) {
            let (cx, cy) = self.nav.clearance_gradient(unx, uny);
            if cx.0 != 0 || cy.0 != 0 {
                dx = dx.add(cx.mul(Fx::from_ratio(8, 10)));
                dy = dy.add(cy.mul(Fx::from_ratio(8, 10)));
            }
        }

        self.finish_dir(map, ux, uy, dx, dy, unit_id, stuck_ticks)
    }

    fn finish_dir(
        &self,
        map: &MapData,
        ux: Fx,
        uy: Fx,
        mut dx: Fx,
        mut dy: Fx,
        unit_id: u32,
        stuck_ticks: u16,
    ) -> (Fx, Fx) {
        let (nx, ny) = map.world_to_nav(ux, uy);
        let (base_x, base_y) = Fx::normalize(dx, dy);

        // Crowd discomfort: spread laterally without reversing progress.
        if stuck_ticks < 18 {
            let (dgx, dgy) = self.nav.density_gradient(nx, ny);
            let lat_x = dx.sub(dgx.mul(Fx::from_ratio(DENSITY_WEIGHT, 1000)));
            let lat_y = dy.sub(dgy.mul(Fx::from_ratio(DENSITY_WEIGHT, 1000)));
            let (sx, sy) = Fx::normalize(lat_x, lat_y);
            if sx.mul(base_x).add(sy.mul(base_y)).0 > 200 {
                dx = lat_x;
                dy = lat_y;
            }
        }

        // Ramp lane spreading so squads fan across the bridge instead of stacking.
        if in_diagonal_bridge(ux, uy) {
            let lane = ((unit_id % 5) as i32) - 2;
            let sx = if ux.0 >= 0 { 1 } else { -1 };
            let sy = if uy.0 >= 0 { 1 } else { -1 };
            // Transverse axis of the 45° bridge is (sx, -sy) / sqrt(2).
            let tx = Fx::from_int(sx).mul(Fx::from_ratio(lane, 8));
            let ty = Fx::from_int(-sy).mul(Fx::from_ratio(lane, 8));
            dx = dx.add(tx);
            dy = dy.add(ty);
            // Pull toward the centerline when hugging a guardrail.
            if diag_v(ux, uy) > Fx::from_ratio(28, 10) {
                let (cx, cy) = self.nav.clearance_gradient(nx, ny);
                dx = dx.add(cx.mul(Fx::HALF));
                dy = dy.add(cy.mul(Fx::HALF));
            }
        }

        if stuck_ticks >= 18 {
            let (hx, hy) = Fx::normalize(dx, dy);
            let side = if (unit_id & 1) == 0 {
                Fx::ONE
            } else {
                Fx::ONE.neg()
            };
            dx = hx.add(hy.neg().mul(side).mul(Fx::from_ratio(45, 100)));
            dy = hy.add(hx.mul(side).mul(Fx::from_ratio(45, 100)));
            let (cx, cy) = self.nav.clearance_gradient(nx, ny);
            dx = dx.add(cx.mul(Fx::from_ratio(35, 100)));
            dy = dy.add(cy.mul(Fx::from_ratio(35, 100)));
        }

        let (ox, oy) = Fx::normalize(dx, dy);
        if ox.0 == 0 && oy.0 == 0 {
            self.nav.clearance_gradient(nx, ny)
        } else {
            (ox, oy)
        }
    }

    pub fn cached_count(&self) -> usize {
        self.fields.len()
    }

    pub fn nav_clearance_at(&mut self, map: &MapData, x: Fx, y: Fx) -> u16 {
        self.ensure_nav(map);
        let (nx, ny) = map.world_to_nav(x, y);
        self.nav.clearance_at(nx, ny)
    }
}

fn find_approach_walkable(
    nav: &NavLayer,
    gx: i32,
    gy: i32,
    from_nx: i32,
    from_ny: i32,
) -> (i32, i32) {
    if nav.is_walkable(gx, gy) {
        return (gx, gy);
    }
    for radius in 1..=12i32 {
        let mut best: Option<(i32, i32, i32)> = None;
        for dy in -radius..=radius {
            for dx in -radius..=radius {
                if dx.abs() != radius && dy.abs() != radius {
                    continue;
                }
                let nx = gx + dx;
                let ny = gy + dy;
                if !nav.is_walkable(nx, ny) {
                    continue;
                }
                let d = (nx - from_nx).abs() + (ny - from_ny).abs();
                match best {
                    Some((_, _, best_d)) if d >= best_d => {}
                    _ => best = Some((nx, ny, d)),
                }
            }
        }
        if let Some((nx, ny, _)) = best {
            return (nx, ny);
        }
    }
    find_nearest_walkable(nav, gx, gy)
}

fn find_nearest_walkable(nav: &NavLayer, gx: i32, gy: i32) -> (i32, i32) {
    if nav.is_walkable(gx, gy) {
        return (gx, gy);
    }
    for radius in 1..=12i32 {
        for dy in -radius..=radius {
            for dx in -radius..=radius {
                if dx.abs() != radius && dy.abs() != radius {
                    continue;
                }
                let nx = gx + dx;
                let ny = gy + dy;
                if nav.is_walkable(nx, ny) {
                    return (nx, ny);
                }
            }
        }
    }
    (
        gx.clamp(0, (nav.width as i32) - 1),
        gy.clamp(0, (nav.height as i32) - 1),
    )
}

fn line_walkable(nav: &NavLayer, x0: i32, y0: i32, x1: i32, y1: i32) -> bool {
    let mut x = x0;
    let mut y = y0;
    let dx = (x1 - x0).abs();
    let dy = (y1 - y0).abs();
    let sx = if x0 < x1 { 1 } else { -1 };
    let sy = if y0 < y1 { 1 } else { -1 };
    let mut err = dx - dy;
    loop {
        if !nav.is_walkable(x, y) {
            return false;
        }
        if x == x1 && y == y1 {
            return true;
        }
        let e2 = err.saturating_mul(2);
        if e2 > -dy {
            err -= dy;
            x += sx;
        }
        if e2 < dx {
            err += dx;
            y += sy;
        }
    }
}

fn cell_step_cost(nav: &NavLayer, nx: i32, ny: i32, base: u32) -> u32 {
    let c = nav.clearance_at(nx, ny);
    let penalty = if c < DESIRED_CLEARANCE {
        (DESIRED_CLEARANCE - c) as u32 * CLEARANCE_PENALTY
    } else {
        0
    };
    base.saturating_add(penalty)
}

fn compute_flow_field_into(
    nav: &NavLayer,
    map: &MapData,
    goal_nx: i32,
    goal_ny: i32,
    clock: u64,
    out: &mut FlowField,
    dist: &mut Vec<u32>,
    buckets: &mut [Vec<u32>],
) {
    let total = nav.width * nav.height;
    let w = nav.width;
    dist.resize(total, INF_DIST);
    dist.fill(INF_DIST);
    out.flow_x.resize(total, Fx::ZERO);
    out.flow_x.fill(Fx::ZERO);
    out.flow_y.resize(total, Fx::ZERO);
    out.flow_y.fill(Fx::ZERO);
    out.goal_nx = goal_nx;
    out.goal_ny = goal_ny;
    out.map_version = map.version;
    out.last_used = clock;

    for b in buckets.iter_mut() {
        b.clear();
    }

    let mut remaining = 0usize;
    if nav.is_walkable(goal_nx, goal_ny) {
        let g_idx = nav.idx(goal_nx as usize, goal_ny as usize);
        dist[g_idx] = 0;
        buckets[0].push(g_idx as u32);
        remaining = 1;
    }

    let mut cur_d = 0usize;
    while remaining > 0 {
        let bi = cur_d & DIAL_MASK;
        let Some(cell_idx) = buckets[bi].pop() else {
            cur_d += 1;
            continue;
        };
        remaining -= 1;
        let ci = cell_idx as usize;
        let d_here = dist[ci];
        if cur_d as u32 > d_here {
            continue;
        }
        let cx = (ci % w) as i32;
        let cy = (ci / w) as i32;
        for &(dx, dy, base) in &DIRS_8 {
            let nx = cx + dx;
            let ny = cy + dy;
            if !nav.is_walkable(nx, ny) {
                continue;
            }
            if dx != 0 && dy != 0 {
                if !nav.is_walkable(cx + dx, cy) || !nav.is_walkable(cx, cy + dy) {
                    continue;
                }
            }
            let ni = (ny as usize) * w + (nx as usize);
            let nd = d_here.saturating_add(cell_step_cost(nav, nx, ny, base));
            if nd < dist[ni] {
                dist[ni] = nd;
                buckets[(nd as usize) & DIAL_MASK].push(ni as u32);
                remaining += 1;
            }
        }
    }

    for ny in 0..nav.height as i32 {
        for nx in 0..nav.width as i32 {
            let ci = nav.idx(nx as usize, ny as usize);
            if nav.walkable[ci] == 0 || dist[ci] >= INF_DIST {
                continue;
            }
            let (gx, gy) = integration_gradient(nav, dist, nx, ny);
            let (fx, fy) = Fx::normalize(gx.neg(), gy.neg());
            out.flow_x[ci] = fx;
            out.flow_y[ci] = fy;
        }
    }
}

fn integration_gradient(nav: &NavLayer, dist: &[u32], nx: i32, ny: i32) -> (Fx, Fx) {
    let sample = |x: i32, y: i32, fallback: u32| -> i32 {
        if nav.is_walkable(x, y) {
            let d = dist[nav.idx(x as usize, y as usize)];
            if d >= INF_DIST {
                fallback as i32
            } else {
                d as i32
            }
        } else {
            fallback as i32
        }
    };
    let here = dist[nav.idx(nx as usize, ny as usize)];
    let l = sample(nx - 1, ny, here);
    let r = sample(nx + 1, ny, here);
    let d = sample(nx, ny - 1, here);
    let u = sample(nx, ny + 1, here);
    (Fx::from_int(r - l), Fx::from_int(u - d))
}

fn sample_flow_bilinear(map: &MapData, field: &FlowField, x: Fx, y: Fx) -> (Fx, Fx) {
    let cs = map.nav_cell_size();
    let half = cs.mul(Fx::HALF);
    let lx = x.sub(map.origin_x).sub(half);
    let ly = y.sub(map.origin_y).sub(half);
    let x0 = lx.div(cs).to_int_trunc();
    let y0 = ly.div(cs).to_int_trunc();
    let x1 = x0 + 1;
    let y1 = y0 + 1;
    let fx = lx
        .sub(Fx::from_int(x0).mul(cs))
        .div(cs)
        .clamp(Fx::ZERO, Fx::ONE);
    let fy = ly
        .sub(Fx::from_int(y0).mul(cs))
        .div(cs)
        .clamp(Fx::ZERO, Fx::ONE);

    let sample = |sx: i32, sy: i32| -> (Fx, Fx) {
        let cx = sx.clamp(0, (map.nav_width() as i32) - 1) as usize;
        let cy = sy.clamp(0, (map.nav_height() as i32) - 1) as usize;
        let i = map.nav_idx(cx, cy);
        (field.flow_x[i], field.flow_y[i])
    };

    let (x00, y00) = sample(x0, y0);
    let (x10, y10) = sample(x1, y0);
    let (x01, y01) = sample(x0, y1);
    let (x11, y11) = sample(x1, y1);

    let ix0 = lerp_fx(x00, x10, fx);
    let iy0 = lerp_fx(y00, y10, fx);
    let ix1 = lerp_fx(x01, x11, fx);
    let iy1 = lerp_fx(y01, y11, fx);
    (lerp_fx(ix0, ix1, fy), lerp_fx(iy0, iy1, fy))
}

#[inline]
fn lerp_fx(a: Fx, b: Fx, t: Fx) -> Fx {
    a.add(b.sub(a).mul(t))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::map::MapData;

    #[test]
    fn clearance_is_higher_on_ramp_center_than_lip() {
        let map = MapData::sector_09();
        let mut pf = FlowFieldCache::new();
        let center = pf.nav_clearance_at(&map, Fx::from_ratio(184, 10), Fx::from_ratio(184, 10));
        let lip = pf.nav_clearance_at(&map, Fx::from_ratio(214, 10), Fx::from_ratio(154, 10));
        assert!(
            center > lip,
            "ramp centerline clearance {center} should exceed lip {lip}"
        );
        assert!(
            center >= 2,
            "ramp center should have usable clearance, got {center}"
        );
    }

    #[test]
    fn flow_from_basin_to_west_plateau_is_nonzero() {
        let map = MapData::sector_09();
        let mut pf = FlowFieldCache::new();
        let (dx, dy) = pf.flow_direction(
            &map,
            Fx::from_int(-8),
            Fx::from_int(-8),
            Fx::from_int(-40),
            Fx::from_int(-20),
        );
        assert!(dx.0 != 0 || dy.0 != 0);
    }

    #[test]
    fn flow_from_west_plateau_descends_toward_basin() {
        let map = MapData::sector_09();
        let mut pf = FlowFieldCache::new();
        let (dx, dy) = pf.flow_direction_for_unit(
            &map,
            Fx::from_int(-29),
            Fx::from_int(-27),
            Fx::from_int(-6),
            Fx::from_int(-6),
            1,
            Fx::from_ratio(48, 100),
            0,
        );
        assert!(
            dx.0 > 0 && dy.0 > 0,
            "west plateau flow toward basin should head toward the NW ramp, got ({}, {})",
            dx.0,
            dy.0
        );
    }
}
