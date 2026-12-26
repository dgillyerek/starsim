//! Data-driven catalog replacing hardcoded unit/building/ability assumptions.
//!
//! `DataCatalog::default_catalog()` reproduces the exact current 19 units (`0..18`),
//! 9 buildings (`0..8`), and 15 faction signature abilities as serializable data.
//! Mods and custom maps apply partial JSON overlays via `apply_overlay_json()`.

use crate::effects::{BehaviorDef, EffectDef};
use crate::fixed::Fx;
use crate::json::{parse_json, write_fx, write_json_str, JsonValue};
use crate::types::{BuildingKind, Faction, UnitCost, UnitKind, UnitStats, ZoneKind};

#[derive(Copy, Clone, Debug, PartialEq, Eq, Hash)]
pub struct UnitDefId(pub u16);

#[derive(Copy, Clone, Debug, PartialEq, Eq, Hash)]
pub struct BuildingDefId(pub u16);

#[derive(Copy, Clone, Debug, PartialEq, Eq, Hash)]
pub struct AbilityDefId(pub u16);

#[derive(Clone, Debug)]
pub struct AbilityDef {
    pub id: AbilityDefId,
    pub name: String,
    pub cooldown_ticks: u16,
    pub effect: EffectDef,
}

#[derive(Clone, Debug)]
pub struct UnitDef {
    pub id: UnitDefId,
    pub name: String,
    pub faction: Faction,
    pub model_slug: String,
    pub hovers: bool,
    pub is_harvester: bool,
    pub stats: UnitStats,
    pub cost: UnitCost,
    pub ability_id: Option<AbilityDefId>,
}

#[derive(Clone, Debug)]
pub struct BuildingDef {
    pub id: BuildingDefId,
    pub name: String,
    pub faction: Option<Faction>,
    pub model_slug: String,
    pub radius: Fx,
    pub max_hp: Fx,
    pub max_shield: Fx,
    pub cost_alloy: i32,
    pub cost_flux: i32,
    pub cost_resonance: i32,
}

#[derive(Clone, Debug)]
pub struct DataCatalog {
    pub units: Vec<UnitDef>,
    pub buildings: Vec<BuildingDef>,
    pub abilities: Vec<AbilityDef>,
}

impl Default for DataCatalog {
    fn default() -> Self {
        Self::default_catalog()
    }
}

impl DataCatalog {
    pub fn default_catalog() -> Self {
        let abilities = vec![
            // 0: Ranger — Thruster Dash
            AbilityDef {
                id: AbilityDefId(0),
                name: "Thruster Dash".to_string(),
                cooldown_ticks: 360,
                effect: EffectDef::Composite(vec![
                    EffectDef::DashOrTeleport {
                        max_dist: Fx::from_ratio(42, 10),
                        ignore_cliffs: false,
                        pounce_ticks: 0,
                    },
                    EffectDef::ApplyBehavior {
                        behavior: BehaviorDef {
                            id: 1,
                            duration_ticks: 240,
                            speed_mult_pct: 145,
                            rof_mult_pct: 65,
                            damage_taken_pct: 100,
                            silence: false,
                            emit_zone: None,
                            emit_zone_radius: Fx::ZERO,
                        },
                    },
                ]),
            },
            // 1: Aegis — Lock Phalanx
            AbilityDef {
                id: AbilityDefId(1),
                name: "Lock Phalanx".to_string(),
                cooldown_ticks: 600,
                effect: EffectDef::Composite(vec![
                    EffectDef::ApplyBehavior {
                        behavior: BehaviorDef {
                            id: 2,
                            duration_ticks: 300,
                            speed_mult_pct: 65,
                            rof_mult_pct: 100,
                            damage_taken_pct: 55,
                            silence: false,
                            emit_zone: Some(ZoneKind::PhalanxAura),
                            emit_zone_radius: Fx::from_int(3),
                        },
                    },
                    EffectDef::CreateZone {
                        kind: ZoneKind::PhalanxAura,
                        radius: Fx::from_int(3),
                        duration_ticks: 300,
                        clamp_range: Fx::ZERO,
                    },
                ]),
            },
            // 2: Valkyrie — Overcharge Rail
            AbilityDef {
                id: AbilityDefId(2),
                name: "Overcharge Rail".to_string(),
                cooldown_ticks: 480,
                effect: EffectDef::ResetWeaponCooldown,
            },
            // 3: VectorDrone — Overclock Sync
            AbilityDef {
                id: AbilityDefId(3),
                name: "Overclock Sync".to_string(),
                cooldown_ticks: 480,
                effect: EffectDef::Composite(vec![
                    EffectDef::RestoreShield {
                        amount: Fx::from_int(18),
                    },
                    EffectDef::ApplyBehavior {
                        behavior: BehaviorDef {
                            id: 3,
                            duration_ticks: 180,
                            speed_mult_pct: 120,
                            rof_mult_pct: 85,
                            damage_taken_pct: 100,
                            silence: false,
                            emit_zone: None,
                            emit_zone_radius: Fx::ZERO,
                        },
                    },
                ]),
            },
            // 4: Tessera — Form Shift
            AbilityDef {
                id: AbilityDefId(4),
                name: "Form Shift".to_string(),
                cooldown_ticks: 180,
                effect: EffectDef::ToggleFormMode,
            },
            // 5: NaniteWeaver — EMP Pulse
            AbilityDef {
                id: AbilityDefId(5),
                name: "EMP Pulse".to_string(),
                cooldown_ticks: 540,
                effect: EffectDef::AreaSearch {
                    radius: Fx::from_ratio(36, 10),
                    enemies_only: true,
                    max_targets: 48,
                    child: Box::new(EffectDef::Composite(vec![
                        EffectDef::Damage {
                            amount: Fx::from_int(65),
                            ignore_armor: true,
                            shield_only: true,
                        },
                        EffectDef::ApplyBehavior {
                            behavior: BehaviorDef {
                                id: 4,
                                duration_ticks: 210,
                                speed_mult_pct: 100,
                                rof_mult_pct: 100,
                                damage_taken_pct: 100,
                                silence: true,
                                emit_zone: None,
                                emit_zone_radius: Fx::ZERO,
                            },
                        },
                    ])),
                },
            },
            // 6: NyxLasher — Shadow Pounce
            AbilityDef {
                id: AbilityDefId(6),
                name: "Shadow Pounce".to_string(),
                cooldown_ticks: 360,
                effect: EffectDef::DashOrTeleport {
                    max_dist: Fx::from_ratio(75, 10),
                    ignore_cliffs: true,
                    pounce_ticks: 14,
                },
            },
            // 7: VesperSlinger — Spore Surge
            AbilityDef {
                id: AbilityDefId(7),
                name: "Spore Surge".to_string(),
                cooldown_ticks: 480,
                effect: EffectDef::CreateZone {
                    kind: ZoneKind::BioBloom,
                    radius: Fx::from_ratio(34, 10),
                    duration_ticks: 330,
                    clamp_range: Fx::from_int(9),
                },
            },
            // 8: MawLeviathan — Bio-Nova
            AbilityDef {
                id: AbilityDefId(8),
                name: "Bio-Nova".to_string(),
                cooldown_ticks: 540,
                effect: EffectDef::Composite(vec![
                    EffectDef::CreateZone {
                        kind: ZoneKind::BioBloom,
                        radius: Fx::from_ratio(38, 10),
                        duration_ticks: 270,
                        clamp_range: Fx::ZERO,
                    },
                    EffectDef::AreaSearch {
                        radius: Fx::from_ratio(38, 10),
                        enemies_only: true,
                        max_targets: 48,
                        child: Box::new(EffectDef::Damage {
                            amount: Fx::from_int(36),
                            ignore_armor: false,
                            shield_only: false,
                        }),
                    },
                ]),
            },
            // 9: Vulcan — Anchor Barrage
            AbilityDef {
                id: AbilityDefId(9),
                name: "Anchor Barrage".to_string(),
                cooldown_ticks: 540,
                effect: EffectDef::Composite(vec![
                    EffectDef::ResetWeaponCooldown,
                    EffectDef::ApplyBehavior {
                        behavior: BehaviorDef {
                            id: 5,
                            duration_ticks: 240,
                            speed_mult_pct: 40,
                            rof_mult_pct: 70,
                            damage_taken_pct: 100,
                            silence: false,
                            emit_zone: None,
                            emit_zone_radius: Fx::ZERO,
                        },
                    },
                ]),
            },
            // 10: Argus — Faraday Overdrive
            AbilityDef {
                id: AbilityDefId(10),
                name: "Faraday Overdrive".to_string(),
                cooldown_ticks: 600,
                effect: EffectDef::Composite(vec![
                    EffectDef::ApplyBehavior {
                        behavior: BehaviorDef {
                            id: 6,
                            duration_ticks: 300,
                            speed_mult_pct: 100,
                            rof_mult_pct: 72,
                            damage_taken_pct: 100,
                            silence: false,
                            emit_zone: Some(ZoneKind::FaradayAura),
                            emit_zone_radius: Fx::from_ratio(34, 10),
                        },
                    },
                    EffectDef::CreateZone {
                        kind: ZoneKind::FaradayAura,
                        radius: Fx::from_ratio(34, 10),
                        duration_ticks: 300,
                        clamp_range: Fx::ZERO,
                    },
                ]),
            },
            // 11: Prism Obelisk — Refraction Beam
            AbilityDef {
                id: AbilityDefId(11),
                name: "Refraction Beam".to_string(),
                cooldown_ticks: 540,
                effect: EffectDef::Composite(vec![
                    EffectDef::ResetWeaponCooldown,
                    EffectDef::ApplyBehavior {
                        behavior: BehaviorDef {
                            id: 7,
                            duration_ticks: 240,
                            speed_mult_pct: 100,
                            rof_mult_pct: 68,
                            damage_taken_pct: 100,
                            silence: false,
                            emit_zone: None,
                            emit_zone_radius: Fx::ZERO,
                        },
                    },
                ]),
            },
            // 12: Sanctum Warden — Harmonic Sanctuary
            AbilityDef {
                id: AbilityDefId(12),
                name: "Harmonic Sanctuary".to_string(),
                cooldown_ticks: 600,
                effect: EffectDef::Composite(vec![
                    EffectDef::ApplyBehavior {
                        behavior: BehaviorDef {
                            id: 8,
                            duration_ticks: 300,
                            speed_mult_pct: 100,
                            rof_mult_pct: 100,
                            damage_taken_pct: 70,
                            silence: false,
                            emit_zone: Some(ZoneKind::SanctuaryAura),
                            emit_zone_radius: Fx::from_ratio(36, 10),
                        },
                    },
                    EffectDef::CreateZone {
                        kind: ZoneKind::SanctuaryAura,
                        radius: Fx::from_ratio(36, 10),
                        duration_ticks: 300,
                        clamp_range: Fx::ZERO,
                    },
                ]),
            },
            // 13: Veil Cantor — Choir Resonance
            AbilityDef {
                id: AbilityDefId(13),
                name: "Choir Resonance".to_string(),
                cooldown_ticks: 600,
                effect: EffectDef::Composite(vec![
                    EffectDef::CreateZone {
                        kind: ZoneKind::BioBloom,
                        radius: Fx::from_ratio(36, 10),
                        duration_ticks: 300,
                        clamp_range: Fx::ZERO,
                    },
                    EffectDef::ApplyBehavior {
                        behavior: BehaviorDef {
                            id: 9,
                            duration_ticks: 300,
                            speed_mult_pct: 100,
                            rof_mult_pct: 100,
                            damage_taken_pct: 100,
                            silence: false,
                            emit_zone: Some(ZoneKind::BioBloom),
                            emit_zone_radius: Fx::from_ratio(36, 10),
                        },
                    },
                ]),
            },
            // 14: Umbra Bombard — Cauterize Volley
            AbilityDef {
                id: AbilityDefId(14),
                name: "Cauterize Volley".to_string(),
                cooldown_ticks: 540,
                effect: EffectDef::Composite(vec![
                    EffectDef::ResetWeaponCooldown,
                    EffectDef::ApplyBehavior {
                        behavior: BehaviorDef {
                            id: 10,
                            duration_ticks: 240,
                            speed_mult_pct: 40,
                            rof_mult_pct: 68,
                            damage_taken_pct: 100,
                            silence: false,
                            emit_zone: Some(ZoneKind::BioBloom),
                            emit_zone_radius: Fx::from_ratio(28, 10),
                        },
                    },
                ]),
            },
        ];

        let unit_meta: [(UnitKind, &str, &str, Option<u16>); 19] = [
            (UnitKind::Ranger, "Ranger", "vanguard_ranger", Some(0)),
            (UnitKind::Aegis, "Aegis Enforcer", "vanguard_aegis", Some(1)),
            (
                UnitKind::Valkyrie,
                "Valkyrie Walker",
                "vanguard_valkyrie",
                Some(2),
            ),
            (
                UnitKind::VectorDrone,
                "Vector Drone",
                "axiom_vector",
                Some(3),
            ),
            (UnitKind::Tessera, "Tessera", "axiom_tessera", Some(4)),
            (
                UnitKind::NaniteWeaver,
                "Nanite Weaver",
                "axiom_weaver",
                Some(5),
            ),
            (UnitKind::RazorMite, "Razor-Mite", "axiom_mite", None),
            (UnitKind::NyxLasher, "Nyx Lasher", "xenovir_nyx", Some(6)),
            (
                UnitKind::VesperSlinger,
                "Vesper Slinger",
                "xenovir_vesper",
                Some(7),
            ),
            (
                UnitKind::MawLeviathan,
                "Maw Leviathan",
                "xenovir_maw",
                Some(8),
            ),
            (
                UnitKind::ScavengerRig,
                "Scavenger Rig",
                "vanguard_scavenger",
                None,
            ),
            (
                UnitKind::FabricatorDrone,
                "Fabricator Drone",
                "axiom_fabricator",
                None,
            ),
            (
                UnitKind::SporeForager,
                "Spore Forager",
                "xenovir_forager",
                None,
            ),
            (
                UnitKind::Vulcan,
                "Vulcan Siege Strider",
                "vanguard_vulcan",
                Some(9),
            ),
            (
                UnitKind::Argus,
                "Argus Faraday Strider",
                "vanguard_argus",
                Some(10),
            ),
            (
                UnitKind::PrismObelisk,
                "Prism Obelisk",
                "axiom_obelisk",
                Some(11),
            ),
            (
                UnitKind::SanctumWarden,
                "Sanctum Warden",
                "axiom_warden",
                Some(12),
            ),
            (
                UnitKind::VeilCantor,
                "Veil Cantor",
                "xenovir_cantor",
                Some(13),
            ),
            (
                UnitKind::UmbraBombard,
                "Umbra Bombard",
                "xenovir_bombard",
                Some(14),
            ),
        ];

        let units = unit_meta
            .iter()
            .map(|&(kind, name, slug, ab)| UnitDef {
                id: UnitDefId(kind as u16),
                name: name.to_string(),
                faction: kind.faction(),
                model_slug: slug.to_string(),
                hovers: kind.hovers(),
                is_harvester: kind.is_harvester(),
                stats: kind.stats(),
                cost: kind.cost(),
                ability_id: ab.map(AbilityDefId),
            })
            .collect();

        let bld_meta: [(BuildingKind, &str, &str); 9] = [
            (BuildingKind::CommandHQ, "Command HQ", "hq"),
            (
                BuildingKind::SiphonPylon,
                "Siphon Pylon",
                "axiom_siphon_pylon",
            ),
            (
                BuildingKind::BloomTendril,
                "Bloom Tendril",
                "xenovir_bloom_tendril",
            ),
            (
                BuildingKind::DropArmory,
                "Drop Armory",
                "vanguard_t12_drop_armory",
            ),
            (
                BuildingKind::StriderGantry,
                "Strider Gantry",
                "vanguard_t3_strider_gantry",
            ),
            (
                BuildingKind::ChassisCompiler,
                "Chassis Compiler",
                "axiom_t12_chassis_compiler",
            ),
            (
                BuildingKind::SingularityForge,
                "Singularity Forge",
                "axiom_t3_singularity_forge",
            ),
            (
                BuildingKind::GestationPolyp,
                "Gestation Polyp",
                "xenovir_t12_gestation_polyp",
            ),
            (
                BuildingKind::ChrysalisPit,
                "Chrysalis Pit",
                "xenovir_t3_chrysalis_pit",
            ),
        ];

        let buildings = bld_meta
            .iter()
            .map(|&(kind, name, slug)| {
                let fac = kind.faction();
                let st = kind.stats(fac.unwrap_or(Faction::Vanguard));
                let (ca, cf, cr) = kind.construct_cost().unwrap_or((0, 0, 0));
                BuildingDef {
                    id: BuildingDefId(kind as u16),
                    name: name.to_string(),
                    faction: fac,
                    model_slug: slug.to_string(),
                    radius: st.radius,
                    max_hp: st.max_hp,
                    max_shield: st.max_shield,
                    cost_alloy: ca,
                    cost_flux: cf,
                    cost_resonance: cr,
                }
            })
            .collect();

        Self {
            units,
            buildings,
            abilities,
        }
    }

    pub fn unit(&self, id: u16) -> Option<&UnitDef> {
        self.units.iter().find(|u| u.id.0 == id)
    }

    pub fn unit_stats(&self, kind: UnitKind) -> UnitStats {
        self.unit(kind as u16)
            .map(|u| u.stats)
            .unwrap_or_else(|| kind.stats())
    }

    pub fn unit_cost(&self, kind: UnitKind) -> UnitCost {
        self.unit(kind as u16)
            .map(|u| u.cost)
            .unwrap_or_else(|| kind.cost())
    }

    pub fn building(&self, id: u16) -> Option<&BuildingDef> {
        self.buildings.iter().find(|b| b.id.0 == id)
    }

    pub fn ability(&self, id: u16) -> Option<&AbilityDef> {
        self.abilities.iter().find(|a| a.id.0 == id)
    }

    /// Apply a partial JSON mod overlay. Existing IDs are patched field-by-field;
    /// unknown IDs are appended as new custom units/buildings/abilities.
    pub fn apply_overlay_json(&mut self, json: &str) -> Result<(), String> {
        let root = parse_json(json)?;
        if let Some(arr) = root.get("abilities").and_then(|v| v.as_arr()) {
            for item in arr {
                let id = item
                    .get_u16("id")
                    .ok_or_else(|| "ability override missing 'id'".to_string())?;
                if let Some(existing) = self.abilities.iter_mut().find(|a| a.id.0 == id) {
                    if let Some(name) = item.get_str("name") {
                        existing.name = name.to_string();
                    }
                    if let Some(cd) = item.get_u16("cooldown_ticks") {
                        existing.cooldown_ticks = cd;
                    }
                    if let Some(eff) = item.get("effect") {
                        existing.effect = EffectDef::from_json(eff)?;
                    }
                } else {
                    let eff_val = item
                        .get("effect")
                        .ok_or_else(|| "new ability missing 'effect'".to_string())?;
                    self.abilities.push(AbilityDef {
                        id: AbilityDefId(id),
                        name: item.get_str("name").unwrap_or("Custom Ability").to_string(),
                        cooldown_ticks: item.get_u16("cooldown_ticks").unwrap_or(300),
                        effect: EffectDef::from_json(eff_val)?,
                    });
                }
            }
        }

        if let Some(arr) = root.get("units").and_then(|v| v.as_arr()) {
            for item in arr {
                let id = item
                    .get_u16("id")
                    .ok_or_else(|| "unit override missing 'id'".to_string())?;
                if let Some(existing) = self.units.iter_mut().find(|u| u.id.0 == id) {
                    apply_unit_patch(existing, item);
                } else {
                    let base_stats = UnitKind::Ranger.stats();
                    let mut def = UnitDef {
                        id: UnitDefId(id),
                        name: item.get_str("name").unwrap_or("Custom Unit").to_string(),
                        faction: Faction::from_u32(item.get_u32("faction").unwrap_or(0)),
                        model_slug: item
                            .get_str("model_slug")
                            .unwrap_or("vanguard_ranger")
                            .to_string(),
                        hovers: item.get_bool("hovers").unwrap_or(false),
                        is_harvester: item.get_bool("is_harvester").unwrap_or(false),
                        stats: base_stats,
                        cost: UnitKind::Ranger.cost(),
                        ability_id: item.get_u16("ability_id").map(AbilityDefId),
                    };
                    apply_unit_patch(&mut def, item);
                    self.units.push(def);
                }
            }
        }

        if let Some(arr) = root.get("buildings").and_then(|v| v.as_arr()) {
            for item in arr {
                let id = item
                    .get_u16("id")
                    .ok_or_else(|| "building override missing 'id'".to_string())?;
                if let Some(existing) = self.buildings.iter_mut().find(|b| b.id.0 == id) {
                    if let Some(name) = item.get_str("name") {
                        existing.name = name.to_string();
                    }
                    if let Some(v) = item.get_fx("max_hp") {
                        existing.max_hp = v;
                    }
                    if let Some(v) = item.get_fx("max_shield") {
                        existing.max_shield = v;
                    }
                    if let Some(v) = item.get_fx("radius") {
                        existing.radius = v;
                    }
                    if let Some(v) = item.get_i32("cost_alloy") {
                        existing.cost_alloy = v;
                    }
                    if let Some(v) = item.get_i32("cost_flux") {
                        existing.cost_flux = v;
                    }
                    if let Some(v) = item.get_i32("cost_resonance") {
                        existing.cost_resonance = v;
                    }
                } else {
                    self.buildings.push(BuildingDef {
                        id: BuildingDefId(id),
                        name: item
                            .get_str("name")
                            .unwrap_or("Custom Building")
                            .to_string(),
                        faction: item.get_u32("faction").map(Faction::from_u32),
                        model_slug: item
                            .get_str("model_slug")
                            .unwrap_or("vanguard_t12_drop_armory")
                            .to_string(),
                        radius: item.get_fx("radius").unwrap_or(Fx::from_ratio(18, 10)),
                        max_hp: item.get_fx("max_hp").unwrap_or(Fx::from_int(1000)),
                        max_shield: item.get_fx("max_shield").unwrap_or(Fx::ZERO),
                        cost_alloy: item.get_i32("cost_alloy").unwrap_or(100),
                        cost_flux: item.get_i32("cost_flux").unwrap_or(0),
                        cost_resonance: item.get_i32("cost_resonance").unwrap_or(0),
                    });
                }
            }
        }
        Ok(())
    }

    pub fn to_json(&self) -> String {
        let mut out = String::with_capacity(4096);
        out.push_str("{\"units\":[");
        for (i, u) in self.units.iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            out.push_str("{\"id\":");
            out.push_str(&u.id.0.to_string());
            out.push_str(",\"name\":");
            write_json_str(&mut out, &u.name);
            out.push_str(",\"faction\":");
            out.push_str(&(u.faction as u8).to_string());
            out.push_str(",\"model_slug\":");
            write_json_str(&mut out, &u.model_slug);
            out.push_str(",\"hovers\":");
            out.push_str(if u.hovers { "true" } else { "false" });
            out.push_str(",\"is_harvester\":");
            out.push_str(if u.is_harvester { "true" } else { "false" });
            out.push_str(",\"can_stack\":");
            out.push_str(if u.stats.can_stack { "true" } else { "false" });
            out.push_str(",\"max_hp\":");
            write_fx(&mut out, u.stats.max_hp);
            out.push_str(",\"max_shield\":");
            write_fx(&mut out, u.stats.max_shield);
            out.push_str(",\"armor\":");
            write_fx(&mut out, u.stats.armor);
            out.push_str(",\"speed\":");
            write_fx(&mut out, u.stats.speed);
            out.push_str(",\"radius\":");
            write_fx(&mut out, u.stats.radius);
            out.push_str(",\"range\":");
            write_fx(&mut out, u.stats.range);
            out.push_str(",\"damage\":");
            write_fx(&mut out, u.stats.damage);
            out.push_str(",\"cooldown\":");
            out.push_str(&u.stats.cooldown.to_string());
            out.push_str(",\"ability_cooldown_ticks\":");
            out.push_str(&u.stats.ability_cooldown_ticks.to_string());
            out.push_str(",\"cost_alloy\":");
            out.push_str(&u.cost.alloy.to_string());
            out.push_str(",\"cost_flux\":");
            out.push_str(&u.cost.flux.to_string());
            out.push_str(",\"cost_resonance\":");
            out.push_str(&u.cost.resonance.to_string());
            out.push_str(",\"train_ticks\":");
            out.push_str(&u.cost.train_ticks.to_string());
            if let Some(ab) = u.ability_id {
                out.push_str(",\"ability_id\":");
                out.push_str(&ab.0.to_string());
            }
            out.push('}');
        }
        out.push_str("],\"buildings\":[");
        for (i, b) in self.buildings.iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            out.push_str("{\"id\":");
            out.push_str(&b.id.0.to_string());
            out.push_str(",\"name\":");
            write_json_str(&mut out, &b.name);
            if let Some(f) = b.faction {
                out.push_str(",\"faction\":");
                out.push_str(&(f as u8).to_string());
            }
            out.push_str(",\"model_slug\":");
            write_json_str(&mut out, &b.model_slug);
            out.push_str(",\"radius\":");
            write_fx(&mut out, b.radius);
            out.push_str(",\"max_hp\":");
            write_fx(&mut out, b.max_hp);
            out.push_str(",\"max_shield\":");
            write_fx(&mut out, b.max_shield);
            out.push_str(",\"cost_alloy\":");
            out.push_str(&b.cost_alloy.to_string());
            out.push_str(",\"cost_flux\":");
            out.push_str(&b.cost_flux.to_string());
            out.push_str(",\"cost_resonance\":");
            out.push_str(&b.cost_resonance.to_string());
            out.push('}');
        }
        out.push_str("],\"abilities\":[");
        for (i, a) in self.abilities.iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            out.push_str("{\"id\":");
            out.push_str(&a.id.0.to_string());
            out.push_str(",\"name\":");
            write_json_str(&mut out, &a.name);
            out.push_str(",\"cooldown_ticks\":");
            out.push_str(&a.cooldown_ticks.to_string());
            out.push_str(",\"effect\":");
            a.effect.write_json(&mut out);
            out.push('}');
        }
        out.push_str("]}");
        out
    }
}

fn apply_unit_patch(u: &mut UnitDef, item: &JsonValue) {
    if let Some(s) = item.get_str("name") {
        u.name = s.to_string();
    }
    if let Some(s) = item.get_str("model_slug") {
        u.model_slug = s.to_string();
    }
    if let Some(f) = item.get_u32("faction") {
        u.faction = Faction::from_u32(f);
    }
    if let Some(b) = item.get_bool("hovers") {
        u.hovers = b;
    }
    if let Some(b) = item.get_bool("is_harvester") {
        u.is_harvester = b;
    }
    if let Some(b) = item.get_bool("can_stack") {
        u.stats.can_stack = b;
    }
    if let Some(v) = item.get_fx("max_hp") {
        u.stats.max_hp = v;
    }
    if let Some(v) = item.get_fx("max_shield") {
        u.stats.max_shield = v;
    }
    if let Some(v) = item.get_fx("armor") {
        u.stats.armor = v;
    }
    if let Some(v) = item.get_fx("speed") {
        u.stats.speed = v;
    }
    if let Some(v) = item.get_fx("radius") {
        u.stats.radius = v;
    }
    if let Some(v) = item.get_fx("range") {
        u.stats.range = v;
    }
    if let Some(v) = item.get_fx("damage") {
        u.stats.damage = v;
    }
    if let Some(v) = item.get_u16("cooldown") {
        u.stats.cooldown = v.max(4);
    }
    if let Some(v) = item.get_u16("ability_cooldown_ticks") {
        u.stats.ability_cooldown_ticks = v;
    }
    if let Some(v) = item.get_i32("cost_alloy") {
        u.cost.alloy = v.max(0);
    }
    if let Some(v) = item.get_i32("cost_flux") {
        u.cost.flux = v.max(0);
    }
    if let Some(v) = item.get_i32("cost_resonance") {
        u.cost.resonance = v.max(0);
    }
    if let Some(v) = item.get_u16("train_ticks") {
        u.cost.train_ticks = v.max(1);
    }
    if let Some(v) = item.get_u16("ability_id") {
        u.ability_id = Some(AbilityDefId(v));
    }
}
