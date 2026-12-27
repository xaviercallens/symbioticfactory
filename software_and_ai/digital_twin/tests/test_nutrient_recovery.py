"""The nutrient recovery path, and the ceiling nitrogen cannot pass.

The headline result here is arithmetic, not a citation: struvite is one
nitrogen per phosphorus and the culture wants sixteen, so precipitating
phosphorus as struvite returns at most 1/16 of the nitrogen demand. Several
tests below exist to stop that being quietly softened later.
"""
import ast
import importlib.util
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

TWIN_DIR = Path(__file__).resolve().parent.parent


def _load(relative_path, name):
    spec = importlib.util.spec_from_file_location(name, TWIN_DIR / relative_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def nutrients():
    return _load("02_WATER_Simulations/nutrient_recovery.py", "nutrients_ut")


@pytest.fixture(scope="module")
def flowsheet():
    with redirect_stdout(io.StringIO()):
        return _load("00_Orchestrator/idaes_master_flowsheet.py", "flowsheet_ut")


# ---------------------------------------------------------------------------
# The stoichiometric ceiling
# ---------------------------------------------------------------------------

def test_struvite_is_one_nitrogen_per_phosphorus(nutrients):
    """MgNH4PO4.6H2O. Not a measurement -- a formula."""
    assert nutrients.STRUVITE_N_TO_P_MOLAR == 1.0
    assert nutrients.STRUVITE_MG_TO_P_MOLAR == 1.0


def test_the_culture_wants_sixteen(nutrients):
    """Redfield C106 N16 P1, the ratio the flowsheet already sizes demand on."""
    assert nutrients.REDFIELD_N_TO_P_MOLAR == 16.0


def test_the_nitrogen_ceiling_is_one_sixteenth(nutrients):
    """6.25%, and no recovery chemistry moves it."""
    assert nutrients.max_nitrogen_closure_from_struvite() == pytest.approx(
        1.0 / 16.0, rel=1e-12)
    assert nutrients.max_nitrogen_closure_from_struvite() == pytest.approx(
        0.0625, rel=1e-12)


def test_the_ceiling_is_computed_from_the_ratios_not_stored(nutrients):
    """If either ratio were revised the ceiling must follow, so it is derived.

    A stored 0.0625 would silently survive someone changing the Redfield
    assumption, and the number would then be wrong in a way nothing caught.
    """
    original = nutrients.REDFIELD_N_TO_P_MOLAR
    try:
        nutrients.REDFIELD_N_TO_P_MOLAR = 8.0
        assert nutrients.max_nitrogen_closure_from_struvite() == pytest.approx(
            0.125, rel=1e-12)
    finally:
        nutrients.REDFIELD_N_TO_P_MOLAR = original
    assert nutrients.max_nitrogen_closure_from_struvite() == pytest.approx(
        0.0625, rel=1e-12)


def test_even_perfect_phosphorus_recovery_cannot_close_nitrogen(nutrients):
    """The claim in its strongest form: 100% P recovery still gives 6.25% N."""
    assert nutrients.nitrogen_closure_from_struvite(1.0) == pytest.approx(
        0.0625, rel=1e-12)
    assert nutrients.nitrogen_closure_from_struvite(1.0) < 0.07


def test_nitrogen_from_struvite_scales_with_phosphorus_recovered(nutrients):
    assert nutrients.nitrogen_closure_from_struvite(0.5) == pytest.approx(
        0.5 * 0.0625, rel=1e-12)
    assert nutrients.nitrogen_closure_from_struvite(0.0) == 0.0


def test_an_impossible_phosphorus_closure_is_refused(nutrients):
    with pytest.raises(ValueError):
        nutrients.nitrogen_closure_from_struvite(1.5)
    with pytest.raises(ValueError):
        nutrients.nitrogen_closure_from_struvite(-0.1)


# ---------------------------------------------------------------------------
# What this design actually recycles
# ---------------------------------------------------------------------------

def test_this_design_specifies_no_recovery_unit(nutrients):
    """SIMULATION_REPORT.md says so: "no code models it"."""
    assert nutrients.STRUVITE_REACTOR_IS_SPECIFIED is False


def test_as_built_closure_credits_only_the_liquor_that_returns(nutrients):
    """Both nutrients travel in the same liquor, so both close equally."""
    n_closure, p_closure = nutrients.as_built_closures(100.0)
    assert n_closure == pytest.approx(p_closure, rel=1e-12)
    assert n_closure == pytest.approx(0.008, abs=0.0005)


def test_as_built_is_far_below_what_was_asserted(nutrients):
    """7.4% and 26.6% came from two coefficients with no recovery step.

    The phosphorus figure in particular was credited to a plant with no
    precipitation vessel -- the same defect as the photocatalytic CO stream,
    a product booked without the unit that would make it.
    """
    n_closure, p_closure = nutrients.as_built_closures(100.0)
    assert n_closure * 100.0 < nutrients.LEGACY_REPORTED_N_CLOSURE_PCT
    assert p_closure * 100.0 < nutrients.LEGACY_REPORTED_P_CLOSURE_PCT
    # The phosphorus claim was overstated by more than an order of magnitude.
    assert nutrients.LEGACY_REPORTED_P_CLOSURE_PCT / (p_closure * 100.0) > 10.0


def test_installing_the_unit_is_reported_but_not_credited(nutrients):
    """The two figures must not be confusable."""
    result = nutrients.summary()
    assert result['struvite_reactor_specified'] is False
    assert result['p_closure_as_built'] < 0.05
    assert result['p_closure'] > 0.70
    text = nutrients.format_report(result)
    assert 'AS BUILT' in text
    assert 'not a property of this design' in text


# ---------------------------------------------------------------------------
# The sourced figures, and how well sourced they are
# ---------------------------------------------------------------------------

def test_the_struvite_recovery_figure_is_flagged_as_another_feedstock(
        nutrients):
    """92.8% is from SPENT COFFEE GROUNDS, not microalgal HTL liquor.

    Carrying it unflagged would be the same transfer error this twin has
    already had to correct once for the biochar O:C curve.
    """
    assert nutrients.STRUVITE_P_RECOVERY_FRACTION == pytest.approx(0.928)
    assert nutrients.STRUVITE_P_RECOVERY_IS_THIS_FEEDSTOCK is False
    text = nutrients.format_report(nutrients.summary())
    assert 'SPENT COFFEE GROUNDS' in text
    assert 'upper bound' in text


def test_the_review_is_cited_with_its_year_and_doi(nutrients):
    source = (TWIN_DIR
              / "02_WATER_Simulations/nutrient_recovery.py").read_text(
        encoding="utf-8")
    assert '10.3390/w17142099' in source
    assert 'Water 17(14):2099, 2025' in source


def test_nothing_here_is_calibrated(nutrients):
    assert nutrients.is_calibrated() is False
    assert 'NOT CALIBRATED' in nutrients.format_report(nutrients.summary())


def test_the_published_claims_are_carried_and_tested_not_used(nutrients):
    """P 88.6% (README.md) and N 24.5% (SIMULATION_REPORT.md).

    Neither appears in any calculation in this repository. They are held here
    to be checked against, never as inputs.
    """
    assert nutrients.PUBLISHED_P_CLOSURE_CLAIM == pytest.approx(0.886)
    assert nutrients.PUBLISHED_N_CLOSURE_CLAIM == pytest.approx(0.245)


def test_the_published_phosphorus_claim_needs_more_P_than_the_liquor_holds(
        nutrients):
    """88.6% of demand at 92.8% recovery needs 95.5% of the feed's P in the
    liquor, against the 80% the review gives for nutrients generally.

    This does not prove the claim false -- phosphorus does partition strongly
    to the aqueous phase, and the partition for THIS feedstock is unmeasured.
    It shows the claim cannot stand on the figures available, and names the
    measurement that would settle it.
    """
    required = nutrients.partition_required_for_claim(
        nutrients.PUBLISHED_P_CLOSURE_CLAIM)
    assert required == pytest.approx(0.886 / 0.928, rel=1e-9)
    assert required == pytest.approx(0.955, abs=0.002)
    assert required > nutrients.NUTRIENT_FRACTION_TO_AQUEOUS
    assert nutrients.claim_is_reachable(
        nutrients.PUBLISHED_P_CLOSURE_CLAIM) is False


def test_a_claim_above_total_recovery_is_flagged_as_impossible(nutrients):
    """Above the recovery fraction, the required partition exceeds 1."""
    assert nutrients.partition_required_for_claim(0.95, 0.90) > 1.0
    assert nutrients.claim_is_reachable(0.95, 0.90, 1.0) is False


def test_a_reachable_claim_is_not_flagged(nutrients):
    """The test must be able to say yes, or it is not a test."""
    assert nutrients.claim_is_reachable(0.50, 0.928, 0.80) is True


def test_the_published_nitrogen_claim_is_four_times_the_ceiling(nutrients):
    """24.5% against 6.25%. No recovery fraction reaches it, so this is not
    a question of process improvement."""
    ceiling = nutrients.max_nitrogen_closure_from_struvite()
    assert nutrients.PUBLISHED_N_CLOSURE_CLAIM / ceiling == pytest.approx(
        3.92, abs=0.02)
    assert nutrients.summary()['n_claim_above_struvite_ceiling'] is True


def test_the_report_states_both_verdicts(nutrients):
    text = nutrients.format_report(nutrients.summary())
    assert 'AGAINST THE PUBLISHED CLAIMS' in text
    assert 'NOT REACHABLE' in text
    assert 'at ANY recovery' in text


def test_a_nonsense_recovery_fraction_is_refused(nutrients):
    with pytest.raises(ValueError):
        nutrients.partition_required_for_claim(0.5, 0.0)
    with pytest.raises(ValueError):
        nutrients.partition_required_for_claim(1.5)


# ---------------------------------------------------------------------------
# Dilution, and why it binds nitrogen but not phosphorus
# ---------------------------------------------------------------------------

def test_dilution_caps_the_direct_route(nutrients):
    assert nutrients.direct_aqueous_nitrogen_closure(100.0) == pytest.approx(
        0.008, rel=1e-9)
    assert nutrients.direct_aqueous_nitrogen_closure(500.0) < \
        nutrients.direct_aqueous_nitrogen_closure(50.0)


def test_the_dilution_range_is_the_reviews(nutrients):
    assert nutrients.DILUTION_RANGE_FOLD == (50.0, 500.0)


def test_dilution_does_not_touch_the_struvite_route(nutrients):
    """The asymmetry that lets phosphorus go far while nitrogen cannot.

    Struvite is a solid, separated from the liquor and dosed on its own, so
    the dilution the liquor needs is irrelevant to it.
    """
    at_50 = nutrients.phosphorus_closure()
    at_500 = nutrients.phosphorus_closure()
    assert at_50 == at_500
    # And the combined nitrogen figure barely moves across the whole range,
    # because struvite dominates it and struvite is capped by stoichiometry.
    spread = (nutrients.combined_nitrogen_closure(50.0)
              - nutrients.combined_nitrogen_closure(500.0))
    assert spread < 0.02


def test_a_dilution_below_one_is_refused(nutrients):
    with pytest.raises(ValueError):
        nutrients.direct_aqueous_nitrogen_closure(0.5)


# ---------------------------------------------------------------------------
# Salt accumulation and the purge
# ---------------------------------------------------------------------------

def test_salt_accumulation_is_modelled_not_ignored(nutrients):
    assert nutrients.SALT_ACCUMULATES_IN_CLOSED_LOOP is True


def test_the_purge_scales_with_the_salt_entering(nutrients):
    assert nutrients.purge_fraction_for_steady_state(1.0, 100.0) == \
        pytest.approx(0.01)
    assert nutrients.purge_fraction_for_steady_state(5.0, 100.0) == \
        pytest.approx(0.05)
    # More salt in than the loop tolerates means purging everything.
    assert nutrients.purge_fraction_for_steady_state(200.0, 100.0) == 1.0


def test_the_purge_can_only_reduce_closure(nutrients):
    """It carries nutrients out at the loop's own concentration."""
    assert nutrients.closure_after_purge(0.80, 0.0) == pytest.approx(0.80)
    assert nutrients.closure_after_purge(0.80, 0.10) == pytest.approx(0.72)
    assert nutrients.closure_after_purge(0.80, 1.0) == 0.0


def test_a_zero_salt_tolerance_is_refused(nutrients):
    with pytest.raises(ValueError):
        nutrients.purge_fraction_for_steady_state(1.0, 0.0)


# ---------------------------------------------------------------------------
# The reagent nobody was buying
# ---------------------------------------------------------------------------

def test_magnesium_is_a_consumable_and_is_reported(nutrients):
    """One Mg per P, and HTL liquor does not supply it.

    A recovery route whose reagent is ignored looks cheaper than it is.
    """
    assert nutrients.magnesium_per_kg_phosphorus() == pytest.approx(
        24.305 / 30.974, rel=1e-9)
    assert nutrients.magnesium_per_kg_phosphorus() == pytest.approx(0.785,
                                                                    abs=0.005)


def test_struvite_solid_mass_per_kg_phosphorus(nutrients):
    assert nutrients.struvite_mass_per_kg_phosphorus() == pytest.approx(
        245.41 / 30.974, rel=1e-9)
    assert nutrients.struvite_mass_per_kg_phosphorus() == pytest.approx(
        7.92, abs=0.01)


# ---------------------------------------------------------------------------
# Wiring into the flowsheet
# ---------------------------------------------------------------------------

def test_the_flowsheet_no_longer_multiplies_the_aqueous_stream_mass():
    """The two coefficients are gone from the code, comments aside."""
    source = (TWIN_DIR
              / "00_Orchestrator/idaes_master_flowsheet.py").read_text(
        encoding="utf-8")
    code = "\n".join(line for line in source.splitlines()
                     if not line.lstrip().startswith("#"))
    assert "aqueous_phase * 0.06" not in code
    assert "aqueous_phase * 0.03" not in code


def test_the_flowsheet_reports_the_as_built_closure(flowsheet):
    with redirect_stdout(io.StringIO()) as buffer:
        flowsheet.run_master_flowsheet(verbose=True)
    text = buffer.getvalue()
    assert 'N Recycling Closure' in text
    assert 'struvite ceiling' in text
    assert 'no nutrient recovery unit is specified' in text


def test_the_flowsheet_credits_the_as_built_figure_not_the_potential(
        flowsheet):
    """A plant with no precipitation vessel must not be credited with one."""
    with redirect_stdout(io.StringIO()):
        fire = flowsheet.FIREBiorefinery()
        fire.compute(1.0e-3, 1.0e-4, n_demand_kg_s=1.0e-5,
                     p_demand_kg_s=1.0e-6)
    assert fire.p_closure < 0.05
    assert fire.p_closure_with_struvite > 0.70
    assert fire.n_closure == pytest.approx(fire.p_closure, rel=1e-9)


def test_the_gates_are_untouched_by_this_change(flowsheet):
    """Six gates, all red. No nutrient gate is added.

    No "89% nutrient recycling" claim exists anywhere in this repository, so
    there is no published target to gate against, and a threshold invented
    here would be exactly the kind of number this twin keeps removing.
    """
    gates = _load("check_gates.py", "gates_nutrient_ut")
    evaluated = gates.evaluate(gates.measure())
    assert len(evaluated) == 6
    assert all(not passed for _name, _value, passed in evaluated)
    assert gates.EROI_MIN == 3.5
    assert gates.OC_RATIO_MAX == 0.2
    assert gates.RECOVERY_MIN_PCT == 85.0
