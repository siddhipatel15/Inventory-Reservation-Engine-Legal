"""Approval workflow endpoints with separation of duties."""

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
from app.models.enterprise import ApprovalRequest
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services.approval_service import ApprovalService

router = APIRouter(prefix="/approvals", tags=["Approvals"])


class ApprovalDecisionIn(BaseModel):
    approve: bool
    comment: str | None = Field(default=None, max_length=500)


@router.get("", response_model=ApiResponse[list[dict[str, Any]]])
def list_approvals(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("approvals:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(ApprovalRequest).order_by(ApprovalRequest.created_at.desc()).limit(100)).scalars().all())
    return ApiResponse(
        success=True,
        code="APPROVALS_LISTED",
        message=translator.translate("approval.listed", language=language),
        data=[
            {
                "id": str(r.id),
                "resource_type": r.resource_type,
                "resource_id": r.resource_id,
                "requested_by": str(r.requested_by),
                "required_levels": r.required_levels,
                "current_level": r.current_level,
                "status": r.status,
                "reason": r.reason,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    )


@router.post("/{request_id}/decide", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_200_OK)
def decide_approval(
    request_id: uuid.UUID,
    payload: ApprovalDecisionIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("approvals:decide")),
) -> ApiResponse[dict[str, Any]]:
    req = ApprovalService(db).decide(
        request_id=request_id, approver_id=user.id, approve=payload.approve, comment=payload.comment
    )
    return ApiResponse(
        success=True,
        code="APPROVAL_DECIDED",
        message=translator.translate("approval.decided", language=language),
        data={"id": str(req.id), "status": req.status, "current_level": req.current_level},
    )
