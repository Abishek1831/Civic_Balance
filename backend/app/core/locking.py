from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.orm import Session

# SQLite ignores SELECT ... FOR UPDATE; this process-local lock serializes critical
# sections only on SQLite (local unit tests). PostgreSQL uses real DB row locks.
_SQLITE_WRITE_LOCK = threading.RLock()


@contextmanager
def dialect_write_guard(db: Session) -> Iterator[None]:
    dialect = db.bind.dialect.name if db.bind is not None else ""
    if dialect == "sqlite":
        with _SQLITE_WRITE_LOCK:
            yield
    else:
        yield
