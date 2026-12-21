import math
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.data_loader import load_parameters_config, load_rubric_config
from app.core.database import SessionLocal, get_db
from app.core.errors import AppError
from app.integrations.registry import get_adapters
from app.models.auth import User
from app.models.planning import Plan, PlanPlacement, PlanVersion, Score, Simulation, Ward
from app.schemas.plans import (
    ForkPlanRequest,
    LeaderboardEntry,
    LeaderboardSortKey,
    PlanInput,
    PlanPatchRequest,
    PlanRecord,
    PlanVersionRecord,
    ScoreCard,
    SimIndicators,
    SimResult,
    SimulateRequest,
    ValidationResult,
)
from app.security.deps import get_current_user, get_optional_user
from app.security.rate_limit import limiter
from app.services.notifications import notify_user
from app.services.plan_utils import (
    compute_canonical_plan_hash,
    compute_server_cost_and_days,
    compute_simulation_cache_key,
    load_catalogue_map,
    plan_to_record_dict,
    ward_to_dict,
)

router = APIRouter(prefix="/api", tags=["plans-simulation-leaderboard"])

NON_EDITABLE_STATUSES = {
    "submitted",
    "under_review",
    "verified",
    "selected",
    "approved",
    "in_progress",
    "completed",
    "rejected",
}


def _get_ward_or_404(db: Session, ward_id: str) -> Ward:
    ward = db.scalar(select(Ward).where(Ward.id == ward_id))
    if ward is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "WARD_NOT_FOUND", f"Ward '{ward_id}' was not found.")
    return ward


def _get_plan_with_placements_or_404(db: Session, plan_id: str) -> Plan:
    plan = db.scalar(select(Plan).options(selectinload(Plan.placements)).where(Plan.id == plan_id))
    if plan is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PLAN_NOT_FOUND", f"Plan '{plan_id}' was not found.")
    return plan


def _assert_can_view_plan(plan: Plan, user: User | None) -> None:
    if plan.visibility == "public" and plan.status != "draft":
        return
    if user is None:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHORIZED", "Authentication required to view this plan.")
    if plan.owner_id == user.id or user.role_name in ("municipal", "analyst", "youth_council"):
        return
    raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "You do not have access to this private plan.")


def _assert_can_edit_plan(plan: Plan, user: User) -> None:
    if plan.owner_id != user.id:
        raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Only the plan owner can modify this plan.")
    if plan.status in NON_EDITABLE_STATUSES:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "PLAN_IMMUTABLE",
            f"Plans in status '{plan.status}' cannot be modified. Create a fork or new plan instead.",
        )


def _validate_placements_payload(
    db: Session,
    ward: Ward,
    budget_pool: str,
    placements: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, dict[str, Any]], dict[str, Any]]:
    catalogue = load_catalogue_map(db)
    adapters = get_adapters()
    grid = adapters.gis.build_ward_grid(
        ward_id=ward.id,
        center_lat=float(ward.center_lat),
        center_lng=float(ward.center_lng),
        is_synthetic=bool(ward.is_synthetic),
    )
    limit = int(ward.csr_pool_inr) if budget_pool == "csr" else int(ward.municipal_budget_inr)
    val = adapters.gis.validate_plan(grid, catalogue, budget_pool, limit, placements)
    return val, catalogue, grid


def _replace_placements(
    db: Session, plan: Plan, placements: list[dict[str, Any]], catalogue: dict[str, dict[str, Any]]
) -> None:
    plan.placements.clear()
    db.flush()
    seen_tiles: set[tuple[int, int]] = set()
    for p in placements:
        iid = p["intervention_id"]
        if iid not in catalogue:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "UNKNOWN_INTERVENTION",
                f"Unknown intervention '{iid}'.",
            )
        tile = (int(p["x"]), int(p["y"]))
        if tile in seen_tiles:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "DUPLICATE_TILE_PLACEMENT",
                f"Duplicate placement on tile ({tile[0]}, {tile[1]}).",
            )
        seen_tiles.add(tile)
        plan.placements.append(
            PlanPlacement(
                id=f"plc-{uuid.uuid4().hex[:16]}",
                plan_id=plan.id,
                ward_id=plan.ward_id,
                intervention_id=iid,
                x=tile[0],
                y=tile[1],
            )
        )


def _create_version_snapshot(
    db: Session,
    plan: Plan,
    placements: list[dict[str, Any]],
    created_by: str,
    is_submitted: bool = False,
) -> PlanVersion:
    ver = PlanVersion(
        id=f"pver-{uuid.uuid4().hex[:16]}",
        plan_id=plan.id,
        version_number=int(plan.current_version),
        title=plan.title,
        budget_pool=plan.budget_pool,
        placements_snapshot=placements,
        canonical_hash=plan.canonical_hash,
        total_cost_inr=int(plan.total_cost_inr),
        estimated_days=int(plan.estimated_days),
        is_submitted=is_submitted,
        is_immutable=is_submitted,
        created_by=created_by,
    )
    db.add(ver)
    return ver


def _resolve_event(event_id: str, params: dict[str, Any]) -> dict[str, Any]:
    events: dict[str, Any] = params.get("design_events", {})
    if event_id not in events:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "UNKNOWN_EVENT",
            f"Design event '{event_id}' is not defined.",
            {"availableEvents": sorted(events.keys())},
        )
    ev = dict(events[event_id])
    ev["id"] = event_id
    return ev


def _run_simulation_job(sim_id: str, plan_id: str, event_id: str, owner_id: str) -> None:
    db = SessionLocal()
    try:
        sim_row = db.scalar(select(Simulation).where(Simulation.id == sim_id))
        if sim_row is None:
            return
        sim_row.status = "running"
        db.commit()

        plan = db.scalar(select(Plan).options(selectinload(Plan.placements)).where(Plan.id == plan_id))
        if plan is None:
            sim_row.status = "failed"
            sim_row.error_message = "Plan not found."
            db.commit()
            return
        ward = db.scalar(select(Ward).where(Ward.id == plan.ward_id))
        if ward is None:
            sim_row.status = "failed"
            sim_row.error_message = "Ward not found."
            db.commit()
            return

        catalogue = load_catalogue_map(db)
        params = load_parameters_config()
        ev = _resolve_event(event_id, params)
        adapters = get_adapters()
        grid = adapters.gis.build_ward_grid(
            ward.id, float(ward.center_lat), float(ward.center_lng), bool(ward.is_synthetic)
        )
        plan_dict = plan_to_record_dict(plan)
        result = adapters.simulation.simulate(grid, plan_dict, ev, catalogue, params, ward_to_dict(ward))

        sim_row.status = "completed"
        sim_row.indicators = result["indicators"]
        sim_row.water_depth_frames = result["water_depth_frames"]
        sim_row.error_message = None

        notify_user(
            db,
            user_id=owner_id,
            notif_type="simulation_completed",
            title="Storm Test Completed",
            message=f"Simulation for '{plan.title}' completed (simulated estimate).",
            entity_type="plan",
            entity_id=plan.id,
        )
        db.commit()
    except Exception:
        db.rollback()
        sim_row = db.scalar(select(Simulation).where(Simulation.id == sim_id))
        if sim_row is not None:
            sim_row.status = "failed"
            sim_row.error_message = "Simulation engine failed to complete."
            db.commit()
    finally:
        db.close()


# ---- Plan CRUD & Validation ----


@router.post("/plans/validate", response_model=ValidationResult)
def validate_plan_draft(payload: PlanInput, db: Session = Depends(get_db)) -> ValidationResult:
    ward = _get_ward_or_404(db, payload.ward_id)
    placements = [p.model_dump() for p in payload.placements]
    val, _, _ = _validate_placements_payload(db, ward, payload.budget_pool, placements)
    return ValidationResult.model_validate(val)


@router.post("/plans", response_model=PlanRecord, status_code=status.HTTP_201_CREATED)
def create_plan(
    payload: PlanInput,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PlanRecord:
    ward = _get_ward_or_404(db, payload.ward_id)
    placements = [p.model_dump() for p in payload.placements]
    val, catalogue, _ = _validate_placements_payload(db, ward, payload.budget_pool, placements)

    total_cost, est_days = compute_server_cost_and_days(placements, catalogue)
    plan_hash = compute_canonical_plan_hash(ward.id, payload.budget_pool, placements)

    plan = Plan(
        id=f"plan-{uuid.uuid4().hex[:14]}",
        ward_id=ward.id,
        owner_id=current_user.id,
        author_name=current_user.name,
        title=payload.title.strip(),
        description=payload.description.strip(),
        budget_pool=payload.budget_pool,
        visibility=payload.visibility,
        status="draft",
        total_cost_inr=total_cost,
        estimated_days=est_days,
        current_version=1,
        canonical_hash=plan_hash,
        is_valid=bool(val["valid"]),
        is_synthetic=False,
    )
    db.add(plan)
    db.flush()
    _replace_placements(db, plan, placements, catalogue)
    _create_version_snapshot(db, plan, placements, current_user.id, is_submitted=False)
    db.commit()
    plan = _get_plan_with_placements_or_404(db, plan.id)
    return PlanRecord.model_validate(plan_to_record_dict(plan))


@router.get("/plans", response_model=list[PlanRecord])
def list_plans(
    response: Response,
    ward_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    mine_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> list[PlanRecord]:
    stmt = select(Plan).options(selectinload(Plan.placements)).order_by(Plan.updated_at.desc())
    if ward_id:
        stmt = stmt.where(Plan.ward_id == ward_id)
    if status_filter:
        stmt = stmt.where(Plan.status == status_filter)
    if mine_only:
        if current_user is None:
            raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHORIZED", "Authentication required.")
        stmt = stmt.where(Plan.owner_id == current_user.id)
    elif current_user is None:
        stmt = stmt.where(Plan.visibility == "public", Plan.status != "draft")
    elif current_user.role_name not in ("municipal", "analyst", "youth_council"):
        stmt = stmt.where(
            ((Plan.visibility == "public") & (Plan.status != "draft")) | (Plan.owner_id == current_user.id)
        )

    all_plans = db.scalars(stmt).all()
    total = len(all_plans)
    total_pages = max(1, math.ceil(total / page_size))
    offset = (page - 1) * page_size
    page_items = all_plans[offset : offset + page_size]

    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Page"] = str(page)
    response.headers["X-Page-Size"] = str(page_size)
    response.headers["X-Total-Pages"] = str(total_pages)
    return [PlanRecord.model_validate(plan_to_record_dict(p)) for p in page_items]


@router.get("/plans/{plan_id}", response_model=PlanRecord)
def get_plan(
    plan_id: str,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> PlanRecord:
    plan = _get_plan_with_placements_or_404(db, plan_id)
    _assert_can_view_plan(plan, current_user)
    return PlanRecord.model_validate(plan_to_record_dict(plan))


def _update_plan_impl(
    plan_id: str,
    *,
    title: str | None,
    description: str | None,
    budget_pool: str | None,
    visibility: str | None,
    placements: list[dict[str, Any]] | None,
    current_user: User,
    db: Session,
) -> PlanRecord:
    plan = _get_plan_with_placements_or_404(db, plan_id)
    _assert_can_edit_plan(plan, current_user)
    ward = _get_ward_or_404(db, plan.ward_id)

    if title is not None:
        plan.title = title.strip()
    if description is not None:
        plan.description = description.strip()
    if budget_pool is not None:
        plan.budget_pool = budget_pool
    if visibility is not None:
        plan.visibility = visibility

    eff_placements = (
        placements
        if placements is not None
        else [{"intervention_id": p.intervention_id, "x": int(p.x), "y": int(p.y)} for p in plan.placements]
    )
    val, catalogue, _ = _validate_placements_payload(db, ward, plan.budget_pool, eff_placements)
    if placements is not None:
        _replace_placements(db, plan, eff_placements, catalogue)

    total_cost, est_days = compute_server_cost_and_days(eff_placements, catalogue)
    plan.total_cost_inr = total_cost
    plan.estimated_days = est_days
    plan.canonical_hash = compute_canonical_plan_hash(plan.ward_id, plan.budget_pool, eff_placements)
    plan.is_valid = bool(val["valid"])
    plan.current_version = int(plan.current_version) + 1
    _create_version_snapshot(db, plan, eff_placements, current_user.id, is_submitted=False)
    db.commit()
    plan = _get_plan_with_placements_or_404(db, plan.id)
    return PlanRecord.model_validate(plan_to_record_dict(plan))


@router.put("/plans/{plan_id}", response_model=PlanRecord)
def replace_plan(
    plan_id: str,
    payload: PlanInput,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PlanRecord:
    return _update_plan_impl(
        plan_id,
        title=payload.title,
        description=payload.description,
        budget_pool=payload.budget_pool,
        visibility=payload.visibility,
        placements=[p.model_dump() for p in payload.placements],
        current_user=current_user,
        db=db,
    )


@router.patch("/plans/{plan_id}", response_model=PlanRecord)
def patch_plan(
    plan_id: str,
    payload: PlanPatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PlanRecord:
    return _update_plan_impl(
        plan_id,
        title=payload.title,
        description=payload.description,
        budget_pool=payload.budget_pool,
        visibility=payload.visibility,
        placements=[p.model_dump() for p in payload.placements] if payload.placements is not None else None,
        current_user=current_user,
        db=db,
    )


@router.post("/plans/{plan_id}/version", response_model=PlanVersionRecord, status_code=status.HTTP_201_CREATED)
def create_plan_version(
    plan_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PlanVersionRecord:
    plan = _get_plan_with_placements_or_404(db, plan_id)
    if plan.owner_id != current_user.id:
        raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Only the plan owner can snapshot a new version.")

    placements = [{"intervention_id": p.intervention_id, "x": int(p.x), "y": int(p.y)} for p in plan.placements]
    plan.current_version = int(plan.current_version) + 1
    ver = _create_version_snapshot(db, plan, placements, current_user.id, is_submitted=(plan.status != "draft"))
    db.commit()
    db.refresh(ver)
    return PlanVersionRecord(
        id=ver.id,
        plan_id=ver.plan_id,
        version_number=ver.version_number,
        title=ver.title,
        budget_pool=ver.budget_pool,  # type: ignore[arg-type]
        placements=ver.placements_snapshot,  # type: ignore[arg-type]
        canonical_hash=ver.canonical_hash,
        total_cost_inr=int(ver.total_cost_inr),
        estimated_days=int(ver.estimated_days),
        is_submitted=ver.is_submitted,
        is_immutable=ver.is_immutable,
        created_by=ver.created_by,
        created_at=ver.created_at,
    )


@router.get("/plans/{plan_id}/versions", response_model=list[PlanVersionRecord])
def list_plan_versions(
    plan_id: str,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> list[PlanVersionRecord]:
    plan = _get_plan_with_placements_or_404(db, plan_id)
    _assert_can_view_plan(plan, current_user)
    versions = db.scalars(
        select(PlanVersion).where(PlanVersion.plan_id == plan.id).order_by(PlanVersion.version_number.desc())
    ).all()
    return [
        PlanVersionRecord(
            id=v.id,
            plan_id=v.plan_id,
            version_number=v.version_number,
            title=v.title,
            budget_pool=v.budget_pool,  # type: ignore[arg-type]
            placements=v.placements_snapshot,  # type: ignore[arg-type]
            canonical_hash=v.canonical_hash,
            total_cost_inr=int(v.total_cost_inr),
            estimated_days=int(v.estimated_days),
            is_submitted=v.is_submitted,
            is_immutable=v.is_immutable,
            created_by=v.created_by,
            created_at=v.created_at,
        )
        for v in versions
    ]


@router.post("/plans/{plan_id}/fork", response_model=PlanRecord, status_code=status.HTTP_201_CREATED)
def fork_plan(
    plan_id: str,
    payload: ForkPlanRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PlanRecord:
    source = _get_plan_with_placements_or_404(db, plan_id)
    if source.visibility != "public" and source.owner_id != current_user.id:
        raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Only public plans or your own plans can be forked.")

    ward = _get_ward_or_404(db, source.ward_id)
    placements = [{"intervention_id": p.intervention_id, "x": int(p.x), "y": int(p.y)} for p in source.placements]
    val, catalogue, _ = _validate_placements_payload(db, ward, source.budget_pool, placements)
    total_cost, est_days = compute_server_cost_and_days(placements, catalogue)

    title = payload.title.strip() if (payload and payload.title) else f"Fork of {source.title}"
    visibility = payload.visibility if payload else "public"

    forked = Plan(
        id=f"plan-{uuid.uuid4().hex[:14]}",
        ward_id=source.ward_id,
        owner_id=current_user.id,
        author_name=current_user.name,
        title=title[:180],
        description=source.description,
        budget_pool=source.budget_pool,
        visibility=visibility,
        status="draft",
        total_cost_inr=total_cost,
        estimated_days=est_days,
        current_version=1,
        canonical_hash=compute_canonical_plan_hash(source.ward_id, source.budget_pool, placements),
        forked_from_plan_id=source.id,
        is_valid=bool(val["valid"]),
        is_synthetic=False,
    )
    db.add(forked)
    db.flush()
    _replace_placements(db, forked, placements, catalogue)
    _create_version_snapshot(db, forked, placements, current_user.id, is_submitted=False)
    db.commit()
    forked = _get_plan_with_placements_or_404(db, forked.id)
    return PlanRecord.model_validate(plan_to_record_dict(forked))


@router.post("/plans/{plan_id}/validate", response_model=ValidationResult)
def validate_saved_plan(
    plan_id: str,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> ValidationResult:
    plan = _get_plan_with_placements_or_404(db, plan_id)
    _assert_can_view_plan(plan, current_user)
    ward = _get_ward_or_404(db, plan.ward_id)
    placements = [{"intervention_id": p.intervention_id, "x": int(p.x), "y": int(p.y)} for p in plan.placements]
    val, _, _ = _validate_placements_payload(db, ward, plan.budget_pool, placements)
    return ValidationResult.model_validate(val)


@router.post("/plans/{plan_id}/submit", response_model=PlanRecord)
def submit_plan(
    plan_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PlanRecord:
    plan = _get_plan_with_placements_or_404(db, plan_id)
    _assert_can_edit_plan(plan, current_user)

    ward = _get_ward_or_404(db, plan.ward_id)
    placements = [{"intervention_id": p.intervention_id, "x": int(p.x), "y": int(p.y)} for p in plan.placements]
    val, catalogue, _ = _validate_placements_payload(db, ward, plan.budget_pool, placements)
    if not val["valid"]:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "PLAN_GATE_FAILED",
            val["gate_failures"][0] if val["gate_failures"] else "Plan failed hard gates.",
            {"gateFailures": val["gate_failures"], "missingDependencies": val["missing_dependencies"]},
        )

    total_cost, est_days = compute_server_cost_and_days(placements, catalogue)
    plan.total_cost_inr = total_cost
    plan.estimated_days = est_days
    plan.canonical_hash = compute_canonical_plan_hash(plan.ward_id, plan.budget_pool, placements)
    plan.is_valid = True
    plan.status = "submitted"
    plan.submitted_at = datetime.now(UTC)
    plan.current_version = int(plan.current_version) + 1
    _create_version_snapshot(db, plan, placements, current_user.id, is_submitted=True)

    notify_user(
        db,
        user_id=current_user.id,
        notif_type="plan_submitted",
        title="Plan Submitted",
        message=f"'{plan.title}' passed hard gates and has been submitted for review.",
        entity_type="plan",
        entity_id=plan.id,
    )
    db.commit()
    plan = _get_plan_with_placements_or_404(db, plan.id)
    return PlanRecord.model_validate(plan_to_record_dict(plan))


# ---- Simulation & Scoring ----


def _simulate_draft_preview(
    plan_id: str,
    payload: SimulateRequest,
    db: Session,
) -> SimResult:
    if not payload.ward_id or payload.placements is None:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "DRAFT_PREVIEW_INCOMPLETE",
            "Draft simulation preview requires wardId and placements.",
        )
    ward = _get_ward_or_404(db, payload.ward_id)
    placements = [p.model_dump() for p in payload.placements]
    budget_pool = payload.budget_pool or "municipal"
    settings = get_settings()
    params = load_parameters_config()
    ev = _resolve_event(payload.event_id or settings.default_design_event_id, params)
    adapters = get_adapters()
    grid = adapters.gis.build_ward_grid(
        ward.id, float(ward.center_lat), float(ward.center_lng), bool(ward.is_synthetic)
    )
    catalogue = load_catalogue_map(db)
    plan_hash = compute_canonical_plan_hash(ward.id, budget_pool, placements)
    plan_dict = {
        "id": plan_id,
        "ward_id": ward.id,
        "budget_pool": budget_pool,
        "placements": placements,
    }
    result = adapters.simulation.simulate(grid, plan_dict, ev, catalogue, params, ward_to_dict(ward))
    return SimResult(
        simulation_id=None,
        plan_id=plan_id,
        event_id=ev["id"],
        status="completed",
        cached=False,
        plan_hash=plan_hash,
        model_version=result["model_version"],
        param_version=result["param_version"],
        grid_version=result["grid_version"],
        event_version=result["event_version"],
        adapter_status=result["adapter_status"],
        is_simulated_estimate=True,
        indicators=SimIndicators.model_validate(result["indicators"]),
        water_depth_frames=result["water_depth_frames"],
    )


def _score_draft_preview(
    plan_id: str,
    payload: SimulateRequest,
    db: Session,
) -> ScoreCard:
    if not payload.ward_id or payload.placements is None:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "DRAFT_PREVIEW_INCOMPLETE",
            "Draft score preview requires wardId and placements.",
        )
    ward = _get_ward_or_404(db, payload.ward_id)
    placements = [p.model_dump() for p in payload.placements]
    budget_pool = payload.budget_pool or "municipal"
    val, catalogue, grid = _validate_placements_payload(db, ward, budget_pool, placements)
    settings = get_settings()
    params = load_parameters_config()
    rubric = load_rubric_config()
    ev = _resolve_event(payload.event_id or settings.default_design_event_id, params)
    adapters = get_adapters()
    plan_dict = {
        "id": plan_id,
        "ward_id": ward.id,
        "budget_pool": budget_pool,
        "placements": placements,
    }
    sim_out = adapters.simulation.simulate(grid, plan_dict, ev, catalogue, params, ward_to_dict(ward))
    card_dict = adapters.scoring.score(
        plan=plan_dict,
        sim={"indicators": sim_out["indicators"]},
        ward=ward_to_dict(ward),
        validation=val,
        rubric=rubric,
        catalogue_by_id=catalogue,
        support_votes=0,
    )
    return ScoreCard(score_id=None, **card_dict)


@router.post("/plans/{plan_id}/simulate", response_model=SimResult)
@limiter.limit(lambda: get_settings().rate_limit_expensive)
def simulate_plan(
    request: Request,
    plan_id: str,
    background_tasks: BackgroundTasks,
    payload: SimulateRequest | None = None,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> SimResult:
    if plan_id.startswith("draft-") and payload is not None and payload.ward_id and payload.placements is not None:
        return _simulate_draft_preview(plan_id, payload, db)

    plan = _get_plan_with_placements_or_404(db, plan_id)
    _assert_can_view_plan(plan, current_user)
    ward = _get_ward_or_404(db, plan.ward_id)

    settings = get_settings()
    params = load_parameters_config()
    event_id = payload.event_id if payload else settings.default_design_event_id
    ev = _resolve_event(event_id, params)
    adapters = get_adapters()
    grid = adapters.gis.build_ward_grid(
        ward.id, float(ward.center_lat), float(ward.center_lng), bool(ward.is_synthetic)
    )
    placements = [{"intervention_id": p.intervention_id, "x": int(p.x), "y": int(p.y)} for p in plan.placements]
    plan_hash = compute_canonical_plan_hash(plan.ward_id, plan.budget_pool, placements)
    cache_key = compute_simulation_cache_key(
        plan_hash=plan_hash,
        model_version=adapters.simulation.model_version,
        param_version=str(params.get("version", "0.1.0-bootstrap")),
        grid_version=str(grid.get("grid_version", ward.grid_version)),
        event_id=event_id,
        event_version=str(ev.get("version", "1.0")),
    )

    cached = db.scalar(select(Simulation).where(Simulation.cache_key == cache_key))
    if cached is not None and cached.status == "completed":
        return SimResult(
            simulation_id=cached.id,
            plan_id=plan.id,
            event_id=cached.event_id,
            status="completed",
            cached=True,
            plan_hash=cached.plan_hash,
            model_version=cached.model_version,
            param_version=cached.param_version,
            grid_version=cached.grid_version,
            event_version=cached.event_version,
            adapter_status=cached.adapter_status,
            is_simulated_estimate=True,
            indicators=SimIndicators.model_validate(cached.indicators),
            water_depth_frames=cached.water_depth_frames,
        )

    if payload and payload.run_async:
        if cached is not None and cached.status in ("queued", "running"):
            return SimResult(
                simulation_id=cached.id,
                plan_id=plan.id,
                event_id=cached.event_id,
                status=cached.status,  # type: ignore[arg-type]
                cached=True,
                plan_hash=cached.plan_hash,
                model_version=cached.model_version,
                param_version=cached.param_version,
                grid_version=cached.grid_version,
                event_version=cached.event_version,
                adapter_status=cached.adapter_status,
                is_simulated_estimate=True,
                indicators=SimIndicators(
                    households_flooded_before=0,
                    households_flooded_after=0,
                    water_shortage_days_before=0,
                    water_shortage_days_after=0,
                    waste_coverage_percent_before=0,
                    waste_coverage_percent_after=0,
                    canopy_percent_before=0,
                    canopy_percent_after=0,
                    road_lit_percent_before=0,
                    road_lit_percent_after=0,
                ),
                water_depth_frames=[],
            )
        sim_row = Simulation(
            id=f"sim-{uuid.uuid4().hex[:14]}",
            plan_id=plan.id,
            plan_hash=plan_hash,
            event_id=event_id,
            cache_key=cache_key,
            model_version=adapters.simulation.model_version,
            param_version=str(params.get("version", "0.1.0-bootstrap")),
            grid_version=str(grid.get("grid_version", ward.grid_version)),
            event_version=str(ev.get("version", "1.0")),
            adapter_status=adapters.simulation.adapter_status,
            status="queued",
            is_simulated_estimate=True,
            indicators={},
            water_depth_frames=[],
        )
        db.add(sim_row)
        db.commit()
        background_tasks.add_task(_run_simulation_job, sim_row.id, plan.id, event_id, plan.owner_id)
        return SimResult(
            simulation_id=sim_row.id,
            plan_id=plan.id,
            event_id=event_id,
            status="queued",
            cached=False,
            plan_hash=plan_hash,
            model_version=sim_row.model_version,
            param_version=sim_row.param_version,
            grid_version=sim_row.grid_version,
            event_version=sim_row.event_version,
            adapter_status=sim_row.adapter_status,
            is_simulated_estimate=True,
            indicators=SimIndicators(
                households_flooded_before=0,
                households_flooded_after=0,
                water_shortage_days_before=0,
                water_shortage_days_after=0,
                waste_coverage_percent_before=0,
                waste_coverage_percent_after=0,
                canopy_percent_before=0,
                canopy_percent_after=0,
                road_lit_percent_before=0,
                road_lit_percent_after=0,
            ),
            water_depth_frames=[],
        )

    catalogue = load_catalogue_map(db)
    plan_dict = plan_to_record_dict(plan)
    result = adapters.simulation.simulate(grid, plan_dict, ev, catalogue, params, ward_to_dict(ward))

    sim_row = Simulation(
        id=f"sim-{uuid.uuid4().hex[:14]}",
        plan_id=plan.id,
        plan_hash=plan_hash,
        event_id=event_id,
        cache_key=cache_key,
        model_version=result["model_version"],
        param_version=result["param_version"],
        grid_version=result["grid_version"],
        event_version=result["event_version"],
        adapter_status=result["adapter_status"],
        status="completed",
        is_simulated_estimate=True,
        indicators=result["indicators"],
        water_depth_frames=result["water_depth_frames"],
    )
    db.add(sim_row)
    notify_user(
        db,
        user_id=plan.owner_id,
        notif_type="simulation_completed",
        title="Storm Test Completed",
        message=f"Simulation for '{plan.title}' completed (simulated estimate).",
        entity_type="plan",
        entity_id=plan.id,
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(Simulation).where(Simulation.cache_key == cache_key))
        if existing is not None and existing.status == "completed":
            return SimResult(
                simulation_id=existing.id,
                plan_id=plan.id,
                event_id=existing.event_id,
                status="completed",
                cached=True,
                plan_hash=existing.plan_hash,
                model_version=existing.model_version,
                param_version=existing.param_version,
                grid_version=existing.grid_version,
                event_version=existing.event_version,
                adapter_status=existing.adapter_status,
                is_simulated_estimate=True,
                indicators=SimIndicators.model_validate(existing.indicators),
                water_depth_frames=existing.water_depth_frames,
            )
        raise
    return SimResult(
        simulation_id=sim_row.id,
        plan_id=plan.id,
        event_id=event_id,
        status="completed",
        cached=False,
        plan_hash=plan_hash,
        model_version=sim_row.model_version,
        param_version=sim_row.param_version,
        grid_version=sim_row.grid_version,
        event_version=sim_row.event_version,
        adapter_status=sim_row.adapter_status,
        is_simulated_estimate=True,
        indicators=SimIndicators.model_validate(sim_row.indicators),
        water_depth_frames=sim_row.water_depth_frames,
    )


@router.get("/plans/{plan_id}/simulations/{simulation_id}", response_model=SimResult)
def get_simulation_status(
    plan_id: str,
    simulation_id: str,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> SimResult:
    plan = _get_plan_with_placements_or_404(db, plan_id)
    _assert_can_view_plan(plan, current_user)
    sim = db.scalar(select(Simulation).where(Simulation.id == simulation_id, Simulation.plan_id == plan.id))
    if sim is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "SIMULATION_NOT_FOUND", "Simulation record not found.")
    ind = sim.indicators or {
        "households_flooded_before": 0,
        "households_flooded_after": 0,
        "water_shortage_days_before": 0,
        "water_shortage_days_after": 0,
        "waste_coverage_percent_before": 0,
        "waste_coverage_percent_after": 0,
        "canopy_percent_before": 0,
        "canopy_percent_after": 0,
        "road_lit_percent_before": 0,
        "road_lit_percent_after": 0,
    }
    return SimResult(
        simulation_id=sim.id,
        plan_id=sim.plan_id,
        event_id=sim.event_id,
        status=sim.status,  # type: ignore[arg-type]
        cached=True,
        plan_hash=sim.plan_hash,
        model_version=sim.model_version,
        param_version=sim.param_version,
        grid_version=sim.grid_version,
        event_version=sim.event_version,
        adapter_status=sim.adapter_status,
        is_simulated_estimate=True,
        error_message=sim.error_message,
        indicators=SimIndicators.model_validate(ind),
        water_depth_frames=sim.water_depth_frames or [],
    )


@router.post("/plans/{plan_id}/score", response_model=ScoreCard)
@limiter.limit(lambda: get_settings().rate_limit_expensive)
def score_plan(
    request: Request,
    plan_id: str,
    payload: SimulateRequest | None = None,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> ScoreCard:
    if plan_id.startswith("draft-") and payload is not None and payload.ward_id and payload.placements is not None:
        return _score_draft_preview(plan_id, payload, db)

    plan = _get_plan_with_placements_or_404(db, plan_id)
    _assert_can_view_plan(plan, current_user)
    ward = _get_ward_or_404(db, plan.ward_id)

    placements = [{"intervention_id": p.intervention_id, "x": int(p.x), "y": int(p.y)} for p in plan.placements]
    val, catalogue, grid = _validate_placements_payload(db, ward, plan.budget_pool, placements)
    plan_hash = compute_canonical_plan_hash(plan.ward_id, plan.budget_pool, placements)

    settings = get_settings()
    params = load_parameters_config()
    rubric = load_rubric_config()
    ev = _resolve_event(settings.default_design_event_id, params)
    adapters = get_adapters()
    cache_key = compute_simulation_cache_key(
        plan_hash=plan_hash,
        model_version=adapters.simulation.model_version,
        param_version=str(params.get("version", "0.1.0-bootstrap")),
        grid_version=str(grid.get("grid_version", ward.grid_version)),
        event_id=ev["id"],
        event_version=str(ev.get("version", "1.0")),
    )
    sim_row = db.scalar(select(Simulation).where(Simulation.cache_key == cache_key, Simulation.status == "completed"))
    if sim_row is None:
        sim_out = adapters.simulation.simulate(
            grid, plan_to_record_dict(plan), ev, catalogue, params, ward_to_dict(ward)
        )
        sim_row = Simulation(
            id=f"sim-{uuid.uuid4().hex[:14]}",
            plan_id=plan.id,
            plan_hash=plan_hash,
            event_id=ev["id"],
            cache_key=cache_key,
            model_version=sim_out["model_version"],
            param_version=sim_out["param_version"],
            grid_version=sim_out["grid_version"],
            event_version=sim_out["event_version"],
            adapter_status=sim_out["adapter_status"],
            status="completed",
            is_simulated_estimate=True,
            indicators=sim_out["indicators"],
            water_depth_frames=sim_out["water_depth_frames"],
        )
        db.add(sim_row)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            existing = db.scalar(
                select(Simulation).where(Simulation.cache_key == cache_key, Simulation.status == "completed")
            )
            if existing is None:
                raise
            sim_row = existing

    card_dict = adapters.scoring.score(
        plan=plan_to_record_dict(plan),
        sim={"indicators": sim_row.indicators},
        ward=ward_to_dict(ward),
        validation=val,
        rubric=rubric,
        catalogue_by_id=catalogue,
        support_votes=int(plan.support_votes),
    )

    score_row = Score(
        id=f"scr-{uuid.uuid4().hex[:14]}",
        plan_id=plan.id,
        simulation_id=sim_row.id,
        plan_hash=plan_hash,
        rubric_version=card_dict["rubric_version"],
        adapter_status=card_dict["adapter_status"],
        total_score=float(card_dict["total_score"]),
        gates_passed=bool(card_dict["gates_passed"]),
        gate_failures=list(card_dict["gate_failures"]),
        components=list(card_dict["components"]),
    )
    plan.is_valid = bool(val["valid"])
    db.add(score_row)
    db.commit()
    return ScoreCard(score_id=score_row.id, **card_dict)


# ---- Leaderboard ----


def _build_leaderboard(
    db: Session,
    ward_id: str | None,
    sort_by: LeaderboardSortKey,
    page: int,
    page_size: int,
    response: Response,
) -> list[LeaderboardEntry]:
    stmt = (
        select(Plan)
        .options(selectinload(Plan.placements))
        .where(
            Plan.visibility == "public",
            Plan.status != "draft",
            Plan.is_valid.is_(True),
        )
    )
    if ward_id:
        _get_ward_or_404(db, ward_id)
        stmt = stmt.where(Plan.ward_id == ward_id)

    plans = db.scalars(stmt).all()
    entries: list[LeaderboardEntry] = []

    for p in plans:
        latest_score = db.scalar(select(Score).where(Score.plan_id == p.id).order_by(Score.created_at.desc()))
        latest_sim = db.scalar(
            select(Simulation)
            .where(Simulation.plan_id == p.id, Simulation.status == "completed")
            .order_by(Simulation.created_at.desc())
        )
        if latest_score is None or not latest_score.gates_passed or latest_sim is None:
            continue

        entries.append(
            LeaderboardEntry(
                plan_id=p.id,
                ward_id=p.ward_id,
                title=p.title,
                author_name=p.author_name,
                budget_pool=p.budget_pool,  # type: ignore[arg-type]
                total_cost_inr=int(p.total_cost_inr),
                support_votes=int(p.support_votes),
                status=p.status,  # type: ignore[arg-type]
                placements=[
                    {"intervention_id": plc.intervention_id, "x": int(plc.x), "y": int(plc.y)}
                    for plc in sorted(p.placements, key=lambda item: (item.y, item.x, item.intervention_id))
                ],  # type: ignore[arg-type]
                score_card=ScoreCard(
                    score_id=latest_score.id,
                    plan_id=p.id,
                    total_score=float(latest_score.total_score),
                    gates_passed=bool(latest_score.gates_passed),
                    gate_failures=list(latest_score.gate_failures),
                    rubric_version=latest_score.rubric_version,
                    adapter_status=latest_score.adapter_status,
                    components=latest_score.components,  # type: ignore[arg-type]
                ),
                indicators=SimIndicators.model_validate(latest_sim.indicators),
                is_synthetic=bool(p.is_synthetic),
            )
        )

    # Deterministic tie-breaking across all sort modes
    if sort_by == "cost":
        entries.sort(key=lambda e: (e.total_cost_inr, -e.score_card.total_score, e.plan_id))
    elif sort_by == "support":
        entries.sort(key=lambda e: (-e.support_votes, -e.score_card.total_score, e.total_cost_inr, e.plan_id))
    else:
        entries.sort(key=lambda e: (-e.score_card.total_score, e.total_cost_inr, -e.support_votes, e.plan_id))

    for idx, entry in enumerate(entries, start=1):
        entry.rank = idx

    total = len(entries)
    total_pages = max(1, math.ceil(total / page_size))
    offset = (page - 1) * page_size
    page_items = entries[offset : offset + page_size]

    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Page"] = str(page)
    response.headers["X-Page-Size"] = str(page_size)
    response.headers["X-Total-Pages"] = str(total_pages)
    return page_items


@router.get("/leaderboard", response_model=list[LeaderboardEntry])
def get_leaderboard(
    response: Response,
    ward_id: str | None = Query(default=None),
    sort_by: LeaderboardSortKey = Query(default="score"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[LeaderboardEntry]:
    return _build_leaderboard(db, ward_id, sort_by, page, page_size, response)


@router.get("/wards/{ward_id}/leaderboard", response_model=list[LeaderboardEntry])
def get_ward_leaderboard(
    ward_id: str,
    response: Response,
    sort_by: LeaderboardSortKey = Query(default="score"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[LeaderboardEntry]:
    return _build_leaderboard(db, ward_id, sort_by, page, page_size, response)
