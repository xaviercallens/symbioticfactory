"""
Symbiotic Factory — growth-rate bound tests
===========================================
License: MIT

Pins the correction to the Chlorella growth model:

  * mu is bounded by a measured maximum instead of an asserted 0.35 /hr;
  * the flashing-light enhancement is clipped at that ceiling rather than
    multiplying through it;
  * NO time step may imply a doubling faster than 10 h;
  * productivity now lands inside the measured 0.5-2 g/L/day band, where the
    unbounded model gave ~42 g/L/day;
  * once mu is bounded, LED frequency changes nothing in this model at all,
    which removes the last support for the 25 Hz setpoint.

Measured anchors are in the module docstring of chlorella_flux.py, with their
sources. They are measurements, not targets: a test that fails because the
model now exceeds them is doing its job.

Run: pytest software_and_ai/digital_twin/tests
"""

import importlib.util
import io
import math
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
def chlorella():
    return _load("05_WETWARE_Simulations/chlorella_flux.py", "sf_chlorella")


# ---------------------------------------------------------------------------
# The ceiling itself
# ---------------------------------------------------------------------------
def test_mu_max_default_is_inside_the_measured_band(chlorella):
    """0.4 /d sits inside the measured Chlorella batch range of 0.344-0.84."""
    assert chlorella.MU_MAX_PER_DAY == 0.4
    assert 0.344 <= chlorella.MU_MAX_PER_DAY <= 0.84


def test_the_old_asserted_growth_rate_is_now_rejected(chlorella):
    """0.35 /hr was the old constant: an 8.4 /d, 1.98 h-doubling organism."""
    old_mu_per_hour = 0.35
    assert chlorella.doubling_time_hours(old_mu_per_hour) == pytest.approx(
        1.98, abs=0.01)
    with pytest.raises(ValueError, match="faster than the 10.0 h floor"):
        chlorella.assert_growth_is_physical(old_mu_per_hour)


def test_the_old_flash_enhanced_rate_is_rejected_harder(chlorella):
    """0.35 x 3 = 1.05 /hr, a 40-minute doubling."""
    assert chlorella.doubling_time_hours(1.05) == pytest.approx(0.66, abs=0.01)
    with pytest.raises(ValueError, match="implies a doubling time"):
        chlorella.assert_growth_is_physical(1.05)


def test_the_guard_accepts_rates_at_and_below_the_floor(chlorella):
    at_floor = math.log(2.0) / chlorella.DOUBLING_TIME_FLOOR_HOURS
    assert chlorella.assert_growth_is_physical(at_floor) == at_floor
    assert chlorella.assert_growth_is_physical(at_floor * 0.5)
    # No growth is slow, not an error.
    assert chlorella.doubling_time_hours(0.0) == float('inf')
    assert chlorella.assert_growth_is_physical(0.0) == 0.0


def test_doubling_floor_is_the_documented_ten_hours(chlorella):
    assert chlorella.DOUBLING_TIME_FLOOR_HOURS == 10.0


# ---------------------------------------------------------------------------
# Temperature term
# ---------------------------------------------------------------------------
def test_temperature_factor_peaks_at_the_optimum_and_never_exceeds_one(
        chlorella):
    at_opt = chlorella.ChlorellaPhotosynthesisModel(
        temperature_C=chlorella.T_OPT_C).temperature_factor()
    assert at_opt == pytest.approx(1.0, abs=1e-9)

    for t in range(-10, 60):
        factor = chlorella.ChlorellaPhotosynthesisModel(
            temperature_C=float(t)).temperature_factor()
        assert 0.0 <= factor <= 1.0, f"factor {factor} out of [0, 1] at {t} C"


def test_growth_stops_outside_the_cardinal_temperatures(chlorella):
    for t in (chlorella.T_MIN_C, chlorella.T_MAX_C, 0.0, 50.0):
        model = chlorella.ChlorellaPhotosynthesisModel(temperature_C=t)
        assert model.temperature_factor() == 0.0
        assert model.mu_max_per_hour() == 0.0


def test_temperature_cannot_be_used_to_exceed_the_measured_maximum(chlorella):
    """The ceiling is mu_max/24 at best, whatever the temperature."""
    ceiling = chlorella.MU_MAX_PER_DAY / 24.0
    for t in range(0, 50):
        model = chlorella.ChlorellaPhotosynthesisModel(temperature_C=float(t))
        assert model.mu_max_per_hour() <= ceiling + 1e-12


def test_mu_max_is_a_parameter_and_must_be_positive(chlorella):
    custom = chlorella.ChlorellaPhotosynthesisModel(
        mu_max_per_day=0.344, temperature_C=chlorella.T_OPT_C)
    assert custom.mu_max_per_hour() == pytest.approx(0.344 / 24.0)
    with pytest.raises(ValueError, match="must be positive"):
        chlorella.ChlorellaPhotosynthesisModel(mu_max_per_day=0.0)


# ---------------------------------------------------------------------------
# No time step may breach the floor
# ---------------------------------------------------------------------------
def test_no_frequency_or_temperature_implies_a_doubling_under_ten_hours(
        chlorella):
    """Sweep the whole operating envelope; every point must obey the floor.

    This is the test the brief asked for: it fails if ANY combination the
    model accepts implies a doubling faster than 10 h.
    """
    for freq in (1.0, 5.0, 25.0, 50.0, 100.0, 1000.0):
        for temp in (6.0, 15.0, 25.0, 30.0, 35.0, 39.0):
            for co2 in (0.1, 2.0, 20.0):
                model = chlorella.ChlorellaPhotosynthesisModel(
                    led_frequency_hz=freq, co2_concentration_mM=co2,
                    temperature_C=temp)
                result = model.predict_biomass_yield()
                doubling = result['doubling_time_hours']
                assert doubling >= chlorella.DOUBLING_TIME_FLOOR_HOURS, (
                    f"{freq} Hz, {temp} C, {co2} mM implies a "
                    f"{doubling:.2f} h doubling")


def test_predict_reports_the_ceiling_and_whether_it_clipped(chlorella):
    result = chlorella.ChlorellaPhotosynthesisModel(
        led_frequency_hz=25.0).predict_biomass_yield()
    assert result['growth_rate_per_hr'] <= result['mu_max_per_hour'] + 1e-12
    assert result['enhancement_was_clipped'] is True
    assert 0.0 < result['temperature_factor'] <= 1.0


def test_the_enhancement_no_longer_multiplies_through_the_ceiling(chlorella):
    """Raising the flash enhancement must not raise the growth rate."""
    low = chlorella.ChlorellaPhotosynthesisModel(led_frequency_hz=1.0)
    high = chlorella.ChlorellaPhotosynthesisModel(led_frequency_hz=100.0)
    assert high.predict_biomass_yield()['flash_enhancement_factor'] > \
        low.predict_biomass_yield()['flash_enhancement_factor']
    assert high.predict_biomass_yield()['growth_rate_per_hr'] == \
        pytest.approx(low.predict_biomass_yield()['growth_rate_per_hr'])


# ---------------------------------------------------------------------------
# What this did to the twin's output
# ---------------------------------------------------------------------------
def test_productivity_is_now_inside_the_measured_band(chlorella):
    """~42 g/L/day before the bound; 0.70 g/L/day after."""
    result = chlorella.ChlorellaPhotosynthesisModel(
        led_frequency_hz=25.0).predict_biomass_yield()
    productivity = result['productivity_g_L_day']
    assert productivity == pytest.approx(0.70, abs=0.05)
    assert (chlorella.MEASURED_PRODUCTIVITY_MIN_G_L_DAY
            <= productivity
            <= chlorella.MEASURED_PRODUCTIVITY_MAX_G_L_DAY)
    # It was 60x the top of the band before.
    assert productivity < 42.0 / 10.0


def test_co2_and_o2_still_follow_the_stoichiometry(chlorella):
    result = chlorella.ChlorellaPhotosynthesisModel().predict_biomass_yield()
    biomass = result['total_biomass_kg_day']
    assert result['co2_consumed_kg_day'] == pytest.approx(
        biomass * 0.505 * 44.01 / 12.011)
    assert result['o2_produced_kg_day'] == pytest.approx(biomass * 1.37)


def test_led_frequency_now_changes_nothing_and_the_report_says_so(chlorella):
    """The last support for the 25 Hz setpoint is gone.

    With mu bounded, the enhancement saturates against the ceiling at every
    frequency, so the sweep is perfectly flat. The report must say that
    rather than presenting the first point of a flat curve as an optimum.
    """
    rates = [chlorella.ChlorellaPhotosynthesisModel(led_frequency_hz=f)
             .predict_biomass_yield()['productivity_g_L_day']
             for f in (1.0, 25.0, 50.0, 100.0)]
    assert max(rates) == pytest.approx(min(rates))

    buffer = io.StringIO()
    with redirect_stdout(buffer):
        chlorella.run_simulation()
    out = buffer.getvalue()
    assert "PRODUCTIVITY IS FLAT ACROSS THE WHOLE SWEEP" in out
    assert "no support here whatsoever" in out


def test_the_stale_overestimate_warning_is_computed_not_asserted(chlorella):
    """The old '1-2 orders of magnitude above measured' line was hard-coded.

    It was true of 42 g/L/day and false of 0.70. It is now derived from the
    measured band, so it cannot go stale again in either direction.
    """
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        chlorella.run_simulation()
    out = buffer.getvalue()
    assert "is now inside the measured" in out
    assert "1-2 orders of magnitude above measured" not in out
    # In band is not calibrated, and the report must keep saying so.
    assert "NOT calibrated" in out
