"""Branches, warehouses, user assignments, and warehouse-specific inventory APIs."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_language, require_permission
from app.i18n.translator import translator
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services.warehouse_service import WarehouseService

router = APIRouter(tags=["Branches & Warehouses"])


class BranchCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=32)
    name: str = Field(..., min_length=1, max_length=200)
    city: str | None = None
    address: str | None = None


class WarehouseCreate(BaseModel):
    branch_id: uuid.UUID
    code: str = Field(..., min_length=1, max_length=32)
    name: str = Field(..., min_length=1, max_length=200)
    location: str | None = None
    manager_id: uuid.UUID | None = None
    capacity_units: int | None = Field(default=None, ge=1)


class WarehouseAdjustRequest(BaseModel):
    product_id: uuid.UUID
    delta: int = 0
    damaged_delta: int = 0
    reorder_level: int | None = Field(default=None, ge=0)
    safety_stock: int | None = Field(default=None, ge=0)
    unit_cost: Decimal | None = Field(default=None, ge=0)
    reason: str = Field(..., min_length=1, max_length=500)


class WarehouseAssignRequest(BaseModel):
    user_id: uuid.UUID
    assignment_role: str = Field(default="STAFF", max_length=40)


@router.get("/branches", response_model=ApiResponse[list[dict[str, Any]]])
def list_branches(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("branches:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = WarehouseService(db).list_branches()
    return ApiResponse(
        success=True,
        code="BRANCHES_LISTED",
        message=translator.translate("warehouse.listed", language=language),
        data=[
            {"id": str(b.id), "code": b.code, "name": b.name, "city": b.city, "is_active": b.is_active}
            for b in rows
        ],
    )


@router.post("/branches", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_branch(
    payload: BranchCreate,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("branches:write")),
) -> ApiResponse[dict[str, Any]]:
    b = WarehouseService(db).create_branch(
        code=payload.code, name=payload.name, city=payload.city, address=payload.address, actor_id=user.id
    )
    return ApiResponse(
        success=True,
        code="BRANCH_CREATED",
        message=translator.translate("warehouse.created", language=language),
        data={"id": str(b.id), "code": b.code, "name": b.name, "city": b.city},
    )


@router.get("/warehouses", response_model=ApiResponse[list[dict[str, Any]]])
def list_warehouses(
    branch_id: uuid.UUID | None = Query(default=None),
    include_inactive: bool = Query(default=False),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("warehouses:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = WarehouseService(db).list_warehouses(branch_id=branch_id, include_inactive=include_inactive)
    return ApiResponse(
        success=True,
        code="WAREHOUSES_LISTED",
        message=translator.translate("warehouse.listed", language=language),
        data=[
            {
                "id": str(w.id),
                "branch_id": str(w.branch_id),
                "code": w.code,
                "name": w.name,
                "location": w.location,
                "capacity_units": w.capacity_units,
                "is_active": w.is_active,
            }
            for w in rows
        ],
    )


@router.post("/warehouses", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_warehouse(
    payload: WarehouseCreate,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("warehouses:write")),
) -> ApiResponse[dict[str, Any]]:
    w = WarehouseService(db).create_warehouse(
        branch_id=payload.branch_id,
        code=payload.code,
        name=payload.name,
        location=payload.location,
        manager_id=payload.manager_id,
        capacity_units=payload.capacity_units,
        actor_id=user.id,
    )
    return ApiResponse(
        success=True,
        code="WAREHOUSE_CREATED",
        message=translator.translate("warehouse.created", language=language),
        data={"id": str(w.id), "code": w.code, "name": w.name, "branch_id": str(w.branch_id)},
    )


@router.post("/warehouses/{warehouse_id}/deactivate", response_model=ApiResponse[dict[str, Any]])
def deactivate_warehouse(
    warehouse_id: uuid.UUID,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("warehouses:write")),
) -> ApiResponse[dict[str, Any]]:
    w = WarehouseService(db).deactivate_warehouse(warehouse_id=warehouse_id, actor_id=user.id)
    return ApiResponse(
        success=True,
        code="WAREHOUSE_DEACTIVATED",
        message=translator.translate("warehouse.deactivated", language=language),
        data={"id": str(w.id), "is_active": w.is_active},
    )


@router.post("/warehouses/{warehouse_id}/assignments", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def assign_warehouse_user(
    warehouse_id: uuid.UUID,
    payload: WarehouseAssignRequest,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("warehouses:write")),
) -> ApiResponse[dict[str, Any]]:
    row = WarehouseService(db).assign_user(
        warehouse_id=warehouse_id,
        user_id=payload.user_id,
        assignment_role=payload.assignment_role,
        actor_id=user.id,
    )
    return ApiResponse(
        success=True,
        code="WAREHOUSE_USER_ASSIGNED",
        message=translator.translate("warehouse.assigned", language=language),
        data={"id": str(row.id), "warehouse_id": str(row.warehouse_id), "user_id": str(row.user_id)},
    )


@router.get("/warehouses/{warehouse_id}/inventory", response_model=ApiResponse[list[dict[str, Any]]])
def list_warehouse_stock(
    warehouse_id: uuid.UUID,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("inventory:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = WarehouseService(db).list_warehouse_inventory(warehouse_id=warehouse_id)
    return ApiResponse(
        success=True,
        code="WAREHOUSE_INVENTORY_LISTED",
        message=translator.translate("inventory.listed", language=language),
        data=[
            {
                "id": str(r.id),
                "product_id": str(r.product_id),
                "warehouse_id": str(r.warehouse_id),
                "on_hand_quantity": r.on_hand_quantity,
                "reserved_quantity": r.reserved_quantity,
                "damaged_quantity": r.damaged_quantity,
                "in_transit_quantity": r.in_transit_quantity,
                "available_quantity": r.available_quantity,
                "reorder_level": r.reorder_level,
                "safety_stock": r.safety_stock,
                "unit_cost": str(r.unit_cost) if r.unit_cost is not None else None,
            }
            for r in rows
        ],
    )


@router.post("/warehouses/{warehouse_id}/inventory/adjust", response_model=ApiResponse[dict[str, Any]])
def adjust_warehouse_stock(
    warehouse_id: uuid.UUID,
    payload: WarehouseAdjustRequest,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("inventory:write")),
) -> ApiResponse[dict[str, Any]]:
    row = WarehouseService(db).adjust_warehouse_stock(
        warehouse_id=warehouse_id,
        product_id=payload.product_id,
        delta=payload.delta,
        damaged_delta=payload.damaged_delta,
        reorder_level=payload.reorder_level,
        safety_stock=payload.safety_stock,
        unit_cost=payload.unit_cost,
        reason=payload.reason,
        actor_id=user.id,
    )
    return ApiResponse(
        success=True,
        code="WAREHOUSE_STOCK_ADJUSTED",
        message=translator.translate("inventory.stock_adjusted", language=language),
        data={
            "id": str(row.id),
            "on_hand_quantity": row.on_hand_quantity,
            "reserved_quantity": row.reserved_quantity,
            "damaged_quantity": row.damaged_quantity,
            "available_quantity": row.available_quantity,
        },
    )
