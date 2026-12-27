use crate::types::{Order, UnitKind};
use crate::*;

    #[test]
    fn test_valkyrie_piercing_rail_beam() {
        let mut sim = Simulation::new(0, 2, 1);
        sim.units.clear();
        sim.obstacles.clear();
        sim.buildings.clear();

        sim.units.push(Unit::new(
            1,
            0,
            UnitKind::Valkyrie,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        let mut e1 = Unit::new(
            2,
            1,
            UnitKind::MawLeviathan,
            Fx::from_int(4),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        );
        e1.order = Order::HoldPosition;
        let mut e2 = Unit::new(
            3,
            1,
            UnitKind::MawLeviathan,
            Fx::from_int(8),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        );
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
        let linked = sim
            .units
            .iter()
            .filter(|u| u.team == 0 && u.mesh_links > 0)
            .count();
        assert!(linked >= 6, "Axiom starting squad should form mesh links");
        assert!(
            sim.mesh_links.is_empty(),
            "Axiom unit proximity should not emit visual link lines"
        );
    }

    #[test]
    fn test_xenovir_bio_bloom_zone_and_pounce() {
        let mut sim = Simulation::new(2, 0, 11);
        // Nyx Lasher on West bastion near chasm lip at (-34, 0) pounces across chasm toward (-27, 0)
        let nyx_id = sim
            .units
            .iter()
            .find(|u| u.team == 0 && u.kind == UnitKind::NyxLasher)
            .unwrap()
            .id;
        sim.cmd_move(0, &[nyx_id], Fx::from_int(-34), Fx::ZERO);
        for _ in 0..40 {
            sim.step();
        }
        sim.cmd_ability(0, &[nyx_id], Fx::from_int(-26), Fx::ZERO);
        let u = sim.units.iter().find(|u| u.id == nyx_id).unwrap();
        assert!(u.pounce_ticks > 0);
        assert!(
            u.x > Fx::from_int(-32),
            "Shadow Pounce should leap past chasm edge"
        );

        // Vesper Spore Surge spawns a BioBloom zone
        let vesper_id = sim
            .units
            .iter()
            .find(|u| u.team == 0 && u.kind == UnitKind::VesperSlinger)
            .unwrap()
            .id;
        sim.cmd_ability(0, &[vesper_id], Fx::from_int(-30), Fx::ZERO);
        assert!(!sim.zones.is_empty());
    }


    pub(super) fn isolate_combat_sim() -> Simulation {
        let mut sim = Simulation::new(0, 2, 1);
        sim.units.clear();
        sim.obstacles.clear();
        sim.buildings.clear();
        sim.resources.clear();
        sim.projectiles.clear();
        sim.intents.clear();
        sim.pathfinder.clear();
        sim
    }

    #[test]
    fn test_units_do_not_auto_attack_when_idle_or_hold() {
        // HoldPosition remains passive. Idle combat units now auto-attack, which is
        // covered by the dedicated idle acquisition / retaliation tests below.
        let mut sim = isolate_combat_sim();

        let mut p_hold = Unit::new(1, 0, UnitKind::Ranger, Fx::ZERO, Fx::ZERO, Fx::ZERO, 0);
        p_hold.order = Order::HoldPosition;
        let mut e_hold = Unit::new(
            2,
            1,
            UnitKind::NyxLasher,
            Fx::from_int(3),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        );
        e_hold.order = Order::HoldPosition;

        sim.units.push(p_hold);
        sim.units.push(e_hold);
        sim.intents.resize(sim.units.len(), empty_intent());

        for _ in 0..60 {
            sim.step();
        }
        assert!(
            sim.projectiles.is_empty(),
            "HoldPosition units should not fire projectiles"
        );
        assert_eq!(sim.units[0].hp, UnitKind::Ranger.stats().max_hp);
        assert_eq!(sim.units[1].hp, UnitKind::NyxLasher.stats().max_hp);
        assert_eq!(sim.units[0].x, Fx::ZERO);
        assert_eq!(sim.units[1].x, Fx::from_int(3));

        sim.cmd_attack_target(0, &[1], 2);
        for _ in 0..30 {
            sim.step();
        }
        assert!(
            sim.units[1].hp < UnitKind::NyxLasher.stats().max_hp,
            "Explicit attack target command should still deal damage"
        );
    }

    #[test]
    fn test_idle_units_auto_attack_enemy_in_range() {
        let mut sim = isolate_combat_sim();
        sim.units.push(Unit::new(
            1,
            0,
            UnitKind::Ranger,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        sim.units.push(Unit::new(
            2,
            1,
            UnitKind::NyxLasher,
            Fx::from_int(3),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        ));
        sim.intents.resize(sim.units.len(), empty_intent());

        for _ in 0..60 {
            sim.step();
        }
        assert!(
            sim.units[1].hp < UnitKind::NyxLasher.stats().max_hp,
            "Idle Ranger should auto-attack an enemy that is already in range"
        );
        assert!(
            sim.units[0].hp < UnitKind::Ranger.stats().max_hp,
            "Idle Nyx Lasher should auto-attack the opposing Ranger in range"
        );
    }

    #[test]
    fn test_idle_units_retaliate_when_attacked_including_longer_range() {
        let mut sim = isolate_combat_sim();
        // Valkyrie range (~10.5) exceeds Nyx acquisition (~10), so the idle Nyx
        // should not open fire until the longer-range shot actually lands.
        let mut nyx = Unit::new(1, 0, UnitKind::NyxLasher, Fx::ZERO, Fx::ZERO, Fx::ZERO, 0);
        nyx.order = Order::Idle;
        let mut valk = Unit::new(
            2,
            1,
            UnitKind::Valkyrie,
            Fx::from_ratio(111, 10),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        );
        valk.order = Order::HoldPosition;
        sim.units.push(nyx);
        sim.units.push(valk);
        sim.intents.resize(sim.units.len(), empty_intent());

        sim.cmd_attack_target(1, &[2], 1);

        let mut nyx_took_damage = false;
        for _ in 0..90 {
            sim.step();
            if sim.units[0].hp < UnitKind::NyxLasher.stats().max_hp {
                nyx_took_damage = true;
                break;
            }
        }
        assert!(
            nyx_took_damage,
            "Longer-range Valkyrie should be able to hit the idle Nyx"
        );

        let nyx_x_when_hit = sim.units[0].x;
        for _ in 0..120 {
            sim.step();
        }
        assert!(
            sim.units[0].x > nyx_x_when_hit,
            "Idle Nyx should close on the longer-range attacker after being hit"
        );
        assert!(
            sim.units[1].hp < UnitKind::Valkyrie.stats().max_hp || sim.units[0].x > Fx::from_int(6),
            "Idle Nyx should retaliate by engaging the Valkyrie"
        );
    }

    #[test]
    fn test_hold_position_units_do_not_auto_attack_or_retaliate() {
        let mut sim = isolate_combat_sim();
        let mut nyx = Unit::new(1, 0, UnitKind::NyxLasher, Fx::ZERO, Fx::ZERO, Fx::ZERO, 0);
        nyx.order = Order::HoldPosition;
        let mut ranger_in_range = Unit::new(
            2,
            1,
            UnitKind::Ranger,
            Fx::from_int(3),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        );
        ranger_in_range.order = Order::HoldPosition;
        sim.units.push(nyx);
        sim.units.push(ranger_in_range);
        sim.intents.resize(sim.units.len(), empty_intent());

        for _ in 0..60 {
            sim.step();
        }
        assert_eq!(
            sim.units[0].hp,
            UnitKind::NyxLasher.stats().max_hp,
            "HoldPosition Nyx should not be auto-attacked by a HoldPosition Ranger"
        );
        assert_eq!(sim.units[1].hp, UnitKind::Ranger.stats().max_hp);
        assert_eq!(sim.units[0].x, Fx::ZERO);
        assert_eq!(sim.units[1].x, Fx::from_int(3));

        // Longer-range attacker shoots the holding unit; it still must not chase or fire.
        let mut hold_sim = isolate_combat_sim();
        let mut holding_nyx = Unit::new(1, 0, UnitKind::NyxLasher, Fx::ZERO, Fx::ZERO, Fx::ZERO, 0);
        holding_nyx.order = Order::HoldPosition;
        let mut valk = Unit::new(
            2,
            1,
            UnitKind::Valkyrie,
            Fx::from_ratio(111, 10),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        );
        valk.order = Order::HoldPosition;
        hold_sim.units.push(holding_nyx);
        hold_sim.units.push(valk);
        hold_sim
            .intents
            .resize(hold_sim.units.len(), empty_intent());
        hold_sim.cmd_attack_target(1, &[2], 1);

        for _ in 0..90 {
            hold_sim.step();
        }
        assert!(
            hold_sim.units[0].hp < UnitKind::NyxLasher.stats().max_hp,
            "Valkyrie should still be able to damage a HoldPosition target"
        );
        assert_eq!(
            hold_sim.units[0].x,
            Fx::ZERO,
            "HoldPosition units must not move to retaliate"
        );
        assert_eq!(
            hold_sim.units[1].hp,
            UnitKind::Valkyrie.stats().max_hp,
            "HoldPosition units must not retaliate after being attacked"
        );
    }

    #[test]
    fn test_explicit_move_order_is_not_hijacked_by_nearby_enemy() {
        let mut sim = isolate_combat_sim();
        sim.units.push(Unit::new(
            1,
            0,
            UnitKind::Ranger,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        let mut enemy = Unit::new(
            2,
            1,
            UnitKind::NyxLasher,
            Fx::from_int(2),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        );
        enemy.order = Order::HoldPosition;
        sim.units.push(enemy);
        sim.intents.resize(sim.units.len(), empty_intent());

        sim.cmd_move(0, &[1], Fx::from_int(-12), Fx::ZERO);
        for _ in 0..90 {
            sim.step();
        }
        assert!(
            sim.units[0].x < Fx::from_int(-3),
            "Ranger with an explicit Move order should keep moving, got x={}",
            sim.units[0].x.to_f32()
        );
        assert_eq!(
            sim.units[1].hp,
            UnitKind::NyxLasher.stats().max_hp,
            "Move-ordered units should not stop to auto-attack a nearby enemy"
        );
        assert!(
            matches!(sim.units[0].order, Order::Move { .. }),
            "Move order should remain active while the destination is still ahead"
        );
    }

    #[test]
    fn test_enemy_ai_waits_one_minute_before_attacking() {
        let mut sim = Simulation::new(0, 2, 1337);
        for _ in 0..3599 {
            sim.step();
        }

        for u in &sim.units {
            if u.team == 1 && !u.kind.is_harvester() {
                assert!(
                    !matches!(
                        u.order,
                        Order::AttackMove { .. }
                            | Order::AttackTarget { .. }
                            | Order::AttackBuilding { .. }
                    ),
                    "Enemy unit {} should not have an attack order before 1 minute (tick {})",
                    u.id,
                    sim.tick
                );
            }
            if u.team == 0 {
                assert_eq!(
                    u.hp,
                    u.kind.stats().max_hp,
                    "Player unit {} should remain at full HP before 1 minute",
                    u.id
                );
            }
        }

        sim.step(); // tick == 3600
        let any_attacking = sim.units.iter().any(|u| {
            u.alive
                && u.team == 1
                && !u.kind.is_harvester()
                && matches!(u.order, Order::AttackMove { .. })
        });
        assert!(
            any_attacking,
            "Enemy combat units should receive AttackMove orders at 1 minute (tick 3600)"
        );
    }

    #[test]
    fn test_launch_enemy_attack_sends_combat_units_at_tick_zero() {
        let mut sim = Simulation::new(0, 2, 1337);
        assert_eq!(sim.tick, 0);

        for u in &sim.units {
            if u.team == 1 && !u.kind.is_harvester() {
                assert!(
                    !matches!(
                        u.order,
                        Order::AttackMove { .. }
                            | Order::AttackTarget { .. }
                            | Order::AttackBuilding { .. }
                    ),
                    "Enemy unit {} should be idle before a forced launch",
                    u.id
                );
            }
        }

        let ordered = sim.cmd_launch_enemy_attack();
        assert!(
            ordered > 0,
            "Forced launch should order living enemy combat units"
        );

        let mut player_sum_x = Fx::ZERO;
        let mut player_count = 0i32;
        for u in &sim.units {
            if u.alive && u.team == 0 {
                player_sum_x = player_sum_x.add(u.x);
                player_count += 1;
            }
        }
        assert!(player_count > 0);
        let player_com_x = player_sum_x.div(Fx::from_int(player_count));

        let mut combat_checked = 0u32;
        for u in &sim.units {
            if !(u.alive && u.team == 1 && !u.kind.is_harvester()) {
                continue;
            }
            combat_checked += 1;
            match u.order {
                Order::AttackMove { x, .. } => {
                    assert!(
                        x < u.x,
                        "Enemy unit {} AttackMove target x={} should be toward the player (unit x={}, player COM x={})",
                        u.id,
                        x.to_f32(),
                        u.x.to_f32(),
                        player_com_x.to_f32()
                    );
                    assert!(
                        x <= Fx::from_int(18),
                        "Forced launch should push past the eastern staging line, got target x={}",
                        x.to_f32()
                    );
                }
                other => panic!(
                    "Enemy combat unit {} should receive AttackMove at tick 0, got {:?}",
                    u.id, other
                ),
            }
        }
        assert_eq!(combat_checked, ordered);

        let start_x: Vec<(u32, Fx)> = sim
            .units
            .iter()
            .filter(|u| u.alive && u.team == 1 && !u.kind.is_harvester())
            .map(|u| (u.id, u.x))
            .collect();
        for _ in 0..45 {
            sim.step();
        }
        let mut moved_toward_player = false;
        for (id, x0) in start_x {
            if let Some(u) = sim.units.iter().find(|u| u.id == id && u.alive) {
                if u.x < x0 {
                    moved_toward_player = true;
                    break;
                }
            }
        }
        assert!(
            moved_toward_player,
            "Enemy combat units should march toward the player base after a forced launch"
        );

        // A later click should be able to send another wave with remaining combat units.
        let relaunched = sim.cmd_launch_enemy_attack();
        assert!(
            relaunched > 0,
            "Launch Attack should remain usable after the first wave"
        );
        assert!(sim.units.iter().any(|u| {
            u.alive
                && u.team == 1
                && !u.kind.is_harvester()
                && matches!(u.order, Order::AttackMove { .. })
        }));
    }

    #[test]
    fn test_vulcan_mortar_splash_and_anchor_barrage() {
        let mut sim = Simulation::new(0, 2, 21);
        sim.units.clear();
        sim.obstacles.clear();
        sim.buildings.clear();

        sim.units.push(Unit::new(
            1,
            0,
            UnitKind::Vulcan,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        sim.units.push(Unit::new(
            2,
            1,
            UnitKind::RazorMite,
            Fx::from_int(8),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        ));
        sim.units.push(Unit::new(
            3,
            1,
            UnitKind::RazorMite,
            Fx::from_ratio(85, 10),
            Fx::from_ratio(4, 10),
            Fx::ZERO,
            2048,
        ));
        sim.units[0].order = Order::AttackTarget { target_id: 2 };
        sim.intents.resize(sim.units.len(), empty_intent());

        let mite_hp = UnitKind::RazorMite.stats().max_hp;
        for _ in 0..180 {
            sim.step();
        }
        assert!(
            sim.units[1].hp < mite_hp || !sim.units[1].alive,
            "Vulcan mortar should damage the primary mite"
        );
        assert!(
            sim.units[2].hp < mite_hp || !sim.units[2].alive,
            "Vulcan splash should clip a nearby mite"
        );

        sim.units[0].ability_cooldown = 0;
        sim.cmd_ability(0, &[1], Fx::from_int(8), Fx::ZERO);
        assert!(
            sim.units[0].buff_ticks > 0,
            "Anchor Barrage should brace the Vulcan"
        );
        assert_eq!(sim.units[0].weapon_cooldown, 0);
    }

    #[test]
    fn test_argus_flak_and_faraday_overdrive() {
        let mut sim = Simulation::new(0, 2, 22);
        sim.units.clear();
        sim.obstacles.clear();
        sim.buildings.clear();

        sim.units.push(Unit::new(
            1,
            0,
            UnitKind::Argus,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        sim.units.push(Unit::new(
            2,
            0,
            UnitKind::Ranger,
            Fx::from_ratio(12, 10),
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        sim.units.push(Unit::new(
            3,
            1,
            UnitKind::VectorDrone,
            Fx::from_ratio(25, 10),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        ));
        sim.units.push(Unit::new(
            4,
            1,
            UnitKind::VectorDrone,
            Fx::from_ratio(28, 10),
            Fx::from_ratio(3, 10),
            Fx::ZERO,
            2048,
        ));
        sim.units[0].order = Order::AttackTarget { target_id: 3 };
        sim.intents.resize(sim.units.len(), empty_intent());

        let drone_hp = UnitKind::VectorDrone.stats().max_hp;
        for _ in 0..90 {
            sim.step();
        }
        assert!(
            sim.units[2].hp < drone_hp
                || sim.units[2].shield < UnitKind::VectorDrone.stats().max_shield,
            "Argus flak should damage the targeted Vector Drone"
        );

        // Re-stage survivors inside the Faraday bubble so Mesh-Link disruption is deterministic.
        sim.units[0].x = Fx::ZERO;
        sim.units[0].y = Fx::ZERO;
        sim.units[1].x = Fx::from_ratio(12, 10);
        sim.units[1].y = Fx::ZERO;
        sim.units[1].emp_silenced_ticks = 120;
        sim.units[2].x = Fx::from_ratio(22, 10);
        sim.units[2].y = Fx::ZERO;
        sim.units[2].alive = true;
        sim.units[2].hp = drone_hp;
        sim.units[2].shield = UnitKind::VectorDrone.stats().max_shield;
        sim.units[3].x = Fx::from_ratio(26, 10);
        sim.units[3].y = Fx::from_ratio(2, 10);
        sim.units[3].alive = true;
        sim.units[3].hp = drone_hp;
        sim.units[3].shield = UnitKind::VectorDrone.stats().max_shield;
        sim.units[0].order = Order::HoldPosition;
        sim.units[2].order = Order::HoldPosition;
        sim.units[3].order = Order::HoldPosition;

        sim.cmd_ability(0, &[1], Fx::ZERO, Fx::ZERO);
        assert!(
            sim.units[0].buff_ticks > 0,
            "Faraday Overdrive should buff Argus"
        );
        assert!(
            sim.zones
                .iter()
                .any(|z| z.kind == crate::types::ZoneKind::FaradayAura),
            "Faraday Overdrive should emit a Faraday aura"
        );
        assert_eq!(
            sim.units[1].emp_silenced_ticks, 0,
            "Faraday Overdrive should clear EMP silence on nearby allies"
        );
        for _ in 0..12 {
            sim.step();
        }
        assert!(
            sim.units[2].mesh_links == 0 && sim.units[3].mesh_links == 0,
            "Faraday aura should disrupt Axiom Mesh-Link"
        );
    }

    #[test]
    fn test_prism_obelisk_refraction_beam_and_splash() {
        let mut sim = Simulation::new(1, 0, 23);
        sim.units.clear();
        sim.obstacles.clear();
        sim.buildings.clear();

        sim.units.push(Unit::new(
            1,
            0,
            UnitKind::PrismObelisk,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        sim.units.push(Unit::new(
            2,
            1,
            UnitKind::Aegis,
            Fx::from_int(6),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        ));
        sim.units.push(Unit::new(
            3,
            1,
            UnitKind::Ranger,
            Fx::from_ratio(64, 10),
            Fx::from_ratio(3, 10),
            Fx::ZERO,
            2048,
        ));
        sim.units[0].order = Order::AttackTarget { target_id: 2 };
        sim.intents.resize(sim.units.len(), empty_intent());

        let aegis_hp = UnitKind::Aegis.stats().max_hp;
        let ranger_hp = UnitKind::Ranger.stats().max_hp;
        for _ in 0..180 {
            sim.step();
        }
        assert!(
            sim.units[1].hp < aegis_hp || !sim.units[1].alive,
            "Prism Obelisk beam should damage the armored Aegis"
        );
        assert!(
            sim.units[2].hp < ranger_hp || !sim.units[2].alive,
            "Refraction splash should clip a nearby Ranger"
        );

        sim.units[0].ability_cooldown = 0;
        sim.cmd_ability(0, &[1], Fx::from_int(6), Fx::ZERO);
        assert!(
            sim.units[0].buff_ticks > 0,
            "Refraction Beam should prime the Prism Obelisk"
        );
        assert_eq!(sim.units[0].weapon_cooldown, 0);
        assert!(
            sim.units[0].form_mode >= 1,
            "Refraction Beam should start the escalating focus stack"
        );
    }

    #[test]
    fn test_sanctum_warden_harmonic_sanctuary_shares_shields() {
        let mut sim = Simulation::new(1, 0, 24);
        sim.units.clear();
        sim.obstacles.clear();
        sim.buildings.clear();

        sim.units.push(Unit::new(
            1,
            0,
            UnitKind::SanctumWarden,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        sim.units.push(Unit::new(
            2,
            0,
            UnitKind::VectorDrone,
            Fx::from_ratio(12, 10),
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        sim.units.push(Unit::new(
            3,
            1,
            UnitKind::Ranger,
            Fx::from_int(5),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        ));
        sim.units[0].order = Order::AttackTarget { target_id: 3 };
        sim.intents.resize(sim.units.len(), empty_intent());

        let ranger_hp = UnitKind::Ranger.stats().max_hp;
        for _ in 0..180 {
            sim.step();
        }
        assert!(
            sim.units[2].hp < ranger_hp || !sim.units[2].alive,
            "Sanctum Warden pulse should damage the targeted Ranger"
        );

        sim.units[1].alive = true;
        sim.units[1].hp = UnitKind::VectorDrone.stats().max_hp;
        sim.units[1].shield = Fx::from_int(10);
        sim.units[1].x = Fx::from_ratio(12, 10);
        sim.units[1].y = Fx::ZERO;
        sim.units[0].shield = Fx::from_int(40);
        sim.units[0].ability_cooldown = 0;
        sim.cmd_ability(0, &[1], Fx::ZERO, Fx::ZERO);
        assert!(
            sim.units[0].buff_ticks > 0,
            "Harmonic Sanctuary should prime the Sanctum Warden"
        );
        assert!(
            sim.zones
                .iter()
                .any(|z| z.kind == crate::types::ZoneKind::SanctuaryAura),
            "Harmonic Sanctuary should emit a Sanctuary aura"
        );
        assert!(
            sim.units[1].shield > Fx::from_int(10),
            "Harmonic Sanctuary should share shield charge with nearby Axiom allies"
        );

        let ally_hp_before = sim.units[1].hp;
        let ally_shield_before = sim.units[1].shield;
        crate::combat::apply_damage(
            1,
            Fx::from_int(20),
            &mut sim.units,
            &sim.economies,
            &mut sim.events,
            &mut sim.kill_counts,
            3,
        );
        let absorbed = ally_shield_before
            .sub(sim.units[1].shield)
            .add(ally_hp_before.sub(sim.units[1].hp));
        assert!(
            absorbed < Fx::from_int(20),
            "Sanctuary aura should absorb part of incoming fire"
        );
    }

    #[test]
    fn test_veil_cantor_choir_resonance_heals_and_disrupts() {
        let mut sim = Simulation::new(2, 1, 25);
        sim.units.clear();
        sim.obstacles.clear();
        sim.buildings.clear();

        sim.units.push(Unit::new(
            1,
            0,
            UnitKind::VeilCantor,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        sim.units.push(Unit::new(
            2,
            0,
            UnitKind::NyxLasher,
            Fx::from_ratio(12, 10),
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        sim.units.push(Unit::new(
            3,
            1,
            UnitKind::Ranger,
            Fx::from_int(5),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        ));
        sim.units.push(Unit::new(
            4,
            1,
            UnitKind::VectorDrone,
            Fx::from_ratio(18, 10),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        ));
        sim.units[0].order = Order::AttackTarget { target_id: 3 };
        sim.intents.resize(sim.units.len(), empty_intent());

        let ranger_hp = UnitKind::Ranger.stats().max_hp;
        for _ in 0..180 {
            sim.step();
        }
        assert!(
            sim.units[2].hp < ranger_hp || !sim.units[2].alive,
            "Veil Cantor pulse should damage the targeted Ranger"
        );

        sim.units[1].alive = true;
        sim.units[1].hp = Fx::from_int(20);
        sim.units[1].x = Fx::from_ratio(12, 10);
        sim.units[1].y = Fx::ZERO;
        sim.units[3].alive = true;
        sim.units[3].mesh_links = 4;
        sim.units[3].buff_ticks = 90;
        sim.units[3].x = Fx::from_ratio(18, 10);
        sim.units[3].y = Fx::ZERO;
        sim.units[0].ability_cooldown = 0;
        sim.cmd_ability(0, &[1], Fx::ZERO, Fx::ZERO);
        assert!(
            sim.units[0].buff_ticks > 0,
            "Choir Resonance should prime the Veil Cantor"
        );
        assert!(
            sim.zones
                .iter()
                .any(|z| z.kind == crate::types::ZoneKind::BioBloom),
            "Choir Resonance should expand a restorative BioBloom pool"
        );
        assert!(
            sim.units[1].hp > Fx::from_int(20),
            "Choir Resonance should accelerate carapace regeneration for nearby Xenovir"
        );
        assert_eq!(
            sim.units[3].mesh_links, 0,
            "Choir Resonance should disrupt nearby Axiom Mesh-Link"
        );
    }

    #[test]
    fn test_umbra_bombard_mortar_splash_and_cauterize_volley() {
        let mut sim = Simulation::new(2, 1, 26);
        sim.units.clear();
        sim.obstacles.clear();
        sim.buildings.clear();

        sim.units.push(Unit::new(
            1,
            0,
            UnitKind::UmbraBombard,
            Fx::ZERO,
            Fx::ZERO,
            Fx::ZERO,
            0,
        ));
        sim.units.push(Unit::new(
            2,
            1,
            UnitKind::RazorMite,
            Fx::from_int(8),
            Fx::ZERO,
            Fx::ZERO,
            2048,
        ));
        sim.units.push(Unit::new(
            3,
            1,
            UnitKind::RazorMite,
            Fx::from_ratio(85, 10),
            Fx::from_ratio(4, 10),
            Fx::ZERO,
            2048,
        ));
        sim.units[0].order = Order::AttackTarget { target_id: 2 };
        sim.intents.resize(sim.units.len(), empty_intent());

        let mite_hp = UnitKind::RazorMite.stats().max_hp;
        for _ in 0..180 {
            sim.step();
        }
        assert!(
            sim.units[1].hp < mite_hp || !sim.units[1].alive,
            "Umbra Bombard mortar should damage the primary mite"
        );
        assert!(
            sim.units[2].hp < mite_hp || !sim.units[2].alive,
            "Umbra Bombard splash should clip a nearby mite"
        );
        assert!(
            sim.zones
                .iter()
                .any(|z| z.kind == crate::types::ZoneKind::BioBloom),
            "Umbra Bombard mortar impacts should seed corrosive BioBloom"
        );

        sim.units[0].ability_cooldown = 0;
        sim.cmd_ability(0, &[1], Fx::from_int(8), Fx::ZERO);
        assert!(
            sim.units[0].buff_ticks > 0,
            "Cauterize Volley should brace the Umbra Bombard"
        );
        assert_eq!(sim.units[0].weapon_cooldown, 0);

        sim.units.push(Unit::new(
            4,
            1,
            UnitKind::VectorDrone,
            Fx::from_int(8),
            Fx::from_int(2),
            Fx::ZERO,
            2048,
        ));
        sim.units[3].order = Order::HoldPosition;
        let shield_before = sim.units[3].shield;
        sim.units[0].order = Order::AttackTarget { target_id: 4 };
        sim.intents.resize(sim.units.len(), empty_intent());
        for _ in 0..180 {
            sim.step();
        }
        assert!(
            sim.units[3].shield < shield_before || !sim.units[3].alive,
            "Cauterize Volley should scour Axiom shields"
        );
    }
