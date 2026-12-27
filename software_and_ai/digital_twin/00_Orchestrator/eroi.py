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

This module is the single definition both now import.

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

from dataclasses import dataclass

#: The gate the project sets itself: below this, the design is not approved
#: for physical construction.
EROI_GATE = 3.5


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
