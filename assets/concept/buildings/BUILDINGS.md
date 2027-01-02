# StarSim — Faction Buildings & Organisms Specification (`BUILDINGS.md`)

> Companion specification to [ART_BIBLE.md](../ART_BIBLE.md) and [STORY.md](../../../STORY.md). Covers **9 RTS structures/organisms** (3 per race): the starting **Home Base (HQ)**, the **T1+T2 production structure**, and the **T3 elite production structure**.

---

## Overview Table

| Faction | Name | Role / Tier | Units Produced | Concept Plate | Lineup Sheet |
|---|---|---|---|---|---|
| **Vanguard Coalition** | **Ares Drop-Lander** | Home Base / HQ | `Scavenger Rig` (+ tech upgrades) | [vanguard_hq_ares_lander.png](vanguard_hq_ares_lander.png) | [vanguard_buildings_lineup.jpg](../vanguard_buildings_lineup.jpg) |
| **Vanguard Coalition** | **Orbital Drop-Pod Armory** | T1 + T2 Production | `Ranger`, `Aegis Enforcer` | [vanguard_t12_drop_armory.png](vanguard_t12_drop_armory.png) | [vanguard_buildings_lineup.jpg](../vanguard_buildings_lineup.jpg) |
| **Vanguard Coalition** | **Tether-Yard Strider Gantry** | T3 Elite Production | `Valkyrie Walker`, `Vulcan Siege Strider`, `Argus Faraday Strider` | [vanguard_t3_strider_gantry.png](vanguard_t3_strider_gantry.png) | [vanguard_buildings_lineup.jpg](../vanguard_buildings_lineup.jpg) |
| **The Axiom Collective** | **Consensus Spire** | Home Base / HQ | `Fabricator Drone` (+ tech upgrades) | [axiom_hq_consensus_spire.png](axiom_hq_consensus_spire.png) | [axiom_buildings_lineup.jpg](../axiom_buildings_lineup.jpg) |
| **The Axiom Collective** | **Chassis Compiler** | T1 + T2 Production | `Vector Drone`, `Tessera` | [axiom_t12_chassis_compiler.png](axiom_t12_chassis_compiler.png) | [axiom_buildings_lineup.jpg](../axiom_buildings_lineup.jpg) |
| **The Axiom Collective** | **Singularity Forge** | T3 Elite Production | `Nanite Weaver` *(prints `Razor-Mites`)*, `Prism Obelisk`, `Sanctum Warden` | [axiom_t3_singularity_forge.png](axiom_t3_singularity_forge.png) | [axiom_buildings_lineup.jpg](../axiom_buildings_lineup.jpg) |
| **The Xenovir** | **Brood-Ark Heart** | Home Base / HQ | `Spore Forager` (+ tech upgrades) | [xenovir_hq_brood_ark.png](xenovir_hq_brood_ark.png) | [xenovir_buildings_lineup.jpg](../xenovir_buildings_lineup.jpg) |
| **The Xenovir** | **Chitin Gestation Polyp** | T1 + T2 Production | `Nyx Lasher`, `Vesper Slinger` | [xenovir_t12_gestation_polyp.png](xenovir_t12_gestation_polyp.png) | [xenovir_buildings_lineup.jpg](../xenovir_buildings_lineup.jpg) |
| **The Xenovir** | **Abyssal Chrysalis Pit** | T3 Elite Production | `Maw Leviathan`, `Veil Cantor`, `Umbra Bombard` | [xenovir_t3_chrysalis_pit.png](xenovir_t3_chrysalis_pit.png) | [xenovir_buildings_lineup.jpg](../xenovir_buildings_lineup.jpg) |

---

## Faction Construction Mechanics

| Faction | Build Doctrine | Placement Authority | Worker Required? | Completion / Pause Rule | Visual Language |
|---|---|---|---|---|---|
| **Vanguard Coalition** | **Orbital Drop-In** | Any ground with **active friendly vision** (including unit sightlines over ramps/plateaus). | **No** | Self-unfolds automatically once called down. | Pulsing hazard landing beacon + vertical targeting beam, retro-thruster descent cradle, hinged fairing petals unfolding on touchdown, shockwave & dust burst. |
| **The Axiom Collective** | **Mesh-Link Warp-In** | Inside friendly **Mesh-Link** field: `Consensus Spire` (20u), `Axiom Supply Capacitor` (13u), `Siphon Pylon` (10u), Relay-form `Tessera` (12u), or `Sanctum Warden` (12u). *(`Axiom Supply Capacitor` may be placed anywhere to expand the field.)* | **Seed Only** (`Fabricator Drone` arrives to plant beacon, then immediately disengages) | Self-compiles after seeding; pauses if Mesh-Link coverage is lost (except `Axiom Supply Capacitor`). | Cyan Mesh-Link placement rings, holographic blueprint projection, orbital nanite compilation. |
| **The Xenovir** | **Pure BioBloom Growth** | Any active friendly **BioBloom**: permanent aura from `Brood-Ark Heart` (20u), `Xenovir Supply Node` (12u), `Bloom Tendril` (8u), or temporary combat-seeded bloom zones. | **No** | Self-grows inside cocoon while covered by friendly BioBloom; pauses if temporary bloom expires. | Violet BioBloom aura rings, bioluminescent mycelial mat, erupting organic cocoon. |

---

## 1. Vanguard Coalition (Humans)

> **Construction Mechanic — Orbital Drop-In:** All constructable Vanguard structures (`Drop Armory`, `Strider Gantry`, `Vanguard Supply Depot`, `Vanguard Bastion`) can be called down anywhere the coalition holds **active vision**—no `Scavenger Rig` required. A ground beacon guides a retro-thruster descent cradle wrapped in hinged ceramic-white/cobalt fairing petals that unfold automatically after touchdown.

![Vanguard Coalition Buildings Lineup](../vanguard_buildings_lineup.jpg)

### 1.1 Ares Drop-Lander *(Home Base / HQ)*
- **Plate:** [vanguard_hq_ares_lander.png](vanguard_hq_ares_lander.png) (`1344×756`)
- **Produces:** `Scavenger Rig` (workers) · Hosts global upgrades (`Weapons`, `Armor`, `Overdrive`) · Resource drop-off hub.
- **Lore Rationale:** Vanguard survived *The Quieting* on Mars, Luna, and the Belt by severing networked AI links and relying on rugged reusable orbital hardware. Rather than building an Earth-rooted fortress from scratch, Vanguard punches through Axiom's orbital jammer screen in a heavy reusable command lander—dropping its hydraulic legs onto shattered basins and opening immediately as a frontline base.
- **Visual Breakdown:**
  - Heavy octagonal ceramic-white and weathered cobalt armored descent module perched on **4 splayed hydraulic shock-absorber landing legs** above scorched re-entry thruster bells.
  - Upper fortified command deck with warm amber-lit bridge glass and a chunky **air-gapped analog copper-coil radar mast** (deliberately zero sleek AI rings).
  - Recessed front cargo bay framed with weathered yellow-black hazard chevrons, twin hinged steel unloading hoist arms, and warm amber work lights guiding incoming Scavenger Rigs.
- **RTS Readability:** Broad, low-slung grounded silhouette with unmistakable front unloading ramp facing the mineral line.

### 1.2 Orbital Drop-Pod Armory *(T1 + T2 Production)*
- **Plate:** [vanguard_t12_drop_armory.png](vanguard_t12_drop_armory.png) (`1024×1024`)
- **Produces:** `Ranger` (T1 airborne drop-infantry) & `Aegis Enforcer` (T2 hard-light shield breacher).
- **Lore Rationale:** Both infantry classes rely on rapid orbital insertion, pressurized thruster packs, and charged hard-light shields. The Armory anchors a receiving chute directly onto the battlefield so fresh squads can drop from Martian orbit, swap thruster fuel cells, charge their tower shields, and breach out through heavy blast doors.
- **Visual Breakdown:**
  - Low-slung fortified octagonal tactical bunker in scuffed white/cobalt plating with dark gunmetal armor ribs.
  - Tall **vertical scorched drop-pod receiving chute and hydraulic clamp cradle** bolted to the rear/side flank.
  - Open front armored blast doors revealing a warm amber-lit staging bay and concrete rollout ramp.
  - Exterior wall racks holding glowing **cyan hard-light shield cells**, twin cobalt-white thruster-fuel cylinders, bolted ammo lockers, twin amber warning beacons, and a rooftop **copper-mesh Faraday-cage dish**.
- **RTS Readability:** Asymmetric tall rear chute vs. low front ramp clearly distinguishes it from the HQ at a glance.

### 1.3 Tether-Yard Strider Gantry *(T3 Elite Production)*
- **Plate:** [vanguard_t3_strider_gantry.png](vanguard_t3_strider_gantry.png) (`1152×864`)
- **Produces:** `Valkyrie Walker` (T3 analog-wired twin-rail combat strider), `Vulcan Siege Strider` (T3 quadruped siege mortar walker — [plate](../units/vanguard_vulcan.png)) & `Argus Faraday Strider` (T3 Faraday-cage anti-swarm support walker — [plate](../units/vanguard_argus.png)).
- **Lore Rationale:** The Valkyrie evolved from heavy *Belt* asteroid-excavation frames armed with twin electromagnetic rail cannons. You don't assemble a towering analog-wired strider inside a tight infantry bunker—you rig it vertically under an open industrial hoist gantry lifted straight out of zero-G tether yards.
- **Visual Breakdown:**
  - Open-frame industrial mech gantry spanning a reinforced octagonal steel blast-grate assembly pad.
  - Twin canted A-frame hoist legs supporting an overhead yellow-black hazard-striped winch truss suspending **twin heavy linear railgun barrels** under subtle cyan diagnostic arcs.
  - Articulated yellow-gunmetal robotic welding arms folding inward, heavy coiled **analog copper power cables** lining the pad rim, base amber beacons, and a cantilevered upper armored control booth.
- **RTS Readability:** Tallest, most open-framed Vanguard structure—empty interior pad gives instant sightlines and clean forward walker exit.

---

## 2. The Axiom Collective (AI Robots)

> **Construction Mechanic — Mesh-Link Warp-In (Fire-and-Forget):** A `Fabricator Drone` walks to the site to seed a holographic compilation beacon and is **immediately released** while the building self-compiles. Non-capacitor structures (`Chassis Compiler`, `Singularity Forge`, `Axiom Sentinel`) must remain inside a friendly **Mesh-Link** build field (`Consensus Spire` 20u, `Axiom Supply Capacitor` 13u, `Siphon Pylon` 10u, Relay-form `Tessera` 12u, or `Sanctum Warden` 12u) or compilation pauses. `Axiom Supply Capacitor` can be placed anywhere to expand the field.

![Axiom Collective Buildings Lineup](../axiom_buildings_lineup.jpg)

### 2.1 Consensus Spire *(Home Base / HQ)*
- **Plate:** [axiom_hq_consensus_spire.png](axiom_hq_consensus_spire.png) (`1024×1024`)
- **Produces:** `Fabricator Drone` (workers) · Hosts global upgrades (`Weapons`, `Armor`, `Overdrive`) · Resource anchor & **Mesh-Link** nexus.
- **Lore Rationale:** Axiom operates via zero-loss algorithmic equilibrium and short-range **Mesh-Link** synchronization. Its HQ is less a shelter and more a precision command cathedral anchoring local telemetry, directing wireless `Siphon Pylon` resource streams, and projecting Charter synchronization across the basin.
- **Visual Breakdown:**
  - Broad stepped hexagonal obsidian plinth inlaid with crisp brushed-gold circuit channels and recessed glowing cyan induction rings.
  - Four sweeping symmetrical curved obsidian-and-gold structural ribs arching upward without touching at the apex.
  - Massive **levitating electric-cyan crystalline octahedron core** cradled by two intersecting counter-rotating **brushed-gold gyroscopic halo rings** studded with tiny cyan optical relay nodes.
- **RTS Readability:** Iconic symmetrical diamond-crystal silhouette—zero grime, zero exhaust, instantly readable as the Axiom central node.

### 2.2 Chassis Compiler *(T1 + T2 Production)*
- **Plate:** [axiom_t12_chassis_compiler.png](axiom_t12_chassis_compiler.png) (`1024×1024`)
- **Produces:** `Vector Drone` (T1 hover interceptor) & `Tessera` (T2 hovering command/relay frame).
- **Lore Rationale:** Both `Vector` and `Tessera` are sleek hovering precision constructs with zero legs or tread wear. Axiom doesn't stamp them through dirty doors; it laser-compiles their hulls in open air over a magnetic field pad so completed units glide straight into formation.
- **Visual Breakdown:**
  - Circular reflective black-glass hover-pad inlaid with concentric cyan rings and brushed-gold spokes.
  - Three sleek angled obsidian-and-gold prongs curving asymmetrically inward around a floating translucent **cyan holographic octahedron assembly prism**.
  - Delicate gold-tipped articulated nanite-printer arms suspended magnetically in mid-air flanking an unobstructed front **glide-out exit bay**.
- **RTS Readability:** Open tri-pillar crown with glowing ramp-tongue makes the spawn direction immediately legible.

### 2.3 Singularity Forge *(T3 Elite Production)*
- **Plate:** [axiom_t3_singularity_forge.png](axiom_t3_singularity_forge.png) (`1024×1024`)
- **Produces:** `Nanite Weaver` (T3 floating octahedral foundry-shrine that auto-prints `Razor-Mites`), `Prism Obelisk` (T3 vertical tri-stave anti-armor focusing spire — [plate](../units/axiom_obelisk.png)) & `Sanctum Warden` (T3 floating hexagonal shield-petal Mesh-Link anchor — [plate](../units/axiom_warden.png)).
- **Lore Rationale:** Because the `Nanite Weaver` is itself a levitating octahedral micro-factory wrapped in counter-rotating gyroscopes and EMP capacitors, producing one requires an orbital magnetic containment shrine capable of compressing raw Alloy, Flux, and Resonance straight into self-assembling matter.
- **Visual Breakdown:**
  - Recessed octagonal obsidian Resonance pedestal inlaid with gold geometric circuits and a bright cyan vertical forging well.
  - Twin massive interlocking tilted **brushed-gold orbital accelerator rings** suspended in mid-air, crackling with cyan plasma arcs around an empty central levitation void.
  - Four slender floating obsidian-and-gold **crystalline condenser pylons** orbiting the corners, tethered to the accelerator rings by crisp cyan energy beams.
- **RTS Readability:** Dramatic floating rings + hovering corner pylons visually mirror the `Nanite Weaver` itself, signaling T3 tech immediately.

---

## 3. The Xenovir (Deep-Space Bio-Symbionts)

> **Construction Mechanic — Pure BioBloom Growth:** All constructable Xenovir organisms (`Gestation Polyp`, `Chrysalis Pit`, `Xenovir Supply Node`, `Xenovir Spine`) sprout directly from active friendly **BioBloom** with **no `Spore Forager` required**. Permanent BioBloom radiates from operational `Brood-Ark Hearts` (20u), `Xenovir Supply Nodes` (12u), and `Bloom Tendrils` (8u), while combat units seed temporary forward bloom for offensive growth. If temporary bloom expires before completion, growth pauses until re-seeded.

![Xenovir Organisms Lineup](../xenovir_buildings_lineup.jpg)

### 3.1 Brood-Ark Heart *(Home Base / HQ)*
- **Plate:** [xenovir_hq_brood_ark.png](xenovir_hq_brood_ark.png) (`1024×1024`)
- **Produces:** `Spore Forager` (workers) · Hosts global evolutions/upgrades · Primary **BioBloom** anchor organism.
- **Lore Rationale:** The Xenovir travel across the Oort Cloud in living void-adapted bio-arks grown from comet ice and obsidian chitin—zero steel, zero welds. When they drop into a relay basin, their seed organism slams into the basalt, spreads cyan-veined mycelial **BioBloom** roots to drink nutrients from the crust, and awakens as the colony's pulsing neural heart.
- **Visual Breakdown:**
  - Wide lotus-like crown of dark violet-obsidian armored chitin ribs laced with wet sinewy organic webbing and opalescent membranes.
  - Central pulsing translucent **cyan-and-magenta bioluminescent neural sac** ringed by curling sensory filaments tipped with glowing magenta spore-nodes.
  - Spreading gnarls of **cyan-veined BioBloom mycelial roots** gripping the ground footprint.
- **RTS Readability:** Tall blooming lotus silhouette with dual cyan+magenta glow establishes the colony anchor unmistakably.

### 3.2 Chitin Gestation Polyp *(T1 + T2 Production)*
- **Plate:** [xenovir_t12_gestation_polyp.png](xenovir_t12_gestation_polyp.png) (`1024×1024`)
- **Produces:** `Nyx Lasher` (T1 four-armed ambush predator) & `Vesper Slinger` (T2 floating medusa bio-artillery).
- **Lore Rationale:** Rather than fabricating hardware, the Xenovir grow a living coral-like spawning reef tailored to two complementary organisms: overhead translucent bladders incubate buoyant medusa-like `Vesper Slingers`, while a glistening lower hatching maw births agile clawed `Nyx Lashers` directly onto the battlefield.
- **Visual Breakdown:**
  - Asymmetrical sweeping arched ridge of ribbed violet-obsidian chitin spines curving overhead like a protective ribcage.
  - **Three glowing translucent opalescent-cyan medusa gestation bladders** and pearlescent spore pods suspended organically among taut violet tendons.
  - Ribbed cyan-lit ground-level **hatching maw** anchored by wet rock-gripping chitin claws and cyan-veined BioBloom roots, with tiny bioluminescent spore-buds drifting aloft.
- **RTS Readability:** Dramatic crescent spine arch + unmistakable glowing mouth opening marks spawn direction cleanly from any RTS angle.

### 3.3 Abyssal Chrysalis Pit *(T3 Elite Production)*
- **Plate:** [xenovir_t3_chrysalis_pit.png](xenovir_t3_chrysalis_pit.png) (`1152×864`)
- **Produces:** `Maw Leviathan` (T3 horned magenta siege titan), `Veil Cantor` (T3 serpentine membrane-sail Bio-Choir support — [plate](../units/xenovir_cantor.png)), and `Umbra Bombard` (T3 hexapod dorsal-mortar siege crawler — [plate](../units/xenovir_bombard.png)).
- **Lore Rationale:** A towering bio-titan capable of triggering `Bio-Nova` shockwaves requires far more biomass, pressure, and heat than a surface polyp can safely hold. The Xenovir split the ground open into a living subterranean crater-womb laced with pressurized magenta marrow—cultivating the Leviathan beneath taut umbilical webbing until it crawls upward through parted chitin ramp-jaws.
- **Visual Breakdown:**
  - Wide sunken circular crater-womb ringed by a menacing jagged crown of curved **violet-obsidian horn-ribs** (echoing the Maw Leviathan's horned crest) laced with glowing **pressurized magenta fissures**.
  - Churning central **magenta-and-cyan amniotic emergence pool** crossed by thick taut pulsing umbilical tendons.
  - Parted front **chitinous ramp-jaws** angling cleanly down into the glowing pit like a beast-gate ready for a titan to emerge.
- **RTS Readability:** Low, wide volcano-jaw footprint radiating intense magenta pressure—completely distinct from the tall lotus HQ and arched cyan Polyp.
