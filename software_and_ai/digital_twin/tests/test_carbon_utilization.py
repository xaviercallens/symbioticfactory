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
    assert water.co2_fixed == pytest.approx(0.005 * 0.65)
    assert water.co2_outgassed > 0.0


def test_the_outgassing_stream_is_in_the_mass_balance(flowsheet):
    """It used to be dropped silently."""
    water = flowsheet.WATERCycloreactor()
    water.compute(1.0, 1.0)
    assert 'CO2_outgassed' in water.mass_out
    assert water.mass_out['CO2_outgassed'] == pytest.approx(
        water.co2_outgassed)


def test_a_lower_cue_outgasses_more_and_fixes_less(flowsheet):
    rich = flowsheet.WATERCycloreactor(carbon_utilization_efficiency=0.8)
    poor = flowsheet.WATERCycloreactor(carbon_utilization_efficiency=0.5)
    rich.compute(1.0, 1.0)
    poor.compute(1.0, 1.0)
    assert poor.co2_fixed < rich.co2_fixed
    assert poor.co2_outgassed > rich.co2_outgassed
    assert poor.mass_out['wet_biomass'] < rich.mass_out['wet_biomass']


def test_cylinder_consumption_exceeds_the_stoichiometric_requirement(
        flowsheet):
    """2.85 kg of bottled CO2 per kg dry, where stoichiometry needs 1.83.

    This is the number the CUE exists to expose: a 56% overhead on the gas
    bill that the old `fixation_eff` hid inside the exhaust stream.
    """
    water = flowsheet.WATERCycloreactor(co2_rate_kg_s=0.005)
    biomass_wet, _exhaust, _n, _p = water.compute(1.0, 1.0)
    biomass_dry = biomass_wet * (
        1.0 - flowsheet.ALGAE_COMPOSITION['moisture'])
    per_kg = water.co2_rate / biomass_dry
    assert per_kg == pytest.approx(2.85, abs=0.05)
    assert per_kg > 1.83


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
