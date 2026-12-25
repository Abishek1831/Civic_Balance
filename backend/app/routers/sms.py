from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter

from backend.app.schemas import SmsSimulateRequest
from backend.app.store import store

router = APIRouter(prefix="/api/sms", tags=["SMS Simulator (SIMULATED)"])


@router.post("/simulate")
def simulate_sms(req: SmsSimulateRequest) -> Dict[str, Any]:
    """Parse simple offline SMS commands (e.g., 'VOTE plan-w01-drain', 'STATUS plan-w01-drain', 'REPORT flood lane 2')."""
    text = req.message.strip()
    parts = text.split()
    cmd = parts[0].upper() if parts else ""

    if cmd == "STATUS" and len(parts) >= 2:
        pid = parts[1]
        plan = store.plans.get(pid)
        reply = (
            f"[SIMULATED] {pid}: status={plan['status']}, score={plan['score_card']['total_score']}/100."
            if plan else f"[SIMULATED] Plan '{pid}' not found."
        )
    elif cmd in ("VOTE", "ENDORSE") and len(parts) >= 2:
        pid = parts[1]
        try:
            outcome = store.record_sms_vote(req.phone_masked, pid)
            if outcome["duplicate"]:
                reply = (
                    f"[SIMULATED] Duplicate vote ignored for '{outcome['plan_title']}' "
                    f"(1 offline vote per phone per plan). Total={outcome['support_votes']}."
                )
            else:
                reply = (
                    f"[SIMULATED] Recorded 1 offline endorsement for '{outcome['plan_title']}'. "
                    f"Total={outcome['support_votes']}, score={outcome['total_score']}/100."
                )
        except KeyError:
            reply = f"[SIMULATED] Plan '{pid}' not found."
    elif cmd == "REPORT":
        reply = "[SIMULATED] Issue logged for ward review. Ref: " + uuid.uuid4().hex[:6].upper()
    else:
        reply = "[SIMULATED] Commands: STATUS <plan_id> | VOTE <plan_id> | REPORT <issue text>"

    entry = {
        "id": f"sms-{uuid.uuid4().hex[:8]}",
        "phone_masked": req.phone_masked,
        "incoming": text,
        "reply": reply,
        "simulated": True,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    store.sms_log.append(entry)
    return entry


@router.get("/log")
def sms_log() -> Dict[str, Any]:
    return {"simulated": True, "count": len(store.sms_log), "messages": list(reversed(store.sms_log))}
