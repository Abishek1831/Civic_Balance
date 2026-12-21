from __future__ import annotations

import os
import sys
import tempfile
from collections.abc import Generator
from pathlib import Path

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-with-more-than-32-characters-12345")
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
os.environ.setdefault("ALLOW_DEMO_SEED", "true")
os.environ.setdefault("DEMO_USER_PASSWORD", "TestPass!2026")

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

import app.api.plans as plans_module  # noqa: E402
import app.core.database as db_module  # noqa: E402
import app.models  # noqa: E402, F401
from app.core.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from scripts.seed import seed_database  # noqa: E402

TEST_PASSWORD = os.environ["DEMO_USER_PASSWORD"]


def _build_test_engine(tmp_path: Path):
    pg_url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if pg_url:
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


@pytest.fixture()
def test_env(tmp_path: Path) -> Generator[tuple[sessionmaker[Session], bool], None, None]:
    eng, is_pg = _build_test_engine(tmp_path)
    TestingSession = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)

    if is_pg:
        Base.metadata.drop_all(bind=eng)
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
        if is_pg:
            Base.metadata.drop_all(bind=eng)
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
