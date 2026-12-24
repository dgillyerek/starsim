use std::cell::RefCell;

use sim_core::Simulation;
use sim_core::fixed::Fx;
use sim_core::terrain::{
    BASIN_EDGE_X, PLATEAU_EDGE_X, RAMP_Y_MAX, RAMP_Y_MIN, terrain_height,
};
use sim_core::types::{ARENA_HALF_H, ARENA_HALF_W, Order};

pub const UNIT_STRIDE: usize = 21;
pub const PROJ_STRIDE: usize = 10;
pub const EVENT_STRIDE: usize = 8;
pub const OBSTACLE_STRIDE: usize = 4;
pub const ZONE_STRIDE: usize = 6;
pub const LINK_STRIDE: usize = 7;
pub const RESOURCE_STRIDE: usize = 8;
pub const BUILDING_STRIDE: usize = 26;
pub const TRAIN_QUEUE_CAP: usize = 6;
pub const ORDER_QUEUE_STRIDE: usize = 6;
pub const INPUT_SCRATCH_CAP: usize = 1024;
pub const TEXT_BUF_CAP: usize = 262_144; // 256 KB UTF-8 scratch for JSON/script payloads
pub const MAP_CELL_STRIDE: usize = 5; // [height, cliff_level, walkable, buildable, terrain_type]
pub const ECONOMY_LEN: usize = 20;

struct AbiState {
    sim: Simulation,
    unit_buf: Vec<f32>,
    proj_buf: Vec<f32>,
    event_buf: Vec<f32>,
    obstacle_buf: Vec<f32>,
    zone_buf: Vec<f32>,
    link_buf: Vec<f32>,
    resource_buf: Vec<f32>,
    building_buf: Vec<f32>,
    map_cell_buf: Vec<f32>,
    map_meta_buf: [f32; 5],
    order_queue_buf: Vec<f32>,
    arena_buf: [f32; 6],
    economy_buf: [i32; 20],
    stats_buf: [u32; 8],
    input_scratch: [u32; INPUT_SCRATCH_CAP],
    text_in_buf: Vec<u8>,
    catalog_json_buf: Vec<u8>,
    map_json_buf: Vec<u8>,
    replay_json_buf: Vec<u8>,
    banner_buf: Vec<u8>,
    fog_buf: Vec<u8>,
}

impl AbiState {
    fn new() -> Self {
        let mut s = Self {
            sim: Simulation::new(0, 2, 1337),
            unit_buf: Vec::with_capacity(256 * UNIT_STRIDE),
            proj_buf: Vec::with_capacity(128 * PROJ_STRIDE),
            event_buf: Vec::with_capacity(256 * EVENT_STRIDE),
            obstacle_buf: Vec::with_capacity(16 * OBSTACLE_STRIDE),
            zone_buf: Vec::with_capacity(64 * ZONE_STRIDE),
            link_buf: Vec::with_capacity(128 * LINK_STRIDE),
            resource_buf: Vec::with_capacity(40 * RESOURCE_STRIDE),
            building_buf: Vec::with_capacity(32 * BUILDING_STRIDE),
            map_cell_buf: Vec::with_capacity(60 * 42 * MAP_CELL_STRIDE),
            map_meta_buf: [0.0; 5],
            order_queue_buf: Vec::with_capacity(256 * ORDER_QUEUE_STRIDE),
            arena_buf: [
                ARENA_HALF_W.to_f32(),
                ARENA_HALF_H.to_f32(),
                BASIN_EDGE_X.to_f32(),
                PLATEAU_EDGE_X.to_f32(),
                RAMP_Y_MIN.to_f32(),
                RAMP_Y_MAX.to_f32(),
            ],
            economy_buf: [0; 20],
            stats_buf: [0; 8],
            input_scratch: [0; INPUT_SCRATCH_CAP],
            text_in_buf: vec![0u8; TEXT_BUF_CAP],
            catalog_json_buf: Vec::new(),
            map_json_buf: Vec::new(),
            replay_json_buf: Vec::new(),
            banner_buf: Vec::new(),
            fog_buf: Vec::new(),
        };
        s.sync_static_buffers();
        s.sync_map_buffers();
        s.sync_dynamic_buffers();
        s
    }

    fn sync_map_buffers(&mut self) {
        let m = &self.sim.map;
        self.map_meta_buf = [
            m.width as f32,
            m.height as f32,
            m.cell_size.to_f32(),
            m.origin_x.to_f32(),
            m.origin_y.to_f32(),
        ];
        self.map_cell_buf.clear();
        self.map_cell_buf.reserve(m.cells.len() * MAP_CELL_STRIDE);
        for c in &m.cells {
            self.map_cell_buf.push(c.height.to_f32());
            self.map_cell_buf.push(c.cliff_level as f32);
            self.map_cell_buf.push(if c.walkable { 1.0 } else { 0.0 });
            self.map_cell_buf.push(if c.buildable { 1.0 } else { 0.0 });
            self.map_cell_buf.push(c.terrain_type as f32);
        }
    }

    fn sync_static_buffers(&mut self) {
        self.obstacle_buf.clear();
        for o in &self.sim.obstacles {
            self.obstacle_buf.push(o.x.to_f32());
            self.obstacle_buf.push(o.y.to_f32());
            self.obstacle_buf.push(o.radius.to_f32());
            self.obstacle_buf.push(o.height.to_f32());
        }
    }

    fn sync_dynamic_buffers(&mut self) {
        self.unit_buf.clear();
        let fog_on = self.sim.fog_enabled;
        let viewer = self.sim.viewer_team;
        for u in &self.sim.units {
            if !u.alive {
                continue;
            }
            if fog_on
                && u.team != viewer
                && self.sim.is_enemy(viewer, u.team)
                && !self.sim.fog.is_visible_to(viewer, &self.sim.map, u.x, u.y)
            {
                continue;
            }
            let stats = self.sim.catalog.unit_stats(u.kind);
            let hp_ratio = (u.hp.to_f32() / stats.max_hp.to_f32()).clamp(0.0, 1.0);
            let shield_ratio = if stats.max_shield.0 > 0 {
                (u.shield.to_f32() / stats.max_shield.to_f32()).clamp(0.0, 1.0)
            } else {
                0.0
            };
            let max_cd = stats.ability_cooldown_ticks.max(1) as f32;
            let ability_cd_ratio = if u.kind.is_harvester() {
                if u.carry_amount > 0 {
                    1.0
                } else if u.harvest_ticks > 0 {
                    let full_ticks = match u.kind {
                        sim_core::types::UnitKind::ScavengerRig => 135.0,
                        sim_core::types::UnitKind::SporeForager => 120.0,
                        _ => 120.0,
                    };
                    (u.harvest_ticks as f32 / full_ticks).clamp(0.0, 1.0)
                } else {
                    0.0
                }
            } else {
                (u.ability_cooldown as f32 / max_cd).clamp(0.0, 1.0)
            };
            let order_flag = match u.order {
                Order::HoldPosition => 1.0,
                Order::AttackMove { .. } => 2.0,
                Order::Patrol { .. } => 3.0,
                Order::Gather { .. } => 4.0,
                Order::AttackBuilding { .. } => 5.0,
                Order::Build { .. } => 6.0,
                _ => 0.0,
            };
            let form_or_cargo = if u.kind.is_harvester() {
                if u.carry_amount > 0 {
                    u.carry_kind.map(|k| (k as u8 + 1) as f32).unwrap_or(1.0)
                } else if u.harvest_ticks > 0 {
                    let node_id = u.harvest_node_id.or(match u.order {
                        Order::Gather { node_id } => Some(node_id),
                        _ => None,
                    });
                    node_id
                        .and_then(|nid| self.sim.resources.iter().find(|r| r.id == nid))
                        .map(|r| (r.kind as u8 + 11) as f32)
                        .unwrap_or(11.0)
                } else {
                    0.0
                }
            } else {
                u.form_mode as f32
            };

            self.unit_buf.push(u.id as f32);
            self.unit_buf.push(u.team as f32);
            self.unit_buf.push(u.kind as u8 as f32);
            self.unit_buf.push(u.x.to_f32());
            self.unit_buf.push(u.y.to_f32());
            self.unit_buf.push(u.z.to_f32());
            self.unit_buf.push(u.prev_x.to_f32());
            self.unit_buf.push(u.prev_y.to_f32());
            self.unit_buf.push(u.prev_z.to_f32());
            self.unit_buf.push(Fx::angle_to_radians_f32(u.facing));
            self.unit_buf.push(hp_ratio);
            self.unit_buf.push(shield_ratio);
            self.unit_buf.push(stats.radius.to_f32());
            self.unit_buf.push(u.anim_state_code() as f32);
            self.unit_buf.push((u.anim_phase as f32) * 0.25);
            self.unit_buf.push(if u.buff_ticks > 0 { 1.0 } else { 0.0 });
            self.unit_buf.push(ability_cd_ratio);
            self.unit_buf.push(order_flag);
            self.unit_buf.push(form_or_cargo);
            self.unit_buf.push(if u.emp_silenced_ticks > 0 {
                -1.0
            } else {
                u.mesh_links as f32
            });
            // Active harvest node id. 0 when the harvester is not attached.
            let harvest_node = if u.kind.is_harvester() && u.harvest_ticks > 0 {
                u.harvest_node_id.unwrap_or(0) as f32
            } else {
                0.0
            };
            self.unit_buf.push(harvest_node);
        }

        self.proj_buf.clear();
        for p in &self.sim.projectiles {
            if !p.alive {
                continue;
            }
            if fog_on
                && p.team != viewer
                && self.sim.is_enemy(viewer, p.team)
                && !self.sim.fog.is_visible_to(viewer, &self.sim.map, p.x, p.y)
            {
                continue;
            }
            self.proj_buf.push(p.id as f32);
            self.proj_buf.push(p.team as f32);
            self.proj_buf.push(p.kind as u8 as f32);
            self.proj_buf.push(p.x.to_f32());
            self.proj_buf.push(p.y.to_f32());
            self.proj_buf.push(p.z.to_f32());
            self.proj_buf.push(p.prev_x.to_f32());
            self.proj_buf.push(p.prev_y.to_f32());
            self.proj_buf.push(p.prev_z.to_f32());
            self.proj_buf.push(p.radius.to_f32());
        }

        self.event_buf.clear();
        for e in &self.sim.events {
            self.event_buf.push(e.kind as u8 as f32);
            self.event_buf.push(e.team as f32);
            self.event_buf.push(e.x.to_f32());
            self.event_buf.push(e.y.to_f32());
            self.event_buf.push(e.tx.to_f32());
            self.event_buf.push(e.ty.to_f32());
            self.event_buf.push(e.radius.to_f32());
            self.event_buf.push(e.value.to_f32());
        }

        self.zone_buf.clear();
        for z in &self.sim.zones {
            self.zone_buf.push(z.kind as u8 as f32);
            self.zone_buf.push(z.team as f32);
            self.zone_buf.push(z.x.to_f32());
            self.zone_buf.push(z.y.to_f32());
            self.zone_buf.push(z.z.to_f32());
            self.zone_buf.push(z.radius.to_f32());
        }

        self.link_buf.clear();
        for l in &self.sim.mesh_links {
            self.link_buf.push(l.team as f32);
            self.link_buf.push(l.x0.to_f32());
            self.link_buf.push(l.y0.to_f32());
            self.link_buf.push(l.z0.to_f32());
            self.link_buf.push(l.x1.to_f32());
            self.link_buf.push(l.y1.to_f32());
            self.link_buf.push(l.z1.to_f32());
        }

        self.resource_buf.clear();
        for r in &self.sim.resources {
            let ratio = if r.max_amount > 0 {
                (r.amount as f32 / r.max_amount as f32).clamp(0.0, 1.0)
            } else {
                0.0
            };
            self.resource_buf.push(r.id as f32);
            self.resource_buf.push(r.kind as u8 as f32);
            self.resource_buf.push(r.x.to_f32());
            self.resource_buf.push(r.y.to_f32());
            self.resource_buf.push(r.z.to_f32());
            self.resource_buf.push(r.radius.to_f32());
            self.resource_buf.push(ratio);
            self.resource_buf.push(r.claimed_by_building.unwrap_or(0) as f32);
        }

        let mut ext_counts = [0i32; 2];
        self.building_buf.clear();
        for b in &self.sim.buildings {
            if !b.alive {
                continue;
            }
            if b.kind.is_extractor() {
                ext_counts[(b.team as usize).min(1)] += 1;
            }
            let hp_r = (b.hp.to_f32() / b.max_hp.to_f32()).clamp(0.0, 1.0);
            let sh_r = if b.max_shield.0 > 0 {
                (b.shield.to_f32() / b.max_shield.to_f32()).clamp(0.0, 1.0)
            } else {
                0.0
            };
            let train_prog = if b.train_total_ticks > 0 {
                1.0 - (b.train_ticks_left as f32 / b.train_total_ticks as f32)
            } else {
                0.0
            };
            let active_k = b.train_queue.first().map(|k| *k as u8 as f32).unwrap_or(-1.0);
            let construct_prog = if b.is_complete() {
                1.0
            } else if b.construct_total_ticks > 0 {
                1.0 - (b.construct_ticks_left as f32 / b.construct_total_ticks as f32)
            } else {
                1.0
            };
            self.building_buf.push(b.id as f32);
            self.building_buf.push(b.team as f32);
            self.building_buf.push(b.faction as u8 as f32);
            self.building_buf.push(b.kind as u8 as f32);
            self.building_buf.push(b.x.to_f32());
            self.building_buf.push(b.y.to_f32());
            self.building_buf.push(b.z.to_f32());
            self.building_buf.push(b.radius.to_f32());
            self.building_buf.push(hp_r);
            self.building_buf.push(sh_r);
            self.building_buf.push(b.target_node_id.unwrap_or(0) as f32);
            self.building_buf.push(train_prog);
            self.building_buf.push(b.train_queue.len() as f32);
            self.building_buf.push(active_k);
            for slot in 0..TRAIN_QUEUE_CAP {
                let qk = b
                    .train_queue
                    .get(slot)
                    .map(|k| *k as u8 as f32)
                    .unwrap_or(-1.0);
                self.building_buf.push(qk);
            }
            self.building_buf.push(construct_prog);
            self.building_buf.push(if b.rally_set { 1.0 } else { 0.0 });
            self.building_buf.push(b.rally_x.to_f32());
            self.building_buf.push(b.rally_y.to_f32());
            self.building_buf.push(b.rally_node_id.unwrap_or(0) as f32);
            self.building_buf.push(b.builder_id.unwrap_or(0) as f32);
        }

        self.order_queue_buf.clear();
        for u in &self.sim.units {
            if !u.alive {
                continue;
            }
            push_order_waypoint(&mut self.order_queue_buf, &self.sim, u.id, 0, u.order);
            for (seq, q) in u.order_queue.iter().enumerate() {
                push_order_waypoint(
                    &mut self.order_queue_buf,
                    &self.sim,
                    u.id,
                    (seq + 1) as u32,
                    *q,
                );
            }
        }

        let mut harv_counts = [0i32; 2];
        for u in &self.sim.units {
            if u.alive && u.kind.is_harvester() {
                harv_counts[(u.team as usize).min(1)] += 1;
            }
        }
        let e0 = &self.sim.economies[0];
        let e1 = &self.sim.economies[1];
        self.economy_buf = [
            e0.alloy,
            e0.flux,
            e0.resonance,
            e0.weapon_level as i32,
            e0.armor_level as i32,
            e0.overdrive_level as i32,
            e1.alloy,
            e1.flux,
            e1.resonance,
            e1.weapon_level as i32,
            e1.armor_level as i32,
            e1.overdrive_level as i32,
            harv_counts[0],
            harv_counts[1],
            ext_counts[0],
            ext_counts[1],
            self.sim.supply_used(0),
            self.sim.supply_used(1),
            self.sim.supply_cap(0),
            self.sim.supply_cap(1),
        ];

        let (p0, p1) = self.sim.alive_counts();
        let hash = self.sim.state_hash();
        self.stats_buf = [
            self.sim.tick,
            p0,
            p1,
            self.sim.kill_counts[0],
            self.sim.kill_counts[1],
            (hash & 0xFFFF_FFFF) as u32,
            ((hash >> 32) & 0xFFFF_FFFF) as u32,
            self.sim.scenario_state as u32,
        ];
    }

    fn read_scratch_ids(&self, count: u32) -> Vec<u32> {
        let c = (count as usize).min(INPUT_SCRATCH_CAP);
        self.input_scratch[..c].to_vec()
    }
}

thread_local! {
    static STATE: RefCell<AbiState> = RefCell::new(AbiState::new());
}

#[no_mangle]
pub extern "C" fn sim_init(scenario_id: u32, seed: u32) {
    let (pf, ef) = match scenario_id {
        0 => (0, 2), // Vanguard vs Xenovir
        1 => (1, 0), // Axiom vs Vanguard
        _ => (2, 1), // Xenovir vs Axiom
    };
    sim_init_matchup(pf, ef, seed);
}

#[no_mangle]
pub extern "C" fn sim_init_matchup(player_faction: u32, enemy_faction: u32, seed: u32) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        st.sim.reset_matchup(player_faction, enemy_faction, seed);
        st.sync_static_buffers();
        st.sync_dynamic_buffers();
    });
}

#[no_mangle]
pub extern "C" fn sim_step() {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        st.sim.step();
        st.sync_dynamic_buffers();
    });
}

#[no_mangle]
pub extern "C" fn sim_get_terrain_height(x: f32, y: f32) -> f32 {
    terrain_height(Fx::from_f32(x), Fx::from_f32(y)).to_f32()
}

#[no_mangle]
pub extern "C" fn sim_set_tuning(param_id: u32, value: f32) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        match param_id {
            0 => st.sim.tuning.accel_scale = Fx::from_f32(value.clamp(0.1, 2.0)),
            1 => st.sim.tuning.damage_point_scale = Fx::from_f32(value.clamp(0.3, 4.0)),
            2 => st.sim.tuning.allow_backswing_cancel = value >= 0.5,
            3 => st.sim.tuning.separation_strength = Fx::from_f32(value.clamp(0.0, 2.5)),
            4 => st.sim.tuning.ai_aggressiveness = Fx::from_f32(value.clamp(0.0, 2.0)),
            5 => st.sim.tuning.move_speed_scale = Fx::from_f32(value.clamp(0.4, 2.5)),
            _ => {}
        }
    });
}

#[no_mangle]
pub extern "C" fn sim_get_input_scratch_ptr() -> *mut u32 {
    STATE.with(|cell| cell.borrow_mut().input_scratch.as_mut_ptr())
}

fn push_order_waypoint(
    buf: &mut Vec<f32>,
    sim: &Simulation,
    unit_id: u32,
    seq: u32,
    order: Order,
) {
    let (kind, x, y, extra) = match order {
        Order::Move { x, y } => (1.0, x.to_f32(), y.to_f32(), 0.0),
        Order::AttackMove { x, y } => (2.0, x.to_f32(), y.to_f32(), 0.0),
        Order::AttackTarget { target_id } => {
            let (tx, ty) = sim
                .units
                .iter()
                .find(|u| u.id == target_id)
                .map(|u| (u.x.to_f32(), u.y.to_f32()))
                .unwrap_or((0.0, 0.0));
            (3.0, tx, ty, target_id as f32)
        }
        Order::Gather { node_id } => {
            let (nx, ny) = sim
                .resources
                .iter()
                .find(|n| n.id == node_id)
                .map(|n| (n.x.to_f32(), n.y.to_f32()))
                .unwrap_or((0.0, 0.0));
            (4.0, nx, ny, node_id as f32)
        }
        Order::AttackBuilding { building_id } => {
            let (bx, by) = sim
                .buildings
                .iter()
                .find(|b| b.id == building_id)
                .map(|b| (b.x.to_f32(), b.y.to_f32()))
                .unwrap_or((0.0, 0.0));
            (5.0, bx, by, building_id as f32)
        }
        Order::Build { building_id } => {
            let (bx, by) = sim
                .buildings
                .iter()
                .find(|b| b.id == building_id)
                .map(|b| (b.x.to_f32(), b.y.to_f32()))
                .unwrap_or((0.0, 0.0));
            (6.0, bx, by, building_id as f32)
        }
        Order::Patrol { bx, by, .. } => (7.0, bx.to_f32(), by.to_f32(), 0.0),
        Order::Idle | Order::HoldPosition => return,
    };
    buf.push(unit_id as f32);
    buf.push(seq as f32);
    buf.push(kind);
    buf.push(x);
    buf.push(y);
    buf.push(extra);
}

#[no_mangle]
pub extern "C" fn sim_cmd_move(team: u32, count: u32, x: f32, y: f32) {
    sim_cmd_move_q(team, count, x, y, 0);
}

#[no_mangle]
pub extern "C" fn sim_cmd_move_q(team: u32, count: u32, x: f32, y: f32, queued: u32) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ids = st.read_scratch_ids(count);
        st.sim
            .cmd_move_queued(team as u8, &ids, Fx::from_f32(x), Fx::from_f32(y), queued != 0);
        st.sync_dynamic_buffers();
    });
}

#[no_mangle]
pub extern "C" fn sim_cmd_attack_move(team: u32, count: u32, x: f32, y: f32) {
    sim_cmd_attack_move_q(team, count, x, y, 0);
}

#[no_mangle]
pub extern "C" fn sim_cmd_attack_move_q(team: u32, count: u32, x: f32, y: f32, queued: u32) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ids = st.read_scratch_ids(count);
        st.sim.cmd_attack_move_queued(
            team as u8,
            &ids,
            Fx::from_f32(x),
            Fx::from_f32(y),
            queued != 0,
        );
        st.sync_dynamic_buffers();
    });
}

#[no_mangle]
pub extern "C" fn sim_cmd_attack_target(team: u32, count: u32, target_id: u32) {
    sim_cmd_attack_target_q(team, count, target_id, 0);
}

#[no_mangle]
pub extern "C" fn sim_cmd_attack_target_q(team: u32, count: u32, target_id: u32, queued: u32) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ids = st.read_scratch_ids(count);
        st.sim
            .cmd_attack_target_queued(team as u8, &ids, target_id, queued != 0);
        st.sync_dynamic_buffers();
    });
}

#[no_mangle]
pub extern "C" fn sim_cmd_stop(team: u32, count: u32) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ids = st.read_scratch_ids(count);
        st.sim.cmd_stop(team as u8, &ids);
    });
}

#[no_mangle]
pub extern "C" fn sim_cmd_hold(team: u32, count: u32) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ids = st.read_scratch_ids(count);
        st.sim.cmd_hold(team as u8, &ids);
    });
}

#[no_mangle]
pub extern "C" fn sim_cmd_patrol(team: u32, count: u32, x: f32, y: f32) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ids = st.read_scratch_ids(count);
        st.sim
            .cmd_patrol(team as u8, &ids, Fx::from_f32(x), Fx::from_f32(y));
    });
}

#[no_mangle]
pub extern "C" fn sim_cmd_ability(team: u32, count: u32, x: f32, y: f32) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ids = st.read_scratch_ids(count);
        st.sim
            .cmd_ability(team as u8, &ids, Fx::from_f32(x), Fx::from_f32(y));
        st.sync_dynamic_buffers();
    });
}

#[no_mangle]
pub extern "C" fn sim_cmd_gather(team: u32, count: u32, node_id: u32) {
    sim_cmd_gather_q(team, count, node_id, 0);
}

#[no_mangle]
pub extern "C" fn sim_cmd_gather_q(team: u32, count: u32, node_id: u32, queued: u32) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ids = st.read_scratch_ids(count);
        st.sim
            .cmd_gather_queued(team as u8, &ids, node_id, queued != 0);
        st.sync_dynamic_buffers();
    });
}

#[no_mangle]
pub extern "C" fn sim_cmd_attack_building(team: u32, count: u32, building_id: u32) {
    sim_cmd_attack_building_q(team, count, building_id, 0);
}

#[no_mangle]
pub extern "C" fn sim_cmd_attack_building_q(
    team: u32,
    count: u32,
    building_id: u32,
    queued: u32,
) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ids = st.read_scratch_ids(count);
        st.sim
            .cmd_attack_building_queued(team as u8, &ids, building_id, queued != 0);
        st.sync_dynamic_buffers();
    });
}

#[no_mangle]
pub extern "C" fn sim_cmd_train(team: u32, unit_kind: u32) -> u32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ok = st.sim.cmd_train(team as u8, unit_kind as u8);
        st.sync_dynamic_buffers();
        u32::from(ok)
    })
}

#[no_mangle]
pub extern "C" fn sim_cmd_train_at(team: u32, unit_kind: u32, building_id: u32) -> u32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ok = st.sim.cmd_train_at(team as u8, unit_kind as u8, building_id);
        st.sync_dynamic_buffers();
        u32::from(ok)
    })
}

#[no_mangle]
pub extern "C" fn sim_cmd_cancel_train(team: u32, building_id: u32, slot: u32) -> u32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ok = st.sim.cmd_cancel_train(team as u8, building_id, slot as u8);
        st.sync_dynamic_buffers();
        u32::from(ok)
    })
}

#[no_mangle]
pub extern "C" fn sim_cmd_build(team: u32, building_kind: u32, x: f32, y: f32) -> u32 {
    sim_cmd_build_workers(team, building_kind, x, y, 0)
}

#[no_mangle]
pub extern "C" fn sim_cmd_build_workers(
    team: u32,
    building_kind: u32,
    x: f32,
    y: f32,
    count: u32,
) -> u32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ids = st.read_scratch_ids(count);
        let ok = st.sim.cmd_build_with_workers(
            team as u8,
            building_kind as u8,
            Fx::from_f32(x),
            Fx::from_f32(y),
            &ids,
        );
        st.sync_dynamic_buffers();
        u32::from(ok)
    })
}

#[no_mangle]
pub extern "C" fn sim_cmd_cancel_build(team: u32, building_id: u32) -> u32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ok = st.sim.cmd_cancel_build(team as u8, building_id);
        st.sync_dynamic_buffers();
        u32::from(ok)
    })
}

#[no_mangle]
pub extern "C" fn sim_cmd_resume_build(team: u32, count: u32, building_id: u32) -> u32 {
    sim_cmd_resume_build_q(team, count, building_id, 0)
}

#[no_mangle]
pub extern "C" fn sim_cmd_resume_build_q(
    team: u32,
    count: u32,
    building_id: u32,
    queued: u32,
) -> u32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ids = st.read_scratch_ids(count);
        let ok = st
            .sim
            .cmd_resume_build_queued(team as u8, &ids, building_id, queued != 0);
        st.sync_dynamic_buffers();
        u32::from(ok)
    })
}

#[no_mangle]
pub extern "C" fn sim_cmd_set_rally(
    team: u32,
    building_id: u32,
    x: f32,
    y: f32,
    node_id: u32,
) -> u32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ok = st.sim.cmd_set_rally(
            team as u8,
            building_id,
            Fx::from_f32(x),
            Fx::from_f32(y),
            node_id,
        );
        st.sync_dynamic_buffers();
        u32::from(ok)
    })
}

#[no_mangle]
pub extern "C" fn sim_cmd_upgrade(team: u32, upgrade_id: u32) -> u32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ok = st.sim.cmd_upgrade(team as u8, upgrade_id as u8);
        st.sync_dynamic_buffers();
        u32::from(ok)
    })
}

#[no_mangle]
pub extern "C" fn sim_cmd_launch_enemy_attack() -> u32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ordered = st.sim.cmd_launch_enemy_attack();
        st.sync_dynamic_buffers();
        ordered
    })
}

#[no_mangle]
pub extern "C" fn sim_get_arena_bounds_ptr() -> *const f32 {
    STATE.with(|cell| cell.borrow().arena_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_get_resources_ptr() -> *const f32 {
    STATE.with(|cell| cell.borrow().resource_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_get_resources_count() -> u32 {
    STATE.with(|cell| (cell.borrow().resource_buf.len() / RESOURCE_STRIDE) as u32)
}

#[no_mangle]
pub extern "C" fn sim_get_buildings_ptr() -> *const f32 {
    STATE.with(|cell| cell.borrow().building_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_get_buildings_count() -> u32 {
    STATE.with(|cell| (cell.borrow().building_buf.len() / BUILDING_STRIDE) as u32)
}

#[no_mangle]
pub extern "C" fn sim_get_economy_ptr() -> *const i32 {
    STATE.with(|cell| cell.borrow().economy_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_get_economy_len() -> u32 {
    ECONOMY_LEN as u32
}

#[no_mangle]
pub extern "C" fn sim_get_order_queue_ptr() -> *const f32 {
    STATE.with(|cell| cell.borrow().order_queue_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_get_order_queue_count() -> u32 {
    STATE.with(|cell| (cell.borrow().order_queue_buf.len() / ORDER_QUEUE_STRIDE) as u32)
}

#[no_mangle]
pub extern "C" fn sim_get_units_ptr() -> *const f32 {
    STATE.with(|cell| cell.borrow().unit_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_get_units_count() -> u32 {
    STATE.with(|cell| (cell.borrow().unit_buf.len() / UNIT_STRIDE) as u32)
}

#[no_mangle]
pub extern "C" fn sim_get_projectiles_ptr() -> *const f32 {
    STATE.with(|cell| cell.borrow().proj_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_get_projectiles_count() -> u32 {
    STATE.with(|cell| (cell.borrow().proj_buf.len() / PROJ_STRIDE) as u32)
}

#[no_mangle]
pub extern "C" fn sim_get_events_ptr() -> *const f32 {
    STATE.with(|cell| cell.borrow().event_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_get_events_count() -> u32 {
    STATE.with(|cell| (cell.borrow().event_buf.len() / EVENT_STRIDE) as u32)
}

#[no_mangle]
pub extern "C" fn sim_get_obstacles_ptr() -> *const f32 {
    STATE.with(|cell| cell.borrow().obstacle_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_get_obstacles_count() -> u32 {
    STATE.with(|cell| (cell.borrow().obstacle_buf.len() / OBSTACLE_STRIDE) as u32)
}

#[no_mangle]
pub extern "C" fn sim_get_zones_ptr() -> *const f32 {
    STATE.with(|cell| cell.borrow().zone_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_get_zones_count() -> u32 {
    STATE.with(|cell| (cell.borrow().zone_buf.len() / ZONE_STRIDE) as u32)
}

#[no_mangle]
pub extern "C" fn sim_get_links_ptr() -> *const f32 {
    STATE.with(|cell| cell.borrow().link_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_get_links_count() -> u32 {
    STATE.with(|cell| (cell.borrow().link_buf.len() / LINK_STRIDE) as u32)
}

#[no_mangle]
pub extern "C" fn sim_get_stats_ptr() -> *const u32 {
    STATE.with(|cell| cell.borrow().stats_buf.as_ptr())
}

// ============================================================================
// Modernization C-ABI Exports (Catalog, Map, Fog, Triggers, Script, Replays)
// ============================================================================

#[no_mangle]
pub extern "C" fn sim_get_text_buf_ptr() -> *mut u8 {
    STATE.with(|cell| cell.borrow_mut().text_in_buf.as_mut_ptr())
}

#[no_mangle]
pub extern "C" fn sim_get_text_buf_cap() -> u32 {
    TEXT_BUF_CAP as u32
}

#[no_mangle]
pub extern "C" fn sim_get_catalog_json_len() -> u32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        st.catalog_json_buf = st.sim.catalog.to_json().into_bytes();
        st.catalog_json_buf.len() as u32
    })
}

#[no_mangle]
pub extern "C" fn sim_get_catalog_json_ptr() -> *const u8 {
    STATE.with(|cell| cell.borrow().catalog_json_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_apply_catalog_override(len: u32) -> i32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let n = (len as usize).min(TEXT_BUF_CAP);
        let Ok(json) = std::str::from_utf8(&st.text_in_buf[..n]) else {
            return -1;
        };
        let owned = json.to_string();
        match st.sim.catalog.apply_overlay_json(&owned) {
            Ok(()) => {
                // Propagate updated max_hp / max_shield to live units immediately.
                let sim = &mut st.sim;
                let catalog = &sim.catalog;
                for u in sim.units.iter_mut() {
                    if !u.alive {
                        continue;
                    }
                    let stats = catalog.unit_stats(u.kind);
                    u.hp = stats.max_hp;
                    u.shield = stats.max_shield;
                }
                st.sync_dynamic_buffers();
                1
            }
            Err(_) => -2,
        }
    })
}

#[no_mangle]
pub extern "C" fn sim_get_map_meta_ptr() -> *const f32 {
    STATE.with(|cell| cell.borrow().map_meta_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_get_map_cells_ptr() -> *const f32 {
    STATE.with(|cell| cell.borrow().map_cell_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_get_map_cells_len() -> u32 {
    STATE.with(|cell| cell.borrow().map_cell_buf.len() as u32)
}

#[no_mangle]
pub extern "C" fn sim_set_map_cell(
    gx: i32,
    gy: i32,
    height: f32,
    cliff_level: u32,
    walkable: u32,
    buildable: u32,
    terrain_type: u32,
) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        if gx < 0 || gy < 0 {
            return;
        }
        let cell_data = sim_core::map::MapCell {
            height: Fx::from_f32(height),
            cliff_level: cliff_level.min(255) as u8,
            walkable: walkable != 0,
            buildable: buildable != 0,
            terrain_type: terrain_type.min(255) as u8,
        };
        st.sim.map.set_cell(gx as usize, gy as usize, cell_data);
        st.sync_map_buffers();
    });
}

#[no_mangle]
pub extern "C" fn sim_load_map_json(len: u32) -> i32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let n = (len as usize).min(TEXT_BUF_CAP);
        let Ok(json) = std::str::from_utf8(&st.text_in_buf[..n]) else {
            return -1;
        };
        let owned = json.to_string();
        match sim_core::map::MapData::from_json(&owned) {
            Ok(m) => {
                st.sim.load_map(m);
                st.sync_map_buffers();
                1
            }
            Err(_) => -2,
        }
    })
}

#[no_mangle]
pub extern "C" fn sim_export_map_json_len() -> u32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        st.map_json_buf = st.sim.map.to_json().into_bytes();
        st.map_json_buf.len() as u32
    })
}

#[no_mangle]
pub extern "C" fn sim_export_map_json_ptr() -> *const u8 {
    STATE.with(|cell| cell.borrow().map_json_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_load_triggers_json(len: u32) -> i32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let n = (len as usize).min(TEXT_BUF_CAP);
        let Ok(json) = std::str::from_utf8(&st.text_in_buf[..n]) else {
            return -1;
        };
        let owned = json.to_string();
        match sim_core::scripting::TriggerEngine::from_json(&owned) {
            Ok(eng) => {
                st.sim.triggers = eng;
                1
            }
            Err(_) => -2,
        }
    })
}

#[no_mangle]
pub extern "C" fn sim_load_script(len: u32) -> i32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let n = (len as usize).min(TEXT_BUF_CAP);
        let Ok(src) = std::str::from_utf8(&st.text_in_buf[..n]) else {
            return -1;
        };
        let owned = src.to_string();
        match st.sim.script_vm.load_source(&owned) {
            Ok(()) => 1,
            Err(_) => -2,
        }
    })
}

#[no_mangle]
pub extern "C" fn sim_get_banner_len() -> u32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        st.banner_buf = st.sim.banner_text.clone().into_bytes();
        st.banner_buf.len() as u32
    })
}

#[no_mangle]
pub extern "C" fn sim_get_banner_ptr() -> *const u8 {
    STATE.with(|cell| cell.borrow().banner_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_set_fog_enabled(enabled: u32) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        st.sim.fog_enabled = enabled != 0;
        if st.sim.fog_enabled {
            let map = st.sim.map.clone();
            let alliances = st.sim.alliances;
            let units = st.sim.units.clone();
            let buildings = st.sim.buildings.clone();
            st.sim.fog.update(&map, &units, &buildings, &alliances);
        }
        st.sync_dynamic_buffers();
    });
}

#[no_mangle]
pub extern "C" fn sim_set_viewer_team(team: u32) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        st.sim.viewer_team = (team.min(7)) as u8;
        st.sync_dynamic_buffers();
    });
}

#[no_mangle]
pub extern "C" fn sim_get_fog_len() -> u32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let viewer = st.sim.viewer_team;
        let data = st.sim.fog.team_grid(viewer).to_vec();
        st.fog_buf = data;
        st.fog_buf.len() as u32
    })
}

#[no_mangle]
pub extern "C" fn sim_get_fog_ptr() -> *const u8 {
    STATE.with(|cell| cell.borrow().fog_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_get_replay_json_len() -> u32 {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        st.replay_json_buf = st.sim.command_log.to_json().into_bytes();
        st.replay_json_buf.len() as u32
    })
}

#[no_mangle]
pub extern "C" fn sim_get_replay_json_ptr() -> *const u8 {
    STATE.with(|cell| cell.borrow().replay_json_buf.as_ptr())
}

#[no_mangle]
pub extern "C" fn sim_set_alliance(a: u32, b: u32, allied: u32) {
    STATE.with(|cell| {
        cell.borrow_mut()
            .sim
            .set_alliance(a as u8, b as u8, allied != 0);
    });
}
