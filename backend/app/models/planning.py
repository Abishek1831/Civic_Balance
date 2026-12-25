from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.types import json_type, utcnow


class Ward(Base):
    __tablename__ = "wards"
    __table_args__ = (
        CheckConstraint("households >= 0", name="ck_wards_households_nonneg"),
        CheckConstraint("population >= 0", name="ck_wards_population_nonneg"),
        CheckConstraint("municipal_budget_inr >= 0", name="ck_wards_mun_budget_nonneg"),
        CheckConstraint("csr_pool_inr >= 0", name="ck_wards_csr_pool_nonneg"),
        CheckConstraint("need_index >= 0 AND need_index <= 1", name="ck_wards_need_index_range"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    primary_issue: Mapped[str] = mapped_column(Text, nullable=False)
    households: Mapped[int] = mapped_column(Integer, nullable=False)
    population: Mapped[int] = mapped_column(Integer, nullable=False)
    municipal_budget_inr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    csr_pool_inr: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    need_index: Mapped[float] = mapped_column(Float, nullable=False)
    center_lat: Mapped[float] = mapped_column(Float, nullable=False, default=13.0827)
    center_lng: Mapped[float] = mapped_column(Float, nullable=False, default=80.2707)
    boundary_geojson: Mapped[dict[str, Any] | None] = mapped_column(json_type(), nullable=True)
    baseline_metrics: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False, default=dict)
    grid_version: Mapped[str] = mapped_column(String(64), nullable=False, default="m5-ref-grid-0.1.0")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class InterventionCatalogue(Base):
    __tablename__ = "intervention_catalogue"
    __table_args__ = (
        CheckConstraint("cost_inr > 0", name="ck_catalogue_cost_pos"),
        CheckConstraint("build_time_days > 0", name="ck_catalogue_build_time_pos"),
        CheckConstraint("effect_radius_meters >= 0", name="ck_catalogue_effect_radius_nonneg"),
        CheckConstraint("capacity >= 0", name="ck_catalogue_capacity_nonneg"),
        CheckConstraint(
            "category IN ('flood', 'water', 'waste', 'green', 'lighting', 'access')",
            name="ck_catalogue_category_valid",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    name_ta: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    cost_inr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    build_time_days: Mapped[int] = mapped_column(Integer, nullable=False)
    effect_radius_meters: Mapped[int] = mapped_column(Integer, nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    maintenance_load: Mapped[str] = mapped_column(String(32), nullable=False, default="medium")
    allowed_pools: Mapped[list[str]] = mapped_column(json_type(), nullable=False, default=list)
    dependencies: Mapped[list[str]] = mapped_column(json_type(), nullable=False, default=list)
    placement_rules: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False, default=dict)
    source_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    config_version: Mapped[str] = mapped_column(String(64), nullable=False, default="0.1.0-bootstrap")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class Plan(Base):
    __tablename__ = "plans"
    __table_args__ = (
        CheckConstraint("budget_pool IN ('municipal', 'csr')", name="ck_plans_budget_pool_valid"),
        CheckConstraint(
            "status IN ('draft','submitted','under_review','verified','selected',"
            "'approved','in_progress','completed','deferred','rejected')",
            name="ck_plans_status_valid",
        ),
        CheckConstraint("total_cost_inr >= 0", name="ck_plans_total_cost_nonneg"),
        CheckConstraint("estimated_days >= 0", name="ck_plans_estimated_days_nonneg"),
        CheckConstraint("support_votes >= 0", name="ck_plans_support_votes_nonneg"),
        CheckConstraint("visibility IN ('private', 'public')", name="ck_plans_visibility_valid"),
        Index("ix_plans_ward_status", "ward_id", "status"),
        Index("ix_plans_owner_created", "owner_id", "created_at"),
        Index("ix_plans_canonical_hash", "canonical_hash"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ward_id: Mapped[str] = mapped_column(String(64), ForeignKey("wards.id", ondelete="RESTRICT"), nullable=False)
    owner_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    author_name: Mapped[str] = mapped_column(String(120), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    budget_pool: Mapped[str] = mapped_column(String(16), nullable=False, default="municipal")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    visibility: Mapped[str] = mapped_column(String(16), nullable=False, default="public")
    total_cost_inr: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    estimated_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    canonical_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    forked_from_plan_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("plans.id", ondelete="SET NULL"), nullable=True
    )
    support_votes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    placements: Mapped[list[PlanPlacement]] = relationship(
        "PlanPlacement", back_populates="plan", cascade="all, delete-orphan"
    )
    versions: Mapped[list[PlanVersion]] = relationship(
        "PlanVersion", back_populates="plan", cascade="all, delete-orphan"
    )


class PlanVersion(Base):
    __tablename__ = "plan_versions"
    __table_args__ = (
        UniqueConstraint("plan_id", "version_number", name="uq_plan_versions_plan_num"),
        CheckConstraint("version_number >= 1", name="ck_plan_versions_num_pos"),
        CheckConstraint("total_cost_inr >= 0", name="ck_plan_versions_cost_nonneg"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    plan_id: Mapped[str] = mapped_column(String(64), ForeignKey("plans.id", ondelete="CASCADE"), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    budget_pool: Mapped[str] = mapped_column(String(16), nullable=False)
    placements_snapshot: Mapped[list[dict[str, Any]]] = mapped_column(json_type(), nullable=False)
    canonical_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    total_cost_inr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    estimated_days: Mapped[int] = mapped_column(Integer, nullable=False)
    is_submitted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_immutable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    plan: Mapped[Plan] = relationship("Plan", back_populates="versions")


class PlanPlacement(Base):
    __tablename__ = "plan_placements"
    __table_args__ = (
        UniqueConstraint("plan_id", "x", "y", name="uq_plan_placements_tile"),
        CheckConstraint("x >= 0 AND y >= 0", name="ck_plan_placements_coords_nonneg"),
        Index("ix_plan_placements_plan", "plan_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    plan_id: Mapped[str] = mapped_column(String(64), ForeignKey("plans.id", ondelete="CASCADE"), nullable=False)
    ward_id: Mapped[str] = mapped_column(String(64), ForeignKey("wards.id", ondelete="RESTRICT"), nullable=False)
    intervention_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("intervention_catalogue.id", ondelete="RESTRICT"), nullable=False
    )
    x: Mapped[int] = mapped_column(Integer, nullable=False)
    y: Mapped[int] = mapped_column(Integer, nullable=False)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    plan: Mapped[Plan] = relationship("Plan", back_populates="placements")


class Simulation(Base):
    __tablename__ = "simulations"
    __table_args__ = (
        UniqueConstraint("cache_key", name="uq_simulations_cache_key"),
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed')",
            name="ck_simulations_status_valid",
        ),
        Index("ix_simulations_plan_created", "plan_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    plan_id: Mapped[str] = mapped_column(String(64), ForeignKey("plans.id", ondelete="CASCADE"), nullable=False)
    plan_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    event_id: Mapped[str] = mapped_column(String(64), nullable=False)
    cache_key: Mapped[str] = mapped_column(String(128), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    param_version: Mapped[str] = mapped_column(String(64), nullable=False)
    grid_version: Mapped[str] = mapped_column(String(64), nullable=False)
    event_version: Mapped[str] = mapped_column(String(64), nullable=False)
    adapter_status: Mapped[str] = mapped_column(String(64), nullable=False, default="reference_fallback_awaiting_m4")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="completed")
    is_simulated_estimate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    indicators: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False, default=dict)
    water_depth_frames: Mapped[list[Any]] = mapped_column(json_type(), nullable=False, default=list)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Score(Base):
    __tablename__ = "scores"
    __table_args__ = (
        CheckConstraint("total_score >= 0 AND total_score <= 100", name="ck_scores_total_range"),
        Index("ix_scores_plan_created", "plan_id", "created_at"),
        Index("ix_scores_plan_hash", "plan_hash"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    plan_id: Mapped[str] = mapped_column(String(64), ForeignKey("plans.id", ondelete="CASCADE"), nullable=False)
    simulation_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("simulations.id", ondelete="SET NULL"), nullable=True
    )
    plan_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    rubric_version: Mapped[str] = mapped_column(String(64), nullable=False)
    adapter_status: Mapped[str] = mapped_column(String(64), nullable=False, default="reference_fallback_awaiting_m4")
    total_score: Mapped[float] = mapped_column(Float, nullable=False)
    gates_passed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    gate_failures: Mapped[list[str]] = mapped_column(json_type(), nullable=False, default=list)
    components: Mapped[list[dict[str, Any]]] = mapped_column(json_type(), nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
