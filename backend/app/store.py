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

LOCKED_PLAN_STATUSES = {"approved", "in_progress", "completed"}
TERMINAL_PLAN_STATUSES = {"completed"}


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

            # Demo users (synthetic credentials; each gets its own random salt)
            self.users: Dict[str, Dict[str, Any]] = {
                "resident@wardwise.local": {
                    "id": "u-resident", "name": "Kavitha R.", "email": "resident@wardwise.local",
                    "role": "resident", "password_hash": hash_password("demo1234"),
                },
                "municipal@wardwise.local": {
                    "id": "u-municipal", "name": "Officer Rajan S.", "email": "municipal@wardwise.local",
                    "role": "municipal", "password_hash": hash_password("demo1234"),
                },
                "analyst@wardwise.local": {
                    "id": "u-analyst", "name": "Analyst Divya M.", "email": "analyst@wardwise.local",
                    "role": "analyst", "password_hash": hash_password("demo1234"),
                },
                "youth@wardwise.local": {
                    "id": "u-youth", "name": "Youth Rep Arjun K.", "email": "youth@wardwise.local",
                    "role": "youth_council", "password_hash": hash_password("demo1234"),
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
                    "author_id": p.get("author_id", "u-resident"),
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
            self.sms_voted_keys: set[tuple[str, str]] = set()
            self.comments: List[Dict[str, Any]] = [
                {
                    "id": "c-001", "plan_id": "plan-w01-drain", "author_name": "Meena S.",
                    "language": "ta", "text": "மழைநீர் வடிகால் மிக அவசியம் — எங்கள் தெருவில் வெள்ளம் அதிகம்.",
                    "theme": classify_comment_theme("மழைநீர் வடிகால் மிக அவசியம் — எங்கள் தெருவில் வெள்ளம் அதிகம்."),
                    "created_at": _now_iso(),
                }
            ]
            self.decision_log: List[Dict[str, Any]] = []
            self.notifications: List[Dict[str, Any]] = [
                {
                    "id": "notif-seed-01",
                    "plan_id": "plan-w01-drain",
                    "title": "Youth Council Review Pending",
                    "message": "Drainage-First Flood Shield has a Youth Council climate recommendation awaiting municipal response.",
                    "read": False,
                    "created_at": _now_iso(),
                }
            ]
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

    def invalidate_optimization(self) -> None:
        self.last_optimization = None

    def get_user_credits_used(self, user_id: str) -> int:
        votes_map = self.endorsements.get(user_id, {})
        return sum(v * v for v in votes_map.values())

    def get_wallet(self, user_id: str) -> Dict[str, Any]:
        max_credits = int(self.rubric["anti_gaming"]["credits_per_resident_per_round"])
        max_votes = int(self.rubric["anti_gaming"]["max_votes_per_plan"])
        used = self.get_user_credits_used(user_id)
        return {
            "total_credits": max_credits,
            "credits_used": used,
            "remaining_credits": max(0, max_credits - used),
            "per_plan_vote_cap": max_votes,
            "votes_by_plan": dict(self.endorsements.get(user_id, {})),
        }

    def record_endorsement(self, user_id: str, plan_id: str, votes: int) -> Dict[str, Any]:
        with self._lock:
            if plan_id not in self.plans:
                raise KeyError("Plan not found.")
            plan = self.plans[plan_id]
            if plan["status"] in TERMINAL_PLAN_STATUSES:
                raise ValueError("Cannot endorse a completed plan.")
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
            plan["support_votes"] = max(0, int(plan["support_votes"]) - prev_votes + votes)
            grid = self.grids[plan["ward_id"]]
            plan["score_card"] = score_plan(
                grid, plan["placements"], plan["simulation"], self.catalogue_map, self.rubric,
                support_votes=plan["support_votes"], budget_pool=plan["budget_pool"],
            )
            self.invalidate_optimization()
            return {
                "plan_id": plan_id,
                "votes_cast": votes,
                "credits_cost": votes * votes,
                "credits_used_total": new_used,
                "credits_remaining": max_credits - new_used,
                "total_credits": max_credits,
                "per_plan_vote_cap": max_votes,
                "votes_by_plan": dict(user_votes),
                "updated_support_votes": plan["support_votes"],
                "updated_total_score": plan["score_card"]["total_score"],
            }

    def record_sms_vote(self, phone_masked: str, plan_id: str) -> Dict[str, Any]:
        """Record a single simulated offline SMS endorsement per masked phone per plan."""
        with self._lock:
            if plan_id not in self.plans:
                raise KeyError(f"Plan '{plan_id}' not found.")
            key = (phone_masked.strip(), plan_id)
            plan = self.plans[plan_id]
            if key in self.sms_voted_keys:
                return {
                    "recorded": False,
                    "duplicate": True,
                    "plan_title": plan["title"],
                    "support_votes": plan["support_votes"],
                }
            self.sms_voted_keys.add(key)
            plan["support_votes"] = int(plan["support_votes"]) + 1
            grid = self.grids[plan["ward_id"]]
            plan["score_card"] = score_plan(
                grid, plan["placements"], plan["simulation"], self.catalogue_map, self.rubric,
                support_votes=plan["support_votes"], budget_pool=plan["budget_pool"],
            )
            self.invalidate_optimization()
            return {
                "recorded": True,
                "duplicate": False,
                "plan_title": plan["title"],
                "support_votes": plan["support_votes"],
                "total_score": plan["score_card"]["total_score"],
            }

    def mark_all_notifications_read(self) -> List[Dict[str, Any]]:
        with self._lock:
            for notif in self.notifications:
                notif["read"] = True
            return list(reversed(self.notifications))

    def append_decision(self, plan_id: str, action: str, reason: str, officer: str, scenario: str) -> Dict[str, Any]:
        with self._lock:
            plan = self.plans[plan_id]
            if plan["status"] in TERMINAL_PLAN_STATUSES:
                raise ValueError("Cannot record a new decision on a completed plan.")
            if action == "approve" and not plan["score_card"].get("submittable", False):
                raise ValueError("Cannot approve a plan that failed one or more hard gates.")

            pending_council = sum(
                1
                for r in self.council_recommendations
                if r["plan_id"] == plan_id and r["municipal_response_status"] == "pending"
            )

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
                "pending_council_responses": pending_council,
                "timestamp": _now_iso(),
                "append_only": True,
            }
            self.decision_log.append(entry)
            self.notifications.append({
                "id": f"notif-{uuid.uuid4().hex[:8]}",
                "plan_id": plan_id,
                "title": f"Plan {new_status.title()}",
                "message": f"Plan '{plan['title']}' was {new_status}: {reason.strip()}",
                "read": False,
                "created_at": _now_iso(),
            })

            if new_status == "approved":
                self.tracked_projects[plan_id] = {
                    "plan_id": plan_id,
                    "ward_id": plan["ward_id"],
                    "title": plan["title"],
                    "status": "approved",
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
            self.invalidate_optimization()
            return entry

    def check_duplicates(
        self,
        ward_id: str,
        placements: List[Dict[str, Any]],
        exclude_plan_id: str | None = None,
    ) -> List[str]:
        candidates = [
            p
            for p in self.plans.values()
            if p["ward_id"] == ward_id and p["id"] != exclude_plan_id
        ]
        return detect_duplicate_plans(
            placements,
            candidates,
            float(self.rubric["anti_gaming"]["duplicate_similarity_threshold"]),
        )


store = CivicStore()
