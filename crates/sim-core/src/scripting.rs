//! Custom-game scripting layer:
//! - Tier 1: Declarative JSON `TriggerEngine` (`Event + Conditions -> Actions`).
//! - Tier 2: Deterministic, fuel-metered `ScriptVm` running a compact integer
//!   mini-language inside the 60 Hz tick without external dependencies.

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

            let actions = self.triggers[ti].actions.clone();
            self.triggers[ti].fired = true;
            for act in actions {
                match act {
                    TriggerAction::SpawnUnit {
                        team,
                        unit_def_id,
                        x,
                        y,
                        count,
                    } => {
                        let Some(kind) = UnitKind::from_u8(unit_def_id.min(255) as u8) else {
                            continue;
                        };
                        let z = map.terrain_height_at(x, y);
                        for k in 0..count {
                            let off = Fx::from_ratio((k as i32) * 5, 10);
                            let uid = *next_unit_id;
                            *next_unit_id = next_unit_id.wrapping_add(1);
                            units.push(Unit::new(uid, team, kind, x.add(off), y, z, 0));
                        }
                    }
                    TriggerAction::OrderAttackMove {
                        team,
                        from_region,
                        to_x,
                        to_y,
                    } => {
                        if let Some((_, reg)) = map.find_region(&from_region) {
                            for u in units.iter_mut() {
                                if u.alive && u.team == team && reg.contains(u.x, u.y) {
                                    u.order = Order::AttackMove { x: to_x, y: to_y };
                                }
                            }
                        }
                    }
                    TriggerAction::ModifyResource { team, kind, delta } => {
                        let ti_e = (team as usize).min(economies.len() - 1);
                        let rk = ResourceKind::from_u8(kind).unwrap_or(ResourceKind::Alloy);
                        economies[ti_e].add_resource(rk, delta);
                    }
                    TriggerAction::SetVariable { name, value } => {
                        self.set_var(&name, value);
                    }
                    TriggerAction::AddVariable { name, delta } => {
                        let cur = self.get_var(&name);
                        self.set_var(&name, cur.saturating_add(delta));
                    }
                    TriggerAction::DisplayBanner { text } => {
                        out.banner = Some(text);
                    }
                    TriggerAction::EndGame { winner_team } => {
                        out.end_game_winner = Some(winner_team);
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

// ============================================================================
// Tier 2 — Deterministic, Fuel-Metered Script VM (statement-oriented mini-lang)
// ============================================================================

#[derive(Clone, Debug)]
enum ScriptStmt {
    If {
        lhs: ScriptExpr,
        op: CmpOp,
        rhs: ScriptExpr,
        body: Vec<ScriptStmt>,
    },
    While {
        lhs: ScriptExpr,
        op: CmpOp,
        rhs: ScriptExpr,
        body: Vec<ScriptStmt>,
    },
    SetVar {
        slot: ScriptExpr,
        val: ScriptExpr,
    },
    Spawn {
        team: ScriptExpr,
        def_id: ScriptExpr,
        x10: ScriptExpr,
        y10: ScriptExpr,
    },
    AddRes {
        team: ScriptExpr,
        kind: ScriptExpr,
        amount: ScriptExpr,
    },
    Victory {
        team: ScriptExpr,
    },
}

#[derive(Clone, Debug)]
enum ScriptExpr {
    Int(i32),
    Tick,
    GetVar(Box<ScriptExpr>),
    RegionCount(Box<ScriptExpr>, Box<ScriptExpr>),
    Add(Box<ScriptExpr>, Box<ScriptExpr>),
    Sub(Box<ScriptExpr>, Box<ScriptExpr>),
    Mod(Box<ScriptExpr>, Box<ScriptExpr>),
}

#[derive(Clone, Debug)]
pub struct ScriptVm {
    pub source: String,
    stmts: Vec<ScriptStmt>,
    pub vars: [i32; 32],
    pub max_fuel: u32,
    pub last_fuel_used: u32,
    pub halted_by_fuel: bool,
}

impl Default for ScriptVm {
    fn default() -> Self {
        Self::new()
    }
}

impl ScriptVm {
    pub fn new() -> Self {
        Self {
            source: String::new(),
            stmts: Vec::new(),
            vars: [0; 32],
            max_fuel: 2000,
            last_fuel_used: 0,
            halted_by_fuel: false,
        }
    }

    pub fn clear(&mut self) {
        self.source.clear();
        self.stmts.clear();
        self.vars = [0; 32];
        self.last_fuel_used = 0;
        self.halted_by_fuel = false;
    }

    /// Compile a simple deterministic script. Supported statements:
    /// - `if <expr> <op> <expr> { ... }`
    /// - `while <expr> <op> <expr> { ... }`
    /// - `set_var(slot, val);`
    /// - `spawn(team, def_id, x10, y10);`
    /// - `add_res(team, kind, amount);`
    /// - `victory(team);`
    pub fn load_source(&mut self, src: &str) -> Result<(), String> {
        let mut p = ScriptParser::new(src);
        let stmts = p.parse_block(false)?;
        self.source = src.to_string();
        self.stmts = stmts;
        self.vars = [0; 32];
        self.halted_by_fuel = false;
        Ok(())
    }

    pub fn run_tick(
        &mut self,
        tick: u32,
        map: &MapData,
        units: &mut Vec<Unit>,
        economies: &mut [TeamEconomy],
        next_unit_id: &mut u32,
    ) -> ScriptHostOutput {
        let mut out = ScriptHostOutput {
            banner: None,
            end_game_winner: None,
        };
        if self.stmts.is_empty() {
            self.last_fuel_used = 0;
            return out;
        }
        let mut fuel = self.max_fuel;
        self.halted_by_fuel = false;
        let stmts = self.stmts.clone();
        self.exec_block(
            &stmts,
            tick,
            map,
            units,
            economies,
            next_unit_id,
            &mut fuel,
            &mut out,
        );
        self.last_fuel_used = self.max_fuel.saturating_sub(fuel);
        out
    }

    #[allow(clippy::too_many_arguments)]
    fn exec_block(
        &mut self,
        stmts: &[ScriptStmt],
        tick: u32,
        map: &MapData,
        units: &mut Vec<Unit>,
        economies: &mut [TeamEconomy],
        next_unit_id: &mut u32,
        fuel: &mut u32,
        out: &mut ScriptHostOutput,
    ) {
        for stmt in stmts {
            if *fuel == 0 {
                self.halted_by_fuel = true;
                return;
            }
            *fuel -= 1;
            match stmt {
                ScriptStmt::If { lhs, op, rhs, body } => {
                    let l = self.eval_expr(lhs, tick, map, units, fuel);
                    let r = self.eval_expr(rhs, tick, map, units, fuel);
                    if op.eval(l, r) {
                        self.exec_block(body, tick, map, units, economies, next_unit_id, fuel, out);
                    }
                }
                ScriptStmt::While { lhs, op, rhs, body } => {
                    while *fuel > 0 {
                        *fuel -= 1;
                        let l = self.eval_expr(lhs, tick, map, units, fuel);
                        let r = self.eval_expr(rhs, tick, map, units, fuel);
                        if !op.eval(l, r) {
                            break;
                        }
                        self.exec_block(body, tick, map, units, economies, next_unit_id, fuel, out);
                    }
                    if *fuel == 0 {
                        self.halted_by_fuel = true;
                        return;
                    }
                }
                ScriptStmt::SetVar { slot, val } => {
                    let s = self.eval_expr(slot, tick, map, units, fuel);
                    let v = self.eval_expr(val, tick, map, units, fuel);
                    if (0..32).contains(&s) {
                        self.vars[s as usize] = v;
                    }
                }
                ScriptStmt::Spawn {
                    team,
                    def_id,
                    x10,
                    y10,
                } => {
                    let t = self.eval_expr(team, tick, map, units, fuel).max(0) as u8;
                    let d = self.eval_expr(def_id, tick, map, units, fuel).max(0) as u8;
                    let x = Fx::from_ratio(self.eval_expr(x10, tick, map, units, fuel), 10);
                    let y = Fx::from_ratio(self.eval_expr(y10, tick, map, units, fuel), 10);
                    if let Some(kind) = UnitKind::from_u8(d) {
                        let uid = *next_unit_id;
                        *next_unit_id = next_unit_id.wrapping_add(1);
                        let z = map.terrain_height_at(x, y);
                        units.push(Unit::new(uid, t, kind, x, y, z, 0));
                    }
                }
                ScriptStmt::AddRes { team, kind, amount } => {
                    let t = (self.eval_expr(team, tick, map, units, fuel).max(0) as usize)
                        .min(economies.len() - 1);
                    let k = ResourceKind::from_u8(
                        self.eval_expr(kind, tick, map, units, fuel).clamp(0, 2) as u8,
                    )
                    .unwrap_or(ResourceKind::Alloy);
                    let amt = self.eval_expr(amount, tick, map, units, fuel);
                    economies[t].add_resource(k, amt);
                }
                ScriptStmt::Victory { team } => {
                    let t = self.eval_expr(team, tick, map, units, fuel).max(0) as u8;
                    out.end_game_winner = Some(t);
                }
            }
        }
    }

    fn eval_expr(
        &self,
        expr: &ScriptExpr,
        tick: u32,
        map: &MapData,
        units: &[Unit],
        fuel: &mut u32,
    ) -> i32 {
        if *fuel == 0 {
            return 0;
        }
        *fuel -= 1;
        match expr {
            ScriptExpr::Int(v) => *v,
            ScriptExpr::Tick => tick as i32,
            ScriptExpr::GetVar(s) => {
                let idx = self.eval_expr(s, tick, map, units, fuel);
                if (0..32).contains(&idx) {
                    self.vars[idx as usize]
                } else {
                    0
                }
            }
            ScriptExpr::RegionCount(ri, tm) => {
                let r_idx = self.eval_expr(ri, tick, map, units, fuel);
                let team = self.eval_expr(tm, tick, map, units, fuel) as u8;
                if let Some(reg) = map.regions.get(r_idx as usize) {
                    units
                        .iter()
                        .filter(|u| u.alive && u.team == team && reg.contains(u.x, u.y))
                        .count() as i32
                } else {
                    0
                }
            }
            ScriptExpr::Add(a, b) => {
                let av = self.eval_expr(a, tick, map, units, fuel);
                let bv = self.eval_expr(b, tick, map, units, fuel);
                av.saturating_add(bv)
            }
            ScriptExpr::Sub(a, b) => {
                let av = self.eval_expr(a, tick, map, units, fuel);
                let bv = self.eval_expr(b, tick, map, units, fuel);
                av.saturating_sub(bv)
            }
            ScriptExpr::Mod(a, b) => {
                let av = self.eval_expr(a, tick, map, units, fuel);
                let bv = self.eval_expr(b, tick, map, units, fuel);
                if bv == 0 { 0 } else { av % bv }
            }
        }
    }
}

struct ScriptParser<'a> {
    src: &'a [u8],
    pos: usize,
}

impl<'a> ScriptParser<'a> {
    fn new(src: &'a str) -> Self {
        Self {
            src: src.as_bytes(),
            pos: 0,
        }
    }

    fn skip_ws(&mut self) {
        while self.pos < self.src.len() {
            let b = self.src[self.pos];
            if b == b' ' || b == b'\t' || b == b'\r' || b == b'\n' {
                self.pos += 1;
            } else if b == b'/' && self.pos + 1 < self.src.len() && self.src[self.pos + 1] == b'/' {
                while self.pos < self.src.len() && self.src[self.pos] != b'\n' {
                    self.pos += 1;
                }
            } else {
                break;
            }
        }
    }

    fn read_ident(&mut self) -> String {
        self.skip_ws();
        let start = self.pos;
        while self.pos < self.src.len() {
            let b = self.src[self.pos];
            if b.is_ascii_alphanumeric() || b == b'_' {
                self.pos += 1;
            } else {
                break;
            }
        }
        String::from_utf8_lossy(&self.src[start..self.pos]).to_string()
    }

    fn expect_byte(&mut self, b: u8) -> Result<(), String> {
        self.skip_ws();
        if self.src.get(self.pos) == Some(&b) {
            self.pos += 1;
            Ok(())
        } else {
            Err(format!("expected '{}' at byte {}", b as char, self.pos))
        }
    }

    fn parse_op(&mut self) -> Result<CmpOp, String> {
        self.skip_ws();
        let take2 = if self.pos + 2 <= self.src.len() {
            std::str::from_utf8(&self.src[self.pos..self.pos + 2]).unwrap_or("")
        } else {
            ""
        };
        match take2 {
            "==" => {
                self.pos += 2;
                Ok(CmpOp::Eq)
            }
            "!=" => {
                self.pos += 2;
                Ok(CmpOp::Ne)
            }
            "<=" => {
                self.pos += 2;
                Ok(CmpOp::Le)
            }
            ">=" => {
                self.pos += 2;
                Ok(CmpOp::Ge)
            }
            _ => match self.src.get(self.pos) {
                Some(b'<') => {
                    self.pos += 1;
                    Ok(CmpOp::Lt)
                }
                Some(b'>') => {
                    self.pos += 1;
                    Ok(CmpOp::Gt)
                }
                _ => Err(format!("expected comparison operator at {}", self.pos)),
            },
        }
    }

    fn parse_block(&mut self, expect_brace: bool) -> Result<Vec<ScriptStmt>, String> {
        if expect_brace {
            self.expect_byte(b'{')?;
        }
        let mut stmts = Vec::new();
        loop {
            self.skip_ws();
            if self.pos >= self.src.len() {
                if expect_brace {
                    return Err("unterminated '{'".to_string());
                }
                break;
            }
            if expect_brace && self.src[self.pos] == b'}' {
                self.pos += 1;
                break;
            }
            if self.src[self.pos] == b';' {
                self.pos += 1;
                continue;
            }
            let kw = self.read_ident();
            match kw.as_str() {
                "if" => {
                    let lhs = self.parse_expr()?;
                    let op = self.parse_op()?;
                    let rhs = self.parse_expr()?;
                    let body = self.parse_block(true)?;
                    stmts.push(ScriptStmt::If { lhs, op, rhs, body });
                }
                "while" => {
                    let lhs = self.parse_expr()?;
                    let op = self.parse_op()?;
                    let rhs = self.parse_expr()?;
                    let body = self.parse_block(true)?;
                    stmts.push(ScriptStmt::While { lhs, op, rhs, body });
                }
                "set_var" => {
                    self.expect_byte(b'(')?;
                    let slot = self.parse_expr()?;
                    self.expect_byte(b',')?;
                    let val = self.parse_expr()?;
                    self.expect_byte(b')')?;
                    let _ = self.expect_byte(b';');
                    stmts.push(ScriptStmt::SetVar { slot, val });
                }
                "spawn" => {
                    self.expect_byte(b'(')?;
                    let team = self.parse_expr()?;
                    self.expect_byte(b',')?;
                    let def_id = self.parse_expr()?;
                    self.expect_byte(b',')?;
                    let x10 = self.parse_expr()?;
                    self.expect_byte(b',')?;
                    let y10 = self.parse_expr()?;
                    self.expect_byte(b')')?;
                    let _ = self.expect_byte(b';');
                    stmts.push(ScriptStmt::Spawn {
                        team,
                        def_id,
                        x10,
                        y10,
                    });
                }
                "add_res" => {
                    self.expect_byte(b'(')?;
                    let team = self.parse_expr()?;
                    self.expect_byte(b',')?;
                    let kind = self.parse_expr()?;
                    self.expect_byte(b',')?;
                    let amount = self.parse_expr()?;
                    self.expect_byte(b')')?;
                    let _ = self.expect_byte(b';');
                    stmts.push(ScriptStmt::AddRes { team, kind, amount });
                }
                "victory" => {
                    self.expect_byte(b'(')?;
                    let team = self.parse_expr()?;
                    self.expect_byte(b')')?;
                    let _ = self.expect_byte(b';');
                    stmts.push(ScriptStmt::Victory { team });
                }
                other => return Err(format!("unknown script statement '{}'", other)),
            }
        }
        Ok(stmts)
    }

    fn parse_expr(&mut self) -> Result<ScriptExpr, String> {
        let mut lhs = self.parse_primary()?;
        loop {
            self.skip_ws();
            match self.src.get(self.pos) {
                Some(b'+') => {
                    self.pos += 1;
                    let rhs = self.parse_primary()?;
                    lhs = ScriptExpr::Add(Box::new(lhs), Box::new(rhs));
                }
                Some(b'-') => {
                    self.pos += 1;
                    let rhs = self.parse_primary()?;
                    lhs = ScriptExpr::Sub(Box::new(lhs), Box::new(rhs));
                }
                Some(b'%') => {
                    self.pos += 1;
                    let rhs = self.parse_primary()?;
                    lhs = ScriptExpr::Mod(Box::new(lhs), Box::new(rhs));
                }
                _ => break,
            }
        }
        Ok(lhs)
    }

    fn parse_primary(&mut self) -> Result<ScriptExpr, String> {
        self.skip_ws();
        if self.src.get(self.pos) == Some(&b'(') {
            self.pos += 1;
            let e = self.parse_expr()?;
            self.expect_byte(b')')?;
            return Ok(e);
        }
        if matches!(self.src.get(self.pos), Some(b'-') | Some(b'0'..=b'9')) {
            let start = self.pos;
            if self.src[self.pos] == b'-' {
                self.pos += 1;
            }
            while let Some(b'0'..=b'9') = self.src.get(self.pos) {
                self.pos += 1;
            }
            let s = std::str::from_utf8(&self.src[start..self.pos])
                .map_err(|_| "bad number".to_string())?;
            let v = s.parse::<i32>().map_err(|_| "int overflow".to_string())?;
            return Ok(ScriptExpr::Int(v));
        }
        let id = self.read_ident();
        match id.as_str() {
            "tick" => {
                self.expect_byte(b'(')?;
                self.expect_byte(b')')?;
                Ok(ScriptExpr::Tick)
            }
            "get_var" => {
                self.expect_byte(b'(')?;
                let slot = self.parse_expr()?;
                self.expect_byte(b')')?;
                Ok(ScriptExpr::GetVar(Box::new(slot)))
            }
            "region_count" => {
                self.expect_byte(b'(')?;
                let ri = self.parse_expr()?;
                self.expect_byte(b',')?;
                let tm = self.parse_expr()?;
                self.expect_byte(b')')?;
                Ok(ScriptExpr::RegionCount(Box::new(ri), Box::new(tm)))
            }
            other => Err(format!("unknown script expression '{}'", other)),
        }
    }
}
