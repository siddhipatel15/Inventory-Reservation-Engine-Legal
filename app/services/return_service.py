"""Return management service quarantining damaged stock and preserving ledger integrity."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException, InvalidQuantity
from app.core.logging import request_id_var
from app.models.enterprise import InventoryMovement, WarehouseInventory
from app.models.enums import MovementType
from app.models.v4_enterprise import ReturnRequest
from app.services.audit_service import AuditService
from app.utils.datetime_utils import utc_now

RETURN_TRANSITIONS: dict[str, frozenset[str]] = {
    "REQUESTED": frozenset({"UNDER_REVIEW", "CANCELLED"}),
    "UNDER_REVIEW": frozenset({"APPROVED", "REJECTED"}),
    "APPROVED": frozenset({"RECEIVED", "CANCELLED"}),
    "RECEIVED": frozenset({"INSPECTED"}),
    "INSPECTED": frozenset({"COMPLETED"}),
    "COMPLETED": frozenset(),
    "REJECTED": frozenset(),
    "CANCELLED": frozenset(),
}


class ReturnService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditService(db)

    def create_return(
        self,
        *,
        return_type: str,
        product_id: uuid.UUID,
        warehouse_id: uuid.UUID,
        requested_quantity: int,
        reason: str,
        original_reference_id: str | None,
        idempotency_key: str | None,
        actor_id: uuid.UUID,
    ) -> ReturnRequest:
        if requested_quantity <= 0:
            raise InvalidQuantity(details={"requested_quantity": requested_quantity})
        if idempotency_key:
            existing = self.db.execute(
                select(ReturnRequest).where(ReturnRequest.idempotency_key == idempotency_key)
            ).scalar_one_or_none()
            if existing is not None:
                return existing

        ret = ReturnRequest(
            return_reference=f"RET-{uuid.uuid4().hex[:10].upper()}",
            return_type=return_type,
            product_id=product_id,
            warehouse_id=warehouse_id,
            original_reference_id=original_reference_id,
            requested_quantity=requested_quantity,
            reason=reason,
            status="REQUESTED",
            requested_by=actor_id,
            idempotency_key=idempotency_key,
        )
        self.db.add(ret)
        self.db.flush()
        self.audit.record(action="return.created", resource_type="return", resource_id=ret.id, actor_id=actor_id)
        self.db.commit()
        return ret

    def complete_inspection(
        self,
        *,
        return_id: uuid.UUID,
        restocked_quantity: int,
        damaged_quantity: int,
        actor_id: uuid.UUID,
    ) -> ReturnRequest:
        """Restock usable items and quarantine damaged items separately (never auto-available)."""
        ret = self.db.execute(select(ReturnRequest).where(ReturnRequest.id == return_id).with_for_update()).scalar_one_or_none()
        if ret is None:
            raise AppException(status_code=404, code="RETURN_NOT_FOUND", message_key="return.not_found")
        if ret.status not in {"RECEIVED", "INSPECTED"}:
            raise AppException(status_code=409, code="INVALID_RETURN_STATE", message_key="return.invalid_state")
        if restocked_quantity < 0 or damaged_quantity < 0 or (restocked_quantity + damaged_quantity) > ret.requested_quantity:
            raise InvalidQuantity(details={"eligible": ret.requested_quantity})

        wh_inv = self.db.execute(
            select(WarehouseInventory)
            .where(
                WarehouseInventory.warehouse_id == ret.warehouse_id,
                WarehouseInventory.product_id == ret.product_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if wh_inv is not None and (restocked_quantity + damaged_quantity) > 0:
            before_oh = wh_inv.on_hand_quantity
            before_res = wh_inv.reserved_quantity
            wh_inv.on_hand_quantity += restocked_quantity + damaged_quantity
            wh_inv.damaged_quantity += damaged_quantity
            wh_inv.version += 1
            self.db.add(
                InventoryMovement(
                    product_id=ret.product_id,
                    warehouse_id=ret.warehouse_id,
                    movement_type=MovementType.RETURN.value,
                    quantity=restocked_quantity + damaged_quantity,
                    on_hand_before=before_oh,
                    on_hand_after=wh_inv.on_hand_quantity,
                    reserved_before=before_res,
                    reserved_after=wh_inv.reserved_quantity,
                    reference_type="return",
                    reference_id=str(ret.id),
                    actor_id=actor_id,
                    reason=f"Return inspection {ret.return_reference}",
                    correlation_id=request_id_var.get(),
                )
            )

        ret.restocked_quantity = restocked_quantity
        ret.damaged_quantity = damaged_quantity
        ret.status = "COMPLETED"
        ret.updated_at = utc_now()
        self.audit.record(action="return.completed", resource_type="return", resource_id=ret.id, actor_id=actor_id)
        self.db.commit()
        return ret
