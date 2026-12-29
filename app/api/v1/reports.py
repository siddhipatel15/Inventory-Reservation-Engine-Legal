"""Multi-format enterprise report exports: CSV (formula-safe), Excel, and PDF."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_language, require_permission
from app.core.exceptions import AppException
from app.i18n.translator import translator
from app.models.audit_log import AuditLog
from app.models.enterprise import PurchaseOrder, ReorderRecommendation, ReportJob, StockTransfer
from app.models.inventory import Inventory
from app.models.reservation import Reservation
from app.models.user import User
from app.reporting.exporter import export_csv_bytes, export_excel_bytes, export_pdf_bytes
from app.schemas.common import ApiResponse

router = APIRouter(prefix="/reports", tags=["Reports"])


def _build_report_data(db: Session, report_type: str) -> tuple[str, list[str], list[list[Any]]]:
    if report_type == "inventory":
        rows = list(db.execute(select(Inventory).order_by(Inventory.sku.asc()).limit(500)).scalars().all())
        return (
            "Inventory Availability Report",
            ["SKU", "Name", "Category", "Total", "Reserved", "Available", "Threshold"],
            [[r.sku, r.name, r.category, r.total_stock, r.reserved_stock, r.available_stock, r.low_stock_threshold] for r in rows],
        )
    if report_type == "low-stock":
        avail = Inventory.total_stock - Inventory.reserved_stock
        rows = list(
            db.execute(select(Inventory).where(Inventory.is_active.is_(True), avail <= Inventory.low_stock_threshold).limit(500))
            .scalars()
            .all()
        )
        return (
            "Low-Stock Report",
            ["SKU", "Name", "Category", "Available", "Threshold"],
            [[r.sku, r.name, r.category, r.available_stock, r.low_stock_threshold] for r in rows],
        )
    if report_type == "reservations":
        rows = list(db.execute(select(Reservation).order_by(Reservation.created_at.desc()).limit(500)).scalars().all())
        return (
            "Reservation History Report",
            ["Reference", "Product ID", "Qty", "Status", "Expires At"],
            [[r.reservation_reference or str(r.id)[:8], str(r.inventory_id), r.quantity, r.status, r.expires_at.isoformat()] for r in rows],
        )
    if report_type == "purchase-orders":
        rows = list(db.execute(select(PurchaseOrder).order_by(PurchaseOrder.created_at.desc()).limit(500)).scalars().all())
        return (
            "Purchase Orders Report",
            ["PO Ref", "Status", "Currency", "Subtotal", "Tax", "Discount", "Total"],
            [[p.po_reference, p.status, p.currency, str(p.subtotal_amount), str(p.tax_amount), str(p.discount_amount), str(p.total_amount)] for p in rows],
        )
    if report_type == "transfers":
        rows = list(db.execute(select(StockTransfer).order_by(StockTransfer.created_at.desc()).limit(500)).scalars().all())
        return (
            "Stock Transfers Report",
            ["Transfer Ref", "Source WH", "Dest WH", "Status", "Created At"],
            [[t.transfer_reference, str(t.source_warehouse_id), str(t.destination_warehouse_id), t.status, t.created_at.isoformat()] for t in rows],
        )
    if report_type == "reorder":
        rows = list(db.execute(select(ReorderRecommendation).order_by(ReorderRecommendation.created_at.desc()).limit(500)).scalars().all())
        return (
            "Reorder Recommendations Report",
            ["Product ID", "Warehouse ID", "Position", "ROP", "Recommended Qty", "Urgency", "Status"],
            [[str(r.product_id), str(r.warehouse_id), r.inventory_position, r.reorder_point, r.recommended_quantity, r.urgency, r.status] for r in rows],
        )
    if report_type == "audit":
        rows = list(db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(500)).scalars().all())
        return (
            "Audit Activity Report",
            ["Action", "Resource", "Outcome", "Request ID", "Created At"],
            [[a.action, a.resource_type, a.outcome, a.request_id or "", a.created_at.isoformat()] for a in rows],
        )
    raise AppException(status_code=400, code="INVALID_REPORT_TYPE", message_key="validation.failed")


@router.get("/export/{report_type}")
def export_report(
    report_type: str,
    fmt: str = Query(default="csv", pattern="^(csv|xlsx|pdf)$"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permission("reports:export")),
) -> Response:
    title, headers, rows = _build_report_data(db, report_type)
    db.add(ReportJob(report_type=report_type, export_format=fmt, status="COMPLETED", filters_json={}, requested_by=user.id))
    db.commit()

    if fmt == "csv":
        return Response(
            content=export_csv_bytes(headers, rows),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{report_type}.csv"'},
        )
    if fmt == "xlsx":
        return Response(
            content=export_excel_bytes(title, headers, rows),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{report_type}.xlsx"'},
        )
    return Response(
        content=export_pdf_bytes(title, headers, rows),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{report_type}.pdf"'},
    )


@router.get("/jobs", response_model=ApiResponse[list[dict[str, Any]]])
def list_report_jobs(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("reports:export")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(ReportJob).order_by(ReportJob.created_at.desc()).limit(50)).scalars().all())
    return ApiResponse(
        success=True,
        code="REPORT_JOBS_LISTED",
        message=translator.translate("analytics.retrieved", language=language),
        data=[
            {
                "id": str(j.id),
                "report_type": j.report_type,
                "export_format": j.export_format,
                "status": j.status,
                "created_at": j.created_at.isoformat(),
            }
            for j in rows
        ],
    )
