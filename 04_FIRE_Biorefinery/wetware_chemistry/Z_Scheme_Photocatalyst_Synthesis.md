# 🔥 Ag/WO₃ Photocatalytic Coupling and CO Fermentation
**Replacement version of the protocol — Module IV (FIRE)**

> **Reviewed and corrected by Claude on 27 December 2026, at Xavier Callens's
> request. The home-build assembly protocol is withdrawn** — see §1 for the
> reasoning and §5 for what remains feasible. The scientific content of the
> previous version is kept, with the yield figures corrected against the
> Wood–Ljungdahl stoichiometric ceilings (§2).

> [!CAUTION]
> **The home-build assembly protocol is withdrawn.** The scientific content is
> kept and corrected. The reasons are in §1, which is at the top of this file
> on purpose: a reader who takes up a protocol without reading the annexes is
> exactly the reader it has to protect.
>
> What is withdrawn: sealing the coated reactor, plumbing the WATER module's
> exhaust into it, and feeding its output into a *Clostridium* bioreactor.
> What is kept: the synthesis of the catalyst as a measurable object (§5.2),
> the literature review (§4), and two coupling experiments that make no carbon
> monoxide (§5.1, §5.3).

---

## 1. Why this build is not made at home

The photocatalysis → gas fermentation route is a genuine research avenue. It
is run industrially — LanzaTech operates it on steel-mill off-gas at
commercial scale. It does not transpose to a home workshop, and the previous
version of this file proposed a dangerous build. Four reasons, in order of
severity.

### (a) Carbon monoxide is the intermediate, not a by-product

This is the point that decides it. The whole chain consists of making CO,
circulating it, and recycling the unconsumed gas — that is, cycling carbon
monoxide round a room, continuously, by design.

CO is colourless, odourless and tasteless, and causes no warning irritation.
There is no sensory cue at any concentration. It kills between 400 and 800 ppm
in a few hours, and faster above that.

**A CO detector is necessary and is not sufficient.** The previous version's
mitigation was "do not operate indoors without an active residential CO
detector". A detector is the right instrument for a process that might leak;
it is not an adequate control for a process whose purpose is to produce the
gas. A domestic alarm typically sounds at 50 ppm after an hour, is designed for
an intermittent appliance fault, and tells you only that you are already in it.

### (b) CO/H₂ mixtures are flammable

The lower explosive limit is **12.5 %** for carbon monoxide and **4 %** for
hydrogen. A 1 L wide-mouth mason jar has no working pressure rating, and
silicone tubing of the kind specified for the gas lines is not rated for a
combustible gas. Nothing in the previous version's gas path was
explosion-proof or pressure-rated.

### (c) A rich anaerobic culture at 37 °C is not sterilised in a pressure cooker

A yeast-extract medium incubated anaerobically at 37 °C from an imprecise
inoculum is a **selective enrichment for clostridia broadly**, not only for the
organism you intended. *C. autoethanogenum* is harmless. Other members of the
genus are not, and a contamination is not visible.

### (d) The benefit is nil, which makes the risk pointless rather than arguable

Not "small relative to the risk" — nil at this scale. See §2 and §3. A build
that produces an unmeasurable quantity of fuel while maintaining continuous CO
production in a room is not a trade-off; there is nothing on the other side of
it.

---

## 2. Stoichiometric ceilings on the Wood–Ljungdahl pathway

The Wood–Ljungdahl pathway sets a hard ceiling. With CO as the sole carbon and
electron source, part of the carbon is **necessarily** re-emitted as CO₂ to
supply the electrons — the biological water-gas shift. The maxima follow from
the balance equations, and no strain, engineered or not, exceeds them.

| Balance equation | Stoichiometric maximum |
|---|---|
| 4 CO + 2 H₂O → CH₃COOH + 2 CO₂ | **0.54 g acetate / g CO** |
| 6 CO + 3 H₂O → C₂H₅OH + 4 CO₂ | **0.27 g ethanol / g CO** |
| 12 CO + 5 H₂O → C₄H₉OH + 8 CO₂ | **0.22 g butanol / g CO** |

A note on a claim that circulates with this material: a "maximum theoretical
yield of 4 moles of acetate per mole of CO", attributed to *Acetobacterium
woodii*, is the stoichiometry **inverted**. The balance gives 1 mole of acetate
per 4 moles of CO — 0.25, sixteen times less. Any figure of 0.2 to 0.3 g
ethanol per g CO offered as an "estimated real" yield therefore sits at or
above the absolute theoretical limit of 0.27, which is what a real process
approaches and does not reach.

These ceilings rise if H₂ is co-fed, because hydrogen supplies electrons
without sacrificing carbon. That is how industrial syngas processes work. It
also adds hydrogen to the risk balance in §1(b), and it changes nothing in §3.

> **Consistency note.** The inflated yields corrected above are **not** present
> in this repository, and this file never stated them. They belong to a
> companion document. The ceilings are reproduced here because they are the
> useful part, and because anyone arriving from that document should find the
> correction. This repository's own digital twin already uses the correct
> figure: `factory_mdo_model.py` applies `0.27 kg ethanol per kg CO` against
> the 6 CO balance, and `clostridium_flux.py` weights CO demand as
> `ethanol×6 + butanol×12 + acetate×4`. Both agree with the table.

---

## 3. What an Ag/WO₃ photocatalyst actually produces

Published activities for CO₂ photoreduction to CO on tungstates are counted in
**micromoles per gram of catalyst per hour** — a few units to a few hundred in
the best reported cases, often under concentrated light and with a sacrificial
electron donor.

Take the 0.5 g of Ag/WO₃ that the previous version painted onto the walls of a
1 L jar, and grant it a very favourable 1,000 µmol/g/h:

| Assumption | CO produced | Ethanol at the 0.27 ceiling |
|---|---|---|
| 0.5 g catalyst, 1,000 µmol/g/h (**very favourable**) | 0.34 g CO/day | ~90 mg/day |
| 0.5 g catalyst, 1–10 µmol/g/h (**realistic for an artisanal chemical-reduction synthesis**) | 0.3–3 mg CO/day | ~0.1–1 mg/day |

For comparison, 10 g of catalyst immobilised in alginate at the same favourable
1,000 µmol/g/h would give about **6.7 g of CO per day**. Immobilisation in
alginate pulls that down further: the gel absorbs part of the light and limits
gas diffusion to the catalyst surface.

A realistic activity for a synthesis of this kind is **two to three orders of
magnitude** below the favourable figure. So the build would produce a quantity
of biofuel not measurable without laboratory analytics, while maintaining
continuous carbon monoxide production in a room.

**That ratio, and not the scientific principle, is what condemns the domestic
protocol.**

---

## 4. The scientific content, kept

This part remains valid and is worth keeping as a literature review.

### Strains

- ***Clostridium autoethanogenum*** — the best characterised. Tolerates up to
  100 % CO in the gas phase; engineered strains direct flux towards ethanol.
- ***Acetobacterium woodii*** — produces almost exclusively acetate, grows at
  neutral pH.
- ***Eubacterium limosum*** — gives acetate and butyrate, withstands
  partial-pressure swings.
- ***Clostridium carboxidivorans*** — produces butanol and hexanol directly
  from CO. Consortia with ***C. kluyveri*** extend the chains to caproate by
  reverse β-oxidation.

The usual conditions — **37 °C, pH 5.8 to 6.4**, yeast-extract medium with B
vitamins — were correctly reported in the previous version.

### The metabolic pathway

Wood–Ljungdahl is the least ATP-costly carbon fixation known. That explains
both its industrial interest and its narrow energy margins: acetogens work near
thermodynamic equilibrium, and pH genuinely does act there as a switch between
acetate and solvent production.

### What the review lacks, and should gain if it is published

- **CO mass transfer**, which is the real limiting factor of these
  fermentations. CO is roughly 30 to 50 times less soluble in water than CO₂ (Henry's law at 25 °C: about 9.5e-4 against 3.4e-2 mol L⁻¹ atm⁻¹), so gas-liquid transfer,
  not biology, usually sets the rate.
- **Separation.** Ethanol diluted to a few g/L costs more to concentrate than
  it is worth. Any yield figure that ignores the distillation energy is not an
  energy balance.

---

## 5. What remains feasible at small scale

Three routes keep the coupling idea without making carbon monoxide.

### 5.1 Acetate as an input, bought rather than produced — **the experiment to run**

The best idea in the previous version was its final move: feeding the residual
acetate to the algae. *Chlorella* grows mixotrophically on acetate. That can be
demonstrated with **commercial sodium acetate**, with no toxic gas at any
point, and measured simply by optical density — which this project already has
instrumentation for.

### 5.2 Photocatalysis alone, as an object of measurement

Synthesising the Ag/WO₃ and measuring its activity is an honest subject,
provided it is measured in micromoles in a small closed volume, with laboratory
analysis, and **no fermenter downstream**. The synthesis in §6 is retained for
this purpose and this purpose only.

### 5.3 Fermentation on a sugar substrate

If the aim is to watch an ABE fermentation work, it runs on glucose with the
same solventogenic strains, with no toxic gas phase.

---

## 6. Retained synthesis — catalyst only, no reactor

Retained under §5.2: the synthesis of the powder, for characterisation. The
coating and assembly steps of the previous version are withdrawn.

### ⚠️ Synthesis hazards

These are hazards of the bench work itself and are unchanged from the previous
version:

1. **Hydrochloric Acid (HCl):** Used during synthesis. Emits corrosive fumes.
   Use a fume hood, or work outdoors with an appropriate respirator.
2. **Silver Nitrate (AgNO₃):** Corrosive, and will heavily stain skin on UV
   exposure. Nitrile gloves required.
3. **Methanol:** Flammable and toxic by ingestion, inhalation and skin contact.
   Keep away from the hot plate; it is used here as a sacrificial hole
   scavenger and a final wash.
4. **UV lamp (365 nm):** Eye and skin hazard. Do not look at the source; screen
   the irradiated beaker.

### Chemicals

1. **Sodium Tungstate Dihydrate (Na₂WO₄·2H₂O)** — precursor for the
   semiconductor lattice.
2. **Hydrochloric Acid (HCl)**, 3 M — precipitates the tungstic acid.
3. **Silver Nitrate (AgNO₃)**, reagent grade (> 99 %) — the Z-scheme bridge.
4. **Methanol (CH₃OH)** — sacrificial hole scavenger during photodeposition.
5. **Deionised (DI) water.**

### Equipment

- Magnetic stirrer with hot plate
- Precision scale (± 0.01 g)
- Standard glass beakers
- Centrifuge, or filtration
- UV lamp (365 nm)

### Step 1: Precipitation of the WO₃ semiconductor matrix

1. Dissolve 3.3 g of sodium tungstate in 100 mL of DI water. Stir until
   completely clear.
2. **Fume hood or outdoors:** add 3 M HCl drop by drop into the stirring
   solution. A pale yellow precipitate forms as the tungstate converts to
   tungstic acid/hydrate.
3. Continue to pH ≈ 1.0.
4. Heat to 90 °C for 4 hours, stirring. The yellow precipitate deepens in
   colour.
5. Turn off the heat and let the yellow WO₃ settle.
6. Wash three times: decant, add fresh DI water, stir, settle (or centrifuge at
   4,000 rpm). Use methanol for the final wash to speed drying.
7. Dry at 80 °C overnight.

### Step 2: Z-scheme photodeposition of Ag nanoparticles

1. Disperse 1.0 g of the dry WO₃ into 100 mL of DI water with 10 mL of
   methanol. The methanol consumes the photogenerated holes, so the electrons
   are dedicated to reducing the silver.
2. Stir in the dark for 30 minutes to reach adsorption equilibrium.
3. In the dark, add 0.05 g of AgNO₃.
4. Irradiate with the UV lamp for 1 to 2 hours while stirring. The suspension
   shifts from yellow to greyish-yellow as nanoscale silver deposits onto the
   WO₃ facets.
5. Wash, centrifuge or filter, and dry the greyish-yellow Ag/WO₃ at 80 °C
   overnight.

### Characterisation, not installation

The product is a powder to measure, not a reactor coating. Useful measurements
without a fermenter: diffuse-reflectance UV-vis for the band edge, XRD for the
monoclinic WO₃ phase and the Ag reflections, and — the one that matters here —
CO evolution in a small sealed volume under defined illumination, quantified by
gas chromatography and reported in **µmol g⁻¹ h⁻¹**. §3 is what that number
should be compared against.

---

## Withdrawn from the previous version

| Withdrawn | Why |
|---|---|
| Step 3, painting the catalyst onto the interior of a mason jar | Builds the CO generator |
| "Final Initialization": gas-tight lid, silicone tube from the WATER module in, second tube to the *Clostridium* bioreactor | Circulates carbon monoxide through an unrated gas path in an occupied space (§1a, §1b) |
| "DO NOT operate or test this reactor indoors without an active residential CO detector" as the controlling mitigation | A detector is necessary and not sufficient for a process that generates CO continuously by design (§1a) |
| Operating the downstream *Clostridium* culture | Anaerobic yeast-extract enrichment at 37 °C selects clostridia broadly (§1c) |
