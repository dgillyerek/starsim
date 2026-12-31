//! Placeable environment props for custom maps.
//!
//! Footprints are authored in glTF space (`+X` forward, `Y` up, `+Z` right).
//! Simulation ground coordinates map `sim.x = gltf.x` and `sim.y = gltf.z`.
//! The nav grid is 2D, so bridge decks stay walkable even when they visually
//! span a chasm; the surrounding cliff/chasm footprint is blocked.

use crate::fixed::Fx;
use crate::json::write_json_str;

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
#[repr(u8)]
pub enum PropBiome {
    Cryo = 0,
    Rift = 1,
    Mars = 2,
    Preserve = 3,
    Trench = 4,
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub enum PropPathing {
    /// Axis-aligned solid box using half-extents on sim X/Y.
    SolidAabb { half_x: Fx, half_y: Fx },
    /// Circular solid using the given radius.
    SolidCircle { radius: Fx },
    /// Walkable deck corridor; the rest of the AABB is blocked.
    BridgeDeck {
        half_x: Fx,
        half_y: Fx,
        deck_half_y: Fx,
    },
    /// Pillar bases block; the central opening stays passable.
    ArchOpening {
        half_x: Fx,
        half_y: Fx,
        opening_half_y: Fx,
    },
}

#[derive(Copy, Clone, Debug)]
pub struct PropDef {
    pub id: u16,
    pub slug: &'static str,
    pub name: &'static str,
    pub biome: PropBiome,
    pub extent_x: Fx,
    pub extent_y: Fx,
    pub extent_z: Fx,
    pub pathing: PropPathing,
}

#[derive(Copy, Clone, Debug)]
pub struct PlacedProp {
    pub def_id: u16,
    pub x: Fx,
    pub y: Fx,
    /// Facing in `0..4096` angle units (`0` = `+X`).
    pub yaw: i32,
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub enum PropSample {
    None,
    Blocked,
    Deck,
}

pub const PROP_COUNT: usize = 12;

pub const PROP_DEFS: [PropDef; PROP_COUNT] = [
    PropDef {
        id: 0,
        slug: "env_cryo_outpost_bunker",
        name: "Cryo Outpost Bunker",
        biome: PropBiome::Cryo,
        extent_x: Fx::from_ratio(1020, 100),
        extent_y: Fx::from_ratio(1014, 100),
        extent_z: Fx::from_ratio(702, 100),
        pathing: PropPathing::SolidAabb {
            half_x: Fx::from_ratio(510, 100),
            half_y: Fx::from_ratio(507, 100),
        },
    },
    PropDef {
        id: 1,
        slug: "env_cryo_dish_ruin",
        name: "Cryo Dish Ruin",
        biome: PropBiome::Cryo,
        extent_x: Fx::from_ratio(1007, 100),
        extent_y: Fx::from_ratio(1060, 100),
        extent_z: Fx::from_ratio(879, 100),
        pathing: PropPathing::SolidAabb {
            half_x: Fx::from_ratio(504, 100),
            half_y: Fx::from_ratio(530, 100),
        },
    },
    PropDef {
        id: 2,
        slug: "env_cryo_bridge_and_cliff",
        name: "Cryo Bridge and Cliff",
        biome: PropBiome::Cryo,
        extent_x: Fx::from_ratio(1600, 100),
        extent_y: Fx::from_ratio(1373, 100),
        extent_z: Fx::from_ratio(1080, 100),
        pathing: PropPathing::BridgeDeck {
            half_x: Fx::from_int(8),
            half_y: Fx::from_ratio(6865, 1000),
            deck_half_y: Fx::from_ratio(24, 10),
        },
    },
    PropDef {
        id: 3,
        slug: "env_rift_bio_spire",
        name: "Rift Bio Spire",
        biome: PropBiome::Rift,
        extent_x: Fx::from_ratio(899, 100),
        extent_y: Fx::from_ratio(900, 100),
        extent_z: Fx::from_ratio(731, 100),
        pathing: PropPathing::SolidCircle {
            radius: Fx::from_ratio(45, 10),
        },
    },
    PropDef {
        id: 4,
        slug: "env_rift_chasm_bridge",
        name: "Rift Chasm Bridge",
        biome: PropBiome::Rift,
        extent_x: Fx::from_ratio(1600, 100),
        extent_y: Fx::from_ratio(708, 100),
        extent_z: Fx::from_ratio(603, 100),
        pathing: PropPathing::BridgeDeck {
            half_x: Fx::from_int(8),
            half_y: Fx::from_ratio(354, 100),
            deck_half_y: Fx::from_ratio(16, 10),
        },
    },
    PropDef {
        id: 5,
        slug: "env_rift_chitin_arch",
        name: "Rift Chitin Arch",
        biome: PropBiome::Rift,
        extent_x: Fx::from_ratio(761, 100),
        extent_y: Fx::from_int(14),
        extent_z: Fx::from_ratio(890, 100),
        pathing: PropPathing::ArchOpening {
            half_x: Fx::from_ratio(3806, 1000),
            half_y: Fx::from_int(7),
            opening_half_y: Fx::from_ratio(16, 10),
        },
    },
    PropDef {
        id: 6,
        slug: "env_mars_launch_gantry",
        name: "Mars Launch Gantry",
        biome: PropBiome::Mars,
        extent_x: Fx::from_ratio(1404, 100),
        extent_y: Fx::from_ratio(1472, 100),
        extent_z: Fx::from_ratio(1450, 100),
        pathing: PropPathing::SolidAabb {
            half_x: Fx::from_ratio(66, 10),
            half_y: Fx::from_ratio(66, 10),
        },
    },
    PropDef {
        id: 7,
        slug: "env_mars_airlock_dome",
        name: "Mars Airlock Dome",
        biome: PropBiome::Mars,
        extent_x: Fx::from_ratio(1351, 100),
        extent_y: Fx::from_ratio(1277, 100),
        extent_z: Fx::from_ratio(607, 100),
        pathing: PropPathing::SolidCircle {
            radius: Fx::from_ratio(62, 10),
        },
    },
    PropDef {
        id: 8,
        slug: "env_preserve_axiom_spire",
        name: "Preserve Axiom Spire",
        biome: PropBiome::Preserve,
        extent_x: Fx::from_ratio(990, 100),
        extent_y: Fx::from_ratio(940, 100),
        extent_z: Fx::from_ratio(1670, 100),
        pathing: PropPathing::SolidAabb {
            half_x: Fx::from_ratio(46, 10),
            half_y: Fx::from_ratio(46, 10),
        },
    },
    PropDef {
        id: 9,
        slug: "env_preserve_dome_and_gate",
        name: "Preserve Dome and Gate",
        biome: PropBiome::Preserve,
        extent_x: Fx::from_int(16),
        extent_y: Fx::from_int(14),
        extent_z: Fx::from_ratio(905, 100),
        pathing: PropPathing::SolidAabb {
            half_x: Fx::from_ratio(76, 10),
            half_y: Fx::from_ratio(68, 10),
        },
    },
    PropDef {
        id: 10,
        slug: "env_trench_chitin_ribs",
        name: "Trench Chitin Ribs",
        biome: PropBiome::Trench,
        extent_x: Fx::from_ratio(1551, 100),
        extent_y: Fx::from_ratio(1180, 100),
        extent_z: Fx::from_ratio(1030, 100),
        pathing: PropPathing::SolidAabb {
            half_x: Fx::from_ratio(74, 10),
            half_y: Fx::from_ratio(56, 10),
        },
    },
    PropDef {
        id: 11,
        slug: "env_trench_spore_pillar",
        name: "Trench Spore Pillar",
        biome: PropBiome::Trench,
        extent_x: Fx::from_ratio(948, 100),
        extent_y: Fx::from_ratio(1005, 100),
        extent_z: Fx::from_ratio(1213, 100),
        pathing: PropPathing::SolidCircle {
            radius: Fx::from_ratio(46, 10),
        },
    },
];

pub fn prop_def(id: u16) -> Option<&'static PropDef> {
    PROP_DEFS.iter().find(|d| d.id == id)
}

pub fn prop_def_by_slug(slug: &str) -> Option<&'static PropDef> {
    PROP_DEFS.iter().find(|d| d.slug == slug)
}

pub fn prop_catalog_json() -> String {
    let mut out = String::from("{\"props\":[");
    for (i, def) in PROP_DEFS.iter().enumerate() {
        if i > 0 {
            out.push(',');
        }
        out.push_str("{\"id\":");
        out.push_str(&def.id.to_string());
        out.push_str(",\"slug\":");
        write_json_str(&mut out, def.slug);
        out.push_str(",\"name\":");
        write_json_str(&mut out, def.name);
        out.push_str(",\"biome\":");
        write_json_str(
            &mut out,
            match def.biome {
                PropBiome::Cryo => "cryo",
                PropBiome::Rift => "rift",
                PropBiome::Mars => "mars",
                PropBiome::Preserve => "preserve",
                PropBiome::Trench => "trench",
            },
        );
        out.push_str(",\"extent_x\":");
        crate::json::write_fx(&mut out, def.extent_x);
        out.push_str(",\"extent_y\":");
        crate::json::write_fx(&mut out, def.extent_y);
        out.push_str(",\"extent_z\":");
        crate::json::write_fx(&mut out, def.extent_z);
        out.push('}');
    }
    out.push_str("]}");
    out
}

#[inline]
fn world_to_local(prop: &PlacedProp, x: Fx, y: Fx) -> (Fx, Fx) {
    let dx = x.sub(prop.x);
    let dy = y.sub(prop.y);
    let (s, c) = Fx::sin_cos(prop.yaw);
    // Inverse yaw: rotate world offset by -yaw so local +X stays the prop forward axis.
    (dx.mul(c).add(dy.mul(s)), dy.mul(c).sub(dx.mul(s)))
}

#[inline]
fn local_to_world(prop: &PlacedProp, lx: Fx, ly: Fx) -> (Fx, Fx) {
    let (s, c) = Fx::sin_cos(prop.yaw);
    (
        prop.x.add(lx.mul(c).sub(ly.mul(s))),
        prop.y.add(lx.mul(s).add(ly.mul(c))),
    )
}

#[inline]
fn abs_le(v: Fx, limit: Fx) -> bool {
    v.abs() <= limit
}

pub fn sample_prop(prop: &PlacedProp, x: Fx, y: Fx) -> PropSample {
    let Some(def) = prop_def(prop.def_id) else {
        return PropSample::None;
    };
    let (lx, ly) = world_to_local(prop, x, y);
    match def.pathing {
        PropPathing::SolidAabb { half_x, half_y } => {
            if abs_le(lx, half_x) && abs_le(ly, half_y) {
                PropSample::Blocked
            } else {
                PropSample::None
            }
        }
        PropPathing::SolidCircle { radius } => {
            if Fx::within_dist(lx, ly, radius) {
                PropSample::Blocked
            } else {
                PropSample::None
            }
        }
        PropPathing::BridgeDeck {
            half_x,
            half_y,
            deck_half_y,
        } => {
            if !abs_le(lx, half_x) || !abs_le(ly, half_y) {
                PropSample::None
            } else if abs_le(ly, deck_half_y) {
                PropSample::Deck
            } else {
                PropSample::Blocked
            }
        }
        PropPathing::ArchOpening {
            half_x,
            half_y,
            opening_half_y,
        } => {
            if !abs_le(lx, half_x) || !abs_le(ly, half_y) {
                PropSample::None
            } else if abs_le(ly, opening_half_y) {
                PropSample::None
            } else {
                PropSample::Blocked
            }
        }
    }
}

pub fn sample_props(props: &[PlacedProp], x: Fx, y: Fx) -> PropSample {
    let mut deck = false;
    for prop in props {
        match sample_prop(prop, x, y) {
            PropSample::Blocked => return PropSample::Blocked,
            PropSample::Deck => deck = true,
            PropSample::None => {}
        }
    }
    if deck {
        PropSample::Deck
    } else {
        PropSample::None
    }
}

pub fn props_block_at(props: &[PlacedProp], x: Fx, y: Fx) -> bool {
    sample_props(props, x, y) == PropSample::Blocked
}

pub fn props_deck_at(props: &[PlacedProp], x: Fx, y: Fx) -> bool {
    sample_props(props, x, y) == PropSample::Deck
}

fn push_out_of_circle(x: Fx, y: Fx, cx: Fx, cy: Fx, min_r: Fx) -> (Fx, Fx) {
    let dx = x.sub(cx);
    let dy = y.sub(cy);
    if !Fx::within_dist(dx, dy, min_r) {
        return (x, y);
    }
    let d = Fx::len(dx, dy);
    if d.0 <= 2 {
        (cx.add(min_r), cy)
    } else {
        let push = min_r.sub(d);
        (x.add(dx.mul(push).div(d)), y.add(dy.mul(push).div(d)))
    }
}

fn push_out_of_aabb_local(lx: Fx, ly: Fx, half_x: Fx, half_y: Fx, radius: Fx) -> (Fx, Fx) {
    let inf_x = half_x.add(radius);
    let inf_y = half_y.add(radius);
    if !abs_le(lx, inf_x) || !abs_le(ly, inf_y) {
        return (lx, ly);
    }
    let dx = inf_x.sub(lx.abs());
    let dy = inf_y.sub(ly.abs());
    if dx < dy {
        let sx = if lx.0 >= 0 { inf_x } else { inf_x.neg() };
        (sx, ly)
    } else {
        let sy = if ly.0 >= 0 { inf_y } else { inf_y.neg() };
        (lx, sy)
    }
}

fn resolve_bridge_local(
    lx: Fx,
    ly: Fx,
    half_x: Fx,
    half_y: Fx,
    deck_half_y: Fx,
    radius: Fx,
) -> (Fx, Fx) {
    let inf_x = half_x.add(radius);
    let inf_y = half_y.add(radius);
    if !abs_le(lx, inf_x) || !abs_le(ly, inf_y) {
        return (lx, ly);
    }
    let deck_limit = deck_half_y.sub(radius).max(Fx::ZERO);
    let on_deck = abs_le(lx, half_x.sub(radius).max(Fx::ZERO)) && abs_le(ly, deck_limit);
    if on_deck {
        return (lx, ly);
    }
    // Prefer staying on the deck corridor when the hull still overlaps it.
    if abs_le(lx, half_x) && abs_le(ly, deck_half_y.add(radius)) {
        let clamped_y = if ly.0 >= 0 { deck_limit } else { deck_limit.neg() };
        let clamped_x = lx.clamp(half_x.neg(), half_x);
        return (clamped_x, clamped_y);
    }
    push_out_of_aabb_local(lx, ly, half_x, half_y, radius)
}

fn resolve_arch_local(
    lx: Fx,
    ly: Fx,
    half_x: Fx,
    half_y: Fx,
    opening_half_y: Fx,
    radius: Fx,
) -> (Fx, Fx) {
    let pillar_inner = opening_half_y;
    let pillar_outer = half_y;
    let mut out_x = lx;
    let mut out_y = ly;
    for sign in [1, -1] {
        let cy = if sign > 0 {
            pillar_inner.add(pillar_outer).mul(Fx::HALF)
        } else {
            pillar_inner.add(pillar_outer).mul(Fx::HALF).neg()
        };
        let half_py = pillar_outer.sub(pillar_inner).mul(Fx::HALF);
        let (px, py) = push_out_of_aabb_local(out_x, out_y.sub(cy), half_x, half_py, radius);
        out_x = px;
        out_y = py.add(cy);
    }
    (out_x, out_y)
}

pub fn resolve_prop_collision(props: &[PlacedProp], x: Fx, y: Fx, radius: Fx) -> (Fx, Fx) {
    let mut nx = x;
    let mut ny = y;
    for prop in props {
        let Some(def) = prop_def(prop.def_id) else {
            continue;
        };
        match def.pathing {
            PropPathing::SolidCircle { radius: prop_r } => {
                let (sx, sy) = push_out_of_circle(nx, ny, prop.x, prop.y, prop_r.add(radius));
                nx = sx;
                ny = sy;
            }
            PropPathing::SolidAabb { half_x, half_y } => {
                let (lx, ly) = world_to_local(prop, nx, ny);
                let (rx, ry) = push_out_of_aabb_local(lx, ly, half_x, half_y, radius);
                let (wx, wy) = local_to_world(prop, rx, ry);
                nx = wx;
                ny = wy;
            }
            PropPathing::BridgeDeck {
                half_x,
                half_y,
                deck_half_y,
            } => {
                let (lx, ly) = world_to_local(prop, nx, ny);
                let (rx, ry) = resolve_bridge_local(lx, ly, half_x, half_y, deck_half_y, radius);
                let (wx, wy) = local_to_world(prop, rx, ry);
                nx = wx;
                ny = wy;
            }
            PropPathing::ArchOpening {
                half_x,
                half_y,
                opening_half_y,
            } => {
                let (lx, ly) = world_to_local(prop, nx, ny);
                let (rx, ry) = resolve_arch_local(lx, ly, half_x, half_y, opening_half_y, radius);
                let (wx, wy) = local_to_world(prop, rx, ry);
                nx = wx;
                ny = wy;
            }
        }
    }
    (nx, ny)
}

pub fn prop_contains_point(prop: &PlacedProp, x: Fx, y: Fx) -> bool {
    sample_prop(prop, x, y) != PropSample::None
        || prop_def(prop.def_id)
            .map(|def| {
                let (lx, ly) = world_to_local(prop, x, y);
                abs_le(lx, def.extent_x.mul(Fx::HALF)) && abs_le(ly, def.extent_y.mul(Fx::HALF))
            })
            .unwrap_or(false)
}

pub fn find_prop_at(props: &[PlacedProp], x: Fx, y: Fx) -> Option<usize> {
    props
        .iter()
        .enumerate()
        .rev()
        .find(|(_, p)| prop_contains_point(p, x, y))
        .map(|(i, _)| i)
}
