from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Query

from backend.app.config import load_catalogue
from backend.app.gis.grid_builder import find_ward_for_point, load_wards_geojson

router = APIRouter(prefix="/api", tags=["Wards & Catalogue"])


@router.get("/wards")
def list_wards() -> Dict[str, Any]:
    from backend.app.store import store
    return {
        "synthetic": True,
        "city_total_budget_inr": store.city_budget_inr,
        "city_csr_climate_pool_inr": store.city_csr_pool_inr,
        "wards": store.wards,
    }


@router.get("/wards/geojson")
def wards_geojson() -> Dict[str, Any]:
    return load_wards_geojson()


@router.get("/wards/locate")
def locate_ward(lon: float = Query(...), lat: float = Query(...)) -> Dict[str, Any]:
    wid = find_ward_for_point(lon, lat)
    if wid is None:
        raise HTTPException(status_code=404, detail="Point is outside all synthetic ward boundaries.")
    return {"ward_id": wid, "lon": lon, "lat": lat, "synthetic": True}


@router.get("/wards/{ward_id}/twin")
def get_ward_twin(ward_id: str) -> Dict[str, Any]:
    from backend.app.store import store
    if ward_id not in store.grids:
        raise HTTPException(status_code=404, detail=f"Ward '{ward_id}' not found.")
    return store.grids[ward_id]


@router.get("/catalogue")
def get_catalogue() -> Dict[str, Any]:
    return load_catalogue()
