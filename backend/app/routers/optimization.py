from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends

from backend.app.auth import require_roles
from backend.app.optimizer.portfolio import optimize_scenarios
from backend.app.schemas import OptimizeRequest
from backend.app.store import store

router = APIRouter(prefix="/api/optimization", tags=["WARDWISE Optimizer"])


@router.post("/run")
def run_optimization(
    req: OptimizeRequest,
    _: Dict[str, Any] = Depends(require_roles(["municipal", "analyst"])),
) -> Dict[str, Any]:
    candidates = [p for p in store.plans.values() if p.get("budget_pool", "municipal") == "municipal"]
    result = optimize_scenarios(
        store.wards, candidates, budget_inr=req.budget_inr, min_high_need_wards=req.min_high_need_wards
    )
    store.last_optimization = result
    return result


@router.get("/compare")
def compare_scenarios() -> Dict[str, Any]:
    if store.last_optimization is not None:
        return store.last_optimization
    candidates = [p for p in store.plans.values() if p.get("budget_pool", "municipal") == "municipal"]
    result = optimize_scenarios(store.wards, candidates, budget_inr=store.city_budget_inr, min_high_need_wards=2)
    store.last_optimization = result
    return result


@router.get("/scenarios")
def list_scenarios() -> Dict[str, Any]:
    return compare_scenarios()
