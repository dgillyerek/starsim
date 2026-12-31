//! Data-driven catalog for StarSim's 19 units (`0..18`), 15 buildings (`0..14`),
//! and 15 faction signature abilities as serializable data.
//! Mods and custom maps apply partial JSON overlays via `apply_overlay_json()`.

use core::fmt::Write as _;

use crate::fixed::Fx;
use crate::json::{parse_json, write_fx, write_json_str, JsonValue};
use crate::types::{BuildingKind, Faction, UnitCost, UnitKind, UnitStats};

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

macro_rules! patch_opt {
    ($item:expr, $target:expr, $key:expr, $method:ident) => {
        if let Some(v) = $item.$method($key) {
            $target = v;
        }
    };
}

impl DataCatalog {
    pub fn default_catalog() -> Self {
        let ability_meta: [(u16, &str, u16); 15] = [
            (0, "Thruster Dash", 360),
            (1, "Phalanx Brace", 420),
            (2, "Siege Overdrive", 480),
            (3, "Phase Aegis", 420),
            (4, "Relay Lock", 180),
            (5, "Nanite Surge", 480),
            (6, "Burrow Pounce", 300),
            (7, "Spore Volley", 360),
            (8, "Acid Rupture", 420),
            (9, "Breach Salvo", 420),
            (10, "EMP Net", 540),
            (11, "Refraction Beam", 540),
            (12, "Sanctuary Pulse", 540),
            (13, "Choir Surge", 540),
            (14, "Cauterize Volley", 540),
        ];
        let abilities = ability_meta
            .iter()
            .map(|&(id, name, cooldown_ticks)| AbilityDef {
                id: AbilityDefId(id),
                name: name.to_string(),
                cooldown_ticks,
            })
            .collect();

        let unit_meta: [(UnitKind, &str, &str, Option<u16>); 19] = [
            (UnitKind::Ranger, "Ranger", "vanguard_ranger", Some(0)),
            (UnitKind::Aegis, "Aegis Enforcer", "vanguard_aegis", Some(1)),
            (UnitKind::Valkyrie, "Valkyrie Walker", "vanguard_valkyrie", Some(2)),
            (UnitKind::VectorDrone, "Vector Drone", "axiom_vector", Some(3)),
            (UnitKind::Tessera, "Tessera", "axiom_tessera", Some(4)),
            (UnitKind::NaniteWeaver, "Nanite Weaver", "axiom_weaver", Some(5)),
            (UnitKind::NyxLasher, "Nyx Lasher", "xenovir_lasher", Some(6)),
            (UnitKind::VesperSlinger, "Vesper Slinger", "xenovir_slinger", Some(7)),
            (UnitKind::MawLeviathan, "Maw Leviathan", "xenovir_leviathan", Some(8)),
            (UnitKind::ScavengerRig, "Scavenger Rig", "vanguard_harvester", None),
            (UnitKind::FabricatorDrone, "Fabricator Drone", "axiom_harvester", None),
            (UnitKind::SporeForager, "Spore Forager", "xenovir_harvester", None),
            (UnitKind::RazorMite, "Razor-Mite", "axiom_razormite", None),
            (UnitKind::Vulcan, "Vulcan Heavy Tank", "vanguard_vulcan", Some(9)),
            (UnitKind::Argus, "Argus Disruptor", "vanguard_argus", Some(10)),
            (UnitKind::PrismObelisk, "Prism Obelisk", "axiom_obelisk", Some(11)),
            (UnitKind::SanctumWarden, "Sanctum Warden", "axiom_warden", Some(12)),
            (UnitKind::VeilCantor, "Veil Cantor", "xenovir_cantor", Some(13)),
            (UnitKind::UmbraBombard, "Umbra Bombard", "xenovir_bombard", Some(14)),
        ];
        let units = unit_meta
            .iter()
            .map(|&(kind, name, slug, ability_id)| UnitDef {
                id: UnitDefId(kind as u16),
                name: name.to_string(),
                faction: kind.faction(),
                model_slug: slug.to_string(),
                hovers: kind.hovers(),
                is_harvester: kind.is_harvester(),
                stats: kind.stats(),
                cost: kind.cost(),
                ability_id: ability_id.map(AbilityDefId),
            })
            .collect();

        let bld_meta: [(BuildingKind, &str, Option<Faction>, &str); 15] = [
            (BuildingKind::CommandHQ, "Command HQ", None, "command_hq"),
            (BuildingKind::SiphonPylon, "Siphon Pylon", Some(Faction::Axiom), "axiom_pylon"),
            (BuildingKind::BloomTendril, "Bloom Tendril", Some(Faction::Xenovir), "xenovir_bloom"),
            (BuildingKind::DropArmory, "Drop Armory", Some(Faction::Vanguard), "vanguard_armory"),
            (BuildingKind::StriderGantry, "Strider Gantry", Some(Faction::Vanguard), "vanguard_gantry"),
            (BuildingKind::ChassisCompiler, "Chassis Compiler", Some(Faction::Axiom), "axiom_compiler"),
            (BuildingKind::SingularityForge, "Singularity Forge", Some(Faction::Axiom), "axiom_forge"),
            (BuildingKind::GestationPolyp, "Gestation Polyp", Some(Faction::Xenovir), "xenovir_polyp"),
            (BuildingKind::ChrysalisPit, "Chrysalis Pit", Some(Faction::Xenovir), "xenovir_pit"),
            (BuildingKind::AxiomSentinel, "Axiom Sentinel", Some(Faction::Axiom), "axiom_turret_sentinel"),
            (BuildingKind::VanguardBastion, "Vanguard Bastion", Some(Faction::Vanguard), "vanguard_turret_bastion"),
            (BuildingKind::XenovirSpine, "Xenovir Spine", Some(Faction::Xenovir), "xenovir_turret_spine"),
            (BuildingKind::VanguardSupplyDepot, "Vanguard Supply Depot", Some(Faction::Vanguard), "vanguard_supply_depot"),
            (BuildingKind::AxiomSupplyCapacitor, "Axiom Supply Capacitor", Some(Faction::Axiom), "axiom_supply_capacitor"),
            (BuildingKind::XenovirSupplyNode, "Xenovir Supply Node", Some(Faction::Xenovir), "xenovir_supply_node"),
        ];
        let buildings = bld_meta
            .iter()
            .map(|&(kind, name, faction, slug)| {
                let (alloy, flux, resonance) = kind.construct_cost().unwrap_or((0, 0, 0));
                let st = kind.stats(faction.unwrap_or(Faction::Vanguard));
                BuildingDef {
                    id: BuildingDefId(kind as u16),
                    name: name.to_string(),
                    faction,
                    model_slug: slug.to_string(),
                    radius: st.radius,
                    max_hp: st.max_hp,
                    max_shield: st.max_shield,
                    cost_alloy: alloy,
                    cost_flux: flux,
                    cost_resonance: resonance,
                }
            })
            .collect();

        Self { units, buildings, abilities }
    }

    #[inline]
    pub fn unit(&self, id: u16) -> Option<&UnitDef> {
        let i = id as usize;
        if let Some(u) = self.units.get(i) {
            if u.id.0 == id {
                return Some(u);
            }
        }
        self.units.iter().find(|u| u.id.0 == id)
    }

    #[inline]
    pub fn unit_stats(&self, kind: UnitKind) -> UnitStats {
        self.unit(kind as u16)
            .map(|u| u.stats)
            .unwrap_or_else(|| kind.stats())
    }

    #[inline]
    pub fn unit_cost(&self, kind: UnitKind) -> UnitCost {
        self.unit(kind as u16)
            .map(|u| u.cost)
            .unwrap_or_else(|| kind.cost())
    }

    #[inline]
    pub fn building(&self, id: u16) -> Option<&BuildingDef> {
        let i = id as usize;
        if let Some(b) = self.buildings.get(i) {
            if b.id.0 == id {
                return Some(b);
            }
        }
        self.buildings.iter().find(|b| b.id.0 == id)
    }

    #[inline]
    pub fn ability(&self, id: u16) -> Option<&AbilityDef> {
        let i = id as usize;
        if let Some(a) = self.abilities.get(i) {
            if a.id.0 == id {
                return Some(a);
            }
        }
        self.abilities.iter().find(|a| a.id.0 == id)
    }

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
                    patch_opt!(item, existing.cooldown_ticks, "cooldown_ticks", get_u16);
                } else {
                    self.abilities.push(AbilityDef {
                        id: AbilityDefId(id),
                        name: item.get_str("name").unwrap_or("Custom Ability").to_string(),
                        cooldown_ticks: item.get_u16("cooldown_ticks").unwrap_or(300),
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
                    let mut def = UnitDef {
                        id: UnitDefId(id),
                        name: item.get_str("name").unwrap_or("Custom Unit").to_string(),
                        faction: Faction::from_u32(item.get_u32("faction").unwrap_or(0)),
                        model_slug: item.get_str("model_slug").unwrap_or("vanguard_ranger").to_string(),
                        hovers: item.get_bool("hovers").unwrap_or(false),
                        is_harvester: item.get_bool("is_harvester").unwrap_or(false),
                        stats: UnitKind::Ranger.stats(),
                        cost: UnitCost {
                            alloy: 50,
                            flux: 0,
                            resonance: 0,
                            train_ticks: 180,
                        },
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
                    if let Some(slug) = item.get_str("model_slug") {
                        existing.model_slug = slug.to_string();
                    }
                    patch_opt!(item, existing.radius, "radius", get_fx);
                    patch_opt!(item, existing.max_hp, "max_hp", get_fx);
                    patch_opt!(item, existing.max_shield, "max_shield", get_fx);
                    patch_opt!(item, existing.cost_alloy, "cost_alloy", get_i32);
                    patch_opt!(item, existing.cost_flux, "cost_flux", get_i32);
                    patch_opt!(item, existing.cost_resonance, "cost_resonance", get_i32);
                } else {
                    self.buildings.push(BuildingDef {
                        id: BuildingDefId(id),
                        name: item.get_str("name").unwrap_or("Custom Building").to_string(),
                        faction: item.get_u32("faction").map(Faction::from_u32),
                        model_slug: item.get_str("model_slug").unwrap_or("supply_depot").to_string(),
                        radius: item.get_fx("radius").unwrap_or(Fx::from_int(2)),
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
            let _ = write!(out, "{{\"id\":{},\"name\":", u.id.0);
            write_json_str(&mut out, &u.name);
            let _ = write!(out, ",\"faction\":{},\"model_slug\":", u.faction as u8);
            write_json_str(&mut out, &u.model_slug);
            let _ = write!(
                out,
                ",\"hovers\":{},\"is_harvester\":{},\"can_stack\":{},\"max_hp\":",
                u.hovers, u.is_harvester, u.stats.can_stack
            );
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
            let _ = write!(
                out,
                ",\"cooldown\":{},\"ability_cooldown_ticks\":{},\"cost_alloy\":{},\"cost_flux\":{},\"cost_resonance\":{},\"train_ticks\":{}",
                u.stats.cooldown,
                u.stats.ability_cooldown_ticks,
                u.cost.alloy,
                u.cost.flux,
                u.cost.resonance,
                u.cost.train_ticks
            );
            if let Some(aid) = u.ability_id {
                let _ = write!(out, ",\"ability_id\":{}", aid.0);
            }
            out.push('}');
        }
        out.push_str("],\"buildings\":[");
        for (i, b) in self.buildings.iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            let _ = write!(out, "{{\"id\":{},\"name\":", b.id.0);
            write_json_str(&mut out, &b.name);
            out.push_str(",\"model_slug\":");
            write_json_str(&mut out, &b.model_slug);
            out.push_str(",\"radius\":");
            write_fx(&mut out, b.radius);
            out.push_str(",\"max_hp\":");
            write_fx(&mut out, b.max_hp);
            out.push_str(",\"max_shield\":");
            write_fx(&mut out, b.max_shield);
            let _ = write!(
                out,
                ",\"cost_alloy\":{},\"cost_flux\":{},\"cost_resonance\":{}}}",
                b.cost_alloy, b.cost_flux, b.cost_resonance
            );
        }
        out.push_str("],\"abilities\":[");
        for (i, a) in self.abilities.iter().enumerate() {
            if i > 0 {
                out.push(',');
            }
            let _ = write!(out, "{{\"id\":{},\"name\":", a.id.0);
            write_json_str(&mut out, &a.name);
            let _ = write!(out, ",\"cooldown_ticks\":{}}}", a.cooldown_ticks);
        }
        out.push_str("]}");
        out
    }
}

fn apply_unit_patch(def: &mut UnitDef, item: &JsonValue) {
    if let Some(name) = item.get_str("name") {
        def.name = name.to_string();
    }
    if let Some(slug) = item.get_str("model_slug") {
        def.model_slug = slug.to_string();
    }
    patch_opt!(item, def.hovers, "hovers", get_bool);
    patch_opt!(item, def.is_harvester, "is_harvester", get_bool);
    if let Some(aid) = item.get_u16("ability_id") {
        def.ability_id = Some(AbilityDefId(aid));
    }
    patch_opt!(item, def.stats.can_stack, "can_stack", get_bool);
    patch_opt!(item, def.stats.max_hp, "max_hp", get_fx);
    patch_opt!(item, def.stats.max_shield, "max_shield", get_fx);
    patch_opt!(item, def.stats.armor, "armor", get_fx);
    patch_opt!(item, def.stats.speed, "speed", get_fx);
    patch_opt!(item, def.stats.radius, "radius", get_fx);
    patch_opt!(item, def.stats.accel_ticks, "accel_ticks", get_i32);
    patch_opt!(item, def.stats.turn_per_tick, "turn_per_tick", get_i32);
    patch_opt!(item, def.stats.range, "range", get_fx);
    patch_opt!(item, def.stats.aggro_range, "aggro_range", get_fx);
    patch_opt!(item, def.stats.damage, "damage", get_fx);
    patch_opt!(item, def.stats.damage_point, "damage_point", get_u16);
    patch_opt!(item, def.stats.backswing, "backswing", get_u16);
    patch_opt!(item, def.stats.cooldown, "cooldown", get_u16);
    patch_opt!(item, def.stats.projectile_speed, "projectile_speed", get_fx);
    patch_opt!(item, def.stats.splash_radius, "splash_radius", get_fx);
    patch_opt!(item, def.stats.ability_cooldown_ticks, "ability_cooldown_ticks", get_u16);
    patch_opt!(item, def.cost.alloy, "cost_alloy", get_i32);
    patch_opt!(item, def.cost.flux, "cost_flux", get_i32);
    patch_opt!(item, def.cost.resonance, "cost_resonance", get_i32);
    patch_opt!(item, def.cost.train_ticks, "train_ticks", get_u16);
}
