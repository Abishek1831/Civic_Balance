from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import TypeDecorator


def utcnow() -> datetime:
    return datetime.now(UTC)


def json_type() -> Any:
    """Use JSONB on PostgreSQL and portable JSON on SQLite."""
    return JSON().with_variant(JSONB(), "postgresql")


class SpatialGeoJSON(TypeDecorator[dict[str, Any] | None]):
    """Stores GeoJSON on non-PostGIS/SQLite and compatible JSONB on PostgreSQL when PostGIS column is separate."""

    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(JSONB())
        return dialect.type_descriptor(JSON())


class StringId(TypeDecorator[str]):
    impl = String(64)
    cache_ok = True
