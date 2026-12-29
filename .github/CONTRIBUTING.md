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
* **CRITICAL:** Optimize the heat exchanger design (`04_FIRE_Simulations/heat_exchanger_model.py`) to achieve $>85\%$ thermal recovery. The current 2 m concentric tube achieves **25.2%**, with $U$ **computed** at 86.5 W/(m²·K) rather than asserted — the 39% that stood here came from an asserted $U$ of 150, optimistic by about 1.7×. Lengthening this geometry is not the answer: the shortest tube reaching 85% is **28.04 m, 14× the baseline**, and it overshoots to 89.0% because the target falls inside a correlation discontinuity where the cold side crosses $Re = 3000$ — **no length yields exactly 85%**. A different geometry or a higher $U$ is wanted. Note also that the cold side is modelled with **water properties** while the real stream is a non-Newtonian algal slurry with no measured rheology in this project, so every recovery figure here is an **upper bound**.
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

## 🔒 Branch protection on `main`

**None of this is enforced today.** The rules below are what this project
expects of a change to `main`; GitHub is not currently configured to require
any of them. Branch protection is a repository setting, and only the
repository owner (@xaviercallens) can turn it on. Until they do, treat the
list as convention, not as a control — the contribution workflow above is
the only thing standing between a change and `main`.

What is expected, and what is **not** yet in place:

| Expectation | Enforced today |
| --- | --- |
| Review required before a merge to `main` — at least one approval, and for the safety-critical paths in [CODEOWNERS](CODEOWNERS) an approval from the code owner | **No** |
| Required status checks — the digital-twin tests, the firmware unit tests and the design gates must report before a merge is allowed | **No** |
| No direct pushes to `main` — every change arrives through a pull request | **No** |

Two things are worth saying plainly:

* [CODEOWNERS](CODEOWNERS) routes review requests to the owner for the
  firmware, the safety documents, the design gates and the CI workflows. It
  routes them. It does **not** require an approval unless branch protection is
  configured with "Require review from Code Owners".
* The design-gate check currently exits non-zero on the published design
  point, by design (see step 2 of the workflow above). If required status
  checks are ever switched on, that gate has to be handled deliberately —
  either the design point moves, or the gate is excluded from the required
  set and the reason is written down. Switching it on without deciding that
  would block every merge.
---

## 📋 Which template to use

| What you have | Where it goes |
|---|---|
| A physical measurement — of anything | **Measurement result** issue. This is the most useful contribution to this project; `VALIDATION_DATASET.md` has eleven empty rows. A result that *contradicts* a model figure is the better outcome, not a worse one. |
| A figure the code does not support, a stale document, two files that contradict each other | **Modelling disagreement** issue. Show the arithmetic. |
| Something broken in the code or the hardware docs | **Bug / hardware failure** issue. |
| A build instruction, firmware fault or procedure that could **injure someone who followed it** | **Do not open a public issue.** Use the private route in [SECURITY.md](../SECURITY.md). Safety reports are handled with the same priority, and by the same private channel, as security reports. |
| Credentials or private data committed to the repository | Same private route — [SECURITY.md](../SECURITY.md). |

## 🧭 What this project is, and what that means for a PR

This is an **exploratory design study**. Nothing in it has been built or
validated, and `check_gates.py` fails 6 of 6 of its own design gates on purpose.
Two consequences for contributors:

* **No threshold is to be moved to make a gate pass.** If a gate is unreachable,
  the finding is that it is unreachable — say so, with the numbers. A PR that
  relaxes 3.5, 0.2 or 85% to clear a gate will be declined.
* **A refutation is a contribution.** Showing that a figure in this repository
  cannot be supported is as welcome as improving one, and the gate count rising
  is a good outcome. State it plainly; the project's credibility rests on
  saying honestly what does not work.

Do not claim a result that the code in your PR does not produce.

## 📜 Licensing of contributions

This repository is **[MIT](../LICENSE)** throughout — software, firmware, digital
twin, hardware designs, CAD, wetware protocols and documentation, under one
licence, with the full text in [`LICENSE`](../LICENSE).

**By opening a pull request you agree that your contribution is licensed under
MIT.** There is no separate CLA and nothing to sign.

Two things worth knowing:

* **Do not add code or data you did not write and cannot relicense.** If a
  correlation, a dataset, a CAD part or a code fragment comes from somewhere
  else, say so in the PR and name its licence — do not paste it in under a
  blanket MIT header. Where its licence is incompatible, cite the source and
  reimplement, or link to it instead of vendoring it.
* **Dependencies keep their own licences.** The firmware pulls third-party
  Arduino libraries at build time (`software_and_ai/esp32_firmware/platformio.ini`)
  and the twin depends on the packages in
  `software_and_ai/digital_twin/requirements.txt`. MIT applies to this
  repository's own contents, not to those.

This supersedes an earlier dual notice (CERN-OHL-S for hardware, GPLv3 for
software) that delivered neither licence text. If you find a file still naming
the old licences, that is a bug — open an issue or fix it in a PR.
