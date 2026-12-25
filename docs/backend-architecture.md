# Backend Architecture — CIVIC-BALANCE · WARDWISE

Owner: **Member 2 (Backend, Database & Workflow)**

## High-Level System Architecture

```mermaid
flowchart LR
    UI["Next.js Frontend (Member 1)"] -->|REST + JWT Bearer| API["FastAPI Backend (Member 2)"]
    SMS["SMS Simulator Endpoint"] --> API

    subgraph Backend ["backend/app/"]
        API --> MW["Middleware: CORS, Request-ID, Security Headers, Rate Limiter"]
        MW --> ROUTERS["API Routers (auth, wards, plans, voting, optimization, decisions, governance, participation, analytics)"]
        ROUTERS --> SVC["Domain Services (workflow, voting, audit, notifications, plan_utils)"]
        ROUTERS --> INT["Typed Adapter Registry (integrations/registry.py)"]
        INT --> GIS["GIS Adapter (Member 5 boundary)"]
        INT --> SIM["Simulation Engine (Member 4 boundary)"]
        INT --> SCR["Scoring Engine (Member 4 boundary)"]
        INT --> OPT["OR-Tools Optimizer (Member 4 boundary)"]
        SVC --> ORM["SQLAlchemy 2.0 ORM"]
        ROUTERS --> CFG["config/*.yaml & data/* (Member 3 boundary)"]
    end

    ORM --> DB[("PostgreSQL 16 + PostGIS 3.4")]
```

## Module Layout

| Folder | Responsibility | Owner |
|--------|----------------|-------|
| `backend/app/core/` | Settings (`pydantic-settings`), DB sessions, JSON structured logging, centralized errors, YAML/JSON loader | Member 2 |
| `backend/app/security/` | Argon2 password hashing (`pwdlib`), JWT access/refresh tokens, RBAC dependencies, SlowAPI rate limiter | Member 2 |
| `backend/app/models/` | Normalized SQLAlchemy 2.0 models (23 tables), check constraints, indexes, ORM append-only hooks | Member 2 |
| `backend/app/schemas/` | Pydantic v2 `CamelModel` contracts matching `frontend/lib/api/types.ts` | Member 2 |
| `backend/app/services/` | Workflow state machine, transactional quadratic voting ledger, audit log, notifications, canonical plan hashing | Member 2 |
| `backend/app/api/` | FastAPI route modules grouped by domain | Member 2 |
| `backend/app/integrations/` | Typed `Protocol` contracts and DI `AdapterRegistry` | Member 2 (contracts shared with M4/M5) |
| `backend/app/gis/` | Reference GIS adapter (grid, placement validity, fairness Gini/top-2 share) | Member 5 boundary |
| `backend/app/simulation/` | Reference physics-lite D8 routing & water balance engine | Member 4 boundary |
| `backend/app/scoring/` | Reference 5-component weighted scorer reading `config/rubric.yaml` | Member 4 boundary |
| `backend/app/optimizer/` | Reference Google OR-Tools CP-SAT portfolio optimizer (Scenarios A/B/C) | Member 4 boundary |
| `backend/migrations/` | Reproducible Alembic migrations with PostGIS columns, GiST indexes, and append-only triggers | Members 2 & 5 |
| `backend/scripts/` | Idempotent `seed.py` and `export_openapi.py` | Member 2 |
| `config/` & `data/` | Catalogue, parameters, rubric YAMLs, synthetic wards, sample plans, GeoJSON | Member 3 boundary |

## Key Design Decisions

1. **CamelCase Wire Contract (`CamelModel`)**: Python code uses `snake_case`, while FastAPI accepts both `camelCase` and `snake_case` input and serializes `camelCase` JSON matching `frontend/lib/api/types.ts`.
2. **Integer Rupee Arithmetic**: Every monetary column uses `BIGINT` integer rupees (`cost_inr`, `allocated_inr`, `spent_inr`, `budget_limit_inr`) to eliminate floating-point rounding bugs.
3. **Deterministic Caching**: Simulations are keyed by `SHA-256(plan_hash | model_version | param_version | grid_version | event_id | event_version)`. Changing any placement, event, grid, parameter, or engine version automatically invalidates stale entries.
4. **Canonical Hashing**: `compute_canonical_plan_hash()` sorts `(x, y, intervention_id)` tuples so placement order never causes cache misses.
5. **Dual-Layer Append-Only Audit**: `decision_logs` and `voice_credit_transactions` enforce immutability at BOTH the SQLAlchemy ORM layer (`before_update` / `before_delete` listeners) AND via PostgreSQL `BEFORE UPDATE OR DELETE` triggers (`trg_decision_logs_immutable`, `trg_credit_tx_immutable`).
6. **Honest Provenance Tagging**: Every simulation, score, optimizer output, and fairness response carries `isSimulatedEstimate: true` and `adapterStatus` (e.g., `reference_fallback_awaiting_m4`, `reference_ortools_awaiting_m4`, `reference_fallback_awaiting_m5`).

## Approval State Machine

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> submitted : POST /api/plans/{id}/submit (hard gates pass)
    submitted --> under_review
    submitted --> verified
    submitted --> selected
    submitted --> approved : Atomic budget lock + AllocatedProject
    submitted --> deferred
    submitted --> rejected
    under_review --> verified
    under_review --> selected
    under_review --> approved
    under_review --> deferred
    under_review --> rejected
    verified --> selected
    verified --> approved
    verified --> deferred
    verified --> rejected
    selected --> approved
    selected --> deferred
    selected --> rejected
    deferred --> under_review
    deferred --> verified
    deferred --> approved
    deferred --> rejected
    approved --> in_progress
    approved --> deferred
    in_progress --> completed
    in_progress --> deferred
    completed --> [*]
    rejected --> [*]
```

Note: Direct `submitted → approved` is permitted (only after server-side hard-gate validation passes) to keep both multi-step review and Member 1's single-click approval console compatible. `draft → approved`, duplicate `approved → approved`, and transitions out of `rejected`/`completed` are rejected with `409 Conflict`.
