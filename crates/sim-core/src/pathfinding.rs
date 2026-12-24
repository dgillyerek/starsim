//! Deterministic Flow-Field Pathfinding with LRU cache.
//!
//! Hundreds of RTS units moving toward the same goal share a single integer
//! Dijkstra/BFS integration field instead of running individual A* searches.
//! Automatically invalidates when `map.version` changes (buildings placed/destroyed
//! or editor terrain edited).

use std::collections::VecDeque;

use crate::fixed::Fx;
use crate::map::MapData;

const MAX_CACHED_FIELDS: usize = 16;
const INF_DIST: u32 = u32::MAX / 2;

const DIRS_8: [(i32, i32, u32); 8] = [
    (1, 0, 10),
    (-1, 0, 10),
    (0, 1, 10),
    (0, -1, 10),
    (1, 1, 14),
    (1, -1, 14),
    (-1, 1, 14),
    (-1, -1, 14),
];

struct FlowField {
    goal_gx: i32,
    goal_gy: i32,
    map_version: u32,
    last_used: u64,
    /// Integration distance from each cell to the goal.
    _dist: Vec<u32>,
    /// Best step direction `(dx, dy)` in `{-1, 0, 1}` per cell.
    dir: Vec<(i8, i8)>,
}

pub struct FlowFieldCache {
    fields: Vec<FlowField>,
    clock: u64,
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
        }
    }

    pub fn clear(&mut self) {
        self.fields.clear();
    }

    /// Return a deterministic unit-length steering vector `(dir_x, dir_y)` toward `(tx, ty)`
    /// that navigates around cliffs, chasms, and dynamically stamped buildings.
    pub fn flow_direction(
        &mut self,
        map: &MapData,
        ux: Fx,
        uy: Fx,
        tx: Fx,
        ty: Fx,
    ) -> (Fx, Fx) {
        let (ugx, ugy) = map.world_to_cell(ux, uy);
        let (ggx, ggy) = map.world_to_cell(tx, ty);

        // Same cell or adjacent direct cell -> move straight to exact target coordinates.
        if (ugx - ggx).abs() <= 1 && (ugy - ggy).abs() <= 1 && map.is_walkable_cell(ggx as usize, ggy as usize) {
            return Fx::normalize(tx.sub(ux), ty.sub(uy));
        }

        let (goal_gx, goal_gy) = find_nearest_walkable(map, ggx, ggy);
        self.clock = self.clock.wrapping_add(1);
        let clock = self.clock;

        let found_idx = self.fields.iter().position(|f| {
            f.goal_gx == goal_gx && f.goal_gy == goal_gy && f.map_version == map.version
        });

        let idx = if let Some(i) = found_idx {
            self.fields[i].last_used = clock;
            i
        } else {
            let field = compute_flow_field(map, goal_gx, goal_gy, clock);
            if self.fields.len() >= MAX_CACHED_FIELDS {
                // Evict least-recently-used deterministically.
                let mut oldest_i = 0usize;
                let mut oldest_t = u64::MAX;
                for (i, f) in self.fields.iter().enumerate() {
                    if f.last_used < oldest_t {
                        oldest_t = f.last_used;
                        oldest_i = i;
                    }
                }
                self.fields[oldest_i] = field;
                oldest_i
            } else {
                self.fields.push(field);
                self.fields.len() - 1
            }
        };

        let field = &self.fields[idx];
        let cell_i = map.idx(ugx as usize, ugy as usize);
        let (dx, dy) = field.dir[cell_i];
        if dx == 0 && dy == 0 {
            return Fx::normalize(tx.sub(ux), ty.sub(uy));
        }
        // Aim toward center of the next flow cell so units hug ramps/doors cleanly.
        let ngx = (ugx + dx as i32).clamp(0, (map.width as i32) - 1) as usize;
        let ngy = (ugy + dy as i32).clamp(0, (map.height as i32) - 1) as usize;
        let (wx, wy) = map.cell_center(ngx, ngy);
        Fx::normalize(wx.sub(ux), wy.sub(uy))
    }

    pub fn cached_count(&self) -> usize {
        self.fields.len()
    }
}

fn find_nearest_walkable(map: &MapData, gx: i32, gy: i32) -> (i32, i32) {
    if map.in_bounds(gx, gy) && map.is_walkable_cell(gx as usize, gy as usize) {
        return (gx, gy);
    }
    for radius in 1..=8i32 {
        for dy in -radius..=radius {
            for dx in -radius..=radius {
                if dx.abs() != radius && dy.abs() != radius {
                    continue;
                }
                let nx = gx + dx;
                let ny = gy + dy;
                if map.in_bounds(nx, ny) && map.is_walkable_cell(nx as usize, ny as usize) {
                    return (nx, ny);
                }
            }
        }
    }
    (gx.clamp(0, (map.width as i32) - 1), gy.clamp(0, (map.height as i32) - 1))
}

fn compute_flow_field(map: &MapData, goal_gx: i32, goal_gy: i32, clock: u64) -> FlowField {
    let total = map.width * map.height;
    let mut dist = vec![INF_DIST; total];
    let mut dir = vec![(0i8, 0i8); total];
    let mut queue: VecDeque<(i32, i32)> = VecDeque::with_capacity(256);

    let g_idx = map.idx(goal_gx as usize, goal_gy as usize);
    dist[g_idx] = 0;
    queue.push_back((goal_gx, goal_gy));

    // Deterministic weighted BFS (SPFA-style relaxation with integer costs 10/14).
    while let Some((cx, cy)) = queue.pop_front() {
        let cur_d = dist[map.idx(cx as usize, cy as usize)];
        for &(dx, dy, cost) in &DIRS_8 {
            let nx = cx + dx;
            let ny = cy + dy;
            if !map.in_bounds(nx, ny) || !map.is_walkable_cell(nx as usize, ny as usize) {
                continue;
            }
            // Prevent diagonal corner-cutting through cliffs or building edges.
            if dx != 0 && dy != 0 {
                if !map.is_walkable_cell((cx + dx) as usize, cy as usize)
                    || !map.is_walkable_cell(cx as usize, (cy + dy) as usize)
                {
                    continue;
                }
            }
            let ni = map.idx(nx as usize, ny as usize);
            let nd = cur_d.saturating_add(cost);
            if nd < dist[ni] {
                dist[ni] = nd;
                queue.push_back((nx, ny));
            }
        }
    }

    // Build flow direction vector for each cell by picking the lowest-distance neighbor.
    for gy in 0..map.height as i32 {
        for gx in 0..map.width as i32 {
            let ci = map.idx(gx as usize, gy as usize);
            let mut best_d = dist[ci];
            let mut best_dir = (0i8, 0i8);
            for &(dx, dy, _) in &DIRS_8 {
                let nx = gx + dx;
                let ny = gy + dy;
                if !map.in_bounds(nx, ny) {
                    continue;
                }
                if dx != 0 && dy != 0 {
                    if !map.is_walkable_cell((gx + dx) as usize, gy as usize)
                        || !map.is_walkable_cell(gx as usize, (gy + dy) as usize)
                    {
                        continue;
                    }
                }
                let nd = dist[map.idx(nx as usize, ny as usize)];
                if nd < best_d {
                    best_d = nd;
                    best_dir = (dx as i8, dy as i8);
                }
            }
            dir[ci] = best_dir;
        }
    }

    FlowField {
        goal_gx,
        goal_gy,
        map_version: map.version,
        last_used: clock,
        _dist: dist,
        dir,
    }
}
