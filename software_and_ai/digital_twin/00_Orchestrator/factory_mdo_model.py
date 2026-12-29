"""
Symbiotic Factory Digital Twin — NASA OpenMDAO System Optimizer
==============================================================
Module: 00_Orchestrator / factory_mdo_model.py
License: GNU GPLv3

This script uses NASA Glenn Research Center's OpenMDAO framework to perform
Multidisciplinary Design Optimization (MDO) across all four modules of the
Symbiotic Factory. It wires the thermodynamic outputs of each module into a
unified optimization problem that maximizes the Energy Return on Investment (EROI).

Usage:
    python factory_mdo_model.py
"""

import importlib.util
from pathlib import Path

import openmdao.api as om
import numpy as np


def _load_sibling(filename, name):
    """Import a module next to this one, whatever the working directory is."""
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).resolve().parent / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _load_twin(relative_to_twin, name):
    """Import a twin module by path, from anywhere in the tree."""
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).resolve().parents[1] / relative_to_twin)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_eroi = _load_sibling('eroi.py', 'sf_eroi')
_photo = _load_sibling('photocatalysis.py', 'sf_photocatalysis')
_carbon = _load_sibling('energy_carbon.py', 'sf_energy_carbon')


def _load_twin_module(relative_to_twin, name):
    """Import a twin module by path, before the classes below are defined."""
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).resolve().parents[1] / relative_to_twin)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_kla = _load_twin_module('02_WATER_Simulations/kla_correlation.py', 'sf_kla')
_chlorella = _load_twin_module('05_WETWARE_Simulations/chlorella_flux.py',
                               'sf_chlorella')

#: Standing cell density the Chlorella correlation assumes, g/L. Its own
#: default, named here rather than repeated as a literal.
CELL_DENSITY_G_L = 2.0

#: Culture temperature the growth ceiling is evaluated at, degrees C. The
#: correlation's own default; this model carries no thermal state for the
#: culture, so pretending to pick one here would be inventing a number.
CULTURE_TEMPERATURE_C = 25.0


def _growth_limit_kg_s(reactor_volume_m3, cell_density_g_L, led_frequency_hz):
    """Dry-biomass ceiling the growth correlation sets for this volume, kg/s.

    The same correlation the master flowsheet obeys, at the same conditions,
    so the two system models cannot disagree about how fast algae grow. Note
    that chlorella_flux.py's own output says the LED frequency changes
    NOTHING in this model once mu is bounded by the measured maximum: the
    frequency is passed through here so that the dependency is real if that
    ever ceases to be true, not because it currently buys anything.
    """
    model = _chlorella.ChlorellaPhotosynthesisModel(
        led_frequency_hz=led_frequency_hz,
        temperature_C=CULTURE_TEMPERATURE_C)
    daily = model.predict_biomass_yield(
        reactor_volume_L=reactor_volume_m3 * 1000.0,
        cell_density_g_L=cell_density_g_L)['total_biomass_kg_day']
    return daily / 86400.0

#: The sparger's operating point, as idaes_master_flowsheet.py states it for
#: the same reactor. kLa is a function of the superficial gas velocity, so it
#: cannot be a constant: these two numbers are what makes it one.
SPARGER_GAS_FLOW_M3_S = 2.1e-5
SPARGER_CROSS_SECTION_M2 = 0.01
KLA_REGIME = 'NANOBUBBLE'

#: kLa at that operating point, 1/h, from kla_correlation.py and checked by
#: its own unit guard. NOT a literal.
#:
#: This model used to declare `add_input('kla', val=0.05, units='1/s')`.
#: kla_correlation.py exists to remove exactly that figure, and names this
#: file in its docstring as one of the two that carried it; the flowsheet was
#: corrected and this model was missed. 0.05 /s is 180 /h, and
#: `assert_kla_is_per_hour` REFUSES the number under either reading of the
#: unit: 180 /h exceeds the 150 /h design envelope, and 0.05 /h is below
#: every measured photobioreactor value and is flagged as a per-second figure
#: in a per-hour field. A value its own repository rejects twice over cannot
#: be this model's input.
#:
#: The input below is therefore declared in 1/h -- never 1/s, which is the
#: unit error that let 180 /h look small -- and defaults to this.
KLA_PER_HOUR = _kla.assert_kla_is_per_hour(
    _kla.kla_per_hour(
        _kla.superficial_gas_velocity(SPARGER_GAS_FLOW_M3_S,
                                      SPARGER_CROSS_SECTION_M2),
        regime=KLA_REGIME)['kla_per_hour'])

#: What this model declared instead, in 1/s. Kept so a test can pin that it
#: is gone and that the correlation does not reproduce it.
LEGACY_ASSERTED_KLA_PER_SECOND = _kla.LEGACY_ASSERTED_KLA_PER_SECOND

_SECONDS_PER_HOUR = 3600.0

#: What this model DECLARED as its lighting load until the photon budget
#: was applied to it. Kept so a test can pin that it is no longer used.
#: The flowsheet's equivalent 200 W was corrected one release earlier;
#: this model was missed, and reported EROI 3.41 on the strength of it.
LEGACY_ASSERTED_LED_W = 50.0
LEGACY_ASSERTED_PUMP_W = 150.0

#: Order of magnitude of the objective, used to scale it for the optimizer.
#: Not a target and not a threshold: only a reference magnitude. If the
#: model's EROI moves by orders of magnitude again, this should follow it.
OBJECTIVE_REFERENCE_EROI = 0.0322

#: What the UNSCALED driver stopped at, and what the scaled one reaches.
#: Kept so a test can pin that the scaling is load-bearing, not decoration.
#: Re-measured twice. 0.032206 / 0.037198 with kLa asserted at 0.05 /s;
#: 0.032074 / 0.037041 once kLa came from the correlation, barely moved,
#: because the EROI of this model is very nearly scale-invariant -- which is
#: exactly why a 9.9x error in the factory's size could not be seen in the
#: objective. 0.022144 / 0.025583 once the reactor volume also sets a
#: biological ceiling, and THIS time the objective did move, by -31%: the
#: biomass fell a further 292x and the 150 W pump, the one load that does not
#: scale with it, went from 0.18% of the energy input to 31.0% of it. The
#: improvement the scaling buys is 15.5% throughout.
UNSCALED_DRIVER_STOPS_AT_EROI = 0.022144
SCALED_DRIVER_REACHES_EROI = 0.025583

#: Dry fraction of the wet biomass stream (the rest is water).
DRY_FRACTION_OF_WET_BIOMASS = 0.15

#: Photocatalyst inventory for the Ag/WO3 step, kg, and its measured
#: activity in umol CO per gram per hour. None means NOT SPECIFIED,
#: which is the current state of this project. See photocatalysis.py.
PHOTOCATALYST_MASS_KG = None
PHOTOCATALYST_ACTIVITY_UMOL_G_H = None

#: Higher heating value of ethanol.
ETHANOL_HHV_J_KG = 29.7e6


# =============================================================================
# Module I: SUN — Plasmonic Interfacial Solar Steam Generator
# =============================================================================
class SUNModule(om.ExplicitComponent):
    """
    Calculates freshwater production rate based on solar irradiance,
    membrane area, and the LSPR-enhanced evaporation efficiency.
    """

    def setup(self):
        # Inputs
        self.add_input('solar_irradiance', val=1000.0, units='W/m**2',
                        desc='Global Horizontal Irradiance (GHI)')
        self.add_input('membrane_area', val=1.0, units='m**2',
                        desc='Active ISSG membrane area')
        self.add_input('lspr_efficiency', val=0.92,
                        desc='Photothermal conversion efficiency of Ag-PAC')
        self.add_input('enthalpy_vap_effective', val=1250.0, units='kJ/kg',
                        desc='Nanoconfined enthalpy of vaporization')

        # Outputs
        self.add_output('freshwater_rate', val=0.0, units='kg/s',
                         desc='Distilled freshwater production rate')
        self.add_output('sun_thermal_power', val=0.0, units='W',
                         desc='Thermal power absorbed by the membrane')

        # Without declared partials every derivative is zero and the
        # optimizer stops after one iteration having changed nothing.
        self.declare_partials('*', '*', method='fd')

    def compute(self, inputs, outputs):
        q_solar = inputs['solar_irradiance'] * inputs['membrane_area']
        q_absorbed = q_solar * inputs['lspr_efficiency']
        outputs['sun_thermal_power'] = q_absorbed
        # kg/s = W / (kJ/kg * 1000 J/kJ)
        outputs['freshwater_rate'] = q_absorbed / (inputs['enthalpy_vap_effective'] * 1000.0)


# =============================================================================
# Module II: WATER — Nano-Bubbling Algal Cycloreactor
# =============================================================================
class WATERModule(om.ExplicitComponent):
    """
    Calculates algal biomass production rate from CO2 mass-transfer,
    light/dark cycling frequency, and freshwater availability.
    """

    def setup(self):
        # Inputs
        self.add_input('freshwater_rate', val=0.0, units='kg/s',
                        desc='Freshwater from SUN module')
        self.add_input('co2_flow_rate', val=0.001, units='kg/s',
                        desc='CO2 injection rate')
        self.add_input('kla', val=KLA_PER_HOUR, units='1/h',
                        desc='Volumetric mass transfer coefficient, 1/h, from '
                             'kla_correlation.py at the sparger operating '
                             'point. NEVER 1/s: that unit is what let the '
                             'previous 0.05 (= 180 /h) look small.')
        self.add_input('co2_saturation_kg_m3', val=1.45, units='kg/m**3',
                        desc='CO2 solubility at the bubble pressure (Henry). '
                             '1.45 kg/m3 is ~1 atm CO2 at 25 C')
        self.add_input('led_frequency', val=25.0, units='Hz',
                        desc='LED flashing-light frequency')
        self.add_input('reactor_volume', val=0.050, units='m**3',
                        desc='Total photobioreactor volume. Load-bearing in '
                             'TWO places: the mass-transfer capacity and the '
                             'biological growth ceiling.')
        self.add_input('cell_density_g_L', val=CELL_DENSITY_G_L,
                        units='g/L',
                        desc='Standing cell density the growth correlation '
                             'in chlorella_flux.py assumes')

        # Outputs
        self.add_output('biomass_rate', val=0.0, units='kg/s',
                         desc='Wet algal biomass production rate')
        self.add_output('co2_absorbed', val=0.0, units='kg/s',
                         desc='Net CO2 absorbed by the algae')
        self.add_output('co2_exhaust', val=0.0, units='kg/s',
                         desc='Unabsorbed CO2 vented to FIRE Z-scheme')
        # The two ceilings are outputs, not local variables. Which one binds
        # decides what this whole factory is limited by, and a reader -- or a
        # test of the dimensional property of either one -- should not have to
        # infer it from co2_absorbed, whose value is whichever ceiling won.
        self.add_output('co2_transfer_capacity', val=0.0, units='kg/s',
                         desc='kLa * V * C_sat: the most CO2 the interface '
                              'can deliver to this volume, kg/s')
        self.add_output('growth_limit_dry', val=0.0, units='kg/s',
                         desc='Dry biomass the growth correlation allows in '
                              'this volume, kg/s')
        self.add_output('growth_is_binding', val=0.0,
                         desc='1.0 when biology limits, 0.0 when the carbon '
                              'supply does')

        # Without declared partials every derivative is zero and the
        # optimizer stops after one iteration having changed nothing.
        self.declare_partials('*', '*', method='fd')

    def compute(self, inputs, outputs):
        # CO2 transfer capacity, kg/s = kLa [1/s] * V [m3] * C_sat [kg/m3].
        # The previous expression was kla * V * co2_flow_rate, whose units are
        # m3*kg/s^2 -- not a mass flow at all -- and which returned 0.5% of the
        # injected CO2 where the master flowsheet assumes 70%.
        #
        # kla arrives in 1/h, which is the only unit kla_correlation.py will
        # carry, so the division is where it becomes a rate per second. The
        # conversion is explicit and on one line on purpose: the whole defect
        # this replaces was a 1/h figure sitting in a field labelled 1/s.
        kla_per_second = inputs['kla'] / _SECONDS_PER_HOUR
        co2_capacity = (kla_per_second * inputs['reactor_volume']
                        * inputs['co2_saturation_kg_m3'])

        # You cannot dissolve more than you inject.
        co2_dissolved = np.minimum(inputs['co2_flow_rate'], co2_capacity)

        # Flashing-light efficiency factor (empirical, saturating)
        flash_eff = 1.0 - np.exp(-0.08 * inputs['led_frequency'])

        co2_fixed = co2_dissolved * flash_eff * 0.85  # 85% biological fixation

        # Biomass from a CARBON balance: dry algal biomass is ~50.5% carbon,
        # so 1 kg of fixed CO2 gives 1/(0.505*44.01/12.011) = 0.54 kg of dry
        # biomass. The old line multiplied by 1.8, which is the ratio
        # inverted (1.83 kg CO2 per kg biomass) and inflated biomass 3.4x.
        carbon_limited_dry = co2_fixed / (0.505 * 44.01 / 12.011)

        # --- The reactor volume also sets a BIOLOGICAL ceiling ---
        #
        # Until now `reactor_volume` entered this component once, through the
        # transfer capacity above, and nothing here asked whether the algae
        # could actually grow that fast in that volume. The master flowsheet
        # had the same gap and it was worse there, because its volume entered
        # nowhere at all. Correcting only the flowsheet would leave the two
        # system models disagreeing about the biomass of the same 100 L
        # reactor by a factor of about 292 -- exactly the kind of divergence
        # `test_mdo_kla_from_correlation.py` exists to forbid for kLa.
        #
        # The ceiling comes from the repository's own bounded Chlorella
        # correlation, evaluated at this component's own operating point, so
        # there is still only one growth law in the twin.
        # np.ravel so this reads a scalar the same way whether OpenMDAO hands
        # it a one-element array or a test harness hands it a float.
        growth_limited_dry = _growth_limit_kg_s(
            float(np.ravel(inputs['reactor_volume'])[0]),
            float(np.ravel(inputs['cell_density_g_L'])[0]),
            float(np.ravel(inputs['led_frequency'])[0]))

        outputs['co2_transfer_capacity'] = co2_capacity
        outputs['growth_limit_dry'] = growth_limited_dry
        outputs['growth_is_binding'] = float(
            growth_limited_dry <= float(np.ravel(carbon_limited_dry)[0]))

        dry_biomass = np.minimum(carbon_limited_dry, growth_limited_dry)
        # The CO2 actually fixed follows the biomass, so the carbon balance
        # closes on the biomass that is grown rather than on the biomass the
        # carbon supply would have allowed.
        co2_fixed = dry_biomass * (0.505 * 44.01 / 12.011)
        outputs['co2_absorbed'] = co2_fixed
        outputs['co2_exhaust'] = inputs['co2_flow_rate'] - co2_fixed
        outputs['biomass_rate'] = dry_biomass / (1.0 - 0.85)  # wet, 85% water


# =============================================================================
# Module III: TERRE — TLUD Anaerobic Pyrolyzer
# =============================================================================
class TERREModule(om.ExplicitComponent):
    """
    Calculates PAC biochar yield and syngas energy from solid waste pyrolysis.
    """

    def setup(self):
        # Inputs
        self.add_input('solid_waste_rate', val=0.0, units='kg/s',
                        desc='Solid hydrochar waste from FIRE module')
        self.add_input('pyrolysis_temp', val=773.15, units='K',
                        desc='Pyrolysis temperature (default 500°C)')
        self.add_input('hold_time', val=3600.0, units='s',
                        desc='Pyrolysis hold time (default 1 hour)')

        # Outputs
        self.add_output('biochar_rate', val=0.0, units='kg/s',
                         desc='PAC biochar production rate')
        self.add_output('syngas_energy', val=0.0, units='W',
                         desc='Thermal energy from syngas combustion')
        self.add_output('oc_ratio', val=0.0,
                         desc='Oxygen:Carbon atomic ratio of the biochar')
        self.add_output('pyrolysis_energy_required', val=0.0, units='W',
                         desc='Endothermic demand of the pyrolyzer itself')

        # Without declared partials every derivative is zero and the
        # optimizer stops after one iteration having changed nothing.
        self.declare_partials('*', '*', method='fd')

    def compute(self, inputs, outputs):
        # Biochar yield decreases with temperature (more volatiles driven off)
        t_celsius = inputs['pyrolysis_temp'] - 273.15
        # Empirical: yield drops from ~45% at 400°C to ~30% at 600°C
        char_yield = 0.60 - 0.00075 * t_celsius
        char_yield = max(char_yield, 0.20)

        outputs['biochar_rate'] = inputs['solid_waste_rate'] * char_yield

        # Syngas energy: volatile fraction * average HHV of syngas (~10 MJ/kg)
        volatile_rate = inputs['solid_waste_rate'] * (1.0 - char_yield)
        outputs['syngas_energy'] = volatile_rate * 10e6  # W = kg/s * J/kg

        # O:C ratio decreases with temperature (more oxygen driven off)
        outputs['oc_ratio'] = max(0.05, 0.45 - 0.0008 * t_celsius)

        # Endothermic demand, ~2 MJ per kg of feed (same figure the master
        # flowsheet uses), so eroi.py can net it off the syngas instead of
        # counting the pyrolyzer firing itself as a free output.
        outputs['pyrolysis_energy_required'] = inputs['solid_waste_rate'] * 2.0e6


# =============================================================================
# Module IV: FIRE — HTL Autoclave & Z-Scheme Fermenter
# =============================================================================
class FIREModule(om.ExplicitComponent):
    """
    Calculates bio-crude yield from HTL and ethanol yield from Z-scheme
    CO-to-alcohol fermentation.
    """

    def setup(self):
        # Inputs
        self.add_input('biomass_rate', val=0.0, units='kg/s',
                        desc='Wet algal biomass from WATER module')
        self.add_input('co2_exhaust', val=0.0, units='kg/s',
                        desc='Unabsorbed CO2 from WATER module')
        self.add_input('htl_temp', val=573.15, units='K',
                        desc='HTL operating temperature (default 300°C)')
        self.add_input('htl_pressure', val=15e6, units='Pa',
                        desc='HTL operating pressure (default 150 bar)')
        self.add_input('htl_hold_time', val=1800.0, units='s',
                        desc='HTL reaction hold time (default 30 min)')

        # Outputs
        self.add_output('biocrude_rate', val=0.0, units='kg/s',
                         desc='Heavy bio-crude output rate')
        self.add_output('biocrude_hhv', val=0.0, units='J/kg',
                         desc='Higher Heating Value of the bio-crude')
        self.add_output('ethanol_rate', val=0.0, units='kg/s',
                         desc='Ethanol production from Clostridium')
        self.add_output('solid_waste_rate', val=0.0, units='kg/s',
                         desc='Solid hydrochar waste → TERRE module')
        self.add_output('htl_energy_required', val=0.0, units='W',
                         desc='Thermal energy needed for HTL')

        # Without declared partials every derivative is zero and the
        # optimizer stops after one iteration having changed nothing.
        self.declare_partials('*', '*', method='fd')

    def compute(self, inputs, outputs):
        t_celsius = inputs['htl_temp'] - 273.15

        # Bio-crude yield: ~35% of dry biomass at 300°C, peaks around 320°C
        # Wet algae is ~85% water, so dry fraction = 0.15
        dry_biomass = inputs['biomass_rate'] * 0.15
        crude_yield_frac = 0.25 + 0.001 * (t_celsius - 250)
        crude_yield_frac = min(max(crude_yield_frac, 0.15), 0.45)

        outputs['biocrude_rate'] = dry_biomass * crude_yield_frac

        # HHV of algal bio-crude: typically 35-39 MJ/kg
        outputs['biocrude_hhv'] = (35.0 + 0.02 * (t_celsius - 250)) * 1e6

        # Solid residue (hydrochar) → TERRE
        outputs['solid_waste_rate'] = dry_biomass * (1.0 - crude_yield_frac) * 0.6

        # Z-Scheme: CO2 → CO → Ethanol via Clostridium.
        # The Wood-Ljungdahl ceiling (6 CO + 3 H2O → C2H5OH + 4 CO2, i.e.
        # 0.274 kg ethanol per kg CO) is right and is kept. What was wrong was
        # the CO SUPPLY: "~30% of exhaust CO2" had no source and the wrong
        # dimensions, and this stream was about half the MDO's exported
        # energy. CO production scales with catalyst mass and a measured
        # activity; no inventory is specified at factory scale, so this is
        # zero. photocatalysis.py gives the mass the old assumption implied.
        outputs['ethanol_rate'] = _photo.ethanol_rate_kg_s(
            PHOTOCATALYST_MASS_KG,
            PHOTOCATALYST_ACTIVITY_UMOL_G_H
            or _photo.ACTIVITY_UMOL_G_H[_photo.MOST_FAVOURABLE_KEY],
        ) if _photo.is_specified(PHOTOCATALYST_MASS_KG) else 0.0

        # Energy required: heating water from 25°C to 300°C at 150 bar
        water_mass_rate = inputs['biomass_rate'] * 0.85
        cp_water = 4200.0  # J/(kg·K)
        delta_t = t_celsius - 25.0
        outputs['htl_energy_required'] = water_mass_rate * cp_water * delta_t


# =============================================================================
# EROI Calculator — The Systemic Objective Function
# =============================================================================
class EROICalculator(om.ExplicitComponent):
    """
    Systemic EROI, using the single shared definition in eroi.py so that this
    model and idaes_master_flowsheet.py cannot disagree about what EROI means.

    Previously this component declared `sun_thermal_power` as an energy input
    and then ignored it, while the flowsheet counted absorbed solar heat as an
    energy *output*. Neither had a heat-recovery term, which is why the
    published "85% recovery -> EROI 8.5" could not be reproduced from code.
    """

    def setup(self):
        # Energy Outputs
        self.add_input('biocrude_rate', val=0.0, units='kg/s')
        self.add_input('biocrude_hhv', val=35e6, units='J/kg')
        self.add_input('ethanol_rate', val=0.0, units='kg/s')
        self.add_input('syngas_energy', val=0.0, units='W')
        self.add_input('pyrolysis_energy_required', val=0.0, units='W')

        # Energy Inputs
        self.add_input('htl_energy_required', val=0.0, units='W')
        self.add_input('heat_recovery_fraction', val=0.0,
                        desc='Economizer effectiveness, 0..1. Pass what the '
                             'heat exchanger actually achieves.')

        # Parasitic electrical loads.
        #
        # The LED load is NO LONGER an input. It was declared at 50 W, which
        # is what a WS2812B strip draws, not what the photon budget of the
        # biomass this model grows requires -- and because EROI is this
        # model's objective, a lighting load four orders of magnitude too
        # small was being handed straight to the optimizer. It is now derived
        # from biomass_rate, so it scales with the design variable that
        # drives it, which an input could never do.
        self.add_input('biomass_rate', val=0.0, units='kg/s',
                        desc='Wet biomass from WATER; the lighting load is '
                             'derived from its dry fraction')
        self.add_input('pump_power', val=LEGACY_ASSERTED_PUMP_W, units='W',
                        desc='Recirculation pump for WATER module. Still '
                             'declared: pumping is not set by the photon '
                             'budget, and no measurement of it exists here.')

        # Outputs
        self.add_output('eroi', val=0.0, desc='Systemic EROI')
        self.add_output('lighting_power', val=0.0, units='W',
                        desc='Derived from the photon budget, not declared')

        self.declare_partials('*', '*', method='fd')

    def compute(self, inputs, outputs):
        def scalar(name):
            return float(np.asarray(inputs[name]).reshape(-1)[0])

        # Lighting load from the photon budget, as the flowsheet does it:
        # mol PAR per kg dry biomass -> J via the luminaire's efficacy -> W at
        # this biomass rate. energy_carbon.py owns the three parameters.
        dry_biomass_kg_s = scalar('biomass_rate') * DRY_FRACTION_OF_WET_BIOMASS
        specific_kWh_per_kg = _carbon.specific_electricity(
            _carbon.LightingParameters())['total_kWh_per_kg']
        lighting_W = dry_biomass_kg_s * 3600.0 * specific_kWh_per_kg * 1000.0
        outputs['lighting_power'] = lighting_W

        streams = _eroi.EnergyStreams(
            biocrude_W=scalar('biocrude_rate') * scalar('biocrude_hhv'),
            ethanol_W=scalar('ethanol_rate') * ETHANOL_HHV_J_KG,
            syngas_W=scalar('syngas_energy'),
            pyrolysis_demand_W=scalar('pyrolysis_energy_required'),
            htl_thermal_demand_W=scalar('htl_energy_required'),
            parasitic_electrical_W=scalar('pump_power') + lighting_W,
        )
        recovery = float(np.clip(scalar('heat_recovery_fraction'), 0.0, 1.0))
        result = _eroi.systemic_eroi(streams, recovery)
        outputs['eroi'] = result['eroi'] if np.isfinite(result['eroi']) else 0.0


# =============================================================================
# MAIN: Build the MDO Problem & Run the Optimizer
# =============================================================================
def build_and_run(heat_recovery_fraction=None):
    """Build and run the MDO problem.

    Args:
        heat_recovery_fraction: economizer effectiveness, 0..1. Defaults to the
            effectiveness the heat-exchanger model achieves at its baseline
            design, so this model and the master flowsheet share one figure.
    """
    if heat_recovery_fraction is None:
        hx = _load_twin('04_FIRE_Simulations/heat_exchanger_model.py', 'sf_hx')
        heat_recovery_fraction = \
            hx.CounterCurrentHeatExchanger().compute()['epsilon']

    prob = om.Problem()
    model = prob.model

    # --- Add Subsystems (The Four Elements) ---
    # Every input that is set with prob.set_val() or used as a design variable
    # must be promoted, or only its subsystem path exists ('water.co2_flow_rate')
    # and the top-level name raises KeyError.
    model.add_subsystem('sun', SUNModule(), promotes=['*'])
    model.add_subsystem('water', WATERModule(),
                         promotes_inputs=['freshwater_rate', 'co2_flow_rate', 'kla',
                                          'led_frequency', 'reactor_volume',
                                          'co2_saturation_kg_m3'],
                         promotes_outputs=['biomass_rate', 'co2_absorbed', 'co2_exhaust'])
    model.add_subsystem('fire', FIREModule(),
                         promotes_inputs=['biomass_rate', 'co2_exhaust', 'htl_temp',
                                          'htl_pressure', 'htl_hold_time'],
                         promotes_outputs=['biocrude_rate', 'biocrude_hhv', 'ethanol_rate',
                                           'solid_waste_rate', 'htl_energy_required'])
    model.add_subsystem('terre', TERREModule(),
                         promotes_inputs=['solid_waste_rate', 'pyrolysis_temp', 'hold_time'],
                         promotes_outputs=['biochar_rate', 'syngas_energy', 'oc_ratio',
                                           'pyrolysis_energy_required'])
    model.add_subsystem('eroi_calc', EROICalculator(),
                         promotes_inputs=['biocrude_rate', 'biocrude_hhv', 'ethanol_rate',
                                          'syngas_energy', 'htl_energy_required',
                                          'pyrolysis_energy_required',
                                          'heat_recovery_fraction',
                                          'biomass_rate'],
                         promotes_outputs=['eroi', 'lighting_power'])

    # --- Design Variables (What the optimizer can tweak) ---
    # 'membrane_area' is NOT a design variable: freshwater_rate is unused
    # downstream, so it has zero derivative on the objective and the optimizer
    # would report a meaningless "optimum". Closing the water loop in this
    # model (as idaes_master_flowsheet.py now does) is the prerequisite.
    # ref= puts each variable near 1 for the optimizer. This is NOT cosmetic.
    # The design variables are kelvin (~573, ~773) and the objective is now
    # ~0.032 rather than ~3.4, because the lighting load is derived above. At
    # that scale SLSQP's finite-difference step on a 573 K variable changes it
    # by about one part in 1e9, which is below the model's own numerical
    # noise, so the gradient it sees is meaningless and it declares success
    # without moving. Measured: unscaled it stops at EROI 0.032206 and reports
    # "converged: yes"; scaled it reaches 0.037198, 15.5% better, at
    # htl_temp 350 C. The unscaled run was reporting a NON-OPTIMUM as an
    # optimum. See test_mdo_derived_parasitic.py.
    model.add_design_var('led_frequency', lower=5.0, upper=100.0, ref=25.0)
    model.add_design_var('htl_temp', lower=523.15, upper=623.15,
                         ref=573.15)  # 250C - 350C
    model.add_design_var('pyrolysis_temp', lower=673.15, upper=873.15,
                         ref=773.15)  # 400C - 600C

    # --- Objective: Maximize EROI ---
    # A NEGATIVE ref both maximizes and scales; ref and scaler are mutually
    # exclusive in OpenMDAO, so this replaces scaler=-1.0 rather than
    # joining it. The magnitude is the EROI this model actually reports,
    # so the optimizer sees an objective near 1.
    model.add_objective('eroi', ref=-OBJECTIVE_REFERENCE_EROI)

    # --- Constraints ---
    model.add_constraint('oc_ratio', upper=0.2,
                          ref=0.2)  # PAC must be recalcitrant

    # --- Configure the Optimizer ---
    prob.driver = om.ScipyOptimizeDriver()
    prob.driver.options['optimizer'] = 'SLSQP'
    prob.driver.options['maxiter'] = 200
    prob.driver.options['tol'] = 1e-8

    # --- Setup & Run ---
    prob.setup()

    # Set initial conditions
    prob.set_val('solar_irradiance', 800.0)  # W/m² (typical mid-latitude)
    prob.set_val('co2_flow_rate', 0.005)     # 5 g/s CO2 injection
    prob.set_val('reactor_volume', 0.100)    # 100L photobioreactor
    # kLa from the correlation, in 1/h, re-checked at the point of use. Set
    # explicitly rather than left to the input's default so that the value the
    # optimizer runs on is visibly the one kla_correlation.py returns.
    prob.set_val('kla', _kla.assert_kla_is_per_hour(KLA_PER_HOUR), units='1/h')
    # Measured effectiveness of the baseline economizer, not a target.
    prob.set_val('heat_recovery_fraction', heat_recovery_fraction)

    print("=" * 70)
    print("  SYMBIOTIC FACTORY DIGITAL TWIN — NASA OpenMDAO MDO")
    print("  Optimizing the Water-Energy-Food-Carbon (WEFC) Nexus")
    print("=" * 70)

    result = prob.run_driver()
    if hasattr(result, 'success'):
        converged = bool(result.success)
    else:
        converged = not result

    # --- Report Results ---
    print("\n" + "=" * 70)
    print("  OPTIMIZATION RESULTS")
    print("=" * 70)
    print(f"  Driver converged:        {'yes' if converged else 'NO'}")
    print(f"  Heat recovery used:      {heat_recovery_fraction*100:.1f}% (measured)")
    print(f"  kLa used:                {prob.get_val('kla', units='1/h')[0]:.2f} /h "
          f"(kla_correlation.py, {KLA_REGIME}; was "
          f"{LEGACY_ASSERTED_KLA_PER_SECOND} /s = "
          f"{LEGACY_ASSERTED_KLA_PER_SECOND * 3600:.0f} /h declared)")
    print(f"  Systemic EROI:           {prob.get_val('eroi')[0]:.2f}")
    print(f"  EROI Gate (> 3.5):       {'✅ PASS' if prob.get_val('eroi')[0] > 3.5 else '❌ FAIL'}")
    print(f"  ---")
    print(f"  Membrane Area (fixed):   {prob.get_val('membrane_area')[0]:.2f} m²  [not optimized]")
    print(f"  Optimal LED Frequency:   {prob.get_val('led_frequency')[0]:.1f} Hz")
    print(f"  Optimal HTL Temp:        {prob.get_val('htl_temp')[0] - 273.15:.1f} °C")
    print(f"  Optimal Pyrolysis Temp:  {prob.get_val('pyrolysis_temp')[0] - 273.15:.1f} °C")
    print(f"  ---")
    print(f"  Freshwater Rate:         {prob.get_val('freshwater_rate')[0]*3600:.2f} kg/hr")
    print(f"  Biomass Rate:            {prob.get_val('biomass_rate')[0]*3600:.4f} kg/hr")
    print(f"  Lighting Power:          {prob.get_val('lighting_power')[0]/1000.0:,.1f} kW "
          f"(DERIVED from the photon budget)")
    print(f"  Bio-Crude Rate:          {prob.get_val('biocrude_rate')[0]*3600:.4f} kg/hr")
    print(f"  Bio-Crude HHV:           {prob.get_val('biocrude_hhv')[0]/1e6:.1f} MJ/kg")
    print(f"  Ethanol Rate:            {prob.get_val('ethanol_rate')[0]*3600:.4f} kg/hr")
    print(f"  Biochar Rate:            {prob.get_val('biochar_rate')[0]*3600:.4f} kg/hr")
    print(f"  Biochar O:C Ratio:       {prob.get_val('oc_ratio')[0]:.3f}")
    print(f"  CO₂ Absorbed:            {prob.get_val('co2_absorbed')[0]*3600:.4f} kg/hr")
    print("=" * 70)

    # A design variable sitting on its bound is not an interior optimum: it
    # means the model wants to go further than the bound allows, which is a
    # statement about the assumptions, not a design recommendation.
    bounds = {
        'led_frequency': (5.0, 100.0, 'Hz', 1.0),
        'htl_temp': (523.15, 623.15, 'K', 1.0),
        'pyrolysis_temp': (673.15, 873.15, 'K', 1.0),
    }
    at_bound = []
    for name, (lo, hi, unit, _scale) in bounds.items():
        value = float(prob.get_val(name)[0])
        span = hi - lo
        if abs(value - lo) < 1e-3 * span:
            at_bound.append(f"{name} at its LOWER bound ({lo:g} {unit})")
        elif abs(value - hi) < 1e-3 * span:
            at_bound.append(f"{name} at its UPPER bound ({hi:g} {unit})")
    if at_bound:
        print("  ⚠️  BOUNDARY SOLUTION — not an interior optimum:")
        for line in at_bound:
            print(f"        {line}")
        # This explanation has now been wrong twice, so it is worth saying
        # plainly what each version assumed. It first read that the optimizer
        # was SUPPRESSING algal growth, true only while the Z-scheme credited
        # ethanol from the exhaust. It then read that led_frequency ran to
        # its upper bound to dilute the 150 W pump, true only while the
        # biomass still depended on the dissolved CO2 that `flash_eff` acts
        # on. Now the reactor volume sets a biological ceiling, the growth
        # term does not depend on the frequency, and led_frequency has no
        # gradient at all -- so there is nothing left for it to dilute.
        print("      What is left on a bound is thermal. The LED frequency is")
        print("      not interior: it has NO GRADIENT, because the biomass is")
        print("      now set by the growth correlation in this volume and")
        print("      that correlation does not depend on the frequency. Of")
        print("      three design variables, one is pinned, one is inert, and")
        print("      only pyrolysis_temp lands in the interior.")
        print("      The 150 W pump is now 31% of the energy input, against")
        print("      0.18% before the volume was wired in, so a large share")
        print("      of this objective turns on a load nobody measured.")
        print("=" * 70)

    return prob


if __name__ == '__main__':
    build_and_run()
