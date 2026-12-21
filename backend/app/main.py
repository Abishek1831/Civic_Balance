from __future__ import annotations

import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded

from app.api import (
    analytics,
    auth,
    decisions,
    governance,
    health,
    optimization,
    participation,
    plans,
    voting,
    wards,
)
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, correlation_id_ctx
from app.security.rate_limit import limiter

settings = get_settings()
configure_logging("DEBUG" if settings.debug else "INFO")
logger = logging.getLogger("wardwise.http")


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Backend API for CIVIC-BALANCE (WARDWISE Community Builder — RE:IMAGINE 2026). "
            "Synthetic demo datasets and simulated estimates are clearly labeled."
        ),
        openapi_url="/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    app.state.limiter = limiter

    @app.exception_handler(RateLimitExceeded)
    async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        return JSONResponse(
            status_code=429,
            content={
                "code": "RATE_LIMITED",
                "message": "Too many requests. Please slow down and try again.",
                "details": {"limit": str(exc.detail), "requestId": correlation_id_ctx.get() or None},
            },
        )

    register_exception_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Idempotency-Key"],
        expose_headers=["X-Request-ID", "X-Total-Count", "X-Page", "X-Page-Size", "X-Total-Pages"],
    )

    @app.middleware("http")
    async def correlation_and_logging_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        token = correlation_id_ctx.set(req_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            logger.info(
                "HTTP request handled",
                extra={
                    "extra_fields": {
                        "method": request.method,
                        "path": request.url.path,
                        "statusCode": response.status_code,
                        "durationMs": elapsed_ms,
                    }
                },
            )
            return response
        finally:
            correlation_id_ctx.reset(token)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(wards.router)
    app.include_router(plans.router)
    app.include_router(voting.router)
    app.include_router(optimization.router)
    app.include_router(decisions.router)
    app.include_router(governance.router)
    app.include_router(participation.router)
    app.include_router(analytics.router)

    return app


app = create_app()
