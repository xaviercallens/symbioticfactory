"""
Symbiotic Factory — Gas-liquid transfer of CO2 and O2
====================================================
Module: twin / gas_transfer.py
License: GNU GPLv3

Stage 1. The volumetric transfer rate that feeds carbon in and takes oxygen
out:

    N = kLa * (C_saturation - C)        [mol.m-3.s-1]

WHERE kLa COMES FROM, AND WHY NOT FROM HERE
-------------------------------------------
This module does NOT define a kLa correlation. `02_WATER_Simulations/
kla_correlation.py` already does, and it is the better-founded of the two
things that could sit here: a saturating correlation in gas superficial
velocity, with per-regime plateaus and a hard 150 /h design cap that raises
rather than clamps silently. Writing a second one would create exactly the
divergence `twin/temperature.py` explains at length.

So this module converts and bounds, and takes kLa as an argument.

THE UNITS ERROR THIS MODULE IS BUILT AROUND
-------------------------------------------
kLa is quoted in two units that differ by 3600, and the repository has been
bitten by it: `kla_correlation.py` records a LEGACY_ASSERTED_KLA_PER_SECOND
of 0.05 /s, which read as 180 /h is a demanding but buildable
photobioreactor, and read as 0.05 /h is nothing at all. The brief for this
change quotes a default of "0.032 s-1 (= 115 h-1)" and warns that a 115 s-1
appearing anywhere is a known unit error; 115 /s would be 414000 /h, some
2800x the design cap.

`DEFAULT_KLA` below is therefore a Quantity, not a float, and every function
here takes one. A bare 115 cannot be passed in at all: the units layer
refuses it. That is the only durable fix for an error of this shape --
constants with units, checked at the boundary, instead of a comment.

HENRY'S LAW
-----------
CO2 solubility follows Sander's compilation (Sander, R. Compilation of
Henry's law constants, Atmos. Chem. Phys. 2015, 15, 4399-4981):

    H_cp(CO2) = 3.3e-4 mol.m-3.Pa-1 at 298.15 K,  d(lnH)/d(1/T) = 2400 K
    H_cp(O2)  = 1.3e-5 mol.m-3.Pa-1 at 298.15 K,  d(lnH)/d(1/T) = 1500 K

The CO2 Henry constant refers to DISSOLVED CO2 ONLY, not to total DIC. At the
pH this reactor runs at, dissolved CO2 is well under 1% of DIC (see
`carbonate.py`), so the gas-liquid driving force and the carbon inventory are
separated by two to three orders of magnitude. Conflating them -- using
Henry's law on total DIC -- would overstate the transfer driving force by
that same factor. `carbon_transfer_rate` takes the CO2(aq) concentration and
nothing else, and the caller gets it from the speciation.
"""

from __future__ import annotations

import math

from . import units as u

#: Reference temperature of the Henry constants, K.
_T_REF_K = 298.15

#: Henry solubility constants at 298.15 K, mol.m-3.Pa-1 (Sander 2015).
H_CP_CO2_MOL_PER_M3_PER_PA = 3.3e-4
H_CP_O2_MOL_PER_M3_PER_PA = 1.3e-5

#: Temperature dependence, -d(ln H_cp)/d(1/T), in K (Sander 2015).
D_LN_H_CO2_K = 2400.0
D_LN_H_O2_K = 1500.0

#: The design-point kLa, as a QUANTITY. 0.032 /s is 115 /h, inside the 150 /h
#: cap that `02_WATER_Simulations/kla_correlation.py` enforces.
DEFAULT_KLA = 0.032 * u.PER_S

#: The cap that kla_correlation.py applies, restated in SI so the two can be
#: compared without a mental factor of 3600. 150 /h = 0.0416667 /s.
KLA_DESIGN_CAP = (150.0 / 3600.0) * u.PER_S

#: Partial pressure of CO2 in dry air at 1 atm, Pa, at 425 ppm (2026).
P_CO2_AIR_PA = 43.1

#: Partial pressure of O2 in dry air at 1 atm, Pa.
P_O2_AIR_PA = 21278.0


def _henry(h_ref: float, d_ln_h: float, temperature_K: float) -> float:
    """Henry solubility at a temperature, mol.m-3.Pa-1."""
    if temperature_K <= 0.0:
        raise ValueError(
            f"temperature must be positive in kelvin, got {temperature_K}")
    return h_ref * math.exp(d_ln_h * (1.0 / temperature_K - 1.0 / _T_REF_K))


def co2_saturation(partial_pressure: u.Quantity,
                   temperature: u.Quantity) -> u.Quantity:
    """Saturation concentration of DISSOLVED CO2, mol/m3.

    Not total DIC. See the module docstring.
    """
    pascal = u.JOULE / u.M3
    h = _henry(H_CP_CO2_MOL_PER_M3_PER_PA, D_LN_H_CO2_K,
               temperature.to(u.KELVIN))
    return (h * partial_pressure.to(pascal)) * u.MOL_PER_M3


def o2_saturation(partial_pressure: u.Quantity,
                  temperature: u.Quantity) -> u.Quantity:
    """Saturation concentration of dissolved O2, mol/m3."""
    pascal = u.JOULE / u.M3
    h = _henry(H_CP_O2_MOL_PER_M3_PER_PA, D_LN_H_O2_K,
               temperature.to(u.KELVIN))
    return (h * partial_pressure.to(pascal)) * u.MOL_PER_M3


def transfer_rate(kla: u.Quantity,
                  saturation: u.Quantity,
                  concentration: u.Quantity) -> u.Quantity:
    """kLa * (C* - C), mol.m-3.s-1. Positive means INTO the liquid.

    Args:
        kla: volumetric mass transfer coefficient, as a Quantity of
            dimension s-1. Passing a bare number is refused by the units
            layer, which is the point.
        saturation: C*, the equilibrium concentration at the gas phase.
        concentration: C, the bulk liquid concentration.
    """
    rate = kla.to(u.PER_S)
    if rate < 0.0:
        raise ValueError(f"kLa cannot be negative, got {rate} /s")
    if rate > KLA_DESIGN_CAP.to(u.PER_S):
        raise ValueError(
            f"kLa = {rate:.4g} /s is {rate * 3600.0:.0f} /h, above the "
            f"{KLA_DESIGN_CAP.to(u.PER_S) * 3600.0:.0f} /h design cap that "
            "02_WATER_Simulations/kla_correlation.py enforces. If this came "
            "from a figure quoted in /h, it was not converted: 115 /h is "
            "0.032 /s, not 115 /s.")
    return kla * (saturation - concentration)


def carbon_transfer_rate(kla: u.Quantity,
                         co2_partial_pressure: u.Quantity,
                         dissolved_co2: u.Quantity,
                         temperature: u.Quantity) -> u.Quantity:
    """CO2 transfer into the liquid, mol.m-3.s-1.

    Args:
        dissolved_co2: the CO2(aq) concentration, which comes from
            `carbonate.CarbonateSystem.speciation`, NOT the total DIC.
    """
    return transfer_rate(
        kla, co2_saturation(co2_partial_pressure, temperature), dissolved_co2)


def oxygen_transfer_rate(kla: u.Quantity,
                         o2_partial_pressure: u.Quantity,
                         dissolved_o2: u.Quantity,
                         temperature: u.Quantity) -> u.Quantity:
    """O2 transfer into the liquid, mol.m-3.s-1. Negative when stripping."""
    return transfer_rate(
        kla, o2_saturation(o2_partial_pressure, temperature), dissolved_o2)


def kla_required_for_demand(demand: u.Quantity,
                            saturation: u.Quantity,
                            concentration: u.Quantity) -> u.Quantity:
    """The kLa a given volumetric uptake demand needs, in s-1.

    Turns a productivity into a transfer requirement, which is the only way
    to tell whether the sparger has to deliver something the regime cannot.
    """
    driving_force = (saturation - concentration).to(u.MOL_PER_M3)
    if driving_force <= 0.0:
        raise ValueError(
            "the driving force is zero or negative: no kLa can meet this "
            "demand, because the liquid is already at or above saturation. "
            f"C* - C = {driving_force:.6g} mol/m3.")
    return demand / (saturation - concentration)


__all__ = [
    'H_CP_CO2_MOL_PER_M3_PER_PA', 'H_CP_O2_MOL_PER_M3_PER_PA', 'DEFAULT_KLA',
    'KLA_DESIGN_CAP', 'P_CO2_AIR_PA', 'P_O2_AIR_PA', 'co2_saturation',
    'o2_saturation', 'transfer_rate', 'carbon_transfer_rate',
    'oxygen_transfer_rate', 'kla_required_for_demand',
]
