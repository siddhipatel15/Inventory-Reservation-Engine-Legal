"""Immutable inventory transaction ledger ORM model."""

from __future__ import annotations

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class InventoryTransaction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Append-only record of every stock mutation and reservation state effect."""

    __tablename__ = "inventory_transactions"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_inv_tx_quantity_positive"),
        CheckConstraint(
            "transaction_type IN ('STOCK_ADDED', 'STOCK_REMOVED', 'STOCK_ADJUSTED', "
            "'RESERVED', 'CONFIRMED', 'RELEASED', 'CANCELLED', 'EXPIRED')",
            name="ck_inv_tx_type_valid",
        ),
        CheckConstraint("total_quantity_before >= 0", name="ck_inv_tx_total_before_non_negative"),
        CheckConstraint("total_quantity_after >= 0", name="ck_inv_tx_total_after_non_negative"),
        CheckConstraint(
            "reserved_quantity_before >= 0", name="ck_inv_tx_reserved_before_non_negative"
        ),
        CheckConstraint(
            "reserved_quantity_after >= 0", name="ck_inv_tx_reserved_after_non_negative"
        ),
        Index("ix_inv_tx_product_created_at", "product_id", "created_at"),
        Index("ix_inv_tx_reservation_id", "reservation_id"),
        Index("ix_inv_tx_order_id", "order_id"),
        Index("ix_inv_tx_type", "transaction_type"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("inventory.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reservation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("reservations.id", ondelete="SET NULL"),
        nullable=True,
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("orders.id", ondelete="SET NULL"),
        nullable=True,
    )
    transaction_type: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    total_quantity_before: Mapped[int] = mapped_column(Integer, nullable=False)
    total_quantity_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved_quantity_before: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved_quantity_after: Mapped[int] = mapped_column(Integer, nullable=False)
    performed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
