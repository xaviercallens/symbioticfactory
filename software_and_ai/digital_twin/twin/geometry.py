"""
Symbiotic Factory — Reactor geometry: the specific illuminated area
==================================================================
Module: twin / geometry.py
License: GNU GPLv3

Stage 1. a_light = S_light / V, the one design parameter Cornet's analysis
says actually sets a photobioreactor's ceiling.

    "the only design parameters in conceiving a good reactor are the
     specific illuminated area a_light (which must be increased as possible)
     and the dark volume fraction f_d (which must be decreased as possible)"
                        -- Cornet and Dussap 2009, Discussion

The closed forms for the geometries in that paper:

    rectangular, lit on one side        a_light = 1 / L
    rectangular, lit on two sides       a_light = 2 / L
    cylinder, lit radially              a_light = 4 / D
    anything else                       a_light = S_light / V, measured

L is the optical path length between the lit wall and the far wall, NOT the
vessel's largest dimension. D is the internal diameter.

WHY THIS IS A MODULE AND NOT THREE DIVISIONS
--------------------------------------------
Because the three cases differ by a factor of 4 and the mistake is invisible
in a result. A 1 m3 cylinder lit radially through its wall and the same
volume of 90 mm tubing differ by nothing a dimensional check can catch, and
by 7.8x in a_light -- which is 7.8x in productivity. Making the geometry a
named constructor forces the question "lit how, through what" to be answered
once, in the open, at the place where the number enters.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from . import units as u


@dataclass(frozen=True)
class Geometry:
    """A reactor's illuminated area per unit volume and its dark fraction.

    Args:
        name: a description for reports.
        specific_illuminated_area: a_light = S_light / V, in m-1.
        dark_volume_fraction: f_d, the fraction of the working volume that
            receives no light BY CONSTRUCTION (a downcomer, an unlit annulus,
            a headspace). Not the dark zone created by the culture's own
            self-shading, which is what gamma describes.
        working_volume: the liquid volume the productivity is per.
        path_length: the optical depth from the lit wall, where the geometry
            has a single one. None for geometries that do not.
    """

    name: str
    specific_illuminated_area: u.Quantity
    dark_volume_fraction: float
    working_volume: u.Quantity
    path_length: u.Quantity = None

    def __post_init__(self) -> None:
        if self.specific_illuminated_area.to(u.PER_M) <= 0.0:
            raise ValueError(
                "a_light must be positive: a reactor with no illuminated "
                "area has no light-limited productivity to report")
        if not 0.0 <= self.dark_volume_fraction < 1.0:
            raise ValueError(
                "the dark volume fraction f_d must lie in [0, 1), got "
                f"{self.dark_volume_fraction}; at 1 the whole reactor is "
                "dark")
        if self.working_volume.to(u.M3) <= 0.0:
            raise ValueError("the working volume must be positive")

    @property
    def illuminated_area(self) -> u.Quantity:
        """S_light, recovered as a_light * V."""
        return self.specific_illuminated_area * self.working_volume


def rectangular_one_side(path_length: u.Quantity,
                         working_volume: u.Quantity,
                         dark_volume_fraction: float = 0.0,
                         name: str = None) -> Geometry:
    """a_light = 1 / L. A flat panel lit through one face."""
    length = path_length.to(u.M)
    if length <= 0.0:
        raise ValueError(f"the path length must be positive, got {length} m")
    return Geometry(
        name=name or f"rectangular, lit on one side, L = {length * 1e3:.0f} mm",
        specific_illuminated_area=(1.0 / length) * u.PER_M,
        dark_volume_fraction=dark_volume_fraction,
        working_volume=working_volume,
        path_length=path_length)


def rectangular_two_sides(path_length: u.Quantity,
                          working_volume: u.Quantity,
                          dark_volume_fraction: float = 0.0,
                          name: str = None) -> Geometry:
    """a_light = 2 / L. A flat panel lit through both faces.

    The optical path each way is L/2, so `path_length` here is still the
    full wall-to-wall distance.
    """
    length = path_length.to(u.M)
    if length <= 0.0:
        raise ValueError(f"the path length must be positive, got {length} m")
    return Geometry(
        name=name or f"rectangular, lit on two sides, L = {length * 1e3:.0f} mm",
        specific_illuminated_area=(2.0 / length) * u.PER_M,
        dark_volume_fraction=dark_volume_fraction,
        working_volume=working_volume,
        path_length=0.5 * path_length)


def cylinder_radial(diameter: u.Quantity,
                    working_volume: u.Quantity,
                    dark_volume_fraction: float = 0.0,
                    name: str = None) -> Geometry:
    """a_light = 4 / D. A cylinder lit radially through its wall."""
    d = diameter.to(u.M)
    if d <= 0.0:
        raise ValueError(f"the diameter must be positive, got {d} m")
    return Geometry(
        name=name or f"cylinder, lit radially, D = {d * 1e3:.1f} mm",
        specific_illuminated_area=(4.0 / d) * u.PER_M,
        dark_volume_fraction=dark_volume_fraction,
        working_volume=working_volume,
        #: The radius: the deepest a photon entering the wall travels before
        #: it reaches the axis.
        path_length=0.5 * diameter)


def measured(specific_illuminated_area: u.Quantity,
             working_volume: u.Quantity,
             dark_volume_fraction: float = 0.0,
             name: str = 'measured geometry',
             path_length: u.Quantity = None) -> Geometry:
    """A geometry whose a_light was measured or computed elsewhere.

    Used for the reactors in Cornet's Table 2, where the paper states
    a_light directly, and for any vessel this repository has not reduced to
    one of the closed forms.
    """
    return Geometry(
        name=name,
        specific_illuminated_area=specific_illuminated_area,
        dark_volume_fraction=dark_volume_fraction,
        working_volume=working_volume,
        path_length=path_length)


def cylinder_diameter_for_volume(volume: u.Quantity,
                                 height_over_diameter: float) -> u.Quantity:
    """The internal diameter of a cylinder of a given volume and aspect ratio.

        V = pi/4 * D^2 * H,  H = r * D   =>   D = (4V / (pi * r))^(1/3)
    """
    if height_over_diameter <= 0.0:
        raise ValueError("the height-to-diameter ratio must be positive, got "
                         f"{height_over_diameter}")
    v = volume.to(u.M3)
    return ((4.0 * v / (math.pi * height_over_diameter)) ** (1.0 / 3.0)) * u.M


__all__ = [
    'Geometry', 'rectangular_one_side', 'rectangular_two_sides',
    'cylinder_radial', 'measured', 'cylinder_diameter_for_volume',
]
