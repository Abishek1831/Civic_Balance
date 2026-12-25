from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class CandidatePlanForOptimizer:
    plan_id: str
    ward_id: str
    title: str
    budget_pool: str
    cost_inr: int
    build_time_days: int
    plan_score: float
    need_index: float
    support_votes: int
    environment_score: float
    estimated_households_benefited: int


@dataclass(frozen=True)
class OptimizerInput:
    scenario_type: str  # "popularity" | "need" | "balanced"
    budget_pool: str
    budget_limit_inr: int
    min_high_need_wards: int
    high_need_threshold: float
    max_concurrent_crews: int
    one_plan_per_ward: bool
    candidates: list[CandidatePlanForOptimizer]
    dependencies: dict[str, list[str]] = field(default_factory=dict)


class GISAdapter(Protocol):
    """Contract owned by Member 5 (GIS, Tile-Grid, Placement Rules & Fairness)."""

    source_name: str

    def build_ward_grid(
        self, ward_id: str, center_lat: float, center_lng: float, is_synthetic: bool = True
    ) -> dict[str, Any]: ...

    def validate_plan(
        self,
        grid: dict[str, Any],
        catalogue_by_id: dict[str, dict[str, Any]],
        budget_pool: str,
        budget_limit_inr: int,
        placements: list[dict[str, Any]],
    ) -> dict[str, Any]: ...

    def compute_fairness_metrics(
        self,
        wards: list[dict[str, Any]],
        ward_allocations: dict[str, int],
        funded_counts: dict[str, int],
        submitted_counts: dict[str, int],
        benefited_by_ward: dict[str, int],
        high_need_threshold: float = 0.80,
    ) -> dict[str, Any]: ...


class SimulationAdapter(Protocol):
    """Contract owned by Member 4: simulate(grid, plan, event) -> SimResult dict."""

    model_version: str
    adapter_status: str

    def simulate(
        self,
        grid: dict[str, Any],
        plan: dict[str, Any],
        event: dict[str, Any],
        catalogue_by_id: dict[str, dict[str, Any]],
        parameters: dict[str, Any],
        ward_baseline: dict[str, Any],
    ) -> dict[str, Any]: ...


class ScoringAdapter(Protocol):
    """Contract owned by Member 4: score(plan, sim) -> ScoreCard dict."""

    adapter_status: str

    def score(
        self,
        plan: dict[str, Any],
        sim: dict[str, Any],
        ward: dict[str, Any],
        validation: dict[str, Any],
        rubric: dict[str, Any],
        catalogue_by_id: dict[str, dict[str, Any]],
        support_votes: int,
    ) -> dict[str, Any]: ...


class OptimizerAdapter(Protocol):
    """Contract owned by Member 4: OR-Tools CP-SAT portfolio optimizer."""

    model_version: str
    adapter_status: str

    def optimize(self, req: OptimizerInput, rubric: dict[str, Any]) -> dict[str, Any]: ...
