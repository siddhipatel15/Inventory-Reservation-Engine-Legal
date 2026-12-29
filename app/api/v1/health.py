"""Health, readiness, and restricted Prometheus metrics endpoints."""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, Depends, Header, Response, status
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.core.config import Settings, get_settings
from app.core.database import check_database_connection
from app.core.dependencies import get_language
from app.core.exceptions import PermissionDenied
from app.core.redis_client import check_redis_connection
from app.i18n.translator import translator
from app.schemas.common import ApiResponse

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=ApiResponse[dict[str, str]],
    summary="Liveness check",
)
@router.get(
    "/health/live",
    response_model=ApiResponse[dict[str, str]],
    summary="Liveness check (Kubernetes/V3 alias)",
)
def liveness(
    language: str = Depends(get_language),
    settings: Settings = Depends(get_settings),
) -> ApiResponse[dict[str, str]]:
    return ApiResponse(
        success=True,
        code="SERVICE_ALIVE",
        message=translator.translate("health.alive", language=language),
        data={"status": "alive", "version": settings.app_version},
    )


@router.get(
    "/ready",
    response_model=ApiResponse[dict[str, Any]],
    summary="Readiness check",
    responses={503: {"description": "One or more dependencies are unavailable."}},
)
@router.get(
    "/health/ready",
    response_model=ApiResponse[dict[str, Any]],
    summary="Readiness check (Kubernetes/V3 alias)",
    responses={503: {"description": "One or more dependencies are unavailable."}},
)
def readiness(
    language: str = Depends(get_language),
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    db_ok = check_database_connection()
    redis_ok = check_redis_connection(settings.redis_url)
    checks = {
        "database": "up" if db_ok else "down",
        "redis": "up" if redis_ok else "down",
    }

    if db_ok and redis_ok:
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "success": True,
                "code": "SERVICE_READY",
                "message": translator.translate("health.ready", language=language),
                "data": {"status": "ready", "checks": checks},
            },
            headers={"Content-Language": language},
        )

    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "success": False,
            "code": "SERVICE_UNAVAILABLE",
            "message": translator.translate("health.unavailable", language=language),
            "details": {"checks": checks},
        },
        headers={"Content-Language": language},
    )


@router.get("/metrics", include_in_schema=False)
def metrics(
    x_metrics_key: str | None = Header(default=None, alias="X-Metrics-Key"),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Expose Prometheus metrics (restricted via METRICS_API_KEY in production)."""
    if not settings.metrics_enabled:
        raise PermissionDenied()
    if settings.metrics_api_key:
        if not x_metrics_key or not hmac.compare_digest(x_metrics_key, settings.metrics_api_key):
            raise PermissionDenied()
    elif settings.app_env.strip().lower() in {"prod", "production"}:
        raise PermissionDenied()
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
