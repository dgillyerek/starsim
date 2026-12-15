# StarSim — Unreal Engine 5 AAA Renderer Bridge

This directory contains the **Unreal Engine 5 C++** client shell wired directly to our deterministic 60Hz Rust simulation (`sim_abi.dll`).

## Included Files
- `StarSim.uproject` — UE5 project with `Niagara` and `EnhancedInput` enabled
- `Source/StarSim/Public/StarSimNative.h` & `Private/StarSimNative.cpp` — Dynamic loader & C-ABI bindings for `sim_abi.dll`
- `Source/StarSim/Public/StarSimManager.h` & `Private/StarSimManager.cpp` — `AStarSimManager` running 60Hz deterministic simulation ticks, 144+ FPS Actor interpolation, and Blueprint/Niagara VFX event hooks (`OnSimEventFired`)
- `Binaries/Win64/sim_abi.dll` — Pre-built native Windows simulation core
- `Content/Levels/sector09.glb` — Base 2.5D Sector 09 blocking/elevation reference matching `sim-core/src/terrain.rs`

## Turning This Into Full AAA Production
1. Install **Unreal Engine 5.4+** from the Epic Games Launcher and open `StarSim.uproject` (accept prompt to build `StarSim` C++ module).
2. Use the 4 AAA concept sheets in `../assets/concept/` (`sector09_keyart.png`, `vanguard_lineup.png`, `axiom_lineup.png`, `xenovir_lineup.png`) with an AI 3D generator (Rodin / Meshy / Tripo3D) + Blender/Mixamo rigging to export high-poly 30k-tri PBR `.fbx`/`.glb` character Blueprints, and assign them to `AStarSimManager::UnitActorClasses[0..9]`.
3. Dress **Sector 09** (`Content/Levels/sector09.glb`) with **Fab / Quixel Megascans** wet basalt cliff assemblies, weathered sci-fi deck plating, Lumen lighting, volumetric fog, and Niagara GPU VFX driven by `OnSimEventFired`.
