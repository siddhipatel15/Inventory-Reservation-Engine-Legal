"""Read-only administrative audit log endpoints."""

from __future__ import annotations

import math
import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_language, require_permission
from app.i18n.translator import translator
from app.models.user import User
from app.schemas.common import ApiResponse, PaginatedData, PaginationMeta
from app.schemas.platform import AuditLogResponse
from app.services.audit_service import AuditService

router = APIRouter(prefix="/audit-logs", tags=["Administration"])


@router.get(
    "",
    response_model=ApiResponse[PaginatedData[AuditLogResponse]],
    summary="Query security and administrative audit logs",
)
def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    actor_id: uuid.UUID | None = Query(default=None),
    action: str | None = Query(default=None, max_length=80),
    resource_type: str | None = Query(default=None, max_length=64),
    outcome: str | None = Query(default=None, max_length=16),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _admin: User = Depends(require_permission("audit:read")),
) -> ApiResponse[PaginatedData[AuditLogResponse]]:
    rows, total = AuditService(db).list_logs(
        page=page,
        page_size=page_size,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        outcome=outcome,
    )
    return ApiResponse(
        success=True,
        code="AUDIT_LOGS_LISTED",
        message=translator.translate("audit.listed", language=language),
        data=PaginatedData(
            items=[AuditLogResponse.model_validate(r) for r in rows],
            pagination=PaginationMeta(
                page=page,
                page_size=page_size,
                total=total,
                total_pages=math.ceil(total / page_size) if total > 0 else 0,
            ),
        ),
    )
