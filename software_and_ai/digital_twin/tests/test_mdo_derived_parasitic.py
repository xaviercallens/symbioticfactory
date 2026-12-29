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


def test_the_lighting_load_the_legacy_50_W_could_never_have_delivered(solved,
                                                                     mdo):
    """The 50 W was short by three orders -- of the factory it was declared for.

    This test has been re-anchored twice and the reason is worth stating,
    because the naive form of it now gives a misleading answer. The ratio
    lighting/50 W was 16,136 while kLa was an asserted 0.05 /s (806,801 W),
    1,632 once kLa came from the correlation (81,609 W), and is 6.6 now that
    the reactor volume sets a biological ceiling as well (328.3 W). Read
    today, 6.6x looks like a 50 W array that was nearly right. It was not:
    the load is per kg of dry biomass, and the biomass has since fallen
    2174x * 292x. What was wrong with the 50 W was never its magnitude in
    isolation -- it was that a CONSTANT cannot be a photon budget.

    So the claim is pinned where it is scale-free: against the biomass this
    model CLAIMED when the 50 W stood beside it.
    """
    lighting_W = float(solved.get_val('lighting_power')[0])
    biomass_dry_kg_hr = (float(solved.get_val('biomass_rate')[0]) * 3600.0
                         * mdo.DRY_FRACTION_OF_WET_BIOMASS)
    assert lighting_W == pytest.approx(328.28, rel=0.02)

    # W per kg/hr of dry biomass: a property of the photon budget, not of
    # the reactor's size, and the same for both system models.
    specific_W_per_kg_hr = lighting_W / biomass_dry_kg_hr
    assert specific_W_per_kg_hr == pytest.approx(112847.2, rel=0.01)

    # The biomass this model reported when 50 W was its declared LED load.
    legacy_claimed_dry_kg_hr = 7.1497
    load_the_claim_required_W = (legacy_claimed_dry_kg_hr
                                 * specific_W_per_kg_hr)
    assert (load_the_claim_required_W / mdo.LEGACY_ASSERTED_LED_W
            > 1000.0), "three orders is the claim, and it is unchanged"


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
    """3.41 -> 0.0256. A hundredfold, and nothing was retuned to soften it.

    0.0372 until the reactor volume began setting a biological ceiling here
    as well as in the flowsheet. Unlike the two corrections before it, this
    one MOVED the objective -- down 31% -- because it shrank the biomass
    without shrinking the 150 W pump.
    """
    eroi = float(solved.get_val('eroi')[0])
    assert eroi == pytest.approx(0.0256, abs=0.001)
    assert eroi < 3.5, "the gate threshold is 3.5 and this is nowhere near it"


def test_the_two_models_now_agree_within_fifteen_percent(solved):
    """They did not before: the gap was 104x, and it was this defect.

    The fifteen per cent in the name is NOT relaxed here, and the way to
    keep it honest is to compare like with like. The two models differ in
    exactly one accounted term: this one carries a separate 150 W pump,
    while the flowsheet's auxiliary load factor already subsumes pumping,
    so adding it there would double-count. That term was negligible while
    the biomass was 292x larger and it is 31% of the energy input now, so
    comparing the raw figures today measures the pump, not the models.

    With the pump removed the MDO reports 0.037108 against the flowsheet's
    0.032744: 13.3% apart, inside fifteen per cent, and the residue is the
    optimum the MDO is allowed to move to. Isolating the one known
    difference is a sharper test than widening a tolerance around it.
    """
    flowsheet_eroi = 0.032744
    mdo_eroi = float(solved.get_val('eroi')[0])

    # Raw, with the pump: the MDO is now BELOW the flowsheet, which the raw
    # comparison would read as disagreement.
    assert mdo_eroi < flowsheet_eroi

    solved.set_val('eroi_calc.pump_power', 0.0)
    solved.run_model()
    comparable = float(solved.get_val('eroi')[0])
    solved.set_val('eroi_calc.pump_power', 150.0)
    solved.run_model()

    assert comparable == pytest.approx(0.037108, rel=0.01)
    assert comparable / flowsheet_eroi < 1.15
    assert comparable / flowsheet_eroi > 1.0
    # And the pump alone accounts for the whole of the raw discrepancy.
    assert comparable > mdo_eroi


# --- TWO: the scaling is load-bearing -------------------------------------

def test_the_unscaled_driver_stopped_at_a_non_optimum(mdo):
    """The figures that make the scaling a fix rather than a tidy-up."""
    # 0.032206 / 0.037198 with kLa asserted; 0.032074 / 0.037041 with kLa
    # from the correlation; 0.022144 / 0.025583 now that the reactor volume
    # sets a biological ceiling too. Re-measured each time, never adjusted to
    # keep the improvement above the floor below.
    assert mdo.UNSCALED_DRIVER_STOPS_AT_EROI == pytest.approx(0.022144,
                                                              abs=1e-6)
    assert mdo.SCALED_DRIVER_REACHES_EROI == pytest.approx(0.025583, abs=1e-6)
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

    Three corrections in, this optimizer has never become trustworthy, and
    the shape of its failure keeps changing. Two design variables on a bound
    before the load was derived; all three once kLa came from the
    correlation; and now ONE on a bound, which is not an improvement:

      * htl_temp   AT its upper bound (623.15 K, 350 C);
      * led_frequency  INERT. Not interior -- it has no gradient at all,
        because the biomass is set by the growth correlation in this volume
        and that correlation does not depend on the frequency. It stays
        wherever it started. test_digital_twin.py pins the zero derivative.
      * pyrolysis_temp  genuinely interior, at about 871.1 K (598 C), two
        degrees inside its 873.15 K bound.

    So one of three variables is actually being optimised. A test that
    asserted three bounds would now be asserting the previous model's
    behaviour, and one that asserted a clean interior optimum would be
    asserting something this model has never produced.
    """
    led_span = 100.0 - 5.0
    pyro_span = 873.15 - 673.15

    assert float(solved.get_val('htl_temp')[0]) == pytest.approx(623.15,
                                                                 abs=0.1)

    # Inert, so it never left its initial value. Pinned as an equality, not
    # as 'somewhere in the interior', because a variable that cannot move is
    # a stronger statement than one that happens not to be at a limit.
    assert float(solved.get_val('led_frequency')[0]) == pytest.approx(
        25.0, abs=1e-3 * led_span)

    # Interior: off BOTH of its bounds by more than the model's own
    # boundary tolerance.
    pyrolysis = float(solved.get_val('pyrolysis_temp')[0])
    assert abs(pyrolysis - 873.15) > 1e-3 * pyro_span, (
        "pyrolysis_temp is at its upper bound again; it was interior at "
        "871.1 K when this was last measured")
    assert abs(pyrolysis - 673.15) > 1e-3 * pyro_span
    assert pyrolysis == pytest.approx(871.14, abs=0.5)


def test_the_ethanol_pathology_stays_gone(solved):
    """Sizing the CO stream removed it; correcting the load did not bring it
    back. Bio-crude should dominate an algae factory's liquid output.

    The pathology was the optimizer suppressing algal growth because exhaust
    CO2 turned straight into ethanol carried more energy per kg than CO2
    fixed and liquefied: 1.049 kg/hr of ethanol against 0.682 of bio-crude.
    What the test has to pin is that ORDERING, which is the pathology, not a
    particular bio-crude tonnage.

    The `> 2.0 kg/hr` floor was that tonnage, measured while kLa was an
    asserted 0.05 /s and the whole factory was about 9.9x too large. It fell
    to 0.253 kg/hr with kLa from kla_correlation.py and to 0.00101 kg/hr
    once the reactor volume set a biological ceiling; through all three the
    ordering is unchanged, and ethanol is still exactly zero, because no
    catalyst inventory is specified. Pinning the ordering survives a change
    of scale; pinning the tonnage did not, which is why the absolute figure
    below sits beside the ordering rather than standing in for it.
    """
    ethanol_kg_hr = float(solved.get_val('ethanol_rate')[0]) * 3600.0
    biocrude_kg_hr = float(solved.get_val('biocrude_rate')[0]) * 3600.0

    assert ethanol_kg_hr == pytest.approx(0.0, abs=1e-9)
    assert biocrude_kg_hr > 0.0
    assert biocrude_kg_hr > ethanol_kg_hr, (
        "the pathology is back: ethanol outweighs bio-crude again")
    # And the absolute figure at the current scale, so a silent 10x shift in
    # either direction is caught rather than absorbed.
    assert biocrude_kg_hr == pytest.approx(0.0010086, rel=0.02)


def test_the_model_reports_the_derived_load_in_its_own_output(mdo):
    with redirect_stdout(io.StringIO()) as buffer:
        mdo.build_and_run()
    text = buffer.getvalue()
    assert 'Lighting Power' in text
    assert 'DERIVED from the photon budget' in text
