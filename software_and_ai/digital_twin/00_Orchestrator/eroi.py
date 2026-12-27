"""
Symbiotic Factory — One definition of systemic EROI
===================================================
Module: 00_Orchestrator / eroi.py
License: GNU GPLv3

The two system models used to define EROI incompatibly:

  * idaes_master_flowsheet.py summed every block's `energy_out_W`, which
    counted the 1472 W of SOLAR HEAT absorbed by the SUN membrane as an energy
    *output* of the factory, and the 1600 W of incident sunlight as an input.
  * factory_mdo_model.py declared `sun_thermal_power` as an energy input and
    then never used it, so solar was excluded entirely.
  * Neither contained a heat-recovery term, which is why the published
    "EROI > 8.5 with 85% recovery" could only ever be a hand calculation.

This module is the single definition both now import. They still DISAGREE, and
this module now says why rather than leaving a reader to guess.

WHY TWO NUMBERS SURVIVE ONE DEFINITION
--------------------------------------
Sharing a definition does not make two models agree, because they are not
evaluated at the same place:

    idaes_master_flowsheet.py   EROI 3.75   the DESIGN POINT as specified
                                            (HTL 300 C, pyrolysis 500 C,
                                            LED 25 Hz)
    factory_mdo_model.py        EROI 6.48   the OPTIMIZER'S OPTIMUM, found by
                                            moving those same setpoints
                                            (HTL 250 C, pyrolysis 597 C,
                                            LED 5 Hz)

So 6.48 is not a competing measurement of the design. It is what the design
could reach if every setpoint were changed to the optimizer's choice -- and
that choice is a BOUNDARY solution, with two of the three design variables
pinned against their lower bounds, which the MDO itself warns about in its own
output. A boundary optimum usually means the model is being gamed rather than
solved.

What gamed it is visible in the MDO's own mass flows: 1.049 kg/hr of ethanol
against 0.682 kg/hr of bio-crude. Exhaust CO2 converted straight to ethanol
carries more energy per kg than CO2 fixed into algae and liquefied, so the
optimizer suppresses algal growth as far as its bounds allow. That ethanol
stream comes from a hard-coded "30% of exhaust CO2" conversion with no source;
size the step by catalyst mass instead and the MDO returns 3.41 and fails the
gate. The two numbers converge once the stream that separated them is sized.

WHICH ONE THE GATE USES, AND WHY
--------------------------------
check_gates.py gates on the FLOWSHEET'S figure. Three reasons, in order:

  1. The gate asks whether the design AS SPECIFIED clears the bar. An optimum
     reachable only by moving every setpoint is a different question, and
     answering the easier one would be the point of a gate defeated.
  2. The MDO's optimum is a boundary solution the model distrusts itself. You
     should not gate on a number its own author flagged as unreadable.
  3. The Design Gates CI job installs numpy, scipy, matplotlib and pandas --
     NOT openmdao. check_gates.py therefore cannot import the MDO there at
     all, and a gate that silently measured something different depending on
     what happened to be installed would be worse than one that names its
     source.

``GATED_EROI_SOURCE`` in check_gates.py names it, and ``compare_models()``
below reports both whenever openmdao is available.

THE DEFINITION
--------------
    EROI = exported chemical energy / purchased-equivalent energy input

    energy_out = bio-crude HHV
               + ethanol HHV
               + surplus syngas (syngas HHV minus the pyrolyzer's own
                 endothermic demand, floored at zero)

    energy_in  = HTL thermal demand x (1 - heat_recovery_fraction)
               + electrical parasitics (pumps, LEDs, controls)

Deliberate choices, so they can be argued with:
  * Incident solar energy is counted on NEITHER side. It is a free renewable
    flux, not an investment, and counting absorbed solar heat as an output
    inflates EROI without producing anything exportable. State the solar
    collection area alongside EROI instead; a high EROI on a vast aperture is
    not the same achievement as a high EROI on a small one.
  * Syngas is netted against the pyrolysis demand rather than counted gross,
    so the pyrolyzer firing itself is not double-counted as both an output
    and an avoided input.
  * Embodied energy of the equipment is NOT included. This is an operational
    EROI, not a life-cycle one, and it is therefore an upper bound.
  * Heat recovery is an explicit parameter. Pass the effectiveness your
    exchanger actually achieves, not the one you want.
"""

import importlib.util
from dataclasses import dataclass

#: The gate the project sets itself: below this, the design is not approved
#: for physical construction.
EROI_GATE = 3.5

#: Which model's EROI the design gate is computed from. The flowsheet
#: evaluates the design point as specified; the MDO reports an optimum found
#: by moving the setpoints. See "WHICH ONE THE GATE USES, AND WHY" above.
GATED_EROI_SOURCE = 'FLOWSHEET_DESIGN_POINT'

#: The two figures as last measured on this branch, kept so a test can pin the
#: gap and so a reader is not left to run both models to discover it exists.
#: Reproduce with:
#:     python 00_Orchestrator/idaes_master_flowsheet.py
#:     python 00_Orchestrator/factory_mdo_model.py   (needs openmdao)
MEASURED_FLOWSHEET_EROI = 3.75
MEASURED_MDO_EROI = 6.48

#: Setpoints at which each figure is obtained. The reason they differ.
FLOWSHEET_SETPOINTS = {'htl_temp_C': 300.0, 'pyrolysis_temp_C': 500.0,
                       'led_frequency_Hz': 25.0}
MDO_OPTIMAL_SETPOINTS = {'htl_temp_C': 250.0, 'pyrolysis_temp_C': 597.4,
                         'led_frequency_Hz': 5.0}

#: Design variables the MDO leaves pinned against a bound at its optimum.
#: Two of three, which is why that optimum is not a design.
MDO_BOUNDARY_VARIABLES = ('led_frequency', 'htl_temp')


@dataclass
class EnergyStreams:
    """Energy flows of the factory, all in watts."""

    #: Exported chemical energy
    biocrude_W: float = 0.0
    ethanol_W: float = 0.0
    syngas_W: float = 0.0

    #: Internal thermal demands
    pyrolysis_demand_W: float = 0.0
    htl_thermal_demand_W: float = 0.0

    #: Electrical parasitics (pumps, LEDs, instrumentation)
    parasitic_electrical_W: float = 0.0

    #: Incident solar power. Recorded for reporting ONLY; it enters neither
    #: side of the ratio. See the module docstring.
    solar_incident_W: float = 0.0


def systemic_eroi(streams, heat_recovery_fraction=0.0):
    """Compute the systemic EROI from `streams`.

    Args:
        streams: an EnergyStreams instance.
        heat_recovery_fraction: effectiveness of the HTL economizer, 0..1.
            Pass the measured effectiveness of the heat exchanger, e.g.
            `CounterCurrentHeatExchanger().compute()['epsilon']`.

    Returns:
        dict with energy_out_W, energy_in_W, htl_net_W, heat_recovered_W,
        surplus_syngas_W, eroi and passes_gate.
    """
    if not 0.0 <= heat_recovery_fraction <= 1.0:
        raise ValueError(
            f"heat_recovery_fraction must be between 0 and 1, "
            f"got {heat_recovery_fraction}")

    surplus_syngas = max(0.0, streams.syngas_W - streams.pyrolysis_demand_W)
    energy_out = streams.biocrude_W + streams.ethanol_W + surplus_syngas

    heat_recovered = streams.htl_thermal_demand_W * heat_recovery_fraction
    htl_net = streams.htl_thermal_demand_W - heat_recovered
    energy_in = htl_net + streams.parasitic_electrical_W

    eroi = energy_out / energy_in if energy_in > 0 else float('inf')

    return {
        'energy_out_W': energy_out,
        'energy_in_W': energy_in,
        'htl_net_W': htl_net,
        'heat_recovered_W': heat_recovered,
        'surplus_syngas_W': surplus_syngas,
        'solar_incident_W': streams.solar_incident_W,
        'heat_recovery_fraction': heat_recovery_fraction,
        'eroi': eroi,
        'passes_gate': eroi > EROI_GATE,
    }


def recovery_needed_for_gate(streams, target_eroi=EROI_GATE):
    """Heat recovery fraction required to reach `target_eroi`, or None.

    This replaces the hand-calculated "85% recovery -> EROI 8.5" claim: it
    answers the inverse question from the same equations the models use.
    """
    surplus_syngas = max(0.0, streams.syngas_W - streams.pyrolysis_demand_W)
    energy_out = streams.biocrude_W + streams.ethanol_W + surplus_syngas
    if streams.htl_thermal_demand_W <= 0:
        return None

    # energy_out / (Q*(1-f) + P) = target  =>  f = 1 - (energy_out/target - P)/Q
    needed_in = energy_out / target_eroi
    fraction = 1.0 - (needed_in - streams.parasitic_electrical_W) \
        / streams.htl_thermal_demand_W
    if fraction < 0.0:
        return 0.0          # already met with no recovery at all
    if fraction > 1.0:
        return None         # unreachable even with perfect recovery
    return fraction


def format_report(result, indent="  "):
    """Human-readable EROI block, used by both system models."""
    lines = [
        f"{indent}Energy OUT (exported fuels): {result['energy_out_W']:12.1f} W",
        f"{indent}  of which surplus syngas:   {result['surplus_syngas_W']:12.1f} W",
        f"{indent}Energy IN  (net HTL + aux):  {result['energy_in_W']:12.1f} W",
        f"{indent}  HTL demand after recovery: {result['htl_net_W']:12.1f} W"
        f"  ({result['heat_recovery_fraction']*100:.0f}% recovered)",
        f"{indent}Solar incident (excluded):   {result['solar_incident_W']:12.1f} W",
        f"{indent}Systemic EROI:               {result['eroi']:12.2f}",
        f"{indent}EROI Gate (> {EROI_GATE}):            "
        f"{'✅ PASS' if result['passes_gate'] else '❌ FAIL':>12s}",
    ]
    return "\n".join(lines)


# =============================================================================
# Reconciling the two models
# =============================================================================
def openmdao_is_available():
    """True when factory_mdo_model.py can be imported and run.

    The Design Gates CI job does not install openmdao, so this is False there
    and compare_models() says so instead of guessing.
    """
    return importlib.util.find_spec('openmdao') is not None


def compare_models(flowsheet_eroi, mdo_eroi=None):
    """Report both models' EROI side by side and name the gated one.

    Args:
        flowsheet_eroi: the design-point figure, from the flowsheet.
        mdo_eroi: the optimizer's figure, or None when openmdao is absent.

    Returns:
        dict with both figures, their ratio, which one gates, and whether the
        two agree about passing. ``gap_factor`` and ``agree_on_gate`` are None
        when the MDO figure is unavailable -- an unknown gap is not a zero gap.
    """
    gated = flowsheet_eroi
    comparison = {
        'flowsheet_eroi': float(flowsheet_eroi),
        'mdo_eroi': None if mdo_eroi is None else float(mdo_eroi),
        'gated_eroi': float(gated),
        'gated_source': GATED_EROI_SOURCE,
        'mdo_available': mdo_eroi is not None,
        'gap_factor': None,
        'agree_on_gate': None,
        'flowsheet_passes': flowsheet_eroi > EROI_GATE,
        'mdo_passes': None,
    }
    if mdo_eroi is not None:
        comparison['gap_factor'] = float(mdo_eroi) / float(flowsheet_eroi)
        comparison['mdo_passes'] = mdo_eroi > EROI_GATE
        comparison['agree_on_gate'] = (
            comparison['flowsheet_passes'] == comparison['mdo_passes'])
    return comparison


def format_comparison(comparison, indent="  "):
    """Human-readable form of compare_models()."""
    lines = [f"{indent}SYSTEMIC EROI — the twin reports two, and they differ"]
    flowsheet_mark = '✅' if comparison['flowsheet_passes'] else '❌'
    lines.append(
        f"{indent}  flowsheet, design point as specified : "
        f"{comparison['flowsheet_eroi']:>6.2f}  {flowsheet_mark}  <- GATED")
    if comparison['mdo_available']:
        mdo_mark = '✅' if comparison['mdo_passes'] else '❌'
        lines.append(
            f"{indent}  MDO, optimizer's own optimum        : "
            f"{comparison['mdo_eroi']:>6.2f}  {mdo_mark}")
        lines.append(
            f"{indent}  gap: {comparison['gap_factor']:.2f}x — and the two "
            f"{'AGREE' if comparison['agree_on_gate'] else 'DISAGREE'} "
            f"about the gate")
    else:
        lines.append(
            f"{indent}  MDO, optimizer's own optimum        : "
            f"NOT AVAILABLE (openmdao is not installed)")
        lines.append(f"{indent}  gap: unknown. An unknown gap is not a zero gap.")
    lines.append(
        f"{indent}  They share ONE definition (this module). They differ "
        f"because the")
    lines.append(
        f"{indent}  flowsheet evaluates the setpoints as written and the MDO "
        f"moves them;")
    lines.append(
        f"{indent}  at its optimum {len(MDO_BOUNDARY_VARIABLES)} of 3 design "
        f"variables sit on a bound, which the")
    lines.append(
        f"{indent}  MDO itself flags as not a design. The gate measures the "
        f"design.")
    return "\n".join(lines)


def run_simulation():
    """Phase entry point: report both figures and which one gates."""
    print("=" * 70)
    print("  SYSTEMIC EROI: WHICH NUMBER THE GATE USES, AND WHY")
    print("=" * 70)
    mdo = MEASURED_MDO_EROI if openmdao_is_available() else None
    comparison = compare_models(MEASURED_FLOWSHEET_EROI, mdo)
    print(format_comparison(comparison))
    print("-" * 70)
    print(f"  Flowsheet setpoints: {FLOWSHEET_SETPOINTS}")
    print(f"  MDO optimum:         {MDO_OPTIMAL_SETPOINTS}")
    print(f"  Pinned at a bound:   {', '.join(MDO_BOUNDARY_VARIABLES)}")
    print("=" * 70)
    return comparison


if __name__ == "__main__":
    run_simulation()
