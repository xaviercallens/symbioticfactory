"""
Symbiotic Factory — The working illuminated fraction gamma
==========================================================
Module: twin / gamma.py
License: GNU GPLv3

Stage 1. gamma is the fraction of the working volume in which the irradiance
is still above the compensation point G_C, i.e. where net photosynthesis is
positive. It is set by the culture's own self-shading, and it moves as the
biomass grows; it is NOT the same thing as f_d, the volume a reactor leaves
unlit by construction.

THE DISTINCTION THIS MODULE EXISTS FOR
--------------------------------------
Whether gamma matters at all depends on which kind of organism is in the
vessel, and this repository has two of them.

  CYANOBACTERIUM (Arthrospira platensis -- this repository's 02_WATER
  cycloreactor). Light inhibits respiration. There is no compartmentation to
  keep a respiring mitochondrion running next to a photosystem, so in the
  dark volume r_X = 0: the cells there neither grow nor consume biomass.
  Cornet and Dussap, section 3.3: the maximum productivity "appears
  completely independent of the illuminated fraction gamma" and is reached
  "as soon as the physical limitation by light is established", i.e. for ANY
  gamma <= 1. Operating at gamma < 1 wastes no photons; it only means some
  volume is idle. That is also why batch cultures of Arthrospira show the
  LINEAR biomass time course the paper reports, instead of an exponential
  one: the productivity stops depending on how much biomass there is.

  EUKARYOTIC MICROALGA (Chlorella vulgaris --
  05_WETWARE_Simulations/chlorella_flux.py, and the OpenCycloInitiative
  reactor). Chloroplasts and mitochondria are separate compartments, so
  mitochondrial respiration continues in the dark. Every cubic metre below
  the compensation point is then a NET CONSUMER of biomass, and the
  productivity integral acquires a second, negative term. Cornet is explicit:
  for eukaryotes "the working illuminated fraction gamma must be rigorously
  equal to 1" to reach the maximum. gamma < 1 does not idle volume, it
  subtracts from the yield.

Nothing in this repository made that distinction before. It is a factor on
the productivity of a dark zone, and the two organisms differ in the SIGN of
it: zero against negative. So it is an explicit property of the organism
(`Organism.respires_in_the_dark`) and `gamma_requirement` below returns what
that organism actually requires, rather than a single number that happens to
be right for cyanobacteria and silently wrong for Chlorella.

THE COMPENSATION POINT
----------------------
G_C is the irradiance at which gross photosynthesis exactly balances
respiration. Cornet's derivation of eq. (17) assumes 1 + G_C/K ~= 1, i.e.
that the compensation irradiance is small against the half-saturation
constant; for A. platensis G_C is of order 1-10 umol.m-2.s-1 against K = 90,
so the assumption holds to within about 10% at the top of that range. This
module keeps G_C as an explicit argument rather than burying the
approximation, and `compensation_depth` reports where in the vessel it falls.
"""

from __future__ import annotations

import math

from . import radiative
from . import units as u
from .geometry import Geometry
from .organism import Organism

#: Compensation irradiance for Arthrospira platensis, umol.m-2.s-1. The
#: literature places it between about 1 and 10; 5 is the middle, and the
#: results of this module are reported WITH the value used, because nothing
#: here pins it better than an order of magnitude.
DEFAULT_COMPENSATION_PFD_UMOL_PER_M2_PER_S = 5.0


def compensation_depth(incident_pfd: u.Quantity,
                       biomass_concentration: u.Quantity,
                       organism: Organism,
                       compensation_pfd: u.Quantity = None,
                       linear_scattering_modulus: float = None) -> u.Quantity:
    """The depth z_C at which G(z) falls to the compensation irradiance, in m.

    Inverting the two-flux profile G(z) = q*exp(-kappa*z):

        z_C = ln(q / G_C) / kappa,     kappa = [(1+a)/(2a)] * Ea * C_X

    Returns:
        A length. Zero when the incident flux is already at or below G_C,
        which means the whole vessel is dark.

    Raises:
        ZeroDivisionError: at zero biomass, where nothing attenuates the
            light and the compensation point is never reached.
    """
    g_c = (compensation_pfd if compensation_pfd is not None
           else DEFAULT_COMPENSATION_PFD_UMOL_PER_M2_PER_S
           * u.UMOL_PER_M2_PER_S)
    q = incident_pfd.to(u.UMOL_PER_M2_PER_S)
    gc = g_c.to(u.UMOL_PER_M2_PER_S)
    if gc <= 0.0:
        raise ValueError(
            "the compensation irradiance must be positive; at zero there is "
            "no dark volume by definition and gamma is always 1")
    if q <= gc:
        return 0.0 * u.M
    alpha = (organism.linear_scattering_modulus
             if linear_scattering_modulus is None
             else linear_scattering_modulus)
    kappa = radiative.extinction_coefficient(
        biomass_concentration, organism.absorption_coefficient,
        alpha).to(u.PER_M)
    if kappa == 0.0:
        raise ZeroDivisionError(
            "with no biomass the irradiance never falls to the compensation "
            "point: gamma is 1 everywhere. Check C_X before calling.")
    return (math.log(q / gc) / kappa) * u.M


def working_illuminated_fraction(
        incident_pfd: u.Quantity,
        biomass_concentration: u.Quantity,
        organism: Organism,
        geometry: Geometry,
        compensation_pfd: u.Quantity = None,
        linear_scattering_modulus: float = None) -> float:
    """gamma, the fraction of the working volume above the compensation point.

    Computed as the compensation depth over the optical path, clipped to
    [0, 1]. This is the one-dimensional (slab) form; for a cylinder lit
    radially the path length is the radius and the fraction of VOLUME above
    G_C is not linear in depth, so this returns a slab approximation and
    `working_illuminated_fraction_cylinder` gives the exact one.

    Raises:
        ValueError: if the geometry carries no path length, in which case
            gamma cannot be computed from a depth at all.
    """
    if geometry.path_length is None:
        raise ValueError(
            f"geometry '{geometry.name}' has no optical path length, so "
            "gamma cannot be derived from a compensation depth. Supply one, "
            "or measure gamma.")
    z_c = compensation_depth(incident_pfd, biomass_concentration, organism,
                             compensation_pfd, linear_scattering_modulus)
    return min(1.0, max(0.0, z_c.to(u.M) / geometry.path_length.to(u.M)))


def working_illuminated_fraction_cylinder(
        incident_pfd: u.Quantity,
        biomass_concentration: u.Quantity,
        organism: Organism,
        radius: u.Quantity,
        compensation_pfd: u.Quantity = None,
        linear_scattering_modulus: float = None) -> float:
    """gamma for a cylinder lit radially, as a true volume fraction.

    The lit shell runs from the wall inwards to a depth z_C, so the lit
    volume is the annulus between radii R - z_C and R:

        gamma = 1 - ((R - z_C)/R)^2    for z_C < R,  else 1

    The squared term is the difference between a slab and a cylinder, and it
    is not small: at z_C/R = 0.5 the slab form says 0.50 and this says 0.75.
    """
    r = radius.to(u.M)
    if r <= 0.0:
        raise ValueError(f"the radius must be positive, got {r} m")
    z_c = compensation_depth(incident_pfd, biomass_concentration, organism,
                             compensation_pfd,
                             linear_scattering_modulus).to(u.M)
    if z_c >= r:
        return 1.0
    return 1.0 - ((r - z_c) / r) ** 2


def gamma_requirement(organism: Organism) -> float:
    """The gamma this organism must reach for the formula's maximum to hold.

    Returns:
        1.0 for a eukaryotic microalga, which respires in the dark and loses
        biomass in any unlit volume.
        A value just at or below 1 for a cyanobacterium, for which any
        gamma <= 1 reaches the same maximum -- so the requirement is only
        that the reactor BE light-limited, not that it be fully lit.

    This returns a number rather than a bool because callers compare it:
    `gamma >= gamma_requirement(organism)`.
    """
    return 1.0 if organism.respires_in_the_dark else 0.0


def productivity_is_at_maximum(gamma: float, organism: Organism) -> bool:
    """Whether a reactor at this gamma reaches eq. (22)'s maximum.

    Args:
        gamma: the working illuminated fraction, in [0, 1].
        organism: supplies `respires_in_the_dark`.
    """
    if not 0.0 <= gamma <= 1.0:
        raise ValueError(
            f"gamma is a volume fraction and must lie in [0, 1], got {gamma}")
    if organism.respires_in_the_dark:
        #: A eukaryote needs gamma EXACTLY 1; anything less subtracts
        #: respiration from the yield.
        return gamma >= 1.0
    #: A cyanobacterium reaches the maximum for any gamma <= 1, provided the
    #: reactor is light-limited at all, which gamma <= 1 is precisely the
    #: statement of.
    return gamma > 0.0


def dark_volume_respiration_penalty(
        gamma: float,
        organism: Organism,
        specific_respiration_rate: u.Quantity) -> u.Quantity:
    """The productivity a eukaryote LOSES to respiration in its dark volume.

        penalty = (1 - gamma) * r_resp        [kg.m-3.s-1]

    Zero for a cyanobacterium at any gamma, by the biology in the module
    docstring -- not by a modelling convenience.

    Args:
        specific_respiration_rate: biomass consumed per unit DARK volume per
            unit time, kg.m-3.s-1. For Arthrospira this argument is ignored,
            and passing a non-zero one is not an error: it is the correct
            dark respiration of a eukaryote being correctly discarded for a
            cyanobacterium.
    """
    if not 0.0 <= gamma <= 1.0:
        raise ValueError(
            f"gamma is a volume fraction and must lie in [0, 1], got {gamma}")
    if specific_respiration_rate.to(u.KG_PER_M3_PER_S) < 0.0:
        raise ValueError(
            "the specific respiration rate is a magnitude and must not be "
            "negative; the sign is applied by the caller")
    if not organism.respires_in_the_dark:
        return 0.0 * u.KG_PER_M3_PER_S
    return (1.0 - gamma) * specific_respiration_rate


__all__ = [
    'DEFAULT_COMPENSATION_PFD_UMOL_PER_M2_PER_S', 'compensation_depth',
    'working_illuminated_fraction', 'working_illuminated_fraction_cylinder',
    'gamma_requirement', 'productivity_is_at_maximum',
    'dark_volume_respiration_penalty',
]
