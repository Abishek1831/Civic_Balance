"""Enable RLS and revoke Supabase Data API grants from anon/authenticated roles.

Revision ID: 0002_enable_rls_lockdown
Revises: 0001_initial_schema
Create Date: 2026-12-21

FastAPI enforces all authentication, RBAC, ownership, and voting rules server-side.
On Supabase (where roles `anon` and `authenticated` exist), enabling RLS with no
permissive policies and revoking Data API privileges blocks direct PostgREST access
bypassing FastAPI. On plain PostgreSQL/CI/SQLite without those roles, this migration
is a safe no-op for Supabase role grants while still enabling schema safety.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_enable_rls_lockdown"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    # 1. Enable default-deny Row Level Security on every table in public schema
    tables = [
        row[0]
        for row in bind.execute(
            sa.text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename")
        )
    ]
    for tbl in tables:
        safe_tbl = tbl.replace('"', '""')
        op.execute(f'ALTER TABLE public."{safe_tbl}" ENABLE ROW LEVEL SECURITY')

    # 2. If Supabase Data API roles exist, revoke all direct access (current + future objects)
    supabase_roles = [
        row[0]
        for row in bind.execute(
            sa.text("SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated') ORDER BY rolname")
        )
    ]
    if not supabase_roles:
        return

    roles_sql = ", ".join(supabase_roles)
    op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {roles_sql}")
    op.execute(f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {roles_sql}")
    op.execute(f"REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM {roles_sql}")
    op.execute(f"REVOKE CREATE ON SCHEMA public FROM {roles_sql}")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM {roles_sql}")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM {roles_sql}")
    op.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM {roles_sql}")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    tables = [
        row[0]
        for row in bind.execute(
            sa.text("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename")
        )
    ]
    for tbl in tables:
        safe_tbl = tbl.replace('"', '""')
        op.execute(f'ALTER TABLE public."{safe_tbl}" DISABLE ROW LEVEL SECURITY')
