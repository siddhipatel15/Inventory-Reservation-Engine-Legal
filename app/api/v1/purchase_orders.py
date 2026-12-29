"""Purchase order management, retry-safe goods receipt, and PDF export endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Header, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_language, require_permission
from app.core.exceptions import AppException
from app.i18n.translator import translator
from app.models.enterprise import PurchaseOrder, PurchaseOrderItem
from app.models.enums import PurchaseOrderStatus
from app.models.user import User
from app.reporting.exporter import export_pdf_bytes
from app.schemas.common import ApiResponse
from app.services.procurement_service import ProcurementService

router = APIRouter(prefix="/purchase-orders", tags=["Procurement"])


class PoItemIn(BaseModel):
    product_id: uuid.UUID
    ordered_quantity: int = Field(..., gt=0)
    unit_price: Decimal = Field(..., ge=0)


class PoCreate(BaseModel):
    supplier_id: uuid.UUID
    warehouse_id: uuid.UUID
    items: list[PoItemIn] = Field(..., min_length=1, max_length=100)
    tax_rate_percent: Decimal = Field(default=Decimal("0.00"), ge=0, le=100)
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    currency: str = Field(default="USD", max_length=8)
    expected_delivery_date: datetime | None = None
    notes: str | None = None


class GoodsReceiptLineIn(BaseModel):
    purchase_order_item_id: uuid.UUID
    received_quantity: int = Field(..., ge=0)
    damaged_quantity: int = Field(default=0, ge=0)


class GoodsReceiptIn(BaseModel):
    lines: list[GoodsReceiptLineIn] = Field(..., min_length=1)
    notes: str | None = None


@router.get("", response_model=ApiResponse[list[dict[str, Any]]])
def list_pos(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("procurement:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(PurchaseOrder).order_by(PurchaseOrder.created_at.desc()).limit(100)).scalars().all())
    return ApiResponse(
        success=True,
        code="POS_LISTED",
        message=translator.translate("po.listed", language=language),
        data=[
            {
                "id": str(p.id),
                "po_reference": p.po_reference,
                "supplier_id": str(p.supplier_id),
                "warehouse_id": str(p.warehouse_id),
                "status": p.status,
                "currency": p.currency,
                "subtotal_amount": str(p.subtotal_amount),
                "tax_amount": str(p.tax_amount),
                "discount_amount": str(p.discount_amount),
                "total_amount": str(p.total_amount),
                "created_at": p.created_at.isoformat(),
            }
            for p in rows
        ],
    )


@router.post("", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_po(
    payload: PoCreate,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("procurement:write")),
) -> ApiResponse[dict[str, Any]]:
    po = ProcurementService(db).create_po(
        supplier_id=payload.supplier_id,
        warehouse_id=payload.warehouse_id,
        items=[(i.product_id, i.ordered_quantity, i.unit_price) for i in payload.items],
        tax_rate_percent=payload.tax_rate_percent,
        discount_amount=payload.discount_amount,
        currency=payload.currency,
        expected_delivery_date=payload.expected_delivery_date,
        notes=payload.notes,
        actor_id=user.id,
    )
    return ApiResponse(
        success=True,
        code="PO_CREATED",
        message=translator.translate("po.created", language=language),
        data={"id": str(po.id), "po_reference": po.po_reference, "status": po.status, "total_amount": str(po.total_amount)},
    )


@router.post("/{po_id}/submit", response_model=ApiResponse[dict[str, Any]])
def submit_po(po_id: uuid.UUID, db: Session = Depends(get_db), language: str = Depends(get_language), user: User = Depends(require_permission("procurement:write"))) -> ApiResponse[dict[str, Any]]:
    po = ProcurementService(db).transition_status(po_id, PurchaseOrderStatus.PENDING_APPROVAL.value, user.id)
    return ApiResponse(success=True, code="PO_SUBMITTED", message=translator.translate("po.updated", language=language), data={"id": str(po.id), "status": po.status})


@router.post("/{po_id}/approve", response_model=ApiResponse[dict[str, Any]])
def approve_po(po_id: uuid.UUID, db: Session = Depends(get_db), language: str = Depends(get_language), user: User = Depends(require_permission("procurement:approve"))) -> ApiResponse[dict[str, Any]]:
    po = ProcurementService(db).transition_status(po_id, PurchaseOrderStatus.APPROVED.value, user.id)
    return ApiResponse(success=True, code="PO_APPROVED", message=translator.translate("po.updated", language=language), data={"id": str(po.id), "status": po.status})


@router.post("/{po_id}/order", response_model=ApiResponse[dict[str, Any]])
def mark_po_ordered(po_id: uuid.UUID, db: Session = Depends(get_db), language: str = Depends(get_language), user: User = Depends(require_permission("procurement:write"))) -> ApiResponse[dict[str, Any]]:
    po = ProcurementService(db).transition_status(po_id, PurchaseOrderStatus.ORDERED.value, user.id)
    return ApiResponse(success=True, code="PO_ORDERED", message=translator.translate("po.updated", language=language), data={"id": str(po.id), "status": po.status})


@router.post("/{po_id}/receive", response_model=ApiResponse[dict[str, Any]])
def receive_po_goods(
    po_id: uuid.UUID,
    payload: GoodsReceiptIn,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=128),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("procurement:receive")),
) -> ApiResponse[dict[str, Any]]:
    grn = ProcurementService(db).receive_goods(
        po_id,
        lines=[(l.purchase_order_item_id, l.received_quantity, l.damaged_quantity) for l in payload.lines],
        idempotency_key=idempotency_key.strip(),
        notes=payload.notes,
        actor_id=user.id,
    )
    return ApiResponse(
        success=True,
        code="GOODS_RECEIVED",
        message=translator.translate("po.received", language=language),
        data={"id": str(grn.id), "receipt_reference": grn.receipt_reference},
    )


@router.get("/{po_id}/pdf")
def download_po_pdf(
    po_id: uuid.UUID,
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("procurement:read")),
) -> Response:
    po = db.get(PurchaseOrder, po_id)
    if po is None:
        raise AppException(status_code=404, code="PO_NOT_FOUND", message_key="po.not_found")
    items = list(db.execute(select(PurchaseOrderItem).where(PurchaseOrderItem.purchase_order_id == po_id)).scalars().all())
    pdf = export_pdf_bytes(
        title=f"Purchase Order {po.po_reference} ({po.status})",
        headers=["Product ID", "Ordered", "Received", "Damaged", "Unit Price", "Line Total"],
        rows=[[str(i.product_id), i.ordered_quantity, i.received_quantity, i.damaged_quantity, str(i.unit_price), str(i.line_total)] for i in items],
    )
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{po.po_reference}.pdf"'},
    )
