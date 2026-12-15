use crate::fixed::Fx;

pub const TICK_HZ: i32 = 60;
pub const DT: Fx = Fx::from_ratio(1, TICK_HZ);

pub const ARENA_HALF_W: Fx = Fx::from_int(32);
pub const ARENA_HALF_H: Fx = Fx::from_int(24);

#[derive(Copy, Clone, Debug, PartialEq, Eq, Hash)]
#[repr(u8)]
pub enum Faction {
    Vanguard = 0, // Future Humans: Tactical kinetic combined arms + hard-light cover
    Axiom = 1,    // AI Robots: Networked Mesh-Link intelligence & form-shifting constructs
    Xenovir = 2,  // Deep-Space Aliens: Bioluminescent symbiosis & corrosive Bio-Bloom pools
}

impl Faction {
    pub fn from_u32(v: u32) -> Self {
        match v {
            0 => Self::Vanguard,
            1 => Self::Axiom,
            _ => Self::Xenovir,
        }
    }
}

#[derive(Copy, Clone, Debug, PartialEq, Eq, Hash)]
#[repr(u8)]
pub enum UnitKind {
    // Vanguard Coalition (Humans)
    Ranger = 0,
    Aegis = 1,
    Valkyrie = 2,
    // The Axiom Collective (AI Robots)
    VectorDrone = 3,
    Tessera = 4,
    NaniteWeaver = 5,
    RazorMite = 6,
    // The Xenovir (Deep-Space Aliens)
    NyxLasher = 7,
    VesperSlinger = 8,
    MawLeviathan = 9,
}

impl UnitKind {
    pub fn from_u8(v: u8) -> Option<Self> {
        match v {
            0 => Some(Self::Ranger),
            1 => Some(Self::Aegis),
            2 => Some(Self::Valkyrie),
            3 => Some(Self::VectorDrone),
            4 => Some(Self::Tessera),
            5 => Some(Self::NaniteWeaver),
            6 => Some(Self::RazorMite),
            7 => Some(Self::NyxLasher),
            8 => Some(Self::VesperSlinger),
            9 => Some(Self::MawLeviathan),
            _ => None,
        }
    }

    pub const fn faction(self) -> Faction {
        match self {
            Self::Ranger | Self::Aegis | Self::Valkyrie => Faction::Vanguard,
            Self::VectorDrone | Self::Tessera | Self::NaniteWeaver | Self::RazorMite => Faction::Axiom,
            Self::NyxLasher | Self::VesperSlinger | Self::MawLeviathan => Faction::Xenovir,
        }
    }

    pub const fn hovers(self) -> bool {
        matches!(
            self,
            Self::VectorDrone | Self::Tessera | Self::NaniteWeaver | Self::VesperSlinger
        )
    }

    pub const fn stats(self) -> UnitStats {
        match self {
            // --- VANGUARD COALITION ---
            UnitKind::Ranger => UnitStats {
                max_hp: Fx::from_int(52),
                max_shield: Fx::ZERO,
                armor: Fx::ZERO,
                speed: Fx::from_ratio(325, 100),      // 3.25 u/s
                radius: Fx::from_ratio(42, 100),      // 0.42
                range: Fx::from_ratio(56, 10),        // 5.6
                min_range: Fx::ZERO,
                aggro_range: Fx::from_ratio(88, 10),
                damage: Fx::from_int(6),
                splash_radius: Fx::ZERO,
                damage_point: 2,
                backswing: 9,
                cooldown: 26,                         // snappy railcarbine
                projectile_speed: Fx::ZERO,           // Hitscan rail
                accel_ticks: 1,
                turn_per_tick: 1200,
                ability_cooldown_ticks: 360,          // 6s Thruster Dash
            },
            UnitKind::Aegis => UnitStats {
                max_hp: Fx::from_int(155),
                max_shield: Fx::ZERO,
                armor: Fx::from_int(2),
                speed: Fx::from_ratio(265, 100),      // 2.65 u/s
                radius: Fx::from_ratio(56, 100),      // 0.56
                range: Fx::from_ratio(35, 10),        // 3.5 heavy scattergun
                min_range: Fx::ZERO,
                aggro_range: Fx::from_ratio(80, 10),
                damage: Fx::from_int(11),
                splash_radius: Fx::ZERO,
                damage_point: 3,
                backswing: 10,
                cooldown: 42,
                projectile_speed: Fx::ZERO,
                accel_ticks: 2,
                turn_per_tick: 950,
                ability_cooldown_ticks: 600,          // 10s Lock Phalanx
            },
            UnitKind::Valkyrie => UnitStats {
                max_hp: Fx::from_int(190),
                max_shield: Fx::ZERO,
                armor: Fx::from_int(1),
                speed: Fx::from_ratio(225, 100),      // 2.25 u/s
                radius: Fx::from_ratio(86, 100),      // 0.86
                range: Fx::from_ratio(105, 10),       // 10.5 piercing line rail
                min_range: Fx::from_int(2),
                aggro_range: Fx::from_int(12),
                damage: Fx::from_int(32),
                splash_radius: Fx::ZERO,
                damage_point: 5,
                backswing: 14,
                cooldown: 110,
                projectile_speed: Fx::ZERO,           // Instant piercing rail beam!
                accel_ticks: 2,
                turn_per_tick: 620,
                ability_cooldown_ticks: 480,          // 8s Overcharge Rail
            },

            // --- THE AXIOM COLLECTIVE ---
            UnitKind::VectorDrone => UnitStats {
                max_hp: Fx::from_int(45),
                max_shield: Fx::from_int(45),
                armor: Fx::ZERO,
                speed: Fx::from_ratio(365, 100),      // 3.65 u/s
                radius: Fx::from_ratio(44, 100),
                range: Fx::from_ratio(60, 10),        // 6.0
                min_range: Fx::ZERO,
                aggro_range: Fx::from_ratio(90, 10),
                damage: Fx::from_int(7),
                splash_radius: Fx::ZERO,
                damage_point: 2,
                backswing: 8,
                cooldown: 38,
                projectile_speed: Fx::from_int(36),
                accel_ticks: 1,
                turn_per_tick: 1200,
                ability_cooldown_ticks: 480,          // 8s Overclock Sync
            },
            UnitKind::Tessera => UnitStats {
                max_hp: Fx::from_int(100),
                max_shield: Fx::from_int(110),
                armor: Fx::from_int(1),
                speed: Fx::from_ratio(330, 100),      // 3.30 u/s
                radius: Fx::from_ratio(64, 100),
                range: Fx::from_ratio(65, 10),        // 6.5 (8.5 in Relay form)
                min_range: Fx::ZERO,
                aggro_range: Fx::from_int(10),
                damage: Fx::from_int(15),
                splash_radius: Fx::ZERO,
                damage_point: 3,
                backswing: 10,
                cooldown: 52,
                projectile_speed: Fx::from_int(34),
                accel_ticks: 1,
                turn_per_tick: 1050,
                ability_cooldown_ticks: 180,          // 3s Form Shift toggle
            },
            UnitKind::NaniteWeaver => UnitStats {
                max_hp: Fx::from_int(110),
                max_shield: Fx::from_int(90),
                armor: Fx::from_int(1),
                speed: Fx::from_ratio(270, 100),      // 2.70 u/s
                radius: Fx::from_ratio(74, 100),
                range: Fx::from_ratio(62, 10),
                min_range: Fx::ZERO,
                aggro_range: Fx::from_int(10),
                damage: Fx::from_int(8),
                splash_radius: Fx::ZERO,
                damage_point: 3,
                backswing: 10,
                cooldown: 44,
                projectile_speed: Fx::from_int(30),
                accel_ticks: 2,
                turn_per_tick: 820,
                ability_cooldown_ticks: 540,          // 9s EMP Pulse
            },
            UnitKind::RazorMite => UnitStats {
                max_hp: Fx::from_int(22),
                max_shield: Fx::from_int(10),
                armor: Fx::ZERO,
                speed: Fx::from_ratio(490, 100),      // 4.90 u/s
                radius: Fx::from_ratio(28, 100),
                range: Fx::from_ratio(65, 100),
                min_range: Fx::ZERO,
                aggro_range: Fx::from_int(11),
                damage: Fx::from_int(5),
                splash_radius: Fx::ZERO,
                damage_point: 2,
                backswing: 5,
                cooldown: 28,
                projectile_speed: Fx::ZERO,
                accel_ticks: 1,
                turn_per_tick: 1400,
                ability_cooldown_ticks: 0,
            },

            // --- THE XENOVIR ---
            UnitKind::NyxLasher => UnitStats {
                max_hp: Fx::from_int(62),
                max_shield: Fx::ZERO,
                armor: Fx::ZERO,
                speed: Fx::from_ratio(410, 100),      // 4.10 u/s
                radius: Fx::from_ratio(42, 100),
                range: Fx::from_ratio(19, 10),        // 1.9 bio-whip
                min_range: Fx::ZERO,
                aggro_range: Fx::from_int(10),
                damage: Fx::from_int(9),
                splash_radius: Fx::ZERO,
                damage_point: 2,
                backswing: 6,
                cooldown: 32,
                projectile_speed: Fx::ZERO,
                accel_ticks: 1,
                turn_per_tick: 1400,
                ability_cooldown_ticks: 360,          // 6s Shadow Pounce
            },
            UnitKind::VesperSlinger => UnitStats {
                max_hp: Fx::from_int(78),
                max_shield: Fx::ZERO,
                armor: Fx::ZERO,
                speed: Fx::from_ratio(315, 100),      // 3.15 u/s
                radius: Fx::from_ratio(54, 100),
                range: Fx::from_ratio(74, 10),        // 7.4
                min_range: Fx::ZERO,
                aggro_range: Fx::from_int(10),
                damage: Fx::from_int(16),
                splash_radius: Fx::from_ratio(15, 10),// 1.5 splash + Bio-Bloom pool
                damage_point: 4,
                backswing: 10,
                cooldown: 64,
                projectile_speed: Fx::from_int(22),
                accel_ticks: 1,
                turn_per_tick: 950,
                ability_cooldown_ticks: 480,          // 8s Spore Surge
            },
            UnitKind::MawLeviathan => UnitStats {
                max_hp: Fx::from_int(285),
                max_shield: Fx::ZERO,
                armor: Fx::from_int(2),
                speed: Fx::from_ratio(280, 100),      // 2.80 u/s
                radius: Fx::from_ratio(84, 100),
                range: Fx::from_ratio(16, 10),        // 1.6 heavy crush
                min_range: Fx::ZERO,
                aggro_range: Fx::from_int(10),
                damage: Fx::from_int(24),
                splash_radius: Fx::ZERO,
                damage_point: 4,
                backswing: 10,
                cooldown: 56,
                projectile_speed: Fx::ZERO,
                accel_ticks: 2,
                turn_per_tick: 780,
                ability_cooldown_ticks: 540,          // 9s Bio-Nova
            },
        }
    }
}

#[derive(Copy, Clone, Debug)]
pub struct UnitStats {
    pub max_hp: Fx,
    pub max_shield: Fx,
    pub armor: Fx,
    pub speed: Fx,
    pub radius: Fx,
    pub range: Fx,
    pub min_range: Fx,
    pub aggro_range: Fx,
    pub damage: Fx,
    pub splash_radius: Fx,
    pub damage_point: u16,
    pub backswing: u16,
    pub cooldown: u16,
    pub projectile_speed: Fx,
    pub accel_ticks: i32,
    pub turn_per_tick: i32,
    pub ability_cooldown_ticks: u16,
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub enum AttackPhase {
    Ready,
    Windup { ticks_left: u16, target_id: u32 },
    Backswing { ticks_left: u16 },
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub enum Order {
    Idle,
    Move { x: Fx, y: Fx },
    AttackMove { x: Fx, y: Fx },
    AttackTarget { target_id: u32 },
    HoldPosition,
    Patrol {
        ax: Fx,
        ay: Fx,
        bx: Fx,
        by: Fx,
        to_b: bool,
    },
}

#[derive(Clone, Debug)]
pub struct Unit {
    pub id: u32,
    pub team: u8,
    pub kind: UnitKind,
    pub faction: Faction,
    pub x: Fx,
    pub y: Fx,
    pub z: Fx,
    pub prev_x: Fx,
    pub prev_y: Fx,
    pub prev_z: Fx,
    pub vx: Fx,
    pub vy: Fx,
    pub facing: i32,
    pub hp: Fx,
    pub shield: Fx,
    pub shield_regen_delay: u16,
    pub order: Order,
    pub attack_phase: AttackPhase,
    pub weapon_cooldown: u16,
    pub buff_ticks: u16,
    pub emp_silenced_ticks: u16,
    pub ability_cooldown: u16,
    pub form_mode: u8,
    pub mesh_links: u8,
    pub spawn_timer: u16,
    pub pounce_ticks: u8,
    pub in_bloom: bool,
    pub in_enemy_bloom: bool,
    pub in_phalanx_aura: bool,
    pub in_relay_aura: bool,
    pub alive: bool,
    pub leash_x: Fx,
    pub leash_y: Fx,
    pub anim_phase: u16,
}

impl Unit {
    pub fn new(id: u32, team: u8, kind: UnitKind, x: Fx, y: Fx, z: Fx, facing: i32) -> Self {
        let stats = kind.stats();
        let hover_z = if kind.hovers() {
            z.add(Fx::from_ratio(45, 100))
        } else {
            z
        };
        Self {
            id,
            team,
            kind,
            faction: kind.faction(),
            x,
            y,
            z: hover_z,
            prev_x: x,
            prev_y: y,
            prev_z: hover_z,
            vx: Fx::ZERO,
            vy: Fx::ZERO,
            facing,
            hp: stats.max_hp,
            shield: stats.max_shield,
            shield_regen_delay: 0,
            order: Order::Idle,
            attack_phase: AttackPhase::Ready,
            weapon_cooldown: 0,
            buff_ticks: 0,
            emp_silenced_ticks: 0,
            ability_cooldown: 0,
            form_mode: 0,
            mesh_links: 0,
            spawn_timer: 120,
            pounce_ticks: 0,
            in_bloom: false,
            in_enemy_bloom: false,
            in_phalanx_aura: false,
            in_relay_aura: false,
            alive: true,
            leash_x: x,
            leash_y: y,
            anim_phase: (id as u16).wrapping_mul(17) % 60,
        }
    }

    pub fn effective_speed(&self) -> Fx {
        let mut spd = self.kind.stats().speed;
        if self.kind == UnitKind::Ranger && self.buff_ticks > 0 {
            spd = spd.mul(Fx::from_ratio(145, 100)); // +45% Dash burst
        }
        if self.kind == UnitKind::Aegis && self.buff_ticks > 0 {
            spd = spd.mul(Fx::from_ratio(65, 100)); // Phalanx braced movement
        }
        if self.kind == UnitKind::Tessera && self.form_mode == 1 {
            spd = spd.mul(Fx::from_ratio(58, 100)); // Relay mode slower
        }
        if self.in_bloom && self.faction == Faction::Xenovir {
            spd = spd.mul(Fx::from_ratio(122, 100)); // +22% Bio-Bloom speed
        }
        if self.in_enemy_bloom {
            spd = spd.mul(Fx::from_ratio(75, 100)); // -25% Corrosive slow
        }
        spd
    }

    pub fn effective_cooldown(&self) -> u16 {
        let mut cd = self.kind.stats().cooldown as i32;
        if self.kind == UnitKind::Ranger && self.buff_ticks > 0 {
            cd = (cd * 65) / 100; // +35% fire rate after Thruster Dash
        }
        if self.faction == Faction::Axiom && self.mesh_links > 0 {
            let pct = 100 - (self.mesh_links as i32 * 6).min(30);
            cd = (cd * pct) / 100;
        }
        if self.kind == UnitKind::Tessera && self.form_mode == 1 {
            cd = (cd * 82) / 100;
        }
        cd.max(4) as u16
    }

    pub fn anim_state_code(&self) -> u8 {
        if self.pounce_ticks > 0 {
            return 4;
        }
        match self.attack_phase {
            AttackPhase::Windup { .. } => 2,
            AttackPhase::Backswing { .. } => 3,
            AttackPhase::Ready => {
                if self.vx.0 != 0 || self.vy.0 != 0 {
                    1
                } else {
                    0
                }
            }
        }
    }
}

#[derive(Clone, Debug)]
pub struct Projectile {
    pub id: u32,
    pub team: u8,
    pub kind: UnitKind,
    pub target_id: u32,
    pub x: Fx,
    pub y: Fx,
    pub z: Fx,
    pub prev_x: Fx,
    pub prev_y: Fx,
    pub prev_z: Fx,
    pub target_x: Fx,
    pub target_y: Fx,
    pub speed: Fx,
    pub damage: Fx,
    pub splash_radius: Fx,
    pub radius: Fx,
    pub spawn_bloom: bool,
    pub bloom_radius: Fx,
    pub alive: bool,
}

#[derive(Copy, Clone, Debug)]
pub struct Obstacle {
    pub x: Fx,
    pub y: Fx,
    pub radius: Fx,
    pub height: Fx,
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
#[repr(u8)]
pub enum ZoneKind {
    BioBloom = 0,
    PhalanxAura = 1,
    RelayAura = 2,
}

#[derive(Copy, Clone, Debug)]
pub struct GroundZone {
    pub kind: ZoneKind,
    pub team: u8,
    pub x: Fx,
    pub y: Fx,
    pub z: Fx,
    pub radius: Fx,
    pub ticks_left: u16,
}

#[derive(Copy, Clone, Debug)]
pub struct MeshLink {
    pub team: u8,
    pub x0: Fx,
    pub y0: Fx,
    pub z0: Fx,
    pub x1: Fx,
    pub y1: Fx,
    pub z1: Fx,
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
#[repr(u8)]
pub enum SimEventKind {
    ShotFired = 1,
    HitImpact = 2,
    SplashExplosion = 3,
    UnitDied = 4,
    DashOrBuff = 5,
    PounceOrShift = 6,
    RailBeam = 7,
    EmpPulse = 8,
    BioNova = 9,
}

#[derive(Copy, Clone, Debug)]
pub struct SimEvent {
    pub kind: SimEventKind,
    pub team: u8,
    pub x: Fx,
    pub y: Fx,
    pub tx: Fx,
    pub ty: Fx,
    pub radius: Fx,
    pub value: Fx,
}

#[derive(Copy, Clone, Debug)]
pub struct TuningParams {
    pub accel_scale: Fx,
    pub damage_point_scale: Fx,
    pub allow_backswing_cancel: bool,
    pub separation_strength: Fx,
    pub ai_aggressiveness: Fx,
    pub move_speed_scale: Fx,
}

impl Default for TuningParams {
    fn default() -> Self {
        Self {
            accel_scale: Fx::ONE,
            damage_point_scale: Fx::ONE,
            allow_backswing_cancel: true,
            separation_strength: Fx::ONE,
            ai_aggressiveness: Fx::ONE,
            move_speed_scale: Fx::ONE,
        }
    }
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
#[repr(u8)]
pub enum ScenarioState {
    Playing = 0,
    Victory = 1,
    Defeat = 2,
}
