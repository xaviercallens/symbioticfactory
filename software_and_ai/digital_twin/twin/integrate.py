"""
Symbiotic Factory — The one stiff integrator
============================================
Module: twin / integrate.py
License: GNU GPLv3

Stage 0, layer 3. `scipy.integrate.solve_ivp` with BDF or Radau, an explicit
first step and explicit tolerances. One integrator, called one way, by
everything in this package.

WHY STIFF, AND WHY THAT IS NOT A PREFERENCE
-------------------------------------------
The closed-batch system in `balances.py` carries timescales five orders of
magnitude apart:

    gas-liquid transfer   1/kLa = 1/0.032 s-1   ~ 31 s
    biomass accumulation  C_X/r_X at 1 kg.m-3
                          and 8.4e-7 kg.m-3.s-1 ~ 1.2e6 s  (14 days)

An explicit method is stability-limited by the fastest mode, so integrating
two weeks of culture at a 31 s stability limit needs of order 10^6 steps for
a trajectory whose interesting features take days. RK45 does not fail
loudly on this; it quietly takes a very long time, or returns after hitting
a step limit with a trajectory that looks plausible. Both are worse than a
crash.

BDF and Radau are both A-stable and solve the implicit step with a Jacobian,
so their step size is set by accuracy rather than stability. They are the
only two methods this module accepts. Passing 'RK45' raises, with the reason.

TOLERANCES ARE ARGUMENTS, NOT DEFAULTS
--------------------------------------
`solve_ivp`'s own defaults are rtol=1e-3, atol=1e-6. For a state whose
components span 1e-1 (biomass, kg.m-3) to 2e2 (DIC, mol.m-3), a single
scalar atol of 1e-6 is 1e-5 relative on biomass and 5e-9 relative on DIC --
it silently means something different for each component. So `atol` here is
a PER-COMPONENT array scaled to each component's own magnitude, and both
tolerances appear in the result so that a conservation residual can be read
against the tolerance that produced it.

`first_step` is set explicitly too, to the fast timescale rather than to
scipy's heuristic, because the heuristic is derived from the initial
derivative and the initial derivative of a reactor at gas-liquid equilibrium
is nearly zero in the fast modes -- which produces a first step far too long
and a rejected-step cascade at the start of every run.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence, Tuple

import numpy as np
from scipy.integrate import solve_ivp

from . import units as u
from .state import FIELD_ORDER, FIELD_UNITS, ReactorState

#: The only methods allowed. Both are implicit and A-stable.
STIFF_METHODS = ('BDF', 'Radau')

#: Relative tolerance. 1e-8 is well inside what the parameters support
#: (Cornet's are quoted to 2-3 significant figures) and leaves four orders of
#: magnitude between integration error and the conservation residuals the
#: tests look for.
DEFAULT_RTOL = 1e-8

#: Per-component absolute tolerances, in each component's SI unit. Each is
#: about 1e-10 of the quantity's working magnitude.
DEFAULT_ATOL = {
    'biomass': 1e-11,                    # kg.m-3, against ~1
    'dissolved_inorganic_carbon': 1e-9,  # mol.m-3, against ~200
    'dissolved_nitrogen': 1e-10,         # mol.m-3, against ~30
    'dissolved_phosphorus': 1e-11,       # mol.m-3, against ~2
    'dissolved_oxygen': 1e-11,           # mol.m-3, against ~0.25
    'temperature': 1e-9,                 # K, against ~308
}

#: The fastest timescale in the system, used as the first step. 1/kLa at the
#: design point is 31 s; a tenth of it starts the solver inside the fast mode
#: instead of across it.
DEFAULT_FIRST_STEP_S = 3.0


@dataclass(frozen=True)
class Trajectory:
    """The result of one integration.

    Args:
        times: the time points, in seconds.
        states: one ReactorState per time point.
        method: the solver used.
        rtol: the relative tolerance used.
        atol: the per-component absolute tolerances used, in FIELD_ORDER.
        n_steps: solver steps taken.
        n_rhs_evaluations: right-hand-side evaluations.
        message: the solver's own message.
    """

    times: Tuple[float, ...]
    states: Tuple[ReactorState, ...]
    method: str
    rtol: float
    atol: Tuple[float, ...]
    n_steps: int
    n_rhs_evaluations: int
    message: str

    @property
    def final(self) -> ReactorState:
        return self.states[-1]

    @property
    def initial(self) -> ReactorState:
        return self.states[0]

    def duration(self) -> u.Quantity:
        return (self.times[-1] - self.times[0]) * u.S


def integrate(derivative: Callable[[float, ReactorState],
                                   Sequence[u.Quantity]],
              initial_state: ReactorState,
              duration: u.Quantity,
              n_output_points: int = 101,
              method: str = 'BDF',
              rtol: float = DEFAULT_RTOL,
              atol: dict = None,
              first_step_s: float = DEFAULT_FIRST_STEP_S) -> Trajectory:
    """Integrate a reactor trajectory with a stiff solver.

    Args:
        derivative: a callable (t_seconds, ReactorState) -> a sequence of six
            Quantities in FIELD_ORDER. It receives and returns Quantities, so
            a dimension error inside the right-hand side is caught on the
            first evaluation rather than appearing as a wrong trajectory.
        initial_state: the state at t = 0.
        duration: how long to integrate for.
        n_output_points: how many points to report, evenly spaced.
        method: 'BDF' or 'Radau'.
        rtol: relative tolerance.
        atol: per-component absolute tolerances; defaults to DEFAULT_ATOL.
        first_step_s: the solver's first step, in seconds.

    Returns:
        A Trajectory.

    Raises:
        ValueError: if the method is not stiff, if the duration is not
            positive, or if the solver fails to reach the end of the
            interval. A failed integration is an error, not a short
            trajectory to be used anyway.
    """
    if method not in STIFF_METHODS:
        raise ValueError(
            f"method must be one of {list(STIFF_METHODS)}, got {method!r}. "
            "This system has a 31 s gas-transfer mode and a 14 day growth "
            "mode; an explicit method is stability-limited by the former and "
            "would need of order 1e6 steps to cross the latter. If you need "
            "an explicit method, the system you are integrating is not this "
            "one.")
    seconds = duration.to(u.S)
    if seconds <= 0.0:
        raise ValueError(f"the duration must be positive, got {seconds} s")
    if n_output_points < 2:
        raise ValueError(
            f"need at least two output points, got {n_output_points}")

    tolerances = dict(DEFAULT_ATOL if atol is None else atol)
    missing = set(FIELD_ORDER) - set(tolerances)
    if missing:
        raise ValueError(
            f"atol must give a tolerance for every state component; missing "
            f"{sorted(missing)}")
    atol_array = np.array([tolerances[name] for name in FIELD_ORDER],
                          dtype=float)

    def rhs(t: float, y: np.ndarray) -> np.ndarray:
        state = ReactorState.from_array(y)
        quantities = derivative(t, state)
        if len(quantities) != len(FIELD_ORDER):
            raise ValueError(
                f"the derivative returned {len(quantities)} components, "
                f"expected {len(FIELD_ORDER)} in the order "
                f"{list(FIELD_ORDER)}")
        return np.array(
            [q.to(FIELD_UNITS[name] / u.S)
             for q, name in zip(quantities, FIELD_ORDER)], dtype=float)

    t_eval = np.linspace(0.0, seconds, n_output_points)
    solution = solve_ivp(
        rhs, (0.0, seconds), np.array(initial_state.as_array(), dtype=float),
        method=method, t_eval=t_eval, rtol=rtol, atol=atol_array,
        first_step=min(first_step_s, seconds))

    if not solution.success:
        raise ValueError(
            f"the {method} solver did not reach t = {seconds:.4g} s: "
            f"{solution.message}. A partial trajectory is not a result.")

    return Trajectory(
        times=tuple(float(t) for t in solution.t),
        states=tuple(ReactorState.from_array(solution.y[:, i])
                     for i in range(solution.y.shape[1])),
        method=method,
        rtol=rtol,
        atol=tuple(float(a) for a in atol_array),
        n_steps=int(len(solution.t)),
        n_rhs_evaluations=int(solution.nfev),
        message=str(solution.message))


__all__ = ['STIFF_METHODS', 'DEFAULT_RTOL', 'DEFAULT_ATOL',
           'DEFAULT_FIRST_STEP_S', 'Trajectory', 'integrate']
