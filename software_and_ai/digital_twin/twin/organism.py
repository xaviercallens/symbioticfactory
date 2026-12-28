"""
Symbiotic Factory — Organism parameter sets for the light-limited reactor
========================================================================
Module: twin / organism.py
License: GNU GPLv3

Stage 1. Every parameter of Cornet and Dussap's productivity formula, with
its published value, its published uncertainty and its source, in one place
so that no module can quietly hold a different one.

SOURCE
------
Cornet, J.-F.; Dussap, C.-G. Biotechnol. Prog. 2009, 25, 424-435, Table 1
("Values of all the predictive parameters used (general and specific)").
Post-print: arXiv:2011.05320.

    GENERAL predictive parameters (any photosynthetic microorganism)
      rho_M  = 0.80 +/- 0.02              maximum energetic yield        (eq. 7)
      phi    = (1.85 +/- 0.10)e-9 kg/umol mass quantum yield, NITRATE   (eq. 13)
      n      -> infinity                  degree of collimation

    SPECIFIC predictive parameters (Arthrospira platensis)
      Ea = 162 +/- 8   m2/kg              mass absorption coefficient
      Es = 640 +/- 30  m2/kg              mass scattering coefficient
      b  = 0.030 +/- 0.002                backscattered fraction
      K  = 90 +/- 5    umol/m2/s          half saturation constant      (eq. 15)

THERE IS EXACTLY ONE IDENTIFIABLE PARAMETER
-------------------------------------------
K. The paper is explicit that it "is the only parameter of the model to be
identified", that it is specific to an organism, and that it varies by about
+/-30% across the prokaryotes and eukaryotes they have measured. Everything
else is predicted a priori -- from the design of the reactor (a_light, f_d) or
from the group's earlier spectroscopy (Ea, Es, b) and thermodynamics (rho_M,
phi). That is the whole point of the formula and the reason stage 1 has no
free parameters to fit.

So K is the only field below a calibration may touch, and
`ArthrospiraPlatensis` keeps it as a constructor argument for exactly that
reason. Changing any other value to improve agreement with data is fitting,
not calibration.

WHY phi DEPENDS ON THE NITROGEN SOURCE
--------------------------------------
Reducing nitrate to the amine level costs 8 electrons per nitrogen; ammonium
costs none. phi = 1.85e-9 kg/umol is the NITRATE figure, and it is the right
one here: the paper's whole validation set, and the medium this repository
cultures in, use nitrate. On ammonium the mass quantum yield is higher, and
using the nitrate figure there would understate productivity.

CYANOBACTERIUM VS EUKARYOTIC MICROALGA
--------------------------------------
`respires_in_the_dark` is the single flag that separates the two cases, and
it is a property of the organism, not an assumption of the reactor model.
See `gamma.py` for what it changes and why it cannot be left implicit.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import radiative
from . import units as u
from .stoichiometry import ARTHROSPIRA_PLATENSIS, BiomassFormula

#: Cornet's default when an organism's radiative properties are unmeasured.
#: The paper: alpha "often ranges between 0.85 and 0.95", and taking 0.9
#: costs "only +/- 5% of deviation on the final result".
DEFAULT_LINEAR_SCATTERING_MODULUS = 0.9


@dataclass(frozen=True)
class Organism:
    """The parameters of one photosynthetic microorganism.

    Args:
        name: for reports and error messages.
        maximum_energetic_yield: rho_M, dimensionless, in (0, 1].
        mass_quantum_yield: phi, kg of dry biomass per umol of photons.
        half_saturation_pfd: K, umol.m-2.s-1. The only identifiable one.
        absorption_coefficient: Ea, m2/kg.
        scattering_coefficient: Es, m2/kg.
        backscattered_fraction: b, dimensionless.
        respires_in_the_dark: True for a eukaryotic microalga, whose
            compartmentation lets mitochondrial respiration continue in the
            dark volume; False for a cyanobacterium, in which light inhibits
            respiration so that r_X = 0 in the dark volume.
        cardinal_temperatures_C: (T_min, T_opt, T_max) for the CTMI term.
        formula: the C-molar elemental formula of the dry biomass.
    """

    name: str
    maximum_energetic_yield: float
    mass_quantum_yield: u.Quantity
    half_saturation_pfd: u.Quantity
    absorption_coefficient: u.Quantity
    scattering_coefficient: u.Quantity
    backscattered_fraction: float
    respires_in_the_dark: bool
    cardinal_temperatures_C: tuple
    formula: BiomassFormula = field(default_factory=BiomassFormula)

    def __post_init__(self) -> None:
        if not 0.0 < self.maximum_energetic_yield <= 1.0:
            raise ValueError(
                "the maximum energetic yield rho_M is a thermodynamic "
                f"efficiency and must lie in (0, 1], got "
                f"{self.maximum_energetic_yield}")
        if self.mass_quantum_yield.to(u.KG_PER_UMOL) <= 0.0:
            raise ValueError("the mass quantum yield phi must be positive")
        if self.half_saturation_pfd.to(u.UMOL_PER_M2_PER_S) <= 0.0:
            raise ValueError(
                "the half saturation constant K must be positive: the "
                "efficiency factor K/q*ln(1+q/K) is undefined at K = 0")
        t_min, t_opt, t_max = self.cardinal_temperatures_C
        if not t_min < t_opt < t_max:
            raise ValueError(
                "the cardinal temperatures must satisfy T_min < T_opt < "
                f"T_max, got {self.cardinal_temperatures_C}")

    @property
    def linear_scattering_modulus(self) -> float:
        """alpha, computed from this organism's Ea, Es and b."""
        return radiative.linear_scattering_modulus(
            self.absorption_coefficient, self.scattering_coefficient,
            self.backscattered_fraction)

    @property
    def is_cyanobacterium(self) -> bool:
        """True when respiration is inhibited by light (r_X = 0 in the dark)."""
        return not self.respires_in_the_dark


def arthrospira_platensis(
        half_saturation_pfd: u.Quantity = None) -> Organism:
    """Arthrospira (Spirulina) platensis, Cornet and Dussap 2009 Table 1.

    Args:
        half_saturation_pfd: K. Defaults to the published 90 umol.m-2.s-1.
            This is the ONLY parameter a calibration may legitimately move;
            see the module docstring.
    """
    return Organism(
        name='Arthrospira platensis',
        maximum_energetic_yield=0.80,
        mass_quantum_yield=1.85e-9 * u.KG_PER_UMOL,
        half_saturation_pfd=(half_saturation_pfd if half_saturation_pfd
                             is not None else 90.0 * u.UMOL_PER_M2_PER_S),
        absorption_coefficient=162.0 * u.M2_PER_KG,
        scattering_coefficient=640.0 * u.M2_PER_KG,
        backscattered_fraction=0.030,
        #: A cyanobacterium. Light inhibits respiration, so r_X = 0 in the
        #: dark volume and the maximum productivity is reached for any
        #: gamma <= 1. Cornet and Dussap, section 3.3.
        respires_in_the_dark=False,
        #: Arthrospira grows from about 15 C to about 45 C with an optimum
        #: near 36 C; Cornet's cultures were held at 35-36 C, stated in the
        #: paper's Materials and Methods as "their optimal values for growth".
        cardinal_temperatures_C=(15.0, 36.0, 45.0),
        formula=ARTHROSPIRA_PLATENSIS,
    )


#: Published uncertainties on Table 1, for the sensitivity report. These are
#: the paper's own +/- figures, not a guess at them.
ARTHROSPIRA_UNCERTAINTIES = {
    'maximum_energetic_yield': 0.02,
    'mass_quantum_yield_kg_per_umol': 0.10e-9,
    'absorption_coefficient_m2_per_kg': 8.0,
    'scattering_coefficient_m2_per_kg': 30.0,
    'backscattered_fraction': 0.002,
    'half_saturation_pfd_umol_per_m2_per_s': 5.0,
}

__all__ = [
    'DEFAULT_LINEAR_SCATTERING_MODULUS', 'Organism', 'arthrospira_platensis',
    'ARTHROSPIRA_UNCERTAINTIES',
]
