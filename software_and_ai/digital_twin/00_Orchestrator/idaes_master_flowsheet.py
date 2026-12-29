"""
Symbiotic Factory — Master Flowsheet (plain Python)
======================================================
Module: 00_Orchestrator / idaes_master_flowsheet.py
License: GNU GPLv3

Mass & energy balance for the WEFC loop.

This does NOT use IDAES-PSE or Pyomo despite its former title: it is a few
hand-written classes evaluated once, in sequence. There is no equation-
oriented solver, no degrees-of-freedom analysis and no physical property
package behind any number here.

What changed in the physics fix:
  * water is now tracked as a stream, so the loop either closes or says it
    does not. The previous version passed freshwater into the cycloreactor
    and never used it, which let 4.24 kg/hr of freshwater "support" 151 kg/hr
    of wet biomass;
  * every block now reports its mass residual instead of accumulating totals
    that were never compared;
  * EROI comes from the shared definition in eroi.py and takes an explicit
    heat-recovery fraction, measured from the heat-exchanger model rather
    than assumed.

Usage: python idaes_master_flowsheet.py
"""

import importlib.util
from pathlib import Path

import numpy as np


def _load(relative_to_twin, name):
    """Import a twin module by path (the directories start with digits)."""
    twin_dir = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(name, twin_dir / relative_to_twin)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_eroi = _load("00_Orchestrator/eroi.py", "sf_eroi")
_photo = _load("00_Orchestrator/photocatalysis.py", "sf_photocatalysis")
_hx = _load("04_FIRE_Simulations/heat_exchanger_model.py", "sf_heat_exchanger")
_carbon = _load("00_Orchestrator/energy_carbon.py", "sf_energy_carbon")
_kla = _load("02_WATER_Simulations/kla_correlation.py", "sf_kla")
_nutrients = _load("02_WATER_Simulations/nutrient_recovery.py",
                   "sf_nutrient_recovery")
_chlorella = _load("05_WETWARE_Simulations/chlorella_flux.py", "sf_chlorella")

#: Fraction of the process water leaving HTL that is recovered and returned to
#: the cycloreactor. An assumption, not a measurement.
WATER_RECYCLE_FRACTION = 0.90

#: Carbon intensity of the electricity the factory draws, gCO2e/kWh. The
#: project sites itself in France, so this defaults to RTE's 2025 generation
#: average. It is a SITING choice, not a physical constant: change it and the
#: carbon verdict changes with it. See energy_carbon.py for the scenarios.
GRID_INTENSITY_GCO2E_PER_KWH = _carbon.GRID_SCENARIOS['FR_RTE_2025_PRODUCTION']

#: The parasitic electrical load WATERCycloreactor used to assert: a 150 W
#: pump plus a 50 W LED array. Kept only so the report can show what was
#: corrected, and compared against; nothing computes from it.
LEGACY_ASSERTED_PARASITIC_W = 200.0

#: Molar masses used for the element balances.
M_CO2 = 44.01
M_C = 12.011
M_H2O = 18.015
M_H2 = 2.016
M_O2 = 31.999


# =============================================================================
# Elemental Composition Constants (Mass Fractions)
# =============================================================================
ALGAE_COMPOSITION = {
    'C': 0.505, 'H': 0.073, 'O': 0.305, 'N': 0.085, 'P': 0.013, 'S': 0.005,
    'Ash': 0.014, 'moisture': 0.85  # 85% water content
}

BIOCRUDE_COMPOSITION = {
    'C': 0.73, 'H': 0.09, 'O': 0.12, 'N': 0.05, 'S': 0.01
}


# =============================================================================
# Unit Operations — Each Module as a Mass/Energy Balance Block
# =============================================================================
class UnitBlock:
    """Base class for mass/energy balance tracking."""
    def __init__(self, name):
        self.name = name
        self.mass_in = {}
        self.mass_out = {}
        self.energy_in_W = 0.0
        self.energy_out_W = 0.0


class SUNEvaporator(UnitBlock):
    """Module I: Solar evaporation of saltwater → freshwater."""

    def __init__(self, membrane_area_m2=1.0, ghi_W_m2=800.0):
        super().__init__("SUN")
        self.membrane_area = membrane_area_m2
        self.ghi = ghi_W_m2
        self.lspr_efficiency = 0.92
        self.h_vap_eff = 1250e3  # J/kg (nanoconfined)

    def compute(self):
        q_abs = self.ghi * self.membrane_area * self.lspr_efficiency
        self.energy_in_W = self.ghi * self.membrane_area
        freshwater_rate = q_abs / self.h_vap_eff  # kg/s
        # Feed needed to yield that much distillate at 3.5% salinity, and the
        # brine that leaves with the salt. Taking the reject as 3.5% of the
        # DISTILLATE instead of the difference left the block 0.12% open.
        saltwater_rate = freshwater_rate / 0.965
        salt_reject = saltwater_rate - freshwater_rate

        self.mass_in = {'saltwater': saltwater_rate}
        self.mass_out = {
            'freshwater': freshwater_rate,
            'brine_reject': salt_reject
        }
        self.energy_out_W = q_abs
        return freshwater_rate


class WATERCycloreactor(UnitBlock):
    """Module II: CO2 + Freshwater + Light → Algal Biomass."""

    #: How the culture is lit. This is a DESIGN CHOICE, not a measurement,
    #: and it decides the factory's whole energy balance, so it is a named
    #: parameter rather than an assumption buried in a number:
    #:
    #:   'LED_ELECTRIC'   the reactor is lit by the flashing LED array the
    #:                    ESP32 firmware drives. Its electricity comes from
    #:                    the photon budget in energy_carbon.py. This is what
    #:                    the project actually builds, so it is the default.
    #:   'SOLAR_DAYLIGHT' the culture is lit by daylight and draws no
    #:                    lighting electricity. Choosing this does NOT make
    #:                    the design work: the twin models no aperture, no
    #:                    diurnal cycle and no light-guiding optics, so it
    #:                    would be claiming a free photon flux it has never
    #:                    sized. It exists to make the comparison explicit.
    LIGHT_SOURCES = ('LED_ELECTRIC', 'SOLAR_DAYLIGHT')

    #: Carbon utilization efficiency: the fraction of INJECTED CO2 that ends
    #: up in biomass. The rest outgasses from the culture surface before an
    #: alga ever reaches it, and the flowsheet used to lose it silently.
    #:
    #: Measured values, all well below 1:
    #:   51 +/- 27 %  membrane carbonation, outdoor raceway at pH 8.0
    #:   78 +/- 55 %  the same at pH 8.5 -- about 3x a conventional sparger
    #:                (Algal Research, 2020)
    #:   27.86 +/- 0.63 %  CO2 nanobubbles (Li et al., Water Research
    #:                288:124714, 2026, doi:10.1016/j.watres.2025.124714)
    #:   ~40 % of inorganic carbon utilization is lost to rising pH alone,
    #:                in a modelling study
    #:
    #: 0.65 is the default: the midpoint of the membrane-carbonation band,
    #: which is the technology this design specifies. The plausible range is
    #: 0.5-0.8 and CUE_RANGE records it.
    CUE_DEFAULT = 0.65
    CUE_RANGE = (0.5, 0.8)

    #: Culture conditions the growth model is evaluated at. These are the
    #: setpoints this project declares elsewhere and not new numbers: 25 Hz
    #: is the ESP32 firmware default, 2.0 mM is the dissolved CO2 the
    #: Chlorella correlation is written around, 25 C is its own default and
    #: 2.0 g/L is the standing cell density it assumes. The LED frequency is
    #: carried for completeness: once mu is bounded, chlorella_flux.py's own
    #: output says the frequency changes nothing in that model at all.
    LED_FREQUENCY_HZ = 25.0
    CO2_CONCENTRATION_MM = 2.0
    CULTURE_TEMPERATURE_C = 25.0
    CELL_DENSITY_G_L = 2.0

    #: Henry's-law saturation of CO2 at the bubble pressure, kg/m3. The
    #: default of kla_correlation.co2_transfer_rate_kg_s, named here so the
    #: mass-transfer ceiling this block computes is traceable.
    CO2_SATURATION_KG_M3 = 1.45

    def __init__(self, volume_m3=0.1, co2_rate_kg_s=0.005,
                 light_source='LED_ELECTRIC', lighting_params=None,
                 kla_regime='NANOBUBBLE', gas_flow_m3_s=2.1e-5,
                 cross_section_m2=0.01, carbon_utilization_efficiency=None,
                 led_frequency_hz=None, co2_concentration_mM=None,
                 culture_temperature_C=None, cell_density_g_L=None):
        super().__init__("WATER")
        if volume_m3 <= 0.0:
            raise ValueError(f"volume_m3 must be positive, got {volume_m3}")
        self.volume = volume_m3
        self.co2_rate = co2_rate_kg_s
        #: Culture conditions, kept on the block so the report can show which
        #: point the growth model was evaluated at.
        self.led_frequency_hz = (self.LED_FREQUENCY_HZ
                                 if led_frequency_hz is None
                                 else float(led_frequency_hz))
        self.co2_concentration_mM = (self.CO2_CONCENTRATION_MM
                                     if co2_concentration_mM is None
                                     else float(co2_concentration_mM))
        self.culture_temperature_C = (self.CULTURE_TEMPERATURE_C
                                      if culture_temperature_C is None
                                      else float(culture_temperature_C))
        self.cell_density_g_L = (self.CELL_DENSITY_G_L
                                 if cell_density_g_L is None
                                 else float(cell_density_g_L))
        #: The growth model this block now obeys. It is the repository's own
        #: Chlorella correlation, bounded by a measured mu_max; the block
        #: does not carry a second, private growth law.
        self.growth_model = _chlorella.ChlorellaPhotosynthesisModel(
            led_frequency_hz=self.led_frequency_hz,
            co2_concentration_mM=self.co2_concentration_mM,
            temperature_C=self.culture_temperature_C)
        # WAS `self.kla = 0.05  # 1/s`, i.e. 180 /h: above every measured
        # photobioreactor value, above the coalescence plateau and above the
        # 150 /h design envelope -- and constant in gas flow, so injecting
        # ten times more CO2 changed nothing. kLa is now in 1/h and comes
        # from kla_correlation.py at the sparger's operating point.
        self.kla_regime = kla_regime
        self.kla_result = _kla.kla_per_hour(
            _kla.superficial_gas_velocity(gas_flow_m3_s, cross_section_m2),
            regime=kla_regime)
        #: Volumetric mass transfer coefficient, 1/h. NEVER 1/s.
        self.kla_per_hour = _kla.assert_kla_is_per_hour(
            self.kla_result['kla_per_hour'])

        # WAS `self.fixation_eff = 0.70`, an efficiency with no source. It is
        # now the carbon utilization efficiency, with measurements behind it
        # and an explicit outgassing stream for the complement.
        cue = (self.CUE_DEFAULT if carbon_utilization_efficiency is None
               else float(carbon_utilization_efficiency))
        low, high = self.CUE_RANGE
        if not 0.0 < cue <= 1.0:
            raise ValueError(
                f"carbon_utilization_efficiency must be in (0, 1], got {cue}")
        self.cue = cue
        #: True when the chosen CUE sits outside the measured 0.5-0.8 band.
        #: Reported, not refused: a defensible reason to leave the band is
        #: possible, but it should be visible in the output.
        self.cue_outside_measured_range = not (low <= cue <= high)
        #: Kept as an alias so nothing downstream silently reads a stale name.
        self.fixation_eff = cue
        if light_source not in self.LIGHT_SOURCES:
            raise ValueError(
                f"light_source must be one of {self.LIGHT_SOURCES}, got "
                f"{light_source!r}")
        self.light_source = light_source
        #: energy_carbon.LightingParameters: photon efficacy, yield on light
        #: and auxiliary load factor. Defaults documented in that module.
        self.lighting_params = lighting_params or _carbon.LightingParameters()

    def compute(self, freshwater_rate_kg_s, recycled_water_kg_s=0.0):
        # Injected CO2 splits three ways, and all three are now tracked:
        #   fixed      -> into biomass
        #   outgassed  -> lost from the culture surface, never reaching an
        #                 alga. This is the stream the flowsheet used to
        #                 drop: it sets the CO2 cylinder consumption and it
        #                 belongs in the site carbon balance.
        #   exhaust    -> leaves with the gas phase, to the FIRE Z-scheme
        #: Of the CO2 that is not fixed, the share that escapes to the
        #: atmosphere rather than being carried to the next unit. A modelling
        #: study attributes ~40% of the loss of inorganic carbon utilization
        #: to rising pH alone, so the bulk of the unfixed fraction outgasses.
        self.outgassing_share_of_unfixed = 0.60

        # CO2 per kg of dry biomass, from a CARBON balance rather than a
        # made-up ratio: dry algal biomass is ~50.5% carbon
        # (ALGAE_COMPOSITION above), so fixing 1 kg of CO2 yields 1/1.85 =
        # 0.54 kg of biomass. An earlier version of this block read
        # `biomass_dry = co2_fixed * 1.8`, the ratio inverted, which inflated
        # every downstream product by 3.4x.
        co2_per_dry_biomass = ALGAE_COMPOSITION['C'] * (M_CO2 / M_C)
        self.co2_per_dry_biomass = co2_per_dry_biomass

        # --- THE DECLARED VOLUME NOW COMMANDS THE BIOMASS ---
        #
        # This block used to derive the biomass from the CO2 injection alone:
        #
        #     co2_fixed   = self.co2_rate * self.cue
        #     biomass_dry = co2_fixed / co2_per_dry_biomass
        #
        # `self.volume` was stored by __init__ and never read again, so the
        # declared 100 L carried 6.3230 kg/hr of dry biomass -- 1517.5
        # g/L/day, against the 0.70 g/L/day that chlorella_flux.py prints for
        # the same culture at the same commit, and against the 0.5-2.0
        # g/L/day band that module records as measured. A factor of 2174.
        # Nothing compared the two, because the one quantity that ties a
        # productivity to a flow is the volume, and the volume was inert.
        #
        # The culture cannot exceed EITHER of two ceilings, so the biomass is
        # the lesser of them and the block records which one binds:
        #
        #   GROWTH   the biology, from the repository's own bounded Chlorella
        #            correlation, applied to THIS volume;
        #   CARBON   the carbon actually delivered to the cells, itself the
        #            lesser of what the sparger injects (times the measured
        #            carbon utilization efficiency) and what kLa can transfer
        #            across the gas-liquid interface in THIS volume -- the
        #            kLa this block already computed and, until now, only
        #            printed.
        #
        # At the design point growth binds by a wide margin, which is exactly
        # why the omission survived: the carbon supply was never the active
        # constraint, so a biomass read off the carbon supply was never
        # checked against anything.
        growth = self.growth_model.predict_biomass_yield(
            reactor_volume_L=self.volume * 1000.0,
            cell_density_g_L=self.cell_density_g_L)
        self.growth_result = growth
        #: Biological ceiling on dry biomass production, kg/s.
        self.growth_limit_kg_s = growth['total_biomass_kg_day'] / 86400.0
        #: Volumetric productivity the growth model gives, g/L/day. Reported
        #: so the number this block obeys is visible next to its own output.
        self.productivity_g_L_day = growth['productivity_g_L_day']

        #: Mass-transfer ceiling on CO2 delivery, kg/s, from kLa and THIS
        #: volume. kg CO2/s, not biomass.
        self.co2_transfer_capacity_kg_s = _kla.co2_transfer_rate_kg_s(
            self.kla_per_hour, self.volume,
            co2_saturation_kg_m3=self.CO2_SATURATION_KG_M3)
        #: CO2 that reaches the cells: what the sparger offers after the
        #: carbon utilization efficiency, capped by what kLa can transfer.
        self.co2_available_to_cells_kg_s = min(
            self.co2_rate * self.cue, self.co2_transfer_capacity_kg_s)
        #: Carbon ceiling on dry biomass production, kg/s.
        self.carbon_limit_kg_s = (self.co2_available_to_cells_kg_s
                                  / co2_per_dry_biomass)
        #: True when kLa, rather than the injection rate, sets the carbon
        #: ceiling. Reported because the two have very different remedies.
        self.transfer_limits_carbon_supply = (
            self.co2_transfer_capacity_kg_s < self.co2_rate * self.cue)

        biomass_dry = min(self.growth_limit_kg_s, self.carbon_limit_kg_s)
        #: Which ceiling the biomass is sitting on: 'GROWTH' or 'CARBON'. A
        #: model that silently takes a minimum is as opaque as one that takes
        #: the wrong branch.
        self.binding_constraint = ('GROWTH'
                                   if self.growth_limit_kg_s
                                   <= self.carbon_limit_kg_s else 'CARBON')
        #: How much headroom the non-binding ceiling has. A ratio near 1 means
        #: the design is balanced; 292 means it is not.
        self.constraint_headroom = (
            max(self.growth_limit_kg_s, self.carbon_limit_kg_s)
            / biomass_dry if biomass_dry > 0 else float('inf'))

        # CO2 fixed now FOLLOWS the biomass, instead of setting it. The
        # injection is unchanged, so everything the culture cannot use leaves
        # as outgassing and exhaust and the carbon balance still closes.
        co2_fixed = biomass_dry * co2_per_dry_biomass
        co2_unfixed = self.co2_rate - co2_fixed
        co2_outgassed = co2_unfixed * self.outgassing_share_of_unfixed
        co2_exhaust = co2_unfixed - co2_outgassed
        self.co2_outgassed = co2_outgassed
        self.co2_fixed = co2_fixed
        #: Fraction of the INJECTED CO2 that actually ends up in biomass. The
        #: CUE is now a ceiling on delivery rather than the realised figure,
        #: and at the design point the realised value is far below it.
        self.realised_carbon_utilization = (co2_fixed / self.co2_rate
                                            if self.co2_rate > 0 else 0.0)

        biomass_wet = biomass_dry / (1.0 - ALGAE_COMPOSITION['moisture'])

        # Water actually needed to carry that biomass at 85% moisture.
        self.water_demand = biomass_wet * ALGAE_COMPOSITION['moisture']
        self.water_available = freshwater_rate_kg_s + recycled_water_kg_s
        self.water_deficit = max(0.0, self.water_demand - self.water_available)
        self.water_closure = (self.water_available / self.water_demand
                              if self.water_demand > 0 else float('inf'))

        # Photosynthesis also consumes water and releases oxygen. Close the
        # hydrogen and oxygen balances explicitly instead of letting ~8 kg/hr
        # of O2 vanish:
        #   H in biomass comes from water;
        #   O released = O supplied by CO2 and H2O, minus O retained in biomass.
        h_in_biomass = biomass_dry * ALGAE_COMPOSITION['H']
        water_consumed = h_in_biomass * (M_H2O / M_H2)
        o_from_co2 = co2_fixed * (1.0 - M_C / M_CO2)
        o_from_water = water_consumed - h_in_biomass
        o_in_biomass = biomass_dry * ALGAE_COMPOSITION['O']
        o2_released = max(0.0, o_from_co2 + o_from_water - o_in_biomass)
        self.water_consumed = water_consumed
        self.o2_released = o2_released

        # Nutrient demand (Redfield ratio: C:N:P = 106:16:1).
        #
        # Redfield's 106:16:1 counts CARBON atoms, so the ratio has to be
        # applied to the carbon fixed, not to the mass of CO2 that carried
        # it. The previous two lines read
        #     n_demand = co2_fixed * (14.0 * 16) / (12.0 * 106)
        #     p_demand = co2_fixed * (31.0 * 1) / (12.0 * 106)
        # i.e. they multiplied a CO2 mass by a per-carbon ratio, which
        # overstates both demands by M_CO2/M_C = 3.664x. The error was
        # visible in this block's own output: at the design point it asked
        # for 2.0604 kg/hr of nitrogen to build 6.3230 kg/hr of dry biomass
        # that ALGAE_COMPOSITION says contains 0.5375 kg/hr of it, and the
        # surplus N and P were the whole of the -2.63% residual this block
        # reported. With the ratio applied to carbon the demand is 0.5623
        # kg N/hr -- within 5% of the composition's own figure, the two
        # being independent statements of the same stoichiometry -- and the
        # residual falls to +0.17%.
        carbon_fixed = co2_fixed * (M_C / M_CO2)
        n_demand = carbon_fixed * (14.0 * 16) / (12.0 * 106)  # kg N per kg C
        p_demand = carbon_fixed * (31.0 * 1) / (12.0 * 106)
        self.carbon_fixed = carbon_fixed

        self.mass_in = {
            'freshwater': freshwater_rate_kg_s,
            'recycled_water': recycled_water_kg_s,
            'water_DEFICIT': self.water_deficit,
            'water_photosynthesis': water_consumed,
            'CO2': self.co2_rate,
            'N_nutrient': n_demand,
            'P_nutrient': p_demand
        }
        self.mass_out = {
            'wet_biomass': biomass_wet,
            'CO2_exhaust': co2_exhaust,
            'O2_released': o2_released,
            'CO2_outgassed': co2_outgassed,
            'surplus_water': max(0.0, self.water_available - self.water_demand),
        }
        #: Why this block still does not close exactly: nitrogen and
        #: phosphorus are fed as elemental N and P, where in reality they
        #: arrive as nitrate and phosphate, which carry their own oxygen. The
        #: residual below is of that order and is reported, not hidden.
        #:
        #: This note used to cover a -2.63% residual, which was far too large
        #: for the cause it names: the real cause was the Redfield ratio
        #: applied to a CO2 mass instead of to the carbon in it, 3.664x. With
        #: that corrected the residual is +0.17%, which IS of the order this
        #: note describes -- so the note is now an explanation rather than an
        #: excuse, and it no longer prints, because the block closes.
        self.balance_note = ("N and P are fed as elements, not as nitrate and "
                             "phosphate, so this block's residual is expected")

        # --- Parasitic electrical load ---
        # This WAS `150.0 + 50.0`: a 150 W pump plus a 50 W LED array, both
        # asserted. The 50 W could not deliver the photons this block claims
        # to fix carbon with -- it was short by a factor of ~3842 -- and
        # because EROI is computed from this number, the EROI the flowsheet
        # reported (3.75) was inflated about 100x. Corrected on Xav Kal's
        # decision of 2026-12-27, accepting that the EROI gate goes red.
        #
        # The load is now DERIVED from the photon budget for the biomass this
        # block actually produces, via energy_carbon.py, so the two models
        # cannot drift apart again. energy_carbon's auxiliary load factor
        # already covers pumping, thermal regulation, control and harvesting,
        # so the old 150 W pump term is subsumed, not added: adding it would
        # double-count the pump.
        self.specific_electricity_kWh_per_kg = _carbon.specific_electricity(
            self.lighting_params)['total_kWh_per_kg']
        if self.light_source == 'SOLAR_DAYLIGHT':
            # No lighting electricity, and no aperture sized either. Reported
            # so the choice is visible in the output, never silently assumed.
            self.lighting_electrical_W = 0.0
        else:
            self.lighting_electrical_W = (
                biomass_dry * 3600.0
                * self.specific_electricity_kWh_per_kg * 1000.0)
        self.energy_in_W = self.lighting_electrical_W
        return biomass_wet, co2_exhaust, n_demand, p_demand


class FIREBiorefinery(UnitBlock):
    """Module IV: Wet Biomass → Bio-crude + Ethanol + Hydrochar."""

    def __init__(self, htl_temp_C=300.0, photocatalyst_mass_kg=None,
                 photocatalyst_activity_umol_g_h=None):
        super().__init__("FIRE")
        self.htl_temp = htl_temp_C
        self.crude_yield_frac = 0.35
        self.ethanol_yield_per_co = 0.27
        #: Photocatalyst inventory, kg. None means NOT SPECIFIED, which is the
        #: state of this project: the protocol gives 0.5 g of Ag/WO3 paint on
        #: a jar wall and no activity at all. See photocatalysis.py.
        self.photocatalyst_mass_kg = photocatalyst_mass_kg
        self.photocatalyst_activity_umol_g_h = photocatalyst_activity_umol_g_h
        #: Fold dilution the HTL liquor needs before algae will grow
        #: in it. Caps the DIRECT recycle route only; struvite is a
        #: solid and is dosed independently of it.
        self.aqueous_dilution_fold = 100.0

    def compute(self, biomass_wet_kg_s, co2_exhaust_kg_s,
                n_demand_kg_s=0.0, p_demand_kg_s=0.0):
        dry_mass = biomass_wet_kg_s * (1.0 - ALGAE_COMPOSITION['moisture'])

        # HTL Products
        biocrude = dry_mass * self.crude_yield_frac
        aqueous_phase = dry_mass * 0.40
        hydrochar = dry_mass * 0.15
        htl_gas = dry_mass * 0.10

        # Nutrient recovery from the aqueous phase.
        #
        # This was `aqueous_phase * 0.06` and `* 0.03`: two asserted
        # coefficients applied to a STREAM MASS, with a comment reading
        # "~60% N ends up in aqueous" beside a 0.06. There was no recovery
        # step at all -- the culture was credited with everything the
        # flowsheet decided was dissolved in the liquor.
        #
        # Now: partition into the aqueous phase, then RECOVER from it. The
        # closures are shares of demand, so in a steady loop the nutrient
        # entering the liquor is what the culture took up. See
        # nutrient_recovery.py; the nitrogen ceiling there is stoichiometric.
        self.n_closure, self.p_closure = _nutrients.as_built_closures(
            self.aqueous_dilution_fold)
        #: What a struvite unit WOULD buy. Reported, never credited: this
        #: design specifies no such vessel.
        self.p_closure_with_struvite = _nutrients.phosphorus_closure()
        self.n_closure_with_struvite = _nutrients.combined_nitrogen_closure(
            self.aqueous_dilution_fold, self.p_closure_with_struvite)
        p_recycled = p_demand_kg_s * self.p_closure
        n_recycled = n_demand_kg_s * self.n_closure
        self.struvite_kg_s = (p_recycled
                              * _nutrients.struvite_mass_per_kg_phosphorus())
        self.magnesium_demand_kg_s = (
            p_recycled * _nutrients.magnesium_per_kg_phosphorus())

        # Z-Scheme: CO2 → CO → Ethanol.
        # Wood-Ljungdahl: 6 CO + 3 H2O → C2H5OH + 4 CO2, i.e. per kg of CO
        # consumed, 0.274 kg ethanol, 1.048 kg CO2 back out and 0.321 kg of
        # water in. Tracking those closes the carbon side of the block.
        # WAS `co_produced = co2_exhaust_kg_s * 0.30`. That 30% had no
        # source and the wrong DIMENSIONS: CO production scales with catalyst
        # mass and a measured activity in umol/g/h, not with a fraction of the
        # exhaust, so the old form gave the same answer for half a gram of
        # paint and for a hall full of the stuff. It is now computed from the
        # inventory, which this project does not specify -- so it is zero, and
        # photocatalysis.py says at what catalyst mass it would not be.
        co_produced = _photo.co_production_rate_kg_s(
            self.photocatalyst_mass_kg,
            self.photocatalyst_activity_umol_g_h
            or _photo.ACTIVITY_UMOL_G_H[_photo.MOST_FAVOURABLE_KEY],
        ) if _photo.is_specified(self.photocatalyst_mass_kg) else 0.0
        self.photocatalyst_is_specified = _photo.is_specified(
            self.photocatalyst_mass_kg)
        co2_unconverted = co2_exhaust_kg_s - co_produced
        ethanol = co_produced * self.ethanol_yield_per_co
        co2_from_fermentation = co_produced * (4 * 44.01) / (6 * 28.01)
        water_for_fermentation = co_produced * (3 * 18.015) / (6 * 28.01)

        # Energy. This is the RAW thermal demand of heating the slurry; the
        # economizer's recovery is applied once, in eroi.py, so that it cannot
        # be double-counted here.
        water_mass = biomass_wet_kg_s * ALGAE_COMPOSITION['moisture']
        self.energy_in_W = water_mass * 4200 * (self.htl_temp - 25.0)
        biocrude_hhv = 36e6  # J/kg
        ethanol_hhv = 29.7e6
        self.biocrude_W = biocrude * biocrude_hhv
        self.ethanol_W = ethanol * ethanol_hhv
        self.energy_out_W = self.biocrude_W + self.ethanol_W

        # The process water does not vanish: it leaves with the aqueous phase
        # and most of it can be returned to the cycloreactor.
        self.water_out = water_mass
        self.water_recycled = water_mass * WATER_RECYCLE_FRACTION

        self.mass_in = {
            'wet_biomass': biomass_wet_kg_s,
            'CO2_exhaust': co2_exhaust_kg_s,
            'water_for_fermentation': water_for_fermentation,
        }
        self.mass_out = {
            'biocrude': biocrude,
            'ethanol': ethanol,
            'hydrochar': hydrochar,
            'aqueous_organics': aqueous_phase,
            'process_water': self.water_out,
            'htl_gas': htl_gas,
            'CO2_unconverted': co2_unconverted,
            'CO2_from_fermentation': co2_from_fermentation,
        }
        # Reported, but NOT added to the mass total: these nutrients are
        # dissolved inside aqueous_organics, so summing them would
        # double-count them.
        self.substreams = {'N_recycled': n_recycled, 'P_recycled': p_recycled}
        return hydrochar, n_recycled, p_recycled


class TERREPyrolyzer(UnitBlock):
    """Module III: Hydrochar → PAC Biochar + Syngas."""

    def __init__(self, pyro_temp_C=500.0):
        super().__init__("TERRE")
        self.pyro_temp = pyro_temp_C

    def compute(self, hydrochar_kg_s):
        char_yield = max(0.20, 0.60 - 0.00075 * self.pyro_temp)
        biochar = hydrochar_kg_s * char_yield
        syngas = hydrochar_kg_s * (1.0 - char_yield)

        self.mass_in = {'hydrochar': hydrochar_kg_s}
        self.mass_out = {'biochar_PAC': biochar, 'syngas': syngas}

        syngas_hhv = 10e6  # J/kg
        self.energy_in_W = hydrochar_kg_s * 2.0e6  # Endothermic demand
        self.syngas_W = syngas * syngas_hhv
        self.energy_out_W = self.syngas_W
        return biochar


# =============================================================================
# Master Flowsheet — Close the Loop
# =============================================================================
def run_master_flowsheet(heat_recovery_fraction=None, verbose=True):
    """Evaluate the loop once and return the systemic EROI.

    Args:
        heat_recovery_fraction: economizer effectiveness, 0..1. Defaults to
            the effectiveness the heat-exchanger model actually achieves at
            its baseline design, so the two models cannot disagree silently.
        verbose: print the full report.
    """
    if heat_recovery_fraction is None:
        heat_recovery_fraction = \
            _hx.CounterCurrentHeatExchanger().compute()['epsilon']

    def say(text=""):
        if verbose:
            print(text)

    say("=" * 70)
    say("  SYMBIOTIC FACTORY — MASTER FLOWSHEET (plain Python, not IDAES)")
    say("  Mass & Energy Balance of the WEFC Loop")
    say("=" * 70)

    sun  = SUNEvaporator(membrane_area_m2=2.0, ghi_W_m2=800.0)
    water = WATERCycloreactor(volume_m3=0.1, co2_rate_kg_s=0.005)
    fire = FIREBiorefinery(htl_temp_C=300.0)
    terre = TERREPyrolyzer(pyro_temp_C=500.0)

    # Execute the loop. The water recycle is a tear stream: solve it by
    # iterating to a fixed point (it converges in a handful of passes because
    # biomass production is CO2-limited, not water-limited, in this model).
    fw = sun.compute()
    recycled_water = 0.0
    for _ in range(25):
        biomass, co2_ex, n_demand, p_demand = water.compute(fw, recycled_water)
        hydrochar, n_recycled, p_recycled = fire.compute(
        biomass, co2_ex, n_demand_kg_s=n_demand, p_demand_kg_s=p_demand)
        if abs(fire.water_recycled - recycled_water) < 1e-9:
            break
        recycled_water = fire.water_recycled
    biochar = terre.compute(hydrochar)
    biomass_dry = biomass * (1.0 - ALGAE_COMPOSITION['moisture'])

    # --- Mass Balance Check ---
    say("\n  ── MASS FLOWS (kg/hr) ──")
    modules = [sun, water, fire, terre]
    residuals = {}
    for m in modules:
        m_in = sum(m.mass_in.values())
        m_out = sum(m.mass_out.values())
        residual = m_out - m_in
        scale = max(m_in, m_out, 1e-12)
        residuals[m.name] = residual / scale
        say(f"\n  [{m.name}]")
        for k, v in m.mass_in.items():
            say(f"    IN  {k:20s}: {v*3600:.4f} kg/hr")
        for k, v in m.mass_out.items():
            say(f"    OUT {k:20s}: {v*3600:.4f} kg/hr")
        for k, v in getattr(m, 'substreams', {}).items():
            say(f"    ·   {k:20s}: {v*3600:.4f} kg/hr  (within aqueous_organics)")
        verdict = "✅" if abs(residuals[m.name]) < 0.01 else "❌"
        say(f"    {verdict} residual (out-in)  : {residual*3600:+.4f} kg/hr "
            f"({residuals[m.name]*100:+.2f}%)")
        note = getattr(m, 'balance_note', None)
        if note and abs(residuals[m.name]) >= 0.01:
            say(f"      note: {note}")

    # --- Water closure ---
    say("\n  ── WATER BALANCE ──")
    say(f"    Demand (85% of wet biomass): {water.water_demand*3600:.2f} kg/hr")
    say(f"    From SUN (fresh):            {fw*3600:.2f} kg/hr")
    say(f"    From HTL (recycled, {WATER_RECYCLE_FRACTION*100:.0f}%):   "
        f"{recycled_water*3600:.2f} kg/hr")
    say(f"    Shortfall:                   {water.water_deficit*3600:.2f} kg/hr")
    say(f"    Closure:                     {water.water_closure*100:.1f}% "
        f"{'✅' if water.water_deficit <= 0 else '❌ NOT CLOSED'}")
    if water.water_deficit > 0:
        area_needed = sun.membrane_area * water.water_demand / fw * \
            (1.0 - WATER_RECYCLE_FRACTION)
        say(f"    → the ISSG membrane would need ~{area_needed:.1f} m² "
            f"(it is {sun.membrane_area:.1f} m²) just to cover make-up")

    # --- Energy / EROI, from the shared definition ---
    streams = _eroi.EnergyStreams(
        biocrude_W=fire.biocrude_W,
        ethanol_W=fire.ethanol_W,
        syngas_W=terre.syngas_W,
        pyrolysis_demand_W=terre.energy_in_W,
        htl_thermal_demand_W=fire.energy_in_W,
        parasitic_electrical_W=water.energy_in_W,
        solar_incident_W=sun.energy_in_W,
    )
    result = _eroi.systemic_eroi(streams, heat_recovery_fraction)

    say("\n  ── ENERGY BALANCE (W) ──")
    say(_eroi.format_report(result, indent="    "))

    # --- Nutrient Recycling ---
    n_closure = n_recycled / n_demand * 100 if n_demand > 0 else 0
    p_closure = p_recycled / p_demand * 100 if p_demand > 0 else 0

    say("\n  ── SUMMARY ──")
    say(f"  Systemic EROI:         {result['eroi']:.2f} "
        f"(at {heat_recovery_fraction*100:.0f}% heat recovery)")
    say(f"  EROI Gate:             "
        f"{'✅ PASS' if result['passes_gate'] else '❌ FAIL'}")
    needed = _eroi.recovery_needed_for_gate(streams)
    if needed is None:
        say(f"  → the gate is unreachable by heat recovery alone")
    else:
        say(f"  → the gate needs {needed*100:.1f}% heat recovery "
            f"(the exchanger gives {heat_recovery_fraction*100:.0f}%)")
    say(f"  N Recycling Closure:   {n_closure:.1f}%  "
        f"(struvite ceiling "
        f"{_nutrients.max_nitrogen_closure_from_struvite()*100:.2f}%)")
    say(f"  P Recycling Closure:   {p_closure:.1f}%")
    say(f"  → no nutrient recovery unit is specified; with struvite "
        f"precipitation these")
    say(f"    would be N {fire.n_closure_with_struvite*100:.1f}%, "
        f"P {fire.p_closure_with_struvite*100:.1f}%, needing "
        f"{_nutrients.magnesium_per_kg_phosphorus():.2f} kg Mg per kg P.")
    say(f"  Water Closure:         {water.water_closure*100:.1f}%")
    say(f"  Biochar production:    {biochar*3600:.4f} kg/hr")

    # --- Carbon: two currencies, never summed ---
    # Carbon FIXED in biomass is a loan: the biocrude, the ethanol and the
    # syngas are all burnt downstream, which returns it. Only the biochar is
    # a removal, and only at its permanence fraction. See energy_carbon.py.
    currencies = _carbon.carbon_currencies(
        biomass_dry_kg_s=biomass_dry,
        biochar_kg_s=biochar,
        grid_intensity_gCO2e_per_kWh=GRID_INTENSITY_GCO2E_PER_KWH)
    # --- CO2 budget: where the injected gas actually goes ---
    say("\n  \u2500\u2500 CO2 BUDGET (injected gas, three destinations) \u2500\u2500")
    say(f"    Carbon utilization eff.:   {water.cue * 100:8.1f} %  "
        f"(measured band {water.CUE_RANGE[0]*100:.0f}-"
        f"{water.CUE_RANGE[1]*100:.0f} %)")
    if water.cue_outside_measured_range:
        say("    \u26a0\ufe0f  CUE is OUTSIDE the measured band")
    say(f"    CO2 injected:              "
        f"{water.co2_rate * 3600:8.4f} kg/hr  (the cylinder)")
    say(f"    \u2192 fixed into biomass:      "
        f"{water.co2_fixed * 3600:8.4f} kg/hr  "
        f"({water.realised_carbon_utilization * 100:.3f}%, NOT the "
        f"{water.cue * 100:.0f}% CUE: the culture")
    say(f"                                               cannot use what the "
        f"CUE delivers)")
    say(f"    \u2192 outgassed to air:        "
        f"{water.co2_outgassed * 3600:8.4f} kg/hr  "
        f"({water.co2_outgassed / water.co2_rate * 100:.0f}%, lost before "
        f"any alga reaches it)")
    say(f"    \u2192 exhaust to FIRE:         "
        f"{water.mass_out['CO2_exhaust'] * 3600:8.4f} kg/hr  "
        f"({water.mass_out['CO2_exhaust'] / water.co2_rate * 100:.0f}%)")
    cylinder_per_kg = water.co2_rate / biomass_dry if biomass_dry > 0 else 0.0
    say(f"    Cylinder CO2 per kg dry:   {cylinder_per_kg:8.2f} kg/kg  "
        f"(stoichiometry alone needs "
        f"{_carbon.CO2_FIXED_PER_KG_DRY_BIOMASS:.2f})")

    say("\n  \u2500\u2500 WHAT LIMITS THIS REACTOR \u2500\u2500")
    say(f"    Declared working volume:   {water.volume * 1000.0:12.1f} L")
    say(f"    Growth ceiling (biology):  "
        f"{water.growth_limit_kg_s * 3600.0:12.6f} kg/hr dry")
    say(f"    Carbon ceiling (supply):   "
        f"{water.carbon_limit_kg_s * 3600.0:12.6f} kg/hr dry")
    say(f"    BINDING CONSTRAINT:        {water.binding_constraint:>12s}  "
        f"(the other has {water.constraint_headroom:.0f}x headroom)")
    say(f"    Volumetric productivity:   "
        f"{water.productivity_g_L_day:12.4f} g/L/day  "
        f"(measured band {_chlorella.MEASURED_PRODUCTIVITY_MIN_G_L_DAY}-"
        f"{_chlorella.MEASURED_PRODUCTIVITY_MAX_G_L_DAY})")
    say("    The volume used to be stored and never read: this block")
    say("    reported 1517.5 g/L/day in its declared 100 L, 2174x the")
    say("    0.70 g/L/day its own growth correlation gives. Every stream")
    say("    below fell by that factor when the volume was wired in.")
    say(f"    Realised CO2 utilization:  "
        f"{water.realised_carbon_utilization * 100:11.3f} %  "
        f"(the CUE of {water.cue:.2f} is now a CEILING on delivery)")

    say("\n  \u2500\u2500 CO2 MASS TRANSFER \u2500\u2500")
    say(f"    Sparger regime:            {water.kla_regime:>12s}")
    say(f"    kLa:                       {water.kla_per_hour:12.2f} /h  "
        f"({'at the coalescence plateau' if water.kla_result['is_saturated'] else 'below the plateau'})")
    say(f"    Previously ASSERTED:       "
        f"{_kla.LEGACY_ASSERTED_KLA_PER_SECOND} /s = "
        f"{_kla.LEGACY_ASSERTED_KLA_PER_SECOND * 3600:.0f} /h "
        f"\u2014 above the {_kla.KLA_CAP_PER_HOUR:.0f} /h envelope")
    if not water.kla_result['is_calibrated']:
        say("    \u274c kLa is NOT CALIBRATED on this reactor "
            "(VALIDATION_DATASET.md, point 1)")

    say("\n  \u2500\u2500 CARBON (two currencies, NOT additive) \u2500\u2500")
    say(f"    CO2 FIXED in biomass:      "
        f"{currencies['co2_fixed_kg_hr']:+8.4f} kg/hr  (a loan: returned when "
        f"the fuels burn)")
    say(f"    CO2 SEQUESTERED in biochar:"
        f"{currencies['co2_sequestered_kg_hr']:+8.4f} kg/hr  "
        f"(gross {currencies['co2_sequestered_gross_kg_hr']:.4f} x "
        f"{currencies['permanence_fraction']:.2f} permanence)")
    say(f"    CO2 EMITTED by the LEDs:   "
        f"{currencies['co2_emitted_kg_hr']:+8.4f} kg/hr  "
        f"(grid at {currencies['grid_intensity_gCO2e_per_kWh']:.1f} "
        f"gCO2e/kWh)")
    removal_verdict = ("\u2705 removal" if currencies['is_net_removal']
                       else "\u274c NET ADDITION")
    say(f"    NET REMOVAL:               "
        f"{currencies['net_removal_kg_hr']:+8.4f} kg/hr  {removal_verdict}")
    say(f"    Sequestered / fixed:       "
        f"{currencies['sequestered_over_fixed']*100:8.2f}%")
    say(f"    note: {currencies['displacement_note']}")
    say("\n  \u2500\u2500 PHOTOBIOREACTOR ELECTRICITY & CARBON (per kg dry) \u2500\u2500")
    say(_carbon.format_report(indent="    "))

    # --- Consistency: the lighting load is now DERIVED, not declared ---
    # This block used to report an open defect: WATERCycloreactor asserted a
    # 200 W parasitic load (150 W pump + 50 W LEDs) where the photon budget
    # needed ~768 kW for the biomass it claims, understating the lighting
    # term by ~3842x and inflating EROI by about 100x. It now documents the
    # FIX: the load comes from energy_carbon.py, so the two cannot disagree.
    # It is kept because the correction is the single largest change to this
    # flowsheet's conclusions, and it should not be invisible.
    required_W = (biomass_dry * 3600.0
                  * _carbon.specific_electricity(water.lighting_params)
                  ['total_kWh_per_kg'] * 1000.0)
    legacy_declared_W = LEGACY_ASSERTED_PARASITIC_W
    say("\n  \u2500\u2500 LIGHTING LOAD (derived, not declared) \u2500\u2500")
    say(f"    Light source:              {water.light_source:>12s}")
    say(f"    Specific electricity:      "
        f"{water.specific_electricity_kWh_per_kg:12.1f} kWh/kg dry "
        f"(energy_carbon.py)")
    say(f"    Parasitic load, derived:   {water.energy_in_W:12.1f} W "
        f"(for {biomass_dry*3600:.6f} kg/hr dry)")
    say(f"    Previously ASSERTED:       {legacy_declared_W:12.1f} W "
        f"(150 W pump + 50 W LEDs)")
    if water.light_source == 'SOLAR_DAYLIGHT':
        say("    \u26a0\ufe0f  daylight assumed: no lighting electricity is "
            "charged, and no")
        say("       aperture, diurnal cycle or light-guiding optic is sized "
            "anywhere in")
        say("       this twin. Treat the EROI below as unsupported, not as "
            "an improvement.")
    elif legacy_declared_W > 0:
        # The ratio of the CURRENT load to the legacy 200 W is now about 1.6,
        # and printing it would read as a 200 W assertion that was nearly
        # right. It was not: a constant cannot be a photon budget, and the
        # biomass has since fallen 2174x. The understatement is stated at the
        # biomass this flowsheet CLAIMED while the 200 W stood beside it.
        legacy_claimed_dry_kg_hr = 6.3230
        understated = (legacy_claimed_dry_kg_hr
                       * water.specific_electricity_kWh_per_kg * 1000.0
                       / legacy_declared_W)
        say(f"    \u2705 fixed: the old figure was understated "
            f"{understated:.0f}x for the "
            f"{legacy_claimed_dry_kg_hr:.4f} kg/hr dry this block then")
        say(f"       claimed; EROI fell from the 3.75 it inflated. At today's "
            f"{biomass_dry*3600:.6f} kg/hr")
        say(f"       the derived load is only "
            f"{water.energy_in_W/legacy_declared_W:.1f}x the old 200 W, which "
            f"vindicates nothing:")
        say("       the load is per kg, and the reactor is 2174x smaller "
            "than it claimed.")
    say(f"  Bio-Crude Output:      {fire.mass_out['biocrude']*3600:.4f} kg/hr")
    say(f"  Ethanol Output:        {fire.mass_out['ethanol']*3600:.4f} kg/hr")
    worst = max(abs(v) for v in residuals.values())
    say(f"  Worst mass residual:   {worst*100:.2f}% "
        f"{'✅' if worst < 0.01 else '❌ the balance does not close'}")
    say("=" * 70)

    return result['eroi']


if __name__ == '__main__':
    run_master_flowsheet()
