from __future__ import annotations

import uuid
from typing import Any

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.locking import dialect_write_guard
from app.models.auth import User
from app.models.governance import AllocatedProject, Budget, DecisionLog
from app.models.planning import Plan, Score, Simulation
from app.services.audit import record_decision_log
from app.services.notifications import notify_user

# Explicit approval workflow state machine.
# Note: 'draft' -> 'submitted' is handled exclusively by POST /api/plans/{id}/submit.
# Municipal officers may approve directly from submitted (once validated), verified, or selected
# to support both multi-step review and one-click approval console flows.
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "draft": set(),
    "submitted": {"under_review", "verified", "selected", "approved", "deferred", "rejected"},
    "under_review": {"verified", "selected", "approved", "deferred", "rejected"},
    "verified": {"selected", "approved", "deferred", "rejected"},
    "selected": {"approved", "deferred", "rejected"},
    "approved": {"in_progress", "deferred"},
    "in_progress": {"completed", "deferred"},
    "deferred": {"under_review", "verified", "approved", "rejected"},
    "rejected": set(),
    "completed": set(),
}

REASONS_REQUIRED_ACTIONS = {"approved", "rejected", "deferred"}


def apply_municipal_decision(
    db: Session,
    *,
    officer: User,
    plan_id: str,
    action: str,
    reason: str,
    scenario_id: str | None = None,
) -> tuple[Plan, DecisionLog]:
    cleaned_reason = reason.strip()
    if action in REASONS_REQUIRED_ACTIONS and not cleaned_reason:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "REASON_REQUIRED",
            "A written reason is mandatory for approve, reject, and defer decisions.",
        )
    if not cleaned_reason:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "REASON_REQUIRED",
            "A written reason is mandatory for every municipal decision.",
        )

    with dialect_write_guard(db):
        return _apply_decision_locked(
            db,
            officer=officer,
            plan_id=plan_id,
            action=action,
            cleaned_reason=cleaned_reason,
            scenario_id=scenario_id,
        )


def _apply_decision_locked(
    db: Session,
    *,
    officer: User,
    plan_id: str,
    action: str,
    cleaned_reason: str,
    scenario_id: str | None = None,
) -> tuple[Plan, DecisionLog]:
    # Lock the plan row to serialize concurrent decisions on the same plan
    plan = db.scalar(select(Plan).where(Plan.id == plan_id).with_for_update())
    if plan is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PLAN_NOT_FOUND", f"Plan '{plan_id}' was not found.")

    prev_status = plan.status
    if action == "approved" and prev_status in ("approved", "in_progress", "completed"):
        raise AppError(
            status.HTTP_409_CONFLICT,
            "DUPLICATE_APPROVAL",
            "Plan has already been approved.",
        )

    allowed_next = ALLOWED_TRANSITIONS.get(prev_status, set())
    if action not in allowed_next:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "ILLEGAL_STATE_TRANSITION",
            f"Cannot transition plan from '{prev_status}' to '{action}'.",
            {"previousState": prev_status, "requestedState": action, "allowedNext": sorted(allowed_next)},
        )

    latest_score = db.scalar(select(Score).where(Score.plan_id == plan.id).order_by(Score.created_at.desc()))
    latest_sim = db.scalar(
        select(Simulation)
        .where(Simulation.plan_id == plan.id, Simulation.status == "completed")
        .order_by(Simulation.created_at.desc())
    )
    plan_score_val = float(latest_score.total_score) if latest_score else 0.0

    # Atomic budget lock & allocation for approvals (lock city before ward to avoid deadlocks)
    if action == "approved":
        if not plan.is_valid:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "PLAN_GATE_FAILED",
                "Cannot approve a plan that has not passed hard gate validation.",
            )

        existing_project = db.scalar(select(AllocatedProject).where(AllocatedProject.plan_id == plan.id))
        if existing_project is not None:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "DUPLICATE_APPROVAL",
                "An allocated project already exists for this plan.",
            )

        city_budget = db.scalar(
            select(Budget)
            .where(Budget.scope == "city", Budget.ward_id.is_(None), Budget.pool == plan.budget_pool)
            .with_for_update()
        )
        ward_budget = db.scalar(
            select(Budget)
            .where(Budget.scope == "ward", Budget.ward_id == plan.ward_id, Budget.pool == plan.budget_pool)
            .with_for_update()
        )
        plan_cost = int(plan.total_cost_inr)

        if city_budget is not None and (city_budget.spent_inr + plan_cost) > city_budget.allocated_inr:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "CITY_BUDGET_EXCEEDED",
                "Insufficient remaining citywide budget to approve this plan.",
                {
                    "planCostInr": plan_cost,
                    "cityRemainingInr": int(city_budget.allocated_inr - city_budget.spent_inr),
                    "pool": plan.budget_pool,
                },
            )
        if ward_budget is not None and (ward_budget.spent_inr + plan_cost) > ward_budget.allocated_inr:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "WARD_BUDGET_EXCEEDED",
                "Insufficient remaining ward budget to approve this plan.",
                {
                    "planCostInr": plan_cost,
                    "wardRemainingInr": int(ward_budget.allocated_inr - ward_budget.spent_inr),
                    "wardId": plan.ward_id,
                    "pool": plan.budget_pool,
                },
            )

        if city_budget is not None:
            city_budget.spent_inr = int(city_budget.spent_inr) + plan_cost
        if ward_budget is not None:
            ward_budget.spent_inr = int(ward_budget.spent_inr) + plan_cost

        estimated_impact: dict[str, Any] = {
            "label": "estimated",
            "isSimulatedEstimate": True,
            "indicators": dict(latest_sim.indicators) if latest_sim else {},
        }
        planned_impact: dict[str, Any] = {
            "label": "planned",
            "targetIndicators": dict(latest_sim.indicators) if latest_sim else {},
        }
        project = AllocatedProject(
            id=f"prj-{uuid.uuid4().hex[:14]}",
            plan_id=plan.id,
            ward_id=plan.ward_id,
            budget_pool=plan.budget_pool,
            approved_budget_inr=plan_cost,
            planned_expenditure_inr=plan_cost,
            actual_expenditure_inr=0,
            status="approved",
            completion_percent=0,
            estimated_impact=estimated_impact,
            planned_impact=planned_impact,
            verified_impact=None,
        )
        db.add(project)

    plan.status = action

    log = record_decision_log(
        db,
        actor_id=officer.id,
        actor_name=officer.name,
        actor_role=officer.role_name,
        action=action,
        entity_type="plan",
        entity_id=plan.id,
        plan_id=plan.id,
        plan_title=plan.title,
        ward_id=plan.ward_id,
        previous_state=prev_status,
        new_state=action,
        reason=cleaned_reason,
        plan_score=plan_score_val,
        scenario_id=scenario_id,
        metadata={"costInr": int(plan.total_cost_inr), "budgetPool": plan.budget_pool},
    )

    notify_user(
        db,
        user_id=plan.owner_id,
        notif_type=f"plan_{action}",
        title=f"Plan {action.replace('_', ' ').title()}",
        message=f"'{plan.title}' moved from {prev_status} to {action}. Reason: {cleaned_reason}",
        entity_type="plan",
        entity_id=plan.id,
    )

    db.commit()
    db.refresh(plan)
    db.refresh(log)
    return plan, log
