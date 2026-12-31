//! Deterministic command stream & replay log.
//!
//! Every player input is captured as a serializable `TickCommand` so replays,
//! regression tests, and future lockstep multiplayer share one exact format.

use crate::fixed::Fx;
use crate::json::{parse_json, write_fx, JsonValue};

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum SimCommand {
    Move {
        unit_ids: Vec<u32>,
        x: Fx,
        y: Fx,
        queued: bool,
    },
    AttackMove { unit_ids: Vec<u32>, x: Fx, y: Fx },
    AttackTarget { unit_ids: Vec<u32>, target_id: u32 },
    Stop { unit_ids: Vec<u32> },
    Hold { unit_ids: Vec<u32> },
    Patrol { unit_ids: Vec<u32>, x: Fx, y: Fx },
    Gather { unit_ids: Vec<u32>, node_id: u32 },
    AttackBuilding { unit_ids: Vec<u32>, building_id: u32 },
    Train { kind: u8 },
    TrainAt { kind: u8, building_id: u32 },
    CancelTrain { building_id: u32, slot: u8 },
    Build { kind: u8, x: Fx, y: Fx },
    Upgrade { upgrade_id: u8 },
    Ability { unit_ids: Vec<u32>, x: Fx, y: Fx },
    SetAlliance { other_team: u8, allied: bool },
    LaunchEnemyAttack,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct TickCommand {
    pub tick: u32,
    pub team: u8,
    pub cmd: SimCommand,
}

#[derive(Clone, Debug, Default)]
pub struct CommandLog {
    pub commands: Vec<TickCommand>,
    pub seed: u32,
    pub player_faction: u8,
    pub enemy_faction: u8,
}

const MAX_COMMAND_LOG_LEN: usize = 4096;

impl CommandLog {
    pub fn new(player_faction: u8, enemy_faction: u8, seed: u32) -> Self {
        Self {
            commands: Vec::with_capacity(256),
            seed,
            player_faction,
            enemy_faction,
        }
    }

    pub fn clear(&mut self, player_faction: u8, enemy_faction: u8, seed: u32) {
        self.commands.clear();
        self.player_faction = player_faction;
        self.enemy_faction = enemy_faction;
        self.seed = seed;
    }

    pub fn record(&mut self, tick: u32, team: u8, cmd: SimCommand) {
        if self.commands.len() >= MAX_COMMAND_LOG_LEN {
            return;
        }
        self.commands.push(TickCommand { tick, team, cmd });
    }

    pub fn to_json(&self) -> String {
        let mut out = String::with_capacity(self.commands.len() * 48 + 96);
        out.push_str("{\"player_faction\":");
        out.push_str(&self.player_faction.to_string());
        out.push_str(",\"enemy_faction\":");
        out.push_str(&self.enemy_faction.to_string());
        out.push_str(",\"seed\":");
        out.push_str(&self.seed.to_string());
        out.push_str(",\"commands\":[");
        for (i, tc) in self.commands.iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            out.push_str("{\"t\":");
            out.push_str(&tc.tick.to_string());
            out.push_str(",\"team\":");
            out.push_str(&tc.team.to_string());
            out.push_str(",\"k\":");
            match &tc.cmd {
                SimCommand::Move {
                    unit_ids,
                    x,
                    y,
                    queued,
                } => {
                    out.push_str("\"move\",\"ids\":");
                    write_ids(&mut out, unit_ids);
                    write_xy(&mut out, *x, *y);
                    if *queued {
                        out.push_str(",\"q\":true");
                    }
                }
                SimCommand::AttackMove { unit_ids, x, y } => {
                    out.push_str("\"amove\",\"ids\":");
                    write_ids(&mut out, unit_ids);
                    write_xy(&mut out, *x, *y);
                }
                SimCommand::AttackTarget { unit_ids, target_id } => {
                    out.push_str("\"atk\",\"ids\":");
                    write_ids(&mut out, unit_ids);
                    out.push_str(",\"tid\":");
                    out.push_str(&target_id.to_string());
                }
                SimCommand::Stop { unit_ids } => {
                    out.push_str("\"stop\",\"ids\":");
                    write_ids(&mut out, unit_ids);
                }
                SimCommand::Hold { unit_ids } => {
                    out.push_str("\"hold\",\"ids\":");
                    write_ids(&mut out, unit_ids);
                }
                SimCommand::Patrol { unit_ids, x, y } => {
                    out.push_str("\"patrol\",\"ids\":");
                    write_ids(&mut out, unit_ids);
                    write_xy(&mut out, *x, *y);
                }
                SimCommand::Gather { unit_ids, node_id } => {
                    out.push_str("\"gather\",\"ids\":");
                    write_ids(&mut out, unit_ids);
                    out.push_str(",\"nid\":");
                    out.push_str(&node_id.to_string());
                }
                SimCommand::AttackBuilding { unit_ids, building_id } => {
                    out.push_str("\"atkb\",\"ids\":");
                    write_ids(&mut out, unit_ids);
                    out.push_str(",\"bid\":");
                    out.push_str(&building_id.to_string());
                }
                SimCommand::Train { kind } => {
                    out.push_str("\"train\",\"kind\":");
                    out.push_str(&kind.to_string());
                }
                SimCommand::TrainAt { kind, building_id } => {
                    out.push_str("\"train_at\",\"kind\":");
                    out.push_str(&kind.to_string());
                    out.push_str(",\"bid\":");
                    out.push_str(&building_id.to_string());
                }
                SimCommand::CancelTrain { building_id, slot } => {
                    out.push_str("\"cancel_train\",\"bid\":");
                    out.push_str(&building_id.to_string());
                    out.push_str(",\"slot\":");
                    out.push_str(&slot.to_string());
                }
                SimCommand::Build { kind, x, y } => {
                    out.push_str("\"build\",\"kind\":");
                    out.push_str(&kind.to_string());
                    write_xy(&mut out, *x, *y);
                }
                SimCommand::Upgrade { upgrade_id } => {
                    out.push_str("\"upgrade\",\"uid\":");
                    out.push_str(&upgrade_id.to_string());
                }
                SimCommand::Ability { unit_ids, x, y } => {
                    out.push_str("\"ability\",\"ids\":");
                    write_ids(&mut out, unit_ids);
                    write_xy(&mut out, *x, *y);
                }
                SimCommand::SetAlliance { other_team, allied } => {
                    out.push_str("\"ally\",\"other\":");
                    out.push_str(&other_team.to_string());
                    out.push_str(",\"val\":");
                    out.push_str(if *allied { "true" } else { "false" });
                }
                SimCommand::LaunchEnemyAttack => {
                    out.push_str("\"launch_enemy_attack\"");
                }
            }
            out.push('}');
        }
        out.push_str("]}");
        out
    }

    pub fn from_json(json: &str) -> Result<Self, String> {
        let root = parse_json(json)?;
        let mut log = Self::new(
            root.get_u8("player_faction").unwrap_or(0),
            root.get_u8("enemy_faction").unwrap_or(2),
            root.get_u32("seed").unwrap_or(1337),
        );
        if let Some(arr) = root.get("commands").and_then(|v| v.as_arr()) {
            for item in arr {
                let tick = item.get_u32("t").unwrap_or(0);
                let team = item.get_u8("team").unwrap_or(0);
                let k = item.get_str("k").unwrap_or("");
                let ids = read_ids(item);
                let x = item.get_fx("x").unwrap_or(Fx::ZERO);
                let y = item.get_fx("y").unwrap_or(Fx::ZERO);
                let cmd = match k {
                    "move" => SimCommand::Move {
                        unit_ids: ids,
                        x,
                        y,
                        queued: item.get_bool("q").unwrap_or(false),
                    },
                    "amove" => SimCommand::AttackMove { unit_ids: ids, x, y },
                    "atk" => SimCommand::AttackTarget {
                        unit_ids: ids,
                        target_id: item.get_u32("tid").unwrap_or(0),
                    },
                    "stop" => SimCommand::Stop { unit_ids: ids },
                    "hold" => SimCommand::Hold { unit_ids: ids },
                    "patrol" => SimCommand::Patrol { unit_ids: ids, x, y },
                    "gather" => SimCommand::Gather {
                        unit_ids: ids,
                        node_id: item.get_u32("nid").unwrap_or(0),
                    },
                    "atkb" => SimCommand::AttackBuilding {
                        unit_ids: ids,
                        building_id: item.get_u32("bid").unwrap_or(0),
                    },
                    "train" => SimCommand::Train {
                        kind: item.get_u8("kind").unwrap_or(0),
                    },
                    "train_at" => SimCommand::TrainAt {
                        kind: item.get_u8("kind").unwrap_or(0),
                        building_id: item.get_u32("bid").unwrap_or(0),
                    },
                    "cancel_train" => SimCommand::CancelTrain {
                        building_id: item.get_u32("bid").unwrap_or(0),
                        slot: item.get_u8("slot").unwrap_or(0),
                    },
                    "build" => SimCommand::Build {
                        kind: item.get_u8("kind").unwrap_or(0),
                        x,
                        y,
                    },
                    "upgrade" => SimCommand::Upgrade {
                        upgrade_id: item.get_u8("uid").unwrap_or(0),
                    },
                    "ability" => SimCommand::Ability { unit_ids: ids, x, y },
                    "ally" => SimCommand::SetAlliance {
                        other_team: item.get_u8("other").unwrap_or(0),
                        allied: item.get_bool("val").unwrap_or(false),
                    },
                    "launch_enemy_attack" => SimCommand::LaunchEnemyAttack,
                    _ => continue,
                };
                log.commands.push(TickCommand { tick, team, cmd });
            }
        }
        Ok(log)
    }
}

fn write_ids(out: &mut String, ids: &[u32]) {
    out.push('[');
    for (i, id) in ids.iter().enumerate() {
        if i > 0 {
            out.push(',');
        }
        out.push_str(&id.to_string());
    }
    out.push(']');
}

fn write_xy(out: &mut String, x: Fx, y: Fx) {
    out.push_str(",\"x\":");
    write_fx(out, x);
    out.push_str(",\"y\":");
    write_fx(out, y);
}

fn read_ids(item: &JsonValue) -> Vec<u32> {
    item.get("ids")
        .and_then(|v| v.as_arr())
        .map(|arr| arr.iter().filter_map(|x| x.as_u32()).collect())
        .unwrap_or_default()
}
