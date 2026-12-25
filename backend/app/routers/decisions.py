from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from backend.app.auth import require_roles
from backend.app.schemas import DecisionRequest
from backend.app.store import store

router = APIRouter(prefix="/api", tags=["Decisions & Notifications"])


@router.post("/decisions")
def record_decision(
    req: DecisionRequest,
    user: Dict[str, Any] = Depends(require_roles(["municipal"])),
) -> Dict[str, Any]:
    if req.plan_id not in store.plans:
        raise HTTPException(status_code=404, detail="Plan not found.")
    if not req.reason or len(req.reason.strip()) < 5:
        raise HTTPException(status_code=400, detail="A written reason (min 5 chars) is mandatory.")
    try:
        return store.append_decision(req.plan_id, req.action, req.reason, user["name"], req.scenario)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/decision-log")
def get_decision_log() -> Dict[str, Any]:
    return {"append_only": True, "count": len(store.decision_log), "entries": list(reversed(store.decision_log))}


@router.get("/notifications")
def get_notifications() -> Dict[str, Any]:
    return {"count": len(store.notifications), "notifications": list(reversed(store.notifications))}


@router.post("/notifications/read-all")
def mark_all_notifications_read() -> Dict[str, Any]:
    items = store.mark_all_notifications_read()
    return {"count": len(items), "notifications": items}
