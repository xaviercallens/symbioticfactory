"""
Symbiotic Factory — physics regression tests
============================================
License: GNU GPLv3

Pins the physics corrections:

  * the dielectric constant of water is now IAPWS data, not a 0-100 °C fit
    evaluated at 300 °C, and it knows that water boils;
  * the heat-exchanger sweep is wide enough to answer its own question;
  * EROI has ONE definition, with heat recovery as an explicit parameter;
  * the mass and water balances close and are checked;
  * CO2 mass transfer has the units of a mass flow.

Run: pytest software_and_ai/digital_twin/tests
"""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

TWIN_DIR = Path(__file__).resolve().parents[1]


def _load(relative_path, name):
    spec = importlib.util.spec_from_file_location(name, TWIN_DIR / relative_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def dielectric():
    return _load("04_FIRE_Simulations/water_dielectric.py", "sf_water_dielectric")


@pytest.fixture(scope="module")
def htl():
    return _load("04_FIRE_Simulations/htl_subcritical.py", "sf_htl")


@pytest.fixture(scope="module")
def hx():
    return _load("04_FIRE_Simulations/heat_exchanger_model.py", "sf_hx")


@pytest.fixture(scope="module")
def eroi():
    return _load("00_Orchestrator/eroi.py", "sf_eroi")


@pytest.fixture(scope="module")
def flowsheet():
    return _load("00_Orchestrator/idaes_master_flowsheet.py", "sf_flowsheet")


# ---------------------------------------------------------------------------
# Dielectric constant
# ---------------------------------------------------------------------------
#: Uematsu & Franck, J. Phys. Chem. Ref. Data 9, 1291 (1980), Table 4
#: (compressed liquid): (T °C, P MPa) -> epsilon. Their fit's own standard
#: deviation is 0.33 epsilon-units, and they are on a different temperature
#: scale, so 0.4 is a fair tolerance.
UEMATSU_FRANCK_TABLE_4 = {
    (250.0, 10.0): 27.43,
    (275.0, 10.0): 23.90,
    (300.0, 10.0): 20.39,
    (250.0, 20.0): 27.95,
    (275.0, 20.0): 24.54,
    (300.0, 20.0): 21.24,
    (350.0, 20.0): 14.07,
}


@pytest.mark.parametrize("state,published", sorted(UEMATSU_FRANCK_TABLE_4.items()))
def test_matches_published_tables(dielectric, state, published):
    T_c, P_mpa = state
    assert dielectric.dielectric_constant(T_c, P_mpa) == pytest.approx(published, abs=0.4)


def test_the_central_htl_claim_now_holds(dielectric):
    """~80 at ambient down to ~20 at 300 °C: the basis of the FIRE module.

    The old correlation returned 57.7 here, which is the defect this fix is
    about.
    """
    assert dielectric.dielectric_constant(300, 15.0) == pytest.approx(20.7, abs=0.5)
    assert dielectric.dielectric_constant(300, 15.0) < 25.0


def test_steam_is_not_quoted_as_liquid(dielectric):
    """At 15 MPa water boils at 342 °C; 370 °C there is steam, not solvent."""
    assert not dielectric.is_liquid(370, 15.0)
    with pytest.raises(ValueError, match="not liquid"):
        dielectric.dielectric_constant(370, 15.0)
    # ...but it IS liquid at 370 °C if you hold 25 MPa.
    assert dielectric.is_liquid(370, 25.0)
    assert dielectric.dielectric_constant(370, 25.0) == pytest.approx(11.4, abs=0.5)


def test_saturation_temperatures(dielectric):
    assert dielectric.saturation_temperature(10.0) == pytest.approx(311.0, abs=1.0)
    assert dielectric.saturation_temperature(15.0) == pytest.approx(342.2, abs=1.0)
    assert dielectric.saturation_temperature(25.0) is None  # above P_crit


#: Worst absolute deviation of the embedded table from IAPWS-95, measured
#: over the 114 liquid-phase points this test compares, with iapws 1.5.5 on
#: CPython 3.11.15. The bound below is set from this rather than guessed.
MEASURED_WORST_DEVIATION_FROM_IAPWS = 0.005

#: The bound. 10x the measured worst, to tolerate version-to-version drift in
#: the reference implementation without going slack. It was 1.0, which the
#: table beat by a factor of 200 -- a bound that loose would not have caught a
#: table with a real error in it.
MAX_DEVIATION_FROM_IAPWS = 0.05


def test_cross_check_against_iapws_reference(dielectric):
    """Independent check against the reference implementation.

    iapws is installed in CI, so this RUNS there. It had been skipping in
    every CI run since it was written, which made it a cross-check in name
    only. importorskip is kept so a developer without the package can still
    run the suite, but it is no longer how this behaves where it matters.
    """
    iapws = pytest.importorskip("iapws", reason="iapws is not installed")
    worst = 0.0
    compared = 0
    for p in (10.0, 12.5, 15.0, 17.5, 20.0, 25.0):
        for t in range(160, 370, 10):
            try:
                ours = dielectric.dielectric_constant(t, p)
            except ValueError:
                continue
            state = iapws.IAPWS95(T=t + 273.15, P=p)
            if not state.phase.endswith('iquid'):
                continue
            compared += 1
            worst = max(worst, abs(ours - state.epsilon))
    assert compared > 100, (
        f"only {compared} liquid-phase points were compared; a cross-check "
        f"over a handful of points is not much of one")
    assert worst < MAX_DEVIATION_FROM_IAPWS, (
        f"worst deviation from IAPWS is {worst:.4f} over {compared} points, "
        f"against a bound of {MAX_DEVIATION_FROM_IAPWS}")


def test_old_broken_correlation_is_gone():
    source = (TWIN_DIR / "04_FIRE_Simulations/htl_subcritical.py").read_text()
    assert "87.74 - 40.0" not in source, \
        "the Malmberg-Maryott fit is back, evaluated outside its 0-100 °C range"


def test_htl_sweep_stays_in_the_liquid_region(htl, dielectric):
    best_T, conversion, hhv = htl.run_htl_simulation(pressure_mpa=15.0)
    assert dielectric.is_liquid(best_T, 15.0)
    assert best_T < dielectric.saturation_temperature(15.0)
    assert 0.0 <= conversion <= 1.0
    assert 28.0 <= hhv <= 39.0


# ---------------------------------------------------------------------------
# Heat exchanger
# ---------------------------------------------------------------------------
def test_baseline_recovery_from_computed_U(hx):
    """Was 39.0% while U was asserted at 150 W/(m2.K); 25.2% now that U is
    computed from Hausen / Table 8.2 and IAPWS-97 properties."""
    result = hx.CounterCurrentHeatExchanger().compute()
    assert result['recovery_pct'] == pytest.approx(25.2, abs=0.1)
    assert result['U_outer_W_m2K'] < 150.0


def test_eight_metres_does_not_reach_the_target(hx):
    """The report recommended >= 8 m for 85%. It gives 74%."""
    result = hx.CounterCurrentHeatExchanger(tube_length=8.0).compute()
    assert result['recovery_pct'] < 80.0


def test_the_sweep_now_finds_the_answer(hx):
    """It used to stop at 10 m, never reach 85%, and print 'inf'.

    The length grew from ~15 m to ~28 m with the computed U. The sweep is kept
    coarse on purpose: the fine answer is in
    CounterCurrentHeatExchanger.length_for_recovery_detail, which also reports
    that 85% falls inside the laminar/turbulent correlation step.
    """
    lengths = [0.5 + i * 0.1 for i in range(400)]
    first = next(L for L in lengths
                 if hx.CounterCurrentHeatExchanger(tube_length=L)
                 .compute()['recovery_pct'] >= 85.0)
    assert 26.0 < first < 30.0, f"85% first reached at {first:.1f} m"


# ---------------------------------------------------------------------------
# EROI: one definition
# ---------------------------------------------------------------------------
def test_solar_is_excluded_from_both_sides(eroi):
    base = eroi.EnergyStreams(biocrude_W=1000.0, htl_thermal_demand_W=500.0,
                              parasitic_electrical_W=100.0)
    with_sun = eroi.EnergyStreams(biocrude_W=1000.0, htl_thermal_demand_W=500.0,
                                  parasitic_electrical_W=100.0,
                                  solar_incident_W=1e6)
    assert eroi.systemic_eroi(base)['eroi'] == \
        eroi.systemic_eroi(with_sun)['eroi']


def test_syngas_is_netted_against_the_pyrolyzer(eroi):
    streams = eroi.EnergyStreams(syngas_W=1000.0, pyrolysis_demand_W=400.0,
                                 htl_thermal_demand_W=100.0)
    assert eroi.systemic_eroi(streams)['surplus_syngas_W'] == 600.0
    # A pyrolyzer that eats more than it makes contributes nothing, not a debt.
    hungry = eroi.EnergyStreams(syngas_W=100.0, pyrolysis_demand_W=400.0,
                                htl_thermal_demand_W=100.0)
    assert eroi.systemic_eroi(hungry)['surplus_syngas_W'] == 0.0


def test_heat_recovery_is_explicit_and_bounded(eroi):
    streams = eroi.EnergyStreams(biocrude_W=1000.0, htl_thermal_demand_W=900.0,
                                 parasitic_electrical_W=100.0)
    assert eroi.systemic_eroi(streams, 0.0)['eroi'] == pytest.approx(1.0)
    assert eroi.systemic_eroi(streams, 0.5)['eroi'] == pytest.approx(1000 / 550)
    for bad in (-0.1, 1.5):
        with pytest.raises(ValueError):
            eroi.systemic_eroi(streams, bad)


def test_recovery_needed_for_gate_round_trips(eroi):
    """Replaces the hand-calculated '85% recovery -> EROI 8.5' claim."""
    streams = eroi.EnergyStreams(biocrude_W=29000.0, htl_thermal_demand_W=12400.0,
                                 parasitic_electrical_W=200.0)
    needed = eroi.recovery_needed_for_gate(streams)
    assert needed is not None
    achieved = eroi.systemic_eroi(streams, needed)['eroi']
    assert achieved == pytest.approx(eroi.EROI_GATE, rel=1e-6)


def test_unreachable_gate_reports_none(eroi):
    streams = eroi.EnergyStreams(biocrude_W=10.0, htl_thermal_demand_W=1000.0,
                                 parasitic_electrical_W=100.0)
    assert eroi.recovery_needed_for_gate(streams) is None


# ---------------------------------------------------------------------------
# Flowsheet: balances close
# ---------------------------------------------------------------------------
def test_biomass_comes_from_a_carbon_balance(flowsheet):
    """`biomass_dry = co2_fixed * 1.8` was the ratio inverted (3.4x too much)."""
    water = flowsheet.WATERCycloreactor(volume_m3=0.1, co2_rate_kg_s=0.005)
    water.compute(freshwater_rate_kg_s=1.0, recycled_water_kg_s=1.0)
    # 1 kg of dry biomass at 50.5% carbon needs 1.85 kg of CO2.
    assert water.co2_per_dry_biomass == pytest.approx(1.850, abs=0.005)


def test_fire_and_terre_blocks_close(flowsheet):
    water = flowsheet.WATERCycloreactor(volume_m3=0.1, co2_rate_kg_s=0.005)
    fire = flowsheet.FIREBiorefinery(htl_temp_C=300.0)
    terre = flowsheet.TERREPyrolyzer(pyro_temp_C=500.0)

    biomass, co2_ex, _n, _p = water.compute(1.0, 1.0)
    hydrochar, _nr, _pr = fire.compute(biomass, co2_ex)
    terre.compute(hydrochar)

    for block in (fire, terre):
        m_in = sum(block.mass_in.values())
        m_out = sum(block.mass_out.values())
        residual = abs(m_out - m_in) / max(m_in, 1e-12)
        assert residual < 0.001, f"{block.name} is {residual*100:.2f}% open"


def test_sun_block_closes(flowsheet):
    sun = flowsheet.SUNEvaporator(membrane_area_m2=2.0, ghi_W_m2=800.0)
    sun.compute()
    m_in = sum(sun.mass_in.values())
    m_out = sum(sun.mass_out.values())
    assert abs(m_out - m_in) / m_in < 0.001


def test_water_stream_is_actually_used(flowsheet):
    """The cycloreactor used to accept freshwater and ignore it."""
    water = flowsheet.WATERCycloreactor(volume_m3=0.1, co2_rate_kg_s=0.005)
    water.compute(freshwater_rate_kg_s=0.0, recycled_water_kg_s=0.0)
    assert water.water_deficit > 0, "no water in, yet no deficit reported"
    starved = water.water_closure

    water.compute(freshwater_rate_kg_s=1.0, recycled_water_kg_s=0.0)
    assert water.water_closure > starved


def test_full_flowsheet_closes_and_reports_eroi(flowsheet):
    """EROI is 0.0375, not the 3.75 this test used to pin.

    The 3.75 was computed from a 200 W asserted parasitic load; the lighting
    load is now derived from the photon budget in energy_carbon.py, which is
    ~768 kW for the biomass this flowsheet claims. Energy IN went up ~100x
    and EROI went down by the same factor. The gate was NOT relaxed.
    """
    eroi_value = flowsheet.run_master_flowsheet(verbose=False)
    # 0.0352 until the ethanol stream was sized from catalyst mass rather
    # than asserted as 30% of the exhaust: that stream was 3,605 W of the
    # exported energy, and with no catalyst inventory specified it is zero.
    # See photocatalysis.py.
    assert eroi_value == pytest.approx(0.0328, abs=0.0005)
    # Measured at the exchanger's real 25% effectiveness, not at a target.
    assert flowsheet.run_master_flowsheet(heat_recovery_fraction=0.0,
                                          verbose=False) < eroi_value
    # Heat recovery is now a rounding error against the lighting load: even
    # perfect recovery cannot reach the gate.
    assert flowsheet.run_master_flowsheet(heat_recovery_fraction=1.0,
                                          verbose=False) < 3.5


# ---------------------------------------------------------------------------
# MDO: CO2 mass transfer has the units of a mass flow
# ---------------------------------------------------------------------------
def test_co2_transfer_is_a_mass_flow():
    """`kla * V * co2_flow` had units of m3·kg/s² and fixed 0.5% of the feed.

    This test used to assert that more than 10% of the injected CO2 was
    fixed. That was a PROXY for the dimensional error, not the error itself:
    the broken expression happened to return 0.5%, so a magnitude floor
    caught it. The proxy stopped distinguishing the two things it has to
    distinguish once kLa came from kla_correlation.py instead of the asserted
    0.05 /s. At the correlated 10.86 /h, mass transfer genuinely binds and
    7.4% of the feed is fixed -- a real physical limit, which a floor at 10%
    would report as a units bug.

    So the magnitude floor is replaced by the dimensional property itself,
    which is strictly stronger: the capacity must equal kLa × V × C_sat and
    must scale linearly in each of the three. The broken form, being
    proportional to the CO2 FLOW, does not scale with C_sat at all and fails
    the third check whatever its magnitude.
    """
    pytest.importorskip("openmdao", reason="openmdao is not installed")
    mdo = _load("00_Orchestrator/factory_mdo_model.py", "sf_mdo_units")
    prob = mdo.build_and_run()
    injected = float(prob.get_val('co2_flow_rate')[0])
    absorbed = float(prob.get_val('co2_absorbed')[0])
    assert 0.0 < absorbed <= injected

    kla_per_hour = float(prob.get_val('kla', units='1/h')[0])
    volume = float(prob.get_val('reactor_volume')[0])
    saturation = float(prob.get_val('water.co2_saturation_kg_m3')[0])
    capacity = (kla_per_hour / 3600.0) * volume * saturation

    # Transfer-limited here, so what reaches the algae is capacity times the
    # biological terms -- never more than the capacity itself.
    assert capacity == pytest.approx(
        float(prob.get_val('water.co2_transfer_capacity')[0]), rel=1e-12), \
        "the module's published capacity must be kLa x V x C_sat"
    assert capacity < injected, \
        "at the correlated kLa, the interface cannot deliver the injection"
    assert absorbed <= capacity + 1e-15

    # The dimensional claim: linear in each factor, separately.
    #
    # This reads `co2_transfer_capacity`, which the module now publishes,
    # rather than inferring the capacity from `co2_absorbed`. It has to:
    # since the reactor volume began setting a biological ceiling as well,
    # `co2_absorbed` is whichever of the two ceilings is lower, and at any
    # large CO2 flow that is the biological one -- which is flat in kLa and
    # in C_sat. Reading the capacity off the absorbed flow would therefore
    # report the units bug as fixed while measuring something else entirely.
    water = mdo.WATERModule()
    water.setup()

    def capacity_of(kla_h, vol, sat):
        outputs = {}
        inputs = {'kla': kla_h, 'reactor_volume': vol,
                  'co2_saturation_kg_m3': sat, 'co2_flow_rate': 1.0e9,
                  'led_frequency': 25.0, 'freshwater_rate': 0.0,
                  'cell_density_g_L': mdo.CELL_DENSITY_G_L}
        water.compute(inputs, _CapturingOutputs(outputs))
        return outputs['co2_transfer_capacity']

    base = capacity_of(kla_per_hour, volume, saturation)
    assert capacity_of(2.0 * kla_per_hour, volume, saturation) == \
        pytest.approx(2.0 * base, rel=1e-12), "not linear in kLa"
    assert capacity_of(kla_per_hour, 3.0 * volume, saturation) == \
        pytest.approx(3.0 * base, rel=1e-12), "not linear in volume"
    assert capacity_of(kla_per_hour, volume, 5.0 * saturation) == \
        pytest.approx(5.0 * base, rel=1e-12), \
        "not linear in CO2 saturation -- this is the check the old " \
        "`kla * V * co2_flow` form fails, because it never used C_sat"


class _CapturingOutputs(dict):
    """Minimal stand-in for an OpenMDAO outputs vector, for the unit check."""

    def __init__(self, store):
        super().__init__()
        self._store = store

    def __setitem__(self, key, value):
        self._store[key] = float(np.asarray(value).reshape(-1)[0])

    def __getitem__(self, key):
        return self._store[key]
