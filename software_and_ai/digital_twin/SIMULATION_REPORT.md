# 📊 SIMULATION REPORT — Symbiotic Factory Digital Twin v1.0

**Generated:** 2026-02-22, physics corrected 2026-12-27  
**Status:** ❌ **The design still fails three of its four gates.** The numbers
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
| Nitrogen (N) | **7.4%** | 24.5% |
| Phosphorus (P) | **26.6%** ❌ | 88.6% ✅ |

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
| Energy in (net HTL + auxiliaries) | 7,757 W |
| HTL demand after 39% recovery | 7,557 W |
| Solar incident (excluded from both sides) | 1,600 W |
| **EROI** | **3.28** |
| **Gate (> 3.5)** | **✅ PASS** |
| Recovery needed to just pass | **34.5%** |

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
3. **Nutrient closure is far worse than published** (N 7.4%, P 26.6%), so
   external fertiliser dominates. Struvite precipitation on the HTL aqueous
   phase remains the obvious next step, but no code models it.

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

* EROI **fails** (3.28 vs 3.5). It passed at 3.75 while the ethanol stream came from an asserted 30% CO₂→CO conversion; sized from catalyst mass, that stream is zero. The earlier headline bottleneck was separately an artefact of the
  EROI definition, not of the hardware.
* The **O:C recalcitrance gate fails** (0.247 vs 0.2 at the 500 °C setpoint).
* **Recovery is 39%** against an 85% design target, needing 14.8 m of exchanger.
* **Nutrient closure fails** (N 7.4%, P 26.6%).
* The **fermentation, algal-growth, and wicking models are assumed correlations**
  fitted to nothing, several of them centred on the setpoints they appear to
  validate. No CFD, FEA, FBA or chemical-kinetics engine runs anywhere in this
  repository.

Two of four gates fail and the models behind the two that pass are uncalibrated.
Nothing here is a basis for building hardware.
