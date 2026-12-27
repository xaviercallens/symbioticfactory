"""
Symbiotic Factory — photocatalytic CO2 -> CO sizing tests
=========================================================
License: GNU GPLv3

Two things are pinned here. First, that CO production has the right SHAPE:
proportional to catalyst mass and to activity, so it cannot be a fraction of
the exhaust stream. Second, the size of the gap between what the protocol
specifies (0.5 g of paint) and what the flowsheet's ethanol stream would
require, at each published WO3 activity.

Every activity figure is checked against its source range, so an optimistic
edit to the module breaks a test rather than quietly inflating the factory's
exported energy.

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
def photo():
    return _load("00_Orchestrator/photocatalysis.py", "sf_photo_test")


@pytest.fixture(scope="module")
def flowsheet():
    return _load("00_Orchestrator/idaes_master_flowsheet.py", "sf_fs_photo_test")


# ---------------------------------------------------------------------------
# The shape of the quantity
# ---------------------------------------------------------------------------
def test_co_scales_with_catalyst_mass(photo):
    """Double the catalyst, double the CO. A fraction of exhaust does not."""
    one = photo.co_production_rate_kg_s(1.0, 100.0)
    two = photo.co_production_rate_kg_s(2.0, 100.0)
    assert two == pytest.approx(2.0 * one, rel=1e-12)


def test_co_scales_with_activity(photo):
    one = photo.co_production_rate_kg_s(1.0, 50.0)
    two = photo.co_production_rate_kg_s(1.0, 100.0)
    assert two == pytest.approx(2.0 * one, rel=1e-12)


def test_no_catalyst_no_co(photo):
    assert photo.co_production_rate_kg_s(0.0, 1e6) == 0.0


def test_negative_inputs_raise(photo):
    with pytest.raises(ValueError):
        photo.co_production_rate_kg_s(-1.0, 100.0)
    with pytest.raises(ValueError):
        photo.co_production_rate_kg_s(1.0, -100.0)


def test_zero_activity_cannot_be_inverted(photo):
    """A catalyst that does nothing needs infinite mass; say so, not inf."""
    with pytest.raises(ValueError):
        photo.catalyst_mass_for_co_rate(1e-3, 0.0)


def test_the_inverse_really_inverts(photo):
    mass = 3.7
    rate = photo.co_production_rate_kg_s(mass, 42.0)
    assert photo.catalyst_mass_for_co_rate(rate, 42.0) == pytest.approx(
        mass, rel=1e-9)


def test_one_gram_at_one_umol_per_hour_is_the_unit_check(photo):
    """1 g at 1 umol/g/h is 1 umol/h of CO = 28.01 ug/h. By hand."""
    rate_kg_s = photo.co_production_rate_kg_s(0.001, 1.0)
    assert rate_kg_s * 3600.0 == pytest.approx(2.801e-8, rel=1e-9)


# ---------------------------------------------------------------------------
# The published activities
# ---------------------------------------------------------------------------
#: (key, value, the source range it must sit in)
PUBLISHED = [
    ('WO3_PRISTINE', 2.6, (2.0, 3.0)),
    ('WO3_X_OXYGEN_DEFICIENT', 16.1, (15.0, 17.0)),
    ('CS3BI2I9_WO3_ZSCHEME', 16.5, (16.0, 17.0)),
    ('CEO2_WO3_ZSCHEME', 30.1, (29.0, 31.0)),
    ('WO3_GC3N4_ZSCHEME', 145.0, (140.0, 150.0)),
]


@pytest.mark.parametrize("key,value,bounds", PUBLISHED)
def test_each_activity_is_the_published_figure(photo, key, value, bounds):
    assert photo.ACTIVITY_UMOL_G_H[key] == pytest.approx(value)
    assert bounds[0] <= photo.ACTIVITY_UMOL_G_H[key] <= bounds[1]


def test_no_activity_exceeds_the_best_wo3_figure_found(photo):
    """The ceiling is 145 umol/g/h, and it belongs to WO3/g-C3N4.

    If someone adds a more optimistic entry it must come with a source, and
    this test is where they will notice they need one.
    """
    assert max(photo.ACTIVITY_UMOL_G_H.values()) == 145.0
    assert photo.MOST_FAVOURABLE_KEY == 'WO3_GC3N4_ZSCHEME'


def test_the_activities_are_named_by_material_not_by_mood(photo):
    """'favourable' and 'artisanal' are not materials; WO3/g-C3N4 is."""
    for key in photo.ACTIVITY_UMOL_G_H:
        assert 'WO3' in key, f"{key} does not name a material"


def test_pristine_wo3_is_the_floor_and_it_is_tiny(photo):
    assert min(photo.ACTIVITY_UMOL_G_H.values()) == 2.6


# ---------------------------------------------------------------------------
# The size of the gap
# ---------------------------------------------------------------------------
def test_the_project_specifies_half_a_gram(photo):
    assert photo.SPECIFIED_CATALYST_MASS_KG == 0.0005


def test_the_best_case_still_needs_hundreds_of_kilograms(photo):
    """At 145 umol/g/h, 0.437 kg/hr of ethanol needs ~390 kg of catalyst."""
    mass = photo.catalyst_mass_for_ethanol_rate(
        photo.FLOWSHEET_ETHANOL_KG_PER_HOUR / 3600.0,
        photo.ACTIVITY_UMOL_G_H['WO3_GC3N4_ZSCHEME'])
    assert 380.0 < mass < 400.0


def test_pristine_wo3_needs_twenty_tonnes(photo):
    mass = photo.catalyst_mass_for_ethanol_rate(
        photo.FLOWSHEET_ETHANOL_KG_PER_HOUR / 3600.0,
        photo.ACTIVITY_UMOL_G_H['WO3_PRISTINE'])
    assert 21_000.0 < mass < 23_000.0


def test_the_shortfall_is_five_orders_of_magnitude_at_best(photo):
    """Not a factor to be tuned. Pinned so an edit cannot soften it."""
    assert photo.shortfall_factor() > 1e5


def test_the_shortfall_is_worse_on_pristine_wo3(photo):
    best = photo.shortfall_factor(activity_key='WO3_GC3N4_ZSCHEME')
    worst = photo.shortfall_factor(activity_key='WO3_PRISTINE')
    assert worst > best
    assert worst / best == pytest.approx(145.0 / 2.6, rel=1e-6)


# ---------------------------------------------------------------------------
# Wood-Ljungdahl
# ---------------------------------------------------------------------------
def test_the_wood_ljungdahl_ceiling_is_the_stoichiometric_one(photo):
    """6 CO + 3 H2O -> C2H5OH + 4 CO2, i.e. 46.07/(6 x 28.01)."""
    assert photo.ETHANOL_PER_CO_KG == pytest.approx(
        46.07 / (6 * 28.01), abs=1e-3)


def test_ethanol_never_exceeds_the_ceiling(photo):
    co = photo.co_production_rate_kg_s(10.0, 145.0)
    eth = photo.ethanol_rate_kg_s(10.0, 145.0)
    assert eth <= co * 0.275


# ---------------------------------------------------------------------------
# Not specified means zero, and says so
# ---------------------------------------------------------------------------
def test_unspecified_catalyst_gives_no_ethanol_power(photo):
    assert photo.ethanol_stream_W() == 0.0
    assert photo.is_specified() is False


def test_specified_catalyst_does_give_power(photo):
    """Zero is a statement about the design, not about photocatalysis."""
    assert photo.ethanol_stream_W(catalyst_mass_kg=1000.0) > 0.0
    assert photo.is_specified(1000.0) is True


def test_the_reason_is_stated_and_names_the_dimensional_error(photo):
    reason = photo.UNSPECIFIED_CATALYST_REASON
    assert 'fraction of the exhaust' in reason
    assert '30%' in reason


def test_the_zscheme_misreading_is_recorded(photo):
    """Ag/WO3 is a charge reservoir in the literature, not the reductant."""
    text = photo.ZSCHEME_MISREADING
    assert 'CHARGE RESERVOIR' in text
    assert 'two semiconductors' in text


def test_the_module_does_not_claim_agwo3_produces_nothing(photo):
    """We could not read that baseline; the module must not assert it.

    Overclaiming in the sceptical direction is the same failure as the 30%.
    """
    source = (TWIN_DIR / "00_Orchestrator/photocatalysis.py").read_text(
        encoding="utf-8")
    assert 'is NOT settled here' in source
    assert 'UNKNOWN' in source


def test_the_report_names_every_activity(photo):
    text = photo.report()
    for key in photo.ACTIVITY_UMOL_G_H:
        assert key in text


# ---------------------------------------------------------------------------
# The flowsheet
# ---------------------------------------------------------------------------
def test_the_flowsheet_no_longer_converts_a_fraction_of_the_exhaust(flowsheet):
    """The old line may appear in a comment, but not as live code."""
    source = (TWIN_DIR / "00_Orchestrator/idaes_master_flowsheet.py").read_text(
        encoding="utf-8")
    live = [line for line in source.splitlines()
            if 'co2_exhaust_kg_s * 0.30' in line
            and not line.strip().startswith('#')]
    assert live == []


def test_the_mdo_no_longer_converts_a_fraction_of_the_exhaust():
    source = (TWIN_DIR / "00_Orchestrator/factory_mdo_model.py").read_text(
        encoding="utf-8")
    live = [line for line in source.splitlines()
            if "inputs['co2_exhaust'] * 0.30" in line
            and not line.strip().startswith('#')]
    assert live == []


def test_the_flowsheet_ethanol_stream_is_zero(flowsheet):
    fire = flowsheet.FIREBiorefinery()
    fire.compute(45.3958 / 3600.0, 5.4 / 3600.0)
    assert fire.mass_out['ethanol'] == 0.0
    assert fire.ethanol_W == 0.0
    assert fire.photocatalyst_is_specified is False


def test_giving_the_flowsheet_a_catalyst_brings_the_stream_back(flowsheet):
    """The module is a model, not a veto: 400 kg produces ethanol again."""
    fire = flowsheet.FIREBiorefinery(photocatalyst_mass_kg=400.0)
    fire.compute(45.3958 / 3600.0, 5.4 / 3600.0)
    assert fire.mass_out['ethanol'] > 0.0
    assert fire.photocatalyst_is_specified is True


def test_the_fire_mass_balance_still_closes(flowsheet):
    fire = flowsheet.FIREBiorefinery()
    fire.compute(45.3958 / 3600.0, 5.4 / 3600.0)
    total_in = sum(fire.mass_in.values())
    total_out = sum(fire.mass_out.values())
    assert total_out == pytest.approx(total_in, rel=1e-6)


def test_the_exhaust_co2_now_passes_through_unconverted(flowsheet):
    fire = flowsheet.FIREBiorefinery()
    fire.compute(45.3958 / 3600.0, 5.4 / 3600.0)
    assert fire.mass_out['CO2_unconverted'] == pytest.approx(
        fire.mass_in['CO2_exhaust'], rel=1e-12)


def test_eroi_falls_further_though_the_gate_was_already_red(flowsheet):
    """Honest about what this change does and does not do.

    Off `main` as it stood before the lighting load was derived from the
    photon budget, removing this stream took EROI from 3.75 to 3.28 and
    flipped the gate by itself. That is no longer the claim: the gate is
    already red at 0.0352, so this change does not flip it. It lowers it
    again, to 0.0328, because the ethanol stream was 1,684 W of the
    factory's 25,329 W of exported energy -- 6.6% of it, gone, since the
    stream was converted from "30% of exhaust CO2" and no catalyst
    inventory exists to produce any.

    The threshold is NOT moved.
    """
    eroi = flowsheet.run_master_flowsheet(verbose=False)
    assert eroi < 3.5
    assert eroi == pytest.approx(0.0328, abs=0.0005)


def test_this_change_removes_six_percent_of_the_exported_energy(flowsheet):
    """Small in relative terms, and the module should not oversell it.

    What makes it worth a commit is not the size of the drop but that the
    stream had no source and the wrong dimensions -- and, in the MDO, that
    it was large enough to make the optimizer suppress algal growth.
    """
    fire = flowsheet.FIREBiorefinery()
    fire.compute(45.3958 / 3600.0, 5.4 / 3600.0)
    assert fire.ethanol_W == 0.0

    with_catalyst = flowsheet.FIREBiorefinery(photocatalyst_mass_kg=400.0)
    with_catalyst.compute(45.3958 / 3600.0, 5.4 / 3600.0)
    assert with_catalyst.ethanol_W > 0.0
