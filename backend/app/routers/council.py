from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.auth import require_roles
from backend.app.schemas import CouncilRecommendationRequest, CouncilResponseRequest
from backend.app.store import store

router = APIRouter(prefix="/api/council", tags=["Youth & Future Generations Council"])


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.get("/recommendations")
def list_recommendations() -> Dict[str, Any]:
    pending = sum(1 for r in store.council_recommendations if r["municipal_response_status"] == "pending")
    return {
        "pending_mandatory_responses": pending,
        "count": len(store.council_recommendations),
        "recommendations": store.council_recommendations,
    }


@router.post("/recommendations", status_code=status.HTTP_201_CREATED)
def submit_recommendation(
    req: CouncilRecommendationRequest,
    user: Dict[str, Any] = Depends(require_roles(["youth_council"])),
) -> Dict[str, Any]:
    if req.plan_id not in store.plans:
        raise HTTPException(status_code=404, detail="Plan not found.")
    plan = store.plans[req.plan_id]
    rec = {
        "id": f"cr-{uuid.uuid4().hex[:8]}",
        "plan_id": req.plan_id,
        "plan_title": plan["title"],
        "ward_id": plan["ward_id"],
        "submitted_by": user["name"],
        "stance": req.stance,
        "climate_rationale": req.climate_rationale.strip(),
        "municipal_response_status": "pending",
        "municipal_response_text": None,
        "created_at": _now_iso(),
        "responded_at": None,
    }
    store.council_recommendations.append(rec)
    store.notifications.append({
        "id": f"notif-{uuid.uuid4().hex[:8]}",
        "plan_id": req.plan_id,
        "title": "New Youth Council Recommendation",
        "message": f"{plan['title']}: [{req.stance}] {req.climate_rationale.strip()}",
        "read": False,
        "created_at": _now_iso(),
    })
    return rec


@router.post("/recommendations/{rec_id}/respond")
def respond_to_recommendation(
    rec_id: str,
    req: CouncilResponseRequest,
    user: Dict[str, Any] = Depends(require_roles(["municipal"])),
) -> Dict[str, Any]:
    rec = next((r for r in store.council_recommendations if r["id"] == rec_id), None)
    if not rec:
        raise HTTPException(status_code=404, detail="Council recommendation not found.")
    rec["municipal_response_status"] = req.status
    rec["municipal_response_text"] = req.response_text.strip()
    rec["responded_by"] = user["name"]
    rec["responded_at"] = _now_iso()
    plan = store.plans.get(rec["plan_id"])
    title = plan["title"] if plan else rec["plan_id"]
    store.notifications.append({
        "id": f"notif-{uuid.uuid4().hex[:8]}",
        "plan_id": rec["plan_id"],
        "title": "Municipal Response Recorded",
        "message": f"Responded to Youth Council on '{title}': {req.response_text.strip()}",
        "read": False,
        "created_at": _now_iso(),
    })
    return rec
