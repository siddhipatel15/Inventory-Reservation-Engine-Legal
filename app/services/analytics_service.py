"""SQL aggregate analytics service and formula-injection-safe CSV export."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import ReservationStatus
from app.models.inventory import Inventory
from app.models.inventory_transaction import InventoryTransaction
from app.models.order import Order
from app.models.reservation import Reservation
from app.utils.datetime_utils import utc_now

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection by prefixing risky leading characters."""
    text = "" if value is None else str(value)
    if text and text[0] in _CSV_FORMULA_PREFIXES:
        return "'" + text
    return text


class AnalyticsService:
    """Computes dashboard aggregates directly in PostgreSQL without full table dumps."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def overview(self, *, days: int = 30) -> dict[str, Any]:
        since = utc_now() - timedelta(days=days)
        inv_row = self.db.execute(
            select(
                func.count(Inventory.id),
                func.coalesce(func.sum(Inventory.total_stock), 0),
                func.coalesce(func.sum(Inventory.reserved_stock), 0),
            ).where(Inventory.is_active.is_(True))
        ).one()
        total_products = int(inv_row[0])
        total_quantity = int(inv_row[1])
        reserved_quantity = int(inv_row[2])
        available_quantity = max(0, total_quantity - reserved_quantity)

        avail_expr = Inventory.total_stock - Inventory.reserved_stock
        low_stock_count = int(
            self.db.execute(
                select(func.count(Inventory.id)).where(
                    Inventory.is_active.is_(True),
                    avail_expr > 0,
                    avail_expr <= Inventory.low_stock_threshold,
                )
            ).scalar_one()
        )
        out_of_stock_count = int(
            self.db.execute(
                select(func.count(Inventory.id)).where(
                    Inventory.is_active.is_(True),
                    avail_expr <= 0,
                )
            ).scalar_one()
        )

        status_rows = self.db.execute(
            select(Reservation.status, func.count(Reservation.id))
            .where(Reservation.created_at >= since)
            .group_by(Reservation.status)
        ).all()
        status_counts: dict[str, int] = {row[0]: int(row[1]) for row in status_rows}
        pending = status_counts.get(ReservationStatus.ACTIVE.value, 0)
        confirmed = status_counts.get(ReservationStatus.CONFIRMED.value, 0)
        cancelled = status_counts.get(ReservationStatus.CANCELLED.value, 0)
        expired = status_counts.get(ReservationStatus.EXPIRED.value, 0)
        eligible = confirmed + cancelled + expired
        total_res = pending + eligible

        def _rate(num: int, den: int) -> float:
            return round((num / den) * 100.0, 2) if den > 0 else 0.0

        category_rows = self.db.execute(
            select(
                Inventory.category,
                func.count(Inventory.id),
                func.coalesce(func.sum(Inventory.total_stock), 0),
                func.coalesce(func.sum(Inventory.reserved_stock), 0),
            )
            .where(Inventory.is_active.is_(True))
            .group_by(Inventory.category)
            .order_by(Inventory.category.asc())
        ).all()

        dept_rows = self.db.execute(
            select(
                func.coalesce(Order.department, "Unassigned"),
                func.count(Order.id),
            )
            .where(Order.created_at >= since)
            .group_by(func.coalesce(Order.department, "Unassigned"))
            .order_by(func.count(Order.id).desc())
            .limit(10)
        ).all()

        return {
            "window_days": days,
            "total_products": total_products,
            "total_inventory_quantity": total_quantity,
            "available_stock": available_quantity,
            "reserved_stock": reserved_quantity,
            "inventory_utilization_percent": _rate(reserved_quantity, total_quantity),
            "low_stock_products": low_stock_count,
            "out_of_stock_products": out_of_stock_count,
            "pending_reservations": pending,
            "confirmed_reservations": confirmed,
            "cancelled_reservations": cancelled,
            "expired_reservations": expired,
            "total_reservations": total_res,
            "reservation_confirmation_rate": _rate(confirmed, eligible),
            "reservation_expiry_rate": _rate(expired, eligible),
            "reservation_cancellation_rate": _rate(cancelled, eligible),
            "inventory_by_category": [
                {
                    "category": str(r[0]),
                    "product_count": int(r[1]),
                    "total_stock": int(r[2]),
                    "reserved_stock": int(r[3]),
                    "available_stock": max(0, int(r[2]) - int(r[3])),
                }
                for r in category_rows
            ],
            "department_usage": [
                {"department": str(r[0]), "order_count": int(r[1])} for r in dept_rows
            ],
        }

    def reservation_trends(self, *, days: int = 30) -> list[dict[str, Any]]:
        since = utc_now() - timedelta(days=days)
        day_bucket = func.date_trunc("day", Reservation.created_at)
        rows = self.db.execute(
            select(day_bucket, Reservation.status, func.count(Reservation.id))
            .where(Reservation.created_at >= since)
            .group_by(day_bucket, Reservation.status)
            .order_by(day_bucket.asc())
        ).all()
        grouped: dict[str, dict[str, Any]] = {}
        for ts, st, cnt in rows:
            date_str = ts.date().isoformat() if isinstance(ts, datetime) else str(ts)[:10]
            bucket = grouped.setdefault(
                date_str,
                {"date": date_str, "ACTIVE": 0, "CONFIRMED": 0, "CANCELLED": 0, "EXPIRED": 0},
            )
            bucket[str(st)] = int(cnt)
        return list(grouped.values())

    def stock_movements(self, *, days: int = 30) -> list[dict[str, Any]]:
        since = utc_now() - timedelta(days=days)
        day_bucket = func.date_trunc("day", InventoryTransaction.created_at)
        rows = self.db.execute(
            select(
                day_bucket,
                InventoryTransaction.transaction_type,
                func.coalesce(func.sum(InventoryTransaction.quantity), 0),
            )
            .where(InventoryTransaction.created_at >= since)
            .group_by(day_bucket, InventoryTransaction.transaction_type)
            .order_by(day_bucket.asc())
        ).all()
        grouped: dict[str, dict[str, Any]] = {}
        for ts, tx_type, qty in rows:
            date_str = ts.date().isoformat() if isinstance(ts, datetime) else str(ts)[:10]
            bucket = grouped.setdefault(date_str, {"date": date_str})
            bucket[str(tx_type)] = int(qty)
        return list(grouped.values())

    def product_usage(self, *, days: int = 30, limit: int = 10) -> list[dict[str, Any]]:
        since = utc_now() - timedelta(days=days)
        rows = self.db.execute(
            select(
                Inventory.id,
                Inventory.sku,
                Inventory.name,
                func.count(Reservation.id),
                func.coalesce(func.sum(Reservation.quantity), 0),
            )
            .join(Reservation, Reservation.inventory_id == Inventory.id)
            .where(Reservation.created_at >= since)
            .group_by(Inventory.id, Inventory.sku, Inventory.name)
            .order_by(func.sum(Reservation.quantity).desc())
            .limit(limit)
        ).all()
        return [
            {
                "product_id": str(r[0]),
                "sku": str(r[1]),
                "name": str(r[2]),
                "reservation_count": int(r[3]),
                "total_reserved_quantity": int(r[4]),
            }
            for r in rows
        ]

    def export_product_usage_csv(self, *, days: int = 30, limit: int = 50) -> str:
        """Render formula-safe CSV for authorized analytics exports."""
        rows = self.product_usage(days=days, limit=limit)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["product_id", "sku", "name", "reservation_count", "total_reserved_quantity"])
        for row in rows:
            writer.writerow(
                [
                    sanitize_csv_cell(row["product_id"]),
                    sanitize_csv_cell(row["sku"]),
                    sanitize_csv_cell(row["name"]),
                    row["reservation_count"],
                    row["total_reserved_quantity"],
                ]
            )
        return buf.getvalue()
