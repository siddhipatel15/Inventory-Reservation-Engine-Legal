"""Reservation ORM model."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import ReservationStatus

if TYPE_CHECKING:
    from app.models.inventory import Inventory
    from app.models.order import Order


class Reservation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Tracks temporary stock allocation against an order with deadline expiry."""

    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_reservations_quantity_positive"),
        CheckConstraint(
            "requested_quantity IS NULL OR requested_quantity >= quantity",
            name="ck_reservations_requested_gte_qty",
        ),
        CheckConstraint("extension_count >= 0", name="ck_reservations_extension_count_non_negative"),
        CheckConstraint(
            "status IN ('ACTIVE', 'CONFIRMED', 'CANCELLED', 'EXPIRED')",
            name="ck_reservations_status_valid",
        ),
        UniqueConstraint("order_id", "inventory_id", name="uq_reservations_order_inventory"),
        Index("ix_reservations_status_expires_at", "status", "expires_at"),
        Index(
            "ix_reservations_active_expires_at",
            "expires_at",
            "id",
            postgresql_where=text("status = 'ACTIVE'"),
        ),
        Index("ix_reservations_inventory_id", "inventory_id"),
        Index("ix_reservations_order_id", "order_id"),
        Index("ix_reservations_created_at", "created_at"),
    )

    reservation_reference: Mapped[str | None] = mapped_column(
        String(64), unique=True, nullable=True
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="RESTRICT"),
        nullable=False,
    )
    inventory_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("inventory.id", ondelete="RESTRICT"),
        nullable=False,
    )
    requested_quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default=ReservationStatus.ACTIVE.value,
        server_default=ReservationStatus.ACTIVE.value,
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    extension_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    order: Mapped[Order] = relationship(back_populates="reservations")
    inventory: Mapped[Inventory] = relationship(back_populates="reservations")
