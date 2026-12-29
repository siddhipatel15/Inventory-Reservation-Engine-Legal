"""V4.0 enterprise schema migration (additive, preserving all V1–V3 rows).

Revision ID: 0004_v4_intelligence_platform
Revises: 0003_v3_enterprise_schema
Create Date: 2026-12-29 12:25:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_v4_intelligence_platform"
down_revision: str | None = "0003_v3_enterprise_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _ts() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "departments",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(32), unique=True, nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), sa.ForeignKey("branches.id", ondelete="SET NULL")),
        *_ts(),
    )
    op.create_table(
        "cost_centers",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(32), unique=True, nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("department_id", sa.Uuid(as_uuid=True), sa.ForeignKey("departments.id", ondelete="SET NULL")),
        *_ts(),
    )
    op.create_table(
        "budgets",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("department_id", sa.Uuid(as_uuid=True), sa.ForeignKey("departments.id", ondelete="SET NULL")),
        sa.Column("cost_center_id", sa.Uuid(as_uuid=True), sa.ForeignKey("cost_centers.id", ondelete="SET NULL")),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), sa.ForeignKey("warehouses.id", ondelete="SET NULL")),
        sa.Column("financial_year", sa.String(16), nullable=False),
        sa.Column("currency", sa.String(8), server_default="USD", nullable=False),
        sa.Column("allocated_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("committed_amount", sa.Numeric(14, 2), server_default="0", nullable=False),
        sa.Column("actual_expenditure", sa.Numeric(14, 2), server_default="0", nullable=False),
        sa.Column("owner_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(24), server_default="ACTIVE", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        *_ts(),
        sa.CheckConstraint("allocated_amount >= 0 AND committed_amount >= 0 AND actual_expenditure >= 0", name="ck_budget_amounts_nn"),
        sa.CheckConstraint("version >= 1", name="ck_budget_version_pos"),
    )
    op.create_index("ix_budgets_dept_period", "budgets", ["department_id", "financial_year"])
    op.create_table(
        "budget_transactions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("budget_id", sa.Uuid(as_uuid=True), sa.ForeignKey("budgets.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("transaction_type", sa.String(32), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("reference_type", sa.String(40)),
        sa.Column("reference_id", sa.String(128)),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("reason", sa.Text()),
        *_ts(),
    )
    op.create_table(
        "assets",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("asset_tag", sa.String(64), unique=True, nullable=False),
        sa.Column("serial_number", sa.String(128), unique=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("inventory.id", ondelete="SET NULL")),
        sa.Column("branch_id", sa.Uuid(as_uuid=True), sa.ForeignKey("branches.id", ondelete="SET NULL")),
        sa.Column("assigned_to_user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("purchase_cost", sa.Numeric(12, 2)),
        sa.Column("condition", sa.String(32), server_default="GOOD", nullable=False),
        sa.Column("status", sa.String(32), server_default="REGISTERED", nullable=False),
        sa.Column("warranty_expiry", sa.DateTime(timezone=True)),
        sa.Column("next_maintenance_at", sa.DateTime(timezone=True)),
        *_ts(),
        sa.CheckConstraint(
            "status IN ('REGISTERED','AVAILABLE','ASSIGNED','UNDER_MAINTENANCE','RETIRED','DISPOSED','LOST','DAMAGED')",
            name="ck_asset_status_valid",
        ),
    )
    op.create_index("ix_assets_status", "assets", ["status"])
    op.create_table(
        "asset_state_history",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("asset_id", sa.Uuid(as_uuid=True), sa.ForeignKey("assets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_status", sa.String(32)),
        sa.Column("to_status", sa.String(32), nullable=False),
        sa.Column("actor_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("notes", sa.Text()),
        *_ts(),
    )
    op.create_table(
        "returns",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("return_reference", sa.String(64), unique=True, nullable=False),
        sa.Column("return_type", sa.String(40), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("inventory.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), sa.ForeignKey("warehouses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("original_reference_id", sa.String(128)),
        sa.Column("requested_quantity", sa.Integer(), nullable=False),
        sa.Column("restocked_quantity", sa.Integer(), server_default="0", nullable=False),
        sa.Column("damaged_quantity", sa.Integer(), server_default="0", nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), server_default="REQUESTED", nullable=False),
        sa.Column("requested_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("idempotency_key", sa.String(128), unique=True),
        *_ts(),
        sa.CheckConstraint(
            "status IN ('REQUESTED','UNDER_REVIEW','APPROVED','RECEIVED','INSPECTED','COMPLETED','REJECTED','CANCELLED')",
            name="ck_return_status_valid",
        ),
        sa.CheckConstraint("requested_quantity > 0", name="ck_return_qty_pos"),
    )
    op.create_table(
        "inventory_anomalies",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("anomaly_type", sa.String(64), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), sa.ForeignKey("inventory.id", ondelete="SET NULL")),
        sa.Column("warehouse_id", sa.Uuid(as_uuid=True), sa.ForeignKey("warehouses.id", ondelete="SET NULL")),
        sa.Column("detection_method", sa.String(40), nullable=False),
        sa.Column("anomaly_score", sa.Numeric(10, 4), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), server_default="DETECTED", nullable=False),
        sa.Column("resolution_notes", sa.Text()),
        *_ts(),
    )
    op.create_table(
        "simulation_runs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("scenario_type", sa.String(48), nullable=False),
        sa.Column("random_seed", sa.Integer(), server_default="42", nullable=False),
        sa.Column("parameters_json", sa.JSON(), nullable=False),
        sa.Column("results_json", sa.JSON(), nullable=False),
        sa.Column("is_isolated_simulation", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        *_ts(),
    )
    op.create_table(
        "workflow_definitions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("trigger_event", sa.String(80), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("definition_json", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        *_ts(),
    )
    op.create_table(
        "workflow_executions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("workflow_id", sa.Uuid(as_uuid=True), sa.ForeignKey("workflow_definitions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("trigger_event_id", sa.String(128), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("depth", sa.Integer(), server_default="1", nullable=False),
        sa.Column("output_json", sa.JSON(), nullable=False),
        *_ts(),
        sa.UniqueConstraint("workflow_id", "trigger_event_id", name="uq_wf_exec_dedup"),
    )
    op.create_table(
        "sync_operations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("client_op_id", sa.String(128), unique=True, nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("operation_type", sa.String(48), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("base_version", sa.Integer()),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("conflict_detail", sa.Text()),
        *_ts(),
    )
    op.create_table(
        "api_keys",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("key_prefix", sa.String(16), nullable=False),
        sa.Column("key_hash", sa.String(64), unique=True, nullable=False),
        sa.Column("scopes_json", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("last_used_at", sa.DateTime(timezone=True)),
        *_ts(),
    )
    op.create_table(
        "webhook_endpoints",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("signing_secret_hash", sa.String(128), nullable=False),
        sa.Column("subscribed_events", sa.JSON(), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("failure_count", sa.Integer(), server_default="0", nullable=False),
        *_ts(),
    )
    op.create_table(
        "webhook_deliveries",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("endpoint_id", sa.Uuid(as_uuid=True), sa.ForeignKey("webhook_endpoints.id", ondelete="CASCADE"), nullable=False),
        sa.Column("delivery_id", sa.String(128), unique=True, nullable=False),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="1", nullable=False),
        sa.Column("response_code", sa.Integer()),
        *_ts(),
    )
    op.create_table(
        "report_templates",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("data_source", sa.String(48), nullable=False),
        sa.Column("columns_json", sa.JSON(), nullable=False),
        sa.Column("filters_json", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        *_ts(),
    )
    op.create_table(
        "report_schedules",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("template_id", sa.Uuid(as_uuid=True), sa.ForeignKey("report_templates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cadence", sa.String(24), nullable=False),
        sa.Column("export_format", sa.String(16), server_default="pdf", nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        *_ts(),
    )
    op.create_table(
        "mfa_credentials",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False),
        sa.Column("encrypted_secret", sa.String(512), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("last_accepted_counter", sa.Integer()),
        *_ts(),
    )
    op.create_table(
        "mfa_recovery_codes",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        *_ts(),
    )
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("device_label", sa.String(160)),
        sa.Column("ip_prefix", sa.String(64)),
        sa.Column("last_active_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        *_ts(),
    )
    op.create_table(
        "audit_integrity_checkpoints",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("chain_id", sa.String(64), nullable=False),
        sa.Column("seq_number", sa.Integer(), nullable=False),
        sa.Column("prev_hash", sa.String(64), nullable=False),
        sa.Column("record_hash", sa.String(64), nullable=False),
        sa.Column("payload_summary", sa.JSON(), nullable=False),
        *_ts(),
        sa.UniqueConstraint("chain_id", "seq_number", name="uq_audit_chain_seq"),
    )
    op.create_table(
        "backup_records",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("backup_type", sa.String(32), server_default="pg_dump", nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("size_bytes", sa.Integer()),
        sa.Column("checksum_sha256", sa.String(64)),
        sa.Column("verified_at", sa.DateTime(timezone=True)),
        sa.Column("notes", sa.Text()),
        *_ts(),
    )


def downgrade() -> None:
    for tbl in (
        "backup_records",
        "audit_integrity_checkpoints",
        "user_sessions",
        "mfa_recovery_codes",
        "mfa_credentials",
        "report_schedules",
        "report_templates",
        "webhook_deliveries",
        "webhook_endpoints",
        "api_keys",
        "sync_operations",
        "workflow_executions",
        "workflow_definitions",
        "simulation_runs",
        "inventory_anomalies",
        "returns",
        "asset_state_history",
        "assets",
        "budget_transactions",
        "budgets",
        "cost_centers",
        "departments",
    ):
        op.drop_table(tbl)
