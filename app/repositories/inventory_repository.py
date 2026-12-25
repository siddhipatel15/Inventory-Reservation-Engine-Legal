"""Database access repository for inventory items / products."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session

from app.models.inventory import Inventory


class InventoryRepository:
    """Encapsulates SQLAlchemy queries for the inventory table."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, item: Inventory) -> Inventory:
        self.db.add(item)
        self.db.flush()
        return item

    def get_by_id(self, inventory_id: uuid.UUID) -> Inventory | None:
        stmt = select(Inventory).where(Inventory.id == inventory_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_id_for_update(self, inventory_id: uuid.UUID) -> Inventory | None:
        """Acquire a PostgreSQL row-level FOR UPDATE lock on an inventory row."""
        stmt = (
            select(Inventory)
            .where(Inventory.id == inventory_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def get_many_for_update(self, inventory_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, Inventory]:
        """Acquire row-level FOR UPDATE locks in deterministic ascending UUID order."""
        sorted_ids = sorted(set(inventory_ids))
        if not sorted_ids:
            return {}
        stmt = (
            select(Inventory)
            .where(Inventory.id.in_(sorted_ids))
            .order_by(Inventory.id.asc())
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        rows = list(self.db.execute(stmt).scalars().all())
        return {row.id: row for row in rows}

    def get_by_sku(self, sku: str) -> Inventory | None:
        stmt = select(Inventory).where(Inventory.sku == sku)
        return self.db.execute(stmt).scalar_one_or_none()

    def list_items(
        self,
        *,
        page: int,
        page_size: int,
        search: str | None = None,
        category: str | None = None,
        category_id: uuid.UUID | None = None,
        supplier_id: uuid.UUID | None = None,
        stock_status: str | None = None,
        include_inactive: bool = False,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> tuple[list[Inventory], int]:
        filters = []
        if not include_inactive:
            filters.append(Inventory.is_active.is_(True))
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(or_(Inventory.sku.ilike(pattern), Inventory.name.ilike(pattern)))
        if category:
            filters.append(Inventory.category == category.strip())
        if category_id is not None:
            filters.append(Inventory.category_id == category_id)
        if supplier_id is not None:
            filters.append(Inventory.supplier_id == supplier_id)
        if stock_status:
            status_norm = stock_status.strip().upper()
            avail_expr = Inventory.total_stock - Inventory.reserved_stock
            if status_norm == "OUT_OF_STOCK":
                filters.append(avail_expr <= 0)
            elif status_norm == "LOW_STOCK":
                filters.append(avail_expr > 0)
                filters.append(avail_expr <= Inventory.low_stock_threshold)
            elif status_norm == "IN_STOCK":
                filters.append(avail_expr > Inventory.low_stock_threshold)

        sort_map = {
            "name": Inventory.name,
            "sku": Inventory.sku,
            "total_stock": Inventory.total_stock,
            "reserved_stock": Inventory.reserved_stock,
            "available_stock": Inventory.total_stock - Inventory.reserved_stock,
            "updated_at": Inventory.updated_at,
            "created_at": Inventory.created_at,
        }
        sort_col = sort_map.get(sort_by, Inventory.created_at)
        order_fn = asc if sort_order.lower() == "asc" else desc

        count_stmt = select(func.count(Inventory.id))
        items_stmt = select(Inventory)
        if filters:
            count_stmt = count_stmt.where(*filters)
            items_stmt = items_stmt.where(*filters)

        total = int(self.db.execute(count_stmt).scalar_one())
        offset = (page - 1) * page_size
        items_stmt = items_stmt.order_by(order_fn(sort_col), Inventory.sku.asc())
        items_stmt = items_stmt.offset(offset).limit(page_size)
        items = list(self.db.execute(items_stmt).scalars().all())
        return items, total

    def list_low_stock(self, *, page: int = 1, page_size: int = 50) -> tuple[list[Inventory], int]:
        avail_expr = Inventory.total_stock - Inventory.reserved_stock
        condition = (Inventory.is_active.is_(True)) & (avail_expr <= Inventory.low_stock_threshold)
        total = int(self.db.execute(select(func.count(Inventory.id)).where(condition)).scalar_one())
        offset = (page - 1) * page_size
        stmt = (
            select(Inventory)
            .where(condition)
            .order_by(avail_expr.asc(), Inventory.sku.asc())
            .offset(offset)
            .limit(page_size)
        )
        return list(self.db.execute(stmt).scalars().all()), total
