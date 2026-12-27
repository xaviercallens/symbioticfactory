"""
Symbiotic Factory — hydrodynamic stress tests
=============================================
License: GNU GPLv3

Pins the replacement of the 50 Pa lysis threshold by the Kolmogorov length:

  * lambda = (nu^3/epsilon)^(1/4), reproducing the published 51 um at
    0.15 W/kg and 12 um at 52 W/kg;
  * the criterion in pascals is ill-posed for a filament, and the module
    quantifies the ill-posedness instead of hiding it;
  * no verdict is returned while the trichome length of this culture is
    unmeasured;
  * check_gates.py fails on exactly that absence.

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
def shear():
    return _load("02_WATER_Simulations/hydrodynamic_stress.py", "sf_shear")


@pytest.fixture(scope="module")
def gates():
    return _load("check_gates.py", "sf_gates_shear")


# ---------------------------------------------------------------------------
# The Kolmogorov length
# ---------------------------------------------------------------------------
def test_published_lambda_values_are_reproduced(shear):
    """51 um at 0.15 W/kg, 12 um at 52 W/kg, at water's 20 C viscosity."""
    assert shear.kolmogorov_length_um(0.15) == pytest.approx(51.0, abs=0.5)
    assert shear.kolmogorov_length_um(52.0) == pytest.approx(12.0, abs=0.5)


def test_lambda_follows_the_quarter_power_law(shear):
    """Sixteen times the dissipation halves the eddy."""
    base = shear.kolmogorov_length_um(1.0)
    assert shear.kolmogorov_length_um(16.0) == pytest.approx(base / 2.0,
                                                             rel=1e-9)


def test_lambda_and_its_inverse_agree(shear):
    for epsilon in (0.15, 1.0, 52.0, 247.0):
        lam = shear.kolmogorov_length_um(epsilon)
        assert shear.dissipation_for_length_um(lam) == pytest.approx(
            epsilon, rel=1e-9)


def test_a_warmer_culture_has_smaller_eddies(shear):
    """nu falls with temperature and lambda goes as nu^(3/4)."""
    nu_by_t = shear.KINEMATIC_VISCOSITY_BY_TEMPERATURE_M2_S
    at_20 = shear.kolmogorov_length_um(0.15, nu_by_t[20.0])
    at_35 = shear.kolmogorov_length_um(0.15, nu_by_t[35.0])
    assert at_35 < at_20
    assert at_20 == pytest.approx(51.0, abs=0.5)
    assert at_35 == pytest.approx(40.0, abs=1.0)


def test_no_turbulence_is_an_error_not_an_infinite_eddy(shear):
    with pytest.raises(ValueError, match="must be positive"):
        shear.kolmogorov_length_um(0.0)
    with pytest.raises(ValueError, match="must be positive"):
        shear.kolmogorov_length_um(-1.0)
    with pytest.raises(ValueError, match="viscosity must be positive"):
        shear.kolmogorov_length_um(1.0, 0.0)
    with pytest.raises(ValueError, match="must be positive"):
        shear.dissipation_for_length_um(0.0)


# ---------------------------------------------------------------------------
# The criterion is ill-posed, and the module says so quantitatively
# ---------------------------------------------------------------------------
def test_the_two_length_scales_differ_by_orders_of_magnitude(shear):
    """~247 W/kg at the diameter, ~1.2e-4 W/kg at the length."""
    at_diameter = shear.dissipation_for_length_um(8.0)
    at_length = shear.dissipation_for_length_um(300.0)
    assert at_diameter == pytest.approx(247.0, rel=0.02)
    assert at_length == pytest.approx(1.25e-4, rel=0.05)
    assert at_diameter / at_length > 1e5


def test_the_spread_holds_at_both_ends_of_the_geometry(shear):
    """It is a property of the shape, not of the bracketing."""
    length_lo, length_hi = shear.TRICHOME_LENGTH_RANGE_UM
    diameter_lo, diameter_hi = shear.TRICHOME_DIAMETER_RANGE_UM
    most_permissive = shear.dissipation_for_length_um(diameter_hi)
    least_permissive = shear.dissipation_for_length_um(length_hi)
    assert most_permissive / least_permissive > 1e5


def test_at_the_design_power_the_eddies_are_smaller_than_the_filament(shear):
    """The opposite of the documents' 'no shear problem' conclusion."""
    result = shear.assess(0.15)
    assert result['eddies_smaller_than_filament_length'] is True
    assert result['eddies_smaller_than_cell_diameter'] is False
    assert result['kolmogorov_length_um'] < shear.TRICHOME_LENGTH_RANGE_UM[0]


def test_even_at_52_w_per_kg_cells_are_not_individually_loaded(shear):
    result = shear.assess(52.0)
    assert result['eddies_smaller_than_filament_length'] is True
    # 11.8 um is at the scale of the trichome's own diameter, not below it.
    assert result['eddies_smaller_than_cell_diameter'] is False


# ---------------------------------------------------------------------------
# No threshold in pascals is claimed
# ---------------------------------------------------------------------------
def test_the_50_pa_threshold_is_recorded_as_removed_not_used(shear):
    assert shear.LEGACY_ASSERTED_LYSIS_THRESHOLD_PA == 50.0
    result = shear.assess(0.15)
    assert 'lysis' not in result
    assert 'shear_stress_Pa' not in result
    assert result['verdict'] is None


def test_the_only_measured_threshold_is_flagged_as_another_organism(shear):
    """Dunaliella salina is wall-less; this is order, not a threshold."""
    assert shear.DUNALIELLA_CRITICAL_SHEAR_PA == 18.0
    assert shear.DUNALIELLA_MOTILITY_LOST_PA == 15.0
    assert shear.DUNALIELLA_DEFORMATION_80PC_PA == 60.0
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        shear.run_simulation()
    out = buffer.getvalue()
    assert "WALL-LESS" in out
    assert "category error" in out
    assert "NO published critical shear stress" in out


# ---------------------------------------------------------------------------
# Undecidable until measured
# ---------------------------------------------------------------------------
def test_the_question_is_not_decidable_yet(shear):
    assert shear.TRICHOME_LENGTH_MEASURED_UM is None
    assert shear.is_decidable() is False
    assert shear.assess(0.15)['is_decidable'] is False


def test_the_report_names_the_measurement_it_needs(shear):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        shear.run_simulation()
    out = buffer.getvalue()
    assert "NOT DECIDABLE" in out
    assert "VALIDATION_DATASET.md" in out
    assert "trichome length distribution" in out


# ---------------------------------------------------------------------------
# The gate
# ---------------------------------------------------------------------------
def test_a_fifth_gate_fails_on_the_missing_measurement(gates):
    assert gates.REQUIRE_SHEAR_DECIDABLE is True
    measured = gates.measure()
    assert measured['shear_is_decidable'] is False
    assert measured['trichome_length_measured_um'] is None

    evaluated = gates.evaluate(measured)
    shear_gates = [g for g in evaluated if 'Shear question' in g[0]]
    assert len(shear_gates) == 1
    assert shear_gates[0][2] is False
    assert shear_gates[0][1] == "ABSENT"


def test_all_gates_fail_and_no_threshold_moved(gates):
    assert gates.EROI_MIN == 3.5
    assert gates.OC_RATIO_MAX == 0.2
    assert gates.RECOVERY_MIN_PCT == 85.0
    assert gates.NET_CO2_MAX_KG_PER_KG == 0.0
    assert gates.REQUIRE_SHEAR_DECIDABLE is True

    evaluated = gates.evaluate(gates.measure())
    assert len(evaluated) == 6
    failed = [name for name, _value, passed in evaluated if not passed]
    assert len(failed) == 6, f"expected six failing gates, got {failed}"
    assert gates.main() == 1


def test_the_gate_report_states_why_it_cannot_be_answered(gates):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        gates.main()
    out = buffer.getvalue()
    assert "NOT measured" in out
    assert "ALREADY smaller than the filament" in out
    assert "50 Pa threshold" in out
