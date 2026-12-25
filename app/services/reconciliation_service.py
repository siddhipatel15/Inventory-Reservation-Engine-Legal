"""Inventory reconciliation service detecting inconsistencies without silent mutation."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import AuditOutcome, NotificationType, ReservationStatus
from app.models.inventory import Inventory
from app.models.inventory_transaction import InventoryTransaction
from app.models.reservation import Reservation
from app.monitoring.metrics import RECONCILIATION_DISCREPANCIES_GAUGE
from app.services.audit_service import AuditService
from app.services.notification_service import NotificationService
from app.utils.datetime_utils import utc_now


class ReconciliationService:
    """Produces a read-only reconciliation report flagging any stock anomalies."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def run_reconciliation(self, *, actor_id: uuid.UUID | None = None) -> dict[str, Any]:
        now = utc_now()
        discrepancies: list[dict[str, Any]] = []

        # 1. Compare inventory.reserved_stock against sum of ACTIVE reservations.
        active_sums_rows = self.db.execute(
            select(
                Reservation.inventory_id,
                func.coalesce(func.sum(Reservation.quantity), 0),
            )
            .where(Reservation.status == ReservationStatus.ACTIVE.value)
            .group_by(Reservation.inventory_id)
        ).all()
        active_map: dict[uuid.UUID, int] = {row[0]: int(row[1]) for row in active_sums_rows}

        overdue_rows = self.db.execute(
            select(
                Reservation.inventory_id,
                func.count(Reservation.id),
                func.coalesce(func.sum(Reservation.quantity), 0),
            )
            .where(
                Reservation.status == ReservationStatus.ACTIVE.value,
                Reservation.expires_at <= now,
            )
            .group_by(Reservation.inventory_id)
        ).all()
        overdue_pending = [
            {
                "product_id": str(row[0]),
                "overdue_count": int(row[1]),
                "overdue_quantity": int(row[2]),
            }
            for row in overdue_rows
        ]

        items = list(self.db.execute(select(Inventory)).scalars().all())
        for item in items:
            expected_reserved = active_map.get(item.id, 0)
            if item.total_stock < 0 or item.reserved_stock < 0:
                discrepancies.append(
                    {
                        "type": "NEGATIVE_INVENTORY",
                        "product_id": str(item.id),
                        "sku": item.sku,
                        "total_stock": item.total_stock,
                        "reserved_stock": item.reserved_stock,
                    }
                )
            if item.reserved_stock > item.total_stock:
                discrepancies.append(
                    {
                        "type": "RESERVED_EXCEEDS_TOTAL",
                        "product_id": str(item.id),
                        "sku": item.sku,
                        "total_stock": item.total_stock,
                        "reserved_stock": item.reserved_stock,
                    }
                )
            if item.reserved_stock != expected_reserved:
                discrepancies.append(
                    {
                        "type": "RESERVED_MISMATCH",
                        "product_id": str(item.id),
                        "sku": item.sku,
                        "stored_reserved_stock": item.reserved_stock,
                        "active_reservations_sum": expected_reserved,
                    }
                )

            # Compare latest ledger snapshot if any transactions exist for the product.
            latest_tx = self.db.execute(
                select(InventoryTransaction)
                .where(InventoryTransaction.product_id == item.id)
                .order_by(InventoryTransaction.created_at.desc(), InventoryTransaction.id.desc())
                .limit(1)
            ).scalar_one_or_none()
            if latest_tx is not None and (
                latest_tx.total_quantity_after != item.total_stock
                or latest_tx.reserved_quantity_after != item.reserved_stock
            ):
                discrepancies.append(
                    {
                        "type": "LEDGER_BALANCE_MISMATCH",
                        "product_id": str(item.id),
                        "sku": item.sku,
                        "ledger_total": latest_tx.total_quantity_after,
                        "stored_total": item.total_stock,
                        "ledger_reserved": latest_tx.reserved_quantity_after,
                        "stored_reserved": item.reserved_stock,
                    }
                )

        # 2. Check conflicting terminal timestamps on any reservation.
        conflicting = list(
            self.db.execute(
                select(Reservation.id).where(
                    (
                        Reservation.confirmed_at.is_not(None).cast(int)
                        + Reservation.cancelled_at.is_not(None).cast(int)
                        + Reservation.expired_at.is_not(None).cast(int)
                    )
                    > 1
                )
            )
            .scalars()
            .all()
        )
        for rid in conflicting:
            discrepancies.append(
                {
                    "type": "CONFLICTING_TERMINAL_TIMESTAMPS",
                    "reservation_id": str(rid),
                }
            )

        RECONCILIATION_DISCREPANCIES_GAUGE.set(len(discrepancies))

        report = {
            "checked_at": now.isoformat(),
            "products_checked": len(items),
            "discrepancy_count": len(discrepancies),
            "is_consistent": len(discrepancies) == 0,
            "discrepancies": discrepancies,
            "overdue_pending_reservations": overdue_pending,
        }

        if discrepancies:
            NotificationService(self.db).notify_managers(
                notification_type=NotificationType.RECONCILIATION_WARNING,
                message_key="notification.reconciliation_warning",
                message_parameters={"count": len(discrepancies)},
                dedup_key=f"reconciliation:{now.strftime('%Y-%m-%d-%H')}",
            )

        AuditService(self.db).record(
            action="inventory.reconcile",
            resource_type="inventory",
            actor_id=actor_id,
            outcome=AuditOutcome.SUCCESS,
            metadata={
                "products_checked": len(items),
                "discrepancy_count": len(discrepancies),
                "overdue_groups": len(overdue_pending),
            },
        )
        self.db.commit()
        return report
