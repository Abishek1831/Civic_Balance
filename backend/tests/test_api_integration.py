from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.auth import hash_password
from backend.app.main import app
from backend.app.seed import _seed_relational_db
from backend.app.simulation.engine import clear_simulation_cache, simulate_plan
from backend.app.store import store


class TestApiIntegration(unittest.TestCase):
    def setUp(self) -> None:
        store.reset_and_seed()
        clear_simulation_cache()
        self.client = TestClient(app)

    def _login(self, email: str, password: str = "demo1234") -> str:
        res = self.client.post("/api/auth/login", json={"email": email, "password": password})
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()["access_token"]

    def _auth_header(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def test_health_endpoint(self) -> None:
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["counts"]["wards"], 5)
        self.assertGreaterEqual(body["counts"]["plans"], 5)

    def test_salted_password_hashes_are_unique(self) -> None:
        h1 = hash_password("same-secret")
        h2 = hash_password("same-secret")
        self.assertNotEqual(h1, h2)
        self.assertTrue(h1.startswith("pbkdf2_sha256$"))

    def test_register_blocks_privileged_role_escalation(self) -> None:
        blocked = self.client.post(
            "/api/auth/register",
            json={
                "name": "Attacker",
                "email": "attacker@wardwise.local",
                "password": "password123",
                "role": "municipal",
            },
        )
        self.assertEqual(blocked.status_code, 403)

        ok = self.client.post(
            "/api/auth/register",
            json={
                "name": "New Resident",
                "email": "newres@wardwise.local",
                "password": "password123",
                "role": "resident",
            },
        )
        self.assertEqual(ok.status_code, 201)
        self.assertEqual(ok.json()["user"]["role"], "resident")

    def test_stateless_plan_validate(self) -> None:
        valid = self.client.post(
            "/api/plans/validate",
            json={
                "ward_id": "ward-01",
                "budget_pool": "municipal",
                "placements": [{"type": "storm_drain", "x": 10, "y": 8}],
            },
        )
        self.assertEqual(valid.status_code, 200)
        self.assertTrue(valid.json()["valid"])

        invalid = self.client.post(
            "/api/plans/validate",
            json={
                "ward_id": "ward-01",
                "budget_pool": "municipal",
                "placements": [
                    {"type": "storm_drain", "x": 2, "y": 4},  # private building
                    {"type": "composting_unit", "x": 8, "y": 10},  # missing waste_point
                ],
            },
        )
        self.assertEqual(invalid.status_code, 200)
        body = invalid.json()
        self.assertFalse(body["valid"])
        self.assertGreaterEqual(len(body["gate_failures"]), 2)

    def test_fork_is_deep_copy_and_ownership_enforced(self) -> None:
        res_token = self._login("resident@wardwise.local")
        reg = self.client.post(
            "/api/auth/register",
            json={"name": "Other User", "email": "other@wardwise.local", "password": "password123", "role": "resident"},
        )
        other_token = reg.json()["access_token"]

        forked = self.client.post(
            "/api/plans/plan-w01-drain/fork",
            headers=self._auth_header(other_token),
        )
        self.assertEqual(forked.status_code, 201)
        fork_id = forked.json()["id"]
        orig_len = len(store.plans["plan-w01-drain"]["placements"])

        # Original owner cannot edit other user's fork
        forbidden = self.client.put(
            f"/api/plans/{fork_id}",
            headers=self._auth_header(res_token),
            json={"title": "Hijacked"},
        )
        self.assertEqual(forbidden.status_code, 403)

        # Fork owner mutates fork; original plan remains untouched
        edited = self.client.put(
            f"/api/plans/{fork_id}",
            headers=self._auth_header(other_token),
            json={"placements": [{"type": "streetlight", "x": 6, "y": 7}]},
        )
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(len(store.plans["plan-w01-drain"]["placements"]), orig_len)
        self.assertEqual(len(store.plans[fork_id]["placements"]), 1)

    def test_wallet_and_endorsement_sync(self) -> None:
        token = self._login("resident@wardwise.local")
        wallet0 = self.client.get("/api/endorsements/wallet", headers=self._auth_header(token))
        self.assertEqual(wallet0.status_code, 200)
        self.assertEqual(wallet0.json()["total_credits"], 100)
        self.assertEqual(wallet0.json()["remaining_credits"], 100)
        self.assertEqual(wallet0.json()["per_plan_vote_cap"], 5)

        endorsed = self.client.post(
            "/api/plans/plan-w01-drain/endorse",
            headers=self._auth_header(token),
            json={"votes": 3},
        )
        self.assertEqual(endorsed.status_code, 200)
        self.assertEqual(endorsed.json()["credits_remaining"], 91)
        self.assertEqual(endorsed.json()["votes_by_plan"]["plan-w01-drain"], 3)

    def test_decision_blocks_failing_gates_and_locks_approved_plan(self) -> None:
        res_token = self._login("resident@wardwise.local")
        mun_token = self._login("municipal@wardwise.local")

        # Create invalid draft (missing waste_point for composting_unit)
        bad = self.client.post(
            "/api/plans",
            headers=self._auth_header(res_token),
            json={
                "ward_id": "ward-01",
                "title": "Invalid Compost Plan",
                "budget_pool": "municipal",
                "placements": [{"type": "composting_unit", "x": 8, "y": 10}],
            },
        )
        self.assertEqual(bad.status_code, 201)
        bad_id = bad.json()["id"]

        blocked = self.client.post(
            "/api/decisions",
            headers=self._auth_header(mun_token),
            json={"plan_id": bad_id, "action": "approve", "reason": "Trying to bypass gate."},
        )
        self.assertEqual(blocked.status_code, 400)

        # Approving valid plan records pending_council_responses and locks edits
        ok = self.client.post(
            "/api/decisions",
            headers=self._auth_header(mun_token),
            json={"plan_id": "plan-w01-drain", "action": "approve", "reason": "Critical flood reduction."},
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["pending_council_responses"], 1)

        locked = self.client.put(
            "/api/plans/plan-w01-drain",
            headers=self._auth_header(res_token),
            json={"title": "Edited After Approval"},
        )
        self.assertEqual(locked.status_code, 409)

    def test_sms_vote_updates_support_and_deduplicates(self) -> None:
        before = store.plans["plan-w01-drain"]["support_votes"]
        first = self.client.post(
            "/api/sms/simulate",
            json={"phone_masked": "******9999", "message": "VOTE plan-w01-drain"},
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(store.plans["plan-w01-drain"]["support_votes"], before + 1)

        dup = self.client.post(
            "/api/sms/simulate",
            json={"phone_masked": "******9999", "message": "VOTE plan-w01-drain"},
        )
        self.assertEqual(dup.status_code, 200)
        self.assertIn("Duplicate vote ignored", dup.json()["reply"])
        self.assertEqual(store.plans["plan-w01-drain"]["support_votes"], before + 1)

    def test_notifications_read_all_and_fairness_budget_param(self) -> None:
        notifs = self.client.get("/api/notifications")
        self.assertEqual(notifs.status_code, 200)
        self.assertTrue(any(not n["read"] for n in notifs.json()["notifications"]))

        marked = self.client.post("/api/notifications/read-all")
        self.assertEqual(marked.status_code, 200)
        self.assertTrue(all(n["read"] for n in marked.json()["notifications"]))

        fair_low = self.client.get("/api/analytics/fairness?budget_inr=1500000")
        fair_high = self.client.get("/api/analytics/fairness?budget_inr=5000000")
        self.assertEqual(fair_low.status_code, 200)
        self.assertEqual(fair_high.status_code, 200)
        self.assertEqual(fair_low.json()["budget_inr"], 1500000)
        self.assertEqual(fair_high.json()["budget_inr"], 5000000)

    def test_simulation_cache_respects_params_change(self) -> None:
        grid = store.grids["ward-01"]
        placements = [{"type": "storm_drain", "x": 10, "y": 8}]
        r1 = simulate_plan(grid, placements, store.params, store.catalogue_map, use_cache=True)
        r2 = simulate_plan(grid, placements, store.params, store.catalogue_map, use_cache=True)
        self.assertTrue(r2["cache_hit"])
        self.assertEqual(r1["plan_hash"], r2["plan_hash"])

        alt_params = {
            **store.params,
            "flood": {**store.params["flood"], "d8_flow_fraction": 0.4},
        }
        r3 = simulate_plan(grid, placements, alt_params, store.catalogue_map, use_cache=True)
        self.assertFalse(r3["cache_hit"])
        self.assertNotEqual(r1["plan_hash"], r3["plan_hash"])

    def test_relational_seed_is_idempotent(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
            db_path = Path(tmp.name)
        try:
            url = f"sqlite:///{db_path.as_posix()}"
            first_inserted = _seed_relational_db(url)
            second_inserted = _seed_relational_db(url)
            self.assertGreater(first_inserted, 0)
            self.assertEqual(second_inserted, 0)
        finally:
            if db_path.exists():
                db_path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
