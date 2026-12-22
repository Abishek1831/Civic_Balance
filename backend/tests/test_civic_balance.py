from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.auth import create_access_token, decode_access_token, hash_password, verify_password
from backend.app.config import load_catalogue_map, load_parameters, load_rubric
from backend.app.explain.explainer import classify_comment_theme, detect_duplicate_plans
from backend.app.gis.fairness import compute_fairness_audit, compute_gini, compute_top2_spend_share
from backend.app.gis.grid_builder import build_ward_grid, find_ward_for_point, load_wards_geojson
from backend.app.gis.validity import validate_plan_placements
from backend.app.optimizer.portfolio import optimize_scenarios
from backend.app.routers import sms as sms_router
from backend.app.schemas import SmsSimulateRequest
from backend.app.scoring.scorer import score_from_components, score_plan
from backend.app.simulation.engine import simulate_plan
from backend.app.simulation.flood import simulate_flood
from backend.app.store import CivicStore


class TestCivicBalanceSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cat = load_catalogue_map()
        cls.params = load_parameters()
        cls.rubric = load_rubric()
        cls.grid_w1 = build_ward_grid("ward-01")
        cls.hand_cases = json.loads((ROOT / "data" / "hand_calculated_cases.json").read_text(encoding="utf-8"))

    # --- Member 4: Simulation ---
    def test_simulation_determinism_and_cache(self) -> None:
        placements = [{"type": "storm_drain", "x": 10, "y": 8}, {"type": "bio_swale", "x": 11, "y": 10}]
        r1 = simulate_plan(self.grid_w1, placements, self.params, self.cat, use_cache=False)
        r2 = simulate_plan(self.grid_w1, placements, self.params, self.cat, use_cache=False)
        self.assertEqual(r1["after"], r2["after"])
        self.assertEqual(r1["plan_hash"], r2["plan_hash"])

        # Cached repeat
        simulate_plan(self.grid_w1, placements, self.params, self.cat, use_cache=True)
        r_cached = simulate_plan(self.grid_w1, placements, self.params, self.cat, use_cache=True)
        self.assertTrue(r_cached["cache_hit"])

    def test_adding_drain_never_increases_flood_depth(self) -> None:
        base = simulate_flood(self.grid_w1, [], self.params, self.cat)
        with_drain = simulate_flood(
            self.grid_w1, [{"type": "storm_drain", "x": 10, "y": 8}], self.params, self.cat
        )
        self.assertLessEqual(with_drain["peak_depth_mm"], base["peak_depth_mm"])
        self.assertLessEqual(with_drain["mean_depth_mm"], base["mean_depth_mm"])

    def test_empty_plan_safe(self) -> None:
        res = simulate_plan(self.grid_w1, [], self.params, self.cat, use_cache=False)
        self.assertEqual(res["after"]["flooded_households"], res["baseline"]["flooded_households"])

    # --- Member 4: Scoring & Hand-Calculated Cases ---
    def test_hand_calculated_scores(self) -> None:
        for case in self.hand_cases:
            if "components" in case:
                got = score_from_components(case["components"], self.rubric)
                self.assertAlmostEqual(got, case["expected_total"], places=1, msg=case["case_id"])
            elif "expected_excess_mm_hr" in case:
                got = round(case["rainfall_mm_hr"] * case["runoff_coeff"], 2)
                self.assertEqual(got, case["expected_excess_mm_hr"])

    def test_hard_gate_missing_dependency(self) -> None:
        placements = [{"type": "composting_unit", "x": 8, "y": 10}]  # missing waste_point
        sim = simulate_plan(self.grid_w1, placements, self.params, self.cat, use_cache=False)
        sc = score_plan(self.grid_w1, placements, sim, self.cat, self.rubric)
        self.assertFalse(sc["submittable"])
        dep_gate = next(g for g in sc["hard_gates"] if g["id"] == "dependencies_met")
        self.assertFalse(dep_gate["passed"])

    # --- Member 4: OR-Tools CP-SAT Optimizer ---
    def test_optimizer_budget_scenarios_and_infeasibility(self) -> None:
        st = CivicStore()
        candidates = list(st.plans.values())
        res = optimize_scenarios(st.wards, candidates, budget_inr=2_500_000, min_high_need_wards=2)

        for skey, sdata in res["scenarios"].items():
            if sdata["status"] != "infeasible":
                self.assertLessEqual(sdata["total_cost_inr"], 2_500_000, skey)
                ward_ids = [p["ward_id"] for p in sdata["selected_plans"]]
                self.assertEqual(len(ward_ids), len(set(ward_ids)), f"Duplicate ward in {skey}")

        self.assertGreaterEqual(res["scenarios"]["C_balanced"]["high_need_wards_funded"], 2)

        # Infeasible case: budget far too low for 3 high-need wards
        infeas = optimize_scenarios(st.wards, candidates, budget_inr=100_000, min_high_need_wards=3)
        self.assertEqual(infeas["scenarios"]["C_balanced"]["status"], "infeasible")
        self.assertIsNotNone(infeas["scenarios"]["C_balanced"]["infeasibility_report"])

        # What-if slider: Rs 75L allows equal or more plans than Rs 25L
        what_if = optimize_scenarios(st.wards, candidates, budget_inr=7_500_000, min_high_need_wards=2)
        self.assertGreaterEqual(
            len(what_if["scenarios"]["C_balanced"]["selected_plan_ids"]),
            len(res["scenarios"]["C_balanced"]["selected_plan_ids"]),
        )

    # --- Member 5: GIS & Fairness ---
    def test_geojson_valid_non_overlapping_and_locate(self) -> None:
        fc = load_wards_geojson()
        self.assertEqual(len(fc["features"]), 5)
        geoms = [shape(f["geometry"]) for f in fc["features"]]
        for i, g in enumerate(geoms):
            self.assertTrue(g.is_valid)
            for j in range(i + 1, len(geoms)):
                self.assertFalse(g.overlaps(geoms[j]))
        self.assertEqual(find_ward_for_point(80.224, 13.043), "ward-01")
        self.assertIsNone(find_ward_for_point(0.0, 0.0))

    def test_placement_validity_rules(self) -> None:
        # (2,4) is a private building tile in ward-01
        res = validate_plan_placements(self.grid_w1, [{"type": "storm_drain", "x": 2, "y": 4}], self.cat)
        self.assertFalse(res["valid"])
        self.assertTrue(len(res["errors"]) >= 1)

        # Out of bounds
        oob = validate_plan_placements(self.grid_w1, [{"type": "storm_drain", "x": 99, "y": 99}], self.cat)
        self.assertFalse(oob["valid"])

    def test_fairness_metrics_manual_check(self) -> None:
        self.assertEqual(compute_gini([10.0, 10.0, 10.0, 10.0]), 0.0)
        self.assertEqual(compute_top2_spend_share([500, 300, 100, 100, 0]), 0.80)
        st = CivicStore()
        audit = compute_fairness_audit(st.wards, [st.plans["plan-w04-market-road"]], "A_popularity")
        codes = {w["code"] for w in audit["warnings"]}
        self.assertIn("UNFUNDED_HIGH_NEED", codes)
        self.assertIn("POPULARITY_NEED_GAP", codes)

    # --- Member 2: Auth, Voting Ledger, Decision Log, Tamil AI, SMS ---
    def test_auth_jwt_and_password_hash(self) -> None:
        h = hash_password("demo1234")
        self.assertTrue(verify_password("demo1234", h))
        self.assertFalse(verify_password("wrong", h))
        token = create_access_token({"id": "u-1", "email": "a@b.c", "name": "Test", "role": "municipal"})
        payload = decode_access_token(token)
        self.assertEqual(payload["role"], "municipal")

    def test_quadratic_voting_ledger(self) -> None:
        st = CivicStore()
        r1 = st.record_endorsement("u-test", "plan-w01-drain", 3)
        self.assertEqual(r1["credits_cost"], 9)
        self.assertEqual(r1["credits_remaining"], 91)

        # Over per-plan cap (>5 votes)
        with self.assertRaises(ValueError):
            st.record_endorsement("u-test", "plan-w01-drain", 6)

    def test_decision_log_and_project_tracking(self) -> None:
        st = CivicStore()
        entry = st.append_decision("plan-w01-drain", "approve", "Addresses urgent flood risk.", "Officer Rajan", "C_balanced")
        self.assertTrue(entry["append_only"])
        self.assertEqual(st.plans["plan-w01-drain"]["status"], "approved")
        self.assertIn("plan-w01-drain", st.tracked_projects)
        self.assertIn("estimated", st.tracked_projects["plan-w01-drain"]["outcome_labels"])

    def test_tamil_comment_classifier_and_duplicates(self) -> None:
        self.assertEqual(classify_comment_theme("மழைநீர் வடிகால் வேண்டும்"), "flood")
        self.assertEqual(classify_comment_theme("Need rainwater tank"), "water")
        st = CivicStore()
        dups = detect_duplicate_plans(st.plans["plan-w01-drain"]["placements"], list(st.plans.values()))
        self.assertIn("plan-w01-drain", dups)

    def test_sms_simulator_labelled_simulated(self) -> None:
        res = sms_router.simulate_sms(SmsSimulateRequest(phone_masked="****1234", message="STATUS plan-w01-drain"))
        self.assertTrue(res["simulated"])
        self.assertIn("[SIMULATED]", res["reply"])


if __name__ == "__main__":
    unittest.main()
