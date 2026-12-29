"""Reservation waitlist endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_language, require_permission
from app.i18n.translator import translator
from app.models.enterprise import ReservationWaitlist
from app.models.user import User
from app.schemas.common import ApiResponse
from app.security.authorization import has_permission
from app.services.waitlist_service import WaitlistService

router = APIRouter(prefix="/waitlist", tags=["Waitlist"])


class WaitlistJoinIn(BaseModel):
    product_id: uuid.UUID
    warehouse_id: uuid.UUID | None = None
    requested_quantity: int = Field(..., gt=0)
    priority: int = Field(default=3, ge=1, le=5)


@router.get("", response_model=ApiResponse[list[dict[str, Any]]])
def list_waitlist(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("waitlist:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    stmt = select(ReservationWaitlist).order_by(ReservationWaitlist.priority.asc(), ReservationWaitlist.created_at.asc())
    if not has_permission(user.role, "reservations:read_all"):
        stmt = stmt.where(ReservationWaitlist.user_id == user.id)
    rows = list(db.execute(stmt.limit(100)).scalars().all())
    return ApiResponse(
        success=True,
        code="WAITLIST_LISTED",
        message=translator.translate("waitlist.listed", language=language),
        data=[
            {
                "id": str(w.id),
                "product_id": str(w.product_id),
                "warehouse_id": str(w.warehouse_id) if w.warehouse_id else None,
                "user_id": str(w.user_id),
                "requested_quantity": w.requested_quantity,
                "priority": w.priority,
                "status": w.status,
                "offer_expires_at": w.offer_expires_at.isoformat() if w.offer_expires_at else None,
                "created_at": w.created_at.isoformat(),
            }
            for w in rows
        ],
    )


@router.post("", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def join_waitlist(
    payload: WaitlistJoinIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("waitlist:write")),
) -> ApiResponse[dict[str, Any]]:
    entry = WaitlistService(db).join_waitlist(
        product_id=payload.product_id,
        warehouse_id=payload.warehouse_id,
        user_id=user.id,
        requested_quantity=payload.requested_quantity,
        priority=payload.priority,
    )
    return ApiResponse(
        success=True,
        code="WAITLIST_JOINED",
        message=translator.translate("waitlist.created", language=language),
        data={"id": str(entry.id), "status": entry.status, "priority": entry.priority},
    )


@router.post("/{entry_id}/cancel", response_model=ApiResponse[dict[str, Any]])
def cancel_waitlist_entry(
    entry_id: uuid.UUID,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("waitlist:write")),
) -> ApiResponse[dict[str, Any]]:
    entry = WaitlistService(db).cancel_entry(
        entry_id, user.id, is_manager=has_permission(user.role, "reservations:manage_all")
    )
    return ApiResponse(
        success=True,
        code="WAITLIST_CANCELLED",
        message=translator.translate("waitlist.cancelled", language=language),
        data={"id": str(entry.id), "status": entry.status},
    )
