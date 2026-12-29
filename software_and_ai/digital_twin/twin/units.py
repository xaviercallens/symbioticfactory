"""
Symbiotic Factory — Dimensional units for the photobioreactor twin
==================================================================
Module: twin / units.py
License: GNU GPLv3

Stage 0, layer 1: no physical quantity crosses a module boundary as a bare
float.

WHY NOT pint
------------
`requirements.txt` in this directory carries an explicit policy: a dependency
is listed only if something in the repository imports it, and six packages
were removed under that policy because the modules named after them turned
out to be hand-written correlations. Adding `pint` would put a 3 MB
dependency and a unit registry in the import path of every simulation in
order to use perhaps twenty units. This module is ~200 lines, has no
dependency, and does the one thing the policy actually needs: it fails
loudly, at runtime, on an implicit conversion.

If a later stage needs unit PARSING ("3.2 umol/J" from a config file), swap
this for pint then and keep the same surface: `Quantity`, `.to()`, `.value`.

WHAT IT GUARANTEES
------------------
  * A `Quantity` stores its magnitude in SI BASE units and a dimension
    exponent vector. Nothing else is stored, so there is no "which unit is
    this in" question to get wrong.
  * `+` and `-` between different dimensions raise `DimensionalityError`.
  * `+` and `-` between a `Quantity` and a bare number raise, ALWAYS --
    including when the number is 0.0 and when the quantity is dimensionless.
    A bare number is the error this module exists to catch; `sum()` starting
    from integer 0 is exactly how a units layer silently stops working.
  * `*` and `/` combine dimensions; `**` multiplies them by an integer or
    half-integer exponent.
  * Comparisons between different dimensions raise rather than returning
    False, because `if flux > threshold` silently answering False is worse
    than a crash.
  * `.to(unit)` returns a bare float, and is the ONLY way to get one. It
    raises if the requested unit has the wrong dimension.

The seven base dimensions are SI's: mass, length, time, amount of substance,
thermodynamic temperature, electric current, luminous intensity. Photons are
counted in `mol` (and `umol`), not as a dimension of their own: a photon flux
density is amount per area per time, which is what every correlation in the
photobioreactor literature actually means by umol.m-2.s-1.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Dict, Tuple

#: Order of the exponent tuple carried by every Quantity.
BASE_DIMENSIONS: Tuple[str, ...] = ('kg', 'm', 's', 'mol', 'K', 'A', 'cd')

_DIMENSION_SYMBOL = {
    'kg': 'kg', 'm': 'm', 's': 's', 'mol': 'mol', 'K': 'K', 'A': 'A',
    'cd': 'cd',
}


class DimensionalityError(TypeError):
    """Raised when an operation mixes incompatible dimensions.

    Subclasses TypeError, not ValueError: adding a length to a time is a
    type error about what the operands ARE, not a complaint about their
    magnitudes.
    """


def _as_exponents(mapping: Dict[str, object]) -> Tuple[Fraction, ...]:
    """Normalise a {base unit: exponent} mapping into the exponent tuple."""
    unknown = set(mapping) - set(BASE_DIMENSIONS)
    if unknown:
        raise ValueError(
            f"unknown base dimension(s) {sorted(unknown)}; the base "
            f"dimensions are {list(BASE_DIMENSIONS)}")
    return tuple(Fraction(mapping.get(name, 0)) for name in BASE_DIMENSIONS)


def _format_dimension(exponents: Tuple[Fraction, ...]) -> str:
    """Render an exponent tuple as 'kg.m-3.s-1', or 'dimensionless'."""
    parts = []
    for name, exponent in zip(BASE_DIMENSIONS, exponents):
        if exponent == 0:
            continue
        symbol = _DIMENSION_SYMBOL[name]
        if exponent == 1:
            parts.append(symbol)
        else:
            parts.append(f"{symbol}{exponent}")
    return '.'.join(parts) if parts else 'dimensionless'


class Quantity:
    """A magnitude in SI base units together with its dimension.

    Build one by multiplying a number by a unit from this module:

        >>> from twin.units import KG_PER_M3, M
        >>> c = 1.5 * KG_PER_M3
        >>> c.to(KG_PER_M3)
        1.5

    Args:
        value: magnitude expressed in SI BASE units.
        exponents: the dimension exponent tuple, in BASE_DIMENSIONS order.
    """

    __slots__ = ('_value', '_exponents')

    def __init__(self, value: float, exponents: Tuple[Fraction, ...]):
        self._value = float(value)
        self._exponents = exponents

    # -- construction ------------------------------------------------------

    @classmethod
    def base(cls, value: float, **dimensions: object) -> 'Quantity':
        """Build a quantity from keyword exponents, e.g. base(1.0, kg=1, m=-3)."""
        return cls(value, _as_exponents(dimensions))

    # -- inspection --------------------------------------------------------

    @property
    def value(self) -> float:
        """Magnitude in SI base units.

        Prefer `.to(unit)`: this property does not say which unit it is in,
        and reading it is how a dimension error gets past this module.
        """
        return self._value

    @property
    def exponents(self) -> Tuple[Fraction, ...]:
        return self._exponents

    @property
    def dimension(self) -> str:
        return _format_dimension(self._exponents)

    @property
    def is_dimensionless(self) -> bool:
        return all(e == 0 for e in self._exponents)

    def to(self, unit: 'Quantity') -> float:
        """Magnitude expressed in `unit`, as a bare float.

        Raises:
            DimensionalityError: if `unit` has a different dimension.
        """
        if not isinstance(unit, Quantity):
            raise DimensionalityError(
                f"to() needs a Quantity as the target unit, got "
                f"{type(unit).__name__}. Use one of the module's unit "
                "constants, e.g. KG_PER_M3.")
        if unit._exponents != self._exponents:
            raise DimensionalityError(
                f"cannot express [{self.dimension}] in a unit of "
                f"[{unit.dimension}]")
        return self._value / unit._value

    # -- arithmetic --------------------------------------------------------

    def _require_quantity(self, other: object, operation: str) -> 'Quantity':
        if not isinstance(other, Quantity):
            raise DimensionalityError(
                f"cannot {operation} a bare {type(other).__name__} "
                f"({other!r}) and a quantity of [{self.dimension}]. Multiply "
                "the number by a unit first, e.g. 3.2 * UMOL_PER_J. This is "
                "refused for 0 and for dimensionless quantities too: a bare "
                "number is exactly the mistake this layer exists to catch.")
        return other

    def _require_same_dimension(self, other: 'Quantity', operation: str) -> None:
        if other._exponents != self._exponents:
            raise DimensionalityError(
                f"cannot {operation} [{self.dimension}] and "
                f"[{other.dimension}]")

    def __add__(self, other: object) -> 'Quantity':
        other = self._require_quantity(other, 'add')
        self._require_same_dimension(other, 'add')
        return Quantity(self._value + other._value, self._exponents)

    __radd__ = __add__

    def __sub__(self, other: object) -> 'Quantity':
        other = self._require_quantity(other, 'subtract')
        self._require_same_dimension(other, 'subtract')
        return Quantity(self._value - other._value, self._exponents)

    def __rsub__(self, other: object) -> 'Quantity':
        other = self._require_quantity(other, 'subtract')
        self._require_same_dimension(other, 'subtract')
        return Quantity(other._value - self._value, self._exponents)

    def __mul__(self, other: object) -> 'Quantity':
        if isinstance(other, Quantity):
            return Quantity(
                self._value * other._value,
                tuple(a + b for a, b in zip(self._exponents, other._exponents)))
        if isinstance(other, (int, float)):
            return Quantity(self._value * other, self._exponents)
        return NotImplemented

    __rmul__ = __mul__

    def __truediv__(self, other: object) -> 'Quantity':
        if isinstance(other, Quantity):
            return Quantity(
                self._value / other._value,
                tuple(a - b for a, b in zip(self._exponents, other._exponents)))
        if isinstance(other, (int, float)):
            return Quantity(self._value / other, self._exponents)
        return NotImplemented

    def __rtruediv__(self, other: object) -> 'Quantity':
        if isinstance(other, (int, float)):
            return Quantity(other / self._value,
                            tuple(-e for e in self._exponents))
        return NotImplemented

    def __pow__(self, exponent: object) -> 'Quantity':
        if not isinstance(exponent, (int, float, Fraction)):
            return NotImplemented
        power = Fraction(exponent).limit_denominator(12)
        if power != Fraction(exponent):
            raise ValueError(
                f"exponent {exponent} is not a simple fraction; raising a "
                "dimensional quantity to an arbitrary real power has no "
                "dimension")
        return Quantity(self._value ** float(exponent),
                        tuple(e * power for e in self._exponents))

    def __neg__(self) -> 'Quantity':
        return Quantity(-self._value, self._exponents)

    def __pos__(self) -> 'Quantity':
        return self

    def __abs__(self) -> 'Quantity':
        return Quantity(abs(self._value), self._exponents)

    # -- comparison --------------------------------------------------------

    def _compare(self, other: object, operation: str) -> float:
        other = self._require_quantity(other, f'compare ({operation})')
        self._require_same_dimension(other, f'compare ({operation})')
        return other._value

    def __lt__(self, other: object) -> bool:
        return self._value < self._compare(other, '<')

    def __le__(self, other: object) -> bool:
        return self._value <= self._compare(other, '<=')

    def __gt__(self, other: object) -> bool:
        return self._value > self._compare(other, '>')

    def __ge__(self, other: object) -> bool:
        return self._value >= self._compare(other, '>=')

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Quantity):
            return NotImplemented
        return (self._exponents == other._exponents
                and self._value == other._value)

    def __hash__(self) -> int:
        return hash((self._value, self._exponents))

    # -- display -----------------------------------------------------------

    def __repr__(self) -> str:
        return f"Quantity({self._value!r}, [{self.dimension}])"

    def __str__(self) -> str:
        return f"{self._value:g} {self.dimension}"


def _unit(**dimensions: object) -> Quantity:
    return Quantity(1.0, _as_exponents(dimensions))


# =============================================================================
# Base and derived units. Each is a Quantity of magnitude 1 in SI base units,
# so `3.2 * UMOL_PER_J` and `x.to(UMOL_PER_J)` are exact inverses.
# =============================================================================

DIMENSIONLESS = _unit()

KG = _unit(kg=1)
G = 1e-3 * KG
M = _unit(m=1)
MM = 1e-3 * M
CM = 1e-2 * M
S = _unit(s=1)
HOUR = 3600.0 * S
DAY = 86400.0 * S
MOL = _unit(mol=1)
UMOL = 1e-6 * MOL
KELVIN = _unit(K=1)

M2 = M ** 2
M3 = M ** 3
LITRE = 1e-3 * M3

#: Energy: 1 J = 1 kg.m2.s-2
JOULE = _unit(kg=1, m=2, s=-2)
KJ = 1e3 * JOULE
WATT = JOULE / S
KWH = 3.6e6 * JOULE

#: Biomass concentration, kg.m-3 (numerically identical to g/L).
KG_PER_M3 = KG / M3
G_PER_L = G / LITRE

#: Volumetric productivity.
KG_PER_M3_PER_S = KG_PER_M3 / S
KG_PER_M3_PER_HOUR = KG_PER_M3 / HOUR
G_PER_L_PER_DAY = G_PER_L / DAY

#: Photon flux density (PFD), umol photons per m2 per s.
UMOL_PER_M2_PER_S = UMOL / (M2 * S)

#: Volumetric photon absorption rate, umol.m-3.s-1.
UMOL_PER_M3_PER_S = UMOL / (M3 * S)

#: Specific illuminated area a_light = S_light / V, m-1.
PER_M = DIMENSIONLESS / M

#: Rate constants.
PER_S = DIMENSIONLESS / S
PER_HOUR = DIMENSIONLESS / HOUR
PER_DAY = DIMENSIONLESS / DAY

#: Mass absorption and scattering coefficients, m2.kg-1.
M2_PER_KG = M2 / KG

#: Mass quantum yield: kg of dry biomass per umol of photons.
KG_PER_UMOL = KG / UMOL
G_PER_MOL = G / MOL

#: Photon efficacy of a luminaire: umol of photons per joule at the wall.
UMOL_PER_J = UMOL / JOULE

#: Molar concentration.
MOL_PER_M3 = MOL / M3
MOL_PER_L = MOL / LITRE
MMOL_PER_L = 1e-3 * MOL_PER_L

#: Volumetric gas-liquid mass transfer, kg.m-3.s-1 and its driving kLa.
KG_PER_S = KG / S

__all__ = [
    'BASE_DIMENSIONS', 'DimensionalityError', 'Quantity',
    'DIMENSIONLESS', 'KG', 'G', 'M', 'MM', 'CM', 'S', 'HOUR', 'DAY', 'MOL',
    'UMOL', 'KELVIN', 'M2', 'M3', 'LITRE', 'JOULE', 'KJ', 'WATT', 'KWH',
    'KG_PER_M3', 'G_PER_L', 'KG_PER_M3_PER_S', 'KG_PER_M3_PER_HOUR',
    'G_PER_L_PER_DAY', 'UMOL_PER_M2_PER_S', 'UMOL_PER_M3_PER_S', 'PER_M',
    'PER_S', 'PER_HOUR', 'PER_DAY', 'M2_PER_KG', 'KG_PER_UMOL', 'G_PER_MOL',
    'UMOL_PER_J', 'MOL_PER_M3', 'MOL_PER_L', 'MMOL_PER_L', 'KG_PER_S',
]
