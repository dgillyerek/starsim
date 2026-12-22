# StarSim — Harvester Resource-Gathering Specification (`HARVESTING.md`)

> Companion specification to [ART_BIBLE.md](../ART_BIBLE.md), [BUILDINGS.md](../buildings/BUILDINGS.md), and [STORY.md](../../../STORY.md). Covers **9 faction × resource harvesting methods** (3 races × 3 resources), detailing how each race's worker extracts, contains, and transports **Ferrite Alloy**, **Plasma Flux**, and **Resonance Crystal**.

![Harvester Resource-Gathering Lineup](../harvesting_lineup.jpg)

---

## Overview Table

| Faction / Harvester | Ferrite Alloy *(Base Metal)* | Plasma Flux *(Energy Vent)* | Resonance Crystal *(Exotic Tier)* |
|---|---|---|---|
| **Vanguard Coalition** (`Scavenger Rig`) | **Mechanical Excavation** — hydraulic rock-drill into open dump hopper ([plate](vanguard_harvest_ferrite.jpg)) | **Geothermal Siphon** — bolted bell shroud & hoses feeding frosted cryo-tank ([plate](vanguard_harvest_plasma.jpg)) | **Air-Gapped Faraday Containment** — copper-coil pincer & cutter feeding Faraday mesh cage ([plate](vanguard_harvest_resonance.jpg)) |
| **The Axiom Collective** (`Fabricator Drone`) | **Molecular Deconstruction** — twin cyan laser planes streaming golden micro-cubes into intake & halo ([plate](axiom_harvest_ferrite.jpg)) | **Electromagnetic Induction Funnel** — concentric cyan rings drawing helical plasma vortex upward ([plate](axiom_harvest_plasma.jpg)) | **Phase-Locked Harmonic Extraction** — wireframe containment cradle + spire-to-octahedron beam ([plate](axiom_harvest_resonance.jpg)) |
| **The Xenovir** (`Spore Forager`) | **Corrosive Bio-Acid Digestion** — teal enzymes melting ore into amber slurry; abdomen glows gold ([plate](xenovir_harvest_ferrite.jpg)) | **Living Gill-Vent Siphon** — flared neck gills inhaling swirling cyan plasma; pressurized cyan sacs ([plate](xenovir_harvest_plasma.jpg)) | **Bio-Harmonic Mycelial Latching** — glowing tendrils wrapping spire; dorsal spines resonate violet *(plate pending)* |

---

## 1. Vanguard Coalition — `Scavenger Rig`

> Grounded, bolted, air-gapped industrial hardware retrofitted in the field for each resource class. Shuttles cargo physically back to the `Ares Drop-Lander` HQ.

### 1.1 Ferrite Alloy — *Mechanical Excavation*
![Vanguard Scavenger harvesting Ferrite Alloy](vanguard_harvest_ferrite.jpg)
- **Plate:** [vanguard_harvest_ferrite.jpg](vanguard_harvest_ferrite.jpg)
- **Lore Rationale:** Pure brute-force asteroid-mining engineering adapted from *Belt* excavation rigs. Raw bronze-gold Ferrite Alloy ore is sheared free with a hardened hydraulic drill bit and hauled in the open steel dump hopper.
- **Tool & Cargo Retrofit:** Default articulated front hydraulic boom armed with a spinning conical cyan-tipped rock drill; open rear dump bed filled with jagged burnished bronze-gold ore blocks glowing faintly with residual heat.
- **Visual Breakdown:** Scuffed matte ceramic-white armor, weathered cobalt stripes, yellow-black hazard chevrons, twin amber roof beacons glowing brightly, hot amber-orange spark shower and basalt chips blasting from the drill face.
- **In-Game VFX / Attachment Spec:** Faceted bronze-gold ore cluster (`0xd99234`, metallic `0.75`, faint amber emissive) inside the rear dump bed + glowing cyan drill tip at the front boom. `HarvestPulse` fires an amber-orange spark shower at the ore face with a brief cyan drill flash.

### 1.2 Plasma Flux — *Field-Retrofitted Geothermal Siphon*
![Vanguard Scavenger harvesting Plasma Flux](vanguard_harvest_plasma.jpg)
- **Plate:** [vanguard_harvest_plasma.jpg](vanguard_harvest_plasma.jpg)
- **Lore Rationale:** You cannot shovel boiling geothermal plasma into an open dump bed. Vanguard crews swap the drill head for a bolted bell-shaped thermal capture shroud and run pressurized heat-shielded hoses over the roll cage into a field-mounted cryo-tank.
- **Tool & Cargo Retrofit:** Bolted steel thermal-capture bell clamped directly over the cratered basalt geyser lip; thick corrugated insulated hoses routed over the cab roll cage; cylindrical frosted steel cryo-containment tank with brass valves, round analog pressure gauge, and reinforced electric-cyan sight-glass slits seated in the dump bed.
- **Visual Breakdown:** Pale ice-cyan frost rimming the tank valves and geyser lip, wispy cyan plasma vapor leaking around the bell seal, glowing cyan hairline fractures radiating across the volcanic basalt.
- **In-Game VFX / Attachment Spec:** Frosted steel cryo-cylinder (`0x8ea6b8`) with electric-cyan sight-glass strip (`0x30d8ff`) in the dump bed + dark arched siphon pipe over the cab + lowered bell shroud at the front boom while actively siphoning. `HarvestPulse` emits a soft cyan steam ring, rising vapor sparks, and a faint cyan pulse tracer from crater to tank.

### 1.3 Resonance Crystal — *Air-Gapped Faraday Containment & Harmonic Shearing*
![Vanguard Scavenger harvesting Resonance Crystal](vanguard_harvest_resonance.jpg)
- **Plate:** [vanguard_harvest_resonance.jpg](vanguard_harvest_resonance.jpg)
- **Lore Rationale:** Following *Era III*'s air-gapped survival doctrine, Vanguard handles levitating harmonic crystals inside raw **copper-mesh Faraday cages** to dampen electromagnetic arcs and prevent runaway interference with analog cab electronics.
- **Tool & Cargo Retrofit:** Front hydraulic boom swapped to a rugged copper-coil Faraday grappling pincer paired with a cyan plasma-cutter tip shearing a floating shard free; bolted industrial copper-mesh Faraday containment cage mounted inside the dump bed holding hovering vivid-magenta crystal shards.
- **Visual Breakdown:** Vivid magenta-amethyst glow reflecting across the scuffed white armor and hazard chevrons, crackling purple-violet arcs between the sheared shard and levitating central spire, crisp cyan pinpoint flash at the cutter tip.
- **In-Game VFX / Attachment Spec:** Copper-bronze wireframe Faraday cage (`0xb86f3c`) enclosing floating vivid-magenta crystal prisms (`0xe04dff`) in the dump bed + copper-coil grapple ring at the front boom while actively shearing. `HarvestPulse` emits a crisp cyan cutter flash, crackling magenta grounding tracer, and violet sparks.

---

## 2. The Axiom Collective — `Fabricator Drone`

> Surgical, zero-grime, frictionless levitation. Extracts via precision energy fields and deploys wireless `Siphon Pylon` structures (`35A`) beside resource nodes while continuing to project active harvesting beams/fields when parked nearby.

### 2.1 Ferrite Alloy — *Molecular Deconstruction & Magnetic Stream Transfer*
![Axiom Fabricator harvesting Ferrite Alloy](axiom_harvest_ferrite.jpg)
- **Plate:** [axiom_harvest_ferrite.jpg](axiom_harvest_ferrite.jpg)
- **Lore Rationale:** Rather than chipping rocks violently, Axiom slices raw metallic ore along molecular fault planes with precision cyan laser lattices and magnetically lifts the refined atoms straight into storage.
- **Field / Extraction Mechanism:** Twin three-pronged obsidian-and-gold emitter arms converge crisp electric-cyan laser lines onto the ore mound; an orderly glowing stream of burnished-gold micro-cubes and metallic dust lifts into the ventral crystal intake and forms a neat golden orbiting halo around the dorsal gyroscope ring.
- **Visual Breakdown:** Zero smoke, zero dirt, zero exhaust—surgical obsidian plating, crisp beveled brushed-gold trim, pristine cyan glow contrasting against warm burnished gold ore particles.
- **In-Game VFX / Attachment Spec:** Orbiting ring of 6 tiny golden metallic cubes (`0xebaa3c`, emissive `0x9c6112`) circling the dorsal gyroscope (`y ≈ 0.92`). `HarvestPulse` renders twin converging electric-cyan laser cutting tracers + a golden particle stream rising back toward the drone.

### 2.2 Plasma Flux — *Electromagnetic Induction Funnel*
![Axiom Fabricator harvesting Plasma Flux](axiom_harvest_plasma.jpg)
- **Plate:** [axiom_harvest_plasma.jpg](axiom_harvest_plasma.jpg)
- **Lore Rationale:** Axiom harnesses chaotic volcanic plasma vents without physical contact, projecting stacked concentric induction rings to compress rising plasma vapor into a frictionless laminar helix.
- **Field / Extraction Mechanism:** Hovering directly over the boiling crater throat, the Fabricator projects three concentric electric-cyan containment rings between the geyser and its ventral crystal pod, pulling a tight symmetrical helical cyan plasma vortex straight into its dorsal octahedron.
- **Visual Breakdown:** Symmetrical vertical silhouette framing the crater directly beneath the drone, brilliantly supercharged cyan dorsal crystal casting crisp cool reflections along the obsidian facets and gold trim.
- **In-Game VFX / Attachment Spec:** Two glowing additive electric-cyan torus induction rings (`0x32e6ff`) pulsing beneath the ventral intake (`y ≈ 0.16..0.34`). `HarvestPulse` renders stacked concentric cyan induction rings + a bright cyan vortex core beam from crater to drone.

### 2.3 Resonance Crystal — *Phase-Locked Harmonic Resonance Extraction*
![Axiom Fabricator harvesting Resonance Crystal](axiom_harvest_resonance.jpg)
- **Plate:** [axiom_harvest_resonance.jpg](axiom_harvest_resonance.jpg)
- **Lore Rationale:** Resonance Crystals shatter under clumsy mechanical pressure. Axiom phase-locks its dorsal octahedral crystal to the spire's native frequency, siphoning raw harmonic energy directly while cradling loose floating splinters inside geometric wireframe cages.
- **Field / Extraction Mechanism:** Twin emitter arms project delicate golden-cyan geometric wireframe containment beams cradling floating magenta crystal splinters; taut magenta-and-cyan harmonic filaments bridge directly from the levitating central spire into the spinning dorsal octahedron.
- **Visual Breakdown:** Striking bi-color cyan-and-magenta prism refraction against the pristine obsidian-and-gold hull; zero fracture debris.
- **In-Game VFX / Attachment Spec:** Delicate golden-cyan wireframe octahedron cradling a floating vivid-magenta crystal shard (`0xe04dff`) in front of the twin emitter arms (`x ≈ 0.56, y ≈ 0.44`). `HarvestPulse` emits twin golden-cyan wireframe tracers + a taut magenta-cyan harmonic beam straight into the dorsal octahedron (`z + 0.95`).

---

## 3. The Xenovir — `Spore Forager`

> Purely organic chitin, wet tissue, corrosive enzymes, and bioluminescence—**zero metal, zero hoses, zero machinery**. Roots living `Bloom Tendril` organisms (`25A`) beside resource nodes and tends them for a `+40%` symbiosis bonus while visibly feeding on the node.

### 3.1 Ferrite Alloy — *Corrosive Bio-Acid Digestion & Mineral Ingestion*
![Xenovir Forager harvesting Ferrite Alloy](xenovir_harvest_ferrite.jpg)
- **Plate:** [xenovir_harvest_ferrite.jpg](xenovir_harvest_ferrite.jpg)
- **Lore Rationale:** The Xenovir digest raw metals biologically. A `Spore Forager` secretes pressurized corrosive teal-cyan enzymes directly onto Ferrite Alloy veins, liquifying bronze-gold ore into bio-available mineral slurry stored inside its translucent abdomen sacs.
- **Visual Breakdown:** Six clawed violet-obsidian chitin legs braced firmly around the basalt base; curved cyan-tipped serrated mandibles clamped onto a raw ore block; bubbling luminous teal-cyan enzyme steam melting bronze metal into dripping molten-amber slurry; bulbous rear abdomen sacs visibly swollen and shifting from resting teal to a glowing **amber-gold-and-teal gradient**.
- **In-Game VFX / Attachment Spec:** Glowing translucent abdomen sac cluster shifts to warm amber-gold (`0xf2a93b`, emissive `0xd97d1a`, swollen scale `1.12`). `HarvestPulse` emits a bubbling teal-cyan corrosive ring (`0x28f0c8`) at the ore base + molten amber-gold splash sparks (`0xffaa2b`).

### 3.2 Plasma Flux — *Living Gill-Vent Siphon*
![Xenovir Forager harvesting Plasma Flux](xenovir_harvest_plasma.jpg)
- **Plate:** [xenovir_harvest_plasma.jpg](xenovir_harvest_plasma.jpg)
- **Lore Rationale:** Void-adapted Xenovir organisms metabolize ionized gases directly through specialized thoracic gill-vents, drinking boiling plasma vapor from geothermal fissures to pressurize their bioluminescent sacs.
- **Visual Breakdown:** Straddling the cracked basalt crater rim, the Forager flares ribbed glowing electric-cyan gill-vents along its neck and thorax while inhaling swirling streams of cyan plasma vapor; magenta dorsal spines crackle faintly with cyan-magenta static arcs; bulbous rear abdomen sacs bloat brightly with pressurized **electric-cyan** plasma gas.
- **In-Game VFX / Attachment Spec:** Translucent abdomen sac cluster shifts to bright pressurized electric-cyan (`0x30e8ff`, emissive `0x1ac8ff`, swollen scale `1.18`) with flared cyan thoracic gill glow. `HarvestPulse` renders an inward-drawn electric-cyan vapor tracer from crater to Forager head + crackling cyan-magenta static sparks above the carapace.

### 3.3 Resonance Crystal — *Bio-Harmonic Mycelial Latching*
- **Plate:** *Pending generation — image generation quota exceeded (`RESOURCE_EXHAUSTED`, HTTP 429). Concept slot reserved in the bottom-right corner of [harvesting_lineup.jpg](../harvesting_lineup.jpg).*
- **Lore Rationale:** Rather than breaking harmonic crystals, the Xenovir tune into them. A `Spore Forager` extends translucent bioluminescent mycelial tendrils from beneath its maw, wrapping floating crystal splinters and absorbing exotic resonance straight along its curved dorsal spines into its abdomen.
- **Planned Visual Breakdown:** Reared slightly against the fractured obsidian base of the Resonance Crystal formation, curved cyan-tipped mandibles and delicate glowing tendrils embracing the levitating vivid-magenta spire; crackling magenta-violet harmonic arcs jumping along ribbed violet-obsidian carapace to flaring dorsal magenta spines; translucent abdomen sacs pulsing intensely with **vivid magenta-amethyst** energy and suspended violet bio-pearls.
- **In-Game VFX / Attachment Spec:** Translucent abdomen sac cluster shifts to vivid magenta-amethyst (`0xe04dff`, emissive `0xc832ff`, swollen scale `1.14`) with a subtle dorsal magenta flare. `HarvestPulse` emits two flickering vivid-magenta bio-harmonic tendril tracers (`0xe04dff` & `0xaa44ff`) + a violet resonance ring around the Forager.
