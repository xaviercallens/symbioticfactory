"""
Symbiotic Factory — Cornet and Dussap 2009, Table 2, transcribed
===============================================================
Module: twin / reference_data.py
License: GNU GPLv3

The validation set for stage 1: 31 measured productivities from 8
photobioreactors of different geometry, lighting, mixing and scale, all
cultivating Arthrospira platensis, spanning 0.106 to 77 L of working volume
and 33 to 1590 umol.m-2.s-1 of incident flux.

SOURCE
------
Cornet, J.-F.; Dussap, C.-G. Biotechnol. Prog. 2009, 25, 424-435, Table 2 and
the Materials and Methods section. Post-print: arXiv:2011.05320.
Transcribed from the post-print PDF; `published_theoretical` is the paper's
own eq. (22) column, `experimental` its measured column, both in
kg.m-3.h-1.

THE PBR 2 CORRECTION, WHICH IS IN THE PAPER AND IS EASY TO MISS
---------------------------------------------------------------
PBR 2 is a 16 cm cylinder lit from ONE side. Its Materials and Methods entry
says, in full:

    "Special attention must be paid in this case that the mean incident
     hemispherical PFD appearing in Table 2 is given in front of the reactor
     and must be cosine averaged on half of the cylinder (divided by 2) in
     order to use in the final eq. (22)."

So the 11 PBR 2 fluxes in Table 2 are measured in front of the lamp, not
averaged over the lit surface, and eq. (22) takes HALF of each. `pfd_divisor`
carries that factor, and it is 2 only for PBR 2.

Applying eq. (22) to the printed PBR 2 fluxes without halving them
overpredicts those 11 points by 30% to 81% -- the largest single error
available in this validation set, and it looks like a model failure rather
than a transcription one. It is the reason this module exists as data with
provenance instead of a list of numbers in a test.

ROUNDING
--------
Both published columns are given to two significant figures, so each carries
up to +/-5% of quantisation at the low end of a mantissa (1.1e-2 covers
1.05e-2 to 1.15e-2). Any comparison tighter than that is comparing against
the paper's typesetting. `tests/test_cornet_validation.py` states this where
it chooses its tolerance.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

from . import units as u
from .geometry import Geometry, measured


@dataclass(frozen=True)
class ReferencePoint:
    """One row of Table 2.

    Args:
        reactor: the paper's label, 'PBR 1' to 'PBR 8'.
        mode: 'batch' or 'continuous'.
        pfd_umol_per_m2_per_s: the flux AS PRINTED in Table 2.
        experimental_kg_per_m3_per_h: the measured productivity.
        published_theoretical_kg_per_m3_per_h: the paper's eq. (22) value.
        published_deviation_pct: the paper's own deviation column,
            (theoretical - experimental) / experimental.
    """

    reactor: str
    mode: str
    pfd_umol_per_m2_per_s: float
    experimental_kg_per_m3_per_h: float
    published_theoretical_kg_per_m3_per_h: float
    published_deviation_pct: float

    @property
    def experimental(self) -> u.Quantity:
        return self.experimental_kg_per_m3_per_h * u.KG_PER_M3_PER_HOUR

    @property
    def published_theoretical(self) -> u.Quantity:
        return (self.published_theoretical_kg_per_m3_per_h
                * u.KG_PER_M3_PER_HOUR)


@dataclass(frozen=True)
class ReferenceReactor:
    """One of the paper's eight reactors.

    Args:
        label: 'PBR 1' to 'PBR 8'.
        description: geometry and lighting, from the M&M section.
        specific_illuminated_area_per_m: a_light as the paper states it.
        dark_volume_fraction: f_d as the paper states it.
        working_volume_L: the working liquid volume.
        pfd_divisor: the factor between the flux printed in Table 2 and the
            q that eq. (22) takes. 1 everywhere except PBR 2, where the
            paper instructs a division by 2; see the module docstring.
        points: the rows of Table 2 for this reactor.
    """

    label: str
    description: str
    specific_illuminated_area_per_m: float
    dark_volume_fraction: float
    working_volume_L: float
    pfd_divisor: float
    points: Tuple[ReferencePoint, ...]

    def geometry(self) -> Geometry:
        """The paper's stated a_light and f_d, as a Geometry."""
        return measured(
            specific_illuminated_area=(
                self.specific_illuminated_area_per_m * u.PER_M),
            working_volume=self.working_volume_L * u.LITRE,
            dark_volume_fraction=self.dark_volume_fraction,
            name=f"{self.label}: {self.description}")

    def incident_pfd(self, point: ReferencePoint) -> u.Quantity:
        """The q that eq. (22) takes, after any cosine averaging."""
        return ((point.pfd_umol_per_m2_per_s / self.pfd_divisor)
                * u.UMOL_PER_M2_PER_S)


def _p(reactor, mode, q, exp, theo, dev):
    return ReferencePoint(reactor, mode, q, exp, theo, dev)


#: Table 2 in full. 31 points across 8 reactors.
CORNET_2009_TABLE_2: Tuple[ReferenceReactor, ...] = (
    ReferenceReactor(
        label='PBR 1',
        description=('rectangular, lit on one side, 5 fluorescent tubes, '
                     '8 cm path'),
        specific_illuminated_area_per_m=12.5,
        dark_volume_fraction=0.0,
        working_volume_L=4.0,
        pfd_divisor=1.0,
        points=(
            _p('PBR 1', 'batch', 40, 1.6e-3, 1.8e-3, +12.0),
            _p('PBR 1', 'batch', 50, 2.1e-3, 2.4e-3, +14.0),
            _p('PBR 1', 'batch', 85, 3.2e-3, 3.5e-3, +9.0),
        )),
    ReferenceReactor(
        label='PBR 2',
        description=('cylindrical stirred tank, lit on one side, two 500 W '
                     'halogen projectors, 16 cm diameter; Table 2 fluxes are '
                     'measured in front of the reactor and the paper halves '
                     'them for eq. (22)'),
        specific_illuminated_area_per_m=12.5,
        dark_volume_fraction=0.0,
        working_volume_L=5.0,
        pfd_divisor=2.0,
        points=(
            _p('PBR 2', 'batch', 130, 2.6e-3, 2.8e-3, +8.0),
            _p('PBR 2', 'batch', 260, 4.7e-3, 4.9e-3, +4.0),
            _p('PBR 2', 'batch', 315, 5.0e-3, 5.4e-3, +8.0),
            _p('PBR 2', 'batch', 365, 5.3e-3, 5.9e-3, +13.0),
            _p('PBR 2', 'batch', 520, 7.1e-3, 7.4e-3, +4.0),
            _p('PBR 2', 'batch', 575, 7.2e-3, 7.8e-3, +8.0),
            _p('PBR 2', 'batch', 730, 9.5e-3, 8.9e-3, -6.0),
            _p('PBR 2', 'batch', 840, 1.1e-2, 9.6e-3, -4.0),
            _p('PBR 2', 'continuous', 630, 8.0e-3, 8.3e-3, +4.0),
            _p('PBR 2', 'continuous', 1045, 1.2e-2, 1.1e-2, -8.0),
            _p('PBR 2', 'continuous', 1570, 1.3e-2, 1.3e-2, 0.0),
        )),
    ReferenceReactor(
        label='PBR 3',
        description=('cylindrical stirred tank, lit radially by 55 halogen '
                     'lamps, 16 cm diameter; flux confirmed by actinometry'),
        specific_illuminated_area_per_m=25.0,
        dark_volume_fraction=0.0,
        working_volume_L=5.0,
        pfd_divisor=1.0,
        points=(
            _p('PBR 3', 'batch', 245, 1.3e-2, 1.4e-2, +8.0),
            _p('PBR 3', 'batch', 620, 1.9e-2, 2.2e-2, +15.0),
            _p('PBR 3', 'batch', 1095, 2.7e-2, 2.8e-2, +4.0),
            _p('PBR 3', 'batch', 1590, 3.3e-2, 3.2e-2, -3.0),
        )),
    ReferenceReactor(
        label='PBR 4',
        description=('cylindrical air-lift, lit radially by 48 halogen lamps, '
                     '10 cm diameter'),
        specific_illuminated_area_per_m=40.0,
        dark_volume_fraction=0.48,
        working_volume_L=7.0,
        pfd_divisor=1.0,
        points=(
            _p('PBR 4', 'continuous', 235, 1.0e-2, 1.1e-2, +10.0),
            _p('PBR 4', 'continuous', 365, 1.3e-2, 1.4e-2, +7.0),
            _p('PBR 4', 'continuous', 625, 1.7e-2, 1.9e-2, +12.0),
            _p('PBR 4', 'continuous', 780, 1.9e-2, 2.1e-2, +10.0),
        )),
    ReferenceReactor(
        label='PBR 5',
        description=('oblate cylindrical membrane reactor, lit by the height, '
                     '2.3 cm path; flux confirmed by actinometry'),
        specific_illuminated_area_per_m=43.5,
        dark_volume_fraction=0.0,
        working_volume_L=0.106,
        pfd_divisor=1.0,
        points=(
            _p('PBR 5', 'batch', 65, 8.9e-3, 9.5e-3, +7.0),
        )),
    ReferenceReactor(
        label='PBR 6',
        description=('double cylindrical air-lift (riser and downcomer), lit '
                     'radially by 350 halogen lamps, 15 cm diameter each; '
                     'experimental results from refs 31 and 32'),
        specific_illuminated_area_per_m=26.7,
        dark_volume_fraction=0.33,
        working_volume_L=77.0,
        pfd_divisor=1.0,
        points=(
            _p('PBR 6', 'batch', 390, 1.2e-2, 1.3e-2, +8.0),
            _p('PBR 6', 'continuous', 525, 1.4e-2, 1.5e-2, +7.0),
            _p('PBR 6', 'continuous', 840, 1.7e-2, 1.8e-2, +6.0),
        )),
    ReferenceReactor(
        label='PBR 7',
        description=('cylindrical with a centrifugation field from 4 paddles '
                     'at 300 rpm, lit radially by 44 fluorescent tubes; 3 cm '
                     'biofilm at the wall, 6 L working of 13.2 L total'),
        specific_illuminated_area_per_m=40.0,
        dark_volume_fraction=0.0,
        working_volume_L=6.0,
        pfd_divisor=1.0,
        points=(
            _p('PBR 7', 'batch', 190, 2.2e-2, 2.0e-2, -10.0),
            _p('PBR 7', 'batch', 340, 3.1e-2, 2.8e-2, -10.0),
            _p('PBR 7', 'batch', 530, 4.1e-2, 3.5e-2, -15.0),
        )),
    ReferenceReactor(
        label='PBR 8',
        description=('rectangular, lit on one side by 180 red LEDs at '
                     '635-655 nm, 4 cm path; flux confirmed by actinometry; '
                     'experimental results from ref 23'),
        specific_illuminated_area_per_m=25.0,
        dark_volume_fraction=0.0,
        working_volume_L=0.5,
        pfd_divisor=1.0,
        points=(
            _p('PBR 8', 'batch and continuous', 33, 3.3e-3, 3.5e-3, +6.0),
            _p('PBR 8', 'continuous', 135, 1.1e-2, 1.0e-2, -10.0),
        )),
)

#: The paper's own headline: "The maximum deviation observed [...] is +/- 15%".
PUBLISHED_MAXIMUM_DEVIATION_PCT = 15.0

#: Multiplicative envelope on <r_X>max from Table 1's OWN stated uncertainties,
#: propagated over the corners of rho_M = 0.80+/-0.02, phi = (1.85+/-0.10)e-9,
#: Ea = 162+/-8, Es = 640+/-30 and b = 0.030+/-0.002:
#:
#:     rho_M * phi * 2*alpha/(1+alpha)   spans  -8.6% to +8.9%
#:
#: K = 90+/-5 adds at most a further 3.8%, at the top of the flux range. This
#: is the band inside which "the implementation reproduces eq. 22" can be
#: asserted at all; anything tighter would be comparing against the paper's
#: typesetting rather than against its physics. Computed, not chosen:
#: `tests/test_cornet_validation.py` re-derives it rather than trusting this
#: number.
PARAMETER_ENVELOPE_FRACTION = 0.089

#: Points whose PRINTED theoretical value cannot be reconciled with eq. (22)
#: at any parameter set, keyed by (reactor label, printed PFD).
#:
#: ('PBR 1', 40) -- printed 1.8e-3 kg.m-3.h-1, this implementation 2.09e-3,
#:   +15.9%. The disagreement is in the SOURCE, and it can be shown without
#:   reference to any parameter value. Within one reactor a_light and f_d are
#:   fixed, so the ratio of eq. (22) at two fluxes depends on K alone:
#:
#:       r(50)/r(40) = ln(1 + 50/K) / ln(1 + 40/K)
#:
#:   which increases monotonically in K from 1 (as K -> 0) to 50/40 = 1.25
#:   (as K -> infinity). It can therefore NEVER equal the 2.4/1.8 = 1.333 the
#:   table prints for those two rows. The neighbouring pair is consistent:
#:   printed 3.5/2.4 = 1.458 against eq. (22)'s 1.505 at K = 90, inside
#:   two-significant-figure rounding. So 2.4e-3 and 3.5e-3 agree with each
#:   other and with the formula, and 1.8e-3 agrees with neither; had it been
#:   printed as 2.0e-3 the ratio would be 1.20 and all three would close. The
#:   paper's own deviation column carries +12 for this row, which is
#:   (1.8-1.6)/1.6, so 1.8 is what the authors computed with, not a
#:   transcription slip made here.
#:
#: ('PBR 5', 65) -- printed 9.5e-3, this implementation 1.074e-2, +13.0%,
#:   against a 9.4% tolerance. This one is NOT explained. It is the single
#:   point of a 0.106 L oblate cylindrical membrane reactor "lightened by the
#:   height", the most unusual geometry in the set and the only one whose
#:   a_light of 43.5 m-1 is not a simple 1/L, 2/L or 4/D; the stated 2.3 cm
#:   path would give 43.5 m-1 as 1/L, so the figure is self-consistent and
#:   the residual is left standing as a residual.
#:
#: Both are the LOWEST-flux point of their reactor, where the logarithm is
#: closest to linear and the printed values carry the least precision.
#: Neither is excluded to make a test pass: the test asserts that these two
#: still disagree, so that if the model is ever changed to agree with them,
#: it says so instead of quietly dropping an exception.
KNOWN_SOURCE_DISCREPANCIES = {
    ('PBR 1', 40.0),
    ('PBR 5', 65.0),
}


def all_points():
    """Yield (reactor, point) for every row of Table 2."""
    for reactor in CORNET_2009_TABLE_2:
        for point in reactor.points:
            yield reactor, point


def point_count() -> int:
    """How many rows Table 2 has. 31."""
    return sum(len(reactor.points) for reactor in CORNET_2009_TABLE_2)


def significant_figure_tolerance(printed_value: float,
                                 figures: int = 2) -> float:
    """Half-width of rounding a value to `figures`, as a fraction of it.

    1.1e-2 printed to two figures covers 1.05e-2 to 1.15e-2, i.e. +/-4.5%;
    9.6e-3 covers +/-0.52%. The quantisation is worst where the mantissa is
    smallest, which is exactly where this validation set's outliers sit.
    """
    import math
    if printed_value == 0.0:
        raise ValueError('a printed value of zero has no relative tolerance')
    exponent = math.floor(math.log10(abs(printed_value)))
    step = 10.0 ** (exponent - (figures - 1))
    return 0.5 * step / abs(printed_value)


__all__ = [
    'ReferencePoint', 'ReferenceReactor', 'CORNET_2009_TABLE_2',
    'PUBLISHED_MAXIMUM_DEVIATION_PCT', 'PARAMETER_ENVELOPE_FRACTION',
    'KNOWN_SOURCE_DISCREPANCIES', 'all_points', 'point_count',
    'significant_figure_tolerance',
]
