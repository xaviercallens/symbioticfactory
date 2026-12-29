"""
Symbiotic Factory — The reactor state vector
============================================
Module: twin / state.py
License: GNU GPLv3

Stage 0, layer 2: ONE state vector, named once, for every module in this
package to agree on.

    C_X    biomass                           kg.m-3
    DIC    total dissolved inorganic carbon  mol.m-3
    N      dissolved nitrogen (as nitrate)   mol.m-3
    P      dissolved phosphorus (as phosphate) mol.m-3
    O2     dissolved oxygen                  mol.m-3
    T      temperature                       K

WHAT IS NOT IN IT
-----------------
pH. It is computed from DIC and alkalinity by `carbonate.py`, and carrying it
as a state would give the integrator a seventh variable with no conservation
law to hold it honest. See that module's docstring.

Alkalinity is not a state either, but for the opposite reason: over a
photoautotrophic batch it is CONSTANT. The sodium stays in solution when the
carbon leaves with the biomass. It is therefore a parameter of the run, and
`ReactorConditions` carries it. A reactor dosed with acid or base, or one
assimilating nitrate (which consumes a proton equivalent per nitrogen), would
need it as a state; both are out of scope for stage 1 and `balances.py` says
where that term would enter.

Biomass is a mass concentration and the nutrients are molar. That asymmetry
is deliberate: biomass is weighed on a filter and nutrients are assayed by
concentration, so these are the units the measurements arrive in, and
`stoichiometry.py` holds the one conversion between them.

ORDERING
--------
`as_array` and `from_array` fix the order of the six components so that the
integrator's y vector means the same thing on both sides of `solve_ivp`. The
order is the field order of the dataclass; `FIELD_ORDER` names it, and
`tests/test_state.py` pins it. Nothing should index the array by a literal.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Sequence, Tuple

from . import units as u

#: The order of the components in the integrator's state array.
FIELD_ORDER: Tuple[str, ...] = (
    'biomass', 'dissolved_inorganic_carbon', 'dissolved_nitrogen',
    'dissolved_phosphorus', 'dissolved_oxygen', 'temperature',
)

#: The unit each component is stored in inside the array. SI base units
#: throughout, so the array is dimensionally homogeneous by construction.
FIELD_UNITS = {
    'biomass': u.KG_PER_M3,
    'dissolved_inorganic_carbon': u.MOL_PER_M3,
    'dissolved_nitrogen': u.MOL_PER_M3,
    'dissolved_phosphorus': u.MOL_PER_M3,
    'dissolved_oxygen': u.MOL_PER_M3,
    'temperature': u.KELVIN,
}


@dataclass(frozen=True)
class ReactorState:
    """The six quantities that evolve in time.

    Args:
        biomass: C_X, dry biomass concentration.
        dissolved_inorganic_carbon: total DIC, the sum of CO2(aq), HCO3- and
            CO3--.
        dissolved_nitrogen: dissolved N available for assimilation, as
            nitrate.
        dissolved_phosphorus: dissolved P available for assimilation.
        dissolved_oxygen: dissolved O2.
        temperature: culture temperature.
    """

    biomass: u.Quantity
    dissolved_inorganic_carbon: u.Quantity
    dissolved_nitrogen: u.Quantity
    dissolved_phosphorus: u.Quantity
    dissolved_oxygen: u.Quantity
    temperature: u.Quantity

    def __post_init__(self) -> None:
        for name in FIELD_ORDER:
            value = getattr(self, name)
            if not isinstance(value, u.Quantity):
                raise u.DimensionalityError(
                    f"ReactorState.{name} must be a Quantity, got "
                    f"{type(value).__name__} ({value!r}). Multiply the number "
                    f"by a unit: e.g. 1.5 * units.{_unit_name(name)}.")
            #: .to() raises on a dimension mismatch, which is the check.
            value.to(FIELD_UNITS[name])
        if self.temperature.to(u.KELVIN) <= 0.0:
            raise ValueError(
                "temperature is absolute and must be positive in kelvin, got "
                f"{self.temperature.to(u.KELVIN)} K. A Celsius figure passed "
                "as kelvin is the usual cause.")
        for name in ('biomass', 'dissolved_inorganic_carbon',
                     'dissolved_nitrogen', 'dissolved_phosphorus',
                     'dissolved_oxygen'):
            if getattr(self, name).to(FIELD_UNITS[name]) < 0.0:
                raise ValueError(
                    f"{name} is a concentration and cannot be negative, got "
                    f"{getattr(self, name)}")

    def as_array(self) -> Tuple[float, ...]:
        """The state as a tuple of SI magnitudes, in FIELD_ORDER."""
        return tuple(getattr(self, name).to(FIELD_UNITS[name])
                     for name in FIELD_ORDER)

    @classmethod
    def from_array(cls, values: Sequence[float]) -> 'ReactorState':
        """Rebuild a state from a tuple of SI magnitudes in FIELD_ORDER."""
        if len(values) != len(FIELD_ORDER):
            raise ValueError(
                f"the state has {len(FIELD_ORDER)} components "
                f"{list(FIELD_ORDER)}, got {len(values)} values")
        return cls(**{name: float(value) * FIELD_UNITS[name]
                      for name, value in zip(FIELD_ORDER, values)})

    def temperature_C(self) -> float:
        """The temperature in degrees Celsius, for the CTMI term."""
        return self.temperature.to(u.KELVIN) - 273.15

    def replace(self, **changes: u.Quantity) -> 'ReactorState':
        """A copy with some components replaced."""
        unknown = set(changes) - set(FIELD_ORDER)
        if unknown:
            raise ValueError(
                f"unknown state component(s) {sorted(unknown)}; the "
                f"components are {list(FIELD_ORDER)}")
        current = {name: getattr(self, name) for name in FIELD_ORDER}
        current.update(changes)
        return ReactorState(**current)


def _unit_name(field_name: str) -> str:
    """The units module's name for a component's unit, for error messages."""
    return {
        'biomass': 'KG_PER_M3',
        'dissolved_inorganic_carbon': 'MOL_PER_M3',
        'dissolved_nitrogen': 'MOL_PER_M3',
        'dissolved_phosphorus': 'MOL_PER_M3',
        'dissolved_oxygen': 'MOL_PER_M3',
        'temperature': 'KELVIN',
    }[field_name]


@dataclass(frozen=True)
class ReactorConditions:
    """What is held fixed over a run, as opposed to what evolves.

    Args:
        alkalinity: carbonate alkalinity, constant over a photoautotrophic
            batch. See the module docstring.
        incident_pfd: q, the mean hemispherical incident photon flux density.
        co2_partial_pressure: in the sparge gas.
        o2_partial_pressure: in the sparge gas.
        kla: volumetric gas-liquid transfer coefficient, as a Quantity.
    """

    alkalinity: u.Quantity
    incident_pfd: u.Quantity
    co2_partial_pressure: u.Quantity
    o2_partial_pressure: u.Quantity
    kla: u.Quantity

    def __post_init__(self) -> None:
        if self.alkalinity.to(u.MOL_PER_M3) <= 0.0:
            raise ValueError(
                "carbonate alkalinity must be positive; a photoautotrophic "
                "culture of an alkaliphile in a medium with no alkalinity "
                "has no carbon buffer and no defined pH trajectory")
        if self.incident_pfd.to(u.UMOL_PER_M2_PER_S) < 0.0:
            raise ValueError("the incident PFD cannot be negative")
        if self.kla.to(u.PER_S) < 0.0:
            raise ValueError("kLa cannot be negative")


assert FIELD_ORDER == tuple(f.name for f in fields(ReactorState)), (
    "FIELD_ORDER must match the dataclass field order, because from_array "
    "and as_array rely on it")

__all__ = ['FIELD_ORDER', 'FIELD_UNITS', 'ReactorState', 'ReactorConditions']
