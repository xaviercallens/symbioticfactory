# 🖥️ Symbiotic Factory Digital Twin

**System-level design studies for the Symbiotic Factory.**

## What actually runs

> **⚠️ One solver is real.** Only **OpenMDAO** is imported and executed. Every
> other "engine" below is a label on a short empirical correlation written in
> plain Python and NumPy, or a stub that cannot run. The file names and the
> previous version of this table said otherwise.

| Domain | What the README claimed | What the code does |
|---|---|---|
| System Optimization | **OpenMDAO** (NASA Glenn) | ✅ Really OpenMDAO (`factory_mdo_model.py`) |
| Process Flowsheet | **IDAES-PSE** (DOE/NETL) | ❌ ~400 lines of plain-Python block balances |
| Chemical Kinetics | **Cantera** (Caltech) | ❌ Two Arrhenius expressions, no mechanism file |
| Biology | **COBRApy** (UCSD/NIH) | ❌ Hand-tuned Gaussian and saturating curves; no stoichiometric matrix, no LP, no FBA |
| Water thermodynamics | correlation "confirmed by Uematsu & Franck" | ⚠️ Now tabulated IAPWS data (`water_dielectric.py`); was a 0–100 °C fit used at 300 °C |
| Heat exchanger | **DWSIM** | ❌ ε-NTU by hand (which is fine — but it is not DWSIM) |
| Fluid Dynamics | **OpenFOAM** | ❌ Stub: the case directory has no `system/` or `0/` files |
| Structural FEA | **Code_Aster** | ❌ Stub: the `.comm` file is not valid Code_Aster input |
| Photonics | **MEEP** (MIT) | ❌ Stub: a `.ctl` file nothing executes |
| Transient Dynamics | **OpenModelica** | ❌ No model file exists |

The empirical correlations are not worthless — ε-NTU, Arrhenius and
Kozeny–Carman are the right first-order tools — but none of them is calibrated
against measurements, and several are centred on the very setpoints they appear
to validate.

## Directory Structure

```
digital_twin/
├── requirements.txt              # Python dependencies
├── TODO.md                       # Implementation roadmap
├── run_digital_twin.py           # Master orchestration script
├── 00_Orchestrator/
│   ├── factory_mdo_model.py      # NASA OpenMDAO: system-level EROI optimization
│   ├── eroi.py                   # the single EROI definition, used by both models
│   └── idaes_master_flowsheet.py # plain-Python mass & energy balance (NOT IDAES)
├── 01_SUN_Simulations/
│   ├── capillary_wicking.py      # Darcy/Washburn wicking vs evaporation
│   └── lspr_nanoparticles.ctl    # MEEP: never run
├── 02_WATER_Simulations/
│   └── openfoam_setup/           # OpenFOAM STUB: case is incomplete
├── 03_TERRE_Simulations/
│   └── pyrolysis_kinetics.py     # Arrhenius correlation (NOT Cantera)
├── 04_FIRE_Simulations/
│   ├── water_dielectric.py       # tabulated IAPWS static permittivity of water
│   ├── htl_subcritical.py        # subcritical water HTL correlation (NOT Cantera)
│   ├── htl_autoclave_fea.comm    # Code_Aster: 250-bar pressure vessel FEA
│   ├── heat_exchanger_model.py   # ε-NTU thermal recovery sweep
│   └── heat_exchanger.dwxml      # unused DWSIM file; nothing reads it
└── 05_WETWARE_Simulations/
    ├── clostridium_flux.py       # assumed pH selectivity curves (NOT an FBA)
    └── chlorella_flux.py         # assumed quantum-yield curve (NOT an FBA)
```

## Quickstart

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run the full Digital Twin
python run_digital_twin.py --module ALL

# 3. Run one module's phases: SUN | WATER | TERRE | FIRE | SYSTEM
python run_digital_twin.py --module WATER

# 4. Run the physics regression tests
python -m pytest tests -q
```

## The Gates

| Gate | Threshold | Measured | Verdict |
|---|---|---|---|
| Systemic EROI | > 3.5 | **0.0328** (at 39% heat recovery) | ❌ |
| Biochar recalcitrance O:C | < 0.2 | **0.247** at the 500 °C setpoint, from a lignocellulosic curve; measured algal char is **0.632** | ❌ |
| Char characterised for this feedstock | measured | **ABSENT** | ❌ |
| Thermal recovery | 85% | **39%** (85% needs 14.8 m, not the 8 m documented) | ❌ |
| Net operational CO₂ | < 0 | **+0.38 kg/kg** dry at 19.6 gCO₂e/kWh | ❌ |
| Shear question decidable | measured | **trichome length ABSENT** | ❌ |
| Nutrient closure | N 24.5%, P 88.6% (published) | N **0.8%**, P **0.8%** as built; P 74.2% with a struvite unit, N capped at 6.25% by stoichiometry | ❌ |

**No gate passes.** EROI read 3.75 and passed until the LED load stopped being
asserted at 200 W and started being derived from the photon budget
(`00_Orchestrator/energy_carbon.py`): the real figure is ~768 kW, the lighting
term had been understated ~3842×, and EROI was inflated ~100×. No threshold
was relaxed.

EROI comes from one place — `00_Orchestrator/eroi.py` — and is defined as
exported fuel energy over net purchased energy, with incident sunlight excluded
from both sides, syngas netted against the pyrolyzer's own demand, heat recovery
passed in explicitly, and embodied energy excluded. It is an operating EROI, not
a life-cycle one. Two earlier and mutually incompatible definitions produced
2.04 and a never-computed 8.5; both are gone.

> **This does not clear anything for construction.** All five gates fail, and
> every correlation behind the numbers is uncalibrated — see
> [`VALIDATION_DATASET.md`](VALIDATION_DATASET.md) for the six measurements
> that would change that. See [`SIMULATION_REPORT.md`](SIMULATION_REPORT.md) for what each
> figure rests on.
