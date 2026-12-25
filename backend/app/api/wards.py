from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.data_loader import load_ward_boundaries_geojson
from app.core.database import get_db
from app.core.errors import AppError
from app.integrations.registry import get_adapters
from app.models.governance import Budget
from app.models.planning import InterventionCatalogue, Ward
from app.schemas.wards import InterventionCatalogueItem, WardDetail, WardGrid, WardSummary
from app.services.plan_utils import catalogue_item_to_dict

router = APIRouter(prefix="/api", tags=["wards-and-catalogue"])


@router.get("/wards", response_model=list[WardSummary])
def list_wards(db: Session = Depends(get_db)) -> list[WardSummary]:
    wards = db.scalars(select(Ward).order_by(Ward.code.asc())).all()
    return [
        WardSummary(
            id=w.id,
            code=w.code,
            name=w.name,
            primary_issue=w.primary_issue,
            households=int(w.households),
            population=int(w.population),
            municipal_budget_inr=int(w.municipal_budget_inr),
            csr_pool_inr=int(w.csr_pool_inr),
            need_index=float(w.need_index),
            is_synthetic=bool(w.is_synthetic),
        )
        for w in wards
    ]


@router.get("/wards/geojson")
def get_ward_boundaries() -> dict:
    return load_ward_boundaries_geojson()


@router.get("/wards/{ward_id}", response_model=WardDetail)
def get_ward(ward_id: str, db: Session = Depends(get_db)) -> WardDetail:
    ward = db.scalar(select(Ward).where(Ward.id == ward_id))
    if ward is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "WARD_NOT_FOUND", f"Ward '{ward_id}' was not found.")

    mun_budget = db.scalar(
        select(Budget).where(Budget.scope == "ward", Budget.ward_id == ward_id, Budget.pool == "municipal")
    )
    csr_budget = db.scalar(
        select(Budget).where(Budget.scope == "ward", Budget.ward_id == ward_id, Budget.pool == "csr")
    )

    return WardDetail(
        id=ward.id,
        code=ward.code,
        name=ward.name,
        primary_issue=ward.primary_issue,
        households=int(ward.households),
        population=int(ward.population),
        municipal_budget_inr=int(ward.municipal_budget_inr),
        csr_pool_inr=int(ward.csr_pool_inr),
        need_index=float(ward.need_index),
        is_synthetic=bool(ward.is_synthetic),
        center_lat=float(ward.center_lat),
        center_lng=float(ward.center_lng),
        grid_version=ward.grid_version,
        baseline_metrics=ward.baseline_metrics or {},
        boundary_geojson=ward.boundary_geojson,
        budget_spent_municipal_inr=int(mun_budget.spent_inr) if mun_budget else 0,
        budget_spent_csr_inr=int(csr_budget.spent_inr) if csr_budget else 0,
    )


@router.get("/wards/{ward_id}/twin", response_model=WardGrid)
def get_ward_twin(ward_id: str, db: Session = Depends(get_db)) -> WardGrid:
    ward = db.scalar(select(Ward).where(Ward.id == ward_id))
    if ward is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "WARD_NOT_FOUND", f"Ward '{ward_id}' was not found.")

    grid = get_adapters().gis.build_ward_grid(
        ward_id=ward.id,
        center_lat=float(ward.center_lat),
        center_lng=float(ward.center_lng),
        is_synthetic=bool(ward.is_synthetic),
    )
    return WardGrid.model_validate(grid)


@router.get("/catalogue", response_model=list[InterventionCatalogueItem])
def get_catalogue(
    category: str | None = Query(default=None),
    pool: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
) -> list[InterventionCatalogueItem]:
    stmt = select(InterventionCatalogue).order_by(
        InterventionCatalogue.category.asc(), InterventionCatalogue.name.asc()
    )
    if category:
        allowed_cats = {"flood", "water", "waste", "green", "lighting", "access"}
        if category not in allowed_cats:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "INVALID_CATEGORY",
                f"Category must be one of {sorted(allowed_cats)}.",
            )
        stmt = stmt.where(InterventionCatalogue.category == category)

    items = db.scalars(stmt).all()
    results: list[InterventionCatalogueItem] = []
    q = search.strip().lower() if search else None
    for item in items:
        data = catalogue_item_to_dict(item)
        if pool and pool not in data["allowed_pools"]:
            continue
        if q and q not in data["name"].lower() and q not in data["name_ta"].lower() and q not in data["id"].lower():
            continue
        results.append(InterventionCatalogueItem.model_validate(data))
    return results
