use crate::fixed::Fx;

pub const TICK_HZ: i32 = 60;
pub const DT: Fx = Fx::from_ratio(1, TICK_HZ);
pub const TRAIN_QUEUE_CAP: usize = 6;
pub const ORDER_QUEUE_CAP: usize = 16;
pub const SUPPLY_MAX: i32 = 200;
pub const CONSTRUCT_START_HP_PCT: i32 = 10;
pub const CANCEL_BUILD_REFUND_PCT: i32 = 75;

// Axiom Mesh-Link build field radii
pub const AXIOM_HQ_BUILD_RADIUS: Fx = Fx::from_int(20);
pub const AXIOM_CAPACITOR_BUILD_RADIUS: Fx = Fx::from_int(13);
pub const AXIOM_PYLON_BUILD_RADIUS: Fx = Fx::from_int(10);
pub const AXIOM_UNIT_RELAY_BUILD_RADIUS: Fx = Fx::from_int(12);

// Xenovir permanent BioBloom aura radii
pub const XENOVIR_HQ_BLOOM_RADIUS: Fx = Fx::from_int(20);
pub const XENOVIR_SUPPLY_BLOOM_RADIUS: Fx = Fx::from_int(12);
pub const XENOVIR_TENDRIL_BLOOM_RADIUS: Fx = Fx::from_int(8);

pub const ARENA_HALF_W: Fx = Fx::from_int(60);
pub const ARENA_HALF_H: Fx = Fx::from_int(42);

/// Baseline match-start stock for every team (1x / production values).
pub const STARTING_ALLOY: i32 = 200;
pub const STARTING_FLUX: i32 = 80;
pub const STARTING_RESONANCE: i32 = 40;

/// Test-mode multiplier applied to starting resources for every faction/team.
/// Set back to `1` to restore the baseline 200 / 80 / 40 starting stock.
pub const TEST_MODE_STARTING_RESOURCE_MULTIPLIER: i32 = 10;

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
    /// T3 quadruped siege mortar walker trained at the Strider Gantry.
    Vulcan = 13,
    /// T3 Faraday-cage anti-swarm support walker trained at the Strider Gantry.
    Argus = 14,
    // The Axiom Collective (AI Robots)
    VectorDrone = 3,
    Tessera = 4,
    NaniteWeaver = 5,
    RazorMite = 6,
    /// T3 vertical tri-stave anti-armor focusing spire trained at the Singularity Forge.
    PrismObelisk = 15,
    /// T3 floating hexagonal shield-petal Mesh-Link anchor trained at the Singularity Forge.
    SanctumWarden = 16,
    // The Xenovir (Deep-Space Aliens)
    NyxLasher = 7,
    VesperSlinger = 8,
    MawLeviathan = 9,
    /// T3 serpentine membrane-sail Bio-Choir support trained at the Chrysalis Pit.
    VeilCantor = 17,
    /// T3 hexapod dorsal-mortar siege crawler trained at the Chrysalis Pit.
    UmbraBombard = 18,
    // Faction Harvesters (Asymmetric 3-Resource Gatherers)
    ScavengerRig = 10,    // Vanguard: heavy armored shuttle mining rig
    FabricatorDrone = 11, // Axiom: hovering drone that deploys wireless Siphon Pylons
    SporeForager = 12,    // Xenovir: chitinous tendril-rooter & symbiote tender
}

#[derive(Copy, Clone, Debug)]
pub struct UnitCost {
    pub alloy: i32,
    pub flux: i32,
    pub resonance: i32,
    pub train_ticks: u16,
}

impl UnitKind {
    pub fn from_u8(v: u8) -> Option<Self> {
        match v {
            0 => Some(Self::Ranger),
            1 => Some(Self::Aegis),
            2 => Some(Self::Valkyrie),
            13 => Some(Self::Vulcan),
            14 => Some(Self::Argus),
            3 => Some(Self::VectorDrone),
            4 => Some(Self::Tessera),
            5 => Some(Self::NaniteWeaver),
            6 => Some(Self::RazorMite),
            15 => Some(Self::PrismObelisk),
            16 => Some(Self::SanctumWarden),
            7 => Some(Self::NyxLasher),
            8 => Some(Self::VesperSlinger),
            9 => Some(Self::MawLeviathan),
            17 => Some(Self::VeilCantor),
            18 => Some(Self::UmbraBombard),
            10 => Some(Self::ScavengerRig),
            11 => Some(Self::FabricatorDrone),
            12 => Some(Self::SporeForager),
            _ => None,
        }
    }

    pub const fn faction(self) -> Faction {
        match self {
            Self::Ranger
            | Self::Aegis
            | Self::Valkyrie
            | Self::Vulcan
            | Self::Argus
            | Self::ScavengerRig => Faction::Vanguard,
            Self::VectorDrone
            | Self::Tessera
            | Self::NaniteWeaver
            | Self::RazorMite
            | Self::PrismObelisk
            | Self::SanctumWarden
            | Self::FabricatorDrone => Faction::Axiom,
            Self::NyxLasher
            | Self::VesperSlinger
            | Self::MawLeviathan
            | Self::VeilCantor
            | Self::UmbraBombard
            | Self::SporeForager => Faction::Xenovir,
        }
    }

    pub const fn hovers(self) -> bool {
        matches!(
            self,
            Self::VectorDrone
                | Self::Tessera
                | Self::NaniteWeaver
                | Self::PrismObelisk
                | Self::SanctumWarden
                | Self::VesperSlinger
                | Self::FabricatorDrone
        )
    }

    pub const fn is_harvester(self) -> bool {
        matches!(
            self,
            Self::ScavengerRig | Self::FabricatorDrone | Self::SporeForager
        )
    }

    pub const fn can_stack(self) -> bool {
        self.stats().can_stack
    }

    pub const fn harvester_for(faction: Faction) -> Self {
        match faction {
            Faction::Vanguard => Self::ScavengerRig,
            Faction::Axiom => Self::FabricatorDrone,
            Faction::Xenovir => Self::SporeForager,
        }
    }

    pub const fn trainable_roster(faction: Faction) -> &'static [Self] {
        match faction {
            Faction::Vanguard => &[
                Self::ScavengerRig,
                Self::Ranger,
                Self::Aegis,
                Self::Valkyrie,
                Self::Vulcan,
                Self::Argus,
            ],
            Faction::Axiom => &[
                Self::FabricatorDrone,
                Self::VectorDrone,
                Self::Tessera,
                Self::NaniteWeaver,
                Self::PrismObelisk,
                Self::SanctumWarden,
            ],
            Faction::Xenovir => &[
                Self::SporeForager,
                Self::NyxLasher,
                Self::VesperSlinger,
                Self::MawLeviathan,
                Self::VeilCantor,
                Self::UmbraBombard,
            ],
        }
    }

    /// T3 Abyssal Chrysalis Pit combat organisms.
    pub const fn is_xenovir_pit_unit(self) -> bool {
        matches!(
            self,
            Self::MawLeviathan | Self::VeilCantor | Self::UmbraBombard
        )
    }

    /// T3 Strider Gantry combat walkers.
    pub const fn is_vanguard_strider(self) -> bool {
        matches!(self, Self::Valkyrie | Self::Vulcan | Self::Argus)
    }

    /// T3 Singularity Forge combat constructs.
    pub const fn is_axiom_forge_unit(self) -> bool {
        matches!(
            self,
            Self::NaniteWeaver | Self::PrismObelisk | Self::SanctumWarden
        )
    }

    pub const fn cost(self) -> UnitCost {
        match self {
            Self::ScavengerRig | Self::FabricatorDrone | Self::SporeForager => UnitCost {
                alloy: 50,
                flux: 0,
                resonance: 0,
                train_ticks: 180,
            },
            Self::Ranger | Self::VectorDrone | Self::NyxLasher => UnitCost {
                alloy: 65,
                flux: 0,
                resonance: 0,
                train_ticks: 210,
            },
            Self::Aegis | Self::Tessera | Self::VesperSlinger => UnitCost {
                alloy: 95,
                flux: 45,
                resonance: 0,
                train_ticks: 300,
            },
            Self::Valkyrie
            | Self::Vulcan
            | Self::Argus
            | Self::NaniteWeaver
            | Self::PrismObelisk
            | Self::SanctumWarden
            | Self::MawLeviathan
            | Self::VeilCantor
            | Self::UmbraBombard => UnitCost {
                alloy: 140,
                flux: 80,
                resonance: 55,
                train_ticks: 420,
            },
            Self::RazorMite => UnitCost {
                alloy: 25,
                flux: 0,
                resonance: 0,
                train_ticks: 90,
            },
        }
    }

    /// Population / supply consumed by this unit.
    pub const fn supply_cost(self) -> i32 {
        match self {
            Self::ScavengerRig | Self::FabricatorDrone | Self::SporeForager => 1,
            Self::Ranger | Self::VectorDrone | Self::NyxLasher | Self::RazorMite => 1,
            Self::Aegis | Self::Tessera | Self::VesperSlinger => 2,
            Self::Valkyrie
            | Self::Vulcan
            | Self::Argus
            | Self::NaniteWeaver
            | Self::PrismObelisk
            | Self::SanctumWarden
            | Self::MawLeviathan
            | Self::VeilCantor
            | Self::UmbraBombard => 4,
        }
    }

    pub const fn stats(self) -> UnitStats {
        match self {
            // --- VANGUARD COALITION ---
            UnitKind::Ranger => UnitStats {
                max_hp: Fx::from_int(52),
                max_shield: Fx::ZERO,
                armor: Fx::ZERO,
                speed: Fx::from_ratio(325, 100), // 3.25 u/s
                radius: Fx::from_ratio(32, 100), // 0.32 — T1 footprint ~12% of HQ width
                range: Fx::from_ratio(56, 10),   // 5.6
                min_range: Fx::ZERO,
                aggro_range: Fx::from_ratio(88, 10),
                damage: Fx::from_int(6),
                splash_radius: Fx::ZERO,
                damage_point: 2,
                backswing: 9,
                cooldown: 26,               // snappy railcarbine
                projectile_speed: Fx::ZERO, // Hitscan rail
                accel_ticks: 1,
                turn_per_tick: 1200,
                ability_cooldown_ticks: 360, // 6s Thruster Dash
                can_stack: false,
            },
            UnitKind::Aegis => UnitStats {
                max_hp: Fx::from_int(155),
                max_shield: Fx::ZERO,
                armor: Fx::from_int(2),
                speed: Fx::from_ratio(265, 100), // 2.65 u/s
                radius: Fx::from_ratio(48, 100), // 0.48 — T2 footprint ~18% of HQ width
                range: Fx::from_ratio(35, 10),   // 3.5 heavy scattergun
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
                ability_cooldown_ticks: 600, // 10s Lock Phalanx
                can_stack: false,
            },
            UnitKind::Valkyrie => UnitStats {
                max_hp: Fx::from_int(190),
                max_shield: Fx::ZERO,
                armor: Fx::from_int(1),
                speed: Fx::from_ratio(225, 100), // 2.25 u/s
                radius: Fx::from_ratio(71, 100), // 0.71 — T3 footprint ~27% of HQ width
                range: Fx::from_ratio(105, 10),  // 10.5 piercing line rail
                min_range: Fx::from_int(2),
                aggro_range: Fx::from_int(12),
                damage: Fx::from_int(32),
                splash_radius: Fx::ZERO,
                damage_point: 5,
                backswing: 14,
                cooldown: 110,
                projectile_speed: Fx::ZERO, // Instant piercing rail beam!
                accel_ticks: 2,
                turn_per_tick: 620,
                ability_cooldown_ticks: 480, // 8s Overcharge Rail
                can_stack: false,
            },
            UnitKind::Vulcan => UnitStats {
                max_hp: Fx::from_int(175),
                max_shield: Fx::ZERO,
                armor: Fx::from_int(2),
                speed: Fx::from_ratio(195, 100), // 1.95 u/s quadruped siege
                radius: Fx::from_ratio(82, 100), // 0.82 — wide four-leg footprint
                range: Fx::from_ratio(132, 10),  // 13.2 mass-driver mortar
                min_range: Fx::from_ratio(32, 10),
                aggro_range: Fx::from_ratio(145, 10),
                damage: Fx::from_int(28),
                splash_radius: Fx::from_ratio(18, 10), // 1.8 siege splash
                damage_point: 6,
                backswing: 16,
                cooldown: 96, // 1.60s mortar cycle
                projectile_speed: Fx::from_int(18),
                accel_ticks: 3,
                turn_per_tick: 540,
                ability_cooldown_ticks: 540, // 9s Anchor Barrage
                can_stack: false,
            },
            UnitKind::Argus => UnitStats {
                max_hp: Fx::from_int(210),
                max_shield: Fx::ZERO,
                armor: Fx::from_int(2),
                speed: Fx::from_ratio(235, 100), // 2.35 u/s support strider
                radius: Fx::from_ratio(68, 100), // 0.68 — stocky biped
                range: Fx::from_ratio(62, 10),   // 6.2 twin rotary flak
                min_range: Fx::ZERO,
                aggro_range: Fx::from_ratio(95, 10),
                damage: Fx::from_int(9),
                splash_radius: Fx::from_ratio(115, 100), // 1.15 flak burst vs swarms
                damage_point: 2,
                backswing: 6,
                cooldown: 22, // rapid rotary autocannons
                projectile_speed: Fx::from_int(40),
                accel_ticks: 2,
                turn_per_tick: 780,
                ability_cooldown_ticks: 600, // 10s Faraday Overdrive
                can_stack: false,
            },

            // --- THE AXIOM COLLECTIVE ---
            UnitKind::VectorDrone => UnitStats {
                max_hp: Fx::from_int(45),
                max_shield: Fx::from_int(45),
                armor: Fx::ZERO,
                speed: Fx::from_ratio(365, 100), // 3.65 u/s
                radius: Fx::from_ratio(36, 100), // 0.36
                range: Fx::from_ratio(60, 10),   // 6.0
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
                ability_cooldown_ticks: 480, // 8s Overclock Sync
                can_stack: false,
            },
            UnitKind::Tessera => UnitStats {
                max_hp: Fx::from_int(100),
                max_shield: Fx::from_int(110),
                armor: Fx::from_int(1),
                speed: Fx::from_ratio(330, 100), // 3.30 u/s
                radius: Fx::from_ratio(47, 100), // 0.47
                range: Fx::from_ratio(65, 10),   // 6.5 (8.5 in Relay form)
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
                ability_cooldown_ticks: 180, // 3s Form Shift toggle
                can_stack: false,
            },
            UnitKind::NaniteWeaver => UnitStats {
                max_hp: Fx::from_int(110),
                max_shield: Fx::from_int(90),
                armor: Fx::from_int(1),
                speed: Fx::from_ratio(270, 100), // 2.70 u/s
                radius: Fx::from_ratio(65, 100), // 0.65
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
                ability_cooldown_ticks: 540, // 9s EMP Pulse
                can_stack: false,
            },
            UnitKind::PrismObelisk => UnitStats {
                max_hp: Fx::from_int(100),
                max_shield: Fx::from_int(115),
                armor: Fx::from_int(1),
                speed: Fx::from_ratio(255, 100), // 2.55 u/s hovering focusing spire
                radius: Fx::from_ratio(54, 100), // 0.54 — tall narrow tri-stave
                range: Fx::from_ratio(96, 10),   // 9.6 refraction beam
                min_range: Fx::ZERO,
                aggro_range: Fx::from_ratio(118, 10),
                damage: Fx::from_int(22),
                splash_radius: Fx::from_ratio(95, 100), // 0.95 secondary refraction arcs
                damage_point: 4,
                backswing: 12,
                cooldown: 64, // 1.07s beam cycle
                projectile_speed: Fx::from_int(44),
                accel_ticks: 2,
                turn_per_tick: 900,
                ability_cooldown_ticks: 540, // 9s Refraction Beam
                can_stack: false,
            },
            UnitKind::SanctumWarden => UnitStats {
                max_hp: Fx::from_int(155),
                max_shield: Fx::from_int(145),
                armor: Fx::from_int(2),
                speed: Fx::from_ratio(240, 100), // 2.40 u/s wide hovering citadel
                radius: Fx::from_ratio(78, 100), // 0.78 — wide hexagonal chassis
                range: Fx::from_ratio(68, 10),   // 6.8 harmonic pulse
                min_range: Fx::ZERO,
                aggro_range: Fx::from_int(10),
                damage: Fx::from_int(12),
                splash_radius: Fx::from_ratio(70, 100), // 0.70 harmonic ripple
                damage_point: 3,
                backswing: 11,
                cooldown: 52, // 0.87s pulse cycle
                projectile_speed: Fx::from_int(32),
                accel_ticks: 2,
                turn_per_tick: 780,
                ability_cooldown_ticks: 600, // 10s Harmonic Sanctuary
                can_stack: false,
            },
            UnitKind::RazorMite => UnitStats {
                max_hp: Fx::from_int(22),
                max_shield: Fx::from_int(10),
                armor: Fx::ZERO,
                speed: Fx::from_ratio(490, 100), // 4.90 u/s
                radius: Fx::from_ratio(19, 100), // 0.19 swarm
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
                can_stack: false,
            },

            // --- THE XENOVIR ---
            UnitKind::NyxLasher => UnitStats {
                max_hp: Fx::from_int(62),
                max_shield: Fx::ZERO,
                armor: Fx::ZERO,
                speed: Fx::from_ratio(410, 100), // 4.10 u/s
                radius: Fx::from_ratio(34, 100), // 0.34
                range: Fx::from_ratio(19, 10),   // 1.9 bio-whip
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
                ability_cooldown_ticks: 360, // 6s Shadow Pounce
                can_stack: false,
            },
            UnitKind::VesperSlinger => UnitStats {
                max_hp: Fx::from_int(78),
                max_shield: Fx::ZERO,
                armor: Fx::ZERO,
                speed: Fx::from_ratio(315, 100), // 3.15 u/s
                radius: Fx::from_ratio(46, 100), // 0.46
                range: Fx::from_ratio(74, 10),   // 7.4
                min_range: Fx::ZERO,
                aggro_range: Fx::from_int(10),
                damage: Fx::from_int(16),
                splash_radius: Fx::from_ratio(15, 10), // 1.5 splash + Bio-Bloom pool
                damage_point: 4,
                backswing: 10,
                cooldown: 64,
                projectile_speed: Fx::from_int(22),
                accel_ticks: 1,
                turn_per_tick: 950,
                ability_cooldown_ticks: 480, // 8s Spore Surge
                can_stack: false,
            },
            UnitKind::MawLeviathan => UnitStats {
                max_hp: Fx::from_int(285),
                max_shield: Fx::ZERO,
                armor: Fx::from_int(2),
                speed: Fx::from_ratio(280, 100), // 2.80 u/s
                radius: Fx::from_ratio(74, 100), // 0.74
                range: Fx::from_ratio(16, 10),   // 1.6 heavy crush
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
                ability_cooldown_ticks: 540, // 9s Bio-Nova
                can_stack: false,
            },
            UnitKind::VeilCantor => UnitStats {
                max_hp: Fx::from_int(175),
                max_shield: Fx::ZERO,
                armor: Fx::from_int(1),
                speed: Fx::from_ratio(245, 100), // 2.45 u/s serpentine support
                radius: Fx::from_ratio(70, 100), // 0.70 — coiled tendril-root footprint
                range: Fx::from_ratio(64, 10),   // 6.4 harmonic choir pulse
                min_range: Fx::ZERO,
                aggro_range: Fx::from_ratio(95, 10),
                damage: Fx::from_int(11),
                splash_radius: Fx::from_ratio(85, 100), // 0.85 resonant splash
                damage_point: 3,
                backswing: 10,
                cooldown: 48, // 0.80s pulse cycle
                projectile_speed: Fx::from_int(28),
                accel_ticks: 2,
                turn_per_tick: 820,
                ability_cooldown_ticks: 600, // 10s Choir Resonance
                can_stack: false,
            },
            UnitKind::UmbraBombard => UnitStats {
                max_hp: Fx::from_int(185),
                max_shield: Fx::ZERO,
                armor: Fx::from_int(2),
                speed: Fx::from_ratio(190, 100), // 1.90 u/s hexapod siege crawler
                radius: Fx::from_ratio(86, 100), // 0.86 — wide six-leg footprint
                range: Fx::from_ratio(126, 10),  // 12.6 dorsal bio-plasma mortar
                min_range: Fx::from_int(3),
                aggro_range: Fx::from_int(14),
                damage: Fx::from_int(27),
                splash_radius: Fx::from_ratio(185, 100), // 1.85 siege splash
                damage_point: 6,
                backswing: 16,
                cooldown: 96, // 1.60s mortar cycle
                projectile_speed: Fx::from_int(17),
                accel_ticks: 3,
                turn_per_tick: 520,
                ability_cooldown_ticks: 540, // 9s Cauterize Volley
                can_stack: false,
            },

            // --- HARVESTERS ---
            UnitKind::ScavengerRig => UnitStats {
                max_hp: Fx::from_int(85),
                max_shield: Fx::ZERO,
                armor: Fx::from_int(1),
                speed: Fx::from_ratio(315, 100), // 3.15 u/s
                radius: Fx::from_ratio(53, 100), // 0.53 — ~20% of HQ width
                range: Fx::from_ratio(18, 10),
                min_range: Fx::ZERO,
                aggro_range: Fx::from_int(4),
                damage: Fx::from_int(4),
                splash_radius: Fx::ZERO,
                damage_point: 3,
                backswing: 8,
                cooldown: 36,
                projectile_speed: Fx::ZERO,
                accel_ticks: 2,
                turn_per_tick: 950,
                ability_cooldown_ticks: 0,
                can_stack: true,
            },
            UnitKind::FabricatorDrone => UnitStats {
                max_hp: Fx::from_int(50),
                max_shield: Fx::from_int(40),
                armor: Fx::ZERO,
                speed: Fx::from_ratio(355, 100), // 3.55 u/s
                radius: Fx::from_ratio(52, 100), // 0.52 — ~20% of HQ width
                range: Fx::from_ratio(25, 10),
                min_range: Fx::ZERO,
                aggro_range: Fx::from_int(4),
                damage: Fx::from_int(4),
                splash_radius: Fx::ZERO,
                damage_point: 3,
                backswing: 8,
                cooldown: 38,
                projectile_speed: Fx::from_int(28),
                accel_ticks: 1,
                turn_per_tick: 1150,
                ability_cooldown_ticks: 0,
                can_stack: true,
            },
            UnitKind::SporeForager => UnitStats {
                max_hp: Fx::from_int(75),
                max_shield: Fx::ZERO,
                armor: Fx::ZERO,
                speed: Fx::from_ratio(375, 100), // 3.75 u/s
                radius: Fx::from_ratio(53, 100), // 0.53 — ~20% of HQ width
                range: Fx::from_ratio(15, 10),
                min_range: Fx::ZERO,
                aggro_range: Fx::from_int(4),
                damage: Fx::from_int(5),
                splash_radius: Fx::ZERO,
                damage_point: 2,
                backswing: 6,
                cooldown: 32,
                projectile_speed: Fx::ZERO,
                accel_ticks: 1,
                turn_per_tick: 1250,
                ability_cooldown_ticks: 0,
                can_stack: true,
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
    /// When true, this unit ignores same-property unit-unit separation and may overlap allies.
    /// Buildings, resource nodes, and map obstacles still collide normally.
    pub can_stack: bool,
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub enum AttackPhase {
    Ready,
    Windup { ticks_left: u16, target_id: u32 },
    Backswing { ticks_left: u16 },
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
#[repr(u8)]
pub enum ResourceKind {
    Alloy = 0,     // Ferrite Alloy (Matter)
    Flux = 1,      // Plasma Flux (Energy)
    Resonance = 2, // Resonance Crystal (Exotic Catalyst)
}

impl ResourceKind {
    pub fn from_u8(v: u8) -> Option<Self> {
        match v {
            0 => Some(Self::Alloy),
            1 => Some(Self::Flux),
            2 => Some(Self::Resonance),
            _ => None,
        }
    }

    pub const fn shuttle_payload(self) -> i32 {
        match self {
            Self::Alloy => 14,
            Self::Flux => 12,
            Self::Resonance => 10,
        }
    }

    pub const fn pylon_rate_per_sec(self) -> i32 {
        match self {
            Self::Alloy => 6,
            Self::Flux => 5,
            Self::Resonance => 4,
        }
    }

    pub const fn tendril_rate_per_sec(self, tended: bool) -> i32 {
        match (self, tended) {
            (Self::Alloy, false) => 5,
            (Self::Flux, false) => 4,
            (Self::Resonance, false) => 4,
            (Self::Alloy, true) => 7,
            (Self::Flux, true) => 6,
            (Self::Resonance, true) => 6,
        }
    }
}

#[derive(Clone, Debug)]
pub struct ResourceNode {
    pub id: u32,
    pub kind: ResourceKind,
    pub x: Fx,
    pub y: Fx,
    pub z: Fx,
    pub radius: Fx,
    pub amount: i32,
    pub max_amount: i32,
    pub claimed_by_building: Option<u32>,
    /// Unit id of the single harvester holding this node. At most one harvester
    /// may occupy a node at a time; waiters keep a Gather order but do not claim.
    pub occupied_by: Option<u32>,
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
#[repr(u8)]
pub enum BuildingKind {
    CommandHQ = 0,
    SiphonPylon = 1,
    BloomTendril = 2,
    /// Vanguard T1/T2 production: Ranger + Aegis.
    DropArmory = 3,
    /// Vanguard T3 production: Valkyrie Walker, Vulcan Siege Strider, Argus Faraday Strider.
    StriderGantry = 4,
    /// Axiom T1/T2 production: Vector Drone + Tessera.
    ChassisCompiler = 5,
    /// Axiom T3 production: Nanite Weaver, Prism Obelisk, Sanctum Warden.
    SingularityForge = 6,
    /// Xenovir T1/T2 production: Nyx Lasher + Vesper Slinger.
    GestationPolyp = 7,
    /// Xenovir T3 production: Maw Leviathan, Veil Cantor, Umbra Bombard.
    ChrysalisPit = 8,
    /// Axiom long-range precision beam defense.
    AxiomSentinel = 9,
    /// Vanguard armored splash anti-ground cannon bunker.
    VanguardBastion = 10,
    /// Xenovir bio-plasma spine that slows and burns.
    XenovirSpine = 11,
    /// Vanguard supply depot. Raises the team supply cap.
    VanguardSupplyDepot = 12,
    /// Axiom supply capacitor. Raises the team supply cap.
    AxiomSupplyCapacitor = 13,
    /// Xenovir supply node. Raises the team supply cap.
    XenovirSupplyNode = 14,
}

/// Hitscan / projectile identity codes stored on ShotFired.radius for turret VFX.
pub const TURRET_SHOT_SENTINEL: i32 = 209;
pub const TURRET_SHOT_BASTION: i32 = 210;
pub const TURRET_SHOT_SPINE: i32 = 211;

#[derive(Copy, Clone, Debug)]
pub struct BuildingStats {
    pub radius: Fx,
    pub max_hp: Fx,
    pub max_shield: Fx,
    pub armor: Fx,
}

#[derive(Copy, Clone, Debug)]
pub struct TurretStats {
    pub range: Fx,
    pub min_range: Fx,
    pub damage: Fx,
    pub splash_radius: Fx,
    pub cooldown: u16,
    pub projectile_speed: Fx,
    pub hits_ground: bool,
    pub hits_air: bool,
    pub slow_ticks: u16,
    pub dot_ticks: u16,
    pub shot_code: i32,
    pub projectile_kind: UnitKind,
}

impl BuildingKind {
    pub fn from_u8(v: u8) -> Option<Self> {
        match v {
            0 => Some(Self::CommandHQ),
            1 => Some(Self::SiphonPylon),
            2 => Some(Self::BloomTendril),
            3 => Some(Self::DropArmory),
            4 => Some(Self::StriderGantry),
            5 => Some(Self::ChassisCompiler),
            6 => Some(Self::SingularityForge),
            7 => Some(Self::GestationPolyp),
            8 => Some(Self::ChrysalisPit),
            9 => Some(Self::AxiomSentinel),
            10 => Some(Self::VanguardBastion),
            11 => Some(Self::XenovirSpine),
            12 => Some(Self::VanguardSupplyDepot),
            13 => Some(Self::AxiomSupplyCapacitor),
            14 => Some(Self::XenovirSupplyNode),
            _ => None,
        }
    }

    pub const fn is_production(self) -> bool {
        matches!(
            self,
            Self::CommandHQ
                | Self::DropArmory
                | Self::StriderGantry
                | Self::ChassisCompiler
                | Self::SingularityForge
                | Self::GestationPolyp
                | Self::ChrysalisPit
        )
    }

    pub const fn is_extractor(self) -> bool {
        matches!(self, Self::SiphonPylon | Self::BloomTendril)
    }

    pub const fn is_turret(self) -> bool {
        matches!(
            self,
            Self::AxiomSentinel | Self::VanguardBastion | Self::XenovirSpine
        )
    }

    pub const fn is_supply(self) -> bool {
        matches!(
            self,
            Self::VanguardSupplyDepot | Self::AxiomSupplyCapacitor | Self::XenovirSupplyNode
        )
    }

    /// Faction supply structure that raises the population cap.
    pub const fn supply_for(faction: Faction) -> Self {
        match faction {
            Faction::Vanguard => Self::VanguardSupplyDepot,
            Faction::Axiom => Self::AxiomSupplyCapacitor,
            Faction::Xenovir => Self::XenovirSupplyNode,
        }
    }

    /// Extra T1/T2 and T3 producers the player can construct. Command HQ is unique.
    pub const fn is_constructable(self) -> bool {
        matches!(
            self,
            Self::DropArmory
                | Self::StriderGantry
                | Self::ChassisCompiler
                | Self::SingularityForge
                | Self::GestationPolyp
                | Self::ChrysalisPit
                | Self::AxiomSentinel
                | Self::VanguardBastion
                | Self::XenovirSpine
                | Self::VanguardSupplyDepot
                | Self::AxiomSupplyCapacitor
                | Self::XenovirSupplyNode
        )
    }

    /// True when placement and self-compilation require a friendly Axiom Mesh-Link build field.
    /// `AxiomSupplyCapacitor` returns `false` so Axiom can expand its field.
    pub const fn requires_mesh_link_field(self) -> bool {
        matches!(
            self,
            Self::ChassisCompiler | Self::SingularityForge | Self::AxiomSentinel
        )
    }

    /// True when a worker (`FabricatorDrone`) must physically arrive to seed construction.
    /// Vanguard uses Orbital Drop-In; Xenovir grows directly from BioBloom.
    pub const fn requires_worker_seed(self) -> bool {
        matches!(self.faction(), Some(Faction::Axiom))
    }

    pub const fn faction(self) -> Option<Faction> {
        match self {
            Self::DropArmory
            | Self::StriderGantry
            | Self::VanguardBastion
            | Self::VanguardSupplyDepot => Some(Faction::Vanguard),
            Self::ChassisCompiler
            | Self::SingularityForge
            | Self::SiphonPylon
            | Self::AxiomSentinel
            | Self::AxiomSupplyCapacitor => Some(Faction::Axiom),
            Self::GestationPolyp
            | Self::ChrysalisPit
            | Self::BloomTendril
            | Self::XenovirSpine
            | Self::XenovirSupplyNode => Some(Faction::Xenovir),
            Self::CommandHQ => None,
        }
    }

    /// Faction turret for this race, if any.
    pub const fn turret_for(faction: Faction) -> Self {
        match faction {
            Faction::Vanguard => Self::VanguardBastion,
            Faction::Axiom => Self::AxiomSentinel,
            Faction::Xenovir => Self::XenovirSpine,
        }
    }

    /// T1/T2 producer required before this turret can be placed.
    pub const fn tech_requirement(self) -> Option<Self> {
        match self {
            Self::AxiomSentinel => Some(Self::ChassisCompiler),
            Self::VanguardBastion => Some(Self::DropArmory),
            Self::XenovirSpine => Some(Self::GestationPolyp),
            _ => None,
        }
    }

    /// Construction cost `(alloy, flux, resonance)` for extra production buildings.
    pub const fn construct_cost(self) -> Option<(i32, i32, i32)> {
        match self {
            Self::DropArmory | Self::ChassisCompiler | Self::GestationPolyp => Some((150, 40, 0)),
            Self::StriderGantry | Self::SingularityForge | Self::ChrysalisPit => {
                Some((200, 80, 40))
            }
            Self::AxiomSentinel => Some((125, 55, 0)),
            Self::VanguardBastion => Some((150, 40, 0)),
            Self::XenovirSpine => Some((110, 35, 0)),
            Self::VanguardSupplyDepot | Self::AxiomSupplyCapacitor | Self::XenovirSupplyNode => {
                Some((100, 0, 0))
            }
            _ => None,
        }
    }

    /// Worker-driven construction duration in simulation ticks.
    pub const fn construct_ticks(self) -> u16 {
        match self {
            Self::DropArmory | Self::ChassisCompiler | Self::GestationPolyp => 1080,
            Self::StriderGantry | Self::SingularityForge | Self::ChrysalisPit => 1440,
            Self::AxiomSentinel => 960,
            Self::VanguardBastion => 1080,
            Self::XenovirSpine => 900,
            Self::VanguardSupplyDepot | Self::AxiomSupplyCapacitor | Self::XenovirSupplyNode => 720,
            _ => 0,
        }
    }

    /// Supply granted while this structure is alive and fully constructed.
    pub const fn supply_provided(self) -> i32 {
        match self {
            Self::CommandHQ => 20,
            Self::DropArmory | Self::ChassisCompiler | Self::GestationPolyp => 8,
            Self::StriderGantry | Self::SingularityForge | Self::ChrysalisPit => 8,
            Self::SiphonPylon | Self::BloomTendril => 0,
            Self::AxiomSentinel | Self::VanguardBastion | Self::XenovirSpine => 0,
            Self::VanguardSupplyDepot | Self::AxiomSupplyCapacitor | Self::XenovirSupplyNode => 8,
        }
    }

    /// True when this structure is allowed to queue `kind` for `faction`.
    /// Command HQ always trains harvesters; combat units use HQ only as a destroyed-producer fallback
    /// and that check lives in the train command (needs the live building list).
    pub fn trains_unit(self, faction: Faction, kind: UnitKind) -> bool {
        if kind.faction() != faction {
            return false;
        }
        if matches!(kind, UnitKind::RazorMite) {
            return false;
        }
        if kind.is_harvester() {
            return matches!(self, Self::CommandHQ);
        }
        matches!(self, Self::CommandHQ) || Self::producer_for(faction, kind) == self
    }

    /// Which structure queues `kind` for `faction`. Harvesters stay on Command HQ.
    pub const fn producer_for(faction: Faction, kind: UnitKind) -> Self {
        if kind.is_harvester() {
            return Self::CommandHQ;
        }
        match faction {
            Faction::Vanguard => {
                if kind.is_vanguard_strider() {
                    Self::StriderGantry
                } else {
                    Self::DropArmory
                }
            }
            Faction::Axiom => {
                if kind.is_axiom_forge_unit() {
                    Self::SingularityForge
                } else {
                    Self::ChassisCompiler
                }
            }
            Faction::Xenovir => {
                if kind.is_xenovir_pit_unit() {
                    Self::ChrysalisPit
                } else {
                    Self::GestationPolyp
                }
            }
        }
    }

    pub const fn stats(self, faction: Faction) -> BuildingStats {
        match self {
            Self::CommandHQ => BuildingStats {
                radius: Fx::from_ratio(262, 100),
                max_hp: Fx::from_int(1800),
                max_shield: if matches!(faction, Faction::Axiom) {
                    Fx::from_int(500)
                } else {
                    Fx::ZERO
                },
                armor: Fx::ZERO,
            },
            Self::SiphonPylon => BuildingStats {
                radius: Fx::from_ratio(64, 100),
                max_hp: Fx::from_int(220),
                max_shield: Fx::from_int(140),
                armor: Fx::ZERO,
            },
            Self::BloomTendril => BuildingStats {
                radius: Fx::from_ratio(72, 100),
                max_hp: Fx::from_int(280),
                max_shield: Fx::ZERO,
                armor: Fx::ZERO,
            },
            Self::DropArmory => BuildingStats {
                radius: Fx::from_ratio(210, 100),
                max_hp: Fx::from_int(1100),
                max_shield: Fx::ZERO,
                armor: Fx::ZERO,
            },
            Self::StriderGantry => BuildingStats {
                radius: Fx::from_ratio(210, 100),
                max_hp: Fx::from_int(1300),
                max_shield: Fx::ZERO,
                armor: Fx::ZERO,
            },
            Self::ChassisCompiler => BuildingStats {
                radius: Fx::from_ratio(152, 100),
                max_hp: Fx::from_int(1100),
                max_shield: if matches!(faction, Faction::Axiom) {
                    Fx::from_int(280)
                } else {
                    Fx::ZERO
                },
                armor: Fx::ZERO,
            },
            Self::SingularityForge => BuildingStats {
                radius: Fx::from_ratio(168, 100),
                max_hp: Fx::from_int(1300),
                max_shield: if matches!(faction, Faction::Axiom) {
                    Fx::from_int(320)
                } else {
                    Fx::ZERO
                },
                armor: Fx::ZERO,
            },
            Self::GestationPolyp => BuildingStats {
                radius: Fx::from_ratio(152, 100),
                max_hp: Fx::from_int(1100),
                max_shield: Fx::ZERO,
                armor: Fx::ZERO,
            },
            Self::ChrysalisPit => BuildingStats {
                radius: Fx::from_ratio(210, 100),
                max_hp: Fx::from_int(1300),
                max_shield: Fx::ZERO,
                armor: Fx::ZERO,
            },
            Self::AxiomSentinel => BuildingStats {
                radius: Fx::from_ratio(108, 100),
                max_hp: Fx::from_int(420),
                max_shield: Fx::from_int(180),
                armor: Fx::from_int(1),
            },
            Self::VanguardBastion => BuildingStats {
                radius: Fx::from_ratio(132, 100),
                max_hp: Fx::from_int(780),
                max_shield: Fx::ZERO,
                armor: Fx::from_int(3),
            },
            Self::XenovirSpine => BuildingStats {
                radius: Fx::from_ratio(114, 100),
                max_hp: Fx::from_int(510),
                max_shield: Fx::ZERO,
                armor: Fx::from_int(1),
            },
            Self::VanguardSupplyDepot => BuildingStats {
                radius: Fx::from_ratio(120, 100),
                max_hp: Fx::from_int(600),
                max_shield: Fx::ZERO,
                armor: Fx::from_int(1),
            },
            Self::AxiomSupplyCapacitor => BuildingStats {
                radius: Fx::from_ratio(120, 100),
                max_hp: Fx::from_int(440),
                max_shield: Fx::from_int(140),
                armor: Fx::ZERO,
            },
            Self::XenovirSupplyNode => BuildingStats {
                radius: Fx::from_ratio(120, 100),
                max_hp: Fx::from_int(520),
                max_shield: Fx::ZERO,
                armor: Fx::ZERO,
            },
        }
    }

    pub const fn turret_stats(self) -> Option<TurretStats> {
        match self {
            Self::AxiomSentinel => Some(TurretStats {
                range: Fx::from_ratio(92, 10),
                min_range: Fx::ZERO,
                damage: Fx::from_int(18),
                splash_radius: Fx::ZERO,
                cooldown: 48,
                projectile_speed: Fx::ZERO,
                hits_ground: true,
                hits_air: true,
                slow_ticks: 0,
                dot_ticks: 0,
                shot_code: TURRET_SHOT_SENTINEL,
                projectile_kind: UnitKind::PrismObelisk,
            }),
            Self::VanguardBastion => Some(TurretStats {
                range: Fx::from_ratio(70, 10),
                min_range: Fx::from_ratio(16, 10),
                damage: Fx::from_int(22),
                splash_radius: Fx::from_ratio(145, 100),
                cooldown: 72,
                projectile_speed: Fx::from_ratio(92, 10),
                hits_ground: true,
                hits_air: false,
                slow_ticks: 0,
                dot_ticks: 0,
                shot_code: TURRET_SHOT_BASTION,
                projectile_kind: UnitKind::Aegis,
            }),
            Self::XenovirSpine => Some(TurretStats {
                range: Fx::from_ratio(68, 10),
                min_range: Fx::ZERO,
                damage: Fx::from_int(12),
                splash_radius: Fx::from_ratio(55, 100),
                cooldown: 54,
                projectile_speed: Fx::from_ratio(78, 10),
                hits_ground: true,
                hits_air: true,
                slow_ticks: 120,
                dot_ticks: 180,
                shot_code: TURRET_SHOT_SPINE,
                projectile_kind: UnitKind::VesperSlinger,
            }),
            _ => None,
        }
    }
}

#[derive(Clone, Debug)]
pub struct Building {
    pub id: u32,
    pub team: u8,
    pub faction: Faction,
    pub kind: BuildingKind,
    pub x: Fx,
    pub y: Fx,
    pub z: Fx,
    pub radius: Fx,
    pub hp: Fx,
    pub max_hp: Fx,
    pub shield: Fx,
    pub max_shield: Fx,
    pub shield_regen_delay: u16,
    pub target_node_id: Option<u32>,
    pub harvest_timer: u16,
    pub bloom_timer: u16,
    pub train_queue: Vec<UnitKind>,
    pub train_ticks_left: u16,
    pub train_total_ticks: u16,
    pub alive: bool,
    /// Remaining construction ticks. `0` with `construct_total_ticks == 0` means complete.
    pub construct_ticks_left: u16,
    pub construct_total_ticks: u16,
    pub builder_id: Option<u32>,
    /// True once construction is actively unfolding/self-compiling (always true for
    /// Vanguard drop-ins and Xenovir bloom growth; flipped true for Axiom when the
    /// FabricatorDrone arrives to seed the beacon).
    pub build_seeded: bool,
    pub rally_set: bool,
    pub rally_x: Fx,
    pub rally_y: Fx,
    pub rally_node_id: Option<u32>,
    /// Remaining weapon cooldown for defensive turrets.
    pub weapon_cooldown: u16,
    /// Current turret target unit id (`0` if idle).
    pub turret_target_id: u32,
    /// Ticks remaining to play the Attack clip after a shot.
    pub attack_flash_ticks: u16,
    /// True while this structure currently occupies nav-grid cells.
    pub nav_stamped: bool,
}

impl Building {
    pub fn is_complete(&self) -> bool {
        self.construct_total_ticks == 0 || self.construct_ticks_left == 0
    }

    pub fn is_operational(&self) -> bool {
        self.alive && self.is_complete()
    }

    pub fn construct_progress_ratio(&self) -> i32 {
        if self.is_complete() {
            return 100;
        }
        let total = self.construct_total_ticks.max(1) as i32;
        let done = total - self.construct_ticks_left as i32;
        ((done * 100) / total).clamp(0, 100)
    }

    pub fn completed(
        id: u32,
        team: u8,
        faction: Faction,
        kind: BuildingKind,
        x: Fx,
        y: Fx,
        z: Fx,
    ) -> Self {
        let stats = kind.stats(faction);
        Self {
            id,
            team,
            faction,
            kind,
            x,
            y,
            z,
            radius: stats.radius,
            hp: stats.max_hp,
            max_hp: stats.max_hp,
            shield: stats.max_shield,
            max_shield: stats.max_shield,
            shield_regen_delay: 0,
            target_node_id: None,
            harvest_timer: 0,
            bloom_timer: 0,
            train_queue: Vec::new(),
            train_ticks_left: 0,
            train_total_ticks: 0,
            alive: true,
            construct_ticks_left: 0,
            construct_total_ticks: 0,
            builder_id: None,
            build_seeded: true,
            rally_set: false,
            rally_x: x,
            rally_y: y,
            rally_node_id: None,
            weapon_cooldown: 0,
            turret_target_id: 0,
            attack_flash_ticks: 0,
            nav_stamped: true,
        }
    }
}

#[derive(Copy, Clone, Debug)]
pub struct TeamEconomy {
    pub alloy: i32,
    pub flux: i32,
    pub resonance: i32,
    pub weapon_level: u8,
    pub armor_level: u8,
    pub overdrive_level: u8,
}

impl Default for TeamEconomy {
    fn default() -> Self {
        Self {
            alloy: STARTING_ALLOY * TEST_MODE_STARTING_RESOURCE_MULTIPLIER,
            flux: STARTING_FLUX * TEST_MODE_STARTING_RESOURCE_MULTIPLIER,
            resonance: STARTING_RESONANCE * TEST_MODE_STARTING_RESOURCE_MULTIPLIER,
            weapon_level: 0,
            armor_level: 0,
            overdrive_level: 0,
        }
    }
}

impl TeamEconomy {
    pub fn can_afford(&self, alloy: i32, flux: i32, resonance: i32) -> bool {
        self.alloy >= alloy && self.flux >= flux && self.resonance >= resonance
    }

    pub fn spend(&mut self, alloy: i32, flux: i32, resonance: i32) -> bool {
        if !self.can_afford(alloy, flux, resonance) {
            return false;
        }
        self.alloy -= alloy;
        self.flux -= flux;
        self.resonance -= resonance;
        true
    }

    pub fn add_resource(&mut self, kind: ResourceKind, amount: i32) {
        match kind {
            ResourceKind::Alloy => self.alloy += amount,
            ResourceKind::Flux => self.flux += amount,
            ResourceKind::Resonance => self.resonance += amount,
        }
    }

    /// Upgrade cost `(alloy, flux, resonance)` for `upgrade_id` (0=Weapons, 1=Armor, 2=Overdrive).
    pub fn upgrade_cost(upgrade_id: u8, current_level: u8) -> Option<(i32, i32, i32)> {
        if current_level >= 3 || upgrade_id > 2 {
            return None;
        }
        let lvl = (current_level + 1) as i32;
        Some((70 * lvl, 45 * lvl, 35 * lvl))
    }

    pub fn level_of(&self, upgrade_id: u8) -> u8 {
        match upgrade_id {
            0 => self.weapon_level,
            1 => self.armor_level,
            2 => self.overdrive_level,
            _ => 3,
        }
    }
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub enum Order {
    Idle,
    Move {
        x: Fx,
        y: Fx,
    },
    AttackMove {
        x: Fx,
        y: Fx,
    },
    AttackTarget {
        target_id: u32,
    },
    HoldPosition,
    Patrol {
        ax: Fx,
        ay: Fx,
        bx: Fx,
        by: Fx,
        to_b: bool,
    },
    Gather {
        node_id: u32,
    },
    AttackBuilding {
        building_id: u32,
    },
    Build {
        building_id: u32,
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
    pub order_queue: Vec<Order>,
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
    pub in_faraday_aura: bool,
    pub in_sanctuary_aura: bool,
    pub alive: bool,
    pub leash_x: Fx,
    pub leash_y: Fx,
    pub anim_phase: u16,
    pub carry_kind: Option<ResourceKind>,
    pub carry_amount: i32,
    pub harvest_ticks: u16,
    pub harvest_node_id: Option<u32>,
    /// Locked wait-ring angle while queued outside an occupied node. `-1` when unset.
    pub harvest_wait_angle: i32,
    /// Ticks without meaningful progress toward the current move goal.
    pub stuck_ticks: u16,
    /// Best remaining distance to the active move goal (for stuck detection).
    pub progress_dist: Fx,
    /// Last enemy unit that damaged this unit (`0` if none). Used for idle retaliation.
    pub last_attacker_id: u32,
    /// Parent production building while the unit is walking/driving out of the bay.
    pub exiting_building_id: Option<u32>,
    /// World point just outside the parent building along the chosen exit axis.
    pub exit_target_x: Fx,
    pub exit_target_y: Fx,
    /// Remaining ticks before a stuck exit is force-cleared.
    pub exit_ticks_left: u16,
    /// Ticks to wait inside the production bay before moving out (e.g. while Singularity Forge rings clear).
    pub exit_wait_ticks: u16,
    /// Rally / gather / idle order applied once the unit clears the bay.
    pub pending_exit_order: Order,
    /// After emerging, auto-assign the nearest resource node (harvesters with no rally).
    pub pending_auto_gather: bool,
    /// Remaining Xenovir Spine slow ticks (`-30%` move speed).
    pub spine_slow_ticks: u16,
    /// Remaining Xenovir Spine damage-over-time ticks.
    pub spine_dot_ticks: u16,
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
            order_queue: Vec::new(),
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
            in_faraday_aura: false,
            in_sanctuary_aura: false,
            alive: true,
            leash_x: x,
            leash_y: y,
            anim_phase: (id as u16).wrapping_mul(17) % 60,
            carry_kind: None,
            carry_amount: 0,
            harvest_ticks: 0,
            harvest_node_id: None,
            harvest_wait_angle: -1,
            stuck_ticks: 0,
            progress_dist: Fx::from_int(9999),
            last_attacker_id: 0,
            exiting_building_id: None,
            exit_target_x: x,
            exit_target_y: y,
            exit_ticks_left: 0,
            exit_wait_ticks: 0,
            pending_exit_order: Order::Idle,
            pending_auto_gather: false,
            spine_slow_ticks: 0,
            spine_dot_ticks: 0,
        }
    }

    #[inline]
    pub fn is_exiting_building(&self) -> bool {
        self.exiting_building_id.is_some()
    }

    pub fn clear_building_exit(&mut self) {
        self.exiting_building_id = None;
        self.exit_ticks_left = 0;
        self.exit_wait_ticks = 0;
        self.pending_exit_order = Order::Idle;
        self.pending_auto_gather = false;
    }

    pub fn effective_speed_with_overdrive(&self, overdrive_level: u8) -> Fx {
        let mut spd = self.effective_speed();
        if overdrive_level > 0 {
            let pct = 100 + (overdrive_level as i32) * 10;
            spd = spd.mul(Fx::from_ratio(pct, 100));
        }
        spd
    }

    pub fn effective_speed(&self) -> Fx {
        let mut spd = self.kind.stats().speed;
        if self.kind == UnitKind::Ranger && self.buff_ticks > 0 {
            spd = spd.mul(Fx::from_ratio(145, 100)); // +45% Dash burst
        }
        if self.kind == UnitKind::Aegis && self.buff_ticks > 0 {
            spd = spd.mul(Fx::from_ratio(65, 100)); // Phalanx braced movement
        }
        if self.kind == UnitKind::Vulcan && self.buff_ticks > 0 {
            spd = spd.mul(Fx::from_ratio(40, 100)); // Anchor Barrage spades locked
        }
        if self.kind == UnitKind::UmbraBombard && self.buff_ticks > 0 {
            spd = spd.mul(Fx::from_ratio(40, 100)); // Cauterize Volley legs braced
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
        if self.spine_slow_ticks > 0 {
            spd = spd.mul(Fx::from_ratio(70, 100)); // -30% Xenovir Spine plasma slow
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
        if self.kind == UnitKind::Vulcan && self.buff_ticks > 0 {
            cd = (cd * 70) / 100; // Anchor Barrage fire-for-effect
        }
        if self.kind == UnitKind::UmbraBombard && self.buff_ticks > 0 {
            cd = (cd * 68) / 100; // Cauterize Volley salvo cadence
        }
        if self.kind == UnitKind::Argus && self.buff_ticks > 0 {
            cd = (cd * 72) / 100; // Faraday Overdrive flak surge
        }
        if self.kind == UnitKind::PrismObelisk && self.buff_ticks > 0 {
            cd = (cd * 68) / 100; // Refraction Beam cadence surge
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
    /// Unit id of the shooter, used so idle victims can retaliate.
    pub attacker_id: u32,
    /// Xenovir Spine spit: apply slow + damage over time on hit.
    pub spine_payload: bool,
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
    FaradayAura = 3,
    SanctuaryAura = 4,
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
    HarvestPulse = 10,
    BuildingPlaced = 11,
    UnitTrained = 12,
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
