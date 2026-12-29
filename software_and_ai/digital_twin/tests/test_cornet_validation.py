"""
Symbiotic Factory — Stage 1's validation gate: Cornet & Dussap 2009, Table 2
===========================================================================
License: GNU GPLv3

31 measured productivities, 8 photobioreactors, three orders of magnitude of
working volume (0.106 to 77 L), 33 to 1590 umol.m-2.s-1 of incident flux, one
organism, and NO fitted parameters. This is the test that decides whether
stage 1 is a model or a curve.

WHAT IT ASSERTS, AND WHY THE TOLERANCES ARE WHAT THEY ARE
---------------------------------------------------------
(a) The implementation reproduces the paper's own eq. (22) column, to within
    a tolerance DERIVED from the paper's own stated uncertainties:

        rho_M = 0.80 +/- 0.02,  phi = (1.85 +/- 0.10)e-9,
        Ea = 162 +/- 8,  Es = 640 +/- 30,  b = 0.030 +/- 0.002

    propagated over their corners, plus the two-significant-figure
    quantisation of each printed value. The test RE-DERIVES that envelope
    rather than trusting a constant, so it cannot be widened by editing a
    number. 29 of the 31 points pass it.

    Two do not, and they are listed in
    `reference_data.KNOWN_SOURCE_DISCREPANCIES` with the reasoning. For
    PBR 1 at 40 umol.m-2.s-1 the printed value can be shown inconsistent with
    eq. (22) at ANY parameter set -- see
    `test_pbr1_at_40_cannot_be_reproduced_by_equation_22_at_any_K`. The test
    asserts those two STILL disagree, so the exception cannot rot into a
    silent pass.

(b) Against the EXPERIMENTAL column the paper reports a maximum deviation of
    +/-15%. This implementation does NOT reach that: it exceeds the envelope
    on 10 of 31 points, worst +30.4%, because it sits a uniform ~5% above the
    paper's own theoretical column and that offset adds to the paper's own
    residuals.

    No parameter was adjusted. The only identifiable parameter in the whole
    formulation is K, and moving it to close this gap would be fitting the
    model to the validation set it is being judged on. The figures are pinned
    below as a REGRESSION so the disagreement is on the record and cannot
    drift unnoticed in either direction.

Run: pytest software_and_ai/digital_twin/tests
"""

import math

import pytest

from twin import kinetics, organism as organism_module, reference_data
from twin import units as u


@pytest.fixture(scope="module")
def organism():
    return organism_module.arthrospira_platensis()


def _modelled_kg_per_m3_per_h(organism, reactor, point):
    return kinetics.maximum_volumetric_productivity(
        organism, reactor.geometry(), reactor.incident_pfd(point)
    ).to(u.KG_PER_M3_PER_HOUR)


def _parameter_envelope_fraction():
    """Propagate Table 1's own uncertainties onto the prefactor of eq. (22).

    rho_M * phi * 2*alpha/(1+alpha) is the whole flux-independent part. The
    corners of the published uncertainty box bound it; K is handled
    separately because its effect depends on q.
    """
    def prefactor(rho_m, phi, ea, es, b):
        alpha = math.sqrt(ea / (ea + 2.0 * b * es))
        return rho_m * phi * 2.0 * alpha / (1.0 + alpha)

    nominal = prefactor(0.80, 1.85e-9, 162.0, 640.0, 0.030)
    widest = 0.0
    for rho_m in (0.78, 0.82):
        for phi in (1.75e-9, 1.95e-9):
            for ea in (154.0, 170.0):
                for es in (610.0, 670.0):
                    for b in (0.028, 0.032):
                        value = prefactor(rho_m, phi, ea, es, b)
                        widest = max(widest, abs(value / nominal - 1.0))
    return widest


def _k_envelope_fraction(q_umol_per_m2_per_s):
    """The effect of K = 90 +/- 5 on K*ln(1+q/K) at one flux."""
    def integrated(k):
        return k * math.log1p(q_umol_per_m2_per_s / k)
    nominal = integrated(90.0)
    return max(abs(integrated(85.0) / nominal - 1.0),
               abs(integrated(95.0) / nominal - 1.0))


def test_the_table_has_the_points_the_paper_prints():
    assert reference_data.point_count() == 31
    assert len(reference_data.CORNET_2009_TABLE_2) == 8
    labels = [r.label for r in reference_data.CORNET_2009_TABLE_2]
    assert labels == [f'PBR {i}' for i in range(1, 9)]


def test_only_pbr2_has_its_printed_flux_halved():
    """The cosine-average correction the paper states for PBR 2 alone."""
    for reactor in reference_data.CORNET_2009_TABLE_2:
        expected = 2.0 if reactor.label == 'PBR 2' else 1.0
        assert reactor.pfd_divisor == expected, (
            f"{reactor.label} has pfd_divisor {reactor.pfd_divisor}. Only "
            "PBR 2's Table 2 fluxes are measured in front of the reactor and "
            "cosine averaged over half the cylinder for eq. (22).")


def test_the_parameter_envelope_is_what_reference_data_records():
    """The stated +/-8.9% is re-derived, not trusted."""
    assert _parameter_envelope_fraction() == pytest.approx(
        reference_data.PARAMETER_ENVELOPE_FRACTION, abs=0.002)


def test_reproduces_the_published_equation_22_column(organism):
    """(a) The implementation IS eq. (22), within the paper's own precision."""
    failures = []
    for reactor, point in reference_data.all_points():
        key = (reactor.label, point.pfd_umol_per_m2_per_s)
        if key in reference_data.KNOWN_SOURCE_DISCREPANCIES:
            continue
        modelled = _modelled_kg_per_m3_per_h(organism, reactor, point)
        printed = point.published_theoretical_kg_per_m3_per_h
        tolerance = (_parameter_envelope_fraction()
                     + _k_envelope_fraction(
                         reactor.incident_pfd(point).to(
                             u.UMOL_PER_M2_PER_S))
                     + reference_data.significant_figure_tolerance(printed))
        deviation = abs(modelled / printed - 1.0)
        if deviation > tolerance:
            failures.append(
                f"{reactor.label} at q = {point.pfd_umol_per_m2_per_s:.0f}: "
                f"model {modelled:.4e} against printed {printed:.1e}, "
                f"{100 * deviation:.1f}% > {100 * tolerance:.1f}%")
    assert not failures, (
        "eq. (22) is not reproduced on "
        f"{len(failures)} point(s):\n  " + "\n  ".join(failures))


def test_the_known_discrepancies_still_disagree(organism):
    """The exception list is not allowed to rot into a silent pass."""
    for reactor, point in reference_data.all_points():
        key = (reactor.label, point.pfd_umol_per_m2_per_s)
        if key not in reference_data.KNOWN_SOURCE_DISCREPANCIES:
            continue
        modelled = _modelled_kg_per_m3_per_h(organism, reactor, point)
        printed = point.published_theoretical_kg_per_m3_per_h
        tolerance = (_parameter_envelope_fraction()
                     + reference_data.significant_figure_tolerance(printed))
        deviation = abs(modelled / printed - 1.0)
        assert deviation > tolerance, (
            f"{key} now agrees with the printed value to "
            f"{100 * deviation:.1f}%, inside {100 * tolerance:.1f}%. If that "
            "is correct, remove it from "
            "reference_data.KNOWN_SOURCE_DISCREPANCIES and delete this "
            "branch; do not leave a dead exception behind.")


def test_pbr1_at_40_cannot_be_reproduced_by_equation_22_at_any_K():
    """A parameter-free proof that the printed 1.8e-3 is a misprint.

    Within one reactor a_light and f_d are fixed, so the RATIO of eq. (22) at
    two fluxes depends on K alone:

        r(50)/r(40) = ln(1 + 50/K) / ln(1 + 40/K)

    which rises monotonically in K and is bounded above by 50/40 = 1.25, the
    limit as K -> infinity where the logarithm linearises. The table prints
    2.4e-3 and 1.8e-3 for those two rows, a ratio of 1.333, which lies
    OUTSIDE that bound: no value of K, and no value of any other parameter,
    can produce it. a_light, f_d, rho_M, phi and alpha all cancel from a
    ratio taken within one reactor, so this is parameter-free.
    """
    def ratio(k):
        return math.log1p(50.0 / k) / math.log1p(40.0 / k)

    #: The supremum, approached from below as K grows.
    assert ratio(1e12) == pytest.approx(1.25, abs=1e-9)
    #: Strictly increasing, and never above the supremum, over 12 decades of
    #: K -- far wider than the +/-30% the paper reports across organisms.
    previous = 1.0
    for exponent in range(-4, 9):
        value = ratio(10.0 ** exponent)
        assert 1.0 < value < 1.25, (
            f"the ratio is {value} at K = 1e{exponent}, outside (1, 1.25)")
        assert value > previous, "the ratio must increase with K"
        previous = value
    assert ratio(90.0) == pytest.approx(1.2015, abs=1e-3)

    printed_ratio = 2.4e-3 / 1.8e-3
    assert printed_ratio > 1.25, (
        f"the printed ratio is {printed_ratio:.4f}, which would be inside "
        "eq. (22)'s reachable range after all")

    #: The next pair up IS consistent, which is what isolates 1.8e-3 as the
    #: odd one out rather than 2.4e-3.
    assert (3.5e-3 / 2.4e-3) == pytest.approx(
        math.log1p(85.0 / 90.0) / math.log1p(50.0 / 90.0), rel=0.04)


def test_deviation_against_the_experimental_column_is_pinned(organism):
    """(b) The honest result: this model misses the paper's +/-15% envelope.

    Pinned as a regression in BOTH directions. A change that improves these
    numbers is as interesting as one that worsens them, and either should
    have to say so here.
    """
    deviations = {}
    for reactor, point in reference_data.all_points():
        modelled = _modelled_kg_per_m3_per_h(organism, reactor, point)
        deviations[(reactor.label, point.pfd_umol_per_m2_per_s)] = (
            100.0 * (modelled / point.experimental_kg_per_m3_per_h - 1.0))

    beyond = {key: value for key, value in deviations.items()
              if abs(value) > reference_data.PUBLISHED_MAXIMUM_DEVIATION_PCT}

    assert len(beyond) == 10, (
        f"{len(beyond)} points fall outside the paper's +/-15%, not 10. "
        f"They are: {sorted(beyond)}")
    assert max(abs(v) for v in deviations.values()) == pytest.approx(
        30.4, abs=0.2), "the worst deviation against experiment is +30.4%"
    mean = sum(deviations.values()) / len(deviations)
    assert mean == pytest.approx(9.3, abs=0.5), (
        "the model sits about 9% above the experimental column on average; "
        "roughly 5 points of that is the offset against the paper's own "
        "theoretical column and the rest is the paper's own residual")

    #: The worst offender is the misprinted point, which is consistent.
    worst = max(deviations.items(), key=lambda item: abs(item[1]))
    assert worst[0] == ('PBR 1', 40.0)


def test_the_mean_offset_against_the_published_column_is_pinned(organism):
    """~+5%, inside the +/-8.9% the published uncertainties allow."""
    deviations = [
        100.0 * (_modelled_kg_per_m3_per_h(organism, reactor, point)
                 / point.published_theoretical_kg_per_m3_per_h - 1.0)
        for reactor, point in reference_data.all_points()]
    mean = sum(deviations) / len(deviations)
    assert mean == pytest.approx(4.95, abs=0.3)
    assert abs(mean) < 100.0 * _parameter_envelope_fraction(), (
        "the systematic offset against the paper's own column must stay "
        "inside the envelope its own stated parameter uncertainties allow, "
        "or it is not an uncertainty, it is a defect")


def test_productivity_scales_linearly_with_specific_illuminated_area(
        organism):
    """a_light enters eq. (22) linearly, which is the whole design claim."""
    from twin import geometry
    volume = 5.0 * u.LITRE
    q = 500.0 * u.UMOL_PER_M2_PER_S
    base = kinetics.maximum_volumetric_productivity(
        organism, geometry.measured(12.5 * u.PER_M, volume), q
    ).to(u.KG_PER_M3_PER_S)
    doubled = kinetics.maximum_volumetric_productivity(
        organism, geometry.measured(25.0 * u.PER_M, volume), q
    ).to(u.KG_PER_M3_PER_S)
    assert doubled == pytest.approx(2.0 * base, rel=1e-14)


def test_the_dark_volume_fraction_scales_it_too(organism):
    """PBR 4 runs at f_d = 0.48, so this factor is load-bearing."""
    from twin import geometry
    volume = 7.0 * u.LITRE
    q = 625.0 * u.UMOL_PER_M2_PER_S
    lit = kinetics.maximum_volumetric_productivity(
        organism, geometry.measured(40.0 * u.PER_M, volume, 0.0), q
    ).to(u.KG_PER_M3_PER_S)
    partly_dark = kinetics.maximum_volumetric_productivity(
        organism, geometry.measured(40.0 * u.PER_M, volume, 0.48), q
    ).to(u.KG_PER_M3_PER_S)
    assert partly_dark == pytest.approx(0.52 * lit, rel=1e-14)


def test_productivity_is_independent_of_biomass_and_mixing(organism, ):
    """Eq. (22) takes no biomass concentration. That is the central result.

    If a future stage adds a C_X dependence to the light-limited ceiling, it
    is contradicting the energetic proof in Cornet's appendix, and this test
    is where that shows up.
    """
    import inspect
    signature = inspect.signature(kinetics.maximum_volumetric_productivity)
    forbidden = {'biomass_concentration', 'biomass', 'c_x', 'mixing',
                 'reynolds', 'power_input'}
    assert not forbidden & set(signature.parameters), (
        "the light-limited maximum must not depend on the state of the "
        "material phase; see Cornet and Dussap, appendix eq. (A6)")
