mod abilities;
mod orders;
mod production;
pub mod building_exits;
pub mod catalog;
pub mod combat;
pub mod commands;
pub mod economy;
pub mod effects;
pub mod fixed;
pub mod fog;
pub mod json;
pub mod map;
pub mod pathfinding;
pub mod scenarios;
pub mod scripting;
pub mod spatial;
pub mod steering;
pub mod terrain;
pub mod types;

use catalog::DataCatalog;
use combat::{empty_intent, step_combat_and_orders};
use commands::{CommandLog, SimCommand, TickCommand};
use economy::{step_building_exits, step_economy};
use effects::{execute_effect, EffectContext};
use fixed::Fx;
use fog::{FogOfWar, MAX_TEAMS};
use map::MapData;
use orders::order_hash;
use pathfinding::FlowFieldCache;
use scenarios::{setup_matchup, step_ai_director};
use scripting::{ScriptVm, TriggerEngine};
use spatial::SpatialGrid;
use steering::{step_movement, MoveIntent};
use types::{
    Building, BuildingKind, Faction, GroundZone, MeshLink, Obstacle, Order, Projectile,
    ResourceNode, ScenarioState, SimEvent, SimEventKind, TeamEconomy, TuningParams, Unit,
};

pub struct Simulation {
    pub tick: u32,
    pub player_faction: Faction,
    pub enemy_faction: Faction,
    pub seed: u32,
    pub units: Vec<Unit>,
    pub projectiles: Vec<Projectile>,
    pub obstacles: Vec<Obstacle>,
    pub resources: Vec<ResourceNode>,
    pub buildings: Vec<Building>,
    pub economies: [TeamEconomy; MAX_TEAMS],
    pub alliances: [u8; MAX_TEAMS],
    pub zones: Vec<GroundZone>,
    pub mesh_links: Vec<MeshLink>,
    pub events: Vec<SimEvent>,
    pub tuning: TuningParams,
    pub kill_counts: [u32; MAX_TEAMS],
    pub scenario_state: ScenarioState,
    pub catalog: DataCatalog,
    pub map: MapData,
    pub pathfinder: FlowFieldCache,
    pub command_log: CommandLog,
    pub fog: FogOfWar,
    pub fog_enabled: bool,
    pub viewer_team: u8,
    pub triggers: TriggerEngine,
    pub script_vm: ScriptVm,
    pub banner_text: String,
    recording_commands: bool,
    pending_commands: Vec<TickCommand>,
    ai_attacks_unlocked: bool,
    next_unit_id: u32,
    next_proj_id: u32,
    next_building_id: u32,
    next_node_id: u32,
    grid: SpatialGrid,
    intents: Vec<MoveIntent>,
    scratch_neighbors: Vec<usize>,
}

impl Simulation {
    pub fn new(player_faction: u32, enemy_faction: u32, seed: u32) -> Self {
        let map = MapData::sector_09();
        let fog = FogOfWar::new(map.width, map.height);
        let mut sim = Self {
            tick: 0,
            player_faction: Faction::from_u32(player_faction),
            enemy_faction: Faction::from_u32(enemy_faction),
            seed,
            units: Vec::with_capacity(256),
            projectiles: Vec::with_capacity(128),
            obstacles: Vec::with_capacity(12),
            resources: Vec::with_capacity(40),
            buildings: Vec::with_capacity(32),
            economies: [TeamEconomy::default(); MAX_TEAMS],
            alliances: [0; MAX_TEAMS],
            zones: Vec::with_capacity(64),
            mesh_links: Vec::with_capacity(128),
            events: Vec::with_capacity(256),
            tuning: TuningParams::default(),
            kill_counts: [0; MAX_TEAMS],
            scenario_state: ScenarioState::Playing,
            catalog: DataCatalog::default_catalog(),
            map,
            pathfinder: FlowFieldCache::new(),
            command_log: CommandLog::new(player_faction as u8, enemy_faction as u8, seed),
            fog,
            fog_enabled: false,
            viewer_team: 0,
            triggers: TriggerEngine::new(),
            script_vm: ScriptVm::new(),
            banner_text: String::new(),
            recording_commands: true,
            pending_commands: Vec::new(),
            ai_attacks_unlocked: false,
            next_unit_id: 1,
            next_proj_id: 1,
            next_building_id: 1,
            next_node_id: 1,
            grid: SpatialGrid::new(),
            intents: Vec::with_capacity(256),
            scratch_neighbors: Vec::with_capacity(64),
        };
        sim.reset_matchup(player_faction, enemy_faction, seed);
        sim
    }

    pub fn reset_matchup(&mut self, player_faction: u32, enemy_faction: u32, seed: u32) {
        self.tick = 0;
        self.player_faction = Faction::from_u32(player_faction);
        self.enemy_faction = Faction::from_u32(enemy_faction);
        self.seed = seed;
        self.projectiles.clear();
        self.zones.clear();
        self.mesh_links.clear();
        self.events.clear();
        self.kill_counts = [0; MAX_TEAMS];
        self.alliances = [0; MAX_TEAMS];
        for t in 0..MAX_TEAMS {
            self.alliances[t] = 1u8 << t;
        }
        self.scenario_state = ScenarioState::Playing;
        self.next_proj_id = 1;
        self.banner_text.clear();
        self.pending_commands.clear();
        self.ai_attacks_unlocked = false;
        self.command_log
            .clear(player_faction as u8, enemy_faction as u8, seed);
        self.pathfinder.clear();
        self.map.clear_dynamic_blocks();
        self.fog.reset();
        let eco2: &mut [TeamEconomy; 2] = (&mut self.economies[..2]).try_into().unwrap();
        setup_matchup(
            self.player_faction,
            self.enemy_faction,
            seed,
            &mut self.units,
            &mut self.obstacles,
            &mut self.resources,
            &mut self.buildings,
            eco2,
            &mut self.next_unit_id,
            &mut self.next_building_id,
            &mut self.next_node_id,
        );
        for t in 2..MAX_TEAMS {
            self.economies[t] = TeamEconomy::default();
        }
        for b in &self.buildings {
            if b.alive {
                self.map.stamp_building(b.x, b.y, b.radius, true);
            }
        }
        self.intents.resize(self.units.len(), empty_intent());
    }

    pub fn is_allied(&self, a: u8, b: u8) -> bool {
        let ta = (a as usize).min(MAX_TEAMS - 1);
        let tb = (b as usize).min(MAX_TEAMS - 1);
        (self.alliances[ta] & (1u8 << tb)) != 0
    }

    pub fn is_enemy(&self, a: u8, b: u8) -> bool {
        !self.is_allied(a, b)
    }

    pub fn set_alliance(&mut self, a: u8, b: u8, allied: bool) {
        let ta = (a as usize).min(MAX_TEAMS - 1);
        let tb = (b as usize).min(MAX_TEAMS - 1);
        if allied {
            self.alliances[ta] |= 1u8 << tb;
            self.alliances[tb] |= 1u8 << ta;
        } else if ta != tb {
            self.alliances[ta] &= !(1u8 << tb);
            self.alliances[tb] &= !(1u8 << ta);
        }
        if self.recording_commands {
            self.command_log.record(
                self.tick,
                a,
                SimCommand::SetAlliance {
                    other_team: b,
                    allied,
                },
            );
        }
    }

    pub fn queue_command(&mut self, tick: u32, team: u8, cmd: SimCommand) {
        self.pending_commands.push(TickCommand { tick, team, cmd });
    }

    pub fn execute_command(&mut self, team: u8, cmd: &SimCommand) {
        let prev_rec = self.recording_commands;
        self.recording_commands = false;
        match cmd {
            SimCommand::Move {
                unit_ids,
                x,
                y,
                queued,
            } => self.cmd_move_queued(team, unit_ids, *x, *y, *queued),
            SimCommand::AttackMove { unit_ids, x, y } => {
                self.cmd_attack_move(team, unit_ids, *x, *y)
            }
            SimCommand::AttackTarget {
                unit_ids,
                target_id,
            } => self.cmd_attack_target(team, unit_ids, *target_id),
            SimCommand::Stop { unit_ids } => self.cmd_stop(team, unit_ids),
            SimCommand::Hold { unit_ids } => self.cmd_hold(team, unit_ids),
            SimCommand::Patrol { unit_ids, x, y } => self.cmd_patrol(team, unit_ids, *x, *y),
            SimCommand::Gather { unit_ids, node_id } => self.cmd_gather(team, unit_ids, *node_id),
            SimCommand::AttackBuilding {
                unit_ids,
                building_id,
            } => self.cmd_attack_building(team, unit_ids, *building_id),
            SimCommand::Train { kind } => {
                let _ = self.cmd_train(team, *kind);
            }
            SimCommand::TrainAt { kind, building_id } => {
                let _ = self.cmd_train_at(team, *kind, *building_id);
            }
            SimCommand::CancelTrain { building_id, slot } => {
                let _ = self.cmd_cancel_train(team, *building_id, *slot);
            }
            SimCommand::Build { kind, x, y } => {
                let _ = self.cmd_build(team, *kind, *x, *y);
            }
            SimCommand::Upgrade { upgrade_id } => {
                let _ = self.cmd_upgrade(team, *upgrade_id);
            }
            SimCommand::Ability { unit_ids, x, y } => self.cmd_ability(team, unit_ids, *x, *y),
            SimCommand::SetAlliance { other_team, allied } => {
                self.set_alliance(team, *other_team, *allied)
            }
            SimCommand::LaunchEnemyAttack => {
                let _ = self.cmd_launch_enemy_attack();
            }
        }
        self.recording_commands = prev_rec;
    }

    pub fn load_map(&mut self, map: MapData) {
        let min_x = map.origin_x.to_int_trunc() - 8;
        let min_y = map.origin_y.to_int_trunc() - 8;
        let max_x = map
            .origin_x
            .add(Fx::from_int(map.width as i32).mul(map.cell_size))
            .to_int_trunc()
            + 20;
        let max_y = map
            .origin_y
            .add(Fx::from_int(map.height as i32).mul(map.cell_size))
            .to_int_trunc()
            + 20;
        self.grid.resize_for_bounds(min_x, min_y, max_x, max_y);
        self.fog.resize(map.width, map.height);
        self.pathfinder.clear();
        self.map = map;
        for b in &self.buildings {
            if b.alive {
                self.map.stamp_building(b.x, b.y, b.radius, true);
            }
        }
    }

    pub fn execute_effect_def(
        &mut self,
        effect: &effects::EffectDef,
        caster_idx: usize,
        target_x: Fx,
        target_y: Fx,
    ) {
        let mut ctx = EffectContext {
            caster_idx,
            target_idx: None,
            target_x,
            target_y,
            cancel_backswing: self.tuning.allow_backswing_cancel,
            units: &mut self.units,
            zones: &mut self.zones,
            economies: &self.economies,
            kill_counts: &mut self.kill_counts,
            events: &mut self.events,
            grid: &self.grid,
            next_unit_id: &mut self.next_unit_id,
            scratch_neighbors: &mut self.scratch_neighbors,
        };
        execute_effect(effect, &mut ctx, 0);
    }

    fn apply_flow_steering(&mut self) {
        let n = self.units.len();
        for i in 0..n {
            if !self.intents[i].active || !self.units[i].alive {
                continue;
            }
            let u = &self.units[i];
            if u.pounce_ticks > 0 {
                continue;
            }
            // Hover combat units still fly cliffs, but hover harvesters must
            // route around solid mineral footprints like ground workers.
            if u.kind.hovers() && !u.kind.is_harvester() {
                continue;
            }
            let (dx, dy) = self.pathfinder.flow_direction_for_unit(
                &self.map,
                u.x,
                u.y,
                self.intents[i].target_x,
                self.intents[i].target_y,
                u.id,
                u.kind.stats().radius,
                u.stuck_ticks,
            );
            if dx.0 != 0 || dy.0 != 0 {
                self.intents[i].dir_x = dx;
                self.intents[i].dir_y = dy;
            }
        }
    }

    /// Newly trained units walk the bay axis instead of pathing around their own building.
    fn apply_building_exit_steering(&mut self) {
        let n = self.units.len();
        for i in 0..n {
            if !self.units[i].alive || !self.units[i].is_exiting_building() {
                continue;
            }
            let exit_x = self.units[i].exit_target_x;
            let exit_y = self.units[i].exit_target_y;
            let following_exit = matches!(
                self.units[i].order,
                Order::Move { x, y } if x == exit_x && y == exit_y
            );
            if !following_exit {
                continue;
            }
            let ux = self.units[i].x;
            let uy = self.units[i].y;
            let (nx, ny) = Fx::normalize(exit_x.sub(ux), exit_y.sub(uy));
            self.intents[i] = MoveIntent {
                active: true,
                dir_x: nx,
                dir_y: ny,
                target_x: exit_x,
                target_y: exit_y,
                is_attacking_move: false,
            };
        }
    }

    pub fn step(&mut self) {
        self.events.clear();
        self.tick = self.tick.wrapping_add(1);

        // Execute any queued lockstep/replay commands scheduled for this tick.
        if !self.pending_commands.is_empty() {
            let mut due: Vec<TickCommand> = Vec::new();
            let cur_tick = self.tick;
            self.pending_commands.retain(|tc| {
                if tc.tick <= cur_tick {
                    due.push(tc.clone());
                    false
                } else {
                    true
                }
            });
            for tc in &due {
                self.execute_command(tc.team, &tc.cmd);
            }
        }

        if self.intents.len() != self.units.len() {
            self.intents.resize(self.units.len(), empty_intent());
        }

        let ai_res = {
            let eco2: &mut [TeamEconomy; 2] = (&mut self.economies[..2]).try_into().unwrap();
            step_ai_director(
                self.tick,
                self.enemy_faction,
                &mut self.units,
                &mut self.resources,
                &mut self.buildings,
                eco2,
                &self.tuning,
                self.ai_attacks_unlocked,
            )
        };
        if let Some((ai_ability_ids, tx, ty)) = ai_res {
            let prev = self.recording_commands;
            self.recording_commands = false;
            self.cmd_ability(1, &ai_ability_ids, tx, ty);
            self.recording_commands = prev;
        }

        self.grid.rebuild(&self.units);
        self.pathfinder
            .begin_tick(&self.map, &self.units, &self.resources);

        step_combat_and_orders(
            self.tick,
            &mut self.units,
            &mut self.buildings,
            &mut self.projectiles,
            &mut self.zones,
            &mut self.mesh_links,
            &self.economies,
            &mut self.next_unit_id,
            &mut self.next_proj_id,
            &self.grid,
            &self.tuning,
            &mut self.events,
            &mut self.intents,
            &mut self.scratch_neighbors,
            &mut self.kill_counts,
        );

        step_economy(
            self.tick,
            &mut self.units,
            &mut self.resources,
            &mut self.buildings,
            &mut self.zones,
            &mut self.mesh_links,
            &mut self.economies,
            &mut self.next_unit_id,
            &mut self.next_building_id,
            &mut self.intents,
            &mut self.events,
            &self.map,
            &self.obstacles,
        );

        self.pathfinder.sync_resource_blocks(&self.resources);
        self.apply_flow_steering();
        self.apply_building_exit_steering();

        step_movement(
            &mut self.units,
            &self.intents,
            &mut self.grid,
            &self.obstacles,
            &self.buildings,
            &self.resources,
            &self.economies,
            &self.tuning,
            &mut self.scratch_neighbors,
            &self.map,
            &mut self.pathfinder,
        );

        // Custom maps sample painted heights after the nav-grid wall solve.
        if self.map.custom_terrain {
            let n = self.units.len();
            for i in 0..n {
                if !self.units[i].alive {
                    continue;
                }
                if !self.units[i].kind.hovers()
                    && self.units[i].pounce_ticks == 0
                    && !self
                        .map
                        .is_terrain_walkable(self.units[i].x, self.units[i].y)
                {
                    let radius = self.units[i].kind.stats().radius;
                    let (rx, ry) = self.pathfinder.resolve_world_collision(
                        &self.map,
                        self.units[i].x,
                        self.units[i].y,
                        radius,
                    );
                    if self.map.is_terrain_walkable(rx, ry) {
                        self.units[i].x = rx;
                        self.units[i].y = ry;
                    } else {
                        self.units[i].x = self.units[i].prev_x;
                        self.units[i].y = self.units[i].prev_y;
                    }
                }
                let ground_z = self.map.terrain_height_at(self.units[i].x, self.units[i].y);
                self.units[i].z = if self.units[i].pounce_ticks > 0 {
                    let p = self.units[i].pounce_ticks as i32;
                    let arc_norm = Fx::from_ratio(p * (15 - p), 56);
                    ground_z.add(arc_norm.mul(Fx::from_ratio(22, 10)))
                } else if self.units[i].kind.hovers() {
                    ground_z.add(Fx::from_ratio(45, 100))
                } else {
                    ground_z
                };
            }
        }

        step_building_exits(&mut self.units, &self.buildings, &mut self.resources);

        self.step_construction();
        self.advance_idle_queues();

        if self.fog_enabled {
            self.fog
                .update(&self.map, &self.units, &self.buildings, &self.alliances);
        }

        let had_unit_death = self.events.iter().any(|e| e.kind == SimEventKind::UnitDied);
        let trig_out = self.triggers.evaluate_tick(
            self.tick,
            &self.map,
            &mut self.units,
            &mut self.economies,
            &mut self.next_unit_id,
            had_unit_death,
            false,
        );
        if let Some(b) = trig_out.banner {
            self.banner_text = b;
        }
        let vm_out = self.script_vm.run_tick(
            self.tick,
            &self.map,
            &mut self.units,
            &mut self.economies,
            &mut self.next_unit_id,
        );
        if let Some(b) = vm_out.banner {
            self.banner_text = b;
        }

        let (p0, p1) = self.alive_counts();
        let hq0 = self
            .buildings
            .iter()
            .any(|b| b.alive && b.team == 0 && b.kind == BuildingKind::CommandHQ);
        let hq1 = self
            .buildings
            .iter()
            .any(|b| b.alive && b.team == 1 && b.kind == BuildingKind::CommandHQ);
        if let Some(winner) = trig_out.end_game_winner.or(vm_out.end_game_winner) {
            self.scenario_state = if winner == 0 {
                ScenarioState::Victory
            } else {
                ScenarioState::Defeat
            };
        } else if p0 == 0 && !hq0 && (p1 > 0 || hq1) {
            self.scenario_state = ScenarioState::Defeat;
        } else if p1 == 0 && !hq1 && (p0 > 0 || hq0) {
            self.scenario_state = ScenarioState::Victory;
        } else {
            self.scenario_state = ScenarioState::Playing;
        }
    }

    pub fn alive_counts(&self) -> (u32, u32) {
        let mut p0 = 0u32;
        let mut p1 = 0u32;
        for u in &self.units {
            if u.alive {
                if u.team == 0 {
                    p0 += 1;
                } else {
                    p1 += 1;
                }
            }
        }
        (p0, p1)
    }

    pub fn state_hash(&self) -> u64 {
        let mut h: u64 = 0xcbf2_9ce4_8422_2325;
        let mut mix = |v: u64| {
            h ^= v;
            h = h.wrapping_mul(0x0100_0000_01b3);
        };

        mix(self.tick as u64);
        mix(self.ai_attacks_unlocked as u64);
        mix(self.units.len() as u64);
        for u in &self.units {
            mix(u.id as u64);
            mix(u.alive as u64);
            mix(u.x.raw() as u32 as u64);
            mix(u.y.raw() as u32 as u64);
            mix(u.z.raw() as u32 as u64);
            mix(u.hp.raw() as u32 as u64);
            mix(u.shield.raw() as u32 as u64);
            mix(u.weapon_cooldown as u64);
            mix(u.facing as u32 as u64);
            mix(u.exiting_building_id.unwrap_or(0) as u64);
            mix(u.exit_target_x.raw() as u32 as u64);
            mix(u.exit_target_y.raw() as u32 as u64);
            mix(u.exit_ticks_left as u64);
            mix(u.exit_wait_ticks as u64);
            mix(order_hash(u.pending_exit_order));
            mix(u.pending_auto_gather as u64);
            mix(order_hash(u.order));
            mix(u.order_queue.len() as u64);
            for q in &u.order_queue {
                mix(order_hash(*q));
            }
        }
        for p in &self.projectiles {
            mix(p.id as u64);
            mix(p.x.raw() as u32 as u64);
            mix(p.y.raw() as u32 as u64);
        }
        for r in &self.resources {
            mix(r.id as u64);
            mix(r.amount as u32 as u64);
        }
        for b in &self.buildings {
            mix(b.id as u64);
            mix(b.alive as u64);
            mix(b.hp.raw() as u32 as u64);
            mix(b.shield.raw() as u32 as u64);
            mix(b.train_ticks_left as u64);
            mix(b.train_queue.len() as u64);
            for k in &b.train_queue {
                mix(*k as u8 as u64);
            }
            mix(b.construct_ticks_left as u64);
            mix(b.construct_total_ticks as u64);
            mix(b.builder_id.unwrap_or(0) as u64);
            mix(b.rally_set as u64);
            mix(b.rally_x.raw() as u32 as u64);
            mix(b.rally_y.raw() as u32 as u64);
            mix(b.rally_node_id.unwrap_or(0) as u64);
        }
        for e in &self.economies {
            mix(e.alloy as u32 as u64);
            mix(e.flux as u32 as u64);
            mix(e.resonance as u32 as u64);
            mix(e.weapon_level as u64);
            mix(e.armor_level as u64);
            mix(e.overdrive_level as u64);
        }
        mix(self.supply_used(0) as u64);
        mix(self.supply_used(1) as u64);
        mix(self.supply_cap(0) as u64);
        mix(self.supply_cap(1) as u64);
        h
    }

}

#[cfg(test)]
mod tests;
