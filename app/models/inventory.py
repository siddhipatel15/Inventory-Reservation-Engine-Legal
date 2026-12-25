"""Inventory ORM model (authoritative stock and product catalog)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.reservation import Reservation
    from app.models.supplier import Supplier


class Inventory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Represents a physical inventory SKU / product managed by the corporate law firm."""

    __tablename__ = "inventory"
    __table_args__ = (
        CheckConstraint("total_stock >= 0", name="ck_inventory_total_stock_non_negative"),
        CheckConstraint("reserved_stock >= 0", name="ck_inventory_reserved_stock_non_negative"),
        CheckConstraint(
            "reserved_stock <= total_stock",
            name="ck_inventory_reserved_lte_total",
        ),
        CheckConstraint("low_stock_threshold >= 0", name="ck_inventory_low_stock_non_negative"),
        CheckConstraint("version >= 1", name="ck_inventory_version_positive"),
        CheckConstraint(
            "unit_price IS NULL OR unit_price >= 0",
            name="ck_inventory_unit_price_non_negative",
        ),
        Index("ix_inventory_name", "name"),
        Index("ix_inventory_category", "category"),
        Index("ix_inventory_category_id", "category_id"),
        Index("ix_inventory_supplier_id", "supplier_id"),
        Index("ix_inventory_is_active", "is_active"),
    )

    sku: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("suppliers.id", ondelete="SET NULL"),
        nullable=True,
    )
    unit: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="unit",
        server_default="unit",
    )
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    low_stock_threshold: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=10,
        server_default="10",
    )
    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )
    total_stock: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved_stock: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    category_rel: Mapped[Category | None] = relationship("Category", lazy="joined")
    supplier_rel: Mapped[Supplier | None] = relationship("Supplier", lazy="joined")
    reservations: Mapped[list[Reservation]] = relationship(
        back_populates="inventory",
        passive_deletes="all",
    )

    @property
    def available_stock(self) -> int:
        """Derived stock available for new reservations."""
        return self.total_stock - self.reserved_stock

    @property
    def stock_status(self) -> str:
        """Derived stock status label code."""
        avail = self.available_stock
        if avail <= 0:
            return "OUT_OF_STOCK"
        if avail <= self.low_stock_threshold:
            return "LOW_STOCK"
        return "IN_STOCK"
