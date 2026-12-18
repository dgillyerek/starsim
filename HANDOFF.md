# StarSim — Engineering & Art Handoff Guide

## 1. Vision & Architecture

**StarSim** is a decoupled, deterministic **60Hz fixed-point RTS simulation core** built in Rust (`crates/sim-core`) and exposed over a flat C-ABI (`crates/sim-abi`), designed to replicate StarCraft II's zero-inertia micro responsiveness (`damage_point` frames, cancelable weapon backswing, 1-tick steering snap, and soft boid separation) while rendering through any engine shell.

```text
+-------------------------------------------------------------------+
| crates/sim-core (Pure Rust, Fixed-Point Q22.10, 60Hz tick)        |
|  - fixed.rs, terrain.rs, spatial.rs, steering.rs, combat.rs,      |
|    scenarios.rs, types.rs                                         |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
| crates/sim-abi (Flat C-ABI + Shared Memory Buffers)               |
|  - Compiles to sim_abi.dll  -> Unreal Engine 5.9 C++ (and Unity)  |
|  - Compiles to sim_core.wasm -> Three.js Web Preview              |
+------------------+------------------------------+-----------------+
                   |                              |
                   v                              v
+----------------------------------+  +-----------------------------+
| unreal-client (UE 5.9 C++ Shell) |  | web-client (Three.js + Vite)|
|  - AStarSimManager @ 144+ FPS    |  |  - Instant browser preview  |
|  - /Game/Maps/Sector09.umap      |  |  - GLTFLoader + Bloom + HUD |
+----------------------------------+  +-----------------------------+
```

---

## 2. Factions, Unit Kinds (`0..12`), 3-Resource Economy & Showcase Level

### Three Original Futuristic Factions & Complete Unit Table (`60 Hz` Simulation)
> *Fire Rate = `60 / cooldown`, Base DPS = `Damage × Fire Rate`. High ground grants **`+1.25` range**.*

#### Vanguard Coalition (`0`, Humans)
| `UnitKind` | Unit Name | Role / Tier | HP / Shd | Armor | Damage | Cooldown (Fire Rate) | Base DPS | Range | Speed | Move | Cost (`A`/`F`/`R`) | Train | Asset Slug | Signature Ability / Role |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---|---|
| `10` | **Scavenger Rig** | Worker | 85 / 0 | 1 | 4 | 0.60s (1.67/s) | 6.7 | 1.8 | 3.15 | Ground | 50A | 3.0s | `vanguard_scavenger` | Shuttle mines `14A` / `12F` / `10R` per trip to HQ |
| `0` | **Ranger** | T1 Core | 52 / 0 | 0 | 6 | 0.43s (2.31/s) | 13.8 | 5.6 *(hitscan)* | 3.25 | Ground | 65A | 3.5s | `vanguard_ranger` | **Thruster Dash** (`6s` CD): 4.2u dash + `+45%` spd, `+35%` ROF (4s) |
| `1` | **Aegis Enforcer** | T2 Heavy | 155 / 0 | 2 | 11 | 0.70s (1.43/s) | 15.7 | 3.5 *(hitscan)* | 2.65 | Ground | 95A 45F | 5.0s | `vanguard_aegis` | **Lock Phalanx** (`10s` CD): `-45%` self dmg + `3.0u` `-28%` ally aura |
| `2` | **Valkyrie Walker** | T3 Elite | 190 / 0 | 1 | 32 *(pierce)* | 1.83s (0.55/s) | 17.5/tgt | 10.5 *(min 2.0)* | 2.25 | Ground | 140A 80F 55R | 7.0s | `vanguard_valkyrie` | **Overcharge Rail** (`8s` CD): instant weapon cooldown reset |

#### The Axiom Collective (`1`, AI Robots)
*Passive: **Mesh-Link** cuts weapon cooldown by `6%` per nearby Axiom unit (up to `-30%`); shields regen after `4s` out of combat.*

| `UnitKind` | Unit Name | Role / Tier | HP / Shd | Armor | Damage | Cooldown (Fire Rate) | Base DPS | Range | Speed | Move | Cost (`A`/`F`/`R`) | Train | Asset Slug | Signature Ability / Role |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---|---|
| `11` | **Fabricator Drone** | Worker | 50 / 40 | 0 | 4 | 0.63s (1.58/s) | 6.3 | 2.5 | 3.55 | Hover | 50A | 3.0s | `axiom_fabricator` | Deploys wireless **Siphon Pylon** (`35A`; streams `+6A`/`+5F`/`+4R`/s) |
| `3` | **Vector Drone** | T1 Core | 45 / 45 | 0 | 7 *(+3 ≥3 links)* | 0.63s (1.58/s) | 11.1 | 6.0 | 3.65 | Hover | 65A | 3.5s | `axiom_vector` | **Overclock Sync** (`8s` CD): `+18` shield + 3s buff |
| `4` | **Tessera** | T2 Tech | 100 / 110 | 1 | 15 *(+4 Relay)* | 0.87s (1.15/s) | 17.3 | 6.5 *(8.5 Relay)* | 3.30 | Hover | 95A 45F | 5.0s | `axiom_tessera` | **Form Shift** (`3s` CD): Relay mode (`+2.0` rng, `+4` dmg, `+18%` ROF, `4.2u` shield aura) |
| `5` | **Nanite Weaver** | T3 Elite | 110 / 90 | 1 | 8 | 0.73s (1.36/s) | 10.9 *(+Mites)* | 6.2 | 2.70 | Hover | 140A 80F 55R | 7.0s | `axiom_weaver` | **EMP Pulse** (`9s` CD): `3.6u` `-65` shields & `3.5s` silence; auto-prints Mites (`3.5s`) |
| `6` | **Razor-Mite** | Fabricated | 22 / 10 | 0 | 5 | 0.47s (2.14/s) | 10.7 | 0.65 *(melee)* | 4.90 | Ground | Free *(Weaver)* | Auto | `axiom_mite` | Autonomous micro swarm drone (cap 24/team) |

#### The Xenovir (`2`, Deep-Space Aliens)
*Passive: **Bio-Bloom** pools give Xenovir `+22%` move speed & `+3 HP/s` regen while slowing enemies `-25%` (`4 DPS`).*

| `UnitKind` | Unit Name | Role / Tier | HP / Shd | Armor | Damage | Cooldown (Fire Rate) | Base DPS | Range | Speed | Move | Cost (`A`/`F`/`R`) | Train | Asset Slug | Signature Ability / Role |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---|---|
| `12` | **Spore Forager** | Worker | 75 / 0 | 0 | 5 | 0.53s (1.88/s) | 9.4 | 1.5 | 3.75 | Ground | 50A | 3.0s | `xenovir_forager` | Roots **Bloom Tendril** (`25A`; `Bio-Bloom` + `+5A`/`+4F`/`+4R`/s, or `+7`/`+6`/`+6` tended) |
| `7` | **Nyx Lasher** | T1 Core | 62 / 0 | 0 | 9 | 0.53s (1.88/s) | 16.9 | 1.9 *(melee)* | 4.10 | Ground | 65A | 3.5s | `xenovir_nyx` | **Shadow Pounce** (`6s` CD): leaps up to `7.5u` over cliffs & obstacles |
| `8` | **Vesper Slinger** | T2 Artillery | 78 / 0 | 0 | 16 *(1.5u splash)* | 1.07s (0.94/s) | 15.0 *(AoE)* | 7.4 | 3.15 | Hover | 95A 45F | 5.0s | `xenovir_vesper` | **Spore Surge** (`8s` CD): `3.4u` `Bio-Bloom` pool up to `9u`; attacks seed `2.4u` pools |
| `9` | **Maw Leviathan** | T3 Elite | 285 / 0 | 2 | 24 | 0.93s (1.07/s) | 25.7 | 1.6 *(melee)* | 2.80 | Ground | 140A 80F 55R | 7.0s | `xenovir_maw` | **Bio-Nova** (`9s` CD): `3.8u` radial `36` dmg shockwave + `Bio-Bloom` pool |

### 3-Resource Asymmetric Economy & Structures
- **Resources Used by All 3 Races:**
  - **Ferrite Alloy (`Alloy`)** — base matter for all workers, T1/T2/T3 units, structures, and upgrades.
  - **Plasma Flux (`Flux`)** — high-energy vent fuel for T2/T3 units and upgrades.
  - **Resonance Crystal (`Resonance`)** — contested Relay shards for T3 elites and all global tech upgrades.
- **Structures:** **Command HQ** (`1800 HP`, Axiom `+500 Shield`, 6-slot production queue), **Axiom Siphon Pylon** (`220 HP / 140 Shd`, `35A`), **Xenovir Bloom Tendril** (`280 HP`, `25A`, passive regen + `5.5u` Bio-Bloom).
- **HQ Global Tech Upgrades (Lv 1–3, Cost `70A 45F 35R` × level):** **Weapons** (`+15%` DMG/lvl), **Armor** (`+1` flat armor/lvl), **Overdrive** (`+10%` speed & `-15%` ability CD/lvl).

### Showcase Level: `Sector 09 — Orbital Relay Basin` (`160 × 120`)
- Expanded **2.5× linear (`160 × 120` sim units, >6× playable area)** 2.5D heightmap in `crates/sim-core/src/terrain.rs`:
  - **West & East Main Base High-Ground Plateaus** (`|x| ∈ [44, 80]`, `+2.4` height) with Command HQs at `(±62, 0)` and starter resource arcs.
  - **4 Wide Armored Siege Ramps** (`|x| ∈ [38, 44]`, `|y| ∈ [18, 28]`).
  - **4 Natural Expansion Coves** at `(±24, ±44)` (2 Alloy, 1 Flux, 1 Resonance each).
  - **Central Orbital Relay Basin** (`|x| ≤ 38`) housing the Fractured Relay Core, flanking Relay Pylons, 4 diagonal basalt cover pillars, and **4 contested high-yield Resonance Crystal spires** at `(±10, ±10)` (**34 total resource nodes** map-wide).
- UE5 coordinate mapping (`AStarSimManager::SimUnitsToCm = 100.0f`): `1` simulation unit = `100 cm` (`1 meter`). Blender exports (`export_yup=True` from `(x_sim, -y_sim, z)`) map `1:1` to UE5 centimeters (`±8000 cm × ±6000 cm`).

---

## 3. Repository Layout

- `STORY.md` — World Bible & narrative design for Vanguard, Axiom, and Xenovir
- `crates/sim-core/src/` — `lib.rs`, `fixed.rs`, `types.rs`, `terrain.rs`, `spatial.rs`, `steering.rs`, `combat.rs`, `economy.rs`, `scenarios.rs`
- `crates/sim-abi/src/lib.rs` — Flat C-ABI (`sim_init`, `sim_step`, `sim_cmd_*`, `sim_get_units_ptr`, `sim_get_resources_*`, `sim_get_buildings_*`, `sim_get_economy_ptr`, etc.)
- `unreal-client/` — Unreal Engine 5.9 project (`StarSim.uproject`)
  - `Source/StarSim/Public/` & `Private/` — `StarSimManager` (with HDR 3D/Niagara VFX + `USkeletalMeshComponent` animation playback), `StarSimNative`, `StarSimPlayerController`, `StarSimCameraPawn`, `StarSimGameMode`, `StarSimHUD`
  - `Config/DefaultEngine.ini` — DX12 / SM6, Lumen software RT, Nanite, VSM, startup map `/Game/Maps/Sector09`
  - `Content/Maps/Sector09.umap` — Assembled playable map with twilight Lumen lighting, Volumetric Fog, Nanite meshes, Master PBR materials, and wired `StarSimManager`
  - `Content/Materials/` — Procedural UE 5.9 Master PBR & VFX materials (`M_Sector09_*`, `M_Unit_Van*`, `M_VFX_Emissive`)
  - `Content/Levels/` & `Content/Models/` — Imported UE5 `.uasset` Static/Skeletal meshes, animations, textures, and `.glb` sources
  - `Scripts/setup_sector09.py` — Automated UE5 Python asset importer & level assembler (includes clean reset of stale `/Game/Levels/sector09` & existing level actors)
  - `Scripts/upgrade_sector09_aaa.py` — UE 5.9 AAA Master PBR material, Nanite, `SkeletalMesh`/`AnimSequence` importer, and `Sector09` re-wiring script
- `web-client/` — TypeScript + Three.js + Vite playable browser client (`src/main.ts`, `renderer.ts` with `THREE.AnimationMixer` + `SkeletonUtils.clone` + offline PBR/Cycles lightmaps + 3D Resource Nodes & Buildings, `simBridge.ts`, `input.ts`, `hud.ts`, `minimap.ts`, `audio.ts`), plus `public/assets/textures/sector09/` (26 offline PBR, macro, and Cycles-baked AO/lightmap PNGs)
- `unity-client/` — Unity C# P/Invoke scaffold (`Assets/Scripts/StarSimNative.cs`, `StarSimRunner.cs`, `Assets/Models/`, `Assets/Levels/`)
- `assets/`
  - `blender/` — `generate_sector09.py`, `generate_sector09_textures.py`, `generate_characters.py`, `generate_harvesters.py`, `bake_for_ue5.py`, `normalize_highpoly.py`, `rig_valkyrie_mech.py`, `rig_ranger.py`, `rig_aegis.py`, `rig_non_vanguard.py`
  - `sculta/` — Sculta CAD scripts (`axiom_mite.sculta`, `vanguard_valkyrie.sculta`)
  - `concept/` — AAA concept sheets (`sector09_keyart.jpg`, `vanguard_lineup.jpg`, `axiom_lineup.jpg`, `xenovir_lineup.jpg`), `portraits/`, and all 12 isolated unit reference PNGs in `assets/concept/units/` (9 combat + 3 harvesters)
  - `levels/` & `models/` — Master `.glb` exports (`sector09.glb`, 9 rigged combat units, 3 TRELLIS.2 harvesters, `axiom_mite.glb`) and `assets/models/highpoly/` TRELLIS.2 raw drops
- `scripts/` — `build-wasm.ps1`, `import-highpoly.ps1`, `generate_units_hf.py`, `clean_concept_units.py`

---

## 4. Building & Running on a Fresh Clone

> Note: `unreal-client/Binaries/`, `unreal-client/Intermediate/`, `unreal-client/Saved/`, `target/`, and `node_modules/` are excluded by `.gitignore`. Generate them on a fresh machine using the steps below.

### Prerequisites (Windows)
- **Rust** (`stable-x86_64-pc-windows-msvc` + `wasm32-unknown-unknown` targets via `rustup`)
- **Unreal Engine 5.9** (installed at `C:\Users\derek\Epic Games\UE_5.9` on this machine)
- **Visual Studio 2022 / BuildTools** (`MSVC`) + **Windows 11 SDK `10.0.26100.0`** (required by UE 5.9 `Windows_SDK.json`)
- **Node.js** (`v24+` for `web-client` and `npx sculta-3d`) & **Blender 5.2 LTS** at `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe`

### Step A — Test Rust Core & Build `sim_abi.dll`
```powershell
$env:PATH = "$env:USERPROFILE\.cargo\bin;$env:PATH"
cargo test --workspace
cargo build --release -p sim-abi

New-Item -ItemType Directory -Path ".\unreal-client\Binaries\Win64" -Force | Out-Null
Copy-Item ".\target\release\sim_abi.dll" ".\unreal-client\Binaries\Win64\sim_abi.dll" -Force
```

### Step B — Compile UE 5.9 Editor Module & Launch `Sector09`
```powershell
& "C:\Users\derek\Epic Games\UE_5.9\Engine\Build\BatchFiles\Build.bat" StarSimEditor Win64 Development "$PWD\unreal-client\StarSim.uproject" -waitmutex
Start-Process "C:\Users\derek\Epic Games\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe" -ArgumentList "`"$PWD\unreal-client\StarSim.uproject`""
```
*(Optional: if you add high-poly `.glb` models or re-run the AAA material/Nanite/skeletal upgrade headlessly — note `-AllowCommandletRendering` is required so UE 5.9 compiles materials:)*
```powershell
& "C:\Users\derek\Epic Games\UE_5.9\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" "$PWD\unreal-client\StarSim.uproject" -ExecutePythonScript="$PWD\unreal-client\Scripts\upgrade_sector09_aaa.py" -nop4 -unattended -nosplash -AllowCommandletRendering
```
*(Verify `Saved\Logs\StarSim.log` ends with `=== StarSim Sector 09 AAA Upgrade Complete! ===`.)*

### Step C — Web Preview (`web-client`)
```powershell
.\scripts\build-wasm.ps1
cd .\web-client
npm install
npm run dev
```

---

## 5. Controls (Web Preview & UE 5.9 PIE)

- **Left-drag**: Box select (`Shift` to add) | **`Escape`**: Cancel attack/patrol targeting or clear selection | **`Q`**: Select combat army | **`W`**: Select & center harvesters
- **`Home` / `Backspace`**: Center camera on your Command HQ (Web Preview)
- **Right-click**: Move, focus-fire enemy unit/building, or **gather** a resource node with selected harvesters | **`A` + Left-click**: Attack-Move | **`P` + Left-click**: Patrol
- **`E`**: Race signature ability | **`S` / `H`**: Stop / Hold position *(units start unselected with no ground rings, do not auto-attack when idle/holding position, and the Sector 09 enemy AI waits 1 minute / `3600` ticks before attacking)* | **Bottom HUD**: HQ Train (`Harvester` / `T1` / `T2` / `T3`) & Tech Upgrades (`Weapons` / `Armor` / `Overdrive`)
- **`Z`**: Toggle showcase close-up camera | **Arrow keys / Middle-mouse drag**: Pan camera | **Mouse wheel**: Zoom
- **`Space`**: Restart matchup (Web top bar or `1`/`2`/`3` & `F1`/`F2`/`F3` in UE5 PIE switches races)

---

## 6. AAA Art & VFX Upgrade Workflow (Inside UE 5.9 Editor)

No Rust gameplay changes are needed to upgrade visuals to AAA fidelity:
1. **Megascans Environment & Niagara VFX (`Window → Fab`):** Drag Quixel Megascans volcanic basalt cliffs, sci-fi metal decking, and Niagara VFX onto `Sector09`. Subclass `AStarSimManager` in Blueprint and implement `OnSimEventFired(EventKind, Team, StartWorld, EndWorld, RadiusCm, Value)` to drive weapon tracers, dashes, and explosions.
2. **30k-Tri Sculpted Characters:** Upload the 9 cropped unit PNGs in `assets/concept/units/` to Meshy / Tripo3D / Rodin (+ Mixamo or AccuRIG for skeletal animation), then either:
   - Assign your Skeletal/Blueprint actor classes directly to `AStarSimManager::UnitActorClasses[0..9]` in the Details panel, **or**
   - Drop high-poly `.glb`/`.gltf`/`.fbx` meshes named after unit slugs (e.g., `vanguard_ranger.glb`) into `assets/models/highpoly/` and run `.\scripts\import-highpoly.ps1`.
3. **Save & Press Play:** All 60Hz deterministic micro, high-ground bonuses, and race abilities run directly from `sim_abi.dll`.

---

## 7. Engineering & Art Status (Done vs. Not Done Yet)

### Done
- **Toolchain & Core Build:**
  - Installed Rust (`1.100.1`, `stable-x86_64-pc-windows-msvc` + `wasm32-unknown-unknown`), passed `12/12` `sim-core` unit tests, built release `sim_abi.dll` (deployed to `unreal-client/Binaries/Win64/` and `unity-client/Assets/Plugins/x86_64/`) and `sim_core.wasm` (deployed to `web-client/public/`).
  - Installed `web-client` npm packages, verified `npm run build` (`tsc && vite build`), and verified live Three.js preview in-browser (`200 OK` across all assets, zero console errors).
  - Compiled `StarSimEditor` (`Win64 Development`) in UE 5.9 and verified Play-In-Editor launch on `/Game/Maps/Sector09`.
- **Combat Behavior, Test-Scene Pacing, Selection UX & Camera Polish:**
  - Disabled idle and hold-position auto-attacking in [combat.rs](crates/sim-core/src/combat.rs) (including gating `NaniteWeaver` Razor-Mite fabrication to active attack/patrol orders) so units only fight on explicit attack/attack-move/patrol commands; delayed the Sector 09 enemy AI attack in [scenarios.rs](crates/sim-core/src/scenarios.rs) to 1 minute (`3600` ticks at 60 Hz), covered by new unit tests in [lib.rs](crates/sim-core/src/lib.rs).
  - Removed unselected `teamRing` / enemy rings ([renderer.ts](web-client/src/renderer.ts), [StarSimManager.cpp](unreal-client/Source/StarSim/Private/StarSimManager.cpp)), stopped auto-selecting units on startup/restart ([main.ts](web-client/src/main.ts), [StarSimPlayerController.cpp](unreal-client/Source/StarSim/Private/StarSimPlayerController.cpp)), added `Escape` deselection ([input.ts](web-client/src/input.ts)), and steepened the default tactical camera pitch to `58°` in web ([renderer.ts](web-client/src/renderer.ts)) and `-60°` in UE 5.9 ([StarSimCameraPawn.cpp](unreal-client/Source/StarSim/Private/StarSimCameraPawn.cpp)).
- **UE 5.9 AAA Materials, Nanite, & HDR Combat VFX:**
  - Built 10 procedural Master PBR & VFX Materials under `/Game/Materials/` via [upgrade_sector09_aaa.py](unreal-client/Scripts/upgrade_sector09_aaa.py): `M_Sector09_BasaltCliff`, `M_Sector09_ArmoredDeck`, `M_Sector09_ObsidianArmor`, `M_Sector09_RelayCore`, `M_Sector09_HazardAmber`, `M_VFX_Emissive`, `M_Unit_VanCeramic`, `M_Unit_VanSteel`, `M_Unit_VanCobalt`, and `M_Unit_VanVisor`.
  - Enabled Nanite across Sector 09 static meshes (`136/136`) and unit models, enabled Volumetric Fog, and tuned `PostProcessVolume` bloom/vignette/AO.
  - Upgraded `AStarSimManager` ([StarSimManager.h](unreal-client/Source/StarSim/Public/StarSimManager.h) / [StarSimManager.cpp](unreal-client/Source/StarSim/Private/StarSimManager.cpp)) to replace programmer `DrawDebug*` lines/spheres with pooled HDR glowing 3D tracer beams, piercing rail beams, expanding Splash/EMP/Bio-Nova shockwave discs, death burst point lights, glowing projectiles, ground zone discs, Axiom Mesh-Link neural tethers, and `EventNiagaraEffects` hooks.
- **Skeletal Animation Pipeline (UE 5.9 + Three.js):**
  - `AStarSimManager` now supports `UnitSkeletalMeshes`, `UnitIdleAnims`, `UnitWalkAnims`, and `UnitAttackAnims` with `USkeletalMeshComponent` playback driven by `AnimState`.
  - `web-client/src/renderer.ts` now clones skinned meshes via `SkeletonUtils.clone` and drives `THREE.AnimationMixer` with `0.14s` crossfades across `Idle`, `Walk`, and `Attack` (disabling the fake placeholder bounce for rigged units).
- **Sector 09 Key-Art Fidelity Overhaul (`generate_sector09_textures.py` + `generate_sector09.py` + `web-client/src/renderer.ts`):**
  - Added [generate_sector09_textures.py](assets/blender/generate_sector09_textures.py) to generate 7 seamless 1024×1024 PBR texture sets (`*_albedo.png`, tangent-space `*_normal.png`, `*_roughness.png` for `basin_deck`, `plateau_plate`, `ramp_grate`, `basalt_cliff`, `volcanic_dirt`, `struct_concrete`, `struct_steel`) plus a 2048×2048 world-space `sector09_macro.png` (feathered dust/dirt edge blends, curved tire tracks, chasm darkening, weathered landing pad stencils, and hazard chevrons) in `web-client/public/assets/textures/sector09/`.
  - Upgraded [generate_sector09.py](assets/blender/generate_sector09.py) to carve a recessed rocky gorge beneath the 4 elevated armored bridge decks (`Sector09_RampDeck` with piers and X-trusses flush with sim walk height `0..2.4`), sculpt faceted columnar basalt cliff formations (`create_rock_cluster`), upgrade the central Relay Core with 3 obsidian spires, 14 floating shards (`RelayObsidian`), and 18 lightning arcs, pack non-overlapping `UV2` (`LightMap`), and bake 2048×2048 Cycles AO + multi-light twilight/amber/cyan lightmaps (`sector09_terrain_{ao,lightmap}.png`, `sector09_arch_{ao,lightmap}.png`); exported `sector09.glb` (`8.95 MB`) to `assets/levels/`, `web-client`, `unreal-client`, and `unity-client`.
  - Upgraded [renderer.ts](web-client/src/renderer.ts) with offline PBR `map`/`normalMap`/`roughnessMap`, `UV2` baked `aoMap`/`lightMap` (`flipY = false`), `uMacroMap` terrain shader overlay via `onBeforeCompile`, `Sector09_RampDeck` raycasting, a procedural equirectangular twilight HDRI (`createTwilightHdriEnv`), `FogExp2`, rebalanced twilight + cyan core + warm amber lamp lighting, multi-layered chasm & cyan-lit core mist, volumetric Relay Core plasma halo + vertical energy spire, additive amber lamp halos, soft radial ground shadows, and speed-scaled walk animations; verified `npm run build` (`tsc && vite build`).
- **All 12 Unit Models Upgraded via TRELLIS.2 & Rigging Pipeline:**
  - Cleaned & centered all 9 combat unit reference PNGs in `assets/concept/units/` via [clean_concept_units.py](scripts/clean_concept_units.py), generated all 9 combat units + all 3 newly designed harvester concepts (`vanguard_scavenger.png`, `axiom_fabricator.png`, `xenovir_forager.png`) at `1024` resolution via `microsoft/TRELLIS.2` ([generate_units_hf.py](scripts/generate_units_hf.py)) into `assets/models/highpoly/`.
  - Rigged and animated all 9 combat units (`vanguard_valkyrie` via `rig_valkyrie_mech.py`, `vanguard_ranger` via `rig_ranger.py`, `vanguard_aegis` via `rig_aegis.py`, and all 6 Axiom/Xenovir combat units via `rig_non_vanguard.py`), decimated & normalized all 3 TRELLIS.2 harvesters (`50,000` polys each) via [normalize_highpoly.py](assets/blender/normalize_highpoly.py) (updated with harvester target heights and `--only` filtering), kept Sculta CAD `axiom_mite.glb`, and deployed all `.glb` models across `web-client`, `unreal-client`, and `unity-client`.
  - Fixed `assets/blender/normalize_highpoly.py` (repo-relative paths, `YAW_OFFSET_DEG` rotation, multi-part mesh join, WebP → lossless PNG conversion for UE 5.9 Interchange, and `--only` flag), `scripts/import-highpoly.ps1`, and `scripts/generate_units_hf.py`.

- **Expanded `160 × 120` Sector 09 Map & 3-Resource Asymmetric Harvesting Economy:**
  - Expanded playable arena in `crates/sim-core` (`ARENA_HALF_W = 80`, `ARENA_HALF_H = 60`, `spatial.rs`, `terrain.rs`, `scenarios.rs`) and `assets/blender/generate_sector09.py`: West & East Main Base plateaus, 4 wide armored ramps, 4 Natural Expansion coves at `(±24, ±44)`, Central Orbital Relay Basin with 4 contested high-yield Resonance spires, and 34 total resource nodes.
  - Added [economy.rs](crates/sim-core/src/economy.rs) + C-ABI/WASM exports in [sim-abi/src/lib.rs](crates/sim-abi/src/lib.rs) supporting **Ferrite Alloy**, **Plasma Flux**, and **Resonance Crystal** across all 3 races with asymmetric harvesting (**Vanguard `Scavenger Rig`** cargo shuttles, **Axiom `Fabricator Drone`** wireless `Siphon Pylon`s, **Xenovir `Spore Forager`** `Bloom Tendril`s with `Bio-Bloom` + `+40%` tending bonus), HQ 6-slot unit production queues, 3 global tech upgrades (`Weapons`, `Armor`, `Overdrive`), and AI macro expansion/production.
  - Upgraded `web-client` ([simBridge.ts](web-client/src/simBridge.ts), [renderer.ts](web-client/src/renderer.ts), [minimap.ts](web-client/src/minimap.ts), [input.ts](web-client/src/input.ts), [hud.ts](web-client/src/hud.ts), [style.css](web-client/src/style.css), [main.ts](web-client/src/main.ts)) with 3D resource clusters, faction Command HQs, Pylons/Tendrils, carried cargo visuals, dynamic sun shadow tracking, resource strip, and HQ Train & Upgrade panel; verified `12/12` Rust unit tests (`cargo test -p sim-core`), `sim_core.wasm` + `sim_abi.dll` builds, and `npm run build`.
  - Fixed `unreal-client/Scripts/setup_sector09.py` to purge stale `/Game/Levels/sector09` & existing level actors prior to re-import.

### Not Done Yet
- **UE 5.9 Sync for Expanded Map, PBR/Lightmapped `sector09.glb`, & New Unit GLBs:** Re-import the latest `sector09.glb` (`8.95 MB`), the 9 rigged combat units, and the 3 TRELLIS.2 harvesters into UE 5.9 (`setup_sector09.py` + `upgrade_sector09_aaa.py`), recompile the Unreal C++ module (`StarSimEditor`) to pick up the camera pitch and selection ring updates, and wire the `sim-abi` resource/building/economy C-ABI exports into `AStarSimManager`, `StarSimNative`, and `StarSimHUD` (browser `web-client` is ahead and runs standalone).
- **Harvester & Mite Rigging:** The 3 TRELLIS.2 harvesters (`vanguard_scavenger`, `axiom_fabricator`, `xenovir_forager`) and Sculta CAD `axiom_mite` are deployed as static high-detail GLBs; add skeletal rigs/animations (`Idle`, `Walk`, `Harvest`/`Attack`) for them if desired.
- **UE 5.9 Locomotion Polish:** Upgrade `AStarSimManager` from single-node `PlayAnimation` switches to a full `AnimBlueprint` / BlendSpace (smooth locomotion blending, speed-matched stride rate, upper-body recoil layering, and footstep dust/SFX).
- **Sector 09 AAA Environment & Niagara VFX:** Re-import the updated `sector09.glb` into UE 5.9 `/Game/Maps/Sector09` (`setup_sector09.py` + `upgrade_sector09_aaa.py`), swap procedural cliffs/decks for Quixel Megascans / Fab Nanite assets matching `assets/concept/sector09_keyart.jpg`, and author custom Niagara Systems assigned to `EventNiagaraEffects[1..9]` (tracers, muzzle flashes, railgun shockwaves, Bio-Bloom spore mist, EMP arcs, and relay core lightning).
- **UE 5.9 RTS HUD & Audio:** Build out full in-game Slate/UMG HUD (portraits, unit HP/shield bars, minimap, command card) and UE5 spatial combat/UI audio driven by `OnSimEventFired`.
- **Unity Client (`unity-client/`):** Still a C# P/Invoke scaffold; not yet compiled or wired with `sim_abi.dll` / skeletal animation playback.
