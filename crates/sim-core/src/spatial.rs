use crate::fixed::Fx;
use crate::types::{ARENA_HALF_H, ARENA_HALF_W, Unit};

const DEFAULT_CELL_SIZE_INT: i32 = 4; // 4.0 world units per cell

/// Deterministic fixed-bucket Spatial Hash Grid with dynamic map bounds.
/// Populated in canonical unit-index order every tick so queries always yield
/// units in deterministic order.
pub struct SpatialGrid {
    origin_x: i32,
    origin_y: i32,
    cell_size: i32,
    grid_w: usize,
    grid_h: usize,
    cells: Vec<Vec<usize>>,
}

impl SpatialGrid {
    pub fn new() -> Self {
        Self::from_bounds(
            -ARENA_HALF_W.to_int_trunc() - 8,
            -ARENA_HALF_H.to_int_trunc() - 8,
            ARENA_HALF_W.to_int_trunc() + 28,
            ARENA_HALF_H.to_int_trunc() + 28,
            DEFAULT_CELL_SIZE_INT,
        )
    }

    pub fn from_bounds(min_x: i32, min_y: i32, max_x: i32, max_y: i32, cell_size: i32) -> Self {
        let cs = cell_size.max(1);
        let w = (((max_x - min_x).max(cs) + cs - 1) / cs).max(4) as usize;
        let h = (((max_y - min_y).max(cs) + cs - 1) / cs).max(4) as usize;
        let total = w * h;
        let mut cells = Vec::with_capacity(total);
        for _ in 0..total {
            cells.push(Vec::with_capacity(8));
        }
        Self {
            origin_x: min_x,
            origin_y: min_y,
            cell_size: cs,
            grid_w: w,
            grid_h: h,
            cells,
        }
    }

    pub fn resize_for_bounds(&mut self, min_x: i32, min_y: i32, max_x: i32, max_y: i32) {
        *self = Self::from_bounds(min_x, min_y, max_x, max_y, self.cell_size);
    }

    pub fn clear(&mut self) {
        for c in &mut self.cells {
            c.clear();
        }
    }

    #[inline]
    fn coord_to_cell(&self, x: Fx, y: Fx) -> (i32, i32) {
        let gx = ((x.to_int_trunc() - self.origin_x) / self.cell_size)
            .clamp(0, (self.grid_w as i32) - 1);
        let gy = ((y.to_int_trunc() - self.origin_y) / self.cell_size)
            .clamp(0, (self.grid_h as i32) - 1);
        (gx, gy)
    }

    pub fn rebuild(&mut self, units: &[Unit]) {
        self.clear();
        for (idx, u) in units.iter().enumerate() {
            if !u.alive {
                continue;
            }
            let (gx, gy) = self.coord_to_cell(u.x, u.y);
            let cell_idx = (gy as usize) * self.grid_w + (gx as usize);
            self.cells[cell_idx].push(idx);
        }
    }

    /// Collect indices of alive units within `radius` (exact distances checked by caller).
    pub fn query_radius(&self, x: Fx, y: Fx, radius: Fx, out: &mut Vec<usize>) {
        out.clear();
        let min_x = x.sub(radius);
        let max_x = x.add(radius);
        let min_y = y.sub(radius);
        let max_y = y.add(radius);

        let (gx0, gy0) = self.coord_to_cell(min_x, min_y);
        let (gx1, gy1) = self.coord_to_cell(max_x, max_y);

        for gy in gy0..=gy1 {
            let row = (gy as usize) * self.grid_w;
            for gx in gx0..=gx1 {
                let cell = &self.cells[row + (gx as usize)];
                out.extend_from_slice(cell);
            }
        }
    }
}

impl Default for SpatialGrid {
    fn default() -> Self {
        Self::new()
    }
}
