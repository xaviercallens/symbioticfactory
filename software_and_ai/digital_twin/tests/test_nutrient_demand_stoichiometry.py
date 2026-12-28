"""The Redfield nutrient demand is counted on CARBON, not on CO2 mass.

WHAT THESE TESTS PIN
--------------------
`WATERCycloreactor.compute()` sizes the culture's nitrogen and phosphorus
demand from Redfield's C106 N16 P1. That ratio counts CARBON atoms, so it has
to be applied to the carbon fixed, not to the mass of CO2 that delivered it.
Until this file existed the flowsheet did the latter:

    n_demand = co2_fixed * (14.0 * 16) / (12.0 * 106)
    p_demand = co2_fixed * (31.0 * 1) / (12.0 * 106)

which overstates both demands by M_CO2/M_C = 3.664x.

It was not a cosmetic error. It was the WHOLE of the -2.63% mass residual the
WATER block reported -- the only block in the flowsheet whose balance did not
close -- and the block's own `balance_note` blamed it on N and P being fed as
elements rather than as nitrate and phosphate, which is an effect an order of
magnitude too small to account for it.

There are two independent ways to state this culture's nitrogen content, and
the test below uses the second to check the first:

  * Redfield applied to the fixed carbon;
  * ALGAE_COMPOSITION['N'] = 0.085 applied to the dry biomass.

They agree within 5% once the ratio is applied to carbon, and disagree by
3.8x while it is applied to CO2. That is what makes this a verifiable defect
rather than a choice of convention.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

TWIN_DIR = Path(__file__).resolve().parents[1]


def _load(relative_path, name):
    spec = importlib.util.spec_from_file_location(name, TWIN_DIR / relative_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def flowsheet():
    return _load("00_Orchestrator/idaes_master_flowsheet.py", "fs_nutrient_demand")


@pytest.fixture(scope="module")
def design_point(flowsheet):
    """The flowsheet's own design point, one pass, with the water recycle."""
    sun = flowsheet.SUNEvaporator(membrane_area_m2=2.0, ghi_W_m2=800.0)
    water = flowsheet.WATERCycloreactor(volume_m3=0.1, co2_rate_kg_s=0.005)
    fire = flowsheet.FIREBiorefinery(htl_temp_C=300.0)
    freshwater = sun.compute()
    recycled = 0.0
    for _ in range(25):
        biomass, co2_exhaust, n_demand, p_demand = water.compute(
            freshwater, recycled)
        fire.compute(biomass, co2_exhaust,
                     n_demand_kg_s=n_demand, p_demand_kg_s=p_demand)
        if abs(fire.water_recycled - recycled) < 1e-9:
            break
        recycled = fire.water_recycled
    return {
        'water': water, 'fire': fire,
        'biomass_wet': biomass, 'n_demand': n_demand, 'p_demand': p_demand,
    }


def test_nitrogen_demand_is_per_kg_of_carbon_not_per_kg_of_co2(
        flowsheet, design_point):
    """n_demand = carbon_fixed * 16*14/(106*12), not co2_fixed * the same."""
    water = design_point['water']
    carbon_fixed = water.co2_fixed * (flowsheet.M_C / flowsheet.M_CO2)
    expected = carbon_fixed * (14.0 * 16) / (12.0 * 106)

    assert design_point['n_demand'] == pytest.approx(expected, rel=1e-9)

    # And explicitly NOT the figure the CO2-mass form gives, which is the
    # molar-mass ratio above it. Without this line the test above would still
    # pass if someone reintroduced the error and redefined `expected` with it.
    wrong = water.co2_fixed * (14.0 * 16) / (12.0 * 106)
    assert wrong / expected == pytest.approx(flowsheet.M_CO2 / flowsheet.M_C,
                                             rel=1e-9)
    assert design_point['n_demand'] < wrong


def test_phosphorus_demand_is_per_kg_of_carbon_too(flowsheet, design_point):
    water = design_point['water']
    carbon_fixed = water.co2_fixed * (flowsheet.M_C / flowsheet.M_CO2)
    expected = carbon_fixed * (31.0 * 1) / (12.0 * 106)
    assert design_point['p_demand'] == pytest.approx(expected, rel=1e-9)


def test_redfield_demand_agrees_with_the_biomass_composition(
        flowsheet, design_point):
    """The cross-check: two independent statements of the same stoichiometry.

    Redfield applied to the fixed carbon, against ALGAE_COMPOSITION's own
    nitrogen and phosphorus mass fractions applied to the dry biomass. They
    are not the same calculation and they are not derived from one another,
    so their agreement is evidence and not a tautology. 5% is the slack
    between Redfield's N:C (0.1761 by mass) and the composition's implied
    0.085/0.505 = 0.1683.
    """
    water = design_point['water']
    dry = design_point['biomass_wet'] * (
        1.0 - flowsheet.ALGAE_COMPOSITION['moisture'])

    n_in_biomass = dry * flowsheet.ALGAE_COMPOSITION['N']
    p_in_biomass = dry * flowsheet.ALGAE_COMPOSITION['P']

    assert design_point['n_demand'] == pytest.approx(n_in_biomass, rel=0.05)
    assert design_point['p_demand'] == pytest.approx(p_in_biomass, rel=0.06)


def test_the_water_block_mass_balance_now_closes(design_point):
    """The residual the correction was for: -2.63% before, under 1% after.

    The flowsheet's own verdict threshold is 1% (`abs(residual) < 0.01` in
    run_master_flowsheet), and the WATER block was the only one of four that
    failed it.
    """
    water = design_point['water']
    mass_in = sum(water.mass_in.values())
    mass_out = sum(water.mass_out.values())
    residual = (mass_out - mass_in) / max(mass_in, mass_out, 1e-12)

    assert abs(residual) < 0.01, (
        f"WATER block residual {residual*100:+.3f}% exceeds the flowsheet's "
        f"own 1% tolerance")


def test_the_struvite_and_magnesium_sizing_follows_the_corrected_demand(
        flowsheet, design_point):
    """The downstream consumables the overstated demand also inflated.

    `struvite_kg_s` and `magnesium_demand_kg_s` are shares of the phosphorus
    demand, so they carried the same 3.664x. The closure PERCENTAGES did not,
    being ratios of demand to demand -- which is why the error survived every
    report that only printed closures.
    """
    fire = design_point['fire']
    nutrients = _load("02_WATER_Simulations/nutrient_recovery.py",
                      "nutrients_for_demand_test")

    p_recycled = design_point['p_demand'] * fire.p_closure
    assert fire.struvite_kg_s == pytest.approx(
        p_recycled * nutrients.struvite_mass_per_kg_phosphorus(), rel=1e-9)
    assert fire.magnesium_demand_kg_s == pytest.approx(
        p_recycled * nutrients.magnesium_per_kg_phosphorus(), rel=1e-9)


def test_the_closures_are_shares_of_demand_and_did_not_move(design_point):
    """Guard against reading this correction as a change in recycling.

    Nothing about what the plant recovers changed: the as-built closure is
    still the direct-recycle figure, and scaling the demand scales the
    recovered mass with it.
    """
    fire = design_point['fire']
    nutrients = _load("02_WATER_Simulations/nutrient_recovery.py",
                      "nutrients_for_closure_test")
    n_built, p_built = nutrients.as_built_closures(fire.aqueous_dilution_fold)
    assert fire.n_closure == pytest.approx(n_built)
    assert fire.p_closure == pytest.approx(p_built)
