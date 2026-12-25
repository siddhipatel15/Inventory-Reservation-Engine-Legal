"""Order management REST endpoints with RBAC and ownership enforcement."""

from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_language, get_order_service, require_permission
from app.i18n.translator import translator
from app.models.user import User
from app.schemas.common import ApiResponse, ErrorResponse, PaginatedData, PaginationMeta
from app.schemas.order import OrderCreate, OrderResponse
from app.security.authorization import ensure_resource_owner_or_manager, has_permission
from app.services.idempotency_service import IdempotencyService, canonical_payload_hash
from app.services.order_service import OrderService

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.post(
    "",
    response_model=ApiResponse[OrderResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create order",
    responses={
        409: {"model": ErrorResponse, "description": "Duplicate order reference."},
        422: {"model": ErrorResponse, "description": "Validation error."},
    },
)
def create_order(
    payload: OrderCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    service: OrderService = Depends(get_order_service),
    user: User = Depends(require_permission("orders:write")),
) -> ApiResponse[OrderResponse]:
    idem = IdempotencyService(db)
    req_hash = canonical_payload_hash(payload.model_dump(mode="json"))
    if idempotency_key:
        existing = idem.lookup(
            user_id=user.id,
            operation="create_order",
            idempotency_key=idempotency_key.strip(),
            request_hash=req_hash,
        )
        if existing is not None:
            return ApiResponse(
                success=True,
                code="ORDER_CREATED",
                message=translator.translate("order.created", language=language),
                data=OrderResponse.model_validate(existing.response_body),
            )

    order = service.create_order(payload, actor_id=user.id)
    serialized = OrderResponse.model_validate(order)
    if idempotency_key:
        idem.save(
            user_id=user.id,
            operation="create_order",
            idempotency_key=idempotency_key.strip(),
            request_hash=req_hash,
            response_status=201,
            response_body=serialized.model_dump(mode="json"),
            resource_id=order.id,
        )
        db.commit()
    return ApiResponse(
        success=True,
        code="ORDER_CREATED",
        message=translator.translate("order.created", language=language),
        data=serialized,
    )


@router.get("", response_model=ApiResponse[PaginatedData[OrderResponse]], summary="List orders")
def list_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status", max_length=20),
    employee_reference: str | None = Query(default=None, max_length=100),
    search: str | None = Query(default=None, max_length=100),
    department: str | None = Query(default=None, max_length=100),
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    language: str = Depends(get_language),
    service: OrderService = Depends(get_order_service),
    user: User = Depends(require_permission("orders:write")),
) -> ApiResponse[PaginatedData[OrderResponse]]:
    owner_filter = None if has_permission(user.role, "orders:read_all") else user.id
    orders, total = service.list_orders(
        page=page,
        page_size=page_size,
        status=status_filter,
        employee_reference=employee_reference,
        search=search,
        created_by=owner_filter,
        department=department,
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return ApiResponse(
        success=True,
        code="ORDERS_LISTED",
        message=translator.translate("order.listed", language=language),
        data=PaginatedData(
            items=[OrderResponse.model_validate(order) for order in orders],
            pagination=PaginationMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages,
            ),
        ),
    )


@router.get("/{order_id}", response_model=ApiResponse[OrderResponse], summary="Retrieve order")
def get_order(
    order_id: uuid.UUID,
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    language: str = Depends(get_language),
    service: OrderService = Depends(get_order_service),
    user: User = Depends(require_permission("orders:write")),
) -> ApiResponse[OrderResponse]:
    order = service.get_order(order_id)
    ensure_resource_owner_or_manager(
        actor_id=user.id,
        actor_role=user.role,
        owner_id=order.created_by,
        manage_permission="orders:read_all",
    )
    return ApiResponse(
        success=True,
        code="ORDER_RETRIEVED",
        message=translator.translate("order.retrieved", language=language),
        data=OrderResponse.model_validate(order),
    )
