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

- `crates/sim-core/src/` — `lib.rs`, `fixed.rs`, `types.rs`, `terrain.rs`, `spatial.rs`, `steering.rs`, `combat.rs`, `scenarios.rs`
- `crates/sim-abi/src/lib.rs` — Flat C-ABI (`sim_init`, `sim_step`, `sim_cmd_*`, `sim_get_units_ptr`, etc.)
- `unreal-client/` — Unreal Engine 5.9 project (`StarSim.uproject`)
  - `Source/StarSim/Public/` & `Private/` — `StarSimManager`, `StarSimNative`, `StarSimPlayerController`, `StarSimCameraPawn`, `StarSimGameMode`, `StarSimHUD`
  - `Config/DefaultEngine.ini` — DX12 / SM6, Lumen software RT, Nanite, VSM, startup map `/Game/Maps/Sector09`
  - `Content/Maps/Sector09.umap` — Assembled playable map with twilight Lumen lighting and all 10 `UnitStaticMeshes[0..9]` pre-wired
  - `Content/Levels/` & `Content/Models/` — Imported UE5 `.uasset` meshes + `.glb` sources
  - `Scripts/setup_sector09.py` — Automated UE5 Python asset importer & level assembler
- `web-client/` — TypeScript + Three.js + Vite playable browser client (`src/main.ts`, `renderer.ts`, `simBridge.ts`, `input.ts`, `hud.ts`, `minimap.ts`, `audio.ts`)
- `unity-client/` — Unity C# P/Invoke scaffold (`Assets/Scripts/StarSimNative.cs`, `StarSimRunner.cs`, `Assets/Models/`, `Assets/Levels/`)
- `assets/`
  - `blender/` — `generate_sector09.py`, `generate_characters.py`, `bake_for_ue5.py`, `normalize_highpoly.py`
  - `concept/` — AAA concept sheets (`sector09_keyart.jpg`, `vanguard_lineup.jpg`, `axiom_lineup.jpg`, `xenovir_lineup.jpg`) and 9 cropped unit reference PNGs in `assets/concept/units/`
  - `levels/` & `models/` — Master procedural `.glb` exports
- `scripts/` — `build-wasm.ps1`, `import-highpoly.ps1`

---

## 4. Building & Running on a Fresh Clone

> Note: `unreal-client/Binaries/`, `unreal-client/Intermediate/`, `unreal-client/Saved/`, `target/`, and `node_modules/` are excluded by `.gitignore`. Generate them on a fresh machine using the steps below.

### Prerequisites (Windows)
- **Rust** (`stable-x86_64-pc-windows-gnu` and `wasm32-unknown-unknown` targets)
- **Unreal Engine 5.9** (installed at `D:\UE_5.9` in this environment)
- **Visual Studio 2022** (`MSVC 14.44+`) + **Windows 11 SDK `10.0.26100.0`** (required by UE 5.9 `Windows_SDK.json`)
- **Node.js** (for `web-client`) & **Blender 5.2 LTS** at `D:\blender\blender.exe` (optional, for regenerating/normalizing `.glb` assets)

### Step A — Test Rust Core & Build `sim_abi.dll`
```powershell
$env:PATH = "$env:USERPROFILE\.cargo\bin;$env:PATH"
cargo +stable-x86_64-pc-windows-gnu test --workspace
cargo +stable-x86_64-pc-windows-gnu build --release -p sim-abi

New-Item -ItemType Directory -Path ".\unreal-client\Binaries\Win64" -Force | Out-Null
Copy-Item ".\target\release\sim_abi.dll" ".\unreal-client\Binaries\Win64\sim_abi.dll" -Force
```

### Step B — Compile UE 5.9 Editor Module & Launch `Sector09`
```powershell
& "D:\UE_5.9\Engine\Build\BatchFiles\Build.bat" StarSimEditor Win64 Development "$PWD\unreal-client\StarSim.uproject" -waitmutex
Start-Process "D:\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe" -ArgumentList "`"$PWD\unreal-client\StarSim.uproject`""
```
*(Optional: if you regenerate `.glb` files and want UE5 to re-import and re-assemble `/Game/Maps/Sector09.umap` headlessly:)*
```powershell
& "D:\UE_5.9\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" "$PWD\unreal-client\StarSim.uproject" -ExecutePythonScript="$PWD\unreal-client\Scripts\setup_sector09.py" -nop4 -unattended -nosplash -NullRHI
```
*(Note: headless runs may print non-fatal `ZenLocal DDC 507 Insufficient Storage` warnings; verify `Saved\Logs\StarSim.log` ends with `Saved /Game/Maps/Sector09.umap successfully!`.)*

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
