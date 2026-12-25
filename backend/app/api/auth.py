import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request, status
from pydantic import Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.models.auth import RefreshToken, Role, User
from app.models.planning import Ward
from app.schemas.auth import (
    EMAIL_PATTERN,
    AuthSessionResponse,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    UserResponse,
)
from app.schemas.common import CamelModel
from app.security.deps import get_current_user
from app.security.jwt import create_access_token, create_refresh_token, decode_token, hash_token
from app.security.passwords import hash_password, verify_password
from app.security.rate_limit import limiter

router = APIRouter(prefix="/api/auth", tags=["auth"])


class SafeRegisterRequest(CamelModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=255, pattern=EMAIL_PATTERN)
    password: str = Field(min_length=8, max_length=128)
    ward_id: str | None = None
    phone_number: str | None = Field(default=None, max_length=32)
    # Accepted only to explicitly reject privilege escalation attempts with 403
    role: str | None = None


def _user_to_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role_name,  # type: ignore[arg-type]
        ward_id=user.ward_id,
    )


def _issue_session(db: Session, user: User, family_id: str | None = None) -> AuthSessionResponse:
    settings = get_settings()
    access_token, _, _ = create_access_token(user.id, user.role_name)
    refresh_token, jti, refresh_exp = create_refresh_token(user.id, user.role_name)
    db.add(
        RefreshToken(
            id=jti,
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            family_id=family_id or uuid.uuid4().hex,
            expires_at=refresh_exp,
        )
    )
    db.commit()
    return AuthSessionResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in_seconds=settings.access_token_expire_minutes * 60,
        user=_user_to_response(user),
    )


@router.post("/register", response_model=AuthSessionResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit(lambda: get_settings().rate_limit_auth)
def register(
    request: Request,
    payload: SafeRegisterRequest,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    if payload.role is not None and payload.role.strip().lower() != "resident":
        raise AppError(
            status.HTTP_403_FORBIDDEN,
            "PRIVILEGED_ROLE_FORBIDDEN",
            "Self-registration can only create resident accounts.",
            {"requestedRole": payload.role},
        )

    normalized_email = str(payload.email).strip().lower()
    if db.scalar(select(User.id).where(User.email == normalized_email)):
        raise AppError(
            status.HTTP_409_CONFLICT,
            "EMAIL_ALREADY_REGISTERED",
            "An account with this email already exists.",
        )

    if payload.ward_id:
        ward = db.scalar(select(Ward.id).where(Ward.id == payload.ward_id))
        if ward is None:
            raise AppError(status.HTTP_404_NOT_FOUND, "WARD_NOT_FOUND", f"Ward '{payload.ward_id}' not found.")

    if payload.phone_number:
        if db.scalar(select(User.id).where(User.phone_number == payload.phone_number.strip())):
            raise AppError(
                status.HTTP_409_CONFLICT,
                "PHONE_ALREADY_REGISTERED",
                "An account with this phone number already exists.",
            )

    resident_role = db.scalar(select(Role).where(Role.name == "resident"))
    if resident_role is None:
        resident_role = Role(id="resident", name="resident", description="Ward resident participant")
        db.add(resident_role)
        db.flush()

    user = User(
        id=f"user-{uuid.uuid4().hex[:16]}",
        name=payload.name.strip(),
        email=normalized_email,
        password_hash=hash_password(payload.password),
        role_id=resident_role.id,
        ward_id=payload.ward_id,
        phone_number=payload.phone_number.strip() if payload.phone_number else None,
        is_active=True,
        is_synthetic=False,
    )
    db.add(user)
    db.flush()
    db.refresh(user)
    return _issue_session(db, user)


@router.post("/login", response_model=AuthSessionResponse)
@limiter.limit(lambda: get_settings().rate_limit_auth)
def login(
    request: Request,
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    normalized_email = str(payload.email).strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "INVALID_CREDENTIALS",
            "Invalid email or password.",
        )
    return _issue_session(db, user)


@router.post("/refresh", response_model=AuthSessionResponse)
@limiter.limit(lambda: get_settings().rate_limit_auth)
def refresh_tokens(
    request: Request,
    payload: RefreshTokenRequest,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    claims = decode_token(payload.refresh_token, expected_type="refresh")
    token_digest = hash_token(payload.refresh_token)
    now = datetime.now(UTC)

    stored = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_digest).with_for_update())
    if stored is None:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "INVALID_REFRESH_TOKEN", "Refresh token is not recognized.")

    # Reuse detection: revoke entire token family if a rotated/revoked token is replayed
    if stored.revoked_at is not None:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == stored.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()
        raise AppError(
            status.HTTP_401_UNAUTHORIZED,
            "REFRESH_TOKEN_REUSED",
            "Refresh token has already been rotated or revoked. Please log in again.",
        )

    exp = stored.expires_at if stored.expires_at.tzinfo else stored.expires_at.replace(tzinfo=UTC)
    if exp < now:
        stored.revoked_at = now
        db.commit()
        raise AppError(status.HTTP_401_UNAUTHORIZED, "TOKEN_EXPIRED", "Refresh token has expired.")

    user = db.scalar(select(User).where(User.id == str(claims["sub"])))
    if user is None or not user.is_active:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "UNAUTHORIZED", "User account is inactive or missing.")

    settings = get_settings()
    new_access, _, _ = create_access_token(user.id, user.role_name)
    new_refresh, new_jti, new_exp = create_refresh_token(user.id, user.role_name)
    stored.revoked_at = now
    stored.replaced_by_id = new_jti
    db.add(
        RefreshToken(
            id=new_jti,
            user_id=user.id,
            token_hash=hash_token(new_refresh),
            family_id=stored.family_id,
            expires_at=new_exp,
        )
    )
    db.commit()
    return AuthSessionResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        token_type="bearer",
        expires_in_seconds=settings.access_token_expire_minutes * 60,
        user=_user_to_response(user),
    )


@router.post("/logout", status_code=status.HTTP_200_OK)
def logout(
    payload: LogoutRequest,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    token_digest = hash_token(payload.refresh_token)
    stored = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_digest))
    if stored is not None and stored.revoked_at is None:
        now = datetime.now(UTC)
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == stored.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()
    return {"status": "logged_out"}


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return _user_to_response(current_user)
