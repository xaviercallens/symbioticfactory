"""
Symbiotic Factory — Light-limited biomass productivity (Cornet coupling)
=======================================================================
Module: twin / kinetics.py
License: GNU GPLv3

Stage 1, the kinetics. The maximum volumetric biomass productivity of a
photobioreactor in physical limitation by light.

SOURCE
------
Cornet, J.-F.; Dussap, C.-G. A simple and reliable formula for assessment of
maximum volumetric productivities in photobioreactors. Biotechnol. Prog.
2009, 25, 424-435, equations (17), (19)-(23). Post-print arXiv:2011.05320.

THE FORMULA (eq. 22)
--------------------
    <r_X>max = (1 - f_d) * rho_M * phi * [2*alpha/(1+alpha)] * a_light
               * (K/m) * ln(1 + m*q/K)

    with  m = (n+2)/(n+1),  the degree-of-collimation correction

For the quasi-collimated field of every lamp in the paper's validation set,
n -> infinity and m = 1, which collapses the last two factors to the familiar

    K * ln(1 + q/K).

The diffuse limit is n = 0 and m = 2. `COLLIMATED` and `DIFFUSE` below are
those two cases; anything between is `collimation_correction(n)`.

UNITS, WHICH ARE THE WHOLE TRICK
--------------------------------
    phi      kg per umol of photons          [kg.umol-1]
    K, q     umol per m2 per s               [umol.m-2.s-1]
    a_light  per m                           [m-1]
    product  kg.umol-1 * umol.m-2.s-1 * m-1 = kg.m-3.s-1

So the result is per SECOND, and the table it is validated against is per
HOUR. A factor of 3600 sits between this module and that table, and it is
the reason `twin/units.py` exists rather than a comment saying "careful".

WHAT IT IS, AND WHAT IT IS NOT
------------------------------
It is a CEILING. The formula gives the productivity of a reactor that is
light-limited and limited by nothing else: carbon, nitrogen, phosphorus,
temperature, pH, dissolved oxygen and mixing are all assumed non-limiting.
A real reactor meets at least one of those first. `stage1.py` applies the
cardinal-temperature term and reports the ceiling alongside it rather than
quietly multiplying them together, because the two have different standing:
the ceiling is predicted a priori from published parameters, the temperature
term is a correlation.

It is also independent of the biomass concentration, of the mixing regime
and of the irradiance profile inside the vessel. That is not an
approximation this module makes; it is the paper's central result, proved
energetically in its appendix, and `twin/radiative.py` carries the proof as
a test. The consequence for design is blunt: once the reactor is
light-limited, stirring harder, or growing denser, buys nothing. Only
a_light, f_d and q move the ceiling.

NO FREE PARAMETERS
------------------
Every value in `organism.py` is published; `a_light` and `f_d` come from the
drawing. Nothing here is fitted. If the model disagrees with an experiment,
the honest options are to report the disagreement or to measure K for the
strain in question -- not to adjust rho_M, phi, Ea, Es or b, all of which
were determined by independent measurements that this formula does not get
to override.
"""

from __future__ import annotations

import math

from . import radiative
from . import units as u
from .geometry import Geometry
from .organism import Organism

#: n -> infinity. Every lamp in Cornet's Table 2 validation set.
COLLIMATED = float('inf')

#: n = 0. An isotropic, fully diffuse incident field.
DIFFUSE = 0.0


def collimation_correction(degree_of_collimation: float = COLLIMATED) -> float:
    """m = (n+2)/(n+1), the correction for a non-collimated incident field.

    Args:
        degree_of_collimation: n, in [0, inf]. 0 is a diffuse field, infinity
            a collimated one.

    Returns:
        float in [1, 2]: 1 when collimated, 2 when diffuse.
    """
    n = degree_of_collimation
    if n < 0.0 or math.isnan(n):
        raise ValueError(
            "the degree of collimation n must lie in [0, inf], where 0 is a "
            f"diffuse field and infinity a collimated one; got {n}")
    if math.isinf(n):
        return 1.0
    return (n + 2.0) / (n + 1.0)


def photosynthetic_efficiency_factor(
        incident_pfd: u.Quantity,
        half_saturation_pfd: u.Quantity,
        degree_of_collimation: float = COLLIMATED) -> float:
    """E_phi = (K/(m*q)) * ln(1 + m*q/K), Cornet eq. (21), dimensionless.

    The fraction of the maximum thermodynamic efficiency rho_M that
    photosynthesis still achieves at this incident flux. It is 1 in the limit
    q -> 0 and falls monotonically; the paper's own worked example gives
    0.9 at 20, 0.53 at 200 and 0.14 at 2000 umol.m-2.s-1 for K = 90, which
    `tests/test_kinetics.py` reproduces.

    This is where "more light" stops meaning "more biomass per photon".

    Returns:
        float in (0, 1].
    """
    q = incident_pfd.to(u.UMOL_PER_M2_PER_S)
    k = half_saturation_pfd.to(u.UMOL_PER_M2_PER_S)
    if q < 0.0:
        raise ValueError(f"the incident PFD cannot be negative, got {q}")
    if k <= 0.0:
        raise ValueError(f"the half saturation constant must be positive, "
                         f"got {k}")
    m = collimation_correction(degree_of_collimation)
    if q == 0.0:
        #: The limit of (K/(m q)) ln(1 + m q / K) as q -> 0.
        return 1.0
    return k / (m * q) * math.log1p(m * q / k)


def maximum_volumetric_productivity(
        organism: Organism,
        geometry: Geometry,
        incident_pfd: u.Quantity,
        degree_of_collimation: float = COLLIMATED,
        linear_scattering_modulus: float = None) -> u.Quantity:
    """<r_X>max, Cornet and Dussap eq. (22), in kg.m-3.s-1.

        <r_X>max = (1-f_d) * rho_M * phi * [2a/(1+a)] * a_light
                   * (K/m) * ln(1 + m*q/K)

    Args:
        organism: supplies rho_M, phi, K and, through Ea/Es/b, alpha.
        geometry: supplies a_light and f_d.
        incident_pfd: q, the MEAN HEMISPHERICAL incident photon flux density
            on S_light. Averaging a non-uniform illumination over the lit
            surface is the caller's job, and for a cylinder lit from one side
            it means a cosine average over the lit half -- see
            `reference_data.py`, where Cornet's PBR 2 needs exactly that.
        degree_of_collimation: n. Defaults to collimated.
        linear_scattering_modulus: alpha. Defaults to the organism's own,
            computed from Ea, Es and b. Pass 0.9 to use Cornet's default for
            an organism whose radiative properties are unmeasured.

    Returns:
        A volumetric productivity, kg.m-3.s-1. Convert for display:
        `.to(u.KG_PER_M3_PER_HOUR)` or `.to(u.G_PER_L_PER_DAY)`.
    """
    alpha = (organism.linear_scattering_modulus
             if linear_scattering_modulus is None
             else linear_scattering_modulus)
    absorbed = radiative.mean_absorbed_power_density(
        incident_pfd, geometry.specific_illuminated_area, alpha)
    #: E_phi carries the whole collimation correction: rho_M*phi*<A>max*E_phi
    #: expands to rho_M*phi*[2a/(1+a)]*a_light*(K/m)*ln(1+m*q/K), which is
    #: eq. (22) term for term. There is no separate m factor to apply.
    efficiency = photosynthetic_efficiency_factor(
        incident_pfd, organism.half_saturation_pfd, degree_of_collimation)
    return ((1.0 - geometry.dark_volume_fraction)
            * organism.maximum_energetic_yield
            * organism.mass_quantum_yield
            * absorbed * efficiency)


def thermodynamic_efficiency(
        organism: Organism,
        incident_pfd: u.Quantity,
        degree_of_collimation: float = COLLIMATED,
        efficiency_at_compensation: float = 0.18) -> float:
    """The reactor's thermodynamic efficiency of light conversion.

        eta_th = eta_th(compensation) * E_phi(q)

    Args:
        efficiency_at_compensation: the maximum thermodynamic efficiency of
            photosynthesis at the compensation point. Cornet takes 18% for
            cyanobacteria.

    Returns:
        float: a fraction, not a percentage.
    """
    if not 0.0 < efficiency_at_compensation <= 1.0:
        raise ValueError(
            "the efficiency at the compensation point is a fraction and must "
            f"lie in (0, 1], got {efficiency_at_compensation}")
    return efficiency_at_compensation * photosynthetic_efficiency_factor(
        incident_pfd, organism.half_saturation_pfd, degree_of_collimation)


def biomass_yield_on_photons(
        organism: Organism,
        geometry: Geometry,
        incident_pfd: u.Quantity,
        degree_of_collimation: float = COLLIMATED,
        linear_scattering_modulus: float = None) -> u.Quantity:
    """Dry biomass produced per mole of photons INCIDENT on S_light, g/mol.

        Y = <r_X>max / (a_light * q)

    a_light cancels, so this depends only on the organism, on q and on f_d:
    geometry sets how much biomass a reactor makes, but not how efficiently
    it uses each photon that arrives.

    This is the quantity `00_Orchestrator/energy_carbon.py` takes as its
    parameter `yield_on_light_g_per_mol` and currently ASSUMES to be 1.0.
    `twin/energy_link.py` replaces that assumption with this derivation.

    Returns:
        A mass per amount of substance, g/mol.
    """
    productivity = maximum_volumetric_productivity(
        organism, geometry, incident_pfd, degree_of_collimation,
        linear_scattering_modulus)
    incident_photon_rate = geometry.specific_illuminated_area * incident_pfd
    if incident_photon_rate.to(u.UMOL_PER_M3_PER_S) == 0.0:
        raise ValueError(
            "the yield per photon is undefined at zero incident flux")
    return productivity / incident_photon_rate


def required_specific_illuminated_area(
        organism: Organism,
        target_productivity: u.Quantity,
        incident_pfd: u.Quantity,
        dark_volume_fraction: float = 0.0,
        degree_of_collimation: float = COLLIMATED,
        linear_scattering_modulus: float = None) -> u.Quantity:
    """The a_light a target productivity needs at a given incident flux, m-1.

    Equation (22) inverted. a_light enters linearly, so this is exact, and it
    turns a productivity claim into a geometric one that a drawing can be
    checked against.

    Returns:
        a_light, in m-1.
    """
    if target_productivity.to(u.KG_PER_M3_PER_S) <= 0.0:
        raise ValueError(
            "the target productivity must be positive, got "
            f"{target_productivity.to(u.KG_PER_M3_PER_S)} kg.m-3.s-1")
    alpha = (organism.linear_scattering_modulus
             if linear_scattering_modulus is None
             else linear_scattering_modulus)
    per_unit_area = (
        (1.0 - dark_volume_fraction)
        * organism.maximum_energetic_yield
        * organism.mass_quantum_yield
        * radiative.surface_transmission_factor(alpha)
        * incident_pfd
        * photosynthetic_efficiency_factor(
            incident_pfd, organism.half_saturation_pfd,
            degree_of_collimation))
    #: [kg.m-3.s-1] / [kg.m-2.s-1] = [m-1]; the units layer checks it.
    return target_productivity / per_unit_area


__all__ = [
    'COLLIMATED', 'DIFFUSE', 'collimation_correction',
    'photosynthetic_efficiency_factor', 'maximum_volumetric_productivity',
    'thermodynamic_efficiency', 'biomass_yield_on_photons',
    'required_specific_illuminated_area',
]
