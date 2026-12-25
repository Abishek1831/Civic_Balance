from __future__ import annotations

from typing import List, Literal, Optional
from pydantic import BaseModel, Field


UserRole = Literal["resident", "municipal", "analyst", "youth_council"]
BudgetPool = Literal["municipal", "csr"]
PlanStatus = Literal[
    "draft", "submitted", "under_review", "verified", "selected",
    "approved", "in_progress", "completed", "deferred", "rejected"
]
DecisionAction = Literal["approve", "reject", "defer"]


class PlacementInput(BaseModel):
    type: str
    x: int = Field(..., ge=0)
    y: int = Field(..., ge=0)


class PlanCreateRequest(BaseModel):
    ward_id: str
    title: str = Field(..., min_length=3, max_length=120)
    description: str = ""
    budget_pool: BudgetPool = "municipal"
    placements: List[PlacementInput] = Field(default_factory=list)


class PlanValidateRequest(BaseModel):
    ward_id: str
    title: str = "Draft Plan"
    budget_pool: BudgetPool = "municipal"
    placements: List[PlacementInput] = Field(default_factory=list)


class PlanInlineEvaluateRequest(BaseModel):
    placements: Optional[List[PlacementInput]] = None
    event: Optional[str] = None


class PlanUpdateRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    placements: Optional[List[PlacementInput]] = None


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    email: str
    password: str = Field(..., min_length=6)
    role: UserRole = "resident"


class EndorseRequest(BaseModel):
    votes: int = Field(..., ge=1, le=5)


class CommentCreateRequest(BaseModel):
    text: str = Field(..., min_length=2, max_length=1000)
    language: Literal["en", "ta", "mixed"] = "en"


class OptimizeRequest(BaseModel):
    budget_inr: int = Field(5_000_000, ge=0)
    min_high_need_wards: int = Field(2, ge=0, le=5)


class DecisionRequest(BaseModel):
    plan_id: str
    action: DecisionAction
    reason: str = Field(..., min_length=5, max_length=1000)
    scenario: str = "C_balanced"


class CouncilRecommendationRequest(BaseModel):
    plan_id: str
    stance: Literal["endorse", "modify", "flag_risk"]
    climate_rationale: str = Field(..., min_length=5, max_length=1000)


class CouncilResponseRequest(BaseModel):
    status: Literal["accepted", "partially_accepted", "declined"]
    response_text: str = Field(..., min_length=5, max_length=1000)


class SmsSimulateRequest(BaseModel):
    phone_masked: str = Field(..., min_length=4, max_length=20)
    message: str = Field(..., min_length=2, max_length=320)


class MilestoneUpdateRequest(BaseModel):
    progress_pct: int = Field(..., ge=0, le=100)
    actual_spend_inr: Optional[int] = Field(None, ge=0)
    verified_outcome: Optional[str] = None
    status: Optional[Literal["pending", "in_progress", "completed"]] = None
