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
Sharing a definition does not make two models agree. As measured today:

    idaes_master_flowsheet.py   EROI 0.0328   design point AS SPECIFIED
    factory_mdo_model.py        EROI 0.0372   optimizer's own optimum

Within 13% of each other, and that remaining gap is the HONEST one: the
flowsheet evaluates the setpoints as written, the MDO moves them to find an
optimum, and those are different questions. A gap of this size is what two
models answering different questions about the same factory should look like.

It was 104x until the MDO's parasitic load was derived. Until then:

    factory_mdo_model.py:313    self.add_input('pump_power', val=150.0)
    factory_mdo_model.py:315    self.add_input('led_power', val=50.0)

the same 200 W the flowsheet carried, corrected in WATERCycloreactor only.
The MDO's lighting load is now derived from biomass_rate, and it reports
81.6 kW. ``MDO_PARASITIC_IS_STILL_ASSERTED`` is now False; the pump's 150 W is
still declared, because pumping is not set by the photon budget.

A SECOND correction has since landed in the MDO: its kLa came from an asserted
0.05 /s, a figure kla_correlation.py exists to remove and refuses under either
reading of the unit. At that kLa the CO2 transfer capacity sat above the
injected flow, so transfer never bound and the MDO's factory was about 9.9x too
large -- biomass 47.66 kg/hr where it is now 4.82. The EROI barely moved
(0.0372 to 0.0370), because every exported stream and the lighting load scale
together. That is the lesson: an error of one order of magnitude in the SCALE
of this factory is invisible in its EROI.

The MDO's optimum now sits on ALL THREE of its bounds, which the MDO flags in
its own output as not readable as a design. Correcting the load moved WHICH
bounds bind; correcting kLa added the third. Neither made the optimizer
trustworthy.

WHAT CHANGED WHEN THE CO STREAM WAS SIZED
-----------------------------------------
Before the photocatalytic step was sized by catalyst mass, the MDO reported
6.48 and reached it by suppressing algal growth: 1.049 kg/hr of ethanol
against 0.682 kg/hr of bio-crude, because exhaust CO2 converted straight to
ethanol carried more energy per kg than CO2 fixed into algae and liquefied.
With the stream sized it reports 3.41, bio-crude rises to 2.062 kg/hr, and
that particular pathology is gone -- but the asserted parasitic load above is
not, and it is now the dominant discrepancy.

WHICH ONE THE GATE USES, AND WHY
--------------------------------
check_gates.py gates on the FLOWSHEET'S figure. Four reasons, in order:

  1. It is the one whose parasitic load is derived rather than asserted. This
     is now the first reason and not the third.
  2. The gate asks whether the design AS SPECIFIED clears the bar. An optimum
     reachable only by moving every setpoint is a different question, and
     answering the easier one would be the point of a gate defeated.
  3. The MDO's optimum is a boundary solution the model distrusts itself. You
     should not gate on a number its own author flagged as unreadable.
  4. The Design Gates CI job installs numpy, scipy, matplotlib and pandas --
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

#: The two figures as last measured, kept so a test can pin the gap and so a
#: reader is not left to run both models to discover it exists. Reproduce:
#:     python 00_Orchestrator/idaes_master_flowsheet.py
#:     python 00_Orchestrator/factory_mdo_model.py   (needs openmdao)
MEASURED_FLOWSHEET_EROI = 0.0328
MEASURED_MDO_EROI = 0.0256

#: FALSE since factory_mdo_model.py began deriving its lighting load from
#: biomass_rate. It declared 50 W of LEDs where the photon budget needs about
#: 807 kW -- the same error the flowsheet carried, corrected there one release
#: earlier and missed here. While it was True the two EROIs were 104x apart
#: and were not measuring comparable factories.
MDO_PARASITIC_IS_STILL_ASSERTED = False

#: What the MDO USED to declare, and what each model now derives. Kept so the
#: size of the correction stays legible after the fact.
MDO_ASSERTED_PARASITIC_W = 200.0
#: 713531.5 until the declared reactor volume began commanding the biomass
#: instead of the CO2 injection. The volume was stored and never read, so the
#: flowsheet was reporting a 100 L reactor producing 1517.5 g/L/day where its
#: own growth correlation gives 0.70 and records 0.5-2.0 as the measured
#: band. Every stream fell by 2174x with the biomass, this load included.
FLOWSHEET_DERIVED_PARASITIC_W = 328.3
#: 806801.1 while the MDO's kLa was an asserted 0.05 /s; 81608.6 once it came
#: from kla_correlation.py and mass transfer began to bind; 328.3 once the
#: reactor volume set a BIOLOGICAL ceiling there too. The two models are now
#: identical on this number, as they are on kLa and on the definition of
#: EROI: all three were places where they could disagree, and none is left.
MDO_DERIVED_LIGHTING_W = 328.3

#: Setpoints at which each figure is obtained. The second reason they differ.
FLOWSHEET_SETPOINTS = {'htl_temp_C': 300.0, 'pyrolysis_temp_C': 500.0,
                       'led_frequency_Hz': 25.0}
MDO_OPTIMAL_SETPOINTS = {'htl_temp_C': 350.0, 'pyrolysis_temp_C': 598.0,
                         'led_frequency_Hz': 25.0}

#: Design variables the MDO leaves pinned against a bound at its optimum.
#: Two of three, then three of three once kLa came from the correlation, and
#: now ONE of three -- which is not an improvement in readability, because of
#: what happened to the other two. Once the reactor volume sets a biological
#: ceiling, the biomass no longer depends on the dissolved CO2 that
#: `flash_eff` acts on, and chlorella_flux.py's growth term does not depend
#: on the frequency either: d(eroi)/d(led_frequency) is EXACTLY zero, and
#: OpenMDAO says so in its own DerivativesWarning. So of three design
#: variables one is pinned to a bound, one has no gradient at all, and only
#: pyrolysis_temp lands in the interior. The 25 Hz firmware setpoint is now
#: supported by neither system model.
MDO_BOUNDARY_VARIABLES = ('htl_temp',)
#: Design variables with no gradient at the optimum. Recorded separately
#: because a variable that does nothing and a variable held at a limit are
#: different failures and have different remedies.
MDO_INERT_VARIABLES = ('led_frequency',)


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
        'models_are_comparable': not MDO_PARASITIC_IS_STILL_ASSERTED,
        'incomparable_because': (
            "factory_mdo_model.py declares a 200 W parasitic load "
            "(150 W pump + 50 W LEDs) where the flowsheet derives "
            f"{FLOWSHEET_DERIVED_PARASITIC_W/1000.0:,.0f} kW from the photon "
            "budget. Most of the gap is that, not physics."
            if MDO_PARASITIC_IS_STILL_ASSERTED else None),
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
            f"{indent}  gap: {comparison['gap_factor']:.0f}x — and the two "
            f"{'AGREE' if comparison['agree_on_gate'] else 'DISAGREE'} "
            f"about the gate")
        if not comparison['models_are_comparable']:
            lines.append(f"{indent}  ⚠ NOT COMPARABLE, and the gap is not a "
                         f"finding about physics:")
            for fragment in _wrap(comparison['incomparable_because']):
                lines.append(f"{indent}    {fragment}")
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
        f"variables sit on a bound and")
    lines.append(
        f"{indent}  {len(MDO_INERT_VARIABLES)} of 3 have no gradient at all "
        f"({', '.join(MDO_INERT_VARIABLES)}), which the")
    lines.append(
        f"{indent}  MDO itself flags as not a design. The gate measures the "
        f"design.")
    return "\n".join(lines)


def _wrap(text, width=62):
    """Fold a paragraph for the console report."""
    words, line, out = text.split(), "", []
    for word in words:
        if len(line) + len(word) + 1 > width:
            out.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        out.append(line)
    return out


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
    print(f"  No gradient at all:  {', '.join(MDO_INERT_VARIABLES)}")
    print(f"  MDO lighting load:   {MDO_DERIVED_LIGHTING_W:,.0f} W "
          f"(derived; was {MDO_ASSERTED_PARASITIC_W:,.0f} W declared)")
    print(f"  Flowsheet's:         {FLOWSHEET_DERIVED_PARASITIC_W:,.0f} W "
          f"(derived from the photon budget)")
    print("=" * 70)
    return comparison


if __name__ == "__main__":
    run_simulation()
