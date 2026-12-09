
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models import Notification, GymUser, AuditLog
from app.schemas.notification import (
    NotificationCreate,
    NotificationResponse,
)
from app.core.dependencies import get_current_user, get_current_gym_id
from app.core.permissions import Permission, require_permissions


router = APIRouter(
    prefix="/notifications",
    tags=["Notifications"],
)


@router.post(
    "/",
    response_model=NotificationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_notification(
    data: NotificationCreate,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(
        require_permissions(Permission.NOTIFICATIONS_CREATE)
    ),
):
    if data.user_id:
        gym_user = db.query(GymUser).filter(
            GymUser.user_id == data.user_id,
            GymUser.gym_id == gym_id,
        ).first()

        if not gym_user:
            raise HTTPException(
                status_code=404,
                detail="User not found in this gym",
            )

    notification = Notification(
        gym_id=gym_id,
        user_id=data.user_id,
        title=data.title,
        message=data.message,
        notification_type=data.notification_type,
    )

    db.add(notification)
    db.flush()

    audit_log = AuditLog(
        gym_id=gym_id,
        user_id=current_user["user"].id,
        action="NOTIFICATION_CREATED",
        entity_type="notification",
        entity_id=str(notification.id),
        description=f"Created notification: {notification.title}",
    )

    db.add(audit_log)

    db.commit()
    db.refresh(notification)

    return notification


@router.get(
    "/",
    response_model=list[NotificationResponse],
)
def get_notifications(
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(get_current_user),
):
    user_id = current_user["user"].id

    return db.query(Notification).filter(
        Notification.gym_id == gym_id,
        (
            (Notification.user_id == user_id)
            | (Notification.user_id.is_(None))
        ),
    ).order_by(
        Notification.created_at.desc()
    ).all()


@router.patch(
    "/{notification_id}/read",
    response_model=NotificationResponse,
)
def mark_notification_as_read(
    notification_id: UUID,
    db: Session = Depends(get_db),
    gym_id: UUID = Depends(get_current_gym_id),
    current_user: dict = Depends(get_current_user),
):
    user_id = current_user["user"].id

    notification = db.query(Notification).filter(
        Notification.id == notification_id,
        Notification.gym_id == gym_id,
        (
            (Notification.user_id == user_id)
            | (Notification.user_id.is_(None))
        ),
    ).first()

    if not notification:
        raise HTTPException(
            status_code=404,
            detail="Notification not found",
        )

    notification.is_read = True

    db.commit()
    db.refresh(notification)

    return notification
