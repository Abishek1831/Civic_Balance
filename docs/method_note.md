# Method Note: Simulation, Scoring & WARDWISE Optimizer

## 1. Flood Simulation (`backend/app/simulation/flood.py`)
- **Rainfall excess:** `excess_mm_hr = design_rainfall_mm_hr * runoff_coefficient(land_use)`.
- **D8 flow routing:** Each tile routes `d8_flow_fraction` (default `0.45`) of excess water downhill to its steepest 8-direction neighbor over `T = 8` discrete time steps (`dt = 7.5 min`).
- **Intervention effect:** Placed `storm_drain` and `bio_swale` tiles remove water up to their capacity (`mm/hr`) per step within their effect radius. Adding a drain strictly reduces or maintains peak depth everywhere (**monotonicity invariant**).
- **Output:** Down-sampled depth frames for the Storm Test replay, peak/final water depth, flooded tile count, and estimated households flooded.

## 2. Water Balance (`backend/app/simulation/water.py`)
- Daily demand = `population * 135 LPCD` (CPHEEO norm) over a `14`-day dry spell.
- Rainwater tanks add storage (`25,000 L` each); percolation pits add daily groundwater recharge (`8,000 L/day * 0.65` capture efficiency).
- Outputs `shortage_days` and `households_short_of_water`.

## 3. Plan Score (`backend/app/scoring/scorer.py`)
$$\text{PlanScore} = 0.35 \cdot \text{Impact} + 0.25 \cdot \text{Feasibility} + 0.20 \cdot \text{Equity} + 0.10 \cdot \text{Environment} + 0.10 \cdot \text{Support}$$
Hard gates (budget limit, legal placement, dependencies met) block submission when failed.

## 4. OR-Tools CP-SAT Portfolio Optimizer (`backend/app/optimizer/portfolio.py`)
- **Decision variable:** Binary `x_p ∈ {0, 1}` per candidate plan `p`.
- **Constraints:** Total cost `≤ budget_inr` (integer rupees), at most one plan per ward (`Σ_{p ∈ w} x_p ≤ 1`), minimum funded count among high-need wards, optional builder capacity cap.
- **Scenarios:**
  - `A_popularity`: Maximize `Σ support_votes * x_p`
  - `B_need`: Maximize `Σ (need_index * impact_score) * x_p`
  - `C_balanced`: Maximize weighted blend of Plan Score, need, environment, and fairness coverage with high-need floor.
- **Infeasibility report:** When no feasible portfolio exists, the solver diagnoses the exact conflicting constraint (e.g., budget below minimum required for high-need coverage floor) and suggests corrective actions.
