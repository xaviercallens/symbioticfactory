"""
Symbiotic Factory — Dimensional units layer
===========================================
License: GNU GPLv3

Stage 0, layer 1. The contract is that no physical quantity crosses a module
boundary as a bare float, and that an implicit conversion RAISES rather than
producing a plausible wrong number.

The case that matters most is the boring one: adding a bare 0 must fail. A
units layer that accepts `sum(quantities)` -- which starts from integer 0 --
stops being a units layer at the first reduction anyone writes.

Run: pytest software_and_ai/digital_twin/tests
"""

import math

import pytest

from twin import units as u


def test_quantities_round_trip_through_their_own_unit():
    assert (3.2 * u.UMOL_PER_J).to(u.UMOL_PER_J) == pytest.approx(3.2)
    assert (1.5 * u.KG_PER_M3).to(u.KG_PER_M3) == pytest.approx(1.5)
    assert (90.0 * u.UMOL_PER_M2_PER_S).to(u.UMOL_PER_M2_PER_S) == (
        pytest.approx(90.0))


def test_the_unit_conversions_this_twin_has_been_bitten_by():
    """kLa in /s against /h, and productivity in kg/m3/s against g/L/day."""
    #: 0.032 /s is 115 /h, not 115 /s. kla_correlation.py's legacy 0.05 "/s"
    #: is 180 /h.
    assert (0.032 * u.PER_S).to(u.PER_HOUR) == pytest.approx(115.2)
    assert (0.05 * u.PER_S).to(u.PER_HOUR) == pytest.approx(180.0)
    #: The 1000 L vessel at 200 umol/m2/s.
    assert (8.3985e-7 * u.KG_PER_M3_PER_S).to(u.G_PER_L_PER_DAY) == (
        pytest.approx(0.07256, rel=1e-4))
    #: kg/m3 and g/L are the same number.
    assert (1.0 * u.KG_PER_M3).to(u.G_PER_L) == pytest.approx(1.0)


def test_adding_a_bare_number_raises_even_when_it_is_zero():
    """The reduction-from-zero case, which is how a units layer dies."""
    flux = 200.0 * u.UMOL_PER_M2_PER_S
    with pytest.raises(u.DimensionalityError):
        flux + 0
    with pytest.raises(u.DimensionalityError):
        flux + 0.0
    with pytest.raises(u.DimensionalityError):
        0 + flux
    with pytest.raises(u.DimensionalityError):
        sum([flux, flux])


def test_adding_a_bare_number_raises_for_a_dimensionless_quantity_too():
    """Dimensionless is a dimension, not an exemption."""
    ratio = 0.9 * u.DIMENSIONLESS
    with pytest.raises(u.DimensionalityError):
        ratio + 1.0


def test_mixing_dimensions_in_addition_raises():
    with pytest.raises(u.DimensionalityError):
        (1.0 * u.M) + (1.0 * u.S)
    with pytest.raises(u.DimensionalityError):
        (200.0 * u.UMOL_PER_M2_PER_S) + (12.5 * u.PER_M)


def test_converting_to_the_wrong_unit_raises():
    with pytest.raises(u.DimensionalityError):
        (1.0 * u.KG_PER_M3).to(u.MOL_PER_M3)
    with pytest.raises(u.DimensionalityError):
        (0.032 * u.PER_S).to(u.PER_M)


def test_comparison_across_dimensions_raises_instead_of_returning_false():
    """`if flux > threshold` answering False silently is worse than a crash."""
    with pytest.raises(u.DimensionalityError):
        (1.0 * u.M) > (1.0 * u.S)
    with pytest.raises(u.DimensionalityError):
        (1.0 * u.KG_PER_M3) < 2.0


def test_multiplication_and_division_combine_dimensions():
    area = (12.5 * u.PER_M) * (200.0 * u.UMOL_PER_M2_PER_S)
    assert area.to(u.UMOL_PER_M3_PER_S) == pytest.approx(2500.0)
    #: kg.umol-1 * umol.m-2.s-1 * m-1 = kg.m-3.s-1, the whole trick of eq. 22
    rate = (1.85e-9 * u.KG_PER_UMOL) * area
    assert rate.to(u.KG_PER_M3_PER_S) == pytest.approx(1.85e-9 * 2500.0)


def test_powers_keep_dimensions_rational():
    assert ((4.0 * u.M2) ** 0.5).to(u.M) == pytest.approx(2.0)
    assert ((2.0 * u.M) ** 3).to(u.M3) == pytest.approx(8.0)
    with pytest.raises(ValueError):
        (2.0 * u.M) ** math.pi


def test_the_alpha_expression_is_dimensionless():
    """alpha = sqrt(Ea/(Ea+2bEs)): the ratio must come out dimensionless."""
    ea = 162.0 * u.M2_PER_KG
    es = 640.0 * u.M2_PER_KG
    alpha_squared = ea / (ea + 2.0 * 0.030 * es)
    assert alpha_squared.is_dimensionless
    assert math.sqrt(alpha_squared.to(u.DIMENSIONLESS)) == (
        pytest.approx(0.8991013, rel=1e-6))


def test_dimension_names_are_readable_in_errors():
    with pytest.raises(u.DimensionalityError) as excinfo:
        (1.0 * u.KG_PER_M3).to(u.MOL_PER_M3)
    message = str(excinfo.value)
    assert 'kg' in message and 'mol' in message
