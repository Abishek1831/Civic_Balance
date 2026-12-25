from __future__ import annotations

import os
import sys
import tempfile
from collections.abc import Generator
from pathlib import Path
from urllib.parse import urlparse

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-with-more-than-32-characters-12345")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
os.environ.setdefault("ALLOW_DEMO_SEED", "true")
os.environ.setdefault("DEMO_USER_PASSWORD", "TestPass!2026")

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event, text  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

import app.api.plans as plans_module  # noqa: E402
import app.core.database as db_module  # noqa: E402
import app.models  # noqa: E402, F401
from app.core.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from scripts.seed import seed_database  # noqa: E402

TEST_PASSWORD = os.environ["DEMO_USER_PASSWORD"]


_SAFE_TEST_DB_HOSTS = {"localhost", "127.0.0.1", "::1", "db", "postgres"}


def _assert_safe_test_database_url(url: str) -> None:
    """Prevent destructive test fixtures (TRUNCATE / downgrade) from ever touching Supabase or remote DBs."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if "supabase.com" in host or "supabase.co" in host or (host and host not in _SAFE_TEST_DB_HOSTS):
        raise RuntimeError(
            f"REFUSED: TEST_DATABASE_URL points to non-local host '{host}'. "
            "Destructive pytest fixtures must only run against local/ephemeral test databases."
        )


def _build_test_engine(tmp_path: Path):
    pg_url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if pg_url:
        _assert_safe_test_database_url(pg_url)
        eng = create_engine(pg_url, pool_pre_ping=True, pool_size=10, max_overflow=10)
        return eng, True

    db_file = tmp_path / "test_wardwise.db"
    eng = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 15},
    )

    @event.listens_for(eng, "connect")
    def _pragmas(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA busy_timeout=15000")
        cur.close()

    return eng, False


_PG_MIGRATED = False


def _ensure_pg_migrated(pg_url: str) -> None:
    global _PG_MIGRATED
    if _PG_MIGRATED:
        return
    old_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = pg_url
    try:
        from app.core.config import get_settings

        get_settings.cache_clear()
        cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_ROOT / "migrations"))
        cfg.set_main_option("sqlalchemy.url", pg_url)
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
        _PG_MIGRATED = True
    finally:
        if old_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = old_url
        from app.core.config import get_settings

        get_settings.cache_clear()


@pytest.fixture()
def test_env(tmp_path: Path) -> Generator[tuple[sessionmaker[Session], bool], None, None]:
    eng, is_pg = _build_test_engine(tmp_path)
    TestingSession = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)

    if is_pg:
        _ensure_pg_migrated(os.environ["TEST_DATABASE_URL"].strip())
        table_names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
        with eng.begin() as conn:
            conn.execute(text(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE"))
    else:
        Base.metadata.create_all(bind=eng)

    with TestingSession() as s:
        seed_database(s, allow_demo_users=True, demo_password=TEST_PASSWORD)

    old_session_local = db_module.SessionLocal
    old_plans_session_local = plans_module.SessionLocal
    db_module.SessionLocal = TestingSession
    plans_module.SessionLocal = TestingSession

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestingSession, is_pg
    finally:
        app.dependency_overrides.pop(get_db, None)
        db_module.SessionLocal = old_session_local
        plans_module.SessionLocal = old_plans_session_local
        eng.dispose()


@pytest.fixture()
def client(test_env) -> Generator[TestClient, None, None]:
    with TestClient(app) as c:
        yield c


def login_as(client: TestClient, email: str, password: str = TEST_PASSWORD) -> dict[str, str]:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["accessToken"]
    return {"Authorization": f"Bearer {token}"}


def login_session(client: TestClient, email: str, password: str = TEST_PASSWORD) -> dict:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()


@pytest.fixture(scope="session", autouse=True)
def _cleanup_tmp():
    _ = tempfile.gettempdir()
    yield
