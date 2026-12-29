"""
Symbiotic Factory — electricity and carbon balance tests
========================================================
License: GNU GPLv3

Pins the LED photobioreactor's energy and carbon module:

  * the three named grid scenarios give the expected SIGN, and all three are
    net sources at the current design point;
  * the break-even grid intensity is consistent with the balance crossing
    zero, checked by evaluating the balance exactly at it;
  * the specific electricity stays within 10% of the 102.71 kWh/kg published
    for a light-guiding PBR LCA;
  * the physical ceilings are enforced: photon efficacy above 4.5 umol/J or
    yield on light above 1.8 g/mol is rejected, not reported;
  * carbon FIXED and carbon SEQUESTERED are reported as separate currencies
    and the flowsheet does not sum them.

Several assertions below pin a design point that is BAD on purpose. When the
physics changes they are expected to fail -- update them together with the
model, and never by relaxing a gate or a ceiling.

Run: pytest software_and_ai/digital_twin/tests
"""

import importlib.util
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

TWIN_DIR = Path(__file__).resolve().parents[1]


def _load(relative_path, name):
    spec = importlib.util.spec_from_file_location(name, TWIN_DIR / relative_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def carbon():
    return _load("00_Orchestrator/energy_carbon.py", "sf_energy_carbon")


@pytest.fixture(scope="module")
def flowsheet():
    return _load("00_Orchestrator/idaes_master_flowsheet.py", "sf_flowsheet_ec")


@pytest.fixture(scope="module")
def gates():
    return _load("check_gates.py", "sf_check_gates_ec")


# ---------------------------------------------------------------------------
# Specific electricity
# ---------------------------------------------------------------------------
#: Energy, environmental and techno-economic assessment of a renewable
#: energy-driven light-guiding microalgae cultivation system (ScienceDirect
#: S2211926426001463, 2026): 102.71 kWh of electricity per kg of microalgae
#: for the 1 m3 unit. The single most directly comparable published figure.
PUBLISHED_PBR_LCA_KWH_PER_KG = 102.71


def test_light_only_electricity_matches_the_photon_arithmetic(carbon):
    """3.2 umol/J and 1.0 g/mol must give ~87 kWh/kg for light alone."""
    result = carbon.specific_electricity()
    assert result['photons_mol_per_kg'] == pytest.approx(1000.0)
    assert result['light_kWh_per_kg'] == pytest.approx(86.8, abs=0.5)


def test_total_electricity_is_in_the_published_band(carbon):
    """Light plus auxiliaries lands in the 100-140 kWh/kg band."""
    total = carbon.specific_electricity()['total_kWh_per_kg']
    assert 100.0 <= total <= 140.0


def test_specific_electricity_within_10pc_of_the_published_lca(carbon):
    """The defaults must stay within 10% of the 102.71 kWh/kg anchor.

    The margin is thin on purpose: the defaults give 112.8 kWh/kg, i.e. 9.9%
    above the anchor. Any further optimism in the defaults breaks this test,
    which is the point of having it.
    """
    total = carbon.specific_electricity()['total_kWh_per_kg']
    deviation = abs(total - PUBLISHED_PBR_LCA_KWH_PER_KG) \
        / PUBLISHED_PBR_LCA_KWH_PER_KG
    assert deviation <= 0.10, (
        f"{total:.2f} kWh/kg deviates {deviation*100:.1f}% from the published "
        f"{PUBLISHED_PBR_LCA_KWH_PER_KG} kWh/kg")


def test_auxiliaries_are_thirty_percent_of_the_lighting_load(carbon):
    result = carbon.specific_electricity()
    assert result['auxiliary_kWh_per_kg'] == pytest.approx(
        0.3 * result['light_kWh_per_kg'], rel=1e-9)
    assert result['total_kWh_per_kg'] == pytest.approx(
        result['light_kWh_per_kg'] + result['auxiliary_kWh_per_kg'], rel=1e-12)


def test_electricity_scales_inversely_with_both_parameters(carbon):
    """Halving either efficacy or yield must double the electricity.

    This is what separating the two parameters buys: each one has its own
    lever arm, and a lumped "efficiency" would hide which to improve.
    """
    base = carbon.specific_electricity()['total_kWh_per_kg']

    half_efficacy = carbon.specific_electricity(carbon.LightingParameters(
        photon_efficacy_umol_per_J=1.6))
    assert half_efficacy['total_kWh_per_kg'] == pytest.approx(2.0 * base,
                                                              rel=1e-12)

    half_yield = carbon.specific_electricity(carbon.LightingParameters(
        yield_on_light_g_per_mol=0.5))
    assert half_yield['total_kWh_per_kg'] == pytest.approx(2.0 * base,
                                                           rel=1e-12)


# ---------------------------------------------------------------------------
# Grid scenarios: the three signs
# ---------------------------------------------------------------------------
def test_the_three_named_scenarios_are_the_sourced_ones(carbon):
    assert carbon.GRID_SCENARIOS == {
        'FR_RTE_2025_PRODUCTION': 19.6,
        'FR_RTE_2025_LIFECYCLE': 29.0,
        'EU_EMBER_2025': 210.0,
    }


def test_every_named_scenario_is_a_net_source(carbon):
    """All three grids leave the reactor a net emitter, with the sign kept."""
    table = carbon.scenario_table()
    assert set(table) == set(carbon.GRID_SCENARIOS)
    for name, result in table.items():
        assert result['net_co2_kg_per_kg'] > 0.0, f"{name} came out a sink"
        assert result['is_net_sink'] is False
        assert result['emitted_over_fixed'] > 1.0


def test_french_production_grid_emits_1_1_to_1_5_times_what_it_fixes(carbon):
    result = carbon.carbon_balance(
        carbon.GRID_SCENARIOS['FR_RTE_2025_PRODUCTION'])
    assert result['co2_fixed_kg_per_kg'] == pytest.approx(1.83)
    assert 2.0 <= result['co2_emitted_kg_per_kg'] <= 2.7
    assert 1.1 <= result['emitted_over_fixed'] <= 1.5


def test_european_average_emits_18_to_25_kg_per_kg(carbon):
    result = carbon.carbon_balance(carbon.GRID_SCENARIOS['EU_EMBER_2025'])
    assert 18.0 <= result['co2_emitted_kg_per_kg'] <= 25.0


def test_a_clean_enough_grid_does_flip_the_sign(carbon):
    """The gate is reachable in principle: the model is not rigged to fail."""
    result = carbon.carbon_balance(5.0)
    assert result['net_co2_kg_per_kg'] < 0.0
    assert result['is_net_sink'] is True


def test_emissions_are_linear_in_grid_intensity(carbon):
    one = carbon.carbon_balance(20.0)['co2_emitted_kg_per_kg']
    two = carbon.carbon_balance(40.0)['co2_emitted_kg_per_kg']
    assert two == pytest.approx(2.0 * one, rel=1e-12)


def test_zero_carbon_grid_fixes_exactly_the_stoichiometric_amount(carbon):
    result = carbon.carbon_balance(0.0)
    assert result['co2_emitted_kg_per_kg'] == pytest.approx(0.0)
    assert result['net_co2_kg_per_kg'] == pytest.approx(-1.83)


def test_negative_grid_intensity_is_rejected(carbon):
    with pytest.raises(ValueError, match="cannot be negative"):
        carbon.carbon_balance(-1.0)


# ---------------------------------------------------------------------------
# Break-even: must agree with the balance crossing zero
# ---------------------------------------------------------------------------
def test_break_even_is_where_the_balance_crosses_zero(carbon):
    break_even = carbon.break_even_grid_intensity()
    at = carbon.carbon_balance(break_even)
    assert at['net_co2_kg_per_kg'] == pytest.approx(0.0, abs=1e-9)

    just_below = carbon.carbon_balance(break_even * 0.99)
    just_above = carbon.carbon_balance(break_even * 1.01)
    assert just_below['net_co2_kg_per_kg'] < 0.0
    assert just_above['net_co2_kg_per_kg'] > 0.0


def test_break_even_is_around_the_published_figure(carbon):
    """~18 gCO2e/kWh at ~100 kWh/kg; 16.2 at this module's 112.8 kWh/kg."""
    assert carbon.break_even_grid_intensity() == pytest.approx(16.2, abs=0.2)
    at_100 = carbon.break_even_grid_intensity(carbon.LightingParameters(
        auxiliary_load_factor=1.152))
    assert at_100 == pytest.approx(18.0, abs=0.5)


def test_no_real_grid_and_no_dedicated_pv_reaches_break_even(carbon):
    """The headline conclusion, pinned: PV life-cycle is above break-even."""
    break_even = carbon.break_even_grid_intensity()
    assert carbon.PV_LIFECYCLE_GCO2E_PER_KWH > break_even
    assert min(carbon.GRID_SCENARIOS.values()) > break_even
    assert carbon.carbon_balance(
        carbon.PV_LIFECYCLE_GCO2E_PER_KWH)['is_net_sink'] is False


def test_break_even_is_reported_alongside_every_balance(carbon):
    result = carbon.carbon_balance(19.6)
    assert result['break_even_gCO2e_per_kWh'] == pytest.approx(
        carbon.break_even_grid_intensity())


# ---------------------------------------------------------------------------
# Physical ceilings: these are errors, not optimistic assumptions
# ---------------------------------------------------------------------------
def test_photon_efficacy_above_the_ceiling_is_rejected(carbon):
    assert carbon.PHOTON_EFFICACY_CEILING_UMOL_PER_J == 4.5
    carbon.LightingParameters(photon_efficacy_umol_per_J=4.5)   # at the limit
    with pytest.raises(ValueError, match="exceeds the ceiling"):
        carbon.LightingParameters(photon_efficacy_umol_per_J=4.51)
    with pytest.raises(ValueError, match="exceeds the ceiling"):
        carbon.LightingParameters(photon_efficacy_umol_per_J=10.0)


def test_yield_on_light_above_the_theoretical_maximum_is_rejected(carbon):
    assert carbon.YIELD_ON_LIGHT_CEILING_G_PER_MOL == 1.8
    carbon.LightingParameters(yield_on_light_g_per_mol=1.8)     # at the limit
    with pytest.raises(ValueError, match="theoretical maximum"):
        carbon.LightingParameters(yield_on_light_g_per_mol=1.81)
    with pytest.raises(ValueError, match="theoretical maximum"):
        carbon.LightingParameters(yield_on_light_g_per_mol=3.0)


def test_nonphysical_parameters_are_rejected(carbon):
    with pytest.raises(ValueError, match="must be positive"):
        carbon.LightingParameters(photon_efficacy_umol_per_J=0.0)
    with pytest.raises(ValueError, match="must be positive"):
        carbon.LightingParameters(yield_on_light_g_per_mol=-1.0)
    with pytest.raises(ValueError, match="cannot be below 1.0"):
        carbon.LightingParameters(auxiliary_load_factor=0.5)


def test_at_both_ceilings_the_french_grid_does_become_a_sink(carbon):
    """The sign is NOT unconditional, and the module must not pretend it is.

    At 4.5 umol/J, 1.8 g/mol and lighting only -- the most generous
    physically admissible reactor -- specific electricity falls to
    34.3 kWh/kg and break-even rises to 53.3 gCO2e/kWh, above both the French
    grid and dedicated PV. So the net-source verdict at the defaults is a
    statement about today's hardware, not a thermodynamic impossibility. It
    is still a heavy source on the EU average.
    """
    best = carbon.LightingParameters(
        photon_efficacy_umol_per_J=carbon.PHOTON_EFFICACY_CEILING_UMOL_PER_J,
        yield_on_light_g_per_mol=carbon.YIELD_ON_LIGHT_CEILING_G_PER_MOL,
        auxiliary_load_factor=1.0)
    result = carbon.carbon_balance(
        carbon.GRID_SCENARIOS['FR_RTE_2025_PRODUCTION'], best)
    assert result['total_kWh_per_kg'] == pytest.approx(34.3, abs=0.5)
    assert result['break_even_gCO2e_per_kWh'] == pytest.approx(53.3, abs=1.0)
    assert result['is_net_sink'] is True
    assert carbon.carbon_balance(
        carbon.PV_LIFECYCLE_GCO2E_PER_KWH, best)['is_net_sink'] is True
    # But not on the European average, even at the ceilings.
    assert carbon.carbon_balance(
        carbon.GRID_SCENARIOS['EU_EMBER_2025'], best)['is_net_sink'] is False


def test_the_gap_to_a_sink_is_an_electricity_target_not_a_grid_argument(
        carbon):
    """How far the default reactor is from flipping, on the French grid.

    93.4 kWh/kg is allowed; 112.8 is drawn. A 17% cut closes it. This is the
    actionable version of the verdict and the reason the two levers are kept
    separate in LightingParameters.
    """
    grid = carbon.GRID_SCENARIOS['FR_RTE_2025_PRODUCTION']
    allowed = carbon.max_electricity_for_sink(grid)
    drawn = carbon.specific_electricity()['total_kWh_per_kg']
    assert allowed == pytest.approx(93.4, abs=0.5)
    assert drawn > allowed
    assert 0.10 <= (1.0 - allowed / drawn) <= 0.25

    # It is the exact inverse of break_even_grid_intensity.
    at_allowed = carbon.LightingParameters(
        auxiliary_load_factor=1.3 * allowed / drawn)
    assert carbon.break_even_grid_intensity(at_allowed) == pytest.approx(
        grid, rel=1e-9)
    assert carbon.carbon_balance(grid)['max_kWh_per_kg_for_sink'] == \
        pytest.approx(allowed)


def test_max_electricity_for_sink_rejects_a_zero_grid(carbon):
    with pytest.raises(ValueError, match="must be positive"):
        carbon.max_electricity_for_sink(0.0)


# ---------------------------------------------------------------------------
# The two carbon currencies
# ---------------------------------------------------------------------------
def test_fixed_and_sequestered_are_separate_and_sequestered_is_far_smaller(
        carbon):
    result = carbon.carbon_currencies(
        biomass_dry_kg_s=1.0 / 3600.0,      # 1 kg/hr dry
        biochar_kg_s=0.05 / 3600.0,         # 50 g/hr of biochar
        grid_intensity_gCO2e_per_kWh=19.6)
    assert result['co2_fixed_kg_hr'] == pytest.approx(1.83)
    # 0.05 kg char x 0.75 C x 3.664 = 0.1374 kg CO2 gross, x 0.5 permanence.
    assert result['co2_sequestered_gross_kg_hr'] == pytest.approx(0.1374,
                                                                  abs=1e-3)
    assert result['co2_sequestered_kg_hr'] == pytest.approx(
        0.5 * result['co2_sequestered_gross_kg_hr'])
    assert result['co2_sequestered_kg_hr'] < result['co2_fixed_kg_hr']
    assert result['sequestered_over_fixed'] < 0.10


def test_net_removal_is_sequestered_minus_emitted_not_fixed_minus_emitted(
        carbon):
    result = carbon.carbon_currencies(
        biomass_dry_kg_s=1.0 / 3600.0,
        biochar_kg_s=0.05 / 3600.0,
        grid_intensity_gCO2e_per_kWh=19.6)
    assert result['net_removal_kg_hr'] == pytest.approx(
        result['co2_sequestered_kg_hr'] - result['co2_emitted_kg_hr'])
    # Crucially NOT the flattering version:
    assert result['net_removal_kg_hr'] != pytest.approx(
        result['co2_fixed_kg_hr'] - result['co2_emitted_kg_hr'])
    assert result['is_net_removal'] is False


def test_permanence_and_carbon_fraction_are_bounded(carbon):
    with pytest.raises(ValueError, match="biochar_carbon_fraction"):
        carbon.carbon_currencies(1.0, 1.0, 19.6, biochar_carbon_fraction=1.2)
    with pytest.raises(ValueError, match="permanence_fraction"):
        carbon.carbon_currencies(1.0, 1.0, 19.6, permanence_fraction=-0.1)


def test_displacement_of_bottled_co2_is_stated_not_counted(carbon):
    result = carbon.carbon_currencies(1.0 / 3600.0, 0.05 / 3600.0, 19.6)
    note = result['displacement_note']
    assert "DISPLACEMENT" in note
    assert "not a removal" in note


# ---------------------------------------------------------------------------
# Integration with the flowsheet and the gates
# ---------------------------------------------------------------------------
def test_flowsheet_is_sited_on_the_french_production_grid(flowsheet, carbon):
    assert flowsheet.GRID_INTENSITY_GCO2E_PER_KWH == \
        carbon.GRID_SCENARIOS['FR_RTE_2025_PRODUCTION']


def test_flowsheet_reports_both_currencies_without_summing_them(flowsheet):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        flowsheet.run_master_flowsheet()
    out = buffer.getvalue()
    assert "CARBON (two currencies, NOT additive)" in out
    assert "CO2 FIXED in biomass" in out
    assert "CO2 SEQUESTERED in biochar" in out
    assert "NET ADDITION" in out
    assert "DISPLACEMENT" in out


def test_the_lighting_load_is_derived_from_the_photon_budget(flowsheet,
                                                             carbon):
    """The 200 W assertion is gone: the load now comes from energy_carbon.

    This is the fix Xav Kal approved on 2026-12-27. The two models can no
    longer drift apart, because there is only one of them.
    """
    water = flowsheet.WATERCycloreactor(volume_m3=0.1, co2_rate_kg_s=0.005)
    water.compute(freshwater_rate_kg_s=1.0, recycled_water_kg_s=1.0)

    biomass_dry_kg_hr = water.mass_out['wet_biomass'] * 3600.0 * \
        (1.0 - flowsheet.ALGAE_COMPOSITION['moisture'])
    expected_W = (biomass_dry_kg_hr
                  * carbon.specific_electricity()['total_kWh_per_kg'] * 1000.0)

    assert water.energy_in_W == pytest.approx(expected_W, rel=1e-9)
    # 768,418 W at the old 0.70 fixation efficiency; 713,532 W at CUE 0.65;
    # 328.3 W once the declared 100 L commands the biomass instead of the
    # CO2 injection, because the load is per kg and the biomass fell 2174x.
    assert water.energy_in_W == pytest.approx(328.28, rel=1e-3)
    assert water.specific_electricity_kWh_per_kg == pytest.approx(
        carbon.specific_electricity()['total_kWh_per_kg'])

    # `energy_in_W > 1000 * LEGACY_ASSERTED_PARASITIC_W` stood here. It was
    # calibrated on a biomass stream 2174x too large, and at the corrected
    # scale the derived load is 1.64x the old 200 W assertion -- which would
    # read as a vindication of that assertion and is nothing of the sort.
    # The claim this test carries is that the load is DERIVED, and a derived
    # load is proportional to the biomass it lights, which no asserted
    # constant can be. That is a scale-free statement, so it is what is
    # pinned: a reactor a tenth the size draws a tenth the power.
    tenth = flowsheet.WATERCycloreactor(volume_m3=0.01, co2_rate_kg_s=0.005)
    tenth.compute(freshwater_rate_kg_s=1.0, recycled_water_kg_s=1.0)
    assert tenth.energy_in_W == pytest.approx(water.energy_in_W / 10.0,
                                              rel=1e-9)
    assert tenth.energy_in_W != flowsheet.LEGACY_ASSERTED_PARASITIC_W


def test_the_old_asserted_load_is_kept_only_for_reporting(flowsheet):
    """200 W survives as a documented former value, not as an input."""
    assert flowsheet.LEGACY_ASSERTED_PARASITIC_W == 200.0
    water = flowsheet.WATERCycloreactor()
    water.compute(1.0, 1.0)
    assert water.energy_in_W != flowsheet.LEGACY_ASSERTED_PARASITIC_W


def test_eroi_collapsed_and_the_gate_was_not_relaxed(flowsheet, carbon):
    """EROI 3.75 -> 0.0328 because energy IN went up ~100x.

    The lighting term was understated ~3842x; EROI is not short by 3842x
    because the HTL thermal demand, not the parasitic load, used to dominate
    energy IN. Both figures are pinned so neither can be quietly restated.
    """
    eroi = flowsheet.run_master_flowsheet(verbose=False)
    assert eroi == pytest.approx(0.0328, abs=0.0005)
    assert eroi < 3.5, "the EROI gate must report red"

    water = flowsheet.WATERCycloreactor(volume_m3=0.1, co2_rate_kg_s=0.005)
    water.compute(1.0, 1.0)
    # The understatement is a statement about the biomass the flowsheet
    # CLAIMED when the 200 W was asserted, so it is evaluated against that
    # biomass -- 6.3230 kg/hr dry -- and not against today's stream. Dividing
    # the current load by 200 W would now give 1.64, because the declared
    # volume has since cut the biomass 2174x; that number says nothing about
    # whether 200 W was ever defensible, and reading it as 'the assertion was
    # nearly right' would be exactly backwards.
    legacy_claimed_dry_kg_hr = 6.3230
    load_for_claimed_biomass_W = (legacy_claimed_dry_kg_hr
                                  * water.specific_electricity_kWh_per_kg
                                  * 1000.0)
    understatement = (load_for_claimed_biomass_W
                      / flowsheet.LEGACY_ASSERTED_PARASITIC_W)
    assert understatement == pytest.approx(3568.0, rel=0.01)
    # 107x against the lighting load alone; 114x once the ethanol stream
    # was also sized by catalyst mass (test_photocatalysis.py). Unchanged by
    # the volume correction: the EROI here is scale-invariant to the last
    # digit, because every exported stream and the lighting load both scale
    # with the biomass.
    assert 3.75 / eroi == pytest.approx(114.3, rel=0.02)


def test_the_eroi_gate_is_unreachable_by_heat_recovery_alone(flowsheet):
    """Even perfect recovery leaves EROI two orders below the gate."""
    perfect = flowsheet.run_master_flowsheet(heat_recovery_fraction=1.0,
                                             verbose=False)
    assert perfect < 3.5
    assert perfect < 0.05


def test_flowsheet_documents_the_correction_rather_than_hiding_it(flowsheet):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        flowsheet.run_master_flowsheet()
    out = buffer.getvalue()
    assert "LIGHTING LOAD (derived, not declared)" in out
    assert "Previously ASSERTED" in out
    assert "150 W pump + 50 W LEDs" in out
    assert "fixed: the old figure was understated" in out


def test_the_light_source_is_an_explicit_choice(flowsheet):
    """Daylight is selectable, charges no electricity, and says it is unsized.

    It must NOT be the default: the twin sizes no aperture, so choosing it
    would claim a free photon flux it has never modelled.
    """
    assert flowsheet.WATERCycloreactor().light_source == 'LED_ELECTRIC'
    assert flowsheet.WATERCycloreactor.LIGHT_SOURCES == (
        'LED_ELECTRIC', 'SOLAR_DAYLIGHT')

    solar = flowsheet.WATERCycloreactor(light_source='SOLAR_DAYLIGHT')
    solar.compute(1.0, 1.0)
    assert solar.energy_in_W == 0.0

    with pytest.raises(ValueError, match="light_source must be one of"):
        flowsheet.WATERCycloreactor(light_source='MAGIC')


def test_a_custom_lighting_parameter_set_reaches_the_flowsheet(flowsheet,
                                                               carbon):
    """Better LEDs must lower the flowsheet's load, not just the report."""
    better = flowsheet.WATERCycloreactor(
        lighting_params=carbon.LightingParameters(
            photon_efficacy_umol_per_J=4.0,
            yield_on_light_g_per_mol=1.3))
    better.compute(1.0, 1.0)
    baseline = flowsheet.WATERCycloreactor()
    baseline.compute(1.0, 1.0)
    assert better.energy_in_W < baseline.energy_in_W


def test_carbon_gate_is_added_and_fails(gates):
    measured = gates.measure()
    assert measured['net_co2_kg_per_kg'] == pytest.approx(0.38, abs=0.02)
    assert measured['grid_intensity_gCO2e_per_kWh'] == pytest.approx(19.6)
    assert measured['break_even_gCO2e_per_kWh'] == pytest.approx(16.2, abs=0.2)

    evaluated = gates.evaluate(measured)
    carbon_gates = [g for g in evaluated if 'Net CO2' in g[0]]
    assert len(carbon_gates) == 1
    assert carbon_gates[0][2] is False, "the carbon gate must report red"


def test_no_gate_threshold_was_relaxed_and_none_passes(gates):
    """The thresholds are untouched; all six gates are red.

    This is the test that would catch someone "fixing" the design by moving
    a number. The EROI gate went red because the lighting load was corrected
    (see test_eroi_collapsed_and_the_gate_was_not_relaxed), not because 3.5
    moved.
    """
    assert gates.EROI_MIN == 3.5
    assert gates.OC_RATIO_MAX == 0.2
    assert gates.RECOVERY_MIN_PCT == 85.0
    assert gates.NET_CO2_MAX_KG_PER_KG == 0.0
    assert gates.REQUIRE_SHEAR_DECIDABLE is True
    assert gates.REQUIRE_CHAR_CHARACTERISED is True

    evaluated = gates.evaluate(gates.measure())
    assert len(evaluated) == 6
    failed = [name for name, _value, passed in evaluated if not passed]
    assert len(failed) == 6, f"expected six failing gates, got {failed}"
    assert any('EROI' in name for name in failed)
    assert any('Shear question' in name for name in failed)
    assert any('Char characterised' in name for name in failed)
    assert any('O:C' in name for name in failed)
    assert any('recovery' in name for name in failed)
    assert any('Net CO2' in name for name in failed)


def test_gate_check_still_exits_nonzero(gates):
    with redirect_stdout(io.StringIO()):
        assert gates.main() == 1


# ---------------------------------------------------------------------------
# The module runs standalone
# ---------------------------------------------------------------------------
def test_run_simulation_returns_the_french_net_balance(carbon):
    with redirect_stdout(io.StringIO()):
        net = carbon.run_simulation()
    assert net == pytest.approx(0.38, abs=0.02)
    assert net > 0.0, "the headline number must keep its sign"


# ---------------------------------------------------------------------------
# Sensitivity of the sign to the lighting chain (reported, never applied)
# ---------------------------------------------------------------------------
def test_the_sweep_changes_no_default(carbon):
    """A sensitivity study that moves the defaults is not a study."""
    before = carbon.specific_electricity()['total_kWh_per_kg']
    carbon.sensitivity_sweep()
    carbon.format_sensitivity_report()
    after = carbon.specific_electricity()['total_kWh_per_kg']
    assert before == after
    assert carbon.LightingParameters().photon_efficacy_umol_per_J == 3.2
    assert carbon.LightingParameters().yield_on_light_g_per_mol == 1.0
    assert carbon.LightingParameters().auxiliary_load_factor == 1.3


def test_the_thermodynamic_ceiling_is_the_660nm_photon(carbon):
    """hc/lambda at 660 nm = 3.01e-19 J, so 1 J buys 5.52 umol at WPE 1."""
    assert carbon.PHOTON_EFFICACY_PHYSICAL_CEILING_UMOL_PER_J == 5.52
    h, c, lam = 6.62607015e-34, 2.99792458e8, 660e-9
    joules_per_photon = h * c / lam
    umol_per_joule = 1e6 / (joules_per_photon * 6.02214076e23)
    assert umol_per_joule == pytest.approx(5.52, abs=0.02)


def test_the_sweep_may_not_enter_the_thermodynamic_region(carbon):
    with pytest.raises(ValueError, match="thermodynamic ceiling"):
        carbon._sweep_point(5.53, 1.0, 1.3)
    with pytest.raises(ValueError, match="theoretical maximum"):
        carbon._sweep_point(3.2, 1.81, 1.3)


def test_the_unbuildable_band_is_flagged_not_hidden(carbon):
    """4.5-5.52 umol/J is physically allowed and not buildable today."""
    _params, buildable = carbon._sweep_point(5.52, 1.0, 1.3)
    assert buildable is False
    _params, buildable = carbon._sweep_point(4.5, 1.0, 1.3)
    assert buildable is True

    rows = carbon.sensitivity_sweep()
    assert any(r['buildable_today'] is False for r in rows)
    assert any(r['buildable_today'] is True for r in rows)


def test_the_headline_french_figures_are_reproduced(carbon):
    """93.4 kWh/kg allowed against 112.8 drawn: a 17% cut."""
    grid = carbon.GRID_SCENARIOS['FR_RTE_2025_PRODUCTION']
    allowed = carbon.max_electricity_for_sink(grid)
    drawn = carbon.specific_electricity()['total_kWh_per_kg']
    assert allowed == pytest.approx(93.4, abs=0.5)
    assert drawn == pytest.approx(112.8, abs=0.5)
    assert (1.0 - allowed / drawn) == pytest.approx(0.17, abs=0.01)


def test_the_physical_ceiling_draw_is_34_3_kwh_per_kg(carbon):
    params, buildable = carbon._sweep_point(
        carbon.PHOTON_EFFICACY_CEILING_UMOL_PER_J,
        carbon.YIELD_ON_LIGHT_CEILING_G_PER_MOL, 1.0)
    assert buildable is True
    assert carbon.specific_electricity(params)['total_kWh_per_kg'] == \
        pytest.approx(34.3, abs=0.5)


def test_some_buildable_combinations_flip_the_french_grid(carbon):
    flipping = carbon.combinations_that_flip('FR_RTE_2025_PRODUCTION')
    assert flipping, "the French grid must be reachable by better lighting"
    for row in flipping:
        assert row['buildable_today'] is True
        assert row['grids']['FR_RTE_2025_PRODUCTION']['is_net_sink'] is True
        assert row['total_kWh_per_kg'] <= carbon.max_electricity_for_sink(
            carbon.GRID_SCENARIOS['FR_RTE_2025_PRODUCTION']) + 1e-9


def test_no_buildable_combination_flips_the_european_average(carbon):
    """The conclusion that matters: 210 gCO2e/kWh is out of reach.

    Not one of the 27 buildable points in the sweep turns the balance
    negative on the EU average -- it needs a 92% cut. On that grid the
    lighting chain is not the lever; the grid is, and this factory does not
    control it.
    """
    assert carbon.combinations_that_flip('EU_EMBER_2025') == []
    grid = carbon.GRID_SCENARIOS['EU_EMBER_2025']
    allowed = carbon.max_electricity_for_sink(grid)
    drawn = carbon.specific_electricity()['total_kWh_per_kg']
    assert allowed == pytest.approx(8.7, abs=0.3)
    assert (1.0 - allowed / drawn) > 0.9


def test_even_the_unbuildable_band_cannot_save_the_european_average(carbon):
    """Including 5.52 umol/J points changes nothing on the EU grid."""
    assert carbon.combinations_that_flip('EU_EMBER_2025',
                                         buildable_only=False) == []


def test_combinations_that_flip_refuses_an_unknown_grid(carbon):
    with pytest.raises(ValueError, match="grid_name must be one of"):
        carbon.combinations_that_flip('MARS')


def test_the_report_states_the_cut_each_grid_needs(carbon):
    report = carbon.format_sensitivity_report()
    assert "NOT applied" in report
    assert "17% cut" in report
    assert "92% cut" in report
    assert "0 of 27 buildable combinations flip the sign" in report
