"""Concurrency-safe inter-warehouse stock transfer service."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException, InsufficientStock, InvalidQuantity
from app.core.logging import request_id_var
from app.models.enterprise import (
    InventoryMovement,
    StockTransfer,
    StockTransferItem,
    TransferReceipt,
    Warehouse,
    WarehouseInventory,
)
from app.models.enums import MovementType, TransferStatus
from app.security.authorization import ensure_not_self_approval
from app.services.audit_service import AuditService
from app.services.outbox_service import OutboxService
from app.utils.datetime_utils import utc_now


class TransferService:
    """Implements full transfer lifecycle preserving total inventory conservation."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditService(db)
        self.outbox = OutboxService(db)

    def _lock_wh_inv_pair(self, wh_ids: list[uuid.UUID], product_ids: list[uuid.UUID]) -> dict[tuple[uuid.UUID, uuid.UUID], WarehouseInventory]:
        """Deterministic ascending (warehouse_id, product_id) row locking to prevent deadlocks."""
        sorted_wh = sorted(set(wh_ids), key=str)
        sorted_pr = sorted(set(product_ids), key=str)
        rows = list(
            self.db.execute(
                select(WarehouseInventory)
                .where(
                    WarehouseInventory.warehouse_id.in_(sorted_wh),
                    WarehouseInventory.product_id.in_(sorted_pr),
                )
                .order_by(WarehouseInventory.warehouse_id.asc(), WarehouseInventory.product_id.asc())
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            .scalars()
            .all()
        )
        return {(r.warehouse_id, r.product_id): r for r in rows}

    def create_transfer(
        self,
        *,
        source_warehouse_id: uuid.UUID,
        destination_warehouse_id: uuid.UUID,
        items: list[tuple[uuid.UUID, int]],
        notes: str | None,
        actor_id: uuid.UUID,
    ) -> StockTransfer:
        if source_warehouse_id == destination_warehouse_id:
            raise AppException(status_code=400, code="SAME_WAREHOUSE_TRANSFER", message_key="transfer.same_warehouse")
        if not items:
            raise InvalidQuantity(details={"items": 0})
        if self.db.get(Warehouse, source_warehouse_id) is None or self.db.get(Warehouse, destination_warehouse_id) is None:
            raise AppException(status_code=404, code="WAREHOUSE_NOT_FOUND", message_key="warehouse.not_found")

        transfer = StockTransfer(
            transfer_reference=f"TRF-{uuid.uuid4().hex[:10].upper()}",
            source_warehouse_id=source_warehouse_id,
            destination_warehouse_id=destination_warehouse_id,
            status=TransferStatus.DRAFT.value,
            created_by=actor_id,
            notes=notes,
        )
        self.db.add(transfer)
        self.db.flush()
        for product_id, qty in items:
            if qty <= 0:
                self.db.rollback()
                raise InvalidQuantity(details={"requested_quantity": qty})
            self.db.add(StockTransferItem(transfer_id=transfer.id, product_id=product_id, requested_quantity=qty))
        self.audit.record(action="transfer.created", resource_type="stock_transfer", resource_id=transfer.id, actor_id=actor_id)
        self.db.commit()
        return transfer

    def submit_transfer(self, transfer_id: uuid.UUID, actor_id: uuid.UUID) -> StockTransfer:
        transfer = self.db.execute(select(StockTransfer).where(StockTransfer.id == transfer_id).with_for_update()).scalar_one_or_none()
        if transfer is None:
            raise AppException(status_code=404, code="TRANSFER_NOT_FOUND", message_key="transfer.not_found")
        if transfer.status != TransferStatus.DRAFT.value:
            raise AppException(status_code=409, code="INVALID_TRANSFER_STATE", message_key="transfer.invalid_state")
        transfer.status = TransferStatus.PENDING_APPROVAL.value
        transfer.updated_at = utc_now()
        self.audit.record(action="transfer.submitted", resource_type="stock_transfer", resource_id=transfer.id, actor_id=actor_id)
        self.db.commit()
        return transfer

    def approve_transfer(self, transfer_id: uuid.UUID, approver_id: uuid.UUID) -> StockTransfer:
        transfer = self.db.execute(select(StockTransfer).where(StockTransfer.id == transfer_id).with_for_update()).scalar_one_or_none()
        if transfer is None:
            raise AppException(status_code=404, code="TRANSFER_NOT_FOUND", message_key="transfer.not_found")
        if transfer.status != TransferStatus.PENDING_APPROVAL.value:
            raise AppException(status_code=409, code="INVALID_TRANSFER_STATE", message_key="transfer.invalid_state")
        if transfer.created_by is not None:
            ensure_not_self_approval(requester_id=transfer.created_by, approver_id=approver_id)

        items = list(self.db.execute(select(StockTransferItem).where(StockTransferItem.transfer_id == transfer_id)).scalars().all())
        locked = self._lock_wh_inv_pair([transfer.source_warehouse_id], [i.product_id for i in items])

        # Reserve transfer quantity at source warehouse atomically.
        for item in items:
            src = locked.get((transfer.source_warehouse_id, item.product_id))
            avail = src.available_quantity if src else 0
            if src is None or item.requested_quantity > avail:
                self.db.rollback()
                raise InsufficientStock(
                    params={"requested_quantity": item.requested_quantity, "available_quantity": avail}
                )
            src.reserved_quantity += item.requested_quantity
            src.version += 1

        transfer.status = TransferStatus.APPROVED.value
        transfer.approved_by = approver_id
        transfer.updated_at = utc_now()
        self.audit.record(action="transfer.approved", resource_type="stock_transfer", resource_id=transfer.id, actor_id=approver_id)
        self.db.commit()
        return transfer

    def dispatch_transfer(self, transfer_id: uuid.UUID, actor_id: uuid.UUID) -> StockTransfer:
        transfer = self.db.execute(select(StockTransfer).where(StockTransfer.id == transfer_id).with_for_update()).scalar_one_or_none()
        if transfer is None:
            raise AppException(status_code=404, code="TRANSFER_NOT_FOUND", message_key="transfer.not_found")
        if transfer.status != TransferStatus.APPROVED.value:
            raise AppException(status_code=409, code="INVALID_TRANSFER_STATE", message_key="transfer.invalid_state")

        items = list(self.db.execute(select(StockTransferItem).where(StockTransferItem.transfer_id == transfer_id)).scalars().all())
        locked = self._lock_wh_inv_pair(
            [transfer.source_warehouse_id, transfer.destination_warehouse_id],
            [i.product_id for i in items],
        )
        now = utc_now()
        for item in items:
            src = locked[(transfer.source_warehouse_id, item.product_id)]
            dst = locked.get((transfer.destination_warehouse_id, item.product_id))
            if dst is None:
                dst = WarehouseInventory(
                    warehouse_id=transfer.destination_warehouse_id,
                    product_id=item.product_id,
                    on_hand_quantity=0,
                    reserved_quantity=0,
                    damaged_quantity=0,
                    in_transit_quantity=0,
                    version=1,
                )
                self.db.add(dst)
                self.db.flush()

            before_oh = src.on_hand_quantity
            before_res = src.reserved_quantity
            src.on_hand_quantity -= item.requested_quantity
            src.reserved_quantity -= item.requested_quantity
            src.version += 1
            dst.in_transit_quantity += item.requested_quantity
            dst.version += 1
            item.dispatched_quantity = item.requested_quantity

            self.db.add(
                InventoryMovement(
                    product_id=item.product_id,
                    warehouse_id=transfer.source_warehouse_id,
                    movement_type=MovementType.TRANSFER_DISPATCH.value,
                    quantity=item.requested_quantity,
                    on_hand_before=before_oh,
                    on_hand_after=src.on_hand_quantity,
                    reserved_before=before_res,
                    reserved_after=src.reserved_quantity,
                    reference_type="stock_transfer",
                    reference_id=str(transfer.id),
                    actor_id=actor_id,
                    reason=f"Dispatched {transfer.transfer_reference}",
                    correlation_id=request_id_var.get(),
                )
            )

        transfer.status = TransferStatus.IN_TRANSIT.value
        transfer.dispatched_at = now
        transfer.updated_at = now
        self.outbox.enqueue(
            event_type="StockTransferDispatched",
            aggregate_type="stock_transfer",
            aggregate_id=transfer.id,
            payload={"transfer_id": str(transfer.id), "reference": transfer.transfer_reference},
        )
        self.audit.record(action="transfer.dispatched", resource_type="stock_transfer", resource_id=transfer.id, actor_id=actor_id)
        self.db.commit()
        return transfer

    def receive_transfer(
        self,
        transfer_id: uuid.UUID,
        *,
        received_map: dict[uuid.UUID, int],
        idempotency_key: str | None,
        discrepancy_notes: str | None,
        actor_id: uuid.UUID,
    ) -> StockTransfer:
        if idempotency_key:
            exists = self.db.execute(
                select(TransferReceipt).where(TransferReceipt.idempotency_key == idempotency_key)
            ).scalar_one_or_none()
            if exists is not None:
                return self.db.get(StockTransfer, exists.transfer_id)  # type: ignore[return-value]

        transfer = self.db.execute(select(StockTransfer).where(StockTransfer.id == transfer_id).with_for_update()).scalar_one_or_none()
        if transfer is None:
            raise AppException(status_code=404, code="TRANSFER_NOT_FOUND", message_key="transfer.not_found")
        if transfer.status not in {TransferStatus.DISPATCHED.value, TransferStatus.IN_TRANSIT.value}:
            raise AppException(status_code=409, code="INVALID_TRANSFER_STATE", message_key="transfer.invalid_state")

        items = list(self.db.execute(select(StockTransferItem).where(StockTransferItem.transfer_id == transfer_id)).scalars().all())
        locked = self._lock_wh_inv_pair([transfer.destination_warehouse_id], [i.product_id for i in items])

        now = utc_now()
        self.db.add(
            TransferReceipt(
                transfer_id=transfer.id,
                received_by=actor_id,
                idempotency_key=idempotency_key,
                discrepancy_notes=discrepancy_notes,
            )
        )
        for item in items:
            recv_qty = int(received_map.get(item.product_id, item.dispatched_quantity))
            if recv_qty < 0 or recv_qty > item.dispatched_quantity:
                self.db.rollback()
                raise InvalidQuantity(details={"dispatched": item.dispatched_quantity, "received": recv_qty})
            dst = locked[(transfer.destination_warehouse_id, item.product_id)]
            before_oh = dst.on_hand_quantity
            before_res = dst.reserved_quantity
            dst.in_transit_quantity = max(0, dst.in_transit_quantity - item.dispatched_quantity)
            dst.on_hand_quantity += recv_qty
            dst.version += 1
            item.received_quantity = recv_qty
            item.discrepancy_quantity = item.dispatched_quantity - recv_qty
            if recv_qty > 0:
                self.db.add(
                    InventoryMovement(
                        product_id=item.product_id,
                        warehouse_id=transfer.destination_warehouse_id,
                        movement_type=MovementType.TRANSFER_RECEIPT.value,
                        quantity=recv_qty,
                        on_hand_before=before_oh,
                        on_hand_after=dst.on_hand_quantity,
                        reserved_before=before_res,
                        reserved_after=dst.reserved_quantity,
                        reference_type="stock_transfer",
                        reference_id=str(transfer.id),
                        actor_id=actor_id,
                        reason=f"Received {transfer.transfer_reference}",
                        correlation_id=request_id_var.get(),
                    )
                )

        transfer.status = TransferStatus.COMPLETED.value
        transfer.received_at = now
        transfer.updated_at = now
        self.outbox.enqueue(
            event_type="StockTransferReceived",
            aggregate_type="stock_transfer",
            aggregate_id=transfer.id,
            payload={"transfer_id": str(transfer.id), "reference": transfer.transfer_reference},
        )
        self.audit.record(action="transfer.received", resource_type="stock_transfer", resource_id=transfer.id, actor_id=actor_id)
        self.db.commit()
        return transfer
