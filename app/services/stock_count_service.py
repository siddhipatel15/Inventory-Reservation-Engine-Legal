"""Physical stock count sessions & approved compensating reconciliation adjustments."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException, InvalidQuantity
from app.core.logging import request_id_var
from app.models.enterprise import InventoryMovement, StockCountItem, StockCountSession, WarehouseInventory
from app.models.enums import MovementType, StockCountStatus
from app.security.authorization import ensure_not_self_approval
from app.services.audit_service import AuditService
from app.utils.datetime_utils import utc_now


class StockCountService:
    """Supports physical stock count sessions with compensating ledger adjustments."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditService(db)

    def create_session(self, *, warehouse_id: uuid.UUID, actor_id: uuid.UUID, notes: str | None) -> StockCountSession:
        session_obj = StockCountSession(
            session_reference=f"CNT-{uuid.uuid4().hex[:8].upper()}",
            warehouse_id=warehouse_id,
            status=StockCountStatus.OPEN.value,
            created_by=actor_id,
            notes=notes,
        )
        self.db.add(session_obj)
        self.db.flush()
        rows = list(
            self.db.execute(select(WarehouseInventory).where(WarehouseInventory.warehouse_id == warehouse_id))
            .scalars()
            .all()
        )
        for inv in rows:
            self.db.add(
                StockCountItem(
                    session_id=session_obj.id,
                    product_id=inv.product_id,
                    system_quantity=inv.on_hand_quantity,
                )
            )
        self.audit.record(action="reconciliation.session_created", resource_type="stock_count_session", resource_id=session_obj.id, actor_id=actor_id)
        self.db.commit()
        return session_obj

    def submit_counts(self, session_id: uuid.UUID, counts: dict[uuid.UUID, int]) -> StockCountSession:
        sess = self.db.execute(select(StockCountSession).where(StockCountSession.id == session_id).with_for_update()).scalar_one_or_none()
        if sess is None:
            raise AppException(status_code=404, code="COUNT_SESSION_NOT_FOUND", message_key="inventory.not_found")
        items = list(self.db.execute(select(StockCountItem).where(StockCountItem.session_id == session_id)).scalars().all())
        for item in items:
            if item.product_id in counts:
                qty = int(counts[item.product_id])
                if qty < 0:
                    self.db.rollback()
                    raise InvalidQuantity(message_key="validation.negative_stock")
                item.counted_quantity = qty
                item.variance = qty - item.system_quantity
        sess.status = StockCountStatus.SUBMITTED.value
        sess.updated_at = utc_now()
        self.db.commit()
        return sess

    def approve_and_apply(self, session_id: uuid.UUID, approver_id: uuid.UUID) -> StockCountSession:
        sess = self.db.execute(select(StockCountSession).where(StockCountSession.id == session_id).with_for_update()).scalar_one_or_none()
        if sess is None:
            raise AppException(status_code=404, code="COUNT_SESSION_NOT_FOUND", message_key="inventory.not_found")
        if sess.status != StockCountStatus.SUBMITTED.value:
            raise AppException(status_code=409, code="INVALID_COUNT_STATE", message_key="inventory.invalid_stock_adjustment")
        if sess.created_by is not None:
            ensure_not_self_approval(requester_id=sess.created_by, approver_id=approver_id)

        items = list(self.db.execute(select(StockCountItem).where(StockCountItem.session_id == session_id)).scalars().all())
        for item in sorted(items, key=lambda i: str(i.product_id)):
            if item.counted_quantity is None or item.variance in (None, 0):
                continue
            inv = self.db.execute(
                select(WarehouseInventory)
                .where(
                    WarehouseInventory.warehouse_id == sess.warehouse_id,
                    WarehouseInventory.product_id == item.product_id,
                )
                .with_for_update()
            ).scalar_one_or_none()
            if inv is None or item.counted_quantity < inv.reserved_quantity + inv.damaged_quantity:
                continue
            before_oh = inv.on_hand_quantity
            before_res = inv.reserved_quantity
            inv.on_hand_quantity = item.counted_quantity
            inv.version += 1
            self.db.add(
                InventoryMovement(
                    product_id=item.product_id,
                    warehouse_id=sess.warehouse_id,
                    movement_type=MovementType.RECONCILIATION_ADJUSTMENT.value,
                    quantity=abs(item.variance),
                    on_hand_before=before_oh,
                    on_hand_after=inv.on_hand_quantity,
                    reserved_before=before_res,
                    reserved_after=inv.reserved_quantity,
                    reference_type="stock_count_session",
                    reference_id=str(sess.id),
                    actor_id=approver_id,
                    reason=f"Approved reconciliation {sess.session_reference}",
                    correlation_id=request_id_var.get(),
                )
            )
        sess.status = StockCountStatus.RECONCILED.value
        sess.approved_by = approver_id
        sess.updated_at = utc_now()
        self.audit.record(action="reconciliation.approved", resource_type="stock_count_session", resource_id=sess.id, actor_id=approver_id)
        self.db.commit()
        return sess
