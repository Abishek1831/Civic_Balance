# CIVIC-BALANCE · WardWise

GoodFellas' **RE:IMAGINE 2026** project for **HED8-THK-04** (Track: RE:THINK — *Decisions That Include Everyone*).

Residents design their own ward in a game-style interface (**Community Builder**), a deterministic simulation tests every plan, a transparent 5-component score ranks it, quadratic voting prevents loud voices from dominating, Google OR-Tools optimizes portfolios across five wards inside a fixed budget, and municipal officers record decisions with mandatory written reasons in an append-only public decision log.

> **Synthetic Data Notice:** All wards, tile grids, budgets (₹50 lakh municipal + ₹12.5 lakh CSR pool), plans, and simulation indicators are synthetic demo data (`isSynthetic: true` / `isSimulatedEstimate: true`). The SMS gateway is a labeled simulator (`isSimulated: true`).

## Repository Layout

| Path | Owner | Description |
|------|-------|-------------|
| `frontend/` | Member 1 | Next.js 16 + TypeScript + Tailwind + PixiJS ward twin + Playwright E2E |
| `backend/` | Member 2 | FastAPI + Pydantic v2 + SQLAlchemy 2.0 + PostgreSQL/PostGIS + Alembic + pytest |
| `backend/app/simulation/`, `scoring/`, `optimizer/` | Member 4 boundary | Deterministic simulation, 5-component scoring, OR-Tools CP-SAT optimizer (M2 reference adapters awaiting M4 sign-off) |
| `backend/app/gis/` | Member 5 boundary | Ward grid builder, placement rules, spatial fairness metrics (M2 reference adapter awaiting M5 sign-off) |
| `config/`, `data/` | Member 3 boundary | Bootstrap `catalogue.yaml`, `parameters.yaml`, `rubric.yaml`, `wards.json`, `sample_plans.json`, `ward_boundaries.geojson` |
| `docs/` | All | OpenAPI spec, mock fixtures, architecture, API, DB ER diagram, security, testing & handoff docs |

## Quick Start (Backend with Docker Compose)

```bash
cp .env.example .env
# Set a strong JWT_SECRET_KEY (min 32 chars) and local DEMO_USER_PASSWORD in .env
docker compose up --build
```

- API base URL: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- Health / Readiness: `http://localhost:8000/health` and `http://localhost:8000/ready`

## Local Development (Without Docker)

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate   # or: source .venv/bin/activate
pip install -r requirements-dev.txt
python scripts/export_openapi.py
pytest -v --cov=app
ruff check app tests scripts migrations
```

## Documentation

- [`docs/api-contract.md`](./docs/api-contract.md) & [`docs/openapi.json`](./docs/openapi.json)
- [`docs/backend-architecture.md`](./docs/backend-architecture.md)
- [`docs/database-design.md`](./docs/database-design.md)
- [`docs/security.md`](./docs/security.md)
- [`docs/integration-guide.md`](./docs/integration-guide.md)
- [`docs/testing.md`](./docs/testing.md)
- [`docs/member-2-handoff.md`](./docs/member-2-handoff.md)
- [`BLOCKERS.md`](./BLOCKERS.md)

## Branch Strategy

- `main`: always working
- `dev`: integration (PR reviewed by Member 1 + module owner)
- Feature branches (e.g., `feat/m2-backend`) for active module work
