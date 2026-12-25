# Database Design — CIVIC-BALANCE · WARDWISE

Engine: **PostgreSQL 16 + PostGIS 3.4** (managed via SQLAlchemy 2.0 & Alembic).
All timestamps are UTC (`TIMESTAMPTZ`). All rupee amounts are integer `BIGINT` (never floating point).

## Entity-Relationship Diagram

```mermaid
erDiagram
    roles ||--o{ users : assigns
    wards ||--o{ users : home_ward
    users ||--o{ refresh_tokens : owns
    wards ||--o{ plans : belongs_to
    users ||--o{ plans : owns
    plans ||--o{ plan_versions : snapshots
    plans ||--o{ plan_placements : contains
    intervention_catalogue ||--o{ plan_placements : placed_as
    plans ||--o{ simulations : simulated_by
    plans ||--o{ scores : scored_by
    simulations ||--o{ scores : feeds
    voting_rounds ||--o{ endorsements : scopes
    users ||--o{ endorsements : casts
    plans ||--o{ endorsements : receives
    voting_rounds ||--o{ voice_credit_transactions : scopes
    users ||--o{ voice_credit_transactions : holds
    endorsements ||--o| voice_credit_transactions : debits
    plans ||--o{ comments : discusses
    users ||--o{ comments : writes
    plans ||--o{ council_reviews : reviewed_in
    council_reviews ||--o| council_responses : answered_by
    wards ||--o{ budgets : allocates
    plans ||--o| allocated_projects : funded_as
    allocated_projects ||--o{ milestones : tracks
    users ||--o{ notifications : receives
    users ||--o{ sms_simulator_logs : linked_phone
    users ||--o{ optimization_scenarios : requests
    users ||--o{ decision_logs : records
```

## Normalized Tables (23 Tables)

| Domain | Table | Key Constraints & Indexes |
|--------|-------|---------------------------|
| Auth | `roles` | `name` UNIQUE |
| Auth | `users` | `email` UNIQUE (indexed), `phone_number` UNIQUE, FK `roles.id`, FK `wards.id` |
| Auth | `refresh_tokens` | `token_hash` UNIQUE, `family_id` indexed, `(user_id, revoked_at)` index |
| GIS & Catalogue | `wards` | `code` UNIQUE, `need_index` CHECK 0..1, non-neg budgets; PostGIS `geom geometry(MultiPolygon, 4326)` + GiST index |
| GIS & Catalogue | `intervention_catalogue` | `cost_inr > 0`, `build_time_days > 0`, valid `category` CHECK |
| Plans | `plans` | valid `budget_pool`, valid 10-value `status` CHECK, `total_cost_inr >= 0`, `(ward_id, status)` & `canonical_hash` indexes |
| Plans | `plan_versions` | UNIQUE `(plan_id, version_number)`, immutable flag on submit |
| Plans | `plan_placements` | UNIQUE `(plan_id, x, y)`, non-neg coords; PostGIS `geom geometry(Point, 4326)` + GiST index |
| Engine | `simulations` | `cache_key` UNIQUE, valid `status` CHECK, `is_simulated_estimate` boolean |
| Engine | `scores` | `total_score` CHECK 0..100, FK `simulation_id` |
| Voting | `voting_rounds` | `code` UNIQUE, `credits_per_resident > 0`, `per_plan_vote_cap > 0` |
| Voting | `endorsements` | UNIQUE `(round_id, user_id, plan_id)`, UNIQUE `idempotency_key`, CHECK `credit_cost = votes * votes` |
| Voting | `voice_credit_transactions` | UNIQUE `idempotency_key`, CHECK `balance_after >= 0`, PostgreSQL **immutable trigger** |
| Deliberation | `comments` | valid `language` (`en`/`ta`/`mixed`), UTF-8 Tamil + English, self-FK `parent_id` |
| Council | `council_reviews` | `status` CHECK (`pending`/`responded`), `(plan_id, status)` index |
| Council | `council_responses` | UNIQUE `review_id`, valid `decision_alignment` CHECK |
| Budgets | `budgets` | UNIQUE `(scope, ward_id, pool, fiscal_year)`, CHECK `spent_inr <= allocated_inr` |
| Optimizer | `optimization_scenarios` | valid `scenario_type`, CHECK `total_cost_inr <= budget_limit_inr` |
| Tracking | `allocated_projects` | UNIQUE `plan_id`, `completion_percent` CHECK 0..100, separated JSON impact columns |
| Tracking | `milestones` | valid `status`, non-neg integer spends, `completion_percent` CHECK 0..100 |
| Audit | `decision_logs` | PostgreSQL **immutable trigger** preventing `UPDATE`/`DELETE`, indexes on `created_at`, `plan_id`, `(entity_type, entity_id)` |
| Engagement | `notifications` | `(user_id, is_read, created_at)` index |
| Simulator | `sms_simulator_logs` | valid `command`/`status` CHECK, `is_simulated` flag |

## PostGIS Coordination (Member 5)

Migration `0001_initial_schema.py` detects PostGIS availability on PostgreSQL and adds:
- `wards.geom` (`geometry(MultiPolygon, 4326)`) with `ix_wards_geom_gist` (`USING GIST`)
- `plan_placements.geom` (`geometry(Point, 4326)`) with `ix_plan_placements_geom_gist` (`USING GIST`)

`scripts/seed.py` automatically populates `wards.geom` via `ST_SetSRID(ST_GeomFromGeoJSON(...), 4326)` when running on PostGIS.

## Concurrency & Locking Strategy

- **Quadratic voting**: Locks `users` row (`FOR UPDATE`) then `plans` row (`FOR UPDATE`) in deterministic order, preventing double ballots, race-condition credit overspending, and deadlocks even on a resident's very first transaction.
- **Budget approval**: Locks `plans` row, then `budgets` (`scope='city'` before `scope='ward'`) with `FOR UPDATE`. Combined with `CHECK (spent_inr <= allocated_inr)` and `UNIQUE (plan_id)` on `allocated_projects`, concurrent approvals cannot overspend or duplicate funding.
