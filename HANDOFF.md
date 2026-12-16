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

## 2. Factions, Unit Kinds (`0..9`), & Showcase Level

### Three Original Futuristic Factions
| `UnitKind` | Faction | Unit Name | Asset Slug | Signature Mechanic / Ability (`E`) |
|---:|---|---|---|---|
| `0` | **Vanguard Coalition** (`0`, Humans) | Ranger | `vanguard_ranger` | **Thruster Dash** burst reposition |
| `1` | Vanguard Coalition | Aegis | `vanguard_aegis` | **Lock Phalanx** defensive aura |
| `2` | Vanguard Coalition | Valkyrie | `vanguard_valkyrie` | **Piercing Line Rail Beam** |
| `3` | **The Axiom Collective** (`1`, AI Robots) | Vector Drone | `axiom_vector` | **Overclock Sync** (`MeshLink` neighbor synergy) |
| `4` | The Axiom Collective | Tessera | `axiom_tessera` | **Form Shift** (Skirmish ↔ Relay mode) |
| `5` | The Axiom Collective | Nanite Weaver | `axiom_weaver` | Auto-fabricates **Razor-Mites** + **EMP Pulse** |
| `6` | The Axiom Collective | Razor-Mite | `axiom_mite` | Autonomous micro swarm drone (`MeshLink`) |
| `7` | **The Xenovir** (`2`, Deep-Space Aliens) | Nyx Lasher | `xenovir_nyx` | **Shadow Pounce** (leaps over cliffs into `BioBloom`) |
| `8` | The Xenovir | Vesper Slinger | `xenovir_vesper` | **Spore Surge** ranged bio-volley |
| `9` | The Xenovir | Maw Leviathan | `xenovir_maw` | **Bio-Nova** area burst (`BioBloom` pools) |

### Showcase Level: `Sector 09 — Orbital Relay Basin`
- 2.5D heightmap in `crates/sim-core/src/terrain.rs` featuring West/East high-ground plateaus (`+2.4` sim height), 4 armored ramps, impassable cliffs, and a **`+1.25` high-ground range advantage**.
- UE5 coordinate mapping (`AStarSimManager::SimUnitsToCm = 100.0f`): `1` simulation unit = `100 cm` (`1 meter`). Blender exports (`export_yup=True` from `(x_sim, -y_sim, z)`) import cleanly into UE5 at `(±3600 cm, ±2800 cm, 0..240 cm)`.

---

## 3. Repository Layout

- `STORY.md` — World Bible & narrative design for Vanguard, Axiom, and Xenovir
- `crates/sim-core/src/` — `lib.rs`, `fixed.rs`, `types.rs`, `terrain.rs`, `spatial.rs`, `steering.rs`, `combat.rs`, `scenarios.rs`
- `crates/sim-abi/src/lib.rs` — Flat C-ABI (`sim_init`, `sim_step`, `sim_cmd_*`, `sim_get_units_ptr`, etc.)
- `unreal-client/` — Unreal Engine 5.9 project (`StarSim.uproject`)
  - `Source/StarSim/Public/` & `Private/` — `StarSimManager` (with HDR 3D/Niagara VFX + `USkeletalMeshComponent` animation playback), `StarSimNative`, `StarSimPlayerController`, `StarSimCameraPawn`, `StarSimGameMode`, `StarSimHUD`
  - `Config/DefaultEngine.ini` — DX12 / SM6, Lumen software RT, Nanite, VSM, startup map `/Game/Maps/Sector09`
  - `Content/Maps/Sector09.umap` — Assembled playable map with twilight Lumen lighting, Volumetric Fog, Nanite meshes, Master PBR materials, and wired `StarSimManager`
  - `Content/Materials/` — Procedural UE 5.9 Master PBR & VFX materials (`M_Sector09_*`, `M_Unit_Van*`, `M_VFX_Emissive`)
  - `Content/Levels/` & `Content/Models/` — Imported UE5 `.uasset` Static/Skeletal meshes, animations, textures, and `.glb` sources
  - `Scripts/setup_sector09.py` — Automated UE5 Python asset importer & level assembler
  - `Scripts/upgrade_sector09_aaa.py` — UE 5.9 AAA Master PBR material, Nanite, `SkeletalMesh`/`AnimSequence` importer, and `Sector09` re-wiring script
- `web-client/` — TypeScript + Three.js + Vite playable browser client (`src/main.ts`, `renderer.ts` with `THREE.AnimationMixer` + `SkeletonUtils.clone`, `simBridge.ts`, `input.ts`, `hud.ts`, `minimap.ts`, `audio.ts`)
- `unity-client/` — Unity C# P/Invoke scaffold (`Assets/Scripts/StarSimNative.cs`, `StarSimRunner.cs`, `Assets/Models/`, `Assets/Levels/`)
- `assets/`
  - `blender/` — `generate_sector09.py`, `generate_characters.py`, `bake_for_ue5.py`, `normalize_highpoly.py`, `rig_valkyrie_mech.py`
  - `sculta/` — Sculta CAD scripts (`axiom_mite.sculta`, `vanguard_valkyrie.sculta`)
  - `concept/` — AAA concept sheets (`sector09_keyart.jpg`, `vanguard_lineup.jpg`, `axiom_lineup.jpg`, `xenovir_lineup.jpg`) and 9 cropped unit reference PNGs in `assets/concept/units/`
  - `levels/` & `models/` — Master `.glb` exports + `assets/models/highpoly/` raw source `.glb` drops
- `scripts/` — `build-wasm.ps1`, `import-highpoly.ps1`, `generate_units_hf.py`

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

## 5. Play-In-Editor (PIE) Controls

Click **Play (`Alt + P`)** in Unreal Editor (`AStarSimPlayerController`):
- **Left-drag**: Box select (`Shift` to add) | **`Q`**: Select all friendly units
- **Right-click**: Move or focus-fire target | **`A` + Left-click**: Attack-Move
- **`E`**: Race signature ability | **`S` / `H`**: Stop / Hold position
- **`Z`**: Toggle showcase close-up camera
- **Arrow keys / Middle-mouse drag**: Pan camera | **Mouse wheel**: Zoom
- **`1` / `2` / `3`**: Switch Your Race (Vanguard / Axiom / Xenovir)
- **`F1` / `F2` / `F3`**: Switch Enemy Race
- **`Space`**: Restart matchup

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
  - Installed Rust (`1.100.1`, `stable-x86_64-pc-windows-msvc` + `wasm32-unknown-unknown`), passed `6/6` `sim-core` unit tests, built release `sim_abi.dll`, and deployed to `unreal-client/Binaries/Win64/`.
  - Installed `web-client` npm packages, verified `npm run build` (`tsc && vite build`), and verified live Three.js preview in-browser (`200 OK` across all assets, zero console errors).
  - Compiled `StarSimEditor` (`Win64 Development`) in UE 5.9 and verified Play-In-Editor launch on `/Game/Maps/Sector09`.
- **UE 5.9 AAA Materials, Nanite, & HDR Combat VFX:**
  - Built 10 procedural Master PBR & VFX Materials under `/Game/Materials/` via [upgrade_sector09_aaa.py](unreal-client/Scripts/upgrade_sector09_aaa.py): `M_Sector09_BasaltCliff`, `M_Sector09_ArmoredDeck`, `M_Sector09_ObsidianArmor`, `M_Sector09_RelayCore`, `M_Sector09_HazardAmber`, `M_VFX_Emissive`, `M_Unit_VanCeramic`, `M_Unit_VanSteel`, `M_Unit_VanCobalt`, and `M_Unit_VanVisor`.
  - Enabled Nanite across Sector 09 static meshes (`136/136`) and unit models, enabled Volumetric Fog, and tuned `PostProcessVolume` bloom/vignette/AO.
  - Upgraded `AStarSimManager` ([StarSimManager.h](unreal-client/Source/StarSim/Public/StarSimManager.h) / [StarSimManager.cpp](unreal-client/Source/StarSim/Private/StarSimManager.cpp)) to replace programmer `DrawDebug*` lines/spheres with pooled HDR glowing 3D tracer beams, piercing rail beams, expanding Splash/EMP/Bio-Nova shockwave discs, death burst point lights, glowing projectiles, ground zone discs, Axiom Mesh-Link neural tethers, and `EventNiagaraEffects` hooks.
- **Skeletal Animation Pipeline (UE 5.9 + Three.js):**
  - `AStarSimManager` now supports `UnitSkeletalMeshes`, `UnitIdleAnims`, `UnitWalkAnims`, and `UnitAttackAnims` with `USkeletalMeshComponent` playback driven by `AnimState`.
  - `web-client/src/renderer.ts` now clones skinned meshes via `SkeletonUtils.clone` and drives `THREE.AnimationMixer` with `0.14s` crossfades across `Idle`, `Walk`, and `Attack` (disabling the fake placeholder bounce for rigged units).
- **Sector 09 Mockup-Faithful Industrial Overhaul (`generate_sector09.py` + `web-client/src/renderer.ts`):**
  - Overhauled [generate_sector09.py](assets/blender/generate_sector09.py) to match [sector09_keyart.jpg](assets/concept/sector09_keyart.jpg) while preserving `sim-core` heightmap/spawn geometry: removed bright starting-pad rings (`PadRing_*`) and neon ramp strips (`RampGuide_*`), replaced them with matte octagonal/square landing-pad stencils (`PadStencil`) and small warm tungsten corner/parapet bulbs (`GlowAmber`), added fortified cliff-edge concrete parapet walls + buttress piers, ribbed armored hangars with dark blast doors, 4 open-lattice truss gantry cranes, open ramp guardrails, octagonal basin curbs, 8 recessed floor conduits with steel cross-bridges, craggy Relay Core monoliths + `RelayCore_Arcs` lightning bolts, triplanar box UVs, and terraced NW/NE mesas with parabolic radar dishes and lattice comms towers.
  - Re-exported `sector09.glb` (`5.2 MB`) via Blender 5.2 and deployed to `web-client`, `unreal-client`, and `unity-client`; updated `mat_lookup` in [upgrade_sector09_aaa.py](unreal-client/Scripts/upgrade_sector09_aaa.py) for `DirtGround`, `StructConcrete`, `PadStencil`, and `RelayArc`.
  - Upgraded [renderer.ts](web-client/src/renderer.ts) with a twilight PMREM environment, planetary-ring sky dome (`setupSkyDome`), multi-octave fBm surface PBR textures (fixing `mat.color * mat.map` double-darkening), twilight + warm ramp/parapet point lighting, 3-layer basin chasm mist, animated `RelayCore_Arcs`, and restrained bloom; verified `npm run build` and live browser preview (`200 OK` across all 33 requests, zero console errors).
- **Upgraded Unit Assets & Asset Pipeline Fixes:**
  - **`vanguard_valkyrie` (UnitKind `2`):** Re-cropped full-frame `800×800` reference PNG in `assets/concept/units/vanguard_valkyrie.png` (fixing the cut-off front railgun), imported a `236k`-vertex **TRELLIS.2** PBR `.glb`, aligned `+90°` to `+X` forward, rigged & animated in Blender 5.2 via `assets/blender/rig_valkyrie_mech.py` (`51,511` polys, 2K PNG PBR maps, 12-bone mech skeleton keeping cockpit & shoulder railguns rigid, baked `Idle`/`Walk`/`Attack`), and deployed to UE 5.9 (`SkeletalMesh` + 3 `AnimSequence`s), `web-client`, and `unity-client`.
  - **`axiom_mite` (UnitKind `6`):** Authored a watertight 11-part hard-surface CAD model in Sculta (`assets/sculta/axiom_mite.sculta`), unified & normalized via Blender 5.2, and deployed to UE 5.9 & `web-client`.
  - Fixed `assets/blender/normalize_highpoly.py` (repo-relative paths, `YAW_OFFSET_DEG` rotation, multi-part mesh join, and WebP → lossless PNG conversion so UE 5.9 Interchange does not reject `EXT_texture_webp`), `scripts/import-highpoly.ps1` (Blender 5.2 auto-detection + `-Include` wildcard fix), and `scripts/generate_units_hf.py` (`decimation_target=100000` for TRELLIS.2, ready when `HF_TOKEN` is set).

### Not Done Yet
- **Remaining 8 Hero Unit Models:** `vanguard_ranger`, `vanguard_aegis`, `axiom_vector`, `axiom_tessera`, `axiom_weaver`, `xenovir_nyx`, `xenovir_vesper`, and `xenovir_maw` still use procedural placeholder meshes:
  - Audit and cleanly re-crop the remaining 8 PNGs in `assets/concept/units/` from the `*_lineup.jpg` sheets (some 3-way `448px` splits clip weapons/limbs, just like Valkyrie's railgun had).
  - Generate high-detail PBR `.glb`s via **TRELLIS.2** (`HF_TOKEN` + `scripts/generate_units_hf.py`, or manual browser upload on `microsoft/TRELLIS.2` / Tripo3D / Meshy) into `assets/models/highpoly/`.
  - Rig and animate all remaining units (Mixamo / AccuRIG for humanoid `Ranger` & `Aegis`; Blender rigs for Axiom/Xenovir) + rig/animate `axiom_mite` and import via `upgrade_sector09_aaa.py`.
- **UE 5.9 Locomotion Polish:** Upgrade `AStarSimManager` from single-node `PlayAnimation` switches to a full `AnimBlueprint` / BlendSpace (smooth locomotion blending, speed-matched stride rate, upper-body recoil layering, and footstep dust/SFX).
- **Sector 09 AAA Environment & Niagara VFX:** Re-import the updated `sector09.glb` into UE 5.9 `/Game/Maps/Sector09` (`setup_sector09.py` + `upgrade_sector09_aaa.py`), swap procedural cliffs/decks for Quixel Megascans / Fab Nanite assets matching `assets/concept/sector09_keyart.jpg`, and author custom Niagara Systems assigned to `EventNiagaraEffects[1..9]` (tracers, muzzle flashes, railgun shockwaves, Bio-Bloom spore mist, EMP arcs, and relay core lightning).
- **UE 5.9 RTS HUD & Audio:** Build out full in-game Slate/UMG HUD (portraits, unit HP/shield bars, minimap, command card) and UE5 spatial combat/UI audio driven by `OnSimEventFired`.
- **Unity Client (`unity-client/`):** Still a C# P/Invoke scaffold; not yet compiled or wired with `sim_abi.dll` / skeletal animation playback.
