# StarSim — Unit Construction Visual System Design & Implementation Spec

> **Phase 1 Deliverable** — Companion to StarSim's `assets/concept/ART_BIBLE.md` and `assets/concept/buildings/BUILDINGS.md`.
> **Approved 9.5+/10 Concept Art Plates:**
> - Master 3×3 Overview: `/workspace/starsim-unit-construction/final/unit_construction_master.png` (9.6/10)
> - Vanguard Coalition: `/workspace/starsim-unit-construction/final/vanguard_unit_construction.png` (9.5/10)
> - The Axiom Collective: `/workspace/starsim-unit-construction/final/axiom_unit_construction.png` (9.5/10)
> - The Xenovir: `/workspace/starsim-unit-construction/final/xenovir_unit_construction.png` (9.6/10)

---

## 1. Current Codebase Audit & Gaps

### 1.1 What the Simulation Already Exposes (Zero Sim Changes Needed)
In `crates/sim-core/src/economy.rs` (lines 1335–1420) and `crates/sim-abi/src/lib.rs` (`BUILDING_STRIDE = 26`, `TRAIN_QUEUE_CAP = 6`):
- Production buildings: `CommandHQ`, `DropArmory`, `StriderGantry`, `ChassisCompiler`, `SingularityForge`, `GestationPolyp`, `ChrysalisPit`.
- Per-building ABI buffer already streams every frame into `web-client/src/renderer.ts` (lines 6904–6948):
  - `bldgData[off + 11]` → `trainProgress` (`0.0..1.0`)
  - `bldgData[off + 12]` → `queueLen` (`0..6`)
  - `bldgData[off + 13]` → `activeTrainKind` (`UnitKind` id, or `-1` when idle)
  - `bldgData[off + 14..19]` → `trainQueue[0..5]`
  - `bldgData[off + 20]` → `constructProgress` (`0.0..1.0`)
- Completion fires `SimEventKind.UnitTrained` (`renderer.ts:4016`), and newly spawned units emerge from inside the building bay via `choose_building_exit()` (`exiting_building_id`).

### 1.2 Gaps in Current `renderer.ts` (`BuildingTrainPreview`, lines 422–465 & 1621–2095)
1. **Vanguard (`style: 'gantry'` & `style: 'drop_pod'`)**: Previously clipped the gantry unit with a translucent cyan blueprint hologram (`createVanguardBlueprintShader`), which looked too similar to Axiom's holographic phase-lattice. **Walkers & Rigs** (`Valkyrie`, `Vulcan`, `Argus`, `Scavenger`) are assembled physically on the gantry with **solid dark gunmetal / matte-grey primer sub-plating + warm amber arc-welding** (zero blue/cyan hologram), while **Infantry** (`Ranger`, `Aegis`) arrive via **orbital call-down drop pods** into the Drop Armory chute.
2. **Axiom (`style: 'hologram'`)**: Uses a flat quad `scanRing`, flat `scanCoreDisc`, and simple `CylinderGeometry` beam. Missing: counter-rotating brushed-gold & obsidian gyroscopic projection rings, Voronoi/hexagonal crystalline tessellation shader on the upper half and horizontal scan plane, floating obsidian crystal pylons, diegetic electric-cyan outer plinth progress arc, and resonant cyan-gold completion shockwave.
3. **Xenovir (`style: 'cocoon'`)**: Wraps the unit in a smooth primitive dome (`this.domeGeo`) with flat `0x2a143e` / `0x16b88e` material that merely fades opacity. Missing: curved violet-obsidian chitin rib-cage cradle, swelling organic chrysalis shader with animated opalescent-cyan → pressurized vivid-magenta veins, embryonic unit reveal inside the membrane, 16 perimeter BioBloom progress spore-nodes that illuminate clockwise from 0→100%, and torn opalescent membrane petals + jellyfish spore-mote burst on hatching.
4. **Diegetic Progress & Queue Readability**: Zero in-world progress arc or queue pips around production bays—players cannot read 20% / 65% / 98% progress or queued unit count at RTS camera distance without selecting the building.

---

## 2. Three-Faction Unit Construction Visual Architecture

All three systems live in a dedicated module `web-client/src/unitConstructionVfx.ts` invoked from `Renderer.syncBuildingTrainPreview()` and `Renderer.handleSimEvent(SimEventKind.UnitTrained)` in `web-client/src/renderer.ts`, keeping `renderer.ts` clean and modular.

### 2.1 Vanguard Coalition — Two Physical Arrival Paths (Zero Holograms)
- **Palette (Art Bible Match — Strictly ZERO blue/cyan hologram):** Weathered ceramic-white (`#d8dce0`), cobalt-blue (`#3868a8`), dark gunmetal steel (`#2c3138`), raw matte-grey primer (`#4d5560`), industrial yellow-black hazard trim (`#d49b2a`), warm amber beacons, weld sparks & progress arc (`#ff9d2e`).

#### A. Walkers & Rigs — Robotic Gantry & Arc-Weld Assembly (`style: 'gantry'`, `vanguard_unit_construction.png`)
- **Applies to:** `Valkyrie Walker`, `Vulcan Siege Strider`, `Argus Faraday Strider`, `Scavenger Rig`.
- **Pad & Rig Meshes:** Octagonal gunmetal grating bay pad rim scaled to `targetW * 1.15` (or integrated rectangular Strider Gantry pit) with 4 corner amber beacon sprites, recessed floor exhaust vents, and **2 articulated yellow/gunmetal robotic welding arms** tracking `seamLocalY` via 2-bone analytic IK.
- **Unit Materialization Shader (`createVanguardPrimerFrameShader`):**
  - Lower clipped `solidModel` (`y <= seamWorldY`) renders the full scuffed PBR unit GLB (finished ceramic-white/cobalt armor).
  - Upper clipped `upperModel` (`y >= seamWorldY`) renders **solid, opaque dark gunmetal steel / raw matte-grey primer** (`#262b33`–`#4d5560`, casting real shadows) with subtle dark triplanar panel seam grooves — **NO translucent blue/cyan wireframe hologram**.
  - **Hot Weld Seam Ring:** Glowing torus/ribbon at `y = seamLocalY` (`#ff9d2e` core → `#fff2cc` hot spot) paired with amber arc-flash sparks at torch tips.
- **Diegetic Floor Progress Arc & Completion:** Recessed amber radial-sweep ring (`#ff9d2e`) + up to 5 amber queue LEDs + 4 upward white hydraulic steam plumes on `UnitTrained`.

#### B. Infantry — Orbital Drop-Pod Call-Down (`style: 'drop_pod'`, `vanguard_drop_pod_arrival.png`)
- **Applies to:** `Ranger`, `Aegis Enforcer` (at the `Orbital Drop-Pod Armory`).
- **3-Stage Sequence:** Compact ceramic-white/cobalt octagonal drop pod descends into the Armory's rear vertical chute on warm orange-amber retro-thruster flames → locks into the hydraulic clamp cradle amidst billowing white cooling steam → front armored blast doors open as the combat-ready soldier strides out down the concrete rollout ramp.

### 2.2 The Axiom Collective — Phase-Lattice Crystalline Materialization
- **Palette (Art Bible Match — Strictly NO white armor):** Matte obsidian-black (`#1b1f26`), brushed antique gold (`#cfa85b`), glowing electric cyan (`#42eeff`), warm gold crystal motes (`#ffd875`).
- **Plinth & Gyroscopic Rig:**
  - Symmetrical octagonal obsidian-and-gold plinth ring around the bay footprint with 4 small levitating faceted obsidian-and-gold crystal pylons hovering gently (`sin(t * 2.1 + i)`).
  - **2 Counter-Rotating Brushed-Gold Gyroscopic Halo Rings** (`TorusGeometry` with gold/obsidian segments + cyan node pips): outer ring orbits steadily near mid-height; inner scan-frame ring tracks `seamLocalY` directly.
- **Unit Materialization Shader:**
  - Unit hovers gently (`hoverOffset = 0.08 + sin(t * 2.6) * 0.035`).
  - Lower clipped `solidModel` (`y <= seamWorldY`) renders full pristine obsidian-and-gold PBR unit.
  - Upper clipped `upperModel` (`y >= seamWorldY`) uses a custom **Voronoi Crystalline Phase-Lattice `ShaderMaterial`**: procedural 3D Voronoi cell edges + sharp Fresnel crystal highlight in electric cyan `#42eeff`, intensifying to blazing gold-white within `0.12` units of `uSeamY`.
  - **Hexagonal Tessellation Scan Plane:** Horizontal disc at `y = seamLocalY` with procedural glowing gold-and-cyan hex-grid shader (`uTime`, `uProgress`) that contracts smoothly as the silhouette narrows at the crown.
- **Diegetic Plinth Progress Arc & Queue Pips:**
  - Recessed outer circular optical channel on the plinth using a radial-sweep `ShaderMaterial` (`uProgress = p`) filling clockwise in crisp electric cyan `#42eeff` over dark unlit obsidian `#111419`.
  - Queue pips: tiny floating cyan-gold diamond shards flanking the front pylon for `queueLen > 1`.
- **Particles & Completion (`UnitTrained`):**
  - 32 upward-spiraling gold & cyan crystal motes (`THREE.Points`) spawned around `seamLocalY`.
  - Completion: gyroscopic ring expands rapidly outward + crisp horizontal electric-cyan & gold resonant shockwave ring + burst of gold dust motes.

### 2.3 The Xenovir — Bioluminescent Chrysalis Gestation
- **Palette (Art Bible Match — Strictly ZERO metal, ZERO acid green):** Ribbed violet-obsidian chitin (`#2b1e36`), dark sinewy bio-webbing (`#1d1426`), cool opalescent cyan passive bioluminescence (`#4cf2ff`) transitioning to pressurized vivid magenta (`#e84aff`) at peak gestation/hatching.
- **Chitin Cradle & BioBloom Ring:**
  - Curved dark violet-obsidian chitin rib-cage cradle (`6–8` tapered curved horn-ribs framing the bay footprint) with radiating BioBloom mycelial root decal on the ground.
  - **16 Perimeter BioBloom Spore-Node Buds** (instanced small translucent spheres/teardrops with root stems arranged around the cradle perimeter): nodes `0..floor(p * 16)` illuminate progressively clockwise, shifting from opalescent cyan (`p < 0.5`) to cyan-magenta (`p >= 0.5`) and pulsing vividly at `p >= 0.95`; unlit nodes remain dark dormant violet-black (`#22162b`).
- **Swelling Chrysalis Cocoon & Embryonic Reveal:**
  - Organic elongated ovoid sac mesh (`SphereGeometry` with vertex displacement pulsing via `sin(t * 4.2 + y * 5.0)`) that physically swells from `scale 0.45` (at `p = 0.05`) to `scale 1.08` (at `p = 0.92`).
  - Custom **Bioluminescent Vein Chrysalis `ShaderMaterial`**: translucent Fresnel membrane with animated procedural branching veins; color smoothly interpolates from opalescent cyan (`p = 0.0..0.45`) to pressurized cyan + vivid magenta veins (`p = 0.45..0.95`), with membrane opacity thinning slightly above `p = 0.55` so the gestating unit silhouette inside reads clearly.
  - Inside the sac, the actual unit GLB scales smoothly from `0.55 → 1.0` and rises from a curled/low stance to full height as `p → 1.0`.
- **Completion / Hatching (`p >= 0.94` & `UnitTrained`):**
  - Membrane splits into 6 outward-peeling glowing opalescent petal meshes that curl back and dissolve over `0.65s`, accompanied by a luminous cyan-magenta bioluminescent mist burst and `18` drifting tiny jellyfish spore-motes rising upward.

---

## 3. Performance Budget & Shared Resource Strategy

| Metric | Budget per Active Production Bay | Strategy |
|---|---|---|
| Extra Draw Calls | `<= 6` per active bay | Share cached `BufferGeometry` & radial-progress `ShaderMaterial` templates; use `InstancedMesh` for Xenovir's 16 spore-nodes |
| Extra Triangles | `<= 2,200` tris per active bay | Low-poly beveled octagonal pads, 12-seg torus gyro rings, 16-seg organic cocoon dome |
| Particles | `<= 36` points/sprites per bay | Re-use existing `Renderer` pooled spark/flash/pulse helpers + single `THREE.Points` buffer per bay |
| Allocation | Zero per-frame GC allocations | Pre-allocate `Vector3` / `Matrix4` scratch objects; dispose cleanly in `disposeTrainPreview()` |

---

## 4. Phase 2 Recursive Implementation & 9.5/10 Visual Verification Protocol

1. **Implement `web-client/src/unitConstructionVfx.ts`** and wire it into `web-client/src/renderer.ts` (`createTrainPreview`, `syncBuildingTrainPreview`, `disposeTrainPreview`, and `SimEventKind.UnitTrained`).
2. **Headless Playwright Visual Verification Harness:**
   - Add a deterministic preview mode (or URL query param `?constructionPreview=1`) that places all 3 factions' production bays on StarSim's isometric 35° RTS camera at `p = 0.20`, `p = 0.65`, and `p = 0.98` (matching the exact 3×3 layout of `unit_construction_master.png`).
   - Capture high-res WebGL screenshots of each faction at 20%, 65%, and 98% plus a zoomed-out RTS gameplay shot.
3. **Recursive Rating Loop against Approved Concept Plates:**
   - Inspect each captured in-game render side-by-side against `vanguard_unit_construction.png`, `axiom_unit_construction.png`, and `xenovir_unit_construction.png`.
   - Score across the same 5 rubrics (Faction Consistency, Design Cohesion, Detail & Visual Craft, RTS Readability, Shader/Motion Polish).
   - Iterate shaders, seam glow, arm IK, Voronoi lattice crispness, chrysalis veins, and progress-arc contrast until every faction's live WebGL implementation scores **>= 9.5/10** compared to its approved concept plate.
