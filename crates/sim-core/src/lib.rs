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
use combat::{empty_intent, find_unit_idx_by_id, step_combat_and_orders};
use commands::{CommandLog, SimCommand, TickCommand};
use economy::{
    assign_harvester_at, find_building_idx_by_id, find_node_idx_by_id, release_harvester_claim,
    step_building_exits, step_economy,
};
use effects::{execute_effect, EffectContext};
use fixed::Fx;
use fog::{FogOfWar, MAX_TEAMS};
use map::MapData;
use pathfinding::FlowFieldCache;
use scenarios::{launch_ai_attack_wave, setup_matchup, step_ai_director};
use scripting::{ScriptVm, TriggerEngine};
use spatial::SpatialGrid;
use steering::{step_movement, MoveIntent};
use terrain::{is_cliff_blocked, terrain_height};
use types::{
    AttackPhase, Building, BuildingKind, Faction, GroundZone, MeshLink, Obstacle, Order,
    Projectile, ResourceNode, ScenarioState, SimEvent, SimEventKind, TeamEconomy, TuningParams,
    Unit, UnitKind, ZoneKind, ARENA_HALF_H, ARENA_HALF_W, CANCEL_BUILD_REFUND_PCT,
    CONSTRUCT_START_HP_PCT, ORDER_QUEUE_CAP, SUPPLY_MAX, TRAIN_QUEUE_CAP,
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

    fn release_unit_harvest(&mut self, idx: usize) {
        if !self.units[idx].kind.is_harvester() {
            return;
        }
        let id = self.units[idx].id;
        release_harvester_claim(&mut self.resources, id);
        let u = &mut self.units[idx];
        u.harvest_ticks = 0;
        u.harvest_node_id = None;
        u.harvest_wait_angle = -1;
    }

    fn try_enqueue_order(&mut self, idx: usize, order: Order, queued: bool) -> bool {
        if !queued {
            return false;
        }
        let u = &mut self.units[idx];
        if matches!(u.order, Order::Idle) && u.order_queue.is_empty() {
            return false;
        }
        if u.order_queue.len() >= ORDER_QUEUE_CAP {
            return true;
        }
        u.order_queue.push(order);
        true
    }

    fn release_builder_if(&mut self, idx: usize) {
        let Order::Build { building_id } = self.units[idx].order else {
            return;
        };
        let uid = self.units[idx].id;
        if let Some(bi) = find_building_idx_by_id(&self.buildings, building_id) {
            if self.buildings[bi].builder_id == Some(uid) {
                self.buildings[bi].builder_id = None;
            }
        }
    }

    fn pick_builder(&self, team: u8, worker_ids: &[u32], x: Fx, y: Fx) -> Option<usize> {
        let mut selected: Vec<usize> = Vec::new();
        for &id in worker_ids {
            if let Some(idx) = find_unit_idx_by_id(&self.units, id) {
                let u = &self.units[idx];
                if u.alive && u.team == team && u.kind.is_harvester() {
                    selected.push(idx);
                }
            }
        }
        if !selected.is_empty() {
            selected.sort_by_key(|&idx| self.units[idx].id);
            return selected.first().copied();
        }
        let mut best: Option<usize> = None;
        let mut best_d2 = i64::MAX;
        let mut best_id = u32::MAX;
        for (idx, u) in self.units.iter().enumerate() {
            if !u.alive || u.team != team || !u.kind.is_harvester() {
                continue;
            }
            let d2 = Fx::dist_sq_i64(u.x.sub(x), u.y.sub(y));
            if d2 < best_d2 || (d2 == best_d2 && u.id < best_id) {
                best = Some(idx);
                best_d2 = d2;
                best_id = u.id;
            }
        }
        best
    }

    fn assign_build_order(&mut self, idx: usize, building_id: u32, queued: bool) {
        if queued && self.try_enqueue_order(idx, Order::Build { building_id }, true) {
            return;
        }
        self.release_unit_harvest(idx);
        self.release_builder_if(idx);
        let u = &mut self.units[idx];
        u.order_queue.clear();
        u.order = Order::Build { building_id };
        u.attack_phase = AttackPhase::Ready;
    }

    fn step_construction(&mut self) {
        let b_len = self.buildings.len();
        for bi in 0..b_len {
            if !self.buildings[bi].alive || self.buildings[bi].is_complete() {
                continue;
            }
            let bid = self.buildings[bi].id;
            let team = self.buildings[bi].team;
            let bx = self.buildings[bi].x;
            let by = self.buildings[bi].y;
            let br = self.buildings[bi].radius;

            let builder_ok = self.buildings[bi].builder_id.and_then(|uid| {
                find_unit_idx_by_id(&self.units, uid).filter(|&ui| {
                    let u = &self.units[ui];
                    u.alive
                        && u.team == team
                        && matches!(u.order, Order::Build { building_id } if building_id == bid)
                })
            });
            if builder_ok.is_none() {
                self.buildings[bi].builder_id = None;
                continue;
            }
            let ui = builder_ok.unwrap();
            let ur = self.units[ui].kind.stats().radius;
            let arrive = br.add(ur).add(Fx::from_ratio(55, 100));
            if !Fx::within_dist(self.units[ui].x.sub(bx), self.units[ui].y.sub(by), arrive) {
                continue;
            }

            if self.buildings[bi].construct_ticks_left > 0 {
                self.buildings[bi].construct_ticks_left -= 1;
            }
            let total = self.buildings[bi].construct_total_ticks.max(1) as i32;
            let done = total - self.buildings[bi].construct_ticks_left as i32;
            let pct = CONSTRUCT_START_HP_PCT + ((100 - CONSTRUCT_START_HP_PCT) * done) / total;
            let target_hp = self.buildings[bi].max_hp.mul(Fx::from_ratio(pct, 100));
            if self.buildings[bi].hp < target_hp {
                self.buildings[bi].hp = target_hp;
            }

            if self.buildings[bi].construct_ticks_left == 0 {
                self.buildings[bi].hp = self.buildings[bi].max_hp.max(self.buildings[bi].hp);
                if self.buildings[bi].hp > self.buildings[bi].max_hp {
                    self.buildings[bi].hp = self.buildings[bi].max_hp;
                }
                self.buildings[bi].shield = self.buildings[bi].max_shield;
                self.buildings[bi].builder_id = None;
                self.units[ui].order = Order::Idle;
                if !self.units[ui].order_queue.is_empty() {
                    let next = self.units[ui].order_queue.remove(0);
                    self.apply_order(ui, next);
                }
            }
        }
    }

    fn apply_order(&mut self, idx: usize, order: Order) {
        match order {
            Order::Gather { node_id } => {
                if self.units[idx].kind.is_harvester() {
                    assign_harvester_at(&mut self.units, idx, &mut self.resources, node_id);
                } else {
                    self.units[idx].order = order;
                }
            }
            Order::Build { building_id } => {
                self.units[idx].order = order;
                if let Some(bi) = find_building_idx_by_id(&self.buildings, building_id) {
                    if self.buildings[bi].builder_id.is_none() {
                        self.buildings[bi].builder_id = Some(self.units[idx].id);
                    }
                }
            }
            other => {
                self.units[idx].order = other;
            }
        }
    }

    fn advance_idle_queues(&mut self) {
        let n = self.units.len();
        for i in 0..n {
            if !self.units[i].alive {
                continue;
            }
            if matches!(self.units[i].order, Order::Idle) && !self.units[i].order_queue.is_empty() {
                let next = self.units[i].order_queue.remove(0);
                self.apply_order(i, next);
            }
        }
    }

    /// Immediately rally living enemy combat units into an attack wave toward the player.
    ///
    /// Bypasses the 1-minute automatic attack delay and can be issued again later to
    /// send another wave while enemy combat units remain. Recorded in the command log
    /// so lockstep/replay stays deterministic. Returns the number of units ordered.
    pub fn cmd_launch_enemy_attack(&mut self) -> u32 {
        if self.recording_commands {
            self.command_log
                .record(self.tick + 1, 1, SimCommand::LaunchEnemyAttack);
        }
        self.ai_attacks_unlocked = true;
        let launched = launch_ai_attack_wave(self.tick, &mut self.units, &self.tuning, true);
        if !launched.ability_ids.is_empty() {
            let prev = self.recording_commands;
            self.recording_commands = false;
            self.cmd_ability(1, &launched.ability_ids, launched.com_x, launched.com_y);
            self.recording_commands = prev;
        }
        launched.units_ordered
    }

    pub fn cmd_move(&mut self, team: u8, unit_ids: &[u32], x: Fx, y: Fx) {
        self.cmd_move_queued(team, unit_ids, x, y, false);
    }

    pub fn cmd_move_queued(&mut self, team: u8, unit_ids: &[u32], x: Fx, y: Fx, queued: bool) {
        if self.recording_commands {
            self.command_log.record(
                self.tick + 1,
                team,
                SimCommand::Move {
                    unit_ids: unit_ids.to_vec(),
                    x,
                    y,
                    queued,
                },
            );
        }
        let cx = x.clamp(ARENA_HALF_W.neg(), ARENA_HALF_W);
        let cy = y.clamp(ARENA_HALF_H.neg(), ARENA_HALF_H);
        let cancel_bs = self.tuning.allow_backswing_cancel;
        for &id in unit_ids {
            if let Some(idx) = find_unit_idx_by_id(&self.units, id) {
                if !self.units[idx].alive || self.units[idx].team != team {
                    continue;
                }
                if self.try_enqueue_order(idx, Order::Move { x: cx, y: cy }, queued) {
                    continue;
                }
                self.release_unit_harvest(idx);
                self.release_builder_if(idx);
                let u = &mut self.units[idx];
                u.order_queue.clear();
                u.order = Order::Move { x: cx, y: cy };
                match u.attack_phase {
                    AttackPhase::Windup { .. } => u.attack_phase = AttackPhase::Ready,
                    AttackPhase::Backswing { .. } if cancel_bs => {
                        u.attack_phase = AttackPhase::Ready
                    }
                    _ => {}
                }
            }
        }
    }

    pub fn cmd_attack_move(&mut self, team: u8, unit_ids: &[u32], x: Fx, y: Fx) {
        self.cmd_attack_move_queued(team, unit_ids, x, y, false);
    }

    pub fn cmd_attack_move_queued(
        &mut self,
        team: u8,
        unit_ids: &[u32],
        x: Fx,
        y: Fx,
        queued: bool,
    ) {
        let cx = x.clamp(ARENA_HALF_W.neg(), ARENA_HALF_W);
        let cy = y.clamp(ARENA_HALF_H.neg(), ARENA_HALF_H);
        let cancel_bs = self.tuning.allow_backswing_cancel;
        for &id in unit_ids {
            if let Some(idx) = find_unit_idx_by_id(&self.units, id) {
                if !self.units[idx].alive || self.units[idx].team != team {
                    continue;
                }
                if self.try_enqueue_order(idx, Order::AttackMove { x: cx, y: cy }, queued) {
                    continue;
                }
                self.release_unit_harvest(idx);
                self.release_builder_if(idx);
                let u = &mut self.units[idx];
                u.order_queue.clear();
                u.order = Order::AttackMove { x: cx, y: cy };
                if cancel_bs && matches!(u.attack_phase, AttackPhase::Backswing { .. }) {
                    u.attack_phase = AttackPhase::Ready;
                }
            }
        }
    }

    pub fn cmd_attack_target(&mut self, team: u8, unit_ids: &[u32], target_id: u32) {
        self.cmd_attack_target_queued(team, unit_ids, target_id, false);
    }

    pub fn cmd_attack_target_queued(
        &mut self,
        team: u8,
        unit_ids: &[u32],
        target_id: u32,
        queued: bool,
    ) {
        for &id in unit_ids {
            if let Some(idx) = find_unit_idx_by_id(&self.units, id) {
                if !self.units[idx].alive || self.units[idx].team != team {
                    continue;
                }
                if self.try_enqueue_order(idx, Order::AttackTarget { target_id }, queued) {
                    continue;
                }
                self.release_unit_harvest(idx);
                self.release_builder_if(idx);
                let u = &mut self.units[idx];
                u.order_queue.clear();
                u.order = Order::AttackTarget { target_id };
            }
        }
    }

    pub fn cmd_stop(&mut self, team: u8, unit_ids: &[u32]) {
        let cancel_bs = self.tuning.allow_backswing_cancel;
        for &id in unit_ids {
            if let Some(idx) = find_unit_idx_by_id(&self.units, id) {
                if self.units[idx].alive && self.units[idx].team == team {
                    self.release_unit_harvest(idx);
                    self.release_builder_if(idx);
                }
                let u = &mut self.units[idx];
                if u.alive && u.team == team {
                    u.order_queue.clear();
                    u.order = Order::Idle;
                    u.leash_x = u.x;
                    u.leash_y = u.y;
                    match u.attack_phase {
                        AttackPhase::Windup { .. } => u.attack_phase = AttackPhase::Ready,
                        AttackPhase::Backswing { .. } if cancel_bs => {
                            u.attack_phase = AttackPhase::Ready
                        }
                        _ => {}
                    }
                }
            }
        }
    }

    pub fn cmd_hold(&mut self, team: u8, unit_ids: &[u32]) {
        let cancel_bs = self.tuning.allow_backswing_cancel;
        for &id in unit_ids {
            if let Some(idx) = find_unit_idx_by_id(&self.units, id) {
                if self.units[idx].alive && self.units[idx].team == team {
                    self.release_unit_harvest(idx);
                    self.release_builder_if(idx);
                }
                let u = &mut self.units[idx];
                if u.alive && u.team == team {
                    u.order_queue.clear();
                    u.order = Order::HoldPosition;
                    match u.attack_phase {
                        AttackPhase::Windup { .. } => u.attack_phase = AttackPhase::Ready,
                        AttackPhase::Backswing { .. } if cancel_bs => {
                            u.attack_phase = AttackPhase::Ready
                        }
                        _ => {}
                    }
                }
            }
        }
    }

    pub fn cmd_patrol(&mut self, team: u8, unit_ids: &[u32], x: Fx, y: Fx) {
        let cx = x.clamp(ARENA_HALF_W.neg(), ARENA_HALF_W);
        let cy = y.clamp(ARENA_HALF_H.neg(), ARENA_HALF_H);
        for &id in unit_ids {
            if let Some(idx) = find_unit_idx_by_id(&self.units, id) {
                if self.units[idx].alive && self.units[idx].team == team {
                    self.release_unit_harvest(idx);
                    self.release_builder_if(idx);
                }
                let u = &mut self.units[idx];
                if u.alive && u.team == team {
                    u.order_queue.clear();
                    u.order = Order::Patrol {
                        ax: u.x,
                        ay: u.y,
                        bx: cx,
                        by: cy,
                        to_b: true,
                    };
                }
            }
        }
    }

    pub fn cmd_gather(&mut self, team: u8, unit_ids: &[u32], node_id: u32) {
        self.cmd_gather_queued(team, unit_ids, node_id, false);
    }

    pub fn cmd_gather_queued(&mut self, team: u8, unit_ids: &[u32], node_id: u32, queued: bool) {
        let Some(ni) = find_node_idx_by_id(&self.resources, node_id) else {
            return;
        };
        let nx = self.resources[ni].x;
        let ny = self.resources[ni].y;
        let mut harvesters: Vec<usize> = Vec::new();
        for &id in unit_ids {
            if let Some(idx) = find_unit_idx_by_id(&self.units, id) {
                let u = &self.units[idx];
                if !u.alive || u.team != team {
                    continue;
                }
                if u.kind.is_harvester() {
                    if queued && !matches!(u.order, Order::Idle) {
                        let _ = self.try_enqueue_order(idx, Order::Gather { node_id }, true);
                    } else {
                        harvesters.push(idx);
                    }
                } else if queued && !matches!(u.order, Order::Idle) {
                    let _ = self.try_enqueue_order(idx, Order::AttackMove { x: nx, y: ny }, true);
                } else {
                    self.units[idx].order_queue.clear();
                    self.units[idx].order = Order::AttackMove { x: nx, y: ny };
                }
            }
        }
        // Lowest unit id claims first so slot assignment does not depend on selection order.
        harvesters.sort_by_key(|&idx| self.units[idx].id);
        harvesters.dedup();
        for idx in harvesters {
            self.release_builder_if(idx);
            self.units[idx].order_queue.clear();
            assign_harvester_at(&mut self.units, idx, &mut self.resources, node_id);
            self.units[idx].attack_phase = AttackPhase::Ready;
        }
    }

    pub fn cmd_attack_building(&mut self, team: u8, unit_ids: &[u32], building_id: u32) {
        self.cmd_attack_building_queued(team, unit_ids, building_id, false);
    }

    pub fn cmd_attack_building_queued(
        &mut self,
        team: u8,
        unit_ids: &[u32],
        building_id: u32,
        queued: bool,
    ) {
        if find_building_idx_by_id(&self.buildings, building_id).is_none() {
            return;
        }
        for &id in unit_ids {
            if let Some(idx) = find_unit_idx_by_id(&self.units, id) {
                if !self.units[idx].alive || self.units[idx].team != team {
                    continue;
                }
                if self.try_enqueue_order(idx, Order::AttackBuilding { building_id }, queued) {
                    continue;
                }
                self.release_unit_harvest(idx);
                self.release_builder_if(idx);
                let u = &mut self.units[idx];
                u.order_queue.clear();
                u.order = Order::AttackBuilding { building_id };
            }
        }
    }

    fn team_faction(&self, team: u8) -> Faction {
        if team == 0 {
            self.player_faction
        } else {
            self.enemy_faction
        }
    }

    fn matching_producer_exists(&self, team: u8, producer: BuildingKind) -> bool {
        self.buildings
            .iter()
            .any(|b| b.is_operational() && b.team == team && b.kind == producer)
    }

    fn building_accepts_unit(&self, building: &Building, kind: UnitKind) -> bool {
        if !building.is_operational() {
            return false;
        }
        let faction = building.faction;
        if !building.kind.trains_unit(faction, kind) {
            return false;
        }
        if building.kind == BuildingKind::CommandHQ && !kind.is_harvester() {
            let producer = BuildingKind::producer_for(faction, kind);
            return !self.matching_producer_exists(building.team, producer);
        }
        true
    }

    fn pick_global_producer(&self, team: u8, kind: UnitKind) -> Option<usize> {
        let faction = self.team_faction(team);
        let producer = BuildingKind::producer_for(faction, kind);
        let mut best: Option<usize> = None;
        let mut best_len = usize::MAX;
        let mut best_id = u32::MAX;
        for (i, b) in self.buildings.iter().enumerate() {
            if !b.is_operational() || b.team != team || b.kind != producer {
                continue;
            }
            if b.train_queue.len() >= TRAIN_QUEUE_CAP {
                continue;
            }
            let qlen = b.train_queue.len();
            if qlen < best_len || (qlen == best_len && b.id < best_id) {
                best = Some(i);
                best_len = qlen;
                best_id = b.id;
            }
        }
        if best.is_some() {
            return best;
        }
        if producer != BuildingKind::CommandHQ && !self.matching_producer_exists(team, producer) {
            return self.buildings.iter().position(|b| {
                b.is_operational()
                    && b.team == team
                    && b.kind == BuildingKind::CommandHQ
                    && b.train_queue.len() < TRAIN_QUEUE_CAP
            });
        }
        None
    }

    fn queue_unit_on_building(&mut self, team: u8, bi: usize, kind: UnitKind) -> bool {
        if self.buildings[bi].train_queue.len() >= TRAIN_QUEUE_CAP {
            return false;
        }
        if !self.buildings[bi].is_operational() {
            return false;
        }
        if self.supply_used(team) + kind.supply_cost() > self.supply_cap(team) {
            return false;
        }
        let cost = kind.cost();
        if !self.economies[(team as usize).min(1)].spend(cost.alloy, cost.flux, cost.resonance) {
            return false;
        }
        self.buildings[bi].train_queue.push(kind);
        true
    }

    /// Queue `kind` on the shortest-queue matching producer (HQ fallback if that producer is gone).
    pub fn cmd_train(&mut self, team: u8, kind_u8: u8) -> bool {
        let Some(kind) = UnitKind::from_u8(kind_u8) else {
            return false;
        };
        if kind.faction() != self.team_faction(team) {
            return false;
        }
        let Some(bi) = self.pick_global_producer(team, kind) else {
            return false;
        };
        self.queue_unit_on_building(team, bi, kind)
    }

    /// Queue `kind` on a specific owned production building.
    pub fn cmd_train_at(&mut self, team: u8, kind_u8: u8, building_id: u32) -> bool {
        let Some(kind) = UnitKind::from_u8(kind_u8) else {
            return false;
        };
        if kind.faction() != self.team_faction(team) {
            return false;
        }
        let Some(bi) = find_building_idx_by_id(&self.buildings, building_id) else {
            return false;
        };
        if self.buildings[bi].team != team || !self.building_accepts_unit(&self.buildings[bi], kind)
        {
            return false;
        }
        self.queue_unit_on_building(team, bi, kind)
    }

    /// Cancel a queued unit on `building_id` at `slot` (0 = currently training) and refund its cost.
    pub fn cmd_cancel_train(&mut self, team: u8, building_id: u32, slot: u8) -> bool {
        let Some(bi) = find_building_idx_by_id(&self.buildings, building_id) else {
            return false;
        };
        if !self.buildings[bi].alive || self.buildings[bi].team != team {
            return false;
        }
        let slot = slot as usize;
        if slot >= self.buildings[bi].train_queue.len() {
            return false;
        }
        let kind = self.buildings[bi].train_queue.remove(slot);
        if slot == 0 {
            self.buildings[bi].train_ticks_left = 0;
            self.buildings[bi].train_total_ticks = 0;
        }
        let cost = kind.cost();
        let eco = &mut self.economies[(team as usize).min(1)];
        eco.alloy += cost.alloy;
        eco.flux += cost.flux;
        eco.resonance += cost.resonance;
        true
    }

    fn placement_blocked(&self, x: Fx, y: Fx, radius: Fx) -> bool {
        if is_cliff_blocked(x, y) {
            return true;
        }
        if x.abs() > ARENA_HALF_W || y.abs() > ARENA_HALF_H {
            return true;
        }
        for b in &self.buildings {
            if !b.alive {
                continue;
            }
            let min_d = radius.add(b.radius).add(Fx::from_ratio(45, 100));
            if Fx::within_dist(b.x.sub(x), b.y.sub(y), min_d) {
                return true;
            }
        }
        for n in &self.resources {
            if n.amount <= 0 {
                continue;
            }
            let min_d = radius.add(n.radius).add(Fx::from_ratio(28, 100));
            if Fx::within_dist(n.x.sub(x), n.y.sub(y), min_d) {
                return true;
            }
        }
        for o in &self.obstacles {
            let min_d = radius.add(o.radius).add(Fx::from_ratio(4, 10));
            if Fx::within_dist(o.x.sub(x), o.y.sub(y), min_d) {
                return true;
            }
        }
        false
    }

    /// Place an extra T1/T2 or T3 production building at `(x, y)` and assign a worker.
    pub fn cmd_build(&mut self, team: u8, kind_u8: u8, x: Fx, y: Fx) -> bool {
        self.cmd_build_with_workers(team, kind_u8, x, y, &[])
    }

    pub fn cmd_build_with_workers(
        &mut self,
        team: u8,
        kind_u8: u8,
        x: Fx,
        y: Fx,
        worker_ids: &[u32],
    ) -> bool {
        let Some(kind) = BuildingKind::from_u8(kind_u8) else {
            return false;
        };
        if !kind.is_constructable() {
            return false;
        }
        let faction = self.team_faction(team);
        if kind.faction() != Some(faction) {
            return false;
        }
        let has_hq = self
            .buildings
            .iter()
            .any(|b| b.is_operational() && b.team == team && b.kind == BuildingKind::CommandHQ);
        if !has_hq {
            return false;
        }
        let Some((ca, cf, cr)) = kind.construct_cost() else {
            return false;
        };
        let stats = kind.stats(faction);
        let cx = x.clamp(ARENA_HALF_W.neg(), ARENA_HALF_W);
        let cy = y.clamp(ARENA_HALF_H.neg(), ARENA_HALF_H);
        if self.placement_blocked(cx, cy, stats.radius) {
            return false;
        }
        let Some(worker_idx) = self.pick_builder(team, worker_ids, cx, cy) else {
            return false;
        };
        if !self.economies[(team as usize).min(1)].spend(ca, cf, cr) {
            return false;
        }
        let bid = self.next_building_id;
        self.next_building_id = self.next_building_id.wrapping_add(1);
        let z = terrain_height(cx, cy);
        let total = kind.construct_ticks().max(1);
        let start_hp = stats
            .max_hp
            .mul(Fx::from_ratio(CONSTRUCT_START_HP_PCT, 100));
        self.buildings.push(Building {
            id: bid,
            team,
            faction,
            kind,
            x: cx,
            y: cy,
            z,
            radius: stats.radius,
            hp: start_hp,
            max_hp: stats.max_hp,
            shield: Fx::ZERO,
            max_shield: stats.max_shield,
            shield_regen_delay: 0,
            target_node_id: None,
            harvest_timer: 0,
            bloom_timer: 0,
            train_queue: Vec::new(),
            train_ticks_left: 0,
            train_total_ticks: 0,
            alive: true,
            construct_ticks_left: total,
            construct_total_ticks: total,
            builder_id: Some(self.units[worker_idx].id),
            rally_set: false,
            rally_x: cx,
            rally_y: cy,
            rally_node_id: None,
        });
        self.map.stamp_building(cx, cy, stats.radius, true);
        self.assign_build_order(worker_idx, bid, false);
        self.events.push(SimEvent {
            kind: SimEventKind::BuildingPlaced,
            team,
            x: cx,
            y: cy,
            tx: cx,
            ty: cy,
            radius: stats.radius,
            value: Fx::from_int(kind as i32),
        });
        true
    }

    /// Cancel an unfinished construction site, free the worker, and refund 75% of the cost.
    pub fn cmd_cancel_build(&mut self, team: u8, building_id: u32) -> bool {
        let Some(bi) = find_building_idx_by_id(&self.buildings, building_id) else {
            return false;
        };
        if !self.buildings[bi].alive
            || self.buildings[bi].team != team
            || self.buildings[bi].is_complete()
        {
            return false;
        }
        let kind = self.buildings[bi].kind;
        let builder = self.buildings[bi].builder_id;
        let bx = self.buildings[bi].x;
        let by = self.buildings[bi].y;
        let br = self.buildings[bi].radius;
        self.buildings[bi].alive = false;
        self.buildings[bi].builder_id = None;
        self.buildings[bi].train_queue.clear();
        self.map.stamp_building(bx, by, br, false);
        if let Some(uid) = builder {
            if let Some(ui) = find_unit_idx_by_id(&self.units, uid) {
                if matches!(self.units[ui].order, Order::Build { building_id: bid } if bid == building_id)
                {
                    self.units[ui].order = Order::Idle;
                    if !self.units[ui].order_queue.is_empty() {
                        self.units[ui].order = self.units[ui].order_queue.remove(0);
                    }
                }
            }
        }
        if let Some((ca, cf, cr)) = kind.construct_cost() {
            let eco = &mut self.economies[(team as usize).min(1)];
            eco.alloy += ca * CANCEL_BUILD_REFUND_PCT / 100;
            eco.flux += cf * CANCEL_BUILD_REFUND_PCT / 100;
            eco.resonance += cr * CANCEL_BUILD_REFUND_PCT / 100;
        }
        true
    }

    /// Send selected harvesters to resume an unfinished friendly construction site.
    pub fn cmd_resume_build(&mut self, team: u8, unit_ids: &[u32], building_id: u32) -> bool {
        self.cmd_resume_build_queued(team, unit_ids, building_id, false)
    }

    pub fn cmd_resume_build_queued(
        &mut self,
        team: u8,
        unit_ids: &[u32],
        building_id: u32,
        queued: bool,
    ) -> bool {
        let Some(bi) = find_building_idx_by_id(&self.buildings, building_id) else {
            return false;
        };
        if !self.buildings[bi].alive
            || self.buildings[bi].team != team
            || self.buildings[bi].is_complete()
        {
            return false;
        }
        let mut assigned = false;
        let mut workers: Vec<usize> = Vec::new();
        for &id in unit_ids {
            if let Some(idx) = find_unit_idx_by_id(&self.units, id) {
                let u = &self.units[idx];
                if u.alive && u.team == team && u.kind.is_harvester() {
                    workers.push(idx);
                }
            }
        }
        workers.sort_by_key(|&idx| self.units[idx].id);
        workers.dedup();
        for idx in workers {
            if queued && !matches!(self.units[idx].order, Order::Idle) {
                if self.try_enqueue_order(idx, Order::Build { building_id }, true) {
                    assigned = true;
                }
                continue;
            }
            if !assigned {
                if let Some(prev) = self.buildings[bi].builder_id {
                    if prev != self.units[idx].id {
                        if let Some(pi) = find_unit_idx_by_id(&self.units, prev) {
                            if matches!(
                                self.units[pi].order,
                                Order::Build { building_id: bid } if bid == building_id
                            ) {
                                self.units[pi].order = Order::Idle;
                            }
                        }
                    }
                }
                self.buildings[bi].builder_id = Some(self.units[idx].id);
            }
            self.assign_build_order(idx, building_id, false);
            assigned = true;
        }
        assigned
    }

    /// Set a rally point on a completed HQ or production building.
    /// `node_id == 0` means a ground rally; otherwise newly trained harvesters gather that node.
    pub fn cmd_set_rally(
        &mut self,
        team: u8,
        building_id: u32,
        x: Fx,
        y: Fx,
        node_id: u32,
    ) -> bool {
        let Some(bi) = find_building_idx_by_id(&self.buildings, building_id) else {
            return false;
        };
        if !self.buildings[bi].is_operational()
            || self.buildings[bi].team != team
            || !self.buildings[bi].kind.is_production()
        {
            return false;
        }
        let cx = x.clamp(ARENA_HALF_W.neg(), ARENA_HALF_W);
        let cy = y.clamp(ARENA_HALF_H.neg(), ARENA_HALF_H);
        self.buildings[bi].rally_set = true;
        self.buildings[bi].rally_x = cx;
        self.buildings[bi].rally_y = cy;
        self.buildings[bi].rally_node_id = if node_id == 0 {
            None
        } else if find_node_idx_by_id(&self.resources, node_id).is_some() {
            Some(node_id)
        } else {
            None
        };
        true
    }

    pub fn supply_used(&self, team: u8) -> i32 {
        let mut used = 0i32;
        for u in &self.units {
            if u.alive && u.team == team {
                used += u.kind.supply_cost();
            }
        }
        for b in &self.buildings {
            if b.alive && b.team == team {
                for k in &b.train_queue {
                    used += k.supply_cost();
                }
            }
        }
        used
    }

    pub fn supply_cap(&self, team: u8) -> i32 {
        let mut cap = 0i32;
        for b in &self.buildings {
            if b.is_operational() && b.team == team {
                cap += b.kind.supply_provided();
            }
        }
        cap.min(SUPPLY_MAX)
    }

    pub fn cmd_upgrade(&mut self, team: u8, upgrade_id: u8) -> bool {
        let has_hq = self
            .buildings
            .iter()
            .any(|b| b.alive && b.team == team && b.kind == BuildingKind::CommandHQ);
        if !has_hq {
            return false;
        }
        let ti = (team as usize).min(1);
        let cur = self.economies[ti].level_of(upgrade_id);
        let Some((ca, cf, cr)) = TeamEconomy::upgrade_cost(upgrade_id, cur) else {
            return false;
        };
        if !self.economies[ti].spend(ca, cf, cr) {
            return false;
        }
        match upgrade_id {
            0 => self.economies[ti].weapon_level += 1,
            1 => self.economies[ti].armor_level += 1,
            _ => self.economies[ti].overdrive_level += 1,
        }
        true
    }

    /// Triggers race-specific signature abilities for each selected unit.
    pub fn cmd_ability(&mut self, team: u8, unit_ids: &[u32], x: Fx, y: Fx) {
        let cancel_bs = self.tuning.allow_backswing_cancel;
        let mut pending_emp: Vec<(usize, Fx, Fx)> = Vec::new();
        let mut pending_nova: Vec<(usize, Fx, Fx)> = Vec::new();

        for &id in unit_ids {
            let Some(idx) = find_unit_idx_by_id(&self.units, id) else {
                continue;
            };
            if !self.units[idx].alive
                || self.units[idx].team != team
                || self.units[idx].ability_cooldown > 0
                || self.units[idx].emp_silenced_ticks > 0
            {
                continue;
            }

            let kind = self.units[idx].kind;
            let raw_cd = kind.stats().ability_cooldown_ticks as i32;
            let od = self.economies[(team as usize).min(1)].overdrive_level as i32;
            let cd = ((raw_cd * (100 - od * 15).max(55)) / 100) as u16;

            match kind {
                // Vanguard Ranger: Thruster Dash (burst leap 4.2u + 4s fire-rate overdrive)
                UnitKind::Ranger => {
                    let u = &mut self.units[idx];
                    let old_x = u.x;
                    let old_y = u.y;
                    let (dx, dy) = Fx::normalize(x.sub(old_x), y.sub(old_y));
                    let (dir_x, dir_y) = if dx.0 == 0 && dy.0 == 0 {
                        Fx::sin_cos(u.facing)
                    } else {
                        (dx, dy)
                    };
                    let dash_dist = Fx::from_ratio(42, 10);
                    let r = u.kind.stats().radius;
                    let mut nx = old_x
                        .add(dir_x.mul(dash_dist))
                        .clamp(ARENA_HALF_W.sub(r).neg(), ARENA_HALF_W.sub(r));
                    let mut ny = old_y
                        .add(dir_y.mul(dash_dist))
                        .clamp(ARENA_HALF_H.sub(r).neg(), ARENA_HALF_H.sub(r));
                    (nx, ny) = terrain::resolve_cliff_collision(nx, ny, r);
                    u.x = nx;
                    u.y = ny;
                    u.z = terrain_height(nx, ny);
                    u.prev_x = nx;
                    u.prev_y = ny;
                    u.prev_z = u.z;
                    u.buff_ticks = 240; // 4s overdrive
                    u.ability_cooldown = cd;
                    if cancel_bs {
                        u.attack_phase = AttackPhase::Ready;
                    }
                    self.events.push(SimEvent {
                        kind: SimEventKind::DashOrBuff,
                        team,
                        x: old_x,
                        y: old_y,
                        tx: nx,
                        ty: ny,
                        radius: Fx::from_ratio(8, 10),
                        value: Fx::ONE,
                    });
                }

                // Vanguard Aegis: Lock Phalanx (5s shield wall + damage reduction aura)
                UnitKind::Aegis => {
                    let u = &mut self.units[idx];
                    u.buff_ticks = 300;
                    u.ability_cooldown = cd;
                    self.zones.push(GroundZone {
                        kind: ZoneKind::PhalanxAura,
                        team,
                        x: u.x,
                        y: u.y,
                        z: u.z,
                        radius: Fx::from_int(3),
                        ticks_left: 300,
                    });
                    self.events.push(SimEvent {
                        kind: SimEventKind::DashOrBuff,
                        team,
                        x: u.x,
                        y: u.y,
                        tx: u.x,
                        ty: u.y,
                        radius: Fx::from_int(3),
                        value: Fx::from_int(2),
                    });
                }

                // Vanguard Valkyrie: Overcharge Rail (resets weapon cooldown immediately!)
                UnitKind::Valkyrie => {
                    let u = &mut self.units[idx];
                    u.weapon_cooldown = 0;
                    u.ability_cooldown = cd;
                    self.events.push(SimEvent {
                        kind: SimEventKind::DashOrBuff,
                        team,
                        x: u.x,
                        y: u.y,
                        tx: u.x,
                        ty: u.y,
                        radius: Fx::from_ratio(14, 10),
                        value: Fx::from_int(3),
                    });
                }

                // Axiom VectorDrone: Overclock Sync (+18 shield restore & temporary speed boost)
                UnitKind::VectorDrone => {
                    let u = &mut self.units[idx];
                    let max_s = u.kind.stats().max_shield;
                    u.shield = u.shield.add(Fx::from_int(18)).min(max_s);
                    u.buff_ticks = 180;
                    u.ability_cooldown = cd;
                    self.events.push(SimEvent {
                        kind: SimEventKind::DashOrBuff,
                        team,
                        x: u.x,
                        y: u.y,
                        tx: u.x,
                        ty: u.y,
                        radius: Fx::from_ratio(11, 10),
                        value: Fx::from_int(4),
                    });
                }

                // Axiom Tessera: Form Shift (toggle Skirmish <-> Relay Form)
                UnitKind::Tessera => {
                    let u = &mut self.units[idx];
                    u.form_mode = if u.form_mode == 0 { 1 } else { 0 };
                    u.ability_cooldown = cd;
                    self.events.push(SimEvent {
                        kind: SimEventKind::PounceOrShift,
                        team,
                        x: u.x,
                        y: u.y,
                        tx: u.x,
                        ty: u.y,
                        radius: Fx::from_ratio(14, 10),
                        value: Fx::from_int(u.form_mode as i32),
                    });
                }

                // Axiom NaniteWeaver: EMP Pulse (strips shields & silences enemy buffs/abilities)
                UnitKind::NaniteWeaver => {
                    let ux = self.units[idx].x;
                    let uy = self.units[idx].y;
                    self.units[idx].ability_cooldown = cd;
                    pending_emp.push((idx, ux, uy));
                }

                // Xenovir NyxLasher: Shadow Pounce (leaps up to 7.5u over cliffs/obstacles!)
                UnitKind::NyxLasher => {
                    let u = &mut self.units[idx];
                    let old_x = u.x;
                    let old_y = u.y;
                    let dx = x.sub(old_x);
                    let dy = y.sub(old_y);
                    let max_leap = Fx::from_ratio(75, 10);
                    let dist = Fx::len(dx, dy);
                    let (dest_x, dest_y) = if dist <= max_leap {
                        (x, y)
                    } else {
                        let (nx, ny) = Fx::normalize(dx, dy);
                        (old_x.add(nx.mul(max_leap)), old_y.add(ny.mul(max_leap)))
                    };
                    let r = u.kind.stats().radius;
                    let nx = dest_x.clamp(ARENA_HALF_W.sub(r).neg(), ARENA_HALF_W.sub(r));
                    let ny = dest_y.clamp(ARENA_HALF_H.sub(r).neg(), ARENA_HALF_H.sub(r));
                    u.x = nx;
                    u.y = ny;
                    u.z = terrain_height(nx, ny);
                    u.prev_x = old_x;
                    u.prev_y = old_y;
                    u.prev_z = terrain_height(old_x, old_y);
                    u.pounce_ticks = 14;
                    u.ability_cooldown = cd;
                    if cancel_bs {
                        u.attack_phase = AttackPhase::Ready;
                    }
                    self.events.push(SimEvent {
                        kind: SimEventKind::PounceOrShift,
                        team,
                        x: old_x,
                        y: old_y,
                        tx: nx,
                        ty: ny,
                        radius: Fx::from_ratio(11, 10),
                        value: Fx::from_int(UnitKind::NyxLasher as i32),
                    });
                }

                // Xenovir VesperSlinger: Spore Surge (large Bio-Bloom pool at target area)
                UnitKind::VesperSlinger => {
                    let u = &mut self.units[idx];
                    let ux = u.x;
                    let uy = u.y;
                    u.ability_cooldown = cd;
                    let dx = x.sub(ux);
                    let dy = y.sub(uy);
                    let max_r = Fx::from_int(9);
                    let (zx, zy) = if Fx::within_dist(dx, dy, max_r) {
                        (x, y)
                    } else {
                        let (nx, ny) = Fx::normalize(dx, dy);
                        (ux.add(nx.mul(max_r)), uy.add(ny.mul(max_r)))
                    };
                    let gz = terrain_height(zx, zy);
                    self.zones.push(GroundZone {
                        kind: ZoneKind::BioBloom,
                        team,
                        x: zx,
                        y: zy,
                        z: gz,
                        radius: Fx::from_ratio(34, 10),
                        ticks_left: 330,
                    });
                    self.events.push(SimEvent {
                        kind: SimEventKind::SplashExplosion,
                        team,
                        x: zx,
                        y: zy,
                        tx: zx,
                        ty: zy,
                        radius: Fx::from_ratio(34, 10),
                        value: Fx::from_int(18),
                    });
                }

                // Xenovir MawLeviathan: Bio-Nova (radial 3.8u shockwave + knockback + BioBloom)
                UnitKind::MawLeviathan => {
                    let ux = self.units[idx].x;
                    let uy = self.units[idx].y;
                    self.units[idx].ability_cooldown = cd;
                    pending_nova.push((idx, ux, uy));
                }

                UnitKind::RazorMite
                | UnitKind::ScavengerRig
                | UnitKind::FabricatorDrone
                | UnitKind::SporeForager => {}
            }
        }

        for (src_idx, ex, ey) in pending_emp {
            let src_team = self.units[src_idx].team;
            let emp_r = Fx::from_ratio(36, 10);
            self.events.push(SimEvent {
                kind: SimEventKind::EmpPulse,
                team: src_team,
                x: ex,
                y: ey,
                tx: ex,
                ty: ey,
                radius: emp_r,
                value: Fx::from_int(65),
            });
            for u in self.units.iter_mut() {
                if !u.alive || u.team == src_team {
                    continue;
                }
                if Fx::within_dist(u.x.sub(ex), u.y.sub(ey), emp_r) {
                    u.shield = u.shield.sub(Fx::from_int(65)).max(Fx::ZERO);
                    u.buff_ticks = 0;
                    u.emp_silenced_ticks = 210; // 3.5s silence
                }
            }
        }

        for (src_idx, nx, ny) in pending_nova {
            let src_team = self.units[src_idx].team;
            let nova_r = Fx::from_ratio(38, 10);
            let gz = terrain_height(nx, ny);
            self.zones.push(GroundZone {
                kind: ZoneKind::BioBloom,
                team: src_team,
                x: nx,
                y: ny,
                z: gz,
                radius: nova_r,
                ticks_left: 270,
            });
            self.events.push(SimEvent {
                kind: SimEventKind::BioNova,
                team: src_team,
                x: nx,
                y: ny,
                tx: nx,
                ty: ny,
                radius: nova_r,
                value: Fx::from_int(36),
            });
            let mut hit_indices = Vec::new();
            for (ei, e) in self.units.iter().enumerate() {
                if e.alive
                    && e.team != src_team
                    && Fx::within_dist(e.x.sub(nx), e.y.sub(ny), nova_r)
                {
                    hit_indices.push(ei);
                }
            }
            let attacker_id = self.units[src_idx].id;
            for ei in hit_indices {
                combat::apply_damage(
                    ei,
                    Fx::from_int(36),
                    &mut self.units,
                    &self.economies,
                    &mut self.events,
                    &mut self.kill_counts,
                    attacker_id,
                );
            }
        }
    }
}

fn order_hash(order: Order) -> u64 {
    match order {
        Order::Idle => 1,
        Order::Move { x, y } => {
            2 ^ ((x.raw() as u32 as u64) << 8) ^ ((y.raw() as u32 as u64) << 32)
        }
        Order::AttackMove { x, y } => {
            3 ^ ((x.raw() as u32 as u64) << 8) ^ ((y.raw() as u32 as u64) << 32)
        }
        Order::AttackTarget { target_id } => 4 ^ ((target_id as u64) << 8),
        Order::HoldPosition => 5,
        Order::Patrol {
            ax,
            ay,
            bx,
            by,
            to_b,
        } => {
            6 ^ ((ax.raw() as u32 as u64) << 4)
                ^ ((ay.raw() as u32 as u64) << 16)
                ^ ((bx.raw() as u32 as u64) << 28)
                ^ ((by.raw() as u32 as u64) << 40)
                ^ (to_b as u64)
        }
        Order::Gather { node_id } => 7 ^ ((node_id as u64) << 8),
        Order::AttackBuilding { building_id } => 8 ^ ((building_id as u64) << 8),
        Order::Build { building_id } => 9 ^ ((building_id as u64) << 8),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::map::MapCell;

    #[test]
    fn test_fixed_point_math() {
        let a = Fx::from_int(3);
        let b = Fx::from_ratio(5, 2);
        assert_eq!(a.mul(b), Fx::from_ratio(15, 2));
        assert_eq!(Fx::len(Fx::from_int(3), Fx::from_int(4)), Fx::from_int(5));
    }

    #[test]
    fn test_starting_resources_apply_test_mode_multiplier() {
        let sim = Simulation::new(0, 2, 1);
        let expected_alloy = types::STARTING_ALLOY * types::TEST_MODE_STARTING_RESOURCE_MULTIPLIER;
        let expected_flux = types::STARTING_FLUX * types::TEST_MODE_STARTING_RESOURCE_MULTIPLIER;
        let expected_resonance =
            types::STARTING_RESONANCE * types::TEST_MODE_STARTING_RESOURCE_MULTIPLIER;
        for team in 0..2 {
            assert_eq!(sim.economies[team].alloy, expected_alloy);
            assert_eq!(sim.economies[team].flux, expected_flux);
            assert_eq!(sim.economies[team].resonance, expected_resonance);
        }
    }

    #[test]
    fn test_sector09_terrain_ramps_and_cliffs() {
        assert_eq!(terrain_height(Fx::ZERO, Fx::ZERO), Fx::ZERO);
        assert_eq!(
            terrain_height(Fx::from_int(-46), Fx::ZERO),
            Fx::from_ratio(32, 10)
        );
        assert_eq!(
            terrain_height(Fx::from_int(46), Fx::ZERO),
            Fx::from_ratio(32, 10)
        );
        // Diagonal bridge mid (18.4, 18.4) -> diag_u ~ 26.0 -> half height ~ 1.6 & unblocked
        let mid_h = terrain_height(Fx::from_ratio(184, 10), Fx::from_ratio(184, 10));
        assert!(
            mid_h >= Fx::from_ratio(14, 10) && mid_h <= Fx::from_ratio(18, 10),
            "Mid diagonal bridge height should be ~1.6, got {:?}",
            mid_h
        );
        assert!(!terrain::is_cliff_blocked(
            Fx::from_ratio(184, 10),
            Fx::from_ratio(184, 10)
        ));
        // Chasm moat at (26, 0) must be blocked
        assert!(terrain::is_cliff_blocked(Fx::from_int(26), Fx::ZERO));
        // N/S crater void at (0, 26) must be blocked
        assert!(terrain::is_cliff_blocked(Fx::ZERO, Fx::from_int(26)));
    }

    #[test]
    fn test_sector09_bases_are_tight_and_clear() {
        let sim = Simulation::new(0, 2, 909);
        assert_eq!(sim.resources.len(), 34, "Sector 09 keeps 34 resource nodes");

        let overlaps = |ax: Fx, ay: Fx, ar: Fx, bx: Fx, by: Fx, br: Fx| {
            Fx::within_dist(ax.sub(bx), ay.sub(by), ar.add(br))
        };

        for n in &sim.resources {
            assert!(
                !is_cliff_blocked(n.x, n.y),
                "Resource {} sits in a cliff at ({}, {})",
                n.id,
                n.x.to_f32(),
                n.y.to_f32()
            );
        }
        for i in 0..sim.resources.len() {
            for j in (i + 1)..sim.resources.len() {
                let a = &sim.resources[i];
                let b = &sim.resources[j];
                assert!(
                    !overlaps(a.x, a.y, a.radius, b.x, b.y, b.radius),
                    "Resources {} and {} overlap",
                    a.id,
                    b.id
                );
            }
        }

        let hq = sim
            .buildings
            .iter()
            .find(|b| b.team == 0 && b.kind == BuildingKind::CommandHQ)
            .unwrap();
        let main_alloy = sim
            .resources
            .iter()
            .filter(|n| {
                n.kind == types::ResourceKind::Alloy
                    && n.x.0 < Fx::from_int(-48).0
                    && n.y.abs() < Fx::from_int(6)
            })
            .count();
        assert_eq!(main_alloy, 4, "West main keeps a 4-patch alloy crescent");
        for n in sim
            .resources
            .iter()
            .filter(|n| n.x.0 < Fx::from_int(-48).0 && n.y.abs() < Fx::from_int(6))
        {
            let d_sq = Fx::dist_sq_i64(n.x.sub(hq.x), n.y.sub(hq.y));
            let limit = Fx::from_int(10);
            let lim_sq = (limit.0 as i64) * (limit.0 as i64);
            assert!(
                d_sq < lim_sq,
                "Main-base node {} drifted away from the HQ",
                n.id
            );
            assert!(
                !overlaps(n.x, n.y, n.radius, hq.x, hq.y, hq.radius),
                "Main-base node {} clips the HQ",
                n.id
            );
        }

        for b in sim
            .buildings
            .iter()
            .filter(|b| b.kind != BuildingKind::CommandHQ)
        {
            assert!(
                !is_cliff_blocked(b.x, b.y),
                "Production building sits in a cliff"
            );
            for other in sim.buildings.iter().filter(|o| o.id != b.id) {
                assert!(
                    !overlaps(b.x, b.y, b.radius, other.x, other.y, other.radius),
                    "Buildings {} and {} overlap",
                    b.id,
                    other.id
                );
            }
            for n in &sim.resources {
                assert!(
                    !overlaps(b.x, b.y, b.radius, n.x, n.y, n.radius),
                    "Building {} clips resource {}",
                    b.id,
                    n.id
                );
            }
        }

        for u in sim
            .units
            .iter()
            .filter(|u| u.kind.is_harvester() && u.team == 0)
        {
            let r = u.kind.stats().radius;
            for b in sim.buildings.iter().filter(|b| b.team == 0) {
                assert!(
                    !overlaps(u.x, u.y, r, b.x, b.y, b.radius),
                    "Harvester {} starts inside building {}",
                    u.id,
                    b.id
                );
            }
            for n in &sim.resources {
                assert!(
                    !overlaps(u.x, u.y, r, n.x, n.y, n.radius),
                    "Harvester {} starts inside resource {}",
                    u.id,
                    n.id
                );
            }
        }

        let armory = sim
            .buildings
            .iter()
            .find(|b| b.team == 0 && b.kind == BuildingKind::DropArmory)
            .unwrap();
        let gantry = sim
            .buildings
            .iter()
            .find(|b| b.team == 0 && b.kind == BuildingKind::StriderGantry)
            .unwrap();
        assert_eq!(hq.radius, Fx::from_ratio(262, 100));
        assert_eq!(armory.radius, Fx::from_ratio(152, 100));
        assert_eq!(gantry.radius, Fx::from_ratio(168, 100));
        assert!(
            armory.radius.0 * 100 < hq.radius.0 * 60,
            "T1/T2 should be under 60% of HQ radius"
        );
        assert!(
            armory.radius.0 * 100 > hq.radius.0 * 58,
            "T1/T2 should be over 58% of HQ radius"
        );
        assert!(
            gantry.radius.0 * 100 < hq.radius.0 * 66,
            "T3 should be under 66% of HQ radius"
        );
        assert!(
            gantry.radius.0 * 100 > hq.radius.0 * 64,
            "T3 should be over 64% of HQ radius"
        );
    }

    #[test]
    fn test_valkyrie_piercing_rail_beam() {
        let mut sim = Simulation::new(0, 2, 1);
        sim.units.clear();
        sim.obstacles.clear();
        sim.buildings.clear();

        sim.units.push(Unit::new(
            1,
            0,
            UnitKind::Valkyrie,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        let mut e1 = Unit::new(
            2,
            1,
            UnitKind::MawLeviathan,
            Fx::from_int(4),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        );
        e1.order = Order::HoldPosition;
        let mut e2 = Unit::new(
            3,
            1,
            UnitKind::MawLeviathan,
            Fx::from_int(8),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        );
        e2.order = Order::HoldPosition;
        sim.units.push(e1);
        sim.units.push(e2);

        sim.cmd_attack_target(0, &[1], 2);
        for _ in 0..8 {
            sim.step();
        }
        assert!(sim.units[1].hp < UnitKind::MawLeviathan.stats().max_hp);
        assert!(
            sim.units[2].hp < UnitKind::MawLeviathan.stats().max_hp,
            "Valkyrie piercing rail should damage both lined-up targets"
        );
    }

    #[test]
    fn test_axiom_mesh_link_synergy() {
        let mut sim = Simulation::new(1, 0, 7);
        sim.step();
        let linked = sim
            .units
            .iter()
            .filter(|u| u.team == 0 && u.mesh_links > 0)
            .count();
        assert!(linked >= 6, "Axiom starting squad should form mesh links");
        assert!(!sim.mesh_links.is_empty());
    }

    #[test]
    fn test_xenovir_bio_bloom_zone_and_pounce() {
        let mut sim = Simulation::new(2, 0, 11);
        // Nyx Lasher on West bastion near chasm lip at (-34, 0) pounces across chasm toward (-27, 0)
        let nyx_id = sim
            .units
            .iter()
            .find(|u| u.team == 0 && u.kind == UnitKind::NyxLasher)
            .unwrap()
            .id;
        sim.cmd_move(0, &[nyx_id], Fx::from_int(-34), Fx::ZERO);
        for _ in 0..40 {
            sim.step();
        }
        sim.cmd_ability(0, &[nyx_id], Fx::from_int(-26), Fx::ZERO);
        let u = sim.units.iter().find(|u| u.id == nyx_id).unwrap();
        assert!(u.pounce_ticks > 0);
        assert!(
            u.x > Fx::from_int(-32),
            "Shadow Pounce should leap past chasm edge"
        );

        // Vesper Spore Surge spawns a BioBloom zone
        let vesper_id = sim
            .units
            .iter()
            .find(|u| u.team == 0 && u.kind == UnitKind::VesperSlinger)
            .unwrap()
            .id;
        sim.cmd_ability(0, &[vesper_id], Fx::from_int(-30), Fx::ZERO);
        assert!(!sim.zones.is_empty());
    }

    #[test]
    fn test_vanguard_shuttle_harvesting() {
        let mut sim = Simulation::new(0, 2, 101);
        let init_alloy = sim.economies[0].alloy;
        let init_flux = sim.economies[0].flux;
        let init_res = sim.economies[0].resonance;
        for _ in 0..600 {
            sim.step();
        }
        assert!(
            sim.economies[0].alloy > init_alloy,
            "Vanguard should harvest Alloy"
        );
        assert!(
            sim.economies[0].flux > init_flux,
            "Vanguard should harvest Flux"
        );
        assert!(
            sim.economies[0].resonance > init_res,
            "Vanguard should harvest Resonance"
        );
    }

    #[test]
    fn test_axiom_wireless_siphon_harvesting() {
        let mut sim = Simulation::new(1, 0, 202);
        let init_flux = sim.economies[0].flux;
        for _ in 0..600 {
            sim.step();
        }
        assert!(
            sim.economies[0].flux > init_flux,
            "FabricatorDrones should harvest Flux and return it to HQ"
        );
    }

    #[test]
    fn test_xenovir_bloom_tendril_harvesting() {
        let mut sim = Simulation::new(2, 1, 303);
        let init_res = sim.economies[0].resonance;
        for _ in 0..480 {
            sim.step();
        }
        assert!(
            sim.economies[0].resonance > init_res,
            "SporeForagers should directly harvest & return Resonance"
        );
        assert!(
            !sim.zones.is_empty(),
            "SporeForagers should seed BioBloom zones while feeding"
        );
    }

    #[test]
    fn test_hq_training_and_3resource_upgrades() {
        let mut sim = Simulation::new(0, 2, 404);
        let before_units = sim.alive_counts().0;
        assert!(sim.cmd_train(0, UnitKind::Ranger as u8));
        assert!(
            sim.cmd_upgrade(0, 0),
            "Should afford Lv1 Weapons upgrade (70 Alloy, 45 Flux, 35 Res)"
        );
        assert_eq!(sim.economies[0].weapon_level, 1);
        for _ in 0..240 {
            sim.step();
        }
        assert!(
            sim.alive_counts().0 > before_units,
            "HQ should spawn newly trained unit"
        );
    }

    #[test]
    fn test_vanguard_production_buildings_in_sector09() {
        let sim = Simulation::new(0, 2, 505);
        let hq = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::CommandHQ)
            .expect("Vanguard HQ");
        let armory = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::DropArmory)
            .expect("Vanguard Drop Armory");
        let gantry = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::StriderGantry)
            .expect("Vanguard Strider Gantry");
        assert_eq!(
            hq.radius,
            BuildingKind::CommandHQ.stats(Faction::Vanguard).radius
        );
        assert_eq!(armory.max_hp, Fx::from_int(1100));
        assert_eq!(gantry.max_hp, Fx::from_int(1300));
        assert!(armory.y.0 > 0, "Drop Armory should sit north of HQ");
        assert!(gantry.y.0 < 0, "Strider Gantry should sit south of HQ");

        let mut sim = sim;
        assert!(sim.cmd_train(0, UnitKind::Ranger as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::DropArmory && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "T1 Ranger should queue on the Drop Armory"
        );
        sim.economies[0].alloy = 400;
        sim.economies[0].flux = 200;
        sim.economies[0].resonance = 80;
        assert!(sim.cmd_train(0, UnitKind::Valkyrie as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::StriderGantry && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "T3 Valkyrie should queue on the Strider Gantry"
        );
        assert!(sim.cmd_train(0, UnitKind::ScavengerRig as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::CommandHQ && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "Harvesters should still queue on Command HQ"
        );
    }

    #[test]
    fn test_axiom_production_buildings_in_sector09() {
        let sim = Simulation::new(1, 0, 606);
        let hq = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::CommandHQ)
            .expect("Axiom HQ");
        let compiler = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::ChassisCompiler)
            .expect("Axiom Chassis Compiler");
        let forge = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::SingularityForge)
            .expect("Axiom Singularity Forge");
        assert_eq!(
            hq.radius,
            BuildingKind::CommandHQ.stats(Faction::Axiom).radius
        );
        assert_eq!(compiler.max_hp, Fx::from_int(1100));
        assert_eq!(compiler.max_shield, Fx::from_int(280));
        assert_eq!(forge.max_hp, Fx::from_int(1300));
        assert_eq!(forge.max_shield, Fx::from_int(320));
        assert!(compiler.y.0 > 0, "Chassis Compiler should sit north of HQ");
        assert!(forge.y.0 < 0, "Singularity Forge should sit south of HQ");

        let mut sim = sim;
        assert!(sim.cmd_train(0, UnitKind::VectorDrone as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::ChassisCompiler && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "T1 Vector Drone should queue on the Chassis Compiler"
        );
        sim.economies[0].alloy = 400;
        sim.economies[0].flux = 200;
        sim.economies[0].resonance = 80;
        assert!(sim.cmd_train(0, UnitKind::NaniteWeaver as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::SingularityForge && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "T3 Nanite Weaver should queue on the Singularity Forge"
        );
        assert!(sim.cmd_train(0, UnitKind::FabricatorDrone as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::CommandHQ && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "Harvesters should still queue on Command HQ"
        );

        if let Some(compiler) = sim
            .buildings
            .iter_mut()
            .find(|b| b.kind == BuildingKind::ChassisCompiler && b.team == 0)
        {
            compiler.alive = false;
        }
        assert!(sim.cmd_train(0, UnitKind::Tessera as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::CommandHQ && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            2,
            "T2 Tessera should fall back to Command HQ when the Chassis Compiler is destroyed"
        );
    }

    #[test]
    fn test_xenovir_production_buildings_in_sector09() {
        let sim = Simulation::new(2, 1, 707);
        let hq = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::CommandHQ)
            .expect("Xenovir HQ");
        let polyp = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::GestationPolyp)
            .expect("Xenovir Gestation Polyp");
        let pit = sim
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == BuildingKind::ChrysalisPit)
            .expect("Xenovir Chrysalis Pit");
        assert_eq!(
            hq.radius,
            BuildingKind::CommandHQ.stats(Faction::Xenovir).radius
        );
        assert_eq!(polyp.max_hp, Fx::from_int(1100));
        assert_eq!(pit.max_hp, Fx::from_int(1300));
        assert!(polyp.y.0 > 0, "Gestation Polyp should sit north of HQ");
        assert!(pit.y.0 < 0, "Chrysalis Pit should sit south of HQ");

        let mut sim = sim;
        assert!(sim.cmd_train(0, UnitKind::NyxLasher as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::GestationPolyp && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "T1 Nyx Lasher should queue on the Gestation Polyp"
        );
        sim.economies[0].alloy = 400;
        sim.economies[0].flux = 200;
        sim.economies[0].resonance = 80;
        assert!(sim.cmd_train(0, UnitKind::MawLeviathan as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::ChrysalisPit && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "T3 Maw Leviathan should queue on the Chrysalis Pit"
        );
        assert!(sim.cmd_train(0, UnitKind::SporeForager as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::CommandHQ && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            1,
            "Harvesters should still queue on Command HQ"
        );

        if let Some(polyp) = sim
            .buildings
            .iter_mut()
            .find(|b| b.kind == BuildingKind::GestationPolyp && b.team == 0)
        {
            polyp.alive = false;
        }
        assert!(sim.cmd_train(0, UnitKind::VesperSlinger as u8));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.kind == BuildingKind::CommandHQ && b.team == 0)
                .unwrap()
                .train_queue
                .len(),
            2,
            "T2 Vesper Slinger should fall back to Command HQ when the Gestation Polyp is destroyed"
        );
    }

    #[test]
    fn test_3race_bit_exact_determinism() {
        let mut s1 = Simulation::new(0, 2, 4242);
        let mut s2 = Simulation::new(0, 2, 4242);
        let p_ids: Vec<u32> = s1
            .units
            .iter()
            .filter(|u| u.team == 0 && !u.kind.is_harvester())
            .map(|u| u.id)
            .collect();
        for tick in 0..600 {
            if tick == 20 {
                s1.cmd_attack_move(0, &p_ids, Fx::ZERO, Fx::ZERO);
                s2.cmd_attack_move(0, &p_ids, Fx::ZERO, Fx::ZERO);
            }
            if tick == 140 {
                s1.cmd_ability(0, &p_ids, Fx::from_int(-20), Fx::ZERO);
                s2.cmd_ability(0, &p_ids, Fx::from_int(-20), Fx::ZERO);
            }
            s1.step();
            s2.step();
            assert_eq!(
                s1.state_hash(),
                s2.state_hash(),
                "Diverged at tick {}",
                tick
            );
        }
    }

    fn isolate_combat_sim() -> Simulation {
        let mut sim = Simulation::new(0, 2, 1);
        sim.units.clear();
        sim.obstacles.clear();
        sim.buildings.clear();
        sim.resources.clear();
        sim.projectiles.clear();
        sim.intents.clear();
        sim.pathfinder.clear();
        sim
    }

    #[test]
    fn test_units_do_not_auto_attack_when_idle_or_hold() {
        // HoldPosition remains passive. Idle combat units now auto-attack, which is
        // covered by the dedicated idle acquisition / retaliation tests below.
        let mut sim = isolate_combat_sim();

        let mut p_hold = Unit::new(1, 0, UnitKind::Ranger, Fx::ZERO, Fx::ZERO, Fx::ZERO, 0);
        p_hold.order = Order::HoldPosition;
        let mut e_hold = Unit::new(
            2,
            1,
            UnitKind::NyxLasher,
            Fx::from_int(3),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        );
        e_hold.order = Order::HoldPosition;

        sim.units.push(p_hold);
        sim.units.push(e_hold);
        sim.intents.resize(sim.units.len(), empty_intent());

        for _ in 0..60 {
            sim.step();
        }
        assert!(
            sim.projectiles.is_empty(),
            "HoldPosition units should not fire projectiles"
        );
        assert_eq!(sim.units[0].hp, UnitKind::Ranger.stats().max_hp);
        assert_eq!(sim.units[1].hp, UnitKind::NyxLasher.stats().max_hp);
        assert_eq!(sim.units[0].x, Fx::ZERO);
        assert_eq!(sim.units[1].x, Fx::from_int(3));

        sim.cmd_attack_target(0, &[1], 2);
        for _ in 0..30 {
            sim.step();
        }
        assert!(
            sim.units[1].hp < UnitKind::NyxLasher.stats().max_hp,
            "Explicit attack target command should still deal damage"
        );
    }

    #[test]
    fn test_idle_units_auto_attack_enemy_in_range() {
        let mut sim = isolate_combat_sim();
        sim.units.push(Unit::new(
            1,
            0,
            UnitKind::Ranger,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        sim.units.push(Unit::new(
            2,
            1,
            UnitKind::NyxLasher,
            Fx::from_int(3),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        ));
        sim.intents.resize(sim.units.len(), empty_intent());

        for _ in 0..60 {
            sim.step();
        }
        assert!(
            sim.units[1].hp < UnitKind::NyxLasher.stats().max_hp,
            "Idle Ranger should auto-attack an enemy that is already in range"
        );
        assert!(
            sim.units[0].hp < UnitKind::Ranger.stats().max_hp,
            "Idle Nyx Lasher should auto-attack the opposing Ranger in range"
        );
    }

    #[test]
    fn test_idle_units_retaliate_when_attacked_including_longer_range() {
        let mut sim = isolate_combat_sim();
        // Valkyrie range (~10.5) exceeds Nyx acquisition (~10), so the idle Nyx
        // should not open fire until the longer-range shot actually lands.
        let mut nyx = Unit::new(1, 0, UnitKind::NyxLasher, Fx::ZERO, Fx::ZERO, Fx::ZERO, 0);
        nyx.order = Order::Idle;
        let mut valk = Unit::new(
            2,
            1,
            UnitKind::Valkyrie,
            Fx::from_ratio(111, 10),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        );
        valk.order = Order::HoldPosition;
        sim.units.push(nyx);
        sim.units.push(valk);
        sim.intents.resize(sim.units.len(), empty_intent());

        sim.cmd_attack_target(1, &[2], 1);

        let mut nyx_took_damage = false;
        for _ in 0..90 {
            sim.step();
            if sim.units[0].hp < UnitKind::NyxLasher.stats().max_hp {
                nyx_took_damage = true;
                break;
            }
        }
        assert!(
            nyx_took_damage,
            "Longer-range Valkyrie should be able to hit the idle Nyx"
        );

        let nyx_x_when_hit = sim.units[0].x;
        for _ in 0..120 {
            sim.step();
        }
        assert!(
            sim.units[0].x > nyx_x_when_hit,
            "Idle Nyx should close on the longer-range attacker after being hit"
        );
        assert!(
            sim.units[1].hp < UnitKind::Valkyrie.stats().max_hp || sim.units[0].x > Fx::from_int(6),
            "Idle Nyx should retaliate by engaging the Valkyrie"
        );
    }

    #[test]
    fn test_hold_position_units_do_not_auto_attack_or_retaliate() {
        let mut sim = isolate_combat_sim();
        let mut nyx = Unit::new(1, 0, UnitKind::NyxLasher, Fx::ZERO, Fx::ZERO, Fx::ZERO, 0);
        nyx.order = Order::HoldPosition;
        let mut ranger_in_range = Unit::new(
            2,
            1,
            UnitKind::Ranger,
            Fx::from_int(3),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        );
        ranger_in_range.order = Order::HoldPosition;
        sim.units.push(nyx);
        sim.units.push(ranger_in_range);
        sim.intents.resize(sim.units.len(), empty_intent());

        for _ in 0..60 {
            sim.step();
        }
        assert_eq!(
            sim.units[0].hp,
            UnitKind::NyxLasher.stats().max_hp,
            "HoldPosition Nyx should not be auto-attacked by a HoldPosition Ranger"
        );
        assert_eq!(sim.units[1].hp, UnitKind::Ranger.stats().max_hp);
        assert_eq!(sim.units[0].x, Fx::ZERO);
        assert_eq!(sim.units[1].x, Fx::from_int(3));

        // Longer-range attacker shoots the holding unit; it still must not chase or fire.
        let mut hold_sim = isolate_combat_sim();
        let mut holding_nyx = Unit::new(1, 0, UnitKind::NyxLasher, Fx::ZERO, Fx::ZERO, Fx::ZERO, 0);
        holding_nyx.order = Order::HoldPosition;
        let mut valk = Unit::new(
            2,
            1,
            UnitKind::Valkyrie,
            Fx::from_ratio(111, 10),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        );
        valk.order = Order::HoldPosition;
        hold_sim.units.push(holding_nyx);
        hold_sim.units.push(valk);
        hold_sim
            .intents
            .resize(hold_sim.units.len(), empty_intent());
        hold_sim.cmd_attack_target(1, &[2], 1);

        for _ in 0..90 {
            hold_sim.step();
        }
        assert!(
            hold_sim.units[0].hp < UnitKind::NyxLasher.stats().max_hp,
            "Valkyrie should still be able to damage a HoldPosition target"
        );
        assert_eq!(
            hold_sim.units[0].x,
            Fx::ZERO,
            "HoldPosition units must not move to retaliate"
        );
        assert_eq!(
            hold_sim.units[1].hp,
            UnitKind::Valkyrie.stats().max_hp,
            "HoldPosition units must not retaliate after being attacked"
        );
    }

    #[test]
    fn test_explicit_move_order_is_not_hijacked_by_nearby_enemy() {
        let mut sim = isolate_combat_sim();
        sim.units.push(Unit::new(
            1,
            0,
            UnitKind::Ranger,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        let mut enemy = Unit::new(
            2,
            1,
            UnitKind::NyxLasher,
            Fx::from_int(2),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        );
        enemy.order = Order::HoldPosition;
        sim.units.push(enemy);
        sim.intents.resize(sim.units.len(), empty_intent());

        sim.cmd_move(0, &[1], Fx::from_int(-12), Fx::ZERO);
        for _ in 0..90 {
            sim.step();
        }
        assert!(
            sim.units[0].x < Fx::from_int(-3),
            "Ranger with an explicit Move order should keep moving, got x={}",
            sim.units[0].x.to_f32()
        );
        assert_eq!(
            sim.units[1].hp,
            UnitKind::NyxLasher.stats().max_hp,
            "Move-ordered units should not stop to auto-attack a nearby enemy"
        );
        assert!(
            matches!(sim.units[0].order, Order::Move { .. }),
            "Move order should remain active while the destination is still ahead"
        );
    }

    #[test]
    fn test_enemy_ai_waits_one_minute_before_attacking() {
        let mut sim = Simulation::new(0, 2, 1337);
        for _ in 0..3599 {
            sim.step();
        }

        for u in &sim.units {
            if u.team == 1 && !u.kind.is_harvester() {
                assert!(
                    !matches!(
                        u.order,
                        Order::AttackMove { .. }
                            | Order::AttackTarget { .. }
                            | Order::AttackBuilding { .. }
                    ),
                    "Enemy unit {} should not have an attack order before 1 minute (tick {})",
                    u.id,
                    sim.tick
                );
            }
            if u.team == 0 {
                assert_eq!(
                    u.hp,
                    u.kind.stats().max_hp,
                    "Player unit {} should remain at full HP before 1 minute",
                    u.id
                );
            }
        }

        sim.step(); // tick == 3600
        let any_attacking = sim.units.iter().any(|u| {
            u.alive
                && u.team == 1
                && !u.kind.is_harvester()
                && matches!(u.order, Order::AttackMove { .. })
        });
        assert!(
            any_attacking,
            "Enemy combat units should receive AttackMove orders at 1 minute (tick 3600)"
        );
    }

    #[test]
    fn test_launch_enemy_attack_sends_combat_units_at_tick_zero() {
        let mut sim = Simulation::new(0, 2, 1337);
        assert_eq!(sim.tick, 0);

        for u in &sim.units {
            if u.team == 1 && !u.kind.is_harvester() {
                assert!(
                    !matches!(
                        u.order,
                        Order::AttackMove { .. }
                            | Order::AttackTarget { .. }
                            | Order::AttackBuilding { .. }
                    ),
                    "Enemy unit {} should be idle before a forced launch",
                    u.id
                );
            }
        }

        let ordered = sim.cmd_launch_enemy_attack();
        assert!(
            ordered > 0,
            "Forced launch should order living enemy combat units"
        );

        let mut player_sum_x = Fx::ZERO;
        let mut player_count = 0i32;
        for u in &sim.units {
            if u.alive && u.team == 0 {
                player_sum_x = player_sum_x.add(u.x);
                player_count += 1;
            }
        }
        assert!(player_count > 0);
        let player_com_x = player_sum_x.div(Fx::from_int(player_count));

        let mut combat_checked = 0u32;
        for u in &sim.units {
            if !(u.alive && u.team == 1 && !u.kind.is_harvester()) {
                continue;
            }
            combat_checked += 1;
            match u.order {
                Order::AttackMove { x, .. } => {
                    assert!(
                        x < u.x,
                        "Enemy unit {} AttackMove target x={} should be toward the player (unit x={}, player COM x={})",
                        u.id,
                        x.to_f32(),
                        u.x.to_f32(),
                        player_com_x.to_f32()
                    );
                    assert!(
                        x <= Fx::from_int(18),
                        "Forced launch should push past the eastern staging line, got target x={}",
                        x.to_f32()
                    );
                }
                other => panic!(
                    "Enemy combat unit {} should receive AttackMove at tick 0, got {:?}",
                    u.id, other
                ),
            }
        }
        assert_eq!(combat_checked, ordered);

        let start_x: Vec<(u32, Fx)> = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 1 && !u.kind.is_harvester())
            .map(|u| (u.id, u.x))
            .collect();
        for _ in 0..45 {
            sim.step();
        }
        let mut moved_toward_player = false;
        for (id, x0) in start_x {
            if let Some(u) = sim.units.iter().find(|u| u.id == id && u.alive) {
                if u.x < x0 {
                    moved_toward_player = true;
                    break;
                }
            }
        }
        assert!(
            moved_toward_player,
            "Enemy combat units should march toward the player base after a forced launch"
        );

        // A later click should be able to send another wave with remaining combat units.
        let relaunched = sim.cmd_launch_enemy_attack();
        assert!(
            relaunched > 0,
            "Launch Attack should remain usable after the first wave"
        );
        assert!(sim.units.iter().any(|u| {
            u.alive
                && u.team == 1
                && !u.kind.is_harvester()
                && matches!(u.order, Order::AttackMove { .. })
        }));
    }

    fn finish_latest_construction(sim: &mut Simulation, kind: BuildingKind) {
        let id = sim
            .buildings
            .iter()
            .filter(|b| b.alive && b.team == 0 && b.kind == kind)
            .map(|b| b.id)
            .max()
            .expect("constructed building");
        for _ in 0..2400 {
            if sim.buildings.iter().any(|b| b.id == id && b.is_complete()) {
                return;
            }
            sim.step();
        }
        panic!("construction of {:?} did not finish", kind);
    }

    fn player_building_id(sim: &Simulation, kind: BuildingKind) -> u32 {
        sim.buildings
            .iter()
            .find(|b| b.alive && b.team == 0 && b.kind == kind)
            .unwrap_or_else(|| panic!("missing player building {:?}", kind))
            .id
    }

    #[test]
    fn test_per_building_multi_unit_queue_and_completion_order() {
        let mut sim = Simulation::new(0, 2, 808);
        sim.economies[0].alloy = 800;
        sim.economies[0].flux = 200;
        let armory_id = player_building_id(&sim, BuildingKind::DropArmory);

        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id));
        assert!(sim.cmd_train_at(0, UnitKind::Aegis as u8, armory_id));
        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id));
        {
            let armory = sim.buildings.iter().find(|b| b.id == armory_id).unwrap();
            assert_eq!(armory.train_queue.len(), 3);
            assert_eq!(armory.train_queue[0], UnitKind::Ranger);
            assert_eq!(armory.train_queue[1], UnitKind::Aegis);
            assert_eq!(armory.train_queue[2], UnitKind::Ranger);
        }

        let rangers_before = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind == UnitKind::Ranger)
            .count();
        let aegis_before = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind == UnitKind::Aegis)
            .count();

        for _ in 0..UnitKind::Ranger.cost().train_ticks {
            sim.step();
        }
        let rangers_mid = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind == UnitKind::Ranger)
            .count();
        assert_eq!(
            rangers_mid,
            rangers_before + 1,
            "First queued Ranger should finish first"
        );
        {
            let armory = sim.buildings.iter().find(|b| b.id == armory_id).unwrap();
            assert_eq!(armory.train_queue.first().copied(), Some(UnitKind::Aegis));
        }

        for _ in 0..UnitKind::Aegis.cost().train_ticks {
            sim.step();
        }
        let aegis_after = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind == UnitKind::Aegis)
            .count();
        assert_eq!(
            aegis_after,
            aegis_before + 1,
            "Aegis should complete second"
        );
        {
            let armory = sim.buildings.iter().find(|b| b.id == armory_id).unwrap();
            assert_eq!(armory.train_queue.first().copied(), Some(UnitKind::Ranger));
        }
    }

    #[test]
    fn test_train_at_selected_building_and_shortest_queue_routing() {
        let mut sim = Simulation::new(0, 2, 809);
        sim.economies[0].alloy = 1200;
        sim.economies[0].flux = 400;
        sim.economies[0].resonance = 80;
        let first_armory = player_building_id(&sim, BuildingKind::DropArmory);
        assert!(sim.cmd_build(
            0,
            BuildingKind::DropArmory as u8,
            Fx::from_int(-40),
            Fx::from_int(18)
        ));
        finish_latest_construction(&mut sim, BuildingKind::DropArmory);
        let second_armory = sim
            .buildings
            .iter()
            .filter(|b| b.alive && b.team == 0 && b.kind == BuildingKind::DropArmory)
            .map(|b| b.id)
            .find(|id| *id != first_armory)
            .expect("second Drop Armory");

        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, second_armory));
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.id == first_armory)
                .unwrap()
                .train_queue
                .len(),
            0,
            "Selected-building train must not leak onto the other Armory"
        );
        assert_eq!(
            sim.buildings
                .iter()
                .find(|b| b.id == second_armory)
                .unwrap()
                .train_queue
                .len(),
            1
        );

        assert!(!sim.cmd_train_at(0, UnitKind::Valkyrie as u8, second_armory));
        assert!(!sim.cmd_train_at(0, UnitKind::ScavengerRig as u8, second_armory));

        assert!(sim.cmd_train(0, UnitKind::Ranger as u8));
        let first_len = sim
            .buildings
            .iter()
            .find(|b| b.id == first_armory)
            .unwrap()
            .train_queue
            .len();
        let second_len = sim
            .buildings
            .iter()
            .find(|b| b.id == second_armory)
            .unwrap()
            .train_queue
            .len();
        assert_eq!(first_len, 1, "Global train should pick the empty Armory");
        assert_eq!(second_len, 1);
    }

    #[test]
    fn test_cancel_train_refunds_and_advances_queue() {
        let mut sim = Simulation::new(0, 2, 810);
        sim.economies[0].alloy = 400;
        let armory_id = player_building_id(&sim, BuildingKind::DropArmory);
        let alloy_before = sim.economies[0].alloy;
        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id));
        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id));
        assert_eq!(sim.economies[0].alloy, alloy_before - 130);
        assert!(sim.cmd_cancel_train(0, armory_id, 0));
        assert_eq!(sim.economies[0].alloy, alloy_before - 65);
        let armory = sim.buildings.iter().find(|b| b.id == armory_id).unwrap();
        assert_eq!(armory.train_queue.len(), 1);
        assert_eq!(armory.train_ticks_left, 0);
    }

    #[test]
    fn test_build_extra_production_buildings() {
        let mut sim = Simulation::new(0, 2, 811);
        sim.economies[0].alloy = 800;
        sim.economies[0].flux = 400;
        sim.economies[0].resonance = 120;
        let before = sim
            .buildings
            .iter()
            .filter(|b| b.alive && b.team == 0 && b.kind == BuildingKind::DropArmory)
            .count();
        assert!(sim.cmd_build(
            0,
            BuildingKind::DropArmory as u8,
            Fx::from_int(-40),
            Fx::from_int(18)
        ));
        let unfinished = sim
            .buildings
            .iter()
            .find(|b| {
                b.alive
                    && b.team == 0
                    && b.kind == BuildingKind::DropArmory
                    && b.x == Fx::from_int(-40)
                    && b.y == Fx::from_int(18)
            })
            .expect("placed extra armory site");
        assert!(
            !unfinished.is_complete(),
            "new production buildings must start under construction"
        );
        assert!(
            unfinished.hp < unfinished.max_hp,
            "under-construction buildings start below max HP"
        );
        assert!(
            !sim.cmd_train_at(0, UnitKind::Aegis as u8, unfinished.id),
            "unfinished buildings cannot train"
        );
        finish_latest_construction(&mut sim, BuildingKind::DropArmory);
        let after = sim
            .buildings
            .iter()
            .filter(|b| b.alive && b.team == 0 && b.kind == BuildingKind::DropArmory)
            .count();
        assert_eq!(after, before + 1);
        assert!(!sim.cmd_build(
            0,
            BuildingKind::ChassisCompiler as u8,
            Fx::from_int(-40),
            Fx::from_int(-18)
        ));
        assert!(!sim.cmd_build(
            0,
            BuildingKind::CommandHQ as u8,
            Fx::from_int(-40),
            Fx::from_int(-18)
        ));
        assert!(!sim.cmd_build(0, BuildingKind::DropArmory as u8, Fx::ZERO, Fx::ZERO));

        let extra_id = sim
            .buildings
            .iter()
            .find(|b| {
                b.alive
                    && b.team == 0
                    && b.kind == BuildingKind::DropArmory
                    && b.y == Fx::from_int(18)
                    && b.x == Fx::from_int(-40)
            })
            .expect("placed extra armory")
            .id;
        assert!(sim.cmd_train_at(0, UnitKind::Aegis as u8, extra_id));
        assert!(sim.cmd_build(
            0,
            BuildingKind::StriderGantry as u8,
            Fx::from_int(-40),
            Fx::from_int(-18)
        ));
        finish_latest_construction(&mut sim, BuildingKind::StriderGantry);
        let gantry_id = sim
            .buildings
            .iter()
            .find(|b| {
                b.alive
                    && b.team == 0
                    && b.kind == BuildingKind::StriderGantry
                    && b.y == Fx::from_int(-18)
                    && b.x == Fx::from_int(-40)
            })
            .expect("placed extra gantry")
            .id;
        assert!(sim.cmd_train_at(0, UnitKind::Valkyrie as u8, gantry_id));
    }

    fn clear_units_and_occupancy(sim: &mut Simulation) {
        sim.units.clear();
        for node in &mut sim.resources {
            node.occupied_by = None;
        }
    }

    fn push_harvester(sim: &mut Simulation, id: u32, kind: UnitKind, x: Fx, y: Fx) {
        let z = crate::terrain::terrain_height(x, y);
        sim.units.push(Unit::new(id, 0, kind, x, y, z, 0));
    }

    fn west_node(sim: &Simulation, kind: crate::types::ResourceKind) -> u32 {
        sim.resources
            .iter()
            .find(|n| n.kind == kind && n.x.0 < 0 && n.amount > 0)
            .expect("west resource node")
            .id
    }

    fn assert_one_harvester_per_node(sim: &Simulation) {
        let mut seen = std::collections::BTreeSet::new();
        for u in &sim.units {
            if !u.alive || u.harvest_ticks == 0 {
                continue;
            }
            let nid = u
                .harvest_node_id
                .expect("an attached harvester must name its node");
            assert!(
                seen.insert(nid),
                "two harvesters attached to node {nid} at tick {}",
                sim.tick
            );
            let node = sim.resources.iter().find(|n| n.id == nid).unwrap();
            assert_eq!(
                node.occupied_by,
                Some(u.id),
                "node {nid} occupancy must match the attached harvester"
            );
        }
        for node in &sim.resources {
            let Some(uid) = node.occupied_by else {
                continue;
            };
            let holder = sim.units.iter().find(|u| u.id == uid);
            assert!(
                holder
                    .map(|u| u.alive && u.carry_amount == 0)
                    .unwrap_or(false),
                "node {} held by missing or departed harvester {uid}",
                node.id
            );
        }
    }

    #[test]
    fn test_second_harvester_redirects_to_free_node() {
        let mut sim = Simulation::new(0, 2, 11);
        clear_units_and_occupancy(&mut sim);
        let clicked = west_node(&sim, crate::types::ResourceKind::Alloy);
        push_harvester(
            &mut sim,
            21,
            UnitKind::ScavengerRig,
            Fx::from_int(-48),
            Fx::from_ratio(-20, 10),
        );
        push_harvester(
            &mut sim,
            20,
            UnitKind::ScavengerRig,
            Fx::from_int(-48),
            Fx::from_ratio(4, 10),
        );
        // Selection order is reversed; assignment still follows unit id.
        sim.cmd_gather(0, &[21, 20], clicked);

        let owner = sim
            .resources
            .iter()
            .find(|n| n.id == clicked)
            .unwrap()
            .occupied_by;
        assert_eq!(
            owner,
            Some(20),
            "lowest unit id should claim the clicked node"
        );
        let other = sim.units.iter().find(|u| u.id == 21).unwrap();
        match other.order {
            Order::Gather { node_id } => {
                assert_ne!(
                    node_id, clicked,
                    "second harvester should redirect to a free alloy node"
                );
                let node = sim.resources.iter().find(|n| n.id == node_id).unwrap();
                assert_eq!(node.kind, crate::types::ResourceKind::Alloy);
                assert_eq!(node.occupied_by, Some(21));
            }
            other_order => {
                panic!("redirected harvester should keep gathering, got {other_order:?}")
            }
        }

        let mut saw_first = false;
        let mut saw_second = false;
        for _ in 0..220 {
            sim.step();
            assert_one_harvester_per_node(&sim);
            if sim.units.iter().any(|u| u.id == 20 && u.harvest_ticks > 0) {
                saw_first = true;
            }
            if sim.units.iter().any(|u| u.id == 21 && u.harvest_ticks > 0) {
                saw_second = true;
            }
        }
        assert!(
            saw_first && saw_second,
            "both harvesters should attach to their own nodes"
        );
    }

    #[test]
    fn test_second_harvester_waits_then_takes_freed_node() {
        let mut sim = Simulation::new(0, 2, 13);
        clear_units_and_occupancy(&mut sim);
        let only = west_node(&sim, crate::types::ResourceKind::Alloy);
        for node in &mut sim.resources {
            if node.kind == crate::types::ResourceKind::Alloy && node.id != only {
                node.amount = 0;
            }
        }
        push_harvester(
            &mut sim,
            30,
            UnitKind::ScavengerRig,
            Fx::from_int(-48),
            Fx::from_ratio(-16, 10),
        );
        push_harvester(
            &mut sim,
            31,
            UnitKind::ScavengerRig,
            Fx::from_int(-48),
            Fx::from_ratio(2, 10),
        );
        sim.cmd_gather(0, &[30, 31], only);
        assert_eq!(
            sim.resources
                .iter()
                .find(|n| n.id == only)
                .unwrap()
                .occupied_by,
            Some(30)
        );
        let waiter = sim.units.iter().find(|u| u.id == 31).unwrap();
        assert!(matches!(waiter.order, Order::Gather { node_id } if node_id == only));
        assert_eq!(waiter.harvest_node_id, None);

        let node = sim.resources.iter().find(|n| n.id == only).unwrap().clone();
        let attach = crate::economy::attach_radius(UnitKind::ScavengerRig, &node);
        let mut occupant_attached = false;
        let mut settled = 0u32;
        for _ in 0..240 {
            sim.step();
            assert_one_harvester_per_node(&sim);
            let a = sim.units.iter().find(|u| u.id == 30).unwrap();
            let b = sim.units.iter().find(|u| u.id == 31).unwrap();
            if a.harvest_ticks > 0 {
                occupant_attached = true;
                assert_eq!(b.harvest_ticks, 0, "waiting harvester must not extract");
                settled += 1;
                if settled >= 40 {
                    break;
                }
            }
        }
        assert!(occupant_attached, "first harvester should attach");

        let b = sim.units.iter().find(|u| u.id == 31).unwrap();
        let dx = b.x.sub(node.x);
        let dy = b.y.sub(node.y);
        let queue_reach = attach.add(Fx::from_ratio(45, 100));
        assert!(
            Fx::within_dist(dx, dy, queue_reach),
            "queued harvester should wait at the node rim for an immediate handoff"
        );
        assert_eq!(b.harvest_ticks, 0, "queued harvester must not extract");
        assert!(
            UnitKind::ScavengerRig.can_stack(),
            "harvesters use the reusable stacking property"
        );

        sim.cmd_move(0, &[30], Fx::from_int(-40), Fx::ZERO);
        assert_eq!(
            sim.resources
                .iter()
                .find(|n| n.id == only)
                .unwrap()
                .occupied_by,
            None,
            "redirecting the occupant must free the node immediately"
        );

        let mut waiter_attached = false;
        for _ in 0..180 {
            sim.step();
            assert_one_harvester_per_node(&sim);
            if sim
                .units
                .iter()
                .any(|u| u.id == 31 && u.harvest_ticks > 0 && u.harvest_node_id == Some(only))
            {
                waiter_attached = true;
                break;
            }
        }
        assert!(
            waiter_attached,
            "waiter should attach after the occupant leaves"
        );
    }

    #[test]
    fn test_occupancy_releases_on_cargo_and_death() {
        let mut sim = Simulation::new(0, 2, 17);
        clear_units_and_occupancy(&mut sim);
        let only = west_node(&sim, crate::types::ResourceKind::Flux);
        for node in &mut sim.resources {
            if node.kind == crate::types::ResourceKind::Flux && node.id != only {
                node.amount = 0;
            }
        }
        let node = sim.resources.iter().find(|n| n.id == only).unwrap();
        let nx = node.x;
        let ny = node.y;
        push_harvester(
            &mut sim,
            40,
            UnitKind::ScavengerRig,
            nx.sub(Fx::from_int(3)),
            ny,
        );
        push_harvester(
            &mut sim,
            41,
            UnitKind::ScavengerRig,
            nx.sub(Fx::from_int(3)),
            ny.add(Fx::from_ratio(12, 10)),
        );
        sim.cmd_gather(0, &[40, 41], only);

        let mut released_for_cargo = false;
        for _ in 0..360 {
            sim.step();
            assert_one_harvester_per_node(&sim);
            let holder = sim.units.iter().find(|u| u.id == 40).unwrap();
            if holder.carry_amount > 0 {
                assert_ne!(
                    sim.resources
                        .iter()
                        .find(|n| n.id == only)
                        .unwrap()
                        .occupied_by,
                    Some(40),
                    "departing with cargo must release occupancy"
                );
                released_for_cargo = true;
                break;
            }
        }
        assert!(
            released_for_cargo,
            "first harvester should finish a cargo trip"
        );

        let mut waiter_took_slot = false;
        for _ in 0..180 {
            sim.step();
            assert_one_harvester_per_node(&sim);
            if sim
                .units
                .iter()
                .any(|u| u.id == 41 && u.harvest_ticks > 0 && u.harvest_node_id == Some(only))
            {
                waiter_took_slot = true;
                break;
            }
        }
        assert!(
            waiter_took_slot,
            "waiter should attach once the cargo carrier leaves"
        );

        // Kill the new occupant and confirm the slot opens for the survivor.
        if let Some(u) = sim.units.iter_mut().find(|u| u.id == 41) {
            u.alive = false;
            u.hp = Fx::ZERO;
        }
        sim.step();
        assert_ne!(
            sim.resources
                .iter()
                .find(|n| n.id == only)
                .unwrap()
                .occupied_by,
            Some(41),
            "a destroyed harvester must release occupancy"
        );
    }

    #[test]
    fn test_one_harvester_per_node_all_factions_and_resources() {
        let matchups = [(0u32, 2u32), (1, 0), (2, 1)];
        let kinds = [
            crate::types::ResourceKind::Alloy,
            crate::types::ResourceKind::Flux,
            crate::types::ResourceKind::Resonance,
        ];
        for (pf, ef) in matchups {
            for kind in kinds {
                let mut sim = Simulation::new(pf, ef, 19 + pf);
                clear_units_and_occupancy(&mut sim);
                let only = west_node(&sim, kind);
                for node in &mut sim.resources {
                    if node.kind == kind && node.id != only {
                        node.amount = 0;
                    }
                }
                let harvester = UnitKind::harvester_for(sim.player_faction);
                let node = sim.resources.iter().find(|n| n.id == only).unwrap();
                let nx = node.x;
                let ny = node.y;
                push_harvester(&mut sim, 50, harvester, nx.sub(Fx::from_int(3)), ny);
                push_harvester(
                    &mut sim,
                    51,
                    harvester,
                    nx.sub(Fx::from_int(3)),
                    ny.add(Fx::from_ratio(14, 10)),
                );
                sim.cmd_gather(0, &[51, 50], only);
                let mut attached = false;
                for _ in 0..200 {
                    sim.step();
                    assert_one_harvester_per_node(&sim);
                    let active = sim
                        .units
                        .iter()
                        .filter(|u| u.alive && u.harvest_ticks > 0)
                        .count();
                    assert!(
                        active <= 1,
                        "faction {pf:?} {kind:?} had {active} harvesters extracting at once"
                    );
                    if active == 1 {
                        attached = true;
                    }
                    let occupant_busy = sim.units.iter().any(|u| u.id == 50 && u.harvest_ticks > 0);
                    let waiter = sim.units.iter().find(|u| u.id == 51).unwrap();
                    if occupant_busy {
                        assert_eq!(
                            waiter.harvest_ticks, 0,
                            "queued harvester extracted while the node was occupied"
                        );
                    }
                }
                assert!(
                    attached,
                    "faction {pf:?} should attach one harvester to {kind:?}"
                );
            }
        }
    }

    #[test]
    fn test_gather_slot_assignment_is_deterministic() {
        let mut a = Simulation::new(0, 2, 23);
        let mut b = Simulation::new(0, 2, 23);
        clear_units_and_occupancy(&mut a);
        clear_units_and_occupancy(&mut b);
        let clicked = west_node(&a, crate::types::ResourceKind::Alloy);
        for sim in [&mut a, &mut b] {
            push_harvester(
                sim,
                60,
                UnitKind::ScavengerRig,
                Fx::from_int(-48),
                Fx::from_ratio(-10, 10),
            );
            push_harvester(
                sim,
                61,
                UnitKind::ScavengerRig,
                Fx::from_int(-48),
                Fx::from_ratio(10, 10),
            );
            sim.cmd_gather(0, &[61, 60], clicked);
        }
        for tick in 0..180 {
            a.step();
            b.step();
            assert_eq!(a.state_hash(), b.state_hash(), "diverged at tick {tick}");
            assert_one_harvester_per_node(&a);
        }
    }

    #[test]
    fn test_catalog_export_and_overlay_mod() {
        let mut cat = DataCatalog::default_catalog();
        assert_eq!(cat.units.len(), 13);
        assert_eq!(cat.buildings.len(), 9);
        assert_eq!(cat.abilities.len(), 9);
        let exported = cat.to_json();
        assert!(exported.contains("\"vanguard_ranger\""));
        assert!(exported.contains("\"Thruster Dash\""));

        let overlay = r#"{
            "units": [
                {"id": 0, "max_hp": 120, "damage": 14},
                {"id": 13, "name": "Orbital Sniper", "faction": 0, "max_hp": 65, "damage": 40, "range": 12.5}
            ]
        }"#;
        cat.apply_overlay_json(overlay)
            .expect("overlay should parse");
        assert_eq!(cat.unit(0).unwrap().stats.max_hp, Fx::from_int(120));
        assert_eq!(cat.unit(0).unwrap().stats.damage, Fx::from_int(14));
        assert_eq!(cat.unit(13).unwrap().name, "Orbital Sniper");
        assert_eq!(cat.unit(13).unwrap().stats.range, Fx::from_ratio(125, 10));
        assert!(
            cat.unit(UnitKind::ScavengerRig as u16)
                .unwrap()
                .stats
                .can_stack
        );
        assert!(
            cat.unit(UnitKind::FabricatorDrone as u16)
                .unwrap()
                .stats
                .can_stack
        );
        assert!(
            cat.unit(UnitKind::SporeForager as u16)
                .unwrap()
                .stats
                .can_stack
        );
        assert!(!cat.unit(UnitKind::Ranger as u16).unwrap().stats.can_stack);
        assert!(exported.contains("\"can_stack\":true"));
    }

    fn gather_target(sim: &Simulation, unit_id: u32) -> Option<u32> {
        sim.units
            .iter()
            .find(|u| u.id == unit_id)
            .and_then(|u| match u.order {
                Order::Gather { node_id } => Some(node_id),
                _ => None,
            })
    }

    fn count_gather_targets(sim: &Simulation, node_id: u32) -> usize {
        sim.units
            .iter()
            .filter(|u| {
                u.alive && matches!(u.order, Order::Gather { node_id: nid } if nid == node_id)
            })
            .count()
    }

    fn west_nodes_of_kind(sim: &Simulation, kind: crate::types::ResourceKind) -> Vec<u32> {
        sim.resources
            .iter()
            .filter(|n| {
                n.kind == kind
                    && n.amount > 0
                    && n.x.0 < Fx::from_int(-48).0
                    && n.x.0 > Fx::from_int(-58).0
            })
            .map(|n| n.id)
            .collect()
    }

    #[test]
    fn test_harvest_queue_two_targets_and_immediate_handoff() {
        let mut sim = Simulation::new(0, 2, 51);
        clear_units_and_occupancy(&mut sim);
        let only = west_node(&sim, crate::types::ResourceKind::Alloy);
        for node in &mut sim.resources {
            if node.kind == crate::types::ResourceKind::Alloy && node.id != only {
                node.amount = 0;
            }
        }
        let node = sim.resources.iter().find(|n| n.id == only).unwrap().clone();
        push_harvester(
            &mut sim,
            70,
            UnitKind::ScavengerRig,
            node.x.sub(Fx::from_int(3)),
            node.y,
        );
        push_harvester(
            &mut sim,
            71,
            UnitKind::ScavengerRig,
            node.x.sub(Fx::from_int(3)),
            node.y.add(Fx::from_ratio(8, 10)),
        );
        sim.cmd_gather(0, &[70, 71], only);
        assert_eq!(count_gather_targets(&sim, only), 2);
        assert_eq!(gather_target(&sim, 70), Some(only));
        assert_eq!(gather_target(&sim, 71), Some(only));

        let attach = crate::economy::attach_radius(UnitKind::ScavengerRig, &node);
        let mut waiter_ready = false;
        for _ in 0..240 {
            sim.step();
            assert_one_harvester_per_node(&sim);
            let miner = sim.units.iter().find(|u| u.id == 70).unwrap();
            let waiter = sim.units.iter().find(|u| u.id == 71).unwrap();
            if miner.harvest_ticks > 0 {
                assert_eq!(waiter.harvest_ticks, 0);
                if Fx::within_dist(
                    waiter.x.sub(node.x),
                    waiter.y.sub(node.y),
                    attach.add(Fx::from_ratio(45, 100)),
                ) {
                    waiter_ready = true;
                    break;
                }
            }
        }
        assert!(waiter_ready, "queued harvester should wait at the node rim");

        let mut released = false;
        for _ in 0..240 {
            sim.step();
            assert_one_harvester_per_node(&sim);
            if sim.units.iter().any(|u| u.id == 70 && u.carry_amount > 0) {
                released = true;
                break;
            }
        }
        assert!(released, "miner should finish a cargo cycle");

        let mut handoff_ticks = 0u32;
        let mut handed_off = false;
        for _ in 0..12 {
            sim.step();
            handoff_ticks += 1;
            assert_one_harvester_per_node(&sim);
            if sim
                .units
                .iter()
                .any(|u| u.id == 71 && u.harvest_ticks > 0 && u.harvest_node_id == Some(only))
            {
                handed_off = true;
                break;
            }
        }
        assert!(
            handed_off,
            "queued harvester should begin mining within {handoff_ticks} ticks of the occupant leaving"
        );
    }

    #[test]
    fn test_third_harvester_redirects_when_node_queue_is_full() {
        let mut sim = Simulation::new(0, 2, 53);
        clear_units_and_occupancy(&mut sim);
        let alloys = west_nodes_of_kind(&sim, crate::types::ResourceKind::Alloy);
        assert!(alloys.len() >= 2, "west base needs two alloy nodes");
        let first = alloys[0];
        let second = alloys[1];
        for node in &mut sim.resources {
            if node.kind == crate::types::ResourceKind::Alloy
                && node.id != first
                && node.id != second
            {
                node.amount = 0;
            }
        }
        let n0 = sim
            .resources
            .iter()
            .find(|n| n.id == first)
            .unwrap()
            .clone();
        push_harvester(
            &mut sim,
            80,
            UnitKind::ScavengerRig,
            n0.x.sub(Fx::from_int(3)),
            n0.y,
        );
        push_harvester(
            &mut sim,
            81,
            UnitKind::ScavengerRig,
            n0.x.sub(Fx::from_int(3)),
            n0.y.add(Fx::from_ratio(6, 10)),
        );
        push_harvester(
            &mut sim,
            82,
            UnitKind::ScavengerRig,
            n0.x.sub(Fx::from_int(3)),
            n0.y.sub(Fx::from_ratio(6, 10)),
        );
        sim.cmd_gather(0, &[82, 81, 80], first);
        assert_eq!(gather_target(&sim, 80), Some(first));
        assert_eq!(
            gather_target(&sim, 81),
            Some(second),
            "second harvester should take the free nearby node"
        );
        assert_eq!(
            gather_target(&sim, 82),
            Some(first),
            "third harvester should queue on the preferred node once every nearby node has a miner"
        );
        assert_eq!(count_gather_targets(&sim, first), 2);
        assert_eq!(count_gather_targets(&sim, second), 1);
        assert!(count_gather_targets(&sim, first) <= 2);
        assert!(count_gather_targets(&sim, second) <= 2);
    }

    #[test]
    fn test_timed_bounce_to_unmined_nearby_node() {
        let mut sim = Simulation::new(0, 2, 57);
        clear_units_and_occupancy(&mut sim);
        let alloys = west_nodes_of_kind(&sim, crate::types::ResourceKind::Alloy);
        assert!(alloys.len() >= 2);
        let node_a = alloys[0];
        let node_b = alloys[1];
        for node in &mut sim.resources {
            if node.kind == crate::types::ResourceKind::Alloy
                && node.id != node_a
                && node.id != node_b
            {
                node.amount = 0;
            }
        }
        let a = sim
            .resources
            .iter()
            .find(|n| n.id == node_a)
            .unwrap()
            .clone();
        let b = sim
            .resources
            .iter()
            .find(|n| n.id == node_b)
            .unwrap()
            .clone();
        push_harvester(
            &mut sim,
            90,
            UnitKind::ScavengerRig,
            a.x.sub(Fx::from_int(3)),
            a.y,
        );
        push_harvester(
            &mut sim,
            91,
            UnitKind::ScavengerRig,
            b.x.sub(Fx::from_int(3)),
            b.y,
        );
        push_harvester(
            &mut sim,
            92,
            UnitKind::ScavengerRig,
            a.x.sub(Fx::from_int(3)),
            a.y.add(Fx::from_ratio(7, 10)),
        );
        sim.cmd_gather(0, &[90], node_a);
        sim.cmd_gather(0, &[91], node_b);
        sim.cmd_gather(0, &[92], node_a);
        assert_eq!(gather_target(&sim, 92), Some(node_a));
        assert_eq!(count_gather_targets(&sim, node_a), 2);
        assert_eq!(count_gather_targets(&sim, node_b), 1);

        sim.cmd_move(0, &[91], Fx::from_int(-40), Fx::ZERO);
        assert_eq!(
            gather_target(&sim, 92),
            Some(node_a),
            "waiter should keep its node until the bounce cadence fires"
        );

        let mut bounced = false;
        let mut saw_hold = false;
        for _ in 0..(crate::economy::HARVEST_BOUNCE_INTERVAL_TICKS + 4) {
            let before = gather_target(&sim, 92);
            sim.step();
            assert_one_harvester_per_node(&sim);
            let after = gather_target(&sim, 92);
            if before == Some(node_a) && after == Some(node_a) {
                saw_hold = true;
            }
            if after == Some(node_b) {
                bounced = true;
                break;
            }
        }
        assert!(saw_hold, "bounce must not retarget on every tick");
        assert!(
            bounced,
            "queued harvester should bounce to the freed nearby node within the bounce interval"
        );
        assert_eq!(count_gather_targets(&sim, node_b), 1);
    }

    #[test]
    fn test_harvesters_spread_across_arc_with_two_per_node() {
        let mut sim = Simulation::new(0, 2, 59);
        clear_units_and_occupancy(&mut sim);
        let alloys = west_nodes_of_kind(&sim, crate::types::ResourceKind::Alloy);
        assert_eq!(alloys.len(), 4, "main base keeps a 4-node alloy crescent");
        let clicked = alloys[0];
        for i in 0..8u32 {
            push_harvester(
                &mut sim,
                100 + i,
                UnitKind::ScavengerRig,
                Fx::from_int(-48),
                Fx::from_ratio((i as i32) - 4, 2),
            );
        }
        let ids: Vec<u32> = (100..108).collect();
        sim.cmd_gather(0, &ids, clicked);
        for nid in &alloys {
            let n = count_gather_targets(&sim, *nid);
            assert!(
                n <= 2,
                "node {nid} has {n} targeting harvesters; cap is 2 while nodes remain"
            );
        }
        let assigned: usize = alloys
            .iter()
            .map(|nid| count_gather_targets(&sim, *nid))
            .sum();
        assert_eq!(
            assigned, 8,
            "every harvester should target a west alloy node"
        );
        let used = alloys
            .iter()
            .filter(|nid| count_gather_targets(&sim, **nid) > 0)
            .count();
        assert_eq!(used, 4, "harvesters should fan out across the alloy arc");
    }

    #[test]
    fn test_can_stack_property_allows_overlap_and_preserves_separation() {
        assert!(UnitKind::ScavengerRig.stats().can_stack);
        assert!(UnitKind::FabricatorDrone.stats().can_stack);
        assert!(UnitKind::SporeForager.stats().can_stack);
        assert!(!UnitKind::Ranger.stats().can_stack);
        assert!(!UnitKind::NyxLasher.stats().can_stack);

        let mut stacked = isolate_combat_sim();
        stacked.units.push(Unit::new(
            1,
            0,
            UnitKind::ScavengerRig,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        stacked.units.push(Unit::new(
            2,
            0,
            UnitKind::ScavengerRig,
            Fx::from_ratio(4, 100),
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        stacked.intents.resize(stacked.units.len(), empty_intent());
        for _ in 0..20 {
            stacked.step();
        }
        let h0 = stacked.units.iter().find(|u| u.id == 1).unwrap();
        let h1 = stacked.units.iter().find(|u| u.id == 2).unwrap();
        let stacked_sep = Fx::len(h0.x.sub(h1.x), h0.y.sub(h1.y));
        let hull = UnitKind::ScavengerRig
            .stats()
            .radius
            .add(UnitKind::ScavengerRig.stats().radius);
        assert!(
            stacked_sep < hull.sub(Fx::from_ratio(20, 100)),
            "stackable harvesters should be allowed to overlap, sep={:?}",
            stacked_sep.to_f32()
        );

        let mut separated = isolate_combat_sim();
        separated.units.push(Unit::new(
            1,
            0,
            UnitKind::Ranger,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        separated.units.push(Unit::new(
            2,
            0,
            UnitKind::Ranger,
            Fx::from_ratio(4, 100),
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        separated
            .intents
            .resize(separated.units.len(), empty_intent());
        for _ in 0..30 {
            separated.step();
        }
        let r0 = separated.units.iter().find(|u| u.id == 1).unwrap();
        let r1 = separated.units.iter().find(|u| u.id == 2).unwrap();
        let ranger_sep = Fx::len(r0.x.sub(r1.x), r0.y.sub(r1.y));
        let ranger_hull = UnitKind::Ranger
            .stats()
            .radius
            .add(UnitKind::Ranger.stats().radius)
            .sub(Fx::from_ratio(6, 100));
        assert!(
            ranger_sep >= ranger_hull,
            "non-stacking units must still separate, sep={:?}",
            ranger_sep.to_f32()
        );

        let mut mixed = isolate_combat_sim();
        mixed.units.push(Unit::new(
            1,
            0,
            UnitKind::ScavengerRig,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        mixed.units.push(Unit::new(
            2,
            0,
            UnitKind::Ranger,
            Fx::from_ratio(4, 100),
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        mixed.intents.resize(mixed.units.len(), empty_intent());
        for _ in 0..30 {
            mixed.step();
        }
        let mh = mixed.units.iter().find(|u| u.id == 1).unwrap();
        let mr = mixed.units.iter().find(|u| u.id == 2).unwrap();
        let mixed_sep = Fx::len(mh.x.sub(mr.x), mh.y.sub(mr.y));
        let mixed_hull = UnitKind::ScavengerRig
            .stats()
            .radius
            .add(UnitKind::Ranger.stats().radius)
            .sub(Fx::from_ratio(6, 100));
        assert!(
            mixed_sep >= mixed_hull,
            "stackable units still separate from non-stacking units"
        );

        let mut solid = isolate_combat_sim();
        let node_r = Fx::from_ratio(78, 100);
        solid.resources.push(crate::types::ResourceNode {
            id: 1,
            kind: crate::types::ResourceKind::Alloy,
            x: Fx::ZERO,
            y: Fx::ZERO,
            z: Fx::ZERO,
            radius: node_r,
            amount: 100,
            max_amount: 100,
            claimed_by_building: None,
            occupied_by: None,
        });
        solid.units.push(Unit::new(
            3,
            0,
            UnitKind::ScavengerRig,
            Fx::from_ratio(10, 100),
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        solid.intents.resize(solid.units.len(), empty_intent());
        for _ in 0..12 {
            solid.step();
        }
        let hu = solid.units.iter().find(|u| u.id == 3).unwrap();
        let clear = node_r
            .add(UnitKind::ScavengerRig.stats().radius)
            .sub(Fx::from_ratio(4, 100));
        assert!(
            !Fx::within_dist(hu.x, hu.y, clear),
            "stackable harvesters must still collide with resource nodes"
        );
    }

    #[test]
    fn test_composable_effect_execution() {
        let mut sim = Simulation::new(0, 2, 77);
        let eff_json = r#"{
            "type": "Composite",
            "effects": [
                {"type": "CreateZone", "kind": "BioBloom", "radius": 3.5, "duration_ticks": 120, "clamp_range": 0},
                {"type": "SpawnUnit", "unit_def_id": 6, "count": 2, "cap_per_team": 10}
            ]
        }"#;
        let parsed = json::parse_json(eff_json).unwrap();
        let eff = effects::EffectDef::from_json(&parsed).unwrap();
        let before_units = sim.units.len();
        let before_zones = sim.zones.len();
        sim.execute_effect_def(&eff, 0, Fx::ZERO, Fx::ZERO);
        assert_eq!(sim.zones.len(), before_zones + 1);
        assert_eq!(sim.units.len(), before_units + 2);
    }

    #[test]
    fn test_map_json_roundtrip_and_flow_field_routing() {
        let map = MapData::sector_09();
        let serialized = map.to_json();
        let loaded = MapData::from_json(&serialized).expect("map json roundtrip");
        assert_eq!(loaded.width, map.width);
        assert_eq!(loaded.height, map.height);
        assert_eq!(loaded.regions.len(), map.regions.len());

        // Dynamic building wall test: pathfinder routes around stamped obstacle.
        let mut m = MapData::sector_09();
        m.stamp_building(Fx::from_int(0), Fx::from_int(0), Fx::from_int(4), true);
        let mut pf = FlowFieldCache::new();
        let (dx, dy) = pf.flow_direction(
            &m,
            Fx::from_int(-8),
            Fx::from_int(0),
            Fx::from_int(8),
            Fx::from_int(0),
        );
        assert!(
            dx.0 != 0 || dy.0 != 0,
            "flow field should return a valid detour direction"
        );
        assert_eq!(pf.cached_count(), 1);
    }

    #[test]
    fn test_fog_of_war_and_cliff_los() {
        let mut sim = Simulation::new(0, 2, 19);
        sim.fog_enabled = true;
        sim.viewer_team = 0;
        sim.step();
        // Team 0 sees its own West HQ plateau.
        assert!(sim
            .fog
            .is_visible_to(0, &sim.map, Fx::from_int(-46), Fx::ZERO));
        // Team 0 cannot see across the whole map to East HQ at (+46, 0).
        assert!(!sim
            .fog
            .is_visible_to(0, &sim.map, Fx::from_int(46), Fx::ZERO));
    }

    #[test]
    fn test_trigger_engine_and_script_vm_fuel_limit() {
        let mut sim = Simulation::new(0, 2, 42);
        let trig_json = r#"{
            "triggers": [{
                "id": 1,
                "name": "Wave 1",
                "repeat": false,
                "event": {"type": "OnTickInterval", "ticks": 5},
                "conditions": [{"type": "TickAtLeast", "tick": 5}],
                "actions": [
                    {"type": "ModifyResource", "team": 0, "kind": 0, "delta": 250},
                    {"type": "DisplayBanner", "text": "Reinforcements Arrived"},
                    {"type": "SpawnUnit", "team": 0, "unit_def_id": 0, "x": -30, "y": 0, "count": 2}
                ]
            }]
        }"#;
        sim.triggers = TriggerEngine::from_json(trig_json).unwrap();
        let start_alloy = sim.economies[0].alloy;
        let start_units = sim.units.len();
        for _ in 0..6 {
            sim.step();
        }
        assert!(sim.economies[0].alloy >= start_alloy + 250);
        assert_eq!(sim.units.len(), start_units + 2);
        assert_eq!(sim.banner_text, "Reinforcements Arrived");

        // Script VM infinite loop MUST halt safely on fuel budget.
        let mut vm = ScriptVm::new();
        vm.max_fuel = 100;
        vm.load_source("while 1 == 1 { set_var(0, get_var(0) + 1); }")
            .unwrap();
        let _ = vm.run_tick(
            1,
            &sim.map,
            &mut sim.units,
            &mut sim.economies,
            &mut sim.next_unit_id,
        );
        assert!(vm.halted_by_fuel);
        assert_eq!(vm.last_fuel_used, 100);
    }

    #[test]
    fn test_command_log_replay_and_n_team_diplomacy() {
        let mut a = Simulation::new(0, 2, 99);
        let unit_id = a.units.iter().find(|u| u.team == 0).unwrap().id;
        a.cmd_move(0, &[unit_id], Fx::from_int(-36), Fx::from_int(6));
        for _ in 0..30 {
            a.step();
        }
        let replay_json = a.command_log.to_json();
        let log = CommandLog::from_json(&replay_json).expect("replay should parse");
        let mut b = Simulation::new(
            log.player_faction as u32,
            log.enemy_faction as u32,
            log.seed,
        );
        for tc in log.commands {
            b.queue_command(tc.tick, tc.team, tc.cmd);
        }
        for _ in 0..30 {
            b.step();
        }
        assert_eq!(
            a.state_hash(),
            b.state_hash(),
            "replay must match state hash"
        );

        // N-team diplomacy (teams 0, 1, 2)
        assert!(a.is_enemy(0, 1));
        assert!(a.is_enemy(0, 2));
        a.set_alliance(0, 2, true);
        assert!(a.is_allied(0, 2));
        assert!(!a.is_enemy(0, 2));
        assert!(a.is_enemy(1, 2));
    }

    #[test]
    fn test_worker_construction_and_hp_ramp() {
        let mut sim = Simulation::new(0, 2, 901);
        sim.economies[0].alloy = 800;
        sim.economies[0].flux = 400;
        let worker_id = sim
            .units
            .iter()
            .find(|u| u.alive && u.team == 0 && u.kind.is_harvester())
            .unwrap()
            .id;
        assert!(sim.cmd_build_with_workers(
            0,
            BuildingKind::DropArmory as u8,
            Fx::from_int(-40),
            Fx::from_int(18),
            &[worker_id]
        ));
        let site = sim
            .buildings
            .iter()
            .find(|b| b.team == 0 && b.kind == BuildingKind::DropArmory && !b.is_complete())
            .cloned()
            .expect("construction site");
        assert_eq!(site.builder_id, Some(worker_id));
        let start_hp = site.max_hp.mul(Fx::from_ratio(CONSTRUCT_START_HP_PCT, 100));
        assert_eq!(site.hp, start_hp);
        assert!(matches!(
            sim.units.iter().find(|u| u.id == worker_id).unwrap().order,
            Order::Build { building_id } if building_id == site.id
        ));

        let mut saw_ramp = false;
        let mut finished = false;
        for _ in 0..2400 {
            sim.step();
            let b = sim.buildings.iter().find(|b| b.id == site.id).unwrap();
            if !b.is_complete() && b.hp > start_hp && b.hp < b.max_hp {
                saw_ramp = true;
            }
            if b.is_complete() {
                finished = true;
                assert_eq!(b.hp, b.max_hp);
                break;
            }
        }
        assert!(saw_ramp, "construction HP should ramp between 10% and 100%");
        assert!(finished, "worker should finish the Drop Armory");
        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, site.id));
    }

    #[test]
    fn test_cancel_construction_refunds_and_releases_worker() {
        let mut sim = Simulation::new(0, 2, 902);
        sim.economies[0].alloy = 400;
        sim.economies[0].flux = 80;
        let alloy_before = sim.economies[0].alloy;
        let flux_before = sim.economies[0].flux;
        assert!(sim.cmd_build(
            0,
            BuildingKind::DropArmory as u8,
            Fx::from_int(-40),
            Fx::from_int(18)
        ));
        let site_id = sim
            .buildings
            .iter()
            .find(|b| b.team == 0 && b.kind == BuildingKind::DropArmory && !b.is_complete())
            .unwrap()
            .id;
        let builder = sim
            .buildings
            .iter()
            .find(|b| b.id == site_id)
            .unwrap()
            .builder_id
            .unwrap();
        assert_eq!(sim.economies[0].alloy, alloy_before - 150);
        assert!(sim.cmd_cancel_build(0, site_id));
        assert!(
            !sim.buildings.iter().any(|b| b.id == site_id && b.alive),
            "canceled site must be removed"
        );
        assert_eq!(sim.economies[0].alloy, alloy_before - 150 + 112);
        assert_eq!(sim.economies[0].flux, flux_before - 40 + 30);
        let worker = sim.units.iter().find(|u| u.id == builder).unwrap();
        assert!(
            !matches!(worker.order, Order::Build { .. }),
            "cancel must release the builder"
        );
    }

    #[test]
    fn test_shift_command_queue_advances_in_order() {
        let mut sim = Simulation::new(0, 2, 903);
        sim.units.clear();
        sim.obstacles.clear();
        sim.buildings.clear();
        sim.units.push(Unit::new(
            1,
            0,
            UnitKind::Ranger,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        sim.cmd_move(0, &[1], Fx::from_int(4), Fx::ZERO);
        sim.cmd_move_queued(0, &[1], Fx::from_int(4), Fx::from_int(4), true);
        sim.cmd_attack_move_queued(0, &[1], Fx::from_int(-3), Fx::from_int(4), true);
        {
            let u = &sim.units[0];
            assert!(
                matches!(u.order, Order::Move { x, y } if x == Fx::from_int(4) && y == Fx::ZERO)
            );
            assert_eq!(u.order_queue.len(), 2);
        }

        let mut reached_second = false;
        for _ in 0..240 {
            sim.step();
            let u = &sim.units[0];
            if matches!(u.order, Order::Move { x, y } if x == Fx::from_int(4) && y == Fx::from_int(4))
            {
                reached_second = true;
                break;
            }
        }
        assert!(
            reached_second,
            "unit should advance to the second queued waypoint"
        );

        sim.cmd_move(0, &[1], Fx::from_int(-2), Fx::ZERO);
        assert!(
            sim.units[0].order_queue.is_empty(),
            "an unshifted order must clear the queue"
        );
    }

    #[test]
    fn test_building_rally_and_harvester_resource_rally() {
        let mut sim = Simulation::new(0, 2, 904);
        sim.economies[0].alloy = 400;
        let hq_id = player_building_id(&sim, BuildingKind::CommandHQ);
        let armory_id = player_building_id(&sim, BuildingKind::DropArmory);
        assert!(sim.cmd_set_rally(0, armory_id, Fx::from_int(-30), Fx::from_int(6), 0));
        {
            let armory = sim.buildings.iter().find(|b| b.id == armory_id).unwrap();
            assert!(armory.rally_set);
            assert_eq!(armory.rally_x, Fx::from_int(-30));
            assert_eq!(armory.rally_y, Fx::from_int(6));
        }
        let ranger_ids_before: Vec<u32> = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind == UnitKind::Ranger)
            .map(|u| u.id)
            .collect();
        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id));
        for _ in 0..UnitKind::Ranger.cost().train_ticks {
            sim.step();
        }
        let trained_id = sim
            .units
            .iter()
            .find(|u| {
                u.alive
                    && u.team == 0
                    && u.kind == UnitKind::Ranger
                    && !ranger_ids_before.contains(&u.id)
            })
            .expect("trained ranger")
            .id;
        wait_until_unit_emerged(&mut sim, trained_id);
        let trained = sim.units.iter().find(|u| u.id == trained_id).unwrap();
        assert!(
            matches!(trained.order, Order::Move { x, y } if x == Fx::from_int(-30) && y == Fx::from_int(6)),
            "newly trained combat unit should follow the building rally, got {:?}",
            trained.order
        );

        let node_id = west_node(&sim, crate::types::ResourceKind::Alloy);
        let node = sim.resources.iter().find(|n| n.id == node_id).unwrap();
        let nx = node.x;
        let ny = node.y;
        assert!(sim.cmd_set_rally(0, hq_id, nx, ny, node_id));
        let harvesters_before: Vec<u32> = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind.is_harvester())
            .map(|u| u.id)
            .collect();
        assert!(sim.cmd_train_at(0, UnitKind::ScavengerRig as u8, hq_id));
        for _ in 0..UnitKind::ScavengerRig.cost().train_ticks {
            sim.step();
        }
        let new_harvester_id = sim
            .units
            .iter()
            .find(|u| {
                u.alive
                    && u.team == 0
                    && u.kind.is_harvester()
                    && !harvesters_before.contains(&u.id)
            })
            .expect("trained harvester")
            .id;
        wait_until_unit_emerged(&mut sim, new_harvester_id);
        let new_harvester = sim.units.iter().find(|u| u.id == new_harvester_id).unwrap();
        match new_harvester.order {
            Order::Gather { node_id: nid } => {
                let assigned = sim.resources.iter().find(|n| n.id == nid).unwrap();
                assert_eq!(
                    assigned.kind,
                    crate::types::ResourceKind::Alloy,
                    "harvester rallied onto an alloy node should gather alloy"
                );
            }
            other => panic!("rallied harvester should gather, got {other:?}"),
        }
    }

    fn wait_until_unit_emerged(sim: &mut Simulation, unit_id: u32) {
        for _ in 0..crate::economy::BUILDING_EXIT_TIMEOUT_TICKS + 8 {
            let done = sim
                .units
                .iter()
                .find(|u| u.id == unit_id)
                .map(|u| u.alive && !u.is_exiting_building())
                .unwrap_or(false);
            if done {
                return;
            }
            sim.step();
        }
        panic!("unit {unit_id} did not finish emerging from its production building");
    }

    #[test]
    fn test_valkyrie_walks_out_of_strider_gantry() {
        let mut sim = Simulation::new(0, 2, 1201);
        sim.economies[0].alloy = 800;
        sim.economies[0].flux = 400;
        sim.economies[0].resonance = 120;
        let gantry_id = player_building_id(&sim, BuildingKind::StriderGantry);
        let gantry = sim.buildings.iter().find(|b| b.id == gantry_id).unwrap();
        let gx = gantry.x;
        let gy = gantry.y;
        let gr = gantry.radius;
        let before: Vec<u32> = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind == UnitKind::Valkyrie)
            .map(|u| u.id)
            .collect();
        assert!(sim.cmd_train_at(0, UnitKind::Valkyrie as u8, gantry_id));
        for _ in 0..UnitKind::Valkyrie.cost().train_ticks {
            sim.step();
        }
        let valk = sim
            .units
            .iter()
            .find(|u| {
                u.alive && u.team == 0 && u.kind == UnitKind::Valkyrie && !before.contains(&u.id)
            })
            .expect("trained valkyrie");
        let valk_id = valk.id;
        assert_eq!(valk.exiting_building_id, Some(gantry_id));
        assert!(
            Fx::within_dist(valk.x.sub(gx), valk.y.sub(gy), gr),
            "Valkyrie should spawn inside the Strider Gantry bay, dist from gantry too large"
        );
        assert!(
            valk.x > gx,
            "west-team Valkyrie should spawn toward the +X gantry exit"
        );
        assert_eq!(valk.facing, 0);

        let mut last_dist = Fx::len(valk.x.sub(gx), valk.y.sub(gy));
        let mut walked_out = false;
        for _ in 0..crate::economy::BUILDING_EXIT_TIMEOUT_TICKS {
            sim.step();
            let u = sim.units.iter().find(|u| u.id == valk_id).unwrap();
            assert!(u.alive, "emerging Valkyrie must not die or despawn");
            let dist = Fx::len(u.x.sub(gx), u.y.sub(gy));
            if u.is_exiting_building() {
                assert!(
                    dist.0 + 8 >= last_dist.0,
                    "Valkyrie should walk outward while exiting, dist {} -> {}",
                    last_dist.to_f32(),
                    dist.to_f32()
                );
            }
            last_dist = dist;
            if !u.is_exiting_building() {
                walked_out = true;
                assert!(
                    !Fx::within_dist(
                        u.x.sub(gx),
                        u.y.sub(gy),
                        gr.add(UnitKind::Valkyrie.stats().radius)
                            .sub(Fx::from_ratio(8, 100))
                    ),
                    "Valkyrie should finish outside the gantry collision ring"
                );
                break;
            }
        }
        assert!(walked_out, "Valkyrie never cleared the Strider Gantry");
    }

    #[test]
    fn test_axiom_harvester_drives_out_of_hq_ramp_and_gathers() {
        let mut sim = Simulation::new(1, 0, 1202);
        sim.economies[0].alloy = 400;
        let hq_id = player_building_id(&sim, BuildingKind::CommandHQ);
        let hq = sim.buildings.iter().find(|b| b.id == hq_id).unwrap();
        let hx = hq.x;
        let hy = hq.y;
        let hr = hq.radius;
        let before: Vec<u32> = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind == UnitKind::FabricatorDrone)
            .map(|u| u.id)
            .collect();
        assert!(sim.cmd_train_at(0, UnitKind::FabricatorDrone as u8, hq_id));
        for _ in 0..UnitKind::FabricatorDrone.cost().train_ticks {
            sim.step();
        }
        let drone = sim
            .units
            .iter()
            .find(|u| {
                u.alive
                    && u.team == 0
                    && u.kind == UnitKind::FabricatorDrone
                    && !before.contains(&u.id)
            })
            .expect("trained fabricator");
        let drone_id = drone.id;
        assert_eq!(drone.exiting_building_id, Some(hq_id));
        assert!(
            Fx::within_dist(drone.x.sub(hx), drone.y.sub(hy), hr),
            "Axiom harvester should spawn on the Consensus Spire ramp"
        );
        assert!(
            drone.x > hx,
            "west-team Axiom harvester should spawn toward the +X HQ ramp"
        );

        wait_until_unit_emerged(&mut sim, drone_id);
        let drone = sim.units.iter().find(|u| u.id == drone_id).unwrap();
        assert!(
            !Fx::within_dist(
                drone.x.sub(hx),
                drone.y.sub(hy),
                hr.add(UnitKind::FabricatorDrone.stats().radius)
                    .sub(Fx::from_ratio(8, 100))
            ),
            "Axiom harvester should drive clear of the HQ ramp"
        );
        match drone.order {
            Order::Gather { node_id } => {
                let node = sim.resources.iter().find(|n| n.id == node_id).unwrap();
                assert!(
                    node.amount > 0,
                    "auto-gather should pick a live resource node"
                );
            }
            other => panic!(
                "Axiom harvester should gather after emerging from the HQ ramp, got {other:?}"
            ),
        }
    }

    #[test]
    fn test_rally_orders_apply_after_building_exit() {
        let mut sim = Simulation::new(0, 2, 1203);
        sim.economies[0].alloy = 400;
        let armory_id = player_building_id(&sim, BuildingKind::DropArmory);
        assert!(sim.cmd_set_rally(0, armory_id, Fx::from_int(-28), Fx::from_int(4), 0));
        let before: Vec<u32> = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 0 && u.kind == UnitKind::Ranger)
            .map(|u| u.id)
            .collect();
        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id));
        for _ in 0..UnitKind::Ranger.cost().train_ticks {
            sim.step();
        }
        let ranger_id = sim
            .units
            .iter()
            .find(|u| {
                u.alive && u.team == 0 && u.kind == UnitKind::Ranger && !before.contains(&u.id)
            })
            .expect("trained ranger")
            .id;
        {
            let ranger = sim.units.iter().find(|u| u.id == ranger_id).unwrap();
            assert!(ranger.is_exiting_building());
            assert!(
                matches!(ranger.order, Order::Move { x, y } if x == ranger.exit_target_x && y == ranger.exit_target_y),
                "while emerging, the unit should walk the bay exit first"
            );
        }
        wait_until_unit_emerged(&mut sim, ranger_id);
        let ranger = sim.units.iter().find(|u| u.id == ranger_id).unwrap();
        assert!(
            matches!(ranger.order, Order::Move { x, y } if x == Fx::from_int(-28) && y == Fx::from_int(4)),
            "rally Move should apply after the unit emerges, got {:?}",
            ranger.order
        );

        sim.cmd_attack_move(0, &[ranger_id], Fx::from_int(-20), Fx::from_int(2));
        assert!(matches!(
            sim.units.iter().find(|u| u.id == ranger_id).unwrap().order,
            Order::AttackMove { .. }
        ));
    }

    #[test]
    fn test_supply_enforcement_and_release() {
        let mut sim = Simulation::new(0, 2, 905);
        // This supply scenario runs well past the 1-minute AI attack timer.
        // Keep enemy waves from interrupting the construction half of the test.
        sim.tuning.ai_aggressiveness = Fx::ZERO;
        assert_eq!(sim.supply_cap(0), 36, "HQ 20 + T1/T2 8 + T3 8");
        let start_used = sim.supply_used(0);
        assert!(start_used > 0);
        assert!(start_used <= sim.supply_cap(0));

        sim.economies[0].alloy = 4000;
        sim.economies[0].flux = 2000;
        sim.economies[0].resonance = 800;
        let armory_id = player_building_id(&sim, BuildingKind::DropArmory);

        // Fill remaining supply with 1-supply Rangers.
        let mut guard = 0;
        while sim.supply_used(0) < sim.supply_cap(0) && guard < 40 {
            if !sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id) {
                // Queue may be full; finish a unit and keep going.
                for _ in 0..UnitKind::Ranger.cost().train_ticks {
                    sim.step();
                }
            }
            guard += 1;
        }
        assert_eq!(sim.supply_used(0), sim.supply_cap(0));
        assert!(
            !sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id),
            "training must fail when supply is full"
        );

        // Drain the armory queue so a later train is not blocked by TRAIN_QUEUE_CAP.
        for _ in 0..UnitKind::Ranger.cost().train_ticks * (TRAIN_QUEUE_CAP as u16 + 1) {
            sim.step();
        }
        assert_eq!(sim.supply_used(0), sim.supply_cap(0));

        let victim = sim
            .units
            .iter()
            .find(|u| u.alive && u.team == 0 && u.kind == UnitKind::Ranger)
            .unwrap()
            .id;
        if let Some(u) = sim.units.iter_mut().find(|u| u.id == victim) {
            u.alive = false;
            u.hp = Fx::ZERO;
        }
        assert!(
            sim.supply_used(0) < sim.supply_cap(0),
            "unit death must free supply"
        );
        assert!(sim.cmd_train_at(0, UnitKind::Ranger as u8, armory_id));
        let used_after_queue = sim.supply_used(0);
        assert!(sim.cmd_cancel_train(0, armory_id, 0));
        assert_eq!(
            sim.supply_used(0),
            used_after_queue - UnitKind::Ranger.supply_cost(),
            "canceling a queued unit must release reserved supply"
        );

        // Completing an extra production building raises the cap.
        let cap_before = sim.supply_cap(0);
        assert!(sim.cmd_build(
            0,
            BuildingKind::DropArmory as u8,
            Fx::from_int(-40),
            Fx::from_int(18)
        ));
        assert_eq!(
            sim.supply_cap(0),
            cap_before,
            "unfinished buildings must not grant supply"
        );
        finish_latest_construction(&mut sim, BuildingKind::DropArmory);
        assert_eq!(sim.supply_cap(0), cap_before + 8);
    }

    fn isolate_path_sim() -> Simulation {
        let mut sim = Simulation::new(0, 2, 17);
        sim.units.clear();
        sim.buildings.clear();
        sim.obstacles.clear();
        sim.resources.clear();
        sim.projectiles.clear();
        sim.map = MapData::sector_09();
        sim.pathfinder.clear();
        sim.fog_enabled = false;
        sim.intents.clear();
        sim
    }

    fn mixed_ground_kinds() -> [UnitKind; 16] {
        [
            UnitKind::Ranger,
            UnitKind::Aegis,
            UnitKind::Valkyrie,
            UnitKind::NyxLasher,
            UnitKind::MawLeviathan,
            UnitKind::ScavengerRig,
            UnitKind::Ranger,
            UnitKind::Aegis,
            UnitKind::Valkyrie,
            UnitKind::NyxLasher,
            UnitKind::MawLeviathan,
            UnitKind::SporeForager,
            UnitKind::Ranger,
            UnitKind::Aegis,
            UnitKind::NyxLasher,
            UnitKind::MawLeviathan,
        ]
    }

    fn spawn_squad(
        sim: &mut Simulation,
        team: u8,
        origin_x: Fx,
        origin_y: Fx,
        kinds: &[UnitKind],
    ) -> Vec<u32> {
        let mut ids = Vec::new();
        for (i, kind) in kinds.iter().enumerate() {
            let col = (i % 4) as i32;
            let row = (i / 4) as i32;
            let x = origin_x.add(Fx::from_ratio(col * 12 - 18, 10));
            let y = origin_y.add(Fx::from_ratio(row * 12 - 18, 10));
            let id = 1000 + sim.units.len() as u32 + 1;
            let z = terrain_height(x, y);
            sim.units.push(Unit::new(id, team, *kind, x, y, z, 0));
            ids.push(id);
        }
        sim.intents.resize(sim.units.len(), empty_intent());
        ids
    }

    fn units_arrived(sim: &Simulation, ids: &[u32], tx: Fx, ty: Fx, radius: Fx) -> bool {
        ids.iter().all(|id| {
            sim.units.iter().any(|u| {
                u.id == *id
                    && u.alive
                    && Fx::within_dist(u.x.sub(tx), u.y.sub(ty), radius)
                    && !terrain::is_cliff_blocked(u.x, u.y)
            })
        })
    }

    fn step_until_arrived(
        sim: &mut Simulation,
        ids: &[u32],
        tx: Fx,
        ty: Fx,
        radius: Fx,
        budget: u32,
    ) -> bool {
        for _ in 0..budget {
            if units_arrived(sim, ids, tx, ty, radius) {
                return true;
            }
            sim.step();
        }
        units_arrived(sim, ids, tx, ty, radius)
    }

    fn report_unarrived(sim: &Simulation, ids: &[u32], tx: Fx, ty: Fx) -> String {
        let mut out = String::new();
        for id in ids {
            if let Some(u) = sim.units.iter().find(|u| u.id == *id) {
                let d = Fx::len(u.x.sub(tx), u.y.sub(ty));
                out.push_str(&format!(
                    " id{} {:?} ({:.2},{:.2}) dist={:.2} stuck={}",
                    u.id,
                    u.kind,
                    u.x.to_f32(),
                    u.y.to_f32(),
                    d.to_f32(),
                    u.stuck_ticks
                ));
            }
        }
        out
    }

    #[test]
    fn test_mixed_squads_traverse_all_sector09_ramps() {
        let ramps = [
            (
                "NW",
                Fx::from_ratio(-120, 10),
                Fx::from_ratio(-120, 10),
                Fx::from_int(-38),
                Fx::from_int(-22),
            ),
            (
                "NE",
                Fx::from_ratio(120, 10),
                Fx::from_ratio(-120, 10),
                Fx::from_int(38),
                Fx::from_int(-22),
            ),
            (
                "SW",
                Fx::from_ratio(-120, 10),
                Fx::from_ratio(120, 10),
                Fx::from_int(-38),
                Fx::from_int(22),
            ),
            (
                "SE",
                Fx::from_ratio(120, 10),
                Fx::from_ratio(120, 10),
                Fx::from_int(38),
                Fx::from_int(22),
            ),
        ];
        let basin_home = (Fx::from_int(-6), Fx::from_int(-6));
        for (name, bx, by, px, py) in ramps {
            let mut sim = isolate_path_sim();
            let ids = spawn_squad(&mut sim, 0, bx, by, &mixed_ground_kinds());
            sim.cmd_move(0, &ids, px, py);
            assert!(
                step_until_arrived(&mut sim, &ids, px, py, Fx::from_int(8), 3600),
                "{name} climb failed:{}",
                report_unarrived(&sim, &ids, px, py)
            );

            sim.cmd_move(0, &ids, basin_home.0, basin_home.1);
            assert!(
                step_until_arrived(
                    &mut sim,
                    &ids,
                    basin_home.0,
                    basin_home.1,
                    Fx::from_int(8),
                    3600
                ),
                "{name} descent failed:{}",
                report_unarrived(&sim, &ids, basin_home.0, basin_home.1)
            );
        }
    }

    #[test]
    fn test_enemy_attack_wave_crosses_ramps_into_player_base() {
        let mut sim = isolate_path_sim();
        let ids = spawn_squad(
            &mut sim,
            1,
            Fx::from_int(42),
            Fx::from_int(-8),
            &mixed_ground_kinds(),
        );
        sim.cmd_attack_move(1, &ids, Fx::from_int(-40), Fx::ZERO);
        let arrived = step_until_arrived(
            &mut sim,
            &ids,
            Fx::from_int(-40),
            Fx::ZERO,
            Fx::from_int(10),
            7200,
        );
        assert!(
            arrived,
            "enemy wave stalled before player base:{}",
            report_unarrived(&sim, &ids, Fx::from_int(-40), Fx::ZERO)
        );
        let on_west = ids.iter().all(|id| {
            sim.units
                .iter()
                .any(|u| u.id == *id && u.x < Fx::from_int(-28))
        });
        assert!(on_west, "enemy wave never climbed onto the west plateau");
    }

    #[test]
    fn test_movers_part_idle_blockers_at_ramp_mouth() {
        let mut sim = isolate_path_sim();
        // Idle friendlies packed across the NW inner ramp mouth.
        let mut blocker_ids = Vec::new();
        for i in 0..6 {
            let id = 50 + i as u32;
            let x = Fx::from_ratio(-128 + i * 3, 10);
            let y = Fx::from_ratio(-128 + (i % 2) * 3, 10);
            sim.units.push(Unit::new(
                id,
                0,
                UnitKind::Aegis,
                x,
                y,
                terrain_height(x, y),
                0,
            ));
            blocker_ids.push(id);
        }
        let mover_ids = spawn_squad(
            &mut sim,
            0,
            Fx::from_int(-8),
            Fx::from_int(-8),
            &[
                UnitKind::Ranger,
                UnitKind::Aegis,
                UnitKind::Valkyrie,
                UnitKind::MawLeviathan,
                UnitKind::NyxLasher,
                UnitKind::Ranger,
                UnitKind::Aegis,
                UnitKind::Valkyrie,
            ],
        );
        sim.intents.resize(sim.units.len(), empty_intent());
        sim.cmd_hold(0, &blocker_ids);
        let tx = Fx::from_int(-36);
        let ty = Fx::from_int(-22);
        sim.cmd_move(0, &mover_ids, tx, ty);
        assert!(
            step_until_arrived(&mut sim, &mover_ids, tx, ty, Fx::from_int(8), 3600),
            "movers failed to part idle ramp blockers:{}",
            report_unarrived(&sim, &mover_ids, tx, ty)
        );
    }

    #[test]
    fn test_custom_painted_walls_and_ramps_route_cleanly() {
        let mut sim = isolate_path_sim();
        // Paint a custom wall across the west plateau with a single-cell gap,
        // then send a mixed squad through the gap.
        sim.map.custom_terrain = true;
        for gy in 0..sim.map.height {
            for gx in 0..12 {
                let mut cell = sim.map.cells[sim.map.idx(gx, gy)];
                cell.walkable = false;
                cell.buildable = false;
                cell.terrain_type = 1;
                sim.map.set_cell(gx, gy, cell);
            }
        }
        // Re-open a corridor around y≈0 (grid rows near the midline).
        let mid = sim.map.height / 2;
        for gy in (mid - 2)..=(mid + 2) {
            for gx in 0..12 {
                let (cx, cy) = sim.map.cell_center(gx, gy);
                let h = terrain_height(cx, cy);
                sim.map.set_cell(
                    gx,
                    gy,
                    MapCell {
                        height: h,
                        cliff_level: 2,
                        walkable: true,
                        buildable: true,
                        terrain_type: 3,
                    },
                );
            }
        }
        sim.pathfinder.clear();

        let ids = spawn_squad(
            &mut sim,
            0,
            Fx::from_int(-36),
            Fx::ZERO,
            &[
                UnitKind::Ranger,
                UnitKind::Aegis,
                UnitKind::Valkyrie,
                UnitKind::MawLeviathan,
                UnitKind::NyxLasher,
                UnitKind::ScavengerRig,
            ],
        );
        let tx = Fx::from_int(-50);
        let ty = Fx::ZERO;
        sim.cmd_move(0, &ids, tx, ty);
        assert!(
            step_until_arrived(&mut sim, &ids, tx, ty, Fx::from_int(6), 2400),
            "custom painted corridor routing failed:{}",
            report_unarrived(&sim, &ids, tx, ty)
        );
        for id in &ids {
            let u = sim.units.iter().find(|u| u.id == *id).unwrap();
            assert!(
                sim.map.is_terrain_walkable(u.x, u.y),
                "unit {} ended on painted unwalkable terrain",
                id
            );
        }
    }

    fn assert_units_clear_of_live_resources(sim: &Simulation) {
        for u in &sim.units {
            if !u.alive {
                continue;
            }
            let ur = u.kind.stats().radius;
            for n in &sim.resources {
                if n.amount <= 0 {
                    continue;
                }
                let min_r = n.radius.add(ur).sub(Fx::from_ratio(4, 100));
                assert!(
                    !Fx::within_dist(u.x.sub(n.x), u.y.sub(n.y), min_r),
                    "unit {} {:?} overlapped live resource {} at tick {} (dist {:.3} < {:.3})",
                    u.id,
                    u.kind,
                    n.id,
                    sim.tick,
                    Fx::len(u.x.sub(n.x), u.y.sub(n.y)).to_f32(),
                    n.radius.add(ur).to_f32()
                );
            }
        }
    }

    fn push_resource_node(sim: &mut Simulation, x: Fx, y: Fx, radius: Fx) -> u32 {
        let id = 9000 + sim.resources.len() as u32;
        sim.resources.push(ResourceNode {
            id,
            kind: types::ResourceKind::Alloy,
            x,
            y,
            z: terrain_height(x, y),
            radius,
            amount: 1500,
            max_amount: 1500,
            claimed_by_building: None,
            occupied_by: None,
        });
        id
    }

    #[test]
    fn test_unit_routes_around_resource_node_without_overlap() {
        let mut sim = isolate_path_sim();
        let nx = Fx::from_int(-40);
        let ny = Fx::from_int(12);
        let radius = Fx::from_ratio(78, 100);
        push_resource_node(&mut sim, nx, ny, radius);

        let start_x = Fx::from_int(-36);
        let goal_x = Fx::from_int(-44);
        let id = 70;
        sim.units.push(Unit::new(
            id,
            0,
            UnitKind::Ranger,
            start_x,
            ny,
            terrain_height(start_x, ny),
            0,
        ));
        sim.intents.resize(sim.units.len(), empty_intent());
        sim.cmd_move(0, &[id], goal_x, ny);

        let ur = UnitKind::Ranger.stats().radius;
        let mut arrived = false;
        for _ in 0..900 {
            sim.step();
            assert_units_clear_of_live_resources(&sim);
            let u = sim.units.iter().find(|u| u.id == id).unwrap();
            if Fx::within_dist(u.x.sub(goal_x), u.y.sub(ny), Fx::from_ratio(8, 10)) {
                arrived = true;
                break;
            }
        }
        assert!(arrived, "ranger should route around the mineral mound");
        let u = sim.units.iter().find(|u| u.id == id).unwrap();
        assert!(
            !Fx::within_dist(u.x.sub(nx), u.y.sub(ny), radius.add(ur)),
            "ranger finished inside the resource footprint"
        );
    }

    #[test]
    fn test_cargo_harvester_routes_around_resource_node() {
        let mut sim = Simulation::new(0, 2, 31);
        clear_units_and_occupancy(&mut sim);
        let node = sim
            .resources
            .iter()
            .find(|n| n.kind == types::ResourceKind::Alloy && n.x.0 < 0)
            .unwrap()
            .clone();
        // Park the loaded harvester on the far side of the alloy crescent so the
        // HQ return lane runs through the mineral mound.
        let hx = node.x.sub(Fx::from_int(3));
        let hy = node.y;
        push_harvester(&mut sim, 80, UnitKind::ScavengerRig, hx, hy);
        {
            let u = sim.units.iter_mut().find(|u| u.id == 80).unwrap();
            u.order = Order::Gather { node_id: node.id };
            u.harvest_node_id = Some(node.id);
            u.carry_kind = Some(types::ResourceKind::Alloy);
            u.carry_amount = 14;
        }
        sim.cmd_gather(0, &[80], node.id);
        {
            let u = sim.units.iter_mut().find(|u| u.id == 80).unwrap();
            u.carry_kind = Some(types::ResourceKind::Alloy);
            u.carry_amount = 14;
        }

        let start_alloy = sim.economies[0].alloy;
        let mut delivered = false;
        for _ in 0..900 {
            sim.step();
            assert_units_clear_of_live_resources(&sim);
            if sim.economies[0].alloy > start_alloy {
                delivered = true;
                break;
            }
        }
        assert!(
            delivered,
            "cargo harvester should route around minerals and deposit at the HQ"
        );
    }

    #[test]
    fn test_harvesters_work_tight_resource_arcs_all_factions() {
        let matchups = [(0u32, 2u32), (1, 0), (2, 1)];
        for (pf, ef) in matchups {
            let mut sim = Simulation::new(pf, ef, 41 + pf);
            let start_alloy = sim.economies[0].alloy;
            let mut mined = false;
            let mut returned = false;
            for _ in 0..1200 {
                sim.step();
                assert_units_clear_of_live_resources(&sim);
                if sim
                    .units
                    .iter()
                    .any(|u| u.alive && u.team == 0 && u.kind.is_harvester() && u.harvest_ticks > 0)
                {
                    mined = true;
                }
                if sim.economies[0].alloy > start_alloy {
                    returned = true;
                }
                if mined && returned {
                    break;
                }
            }
            assert!(
                mined,
                "faction {pf} harvesters should attach and mine a node in the arc"
            );
            assert!(
                returned,
                "faction {pf} harvesters should return cargo without getting stuck"
            );

            // Every live node in the west arc must remain reachable.
            clear_units_and_occupancy(&mut sim);
            let harvester = UnitKind::harvester_for(sim.player_faction);
            let west_ids: Vec<u32> = sim
                .resources
                .iter()
                .filter(|n| {
                    n.amount > 0 && n.x.0 < Fx::from_int(-35).0 && n.x.0 > Fx::from_int(-58).0
                })
                .map(|n| n.id)
                .collect();
            assert!(
                west_ids.len() >= 4,
                "west base should keep a packed resource arc"
            );
            for (i, nid) in west_ids.iter().enumerate() {
                let uid = 200 + i as u32;
                // Start on the basin side of the HQ so the worker paths around the packed arc.
                push_harvester(&mut sim, uid, harvester, Fx::from_int(-40), Fx::ZERO);
                sim.cmd_gather(0, &[uid], *nid);
                let mut attached = false;
                for _ in 0..900 {
                    sim.step();
                    assert_units_clear_of_live_resources(&sim);
                    if sim.units.iter().any(|u| {
                        u.id == uid && u.harvest_ticks > 0 && u.harvest_node_id == Some(*nid)
                    }) {
                        attached = true;
                        break;
                    }
                }
                assert!(
                    attached,
                    "faction {pf} harvester could not reach west node {nid}"
                );
                clear_units_and_occupancy(&mut sim);
            }
        }
    }

    #[test]
    fn test_depleted_resource_node_stops_blocking_movement() {
        let mut sim = isolate_path_sim();
        let nx = Fx::from_int(-40);
        let ny = Fx::from_int(12);
        let radius = Fx::from_ratio(78, 100);
        let nid = push_resource_node(&mut sim, nx, ny, radius);
        if let Some(node) = sim.resources.iter_mut().find(|n| n.id == nid) {
            node.amount = 0;
        }

        let id = 90;
        sim.units.push(Unit::new(
            id,
            0,
            UnitKind::Ranger,
            nx.sub(Fx::from_int(3)),
            ny,
            terrain_height(nx.sub(Fx::from_int(3)), ny),
            0,
        ));
        sim.intents.resize(sim.units.len(), empty_intent());
        sim.cmd_move(0, &[id], nx, ny);

        let mut crossed = false;
        for _ in 0..600 {
            sim.step();
            let u = sim.units.iter().find(|u| u.id == id).unwrap();
            if Fx::within_dist(u.x.sub(nx), u.y.sub(ny), Fx::from_ratio(50, 100)) {
                crossed = true;
                break;
            }
        }
        assert!(
            crossed,
            "units should walk through a depleted resource node's former footprint"
        );
    }
}
