# The Symbiotic Factory (OS-WEFC)

**An exploratory, open-source design study of a closed-loop Water–Energy–Food–Carbon biorefinery — and a digital twin whose job is to find out whether it works.**

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Design Gates](https://img.shields.io/badge/Design_Gates-0_of_6_pass-critical.svg)](software_and_ai/digital_twin/SIMULATION_REPORT.md)
[![Status](https://img.shields.io/badge/Status-exploratory%3A_nothing_built-lightgrey.svg)](#status-exploratory)
[![Contributions](https://img.shields.io/badge/Contributions-wanted-brightgreen.svg)](.github/CONTRIBUTING.md)

## Status: exploratory

Nothing in this repository has been built. Nothing in it has been validated
against hardware or against an experiment. No module has been assembled, no
firmware has been run on a board, no char has been made and no algae have been
grown. What exists is a set of mechanical and chemical design documents, an
ESP32 firmware tree, and a digital twin — a few thousand lines of Python that
evaluates the design's own physics and reports where it fails.

It fails comprehensively. The design gate run ends on the line **"The design is
NOT cleared for physical construction"** with **6 of 6 gates failing**, and no
threshold has ever been moved to make one pass:

```bash
cd software_and_ai/digital_twin && python check_gates.py   # exits 1
```

```
  ❌ FAIL  Systemic EROI > 3.5 (flowsheet design point)     0.03
  ❌ FAIL  Biochar O:C < 0.2 at 500 °C                   0.247
  ❌ FAIL  HX thermal recovery > 85% (baseline)          25.2%
  ❌ FAIL  Net CO2 < 0 at 19.6 g/kWh                     +0.36
  ❌ FAIL  Shear question decidable (trichome length measured)   ABSENT
  ❌ FAIL  Char characterised (O:C measured for this feedstock)   ABSENT
```

That is the point of publishing it. A design study earns nothing by announcing
that it works; it earns something by stating precisely which of its own
assumptions it has already destroyed, and what measurement would settle each of
the rest. This README is organised around that: what the twin **refutes**, what
is still only **measurable**, where the repository **disagrees with itself**,
and what a contributor can pick up.

**Do not build from these numbers.** Read [SAFETY.md](./SAFETY.md) before
touching any hardware or chemistry here; one protocol (the carbon-monoxide
step, §2) is withdrawn outright and must not be built or operated.

---

## What the simulations refute

These are the repository's own results, produced by the code in it. Each one
contradicts something an earlier revision of this project asserted.

**The Ag/WO₃ CO-to-ethanol step is off by five to eight orders of magnitude.**
Published photoreduction activities are reported *per gram of catalyst per
hour*. The flowsheet's 0.437 kg/h of ethanol needs ~1.6 kg/h of CO, which at the
best Z-scheme WO₃ activity in the literature (145 µmol·g⁻¹·h⁻¹) requires **393
kg of catalyst**; at pristine WO₃, 21,920 kg. The protocol specified **0.5 g**.
The ethanol stream is therefore now credited as **zero**, not as "30% of exhaust
CO₂" — a factor that had no source and the wrong dimensions.
→ `software_and_ai/digital_twin/00_Orchestrator/photocatalysis.py`,
`04_FIRE_Biorefinery/wetware_chemistry/Z_Scheme_Photocatalyst_Synthesis.md`.
The garage-scale CO build is **withdrawn on safety grounds**: see
[SAFETY.md](./SAFETY.md) §2.

**Struvite cannot close the nitrogen loop.** Struvite is MgNH₄PO₄·6H₂O — one
nitrogen per phosphorus — while the culture needs sixteen (Redfield). So
struvite recovery covers at most **6.25%** of the nitrogen demand at *any*
recovery efficiency, against a previously published 24.5% closure. And since
nothing in this repository models precipitation at all, the honest figure today
is **0.8%** for both nitrogen and phosphorus: the old 24.5% and 88.6% came from
coefficients multiplied into the aqueous stream with no recovery step anywhere.
→ `02_WATER_Simulations/nutrient_recovery.py`.

**The lighting load was understated by three orders of magnitude.** The EROI
gate used to read 3.75 and pass. That rested on a 200 W asserted LED load where
the photon budget needs **713 kW** at the flowsheet setpoints (807 kW at the
MDO's optimum). The load is now derived from the photon budget rather than
asserted, and EROI falls to **0.0328**.
→ `00_Orchestrator/energy_carbon.py`, `00_Orchestrator/eroi.py`.

**Biomass was inflated 3.4× by an inverted ratio.** The flowsheet produced 1.8
kg of dry biomass per kg of CO₂ fixed. That is the ratio upside down: dry algal
biomass is ~50.5% carbon, so 1 kg of CO₂ yields **0.54 kg** of biomass. Biomass
is now derived from a carbon balance and every block reports its mass residual.
→ `00_Orchestrator/factory_mdo_model.py:168-173`.

**The dielectric correlation was applied outside its range.** The old model used
a 0–100 °C fit at 300 °C and returned εᵣ = 57.7, missing the organic-solvent
transition that is the entire thermodynamic basis for HTL. Tabulated IAPWS data
gives ≈20.7. The same fix exposed a second error: at the documented 15 MPa,
water **boils at 342 °C**, so the 370 °C setpoint holds steam (εᵣ ≈ 1.5) and
needs ≥ 21 MPa.
→ `04_FIRE_Simulations/htl_subcritical.py`.

**The heat exchanger is worse than documented, and 85% is unreachable by
length.** `U` is now computed from the geometry and flow rather than asserted at
150 W/(m²·K); it comes out at **87 W/(m²·K)**, and baseline recovery at 2 m is
**25.2%**, not the 39% the old asserted `U` gave. The shortest tube reaching the
85% gate is **28.04 m** — 14× the baseline — and even that overshoots to 89.0%,
because the target falls inside a correlation discontinuity where the cold side
crosses Re = 3000. **No length yields exactly 85%.** Nor does heat recovery
rescue EROI: at a 107× shortfall the gate is *not reachable by recovery alone*,
so `recovery_needed_for_gate()` returns `None`.
→ `04_FIRE_Simulations/heat_exchanger_model.py`.

**Several "solver" scripts never call the solver they are named after.** The
modules credited to Cantera, COBRApy, IDAES and MEEP import none of them; they
are hand-fitted algebraic correlations in numpy, several centred on the very
setpoints they appear to validate (the *Clostridium* pH table is two Gaussians
centred on pH 5.8 and 6.4). The LED-frequency curve rises monotonically and is
then clipped, so it has **no interior optimum** — its "best" frequency is always
the top of whatever range you sweep. Those pins have been removed from
`requirements.txt` rather than left implying an engine that is not there.
→ [SIMULATION_REPORT.md § known defects](software_and_ai/digital_twin/SIMULATION_REPORT.md#known-defects).

**The char may not be recalcitrant, and it has never been measured.** Gate 2
reports O:C = 0.247 at the 500 °C setpoint against a 0.2 threshold — but that
0.247 comes from a curve whose shape belongs to *lignocellulosic* biochar, while
this kiln is fed hydrochar from the HTL of microalgae, and the nearest measured
**algal** char at 500 °C is **0.632**, 2.6× higher
([Amrullah et al. 2022](https://doi.org/10.3390/su14063233)). Gate 6 fails
because nobody has run an elemental analysis on the char *this* kiln makes. The
IPCC 2019 Refinement also keys permanence on H:C_org, not O:C, and this twin
computes neither H:C nor organic carbon.

**Under review:** whether the code should refuse to return a permanence fraction
at all is the subject of open
[PR #11](https://github.com/xaviercallens/symbioticfactory/pull/11), which
argues that the thresholds previously attributed to IPCC 2019 look like the
European Biochar Certificate's, and that the measured H:C puts this char above
both bands. On `main` today, `energy_carbon.py` still returns
`BIOCHAR_PERMANENCE_FRACTION`. **The question is open**; this README does not
pre-empt it.

**There is no light-transfer model in this twin, and the growth model it has is
off by one to two orders of magnitude.** `chlorella_flux.py` is a hand-fitted
algebraic model, and its own docstring says so: the productivity it reports
(~42 g/L/day) is *"one to two orders of magnitude above measured Chlorella
values (typically 0.5–2 g/L/day), so treat it as a relative trend at best"*
(`05_WETWARE_Simulations/chlorella_flux.py:45-51`). There is no radiative
transfer anywhere in the twin: `a_light`, the specific illuminated area that
governs a photobioreactor's light-limited ceiling, does not appear in this
repository at all, and neither does any validated light-transfer formulation.
That is the single largest hole in the model, and closing it is the
**first-order contribution task** below.

Open [PR #16](https://github.com/xaviercallens/symbioticfactory/pull/16) is
building a staged photobioreactor twin in that direction, validated against
published points. It is not on `main`; read the PR rather than this README for
what it does.

**The carbon sign turns on the lighting chain, not on the grid.** Gate 4 fails
at +0.36 kg CO₂e per kg of dry biomass on RTE's 19.6 gCO₂e/kWh French
production grid — a net **source** at 1.19×. Break-even at the default
parameters is 16.4 gCO₂e/kWh, below every national grid and below dedicated
utility PV at ~41. But that is a statement about *these parameters*, not a wall:
the reactor draws **112.8 kWh/kg** and could draw up to 94.4 and still be a
sink, a **17% cut**, and `energy_carbon.py` reports that **24 of 27 buildable
lighting configurations flip the sign** on the French grid — the least demanding
being simply dropping the 1.3× auxiliary multiplier, with today's luminaires
(3.2 µmol/J) and no change to efficiency. At both physical ceilings
(4.5 µmol/J, 1.8 g/mol on light) the draw falls to **34.3 kWh/kg** and
break-even rises to **53.3 gCO₂e/kWh** — above the French grid and above
dedicated PV. On the EU average of 210 gCO₂e/kWh, 0 of 27 flip it. The module's
own conclusion is the one to quote: *improving the grid cannot fix this;
improving the reactor can.* (This is an **operational** balance only: embodied
carbon of the reactor, the LEDs, the nutrients and the CO₂ supply chain are all
excluded, and all of them make it worse. The figure is a lower bound.)
→ `00_Orchestrator/energy_carbon.py:87-96`; run it to reproduce the sweep.

---

## What is only measurable, not modelled

Eleven quantities are listed in
[VALIDATION_DATASET.md](software_and_ai/digital_twin/VALIDATION_DATASET.md) and
every one of them is empty. The file is empty **on purpose**: it is the
project's register of what it does not know. Three gate the design directly:

| # | Measurement | Why it blocks a gate |
|---|---|---|
| 4 | **Trichome length distribution** (µm, calibrated micrographs, n ≥ 200) | Gate 5 is *undecidable* without it. At design pump power the Kolmogorov length is 51 µm against a 200–500 µm filament — the eddies are already smaller than the cell, which is the opposite of the "no shear problem" the design documents concluded from a 50 Pa threshold with no source for this organism. |
| 2, 3 | **Photon flux at the wall and at the centre** (µmol·m⁻²·s⁻¹, same run) | The entire lighting energy budget, and therefore EROI and the carbon sign, rest on an attenuation the project has never measured. |
| 5 | **Dry weight** (g·L⁻¹, filter → rinse → 105 °C to constant mass) | Every productivity figure here is a model output with no measured counterpart. |

Also waiting: **ICP-OES phosphorus partition** across feed, biocrude, hydrochar
and liquor (rows 7–9, which is what would replace the 0.8% guess with a number);
**char H:C and organic carbon at the real feedstock** (gate 6, and the
precondition for any permanence claim); kLa by dynamic gassing-out; CO₂ cylinder
mass loss by gravimetry; and ion chromatography for sodium and sulphate
accumulation per loop cycle.

A single filled row here is worth more to this project than any amount of
further modelling. If you measure one, open an issue with the raw data.

---

## Known internal disagreements

A contributor will hit these. They are listed rather than quietly reconciled,
because picking a winner is itself a judgement someone should defend.

* ~~**CO₂ per kg of dry biomass: 1.83 or 1.8504?**~~ **Decided 2026-12-29:
  1.8504, the derivation.** `energy_carbon.py` asserted a rounded `1.83`
  across eleven sites while `factory_mdo_model.py` and
  `idaes_master_flowsheet.py` recomputed `0.505 × 44.01 / 12.011` = 1.8504
  inline. The constant is now DERIVED from the carbon mass fraction and the
  molar masses, in every module, so the rounding cannot come back. Net CO₂ at
  19.6 gCO₂e/kWh moved from +0.38 to **+0.36 kg/kg** — still a net source,
  and no gate threshold was touched. What is still undecided is the carbon
  FRACTION itself: 0.505 is generic, and *A. platensis*' own published
  formula gives 0.48119 (`twin/stoichiometry.py`), a 4.95% gap that only a
  CHNS analysis of this culture can close.
* **µmax for *Chlorella*: 0.4 /d here, 1.44 /d in OpenCycloInitiative.**
  `chlorella_flux.py:63` sets `MU_MAX_PER_DAY = 0.4`, inside a measured band of
  0.344–0.84 that its own docstring cites. The sister project
  [OpenCycloInitiative](https://github.com/xaviercallens/OpenCycloInitiative)
  models the same organism at 1.44 /d. Both cannot be right for the same strain
  and the same conditions.
* **Known stale in `SIMULATION_REPORT.md`.** Its heat-exchanger section (§6,
  and the summary at lines 255–289) still reports **39% baseline recovery** and
  **"85% needs 14.8 m"**. The code now computes **25.2%** and **28.04 m with no
  length giving exactly 85%**, as shown above. The same section's claim that
  "34.5% recovery clears the 3.5 gate" no longer holds either: at a 107×
  shortfall the gate is unreachable by recovery alone. The report has not been
  regenerated; trust `heat_exchanger_model.py` and `check_gates.py` over it.
  (Fixing `SIMULATION_REPORT.md` is a good first contribution — see the issues.)

---

## Run it yourself

Every command below was executed against this branch before it was written.
Python 3.11+ works; 3.14 was used here.

```bash
git clone https://github.com/xaviercallens/symbioticfactory.git
cd symbioticfactory/software_and_ai/digital_twin
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
```

Run the test suite — **346 tests, all passing** (they pin the project's own
refutations in place, so that a regression that quietly re-inflates a figure
fails CI):

```bash
pytest tests -q
```

Run the gates. This is the number that matters; it **exits 1**:

```bash
python check_gates.py
```

Reproduce individual results:

```bash
python 00_Orchestrator/eroi.py                       # EROI 0.0328 flowsheet / 0.0372 MDO
python 00_Orchestrator/photocatalysis.py             # 393 kg of catalyst vs the 0.5 g specified
python 04_FIRE_Simulations/heat_exchanger_model.py   # 25.2% at 2 m; 28.04 m for the 85% gate
python run_digital_twin.py --module ALL              # every phase; non-zero exit if any fails
```

The firmware tree has **never been run on hardware**. Read
[`software_and_ai/esp32_firmware/README.md`](software_and_ai/esp32_firmware/README.md)
before energising a heater: it tells you to fit a thermal cutout, and why.

---

## Open questions for the maintainer

These are not contributor tasks; they need a decision from the project owner,
and they are tracked as issues.

* **Which EROI definition the gate should measure** — the flowsheet's design
  point (0.0328) or the MDO's optimum (0.0372), where 2 of 3 design variables
  sit on a bound, which the MDO itself flags as not a design.
* **Whether the 500 °C pyrolysis setpoint moves to 554 °C** (the O:C < 0.2
  crossing in this correlation) or the millennial-permanence claim is withdrawn.

---

## How to contribute

Read [.github/CONTRIBUTING.md](.github/CONTRIBUTING.md), then
[SAFETY.md](./SAFETY.md), then [SECURITY.md](./SECURITY.md) if you have found a
safety or security problem that should not be filed in public.

The most useful contributions here, in order:

1. **Wire a validated light-transfer model into the twin** — Cornet & Dussap's
   formulation, or another with a published validation set — replacing the
   hand-fitted algebraic growth model in `chlorella_flux.py`. The twin has no
   radiative transfer at all and no notion of specific illuminated area
   (`a_light`), while the model it does have overstates productivity by one to
   two orders of magnitude on its own admission. Everything downstream — the
   lighting load, EROI, the carbon sign — inherits that error. This is the
   single most valuable piece of work in the repository.
2. **A filled row in `VALIDATION_DATASET.md`** with the raw data. Anything else
   is modelling on top of modelling.
3. **Finding another figure this repository cannot support.** Open an issue with
   the file, the line and the arithmetic. A refutation is a contribution; the
   gate count going *up* is a good outcome.
4. **Regenerating `SIMULATION_REPORT.md`** from the code as it now stands.
5. **Replacing a hand-fitted correlation with the solver it is named after**, or
   finishing the relabelling.

Issue templates for a bug, a measurement result and a modelling disagreement are
in [.github/ISSUE_TEMPLATE](.github/ISSUE_TEMPLATE). Please do not open a PR
that claims a result the code in it does not produce.

---

## 📚 Resources & Media

| Resource | Description |
|---|---|
| 📄 **[Scientific Paper (PDF)](docs/The_Symbiotic_Factory.pdf)** | Full thermodynamic manuscript: *"Thermodynamic Integration and Mass-Transfer Kinetics of a Closed-Loop WEFC Biorefinery"* |
| 📊 **[Presentation (PPTX)](docs/The_Symbiotic_Factory.pptx)** | Visual slide deck explaining the architecture, the physics, and the scaling pathway |
| 🎬 **[Video Walkthrough (MP4)](docs/The_Symbiotic_Factory.mp4)** | Full video presentation of the Symbiotic Factory concept and implementation roadmap |
| 🖼️ **[Infographic (JPG)](docs/Symbiotic%20FActory.jpg)** | High-resolution architectural infographic of the four-element closed loop |

---

## ⚙️ The Four-Element Architecture & Build Plans

### ☀️ [Module 1: SUN (Desalination & Freshwater Generation)](./01_SUN_Desalination)
**Goal:** Battery-free purification of seawater/brine/wastewater to generate ultra-pure $H_2O$ for the Aqua-Reactors using **Plasmonic Interfacial Solar Steam Generation (ISSG)**.
* **Mechanism:** We float a highly porous Polycyclic Aromatic Carbon (PAC) sponge on saltwater. Doped with Silver (Ag) nanoparticles, it triggers Localized Surface Plasmon Resonance (LSPR). Water is "nanoconfined" in the biochar capillaries, dropping the enthalpy of vaporization from $2256 \text{ kJ/kg}$ to $\approx 1250 \text{ kJ/kg}$, completely bypassing the energy penalty of Reverse Osmosis.

### 💧 [Module 2: WATER (Nano-Bubbling Algal Cycloreactors)](./02_WATER_Cycloreactor)
**Goal:** Hyper-productive $CO_2$ absorption using halotolerant microalgae (e.g., *Chlorella*, *Tetraselmis*), achieving yields $>400\text{x}$ greater than terrestrial forests.
* **Mechanism:** Bypassing low $CO_2$ solubility via Laplace pressure ($\Delta P = 2\gamma/r$) using 3D-printed Venturi nozzles. A helical stator induces a cyclonic vortex. An ESP32 pulses WS2812B LEDs (Red 680nm / Blue 450nm) at $10-50\text{ Hz}$ to cycle cells between light and dark zones rapidly, avoiding photoinhibition (the "flashing-light effect"). *Note: until this revision the firmware delivered half the requested frequency — the 25 Hz default was really 12.5 Hz — so any earlier figure quoted against a setpoint was quoted against the wrong frequency. See [the firmware README](software_and_ai/esp32_firmware/README.md).*

### 🌍 [Module 3: TERRE (Millennial-Scale PAC Biochar Synthesis)](./03_TERRE_Biochar)
**Goal:** Thermochemical stabilization of waste biomass into a permanent ($>1000$ year) pedological carbon sink that radically alters agricultural soil hydrology.
* **Mechanism:** Slow, anaerobic pyrolysis ($400-600^\circ\text{C}$) in a Top-Lit Updraft (TLUD) gasifier. Fuses carbon into a recalcitrant graphene-like matrix (O:C ratio $<0.2$). When deployed in soil, its extreme microporosity acts as a permanent sponge, altering the van Genuchten hydrology curve to retain the pure water from Module SUN directly at the root zone.

### 🔥 [Module 4: FIRE (HTL & Z-Scheme Fermentation)](./04_FIRE_Biorefinery)
**Goal:** Direct conversion of wet algal waste into biofuel via Subcritical Hydrothermal Liquefaction (HTL), and conversion of remaining $CO_2$ into Ethanol/Butanol via hybrid photocatalytic fermentation.
* **Mechanism 1 (HTL):** Bypasses the massive latent heat penalty of drying algae. At $300^\circ\text{C}$ and $10-25 \text{ MPa}$, water acts as an organic solvent, depolymerizing wet biomass directly into a $35-39 \text{ MJ/kg}$ heavy bio-crude.
* **Mechanism 2 (Z-Scheme Symbiosis) — ⚠️ BUILD WITHDRAWN, see [SAFETY.md](./SAFETY.md) §2:** unused $CO_2$ enters a glass reactor coated with $Ag/WO_3$, reducing $CO_2$ to Carbon Monoxide (CO). The CO is pumped into an anaerobic bioreactor where extremophiles (*Clostridium autoethanogenum*) metabolize it via the Wood-Ljungdahl pathway into Ethanol/Butanol. **The home-build assembly protocol for this step is withdrawn and must not be built or operated.** The chemistry is described here because the digital twin still models it; the build is not offered.

---

## 🖥️ Digital Twin: In-Silico Results (gates currently FAILING)

Before bending any steel, we are stress-testing the core scientific assumptions with a **Digital Twin**. See the [full simulation report →](software_and_ai/digital_twin/SIMULATION_REPORT.md) | [Interactive Dashboard →](software_and_ai/digital_twin/dashboard.html)

> **⚠️ Read this before trusting any number below.** The design **fails all six of its gates, and no gate passes** (systemic EROI 0.0328 vs 3.5; biochar O:C 0.247 vs 0.2 at the 500 °C design point — and that 0.247 comes from a curve fitted to nothing whose shape belongs to *lignocellulosic* biochar, while the nearest measured **algal** char at 500 °C is **0.632**, 2.6× higher, and this kiln's own feedstock has never been characterised at all; 25.2% heat recovery vs 85% (the 39% that stood here came from an asserted U of 150 W/(m²·K); U is now computed at 87); net operational CO₂ +0.36 kg/kg dry vs < 0; the shear question is undecidable because the trichome length distribution has never been measured; and the char this kiln makes has never had an elemental analysis). Nutrient closure is **0.8% for both** nitrogen and phosphorus: the previous 7.4% and 26.6% came from two asserted coefficients multiplied into the aqueous stream mass with no recovery step at all, crediting the plant with nutrients no equipment here recovers. The published 88.6% phosphorus closure would need 95.5% of the feed's phosphorus in the liquor at the best published recovery, against the 80% a 2025 review gives; the published 24.5% nitrogen closure is 3.9× what struvite can return at any recovery, because struvite is one nitrogen per phosphorus and the culture needs sixteen. The EROI gate used to read 3.75 and pass; that figure rested on a 200 W asserted LED load where the photon budget needs ~713 kW, inflating EROI about 100×, and the load is now derived rather than asserted. What was left of it rested on an ethanol stream converted from "30% of exhaust CO₂" — a factor with no source and the wrong dimensions, since CO production scales with catalyst mass, and the project specifies half a gram of Ag/WO₃ against the ~393 kg that stream would need at the best published WO₃ activity. Run `python software_and_ai/digital_twin/check_gates.py` to reproduce; it exits 1. Beyond the gates, several figures in this section come from models with known defects, listed in [SIMULATION_REPORT.md](software_and_ai/digital_twin/SIMULATION_REPORT.md#known-defects): the scripts named after Cantera, COBRApy, IDAES and MEEP do not import or use those solvers — they are hand-fitted algebraic correlations fitted to nothing, several of them centred on the very setpoints they appear to validate. **Nothing here is validated. Do not build from these numbers.**

### 📊 Digital Twin Dashboard

<p align="center">
  <em>System EROI & Energy Balance — NASA OpenMDAO + DOE IDAES</em><br>
  <img src="docs/dashboard_eroi_overview.png" alt="Digital Twin Dashboard — EROI Overview and Symbiotic Mass Flow" width="800"/>
</p>

<p align="center">
  <em>Closed-Loop Mass Flow & Per-Module Engineering Metrics</em><br>
  <img src="docs/dashboard_mass_flow.png" alt="Digital Twin Dashboard — Mass Flow Sankey and Module Metrics" width="800"/>
</p>

<p align="center">
  <em>Module Deep-Dive, Clostridium Metabolic Switch & Validation Status</em><br>
  <img src="docs/dashboard_modules_validation.png" alt="Digital Twin Dashboard — Module Metrics, Metabolic Switch, Nutrient Recycling" width="800"/>
</p>

### HTL Subcritical Thermodynamics (IAPWS data + empirical correlations; *not* Cantera)
The dielectric constant of water drops from $\varepsilon_r \approx 80$ to $\varepsilon_r \approx 20.7$ at $300^\circ\text{C}$ and 15 MPa — water turns from a polar ionic solvent into a non-polar organic one, which is the thermodynamic basis for wet biomass depolymerization. The twin now takes this from tabulated IAPWS data (cross-checked against Uematsu & Franck 1980, Table 4: 20.39 at 10 MPa / 300 °C). The previous implementation applied a 0–100 °C fit outside its range and returned 57.7 at 300 °C, missing the effect entirely.

> **⚠️ Pressure matters more than the old model let on.** At the documented 15 MPa, water **boils at 342 °C**: at 370 °C the vessel holds steam, with $\varepsilon_r \approx 1.5$, and the organic-solvent behaviour is gone. Running at 370 °C requires $\geq 21$ MPa.

<p align="center">
  <img src="software_and_ai/digital_twin/htl_thermodynamics_report.png" alt="HTL Subcritical Thermodynamics — Dielectric vs Temperature" width="700"/>
</p>

> **Result:** At 15 MPa the sweep now stops at the 342 °C phase boundary, where the kinetic model gives complete conversion and an HHV of **32.9 MJ/kg**. Conversion rises monotonically with temperature in this model, so the hottest liquid state available is always its "best" point — that is a property of the correlation, not a design optimum.

### Pyrolysis Self-Sustainability (empirical correlation — *not* Cantera)
In this model the TLUD retort is **energetically self-sustaining** at all temperatures above $400^\circ\text{C}$. The syngas released by the pyrolysis process provides $155 \text{ MJ}$ of combustion energy against only $21 \text{ MJ}$ of endothermic demand — a $7.4\times$ energy surplus.

<p align="center">
  <img src="software_and_ai/digital_twin/pyrolysis_kinetics_report.png" alt="Pyrolysis Kinetics — O:C Ratio and Energy Balance" width="700"/>
</p>

> **Result:** Minimum temperature for millennial-grade biochar (O:C < 0.2) is **554°C**. The flowsheet, however, runs the pyrolyzer at **500°C**, where O:C is 0.247 and the recalcitrance gate **fails** — either the setpoint moves up or the claim goes.

### Clostridium pH Selectivity (assumed curves — *not* COBRApy, not an FBA)
The Wood-Ljungdahl pathway in *Clostridium autoethanogenum* is pH-dependent. `clostridium_flux.py` is **not** a flux balance analysis: the selectivities below come from two hand-tuned Gaussians centred on the very setpoints they appear to validate.

| ESP32 pH Setpoint | Ethanol | Butanol | Acetate |
|---|---|---|---|
| **pH 5.8** (Ethanol Mode) | **60.0%** | 22.9% | 17.1% |
| **pH 6.4** (Butanol Mode) | 29.2% | 2.6% | 68.2% |

> **⚠️ Circular.** The curves were centred at 5.8 and 6.4, so of course the setpoints look right. Nothing here is experimental; the pH response needs fitting to real fermentation data or to a genome-scale model before this table means anything.

### Algal Productivity & LED Frequency (assumed curve — *not* COBRApy, not an FBA)
At 25 Hz the model gives $41.8 \text{ g/L/day}$, which is 91% of what it gives at 100 Hz.

> **❌ Not a result.** The quantum-yield curve increases monotonically with frequency and is then clipped at a ceiling, so the model has **no interior optimum** — its "best" frequency is always the top of whatever range is swept. The 91% is a ratio between two points on a saturating curve. The absolute productivity is also one to two orders of magnitude above measured *Chlorella* values (typically 0.5–2 g/L/day).

### System-Level EROI (plain-Python mass & energy balance — *not* IDAES)

| Output | Rate | Previously published |
|---|---|---|
| Bio-Crude | **2.38 kg/hr** | 7.94 kg/hr |
| Ethanol | 0.44 kg/hr | 0.44 kg/hr |
| Biochar (1000yr Carbon Sink) | **0.23 kg/hr** | 0.77 kg/hr |
| CO₂ Absorbed | 12.60 kg/hr | 12.60 kg/hr |
| Nitrogen Recycling | **0.8% closure** (ceiling 6.25% even with struvite) | 24.5% closure |
| Phosphorus Recycling | **0.8% closure** (74.2% if a struvite unit were installed) | 88.6% closure |
| Water Closure | 101% (with 90% HTL water recycled) | not tracked |

> **Why the products shrank by 3.4×.** The flowsheet produced 1.8 kg of dry
> biomass per kg of CO₂ fixed. That is the ratio inverted: dry algal biomass is
> ~50.5% carbon, so 1 kg of CO₂ yields 1/1.85 = **0.54 kg** of biomass. The
> repository's own `chlorella_flux.py` states the correct figure (1.8504 kg
> CO₂ per kg biomass) in its comments. Biomass is now derived from a carbon
> balance, and every block's mass residual is reported instead of being
> accumulated and discarded.

> **⚠️ The EROI story has changed.** With one shared EROI definition — exported
> fuel energy over net purchased energy, with incident sunlight excluded from
> both sides and heat recovery taken from the exchanger model rather than
> assumed — the factory returns **EROI = 0.0328** at the exchanger's computed 25.2%
> recovery. The 3.5 gate is **not reachable by heat recovery alone**:
> `recovery_needed_for_gate()` returns `None`, because even perfect recovery
> leaves the shortfall at ~107×. (An earlier revision of this section said 34.5%
> recovery would clear the gate. That was computed against the asserted U and no
> longer holds.)
>
> The old **2.04** came from a different and indefensible definition: it counted
> the 1472 W of absorbed sunlight as an energy *output* while applying no heat
> recovery at all. The old **"EROI > 8.5 with 85% recovery"** was a hand
> calculation that no code performed; `eroi.py` now answers the inverse question
> directly.
>
> The heat exchanger is worse than documented. `U` is now an *output* of the
> geometry, the flow and the properties rather than an input, and it comes out
> at **87 W/(m²·K)** against the 150 previously asserted — a factor of ~1.7,
> which is why the old model reported 39.0% recovery where the computed one
> reports **25.2%**. The shortest tube reaching the 85% gate is **28.04 m**
> (14× the baseline), and it overshoots to 89.0%: the target falls inside a
> correlation discontinuity where the cold side crosses Re = 3000 and the model
> moves from the laminar correlation to Gnielinski, so **no length yields
> exactly 85%**. Raising the flow into the turbulent regime or adding surface
> are design changes, not parameter changes. And no amount of tube fixes the
> cold side being modelled with water properties when the real stream is a
> non-Newtonian algal slurry with no measured rheology in this project: the
> recovery figure is an **upper bound**, not a prediction.
>
> `SIMULATION_REPORT.md` has not been regenerated and still carries the old
> 39% and 14.8 m. See "Known internal disagreements" above.

<p align="center">
  <img src="software_and_ai/digital_twin/heat_exchanger_report.png" alt="Heat Exchanger Optimization — Recovery vs Tube Length" width="700"/>
</p>

---

### 🚀 Where to go next

The commands for the digital twin are in
**[Run it yourself](#run-it-yourself)** above; they are not repeated here, so
there is only one copy to keep correct.

* **Before any hardware or wetware:** read [SAFETY.md](./SAFETY.md). This
  architecture involves high pressure, caustic chemicals and toxic gas, and one
  protocol in it is withdrawn outright.
* **Firmware:** `software_and_ai/esp32_firmware/`. **It has never been run on
  hardware.** Read
  [its README](software_and_ai/esp32_firmware/README.md) before energising a
  heater — it tells you to fit a thermal cutout, and why.
* **A single module:** open that module's own `README.md`
  (e.g. `01_SUN_Desalination/`) for the OpenSCAD files, build guides and
  synthesis protocols.
* **Integration and scale:** the
  [Scaling & Testing Guide](SCALING_AND_TESTING_GUIDE.md) describes the intended
  commissioning protocol. Nothing in it has been executed.

---

## ⚠️ Critical Safety Warnings
**READ [SAFETY.md](./SAFETY.md) BEFORE ASSEMBLY.**
* **High Pressure (HTL):** Subcritical water operates at up to $250\text{ bar}$. Use strictly certified stainless steel pressure vessels with mechanical pressure relief valves (PRVs) and burst disks. **Failure to do so will result in a lethal BLEVE explosion.**
* **Carbon Monoxide (CO) — BUILD WITHDRAWN:** the $Ag/WO_3$ step reduces $CO_2$ to carbon monoxide, and in this process CO is the **intermediate, not a by-product**. [SAFETY.md](./SAFETY.md) §2 withdraws the home-build assembly protocol: **do not build or operate it.** That section also withdraws this README's own earlier advice to rely on a domestic alarm — a detector is "**necessary and not sufficient** ... the right instrument for a process that might leak; not a control for a process whose purpose is to generate the gas continuously". See [Z_Scheme_Photocatalyst_Synthesis.md](04_FIRE_Biorefinery/wetware_chemistry/Z_Scheme_Photocatalyst_Synthesis.md) §5 for three experiments that keep the idea without making CO.

---

## 📜 License

**[MIT](LICENSE)** — all of it: the software, the firmware, the digital twin,
the hardware designs, the CAD, the wetware protocols and the documentation. One
licence over the whole repository, with the full text in
[`LICENSE`](LICENSE).

Contributions are accepted under the same licence. By opening a pull request you
agree that your contribution is licensed under MIT; there is no separate CLA.

This replaces an earlier dual notice (CERN-OHL-S for hardware, GPLv3 for
software) that **delivered neither licence text** — it was nine lines ending
*"(Full license texts to be added by contributors)"*, so GitHub detected no
licence and the repository read as all rights reserved. MIT was chosen by the
project owner; see [#20](https://github.com/xaviercallens/symbioticfactory/issues/20).

Note that MIT covers *this repository's* contents only. The ESP32 firmware pulls
third-party Arduino libraries at build time (`platformio.ini`), and the digital
twin depends on packages listed in `requirements.txt`; **those keep their own
licences** and are not relicensed here.

MIT carries no warranty. That is not a formality in a repository describing
pressure vessels and toxic gas — read [SAFETY.md](./SAFETY.md).
