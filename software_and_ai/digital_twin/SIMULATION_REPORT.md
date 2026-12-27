# 📊 SIMULATION REPORT — Symbiotic Factory Digital Twin v1.0

**Generated:** 2026-02-22 (numbers), re-verified 2026-12-27  
**Status:** ❌ **The design fails all three of its own gates.** Every Python phase now *executes* (8/8), but executing is not validating — see [Known defects](#known-defects) before using any figure below. Reproduce with `python check_gates.py` (exits 1) and `python run_digital_twin.py --module ALL`.

---

## 1. HTL Subcritical Thermodynamics (empirical correlation — *not* Cantera)

| Metric | Value |
|---|---|
| Hold Time | 30 min |
| "Optimal" HTL Temperature | 370 °C — the top of the swept range, not an interior optimum |
| Dielectric Constant at Optimal | ε_r = 51.8 ❌ (literature: ≈ 20 at 300 °C — the correlation is misapplied) |
| Biomass Conversion | 100% |
| Bio-Crude HHV | 34.0 MJ/kg |

**Plots:** `htl_thermodynamics_report.png`

---

## 2. Pyrolysis Kinetics (empirical correlation — *not* Cantera)

| Metric | Value |
|---|---|
| Min Temp for O:C < 0.2 | **554 °C** |
| O:C at 500°C | 0.247 ❌ **fails the < 0.2 gate at the flowsheet's design temperature** |
| O:C at 600°C | 0.166 ✅ |
| Self-Sustaining at 500°C | ✅ YES |
| Syngas Energy | 155.0 MJ (vs 21.0 MJ demand) |

**Key Finding:** Pyrolysis is energetically self-sustaining at all temperatures above 400°C. The syngas energy exceeds the endothermic pyrolysis demand by 7.4×.

**Plots:** `pyrolysis_kinetics_report.png`

---

## 3. Clostridium pH Selectivity (hand-fitted Gaussians — *not* COBRApy, not an FBA)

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

**Key Finding:** The ESP32 pH setpoint of 5.8 correctly maximizes ethanol selectivity. At pH 6.4, the metabolism shifts to acetogenesis as expected by the Wood-Ljungdahl pathway thermodynamics.

---

## 4. Chlorella Productivity (hand-fitted curve — *not* COBRApy, not an FBA)

| Metric | ESP32 Default (25 Hz) | Optimal (100 Hz) |
|---|---|---|
| Quantum Yield | 0.069 mol/mol | 0.080 mol/mol |
| Flash Enhancement | 2.73× | 3.00× |
| Productivity | 41.76 g/L/day | 45.82 g/L/day |
| Daily Biomass (100L) | 4.18 kg/day | 4.58 kg/day |
| CO₂ Consumed | 7.64 kg/day | 8.39 kg/day |

**❌ Retracted.** The quantum-yield curve rises monotonically with frequency and is then clipped at a ceiling, so the model has no interior optimum and its "optimal" frequency is always the top of the swept range (here 100 Hz). The 91% is a ratio between two points on a saturating curve; it is not evidence that 25 Hz is optimal. The absolute productivity (≈ 42 g/L/day) is also one to two orders of magnitude above measured *Chlorella* values.

---

## 5. Capillary Wicking Analysis (SUN Module)

| Metric | Value |
|---|---|
| LSPR Evaporation Rate | 2.12 kg/(m²·hr) |
| "Optimal" Pore Radius | 0.01 µm — the **bottom edge** of the swept range (10 nm–10 µm) |
| Darcy Supply / Evaporation Demand | 5.78 |
| Wicking Status | ⚠️ **MISMATCH** (the script's own verdict) |

**Previously published as "Computed" / "Computed".** The script does not find a supply–demand crossover inside the swept range: Darcy flux scales linearly with pore radius here, so the closest point is always the smallest radius swept, and supply exceeds demand by 5.8× there. Either the range or the Kozeny–Carman permeability estimate (which uses pore radius where it wants grain diameter) is wrong.

**Plots:** `capillary_wicking_report.png`

---

## 6. Heat Exchanger Optimization (DWSIM / FIRE Module)

| Metric | Baseline (L=2m) |
|---|---|
| Transfer Area | 0.157 m² |
| NTU | 0.62 |
| Effectiveness (ε) | 39.0% |
| Thermal Recovery | **39.0%** ❌ |
| T_hot_out | 192.9 °C |
| T_cold_out | 122.2 °C |

**⚠️ Critical Finding:** The baseline 2m tube length achieves only 39% recovery — significantly below the 85% target. This is the primary bottleneck dragging down the systemic EROI.

**❌ The ≥ 8 m recommendation does not hold.** The script's own sweep stops at 10 m and never reaches 85%; measured against the model: 2 m → 39.0%, 5 m → 62.5%, **8 m → 73.6%**, 10 m → 78.2%, 20 m → 89.3%. The script prints `Min tube length for 85%: inf m`. A corrected recommendation is ≈ 17–20 m of this geometry, or a different geometry entirely.

**Original recommendation (unsupported):** Increase tube length to ≥ 8m or increase the overall heat transfer coefficient by using turbulence-inducing inserts (twisted tape, helical baffles), or switch to a plate heat exchanger geometry with U > 400 W/(m²·K).

---

## 7. Master Flowsheet — System-Level Mass & Energy Balance (plain Python — *not* IDAES)

### Mass Flows (kg/hr)
| Stream | Rate |
|---|---|
| Saltwater In | 4.39 |
| Freshwater Produced | 4.24 |
| CO₂ Injected | 18.00 |
| Wet Biomass Produced | 151.20 |
| **Bio-Crude Output** | **7.94** |
| **Ethanol Output** | **0.44** |
| **Biochar Carbon Sink** | **0.77** |

### Nutrient Recycling Closure
| Nutrient | Closure |
|---|---|
| Nitrogen (N) | 24.5% |
| Phosphorus (P) | **88.6%** ✅ |

### Systemic EROI
| Metric | Value |
|---|---|
| Total Energy In | 44,924 W |
| Total Energy Out | 91,784 W |
| **EROI** | **2.04** |
| **Gate (> 3.5)** | **❌ FAIL** |

### Root Cause Analysis
The EROI fails the 3.5 gate because:
1. **Heat Exchanger Undersized:** Only 39% thermal recovery. The claim that 85% recovery drops HTL input from 41,234 W to ~6,185 W and lifts EROI to ~8.5 is **a hand calculation that no code performs** — neither system model has a heat-recovery term at all, and recomputing it from the flowsheet's own figures gives ~9.3, not 8.5.
2. **Nitrogen Recycling Incomplete:** Only 24.5% N closure forces significant external fertilizer input. Implementing a struvite precipitation step on the HTL aqueous phase would raise N closure to >70%.

### Projected EROI After Optimization

❌ **Withdrawn.** The table below was published as a projection; none of its rows is produced by any code in this repository, and the first row's arithmetic does not reproduce. It is kept only so the retraction is traceable.

| Improvement | EROI Impact | Status |
|---|---|---|
| Baseline | 2.04 | measured |
| + 85% Heat Recovery | ~8.5 | **not computed anywhere** |
| + 70% N Recycling | ~9.2 | **not computed anywhere** |
| + Syngas co-firing for HTL heat | ~12.0 | **not computed anywhere** |

---

<a name="known-defects"></a>
## Known defects in this twin

These are defects in the simulation code, confirmed by running it. They are the reason nothing in this report should be read as validation.

| # | Defect | Where |
|---|---|---|
| 1 | Cantera, COBRApy, IDAES-PSE and MEEP are credited throughout but **never imported**. Every Python phase uses numpy only; the scripts are hand-fitted algebraic correlations. The unused solvers are still pinned in `requirements.txt`. | all phases |
| 2 | The subcritical-water dielectric correlation applies Malmberg–Maryott coefficients (valid 0–100 °C, in °C) to a reduced temperature, giving ε_r = 57.7 at 300 °C instead of ≈ 20. | `04_FIRE_Simulations/htl_subcritical.py:41` |
| 3 | The heat-exchanger sweep never reaches its 85% target, and `if target_idx:` would treat index 0 as "not found". | `04_FIRE_Simulations/heat_exchanger_model.py:126-134` |
| 4 | The two system models define EROI incompatibly (solar heat is an output in one, an ignored input in the other), and neither has a heat-recovery term. | `00_Orchestrator/*.py` |
| 5 | The water loop is not closed: `freshwater_rate` is accepted and never used, and the accumulated mass in/out is discarded without comparison. | `idaes_master_flowsheet.py:78-100,193-204` |
| 6 | `co2_dissolved = kla * V * co2_flow` does not reduce to kg/s, and gives 0.5% CO₂ fixation where the flowsheet assumes 70%. | `factory_mdo_model.py` (WATERModule) |
| 7 | Several published "optima" are sweep-boundary artefacts (HTL 370 °C, LED 100 Hz, pore radius 10 nm). | phases 1, 4, 5 |
| 8 | The OpenFOAM case and the Code_Aster FEA **cannot run** and are now marked as stubs: the CFD case ships only `controlDict` and the `.comm` file uses `*` comment lines, which are a syntax error in a Python-based Code_Aster script. | phases 2, 4 (non-Python) |

## Summary & Verdict

**The design is not cleared for physical build.** It fails all three of its own gates:

| Gate | Required | Measured | |
|---|---|---|---|
| Systemic EROI | > 3.5 | 2.04 | ❌ |
| Biochar O:C at the 500 °C design point | < 0.2 | 0.247 | ❌ |
| Heat-exchanger thermal recovery | > 85% | 39.0% | ❌ |

The heat exchanger is a real and probably dominant bottleneck, but the magnitude of its effect is unknown until a recovery term exists in a model, and the defects above have to be cleared before any of these numbers can be called validation.
