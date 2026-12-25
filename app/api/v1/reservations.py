"""Concurrency-safe inventory reservation REST endpoints."""

from __future__ import annotations

import math
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.dependencies import (
    get_language,
    get_reservation_service,
    require_permission,
)
from app.i18n.translator import translator
from app.models.user import User
from app.schemas.common import ApiResponse, ErrorResponse, PaginatedData, PaginationMeta
from app.schemas.reservation import (
    BulkReservationCreate,
    BulkReservationResponse,
    ReservationCreate,
    ReservationExtendRequest,
    ReservationResponse,
)
from app.security.authorization import ensure_resource_owner_or_manager, has_permission
from app.security.rate_limiter import check_rate_limit
from app.services.idempotency_service import IdempotencyService, canonical_payload_hash
from app.services.reservation_service import ReservationService

router = APIRouter(prefix="/reservations", tags=["Reservations"])


@router.post(
    "",
    response_model=ApiResponse[ReservationResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create inventory reservation",
    responses={
        200: {"description": "Idempotent replay of an existing reservation."},
        404: {"model": ErrorResponse, "description": "Inventory or order not found."},
        409: {
            "model": ErrorResponse,
            "description": "Insufficient stock, duplicate order, or idempotency conflict.",
        },
        422: {"model": ErrorResponse, "description": "Validation or missing header error."},
    },
)
def create_reservation(
    payload: ReservationCreate,
    response: Response,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=128),
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    service: ReservationService = Depends(get_reservation_service),
    user: User = Depends(require_permission("reservations:write")),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[ReservationResponse]:
    check_rate_limit(
        bucket="reservations",
        identifier=str(user.id),
        limit=settings.reservation_rate_limit,
        window_seconds=settings.reservation_rate_limit_window_seconds,
        fail_closed=True,
    )
    cleaned_key = idempotency_key.strip()
    idem = IdempotencyService(db)
    req_hash = canonical_payload_hash(payload.model_dump(mode="json"))
    existing_idem = idem.lookup(
        user_id=user.id,
        operation="create_reservation",
        idempotency_key=cleaned_key,
        request_hash=req_hash,
    )
    if existing_idem is not None:
        response.status_code = status.HTTP_200_OK
        return ApiResponse(
            success=True,
            code="RESERVATION_REPLAYED",
            message=translator.translate("reservation.replayed", language=language),
            data=ReservationResponse.model_validate(existing_idem.response_body),
        )

    reservation, is_replay = service.create_reservation(
        inventory_id=payload.inventory_id,
        order_id=payload.order_id,
        quantity=payload.quantity,
        idempotency_key=cleaned_key,
        actor_id=user.id,
        allow_partial=payload.allow_partial,
    )
    serialized = ReservationResponse.model_validate(reservation)
    if is_replay:
        response.status_code = status.HTTP_200_OK
        return ApiResponse(
            success=True,
            code="RESERVATION_REPLAYED",
            message=translator.translate("reservation.replayed", language=language),
            data=serialized,
        )

    idem.save(
        user_id=user.id,
        operation="create_reservation",
        idempotency_key=cleaned_key,
        request_hash=req_hash,
        response_status=201,
        response_body=serialized.model_dump(mode="json"),
        resource_id=reservation.id,
    )
    db.commit()
    return ApiResponse(
        success=True,
        code="RESERVATION_CREATED",
        message=translator.translate("reservation.created", language=language),
        data=serialized,
    )


@router.post(
    "/bulk",
    response_model=ApiResponse[BulkReservationResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Atomically reserve multiple products in one transaction",
)
def create_bulk_reservation(
    payload: BulkReservationCreate,
    response: Response,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=128),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    service: ReservationService = Depends(get_reservation_service),
    user: User = Depends(require_permission("reservations:write")),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[BulkReservationResponse]:
    check_rate_limit(
        bucket="bulk_reservations",
        identifier=str(user.id),
        limit=settings.bulk_reservation_rate_limit,
        window_seconds=settings.bulk_reservation_rate_limit_window_seconds,
        fail_closed=True,
    )
    cleaned_key = idempotency_key.strip()
    idem = IdempotencyService(db)
    req_hash = canonical_payload_hash(payload.model_dump(mode="json"))
    existing = idem.lookup(
        user_id=user.id,
        operation="bulk_reservation",
        idempotency_key=cleaned_key,
        request_hash=req_hash,
    )
    if existing is not None:
        response.status_code = status.HTTP_200_OK
        return ApiResponse(
            success=True,
            code="RESERVATION_REPLAYED",
            message=translator.translate("reservation.replayed", language=language),
            data=BulkReservationResponse.model_validate(existing.response_body),
        )

    created, _ = service.create_bulk_reservation(
        order_id=payload.order_id,
        items=[(item.inventory_id, item.quantity) for item in payload.items],
        idempotency_key=cleaned_key,
        actor_id=user.id,
        allow_partial=payload.allow_partial,
    )
    res_list = [ReservationResponse.model_validate(r) for r in created]
    total_req = sum(item.quantity for item in payload.items)
    total_res = sum(r.quantity for r in created)
    body = BulkReservationResponse(
        order_id=payload.order_id,
        allow_partial=payload.allow_partial,
        reservations=res_list,
        total_requested=total_req,
        total_reserved=total_res,
        total_unfulfilled=max(0, total_req - total_res),
    )
    idem.save(
        user_id=user.id,
        operation="bulk_reservation",
        idempotency_key=cleaned_key,
        request_hash=req_hash,
        response_status=201,
        response_body=body.model_dump(mode="json"),
        resource_id=payload.order_id,
    )
    db.commit()
    return ApiResponse(
        success=True,
        code="BULK_RESERVATION_CREATED",
        message=translator.translate("reservation.bulk_created", language=language),
        data=body,
    )


@router.get(
    "",
    response_model=ApiResponse[PaginatedData[ReservationResponse]],
    summary="List reservations",
)
def list_reservations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: str | None = Query(default=None, alias="status", max_length=20),
    inventory_id: uuid.UUID | None = Query(default=None),
    order_id: uuid.UUID | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    language: str = Depends(get_language),
    service: ReservationService = Depends(get_reservation_service),
    user: User = Depends(require_permission("reservations:write")),
) -> ApiResponse[PaginatedData[ReservationResponse]]:
    owner_filter = None if has_permission(user.role, "reservations:read_all") else user.id
    reservations, total = service.list_reservations(
        page=page,
        page_size=page_size,
        status=status_filter,
        inventory_id=inventory_id,
        order_id=order_id,
        created_by=owner_filter,
        date_from=date_from,
        date_to=date_to,
    )
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return ApiResponse(
        success=True,
        code="RESERVATIONS_LISTED",
        message=translator.translate("reservation.listed", language=language),
        data=PaginatedData(
            items=[ReservationResponse.model_validate(res) for res in reservations],
            pagination=PaginationMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages,
            ),
        ),
    )


@router.get(
    "/{reservation_id}",
    response_model=ApiResponse[ReservationResponse],
    summary="Retrieve reservation by ID",
)
def get_reservation(
    reservation_id: uuid.UUID,
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    language: str = Depends(get_language),
    service: ReservationService = Depends(get_reservation_service),
    user: User = Depends(require_permission("reservations:write")),
) -> ApiResponse[ReservationResponse]:
    reservation = service.get_reservation(reservation_id)
    ensure_resource_owner_or_manager(
        actor_id=user.id,
        actor_role=user.role,
        owner_id=reservation.created_by,
        manage_permission="reservations:read_all",
    )
    return ApiResponse(
        success=True,
        code="RESERVATION_RETRIEVED",
        message=translator.translate("reservation.retrieved", language=language),
        data=ReservationResponse.model_validate(reservation),
    )


@router.post(
    "/{reservation_id}/confirm",
    response_model=ApiResponse[ReservationResponse],
    summary="Confirm active reservation",
)
def confirm_reservation(
    reservation_id: uuid.UUID,
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    language: str = Depends(get_language),
    service: ReservationService = Depends(get_reservation_service),
    user: User = Depends(require_permission("reservations:write")),
) -> ApiResponse[ReservationResponse]:
    current = service.get_reservation(reservation_id)
    ensure_resource_owner_or_manager(
        actor_id=user.id,
        actor_role=user.role,
        owner_id=current.created_by,
        manage_permission="reservations:manage_all",
    )
    reservation, is_replay = service.confirm_reservation(reservation_id, actor_id=user.id)
    code = "RESERVATION_ALREADY_CONFIRMED" if is_replay else "RESERVATION_CONFIRMED"
    key = "reservation.already_confirmed" if is_replay else "reservation.confirmed"
    return ApiResponse(
        success=True,
        code=code,
        message=translator.translate(key, language=language),
        data=ReservationResponse.model_validate(reservation),
    )


@router.post(
    "/{reservation_id}/cancel",
    response_model=ApiResponse[ReservationResponse],
    summary="Cancel active reservation",
)
def cancel_reservation(
    reservation_id: uuid.UUID,
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    language: str = Depends(get_language),
    service: ReservationService = Depends(get_reservation_service),
    user: User = Depends(require_permission("reservations:write")),
) -> ApiResponse[ReservationResponse]:
    current = service.get_reservation(reservation_id)
    ensure_resource_owner_or_manager(
        actor_id=user.id,
        actor_role=user.role,
        owner_id=current.created_by,
        manage_permission="reservations:manage_all",
    )
    reservation, is_replay = service.cancel_reservation(reservation_id, actor_id=user.id)
    code = "RESERVATION_ALREADY_CANCELLED" if is_replay else "RESERVATION_CANCELLED"
    key = "reservation.already_cancelled" if is_replay else "reservation.cancelled"
    return ApiResponse(
        success=True,
        code=code,
        message=translator.translate(key, language=language),
        data=ReservationResponse.model_validate(reservation),
    )


@router.post(
    "/{reservation_id}/extend",
    response_model=ApiResponse[ReservationResponse],
    summary="Extend active unexpired reservation within configured caps",
)
def extend_reservation(
    reservation_id: uuid.UUID,
    payload: ReservationExtendRequest,
    language: str = Depends(get_language),
    service: ReservationService = Depends(get_reservation_service),
    user: User = Depends(require_permission("reservations:write")),
) -> ApiResponse[ReservationResponse]:
    current = service.get_reservation(reservation_id)
    ensure_resource_owner_or_manager(
        actor_id=user.id,
        actor_role=user.role,
        owner_id=current.created_by,
        manage_permission="reservations:manage_all",
    )
    reservation = service.extend_reservation(
        reservation_id,
        extension_minutes=payload.extension_minutes,
        actor_id=user.id,
    )
    return ApiResponse(
        success=True,
        code="RESERVATION_EXTENDED",
        message=translator.translate("reservation.extended", language=language),
        data=ReservationResponse.model_validate(reservation),
    )
