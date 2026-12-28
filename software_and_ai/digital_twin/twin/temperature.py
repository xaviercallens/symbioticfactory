"""
Symbiotic Factory — Cardinal temperature term (CTMI)
====================================================
Module: twin / temperature.py
License: GNU GPLv3

Stage 1. The cardinal temperature model with inflexion, Rosso et al. 1993:

                        (T - T_max) * (T - T_min)^2
    tau(T) = ----------------------------------------------------------------
             (T_opt-T_min) * [ (T_opt-T_min)(T-T_opt)
                               - (T_opt-T_max)(T_opt+T_min-2T) ]

    tau = 0 outside [T_min, T_max],  tau(T_opt) = 1

Rosso, L.; Lobry, J. R.; Flandrois, J. P. An unexpected correlation between
cardinal temperatures of microbial growth highlighted by a new model.
J. Theor. Biol. 1993, 162, 447-463.

WHY THIS IS A COPY AND SAYS SO
------------------------------
`05_WETWARE_Simulations/chlorella_flux.py` already carries this expression,
as `ChlorellaPhotosynthesisModel.temperature_factor`. The brief for this
change asked that the CTMI be reused from the OpenCycloInitiative
repository rather than rewritten; that repository is not present on this
machine, and in any case the term is already here, three directories away.

It is not imported, for two reasons that are about the code and not about
convenience. It is a METHOD on a model object, closing over three
module-level constants that are Chlorella's cardinal temperatures, so
calling it for Arthrospira would mean constructing a Chlorella model and
overwriting its constants. And `05_WETWARE_Simulations` is a numbered
directory, so it is not an importable package; every caller in this
repository reaches it through `importlib.util.spec_from_file_location`,
which is fine for a script and wrong for a library.

So the expression is reimplemented here as a free function of
(T, T_min, T_opt, T_max), and `tests/test_temperature.py` asserts that it
agrees with `chlorella_flux.ChlorellaPhotosynthesisModel.temperature_factor`
to machine precision, at Chlorella's cardinal temperatures, across the whole
range. If the two ever diverge, that test fails and names the file to fix.
The duplication is deliberate, bounded and pinned; it is not a second
opinion about the biology.

WHAT IT IS FOR, AND WHAT IT MUST NOT DO
---------------------------------------
tau is bounded above by 1 BY CONSTRUCTION, so it can only ever reduce a rate.
It cannot be used to exceed a measured maximum, which is the property
`chlorella_flux.py` was corrected to rely on.

It does NOT multiply Cornet's light-limited ceiling inside
`kinetics.maximum_volumetric_productivity`. Eq. (22) is a photon budget: its
parameters rho_M and phi are thermodynamic and quantum yields, measured on
cultures held AT their optimum, and the formula's claim is that a
light-limited reactor converts photons at that rate. Multiplying it by tau
would be stating that a cold reactor absorbs fewer photons, which is false --
it absorbs the same photons and wastes more of them, by a factor nothing here
has measured. `stage1.py` therefore reports the ceiling and tau side by side,
and their product only as an explicitly labelled upper bound on a
temperature-limited reactor, never as "the" productivity.
"""

from __future__ import annotations

from . import units as u

#: Arthrospira platensis. Growth from about 15 C, optimum near 36 C, death
#: above about 45 C. Cornet's cultures were held at 35-36 C and the paper
#: calls that the optimum for growth.
ARTHROSPIRA_CARDINAL_TEMPERATURES_C = (15.0, 36.0, 45.0)


def cardinal_temperature_factor(temperature_C: float,
                                t_min_C: float,
                                t_opt_C: float,
                                t_max_C: float) -> float:
    """tau(T), the CTMI multiplier, in [0, 1].

    Args:
        temperature_C: the culture temperature, in degrees Celsius.
        t_min_C, t_opt_C, t_max_C: the three cardinal temperatures.

    Returns:
        float in [0, 1]; 0 at or outside the cardinal bounds, 1 at the
        optimum.

    Raises:
        ValueError: if the cardinal temperatures are not strictly ordered.
    """
    if not t_min_C < t_opt_C < t_max_C:
        raise ValueError(
            "the cardinal temperatures must satisfy T_min < T_opt < T_max, "
            f"got ({t_min_C}, {t_opt_C}, {t_max_C})")
    t = float(temperature_C)
    if t <= t_min_C or t >= t_max_C:
        return 0.0
    numerator = (t - t_max_C) * (t - t_min_C) ** 2
    denominator = ((t_opt_C - t_min_C)
                   * ((t_opt_C - t_min_C) * (t - t_opt_C)
                      - (t_opt_C - t_max_C) * (t_opt_C + t_min_C - 2.0 * t)))
    if denominator == 0.0:
        return 0.0
    return float(min(1.0, max(0.0, numerator / denominator)))


def factor_for_organism(temperature: u.Quantity, organism) -> float:
    """tau(T) for an organism's own cardinal temperatures.

    Args:
        temperature: the culture temperature, as a Quantity in kelvin.
        organism: anything with `cardinal_temperatures_C`.
    """
    t_celsius = temperature.to(u.KELVIN) - 273.15
    return cardinal_temperature_factor(t_celsius,
                                       *organism.cardinal_temperatures_C)


__all__ = [
    'ARTHROSPIRA_CARDINAL_TEMPERATURES_C', 'cardinal_temperature_factor',
    'factor_for_organism',
]
