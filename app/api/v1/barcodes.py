"""Barcode (Code 128), QR code, printable label PDF, and identifier lookup endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_language, require_permission
from app.core.exceptions import AppException
from app.i18n.translator import translator
from app.models.enterprise import StockTransfer, Warehouse
from app.models.inventory import Inventory
from app.models.reservation import Reservation
from app.models.user import User
from app.reporting.barcodes import (
    generate_code128_svg,
    generate_label_pdf,
    generate_qr_png,
)
from app.schemas.common import ApiResponse

router = APIRouter(prefix="/barcodes", tags=["Barcode & QR"])


@router.get("/code128/{code_value}")
def code128_svg(
    code_value: str,
    _user: User = Depends(require_permission("barcodes:read")),
) -> Response:
    try:
        svg = generate_code128_svg(code_value)
    except ValueError as exc:
        raise AppException(status_code=400, code="INVALID_CODE", message_key="validation.failed") from exc
    return Response(content=svg, media_type="image/svg+xml")


@router.get("/qr/{code_value}")
def qr_png(
    code_value: str,
    _user: User = Depends(require_permission("barcodes:read")),
) -> Response:
    try:
        png = generate_qr_png(code_value)
    except ValueError as exc:
        raise AppException(status_code=400, code="INVALID_CODE", message_key="validation.failed") from exc
    return Response(content=png, media_type="image/png")


@router.get("/label/{code_value}")
def printable_label_pdf(
    code_value: str,
    title: str = Query(default="LegalVault Inventory Label", max_length=80),
    _user: User = Depends(require_permission("barcodes:read")),
) -> Response:
    try:
        pdf = generate_label_pdf(title=title, code_value=code_value)
    except ValueError as exc:
        raise AppException(status_code=400, code="INVALID_CODE", message_key="validation.failed") from exc
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="label-{code_value[:24]}.pdf"'},
    )


@router.get("/lookup/{identifier}", response_model=ApiResponse[dict[str, Any]])
def lookup_identifier(
    identifier: str,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("barcodes:read")),
) -> ApiResponse[dict[str, Any]]:
    code = identifier.strip()
    prod = db.execute(select(Inventory).where(Inventory.sku == code)).scalar_one_or_none()
    if prod is not None:
        return ApiResponse(
            success=True,
            code="BARCODE_MATCHED",
            message=translator.translate("inventory.retrieved", language=language),
            data={
                "type": "product",
                "id": str(prod.id),
                "code": prod.sku,
                "name": prod.name,
                "available_stock": prod.available_stock,
            },
        )
    wh = db.execute(select(Warehouse).where(Warehouse.code == code.upper())).scalar_one_or_none()
    if wh is not None:
        return ApiResponse(
            success=True,
            code="BARCODE_MATCHED",
            message=translator.translate("warehouse.listed", language=language),
            data={"type": "warehouse", "id": str(wh.id), "code": wh.code, "name": wh.name},
        )
    tr = db.execute(select(StockTransfer).where(StockTransfer.transfer_reference == code.upper())).scalar_one_or_none()
    if tr is not None:
        return ApiResponse(
            success=True,
            code="BARCODE_MATCHED",
            message=translator.translate("transfer.listed", language=language),
            data={"type": "stock_transfer", "id": str(tr.id), "code": tr.transfer_reference, "status": tr.status},
        )
    res = db.execute(select(Reservation).where(Reservation.reservation_reference == code.upper())).scalar_one_or_none()
    if res is not None:
        return ApiResponse(
            success=True,
            code="BARCODE_MATCHED",
            message=translator.translate("reservation.retrieved", language=language),
            data={"type": "reservation", "id": str(res.id), "code": res.reservation_reference, "status": res.status},
        )
    raise AppException(status_code=404, code="BARCODE_NOT_FOUND", message_key="inventory.not_found")
