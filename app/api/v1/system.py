"""System health, feature flags, and authorized dead-letter event replay endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import check_database_connection, get_db
from app.core.dependencies import get_language, require_permission
from app.core.exceptions import AppException
from app.core.redis_client import check_redis_connection
from app.i18n.translator import translator
from app.models.enterprise import DeadLetterEvent
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services.outbox_service import OutboxService

router = APIRouter(prefix="/system", tags=["System"])


@router.get("/health", response_model=ApiResponse[dict[str, Any]])
def system_health(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    settings: Settings = Depends(get_settings),
    _user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[dict[str, Any]]:
    backlog = OutboxService(db).count_backlog()
    return ApiResponse(
        success=True,
        code="SYSTEM_HEALTH",
        message=translator.translate("health.ready", language=language),
        data={
            "version": settings.app_version,
            "database": "up" if check_database_connection(db) else "down",
            "redis": "up" if check_redis_connection(settings.redis_url) else "down",
            "outbox_backlog": backlog,
            "ai_assistant_enabled": settings.enable_ai_assistant,
            "gemini_configured": bool(settings.gemini_api_key),
        },
    )


@router.get("/feature-flags", response_model=ApiResponse[dict[str, bool]])
def feature_flags(
    language: str = Depends(get_language),
    settings: Settings = Depends(get_settings),
    _user: User = Depends(require_permission("branches:read")),
) -> ApiResponse[dict[str, bool]]:
    return ApiResponse(
        success=True,
        code="FEATURE_FLAGS",
        message=translator.translate("health.alive", language=language),
        data={
            "ENABLE_MULTI_WAREHOUSE": settings.enable_multi_warehouse,
            "ENABLE_WAITLIST": settings.enable_waitlist,
            "ENABLE_PROCUREMENT": settings.enable_procurement,
            "ENABLE_APPROVAL_WORKFLOWS": settings.enable_approval_workflows,
            "ENABLE_AI_FORECASTING": settings.enable_ai_forecasting,
            "ENABLE_AI_ASSISTANT": settings.enable_ai_assistant,
            "ENABLE_BARCODE_SCANNING": settings.enable_barcode_scanning,
            "ENABLE_REALTIME_NOTIFICATIONS": settings.enable_realtime_notifications,
            "ENABLE_ADVANCED_REPORTING": settings.enable_advanced_reporting,
        },
    )


@router.get("/dead-letters", response_model=ApiResponse[list[dict[str, Any]]])
def list_dead_letters(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(DeadLetterEvent).order_by(DeadLetterEvent.created_at.desc()).limit(50)).scalars().all())
    return ApiResponse(
        success=True,
        code="DLQ_LISTED",
        message=translator.translate("health.alive", language=language),
        data=[
            {
                "id": str(d.id),
                "event_type": d.event_type,
                "aggregate_type": d.aggregate_type,
                "aggregate_id": d.aggregate_id,
                "attempt_count": d.attempt_count,
                "error_message": d.error_message,
                "replayed_at": d.replayed_at.isoformat() if d.replayed_at else None,
                "created_at": d.created_at.isoformat(),
            }
            for d in rows
        ],
    )


@router.post("/dead-letters/{dlq_id}/replay", response_model=ApiResponse[dict[str, str]])
def replay_dead_letter(
    dlq_id: uuid.UUID,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[dict[str, str]]:
    ev = OutboxService(db).replay_dead_letter(dlq_id)
    if ev is None:
        raise AppException(status_code=404, code="DLQ_NOT_FOUND", message_key="inventory.not_found")
    return ApiResponse(
        success=True,
        code="DLQ_REPLAYED",
        message=translator.translate("health.ready", language=language),
        data={"new_event_id": str(ev.id)},
    )
