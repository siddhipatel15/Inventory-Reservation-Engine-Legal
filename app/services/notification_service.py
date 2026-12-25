"""Threshold and lifecycle notification service with deduplication and i18n keys."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import NotificationNotFound
from app.models.enums import NotificationType, UserRole
from app.models.inventory import Inventory
from app.models.notification import Notification
from app.models.user import User


class NotificationService:
    """Creates deduplicated localized notifications and manages read state."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def notify_user(
        self,
        *,
        user_id: uuid.UUID,
        notification_type: NotificationType | str,
        message_key: str,
        message_parameters: dict[str, Any] | None = None,
        dedup_key: str | None = None,
    ) -> Notification | None:
        """Create a notification unless an unread notification with dedup_key already exists."""
        if dedup_key:
            exists = self.db.execute(
                select(Notification.id).where(
                    Notification.user_id == user_id,
                    Notification.dedup_key == dedup_key,
                    Notification.is_read.is_(False),
                )
            ).first()
            if exists is not None:
                return None

        notif = Notification(
            user_id=user_id,
            notification_type=(
                notification_type.value
                if isinstance(notification_type, NotificationType)
                else str(notification_type)
            ),
            message_key=message_key,
            message_parameters=message_parameters or {},
            dedup_key=dedup_key,
            is_read=False,
        )
        self.db.add(notif)
        self.db.flush()
        return notif

    def notify_managers(
        self,
        *,
        notification_type: NotificationType | str,
        message_key: str,
        message_parameters: dict[str, Any] | None = None,
        dedup_key: str | None = None,
    ) -> int:
        """Notify all active administrators and inventory managers."""
        recipients = list(
            self.db.execute(
                select(User.id).where(
                    User.is_active.is_(True),
                    User.role.in_([UserRole.ADMIN.value, UserRole.INVENTORY_MANAGER.value]),
                )
            )
            .scalars()
            .all()
        )
        created = 0
        for uid in recipients:
            if (
                self.notify_user(
                    user_id=uid,
                    notification_type=notification_type,
                    message_key=message_key,
                    message_parameters=message_parameters,
                    dedup_key=dedup_key,
                )
                is not None
            ):
                created += 1
        return created

    def check_and_notify_stock_level(self, item: Inventory) -> str | None:
        """Emit low-stock / out-of-stock notification when crossing threshold."""
        available = item.total_stock - item.reserved_stock
        if available <= 0:
            self.notify_managers(
                notification_type=NotificationType.OUT_OF_STOCK,
                message_key="notification.out_of_stock",
                message_parameters={"sku": item.sku, "name": item.name},
                dedup_key=f"out_of_stock:{item.id}",
            )
            return NotificationType.OUT_OF_STOCK.value
        if available <= item.low_stock_threshold:
            self.notify_managers(
                notification_type=NotificationType.LOW_STOCK,
                message_key="notification.low_stock",
                message_parameters={
                    "sku": item.sku,
                    "name": item.name,
                    "available": available,
                    "threshold": item.low_stock_threshold,
                },
                dedup_key=f"low_stock:{item.id}",
            )
            return NotificationType.LOW_STOCK.value
        return None

    def list_for_user(
        self,
        *,
        user_id: uuid.UUID,
        page: int = 1,
        page_size: int = 20,
        unread_only: bool = False,
    ) -> tuple[list[Notification], int]:
        filters = [Notification.user_id == user_id]
        if unread_only:
            filters.append(Notification.is_read.is_(False))

        total = int(
            self.db.execute(select(func.count(Notification.id)).where(*filters)).scalar_one()
        )
        stmt = (
            select(Notification)
            .where(*filters)
            .order_by(Notification.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self.db.execute(stmt).scalars().all()), total

    def unread_count(self, user_id: uuid.UUID) -> int:
        return int(
            self.db.execute(
                select(func.count(Notification.id)).where(
                    Notification.user_id == user_id,
                    Notification.is_read.is_(False),
                )
            ).scalar_one()
        )

    def mark_read(self, *, user_id: uuid.UUID, notification_id: uuid.UUID) -> Notification:
        notif = self.db.execute(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.user_id == user_id,
            )
        ).scalar_one_or_none()
        if notif is None:
            raise NotificationNotFound(details={"notification_id": str(notification_id)})
        notif.is_read = True
        self.db.commit()
        return notif

    def mark_all_read(self, user_id: uuid.UUID) -> int:
        result = self.db.execute(
            update(Notification)
            .where(Notification.user_id == user_id, Notification.is_read.is_(False))
            .values(is_read=True)
        )
        self.db.commit()
        return int(result.rowcount or 0)
