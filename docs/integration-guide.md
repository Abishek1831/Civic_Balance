# Cross-Team Integration Guide

## Member 1 — Frontend (`frontend/`)

1. Point the frontend at the running backend:
   ```bash
   NEXT_PUBLIC_API_MODE=live
   NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
   ```
2. Consume [`docs/openapi.json`](./openapi.json) for TypeScript codegen or schema validation.
3. Existing `frontend/lib/api/client.ts` paths match directly:
   - `POST /api/auth/login`, `POST /api/auth/register`, `GET /api/auth/me`
   - `GET /api/wards`, `GET /api/wards/{id}/twin`, `GET /api/catalogue`
   - `POST /api/plans/validate`, `POST /api/plans`, `PUT /api/plans/{id}`, `POST /api/plans/{id}/submit`
   - `POST /api/plans/{id}/simulate`, `POST /api/plans/{id}/score`
   - `GET /api/leaderboard?ward_id=...&sort_by=...`
   - `POST /api/decisions`, `GET /api/decision-log`
4. Demo accounts (only when `ALLOW_DEMO_SEED=true` in non-production):
   - Resident: `resident@wardwise.local`
   - Resident 2: `resident2@wardwise.local`
   - Municipal Officer: `municipal@wardwise.local`
   - Analyst: `analyst@wardwise.local`
   - Youth Council: `youth@wardwise.local`
   - Password: value of `DEMO_USER_PASSWORD` in your local `.env` (Compose default for local dev: `WardwiseDemo!2026`).
5. Note blocker `B-05`: in `frontend/lib/api/leaderboardFixtures.ts`, `plan-w01-roadpark` puts a streetlight on road tile `(8,5)`. Update to `(8,4)` when switching fully to live validation.

## Member 3 — Policy, Catalogue & Synthetic Data (`config/`, `data/`)

Replace or update these files directly via PR — backend loads them dynamically:
- `config/catalogue.yaml` (interventions, Tamil names, costs, pools, dependencies, placement rules)
- `config/parameters.yaml` (runoff coefficients, hydraulics, design events, water/waste/canopy/light constants)
- `config/rubric.yaml` (5 component weights summing to 1.0, voting caps, council response SLA, optimizer defaults)
- `data/wards.json` (5 wards + citywide budget)
- `data/sample_plans.json` (sample plans across all 5 wards)
- `data/ward_boundaries.geojson` (MultiPolygon SRID 4326)

After editing, re-run `python scripts/seed.py` (or reset the dev DB volume for updated rows).

## Member 4 — Simulation, Scoring & Optimizer (`backend/app/simulation/`, `scoring/`, `optimizer/`)

Implement the `Protocol` interfaces in `backend/app/integrations/contracts.py`:
- `SimulationAdapter.simulate(grid, plan, event, catalogue_by_id, parameters, ward_baseline) -> dict`
- `ScoringAdapter.score(plan, sim, ward, validation, rubric, catalogue_by_id, support_votes) -> dict`
- `OptimizerAdapter.optimize(req: OptimizerInput, rubric: dict) -> dict`

Plug them in via `override_adapters(simulation=..., scoring=..., optimizer=...)` in `backend/app/integrations/registry.py`. Bump `model_version` so cached simulation results invalidate cleanly!

## Member 5 — GIS & Spatial Intelligence (`backend/app/gis/`)

Implement `GISAdapter` in `backend/app/integrations/contracts.py`:
- `build_ward_grid(ward_id, center_lat, center_lng, is_synthetic)`
- `validate_plan(grid, catalogue_by_id, budget_pool, budget_limit_inr, placements)`
- `compute_fairness_metrics(wards, ward_allocations, funded_counts, submitted_counts, benefited_by_ward, high_need_threshold)`

Review PostGIS `wards.geom` (`MultiPolygon`, SRID 4326) and `plan_placements.geom` (`Point`, SRID 4326) in `backend/migrations/versions/0001_initial_schema.py` and register your adapter via `override_adapters(gis=...)`.
