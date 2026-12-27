"""
Symbiotic Factory — char recalcitrance tests
============================================
License: GNU GPLv3

The O:C gate decides whether the biochar counts as millennial sequestration,
and it was fed by a curve fitted to nothing that took no feedstock argument.
These tests pin three things:

  * the legacy curve is unchanged where it is labelled -- it describes
    lignocellulosic biochar, and relabelling it is the fix, not retuning it;
  * the measured algal anchors against their published source, including a
    recomputation from that paper's own wt% table;
  * that this kiln's own feedstock has NO value, and asking for one raises.

Source of the measured anchors: Amrullah et al., Sustainability 14(6):3233
(2022), doi:10.3390/su14063233 -- Ulva lactuca, slow pyrolysis at 30 C/min
under N2, ultimate analysis on a dry-ash-free basis with O by difference.

Run: pytest software_and_ai/digital_twin/tests
"""

import importlib.util
import math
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
def pyro():
    return _load("03_TERRE_Simulations/pyrolysis_kinetics.py", "sf_pyro_test")


@pytest.fixture(scope="module")
def gates():
    return _load("check_gates.py", "sf_gates_oc_test")


# ---------------------------------------------------------------------------
# The legacy curve, unchanged but labelled
# ---------------------------------------------------------------------------
def test_the_lignocellulosic_curve_is_untouched(pyro):
    """0.55 * exp(-0.004 * (T - 300)). Not retuned -- relabelled."""
    for temp in (300.0, 400.0, 500.0, 600.0, 700.0):
        expected = 0.55 * math.exp(-0.004 * (temp - 300.0))
        assert pyro.oc_ratio(temp, 1.0) == pytest.approx(expected, rel=1e-9)


def test_the_curve_still_gives_0247_at_the_design_point(pyro):
    assert pyro.oc_ratio(500.0, 1.0) == pytest.approx(0.247, abs=0.001)
    assert pyro.LIGNOCELLULOSIC_CURVE_AT_500C == 0.247


def test_the_curve_defaults_to_lignocellulosic(pyro):
    assert pyro.oc_ratio(500.0, 1.0) == pyro.oc_ratio(
        500.0, 1.0, feedstock='LIGNOCELLULOSIC')


def test_an_unknown_feedstock_raises(pyro):
    with pytest.raises(ValueError, match="unknown feedstock"):
        pyro.oc_ratio(500.0, 1.0, feedstock='WOOD_CHIPS')


def test_the_curve_reaches_the_gate_at_553_celsius(pyro):
    """Why the curve matters: it says "run hotter and the gate passes"."""
    temp = 300.0 - math.log(0.2 / 0.55) / 0.004
    assert temp == pytest.approx(553.0, abs=1.0)
    assert pyro.oc_ratio(temp, 1.0) == pytest.approx(0.2, abs=1e-6)


# ---------------------------------------------------------------------------
# The measured algal anchors
# ---------------------------------------------------------------------------
#: (temperature, O:C, H:C) as the paper's Section 3.3 text reports them.
PUBLISHED = [(400.0, 0.673, 1.143), (500.0, 0.632, 1.012), (600.0, 0.578, 0.593)]


@pytest.mark.parametrize("temp,oc,hc", PUBLISHED)
def test_each_anchor_is_the_published_figure(pyro, temp, oc, hc):
    assert pyro.ALGAL_CHAR_MEASURED[temp]['oc'] == pytest.approx(oc)
    assert pyro.ALGAL_CHAR_MEASURED[temp]['hc'] == pytest.approx(hc)


#: The paper's own Table 2, wt% on a dry-ash-free basis: (C, H, O).
TABLE_2_WT_PCT = {400.0: (44.30, 4.25, 39.72),
                  500.0: (45.55, 3.87, 38.34),
                  600.0: (48.03, 2.39, 37.01)}


@pytest.mark.parametrize("temp", [400.0, 500.0, 600.0])
def test_the_anchors_agree_with_the_papers_own_wt_percentages(pyro, temp):
    """Recomputed from Table 2, which is the check that matters.

    The ratios are quoted in the paper's prose and the wt% in its table; if
    those two disagreed, one of them would be a transcription error and the
    anchor would be worthless. They agree to within 0.01.
    """
    carbon, hydrogen, oxygen = TABLE_2_WT_PCT[temp]
    oc = (oxygen / 16.00) / (carbon / 12.011)
    hc = (hydrogen / 1.008) / (carbon / 12.011)
    assert pyro.ALGAL_CHAR_MEASURED[temp]['oc'] == pytest.approx(oc, abs=0.01)
    assert pyro.ALGAL_CHAR_MEASURED[temp]['hc'] == pytest.approx(hc, abs=0.01)


def test_the_measured_algal_char_is_far_above_the_curve(pyro):
    """2.6x at the design point. Pinned so an edit cannot soften it."""
    ratio = pyro.ALGAL_CHAR_MEASURED[500.0]['oc'] / pyro.oc_ratio(500.0, 1.0)
    assert ratio == pytest.approx(2.56, abs=0.05)


def test_the_measured_trend_is_nearly_flat(pyro):
    """The curve falls 0.37 -> 0.17 over 400-600; the measurement, 0.67 -> 0.58.

    This is the substantive disagreement: whether temperature can reach the
    gate at all for this feedstock.
    """
    curve_drop = pyro.oc_ratio(400.0, 1.0) - pyro.oc_ratio(600.0, 1.0)
    measured_drop = (pyro.ALGAL_CHAR_MEASURED[400.0]['oc']
                     - pyro.ALGAL_CHAR_MEASURED[600.0]['oc'])
    assert measured_drop < curve_drop / 2.0


def test_extrapolating_the_measured_trend_never_reaches_the_gate(pyro):
    """About 1396 C, which is not a pyrolysis kiln. Computed, not asserted."""
    slope = ((pyro.ALGAL_CHAR_MEASURED[600.0]['oc']
              - pyro.ALGAL_CHAR_MEASURED[400.0]['oc']) / 200.0)
    temp = 600.0 + (0.2 - pyro.ALGAL_CHAR_MEASURED[600.0]['oc']) / slope
    assert temp == pytest.approx(1396.0, abs=1.0)
    assert temp > 1300.0


def test_the_interpolation_passes_through_the_anchors(pyro):
    for temp, oc, _hc in PUBLISHED:
        assert pyro.algal_oc_ratio(temp) == pytest.approx(oc, rel=1e-9)


def test_the_interpolation_refuses_to_extrapolate(pyro):
    """A nearly-flat trend extrapolates to nonsense; say no instead."""
    with pytest.raises(ValueError, match="outside it"):
        pyro.algal_oc_ratio(800.0)
    with pytest.raises(ValueError, match="outside it"):
        pyro.algal_oc_ratio(300.0)


def test_the_source_is_named_with_its_doi(pyro):
    source = (TWIN_DIR / "03_TERRE_Simulations/pyrolysis_kinetics.py").read_text(
        encoding="utf-8")
    assert '10.3390/su14063233' in source
    assert 'Amrullah' in source


def test_the_macroalga_caveat_is_recorded(pyro):
    """Ulva is not Arthrospira, and the module must not pretend otherwise."""
    source = (TWIN_DIR / "03_TERRE_Simulations/pyrolysis_kinetics.py").read_text(
        encoding="utf-8")
    assert 'MACROalga' in source
    assert 'ANCHOR' in source


def test_the_dry_ash_free_basis_is_recorded(pyro):
    """Algal biomass is ~25% ash; the basis changes the number materially."""
    source = (TWIN_DIR / "03_TERRE_Simulations/pyrolysis_kinetics.py").read_text(
        encoding="utf-8")
    assert 'dry-ash-free' in source
    assert 'by difference' in source


# ---------------------------------------------------------------------------
# This kiln's own feedstock has no value
# ---------------------------------------------------------------------------
def test_this_kilns_feedstock_raises_rather_than_guessing(pyro):
    with pytest.raises(ValueError, match="HYDROCHAR"):
        pyro.oc_ratio(500.0, 1.0, feedstock='ALGAL_HTL_HYDROCHAR')


def test_it_is_not_measured(pyro):
    assert pyro.is_measured_for_this_feedstock() is False


def test_the_reason_does_not_claim_to_know_the_direction(pyro):
    """HTL already removes oxygen, so the true value could be LOWER.

    Claiming the error points one way would be the same overclaiming the
    0.247 was guilty of.
    """
    reason = pyro.UNCHARACTERISED_FEEDSTOCK_REASON
    assert 'NOT known' in reason
    assert 'HYDROCHAR' in reason


# ---------------------------------------------------------------------------
# IPCC permanence keys on H:Corg, not O:C
# ---------------------------------------------------------------------------
def test_the_ipcc_tiers_are_the_2019_refinement_ones(pyro):
    assert pyro.IPCC_HC_TIERS == {(0.0, 0.4): 0.8, (0.4, 0.7): 0.5}


def test_the_measured_algal_char_qualifies_for_no_tier_at_500c(pyro):
    """H:C 1.012 is above every tier. Harsher than the O:C gate's verdict."""
    hc = pyro.algal_hc_ratio(500.0)
    assert hc > 0.7
    assert pyro.ipcc_permanence_fraction(hc) is None


def test_no_permanence_tier_is_returned_at_all_while_the_source_is_unverified(
        pyro):
    """This test used to assert 0.5 at 600 C, and that was the error.

    The thresholds were attributed to the IPCC 2019 Refinement. That looks
    wrong: the IPCC's own defaults appear to be keyed on pyrolysis
    temperature, and the 0.4/0.7 H:Corg thresholds appear to belong to the
    European Biochar Certificate and the EU CRCF. It could not be settled
    against the primary source, so no tier is returned by any path.
    """
    assert pyro.PERMANENCE_SOURCE_IS_VERIFIED is False
    assert pyro.ipcc_permanence_fraction(pyro.algal_hc_ratio(600.0)) is None
    assert pyro.ipcc_permanence_fraction(0.3) is None
    assert pyro.ipcc_permanence_fraction(1.5) is None


def test_the_thresholds_survive_under_a_name_that_claims_nothing(pyro):
    """Kept, not deleted: the shape of the claim should stay checkable."""
    assert pyro.PERMANENCE_HC_THRESHOLDS == {(0.0, 0.4): 0.8, (0.4, 0.7): 0.5}
    assert pyro.IPCC_HC_TIERS is pyro.PERMANENCE_HC_THRESHOLDS


def test_the_char_is_above_every_threshold_anyway(pyro):
    """Independent of who owns the thresholds, and the sharper point.

    0.5 was defended as "the conservative tier". At H:C 1.012 this char is
    above BOTH bands, so 0.5 is not the conservative band -- it is a band the
    sample never reaches.
    """
    hc = pyro.algal_hc_ratio(500.0)
    assert hc == pytest.approx(1.012, abs=0.001)
    assert hc > max(high for (_low, high) in pyro.PERMANENCE_HC_THRESHOLDS)


def test_hc_org_is_not_faked_from_total_carbon(pyro):
    """The ratio every framework asks for, which this twin cannot compute."""
    assert pyro.organic_carbon_is_measured() is False
    assert pyro.hc_org_ratio(500.0) is None
    # And it is NOT silently the total-carbon figure.
    assert pyro.hc_org_ratio(500.0) != pyro.algal_hc_ratio(500.0)


def test_the_direction_of_that_error_is_recorded(pyro):
    """Corg <= Ctotal, so H:Corg >= H:C: a total-carbon ratio is OPTIMISTIC.

    Worth pinning because it is the part a reader would otherwise have to
    derive, and getting the sign wrong would make the twin look conservative
    when it is not.
    """
    assert pyro.HC_IS_AGAINST_TOTAL_CARBON is True
    source = pyro.__doc__ or ""
    text = source + (pyro.hc_org_ratio.__doc__ or "")
    assert pyro.permanence_fraction_is_claimable() is False


# ---------------------------------------------------------------------------
# The gates
# ---------------------------------------------------------------------------
def test_no_gate_threshold_was_relaxed(gates):
    assert gates.EROI_MIN == 3.5
    assert gates.OC_RATIO_MAX == 0.2
    assert gates.RECOVERY_MIN_PCT == 85.0
    assert gates.REQUIRE_CHAR_CHARACTERISED is True


def test_the_oc_gate_still_reports_the_same_value(gates):
    """Relabelling the curve did not change what gate 2 measures."""
    assert gates.measure()['oc_ratio'] == pytest.approx(0.247, abs=0.001)


def test_there_is_now_a_sixth_gate_and_it_fails(gates):
    """Sixth, not fourth: net CO2 and shear decidability landed first.

    What matters is that the gates ACCUMULATE -- a gate added by an earlier
    change must still be there, and this asserts all six by name so a merge
    cannot quietly drop one.
    """
    evaluated = gates.evaluate(gates.measure())
    assert len(evaluated) == 6
    failed = [name for name, _value, passed in evaluated if not passed]
    assert len(failed) == 6
    for expected in ('EROI', 'O:C', 'recovery', 'Net CO2', 'Shear question',
                     'Char characterised'):
        assert any(expected in name for name in failed), \
            f"gate {expected!r} went missing"


def test_the_gate_check_surfaces_the_measured_algal_figure(gates):
    measured = gates.measure()
    assert measured['algal_oc_at_design'] == pytest.approx(0.632, abs=0.001)
    assert measured['algal_hc_at_design'] == pytest.approx(1.012, abs=0.001)
    assert measured['ipcc_permanence_fraction'] is None
    assert measured['char_is_characterised'] is False


def test_gate_check_still_exits_nonzero(gates):
    assert gates.main() == 1
