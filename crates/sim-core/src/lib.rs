pub mod combat;
pub mod fixed;
pub mod scenarios;
pub mod spatial;
pub mod steering;
pub mod terrain;
pub mod types;

use combat::{apply_damage, empty_intent, find_unit_idx_by_id, step_combat_and_orders};
use fixed::Fx;
use scenarios::{setup_matchup, step_ai_director};
use spatial::SpatialGrid;
use steering::{MoveIntent, step_movement};
use terrain::terrain_height;
use types::{
    ARENA_HALF_H, ARENA_HALF_W, AttackPhase, Faction, GroundZone, MeshLink, Obstacle, Order,
    Projectile, ScenarioState, SimEvent, SimEventKind, TuningParams, Unit, UnitKind, ZoneKind,
};

pub struct Simulation {
    pub tick: u32,
    pub player_faction: Faction,
    pub enemy_faction: Faction,
    pub seed: u32,
    pub units: Vec<Unit>,
    pub projectiles: Vec<Projectile>,
    pub obstacles: Vec<Obstacle>,
    pub zones: Vec<GroundZone>,
    pub mesh_links: Vec<MeshLink>,
    pub events: Vec<SimEvent>,
    pub tuning: TuningParams,
    pub kill_counts: [u32; 2],
    pub scenario_state: ScenarioState,
    next_unit_id: u32,
    next_proj_id: u32,
    grid: SpatialGrid,
    intents: Vec<MoveIntent>,
    scratch_neighbors: Vec<usize>,
}

impl Simulation {
    pub fn new(player_faction: u32, enemy_faction: u32, seed: u32) -> Self {
        let mut sim = Self {
            tick: 0,
            player_faction: Faction::from_u32(player_faction),
            enemy_faction: Faction::from_u32(enemy_faction),
            seed,
            units: Vec::with_capacity(256),
            projectiles: Vec::with_capacity(128),
            obstacles: Vec::with_capacity(8),
            zones: Vec::with_capacity(48),
            mesh_links: Vec::with_capacity(128),
            events: Vec::with_capacity(256),
            tuning: TuningParams::default(),
            kill_counts: [0, 0],
            scenario_state: ScenarioState::Playing,
            next_unit_id: 1,
            next_proj_id: 1,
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
        self.kill_counts = [0, 0];
        self.scenario_state = ScenarioState::Playing;
        self.next_proj_id = 1;
        setup_matchup(
            self.player_faction,
            self.enemy_faction,
            seed,
            &mut self.units,
            &mut self.obstacles,
            &mut self.next_unit_id,
        );
        self.intents.resize(self.units.len(), empty_intent());
    }

    pub fn step(&mut self) {
        self.events.clear();
        self.tick = self.tick.wrapping_add(1);

        if self.intents.len() != self.units.len() {
            self.intents.resize(self.units.len(), empty_intent());
        }

        if let Some((ai_ability_ids, tx, ty)) =
            step_ai_director(self.tick, &mut self.units, &self.tuning)
        {
            self.cmd_ability(1, &ai_ability_ids, tx, ty);
        }

        self.grid.rebuild(&self.units);

        step_combat_and_orders(
            self.tick,
            &mut self.units,
            &mut self.projectiles,
            &mut self.zones,
            &mut self.mesh_links,
            &mut self.next_unit_id,
            &mut self.next_proj_id,
            &self.grid,
            &self.tuning,
            &mut self.events,
            &mut self.intents,
            &mut self.scratch_neighbors,
            &mut self.kill_counts,
        );

        step_movement(
            &mut self.units,
            &self.intents,
            &self.grid,
            &self.obstacles,
            &self.tuning,
            &mut self.scratch_neighbors,
        );

        let (p0, p1) = self.alive_counts();
        if p0 == 0 && p1 > 0 {
            self.scenario_state = ScenarioState::Defeat;
        } else if p1 == 0 && p0 > 0 {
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
        }
        for p in &self.projectiles {
            mix(p.id as u64);
            mix(p.x.raw() as u32 as u64);
            mix(p.y.raw() as u32 as u64);
        }
        h
    }

    pub fn cmd_move(&mut self, team: u8, unit_ids: &[u32], x: Fx, y: Fx) {
        let cx = x.clamp(ARENA_HALF_W.neg(), ARENA_HALF_W);
        let cy = y.clamp(ARENA_HALF_H.neg(), ARENA_HALF_H);
        let cancel_bs = self.tuning.allow_backswing_cancel;
        for &id in unit_ids {
            if let Some(idx) = find_unit_idx_by_id(&self.units, id) {
                let u = &mut self.units[idx];
                if u.alive && u.team == team {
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
    }

    pub fn cmd_attack_move(&mut self, team: u8, unit_ids: &[u32], x: Fx, y: Fx) {
        let cx = x.clamp(ARENA_HALF_W.neg(), ARENA_HALF_W);
        let cy = y.clamp(ARENA_HALF_H.neg(), ARENA_HALF_H);
        let cancel_bs = self.tuning.allow_backswing_cancel;
        for &id in unit_ids {
            if let Some(idx) = find_unit_idx_by_id(&self.units, id) {
                let u = &mut self.units[idx];
                if u.alive && u.team == team {
                    u.order = Order::AttackMove { x: cx, y: cy };
                    if cancel_bs && matches!(u.attack_phase, AttackPhase::Backswing { .. }) {
                        u.attack_phase = AttackPhase::Ready;
                    }
                }
            }
        }
    }

    pub fn cmd_attack_target(&mut self, team: u8, unit_ids: &[u32], target_id: u32) {
        for &id in unit_ids {
            if let Some(idx) = find_unit_idx_by_id(&self.units, id) {
                let u = &mut self.units[idx];
                if u.alive && u.team == team {
                    u.order = Order::AttackTarget { target_id };
                }
            }
        }
    }

    pub fn cmd_stop(&mut self, team: u8, unit_ids: &[u32]) {
        let cancel_bs = self.tuning.allow_backswing_cancel;
        for &id in unit_ids {
            if let Some(idx) = find_unit_idx_by_id(&self.units, id) {
                let u = &mut self.units[idx];
                if u.alive && u.team == team {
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
                let u = &mut self.units[idx];
                if u.alive && u.team == team {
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
                let u = &mut self.units[idx];
                if u.alive && u.team == team {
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
            let cd = kind.stats().ability_cooldown_ticks;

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
                    let mut nx = old_x.add(dir_x.mul(dash_dist)).clamp(ARENA_HALF_W.sub(r).neg(), ARENA_HALF_W.sub(r));
                    let mut ny = old_y.add(dir_y.mul(dash_dist)).clamp(ARENA_HALF_H.sub(r).neg(), ARENA_HALF_H.sub(r));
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

                UnitKind::RazorMite => {}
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
                if e.alive && e.team != src_team && Fx::within_dist(e.x.sub(nx), e.y.sub(ny), nova_r) {
                    hit_indices.push(ei);
                }
            }
            for ei in hit_indices {
                apply_damage(
                    ei,
                    Fx::from_int(36),
                    &mut self.units,
                    &mut self.events,
                    &mut self.kill_counts,
                );
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_fixed_point_math() {
        let a = Fx::from_int(3);
        let b = Fx::from_ratio(5, 2);
        assert_eq!(a.mul(b), Fx::from_ratio(15, 2));
        assert_eq!(Fx::len(Fx::from_int(3), Fx::from_int(4)), Fx::from_int(5));
    }

    #[test]
    fn test_sector09_terrain_ramps_and_cliffs() {
        assert_eq!(terrain_height(Fx::ZERO, Fx::ZERO), Fx::ZERO);
        assert_eq!(terrain_height(Fx::from_int(-24), Fx::ZERO), Fx::from_ratio(24, 10));
        assert_eq!(terrain_height(Fx::from_int(24), Fx::ZERO), Fx::from_ratio(24, 10));
        // Mid-ramp (x = 17.0, y = 8.0) should be half height = 1.2
        let mid_h = terrain_height(Fx::from_int(17), Fx::from_int(8));
        assert_eq!(mid_h, Fx::from_ratio(12, 10));
        assert!(!terrain::is_cliff_blocked(Fx::from_int(17), Fx::from_int(8)));
        assert!(terrain::is_cliff_blocked(Fx::from_int(17), Fx::ZERO));
    }

    #[test]
    fn test_valkyrie_piercing_rail_beam() {
        let mut sim = Simulation::new(0, 2, 1);
        sim.units.clear();
        sim.obstacles.clear();

        sim.units.push(Unit::new(1, 0, UnitKind::Valkyrie, Fx::ZERO, Fx::ZERO, Fx::ZERO, 0));
        let mut e1 = Unit::new(2, 1, UnitKind::MawLeviathan, Fx::from_int(4), Fx::ZERO, Fx::ZERO, 2048);
        e1.order = Order::HoldPosition;
        let mut e2 = Unit::new(3, 1, UnitKind::MawLeviathan, Fx::from_int(8), Fx::ZERO, Fx::ZERO, 2048);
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
        let linked = sim.units.iter().filter(|u| u.team == 0 && u.mesh_links > 0).count();
        assert!(linked >= 10, "Axiom starting squad should form mesh links");
        assert!(!sim.mesh_links.is_empty());
    }

    #[test]
    fn test_xenovir_bio_bloom_zone_and_pounce() {
        let mut sim = Simulation::new(2, 0, 11);
        // Nyx Lasher on West plateau near cliff at (-20, 0) pounces across cliff to (-13, 0)
        let nyx_id = sim.units.iter().find(|u| u.team == 0 && u.kind == UnitKind::NyxLasher).unwrap().id;
        sim.cmd_move(0, &[nyx_id], Fx::from_int(-20), Fx::ZERO);
        for _ in 0..20 {
            sim.step();
        }
        sim.cmd_ability(0, &[nyx_id], Fx::from_int(-13), Fx::ZERO);
        let u = sim.units.iter().find(|u| u.id == nyx_id).unwrap();
        assert!(u.pounce_ticks > 0);
        assert!(u.x > Fx::from_int(-17), "Shadow Pounce should leap past cliff ridge");

        // Vesper Spore Surge spawns a BioBloom zone
        let vesper_id = sim.units.iter().find(|u| u.team == 0 && u.kind == UnitKind::VesperSlinger).unwrap().id;
        sim.cmd_ability(0, &[vesper_id], Fx::ZERO, Fx::ZERO);
        assert!(!sim.zones.is_empty());
    }

    #[test]
    fn test_3race_bit_exact_determinism() {
        let mut s1 = Simulation::new(0, 2, 4242);
        let mut s2 = Simulation::new(0, 2, 4242);
        let p_ids: Vec<u32> = s1.units.iter().filter(|u| u.team == 0).map(|u| u.id).collect();
        for tick in 0..600 {
            if tick == 20 {
                s1.cmd_attack_move(0, &p_ids, Fx::ZERO, Fx::ZERO);
                s2.cmd_attack_move(0, &p_ids, Fx::ZERO, Fx::ZERO);
            }
            if tick == 140 {
                s1.cmd_ability(0, &p_ids, Fx::from_int(4), Fx::ZERO);
                s2.cmd_ability(0, &p_ids, Fx::from_int(4), Fx::ZERO);
            }
            s1.step();
            s2.step();
            assert_eq!(s1.state_hash(), s2.state_hash(), "Diverged at tick {}", tick);
        }
    }
}
