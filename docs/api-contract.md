# API Contract Guide — CIVIC-BALANCE · WARDWISE

The machine-readable OpenAPI 3.1 specification is exported to [`docs/openapi.json`](./openapi.json).
Frontend mock payloads (clearly marked `isMock: true`) are in [`docs/mock-fixtures.json`](./mock-fixtures.json).

Live interactive documentation (when running):
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- Raw JSON: `http://localhost:8000/openapi.json`

## Standard Error Format

Every error response uses the shape expected by `frontend/lib/api/types.ts` (`ApiErrorPayload`):

```json
{
  "code": "PLAN_GATE_FAILED",
  "message": "Total cost Rs 4.40 lakh exceeds csr budget (Rs 3.00 lakh).",
  "details": {
    "requestId": "9f1a2b3c4d5e",
    "gateFailures": ["..."]
  }
}
```

Common codes: `UNAUTHORIZED` (401), `TOKEN_EXPIRED` (401), `INVALID_TOKEN` (401), `INVALID_TOKEN_TYPE` (401), `REFRESH_TOKEN_REUSED` (401), `FORBIDDEN` (403), `PRIVILEGED_ROLE_FORBIDDEN` (403), `NOT_FOUND` (404), `PLAN_IMMUTABLE` (409), `DUPLICATE_BALLOT` (409), `DUPLICATE_APPROVAL` (409), `ILLEGAL_STATE_TRANSITION` (409), `CITY_BUDGET_EXCEEDED` (409), `WARD_BUDGET_EXCEEDED` (409), `VALIDATION_ERROR` (422), `PLAN_GATE_FAILED` (422), `REASON_REQUIRED` (422), `INSUFFICIENT_CREDITS` (422), `VOTE_CAP_EXCEEDED` (422), `RATE_LIMITED` (429).

## Endpoint Inventory

| Group | Method & Path | Auth / Role | Notes |
|-------|---------------|-------------|-------|
| Health | `GET /health`, `GET /api/health`, `GET /ready`, `GET /api/ready` | Public | DB + PostGIS status |
| Auth | `POST /api/auth/register` | Public | Forces `resident`; rejects privileged `role` with 403 |
| Auth | `POST /api/auth/login` | Public | Returns access + refresh JWTs & user |
| Auth | `POST /api/auth/refresh` | Public | Rotates refresh token; detects replay & revokes family |
| Auth | `POST /api/auth/logout` | Public | Revokes refresh token family |
| Auth | `GET /api/auth/me` | Authenticated | Current user profile |
| Wards | `GET /api/wards` | Public | All 5 synthetic wards (`WardSummary[]`) |
| Wards | `GET /api/wards/{id}` | Public | Ward detail, baseline metrics, spent budgets, GeoJSON |
| Wards | `GET /api/wards/{id}/twin` | Public | Tile grid (`WardGrid`) |
| Catalogue | `GET /api/catalogue` | Public | Filter by `category`, `pool`, `search` (EN + Tamil) |
| Plans | `POST /api/plans/validate` | Public | Stateless hard-gate & placement check |
| Plans | `POST /api/plans` | Authenticated | Creates draft; computes cost server-side |
| Plans | `GET /api/plans` | Optional auth | Visibility-filtered list + pagination headers |
| Plans | `GET /api/plans/{id}` | Optional auth | Ownership check for private/draft plans |
| Plans | `PUT /api/plans/{id}`, `PATCH /api/plans/{id}` | Owner (draft/deferred) | Increments version & recomputes hash/cost |
| Plans | `POST /api/plans/{id}/version`, `GET /api/plans/{id}/versions` | Owner / Viewer | Snapshot & history |
| Plans | `POST /api/plans/{id}/fork` | Authenticated | Forks public or own plan into a new draft |
| Plans | `POST /api/plans/{id}/validate` | Optional auth | Validates persisted plan |
| Plans | `POST /api/plans/{id}/submit` | Owner | Enforces hard gates; creates immutable version |
| Simulation | `POST /api/plans/{id}/simulate` | Optional auth | Versioned cache; supports `runAsync: true` |
| Simulation | `GET /api/plans/{id}/simulations/{sim_id}` | Optional auth | Poll async run status |
| Scoring | `POST /api/plans/{id}/score` | Optional auth | 5-component weighted `ScoreCard` |
| Leaderboard | `GET /api/leaderboard`, `GET /api/wards/{id}/leaderboard` | Public | Valid submitted plans only; `sort_by=score|cost|support`; `X-Total-Count` headers |
| Voting | `GET /api/voting/rounds` | Public | Active & historical rounds |
| Voting | `GET /api/voting/credits` | Authenticated | Balance, endorsements, credit ledger |
| Voting | `POST /api/plans/{id}/endorse` | Authenticated | Quadratic `cost = votes²`, idempotency key, `FOR UPDATE` locking |
| Optimization | `POST /api/optimization/run` | `municipal`, `analyst` | OR-Tools CP-SAT single scenario |
| Optimization | `GET /api/optimization/scenarios`, `GET /api/optimization/scenarios/{id}` | `municipal`, `analyst`, `youth_council` | Persisted scenario history |
| Optimization | `POST /api/optimization/compare` | `municipal`, `analyst` | Runs Scenarios A, B, C side-by-side |
| Decisions | `POST /api/decisions` | `municipal` | State machine + atomic budget lock + audit log |
| Decisions | `GET /api/decisions` | `municipal`, `analyst`, `youth_council` | Filtered plan decisions |
| Decisions | `GET /api/decision-log` | Public | Public-safe append-only log (no emails/phones) |
| Council | `POST /api/council/reviews` | `youth_council` | Creates review with 14-day response deadline |
| Council | `GET /api/council/reviews` | Public | Supports `unanswered_only=true`, `status`, `plan_id` |
| Council | `POST /api/council/reviews/{id}/respond` | `municipal` | Mandatory on-record response (no duplicates) |
| Projects | `GET /api/projects`, `GET /api/projects/{id}` | Public | Separates `estimated`, `planned`, `verified` impact |
| Projects | `POST /api/projects/{id}/milestones` | `municipal` | Adds milestone & rolls up spend/completion |
| Projects | `PATCH /api/projects/{id}/status` | `municipal` | Updates status & optional measured `verifiedImpact` |
| Notifications | `GET /api/notifications`, `PATCH /api/notifications/{id}/read`, `POST /api/notifications/read-all` | Authenticated | Owner-scoped read/unread + pagination |
| Comments | `POST /api/plans/{id}/comments`, `GET /api/plans/{id}/comments`, `DELETE /api/comments/{id}` | Auth (write/delete) | Full UTF-8 Tamil + English support |
| SMS | `POST /api/sms/simulate` | Public (registered phone for `ENDORSE`) | `STATUS`, `REPORT`, `ENDORSE`; explicitly labeled `isSimulated: true` |
| SMS | `GET /api/sms/logs` | `municipal`, `analyst` | Logged simulated SMS traffic |
| Analytics | `GET /api/analytics/dashboard` | Public | Budget pools, ward allocations, scenarios |
| Analytics | `GET /api/analytics/fairness` | Public | Gini, top-2 share, high-need warnings, optional GeoJSON |
| Analytics | `GET /api/analytics/impact` | Public | Strictly separates estimated vs planned vs verified |

## Pagination Headers

List endpoints returning JSON arrays (`GET /api/plans`, `GET /api/leaderboard`, `GET /api/wards/{id}/leaderboard`, `GET /api/decision-log`, `GET /api/notifications`, `GET /api/plans/{id}/comments`) preserve array compatibility with Member 1's `CivicApiClient` while emitting:
- `X-Total-Count`
- `X-Page`
- `X-Page-Size`
- `X-Total-Pages`

## Key Core Schemas

All 11 required blueprint contract models are exported with JSON examples in `docs/openapi.json`:
`WardGrid`, `InterventionCatalogueItem`, `PlanInput`, `PlanPlacement`, `ValidationResult`, `SimResult`, `ScoreCard`, `OptimizationRequest`, `OptimizationResult`, `FairnessMetrics`, `DecisionRecord`.
