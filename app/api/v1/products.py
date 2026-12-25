"""Product management endpoints backed by the authoritative inventory catalog."""

from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Depends, Query, status

from app.core.dependencies import get_inventory_service, get_language, require_permission
from app.i18n.translator import translator
from app.models.user import User
from app.schemas.common import ApiResponse, PaginatedData, PaginationMeta
from app.schemas.inventory import InventoryCreate, InventoryResponse, InventoryUpdate
from app.services.inventory_service import InventoryService

router = APIRouter(prefix="/products", tags=["Products"])


@router.get("", response_model=ApiResponse[PaginatedData[InventoryResponse]], summary="List products")
def list_products(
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
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    _user: User = Depends(require_permission("products:read")),
) -> ApiResponse[PaginatedData[InventoryResponse]]:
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
    return ApiResponse(
        success=True,
        code="PRODUCTS_LISTED",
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


@router.post(
    "",
    response_model=ApiResponse[InventoryResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create product",
)
def create_product(
    payload: InventoryCreate,
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    user: User = Depends(require_permission("products:write")),
) -> ApiResponse[InventoryResponse]:
    item = service.create_item(payload, actor_id=user.id)
    return ApiResponse(
        success=True,
        code="PRODUCT_CREATED",
        message=translator.translate("inventory.created", language=language),
        data=InventoryResponse.model_validate(item),
    )


@router.get("/{product_id}", response_model=ApiResponse[InventoryResponse], summary="Get product")
def get_product(
    product_id: uuid.UUID,
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    _user: User = Depends(require_permission("products:read")),
) -> ApiResponse[InventoryResponse]:
    item = service.get_item(product_id)
    return ApiResponse(
        success=True,
        code="PRODUCT_RETRIEVED",
        message=translator.translate("inventory.retrieved", language=language),
        data=InventoryResponse.model_validate(item),
    )


@router.patch("/{product_id}", response_model=ApiResponse[InventoryResponse], summary="Update product")
def update_product(
    product_id: uuid.UUID,
    payload: InventoryUpdate,
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    user: User = Depends(require_permission("products:write")),
) -> ApiResponse[InventoryResponse]:
    item = service.update_item(product_id, payload, actor_id=user.id)
    return ApiResponse(
        success=True,
        code="PRODUCT_UPDATED",
        message=translator.translate("inventory.updated", language=language),
        data=InventoryResponse.model_validate(item),
    )


@router.post(
    "/{product_id}/deactivate",
    response_model=ApiResponse[InventoryResponse],
    summary="Soft-deactivate product",
)
def deactivate_product(
    product_id: uuid.UUID,
    language: str = Depends(get_language),
    service: InventoryService = Depends(get_inventory_service),
    user: User = Depends(require_permission("products:write")),
) -> ApiResponse[InventoryResponse]:
    item = service.deactivate_item(product_id, actor_id=user.id)
    return ApiResponse(
        success=True,
        code="PRODUCT_DEACTIVATED",
        message=translator.translate("inventory.deactivated", language=language),
        data=InventoryResponse.model_validate(item),
    )
