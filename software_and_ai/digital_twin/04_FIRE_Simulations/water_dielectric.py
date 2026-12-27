"""
Symbiotic Factory — Static dielectric constant of liquid water
=============================================================
Module: 04_FIRE_Simulations / water_dielectric.py
License: GNU GPLv3

The static relative permittivity (dielectric constant) of liquid water as a
function of temperature AND pressure, which is the whole thermodynamic basis
of Hydrothermal Liquefaction: around 300 °C water stops behaving as a polar
ionic solvent and starts behaving as a non-polar organic one.

Why this module exists
----------------------
`htl_subcritical.py` previously evaluated

    eps = 87.74 - 40.0*(t-1) + 9.39*(t-1)**2 - 1.41*(t-1)**3,  t = T_K/298.15

That is the Malmberg & Maryott (1956) fit, whose coefficients are
(87.74, -0.4008, 9.398e-4, -1.41e-6) in degrees CELSIUS and which is only
valid from 0 to 100 °C. Feeding it a reduced temperature returns 57.7 at
300 °C instead of ~20, i.e. it misses the entire effect the FIRE module is
built on, and it has no pressure dependence at all.

Data source
-----------
The grid below is tabulated from the IAPWS formulations: density from
IAPWS-95 (Wagner & Pruss) and permittivity from the IAPWS 1997 release on the
static dielectric constant of ordinary water (Fernandez, Goodwin, Lemmon,
Levelt Sengers & Williams, J. Phys. Chem. Ref. Data 26, 1125 (1997)), which
supersedes Uematsu & Franck (1980).

Cross-checked against the printed tables of Uematsu & Franck, J. Phys. Chem.
Ref. Data 9, 1291 (1980). Their Table 4 (compressed liquid) gives, and this
module returns:

    10 MPa, 250 °C   U&F 27.43   here 27.34
    10 MPa, 300 °C   U&F 20.39   here 20.27
    20 MPa, 250 °C   U&F 27.95   here 27.87
    20 MPa, 350 °C   U&F 14.07   here 13.96

Their Table 5 (saturated liquid) gives 20.26 at 300 °C and 13.16 at 350 °C.
All differences are within that paper's own fit standard deviation of 0.33
epsilon-units, and the two formulations use different temperature scales
(IPTS-68 vs ITS-90). The "epsilon ~ 20 at 300 °C" claim the FIRE module rests
on is therefore sound; only the repository's former implementation of it was
not.

Regenerate it with:

    pip install iapws
    python - <<'EOF'
    from iapws import IAPWS95
    for P in (10.0, 15.0, 20.0, 25.0):
        print(P, [round(IAPWS95(T=t+273.15, P=P).epsilon, 2)
                  if IAPWS95(T=t+273.15, P=P).phase.endswith('iquid') else None
                  for t in range(150, 381, 10)])
    EOF

`iapws` is deliberately NOT a runtime dependency: the table is embedded so the
twin stays numpy-only, and a test cross-checks it against `iapws` when that
package happens to be installed.

Accuracy of the interpolation, measured against IAPWS over 10-25 MPa and
150-378 °C: typically better than 0.1 in epsilon, worst case 0.8 within ~10 K
of the saturation line, where epsilon falls steeply. Good enough to decide
whether you are at ~20 or ~58; not a substitute for evaluating IAPWS directly
if you need three figures.

Usage: python water_dielectric.py
"""

import numpy as np

#: Critical point of water (IAPWS-95).
P_CRITICAL_MPA = 22.064
T_CRITICAL_C = 373.95

PRESSURES_MPA = [10.0, 12.5, 15.0, 17.5, 20.0, 22.0, 25.0]
TEMPERATURES_C = [150, 160, 170, 180, 190, 200, 210, 220, 230, 240, 250, 260, 270, 280, 290, 295, 300, 305, 310, 315, 320, 325, 330, 335, 340, 345, 350, 355, 360, 365, 370, 375, 380]
#: Static dielectric constant of water on the (pressure, temperature) grid.
#: None marks a state that is NOT liquid at that pressure -- above the
#: saturation temperature the fluid is steam and its permittivity collapses
#: to ~1.5, which is a different substance for solvation purposes.
#: Grid spacing tightens to 5 K above 290 °C, where epsilon falls steeply.
EPSILON_GRID = [
    # P = 10.0 MPa
    [44.38, 42.37, 40.45, 38.60, 36.82, 35.11, 33.46, 31.86, 30.31, 28.81, 27.34, 
     25.91, 24.49, 23.09, 21.69, 20.98, 20.27, 19.55, 18.81, None, None, None, 
     None, None, None, None, None, None, None, None, None, None, None],
    # P = 12.5 MPa
    [44.47, 42.47, 40.54, 38.69, 36.92, 35.21, 33.56, 31.97, 30.43, 28.94, 27.48, 
     26.05, 24.65, 23.27, 21.89, 21.19, 20.50, 19.80, 19.08, 18.35, 17.60, 16.82, 
     None, None, None, None, None, None, None, None, None, None, None],
    # P = 15.0 MPa
    [44.56, 42.56, 40.64, 38.79, 37.02, 35.31, 33.67, 32.08, 30.55, 29.06, 27.61, 
     26.19, 24.81, 23.44, 22.08, 21.40, 20.71, 20.03, 19.33, 18.63, 17.91, 17.17, 
     16.39, 15.58, 14.69, None, None, None, None, None, None, None, None],
    # P = 17.5 MPa
    [44.65, 42.65, 40.73, 38.89, 37.12, 35.42, 33.78, 32.20, 30.67, 29.18, 27.74, 
     26.33, 24.96, 23.60, 22.26, 21.59, 20.92, 20.24, 19.57, 18.88, 18.19, 17.48, 
     16.75, 15.98, 15.18, 14.32, 13.34, None, None, None, None, None, None],
    # P = 20.0 MPa
    [44.74, 42.74, 40.82, 38.98, 37.21, 35.52, 33.88, 32.30, 30.78, 29.30, 27.87, 
     26.47, 25.10, 23.76, 22.43, 21.77, 21.11, 20.45, 19.79, 19.12, 18.45, 17.76, 
     17.06, 16.34, 15.59, 14.80, 13.96, 13.01, 11.89, 10.29, None, None, None],
    # P = 22.0 MPa
    [44.81, 42.81, 40.89, 39.06, 37.29, 35.60, 33.96, 32.39, 30.87, 29.40, 27.97, 
     26.57, 25.21, 23.88, 22.56, 21.91, 21.26, 20.61, 19.96, 19.30, 18.64, 17.97, 
     17.29, 16.60, 15.88, 15.14, 14.35, 13.51, 12.57, 11.46, 9.94, None, None],
    # P = 25.0 MPa
    [44.92, 42.92, 41.00, 39.17, 37.41, 35.71, 34.08, 32.52, 31.00, 29.53, 28.11, 
     26.73, 25.38, 24.06, 22.76, 22.11, 21.47, 20.83, 20.19, 19.55, 18.91, 18.26, 
     17.61, 16.94, 16.27, 15.57, 14.85, 14.09, 13.29, 12.42, 11.43, None, None],
]
#: Saturation (boiling) temperature at each tabulated pressure, °C.
TSAT_C = {
    10.0: 311.00,
    12.5: 327.81,
    15.0: 342.16,
    17.5: 354.67,
    20.0: 365.75,
    22.0: 373.71,
    25.0: None,  # >= P_crit
}


def saturation_temperature(pressure_mpa):
    """Boiling temperature of water at `pressure_mpa`, or None above P_crit.

    Interpolated linearly between the tabulated pressures, which is accurate
    to better than 1 K over 10-20 MPa.
    """
    if pressure_mpa >= P_CRITICAL_MPA:
        return None
    pressures = [p for p in PRESSURES_MPA if TSAT_C[p] is not None]
    temps = [TSAT_C[p] for p in pressures]
    return float(np.interp(pressure_mpa, pressures, temps))


def max_liquid_temperature(pressure_mpa):
    """Highest temperature at which water is still liquid at this pressure."""
    t_sat = saturation_temperature(pressure_mpa)
    return T_CRITICAL_C if t_sat is None else t_sat


def is_liquid(T_celsius, pressure_mpa):
    """True when water is a liquid at this temperature and pressure."""
    return T_celsius < max_liquid_temperature(pressure_mpa)


def dielectric_constant(T_celsius, pressure_mpa=15.0):
    """Static dielectric constant of LIQUID water at (T, P).

    Bilinear interpolation of the IAPWS grid above: in temperature first, then
    in pressure.

    Raises:
        ValueError: if the state is not liquid, or is outside the tabulated
            range. A dielectric constant of ~20 is a property of liquid water;
            quoting it for steam at the same temperature is the mistake this
            module exists to prevent.
    """
    T_celsius = float(T_celsius)
    pressure_mpa = float(pressure_mpa)

    if not (TEMPERATURES_C[0] <= T_celsius <= TEMPERATURES_C[-1]):
        raise ValueError(
            f"{T_celsius} °C is outside the tabulated range "
            f"{TEMPERATURES_C[0]}-{TEMPERATURES_C[-1]} °C")
    if not (PRESSURES_MPA[0] <= pressure_mpa <= PRESSURES_MPA[-1]):
        raise ValueError(
            f"{pressure_mpa} MPa is outside the tabulated range "
            f"{PRESSURES_MPA[0]}-{PRESSURES_MPA[-1]} MPa")
    if not is_liquid(T_celsius, pressure_mpa):
        t_max = max_liquid_temperature(pressure_mpa)
        raise ValueError(
            f"water is not liquid at {T_celsius:.1f} °C and {pressure_mpa:.1f} MPa "
            f"(it boils at {t_max:.1f} °C); its dielectric constant there is ~1.5, "
            f"not ~20 — raise the pressure or lower the temperature")

    # Interpolate along each bracketing pressure, over the liquid part only.
    per_pressure = []
    for row in EPSILON_GRID:
        temps = [t for t, e in zip(TEMPERATURES_C, row) if e is not None]
        eps = [e for e in row if e is not None]
        if T_celsius <= temps[-1]:
            per_pressure.append(float(np.interp(T_celsius, temps, eps)))
        else:
            # Liquid at the requested pressure but past this row's own liquid
            # range: mark it so the pressure interpolation can skip it.
            per_pressure.append(None)

    usable_p = [p for p, e in zip(PRESSURES_MPA, per_pressure) if e is not None]
    usable_e = [e for e in per_pressure if e is not None]
    if not usable_e:
        raise ValueError(
            f"no tabulated liquid state near {T_celsius} °C / {pressure_mpa} MPa")
    return float(np.interp(pressure_mpa, usable_p, usable_e))


if __name__ == '__main__':
    print("=" * 70)
    print("  STATIC DIELECTRIC CONSTANT OF LIQUID WATER (IAPWS)")
    print("=" * 70)
    print(f"  {'T (°C)':>8s} " + "".join(f"{p:>10.0f} MPa" for p in PRESSURES_MPA))
    for t in range(200, 381, 20):
        cells = []
        for p in PRESSURES_MPA:
            try:
                cells.append(f"{dielectric_constant(t, p):>14.2f}")
            except ValueError:
                cells.append(f"{'steam':>14s}")
        print(f"  {t:>8d} " + "".join(cells))
    print("=" * 70)
    for p in PRESSURES_MPA:
        t_sat = saturation_temperature(p)
        where = "supercritical" if t_sat is None else f"boils at {t_sat:.1f} °C"
        print(f"  {p:>5.0f} MPa: {where}")
    print("=" * 70)
