"""Order ORM model."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import OrderStatus

if TYPE_CHECKING:
    from app.models.order_item import OrderItem
    from app.models.reservation import Reservation


class Order(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents an employee inventory order (supports single & bulk reservations)."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'RESERVED', 'CONFIRMED', 'CANCELLED', 'EXPIRED')",
            name="ck_orders_status_valid",
        ),
        Index("ix_orders_status", "status"),
        Index("ix_orders_employee_reference", "employee_reference"),
        Index("ix_orders_created_by", "created_by"),
        Index("ix_orders_department", "department"),
    )

    order_reference: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    employee_reference: Mapped[str] = mapped_column(String(100), nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    department: Mapped[str | None] = mapped_column(String(100), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=OrderStatus.PENDING.value,
        server_default=OrderStatus.PENDING.value,
    )

    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    reservations: Mapped[list[Reservation]] = relationship(
        back_populates="order",
        passive_deletes="all",
    )
