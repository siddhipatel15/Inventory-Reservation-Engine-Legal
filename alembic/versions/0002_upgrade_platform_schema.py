"""Upgrade platform schema: auth, catalog, ledger, idempotency, notifications, audit, outbox.

Revision ID: 0002_upgrade_platform_schema
Revises: 0001_initial_schema
Create Date: 2026-12-25 13:15:00.000000

Backward-compatible migration preserving all existing inventory, order, and reservation rows.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_upgrade_platform_schema"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Users & Refresh Tokens
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=512), nullable=False),
        sa.Column("role", sa.String(length=32), server_default="STAFF", nullable=False),
        sa.Column("preferred_language", sa.String(length=8), server_default="en", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "role IN ('ADMIN', 'INVENTORY_MANAGER', 'STAFF')",
            name="ck_users_role_valid",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index("ix_users_role", "users", ["role"])
    op.create_index("ix_users_is_active", "users", ["is_active"])

    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_refresh_tokens_token_hash"),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    op.create_index("ix_refresh_tokens_expires_at", "refresh_tokens", ["expires_at"])

    # 2. Categories & Suppliers
    op.create_table(
        "categories",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_categories_name"),
    )

    op.create_table(
        "suppliers",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=50), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_suppliers_name"),
    )
    op.create_index("ix_suppliers_is_active", "suppliers", ["is_active"])

    # 3. Extend inventory table (non-destructive)
    op.add_column("inventory", sa.Column("category_id", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column("inventory", sa.Column("supplier_id", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column(
        "inventory",
        sa.Column("unit", sa.String(length=32), server_default="unit", nullable=False),
    )
    op.add_column("inventory", sa.Column("unit_price", sa.Numeric(12, 2), nullable=True))
    op.add_column(
        "inventory",
        sa.Column("low_stock_threshold", sa.Integer(), server_default="10", nullable=False),
    )
    op.add_column(
        "inventory",
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
    )
    op.add_column(
        "inventory",
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.create_foreign_key(
        "fk_inventory_category_id", "inventory", "categories", ["category_id"], ["id"], ondelete="SET NULL"
    )
    op.create_foreign_key(
        "fk_inventory_supplier_id", "inventory", "suppliers", ["supplier_id"], ["id"], ondelete="SET NULL"
    )
    op.create_check_constraint(
        "ck_inventory_low_stock_non_negative", "inventory", "low_stock_threshold >= 0"
    )
    op.create_check_constraint("ck_inventory_version_positive", "inventory", "version >= 1")
    op.create_check_constraint(
        "ck_inventory_unit_price_non_negative",
        "inventory",
        "unit_price IS NULL OR unit_price >= 0",
    )
    op.create_index("ix_inventory_category_id", "inventory", ["category_id"])
    op.create_index("ix_inventory_supplier_id", "inventory", ["supplier_id"])
    op.create_index("ix_inventory_is_active", "inventory", ["is_active"])

    # 4. Extend orders table & create order_items
    op.add_column("orders", sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column("orders", sa.Column("department", sa.String(length=100), nullable=True))
    op.add_column("orders", sa.Column("notes", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_orders_created_by", "orders", "users", ["created_by"], ["id"], ondelete="SET NULL"
    )
    op.create_index("ix_orders_created_by", "orders", ["created_by"])
    op.create_index("ix_orders_department", "orders", ["department"])

    op.create_table(
        "order_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("requested_quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("requested_quantity > 0", name="ck_order_items_qty_positive"),
        sa.CheckConstraint(
            "unit_price IS NULL OR unit_price >= 0",
            name="ck_order_items_unit_price_non_negative",
        ),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["inventory.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_id", "product_id", name="uq_order_items_order_product"),
    )

    # 5. Extend reservations table to support bulk multi-item orders, extensions & partial tracking
    op.add_column(
        "reservations", sa.Column("reservation_reference", sa.String(length=64), nullable=True)
    )
    op.add_column("reservations", sa.Column("requested_quantity", sa.Integer(), nullable=True))
    op.add_column(
        "reservations",
        sa.Column("extension_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column("reservations", sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=True))
    op.execute("UPDATE reservations SET requested_quantity = quantity WHERE requested_quantity IS NULL")
    op.create_unique_constraint(
        "uq_reservations_reference", "reservations", ["reservation_reference"]
    )
    op.create_foreign_key(
        "fk_reservations_created_by",
        "reservations",
        "users",
        ["created_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_reservations_requested_gte_qty",
        "reservations",
        "requested_quantity IS NULL OR requested_quantity >= quantity",
    )
    op.create_check_constraint(
        "ck_reservations_extension_count_non_negative",
        "reservations",
        "extension_count >= 0",
    )
    # Replace single-item-per-order uniqueness with per-(order, inventory) uniqueness for bulk orders
    op.drop_constraint("uq_reservations_order_id", "reservations", type_="unique")
    op.drop_constraint("uq_reservations_idempotency_key", "reservations", type_="unique")
    op.create_unique_constraint(
        "uq_reservations_order_inventory", "reservations", ["order_id", "inventory_id"]
    )
    op.create_index("ix_reservations_order_id", "reservations", ["order_id"])
    op.create_index("ix_reservations_created_at", "reservations", ["created_at"])
    op.create_index(
        "ix_reservations_active_expires_at",
        "reservations",
        ["expires_at", "id"],
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )

    # 6. Inventory Transactions Ledger
    op.create_table(
        "inventory_transactions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("reservation_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("order_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("transaction_type", sa.String(length=32), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("total_quantity_before", sa.Integer(), nullable=False),
        sa.Column("total_quantity_after", sa.Integer(), nullable=False),
        sa.Column("reserved_quantity_before", sa.Integer(), nullable=False),
        sa.Column("reserved_quantity_after", sa.Integer(), nullable=False),
        sa.Column("performed_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("quantity > 0", name="ck_inv_tx_quantity_positive"),
        sa.CheckConstraint(
            "transaction_type IN ('STOCK_ADDED', 'STOCK_REMOVED', 'STOCK_ADJUSTED', "
            "'RESERVED', 'CONFIRMED', 'RELEASED', 'CANCELLED', 'EXPIRED')",
            name="ck_inv_tx_type_valid",
        ),
        sa.CheckConstraint("total_quantity_before >= 0", name="ck_inv_tx_total_before_non_negative"),
        sa.CheckConstraint("total_quantity_after >= 0", name="ck_inv_tx_total_after_non_negative"),
        sa.CheckConstraint(
            "reserved_quantity_before >= 0", name="ck_inv_tx_reserved_before_non_negative"
        ),
        sa.CheckConstraint(
            "reserved_quantity_after >= 0", name="ck_inv_tx_reserved_after_non_negative"
        ),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["performed_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["product_id"], ["inventory.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reservation_id"], ["reservations.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_inv_tx_product_created_at", "inventory_transactions", ["product_id", "created_at"]
    )
    op.create_index("ix_inv_tx_reservation_id", "inventory_transactions", ["reservation_id"])
    op.create_index("ix_inv_tx_order_id", "inventory_transactions", ["order_id"])
    op.create_index("ix_inv_tx_type", "inventory_transactions", ["transaction_type"])

    # 7. Durable Idempotency Records
    op.create_table(
        "idempotency_records",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("actor_scope", sa.String(length=64), nullable=False),
        sa.Column("operation", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=False),
        sa.Column("response_body", sa.JSON(), nullable=False),
        sa.Column("resource_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "actor_scope",
            "operation",
            "idempotency_key",
            name="uq_idempotency_actor_op_key",
        ),
    )
    op.create_index("ix_idempotency_expires_at", "idempotency_records", ["expires_at"])

    # 8. Notifications
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("notification_type", sa.String(length=40), nullable=False),
        sa.Column("message_key", sa.String(length=120), nullable=False),
        sa.Column("message_parameters", sa.JSON(), nullable=False),
        sa.Column("dedup_key", sa.String(length=160), nullable=True),
        sa.Column("is_read", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "notification_type IN ('LOW_STOCK', 'OUT_OF_STOCK', 'RESERVATION_EXPIRED', "
            "'RESERVATION_CONFIRMED', 'RESERVATION_CANCELLED', 'RECONCILIATION_WARNING')",
            name="ck_notifications_type_valid",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_notifications_user_read_created",
        "notifications",
        ["user_id", "is_read", "created_at"],
    )
    op.create_index("ix_notifications_dedup_key", "notifications", ["dedup_key"])

    # 9. Audit Logs
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("resource_id", sa.String(length=128), nullable=True),
        sa.Column("outcome", sa.String(length=16), nullable=False),
        sa.Column("request_id", sa.String(length=128), nullable=True),
        sa.Column("sanitized_metadata", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "outcome IN ('SUCCESS', 'FAILURE', 'DENIED')",
            name="ck_audit_logs_outcome_valid",
        ),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_logs_actor_created_at", "audit_logs", ["actor_id", "created_at"])
    op.create_index("ix_audit_logs_resource", "audit_logs", ["resource_type", "resource_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])

    # 10. Transactional Outbox Events
    op.create_table(
        "outbox_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("aggregate_type", sa.String(length=64), nullable=False),
        sa.Column("aggregate_id", sa.String(length=128), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retry_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("retry_count >= 0", name="ck_outbox_retry_count_non_negative"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_outbox_unpublished",
        "outbox_events",
        ["next_attempt_at", "created_at"],
        postgresql_where=sa.text("published_at IS NULL"),
    )
    op.create_index("ix_outbox_event_type", "outbox_events", ["event_type"])


def downgrade() -> None:
    op.drop_index("ix_outbox_event_type", table_name="outbox_events")
    op.drop_index("ix_outbox_unpublished", table_name="outbox_events")
    op.drop_table("outbox_events")

    op.drop_index("ix_audit_logs_created_at", table_name="audit_logs")
    op.drop_index("ix_audit_logs_action", table_name="audit_logs")
    op.drop_index("ix_audit_logs_resource", table_name="audit_logs")
    op.drop_index("ix_audit_logs_actor_created_at", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_index("ix_notifications_dedup_key", table_name="notifications")
    op.drop_index("ix_notifications_user_read_created", table_name="notifications")
    op.drop_table("notifications")

    op.drop_index("ix_idempotency_expires_at", table_name="idempotency_records")
    op.drop_table("idempotency_records")

    op.drop_index("ix_inv_tx_type", table_name="inventory_transactions")
    op.drop_index("ix_inv_tx_order_id", table_name="inventory_transactions")
    op.drop_index("ix_inv_tx_reservation_id", table_name="inventory_transactions")
    op.drop_index("ix_inv_tx_product_created_at", table_name="inventory_transactions")
    op.drop_table("inventory_transactions")

    op.drop_index("ix_reservations_active_expires_at", table_name="reservations")
    op.drop_index("ix_reservations_created_at", table_name="reservations")
    op.drop_index("ix_reservations_order_id", table_name="reservations")
    op.drop_constraint("uq_reservations_order_inventory", "reservations", type_="unique")
    op.drop_constraint("ck_reservations_extension_count_non_negative", "reservations", type_="check")
    op.drop_constraint("ck_reservations_requested_gte_qty", "reservations", type_="check")
    op.drop_constraint("fk_reservations_created_by", "reservations", type_="foreignkey")
    op.drop_constraint("uq_reservations_reference", "reservations", type_="unique")
    op.drop_column("reservations", "created_by")
    op.drop_column("reservations", "extension_count")
    op.drop_column("reservations", "requested_quantity")
    op.drop_column("reservations", "reservation_reference")
    op.create_unique_constraint("uq_reservations_order_id", "reservations", ["order_id"])
    op.create_unique_constraint(
        "uq_reservations_idempotency_key", "reservations", ["idempotency_key"]
    )

    op.drop_table("order_items")
    op.drop_index("ix_orders_department", table_name="orders")
    op.drop_index("ix_orders_created_by", table_name="orders")
    op.drop_constraint("fk_orders_created_by", "orders", type_="foreignkey")
    op.drop_column("orders", "notes")
    op.drop_column("orders", "department")
    op.drop_column("orders", "created_by")

    op.drop_index("ix_inventory_is_active", table_name="inventory")
    op.drop_index("ix_inventory_supplier_id", table_name="inventory")
    op.drop_index("ix_inventory_category_id", table_name="inventory")
    op.drop_constraint("ck_inventory_unit_price_non_negative", "inventory", type_="check")
    op.drop_constraint("ck_inventory_version_positive", "inventory", type_="check")
    op.drop_constraint("ck_inventory_low_stock_non_negative", "inventory", type_="check")
    op.drop_constraint("fk_inventory_supplier_id", "inventory", type_="foreignkey")
    op.drop_constraint("fk_inventory_category_id", "inventory", type_="foreignkey")
    op.drop_column("inventory", "is_active")
    op.drop_column("inventory", "version")
    op.drop_column("inventory", "low_stock_threshold")
    op.drop_column("inventory", "unit_price")
    op.drop_column("inventory", "unit")
    op.drop_column("inventory", "supplier_id")
    op.drop_column("inventory", "category_id")

    op.drop_index("ix_suppliers_is_active", table_name="suppliers")
    op.drop_table("suppliers")
    op.drop_table("categories")
    op.drop_index("ix_refresh_tokens_expires_at", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_user_id", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
    op.drop_index("ix_users_is_active", table_name="users")
    op.drop_index("ix_users_role", table_name="users")
    op.drop_table("users")
