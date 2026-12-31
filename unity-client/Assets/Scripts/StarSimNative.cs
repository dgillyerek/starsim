using System;
using System.Runtime.InteropServices;

namespace StarSim
{
    /// Native P/Invoke bridge to the deterministic 60Hz Rust simulation (`sim_abi.dll`).
    /// Drop `sim_abi.dll` into `Assets/Plugins/x86_64/` inside Unity.
    public static class StarSimNative
    {
        private const string DllName = "sim_abi";

        public const int UnitStride = 21; // [20] = active harvest node id (0 if not attached)
        public const int ProjStride = 10;
        public const int EventStride = 8;
        public const int ZoneStride = 6;
        public const int LinkStride = 7;
        public const int ResourceStride = 8;
        public const int BuildingStride = 28; // [20]=construct progress, [21]=rally set, [22]=rally x, [23]=rally y, [24]=rally node, [25]=builder id, [26]=turret target, [27]=attack flash
        public const int TrainQueueCap = 6;
        public const int OrderQueueStride = 6;
        public const int EconomyLen = 20; // [16]/[17]=supply used, [18]/[19]=supply cap

        /// BuildingKind values mirrored from sim-core.
        public const int BuildingCommandHQ = 0;
        public const int BuildingSiphonPylon = 1;
        public const int BuildingBloomTendril = 2;
        public const int BuildingDropArmory = 3;
        public const int BuildingStriderGantry = 4;
        public const int BuildingChassisCompiler = 5;
        public const int BuildingSingularityForge = 6;
        public const int BuildingGestationPolyp = 7;
        public const int BuildingChrysalisPit = 8;
        public const int BuildingAxiomSentinel = 9;
        public const int BuildingVanguardBastion = 10;
        public const int BuildingXenovirSpine = 11;
        public const int BuildingVanguardSupplyDepot = 12;
        public const int BuildingAxiomSupplyCapacitor = 13;
        public const int BuildingXenovirSupplyNode = 14;

        /// ResourceKind values mirrored from sim-core.
        public const int ResourceAlloy = 0;      // Ferrite Alloy
        public const int ResourceFlux = 1;       // Plasma Flux
        public const int ResourceResonance = 2;  // Resonance Crystal

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern void sim_init_matchup(uint playerFaction, uint enemyFaction, uint seed);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern void sim_step();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern float sim_get_terrain_height(float x, float y);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern void sim_set_tuning(uint paramId, float value);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern IntPtr sim_get_input_scratch_ptr();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern void sim_cmd_move(uint team, uint count, float x, float y);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern void sim_cmd_move_q(uint team, uint count, float x, float y, uint queued);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern void sim_cmd_attack_move(uint team, uint count, float x, float y);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern void sim_cmd_attack_target(uint team, uint count, uint targetId);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern void sim_cmd_stop(uint team, uint count);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern void sim_cmd_hold(uint team, uint count);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern void sim_cmd_patrol(uint team, uint count, float x, float y);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern void sim_cmd_ability(uint team, uint count, float x, float y);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_cmd_train(uint team, uint unitKind);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_cmd_train_at(uint team, uint unitKind, uint buildingId);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_cmd_cancel_train(uint team, uint buildingId, uint slot);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_cmd_build(uint team, uint buildingKind, float x, float y);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_cmd_build_workers(uint team, uint buildingKind, float x, float y, uint count);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_cmd_cancel_build(uint team, uint buildingId);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_cmd_resume_build(uint team, uint count, uint buildingId);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_cmd_set_rally(uint team, uint buildingId, float x, float y, uint nodeId);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_cmd_upgrade(uint team, uint upgradeId);

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern IntPtr sim_get_units_ptr();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_get_units_count();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern IntPtr sim_get_projectiles_ptr();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_get_projectiles_count();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern IntPtr sim_get_events_ptr();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_get_events_count();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern IntPtr sim_get_zones_ptr();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_get_zones_count();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern IntPtr sim_get_links_ptr();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_get_links_count();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern IntPtr sim_get_stats_ptr();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern IntPtr sim_get_buildings_ptr();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_get_buildings_count();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern IntPtr sim_get_resources_ptr();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_get_resources_count();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern IntPtr sim_get_economy_ptr();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_get_economy_len();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern IntPtr sim_get_order_queue_ptr();

        [DllImport(DllName, CallingConvention = CallingConvention.Cdecl)]
        public static extern uint sim_get_order_queue_count();
    }
}
