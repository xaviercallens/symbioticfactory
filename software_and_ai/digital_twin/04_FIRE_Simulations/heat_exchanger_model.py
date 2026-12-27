"""
Symbiotic Factory — Heat Exchanger (ε-NTU on a computed U)
==========================================================
Module: 04_FIRE_Simulations / heat_exchanger_model.py
License: GNU GPLv3

Counter-current tube-in-tube economiser recovering heat from the outgoing
~300 °C HTL product stream into the incoming ~25 °C wet algal slurry.

WHAT CHANGED, AND WHY IT MATTERS
--------------------------------
The previous version took ``U = 150 W/(m²·K)`` as a constructor default. That
single asserted number decided the design gate, and nothing in the repository
justified it. U is now *computed* from the geometry and the flow, so the
recovery figure follows from physics a reader can re-derive:

    1/UA = 1/(h_i A_i) + ln(d_o/d_i)/(2π k_w L) + 1/(h_o A_o)

with h on each side from a standard, named correlation and water properties
from IAPWS-97. The result is worse than the asserted value, not better: see
``U_REFERENCE_NOTE`` below. That is the point of computing it.

EXTERNAL MODELS USED (all citable; no correlation is invented here)
------------------------------------------------------------------
Water / steam properties
    IAPWS-IF97: W. Wagner et al., "The IAPWS Industrial Formulation 1997 for
    the Thermodynamic Properties of Water and Steam", J. Eng. Gas Turbines
    Power 122 (2000) 150-184. Via the `iapws` package (IAPWS97 class).
    Transport properties: IAPWS 2008 (viscosity) and IAPWS 2011 (conductivity),
    as implemented by the same package.

Laminar duct flow, thermal entry region (Nu)
    Hausen's correlation, as given in Incropera & DeWitt, "Fundamentals of Heat
    and Mass Transfer", eq. 8.57:
        Nu = 3.66 + 0.0668 Gz / (1 + 0.04 Gz^(2/3)),  Gz = (D/L) Re Pr
    Reduces to the fully developed constant-wall-temperature value Nu = 3.66
    as Gz → 0 (Incropera eq. 8.55).

Turbulent duct flow (Nu)
    Gnielinski, "New equations for heat and mass transfer in turbulent pipe
    and channel flow", Int. Chem. Eng. 16 (1976) 359-368:
        Nu = (f/8)(Re-1000)Pr / (1 + 12.7 (f/8)^0.5 (Pr^(2/3) - 1))
    with the Petukhov friction factor f = (0.790 ln Re - 1.64)^-2.
    Stated validity: 3000 < Re < 5e6, 0.5 < Pr < 2000.

Laminar annulus (Nu)
    Incropera & DeWitt Table 8.2, inner surface heated / outer adiabatic. The
    tabulated Nu_i is interpolated in the diameter ratio d_i/d_o.

Hydraulic diameter for the annulus
    D_h = D_shell - d_o (standard definition for a concentric annulus).

WHAT THIS MODEL STILL CANNOT TELL YOU
-------------------------------------
1.  The cold side is an algal slurry, not water. At the solids loading this
    process implies it is non-Newtonian, and the project has no measured
    rheology. Water properties are used because they are the only defensible
    ones available, and they *overstate* the cold-side coefficient: a shear-
    thinning slurry in laminar flow has a lower effective conductivity-to-
    viscosity ratio than water. Every recovery figure here is therefore an
    UPPER BOUND on the real exchanger, not a prediction. This is stated rather
    than patched with a guessed correction factor.
2.  Fouling is not modelled. An HTL product stream deposits; a real design adds
    a fouling resistance that lowers U further. No defensible fouling factor
    for this duty exists in the project, so none is invented.
3.  The annulus of the baseline design sits at Re ~ 2200 — the transitional
    regime, where neither the laminar table nor Gnielinski is valid. The model
    reports that explicitly instead of silently picking one. See
    ``regime_warnings`` in the returned dict.

Usage: python heat_exchanger_model.py
"""

import math

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from pathlib import Path as _Path

#: The twin's directory, so the chart lands beside the other reports whatever
#: the working directory happens to be. It used to be a bare relative path,
#: which meant the chart was written wherever the caller stood: correct when
#: run from the twin directory, into the REPOSITORY ROOT when the test suite
#: imported the module from there. That is why the committed charts drifted
#: out of date -- regenerating them only worked if you happened to be in the
#: right directory -- and why an untracked copy kept appearing at the root.
_REPORT_DIR = _Path(__file__).resolve().parent.parent


try:
    from iapws import IAPWS97
except ImportError as exc:  # pragma: no cover - exercised only without the dep
    raise ImportError(
        "This model needs IAPWS-97 water properties: pip install iapws\n"
        "It is a hard dependency on purpose. The previous version of this file "
        "hard-coded cp and an overall U instead, which is exactly the problem "
        "this module now fixes -- falling back to invented constants would "
        "reintroduce it silently."
    ) from exc


#: What the computed U comes out at for the baseline geometry, against the
#: 150 W/(m²·K) the previous version asserted. Kept as a module constant so the
#: discrepancy is visible without running anything.
U_REFERENCE_NOTE = (
    "Baseline computed U ~= 87 W/(m2.K) on the outer area of the inner tube, "
    "against the 150 W/(m2.K) previously asserted: the old default was "
    "optimistic by a factor of ~1.7, which is why the old model reported 39.0% "
    "recovery where the computed one reports ~25%. Note that U is an OUTPUT "
    "here, not an input: it falls out of the geometry, the flow and the "
    "properties, and it changes with every one of them."
)

#: Reynolds bounds between which neither the laminar nor the turbulent
#: correlation is defensible (Gnielinski's own lower bound is 3000).
RE_LAMINAR_MAX = 2300.0
RE_TURBULENT_MIN = 3000.0


# =============================================================================
# Nusselt correlations — each one named, with its validity range enforced
# =============================================================================
def nusselt_laminar_entry(Re, Pr, D, L):
    """Hausen, thermal entry region, constant wall temperature.

    Incropera eq. 8.57. Tends to 3.66 (eq. 8.55) as the Graetz number falls,
    i.e. as the flow becomes thermally fully developed.
    """
    Gz = (D / L) * Re * Pr
    return 3.66 + (0.0668 * Gz) / (1.0 + 0.04 * Gz ** (2.0 / 3.0))


def nusselt_gnielinski(Re, Pr):
    """Gnielinski (1976) with the Petukhov friction factor."""
    f = (0.790 * math.log(Re) - 1.64) ** -2
    return ((f / 8.0) * (Re - 1000.0) * Pr) / (
        1.0 + 12.7 * math.sqrt(f / 8.0) * (Pr ** (2.0 / 3.0) - 1.0)
    )


#: Incropera & DeWitt Table 8.2 — fully developed laminar flow in a concentric
#: annulus, inner surface at uniform temperature, outer surface adiabatic.
_ANNULUS_NU_TABLE = (
    (0.05, 17.46),
    (0.10, 11.56),
    (0.25, 7.37),
    (0.50, 5.74),
    (1.00, 4.86),
)


def nusselt_laminar_annulus(diameter_ratio):
    """Interpolate Table 8.2 in d_i/d_o for the inner (heated) surface."""
    ratios = [r for r, _nu in _ANNULUS_NU_TABLE]
    nus = [nu for _r, nu in _ANNULUS_NU_TABLE]
    return float(np.interp(diameter_ratio, ratios, nus))


def _side_coefficient(Re, Pr, k, D_h, L, *, annulus_ratio=None):
    """Return (h, Nu, correlation name, warning-or-None) for one side."""
    if Re < RE_LAMINAR_MAX:
        if annulus_ratio is not None:
            Nu = nusselt_laminar_annulus(annulus_ratio)
            name = "Incropera Table 8.2 (laminar annulus, inner wall heated)"
        else:
            Nu = nusselt_laminar_entry(Re, Pr, D_h, L)
            name = "Hausen (laminar, thermal entry)"
        return Nu * k / D_h, Nu, name, None

    if Re >= RE_TURBULENT_MIN:
        Nu = nusselt_gnielinski(Re, Pr)
        return Nu * k / D_h, Nu, "Gnielinski (1976)", None

    # 2300 <= Re < 3000: no correlation here is defensible. Report the laminar
    # value, which is the conservative one, and say so loudly.
    if annulus_ratio is not None:
        Nu = nusselt_laminar_annulus(annulus_ratio)
        name = "Incropera Table 8.2 (laminar) -- USED OUTSIDE ITS RANGE"
    else:
        Nu = nusselt_laminar_entry(Re, Pr, D_h, L)
        name = "Hausen (laminar) -- USED OUTSIDE ITS RANGE"
    warning = (
        f"Re = {Re:.0f} is in the transitional regime ({RE_LAMINAR_MAX:.0f}"
        f"-{RE_TURBULENT_MIN:.0f}), where neither the laminar table nor "
        f"Gnielinski is valid. The laminar (conservative) value is reported; "
        f"the true coefficient may be up to ~2x higher. Treat any recovery "
        f"figure that depends on this side as bounded, not predicted."
    )
    return Nu * k / D_h, Nu, name, warning


# =============================================================================
# Counter-current tube-in-tube exchanger
# =============================================================================
class CounterCurrentHeatExchanger:
    """ε-NTU counter-current exchanger with U computed from correlations.

    Geometry: the cold slurry runs inside the inner tube (the stream that
    fouls and may need cleaning); the hot HTL product runs in the annulus.

    Pressures default to the HTL loop pressure, because at 300 °C water must be
    above ~8.6 MPa to stay liquid; ``factory_mdo_model`` heats to 300 °C at
    150 bar, so 15 MPa is used on both sides (the slurry is pumped to pressure
    before the economiser in any real HTL loop).
    """

    def __init__(self,
                 T_hot_in=300.0,       # °C
                 T_cold_in=25.0,       # °C
                 m_dot_hot=0.01,       # kg/s
                 m_dot_cold=0.01,      # kg/s
                 P_hot_MPa=15.0,
                 P_cold_MPa=15.0,
                 tube_length=2.0,      # m
                 tube_id=0.021,        # m — inner tube bore
                 tube_od=0.025,        # m — inner tube outside diameter
                 shell_id=0.040,       # m — outer tube bore
                 k_wall=16.0,          # W/(m·K) — 316L stainless
                 ):
        self.T_hot_in = T_hot_in
        self.T_cold_in = T_cold_in
        self.m_dot_hot = m_dot_hot
        self.m_dot_cold = m_dot_cold
        self.P_hot = P_hot_MPa
        self.P_cold = P_cold_MPa
        self.L = tube_length
        self.d_i = tube_id
        self.d_o = tube_od
        self.D_sh = shell_id
        self.k_wall = k_wall

        if not self.d_i < self.d_o < self.D_sh:
            raise ValueError(
                f"geometry must satisfy tube_id < tube_od < shell_id, got "
                f"{self.d_i} / {self.d_o} / {self.D_sh}"
            )

    # -- properties ---------------------------------------------------------
    @staticmethod
    def _water(T_celsius, P_MPa):
        """IAPWS-97 state at a bulk temperature and pressure."""
        return IAPWS97(T=T_celsius + 273.15, P=P_MPa)

    # -- the exchanger ------------------------------------------------------
    def compute(self, max_iter=50, tol=1e-4):
        """Solve the exchanger, iterating because properties depend on T.

        Properties are evaluated at each side's mean bulk temperature, so the
        outlet temperatures and the properties have to converge together.
        """
        T_hot_out = self.T_hot_in - 0.3 * (self.T_hot_in - self.T_cold_in)
        T_cold_out = self.T_cold_in + 0.3 * (self.T_hot_in - self.T_cold_in)

        A_in = math.pi * self.d_i * self.L
        A_out = math.pi * self.d_o * self.L
        A_flow_tube = math.pi * self.d_i ** 2 / 4.0
        A_flow_ann = math.pi / 4.0 * (self.D_sh ** 2 - self.d_o ** 2)
        D_h_ann = self.D_sh - self.d_o
        R_wall = math.log(self.d_o / self.d_i) / (2.0 * math.pi * self.k_wall * self.L)

        result = None
        for _iteration in range(max_iter):
            cold = self._water(0.5 * (self.T_cold_in + T_cold_out), self.P_cold)
            hot = self._water(0.5 * (self.T_hot_in + T_hot_out), self.P_hot)

            cp_cold = cold.cp * 1000.0          # kJ/(kg·K) -> J/(kg·K)
            cp_hot = hot.cp * 1000.0

            v_cold = self.m_dot_cold / (cold.rho * A_flow_tube)
            Re_cold = cold.rho * v_cold * self.d_i / cold.mu
            h_cold, Nu_cold, corr_cold, warn_cold = _side_coefficient(
                Re_cold, cold.Prandt, cold.k, self.d_i, self.L)

            v_hot = self.m_dot_hot / (hot.rho * A_flow_ann)
            Re_hot = hot.rho * v_hot * D_h_ann / hot.mu
            h_hot, Nu_hot, corr_hot, warn_hot = _side_coefficient(
                Re_hot, hot.Prandt, hot.k, D_h_ann, self.L,
                annulus_ratio=self.d_o / self.D_sh)

            UA = 1.0 / (1.0 / (h_cold * A_in) + R_wall + 1.0 / (h_hot * A_out))

            C_cold = self.m_dot_cold * cp_cold
            C_hot = self.m_dot_hot * cp_hot
            C_min, C_max = min(C_cold, C_hot), max(C_cold, C_hot)
            C_r = C_min / C_max
            NTU = UA / C_min

            if abs(C_r - 1.0) < 1e-10:
                epsilon = NTU / (1.0 + NTU)
            else:
                e = math.exp(-NTU * (1.0 - C_r))
                epsilon = (1.0 - e) / (1.0 - C_r * e)

            Q_max = C_min * (self.T_hot_in - self.T_cold_in)
            Q = epsilon * Q_max
            new_hot_out = self.T_hot_in - Q / C_hot
            new_cold_out = self.T_cold_in + Q / C_cold

            converged = (abs(new_hot_out - T_hot_out) < tol
                         and abs(new_cold_out - T_cold_out) < tol)
            T_hot_out, T_cold_out = new_hot_out, new_cold_out

            warnings = [w for w in (warn_cold, warn_hot) if w]
            # The slurry caveat is unconditional: it is a property of the duty,
            # not of this operating point.
            warnings.append(
                "Cold side modelled with water properties; the real stream is a "
                "non-Newtonian algal slurry with no measured rheology in this "
                "project. Recovery is an UPPER BOUND, not a prediction."
            )

            dT1 = self.T_hot_in - T_cold_out
            dT2 = T_hot_out - self.T_cold_in
            LMTD = dT1 if abs(dT1 - dT2) < 0.01 else (dT1 - dT2) / math.log(dT1 / dT2)

            result = {
                'T_hot_in': self.T_hot_in,
                'T_cold_in': self.T_cold_in,
                'epsilon': epsilon,
                'NTU': NTU,
                'C_r': C_r,
                'UA_W_per_K': UA,
                'U_outer_W_m2K': UA / A_out,
                'Q_actual_W': Q,
                'Q_max_W': Q_max,
                'T_hot_out': T_hot_out,
                'T_cold_out': T_cold_out,
                'LMTD': LMTD,
                'area_m2': A_out,
                'recovery_pct': epsilon * 100.0,
                'Re_cold': Re_cold, 'Re_hot': Re_hot,
                'Nu_cold': Nu_cold, 'Nu_hot': Nu_hot,
                'h_cold': h_cold, 'h_hot': h_hot,
                'correlation_cold': corr_cold,
                'correlation_hot': corr_hot,
                'R_wall_K_per_W': R_wall,
                'cp_cold': cp_cold, 'cp_hot': cp_hot,
                'iterations': _iteration + 1,
                'converged': converged,
                'regime_warnings': warnings,
            }
            if converged:
                break

        return result

    # -- what the gate would need -------------------------------------------
    def length_for_recovery(self, target_epsilon, max_length_m=500.0):
        """Smallest tube length reaching AT LEAST ``target_epsilon``.

        This does NOT change the gate threshold; it answers what the design
        would have to become to meet the threshold it already has.

        Note the "at least". Effectiveness is monotonic in length but *not
        continuous*: as the tube lengthens, the cold stream leaves hotter, its
        viscosity falls, and the Reynolds number eventually crosses 3000, at
        which point the model switches from the laminar correlation to
        Gnielinski. Nusselt numbers step up discontinuously there, as the
        published correlations themselves do at the regime boundary. For the
        baseline duty the 85% gate happens to fall inside that step, so no
        length gives exactly 85%: see ``length_for_recovery_detail``.
        """
        return self.length_for_recovery_detail(target_epsilon, max_length_m)['length_m']

    def length_for_recovery_detail(self, target_epsilon, max_length_m=500.0):
        """``length_for_recovery`` plus what happens at the solution.

        Returns a dict with the length, the effectiveness actually achieved,
        and -- when the target lands on a correlation discontinuity -- the
        effectiveness just below it, so the step is visible rather than
        averaged away.
        """
        if not 0.0 < target_epsilon < 1.0:
            raise ValueError("target_epsilon must be in (0, 1)")

        original = self.L
        try:
            def eps_at(length):
                self.L = length
                return self.compute()['epsilon']

            lo, hi = 0.05, max_length_m
            if eps_at(hi) < target_epsilon:
                return {'length_m': None, 'epsilon_achieved': None,
                        'epsilon_below': None, 'discontinuous': False,
                        'note': f'not reachable by length alone within {max_length_m:g} m'}

            # Bisect on the monotone (but possibly stepped) curve.
            for _ in range(80):
                mid = 0.5 * (lo + hi)
                if eps_at(mid) < target_epsilon:
                    lo = mid
                else:
                    hi = mid

            eps_hi = eps_at(hi)
            eps_lo = eps_at(lo)
            # If the effectiveness just below the solution is already close to
            # the target the curve is continuous there; a wide gap means the
            # bisection has converged onto a correlation step.
            discontinuous = bool((eps_hi - eps_lo) > 1e-3)
            note = None
            if discontinuous:
                note = (
                    f"the target falls inside a correlation discontinuity: "
                    f"effectiveness steps from {eps_lo*100:.1f}% to "
                    f"{eps_hi*100:.1f}% at L = {hi:.2f} m, where the cold side "
                    f"crosses Re = {RE_TURBULENT_MIN:.0f} and the model moves "
                    f"from the laminar correlation to Gnielinski. No length "
                    f"yields exactly {target_epsilon*100:.0f}%."
                )
            return {'length_m': float(hi), 'epsilon_achieved': float(eps_hi),
                    'epsilon_below': float(eps_lo), 'discontinuous': discontinuous,
                    'note': note}
        finally:
            self.L = original


# =============================================================================
# Runner
# =============================================================================
def run_simulation():
    print("=" * 74)
    print("  DIGITAL TWIN — HTL Economiser, U computed from correlations (FIRE)")
    print("=" * 74)

    hx = CounterCurrentHeatExchanger()
    r = hx.compute()

    print(f"\n  --- Baseline (L = {hx.L} m, {hx.d_i*1000:.0f}/{hx.d_o*1000:.0f} mm "
          f"tube in {hx.D_sh*1000:.0f} mm shell) ---")
    print(f"  Cold side  Re = {r['Re_cold']:8.0f}   Nu = {r['Nu_cold']:6.2f}   "
          f"h = {r['h_cold']:7.1f} W/(m²·K)")
    print(f"             {r['correlation_cold']}")
    print(f"  Hot side   Re = {r['Re_hot']:8.0f}   Nu = {r['Nu_hot']:6.2f}   "
          f"h = {r['h_hot']:7.1f} W/(m²·K)")
    print(f"             {r['correlation_hot']}")
    print(f"  Wall resistance        {r['R_wall_K_per_W']:.6f} K/W "
          f"({100*r['R_wall_K_per_W']/(1/r['UA_W_per_K']):.2f}% of the total)")
    print(f"  UA                     {r['UA_W_per_K']:.2f} W/K")
    print(f"  U (on outer area)      {r['U_outer_W_m2K']:.1f} W/(m²·K)")
    print(f"  NTU                    {r['NTU']:.3f}    C_r = {r['C_r']:.3f}")
    print(f"  Outlets                hot {r['T_hot_out']:.1f} °C, "
          f"cold {r['T_cold_out']:.1f} °C")
    print(f"  THERMAL RECOVERY       {r['recovery_pct']:.1f}%   "
          f"(converged in {r['iterations']} iterations)")

    print(f"\n  {U_REFERENCE_NOTE}")

    print("\n  --- What the 85% gate would require (threshold unchanged) ---")
    detail = hx.length_for_recovery_detail(0.85)
    if detail['length_m'] is None:
        print(f"  {detail['note']}")
    else:
        print(f"  Shortest tube reaching 85%:    {detail['length_m']:.2f} m "
              f"({detail['length_m']/hx.L:.0f}x the baseline), achieving "
              f"{detail['epsilon_achieved']*100:.1f}%")
        if detail['discontinuous']:
            print(f"  NOTE: {detail['note']}")
    print("  Alternative: raise the flow into the turbulent regime, or add")
    print("  surface. Both are design changes, not parameter changes.")

    print("\n  --- Caveats that no amount of tube length fixes ---")
    for w in r['regime_warnings']:
        print(f"  * {w}")
    print("=" * 74)

    # ---- plots ----
    lengths = np.linspace(0.5, 60.0, 120)
    recoveries = []
    for L in lengths:
        hx_L = CounterCurrentHeatExchanger(tube_length=float(L))
        recoveries.append(hx_L.compute()['recovery_pct'])

    flows = np.linspace(0.002, 0.20, 60)
    rec_flow, re_cold_flow = [], []
    for m in flows:
        hx_m = CounterCurrentHeatExchanger(m_dot_hot=float(m), m_dot_cold=float(m))
        rm = hx_m.compute()
        rec_flow.append(rm['recovery_pct'])
        re_cold_flow.append(rm['Re_cold'])

    fig, axes = plt.subplots(1, 3, figsize=(18, 5))
    fig.suptitle('HTL Economiser — recovery from computed U (IAPWS-97 + named correlations)',
                 fontsize=13, fontweight='bold')

    axes[0].plot(lengths, recoveries, 'b-', linewidth=2)
    axes[0].axhline(85, color='r', linestyle='--', label='Gate: 85%')
    axes[0].axvline(2.0, color='grey', linestyle=':', label='Baseline L = 2 m')
    # Where the design ACTUALLY sits (kept from the chart fix of #13): without this point the curve crosses the 85% line and reads as
    # though the gate were met, while the specified 2 m exchanger is far below it.
    axes[0].plot([hx.L], [r['recovery_pct']], 'o', color='darkred', markersize=9, zorder=5,
                 label=f"DESIGN as specified: {hx.L:.0f} m, {r['recovery_pct']:.0f}%")
    axes[0].set_xlabel('Tube length (m)'); axes[0].set_ylabel('Recovery (%)')
    axes[0].set_title('Recovery vs length'); axes[0].legend(); axes[0].grid(alpha=0.3)

    axes[1].plot(flows * 1000, rec_flow, 'g-', linewidth=2)
    axes[1].axhline(85, color='r', linestyle='--', label='Gate: 85%')
    axes[1].set_xlabel('Mass flow each side (g/s)'); axes[1].set_ylabel('Recovery (%)')
    axes[1].set_title('Recovery vs flow (L = 2 m)'); axes[1].legend(); axes[1].grid(alpha=0.3)

    axes[2].plot(flows * 1000, re_cold_flow, 'k-', linewidth=2)
    axes[2].axhspan(RE_LAMINAR_MAX, RE_TURBULENT_MIN, color='orange', alpha=0.3,
                    label='Transitional — no valid correlation')
    axes[2].set_xlabel('Mass flow each side (g/s)'); axes[2].set_ylabel('Cold-side Re')
    axes[2].set_title('Flow regime of the cold side'); axes[2].legend(); axes[2].grid(alpha=0.3)

    plt.tight_layout()
    plt.savefig(_REPORT_DIR / 'heat_exchanger_report.png', dpi=150)
    print("\n  📊 Report saved to: heat_exchanger_report.png")

    return r['recovery_pct']


if __name__ == '__main__':
    run_simulation()