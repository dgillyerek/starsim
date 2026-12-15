# StarSim — Engine-Agnostic RTS Gameplay Simulation & Feel Prototype

StarSim is a decoupled, deterministic 60Hz RTS simulation core designed to capture the exact responsiveness of StarCraft II micro—zero-inertia steering, crisp `damage_point` frames, cancelable weapon backswing, soft boid separation, and high-lethality combat—while staying **100% independent of any rendering engine**.

## Architecture

```
+-------------------------------------------------------------+
|  crates/sim-core (Pure Rust, Fixed-Point Q22.10, 60Hz)      |
|  - Zero floats in tick loop -> bit-exact determinism        |
|  - SpatialHashGrid, Steering/Flocking, Stutter-Step FSM     |
|  - Scenarios + AI Director + Live Feel-Tuning Params        |
+------------------------------+------------------------------+
                               |
                               v
+-------------------------------------------------------------+
|  crates/sim-abi (Flat C-ABI + Memory Buffers)               |
|  - Compiles to sim_core.wasm (WebGL/Three.js today)         |
|  - Compiles to sim_abi.dll (Unity / Unreal / Godot / wgpu)  |
+------------------------------+------------------------------+
                               |
          +--------------------+--------------------+
          |                                         |
          v                                         v
+-------------------+                    +---------------------+
| web-client        |                    | Future Engine Shell |
| Three.js @ 144Hz  |                    | Unity / Unreal /    |
| (Playable Today)  |                    | Custom wgpu/Vulkan  |
+-------------------+                    +---------------------+
```

## Running Locally

### 1. Build the WASM Simulation Core
```powershell
.\scripts\build-wasm.ps1
```
This compiles `crates/sim-abi` for `wasm32-unknown-unknown --release` and writes `web-client/public/sim_core.wasm`.

### 2. Run the 3D Web Client
```powershell
cd web-client
npm install
npm run dev
```

### 3. Native DLL & Unit Tests (for Unity / Unreal / Custom Engine Integration)
```powershell
cargo test --workspace
cargo build --release -p sim-abi
```
> Note on Windows: native MSVC builds require the Windows SDK (`kernel32.lib`) in addition to the MSVC C++ compiler. Once installed (or via `x86_64-pc-windows-gnu`), `target/release/sim_abi.dll` exposes the exact same `sim_*` C-ABI functions (`sim_init`, `sim_step`, `sim_cmd_*`, `sim_get_units_ptr`, etc.) for P/Invoke in Unity C#, `extern "C"` in Unreal C++, or direct Rust linking in a custom `wgpu` engine.

## Controls & Scenarios
- **Left-Click / Drag:** Select unit(s) (Double-click selects all visible of same type; `Q` selects all)
- **Right-Click:** Move (ground) or Focus-Fire (enemy)
- **A + Left-Click:** Attack-Move
- **E / T:** Unit Ability (**Stimpack** on Troopers, **Phase Blink** toward cursor on Striders)
- **S / H / P:** Stop / Hold Position / Patrol
- **Ctrl+1..5 / 1..5:** Assign / Recall Control Groups (double-tap centers camera)
- **Space:** Instant Scenario Restart
- **SC2 Feel Lab Drawer:** Toggle **Backswing Cancel**, **Accel Snappiness**, **Damage Point Windup**, **Boid Separation**, and **AI Aggression** live mid-fight to feel how each engine rule shapes micro responsiveness.
