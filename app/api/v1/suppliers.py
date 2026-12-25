"""Supplier management endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_language, require_permission
from app.core.exceptions import DuplicateSupplier, SupplierNotFound
from app.i18n.translator import translator
from app.models.enums import AuditOutcome
from app.models.supplier import Supplier
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.platform import SupplierCreate, SupplierResponse, SupplierUpdate
from app.services.audit_service import AuditService
from app.utils.datetime_utils import utc_now

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])


@router.get("", response_model=ApiResponse[list[SupplierResponse]], summary="List suppliers")
def list_suppliers(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("suppliers:read")),
) -> ApiResponse[list[SupplierResponse]]:
    rows = list(db.execute(select(Supplier).order_by(Supplier.name.asc())).scalars().all())
    return ApiResponse(
        success=True,
        code="SUPPLIERS_LISTED",
        message=translator.translate("supplier.listed", language=language),
        data=[SupplierResponse.model_validate(r) for r in rows],
    )


@router.post(
    "",
    response_model=ApiResponse[SupplierResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create supplier",
)
def create_supplier(
    payload: SupplierCreate,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("suppliers:write")),
) -> ApiResponse[SupplierResponse]:
    sup = Supplier(
        name=payload.name.strip(),
        email=str(payload.email) if payload.email else None,
        phone=payload.phone,
        address=payload.address,
        is_active=True,
    )
    try:
        db.add(sup)
        db.flush()
        AuditService(db).record(
            action="supplier.created",
            resource_type="supplier",
            resource_id=sup.id,
            actor_id=user.id,
            outcome=AuditOutcome.SUCCESS,
            metadata={"name": sup.name},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DuplicateSupplier(details={"name": payload.name}) from exc
    return ApiResponse(
        success=True,
        code="SUPPLIER_CREATED",
        message=translator.translate("supplier.created", language=language),
        data=SupplierResponse.model_validate(sup),
    )


@router.patch(
    "/{supplier_id}",
    response_model=ApiResponse[SupplierResponse],
    summary="Update supplier",
)
def update_supplier(
    supplier_id: uuid.UUID,
    payload: SupplierUpdate,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("suppliers:write")),
) -> ApiResponse[SupplierResponse]:
    sup = db.get(Supplier, supplier_id)
    if sup is None:
        raise SupplierNotFound(details={"supplier_id": str(supplier_id)})
    for field in ("name", "email", "phone", "address", "is_active"):
        if field in payload.model_fields_set:
            val = getattr(payload, field)
            if val is not None or field in {"email", "phone", "address"}:
                setattr(sup, field, str(val) if field == "email" and val else val)
    sup.updated_at = utc_now()
    try:
        AuditService(db).record(
            action="supplier.updated",
            resource_type="supplier",
            resource_id=sup.id,
            actor_id=user.id,
            outcome=AuditOutcome.SUCCESS,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise DuplicateSupplier(details={"name": payload.name}) from exc
    return ApiResponse(
        success=True,
        code="SUPPLIER_UPDATED",
        message=translator.translate("supplier.updated", language=language),
        data=SupplierResponse.model_validate(sup),
    )
