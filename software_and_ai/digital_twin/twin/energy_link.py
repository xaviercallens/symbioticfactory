"""
Symbiotic Factory — Bridge from the light-limited reactor to the carbon balance
==============================================================================
Module: twin / energy_link.py
License: GNU GPLv3

Stage 1, the output. `00_Orchestrator/energy_carbon.py` answers whether the
LED photobioreactor fixes more CO2 than its electricity emits. It needs three
parameters, and one of them -- the biomass yield on light, in g of dry
biomass per mol of PAR photons -- it currently ASSUMES:

    yield_on_light_g_per_mol = 1.0   "what a real reactor with light
                                      gradients, respiration and dark zones
                                      delivers"

Stage 1 derives it instead. `kinetics.biomass_yield_on_photons` gives

    Y(q) = rho_M * phi * [2a/(1+a)] * (K/q) * ln(1 + q/K) * (1 - f_d)

in which a_light cancels: the yield per photon depends on the organism, on
the incident flux and on the dark fraction, but NOT on the geometry.
Geometry decides how MUCH biomass a reactor makes; flux decides how
efficiently each photon is used. For Arthrospira at Cornet's parameters:

    q =  200 umol.m-2.s-1   ->   0.738 g/mol
    q =  500                ->   0.474 g/mol
    q = 2000                ->   0.198 g/mol

So the assumed 1.0 g/mol is not reachable at any flux above about 100
umol.m-2.s-1, and at the 500 umol.m-2.s-1 a dense LED reactor is designed
around it is optimistic by 2.1x. The direction matters: a lower yield means
MORE electricity per kg and MORE CO2 per kg, so stage 1 makes the carbon
balance worse, not better.

THE SIGN IS AN OUTPUT AND NOTHING HERE MAY INVERT IT
----------------------------------------------------
Grid carbon intensity stays an INPUT, as `energy_carbon.py` insists. This
module does not touch it, does not pick a grid, and does not choose a
scenario. It substitutes one parameter with a derived value and hands the
result back. `assert_sign_is_not_improved` exists because the whole point of
wiring stage 1 in is that it can only move the balance one way: if
substituting a physically derived yield for an assumed one ever turned a net
emitter into a net sink, that would be a bug in this module, not a result,
and the function says so by raising.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

from . import kinetics
from . import units as u
from .geometry import Geometry
from .organism import Organism

#: The orchestrator module this bridges to. Loaded by path because
#: `00_Orchestrator` starts with a digit and is not an importable package.
_ENERGY_CARBON_PATH = (Path(__file__).resolve().parent.parent
                       / '00_Orchestrator' / 'energy_carbon.py')


def load_energy_carbon():
    """Import `00_Orchestrator/energy_carbon.py` by path.

    Raises:
        FileNotFoundError: if the module has moved, naming where it looked.
    """
    if not _ENERGY_CARBON_PATH.is_file():
        raise FileNotFoundError(
            f"expected the energy and carbon module at {_ENERGY_CARBON_PATH}, "
            "which is where 00_Orchestrator/energy_carbon.py lives. If it "
            "moved, this bridge needs updating, not working around.")
    spec = importlib.util.spec_from_file_location(
        'twin_energy_carbon_bridge', _ENERGY_CARBON_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def derived_lighting_parameters(organism: Organism,
                                geometry: Geometry,
                                incident_pfd: u.Quantity,
                                photon_efficacy_umol_per_J: float = None,
                                auxiliary_load_factor: float = None):
    """A `LightingParameters` whose yield on light comes from stage 1.

    Args:
        organism, geometry, incident_pfd: as for
            `kinetics.biomass_yield_on_photons`.
        photon_efficacy_umol_per_J: left at `energy_carbon.py`'s default
            (3.2) unless given. Stage 1 says nothing about luminaires.
        auxiliary_load_factor: likewise, default 1.3.

    Returns:
        An `energy_carbon.LightingParameters` instance.
    """
    energy_carbon = load_energy_carbon()
    yield_g_per_mol = kinetics.biomass_yield_on_photons(
        organism, geometry, incident_pfd).to(u.G_PER_MOL)
    defaults = energy_carbon.LightingParameters()
    return energy_carbon.LightingParameters(
        photon_efficacy_umol_per_J=(
            defaults.photon_efficacy_umol_per_J
            if photon_efficacy_umol_per_J is None
            else photon_efficacy_umol_per_J),
        yield_on_light_g_per_mol=yield_g_per_mol,
        auxiliary_load_factor=(defaults.auxiliary_load_factor
                               if auxiliary_load_factor is None
                               else auxiliary_load_factor))


def carbon_balance_from_stage1(organism: Organism,
                               geometry: Geometry,
                               incident_pfd: u.Quantity,
                               grid_intensity_gCO2e_per_kWh: float) -> dict:
    """`energy_carbon.carbon_balance` with the derived yield on light.

    Args:
        grid_intensity_gCO2e_per_kWh: an INPUT, as it is there. There is no
            default and this module supplies none.

    Returns:
        The dict `energy_carbon.carbon_balance` returns, plus
        'yield_on_light_g_per_mol' and 'assumed_yield_on_light_g_per_mol' so
        that the substitution is visible in the result rather than implied.
    """
    energy_carbon = load_energy_carbon()
    params = derived_lighting_parameters(organism, geometry, incident_pfd)
    balance = energy_carbon.carbon_balance(grid_intensity_gCO2e_per_kWh,
                                           params)
    balance['yield_on_light_g_per_mol'] = params.yield_on_light_g_per_mol
    balance['assumed_yield_on_light_g_per_mol'] = (
        energy_carbon.LightingParameters().yield_on_light_g_per_mol)
    balance['incident_pfd_umol_per_m2_per_s'] = incident_pfd.to(
        u.UMOL_PER_M2_PER_S)
    return balance


def assert_sign_is_not_improved(organism: Organism,
                                geometry: Geometry,
                                incident_pfd: u.Quantity,
                                grid_intensity_gCO2e_per_kWh: float) -> dict:
    """Check that deriving the yield did not flip the balance to a sink.

    Stage 1's derived yield is below the assumed 1.0 g/mol at every flux
    above ~100 umol.m-2.s-1, so the specific electricity rises and the net
    CO2 rises with it. A net emitter must stay a net emitter.

    Returns:
        dict with both balances and the comparison.

    Raises:
        AssertionError: if the derived balance is a sink where the assumed
            one was an emitter. Nothing in stage 1 can physically do that,
            so it would mean a defect here.
    """
    energy_carbon = load_energy_carbon()
    assumed = energy_carbon.carbon_balance(grid_intensity_gCO2e_per_kWh)
    derived = carbon_balance_from_stage1(organism, geometry, incident_pfd,
                                         grid_intensity_gCO2e_per_kWh)
    if derived['net_co2_kg_per_kg'] < assumed['net_co2_kg_per_kg']:
        raise AssertionError(
            "deriving the yield on light from the light-limited kinetics "
            f"IMPROVED the carbon balance, from "
            f"{assumed['net_co2_kg_per_kg']:+.3f} to "
            f"{derived['net_co2_kg_per_kg']:+.3f} kg CO2e per kg. That is "
            "not possible: the derived yield "
            f"({derived['yield_on_light_g_per_mol']:.3f} g/mol) is below the "
            f"assumed one "
            f"({derived['assumed_yield_on_light_g_per_mol']:.3f} g/mol) at "
            "this flux, so the reactor needs MORE photons and more "
            "electricity per kg. Check energy_link.py.")
    return {
        'assumed': assumed,
        'derived': derived,
        'extra_kWh_per_kg': (derived['total_kWh_per_kg']
                             - assumed['total_kWh_per_kg']),
        'extra_co2_kg_per_kg': (derived['net_co2_kg_per_kg']
                                - assumed['net_co2_kg_per_kg']),
    }


__all__ = [
    'load_energy_carbon', 'derived_lighting_parameters',
    'carbon_balance_from_stage1', 'assert_sign_is_not_improved',
]
