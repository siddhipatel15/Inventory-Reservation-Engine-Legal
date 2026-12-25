"""Aggregate analytics endpoints with Redis caching and formula-safe CSV export."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_language, require_permission
from app.i18n.translator import translator
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services.analytics_service import AnalyticsService
from app.services.cache_service import cache_get_json, cache_set_json

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview", response_model=ApiResponse[dict[str, Any]], summary="Dashboard overview")
def analytics_overview(
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("analytics:read")),
) -> ApiResponse[dict[str, Any]]:
    cache_key = f"analytics:overview:{days}"
    cached = cache_get_json(cache_key)
    if cached is not None:
        return ApiResponse(
            success=True,
            code="ANALYTICS_RETRIEVED",
            message=translator.translate("analytics.retrieved", language=language),
            data=cached,
        )
    data = AnalyticsService(db).overview(days=days)
    cache_set_json(cache_key, data)
    return ApiResponse(
        success=True,
        code="ANALYTICS_RETRIEVED",
        message=translator.translate("analytics.retrieved", language=language),
        data=data,
    )


@router.get(
    "/reservation-trends",
    response_model=ApiResponse[list[dict[str, Any]]],
    summary="Reservation trend series",
)
def reservation_trends(
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("analytics:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    return ApiResponse(
        success=True,
        code="ANALYTICS_RETRIEVED",
        message=translator.translate("analytics.retrieved", language=language),
        data=AnalyticsService(db).reservation_trends(days=days),
    )


@router.get(
    "/stock-movements",
    response_model=ApiResponse[list[dict[str, Any]]],
    summary="Stock movement series",
)
def stock_movements(
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("analytics:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    return ApiResponse(
        success=True,
        code="ANALYTICS_RETRIEVED",
        message=translator.translate("analytics.retrieved", language=language),
        data=AnalyticsService(db).stock_movements(days=days),
    )


@router.get(
    "/product-usage",
    response_model=ApiResponse[list[dict[str, Any]]],
    summary="Most frequently reserved products",
)
def product_usage(
    days: int = Query(default=30, ge=1, le=365),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("analytics:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    return ApiResponse(
        success=True,
        code="ANALYTICS_RETRIEVED",
        message=translator.translate("analytics.retrieved", language=language),
        data=AnalyticsService(db).product_usage(days=days, limit=limit),
    )


@router.get("/product-usage/export", summary="Export product usage as formula-safe CSV")
def export_product_usage(
    days: int = Query(default=30, ge=1, le=365),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _user: User = Depends(require_permission("analytics:read")),
) -> Response:
    csv_body = AnalyticsService(db).export_product_usage_csv(days=days, limit=limit)
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="product-usage.csv"'},
    )
