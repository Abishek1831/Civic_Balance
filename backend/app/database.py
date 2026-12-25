"""SQLAlchemy engine and session factory for optional PostgreSQL / SQLite persistence."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from backend.app.config import DATABASE_URL
from backend.app.models import Base


def get_engine(url: str | None = None):
    target_url = url or DATABASE_URL
    connect_args = {"check_same_thread": False} if target_url.startswith("sqlite") else {}
    return create_engine(target_url, future=True, pool_pre_ping=True, connect_args=connect_args)


def get_session_factory(url: str | None = None):
    return sessionmaker(bind=get_engine(url), autoflush=False, autocommit=False, future=True)


@contextmanager
def managed_session(url: str | None = None) -> Iterator[Session]:
    """Yield a SQLAlchemy session and cleanly dispose its engine on exit."""
    engine = get_engine(url)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def init_tables(url: str | None = None) -> None:
    engine = get_engine(url)
    try:
        Base.metadata.create_all(bind=engine)
    finally:
        engine.dispose()
