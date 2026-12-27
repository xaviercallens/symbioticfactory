"""
Symbiotic Factory — Digital Twin Master Orchestrator
=====================================================
Runs the simulation phases and reports, honestly, which ones succeeded.

A phase that raises is reported as FAILED and the process exits non-zero.
Nothing here is allowed to print "COMPLETE" over a failure.

Usage:
    python run_digital_twin.py [--module SUN|WATER|TERRE|FIRE|SYSTEM|ALL]
"""

import argparse
import sys
import traceback
import importlib.util
from pathlib import Path

TWIN_DIR = Path(__file__).parent

#: Every value accepted by --module. A phase runs when its filter list
#: contains the selected value.
MODULES = ["ALL", "SUN", "WATER", "TERRE", "FIRE", "SYSTEM"]


def load_and_run(module_path, func_name):
    """Dynamically load a Python module and run a function.

    Exceptions are NOT swallowed: a simulation that cannot run is a failed
    validation, not a skipped one.
    """
    spec = importlib.util.spec_from_file_location("mod", module_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return getattr(mod, func_name)()


SIMULATIONS = [
    ("Phase 2A: SUN — Capillary Wicking vs Evaporation",
     "01_SUN_Simulations/capillary_wicking.py", "run_simulation", ["ALL", "SUN"]),
    ("Phase 2P: FIRE — Photocatalytic CO2 -> CO, sized by catalyst mass",
     "00_Orchestrator/photocatalysis.py", "run_simulation", ["ALL", "FIRE"]),
    ("Phase 3A: FIRE — HTL Subcritical Thermodynamics",
     "04_FIRE_Simulations/htl_subcritical.py", "run_htl_simulation", ["ALL", "FIRE"]),
    ("Phase 3B: TERRE — Pyrolysis Kinetics",
     "03_TERRE_Simulations/pyrolysis_kinetics.py", "run_pyrolysis_simulation", ["ALL", "TERRE"]),
    ("Phase 3C: FIRE — Heat Exchanger (ε-NTU)",
     "04_FIRE_Simulations/heat_exchanger_model.py", "run_simulation", ["ALL", "FIRE"]),
    ("Phase 5A: WETWARE — Clostridium CO→alcohol selectivity",
     "05_WETWARE_Simulations/clostridium_flux.py", "run_simulation", ["ALL", "FIRE"]),
    ("Phase 5A: WETWARE — Chlorella photosynthetic yield",
     "05_WETWARE_Simulations/chlorella_flux.py", "run_simulation", ["ALL", "WATER"]),
    ("Phase 2D: WATER — Hydrodynamic stress (Kolmogorov vs trichome)",
     "02_WATER_Simulations/hydrodynamic_stress.py", "run_simulation", ["ALL", "WATER"]),
    ("Phase 2C: WATER — CO2 mass transfer (kLa vs gas velocity)",
     "02_WATER_Simulations/kla_correlation.py", "run_simulation", ["ALL", "WATER"]),
    ("Phase 2B: WATER — Photobioreactor electricity & carbon balance",
     "00_Orchestrator/energy_carbon.py", "run_simulation", ["ALL", "WATER", "SYSTEM"]),
    ("Phase 0: Systemic EROI — which of the twin's two figures gates",
     "00_Orchestrator/eroi.py", "run_simulation", ["ALL"]),
    ("Phase 1B: SYSTEM — Mass & Energy Flowsheet",
     "00_Orchestrator/idaes_master_flowsheet.py", "run_master_flowsheet", ["ALL", "SYSTEM"]),
    ("Phase 1A: SYSTEM — OpenMDAO MDO wiring check",
     "00_Orchestrator/factory_mdo_model.py", "build_and_run", ["ALL", "SYSTEM"]),
]


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="run_digital_twin.py",
        description="Run the Symbiotic Factory digital twin simulation phases.")
    parser.add_argument(
        "--module", default="ALL", type=str.upper, choices=MODULES,
        help="Which module's phases to run (default: ALL).")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    module_filter = args.module

    print("\n" + "█" * 70)
    print("  🏭  SYMBIOTIC FACTORY — DIGITAL TWIN ORCHESTRATOR  🏭")
    print("  In-silico validation of the WEFC Biorefinery")
    print("█" * 70 + "\n")

    selected = [s for s in SIMULATIONS if module_filter in s[3]]
    if not selected:
        print(f"  ❌ No simulation phase is registered for --module {module_filter}")
        return 2

    succeeded, failed, missing = [], [], []
    for title, path, func, _filters in selected:
        script = TWIN_DIR / path
        if not script.exists():
            print(f"\n❌ {title} — script not found at {path}")
            missing.append(path)
            continue
        print(f"\n▶ {title}")
        try:
            load_and_run(script, func)
        except Exception:
            traceback.print_exc()
            print(f"  ❌ FAILED: {path}")
            failed.append(path)
        else:
            succeeded.append(path)

    broken = failed + missing
    print("\n" + "█" * 70)
    if broken:
        print("  ❌  DIGITAL TWIN RUN FAILED")
    else:
        print("  ✅  DIGITAL TWIN RUN COMPLETE")
    print(f"  Phases succeeded: {len(succeeded)}/{len(selected)}")
    for path in failed:
        print(f"    ❌ failed:  {path}")
    for path in missing:
        print(f"    ❌ missing: {path}")
    print("█" * 70 + "\n")

    return 1 if broken else 0


if __name__ == '__main__':
    sys.exit(main())
