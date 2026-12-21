from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.types import json_type, utcnow


class VotingRound(Base):
    __tablename__ = "voting_rounds"
    __table_args__ = (
        CheckConstraint("credits_per_resident > 0", name="ck_voting_rounds_credits_pos"),
        CheckConstraint("per_plan_vote_cap > 0", name="ck_voting_rounds_cap_pos"),
        CheckConstraint("status IN ('upcoming', 'active', 'closed')", name="ck_voting_rounds_status_valid"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    credits_per_resident: Mapped[int] = mapped_column(Integer, nullable=False, default=100)
    per_plan_vote_cap: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Endorsement(Base):
    __tablename__ = "endorsements"
    __table_args__ = (
        UniqueConstraint("round_id", "user_id", "plan_id", name="uq_endorsements_ballot_per_plan"),
        UniqueConstraint("idempotency_key", name="uq_endorsements_idempotency"),
        CheckConstraint("votes >= 1", name="ck_endorsements_votes_pos"),
        CheckConstraint("credit_cost = votes * votes", name="ck_endorsements_quadratic_cost"),
        Index("ix_endorsements_round_user", "round_id", "user_id"),
        Index("ix_endorsements_plan", "plan_id"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    round_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("voting_rounds.id", ondelete="RESTRICT"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    plan_id: Mapped[str] = mapped_column(String(64), ForeignKey("plans.id", ondelete="CASCADE"), nullable=False)
    votes: Mapped[int] = mapped_column(Integer, nullable=False)
    credit_cost: Mapped[int] = mapped_column(Integer, nullable=False)
    channel: Mapped[str] = mapped_column(String(24), nullable=False, default="web")
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class VoiceCreditTransaction(Base):
    __tablename__ = "voice_credit_transactions"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_credit_tx_idempotency"),
        CheckConstraint("balance_after >= 0", name="ck_credit_tx_balance_nonneg"),
        CheckConstraint("tx_type IN ('grant', 'endorse', 'adjustment')", name="ck_credit_tx_type_valid"),
        Index("ix_credit_tx_round_user_created", "round_id", "user_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    round_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("voting_rounds.id", ondelete="RESTRICT"), nullable=False
    )
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    plan_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("plans.id", ondelete="SET NULL"), nullable=True)
    endorsement_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("endorsements.id", ondelete="SET NULL"), nullable=True
    )
    tx_type: Mapped[str] = mapped_column(String(24), nullable=False)
    credit_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Comment(Base):
    __tablename__ = "comments"
    __table_args__ = (
        CheckConstraint("language IN ('en', 'ta', 'mixed')", name="ck_comments_language_valid"),
        Index("ix_comments_plan_created", "plan_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    plan_id: Mapped[str] = mapped_column(String(64), ForeignKey("plans.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    author_name: Mapped[str] = mapped_column(String(120), nullable=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    body: Mapped[str] = mapped_column(Text, nullable=False)
    parent_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("comments.id", ondelete="CASCADE"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_read_created", "user_id", "is_read", "created_at"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class SmsSimulatorLog(Base):
    __tablename__ = "sms_simulator_logs"
    __table_args__ = (
        CheckConstraint("command IN ('STATUS', 'REPORT', 'ENDORSE', 'UNKNOWN')", name="ck_sms_command_valid"),
        CheckConstraint("status IN ('processed', 'rejected')", name="ck_sms_status_valid"),
        Index("ix_sms_logs_created", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    phone_number: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    user_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    command: Mapped[str] = mapped_column(String(24), nullable=False)
    raw_message: Mapped[str] = mapped_column(Text, nullable=False)
    parsed_payload: Mapped[dict[str, Any]] = mapped_column(json_type(), nullable=False, default=dict)
    reply_message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="processed")
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
