from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.locking import dialect_write_guard
from app.models.auth import User
from app.models.participation import Endorsement, VoiceCreditTransaction, VotingRound
from app.models.planning import Plan


def get_active_voting_round(db: Session, round_id: str | None = None) -> VotingRound:
    if round_id:
        vround = db.scalar(select(VotingRound).where(VotingRound.id == round_id))
        if vround is None:
            raise AppError(status.HTTP_404_NOT_FOUND, "ROUND_NOT_FOUND", f"Voting round '{round_id}' not found.")
        return vround

    vround = db.scalar(
        select(VotingRound).where(VotingRound.status == "active").order_by(VotingRound.created_at.desc())
    )
    if vround is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "NO_ACTIVE_ROUND", "No active voting round exists.")
    return vround


def get_user_credit_balance(db: Session, round_obj: VotingRound, user_id: str) -> tuple[int, int]:
    """Return (credits_spent, credits_remaining)."""
    has_grant = db.scalar(
        select(VoiceCreditTransaction.id).where(
            VoiceCreditTransaction.round_id == round_obj.id,
            VoiceCreditTransaction.user_id == user_id,
            VoiceCreditTransaction.tx_type == "grant",
        )
    )
    if not has_grant:
        return 0, int(round_obj.credits_per_resident)

    latest_tx = db.scalar(
        select(VoiceCreditTransaction)
        .where(
            VoiceCreditTransaction.round_id == round_obj.id,
            VoiceCreditTransaction.user_id == user_id,
        )
        .order_by(VoiceCreditTransaction.created_at.desc(), VoiceCreditTransaction.id.desc())
    )
    remaining = int(latest_tx.balance_after) if latest_tx else int(round_obj.credits_per_resident)
    spent = max(0, int(round_obj.credits_per_resident) - remaining)
    return spent, remaining


def cast_quadratic_endorsement(
    db: Session,
    *,
    user: User,
    plan_id: str,
    votes: int,
    idempotency_key: str,
    round_id: str | None = None,
    channel: str = "web",
) -> dict[str, object]:
    if not isinstance(votes, int) or isinstance(votes, bool) or votes <= 0:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "INVALID_VOTES",
            "Votes must be a positive whole integer.",
        )

    vround = get_active_voting_round(db, round_id)
    now = datetime.now(UTC)
    if vround.status != "active":
        raise AppError(status.HTTP_409_CONFLICT, "ROUND_CLOSED", "This voting round is not active.")
    starts = vround.starts_at if vround.starts_at.tzinfo else vround.starts_at.replace(tzinfo=UTC)
    ends = vround.ends_at if vround.ends_at.tzinfo else vround.ends_at.replace(tzinfo=UTC)
    if now < starts or now > ends:
        raise AppError(status.HTTP_409_CONFLICT, "ROUND_OUTSIDE_WINDOW", "Voting round is outside its open window.")

    with dialect_write_guard(db):
        # Safe idempotency replay before acquiring locks
        existing_idem = db.scalar(select(Endorsement).where(Endorsement.idempotency_key == idempotency_key))
        if existing_idem is not None:
            if existing_idem.user_id != user.id or existing_idem.plan_id != plan_id:
                raise AppError(
                    status.HTTP_409_CONFLICT,
                    "IDEMPOTENCY_KEY_REUSED",
                    "Idempotency key was already used for a different endorsement.",
                )
            plan_existing = db.scalar(select(Plan).where(Plan.id == plan_id))
            _, rem = get_user_credit_balance(db, vround, user.id)
            return {
                "endorsement_id": existing_idem.id,
                "round_id": existing_idem.round_id,
                "plan_id": existing_idem.plan_id,
                "votes": int(existing_idem.votes),
                "credit_cost": int(existing_idem.credit_cost),
                "credits_remaining": rem,
                "plan_total_support_votes": int(plan_existing.support_votes if plan_existing else 0),
                "idempotent_replay": True,
            }

        if votes > int(vround.per_plan_vote_cap):
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "VOTE_CAP_EXCEEDED",
                f"Maximum {vround.per_plan_vote_cap} votes allowed per plan in this round.",
                {"requestedVotes": votes, "perPlanVoteCap": int(vround.per_plan_vote_cap)},
            )

        # Lock User row FIRST, then Plan row (deterministic order prevents deadlocks & serializes first votes).
        # Select User.id (not User entity) to avoid PostgreSQL error on lazy="joined" outer join with FOR UPDATE.
        db.scalar(select(User.id).where(User.id == user.id).with_for_update())
        plan = db.scalar(select(Plan).where(Plan.id == plan_id).with_for_update())
        if plan is None:
            raise AppError(status.HTTP_404_NOT_FOUND, "PLAN_NOT_FOUND", f"Plan '{plan_id}' was not found.")
        if plan.status == "draft":
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "PLAN_NOT_ELIGIBLE",
                "Draft plans cannot receive public endorsements.",
            )

        # Re-check duplicate ballot inside lock
        dup = db.scalar(
            select(Endorsement).where(
                Endorsement.round_id == vround.id,
                Endorsement.user_id == user.id,
                Endorsement.plan_id == plan.id,
            )
        )
        if dup is not None:
            raise AppError(
                status.HTTP_409_CONFLICT,
                "DUPLICATE_BALLOT",
                "You have already endorsed this plan in the current voting round.",
            )

        credit_cost = votes * votes  # Quadratic voting formula: Cost = votes^2

        # Ensure initial grant row exists for complete auditable ledger
        has_grant = db.scalar(
            select(VoiceCreditTransaction.id).where(
                VoiceCreditTransaction.round_id == vround.id,
                VoiceCreditTransaction.user_id == user.id,
                VoiceCreditTransaction.tx_type == "grant",
            )
        )
        if not has_grant:
            grant_tx = VoiceCreditTransaction(
                id=f"ctx-{uuid.uuid4().hex[:16]}",
                round_id=vround.id,
                user_id=user.id,
                tx_type="grant",
                credit_delta=int(vround.credits_per_resident),
                balance_after=int(vround.credits_per_resident),
                reason=f"Initial round allocation for {vround.code}",
                idempotency_key=f"grant:{vround.id}:{user.id}",
            )
            db.add(grant_tx)
            db.flush()
            current_balance = int(vround.credits_per_resident)
        else:
            sum_delta = db.scalar(
                select(func.coalesce(func.sum(VoiceCreditTransaction.credit_delta), 0)).where(
                    VoiceCreditTransaction.round_id == vround.id,
                    VoiceCreditTransaction.user_id == user.id,
                )
            )
            current_balance = int(sum_delta or 0)

        if current_balance < credit_cost:
            db.rollback()
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "INSUFFICIENT_CREDITS",
                f"Casting {votes} votes costs {credit_cost} credits, but only {current_balance} remain.",
                {
                    "requestedVotes": votes,
                    "creditCost": credit_cost,
                    "creditsRemaining": current_balance,
                },
            )

        new_balance = current_balance - credit_cost
        endorsement = Endorsement(
            id=f"end-{uuid.uuid4().hex[:16]}",
            round_id=vround.id,
            user_id=user.id,
            plan_id=plan.id,
            votes=votes,
            credit_cost=credit_cost,
            channel=channel,
            idempotency_key=idempotency_key,
        )
        db.add(endorsement)
        db.flush()

        debit_tx = VoiceCreditTransaction(
            id=f"ctx-{uuid.uuid4().hex[:16]}",
            round_id=vround.id,
            user_id=user.id,
            plan_id=plan.id,
            endorsement_id=endorsement.id,
            tx_type="endorse",
            credit_delta=-credit_cost,
            balance_after=new_balance,
            reason=f"Quadratic endorsement ({votes}^2 = {credit_cost} credits) on {plan.id}",
            idempotency_key=f"debit:{idempotency_key}",
        )
        db.add(debit_tx)
        plan.support_votes = int(plan.support_votes) + votes

        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise AppError(
                status.HTTP_409_CONFLICT,
                "DUPLICATE_BALLOT",
                "Endorsement conflicted with an existing ballot or idempotency key.",
            ) from exc

        db.refresh(plan)
        return {
            "endorsement_id": endorsement.id,
            "round_id": vround.id,
            "plan_id": plan.id,
            "votes": votes,
            "credit_cost": credit_cost,
            "credits_remaining": new_balance,
            "plan_total_support_votes": int(plan.support_votes),
            "idempotent_replay": False,
        }
