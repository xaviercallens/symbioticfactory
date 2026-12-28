"""
Symbiotic Factory — The biology stage 1 makes explicit
=====================================================
License: GNU GPLv3

Three things this repository asserted implicitly before, each of which
differs between the two organisms it models:

  * gamma, the working illuminated fraction. For a CYANOBACTERIUM light
    inhibits respiration, so r_X = 0 in the dark volume and the maximum is
    reached for any gamma <= 1. For a EUKARYOTIC MICROALGA respiration
    continues in the dark, so gamma must be exactly 1 or the dark volume
    subtracts from the yield. Cornet and Dussap, sections 3.3 and 3.4.3.
  * the operating pH. Arthrospira is an alkaliphile at 9.5-10.5, and that pH
    is a CONSEQUENCE of carbon drawdown at fixed alkalinity, not a setpoint.
  * the cardinal temperatures, which differ between the two species and must
    not be shared.

Run: pytest software_and_ai/digital_twin/tests
"""

import importlib.util
import sys
from pathlib import Path

import pytest

from twin import carbonate, gamma, geometry, organism as organism_module
from twin import temperature
from twin import units as u

TWIN_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def organism():
    return organism_module.arthrospira_platensis()


@pytest.fixture(scope="module")
def eukaryote(organism):
    """The same organism with the one flag flipped, to isolate its effect."""
    from dataclasses import replace
    return replace(organism, name='a eukaryotic microalga',
                   respires_in_the_dark=True,
                   cardinal_temperatures_C=(5.0, 30.0, 40.0))


# =============================================================================
# gamma
# =============================================================================

def test_a_cyanobacterium_reaches_its_maximum_at_any_illuminated_fraction(
        organism):
    assert organism.is_cyanobacterium
    for value in (0.05, 0.2, 0.5, 0.9, 1.0):
        assert gamma.productivity_is_at_maximum(value, organism), (
            f"a cyanobacterium at gamma = {value} should already be at its "
            "maximum: light inhibits its respiration, so the dark volume is "
            "idle rather than consuming")


def test_a_eukaryote_needs_gamma_exactly_one(eukaryote):
    assert eukaryote.respires_in_the_dark
    for value in (0.05, 0.5, 0.9, 0.999):
        assert not gamma.productivity_is_at_maximum(value, eukaryote), (
            f"a eukaryotic microalga at gamma = {value} is NOT at its "
            "maximum: its mitochondria keep respiring in the dark volume")
    assert gamma.productivity_is_at_maximum(1.0, eukaryote)


def test_the_requirement_differs_between_the_two_organisms(organism,
                                                           eukaryote):
    assert gamma.gamma_requirement(eukaryote) == 1.0
    assert gamma.gamma_requirement(organism) < 1.0


def test_the_dark_volume_penalty_is_zero_for_a_cyanobacterium_only(
        organism, eukaryote):
    """The sign of the dark volume: zero against negative."""
    respiration = 1e-7 * u.KG_PER_M3_PER_S
    assert gamma.dark_volume_respiration_penalty(
        0.5, organism, respiration).to(u.KG_PER_M3_PER_S) == 0.0
    penalty = gamma.dark_volume_respiration_penalty(
        0.5, eukaryote, respiration).to(u.KG_PER_M3_PER_S)
    assert penalty == pytest.approx(0.5e-7)


def test_the_compensation_depth_shrinks_as_the_culture_thickens(organism):
    incident = 200.0 * u.UMOL_PER_M2_PER_S
    depths = [gamma.compensation_depth(incident, c * u.G_PER_L,
                                       organism).to(u.M)
              for c in (0.1, 0.5, 1.0, 2.0, 5.0)]
    assert depths == sorted(depths, reverse=True)
    #: At 1 g/L and 200 umol/m2/s the lit layer is a few centimetres, which
    #: is why a 703 mm vessel is mostly dark.
    at_one = gamma.compensation_depth(incident, 1.0 * u.G_PER_L,
                                      organism).to(u.M)
    assert 0.005 < at_one < 0.10


def test_gamma_is_a_volume_fraction_for_a_cylinder_not_a_depth_fraction(
        organism):
    """The squared term: at z_C/R = 0.5 a slab says 0.50 and a cylinder 0.75."""
    radius = 0.35 * u.M
    incident = 200.0 * u.UMOL_PER_M2_PER_S
    for biomass in (0.2, 1.0, 3.0):
        concentration = biomass * u.G_PER_L
        z_c = gamma.compensation_depth(incident, concentration,
                                       organism).to(u.M)
        if z_c >= radius.to(u.M):
            continue
        cylinder = gamma.working_illuminated_fraction_cylinder(
            incident, concentration, organism, radius)
        slab = z_c / radius.to(u.M)
        assert cylinder > slab, (
            "a lit annulus holds more volume than the same depth of slab")
        expected = 1.0 - ((radius.to(u.M) - z_c) / radius.to(u.M)) ** 2
        assert cylinder == pytest.approx(expected, rel=1e-12)


def test_the_1000_litre_vessel_is_mostly_dark_at_working_density(organism):
    """gamma is small, and for this organism that is not a problem."""
    vessel = geometry.cylinder_radial(0.7028 * u.M, 1000.0 * u.LITRE)
    fraction = gamma.working_illuminated_fraction_cylinder(
        500.0 * u.UMOL_PER_M2_PER_S, 1.0 * u.G_PER_L, organism,
        0.5 * 0.7028 * u.M)
    assert 0.0 < fraction < 0.5
    #: And the maximum is still reached, because of the biology above.
    assert gamma.productivity_is_at_maximum(fraction, organism)
    assert vessel.dark_volume_fraction == 0.0


# =============================================================================
# pH
# =============================================================================

def test_zarrouk_medium_starts_at_the_ph_of_a_bicarbonate_solution():
    """16.8 g/L NaHCO3 is 0.200 mol/L of alkalinity and pH 8.27 at 35 C."""
    alkalinity = carbonate.zarrouk_alkalinity()
    assert alkalinity.to(u.MOL_PER_L) == pytest.approx(0.2, abs=0.001)
    system = carbonate.CarbonateSystem(308.15 * u.KELVIN)
    ph = system.ph(alkalinity, alkalinity)
    assert ph == pytest.approx(8.27, abs=0.05)


def test_the_operating_ph_comes_from_carbon_drawdown_not_a_setpoint():
    """Taking DIC out at fixed alkalinity drives the pH into the window."""
    system = carbonate.CarbonateSystem(308.15 * u.KELVIN)
    alkalinity = carbonate.zarrouk_alkalinity()
    previous = 0.0
    for fraction in (1.0, 0.95, 0.9, 0.85, 0.8):
        ph = system.ph(fraction * alkalinity, alkalinity)
        assert ph > previous, "removing DIC must raise the pH"
        previous = ph
    #: 80% of the carbon left puts the culture in its window.
    assert carbonate.is_in_operating_window(
        system.ph(0.8 * alkalinity, alkalinity))
    #: A fresh medium is NOT yet in it.
    assert not carbonate.is_in_operating_window(
        system.ph(alkalinity, alkalinity))


def test_dissolved_co2_is_a_tiny_fraction_of_dic_in_the_window():
    """Why feeding the model only CO2(aq) would starve a thriving culture."""
    system = carbonate.CarbonateSystem(308.15 * u.KELVIN)
    alkalinity = carbonate.zarrouk_alkalinity()
    species = system.speciation(0.8 * alkalinity, alkalinity)
    assert species['co2_fraction'] < 1e-3
    assert species['hco3_fraction'] > 0.5
    #: The three fractions are a partition of DIC, exactly.
    total = (species['co2_fraction'] + species['hco3_fraction']
             + species['co3_fraction'])
    assert total == pytest.approx(1.0, abs=1e-15)


def test_the_published_pk_values_at_25_degrees():
    system = carbonate.CarbonateSystem(298.15 * u.KELVIN)
    assert system.pk1 == pytest.approx(6.352, abs=1e-9)
    assert system.pk2 == pytest.approx(10.329, abs=1e-9)
    assert system.pkw == pytest.approx(13.997, abs=1e-9)


def test_ph_and_alkalinity_are_inverse_of_each_other():
    """The bisection inverts alkalinity_at_ph, to its own tolerance."""
    system = carbonate.CarbonateSystem(308.15 * u.KELVIN)
    dic = 0.18 * u.MOL_PER_L
    for target_ph in (8.0, 9.0, 9.8, 10.5):
        alkalinity = system.alkalinity_at_ph(target_ph, dic)
        assert system.ph(dic, alkalinity) == pytest.approx(target_ph,
                                                           abs=1e-9)


def test_an_unreachable_alkalinity_raises_rather_than_returning_a_ph():
    """The solver reports an impossible input instead of a bracket endpoint.

    The reachable band is wide, because hydroxide alone carries alkalinity at
    high pH: at 35 C and negligible DIC, pH 14 reaches 2.09 mol/L. So a
    carbon-free medium at 0.2 mol/L of alkalinity is physically fine -- it is
    simply caustic, at pH 12.98 -- and the function returns that rather than
    pretending it is an error. What it refuses is alkalinity genuinely
    outside the band.
    """
    system = carbonate.CarbonateSystem(308.15 * u.KELVIN)
    assert system.ph(1e-6 * u.MOL_PER_L, 0.2 * u.MOL_PER_L) == (
        pytest.approx(12.98, abs=0.05))
    with pytest.raises(ValueError, match='not reachable'):
        system.ph(1e-6 * u.MOL_PER_L, 5.0 * u.MOL_PER_L)
    with pytest.raises(ValueError, match='not reachable'):
        system.ph(0.2 * u.MOL_PER_L, -1.0 * u.MOL_PER_L)


def test_negative_dic_raises():
    system = carbonate.CarbonateSystem(308.15 * u.KELVIN)
    with pytest.raises(ValueError, match='cannot be negative'):
        system.ph(-0.1 * u.MOL_PER_L, 0.2 * u.MOL_PER_L)


# =============================================================================
# temperature
# =============================================================================

def test_the_ctmi_matches_the_one_already_in_chlorella_flux():
    """The duplication in twin/temperature.py is pinned against its original.

    If these ever diverge, one of the two files is wrong and this says which
    pair to compare.
    """
    spec = importlib.util.spec_from_file_location(
        'sf_chlorella_for_ctmi',
        TWIN_DIR / '05_WETWARE_Simulations' / 'chlorella_flux.py')
    chlorella = importlib.util.module_from_spec(spec)
    sys.modules['sf_chlorella_for_ctmi'] = chlorella
    spec.loader.exec_module(chlorella)

    cardinals = (chlorella.T_MIN_C, chlorella.T_OPT_C, chlorella.T_MAX_C)
    for t in [0.0, 4.0, 5.0, 10.0, 20.0, 25.0, 30.0, 35.0, 39.0, 40.0, 45.0]:
        model = chlorella.ChlorellaPhotosynthesisModel(temperature_C=t)
        assert temperature.cardinal_temperature_factor(t, *cardinals) == (
            model.temperature_factor()), (
            f"the CTMI terms disagree at {t} C: twin/temperature.py gives "
            f"{temperature.cardinal_temperature_factor(t, *cardinals)} and "
            f"05_WETWARE_Simulations/chlorella_flux.py gives "
            f"{model.temperature_factor()}")


def test_the_ctmi_is_one_at_the_optimum_and_zero_outside(organism):
    t_min, t_opt, t_max = organism.cardinal_temperatures_C
    assert temperature.cardinal_temperature_factor(
        t_opt, t_min, t_opt, t_max) == pytest.approx(1.0, abs=1e-12)
    assert temperature.cardinal_temperature_factor(
        t_min, t_min, t_opt, t_max) == 0.0
    assert temperature.cardinal_temperature_factor(
        t_max, t_min, t_opt, t_max) == 0.0
    assert temperature.cardinal_temperature_factor(
        t_min - 1.0, t_min, t_opt, t_max) == 0.0
    assert temperature.cardinal_temperature_factor(
        t_max + 1.0, t_min, t_opt, t_max) == 0.0


def test_the_ctmi_can_only_ever_reduce_a_rate(organism):
    t_min, t_opt, t_max = organism.cardinal_temperatures_C
    for t in [t_min + 0.01 * i * (t_max - t_min) for i in range(101)]:
        assert 0.0 <= temperature.cardinal_temperature_factor(
            t, t_min, t_opt, t_max) <= 1.0


def test_the_two_organisms_do_not_share_cardinal_temperatures(organism,
                                                              eukaryote):
    assert organism.cardinal_temperatures_C != (
        eukaryote.cardinal_temperatures_C)
    #: Arthrospira is cultivated at 35-36 C, where Chlorella is past its
    #: optimum of 30.
    at_36_arthrospira = temperature.factor_for_organism(
        (36.0 + 273.15) * u.KELVIN, organism)
    at_36_chlorella = temperature.factor_for_organism(
        (36.0 + 273.15) * u.KELVIN, eukaryote)
    assert at_36_arthrospira > at_36_chlorella
    assert at_36_arthrospira == pytest.approx(1.0, abs=0.01)


def test_the_cardinal_temperatures_must_be_ordered(organism):
    with pytest.raises(ValueError):
        temperature.cardinal_temperature_factor(30.0, 40.0, 35.0, 45.0)
    from dataclasses import replace
    with pytest.raises(ValueError):
        replace(organism, cardinal_temperatures_C=(45.0, 36.0, 15.0))
