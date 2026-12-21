from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from tests.conftest import login_as


def test_quadratic_voting_rules_and_idempotency(client: TestClient) -> None:
    hdrs = login_as(client, "resident@wardwise.local")

    # Initial balance = 100 credits
    cred0 = client.get("/api/voting/credits", headers=hdrs).json()
    assert cred0["creditsRemaining"] == 100
    assert cred0["perPlanVoteCap"] == 5

    # Invalid vote quantities rejected (negative, zero, fractional)
    assert (
        client.post(
            "/api/plans/plan-w01-drainage/endorse", headers=hdrs, json={"votes": 0, "idempotencyKey": "k-zero"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/plans/plan-w01-drainage/endorse", headers=hdrs, json={"votes": -2, "idempotencyKey": "k-neg"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/plans/plan-w01-drainage/endorse", headers=hdrs, json={"votes": 1.5, "idempotencyKey": "k-frac"}
        ).status_code
        == 422
    )

    # Above per-plan cap rejected
    assert (
        client.post(
            "/api/plans/plan-w01-drainage/endorse", headers=hdrs, json={"votes": 6, "idempotencyKey": "k-cap"}
        ).status_code
        == 422
    )

    # 3 votes = 9 credits
    e1 = client.post(
        "/api/plans/plan-w01-drainage/endorse",
        headers=hdrs,
        json={"votes": 3, "idempotencyKey": "idem-vote-001"},
    )
    assert e1.status_code == 201
    assert e1.json()["creditCost"] == 9
    assert e1.json()["creditsRemaining"] == 91
    assert e1.json()["idempotentReplay"] is False

    # Same idempotency key replays cleanly without double-charging
    replay = client.post(
        "/api/plans/plan-w01-drainage/endorse",
        headers=hdrs,
        json={"votes": 3, "idempotencyKey": "idem-vote-001"},
    )
    assert replay.status_code == 201
    assert replay.json()["idempotentReplay"] is True
    assert replay.json()["creditsRemaining"] == 91

    # Different idempotency key on same plan is a duplicate ballot -> 409
    dup = client.post(
        "/api/plans/plan-w01-drainage/endorse",
        headers=hdrs,
        json={"votes": 1, "idempotencyKey": "idem-vote-002"},
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "DUPLICATE_BALLOT"

    # Spend 25 credits (5^2) on another plan -> 66 left
    e2 = client.post(
        "/api/plans/plan-w01-roadpark/endorse",
        headers=hdrs,
        json={"votes": 5, "idempotencyKey": "idem-vote-003"},
    )
    assert e2.status_code == 201
    assert e2.json()["creditCost"] == 25
    assert e2.json()["creditsRemaining"] == 66

    # Spend 25 on 3rd plan (41 left), 25 on 4th plan (16 left), then try 5 votes (25 > 16) -> 422
    assert (
        client.post(
            "/api/plans/plan-w02-canopy/endorse", headers=hdrs, json={"votes": 5, "idempotencyKey": "idem-vote-004"}
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/plans/plan-w04-market-road/endorse",
            headers=hdrs,
            json={"votes": 5, "idempotencyKey": "idem-vote-005"},
        ).status_code
        == 201
    )
    insuff = client.post(
        "/api/plans/plan-w05-essentials/endorse", headers=hdrs, json={"votes": 5, "idempotencyKey": "idem-vote-006"}
    )
    assert insuff.status_code == 422
    assert insuff.json()["code"] == "INSUFFICIENT_CREDITS"

    cred_final = client.get("/api/voting/credits", headers=hdrs).json()
    assert cred_final["creditsRemaining"] == 16
    assert cred_final["creditsSpent"] == 84


def test_concurrent_endorsements_preserve_consistency(client: TestClient) -> None:
    hdrs = login_as(client, "resident2@wardwise.local")

    # 5 simultaneous requests for the SAME plan -> at most 1 succeeds
    def vote_same(i: int) -> int:
        r = client.post(
            "/api/plans/plan-w01-drainage/endorse",
            headers=hdrs,
            json={"votes": 3, "idempotencyKey": f"race-same-{i}"},
        )
        return r.status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        statuses = list(pool.map(vote_same, range(5)))

    assert statuses.count(201) == 1
    assert all(s in (201, 409) for s in statuses)

    # Now attempt 5 simultaneous votes across 5 DIFFERENT plans costing 5^2=25 each (only 91 left -> max 3 succeed!)
    targets = [
        "plan-w01-roadpark",
        "plan-w02-canopy",
        "plan-w03-ridge-swale",
        "plan-w04-market-road",
        "plan-w05-essentials",
    ]

    def vote_diff(item: tuple[int, str]) -> int:
        idx, pid = item
        r = client.post(
            f"/api/plans/{pid}/endorse",
            headers=hdrs,
            json={"votes": 5, "idempotencyKey": f"race-diff-{idx}"},
        )
        return r.status_code

    with ThreadPoolExecutor(max_workers=5) as pool:
        diff_statuses = list(pool.map(vote_diff, enumerate(targets)))

    assert diff_statuses.count(201) <= 3
    cred = client.get("/api/voting/credits", headers=hdrs).json()
    assert cred["creditsRemaining"] >= 0
    assert cred["creditsSpent"] + cred["creditsRemaining"] == 100
