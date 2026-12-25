from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import check_database_health, get_db

router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness check")
@router.get("/api/health", summary="Liveness check (API prefix)")
def health_check() -> dict[str, str]:
    settings = get_settings()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
    }


@router.get("/ready", summary="Readiness check including database and PostGIS status")
@router.get("/api/ready", summary="Readiness check (API prefix)")
def readiness_check(response: Response, db: Session = Depends(get_db)) -> dict[str, object]:
    db_ok, postgis_ok, err = check_database_health(db)
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "ready" if db_ok else "not_ready",
        "database": "connected" if db_ok else "disconnected",
        "postgis": postgis_ok,
        "error": None if db_ok else "Database unavailable",
    }
