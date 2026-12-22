"""SQLAlchemy 2.0 ORM Models covering all 18 Blueprint Section 12 tables.
Note: PostGIS geometry columns (wards.geom, plan_placements.geom) are managed by backend/app/gis/schema_postgis.sql.
"""
from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import (
    BigInteger, Boolean, Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text
)
from sqlalchemy.orm import declarative_base

Base = declarative_base()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(Base):
    __tablename__ = "roles"
    name = Column(String(32), primary_key=True)
    description = Column(String(200), nullable=False)


class User(Base):
    __tablename__ = "users"
    id = Column(String(64), primary_key=True)
    name = Column(String(120), nullable=False)
    email = Column(String(180), unique=True, nullable=False, index=True)
    role = Column(String(32), ForeignKey("roles.name"), nullable=False)
    password_hash = Column(String(256), nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class Budget(Base):
    __tablename__ = "budgets"
    id = Column(String(64), primary_key=True)
    ward_id = Column(String(32), nullable=True)
    pool = Column(String(32), nullable=False)
    amount_inr = Column(BigInteger, nullable=False)
    round_label = Column(String(64), nullable=False, default="2026-R1")


class CatalogueItem(Base):
    __tablename__ = "catalogue"
    id = Column(String(48), primary_key=True)
    name = Column(String(120), nullable=False)
    name_ta = Column(String(120))
    category = Column(String(32), nullable=False)
    cost_inr = Column(BigInteger, nullable=False)
    build_time_days = Column(Integer, nullable=False)
    effect_radius_m = Column(Float, nullable=False)
    capacity_value = Column(Float, nullable=False)
    placement_rules = Column(JSON, nullable=False)


class Plan(Base):
    __tablename__ = "plans"
    id = Column(String(64), primary_key=True)
    ward_id = Column(String(32), nullable=False, index=True)
    title = Column(String(160), nullable=False)
    description = Column(Text, default="")
    author_id = Column(String(64), ForeignKey("users.id"), nullable=True)
    budget_pool = Column(String(32), nullable=False, default="municipal")
    status = Column(String(32), nullable=False, default="draft")
    version = Column(Integer, nullable=False, default=1)
    total_cost_inr = Column(BigInteger, nullable=False, default=0)
    support_votes = Column(Integer, nullable=False, default=0)
    forked_from = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class Simulation(Base):
    __tablename__ = "simulations"
    id = Column(String(64), primary_key=True)
    plan_id = Column(String(64), ForeignKey("plans.id"), nullable=False, index=True)
    plan_hash = Column(String(32), nullable=False, index=True)
    event = Column(String(48), nullable=False, default="design_storm")
    result_json = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class Score(Base):
    __tablename__ = "scores"
    id = Column(String(64), primary_key=True)
    plan_id = Column(String(64), ForeignKey("plans.id"), nullable=False, index=True)
    total_score = Column(Float, nullable=False)
    submittable = Column(Boolean, nullable=False, default=True)
    score_card_json = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class Endorsement(Base):
    __tablename__ = "endorsements"
    id = Column(String(64), primary_key=True)
    user_id = Column(String(64), ForeignKey("users.id"), nullable=False, index=True)
    plan_id = Column(String(64), ForeignKey("plans.id"), nullable=False, index=True)
    round_label = Column(String(32), nullable=False, default="2026-R1")
    votes = Column(Integer, nullable=False)
    credits_cost = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class Comment(Base):
    __tablename__ = "comments"
    id = Column(String(64), primary_key=True)
    plan_id = Column(String(64), ForeignKey("plans.id"), nullable=False, index=True)
    author_name = Column(String(120), nullable=False)
    language = Column(String(16), nullable=False, default="en")
    text = Column(Text, nullable=False)
    theme = Column(String(32), nullable=False, default="general")
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class CouncilReview(Base):
    __tablename__ = "council_reviews"
    id = Column(String(64), primary_key=True)
    plan_id = Column(String(64), ForeignKey("plans.id"), nullable=False, index=True)
    submitted_by = Column(String(120), nullable=False)
    stance = Column(String(32), nullable=False)
    climate_rationale = Column(Text, nullable=False)
    municipal_response_status = Column(String(32), nullable=False, default="pending")
    municipal_response_text = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)
    responded_at = Column(DateTime(timezone=True), nullable=True)


class ScenarioRun(Base):
    __tablename__ = "scenarios"
    id = Column(String(64), primary_key=True)
    scenario_key = Column(String(32), nullable=False)
    budget_inr = Column(BigInteger, nullable=False)
    result_json = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class AllocatedProject(Base):
    __tablename__ = "allocated_projects"
    plan_id = Column(String(64), ForeignKey("plans.id"), primary_key=True)
    ward_id = Column(String(32), nullable=False)
    planned_budget_inr = Column(BigInteger, nullable=False)
    actual_spend_inr = Column(BigInteger, nullable=False, default=0)
    progress_pct = Column(Integer, nullable=False, default=0)
    outcome_labels_json = Column(JSON, nullable=False)


class Milestone(Base):
    __tablename__ = "milestones"
    id = Column(String(64), primary_key=True)
    plan_id = Column(String(64), ForeignKey("allocated_projects.plan_id"), nullable=False)
    name = Column(String(200), nullable=False)
    status = Column(String(32), nullable=False, default="pending")


class DecisionLog(Base):
    """Append-only public decision log (never update or delete rows)."""
    __tablename__ = "decision_logs"
    id = Column(String(64), primary_key=True)
    plan_id = Column(String(64), ForeignKey("plans.id"), nullable=False)
    action = Column(String(32), nullable=False)
    reason = Column(Text, nullable=False)
    score_snapshot = Column(Float, nullable=False)
    scenario = Column(String(32), nullable=False)
    officer = Column(String(120), nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class Notification(Base):
    __tablename__ = "notifications"
    id = Column(String(64), primary_key=True)
    plan_id = Column(String(64), nullable=True)
    message = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow)


class SmsLog(Base):
    __tablename__ = "sms_log"
    id = Column(String(64), primary_key=True)
    phone_masked = Column(String(32), nullable=False)
    incoming = Column(Text, nullable=False)
    reply = Column(Text, nullable=False)
    simulated = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)
