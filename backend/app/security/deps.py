from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.models.auth import User
from app.security.jwt import decode_token

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "UNAUTHORIZED",
            "Authentication credentials were not provided.",
        )

    payload = decode_token(credentials.credentials, expected_type="access")
    user_id = str(payload.get("sub", ""))
    user = db.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active:
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "UNAUTHORIZED",
            "User account not found or inactive.",
        )
    return user


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    try:
        payload = decode_token(credentials.credentials, expected_type="access")
    except AppError:
        return None
    user_id = str(payload.get("sub", ""))
    user = db.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active:
        return None
    return user


def require_roles(*allowed_roles: str) -> Callable[..., User]:
    allowed = set(allowed_roles)

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role_name not in allowed:
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "FORBIDDEN",
                "You do not have permission to perform this action.",
                {"requiredRoles": sorted(allowed), "currentRole": current_user.role_name},
            )
        return current_user

    return _checker
