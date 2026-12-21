import math
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.models.auth import User
from app.models.participation import Comment, Notification, SmsSimulatorLog
from app.models.planning import Plan
from app.schemas.governance import (
    CommentCreateRequest,
    CommentRecord,
    NotificationRecord,
    SmsSimulateRequest,
    SmsSimulateResponse,
)
from app.security.deps import get_current_user, require_roles
from app.security.rate_limit import limiter
from app.services.voting import cast_quadratic_endorsement

router = APIRouter(prefix="/api", tags=["notifications-comments-sms"])


# ---- Notifications ----


@router.get("/notifications", response_model=list[NotificationRecord])
def list_notifications(
    response: Response,
    unread_only: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationRecord]:
    stmt = select(Notification).where(Notification.user_id == current_user.id).order_by(Notification.created_at.desc())
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    rows = db.scalars(stmt).all()
    total = len(rows)
    total_pages = max(1, math.ceil(total / page_size))
    offset = (page - 1) * page_size
    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Page"] = str(page)
    response.headers["X-Page-Size"] = str(page_size)
    response.headers["X-Total-Pages"] = str(total_pages)
    return [
        NotificationRecord(
            id=n.id,
            type=n.type,
            title=n.title,
            message=n.message,
            entity_type=n.entity_type,
            entity_id=n.entity_id,
            is_read=bool(n.is_read),
            read_at=n.read_at,
            created_at=n.created_at,
        )
        for n in rows[offset : offset + page_size]
    ]


@router.patch("/notifications/{notification_id}/read", response_model=NotificationRecord)
def mark_notification_read(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationRecord:
    notif = db.scalar(select(Notification).where(Notification.id == notification_id))
    if notif is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "NOTIFICATION_NOT_FOUND", "Notification not found.")
    if notif.user_id != current_user.id:
        raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Cannot modify another user's notification.")
    notif.is_read = True
    notif.read_at = datetime.now(UTC)
    db.commit()
    db.refresh(notif)
    return NotificationRecord(
        id=notif.id,
        type=notif.type,
        title=notif.title,
        message=notif.message,
        entity_type=notif.entity_type,
        entity_id=notif.entity_id,
        is_read=True,
        read_at=notif.read_at,
        created_at=notif.created_at,
    )


@router.post("/notifications/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    now = datetime.now(UTC)
    result = db.execute(
        update(Notification)
        .where(Notification.user_id == current_user.id, Notification.is_read.is_(False))
        .values(is_read=True, read_at=now)
    )
    db.commit()
    return {"markedRead": int(result.rowcount or 0)}


# ---- Comments (Tamil + English Unicode supported) ----


@router.post("/plans/{plan_id}/comments", response_model=CommentRecord, status_code=status.HTTP_201_CREATED)
def add_comment(
    plan_id: str,
    payload: CommentCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CommentRecord:
    plan = db.scalar(select(Plan).where(Plan.id == plan_id))
    if plan is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PLAN_NOT_FOUND", f"Plan '{plan_id}' not found.")
    if plan.status == "draft" and plan.owner_id != current_user.id:
        raise AppError(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Cannot comment on another user's draft plan.")

    cleaned = payload.body.strip()
    if not cleaned:
        raise AppError(status.HTTP_422_UNPROCESSABLE_CONTENT, "EMPTY_COMMENT", "Comment body cannot be empty.")

    if payload.parent_id:
        parent = db.scalar(select(Comment).where(Comment.id == payload.parent_id, Comment.plan_id == plan_id))
        if parent is None:
            raise AppError(status.HTTP_404_NOT_FOUND, "PARENT_COMMENT_NOT_FOUND", "Parent comment not found.")

    comment = Comment(
        id=f"cmt-{uuid.uuid4().hex[:14]}",
        plan_id=plan.id,
        user_id=current_user.id,
        author_name=current_user.name,
        language=payload.language,
        body=cleaned,
        parent_id=payload.parent_id,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return CommentRecord(
        id=comment.id,
        plan_id=comment.plan_id,
        user_id=comment.user_id,
        author_name=comment.author_name,
        language=comment.language,  # type: ignore[arg-type]
        body=comment.body,
        parent_id=comment.parent_id,
        created_at=comment.created_at,
        updated_at=comment.updated_at,
    )


@router.get("/plans/{plan_id}/comments", response_model=list[CommentRecord])
def list_comments(
    plan_id: str,
    response: Response,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[CommentRecord]:
    plan = db.scalar(select(Plan).where(Plan.id == plan_id))
    if plan is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "PLAN_NOT_FOUND", f"Plan '{plan_id}' not found.")
    rows = db.scalars(select(Comment).where(Comment.plan_id == plan_id).order_by(Comment.created_at.asc())).all()
    total = len(rows)
    total_pages = max(1, math.ceil(total / page_size))
    offset = (page - 1) * page_size
    response.headers["X-Total-Count"] = str(total)
    response.headers["X-Page"] = str(page)
    response.headers["X-Page-Size"] = str(page_size)
    response.headers["X-Total-Pages"] = str(total_pages)
    return [
        CommentRecord(
            id=c.id,
            plan_id=c.plan_id,
            user_id=c.user_id,
            author_name=c.author_name,
            language=c.language,  # type: ignore[arg-type]
            body=c.body,
            parent_id=c.parent_id,
            created_at=c.created_at,
            updated_at=c.updated_at,
        )
        for c in rows[offset : offset + page_size]
    ]


@router.delete("/comments/{comment_id}", status_code=status.HTTP_200_OK)
def delete_comment(
    comment_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    comment = db.scalar(select(Comment).where(Comment.id == comment_id))
    if comment is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "COMMENT_NOT_FOUND", "Comment not found.")
    if comment.user_id != current_user.id and current_user.role_name != "municipal":
        raise AppError(
            status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Only the author or a municipal officer can delete this comment."
        )
    db.delete(comment)
    db.commit()
    return {"status": "deleted", "id": comment_id}


# ---- SMS Simulator (explicitly labeled simulated; no real telecom/IVR) ----


@router.post("/sms/simulate", response_model=SmsSimulateResponse)
@limiter.limit(lambda: get_settings().rate_limit_default)
def simulate_sms(
    request: Request,
    payload: SmsSimulateRequest,
    db: Session = Depends(get_db),
) -> SmsSimulateResponse:
    phone = payload.phone_number.strip()
    raw = payload.message.strip()
    parts = raw.split()
    cmd = parts[0].upper() if parts else "UNKNOWN"
    user = db.scalar(select(User).where(User.phone_number == phone, User.is_active.is_(True)))

    parsed: dict[str, object] = {"rawTokens": parts}
    reply = ""
    log_status = "processed"
    recorded_cmd = cmd if cmd in ("STATUS", "REPORT", "ENDORSE") else "UNKNOWN"

    if recorded_cmd == "STATUS":
        if len(parts) < 2:
            log_status = "rejected"
            reply = "[SIMULATED] Usage: STATUS <plan_id>"
        else:
            target_id = parts[1]
            parsed["planId"] = target_id
            plan = db.scalar(select(Plan).where(Plan.id == target_id))
            if plan is None or plan.status == "draft":
                log_status = "rejected"
                reply = f"[SIMULATED] Plan '{target_id}' was not found."
            else:
                reply = (
                    f"[SIMULATED] Plan '{plan.title}' ({plan.ward_id}) status: "
                    f"{plan.status}, support votes: {plan.support_votes}."
                )
    elif recorded_cmd == "REPORT":
        if len(parts) < 3:
            log_status = "rejected"
            reply = "[SIMULATED] Usage: REPORT <ward_id> <issue description>"
        else:
            ward_id = parts[1]
            issue_text = " ".join(parts[2:])
            parsed.update({"wardId": ward_id, "issue": issue_text})
            reply = (
                f"[SIMULATED] Issue report logged for {ward_id}: '{issue_text[:80]}'. "
                "No real municipal SMS gateway is connected."
            )
    elif recorded_cmd == "ENDORSE":
        if user is None:
            log_status = "rejected"
            reply = (
                "[SIMULATED] Phone number is not registered to an eligible account. " "Register first to endorse plans."
            )
        elif len(parts) < 3:
            log_status = "rejected"
            reply = "[SIMULATED] Usage: ENDORSE <plan_id> <votes>"
        else:
            plan_id = parts[1]
            try:
                votes = int(parts[2])
            except ValueError:
                votes = -1
            parsed.update({"planId": plan_id, "votes": votes})
            if votes <= 0:
                log_status = "rejected"
                reply = "[SIMULATED] Votes must be a positive whole number."
            else:
                idem_key = payload.idempotency_key or f"sms:{phone}:{plan_id}:{votes}:{uuid.uuid4().hex[:8]}"
                try:
                    res = cast_quadratic_endorsement(
                        db,
                        user=user,
                        plan_id=plan_id,
                        votes=votes,
                        idempotency_key=idem_key,
                        channel="sms_simulator",
                    )
                    reply = (
                        f"[SIMULATED] Endorsed {plan_id} with {votes} vote(s) "
                        f"(cost {res['credit_cost']} credits; {res['credits_remaining']} left)."
                    )
                except AppError as exc:
                    log_status = "rejected"
                    reply = f"[SIMULATED] Rejected: {exc.message}"
    else:
        log_status = "rejected"
        reply = "[SIMULATED] Unknown command. Supported commands: STATUS, REPORT, ENDORSE."

    log = SmsSimulatorLog(
        id=f"sms-{uuid.uuid4().hex[:14]}",
        phone_number=phone,
        user_id=user.id if user else None,
        command=recorded_cmd,
        raw_message=raw,
        parsed_payload=parsed,
        reply_message=reply,
        status=log_status,
        is_simulated=True,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return SmsSimulateResponse(
        log_id=log.id,
        command=recorded_cmd,  # type: ignore[arg-type]
        status=log_status,  # type: ignore[arg-type]
        reply_message=reply,
        parsed_payload=parsed,
        is_simulated=True,
        created_at=log.created_at,
    )


@router.get("/sms/logs")
def list_sms_logs(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_roles("municipal", "analyst")),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    logs = db.scalars(select(SmsSimulatorLog).order_by(SmsSimulatorLog.created_at.desc()).limit(limit)).all()
    return [
        {
            "id": log.id,
            "command": log.command,
            "rawMessage": log.raw_message,
            "replyMessage": log.reply_message,
            "status": log.status,
            "isSimulated": True,
            "createdAt": log.created_at.isoformat(),
        }
        for log in logs
    ]
