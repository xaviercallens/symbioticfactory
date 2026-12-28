"""
Symbiotic Factory — Conservation balances and the closed-batch right-hand side
==============================================================================
Module: twin / balances.py
License: GNU GPLv3

Stage 0, layers 2 and 4. The conserved totals of a closed reactor, and the
derivative that must leave them unchanged.

THE FOUR CONSERVED QUANTITIES
-----------------------------
  1. CARBON.   Every mole of carbon leaving the DIC pool enters the biomass
               at the stoichiometric ratio. In a CLOSED reactor (no sparging,
               no harvest) total carbon is constant.
  2. NITROGEN. Likewise, nitrate to biomass nitrogen.
  3. PHOTONS.  Absorbed = entering - leaving, over the vessel. Proved in
               `radiative.py` and tested there: the volume integral of the
               absorbed power density equals the surface photon balance.
  4. ENERGY.   Biomass energy produced = rho_M * E_phi * (absorbed radiant
               energy), with E_phi <= 1 for every positive flux. The first
               law is the statement that this ratio never exceeds rho_M, and
               `kinetics.py` reaches it only in the limit q -> 0.

`conserved_totals` returns 1 and 2 (and phosphorus, which obeys the same
form) so a test can assert they do not move. 3 and 4 are identities between
functions rather than running totals, and are asserted in
`tests/test_conservation.py` against closed forms.

THE RIGHT-HAND SIDE
-------------------
`closed_batch_derivative` is deliberately the SIMPLEST system that has all
four conservation laws in it and a stiff timescale:

    dC_X/dt  = r_X
    dDIC/dt  = -r_X * (mol C per kg biomass)  + kLa*(CO2* - CO2(aq))
    dN/dt    = -r_X * (mol N per kg biomass)
    dP/dt    = -r_X * (mol P per kg biomass)
    dO2/dt   = +r_X * (mol O2 per kg biomass) + kLa*(O2* - O2)
    dT/dt    = 0

r_X is Cornet's light-limited ceiling, reduced by whichever nutrient is
running out (a Monod factor on each) so that the trajectory stops instead of
driving a concentration negative.

It is stiff because kLa is 0.032 /s, a 31 s timescale, while the biomass
doubles over days: five orders of magnitude between the fastest and slowest
mode. An explicit integrator would need ~10^6 steps for a week of culture.
That is why `integrate.py` insists on BDF or Radau, and why both this module
and that one state their tolerances rather than taking a default.

WHAT THIS IS NOT
----------------
It is not an operating model of the factory's reactor. There is no harvest
term, no dilution, no medium feed, no pH control, no temperature control, no
light/dark cycling and no respiration. Each is a term with a sign and a
source, and each belongs to a later stage. What it IS, is a system whose
conservation laws can be checked exactly, so that the terms added later have
something to be checked against.
"""

from __future__ import annotations

from typing import Tuple

from . import carbonate, gas_transfer, kinetics
from . import units as u
from .geometry import Geometry
from .organism import Organism
from .state import ReactorConditions, ReactorState

#: Moles of O2 evolved per mole of carbon fixed. One, by the overall
#: photosynthetic stoichiometry CO2 + H2O -> CH2O + O2; nitrate reduction
#: adds a further 2 O2 per nitrogen, which `oxygen_per_mass` includes.
O2_PER_CARBON = 1.0

#: Extra O2 evolved per mole of nitrate reduced to the amine level: 8
#: electrons, i.e. 2 O2.
O2_PER_NITRATE = 2.0

#: Monod half-saturation constants for the dissolved nutrients, mol/m3.
#: These bound the trajectory rather than describe uptake kinetics: their job
#: is to make growth stop when a nutrient is gone, which it must do for the
#: conservation test to be meaningful at all. They are small against the
#: medium's concentrations, so they do not change the light-limited rate.
KS_CARBON_MOL_PER_M3 = 0.05
KS_NITROGEN_MOL_PER_M3 = 0.01
KS_PHOSPHORUS_MOL_PER_M3 = 0.001


def oxygen_per_mass(organism: Organism) -> u.Quantity:
    """Moles of O2 evolved per kg of dry biomass formed, mol/kg."""
    formula = organism.formula
    return (O2_PER_CARBON * formula.carbon_per_mass
            + O2_PER_NITRATE * formula.nitrogen_per_mass)


def conserved_totals(state: ReactorState,
                     organism: Organism) -> dict:
    """Total carbon, nitrogen and phosphorus in the reactor, mol/m3.

    Each counts both the dissolved pool and the amount locked in biomass, so
    in a closed reactor each is a constant of the motion. A test that
    integrates the trajectory and watches these three is the carbon and
    nitrogen conservation test of stage 0.

    Returns:
        dict of Quantities in mol/m3: 'carbon', 'nitrogen', 'phosphorus'.
    """
    formula = organism.formula
    cx = state.biomass
    return {
        'carbon': state.dissolved_inorganic_carbon + cx * formula.carbon_per_mass,
        'nitrogen': state.dissolved_nitrogen + cx * formula.nitrogen_per_mass,
        'phosphorus': (state.dissolved_phosphorus
                       + cx * formula.phosphorus_per_mass),
    }


def _monod(concentration: u.Quantity, half_saturation_mol_per_m3: float
           ) -> float:
    """C / (Ks + C), dimensionless, clipped to [0, 1]."""
    c = concentration.to(u.MOL_PER_M3)
    if c <= 0.0:
        return 0.0
    return c / (half_saturation_mol_per_m3 + c)


def nutrient_limitation(state: ReactorState) -> float:
    """The product of the three nutrient Monod factors, in [0, 1].

    A product, not a minimum: with half-saturations this far below the
    medium's concentrations the two agree to better than a part in a
    thousand at the operating point, and the product is smooth, which the
    stiff solver's Jacobian prefers.
    """
    return (_monod(state.dissolved_inorganic_carbon, KS_CARBON_MOL_PER_M3)
            * _monod(state.dissolved_nitrogen, KS_NITROGEN_MOL_PER_M3)
            * _monod(state.dissolved_phosphorus, KS_PHOSPHORUS_MOL_PER_M3))


def growth_rate(state: ReactorState,
                conditions: ReactorConditions,
                organism: Organism,
                geometry: Geometry) -> u.Quantity:
    """r_X, the realised volumetric productivity, kg.m-3.s-1.

    Cornet's light-limited ceiling times the nutrient limitation. The
    temperature term is NOT applied here; see `temperature.py` for why.
    """
    ceiling = kinetics.maximum_volumetric_productivity(
        organism, geometry, conditions.incident_pfd)
    return nutrient_limitation(state) * ceiling


def closed_batch_derivative(state: ReactorState,
                            conditions: ReactorConditions,
                            organism: Organism,
                            geometry: Geometry,
                            sparging: bool = True) -> Tuple[u.Quantity, ...]:
    """d(state)/dt, in FIELD_ORDER, as Quantities.

    Args:
        sparging: when False, the gas-liquid terms are dropped and the
            reactor is closed to the gas phase. That is the configuration in
            which total carbon is EXACTLY conserved, and it is what the
            conservation tests use.

    Returns:
        A tuple of six Quantities, one per state component, in FIELD_ORDER.
    """
    formula = organism.formula
    r_x = growth_rate(state, conditions, organism, geometry)

    d_biomass = r_x
    d_carbon = -(r_x * formula.carbon_per_mass)
    d_nitrogen = -(r_x * formula.nitrogen_per_mass)
    d_phosphorus = -(r_x * formula.phosphorus_per_mass)
    d_oxygen = r_x * oxygen_per_mass(organism)

    if sparging:
        system = carbonate.CarbonateSystem(state.temperature)
        species = system.speciation(state.dissolved_inorganic_carbon,
                                    conditions.alkalinity)
        d_carbon = d_carbon + gas_transfer.carbon_transfer_rate(
            conditions.kla, conditions.co2_partial_pressure,
            species['co2'], state.temperature)
        d_oxygen = d_oxygen + gas_transfer.oxygen_transfer_rate(
            conditions.kla, conditions.o2_partial_pressure,
            state.dissolved_oxygen, state.temperature)

    #: Isothermal. A heat balance is a stage-2 term; asserting dT/dt = 0 is
    #: honest about the fact that nothing here computes one.
    d_temperature = 0.0 * (u.KELVIN / u.S)

    return (d_biomass, d_carbon, d_nitrogen, d_phosphorus, d_oxygen,
            d_temperature)


def carbon_closure_residual(state: ReactorState,
                            conditions: ReactorConditions,
                            organism: Organism,
                            geometry: Geometry) -> float:
    """d(total carbon)/dt for the closed reactor, in mol.m-3.s-1.

    Zero to machine precision, by construction: the biomass term and the DIC
    term are the same product with opposite signs. Returning it as a number
    rather than asserting it here lets the test report HOW zero it is.
    """
    derivative = closed_batch_derivative(state, conditions, organism,
                                         geometry, sparging=False)
    d_biomass, d_carbon = derivative[0], derivative[1]
    total = d_carbon + d_biomass * organism.formula.carbon_per_mass
    return total.to(u.MOL_PER_M3 / u.S)


def nitrogen_closure_residual(state: ReactorState,
                              conditions: ReactorConditions,
                              organism: Organism,
                              geometry: Geometry) -> float:
    """d(total nitrogen)/dt for the closed reactor, in mol.m-3.s-1."""
    derivative = closed_batch_derivative(state, conditions, organism,
                                         geometry, sparging=False)
    d_biomass, d_nitrogen = derivative[0], derivative[2]
    total = d_nitrogen + d_biomass * organism.formula.nitrogen_per_mass
    return total.to(u.MOL_PER_M3 / u.S)


__all__ = [
    'O2_PER_CARBON', 'O2_PER_NITRATE', 'KS_CARBON_MOL_PER_M3',
    'KS_NITROGEN_MOL_PER_M3', 'KS_PHOSPHORUS_MOL_PER_M3', 'oxygen_per_mass',
    'conserved_totals', 'nutrient_limitation', 'growth_rate',
    'closed_batch_derivative', 'carbon_closure_residual',
    'nitrogen_closure_residual',
]
