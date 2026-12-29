"""Procurement service: Decimal PO calculations, approvals, retry-safe goods receipt."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException, InvalidQuantity
from app.core.logging import request_id_var
from app.models.enterprise import (
    GoodsReceipt,
    GoodsReceiptItem,
    InventoryMovement,
    PurchaseOrder,
    PurchaseOrderItem,
    Warehouse,
    WarehouseInventory,
)
from app.models.enums import MovementType, PurchaseOrderStatus
from app.models.supplier import Supplier
from app.security.authorization import ensure_not_self_approval
from app.services.audit_service import AuditService
from app.services.outbox_service import OutboxService
from app.utils.datetime_utils import utc_now

_TWO_DP = Decimal("0.01")


def calculate_po_totals(
    items: list[tuple[int, Decimal]],
    *,
    tax_rate_percent: Decimal = Decimal("0.00"),
    discount_amount: Decimal = Decimal("0.00"),
) -> dict[str, Decimal]:
    """Pure Decimal purchase order calculation (never uses float)."""
    subtotal = sum((Decimal(qty) * price for qty, price in items), Decimal("0.00")).quantize(
        _TWO_DP, rounding=ROUND_HALF_UP
    )
    tax = (subtotal * tax_rate_percent / Decimal("100")).quantize(_TWO_DP, rounding=ROUND_HALF_UP)
    discount = max(Decimal("0.00"), discount_amount).quantize(_TWO_DP, rounding=ROUND_HALF_UP)
    total = max(Decimal("0.00"), subtotal + tax - discount).quantize(_TWO_DP, rounding=ROUND_HALF_UP)
    return {
        "subtotal_amount": subtotal,
        "tax_amount": tax,
        "discount_amount": discount,
        "total_amount": total,
    }


class ProcurementService:
    """Manages purchase order lifecycle and idempotent goods receipt."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditService(db)
        self.outbox = OutboxService(db)

    def create_po(
        self,
        *,
        supplier_id: uuid.UUID,
        warehouse_id: uuid.UUID,
        items: list[tuple[uuid.UUID, int, Decimal]],
        tax_rate_percent: Decimal,
        discount_amount: Decimal,
        currency: str,
        expected_delivery_date: datetime | None,
        notes: str | None,
        actor_id: uuid.UUID,
    ) -> PurchaseOrder:
        if self.db.get(Supplier, supplier_id) is None:
            raise AppException(status_code=404, code="SUPPLIER_NOT_FOUND", message_key="supplier.not_found")
        if self.db.get(Warehouse, warehouse_id) is None:
            raise AppException(status_code=404, code="WAREHOUSE_NOT_FOUND", message_key="warehouse.not_found")
        if not items:
            raise InvalidQuantity(details={"items": 0})

        totals = calculate_po_totals(
            [(qty, price) for _, qty, price in items],
            tax_rate_percent=tax_rate_percent,
            discount_amount=discount_amount,
        )
        po = PurchaseOrder(
            po_reference=f"PO-{uuid.uuid4().hex[:10].upper()}",
            supplier_id=supplier_id,
            warehouse_id=warehouse_id,
            status=PurchaseOrderStatus.DRAFT.value,
            currency=currency.upper()[:8],
            expected_delivery_date=expected_delivery_date,
            created_by=actor_id,
            notes=notes,
            **totals,
        )
        self.db.add(po)
        self.db.flush()

        for product_id, qty, price in items:
            if qty <= 0 or price < 0:
                self.db.rollback()
                raise InvalidQuantity(details={"quantity": qty, "unit_price": str(price)})
            line_total = (Decimal(qty) * price).quantize(_TWO_DP, rounding=ROUND_HALF_UP)
            self.db.add(
                PurchaseOrderItem(
                    purchase_order_id=po.id,
                    product_id=product_id,
                    ordered_quantity=qty,
                    unit_price=price.quantize(_TWO_DP, rounding=ROUND_HALF_UP),
                    line_total=line_total,
                )
            )

        self.outbox.enqueue(
            event_type="PurchaseOrderCreated",
            aggregate_type="purchase_order",
            aggregate_id=po.id,
            payload={"po_id": str(po.id), "po_reference": po.po_reference, "total": str(po.total_amount)},
        )
        self.audit.record(action="po.created", resource_type="purchase_order", resource_id=po.id, actor_id=actor_id)
        self.db.commit()
        return po

    def transition_status(self, po_id: uuid.UUID, target_status: str, actor_id: uuid.UUID) -> PurchaseOrder:
        po = self.db.execute(select(PurchaseOrder).where(PurchaseOrder.id == po_id).with_for_update()).scalar_one_or_none()
        if po is None:
            raise AppException(status_code=404, code="PO_NOT_FOUND", message_key="po.not_found")
        allowed = {
            PurchaseOrderStatus.DRAFT.value: {PurchaseOrderStatus.PENDING_APPROVAL.value, PurchaseOrderStatus.CANCELLED.value},
            PurchaseOrderStatus.PENDING_APPROVAL.value: {PurchaseOrderStatus.APPROVED.value, PurchaseOrderStatus.REJECTED.value},
            PurchaseOrderStatus.APPROVED.value: {PurchaseOrderStatus.ORDERED.value, PurchaseOrderStatus.CANCELLED.value},
            PurchaseOrderStatus.RECEIVED.value: {PurchaseOrderStatus.CLOSED.value},
        }
        if target_status not in allowed.get(po.status, set()):
            raise AppException(status_code=409, code="INVALID_PO_STATE", message_key="po.invalid_state")
        if target_status == PurchaseOrderStatus.APPROVED.value and po.created_by is not None:
            ensure_not_self_approval(requester_id=po.created_by, approver_id=actor_id)
            po.approved_by = actor_id

        po.status = target_status
        po.updated_at = utc_now()
        if target_status == PurchaseOrderStatus.APPROVED.value:
            self.outbox.enqueue(
                event_type="PurchaseOrderApproved",
                aggregate_type="purchase_order",
                aggregate_id=po.id,
                payload={"po_id": str(po.id), "po_reference": po.po_reference},
            )
        self.audit.record(action=f"po.{target_status.lower()}", resource_type="purchase_order", resource_id=po.id, actor_id=actor_id)
        self.db.commit()
        return po

    def receive_goods(
        self,
        po_id: uuid.UUID,
        *,
        lines: list[tuple[uuid.UUID, int, int]],
        idempotency_key: str,
        notes: str | None,
        actor_id: uuid.UUID,
    ) -> GoodsReceipt:
        existing = self.db.execute(
            select(GoodsReceipt).where(GoodsReceipt.idempotency_key == idempotency_key)
        ).scalar_one_or_none()
        if existing is not None:
            return existing

        po = self.db.execute(select(PurchaseOrder).where(PurchaseOrder.id == po_id).with_for_update()).scalar_one_or_none()
        if po is None:
            raise AppException(status_code=404, code="PO_NOT_FOUND", message_key="po.not_found")
        if po.status not in {PurchaseOrderStatus.ORDERED.value, PurchaseOrderStatus.PARTIALLY_RECEIVED.value}:
            raise AppException(status_code=409, code="INVALID_PO_STATE", message_key="po.invalid_state")

        receipt = GoodsReceipt(
            receipt_reference=f"GRN-{uuid.uuid4().hex[:10].upper()}",
            purchase_order_id=po.id,
            warehouse_id=po.warehouse_id,
            received_by=actor_id,
            idempotency_key=idempotency_key,
            notes=notes,
        )
        self.db.add(receipt)
        self.db.flush()

        for po_item_id, recv_good, recv_damaged in sorted(lines, key=lambda x: str(x[0])):
            if recv_good < 0 or recv_damaged < 0:
                self.db.rollback()
                raise InvalidQuantity()
            po_item = self.db.execute(
                select(PurchaseOrderItem)
                .where(PurchaseOrderItem.id == po_item_id, PurchaseOrderItem.purchase_order_id == po.id)
                .with_for_update()
            ).scalar_one_or_none()
            if po_item is None:
                self.db.rollback()
                raise AppException(status_code=404, code="PO_ITEM_NOT_FOUND", message_key="po.not_found")

            remaining = po_item.ordered_quantity - po_item.received_quantity - po_item.damaged_quantity
            if recv_good + recv_damaged > remaining:
                self.db.rollback()
                raise InvalidQuantity(details={"remaining_to_receive": remaining})

            wh_inv = self.db.execute(
                select(WarehouseInventory)
                .where(
                    WarehouseInventory.warehouse_id == po.warehouse_id,
                    WarehouseInventory.product_id == po_item.product_id,
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            ).scalar_one_or_none()
            if wh_inv is None:
                wh_inv = WarehouseInventory(
                    warehouse_id=po.warehouse_id,
                    product_id=po_item.product_id,
                    on_hand_quantity=0,
                    reserved_quantity=0,
                    damaged_quantity=0,
                    in_transit_quantity=0,
                    unit_cost=po_item.unit_price,
                    version=1,
                )
                self.db.add(wh_inv)
                self.db.flush()

            before_oh = wh_inv.on_hand_quantity
            before_res = wh_inv.reserved_quantity
            wh_inv.on_hand_quantity += recv_good + recv_damaged
            wh_inv.damaged_quantity += recv_damaged
            wh_inv.unit_cost = po_item.unit_price
            wh_inv.version += 1
            po_item.received_quantity += recv_good
            po_item.damaged_quantity += recv_damaged

            self.db.add(
                GoodsReceiptItem(
                    goods_receipt_id=receipt.id,
                    purchase_order_item_id=po_item.id,
                    product_id=po_item.product_id,
                    received_quantity=recv_good,
                    damaged_quantity=recv_damaged,
                )
            )
            if recv_good + recv_damaged > 0:
                self.db.add(
                    InventoryMovement(
                        product_id=po_item.product_id,
                        warehouse_id=po.warehouse_id,
                        movement_type=MovementType.GOODS_RECEIPT.value,
                        quantity=recv_good + recv_damaged,
                        on_hand_before=before_oh,
                        on_hand_after=wh_inv.on_hand_quantity,
                        reserved_before=before_res,
                        reserved_after=wh_inv.reserved_quantity,
                        reference_type="goods_receipt",
                        reference_id=str(receipt.id),
                        actor_id=actor_id,
                        reason=f"Receipt for {po.po_reference}",
                        correlation_id=request_id_var.get(),
                    )
                )

        all_items = list(
            self.db.execute(select(PurchaseOrderItem).where(PurchaseOrderItem.purchase_order_id == po.id))
            .scalars()
            .all()
        )
        all_done = all(
            (i.received_quantity + i.damaged_quantity) >= i.ordered_quantity for i in all_items
        )
        po.status = PurchaseOrderStatus.RECEIVED.value if all_done else PurchaseOrderStatus.PARTIALLY_RECEIVED.value
        po.updated_at = utc_now()

        self.outbox.enqueue(
            event_type="GoodsReceived",
            aggregate_type="purchase_order",
            aggregate_id=po.id,
            payload={"po_id": str(po.id), "receipt_reference": receipt.receipt_reference},
        )
        self.audit.record(action="po.goods_received", resource_type="goods_receipt", resource_id=receipt.id, actor_id=actor_id)
        self.db.commit()
        return receipt
