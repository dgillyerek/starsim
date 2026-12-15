use crate::fixed::Fx;
use crate::types::{ARENA_HALF_H, ARENA_HALF_W, Unit};

const CELL_SIZE_INT: i32 = 2; // 2.0 world units per cell
const GRID_W: usize = 36; // covers [-36, +36]
const GRID_H: usize = 28; // covers [-28, +28]
const NUM_CELLS: usize = GRID_W * GRID_H;

/// Deterministic fixed-bucket Spatial Hash Grid.
/// Populated in canonical unit-index order every tick so queries always yield
/// units in deterministic order.
pub struct SpatialGrid {
    cells: Vec<Vec<usize>>,
}

impl SpatialGrid {
    pub fn new() -> Self {
        let mut cells = Vec::with_capacity(NUM_CELLS);
        for _ in 0..NUM_CELLS {
            cells.push(Vec::with_capacity(8));
        }
        Self { cells }
    }

    pub fn clear(&mut self) {
        for c in &mut self.cells {
            c.clear();
        }
    }

    #[inline]
    fn coord_to_cell(x: Fx, y: Fx) -> (i32, i32) {
        let half_w = ARENA_HALF_W.to_int_trunc() + 4;
        let half_h = ARENA_HALF_H.to_int_trunc() + 4;
        let gx = ((x.to_int_trunc() + half_w) / CELL_SIZE_INT).clamp(0, (GRID_W as i32) - 1);
        let gy = ((y.to_int_trunc() + half_h) / CELL_SIZE_INT).clamp(0, (GRID_H as i32) - 1);
        (gx, gy)
    }

    pub fn rebuild(&mut self, units: &[Unit]) {
        self.clear();
        for (idx, u) in units.iter().enumerate() {
            if !u.alive {
                continue;
            }
            let (gx, gy) = Self::coord_to_cell(u.x, u.y);
            let cell_idx = (gy as usize) * GRID_W + (gx as usize);
            self.cells[cell_idx].push(idx);
        }
    }

    /// Collect indices of alive units within `radius` (plus unit radii are checked by caller).
    pub fn query_radius(&self, x: Fx, y: Fx, radius: Fx, out: &mut Vec<usize>) {
        out.clear();
        let min_x = x.sub(radius);
        let max_x = x.add(radius);
        let min_y = y.sub(radius);
        let max_y = y.add(radius);

        let (gx0, gy0) = Self::coord_to_cell(min_x, min_y);
        let (gx1, gy1) = Self::coord_to_cell(max_x, max_y);

        for gy in gy0..=gy1 {
            let row = (gy as usize) * GRID_W;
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
