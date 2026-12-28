# 🤝 How to Contribute to the Symbiotic Factory

We are decentralizing gigaton-scale carbon removal. We need a planetary coalition of hackers, engineers, and scientists. Here is how you can help:

---

## 📐 Hardware / CAD Engineers
**Current Bounties:** 
* Generate `.STEP` exports from the existing OpenSCAD scripts in `01_SUN`, `02_WATER` modules for direct use in FreeCAD/Fusion360.
* Design the tangential base manifold for the WATER cycloreactor that directs incoming water at $90^\circ$ to initiate the cyclonic vortex.
* Improve the TLUD retort air damper mechanism for finer temperature control during pyrolysis.

**Rules:** Prefer open-source CAD (FreeCAD, OpenSCAD, Blender). Always upload neutral formats (`.STEP`, `.IGES`, `.STL`).

## 💻 Embedded Devs / AI Engineers
**Current Bounties:**
* Build a web dashboard (ESP32 → MQTT → Node-RED or Grafana) for remote monitoring of reactor telemetry.
* Implement adaptive LED frequency control using live OD sensor feedback in the ESP32 firmware.
* Expand the Digital Twin to support multi-objective optimization (maximize EROI + minimize water use simultaneously).

**Rules:** Comment your code thoroughly. Include wiring diagrams (Fritzing/KiCad).

## 🧬 Chemists / Bio-Hackers
**Current Bounties:**
* ~~Improve the $Ag/WO_3$ Z-Scheme photocatalyst synthesis protocol to increase solar-to-CO conversion efficiency using garage-accessible chemicals.~~ **This bounty is withdrawn.** [SAFETY.md](../SAFETY.md) §2 withdraws the home-build CO protocol, so we are not asking anyone to make that step work better in a garage. In its place: the three CO-free experiments in [Z_Scheme_Photocatalyst_Synthesis.md](../04_FIRE_Biorefinery/wetware_chemistry/Z_Scheme_Photocatalyst_Synthesis.md) §5 — photocatalyst characterisation, $CO_2$ uptake without reduction, and the Wood-Ljungdahl step fed from a certified cylinder rather than a home reactor — all of which need the same skills and none of which generate CO at home.
* Test alternative algal strains (*Nannochloropsis*, *Scenedesmus*) for higher lipid content and report growth curves.
* Establish a P2P mailing network for sharing high-lipid halotolerant microalgae and extreme gas-fermenting bacterial strains.

**Rules:** Always include Safety Data Sheets (SDS) and safe disposal protocols for chemical waste.

## 🖥️ Digital Twin Contributors
**Current Bounties:**
* **CRITICAL:** Optimize the heat exchanger design (`04_FIRE_Simulations/heat_exchanger_model.py`) to achieve $>85\%$ thermal recovery. The current 2m concentric tube only achieves 39% — this is the primary EROI bottleneck. Note that lengthening this geometry is not enough: 8 m gives 73.6% and 10 m gives 78.2%; 85% needs roughly 17–20 m, so a different geometry or a higher $U$ is wanted.
* **Complete the OpenFOAM case.** `02_WATER_Simulations/openfoam_setup/` is a stub holding only `controlDict`; it needs `blockMeshDict`, `fvSchemes`, `fvSolution`, `constant/*` and a `0/` field directory before it can mesh or solve. Then validate the $k_La$ mass transfer coefficient on the helical stator geometry.
* **Make `htl_autoclave_fea.comm` run at all.** It is currently a stub: its `*` comment lines are a syntax error in a Python-based `.comm` file, and no mesh is committed. Then execute it on a real `.STEP` mesh of the 500mL Swagelok cylinder and report the Von Mises stress map.
* ~~Add CI/CD tests that automatically gate PRs on EROI $> 3.5$.~~ **Done** — `check_gates.py` gates EROI, biochar O:C and heat recovery, and runs on every push and PR. It currently fails on all three; that is the point.
* Replace the misapplied dielectric correlation in `htl_subcritical.py` with IAPWS/Fernández.
* Either implement the credited solvers (Cantera, COBRApy, IDAES, MEEP) or finish relabelling the scripts as the empirical correlations they are, and drop the unused pins from `requirements.txt`.

**Rules:** All simulation code must be reproducible. Use the provided `Dockerfile` for environment consistency.

---

## 🔄 Contribution Workflow

1. **Fork** the repository.
2. **Run the Digital Twin** (`python run_digital_twin.py --module ALL`) and the gates (`python check_gates.py`) to establish your baseline. The gate check exits 1 today — record the three numbers before you change anything.
3. **Make your changes** (hardware, firmware, wetware, or simulation).
4. **Re-run the twin, the gates and the tests** (`pytest software_and_ai/digital_twin/tests`). A change that moves a gated number must update `SIMULATION_REPORT.md` and the pinned values in the tests in the same PR.
5. **Open a PR** with your simulation results attached. Do not claim a result that the code in your PR does not produce.

## ⚠️ Safety-Critical Contributions

Any PR that modifies `hardware/` files in the FIRE module **must** include:
- Updated pressure ratings and safety factors.
- A Code_Aster FEA screenshot or report showing SF $> 1.67$. **No such report exists yet** — `htl_autoclave_fea.comm` cannot run, so this requirement is currently unmeetable from this repository alone. Until it can, treat the HTL pressure figures as unverified and follow `SAFETY.md` on certified vessels.
- Explicit review by at least 2 contributors before merge.
