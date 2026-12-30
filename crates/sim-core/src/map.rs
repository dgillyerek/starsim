//! Unified tile-grid map format (single source of truth for terrain,
//! walkability, buildability, named regions, and entity placements).

use crate::fixed::Fx;
use crate::json::{parse_json, write_fx, write_json_str};
use crate::props::{
    find_prop_at, prop_def, prop_def_by_slug, props_block_at, props_deck_at, resolve_prop_collision,
    PlacedProp,
};
use crate::terrain::{is_cliff_blocked, oct_dist, terrain_height, BASIN_EDGE_X, PLATEAU_EDGE_X};
use crate::types::{ARENA_HALF_H, ARENA_HALF_W};

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub struct MapCell {
    pub height: Fx,
    pub cliff_level: u8,
    pub walkable: bool,
    pub buildable: bool,
    /// 0 = Basin deck, 1 = Chasm/void, 2 = Ramp/bridge, 3 = Plateau.
    pub terrain_type: u8,
}

#[derive(Clone, Debug)]
pub struct NamedRegion {
    pub name: String,
    pub x: Fx,
    pub y: Fx,
    pub half_w: Fx,
    pub half_h: Fx,
}

impl NamedRegion {
    pub fn contains(&self, x: Fx, y: Fx) -> bool {
        x.sub(self.x).abs() <= self.half_w && y.sub(self.y).abs() <= self.half_h
    }
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
#[repr(u8)]
pub enum PlacedKind {
    Unit = 0,
    Building = 1,
    Resource = 2,
    Obstacle = 3,
}

#[derive(Clone, Debug)]
pub struct PlacedEntity {
    pub entity_type: PlacedKind,
    pub team: u8,
    pub def_id: u16,
    pub x: Fx,
    pub y: Fx,
    pub amount: i32,
}

#[derive(Clone, Debug)]
pub struct MapData {
    pub name: String,
    pub width: usize,
    pub height: usize,
    pub cell_size: Fx,
    pub origin_x: Fx,
    pub origin_y: Fx,
    pub cells: Vec<MapCell>,
    /// Refcount of live buildings blocking each cell.
    pub dynamic_blocked: Vec<u16>,
    /// Bumped whenever static or dynamic walkability changes (invalidates FlowFieldCache).
    pub version: u32,
    /// True once static terrain cells were edited or loaded from a custom map JSON.
    pub custom_terrain: bool,
    pub regions: Vec<NamedRegion>,
    pub spawns: Vec<PlacedEntity>,
    pub props: Vec<PlacedProp>,
}

impl MapData {
    /// Sample Sector 09's exact analytic terrain onto a `60 x 42` cell grid (`cell_size = 2.0`).
    pub fn sector_09() -> Self {
        let cell_size = Fx::from_int(2);
        let width = 60usize; // covers [-60, +60]
        let height = 42usize; // covers [-42, +42]
        let origin_x = ARENA_HALF_W.neg();
        let origin_y = ARENA_HALF_H.neg();

        let mut cells = Vec::with_capacity(width * height);
        for gy in 0..height {
            let y = origin_y
                .add(Fx::from_int(gy as i32).mul(cell_size))
                .add(Fx::ONE);
            for gx in 0..width {
                let x = origin_x
                    .add(Fx::from_int(gx as i32).mul(cell_size))
                    .add(Fx::ONE);
                let h = terrain_height(x, y);
                let blocked = is_cliff_blocked(x, y);
                let od = oct_dist(x, y);
                let (cliff_level, terrain_type) = if blocked {
                    (0u8, 1u8) // chasm/outer void
                } else if h >= Fx::from_ratio(28, 10) {
                    (2u8, 3u8) // high plateau
                } else if h > Fx::from_ratio(2, 10) {
                    (1u8, 2u8) // ramp/bridge
                } else if od <= BASIN_EDGE_X {
                    (1u8, 0u8) // sunken octagon deck
                } else if od >= PLATEAU_EDGE_X {
                    (2u8, 3u8)
                } else {
                    (1u8, 2u8)
                };
                let walkable = !blocked;
                let buildable = walkable && terrain_type != 2;
                cells.push(MapCell {
                    height: h,
                    cliff_level,
                    walkable,
                    buildable,
                    terrain_type,
                });
            }
        }

        let regions = vec![
            NamedRegion {
                name: "WestBase".to_string(),
                x: Fx::from_int(-46),
                y: Fx::ZERO,
                half_w: Fx::from_int(10),
                half_h: Fx::from_int(12),
            },
            NamedRegion {
                name: "EastBase".to_string(),
                x: Fx::from_int(46),
                y: Fx::ZERO,
                half_w: Fx::from_int(10),
                half_h: Fx::from_int(12),
            },
            NamedRegion {
                name: "CenterRelay".to_string(),
                x: Fx::ZERO,
                y: Fx::ZERO,
                half_w: Fx::from_int(16),
                half_h: Fx::from_int(16),
            },
            NamedRegion {
                name: "NWBridge".to_string(),
                x: Fx::from_ratio(-184, 10),
                y: Fx::from_ratio(-184, 10),
                half_w: Fx::from_int(6),
                half_h: Fx::from_int(6),
            },
            NamedRegion {
                name: "NEBridge".to_string(),
                x: Fx::from_ratio(184, 10),
                y: Fx::from_ratio(-184, 10),
                half_w: Fx::from_int(6),
                half_h: Fx::from_int(6),
            },
            NamedRegion {
                name: "SWBridge".to_string(),
                x: Fx::from_ratio(-184, 10),
                y: Fx::from_ratio(184, 10),
                half_w: Fx::from_int(6),
                half_h: Fx::from_int(6),
            },
            NamedRegion {
                name: "SEBridge".to_string(),
                x: Fx::from_ratio(184, 10),
                y: Fx::from_ratio(184, 10),
                half_w: Fx::from_int(6),
                half_h: Fx::from_int(6),
            },
        ];

        Self {
            name: "Sector 09 — Orbital Relay Basin".to_string(),
            width,
            height,
            cell_size,
            origin_x,
            origin_y,
            cells,
            dynamic_blocked: vec![0; width * height],
            version: 1,
            custom_terrain: false,
            regions,
            spawns: Vec::new(),
            props: Vec::new(),
        }
    }

    #[inline]
    pub fn in_bounds(&self, gx: i32, gy: i32) -> bool {
        gx >= 0 && gy >= 0 && (gx as usize) < self.width && (gy as usize) < self.height
    }

    #[inline]
    pub fn idx(&self, gx: usize, gy: usize) -> usize {
        gy * self.width + gx
    }

    #[inline]
    pub fn world_to_cell(&self, x: Fx, y: Fx) -> (i32, i32) {
        let gx = x.sub(self.origin_x).div(self.cell_size).to_int_trunc();
        let gy = y.sub(self.origin_y).div(self.cell_size).to_int_trunc();
        (
            gx.clamp(0, (self.width as i32) - 1),
            gy.clamp(0, (self.height as i32) - 1),
        )
    }

    #[inline]
    pub fn cell_center(&self, gx: usize, gy: usize) -> (Fx, Fx) {
        let half = self.cell_size.mul(Fx::HALF);
        (
            self.origin_x
                .add(Fx::from_int(gx as i32).mul(self.cell_size))
                .add(half),
            self.origin_y
                .add(Fx::from_int(gy as i32).mul(self.cell_size))
                .add(half),
        )
    }

    pub fn terrain_height_at(&self, x: Fx, y: Fx) -> Fx {
        let (gx, gy) = self.world_to_cell(x, y);
        self.cells[self.idx(gx as usize, gy as usize)].height
    }

    pub fn cliff_level_at(&self, x: Fx, y: Fx) -> u8 {
        let (gx, gy) = self.world_to_cell(x, y);
        self.cells[self.idx(gx as usize, gy as usize)].cliff_level
    }

    pub fn is_walkable_cell(&self, gx: usize, gy: usize) -> bool {
        let i = self.idx(gx, gy);
        self.cells[i].walkable && self.dynamic_blocked[i] == 0
    }

    pub fn is_walkable(&self, x: Fx, y: Fx) -> bool {
        if props_block_at(&self.props, x, y) {
            return false;
        }
        if props_deck_at(&self.props, x, y) {
            let (gx, gy) = self.world_to_cell(x, y);
            return self.dynamic_blocked[self.idx(gx as usize, gy as usize)] == 0;
        }
        let (gx, gy) = self.world_to_cell(x, y);
        self.is_walkable_cell(gx as usize, gy as usize)
    }

    pub fn is_buildable(&self, x: Fx, y: Fx) -> bool {
        if props_block_at(&self.props, x, y) || props_deck_at(&self.props, x, y) {
            return false;
        }
        let (gx, gy) = self.world_to_cell(x, y);
        let i = self.idx(gx as usize, gy as usize);
        self.cells[i].buildable && self.dynamic_blocked[i] == 0
    }

    pub fn is_terrain_walkable(&self, x: Fx, y: Fx) -> bool {
        let (gx, gy) = self.world_to_cell(x, y);
        let i = self.idx(gx as usize, gy as usize);
        self.cells[i].walkable
    }

    pub fn set_cell(&mut self, gx: usize, gy: usize, cell: MapCell) {
        if gx >= self.width || gy >= self.height {
            return;
        }
        let i = self.idx(gx, gy);
        self.cells[i] = cell;
        self.custom_terrain = true;
        self.version = self.version.wrapping_add(1);
    }

    pub fn clear_dynamic_blocks(&mut self) {
        self.dynamic_blocked.fill(0);
        self.version = self.version.wrapping_add(1);
    }

    pub fn stamp_building(&mut self, x: Fx, y: Fx, radius: Fx, blocked: bool) {
        let (gx0, gy0) = self.world_to_cell(x.sub(radius), y.sub(radius));
        let (gx1, gy1) = self.world_to_cell(x.add(radius), y.add(radius));
        let mut changed = false;
        for gy in gy0..=gy1 {
            for gx in gx0..=gx1 {
                let (cx, cy) = self.cell_center(gx as usize, gy as usize);
                if Fx::within_dist(cx.sub(x), cy.sub(y), radius.add(Fx::from_ratio(2, 10))) {
                    let i = self.idx(gx as usize, gy as usize);
                    if blocked {
                        self.dynamic_blocked[i] = self.dynamic_blocked[i].saturating_add(1);
                    } else {
                        self.dynamic_blocked[i] = self.dynamic_blocked[i].saturating_sub(1);
                    }
                    changed = true;
                }
            }
        }
        if changed {
            self.version = self.version.wrapping_add(1);
        }
    }

    pub fn find_region(&self, name: &str) -> Option<(usize, &NamedRegion)> {
        self.regions
            .iter()
            .enumerate()
            .find(|(_, r)| r.name == name)
    }

    /// Fine navigation uses 2× subsampled cells (1.0 world units on Sector 09)
    /// while `MapData` JSON / editor cells stay at `cell_size` (typically 2.0).
    #[inline]
    pub fn nav_subsample() -> usize {
        2
    }

    #[inline]
    pub fn nav_width(&self) -> usize {
        self.width * Self::nav_subsample()
    }

    #[inline]
    pub fn nav_height(&self) -> usize {
        self.height * Self::nav_subsample()
    }

    #[inline]
    pub fn nav_cell_size(&self) -> Fx {
        self.cell_size
            .div(Fx::from_int(Self::nav_subsample() as i32))
    }

    #[inline]
    pub fn nav_idx(&self, nx: usize, ny: usize) -> usize {
        ny * self.nav_width() + nx
    }

    #[inline]
    pub fn nav_in_bounds(&self, nx: i32, ny: i32) -> bool {
        nx >= 0 && ny >= 0 && (nx as usize) < self.nav_width() && (ny as usize) < self.nav_height()
    }

    #[inline]
    pub fn world_to_nav(&self, x: Fx, y: Fx) -> (i32, i32) {
        let cs = self.nav_cell_size();
        let nx = x.sub(self.origin_x).div(cs).to_int_trunc();
        let ny = y.sub(self.origin_y).div(cs).to_int_trunc();
        (
            nx.clamp(0, (self.nav_width() as i32) - 1),
            ny.clamp(0, (self.nav_height() as i32) - 1),
        )
    }

    #[inline]
    pub fn nav_cell_center(&self, nx: usize, ny: usize) -> (Fx, Fx) {
        let cs = self.nav_cell_size();
        let half = cs.mul(Fx::HALF);
        (
            self.origin_x.add(Fx::from_int(nx as i32).mul(cs)).add(half),
            self.origin_y.add(Fx::from_int(ny as i32).mul(cs)).add(half),
        )
    }

    /// Static terrain walkability at a world point, ignoring live building stamps.
    /// Bridge decks count as walkable even when the underlying 2D terrain is a chasm.
    pub fn is_terrain_walkable_at(&self, x: Fx, y: Fx) -> bool {
        if props_block_at(&self.props, x, y) {
            return false;
        }
        if props_deck_at(&self.props, x, y) {
            return true;
        }
        if self.custom_terrain {
            self.is_terrain_walkable(x, y)
        } else {
            !crate::terrain::is_cliff_blocked(x, y)
        }
    }

    pub fn props_block_ground(&self, x: Fx, y: Fx) -> bool {
        props_block_at(&self.props, x, y)
    }

    pub fn props_provide_deck(&self, x: Fx, y: Fx) -> bool {
        props_deck_at(&self.props, x, y)
    }

    pub fn resolve_prop_collision(&self, x: Fx, y: Fx, radius: Fx) -> (Fx, Fx) {
        resolve_prop_collision(&self.props, x, y, radius)
    }

    pub fn place_prop(&mut self, def_id: u16, x: Fx, y: Fx, yaw: i32) -> bool {
        if prop_def(def_id).is_none() {
            return false;
        }
        self.props.push(PlacedProp {
            def_id,
            x,
            y,
            yaw: yaw & Fx::ANGLE_MASK,
        });
        self.version = self.version.wrapping_add(1);
        true
    }

    pub fn remove_prop_at(&mut self, x: Fx, y: Fx) -> bool {
        if let Some(idx) = find_prop_at(&self.props, x, y) {
            self.props.remove(idx);
            self.version = self.version.wrapping_add(1);
            true
        } else {
            false
        }
    }

    /// Fine-grid walkability: analytic cliffs on the default Sector 09 map,
    /// painted cells on custom maps, plus dynamic building stamps.
    pub fn is_nav_walkable_world(&self, x: Fx, y: Fx) -> bool {
        if !self.is_terrain_walkable_at(x, y) {
            return false;
        }
        let (gx, gy) = self.world_to_cell(x, y);
        self.dynamic_blocked[self.idx(gx as usize, gy as usize)] == 0
    }

    /// True when a straight segment stays on walkable terrain. Building stamps
    /// are ignored so workers can still close the last meters onto a node or HQ.
    pub fn terrain_segment_clear(&self, x0: Fx, y0: Fx, x1: Fx, y1: Fx) -> bool {
        let dx = x1.sub(x0);
        let dy = y1.sub(y0);
        let dist = Fx::len(dx, dy);
        let steps = dist.to_int_trunc().max(1) * 2;
        for i in 0..=steps {
            let t = Fx::from_ratio(i, steps);
            let x = x0.add(dx.mul(t));
            let y = y0.add(dy.mul(t));
            if !self.is_terrain_walkable_at(x, y) {
                return false;
            }
        }
        true
    }

    pub fn to_json(&self) -> String {
        let mut out = String::with_capacity(self.cells.len() * 14 + 512);
        out.push_str("{\"name\":");
        write_json_str(&mut out, &self.name);
        out.push_str(",\"width\":");
        out.push_str(&self.width.to_string());
        out.push_str(",\"height\":");
        out.push_str(&self.height.to_string());
        out.push_str(",\"cell_size\":");
        write_fx(&mut out, self.cell_size);
        out.push_str(",\"origin_x\":");
        write_fx(&mut out, self.origin_x);
        out.push_str(",\"origin_y\":");
        write_fx(&mut out, self.origin_y);
        // Compact flat stride-5 array: [height, cliff, walkable, buildable, terrain_type, ...]
        out.push_str(",\"cells\":[");
        for (i, c) in self.cells.iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            write_fx(&mut out, c.height);
            out.push(',');
            out.push_str(&c.cliff_level.to_string());
            out.push(',');
            out.push(if c.walkable { '1' } else { '0' });
            out.push(',');
            out.push(if c.buildable { '1' } else { '0' });
            out.push(',');
            out.push_str(&c.terrain_type.to_string());
        }
        out.push_str("],\"regions\":[");
        for (i, r) in self.regions.iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            out.push_str("{\"name\":");
            write_json_str(&mut out, &r.name);
            out.push_str(",\"x\":");
            write_fx(&mut out, r.x);
            out.push_str(",\"y\":");
            write_fx(&mut out, r.y);
            out.push_str(",\"half_w\":");
            write_fx(&mut out, r.half_w);
            out.push_str(",\"half_h\":");
            write_fx(&mut out, r.half_h);
            out.push('}');
        }
        out.push_str("],\"spawns\":[");
        for (i, s) in self.spawns.iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            out.push_str("{\"type\":");
            out.push_str(&(s.entity_type as u8).to_string());
            out.push_str(",\"team\":");
            out.push_str(&s.team.to_string());
            out.push_str(",\"def_id\":");
            out.push_str(&s.def_id.to_string());
            out.push_str(",\"x\":");
            write_fx(&mut out, s.x);
            out.push_str(",\"y\":");
            write_fx(&mut out, s.y);
            out.push_str(",\"amount\":");
            out.push_str(&s.amount.to_string());
            out.push('}');
        }
        out.push_str("],\"props\":[");
        for (i, p) in self.props.iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            out.push_str("{\"def_id\":");
            out.push_str(&p.def_id.to_string());
            if let Some(def) = prop_def(p.def_id) {
                out.push_str(",\"slug\":");
                write_json_str(&mut out, def.slug);
            }
            out.push_str(",\"x\":");
            write_fx(&mut out, p.x);
            out.push_str(",\"y\":");
            write_fx(&mut out, p.y);
            out.push_str(",\"yaw\":");
            out.push_str(&p.yaw.to_string());
            out.push('}');
        }
        out.push_str("]}");
        out
    }

    pub fn from_json(json: &str) -> Result<Self, String> {
        let root = parse_json(json)?;
        let width = root
            .get_u32("width")
            .ok_or_else(|| "map missing 'width'".to_string())? as usize;
        let height = root
            .get_u32("height")
            .ok_or_else(|| "map missing 'height'".to_string())? as usize;
        if width == 0 || height == 0 || width > 256 || height > 256 {
            return Err("invalid map dimensions".to_string());
        }
        let cell_size = root.get_fx("cell_size").unwrap_or(Fx::from_int(2));
        let origin_x = root.get_fx("origin_x").unwrap_or_else(|| {
            cell_size
                .mul(Fx::from_int(width as i32))
                .mul(Fx::HALF)
                .neg()
        });
        let origin_y = root.get_fx("origin_y").unwrap_or_else(|| {
            cell_size
                .mul(Fx::from_int(height as i32))
                .mul(Fx::HALF)
                .neg()
        });
        let flat = root
            .get("cells")
            .and_then(|v| v.as_arr())
            .ok_or_else(|| "map missing 'cells' array".to_string())?;
        let total = width * height;
        if flat.len() != total * 5 {
            return Err(format!(
                "expected {} cell entries, got {}",
                total * 5,
                flat.len()
            ));
        }
        let mut cells = Vec::with_capacity(total);
        for i in 0..total {
            let base = i * 5;
            cells.push(MapCell {
                height: flat[base].as_fx().unwrap_or(Fx::ZERO),
                cliff_level: flat[base + 1].as_u8().unwrap_or(1),
                walkable: flat[base + 2].as_u8().unwrap_or(1) != 0,
                buildable: flat[base + 3].as_u8().unwrap_or(1) != 0,
                terrain_type: flat[base + 4].as_u8().unwrap_or(0),
            });
        }
        let mut regions = Vec::new();
        if let Some(arr) = root.get("regions").and_then(|v| v.as_arr()) {
            for r in arr {
                regions.push(NamedRegion {
                    name: r.get_str("name").unwrap_or("Region").to_string(),
                    x: r.get_fx("x").unwrap_or(Fx::ZERO),
                    y: r.get_fx("y").unwrap_or(Fx::ZERO),
                    half_w: r.get_fx("half_w").unwrap_or(Fx::from_int(5)),
                    half_h: r.get_fx("half_h").unwrap_or(Fx::from_int(5)),
                });
            }
        }
        let mut props = Vec::new();
        if let Some(arr) = root.get("props").and_then(|v| v.as_arr()) {
            for p in arr {
                let def_id = if let Some(id) = p.get_u16("def_id") {
                    id
                } else if let Some(slug) = p.get_str("slug") {
                    match prop_def_by_slug(slug) {
                        Some(def) => def.id,
                        None => continue,
                    }
                } else {
                    continue;
                };
                if prop_def(def_id).is_none() {
                    continue;
                }
                props.push(PlacedProp {
                    def_id,
                    x: p.get_fx("x").unwrap_or(Fx::ZERO),
                    y: p.get_fx("y").unwrap_or(Fx::ZERO),
                    yaw: p.get_i32("yaw").unwrap_or(0) & Fx::ANGLE_MASK,
                });
            }
        }
        let mut spawns = Vec::new();
        if let Some(arr) = root.get("spawns").and_then(|v| v.as_arr()) {
            for s in arr {
                let et = match s.get_u8("type").unwrap_or(0) {
                    1 => PlacedKind::Building,
                    2 => PlacedKind::Resource,
                    3 => PlacedKind::Obstacle,
                    _ => PlacedKind::Unit,
                };
                spawns.push(PlacedEntity {
                    entity_type: et,
                    team: s.get_u8("team").unwrap_or(0),
                    def_id: s.get_u16("def_id").unwrap_or(0),
                    x: s.get_fx("x").unwrap_or(Fx::ZERO),
                    y: s.get_fx("y").unwrap_or(Fx::ZERO),
                    amount: s.get_i32("amount").unwrap_or(1000),
                });
            }
        }
        Ok(Self {
            name: root.get_str("name").unwrap_or("Custom Map").to_string(),
            width,
            height,
            cell_size,
            origin_x,
            origin_y,
            cells,
            dynamic_blocked: vec![0; total],
            version: 1,
            custom_terrain: true,
            regions,
            spawns,
            props,
        })
    }
}
