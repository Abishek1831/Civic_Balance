from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.data_loader import load_rubric_config
from app.core.database import get_db
from app.core.errors import AppError
from app.integrations.contracts import CandidatePlanForOptimizer, OptimizerInput
from app.integrations.registry import get_adapters
from app.models.auth import User
from app.models.governance import OptimizationScenario
from app.models.planning import Plan, Score, Simulation, Ward
from app.schemas.governance import (
    OptimizationCompareRequest,
    OptimizationCompareResponse,
    OptimizationRequest,
    OptimizationResult,
    OptimizationSelectedPlan,
)
from app.security.deps import require_roles
from app.services.audit import record_decision_log

router = APIRouter(prefix="/api/optimization", tags=["optimization"])


def _load_candidates(
    db: Session,
    budget_pool: str,
    candidate_plan_ids: list[str] | None = None,
) -> list[CandidatePlanForOptimizer]:
    wards_by_id = {w.id: w for w in db.scalars(select(Ward)).all()}
    stmt = select(Plan).where(
        Plan.budget_pool == budget_pool,
        Plan.visibility == "public",
        Plan.is_valid.is_(True),
        Plan.status.in_(["submitted", "under_review", "verified", "selected"]),
    )
    if candidate_plan_ids is not None:
        stmt = stmt.where(Plan.id.in_(candidate_plan_ids))
    plans = db.scalars(stmt).all()

    candidates: list[CandidatePlanForOptimizer] = []
    for p in plans:
        ward = wards_by_id.get(p.ward_id)
        if ward is None:
            continue
        latest_score = db.scalar(select(Score).where(Score.plan_id == p.id).order_by(Score.created_at.desc()))
        latest_sim = db.scalar(
            select(Simulation)
            .where(Simulation.plan_id == p.id, Simulation.status == "completed")
            .order_by(Simulation.created_at.desc())
        )
        if latest_score is None or not latest_score.gates_passed:
            continue
        env_score = 50.0
        for comp in latest_score.components or []:
            if comp.get("key") == "environment":
                env_score = float(comp.get("score", 50.0))
        hh_benefited = 0
        if latest_sim and latest_sim.indicators:
            ind = latest_sim.indicators
            hh_benefited = max(
                0,
                int(ind.get("households_flooded_before", 0)) - int(ind.get("households_flooded_after", 0)),
            )
            hh_benefited += max(
                0,
                int(
                    round(
                        (
                            float(ind.get("waste_coverage_percent_after", 0))
                            - float(ind.get("waste_coverage_percent_before", 0))
                        )
                        * ward.households
                        / 100.0
                    )
                ),
            )
        candidates.append(
            CandidatePlanForOptimizer(
                plan_id=p.id,
                ward_id=p.ward_id,
                title=p.title,
                budget_pool=p.budget_pool,
                cost_inr=int(p.total_cost_inr),
                build_time_days=int(p.estimated_days),
                plan_score=float(latest_score.total_score),
                need_index=float(ward.need_index),
                support_votes=int(p.support_votes),
                environment_score=env_score,
                estimated_households_benefited=hh_benefited,
            )
        )
    return candidates


def _scenario_row_to_result(row: OptimizationScenario) -> OptimizationResult:
    summary = row.summary_json or {}
    return OptimizationResult(
        id=row.id,
        scenario_type=row.scenario_type,  # type: ignore[arg-type]
        budget_pool=row.budget_pool,  # type: ignore[arg-type]
        budget_limit_inr=int(row.budget_limit_inr),
        total_cost_inr=int(row.total_cost_inr),
        remaining_budget_inr=int(row.budget_limit_inr) - int(row.total_cost_inr),
        feasible=bool(row.feasible),
        infeasibility_reason=row.infeasibility_reason,
        conflicting_constraints=list(summary.get("conflicting_constraints", [])),
        objective_value=float(summary.get("objective_value", 0.0)),
        high_need_wards_covered=int(summary.get("high_need_wards_covered", 0)),
        wards_covered=list(summary.get("wards_covered", [])),
        selected_plans=[OptimizationSelectedPlan.model_validate(sp) for sp in summary.get("selected_plans", [])],
        explanation=str(summary.get("explanation", "")),
        model_version=row.model_version,
        config_version=row.config_version,
        adapter_status=row.adapter_status,
        is_simulated_estimate=True,
        created_at=row.created_at,
    )


def _execute_and_persist(
    db: Session,
    req: OptimizationRequest,
    user: User,
) -> OptimizationResult:
    rubric = load_rubric_config()
    candidates = _load_candidates(db, req.budget_pool, req.candidate_plan_ids)
    opt_input = OptimizerInput(
        scenario_type=req.scenario_type,
        budget_pool=req.budget_pool,
        budget_limit_inr=int(req.budget_limit_inr),
        min_high_need_wards=int(req.min_high_need_wards),
        high_need_threshold=float(req.high_need_threshold),
        max_concurrent_crews=int(req.max_concurrent_crews),
        one_plan_per_ward=bool(req.one_plan_per_ward),
        candidates=candidates,
        dependencies=req.dependencies,
    )
    out = get_adapters().optimizer.optimize(opt_input, rubric)
    # Post-condition check: backend independently verifies budget compliance
    if int(out["total_cost_inr"]) > int(req.budget_limit_inr):
        raise AppError(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "OPTIMIZER_BUDGET_VIOLATION",
            "Optimizer returned a portfolio exceeding the requested budget limit.",
        )

    scenario_id = f"opt-{uuid.uuid4().hex[:14]}"
    row = OptimizationScenario(
        id=scenario_id,
        scenario_type=req.scenario_type,
        budget_pool=req.budget_pool,
        budget_limit_inr=int(req.budget_limit_inr),
        min_high_need_wards=int(req.min_high_need_wards),
        constraints_json=req.model_dump(by_alias=True),
        feasible=bool(out["feasible"]),
        infeasibility_reason=out.get("infeasibility_reason"),
        selected_plan_ids=[sp["plan_id"] for sp in out.get("selected_plans", [])],
        total_cost_inr=int(out["total_cost_inr"]),
        summary_json={
            "conflicting_constraints": out.get("conflicting_constraints", []),
            "objective_value": out.get("objective_value", 0.0),
            "high_need_wards_covered": out.get("high_need_wards_covered", 0),
            "wards_covered": out.get("wards_covered", []),
            "selected_plans": out.get("selected_plans", []),
            "explanation": out.get("explanation", ""),
        },
        model_version=str(out["model_version"]),
        config_version=str(out["config_version"]),
        adapter_status=str(out["adapter_status"]),
        requested_by=user.id,
    )
    db.add(row)
    record_decision_log(
        db,
        actor_id=user.id,
        actor_name=user.name,
        actor_role=user.role_name,
        action="scenario_run",
        entity_type="optimization_scenario",
        entity_id=scenario_id,
        reason=(
            f"Ran '{req.scenario_type}' scenario with budget Rs {req.budget_limit_inr:,} "
            f"({req.budget_pool} pool). Feasible={out['feasible']}."
        ),
        scenario_id=scenario_id,
        metadata={
            "feasible": bool(out["feasible"]),
            "totalCostInr": int(out["total_cost_inr"]),
            "selectedCount": len(out.get("selected_plans", [])),
        },
    )
    db.commit()
    db.refresh(row)
    return _scenario_row_to_result(row)


@router.post("/run", response_model=OptimizationResult, status_code=status.HTTP_201_CREATED)
def run_optimization(
    payload: OptimizationRequest,
    current_user: User = Depends(require_roles("municipal", "analyst")),
    db: Session = Depends(get_db),
) -> OptimizationResult:
    return _execute_and_persist(db, payload, current_user)


@router.get("/scenarios", response_model=list[OptimizationResult])
def list_scenarios(
    scenario_type: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(require_roles("municipal", "analyst", "youth_council")),
    db: Session = Depends(get_db),
) -> list[OptimizationResult]:
    stmt = select(OptimizationScenario).order_by(OptimizationScenario.created_at.desc()).limit(limit)
    if scenario_type:
        stmt = stmt.where(OptimizationScenario.scenario_type == scenario_type)
    rows = db.scalars(stmt).all()
    return [_scenario_row_to_result(r) for r in rows]


@router.get("/scenarios/{scenario_id}", response_model=OptimizationResult)
def get_scenario(
    scenario_id: str,
    current_user: User = Depends(require_roles("municipal", "analyst", "youth_council")),
    db: Session = Depends(get_db),
) -> OptimizationResult:
    row = db.scalar(select(OptimizationScenario).where(OptimizationScenario.id == scenario_id))
    if row is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "SCENARIO_NOT_FOUND", f"Scenario '{scenario_id}' not found.")
    return _scenario_row_to_result(row)


@router.post("/compare", response_model=OptimizationCompareResponse)
def compare_scenarios(
    payload: OptimizationCompareRequest,
    current_user: User = Depends(require_roles("municipal", "analyst")),
    db: Session = Depends(get_db),
) -> OptimizationCompareResponse:
    results: dict[str, OptimizationResult] = {}
    for stype in ("popularity", "need", "balanced"):
        req = OptimizationRequest(
            scenario_type=stype,  # type: ignore[arg-type]
            budget_pool=payload.budget_pool,
            budget_limit_inr=payload.budget_limit_inr,
            min_high_need_wards=payload.min_high_need_wards if stype == "balanced" else 0,
            high_need_threshold=payload.high_need_threshold,
            max_concurrent_crews=payload.max_concurrent_crews,
            one_plan_per_ward=payload.one_plan_per_ward,
        )
        results[stype] = _execute_and_persist(db, req, current_user)

    pop_ids = {p.plan_id for p in results["popularity"].selected_plans}
    need_ids = {p.plan_id for p in results["need"].selected_plans}
    bal_ids = {p.plan_id for p in results["balanced"].selected_plans}

    diffs = [
        f"Popularity selected {len(pop_ids)} plan(s) (Rs {results['popularity'].total_cost_inr:,}), "
        f"covering {results['popularity'].high_need_wards_covered} high-need ward(s).",
        f"Need selected {len(need_ids)} plan(s) (Rs {results['need'].total_cost_inr:,}), "
        f"covering {results['need'].high_need_wards_covered} high-need ward(s).",
        f"Balanced WARDWISE selected {len(bal_ids)} plan(s) (Rs {results['balanced'].total_cost_inr:,}), "
        f"covering {results['balanced'].high_need_wards_covered} high-need ward(s).",
    ]
    if pop_ids != bal_ids:
        diffs.append(
            f"Balanced WARDWISE differs from Popularity on {len(pop_ids ^ bal_ids)} plan selection(s) "
            f"because need and environmental equity constrain popularity."
        )
    return OptimizationCompareResponse(
        budget_limit_inr=payload.budget_limit_inr,
        budget_pool=payload.budget_pool,
        scenarios=results,  # type: ignore[arg-type]
        differences_summary=diffs,
    )
