"""Localized notifications endpoints."""

from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_language, require_permission
from app.i18n.translator import translator
from app.models.user import User
from app.schemas.common import ApiResponse, PaginatedData, PaginationMeta
from app.schemas.platform import NotificationResponse
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get(
    "",
    response_model=ApiResponse[PaginatedData[NotificationResponse]],
    summary="List notifications for current user",
)
def list_notifications(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    unread_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("notifications:read")),
) -> ApiResponse[PaginatedData[NotificationResponse]]:
    rows, total = NotificationService(db).list_for_user(
        user_id=user.id, page=page, page_size=page_size, unread_only=unread_only
    )
    items = [
        NotificationResponse(
            id=n.id,
            user_id=n.user_id,
            notification_type=n.notification_type,
            message_key=n.message_key,
            message_parameters=n.message_parameters,
            message=translator.translate(
                n.message_key, language=language, params=n.message_parameters
            ),
            is_read=n.is_read,
            created_at=n.created_at,
        )
        for n in rows
    ]
    return ApiResponse(
        success=True,
        code="NOTIFICATIONS_LISTED",
        message=translator.translate("notification.listed", language=language),
        data=PaginatedData(
            items=items,
            pagination=PaginationMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=math.ceil(total / page_size) if total > 0 else 0,
            ),
        ),
    )


@router.get(
    "/unread-count",
    response_model=ApiResponse[dict[str, int]],
    summary="Get unread notification count",
)
def unread_count(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("notifications:read")),
) -> ApiResponse[dict[str, int]]:
    count = NotificationService(db).unread_count(user.id)
    return ApiResponse(
        success=True,
        code="UNREAD_COUNT_RETRIEVED",
        message=translator.translate("notification.listed", language=language),
        data={"unread_count": count},
    )


@router.post(
    "/{notification_id}/read",
    response_model=ApiResponse[dict[str, bool]],
    summary="Mark single notification as read",
)
def mark_read(
    notification_id: uuid.UUID,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("notifications:read")),
) -> ApiResponse[dict[str, bool]]:
    NotificationService(db).mark_read(user_id=user.id, notification_id=notification_id)
    return ApiResponse(
        success=True,
        code="NOTIFICATION_READ",
        message=translator.translate("notification.marked_read", language=language),
        data={"is_read": True},
    )


@router.post(
    "/read-all",
    response_model=ApiResponse[dict[str, int]],
    summary="Mark all notifications as read",
)
def mark_all_read(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("notifications:read")),
) -> ApiResponse[dict[str, int]]:
    updated = NotificationService(db).mark_all_read(user.id)
    return ApiResponse(
        success=True,
        code="NOTIFICATIONS_READ_ALL",
        message=translator.translate("notification.marked_all_read", language=language),
        data={"updated_count": updated},
    )
