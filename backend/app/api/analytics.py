from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.data_loader import load_ward_boundaries_geojson
from app.core.database import get_db
from app.integrations.registry import get_adapters
from app.models.governance import (
    AllocatedProject,
    Budget,
    CouncilReview,
    OptimizationScenario,
)
from app.models.planning import Plan, Simulation, Ward
from app.schemas.governance import (
    DashboardAnalyticsResponse,
    FairnessMetrics,
    ImpactAnalyticsResponse,
)

router = APIRouter(prefix="/api/analytics", tags=["analytics-and-fairness"])


def _compute_ward_metrics(
    db: Session,
) -> tuple[list[dict[str, Any]], dict[str, int], dict[str, int], dict[str, int], dict[str, int]]:
    wards = db.scalars(select(Ward).order_by(Ward.code.asc())).all()
    ward_dicts = [
        {
            "id": w.id,
            "name": w.name,
            "need_index": float(w.need_index),
            "households": int(w.households),
            "municipal_budget_inr": int(w.municipal_budget_inr),
            "csr_pool_inr": int(w.csr_pool_inr),
        }
        for w in wards
    ]
    allocations: dict[str, int] = {w.id: 0 for w in wards}
    funded_counts: dict[str, int] = {w.id: 0 for w in wards}
    submitted_counts: dict[str, int] = {w.id: 0 for w in wards}
    benefited: dict[str, int] = {w.id: 0 for w in wards}

    plans = db.scalars(select(Plan)).all()
    for p in plans:
        if p.status != "draft":
            submitted_counts[p.ward_id] = submitted_counts.get(p.ward_id, 0) + 1

    projects = db.scalars(select(AllocatedProject)).all()
    for prj in projects:
        allocations[prj.ward_id] = allocations.get(prj.ward_id, 0) + int(prj.approved_budget_inr)
        funded_counts[prj.ward_id] = funded_counts.get(prj.ward_id, 0) + 1
        est_ind = (prj.estimated_impact or {}).get("indicators", {})
        hh_drop = max(
            0,
            int(est_ind.get("households_flooded_before", 0)) - int(est_ind.get("households_flooded_after", 0)),
        )
        benefited[prj.ward_id] = benefited.get(prj.ward_id, 0) + hh_drop

    return ward_dicts, allocations, funded_counts, submitted_counts, benefited


@router.get("/dashboard", response_model=DashboardAnalyticsResponse)
def get_dashboard_analytics(db: Session = Depends(get_db)) -> DashboardAnalyticsResponse:
    city_mun = db.scalar(
        select(Budget).where(Budget.scope == "city", Budget.ward_id.is_(None), Budget.pool == "municipal")
    )
    city_csr = db.scalar(select(Budget).where(Budget.scope == "city", Budget.ward_id.is_(None), Budget.pool == "csr"))
    plans = db.scalars(select(Plan)).all()
    projects = db.scalars(select(AllocatedProject)).all()
    pending_reviews = db.scalars(select(CouncilReview).where(CouncilReview.status == "pending")).all()
    ward_dicts, allocations, funded_counts, submitted_counts, benefited = _compute_ward_metrics(db)

    latest_scenarios: dict[str, OptimizationScenario] = {}
    for s in db.scalars(select(OptimizationScenario).order_by(OptimizationScenario.created_at.desc()).limit(30)).all():
        if s.scenario_type not in latest_scenarios:
            latest_scenarios[s.scenario_type] = s

    return DashboardAnalyticsResponse(
        total_municipal_budget_inr=int(city_mun.allocated_inr) if city_mun else 0,
        total_municipal_spent_inr=int(city_mun.spent_inr) if city_mun else 0,
        total_csr_pool_inr=int(city_csr.allocated_inr) if city_csr else 0,
        total_csr_spent_inr=int(city_csr.spent_inr) if city_csr else 0,
        total_plans=len(plans),
        submitted_plans=sum(1 for p in plans if p.status != "draft"),
        approved_projects=len(projects),
        pending_council_reviews=len(pending_reviews),
        estimated_households_benefited=sum(benefited.values()),
        ward_allocations=[
            {
                "wardId": w["id"],
                "wardName": w["name"],
                "needIndex": w["need_index"],
                "allocatedInr": allocations[w["id"]],
                "municipalBudgetInr": w["municipal_budget_inr"],
                "fundedPlans": funded_counts[w["id"]],
                "submittedPlans": submitted_counts[w["id"]],
                "estimatedHouseholdsBenefited": benefited[w["id"]],
            }
            for w in ward_dicts
        ],
        scenario_comparison_summary=[
            {
                "scenarioId": sc.id,
                "scenarioType": sc.scenario_type,
                "budgetLimitInr": int(sc.budget_limit_inr),
                "totalCostInr": int(sc.total_cost_inr),
                "feasible": bool(sc.feasible),
                "selectedCount": len(sc.selected_plan_ids or []),
            }
            for sc in latest_scenarios.values()
        ],
        is_synthetic_data=True,
    )


@router.get("/fairness", response_model=FairnessMetrics)
def get_fairness_analytics(
    high_need_threshold: float = Query(default=0.80, ge=0.0, le=1.0),
    include_geojson: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> FairnessMetrics:
    ward_dicts, allocations, funded_counts, submitted_counts, benefited = _compute_ward_metrics(db)
    metrics = get_adapters().gis.compute_fairness_metrics(
        wards=ward_dicts,
        ward_allocations=allocations,
        funded_counts=funded_counts,
        submitted_counts=submitted_counts,
        benefited_by_ward=benefited,
        high_need_threshold=high_need_threshold,
    )
    if include_geojson:
        try:
            geojson = load_ward_boundaries_geojson()
            metrics["geojson"] = geojson
        except FileNotFoundError:
            metrics["geojson"] = None
    return FairnessMetrics.model_validate(metrics)


@router.get("/impact", response_model=ImpactAnalyticsResponse)
def get_impact_analytics(db: Session = Depends(get_db)) -> ImpactAnalyticsResponse:
    sims = db.scalars(select(Simulation).where(Simulation.status == "completed")).all()
    projects = db.scalars(select(AllocatedProject)).all()

    est_flood_reduction = 0
    for sim in sims:
        ind = sim.indicators or {}
        est_flood_reduction += max(
            0, int(ind.get("households_flooded_before", 0)) - int(ind.get("households_flooded_after", 0))
        )

    planned_flood_reduction = 0
    verified_projects = 0
    verified_records: list[dict[str, Any]] = []
    for prj in projects:
        ind = (prj.planned_impact or {}).get("targetIndicators", {})
        planned_flood_reduction += max(
            0, int(ind.get("households_flooded_before", 0)) - int(ind.get("households_flooded_after", 0))
        )
        if prj.verified_impact:
            verified_projects += 1
            verified_records.append({"projectId": prj.id, "wardId": prj.ward_id, **prj.verified_impact})

    return ImpactAnalyticsResponse(
        estimated_summary={
            "label": "estimated",
            "isSimulatedEstimate": True,
            "completedSimulations": len(sims),
            "cumulativeSimulatedFloodReductionHouseholds": est_flood_reduction,
        },
        planned_summary={
            "label": "planned",
            "approvedProjects": len(projects),
            "plannedFloodReductionHouseholds": planned_flood_reduction,
        },
        verified_summary={
            "label": "verified",
            "projectsWithMeasuredVerification": verified_projects,
            "verifiedOutcomes": verified_records,
        },
    )
