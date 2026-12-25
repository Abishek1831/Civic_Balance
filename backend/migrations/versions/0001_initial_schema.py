"""Initial CIVIC-BALANCE WARDWISE schema with PostGIS spatial columns and append-only triggers.

Revision ID: 0001_initial_schema
Revises: None
Create Date: 2026-12-21
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import app.models  # noqa: F401
from app.core.database import Base

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    if is_postgres:
        # Enable PostGIS when available on the PostgreSQL server
        has_postgis = bind.execute(sa.text("SELECT 1 FROM pg_available_extensions WHERE name = 'postgis'")).first()
        if has_postgis:
            op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    # Create all normalized tables with PKs, FKs, unique, check constraints, and indexes
    Base.metadata.create_all(bind=bind)

    if is_postgres:
        postgis_enabled = bind.execute(sa.text("SELECT 1 FROM pg_extension WHERE extname = 'postgis'")).first()
        if postgis_enabled:
            op.execute("ALTER TABLE wards ADD COLUMN IF NOT EXISTS geom geometry(MultiPolygon, 4326)")
            op.execute("CREATE INDEX IF NOT EXISTS ix_wards_geom_gist ON wards USING GIST (geom)")
            op.execute("ALTER TABLE plan_placements ADD COLUMN IF NOT EXISTS geom geometry(Point, 4326)")
            op.execute("CREATE INDEX IF NOT EXISTS ix_plan_placements_geom_gist ON plan_placements USING GIST (geom)")

        # Enforce database-level append-only immutability for audit and credit ledgers
        op.execute(
            """
            CREATE OR REPLACE FUNCTION prevent_ledger_mutation()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION '% records are append-only and cannot be modified or deleted', TG_TABLE_NAME;
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        op.execute(
            """
            DROP TRIGGER IF EXISTS trg_decision_logs_immutable ON decision_logs;
            CREATE TRIGGER trg_decision_logs_immutable
            BEFORE UPDATE OR DELETE ON decision_logs
            FOR EACH ROW EXECUTE FUNCTION prevent_ledger_mutation();
            """
        )
        op.execute(
            """
            DROP TRIGGER IF EXISTS trg_credit_tx_immutable ON voice_credit_transactions;
            CREATE TRIGGER trg_credit_tx_immutable
            BEFORE UPDATE OR DELETE ON voice_credit_transactions
            FOR EACH ROW EXECUTE FUNCTION prevent_ledger_mutation();
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_credit_tx_immutable ON voice_credit_transactions")
        op.execute("DROP TRIGGER IF EXISTS trg_decision_logs_immutable ON decision_logs")
        op.execute("DROP FUNCTION IF EXISTS prevent_ledger_mutation()")
    Base.metadata.drop_all(bind=bind)
