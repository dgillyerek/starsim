//! Custom-game scripting layer:
//! Declarative JSON `TriggerEngine` (`Event + Conditions -> Actions`).

use crate::fixed::Fx;
use crate::json::{parse_json, write_fx, write_json_str};
use crate::map::MapData;
use crate::types::{Order, ResourceKind, TeamEconomy, Unit, UnitKind};

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub enum CmpOp {
    Eq,
    Ne,
    Lt,
    Le,
    Gt,
    Ge,
}

impl CmpOp {
    fn from_str(s: &str) -> Self {
        match s {
            "==" | "eq" => Self::Eq,
            "!=" | "ne" => Self::Ne,
            "<" | "lt" => Self::Lt,
            "<=" | "le" => Self::Le,
            ">" | "gt" => Self::Gt,
            _ => Self::Ge,
        }
    }

    fn as_str(self) -> &'static str {
        match self {
            Self::Eq => "==",
            Self::Ne => "!=",
            Self::Lt => "<",
            Self::Le => "<=",
            Self::Gt => ">",
            Self::Ge => ">=",
        }
    }

    fn eval(self, lhs: i32, rhs: i32) -> bool {
        match self {
            Self::Eq => lhs == rhs,
            Self::Ne => lhs != rhs,
            Self::Lt => lhs < rhs,
            Self::Le => lhs <= rhs,
            Self::Gt => lhs > rhs,
            Self::Ge => lhs >= rhs,
        }
    }
}

#[derive(Clone, Debug)]
pub enum TriggerEvent {
    OnGameStart,
    OnTickInterval(u32),
    OnUnitDied,
    OnBuildingDestroyed,
}

#[derive(Clone, Debug)]
pub enum TriggerCondition {
    RegionUnitCount {
        region: String,
        team: u8,
        op: CmpOp,
        count: i32,
    },
    TeamResource {
        team: u8,
        kind: u8,
        op: CmpOp,
        amount: i32,
    },
    VariableCompare {
        name: String,
        op: CmpOp,
        value: i32,
    },
    TickAtLeast(u32),
    AliveUnitCount {
        team: u8,
        op: CmpOp,
        count: i32,
    },
}

#[derive(Clone, Debug)]
pub enum TriggerAction {
    SpawnUnit {
        team: u8,
        unit_def_id: u16,
        x: Fx,
        y: Fx,
        count: u8,
    },
    OrderAttackMove {
        team: u8,
        from_region: String,
        to_x: Fx,
        to_y: Fx,
    },
    ModifyResource {
        team: u8,
        kind: u8,
        delta: i32,
    },
    SetVariable {
        name: String,
        value: i32,
    },
    AddVariable {
        name: String,
        delta: i32,
    },
    DisplayBanner {
        text: String,
    },
    EndGame {
        winner_team: u8,
    },
}

#[derive(Clone, Debug)]
pub struct Trigger {
    pub id: u32,
    pub name: String,
    pub enabled: bool,
    pub repeat: bool,
    pub fired: bool,
    pub event: TriggerEvent,
    pub conditions: Vec<TriggerCondition>,
    pub actions: Vec<TriggerAction>,
}

#[derive(Clone, Debug, Default)]
pub struct TriggerEngine {
    pub triggers: Vec<Trigger>,
    pub variables: Vec<(String, i32)>,
}

pub struct ScriptHostOutput {
    pub banner: Option<String>,
    pub end_game_winner: Option<u8>,
}

impl TriggerEngine {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn clear(&mut self) {
        self.triggers.clear();
        self.variables.clear();
    }

    pub fn get_var(&self, name: &str) -> i32 {
        self.variables
            .iter()
            .find(|(k, _)| k == name)
            .map(|(_, v)| *v)
            .unwrap_or(0)
    }

    pub fn set_var(&mut self, name: &str, value: i32) {
        if let Some(entry) = self.variables.iter_mut().find(|(k, _)| k == name) {
            entry.1 = value;
        } else {
            self.variables.push((name.to_string(), value));
        }
    }

    pub fn evaluate_tick(
        &mut self,
        tick: u32,
        map: &MapData,
        units: &mut Vec<Unit>,
        economies: &mut [TeamEconomy],
        next_unit_id: &mut u32,
        had_unit_death: bool,
        had_building_destroyed: bool,
    ) -> ScriptHostOutput {
        let mut out = ScriptHostOutput {
            banner: None,
            end_game_winner: None,
        };
        if self.triggers.is_empty() {
            return out;
        }

        let count = self.triggers.len();
        for ti in 0..count {
            let trig = &self.triggers[ti];
            if !trig.enabled || (!trig.repeat && trig.fired) {
                continue;
            }
            let event_ok = match trig.event {
                TriggerEvent::OnGameStart => tick == 1,
                TriggerEvent::OnTickInterval(n) => n > 0 && tick % n == 0,
                TriggerEvent::OnUnitDied => had_unit_death,
                TriggerEvent::OnBuildingDestroyed => had_building_destroyed,
            };
            if !event_ok {
                continue;
            }

            let mut conds_ok = true;
            for cond in &trig.conditions {
                let ok = match cond {
                    TriggerCondition::RegionUnitCount {
                        region,
                        team,
                        op,
                        count,
                    } => {
                        let actual = if let Some((_, reg)) = map.find_region(region) {
                            units
                                .iter()
                                .filter(|u| u.alive && u.team == *team && reg.contains(u.x, u.y))
                                .count() as i32
                        } else {
                            0
                        };
                        op.eval(actual, *count)
                    }
                    TriggerCondition::TeamResource {
                        team,
                        kind,
                        op,
                        amount,
                    } => {
                        let eco = &economies[(*team as usize).min(economies.len() - 1)];
                        let val = match kind {
                            0 => eco.alloy,
                            1 => eco.flux,
                            _ => eco.resonance,
                        };
                        op.eval(val, *amount)
                    }
                    TriggerCondition::VariableCompare { name, op, value } => {
                        op.eval(self.get_var(name), *value)
                    }
                    TriggerCondition::TickAtLeast(min_t) => tick >= *min_t,
                    TriggerCondition::AliveUnitCount { team, op, count } => {
                        let actual = units
                            .iter()
                            .filter(|u| u.alive && u.team == *team)
                            .count() as i32;
                        op.eval(actual, *count)
                    }
                };
                if !ok {
                    conds_ok = false;
                    break;
                }
            }
            if !conds_ok {
                continue;
            }

            self.triggers[ti].fired = true;
            let action_len = self.triggers[ti].actions.len();
            for ai in 0..action_len {
                match &self.triggers[ti].actions[ai] {
                    TriggerAction::SpawnUnit {
                        team,
                        unit_def_id,
                        x,
                        y,
                        count,
                    } => {
                        let Some(kind) = UnitKind::from_u8((*unit_def_id).min(255) as u8) else {
                            continue;
                        };
                        let z = map.terrain_height_at(*x, *y);
                        for k in 0..*count {
                            let off = Fx::from_ratio((k as i32) * 5, 10);
                            let uid = *next_unit_id;
                            *next_unit_id = next_unit_id.wrapping_add(1);
                            units.push(Unit::new(uid, *team, kind, x.add(off), *y, z, 0));
                        }
                    }
                    TriggerAction::OrderAttackMove {
                        team,
                        from_region,
                        to_x,
                        to_y,
                    } => {
                        if let Some((_, reg)) = map.find_region(from_region) {
                            for u in units.iter_mut() {
                                if u.alive && u.team == *team && reg.contains(u.x, u.y) {
                                    u.order = Order::AttackMove { x: *to_x, y: *to_y };
                                }
                            }
                        }
                    }
                    TriggerAction::ModifyResource { team, kind, delta } => {
                        let ti_e = (*team as usize).min(economies.len() - 1);
                        let rk = ResourceKind::from_u8(*kind).unwrap_or(ResourceKind::Alloy);
                        economies[ti_e].add_resource(rk, *delta);
                    }
                    TriggerAction::SetVariable { name, value } => {
                        let k = name.clone();
                        let v = *value;
                        self.set_var(&k, v);
                    }
                    TriggerAction::AddVariable { name, delta } => {
                        let k = name.clone();
                        let d = *delta;
                        let cur = self.get_var(&k);
                        self.set_var(&k, cur.saturating_add(d));
                    }
                    TriggerAction::DisplayBanner { text } => {
                        out.banner = Some(text.clone());
                    }
                    TriggerAction::EndGame { winner_team } => {
                        out.end_game_winner = Some(*winner_team);
                    }
                }
            }
        }
        out
    }

    pub fn from_json(json: &str) -> Result<Self, String> {
        let root = parse_json(json)?;
        let arr = root
            .get("triggers")
            .and_then(|v| v.as_arr())
            .ok_or_else(|| "missing 'triggers' array".to_string())?;
        let mut engine = TriggerEngine::new();
        for (idx, item) in arr.iter().enumerate() {
            let ev_obj = item.get("event");
            let event = if let Some(ev) = ev_obj {
                match ev.get_str("type").unwrap_or("OnTickInterval") {
                    "OnGameStart" => TriggerEvent::OnGameStart,
                    "OnUnitDied" => TriggerEvent::OnUnitDied,
                    "OnBuildingDestroyed" => TriggerEvent::OnBuildingDestroyed,
                    _ => TriggerEvent::OnTickInterval(ev.get_u32("ticks").unwrap_or(60)),
                }
            } else {
                TriggerEvent::OnTickInterval(60)
            };

            let mut conditions = Vec::new();
            if let Some(carr) = item.get("conditions").and_then(|v| v.as_arr()) {
                for c in carr {
                    match c.get_str("type").unwrap_or("") {
                        "RegionUnitCount" => conditions.push(TriggerCondition::RegionUnitCount {
                            region: c.get_str("region").unwrap_or("CenterRelay").to_string(),
                            team: c.get_u8("team").unwrap_or(0),
                            op: CmpOp::from_str(c.get_str("op").unwrap_or(">=")),
                            count: c.get_i32("count").unwrap_or(1),
                        }),
                        "TeamResource" => conditions.push(TriggerCondition::TeamResource {
                            team: c.get_u8("team").unwrap_or(0),
                            kind: c.get_u8("kind").unwrap_or(0),
                            op: CmpOp::from_str(c.get_str("op").unwrap_or(">=")),
                            amount: c.get_i32("amount").unwrap_or(0),
                        }),
                        "VariableCompare" => conditions.push(TriggerCondition::VariableCompare {
                            name: c.get_str("name").unwrap_or("x").to_string(),
                            op: CmpOp::from_str(c.get_str("op").unwrap_or("==")),
                            value: c.get_i32("value").unwrap_or(0),
                        }),
                        "TickAtLeast" => {
                            conditions.push(TriggerCondition::TickAtLeast(c.get_u32("tick").unwrap_or(0)))
                        }
                        "AliveUnitCount" => conditions.push(TriggerCondition::AliveUnitCount {
                            team: c.get_u8("team").unwrap_or(0),
                            op: CmpOp::from_str(c.get_str("op").unwrap_or(">=")),
                            count: c.get_i32("count").unwrap_or(1),
                        }),
                        _ => {}
                    }
                }
            }

            let mut actions = Vec::new();
            if let Some(aarr) = item.get("actions").and_then(|v| v.as_arr()) {
                for a in aarr {
                    match a.get_str("type").unwrap_or("") {
                        "SpawnUnit" => actions.push(TriggerAction::SpawnUnit {
                            team: a.get_u8("team").unwrap_or(1),
                            unit_def_id: a.get_u16("unit_def_id").unwrap_or(0),
                            x: a.get_fx("x").unwrap_or(Fx::ZERO),
                            y: a.get_fx("y").unwrap_or(Fx::ZERO),
                            count: a.get_u8("count").unwrap_or(1),
                        }),
                        "OrderAttackMove" => actions.push(TriggerAction::OrderAttackMove {
                            team: a.get_u8("team").unwrap_or(1),
                            from_region: a.get_str("from_region").unwrap_or("CenterRelay").to_string(),
                            to_x: a.get_fx("to_x").unwrap_or(Fx::ZERO),
                            to_y: a.get_fx("to_y").unwrap_or(Fx::ZERO),
                        }),
                        "ModifyResource" => actions.push(TriggerAction::ModifyResource {
                            team: a.get_u8("team").unwrap_or(0),
                            kind: a.get_u8("kind").unwrap_or(0),
                            delta: a.get_i32("delta").unwrap_or(50),
                        }),
                        "SetVariable" => actions.push(TriggerAction::SetVariable {
                            name: a.get_str("name").unwrap_or("x").to_string(),
                            value: a.get_i32("value").unwrap_or(0),
                        }),
                        "AddVariable" => actions.push(TriggerAction::AddVariable {
                            name: a.get_str("name").unwrap_or("x").to_string(),
                            delta: a.get_i32("delta").unwrap_or(1),
                        }),
                        "DisplayBanner" => actions.push(TriggerAction::DisplayBanner {
                            text: a.get_str("text").unwrap_or("").to_string(),
                        }),
                        "EndGame" => actions.push(TriggerAction::EndGame {
                            winner_team: a.get_u8("winner_team").unwrap_or(0),
                        }),
                        _ => {}
                    }
                }
            }

            engine.triggers.push(Trigger {
                id: item.get_u32("id").unwrap_or(idx as u32 + 1),
                name: item.get_str("name").unwrap_or("Trigger").to_string(),
                enabled: item.get_bool("enabled").unwrap_or(true),
                repeat: item.get_bool("repeat").unwrap_or(false),
                fired: false,
                event,
                conditions,
                actions,
            });
        }
        Ok(engine)
    }

    pub fn to_json(&self) -> String {
        let mut out = String::with_capacity(512);
        out.push_str("{\"triggers\":[");
        for (i, t) in self.triggers.iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            out.push_str("{\"id\":");
            out.push_str(&t.id.to_string());
            out.push_str(",\"name\":");
            write_json_str(&mut out, &t.name);
            out.push_str(",\"enabled\":");
            out.push_str(if t.enabled { "true" } else { "false" });
            out.push_str(",\"repeat\":");
            out.push_str(if t.repeat { "true" } else { "false" });
            out.push_str(",\"event\":");
            match t.event {
                TriggerEvent::OnGameStart => out.push_str("{\"type\":\"OnGameStart\"}"),
                TriggerEvent::OnUnitDied => out.push_str("{\"type\":\"OnUnitDied\"}"),
                TriggerEvent::OnBuildingDestroyed => {
                    out.push_str("{\"type\":\"OnBuildingDestroyed\"}")
                }
                TriggerEvent::OnTickInterval(n) => {
                    out.push_str("{\"type\":\"OnTickInterval\",\"ticks\":");
                    out.push_str(&n.to_string());
                    out.push('}');
                }
            }
            out.push_str(",\"conditions\":[");
            for (ci, c) in t.conditions.iter().enumerate() {
                if ci > 0 {
                    out.push(',');
                }
                match c {
                    TriggerCondition::RegionUnitCount { region, team, op, count } => {
                        out.push_str("{\"type\":\"RegionUnitCount\",\"region\":");
                        write_json_str(&mut out, region);
                        out.push_str(",\"team\":");
                        out.push_str(&team.to_string());
                        out.push_str(",\"op\":");
                        write_json_str(&mut out, op.as_str());
                        out.push_str(",\"count\":");
                        out.push_str(&count.to_string());
                        out.push('}');
                    }
                    TriggerCondition::TeamResource { team, kind, op, amount } => {
                        out.push_str("{\"type\":\"TeamResource\",\"team\":");
                        out.push_str(&team.to_string());
                        out.push_str(",\"kind\":");
                        out.push_str(&kind.to_string());
                        out.push_str(",\"op\":");
                        write_json_str(&mut out, op.as_str());
                        out.push_str(",\"amount\":");
                        out.push_str(&amount.to_string());
                        out.push('}');
                    }
                    TriggerCondition::VariableCompare { name, op, value } => {
                        out.push_str("{\"type\":\"VariableCompare\",\"name\":");
                        write_json_str(&mut out, name);
                        out.push_str(",\"op\":");
                        write_json_str(&mut out, op.as_str());
                        out.push_str(",\"value\":");
                        out.push_str(&value.to_string());
                        out.push('}');
                    }
                    TriggerCondition::TickAtLeast(tk) => {
                        out.push_str("{\"type\":\"TickAtLeast\",\"tick\":");
                        out.push_str(&tk.to_string());
                        out.push('}');
                    }
                    TriggerCondition::AliveUnitCount { team, op, count } => {
                        out.push_str("{\"type\":\"AliveUnitCount\",\"team\":");
                        out.push_str(&team.to_string());
                        out.push_str(",\"op\":");
                        write_json_str(&mut out, op.as_str());
                        out.push_str(",\"count\":");
                        out.push_str(&count.to_string());
                        out.push('}');
                    }
                }
            }
            out.push_str("],\"actions\":[");
            for (ai, a) in t.actions.iter().enumerate() {
                if ai > 0 {
                    out.push(',');
                }
                match a {
                    TriggerAction::SpawnUnit { team, unit_def_id, x, y, count } => {
                        out.push_str("{\"type\":\"SpawnUnit\",\"team\":");
                        out.push_str(&team.to_string());
                        out.push_str(",\"unit_def_id\":");
                        out.push_str(&unit_def_id.to_string());
                        out.push_str(",\"x\":");
                        write_fx(&mut out, *x);
                        out.push_str(",\"y\":");
                        write_fx(&mut out, *y);
                        out.push_str(",\"count\":");
                        out.push_str(&count.to_string());
                        out.push('}');
                    }
                    TriggerAction::OrderAttackMove { team, from_region, to_x, to_y } => {
                        out.push_str("{\"type\":\"OrderAttackMove\",\"team\":");
                        out.push_str(&team.to_string());
                        out.push_str(",\"from_region\":");
                        write_json_str(&mut out, from_region);
                        out.push_str(",\"to_x\":");
                        write_fx(&mut out, *to_x);
                        out.push_str(",\"to_y\":");
                        write_fx(&mut out, *to_y);
                        out.push('}');
                    }
                    TriggerAction::ModifyResource { team, kind, delta } => {
                        out.push_str("{\"type\":\"ModifyResource\",\"team\":");
                        out.push_str(&team.to_string());
                        out.push_str(",\"kind\":");
                        out.push_str(&kind.to_string());
                        out.push_str(",\"delta\":");
                        out.push_str(&delta.to_string());
                        out.push('}');
                    }
                    TriggerAction::SetVariable { name, value } => {
                        out.push_str("{\"type\":\"SetVariable\",\"name\":");
                        write_json_str(&mut out, name);
                        out.push_str(",\"value\":");
                        out.push_str(&value.to_string());
                        out.push('}');
                    }
                    TriggerAction::AddVariable { name, delta } => {
                        out.push_str("{\"type\":\"AddVariable\",\"name\":");
                        write_json_str(&mut out, name);
                        out.push_str(",\"delta\":");
                        out.push_str(&delta.to_string());
                        out.push('}');
                    }
                    TriggerAction::DisplayBanner { text } => {
                        out.push_str("{\"type\":\"DisplayBanner\",\"text\":");
                        write_json_str(&mut out, text);
                        out.push('}');
                    }
                    TriggerAction::EndGame { winner_team } => {
                        out.push_str("{\"type\":\"EndGame\",\"winner_team\":");
                        out.push_str(&winner_team.to_string());
                        out.push('}');
                    }
                }
            }
            out.push_str("]}");
        }
        out.push_str("]}");
        out
    }
}
