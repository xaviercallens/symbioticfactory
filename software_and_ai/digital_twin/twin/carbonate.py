"""
Symbiotic Factory — Carbonate speciation, and pH as a derived quantity
======================================================================
Module: twin / carbonate.py
License: GNU GPLv3

Stage 0 and 1. pH is NOT a state variable of this twin. It is computed from
two things that ARE conserved: the total dissolved inorganic carbon (DIC) and
the total alkalinity. Carrying pH as a state is how a carbon balance stops
closing, because pH has no conservation law of its own -- add CO2 and the pH
moves, and no bookkeeping anywhere notices unless the carbon moved too.

THE SYSTEM
----------
    CO2(aq) + H2O  <-> HCO3- + H+       K1
    HCO3-          <-> CO3-- + H+       K2
    H2O            <-> OH- + H+         Kw

    DIC = [CO2*] + [HCO3-] + [CO3--]
    Alk = [HCO3-] + 2*[CO3--] + [OH-] - [H+]            (carbonate alkalinity)

Given DIC and Alk, the proton concentration solves a polynomial; this module
brackets and bisects it instead, which is unconditionally convergent on a
monotone function and needs no derivative. The speciation fractions are then
the standard Bjerrum expressions.

WHY SPIRULINA SITS AT pH 9.5-10.5 AND NOT 7.5
---------------------------------------------
Arthrospira platensis is an alkaliphile. Zarrouk's medium -- the standard for
this organism, and the one Cornet's cultures used -- is built on 16.8 g/L of
sodium bicarbonate, i.e. 0.200 mol/L of carbonate alkalinity.

Freshly made up, that medium is at pH 8.27 at 35 C (this module computes it;
`tests/test_carbonate.py` pins it), which is simply the pH of a bicarbonate
solution. The working pH of 9.5-10.5 is not put in by hand and is not a
property of the recipe: it is what the CULTURE does to the medium. Carbon
fixation removes DIC and leaves the alkalinity untouched -- sodium does not
leave with the biomass -- and at fixed alkalinity a falling DIC drives the pH
up. Drawing DIC down to 80% of alkalinity gives pH 9.77. So pH is a readout
of how much carbon the culture has taken and not yet been given back, which
is exactly why it must be derived and not asserted.

That the window is alkaline at all is not incidental either:

  * it is the organism's competitive moat. At pH 10 and 0.2 M carbonate
    almost nothing else grows, which is why Arthrospira can be cultivated
    in open ponds without sterility.
  * at pH 10 the DIC is overwhelmingly HCO3- and CO3--, so a litre of medium
    holds far more inorganic carbon than a neutral one at the same CO2
    partial pressure.
    The carbonate is the carbon BUFFER, and it is what lets the reactor keep
    feeding a dense culture between CO2 injections.
  * the aqueous CO2 fraction at pH 9.8 is 0.026% of DIC, and falls further
    above it. Arthrospira runs a
    carbon-concentrating mechanism that takes up bicarbonate directly; a
    model that fed it only dissolved CO2 would find it starving at a pH where
    it in fact thrives.

A photobioreactor model for this organism that defaults to pH 7.5 is
therefore wrong about which species the cell takes up, and wrong by orders of
magnitude about how much carbon a litre of its medium carries. `DEFAULT_OPERATING_PH_RANGE` records
the working window and `is_in_operating_window` checks it.

CONSTANTS
---------
Thermodynamic dissociation constants at 25 C and zero ionic strength
(Harned and Davis 1943; Harned and Scholes 1941), with the van't Hoff
temperature correction over the range this reactor runs in:

    pK1 = 6.352,  pK2 = 10.329,  pKw = 13.997   at 25 C

These are FRESHWATER, zero-ionic-strength values. Zarrouk's medium is about
0.3 molal in ionic strength, where the apparent constants shift by several
tenths of a pK unit. `tests/test_carbonate.py` pins the freshwater values;
the ionic-strength correction is NOT implemented, and that is a stated
limitation, not an oversight -- doing it properly needs a Pitzer or
Davies activity model, which belongs to a later stage. The error it leaves
is of order 0.3 pH units at the operating point.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from . import units as u

#: Thermodynamic pK values at 25 C, zero ionic strength.
PK1_AT_25C = 6.352
PK2_AT_25C = 10.329
PKW_AT_25C = 13.997

#: Standard enthalpies of reaction, kJ/mol, for the van't Hoff correction.
#: K1 and K2 from Harned's data; Kw from the IAPWS formulation.
DELTA_H_K1_KJ_PER_MOL = 9.15
DELTA_H_K2_KJ_PER_MOL = 14.85
DELTA_H_KW_KJ_PER_MOL = 55.81

_R_KJ_PER_MOL_PER_K = 8.314462618e-3
_T_REF_K = 298.15

#: The window Arthrospira platensis is cultivated in. Below 8.5 the medium
#: loses its selectivity and its carbon buffer; above 11 the culture is
#: inhibited.
DEFAULT_OPERATING_PH_RANGE = (9.5, 10.5)

#: Zarrouk's medium: 16.8 g/L NaHCO3, M = 84.007 g/mol. Some variants of the
#: recipe add Na2CO3, which raises both the alkalinity and the starting pH;
#: this is the bicarbonate-only form.
ZARROUK_NAHCO3_G_PER_L = 16.8
_M_NAHCO3_G_PER_MOL = 84.007


def zarrouk_alkalinity() -> u.Quantity:
    """The carbonate alkalinity of Zarrouk's medium, in mol/m3.

    16.8 g/L NaHCO3 contributes one equivalent of alkalinity per mole.
    """
    return (ZARROUK_NAHCO3_G_PER_L / _M_NAHCO3_G_PER_MOL) * u.MOL_PER_L


def _vant_hoff(pk_at_25c: float, delta_h_kj_per_mol: float,
               temperature_K: float) -> float:
    """pK at a temperature, from its 25 C value and the reaction enthalpy."""
    if temperature_K <= 0.0:
        raise ValueError(
            f"temperature must be positive in kelvin, got {temperature_K}")
    ln_ratio = (-delta_h_kj_per_mol / _R_KJ_PER_MOL_PER_K
                * (1.0 / temperature_K - 1.0 / _T_REF_K))
    return pk_at_25c - ln_ratio / math.log(10.0)


@dataclass(frozen=True)
class CarbonateSystem:
    """The three dissociation constants at one temperature.

    Args:
        temperature: the culture temperature.
    """

    temperature: u.Quantity

    @property
    def temperature_K(self) -> float:
        return self.temperature.to(u.KELVIN)

    @property
    def pk1(self) -> float:
        return _vant_hoff(PK1_AT_25C, DELTA_H_K1_KJ_PER_MOL,
                          self.temperature_K)

    @property
    def pk2(self) -> float:
        return _vant_hoff(PK2_AT_25C, DELTA_H_K2_KJ_PER_MOL,
                          self.temperature_K)

    @property
    def pkw(self) -> float:
        return _vant_hoff(PKW_AT_25C, DELTA_H_KW_KJ_PER_MOL,
                          self.temperature_K)

    @property
    def k1(self) -> float:
        """mol/L."""
        return 10.0 ** (-self.pk1)

    @property
    def k2(self) -> float:
        """mol/L."""
        return 10.0 ** (-self.pk2)

    @property
    def kw(self) -> float:
        """(mol/L)^2."""
        return 10.0 ** (-self.pkw)

    def fractions(self, ph: float) -> dict:
        """Bjerrum fractions of CO2*, HCO3- and CO3-- at a pH.

        Returns:
            dict with 'co2', 'hco3', 'co3'; they sum to 1 exactly.
        """
        h = 10.0 ** (-ph)
        k1, k2 = self.k1, self.k2
        denominator = h * h + k1 * h + k1 * k2
        return {
            'co2': h * h / denominator,
            'hco3': k1 * h / denominator,
            'co3': k1 * k2 / denominator,
        }

    def alkalinity_at_ph(self, ph: float,
                         dic: u.Quantity) -> u.Quantity:
        """Carbonate alkalinity implied by a pH and a total DIC, mol/m3.

            Alk = [HCO3-] + 2*[CO3--] + [OH-] - [H+]
        """
        h = 10.0 ** (-ph)
        oh = self.kw / h
        f = self.fractions(ph)
        dic_mol_per_l = dic.to(u.MOL_PER_L)
        return ((dic_mol_per_l * (f['hco3'] + 2.0 * f['co3']) + oh - h)
                * u.MOL_PER_L)

    def ph(self, dic: u.Quantity, alkalinity: u.Quantity,
           tolerance: float = 1e-12) -> float:
        """pH from total DIC and carbonate alkalinity, by bisection.

        Alkalinity is strictly increasing in pH at fixed DIC, so bisection on
        [1, 14] is unconditionally convergent. 50 halvings take the bracket
        to 1.2e-14 pH units, far below any accuracy the constants support.

        Args:
            dic: total dissolved inorganic carbon.
            alkalinity: carbonate alkalinity.
            tolerance: bracket width in pH units to stop at.

        Raises:
            ValueError: if DIC is negative, or if the requested alkalinity
                lies outside what any pH in [1, 14] can produce at this DIC.
        """
        if dic.to(u.MOL_PER_L) < 0.0:
            raise ValueError(
                f"DIC cannot be negative, got {dic.to(u.MOL_PER_L)} mol/L")
        target = alkalinity.to(u.MOL_PER_L)
        low, high = 1.0, 14.0
        alk_low = self.alkalinity_at_ph(low, dic).to(u.MOL_PER_L)
        alk_high = self.alkalinity_at_ph(high, dic).to(u.MOL_PER_L)
        if not alk_low <= target <= alk_high:
            raise ValueError(
                f"a carbonate alkalinity of {target:.6g} mol/L is not "
                f"reachable at DIC = {dic.to(u.MOL_PER_L):.6g} mol/L: the pH "
                f"range [1, 14] spans alkalinities "
                f"[{alk_low:.6g}, {alk_high:.6g}] mol/L. Check that the two "
                "were not swapped.")
        while high - low > tolerance:
            mid = 0.5 * (low + high)
            if self.alkalinity_at_ph(mid, dic).to(u.MOL_PER_L) < target:
                low = mid
            else:
                high = mid
        return 0.5 * (low + high)

    def speciation(self, dic: u.Quantity,
                   alkalinity: u.Quantity) -> dict:
        """pH and the three species concentrations from DIC and alkalinity.

        Returns:
            dict with 'ph', and 'co2', 'hco3', 'co3' as Quantities in mol/m3.
        """
        ph = self.ph(dic, alkalinity)
        f = self.fractions(ph)
        return {
            'ph': ph,
            'co2': f['co2'] * dic,
            'hco3': f['hco3'] * dic,
            'co3': f['co3'] * dic,
            'co2_fraction': f['co2'],
            'hco3_fraction': f['hco3'],
            'co3_fraction': f['co3'],
        }


def is_in_operating_window(ph: float,
                           window: tuple = DEFAULT_OPERATING_PH_RANGE) -> bool:
    """Whether a pH falls inside Arthrospira's cultivation window."""
    return window[0] <= ph <= window[1]


__all__ = [
    'PK1_AT_25C', 'PK2_AT_25C', 'PKW_AT_25C', 'DEFAULT_OPERATING_PH_RANGE',
    'ZARROUK_NAHCO3_G_PER_L', 'zarrouk_alkalinity', 'CarbonateSystem',
    'is_in_operating_window',
]
