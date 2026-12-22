# Assumptions, Transparency & Limitations

## What Is Real vs. Simulated
- **Real in the prototype:** Deterministic D8 flood & water-balance simulation engine, 5-component weighted scoring engine with hard gates, Google OR-Tools CP-SAT portfolio optimizer (Scenarios A/B/C, what-if, infeasibility reporting), quadratic voting ledger, approval workflow state machine, and append-only public decision log.
- **Synthetic or simulated:** All 5 ward boundaries (`data/synthetic_wards.geojson`), populations, baseline indicators, sample plans, SMS/IVR gateway (clearly labelled `SIMULATED`), and BHASHINI translation adapter (local Tamil/English fallback active).
- **Policy proposal (not software):** Legally binding power for the Youth and Future Generations Council requires a municipal charter amendment. The software enforces a **mandatory on-record municipal response** rule.

## Simulation Accuracy Limits
1. The engine is a **rule-based, physics-lite, deterministic model** — identical inputs always yield identical outputs.
2. Parameters (`config/parameters.yaml`) reference midpoint norms from **CPHEEO**, **IRC:SP:42**, **MoHUA**, and **IS 1944**, plus explicitly stated demo assumptions.
3. All outputs are labelled **simulated estimates**, never measured field outcomes. Post-approval tracking keeps `estimated`, `planned`, and `verified` values strictly separated.
4. No real DEM elevation, IMD rainfall stream, or OpenStreetMap ward data is claimed until imported and validated.

## Anti-Gaming & Sybil Limitations
- Community support is **capped at 10%** of the Plan Score.
- Quadratic voting charges `n²` voice credits per plan (budget: `100` credits/round, max `5` votes = `25` credits per plan, one ballot per round).
- **Known limitation:** The prototype uses registered accounts rather than government-grade identity verification (e.g., Aadhaar/e-KYC), so Sybil attacks are not fully eliminated in this hackathon build.
