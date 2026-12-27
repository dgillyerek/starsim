//! Deterministic per-team Fog of War grid with cliff-level line of sight.
//!
//! Cell states: `0` = Unexplored, `1` = Explored (shroud), `2` = Currently Visible.

use crate::fixed::Fx;
use crate::map::MapData;
use crate::types::{Building, Unit};

pub const MAX_TEAMS: usize = 8;
pub const FOG_UNEXPLORED: u8 = 0;
pub const FOG_EXPLORED: u8 = 1;
pub const FOG_VISIBLE: u8 = 2;

pub struct FogOfWar {
    pub width: usize,
    pub height: usize,
    grids: Vec<Vec<u8>>,
    active_mask: u8,
}

impl FogOfWar {
    pub fn new(width: usize, height: usize) -> Self {
        let len = width * height;
        let mut grids = Vec::with_capacity(MAX_TEAMS);
        for _ in 0..MAX_TEAMS {
            grids.push(vec![FOG_UNEXPLORED; len]);
        }
        Self {
            width,
            height,
            grids,
            active_mask: 0,
        }
    }

    pub fn resize(&mut self, width: usize, height: usize) {
        self.width = width;
        self.height = height;
        let len = width * height;
        for g in &mut self.grids {
            g.clear();
            g.resize(len, FOG_UNEXPLORED);
        }
        self.active_mask = 0;
    }

    pub fn reset(&mut self) {
        for g in &mut self.grids {
            g.fill(FOG_UNEXPLORED);
        }
        self.active_mask = 0;
    }

    /// Recompute visibility from all alive units and buildings, respecting alliance vision sharing
    /// and cliff elevation (`observer_cliff >= target_cliff`). Only active teams are demoted/updated.
    pub fn update(
        &mut self,
        map: &MapData,
        units: &[Unit],
        buildings: &[Building],
        alliances: &[u8; MAX_TEAMS],
    ) {
        if self.width != map.width || self.height != map.height {
            self.resize(map.width, map.height);
        }
        let mut mask = self.active_mask;
        for u in units {
            if u.alive {
                let t = (u.team as usize).min(MAX_TEAMS - 1);
                mask |= alliances[t] | (1u8 << t);
            }
        }
        for b in buildings {
            if b.alive {
                let t = (b.team as usize).min(MAX_TEAMS - 1);
                mask |= alliances[t] | (1u8 << t);
            }
        }
        self.active_mask = mask;

        let mut m = mask;
        while m != 0 {
            let t = m.trailing_zeros() as usize;
            m &= m - 1;
            for cell in self.grids[t].iter_mut() {
                if *cell == FOG_VISIBLE {
                    *cell = FOG_EXPLORED;
                }
            }
        }

        for u in units {
            if !u.alive {
                continue;
            }
            let sight = u.kind.stats().aggro_range.add(Fx::from_int(3));
            let team = (u.team as usize).min(MAX_TEAMS - 1);
            self.reveal_circle(map, alliances[team] | (1u8 << team), u.x, u.y, sight);
        }
        for b in buildings {
            if !b.alive {
                continue;
            }
            let sight = b.radius.add(Fx::from_int(9));
            let team = (b.team as usize).min(MAX_TEAMS - 1);
            self.reveal_circle(map, alliances[team] | (1u8 << team), b.x, b.y, sight);
        }
    }

    fn reveal_circle(&mut self, map: &MapData, team_mask: u8, wx: Fx, wy: Fx, radius: Fx) {
        let (cgx, cgy) = map.world_to_cell(wx, wy);
        let obs_cliff = map.cells[map.idx(cgx as usize, cgy as usize)].cliff_level;
        let r_cells = (radius.div(map.cell_size).to_int_trunc() + 1).max(1);
        let r_sq = (r_cells as i64) * (r_cells as i64);

        let gx0 = (cgx - r_cells).max(0);
        let gx1 = (cgx + r_cells).min((map.width as i32) - 1);
        let gy0 = (cgy - r_cells).max(0);
        let gy1 = (cgy + r_cells).min((map.height as i32) - 1);

        for gy in gy0..=gy1 {
            let dy = (gy - cgy) as i64;
            let dy2 = dy * dy;
            for gx in gx0..=gx1 {
                let dx = (gx - cgx) as i64;
                let d2 = dx * dx + dy2;
                if d2 > r_sq {
                    continue;
                }
                let ci = map.idx(gx as usize, gy as usize);
                if map.cells[ci].cliff_level > obs_cliff && d2 > 4 {
                    continue;
                }
                let mut m = team_mask;
                while m != 0 {
                    let t = m.trailing_zeros() as usize;
                    m &= m - 1;
                    self.grids[t][ci] = FOG_VISIBLE;
                }
            }
        }
    }

    pub fn is_visible_to(&self, team: u8, map: &MapData, x: Fx, y: Fx) -> bool {
        let t = (team as usize).min(MAX_TEAMS - 1);
        let (gx, gy) = map.world_to_cell(x, y);
        let ci = map.idx(gx as usize, gy as usize);
        self.grids[t].get(ci).copied().unwrap_or(FOG_VISIBLE) == FOG_VISIBLE
    }

    pub fn team_grid(&self, team: u8) -> &[u8] {
        let t = (team as usize).min(MAX_TEAMS - 1);
        &self.grids[t]
    }
}
