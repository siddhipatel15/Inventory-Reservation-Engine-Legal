"""Inventory management REST endpoints with RBAC, ledger history, and reconciliation."""

from __future__ import annotations

import math
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.dependencies import (
    get_inventory_service,
    get_language,
    require_permission,
)
from app.i18n.translator import translator
from app.models.enums import TransactionType
from app.models.user import User
from app.schemas.common import ApiResponse, ErrorResponse, PaginatedData, PaginationMeta
from app.schemas.inventory import (
    InventoryCreate,
    InventoryResponse,
    InventoryTransactionResponse,
    InventoryUpdate,
    StockAdjustmentRequest,
    StockDeltaRequest,
)
from app.security.rate_limiter import check_rate_limit
from app.services.idempotency_service import IdempotencyService, canonical_payload_hash
from app.services.inventory_service import InventoryService
from app.services.reconciliation_service import ReconciliationService

router = APIRouter(prefix="/inventory", tags=["Inventory"])


@router.post(
    "",
    response_model=ApiResponse[InventoryResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create inventory item",
    responses={
        409: {"model": ErrorResponse, "description": "Duplicate SKU."},
        422: {"model": ErrorResponse, "description": "Validation error."},
    },
)
def create_inventory(
    payload: InventoryCreate,
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    user: User = Depends(require_permission("inventory:write")),
) -> ApiResponse[InventoryResponse]:
    item = service.create_item(payload, actor_id=user.id)
    return ApiResponse(
        success=True,
        code="INVENTORY_CREATED",
        message=translator.translate("inventory.created", language=language),
        data=InventoryResponse.model_validate(item),
    )


@router.get(
    "",
    response_model=ApiResponse[PaginatedData[InventoryResponse]],
    summary="List and search inventory items",
)
def list_inventory(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=100),
    category_id: uuid.UUID | None = Query(default=None),
    supplier_id: uuid.UUID | None = Query(default=None),
    stock_status: str | None = Query(default=None, max_length=20),
    include_inactive: bool = Query(default=False),
    sort_by: str = Query(default="created_at"),
    sort_order: str = Query(default="desc"),
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    user: User = Depends(require_permission("inventory:read")),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[PaginatedData[InventoryResponse]]:
    check_rate_limit(
        bucket="read",
        identifier=str(user.id),
        limit=settings.read_rate_limit,
        window_seconds=settings.read_rate_limit_window_seconds,
        fail_closed=False,
    )
    items, total = service.list_items(
        page=page,
        page_size=page_size,
        search=search,
        category=category,
        category_id=category_id,
        supplier_id=supplier_id,
        stock_status=stock_status,
        include_inactive=include_inactive,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return ApiResponse(
        success=True,
        code="INVENTORY_LISTED",
        message=translator.translate("inventory.listed", language=language),
        data=PaginatedData(
            items=[InventoryResponse.model_validate(item) for item in items],
            pagination=PaginationMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages,
            ),
        ),
    )


# Static routes placed BEFORE /{inventory_id} to prevent UUID path conflicts.
@router.get(
    "/low-stock",
    response_model=ApiResponse[PaginatedData[InventoryResponse]],
    summary="List low-stock and out-of-stock products",
)
def list_low_stock(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    _user: User = Depends(require_permission("inventory:read")),
) -> ApiResponse[PaginatedData[InventoryResponse]]:
    items, total = service.list_low_stock(page=page, page_size=page_size)
    return ApiResponse(
        success=True,
        code="LOW_STOCK_LISTED",
        message=translator.translate("inventory.listed", language=language),
        data=PaginatedData(
            items=[InventoryResponse.model_validate(i) for i in items],
            pagination=PaginationMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=math.ceil(total / page_size) if total > 0 else 0,
            ),
        ),
    )


@router.get(
    "/transactions",
    response_model=ApiResponse[PaginatedData[InventoryTransactionResponse]],
    summary="List inventory transaction ledger across all products",
)
def list_all_transactions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    product_id: uuid.UUID | None = Query(default=None),
    transaction_type: str | None = Query(default=None, max_length=32),
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    _user: User = Depends(require_permission("inventory:history")),
) -> ApiResponse[PaginatedData[InventoryTransactionResponse]]:
    rows, total = service.list_transactions(
        product_id=product_id,
        transaction_type=transaction_type,
        page=page,
        page_size=page_size,
    )
    return ApiResponse(
        success=True,
        code="TRANSACTIONS_LISTED",
        message=translator.translate("inventory.transactions_listed", language=language),
        data=PaginatedData(
            items=[InventoryTransactionResponse.model_validate(r) for r in rows],
            pagination=PaginationMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=math.ceil(total / page_size) if total > 0 else 0,
            ),
        ),
    )


@router.post(
    "/reconcile",
    response_model=ApiResponse[dict[str, Any]],
    summary="Run inventory reconciliation report (Administrator only)",
)
def reconcile_inventory(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    admin: User = Depends(require_permission("reconciliation:run")),
) -> ApiResponse[dict[str, Any]]:
    report = ReconciliationService(db).run_reconciliation(actor_id=admin.id)
    return ApiResponse(
        success=True,
        code="RECONCILIATION_COMPLETED",
        message=translator.translate("inventory.reconciliation_completed", language=language),
        data=report,
    )


@router.get(
    "/{inventory_id}",
    response_model=ApiResponse[InventoryResponse],
    summary="Retrieve inventory item by ID",
)
def get_inventory(
    inventory_id: uuid.UUID,
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    _user: User = Depends(require_permission("inventory:read")),
) -> ApiResponse[InventoryResponse]:
    item = service.get_item(inventory_id)
    return ApiResponse(
        success=True,
        code="INVENTORY_RETRIEVED",
        message=translator.translate("inventory.retrieved", language=language),
        data=InventoryResponse.model_validate(item),
    )


@router.patch(
    "/{inventory_id}",
    response_model=ApiResponse[InventoryResponse],
    summary="Update inventory item details",
)
def update_inventory(
    inventory_id: uuid.UUID,
    payload: InventoryUpdate,
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    user: User = Depends(require_permission("inventory:write")),
) -> ApiResponse[InventoryResponse]:
    item = service.update_item(inventory_id, payload, actor_id=user.id)
    return ApiResponse(
        success=True,
        code="INVENTORY_UPDATED",
        message=translator.translate("inventory.updated", language=language),
        data=InventoryResponse.model_validate(item),
    )


@router.post(
    "/{inventory_id}/add-stock",
    response_model=ApiResponse[InventoryResponse],
    summary="Add stock to an inventory item",
)
def add_stock(
    inventory_id: uuid.UUID,
    payload: StockDeltaRequest,
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    user: User = Depends(require_permission("inventory:write")),
) -> ApiResponse[InventoryResponse]:
    item = service.adjust_stock(
        inventory_id,
        StockAdjustmentRequest(delta=payload.quantity, reason=payload.reason),
        actor_id=user.id,
        tx_type=TransactionType.STOCK_ADDED,
    )
    return ApiResponse(
        success=True,
        code="INVENTORY_STOCK_ADDED",
        message=translator.translate("inventory.stock_adjusted", language=language),
        data=InventoryResponse.model_validate(item),
    )


@router.post(
    "/{inventory_id}/remove-stock",
    response_model=ApiResponse[InventoryResponse],
    summary="Remove unreserved stock from an inventory item",
)
def remove_stock(
    inventory_id: uuid.UUID,
    payload: StockDeltaRequest,
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    user: User = Depends(require_permission("inventory:write")),
) -> ApiResponse[InventoryResponse]:
    item = service.adjust_stock(
        inventory_id,
        StockAdjustmentRequest(delta=-payload.quantity, reason=payload.reason),
        actor_id=user.id,
        tx_type=TransactionType.STOCK_REMOVED,
    )
    return ApiResponse(
        success=True,
        code="INVENTORY_STOCK_REMOVED",
        message=translator.translate("inventory.stock_adjusted", language=language),
        data=InventoryResponse.model_validate(item),
    )


@router.post(
    "/{inventory_id}/adjust-stock",
    response_model=ApiResponse[InventoryResponse],
    summary="Adjust total stock safely (supports optional Idempotency-Key)",
)
def adjust_inventory_stock(
    inventory_id: uuid.UUID,
    payload: StockAdjustmentRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    user: User = Depends(require_permission("inventory:write")),
) -> ApiResponse[InventoryResponse]:
    idem = IdempotencyService(db)
    req_hash = canonical_payload_hash(
        {
            "inventory_id": str(inventory_id),
            "delta": payload.delta,
            "total_stock": payload.total_stock,
            "reason": payload.reason,
        }
    )
    if idempotency_key:
        existing = idem.lookup(
            user_id=user.id,
            operation="adjust_stock",
            idempotency_key=idempotency_key.strip(),
            request_hash=req_hash,
        )
        if existing is not None:
            return ApiResponse(
                success=True,
                code="INVENTORY_STOCK_ADJUSTED",
                message=translator.translate("inventory.stock_adjusted", language=language),
                data=InventoryResponse.model_validate(existing.response_body),
            )

    item = service.adjust_stock(inventory_id, payload, actor_id=user.id)
    serialized = InventoryResponse.model_validate(item)
    if idempotency_key:
        idem.save(
            user_id=user.id,
            operation="adjust_stock",
            idempotency_key=idempotency_key.strip(),
            request_hash=req_hash,
            response_status=200,
            response_body=serialized.model_dump(mode="json"),
            resource_id=item.id,
        )
        db.commit()
    return ApiResponse(
        success=True,
        code="INVENTORY_STOCK_ADJUSTED",
        message=translator.translate("inventory.stock_adjusted", language=language),
        data=serialized,
    )


@router.get(
    "/{inventory_id}/transactions",
    response_model=ApiResponse[PaginatedData[InventoryTransactionResponse]],
    summary="List transaction history for a specific product",
)
def list_product_transactions(
    inventory_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    _user: User = Depends(require_permission("inventory:history")),
) -> ApiResponse[PaginatedData[InventoryTransactionResponse]]:
    service.get_item(inventory_id)
    rows, total = service.list_transactions(
        product_id=inventory_id, page=page, page_size=page_size
    )
    return ApiResponse(
        success=True,
        code="TRANSACTIONS_LISTED",
        message=translator.translate("inventory.transactions_listed", language=language),
        data=PaginatedData(
            items=[InventoryTransactionResponse.model_validate(r) for r in rows],
            pagination=PaginationMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=math.ceil(total / page_size) if total > 0 else 0,
            ),
        ),
    )
