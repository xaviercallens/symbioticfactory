# 🖥️ Symbiotic Factory Digital Twin

**Multi-physics modelling of the Symbiotic Factory.** Read this section before quoting any result from it.

## Architecture — what is actually implemented

The twin was presented as 7 open-source solvers wired together. In reality only OpenMDAO is used. Everything else is a hand-fitted algebraic correlation written in numpy, or a stub that has never been executed.

| Domain | Credited engine | What the code actually does |
|---|---|---|
| System Optimization | OpenMDAO (NASA Glenn) | ✅ **really used** — `factory_mdo_model.py` builds and runs an `om.Problem` |
| Process Flowsheet | IDAES-PSE (DOE / NETL) | ❌ **not imported** — `idaes_master_flowsheet.py` is plain Python classes |
| Chemical Kinetics | Cantera (Caltech / JPL) | ❌ **not imported** — closed-form correlations in `htl_subcritical.py`, `pyrolysis_kinetics.py` |
| Biology | COBRApy (UCSD / NIH) | ❌ **not imported** — `clostridium_flux.py` and `chlorella_flux.py` are hand-tuned curves, not flux balance analyses |
| Transient Dynamics | OpenModelica (OSMC) | ⏸️ `transient_control.mo` exists, never compiled or run |
| Fluid Dynamics | OpenFOAM | 🚧 **stub** — only `controlDict` is present; the case cannot mesh or solve |
| Structural FEA | Code_Aster (EDF) | 🚧 **stub** — the `.comm` file is not valid Python and has no mesh |
| Photonics | MEEP (MIT) | ⏸️ `.ctl` files exist, never run |

The unused solvers are still listed in `requirements.txt`; installing them changes nothing about the results.

## Directory Structure

```
digital_twin/
├── requirements.txt              # Python dependencies
├── TODO.md                       # Implementation roadmap
├── run_digital_twin.py           # Master orchestration script
├── 00_Orchestrator/
│   ├── factory_mdo_model.py      # OpenMDAO: system-level MDO (really used)
│   ├── idaes_master_flowsheet.py # mass & energy balance (plain Python)
│   └── transient_control.mo      # OpenModelica: never run
├── 01_SUN_Simulations/
│   ├── capillary_wicking.py      # Darcy/Washburn wicking vs evaporation
│   └── lspr_nanoparticles.ctl    # MEEP: never run
├── 02_WATER_Simulations/
│   └── openfoam_setup/           # OpenFOAM STUB: case is incomplete
├── 03_TERRE_Simulations/
│   └── pyrolysis_kinetics.py     # syngas yield & O:C ratio (correlation)
├── 04_FIRE_Simulations/
│   ├── htl_subcritical.py        # subcritical water thermodynamics (correlation)
│   ├── heat_exchanger_model.py   # ε-NTU thermal recovery
│   ├── htl_autoclave_fea.comm    # Code_Aster STUB: does not run
│   └── wo3_photocatalyst.ctl     # MEEP: never run
├── 05_WETWARE_Simulations/
│   ├── clostridium_flux.py       # Wood-Ljungdahl pH selectivity (curves)
│   └── chlorella_flux.py         # algal photosynthetic yield (curves)
├── check_gates.py                # hard EROI / O:C / heat-recovery gate
└── tests/
    └── test_digital_twin.py      # regression tests
```

## Quickstart

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run every phase (exits non-zero if any phase fails)
python run_digital_twin.py --module ALL

# 3. Run one module's phases: SUN | WATER | TERRE | FIRE | SYSTEM
python run_digital_twin.py --module WATER

# 4. Enforce the design gates (currently exits 1)
python check_gates.py

# 5. Regression tests
pytest tests
```

`--module` is the only option. `--mode` and `--report` were documented here but never implemented; they are now rejected rather than silently ignored. `SIMULATION_REPORT.md` is maintained by hand.

## The Gate

`check_gates.py` enforces three gates and exits non-zero if any is unmet:

| Gate | Required | Measured | |
|---|---|---|---|
| Systemic EROI | > 3.5 | 2.04 | ❌ |
| Biochar O:C at the 500 °C design point | < 0.2 | 0.247 | ❌ |
| Heat-exchanger thermal recovery | > 85% | 39.0% | ❌ |

**All three currently fail, so CI is red by design.** That is the intended signal: no steel is bent until the gates are met and the defects in [SIMULATION_REPORT.md](SIMULATION_REPORT.md#known-defects) are cleared.
