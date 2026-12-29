"""
Symbiotic Factory — Electricity and carbon balance of the LED photobioreactor
=============================================================================
Module: 00_Orchestrator / energy_carbon.py
License: MIT

Answers one question the rest of the twin never asked: does the LED-lit
cycloreactor fix more CO2 than the electricity it burns emits?

It is built from three *separate* physical parameters instead of one lumped
"efficiency", because a lumped figure hides which of them you would have to
improve:

  1. luminaire photon efficacy        [umol photons per joule of wall plug]
  2. biomass yield on light           [g dry biomass per mol PAR photons]
  3. auxiliary load factor            [-] pumping, thermal regulation,
                                          control, harvesting and dewatering,
                                          as a multiple of the lighting load

Grid carbon intensity is an INPUT, never a constant: the same reactor is a
carbon sink or a carbon source depending only on where it is plugged in.
The output carries its SIGN, and the module reports the break-even grid
intensity below which the reactor stops being a net emitter.

PUBLISHED ANCHORS
-----------------
Photon efficacy
  * Top-tier DLC-listed broad-spectrum horticultural fixtures are at
    2.8-3.2 umol/J at the fixture (e.g. Gavita Pro RS 2400e, 3.2 umol/J,
    DesignLights Consortium QPL, 2026). 3.2 umol/J is the default here.
  * Monochromatic deep-red (660 nm) packages do better, because a 660 nm
    photon carries less energy: the quantum limit at 660 nm is
    hc/lambda = 3.01e-19 J per photon, i.e. 5.52 umol/J at a wall-plug
    efficiency of 1. Package-level claims of 4.1-4.5 umol/J correspond to
    74-82% wall-plug efficiency and are NOT confirmed by any DLC or LM-79
    report we could retrieve; treat them as a vendor ceiling, which is why
    PHOTON_EFFICACY_CEILING_UMOL_PER_J below rejects anything above 4.5.
    The hard physical ceiling at 660 nm is 5.52 umol/J, not 4.5.

Biomass yield on light
  * The theoretical maximum for red light is 1.5-1.8 g dry biomass per mol
    PAR photons (8-10 photons per CO2 fixed at ~0.5 g C per g biomass).
  * ~1.3 g/mol is the best figure reached in a well-mixed simulated PBR.
  * 1.0 g/mol is the default here: it is what a real reactor with light
    gradients, respiration and dark zones delivers.

Specific electricity
  * 102.71 kWh per kg of dry microalgae for a 1 m3 renewable-energy-driven
    light-guiding cultivation system, with a GWP20 of 90.82 kg CO2-eq/kg
    (Energy, environmental and techno-economic assessment of a renewable
    energy-driven light-guiding microalgae cultivation system,
    Energy Conversion and Management: X / ScienceDirect, 2026,
    doi:10.1016/j.ecmx.2026.101463 family, article S2211926426001463).
  * Other designs span an order of magnitude: ~44.8 kWh/kg under artificial
    light in one study, ~11-85 kWh/kg across pilot configurations in a
    primary-data LCA, and 267 kWh/kg at one industrial Chlorella plant.
    Electricity is the carbon hotspot in every one of them.
  * This module's defaults (3.2 umol/J, 1.0 g/mol, x1.3) give 112.8 kWh/kg,
    which is 9.9% above the 102.71 anchor -- inside 10%, but only just.

Grid carbon intensity
  * 19.6 gCO2e/kWh  French GENERATION average, 2025 (RTE, Bilan electrique
    2025, published April 2026; consumption-side, with trade, 20.0).
  * 29.0 gCO2e/kWh  French LIFE-CYCLE intensity, 2025 (same RTE review).
    Other consumption-side life-cycle estimates for France 2025 run higher,
    ~41 gCO2e/kWh on Ember/Our World in Data bases; the scenario table
    keeps RTE's own figure because it is the one RTE publishes alongside
    19.6, so the two are on the same accounting basis.
  * 210 gCO2e/kWh  EU-27 generation average, 2025 (Ember, Global Electricity
    Review 2026; 211 in 2024). Eurelectric's Power Barometer 2026 reports
    182 gCO2/kWh for the same year on an Elda basis -- a reminder that the
    European number is methodology-dependent to +/-15%.
  * ~41 gCO2e/kWh  utility-scale PV, life-cycle median (IPCC AR5 Annex III).
    This matters: at the DEFAULT parameters it is above the break-even
    intensity computed below, so dedicating a solar farm to the reactor does
    not flip the sign either.

HOW FAR FROM A SINK, AND IN WHICH DIRECTION
-------------------------------------------
The sign is NOT unconditional, and saying so would be the same kind of
overclaim in reverse. At the defaults the reactor emits 1.21x what it fixes
on RTE's 19.6 gCO2e/kWh. But:

  * `max_electricity_for_sink(19.6)` is 94.4 kWh/kg against the 112.8 kWh/kg
    the defaults draw. A 16% cut in specific electricity flips the sign on
    the French production grid -- that is an engineering target, not a wall.
  * At BOTH physical ceilings (4.5 umol/J, 1.8 g/mol) with lighting only, the
    reactor draws 34.3 kWh/kg and its break-even rises to 53.3 gCO2e/kWh. It
    is then a net sink on the French grid AND on dedicated PV, though still
    a heavy source on the EU average.

So the defensible statement is: at realistic, published parameters this
reactor is a net carbon SOURCE on every real grid including dedicated PV, and
closing the gap is a lighting-efficiency and auxiliary-load problem of order
20%, not an appeal to a cleaner grid. Improving the grid cannot fix it;
improving the reactor can.

Carbon fixed
  * 1.8504 kg CO2 per kg of dry biomass, from the carbon content of algal
    biomass (50.5% C x 44.01/12.011). Derived here, not asserted, and the
    same figure chlorella_flux.py and idaes_master_flowsheet.py now use.

WHAT THIS MODULE DOES NOT CLAIM
-------------------------------
  * It is an OPERATIONAL balance: it counts the electricity the reactor
    draws, not the embodied carbon of the reactor, the LEDs, the nutrients
    or the CO2 supply chain. Every one of those makes the balance worse, so
    the net figure here is a LOWER BOUND on emissions.
  * Carbon FIXED is not carbon SEQUESTERED. Biomass carbon returns to the
    atmosphere on a timescale of months unless it is locked into a
    recalcitrant solid. See `carbon_currencies()`.
  * Bottled industrial CO2 fed to the reactor is a DISPLACEMENT of an
    existing emission, not a removal: that molecule was already going to be
    released, and capturing it here only delays it by one biomass cycle.

Usage: python energy_carbon.py
"""

from dataclasses import dataclass

# =============================================================================
# Physical ceilings. Crossing one of these is a parameter error, not an
# optimistic assumption, so the constructor raises instead of reporting.
# =============================================================================

#: Practical ceiling for a packaged horticultural LED, umol/J. The thermo-
#: dynamic ceiling at 660 nm is 5.52 umol/J (wall-plug efficiency 1); 4.5 is
#: the most any vendor claims at the package. Anything above it is a typo or
#: a units error.
PHOTON_EFFICACY_CEILING_UMOL_PER_J = 4.5

#: The THERMODYNAMIC ceiling at 660 nm, umol/J: a 660 nm photon carries
#: hc/lambda = 3.01e-19 J, so one joule buys 5.52 umol of them at a wall-plug
#: efficiency of 1. Nothing can exceed this at that wavelength, ever. The
#: practical ceiling above is lower because no fixture converts all its
#: electricity to photons; the band between them (4.5-5.52) is physically
#: allowed and not buildable today, and the sensitivity sweep marks points
#: there as unbuildable rather than pretending they are unreachable.
PHOTON_EFFICACY_PHYSICAL_CEILING_UMOL_PER_J = 5.52

#: Theoretical maximum biomass yield on red light, g dry biomass per mol PAR
#: photons. Above this you are claiming fewer than 8 photons per fixed CO2.
YIELD_ON_LIGHT_CEILING_G_PER_MOL = 1.8

#: Carbon mass fraction of dry algal biomass. A generic figure for algal
#: biomass, not a measurement of this culture; `twin/stoichiometry.py` gives
#: what A. platensis' own published elemental formula implies instead.
CARBON_MASS_FRACTION_DRY_BIOMASS = 0.505

#: Molar mass ratio CO2/C, g/mol over g/mol (IUPAC 2021).
M_CO2_OVER_M_C = 44.01 / 12.011

#: kg CO2 fixed per kg of dry algal biomass: 1.8504, DERIVED from the two
#: constants above rather than asserted. It read 1.83 until 2026-12-29, which
#: is 0.505 x 3.664 rounded down by 0.02 -- a figure the module's own
#: docstring already contradicted. The repository asked which of the two to
#: keep (README, "CO2 per kg of dry biomass: 1.83 or 1.8504?"); the answer is
#: the derivation, so there is now nothing left to round.
#:
#: TO BE REVIEWED OR IMPROVED: 0.505 is generic. Nobody has measured the
#: carbon content of THIS culture. An elemental analysis (CHNS) of a dried
#: sample would settle it and would move every carbon figure below with it.
CO2_FIXED_PER_KG_DRY_BIOMASS = CARBON_MASS_FRACTION_DRY_BIOMASS * M_CO2_OVER_M_C

#: Named grid scenarios, gCO2e/kWh. See the module docstring for sources.
GRID_SCENARIOS = {
    'FR_RTE_2025_PRODUCTION': 19.6,
    'FR_RTE_2025_LIFECYCLE': 29.0,
    'EU_EMBER_2025': 210.0,
}

#: Life-cycle intensity of utility-scale PV, gCO2e/kWh (IPCC AR5 Annex III
#: median). Quoted for comparison with the break-even intensity; it is not a
#: scenario because a reactor is never powered by PV alone around the clock.
PV_LIFECYCLE_GCO2E_PER_KWH = 41.0

_J_PER_KWH = 3.6e6
_G_PER_KG = 1000.0
_UMOL_PER_MOL = 1.0e6


@dataclass
class LightingParameters:
    """The three parameters that set the reactor's specific electricity.

    Args:
        photon_efficacy_umol_per_J: PAR photons delivered per joule drawn at
            the wall, at the FIXTURE (not at the chip). Default 3.2.
        yield_on_light_g_per_mol: g of dry biomass per mol of PAR photons
            delivered to the culture. Default 1.0.
        auxiliary_load_factor: total electrical load as a multiple of the
            lighting load: pumping, thermal regulation, control, harvesting
            and dewatering. 1.0 means lighting only. Default 1.3 (+30%).
    """

    photon_efficacy_umol_per_J: float = 3.2
    yield_on_light_g_per_mol: float = 1.0
    auxiliary_load_factor: float = 1.3

    def __post_init__(self):
        if self.photon_efficacy_umol_per_J <= 0.0:
            raise ValueError(
                "photon_efficacy_umol_per_J must be positive, got "
                f"{self.photon_efficacy_umol_per_J}")
        if self.photon_efficacy_umol_per_J > PHOTON_EFFICACY_CEILING_UMOL_PER_J:
            raise ValueError(
                f"photon efficacy {self.photon_efficacy_umol_per_J} umol/J "
                f"exceeds the ceiling of {PHOTON_EFFICACY_CEILING_UMOL_PER_J} "
                "umol/J for a packaged LED. The thermodynamic limit at 660 nm "
                "is 5.52 umol/J at a wall-plug efficiency of 1; no fixture "
                "reaches it. Check the units.")
        if self.yield_on_light_g_per_mol <= 0.0:
            raise ValueError(
                "yield_on_light_g_per_mol must be positive, got "
                f"{self.yield_on_light_g_per_mol}")
        if self.yield_on_light_g_per_mol > YIELD_ON_LIGHT_CEILING_G_PER_MOL:
            raise ValueError(
                f"yield on light {self.yield_on_light_g_per_mol} g/mol "
                f"exceeds the theoretical maximum of "
                f"{YIELD_ON_LIGHT_CEILING_G_PER_MOL} g/mol for red light "
                "(8-10 photons per fixed CO2). This is not an aggressive "
                "assumption, it is a violation of the quantum requirement of "
                "photosynthesis.")
        if self.auxiliary_load_factor < 1.0:
            raise ValueError(
                "auxiliary_load_factor is a MULTIPLE of the lighting load and "
                f"cannot be below 1.0, got {self.auxiliary_load_factor}")


def specific_electricity(params=None):
    """Electricity drawn per kg of dry biomass, in kWh/kg.

    Args:
        params: a LightingParameters instance (defaults to the defaults).

    Returns:
        dict with photons_mol_per_kg, light_kWh_per_kg, auxiliary_kWh_per_kg
        and total_kWh_per_kg.
    """
    params = params or LightingParameters()

    photons_mol_per_kg = _G_PER_KG / params.yield_on_light_g_per_mol
    light_J_per_kg = (photons_mol_per_kg * _UMOL_PER_MOL
                      / params.photon_efficacy_umol_per_J)
    light_kWh = light_J_per_kg / _J_PER_KWH
    total_kWh = light_kWh * params.auxiliary_load_factor

    return {
        'photons_mol_per_kg': photons_mol_per_kg,
        'light_kWh_per_kg': light_kWh,
        'auxiliary_kWh_per_kg': total_kWh - light_kWh,
        'total_kWh_per_kg': total_kWh,
    }


def break_even_grid_intensity(params=None):
    """Grid intensity at which the reactor breaks even, in gCO2e/kWh.

    Below this figure the reactor is a net carbon sink; above it, a net
    source. It depends ONLY on the specific electricity and on how much CO2
    a kg of biomass holds -- not on which grid you are on.

    Returns:
        float, gCO2e/kWh.
    """
    total_kWh = specific_electricity(params)['total_kWh_per_kg']
    return CO2_FIXED_PER_KG_DRY_BIOMASS * _G_PER_KG / total_kWh


def max_electricity_for_sink(grid_intensity_gCO2e_per_kWh):
    """Largest specific electricity that still makes the reactor a sink.

    The inverse question to `break_even_grid_intensity`: given a grid you
    cannot change, how much electricity per kg may the reactor draw before it
    becomes a net emitter?

    Args:
        grid_intensity_gCO2e_per_kWh: carbon intensity of the electricity,
            strictly positive.

    Returns:
        float, kWh per kg of dry biomass.
    """
    if grid_intensity_gCO2e_per_kWh <= 0.0:
        raise ValueError(
            "grid carbon intensity must be positive to invert the balance, "
            f"got {grid_intensity_gCO2e_per_kWh}")
    return (CO2_FIXED_PER_KG_DRY_BIOMASS * _G_PER_KG
            / grid_intensity_gCO2e_per_kWh)


def carbon_balance(grid_intensity_gCO2e_per_kWh, params=None):
    """Net operational CO2 balance per kg of dry biomass.

    Args:
        grid_intensity_gCO2e_per_kWh: carbon intensity of the electricity the
            reactor actually draws. Required, and deliberately so: there is
            no defensible default.
        params: a LightingParameters instance.

    Returns:
        dict with total_kWh_per_kg, co2_emitted_kg_per_kg,
        co2_fixed_kg_per_kg, net_co2_kg_per_kg (POSITIVE = net emitter),
        emitted_over_fixed, is_net_sink and break_even_gCO2e_per_kWh.
    """
    if grid_intensity_gCO2e_per_kWh < 0.0:
        raise ValueError(
            "grid carbon intensity cannot be negative, got "
            f"{grid_intensity_gCO2e_per_kWh}")

    electricity = specific_electricity(params)
    total_kWh = electricity['total_kWh_per_kg']

    emitted = total_kWh * grid_intensity_gCO2e_per_kWh / _G_PER_KG
    fixed = CO2_FIXED_PER_KG_DRY_BIOMASS
    net = emitted - fixed

    return {
        'grid_intensity_gCO2e_per_kWh': float(grid_intensity_gCO2e_per_kWh),
        'total_kWh_per_kg': total_kWh,
        'light_kWh_per_kg': electricity['light_kWh_per_kg'],
        'auxiliary_kWh_per_kg': electricity['auxiliary_kWh_per_kg'],
        'co2_emitted_kg_per_kg': emitted,
        'co2_fixed_kg_per_kg': fixed,
        #: Positive means the reactor emits more than it fixes.
        'net_co2_kg_per_kg': net,
        'emitted_over_fixed': emitted / fixed,
        'is_net_sink': net < 0.0,
        'break_even_gCO2e_per_kWh': break_even_grid_intensity(params),
        #: Specific electricity that would make this grid break even, and the
        #: factor the reactor is away from it (>1 means it draws too much).
        'max_kWh_per_kg_for_sink': (
            max_electricity_for_sink(grid_intensity_gCO2e_per_kWh)
            if grid_intensity_gCO2e_per_kWh > 0 else float('inf')),
    }


def scenario_table(params=None):
    """Run `carbon_balance` for every named grid scenario.

    Returns:
        dict: scenario name -> the carbon_balance result.
    """
    return {name: carbon_balance(intensity, params)
            for name, intensity in GRID_SCENARIOS.items()}


# =============================================================================
# The two carbon currencies
# =============================================================================
#: Carbon mass fraction of biochar from algal hydrochar pyrolysed at 500 C.
#: Range in the literature is 0.70-0.85; 0.75 is the middle.
BIOCHAR_CARBON_FRACTION = 0.75

#: 100-year permanence fraction of biochar carbon. The IPCC 2019 Refinement
#: tiers this on H:Corg: 0.8 below 0.4, 0.5 between 0.4 and 0.7. This twin
#: measures O:C, not H:C, and its design point FAILS its own recalcitrance
#: target (O:C 0.247 against < 0.2, see check_gates.py), so the conservative
#: tier is the only defensible one here.
#:
#: TO BE REVIEWED OR IMPROVED -- WHICH FRAMEWORK APPLIES IS NOT DECIDED.
#: Two frameworks give different answers and this twin has not chosen between
#: them: the IPCC 2019 Refinement keys permanence on H:Corg (and at this
#: char's H:C of 1.012 gives NO tier at all, a harsher verdict than the 0.5
#: below), while the European Biochar Certificate keys it differently and
#: would admit char this twin's own gate rejects. That choice is Xav's and is
#: deliberately left open; pull request #11 proposes one answer and is NOT
#: merged. Until it is settled, 0.5 is a placeholder standing in for a
#: decision, not a measurement.
#:
#: What would make it moot: measure H:Corg and organic carbon on the kiln's
#: own feed (issue #25). Neither has been measured, which is why gate 6 fails
#: and why ipcc_permanence_fraction() is allowed to return None.
BIOCHAR_PERMANENCE_FRACTION = 0.5

_M_CO2_OVER_C = 44.01 / 12.011


def carbon_currencies(biomass_dry_kg_s, biochar_kg_s,
                      grid_intensity_gCO2e_per_kWh, params=None,
                      biochar_carbon_fraction=BIOCHAR_CARBON_FRACTION,
                      permanence_fraction=BIOCHAR_PERMANENCE_FRACTION):
    """Separate carbon FIXED from carbon SEQUESTERED, in kg/hr.

    These are not the same currency and summing them is the single most
    common way a biorefinery flowsheet overstates its climate benefit:

      * FIXED    CO2 pulled out of the gas phase into living biomass. It
                 returns to the atmosphere when the biomass is burnt,
                 digested, or refined into a fuel that is then burnt --
                 which is exactly what this factory does with the biocrude,
                 the ethanol and the syngas. A fixed tonne is a loan, not a
                 removal.
      * SEQUESTERED  carbon locked in a recalcitrant solid: the biochar from
                 the pyrolyzer and the HTL residue that ends up in it. Only
                 this fraction is a removal, and only for as long as the
                 permanence fraction holds.

    Args:
        biomass_dry_kg_s: dry biomass production, kg/s.
        biochar_kg_s: biochar leaving the pyrolyzer, kg/s.
        grid_intensity_gCO2e_per_kWh: intensity of the reactor's electricity.
        params: LightingParameters for the lighting electricity.
        biochar_carbon_fraction: carbon mass fraction of the biochar.
        permanence_fraction: 100-year permanence of that carbon.

    Returns:
        dict of kg/hr figures plus the net removal and its sign.
    """
    if not 0.0 <= biochar_carbon_fraction <= 1.0:
        raise ValueError("biochar_carbon_fraction must be in [0, 1], got "
                         f"{biochar_carbon_fraction}")
    if not 0.0 <= permanence_fraction <= 1.0:
        raise ValueError("permanence_fraction must be in [0, 1], got "
                         f"{permanence_fraction}")

    per_hour = 3600.0
    biomass_kg_hr = biomass_dry_kg_s * per_hour
    biochar_kg_hr = biochar_kg_s * per_hour

    fixed = biomass_kg_hr * CO2_FIXED_PER_KG_DRY_BIOMASS
    sequestered_gross = biochar_kg_hr * biochar_carbon_fraction * _M_CO2_OVER_C
    sequestered = sequestered_gross * permanence_fraction

    balance = carbon_balance(grid_intensity_gCO2e_per_kWh, params)
    emitted = biomass_kg_hr * balance['co2_emitted_kg_per_kg']

    # The only honest bottom line: durable storage minus the emissions it
    # cost to get there. Everything else in the loop is a carbon loan.
    net_removal = sequestered - emitted

    return {
        'biomass_dry_kg_hr': biomass_kg_hr,
        'biochar_kg_hr': biochar_kg_hr,
        'co2_fixed_kg_hr': fixed,
        'co2_sequestered_gross_kg_hr': sequestered_gross,
        'co2_sequestered_kg_hr': sequestered,
        'co2_emitted_kg_hr': emitted,
        #: Positive = genuine net removal. Negative = net addition.
        'net_removal_kg_hr': net_removal,
        'sequestered_over_fixed': (sequestered / fixed if fixed > 0 else 0.0),
        'is_net_removal': net_removal > 0.0,
        'grid_intensity_gCO2e_per_kWh': float(grid_intensity_gCO2e_per_kWh),
        'permanence_fraction': float(permanence_fraction),
        'displacement_note': (
            "Bottled industrial CO2 fed to the reactor is a DISPLACEMENT of "
            "an emission that was already going to happen, not a removal: it "
            "delays that molecule by one biomass cycle. Only the sequestered "
            "column is a removal, and only at the stated permanence."),
    }


# =============================================================================
# Sensitivity of the carbon balance to the lighting chain
# =============================================================================
# REPORTED, NOT APPLIED. Nothing below changes a default. The point is to say
# which combinations of the three lighting parameters would flip the sign, at
# each grid, so that an engineering target can be argued about -- not to pick
# the combination that makes the balance look best.

def _sweep_point(photon_efficacy, yield_on_light, auxiliary_factor):
    """Build a parameter set for the sweep, allowing the unbuildable band.

    LightingParameters refuses anything above the PRACTICAL ceiling, which is
    right for ordinary use but wrong for a sensitivity study: the band from
    4.5 to 5.52 umol/J is physically allowed and merely unbuilt, and a sweep
    that cannot enter it cannot say whether the gap is reachable in
    principle. Points there are returned flagged `buildable: False`.

    Raises for anything above the THERMODYNAMIC ceiling, which no study may
    enter.
    """
    if photon_efficacy > PHOTON_EFFICACY_PHYSICAL_CEILING_UMOL_PER_J:
        raise ValueError(
            f"photon efficacy {photon_efficacy} umol/J exceeds the "
            f"thermodynamic ceiling of "
            f"{PHOTON_EFFICACY_PHYSICAL_CEILING_UMOL_PER_J} umol/J at 660 nm "
            "(wall-plug efficiency 1). No sweep may enter that region.")
    if yield_on_light > YIELD_ON_LIGHT_CEILING_G_PER_MOL:
        raise ValueError(
            f"yield on light {yield_on_light} g/mol exceeds the theoretical "
            f"maximum of {YIELD_ON_LIGHT_CEILING_G_PER_MOL} g/mol.")

    buildable = photon_efficacy <= PHOTON_EFFICACY_CEILING_UMOL_PER_J
    params = LightingParameters.__new__(LightingParameters)
    params.photon_efficacy_umol_per_J = float(photon_efficacy)
    params.yield_on_light_g_per_mol = float(yield_on_light)
    params.auxiliary_load_factor = float(auxiliary_factor)
    return params, buildable


def sensitivity_sweep(photon_efficacies=None, yields_on_light=None,
                      auxiliary_factors=None):
    """Sweep the lighting chain and report where the balance turns negative.

    Args:
        photon_efficacies: umol/J values to try. Default spans the current
            fixture (3.2) to the thermodynamic ceiling (5.52).
        yields_on_light: g/mol values, up to the 1.8 theoretical maximum.
        auxiliary_factors: multiples of the lighting load, 1.0 upwards.

    Returns:
        list of dicts, one per combination, each with the three parameters,
        the specific electricity, whether the point is buildable today, and
        per-grid verdicts. Nothing is applied anywhere.
    """
    if photon_efficacies is None:
        photon_efficacies = [3.2, 3.8, 4.5, 5.52]
    if yields_on_light is None:
        yields_on_light = [1.0, 1.3, 1.8]
    if auxiliary_factors is None:
        auxiliary_factors = [1.0, 1.15, 1.3]

    rows = []
    for efficacy in photon_efficacies:
        for yield_g in yields_on_light:
            for aux in auxiliary_factors:
                params, buildable = _sweep_point(efficacy, yield_g, aux)
                electricity = specific_electricity(params)
                grids = {}
                for name, intensity in GRID_SCENARIOS.items():
                    balance = carbon_balance(intensity, params)
                    grids[name] = {
                        'net_co2_kg_per_kg': balance['net_co2_kg_per_kg'],
                        'is_net_sink': balance['is_net_sink'],
                    }
                rows.append({
                    'photon_efficacy_umol_per_J': efficacy,
                    'yield_on_light_g_per_mol': yield_g,
                    'auxiliary_load_factor': aux,
                    'total_kWh_per_kg': electricity['total_kWh_per_kg'],
                    'break_even_gCO2e_per_kWh':
                        break_even_grid_intensity(params),
                    'buildable_today': buildable,
                    'grids': grids,
                    'sinks_on': [name for name, g in grids.items()
                                 if g['is_net_sink']],
                })
    return rows


def combinations_that_flip(grid_name, rows=None, buildable_only=True):
    """Sweep rows that make the balance negative on `grid_name`.

    Args:
        grid_name: a key of GRID_SCENARIOS.
        rows: output of sensitivity_sweep(); computed if omitted.
        buildable_only: drop points above the practical fixture ceiling.
    """
    if grid_name not in GRID_SCENARIOS:
        raise ValueError(f"grid_name must be one of {sorted(GRID_SCENARIOS)}, "
                         f"got {grid_name!r}")
    rows = sensitivity_sweep() if rows is None else rows
    return [r for r in rows
            if grid_name in r['sinks_on']
            and (r['buildable_today'] or not buildable_only)]


def format_sensitivity_report(indent="  "):
    """Human-readable sweep: what it would take, per grid."""
    rows = sensitivity_sweep()
    drawn = specific_electricity()['total_kWh_per_kg']

    lines = [
        f"{indent}Reported, NOT applied: no default below is changed.",
        f"{indent}Ceilings respected: "
        f"{PHOTON_EFFICACY_PHYSICAL_CEILING_UMOL_PER_J} umol/J at 660 nm "
        f"(thermodynamic),",
        f"{indent}  {PHOTON_EFFICACY_CEILING_UMOL_PER_J} umol/J "
        f"(buildable today), "
        f"{YIELD_ON_LIGHT_CEILING_G_PER_MOL} g/mol on light.",
        "",
    ]
    for name, intensity in GRID_SCENARIOS.items():
        allowed = max_electricity_for_sink(intensity)
        flipping = combinations_that_flip(name, rows)
        total = [r for r in rows if r['buildable_today']]
        lines.append(
            f"{indent}{name} ({intensity:.1f} gCO2e/kWh): allows "
            f"{allowed:.1f} kWh/kg against {drawn:.1f} drawn")
        if allowed < drawn:
            lines.append(
                f"{indent}  -> needs a "
                f"{(1.0 - allowed / drawn) * 100:.0f}% cut in specific "
                f"electricity")
        lines.append(
            f"{indent}  -> {len(flipping)} of {len(total)} buildable "
            f"combinations flip the sign")
        if flipping:
            best = min(flipping, key=lambda r: r['total_kWh_per_kg'])
            cheapest = min(flipping,
                           key=lambda r: (r['photon_efficacy_umol_per_J'],
                                          r['yield_on_light_g_per_mol'],
                                          r['auxiliary_load_factor']))
            lines.append(
                f"{indent}     least demanding: "
                f"{cheapest['photon_efficacy_umol_per_J']} umol/J, "
                f"{cheapest['yield_on_light_g_per_mol']} g/mol, x"
                f"{cheapest['auxiliary_load_factor']} "
                f"({cheapest['total_kWh_per_kg']:.1f} kWh/kg)")
            lines.append(
                f"{indent}     lowest draw:     "
                f"{best['total_kWh_per_kg']:.1f} kWh/kg")
        lines.append("")
    return "\n".join(lines).rstrip()


def format_report(params=None, indent="  "):
    """Human-readable electricity and carbon block."""
    params = params or LightingParameters()
    electricity = specific_electricity(params)
    break_even = break_even_grid_intensity(params)

    lines = [
        f"{indent}Photon efficacy:          "
        f"{params.photon_efficacy_umol_per_J:8.2f} umol/J (fixture)",
        f"{indent}Yield on light:           "
        f"{params.yield_on_light_g_per_mol:8.2f} g/mol PAR photons",
        f"{indent}Auxiliary load factor:    "
        f"{params.auxiliary_load_factor:8.2f} x the lighting load",
        f"{indent}Photons per kg:           "
        f"{electricity['photons_mol_per_kg']:8.0f} mol",
        f"{indent}Electricity, light only:  "
        f"{electricity['light_kWh_per_kg']:8.1f} kWh/kg dry",
        f"{indent}Electricity, total:       "
        f"{electricity['total_kWh_per_kg']:8.1f} kWh/kg dry",
        f"{indent}CO2 fixed:                "
        f"{CO2_FIXED_PER_KG_DRY_BIOMASS:8.2f} kg/kg dry",
        f"{indent}Break-even grid intensity:"
        f"{break_even:8.1f} gCO2e/kWh",
        f"{indent}  (utility PV life-cycle is "
        f"{PV_LIFECYCLE_GCO2E_PER_KWH:.0f} gCO2e/kWh, "
        f"{'BELOW' if PV_LIFECYCLE_GCO2E_PER_KWH < break_even else 'ABOVE'} "
        f"break-even)",
        "",
        f"{indent}{'scenario':<24s} {'gCO2e/kWh':>10s} {'emitted':>9s} "
        f"{'net':>9s} {'ratio':>7s}  verdict",
    ]
    for name, result in scenario_table(params).items():
        verdict = "net SINK" if result['is_net_sink'] else "net SOURCE"
        lines.append(
            f"{indent}{name:<24s} "
            f"{result['grid_intensity_gCO2e_per_kWh']:10.1f} "
            f"{result['co2_emitted_kg_per_kg']:9.2f} "
            f"{result['net_co2_kg_per_kg']:+9.2f} "
            f"{result['emitted_over_fixed']:7.2f}  {verdict}")
    return "\n".join(lines)


def run_simulation():
    """Report the electricity and carbon balance. Returns the net kg/kg on
    the French production grid, which is the project's own siting assumption.
    """
    print("=" * 78)
    print("  SYMBIOTIC FACTORY — LED PHOTOBIOREACTOR ELECTRICITY & CARBON")
    print("  Operational balance per kg of DRY biomass. Signs are kept.")
    print("=" * 78)
    print(format_report())

    french = carbon_balance(GRID_SCENARIOS['FR_RTE_2025_PRODUCTION'])
    print()
    print(f"  On the cleanest grid in Europe bar Norway "
          f"({french['grid_intensity_gCO2e_per_kWh']:.1f} gCO2e/kWh) this "
          f"reactor emits")
    print(f"  {french['co2_emitted_kg_per_kg']:.2f} kg CO2e to fix "
          f"{french['co2_fixed_kg_per_kg']:.2f} kg: a net SOURCE of "
          f"{french['net_co2_kg_per_kg']:+.2f} kg/kg "
          f"({french['emitted_over_fixed']:.2f}x).")
    print(f"  It would need the grid below "
          f"{french['break_even_gCO2e_per_kWh']:.1f} gCO2e/kWh to break even. "
          f"No national grid")
    print("  we are aware of is, and neither is dedicated utility PV at "
          "41 gCO2e/kWh life-cycle.")
    print()
    print(f"  The gap is not a wall, though: on this grid the reactor may "
          f"draw up to")
    print(f"  {french['max_kWh_per_kg_for_sink']:.1f} kWh/kg and still be a "
          f"sink, against the "
          f"{french['total_kWh_per_kg']:.1f} kWh/kg it draws now. That is a")
    print(f"  {(1 - french['max_kWh_per_kg_for_sink']/french['total_kWh_per_kg'])*100:.0f}% "
          f"cut in specific electricity -- a lighting and auxiliary-load "
          f"target, not a")
    print("  cleaner-grid argument. Improving the grid cannot fix this; "
          "improving the")
    print("  reactor can.")
    print()
    print()
    print("  " + "\u2500" * 74)
    print("  SENSITIVITY OF THE SIGN TO THE LIGHTING CHAIN")
    print("  " + "\u2500" * 74)
    print(format_sensitivity_report(indent="  "))
    print()
    print("  This is an OPERATIONAL balance: embodied carbon of the reactor, "
          "the LEDs,")
    print("  the nutrients and the CO2 supply chain are all excluded, and "
          "all of them")
    print("  make it worse. The figure above is a LOWER BOUND on emissions.")
    print("=" * 78)
    return french['net_co2_kg_per_kg']


if __name__ == '__main__':
    run_simulation()
