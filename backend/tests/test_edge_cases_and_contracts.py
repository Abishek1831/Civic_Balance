from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.database import Base
from app.main import app
from app.models.governance import Budget
from tests.conftest import TEST_PASSWORD, login_as

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_concurrent_competing_approvals_cannot_overspend_ward_budget(client: TestClient, test_env) -> None:
    TestingSession, _ = test_env
    res_hdrs = login_as(client, "resident@wardwise.local")
    mun_hdrs = login_as(client, "municipal@wardwise.local")

    # Narrow ward-02 municipal budget so ONLY ONE of two Rs 2.2L storm-drain plans fits (remaining = Rs 3.0L)
    with TestingSession() as s:
        w2_budget = s.scalar(
            select(Budget).where(Budget.scope == "ward", Budget.ward_id == "ward-02", Budget.pool == "municipal")
        )
        assert w2_budget is not None
        w2_budget.allocated_inr = 300000
        w2_budget.spent_inr = 0
        s.commit()

    def make_submitted_plan(title: str, x: int, y: int) -> str:
        created = client.post(
            "/api/plans",
            headers=res_hdrs,
            json={
                "wardId": "ward-02",
                "title": title,
                "visibility": "public",
                "budgetPool": "municipal",
                "placements": [{"interventionId": "storm-drain", "x": x, "y": y}],
            },
        )
        assert created.status_code == 201, created.text
        pid = created.json()["id"]
        sub = client.post(f"/api/plans/{pid}/submit", headers=res_hdrs)
        assert sub.status_code == 200, sub.text
        return pid

    plan_a = make_submitted_plan("Competing Drain Plan A", 8, 7)
    plan_b = make_submitted_plan("Competing Drain Plan B", 10, 8)

    def approve(pid: str) -> tuple[int, str]:
        r = client.post(
            "/api/decisions",
            headers=mun_hdrs,
            json={"planId": pid, "action": "approved", "reason": "Competing budget race test."},
        )
        code = r.json().get("code", "") if r.status_code != 201 else "OK"
        return r.status_code, code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(approve, [plan_a, plan_b]))

    status_codes = [o[0] for o in outcomes]
    assert status_codes.count(201) == 1, outcomes
    assert status_codes.count(409) == 1, outcomes
    loser_code = next(o[1] for o in outcomes if o[0] == 409)
    assert loser_code == "WARD_BUDGET_EXCEEDED"

    # Verify DB budget stayed strictly within limit
    with TestingSession() as s:
        w2_budget = s.scalar(
            select(Budget).where(Budget.scope == "ward", Budget.ward_id == "ward-02", Budget.pool == "municipal")
        )
        assert w2_budget is not None
        assert w2_budget.spent_inr == 220000
        assert w2_budget.spent_inr <= w2_budget.allocated_inr

    # Ward detail reflects spent budget accurately
    w2_detail = client.get("/api/wards/ward-02")
    assert w2_detail.status_code == 200
    assert w2_detail.json()["budgetSpentMunicipalInr"] == 220000


def test_remaining_endpoints_put_version_decisions_notifications_and_scenarios(client: TestClient) -> None:
    res_hdrs = login_as(client, "resident@wardwise.local")
    ana_hdrs = login_as(client, "analyst@wardwise.local")
    mun_hdrs = login_as(client, "municipal@wardwise.local")

    # Voting rounds list
    rounds = client.get("/api/voting/rounds")
    assert rounds.status_code == 200
    assert len(rounds.json()) >= 1
    assert rounds.json()[0]["status"] == "active"

    # PUT /api/plans/{id} (exact HTTP method used by frontend/lib/api/client.ts)
    created = client.post(
        "/api/plans",
        headers=res_hdrs,
        json={
            "wardId": "ward-01",
            "title": "Initial Put Draft",
            "visibility": "private",
            "budgetPool": "municipal",
            "placements": [{"interventionId": "tree-cluster", "x": 15, "y": 8}],
        },
    ).json()
    pid = created["id"]

    # Anonymous listing excludes private draft
    anon_plans = client.get("/api/plans?page=1&page_size=50")
    assert anon_plans.status_code == 200
    assert "X-Total-Count" in anon_plans.headers
    assert all(p["id"] != pid for p in anon_plans.json())

    # mine_only requires auth and includes owner's draft
    assert client.get("/api/plans?mine_only=true").status_code == 401
    my_plans = client.get("/api/plans?mine_only=true", headers=res_hdrs)
    assert my_plans.status_code == 200
    assert any(p["id"] == pid for p in my_plans.json())

    replaced = client.put(
        f"/api/plans/{pid}",
        headers=res_hdrs,
        json={
            "wardId": "ward-01",
            "title": "Replaced Via PUT",
            "visibility": "public",
            "budgetPool": "municipal",
            "placements": [
                {"interventionId": "tree-cluster", "x": 15, "y": 8},
                {"interventionId": "streetlight", "x": 16, "y": 8},
            ],
        },
    )
    assert replaced.status_code == 200
    assert replaced.json()["title"] == "Replaced Via PUT"
    assert replaced.json()["totalCostInr"] == 80000

    # Explicit version snapshot & saved-plan validate endpoint
    ver = client.post(f"/api/plans/{pid}/version", headers=res_hdrs)
    assert ver.status_code == 201
    assert ver.json()["versionNumber"] == 3

    val_saved = client.post(f"/api/plans/{pid}/validate", headers=res_hdrs)
    assert val_saved.status_code == 200
    assert val_saved.json()["valid"] is True

    # Decisions endpoint RBAC & filters
    assert client.get("/api/decisions").status_code == 401
    assert client.get("/api/decisions", headers=res_hdrs).status_code == 403
    dec_list = client.get("/api/decisions?ward_id=ward-03&action=approved&page=1&page_size=10", headers=mun_hdrs)
    assert dec_list.status_code == 200
    assert "X-Total-Count" in dec_list.headers
    assert len(dec_list.json()) >= 1

    # Notifications mark-all-read flow
    sub = client.post(f"/api/plans/{pid}/submit", headers=res_hdrs)
    assert sub.status_code == 200
    read_all = client.post("/api/notifications/read-all", headers=res_hdrs)
    assert read_all.status_code == 200
    assert read_all.json()["markedRead"] >= 1
    unread = client.get("/api/notifications?unread_only=true", headers=res_hdrs)
    assert unread.status_code == 200
    assert unread.json() == []

    # Optimization run & list scenarios
    opt_run = client.post(
        "/api/optimization/run",
        headers=ana_hdrs,
        json={"scenarioType": "need", "budgetPool": "municipal", "budgetLimitInr": 5000000, "minHighNeedWards": 1},
    )
    assert opt_run.status_code == 201
    assert opt_run.json()["feasible"] is True
    scenarios = client.get("/api/optimization/scenarios?scenario_type=need", headers=ana_hdrs)
    assert scenarios.status_code == 200
    assert len(scenarios.json()) >= 1

    # Project single GET & 404
    projects = client.get("/api/projects").json()
    prj = client.get(f"/api/projects/{projects[0]['id']}")
    assert prj.status_code == 200
    assert client.get("/api/projects/prj-does-not-exist").status_code == 404


def test_frontend_contract_shapes_and_openapi_sync(client: TestClient) -> None:
    # Swagger UI, ReDoc, and live OpenAPI spec match committed docs/openapi.json
    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200
    live_spec = client.get("/openapi.json").json()
    committed_spec = json.loads((REPO_ROOT / "docs" / "openapi.json").read_text(encoding="utf-8"))
    assert live_spec == committed_spec

    # Verify exact camelCase keys consumed by frontend/lib/api/types.ts
    login = client.post("/api/auth/login", json={"email": "resident@wardwise.local", "password": TEST_PASSWORD}).json()
    assert {"accessToken", "tokenType", "user"}.issubset(login.keys())
    assert login["tokenType"] == "bearer"
    assert {"id", "name", "email", "role"}.issubset(login["user"].keys())

    hdrs = {"Authorization": f"Bearer {login['accessToken']}"}
    me = client.get("/api/auth/me", headers=hdrs).json()
    assert me["email"] == "resident@wardwise.local"

    wards = client.get("/api/wards").json()
    assert {
        "id",
        "code",
        "name",
        "primaryIssue",
        "households",
        "population",
        "municipalBudgetInr",
        "csrPoolInr",
        "needIndex",
        "isSynthetic",
    }.issubset(wards[0].keys())

    twin = client.get("/api/wards/ward-01/twin").json()
    assert {"wardId", "tileSizeMeters", "width", "height", "isSynthetic", "geoBounds", "layers"}.issubset(twin.keys())
    assert {"elevation", "landUse", "population", "ownership", "existingAssets"}.issubset(twin["layers"].keys())

    cat = client.get("/api/catalogue").json()
    assert {
        "id",
        "name",
        "nameTa",
        "category",
        "costInr",
        "buildTimeDays",
        "effectRadiusMeters",
        "capacity",
        "placementRules",
    }.issubset(cat[0].keys())

    lb = client.get("/api/leaderboard?ward_id=ward-01&sort_by=score").json()
    assert {
        "planId",
        "wardId",
        "title",
        "authorName",
        "budgetPool",
        "totalCostInr",
        "supportVotes",
        "status",
        "placements",
        "scoreCard",
        "indicators",
    }.issubset(lb[0].keys())

    dlog = client.get("/api/decision-log").json()
    assert {
        "id",
        "planId",
        "planTitle",
        "wardId",
        "action",
        "reason",
        "planScore",
        "officerName",
        "createdAt",
    }.issubset(dlog[0].keys())

    # Unsaved builder Storm Test preview matches CommunityBuilderWorkspace.tsx (draft-ward-01)
    draft_payload = {
        "wardId": "ward-01",
        "title": "Unsaved Builder Preview",
        "budgetPool": "municipal",
        "placements": [{"interventionId": "storm-drain", "x": 8, "y": 7}],
    }
    sim_preview = client.post("/api/plans/draft-ward-01/simulate", json=draft_payload)
    assert sim_preview.status_code == 200
    assert sim_preview.json()["isSimulatedEstimate"] is True
    assert sim_preview.json()["planId"] == "draft-ward-01"
    score_preview = client.post("/api/plans/draft-ward-01/score", json=draft_payload)
    assert score_preview.status_code == 200
    assert score_preview.json()["gatesPassed"] is True
    # Unknown non-draft plan still returns 404
    assert client.post("/api/plans/nonexistent-id/simulate", json=draft_payload).status_code == 404

    # Confirm all expected tables exist in metadata
    assert len(Base.metadata.tables) == 23
    assert app.openapi()["info"]["title"]


def test_postgis_spatial_indexes_and_append_only_db_triggers(client: TestClient, test_env) -> None:
    TestingSession, is_pg = test_env
    if not is_pg:
        pytest.skip("PostgreSQL + PostGIS specific verification (run with TEST_DATABASE_URL).")

    # Cast one vote so voice_credit_transactions contains real rows for trigger testing
    res_hdrs = login_as(client, "resident@wardwise.local")
    vote = client.post(
        "/api/plans/plan-w01-drainage/endorse",
        headers=res_hdrs,
        json={"votes": 2, "idempotencyKey": "pg-trigger-check-01"},
    )
    assert vote.status_code == 201

    with TestingSession() as s:
        assert s.execute(text("SELECT PostGIS_Version()")).scalar_one()
        count, all_valid, srid = s.execute(
            text("SELECT count(*), bool_and(ST_IsValid(geom)), min(ST_SRID(geom)) FROM wards WHERE geom IS NOT NULL")
        ).one()
        assert count == 5
        assert all_valid is True
        assert srid == 4326

        gist_names = {
            row[0]
            for row in s.execute(
                text(
                    "SELECT indexname FROM pg_indexes "
                    "WHERE indexname IN ('ix_wards_geom_gist', 'ix_plan_placements_geom_gist')"
                )
            ).all()
        }
        assert gist_names == {"ix_wards_geom_gist", "ix_plan_placements_geom_gist"}

        for tbl in ("decision_logs", "voice_credit_transactions"):
            for mut_sql in (f"UPDATE {tbl} SET reason = 'tampered'", f"DELETE FROM {tbl}"):
                sp = s.begin_nested()
                with pytest.raises(DBAPIError, match="append-only"):
                    s.execute(text(mut_sql))
                sp.rollback()
