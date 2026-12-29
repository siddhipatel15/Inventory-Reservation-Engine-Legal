"""V4.0 Enterprise API endpoints: budgets, serialized assets, returns, and offline sync."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_language, require_permission
from app.core.exceptions import AppException
from app.i18n.translator import translator
from app.models.user import User
from app.models.v4_enterprise import (
    Asset,
    AssetStateHistory,
    Budget,
    CostCenter,
    Department,
    ReturnRequest,
)
from app.schemas.common import ApiResponse
from app.services.asset_service import AssetService
from app.services.budget_service import BudgetService
from app.services.return_service import ReturnService
from app.services.sync_service import SyncService

router = APIRouter(tags=["V4 Enterprise"])


# --- Schemas ---
class DepartmentIn(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    branch_id: uuid.UUID | None = None


class CostCenterIn(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    department_id: uuid.UUID | None = None


class BudgetIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    financial_year: str = Field(min_length=4, max_length=16)
    allocated_amount: Decimal = Field(ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=8)
    department_id: uuid.UUID | None = None
    cost_center_id: uuid.UUID | None = None
    warehouse_id: uuid.UUID | None = None
    owner_id: uuid.UUID | None = None


class BudgetCommitIn(BaseModel):
    amount: Decimal = Field(gt=0)
    reference_type: str = Field(default="purchase_order", max_length=40)
    reference_id: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=2, max_length=500)


class AssetIn(BaseModel):
    asset_tag: str = Field(min_length=2, max_length=64)
    serial_number: str | None = Field(default=None, max_length=128)
    name: str = Field(min_length=2, max_length=200)
    category: str = Field(min_length=2, max_length=80)
    branch_id: uuid.UUID | None = None
    purchase_cost: Decimal | None = Field(default=None, ge=0)


class AssetTransitionIn(BaseModel):
    target_status: str = Field(min_length=3, max_length=32)
    assigned_to_user_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=500)


class ReturnIn(BaseModel):
    return_type: str = Field(min_length=3, max_length=40)
    product_id: uuid.UUID
    warehouse_id: uuid.UUID
    requested_quantity: int = Field(gt=0)
    reason: str = Field(min_length=3, max_length=500)
    original_reference_id: str | None = Field(default=None, max_length=128)


class ReturnInspectIn(BaseModel):
    restocked_quantity: int = Field(ge=0)
    damaged_quantity: int = Field(ge=0)


class SyncPushItem(BaseModel):
    client_op_id: str = Field(min_length=4, max_length=128)
    operation_type: str = Field(min_length=3, max_length=48)
    idempotency_key: str = Field(min_length=4, max_length=128)
    base_version: int | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class SyncPushIn(BaseModel):
    operations: list[SyncPushItem] = Field(min_length=1, max_length=100)


# --- Departments & Cost Centers ---
@router.get("/departments", response_model=ApiResponse[list[dict[str, Any]]])
def list_departments(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("branches:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(Department).order_by(Department.code.asc()).limit(200)).scalars().all())
    return ApiResponse(
        success=True,
        code="DEPARTMENTS_LISTED",
        message=translator.translate("v4.listed", language=language),
        data=[
            {"id": str(r.id), "code": r.code, "name": r.name, "branch_id": str(r.branch_id) if r.branch_id else None}
            for r in rows
        ],
    )


@router.post("/departments", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[dict[str, Any]]:
    dept = Department(code=payload.code.strip().upper(), name=payload.name.strip(), branch_id=payload.branch_id)
    try:
        db.add(dept)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppException(status_code=409, code="DUPLICATE_DEPARTMENT", message_key="v4.duplicate") from exc
    return ApiResponse(
        success=True,
        code="DEPARTMENT_CREATED",
        message=translator.translate("v4.created", language=language),
        data={"id": str(dept.id), "code": dept.code, "name": dept.name},
    )


@router.get("/cost-centers", response_model=ApiResponse[list[dict[str, Any]]])
def list_cost_centers(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("branches:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(CostCenter).order_by(CostCenter.code.asc()).limit(200)).scalars().all())
    return ApiResponse(
        success=True,
        code="COST_CENTERS_LISTED",
        message=translator.translate("v4.listed", language=language),
        data=[
            {
                "id": str(r.id),
                "code": r.code,
                "name": r.name,
                "department_id": str(r.department_id) if r.department_id else None,
            }
            for r in rows
        ],
    )


@router.post("/cost-centers", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_cost_center(
    payload: CostCenterIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[dict[str, Any]]:
    cc = CostCenter(code=payload.code.strip().upper(), name=payload.name.strip(), department_id=payload.department_id)
    try:
        db.add(cc)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppException(status_code=409, code="DUPLICATE_COST_CENTER", message_key="v4.duplicate") from exc
    return ApiResponse(
        success=True,
        code="COST_CENTER_CREATED",
        message=translator.translate("v4.created", language=language),
        data={"id": str(cc.id), "code": cc.code, "name": cc.name},
    )


# --- Budgets ---
@router.get("/budgets", response_model=ApiResponse[list[dict[str, Any]]])
def list_budgets(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("procurement:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(Budget).order_by(Budget.created_at.desc()).limit(100)).scalars().all())
    return ApiResponse(
        success=True,
        code="BUDGETS_LISTED",
        message=translator.translate("budget.listed", language=language),
        data=[
            {
                "id": str(b.id),
                "name": b.name,
                "financial_year": b.financial_year,
                "currency": b.currency,
                "allocated_amount": str(b.allocated_amount),
                "committed_amount": str(b.committed_amount),
                "actual_expenditure": str(b.actual_expenditure),
                "remaining_amount": str(b.remaining_amount),
                "status": b.status,
                "version": b.version,
            }
            for b in rows
        ],
    )


@router.post("/budgets", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_budget(
    payload: BudgetIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("procurement:approve")),
) -> ApiResponse[dict[str, Any]]:
    b = BudgetService(db).create_budget(
        name=payload.name,
        financial_year=payload.financial_year,
        allocated_amount=payload.allocated_amount,
        currency=payload.currency,
        department_id=payload.department_id,
        cost_center_id=payload.cost_center_id,
        warehouse_id=payload.warehouse_id,
        owner_id=payload.owner_id or user.id,
        actor_id=user.id,
    )
    return ApiResponse(
        success=True,
        code="BUDGET_CREATED",
        message=translator.translate("budget.created", language=language),
        data={"id": str(b.id), "name": b.name, "remaining_amount": str(b.remaining_amount)},
    )


@router.post("/budgets/{budget_id}/commit", response_model=ApiResponse[dict[str, Any]])
def commit_budget(
    budget_id: uuid.UUID,
    payload: BudgetCommitIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("procurement:approve")),
) -> ApiResponse[dict[str, Any]]:
    b = BudgetService(db).commit_funds(
        budget_id=budget_id,
        amount=payload.amount,
        reference_type=payload.reference_type,
        reference_id=payload.reference_id,
        actor_id=user.id,
        reason=payload.reason,
    )
    return ApiResponse(
        success=True,
        code="BUDGET_COMMITTED",
        message=translator.translate("budget.committed", language=language),
        data={
            "id": str(b.id),
            "committed_amount": str(b.committed_amount),
            "remaining_amount": str(b.remaining_amount),
            "version": b.version,
        },
    )


# --- Serialized Assets ---
@router.get("/assets", response_model=ApiResponse[list[dict[str, Any]]])
def list_assets(
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("inventory:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    stmt = select(Asset).order_by(Asset.created_at.desc()).limit(100)
    if status_filter:
        stmt = stmt.where(Asset.status == status_filter.upper())
    rows = list(db.execute(stmt).scalars().all())
    return ApiResponse(
        success=True,
        code="ASSETS_LISTED",
        message=translator.translate("asset.listed", language=language),
        data=[
            {
                "id": str(a.id),
                "asset_tag": a.asset_tag,
                "serial_number": a.serial_number,
                "name": a.name,
                "category": a.category,
                "condition": a.condition,
                "status": a.status,
                "purchase_cost": str(a.purchase_cost) if a.purchase_cost is not None else None,
                "assigned_to_user_id": str(a.assigned_to_user_id) if a.assigned_to_user_id else None,
            }
            for a in rows
        ],
    )


@router.post("/assets", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def register_asset(
    payload: AssetIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("inventory:write")),
) -> ApiResponse[dict[str, Any]]:
    a = AssetService(db).register_asset(
        asset_tag=payload.asset_tag,
        serial_number=payload.serial_number,
        name=payload.name,
        category=payload.category,
        branch_id=payload.branch_id,
        purchase_cost=payload.purchase_cost,
        actor_id=user.id,
    )
    return ApiResponse(
        success=True,
        code="ASSET_REGISTERED",
        message=translator.translate("asset.created", language=language),
        data={"id": str(a.id), "asset_tag": a.asset_tag, "status": a.status},
    )


@router.post("/assets/{asset_id}/transition", response_model=ApiResponse[dict[str, Any]])
def transition_asset(
    asset_id: uuid.UUID,
    payload: AssetTransitionIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("inventory:write")),
) -> ApiResponse[dict[str, Any]]:
    a = AssetService(db).transition(
        asset_id=asset_id,
        target_status=payload.target_status.upper(),
        assigned_to_user_id=payload.assigned_to_user_id,
        notes=payload.notes,
        actor_id=user.id,
    )
    return ApiResponse(
        success=True,
        code="ASSET_TRANSITIONED",
        message=translator.translate("asset.updated", language=language),
        data={"id": str(a.id), "asset_tag": a.asset_tag, "status": a.status},
    )


@router.get("/assets/{asset_id}/history", response_model=ApiResponse[list[dict[str, Any]]])
def asset_history(
    asset_id: uuid.UUID,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("inventory:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(
        db.execute(
            select(AssetStateHistory)
            .where(AssetStateHistory.asset_id == asset_id)
            .order_by(AssetStateHistory.created_at.desc())
        )
        .scalars()
        .all()
    )
    return ApiResponse(
        success=True,
        code="ASSET_HISTORY",
        message=translator.translate("asset.listed", language=language),
        data=[
            {
                "id": str(h.id),
                "from_status": h.from_status,
                "to_status": h.to_status,
                "notes": h.notes,
                "created_at": h.created_at.isoformat(),
            }
            for h in rows
        ],
    )


# --- Returns ---
@router.get("/returns", response_model=ApiResponse[list[dict[str, Any]]])
def list_returns(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("inventory:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(ReturnRequest).order_by(ReturnRequest.created_at.desc()).limit(100)).scalars().all())
    return ApiResponse(
        success=True,
        code="RETURNS_LISTED",
        message=translator.translate("return.listed", language=language),
        data=[
            {
                "id": str(r.id),
                "return_reference": r.return_reference,
                "return_type": r.return_type,
                "requested_quantity": r.requested_quantity,
                "restocked_quantity": r.restocked_quantity,
                "damaged_quantity": r.damaged_quantity,
                "status": r.status,
                "reason": r.reason,
            }
            for r in rows
        ],
    )


@router.post("/returns", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_return(
    payload: ReturnIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("reservations:write")),
) -> ApiResponse[dict[str, Any]]:
    r = ReturnService(db).create_return(
        return_type=payload.return_type,
        product_id=payload.product_id,
        warehouse_id=payload.warehouse_id,
        requested_quantity=payload.requested_quantity,
        reason=payload.reason,
        original_reference_id=payload.original_reference_id,
        idempotency_key=idempotency_key,
        actor_id=user.id,
    )
    return ApiResponse(
        success=True,
        code="RETURN_CREATED",
        message=translator.translate("return.created", language=language),
        data={"id": str(r.id), "return_reference": r.return_reference, "status": r.status},
    )


@router.post("/returns/{return_id}/complete-inspection", response_model=ApiResponse[dict[str, Any]])
def complete_return_inspection(
    return_id: uuid.UUID,
    payload: ReturnInspectIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("inventory:write")),
) -> ApiResponse[dict[str, Any]]:
    r = ReturnService(db).complete_inspection(
        return_id=return_id,
        restocked_quantity=payload.restocked_quantity,
        damaged_quantity=payload.damaged_quantity,
        actor_id=user.id,
    )
    return ApiResponse(
        success=True,
        code="RETURN_COMPLETED",
        message=translator.translate("return.completed", language=language),
        data={
            "id": str(r.id),
            "status": r.status,
            "restocked_quantity": r.restocked_quantity,
            "damaged_quantity": r.damaged_quantity,
        },
    )


# --- Offline Synchronization ---
@router.post("/sync/push", response_model=ApiResponse[list[dict[str, Any]]])
def push_offline_operations(
    payload: SyncPushIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("notifications:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    svc = SyncService(db)
    results = []
    for item in payload.operations:
        op = svc.submit_operation(
            user_id=user.id,
            client_op_id=item.client_op_id,
            operation_type=item.operation_type,
            idempotency_key=item.idempotency_key,
            base_version=item.base_version,
            payload=item.payload,
        )
        results.append(
            {
                "client_op_id": op.client_op_id,
                "operation_type": op.operation_type,
                "status": op.status,
                "conflict_detail": op.conflict_detail,
            }
        )
    return ApiResponse(
        success=True,
        code="SYNC_PROCESSED",
        message=translator.translate("v4.sync_processed", language=language),
        data=results,
    )


@router.get("/sync/status", response_model=ApiResponse[list[dict[str, Any]]])
def list_sync_operations(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("notifications:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = SyncService(db).list_user_operations(user_id=user.id)
    return ApiResponse(
        success=True,
        code="SYNC_LISTED",
        message=translator.translate("v4.listed", language=language),
        data=[
            {
                "client_op_id": r.client_op_id,
                "operation_type": r.operation_type,
                "status": r.status,
                "conflict_detail": r.conflict_detail,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    )
