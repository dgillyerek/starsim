use crate::fixed::Fx;
use crate::types::{Unit, ARENA_HALF_H, ARENA_HALF_W};

const DEFAULT_CELL_SIZE_INT: i32 = 4; // 4.0 world units per cell

/// Deterministic flat CSR Spatial Hash Grid with dynamic map bounds.
/// Eliminates per-bucket heap `Vec`s while preserving canonical unit-index order
/// within each cell via a 2-pass counting sort.
pub struct SpatialGrid {
    origin_x: i32,
    origin_y: i32,
    cell_size: i32,
    grid_w: usize,
    grid_h: usize,
    cell_counts: Vec<u32>,
    cell_offsets: Vec<u32>,
    write_cursor: Vec<u32>,
    sorted_units: Vec<usize>,
    unit_cells: Vec<u32>,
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
        Self {
            origin_x: min_x,
            origin_y: min_y,
            cell_size: cs,
            grid_w: w,
            grid_h: h,
            cell_counts: vec![0; total],
            cell_offsets: vec![0; total + 1],
            write_cursor: vec![0; total],
            sorted_units: Vec::with_capacity(256),
            unit_cells: Vec::with_capacity(256),
        }
    }

    pub fn resize_for_bounds(&mut self, min_x: i32, min_y: i32, max_x: i32, max_y: i32) {
        *self = Self::from_bounds(min_x, min_y, max_x, max_y, self.cell_size);
    }

    pub fn clear(&mut self) {
        self.cell_counts.fill(0);
        self.sorted_units.clear();
        self.unit_cells.clear();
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
        self.cell_counts.fill(0);
        self.unit_cells.clear();
        self.unit_cells.reserve(units.len());

        let mut alive_count = 0usize;
        for u in units {
            if !u.alive {
                self.unit_cells.push(u32::MAX);
                continue;
            }
            let (gx, gy) = self.coord_to_cell(u.x, u.y);
            let cell_idx = (gy as usize) * self.grid_w + (gx as usize);
            self.unit_cells.push(cell_idx as u32);
            self.cell_counts[cell_idx] += 1;
            alive_count += 1;
        }

        let mut sum = 0u32;
        for (i, &c) in self.cell_counts.iter().enumerate() {
            self.cell_offsets[i] = sum;
            self.write_cursor[i] = sum;
            sum += c;
        }
        self.cell_offsets[self.cell_counts.len()] = sum;

        self.sorted_units.resize(alive_count, 0);
        for (idx, &cell_idx) in self.unit_cells.iter().enumerate() {
            if cell_idx == u32::MAX {
                continue;
            }
            let ci = cell_idx as usize;
            let dst = self.write_cursor[ci] as usize;
            self.sorted_units[dst] = idx;
            self.write_cursor[ci] += 1;
        }
    }

    /// Collect indices of alive units within `radius` (exact distances checked by caller).
    pub fn query_radius(&self, x: Fx, y: Fx, radius: Fx, out: &mut Vec<usize>) {
        out.clear();
        if self.sorted_units.is_empty() {
            return;
        }
        let (gx0, gy0) = self.coord_to_cell(x.sub(radius), y.sub(radius));
        let (gx1, gy1) = self.coord_to_cell(x.add(radius), y.add(radius));

        for gy in gy0..=gy1 {
            let row = (gy as usize) * self.grid_w;
            for gx in gx0..=gx1 {
                let ci = row + (gx as usize);
                let start = self.cell_offsets[ci] as usize;
                let end = self.cell_offsets[ci + 1] as usize;
                if start < end {
                    out.extend_from_slice(&self.sorted_units[start..end]);
                }
            }
        }
    }
}

impl Default for SpatialGrid {
    fn default() -> Self {
        Self::new()
    }
}
