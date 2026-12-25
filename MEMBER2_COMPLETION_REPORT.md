# Member 2 Completion Report — CIVIC-BALANCE · WARDWISE

Date: 2026-12-21
Role: **Member 2 — Backend, Database and Workflow**
Branch: `feat/m2-backend` (branched from `main` at `54198a6`)
Official Team Repository: `https://github.com/Abishek1831/Civic_Balance.git`
Secondary Prototype Repository (reference only): `https://github.com/JaiAakash21/CIVIC-BALANCE.git` (contains only `README.md`, `index.html`, `wardwise.py`, `test_wardwise.py`)

---

## 1. Executive Summary

Completed implementation, security hardening, **real PostgreSQL 16 + PostGIS 3.4 verification**, **Docker Compose cold-start verification**, and **Member 1 frontend live-contract verification** on `feat/m2-backend` (`main` untouched).

Two real bugs caught during final PostgreSQL + frontend verification were fixed:
1. **PostgreSQL `FOR UPDATE` outer-join bug** (`backend/app/services/voting.py`): `select(User)...with_for_update()` raised `FeatureNotSupported: FOR UPDATE cannot be applied to the nullable side of an outer join` because `User.role` uses `lazy="joined"`. Fixed by locking `select(User.id)`.
2. **Unsaved Storm Test preview contract mismatch & parallel cache-key race** (`backend/app/api/plans.py`): `CommunityBuilderWorkspace.tsx` sends `POST /api/plans/draft-{wardId}/simulate` and `/score` concurrently before saving a draft. Added stateless server-side preview for `draft-*` IDs and `IntegrityError` fallback on `simulations.cache_key` for `Promise.all([simulate, score])`.
3. **PostgreSQL test fixture schema wipe** (`backend/tests/conftest.py`): GitHub Actions `lint-and-test` failed on `pytest` because `Base.metadata.drop_all()`/`create_all()` wiped Alembic's PostGIS `geom` columns, GiST indexes, and triggers. Switched PostgreSQL test setup to Alembic `downgrade base` → `upgrade head` once per session + `TRUNCATE ... RESTART IDENTITY CASCADE` between tests.
4. **Docker cold-start healthcheck race** (`docker-compose.yml`): added `-h 127.0.0.1` to `pg_isready` so `api` waits for TCP readiness after `10_postgis.sh` completes.

---

## 2. Feature Status Matrix

| Feature | Status | Evidence / Notes |
|---------|--------|------------------|
| Remote repository & branch audit (`Abishek1831/Civic_Balance`, `feat/m2-backend`) | **VERIFIED** | `origin` verified; only `main` & `feat/m2-backend` exist (no `dev` branch yet) |
| OpenAPI contract export (`docs/openapi.json`, 51 paths) & mock fixtures | **VERIFIED** | Strict live `/openapi.json` == committed file check passes in pytest & CI |
| Bootstrap policy configs & synthetic datasets (`config/`, `data/`) | **VERIFIED** | All 10 sample plans pass strict grid validation (`INVALID: []`) |
| Core config, JSON logging, error handler, correlation ID, headers | **VERIFIED** | Tested on SQLite & PostgreSQL 16 |
| Auth: register, login, `/me`, Argon2id, JWT access/refresh rotation, reuse detection, logout | **VERIFIED** | Verified on PostgreSQL 16 (including Docker E2E refresh rotation + replay `401`) |
| RBAC & anti-privilege-escalation (4 roles + anonymous) | **VERIFIED** | Self-registration rejects non-`resident` roles with `403` |
| Wards & catalogue APIs (Tamil search & pool filter) | **VERIFIED** | Verified on SQLite, PostgreSQL 16 & Docker API |
| Plan CRUD (`POST`/`GET`/`PUT`/`PATCH`), server cost, hard gates, dependencies, IDOR, immutability, versioning, fork | **VERIFIED** | Verified on SQLite, PostgreSQL 16 & Docker API |
| Unsaved builder Storm Test preview (`draft-{wardId}` simulate/score) & cache-key race safety | **VERIFIED** | Verified with parallel `ThreadPoolExecutor` calls against live Docker stack |
| Simulation engine integration (cached, event invalidation, async background task, drain monotonicity) | **VERIFIED** | **Reference adapter** (`m2-ref-sim-0.1.0`); official M4 engine pending |
| Scoring engine integration (5 components, weights sum to 1.0) | **VERIFIED** | **Reference adapter**; official M4 engine pending |
| Leaderboard (filter, sort, pagination headers, tie-break, invalid excluded) | **VERIFIED** | Verified on PostgreSQL 16 & Docker API |
| Quadratic voting (`votes²`, caps, idempotency, real PostgreSQL `FOR UPDATE` concurrency) | **VERIFIED** | Same-plan & 5-plan spending race verified on PostgreSQL 16 |
| OR-Tools 9.15 CP-SAT optimizer (Scenarios A/B/C, what-if, infeasibility, dependencies) | **VERIFIED** | **Reference OR-Tools adapter** (`reference_ortools_awaiting_m4`) |
| Municipal approval state machine & atomic budget protection | **VERIFIED** | Same-plan & competing-plan budget races verified on PostgreSQL 16 |
| Append-only `decision_logs` & `voice_credit_transactions` | **VERIFIED** | Both ORM hooks AND real PostgreSQL PL/pgSQL triggers block `UPDATE`/`DELETE` |
| PostGIS 3.4 geometries & GiST spatial indexes | **VERIFIED** | `WARDS_GEOM_CHECK: (5, True, 4326)`, `ix_wards_geom_gist`, `ix_plan_placements_geom_gist` |
| Youth Council review & mandatory municipal response workflow | **VERIFIED** | Verified on PostgreSQL 16 |
| Project tracking, milestones & `estimated`/`planned`/`verified` separation | **VERIFIED** | Verified on PostgreSQL 16 |
| Notifications & Tamil/English UTF-8 comments | **VERIFIED** | Verified on PostgreSQL 16 |
| SMS simulator (`STATUS`, `REPORT`, `ENDORSE`, `isSimulated: true`) | **VERIFIED** | Verified on PostgreSQL 16 & Docker API |
| Analytics dashboard, fairness (Gini, top-2 share, warnings, GeoJSON), impact | **VERIFIED** | Verified on PostgreSQL 16 & Docker API |
| Dependency CVE audit (`pip-audit -r requirements.txt --strict`) | **VERIFIED** | `No known vulnerabilities found` (32 CVEs patched) |
| Clean-environment Docker Compose cold start (`down -v` → `up -d`) | **VERIFIED** | `hedcivicbalance-api` built in `python:3.11-slim`; `/ready` returned `postgis: true`; full live E2E passed |
| GitHub Actions CI (`secret-scan` + `lint-and-test`) | **VERIFIED** | Run [`50771625706`](https://github.com/Abishek1831/Civic_Balance/actions/runs/50771625706) (`f5e892c`): **`success`** across ALL jobs and steps (PostGIS container, pip install, `ruff`, Alembic+seed, strict OpenAPI diff, `pip-audit`, PostgreSQL/PostGIS `pytest`, and `gitleaks`) |
| Official Member 3 / 4 / 5 module integration | **BLOCKED** | Not yet pushed to `Abishek1831/Civic_Balance` (`B-01`–`B-04` in `BLOCKERS.md`) |
| Member 1 live frontend hookup (`client.ts` edits / remaining screens) | **BLOCKED** | Member 1-owned code (`B-05`–`B-06` in `BLOCKERS.md`) |
| Strong government ID / eKYC Sybil resistance & real telecom SMS/IVR | **NOT IMPLEMENTED** | Out of scope for prototype (`docs/security.md`) |

---

## 3. Actual Verification Evidence

1. **GitHub Actions**:
   - Pre-fix run `50765069436` (`f4ca293`): `secret-scan` **success**, `lint-and-test` steps 1–9 **success**, step 10 (`pytest`) **failure** (fixed by `3986227` + `444e44f`).
   - Verified green run [`50771625706`](https://github.com/Abishek1831/Civic_Balance/actions/runs/50771625706) (`f5e892c9d51ec4754feae99f15d87888f11ef9a0`): **`conclusion=success`** — both `secret-scan` (`gitleaks`) and every step of `lint-and-test` (PostGIS 3.4 container, clean Python 3.11 install, `ruff`, Alembic + seed idempotency, strict OpenAPI diff, `pip-audit`, PostgreSQL + PostGIS `pytest`) passed!
2. **Real PostgreSQL 16 + PostGIS 3.4 Verification (`postgis/postgis:16-3.4` on `localhost:5433`)**:
   - `alembic upgrade head` → `seed.py` (`roles: 4, wards: 5, catalogue: 12, budgets: 12, users: 5, plans: 10`) → `seed.py` (`0` added) → `alembic downgrade base` → `alembic upgrade head`: **exit 0**.
   - `POSTGIS_VERSION: 3.4 USE_GEOS=1 USE_PROJ=1 USE_STATS=1`
   - `WARDS_GEOM_CHECK: (5, True, 4326)`
   - `GIST_INDEXES`: `ix_plan_placements_geom_gist`, `ix_wards_geom_gist`
   - `TRIGGER_BLOCKED (decision_logs)`: blocked `UPDATE` and `DELETE`.
   - `pytest -v --cov=app --cov-report=term-missing`: **`24 passed, 1 warning in 135.63s`**, **93% coverage** (`3159` statements, `214` missed), including `test_postgis_spatial_indexes_and_append_only_db_triggers` verifying triggers on **both** `decision_logs` and `voice_credit_transactions` with live rows!
3. **Docker Compose Cold Start (`docker compose down -v && docker compose up -d --build`)**:
   - Image `hedcivicbalance-api` built cleanly on `python:3.11-slim` with all pinned dependencies from `backend/requirements.txt`.
   - `COLD_START_READY: {"status":"ready","database":"connected","postgis":true,"error":null}`
   - `DOCKER_POSTGIS_COLD_START_E2E_OK plan-80f636718fe048` (verified parallel `draft-ward-01` Storm Test preview, parallel saved-plan `simulate`+`score`, refresh rotation + replay `401`, `PUT`, `submit`, leaderboard, `401`/`403` RBAC, OR-Tools compare, municipal defer, decision log, fairness, SMS simulator).
4. **Static Analysis & Security**:
   - `ruff check app tests scripts migrations`: `All checks passed!`
   - `ruff format --check app tests scripts migrations`: `66 files already formatted`
   - `pip-audit -r requirements.txt --strict`: `No known vulnerabilities found`

---

## 4. Reference Adapters vs Final Integrated Modules

| Module | Current Implementation | Status |
|--------|------------------------|--------|
| Policy & Data (`config/`, `data/`) | Bootstrap synthetic YAML/JSON matching M1 fixtures | Awaiting M3 sign-off (`B-01`) |
| Simulation (`backend/app/simulation/engine.py`) | Deterministic physics-lite D8 routing (`m2-ref-sim-0.1.0`) | Awaiting M4 module (`B-02`) |
| Scoring (`backend/app/scoring/engine.py`) | Deterministic 5-component weighted scorer reading `rubric.yaml` | Awaiting M4 module (`B-02`) |
| Optimizer (`backend/app/optimizer/engine.py`) | Real Google OR-Tools 9.15 CP-SAT solver (`reference_ortools_awaiting_m4`) | Awaiting M4 sign-off (`B-03`) |
| GIS & Fairness (`backend/app/gis/adapter.py`) | Deterministic grid, placement rules, Gini/top-2 share (`m2-reference-gis-adapter`) | Awaiting M5 module (`B-04`) |

---

## 5. Remaining Team Actions & PR Target

- No `dev` branch exists on `origin` (`Abishek1831/Civic_Balance`), so PR preparation in [`docs/pr-m2-backend.md`](./docs/pr-m2-backend.md) targets `main` (do **not** merge without team review, or retarget to `dev` if created).
- See [`BLOCKERS.md`](./BLOCKERS.md) for all remaining M1/M3/M4/M5 handoff actions.
