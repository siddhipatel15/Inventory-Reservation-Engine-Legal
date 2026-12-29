"""V3.0 enterprise schema: branches, warehouses, transfers, procurement, waitlist, approvals, AI, DLQ.

Revision ID: 0003_v3_enterprise_schema
Revises: 0002_upgrade_platform_schema
Create Date: 2026-12-29 10:55:00.000000

Non-destructive migration preserving all existing rows. Automatically creates a default HQ branch
and WH-MAIN warehouse and backfills existing `inventory` quantities into `warehouse_inventory`.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_v3_enterprise_schema"
down_revision: str | None = "0002_upgrade_platform_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _ts() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    ]


def upgrade() -> None:
    # Relax users.role CHECK constraint to include V3 enterprise roles (keeping V2 roles).
    op.drop_constraint("ck_users_role_valid", "users", type_="check")
    op.create_check_constraint(
        "ck_users_role_valid",
        "users",
        "role IN ('SUPER_ADMIN','ADMIN','BRANCH_MANAGER','WAREHOUSE_MANAGER',"
        "'PROCUREMENT_MANAGER','INVENTORY_MANAGER','INVENTORY_STAFF','AUDITOR','STAFF')",
    )

    # Extend suppliers with enterprise fields (nullable/defaulted for compatibility).
    op.add_column("suppliers", sa.Column("contact_person", sa.String(200), nullable=True))
    op.add_column("suppliers", sa.Column("tax_registration", sa.String(100), nullable=True))
    op.add_column("suppliers", sa.Column("payment_terms", sa.String(100), nullable=True))
    op.add_column("suppliers", sa.Column("avg_lead_time_days", sa.Integer(), server_default="7", nullable=False))

    # Extend reservations status CHECK to support V3 lifecycle states.
    op.drop_constraint("ck_reservations_status_valid", "reservations", type_="check")
    op.create_check_constraint(
        "ck_reservations_status_valid",
        "reservations",
        "status IN ('PENDING_APPROVAL','ACTIVE','PARTIALLY_FULFILLED','CONFIRMED',"
        "'FULFILLED','CANCELLED','EXPIRED','REJECTED')",
    )

    # Extend outbox_events for schema version, correlation, lease status.
    op.add_column("outbox_events", sa.Column("event_schema_version", sa.String(16), server_default="1.0", nullable=False))
    op.add_column("outbox_events", sa.Column("correlation_id", sa.String(128), nullable=True))
    op.add_column("outbox_events", sa.Column("processing_status", sa.String(24), server_default="PENDING", nullable=False))
    op.add_column("outbox_events", sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True))

    # Branches & Warehouses
    op.create_table(
        "branches",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(32), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("city", sa.String(120), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_ts(),
    )

    op.create_table(
        "warehouses",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), sa.ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("code", sa.String(32), nullable=False, unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("location", sa.String(255), nullable=True),
        sa.Column("manager_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("capacity_units", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_ts(),
    )
    op.create_index("ix_warehouses_branch_id", "warehouses", ["branch_id"])
    op.create_index("ix_warehouses_is_active", "warehouses", ["is_active"])

    op.create_table(
        "warehouse_user_assignments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), sa.ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("assignment_role", sa.String(40), server_default="STAFF", nullable=False),
        *_ts(),
        sa.UniqueConstraint("warehouse_id", "user_id", name="uq_wh_user_assignment"),
    )
    op.create_index("ix_wh_user_user_id", "warehouse_user_assignments", ["user_id"])

    op.create_table(
        "warehouse_inventory",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), sa.ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("on_hand_quantity", sa.Integer(), server_default="0", nullable=False),
        sa.Column("reserved_quantity", sa.Integer(), server_default="0", nullable=False),
        sa.Column("damaged_quantity", sa.Integer(), server_default="0", nullable=False),
        sa.Column("in_transit_quantity", sa.Integer(), server_default="0", nullable=False),
        sa.Column("reorder_level", sa.Integer(), server_default="10", nullable=False),
        sa.Column("safety_stock", sa.Integer(), server_default="5", nullable=False),
        sa.Column("max_stock_level", sa.Integer(), nullable=True),
        sa.Column("unit_cost", sa.Numeric(12, 2), nullable=True),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        *_ts(),
        sa.UniqueConstraint("product_id", "warehouse_id", name="uq_wh_inv_product_warehouse"),
        sa.CheckConstraint("on_hand_quantity >= 0", name="ck_wh_inv_on_hand_nn"),
        sa.CheckConstraint("reserved_quantity >= 0", name="ck_wh_inv_reserved_nn"),
        sa.CheckConstraint("damaged_quantity >= 0", name="ck_wh_inv_damaged_nn"),
        sa.CheckConstraint("in_transit_quantity >= 0", name="ck_wh_inv_in_transit_nn"),
        sa.CheckConstraint("reserved_quantity + damaged_quantity <= on_hand_quantity", name="ck_wh_inv_available_nn"),
        sa.CheckConstraint("reorder_level >= 0", name="ck_wh_inv_reorder_nn"),
        sa.CheckConstraint("safety_stock >= 0", name="ck_wh_inv_safety_nn"),
        sa.CheckConstraint("version >= 1", name="ck_wh_inv_version_pos"),
    )
    op.create_index("ix_wh_inv_warehouse_id", "warehouse_inventory", ["warehouse_id"])
    op.create_index("ix_wh_inv_product_id", "warehouse_inventory", ["product_id"])

    # Backfill default HQ branch + WH-MAIN warehouse from existing inventory safely.
    op.execute(
        """
        INSERT INTO branches (id, code, name, city, is_active)
        VALUES ('00000000-0000-4000-8000-000000000001', 'HQ', 'Headquarters Branch', 'Ahmedabad', true)
        ON CONFLICT (code) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO warehouses (id, branch_id, code, name, location, is_active)
        VALUES ('00000000-0000-4000-8000-000000000002', '00000000-0000-4000-8000-000000000001',
                'WH-MAIN', 'Main Legal Storage Warehouse', 'HQ Floor 2', true)
        ON CONFLICT (code) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO warehouse_inventory (id, product_id, warehouse_id, on_hand_quantity, reserved_quantity,
            damaged_quantity, in_transit_quantity, reorder_level, safety_stock, unit_cost, version)
        SELECT gen_random_uuid(), id, '00000000-0000-4000-8000-000000000002',
            total_stock, reserved_stock, 0, 0, low_stock_threshold, GREATEST(1, low_stock_threshold / 2),
            unit_price, 1
        FROM inventory
        ON CONFLICT (product_id, warehouse_id) DO NOTHING
        """
    )

    op.create_table(
        "inventory_movements",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), sa.ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("movement_type", sa.String(40), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("on_hand_before", sa.Integer(), nullable=False),
        sa.Column("on_hand_after", sa.Integer(), nullable=False),
        sa.Column("reserved_before", sa.Integer(), nullable=False),
        sa.Column("reserved_after", sa.Integer(), nullable=False),
        sa.Column("reference_type", sa.String(40), nullable=True),
        sa.Column("reference_id", sa.String(128), nullable=True),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("correlation_id", sa.String(128), nullable=True),
        *_ts(),
        sa.CheckConstraint("quantity > 0", name="ck_inv_mov_qty_pos"),
    )
    op.create_index("ix_inv_mov_wh_prod_ts", "inventory_movements", ["warehouse_id", "product_id", "created_at"])
    op.create_index("ix_inv_mov_ref", "inventory_movements", ["reference_type", "reference_id"])
    op.create_index("ix_inv_mov_corr", "inventory_movements", ["correlation_id"])

    op.create_table(
        "supplier_products",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("supplier_id", sa.Uuid(as_uuid=True), sa.ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("supplier_sku", sa.String(64), nullable=True),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("lead_time_days", sa.Integer(), server_default="7", nullable=False),
        sa.Column("min_order_quantity", sa.Integer(), server_default="1", nullable=False),
        sa.Column("package_size", sa.Integer(), server_default="1", nullable=False),
        sa.Column("is_preferred", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        *_ts(),
        sa.UniqueConstraint("supplier_id", "product_id", name="uq_supplier_product"),
        sa.CheckConstraint("unit_price >= 0", name="ck_sup_prod_price_nn"),
        sa.CheckConstraint("min_order_quantity >= 1", name="ck_sup_prod_moq_pos"),
        sa.CheckConstraint("package_size >= 1", name="ck_sup_prod_pkg_pos"),
    )

    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("po_reference", sa.String(64), nullable=False, unique=True),
        sa.Column("supplier_id", sa.Uuid(as_uuid=True), sa.ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), sa.ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(32), server_default="DRAFT", nullable=False),
        sa.Column("currency", sa.String(8), server_default="USD", nullable=False),
        sa.Column("subtotal_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("tax_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("discount_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("total_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("expected_delivery_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        *_ts(),
        sa.CheckConstraint(
            "status IN ('DRAFT','PENDING_APPROVAL','APPROVED','ORDERED','PARTIALLY_RECEIVED','RECEIVED','CLOSED','CANCELLED','REJECTED')",
            name="ck_po_status_valid",
        ),
        sa.CheckConstraint("subtotal_amount >= 0 AND tax_amount >= 0 AND discount_amount >= 0 AND total_amount >= 0", name="ck_po_amounts_nn"),
    )
    op.create_index("ix_po_status", "purchase_orders", ["status"])
    op.create_index("ix_po_supplier_id", "purchase_orders", ["supplier_id"])
    op.create_index("ix_po_warehouse_id", "purchase_orders", ["warehouse_id"])

    op.create_table(
        "purchase_order_items",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("purchase_order_id", sa.Uuid(as_uuid=True), sa.ForeignKey("purchase_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("ordered_quantity", sa.Integer(), nullable=False),
        sa.Column("received_quantity", sa.Integer(), server_default="0", nullable=False),
        sa.Column("damaged_quantity", sa.Integer(), server_default="0", nullable=False),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("line_total", sa.Numeric(14, 2), nullable=False),
        *_ts(),
        sa.CheckConstraint("ordered_quantity > 0", name="ck_po_item_qty_pos"),
        sa.CheckConstraint("received_quantity >= 0 AND damaged_quantity >= 0", name="ck_po_item_rcv_nn"),
        sa.CheckConstraint("unit_price >= 0", name="ck_po_item_price_nn"),
    )

    op.create_table(
        "goods_receipts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("receipt_reference", sa.String(64), nullable=False, unique=True),
        sa.Column("purchase_order_id", sa.Uuid(as_uuid=True), sa.ForeignKey("purchase_orders.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), sa.ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("received_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("idempotency_key", sa.String(128), unique=True, nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        *_ts(),
    )

    op.create_table(
        "goods_receipt_items",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("goods_receipt_id", sa.Uuid(as_uuid=True), sa.ForeignKey("goods_receipts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("purchase_order_item_id", sa.Uuid(as_uuid=True), sa.ForeignKey("purchase_order_items.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("received_quantity", sa.Integer(), nullable=False),
        sa.Column("damaged_quantity", sa.Integer(), server_default="0", nullable=False),
        *_ts(),
        sa.CheckConstraint("received_quantity >= 0 AND damaged_quantity >= 0", name="ck_gr_item_nn"),
    )

    op.create_table(
        "stock_transfers",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("transfer_reference", sa.String(64), nullable=False, unique=True),
        sa.Column("source_warehouse_id", sa.Uuid(as_uuid=True), sa.ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("destination_warehouse_id", sa.Uuid(as_uuid=True), sa.ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(32), server_default="DRAFT", nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        *_ts(),
        sa.CheckConstraint("source_warehouse_id <> destination_warehouse_id", name="ck_transfer_distinct_warehouses"),
        sa.CheckConstraint(
            "status IN ('DRAFT','PENDING_APPROVAL','APPROVED','DISPATCHED','IN_TRANSIT','RECEIVED','COMPLETED','CANCELLED','REJECTED')",
            name="ck_transfer_status_valid",
        ),
    )
    op.create_index("ix_transfer_status", "stock_transfers", ["status"])
    op.create_index("ix_transfer_source", "stock_transfers", ["source_warehouse_id"])
    op.create_index("ix_transfer_dest", "stock_transfers", ["destination_warehouse_id"])

    op.create_table(
        "stock_transfer_items",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("transfer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("stock_transfers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("requested_quantity", sa.Integer(), nullable=False),
        sa.Column("dispatched_quantity", sa.Integer(), server_default="0", nullable=False),
        sa.Column("received_quantity", sa.Integer(), server_default="0", nullable=False),
        sa.Column("discrepancy_quantity", sa.Integer(), server_default="0", nullable=False),
        *_ts(),
        sa.CheckConstraint("requested_quantity > 0", name="ck_tr_item_req_pos"),
        sa.CheckConstraint("dispatched_quantity >= 0 AND received_quantity >= 0 AND discrepancy_quantity >= 0", name="ck_tr_item_nn"),
    )

    op.create_table(
        "transfer_receipts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("transfer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("stock_transfers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("received_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("idempotency_key", sa.String(128), unique=True, nullable=True),
        sa.Column("discrepancy_notes", sa.Text(), nullable=True),
        *_ts(),
    )

    op.create_table(
        "reservation_waitlist",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), sa.ForeignKey("warehouses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("requested_quantity", sa.Integer(), nullable=False),
        sa.Column("priority", sa.Integer(), server_default="3", nullable=False),
        sa.Column("status", sa.String(20), server_default="WAITING", nullable=False),
        sa.Column("offered_reservation_id", sa.Uuid(as_uuid=True), sa.ForeignKey("reservations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("offer_expires_at", sa.DateTime(timezone=True), nullable=True),
        *_ts(),
        sa.CheckConstraint("requested_quantity > 0", name="ck_waitlist_qty_pos"),
        sa.CheckConstraint("priority BETWEEN 1 AND 5", name="ck_waitlist_priority_range"),
        sa.CheckConstraint("status IN ('WAITING','OFFERED','ACCEPTED','EXPIRED','CANCELLED')", name="ck_waitlist_status_valid"),
    )
    op.create_index(
        "ix_waitlist_waiting_order",
        "reservation_waitlist",
        ["product_id", "warehouse_id", "priority", "created_at"],
        postgresql_where=sa.text("status = 'WAITING'"),
    )

    op.create_table(
        "reservation_state_history",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("reservation_id", sa.Uuid(as_uuid=True), sa.ForeignKey("reservations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=False),
        sa.Column("changed_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        *_ts(),
    )
    op.create_index("ix_res_hist_reservation_id", "reservation_state_history", ["reservation_id"])

    op.create_table(
        "approval_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("resource_type", sa.String(40), nullable=False),
        sa.Column("resource_id", sa.String(128), nullable=False),
        sa.Column("requested_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), sa.ForeignKey("warehouses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("required_levels", sa.Integer(), server_default="1", nullable=False),
        sa.Column("current_level", sa.Integer(), server_default="1", nullable=False),
        sa.Column("status", sa.String(20), server_default="PENDING", nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        *_ts(),
        sa.CheckConstraint("status IN ('PENDING','APPROVED','REJECTED','EXPIRED','CANCELLED')", name="ck_approval_status_valid"),
    )
    op.create_index("ix_approval_status", "approval_requests", ["status"])
    op.create_index("ix_approval_resource", "approval_requests", ["resource_type", "resource_id"])

    op.create_table(
        "approval_steps",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("approval_request_id", sa.Uuid(as_uuid=True), sa.ForeignKey("approval_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("required_role", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), server_default="PENDING", nullable=False),
        sa.Column("decided_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        *_ts(),
    )

    op.create_table(
        "approval_history",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("approval_request_id", sa.Uuid(as_uuid=True), sa.ForeignKey("approval_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        *_ts(),
    )

    op.create_table(
        "stock_count_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("session_reference", sa.String(64), nullable=False, unique=True),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), sa.ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(24), server_default="OPEN", nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        *_ts(),
    )

    op.create_table(
        "stock_count_items",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("session_id", sa.Uuid(as_uuid=True), sa.ForeignKey("stock_count_sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("system_quantity", sa.Integer(), nullable=False),
        sa.Column("counted_quantity", sa.Integer(), nullable=True),
        sa.Column("variance", sa.Integer(), nullable=True),
        *_ts(),
        sa.UniqueConstraint("session_id", "product_id", name="uq_count_session_product"),
    )

    op.create_table(
        "forecast_model_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("inventory.id", ondelete="CASCADE"), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), sa.ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=True),
        sa.Column("model_name", sa.String(64), nullable=False),
        sa.Column("model_version", sa.String(32), nullable=False),
        sa.Column("data_points", sa.Integer(), nullable=False),
        sa.Column("is_insufficient_data", sa.Boolean(), nullable=False),
        sa.Column("mae", sa.Numeric(12, 4), nullable=True),
        sa.Column("rmse", sa.Numeric(12, 4), nullable=True),
        sa.Column("wape", sa.Numeric(12, 4), nullable=True),
        sa.Column("metrics_json", sa.JSON(), nullable=False),
        *_ts(),
    )

    op.create_table(
        "demand_forecasts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("model_run_id", sa.Uuid(as_uuid=True), sa.ForeignKey("forecast_model_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("inventory.id", ondelete="CASCADE"), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), sa.ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=True),
        sa.Column("horizon_days", sa.Integer(), nullable=False),
        sa.Column("predicted_demand", sa.Numeric(14, 2), nullable=False),
        sa.Column("lower_bound", sa.Numeric(14, 2), nullable=True),
        sa.Column("upper_bound", sa.Numeric(14, 2), nullable=True),
        sa.Column("is_demo_fallback", sa.Boolean(), nullable=False),
        *_ts(),
    )
    op.create_index("ix_demand_fcst_prod_wh", "demand_forecasts", ["product_id", "warehouse_id", "horizon_days"])

    op.create_table(
        "reorder_recommendations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), sa.ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("suggested_supplier_id", sa.Uuid(as_uuid=True), sa.ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("inventory_position", sa.Integer(), nullable=False),
        sa.Column("reorder_point", sa.Integer(), nullable=False),
        sa.Column("recommended_quantity", sa.Integer(), nullable=False),
        sa.Column("urgency", sa.String(20), nullable=False),
        sa.Column("status", sa.String(24), server_default="OPEN", nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("estimated_stockout_days", sa.Integer(), nullable=True),
        sa.Column("purchase_order_id", sa.Uuid(as_uuid=True), sa.ForeignKey("purchase_orders.id", ondelete="SET NULL"), nullable=True),
        *_ts(),
    )
    op.create_index("ix_reorder_status", "reorder_recommendations", ["status"])

    op.create_table(
        "notification_preferences",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False),
        sa.Column("in_app_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("email_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("low_stock_alerts", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("approval_alerts", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("forecast_alerts", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_ts(),
    )

    op.create_table(
        "processed_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("consumer_name", sa.String(80), nullable=False),
        sa.Column("event_id", sa.String(128), nullable=False),
        *_ts(),
        sa.UniqueConstraint("consumer_name", "event_id", name="uq_consumer_event"),
    )

    op.create_table(
        "dead_letter_events",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("original_event_id", sa.String(128), nullable=False),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("aggregate_type", sa.String(64), nullable=False),
        sa.Column("aggregate_id", sa.String(128), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("replayed_at", sa.DateTime(timezone=True), nullable=True),
        *_ts(),
    )

    op.create_table(
        "report_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("report_type", sa.String(64), nullable=False),
        sa.Column("export_format", sa.String(16), nullable=False),
        sa.Column("status", sa.String(24), server_default="COMPLETED", nullable=False),
        sa.Column("filters_json", sa.JSON(), nullable=False),
        sa.Column("requested_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        *_ts(),
    )

    op.create_table(
        "feature_flags",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("key", sa.String(80), unique=True, nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        *_ts(),
    )

    op.create_table(
        "ai_conversation_messages",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("provider", sa.String(40), server_default="local-fallback", nullable=False),
        sa.Column("sources_json", sa.JSON(), nullable=False),
        sa.Column("language", sa.String(8), server_default="en", nullable=False),
        *_ts(),
    )
    op.create_index("ix_ai_msg_user_created", "ai_conversation_messages", ["user_id", "created_at"])


def downgrade() -> None:
    for table in (
        "ai_conversation_messages",
        "feature_flags",
        "report_jobs",
        "dead_letter_events",
        "processed_events",
        "notification_preferences",
        "reorder_recommendations",
        "demand_forecasts",
        "forecast_model_runs",
        "stock_count_items",
        "stock_count_sessions",
        "approval_history",
        "approval_steps",
        "approval_requests",
        "reservation_state_history",
        "reservation_waitlist",
        "transfer_receipts",
        "stock_transfer_items",
        "stock_transfers",
        "goods_receipt_items",
        "goods_receipts",
        "purchase_order_items",
        "purchase_orders",
        "supplier_products",
        "inventory_movements",
        "warehouse_inventory",
        "warehouse_user_assignments",
        "warehouses",
        "branches",
    ):
        op.drop_table(table)

    op.drop_column("outbox_events", "lease_until")
    op.drop_column("outbox_events", "processing_status")
    op.drop_column("outbox_events", "correlation_id")
    op.drop_column("outbox_events", "event_schema_version")
    op.drop_column("suppliers", "avg_lead_time_days")
    op.drop_column("suppliers", "payment_terms")
    op.drop_column("suppliers", "tax_registration")
    op.drop_column("suppliers", "contact_person")
    op.drop_constraint("ck_reservations_status_valid", "reservations", type_="check")
    op.create_check_constraint(
        "ck_reservations_status_valid",
        "reservations",
        "status IN ('ACTIVE', 'CONFIRMED', 'CANCELLED', 'EXPIRED')",
    )
    op.drop_constraint("ck_users_role_valid", "users", type_="check")
    op.create_check_constraint(
        "ck_users_role_valid",
        "users",
        "role IN ('ADMIN', 'INVENTORY_MANAGER', 'STAFF')",
    )
