"""
Symbiotic Factory — Photobioreactor digital twin, stages 0 and 1
===============================================================
Package: twin
License: GNU GPLv3

An importable package, not another script. Every module here is documented
with the equation it implements and the paper it came from.

STAGE 0, THE FOUNDATION
-----------------------
    units          dimensional quantities; implicit conversion raises
    stoichiometry  the elemental formula every balance converts through
    state          one six-component state vector; pH is NOT in it
    integrate      one stiff integrator, BDF or Radau, explicit tolerances
    balances       the conserved totals and the closed-batch derivative

STAGE 1, THE LIGHT-LIMITED REACTOR
----------------------------------
    organism       Cornet and Dussap Table 1, with its uncertainties
    geometry       a_light for the geometries the paper treats
    radiative      two-flux irradiance profile, eq. (16)
    kinetics       maximum volumetric productivity, eq. (22)
    gamma          the working illuminated fraction, and what it means for
                   a cyanobacterium versus a eukaryotic microalga
    carbonate      carbonate speciation; pH derived from DIC and alkalinity
    gas_transfer   Henry's law and kLa, in units that cannot be confused
    temperature    the cardinal-temperature term
    energy_link    the bridge to 00_Orchestrator/energy_carbon.py
    reference_data Cornet and Dussap Table 2, transcribed
    stage1         the report, and the 1000 L vessel calculation

WHAT STAGE 1 DELIBERATELY HAS NO PARAMETERS FOR
-----------------------------------------------
Nothing here is fitted. Every parameter is published or geometric. That is
the point of the Cornet formulation and the reason its agreement with
29 independent experiments means something.

Stages 2 and 3 -- dynamic photoinhibition (Han), flashing light, CFD-coupled
light/dark cycling -- are NOT here and are not stubbed. An empty module would
be a promise; their absence is the accurate statement of what has been built.
"""

from . import units  # noqa: F401  (the dimensional layer, imported first)

__all__ = ['units']
