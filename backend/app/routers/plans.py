from __future__ import annotations

import copy
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status

from backend.app.auth import get_current_user
from backend.app.explain.explainer import classify_comment_theme, explain_ranking_tradeoff, summarize_comments
from backend.app.gis.validity import validate_plan_placements
from backend.app.schemas import (
    CommentCreateRequest,
    EndorseRequest,
    PlanCreateRequest,
    PlanInlineEvaluateRequest,
    PlanUpdateRequest,
    PlanValidateRequest,
)
from backend.app.scoring.scorer import compute_plan_cost, score_plan
from backend.app.simulation.engine import simulate_plan
from backend.app.store import LOCKED_PLAN_STATUSES, store

router = APIRouter(prefix="/api", tags=["Plans, Simulation & Voting"])


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _check_can_modify_plan(plan: Dict[str, Any], user: Dict[str, Any]) -> None:
    if plan["status"] in LOCKED_PLAN_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Plan is '{plan['status']}' and can no longer be modified.",
        )
    is_owner = plan.get("author_id") == user["sub"]
    is_admin = user.get("role") == "municipal"
    if not is_owner and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the plan author or a municipal officer can modify this plan.",
        )


def _validate_with_budget(
    ward_id: str,
    placements: list[dict[str, Any]],
    budget_pool: str,
) -> Dict[str, Any]:
    if ward_id not in store.grids:
        raise HTTPException(status_code=404, detail=f"Ward '{ward_id}' not found.")
    grid = store.grids[ward_id]
    val = validate_plan_placements(grid, placements, store.catalogue_map)
    costs = compute_plan_cost(placements, store.catalogue_map)
    budget_limit = int(grid["ward_budget_inr"] if budget_pool == "municipal" else grid["csr_pool_inr"])
    gate_failures = list(val["errors"]) + list(val["missing_dependencies"])
    if costs["total_cost_inr"] > budget_limit:
        gate_failures.append(
            f"Cost Rs {costs['total_cost_inr']:,} exceeds Rs {budget_limit:,} {budget_pool} budget."
        )
    for p in placements:
        spec = store.catalogue_map.get(p.get("type", ""), {})
        eligible = spec.get("eligible_pools", ["municipal"])
        if budget_pool not in eligible:
            gate_failures.append(f"{spec.get('name', p.get('type'))} is not eligible for '{budget_pool}' pool.")
    return {
        **val,
        "valid": len(gate_failures) == 0,
        "total_cost_inr": costs["total_cost_inr"],
        "budget_limit_inr": budget_limit,
        "gate_failures": gate_failures,
    }


@router.get("/plans")
def list_plans(ward_id: Optional[str] = Query(None)) -> Dict[str, Any]:
    items = list(store.plans.values())
    if ward_id:
        items = [p for p in items if p["ward_id"] == ward_id]
    return {"count": len(items), "plans": items}


@router.get("/leaderboard")
def leaderboard(
    ward_id: Optional[str] = Query(None),
    sort_by: str = Query("score", pattern="^(score|cost|support)$"),
) -> Dict[str, Any]:
    items = list(store.plans.values())
    if ward_id:
        items = [p for p in items if p["ward_id"] == ward_id]
    key_fn = {
        "score": lambda p: -float(p["score_card"]["total_score"]),
        "cost": lambda p: int(p["total_cost_inr"]),
        "support": lambda p: -int(p["support_votes"]),
    }[sort_by]
    items.sort(key=key_fn)
    explanation = explain_ranking_tradeoff(items[0], items[1]) if len(items) >= 2 else ""
    return {
        "ward_id": ward_id or "all",
        "sort_by": sort_by,
        "tradeoff_explanation": explanation,
        "plans": items,
    }


@router.post("/plans/validate")
def validate_draft_plan(req: PlanValidateRequest) -> Dict[str, Any]:
    """Stateless validation for unsaved builder drafts."""
    placements = [p.model_dump() for p in req.placements]
    return _validate_with_budget(req.ward_id, placements, req.budget_pool)


@router.get("/endorsements/wallet")
def get_endorsement_wallet(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return store.get_wallet(user["sub"])


@router.post("/plans", status_code=status.HTTP_201_CREATED)
def create_plan(req: PlanCreateRequest, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if req.ward_id not in store.grids:
        raise HTTPException(status_code=404, detail=f"Ward '{req.ward_id}' not found.")
    placements = [p.model_dump() for p in req.placements]
    grid = store.grids[req.ward_id]
    sim = simulate_plan(grid, placements, store.params, store.catalogue_map)
    sc = score_plan(grid, placements, sim, store.catalogue_map, store.rubric, support_votes=0, budget_pool=req.budget_pool)
    costs = compute_plan_cost(placements, store.catalogue_map)
    dups = store.check_duplicates(req.ward_id, placements)

    pid = f"plan-{uuid.uuid4().hex[:8]}"
    record = {
        "id": pid,
        "ward_id": req.ward_id,
        "title": req.title,
        "description": req.description,
        "author_id": user["sub"],
        "author_name": user["name"],
        "budget_pool": req.budget_pool,
        "status": "draft",
        "version": 1,
        "support_votes": 0,
        "placements": placements,
        "total_cost_inr": costs["total_cost_inr"],
        "annual_maintenance_inr": costs["annual_maintenance_inr"],
        "simulation": sim,
        "score_card": sc,
        "duplicate_of": dups,
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
    }
    store.plans[pid] = record
    store.invalidate_optimization()
    return record


@router.post("/plans/validate")
def validate_draft_plan(req: PlanCreateRequest) -> Dict[str, Any]:
    if req.ward_id not in store.grids:
        raise HTTPException(status_code=404, detail=f"Ward '{req.ward_id}' not found.")
    grid = store.grids[req.ward_id]
    placements = [p.model_dump() for p in req.placements]
    validation = validate_plan_placements(grid, placements, store.catalogue_map)
    costs = compute_plan_cost(placements, store.catalogue_map)
    ward = store.ward_map[req.ward_id]
    budget_limit = int(ward["csr_pool_inr"] if req.budget_pool == "csr" else ward["ward_budget_inr"])
    gate_failures = list(validation["errors"])
    if costs["total_cost_inr"] > budget_limit:
        gate_failures.append(f"Cost Rs {costs['total_cost_inr']:,} exceeds Rs {budget_limit:,} budget.")
    return {
        "valid": validation["valid"] and costs["total_cost_inr"] <= budget_limit,
        "total_cost_inr": costs["total_cost_inr"],
        "budget_limit_inr": budget_limit,
        "gate_failures": gate_failures,
        "placement_results": validation["placement_results"],
    }


@router.get("/plans/{plan_id}")
def get_plan(plan_id: str) -> Dict[str, Any]:
    if plan_id not in store.plans:
        raise HTTPException(status_code=404, detail="Plan not found.")
    return store.plans[plan_id]


@router.put("/plans/{plan_id}")
def update_plan(plan_id: str, req: PlanUpdateRequest, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if plan_id not in store.plans:
        raise HTTPException(status_code=404, detail="Plan not found.")
    plan = store.plans[plan_id]
    _check_can_modify_plan(plan, user)
    if req.title is not None:
        plan["title"] = req.title
    if req.description is not None:
        plan["description"] = req.description
    if req.placements is not None:
        placements = [p.model_dump() for p in req.placements]
        plan["placements"] = placements
        grid = store.grids[plan["ward_id"]]
        plan["simulation"] = simulate_plan(grid, placements, store.params, store.catalogue_map)
        plan["score_card"] = score_plan(
            grid, placements, plan["simulation"], store.catalogue_map, store.rubric,
            support_votes=plan["support_votes"], budget_pool=plan["budget_pool"],
        )
        costs = compute_plan_cost(placements, store.catalogue_map)
        plan["total_cost_inr"] = costs["total_cost_inr"]
        plan["annual_maintenance_inr"] = costs["annual_maintenance_inr"]
        plan["duplicate_of"] = store.check_duplicates(plan["ward_id"], placements, exclude_plan_id=plan_id)
    plan["version"] = int(plan.get("version", 1)) + 1
    plan["updated_at"] = _now_iso()
    store.invalidate_optimization()
    return plan


@router.post("/plans/{plan_id}/fork", status_code=status.HTTP_201_CREATED)
def fork_plan(plan_id: str, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if plan_id not in store.plans:
        raise HTTPException(status_code=404, detail="Plan not found.")
    src = store.plans[plan_id]
    new_id = f"plan-{uuid.uuid4().hex[:8]}"
    forked = copy.deepcopy(src)
    forked.update({
        "id": new_id,
        "title": f"{src['title']} (Fork)",
        "author_id": user["sub"],
        "author_name": user["name"],
        "forked_from": plan_id,
        "status": "draft",
        "version": 1,
        "support_votes": 0,
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
    })
    grid = store.grids[forked["ward_id"]]
    forked["score_card"] = score_plan(
        grid, forked["placements"], forked["simulation"], store.catalogue_map, store.rubric,
        support_votes=0, budget_pool=forked["budget_pool"],
    )
    store.plans[new_id] = forked
    store.invalidate_optimization()
    return forked


@router.post("/plans/{plan_id}/validate")
def validate_plan(plan_id: str) -> Dict[str, Any]:
    if plan_id not in store.plans:
        raise HTTPException(status_code=404, detail="Plan not found.")
    plan = store.plans[plan_id]
    return _validate_with_budget(plan["ward_id"], plan["placements"], plan["budget_pool"])


@router.post("/plans/{plan_id}/simulate")
def simulate_endpoint(
    plan_id: str,
    event: str = Query("design_storm"),
    body: Optional[PlanInlineEvaluateRequest] = Body(default=None),
) -> Dict[str, Any]:
    if plan_id not in store.plans:
        raise HTTPException(status_code=404, detail="Plan not found.")
    plan = store.plans[plan_id]
    grid = store.grids[plan["ward_id"]]
    selected_event = (body.event if body and body.event else event)
    placements = [p.model_dump() for p in body.placements] if (body and body.placements is not None) else plan["placements"]
    sim = simulate_plan(grid, placements, store.params, store.catalogue_map, event=selected_event)
    if not (body and body.placements is not None):
        plan["simulation"] = sim
        plan["score_card"] = score_plan(
            grid, plan["placements"], sim, store.catalogue_map, store.rubric,
            support_votes=plan["support_votes"], budget_pool=plan["budget_pool"],
        )
        store.invalidate_optimization()
    return sim


@router.post("/plans/{plan_id}/score")
def score_endpoint(
    plan_id: str,
    body: Optional[PlanInlineEvaluateRequest] = Body(default=None),
) -> Dict[str, Any]:
    if plan_id not in store.plans:
        raise HTTPException(status_code=404, detail="Plan not found.")
    plan = store.plans[plan_id]
    grid = store.grids[plan["ward_id"]]
    if body and body.placements is not None:
        placements = [p.model_dump() for p in body.placements]
        sim = simulate_plan(grid, placements, store.params, store.catalogue_map, event=body.event or "design_storm")
        return score_plan(
            grid, placements, sim, store.catalogue_map, store.rubric,
            support_votes=plan["support_votes"], budget_pool=plan["budget_pool"],
        )
    sc = score_plan(
        grid, plan["placements"], plan["simulation"], store.catalogue_map, store.rubric,
        support_votes=plan["support_votes"], budget_pool=plan["budget_pool"],
    )
    plan["score_card"] = sc
    store.invalidate_optimization()
    return sc


@router.post("/plans/{plan_id}/submit")
def submit_plan(plan_id: str, user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    if plan_id not in store.plans:
        raise HTTPException(status_code=404, detail="Plan not found.")
    plan = store.plans[plan_id]
    _check_can_modify_plan(plan, user)
    if not plan["score_card"]["submittable"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Plan failed one or more hard gates and cannot be submitted.",
        )
    plan["status"] = "submitted"
    plan["updated_at"] = _now_iso()
    store.invalidate_optimization()
    return plan


@router.get("/endorsements/wallet")
def get_endorsement_wallet(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    anti = store.rubric["anti_gaming"]
    total_credits = int(anti["credits_per_resident_per_round"])
    per_plan_cap = int(anti["max_votes_per_plan"])
    votes_by_plan = dict(store.endorsements.get(user["sub"], {}))
    used = sum(v * v for v in votes_by_plan.values())
    return {
        "total_credits": total_credits,
        "remaining_credits": max(0, total_credits - used),
        "per_plan_vote_cap": per_plan_cap,
        "votes_by_plan": votes_by_plan,
    }


@router.post("/plans/{plan_id}/endorse")
def endorse_plan(
    plan_id: str,
    req: EndorseRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    try:
        return store.record_endorsement(user["sub"], plan_id, req.votes)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/plans/{plan_id}/comments")
def list_comments(plan_id: str) -> Dict[str, Any]:
    items = [c for c in store.comments if c["plan_id"] == plan_id]
    return {"comments": items, "summary": summarize_comments(items)}


@router.post("/plans/{plan_id}/comments", status_code=status.HTTP_201_CREATED)
def add_comment(
    plan_id: str,
    req: CommentCreateRequest,
    user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    if plan_id not in store.plans:
        raise HTTPException(status_code=404, detail="Plan not found.")
    comment = {
        "id": f"c-{uuid.uuid4().hex[:8]}",
        "plan_id": plan_id,
        "author_name": user["name"],
        "language": req.language,
        "text": req.text.strip(),
        "theme": classify_comment_theme(req.text),
        "created_at": _now_iso(),
    }
    store.comments.append(comment)
    return comment
