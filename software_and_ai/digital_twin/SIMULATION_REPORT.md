# 📊 SIMULATION REPORT — Symbiotic Factory Digital Twin v1.0

**Generated:** 2026-02-22, physics corrected 2026-12-27, gate count corrected 2026-12-29  
**Status:** ❌ **The design fails ALL SIX gates `check_gates.py` measures**
(systemic EROI, O:C recalcitrance, heat recovery, the net carbon balance,
shear decidability, and char characterisation). **No gate passes. The design
is not cleared for physical construction.**

> [!WARNING]
> **TO BE REVIEWED OR IMPROVED — parts of this document are stale.** It said
> FIVE gates until 2026-12-29; `check_gates.py` measures six. Treat the gate
> verdicts and the carbon figures below as current (they were re-measured),
> and the **heat-exchanger section as stale against the code** — issue #21
> tracks regenerating it. Where this document and `check_gates.py` disagree,
> the code is right. Nothing here has been validated against a measurement.
The numbers
below were re-measured after the physics corrections; executing is not
validating, so read [Known defects](#known-defects) before using any figure.
Reproduce with `python check_gates.py` (exits 1) and
`python run_digital_twin.py --module ALL`.

---

<a name="known-defects"></a>
## Known defects in this twin

Defects in the simulation code, each confirmed by running it. Five of the eight
found in the audit have since been fixed; the three that remain are the reason
nothing in this report should be read as validation.

| # | Defect | Where | State |
|---|---|---|---|
| 1 | Cantera, COBRApy, IDAES-PSE and MEEP are credited throughout but **never imported**. Every Python phase uses numpy only; the scripts are hand-fitted algebraic correlations. | all phases | ⚠️ **Open** — relabelled honestly, not implemented. The unused pins are gone from `requirements.txt`. |
| 2 | The subcritical-water dielectric correlation applied Malmberg–Maryott coefficients (valid 0–100 °C, in °C) to a reduced temperature, giving ε_r = 57.7 at 300 °C instead of ≈ 20. | `04_FIRE_Simulations/htl_subcritical.py` | ✅ **Fixed** — tabulated IAPWS data in `water_dielectric.py`, ε_r = 20.7 at 300 °C/15 MPa. |
| 3 | The heat-exchanger sweep never reached its 85% target, and `if target_idx:` would treat index 0 as "not found". | `04_FIRE_Simulations/heat_exchanger_model.py` | ✅ **Fixed** — swept to 40 m; 85% needs 14.8 m. |
| 4 | The two system models defined EROI incompatibly (solar heat an output in one, an ignored input in the other), and neither had a heat-recovery term. | `00_Orchestrator/*.py` | ✅ **Fixed** — one definition in `eroi.py`, heat recovery an explicit parameter. |
| 5 | The water loop was not closed: `freshwater_rate` was accepted and never used, and the accumulated mass in/out was discarded without comparison. | `idaes_master_flowsheet.py` | ✅ **Fixed** — water loop solved to a fixed point (101% closure), per-block residuals printed. |
| 6 | `co2_dissolved = kla * V * co2_flow` did not reduce to kg/s and fixed 0.5% of the feed regardless. | `factory_mdo_model.py` (WATERModule) | ✅ **Fixed** — `kla * V * C_sat`, capped by the injection rate. |
| 7 | Several published "optima" are sweep-boundary artefacts (LED 100 Hz, pore radius 10 nm) or have no interior optimum at all. | phases 1, 4, 5 | ⚠️ **Open** — now labelled as such in each script; the models still lack a real optimum. |
| 8 | The OpenFOAM case and the Code_Aster FEA **cannot run**: the CFD case ships only `controlDict`, and the `.comm` file uses `*` comment lines, a syntax error in a Python-based Code_Aster script. | phases 2, 4 (non-Python) | ⚠️ **Open** — marked as stubs; completing them was out of scope. |

Two further defects were found and fixed in the same pass: dry biomass was
computed as `co2_fixed * 1.8`, the carbon ratio inverted, which inflated every
downstream product by 3.4×; and the MDO model crashed on every run behind a
printed success message.

---

## 1. HTL Subcritical Thermodynamics (IAPWS data; *not* Cantera)

| Metric | Value | Previously published |
|---|---|---|
| Operating pressure | 15 MPa | not modelled |
| Boiling point at that pressure | **342 °C** | not modelled |
| Top of the liquid range swept | 341 °C | 370 °C (**steam at 15 MPa**) |
| ε_r at 300 °C | **20.7** | 51.8 ❌ |
| ε_r at the top of the range | 15.0 | — |
| Biomass Conversion | 100% | 100% |
| Bio-Crude HHV | 32.9 MJ/kg | 34.0 MJ/kg |

**Fixed:** the dielectric correlation applied Malmberg & Maryott's 0–100 °C
coefficients to a reduced temperature, returning 57.7 at 300 °C instead of
~20.7 and so missing the entire effect HTL depends on. It is now tabulated
IAPWS data (density from IAPWS-95, permittivity from the IAPWS-1997 release),
cross-checked against Uematsu & Franck 1980 Table 4 — 20.39 at 10 MPa/300 °C
against 20.27 here — and against the `iapws` package.

**New finding:** the model is now pressure-aware, and the previously published
"optimal 370 °C" is **steam** at the documented 15 MPa, not subcritical liquid
water. Running there requires ≥ 21 MPa.

**Plots:** `htl_thermodynamics_report.png`

---

## 2. Pyrolysis Kinetics (empirical correlation — *not* Cantera)

| Metric | Value |
|---|---|
| Min Temp for O:C < 0.2 | **554 °C** (the flowsheet runs at 500 °C ❌) |
| O:C at 500°C | 0.247 (borderline) |
| O:C at 600°C | 0.166 ✅ |
| Self-Sustaining at 500°C | ✅ YES |
| Syngas Energy | 155.0 MJ (vs 21.0 MJ demand) |

**Key Finding:** Pyrolysis is energetically self-sustaining at all temperatures above 400°C. The syngas energy exceeds the endothermic pyrolysis demand by 7.4×.

**Plots:** `pyrolysis_kinetics_report.png`

---

## 3. Clostridium pH Selectivity (assumed Gaussians; *not* COBRApy, not an FBA)

### pH 5.8 (ESP32 Ethanol Mode)
| Product | Selectivity |
|---|---|
| Ethanol | **60.0%** |
| Butanol | 22.9% |
| Acetate | 17.1% |
| Carbon Efficiency | 35.0% |

### pH 6.4 (ESP32 Butanol Mode)
| Product | Selectivity |
|---|---|
| Ethanol | 29.2% |
| Butanol | 2.6% |
| Acetate | **68.2%** |
| Carbon Efficiency | 42.8% |

**⚠️ Circular, not a finding.** The two Gaussians in `_ph_selectivity()` are centred on 5.8 and 5.5; the "confirmation" that the ESP32's 5.8 setpoint maximises ethanol is therefore built into the model by construction. The CO stoichiometry per product is real; the pH response is assumed and fitted to nothing.

---

## 4. Chlorella Productivity (assumed curve; *not* COBRApy, not an FBA)

| Metric | ESP32 Default (25 Hz) | Optimal (100 Hz) |
|---|---|---|
| Quantum Yield | 0.069 mol/mol | 0.080 mol/mol |
| Flash Enhancement | 2.73× | 3.00× |
| Productivity | 41.76 g/L/day | 45.82 g/L/day |
| Daily Biomass (100L) | 4.18 kg/day | 4.58 kg/day |
| CO₂ Consumed | 7.64 kg/day | 8.39 kg/day |

**❌ Retracted.** `quantum_yield()` rises monotonically with frequency and is then clipped at 0.08, so this model has **no interior optimum**: its "best" frequency is always the top of the swept range (100 Hz here). The 91% is a ratio between two points on a saturating curve, not evidence that 25 Hz is optimal. The absolute productivity (~42 g/L/day) is also one to two orders of magnitude above measured *Chlorella* values (0.5–2 g/L/day), so it is not calibrated.

---

## 5. Capillary Wicking Analysis (SUN Module)

| Metric | Value |
|---|---|
| LSPR Evaporation Rate | 2.12 kg/(m²·hr) = 5.89e-07 m/s |
| Darcy supply over 10 nm – 10 µm | 3.40e-06 to 3.40e-03 m/s |
| Supply / demand at the closest point | **5.78** |
| Wicking Status | ⚠️ **MISMATCH — no crossover exists in the swept range** |

**Previously published as "Computed" / "Computed".** Capillary supply exceeds
evaporation demand at *every* pore size in the range, so there is no
supply-demand crossover to find: `argmin(|supply - demand|)` simply returned
the smallest radius swept (10 nm) and that was reported as an "optimal pore
radius". The script now says so. The Kozeny–Carman permeability is also
evaluated with the pore diameter where the correlation wants the grain
diameter, so the absolute flux is not trustworthy either.

**Plots:** `capillary_wicking_report.png`

---

## 6. Heat Exchanger (ε-NTU; *not* DWSIM)

| Metric | Baseline (L=2m) |
|---|---|
| Transfer Area | 0.157 m² |
| NTU | 0.62 |
| Effectiveness (ε) | 39.0% |
| Thermal Recovery | **39.0%** ❌ |
| T_hot_out | 192.9 °C |
| T_cold_out | 122.2 °C |

**⚠️ Critical Finding:** The baseline 2m tube length achieves only 39% recovery — significantly below the 85% target. This is the primary bottleneck dragging down the systemic EROI.

**❌ The old "≥ 8 m" recommendation was wrong**, and the script could not have
produced it: its sweep stopped at 10 m, never reached 85%, and printed
`Min tube length for 85%: inf m`. (`if target_idx:` would also have treated
index 0 as "not found".) Sweeping to 40 m gives the real answer:

| Tube length | Recovery |
|---|---|
| 2 m (baseline) | 39.0% |
| 5 m | 62.3% |
| 8 m | **73.7%** ← the published recommendation |
| 10 m | 78.2% |
| **14.8 m** | **85.0%** ← actual requirement |
| 20 m | 89.3% |

**Recommendation:** 14.8 m of this 25 mm concentric geometry, or raise U from
150 to ~1100 W/(m²·K) at the present 2 m (turbulence inserts, or a plate
exchanger), or some combination.

---

## 7. Master Flowsheet — System-Level Mass & Energy Balance (plain Python; *not* IDAES)

### Mass Flows (kg/hr)
| Stream | Rate | Previously published |
|---|---|---|
| Saltwater In | 4.39 | 4.39 |
| Freshwater Produced | 4.24 | 4.24 |
| CO₂ Injected | 18.00 | 18.00 |
| CO₂ Fixed | 12.60 | 12.60 |
| Wet Biomass Produced | **45.40** | 151.20 |
| Process water demand | **38.59** | not tracked |
| **Bio-Crude Output** | **2.38** | 7.94 |
| **Ethanol Output** | **0.00** | 0.44 |
| **Biochar Carbon Sink** | **0.23** | 0.77 |

**Why the biomass fell by 3.4×:** the flowsheet multiplied fixed CO₂ by 1.8 to
get dry biomass. That is the ratio upside down. Dry algal biomass is ~50.5%
carbon, so a kilogram of it needs 1.85 kg of CO₂ and a kilogram of CO₂ yields
**0.54 kg** of biomass — a figure the repository's own `chlorella_flux.py`
states correctly in its comments. Biomass now comes from a closed carbon
balance, so everything downstream of it moved with it.

### Water Balance (new — it was computed and then discarded)
| Stream | Rate (kg/hr) |
|---|---|
| Demand (85% of wet biomass) | 38.59 |
| Fresh from SUN | 4.24 |
| Recycled from HTL (90%) | 34.73 |
| Shortfall | 0.00 |
| **Closure** | **101.0% ✅** |

This only closes because 90% of the HTL aqueous phase is recycled. On make-up
water alone the 2 m² ISSG evaporator is roughly 3× undersized: the recycle loop
is load-bearing, not a refinement.

### Nutrient Recycling Closure
| Nutrient | Closure | Previously published |
|---|---|---|
| Nitrogen (N) | **0.8%** ❌ | 24.5% |
| Phosphorus (P) | **0.8%** ❌ | 88.6% |

As built, with the equipment this design specifies. Were a struvite
precipitation unit installed, phosphorus would reach **74.2%** and nitrogen
**5.4%** — see `02_WATER_Simulations/nutrient_recovery.py`.

The old figures divided recovered nutrients by a biomass demand that was 3.4×
too large in the numerator's favour; N and P are also fed as elements rather
than as nitrate and phosphate salts, which is why the WATER block carries a
−2.70% mass residual. Both numbers are now below any defensible closure claim.

### Block Mass Residuals (new — previously summed and ignored)
| Block | Residual |
|---|---|
| SUN | 0.00% ✅ |
| WATER | −2.70% ❌ (N/P fed as elements) |
| FIRE | 0.01% ✅ |
| TERRE | 0.00% ✅ |

### Systemic EROI — one definition, in `00_Orchestrator/eroi.py`
| Metric | Value |
|---|---|
| Energy out (exported fuels) | 29,073 W |
| of which surplus syngas | 1,631 W |
| Energy in (net HTL + auxiliaries) | **720,549 W** |
| HTL demand after 39% recovery | 7,557 W |
| of which lighting + auxiliaries (derived) | **713,532 W** |
| Solar incident (excluded from both sides) | 1,600 W |
| **EROI** | **0.0328** |
| **Gate (> 3.5)** | **❌ FAIL — short by ~93×** |
| Recovery needed to just pass | **unreachable by heat recovery alone** |

**What changed.** The repository had two incompatible EROI definitions. The one
that produced **2.04** counted 1,472 W of *absorbed sunlight* as an energy
output while applying no heat recovery at all; the MDO model used a third
formula again. Both now call `eroi.systemic_eroi()`, which excludes incident
solar from both sides, nets syngas against the pyrolyzer's own demand, and takes
heat recovery as an explicit parameter defaulting to the exchanger's measured
effectiveness. Embodied energy is still excluded — this is an operating EROI,
not a life-cycle one.

### Root Cause Analysis
1. **The heat exchanger is undersized, but not fatally.** 39% recovery still
   clears the 3.5 gate; 34.5% is the break-even. Getting to 85% needs **14.8 m**
   of this geometry, not the 8 m previously recommended.
2. **The recalcitrance gate fails.** O:C at the flowsheet's 500 °C pyrolysis
   setpoint is **0.247** against a 0.2 target; 554 °C is required. This is now
   the binding design defect, not the EROI.
3. **Nutrient closure is far worse than published** (N 0.8%, P 0.8%), so
   external fertiliser dominates. Struvite precipitation on the HTL aqueous
   phase is now modelled (`nutrient_recovery.py`) and would bring phosphorus
   to 74.2% — but no such unit is specified, so the plant is not credited
   with it. Nitrogen is the harder half and stays that way: struvite is one
   N per P against a culture wanting sixteen, so it cannot return more than
   **6.25%** of the nitrogen demand at any recovery. The published 24.5% is
   3.9× that ceiling, and the published 88.6% phosphorus closure would need
   95.5% of the feed's P in the liquor against a review figure of 80%.

### Projected EROI — *not computed, do not cite*
The previous "+85% recovery → 8.5, +70% N → 9.2, + syngas co-firing → 12.0"
table was a hand calculation no script performed. `eroi.recovery_needed_for_gate()`
answers the one question of that kind that is actually defensible. The others
are removed rather than restated.

---

<a name="verdict"></a>
## Summary & Verdict

**The twin no longer says "cleared for physical build".** After the physics
corrections:

* EROI **fails** (0.0328 vs 3.5), and is not reachable by heat recovery at all.
  It read 3.75 and passed until the lighting load stopped being asserted; see
  *The 200 W that was really 768 kW* below.
* The **O:C recalcitrance gate fails** (0.247 vs 0.2 at the 500 °C setpoint).
* **Recovery is 39%** against an 85% design target, needing 14.8 m of exchanger.
* **Nutrient closure fails** (N 0.8%, P 0.8% as built).
* The **fermentation, algal-growth, and wicking models are assumed correlations**
  fitted to nothing, several of them centred on the setpoints they appear to
  validate. No CFD, FEA, FBA or chemical-kinetics engine runs anywhere in this
  repository.

* The **net carbon balance fails**: on RTE's 19.6 gCO2e/kWh the LED
  photobioreactor emits 2.21 kg CO2e to fix 1.8504 kg, a net **source** of
  +0.36 kg per kg of dry biomass (1.19x). See below.

* The **shear question is undecidable** and the 50 Pa threshold behind the
  "no shear problem" claim has no source for this organism. At the stated
  pump power the Kolmogorov length is 51 µm against a trichome 200–500 µm
  long: the eddies are already smaller than the filament.

**Five of five gates fail.** Nothing here is a basis for building hardware.

---

## The six model corrections of 2026-12-27

| # | What was asserted | What replaced it | Effect on the twin's output |
|---|---|---|---|
| 1 | µ_max = 0.35 /hr (1.98 h doubling), × up to 3 for flashing light | µ_max = 0.4 /d, a parameter, × a cardinal-temperature term, clipped; a guard rejects any doubling under 10 h | Productivity **42 → 0.70 g/L/day**, inside the measured 0.5–2 band. LED frequency now changes **nothing** at all, so the 25 Hz setpoint has no support left |
| 2 | `kla = 0.05  # 1/s` (= 180 /h), constant in gas flow | kLa(Ug) in **1/h**, plateau above Ug ≈ 4.2 × 10⁻³ m/s, capped at 150 /h; per-second values refused | **10.86 /h** at the design geometry. Ten times the gas past the plateau changes it by 0% |
| 3 | `fixation_eff = 0.70`, no source, no complement | CUE = 0.65 (measured 0.5–0.8) + an explicit **outgassing stream** | Cylinder needs **2.85 kg CO₂ per kg dry** against 1.8504 stoichiometric — a 54% overhead. EROI 0.0375 → 0.0352 |
| 4 | One 50 Pa lysis threshold | Kolmogorov length vs trichome geometry; **no verdict given** | λ = **51 µm** at 0.15 W/kg vs a 200–500 µm filament. New gate 5 fails on the missing measurement |
| 5 | — | Lighting sensitivity sweep, reported not applied | **0 of 27** buildable combinations flip the sign on the EU average; 24 of 27 do on the French grid |
| 6 | Correlations presented as validated | `VALIDATION_DATASET.md`, empty, wired to `is_calibrated()` | Four modules now print **NOT CALIBRATED** |

### What item 1 did to the frequency claim

With µ bounded by a measured maximum, the flashing-light enhancement
saturates against that ceiling at **every** frequency from 1 to 100 Hz. The
sweep is perfectly flat. The model therefore says the LED frequency changes
nothing — not that 25 Hz is optimal, and not that it is suboptimal. Settling
it needs point 5 of the validation dataset.

### What item 5 did to the carbon conclusion

| Grid | Allows | Drawn | Cut needed | Buildable combinations that flip |
|---|---|---|---|---|
| 19.6 gCO₂e/kWh — FR production | 93.4 kWh/kg | 112.8 | **17%** | 24 of 27 |
| 29.0 — FR life-cycle | 63.1 | 112.8 | **44%** | 14 of 27 |
| 210 — EU-27 | 8.7 | 112.8 | **92%** | **0 of 27** |

On the European average the lighting chain is not the lever at all, even in
the physically-allowed-but-unbuilt band up to 5.52 µmol/J. The grid is, and
this factory does not control it.

---

## Electricity and carbon of the LED photobioreactor

`00_Orchestrator/energy_carbon.py`, new in this change, computes the
reactor's electricity from three separate parameters — luminaire photon
efficacy (3.2 µmol/J at the fixture), biomass yield on light (1.0 g dry
biomass per mol PAR photons) and an auxiliary load factor (×1.3) — instead of
one lumped efficiency, and takes **grid carbon intensity as an input**.

| Grid (gCO₂e/kWh) | Emitted (kg/kg dry) | Fixed | Net | Verdict |
|---|---|---|---|---|
| 19.6 — FR generation, RTE 2025 | 2.21 | 1.8504 | **+0.36** | net SOURCE (1.19×) |
| 29.0 — FR life-cycle, RTE 2025 | 3.27 | 1.8504 | **+1.42** | net SOURCE (1.77×) |
| 210 — EU-27, Ember 2025 | 23.70 | 1.8504 | **+21.85** | net SOURCE (12.81×) |

* Specific electricity: **86.8 kWh/kg** for light alone, **112.8 kWh/kg** with
  auxiliaries — within 10% (9.9%) of the **102.71 kWh/kg** published for a
  light-guiding PBR LCA.
* **Break-even grid intensity: 16.2 gCO₂e/kWh.** No national grid we are aware of is below it,
  and neither is dedicated utility PV at ~41 gCO₂e/kWh life-cycle. *Improving
  the grid cannot fix this.*
* It is not a wall, though: the reactor may draw up to **93.4 kWh/kg** on the
  French grid and still be a sink — a **17% cut** in specific electricity. At
  both physical ceilings (4.5 µmol/J, 1.8 g/mol, lighting only) it draws
  34.3 kWh/kg, break-even rises to 53.3 gCO₂e/kWh, and it *is* a sink in
  France and on PV — but still a heavy source on the EU average.

### Two carbon currencies, never summed

The flowsheet now reports them apart, because adding them is the standard way
a biorefinery overstates its climate benefit:

* **FIXED** — CO₂ pulled into biomass. A loan: the biocrude, ethanol and
  syngas are all burnt downstream, which returns it. 12.46 kg/hr.
* **SEQUESTERED** — carbon locked in biochar, at a conservative 0.5 hundred-year
  permanence (the design fails its own O:C recalcitrance target, so the
  low IPCC tier is the only defensible one). 0.32 kg/hr, **2.5% of fixed**.
* **EMITTED** by the lighting: 15.06 kg/hr. Net removal **−14.75 kg/hr**.

Bottled industrial CO₂ fed to the reactor is a **displacement** of an emission
that was already going to happen, not a removal.

### The 200 W that was really 768 kW

`WATERCycloreactor` used to assert a 200 W parasitic load: a 150 W pump plus a
50 W LED array. The photon budget says the lighting **alone** needs **768 kW**
to grow the 6.81 kg/hr of dry biomass the flowsheet claims — the lighting term
was understated by **~3842×**.

Because energy IN was dominated by the HTL thermal demand (7,557 W) rather
than by that 200 W, the error did not propagate to EROI at 3842×: it inflated
it by about **100×**. **The 3.75 this report used to quote was an upper bound
by that factor.**

On Xav Kal's decision of 2026-12-27, the load is now **derived** from
`energy_carbon.py` rather than asserted, so the two models cannot drift apart
again, and the EROI gate is allowed to fall red rather than be rescued:

| | Before | After |
|---|---|---|
| Parasitic electrical load | 200 W (asserted) | **713,532 W** (derived, at CUE 0.65) |
| Energy IN | 7,757 W | **720,549 W** |
| Systemic EROI | 3.75 ✅ | **0.0328 ❌** |
| Gates passing | 1 of 4 | **0 of 5** |

Nothing was retuned to soften this and **no gate threshold was moved** — the
3.5 target, the 0.2 O:C target and the 85% recovery target are all unchanged,
and a test pins them. The pump's 150 W is not added on top of the derived
figure: `energy_carbon.py`'s ×1.3 auxiliary factor already covers pumping,
thermal regulation, control and harvesting, so adding it would double-count.

How the culture is lit is now an explicit parameter, `light_source`, rather
than an assumption inside a constant. `SOLAR_DAYLIGHT` charges no lighting
electricity but prints a warning that the twin sizes **no** aperture, diurnal
cycle or light-guiding optic, so it is an unsupported claim rather than an
improvement. `LED_ELECTRIC` — what the project actually builds, and what the
ESP32 firmware drives — remains the default.
