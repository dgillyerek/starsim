use crate::combat::{self, find_unit_idx_by_id};
use crate::fixed::Fx;
use crate::terrain::{self, terrain_height};
use crate::types::{
    AttackPhase, Faction, GroundZone, SimEvent, SimEventKind, UnitKind, ZoneKind, ARENA_HALF_H,
    ARENA_HALF_W,
};
use crate::Simulation;

impl Simulation {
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

                // Vanguard Vulcan: Anchor Barrage (spades lock, mortar fire-for-effect)
                UnitKind::Vulcan => {
                    let u = &mut self.units[idx];
                    u.buff_ticks = 240;
                    u.weapon_cooldown = 0;
                    u.ability_cooldown = cd;
                    self.events.push(SimEvent {
                        kind: SimEventKind::DashOrBuff,
                        team,
                        x: u.x,
                        y: u.y,
                        tx: u.x,
                        ty: u.y,
                        radius: Fx::from_ratio(16, 10),
                        value: Fx::from_int(5),
                    });
                }

                // Vanguard Argus: Faraday Overdrive (Mesh-Link disrupt + EMP buffer aura)
                UnitKind::Argus => {
                    let ux = self.units[idx].x;
                    let uy = self.units[idx].y;
                    let uz = self.units[idx].z;
                    let aura_r = Fx::from_ratio(34, 10);
                    {
                        let u = &mut self.units[idx];
                        u.buff_ticks = 300;
                        u.ability_cooldown = cd;
                    }
                    self.zones.push(GroundZone {
                        kind: ZoneKind::FaradayAura,
                        team,
                        x: ux,
                        y: uy,
                        z: uz,
                        radius: aura_r,
                        ticks_left: 300,
                    });
                    self.grid.query_radius(ux, uy, aura_r.add(Fx::ONE), &mut self.scratch_neighbors);
                    self.scratch_neighbors.sort_unstable();
                    for &ni in &self.scratch_neighbors {
                        let unit = &mut self.units[ni];
                        if !unit.alive {
                            continue;
                        }
                        if !Fx::within_dist(unit.x.sub(ux), unit.y.sub(uy), aura_r) {
                            continue;
                        }
                        if unit.team == team {
                            unit.emp_silenced_ticks = 0;
                            unit.in_faraday_aura = true;
                        } else if unit.faction == Faction::Axiom {
                            unit.mesh_links = 0;
                            unit.buff_ticks = 0;
                        }
                    }
                    self.events.push(SimEvent {
                        kind: SimEventKind::EmpPulse,
                        team,
                        x: ux,
                        y: uy,
                        tx: ux,
                        ty: uy,
                        radius: aura_r,
                        value: Fx::from_int(6),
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

                // Axiom Prism Obelisk: Refraction Beam (escalating anti-armor focus + splash arcs)
                UnitKind::PrismObelisk => {
                    let u = &mut self.units[idx];
                    u.buff_ticks = 240;
                    u.weapon_cooldown = 0;
                    u.form_mode = 1;
                    u.ability_cooldown = cd;
                    self.events.push(SimEvent {
                        kind: SimEventKind::DashOrBuff,
                        team,
                        x: u.x,
                        y: u.y,
                        tx: u.x,
                        ty: u.y,
                        radius: Fx::from_ratio(18, 10),
                        value: Fx::from_int(7),
                    });
                }

                // Axiom Sanctum Warden: Harmonic Sanctuary (absorb fire + share shield charge)
                UnitKind::SanctumWarden => {
                    let ux = self.units[idx].x;
                    let uy = self.units[idx].y;
                    let uz = self.units[idx].z;
                    let aura_r = Fx::from_ratio(36, 10);
                    {
                        let u = &mut self.units[idx];
                        u.buff_ticks = 300;
                        u.ability_cooldown = cd;
                        let max_s = u.kind.stats().max_shield;
                        u.shield = u.shield.add(Fx::from_int(24)).min(max_s);
                    }
                    self.zones.push(GroundZone {
                        kind: ZoneKind::SanctuaryAura,
                        team,
                        x: ux,
                        y: uy,
                        z: uz,
                        radius: aura_r,
                        ticks_left: 300,
                    });
                    self.grid.query_radius(ux, uy, aura_r.add(Fx::ONE), &mut self.scratch_neighbors);
                    self.scratch_neighbors.sort_unstable();
                    for &ni in &self.scratch_neighbors {
                        let ally = &mut self.units[ni];
                        if !ally.alive || ally.team != team || ally.faction != Faction::Axiom {
                            continue;
                        }
                        if Fx::within_dist(ally.x.sub(ux), ally.y.sub(uy), aura_r) {
                            let max_s = ally.kind.stats().max_shield;
                            if max_s.0 > 0 {
                                ally.shield = ally.shield.add(Fx::from_int(18)).min(max_s);
                            }
                            ally.in_sanctuary_aura = true;
                        }
                    }
                    self.events.push(SimEvent {
                        kind: SimEventKind::DashOrBuff,
                        team,
                        x: ux,
                        y: uy,
                        tx: ux,
                        ty: uy,
                        radius: aura_r,
                        value: Fx::from_int(8),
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

                // Xenovir Umbra Bombard: Cauterize Volley (brace, mortar salvo, armor/shield melt)
                UnitKind::UmbraBombard => {
                    let u = &mut self.units[idx];
                    u.buff_ticks = 240;
                    u.weapon_cooldown = 0;
                    u.ability_cooldown = cd;
                    self.events.push(SimEvent {
                        kind: SimEventKind::DashOrBuff,
                        team,
                        x: u.x,
                        y: u.y,
                        tx: u.x,
                        ty: u.y,
                        radius: Fx::from_ratio(18, 10),
                        value: Fx::from_int(10),
                    });
                }

                // Xenovir Veil Cantor: Choir Resonance (restorative BioBloom + regen + Mesh-Link disrupt)
                UnitKind::VeilCantor => {
                    let ux = self.units[idx].x;
                    let uy = self.units[idx].y;
                    let uz = self.units[idx].z;
                    let aura_r = Fx::from_ratio(36, 10);
                    {
                        let u = &mut self.units[idx];
                        u.buff_ticks = 300;
                        u.ability_cooldown = cd;
                    }
                    self.zones.push(GroundZone {
                        kind: ZoneKind::BioBloom,
                        team,
                        x: ux,
                        y: uy,
                        z: uz,
                        radius: aura_r,
                        ticks_left: 300,
                    });
                    self.grid.query_radius(ux, uy, aura_r.add(Fx::ONE), &mut self.scratch_neighbors);
                    self.scratch_neighbors.sort_unstable();
                    for &ni in &self.scratch_neighbors {
                        let unit = &mut self.units[ni];
                        if !unit.alive {
                            continue;
                        }
                        if !Fx::within_dist(unit.x.sub(ux), unit.y.sub(uy), aura_r) {
                            continue;
                        }
                        if unit.team == team && unit.faction == Faction::Xenovir {
                            let max_hp = unit.kind.stats().max_hp;
                            unit.hp = unit.hp.add(Fx::from_int(14)).min(max_hp);
                            unit.in_bloom = true;
                        } else if unit.team != team && unit.faction == Faction::Axiom {
                            unit.mesh_links = 0;
                            unit.buff_ticks = 0;
                        }
                    }
                    self.events.push(SimEvent {
                        kind: SimEventKind::DashOrBuff,
                        team,
                        x: ux,
                        y: uy,
                        tx: ux,
                        ty: uy,
                        radius: aura_r,
                        value: Fx::from_int(9),
                    });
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
            self.grid.query_radius(ex, ey, emp_r.add(Fx::ONE), &mut self.scratch_neighbors);
            self.scratch_neighbors.sort_unstable();
            for &ni in &self.scratch_neighbors {
                let u = &mut self.units[ni];
                if !u.alive || u.team == src_team {
                    continue;
                }
                if Fx::within_dist(u.x.sub(ex), u.y.sub(ey), emp_r) {
                    if u.in_faraday_aura {
                        continue; // Argus Faraday cage buffers the EMP wave
                    }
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
            self.grid.query_radius(nx, ny, nova_r.add(Fx::ONE), &mut self.scratch_neighbors);
            self.scratch_neighbors.sort_unstable();
            let mut hit_indices = Vec::new();
            for &ei in &self.scratch_neighbors {
                let e = &self.units[ei];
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
