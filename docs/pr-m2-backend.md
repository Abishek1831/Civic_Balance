# PR: Member 2 — Complete Backend, Database, Workflow & PostGIS Infrastructure (`feat/m2-backend`)

> **Target branch note:** Blueprint specifies `dev` as the integration branch, but `Abishek1831/Civic_Balance` currently only has `main`. Retarget this PR to `dev` if the team creates it, and **do not merge into `main` without Member 1 + module owner review.**

## Summary

Delivers the complete FastAPI + Pydantic v2 + SQLAlchemy 2.0 + PostgreSQL 16 / PostGIS 3.4 backend for **CIVIC-BALANCE · WARDWISE Community Builder**, preserving 100% compatibility with Member 1's existing `frontend/lib/api/types.ts` and `client.ts` contracts without modifying `frontend/`.

- **OpenAPI Contract**: 51 paths exported to `docs/openapi.json` (+ `docs/mock-fixtures.json`).
- **Database Schema**: 23 normalized tables, integer-rupee `BIGINT` budgets, UTC timestamps, PostGIS `MultiPolygon`/`Point` SRID 4326 + GiST indexes, and dual-layer append-only protection (ORM hooks + PL/pgSQL triggers on `decision_logs` and `voice_credit_transactions`).
- **Security & Auth**: Argon2id passwords, HS256 JWT access + rotating refresh tokens with reuse family revocation, `resident`-only self-registration (`403` on privileged roles), RBAC across all 4 roles, IDOR checks, SlowAPI rate limiting, security headers, env-driven CORS, and `pip-audit` clean (`0` CVEs in `requirements.txt`).
- **Core Workflows**: Wards/catalogue (EN + Tamil), plan CRUD/versioning/forking/immutability/server cost/hard gates/dependencies, cached deterministic simulation & 5-component scoring + unsaved `draft-*` Storm Test preview, leaderboard, transactional quadratic voting (`votes²`, idempotency, PostgreSQL `FOR UPDATE`), OR-Tools 9.15 CP-SAT optimizer (Scenarios A/B/C, infeasibility, dependencies), atomic approval state machine, Youth Council mandatory response rule, project milestones (`estimated`/`planned`/`verified` kept separate), notifications, Tamil/English comments, labeled SMS simulator, and fairness analytics.
- **DevOps & Docs**: `backend/Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.env.example`, `.github/workflows/ci.yml`, `BLOCKERS.md`, `MEMBER2_COMPLETION_REPORT.md`, and `docs/*.md`.

## Key Fixes in Final Verification Pass

- `voting.py`: Lock `select(User.id)` instead of `select(User)` to avoid PostgreSQL `FOR UPDATE cannot be applied to the nullable side of an outer join` (caused by `User.role` `lazy="joined"`).
- `plans.py`: Add stateless `draft-*` preview for `POST /api/plans/draft-{wardId}/simulate` & `/score` (matching `CommunityBuilderWorkspace.tsx`) and race-safe `IntegrityError` handling on `simulations.cache_key`.
- `tests/conftest.py`: Run real Alembic `downgrade base → upgrade head` + `TRUNCATE ... RESTART IDENTITY CASCADE` on PostgreSQL so PostGIS columns, GiST indexes, and append-only triggers remain active across all tests.
- `docker-compose.yml`: Add `-h 127.0.0.1` to `pg_isready` so cold-start `api` waits for TCP readiness after `10_postgis.sh`.

## Verification

- **Real PostgreSQL 16 + PostGIS 3.4**: `24 passed, 1 warning`, **93% coverage** (including `ST_IsValid`, SRID `4326`, GiST indexes, PL/pgSQL append-only triggers, concurrent voting, competing-budget approval race).
- **Docker Compose Cold Start**: `docker compose down -v && docker compose up -d --build` → `/ready` returned `{"status":"ready","database":"connected","postgis":true,"error":null}` → live E2E passed (`DOCKER_POSTGIS_COLD_START_E2E_OK`).
- **Security & Quality**: `pip-audit -r requirements.txt --strict` (`No known vulnerabilities found`), `ruff check` (`All checks passed!`), `ruff format --check` (`66 files already formatted`).

## Cross-Team Blockers (Follow-Up PRs)

See [`BLOCKERS.md`](../BLOCKERS.md):
- `B-01`: Member 3 final YAML/JSON policy datasets
- `B-02`–`B-03`: Member 4 official simulation/scoring/optimizer modules (current code uses clearly tagged reference adapters)
- `B-04`: Member 5 official GIS/grid/fairness module
- `B-05`–`B-06`: Member 1 fixture tile tweak (`plan-w01-roadpark`) & persisting edits before `submit`
- `B-07`: Confirm whether to create `dev` branch as PR target

## Rollout Checklist

- [ ] Team confirms target branch (`dev` vs `main`)
- [x] GitHub Actions `Backend CI` (`lint-and-test` + `secret-scan`) green on `feat/m2-backend` ([run `50771625706`](https://github.com/Abishek1831/Civic_Balance/actions/runs/50771625706))
- [ ] Member 1 + module owner review before merging
