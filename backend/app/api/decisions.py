from __future__ import annotations

import math

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.auth import User
from app.models.governance import DecisionLog
from app.schemas.governance import DecisionCreateRequest, DecisionRecord
from app.security.deps import require_roles
from app.services.workflow import apply_municipal_decision

router = APIRouter(prefix="/api", tags=["decisions-and-audit"])


def _log_to_record(log: DecisionLog) -> DecisionRecord:
    """Public-safe projection — never leaks emails, phone numbers, or private account data."""
    return DecisionRecord(
        id=log.id,
        plan_id=log.plan_id,
        plan_title=log.plan_title,
        ward_id=log.ward_id,
        action=log.action,
        entity_type=log.entity_type,
        entity_id=log.entity_id,
        previous_state=log.previous_state,
        new_state=log.new_state,
        reason=log.reason,
        plan_score=float(log.plan_score) if log.plan_score is not None else 0.0,
        officer_name=log.actor_name,
        actor_role=log.actor_role,
        scenario_id=log.scenario_id,
        request_id=log.request_id,
        created_at=log.created_at,
    )


@router.post("/decisions", response_model=DecisionRecord, status_code=status.HTTP_201_CREATED)
def create_decision(
    payload: DecisionCreateRequest,
    officer: User = Depends(require_roles("municipal")),
    db: Session = Depends(get_db),
) -> DecisionRecord:
    _, log = apply_municipal_decision(
        db,
        officer=officer,
        plan_id=payload.plan_id,
        action=payload.action,
        reason=payload.reason,
        scenario_id=payload.scenario_id,
    )
    return _log_to_record(log)


@router.get("/decisions", response_model=list[DecisionRecord])
def list_decisions(
    response: Response,
    ward_id: str | None = Query(default=None),
    action: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_roles("municipal", "analyst", "youth_council")),
    db: Session = Depends(get_db),
) -> list[DecisionRecord]:
    stmt = select(DecisionLog).where(DecisionLog.entity_type == "plan").order_by(DecisionLog.created_at.desc())
    if ward_id:
        stmt = stmt.where(DecisionLog.ward_id == ward_id)
    if action:
        stmt = stmt.where(DecisionLog.action == action)

    rows = db.scalars(stmt).all()
    total = len(rows)
    total_pages = max(1, math.ceil(total / page_size))
    offset = (page - 1) * page_size
    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Page"] = str(page)
    response.headers["X-Page-Size"] = str(page_size)
    response.headers["X-Total-Pages"] = str(total_pages)
    return [_log_to_record(r) for r in rows[offset : offset + page_size]]


@router.get("/decision-log", response_model=list[DecisionRecord])
def get_public_decision_log(
    response: Response,
    ward_id: str | None = Query(default=None),
    action: str | None = Query(default=None),
    include_scenarios: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[DecisionRecord]:
    stmt = select(DecisionLog).order_by(DecisionLog.created_at.desc())
    if not include_scenarios:
        stmt = stmt.where(DecisionLog.entity_type == "plan")
    if ward_id:
        stmt = stmt.where(DecisionLog.ward_id == ward_id)
    if action:
        stmt = stmt.where(DecisionLog.action == action)

    rows = db.scalars(stmt).all()
    total = len(rows)
    total_pages = max(1, math.ceil(total / page_size))
    offset = (page - 1) * page_size
    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Page"] = str(page)
    response.headers["X-Page-Size"] = str(page_size)
    response.headers["X-Total-Pages"] = str(total_pages)
    return [_log_to_record(r) for r in rows[offset : offset + page_size]]
