"""
Symbiotic Factory — The four conservation laws of stage 0
========================================================
License: GNU GPLv3

Carbon, nitrogen, photons, energy. Each is checked against a case built by
hand, and the first three close to MACHINE precision rather than to a
tolerance -- they are identities between two expressions for the same
quantity, not numerical agreements.

    CARBON    total C = DIC + C_X * (mol C per kg) is a constant of the
              motion of a closed reactor. Checked twice: the residual of
              d(total)/dt at an arbitrary state, which is exactly zero; and
              the drift over a seven-day integrated batch, which is bounded
              by the solver's tolerance and in practice is a few ulp.
    NITROGEN  the same, for nitrate.
    PHOTONS   the volume integral of the absorbed power density equals the
              surface photon balance, in the optically thick limit, exactly.
              This is Cornet's eq. (A6) and it is the reason the irradiance
              profile cannot be written with the factor 2a/(1+a) hoisted out
              in front of the exponential.
    ENERGY    the biomass produced carries at most rho_M of the absorbed
              radiant energy, with equality only in the limit q -> 0. The
              efficiency factor E_phi is bounded by 1 for every positive
              flux, which is the first law for this coupling.

Run: pytest software_and_ai/digital_twin/tests
"""

import math

import pytest

from twin import balances, carbonate, gas_transfer, geometry, integrate
from twin import kinetics, organism as organism_module, radiative
from twin import units as u
from twin.state import ReactorConditions, ReactorState

PASCAL = u.JOULE / u.M3


@pytest.fixture(scope="module")
def organism():
    return organism_module.arthrospira_platensis()


@pytest.fixture(scope="module")
def vessel():
    return geometry.cylinder_radial(0.7028 * u.M, 1000.0 * u.LITRE)


@pytest.fixture(scope="module")
def conditions():
    return ReactorConditions(
        alkalinity=carbonate.zarrouk_alkalinity(),
        incident_pfd=200.0 * u.UMOL_PER_M2_PER_S,
        co2_partial_pressure=2000.0 * PASCAL,
        o2_partial_pressure=gas_transfer.P_O2_AIR_PA * PASCAL,
        kla=gas_transfer.DEFAULT_KLA)


def a_state(biomass_g_per_L=0.2, dic_fraction=0.90):
    """A hand-built state: a young culture in Zarrouk's medium at 36 C."""
    alkalinity = carbonate.zarrouk_alkalinity()
    return ReactorState(
        biomass=biomass_g_per_L * u.G_PER_L,
        dissolved_inorganic_carbon=dic_fraction * alkalinity,
        dissolved_nitrogen=30.0 * u.MOL_PER_M3,
        dissolved_phosphorus=2.0 * u.MOL_PER_M3,
        dissolved_oxygen=0.25 * u.MOL_PER_M3,
        temperature=309.15 * u.KELVIN)


# =============================================================================
# 1. CARBON
# =============================================================================

def test_carbon_balance_closes_exactly_at_an_arbitrary_state(
        organism, vessel, conditions):
    """d(total carbon)/dt is EXACTLY zero in a closed reactor."""
    for biomass in (0.01, 0.2, 1.0, 5.0):
        state = a_state(biomass_g_per_L=biomass)
        residual = balances.carbon_closure_residual(
            state, conditions, organism, vessel)
        assert residual == 0.0, (
            f"total carbon drifts at {residual:.3e} mol.m-3.s-1 with "
            f"C_X = {biomass} g/L. The DIC sink and the biomass source are "
            "the same product with opposite signs, so this is not a "
            "tolerance question.")


def test_nitrogen_balance_closes_exactly_at_an_arbitrary_state(
        organism, vessel, conditions):
    """d(total nitrogen)/dt is EXACTLY zero in a closed reactor."""
    for biomass in (0.01, 0.2, 1.0, 5.0):
        state = a_state(biomass_g_per_L=biomass)
        residual = balances.nitrogen_closure_residual(
            state, conditions, organism, vessel)
        assert residual == 0.0, (
            f"total nitrogen drifts at {residual:.3e} mol.m-3.s-1")


def test_carbon_and_nitrogen_survive_a_seven_day_integrated_batch(
        organism, vessel, conditions):
    """The conserved totals do not move over a real trajectory.

    The bound is the integrator's own tolerance, not an arbitrary epsilon:
    rtol is 1e-8, so a relative drift beyond ~1e-10 would mean the solver is
    being asked to hold something the right-hand side does not conserve.
    """
    state = a_state()

    def derivative(_t, current):
        return balances.closed_batch_derivative(
            current, conditions, organism, vessel, sparging=False)

    trajectory = integrate.integrate(derivative, state, 7.0 * u.DAY)
    before = balances.conserved_totals(trajectory.initial, organism)
    after = balances.conserved_totals(trajectory.final, organism)

    for element in ('carbon', 'nitrogen', 'phosphorus'):
        start = before[element].to(u.MOL_PER_M3)
        end = after[element].to(u.MOL_PER_M3)
        drift = abs(end / start - 1.0)
        assert drift < 1e-10, (
            f"total {element} drifted by {drift:.3e} over seven days, "
            f"from {start:.6f} to {end:.6f} mol/m3, against an integrator "
            f"rtol of {trajectory.rtol:.0e}")

    #: And the culture actually grew, or the test above is vacuous.
    assert (trajectory.final.biomass.to(u.G_PER_L)
            > 3.0 * trajectory.initial.biomass.to(u.G_PER_L))


def test_sparging_breaks_the_carbon_closure_which_is_the_point(
        organism, vessel, conditions):
    """With the gas phase open, total carbon is NOT conserved.

    This is the control on the test above: if the closure held with sparging
    on, the gas-transfer term would not be doing anything.
    """
    state = a_state()
    closed = balances.closed_batch_derivative(
        state, conditions, organism, vessel, sparging=False)
    sparged = balances.closed_batch_derivative(
        state, conditions, organism, vessel, sparging=True)
    assert (closed[1].to(u.MOL_PER_M3 / u.S)
            != sparged[1].to(u.MOL_PER_M3 / u.S))


# =============================================================================
# 3. PHOTONS
# =============================================================================

def test_photon_balance_closes_exactly_in_the_optically_thick_limit(
        organism):
    """Cornet eq. (A6): the volume integral equals the surface balance.

    Two independent derivations of <A>max -- a depth integral of
    Ea*C_X*G(z) and a photon balance at the boundary -- must give the same
    number, bit for bit, once no photon reaches the far wall.
    """
    alpha = organism.linear_scattering_modulus
    path_length = 0.08 * u.M
    a_light = (1.0 / path_length.to(u.M)) * u.PER_M
    incident = 200.0 * u.UMOL_PER_M2_PER_S

    surface = radiative.mean_absorbed_power_density(
        incident, a_light, alpha).to(u.UMOL_PER_M3_PER_S)

    for biomass_g_per_L in (5.0, 20.0, 50.0, 200.0):
        profile = radiative.mean_absorbed_power_density_from_profile(
            incident, path_length, biomass_g_per_L * u.G_PER_L,
            organism.absorption_coefficient, alpha).to(u.UMOL_PER_M3_PER_S)
        assert profile == surface, (
            f"the photon balance does not close at C_X = {biomass_g_per_L} "
            f"g/L: the depth integral gives {profile!r} and the surface "
            f"balance {surface!r}. A ratio of 1/alpha = "
            f"{1.0 / alpha:.4f} here would mean the irradiance profile has "
            "the factor 2a/(1+a) in front of the exponential instead of its "
            "reciprocal inside it.")


def test_the_photon_balance_residual_is_exactly_the_transmitted_flux(
        organism):
    """At finite optical thickness, the gap IS what leaves the far wall.

    This is the stronger statement: not only do the two agree when nothing
    escapes, their difference when something does escape is accounted for,
    to the last bit.
    """
    alpha = organism.linear_scattering_modulus
    path_length = 0.08 * u.M
    a_light = (1.0 / path_length.to(u.M)) * u.PER_M
    incident = 200.0 * u.UMOL_PER_M2_PER_S
    biomass = 1.0 * u.G_PER_L

    surface = radiative.mean_absorbed_power_density(
        incident, a_light, alpha).to(u.UMOL_PER_M3_PER_S)
    profile = radiative.mean_absorbed_power_density_from_profile(
        incident, path_length, biomass, organism.absorption_coefficient,
        alpha).to(u.UMOL_PER_M3_PER_S)
    transmitted = radiative.transmitted_pfd(
        incident, path_length, biomass, organism.absorption_coefficient,
        alpha).to(u.UMOL_PER_M2_PER_S)

    missing_fraction = (surface - profile) / surface
    escaping_fraction = transmitted / incident.to(u.UMOL_PER_M2_PER_S)
    assert missing_fraction == pytest.approx(escaping_fraction, rel=1e-12)


def test_the_irradiance_at_the_lit_wall_is_the_incident_flux(organism):
    """G(0) = q. Nothing is lost at the boundary in this formulation."""
    incident = 200.0 * u.UMOL_PER_M2_PER_S
    at_wall = radiative.irradiance(
        0.0 * u.M, incident, 1.0 * u.G_PER_L,
        organism.absorption_coefficient, organism.linear_scattering_modulus)
    assert at_wall.to(u.UMOL_PER_M2_PER_S) == pytest.approx(200.0, rel=1e-15)


def test_scattering_can_only_darken_a_culture(organism):
    """The attenuation coefficient exceeds Bouguer's Ea*C_X, never the reverse."""
    biomass = 1.0 * u.G_PER_L
    kappa = radiative.extinction_coefficient(
        biomass, organism.absorption_coefficient,
        organism.linear_scattering_modulus).to(u.PER_M)
    bouguer = (organism.absorption_coefficient.to(u.M2_PER_KG)
               * biomass.to(u.KG_PER_M3))
    assert kappa > bouguer
    #: And with no backscattering at all the two coincide.
    assert radiative.extinction_coefficient(
        biomass, organism.absorption_coefficient, 1.0).to(u.PER_M) == (
            pytest.approx(bouguer, rel=1e-15))


# =============================================================================
# 4. ENERGY
# =============================================================================

def test_the_efficiency_factor_never_exceeds_one(organism):
    """E_phi <= 1 for every positive flux: the first law for this coupling."""
    for q in (1e-6, 0.1, 1.0, 20.0, 90.0, 200.0, 2000.0, 1e5, 1e7):
        factor = kinetics.photosynthetic_efficiency_factor(
            q * u.UMOL_PER_M2_PER_S, organism.half_saturation_pfd)
        assert 0.0 < factor <= 1.0, (
            f"E_phi = {factor} at q = {q} umol/m2/s. Above 1 the reactor "
            "would convert light above its maximum thermodynamic yield.")


def test_the_efficiency_factor_tends_to_one_only_as_the_flux_vanishes(
        organism):
    """Equality in eq. (20) holds in the limit q -> 0 and nowhere else."""
    assert kinetics.photosynthetic_efficiency_factor(
        0.0 * u.UMOL_PER_M2_PER_S, organism.half_saturation_pfd) == 1.0
    previous = 1.0
    for q in (0.001, 0.01, 0.1, 1.0, 10.0, 100.0, 1000.0):
        factor = kinetics.photosynthetic_efficiency_factor(
            q * u.UMOL_PER_M2_PER_S, organism.half_saturation_pfd)
        assert factor < previous, (
            "the efficiency factor must fall monotonically with flux")
        previous = factor


def test_energy_closes_against_the_absorbed_radiant_power(organism, vessel):
    """<r_X>max / (phi * <A>max) equals rho_M * E_phi, to machine precision.

    The productivity is not an independent quantity: it is the absorbed
    photon flux times a quantum yield times an efficiency that is bounded
    by one. Expanding it and dividing the absorption back out must return
    exactly rho_M * E_phi, or the two sides of the coupling disagree.
    """
    alpha = organism.linear_scattering_modulus
    for q_value in (20.0, 200.0, 2000.0):
        q = q_value * u.UMOL_PER_M2_PER_S
        productivity = kinetics.maximum_volumetric_productivity(
            organism, vessel, q)
        absorbed = radiative.mean_absorbed_power_density(
            q, vessel.specific_illuminated_area, alpha)
        ratio = (productivity / (organism.mass_quantum_yield * absorbed)
                 ).to(u.DIMENSIONLESS)
        expected = (organism.maximum_energetic_yield
                    * kinetics.photosynthetic_efficiency_factor(
                        q, organism.half_saturation_pfd))
        assert ratio == pytest.approx(expected, rel=1e-15)
        #: And it never exceeds the maximum energetic yield itself.
        assert ratio <= organism.maximum_energetic_yield


def test_cornets_own_worked_efficiency_example(organism):
    """The paper's Discussion: 0.9, 0.53, 0.14 and eta_th 16%, 9%, 3%.

    "increasing a quasi-collimated incident flux q from 20 umol.m-2.s-1 to
     200 umol.m-2.s-1 and then to 2000 umol.m-2.s-1 [...] leads to increase
     the PBR productivity roughly by 6 and then by 16, but with respective
     efficiencies [...] equal to 0.9, 0.53 and finally 0.14."

    This is an independent check on the logarithmic term: it uses no
    geometry, no a_light and no rho_M, only K, and it is the paper's own
    arithmetic rather than this repository's.
    """
    expected_efficiency = {20.0: 0.9, 200.0: 0.53, 2000.0: 0.14}
    for q_value, published in expected_efficiency.items():
        factor = kinetics.photosynthetic_efficiency_factor(
            q_value * u.UMOL_PER_M2_PER_S, organism.half_saturation_pfd)
        assert round(factor, 2) == pytest.approx(published, abs=0.005), (
            f"E_phi at {q_value} umol/m2/s is {factor:.4f}, and the paper "
            f"prints {published}")

    #: eta_th = 18% at the compensation point, giving 16%, 9%, 3%.
    expected_eta = {20.0: 16.0, 200.0: 9.0, 2000.0: 3.0}
    for q_value, published in expected_eta.items():
        eta = 100.0 * kinetics.thermodynamic_efficiency(
            organism, q_value * u.UMOL_PER_M2_PER_S)
        assert round(eta) == pytest.approx(published, abs=0.5), (
            f"eta_th at {q_value} umol/m2/s is {eta:.2f}%, and the paper "
            f"prints {published}%")

    #: "roughly by 6 and then by 16" -- the productivity ratios.
    k = organism.half_saturation_pfd.to(u.UMOL_PER_M2_PER_S)
    def integrated(q):
        return k * math.log1p(q / k)
    assert integrated(200.0) / integrated(20.0) == pytest.approx(6.0, abs=0.2)
    assert integrated(2000.0) / integrated(20.0) == pytest.approx(16.0,
                                                                  abs=0.4)
