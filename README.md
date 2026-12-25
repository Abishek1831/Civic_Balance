# CIVIC-BALANCE · WARDWISE

**Community Builder** — Team GoodFellas (`HED8-THK-04`, Track: RE:THINK, RE:IMAGINE 2026)

Residents design their own ward in a game-style interface. A deterministic community simulation tests every plan, a transparent 0–100 score ranks it, the **WARDWISE** OR-Tools optimizer picks the best portfolio across wards under fairness constraints, and the municipality approves with mandatory written reasons recorded in an append-only decision log.

> **Demo data note:** All ward geometries, populations, costs, and SMS/BHASHINI integrations are clearly labelled **synthetic/simulated**. Real in the prototype: simulation engine, scoring engine, OR-Tools optimizer, quadratic voting ledger, approval workflow, and append-only decision log.

## Repository Structure

```text
Civic_Balance/
├── frontend/                     # Member 1: Next.js 16 + PixiJS + Leaflet + Playwright E2E
│   └── lib/api/adapters.ts       # Typed adapter mapping FastAPI snake_case <-> UI contracts
├── backend/                      # Members 2, 4, 5: FastAPI, SQLAlchemy/Alembic, engines, tests
│   ├── alembic.ini               # Alembic migration configuration
│   ├── alembic/                  # 16 relational ORM tables (+2 PostGIS tables in schema_postgis.sql)
│   └── app/
│       ├── simulation/           # Member 4: D8 flood + daily water-balance engines (LRU cached)
│       ├── scoring/              # Member 4: 5-component rubric scorer + hard gates
│       ├── optimizer/            # Member 4: OR-Tools CP-SAT Scenarios A/B/C + what-if
│       ├── explain/              # Member 4: Explainability + rule-based Tamil/English AI fallback
│       ├── gis/                  # Member 5: Tile-grid builder, validity, coverage, fairness
│       └── routers/              # Member 2: Full REST API matching Blueprint Section 10
├── config/                       # Member 3: catalogue.yaml, parameters.yaml, rubric.yaml
├── data/                         # Members 3 & 5: Synthetic 5-ward GeoJSON, plans, hand-calc tests
├── docs/                         # Governance, fairness, method note, demo script, UAT checklist
├── frontend_patches/             # Ready-to-apply fixes for existing frontend/ files (applied)
├── docker-compose.yml            # PostGIS + FastAPI + Next.js full stack
└── .env.example                  # Safe environment template (no secrets)
```

## Quickstart (Option A — Full Stack with Docker Compose)

```bash
cp .env.example .env
docker compose up --build
```

- **Frontend:** http://localhost:3000 (with `NEXT_PUBLIC_API_MODE=live`)
- **Backend API & Swagger Docs:** http://localhost:8000/docs
- **PostgreSQL + PostGIS:** `localhost:5432`

## Quickstart (Option B — Zero-Docker Local Mode)

```bash
# Backend (uses built-in in-memory store seeded from data/ and config/)
pip install -r backend/requirements.txt
STORAGE_MODE=memory uvicorn backend.app.main:app --reload --port 8000

# Frontend (in another terminal)
cd frontend && pnpm install
NEXT_PUBLIC_API_MODE=live NEXT_PUBLIC_API_BASE_URL=http://localhost:8000 pnpm dev
```

## Running Tests

```bash
# Backend unit, GIS, optimizer, scoring, and API tests
python3 -m unittest discover -s backend/tests -v

# Frontend E2E tests (Playwright)
cd frontend && pnpm test:e2e
```

## Demo Accounts (Seeded Synthetic Users)

| Role | Email | Password |
|---|---|---|
| Resident | `resident@wardwise.local` | `demo1234` |
| Municipal Officer | `municipal@wardwise.local` | `demo1234` |
| Analyst | `analyst@wardwise.local` | `demo1234` |
| Youth Council | `youth@wardwise.local` | `demo1234` |
