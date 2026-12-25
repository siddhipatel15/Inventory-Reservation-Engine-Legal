"""OrderItem ORM model for multi-item orders."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
    Numeric,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.inventory import Inventory
    from app.models.order import Order


class OrderItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Line item belonging to an order."""

    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("requested_quantity > 0", name="ck_order_items_qty_positive"),
        CheckConstraint(
            "unit_price IS NULL OR unit_price >= 0",
            name="ck_order_items_unit_price_non_negative",
        ),
        UniqueConstraint("order_id", "product_id", name="uq_order_items_order_product"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("inventory.id", ondelete="RESTRICT"),
        nullable=False,
    )
    requested_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)

    order: Mapped[Order] = relationship(back_populates="items")
    product: Mapped[Inventory] = relationship("Inventory", lazy="joined")
