from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.auth import User
from app.models.participation import Endorsement, VoiceCreditTransaction, VotingRound
from app.schemas.governance import (
    EndorseRequest,
    EndorseResponse,
    VotingCreditsResponse,
    VotingRoundResponse,
)
from app.security.deps import get_current_user
from app.services.voting import (
    cast_quadratic_endorsement,
    get_active_voting_round,
    get_user_credit_balance,
)

router = APIRouter(prefix="/api", tags=["voting"])


@router.get("/voting/rounds", response_model=list[VotingRoundResponse])
def list_voting_rounds(db: Session = Depends(get_db)) -> list[VotingRoundResponse]:
    rounds = db.scalars(select(VotingRound).order_by(VotingRound.starts_at.desc())).all()
    return [
        VotingRoundResponse(
            id=r.id,
            code=r.code,
            name=r.name,
            status=r.status,  # type: ignore[arg-type]
            credits_per_resident=int(r.credits_per_resident),
            per_plan_vote_cap=int(r.per_plan_vote_cap),
            starts_at=r.starts_at,
            ends_at=r.ends_at,
            is_synthetic=bool(r.is_synthetic),
        )
        for r in rounds
    ]


@router.get("/voting/credits", response_model=VotingCreditsResponse)
def get_my_voting_credits(
    round_id: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> VotingCreditsResponse:
    vround = get_active_voting_round(db, round_id)
    spent, remaining = get_user_credit_balance(db, vround, current_user.id)

    endorsements = db.scalars(
        select(Endorsement)
        .where(Endorsement.round_id == vround.id, Endorsement.user_id == current_user.id)
        .order_by(Endorsement.created_at.desc())
    ).all()
    txs = db.scalars(
        select(VoiceCreditTransaction)
        .where(VoiceCreditTransaction.round_id == vround.id, VoiceCreditTransaction.user_id == current_user.id)
        .order_by(VoiceCreditTransaction.created_at.desc())
    ).all()

    return VotingCreditsResponse(
        round_id=vround.id,
        round_code=vround.code,
        credits_allocated=int(vround.credits_per_resident),
        credits_spent=spent,
        credits_remaining=remaining,
        per_plan_vote_cap=int(vround.per_plan_vote_cap),
        endorsements=[
            {
                "id": e.id,
                "planId": e.plan_id,
                "votes": int(e.votes),
                "creditCost": int(e.credit_cost),
                "channel": e.channel,
                "createdAt": e.created_at.isoformat(),
            }
            for e in endorsements
        ],
        transactions=[
            {
                "id": tx.id,
                "txType": tx.tx_type,
                "planId": tx.plan_id,
                "creditDelta": int(tx.credit_delta),
                "balanceAfter": int(tx.balance_after),
                "reason": tx.reason,
                "createdAt": tx.created_at.isoformat(),
            }
            for tx in txs
        ],
    )


@router.post("/plans/{plan_id}/endorse", response_model=EndorseResponse, status_code=status.HTTP_201_CREATED)
def endorse_plan(
    plan_id: str,
    payload: EndorseRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EndorseResponse:
    result = cast_quadratic_endorsement(
        db,
        user=current_user,
        plan_id=plan_id,
        votes=payload.votes,
        idempotency_key=payload.idempotency_key.strip(),
        round_id=payload.round_id,
        channel="web",
    )
    return EndorseResponse.model_validate(result)
