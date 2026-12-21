from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.common import CamelModel

UserRole = Literal["resident", "municipal", "analyst", "youth_council"]
PublicRegisterRole = Literal["resident"]
# Permits .local synthetic demo accounts (e.g. resident@wardwise.local) while enforcing basic email format.
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class UserResponse(CamelModel):
    id: str = Field(examples=["user-res-01"])
    name: str = Field(examples=["Anitha K."])
    email: str = Field(pattern=EMAIL_PATTERN, examples=["resident@wardwise.local"])
    role: UserRole = Field(examples=["resident"])
    ward_id: str | None = Field(default=None, examples=["ward-01"])


class AuthSessionResponse(CamelModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in_seconds: int
    user: UserResponse


class LoginRequest(CamelModel):
    email: str = Field(min_length=5, max_length=255, pattern=EMAIL_PATTERN)
    password: str = Field(min_length=1, max_length=128)


class RegisterRequest(CamelModel):
    """Public registration always assigns the least-privileged 'resident' role server-side."""

    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=255, pattern=EMAIL_PATTERN)
    password: str = Field(min_length=8, max_length=128)
    ward_id: str | None = None
    phone_number: str | None = Field(default=None, max_length=32)


class RefreshTokenRequest(CamelModel):
    refresh_token: str = Field(min_length=10)


class LogoutRequest(CamelModel):
    refresh_token: str = Field(min_length=10)
