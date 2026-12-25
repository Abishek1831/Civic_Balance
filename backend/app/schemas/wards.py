from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from app.schemas.common import CamelModel

InterventionCategory = Literal["flood", "water", "waste", "green", "lighting", "access"]
BudgetPool = Literal["municipal", "csr"]


class GeoBounds(CamelModel):
    north: float
    south: float
    east: float
    west: float


class WardSummary(CamelModel):
    id: str = Field(examples=["ward-01"])
    code: str = Field(examples=["W01"])
    name: str = Field(examples=["Ward 01 · Lowland Basin"])
    primary_issue: str = Field(examples=["Frequent monsoon flooding"])
    households: int = Field(examples=[1420])
    population: int = Field(examples=[5680])
    municipal_budget_inr: int = Field(examples=[1200000])
    csr_pool_inr: int = Field(examples=[300000])
    need_index: float = Field(ge=0, le=1, examples=[0.89])
    is_synthetic: bool = True


class WardDetail(WardSummary):
    center_lat: float
    center_lng: float
    grid_version: str
    baseline_metrics: dict[str, Any] = Field(default_factory=dict)
    boundary_geojson: dict[str, Any] | None = None
    budget_spent_municipal_inr: int = 0
    budget_spent_csr_inr: int = 0


class WardGridLayers(CamelModel):
    elevation: list[list[float]]
    land_use: list[list[str]]
    population: list[list[int]]
    ownership: list[list[Literal["public", "private"]]]
    existing_assets: list[list[str]]


class WardGrid(CamelModel):
    model_config = {
        **CamelModel.model_config,
        "json_schema_extra": {
            "example": {
                "wardId": "ward-01",
                "tileSizeMeters": 10,
                "width": 18,
                "height": 14,
                "isSynthetic": True,
                "gridVersion": "m5-ref-grid-0.1.0",
                "geoBounds": {"north": 13.08396, "south": 13.08144, "east": 80.27232, "west": 80.26908},
                "layers": {
                    "elevation": [[18.0, 17.6]],
                    "landUse": [["grass", "road"]],
                    "population": [[8, 18]],
                    "ownership": [["public", "public"]],
                    "existingAssets": [["", "light"]],
                },
            }
        },
    }

    ward_id: str
    tile_size_meters: int = 10
    width: int
    height: int
    is_synthetic: bool = True
    grid_version: str = "m5-ref-grid-0.1.0"
    geo_bounds: GeoBounds | None = None
    layers: WardGridLayers


class PlacementRules(CamelModel):
    public_land_only: bool = True
    max_slope_percent: float = 12.0
    min_distance_meters: int = 10
    disallow_on_buildings_or_roads: bool = True


class InterventionCatalogueItem(CamelModel):
    model_config = {
        **CamelModel.model_config,
        "json_schema_extra": {
            "example": {
                "id": "storm-drain",
                "name": "Storm Drain",
                "nameTa": "மழைநீர் வடிகால்",
                "category": "flood",
                "costInr": 220000,
                "buildTimeDays": 14,
                "effectRadiusMeters": 40,
                "capacity": 120,
                "maintenanceLoad": "medium",
                "allowedPools": ["municipal", "csr"],
                "dependencies": [],
                "sourceNote": "Synthetic estimate aligned with CPHEEO concepts.",
                "isSynthetic": True,
                "placementRules": {
                    "publicLandOnly": True,
                    "maxSlopePercent": 12,
                    "minDistanceMeters": 10,
                    "disallowOnBuildingsOrRoads": True,
                },
            }
        },
    }

    id: str
    name: str
    name_ta: str
    category: InterventionCategory
    cost_inr: int
    build_time_days: int
    effect_radius_meters: int
    capacity: int
    maintenance_load: str = "medium"
    allowed_pools: list[BudgetPool] = Field(default_factory=lambda: ["municipal", "csr"])
    dependencies: list[str] = Field(default_factory=list)
    source_note: str = ""
    is_synthetic: bool = True
    placement_rules: PlacementRules
