# Validation dataset — the measurements this twin is waiting for

**Status: EMPTY.** Not one point below has been measured. Every correlation
in this digital twin is anchored to someone else's reactor, and the modules
that depend on these points report themselves `NOT CALIBRATED` rather than
returning a number as if it were validated.

This file is the contract. A row stays empty until somebody measures it. When
a row is filled, the corresponding `is_calibrated()` in the module becomes
true and the twin stops disclaiming that correlation — and only that one.

| # | Quantity | Units | Method | Measured | Module that waits |
|---|---|---|---|---|---|
| 1 | Volumetric mass transfer coefficient, kLa | 1/h | Dynamic gassing-out | *(empty)* | `02_WATER_Simulations/kla_correlation.py` |
| 2 | Photon flux density at the reactor **wall** | µmol·m⁻²·s⁻¹ | Quantum sensor at the inner wall surface | *(empty)* | `00_Orchestrator/energy_carbon.py` |
| 3 | Photon flux density at the reactor **centre** | µmol·m⁻²·s⁻¹ | Quantum sensor on the axis, same run | *(empty)* | `00_Orchestrator/energy_carbon.py` |
| 4 | Trichome length distribution | µm | Calibrated micrographs, n ≥ 200 filaments | *(empty)* | `02_WATER_Simulations/hydrodynamic_stress.py` |
| 5 | Dry weight | g·L⁻¹ | Filter, rinse, 105 °C to constant mass | *(empty)* | `05_WETWARE_Simulations/chlorella_flux.py` |
| 6 | CO₂ cylinder mass loss | kg·h⁻¹ | Gravimetric, cylinder on a balance over ≥ 6 h | *(empty)* | `00_Orchestrator/idaes_master_flowsheet.py` |
| 7 | **Phosphorus partition** into the HTL aqueous phase | % of feed P | ICP-OES on feed, biocrude, hydrochar and liquor; close the balance | *(empty)* | `02_WATER_Simulations/nutrient_recovery.py` |
| 8 | Nitrogen partition into the HTL aqueous phase | % of feed N | Kjeldahl or elemental analyser on the same four streams | *(empty)* | `02_WATER_Simulations/nutrient_recovery.py` |
| 9 | Struvite phosphorus recovery on THIS liquor | % of aqueous P | Mg dosing to pH 9-10, filter, weigh and assay the solid | *(empty)* | `02_WATER_Simulations/nutrient_recovery.py` |
| 10 | Dilution at which the culture grows in the liquor | fold | Growth-rate series against dilution, to no-growth | *(empty)* | `02_WATER_Simulations/nutrient_recovery.py` |
| 11 | Sodium and sulphate accumulation per loop cycle | g/L per cycle | Ion chromatography over repeated cycles | *(empty)* | `02_WATER_Simulations/nutrient_recovery.py` |
| 12 | Char **organic** carbon, Corg, and the molar **H:Corg** | wt% daf, and mol/mol | Acid treatment to drive off carbonates, then ultimate analysis on the residue | *(empty)* | `03_TERRE_Simulations/pyrolysis_kinetics.py` |
| 13 | Char inorganic (carbonate) carbon | wt% of total C | By difference against total carbon, same run as row 7 | *(empty)* | `00_Orchestrator/energy_carbon.py` |

## Why each one, and what it settles

### 1. kLa by dynamic gassing-out — `1/h`
Strip the dissolved gas with nitrogen until the probe reads zero, switch to
the CO₂ sparger, and fit `ln((C* − C)/(C* − C₀))` against time; the slope is
−kLa. Report the probe's own response time: if it is not at least five times
faster than 1/kLa, the fit measures the probe.

**Settles:** whether the sparger reaches the 10–19 /h the literature measures,
and where this reactor sits against the Ug ≈ 4.2 × 10⁻³ m/s coalescence
plateau. The twin currently has no measured point at all, and the constant it
replaced — `0.05 "1/s"` = 180 /h — was above every published value.

### 2 & 3. Photon flux density at the wall and at the centre — `µmol·m⁻²·s⁻¹`
Same lamp setting, same culture density, same run. Two numbers, not one: the
**ratio** is the quantity that matters.

**Settles:** the light gradient, which is the single largest unknown in the
energy balance. The twin assumes a yield on light of 1.0 g·mol⁻¹ against a
theoretical 1.5–1.8, and the gap is mostly this gradient. It also settles
whether the fixture's catalogue efficacy (3.2 µmol·J⁻¹) survives contact with
the reactor's optics — the carbon balance turns on 17 % of specific
electricity on the French grid, which is well inside the error this
measurement would remove.

### 4. Trichome length distribution — `µm`
Calibrated micrographs of a representative sample, at least 200 filaments,
reported as a distribution and not a mean. The mean alone cannot answer the
question, because breakage acts on the long tail.

**Settles:** the shear question, which is currently **undecidable** and has no
published answer. There is no critical shear stress in pascals for
*Arthrospira platensis* anywhere in the literature, and the criterion in
pascals is ill-posed for a filament: the trichome's diameter tolerates
~247 W·kg⁻¹ and its length ~1.2 × 10⁻⁴ W·kg⁻¹, six orders of magnitude apart.
Only the measured length distribution, compared against the Kolmogorov length
at the real pump power, decides it. **`check_gates.py` fails while this row is
empty.**

### 5. Dry weight — `g·L⁻¹`
Filter a known volume onto a pre-weighed membrane, rinse with ammonium
formate to remove salts without lysing cells, dry at 105 °C to constant mass.
Report the blank.

**Settles:** the productivity the growth model predicts. With µ bounded, the
model now returns 0.70 g·L⁻¹·d⁻¹, inside the measured 0.5–2 band — but being
in band is not being calibrated, and the *shape* of that curve against LED
frequency is still fitted to nothing. This is also the only way to settle the
25 Hz setpoint, which the correlation now says is no better and no worse than
any other frequency.

### 6. CO₂ cylinder mass loss — `kg·h⁻¹`
Cylinder on a balance, logged over at least six hours of steady operation, so
that the integrated loss is large against the balance's drift.

**Settles:** the carbon utilization efficiency, and with it the site carbon
balance. The twin assumes CUE = 0.65 from membrane-carbonation measurements
(0.5–0.8) and predicts **2.85 kg of bottled CO₂ per kg of dry biomass** where
stoichiometry alone needs 1.83 — a 56 % overhead. Weighing the cylinder is
the direct measurement of that number, and it is the cheapest row in this
table.

### Rows 7 to 11: the nutrient loop

Row 7 is the one that decides a published claim. The project
publishes 88.6% phosphorus closure. Closure is partition x recovery, so at
the best published recovery (92.8%, and that from spent coffee grounds rather
than algal liquor) the claim needs **95.5%** of the feed's phosphorus to
reach the liquor — against the 80% a 2025 review gives for nutrients
generally. Phosphorus does partition strongly, so this is not settled against
the claim; it is unmeasured, and the claim has no partition figure behind it
at all. One ICP-OES balance closes the question.

No measurement can rescue the nitrogen claim. Struvite is MgNH4PO4.6H2O, one
nitrogen per phosphorus, and the culture wants sixteen per Redfield. Recovery
of phosphorus as struvite therefore returns at most **6.25%** of the nitrogen
demand whatever any of these rows says. The published 24.5% is 3.9x that.
Reaching it needs a nitrogen-specific route this design does not have.

Row 11 is what stops any of it running closed indefinitely: sodium and
sulphate are not consumed by the culture and accumulate cycle on cycle, so a
purge is required and the purge carries nutrients out with it.

### Rows 12 and 13: the ratio every framework actually asks for

The twin reports H:C against **total** carbon, because the source paper
reports ultimate analysis and no carbonate determination. Every permanence
framework specifies H:C of the **organic** carbon. These are not the same
number, and the direction of the difference is known without measuring it:

    Corg <= Ctotal   =>   H:Corg >= H:C

so a total-carbon ratio **understates** H:Corg and is therefore optimistic
about permanence. For a macroalgal char this is not a rounding concern: Ulva
is a high-ash feedstock, and ash is exactly what carries inorganic carbon.
How much is unmeasured, so the size of the optimism is unknown.

Until row 12 is filled, `hc_org_ratio()` returns `None` rather than
the total-carbon figure, and `carbon_currencies()` claims a permanence
fraction of **0.0**. The 0.5 it used to claim was the lower of two H:Corg
bands that this char, at H:C 1.012, is above both of — not a conservative
choice but a band the sample never reaches — and attributed to a framework
that could not be identified against its primary source.

Filling these rows cannot make the net CO2 gate pass on its own: withdrawing
the claimed removal moved the net the wrong way, and restoring a defensible
one would at most move it back.

## How the twin uses this file

Each module exposes `is_calibrated()`, which is `False` while its rows are
empty, and prints `NOT CALIBRATED` in its own report. Nothing is silently
treated as validated, and filling one row does not make any other module
claim calibration.

Filling a row means: add the value and its uncertainty to the table, cite the
run, and set that module's calibration source. It does **not** mean relaxing
a design gate. The gates are measurements of the design, not of this file.
