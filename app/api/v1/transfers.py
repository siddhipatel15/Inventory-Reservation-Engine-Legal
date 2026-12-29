"""Inter-warehouse stock transfer REST endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_language, require_permission
from app.i18n.translator import translator
from app.models.enterprise import StockTransfer
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services.transfer_service import TransferService

router = APIRouter(prefix="/transfers", tags=["Stock Transfers"])


class TransferItemIn(BaseModel):
    product_id: uuid.UUID
    quantity: int = Field(..., gt=0)


class TransferCreate(BaseModel):
    source_warehouse_id: uuid.UUID
    destination_warehouse_id: uuid.UUID
    items: list[TransferItemIn] = Field(..., min_length=1, max_length=50)
    notes: str | None = None


class TransferReceiveIn(BaseModel):
    received_quantities: dict[str, int] = Field(default_factory=dict)
    discrepancy_notes: str | None = None


@router.get("", response_model=ApiResponse[list[dict[str, Any]]])
def list_transfers(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("transfers:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(StockTransfer).order_by(StockTransfer.created_at.desc()).limit(100)).scalars().all())
    return ApiResponse(
        success=True,
        code="TRANSFERS_LISTED",
        message=translator.translate("transfer.listed", language=language),
        data=[
            {
                "id": str(t.id),
                "transfer_reference": t.transfer_reference,
                "source_warehouse_id": str(t.source_warehouse_id),
                "destination_warehouse_id": str(t.destination_warehouse_id),
                "status": t.status,
                "created_at": t.created_at.isoformat(),
            }
            for t in rows
        ],
    )


@router.post("", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_transfer(
    payload: TransferCreate,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("transfers:write")),
) -> ApiResponse[dict[str, Any]]:
    t = TransferService(db).create_transfer(
        source_warehouse_id=payload.source_warehouse_id,
        destination_warehouse_id=payload.destination_warehouse_id,
        items=[(i.product_id, i.quantity) for i in payload.items],
        notes=payload.notes,
        actor_id=user.id,
    )
    return ApiResponse(
        success=True,
        code="TRANSFER_CREATED",
        message=translator.translate("transfer.created", language=language),
        data={"id": str(t.id), "transfer_reference": t.transfer_reference, "status": t.status},
    )


@router.post("/{transfer_id}/submit", response_model=ApiResponse[dict[str, Any]])
def submit_transfer(
    transfer_id: uuid.UUID,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("transfers:write")),
) -> ApiResponse[dict[str, Any]]:
    t = TransferService(db).submit_transfer(transfer_id, user.id)
    return ApiResponse(success=True, code="TRANSFER_SUBMITTED", message=translator.translate("transfer.updated", language=language), data={"id": str(t.id), "status": t.status})


@router.post("/{transfer_id}/approve", response_model=ApiResponse[dict[str, Any]])
def approve_transfer(
    transfer_id: uuid.UUID,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("transfers:approve")),
) -> ApiResponse[dict[str, Any]]:
    t = TransferService(db).approve_transfer(transfer_id, user.id)
    return ApiResponse(success=True, code="TRANSFER_APPROVED", message=translator.translate("transfer.updated", language=language), data={"id": str(t.id), "status": t.status})


@router.post("/{transfer_id}/dispatch", response_model=ApiResponse[dict[str, Any]])
def dispatch_transfer(
    transfer_id: uuid.UUID,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("transfers:write")),
) -> ApiResponse[dict[str, Any]]:
    t = TransferService(db).dispatch_transfer(transfer_id, user.id)
    return ApiResponse(success=True, code="TRANSFER_DISPATCHED", message=translator.translate("transfer.updated", language=language), data={"id": str(t.id), "status": t.status})


@router.post("/{transfer_id}/receive", response_model=ApiResponse[dict[str, Any]])
def receive_transfer(
    transfer_id: uuid.UUID,
    payload: TransferReceiveIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("transfers:write")),
) -> ApiResponse[dict[str, Any]]:
    recv_map = {uuid.UUID(k): int(v) for k, v in payload.received_quantities.items()}
    t = TransferService(db).receive_transfer(
        transfer_id,
        received_map=recv_map,
        idempotency_key=idempotency_key,
        discrepancy_notes=payload.discrepancy_notes,
        actor_id=user.id,
    )
    return ApiResponse(success=True, code="TRANSFER_RECEIVED", message=translator.translate("transfer.updated", language=language), data={"id": str(t.id), "status": t.status})
