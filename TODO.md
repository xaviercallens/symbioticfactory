# 📋 Symbiotic Factory — what is left, 2026-12-29

> Written when the v2 pull requests were merged. Nothing here is a feature
> request. Every entry is a measurement that has never been taken, a model
> that does not exist, a design gate that fails, a decision that belongs to
> the maintainer, or a deliverable that is empty.
>
> **The headline, so it is not buried:** `check_gates.py` reports **6 of 6
> design gates NOT met**. The design is **not cleared for physical
> construction**. That is a result, not a broken pipeline, and no threshold in
> this repository is to be moved to make a gate pass.

---

## 🚦 The six failing gates, and why each one fails

| Gate | Threshold | Measured | Why it fails |
|---|---|---|---|
| Systemic EROI | > 3.5 | **0.03** | The LED photobioreactor draws 112.8 kWh per kg of dry biomass. This is two orders of magnitude off, not a tuning problem. |
| Biochar O:C at 500 °C | < 0.2 | **0.247** | The correlation's own output misses its recalcitrance target. |
| HX thermal recovery | > 85% | **25.2%** | The 2 m concentric tube, with *U* = 86.5 W/(m²·K) **computed** from the correlations rather than asserted. The shortest tube reaching 85% is **28.04 m — 14× the baseline** — and even that overshoots to 89.0%, because the target falls inside a correlation discontinuity where the cold side crosses Re = 3000: **no length yields exactly 85%**. |
| Net CO₂ at 19.6 gCO₂e/kWh | < 0 | **+0.36 kg/kg** | A net **SOURCE** on the cleanest real grid there is. A 16% cut in specific electricity flips the sign; a cleaner grid cannot. |
| Shear question decidable | trichome length measured | **not measured** | λ_Kolmogorov = 51 µm against a filament nobody has measured. → [#23](https://github.com/xaviercallens/symbioticfactory/issues/23) |
| Char characterised | O:C measured for this feedstock | **not measured** | Interpolated from published algal char. Nobody has characterised THIS char. → [#25](https://github.com/xaviercallens/symbioticfactory/issues/25) |

Reproduce: `cd software_and_ai/digital_twin && python check_gates.py` (exits 1).

---

## 🔬 Still to be measured physically — nothing in this repository can supply these

- [ ] **Trichome length distribution.** Gate 5 is undecidable without it; the twin computes the Kolmogorov length and deliberately gives no verdict. → [#23](https://github.com/xaviercallens/symbioticfactory/issues/23)
- [ ] **Char H:Corg and organic carbon on the kiln's own feed.** Gate 6 fails because nobody has measured this char; H:C is interpolated from published algal char, and at the interpolated 1.012 the IPCC gives **no tier at all**. → [#25](https://github.com/xaviercallens/symbioticfactory/issues/25) · [`03_TERRE_Simulations/pyrolysis_kinetics.py:220`](software_and_ai/digital_twin/03_TERRE_Simulations/pyrolysis_kinetics.py#L220)
- [ ] **ICP-OES phosphorus partition across the four HTL streams.** The 0.8% recovery figure is a placeholder. → [#24](https://github.com/xaviercallens/symbioticfactory/issues/24)
- [ ] **CHNS elemental analysis of the culture.** Decides 0.505 (generic) against 0.48119 (*A. platensis*' published formula) — a **4.95% swing on every CO₂ figure** in the twin. → [`twin/stoichiometry.py`](software_and_ai/digital_twin/twin/stoichiometry.py)
- [ ] **A growth curve on this strain under this lighting.** Would also decide µmax: 0.4 /d here against 1.44 /d in OpenCycloInitiative. → [#27](https://github.com/xaviercallens/symbioticfactory/issues/27)
- [ ] **A Code_Aster FEA report for the HTL vessel (SF > 1.67).** `htl_autoclave_fea.comm` cannot run — its `*` comment lines are a syntax error in a Python-based `.comm` file and no mesh is committed. `.github/CONTRIBUTING.md` requires this report for any `hardware/` change in FIRE, which makes that requirement **currently unmeetable from this repository alone**.
- [ ] **Rheology of the algal slurry.** The heat-exchanger model uses **water properties** for the cold side; the real stream is non-Newtonian and has no measured rheology anywhere in this project, so every thermal-recovery figure in this repository is an **upper bound, not a prediction**.
- [ ] **Every row of [`VALIDATION_DATASET.md`](software_and_ai/digital_twin/VALIDATION_DATASET.md).** It is empty on purpose and wired to `is_calibrated()`; four modules print **NOT CALIBRATED** because of it.

## 🧮 Still to be modelled

- [ ] **A validated light-transfer model.** There is none, and without one the growth model's productivity is an assertion whatever number it carries. → [#22](https://github.com/xaviercallens/symbioticfactory/issues/22)
- [ ] **Fix the WATER block's dead volume.** `self.volume` is written and **read nowhere**: biomass comes from the CO₂ feed rate through a carbon balance, so 0.1 m³ and 10 m³ give bit-for-bit identical output. The volume it ignores would have implied **1517.5 g/L/day** against 0.70 from `chlorella_flux.py` and a measured band of 0.5–2.0. The fix is to take the minimum of the carbon balance and volume × productivity, which needs a productivity ceiling first (see above). → [`00_Orchestrator/idaes_master_flowsheet.py:172`](software_and_ai/digital_twin/00_Orchestrator/idaes_master_flowsheet.py#L172)
- [ ] **A heat-exchanger geometry that can reach 85%.** Not by length: 28.04 m is 14× the baseline, and the model's own caveat is that the cold side is modelled with **water properties** while the real stream is a non-Newtonian algal slurry **with no measured rheology anywhere in this project**. Recovery as reported is an **upper bound, not a prediction**. A higher *U* or a different geometry is wanted — and the slurry rheology is a measurement nobody has taken. → gate 3
- [ ] **Complete the OpenFOAM case.** `02_WATER_Simulations/openfoam_setup/` holds only `controlDict`; it needs `blockMeshDict`, `fvSchemes`, `fvSolution`, `constant/*` and a `0/` field directory before it can mesh or solve.
- [ ] **Replace the misapplied dielectric correlation** in `htl_subcritical.py` with IAPWS/Fernández.
- [ ] **Either implement the credited solvers (Cantera, COBRApy, IDAES, MEEP) or finish relabelling the scripts** as the empirical correlations they are, and drop the unused pins.
- [ ] **Regenerate `SIMULATION_REPORT.md`.** Its heat-exchanger section is stale against the code; the gate count was wrong until today. → [#21](https://github.com/xaviercallens/symbioticfactory/issues/21)

## 🚫 What the simulations REFUTE

Results, not gaps. The v2 merges produced these, and they contradict what this
repository used to claim:

- **The photobioreactor is a net carbon SOURCE on every real grid**, dedicated PV included. At 19.6 gCO₂e/kWh it emits 2.21 kg CO₂e to fix 1.8504 — +0.36 kg per kg dry, 1.19×. On the EU-27 average it is 12.81×. **Improving the grid cannot fix this; improving the reactor can** — 24 of 27 buildable lighting combinations flip the sign on the French grid, **0 of 27** on the EU average.
- **Productivity was overstated by about sixty times.** 42 g/L/day → **0.70**, inside the measured 0.5–2.0 band. With it, **LED flashing frequency now changes nothing at all**, so the 25 Hz setpoint has no support left.
- **kLa was overstated by about seventeen times** and was constant in gas flow: `0.05 1/s` (= 180 /h) → **10.86 /h** from a correlation. Ten times the gas past the plateau changes it by 0%.
- **The 50 Pa lysis threshold is withdrawn** and nothing replaces it — the twin reports the Kolmogorov length and **gives no verdict**.
- **85% heat recovery is unreachable by lengthening the tube,** and the old 39% figure was optimistic by ~1.7×. *U* was **asserted** at 150 W/(m²·K); computed from the geometry and the flow it is **86.5**, and recovery falls from 39.0% to **25.2%**.
- **The CO₂ ratio was a rounded assertion.** 1.83 was `0.505 × 44.01/12.011` rounded down; it is now derived, 1.8504, everywhere.

## ❓ Decisions that are Xav's, not the code's

- [ ] **Biochar permanence: IPCC 2019 Refinement or European Biochar Certificate?** They key permanence on different properties and give different answers, and the EBC would admit char this twin's own gate rejects. **[PR #11](https://github.com/xaviercallens/symbioticfactory/pull/11) proposes one answer and is deliberately NOT merged.** Until it is settled, `BIOCHAR_PERMANENCE_FRACTION = 0.5` is a placeholder standing in for a decision. → [`00_Orchestrator/energy_carbon.py:360`](software_and_ai/digital_twin/00_Orchestrator/energy_carbon.py#L360)
- [x] **CO₂ per kg of dry biomass: 1.83 or 1.8504?** **Decided 2026-12-29: 1.8504, the derivation.** → [#26](https://github.com/xaviercallens/symbioticfactory/issues/26)
- [ ] **Branch protection on `main`.** `CODEOWNERS` routes review requests; it enforces nothing, and only the repository owner can turn protection on. Note that switching on required status checks without deciding what to do about `check_gates.py` — which exits non-zero **by design** — would block every merge. → [`.github/CONTRIBUTING.md`](.github/CONTRIBUTING.md)

## 📭 Empty deliverables, named so nobody mistakes them for finished

| Path | What is actually there |
|---|---|
| `VALIDATION_DATASET.md` | Empty rows, on purpose. Wired to `is_calibrated()`. |
| `02_WATER_Simulations/openfoam_setup/` | `controlDict` and nothing else. |
| `htl_autoclave_fea.comm` | A stub that is a syntax error, with no mesh. |
| Z-scheme CO home-build protocol | **Withdrawn** — [`SAFETY.md`](SAFETY.md) §2. Three CO-free experiments replace it. |

---

**Sister project:** [OpenCycloInitiative](https://github.com/xaviercallens/OpenCycloInitiative) — its `TODO.md` carries the same kind of list, and the two share the µmax and the carbon-fraction questions.
