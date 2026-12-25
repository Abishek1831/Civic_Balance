from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from backend.app.auth import require_roles
from backend.app.schemas import MilestoneUpdateRequest
from backend.app.store import store

router = APIRouter(prefix="/api", tags=["Project Tracking & Milestones"])


@router.get("/projects")
def list_projects() -> Dict[str, Any]:
    return {"count": len(store.tracked_projects), "projects": list(store.tracked_projects.values())}


@router.put("/projects/{plan_id}/milestones")
def update_milestone(
    plan_id: str,
    req: MilestoneUpdateRequest,
    _: Dict[str, Any] = Depends(require_roles(["municipal"])),
) -> Dict[str, Any]:
    proj = store.tracked_projects.get(plan_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Tracked project not found (approve plan first).")
    proj["progress_pct"] = req.progress_pct
    if req.actual_spend_inr is not None:
        proj["actual_spend_inr"] = req.actual_spend_inr
    if req.verified_outcome is not None:
        proj["outcome_labels"]["verified"] = req.verified_outcome
    if req.status == "completed":
        proj["status"] = "completed"
        store.plans[plan_id]["status"] = "completed"
        for m in proj["milestones"]:
            m["status"] = "completed"
    elif req.status == "in_progress":
        proj["status"] = "in_progress"
        store.plans[plan_id]["status"] = "in_progress"
    return proj
