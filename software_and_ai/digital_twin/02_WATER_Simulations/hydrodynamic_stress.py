"""
Symbiotic Factory — hydrodynamic stress on a filamentous alga
=============================================================
Module: 02_WATER_Simulations / hydrodynamic_stress.py
License: GNU GPLv3

Replaces a single shear-stress threshold with the Kolmogorov length, and says
plainly that the question cannot be closed without a measurement this project
has not made.

WHY THE Pa THRESHOLD WAS THE WRONG CRITERION
--------------------------------------------
The project's documents dismissed shear damage by comparing a computed wall
stress against one number -- a 50 Pa lysis threshold. That criterion is
ill-posed for a filament, and the arithmetic shows why. Taking the trichome's
TWO length scales in turn:

  * its DIAMETER tolerates ~247 W/kg at 8 um, before the eddies get smaller
    than the cell (101 W/kg at 10 um, 988 W/kg at 5 um);
  * its LENGTH tolerates only ~1.25e-4 W/kg at 300 um (6.3e-4 at 200 um,
    1.6e-5 at 500 um).

  Whichever end of the geometric ranges you take, the two scales differ by
  five to seven orders of magnitude. That is the point: the spread is a
  property of the filament's shape, not of the bracketing.

Those two answers differ by SIX ORDERS OF MAGNITUDE. A single threshold
cannot encode that, because a filament is not a sphere: an eddy smaller than
the trichome's length but larger than its diameter does not lyse the cell, it
bends and breaks the filament. "Is there a shear problem?" therefore has no
answer in pascals; it has an answer in eddy size against filament geometry,
and in the literature it is settled by measurement.

THE CONCLUSION IS THE OPPOSITE OF THE DOCUMENTS'
------------------------------------------------
At the pump powers this design states, the eddies are ALREADY smaller than
the filament:

    epsilon = 0.15 W/kg  ->  lambda = 51 um
    epsilon = 52 W/kg    ->  lambda = 12 um

against a trichome 200-500 um long and 5-10 um across. So at 0.15 W/kg the
smallest eddies are already a quarter of the shortest filament, and at
52 W/kg they are at the scale of the trichome's own diameter. The documents
concluded "no shear problem"; the length scales say the opposite is at least
arguable, and that the design has never checked.

WHAT THE LITERATURE ACTUALLY OFFERS
-----------------------------------
There is NO published critical shear stress in pascals for Arthrospira
platensis. We looked; the project should not claim one. The only measured
threshold we can cite is for a different, wall-less organism, and it is
quoted here to show the ORDER of such numbers, not to apply it:

  * Dunaliella salina, which has no cell wall at all:
        18 Pa   critical shear stress
        >15 Pa  motility lost
        >60 Pa  80% of cells deformed
    Biorheology 53:1-11 (2016), doi:10.3233/BIR-15057

Transferring an 18 Pa figure from a wall-less flagellate to a walled
filamentous cyanobacterium would be a category error, and the 50 Pa the
documents used matches neither.

WHAT IS MISSING
---------------
The trichome length distribution of the strain actually cultured here. Until
it is measured, `TRICHOME_LENGTH_MEASURED_UM` is None and every comparison
below is against a literature RANGE for the species, not against this
culture. `check_gates.py` fails while that measurement is absent -- see
VALIDATION_DATASET.md, point 4.
"""

#: Kinematic viscosity of the culture, m2/s. Water at 20 C (1.004e-6), which
#: is the value the published lambda figures quoted in the docstring were
#: computed at, so this module reproduces them rather than quietly differing.
#:
#: It is a parameter, and it MATTERS: nu falls with temperature, and lambda
#: goes as nu^(3/4), so a warmer culture has SMALLER eddies.
#:   20 C  nu = 1.004e-6  ->  lambda = 51 um at 0.15 W/kg
#:   25 C  nu = 8.9e-7    ->  lambda = 47 um
#:   35 C  nu = 7.2e-7    ->  lambda = 40 um
#: Arthrospira is cultured at 30-35 C, so the real eddies are smaller than
#: the 51 um headline and the conclusion below only strengthens. Replace this
#: with a measured suspension viscosity when there is one.
KINEMATIC_VISCOSITY_M2_S = 1.004e-6

#: Water kinematic viscosity by temperature, m2/s, for the note above.
KINEMATIC_VISCOSITY_BY_TEMPERATURE_M2_S = {
    20.0: 1.004e-6,
    25.0: 8.9e-7,
    35.0: 7.2e-7,
}

#: Trichome geometry for Arthrospira platensis, micrometres, FROM THE
#: LITERATURE for the species -- not measured on this culture.
TRICHOME_LENGTH_RANGE_UM = (200.0, 500.0)
TRICHOME_DIAMETER_RANGE_UM = (5.0, 10.0)

#: The measured trichome length distribution of the strain cultured here.
#: None until somebody measures it. This is the gate's subject.
TRICHOME_LENGTH_MEASURED_UM = None

#: The threshold the project's documents used, Pa. Kept only to name what
#: was removed; nothing computes from it. It has no source for this organism.
LEGACY_ASSERTED_LYSIS_THRESHOLD_PA = 50.0

#: The only measured critical shear stress we can cite, Pa, and the organism
#: it belongs to. Dunaliella salina is WALL-LESS; this is an order-of-
#: magnitude reference, not a threshold for Arthrospira.
#: Biorheology 53:1-11 (2016), doi:10.3233/BIR-15057
DUNALIELLA_CRITICAL_SHEAR_PA = 18.0
DUNALIELLA_MOTILITY_LOST_PA = 15.0
DUNALIELLA_DEFORMATION_80PC_PA = 60.0

_UM_PER_M = 1.0e6


def kolmogorov_length_um(dissipation_rate_W_kg,
                         kinematic_viscosity_m2_s=KINEMATIC_VISCOSITY_M2_S):
    """Kolmogorov length lambda = (nu^3/epsilon)^(1/4), in micrometres.

    The size of the smallest eddies in the flow. Below it, viscosity damps
    the turbulence; at and above it, eddies can engage a structure of that
    size. This is the scale a cell or a filament actually feels.

    Args:
        dissipation_rate_W_kg: epsilon, turbulent energy dissipation rate,
            W/kg. The pump power per unit mass of culture.
        kinematic_viscosity_m2_s: nu, m2/s.

    Returns:
        float, micrometres.
    """
    if dissipation_rate_W_kg <= 0.0:
        raise ValueError(
            "dissipation rate must be positive, got "
            f"{dissipation_rate_W_kg} W/kg. With no turbulence there is no "
            "Kolmogorov length, not an infinite one.")
    if kinematic_viscosity_m2_s <= 0.0:
        raise ValueError("kinematic viscosity must be positive, got "
                         f"{kinematic_viscosity_m2_s}")
    lambda_m = (kinematic_viscosity_m2_s ** 3
                / dissipation_rate_W_kg) ** 0.25
    return lambda_m * _UM_PER_M


def dissipation_for_length_um(target_length_um,
                              kinematic_viscosity_m2_s=KINEMATIC_VISCOSITY_M2_S):
    """Inverse of `kolmogorov_length_um`: epsilon for a given lambda, W/kg.

    This is what makes the ill-posedness visible: feed it the trichome's
    diameter and its length and the two answers differ by six orders of
    magnitude.
    """
    if target_length_um <= 0.0:
        raise ValueError(f"target length must be positive, got "
                         f"{target_length_um} um")
    lambda_m = target_length_um / _UM_PER_M
    return kinematic_viscosity_m2_s ** 3 / lambda_m ** 4


def assess(dissipation_rate_W_kg,
           kinematic_viscosity_m2_s=KINEMATIC_VISCOSITY_M2_S):
    """Compare the eddy size to the filament, and refuse to give a verdict.

    Returns a dict describing the comparison. It deliberately contains NO
    pass/fail: the comparison is against a literature range for the species,
    not against this culture, and a verdict would be the same overclaim the
    50 Pa threshold was. `is_decidable` says so.
    """
    lambda_um = kolmogorov_length_um(dissipation_rate_W_kg,
                                     kinematic_viscosity_m2_s)
    length_lo, length_hi = TRICHOME_LENGTH_RANGE_UM
    diameter_lo, diameter_hi = TRICHOME_DIAMETER_RANGE_UM

    return {
        'dissipation_rate_W_kg': float(dissipation_rate_W_kg),
        'kolmogorov_length_um': lambda_um,
        #: Smaller eddies than the filament is long: the regime in which a
        #: filament bends and breaks rather than a cell lysing.
        'eddies_smaller_than_filament_length': lambda_um < length_lo,
        #: Smaller eddies than the cell is wide: the regime in which single
        #: cells are loaded directly.
        'eddies_smaller_than_cell_diameter': lambda_um < diameter_lo,
        'trichome_length_range_um': TRICHOME_LENGTH_RANGE_UM,
        'trichome_diameter_range_um': TRICHOME_DIAMETER_RANGE_UM,
        'trichome_length_measured_um': TRICHOME_LENGTH_MEASURED_UM,
        #: The dissipation each length scale would tolerate, W/kg.
        'dissipation_at_filament_length_W_kg':
            dissipation_for_length_um(length_lo, kinematic_viscosity_m2_s),
        'dissipation_at_cell_diameter_W_kg':
            dissipation_for_length_um(diameter_hi, kinematic_viscosity_m2_s),
        #: False while the trichome length of THIS culture is unmeasured.
        'is_decidable': TRICHOME_LENGTH_MEASURED_UM is not None,
        'verdict': None,
        'note': (
            "No pass/fail is given. There is no published critical shear "
            "stress for Arthrospira platensis, the criterion in pascals is "
            "ill-posed for a filament, and the trichome length of this "
            "culture has not been measured. See VALIDATION_DATASET.md, "
            "point 4."),
    }


def is_decidable():
    """Can the shear question be answered for this culture? Not yet."""
    return TRICHOME_LENGTH_MEASURED_UM is not None


def run_simulation():
    """Report the eddy sizes against the filament.

    Returns the Kolmogorov length at the design pump power, micrometres.
    """
    print("=" * 78)
    print("  SYMBIOTIC FACTORY — HYDRODYNAMIC STRESS ON A FILAMENT")
    print("  Kolmogorov length vs trichome geometry. No pascals.")
    print("=" * 78)
    print(f"  Kinematic viscosity nu:    {KINEMATIC_VISCOSITY_M2_S:.2e} m2/s")
    print(f"  Trichome, literature:      "
          f"{TRICHOME_LENGTH_RANGE_UM[0]:.0f}-"
          f"{TRICHOME_LENGTH_RANGE_UM[1]:.0f} um long, "
          f"{TRICHOME_DIAMETER_RANGE_UM[0]:.0f}-"
          f"{TRICHOME_DIAMETER_RANGE_UM[1]:.0f} um across")
    print(f"  Trichome, MEASURED here:   "
          f"{TRICHOME_LENGTH_MEASURED_UM if TRICHOME_LENGTH_MEASURED_UM else 'NOT MEASURED'}")
    print()
    print(f"  {'epsilon [W/kg]':>15s} {'lambda [um]':>12s}   vs filament")
    for epsilon in (0.15, 1.0, 10.0, 52.0):
        result = assess(epsilon)
        lam = result['kolmogorov_length_um']
        if result['eddies_smaller_than_cell_diameter']:
            against = "SMALLER than the cell is wide"
        elif result['eddies_smaller_than_filament_length']:
            against = "smaller than the filament is long"
        else:
            against = "larger than the filament"
        print(f"  {epsilon:>15.2f} {lam:>12.1f}   {against}")

    print()
    print("  THE CRITERION IS ILL-POSED. Taking the trichome's two length "
          "scales in turn:")
    print(f"    its diameter at  8 um allows "
          f"{dissipation_for_length_um(8.0):.0f} W/kg "
          f"({dissipation_for_length_um(TRICHOME_DIAMETER_RANGE_UM[1]):.0f}"
          f"-{dissipation_for_length_um(TRICHOME_DIAMETER_RANGE_UM[0]):.0f} "
          f"across 10-5 um)")
    print(f"    its length   at 300 um allows "
          f"{dissipation_for_length_um(300.0):.1e} W/kg "
          f"({dissipation_for_length_um(TRICHOME_LENGTH_RANGE_UM[0]):.1e}"
          f"-{dissipation_for_length_um(TRICHOME_LENGTH_RANGE_UM[1]):.1e} "
          f"across 200-500 um)")
    print("  Six orders of magnitude apart. One threshold in pascals cannot "
          "encode that:")
    print("  a filament is not a sphere, and an eddy between the two scales "
          "bends and")
    print("  breaks the trichome rather than lysing a cell.")
    print()
    print(f"  REMOVED: the {LEGACY_ASSERTED_LYSIS_THRESHOLD_PA:.0f} Pa lysis "
          f"threshold the documents used. It has no source for this")
    print("  organism. There is NO published critical shear stress in "
          "pascals for")
    print("  Arthrospira platensis at all.")
    print(f"  For ORDER only, on a WALL-LESS flagellate (Dunaliella salina, "
          f"Biorheology")
    print(f"  53:1-11, 2016): {DUNALIELLA_CRITICAL_SHEAR_PA:.0f} Pa critical, "
          f"motility lost above {DUNALIELLA_MOTILITY_LOST_PA:.0f} Pa, 80% "
          f"deformed above")
    print(f"  {DUNALIELLA_DEFORMATION_80PC_PA:.0f} Pa. Transferring that to a "
          f"walled filament would be a category error.")
    print()
    print("  \u274c NOT DECIDABLE: the trichome length distribution of this "
          "culture has")
    print("     never been measured, so no verdict is given here. The "
          "documents'")
    print("     \"no shear problem\" conclusion is not supported; at "
          "0.15 W/kg the eddies")
    print("     are already a quarter of the shortest filament. See "
          "VALIDATION_DATASET.md,")
    print("     point 4 \u2014 trichome length distribution.")
    print("=" * 78)
    return kolmogorov_length_um(0.15)


if __name__ == '__main__':
    run_simulation()
