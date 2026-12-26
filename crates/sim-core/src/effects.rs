//! Composable "Mini-SC2" Effect & Behavior system.
//!
//! Instead of hardcoding every ability in a giant `match` inside `cmd_ability`,
//! abilities are expressed as deterministic trees of `EffectDef` and `BehaviorDef`
//! primitives that can be authored or overridden in JSON mod/map bundles.

use crate::combat::apply_damage;
use crate::fixed::Fx;
use crate::json::{write_fx, write_json_str, JsonValue};
use crate::spatial::SpatialGrid;
use crate::terrain::{resolve_cliff_collision, terrain_height};
use crate::types::{
    AttackPhase, GroundZone, SimEvent, SimEventKind, TeamEconomy, Unit, UnitKind, ZoneKind,
    ARENA_HALF_H, ARENA_HALF_W,
};

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct BehaviorDef {
    pub id: u16,
    pub duration_ticks: u16,
    /// Percentage speed multiplier (100 = normal, 145 = +45%, 65 = -35%).
    pub speed_mult_pct: i16,
    /// Percentage weapon cooldown multiplier (100 = normal, 65 = faster).
    pub rof_mult_pct: i16,
    /// Percentage incoming damage multiplier (100 = normal, 55 = -45% dmg taken).
    pub damage_taken_pct: i16,
    /// If true, silences abilities & clears buffs (e.g. EMP).
    pub silence: bool,
    /// Optional periodic aura emitted while active.
    pub emit_zone: Option<ZoneKind>,
    pub emit_zone_radius: Fx,
}

impl Default for BehaviorDef {
    fn default() -> Self {
        Self {
            id: 0,
            duration_ticks: 180,
            speed_mult_pct: 100,
            rof_mult_pct: 100,
            damage_taken_pct: 100,
            silence: false,
            emit_zone: None,
            emit_zone_radius: Fx::ZERO,
        }
    }
}

impl BehaviorDef {
    pub fn from_json(v: &JsonValue) -> Result<Self, String> {
        let emit_zone = v.get_str("emit_zone").and_then(parse_zone_kind);
        Ok(Self {
            id: v.get_u16("id").unwrap_or(0),
            duration_ticks: v.get_u16("duration_ticks").unwrap_or(180),
            speed_mult_pct: v.get_i32("speed_mult_pct").unwrap_or(100) as i16,
            rof_mult_pct: v.get_i32("rof_mult_pct").unwrap_or(100) as i16,
            damage_taken_pct: v.get_i32("damage_taken_pct").unwrap_or(100) as i16,
            silence: v.get_bool("silence").unwrap_or(false),
            emit_zone,
            emit_zone_radius: v.get_fx("emit_zone_radius").unwrap_or(Fx::ZERO),
        })
    }

    pub fn write_json(&self, out: &mut String) {
        out.push_str("{\"id\":");
        out.push_str(&self.id.to_string());
        out.push_str(",\"duration_ticks\":");
        out.push_str(&self.duration_ticks.to_string());
        out.push_str(",\"speed_mult_pct\":");
        out.push_str(&self.speed_mult_pct.to_string());
        out.push_str(",\"rof_mult_pct\":");
        out.push_str(&self.rof_mult_pct.to_string());
        out.push_str(",\"damage_taken_pct\":");
        out.push_str(&self.damage_taken_pct.to_string());
        out.push_str(",\"silence\":");
        out.push_str(if self.silence { "true" } else { "false" });
        if let Some(z) = self.emit_zone {
            out.push_str(",\"emit_zone\":");
            write_json_str(out, zone_kind_name(z));
            out.push_str(",\"emit_zone_radius\":");
            write_fx(out, self.emit_zone_radius);
        }
        out.push('}');
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct ActiveBehavior {
    pub def: BehaviorDef,
    pub ticks_left: u16,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum EffectDef {
    Damage {
        amount: Fx,
        ignore_armor: bool,
        shield_only: bool,
    },
    AreaSearch {
        radius: Fx,
        enemies_only: bool,
        max_targets: u8,
        child: Box<EffectDef>,
    },
    ApplyBehavior {
        behavior: BehaviorDef,
    },
    SpawnUnit {
        unit_def_id: u16,
        count: u8,
        cap_per_team: u16,
    },
    CreateZone {
        kind: ZoneKind,
        radius: Fx,
        duration_ticks: u16,
        clamp_range: Fx,
    },
    DashOrTeleport {
        max_dist: Fx,
        ignore_cliffs: bool,
        pounce_ticks: u16,
    },
    ResetWeaponCooldown,
    RestoreShield {
        amount: Fx,
    },
    ToggleFormMode,
    Composite(Vec<EffectDef>),
}

impl EffectDef {
    pub fn from_json(v: &JsonValue) -> Result<Self, String> {
        let kind = v
            .get_str("type")
            .ok_or_else(|| "effect missing 'type'".to_string())?;
        match kind {
            "Damage" => Ok(EffectDef::Damage {
                amount: v.get_fx("amount").unwrap_or(Fx::from_int(10)),
                ignore_armor: v.get_bool("ignore_armor").unwrap_or(false),
                shield_only: v.get_bool("shield_only").unwrap_or(false),
            }),
            "AreaSearch" => {
                let child_val = v
                    .get("child")
                    .ok_or_else(|| "AreaSearch missing 'child'".to_string())?;
                Ok(EffectDef::AreaSearch {
                    radius: v.get_fx("radius").unwrap_or(Fx::from_int(3)),
                    enemies_only: v.get_bool("enemies_only").unwrap_or(true),
                    max_targets: v.get_u8("max_targets").unwrap_or(32),
                    child: Box::new(EffectDef::from_json(child_val)?),
                })
            }
            "ApplyBehavior" => {
                let b_val = v
                    .get("behavior")
                    .ok_or_else(|| "ApplyBehavior missing 'behavior'".to_string())?;
                Ok(EffectDef::ApplyBehavior {
                    behavior: BehaviorDef::from_json(b_val)?,
                })
            }
            "SpawnUnit" => Ok(EffectDef::SpawnUnit {
                unit_def_id: v.get_u16("unit_def_id").unwrap_or(6),
                count: v.get_u8("count").unwrap_or(1),
                cap_per_team: v.get_u16("cap_per_team").unwrap_or(24),
            }),
            "CreateZone" => {
                let z = v
                    .get_str("kind")
                    .and_then(parse_zone_kind)
                    .unwrap_or(ZoneKind::BioBloom);
                Ok(EffectDef::CreateZone {
                    kind: z,
                    radius: v.get_fx("radius").unwrap_or(Fx::from_int(3)),
                    duration_ticks: v.get_u16("duration_ticks").unwrap_or(270),
                    clamp_range: v.get_fx("clamp_range").unwrap_or(Fx::ZERO),
                })
            }
            "DashOrTeleport" => Ok(EffectDef::DashOrTeleport {
                max_dist: v.get_fx("max_dist").unwrap_or(Fx::from_ratio(42, 10)),
                ignore_cliffs: v.get_bool("ignore_cliffs").unwrap_or(false),
                pounce_ticks: v.get_u16("pounce_ticks").unwrap_or(0),
            }),
            "ResetWeaponCooldown" => Ok(EffectDef::ResetWeaponCooldown),
            "RestoreShield" => Ok(EffectDef::RestoreShield {
                amount: v.get_fx("amount").unwrap_or(Fx::from_int(15)),
            }),
            "ToggleFormMode" => Ok(EffectDef::ToggleFormMode),
            "Composite" => {
                let arr = v
                    .get("effects")
                    .and_then(|x| x.as_arr())
                    .ok_or_else(|| "Composite missing 'effects' array".to_string())?;
                let mut list = Vec::with_capacity(arr.len());
                for item in arr {
                    list.push(EffectDef::from_json(item)?);
                }
                Ok(EffectDef::Composite(list))
            }
            other => Err(format!("unknown effect type '{}'", other)),
        }
    }

    pub fn write_json(&self, out: &mut String) {
        match self {
            EffectDef::Damage {
                amount,
                ignore_armor,
                shield_only,
            } => {
                out.push_str("{\"type\":\"Damage\",\"amount\":");
                write_fx(out, *amount);
                out.push_str(",\"ignore_armor\":");
                out.push_str(if *ignore_armor { "true" } else { "false" });
                out.push_str(",\"shield_only\":");
                out.push_str(if *shield_only { "true" } else { "false" });
                out.push('}');
            }
            EffectDef::AreaSearch {
                radius,
                enemies_only,
                max_targets,
                child,
            } => {
                out.push_str("{\"type\":\"AreaSearch\",\"radius\":");
                write_fx(out, *radius);
                out.push_str(",\"enemies_only\":");
                out.push_str(if *enemies_only { "true" } else { "false" });
                out.push_str(",\"max_targets\":");
                out.push_str(&max_targets.to_string());
                out.push_str(",\"child\":");
                child.write_json(out);
                out.push('}');
            }
            EffectDef::ApplyBehavior { behavior } => {
                out.push_str("{\"type\":\"ApplyBehavior\",\"behavior\":");
                behavior.write_json(out);
                out.push('}');
            }
            EffectDef::SpawnUnit {
                unit_def_id,
                count,
                cap_per_team,
            } => {
                out.push_str("{\"type\":\"SpawnUnit\",\"unit_def_id\":");
                out.push_str(&unit_def_id.to_string());
                out.push_str(",\"count\":");
                out.push_str(&count.to_string());
                out.push_str(",\"cap_per_team\":");
                out.push_str(&cap_per_team.to_string());
                out.push('}');
            }
            EffectDef::CreateZone {
                kind,
                radius,
                duration_ticks,
                clamp_range,
            } => {
                out.push_str("{\"type\":\"CreateZone\",\"kind\":");
                write_json_str(out, zone_kind_name(*kind));
                out.push_str(",\"radius\":");
                write_fx(out, *radius);
                out.push_str(",\"duration_ticks\":");
                out.push_str(&duration_ticks.to_string());
                out.push_str(",\"clamp_range\":");
                write_fx(out, *clamp_range);
                out.push('}');
            }
            EffectDef::DashOrTeleport {
                max_dist,
                ignore_cliffs,
                pounce_ticks,
            } => {
                out.push_str("{\"type\":\"DashOrTeleport\",\"max_dist\":");
                write_fx(out, *max_dist);
                out.push_str(",\"ignore_cliffs\":");
                out.push_str(if *ignore_cliffs { "true" } else { "false" });
                out.push_str(",\"pounce_ticks\":");
                out.push_str(&pounce_ticks.to_string());
                out.push('}');
            }
            EffectDef::ResetWeaponCooldown => {
                out.push_str("{\"type\":\"ResetWeaponCooldown\"}");
            }
            EffectDef::RestoreShield { amount } => {
                out.push_str("{\"type\":\"RestoreShield\",\"amount\":");
                write_fx(out, *amount);
                out.push('}');
            }
            EffectDef::ToggleFormMode => {
                out.push_str("{\"type\":\"ToggleFormMode\"}");
            }
            EffectDef::Composite(list) => {
                out.push_str("{\"type\":\"Composite\",\"effects\":[");
                for (i, item) in list.iter().enumerate() {
                    if i > 0 {
                        out.push(',');
                    }
                    item.write_json(out);
                }
                out.push_str("]}");
            }
        }
    }
}

pub fn zone_kind_name(k: ZoneKind) -> &'static str {
    match k {
        ZoneKind::BioBloom => "BioBloom",
        ZoneKind::PhalanxAura => "PhalanxAura",
        ZoneKind::RelayAura => "RelayAura",
        ZoneKind::FaradayAura => "FaradayAura",
        ZoneKind::SanctuaryAura => "SanctuaryAura",
    }
}

pub fn parse_zone_kind(s: &str) -> Option<ZoneKind> {
    match s {
        "BioBloom" => Some(ZoneKind::BioBloom),
        "PhalanxAura" => Some(ZoneKind::PhalanxAura),
        "RelayAura" => Some(ZoneKind::RelayAura),
        "FaradayAura" => Some(ZoneKind::FaradayAura),
        "SanctuaryAura" => Some(ZoneKind::SanctuaryAura),
        _ => None,
    }
}

/// Execution context passed to the deterministic effect interpreter.
pub struct EffectContext<'a> {
    pub caster_idx: usize,
    pub target_idx: Option<usize>,
    pub target_x: Fx,
    pub target_y: Fx,
    pub cancel_backswing: bool,
    pub units: &'a mut Vec<Unit>,
    pub zones: &'a mut Vec<GroundZone>,
    pub economies: &'a [TeamEconomy],
    pub kill_counts: &'a mut [u32],
    pub events: &'a mut Vec<SimEvent>,
    pub grid: &'a SpatialGrid,
    pub next_unit_id: &'a mut u32,
    pub scratch_neighbors: &'a mut Vec<usize>,
}

/// Deterministically execute an `EffectDef` tree.
pub fn execute_effect(effect: &EffectDef, ctx: &mut EffectContext<'_>, depth: u8) {
    if depth > 8 || ctx.caster_idx >= ctx.units.len() {
        return;
    }
    let src_team = ctx.units[ctx.caster_idx].team;
    let src_x = ctx.units[ctx.caster_idx].x;
    let src_y = ctx.units[ctx.caster_idx].y;

    match effect {
        EffectDef::Composite(list) => {
            for child in list {
                execute_effect(child, ctx, depth + 1);
            }
        }
        EffectDef::Damage {
            amount,
            ignore_armor,
            shield_only,
        } => {
            let ti = ctx.target_idx.unwrap_or(ctx.caster_idx);
            if ti >= ctx.units.len() || !ctx.units[ti].alive {
                return;
            }
            if *shield_only {
                ctx.units[ti].shield = ctx.units[ti].shield.sub(*amount).max(Fx::ZERO);
            } else if *ignore_armor {
                let mut dmg = *amount;
                let u = &mut ctx.units[ti];
                if u.shield.0 > 0 {
                    let absorb = u.shield.min(dmg);
                    u.shield = u.shield.sub(absorb);
                    dmg = dmg.sub(absorb);
                }
                u.hp = u.hp.sub(dmg);
                if u.hp.0 <= 0 {
                    u.hp = Fx::ZERO;
                    u.alive = false;
                    let killer = (src_team as usize).min(ctx.kill_counts.len() - 1);
                    ctx.kill_counts[killer] = ctx.kill_counts[killer].saturating_add(1);
                    ctx.events.push(SimEvent {
                        kind: SimEventKind::UnitDied,
                        team: u.team,
                        x: u.x,
                        y: u.y,
                        tx: u.x,
                        ty: u.y,
                        radius: u.kind.stats().radius,
                        value: Fx::from_int(u.kind as i32),
                    });
                }
            } else {
                let attacker_id = ctx.units[ctx.caster_idx].id;
                apply_damage(
                    ti,
                    *amount,
                    ctx.units,
                    ctx.economies,
                    ctx.events,
                    ctx.kill_counts,
                    attacker_id,
                );
            }
        }
        EffectDef::AreaSearch {
            radius,
            enemies_only,
            max_targets,
            child,
        } => {
            let center_x = ctx.target_idx.map(|i| ctx.units[i].x).unwrap_or(src_x);
            let center_y = ctx.target_idx.map(|i| ctx.units[i].y).unwrap_or(src_y);
            // Collect deterministically via SpatialGrid, then sort by unit id.
            let mut candidates: Vec<usize> = Vec::new();
            ctx.grid
                .query_radius(center_x, center_y, *radius, ctx.scratch_neighbors);
            for &ui in ctx.scratch_neighbors.iter() {
                if ui >= ctx.units.len() || !ctx.units[ui].alive {
                    continue;
                }
                let u = &ctx.units[ui];
                if *enemies_only && u.team == src_team {
                    continue;
                }
                if !*enemies_only && u.team != src_team {
                    continue;
                }
                if Fx::within_dist(u.x.sub(center_x), u.y.sub(center_y), *radius) {
                    candidates.push(ui);
                }
            }
            candidates.sort_by_key(|&i| ctx.units[i].id);
            let limit = (*max_targets as usize).min(candidates.len());
            let prev_target = ctx.target_idx;
            for &ui in &candidates[..limit] {
                ctx.target_idx = Some(ui);
                execute_effect(child, ctx, depth + 1);
            }
            ctx.target_idx = prev_target;
        }
        EffectDef::ApplyBehavior { behavior } => {
            let ti = ctx.target_idx.unwrap_or(ctx.caster_idx);
            if ti >= ctx.units.len() || !ctx.units[ti].alive {
                return;
            }
            let u = &mut ctx.units[ti];
            if behavior.silence {
                u.buff_ticks = 0;
                u.emp_silenced_ticks = u.emp_silenced_ticks.max(behavior.duration_ticks);
            } else {
                u.buff_ticks = u.buff_ticks.max(behavior.duration_ticks);
            }
            // Replace or append active behavior by id for clean stacking.
            if let Some(existing) = u
                .active_behaviors
                .iter_mut()
                .find(|b| b.def.id == behavior.id && behavior.id != 0)
            {
                existing.ticks_left = existing.ticks_left.max(behavior.duration_ticks);
                existing.def = behavior.clone();
            } else if u.active_behaviors.len() < 8 {
                u.active_behaviors.push(ActiveBehavior {
                    def: behavior.clone(),
                    ticks_left: behavior.duration_ticks,
                });
            }
        }
        EffectDef::SpawnUnit {
            unit_def_id,
            count,
            cap_per_team,
        } => {
            let Some(kind) = UnitKind::from_u8((*unit_def_id).min(255) as u8) else {
                return;
            };
            let existing = ctx
                .units
                .iter()
                .filter(|u| u.alive && u.team == src_team && u.kind == kind)
                .count();
            let allowed = (*cap_per_team as usize)
                .saturating_sub(existing)
                .min(*count as usize);
            let gz = terrain_height(src_x, src_y);
            for k in 0..allowed {
                let offset = Fx::from_ratio((k as i32) * 4, 10);
                let uid = *ctx.next_unit_id;
                *ctx.next_unit_id = ctx.next_unit_id.wrapping_add(1);
                let u = Unit::new(uid, src_team, kind, src_x.add(offset), src_y, gz, 0);
                ctx.units.push(u);
            }
        }
        EffectDef::CreateZone {
            kind,
            radius,
            duration_ticks,
            clamp_range,
        } => {
            let (zx, zy) = if clamp_range.0 > 0 {
                let dx = ctx.target_x.sub(src_x);
                let dy = ctx.target_y.sub(src_y);
                if Fx::within_dist(dx, dy, *clamp_range) {
                    (ctx.target_x, ctx.target_y)
                } else {
                    let (nx, ny) = Fx::normalize(dx, dy);
                    (
                        src_x.add(nx.mul(*clamp_range)),
                        src_y.add(ny.mul(*clamp_range)),
                    )
                }
            } else {
                (src_x, src_y)
            };
            let gz = terrain_height(zx, zy);
            ctx.zones.push(GroundZone {
                kind: *kind,
                team: src_team,
                x: zx,
                y: zy,
                z: gz,
                radius: *radius,
                ticks_left: *duration_ticks,
            });
        }
        EffectDef::DashOrTeleport {
            max_dist,
            ignore_cliffs,
            pounce_ticks,
        } => {
            let u = &mut ctx.units[ctx.caster_idx];
            let old_x = u.x;
            let old_y = u.y;
            let dx = ctx.target_x.sub(old_x);
            let dy = ctx.target_y.sub(old_y);
            let dist = Fx::len(dx, dy);
            let (dest_x, dest_y) = if *pounce_ticks > 0 {
                if dist <= *max_dist {
                    (ctx.target_x, ctx.target_y)
                } else {
                    let (nx, ny) = Fx::normalize(dx, dy);
                    (old_x.add(nx.mul(*max_dist)), old_y.add(ny.mul(*max_dist)))
                }
            } else {
                let (nx, ny) = Fx::normalize(dx, dy);
                let (dir_x, dir_y) = if nx.0 == 0 && ny.0 == 0 {
                    Fx::sin_cos(u.facing)
                } else {
                    (nx, ny)
                };
                (
                    old_x.add(dir_x.mul(*max_dist)),
                    old_y.add(dir_y.mul(*max_dist)),
                )
            };
            let r = u.kind.stats().radius;
            let mut nx = dest_x.clamp(ARENA_HALF_W.sub(r).neg(), ARENA_HALF_W.sub(r));
            let mut ny = dest_y.clamp(ARENA_HALF_H.sub(r).neg(), ARENA_HALF_H.sub(r));
            if !*ignore_cliffs {
                (nx, ny) = resolve_cliff_collision(nx, ny, r);
            }
            u.x = nx;
            u.y = ny;
            u.z = terrain_height(nx, ny);
            if *pounce_ticks > 0 {
                u.prev_x = old_x;
                u.prev_y = old_y;
                u.prev_z = terrain_height(old_x, old_y);
                u.pounce_ticks = (*pounce_ticks).min(255) as u8;
            } else {
                u.prev_x = nx;
                u.prev_y = ny;
                u.prev_z = u.z;
            }
            if ctx.cancel_backswing {
                u.attack_phase = AttackPhase::Ready;
            }
        }
        EffectDef::ResetWeaponCooldown => {
            ctx.units[ctx.caster_idx].weapon_cooldown = 0;
        }
        EffectDef::RestoreShield { amount } => {
            let ti = ctx.target_idx.unwrap_or(ctx.caster_idx);
            if ti < ctx.units.len() && ctx.units[ti].alive {
                let u = &mut ctx.units[ti];
                let max_s = u.kind.stats().max_shield;
                u.shield = u.shield.add(*amount).min(max_s);
            }
        }
        EffectDef::ToggleFormMode => {
            let u = &mut ctx.units[ctx.caster_idx];
            u.form_mode = if u.form_mode == 0 { 1 } else { 0 };
        }
    }
}
