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
    assert eroi.MEASURED_FLOWSHEET_EROI == pytest.approx(0.0328, abs=0.0005)
    assert eroi.MEASURED_MDO_EROI == pytest.approx(0.0372, abs=0.0005)


def test_the_mdo_parasitic_load_has_now_been_corrected(eroi):
    """This test used to assert the opposite, and that was the point of it.

    factory_mdo_model.py declared 150 W of pumping and 50 W of LEDs -- the
    same 200 W the flowsheet carried until the photon budget showed it needs
    ~713 kW. The correction had landed in WATERCycloreactor only. The MDO now
    derives its lighting load from biomass_rate and reports ~807 kW.

    The old constants are kept rather than deleted: the size of a correction
    is only legible if what it replaced is still written down.
    """
    assert eroi.MDO_PARASITIC_IS_STILL_ASSERTED is False
    assert eroi.MDO_ASSERTED_PARASITIC_W == 200.0
    assert eroi.MDO_DERIVED_LIGHTING_W > 800000.0
    ratio = eroi.MDO_DERIVED_LIGHTING_W / eroi.MDO_ASSERTED_PARASITIC_W
    assert ratio > 4000.0


def test_the_mdo_no_longer_declares_its_led_load_in_its_source():
    """Checked against the file, so the constant cannot go stale silently."""
    source = (TWIN_DIR / "00_Orchestrator/factory_mdo_model.py").read_text(
        encoding="utf-8")
    code = "\n".join(line for line in source.splitlines()
                     if not line.lstrip().startswith("#"))
    assert "'led_power', val=50.0" not in code
    # Pumping is not set by the photon budget, so it is still declared.
    assert "'pump_power'" in code


def test_the_models_are_now_comparable(eroi):
    comparison = eroi.compare_models(0.0328, 0.0372)
    assert comparison['models_are_comparable'] is True
    assert comparison['incomparable_because'] is None
    text = eroi.format_comparison(comparison)
    assert 'NOT COMPARABLE' not in text


def test_the_remaining_gap_is_small_and_is_the_honest_one(eroi):
    """Two models answering different questions SHOULD differ a little.

    What they should not do is differ by two orders of magnitude, which is
    what a declared 200 W was producing.
    """
    comparison = eroi.compare_models(eroi.MEASURED_FLOWSHEET_EROI,
                                     eroi.MEASURED_MDO_EROI)
    assert 1.0 < comparison['gap_factor'] < 1.2
    # And they still agree on the verdict: both fail.
    assert comparison['flowsheet_passes'] is False
    assert comparison['mdo_passes'] is False
    assert comparison['agree_on_gate'] is True


def test_the_setpoints_differ_which_is_the_whole_reason(eroi):
    """Same equations, different place of evaluation."""
    assert eroi.FLOWSHEET_SETPOINTS != eroi.MDO_OPTIMAL_SETPOINTS
    for key in eroi.FLOWSHEET_SETPOINTS:
        assert key in eroi.MDO_OPTIMAL_SETPOINTS


def test_the_mdo_optimum_sits_on_two_of_three_bounds(eroi):
    """Which is why it is not a design, and the MDO says so itself.

    Which two changed when the photocatalytic CO stream was sized:
    led_frequency came off its lower bound and pyrolysis_temp went onto its
    upper one. Two of three either way.
    """
    assert len(eroi.MDO_BOUNDARY_VARIABLES) == 2
    assert 'htl_temp' in eroi.MDO_BOUNDARY_VARIABLES
    assert 'pyrolysis_temp' in eroi.MDO_BOUNDARY_VARIABLES
    # htl_temp moved from its LOWER bound to its UPPER one when the parasitic
    # load was derived. Still pinned, and still not a design.
    assert eroi.MDO_OPTIMAL_SETPOINTS['htl_temp_C'] == 350.0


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
                                             abs=0.0005)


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
    comparison = eroi.compare_models(0.0328, None)
    assert comparison['mdo_available'] is False
    assert comparison['mdo_eroi'] is None
    assert comparison['gap_factor'] is None
    assert comparison['agree_on_gate'] is None
    assert comparison['mdo_passes'] is None
    # The gated figure is still reported.
    assert comparison['gated_eroi'] == pytest.approx(0.0328)


def test_the_unavailable_report_says_so_in_words(eroi):
    text = eroi.format_comparison(eroi.compare_models(0.0328, None))
    assert 'NOT AVAILABLE' in text
    assert 'An unknown gap is not a zero gap' in text


def test_with_both_figures_the_gap_is_computed(eroi):
    comparison = eroi.compare_models(0.0328, 0.0372)
    assert comparison['gap_factor'] == pytest.approx(0.0372 / 0.0328, rel=1e-9)
    assert comparison['mdo_available'] is True


def test_disagreement_about_the_gate_is_detected(eroi):
    """The case that matters: one model passes and the other does not."""
    comparison = eroi.compare_models(3.28, 6.48)  # historical pair
    assert comparison['flowsheet_passes'] is False
    assert comparison['mdo_passes'] is True
    assert comparison['agree_on_gate'] is False
    assert 'DISAGREE' in eroi.format_comparison(comparison)


def test_agreement_is_also_detected(eroi):
    """Today both FAIL, which is agreement of the less comfortable kind."""
    comparison = eroi.compare_models(0.0328, 0.0372)
    assert comparison['flowsheet_passes'] is False
    assert comparison['mdo_passes'] is False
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
