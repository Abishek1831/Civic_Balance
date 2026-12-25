from __future__ import annotations

from typing import Any, Dict

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.config import CORS_ORIGINS, STORAGE_MODE
from backend.app.routers import (
    analytics,
    auth as auth_router,
    council,
    decisions,
    optimization,
    plans,
    projects,
    sms,
    wards,
)
from backend.app.store import store


app = FastAPI(
    title="CIVIC-BALANCE · WARDWISE API",
    version="1.1.0",
    description=(
        "Participatory civic budgeting API with deterministic D8 flood/water simulation, "
        "transparent 5-component scoring, Google OR-Tools CP-SAT optimization, quadratic voting, "
        "mandatory-reason decision log, and Youth Council response enforcement."
    ),
)

_allow_all_origins = not CORS_ORIGINS or "*" in CORS_ORIGINS

app.add_middleware(
    CORSMiddleware,
    allow_origins=[] if _allow_all_origins else CORS_ORIGINS,
    allow_origin_regex=".*" if _allow_all_origins else None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(KeyError)
async def key_error_handler(_: Request, exc: KeyError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"error": "not_found", "detail": str(exc)})


@app.exception_handler(ValueError)
async def value_error_handler(_: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"error": "bad_request", "detail": str(exc)})


@app.get("/health", tags=["Health"])
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "service": "civic-balance-api",
        "version": "1.1.0",
        "storage_mode": STORAGE_MODE,
        "runtime_store": "in_memory_seeded",
        "synthetic_demo_data": True,
        "counts": {
            "wards": len(store.wards),
            "plans": len(store.plans),
            "decisions": len(store.decision_log),
        },
    }


app.include_router(auth_router.router)
app.include_router(wards.router)
app.include_router(plans.router)
app.include_router(optimization.router)
app.include_router(decisions.router)
app.include_router(council.router)
app.include_router(sms.router)
app.include_router(analytics.router)
app.include_router(projects.router)
