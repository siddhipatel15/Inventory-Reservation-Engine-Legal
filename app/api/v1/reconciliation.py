"""Physical stock count & reconciliation session endpoints."""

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
from app.models.enterprise import StockCountSession
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services.stock_count_service import StockCountService

router = APIRouter(prefix="/reconciliation", tags=["Reconciliation"])


class CountSessionCreate(BaseModel):
    warehouse_id: uuid.UUID
    notes: str | None = None


class CountSubmitIn(BaseModel):
    counts: dict[str, int] = Field(default_factory=dict)


@router.get("/sessions", response_model=ApiResponse[list[dict[str, Any]]])
def list_sessions(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("reconciliation:run")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(StockCountSession).order_by(StockCountSession.created_at.desc()).limit(50)).scalars().all())
    return ApiResponse(
        success=True,
        code="COUNT_SESSIONS_LISTED",
        message=translator.translate("inventory.reconciliation_completed", language=language),
        data=[
            {
                "id": str(s.id),
                "session_reference": s.session_reference,
                "warehouse_id": str(s.warehouse_id),
                "status": s.status,
                "created_at": s.created_at.isoformat(),
            }
            for s in rows
        ],
    )


@router.post("/sessions", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_session(
    payload: CountSessionCreate,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("reconciliation:run")),
) -> ApiResponse[dict[str, Any]]:
    sess = StockCountService(db).create_session(warehouse_id=payload.warehouse_id, actor_id=user.id, notes=payload.notes)
    return ApiResponse(
        success=True,
        code="COUNT_SESSION_CREATED",
        message=translator.translate("inventory.reconciliation_completed", language=language),
        data={"id": str(sess.id), "session_reference": sess.session_reference, "status": sess.status},
    )


@router.post("/sessions/{session_id}/submit", response_model=ApiResponse[dict[str, Any]])
def submit_counts(
    session_id: uuid.UUID,
    payload: CountSubmitIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("reconciliation:run")),
) -> ApiResponse[dict[str, Any]]:
    counts = {uuid.UUID(k): int(v) for k, v in payload.counts.items()}
    sess = StockCountService(db).submit_counts(session_id, counts)
    return ApiResponse(
        success=True,
        code="COUNT_SESSION_SUBMITTED",
        message=translator.translate("inventory.reconciliation_completed", language=language),
        data={"id": str(sess.id), "status": sess.status},
    )


@router.post("/sessions/{session_id}/approve", response_model=ApiResponse[dict[str, Any]])
def approve_session(
    session_id: uuid.UUID,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("reconciliation:approve")),
) -> ApiResponse[dict[str, Any]]:
    sess = StockCountService(db).approve_and_apply(session_id, user.id)
    return ApiResponse(
        success=True,
        code="COUNT_SESSION_RECONCILED",
        message=translator.translate("inventory.reconciliation_completed", language=language),
        data={"id": str(sess.id), "status": sess.status},
    )
