"""Nutrient recovery from the HTL aqueous phase: what struvite can and cannot close.

WHAT THIS REPLACES
------------------
idaes_master_flowsheet.py sized the recycled nutrients like this:

    n_recycled = aqueous_phase * 0.06  # ~60% N ends up in aqueous
    p_recycled = aqueous_phase * 0.03

Two asserted coefficients with no source, and a comment that contradicts the
number beside it: 0.06 is not 60% of anything in that line -- `aqueous_phase`
is a MASS of aqueous stream, not a nutrient inventory, so multiplying it by
0.06 gives "6% of the aqueous stream is nitrogen", which is a different claim
from "60% of the nitrogen ends up in the aqueous phase". The reported N 7.4%
and P 26.6% closures fall straight out of those two numbers.

There is also NO RECOVERY STEP. The flowsheet credits the culture with 100%
of whatever it decides is in the aqueous phase, as though dissolved ammonium
and phosphate in a dark, phenol-bearing liquor were already fertiliser. The
literature's whole subject is that getting them back out is the hard part.

THE RESULT THAT MATTERS, AND IT NEEDS NO CITATION
-------------------------------------------------
Struvite is magnesium ammonium phosphate, MgNH4PO4.6H2O. One nitrogen atom
per phosphorus atom: N:P = 1:1 by mole, from the formula.

This flowsheet already sizes its nutrient demand on Redfield stoichiometry,
C106 N16 P1 (idaes_master_flowsheet.py, where n_demand uses 14*16 and
p_demand uses 31*1). So the culture needs SIXTEEN nitrogen atoms per
phosphorus atom.

Precipitating phosphorus as struvite therefore returns, at most, one mole of
nitrogen for every sixteen the culture is asking for:

    max N closure from struvite alone = 1 / 16 = 6.25%

even at 100% phosphorus recovery, even with perfect chemistry, even with
unlimited magnesium. It is a ratio between a mineral formula and a biological
demand, and no process improvement touches it. "Recover the nutrients as
struvite" cannot be a nitrogen strategy. Nitrogen needs a different route or
it stays open, and this is why it stays the weak side.

The arithmetic is done in max_nitrogen_closure_from_struvite(), from the two
ratios rather than from a stored 0.0625, so it follows if either changes.

WHAT IS SOURCED, AND HOW WELL
-----------------------------
  * Partitioning of feed nutrients into the aqueous phase, and the need to
    dilute that phase before algae will grow in it: Bogarin Cantero, Li,
    Kalita, Zhang & Davidson, "Recovery of Nutrients from the Aqueous Phase
    of Hydrothermal Liquefaction -- A Review", Water 17(14):2099, 2025,
    doi:10.3390/w17142099.
  * The 92.8% phosphorus recovery by pH adjustment comes from a study on
    SPENT COFFEE GROUNDS, not from microalgae HTL. It is carried here as an
    upper reference for what the chemistry can do on a favourable liquor, NOT
    as this feedstock's value, and STRUVITE_P_RECOVERY_IS_THIS_FEEDSTOCK is
    False to say so. Microalgal HTL liquor differs in exactly the way that
    matters: the same review reports that excess ammonium in HTL aqueous
    phase can give a LOW recovery of ammoniacal nitrogen through struvite
    precipitation.

THE PUBLISHED CLAIMS, AND WHETHER THIS ROUTE REACHES THEM
---------------------------------------------------------
The project publishes P 88.6% and N 24.5% closure (README.md and
SIMULATION_REPORT.md). Neither appears in any calculation. Against this
route:

  PHOSPHORUS. Closure is (share reaching the liquor) x (share recovered from
  it). To return 88.6% of demand from a liquor holding 80% of the feed's
  phosphorus, the precipitation would have to recover 110.8% of what is in
  it. There is no such number. The claim is UNREACHABLE by struvite on the
  aqueous phase unless phosphorus partitions far better than the review's
  figure for nutrients generally -- it would need more than 88.6% of the
  feed's P in the liquor AND essentially perfect recovery. That is a real
  possibility worth measuring, since P does partition strongly to the
  aqueous phase, and it is the measurement VALIDATION_DATASET.md now asks
  for. What cannot stand is the claim with no partition figure behind it at
  all. partition_required_for_claim() does this arithmetic.

  NITROGEN. 24.5% is above the struvite ceiling of 6.25% by a factor of
  four, so struvite cannot deliver it at any recovery. The direct route adds
  under a percentage point at the dilution the liquor needs. Reaching 24.5%
  would need a nitrogen-specific route this design does not have -- ammonia
  stripping, say -- and the review's own 50% figure is for routes taken
  together, not for struvite.

is_calibrated() is False; nothing here has been measured on this plant's own
liquor.
"""
import sys
from pathlib import Path


# ---------------------------------------------------------------------------
# Stoichiometry. These are formulas and ratios, not measurements.
# ---------------------------------------------------------------------------

#: Struvite, MgNH4PO4.6H2O. One N per P, by the formula.
STRUVITE_N_TO_P_MOLAR = 1.0

#: Redfield, C106 N16 P1 -- the ratio idaes_master_flowsheet.py already uses
#: to size this culture's nutrient demand.
REDFIELD_N_TO_P_MOLAR = 16.0

#: Atomic masses, g/mol.
M_N = 14.007
M_P = 30.974

#: Struvite molar mass, g/mol, for sizing the solid and its magnesium demand.
M_STRUVITE = 245.41

#: Magnesium per phosphorus in struvite: one Mg per P, by the formula.
STRUVITE_MG_TO_P_MOLAR = 1.0
M_MG = 24.305


# ---------------------------------------------------------------------------
# Partitioning and recovery
# ---------------------------------------------------------------------------

#: Share of the feed's nutrients reporting to the HTL aqueous phase. The
#: review gives roughly 80% as the figure for nutrients generally; it is not
#: a measurement on this plant's liquor, and N and P do not partition
#: identically in reality. Held as ONE number with that caveat rather than as
#: two invented ones.
#: Bogarin Cantero et al., Water 17(14):2099, 2025, doi:10.3390/w17142099.
NUTRIENT_FRACTION_TO_AQUEOUS = 0.80

#: Phosphorus recovered from the aqueous phase as struvite by pH adjustment
#: with a magnesium source. 92.8% in a 2024 study on SPENT COFFEE GROUNDS.
STRUVITE_P_RECOVERY_FRACTION = 0.928

#: FALSE: the figure above is not from microalgal HTL liquor. See the module
#: docstring. Carried as a favourable reference, never as this feedstock's
#: measured value.
STRUVITE_P_RECOVERY_IS_THIS_FEEDSTOCK = False

#: Nitrogen recovery from HTL aqueous phase, review figure, for routes taken
#: TOGETHER rather than for struvite alone. Struvite's own nitrogen ceiling is
#: stoichiometric and far below this -- see max_nitrogen_closure_from_struvite.
#: Bogarin Cantero et al., Water 17(14):2099, 2025.
REVIEW_NITROGEN_RECOVERY_FRACTION = 0.50

#: Dilution the aqueous phase needs before microalgae will grow in it, as a
#: fold-dilution range. Driven by toxic organics (phenolics, N-heterocycles)
#: and by the liquor's dark colour, which attenuates the light the culture
#: needs. Bogarin Cantero et al., Water 17(14):2099, 2025.
DILUTION_RANGE_FOLD = (50.0, 500.0)

#: What the flowsheet asserted before this module existed, kept so the size
#: of the correction stays legible.
LEGACY_ASSERTED_N_COEFFICIENT = 0.06
LEGACY_ASSERTED_P_COEFFICIENT = 0.03
LEGACY_REPORTED_N_CLOSURE_PCT = 7.4
LEGACY_REPORTED_P_CLOSURE_PCT = 26.6

#: FALSE. This design has NO nutrient recovery unit. SIMULATION_REPORT.md
#: says so in as many words -- "Struvite precipitation on the HTL aqueous
#: phase remains the obvious next step, but no code models it" -- and no
#: specification in this repository calls for a precipitation vessel, a
#: magnesium dosing system or a solids separation step.
#:
#: This matters more than it looks. The old coefficients credited the culture
#: with recovered nutrients that no equipment in this plant recovers, which
#: is the same defect as the photocatalytic CO stream: a product stream
#: booked without the unit that would make it. So the AS-BUILT closure uses
#: the direct route only, and the struvite figures are reported separately as
#: what installing the unit WOULD buy.
STRUVITE_REACTOR_IS_SPECIFIED = False

#: What the project publishes, as shares of demand. README.md gives P 88.6%;
#: SIMULATION_REPORT.md gives N 24.5%. Neither appears in any calculation in
#: this repository -- they are carried here to be TESTED against, not used.
PUBLISHED_P_CLOSURE_CLAIM = 0.886
PUBLISHED_N_CLOSURE_CLAIM = 0.245

#: Nothing here has been measured on this plant's liquor.
_CALIBRATION_SOURCE = None


# ---------------------------------------------------------------------------
# The stoichiometric ceiling
# ---------------------------------------------------------------------------

def max_nitrogen_closure_from_struvite():
    """Largest share of the culture's N demand struvite can return. 1/16.

    Computed from the two ratios, not stored, so it follows if either is
    revised. This is a ceiling in the strong sense: it assumes every
    phosphorus atom in the feed is recovered as struvite and every struvite
    nitrogen reaches the culture. Real recovery is lower.
    """
    return STRUVITE_N_TO_P_MOLAR / REDFIELD_N_TO_P_MOLAR


def nitrogen_closure_from_struvite(p_closure_fraction):
    """N returned as a share of demand, when P closure is p_closure_fraction.

    Each mole of phosphorus recovered as struvite carries exactly one mole of
    nitrogen, against the sixteen the culture wants per phosphorus.

    Args:
        p_closure_fraction: phosphorus returned, as a share of P demand.

    Returns:
        Nitrogen returned, as a share of N demand.
    """
    if not 0.0 <= p_closure_fraction <= 1.0:
        raise ValueError("p_closure_fraction must be in [0, 1], got "
                         f"{p_closure_fraction}")
    return p_closure_fraction * max_nitrogen_closure_from_struvite()


def struvite_mass_per_kg_phosphorus():
    """kg of struvite formed per kg of phosphorus recovered."""
    return M_STRUVITE / M_P


def magnesium_per_kg_phosphorus():
    """kg of Mg that must be ADDED per kg of P recovered.

    Struvite needs one magnesium per phosphorus and HTL liquor does not
    supply it, so this is a consumable the design has to buy. It is reported
    because a recovery route whose reagent is ignored looks cheaper than it
    is.
    """
    return (STRUVITE_MG_TO_P_MOLAR * M_MG) / M_P


# ---------------------------------------------------------------------------
# The recovery path
# ---------------------------------------------------------------------------

def phosphorus_closure(p_recovery_fraction=None,
                       fraction_to_aqueous=NUTRIENT_FRACTION_TO_AQUEOUS):
    """Share of the culture's P demand returned by the struvite route.

    Two multiplications, both of which the old code skipped: only what
    partitions into the aqueous phase is available, and only what the
    precipitation actually captures comes back.
    """
    if p_recovery_fraction is None:
        p_recovery_fraction = STRUVITE_P_RECOVERY_FRACTION
    for name, value in (('p_recovery_fraction', p_recovery_fraction),
                        ('fraction_to_aqueous', fraction_to_aqueous)):
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"{name} must be in [0, 1], got {value}")
    return fraction_to_aqueous * p_recovery_fraction


def direct_aqueous_nitrogen_closure(dilution_fold,
                                    culture_volume_ratio=1.0,
                                    fraction_to_aqueous=
                                    NUTRIENT_FRACTION_TO_AQUEOUS):
    """N returned by feeding the aqueous phase back, limited by DILUTION.

    This is the other nitrogen route, and the dilution requirement is what
    caps it. The liquor must be diluted 50-500 fold before algae will grow in
    it, so a culture of a given size can only absorb so much liquor per cycle:
    at 100-fold dilution, one volume of culture takes one hundredth of a
    volume of liquor, and the nitrogen it carries comes with it.

    Note this does NOT apply to the struvite route. Struvite is a solid,
    separated from the liquor and dosed independently, so its phosphorus is
    not subject to the dilution cap at all. That asymmetry is the reason the
    phosphorus side can go far while the nitrogen side cannot.

    Args:
        dilution_fold: fold dilution required, e.g. 100.0.
        culture_volume_ratio: volumes of culture available per volume of
            liquor produced. 1.0 means the culture is the same size as the
            liquor stream.
        fraction_to_aqueous: share of feed nutrients in the liquor.

    Returns:
        Share of the liquor's nitrogen that can be returned per cycle, as a
        share of the culture's N demand, capped at 1.0.
    """
    if dilution_fold < 1.0:
        raise ValueError(f"dilution_fold must be >= 1, got {dilution_fold}")
    if culture_volume_ratio <= 0.0:
        raise ValueError("culture_volume_ratio must be positive, got "
                         f"{culture_volume_ratio}")
    absorbable = culture_volume_ratio / dilution_fold
    return min(1.0, absorbable) * fraction_to_aqueous


def combined_nitrogen_closure(dilution_fold, p_closure_fraction=None,
                              culture_volume_ratio=1.0):
    """Both nitrogen routes together, struvite plus diluted direct recycle."""
    if p_closure_fraction is None:
        p_closure_fraction = phosphorus_closure()
    return min(1.0,
               nitrogen_closure_from_struvite(p_closure_fraction)
               + direct_aqueous_nitrogen_closure(dilution_fold,
                                                 culture_volume_ratio))


def partition_required_for_claim(claim_fraction,
                                 recovery_fraction=
                                 STRUVITE_P_RECOVERY_FRACTION):
    """Share of the feed's nutrient that must reach the liquor for a claim.

    Closure = partition x recovery, so partition = closure / recovery. A
    result above 1.0 means the claim asks for more nutrient than exists in
    the stream it is supposed to come from, at that recovery.

    Returns:
        Required partition fraction. May exceed 1.0, which is the point.
    """
    if not 0.0 <= claim_fraction <= 1.0:
        raise ValueError(f"claim_fraction must be in [0, 1], got "
                         f"{claim_fraction}")
    if not 0.0 < recovery_fraction <= 1.0:
        raise ValueError(f"recovery_fraction must be in (0, 1], got "
                         f"{recovery_fraction}")
    return claim_fraction / recovery_fraction


def claim_is_reachable(claim_fraction,
                       recovery_fraction=STRUVITE_P_RECOVERY_FRACTION,
                       partition_fraction=NUTRIENT_FRACTION_TO_AQUEOUS):
    """Whether a published closure is attainable by this route."""
    return (partition_required_for_claim(claim_fraction, recovery_fraction)
            <= partition_fraction)


# ---------------------------------------------------------------------------
# What closing the loop does to the water
# ---------------------------------------------------------------------------

#: In closed loop on spirulina the binding problem is not the nutrients but
#: the SALT that comes with them. Arthrospira is grown in a carbonate medium
#: at high pH, HTL liquor carries sodium, and sulphate arrives with every
#: acid addition. Neither is consumed by the culture, so both accumulate
#: cycle on cycle. Electrodialysis removes them at an energy cost; a periodic
#: purge is the cheap fallback, and the purge is what caps closure.
SALT_ACCUMULATES_IN_CLOSED_LOOP = True


def purge_fraction_for_steady_state(salt_in_per_cycle_kg,
                                    max_salt_inventory_kg,
                                    cycles_to_steady_state=1):
    """Share of the loop volume that must be discarded each cycle.

    A loop that returns everything also returns the salt. At steady state the
    salt leaving in the purge equals the salt entering, which fixes the purge
    fraction; the nutrients in that purged volume leave with it, so this is
    the term that stops any closure reaching 100%.

    Args:
        salt_in_per_cycle_kg: salt entering the loop per cycle.
        max_salt_inventory_kg: the inventory the culture tolerates.
        cycles_to_steady_state: unused in the balance, accepted so a caller
            can document the transient it is reasoning about.

    Returns:
        Purge as a share of loop inventory per cycle, in [0, 1].
    """
    if max_salt_inventory_kg <= 0.0:
        raise ValueError("max_salt_inventory_kg must be positive, got "
                         f"{max_salt_inventory_kg}")
    if salt_in_per_cycle_kg < 0.0:
        raise ValueError("salt_in_per_cycle_kg must be >= 0, got "
                         f"{salt_in_per_cycle_kg}")
    del cycles_to_steady_state
    return min(1.0, salt_in_per_cycle_kg / max_salt_inventory_kg)


def closure_after_purge(closure_fraction, purge_fraction):
    """Closure once the purged volume is accounted for.

    The purge carries nutrients out at the loop's own concentration, so it
    scales the closure down directly.
    """
    for name, value in (('closure_fraction', closure_fraction),
                        ('purge_fraction', purge_fraction)):
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"{name} must be in [0, 1], got {value}")
    return closure_fraction * (1.0 - purge_fraction)


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------

def is_calibrated():
    """False. No measurement on this plant's own liquor exists.

    See VALIDATION_DATASET.md. Every figure here is from a review, from a
    different feedstock, or from a chemical formula.
    """
    return _CALIBRATION_SOURCE is not None


def as_built_closures(dilution_fold=100.0):
    """What THIS plant recycles, with the equipment it actually specifies.

    No precipitation vessel, no magnesium dosing, no solids separation. The
    only path back is the liquor itself, returned with the recycled process
    water and limited by the dilution the culture tolerates. Nitrogen and
    phosphorus travel together in that liquor, so they close equally.

    Returns:
        (n_closure, p_closure), both shares of demand.
    """
    if STRUVITE_REACTOR_IS_SPECIFIED:
        return (combined_nitrogen_closure(dilution_fold), phosphorus_closure())
    direct = direct_aqueous_nitrogen_closure(dilution_fold)
    return (direct, direct)


def summary(dilution_fold=100.0, purge_fraction=0.0):
    """Every closure figure this module can defend, in one dict.

    Both the as-built figures and the ones a struvite unit would buy, kept
    apart so neither can be read as the other.
    """
    p_closure = phosphorus_closure()
    n_struvite = nitrogen_closure_from_struvite(p_closure)
    n_direct = direct_aqueous_nitrogen_closure(dilution_fold)
    n_combined = combined_nitrogen_closure(dilution_fold, p_closure)
    n_built, p_built = as_built_closures(dilution_fold)
    return {
        'n_closure_as_built': n_built,
        'p_closure_as_built': p_built,
        'struvite_reactor_specified': STRUVITE_REACTOR_IS_SPECIFIED,
        'p_closure': p_closure,
        'n_closure_struvite_only': n_struvite,
        'n_closure_direct_only': n_direct,
        'n_closure_combined': n_combined,
        'n_ceiling_struvite': max_nitrogen_closure_from_struvite(),
        'p_closure_after_purge': closure_after_purge(p_closure,
                                                     purge_fraction),
        'n_closure_after_purge': closure_after_purge(n_combined,
                                                     purge_fraction),
        'struvite_kg_per_kg_P': struvite_mass_per_kg_phosphorus(),
        'magnesium_kg_per_kg_P': magnesium_per_kg_phosphorus(),
        'dilution_fold': dilution_fold,
        'purge_fraction': purge_fraction,
        'p_recovery_is_this_feedstock': STRUVITE_P_RECOVERY_IS_THIS_FEEDSTOCK,
        'is_calibrated': is_calibrated(),
        'published_p_claim': PUBLISHED_P_CLOSURE_CLAIM,
        'published_n_claim': PUBLISHED_N_CLOSURE_CLAIM,
        'p_partition_required_for_claim': partition_required_for_claim(
            PUBLISHED_P_CLOSURE_CLAIM),
        'p_claim_reachable': claim_is_reachable(PUBLISHED_P_CLOSURE_CLAIM),
        'n_claim_above_struvite_ceiling': (
            PUBLISHED_N_CLOSURE_CLAIM
            > max_nitrogen_closure_from_struvite()),
    }


def format_report(result, indent="  "):
    """Console report. States the ceiling before the numbers under it."""
    lines = [
        f"{indent}NUTRIENT RECOVERY — HTL aqueous phase",
        f"{indent}  AS BUILT (no recovery unit in this design):",
        f"{indent}    Nitrogen  : {result['n_closure_as_built']*100:6.2f}% "
        f"of demand",
        f"{indent}    Phosphorus: {result['p_closure_as_built']*100:6.2f}% "
        f"of demand",
        f"{indent}    The liquor returns with the recycled process water and "
        f"nothing else;",
        f"{indent}    there is no precipitation vessel, no magnesium dosing, "
        f"no solids step.",
        "",
        f"{indent}  IF A STRUVITE UNIT WERE INSTALLED — not a property of "
        f"this design:",
        f"{indent}  Phosphorus closure      : "
        f"{result['p_closure']*100:6.1f}% of demand",
        f"{indent}  Nitrogen, struvite only : "
        f"{result['n_closure_struvite_only']*100:6.1f}%",
        f"{indent}  Nitrogen, direct recycle: "
        f"{result['n_closure_direct_only']*100:6.1f}% "
        f"(at {result['dilution_fold']:.0f}x dilution)",
        f"{indent}  Nitrogen, both routes   : "
        f"{result['n_closure_combined']*100:6.1f}%",
        "",
        f"{indent}  CEILING: struvite can return at most "
        f"{result['n_ceiling_struvite']*100:.2f}% of the nitrogen",
        f"{indent}  demand, because struvite is 1 N per 1 P and the culture "
        f"needs 16 N per P.",
        f"{indent}  That is a ratio between a mineral formula and Redfield "
        f"stoichiometry;",
        f"{indent}  no improvement in recovery chemistry moves it. Phosphorus "
        f"can be closed",
        f"{indent}  a long way. Nitrogen cannot, by this route.",
        "",
        f"{indent}  Reagent: {result['magnesium_kg_per_kg_P']:.2f} kg Mg per "
        f"kg P recovered, which must be bought.",
        f"{indent}  Solid:   {result['struvite_kg_per_kg_P']:.2f} kg struvite "
        f"per kg P.",
    ]
    if result['purge_fraction'] > 0.0:
        lines.append(
            f"{indent}  After a {result['purge_fraction']*100:.1f}% purge: "
            f"P {result['p_closure_after_purge']*100:.1f}%, "
            f"N {result['n_closure_after_purge']*100:.1f}%")
    lines.append("")
    lines.append(f"{indent}  AGAINST THE PUBLISHED CLAIMS "
                 f"(P {result['published_p_claim']*100:.1f}%, "
                 f"N {result['published_n_claim']*100:.1f}%):")
    lines.append(
        f"{indent}    P: needs "
        f"{result['p_partition_required_for_claim']*100:.1f}% of the feed's "
        f"phosphorus in the")
    lines.append(
        f"{indent}       liquor at {STRUVITE_P_RECOVERY_FRACTION*100:.1f}% "
        f"recovery — "
        f"{'reachable' if result['p_claim_reachable'] else 'NOT REACHABLE'} "
        f"against the")
    lines.append(
        f"{indent}       {NUTRIENT_FRACTION_TO_AQUEOUS*100:.0f}% the review "
        f"gives. Measure the partition before citing it.")
    lines.append(
        f"{indent}    N: {result['published_n_claim']*100:.1f}% is "
        f"{result['published_n_claim']/result['n_ceiling_struvite']:.1f}x the "
        f"struvite ceiling.")
    lines.append(
        f"{indent}       Unreachable by this route at ANY recovery.")
    if not result['p_recovery_is_this_feedstock']:
        lines.append(
            f"{indent}  ⚠ The 92.8% phosphorus recovery is from SPENT COFFEE "
            f"GROUNDS, not from")
        lines.append(
            f"{indent}    microalgal HTL liquor. The same review reports that "
            f"excess ammonium")
        lines.append(
            f"{indent}    in HTL aqueous phase can give LOW recovery. Treat "
            f"it as an upper bound.")
    if not result['is_calibrated']:
        lines.append(f"{indent}  NOT CALIBRATED: no measurement on this "
                     f"plant's liquor exists.")
    return "\n".join(lines)


def run_simulation():
    """Phase entry point."""
    print("=" * 70)
    print("  NUTRIENT RECOVERY FROM THE HTL AQUEOUS PHASE")
    print("=" * 70)
    print(format_report(summary()))
    print("-" * 70)
    print("  Sensitivity to the dilution the liquor needs:")
    for fold in (50.0, 100.0, 200.0, 500.0):
        combined = combined_nitrogen_closure(fold)
        print(f"    {fold:5.0f}x dilution -> N closure "
              f"{combined*100:5.2f}%")
    print("  Phosphorus is unaffected by this: struvite is a solid, separated")
    print("  from the liquor and dosed on its own.")
    print("=" * 70)
    return summary()


if __name__ == "__main__":
    run_simulation()
