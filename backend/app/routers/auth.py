from __future__ import annotations

import uuid
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.auth import create_access_token, get_current_user, hash_password, verify_password
from backend.app.schemas import LoginRequest, RegisterRequest
from backend.app.store import store

router = APIRouter(prefix="/api/auth", tags=["Auth"])


@router.post("/login")
def login(req: LoginRequest) -> Dict[str, Any]:
    email = req.email.strip().lower()
    user = store.users.get(email)
    if not user or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    token = create_access_token(user)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user["id"], "name": user["name"], "email": user["email"], "role": user["role"]},
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(req: RegisterRequest) -> Dict[str, Any]:
    email = req.email.strip().lower()
    if email in store.users:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Account already exists.")
    user = {
        "id": f"u-{uuid.uuid4().hex[:8]}",
        "name": req.name.strip(),
        "email": email,
        "role": req.role,
        "password_hash": hash_password(req.password),
    }
    store.users[email] = user
    return {
        "access_token": create_access_token(user),
        "token_type": "bearer",
        "user": {"id": user["id"], "name": user["name"], "email": user["email"], "role": user["role"]},
    }


@router.get("/me")
def me(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
    return {
        "id": user["sub"],
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
        "credits_used": store.get_user_credits_used(user["sub"]),
        "credits_total": int(store.rubric["anti_gaming"]["credits_per_resident_per_round"]),
    }
