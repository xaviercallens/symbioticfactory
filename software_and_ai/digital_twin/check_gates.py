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

#: WHICH EROI this gate measures. The twin reports two: the flowsheet's
#: design-point figure and the MDO's optimum. They share one definition
#: (00_Orchestrator/eroi.py) and still differ, because the flowsheet evaluates
#: the setpoints as written while the MDO moves them to find an optimum -- one
#: that sits on two of its three bounds, which the MDO itself flags as not a
#: design. This gate asks whether the design AS SPECIFIED clears the bar, so it
#: uses the flowsheet's. It also could not use the MDO's: the Design Gates CI
#: job installs numpy, scipy, matplotlib and pandas, not openmdao. See
#: eroi.py, "WHICH ONE THE GATE USES, AND WHY".
GATED_EROI_SOURCE = 'FLOWSHEET_DESIGN_POINT' 
OC_RATIO_MAX = 0.2
RECOVERY_MIN_PCT = 85.0

#: The pyrolysis temperature the master flowsheet actually operates at
#: (TERREPyrolyzer(pyro_temp_C=500.0)).
DESIGN_PYROLYSIS_TEMP_C = 500.0


def _load(relative_path, name):
    """Import a simulation module by path (the directories start with digits)."""
    spec = importlib.util.spec_from_file_location(name, TWIN_DIR / relative_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def measure():
    """Return the measured value of each gated quantity."""
    flowsheet = _load("00_Orchestrator/idaes_master_flowsheet.py", "flowsheet")
    eroi_module = _load("00_Orchestrator/eroi.py", "eroi_def")
    pyrolysis = _load("03_TERRE_Simulations/pyrolysis_kinetics.py", "pyrolysis")
    heat_exchanger = _load("04_FIRE_Simulations/heat_exchanger_model.py", "hx")

    # The flowsheet prints a long report; we only want its return value here.
    with redirect_stdout(io.StringIO()):
        eroi = flowsheet.run_master_flowsheet()

    oc_ratio = pyrolysis.oc_ratio(DESIGN_PYROLYSIS_TEMP_C, 1.0)
    recovery_pct = heat_exchanger.CounterCurrentHeatExchanger().compute()['recovery_pct']

    # The MDO's figure is reported for comparison only, and only when
    # openmdao is importable -- which it is not in the Design Gates CI job.
    # An unknown gap is not a zero gap, so it is None rather than equal.
    mdo_eroi = (eroi_module.MEASURED_MDO_EROI
                if eroi_module.openmdao_is_available() else None)
    comparison = eroi_module.compare_models(float(eroi), mdo_eroi)

    return {
        'eroi': float(eroi),
        'oc_ratio': float(oc_ratio),
        'recovery_pct': float(recovery_pct),
        'eroi_comparison': comparison,
        'gated_eroi_source': GATED_EROI_SOURCE,
    }


def evaluate(measured):
    """Return [(gate name, measured text, passed)] for each gate."""
    return [
        # Named so the output says WHICH EROI, not just "EROI".
        ("Systemic EROI > 3.5 (flowsheet design point)",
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

    # eroi.py is already imported by measure(); reuse it rather than
    # executing the module a second time.
    print(sys.modules['eroi_def'].format_comparison(
        measured['eroi_comparison']))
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
