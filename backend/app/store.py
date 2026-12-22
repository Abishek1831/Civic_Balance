from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from threading import Lock
from typing import Any, Dict, List

from backend.app.auth import hash_password
from backend.app.config import DATA_DIR, load_catalogue_map, load_parameters, load_rubric
from backend.app.explain.explainer import classify_comment_theme, detect_duplicate_plans
from backend.app.gis.grid_builder import build_ward_grid, load_ward_meta
from backend.app.scoring.scorer import compute_plan_cost, score_plan
from backend.app.simulation.engine import simulate_plan


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class CivicStore:
    """Thread-safe seeded store (powers zero-Docker mode and test suite; mirrors the 18 Postgres tables)."""

    def __init__(self) -> None:
        self._lock = Lock()
        self.reset_and_seed()

    def reset_and_seed(self) -> None:
        with self._lock:
            self.catalogue_map = load_catalogue_map()
            self.params = load_parameters()
            self.rubric = load_rubric()
            ward_meta = load_ward_meta()
            self.city_budget_inr = int(ward_meta["city_total_budget_inr"])
            self.city_csr_pool_inr = int(ward_meta["city_csr_climate_pool_inr"])
            self.wards: List[Dict[str, Any]] = ward_meta["wards"]
            self.ward_map: Dict[str, Dict[str, Any]] = {w["id"]: w for w in self.wards}
            self.grids: Dict[str, Dict[str, Any]] = {w["id"]: build_ward_grid(w["id"]) for w in self.wards}

            # Demo users (synthetic credentials)
            pw = hash_password("demo1234")
            self.users: Dict[str, Dict[str, Any]] = {
                "resident@wardwise.local": {
                    "id": "u-resident", "name": "Kavitha R.", "email": "resident@wardwise.local",
                    "role": "resident", "password_hash": pw,
                },
                "municipal@wardwise.local": {
                    "id": "u-municipal", "name": "Officer Rajan S.", "email": "municipal@wardwise.local",
                    "role": "municipal", "password_hash": pw,
                },
                "analyst@wardwise.local": {
                    "id": "u-analyst", "name": "Analyst Divya M.", "email": "analyst@wardwise.local",
                    "role": "analyst", "password_hash": pw,
                },
                "youth@wardwise.local": {
                    "id": "u-youth", "name": "Youth Rep Arjun K.", "email": "youth@wardwise.local",
                    "role": "youth_council", "password_hash": pw,
                },
            }

            # Seed sample plans and compute authentic deterministic simulations & scores
            raw_plans = json.loads((DATA_DIR / "sample_plans.json").read_text(encoding="utf-8"))
            self.plans: Dict[str, Dict[str, Any]] = {}
            for p in raw_plans:
                wid = p["ward_id"]
                grid = self.grids[wid]
                placements = p["placements"]
                sim = simulate_plan(grid, placements, self.params, self.catalogue_map)
                sc = score_plan(
                    grid, placements, sim, self.catalogue_map, self.rubric,
                    support_votes=int(p.get("support_votes", 0)),
                    budget_pool=p.get("budget_pool", "municipal"),
                )
                costs = compute_plan_cost(placements, self.catalogue_map)
                self.plans[p["id"]] = {
                    **p,
                    "version": 1,
                    "total_cost_inr": costs["total_cost_inr"],
                    "annual_maintenance_inr": costs["annual_maintenance_inr"],
                    "simulation": sim,
                    "score_card": sc,
                    "created_at": _now_iso(),
                    "updated_at": _now_iso(),
                    "duplicate_of": [],
                }

            # Quadratic voting ledger: user_id -> {plan_id: votes}
            self.endorsements: Dict[str, Dict[str, int]] = {}
            self.comments: List[Dict[str, Any]] = [
                {
                    "id": "c-001", "plan_id": "plan-w01-drain", "author_name": "Meena S.",
                    "language": "ta", "text": "மழைநீர் வடிகால் மிக அவசியம் — எங்கள் தெருவில் வெள்ளம் அதிகம்.",
                    "theme": classify_comment_theme("மழைநீர் வடிகால் மிக அவசியம் — எங்கள் தெருவில் வெள்ளம் அதிகம்."),
                    "created_at": _now_iso(),
                }
            ]
            self.decision_log: List[Dict[str, Any]] = []
            self.notifications: List[Dict[str, Any]] = []
            self.council_recommendations: List[Dict[str, Any]] = [
                {
                    "id": "cr-001",
                    "plan_id": "plan-w01-drain",
                    "submitted_by": "Youth Rep Arjun K.",
                    "stance": "endorse",
                    "climate_rationale": "Strong long-term flood attenuation and groundwater recharge co-benefit.",
                    "municipal_response_status": "pending",
                    "municipal_response_text": None,
                    "created_at": _now_iso(),
                    "responded_at": None,
                }
            ]
            self.sms_log: List[Dict[str, Any]] = []
            self.tracked_projects: Dict[str, Dict[str, Any]] = {}
            self.last_optimization: Dict[str, Any] | None = None

    def get_user_credits_used(self, user_id: str) -> int:
        votes_map = self.endorsements.get(user_id, {})
        return sum(v * v for v in votes_map.values())

    def record_endorsement(self, user_id: str, plan_id: str, votes: int) -> Dict[str, Any]:
        with self._lock:
            if plan_id not in self.plans:
                raise KeyError("Plan not found.")
            max_credits = int(self.rubric["anti_gaming"]["credits_per_resident_per_round"])
            max_votes = int(self.rubric["anti_gaming"]["max_votes_per_plan"])
            if not (1 <= votes <= max_votes):
                raise ValueError(f"Votes per plan must be between 1 and {max_votes}.")

            user_votes = self.endorsements.setdefault(user_id, {})
            prev_votes = user_votes.get(plan_id, 0)
            new_used = self.get_user_credits_used(user_id) - (prev_votes ** 2) + (votes ** 2)
            if new_used > max_credits:
                raise ValueError(
                    f"Insufficient voice credits: need {new_used} / {max_credits} available."
                )

            user_votes[plan_id] = votes
            plan = self.plans[plan_id]
            plan["support_votes"] = int(plan["support_votes"]) - prev_votes + votes
            # Re-score with updated support
            grid = self.grids[plan["ward_id"]]
            plan["score_card"] = score_plan(
                grid, plan["placements"], plan["simulation"], self.catalogue_map, self.rubric,
                support_votes=plan["support_votes"], budget_pool=plan["budget_pool"],
            )
            return {
                "plan_id": plan_id,
                "votes_cast": votes,
                "credits_cost": votes * votes,
                "credits_used_total": new_used,
                "credits_remaining": max_credits - new_used,
                "updated_support_votes": plan["support_votes"],
                "updated_total_score": plan["score_card"]["total_score"],
            }

    def append_decision(self, plan_id: str, action: str, reason: str, officer: str, scenario: str) -> Dict[str, Any]:
        with self._lock:
            plan = self.plans[plan_id]
            status_map = {"approve": "approved", "reject": "rejected", "defer": "deferred"}
            new_status = status_map[action]
            plan["status"] = new_status
            plan["updated_at"] = _now_iso()

            entry = {
                "id": f"dec-{uuid.uuid4().hex[:8]}",
                "plan_id": plan_id,
                "ward_id": plan["ward_id"],
                "plan_title": plan["title"],
                "action": action,
                "new_status": new_status,
                "reason": reason.strip(),
                "score_snapshot": plan["score_card"]["total_score"],
                "scenario": scenario,
                "officer": officer,
                "timestamp": _now_iso(),
                "append_only": True,
            }
            self.decision_log.append(entry)
            self.notifications.append({
                "id": f"notif-{uuid.uuid4().hex[:8]}",
                "plan_id": plan_id,
                "message": f"Plan '{plan['title']}' was {new_status}: {reason.strip()}",
                "created_at": _now_iso(),
            })

            if new_status == "approved":
                self.tracked_projects[plan_id] = {
                    "plan_id": plan_id,
                    "ward_id": plan["ward_id"],
                    "title": plan["title"],
                    "planned_budget_inr": plan["total_cost_inr"],
                    "actual_spend_inr": 0,
                    "progress_pct": 10,
                    "outcome_labels": {
                        "estimated": f"Flooded HH est. {plan['simulation']['baseline']['flooded_households']}→{plan['simulation']['after']['flooded_households']} (simulated)",
                        "planned": f"Target completion in {plan['score_card']['estimated_days']} days",
                        "verified": "Pending post-implementation field audit",
                    },
                    "milestones": [
                        {"id": "m1", "name": "Work order & site clearance", "status": "in_progress"},
                        {"id": "m2", "name": "Civil works & installation", "status": "pending"},
                        {"id": "m3", "name": "Independent outcome verification", "status": "pending"},
                    ],
                }
            return entry

    def check_duplicates(self, ward_id: str, placements: List[Dict[str, Any]]) -> List[str]:
        candidates = [p for p in self.plans.values() if p["ward_id"] == ward_id]
        return detect_duplicate_plans(placements, candidates, float(self.rubric["anti_gaming"]["duplicate_similarity_threshold"]))


store = CivicStore()
