# StarSim — Unity Native Client Bridge

This directory holds the native **Unity** integration layer wired directly to our deterministic 60Hz Rust core (`sim_abi.dll`) and Blender 5.2 `.glb` assets:

- `Assets/Plugins/x86_64/sim_abi.dll` — Native Windows simulation library (`cargo build --release -p sim-abi`)
- `Assets/Scripts/StarSimNative.cs` — Complete C# P/Invoke bindings (`sim_init_matchup`, `sim_step`, `sim_cmd_*`, `sim_get_*_ptr`)
- `Assets/Scripts/StarSimRunner.cs` — Fixed 60Hz sim loop + 144Hz interpolated `.glb` prefab renderer
- `Assets/Models/*.glb` — Character models for **Vanguard**, **Axiom**, and **Xenovir**, plus normalized faction buildings (`vanguard_hq_ares_lander`, `vanguard_t12_drop_armory`, `vanguard_t3_strider_gantry`, `axiom_hq_consensus_spire`, `axiom_t12_chassis_compiler`, `axiom_t3_singularity_forge`, `xenovir_hq_brood_ark`, `xenovir_t12_gestation_polyp`, `xenovir_t3_chrysalis_pit`) and resource nodes (`resource_ferrite_alloy`, `resource_plasma_flux`, `resource_resonance_crystal`)
- `Assets/Levels/sector09.glb` — **Sector 09 — Orbital Relay Basin** sculpted 3D terrain & landmarks

## Opening in Unity
1. Open **Unity Hub** (`D:\Unity\Unity Hub\Unity Hub.exe`) and install **Unity 6 LTS** (with URP).
2. Create or open a 3D (URP) project pointing to `D:\Development\StarSim\unity-client`.
3. Drag `Assets/Levels/sector09.glb` into the scene at `(0, 0, 0)` and attach `StarSimRunner` to a manager object, assigning character `Assets/Models/*.glb` to `unitPrefabs[0..12]`, Vanguard HQ to `buildingPrefabs[0]`, production buildings to `buildingPrefabs[3..8]`, Axiom/Xenovir HQs to `axiomHqPrefab` / `xenovirHqPrefab`, and resource nodes to `resourcePrefabs[0..2]` (`resource_ferrite_alloy`, `resource_plasma_flux`, `resource_resonance_crystal`).
