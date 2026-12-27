# ⚠️ CRITICAL SAFETY PROTOCOLS ⚠️

The Symbiotic Factory harnesses extreme physical and chemical reactions. **The authors, maintainers, and contributors accept NO LIABILITY for injury, death, or property damage.** You are entirely responsible for your own safety.

### 1. FIRE Module: Hydrothermal Liquefaction (HTL) Pressure Risks
* **The Danger:** HTL operates at subcritical conditions ($300-350^\circ C$ and $10-25 \text{ MPa}$ / 100-250 bar). Water expands violently. If a vessel fails, it will cause a lethal BLEVE (Boiling Liquid Expanding Vapor Explosion).
* **The Protocol:** DO NOT use standard PVC, iron, or generic plumbing pipes. Use ONLY certified Grade 316L Stainless Steel or Inconel sample cylinders (e.g., Swagelok/Parker). 
* **Mandatory Hardware:** You MUST install a mechanical Burst Disk and a Pressure Relief Valve (PRV) rated appropriately. NEVER fill the reactor past 60% capacity with wet algae to allow for thermal expansion.

### 2. FIRE Module: Carbon Monoxide (CO) Generation — **BUILD WITHDRAWN**
* **The Danger:** The $Ag/WO_3$ photocatalytic reaction reduces $CO_2$ to Carbon Monoxide (CO). CO is odorless, colorless, tasteless, causes no warning irritation, and kills at 400–800 ppm in a few hours. In this process it is the **intermediate, not a by-product**: the chain consists of making CO, circulating it, and recycling the unconsumed gas.
* **The Protocol:** **Do not build or operate it.** The home-build assembly protocol is withdrawn — see [Z_Scheme_Photocatalyst_Synthesis.md](04_FIRE_Biorefinery/wetware_chemistry/Z_Scheme_Photocatalyst_Synthesis.md) §1 for the full reasoning, and §5 for three experiments that keep the idea without making CO.
* **On the previous instruction:** this section used to read "You MUST have an active residential CO detector placed directly next to the bioreactor". A detector is **necessary and not sufficient**. It is the right instrument for a process that might leak; it is not a control for a process whose purpose is to generate the gas continuously. A domestic alarm typically sounds at 50 ppm after an hour, is designed for an intermittent appliance fault, and tells you only that you are already in it. CO/H₂ mixtures are also flammable (LEL 12.5% and 4%), and neither a mason jar nor silicone aquarium tubing is rated for a combustible gas.

### 3. Biological Safety & Wetware
* **The Danger:** Contamination of bacterial cultures (*Clostridium*) or toxic algal blooms.
* **The Protocol:** Sterilize all bioreactors (bidons/jerrycans) with bleach solutions or pressure cookers before use. Use a DIY glove-box for inoculations. Dispose of unwanted biological material by boiling or treating with 10% bleach before pouring down the drain. Do not release engineered or non-native strains into local waterways.
