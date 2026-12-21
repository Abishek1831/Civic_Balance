from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

T = TypeVar("T")


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class ApiErrorResponse(CamelModel):
    code: str = Field(examples=["PLAN_GATE_FAILED"])
    message: str = Field(examples=["Add at least one intervention before submitting."])
    details: dict[str, Any] = Field(default_factory=dict)


class PaginatedResponse(CamelModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int
