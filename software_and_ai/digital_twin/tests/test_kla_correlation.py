"""
Symbiotic Factory — kLa correlation tests
=========================================
License: GNU GPLv3

Pins the CO2 mass-transfer correlation:

  * kLa is a function of superficial gas velocity, not a constant;
  * it plateaus above Ug ~= 4.2e-3 m/s, where bubbles coalesce;
  * it is capped at 150 /h;
  * kLa is in 1/h everywhere, and a per-second value entered into a per-hour
    field is refused rather than silently converted;
  * the twin's old 0.05 "1/s" constant is 180 /h and is now rejected on both
    counts -- too large in 1/h terms, and in the wrong unit.

Measured anchors and their sources are in the module docstring of
kla_correlation.py.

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
def kla():
    return _load("02_WATER_Simulations/kla_correlation.py", "sf_kla_corr")


# ---------------------------------------------------------------------------
# The measured anchors
# ---------------------------------------------------------------------------
def test_regime_plateaus_are_the_measured_values(kla):
    """Li et al., Water Research 288:124714 (2026), and the MNB reviews."""
    assert kla.KLA_PLATEAU_BY_REGIME['MACROBUBBLE_SPARGER'] == 10.18
    assert kla.MACROBUBBLE_UNCERTAINTY_PER_HOUR == 2.38
    assert kla.KLA_PLATEAU_BY_REGIME['NANOBUBBLE'] == 18.91
    assert kla.KLA_PLATEAU_BY_REGIME['MICRO_NANOBUBBLE_PBR'] == 150.0


def test_nanobubbles_beat_macrobubbles(kla):
    """12.41-18.91 /h against 10.18 +/- 2.38 /h."""
    assert (kla.KLA_PLATEAU_BY_REGIME['NANOBUBBLE']
            > kla.KLA_PLATEAU_BY_REGIME['MACROBUBBLE_SPARGER'])


def test_an_unknown_regime_is_refused(kla):
    with pytest.raises(ValueError, match="regime must be one of"):
        kla.kla_per_hour(1e-3, regime='MAGIC_BUBBLES')


# ---------------------------------------------------------------------------
# The plateau
# ---------------------------------------------------------------------------
def test_plateau_velocity_is_the_documented_one(kla):
    assert kla.UG_SATURATION_M_S == 4.2e-3


def test_kla_rises_below_the_plateau(kla):
    low = kla.kla_per_hour(0.1 * kla.UG_SATURATION_M_S)
    mid = kla.kla_per_hour(0.5 * kla.UG_SATURATION_M_S)
    assert low['kla_per_hour'] < mid['kla_per_hour']
    assert low['is_saturated'] is False
    assert mid['is_saturated'] is False


def test_kla_stops_rising_above_the_plateau(kla):
    """More gas buys nothing past coalescence -- the whole point."""
    at = kla.kla_per_hour(kla.UG_SATURATION_M_S)
    twice = kla.kla_per_hour(2.0 * kla.UG_SATURATION_M_S)
    ten_times = kla.kla_per_hour(10.0 * kla.UG_SATURATION_M_S)
    assert at['is_saturated'] is True
    assert at['kla_per_hour'] == pytest.approx(twice['kla_per_hour'])
    assert at['kla_per_hour'] == pytest.approx(ten_times['kla_per_hour'])
    assert at['kla_per_hour'] == pytest.approx(at['plateau_per_hour'])


def test_the_correlation_is_continuous_at_the_plateau(kla):
    just_below = kla.kla_per_hour(kla.UG_SATURATION_M_S * (1.0 - 1e-9))
    at = kla.kla_per_hour(kla.UG_SATURATION_M_S)
    assert just_below['kla_per_hour'] == pytest.approx(at['kla_per_hour'],
                                                       rel=1e-6)


def test_zero_gas_flow_gives_zero_transfer(kla):
    assert kla.kla_per_hour(0.0)['kla_per_hour'] == pytest.approx(0.0)


def test_negative_velocity_and_bad_geometry_are_refused(kla):
    with pytest.raises(ValueError, match="cannot be negative"):
        kla.kla_per_hour(-1e-3)
    with pytest.raises(ValueError, match="cross_section_m2 must be positive"):
        kla.superficial_gas_velocity(1e-5, 0.0)
    with pytest.raises(ValueError, match="cannot be negative"):
        kla.superficial_gas_velocity(-1e-5, 0.01)


def test_superficial_velocity_is_flow_over_area(kla):
    assert kla.superficial_gas_velocity(2.1e-5, 0.01) == pytest.approx(2.1e-3)


# ---------------------------------------------------------------------------
# The cap
# ---------------------------------------------------------------------------
def test_cap_is_150_per_hour(kla):
    assert kla.KLA_CAP_PER_HOUR == 150.0


def test_the_top_regime_sits_exactly_at_the_cap(kla):
    result = kla.kla_per_hour(kla.UG_SATURATION_M_S,
                              regime='MICRO_NANOBUBBLE_PBR')
    assert result['kla_per_hour'] == pytest.approx(150.0)
    assert result['is_capped'] is False


def test_a_value_above_the_cap_is_refused_with_the_196_note(kla):
    """196 /h is real, in a 12 mm sintered-disc lab column, not here."""
    with pytest.raises(ValueError, match="design envelope"):
        kla.assert_kla_is_per_hour(196.0)
    with pytest.raises(ValueError, match="196"):
        kla.assert_kla_is_per_hour(151.0)


# ---------------------------------------------------------------------------
# The unit guard -- this is what the old constant failed
# ---------------------------------------------------------------------------
def test_the_old_constant_is_rejected_as_a_per_hour_value(kla):
    """0.05 /h is 3600x too small; it was really 0.05 /s = 180 /h."""
    assert kla.LEGACY_ASSERTED_KLA_PER_SECOND == 0.05
    with pytest.raises(ValueError, match="implausibly low"):
        kla.assert_kla_is_per_hour(kla.LEGACY_ASSERTED_KLA_PER_SECOND)


def test_the_old_constant_read_as_per_second_is_above_the_cap(kla):
    """180 /h: the number was wrong in whichever unit you read it."""
    as_per_hour = kla.LEGACY_ASSERTED_KLA_PER_SECOND * 3600.0
    assert as_per_hour == pytest.approx(180.0)
    assert as_per_hour > kla.KLA_CAP_PER_HOUR
    with pytest.raises(ValueError, match="design envelope"):
        kla.assert_kla_is_per_hour(as_per_hour)


def test_the_unit_error_message_names_the_per_second_reading(kla):
    with pytest.raises(ValueError) as excinfo:
        kla.assert_kla_is_per_hour(0.05)
    message = str(excinfo.value)
    assert "1/s" in message
    assert "180" in message


def test_plausible_per_hour_values_pass(kla):
    for value in (10.18, 18.91, 80.0, 150.0):
        assert kla.assert_kla_is_per_hour(value) == value


def test_nonsense_values_are_refused(kla):
    with pytest.raises(ValueError, match="must be positive"):
        kla.assert_kla_is_per_hour(0.0)
    with pytest.raises(ValueError, match="must be positive"):
        kla.assert_kla_is_per_hour(-5.0)
    with pytest.raises(ValueError, match="must be a number"):
        kla.assert_kla_is_per_hour(None)


# ---------------------------------------------------------------------------
# Transfer rate
# ---------------------------------------------------------------------------
def test_transfer_rate_has_the_units_of_a_mass_flow(kla):
    """kLa [1/h] * dC [kg/m3] * V [m3] / 3600 -> kg/s."""
    rate = kla.co2_transfer_rate_kg_s(18.91, volume_m3=0.1,
                                      co2_saturation_kg_m3=1.45)
    assert rate == pytest.approx(18.91 * 1.45 * 0.1 / 3600.0)
    assert rate > 0.0


def test_transfer_rate_falls_as_the_liquid_saturates(kla):
    empty = kla.co2_transfer_rate_kg_s(18.91, 0.1, 1.45, 0.0)
    half = kla.co2_transfer_rate_kg_s(18.91, 0.1, 1.45, 0.725)
    full = kla.co2_transfer_rate_kg_s(18.91, 0.1, 1.45, 1.45)
    assert half == pytest.approx(empty / 2.0)
    assert full == pytest.approx(0.0)
    # Supersaturated liquid does not absorb backwards.
    assert kla.co2_transfer_rate_kg_s(18.91, 0.1, 1.45, 2.0) == 0.0


def test_transfer_rate_refuses_a_per_second_kla(kla):
    with pytest.raises(ValueError, match="implausibly low"):
        kla.co2_transfer_rate_kg_s(0.05, volume_m3=0.1)
    with pytest.raises(ValueError, match="volume_m3 must be positive"):
        kla.co2_transfer_rate_kg_s(18.91, volume_m3=0.0)


# ---------------------------------------------------------------------------
# Honesty about calibration
# ---------------------------------------------------------------------------
def test_the_correlation_reports_itself_uncalibrated(kla):
    assert kla.is_calibrated() is False
    assert kla.kla_per_hour(1e-3)['is_calibrated'] is False


def test_the_report_says_it_is_uncalibrated_and_names_the_measurement(kla):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        kla.run_simulation()
    out = buffer.getvalue()
    assert "NOT CALIBRATED" in out
    assert "dynamic gassing-out" in out
    assert "VALIDATION_DATASET.md" in out
    # And it must show what it replaced.
    assert "180 /h" in out
