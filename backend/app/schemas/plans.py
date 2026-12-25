from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from app.schemas.common import CamelModel
from app.schemas.wards import BudgetPool

PlanStatus = Literal[
    "draft",
    "submitted",
    "under_review",
    "verified",
    "selected",
    "approved",
    "in_progress",
    "completed",
    "deferred",
    "rejected",
]
Visibility = Literal["private", "public"]
LeaderboardSortKey = Literal["score", "cost", "support"]


class PlanPlacement(CamelModel):
    intervention_id: str = Field(min_length=1, max_length=64, examples=["storm-drain"])
    x: int = Field(ge=0, le=500, examples=[8])
    y: int = Field(ge=0, le=500, examples=[7])


class PlanInput(CamelModel):
    model_config = {
        **CamelModel.model_config,
        "json_schema_extra": {
            "example": {
                "wardId": "ward-01",
                "title": "Drainage First + Bio-Swale",
                "description": "Targets lowland ponding near market road.",
                "budgetPool": "municipal",
                "visibility": "public",
                "placements": [
                    {"interventionId": "storm-drain", "x": 8, "y": 7},
                    {"interventionId": "bio-swale", "x": 9, "y": 7},
                ],
            }
        },
    }

    ward_id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=2000)
    budget_pool: BudgetPool = "municipal"
    visibility: Visibility = "public"
    placements: list[PlanPlacement] = Field(default_factory=list, max_length=200)


class PlanPatchRequest(CamelModel):
    title: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=2000)
    budget_pool: BudgetPool | None = None
    visibility: Visibility | None = None
    placements: list[PlanPlacement] | None = Field(default=None, max_length=200)


class PlacementValidationItem(CamelModel):
    x: int
    y: int
    intervention_id: str
    valid: bool
    reason: str


class ValidationResult(CamelModel):
    model_config = {
        **CamelModel.model_config,
        "json_schema_extra": {
            "example": {
                "valid": True,
                "totalCostInr": 330000,
                "budgetLimitInr": 1200000,
                "gateFailures": [],
                "missingDependencies": [],
                "placementResults": [
                    {
                        "x": 8,
                        "y": 7,
                        "interventionId": "storm-drain",
                        "valid": True,
                        "reason": "Valid public land",
                    }
                ],
                "validatorSource": "m2-reference-gis-adapter",
            }
        },
    }

    valid: bool
    total_cost_inr: int
    budget_limit_inr: int
    gate_failures: list[str]
    missing_dependencies: list[str] = Field(default_factory=list)
    placement_results: list[PlacementValidationItem]
    validator_source: str = "m2-reference-gis-adapter"


class PlanRecord(CamelModel):
    id: str
    ward_id: str
    owner_id: str
    author_name: str
    title: str
    description: str = ""
    budget_pool: BudgetPool
    visibility: Visibility
    placements: list[PlanPlacement]
    status: PlanStatus
    total_cost_inr: int
    estimated_days: int
    current_version: int
    canonical_hash: str
    forked_from_plan_id: str | None = None
    support_votes: int = 0
    is_valid: bool = False
    is_synthetic: bool = False
    submitted_at: datetime | None = None
    updated_at: datetime


class PlanVersionRecord(CamelModel):
    id: str
    plan_id: str
    version_number: int
    title: str
    budget_pool: BudgetPool
    placements: list[PlanPlacement]
    canonical_hash: str
    total_cost_inr: int
    estimated_days: int
    is_submitted: bool
    is_immutable: bool
    created_by: str
    created_at: datetime


class ForkPlanRequest(CamelModel):
    title: str | None = Field(default=None, min_length=2, max_length=180)
    visibility: Visibility = "public"


class SimIndicators(CamelModel):
    households_flooded_before: int
    households_flooded_after: int
    water_shortage_days_before: int
    water_shortage_days_after: int
    waste_coverage_percent_before: float
    waste_coverage_percent_after: float
    canopy_percent_before: float
    canopy_percent_after: float
    road_lit_percent_before: float
    road_lit_percent_after: float
    access_coverage_percent_before: float = 55.0
    access_coverage_percent_after: float = 55.0
    equity_reach_percent: float = 0.0
    uncollected_tonnes_before: float = 0.0
    uncollected_tonnes_after: float = 0.0


class SimulateRequest(CamelModel):
    event_id: str = Field(default="monsoon-50yr", max_length=64)
    run_async: bool = False
    # Optional override payload accepted for frontend compatibility (never trusted for stored plan cost)
    ward_id: str | None = None
    title: str | None = None
    budget_pool: BudgetPool | None = None
    placements: list[PlanPlacement] | None = None


class SimResult(CamelModel):
    model_config = {
        **CamelModel.model_config,
        "json_schema_extra": {
            "example": {
                "simulationId": "sim-example-01",
                "planId": "plan-w01-drainage",
                "eventId": "monsoon-50yr",
                "status": "completed",
                "cached": False,
                "planHash": "abc123",
                "modelVersion": "m2-ref-sim-0.1.0",
                "adapterStatus": "reference_fallback_awaiting_m4",
                "isSimulatedEstimate": True,
                "indicators": {
                    "householdsFloodedBefore": 340,
                    "householdsFloodedAfter": 210,
                    "waterShortageDaysBefore": 18,
                    "waterShortageDaysAfter": 12,
                    "wasteCoveragePercentBefore": 58.0,
                    "wasteCoveragePercentAfter": 58.0,
                    "canopyPercentBefore": 15.0,
                    "canopyPercentAfter": 15.0,
                    "roadLitPercentBefore": 64.0,
                    "roadLitPercentAfter": 64.0,
                    "accessCoveragePercentBefore": 55.0,
                    "accessCoveragePercentAfter": 55.0,
                    "equityReachPercent": 72.4,
                    "uncollectedTonnesBefore": 0.9,
                    "uncollectedTonnesAfter": 0.9,
                },
                "waterDepthFrames": [[[0.0, 0.12]]],
            }
        },
    }

    simulation_id: str | None = None
    plan_id: str
    event_id: str = "monsoon-50yr"
    status: Literal["queued", "running", "completed", "failed"] = "completed"
    cached: bool = False
    plan_hash: str = ""
    model_version: str = "m2-ref-sim-0.1.0"
    param_version: str = "0.1.0-bootstrap"
    grid_version: str = "m5-ref-grid-0.1.0"
    event_version: str = "1.0"
    adapter_status: str = "reference_fallback_awaiting_m4"
    is_simulated_estimate: bool = True
    error_message: str | None = None
    indicators: SimIndicators
    water_depth_frames: list[list[list[float]]]


class ScoreComponent(CamelModel):
    key: Literal["impact", "feasibility", "equity", "environment", "support"]
    label: str
    score: float = Field(ge=0, le=100)
    weight: float = Field(ge=0, le=1)
    weighted_contribution: float
    explanation: str
    assumption: str


class ScoreCard(CamelModel):
    model_config = {
        **CamelModel.model_config,
        "json_schema_extra": {
            "example": {
                "scoreId": "score-example-01",
                "planId": "plan-w01-drainage",
                "totalScore": 76.3,
                "gatesPassed": True,
                "gateFailures": [],
                "rubricVersion": "0.1.0-bootstrap",
                "adapterStatus": "reference_fallback_awaiting_m4",
                "components": [
                    {
                        "key": "impact",
                        "label": "Impact",
                        "score": 82,
                        "weight": 0.35,
                        "weightedContribution": 28.7,
                        "explanation": "Reduces simulated flood-affected households.",
                        "assumption": "Weighted by baseline ward need per rupee spent.",
                    }
                ],
            }
        },
    }

    score_id: str | None = None
    plan_id: str
    total_score: float = Field(ge=0, le=100)
    gates_passed: bool
    gate_failures: list[str]
    rubric_version: str = "0.1.0-bootstrap"
    adapter_status: str = "reference_fallback_awaiting_m4"
    components: list[ScoreComponent]


class LeaderboardEntry(CamelModel):
    plan_id: str
    ward_id: str
    title: str
    author_name: str
    budget_pool: BudgetPool
    total_cost_inr: int
    support_votes: int
    status: PlanStatus
    placements: list[PlanPlacement]
    score_card: ScoreCard
    indicators: SimIndicators
    rank: int = 1
    is_synthetic: bool = False
    extra_metadata: dict[str, Any] = Field(default_factory=dict)
