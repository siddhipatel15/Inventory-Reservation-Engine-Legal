"""Business logic for employee order management."""

from __future__ import annotations

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import DuplicateOrderReference, InventoryNotFound, OrderNotFound
from app.core.logging import get_logger
from app.models.enums import AuditOutcome, OrderStatus
from app.models.inventory import Inventory
from app.models.order import Order
from app.models.order_item import OrderItem
from app.repositories.order_repository import OrderRepository
from app.schemas.order import OrderCreate
from app.services.audit_service import AuditService

logger = get_logger(__name__)


class OrderService:
    """Manages order creation (including multi-item line items) and retrieval."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = OrderRepository(db)
        self.audit = AuditService(db)

    def create_order(self, payload: OrderCreate, *, actor_id: uuid.UUID | None = None) -> Order:
        order = Order(
            order_reference=payload.order_reference,
            employee_reference=payload.employee_reference,
            created_by=actor_id,
            department=payload.department,
            notes=payload.notes,
            status=OrderStatus.PENDING.value,
        )
        try:
            self.repo.add(order)
            for item_req in payload.items:
                product = self.db.get(Inventory, item_req.product_id)
                if product is None:
                    raise InventoryNotFound(details={"inventory_id": str(item_req.product_id)})
                self.db.add(
                    OrderItem(
                        order_id=order.id,
                        product_id=product.id,
                        requested_quantity=item_req.requested_quantity,
                        unit_price=product.unit_price,
                    )
                )
            self.audit.record(
                action="order.created",
                resource_type="order",
                resource_id=order.id,
                actor_id=actor_id,
                outcome=AuditOutcome.SUCCESS,
                metadata={
                    "order_reference": order.order_reference,
                    "item_count": len(payload.items),
                },
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise DuplicateOrderReference(
                params={"order_reference": payload.order_reference},
                details={"order_reference": payload.order_reference},
            ) from exc
        except Exception:
            self.db.rollback()
            raise

        self.db.refresh(order)
        logger.info(
            "Order created",
            extra={
                "operation": "create_order",
                "order_id": order.id,
                "outcome": "created",
            },
        )
        return order

    def get_order(self, order_id: uuid.UUID) -> Order:
        order = self.repo.get_by_id(order_id)
        if order is None:
            raise OrderNotFound(details={"order_id": str(order_id)})
        return order

    def list_orders(
        self,
        *,
        page: int,
        page_size: int,
        status: str | None = None,
        employee_reference: str | None = None,
        search: str | None = None,
        created_by: uuid.UUID | None = None,
        department: str | None = None,
    ) -> tuple[list[Order], int]:
        return self.repo.list_orders(
            page=page,
            page_size=page_size,
            status=status,
            employee_reference=employee_reference,
            search=search,
            created_by=created_by,
            department=department,
        )
