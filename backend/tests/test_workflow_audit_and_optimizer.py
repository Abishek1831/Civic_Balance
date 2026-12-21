from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.integrations.contracts import CandidatePlanForOptimizer, OptimizerInput
from app.models.governance import DecisionLog
from app.optimizer.engine import ReferenceOptimizerAdapter
from tests.conftest import login_as


def test_approval_workflow_state_machine_and_audit_immutability(client: TestClient, test_env) -> None:
    TestingSession, _ = test_env
    res_hdrs = login_as(client, "resident@wardwise.local")
    mun_hdrs = login_as(client, "municipal@wardwise.local")

    # Create a draft plan -> approving a draft is an illegal state transition
    draft = client.post(
        "/api/plans",
        headers=res_hdrs,
        json={
            "wardId": "ward-01",
            "title": "Draft Cannot Approve",
            "budgetPool": "municipal",
            "placements": [{"interventionId": "storm-drain", "x": 8, "y": 7}],
        },
    ).json()
    illegal = client.post(
        "/api/decisions",
        headers=mun_hdrs,
        json={"planId": draft["id"], "action": "approved", "reason": "Trying to approve draft"},
    )
    assert illegal.status_code == 409
    assert illegal.json()["code"] == "ILLEGAL_STATE_TRANSITION"

    # Missing reason rejected
    no_reason = client.post(
        "/api/decisions",
        headers=mun_hdrs,
        json={"planId": "plan-w01-drainage", "action": "approved", "reason": "   "},
    )
    assert no_reason.status_code == 422
    assert no_reason.json()["code"] == "REASON_REQUIRED"

    # Approve valid submitted plan -> creates project + audit record + notification
    ok = client.post(
        "/api/decisions",
        headers=mun_hdrs,
        json={"planId": "plan-w01-drainage", "action": "approved", "reason": "Strongest flood impact for Ward 01."},
    )
    assert ok.status_code == 201
    assert ok.json()["previousState"] == "submitted"
    assert ok.json()["newState"] == "approved"

    # Duplicate approval blocked
    dup = client.post(
        "/api/decisions",
        headers=mun_hdrs,
        json={"planId": "plan-w01-drainage", "action": "approved", "reason": "Duplicate click"},
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "DUPLICATE_APPROVAL"

    # Public decision log never exposes emails or phone numbers
    pub_log = client.get("/api/decision-log")
    assert pub_log.status_code == 200
    serialized = str(pub_log.json())
    assert "municipal@wardwise.local" not in serialized
    assert "+919876543220" not in serialized

    # ORM append-only enforcement on DecisionLog
    with TestingSession() as s:
        entry = s.scalar(select(DecisionLog).limit(1))
        assert entry is not None
        entry.reason = "Tampered reason"
        with pytest.raises(ValueError, match="append-only"):
            s.commit()
        s.rollback()

    with TestingSession() as s:
        entry = s.scalar(select(DecisionLog).limit(1))
        s.delete(entry)
        with pytest.raises(ValueError, match="append-only"):
            s.commit()
        s.rollback()


def test_concurrent_approvals_do_not_duplicate_or_overspend(client: TestClient) -> None:
    mun_hdrs = login_as(client, "municipal@wardwise.local")

    def approve_once(i: int) -> int:
        r = client.post(
            "/api/decisions",
            headers=mun_hdrs,
            json={"planId": "plan-w05-drain-water", "action": "approved", "reason": f"Concurrent approval {i}"},
        )
        return r.status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(approve_once, range(4)))

    assert results.count(201) == 1
    assert all(code in (201, 409) for code in results)


def test_optimizer_scenarios_whatif_infeasibility_and_dependencies(client: TestClient) -> None:
    ana_hdrs = login_as(client, "analyst@wardwise.local")

    comp = client.post(
        "/api/optimization/compare",
        headers=ana_hdrs,
        json={"budgetPool": "municipal", "budgetLimitInr": 5000000, "minHighNeedWards": 2},
    )
    assert comp.status_code == 200
    data = comp.json()
    for stype in ("popularity", "need", "balanced"):
        sc = data["scenarios"][stype]
        assert sc["feasible"] is True
        assert sc["totalCostInr"] <= 5000000
        assert sc["adapterStatus"] == "reference_ortools_awaiting_m4"

    # Low budget -> explicit infeasibility explanation (never fabricated!)
    infeas = client.post(
        "/api/optimization/run",
        headers=ana_hdrs,
        json={"scenarioType": "balanced", "budgetPool": "municipal", "budgetLimitInr": 50000, "minHighNeedWards": 2},
    )
    assert infeas.status_code == 201
    assert infeas.json()["feasible"] is False
    assert infeas.json()["infeasibilityReason"]
    assert infeas.json()["selectedPlans"] == []

    # What-if scenario stored and retrievable
    sid = infeas.json()["id"]
    fetched = client.get(f"/api/optimization/scenarios/{sid}", headers=ana_hdrs)
    assert fetched.status_code == 200

    # Unit check: OR-Tools enforces dependency constraint (plan B requires plan A)
    opt = ReferenceOptimizerAdapter()
    req = OptimizerInput(
        scenario_type="balanced",
        budget_pool="municipal",
        budget_limit_inr=200000,
        min_high_need_wards=0,
        high_need_threshold=0.8,
        max_concurrent_crews=3,
        one_plan_per_ward=False,
        candidates=[
            CandidatePlanForOptimizer("A", "ward-01", "Prereq A", "municipal", 150000, 10, 40.0, 0.7, 10, 40.0, 100),
            CandidatePlanForOptimizer("B", "ward-02", "Dependent B", "municipal", 150000, 10, 99.0, 0.9, 99, 99.0, 500),
        ],
        dependencies={"B": ["A"]},
    )
    out = opt.optimize(req, {"version": "test"})
    selected_ids = [p["plan_id"] for p in out["selected_plans"]]
    assert "B" not in selected_ids  # Cannot pick B without A within 200k budget
