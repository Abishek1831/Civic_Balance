from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.security.jwt import create_token
from tests.conftest import TEST_PASSWORD, login_as, login_session


def test_health_and_readiness(client: TestClient) -> None:
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    r = client.get("/api/ready")
    assert r.status_code == 200
    assert r.json()["database"] == "connected"
    assert "X-Request-ID" in r.headers
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_register_prevents_privilege_escalation(client: TestClient) -> None:
    bad = client.post(
        "/api/auth/register",
        json={
            "name": "Attacker",
            "email": "attacker@example.com",
            "password": "StrongPassword!123",
            "role": "municipal",
        },
    )
    assert bad.status_code == 403
    assert bad.json()["code"] == "PRIVILEGED_ROLE_FORBIDDEN"

    ok = client.post(
        "/api/auth/register",
        json={
            "name": "Citizen Meena",
            "email": "meena@example.com",
            "password": "StrongPassword!123",
            "wardId": "ward-01",
        },
    )
    assert ok.status_code == 201
    data = ok.json()
    assert data["user"]["role"] == "resident"
    assert data["accessToken"]
    assert data["refreshToken"]

    dup = client.post(
        "/api/auth/register",
        json={
            "name": "Citizen Meena",
            "email": "meena@example.com",
            "password": "StrongPassword!123",
        },
    )
    assert dup.status_code == 409


def test_invalid_expired_and_wrong_type_tokens(client: TestClient) -> None:
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401

    expired, _, _ = create_token("user-res-01", "resident", "access", timedelta(seconds=-10))
    res_exp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert res_exp.status_code == 401
    assert res_exp.json()["code"] == "TOKEN_EXPIRED"

    session = login_session(client, "resident@wardwise.local")
    res_wrong_type = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {session['refreshToken']}"},
    )
    assert res_wrong_type.status_code == 401
    assert res_wrong_type.json()["code"] == "INVALID_TOKEN_TYPE"


def test_refresh_rotation_reuse_detection_and_logout(client: TestClient) -> None:
    s1 = login_session(client, "resident@wardwise.local")
    r1 = s1["refreshToken"]

    rot = client.post("/api/auth/refresh", json={"refreshToken": r1})
    assert rot.status_code == 200
    r2 = rot.json()["refreshToken"]
    assert r2 != r1

    # Replaying old token r1 must fail AND revoke the whole family including r2
    replay = client.post("/api/auth/refresh", json={"refreshToken": r1})
    assert replay.status_code == 401
    assert replay.json()["code"] == "REFRESH_TOKEN_REUSED"

    after_family_revoke = client.post("/api/auth/refresh", json={"refreshToken": r2})
    assert after_family_revoke.status_code == 401

    # Fresh login + explicit logout
    s2 = login_session(client, "resident@wardwise.local", TEST_PASSWORD)
    out = client.post("/api/auth/logout", json={"refreshToken": s2["refreshToken"]})
    assert out.status_code == 200
    assert client.post("/api/auth/refresh", json={"refreshToken": s2["refreshToken"]}).status_code == 401


def test_rbac_matrix_anonymous_and_roles(client: TestClient) -> None:
    res_headers = login_as(client, "resident@wardwise.local")
    ana_headers = login_as(client, "analyst@wardwise.local")
    yfc_headers = login_as(client, "youth@wardwise.local")
    mun_headers = login_as(client, "municipal@wardwise.local")

    # Anonymous calls
    assert (
        client.post(
            "/api/decisions", json={"planId": "plan-w01-drainage", "action": "approved", "reason": "x"}
        ).status_code
        == 401
    )
    assert client.post("/api/optimization/run", json={"budgetLimitInr": 5000000}).status_code == 401
    assert client.get("/api/voting/credits").status_code == 401
    assert client.get("/api/notifications").status_code == 401

    # Non-municipal cannot decide
    for hdrs in (res_headers, ana_headers, yfc_headers):
        r = client.post(
            "/api/decisions",
            headers=hdrs,
            json={"planId": "plan-w01-drainage", "action": "approved", "reason": "Trying to bypass RBAC"},
        )
        assert r.status_code == 403

    # Resident & youth cannot run optimizer or view SMS logs
    assert (
        client.post("/api/optimization/run", headers=res_headers, json={"budgetLimitInr": 5000000}).status_code == 403
    )
    assert (
        client.post("/api/optimization/run", headers=yfc_headers, json={"budgetLimitInr": 5000000}).status_code == 403
    )
    assert client.get("/api/sms/logs", headers=res_headers).status_code == 403
    assert client.get("/api/sms/logs", headers=ana_headers).status_code == 200
    assert client.get("/api/sms/logs", headers=mun_headers).status_code == 200

    # Non-council cannot submit council reviews
    assert (
        client.post(
            "/api/council/reviews",
            headers=res_headers,
            json={"planId": "plan-w01-drainage", "recommendation": "Unauthorized review attempt"},
        ).status_code
        == 403
    )


def test_production_safety_guardrails() -> None:
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        Settings(environment="production", jwt_secret_key="short").validate_production_safety()

    with pytest.raises(ValueError, match="Wildcard CORS"):
        Settings(
            environment="production",
            jwt_secret_key="a" * 40,
            cors_origins="*",
        ).validate_production_safety()

    with pytest.raises(ValueError, match="ALLOW_DEMO_SEED"):
        Settings(
            environment="production",
            jwt_secret_key="a" * 40,
            cors_origins="https://civicbalance.example",
            allow_demo_seed=True,
        ).validate_production_safety()
