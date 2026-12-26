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

## 2. Factions, Unit Kinds (`0..18`), 3-Resource Economy & Showcase Level

### Three Original Futuristic Factions & Complete Unit Table (`60 Hz` Simulation)
> *Fire Rate = `60 / cooldown`, Base DPS = `Damage × Fire Rate`. High ground grants **`+1.25` range**.*

#### Vanguard Coalition (`0`, Humans)
| `UnitKind` | Unit Name | Role / Tier | HP / Shd | Armor | Damage | Cooldown (Fire Rate) | Base DPS | Range | Speed | Move | Cost (`A`/`F`/`R`) | Train | Asset Slug | Signature Ability / Role |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---|---|
| `10` | **Scavenger Rig** | Worker | 85 / 0 | 1 | 4 | 0.60s (1.67/s) | 6.7 | 1.8 | 3.15 | Ground | 50A | 3.0s | `vanguard_scavenger` | Shuttle mines `14A` / `12F` / `10R` per trip to HQ |
| `0` | **Ranger** | T1 Core | 52 / 0 | 0 | 6 | 0.43s (2.31/s) | 13.8 | 5.6 *(hitscan)* | 3.25 | Ground | 65A | 3.5s | `vanguard_ranger` | **Thruster Dash** (`6s` CD): 4.2u dash + `+45%` spd, `+35%` ROF (4s) |
| `1` | **Aegis Enforcer** | T2 Heavy | 155 / 0 | 2 | 11 | 0.70s (1.43/s) | 15.7 | 3.5 *(hitscan)* | 2.65 | Ground | 95A 45F | 5.0s | `vanguard_aegis` | **Lock Phalanx** (`10s` CD): `-45%` self dmg + `3.0u` `-28%` ally aura |
| `2` | **Valkyrie Walker** | T3 Elite | 190 / 0 | 1 | 32 *(pierce)* | 1.83s (0.55/s) | 17.5/tgt | 10.5 *(min 2.0)* | 2.25 | Ground | 140A 80F 55R | 7.0s | `vanguard_valkyrie` | **Overcharge Rail** (`8s` CD): instant weapon cooldown reset |
| `13` | **Vulcan Siege Strider** | T3 Siege | 175 / 0 | 2 | 28 *(1.8 splash)* | 1.60s (0.63/s) | 17.5 *(AoE)* | 13.2 *(min 3.2)* | 1.95 | Ground | 140A 80F 55R | 7.0s | `vanguard_vulcan` | **Anchor Barrage** (`9s` CD): spades lock, `+43%` ROF, `+0.6` splash (4s) |
| `14` | **Argus Faraday Strider** | T3 Support | 210 / 0 | 2 | 9 *(1.15 splash)* | 0.37s (2.73/s) | 24.5 *(AoE)* | 6.2 | 2.35 | Ground | 140A 80F 55R | 7.0s | `vanguard_argus` | **Faraday Overdrive** (`10s` CD): `3.4u` EMP buffer + Mesh-Link disrupt, `+39%` flak ROF (5s) |

#### The Axiom Collective (`1`, AI Robots)
*Passive: **Mesh-Link** cuts weapon cooldown by `6%` per nearby Axiom unit (up to `-30%`); shields regen after `4s` out of combat.*

| `UnitKind` | Unit Name | Role / Tier | HP / Shd | Armor | Damage | Cooldown (Fire Rate) | Base DPS | Range | Speed | Move | Cost (`A`/`F`/`R`) | Train | Asset Slug | Signature Ability / Role |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---|---|
| `11` | **Fabricator Drone** | Worker | 50 / 40 | 0 | 4 | 0.63s (1.58/s) | 6.3 | 2.5 | 3.55 | Hover | 50A | 3.0s | `axiom_fabricator` | Deploys wireless **Siphon Pylon** (`35A`; streams `+6A`/`+5F`/`+4R`/s) |
| `3` | **Vector Drone** | T1 Core | 45 / 45 | 0 | 7 *(+3 ≥3 links)* | 0.63s (1.58/s) | 11.1 | 6.0 | 3.65 | Hover | 65A | 3.5s | `axiom_vector` | **Overclock Sync** (`8s` CD): `+18` shield + 3s buff |
| `4` | **Tessera** | T2 Tech | 100 / 110 | 1 | 15 *(+4 Relay)* | 0.87s (1.15/s) | 17.3 | 6.5 *(8.5 Relay)* | 3.30 | Hover | 95A 45F | 5.0s | `axiom_tessera` | **Form Shift** (`3s` CD): Relay mode (`+2.0` rng, `+4` dmg, `+18%` ROF, `4.2u` shield aura) |
| `5` | **Nanite Weaver** | T3 Elite | 110 / 90 | 1 | 8 | 0.73s (1.36/s) | 10.9 *(+Mites)* | 6.2 | 2.70 | Hover | 140A 80F 55R | 7.0s | `axiom_weaver` | **EMP Pulse** (`9s` CD): `3.6u` `-65` shields & `3.5s` silence; auto-prints Mites (`3.5s`) |
| `15` | **Prism Obelisk** | T3 Anti-Armor | 100 / 115 | 1 | 22 *(0.95 splash)* | 1.07s (0.94/s) | 20.6 *(AoE)* | 9.6 | 2.55 | Hover | 140A 80F 55R | 7.0s | `axiom_obelisk` | **Refraction Beam** (`9s` CD): escalating focus, `+47%` ROF, `+0.55` splash, armor/carapace melt (4s) |
| `16` | **Sanctum Warden** | T3 Support | 155 / 145 | 2 | 12 *(0.70 splash)* | 0.87s (1.15/s) | 13.8 *(AoE)* | 6.8 | 2.40 | Hover | 140A 80F 55R | 7.0s | `axiom_warden` | **Harmonic Sanctuary** (`10s` CD): `3.6u` absorb `-30%` dmg, share shield charge (5s) |
| `6` | **Razor-Mite** | Fabricated | 22 / 10 | 0 | 5 | 0.47s (2.14/s) | 10.7 | 0.65 *(melee)* | 4.90 | Ground | Free *(Weaver)* | Auto | `axiom_mite` | Autonomous micro swarm drone (cap 24/team) |

#### The Xenovir (`2`, Deep-Space Aliens)
*Passive: **Bio-Bloom** pools give Xenovir `+22%` move speed & `+3 HP/s` regen while slowing enemies `-25%` (`4 DPS`).*

| `UnitKind` | Unit Name | Role / Tier | HP / Shd | Armor | Damage | Cooldown (Fire Rate) | Base DPS | Range | Speed | Move | Cost (`A`/`F`/`R`) | Train | Asset Slug | Signature Ability / Role |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---|---|
| `12` | **Spore Forager** | Worker | 75 / 0 | 0 | 5 | 0.53s (1.88/s) | 9.4 | 1.5 | 3.75 | Ground | 50A | 3.0s | `xenovir_forager` | Roots **Bloom Tendril** (`25A`; `Bio-Bloom` + `+5A`/`+4F`/`+4R`/s, or `+7`/`+6`/`+6` tended) |
| `7` | **Nyx Lasher** | T1 Core | 62 / 0 | 0 | 9 | 0.53s (1.88/s) | 16.9 | 1.9 *(melee)* | 4.10 | Ground | 65A | 3.5s | `xenovir_nyx` | **Shadow Pounce** (`6s` CD): leaps up to `7.5u` over cliffs & obstacles |
| `8` | **Vesper Slinger** | T2 Artillery | 78 / 0 | 0 | 16 *(1.5u splash)* | 1.07s (0.94/s) | 15.0 *(AoE)* | 7.4 | 3.15 | Hover | 95A 45F | 5.0s | `xenovir_vesper` | **Spore Surge** (`8s` CD): `3.4u` `Bio-Bloom` pool up to `9u`; attacks seed `2.4u` pools |
| `9` | **Maw Leviathan** | T3 Elite | 285 / 0 | 2 | 24 | 0.93s (1.07/s) | 25.7 | 1.6 *(melee)* | 2.80 | Ground | 140A 80F 55R | 7.0s | `xenovir_maw` | **Bio-Nova** (`9s` CD): `3.8u` radial `36` dmg shockwave + `Bio-Bloom` pool |
| `17` | **Veil Cantor** | T3 Support | 175 / 0 | 1 | 11 *(0.85 splash)* | 0.80s (1.25/s) | 13.8 *(AoE)* | 6.4 | 2.45 | Ground | 140A 80F 55R | 7.0s | `xenovir_cantor` | **Choir Resonance** (`10s` CD): `3.6u` restorative BioBloom, `+14` HP burst + extra regen, Mesh-Link disrupt (5s) |
| `18` | **Umbra Bombard** | T3 Siege | 185 / 0 | 2 | 27 *(1.85 splash)* | 1.60s (0.63/s) | 16.9 *(AoE)* | 12.6 *(min 3.0)* | 1.90 | Ground | 140A 80F 55R | 7.0s | `xenovir_bombard` | **Cauterize Volley** (`9s` CD): brace legs, `+47%` ROF, `+0.55` splash, armor/shield melt, larger BioBloom (4s) |

### 3-Resource Asymmetric Economy & Structures
- **Resources Used by All 3 Races:**
  - **Ferrite Alloy (`Alloy`)** — base matter for all workers, T1/T2/T3 units, structures, and upgrades. Normalized GLB: `resource_ferrite_alloy`.
  - **Plasma Flux (`Flux`)** — high-energy vent fuel for T2/T3 units and upgrades. Normalized GLB: `resource_plasma_flux`.
  - **Resonance Crystal (`Resonance`)** — contested Relay shards for T3 elites and all global tech upgrades. Normalized GLB: `resource_resonance_crystal`.
  - Normalized resource GLBs are grounded at `Y=0`, centered on X/Z, and scale by `resource.radius` (extent `2.0`). Web client adds subtle plasma vapor over Flux vents.
- **Structures:** **Command HQ** (`1800 HP`, Axiom `+500 Shield`, 6-slot production queue; trains faction harvesters), **Vanguard Drop Armory** (`1100 HP`, T1 Ranger + T2 Aegis), **Vanguard Strider Gantry** (`1300 HP`, T3 Valkyrie + Vulcan + Argus), **Axiom Chassis Compiler** (`1100 HP / 280 Shd`, T1 Vector Drone + T2 Tessera + T3 Prism Obelisk), **Axiom Singularity Forge** (`1300 HP / 320 Shd`, T3 Nanite Weaver + Sanctum Warden), **Xenovir Chitin Gestation Polyp** (`1100 HP`, T1 Nyx Lasher + T2 Vesper Slinger), **Xenovir Abyssal Chrysalis Pit** (`1300 HP`, T3 Maw Leviathan + Veil Cantor + Umbra Bombard), **Axiom Siphon Pylon** (`220 HP / 140 Shd`, `35A`), **Xenovir Bloom Tendril** (`280 HP`, `25A`, passive regen + `5.5u` Bio-Bloom). Normalized building GLBs (Vanguard `vanguard_hq_ares_lander` / `vanguard_t12_drop_armory` / `vanguard_t3_strider_gantry`; Axiom `axiom_hq_consensus_spire` / `axiom_t12_chassis_compiler` / `axiom_t3_singularity_forge`; Xenovir `xenovir_hq_brood_ark` / `xenovir_t12_gestation_polyp` / `xenovir_t3_chrysalis_pit`) are grounded at `Y=0`, face `+X`, and scale by `building.radius` (extent `2.0`). If a T1/T2 or T3 production building is destroyed, training falls back to Command HQ.
- **HQ Global Tech Upgrades (Lv 1–3, Cost `70A 45F 35R` × level):** **Weapons** (`+15%` DMG/lvl), **Armor** (`+1` flat armor/lvl), **Overdrive** (`+10%` speed & `-15%` ability CD/lvl).

### Showcase Level: `Sector 09 — Orbital Relay Basin` (`120 × 84` 1:1 Concept Layout)
- Exact match to [sector09_keyart.jpg](assets/concept/sector09_keyart.jpg) in `crates/sim-core/src/terrain.rs` (`oct_dist`, `diag_u`, `diag_v`):
  - **Central Sunken Octagonal Relay Platform** (`oct_dist ≤ 20.0`, `z = 0.0`) surrounded **360°** by a deep misty volcanic chasm (`z = -9.5`), housing the Fractured Relay Core (`r = 4.4`) and **4 contested high-yield Resonance Crystal spires** at `(±11, 0)` and `(0, ±11)`.
  - **4 Diagonal 45° Armored Steel-Grate Bridges** (`diag_u ∈ [20, 32]`, `|diag_v| ≤ 4.2`, slope `0.0..3.2`) spanning the chasm with raised transverse ribs, under-bridge X-trusses, and 16 warm amber bollards.
  - **West & East C-Shaped Twin-Bastion Fortified Plateaus** (`oct_dist ≥ 32.0`, `|x| ∈ [20.0, 56.5]`, `|y| ≤ 36.5`, `z = 3.2`) wrapped in heavy buttressed retaining walls & warm amber lamps, with Command HQs at `(±46, 0)`, weathered aerospace concrete octagonal landing pads, hangars, twin gantry cranes, and **4 bastion expansion pads** around `(±36, ±24)` (**26 total resource nodes** map-wide).
  - **Sheer NW/NE Terraced Basalt Mesas** (`z = 17.5`) crowned with orbital radar dish complexes and comms towers framing the northern canyon pass.
- UE5 coordinate mapping (`AStarSimManager::SimUnitsToCm = 100.0f`): `1` simulation unit = `100 cm` (`1 meter`). Blender exports (`export_yup=True` from `(x_sim, -y_sim, z)`) map `1:1` to UE5 centimeters (`±6000 cm × ±4200 cm`).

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
  - `Content/Levels/`, `Content/Models/`, & `Content/Textures/Sector09/` — Imported UE5 `.uasset` Static/Skeletal meshes, animations, 2K photogrammetry PBR textures (`*_albedo`, `*_normal_dx`, `*_roughness`, `*_disp`), `sector09_skybox.png`, and `.glb` sources
  - `Scripts/setup_sector09.py` — Automated UE5 Python asset importer & level assembler (includes clean reset of stale `/Game/Levels/sector09` & existing level actors)
  - `Scripts/upgrade_sector09_aaa.py` — UE 5.9 AAA Master PBR material, Nanite, `SkeletalMesh`/`AnimSequence` importer, and `Sector09` re-wiring script
- `web-client/` — TypeScript + Three.js + Vite playable browser client (`src/main.ts`, `renderer.ts` with `THREE.AnimationMixer` + `SkeletonUtils.clone` + offline PBR/splat/Cycles lightmaps + ringed-planet skybox + 3D Resource Nodes & Buildings, `simBridge.ts`, `input.ts`, `hud.ts`, `minimap.ts`, `audio.ts`), plus `public/assets/textures/sector09/` (28 PBR, splat, macro, skybox, and Cycles-baked AO/lightmap PNGs)
- `unity-client/` — Unity C# P/Invoke scaffold (`Assets/Scripts/StarSimNative.cs`, `StarSimRunner.cs`, `Assets/Models/`, `Assets/Levels/`)
- `assets/`
  - `blender/` — `generate_sector09.py`, `generate_sector09_textures.py`, `build_env_assets.py`, `normalize_env_props.py`, `generate_characters.py`, `generate_harvesters.py`, `bake_for_ue5.py`, `normalize_highpoly.py`, `rig_valkyrie_mech.py`, `rig_ranger.py`, `rig_aegis.py`, `rig_non_vanguard.py`
  - `sculta/` — Sculta CAD scripts (`axiom_mite.sculta`, `vanguard_valkyrie.sculta`)
  - `concept/` — [ART_BIBLE.md](assets/concept/ART_BIBLE.md), AAA concept sheets (`sector09_keyart.jpg`, `vanguard_lineup.jpg`, `axiom_lineup.jpg`, `xenovir_lineup.jpg`, `vanguard_buildings_lineup.jpg`, `axiom_buildings_lineup.jpg`, `xenovir_buildings_lineup.jpg`, `resources_lineup.jpg`), `buildings/` ([BUILDINGS.md](assets/concept/buildings/BUILDINGS.md) + 9 isolated faction building/organism plates), `resources/` (3 isolated resource node plates: Alloy/Flux/Resonance), `portraits/`, `env/` (5 isolated hero environment concept plates), and all 12 isolated unit reference PNGs in `assets/concept/units/` (9 combat + 3 harvesters)
  - `levels/` & `models/` — Master `.glb` exports (`sector09.glb`, 9 rigged combat units, 3 TRELLIS.2 harvesters, `axiom_mite.glb`, normalized Vanguard/Axiom/Xenovir HQ + T1/T2 + T3 building GLBs, normalized resource nodes `resource_ferrite_alloy` / `resource_plasma_flux` / `resource_resonance_crystal`), `assets/models/env/` (6 hero environment GLBs), and `assets/models/highpoly/` TRELLIS.2 raw drops
- `scripts/` — `build-wasm.ps1`, `import-highpoly.ps1`, `generate_units_hf.py`, `generate_env_hf.py`, `fetch_sector09_pbr.py`, `fetch_polyhaven_models.py`, `clean_concept_units.py`

---

## 4. Building & Running on a Fresh Clone

> Note: `unreal-client/Binaries/`, `unreal-client/Intermediate/`, `unreal-client/Saved/`, `target/`, `node_modules/`, `assets/textures/raw_pbr/`, `assets/models/env/photogrammetry/`, and duplicate env-prop copies (`web-client/public/assets/models/env/`, `unreal-client/Content/Models/Env/`) are excluded by `.gitignore`. Generate or re-fetch them via `scripts/fetch_sector09_pbr.py`, `scripts/fetch_polyhaven_models.py`, and the build steps below.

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
- **1:1 Concept Layout Rebuild (`120 × 84` Sunken Octagon, 4 Diagonal Bridges & Twin Fortified Bastions):**
  - Rebuilt `crates/sim-core/src/types.rs`, `terrain.rs`, `scenarios.rs`, and `lib.rs` to match [sector09_keyart.jpg](assets/concept/sector09_keyart.jpg): central sunken octagon (`oct_dist ≤ 20`, `z = 0.0`), 360° volcanic chasm (`z = -9.5`), **4 diagonal 45° armored bridges** (`diag_u ∈ [20, 32]`, `|diag_v| ≤ 4.2`), West & East C-shaped fortified twin bastions (`|x| ∈ [20, 56.5]`, `|y| ≤ 36.5`, `z = 3.2`), HQs at `(±46, 0)`, and 26 resource nodes (`12/12` `sim-core` tests passing, `sim_core.wasm` + `sim_abi.dll` rebuilt & deployed).
  - Replaced brick-paver `plateau_plate` with weathered poured aerospace concrete (`concrete_floor_worn_001`), regenerated concept-matched `sector09_splat.png` & `sector09_macro.png` (large octagonal helipads, expansion joints, diagonal hazard chevrons, canyon tire tracks), upgraded `env_relay_core.glb` with 18 fractured obsidian shards, and rebuilt `generate_sector09.py` (`sector09.glb`, `29.34 MB`) with multi-tiered buttressed retaining walls, dense warm amber bollard lamps, 4 diagonal ribbed steel-grate bridges, twin gantry cranes, corner hangars, overlapping 3D photogrammetry basalt cliffs, and towering `17.5` north radar mesas.
  - Upgraded `web-client/src/minimap.ts`, `renderer.ts` (including `Cam [Z]` key-art hero framing view, hollow wispy chasm mist strictly below `y = 0`, crisp pinpoint amber lantern halos, multi-layered cyan plasma flare, anti-overexposure bloom threshold `1.08`), `input.ts`, and `main.ts`; `sector09.glb` (`33.75 MB`) exported cleanly across all clients. *(User chose to run live-browser visual verification directly and deferred UE 5.9 re-sync until needed.)*
- **Sector 09 90% Concept Micro-Detail Overhaul & Critical `bake_ao_pass` Fix:**
  - Upgraded [fetch_sector09_pbr.py](scripts/fetch_sector09_pbr.py) to generate **hybrid steel-bar grating `ramp_grate`** (transverse bars, runners, bevel highlights, dark slots, height-derived normal map), lifted warm brown-taupe `volcanic_dirt`, balanced concrete midtones, and **4K (`4096×4096`) `sector09_macro.png`** (beveled octagonal landing pads with corner brackets/hatches, floor drain grates, black-backed yellow hazard chevrons at all 8 bridge abutments, expansion seams, curved tire tracks, warm perimeter dust drift & wall AO grime).
  - Upgraded `build_relay_core()` in [build_env_assets.py](assets/blender/build_env_assets.py) (`env_relay_core.glb`, `720 KB`): sculpted open plasma cavity at `z = 4.6`, 8 cyan vertical vent grilles, 4 hydraulic claws with cyan conduit veins, 2 towering curved jagged obsidian wings with inner cyan fracture veins, and 16 separated floating obsidian shards rising to `z = 10.5`.
  - Overhauled [generate_sector09.py](assets/blender/generate_sector09.py) with true beveled trapezoidal pie-wedge octagon deck slabs (`add_oct_wedge`), twin-rail cyan conduits + perimeter chasm vents + south service stairway + 34 jagged lightning arcs, 4 bridges with 20 ribs + central divider spine + 24 amber sconces, multi-tiered buttressed retaining walls with louver bays + double guardrails + corner pillboxes, 45° chamfered bastion corners, fuel silos/pipes/HVAC/exhaust stacks/containers/barriers (cleared off ramps)/drums/reels/comms poles, 52+ overlapping photogrammetry cliffs (raised North chasm wall + inner bastion seawall rock shelves), warm-amber cliff-base tunnel alcoves, and unblocked NW/NE radar dish complexes with control bunkers & 2 lattice towers per mesa.
  - **Fixed critical multi-material bug in `bake_ao_pass()`:** `o.data.materials.clear()` previously wiped every polygon's `material_index` to `0` (flattening terrain, twin-rail cyan conduits, amber bollards, chasm vents, and bridge steel/trim to material slot `0` during full bakes). Saving & restoring polygon `material_index` restored all multi-material primitives (`OctSkirt_0`: `6`, `BastionInner`: `4`, `DiagRib`: `4`, `CliffAlcoveFrame`: `4`, `Sector09_TerrainMesh`: `4`) in both the 2K Cycles lightmaps and exported `sector09.glb` (`33.75 MB`).
  - Polished [renderer.ts](web-client/src/renderer.ts): tightened `UnrealBloomPass` (`threshold = 1.15`, `strength = 0.26`, `radius = 0.40`), balanced gunmetal-slate `BasinDeck` (`0xb4beca`, `lightMapIntensity = 1.55`), deepened `GlowCyan` (`1.25`) & `RelayArc` (`1.85`), hid hard-edged `RelayCore_Orb` in favor of a soft feathered additive plasma burst (`scale = 4.8`) + tapered wispy cyan ribbons, localized `relayLight` (`intensity = 7.5`, `distance = 28`), recomputed smooth normals on `RelayCore`, slimmed glowing cyan rail trims and reduced baked `CoreCyanMain`/`CoreCyanLow`/`ConduitGlowPt` energies in [generate_sector09.py](assets/blender/generate_sector09.py) (re-baked 2K lightmaps + lifted North chasm cliffs), kept crisp pinpoint ivory-amber lantern sprites (`0.66–0.74`), constrained chasm mist strictly inside the chasm ring (`r ∈ [21.2, 30.8]`, `y < 0`), and widened `Cam [Z]` framing (`camDist = 86`, `camPitch = 29°`, `camTarget = (0, 3.2, -3.0)`). Verified `cargo test -p sim-core` (`12/12`), `npm --prefix web-client run build` (`0` errors), and live zoomed-out `Cam [Z]` browser render (`0` console errors, `50/50` HTTP `200`/`304`).
- **Faction Building & Resource Concept Art + Art Bible (`ART_BIBLE.md`, `BUILDINGS.md`):**
  - Added [ART_BIBLE.md](assets/concept/ART_BIBLE.md) (visual pillars, faction materials/palettes, resource color-coding & silhouette rules, directory index) and [BUILDINGS.md](assets/concept/buildings/BUILDINGS.md) (full lore rationale, visual breakdown, and RTS spawn/exit readability for all 9 faction structures/organisms).
  - Generated and saved 9 isolated 3/4 isometric building/organism plates in `assets/concept/buildings/`, 3 resource node plates (`Ferrite Alloy`, `Plasma Flux`, `Resonance Crystal`) in `assets/concept/resources/`, and 4 seamless `2700×1020` studio lineup sheets (`vanguard_buildings_lineup.jpg`, `axiom_buildings_lineup.jpg`, `xenovir_buildings_lineup.jpg`, `resources_lineup.jpg`).
- **UE 5.9 Photogrammetry PBR Sync, Nanite, & HDR Combat VFX:**
  - Upgraded `unreal-client/Scripts/setup_sector09.py` (all 13 unit kinds `0..12`, `160 × 120` twilight/cyan/amber light coordinates) and `unreal-client/Scripts/upgrade_sector09_aaa.py` to import all 7 real 2K Poly Haven photogrammetry PBR sets (`*_albedo.png`, `*_normal_dx.png`, `*_roughness.png`) into `TextureSample` Master Materials (`M_Sector09_BasaltCliff`, `M_Sector09_VolcanicDirt`, `M_Sector09_PlateauPlate`, `M_Sector09_BasinDeck`, `M_Sector09_RampGrate`, `M_Sector09_StructConcrete`, `M_Sector09_StructSteel`), while keeping `M_Sector09_ObsidianArmor`, `M_Sector09_RelayCore`, `M_Sector09_HazardAmber`, `M_VFX_Emissive`, and Vanguard weathered unit shaders.
  - Enabled Nanite across Sector 09 static meshes and new photogrammetry Master Materials, preserved imported `HeroEnv_` baked PBR materials on the 3D cliff/boulder scans, enabled Volumetric Fog, tuned `PostProcessVolume` bloom/vignette/AO, re-imported `sector09.glb` (`25.0 MB`), and re-wired `StarSimManager` (`9` rigged SkeletalMesh combat units with `idle=9, walk=9, attack=9`, plus `4` static meshes: `axiom_mite` + 3 harvesters).
  - Re-ran both headless UE 5.9 scripts cleanly (`=== Saved /Game/Maps/Sector09.umap successfully! ===` and `=== StarSim Sector 09 AAA Upgrade Complete! ===`).
- **Skeletal Animation Pipeline (UE 5.9 + Three.js):**
  - `AStarSimManager` now supports `UnitSkeletalMeshes`, `UnitIdleAnims`, `UnitWalkAnims`, and `UnitAttackAnims` with `USkeletalMeshComponent` playback driven by `AnimState`.
  - `web-client/src/renderer.ts` now clones skinned meshes via `SkeletonUtils.clone` and drives `THREE.AnimationMixer` with `0.14s` crossfades across `Idle`, `Walk`, and `Attack` (disabling the fake placeholder bounce for rigged units).
- **Sector 09 Key-Art Photogrammetry & Hero Asset Overhaul (`fetch_sector09_pbr.py` + `fetch_polyhaven_models.py` + `build_env_assets.py` + `generate_sector09.py` + `web-client/src/renderer.ts`):**
  - Added [fetch_sector09_pbr.py](scripts/fetch_sector09_pbr.py) to fetch and color-grade **7 real CC0 2K Poly Haven photogrammetry PBR scans** (`rock_face_03`, `gravel_embedded_concrete`, `concrete_tiles_02`, `concrete_floor_02`, `metal_plate`, `concrete_wall_008`, `rusty_metal_02`) into `web-client/public/assets/textures/sector09/` (OpenGL normals) and `unreal-client/Content/Textures/Sector09/` (DirectX normals + displacement), plus 2048×2048 world-space `sector09_splat.png` and `sector09_macro.png` (organic dirt-to-concrete blends, weathered octagonal helipads, curved tire tracks, hazard chevrons, chasm darkening).
  - Generated a 2048×1024 twilight ringed-planet equirectangular skybox (`sector09_skybox.png`) and 5 isolated hero environment concept plates in `assets/concept/env/`.
  - Added [fetch_polyhaven_models.py](scripts/fetch_polyhaven_models.py) and [build_env_assets.py](assets/blender/build_env_assets.py) (note: HuggingFace ZeroGPU Spaces rejected anonymous `generate_env_hf.py` requests without `HF_TOKEN`), downloading and volcanic-basalt color-grading **3 real CC0 3D photogrammetry cliff/boulder scans** (`coastal_cliff_01` 461K→14K polys, `coastal_cliff_02` 943K→14K polys, `boulder_01` 66K→26K polys) alongside beveled hard-surface hero assemblies (`env_relay_core.glb`, `env_hangar_bunker.glb`, `env_radar_dish.glb`) exported with shared `HeroEnv_` datablocks.
  - Upgraded [generate_sector09.py](assets/blender/generate_sector09.py) with a deeper `-7.6` gorge beneath the 4 elevated armored bridges, `-3.8` recessed cliff clefts, `13.8` terraced north mesas, linked `HeroEnv_` instances (raised northern basalt cliff faces), temporary 2K PBR texture wiring for accurate Cycles bounce-light baking (2048×2048 AO/lightmaps), and a `STARSIM_SKIP_BAKE=1` fast re-export flag; exported `sector09.glb` (`25.0 MB`) across `assets/levels/`, `web-client`, `unreal-client`, and `unity-client`.
  - Upgraded [renderer.ts](web-client/src/renderer.ts) with the real ringed-planet skybox, height-biased `sector09_splat.png` + `sector09_macro.png` terrain shader via `onBeforeCompile`, `uv1`/lightmap guard for non-lightmapped hero assemblies, preserved `HeroEnv_` photogrammetry PBR textures, billowing gorge mist planes beneath all 4 bridges, feathered vertical plasma spire (`CanvasTexture` gradient), boosted neon-cyan radial conduits (`emissiveIntensity = 3.2`), and balanced ACES twilight bloom/contrast; verified visually in-browser (`0` console errors, `50/50` HTTP `200`) and `npm run build`.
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
- **UE 5.9 C++ Economy & HUD Wiring:** Assets, photogrammetry Master Materials, `sector09.glb` (`25.0 MB`), and all 13 units are now imported and wired in `/Game/Maps/Sector09.umap`; still remaining in C++: recompile `StarSimEditor` to pick up the camera pitch and selection ring updates, and wire the `sim-abi` resource/building/economy C-ABI exports into `AStarSimManager`, `StarSimNative`, and `StarSimHUD` (browser `web-client` runs the full economy standalone).
- **Harvester & Mite Rigging:** The 3 TRELLIS.2 harvesters (`vanguard_scavenger`, `axiom_fabricator`, `xenovir_forager`) and Sculta CAD `axiom_mite` are deployed as static high-detail GLBs; add skeletal rigs/animations (`Idle`, `Walk`, `Harvest`/`Attack`) for them if desired.
- **UE 5.9 Locomotion Polish:** Upgrade `AStarSimManager` from single-node `PlayAnimation` switches to a full `AnimBlueprint` / BlendSpace (smooth locomotion blending, speed-matched stride rate, upper-body recoil layering, and footstep dust/SFX).
- **Sector 09 AAA Environment & Niagara VFX:** Re-sync the latest `33.75 MB` multi-material `sector09.glb` & 4K macro/2K PBR textures into UE 5.9 `/Game/Maps/Sector09` (`setup_sector09.py` + `upgrade_sector09_aaa.py`) when ready *(deferred by user during web-client visual polish)*, swap procedural cliffs/decks for Quixel Megascans / Fab Nanite assets matching `assets/concept/sector09_keyart.jpg`, and author custom Niagara Systems assigned to `EventNiagaraEffects[1..9]` (tracers, muzzle flashes, railgun shockwaves, Bio-Bloom spore mist, EMP arcs, and relay core lightning).
- **UE 5.9 RTS HUD & Audio:** Build out full in-game Slate/UMG HUD (portraits, unit HP/shield bars, minimap, command card) and UE5 spatial combat/UI audio driven by `OnSimEventFired`.
- **Unity Client (`unity-client/`):** Still a C# P/Invoke scaffold; not yet compiled or wired with `sim_abi.dll` / skeletal animation playback.
