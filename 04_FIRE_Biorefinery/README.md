# 🔥 Module IV: FIRE (Subcritical HTL & Photocatalytic Fermentation)

**Objective:** Direct conversion of wet algal waste into high-density drop-in biofuel without the massive thermodynamic penalty of drying, alongside the synthesis of extreme-efficiency bio-alcohols.

Standard biofuel extraction requires boiling off the 85% water content of harvested algae. This invokes the latent heat of vaporization penalty, utterly destroying the Energy Return on Investment (EROI). This module utilizes thermodynamic hacks to keep the water liquid while simultaneously altering its dielectric constant to act as an organic solvent. 

## The Hardware: Solid Stream Processing (HTL) 🛠️

The FIRE module actually operates in two strictly separated streams to maximize carbon capture. 

**Stream 1 (The Solid/Lipid Stream):** Wet algae is crushed under immense pressure ($\approx 150\text{ bar}$) and heat ($300^\circ\text{C}$) in a process known as Subcritical Hydrothermal Liquefaction (HTL). By holding the water in a subcritical phase, its dielectric constant drops from $\varepsilon_r \approx 80$ to $\varepsilon_r \approx 20$. The water begins acting like a non-polar solvent (e.g., acetone or benzene), causing the long-chain algal biopolymers to instantly depolymerize into a heavy, energy-dense bio-crude.

### 👉 [Click here for the HTL Micro-Autoclave Specs & Assembly Guide](hardware/HTL_MicroAutoclave_Specs.md)
*⚠️ WARNING: HTL generates lethal internal pressures. This guide details the strict Swagelok/Parker instrumentation Grade 316L Stainless Steel requirements and the mandatory pressure-relief safety implementations needed to prevent thermal explosions. Standard plumbing equipment will violently rupture under these conditions.*

## The Wetware: Gas Stream Processing (Z-Scheme Symbiosis) 🧪

> [!CAUTION]
> **The gas-stream build described below is withdrawn.** Carbon monoxide is the
> intermediate of this route, not a by-product: the chain makes CO, circulates
> it and recycles it. The scientific content is kept and corrected; the
> home-build assembly is not. See
> [Z_Scheme_Photocatalyst_Synthesis.md](wetware_chemistry/Z_Scheme_Photocatalyst_Synthesis.md)
> §1 for why, and §5 for three experiments that keep the coupling idea without
> making CO.

**Stream 2 (The Gas Stream) — as originally designed:** The WATER module isn't 100% efficient. Unused $CO_2$ that bubbles out of the top of the cycloreactors was to be routed into a glass jar coated in a **synthesized $Ag/WO_3$ Z-Scheme Photocatalyst**. Under sunlight, the catalyst strips oxygen from the $CO_2$, converting it into **Carbon Monoxide (CO)**; that CO was then to be bubbled into a dark fermentation tank where *Clostridium autoethanogenum* converts it to ethanol or butanol via the Wood-Ljungdahl pathway.

The chemistry is real and the route is run industrially on steel-mill off-gas. What does not transpose is the scale: at the 0.5 g of catalyst this protocol specified, the output is between 0.1 and 90 mg of ethanol per day depending on the catalyst's activity — unmeasurable without laboratory analytics — while the process maintains continuous CO production in an occupied space. That ratio is what withdraws the build, not the principle.

### 👉 [Z-Scheme Photocatalyst Synthesis Protocol (revised)](wetware_chemistry/Z_Scheme_Photocatalyst_Synthesis.md)

The revised document keeps the literature review and the synthesis of the catalyst **as an object of measurement**, and withdraws the reactor coating and gas plumbing.
