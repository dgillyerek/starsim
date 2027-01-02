use crate::combat::find_unit_idx_by_id;
use crate::economy::{find_building_idx_by_id, find_node_idx_by_id};
use crate::fixed::Fx;
use crate::terrain::{is_cliff_blocked, terrain_height};
use crate::types::{
    AttackPhase, Building, BuildingKind, Faction, Order, SimEvent, SimEventKind, TeamEconomy,
    UnitKind, ZoneKind, ARENA_HALF_H, ARENA_HALF_W, AXIOM_CAPACITOR_BUILD_RADIUS,
    AXIOM_HQ_BUILD_RADIUS, AXIOM_PYLON_BUILD_RADIUS, AXIOM_UNIT_RELAY_BUILD_RADIUS,
    CANCEL_BUILD_REFUND_PCT, CONSTRUCT_START_HP_PCT, SUPPLY_MAX, TRAIN_QUEUE_CAP,
    XENOVIR_HQ_BLOOM_RADIUS, XENOVIR_SUPPLY_BLOOM_RADIUS, XENOVIR_TENDRIL_BLOOM_RADIUS,
};
use crate::Simulation;

/// Stair run sits in front of the Drop Armory door and extends past the body radius.
fn stair_corridor_hits(
    team: u8,
    ax: Fx,
    ay: Fx,
    ar: Fx,
    bx: Fx,
    by: Fx,
    br: Fx,
) -> bool {
    let facing = if team == 0 { Fx::ONE } else { Fx::ZERO.sub(Fx::ONE) };
    let dx = bx.sub(ax);
    let dy = by.sub(ay);
    let along = dx.mul(facing);
    // Door lateral offset is -0.10 * radius in world Z for team 0, flipped for team 1.
    let door_lat = if team == 0 {
        Fx::ZERO.sub(ar.mul(Fx::from_ratio(10, 100)))
    } else {
        ar.mul(Fx::from_ratio(10, 100))
    };
    let lat = dy.sub(door_lat).abs();
    let along_min = ar.mul(Fx::from_ratio(55, 100));
    let along_max = ar.mul(Fx::from_ratio(161, 100)).add(br).add(Fx::from_ratio(20, 100));
    let half_w = ar.mul(Fx::from_ratio(36, 100)).add(br);
    along.0 >= along_min.0 && along.0 <= along_max.0 && lat.0 <= half_w.0
}

impl Simulation {
    /// True if `(x, y)` is currently visible to `team` (or its allies), matching `FogOfWar`.
    /// When fog is disabled (or on tick 0 before the first `step()`), checks live unit/building sight directly.
    pub fn has_vision_at(&self, team: u8, x: Fx, y: Fx) -> bool {
        if self.fog_enabled && self.tick > 0 {
            return self.fog.is_visible_to(team, &self.map, x, y);
        }
        let ti = (team as usize).min(crate::fog::MAX_TEAMS - 1);
        let team_mask = self.alliances[ti] | (1u8 << ti);
        let (tgx, tgy) = self.map.world_to_cell(x, y);
        let target_cliff = self.map.cells[self.map.idx(tgx as usize, tgy as usize)].cliff_level;

        for u in &self.units {
            if !u.alive {
                continue;
            }
            let ut = (u.team as usize).min(crate::fog::MAX_TEAMS - 1);
            if (team_mask & (1u8 << ut)) == 0 {
                continue;
            }
            let sight = u.kind.stats().aggro_range.add(Fx::from_int(3));
            if !Fx::within_dist(u.x.sub(x), u.y.sub(y), sight) {
                continue;
            }
            let (ogx, ogy) = self.map.world_to_cell(u.x, u.y);
            let obs_cliff = self.map.cells[self.map.idx(ogx as usize, ogy as usize)].cliff_level;
            if target_cliff > obs_cliff && !Fx::within_dist(u.x.sub(x), u.y.sub(y), Fx::from_int(2))
            {
                continue;
            }
            return true;
        }
        for b in &self.buildings {
            if !b.alive {
                continue;
            }
            let bt = (b.team as usize).min(crate::fog::MAX_TEAMS - 1);
            if (team_mask & (1u8 << bt)) == 0 {
                continue;
            }
            let sight = b.radius.add(Fx::from_int(9));
            if !Fx::within_dist(b.x.sub(x), b.y.sub(y), sight) {
                continue;
            }
            let (ogx, ogy) = self.map.world_to_cell(b.x, b.y);
            let obs_cliff = self.map.cells[self.map.idx(ogx as usize, ogy as usize)].cliff_level;
            if target_cliff > obs_cliff && !Fx::within_dist(b.x.sub(x), b.y.sub(y), Fx::from_int(2))
            {
                continue;
            }
            return true;
        }
        false
    }

    /// True if `(x, y)` lies inside a friendly Axiom Mesh-Link build field.
    pub fn has_axiom_mesh_field_at(&self, team: u8, x: Fx, y: Fx) -> bool {
        for b in &self.buildings {
            if !b.is_operational() || b.team != team {
                continue;
            }
            let radius = match b.kind {
                BuildingKind::CommandHQ if b.faction == Faction::Axiom => AXIOM_HQ_BUILD_RADIUS,
                BuildingKind::AxiomSupplyCapacitor => AXIOM_CAPACITOR_BUILD_RADIUS,
                BuildingKind::SiphonPylon => AXIOM_PYLON_BUILD_RADIUS,
                _ => continue,
            };
            if Fx::within_dist(b.x.sub(x), b.y.sub(y), radius) {
                return true;
            }
        }
        for u in &self.units {
            if !u.alive || u.team != team {
                continue;
            }
            let is_relay = (u.kind == UnitKind::Tessera && u.form_mode == 1)
                || u.kind == UnitKind::SanctumWarden;
            if is_relay && Fx::within_dist(u.x.sub(x), u.y.sub(y), AXIOM_UNIT_RELAY_BUILD_RADIUS) {
                return true;
            }
        }
        false
    }

    /// True if `(x, y)` is covered by active friendly Xenovir BioBloom.
    pub fn has_xenovir_biobloom_at(&self, team: u8, x: Fx, y: Fx) -> bool {
        for b in &self.buildings {
            if !b.is_operational() || b.team != team {
                continue;
            }
            let radius = match b.kind {
                BuildingKind::CommandHQ if b.faction == Faction::Xenovir => XENOVIR_HQ_BLOOM_RADIUS,
                BuildingKind::XenovirSupplyNode => XENOVIR_SUPPLY_BLOOM_RADIUS,
                BuildingKind::BloomTendril => XENOVIR_TENDRIL_BLOOM_RADIUS,
                _ => continue,
            };
            if Fx::within_dist(b.x.sub(x), b.y.sub(y), radius) {
                return true;
            }
        }
        for z in &self.zones {
            if z.kind == ZoneKind::BioBloom
                && z.team == team
                && Fx::within_dist(z.x.sub(x), z.y.sub(y), z.radius)
            {
                return true;
            }
        }
        false
    }

    /// Checks each faction's unique placement authority rule.
    pub fn faction_placement_allowed(&self, team: u8, kind: BuildingKind, x: Fx, y: Fx) -> bool {
        match self.team_faction(team) {
            Faction::Vanguard => self.has_vision_at(team, x, y),
            Faction::Axiom => {
                !kind.requires_mesh_link_field() || self.has_axiom_mesh_field_at(team, x, y)
            }
            Faction::Xenovir => self.has_xenovir_biobloom_at(team, x, y),
        }
    }

    pub(crate) fn step_construction(&mut self) {
        let b_len = self.buildings.len();
        for bi in 0..b_len {
            if !self.buildings[bi].alive || self.buildings[bi].is_complete() {
                continue;
            }
            let bid = self.buildings[bi].id;
            let team = self.buildings[bi].team;
            let kind = self.buildings[bi].kind;
            let bx = self.buildings[bi].x;
            let by = self.buildings[bi].y;
            let br = self.buildings[bi].radius;

            // Phase 1: Axiom sites require a FabricatorDrone to arrive and seed the beacon.
            if !self.buildings[bi].build_seeded {
                let builder_ok = self.buildings[bi].builder_id.and_then(|uid| {
                    find_unit_idx_by_id(&self.units, uid).filter(|&ui| {
                        let u = &self.units[ui];
                        u.alive
                            && u.team == team
                            && (matches!(u.order, Order::Build { building_id } if building_id == bid)
                                || (u.exiting_building_id == Some(bid)
                                    && matches!(u.pending_exit_order, Order::Build { building_id } if building_id == bid)))
                    })
                });
                if builder_ok.is_none() {
                    self.buildings[bi].builder_id = None;
                    continue;
                }
                let ui = builder_ok.unwrap();
                if self.units[ui].exiting_building_id == Some(bid) {
                    continue;
                }
                let ur = self.units[ui].kind.stats().radius;
                let arrive = br.add(ur).add(Fx::from_ratio(55, 100));
                if !Fx::within_dist(self.units[ui].x.sub(bx), self.units[ui].y.sub(by), arrive) {
                    continue;
                }
                // Drone arrived: seed beacon and release immediately to self-compile.
                self.buildings[bi].build_seeded = true;
                self.buildings[bi].builder_id = None;
                self.units[ui].order = Order::Idle;
                if !self.units[ui].order_queue.is_empty() {
                    let next = self.units[ui].order_queue.remove(0);
                    self.apply_order(ui, next);
                }
            }

            // Phase 2: Self-construction sustain check per faction.
            match self.buildings[bi].faction {
                Faction::Vanguard => {
                    // Orbital drop-pod unfolds automatically once called down.
                }
                Faction::Axiom => {
                    if kind.requires_mesh_link_field()
                        && !self.has_axiom_mesh_field_at(team, bx, by)
                    {
                        continue;
                    }
                }
                Faction::Xenovir => {
                    if !self.has_xenovir_biobloom_at(team, bx, by) {
                        continue;
                    }
                }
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
            }
        }
    }


    pub(crate) fn team_faction(&self, team: u8) -> Faction {
        if team == 0 {
            self.player_faction
        } else {
            self.enemy_faction
        }
    }

    pub(crate) fn matching_producer_exists(&self, team: u8, producer: BuildingKind) -> bool {
        self.buildings
            .iter()
            .any(|b| b.is_operational() && b.team == team && b.kind == producer)
    }

    pub(crate) fn building_accepts_unit(&self, building: &Building, kind: UnitKind) -> bool {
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

    pub(crate) fn pick_global_producer(&self, team: u8, kind: UnitKind) -> Option<usize> {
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

    pub(crate) fn queue_unit_on_building(&mut self, team: u8, bi: usize, kind: UnitKind) -> bool {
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

    pub(crate) fn placement_blocked(&self, team: u8, x: Fx, y: Fx, radius: Fx) -> bool {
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
            if b.kind == BuildingKind::DropArmory && stair_corridor_hits(b.team, b.x, b.y, b.radius, x, y, radius) {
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
        for u in &self.units {
            if !u.alive {
                continue;
            }
            let min_d = radius.add(u.kind.stats().radius);
            if Fx::within_dist(u.x.sub(x), u.y.sub(y), min_d)
                && (self.is_enemy(team, u.team) || matches!(u.order, Order::HoldPosition))
            {
                return true;
            }
        }
        false
    }

    fn displace_units_for_building(&mut self, building_id: u32) {
        let Some(bi) = find_building_idx_by_id(&self.buildings, building_id) else {
            return;
        };
        let bx = self.buildings[bi].x;
        let by = self.buildings[bi].y;
        let br = self.buildings[bi].radius;
        let bteam = self.buildings[bi].team;
        let u_len = self.units.len();
        for i in 0..u_len {
            if !self.units[i].alive
                || self.is_enemy(bteam, self.units[i].team)
                || matches!(self.units[i].order, Order::HoldPosition)
            {
                continue;
            }
            let ur = self.units[i].kind.stats().radius;
            if !Fx::within_dist(self.units[i].x.sub(bx), self.units[i].y.sub(by), br.add(ur)) {
                continue;
            }
            let (exit_x, exit_y) = crate::building_exits::choose_displacement_exit(
                self.units[i].x,
                self.units[i].y,
                self.units[i].id,
                ur,
                &self.buildings[bi],
                &self.buildings,
                &self.obstacles,
                &self.resources,
                &self.map,
            );
            let pending = if self.units[i].is_exiting_building() {
                self.units[i].pending_exit_order
            } else {
                match self.units[i].order {
                    Order::Idle => Order::Idle,
                    Order::Move { x, y }
                        if Fx::within_dist(x.sub(bx), y.sub(by), br.add(ur)) =>
                    {
                        Order::Idle
                    }
                    Order::AttackMove { x, y }
                        if Fx::within_dist(x.sub(bx), y.sub(by), br.add(ur)) =>
                    {
                        Order::Idle
                    }
                    other => other,
                }
            };
            let u = &mut self.units[i];
            u.exiting_building_id = Some(building_id);
            u.exit_target_x = exit_x;
            u.exit_target_y = exit_y;
            u.exit_wait_ticks = 0;
            // Subtract 1 to avoid the spawn_turn_hold stall check in steering.rs.
            u.exit_ticks_left = crate::economy::BUILDING_EXIT_TIMEOUT_TICKS.saturating_sub(1);
            u.pending_exit_order = pending;
            u.pending_auto_gather = false;
            u.order = Order::Move {
                x: exit_x,
                y: exit_y,
            };
            u.attack_phase = AttackPhase::Ready;
        }
    }

    fn drop_armory_stairs_blocked(&self, team: u8, x: Fx, y: Fx, radius: Fx) -> bool {
        for b in &self.buildings {
            if b.alive && stair_corridor_hits(team, x, y, radius, b.x, b.y, b.radius) {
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
        if let Some(req) = kind.tech_requirement() {
            let has_tech = self
                .buildings
                .iter()
                .any(|b| b.is_operational() && b.team == team && b.kind == req);
            if !has_tech {
                return false;
            }
        }
        let Some((ca, cf, cr)) = kind.construct_cost() else {
            return false;
        };
        let stats = kind.stats(faction);
        let cx = x.clamp(ARENA_HALF_W.neg(), ARENA_HALF_W);
        let cy = y.clamp(ARENA_HALF_H.neg(), ARENA_HALF_H);
        if self.placement_blocked(team, cx, cy, stats.radius) {
            return false;
        }
        if kind == BuildingKind::DropArmory && self.drop_armory_stairs_blocked(team, cx, cy, stats.radius) {
            return false;
        }
        if !self.faction_placement_allowed(team, kind, cx, cy) {
            return false;
        }
        let needs_worker = kind.requires_worker_seed();
        let worker_idx = if needs_worker {
            let Some(idx) = self.pick_builder(team, worker_ids, cx, cy) else {
                return false;
            };
            Some(idx)
        } else {
            None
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
        let builder_id = worker_idx.map(|idx| self.units[idx].id);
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
            builder_id,
            build_seeded: !needs_worker,
            rally_set: false,
            rally_x: cx,
            rally_y: cy,
            rally_node_id: None,
            weapon_cooldown: 0,
            turret_target_id: 0,
            attack_flash_ticks: 0,
            nav_stamped: true,
        });
        self.map.stamp_building(cx, cy, stats.radius, true);
        if let Some(idx) = worker_idx {
            self.assign_build_order(idx, bid, false);
        }
        self.displace_units_for_building(bid);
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
        self.buildings[bi].nav_stamped = false;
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
            || self.buildings[bi].build_seeded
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

    pub(crate) fn release_dead_building_footprints(&mut self) {
        let b_len = self.buildings.len();
        for bi in 0..b_len {
            if self.buildings[bi].alive || !self.buildings[bi].nav_stamped {
                continue;
            }
            let bx = self.buildings[bi].x;
            let by = self.buildings[bi].y;
            let br = self.buildings[bi].radius;
            self.map.stamp_building(bx, by, br, false);
            self.buildings[bi].nav_stamped = false;
            self.buildings[bi].turret_target_id = 0;
        }
    }

    /// Team 1 places a faction supply building when the army is close to the cap.
    pub(crate) fn try_ai_build_supply(&mut self) {
        if self.tick % 60 != 35 {
            return;
        }
        let faction = self.enemy_faction;
        let kind = BuildingKind::supply_for(faction);
        let supply_count = self
            .buildings
            .iter()
            .filter(|b| b.alive && b.team == 1 && b.kind == kind)
            .count();
        if supply_count >= 4 {
            return;
        }
        let used = self.supply_used(1);
        let cap = self.supply_cap(1);
        if used + 4 < cap {
            return;
        }
        let Some((ca, cf, cr)) = kind.construct_cost() else {
            return;
        };
        if self.economies[1].alloy < ca + 50
            || self.economies[1].flux < cf
            || self.economies[1].resonance < cr
        {
            return;
        }
        let hq = self
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 1 && b.kind == BuildingKind::CommandHQ);
        let Some(hq) = hq else {
            return;
        };
        let hx = hq.x;
        let hy = hq.y;
        let toward = if hx.0 > 0 { -1 } else { 1 };
        let offsets = [
            (-toward * 5, 4),
            (-toward * 5, -4),
            (-toward * 7, 0),
            (-toward * 3, 7),
            (-toward * 3, -7),
            (toward * 3, 6),
        ];
        let start = (self.tick / 60) as usize % offsets.len();
        for i in 0..offsets.len() {
            let (ox, oy) = offsets[(start + i) % offsets.len()];
            let x = hx.add(Fx::from_int(ox));
            let y = hy.add(Fx::from_int(oy));
            if self.cmd_build(1, kind as u8, x, y) {
                return;
            }
        }
    }

    /// Team 1 builds faction turrets near HQ / expansions when threatened or after opening tech.
    pub(crate) fn try_ai_build_turret(&mut self) {
        if self.tick % 60 != 20 {
            return;
        }
        let faction = self.enemy_faction;
        let kind = BuildingKind::turret_for(faction);
        let turret_count = self
            .buildings
            .iter()
            .filter(|b| b.alive && b.team == 1 && b.kind == kind)
            .count();
        if turret_count >= 3 {
            return;
        }
        let Some(req) = kind.tech_requirement() else {
            return;
        };
        let has_tech = self
            .buildings
            .iter()
            .any(|b| b.is_operational() && b.team == 1 && b.kind == req);
        if !has_tech {
            return;
        }
        let hq = self
            .buildings
            .iter()
            .find(|b| b.alive && b.team == 1 && b.kind == BuildingKind::CommandHQ);
        let Some(hq) = hq else {
            return;
        };
        let hx = hq.x;
        let hy = hq.y;
        let threatened = self.units.iter().any(|u| {
            u.alive
                && u.team == 0
                && !u.kind.is_harvester()
                && Fx::within_dist(u.x.sub(hx), u.y.sub(hy), Fx::from_int(22))
        });
        let expansion_threat = self.buildings.iter().any(|b| {
            if !b.alive || b.team != 1 {
                return false;
            }
            self.units.iter().any(|u| {
                u.alive
                    && u.team == 0
                    && !u.kind.is_harvester()
                    && Fx::within_dist(u.x.sub(b.x), u.y.sub(b.y), Fx::from_int(16))
            })
        });
        if !threatened && !expansion_threat && self.tick < 1500 {
            return;
        }
        if turret_count >= 1 && !threatened && !expansion_threat && self.tick < 2400 {
            return;
        }
        let Some((ca, cf, cr)) = kind.construct_cost() else {
            return;
        };
        if self.economies[1].alloy < ca + 80
            || self.economies[1].flux < cf
            || self.economies[1].resonance < cr
        {
            return;
        }
        let toward = if hx.0 > 0 { -1 } else { 1 };
        let offsets = [
            (toward * 6, 5),
            (toward * 6, -5),
            (toward * 4, 8),
            (toward * 4, -8),
            (toward * 8, 0),
            (-toward * 5, 6),
        ];
        let start = (self.tick / 60) as usize % offsets.len();
        for i in 0..offsets.len() {
            let (ox, oy) = offsets[(start + i) % offsets.len()];
            let x = hx.add(Fx::from_int(ox));
            let y = hy.add(Fx::from_int(oy));
            if self.cmd_build(1, kind as u8, x, y) {
                return;
            }
        }
    }

}
