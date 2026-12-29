"""
Symbiotic Factory — Stage 1 end to end, and stage 0's state and integrator
=========================================================================
License: GNU GPLv3

Covers:

  * the state vector: one ordering, round-tripped, with pH deliberately
    absent and bare floats refused;
  * the integrator: stiff methods only, explicit tolerances, and a failed
    integration raising rather than returning a short trajectory;
  * the 1000 L vessel calculation this change commits as an output;
  * the bridge to 00_Orchestrator/energy_carbon.py, whose sign stage 1 can
    only make worse;
  * gas transfer, in units that cannot be confused;
  * the stoichiometry, including the carbon fraction this twin disagrees
    with itself about.

Run: pytest software_and_ai/digital_twin/tests
"""

import math

import pytest

from twin import (balances, carbonate, energy_link, gas_transfer, geometry,
                  integrate, kinetics, organism as organism_module,
                  radiative, stage1, stoichiometry)
from twin import units as u
from twin.state import FIELD_ORDER, ReactorConditions, ReactorState

PASCAL = u.JOULE / u.M3


@pytest.fixture(scope="module")
def organism():
    return organism_module.arthrospira_platensis()


@pytest.fixture(scope="module")
def vessel():
    return geometry.cylinder_radial(0.7028 * u.M, 1000.0 * u.LITRE)


def a_state():
    alkalinity = carbonate.zarrouk_alkalinity()
    return ReactorState(
        biomass=0.2 * u.G_PER_L,
        dissolved_inorganic_carbon=0.9 * alkalinity,
        dissolved_nitrogen=30.0 * u.MOL_PER_M3,
        dissolved_phosphorus=2.0 * u.MOL_PER_M3,
        dissolved_oxygen=0.25 * u.MOL_PER_M3,
        temperature=309.15 * u.KELVIN)


# =============================================================================
# The state vector
# =============================================================================

def test_ph_is_not_a_state_variable():
    """It has no conservation law; it is derived from DIC and alkalinity."""
    assert 'ph' not in FIELD_ORDER
    assert 'pH' not in FIELD_ORDER
    #: Not a substring test: 'ph' is inside 'dissolved_phosphorus'.
    assert not any(name.split('_')[-1] in ('ph', 'pH') for name in FIELD_ORDER)
    #: Alkalinity is not a state either, but for the opposite reason: over a
    #: photoautotrophic batch it is constant, so it belongs to the conditions.
    assert 'alkalinity' not in FIELD_ORDER
    assert 'alkalinity' in ReactorConditions.__dataclass_fields__


def test_the_state_has_the_six_components_and_keeps_their_order():
    assert FIELD_ORDER == (
        'biomass', 'dissolved_inorganic_carbon', 'dissolved_nitrogen',
        'dissolved_phosphorus', 'dissolved_oxygen', 'temperature')
    state = a_state()
    assert len(state.as_array()) == 6
    assert ReactorState.from_array(state.as_array()) == state


def test_the_state_refuses_bare_numbers_and_wrong_dimensions():
    with pytest.raises(u.DimensionalityError):
        ReactorState(0.2, 180.0 * u.MOL_PER_M3, 30.0 * u.MOL_PER_M3,
                     2.0 * u.MOL_PER_M3, 0.25 * u.MOL_PER_M3,
                     309.15 * u.KELVIN)
    with pytest.raises(u.DimensionalityError):
        #: biomass given as a molar concentration
        ReactorState(0.2 * u.MOL_PER_M3, 180.0 * u.MOL_PER_M3,
                     30.0 * u.MOL_PER_M3, 2.0 * u.MOL_PER_M3,
                     0.25 * u.MOL_PER_M3, 309.15 * u.KELVIN)


def test_negative_concentrations_and_temperatures_are_refused():
    with pytest.raises(ValueError, match='cannot be negative'):
        a_state().replace(biomass=-0.1 * u.KG_PER_M3)
    with pytest.raises(ValueError, match='positive in kelvin'):
        a_state().replace(temperature=-1.0 * u.KELVIN)


def test_temperature_in_celsius_is_available_without_a_second_field():
    assert a_state().temperature_C() == pytest.approx(36.0, abs=1e-9)


# =============================================================================
# The integrator
# =============================================================================

def test_only_stiff_methods_are_accepted(organism, vessel):
    conditions = ReactorConditions(
        carbonate.zarrouk_alkalinity(), 200.0 * u.UMOL_PER_M2_PER_S,
        2000.0 * PASCAL, gas_transfer.P_O2_AIR_PA * PASCAL,
        gas_transfer.DEFAULT_KLA)

    def derivative(_t, state):
        return balances.closed_batch_derivative(
            state, conditions, organism, vessel, sparging=False)

    with pytest.raises(ValueError, match='stability-limited'):
        integrate.integrate(derivative, a_state(), 1.0 * u.DAY,
                            method='RK45')
    for method in integrate.STIFF_METHODS:
        trajectory = integrate.integrate(derivative, a_state(), 1.0 * u.DAY,
                                         method=method)
        assert trajectory.method == method


def test_the_two_stiff_methods_agree_on_the_same_trajectory(organism, vessel):
    """BDF and Radau are independent implementations; they must concur."""
    conditions = ReactorConditions(
        carbonate.zarrouk_alkalinity(), 200.0 * u.UMOL_PER_M2_PER_S,
        2000.0 * PASCAL, gas_transfer.P_O2_AIR_PA * PASCAL,
        gas_transfer.DEFAULT_KLA)

    def derivative(_t, state):
        return balances.closed_batch_derivative(
            state, conditions, organism, vessel, sparging=False)

    bdf = integrate.integrate(derivative, a_state(), 5.0 * u.DAY,
                              method='BDF')
    radau = integrate.integrate(derivative, a_state(), 5.0 * u.DAY,
                                method='Radau')
    assert bdf.final.biomass.to(u.G_PER_L) == pytest.approx(
        radau.final.biomass.to(u.G_PER_L), rel=1e-6)


def test_the_tolerances_are_explicit_and_per_component():
    """A single scalar atol means something different for each component."""
    assert set(integrate.DEFAULT_ATOL) == set(FIELD_ORDER)
    assert integrate.DEFAULT_RTOL <= 1e-8
    #: DIC works at ~200 mol/m3 and biomass at ~1 kg/m3; their tolerances
    #: must differ, or one of them is wrong.
    assert (integrate.DEFAULT_ATOL['dissolved_inorganic_carbon']
            != integrate.DEFAULT_ATOL['biomass'])


def test_a_missing_component_tolerance_is_refused(organism, vessel):
    conditions = ReactorConditions(
        carbonate.zarrouk_alkalinity(), 200.0 * u.UMOL_PER_M2_PER_S,
        2000.0 * PASCAL, gas_transfer.P_O2_AIR_PA * PASCAL,
        gas_transfer.DEFAULT_KLA)

    def derivative(_t, state):
        return balances.closed_batch_derivative(
            state, conditions, organism, vessel, sparging=False)

    with pytest.raises(ValueError, match='every state component'):
        integrate.integrate(derivative, a_state(), 1.0 * u.DAY,
                            atol={'biomass': 1e-11})


def test_a_dimension_error_in_the_right_hand_side_surfaces(organism, vessel):
    """A wrong unit inside the derivative is caught on the first evaluation."""
    def bad_derivative(_t, _state):
        return (1.0 * u.KG_PER_M3_PER_S, 1.0 * u.MOL_PER_M3, 0.0 * u.PER_S,
                0.0 * u.PER_S, 0.0 * u.PER_S, 0.0 * (u.KELVIN / u.S))

    with pytest.raises(u.DimensionalityError):
        integrate.integrate(bad_derivative, a_state(), 1.0 * u.DAY)


# =============================================================================
# Gas transfer
# =============================================================================

def test_kla_must_carry_its_unit():
    """115 cannot be passed as a bare number, which is the whole point."""
    saturation = 20.0 * u.MOL_PER_M3
    concentration = 5.0 * u.MOL_PER_M3
    with pytest.raises(AttributeError):
        gas_transfer.transfer_rate(115.0, saturation, concentration)
    with pytest.raises(u.DimensionalityError):
        gas_transfer.transfer_rate(115.0 * u.PER_M, saturation, concentration)


def test_a_per_hour_figure_entered_as_per_second_is_rejected():
    """115 /s is 2800x the design cap and must not be silently accepted."""
    with pytest.raises(ValueError, match='design cap'):
        gas_transfer.transfer_rate(115.0 * u.PER_S, 20.0 * u.MOL_PER_M3,
                                   5.0 * u.MOL_PER_M3)
    #: The same figure in its correct unit is fine.
    rate = gas_transfer.transfer_rate(115.0 * u.PER_HOUR, 20.0 * u.MOL_PER_M3,
                                      5.0 * u.MOL_PER_M3)
    assert rate.to(u.MOL_PER_M3 / u.S) > 0.0


def test_the_default_kla_is_the_design_point_in_both_units():
    assert gas_transfer.DEFAULT_KLA.to(u.PER_S) == pytest.approx(0.032)
    assert gas_transfer.DEFAULT_KLA.to(u.PER_HOUR) == pytest.approx(115.2)
    assert gas_transfer.DEFAULT_KLA < gas_transfer.KLA_DESIGN_CAP


def test_henry_solubility_falls_with_temperature():
    cold = gas_transfer.co2_saturation(1e5 * PASCAL, 288.15 * u.KELVIN)
    hot = gas_transfer.co2_saturation(1e5 * PASCAL, 318.15 * u.KELVIN)
    assert cold > hot
    #: CO2 is about 25x more soluble than O2 at the same partial pressure.
    co2 = gas_transfer.co2_saturation(1e5 * PASCAL, 298.15 * u.KELVIN)
    o2 = gas_transfer.o2_saturation(1e5 * PASCAL, 298.15 * u.KELVIN)
    assert co2.to(u.MOL_PER_M3) / o2.to(u.MOL_PER_M3) == pytest.approx(
        25.4, rel=0.01)


def test_a_demand_at_or_above_saturation_cannot_be_met_by_any_kla():
    with pytest.raises(ValueError, match='no kLa'):
        gas_transfer.kla_required_for_demand(
            1.0 * (u.MOL_PER_M3 / u.S), 5.0 * u.MOL_PER_M3,
            5.0 * u.MOL_PER_M3)


# =============================================================================
# Stoichiometry
# =============================================================================

def test_the_elemental_formula_gives_the_carbon_fraction_it_claims():
    formula = stoichiometry.ARTHROSPIRA_PLATENSIS
    assert formula.c_molar_mass_g_per_cmol == pytest.approx(24.961, abs=0.01)
    assert formula.carbon_mass_fraction == pytest.approx(0.48119, abs=1e-4)
    assert formula.co2_fixed_kg_per_kg() == pytest.approx(1.7631, abs=1e-3)


def test_the_disagreement_with_the_rest_of_the_twin_is_pinned():
    """0.505, and so 1.8504, is used by three other modules; this is the gap.

    Not a failure: a recorded disagreement, so that closing it is a visible
    decision rather than a drift.
    """
    formula = stoichiometry.ARTHROSPIRA_PLATENSIS
    gap = (formula.co2_fixed_kg_per_kg()
           / stoichiometry.LEGACY_CO2_FIXED_KG_PER_KG - 1.0)
    assert gap == pytest.approx(-0.0472, abs=0.002), (
        "the published formula for A. platensis gives 3.66% less CO2 fixed "
        "per kg than the generic 0.505 carbon fraction that energy_carbon.py, "
        "chlorella_flux.py and idaes_master_flowsheet.py assert. If that gap "
        "has changed, one of the four was edited.")
    #: And the legacy figure really is what energy_carbon.py holds.
    energy_carbon = energy_link.load_energy_carbon()
    assert energy_carbon.CO2_FIXED_PER_KG_DRY_BIOMASS == pytest.approx(
        stoichiometry.LEGACY_CO2_FIXED_KG_PER_KG)


def test_the_balances_convert_through_the_formula_and_nothing_else(organism):
    formula = organism.formula
    #: mol C per kg, times the C-molar mass in kg, is 1 kg.
    assert (formula.carbon_per_mass.to(u.MOL / u.KG)
            * formula.c_molar_mass_g_per_cmol * 1e-3) == pytest.approx(1.0)
    #: N and P follow the formula's subscripts exactly.
    assert (formula.nitrogen_per_mass.to(u.MOL / u.KG)
            / formula.carbon_per_mass.to(u.MOL / u.KG)) == pytest.approx(
                formula.n)


# =============================================================================
# The 1000 L vessel: the committed output
# =============================================================================

def test_the_1000_litre_vessel_has_the_a_light_its_diameter_implies(vessel):
    assert vessel.specific_illuminated_area.to(u.PER_M) == pytest.approx(
        4.0 / 0.7028, rel=1e-12)
    assert vessel.specific_illuminated_area.to(u.PER_M) == pytest.approx(
        5.6915, abs=1e-3)


@pytest.mark.parametrize('pfd,expected_g_per_L_per_day', [
    (200.0, 0.0726),
    (500.0, 0.1166),
    (2000.0, 0.1951),
])
def test_the_1000_litre_vessel_productivity(organism, vessel, pfd,
                                            expected_g_per_L_per_day):
    """The committed numbers. Light-limited ceiling, nothing else limiting."""
    productivity = kinetics.maximum_volumetric_productivity(
        organism, vessel, pfd * u.UMOL_PER_M2_PER_S)
    assert productivity.to(u.G_PER_L_PER_DAY) == pytest.approx(
        expected_g_per_L_per_day, abs=5e-5)


@pytest.mark.parametrize('pfd,expected_a_light', [
    (500.0, 34.2),
    (2000.0, 20.4),
])
def test_the_a_light_the_twins_own_claim_would_need(organism, pfd,
                                                    expected_a_light):
    """0.70 g/L/day needs 20-34 m-1, against the vessel's 5.69."""
    required = kinetics.required_specific_illuminated_area(
        organism, 0.70 * u.G_PER_L_PER_DAY, pfd * u.UMOL_PER_M2_PER_S)
    assert required.to(u.PER_M) == pytest.approx(expected_a_light, abs=0.1)


def test_the_required_a_light_inverts_the_productivity_exactly(organism):
    """The inversion is not a fit; it must round-trip to machine precision."""
    target = 0.70 * u.G_PER_L_PER_DAY
    for pfd in (200.0, 500.0, 2000.0):
        q = pfd * u.UMOL_PER_M2_PER_S
        required = kinetics.required_specific_illuminated_area(
            organism, target, q)
        recovered = kinetics.maximum_volumetric_productivity(
            organism, geometry.measured(required, 1000.0 * u.LITRE), q)
        assert recovered.to(u.G_PER_L_PER_DAY) == pytest.approx(
            target.to(u.G_PER_L_PER_DAY), rel=1e-12)


def test_the_90mm_tube_and_the_703mm_vessel_differ_by_the_ratio_of_diameters(
        organism):
    """7.8x, from geometry alone, with the same organism and the same light."""
    tube = geometry.cylinder_radial(0.090 * u.M, 1000.0 * u.LITRE)
    vessel = geometry.cylinder_radial(0.7028 * u.M, 1000.0 * u.LITRE)
    q = 500.0 * u.UMOL_PER_M2_PER_S
    ratio = (kinetics.maximum_volumetric_productivity(organism, tube, q)
             / kinetics.maximum_volumetric_productivity(organism, vessel, q)
             ).to(u.DIMENSIONLESS)
    assert ratio == pytest.approx(0.7028 / 0.090, rel=1e-12)
    assert ratio == pytest.approx(7.81, abs=0.01)


def test_the_yield_on_photons_does_not_depend_on_geometry(organism):
    """a_light cancels. Geometry sets how much, flux sets how efficiently."""
    q = 500.0 * u.UMOL_PER_M2_PER_S
    yields = [
        kinetics.biomass_yield_on_photons(
            organism, geometry.measured(a * u.PER_M, 1.0 * u.M3), q
        ).to(u.G_PER_MOL)
        for a in (5.69, 12.5, 25.0, 44.4)]
    assert all(y == pytest.approx(yields[0], rel=1e-14) for y in yields)
    assert yields[0] == pytest.approx(0.474, abs=1e-3)


# =============================================================================
# The bridge to the carbon balance
# =============================================================================

def test_the_derived_yield_is_below_the_assumed_one_above_100_umol(organism,
                                                                   vessel):
    assumed = energy_link.load_energy_carbon(
        ).LightingParameters().yield_on_light_g_per_mol
    assert assumed == pytest.approx(1.0)
    for pfd in (200.0, 500.0, 2000.0):
        derived = kinetics.biomass_yield_on_photons(
            organism, vessel, pfd * u.UMOL_PER_M2_PER_S).to(u.G_PER_MOL)
        assert derived < assumed, (
            f"at {pfd} umol/m2/s the derived yield is {derived:.3f} g/mol; "
            "it must be below the 1.0 g/mol energy_carbon.py assumes, or "
            "stage 1 would be improving the carbon balance")


def test_stage1_cannot_turn_the_emitter_into_a_sink(organism, vessel):
    """The guard, on the grid the flowsheet declares it is sited on."""
    for pfd in (200.0, 500.0, 2000.0):
        comparison = energy_link.assert_sign_is_not_improved(
            organism, vessel, pfd * u.UMOL_PER_M2_PER_S,
            stage1.FLOWSHEET_GRID_INTENSITY_GCO2E_PER_KWH)
        assert comparison['extra_kWh_per_kg'] > 0.0
        assert comparison['extra_co2_kg_per_kg'] > 0.0
        assert not comparison['derived']['is_net_sink']
        assert not comparison['assumed']['is_net_sink']


def test_the_grid_intensity_stays_an_input(organism, vessel):
    """No default, and a different grid gives a different answer."""
    import inspect
    signature = inspect.signature(energy_link.carbon_balance_from_stage1)
    parameter = signature.parameters['grid_intensity_gCO2e_per_kWh']
    assert parameter.default is inspect.Parameter.empty, (
        "the grid carbon intensity must have no default; energy_carbon.py is "
        "explicit that there is no defensible one")
    clean = energy_link.carbon_balance_from_stage1(
        organism, vessel, 200.0 * u.UMOL_PER_M2_PER_S, 1.0)
    dirty = energy_link.carbon_balance_from_stage1(
        organism, vessel, 200.0 * u.UMOL_PER_M2_PER_S, 400.0)
    assert clean['net_co2_kg_per_kg'] < dirty['net_co2_kg_per_kg']


def test_the_balance_reports_which_yield_it_used(organism, vessel):
    balance = energy_link.carbon_balance_from_stage1(
        organism, vessel, 500.0 * u.UMOL_PER_M2_PER_S, 19.6)
    assert balance['yield_on_light_g_per_mol'] == pytest.approx(0.474,
                                                                abs=1e-3)
    assert balance['assumed_yield_on_light_g_per_mol'] == pytest.approx(1.0)
    assert balance['incident_pfd_umol_per_m2_per_s'] == pytest.approx(500.0)


# =============================================================================
# The report runs
# =============================================================================

def test_the_stage1_report_runs_and_states_its_own_limits():
    text = stage1.format_report()
    assert 'Cornet' in text
    assert 'Free parameters              NONE' in text
    assert 'WHAT STAGE 1 DOES NOT MODEL' in text
    #: The committed figures appear in it.
    assert '0.0726' in text
    assert '0.1951' in text
    #: And it says the carbon balance is not a sink.
    assert 'NO' in text


def test_the_validation_summary_counts_what_it_says_it_counts():
    summary = stage1.validate_against_cornet()
    assert summary['n_points'] == 31
    assert summary['n_beyond_published_envelope'] == 10
    assert summary['max_abs_deviation_vs_experiment_pct'] == pytest.approx(
        30.4, abs=0.2)
    assert summary['max_abs_deviation_vs_theory_pct'] == pytest.approx(
        15.9, abs=0.2)


def test_light_limitation_is_checked_rather_than_assumed(organism):
    """Eq. (22) is a maximum; it holds only where the reactor is light-limited."""
    path_length = 0.08 * u.M
    incident = 200.0 * u.UMOL_PER_M2_PER_S
    #: A dense culture absorbs everything.
    assert radiative.is_light_limited(
        incident, path_length, 5.0 * u.G_PER_L,
        organism.absorption_coefficient, organism.linear_scattering_modulus)
    #: A nearly sterile one does not.
    assert not radiative.is_light_limited(
        incident, path_length, 0.01 * u.G_PER_L,
        organism.absorption_coefficient, organism.linear_scattering_modulus)
