from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import get_correlation_id
from app.models.governance import DecisionLog


def record_decision_log(
    db: Session,
    *,
    actor_id: str | None,
    actor_name: str,
    actor_role: str,
    action: str,
    entity_type: str,
    entity_id: str,
    reason: str,
    previous_state: str | None = None,
    new_state: str | None = None,
    plan_id: str | None = None,
    plan_title: str | None = None,
    ward_id: str | None = None,
    plan_score: float | None = None,
    scenario_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> DecisionLog:
    """Append an immutable entry to decision_logs within the caller's active transaction."""
    entry = DecisionLog(
        id=f"dec-{uuid.uuid4().hex[:16]}",
        actor_id=actor_id,
        actor_name=actor_name,
        actor_role=actor_role,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        plan_id=plan_id,
        plan_title=plan_title,
        ward_id=ward_id,
        previous_state=previous_state,
        new_state=new_state,
        reason=reason.strip(),
        plan_score=plan_score,
        scenario_id=scenario_id,
        request_id=get_correlation_id(),
        metadata_json=metadata or {},
    )
    db.add(entry)
    return entry
