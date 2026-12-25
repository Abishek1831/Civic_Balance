from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.data_loader import load_parameters_config
from app.gis.adapter import ReferenceGISAdapter
from app.simulation.engine import ReferenceSimulationAdapter
from tests.conftest import login_as


def test_wards_twin_and_catalogue_filtering(client: TestClient) -> None:
    wards = client.get("/api/wards")
    assert wards.status_code == 200
    assert len(wards.json()) == 5
    assert all(w["isSynthetic"] is True for w in wards.json())

    w1 = client.get("/api/wards/ward-01")
    assert w1.status_code == 200
    assert w1.json()["municipalBudgetInr"] == 1200000

    assert client.get("/api/wards/ward-missing").status_code == 404

    twin = client.get("/api/wards/ward-01/twin")
    assert twin.status_code == 200
    grid = twin.json()
    assert grid["width"] == 18 and grid["height"] == 14
    assert len(grid["layers"]["elevation"]) == 14

    cat_all = client.get("/api/catalogue")
    assert cat_all.status_code == 200
    assert len(cat_all.json()) == 12

    cat_flood = client.get("/api/catalogue?category=flood")
    assert cat_flood.status_code == 200
    assert all(i["category"] == "flood" for i in cat_flood.json())

    cat_csr = client.get("/api/catalogue?pool=csr")
    assert cat_csr.status_code == 200
    assert all("csr" in i["allowedPools"] for i in cat_csr.json())

    # Tamil search works
    cat_ta = client.get("/api/catalogue?search=மழைநீர்")
    assert cat_ta.status_code == 200
    assert len(cat_ta.json()) >= 2


def test_plan_validation_hard_gates_and_server_cost(client: TestClient) -> None:
    hdrs = login_as(client, "resident@wardwise.local")

    # Empty plan fails submission
    empty = client.post(
        "/api/plans",
        headers=hdrs,
        json={"wardId": "ward-01", "title": "Empty Draft", "budgetPool": "municipal", "placements": []},
    )
    assert empty.status_code == 201
    empty_id = empty.json()["id"]
    assert client.post(f"/api/plans/{empty_id}/submit", headers=hdrs).status_code == 422

    # Missing dependency (tank-connection without rainwater-tank)
    dep = client.post(
        "/api/plans/validate",
        json={
            "wardId": "ward-01",
            "title": "Missing Tank",
            "budgetPool": "municipal",
            "placements": [{"interventionId": "tank-connection", "x": 8, "y": 7}],
        },
    )
    assert dep.status_code == 200
    assert dep.json()["valid"] is False
    assert len(dep.json()["missingDependencies"]) == 1

    # Private land / building placement rejected
    priv = client.post(
        "/api/plans/validate",
        json={
            "wardId": "ward-01",
            "title": "On Building",
            "budgetPool": "municipal",
            "placements": [{"interventionId": "storm-drain", "x": 2, "y": 2}],
        },
    )
    assert priv.status_code == 200
    assert priv.json()["valid"] is False

    # Over-budget rejected (CSR pool for ward-01 is 300,000; 2 storm drains = 440,000)
    over = client.post(
        "/api/plans/validate",
        json={
            "wardId": "ward-01",
            "title": "Over CSR Budget",
            "budgetPool": "csr",
            "placements": [
                {"interventionId": "storm-drain", "x": 8, "y": 7},
                {"interventionId": "storm-drain", "x": 10, "y": 7},
            ],
        },
    )
    assert over.status_code == 200
    assert over.json()["valid"] is False
    assert over.json()["totalCostInr"] == 440000

    # Pool eligibility gate (waste-point is municipal-only)
    inelig = client.post(
        "/api/plans/validate",
        json={
            "wardId": "ward-01",
            "title": "Wrong Pool",
            "budgetPool": "csr",
            "placements": [{"interventionId": "waste-point", "x": 8, "y": 7}],
        },
    )
    assert inelig.status_code == 200
    assert inelig.json()["valid"] is False

    # Server ignores fabricated totalCostInr in request body and computes real cost (220000 + 110000)
    created = client.post(
        "/api/plans",
        headers=hdrs,
        json={
            "wardId": "ward-01",
            "title": "Real Cost Check",
            "budgetPool": "municipal",
            "totalCostInr": 1,
            "placements": [
                {"interventionId": "storm-drain", "x": 8, "y": 7},
                {"interventionId": "bio-swale", "x": 9, "y": 7},
            ],
        },
    )
    assert created.status_code == 201
    assert created.json()["totalCostInr"] == 330000


def test_plan_ownership_versioning_fork_and_immutability(client: TestClient) -> None:
    r1 = login_as(client, "resident@wardwise.local")
    r2 = login_as(client, "resident2@wardwise.local")

    # Resident 1 creates private draft
    p = client.post(
        "/api/plans",
        headers=r1,
        json={
            "wardId": "ward-01",
            "title": "Private Drain Plan",
            "visibility": "private",
            "budgetPool": "municipal",
            "placements": [{"interventionId": "storm-drain", "x": 8, "y": 7}],
        },
    )
    assert p.status_code == 201
    pid = p.json()["id"]

    # IDOR: Resident 2 cannot view or patch Resident 1's private draft
    assert client.get(f"/api/plans/{pid}", headers=r2).status_code == 403
    assert client.patch(f"/api/plans/{pid}", headers=r2, json={"title": "Hacked"}).status_code == 403
    assert client.post(f"/api/plans/{pid}/fork", headers=r2).status_code == 403

    # Resident 1 updates, versions, makes public, and submits
    upd = client.patch(
        f"/api/plans/{pid}",
        headers=r1,
        json={"visibility": "public", "title": "Updated Drain Plan"},
    )
    assert upd.status_code == 200
    assert upd.json()["currentVersion"] == 2

    sub = client.post(f"/api/plans/{pid}/submit", headers=r1)
    assert sub.status_code == 200
    assert sub.json()["status"] == "submitted"

    # Submitted plan cannot be edited anymore
    edit_after = client.patch(f"/api/plans/{pid}", headers=r1, json={"title": "Illegal Edit"})
    assert edit_after.status_code == 409
    assert edit_after.json()["code"] == "PLAN_IMMUTABLE"

    versions = client.get(f"/api/plans/{pid}/versions")
    assert versions.status_code == 200
    assert len(versions.json()) >= 3
    assert versions.json()[0]["isImmutable"] is True

    # Resident 2 can fork a public plan
    fork = client.post(f"/api/plans/{pid}/fork", headers=r2, json={"title": "Forked Variant"})
    assert fork.status_code == 201
    assert fork.json()["forkedFromPlanId"] == pid
    assert fork.json()["status"] == "draft"


def test_simulation_cache_async_score_and_drain_monotonicity(client: TestClient) -> None:
    hdrs = login_as(client, "resident@wardwise.local")
    # Repeat simulation on seeded plan hits cache
    sim1 = client.post("/api/plans/plan-w01-drainage/simulate", json={"eventId": "monsoon-50yr"})
    assert sim1.status_code == 200
    assert sim1.json()["isSimulatedEstimate"] is True
    assert sim1.json()["cached"] is True

    # Different event invalidates cache key and runs fresh
    sim_heat = client.post("/api/plans/plan-w01-drainage/simulate", json={"eventId": "heatwave-summer"})
    assert sim_heat.status_code == 200
    assert sim_heat.json()["cached"] is False
    assert sim_heat.json()["eventId"] == "heatwave-summer"

    # Background task simulation mode
    p = client.post(
        "/api/plans",
        headers=hdrs,
        json={
            "wardId": "ward-02",
            "title": "Async Test Plan",
            "visibility": "public",
            "budgetPool": "municipal",
            "placements": [{"interventionId": "tree-cluster", "x": 8, "y": 7}],
        },
    ).json()
    async_sim = client.post(
        f"/api/plans/{p['id']}/simulate",
        headers=hdrs,
        json={"eventId": "monsoon-50yr", "runAsync": True},
    )
    assert async_sim.status_code == 200
    sim_id = async_sim.json()["simulationId"]
    polled = client.get(f"/api/plans/{p['id']}/simulations/{sim_id}", headers=hdrs)
    assert polled.status_code == 200
    assert polled.json()["status"] in ("queued", "running", "completed")

    # Scoring rubric weights sum to 1.0
    card = client.post("/api/plans/plan-w01-drainage/score")
    assert card.status_code == 200
    weights_sum = sum(c["weight"] for c in card.json()["components"])
    assert abs(weights_sum - 1.0) < 1e-6

    # Drain monotonicity invariant: adding a storm drain never increases peak flooded households
    gis = ReferenceGISAdapter()
    sim_engine = ReferenceSimulationAdapter()
    params = load_parameters_config()
    ev = dict(params["design_events"]["monsoon-50yr"])
    ev["id"] = "monsoon-50yr"
    grid = gis.build_ward_grid("ward-01", 13.0827, 80.2707, True)
    base_res = sim_engine.simulate(
        grid, {"id": "b", "placements": []}, ev, {}, params, {"households": 1420, "needIndex": 0.89}
    )
    drain_res = sim_engine.simulate(
        grid,
        {"id": "d", "placements": [{"intervention_id": "storm-drain", "x": 10, "y": 8}]},
        ev,
        {},
        params,
        {"households": 1420, "needIndex": 0.89},
    )
    assert drain_res["indicators"]["households_flooded_after"] <= base_res["indicators"]["households_flooded_after"]


def test_leaderboard_sorting_filtering_and_pagination(client: TestClient) -> None:
    all_lb = client.get("/api/leaderboard?page=1&page_size=5")
    assert all_lb.status_code == 200
    assert "X-Total-Count" in all_lb.headers
    assert len(all_lb.json()) <= 5

    # Sorted by score descending
    scores = [e["scoreCard"]["totalScore"] for e in all_lb.json()]
    assert scores == sorted(scores, reverse=True)

    # Filtered by ward
    w1_lb = client.get("/api/wards/ward-01/leaderboard?sort_by=cost")
    assert w1_lb.status_code == 200
    assert all(e["wardId"] == "ward-01" for e in w1_lb.json())
    costs = [e["totalCostInr"] for e in w1_lb.json()]
    assert costs == sorted(costs)
