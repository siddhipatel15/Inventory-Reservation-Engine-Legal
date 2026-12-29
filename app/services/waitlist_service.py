"""Intelligent waitlist service with priority + aging ordering and atomic offers."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppException, InvalidQuantity
from app.models.enterprise import ReservationWaitlist
from app.models.enums import NotificationType, WaitlistStatus
from app.models.inventory import Inventory
from app.services.notification_service import NotificationService
from app.services.outbox_service import OutboxService
from app.utils.datetime_utils import ensure_utc, utc_now


def effective_waitlist_score(priority: int, created_at: datetime, *, now: datetime | None = None) -> float:
    """Deterministic score combining priority (1=highest) and wait-time aging to avoid starvation.

    Every 24 hours of waiting improves effective priority by 0.5 tiers.
    """
    ref = ensure_utc(now) if now is not None else utc_now()
    wait_hours = max(0.0, (ref - ensure_utc(created_at)).total_seconds() / 3600.0)
    return float(priority) - (wait_hours / 48.0)


class WaitlistService:
    """Manages reservation waitlist entries and atomic stock availability allocation."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.outbox = OutboxService(db)
        self.notifications = NotificationService(db)

    def join_waitlist(
        self,
        *,
        product_id: uuid.UUID,
        warehouse_id: uuid.UUID | None,
        user_id: uuid.UUID,
        requested_quantity: int,
        priority: int = 3,
    ) -> ReservationWaitlist:
        if requested_quantity <= 0:
            raise InvalidQuantity(details={"requested_quantity": requested_quantity})
        if self.db.get(Inventory, product_id) is None:
            raise AppException(status_code=404, code="INVENTORY_NOT_FOUND", message_key="inventory.not_found")

        dup = self.db.execute(
            select(ReservationWaitlist).where(
                ReservationWaitlist.product_id == product_id,
                ReservationWaitlist.user_id == user_id,
                ReservationWaitlist.status == WaitlistStatus.WAITING.value,
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise AppException(status_code=409, code="WAITLIST_DUPLICATE", message_key="waitlist.duplicate")

        entry = ReservationWaitlist(
            product_id=product_id,
            warehouse_id=warehouse_id,
            user_id=user_id,
            requested_quantity=requested_quantity,
            priority=max(1, min(5, priority)),
            status=WaitlistStatus.WAITING.value,
        )
        self.db.add(entry)
        self.db.flush()
        self.outbox.enqueue(
            event_type="WaitlistEntryCreated",
            aggregate_type="waitlist",
            aggregate_id=entry.id,
            payload={"waitlist_id": str(entry.id), "product_id": str(product_id), "quantity": requested_quantity},
        )
        self.db.commit()
        return entry

    def cancel_entry(self, entry_id: uuid.UUID, user_id: uuid.UUID, *, is_manager: bool = False) -> ReservationWaitlist:
        entry = self.db.execute(
            select(ReservationWaitlist).where(ReservationWaitlist.id == entry_id).with_for_update()
        ).scalar_one_or_none()
        if entry is None:
            raise AppException(status_code=404, code="WAITLIST_NOT_FOUND", message_key="waitlist.not_found")
        if not is_manager and entry.user_id != user_id:
            raise AppException(status_code=403, code="PERMISSION_DENIED", message_key="auth.permission_denied")
        if entry.status not in {WaitlistStatus.WAITING.value, WaitlistStatus.OFFERED.value}:
            raise AppException(status_code=409, code="INVALID_WAITLIST_STATE", message_key="waitlist.invalid_state")
        entry.status = WaitlistStatus.CANCELLED.value
        entry.updated_at = utc_now()
        self.db.commit()
        return entry

    def process_available_stock(self, product_id: uuid.UUID) -> int:
        """Atomically lock inventory and offer stock to top priority+aging waitlist entries."""
        settings = get_settings()
        now = utc_now()
        inventory = self.db.execute(
            select(Inventory).where(Inventory.id == product_id).with_for_update()
        ).scalar_one_or_none()
        if inventory is None:
            return 0

        entries = list(
            self.db.execute(
                select(ReservationWaitlist)
                .where(
                    ReservationWaitlist.product_id == product_id,
                    ReservationWaitlist.status == WaitlistStatus.WAITING.value,
                )
                .with_for_update(skip_locked=True)
            )
            .scalars()
            .all()
        )
        entries.sort(key=lambda e: (effective_waitlist_score(e.priority, e.created_at, now=now), e.created_at))

        offered = 0
        available = inventory.total_stock - inventory.reserved_stock
        offer_deadline = now + timedelta(minutes=settings.waitlist_offer_ttl_minutes)

        for entry in entries:
            if entry.requested_quantity <= available:
                available -= entry.requested_quantity
                entry.status = WaitlistStatus.OFFERED.value
                entry.offer_expires_at = offer_deadline
                entry.updated_at = now
                self.notifications.notify_user(
                    user_id=entry.user_id,
                    notification_type=NotificationType.WAITLIST_AVAILABLE,
                    message_key="notification.waitlist_available",
                    message_parameters={"sku": inventory.sku, "quantity": entry.requested_quantity},
                    dedup_key=f"waitlist_offer:{entry.id}",
                )
                self.outbox.enqueue(
                    event_type="WaitlistReservationOffered",
                    aggregate_type="waitlist",
                    aggregate_id=entry.id,
                    payload={"waitlist_id": str(entry.id), "product_id": str(product_id), "quantity": entry.requested_quantity},
                )
                offered += 1
        self.db.commit()
        return offered

    def expire_stale_offers(self) -> int:
        now = utc_now()
        rows = list(
            self.db.execute(
                select(ReservationWaitlist)
                .where(
                    ReservationWaitlist.status == WaitlistStatus.OFFERED.value,
                    ReservationWaitlist.offer_expires_at <= now,
                )
                .with_for_update(skip_locked=True)
            )
            .scalars()
            .all()
        )
        for row in rows:
            row.status = WaitlistStatus.EXPIRED.value
            row.updated_at = now
        self.db.commit()
        return len(rows)
