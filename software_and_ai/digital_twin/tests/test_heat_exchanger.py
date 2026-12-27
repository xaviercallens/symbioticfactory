"""
Tests for the HTL economiser model.
===================================

These pin the things that were previously free to drift: that U is computed
rather than asserted, that each correlation is used only inside its stated
validity range, that the transitional regime is reported instead of hidden,
and that the exchanger obeys the conservation laws and the ε-NTU limits.

Run: pytest tests/test_heat_exchanger.py
"""

import importlib.util
import math
from pathlib import Path

import pytest

TWIN_DIR = Path(__file__).resolve().parent.parent


def _load(relative_path, name):
    spec = importlib.util.spec_from_file_location(name, TWIN_DIR / relative_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hx_mod = _load("04_FIRE_Simulations/heat_exchanger_model.py", "hx_model")
CounterCurrentHeatExchanger = hx_mod.CounterCurrentHeatExchanger


# =============================================================================
# The correlations themselves, against their published limits
# =============================================================================
def test_hausen_tends_to_fully_developed_value():
    """As Gz -> 0 the Hausen correlation must return Incropera's 3.66."""
    # Long tube, slow flow: Graetz number goes to zero.
    Nu = hx_mod.nusselt_laminar_entry(Re=100.0, Pr=1.0, D=0.01, L=1000.0)
    assert Nu == pytest.approx(3.66, abs=1e-3)


def test_hausen_entry_enhancement_is_positive_and_monotonic():
    """A shorter tube means more entry enhancement, never less."""
    long_tube = hx_mod.nusselt_laminar_entry(1500.0, 6.0, 0.02, 10.0)
    short_tube = hx_mod.nusselt_laminar_entry(1500.0, 6.0, 0.02, 0.5)
    assert short_tube > long_tube > 3.66


def test_gnielinski_matches_published_value():
    """Spot value against the textbook worked example.

    Incropera's example for water at Re = 1e5, Pr = 5 gives Nu of order 500;
    this pins the formula's magnitude and its friction factor.
    """
    Nu = hx_mod.nusselt_gnielinski(Re=1.0e5, Pr=5.0)
    assert 400.0 < Nu < 700.0


def test_gnielinski_exceeds_laminar_everywhere_it_is_valid():
    for Re in (3000.0, 1e4, 1e5, 1e6):
        assert hx_mod.nusselt_gnielinski(Re, 5.0) > 3.66


def test_annulus_table_is_interpolated_not_extrapolated_wildly():
    """Table 8.2 endpoints must come back exactly, and the trend must hold."""
    assert hx_mod.nusselt_laminar_annulus(0.50) == pytest.approx(5.74)
    assert hx_mod.nusselt_laminar_annulus(1.00) == pytest.approx(4.86)
    # Nu_i falls as the annulus gap narrows relative to the core.
    assert (hx_mod.nusselt_laminar_annulus(0.05)
            > hx_mod.nusselt_laminar_annulus(0.25)
            > hx_mod.nusselt_laminar_annulus(1.00))


def test_transitional_regime_is_flagged_not_silently_resolved():
    """Re between 2300 and 3000 must produce a warning, not a quiet answer."""
    h, Nu, name, warning = hx_mod._side_coefficient(
        Re=2600.0, Pr=5.0, k=0.6, D_h=0.02, L=2.0)
    assert warning is not None
    assert "transitional" in warning.lower()
    assert "OUTSIDE ITS RANGE" in name
    # And it must report the conservative (laminar) value, not the turbulent one.
    assert Nu < hx_mod.nusselt_gnielinski(3000.0, 5.0)


def test_no_warning_when_firmly_laminar_or_firmly_turbulent():
    _h, _Nu, _name, warn_lam = hx_mod._side_coefficient(500.0, 5.0, 0.6, 0.02, 2.0)
    _h, _Nu, _name, warn_turb = hx_mod._side_coefficient(5.0e4, 5.0, 0.6, 0.02, 2.0)
    assert warn_lam is None and warn_turb is None


# =============================================================================
# The exchanger
# =============================================================================
def test_U_is_computed_not_asserted():
    """The constructor must not accept a U at all: it is an output now."""
    import inspect
    params = inspect.signature(CounterCurrentHeatExchanger.__init__).parameters
    assert 'U' not in params, "U must not be a constructor argument any more"
    result = CounterCurrentHeatExchanger().compute()
    assert 'U_outer_W_m2K' in result


def test_baseline_recovery_is_far_below_the_gate():
    """The honest baseline. If this rises, something made the design better --
    check that it was the design and not the model."""
    r = CounterCurrentHeatExchanger().compute()
    assert r['converged']
    assert 20.0 < r['recovery_pct'] < 30.0
    # And it must be well under the 85% gate, which this PR does not touch.
    assert r['recovery_pct'] < 85.0


def test_computed_U_is_below_the_old_asserted_default():
    """The old default of 150 W/(m²·K) was optimistic; pin that finding."""
    r = CounterCurrentHeatExchanger().compute()
    assert r['U_outer_W_m2K'] < 150.0


def test_energy_balance_closes():
    """Q from the hot side must equal Q into the cold side."""
    r = CounterCurrentHeatExchanger().compute()
    C_hot = 0.01 * r['cp_hot']
    C_cold = 0.01 * r['cp_cold']
    Q_hot = C_hot * (300.0 - r['T_hot_out'])
    Q_cold = C_cold * (r['T_cold_out'] - 25.0)
    assert Q_hot == pytest.approx(Q_cold, rel=1e-6)
    assert Q_hot == pytest.approx(r['Q_actual_W'], rel=1e-6)


def test_second_law_is_not_violated():
    """Counter-current: neither outlet may cross the opposing inlet."""
    r = CounterCurrentHeatExchanger().compute()
    assert r['T_cold_out'] < r['T_hot_in']
    assert r['T_hot_out'] > r['T_cold_in']


def test_effectiveness_is_bounded():
    for L in (0.1, 2.0, 50.0, 400.0):
        r = CounterCurrentHeatExchanger(tube_length=L).compute()
        assert 0.0 < r['epsilon'] < 1.0


def test_recovery_increases_monotonically_with_length():
    recoveries = [CounterCurrentHeatExchanger(tube_length=L).compute()['recovery_pct']
                  for L in (1.0, 5.0, 20.0, 60.0)]
    assert recoveries == sorted(recoveries)


def test_wall_resistance_is_small_but_present():
    """A 2 mm stainless wall should be a per-cent-level resistance, not zero
    and not dominant. Catches a units slip in the log term."""
    r = CounterCurrentHeatExchanger().compute()
    fraction = r['R_wall_K_per_W'] * r['UA_W_per_K']
    assert 0.001 < fraction < 0.05


def test_length_for_recovery_returns_smallest_length_reaching_target():
    """At least the target, and minimal: a shorter tube must miss it."""
    hx = CounterCurrentHeatExchanger()
    L = hx.length_for_recovery(0.85)
    assert L is not None
    achieved = CounterCurrentHeatExchanger(tube_length=L).compute()['epsilon']
    assert achieved >= 0.85
    just_under = CounterCurrentHeatExchanger(tube_length=L * 0.995).compute()['epsilon']
    assert just_under < 0.85
    # And the baseline length must be left untouched by the search.
    assert hx.L == 2.0


def test_the_85_percent_gate_lands_on_a_correlation_discontinuity():
    """A finding, not an artefact: effectiveness is monotonic in length but
    steps where the cold side crosses Re = 3000 and the model switches from the
    laminar correlation to Gnielinski. No length gives exactly 85%, and the
    model must say so rather than interpolating across the jump."""
    detail = CounterCurrentHeatExchanger().length_for_recovery_detail(0.85)
    assert detail['discontinuous'] is True
    assert detail['epsilon_below'] < 0.85 <= detail['epsilon_achieved']
    assert 'Re = 3000' in detail['note']


def test_effectiveness_is_monotonic_across_the_discontinuity():
    """The step must go upward. A downward step would mean the correlation
    switch is wired the wrong way round."""
    L = CounterCurrentHeatExchanger().length_for_recovery(0.85)
    below = CounterCurrentHeatExchanger(tube_length=L * 0.99).compute()['epsilon']
    above = CounterCurrentHeatExchanger(tube_length=L * 1.01).compute()['epsilon']
    assert above > below


def test_length_for_recovery_rejects_impossible_targets():
    hx = CounterCurrentHeatExchanger()
    assert hx.length_for_recovery(0.999, max_length_m=10.0) is None
    with pytest.raises(ValueError):
        hx.length_for_recovery(1.5)


def test_slurry_caveat_is_always_reported():
    """The upper-bound caveat is a property of the duty: it must never be
    dropped, at any operating point."""
    for m in (0.002, 0.01, 0.15):
        r = CounterCurrentHeatExchanger(m_dot_hot=m, m_dot_cold=m).compute()
        assert any('UPPER BOUND' in w for w in r['regime_warnings'])


# =============================================================================
# Boundary cases the old parameter sweeps hid
# =============================================================================
def test_high_flow_crosses_into_turbulence_and_switches_correlation():
    """The old sweep stopped before the regime changed, so the model was never
    exercised outside laminar flow."""
    r = CounterCurrentHeatExchanger(m_dot_hot=0.5, m_dot_cold=0.5).compute()
    assert r['Re_cold'] > hx_mod.RE_TURBULENT_MIN
    assert 'Gnielinski' in r['correlation_cold']


def test_recovery_falls_as_flow_rises_despite_better_h():
    """Counter-intuitive and worth pinning: more flow raises h, but it raises
    C_min faster, so NTU and effectiveness fall."""
    slow = CounterCurrentHeatExchanger(m_dot_hot=0.004, m_dot_cold=0.004).compute()
    fast = CounterCurrentHeatExchanger(m_dot_hot=0.10, m_dot_cold=0.10).compute()
    assert fast['h_cold'] > slow['h_cold']
    assert fast['recovery_pct'] < slow['recovery_pct']


def test_equal_capacity_rate_branch_is_reachable_and_correct():
    """C_r -> 1 uses a different ε-NTU formula; the old tests never hit it."""
    hx = CounterCurrentHeatExchanger()
    r = hx.compute()
    # Match the capacity rates by scaling the hot mass flow by the cp ratio.
    m_hot = 0.01 * r['cp_cold'] / r['cp_hot']
    balanced = CounterCurrentHeatExchanger(m_dot_hot=m_hot, m_dot_cold=0.01).compute()
    assert balanced['C_r'] == pytest.approx(1.0, abs=0.02)
    assert 0.0 < balanced['epsilon'] < 1.0


def test_geometry_is_validated():
    with pytest.raises(ValueError):
        CounterCurrentHeatExchanger(tube_id=0.03, tube_od=0.025)
    with pytest.raises(ValueError):
        CounterCurrentHeatExchanger(tube_od=0.05, shell_id=0.040)


def test_supercritical_pressure_does_not_silently_produce_garbage():
    """At 300 °C the water must stay liquid; below ~8.6 MPa it would flash and
    the constant-cp assumption would be void. Guard the pressure default."""
    r = CounterCurrentHeatExchanger(P_hot_MPa=15.0).compute()
    assert r['cp_hot'] > 4000.0  # liquid water, not steam
