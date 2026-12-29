"""AI demand forecasting and smart reorder recommendation endpoints."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.forecasting import run_forecast_pipeline
from app.ai.reorder import ReorderInput, evaluate_reorder
from app.core.database import get_db
from app.core.dependencies import get_language, require_permission
from app.core.exceptions import AppException
from app.i18n.translator import translator
from app.models.enterprise import (
    DemandForecast,
    ForecastModelRun,
    PurchaseOrder,
    PurchaseOrderItem,
    ReorderRecommendation,
    WarehouseInventory,
)
from app.models.enums import PurchaseOrderStatus, ReservationStatus
from app.models.reservation import Reservation
from app.models.user import User
from app.schemas.common import ApiResponse

router = APIRouter(tags=["AI Forecasting & Reorder"])


@router.post("/forecasting/run/{product_id}", response_model=ApiResponse[dict[str, Any]])
def generate_forecast(
    product_id: uuid.UUID,
    warehouse_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("forecasting:run")),
) -> ApiResponse[dict[str, Any]]:
    # Aggregate fulfilled/confirmed consumption (NOT unfulfilled requests).
    day_bucket = func.date_trunc("day", Reservation.confirmed_at)
    rows = db.execute(
        select(day_bucket, func.coalesce(func.sum(Reservation.quantity), 0))
        .where(
            Reservation.inventory_id == product_id,
            Reservation.status.in_([ReservationStatus.CONFIRMED.value, ReservationStatus.FULFILLED.value]),
            Reservation.confirmed_at.is_not(None),
        )
        .group_by(day_bucket)
        .order_by(day_bucket.asc())
    ).all()
    daily_series = [float(r[1]) for r in rows]
    result = run_forecast_pipeline(daily_series)

    run = ForecastModelRun(
        product_id=product_id,
        warehouse_id=warehouse_id,
        model_name=result.model_name,
        model_version=result.model_version,
        data_points=result.data_points,
        is_insufficient_data=result.is_insufficient_data,
        mae=Decimal(str(result.metrics.mae)) if result.metrics else None,
        rmse=Decimal(str(result.metrics.rmse)) if result.metrics else None,
        wape=Decimal(str(result.metrics.wape)) if result.metrics else None,
        metrics_json=result.comparison,
    )
    db.add(run)
    db.flush()

    for horizon_days, vals in result.horizons.items():
        db.add(
            DemandForecast(
                model_run_id=run.id,
                product_id=product_id,
                warehouse_id=warehouse_id,
                horizon_days=horizon_days,
                predicted_demand=Decimal(str(vals["predicted_demand"])),
                lower_bound=Decimal(str(vals["lower_bound"])),
                upper_bound=Decimal(str(vals["upper_bound"])),
                is_demo_fallback=result.is_insufficient_data,
            )
        )
    db.commit()

    return ApiResponse(
        success=True,
        code="FORECAST_GENERATED",
        message=translator.translate("ai.forecast_ready", language=language),
        data={
            "model_run_id": str(run.id),
            "model_name": result.model_name,
            "data_points": result.data_points,
            "is_insufficient_data": result.is_insufficient_data,
            "metrics": (
                {"mae": result.metrics.mae, "rmse": result.metrics.rmse, "wape": result.metrics.wape}
                if result.metrics
                else None
            ),
            "horizons": result.horizons,
            "comparison": result.comparison,
        },
    )


@router.get("/forecasting", response_model=ApiResponse[list[dict[str, Any]]])
def list_forecasts(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("forecasting:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    runs = list(db.execute(select(ForecastModelRun).order_by(ForecastModelRun.created_at.desc()).limit(50)).scalars().all())
    return ApiResponse(
        success=True,
        code="FORECASTS_LISTED",
        message=translator.translate("ai.forecast_ready", language=language),
        data=[
            {
                "id": str(r.id),
                "product_id": str(r.product_id),
                "warehouse_id": str(r.warehouse_id) if r.warehouse_id else None,
                "model_name": r.model_name,
                "data_points": r.data_points,
                "is_insufficient_data": r.is_insufficient_data,
                "mae": str(r.mae) if r.mae is not None else None,
                "rmse": str(r.rmse) if r.rmse is not None else None,
                "wape": str(r.wape) if r.wape is not None else None,
                "created_at": r.created_at.isoformat(),
            }
            for r in runs
        ],
    )


@router.post("/reorder/generate", response_model=ApiResponse[list[dict[str, Any]]])
def generate_reorder_recommendations(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("reorder:manage")),
) -> ApiResponse[list[dict[str, Any]]]:
    wh_rows = list(db.execute(select(WarehouseInventory)).scalars().all())
    created: list[dict[str, Any]] = []
    for row in wh_rows:
        incoming_po = int(
            db.execute(
                select(func.coalesce(func.sum(PurchaseOrderItem.ordered_quantity - PurchaseOrderItem.received_quantity), 0))
                .join(PurchaseOrder, PurchaseOrder.id == PurchaseOrderItem.purchase_order_id)
                .where(
                    PurchaseOrder.warehouse_id == row.warehouse_id,
                    PurchaseOrderItem.product_id == row.product_id,
                    PurchaseOrder.status.in_([PurchaseOrderStatus.ORDERED.value, PurchaseOrderStatus.PARTIALLY_RECEIVED.value]),
                )
            ).scalar_one()
        )
        fcst = db.execute(
            select(DemandForecast)
            .where(DemandForecast.product_id == row.product_id, DemandForecast.horizon_days == 30)
            .order_by(DemandForecast.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        daily_demand = float(fcst.predicted_demand) / 30.0 if fcst else 0.0
        ev = evaluate_reorder(
            ReorderInput(
                on_hand_quantity=row.on_hand_quantity,
                reserved_quantity=row.reserved_quantity,
                damaged_quantity=row.damaged_quantity,
                incoming_po_quantity=incoming_po,
                incoming_transfer_quantity=row.in_transit_quantity,
                daily_demand_forecast=daily_demand,
                lead_time_days=7,
                safety_stock=row.safety_stock,
                max_stock_level=row.max_stock_level,
            )
        )
        if not ev.should_reorder:
            continue
        existing = db.execute(
            select(ReorderRecommendation).where(
                ReorderRecommendation.product_id == row.product_id,
                ReorderRecommendation.warehouse_id == row.warehouse_id,
                ReorderRecommendation.status == "OPEN",
            )
        ).scalar_one_or_none()
        if existing is not None:
            continue
        rec = ReorderRecommendation(
            product_id=row.product_id,
            warehouse_id=row.warehouse_id,
            inventory_position=ev.inventory_position,
            reorder_point=ev.reorder_point,
            recommended_quantity=ev.recommended_quantity,
            urgency=ev.urgency,
            status="OPEN",
            explanation=ev.explanation,
            estimated_stockout_days=ev.estimated_stockout_days,
        )
        db.add(rec)
        db.flush()
        created.append(
            {
                "id": str(rec.id),
                "product_id": str(rec.product_id),
                "warehouse_id": str(rec.warehouse_id),
                "recommended_quantity": rec.recommended_quantity,
                "urgency": rec.urgency,
                "explanation": rec.explanation,
            }
        )
    db.commit()
    return ApiResponse(
        success=True,
        code="REORDER_RECOMMENDATIONS_GENERATED",
        message=translator.translate("ai.reorder_ready", language=language),
        data=created,
    )


@router.get("/reorder", response_model=ApiResponse[list[dict[str, Any]]])
def list_reorder_recommendations(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("reorder:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(ReorderRecommendation).order_by(ReorderRecommendation.created_at.desc()).limit(100)).scalars().all())
    return ApiResponse(
        success=True,
        code="REORDER_LISTED",
        message=translator.translate("ai.reorder_ready", language=language),
        data=[
            {
                "id": str(r.id),
                "product_id": str(r.product_id),
                "warehouse_id": str(r.warehouse_id),
                "inventory_position": r.inventory_position,
                "reorder_point": r.reorder_point,
                "recommended_quantity": r.recommended_quantity,
                "urgency": r.urgency,
                "status": r.status,
                "explanation": r.explanation,
                "estimated_stockout_days": r.estimated_stockout_days,
            }
            for r in rows
        ],
    )


@router.post("/reorder/{rec_id}/dismiss", response_model=ApiResponse[dict[str, Any]])
def dismiss_recommendation(
    rec_id: uuid.UUID,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("reorder:manage")),
) -> ApiResponse[dict[str, Any]]:
    rec = db.get(ReorderRecommendation, rec_id)
    if rec is None:
        raise AppException(status_code=404, code="RECOMMENDATION_NOT_FOUND", message_key="inventory.not_found")
    rec.status = "DISMISSED"
    db.commit()
    return ApiResponse(
        success=True,
        code="REORDER_DISMISSED",
        message=translator.translate("ai.reorder_ready", language=language),
        data={"id": str(rec.id), "status": rec.status},
    )
