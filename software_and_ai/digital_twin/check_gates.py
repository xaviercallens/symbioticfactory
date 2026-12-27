"""
Symbiotic Factory — Digital Twin Gate Check
===========================================
Module: check_gates.py
License: GNU GPLv3

Evaluates the five design gates the project claims to enforce, straight from
the simulation code, and exits non-zero if any of them is not met.

    Gate 1  Systemic EROI            > 3.5   (idaes_master_flowsheet.py)
                                              NOW 0.04, and unreachable by
                                              heat recovery alone
    Gate 2  Biochar O:C ratio        < 0.2   (pyrolysis_kinetics.py, at the
                                              flowsheet's design temperature)
    Gate 3  HX thermal recovery      > 85%   (heat_exchanger_model.py, baseline)
    Gate 4  Net operational CO2       < 0     (energy_carbon.py, on the grid
                                               the flowsheet is sited on)
    Gate 5  Shear question decidable   true    (hydrodynamic_stress.py: the
                                               trichome length distribution
                                               of this culture is measured)

Gate 4 was added with the energy/carbon module. It does NOT relax gates 1-3;
it reports one more thing the design has to be true about, and it is red too:
on RTE's 19.6 gCO2e/kWh the LED photobioreactor emits 1.21 kg of CO2e for
every 1 kg it fixes.

This is deliberately a hard gate. As of this commit the design point meets
NONE of the four, so this script fails. That is the honest state of the
design, not a bug in the script. See SIMULATION_REPORT.md.

EROI used to read 3.75 and pass. It did so only because WATERCycloreactor
asserted a 200 W parasitic load where the photon budget needs ~768 kW for the
biomass the flowsheet claims -- the lighting term was understated ~3842x,
which inflated EROI by about 100x. The load is now derived from
energy_carbon.py and EROI is 0.04. Corrected on Xav Kal's decision of
2026-12-27, which accepted that this gate goes red; the gate threshold was
NOT touched.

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

#: Gate 4: the net operational CO2 balance per kg of dry biomass must be
#: NEGATIVE, i.e. the reactor must fix more than its electricity emits. Zero
#: is the only defensible threshold: a "carbon-negative biorefinery" that is
#: a net emitter is not a weaker version of the claim, it is the opposite.
NET_CO2_MAX_KG_PER_KG = 0.0

#: Gate 5: the shear question must be ANSWERABLE. It is not a threshold on a
#: stress, because no critical shear stress exists in the literature for
#: Arthrospira platensis and the criterion in pascals is ill-posed for a
#: filament -- the trichome's diameter tolerates ~247 W/kg and its length
#: ~1.2e-4 W/kg, six orders of magnitude apart. The gate therefore fails
#: while the trichome length distribution of THIS culture is unmeasured. It
#: is a gate on a missing measurement, and the only way to pass it is to
#: take it. See VALIDATION_DATASET.md, point 4.
REQUIRE_SHEAR_DECIDABLE = True

#: Gate 6: the char this kiln actually makes must have been CHARACTERISED.
#: Not a threshold on a ratio -- a gate on a missing measurement, which fails
#: while the O:C of hydrochar-derived algal char is unknown. The only way to
#: pass it is to run an elemental analysis on the char.
REQUIRE_CHAR_CHARACTERISED = True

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
    carbon = _load("00_Orchestrator/energy_carbon.py", "energy_carbon")
    shear = _load("02_WATER_Simulations/hydrodynamic_stress.py", "shear")
    eroi_module = _load("00_Orchestrator/eroi.py", "eroi_def")
    pyrolysis = _load("03_TERRE_Simulations/pyrolysis_kinetics.py", "pyrolysis")
    heat_exchanger = _load("04_FIRE_Simulations/heat_exchanger_model.py", "hx")

    # The flowsheet prints a long report; we only want its return value here.
    with redirect_stdout(io.StringIO()):
        eroi = flowsheet.run_master_flowsheet()

    # Still the LIGNOCELLULOSIC curve, and still 0.247, so the gate's value
    # is unchanged. What is new is that the curve now says which feedstock it
    # describes, and it is not this one.
    oc_ratio = pyrolysis.oc_ratio(DESIGN_PYROLYSIS_TEMP_C, 1.0,
                                  feedstock='LIGNOCELLULOSIC')
    algal_oc = pyrolysis.algal_oc_ratio(DESIGN_PYROLYSIS_TEMP_C)
    algal_hc = pyrolysis.algal_hc_ratio(DESIGN_PYROLYSIS_TEMP_C)
    recovery_pct = heat_exchanger.CounterCurrentHeatExchanger().compute()['recovery_pct']

    # Measured on the grid the flowsheet declares it is sited on, so the gate
    # cannot be passed by quietly assuming a cleaner one.
    grid_intensity = flowsheet.GRID_INTENSITY_GCO2E_PER_KWH
    balance = carbon.carbon_balance(grid_intensity)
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
        'net_co2_kg_per_kg': float(balance['net_co2_kg_per_kg']),
        'grid_intensity_gCO2e_per_kWh': float(grid_intensity),
        'break_even_gCO2e_per_kWh': float(balance['break_even_gCO2e_per_kWh']),
        'shear_is_decidable': bool(shear.is_decidable()),
        'trichome_length_measured_um': shear.TRICHOME_LENGTH_MEASURED_UM,
        'kolmogorov_length_um_at_design': float(
            shear.kolmogorov_length_um(0.15)),
        'algal_oc_at_design': float(algal_oc),
        'algal_hc_at_design': float(algal_hc),
        'ipcc_permanence_fraction': pyrolysis.ipcc_permanence_fraction(algal_hc),
        'char_is_characterised': bool(
            pyrolysis.is_measured_for_this_feedstock()),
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
        (f"Net CO2 < 0 at {measured['grid_intensity_gCO2e_per_kWh']:.1f} g/kWh",
         f"{measured['net_co2_kg_per_kg']:+.2f}",
         measured['net_co2_kg_per_kg'] < NET_CO2_MAX_KG_PER_KG),
        ("Shear question decidable (trichome length measured)",
         "measured" if measured['shear_is_decidable'] else "ABSENT",
         measured['shear_is_decidable'] or not REQUIRE_SHEAR_DECIDABLE),
        ("Char characterised (O:C measured for this feedstock)",
         "MEASURED" if measured['char_is_characterised'] else "ABSENT",
         measured['char_is_characterised'] or not REQUIRE_CHAR_CHARACTERISED),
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

    if not measured['eroi'] > EROI_MIN:
        print(f"  Gate 1: EROI {measured['eroi']:.3f} against a {EROI_MIN} "
              f"target -- short by {EROI_MIN/measured['eroi']:.0f}x, and not")
        print("  reachable by heat recovery alone. The lighting load is "
              "derived from the")
        print("  photon budget (energy_carbon.py); the 3.75 this gate used to "
              "report came")
        print("  from a 200 W parasitic load that could not deliver the "
              "photons.")
        print("=" * 70)
    if not measured['shear_is_decidable']:
        print(f"  Gate 5: the trichome length distribution of this culture is "
              f"NOT measured, so")
        print(f"  the shear question has no answer. At the design pump power "
              f"the Kolmogorov")
        print(f"  length is "
              f"{measured['kolmogorov_length_um_at_design']:.0f} um against a "
              f"trichome 200-500 um long: the")
        print("  eddies are ALREADY smaller than the filament, which is the "
              "opposite of the")
        print("  'no shear problem' the design documents concluded from a "
              "50 Pa threshold")
        print("  that has no source for this organism. "
              "VALIDATION_DATASET.md, point 4.")
        print("=" * 70)
    print(f"  Gate 4 units: kg CO2e net per kg dry biomass, positive = "
          f"emitter. Break-even")
    print(f"  grid intensity is {measured['break_even_gCO2e_per_kWh']:.1f} "
          f"gCO2e/kWh; no national grid we are aware of is below it, and "
          f"neither is\n  dedicated utility PV at ~41 gCO2e/kWh life-cycle.")
    print("=" * 70)
    if not measured['char_is_characterised']:
        tier = measured['ipcc_permanence_fraction']
        print(f"  Gate 2 reports {measured['oc_ratio']:.3f} from a curve fitted to "
              f"nothing, whose shape\n"
              f"  belongs to LIGNOCELLULOSIC biochar. This kiln is fed hydrochar "
              f"from the HTL\n"
              f"  of microalgae, and the nearest measured ALGAL char at "
              f"{DESIGN_PYROLYSIS_TEMP_C:.0f} °C is "
              f"{measured['algal_oc_at_design']:.3f}\n"
              f"  -- {measured['algal_oc_at_design'] / measured['oc_ratio']:.1f}x "
              f"higher (Amrullah et al. 2022, doi:10.3390/su14063233).\n"
              f"  Gate 6 fails because nobody has measured THIS char. Note also "
              f"that the IPCC\n"
              f"  2019 Refinement keys permanence on H:Corg, not O:C: at that "
              f"char's H:C of\n"
              f"  {measured['algal_hc_at_design']:.3f} it qualifies for "
              f"{'NO tier at all' if tier is None else f'the {tier:.1f} tier'}, "
              f"a harsher verdict than\n"
              f"  gate 2's. This twin computes neither H:C nor organic carbon.")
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
