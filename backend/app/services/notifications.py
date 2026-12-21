from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.auth import Role, User
from app.models.participation import Notification


def notify_user(
    db: Session,
    *,
    user_id: str,
    notif_type: str,
    title: str,
    message: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
) -> Notification:
    notif = Notification(
        id=f"ntf-{uuid.uuid4().hex[:16]}",
        user_id=user_id,
        type=notif_type,
        title=title,
        message=message,
        entity_type=entity_type,
        entity_id=entity_id,
        is_read=False,
    )
    db.add(notif)
    return notif


def notify_role(
    db: Session,
    *,
    role_name: str,
    notif_type: str,
    title: str,
    message: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
) -> list[Notification]:
    users = db.scalars(
        select(User).join(Role, User.role_id == Role.id).where(Role.name == role_name, User.is_active.is_(True))
    ).all()
    created: list[Notification] = []
    for user in users:
        created.append(
            notify_user(
                db,
                user_id=user.id,
                notif_type=notif_type,
                title=title,
                message=message,
                entity_type=entity_type,
                entity_id=entity_id,
            )
        )
    return created
