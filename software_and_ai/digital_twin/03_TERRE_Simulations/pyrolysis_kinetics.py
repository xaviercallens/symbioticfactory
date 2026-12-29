"""
Symbiotic Factory Digital Twin — Pyrolysis correlations
============================================================
Module: 03_TERRE_Simulations / pyrolysis_kinetics.py
License: GNU GPLv3

NOT CANTERA. Every function below is a hand-fitted algebraic correlation in
temperature: there is no reaction mechanism, no species conservation and no
equilibrium solver. The syngas "composition" is five independent curves
normalised to sum to one, which is not a mass balance.

Simulates the anaerobic pyrolysis of hydrochar from Module IV (FIRE).
Calculates:
  1. Syngas composition (CO, H2, CH4) as a function of pyrolysis temperature
  2. O:C atomic ratio of the resulting biochar (must be < 0.2 for millennial sequestration)
  3. Self-sustainability: does the syngas combustion energy meet the endothermic pyrolysis demand?

Usage:
    python pyrolysis_kinetics.py
"""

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



# =============================================================================
# 1. Syngas Composition Model
# =============================================================================
def syngas_composition(T_celsius):
    """
    Empirical model for syngas composition during slow biomass pyrolysis.
    Based on thermogravimetric analysis (TGA) data from literature.
    
    Returns dict of mass fractions: CO, H2, CH4, CO2, tar
    """
    # CO increases with temperature (Boudouard equilibrium)
    co_frac = 0.10 + 0.0004 * (T_celsius - 300)
    
    # H2 increases sharply above 500°C (water-gas shift)
    h2_frac = 0.02 + 0.0006 * max(0, T_celsius - 400)
    
    # CH4 peaks around 500°C then decreases (thermal cracking)
    ch4_frac = 0.08 * np.exp(-0.5 * ((T_celsius - 500) / 100)**2)
    
    # CO2 decreases with temperature
    co2_frac = 0.30 - 0.0003 * (T_celsius - 300)
    
    # Tar decreases with temperature (more complete cracking)
    tar_frac = max(0.01, 0.25 - 0.0005 * (T_celsius - 300))
    
    total = co_frac + h2_frac + ch4_frac + co2_frac + tar_frac
    
    return {
        'CO': co_frac / total,
        'H2': h2_frac / total,
        'CH4': ch4_frac / total,
        'CO2': co2_frac / total,
        'Tar': tar_frac / total
    }


# =============================================================================
# 2. O:C Ratio Model
# =============================================================================
#: Feedstock this unit is actually fed: hydrochar from the HTL of microalgae.
#: NOT wood, and not raw algae either. The distinction was absent from this
#: model, which returned the same curve whatever went in.
FEEDSTOCKS = ('LIGNOCELLULOSIC', 'ALGAL_RAW', 'ALGAL_HTL_HYDROCHAR')

#: Measured O:C and H:C atomic ratios for an ALGAL char, by pyrolysis
#: temperature. Ulva lactuca (Chlorophyta), slow pyrolysis at 30 C/min under
#: N2, dry-ash-free basis, oxygen by difference:
#:   Amrullah et al., Sustainability 14(6):3233 (2022),
#:   doi:10.3390/su14063233, Section 3.3.
#: Recomputed here from that paper's own wt% table and agreeing with its text
#: to within 0.01 in both ratios.
#: Ulva is a MACROalga, not Arthrospira, and it carries 7-10 wt% sulphur from
#: sulphated polysaccharides that a cyanobacterium does not have. It is the
#: nearest measured algal char we could source at this temperature, and it is
#: used as an ANCHOR, never as this feedstock's value.
#: Temperature the permanence question is asked at, matching the kiln's
#: design setpoint.
DESIGN_TEMP_C_FOR_PERMANENCE = 500.0

ALGAL_CHAR_MEASURED = {
    'feedstock': {'oc': 0.825, 'hc': 1.889},
    400.0: {'oc': 0.673, 'hc': 1.143},
    500.0: {'oc': 0.632, 'hc': 1.012},
    600.0: {'oc': 0.578, 'hc': 0.593},
}

#: What the curve below returns at 500 C. Kept so a test can pin the gap.
LIGNOCELLULOSIC_CURVE_AT_500C = 0.247

#: Permanence thresholds keyed on the molar H:Corg ratio. These were
#: introduced here attributed to the "IPCC 2019 Refinement", and that
#: attribution is NOT VERIFIED and is probably WRONG.
#:
#: What a follow-up search indicates, and what could not be checked:
#:   * The IPCC 2019 Refinement Vol 4 Ch 2 Appendix 4 appears to key its
#:     DEFAULT permanence factors on the pyrolysis highest treatment
#:     temperature (reported as roughly 0.65 for 350-450 C, 0.80 for
#:     450-600 C, 0.89 above 600 C), and to mention H/Corg and O/Corg only
#:     as options for higher-tier, country-specific methods.
#:   * The 0.4 and 0.7 H:Corg thresholds below appear to belong to the
#:     European Biochar Certificate and the EU Carbon Removal Certification
#:     Framework, not to the IPCC.
#: Neither point could be confirmed against the primary source: the IPCC's
#: own host returns HTTP 403 to automated fetches, and a government mirror
#: was not reachable from this environment either. So this module does NOT
#: substitute the temperature-band figures -- swapping one unverified set of
#: numbers for another would not be an improvement. It records the doubt and
#: refuses to return a permanence tier at all.
#:
#: The thresholds are kept under a neutral name so the shape of the claim
#: stays visible and a later reader can check it against whichever framework
#: turns out to own it.
PERMANENCE_HC_THRESHOLDS = {(0.0, 0.4): 0.8, (0.4, 0.7): 0.5}

#: Retained spelling of the above. The name asserted a source this module can
#: no longer stand behind; it is kept only so existing callers keep working.
IPCC_HC_TIERS = PERMANENCE_HC_THRESHOLDS

#: FALSE while the framework that owns those thresholds is unidentified.
PERMANENCE_SOURCE_IS_VERIFIED = False

#: The ratio every such framework specifies is H:C of the ORGANIC carbon,
#: Corg, with carbonates and other inorganic carbon excluded. This module's
#: `hc` figures are H against TOTAL carbon, because the source paper reports
#: ultimate analysis and no carbonate determination. The two are not the same
#: number, and the DIRECTION of the difference is known:
#:
#:     Corg <= Ctotal   =>   H:Corg >= H:C
#:
#: so a total-carbon ratio UNDERSTATES H:Corg and is therefore OPTIMISTIC
#: about permanence. For a macroalgal char this is not a rounding concern:
#: Ulva is a high-ash feedstock and inorganic carbon is exactly what ash
#: carries. How much is unmeasured here, so the size of the optimism is
#: unknown -- which is the point, and why ``organic_carbon_is_measured()``
#: returns False.
HC_IS_AGAINST_TOTAL_CARBON = True

#: Why no number is returned for this unit's own feedstock.
UNCHARACTERISED_FEEDSTOCK_REASON = (
    "This unit is fed HYDROCHAR from the hydrothermal liquefaction of "
    "microalgae. Subcritical water has already removed part of its oxygen "
    "before it reaches the kiln, so its O:C entering pyrolysis is below raw "
    "algae's and its char's O:C is not predicted by either the "
    "lignocellulosic curve or the raw-algal measurements. Nobody has measured "
    "it. The direction of the error is therefore NOT known -- only that the "
    "0.247 this model reported has no basis for this feedstock, and that the "
    "one measured algal char at this temperature is 2.6 times higher."
)


def oc_ratio(T_celsius, hold_time_hours=1.0, feedstock='LIGNOCELLULOSIC'):
    """O:C atomic ratio of biochar as a function of pyrolysis conditions.

    Stability bands (Spokas, 2010), which this function does NOT itself
    establish -- they classify a measured ratio, they do not predict one:
      - O:C < 0.2  -> > 1000 years stability (the design's GOAL)
      - O:C 0.2-0.6 -> 100-1000 years
      - O:C > 0.6  -> < 100 years

    THE CURVE IS FITTED TO NOTHING. ``0.55 * exp(-0.004 * (T - 300))`` has no
    source in this repository and none that we could find. Its shape and its
    0.55 intercept sit in the band reported for LIGNOCELLULOSIC biochar, and
    it took no feedstock argument at all, so it returned the same answer for
    wood, for algae and for the HTL hydrochar this kiln is actually fed.

    What that costs is not academic. The curve falls steeply with temperature
    and reaches the 0.2 gate at 553 C, which reads as "run the kiln hotter and
    the sequestration gate passes". The one measured algal char we could
    source falls far more slowly -- 0.673 at 400 C to 0.578 at 600 C -- and
    extrapolating THAT trend reaches 0.2 at about 1396 C, which is not a
    pyrolysis kiln. The two curves disagree about whether the gate is
    reachable by temperature at all.

    Args:
        T_celsius: pyrolysis temperature.
        hold_time_hours: time at temperature.
        feedstock: one of FEEDSTOCKS. 'LIGNOCELLULOSIC' returns the legacy
            curve, which is what it describes. 'ALGAL_RAW' interpolates the
            measured anchors. 'ALGAL_HTL_HYDROCHAR' -- this unit's actual
            feed -- raises, because it has never been measured.

    Raises:
        ValueError: for an unknown feedstock, or for this twin's own feed.
    """
    if feedstock not in FEEDSTOCKS:
        raise ValueError(
            f"unknown feedstock {feedstock!r}; expected one of {FEEDSTOCKS}")

    if feedstock == 'ALGAL_HTL_HYDROCHAR':
        raise ValueError(UNCHARACTERISED_FEEDSTOCK_REASON)

    if feedstock == 'ALGAL_RAW':
        return algal_oc_ratio(T_celsius)

    # Base O:C decreases exponentially with temperature.
    oc_base = 0.55 * np.exp(-0.004 * (T_celsius - 300))

    # Hold time further reduces O:C (logarithmic effect).
    time_factor = 1.0 - 0.05 * np.log(max(hold_time_hours, 0.1))

    return max(0.02, oc_base * time_factor)


def algal_oc_ratio(T_celsius):
    """O:C interpolated between the MEASURED algal anchors.

    Linear in temperature between 400 and 600 C, and refusing to extrapolate
    beyond them: the trend over that span is nearly flat, so extrapolating it
    is how you would manufacture a number for 800 C that nobody measured.

    Raises:
        ValueError: outside 400-600 C.
    """
    points = sorted(k for k in ALGAL_CHAR_MEASURED if isinstance(k, float))
    if not points[0] <= T_celsius <= points[-1]:
        raise ValueError(
            f"measured algal char covers {points[0]:.0f}-{points[-1]:.0f} C; "
            f"{T_celsius:.0f} C is outside it and this function will not "
            f"extrapolate a nearly-flat trend")
    for low, high in zip(points, points[1:]):
        if low <= T_celsius <= high:
            frac = (T_celsius - low) / (high - low)
            return (ALGAL_CHAR_MEASURED[low]['oc'] * (1.0 - frac)
                    + ALGAL_CHAR_MEASURED[high]['oc'] * frac)
    raise AssertionError("unreachable")


def algal_hc_ratio(T_celsius):
    """H:C interpolated between the measured anchors, for the IPCC tiers.

    The permanence tiers are defined on H:Corg, which is why this exists. Note
    what it says: 1.012 at 500 C, against the 0.4 that the 0.8 tier needs and
    the 0.7 that the 0.5 tier needs. On the measured algal numbers this char
    qualifies for NEITHER tier, which is a harsher verdict than the O:C gate's.
    """
    points = sorted(k for k in ALGAL_CHAR_MEASURED if isinstance(k, float))
    if not points[0] <= T_celsius <= points[-1]:
        raise ValueError(
            f"measured algal char covers {points[0]:.0f}-{points[-1]:.0f} C")
    for low, high in zip(points, points[1:]):
        if low <= T_celsius <= high:
            frac = (T_celsius - low) / (high - low)
            return (ALGAL_CHAR_MEASURED[low]['hc'] * (1.0 - frac)
                    + ALGAL_CHAR_MEASURED[high]['hc'] * frac)
    raise AssertionError("unreachable")


def ipcc_permanence_fraction(hc_ratio):
    """Permanence fraction for a molar H:C ratio -- or None, which is usual.

    Returns None in THREE distinct situations, and they are not the same:

      1. The ratio is above every threshold (> 0.7). The char qualifies for
         no band at all. This is the case for this feedstock: the measured
         algal char is at H:C 1.012 at 500 C.
      2. ``PERMANENCE_SOURCE_IS_VERIFIED`` is False, which it currently is.
         The framework these thresholds belong to has not been identified --
         see the note on PERMANENCE_HC_THRESHOLDS. A number returned on an
         unverified basis is worse than no number, because it would be
         carried into the carbon accounting as though it were sourced.
      3. The ratio is against total carbon rather than organic carbon, so it
         is the wrong ratio even where it falls inside a band.

    The name is kept for existing callers. It no longer claims the IPCC.
    """
    if not PERMANENCE_SOURCE_IS_VERIFIED:
        return None
    for (low, high), fraction in PERMANENCE_HC_THRESHOLDS.items():
        if low <= hc_ratio < high:
            return fraction
    return None


def permanence_fraction_is_claimable():
    """False: no permanence fraction can be defended for this char.

    Three independent reasons, any one of which is sufficient, and all three
    hold at once. Written as a function rather than a constant so the reasons
    are evaluated rather than asserted.
    """
    return bool(PERMANENCE_SOURCE_IS_VERIFIED
                and organic_carbon_is_measured()
                and ipcc_permanence_fraction(
                    algal_hc_ratio(DESIGN_TEMP_C_FOR_PERMANENCE)) is not None)


def organic_carbon_is_measured():
    """False. Nobody has separated organic from inorganic carbon here.

    The determination is a standard one -- acid treatment to drive off
    carbonates, then ultimate analysis on the residue -- and it has not been
    done for this char, nor reported by the source paper for its own.
    """
    return False


def hc_org_ratio(T_celsius):
    """H:Corg, which this module CANNOT compute, so it returns None.

    Deliberately not approximated by the total-carbon ratio. Returning
    ``algal_hc_ratio(T)`` here with a comment would be the same error this
    module was written to stop: a number of the right shape standing in for
    one nobody measured. The caller gets None and has to deal with it.
    """
    if not organic_carbon_is_measured():
        return None
    raise AssertionError(
        "unreachable while organic_carbon_is_measured() is False")


def is_measured_for_this_feedstock():
    """False. The kiln's own feed has never been characterised.

    Mirrors is_calibrated() in the WATER modules.
    """
    return False


# =============================================================================
# 3. Energy Balance: Self-Sustaining Check
# =============================================================================
def energy_balance(T_celsius, feedstock_mass_kg=10.0):
    """
    Checks whether the thermal energy released by combusting the syngas
    is sufficient to sustain the endothermic pyrolysis reaction.
    
    Returns (syngas_energy_MJ, pyrolysis_demand_MJ, is_self_sustaining)
    """
    # Volatile fraction decreases with temperature
    volatile_fraction = 0.70 - 0.0005 * (T_celsius - 300)
    volatile_mass = feedstock_mass_kg * volatile_fraction
    
    # Average HHV of pyrolysis syngas: ~8-12 MJ/kg 
    syngas = syngas_composition(T_celsius)
    # Weighted HHV (MJ/kg): CO=10.1, H2=120, CH4=55.5, CO2=0, Tar=20
    hhv_mix = (syngas['CO'] * 10.1 + syngas['H2'] * 120.0 + 
               syngas['CH4'] * 55.5 + syngas['Tar'] * 20.0)
    
    syngas_energy = volatile_mass * hhv_mix
    
    # Endothermic pyrolysis demand: ~1.5-2.5 MJ/kg biomass
    pyrolysis_demand = feedstock_mass_kg * (1.5 + 0.003 * (T_celsius - 300))
    
    return syngas_energy, pyrolysis_demand, syngas_energy > pyrolysis_demand


def _wrap(text, width=66):
    """Fold a paragraph for the console report."""
    words, line, out = text.split(), "", []
    for word in words:
        if len(line) + len(word) + 1 > width:
            out.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        out.append(line)
    return out


# =============================================================================
# 4. Simulation Runner
# =============================================================================
def run_pyrolysis_simulation():
    temps = np.linspace(350, 700, 200)
    hold_time = 1.0  # hours
    
    oc_ratios = [oc_ratio(t, hold_time) for t in temps]
    
    syngas_profiles = {
        'CO': [], 'H2': [], 'CH4': [], 'CO2': [], 'Tar': []
    }
    for t in temps:
        comp = syngas_composition(t)
        for key in syngas_profiles:
            syngas_profiles[key].append(comp[key] * 100)
    
    energies = [energy_balance(t) for t in temps]
    syngas_e = [e[0] for e in energies]
    pyro_d = [e[1] for e in energies]
    
    # Find minimum temperature for O:C < 0.2
    target_temps = [t for t, oc in zip(temps, oc_ratios) if oc < 0.2]
    min_temp_for_pac = target_temps[0] if target_temps else float('inf')
    
    print("=" * 70)
    print("  SYMBIOTIC FACTORY DIGITAL TWIN — Pyrolysis Kinetics (TERRE)")
    print("=" * 70)
    print(f"  Hold Time:                {hold_time:.1f} hours")
    print(f"  Feedstock of the curve:   LIGNOCELLULOSIC (fitted to nothing)")
    print(f"  Min Temp for O:C < 0.2:   {min_temp_for_pac:.0f} °C  "
          f"<- on that curve only")
    print(f"  O:C at 500°C:             {oc_ratio(500, hold_time):.3f}")
    print(f"  O:C at 600°C:             {oc_ratio(600, hold_time):.3f}")
    print("-" * 70)
    print("  MEASURED algal char, for comparison (Ulva lactuca, 30 C/min, N2,")
    print("  dry-ash-free; Amrullah et al., Sustainability 14(6):3233, 2022):")
    for temp in (400.0, 500.0, 600.0):
        measured = ALGAL_CHAR_MEASURED[temp]
        tier = ipcc_permanence_fraction(measured['hc'])
        print(f"    {temp:.0f} °C   O:C {measured['oc']:.3f}   "
              f"H:C {measured['hc']:.3f}   IPCC permanence tier: "
              f"{'none' if tier is None else f'{tier:.1f}'}")
    ratio = ALGAL_CHAR_MEASURED[500.0]['oc'] / oc_ratio(500, hold_time)
    print(f"  At 500 °C the measured algal char is {ratio:.1f}x the curve.")
    print("  The measured trend is nearly flat (0.673 -> 0.578 over 400-600),")
    slope = ((ALGAL_CHAR_MEASURED[600.0]['oc']
              - ALGAL_CHAR_MEASURED[400.0]['oc']) / 200.0)
    reach = 600.0 + (0.2 - ALGAL_CHAR_MEASURED[600.0]['oc']) / slope
    print(f"  so extrapolating IT reaches the 0.2 gate at ~{reach:.0f} °C, "
          f"not 553.")
    print("-" * 70)
    print("  THIS KILN'S OWN FEEDSTOCK: NOT MEASURED")
    for line in _wrap(UNCHARACTERISED_FEEDSTOCK_REASON):
        print(f"  {line}")
    ss_500 = energy_balance(500)
    print(f"  Self-sustaining at 500°C:  {'✅ YES' if ss_500[2] else '❌ NO'}")
    print(f"    Syngas Energy:           {ss_500[0]:.1f} MJ")
    print(f"    Pyrolysis Demand:        {ss_500[1]:.1f} MJ")
    print("=" * 70)
    
    # Generate plots
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle('Symbiotic Factory — Anaerobic Pyrolysis Simulation (TERRE)', 
                 fontsize=14, fontweight='bold')
    
    # Plot 1: O:C Ratio
    # The curve and the MEASURED algal anchors, together. Plotting the curve
    # alone is what made this panel read as "run the kiln at 554 C and the
    # sequestration threshold is cleared" -- a claim that belongs to
    # lignocellulosic biochar, not to the hydrochar this kiln is fed.
    axes[0, 0].plot(temps, oc_ratios, 'k-', linewidth=2,
                    label='Fitted curve — LIGNOCELLULOSIC')
    measured_T = sorted(t for t in ALGAL_CHAR_MEASURED if isinstance(t, float))
    axes[0, 0].plot(measured_T,
                    [ALGAL_CHAR_MEASURED[t]['oc'] for t in measured_T],
                    'o-', color='tab:orange', linewidth=2, markersize=7,
                    label='MEASURED algal char (Amrullah 2022)')
    axes[0, 0].axhline(y=0.2, color='r', linestyle='--', alpha=0.7,
                        label='O:C = 0.2 (gate threshold)')
    axes[0, 0].axvline(x=min_temp_for_pac, color='g', linestyle=':', alpha=0.7,
                        label=f'Curve reaches it at {min_temp_for_pac:.0f}°C')
    axes[0, 0].annotate(
        'Measured trend reaches 0.2\nonly near 1400 °C — off this axis',
        xy=(measured_T[-1], ALGAL_CHAR_MEASURED[measured_T[-1]]['oc']),
        xytext=(0.44, 0.60), textcoords='axes fraction', fontsize=8,
        color='tab:orange',
        arrowprops=dict(arrowstyle='->', color='tab:orange', alpha=0.7))
    axes[0, 0].set_xlabel('Pyrolysis Temperature (°C)')
    axes[0, 0].set_ylabel('O:C Atomic Ratio')
    axes[0, 0].set_title('Biochar Recalcitrance — curve vs. measurement')
    axes[0, 0].legend(fontsize=8)
    axes[0, 0].grid(True, alpha=0.3)
    
    # Plot 2: Syngas Composition
    for key, vals in syngas_profiles.items():
        axes[0, 1].plot(temps, vals, linewidth=2, label=key)
    axes[0, 1].set_xlabel('Pyrolysis Temperature (°C)')
    axes[0, 1].set_ylabel('Gas-Phase Fraction (%)')
    axes[0, 1].set_title('Syngas Composition')
    axes[0, 1].legend()
    axes[0, 1].grid(True, alpha=0.3)
    
    # Plot 3: Energy Balance
    axes[1, 0].plot(temps, syngas_e, 'g-', linewidth=2, label='Syngas Energy (Output)')
    axes[1, 0].plot(temps, pyro_d, 'r--', linewidth=2, label='Pyrolysis Demand (Input)')
    axes[1, 0].fill_between(temps, pyro_d, syngas_e,
                             where=[s > p for s, p in zip(syngas_e, pyro_d)],
                             alpha=0.2, color='green', label='Self-Sustaining Zone')
    axes[1, 0].set_xlabel('Pyrolysis Temperature (°C)')
    axes[1, 0].set_ylabel('Energy (MJ per 10 kg feedstock)')
    axes[1, 0].set_title('Thermal Self-Sustainability')
    axes[1, 0].legend()
    axes[1, 0].grid(True, alpha=0.3)
    
    # Plot 4: Biochar Yield
    char_yields = [max(0.20, 0.60 - 0.00075 * t) * 100 for t in temps]
    axes[1, 1].plot(temps, char_yields, 'brown', linewidth=2)
    axes[1, 1].set_xlabel('Pyrolysis Temperature (°C)')
    axes[1, 1].set_ylabel('Biochar Yield (%)')
    axes[1, 1].set_title('Solid Carbon Recovery')
    axes[1, 1].grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(_REPORT_DIR / 'pyrolysis_kinetics_report.png', dpi=150)
    print(f"\n  📊 Report saved to: pyrolysis_kinetics_report.png")
    
    return min_temp_for_pac


if __name__ == '__main__':
    run_pyrolysis_simulation()