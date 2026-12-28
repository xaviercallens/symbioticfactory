"""
Symbiotic Factory — Two-flux radiative transfer in a dense culture
==================================================================
Module: twin / radiative.py
License: GNU GPLv3

Stage 1, the light field. Schuster-Schwarzschild two-flux approximation in
the one-term attenuation form, as used by Cornet and Dussap for
photobioreactors.

SOURCE
------
Cornet, J.-F.; Dussap, C.-G. A simple and reliable formula for assessment of
maximum volumetric productivities in photobioreactors. Biotechnol. Prog.
2009, 25, 424-435. doi:10.1002/btpr.138. Post-print: arXiv:2011.05320.
Equation numbers below are that paper's.

Radiative properties for A. platensis are from the same group's earlier work,
tabulated in that paper's Table 1; this repository carries them in
`twin/organism.py`.

THE PROFILE (eq. 16)
--------------------
For a rectangular reactor illuminated on one side by a quasi-collimated
hemispherical incident photon flux density q, the irradiance at depth z is

    G(z) / q = exp( -[(1+alpha)/(2*alpha)] * Ea * C_X * z )

with the LINEAR SCATTERING MODULUS

    alpha = sqrt( Ea / (Ea + 2*b*Es) )

Ea is the mass absorption coefficient, Es the mass scattering coefficient and
b the backscattered fraction. alpha < 1 always: scattering shortens the
penetration depth, and the attenuation coefficient (1+alpha)/(2*alpha)*Ea*C_X
is correspondingly LARGER than Bouguer's Ea*C_X. For A. platensis alpha is
0.899, so the culture attenuates 5.6% faster than absorption alone would say.
Cornet reports alpha between 0.85 and 0.95 for nearly every photosynthetic
microorganism they have measured, so 0.9 is a defensible default for a strain
whose radiative properties are unknown -- within 5% on the final productivity.

WHERE THE FACTOR 2*alpha/(1+alpha) BELONGS
------------------------------------------
It is NOT a prefactor on the profile. At the illuminated wall G(0) = q
exactly; nothing is lost at the boundary in this formulation. The factor
appears only once the profile is INTEGRATED, because the attenuation
coefficient carries its reciprocal:

    <A> = (1/L) * integral(0..L) Ea*C_X*G(z) dz
        = [2*alpha/(1+alpha)] * q * (1 - exp(-kappa*L)) / L

and in physical limitation by light, where the far wall receives nothing,
the exponential vanishes and

    <A>max = [2*alpha/(1+alpha)] * a_light * q.                  (eq. 19, A9)

That is the paper's appendix result, obtained there by a completely
different route -- the Gauss-Ostrogradsky theorem applied to the radiative
flux, so that the volume integral of the absorbed power density equals the
surface photon balance,

    <A> = (1/V) integral(Ea*C_X*G dV) = -(1/V) integral(q . dS).  (eq. A6)

`mean_absorbed_power_density` evaluates the right-hand side and
`mean_absorbed_power_density_from_profile` the left-hand side, by the closed
form of the integral. `tests/test_conservation.py` asserts they agree to
machine precision in the optically thick limit. That is the photon
conservation test of stage 0, and it is why neither the prefactor nor the
attenuation coefficient can be moved: writing the profile as
q*[2*alpha/(1+alpha)]*exp(-alpha*Ea*C_X*z) -- the factor hoisted out front
and the exponent's coefficient inverted -- is a common restatement, and it
breaks the first law by a factor of 1/alpha, about 11% for this organism. It
is wrong in a direction that OVERSTATES absorption, and no tolerance hides
it; the test fails outright.

WHAT THIS MODULE IS NOT
-----------------------
  * It is not a radiative transfer solver. The two-flux method collapses the
    angular dependence of the intensity onto two hemispheres; the real RTE
    needs a discrete-ordinate or Monte-Carlo treatment, and Cornet's group
    publishes those separately. Two-flux is accurate for the INTEGRAL
    quantities this stage needs and is wrong about the angular distribution.
    The paper says as much of eq. (16): "too simple to accurately describe
    the radiant light profile inside the culture medium".
  * It is monochromatic in the sense that Ea, Es and b are PAR-averaged. A
    spectral treatment would carry them per band.
  * The degree of collimation n is fixed at infinity (quasi-collimated) here.
    Cornet's Table 1 states n -> infinity for every light source in the
    validation set; the diffuse case n = 0 is an explicit parameter of
    `kinetics.py` rather than something hidden in this module.
"""

from __future__ import annotations

import math

from . import units as u


def linear_scattering_modulus(absorption_m2_per_kg: u.Quantity,
                              scattering_m2_per_kg: u.Quantity,
                              backscattered_fraction: float) -> float:
    """alpha = sqrt(Ea / (Ea + 2*b*Es)), dimensionless.

    Args:
        absorption_m2_per_kg: Ea, mass absorption coefficient.
        scattering_m2_per_kg: Es, mass scattering coefficient.
        backscattered_fraction: b, in [0, 1].

    Returns:
        float in (0, 1].

    Raises:
        ValueError: if b is outside [0, 1], if Ea is not positive, or if Es
            is negative.
    """
    if not 0.0 <= backscattered_fraction <= 1.0:
        raise ValueError(
            "the backscattered fraction b is a fraction and must lie in "
            f"[0, 1], got {backscattered_fraction}")
    ea = absorption_m2_per_kg.to(u.M2_PER_KG)
    es = scattering_m2_per_kg.to(u.M2_PER_KG)
    if ea <= 0.0:
        raise ValueError(f"Ea must be positive, got {ea} m2/kg")
    if es < 0.0:
        raise ValueError(f"Es cannot be negative, got {es} m2/kg")
    return math.sqrt(ea / (ea + 2.0 * backscattered_fraction * es))


def surface_transmission_factor(alpha: float) -> float:
    """2*alpha/(1+alpha), the factor that survives the depth integration.

    Args:
        alpha: the linear scattering modulus.

    Returns:
        float in (0, 1]; exactly 1 when alpha is 1 (no backscattering).
    """
    if not 0.0 < alpha <= 1.0:
        raise ValueError(
            f"the linear scattering modulus must lie in (0, 1], got {alpha}")
    return 2.0 * alpha / (1.0 + alpha)


def extinction_coefficient(biomass_concentration: u.Quantity,
                           absorption_m2_per_kg: u.Quantity,
                           alpha: float) -> u.Quantity:
    """[(1+alpha)/(2*alpha)] * Ea * C_X, the attenuation coefficient, in m-1.

    This is the reciprocal of `surface_transmission_factor` times Bouguer's
    Ea*C_X: scattering makes the culture darker, never lighter.
    """
    cx = biomass_concentration.to(u.KG_PER_M3)
    if cx < 0.0:
        raise ValueError(f"biomass concentration cannot be negative, got "
                         f"{cx} kg/m3")
    ea = absorption_m2_per_kg.to(u.M2_PER_KG)
    return (ea * cx / surface_transmission_factor(alpha)) * u.PER_M


def irradiance(depth: u.Quantity,
               incident_pfd: u.Quantity,
               biomass_concentration: u.Quantity,
               absorption_m2_per_kg: u.Quantity,
               alpha: float) -> u.Quantity:
    """Local irradiance G(z) inside the culture, Cornet and Dussap eq. (16).

        G(z) = q * exp(-[(1+alpha)/(2*alpha)] * Ea * C_X * z)

    At the illuminated wall this returns `incident_pfd` exactly.

    Args:
        depth: z measured from the illuminated wall, a length.
        incident_pfd: q, hemispherical incident photon flux density.
        biomass_concentration: C_X.
        absorption_m2_per_kg: Ea.
        alpha: linear scattering modulus.

    Returns:
        An irradiance with the same dimension as `incident_pfd`.
    """
    z = depth.to(u.M)
    if z < 0.0:
        raise ValueError("depth is measured from the lit wall and cannot be "
                         f"negative, got {z} m")
    kappa = extinction_coefficient(biomass_concentration,
                                   absorption_m2_per_kg, alpha).to(u.PER_M)
    return math.exp(-kappa * z) * incident_pfd


def penetration_depth(biomass_concentration: u.Quantity,
                      absorption_m2_per_kg: u.Quantity,
                      alpha: float) -> u.Quantity:
    """The e-folding depth of the irradiance, 2*alpha/((1+alpha)*Ea*C_X), in m.

    Raises:
        ZeroDivisionError: at zero biomass, where the light is not attenuated
            at all and the depth is infinite. Callers that may see a sterile
            reactor should branch before calling.
    """
    kappa = extinction_coefficient(biomass_concentration,
                                   absorption_m2_per_kg, alpha).to(u.PER_M)
    if kappa == 0.0:
        raise ZeroDivisionError(
            "the penetration depth is infinite at zero biomass: with no "
            "absorber there is no attenuation. Check C_X before calling.")
    return (1.0 / kappa) * u.M


def mean_absorbed_power_density(incident_pfd: u.Quantity,
                                specific_illuminated_area: u.Quantity,
                                alpha: float) -> u.Quantity:
    """<A>max from the SURFACE photon balance, Cornet eq. (19) and (A9).

        <A>max = [2*alpha/(1+alpha)] * a_light * q

    It holds in physical limitation by light (working illuminated fraction
    gamma <= 1), where no photon reaches the far wall, and it is independent
    of the biomass concentration and of the irradiance profile.

    Args:
        incident_pfd: q, hemispherical incident photon flux density.
        specific_illuminated_area: a_light = S_light / V, in m-1.
        alpha: linear scattering modulus.

    Returns:
        A volumetric photon absorption rate (umol.m-3.s-1 for a PFD in
        umol.m-2.s-1).
    """
    return (surface_transmission_factor(alpha)
            * specific_illuminated_area * incident_pfd)


def mean_absorbed_power_density_from_profile(
        incident_pfd: u.Quantity,
        path_length: u.Quantity,
        biomass_concentration: u.Quantity,
        absorption_m2_per_kg: u.Quantity,
        alpha: float) -> u.Quantity:
    """<A> from the VOLUME integral of Ea*C_X*G(z), in closed form.

        <A> = (1/L) * integral(0..L) Ea*C_X*G(z) dz
            = [2*alpha/(1+alpha)] * q * (1 - exp(-kappa*L)) / L

    This is the left-hand side of Cornet's eq. (A6). For a rectangular
    reactor lit on one side a_light = 1/L, so as the optical thickness grows
    this tends to `mean_absorbed_power_density` EXACTLY -- same value, two
    independent derivations. The difference between them at finite thickness
    is precisely the flux still leaving the far wall, which is what
    `transmitted_pfd` returns.

    Args:
        path_length: L, the full optical depth of the vessel.
    """
    length = path_length.to(u.M)
    if length <= 0.0:
        raise ValueError(f"path length must be positive, got {length} m")
    kappa = extinction_coefficient(biomass_concentration,
                                   absorption_m2_per_kg, alpha).to(u.PER_M)
    optical_thickness = kappa * length
    if optical_thickness == 0.0:
        return 0.0 * (incident_pfd / u.M)
    return (surface_transmission_factor(alpha)
            * (1.0 - math.exp(-optical_thickness))
            * incident_pfd / path_length)


def transmitted_pfd(incident_pfd: u.Quantity,
                    path_length: u.Quantity,
                    biomass_concentration: u.Quantity,
                    absorption_m2_per_kg: u.Quantity,
                    alpha: float) -> u.Quantity:
    """The irradiance still reaching the far wall, G(L).

    Zero (to within floating point) is the definition of physical limitation
    by light: every photon has been absorbed inside the vessel.
    """
    return irradiance(path_length, incident_pfd, biomass_concentration,
                      absorption_m2_per_kg, alpha)


def is_light_limited(incident_pfd: u.Quantity,
                     path_length: u.Quantity,
                     biomass_concentration: u.Quantity,
                     absorption_m2_per_kg: u.Quantity,
                     alpha: float,
                     leak_fraction: float = 0.01) -> bool:
    """True when at most `leak_fraction` of the incident flux reaches the wall.

    Cornet's formula is the MAXIMUM productivity, reached only in physical
    limitation by light. Outside it the formula still bounds the reactor from
    above, but it is no longer the operating point, and reporting it as
    though it were would be the same kind of overclaim this twin has spent
    six commits removing.

    Args:
        leak_fraction: tolerance on the transmitted irradiance, as a fraction
            of the incident PFD. Default 1%.
    """
    if not 0.0 < leak_fraction < 1.0:
        raise ValueError(
            f"leak_fraction must lie in (0, 1), got {leak_fraction}")
    leaving = transmitted_pfd(incident_pfd, path_length,
                              biomass_concentration, absorption_m2_per_kg,
                              alpha)
    return leaving <= leak_fraction * incident_pfd


__all__ = [
    'linear_scattering_modulus', 'surface_transmission_factor',
    'extinction_coefficient', 'irradiance', 'penetration_depth',
    'mean_absorbed_power_density', 'mean_absorbed_power_density_from_profile',
    'transmitted_pfd', 'is_light_limited',
]
