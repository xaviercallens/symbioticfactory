# 🌍 The Symbiotic Factory (OS-WEFC-v1.0)
**The Open-Source Hardware, Software, and Wetware Blueprint for Planetary Regeneration.**

[![License: CERN-OHL-S](https://img.shields.io/badge/License-CERN--OHL--S-blue.svg)](https://cern.ch/cern-ohl)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](.github/CONTRIBUTING.md)
[![Scale](https://img.shields.io/badge/Scale-Garage_to_Planet-orange.svg)]()
[![Design Gate](https://img.shields.io/badge/Design_Gates-0_of_6_pass-critical.svg)](software_and_ai/digital_twin/SIMULATION_REPORT.md)

Welcome to the **Symbiotic Factory**. This repository contains the canonical, open-source engineering specifications to build a closed-loop, carbon-negative Water-Energy-Food-Carbon (WEFC) biorefinery. 

By mapping advanced thermodynamics, hydrodynamics, and synthetic biology to the four classical elements of nature—**SUN, WATER, TERRE (EARTH), and FIRE**—we interconnect a system where the waste of one module is the absolute required feedstock of the next.

Whether you are building a 50-liter prototype in a garage or designing a $500,000 \text{ m}^3$ industrial facility, the physics remain identical. **This is the blueprint to hack the planet back to health.**

<p align="center">
  <img src="docs/Symbiotic FActory.jpg" alt="The Symbiotic Factory — WEFC Biorefinery Architecture" width="800"/>
</p>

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

> **⚠️ Read this before trusting any number below.** The design **fails all six of its gates, and no gate passes** (systemic EROI 0.0328 vs 3.5; biochar O:C 0.247 vs 0.2 at the 500 °C design point — and that 0.247 comes from a curve fitted to nothing whose shape belongs to *lignocellulosic* biochar, while the nearest measured **algal** char at 500 °C is **0.632**, 2.6× higher, and this kiln's own feedstock has never been characterised at all; 39% heat recovery vs 85%; net operational CO₂ +0.38 kg/kg dry vs < 0; the shear question is undecidable because the trichome length distribution has never been measured; and the char this kiln makes has never had an elemental analysis). Nutrient closure is **0.8% for both** nitrogen and phosphorus: the previous 7.4% and 26.6% came from two asserted coefficients multiplied into the aqueous stream mass with no recovery step at all, crediting the plant with nutrients no equipment here recovers. The published 88.6% phosphorus closure would need 95.5% of the feed's phosphorus in the liquor at the best published recovery, against the 80% a 2025 review gives; the published 24.5% nitrogen closure is 3.9× what struvite can return at any recovery, because struvite is one nitrogen per phosphorus and the culture needs sixteen. The EROI gate used to read 3.75 and pass; that figure rested on a 200 W asserted LED load where the photon budget needs ~768 kW, inflating EROI about 100×, and the load is now derived rather than asserted. What was left of it rested on an ethanol stream converted from "30% of exhaust CO₂" — a factor with no source and the wrong dimensions, since CO production scales with catalyst mass, and the project specifies half a gram of Ag/WO₃ against the ~393 kg that stream would need at the best published WO₃ activity. Run `python software_and_ai/digital_twin/check_gates.py` to reproduce; it exits 1. Beyond the gates, several figures in this section come from models with known defects, listed in [SIMULATION_REPORT.md](software_and_ai/digital_twin/SIMULATION_REPORT.md#known-defects): the scripts named after Cantera, COBRApy, IDAES and MEEP do not import or use those solvers — they are hand-fitted algebraic correlations fitted to nothing, several of them centred on the very setpoints they appear to validate. **Nothing here is validated. Do not build from these numbers.**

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
> repository's own `chlorella_flux.py` states the correct figure (1.83 kg CO₂
> per kg biomass) in its comments. Biomass is now derived from a carbon
> balance, and every block's mass residual is reported instead of being
> accumulated and discarded.

> **⚠️ The EROI story has changed.** With one shared EROI definition — exported
> fuel energy over net purchased energy, with incident sunlight excluded from
> both sides and heat recovery taken from the exchanger model rather than
> assumed — the factory returns **EROI = 0.0328** at the exchanger's measured 39%
> recovery, and the 3.5 gate needs only **34.5%** recovery, not 85%.
>
> The old **2.04** came from a different and indefensible definition: it counted
> the 1472 W of absorbed sunlight as an energy *output* while applying no heat
> recovery at all. The old **"EROI > 8.5 with 85% recovery"** was a hand
> calculation that no code performed; `eroi.py` now answers the inverse question
> directly.
>
> The heat exchanger is still badly undersized, but the fix is bigger than
> documented: the sweep that used to stop at 10 m now runs to 40 m and finds
> that 85% needs **14.8 m** of this 25 mm concentric geometry — the published
> "≥ 8 m" gives 74% — or U raised from 150 to ~1100 W/(m²·K) at the present 2 m.

<p align="center">
  <img src="software_and_ai/digital_twin/heat_exchanger_report.png" alt="Heat Exchanger Optimization — Recovery vs Tube Length" width="700"/>
</p>

---

### 🚀 Quickstart Guide

1.  **Clone the Repository**
    ```bash
    git clone https://github.com/xaviercallens/symbioticfactory.git
    cd symbioticfactory
    ```

2.  **Review Safety Protocols (⚠️ CRITICAL)**
    Before touching any hardware or wetware, you MUST read and understand `SAFETY.md`. This architecture deals with high pressure, caustic chemicals, and toxic gasses.

3.  **Boot the Cybernetic Nervous System**
    Navigate to `software_and_ai/` to flash the ESP32 firmware and launch the Python edge-modeling scripts.
    **⚠️ The firmware has never been run on hardware.** Read [`software_and_ai/esp32_firmware/README.md`](software_and_ai/esp32_firmware/README.md) before energising a heater: it tells you to fit a thermal cutout, and why.

4.  **Run the Digital Twin First**
    ```bash
    cd software_and_ai/digital_twin
    pip install -r requirements.txt
    python run_digital_twin.py --module ALL   # runs every phase; non-zero exit if any fails
    python check_gates.py                     # EROI / O:C / heat-recovery gates
    pytest tests                              # regression tests
    ```
    `check_gates.py` currently exits 1: the design does not meet its own gates. Fix that before committing to physical construction.

5.  **Hardware & Wetware Assembly**
    Navigate to the specific module directory (e.g., `01_SUN_Desalination/`) and open its individual `README.md` to find the OpenSCAD files, build guides, and chemical synthesis protocols for that specific subsystem.

6.  **Test & Scale the Factory**
    Once individual modules are built, read the [Scaling & Testing Guide](SCALING_AND_TESTING_GUIDE.md) to learn how to integrate them into a continuous WEFC closed-loop system, execute the 4-phase commissioning protocol, and scale the technology from a backyard prototype to a megawatt-class industrial facility.

---

## ⚠️ Critical Safety Warnings
**READ [SAFETY.md](./SAFETY.md) BEFORE ASSEMBLY.**
* **High Pressure (HTL):** Subcritical water operates at up to $250\text{ bar}$. Use strictly certified stainless steel pressure vessels with mechanical pressure relief valves (PRVs) and burst disks. **Failure to do so will result in a lethal BLEVE explosion.**
* **Carbon Monoxide (CO) — BUILD WITHDRAWN:** the $Ag/WO_3$ step reduces $CO_2$ to carbon monoxide, and in this process CO is the **intermediate, not a by-product**. [SAFETY.md](./SAFETY.md) §2 withdraws the home-build assembly protocol: **do not build or operate it.** That section also withdraws this README's own earlier advice to rely on a domestic alarm — a detector is "**necessary and not sufficient** ... the right instrument for a process that might leak; not a control for a process whose purpose is to generate the gas continuously". See [Z_Scheme_Photocatalyst_Synthesis.md](04_FIRE_Biorefinery/wetware_chemistry/Z_Scheme_Photocatalyst_Synthesis.md) §5 for three experiments that keep the idea without making CO.

---

## 📜 License
* **Hardware & Wetware:** [CERN Open Hardware License v2 — Strongly Reciprocal (CERN-OHL-S)](https://cern.ch/cern-ohl)
* **Software & AI:** [GNU General Public License v3 (GPLv3)](https://www.gnu.org/licenses/gpl-3.0)
