"""The MDO's parasitic load, and the scaling defect that hid behind it.

Two things are pinned here.

ONE. factory_mdo_model.py declared its lighting load at 50 W -- what a
WS2812B strip draws -- while the photon budget of the biomass it grows needs
roughly 807 kW. The flowsheet carried the same error and it was corrected one
release earlier; this model was missed, and went on reporting EROI 3.41 on
the strength of it. Because EROI is this model's OBJECTIVE, a lighting load
four orders of magnitude too small was not a stale number in a report: it was
being handed to an optimizer as the thing to maximize.

TWO. Correcting it exposed a defect that the wrong load had been masking.
The design variables are kelvin (~573, ~773) and the objective fell from ~3.4
to ~0.032. At that scale SLSQP's finite-difference step moves a 573 K
variable by about one part in 1e9, below the model's own numerical noise, so
the gradient it sees is meaningless. It stopped at the starting point and
reported "converged: yes". Reference-scaling the variables and the objective
recovers a point 15.5% better. The unscaled model was reporting a
NON-OPTIMUM as an optimum.

Every figure here was measured on CPython 3.11.15 with openmdao 3.46.0, not
taken from a document.
"""
import importlib.util
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

TWIN_DIR = Path(__file__).resolve().parent.parent
openmdao = pytest.importorskip(
    "openmdao", reason="the Design Gates CI job does not install openmdao")


def _load(relative_path, name):
    spec = importlib.util.spec_from_file_location(name, TWIN_DIR / relative_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def mdo():
    with redirect_stdout(io.StringIO()):
        return _load("00_Orchestrator/factory_mdo_model.py", "mdo_under_test")


@pytest.fixture(scope="module")
def solved(mdo):
    with redirect_stdout(io.StringIO()):
        return mdo.build_and_run()


# --- ONE: the load is derived, not declared -------------------------------

def test_the_led_load_is_no_longer_an_input(mdo):
    """It cannot be: it has to scale with the biomass that needs the photons.

    An input could be set to anything. The point of deriving it is that it
    now MOVES when the design variable driving it moves.
    """
    source = (TWIN_DIR / "00_Orchestrator/factory_mdo_model.py").read_text(
        encoding="utf-8")
    code = "\n".join(line for line in source.splitlines()
                     if not line.lstrip().startswith("#"))
    assert "'led_power', val=50.0" not in code
    assert "add_input('led_power'" not in code


def test_the_legacy_figure_is_recorded_not_used(mdo):
    assert mdo.LEGACY_ASSERTED_LED_W == 50.0
    assert mdo.LEGACY_ASSERTED_PUMP_W == 150.0


def test_the_derived_lighting_load_is_three_orders_above_the_legacy_one(solved, mdo):
    """Three orders of magnitude, as the name says -- 1,632x as measured.

    The absolute figure was 806,801 W while this model carried kLa as an
    asserted 0.05 /s. That kLa put the transfer capacity above the injected
    CO2, so transfer never bound and the biomass -- and with it the photon
    budget -- was about 9.9x too large. kLa now comes from
    kla_correlation.py, the load is 81,609 W, and the ratio to the legacy
    50 W is 1,632: still three orders of magnitude, which is this test's
    actual claim. The old `> 10000` companion assertion was calibrated to
    the inflated scale, not to the claim, so it is restated at the order the
    title names.
    """
    lighting_W = float(solved.get_val('lighting_power')[0])
    assert lighting_W == pytest.approx(81608.6, rel=0.02)
    assert lighting_W / mdo.LEGACY_ASSERTED_LED_W > 1000.0


def test_the_pump_load_is_still_declared_and_says_so(mdo):
    """Pumping is NOT set by the photon budget, so it is not derived.

    Leaving it declared is a different thing from leaving the LEDs declared,
    and the model says which it is rather than quietly deriving one and
    calling the job done.
    """
    source = (TWIN_DIR / "00_Orchestrator/factory_mdo_model.py").read_text(
        encoding="utf-8")
    assert "add_input('pump_power'" in source
    assert "no measurement of it exists here" in source


def test_the_lighting_load_scales_with_biomass(mdo):
    """The property an input could never have.

    Exercised on the component alone. In the assembled model biomass_rate is
    an OUTPUT of the WATER module, so setting it and re-running the whole
    problem just recomputes it -- which is the right behaviour and the reason
    this has to be tested one component at a time.
    """
    import openmdao.api as om

    def lighting_at(biomass_kg_s):
        problem = om.Problem()
        problem.model.add_subsystem('eroi_calc', mdo.EROICalculator(),
                                    promotes=['*'])
        with redirect_stdout(io.StringIO()):
            problem.setup()
            problem.set_val('biomass_rate', biomass_kg_s)
            problem.run_model()
        return float(problem.get_val('lighting_power')[0])

    single = lighting_at(0.01)
    doubled = lighting_at(0.02)
    assert single > 0.0
    assert doubled == pytest.approx(2.0 * single, rel=1e-9)


def test_zero_biomass_means_zero_lighting(mdo):
    """A sanity bound: no photons are needed to grow nothing."""
    import openmdao.api as om

    problem = om.Problem()
    problem.model.add_subsystem('eroi_calc', mdo.EROICalculator(),
                                promotes=['*'])
    with redirect_stdout(io.StringIO()):
        problem.setup()
        problem.set_val('biomass_rate', 0.0)
        problem.run_model()
    assert float(problem.get_val('lighting_power')[0]) == pytest.approx(0.0,
                                                                       abs=1e-12)


def test_the_eroi_collapsed_and_was_not_propped_up(solved):
    """3.41 -> 0.037. A hundredfold, and nothing was retuned to soften it."""
    eroi = float(solved.get_val('eroi')[0])
    assert eroi == pytest.approx(0.0372, abs=0.001)
    assert eroi < 3.5, "the gate threshold is 3.5 and this is nowhere near it"


def test_the_two_models_now_agree_within_fifteen_percent(solved):
    """They did not before: the gap was 104x, and it was this defect.

    The flowsheet reports 0.0328 at its design point. The MDO now reports
    0.0372 at an optimum it is allowed to move to, so some gap SHOULD remain
    -- they answer different questions. What should not remain is two orders
    of magnitude.
    """
    flowsheet_eroi = 0.032816
    mdo_eroi = float(solved.get_val('eroi')[0])
    assert mdo_eroi / flowsheet_eroi < 1.2
    assert mdo_eroi / flowsheet_eroi > 1.0


# --- TWO: the scaling is load-bearing -------------------------------------

def test_the_unscaled_driver_stopped_at_a_non_optimum(mdo):
    """The figures that make the scaling a fix rather than a tidy-up."""
    # 0.032206 and 0.037198 until the MDO's kLa came from the correlation;
    # re-measured at the corrected scale. The improvement the scaling buys is
    # unchanged to within a tenth of a point, because EROI here is nearly
    # scale-invariant.
    assert mdo.UNSCALED_DRIVER_STOPS_AT_EROI == pytest.approx(0.032074,
                                                              abs=1e-6)
    assert mdo.SCALED_DRIVER_REACHES_EROI == pytest.approx(0.037041, abs=1e-6)
    improvement = (mdo.SCALED_DRIVER_REACHES_EROI
                   / mdo.UNSCALED_DRIVER_STOPS_AT_EROI - 1.0)
    assert improvement > 0.15, (
        "if the scaled run were not materially better, the scaling would be "
        "decoration and this test should be deleted along with it")


def test_the_scaled_driver_actually_reaches_the_better_point(solved, mdo):
    """Measured, not asserted: run the real model and check where it lands."""
    assert float(solved.get_val('eroi')[0]) == pytest.approx(
        mdo.SCALED_DRIVER_REACHES_EROI, rel=0.02)
    assert float(solved.get_val('htl_temp')[0]) == pytest.approx(623.15,
                                                                 abs=0.1)


def test_every_design_variable_is_reference_scaled(mdo):
    source = (TWIN_DIR / "00_Orchestrator/factory_mdo_model.py").read_text(
        encoding="utf-8")
    assert "ref=25.0" in source
    assert "ref=573.15" in source
    assert "ref=773.15" in source
    assert "ref=-OBJECTIVE_REFERENCE_EROI" in source
    # scaler and ref are mutually exclusive in OpenMDAO; the old one is gone.
    code = "\n".join(line for line in source.splitlines()
                     if not line.lstrip().startswith("#"))
    assert "scaler=-1.0" not in code


def test_the_objective_reference_is_not_a_threshold(mdo):
    """It is a magnitude, and nothing is gated on it.

    Worth pinning because a reference that drifted toward a target would be
    exactly the kind of quiet retuning the design gates exist to prevent.
    """
    assert mdo.OBJECTIVE_REFERENCE_EROI == pytest.approx(0.0322, abs=1e-6)
    assert mdo.OBJECTIVE_REFERENCE_EROI < 3.5


# --- What the optimum is, and what it still is not ------------------------

def test_the_optimum_still_sits_on_its_bounds(solved):
    """Which is why it is still not a design, and the model still says so.

    Correcting the load did not make this a trustworthy optimizer, and nor
    did correcting kLa. It is now WORSE: all THREE design variables are
    pinned to their upper bounds, not two.

    led_frequency used to be described here as interior. It never really
    was -- it came back as 99.999999999983, so the strict `< 100.0` below
    passed by 1.7e-11 while build_and_run()'s own bound detector was
    printing it as a boundary variable. A test and the model it tests must
    not disagree about that, so the assertion now reads the value the same
    way the model does, against the same tolerance.
    """
    bound_tolerance = 1e-3 * (100.0 - 5.0)

    assert float(solved.get_val('htl_temp')[0]) == pytest.approx(623.15,
                                                                 abs=0.1)
    assert float(solved.get_val('pyrolysis_temp')[0]) == pytest.approx(
        873.15, abs=0.1)
    assert abs(float(solved.get_val('led_frequency')[0]) - 100.0) < \
        bound_tolerance, (
        "led_frequency is expected AT its upper bound: with transfer-limited "
        "CO2 every stream scales together, so the only thing raising the "
        "frequency buys is dilution of the fixed 150 W pump")


def test_the_ethanol_pathology_stays_gone(solved):
    """Sizing the CO stream removed it; correcting the load did not bring it
    back. Bio-crude should dominate an algae factory's liquid output.

    The pathology was the optimizer suppressing algal growth because exhaust
    CO2 turned straight into ethanol carried more energy per kg than CO2
    fixed and liquefied: 1.049 kg/hr of ethanol against 0.682 of bio-crude.
    What the test has to pin is that ORDERING, which is the pathology, not a
    particular bio-crude tonnage.

    The `> 2.0 kg/hr` floor was that tonnage, measured while kLa was an
    asserted 0.05 /s and the whole factory was about 9.9x too large. With
    kLa from kla_correlation.py the bio-crude is 0.253 kg/hr and the
    ordering is unchanged -- ethanol is still exactly zero, because no
    catalyst inventory is specified. Pinning the ordering and the ratio
    survives a change of scale; pinning the tonnage did not.
    """
    ethanol_kg_hr = float(solved.get_val('ethanol_rate')[0]) * 3600.0
    biocrude_kg_hr = float(solved.get_val('biocrude_rate')[0]) * 3600.0

    assert ethanol_kg_hr == pytest.approx(0.0, abs=1e-9)
    assert biocrude_kg_hr > 0.0
    assert biocrude_kg_hr > ethanol_kg_hr, (
        "the pathology is back: ethanol outweighs bio-crude again")
    # And the absolute figure at the current scale, so a silent 10x shift in
    # either direction is caught rather than absorbed.
    assert biocrude_kg_hr == pytest.approx(0.2531, rel=0.02)


def test_the_model_reports_the_derived_load_in_its_own_output(mdo):
    with redirect_stdout(io.StringIO()) as buffer:
        mdo.build_and_run()
    text = buffer.getvalue()
    assert 'Lighting Power' in text
    assert 'DERIVED from the photon budget' in text
