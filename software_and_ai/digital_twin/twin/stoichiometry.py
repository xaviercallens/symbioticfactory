"""
Symbiotic Factory — Elemental stoichiometry of Arthrospira platensis biomass
============================================================================
Module: twin / stoichiometry.py
License: GNU GPLv3

Stage 0: the conversion factors every conservation balance needs, derived
once from an elemental formula instead of being asserted per module.

THE FORMULA
-----------
A. platensis grown on nitrate, as determined by Cornet's own group and used
throughout their photobioreactor work:

    CH(1.650) O(0.531) N(0.170) S(0.007) P(0.006)

(Cogne, G.; Lehmann, B.; Dussap, C.-G.; Gros, J.-B. Uptake of macrominerals
and trace elements by the cyanobacterium Spirulina platensis under
photoautotrophic conditions. Biotechnol. Bioeng. 2003, 81, 588-593.)

This is a C-molar formula: one mole of it contains exactly one mole of
carbon, which is why it is the natural unit for a carbon balance.

WHAT IT IMPLIES, AND WHERE THAT DISAGREES WITH THE REST OF THE TWIN
-------------------------------------------------------------------
The formula gives a C-molar mass of 24.961 g/C-mol and so a carbon mass
fraction of 0.48119, i.e. 1.7631 kg CO2 fixed per kg of dry biomass.

`00_Orchestrator/energy_carbon.py`, `05_WETWARE_Simulations/chlorella_flux.py`
and `00_Orchestrator/idaes_master_flowsheet.py` all use 0.505 and so 1.8504
kg CO2/kg instead. 0.505 is a reasonable generic figure for algal biomass;
0.48119 is what THIS organism's published formula gives. The two differ by
4.95%, with the generic figure the more optimistic of the pair.

Those three asserted a rounded 1.83 until 2026-12-29 and now DERIVE 1.8504
from 0.505 x 44.01/12.011, which is what their own comments always claimed to
compute. That closed the rounding, not the gap: the disagreement below is
about the carbon FRACTION, 0.505 against 0.48119, and only a CHNS analysis of
this culture can settle it. `tests/test_conservation.py` pins the gap so it
cannot drift unnoticed.

TO BE REVIEWED OR IMPROVED: which of the two fractions a carbon balance
should use is undecided, and the choice moves every CO2 figure in the twin
by ~5%. The measurement that decides it is an elemental analysis of a dried
sample of this culture; nobody has run one.

Every balance in `twin/` is carbon-closed against whichever fraction it is
given; none of them depends on the choice being 0.48119.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import units as u

# =============================================================================
# Atomic masses, IUPAC 2021 standard atomic weights (g/mol)
# =============================================================================
M_C = 12.011
M_H = 1.008
M_O = 15.999
M_N = 14.007
M_S = 32.06
M_P = 30.974
M_CO2 = 44.009

#: Carbon mass fraction asserted by energy_carbon.py, chlorella_flux.py and
#: idaes_master_flowsheet.py. Kept here so the comparison has one home.
LEGACY_CARBON_MASS_FRACTION = 0.505

#: kg CO2 per kg dry biomass that follows from LEGACY_CARBON_MASS_FRACTION;
#: this is energy_carbon.CO2_FIXED_PER_KG_DRY_BIOMASS. Derived, so that the
#: comparison cannot drift from the constant it compares against.
LEGACY_CO2_FIXED_KG_PER_KG = LEGACY_CARBON_MASS_FRACTION * 44.01 / 12.011


@dataclass(frozen=True)
class BiomassFormula:
    """A C-molar elemental formula CH(h)O(o)N(n)S(s)P(p).

    Args:
        h, o, n, s, p: moles of each element per mole of carbon.
    """

    h: float = 1.650
    o: float = 0.531
    n: float = 0.170
    s: float = 0.007
    p: float = 0.006

    @property
    def c_molar_mass_g_per_cmol(self) -> float:
        """Mass of one C-mole of biomass, g/C-mol."""
        return (M_C + self.h * M_H + self.o * M_O + self.n * M_N
                + self.s * M_S + self.p * M_P)

    @property
    def carbon_mass_fraction(self) -> float:
        """kg of carbon per kg of dry biomass."""
        return M_C / self.c_molar_mass_g_per_cmol

    @property
    def nitrogen_mass_fraction(self) -> float:
        """kg of nitrogen per kg of dry biomass."""
        return self.n * M_N / self.c_molar_mass_g_per_cmol

    @property
    def phosphorus_mass_fraction(self) -> float:
        """kg of phosphorus per kg of dry biomass."""
        return self.p * M_P / self.c_molar_mass_g_per_cmol

    @property
    def carbon_per_mass(self) -> u.Quantity:
        """Moles of carbon per kg of dry biomass, mol/kg."""
        return (1.0 / (self.c_molar_mass_g_per_cmol * 1e-3)) * (u.MOL / u.KG)

    @property
    def nitrogen_per_mass(self) -> u.Quantity:
        """Moles of nitrogen per kg of dry biomass, mol/kg."""
        return self.n * self.carbon_per_mass

    @property
    def phosphorus_per_mass(self) -> u.Quantity:
        """Moles of phosphorus per kg of dry biomass, mol/kg."""
        return self.p * self.carbon_per_mass

    def co2_fixed_kg_per_kg(self) -> float:
        """kg of CO2 whose carbon ends up in 1 kg of dry biomass."""
        return self.carbon_mass_fraction * M_CO2 / M_C


#: The default organism of this repository.
ARTHROSPIRA_PLATENSIS = BiomassFormula()

__all__ = [
    'M_C', 'M_H', 'M_O', 'M_N', 'M_S', 'M_P', 'M_CO2',
    'LEGACY_CARBON_MASS_FRACTION', 'LEGACY_CO2_FIXED_KG_PER_KG',
    'BiomassFormula', 'ARTHROSPIRA_PLATENSIS',
]
