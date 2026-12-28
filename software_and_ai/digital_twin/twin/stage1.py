"""
Symbiotic Factory — Stage 1 report: what the light-limited model says
====================================================================
Module: twin / stage1.py
License: GNU GPLv3

Run it:  python -m twin.stage1          (from software_and_ai/digital_twin)

Produces four things, and asserts nothing it has not computed:

  1. The validation of eq. (22) against Cornet and Dussap's Table 2, point by
     point, with the deviation against both published columns.
  2. The productivity of the project's 1000 L vessel at three incident
     fluxes.
  3. The a_light that vessel would need to reach the 0.70 g/L/day the twin
     currently reports elsewhere.
  4. The carbon balance of 00_Orchestrator/energy_carbon.py recomputed with
     the yield on light DERIVED here instead of assumed.

THE 1000 L VESSEL
-----------------
702.8 mm internal diameter, illuminated radially through the wall, so

    a_light = 4/D = 5.69 m-1

That diameter is a design input to this calculation, not something this
repository's drawings fix: `02_WATER_Cycloreactor/hardware/helical_stator.scad`
specifies a 90 mm reactor tube, which is a completely different geometry
(a_light = 4/0.09 = 44.4 m-1). Both are reported below, because the gap
between them is the single largest lever on this reactor's productivity and
it is a geometric choice, not a biological one.
"""

from __future__ import annotations

from . import energy_link, geometry, kinetics, organism, reference_data
from . import units as u

#: The 1000 L vessel this calculation is asked about.
VESSEL_DIAMETER_MM = 702.8
VESSEL_VOLUME_L = 1000.0

#: The tube 02_WATER_Cycloreactor/hardware/helical_stator.scad specifies.
CYCLOREACTOR_TUBE_INNER_DIAMETER_MM = 90.0

#: The fluxes to report at.
REPORT_PFD_UMOL_PER_M2_PER_S = (200.0, 500.0, 2000.0)

#: The productivity the twin reports elsewhere (SIMULATION_REPORT.md, after
#: the growth-rate correction of 2026-12-27).
TWIN_REPORTED_PRODUCTIVITY_G_PER_L_PER_DAY = 0.70

#: The grid the master flowsheet declares it is sited on, gCO2e/kWh. RTE's
#: French generation average for 2025. An INPUT, restated here only so the
#: report says which grid it used.
FLOWSHEET_GRID_INTENSITY_GCO2E_PER_KWH = 19.6


def validate_against_cornet(organism_=None) -> dict:
    """Run eq. (22) against every row of Table 2.

    Returns:
        dict with 'rows' (one dict per point) and the summary statistics.
    """
    org = organism_ or organism.arthrospira_platensis()
    rows = []
    for reactor, point in reference_data.all_points():
        modelled = kinetics.maximum_volumetric_productivity(
            org, reactor.geometry(), reactor.incident_pfd(point))
        modelled_h = modelled.to(u.KG_PER_M3_PER_HOUR)
        theoretical = point.published_theoretical_kg_per_m3_per_h
        experimental = point.experimental_kg_per_m3_per_h
        rows.append({
            'reactor': reactor.label,
            'mode': point.mode,
            'printed_pfd': point.pfd_umol_per_m2_per_s,
            'pfd_used': reactor.incident_pfd(point).to(u.UMOL_PER_M2_PER_S),
            'a_light_per_m': reactor.specific_illuminated_area_per_m,
            'f_d': reactor.dark_volume_fraction,
            'modelled_kg_per_m3_per_h': modelled_h,
            'published_theoretical': theoretical,
            'experimental': experimental,
            'deviation_vs_theory_pct': 100.0 * (modelled_h / theoretical - 1.0),
            'deviation_vs_experiment_pct': 100.0 * (modelled_h / experimental
                                                    - 1.0),
            'published_deviation_pct': point.published_deviation_pct,
            'is_known_discrepancy': (
                (reactor.label, point.pfd_umol_per_m2_per_s)
                in reference_data.KNOWN_SOURCE_DISCREPANCIES),
        })
    beyond = [r for r in rows
              if abs(r['deviation_vs_experiment_pct'])
              > reference_data.PUBLISHED_MAXIMUM_DEVIATION_PCT]
    return {
        'rows': tuple(rows),
        'n_points': len(rows),
        'max_abs_deviation_vs_theory_pct': max(
            abs(r['deviation_vs_theory_pct']) for r in rows),
        'max_abs_deviation_vs_experiment_pct': max(
            abs(r['deviation_vs_experiment_pct']) for r in rows),
        'mean_deviation_vs_theory_pct': (
            sum(r['deviation_vs_theory_pct'] for r in rows) / len(rows)),
        'n_beyond_published_envelope': len(beyond),
        'beyond_published_envelope': tuple(
            (r['reactor'], r['printed_pfd'],
             r['deviation_vs_experiment_pct']) for r in beyond),
    }


def vessel_productivity(diameter_mm: float = VESSEL_DIAMETER_MM,
                        volume_L: float = VESSEL_VOLUME_L,
                        organism_=None) -> dict:
    """Productivity of a radially lit cylinder at the report's fluxes.

    Returns:
        dict with the geometry and one entry per flux.
    """
    org = organism_ or organism.arthrospira_platensis()
    geo = geometry.cylinder_radial(diameter_mm * 1e-3 * u.M,
                                   volume_L * u.LITRE)
    target = TWIN_REPORTED_PRODUCTIVITY_G_PER_L_PER_DAY * u.G_PER_L_PER_DAY
    points = {}
    for q_value in REPORT_PFD_UMOL_PER_M2_PER_S:
        q = q_value * u.UMOL_PER_M2_PER_S
        productivity = kinetics.maximum_volumetric_productivity(org, geo, q)
        points[q_value] = {
            'productivity_g_per_L_per_day': productivity.to(
                u.G_PER_L_PER_DAY),
            'productivity_kg_per_m3_per_h': productivity.to(
                u.KG_PER_M3_PER_HOUR),
            'yield_on_light_g_per_mol': kinetics.biomass_yield_on_photons(
                org, geo, q).to(u.G_PER_MOL),
            'efficiency_factor': kinetics.photosynthetic_efficiency_factor(
                q, org.half_saturation_pfd),
            'thermodynamic_efficiency_pct': 100.0 * (
                kinetics.thermodynamic_efficiency(org, q)),
            'a_light_for_target_per_m': (
                kinetics.required_specific_illuminated_area(
                    org, target, q).to(u.PER_M)),
        }
    return {
        'diameter_mm': diameter_mm,
        'volume_L': volume_L,
        'a_light_per_m': geo.specific_illuminated_area.to(u.PER_M),
        'target_g_per_L_per_day': (
            TWIN_REPORTED_PRODUCTIVITY_G_PER_L_PER_DAY),
        'points': points,
    }


def carbon_balance_report(organism_=None) -> dict:
    """The carbon balance with the derived yield, at each report flux."""
    org = organism_ or organism.arthrospira_platensis()
    geo = geometry.cylinder_radial(VESSEL_DIAMETER_MM * 1e-3 * u.M,
                                   VESSEL_VOLUME_L * u.LITRE)
    return {
        q_value: energy_link.assert_sign_is_not_improved(
            org, geo, q_value * u.UMOL_PER_M2_PER_S,
            FLOWSHEET_GRID_INTENSITY_GCO2E_PER_KWH)
        for q_value in REPORT_PFD_UMOL_PER_M2_PER_S
    }


def format_report() -> str:
    """The whole stage 1 report as text."""
    org = organism.arthrospira_platensis()
    lines = []
    add = lines.append
    rule = '=' * 78

    add(rule)
    add('  SYMBIOTIC FACTORY — DIGITAL TWIN, STAGE 1')
    add('  Light-limited photobioreactor: Cornet & Dussap 2009, eq. (22)')
    add(rule)
    add(f"  Organism                     {org.name}")
    add(f"  rho_M                        {org.maximum_energetic_yield:.2f}")
    add(f"  phi                          "
        f"{org.mass_quantum_yield.to(u.KG_PER_UMOL):.3e} kg/umol")
    add(f"  K                            "
        f"{org.half_saturation_pfd.to(u.UMOL_PER_M2_PER_S):.0f} umol/m2/s")
    add(f"  Ea, Es, b                    "
        f"{org.absorption_coefficient.to(u.M2_PER_KG):.0f} m2/kg, "
        f"{org.scattering_coefficient.to(u.M2_PER_KG):.0f} m2/kg, "
        f"{org.backscattered_fraction:.3f}")
    add(f"  alpha (derived)              "
        f"{org.linear_scattering_modulus:.4f}   "
        f"[Cornet: 0.85-0.95 for nearly every strain]")
    add(f"  2*alpha/(1+alpha)            "
        f"{2 * org.linear_scattering_modulus / (1 + org.linear_scattering_modulus):.4f}")
    add('  Free parameters              NONE. Every value above is published.')
    add(rule)

    validation = validate_against_cornet(org)
    add(f"  VALIDATION — Cornet & Dussap 2009, Table 2 "
        f"({validation['n_points']} points, 8 reactors)")
    add('')
    add('   reactor   mode        q_print  q_used   model      theory   '
        'd_theo   exp      d_exp')
    add('                        umol/m2/s         kg/m3/h   kg/m3/h      %  '
        'kg/m3/h       %')
    add('  ' + '-' * 76)
    for row in validation['rows']:
        flag = ' *' if row['is_known_discrepancy'] else '  '
        add(f"  {row['reactor']:8s} {row['mode'][:11]:11s}"
            f"{row['printed_pfd']:7.0f}{row['pfd_used']:8.1f} "
            f"{row['modelled_kg_per_m3_per_h']:.3e} "
            f"{row['published_theoretical']:.1e} "
            f"{row['deviation_vs_theory_pct']:+7.1f} "
            f"{row['experimental']:.1e} "
            f"{row['deviation_vs_experiment_pct']:+7.1f}{flag}")
    add('  ' + '-' * 76)
    add(f"  Mean deviation vs the paper's own eq. (22) column: "
        f"{validation['mean_deviation_vs_theory_pct']:+.2f}%")
    add(f"  Worst deviation vs that column:                    "
        f"{validation['max_abs_deviation_vs_theory_pct']:.1f}%  "
        f"[Table 1 parameter envelope: +/-8.9%]")
    add(f"  Worst deviation vs the EXPERIMENTAL column:         "
        f"{validation['max_abs_deviation_vs_experiment_pct']:.1f}%  "
        f"[the paper's own: +/-15%]")
    add(f"  Points outside the paper's +/-15% envelope:         "
        f"{validation['n_beyond_published_envelope']} of "
        f"{validation['n_points']}")
    add('')
    add('  Read that honestly. This implementation reproduces eq. (22): it')
    add("  sits a uniform ~5% above the paper's printed theoretical column,")
    add('  which is well inside the +/-8.9% that Table 1\'s OWN stated')
    add('  uncertainties on rho_M, phi, Ea, Es and b propagate to. But the')
    add('  paper compares ITS column to experiment and gets +/-15%, so the')
    add('  same 5% offset pushes this model outside that envelope on')
    add(f"  {validation['n_beyond_published_envelope']} points, the worst at "
        f"+{validation['max_abs_deviation_vs_experiment_pct']:.1f}%. "
        f"No parameter was adjusted to")
    add('  close that gap, and none should be: the only identifiable one is')
    add("  K, and moving it would be fitting. Points marked * are listed in")
    add('  reference_data.KNOWN_SOURCE_DISCREPANCIES with the reasoning;')
    add('  PBR 1 at 40 is demonstrably a misprint in the source.')
    add(rule)

    vessel = vessel_productivity(organism_=org)
    add(f"  THE {vessel['volume_L']:.0f} L VESSEL — "
        f"{vessel['diameter_mm']:.1f} mm diameter, lit radially")
    add(f"  a_light = 4/D = {vessel['a_light_per_m']:.3f} m-1, f_d = 0")
    add('')
    add('       q        productivity   per day    yield    E_phi   eta_th   '
        'a_light for')
    add('   umol/m2/s     kg/m3/h      g/L/day     g/mol      -       %     '
        f"{vessel['target_g_per_L_per_day']:.2f} g/L/d")
    add('  ' + '-' * 76)
    for q_value in REPORT_PFD_UMOL_PER_M2_PER_S:
        point = vessel['points'][q_value]
        add(f"  {q_value:9.0f}   {point['productivity_kg_per_m3_per_h']:.3e}   "
            f"{point['productivity_g_per_L_per_day']:8.4f}   "
            f"{point['yield_on_light_g_per_mol']:7.3f}  "
            f"{point['efficiency_factor']:6.3f}  "
            f"{point['thermodynamic_efficiency_pct']:5.1f}   "
            f"{point['a_light_for_target_per_m']:9.1f} m-1")
    add('  ' + '-' * 76)
    add(f"  The twin reports {vessel['target_g_per_L_per_day']:.2f} g/L/day "
        f"elsewhere. At this geometry the")
    add('  light-limited CEILING is a factor of '
        f"{vessel['target_g_per_L_per_day'] / vessel['points'][2000.0]['productivity_g_per_L_per_day']:.1f} "
        f"below it even at 2000")
    add('  umol/m2/s, full sunlight at zenith. The gap is geometric, not')
    add('  biological: nothing about the organism forbids 0.70 g/L/day, but')
    add('  a 703 mm cylinder lit through its wall cannot deliver the photons')
    add('  to a litre of culture fast enough, at any light intensity.')
    add('')
    tube = vessel_productivity(
        diameter_mm=CYCLOREACTOR_TUBE_INNER_DIAMETER_MM,
        volume_L=VESSEL_VOLUME_L, organism_=org)
    add(f"  For contrast, 02_WATER_Cycloreactor/hardware/helical_stator.scad")
    add(f"  specifies a {CYCLOREACTOR_TUBE_INNER_DIAMETER_MM:.0f} mm tube: "
        f"a_light = {tube['a_light_per_m']:.1f} m-1, which gives")
    for q_value in REPORT_PFD_UMOL_PER_M2_PER_S:
        add(f"      {q_value:6.0f} umol/m2/s -> "
            f"{tube['points'][q_value]['productivity_g_per_L_per_day']:.3f} "
            f"g/L/day")
    add('  So the SAME organism in the SAME light differs by '
        f"{tube['a_light_per_m'] / vessel['a_light_per_m']:.1f}x between the")
    add('  two geometries this project has drawn. Which vessel is meant is')
    add('  not a detail.')
    add(rule)

    add('  CARBON BALANCE — 00_Orchestrator/energy_carbon.py, with the yield')
    add('  on light DERIVED here instead of assumed at 1.0 g/mol')
    add(f"  Grid: {FLOWSHEET_GRID_INTENSITY_GCO2E_PER_KWH} gCO2e/kWh "
        f"(an INPUT; the flowsheet's declared siting)")
    add('')
    add('       q      yield     kWh/kg    kWh/kg     net CO2    net CO2    '
        'net')
    add('   umol/m2/s  g/mol    derived   assumed    derived    assumed    '
        'sink?')
    add('  ' + '-' * 76)
    balances = carbon_balance_report(org)
    for q_value in REPORT_PFD_UMOL_PER_M2_PER_S:
        comparison = balances[q_value]
        derived, assumed = comparison['derived'], comparison['assumed']
        add(f"  {q_value:9.0f} {derived['yield_on_light_g_per_mol']:7.3f}  "
            f"{derived['total_kWh_per_kg']:9.1f} "
            f"{assumed['total_kWh_per_kg']:9.1f}  "
            f"{derived['net_co2_kg_per_kg']:+9.2f}  "
            f"{assumed['net_co2_kg_per_kg']:+9.2f}    "
            f"{'yes' if derived['is_net_sink'] else 'NO'}")
    add('  ' + '-' * 76)
    add('  Units: kg CO2e net per kg of dry biomass, positive = emitter.')
    add('  Stage 1 makes this WORSE, which is the only direction it could')
    add('  move it: the derived yield is below the assumed 1.0 g/mol at every')
    add('  flux above ~100 umol/m2/s, so the reactor needs more photons, more')
    add('  electricity and more emissions per kg. The sign was already')
    add('  positive and stays positive; nothing in stage 1 can invert it, and')
    add('  energy_link.assert_sign_is_not_improved raises if it ever does.')
    add(rule)
    add('  WHAT STAGE 1 DOES NOT MODEL')
    add('    - dynamic photoinhibition (Han), flashing light, light/dark')
    add('      cycling from mixing: stages 2 and 3, not stubbed here')
    add('    - respiration, maintenance, photorespiration')
    add('    - harvest, dilution, medium feed, pH or temperature control')
    add('    - ionic-strength corrections to the carbonate constants')
    add('      (~0.3 pH units at the operating point)')
    add('  Every figure above is a CEILING on a reactor limited by light and')
    add('  by nothing else. A real reactor meets something else first.')
    add(rule)
    return '\n'.join(lines)


def run_simulation() -> dict:
    """Print the report and return the structured results."""
    print(format_report())
    return {
        'validation': validate_against_cornet(),
        'vessel': vessel_productivity(),
        'carbon': carbon_balance_report(),
    }


if __name__ == '__main__':
    run_simulation()
