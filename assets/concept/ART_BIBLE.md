# StarSim — Visual Direction & Art Bible (`ART_BIBLE.md`)

> Companion document to [STORY.md](../../STORY.md) and [HANDOFF.md](../../HANDOFF.md). Detailed structure-by-structure breakdowns live in [buildings/BUILDINGS.md](buildings/BUILDINGS.md); faction × resource gathering specs live in [harvesting/HARVESTING.md](harvesting/HARVESTING.md).

---

## 1. Visual Pillars & RTS Readability Rules

1. **Camera & Composition Baseline:** All standalone unit, building, and resource concept plates use an elevated isometric 3/4 RTS view (`~35°` camera angle) showing the full footprint and silhouette with clean breathing margin on all sides.
2. **Studio Backdrop Standard:** Isolated asset plates and faction lineup sheets sit on a uniform dark charcoal-slate studio gradient (`#23272d`) with subtle soft contact shadows—zero text labels, zero HUD overlays, and zero background clutter—so silhouettes read identically before 3D modeling or `TRELLIS.2` conversion.
3. **Instant Silhouette Hierarchy:**
   - **Vanguard Coalition** reads as *grounded, angular, bolted, industrial* (chunky octagons, A-frame trusses, hydraulic legs, analog dishes).
   - **The Axiom Collective** reads as *symmetrical, levitating, geometric, surgical* (sharp obsidian monoliths, floating gold gyroscopes, open air gaps, hovering cores).
   - **The Xenovir** reads as *organic, asymmetric, ribbed, wet, bioluminescent* (curved chitin spines, root webs, translucent membranes, sunken jaws/pits—zero metal).
4. **World & HUD Color-Coding:**
   - **Ferrite Alloy (Base Metal):** Amber-Gold (`#e5a23a` / burnished bronze-gold)
   - **Plasma Flux (Energy Vent):** Electric Cyan (`#30d8ff`)
   - **Resonance Crystal (Exotic Tier):** Vivid Magenta / Amethyst (`#e04dff`)
   - **Sector 09 Lighting Contrast:** Moody dark gunmetal-slate concrete and dark volcanic basalt anchored by localized warm amber tungsten bollards and crisp restrained cyan Relay energy.

---

## 2. Faction Visual Identities

### 2.1 Vanguard Coalition (Humans — Mars, Luna & The Belt)
- **Lineup Sheets:** [Units](vanguard_lineup.jpg) · [Buildings](vanguard_buildings_lineup.jpg)
- **Primary Materials:** Scuffed matte ceramic-white composite armor, weathered cobalt-blue faction stripes, dark gunmetal structural steel, industrial yellow-black hazard chevrons, rubberized seals, and exposed soot/re-entry scorch marks.
- **Signature Motifs:** Air-gapped **analog copper-coil radar masts and Faraday cages** (a direct consequence of disconnecting from Axiom's **Mesh-Link** in *Era III*), hydraulic shock-absorber landing legs, riveted blast doors, coiled analog power cables, warm amber interior/bridge lighting, and crisp cyan hard-light emitters.
- **Wear Language:** Honest utilitarian wear—edge chipping, exhaust soot, scuffed ramps, and field-repaired hydraulic rams.
- **Full Building Specs:** See [Ares Drop-Lander, Orbital Drop-Pod Armory & Tether-Yard Strider Gantry](buildings/BUILDINGS.md#1-vanguard-coalition-humans).
- **Strider Gantry Trio:** [Valkyrie Walker](units/vanguard_valkyrie.png) (tall upright twin-rail biped), [Vulcan Siege Strider](units/vanguard_vulcan.png) (low wide quadruped mass-driver mortar), and [Argus Faraday Strider](units/vanguard_argus.png) (stocky hunched copper-mesh Faraday cage & dual rotary flak loader-biped).

### 2.2 The Axiom Collective (AI Robots & Linked Minds)
- **Lineup Sheets:** [Units](axiom_lineup.jpg) · [Buildings](axiom_buildings_lineup.jpg)
- **Primary Materials:** Pristine faceted matte obsidian-black armor plating, crisp beveled brushed-gold geometric trim, reflective black-glass hover pads, and glowing electric-cyan crystalline logic cores.
- **Signature Motifs:** Symmetrical multi-tier plinths inlaid with gold circuit channels, suspended **octahedral cyan crystals**, counter-rotating **brushed-gold gyroscopic halo rings**, delicate floating manipulator arms, and crisp cyan optical relay nodes/plasma arcs.
- **Wear Language:** Zero rust, zero grime, zero soot, zero exhaust—surgical alignment and frictionless levitation.
- **Full Building Specs:** See [Consensus Spire, Chassis Compiler & Singularity Forge](buildings/BUILDINGS.md#2-the-axiom-collective-ai-robots).
- **Chassis Compiler:** [Vector Drone](units/axiom_vector.png), [Tessera](units/axiom_tessera.png), and [Prism Obelisk](units/axiom_obelisk.png) (tall narrow vertical tri-stave Resonance beam spire).
- **Singularity Forge:** [Nanite Weaver](units/axiom_weaver.png) (symmetrical floating octahedral foundry) and [Sanctum Warden](units/axiom_warden.png) (wide low horizontal hexagonal shield-petal anchor).

### 2.3 The Xenovir (Deep-Space Bio-Symbionts)
- **Lineup Sheets:** [Units](xenovir_lineup.jpg) · [Buildings](xenovir_buildings_lineup.jpg)
- **Primary Materials:** Heavy ribbed violet-obsidian chitinous carapace, dark sinewy organic muscle webbing, translucent opalescent void-membranes, and wet bioluminescent tissue. **Zero metal, zero concrete, zero machinery.**
- **Signature Motifs:** Sweeping curved dorsal horn-ribs, **BioBloom** mycelial root veins radiating across ground footprints, suspended translucent medusa-like gestation sacs, glistening organic hatching maws, and drifting bioluminescent spore-buds.
- **Emissive Palette:** Cool opalescent cyan for passive metabolism/gestation (`BioBloom`, `Vesper`, `Polyp`) shifting to **pressurized vivid magenta** for high-energy combat/siege organs (`Maw Leviathan`, `Abyssal Chrysalis Pit`).
- **Full Organism Specs:** See [Brood-Ark Heart, Chitin Gestation Polyp & Abyssal Chrysalis Pit](buildings/BUILDINGS.md#3-the-xenovir-deep-space-bio-symbionts).
- **Abyssal Chrysalis Pit Trio:** [Maw Leviathan](units/xenovir_maw.png) (towering upright horned siege biped), [Veil Cantor](units/xenovir_cantor.png) (tall sinuous serpentine membrane-sail Bio-Choir conductor), and [Umbra Bombard](units/xenovir_bombard.png) *(concept)* (low wide hexapod dorsal-mortar siege crawler).

---

## 3. Resource Nodes Visual Design

- **Lineup Sheet:** [resources_lineup.jpg](resources_lineup.jpg) (`2700×1020`, seamless `#23272d` studio slate)

| Resource | Color-Coding | RTS Role | Silhouette Type | Concept Plate |
|---|---|---|---|---|
| **Ferrite Alloy** | Amber-Gold | Base matter (all workers, units, buildings, upgrades) | Chunky jagged metallic ore mound | [resource_ferrite_alloy.png](resources/resource_ferrite_alloy.png) |
| **Plasma Flux** | Electric Cyan | Pressurized energy fuel (T2/T3 units & upgrades) | Cratered geothermal geyser vent | [resource_plasma_flux.png](resources/resource_plasma_flux.png) |
| **Resonance Crystal** | Vivid Magenta | Exotic contested shards (T3 elites & tech upgrades) | Tall levitating fractured crystal spire | [resource_resonance_crystal.png](resources/resource_resonance_crystal.png) |

### 3.1 Ferrite Alloy (`resource_ferrite_alloy.png`)
- **Visual Breakdown:** Heavy, jagged cluster of raw metallic bronze-gold, burnished amber, and copper-gold titanium-iron ore blocks erupting asymmetrically from a cracked dark charcoal volcanic basalt outcrop. Subtle molten amber-orange mineral seams glow inside the deepest fissures, with scattered raw metallic ore chunks and stone rubble ringing the base.
- **RTS Readability:** Unmistakably weighty and metallic from tactical camera height—clearly distinct from flat plastic cones or glowing energy nodes.

### 3.2 Plasma Flux (`resource_plasma_flux.png`)
- **Visual Breakdown:** Rugged, cratered volcanic basalt thermal-plasma geyser formation rimmed with dark heat-vitrified crust and pale ice-cyan mineral frost along its jagged lip. Luminous electric-cyan plasma boils deep inside the central throat, venting graceful upward wisps of glowing cyan vapor and fine sparks while glowing cyan hairline cracks spider down the dark basalt flanks.
- **RTS Readability:** Distinct concave volcanic crater silhouette with upward gas/vapor motion—never reads as a flat glowing puck.

### 3.3 Resonance Crystal (`resource_resonance_crystal.png`)
- **Visual Breakdown:** Dramatic cluster of razor-sharp, translucent glowing vivid-magenta and deep violet-amethyst hexagonal crystal spires bursting from fractured obsidian-basalt rock. The tallest central spire is cleanly fractured near its base and **levitates in mid-air** above its glowing shattered socket, tethered by crackling magenta-violet harmonic energy arcs and ringed by floating crystal splinters, flanked by smaller angled magenta spires.
- **RTS Readability:** Tallest, most exotic resource silhouette—instantly marks high-yield contested sites like Sector 09's central Relay platform.
- **Production Note:** `resource_resonance_crystal.png` is slightly more stylized/crisp-edged around the rock fractures than the photorealistic basalt on `resource_ferrite_alloy.png` and `resource_plasma_flux.png`; it can be optionally re-rolled for tighter PBR parity before final 3D sculpting/conversion.

---

## 4. Harvester Resource-Gathering Concepts

- **Specification & Embedded Plates:** [harvesting/HARVESTING.md](harvesting/HARVESTING.md)
- **Lineup Sheet:** [harvesting_lineup.jpg](harvesting_lineup.jpg) (`2700×2700`, 3×3 grid: Vanguard / Axiom / Xenovir rows × Ferrite Alloy / Plasma Flux / Resonance Crystal columns)

| Faction / Harvester | Ferrite Alloy (Base Metal) | Plasma Flux (Energy Vent) | Resonance Crystal (Exotic Tier) |
|---|---|---|---|
| **Vanguard Scavenger** | **Mechanical excavation** — front hydraulic rock-drill shearing ore with sparks into open dump hopper ([plate](harvesting/vanguard_harvest_ferrite.jpg)) | **Geothermal siphon** — bolted bell-shaped capture shroud + corrugated hoses feeding frosted cryo-tank with sight-glass & analog gauge ([plate](harvesting/vanguard_harvest_plasma.jpg)) | **Air-gapped Faraday containment** — copper-coil grappling pincer & cyan cutter feeding bolted copper-mesh Faraday cage in dump bed ([plate](harvesting/vanguard_harvest_resonance.jpg)) |
| **Axiom Fabricator** | **Molecular deconstruction** — twin cyan laser planes slicing facets while golden micro-cubes stream into ventral intake & dorsal halo ([plate](harvesting/axiom_harvest_ferrite.jpg)) | **Electromagnetic induction funnel** — concentric cyan containment rings pulling a helical plasma vortex upward into the ventral pod ([plate](harvesting/axiom_harvest_plasma.jpg)) | **Phase-locked harmonic extraction** — wireframe containment cradle holding floating splinters + harmonic beam linking spire to dorsal octahedron ([plate](harvesting/axiom_harvest_resonance.jpg)) |
| **Xenovir Forager** | **Corrosive bio-acid digestion** — serrated mandibles & teal enzymes melting bronze ore into molten slurry; abdomen sacs shift amber-gold ([plate](harvesting/xenovir_harvest_ferrite.jpg)) | **Living gill-vent siphon** — straddling crater rim, flared neck gill-vents inhaling swirling cyan plasma; pressurized cyan abdomen sacs ([plate](harvesting/xenovir_harvest_plasma.jpg)) | **Bio-harmonic mycelial latching** — tendril-filaments wrapping spire & dorsal spines resonating violet ([plate](harvesting/xenovir_harvest_resonance.jpg)) |

---

## 5. Concept Directory Cross-Reference

- **Key Art & Arena:** [sector09_keyart.jpg](sector09_keyart.jpg)
- **Faction Structures / Organisms:** [buildings/BUILDINGS.md](buildings/BUILDINGS.md) (`buildings/` + `*_buildings_lineup.jpg`)
- **Faction Units (`18` plates):** `units/` + `vanguard_lineup.jpg`, `axiom_lineup.jpg`, `xenovir_lineup.jpg` (includes Strider Gantry concepts `vanguard_vulcan.png` and `vanguard_argus.png`, Chassis Compiler concept `axiom_obelisk.png` and Singularity Forge concept `axiom_warden.png`, and Abyssal Chrysalis Pit concepts `xenovir_bombard.png` and `xenovir_cantor.png`)
- **Harvester Gathering (`9/9` plates):** `harvesting/` + [harvesting_lineup.jpg](harvesting_lineup.jpg)
- **Character Portraits (`9` plates):** `portraits/` (referenced in [STORY.md](../../STORY.md))
- **Environment Props (`5` plates):** `env/` (`env_relay_core.jpg`, `env_cliff_wall_a.jpg`, `env_cliff_wall_b.jpg`, `env_hangar_bunker.jpg`, `env_radar_dish.jpg`)
- **Resource Nodes (`3` plates):** `resources/` + [resources_lineup.jpg](resources_lineup.jpg)
