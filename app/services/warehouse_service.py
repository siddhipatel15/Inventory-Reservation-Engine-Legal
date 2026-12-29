"""Multi-branch and multi-warehouse inventory management service."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppException, InvalidQuantity, InvalidStockAdjustment, InventoryNotFound
from app.core.logging import request_id_var
from app.models.enterprise import (
    Branch,
    InventoryMovement,
    StockTransfer,
    Warehouse,
    WarehouseInventory,
    WarehouseUserAssignment,
)
from app.models.enums import AuditOutcome, MovementType, TransferStatus
from app.models.inventory import Inventory
from app.services.audit_service import AuditService
from app.utils.datetime_utils import utc_now


class WarehouseService:
    """Manages branches, warehouses, user assignments, and warehouse stock balances."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditService(db)

    def create_branch(
        self, *, code: str, name: str, city: str | None, address: str | None, actor_id: uuid.UUID
    ) -> Branch:
        branch = Branch(code=code.strip().upper(), name=name.strip(), city=city, address=address, is_active=True)
        try:
            self.db.add(branch)
            self.db.flush()
            self.audit.record(action="branch.created", resource_type="branch", resource_id=branch.id, actor_id=actor_id)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise AppException(status_code=409, code="DUPLICATE_BRANCH", message_key="warehouse.duplicate_code") from exc
        return branch

    def list_branches(self) -> list[Branch]:
        return list(self.db.execute(select(Branch).order_by(Branch.code.asc())).scalars().all())

    def create_warehouse(
        self,
        *,
        branch_id: uuid.UUID,
        code: str,
        name: str,
        location: str | None,
        manager_id: uuid.UUID | None,
        capacity_units: int | None,
        actor_id: uuid.UUID,
    ) -> Warehouse:
        if self.db.get(Branch, branch_id) is None:
            raise AppException(status_code=404, code="BRANCH_NOT_FOUND", message_key="warehouse.branch_not_found")
        wh = Warehouse(
            branch_id=branch_id,
            code=code.strip().upper(),
            name=name.strip(),
            location=location,
            manager_id=manager_id,
            capacity_units=capacity_units,
            is_active=True,
        )
        try:
            self.db.add(wh)
            self.db.flush()
            self.audit.record(action="warehouse.created", resource_type="warehouse", resource_id=wh.id, actor_id=actor_id)
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise AppException(status_code=409, code="DUPLICATE_WAREHOUSE", message_key="warehouse.duplicate_code") from exc
        return wh

    def list_warehouses(self, *, branch_id: uuid.UUID | None = None, include_inactive: bool = False) -> list[Warehouse]:
        stmt = select(Warehouse)
        if branch_id is not None:
            stmt = stmt.where(Warehouse.branch_id == branch_id)
        if not include_inactive:
            stmt = stmt.where(Warehouse.is_active.is_(True))
        return list(self.db.execute(stmt.order_by(Warehouse.code.asc())).scalars().all())

    def deactivate_warehouse(self, *, warehouse_id: uuid.UUID, actor_id: uuid.UUID) -> Warehouse:
        wh = self.db.execute(select(Warehouse).where(Warehouse.id == warehouse_id).with_for_update()).scalar_one_or_none()
        if wh is None:
            raise AppException(status_code=404, code="WAREHOUSE_NOT_FOUND", message_key="warehouse.not_found")

        open_reserved = int(
            self.db.execute(
                select(func.coalesce(func.sum(WarehouseInventory.reserved_quantity), 0)).where(
                    WarehouseInventory.warehouse_id == warehouse_id
                )
            ).scalar_one()
        )
        open_transfers = int(
            self.db.execute(
                select(func.count(StockTransfer.id)).where(
                    (StockTransfer.source_warehouse_id == warehouse_id)
                    | (StockTransfer.destination_warehouse_id == warehouse_id),
                    StockTransfer.status.in_(
                        [
                            TransferStatus.PENDING_APPROVAL.value,
                            TransferStatus.APPROVED.value,
                            TransferStatus.DISPATCHED.value,
                            TransferStatus.IN_TRANSIT.value,
                        ]
                    ),
                )
            ).scalar_one()
        )
        if open_reserved > 0 or open_transfers > 0:
            self.db.rollback()
            raise AppException(
                status_code=409,
                code="WAREHOUSE_HAS_ACTIVE_HOLDS",
                message_key="warehouse.deactivate_blocked",
                details={"open_reserved": open_reserved, "open_transfers": open_transfers},
            )

        wh.is_active = False
        wh.updated_at = utc_now()
        self.audit.record(action="warehouse.deactivated", resource_type="warehouse", resource_id=wh.id, actor_id=actor_id)
        self.db.commit()
        return wh

    def assign_user(
        self, *, warehouse_id: uuid.UUID, user_id: uuid.UUID, assignment_role: str, actor_id: uuid.UUID
    ) -> WarehouseUserAssignment:
        row = WarehouseUserAssignment(warehouse_id=warehouse_id, user_id=user_id, assignment_role=assignment_role)
        try:
            self.db.add(row)
            self.db.flush()
            self.audit.record(
                action="warehouse.user_assigned",
                resource_type="warehouse",
                resource_id=warehouse_id,
                actor_id=actor_id,
                metadata={"assigned_user_id": str(user_id), "role": assignment_role},
            )
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise AppException(status_code=409, code="ASSIGNMENT_EXISTS", message_key="warehouse.duplicate_code") from exc
        return row

    def list_warehouse_inventory(
        self,
        *,
        warehouse_id: uuid.UUID | None = None,
        product_id: uuid.UUID | None = None,
    ) -> list[WarehouseInventory]:
        stmt = select(WarehouseInventory)
        if warehouse_id is not None:
            stmt = stmt.where(WarehouseInventory.warehouse_id == warehouse_id)
        if product_id is not None:
            stmt = stmt.where(WarehouseInventory.product_id == product_id)
        return list(self.db.execute(stmt.order_by(WarehouseInventory.updated_at.desc())).scalars().all())

    def adjust_warehouse_stock(
        self,
        *,
        warehouse_id: uuid.UUID,
        product_id: uuid.UUID,
        delta: int,
        damaged_delta: int = 0,
        reorder_level: int | None = None,
        safety_stock: int | None = None,
        unit_cost: Decimal | None = None,
        reason: str,
        actor_id: uuid.UUID,
    ) -> WarehouseInventory:
        if self.db.get(Warehouse, warehouse_id) is None:
            raise AppException(status_code=404, code="WAREHOUSE_NOT_FOUND", message_key="warehouse.not_found")
        if self.db.get(Inventory, product_id) is None:
            raise InventoryNotFound(details={"inventory_id": str(product_id)})

        row = self.db.execute(
            select(WarehouseInventory)
            .where(
                WarehouseInventory.warehouse_id == warehouse_id,
                WarehouseInventory.product_id == product_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        ).scalar_one_or_none()
        if row is None:
            row = WarehouseInventory(
                warehouse_id=warehouse_id,
                product_id=product_id,
                on_hand_quantity=0,
                reserved_quantity=0,
                damaged_quantity=0,
                in_transit_quantity=0,
                reorder_level=reorder_level if reorder_level is not None else 10,
                safety_stock=safety_stock if safety_stock is not None else 5,
                unit_cost=unit_cost,
                version=1,
            )
            self.db.add(row)
            self.db.flush()

        before_on_hand = row.on_hand_quantity
        before_reserved = row.reserved_quantity
        new_on_hand = before_on_hand + delta
        new_damaged = row.damaged_quantity + damaged_delta
        if new_on_hand < 0 or new_damaged < 0:
            self.db.rollback()
            raise InvalidQuantity(message_key="validation.negative_stock")
        if row.reserved_quantity + new_damaged > new_on_hand:
            self.db.rollback()
            raise InvalidStockAdjustment(
                params={"target_stock": new_on_hand, "reserved_stock": row.reserved_quantity + new_damaged}
            )

        row.on_hand_quantity = new_on_hand
        row.damaged_quantity = new_damaged
        if reorder_level is not None:
            row.reorder_level = reorder_level
        if safety_stock is not None:
            row.safety_stock = safety_stock
        if unit_cost is not None:
            row.unit_cost = unit_cost
        row.version += 1
        row.updated_at = utc_now()

        move_qty = abs(delta) if delta != 0 else abs(damaged_delta)
        if move_qty > 0:
            self.db.add(
                InventoryMovement(
                    product_id=product_id,
                    warehouse_id=warehouse_id,
                    movement_type=(
                        MovementType.DAMAGED_STOCK.value
                        if damaged_delta != 0 and delta == 0
                        else MovementType.STOCK_ADJUSTMENT.value
                    ),
                    quantity=move_qty,
                    on_hand_before=before_on_hand,
                    on_hand_after=new_on_hand,
                    reserved_before=before_reserved,
                    reserved_after=row.reserved_quantity,
                    reference_type="warehouse_adjustment",
                    reference_id=str(row.id),
                    actor_id=actor_id,
                    reason=reason,
                    correlation_id=request_id_var.get(),
                )
            )
        self.audit.record(
            action="warehouse_inventory.adjusted",
            resource_type="warehouse_inventory",
            resource_id=row.id,
            actor_id=actor_id,
            outcome=AuditOutcome.SUCCESS,
            metadata={"delta": delta, "damaged_delta": damaged_delta, "reason": reason},
        )
        self.db.commit()
        return row
