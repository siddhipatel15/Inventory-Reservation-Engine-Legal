"""V3.0 enterprise ORM models: multi-warehouse, procurement, transfers, waitlist, approvals, AI, events."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Branch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "branches"

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")


class Warehouse(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "warehouses"
    __table_args__ = (
        Index("ix_warehouses_branch_id", "branch_id"),
        Index("ix_warehouses_is_active", "is_active"),
    )

    branch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    manager_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    capacity_units: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")


class WarehouseUserAssignment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "warehouse_user_assignments"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "user_id", name="uq_wh_user_assignment"),
        Index("ix_wh_user_user_id", "user_id"),
    )

    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    assignment_role: Mapped[str] = mapped_column(String(40), nullable=False, default="STAFF", server_default="STAFF")


class WarehouseInventory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Per-warehouse authoritative stock record.

    Accounting invariant:
        available_stock = on_hand_quantity - reserved_quantity - damaged_quantity
    In-transit stock is tracked separately and never counts toward destination availability
    until destination receipt is confirmed.
    """

    __tablename__ = "warehouse_inventory"
    __table_args__ = (
        UniqueConstraint("product_id", "warehouse_id", name="uq_wh_inv_product_warehouse"),
        CheckConstraint("on_hand_quantity >= 0", name="ck_wh_inv_on_hand_nn"),
        CheckConstraint("reserved_quantity >= 0", name="ck_wh_inv_reserved_nn"),
        CheckConstraint("damaged_quantity >= 0", name="ck_wh_inv_damaged_nn"),
        CheckConstraint("in_transit_quantity >= 0", name="ck_wh_inv_in_transit_nn"),
        CheckConstraint(
            "reserved_quantity + damaged_quantity <= on_hand_quantity",
            name="ck_wh_inv_available_nn",
        ),
        CheckConstraint("reorder_level >= 0", name="ck_wh_inv_reorder_nn"),
        CheckConstraint("safety_stock >= 0", name="ck_wh_inv_safety_nn"),
        CheckConstraint("version >= 1", name="ck_wh_inv_version_pos"),
        Index("ix_wh_inv_warehouse_id", "warehouse_id"),
        Index("ix_wh_inv_product_id", "product_id"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    on_hand_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    reserved_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    damaged_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    in_transit_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    reorder_level: Mapped[int] = mapped_column(Integer, nullable=False, default=10, server_default="10")
    safety_stock: Mapped[int] = mapped_column(Integer, nullable=False, default=5, server_default="5")
    max_stock_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")

    @property
    def available_quantity(self) -> int:
        return self.on_hand_quantity - self.reserved_quantity - self.damaged_quantity


class InventoryMovement(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Append-only enterprise stock movement ledger."""

    __tablename__ = "inventory_movements"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_inv_mov_qty_pos"),
        Index("ix_inv_mov_wh_prod_ts", "warehouse_id", "product_id", "created_at"),
        Index("ix_inv_mov_ref", "reference_type", "reference_id"),
        Index("ix_inv_mov_corr", "correlation_id"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    movement_type: Mapped[str] = mapped_column(String(40), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    on_hand_before: Mapped[int] = mapped_column(Integer, nullable=False)
    on_hand_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved_before: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reference_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    reference_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(128), nullable=True)


class SupplierProduct(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "supplier_products"
    __table_args__ = (
        UniqueConstraint("supplier_id", "product_id", name="uq_supplier_product"),
        CheckConstraint("unit_price >= 0", name="ck_sup_prod_price_nn"),
        CheckConstraint("min_order_quantity >= 1", name="ck_sup_prod_moq_pos"),
        CheckConstraint("package_size >= 1", name="ck_sup_prod_pkg_pos"),
    )

    supplier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False
    )
    supplier_sku: Mapped[str | None] = mapped_column(String(64), nullable=True)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    lead_time_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7, server_default="7")
    min_order_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    package_size: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    is_preferred: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")


class PurchaseOrder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT','PENDING_APPROVAL','APPROVED','ORDERED',"
            "'PARTIALLY_RECEIVED','RECEIVED','CLOSED','CANCELLED','REJECTED')",
            name="ck_po_status_valid",
        ),
        CheckConstraint("subtotal_amount >= 0 AND tax_amount >= 0 AND discount_amount >= 0 AND total_amount >= 0", name="ck_po_amounts_nn"),
        Index("ix_po_status", "status"),
        Index("ix_po_supplier_id", "supplier_id"),
        Index("ix_po_warehouse_id", "warehouse_id"),
    )

    po_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="DRAFT", server_default="DRAFT")
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD", server_default="USD")
    subtotal_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    expected_delivery_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class PurchaseOrderItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "purchase_order_items"
    __table_args__ = (
        CheckConstraint("ordered_quantity > 0", name="ck_po_item_qty_pos"),
        CheckConstraint("received_quantity >= 0 AND damaged_quantity >= 0", name="ck_po_item_rcv_nn"),
        CheckConstraint("unit_price >= 0", name="ck_po_item_price_nn"),
    )

    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False
    )
    ordered_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    received_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    damaged_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)


class GoodsReceipt(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "goods_receipts"

    receipt_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("purchase_orders.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    received_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class GoodsReceiptItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "goods_receipt_items"
    __table_args__ = (CheckConstraint("received_quantity >= 0 AND damaged_quantity >= 0", name="ck_gr_item_nn"),)

    goods_receipt_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("goods_receipts.id", ondelete="CASCADE"), nullable=False
    )
    purchase_order_item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("purchase_order_items.id", ondelete="RESTRICT"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False
    )
    received_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    damaged_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class StockTransfer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "stock_transfers"
    __table_args__ = (
        CheckConstraint(
            "source_warehouse_id <> destination_warehouse_id",
            name="ck_transfer_distinct_warehouses",
        ),
        CheckConstraint(
            "status IN ('DRAFT','PENDING_APPROVAL','APPROVED','DISPATCHED',"
            "'IN_TRANSIT','RECEIVED','COMPLETED','CANCELLED','REJECTED')",
            name="ck_transfer_status_valid",
        ),
        Index("ix_transfer_status", "status"),
        Index("ix_transfer_source", "source_warehouse_id"),
        Index("ix_transfer_dest", "destination_warehouse_id"),
    )

    transfer_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    source_warehouse_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    destination_warehouse_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="DRAFT", server_default="DRAFT")
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class StockTransferItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "stock_transfer_items"
    __table_args__ = (
        CheckConstraint("requested_quantity > 0", name="ck_tr_item_req_pos"),
        CheckConstraint("dispatched_quantity >= 0 AND received_quantity >= 0 AND discrepancy_quantity >= 0", name="ck_tr_item_nn"),
    )

    transfer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_transfers.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False
    )
    requested_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    dispatched_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    received_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    discrepancy_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class TransferReceipt(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "transfer_receipts"

    transfer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_transfers.id", ondelete="RESTRICT"), nullable=False
    )
    received_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    discrepancy_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class ReservationWaitlist(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "reservation_waitlist"
    __table_args__ = (
        CheckConstraint("requested_quantity > 0", name="ck_waitlist_qty_pos"),
        CheckConstraint("priority BETWEEN 1 AND 5", name="ck_waitlist_priority_range"),
        CheckConstraint(
            "status IN ('WAITING','OFFERED','ACCEPTED','EXPIRED','CANCELLED')",
            name="ck_waitlist_status_valid",
        ),
        Index(
            "ix_waitlist_waiting_order",
            "product_id",
            "warehouse_id",
            "priority",
            "created_at",
            postgresql_where=text("status = 'WAITING'"),
        ),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="SET NULL"), nullable=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    requested_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=3, server_default="3")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="WAITING", server_default="WAITING")
    offered_reservation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("reservations.id", ondelete="SET NULL"), nullable=True
    )
    offer_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ReservationStateHistory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "reservation_state_history"
    __table_args__ = (Index("ix_res_hist_reservation_id", "reservation_id"),)

    reservation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("reservations.id", ondelete="CASCADE"), nullable=False
    )
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    changed_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)


class ApprovalRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "approval_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING','APPROVED','REJECTED','EXPIRED','CANCELLED')",
            name="ck_approval_status_valid",
        ),
        Index("ix_approval_status", "status"),
        Index("ix_approval_resource", "resource_type", "resource_id"),
    )

    resource_type: Mapped[str] = mapped_column(String(40), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(128), nullable=False)
    requested_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="SET NULL"), nullable=True
    )
    required_levels: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    current_level: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING", server_default="PENDING")
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class ApprovalStep(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "approval_steps"

    approval_request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("approval_requests.id", ondelete="CASCADE"), nullable=False
    )
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    required_role: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING", server_default="PENDING")
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)


class ApprovalHistory(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "approval_history"

    approval_request_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("approval_requests.id", ondelete="CASCADE"), nullable=False
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)


class StockCountSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "stock_count_sessions"

    session_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN", server_default="OPEN")
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class StockCountItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "stock_count_items"
    __table_args__ = (UniqueConstraint("session_id", "product_id", name="uq_count_session_product"),)

    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("stock_count_sessions.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False
    )
    system_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    counted_quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    variance: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ForecastModelRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "forecast_model_runs"

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inventory.id", ondelete="CASCADE"), nullable=False
    )
    warehouse_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=True
    )
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v3.0")
    data_points: Mapped[int] = mapped_column(Integer, nullable=False)
    is_insufficient_data: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    mae: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    rmse: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    wape: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class DemandForecast(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "demand_forecasts"
    __table_args__ = (Index("ix_demand_fcst_prod_wh", "product_id", "warehouse_id", "horizon_days"),)

    model_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("forecast_model_runs.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inventory.id", ondelete="CASCADE"), nullable=False
    )
    warehouse_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=True
    )
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False)
    predicted_demand: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    lower_bound: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    upper_bound: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    is_demo_fallback: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class ReorderRecommendation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "reorder_recommendations"
    __table_args__ = (Index("ix_reorder_status", "status"),)

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False
    )
    suggested_supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True
    )
    inventory_position: Mapped[int] = mapped_column(Integer, nullable=False)
    reorder_point: Mapped[int] = mapped_column(Integer, nullable=False)
    recommended_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    urgency: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN", server_default="OPEN")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_stockout_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("purchase_orders.id", ondelete="SET NULL"), nullable=True
    )


class NotificationPreference(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "notification_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    in_app_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    email_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    low_stock_alerts: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    approval_alerts: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    forecast_alerts: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")


class ProcessedEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "processed_events"
    __table_args__ = (UniqueConstraint("consumer_name", "event_id", name="uq_consumer_event"),)

    consumer_name: Mapped[str] = mapped_column(String(80), nullable=False)
    event_id: Mapped[str] = mapped_column(String(128), nullable=False)


class DeadLetterEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "dead_letter_events"

    original_event_id: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    aggregate_type: Mapped[str] = mapped_column(String(64), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(128), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    replayed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ReportJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "report_jobs"

    report_type: Mapped[str] = mapped_column(String(64), nullable=False)
    export_format: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="COMPLETED", server_default="COMPLETED")
    filters_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FeatureFlag(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "feature_flags"

    key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class AiConversationMessage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ai_conversation_messages"
    __table_args__ = (Index("ix_ai_msg_user_created", "user_id", "created_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False, default="local-fallback")
    sources_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
