use crate::combat::find_unit_idx_by_id;
use crate::commands::SimCommand;
use crate::economy::{
    assign_harvester_at, find_building_idx_by_id, find_node_idx_by_id, release_harvester_claim,
};
use crate::fixed::Fx;
use crate::scenarios::launch_ai_attack_wave;
use crate::types::{AttackPhase, Order, ARENA_HALF_H, ARENA_HALF_W, ORDER_QUEUE_CAP};
use crate::Simulation;

impl Simulation {
    pub(crate) fn release_unit_harvest(&mut self, idx: usize) {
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

    pub(crate) fn try_enqueue_order(&mut self, idx: usize, order: Order, queued: bool) -> bool {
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

    pub(crate) fn release_builder_if(&mut self, idx: usize) {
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

    pub(crate) fn pick_builder(&self, team: u8, worker_ids: &[u32], x: Fx, y: Fx) -> Option<usize> {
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

    pub(crate) fn assign_build_order(&mut self, idx: usize, building_id: u32, queued: bool) {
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


    pub(crate) fn apply_order(&mut self, idx: usize, order: Order) {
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

    pub(crate) fn advance_idle_queues(&mut self) {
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

}

pub(crate) fn order_hash(order: Order) -> u64 {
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

