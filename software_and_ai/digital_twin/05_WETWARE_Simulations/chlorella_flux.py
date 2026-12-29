"""
Symbiotic Factory — Chlorella vulgaris productivity correlation
=================================================================
Module: 05_WETWARE_Simulations / chlorella_flux.py
License: MIT

A hand-fitted algebraic model of Chlorella productivity against light/dark
cycling frequency and dissolved CO2.

TO BE REVIEWED OR IMPROVED -- FITTED TO NOTHING
-----------------------------------------------
"Hand-fitted" is literal: no parameter in this module was regressed against
data, and several are centred on the setpoints the module appears to
validate. It now returns 0.70 g/L/day at the design point, inside the
measured 0.5-2.0 band -- it returned ~42 g/L/day until the mu_max correction,
which is twenty times the optimistic end of the literature. Being inside the
band is not evidence: the model has no light-transfer term at all, so it
cannot know whether photons reach the culture's interior, and the flashing-
light enhancement it applies has no measured support left.

What would settle it, in order of what it would buy:
  1. A validated light-transfer model (issue #22). Without one, productivity
     is an assertion whatever number it carries.
  2. A growth curve measured on THIS strain under THIS lighting -- the same
     measurement OpenCycloInitiative needs, which would also decide whether
     mu_max is 0.4 /d here or 1.44 /d there (issue #27).
Until then read every figure from this module as an ORDER OF MAGNITUDE.

THIS IS NOT A FLUX BALANCE ANALYSIS AND DOES NOT USE COBRAPY. There is no
stoichiometric matrix, no linear program and no genome-scale model here: just
a saturating sigmoid in frequency multiplied by Monod kinetics in CO2.

GROWTH RATE IS NOW BOUNDED
--------------------------
`monod_kinetics()` used mu_max = 0.35 /hr = 8.4 /d, which is a doubling time
of 1.98 h, and `predict_biomass_yield()` then multiplied it by a flashing-
light enhancement of up to 3x, reaching 25.2 /d -- a 40-minute doubling. No
microalga does that. Measured maxima for Chlorella vulgaris in batch
photobioreactors:

  * 0.344 /d  bubble-column PBR, by cell count (IOP Conf. Ser. Earth
              Environ. Sci. 963:012015, 2022) -- the best-documented direct
              measurement found;
  * 0.84 /d   under Box-Behnken-optimised conditions, 25 C, N:P 3.4:1,
              continuous light (Can. J. Chem. Eng. 96:1903, 2018);
  * 0.0507 /h falling to 0.0251 /h as initial biomass rises, cylindrical PBR
              (Bioengineering 13(7):804, 2026);
  * 2.31 /d   under low light and 10% dilution in CONTINUOUS culture, which
              is not comparable to a batch mu_max.

For the filamentous cyanobacterium the sister project models (Arthrospira
platensis in Zarrouk-based media) the documented maxima are lower still:
0.368 /d in a 2,500 L outdoor reactor, 0.276 /d in half-strength Zarrouk and
0.22 /d for the LEB 18 isolate -- 45 to 76 h doubling. Laboratory optima
under saturating light at 35 C are quoted at 10-24 h doubling and are a
CEILING, not an operating value.

MU_MAX_PER_DAY is therefore 0.4 /d by default, inside the measured Chlorella
band and a parameter rather than a constant. A temperature term scales it,
and `assert_growth_is_physical()` raises for any growth rate implying a
doubling faster than DOUBLING_TIME_FLOOR_HOURS (10 h).

Two further consequences, which the documentation used to hide:
  * the quantum-yield curve increases monotonically with frequency and is then
    clipped at a ceiling, so this model has NO interior optimum. Its "best"
    frequency is always the top of whatever range is swept, and the published
    claim that 25 Hz is "optimal" does not follow from it;
  * the absolute productivity it reports (~42 g/L/day) is one to two orders of
    magnitude above measured Chlorella values (typically 0.5-2 g/L/day), so
    treat it as a relative trend at best.

Usage: python chlorella_flux.py
"""

import math

import numpy as np

#: Default maximum specific growth rate, 1/day. Inside the measured Chlorella
#: vulgaris batch band (0.344-0.84 /d; see the module docstring) and at the
#: conservative end of it, because this twin is not calibrated.
MU_MAX_PER_DAY = 0.4

#: Cardinal temperatures for Chlorella vulgaris, degrees C.
T_MIN_C = 5.0
T_OPT_C = 30.0
T_MAX_C = 40.0

#: The fastest doubling this model is allowed to imply, in hours. Laboratory
#: optima for Chlorella under saturating light are quoted at 10-24 h and are
#: a ceiling; anything faster is a modelling error, not a good result.
DOUBLING_TIME_FLOOR_HOURS = 10.0

#: Measured volumetric productivity band for Chlorella in a photobioreactor,
#: g/L/day. Used to report whether this model's output is even plausible.
MEASURED_PRODUCTIVITY_MIN_G_L_DAY = 0.5
MEASURED_PRODUCTIVITY_MAX_G_L_DAY = 2.0


def doubling_time_hours(mu_per_hour):
    """Doubling time implied by a specific growth rate, in hours.

    Returns infinity for a non-positive growth rate: no growth is slow, not
    an error.
    """
    if mu_per_hour <= 0.0:
        return float('inf')
    return math.log(2.0) / mu_per_hour


def assert_growth_is_physical(mu_per_hour):
    """Raise if `mu_per_hour` implies a doubling faster than the floor.

    This is a guard, not a clamp: a growth rate above the ceiling means a
    parameter is wrong, and silently clipping it would hide that.
    """
    doubling = doubling_time_hours(mu_per_hour)
    if doubling < DOUBLING_TIME_FLOOR_HOURS:
        raise ValueError(
            f"specific growth rate {mu_per_hour:.4f} /hr "
            f"({mu_per_hour * 24:.2f} /d) implies a doubling time of "
            f"{doubling:.2f} h, faster than the {DOUBLING_TIME_FLOOR_HOURS} h "
            "floor. Measured Chlorella maxima are 0.344-0.84 /d (33-48 h) and "
            "laboratory optima under saturating light are 10-24 h. Check "
            "mu_max_per_day and the flashing-light enhancement.")
    return mu_per_hour


class ChlorellaPhotosynthesisModel:
    """
    Simplified stoichiometric model of Chlorella vulgaris photosynthesis.

    Core reaction (Redfield):
      106 CO2 + 16 NO3- + HPO4^2- + 122 H2O + 18 H+
        → C106H263O110N16P + 138 O2

    The flashing-light effect increases the quantum yield by preventing
    photoinhibition of the Plastoquinone (PQ) pool.
    """

    MW_CO2 = 44.01
    MW_BIOMASS = 2422.0  # Approximate MW of Redfield formula unit

    def __init__(self, led_frequency_hz=25.0, co2_concentration_mM=2.0,
                 mu_max_per_day=None, temperature_C=25.0):
        self.led_freq = led_frequency_hz
        self.co2_conc = co2_concentration_mM
        #: Maximum specific growth rate, 1/day, BEFORE the temperature term.
        #: Default MU_MAX_PER_DAY; see the module docstring for the measured
        #: values it sits inside.
        self.mu_max_per_day = (MU_MAX_PER_DAY if mu_max_per_day is None
                               else float(mu_max_per_day))
        if self.mu_max_per_day <= 0.0:
            raise ValueError("mu_max_per_day must be positive, got "
                             f"{self.mu_max_per_day}")
        self.temperature_C = float(temperature_C)

    def temperature_factor(self):
        """Cardinal-temperature multiplier on mu_max, in [0, 1].

        Chlorella vulgaris grows between about 5 and 40 C with an optimum
        near 30 C. This is the CTMI form (Rosso et al., 1993), which is zero
        outside [T_min, T_max] and 1 at T_opt, so it cannot return a factor
        above 1 and cannot be used to exceed the measured maximum.
        """
        t, t_min, t_opt, t_max = (self.temperature_C, T_MIN_C, T_OPT_C,
                                  T_MAX_C)
        if t <= t_min or t >= t_max:
            return 0.0
        numerator = (t - t_max) * (t - t_min) ** 2
        denominator = ((t_opt - t_min)
                       * ((t_opt - t_min) * (t - t_opt)
                          - (t_opt - t_max) * (t_opt + t_min - 2.0 * t)))
        if denominator == 0.0:
            return 0.0
        return float(min(1.0, max(0.0, numerator / denominator)))

    def mu_max_per_hour(self):
        """Temperature-corrected ceiling on the specific growth rate, 1/hr."""
        return self.mu_max_per_day * self.temperature_factor() / 24.0

    def quantum_yield(self):
        """
        Models the quantum yield of photosynthesis as a function of L/D
        cycling frequency. The PQ pool turnover rate is ~10-50 Hz.

        Below 5 Hz: cells spend too long in saturating light → photoinhibition
        Above 50 Hz: diminishing returns (PQ fully recovered each cycle)
        """
        # Sigmoid centered around the PQ turnover sweet spot
        pq_turnover = 25.0  # Hz, midpoint
        qy = 0.08 / (1 + np.exp(-0.15 * (self.led_freq - pq_turnover / 2)))
        return min(qy, 0.08)  # Max theoretical QY for C3 photosynthesis

    def monod_kinetics(self):
        """
        Monod-type CO2 limitation on growth rate.
        mu = mu_max * [CO2] / (Ks + [CO2])

        Ks for Chlorella ≈ 0.2 mM (with CCM active)
        """
        # WAS `mu_max = 0.35` 1/hr -- a 1.98 h doubling, an order of magnitude
        # above every measured Chlorella value. It now comes from
        # mu_max_per_hour(), which is MU_MAX_PER_DAY scaled by the cardinal
        # temperature term and cannot exceed the measured maximum.
        mu_max = self.mu_max_per_hour()
        ks = 0.2  # mM, Chlorella with the CCM active
        return mu_max * self.co2_conc / (ks + self.co2_conc)

    def predict_biomass_yield(self, reactor_volume_L=100.0, cell_density_g_L=2.0):
        """
        Predicts daily biomass productivity (g/L/day).
        """
        qy = self.quantum_yield()
        mu = self.monod_kinetics()

        # Effective growth rate includes flashing-light enhancement.
        # The enhancement used to multiply an already-unbounded mu by up to
        # 3x, reaching a 40-minute doubling. It is now CLIPPED at the
        # temperature-corrected maximum: the flashing-light effect improves
        # photon use under light limitation, it does not raise the ceiling on
        # how fast the cell can divide.
        flash_enhancement = 1.0 + 2.0 * qy / 0.08  # Up to 3x boost
        effective_mu = min(mu * flash_enhancement, self.mu_max_per_hour())
        # bool(), not numpy.bool_: the quantum yield comes back from numpy
        # and this flag is read by callers that check `is True`.
        self.enhancement_was_clipped = bool(
            mu * flash_enhancement > self.mu_max_per_hour())
        assert_growth_is_physical(effective_mu)

        # Volumetric productivity
        productivity = effective_mu * cell_density_g_L * 24  # g/L/day
        total_daily = productivity * reactor_volume_L / 1000  # kg/day

        # CO2 consumption, DERIVED and not asserted: dry algal biomass is
        # ~50.5% carbon, so 0.505 x 44.01/12.011 = 1.8504 kg CO2 per kg of dry
        # biomass. This read a hardcoded 1.83 until 2026-12-29 -- the same
        # derivation rounded down. idaes_master_flowsheet.py and
        # factory_mdo_model.py already computed it; this module now agrees
        # with them instead of asserting a rounded copy.
        co2_consumed = total_daily * (0.505 * 44.01 / 12.011)

        # O2 production (stoichiometric: ~1.37 kg O2 per kg biomass)
        o2_produced = total_daily * 1.37

        return {
            'quantum_yield': qy,
            'growth_rate_per_hr': effective_mu,
            'productivity_g_L_day': productivity,
            'total_biomass_kg_day': total_daily,
            'co2_consumed_kg_day': co2_consumed,
            'o2_produced_kg_day': o2_produced,
            'flash_enhancement_factor': flash_enhancement,
            'mu_max_per_hour': self.mu_max_per_hour(),
            'temperature_factor': self.temperature_factor(),
            'doubling_time_hours': doubling_time_hours(effective_mu),
            'enhancement_was_clipped': self.enhancement_was_clipped,
        }


def run_simulation():
    print("=" * 70)
    print("  DIGITAL TWIN — Chlorella productivity (correlation, NOT an FBA)")
    print("=" * 70)

    # Sweep LED frequency
    freqs = np.linspace(1, 100, 100)
    productivities = []
    for f in freqs:
        model = ChlorellaPhotosynthesisModel(led_frequency_hz=f, co2_concentration_mM=2.0)
        result = model.predict_biomass_yield()
        productivities.append(result['productivity_g_L_day'])

    best_idx = int(np.argmax(productivities))
    optimal_freq = freqs[best_idx]
    max_prod = max(productivities)
    at_sweep_edge = best_idx >= len(freqs) - 2
    # Once mu is bounded by the measured maximum, the flashing-light
    # enhancement saturates against that ceiling at EVERY frequency in the
    # sweep, so productivity is flat and the sweep has no optimum at all --
    # not at 25 Hz, not anywhere.
    spread = max_prod - min(productivities)
    frequency_is_inert = spread < 1e-9 * max(max_prod, 1e-12)

    # Report at ESP32 default (25 Hz) and at the best point in the sweep
    label = (f"Top of sweep ({optimal_freq:.0f} Hz)" if at_sweep_edge
             else f"Optimal ({optimal_freq:.0f} Hz)")
    for freq_label, freq_val in [("ESP32 Default (25 Hz)", 25.0), (label, optimal_freq)]:
        model = ChlorellaPhotosynthesisModel(led_frequency_hz=freq_val)
        r = model.predict_biomass_yield()
        print(f"\n  --- {freq_label} ---")
        print(f"  Quantum Yield:          {r['quantum_yield']:.4f} mol/mol")
        print(f"  Flash Enhancement:      {r['flash_enhancement_factor']:.2f}x")
        print(f"  Growth Rate:            {r['growth_rate_per_hr']:.3f} /hr")
        print(f"  Productivity:           {r['productivity_g_L_day']:.2f} g/L/day")
        print(f"  Daily Biomass (100L):   {r['total_biomass_kg_day']:.3f} kg/day")
        print(f"  CO₂ Consumed:           {r['co2_consumed_kg_day']:.3f} kg/day")
        print(f"  O₂ Produced:            {r['o2_produced_kg_day']:.3f} kg/day")

    print(f"\n  Peak in sweep:          {max_prod:.2f} g/L/day at {optimal_freq:.0f} Hz")
    if frequency_is_inert:
        print("  ⚠️  PRODUCTIVITY IS FLAT ACROSS THE WHOLE SWEEP.")
        print("      With mu bounded by the measured maximum, the flashing-"
              "light")
        print("      enhancement saturates against that ceiling at every "
              "frequency from")
        print("      1 to 100 Hz, so this model now says the LED frequency "
              "changes")
        print("      NOTHING. The reported peak is the first point of a flat "
              "curve.")
        print("      The 25 Hz setpoint has no support here whatsoever — "
              "neither as an")
        print("      optimum nor as a trend. Settling it needs the "
              "measurement in")
        print("      VALIDATION_DATASET.md, not this correlation.")
    elif at_sweep_edge:
        print("  ⚠️  THIS IS THE TOP OF THE SWEPT RANGE, NOT AN OPTIMUM.")
        print("      quantum_yield() rises monotonically with frequency and is")
        print("      then clipped at 0.08, so no interior maximum exists. The")
        print("      25 Hz setpoint cannot be justified from this model; the")
        print("      91%-of-maximum figure is just a ratio of two points on a")
        print("      saturating curve.")
    # This warning used to read "1-2 orders of magnitude above measured
    # Chlorella values", which was true of the 42 g/L/day the unbounded mu
    # produced. With mu bounded it is no longer true, so it is computed
    # rather than asserted: a stale warning is its own kind of dishonesty.
    if max_prod > MEASURED_PRODUCTIVITY_MAX_G_L_DAY:
        over = max_prod / MEASURED_PRODUCTIVITY_MAX_G_L_DAY
        print(f"  ❌ Absolute productivity is {over:.0f}x above the top of "
              f"the measured")
        print(f"      Chlorella band ({MEASURED_PRODUCTIVITY_MIN_G_L_DAY}-"
              f"{MEASURED_PRODUCTIVITY_MAX_G_L_DAY} g/L/day); this model is "
              f"not calibrated.")
    else:
        print(f"  ✓ Absolute productivity {max_prod:.2f} g/L/day is now "
              f"inside the measured")
        print(f"      Chlorella band ({MEASURED_PRODUCTIVITY_MIN_G_L_DAY}-"
              f"{MEASURED_PRODUCTIVITY_MAX_G_L_DAY} g/L/day) — it was "
              f"~42 g/L/day while mu was")
        print("      unbounded. In band is NOT calibrated: the shape of this "
              "curve is")
        print("      still fitted to nothing. See VALIDATION_DATASET.md.")
    print("=" * 70)
    return optimal_freq


if __name__ == '__main__':
    run_simulation()
