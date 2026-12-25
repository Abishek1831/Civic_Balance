"""Initial relational schema (16 ORM tables; PostGIS wards & plan_placements in schema_postgis.sql).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-25
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("name", sa.String(32), primary_key=True),
        sa.Column("description", sa.String(200), nullable=False),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("email", sa.String(180), nullable=False, unique=True),
        sa.Column("role", sa.String(32), sa.ForeignKey("roles.name"), nullable=False),
        sa.Column("password_hash", sa.String(256), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "budgets",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("ward_id", sa.String(32), nullable=True),
        sa.Column("pool", sa.String(32), nullable=False),
        sa.Column("amount_inr", sa.BigInteger(), nullable=False),
        sa.Column("round_label", sa.String(64), nullable=False),
    )
    op.create_table(
        "catalogue",
        sa.Column("id", sa.String(48), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("name_ta", sa.String(120), nullable=True),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("cost_inr", sa.BigInteger(), nullable=False),
        sa.Column("build_time_days", sa.Integer(), nullable=False),
        sa.Column("effect_radius_m", sa.Float(), nullable=False),
        sa.Column("capacity_value", sa.Float(), nullable=False),
        sa.Column("placement_rules", sa.JSON(), nullable=False),
    )
    op.create_table(
        "plans",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("ward_id", sa.String(32), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("author_id", sa.String(64), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("budget_pool", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("total_cost_inr", sa.BigInteger(), nullable=False),
        sa.Column("support_votes", sa.Integer(), nullable=False),
        sa.Column("forked_from", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_plans_ward_id", "plans", ["ward_id"])

    op.create_table(
        "simulations",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("plan_id", sa.String(64), sa.ForeignKey("plans.id"), nullable=False),
        sa.Column("plan_hash", sa.String(32), nullable=False),
        sa.Column("event", sa.String(48), nullable=False),
        sa.Column("result_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "scores",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("plan_id", sa.String(64), sa.ForeignKey("plans.id"), nullable=False),
        sa.Column("total_score", sa.Float(), nullable=False),
        sa.Column("submittable", sa.Boolean(), nullable=False),
        sa.Column("score_card_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "endorsements",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.String(64), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("plan_id", sa.String(64), sa.ForeignKey("plans.id"), nullable=False),
        sa.Column("round_label", sa.String(32), nullable=False),
        sa.Column("votes", sa.Integer(), nullable=False),
        sa.Column("credits_cost", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "comments",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("plan_id", sa.String(64), sa.ForeignKey("plans.id"), nullable=False),
        sa.Column("author_name", sa.String(120), nullable=False),
        sa.Column("language", sa.String(16), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("theme", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "council_reviews",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("plan_id", sa.String(64), sa.ForeignKey("plans.id"), nullable=False),
        sa.Column("submitted_by", sa.String(120), nullable=False),
        sa.Column("stance", sa.String(32), nullable=False),
        sa.Column("climate_rationale", sa.Text(), nullable=False),
        sa.Column("municipal_response_status", sa.String(32), nullable=False),
        sa.Column("municipal_response_text", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "scenarios",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("scenario_key", sa.String(32), nullable=False),
        sa.Column("budget_inr", sa.BigInteger(), nullable=False),
        sa.Column("result_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "allocated_projects",
        sa.Column("plan_id", sa.String(64), sa.ForeignKey("plans.id"), primary_key=True),
        sa.Column("ward_id", sa.String(32), nullable=False),
        sa.Column("planned_budget_inr", sa.BigInteger(), nullable=False),
        sa.Column("actual_spend_inr", sa.BigInteger(), nullable=False),
        sa.Column("progress_pct", sa.Integer(), nullable=False),
        sa.Column("outcome_labels_json", sa.JSON(), nullable=False),
    )
    op.create_table(
        "milestones",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("plan_id", sa.String(64), sa.ForeignKey("allocated_projects.plan_id"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
    )
    op.create_table(
        "decision_logs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("plan_id", sa.String(64), sa.ForeignKey("plans.id"), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("score_snapshot", sa.Float(), nullable=False),
        sa.Column("scenario", sa.String(32), nullable=False),
        sa.Column("officer", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "notifications",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("plan_id", sa.String(64), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "sms_log",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("phone_masked", sa.String(32), nullable=False),
        sa.Column("incoming", sa.Text(), nullable=False),
        sa.Column("reply", sa.Text(), nullable=False),
        sa.Column("simulated", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    for table in (
        "sms_log",
        "notifications",
        "decision_logs",
        "milestones",
        "allocated_projects",
        "scenarios",
        "council_reviews",
        "comments",
        "endorsements",
        "scores",
        "simulations",
        "plans",
        "catalogue",
        "budgets",
        "users",
        "roles",
    ):
        op.drop_table(table)
