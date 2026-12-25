# Member 2 Handoff — Backend, Database & Workflow

## Quick Start (Fresh Clone)

```bash
cp .env.example .env
# Edit .env with a strong JWT_SECRET_KEY (min 32 chars) and local DEMO_USER_PASSWORD
docker compose up --build
```

Services started:
- PostgreSQL 16 + PostGIS 3.4 on `localhost:5432` (with healthcheck)
- FastAPI backend on `http://localhost:8000` (auto-runs `alembic upgrade head` + idempotent `scripts/seed.py`)
- Swagger UI: `http://localhost:8000/docs`

## Demo Workflow (10-Step Blueprint Flow)

1. `GET /api/wards` and `GET /api/wards/ward-01/twin` — inspect synthetic Ward 01 lowland basin.
2. `POST /api/auth/login` as `resident@wardwise.local` — obtain JWT bearer token.
3. `POST /api/plans/validate` and `POST /api/plans` — build a storm-drain + bio-swale plan within ₹12 lakh ward budget.
4. `POST /api/plans/{id}/submit` — lock immutable submitted version after hard gates pass.
5. `POST /api/plans/{id}/simulate` and `POST /api/plans/{id}/score` — run Storm Test (cached by versioned plan hash) & get 5-component `ScoreCard`.
6. `GET /api/leaderboard?ward_id=ward-01&sort_by=score` — compare ranked eligible plans.
7. `POST /api/plans/{id}/endorse` — cast quadratic votes (`cost = votes²`) with `idempotencyKey`.
8. Login as `youth@wardwise.local` → `POST /api/council/reviews`; login as `municipal@wardwise.local` → `POST /api/council/reviews/{id}/respond`.
9. Login as `analyst@wardwise.local` → `POST /api/optimization/compare` — compare Scenarios A (Popularity), B (Need), and C (Balanced WARDWISE) inside ₹50 lakh.
10. Login as `municipal@wardwise.local` → `POST /api/decisions` (with mandatory reason) → verify `GET /api/decision-log`, `GET /api/projects`, `GET /api/analytics/fairness`, and `GET /api/notifications`.

## Outstanding Coordination Items

See [`BLOCKERS.md`](../BLOCKERS.md) for pending Member 3/4/5 module handoffs and Docker/PostGIS local runtime verification status.
