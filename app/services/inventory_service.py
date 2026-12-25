"""Business logic for inventory management, ledger history, alerts, and safe adjustments."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    DuplicateSKU,
    InvalidQuantity,
    InvalidStockAdjustment,
    InventoryNotFound,
)
from app.core.logging import get_logger
from app.models.enums import AuditOutcome, TransactionType
from app.models.inventory import Inventory
from app.models.inventory_transaction import InventoryTransaction
from app.repositories.inventory_repository import InventoryRepository
from app.schemas.inventory import InventoryCreate, InventoryUpdate, StockAdjustmentRequest
from app.services.audit_service import AuditService
from app.services.cache_service import cache_delete_prefix
from app.services.notification_service import NotificationService
from app.services.outbox_service import OutboxService
from app.utils.datetime_utils import utc_now

logger = get_logger(__name__)


class InventoryService:
    """Manages inventory records with transactional row-locking for stock changes."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = InventoryRepository(db)
        self.audit = AuditService(db)
        self.outbox = OutboxService(db)
        self.notifications = NotificationService(db)

    def create_item(
        self, payload: InventoryCreate, *, actor_id: uuid.UUID | None = None
    ) -> Inventory:
        if payload.total_stock < 0:
            raise InvalidQuantity(message_key="validation.negative_stock")

        now = utc_now()
        item = Inventory(
            sku=payload.sku,
            name=payload.name,
            description=payload.description,
            category=payload.category,
            category_id=payload.category_id,
            supplier_id=payload.supplier_id,
            unit=payload.unit,
            unit_price=payload.unit_price,
            low_stock_threshold=payload.low_stock_threshold,
            total_stock=payload.total_stock,
            reserved_stock=0,
            version=1,
            is_active=True,
        )
        try:
            self.repo.add(item)
            if payload.total_stock > 0:
                self.db.add(
                    InventoryTransaction(
                        product_id=item.id,
                        transaction_type=TransactionType.STOCK_ADDED.value,
                        quantity=payload.total_stock,
                        total_quantity_before=0,
                        total_quantity_after=payload.total_stock,
                        reserved_quantity_before=0,
                        reserved_quantity_after=0,
                        performed_by=actor_id,
                        reason="Initial stock balance",
                        created_at=now,
                        updated_at=now,
                    )
                )
            self.audit.record(
                action="product.created",
                resource_type="inventory",
                resource_id=item.id,
                actor_id=actor_id,
                outcome=AuditOutcome.SUCCESS,
                metadata={"sku": item.sku, "total_stock": item.total_stock},
            )
            self.outbox.enqueue(
                event_type="inventory.stock_added",
                aggregate_type="inventory",
                aggregate_id=item.id,
                payload={
                    "inventory_id": str(item.id),
                    "sku": item.sku,
                    "total_stock": item.total_stock,
                    "reserved_stock": 0,
                    "available_stock": item.total_stock,
                },
            )
            self.notifications.check_and_notify_stock_level(item)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise DuplicateSKU(params={"sku": payload.sku}, details={"sku": payload.sku}) from exc

        cache_delete_prefix("analytics:")
        cache_delete_prefix("categories:")
        logger.info(
            "Inventory item created",
            extra={
                "operation": "create_inventory",
                "inventory_id": item.id,
                "outcome": "created",
            },
        )
        return item

    def get_item(self, inventory_id: uuid.UUID) -> Inventory:
        item = self.repo.get_by_id(inventory_id)
        if item is None:
            raise InventoryNotFound(details={"inventory_id": str(inventory_id)})
        return item

    def list_items(
        self,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        category: str | None = None,
        category_id: uuid.UUID | None = None,
        supplier_id: uuid.UUID | None = None,
        stock_status: str | None = None,
        include_inactive: bool = False,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> tuple[list[Inventory], int]:
        return self.repo.list_items(
            page=page,
            page_size=page_size,
            search=search,
            category=category,
            category_id=category_id,
            supplier_id=supplier_id,
            stock_status=stock_status,
            include_inactive=include_inactive,
            sort_by=sort_by,
            sort_order=sort_order,
        )

    def list_low_stock(self, *, page: int = 1, page_size: int = 50) -> tuple[list[Inventory], int]:
        return self.repo.list_low_stock(page=page, page_size=page_size)

    def update_item(
        self,
        inventory_id: uuid.UUID,
        payload: InventoryUpdate,
        *,
        actor_id: uuid.UUID | None = None,
    ) -> Inventory:
        item = self.repo.get_by_id_for_update(inventory_id)
        if item is None:
            self.db.rollback()
            raise InventoryNotFound(details={"inventory_id": str(inventory_id)})

        changed: dict[str, object] = {}
        for field in (
            "name",
            "category",
            "category_id",
            "supplier_id",
            "unit",
            "unit_price",
            "low_stock_threshold",
        ):
            if field in payload.model_fields_set:
                val = getattr(payload, field)
                if val is not None or field in {"category_id", "supplier_id", "unit_price"}:
                    setattr(item, field, val)
                    changed[field] = str(val) if val is not None else None
        if "description" in payload.model_fields_set:
            item.description = payload.description
            changed["description"] = "updated"

        item.version += 1
        item.updated_at = utc_now()
        self.audit.record(
            action="product.updated",
            resource_type="inventory",
            resource_id=item.id,
            actor_id=actor_id,
            outcome=AuditOutcome.SUCCESS,
            metadata={"changed_fields": list(changed.keys())},
        )
        self.db.commit()
        cache_delete_prefix("analytics:")
        return item

    def deactivate_item(
        self, inventory_id: uuid.UUID, *, actor_id: uuid.UUID | None = None
    ) -> Inventory:
        item = self.repo.get_by_id_for_update(inventory_id)
        if item is None:
            self.db.rollback()
            raise InventoryNotFound(details={"inventory_id": str(inventory_id)})

        item.is_active = False
        item.version += 1
        item.updated_at = utc_now()
        self.audit.record(
            action="product.deactivated",
            resource_type="inventory",
            resource_id=item.id,
            actor_id=actor_id,
            outcome=AuditOutcome.SUCCESS,
            metadata={"sku": item.sku},
        )
        self.db.commit()
        cache_delete_prefix("analytics:")
        return item

    def adjust_stock(
        self,
        inventory_id: uuid.UUID,
        payload: StockAdjustmentRequest,
        *,
        actor_id: uuid.UUID | None = None,
        tx_type: TransactionType | None = None,
    ) -> Inventory:
        """Adjust total_stock under a PostgreSQL FOR UPDATE lock with full ledger audit."""
        try:
            item = self.repo.get_by_id_for_update(inventory_id)
            if item is None:
                self.db.rollback()
                raise InventoryNotFound(details={"inventory_id": str(inventory_id)})

            before_total = item.total_stock
            before_reserved = item.reserved_stock
            target_total = (
                payload.total_stock
                if payload.total_stock is not None
                else before_total + int(payload.delta or 0)
            )

            if target_total < 0:
                self.db.rollback()
                raise InvalidQuantity(
                    message_key="validation.negative_stock",
                    details={"target_stock": target_total},
                )

            if target_total < before_reserved:
                self.db.rollback()
                raise InvalidStockAdjustment(
                    params={"target_stock": target_total, "reserved_stock": before_reserved},
                    details={"target_stock": target_total, "reserved_stock": before_reserved},
                )

            delta = target_total - before_total
            effective_tx_type = tx_type or (
                TransactionType.STOCK_ADDED
                if delta > 0
                else TransactionType.STOCK_REMOVED
                if delta < 0
                else TransactionType.STOCK_ADJUSTED
            )

            now = utc_now()
            item.total_stock = target_total
            item.version += 1
            item.updated_at = now

            if abs(delta) > 0:
                self.db.add(
                    InventoryTransaction(
                        product_id=item.id,
                        transaction_type=effective_tx_type.value,
                        quantity=abs(delta),
                        total_quantity_before=before_total,
                        total_quantity_after=target_total,
                        reserved_quantity_before=before_reserved,
                        reserved_quantity_after=before_reserved,
                        performed_by=actor_id,
                        reason=payload.reason or "Manual stock adjustment",
                        created_at=now,
                        updated_at=now,
                    )
                )

            self.audit.record(
                action=f"inventory.{effective_tx_type.value.lower()}",
                resource_type="inventory",
                resource_id=item.id,
                actor_id=actor_id,
                outcome=AuditOutcome.SUCCESS,
                metadata={
                    "before_total": before_total,
                    "after_total": target_total,
                    "delta": delta,
                    "reason": payload.reason,
                },
            )
            event_type = (
                "inventory.stock_added"
                if effective_tx_type == TransactionType.STOCK_ADDED
                else "inventory.stock_adjusted"
            )
            self.outbox.enqueue(
                event_type=event_type,
                aggregate_type="inventory",
                aggregate_id=item.id,
                payload={
                    "inventory_id": str(item.id),
                    "sku": item.sku,
                    "total_stock": target_total,
                    "reserved_stock": before_reserved,
                    "available_stock": target_total - before_reserved,
                },
            )
            alert_type = self.notifications.check_and_notify_stock_level(item)
            if alert_type:
                self.outbox.enqueue(
                    event_type="inventory.low_stock",
                    aggregate_type="inventory",
                    aggregate_id=item.id,
                    payload={
                        "inventory_id": str(item.id),
                        "sku": item.sku,
                        "status": alert_type,
                        "available_stock": target_total - before_reserved,
                    },
                )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        cache_delete_prefix("analytics:")
        return item

    def list_transactions(
        self,
        *,
        product_id: uuid.UUID | None = None,
        transaction_type: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[InventoryTransaction], int]:
        filters = []
        if product_id is not None:
            filters.append(InventoryTransaction.product_id == product_id)
        if transaction_type:
            filters.append(InventoryTransaction.transaction_type == transaction_type.strip().upper())

        count_stmt = select(func.count(InventoryTransaction.id))
        items_stmt = select(InventoryTransaction)
        if filters:
            count_stmt = count_stmt.where(*filters)
            items_stmt = items_stmt.where(*filters)

        total = int(self.db.execute(count_stmt).scalar_one())
        items_stmt = (
            items_stmt.order_by(
                InventoryTransaction.created_at.desc(), InventoryTransaction.id.desc()
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self.db.execute(items_stmt).scalars().all()), total
