# 🖥️ Digital Twin Implementation TODO

**Status: ⚠️ PARTIAL.** Every Python phase executes (8/8) and the orchestrator now fails loudly when one does not. The non-Python phases below (OpenFOAM, Code_Aster) are **stubs that cannot run**, and the design **fails all three of its own gates** (`python check_gates.py` exits 1). See [SIMULATION_REPORT.md](SIMULATION_REPORT.md#known-defects).

---

## Phase 0: Infrastructure & Scaffolding
- [x] Create `software_and_ai/digital_twin/` directory structure
- [x] Create `requirements.txt` with all Python dependencies
- [x] Create `README.md` explaining the Digital Twin architecture
- [x] Create `run_digital_twin.py` master orchestration script

## Phase 1: The Macro-System Twin (Plant-Wide Optimization)
- [x] `00_Orchestrator/factory_mdo_model.py` — NASA OpenMDAO 4-module MDO (runs; its design variables now have non-zero derivatives, but see defects 4 and 6)
- [x] `00_Orchestrator/idaes_master_flowsheet.py` — mass & energy balance in plain Python (**does not use IDAES**; see defects 1 and 5)
- [ ] `00_Orchestrator/transient_control.mo` — OpenModelica PID transient dynamics — **not executed** (no Modelica compiler in the twin or in CI)

## Phase 2: The Fluid Twin (Multiphase CFD)
- [ ] `02_WATER_Simulations/openfoam_setup/` — multiphaseEulerFoam cycloreactor CFD — **STUB: cannot run.** Only `run_cfd.sh` and `system/controlDict` exist; `blockMeshDict`, `fvSchemes`, `fvSolution`, the `0/` fields and `constant/` properties are all missing.
- [x] `01_SUN_Simulations/capillary_wicking.py` — Darcy/Washburn porous media flow

## Phase 3: The Reaction Twin (Chemical Kinetics)
- [x] `04_FIRE_Simulations/htl_subcritical.py` — HTL thermodynamics (**does not use Cantera**; dielectric correlation is wrong, defect 2)
- [x] `03_TERRE_Simulations/pyrolysis_kinetics.py` — pyrolysis & O:C ratio (**does not use Cantera**)
- [x] `04_FIRE_Simulations/heat_exchanger_model.py` — ε-NTU Economizer optimization

## Phase 4: The Hardware Twin (Mechanical FEA)
- [ ] `04_FIRE_Simulations/htl_autoclave_fea.comm` — Code_Aster 250-bar Von Mises FEA — **STUB: cannot run.** A `.comm` file is a Python script, but 41 lines begin with `*`, which is a syntax error, and `LIRE_MAILLAGE` has no mesh to read (none is committed). No safety factor has been computed from it.

## Phase 5: The Wetware & Photon Twin (Biology & Optics)
- [x] `05_WETWARE_Simulations/clostridium_flux.py` — Wood-Ljungdahl pH selectivity (**not an FBA, does not use COBRApy**)
- [x] `05_WETWARE_Simulations/chlorella_flux.py` — photosynthetic yield (**not an FBA, does not use COBRApy**; no interior optimum, defect 7)
- [ ] `01_SUN_Simulations/lspr_nanoparticles.ctl` — MIT MEEP Ag LSPR FDTD — **not executed** (MEEP is never installed or invoked by the twin or by CI)
- [ ] `04_FIRE_Simulations/wo3_photocatalyst.ctl` — MIT MEEP Ag/WO3 Z-scheme FDTD — **not executed** (same reason)

## Phase 6: Integration & CI/CD
- [x] `run_digital_twin.py` — Master orchestration script
- [x] `.github/workflows/digital_twin_ci.yml` — GitHub Actions CI pipeline (push, PR and manual; runs the tests, the full twin and the design gates)
- [x] `Dockerfile` — Reproducible simulation environment

## Phase 7: Validation & Documentation
- [x] Run every Python phase end-to-end (8/8 execute; `run_digital_twin.py` exits non-zero if any fails)
- [x] Generate `SIMULATION_REPORT.md` with all results
- [x] Identify critical bottleneck (heat exchanger undersized; the EROI gate
      itself read 3.75 under the one defensible definition (2.04 came from an
      indefensible one), but that 3.75 rested on a 200 W asserted LED load.
      With the load derived from the photon budget and the ethanol stream sized
      by catalyst mass, EROI is 0.0328 and fails.
      The binding failure is biochar O:C 0.247 at the 500 °C setpoint)
- [x] Add regression tests (`tests/test_digital_twin.py`) and a hard gate check (`check_gates.py`)
- [ ] ~~Project optimized EROI (> 8.5 with 85% heat recovery)~~ — **withdrawn**: not computed by any code here
- [ ] Replace the dielectric correlation; add a heat-recovery term; close the water balance
- [ ] Either implement the credited solvers or finish relabelling the scripts as empirical correlations
- [ ] Meet the three design gates
