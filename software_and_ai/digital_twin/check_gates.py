"""
Symbiotic Factory — Digital Twin Gate Check
===========================================
Module: check_gates.py
License: GNU GPLv3

Evaluates the three design gates the project claims to enforce, straight from
the simulation code, and exits non-zero if any of them is not met.

    Gate 1  Systemic EROI            > 3.5   (idaes_master_flowsheet.py)
    Gate 2  Biochar O:C ratio        < 0.2   (pyrolysis_kinetics.py, at the
                                              flowsheet's design temperature)
    Gate 3  HX thermal recovery      > 85%   (heat_exchanger_model.py, baseline)

This is deliberately a hard gate. As of this commit the design point does NOT
meet any of the three, so this script fails -- that is the honest state of the
design, not a bug in the script. See SIMULATION_REPORT.md.

Usage: python check_gates.py
"""

import importlib.util
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path

TWIN_DIR = Path(__file__).parent

EROI_MIN = 3.5
OC_RATIO_MAX = 0.2
RECOVERY_MIN_PCT = 85.0

#: The pyrolysis temperature the master flowsheet actually operates at
#: (TERREPyrolyzer(pyro_temp_C=500.0)).
DESIGN_PYROLYSIS_TEMP_C = 500.0


def _load(relative_path, name):
    """Import a simulation module by path (the directories start with digits)."""
    spec = importlib.util.spec_from_file_location(name, TWIN_DIR / relative_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def measure():
    """Return the measured value of each gated quantity."""
    flowsheet = _load("00_Orchestrator/idaes_master_flowsheet.py", "flowsheet")
    pyrolysis = _load("03_TERRE_Simulations/pyrolysis_kinetics.py", "pyrolysis")
    heat_exchanger = _load("04_FIRE_Simulations/heat_exchanger_model.py", "hx")

    # The flowsheet prints a long report; we only want its return value here.
    with redirect_stdout(io.StringIO()):
        eroi = flowsheet.run_master_flowsheet()

    oc_ratio = pyrolysis.oc_ratio(DESIGN_PYROLYSIS_TEMP_C, 1.0)
    recovery_pct = heat_exchanger.CounterCurrentHeatExchanger().compute()['recovery_pct']

    return {
        'eroi': float(eroi),
        'oc_ratio': float(oc_ratio),
        'recovery_pct': float(recovery_pct),
    }


def evaluate(measured):
    """Return [(gate name, measured text, passed)] for each gate."""
    return [
        ("Systemic EROI > 3.5",
         f"{measured['eroi']:.2f}",
         measured['eroi'] > EROI_MIN),
        (f"Biochar O:C < 0.2 at {DESIGN_PYROLYSIS_TEMP_C:.0f} °C",
         f"{measured['oc_ratio']:.3f}",
         measured['oc_ratio'] < OC_RATIO_MAX),
        ("HX thermal recovery > 85% (baseline)",
         f"{measured['recovery_pct']:.1f}%",
         measured['recovery_pct'] > RECOVERY_MIN_PCT),
    ]


def main():
    measured = measure()
    gates = evaluate(measured)

    print("=" * 70)
    print("  SYMBIOTIC FACTORY — DESIGN GATE CHECK")
    print("=" * 70)
    for name, value, passed in gates:
        print(f"  {'✅ PASS' if passed else '❌ FAIL'}  {name:<42s} {value:>8s}")
    print("=" * 70)

    failures = [name for name, _value, passed in gates if not passed]
    if failures:
        print(f"  {len(failures)} of {len(gates)} gates NOT met:")
        for name in failures:
            print(f"    - {name}")
        print("  The design is NOT cleared for physical construction.")
        print("=" * 70)
        return 1

    print("  All gates met.")
    print("=" * 70)
    return 0


if __name__ == '__main__':
    sys.exit(main())
