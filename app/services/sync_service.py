"""Offline-first synchronization revalidation service.

Client queues are untrusted drafts; every operation is deduplicated by client_op_id,
revalidated against current PostgreSQL state/version, and conflicts are surfaced cleanly
instead of performing blind last-write-wins overwrites.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.inventory import Inventory
from app.models.v4_enterprise import SyncOperation

SUPPORTED_SYNC_OPS: frozenset[str] = frozenset(
    {
        "reservation_draft",
        "stock_count_draft",
        "transfer_draft",
        "goods_receipt_draft",
        "return_draft",
    }
)


class SyncService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def submit_operation(
        self,
        *,
        user_id: uuid.UUID,
        client_op_id: str,
        operation_type: str,
        idempotency_key: str,
        base_version: int | None,
        payload: dict[str, Any],
    ) -> SyncOperation:
        existing = self.db.execute(
            select(SyncOperation).where(SyncOperation.client_op_id == client_op_id)
        ).scalar_one_or_none()
        if existing is not None:
            return existing

        if operation_type not in SUPPORTED_SYNC_OPS:
            op = SyncOperation(
                client_op_id=client_op_id,
                user_id=user_id,
                operation_type=operation_type,
                idempotency_key=idempotency_key,
                base_version=base_version,
                status="REJECTED",
                payload_json=payload,
                conflict_detail=f"Unsupported offline operation type: {operation_type}",
            )
            self.db.add(op)
            self.db.commit()
            return op

        conflict_detail: str | None = None
        status = "SYNCED"

        # Optimistic concurrency check if the draft targets an inventory item version.
        product_id_raw = payload.get("product_id")
        if product_id_raw and base_version is not None:
            try:
                pid = uuid.UUID(str(product_id_raw))
                inv = self.db.execute(select(Inventory).where(Inventory.id == pid)).scalar_one_or_none()
                if inv is None:
                    status = "REJECTED"
                    conflict_detail = "Referenced inventory item no longer exists."
                elif getattr(inv, "version", None) is not None and inv.version != base_version:
                    status = "CONFLICT"
                    conflict_detail = (
                        f"Version mismatch: draft base_version={base_version}, "
                        f"current server version={inv.version}. Refresh and resolve manually."
                    )
            except ValueError:
                status = "REJECTED"
                conflict_detail = "Invalid product_id UUID in offline payload."

        op = SyncOperation(
            client_op_id=client_op_id,
            user_id=user_id,
            operation_type=operation_type,
            idempotency_key=idempotency_key,
            base_version=base_version,
            status=status,
            payload_json=payload,
            conflict_detail=conflict_detail,
        )
        self.db.add(op)
        self.db.commit()
        return op

    def list_user_operations(self, *, user_id: uuid.UUID, limit: int = 100) -> list[SyncOperation]:
        return list(
            self.db.execute(
                select(SyncOperation)
                .where(SyncOperation.user_id == user_id)
                .order_by(SyncOperation.created_at.desc())
                .limit(max(1, min(200, limit)))
            )
            .scalars()
            .all()
        )
