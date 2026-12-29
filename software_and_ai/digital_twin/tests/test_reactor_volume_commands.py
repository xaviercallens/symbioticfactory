"""The declared reactor volume commands the biomass flow, not the reverse.

WHAT THIS PINS
--------------
`WATERCycloreactor.__init__` takes `volume_m3` and stores it as
`self.volume`. Before this correction, `compute()` never read it. The biomass
flow was derived from the CO2 injection alone:

    co2_fixed   = self.co2_rate * self.cue
    biomass_dry = co2_fixed / co2_per_dry_biomass

so the declared 100 L carried 6.3230 kg/hr of dry biomass, which is

    6.3230 kg/hr * 24 h / 100 L  =  1517.5 g/L/day

while `chlorella_flux.py`, in the same repository and at the same commit,
prints 0.70 g/L/day for the same culture and warns that even 2 g/L/day is the
top of the measured Chlorella band. The two differ by a factor of about
2170, and nothing in the repository compared them, because the one number
that would have tied them together -- the volume -- was written down and
never used.

THE TOLERANCE, AND WHY
----------------------
`PRODUCTIVITY_TOLERANCE` is 1 %. These are not two independent estimates to
be reconciled within some error budget: after the correction they are two
statements of the same quantity, one made by the growth model and one
implied by the flowsheet's own biomass stream and its own declared volume.
Any disagreement between them is a wiring error, not a modelling choice. The
1 % allows for the dry/wet moisture conversion and the seconds-to-days
arithmetic in between, and nothing else -- in particular it is far tighter
than the factor of 4 spanned by the measured productivity band itself
(0.5-2.0 g/L/day), so a test that passes here says the two models agree, not
merely that both are plausible.

WHAT THE CORRECTION COSTS
-------------------------
Every downstream flow falls with the biomass, by the same ~2170x. That is
the result, not a problem to be tuned away: the flowsheet was reporting the
output of a reactor some three orders of magnitude larger than the one it
declared. `test_every_downstream_stream_fell_with_the_biomass` pins the
collapse rather than hiding it.

Run: pytest software_and_ai/digital_twin/tests/test_reactor_volume_commands.py
"""

import importlib.util
import sys
from pathlib import Path

import pytest

TWIN_DIR = Path(__file__).resolve().parents[1]

#: Seconds in a day, for turning a kg/s stream into a daily productivity.
SECONDS_PER_DAY = 86400.0

#: Litres in a cubic metre.
LITRES_PER_M3 = 1000.0

#: Grams in a kilogram.
GRAMS_PER_KG = 1000.0

#: Relative agreement required between the growth model's productivity and
#: the one the flowsheet implies. See the module docstring.
PRODUCTIVITY_TOLERANCE = 0.01


def _load(relative_path, name):
    spec = importlib.util.spec_from_file_location(name, TWIN_DIR / relative_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def flowsheet():
    return _load("00_Orchestrator/idaes_master_flowsheet.py", "sf_flowsheet_vol")


@pytest.fixture(scope="module")
def chlorella():
    return _load("05_WETWARE_Simulations/chlorella_flux.py", "sf_chlorella_vol")


def _implied_productivity_g_L_day(block, biomass_wet_kg_s, moisture):
    """Volumetric productivity a biomass stream implies in a given volume."""
    biomass_dry_kg_s = biomass_wet_kg_s * (1.0 - moisture)
    volume_L = block.volume * LITRES_PER_M3
    return (biomass_dry_kg_s * SECONDS_PER_DAY * GRAMS_PER_KG) / volume_L


def _solve(flowsheet, volume_m3=0.1):
    """Run SUN then WATER at the flowsheet's own design point."""
    sun = flowsheet.SUNEvaporator()
    freshwater = sun.compute()
    water = flowsheet.WATERCycloreactor(volume_m3=volume_m3,
                                        co2_rate_kg_s=0.005)
    biomass_wet, co2_exhaust, n_demand, p_demand = water.compute(
        freshwater_rate_kg_s=freshwater)
    return water, biomass_wet, co2_exhaust, n_demand, p_demand


# ---------------------------------------------------------------------------
# The incoherence itself
# ---------------------------------------------------------------------------
def test_the_flowsheet_productivity_matches_the_growth_model(flowsheet,
                                                             chlorella):
    """The two models must agree on the productivity of the same reactor.

    This is the test that fails before the correction: 1517.5 g/L/day
    against 0.70 g/L/day, a factor of about 2170.
    """
    water, biomass_wet, _, _, _ = _solve(flowsheet)

    implied = _implied_productivity_g_L_day(
        water, biomass_wet, flowsheet.ALGAE_COMPOSITION['moisture'])

    model = chlorella.ChlorellaPhotosynthesisModel()
    predicted = model.predict_biomass_yield(
        reactor_volume_L=water.volume * LITRES_PER_M3
    )['productivity_g_L_day']

    assert predicted > 0.0
    assert implied == pytest.approx(predicted, rel=PRODUCTIVITY_TOLERANCE), (
        f"the flowsheet implies {implied:.4g} g/L/day in its declared "
        f"{water.volume * LITRES_PER_M3:.0f} L, while the growth model in "
        f"this same repository predicts {predicted:.4g} g/L/day for the same "
        f"culture -- a factor of {implied / predicted:.0f}. The declared "
        "volume has to enter the biomass calculation for these to be the "
        "same number.")


def test_the_implied_productivity_is_inside_the_measured_band(flowsheet,
                                                              chlorella):
    """And the agreed figure must be a measured one, not merely a shared one.

    Two models can agree on a value that no reactor has ever reached. This
    checks the result against `chlorella_flux.py`'s own measured Chlorella
    band, which is an independent statement from either model.
    """
    water, biomass_wet, _, _, _ = _solve(flowsheet)
    implied = _implied_productivity_g_L_day(
        water, biomass_wet, flowsheet.ALGAE_COMPOSITION['moisture'])

    assert implied <= chlorella.MEASURED_PRODUCTIVITY_MAX_G_L_DAY, (
        f"{implied:.4g} g/L/day is above the top of the measured band "
        f"({chlorella.MEASURED_PRODUCTIVITY_MIN_G_L_DAY}-"
        f"{chlorella.MEASURED_PRODUCTIVITY_MAX_G_L_DAY} g/L/day)")


# ---------------------------------------------------------------------------
# The volume has to be load-bearing, not merely consulted once
# ---------------------------------------------------------------------------
def test_doubling_the_volume_doubles_the_biomass(flowsheet):
    """A reactor twice the size grows twice the biomass, all else equal.

    Before the correction the biomass was a function of the CO2 injection
    alone, so this returned the same number for both volumes.
    """
    _, biomass_100L, _, _, _ = _solve(flowsheet, volume_m3=0.1)
    _, biomass_200L, _, _, _ = _solve(flowsheet, volume_m3=0.2)

    assert biomass_200L == pytest.approx(2.0 * biomass_100L, rel=1e-9), (
        f"100 L grows {biomass_100L:.6g} kg/s wet and 200 L grows "
        f"{biomass_200L:.6g} kg/s: the declared volume is not entering the "
        "biomass calculation")


def test_a_tenth_of_the_volume_is_a_tenth_of_the_lighting_load(flowsheet):
    """The energy demand follows the volume too, through the biomass.

    The lighting load is derived per kg of dry biomass, so if the volume
    commands the biomass it commands the load as well. A parasitic load that
    did not move with the reactor size would mean the energy balance had
    been left behind by the mass balance.
    """
    water_big, _, _, _, _ = _solve(flowsheet, volume_m3=0.1)
    water_small, _, _, _, _ = _solve(flowsheet, volume_m3=0.01)

    assert water_big.lighting_electrical_W > 0.0
    assert water_small.lighting_electrical_W == pytest.approx(
        water_big.lighting_electrical_W / 10.0, rel=1e-9)


# ---------------------------------------------------------------------------
# What binds, and what the correction costs
# ---------------------------------------------------------------------------
def test_growth_binds_and_the_block_says_so(flowsheet):
    """At the design point, biology limits -- and the block reports which.

    A model that silently takes a minimum is as opaque as one that takes the
    wrong branch. The block has to name the binding constraint so that a
    reader can see whether they are looking at a biological limit, a
    mass-transfer limit or a carbon-supply limit.
    """
    water, _, _, _, _ = _solve(flowsheet)

    assert hasattr(water, 'growth_limit_kg_s')
    assert hasattr(water, 'binding_constraint')
    assert water.binding_constraint == 'GROWTH', (
        f"expected growth to bind at the design point, got "
        f"{water.binding_constraint!r}")
    # The carbon the sparger could deliver is far above what the culture can
    # use: that surplus is the real reason the old model never noticed.
    assert water.carbon_limit_kg_s > 10.0 * water.growth_limit_kg_s


def test_every_downstream_stream_fell_with_the_biomass(flowsheet):
    """The collapse is the result. Pin it rather than tune it away.

    Three orders of magnitude, in every stream the WATER block hands on.
    """
    water, biomass_wet, co2_exhaust, n_demand, p_demand = _solve(flowsheet)

    # The old model's dry biomass at this design point, for scale.
    legacy_dry_kg_hr = 6.3230
    dry_kg_hr = biomass_wet * 3600.0 * (
        1.0 - flowsheet.ALGAE_COMPOSITION['moisture'])

    assert dry_kg_hr < legacy_dry_kg_hr / 100.0, (
        f"{dry_kg_hr:.6g} kg/hr dry is not the collapse this correction "
        f"implies against the legacy {legacy_dry_kg_hr} kg/hr")
    # Nutrient demands are per kg of carbon fixed, so they fall with it.
    assert n_demand > 0.0 and p_demand > 0.0
    assert n_demand == pytest.approx(
        water.carbon_fixed * (14.0 * 16) / (12.0 * 106), rel=1e-12)
    # The CO2 that the culture cannot use does not disappear: it leaves as
    # exhaust and outgassing, and the injection is unchanged.
    assert co2_exhaust > 0.0
    assert (water.co2_fixed + water.co2_outgassed + co2_exhaust
            == pytest.approx(water.co2_rate, rel=1e-12))


def test_the_mass_balance_still_closes(flowsheet):
    """Closing one gap must not open another."""
    water, _, _, _, _ = _solve(flowsheet)
    total_in = sum(water.mass_in.values())
    total_out = sum(water.mass_out.values())
    residual = abs(total_out - total_in) / total_in
    assert residual < 0.01, f"WATER block residual {residual * 100:.2f}%"
