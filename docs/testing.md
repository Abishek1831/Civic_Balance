# Testing Guide — CIVIC-BALANCE · WARDWISE Backend

## Run Tests Locally (SQLite fast mode)

```bash
cd backend
.venv/Scripts/python.exe -m pytest -v --cov=app --cov-report=term-missing
```

## Run Tests Against Real PostgreSQL + PostGIS (Recommended for Concurrency/Triggers)

```bash
docker compose up -d db
export TEST_DATABASE_URL="postgresql+psycopg://wardwise:wardwise_local_dev_only@localhost:5432/wardwise"
cd backend
alembic upgrade head
pytest -v --cov=app --cov-report=term-missing
```

## Lint, Format & OpenAPI Check

```bash
cd backend
ruff check app tests scripts migrations
ruff format --check app tests scripts migrations
python scripts/export_openapi.py
```

## Test Coverage Matrix

- `tests/test_auth_and_security.py`: health/readiness, privilege escalation block, expired/invalid/wrong-type JWTs, refresh rotation & family reuse revocation, logout, full RBAC matrix across all 4 roles + anonymous, production config safety checks.
- `tests/test_plans_and_simulation.py`: ward/twin/catalogue Tamil filtering, hard gates (empty plan, dependency, private/building land, over-budget, pool eligibility), server-side cost ignoring spoofed payloads, IDOR private draft protection, immutability of submitted plans, versioning, forking, simulation caching & event invalidation, async background run, rubric weights sum to 1.0, drain monotonicity sanity check, leaderboard sort/filter/pagination headers.
- `tests/test_voting_and_concurrency.py`: quadratic cost formula (`votes²`), negative/zero/fractional votes, vote cap, insufficient credits, duplicate ballot block, idempotency replay, concurrent multi-thread voting race checks.
- `tests/test_workflow_audit_and_optimizer.py`: illegal state transitions, missing written reason, atomic approval budget deduction, duplicate approval block, public decision log privacy check, append-only ORM protection, concurrent approval serialization, OR-Tools Scenarios A/B/C budget guarantee, infeasibility explanation, dependency constraint.
- `tests/test_governance_sms_analytics.py`: Youth Council review & mandatory municipal response rule, project milestones & estimated/planned/verified label separation, notifications ownership/read state, Tamil/English Unicode comments & ownership deletion, SMS simulator commands, analytics dashboard/fairness/impact, seed idempotency.
