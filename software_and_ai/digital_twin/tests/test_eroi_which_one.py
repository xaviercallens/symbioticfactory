"""
Symbiotic Factory — which systemic EROI the gate uses
=====================================================
License: GNU GPLv3

The twin reports two systemic EROIs and nothing in the code said which one the
design gate is computed from, or why the other exists. These tests pin the
answer so it cannot drift back into ambiguity:

  * both figures, with the setpoints each is obtained at;
  * that they share ONE definition, so the difference is not definitional;
  * that the gate uses the FLOWSHEET's, named in a constant;
  * that an unavailable MDO reports an UNKNOWN gap, never a zero one.

Run: pytest software_and_ai/digital_twin/tests
"""

import importlib.util
import sys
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
def eroi():
    return _load("00_Orchestrator/eroi.py", "sf_eroi_which")


@pytest.fixture(scope="module")
def gates():
    return _load("check_gates.py", "sf_gates_which")


# ---------------------------------------------------------------------------
# One definition, two numbers
# ---------------------------------------------------------------------------
def test_both_models_import_the_same_definition():
    """The difference is NOT definitional, and the tests should prove it."""
    for relative in ("00_Orchestrator/idaes_master_flowsheet.py",
                     "00_Orchestrator/factory_mdo_model.py"):
        source = (TWIN_DIR / relative).read_text(encoding="utf-8")
        assert "eroi.py" in source, f"{relative} does not import the definition"


def test_the_two_measured_figures_are_recorded(eroi):
    assert eroi.MEASURED_FLOWSHEET_EROI == pytest.approx(3.75, abs=0.01)
    assert eroi.MEASURED_MDO_EROI == pytest.approx(6.48, abs=0.01)


def test_the_setpoints_differ_which_is_the_whole_reason(eroi):
    """Same equations, different place of evaluation."""
    assert eroi.FLOWSHEET_SETPOINTS != eroi.MDO_OPTIMAL_SETPOINTS
    for key in eroi.FLOWSHEET_SETPOINTS:
        assert key in eroi.MDO_OPTIMAL_SETPOINTS


def test_the_mdo_optimum_sits_on_two_of_three_bounds(eroi):
    """Which is why it is not a design, and the MDO says so itself."""
    assert len(eroi.MDO_BOUNDARY_VARIABLES) == 2
    assert 'led_frequency' in eroi.MDO_BOUNDARY_VARIABLES
    assert 'htl_temp' in eroi.MDO_BOUNDARY_VARIABLES


def test_the_mdo_warns_about_its_own_optimum():
    source = (TWIN_DIR / "00_Orchestrator/factory_mdo_model.py").read_text(
        encoding="utf-8")
    assert 'BOUNDARY SOLUTION' in source


# ---------------------------------------------------------------------------
# Which one gates
# ---------------------------------------------------------------------------
def test_the_gated_source_is_named_in_both_modules(eroi, gates):
    assert eroi.GATED_EROI_SOURCE == 'FLOWSHEET_DESIGN_POINT'
    assert gates.GATED_EROI_SOURCE == eroi.GATED_EROI_SOURCE


def test_the_gate_measures_the_flowsheet_figure(gates, eroi):
    measured = gates.measure()
    assert measured['gated_eroi_source'] == 'FLOWSHEET_DESIGN_POINT'
    assert measured['eroi_comparison']['gated_eroi'] == pytest.approx(
        measured['eroi'], rel=1e-12)
    assert measured['eroi'] == pytest.approx(eroi.MEASURED_FLOWSHEET_EROI,
                                             abs=0.01)


def test_the_gate_name_says_which_eroi(gates):
    """"Systemic EROI" alone does not identify which of the two it is."""
    names = [name for name, _value, _passed in gates.evaluate(gates.measure())]
    assert any('flowsheet design point' in name for name in names)


def test_the_reason_is_stated_in_the_source(eroi):
    source = (TWIN_DIR / "00_Orchestrator/eroi.py").read_text(encoding="utf-8")
    assert 'WHICH ONE THE GATE USES, AND WHY' in source
    # The CI constraint is part of the answer, not a footnote.
    assert 'NOT openmdao' in source


# ---------------------------------------------------------------------------
# An unknown gap is not a zero gap
# ---------------------------------------------------------------------------
def test_without_openmdao_the_gap_is_unknown_not_zero(eroi):
    comparison = eroi.compare_models(3.75, None)
    assert comparison['mdo_available'] is False
    assert comparison['mdo_eroi'] is None
    assert comparison['gap_factor'] is None
    assert comparison['agree_on_gate'] is None
    assert comparison['mdo_passes'] is None
    # The gated figure is still reported.
    assert comparison['gated_eroi'] == pytest.approx(3.75)


def test_the_unavailable_report_says_so_in_words(eroi):
    text = eroi.format_comparison(eroi.compare_models(3.75, None))
    assert 'NOT AVAILABLE' in text
    assert 'An unknown gap is not a zero gap' in text


def test_with_both_figures_the_gap_is_computed(eroi):
    comparison = eroi.compare_models(3.75, 6.48)
    assert comparison['gap_factor'] == pytest.approx(6.48 / 3.75, rel=1e-9)
    assert comparison['mdo_available'] is True


def test_disagreement_about_the_gate_is_detected(eroi):
    """The case that matters: one model passes and the other does not."""
    comparison = eroi.compare_models(3.28, 6.48)
    assert comparison['flowsheet_passes'] is False
    assert comparison['mdo_passes'] is True
    assert comparison['agree_on_gate'] is False
    assert 'DISAGREE' in eroi.format_comparison(comparison)


def test_agreement_is_also_detected(eroi):
    comparison = eroi.compare_models(3.75, 6.48)
    assert comparison['agree_on_gate'] is True
    assert 'AGREE' in eroi.format_comparison(comparison)


def test_openmdao_availability_is_checked_not_assumed(eroi):
    """Whatever the answer here, it must be a real import check."""
    assert isinstance(eroi.openmdao_is_available(), bool)
    source = (TWIN_DIR / "00_Orchestrator/eroi.py").read_text(encoding="utf-8")
    assert 'find_spec' in source


# ---------------------------------------------------------------------------
# The definition itself is untouched
# ---------------------------------------------------------------------------
def test_the_gate_threshold_is_unchanged(eroi, gates):
    assert eroi.EROI_GATE == 3.5
    assert gates.EROI_MIN == 3.5


def test_the_definition_still_excludes_solar_from_both_sides(eroi):
    streams = eroi.EnergyStreams(biocrude_W=1000.0, htl_thermal_demand_W=500.0,
                                 parasitic_electrical_W=100.0,
                                 solar_incident_W=1_000_000.0)
    result = eroi.systemic_eroi(streams, 0.0)
    assert result['eroi'] == pytest.approx(1000.0 / 600.0, rel=1e-9)
    assert result['solar_incident_W'] == 1_000_000.0
