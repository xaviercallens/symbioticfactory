"""
Symbiotic Factory — the Ag/WO3 photocatalytic CO2 -> CO step, sized
===================================================================
Module: 00_Orchestrator / photocatalysis.py
License: GNU GPLv3

WHY THIS MODULE EXISTS
----------------------
Both system models convert CO2 to CO with the same hard-coded number:

    # ~30% of exhaust CO2 is converted to CO by the photocatalyst
    co_produced = inputs['co2_exhaust'] * 0.30

    (factory_mdo_model.py:259 and idaes_master_flowsheet.py:343)

That 30% is not a measurement and not a model. It is also the single largest
contributor to the factory's reported energy output: the ethanol it implies is
about half of the MDO's exported energy, and the MDO reports MORE ethanol than
bio-crude by mass.

The deeper problem is DIMENSIONAL. Published activities for CO2 photoreduction
to CO are counted in MICROMOLES PER GRAM OF CATALYST PER HOUR. The conversion
therefore depends on catalyst mass, which neither system model specifies at
factory scale. A fraction of the exhaust stream is the wrong SHAPE of quantity:
it makes CO production independent of how much catalyst exists, so painting
half a gram onto a jar wall and filling a hall with the stuff give the same
answer.

WHAT THE LITERATURE ACTUALLY REPORTS FOR WO3
--------------------------------------------
Every figure below is per gram of catalyst per hour, for CO:

    pristine WO3                                      2.6 umol/g/h
    oxygen-deficient WO3-x                           16.1 umol/g/h
    Cs3Bi2I9/WO3 Z-scheme (0D/1D)                    16.5 umol/g/h
    CeO2/WO3 Z-scheme                                30.1 umol/g/h
    WO3/g-C3N4 Z-scheme (3D/2D)                     145   umol/g/h

Note what carries the activity: the PARTNER semiconductor. Pristine WO3 does
2.6, and the 145 belongs to a heterojunction with g-C3N4.

AND THE THING THE PROJECT GOT BACKWARDS
----------------------------------------
This project's protocol paints Ag/WO3 alone onto a jar wall and states that
"the Z-scheme heterojunction actively splits the incoming CO2"
(04_FIRE_Biorefinery/wetware_chemistry/Z_Scheme_Photocatalyst_Synthesis.md:64).

In the literature Ag/WO3 is not the CO2-reducing catalyst. It is a CHARGE
RESERVOIR: Ag single atoms on WO3 store electrons through irradiation-induced
W6+/W5+ valence oscillation, and those stored electrons scavenge holes from a
separate active component that does the reduction. Coupled to cobalt
phthalocyanine it lifts CoPc's rate about 100-fold, to ~1.5 mmol per gram of
CoPc per hour -- normalised to the CoPc, not to the composite.

A Z-scheme needs TWO semiconductors with staggered bands and a redox shuttle
or ohmic contact between them. Ag/WO3 is one semiconductor plus a metal. The
protocol has no partner material, no hole scavenger, and no measured activity.

Whether Ag/WO3 alone reduces CO2 at a usable rate is NOT settled here. The one
paper we could read gives its baseline only in a figure we could not extract,
and reports that the composite's activity is normalised to the partner. So
this module does not assert that the rate is zero. It asserts that the rate is
UNKNOWN and that the design specifies nothing from which it could be computed.

WHAT THE 30% WOULD COST IN CATALYST
-----------------------------------
To sustain the flowsheet's 0.437 kg/hr of ethanol you need ~1.6 kg/hr of CO.
At the figures above (computed, not asserted -- see ``report()``):

    at 145 umol/g/h (WO3/g-C3N4, the best WO3 figure found)  ->    394 kg
    at  30 umol/g/h (CeO2/WO3)                               ->  1,903 kg
    at   2.6 umol/g/h (pristine WO3)                         -> 22,000 kg

The project specifies 0.5 g. The gap is five to eight orders of magnitude, and
it is not closed by scaling a factor.

WHAT THIS MODULE DOES
---------------------
It computes CO production from catalyst mass and a named activity, so the
quantity has the right shape and a reader can substitute their own numbers.
With no catalyst mass specified -- the current state of both models -- it
reports ZERO and says why, rather than defaulting to a fraction of the exhaust.

Reporting zero is a statement about the DESIGN, not about photocatalysis: a
factory should not be credited with energy from a step whose size nobody has
written down.

SOURCES
-------
WO3 activities, all for CO:
  * pristine WO3 2.6 and oxygen-deficient WO3-x 16.1 umol/g/h --
    Catalysts 15(1):13 (2025), doi:10.3390/catal15010013.
  * Cs3Bi2I9/WO3 16.5 umol/g/h, 98.7% CO selectivity --
    Frontiers in Energy (2025), doi:10.1007/s11708-025-0989-1.
  * CeO2/WO3 30.1 umol/g/h -- Yaseen et al., SSRN 4374816.
  * WO3/g-C3N4 145 umol/g/h CO (and 133 CH4) -- 3D/2D Z-scheme, reported in a
    preprint-style summary; treated here as the OPTIMISTIC bound because it is
    the least independently verified of the five.

Ag/WO3 as a charge reservoir, W6+/W5+ valence oscillation, ~1.5 mmol
gCoPc^-1 h^-1 for CoPc/Ag/WO3 (~100x pure CoPc) --
Nature Communications (2026), doi:10.1038/s41467-026-68991-3.

Ethanol per CO: the Wood-Ljungdahl balance 6 CO + 3 H2O -> C2H5OH + 4 CO2 caps
the yield at 46.07/(6 x 28.01) = 0.274 kg ethanol per kg CO. With CO as the
sole carbon and electron source, part of the carbon is necessarily re-emitted
as CO2 to supply the electrons (the biological water-gas shift), so no strain
exceeds it. The 0.27 already used by both models is correct and is kept.
"""

#: Molar mass of carbon monoxide, kg/mol.
MW_CO_KG_PER_MOL = 0.02801

#: Published activities for CO2 photoreduction to CO on WO3-based catalysts,
#: micromoles of CO per gram of catalyst per hour. See SOURCES. Keys name the
#: material, because the activity belongs to the material and not to a mood:
#: there is no "optimistic Ag/WO3" figure to be had.
ACTIVITY_UMOL_G_H = {
    'WO3_PRISTINE': 2.6,
    'WO3_X_OXYGEN_DEFICIENT': 16.1,
    'CS3BI2I9_WO3_ZSCHEME': 16.5,
    'CEO2_WO3_ZSCHEME': 30.1,
    'WO3_GC3N4_ZSCHEME': 145.0,
}

#: The most favourable WO3 figure found, used where a single optimistic bound
#: is wanted. It belongs to a heterojunction with g-C3N4, which this project
#: does not have.
MOST_FAVOURABLE_KEY = 'WO3_GC3N4_ZSCHEME'

#: What the project specifies, kg. Half a gram of Ag/WO3 paint on a jar wall.
#: Z_Scheme_Photocatalyst_Synthesis.md:55.
SPECIFIED_CATALYST_MASS_KG = 0.0005

#: Wood-Ljungdahl stoichiometric ceiling, kg ethanol per kg CO.
#: 6 CO + 3 H2O -> C2H5OH + 4 CO2, i.e. 46.07/168.06.
ETHANOL_PER_CO_KG = 0.274

#: Ethanol rate the flowsheet claims, kg/hr. The number this module sizes.
FLOWSHEET_ETHANOL_KG_PER_HOUR = 0.4374

#: Higher heating value of ethanol, J/kg.
ETHANOL_HHV_J_KG = 29.7e6

#: The fraction both system models hard-coded, kept only so a test can pin
#: that it is no longer used to produce a stream.
LEGACY_ASSERTED_CO2_TO_CO_FRACTION = 0.30

#: Why the ethanol stream is reported as zero in both system models.
UNSPECIFIED_CATALYST_REASON = (
    "No catalyst mass, illuminated area or measured activity is specified "
    "anywhere in this project at factory scale, and CO production scales with "
    "catalyst mass, not with a fraction of the exhaust stream. The previous "
    "'30% of exhaust CO2' had neither a source nor the right dimensions. "
    "Until a catalyst mass and a measured activity exist, the ethanol stream "
    "is reported as zero: a factory should not be credited with energy from a "
    "step whose size is unknown. Set catalyst_mass_kg to see what a given "
    "inventory would yield, and compare it against catalyst_mass_for_co_rate, "
    "which is the number that makes the old assumption untenable."
)

#: What the protocol claims the catalyst does, and what the literature has it
#: doing instead. Not a quantity, but the reason a quantity is missing.
ZSCHEME_MISREADING = (
    "The protocol paints Ag/WO3 alone and says the Z-scheme heterojunction "
    "splits CO2. In the literature Ag/WO3 is a CHARGE RESERVOIR -- Ag single "
    "atoms store electrons by W6+/W5+ valence oscillation and feed a separate "
    "active component -- and a Z-scheme needs two semiconductors with "
    "staggered bands. Ag/WO3 is one semiconductor plus a metal. Whether it "
    "reduces CO2 usefully on its own is unresolved here; what is certain is "
    "that the design specifies no partner, no scavenger and no activity."
)


def co_production_rate_kg_s(catalyst_mass_kg, activity_umol_g_h):
    """CO produced, kg/s, from catalyst inventory and specific activity.

    Args:
        catalyst_mass_kg: mass of photocatalyst in the reactor, kg.
        activity_umol_g_h: micromoles of CO per gram of catalyst per hour.
    """
    if catalyst_mass_kg < 0 or activity_umol_g_h < 0:
        raise ValueError("catalyst mass and activity must be non-negative")
    grams = catalyst_mass_kg * 1000.0
    mol_per_hour = grams * activity_umol_g_h * 1e-6
    kg_per_hour = mol_per_hour * MW_CO_KG_PER_MOL
    return kg_per_hour / 3600.0


def ethanol_rate_kg_s(catalyst_mass_kg, activity_umol_g_h):
    """Ethanol at the Wood-Ljungdahl ceiling from that CO, kg/s.

    This is a CEILING, not a prediction: it assumes every molecule of CO
    produced is taken up and converted at the stoichiometric maximum, with no
    mass-transfer limit and no losses. CO is about half as soluble as CO2, and
    gas-liquid transfer is the usual rate-limiting step of these fermentations.
    """
    return co_production_rate_kg_s(catalyst_mass_kg,
                                   activity_umol_g_h) * ETHANOL_PER_CO_KG


def catalyst_mass_for_co_rate(co_kg_s, activity_umol_g_h):
    """Inverse: catalyst mass, kg, needed to sustain a given CO rate."""
    if activity_umol_g_h <= 0:
        raise ValueError("activity must be positive")
    co_kg_h = co_kg_s * 3600.0
    mol_per_hour = co_kg_h / MW_CO_KG_PER_MOL
    grams = mol_per_hour / (activity_umol_g_h * 1e-6)
    return grams / 1000.0


def catalyst_mass_for_ethanol_rate(ethanol_kg_s, activity_umol_g_h):
    """Catalyst mass, kg, for a given ethanol rate at the WL ceiling."""
    return catalyst_mass_for_co_rate(ethanol_kg_s / ETHANOL_PER_CO_KG,
                                     activity_umol_g_h)


def ethanol_stream_W(catalyst_mass_kg=None, activity_umol_g_h=None,
                     ethanol_hhv_J_kg=ETHANOL_HHV_J_KG):
    """Exported ethanol power, W, for the system models to use.

    With ``catalyst_mass_kg`` left as None -- the current state of this
    project -- returns 0.0. See ``UNSPECIFIED_CATALYST_REASON``.
    """
    if catalyst_mass_kg is None:
        return 0.0
    if activity_umol_g_h is None:
        activity_umol_g_h = ACTIVITY_UMOL_G_H[MOST_FAVOURABLE_KEY]
    return ethanol_rate_kg_s(catalyst_mass_kg,
                             activity_umol_g_h) * ethanol_hhv_J_kg


def is_specified(catalyst_mass_kg=None):
    """False while no catalyst inventory exists at factory scale.

    Mirrors ``is_calibrated()`` in the WATER modules: a correlation whose
    inputs are missing should say so rather than return a number.
    """
    return catalyst_mass_kg is not None


def shortfall_factor(catalyst_mass_kg=SPECIFIED_CATALYST_MASS_KG,
                     activity_key=MOST_FAVOURABLE_KEY):
    """How many times short the specified inventory is, at a named activity.

    At the project's 0.5 g and the best WO3 figure found, this is the number
    that decides the question -- not a judgement about photocatalysis.
    """
    needed = catalyst_mass_for_ethanol_rate(
        FLOWSHEET_ETHANOL_KG_PER_HOUR / 3600.0,
        ACTIVITY_UMOL_G_H[activity_key])
    return needed / catalyst_mass_kg


def report(indent="  "):
    """Human-readable summary of what the step can and cannot deliver."""
    eth_kg_s = FLOWSHEET_ETHANOL_KG_PER_HOUR / 3600.0
    lines = [
        f"{indent}Ag/WO3 photocatalytic CO2 -> CO step",
        f"{indent}  ethanol stream credited: 0 W  (catalyst NOT SPECIFIED)",
        f"{indent}  to sustain {FLOWSHEET_ETHANOL_KG_PER_HOUR:.3f} kg/hr of "
        f"ethanol you would need:",
    ]
    for label, activity in sorted(ACTIVITY_UMOL_G_H.items(),
                                  key=lambda kv: -kv[1]):
        mass = catalyst_mass_for_ethanol_rate(eth_kg_s, activity)
        lines.append(f"{indent}    {activity:>6.1f} umol/g/h  "
                     f"{mass:>12,.0f} kg   ({label})")
    lines.append(f"{indent}  specified in this project: "
                 f"{SPECIFIED_CATALYST_MASS_KG * 1000.0:.1f} g  "
                 f"-> short by {shortfall_factor():,.0f}x at the best "
                 f"WO3 figure found")
    return "\n".join(lines)


def run_simulation():
    """Phase entry point for run_digital_twin.py."""
    print("=" * 70)
    print("  PHOTOCATALYTIC CO2 -> CO: SIZING THE STEP")
    print("=" * 70)
    print(report())
    print("-" * 70)
    print("  Why zero, and not 30% of the exhaust:")
    for line in _wrap(UNSPECIFIED_CATALYST_REASON):
        print(f"  {line}")
    print("-" * 70)
    print("  What the protocol claims the catalyst does:")
    for line in _wrap(ZSCHEME_MISREADING):
        print(f"  {line}")
    print("=" * 70)
    print("  NOT SPECIFIED — see VALIDATION_DATASET.md for the measurements")
    print("  this twin is waiting for; catalyst inventory is not yet among")
    print("  them because there is no catalyst to weigh.")
    print("=" * 70)
    return {'ethanol_W': ethanol_stream_W(),
            'is_specified': is_specified(),
            'shortfall_factor': shortfall_factor()}


def _wrap(text, width=66):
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


if __name__ == "__main__":
    run_simulation()
