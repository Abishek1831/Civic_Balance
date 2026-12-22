from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Query

from backend.app.gis.fairness import compute_fairness_audit
from backend.app.optimizer.portfolio import optimize_scenarios
from backend.app.store import store

router = APIRouter(prefix="/api/analytics", tags=["Analytics & Fairness"])


@router.get("/dashboard")
def dashboard() -> Dict[str, Any]:
    plans = list(store.plans.values())
    by_status: Dict[str, int] = {}
    for p in plans:
        st = p["status"]
        by_status[st] = by_status.get(st, 0) + 1
    return {
        "synthetic_demo_data": True,
        "total_wards": len(store.wards),
        "total_plans": len(plans),
        "city_budget_inr": store.city_budget_inr,
        "city_csr_pool_inr": store.city_csr_pool_inr,
        "plans_by_status": by_status,
        "decisions_logged": len(store.decision_log),
        "pending_council_responses": sum(
            1 for r in store.council_recommendations if r["municipal_response_status"] == "pending"
        ),
    }


@router.get("/fairness")
def fairness(scenario: str = Query("C_balanced", pattern="^(A_popularity|B_need|C_balanced)$")) -> Dict[str, Any]:
    opt = store.last_optimization
    if opt is None:
        candidates = [p for p in store.plans.values() if p.get("budget_pool", "municipal") == "municipal"]
        opt = optimize_scenarios(store.wards, candidates, budget_inr=store.city_budget_inr, min_high_need_wards=2)
        store.last_optimization = opt
    return opt["scenarios"][scenario]["fairness"]


@router.get("/impact")
def impact_summary() -> Dict[str, Any]:
    flooded_reduced = sum(
        max(0, p["simulation"]["baseline"]["flooded_households"] - p["simulation"]["after"]["flooded_households"])
        for p in store.plans.values()
    )
    water_conserved = sum(float(p["simulation"]["after"].get("water_conserved_liters", 0.0)) for p in store.plans.values())
    return {
        "label": "simulated_estimate",
        "total_flooded_hh_reduction_potential": flooded_reduced,
        "total_water_conserved_liters_potential": round(water_conserved, 0),
    }
