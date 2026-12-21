from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.data_loader import load_rubric_config
from app.core.database import get_db
from app.core.errors import AppError
from app.models.auth import User
from app.models.governance import AllocatedProject, CouncilResponse, CouncilReview, Milestone
from app.models.planning import Plan
from app.schemas.governance import (
    CouncilRespondRequest,
    CouncilResponseRecord,
    CouncilReviewCreateRequest,
    CouncilReviewRecord,
    MilestoneCreateRequest,
    MilestoneRecord,
    ProjectRecord,
    ProjectStatusPatchRequest,
)
from app.security.deps import require_roles
from app.services.audit import record_decision_log
from app.services.notifications import notify_role, notify_user

router = APIRouter(prefix="/api", tags=["council-and-projects"])


def _review_to_record(db: Session, review: CouncilReview) -> CouncilReviewRecord:
    plan = db.scalar(select(Plan).where(Plan.id == review.plan_id))
    resp = db.scalar(select(CouncilResponse).where(CouncilResponse.review_id == review.id))
    return CouncilReviewRecord(
        id=review.id,
        plan_id=review.plan_id,
        plan_title=plan.title if plan else review.plan_id,
        ward_id=plan.ward_id if plan else "",
        reviewer_name=review.reviewer_name,
        climate_lens=review.climate_lens,
        recommendation=review.recommendation,
        suggested_stance=review.suggested_stance,  # type: ignore[arg-type]
        status=review.status,  # type: ignore[arg-type]
        due_at=review.due_at,
        created_at=review.created_at,
        response=(
            CouncilResponseRecord(
                id=resp.id,
                review_id=resp.review_id,
                responder_name=resp.responder_name,
                response_text=resp.response_text,
                decision_alignment=resp.decision_alignment,  # type: ignore[arg-type]
                created_at=resp.created_at,
            )
            if resp
            else None
        ),
    )


@router.post("/council/reviews", response_model=CouncilReviewRecord, status_code=status.HTTP_201_CREATED)
def create_council_review(
    payload: CouncilReviewCreateRequest,
    reviewer: User = Depends(require_roles("youth_council")),
    db: Session = Depends(get_db),
) -> CouncilReviewRecord:
    plan = db.scalar(select(Plan).where(Plan.id == payload.plan_id))
    if plan is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PLAN_NOT_FOUND", f"Plan '{payload.plan_id}' not found.")
    if plan.status == "draft":
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "PLAN_NOT_ELIGIBLE",
            "Draft plans cannot be reviewed by the Youth Council.",
        )

    rubric = load_rubric_config()
    deadline_days = int(rubric.get("council_rules", {}).get("response_deadline_days", 14))
    review = CouncilReview(
        id=f"crev-{uuid.uuid4().hex[:14]}",
        plan_id=plan.id,
        reviewer_id=reviewer.id,
        reviewer_name=reviewer.name,
        climate_lens=payload.climate_lens.strip(),
        recommendation=payload.recommendation.strip(),
        suggested_stance=payload.suggested_stance,
        status="pending",
        due_at=datetime.now(UTC) + timedelta(days=deadline_days),
    )
    db.add(review)
    record_decision_log(
        db,
        actor_id=reviewer.id,
        actor_name=reviewer.name,
        actor_role=reviewer.role_name,
        action="council_review_submitted",
        entity_type="council_review",
        entity_id=review.id,
        plan_id=plan.id,
        plan_title=plan.title,
        ward_id=plan.ward_id,
        new_state="pending",
        reason=review.recommendation,
    )
    notify_role(
        db,
        role_name="municipal",
        notif_type="council_review_created",
        title="Youth Council Review Awaiting Response",
        message=f"Review on '{plan.title}' requires a formal municipal response within {deadline_days} days.",
        entity_type="council_review",
        entity_id=review.id,
    )
    db.commit()
    db.refresh(review)
    return _review_to_record(db, review)


@router.get("/council/reviews", response_model=list[CouncilReviewRecord])
def list_council_reviews(
    status_filter: str | None = Query(default=None, alias="status"),
    plan_id: str | None = Query(default=None),
    unanswered_only: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[CouncilReviewRecord]:
    stmt = select(CouncilReview).order_by(CouncilReview.created_at.desc())
    if status_filter:
        stmt = stmt.where(CouncilReview.status == status_filter)
    if unanswered_only:
        stmt = stmt.where(CouncilReview.status == "pending")
    if plan_id:
        stmt = stmt.where(CouncilReview.plan_id == plan_id)
    reviews = db.scalars(stmt).all()
    return [_review_to_record(db, r) for r in reviews]


@router.post("/council/reviews/{review_id}/respond", response_model=CouncilReviewRecord)
def respond_to_council_review(
    review_id: str,
    payload: CouncilRespondRequest,
    officer: User = Depends(require_roles("municipal")),
    db: Session = Depends(get_db),
) -> CouncilReviewRecord:
    review = db.scalar(select(CouncilReview).where(CouncilReview.id == review_id).with_for_update())
    if review is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "REVIEW_NOT_FOUND", f"Council review '{review_id}' not found.")

    existing = db.scalar(select(CouncilResponse).where(CouncilResponse.review_id == review.id))
    if existing is not None:
        raise AppError(status.HTTP_409_CONFLICT, "ALREADY_RESPONDED", "This council review already has a response.")

    resp = CouncilResponse(
        id=f"crsp-{uuid.uuid4().hex[:14]}",
        review_id=review.id,
        responder_id=officer.id,
        responder_name=officer.name,
        response_text=payload.response_text.strip(),
        decision_alignment=payload.decision_alignment,
    )
    review.status = "responded"
    db.add(resp)
    plan = db.scalar(select(Plan).where(Plan.id == review.plan_id))
    record_decision_log(
        db,
        actor_id=officer.id,
        actor_name=officer.name,
        actor_role=officer.role_name,
        action="council_response_recorded",
        entity_type="council_review",
        entity_id=review.id,
        plan_id=review.plan_id,
        plan_title=plan.title if plan else review.plan_id,
        ward_id=plan.ward_id if plan else None,
        previous_state="pending",
        new_state="responded",
        reason=payload.response_text.strip(),
    )
    notify_user(
        db,
        user_id=review.reviewer_id,
        notif_type="council_response",
        title="Municipal Response Recorded",
        message=f"Officer responded ({payload.decision_alignment}) to your review on '{plan.title if plan else review.plan_id}'.",
        entity_type="council_review",
        entity_id=review.id,
    )
    db.commit()
    db.refresh(review)
    return _review_to_record(db, review)


# ---- Project Implementation Tracking ----


def _project_to_record(db: Session, project: AllocatedProject) -> ProjectRecord:
    plan = db.scalar(select(Plan).where(Plan.id == project.plan_id))
    milestones = db.scalars(
        select(Milestone).where(Milestone.project_id == project.id).order_by(Milestone.created_at.asc())
    ).all()
    return ProjectRecord(
        id=project.id,
        plan_id=project.plan_id,
        plan_title=plan.title if plan else project.plan_id,
        ward_id=project.ward_id,
        budget_pool=project.budget_pool,  # type: ignore[arg-type]
        approved_budget_inr=int(project.approved_budget_inr),
        planned_expenditure_inr=int(project.planned_expenditure_inr),
        actual_expenditure_inr=int(project.actual_expenditure_inr),
        status=project.status,  # type: ignore[arg-type]
        completion_percent=int(project.completion_percent),
        estimated_impact=project.estimated_impact or {},
        planned_impact=project.planned_impact or {},
        verified_impact=project.verified_impact,
        milestones=[
            MilestoneRecord(
                id=m.id,
                project_id=m.project_id,
                title=m.title,
                description=m.description,
                target_date=m.target_date,
                completed_at=m.completed_at,
                status=m.status,
                planned_spend_inr=int(m.planned_spend_inr),
                actual_spend_inr=int(m.actual_spend_inr),
                completion_percent=int(m.completion_percent),
                created_at=m.created_at,
            )
            for m in milestones
        ],
        updated_at=project.updated_at,
    )


@router.get("/projects", response_model=list[ProjectRecord])
def list_projects(
    ward_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> list[ProjectRecord]:
    stmt = select(AllocatedProject).order_by(AllocatedProject.created_at.desc())
    if ward_id:
        stmt = stmt.where(AllocatedProject.ward_id == ward_id)
    if status_filter:
        stmt = stmt.where(AllocatedProject.status == status_filter)
    projects = db.scalars(stmt).all()
    return [_project_to_record(db, p) for p in projects]


@router.get("/projects/{project_id}", response_model=ProjectRecord)
def get_project(project_id: str, db: Session = Depends(get_db)) -> ProjectRecord:
    project = db.scalar(select(AllocatedProject).where(AllocatedProject.id == project_id))
    if project is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", f"Project '{project_id}' not found.")
    return _project_to_record(db, project)


@router.post("/projects/{project_id}/milestones", response_model=MilestoneRecord, status_code=status.HTTP_201_CREATED)
def add_milestone(
    project_id: str,
    payload: MilestoneCreateRequest,
    officer: User = Depends(require_roles("municipal")),
    db: Session = Depends(get_db),
) -> MilestoneRecord:
    project = db.scalar(select(AllocatedProject).where(AllocatedProject.id == project_id).with_for_update())
    if project is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", f"Project '{project_id}' not found.")

    milestone = Milestone(
        id=f"mls-{uuid.uuid4().hex[:14]}",
        project_id=project.id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        target_date=payload.target_date,
        completed_at=datetime.now(UTC) if payload.status == "completed" else None,
        status=payload.status,
        planned_spend_inr=int(payload.planned_spend_inr),
        actual_spend_inr=int(payload.actual_spend_inr),
        completion_percent=int(payload.completion_percent),
    )
    db.add(milestone)
    db.flush()

    # Recompute rollup from all milestones
    all_m = db.scalars(select(Milestone).where(Milestone.project_id == project.id)).all()
    if all_m:
        project.actual_expenditure_inr = sum(int(m.actual_spend_inr) for m in all_m)
        project.completion_percent = int(round(sum(int(m.completion_percent) for m in all_m) / len(all_m)))

    plan = db.scalar(select(Plan).where(Plan.id == project.plan_id))
    if plan:
        notify_user(
            db,
            user_id=plan.owner_id,
            notif_type="milestone_updated",
            title="Project Milestone Updated",
            message=f"Milestone '{milestone.title}' added to '{plan.title}' ({milestone.status}).",
            entity_type="project",
            entity_id=project.id,
        )
    db.commit()
    db.refresh(milestone)
    return MilestoneRecord(
        id=milestone.id,
        project_id=milestone.project_id,
        title=milestone.title,
        description=milestone.description,
        target_date=milestone.target_date,
        completed_at=milestone.completed_at,
        status=milestone.status,
        planned_spend_inr=int(milestone.planned_spend_inr),
        actual_spend_inr=int(milestone.actual_spend_inr),
        completion_percent=int(milestone.completion_percent),
        created_at=milestone.created_at,
    )


@router.patch("/projects/{project_id}/status", response_model=ProjectRecord)
def update_project_status(
    project_id: str,
    payload: ProjectStatusPatchRequest,
    officer: User = Depends(require_roles("municipal")),
    db: Session = Depends(get_db),
) -> ProjectRecord:
    project = db.scalar(select(AllocatedProject).where(AllocatedProject.id == project_id).with_for_update())
    if project is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", f"Project '{project_id}' not found.")

    prev = project.status
    project.status = payload.status
    if payload.completion_percent is not None:
        project.completion_percent = int(payload.completion_percent)
    if payload.actual_expenditure_inr is not None:
        project.actual_expenditure_inr = int(payload.actual_expenditure_inr)
    if payload.verified_impact is not None:
        # Enforce strict label separation: verified_impact is always tagged 'verified'
        project.verified_impact = {**payload.verified_impact, "label": "verified", "isSimulatedEstimate": False}

    plan = db.scalar(select(Plan).where(Plan.id == project.plan_id))
    if plan is not None:
        plan.status = payload.status
        record_decision_log(
            db,
            actor_id=officer.id,
            actor_name=officer.name,
            actor_role=officer.role_name,
            action="project_status_updated",
            entity_type="project",
            entity_id=project.id,
            plan_id=plan.id,
            plan_title=plan.title,
            ward_id=project.ward_id,
            previous_state=prev,
            new_state=payload.status,
            reason=payload.reason.strip(),
        )
        notify_user(
            db,
            user_id=plan.owner_id,
            notif_type="milestone_updated",
            title="Project Status Changed",
            message=f"Project '{plan.title}' moved to {payload.status}.",
            entity_type="project",
            entity_id=project.id,
        )
    db.commit()
    db.refresh(project)
    return _project_to_record(db, project)
