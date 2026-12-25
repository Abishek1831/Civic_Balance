from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.types import json_type, utcnow


class Budget(Base):
    __tablename__ = "budgets"
    __table_args__ = (
        UniqueConstraint("scope", "ward_id", "pool", "fiscal_year", name="uq_budgets_scope_ward_pool_fy"),
        CheckConstraint("scope IN ('city', 'ward')", name="ck_budgets_scope_valid"),
        CheckConstraint("pool IN ('municipal', 'csr')", name="ck_budgets_pool_valid"),
        CheckConstraint("allocated_inr >= 0", name="ck_budgets_allocated_nonneg"),
        CheckConstraint("spent_inr >= 0", name="ck_budgets_spent_nonneg"),
        CheckConstraint("spent_inr <= allocated_inr", name="ck_budgets_no_overspend"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    ward_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("wards.id", ondelete="RESTRICT"), nullable=True)
    pool: Mapped[str] = mapped_column(String(16), nullable=False)
    fiscal_year: Mapped[str] = mapped_column(String(16), nullable=False, default="2026-27")
    allocated_inr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    spent_inr: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class OptimizationScenario(Base):
    __tablename__ = "optimization_scenarios"
    __table_args__ = (
        CheckConstraint(
            "scenario_type IN ('popularity', 'need', 'balanced')",
            name="ck_opt_scenario_type_valid",
        ),
        CheckConstraint("budget_limit_inr >= 0", name="ck_opt_budget_nonneg"),
        CheckConstraint("total_cost_inr >= 0", name="ck_opt_total_cost_nonneg"),
        CheckConstraint("total_cost_inr <= budget_limit_inr", name="ck_opt_within_budget"),
        Index("ix_opt_scenarios_created", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    scenario_type: Mapped[str] = mapped_column(String(24), nullable=False)
    budget_pool: Mapped[str] = mapped_column(String(16), nullable=False, default="municipal")
    budget_limit_inr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    min_high_need_wards: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    constraints_json: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False, default=dict)
    feasible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    infeasibility_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    selected_plan_ids: Mapped[list[str]] = mapped_column(json_type(), nullable=False, default=list)
    total_cost_inr: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    summary_json: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False, default=dict)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    config_version: Mapped[str] = mapped_column(String(64), nullable=False)
    adapter_status: Mapped[str] = mapped_column(String(64), nullable=False, default="reference_ortools_awaiting_m4")
    requested_by: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AllocatedProject(Base):
    __tablename__ = "allocated_projects"
    __table_args__ = (
        UniqueConstraint("plan_id", name="uq_allocated_projects_plan"),
        CheckConstraint("budget_pool IN ('municipal', 'csr')", name="ck_projects_pool_valid"),
        CheckConstraint(
            "status IN ('approved', 'in_progress', 'completed', 'deferred')",
            name="ck_projects_status_valid",
        ),
        CheckConstraint("approved_budget_inr >= 0", name="ck_projects_approved_nonneg"),
        CheckConstraint("planned_expenditure_inr >= 0", name="ck_projects_planned_nonneg"),
        CheckConstraint("actual_expenditure_inr >= 0", name="ck_projects_actual_nonneg"),
        CheckConstraint(
            "completion_percent >= 0 AND completion_percent <= 100",
            name="ck_projects_completion_range",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    plan_id: Mapped[str] = mapped_column(String(64), ForeignKey("plans.id", ondelete="RESTRICT"), nullable=False)
    ward_id: Mapped[str] = mapped_column(String(64), ForeignKey("wards.id", ondelete="RESTRICT"), nullable=False)
    budget_pool: Mapped[str] = mapped_column(String(16), nullable=False)
    approved_budget_inr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    planned_expenditure_inr: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    actual_expenditure_inr: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="approved")
    completion_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_impact: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False, default=dict)
    planned_impact: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False, default=dict)
    verified_impact: Mapped[dict[str, Any] | None] = mapped_column(json_type(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class Milestone(Base):
    __tablename__ = "milestones"
    __table_args__ = (
        CheckConstraint(
            "status IN ('planned', 'in_progress', 'completed', 'delayed')",
            name="ck_milestones_status_valid",
        ),
        CheckConstraint("planned_spend_inr >= 0", name="ck_milestones_planned_nonneg"),
        CheckConstraint("actual_spend_inr >= 0", name="ck_milestones_actual_nonneg"),
        CheckConstraint(
            "completion_percent >= 0 AND completion_percent <= 100",
            name="ck_milestones_completion_range",
        ),
        Index("ix_milestones_project", "project_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("allocated_projects.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="planned")
    planned_spend_inr: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    actual_spend_inr: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    completion_percent: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class CouncilReview(Base):
    __tablename__ = "council_reviews"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'responded')", name="ck_council_reviews_status_valid"),
        Index("ix_council_reviews_plan_status", "plan_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    plan_id: Mapped[str] = mapped_column(String(64), ForeignKey("plans.id", ondelete="CASCADE"), nullable=False)
    reviewer_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    reviewer_name: Mapped[str] = mapped_column(String(120), nullable=False)
    climate_lens: Mapped[str] = mapped_column(String(120), nullable=False, default="Long-term climate resilience")
    recommendation: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_stance: Mapped[str] = mapped_column(String(32), nullable=False, default="support_with_conditions")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class CouncilResponse(Base):
    __tablename__ = "council_responses"
    __table_args__ = (
        UniqueConstraint("review_id", name="uq_council_responses_review"),
        CheckConstraint(
            "decision_alignment IN ('accepted', 'partially_accepted', 'noted', 'rejected')",
            name="ck_council_response_alignment_valid",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    review_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("council_reviews.id", ondelete="CASCADE"), nullable=False
    )
    responder_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    responder_name: Mapped[str] = mapped_column(String(120), nullable=False)
    response_text: Mapped[str] = mapped_column(Text, nullable=False)
    decision_alignment: Mapped[str] = mapped_column(String(32), nullable=False, default="accepted")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class DecisionLog(Base):
    """Append-only public-safe audit & decision ledger."""

    __tablename__ = "decision_logs"
    __table_args__ = (
        Index("ix_decision_logs_created", "created_at"),
        Index("ix_decision_logs_plan", "plan_id"),
        Index("ix_decision_logs_entity", "entity_type", "entity_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    actor_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_name: Mapped[str] = mapped_column(String(120), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    action: Mapped[str] = mapped_column(String(48), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    plan_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    plan_title: Mapped[str | None] = mapped_column(String(180), nullable=True)
    ward_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    previous_state: Mapped[str | None] = mapped_column(String(48), nullable=True)
    new_state: Mapped[str | None] = mapped_column(String(48), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    plan_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    scenario_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


@event.listens_for(DecisionLog, "before_update")
def _prevent_decision_log_update(_mapper: Any, _connection: Any, _target: Any) -> None:
    raise ValueError("decision_logs records are append-only and cannot be updated.")


@event.listens_for(DecisionLog, "before_delete")
def _prevent_decision_log_delete(_mapper: Any, _connection: Any, _target: Any) -> None:
    raise ValueError("decision_logs records are append-only and cannot be deleted.")
