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
pub const BUILDING_STRIDE: usize = 20;
pub const TRAIN_QUEUE_CAP: usize = 6;
pub const INPUT_SCRATCH_CAP: usize = 1024;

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
    arena_buf: [f32; 6],
    economy_buf: [i32; 16],
    stats_buf: [u32; 8],
    input_scratch: [u32; INPUT_SCRATCH_CAP],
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
            arena_buf: [
                ARENA_HALF_W.to_f32(),
                ARENA_HALF_H.to_f32(),
                BASIN_EDGE_X.to_f32(),
                PLATEAU_EDGE_X.to_f32(),
                RAMP_Y_MIN.to_f32(),
                RAMP_Y_MAX.to_f32(),
            ],
            economy_buf: [0; 16],
            stats_buf: [0; 8],
            input_scratch: [0; INPUT_SCRATCH_CAP],
        };
        s.sync_static_buffers();
        s.sync_dynamic_buffers();
        s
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
        for u in &self.sim.units {
            if !u.alive {
                continue;
            }
            let stats = u.kind.stats();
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

#[no_mangle]
pub extern "C" fn sim_cmd_move(team: u32, count: u32, x: f32, y: f32) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ids = st.read_scratch_ids(count);
        st.sim.cmd_move(team as u8, &ids, Fx::from_f32(x), Fx::from_f32(y));
    });
}

#[no_mangle]
pub extern "C" fn sim_cmd_attack_move(team: u32, count: u32, x: f32, y: f32) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ids = st.read_scratch_ids(count);
        st.sim
            .cmd_attack_move(team as u8, &ids, Fx::from_f32(x), Fx::from_f32(y));
    });
}

#[no_mangle]
pub extern "C" fn sim_cmd_attack_target(team: u32, count: u32, target_id: u32) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ids = st.read_scratch_ids(count);
        st.sim.cmd_attack_target(team as u8, &ids, target_id);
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
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ids = st.read_scratch_ids(count);
        st.sim.cmd_gather(team as u8, &ids, node_id);
        st.sync_dynamic_buffers();
    });
}

#[no_mangle]
pub extern "C" fn sim_cmd_attack_building(team: u32, count: u32, building_id: u32) {
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ids = st.read_scratch_ids(count);
        st.sim.cmd_attack_building(team as u8, &ids, building_id);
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
    STATE.with(|cell| {
        let mut st = cell.borrow_mut();
        let ok = st
            .sim
            .cmd_build(team as u8, building_kind as u8, Fx::from_f32(x), Fx::from_f32(y));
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
