from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import Field

from app.schemas.common import CamelModel
from app.schemas.plans import PlanStatus
from app.schemas.wards import BudgetPool

ScenarioType = Literal["popularity", "need", "balanced"]
DecisionAction = Literal[
    "under_review", "verified", "selected", "approved", "in_progress", "completed", "deferred", "rejected"
]
CouncilStance = Literal["support", "support_with_conditions", "request_revision", "oppose"]
CouncilAlignment = Literal["accepted", "partially_accepted", "noted", "rejected"]
SmsCommandType = Literal["STATUS", "REPORT", "ENDORSE", "UNKNOWN"]


# --- Voting ---
class VotingRoundResponse(CamelModel):
    id: str
    code: str
    name: str
    status: Literal["upcoming", "active", "closed"]
    credits_per_resident: int
    per_plan_vote_cap: int
    starts_at: datetime
    ends_at: datetime
    is_synthetic: bool = False


class VotingCreditsResponse(CamelModel):
    round_id: str
    round_code: str
    credits_allocated: int
    credits_spent: int
    credits_remaining: int
    per_plan_vote_cap: int
    endorsements: list[dict[str, Any]]
    transactions: list[dict[str, Any]]
    sybil_limitation_note: str = (
        "Prototype uses registered accounts without government ID/eKYC; Sybil resistance is limited."
    )


class EndorseRequest(CamelModel):
    round_id: str | None = None
    votes: int = Field(ge=1, le=20, description="Whole integer votes; quadratic cost = votes^2 credits.")
    idempotency_key: str = Field(min_length=4, max_length=128)


class EndorseResponse(CamelModel):
    endorsement_id: str
    round_id: str
    plan_id: str
    votes: int
    credit_cost: int
    credits_remaining: int
    plan_total_support_votes: int
    idempotent_replay: bool = False


# --- Optimization ---
class OptimizationRequest(CamelModel):
    model_config = {
        **CamelModel.model_config,
        "json_schema_extra": {
            "example": {
                "scenarioType": "balanced",
                "budgetPool": "municipal",
                "budgetLimitInr": 5000000,
                "minHighNeedWards": 2,
                "maxConcurrentCrews": 3,
                "onePlanPerWard": True,
                "candidatePlanIds": None,
            }
        },
    }

    scenario_type: ScenarioType = "balanced"
    budget_pool: BudgetPool = "municipal"
    budget_limit_inr: int = Field(ge=0, examples=[5000000])
    min_high_need_wards: int = Field(default=2, ge=0, le=5)
    high_need_threshold: float = Field(default=0.80, ge=0.0, le=1.0)
    max_concurrent_crews: int = Field(default=3, ge=1, le=20)
    one_plan_per_ward: bool = True
    candidate_plan_ids: list[str] | None = None
    dependencies: dict[str, list[str]] = Field(default_factory=dict)


class OptimizationSelectedPlan(CamelModel):
    plan_id: str
    ward_id: str
    title: str
    cost_inr: int
    plan_score: float
    need_index: float
    support_votes: int
    environment_score: float
    estimated_households_benefited: int


class OptimizationResult(CamelModel):
    model_config = {
        **CamelModel.model_config,
        "json_schema_extra": {
            "example": {
                "id": "opt-example-01",
                "scenarioType": "balanced",
                "budgetPool": "municipal",
                "budgetLimitInr": 5000000,
                "totalCostInr": 1445000,
                "remainingBudgetInr": 3555000,
                "feasible": True,
                "infeasibilityReason": None,
                "objectiveValue": 245.6,
                "highNeedWardsCovered": 3,
                "wardsCovered": ["ward-01", "ward-03", "ward-05"],
                "selectedPlans": [],
                "explanation": "Balanced WARDWISE scenario blends plan score, need impact, and environmental co-benefit.",
                "modelVersion": "m2-ref-ortools-0.1.0",
                "configVersion": "0.1.0-bootstrap",
                "adapterStatus": "reference_ortools_awaiting_m4",
                "isSimulatedEstimate": True,
            }
        },
    }

    id: str
    scenario_type: ScenarioType
    budget_pool: BudgetPool
    budget_limit_inr: int
    total_cost_inr: int
    remaining_budget_inr: int
    feasible: bool
    infeasibility_reason: str | None = None
    conflicting_constraints: list[str] = Field(default_factory=list)
    objective_value: float = 0.0
    high_need_wards_covered: int = 0
    wards_covered: list[str] = Field(default_factory=list)
    selected_plans: list[OptimizationSelectedPlan] = Field(default_factory=list)
    explanation: str = ""
    model_version: str
    config_version: str
    adapter_status: str
    is_simulated_estimate: bool = True
    created_at: datetime | None = None


class OptimizationCompareRequest(CamelModel):
    budget_pool: BudgetPool = "municipal"
    budget_limit_inr: int = Field(default=5000000, ge=0)
    min_high_need_wards: int = Field(default=2, ge=0, le=5)
    high_need_threshold: float = Field(default=0.80, ge=0.0, le=1.0)
    max_concurrent_crews: int = Field(default=3, ge=1, le=20)
    one_plan_per_ward: bool = True


class OptimizationCompareResponse(CamelModel):
    budget_limit_inr: int
    budget_pool: BudgetPool
    scenarios: dict[ScenarioType, OptimizationResult]
    differences_summary: list[str]


# --- Decisions & Audit ---
class DecisionCreateRequest(CamelModel):
    plan_id: str = Field(min_length=1, max_length=64)
    action: DecisionAction
    reason: str = Field(min_length=1, max_length=2000)
    scenario_id: str | None = None


class DecisionRecord(CamelModel):
    model_config = {
        **CamelModel.model_config,
        "json_schema_extra": {
            "example": {
                "id": "dec-seed-01",
                "planId": "plan-w03-water",
                "planTitle": "Rainwater Storage & Recharge",
                "wardId": "ward-03",
                "action": "approved",
                "previousState": "verified",
                "newState": "approved",
                "reason": "Addresses dry-season water shortage in Ward 03 with strong equity reach.",
                "planScore": 73.2,
                "officerName": "Commissioner R. Selvam",
                "scenarioId": None,
                "requestId": "req-123",
                "createdAt": "2026-12-20T09:30:00Z",
            }
        },
    }

    id: str
    plan_id: str | None = None
    plan_title: str | None = None
    ward_id: str | None = None
    action: str
    entity_type: str = "plan"
    entity_id: str | None = None
    previous_state: str | None = None
    new_state: str | None = None
    reason: str
    plan_score: float = 0.0
    officer_name: str
    actor_role: str = "municipal"
    scenario_id: str | None = None
    request_id: str | None = None
    created_at: datetime


# --- Youth Council ---
class CouncilReviewCreateRequest(CamelModel):
    plan_id: str
    climate_lens: str = Field(default="Long-term climate resilience", min_length=3, max_length=120)
    recommendation: str = Field(min_length=5, max_length=2000)
    suggested_stance: CouncilStance = "support_with_conditions"


class CouncilRespondRequest(CamelModel):
    response_text: str = Field(min_length=5, max_length=2000)
    decision_alignment: CouncilAlignment = "accepted"


class CouncilResponseRecord(CamelModel):
    id: str
    review_id: str
    responder_name: str
    response_text: str
    decision_alignment: CouncilAlignment
    created_at: datetime


class CouncilReviewRecord(CamelModel):
    id: str
    plan_id: str
    plan_title: str
    ward_id: str
    reviewer_name: str
    climate_lens: str
    recommendation: str
    suggested_stance: CouncilStance
    status: Literal["pending", "responded"]
    mandatory_response_required: bool = True
    legal_authority_disclaimer: str = (
        "Prototype tracks mandatory on-record municipal responses as a policy proposal, not legal binding power."
    )
    due_at: datetime
    created_at: datetime
    response: CouncilResponseRecord | None = None


# --- Projects & Milestones ---
class MilestoneCreateRequest(CamelModel):
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=1000)
    target_date: date | None = None
    planned_spend_inr: int = Field(ge=0, default=0)
    actual_spend_inr: int = Field(ge=0, default=0)
    status: Literal["planned", "in_progress", "completed", "delayed"] = "planned"
    completion_percent: int = Field(ge=0, le=100, default=0)


class MilestoneRecord(CamelModel):
    id: str
    project_id: str
    title: str
    description: str
    target_date: date | None = None
    completed_at: datetime | None = None
    status: str
    planned_spend_inr: int
    actual_spend_inr: int
    completion_percent: int
    created_at: datetime


class ProjectStatusPatchRequest(CamelModel):
    status: Literal["approved", "in_progress", "completed", "deferred"]
    completion_percent: int | None = Field(default=None, ge=0, le=100)
    actual_expenditure_inr: int | None = Field(default=None, ge=0)
    verified_impact: dict[str, Any] | None = None
    reason: str = Field(min_length=3, max_length=1000)


class ProjectRecord(CamelModel):
    id: str
    plan_id: str
    plan_title: str
    ward_id: str
    budget_pool: BudgetPool
    approved_budget_inr: int
    planned_expenditure_inr: int
    actual_expenditure_inr: int
    status: PlanStatus
    completion_percent: int
    estimated_impact: dict[str, Any]
    planned_impact: dict[str, Any]
    verified_impact: dict[str, Any] | None = None
    outcome_label_note: str = (
        "Estimated impact comes from simulation; verified impact is only populated from measured post-build data."
    )
    milestones: list[MilestoneRecord] = Field(default_factory=list)
    updated_at: datetime


# --- Notifications & Comments ---
class NotificationRecord(CamelModel):
    id: str
    type: str
    title: str
    message: str
    entity_type: str | None = None
    entity_id: str | None = None
    is_read: bool
    read_at: datetime | None = None
    created_at: datetime


class CommentCreateRequest(CamelModel):
    body: str = Field(min_length=1, max_length=2000)
    language: Literal["en", "ta", "mixed"] = "en"
    parent_id: str | None = None


class CommentRecord(CamelModel):
    id: str
    plan_id: str
    user_id: str
    author_name: str
    language: Literal["en", "ta", "mixed"]
    body: str
    parent_id: str | None = None
    created_at: datetime
    updated_at: datetime


# --- SMS Simulator ---
class SmsSimulateRequest(CamelModel):
    phone_number: str = Field(min_length=6, max_length=32, examples=["+919876543210"])
    message: str = Field(min_length=1, max_length=320, examples=["STATUS plan-w01-drainage"])
    idempotency_key: str | None = Field(default=None, max_length=128)


class SmsSimulateResponse(CamelModel):
    log_id: str
    command: SmsCommandType
    status: Literal["processed", "rejected"]
    reply_message: str
    parsed_payload: dict[str, Any]
    is_simulated: bool = True
    disclaimer: str = "SIMULATED SMS gateway only — no real telecom or IVR integration."
    created_at: datetime


# --- Analytics & Fairness ---
class WardFairnessItem(CamelModel):
    ward_id: str
    ward_name: str
    need_index: float
    allocated_inr: int
    funded_plans_count: int
    submitted_plans_count: int
    need_coverage_ratio: float
    households: int
    estimated_households_benefited: int


class FairnessMetrics(CamelModel):
    model_config = {
        **CamelModel.model_config,
        "json_schema_extra": {
            "example": {
                "giniOfCoverage": 0.28,
                "topTwoWardsSpendShare": 0.62,
                "highNeedWardsWithoutFundedPlans": ["ward-05"],
                "warnings": ["High-need ward ward-05 has no funded plan."],
                "wardBreakdown": [],
                "isSimulatedEstimate": True,
                "adapterStatus": "reference_fallback_awaiting_m5",
            }
        },
    }

    gini_of_coverage: float = Field(ge=0.0, le=1.0)
    top_two_wards_spend_share: float = Field(ge=0.0, le=1.0)
    high_need_wards_without_funded_plans: list[str]
    warnings: list[str]
    ward_breakdown: list[WardFairnessItem]
    geojson: dict[str, Any] | None = None
    is_simulated_estimate: bool = True
    adapter_status: str = "reference_fallback_awaiting_m5"


class DashboardAnalyticsResponse(CamelModel):
    total_municipal_budget_inr: int
    total_municipal_spent_inr: int
    total_csr_pool_inr: int
    total_csr_spent_inr: int
    total_plans: int
    submitted_plans: int
    approved_projects: int
    pending_council_reviews: int
    estimated_households_benefited: int
    ward_allocations: list[dict[str, Any]]
    scenario_comparison_summary: list[dict[str, Any]]
    is_synthetic_data: bool = True


class ImpactAnalyticsResponse(CamelModel):
    estimated_summary: dict[str, Any]
    planned_summary: dict[str, Any]
    verified_summary: dict[str, Any]
    label_policy: str = "Estimated (simulation), planned (approved targets), and verified (post-build measurements) are kept strictly separate."
