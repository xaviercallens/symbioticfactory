"""
Symbiotic Factory — CO2 volumetric mass transfer coefficient (kLa)
==================================================================
Module: 02_WATER_Simulations / kla_correlation.py
License: GNU GPLv3

kLa as a function of superficial gas velocity, with a plateau, a cap, and a
unit guard.

WHAT WAS WRONG
--------------
The twin carried kLa as a single asserted constant, `0.05`, declared in
`1/s`:

    idaes_master_flowsheet.py:  self.kla = 0.05  # 1/s
    factory_mdo_model.py:       add_input('kla', val=0.05, units='1/s')

0.05 /s is **180 /h**. That is above every value measured in a
photobioreactor, above the plateau that bubble coalescence imposes, and
above the 150 /h cap this module enforces. It was also constant in the gas
flow: injecting ten times more CO2 changed nothing, so the model could not
answer the one question a sparger design is for.

Expressing kLa in 1/s is itself the error that let 180 /h look small.
Throughout this module kLa is in **1/h**, and `assert_kla_is_per_hour()`
rejects any value small enough to be a per-second figure entered by mistake.

PUBLISHED ANCHORS
-----------------
  * 10.18 +/- 2.38 /h   CO2 MACROBUBBLES, measured
  * 12.41 - 18.91 /h    CO2 NANOBUBBLES, measured
        Li et al., "CO2 nanobubbles for microalgal cultivation", Water
        Research 288:124714, January 2026.
        doi:10.1016/j.watres.2025.124714
  * 80 - 150 /h         micro-nanobubble photobioreactors, as reviewed
        (reported there as 0.0222-0.0417 /s; converted here, because this
        module refuses to carry per-second figures).
  * 196 /h              miniature bubble column, 12 mm sintered disc.
        ABOVE the 150 /h cap. It is a laboratory device at a scale this
        factory does not operate, and it is the reason the cap is documented
        as a DESIGN ENVELOPE rather than a physical limit: exceeding it is
        possible, but not at this reactor's geometry, and claiming it here
        would need that geometry measured.

THE PLATEAU
-----------
kLa rises with superficial gas velocity Ug and then stops rising: above
Ug ~= 4.2e-3 m/s the literature reports no further gain, because bubbles
coalesce and the interfacial area per unit of gas falls as fast as the gas
flow rises. Below the plateau a power law with an exponent of 0.8 is the
usual bubble-column form. Both the exponent and the plateau velocity are
parameters here, not constants, because neither has been measured in THIS
reactor -- see VALIDATION_DATASET.md, point 1 (kLa by dynamic gassing-out).

NOT CALIBRATED
--------------
No point of this correlation has been measured on the Symbiotic Factory
cycloreactor. The regime defaults below are other people's reactors. Any
number this module returns is a literature-anchored estimate, and
`is_calibrated()` says so.
"""

#: Superficial gas velocity above which kLa stops rising, m/s. Bubble
#: coalescence cancels the extra gas flow beyond this point.
UG_SATURATION_M_S = 4.2e-3

#: Exponent of the power law below the plateau. 0.8 is the usual
#: bubble-column value for kLa ~ Ug^n.
UG_EXPONENT = 0.8

#: Hard cap, 1/h. See THE PLATEAU and the 196 /h note above: this is a
#: design envelope for this reactor's geometry, not a law of nature.
KLA_CAP_PER_HOUR = 150.0

#: Plateau kLa by sparger regime, 1/h, from the measurements above.
KLA_PLATEAU_BY_REGIME = {
    #: Li et al. 2026, macrobubbles: 10.18 +/- 2.38 /h.
    'MACROBUBBLE_SPARGER': 10.18,
    #: Li et al. 2026, nanobubbles: 12.41-18.91 /h; the upper figure.
    'NANOBUBBLE': 18.91,
    #: Micro-nanobubble PBR reviews, upper end, which is also the cap.
    'MICRO_NANOBUBBLE_PBR': 150.0,
}

#: Measured uncertainty on the macrobubble figure, 1/h (Li et al. 2026).
MACROBUBBLE_UNCERTAINTY_PER_HOUR = 2.38

#: Below this, a "kLa in 1/h" is almost certainly a per-second value typed
#: into a per-hour field. 0.05 -- the twin's old constant -- is 3600x too
#: small to be a credible per-hour kLa and 180 /h when read as per-second.
IMPLAUSIBLY_LOW_PER_HOUR = 0.5

#: The value this module replaced, and its unit, kept so the report can name
#: what was corrected. Nothing computes from it.
LEGACY_ASSERTED_KLA_PER_SECOND = 0.05


def assert_kla_is_per_hour(kla_per_hour):
    """Raise if `kla_per_hour` cannot be a kLa expressed in 1/h.

    A kLa in 1/s anywhere in this twin is a unit error, and the error is not
    cosmetic: 0.05 read as 1/s is 180 /h, above every measured value and
    above the cap. Rather than silently converting, this refuses the value
    and says which unit it looks like.
    """
    if kla_per_hour is None:
        raise ValueError("kLa is None; it must be a number in 1/h")
    value = float(kla_per_hour)
    if value <= 0.0:
        raise ValueError(f"kLa must be positive, got {value} /h")
    if value < IMPLAUSIBLY_LOW_PER_HOUR:
        raise ValueError(
            f"kLa = {value} /h is implausibly low: the lowest measured "
            f"photobioreactor value is {KLA_PLATEAU_BY_REGIME['MACROBUBBLE_SPARGER']}"
            f" /h. This looks like a value in 1/s entered into a 1/h field -- "
            f"{value} /s would be {value * 3600:.0f} /h. State kLa in 1/h.")
    if value > KLA_CAP_PER_HOUR:
        raise ValueError(
            f"kLa = {value} /h exceeds the {KLA_CAP_PER_HOUR} /h design "
            "envelope. Above the coalescence plateau extra gas flow buys no "
            "transfer. One laboratory device (a miniature bubble column with "
            "a 12 mm sintered disc) reaches 196 /h, but not at this "
            "reactor's geometry; claiming it needs that geometry measured.")
    return value


def superficial_gas_velocity(gas_flow_m3_s, cross_section_m2):
    """Ug = Q/A, m/s.

    Args:
        gas_flow_m3_s: volumetric gas flow, m3/s.
        cross_section_m2: reactor cross-sectional area, m2.
    """
    if cross_section_m2 <= 0.0:
        raise ValueError("cross_section_m2 must be positive, got "
                         f"{cross_section_m2}")
    if gas_flow_m3_s < 0.0:
        raise ValueError("gas_flow_m3_s cannot be negative, got "
                         f"{gas_flow_m3_s}")
    return gas_flow_m3_s / cross_section_m2


def kla_per_hour(superficial_gas_velocity_m_s,
                 regime='NANOBUBBLE',
                 ug_saturation_m_s=UG_SATURATION_M_S,
                 exponent=UG_EXPONENT):
    """kLa in 1/h for a superficial gas velocity, with the plateau applied.

    Below `ug_saturation_m_s`, kLa = plateau * (Ug/Ug_sat)**exponent.
    At and above it, kLa is the plateau -- extra gas flow buys nothing,
    because the bubbles coalesce.

    Args:
        superficial_gas_velocity_m_s: Ug, m/s.
        regime: a key of KLA_PLATEAU_BY_REGIME.
        ug_saturation_m_s: plateau velocity, m/s.
        exponent: power-law exponent below the plateau.

    Returns:
        dict with kla_per_hour, plateau_per_hour, is_saturated, is_capped and
        the inputs, so a caller can see WHY it got the number it got.
    """
    if regime not in KLA_PLATEAU_BY_REGIME:
        raise ValueError(
            f"regime must be one of {sorted(KLA_PLATEAU_BY_REGIME)}, got "
            f"{regime!r}")
    if superficial_gas_velocity_m_s < 0.0:
        raise ValueError("superficial gas velocity cannot be negative, got "
                         f"{superficial_gas_velocity_m_s}")
    if ug_saturation_m_s <= 0.0:
        raise ValueError("ug_saturation_m_s must be positive, got "
                         f"{ug_saturation_m_s}")

    plateau = KLA_PLATEAU_BY_REGIME[regime]
    ug = float(superficial_gas_velocity_m_s)

    if ug >= ug_saturation_m_s:
        raw = plateau
        saturated = True
    else:
        raw = plateau * (ug / ug_saturation_m_s) ** exponent
        saturated = False

    capped = min(raw, KLA_CAP_PER_HOUR)

    return {
        'kla_per_hour': capped,
        'kla_per_hour_uncapped': raw,
        'plateau_per_hour': plateau,
        'regime': regime,
        'superficial_gas_velocity_m_s': ug,
        'ug_saturation_m_s': ug_saturation_m_s,
        'is_saturated': saturated,
        'is_capped': raw > KLA_CAP_PER_HOUR,
        'is_calibrated': is_calibrated(),
    }


def co2_transfer_rate_kg_s(kla_value_per_hour, volume_m3,
                           co2_saturation_kg_m3=1.45,
                           co2_dissolved_kg_m3=0.0):
    """CO2 transfer rate, kg/s, from kLa.

        dC/dt = kLa * (C_sat - C)   [1/h * kg/m3]
        rate  = dC/dt * V / 3600    [kg/s]

    Args:
        kla_value_per_hour: kLa in 1/h. Checked by assert_kla_is_per_hour.
        volume_m3: reactor working volume, m3.
        co2_saturation_kg_m3: Henry's-law saturation at the bubble pressure.
            1.45 kg/m3 is ~1 atm of CO2 at 25 C.
        co2_dissolved_kg_m3: current dissolved CO2, kg/m3.
    """
    assert_kla_is_per_hour(kla_value_per_hour)
    if volume_m3 <= 0.0:
        raise ValueError(f"volume_m3 must be positive, got {volume_m3}")
    driving_force = max(0.0, co2_saturation_kg_m3 - co2_dissolved_kg_m3)
    return kla_value_per_hour * driving_force * volume_m3 / 3600.0


def is_calibrated():
    """Has kLa been measured on THIS reactor? No.

    Kept as a function rather than a constant so that wiring it to the
    validation dataset later is a one-line change, and so that no caller can
    read a literature estimate as a measurement in the meantime.
    """
    return False


def run_simulation():
    """Report the correlation across the gas-velocity range.

    Returns the kLa at the plateau for the default regime, 1/h.
    """
    print("=" * 78)
    print("  SYMBIOTIC FACTORY — CO2 VOLUMETRIC MASS TRANSFER (kLa)")
    print("  kLa in 1/h throughout. A kLa in 1/s is a unit error here.")
    print("=" * 78)
    print(f"  Plateau velocity Ug_sat:   {UG_SATURATION_M_S:.2e} m/s "
          f"(bubbles coalesce above it)")
    print(f"  Design envelope cap:       {KLA_CAP_PER_HOUR:.1f} /h")
    print(f"  Previously ASSERTED:       {LEGACY_ASSERTED_KLA_PER_SECOND} /s "
          f"= {LEGACY_ASSERTED_KLA_PER_SECOND * 3600:.0f} /h "
          f"\u2014 above the cap, and constant in gas flow")
    print()
    print(f"  {'regime':<24s} {'plateau /h':>11s}   measured")
    for regime, plateau in KLA_PLATEAU_BY_REGIME.items():
        if regime == 'MACROBUBBLE_SPARGER':
            note = f"{plateau} +/- {MACROBUBBLE_UNCERTAINTY_PER_HOUR} /h, Li 2026"
        elif regime == 'NANOBUBBLE':
            note = "12.41-18.91 /h, Li 2026"
        else:
            note = "80-150 /h, MNB PBR reviews"
        print(f"  {regime:<24s} {plateau:>11.2f}   {note}")

    print()
    print(f"  {'Ug [m/s]':>10s} {'Ug/Ug_sat':>10s} {'kLa [1/h]':>10s}  state")
    for fraction in (0.01, 0.1, 0.25, 0.5, 1.0, 2.0, 10.0):
        ug = fraction * UG_SATURATION_M_S
        result = kla_per_hour(ug)
        state = "SATURATED" if result['is_saturated'] else "rising"
        print(f"  {ug:>10.2e} {fraction:>10.2f} "
              f"{result['kla_per_hour']:>10.2f}  {state}")

    print()
    print("  Raising Ug tenfold past the plateau changes kLa by 0%: that is "
          "the point")
    print("  of the correlation, and the reason a constant could not answer "
          "the")
    print("  question. Note that the plateau is reached at a gas velocity "
          "this")
    print("  reactor's sparger has never been measured at.")
    print()
    print("  \u274c NOT CALIBRATED: no kLa point has been measured on this "
          "cycloreactor.")
    print("     Every figure above is from someone else's reactor. See "
          "VALIDATION_DATASET.md,")
    print("     point 1 \u2014 kLa by dynamic gassing-out.")
    print("=" * 78)
    return KLA_PLATEAU_BY_REGIME['NANOBUBBLE']


if __name__ == '__main__':
    run_simulation()
