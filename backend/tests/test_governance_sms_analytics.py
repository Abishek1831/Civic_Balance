from __future__ import annotations

from fastapi.testclient import TestClient

from scripts.seed import seed_database
from tests.conftest import login_as


def test_youth_council_mandatory_response_workflow(client: TestClient) -> None:
    yfc_hdrs = login_as(client, "youth@wardwise.local")
    mun_hdrs = login_as(client, "municipal@wardwise.local")
    res_hdrs = login_as(client, "resident@wardwise.local")

    # Seeded pending review exists
    pending = client.get("/api/council/reviews?unanswered_only=true")
    assert pending.status_code == 200
    assert len(pending.json()) >= 1

    # Youth Council creates new review
    rev = client.post(
        "/api/council/reviews",
        headers=yfc_hdrs,
        json={
            "planId": "plan-w05-essentials",
            "climateLens": "Extreme heat and sanitation equity",
            "recommendation": "Include shade trees near the toilet block for summer cooling.",
            "suggestedStance": "support_with_conditions",
        },
    )
    assert rev.status_code == 201
    rid = rev.json()["id"]
    assert rev.json()["status"] == "pending"

    # Resident cannot respond to council review
    assert (
        client.post(
            f"/api/council/reviews/{rid}/respond",
            headers=res_hdrs,
            json={"responseText": "Not authorized", "decisionAlignment": "noted"},
        ).status_code
        == 403
    )

    # Municipal officer responds
    resp = client.post(
        f"/api/council/reviews/{rid}/respond",
        headers=mun_hdrs,
        json={
            "responseText": "Accepted: we will include native shade trees in tender BOQ.",
            "decisionAlignment": "accepted",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "responded"
    assert resp.json()["response"]["decisionAlignment"] == "accepted"

    # Duplicate response rejected
    dup = client.post(
        f"/api/council/reviews/{rid}/respond",
        headers=mun_hdrs,
        json={"responseText": "Trying twice", "decisionAlignment": "noted"},
    )
    assert dup.status_code == 409


def test_projects_milestones_and_outcome_label_separation(client: TestClient) -> None:
    mun_hdrs = login_as(client, "municipal@wardwise.local")
    projects = client.get("/api/projects").json()
    assert len(projects) >= 1
    pid = projects[0]["id"]
    assert projects[0]["estimatedImpact"]["label"] == "estimated"
    assert projects[0]["plannedImpact"]["label"] == "planned"
    assert projects[0]["verifiedImpact"] is None

    ms = client.post(
        f"/api/projects/{pid}/milestones",
        headers=mun_hdrs,
        json={
            "title": "Tank Foundation Completed",
            "plannedSpendInr": 60000,
            "actualSpendInr": 58000,
            "status": "completed",
            "completionPercent": 100,
        },
    )
    assert ms.status_code == 201

    upd = client.patch(
        f"/api/projects/{pid}/status",
        headers=mun_hdrs,
        json={
            "status": "in_progress",
            "verifiedImpact": {"measuredWaterStorageLiters": 20000},
            "reason": "Phase 1 tank foundation inspected on site.",
        },
    )
    assert upd.status_code == 200
    assert upd.json()["verifiedImpact"]["label"] == "verified"
    assert upd.json()["verifiedImpact"]["isSimulatedEstimate"] is False


def test_notifications_and_tamil_english_comments(client: TestClient) -> None:
    res1 = login_as(client, "resident@wardwise.local")
    res2 = login_as(client, "resident2@wardwise.local")

    tamil_text = "இந்த மழைநீர் வடிகால் திட்டம் எங்கள் தெருவிற்கு மிகவும் அவசியம். Thank you!"
    c = client.post(
        "/api/plans/plan-w01-drainage/comments",
        headers=res1,
        json={"body": tamil_text, "language": "mixed"},
    )
    assert c.status_code == 201
    cid = c.json()["id"]
    assert c.json()["body"] == tamil_text

    listed = client.get("/api/plans/plan-w01-drainage/comments")
    assert listed.status_code == 200
    assert any(x["body"] == tamil_text for x in listed.json())

    # Resident 2 cannot delete Resident 1's comment
    assert client.delete(f"/api/comments/{cid}", headers=res2).status_code == 403
    assert client.delete(f"/api/comments/{cid}", headers=res1).status_code == 200

    # Notification read flow
    mun = login_as(client, "municipal@wardwise.local")
    client.post(
        "/api/decisions",
        headers=mun,
        json={"planId": "plan-w01-drainage", "action": "under_review", "reason": "Queued for technical check."},
    )
    notifs = client.get("/api/notifications", headers=res1)
    assert notifs.status_code == 200
    assert len(notifs.json()) >= 1
    nid = notifs.json()[0]["id"]
    assert client.patch(f"/api/notifications/{nid}/read", headers=res2).status_code == 403
    assert client.patch(f"/api/notifications/{nid}/read", headers=res1).json()["isRead"] is True


def test_sms_simulator_and_analytics_and_seed_idempotency(client: TestClient, test_env) -> None:
    TestingSession, _ = test_env

    # STATUS
    s_ok = client.post(
        "/api/sms/simulate", json={"phoneNumber": "+919876543210", "message": "STATUS plan-w01-drainage"}
    )
    assert s_ok.status_code == 200
    assert s_ok.json()["isSimulated"] is True
    assert "[SIMULATED]" in s_ok.json()["replyMessage"]

    # REPORT
    r_ok = client.post(
        "/api/sms/simulate", json={"phoneNumber": "+919876543210", "message": "REPORT ward-01 Drain blocked"}
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["command"] == "REPORT"

    # ENDORSE via registered phone
    e_ok = client.post(
        "/api/sms/simulate", json={"phoneNumber": "+919876543210", "message": "ENDORSE plan-w01-drainage 2"}
    )
    assert e_ok.status_code == 200
    assert e_ok.json()["status"] == "processed"

    # ENDORSE via unregistered phone rejected
    e_bad = client.post(
        "/api/sms/simulate", json={"phoneNumber": "+910000000000", "message": "ENDORSE plan-w01-drainage 2"}
    )
    assert e_bad.status_code == 200
    assert e_bad.json()["status"] == "rejected"

    # Unknown command rejected
    u_bad = client.post("/api/sms/simulate", json={"phoneNumber": "+919876543210", "message": "FOOBAR 123"})
    assert u_bad.status_code == 200
    assert u_bad.json()["command"] == "UNKNOWN"

    # Analytics
    dash = client.get("/api/analytics/dashboard").json()
    assert dash["totalMunicipalBudgetInr"] == 5000000
    assert dash["approvedProjects"] >= 1

    fair = client.get("/api/analytics/fairness?include_geojson=true").json()
    assert 0.0 <= fair["giniOfCoverage"] <= 1.0
    assert "ward-05" in fair["highNeedWardsWithoutFundedPlans"]
    assert fair["geojson"]["type"] == "FeatureCollection"

    impact = client.get("/api/analytics/impact").json()
    assert impact["estimatedSummary"]["isSimulatedEstimate"] is True
    assert impact["verifiedSummary"]["projectsWithMeasuredVerification"] == 0

    # Re-running seed is completely idempotent (0 new rows added)
    with TestingSession() as s:
        summary = seed_database(s, allow_demo_users=True, demo_password="TestPass!2026")
        assert all(v == 0 for v in summary.values()), summary
