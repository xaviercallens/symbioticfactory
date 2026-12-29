"""
Symbiotic Factory — carbon utilization and kLa wiring tests
===========================================================
License: GNU GPLv3

Pins two corrections to the cycloreactor block:

  * `fixation_eff = 0.70`, an efficiency with no source, becomes a carbon
    utilization efficiency with measurements behind it and an explicit
    outgassing stream for the complement. The flowsheet no longer assumes
    every injected molecule is fixed, and the CO2 cylinder consumption moves;
  * `kla = 0.05  # 1/s` becomes a kLa in 1/h taken from kla_correlation.py at
    the sparger's operating point, so the two models cannot disagree.

Sources for the CUE figures are in the WATERCycloreactor docstring.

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
def flowsheet():
    return _load("00_Orchestrator/idaes_master_flowsheet.py", "sf_fs_cue")


@pytest.fixture(scope="module")
def kla():
    return _load("02_WATER_Simulations/kla_correlation.py", "sf_kla_cue")


# ---------------------------------------------------------------------------
# Carbon utilization efficiency
# ---------------------------------------------------------------------------
def test_cue_default_and_range_are_the_measured_ones(flowsheet):
    """0.65 is the midpoint of the membrane-carbonation band, 0.5-0.8."""
    assert flowsheet.WATERCycloreactor.CUE_DEFAULT == 0.65
    assert flowsheet.WATERCycloreactor.CUE_RANGE == (0.5, 0.8)
    water = flowsheet.WATERCycloreactor()
    assert water.cue == 0.65
    assert water.cue_outside_measured_range is False


def test_cue_is_a_parameter_and_is_bounded(flowsheet):
    assert flowsheet.WATERCycloreactor(
        carbon_utilization_efficiency=0.51).cue == 0.51
    for bad in (0.0, -0.1, 1.1):
        with pytest.raises(ValueError, match="carbon_utilization_efficiency"):
            flowsheet.WATERCycloreactor(carbon_utilization_efficiency=bad)


def test_a_cue_outside_the_measured_band_is_flagged_not_refused(flowsheet):
    """0.2786 was measured with nanobubbles; it is low but it is real."""
    low = flowsheet.WATERCycloreactor(carbon_utilization_efficiency=0.2786)
    assert low.cue_outside_measured_range is True
    high = flowsheet.WATERCycloreactor(carbon_utilization_efficiency=0.95)
    assert high.cue_outside_measured_range is True


def test_the_injected_co2_splits_three_ways_and_sums(flowsheet):
    """Nothing vanishes: fixed + outgassed + exhaust = injected."""
    water = flowsheet.WATERCycloreactor(co2_rate_kg_s=0.005)
    water.compute(freshwater_rate_kg_s=1.0, recycled_water_kg_s=1.0)
    total = (water.co2_fixed + water.co2_outgassed
             + water.mass_out['CO2_exhaust'])
    assert total == pytest.approx(water.co2_rate, rel=1e-12)
    # The CUE is a ceiling on what reaches the cells, not the realised
    # fixation. It was both while the biomass was read off the injection
    # rate; now that the declared volume commands the biomass through the
    # growth model, the culture can use less than the CUE delivers -- and at
    # the design point it uses far less. What the CUE still pins, exactly, is
    # the delivery, and that is what is checked here.
    assert water.co2_available_to_cells_kg_s <= 0.005 * 0.65
    assert water.co2_available_to_cells_kg_s == pytest.approx(
        min(0.005 * 0.65, water.co2_transfer_capacity_kg_s), rel=1e-12)
    assert water.co2_fixed <= water.co2_available_to_cells_kg_s
    assert water.co2_fixed > 0.0
    assert water.co2_outgassed > 0.0


def test_the_outgassing_stream_is_in_the_mass_balance(flowsheet):
    """It used to be dropped silently."""
    water = flowsheet.WATERCycloreactor()
    water.compute(1.0, 1.0)
    assert 'CO2_outgassed' in water.mass_out
    assert water.mass_out['CO2_outgassed'] == pytest.approx(
        water.co2_outgassed)


def test_a_lower_cue_outgasses_more_and_fixes_less(flowsheet):
    """A worse CUE wastes more carbon -- where carbon is what limits growth.

    This is the property the CUE exists to express, and it is only
    observable while the carbon supply is the binding constraint. The
    injection rate is therefore set here to a value at which it is: at the
    flowsheet's own design point the declared volume's biological ceiling
    binds nearly three hundred times lower, and the CUE then changes nothing
    at all -- which the companion test below pins rather than hides.
    """
    starved_kg_s = 1e-6
    rich = flowsheet.WATERCycloreactor(carbon_utilization_efficiency=0.8,
                                       co2_rate_kg_s=starved_kg_s)
    poor = flowsheet.WATERCycloreactor(carbon_utilization_efficiency=0.5,
                                       co2_rate_kg_s=starved_kg_s)
    rich.compute(1.0, 1.0)
    poor.compute(1.0, 1.0)
    assert rich.binding_constraint == 'CARBON'
    assert poor.binding_constraint == 'CARBON'
    assert poor.co2_fixed < rich.co2_fixed
    assert poor.co2_outgassed > rich.co2_outgassed
    assert poor.mass_out['wet_biomass'] < rich.mass_out['wet_biomass']


def test_at_the_design_point_the_cue_no_longer_moves_the_biomass(flowsheet):
    """And the reason is worth stating: biology binds, not carbon.

    Once the declared volume commands the biomass, the carbon utilization
    efficiency stops setting the output at the design point. It is still the
    right number -- it sets the gas bill, which the cylinder-consumption test
    below measures -- but a reader who expects a better sparger to grow more
    algae here should see why it does not.
    """
    rich = flowsheet.WATERCycloreactor(carbon_utilization_efficiency=0.8)
    poor = flowsheet.WATERCycloreactor(carbon_utilization_efficiency=0.5)
    rich.compute(1.0, 1.0)
    poor.compute(1.0, 1.0)
    assert rich.binding_constraint == 'GROWTH'
    assert poor.binding_constraint == 'GROWTH'
    assert poor.co2_fixed == pytest.approx(rich.co2_fixed, rel=1e-12)
    # The CUE does not even move the DELIVERY here, and the reason is worth
    # being precise about: at the design point kLa caps the transfer at
    # 1.575 kg/hr, below the 9.0 kg/hr that even a CUE of 0.5 would offer
    # from an 18.0 kg/hr injection, so the sparger's efficiency is masked by
    # the interface before biology masks it again. The CUE is inert at this
    # operating point in both respects.
    assert rich.transfer_limits_carbon_supply is True
    assert poor.transfer_limits_carbon_supply is True
    assert poor.co2_available_to_cells_kg_s == pytest.approx(
        rich.co2_available_to_cells_kg_s, rel=1e-12)
    # It is NOT inert in the gas bill: the injection is unchanged, so what
    # the culture cannot take still leaves, and that is what the CUE sizes.
    assert poor.co2_outgassed > 0.0


def test_cylinder_consumption_exceeds_the_stoichiometric_requirement(
        flowsheet):
    """Bottled CO2 per kg dry exceeds what stoichiometry needs.

    This is the overhead on the gas bill that the old `fixation_eff` hid
    inside the exhaust stream. The CUE's share of it is computed here rather
    than written down: 1/0.65 of the stoichiometric 1.85 kg/kg, i.e. 2.85
    kg/kg, which was this test's literal while the biomass was read off the
    injection. Now that the declared volume commands the biomass, the
    injection is sized for a culture some three hundred times larger than
    the one the growth model supports, so the realised consumption is far
    ABOVE the CUE's share and 2.85 is the FLOOR, not the figure. The
    overhead grew; it did not go away, and the direction of the inequality
    is what this test has always been about.
    """
    water = flowsheet.WATERCycloreactor(co2_rate_kg_s=0.005)
    biomass_wet, _exhaust, _n, _p = water.compute(1.0, 1.0)
    biomass_dry = biomass_wet * (
        1.0 - flowsheet.ALGAE_COMPOSITION['moisture'])
    per_kg = water.co2_rate / biomass_dry

    stoichiometric = water.co2_per_dry_biomass
    assert stoichiometric == pytest.approx(1.8504, abs=0.0005)
    cue_floor = stoichiometric / water.cue
    assert cue_floor == pytest.approx(2.85, abs=0.05)

    assert per_kg > cue_floor
    assert per_kg > stoichiometric
    # The excess over the CUE's own share is the injection sized for a
    # culture this volume cannot support, and the block says so.
    assert water.binding_constraint == 'GROWTH'


def test_the_flowsheet_reports_the_budget(flowsheet):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        flowsheet.run_master_flowsheet()
    out = buffer.getvalue()
    assert "CO2 BUDGET (injected gas, three destinations)" in out
    assert "Carbon utilization eff." in out
    assert "outgassed to air" in out
    assert "Cylinder CO2 per kg dry" in out


# ---------------------------------------------------------------------------
# kLa wiring
# ---------------------------------------------------------------------------
def test_the_flowsheet_kla_comes_from_the_correlation(flowsheet, kla):
    water = flowsheet.WATERCycloreactor(gas_flow_m3_s=2.1e-5,
                                        cross_section_m2=0.01)
    expected = kla.kla_per_hour(
        kla.superficial_gas_velocity(2.1e-5, 0.01),
        regime='NANOBUBBLE')['kla_per_hour']
    assert water.kla_per_hour == pytest.approx(expected)
    assert water.kla_per_hour == pytest.approx(10.86, abs=0.05)


def test_the_flowsheet_kla_is_in_per_hour_and_within_the_envelope(flowsheet,
                                                                  kla):
    water = flowsheet.WATERCycloreactor()
    # Passing the guard is the assertion: it refuses per-second values.
    assert kla.assert_kla_is_per_hour(water.kla_per_hour)
    assert water.kla_per_hour <= kla.KLA_CAP_PER_HOUR


def test_more_gas_flow_raises_kla_until_the_plateau(flowsheet):
    slow = flowsheet.WATERCycloreactor(gas_flow_m3_s=4.2e-6)
    fast = flowsheet.WATERCycloreactor(gas_flow_m3_s=2.1e-5)
    plateau = flowsheet.WATERCycloreactor(gas_flow_m3_s=4.2e-5)
    way_past = flowsheet.WATERCycloreactor(gas_flow_m3_s=4.2e-4)
    assert slow.kla_per_hour < fast.kla_per_hour < plateau.kla_per_hour
    # Past the plateau, ten times the gas changes nothing.
    assert plateau.kla_per_hour == pytest.approx(way_past.kla_per_hour)


def test_the_sparger_regime_is_selectable(flowsheet):
    macro = flowsheet.WATERCycloreactor(kla_regime='MACROBUBBLE_SPARGER',
                                        gas_flow_m3_s=4.2e-5)
    nano = flowsheet.WATERCycloreactor(kla_regime='NANOBUBBLE',
                                       gas_flow_m3_s=4.2e-5)
    assert nano.kla_per_hour > macro.kla_per_hour
    with pytest.raises(ValueError, match="regime must be one of"):
        flowsheet.WATERCycloreactor(kla_regime='MAGIC')


def test_the_flowsheet_reports_kla_and_its_calibration_state(flowsheet):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        flowsheet.run_master_flowsheet()
    out = buffer.getvalue()
    assert "CO2 MASS TRANSFER" in out
    assert "/h" in out
    assert "Previously ASSERTED" in out
    assert "0.05 /s = 180 /h" in out
    assert "NOT CALIBRATED" in out
