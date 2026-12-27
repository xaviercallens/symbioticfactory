"""
Symbiotic Factory Digital Twin — HTL Subcritical Thermodynamics
===============================================================
Module: 04_FIRE_Simulations / htl_subcritical.py
License: GNU GPLv3

Thermodynamics of subcritical water during Hydrothermal Liquefaction (HTL):

  1. The dielectric constant of liquid water as a function of temperature AND
     pressure (IAPWS, via water_dielectric.py)
  2. A first-order Arrhenius depolymerization model for wet algal biomass
  3. An empirical Higher Heating Value correlation for the resulting bio-crude

WHAT THIS IS, AND IS NOT
------------------------
Despite its former title, this script does NOT use Cantera. Items 2 and 3 are
hand-fitted algebraic correlations with no reaction network, no species
balance and no equilibrium solver behind them. Item 1 is tabulated IAPWS data.
Treat 2 and 3 as order-of-magnitude placeholders until they are fitted to real
HTL data.

Usage:
    python htl_subcritical.py
"""

import importlib.util
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use('Agg')  # Non-interactive backend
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



def _load_sibling(filename, name):
    """Import a module that lives next to this one, whatever the CWD is."""
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).resolve().parent / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_wd = _load_sibling('water_dielectric.py', 'sf_water_dielectric')
dielectric_constant = _wd.dielectric_constant
saturation_temperature = _wd.saturation_temperature
max_liquid_temperature = _wd.max_liquid_temperature
is_liquid = _wd.is_liquid

#: Operating pressure of the HTL autoclave. SAFETY.md and the README quote
#: 10-25 MPa; 15 MPa is the nominal set point used by the flowsheet.
DEFAULT_PRESSURE_MPA = 15.0


# =============================================================================
# 1. Arrhenius Depolymerization Kinetics
# =============================================================================
def arrhenius_rate(T_celsius, Ea=75000.0, A=1e8):
    """First-order rate constant for biomass depolymerization, k = A exp(-Ea/RT).

    Ea ~ 75 kJ/mol is a literature value for cellulose hydrolysis; A is a
    placeholder that has NOT been fitted to algal HTL data.
    """
    R = 8.314  # J/(mol·K)
    T_K = T_celsius + 273.15
    return A * np.exp(-Ea / (R * T_K))


def biocrude_conversion(T_celsius, hold_time_s):
    """Fractional conversion X = 1 - exp(-k t) (first order, single lump)."""
    k = arrhenius_rate(T_celsius)
    return 1.0 - np.exp(-k * hold_time_s)


# =============================================================================
# 2. Bio-Crude Higher Heating Value (HHV)
# =============================================================================
def predict_hhv(T_celsius):
    """Empirical HHV of algal bio-crude as a function of HTL temperature.

    A straight line through the 28-39 MJ/kg range reported by Toor et al.
    (2011) and Biller & Ross (2011). It carries no elemental composition, so
    it cannot be checked against a Dulong correlation.
    """
    hhv = 28.0 + 0.035 * (T_celsius - 200.0)
    return min(hhv, 39.0)  # Physical cap


# =============================================================================
# 3. Simulation Runner
# =============================================================================
def run_htl_simulation(pressure_mpa=DEFAULT_PRESSURE_MPA, hold_time_s=1800):
    """Sweep HTL temperature across the LIQUID range at the given pressure.

    The sweep deliberately stops at the saturation temperature: above it the
    vessel contains steam, whose dielectric constant is ~1.5, so the organic-
    solvent behaviour HTL depends on is simply gone.
    """
    t_max_liquid = max_liquid_temperature(pressure_mpa)
    t_sat = saturation_temperature(pressure_mpa)
    # Stay just inside the liquid region and inside the tabulated range.
    t_top = min(t_max_liquid - 1.0, 378.0)
    temps = np.linspace(200, t_top, 200)

    dielectrics = [dielectric_constant(t, pressure_mpa) for t in temps]
    rates = [arrhenius_rate(t) for t in temps]
    conversions = [biocrude_conversion(t, hold_time_s) for t in temps]
    hhvs = [predict_hhv(t) for t in temps]

    # "Best" temperature by crude yield x energy density.
    energy_densities = [c * h for c, h in zip(conversions, hhvs)]
    best_idx = int(np.argmax(energy_densities))
    best_T = temps[best_idx]
    at_upper_edge = best_idx >= len(temps) - 2

    print("=" * 70)
    print("  SYMBIOTIC FACTORY DIGITAL TWIN — HTL Thermodynamics")
    print("  (empirical correlations + IAPWS dielectric data; NOT Cantera)")
    print("=" * 70)
    print(f"  Operating Pressure:     {pressure_mpa:.1f} MPa")
    if t_sat is None:
        print(f"  Phase limit:            supercritical above {t_max_liquid:.1f} °C")
    else:
        print(f"  Boiling point at P:     {t_sat:.1f} °C  ← liquid only below this")
    print(f"  Swept range:            200 – {t_top:.1f} °C")
    print(f"  Hold Time:              {hold_time_s/60:.0f} minutes")
    print(f"  ---")
    print(f"  Dielectric at 300 °C:   ε_r = {dielectric_constant(300, pressure_mpa):.1f}"
          f"   (polar → organic solvent transition)")
    print(f"  Best T in range:        {best_T:.1f} °C"
          + ("  ⚠️ this is the TOP OF THE SWEPT RANGE, not an interior optimum"
             if at_upper_edge else ""))
    print(f"  Dielectric at best T:   ε_r = {dielectric_constant(best_T, pressure_mpa):.1f}")
    print(f"  Conversion at best T:   {conversions[best_idx]*100:.1f}%")
    print(f"  Bio-Crude HHV:          {hhvs[best_idx]:.1f} MJ/kg")
    if at_upper_edge:
        print("  ---")
        print("  Conversion rises monotonically with temperature in this model, so")
        print("  the 'best' point is always the hottest liquid state available. To")
        print("  run hotter you must raise the pressure to keep water liquid:")
        for p in (10.0, 15.0, 20.0, 25.0):
            t_s = saturation_temperature(p)
            limit = "supercritical (no liquid above 374 °C)" if t_s is None \
                else f"liquid up to {t_s:.0f} °C"
            print(f"    {p:>5.1f} MPa → {limit}")
    print("=" * 70)

    # Generate plots
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle(f'Symbiotic Factory — HTL Subcritical Thermodynamics '
                 f'({pressure_mpa:.0f} MPa)', fontsize=14, fontweight='bold')

    axes[0, 0].plot(temps, dielectrics, 'b-', linewidth=2, label='IAPWS, liquid water')
    axes[0, 0].axhline(y=20, color='r', linestyle='--', alpha=0.7,
                       label='ε_r = 20 (organic solvent)')
    if t_sat is not None:
        axes[0, 0].axvline(x=t_sat, color='k', linestyle=':', alpha=0.8,
                           label=f'boils at {t_sat:.0f} °C')
    axes[0, 0].set_xlabel('Temperature (°C)')
    axes[0, 0].set_ylabel('Dielectric Constant (ε_r)')
    axes[0, 0].set_title('Water Dielectric vs. Temperature')
    axes[0, 0].legend()
    axes[0, 0].grid(True, alpha=0.3)

    axes[0, 1].semilogy(temps, rates, 'r-', linewidth=2)
    axes[0, 1].set_xlabel('Temperature (°C)')
    axes[0, 1].set_ylabel('Rate Constant k (1/s)')
    axes[0, 1].set_title('Arrhenius Depolymerization Rate (unfitted)')
    axes[0, 1].grid(True, alpha=0.3)

    axes[1, 0].plot(temps, [c * 100 for c in conversions], 'g-', linewidth=2)
    axes[1, 0].axvline(x=best_T, color='orange', linestyle='--', alpha=0.7,
                       label=f'Range edge: {best_T:.0f}°C' if at_upper_edge
                             else f'Best: {best_T:.0f}°C')
    axes[1, 0].set_xlabel('Temperature (°C)')
    axes[1, 0].set_ylabel('Biomass Conversion (%)')
    axes[1, 0].set_title(f'Bio-Crude Yield (Hold: {hold_time_s/60:.0f} min)')
    axes[1, 0].legend()
    axes[1, 0].grid(True, alpha=0.3)

    axes[1, 1].plot(temps, hhvs, 'm-', linewidth=2)
    axes[1, 1].set_xlabel('Temperature (°C)')
    axes[1, 1].set_ylabel('Higher Heating Value (MJ/kg)')
    axes[1, 1].set_title('Bio-Crude Energy Density (empirical)')
    axes[1, 1].grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(_REPORT_DIR / 'htl_thermodynamics_report.png', dpi=150)
    print(f"\n  📊 Report saved to: htl_thermodynamics_report.png")

    return best_T, conversions[best_idx], hhvs[best_idx]


if __name__ == '__main__':
    run_htl_simulation()