# Fairness Metric Definitions

Fairness in **CIVIC-BALANCE** means **matching documented infrastructure need**, not dividing rupees equally across every ward. Vulnerability uses **service and infrastructure access indicators only** — never caste, religion, or similar sensitive attributes.

## Metrics
1. **Need-Coverage Ratio (per ward):**
   $$\text{NCR}_w = \frac{\text{spend share}_w}{\text{need share}_w}$$
   Values near `1.0` indicate spending proportional to documented need. Values `< 0.5` in a high-need ward trigger an **Underfunded High-Need Ward** warning.

2. **Gini of Coverage (across wards):**
   Standard Gini coefficient over normalized post-plan service coverage values (`0.0` = perfectly equal coverage, `1.0` = concentrated in one ward).

3. **Top-2 Spend Share:**
   $$\text{Top2Share} = \frac{\text{spend}_{(1)} + \text{spend}_{(2)}}{\sum_w \text{spend}_w}$$
   Triggers a **Concentration Warning** if `> 0.65` (over 65% of city budget spent in just two wards).

4. **Unfunded High-Need Wards:**
   Count and IDs of wards marked `is_high_need = true` that have zero funded plans in the selected scenario.

5. **Popularity–Need Gap Warning:**
   Flags when the selected portfolio funds a low-need high-vote ward ahead of an unfunded high-need ward.
