"""V4.0 Intelligence, Simulation & Declarative Workflow Automation endpoints."""

from __future__ import annotations

import uuid
from dataclasses import asdict
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.allocation import WarehouseCandidate, recommend_warehouse_allocation
from app.ai.anomaly_detection import (
    ALLOWED_ANOMALY_TRANSITIONS,
    detect_anomalies_iqr,
    detect_anomalies_zscore,
)
from app.ai.stockout_risk import StockoutRiskInput, assess_stockout_risk
from app.ai.supplier_risk import SupplierRiskInput, evaluate_supplier_risk
from app.automation.engine import (
    ALLOWED_ACTIONS,
    ALLOWED_TRIGGERS,
    evaluate_conditions,
    validate_workflow_definition,
)
from app.core.database import get_db
from app.core.dependencies import get_language, require_permission
from app.core.exceptions import AppException
from app.i18n.translator import translator
from app.models.user import User
from app.models.v4_enterprise import InventoryAnomaly, SimulationRun, WorkflowDefinition
from app.schemas.common import ApiResponse
from app.simulation.engine import SimulationParams, run_what_if_simulation

router = APIRouter(tags=["V4 Intelligence & Automation"])


class AnomalyScanIn(BaseModel):
    values: list[float] = Field(min_length=4, max_length=1000)
    method: str = Field(default="z_score")
    threshold: float = Field(default=2.5, gt=0.5, le=10.0)
    product_id: uuid.UUID | None = None
    warehouse_id: uuid.UUID | None = None
    persist: bool = True


class AnomalyReviewIn(BaseModel):
    target_status: str
    resolution_notes: str | None = Field(default=None, max_length=500)


class StockoutRiskIn(BaseModel):
    available_quantity: int = Field(ge=0)
    incoming_quantity: int = Field(default=0, ge=0)
    safety_stock: int = Field(default=0, ge=0)
    daily_demand_forecast: float = Field(ge=0)
    lead_time_days: int = Field(ge=1, le=365)
    lead_time_std_days: float = Field(default=0.0, ge=0)
    demand_std_daily: float = Field(default=0.0, ge=0)


class AllocationCandidateIn(BaseModel):
    warehouse_id: str
    warehouse_code: str
    available_quantity: int = Field(ge=0)
    safety_stock: int = Field(default=0, ge=0)
    unit_shipping_cost: float = Field(ge=0)
    delivery_days: int = Field(ge=0)
    is_active: bool = True


class AllocationRequestIn(BaseModel):
    candidates: list[AllocationCandidateIn] = Field(min_length=1, max_length=50)
    requested_quantity: int = Field(gt=0)
    cost_weight: float = Field(default=0.6, ge=0, le=1)
    delay_weight: float = Field(default=0.4, ge=0, le=1)
    protect_safety_stock: bool = True


class SupplierRiskRequestIn(BaseModel):
    total_completed_orders: int = Field(ge=0)
    on_time_delivery_rate: float | None = Field(default=None, ge=0, le=1)
    damaged_goods_rate: float | None = Field(default=None, ge=0, le=1)
    cancellation_rate: float | None = Field(default=None, ge=0, le=1)
    avg_delay_days: float | None = Field(default=None, ge=0)


class SimulationRequestIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    scenario_type: str = Field(default="what_if", max_length=48)
    duration_days: int = Field(default=30, ge=1, le=365)
    starting_stock: int = Field(default=100, ge=0)
    avg_daily_demand: float = Field(default=5.0, ge=0)
    demand_multiplier: float = Field(default=1.0, ge=0, le=20)
    reorder_point: int = Field(default=25, ge=0)
    reorder_quantity: int = Field(default=50, ge=1)
    supplier_lead_time_days: int = Field(default=5, ge=1, le=180)
    supplier_delay_days: int = Field(default=0, ge=0, le=180)
    holding_cost_per_unit_day: float = Field(default=0.05, ge=0)
    warehouse_unavailable_days: int = Field(default=0, ge=0, le=365)
    random_seed: int = Field(default=42)
    persist: bool = True


class WorkflowIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    trigger_event: str
    definition_json: dict[str, Any]
    is_enabled: bool = True


class WorkflowTestEvalIn(BaseModel):
    definition_json: dict[str, Any]
    sample_event: dict[str, Any]


# --- Anomalies ---
@router.get("/intelligence/anomalies", response_model=ApiResponse[list[dict[str, Any]]])
def list_anomalies(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("analytics:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(InventoryAnomaly).order_by(InventoryAnomaly.created_at.desc()).limit(100)).scalars().all())
    return ApiResponse(
        success=True,
        code="ANOMALIES_LISTED",
        message=translator.translate("v4.listed", language=language),
        data=[
            {
                "id": str(a.id),
                "anomaly_type": a.anomaly_type,
                "detection_method": a.detection_method,
                "anomaly_score": str(a.anomaly_score),
                "severity": a.severity,
                "status": a.status,
                "explanation": a.explanation,
                "resolution_notes": a.resolution_notes,
            }
            for a in rows
        ],
    )


@router.post("/intelligence/anomalies/scan", response_model=ApiResponse[list[dict[str, Any]]])
def run_anomaly_scan(
    payload: AnomalyScanIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("forecasting:run")),
) -> ApiResponse[list[dict[str, Any]]]:
    method = payload.method.lower()
    if method == "iqr":
        findings = detect_anomalies_iqr(payload.values)
    else:
        findings = detect_anomalies_zscore(payload.values, threshold=payload.threshold)

    output = []
    for f in findings:
        item: dict[str, Any] = asdict(f)
        if payload.persist:
            rec = InventoryAnomaly(
                anomaly_type="statistical_outlier",
                product_id=payload.product_id,
                warehouse_id=payload.warehouse_id,
                detection_method=f.method,
                anomaly_score=Decimal(str(f.score)),
                severity=f.severity,
                explanation=f.explanation,
                status="DETECTED",
            )
            db.add(rec)
            db.flush()
            item["id"] = str(rec.id)
        output.append(item)
    if payload.persist and findings:
        db.commit()

    return ApiResponse(
        success=True,
        code="ANOMALY_SCAN_COMPLETE",
        message=translator.translate("v4.analysis_complete", language=language),
        data=output,
    )


@router.post("/intelligence/anomalies/{anomaly_id}/review", response_model=ApiResponse[dict[str, Any]])
def review_anomaly(
    anomaly_id: uuid.UUID,
    payload: AnomalyReviewIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("analytics:read")),
) -> ApiResponse[dict[str, Any]]:
    rec = db.execute(select(InventoryAnomaly).where(InventoryAnomaly.id == anomaly_id).with_for_update()).scalar_one_or_none()
    if rec is None:
        raise AppException(status_code=404, code="ANOMALY_NOT_FOUND", message_key="v4.not_found")
    target = payload.target_status.upper()
    if target not in ALLOWED_ANOMALY_TRANSITIONS.get(rec.status, frozenset()):
        raise AppException(status_code=409, code="INVALID_ANOMALY_STATE", message_key="v4.invalid_state")
    rec.status = target
    rec.resolution_notes = payload.resolution_notes
    db.commit()
    return ApiResponse(
        success=True,
        code="ANOMALY_UPDATED",
        message=translator.translate("v4.updated", language=language),
        data={"id": str(rec.id), "status": rec.status},
    )


# --- Stockout Risk, Allocation & Supplier Risk (Advisory Only) ---
@router.post("/intelligence/stockout-risk", response_model=ApiResponse[dict[str, Any]])
def evaluate_stockout_risk_endpoint(
    payload: StockoutRiskIn,
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("forecasting:read")),
) -> ApiResponse[dict[str, Any]]:
    result = assess_stockout_risk(StockoutRiskInput(**payload.model_dump()))
    return ApiResponse(
        success=True,
        code="STOCKOUT_RISK_ASSESSED",
        message=translator.translate("v4.analysis_complete", language=language),
        data=asdict(result),
    )


@router.post("/intelligence/allocation", response_model=ApiResponse[dict[str, Any]])
def recommend_allocation_endpoint(
    payload: AllocationRequestIn,
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("inventory:read")),
) -> ApiResponse[dict[str, Any]]:
    plan = recommend_warehouse_allocation(
        [WarehouseCandidate(**c.model_dump()) for c in payload.candidates],
        payload.requested_quantity,
        cost_weight=payload.cost_weight,
        delay_weight=payload.delay_weight,
        protect_safety_stock=payload.protect_safety_stock,
    )
    return ApiResponse(
        success=True,
        code="ALLOCATION_PROPOSED",
        message=translator.translate("v4.analysis_complete", language=language),
        data=asdict(plan),
    )


@router.post("/intelligence/supplier-risk", response_model=ApiResponse[dict[str, Any]])
def evaluate_supplier_risk_endpoint(
    payload: SupplierRiskRequestIn,
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("suppliers:read")),
) -> ApiResponse[dict[str, Any]]:
    result = evaluate_supplier_risk(SupplierRiskInput(**payload.model_dump()))
    return ApiResponse(
        success=True,
        code="SUPPLIER_RISK_ASSESSED",
        message=translator.translate("v4.analysis_complete", language=language),
        data=asdict(result),
    )


# --- Isolated Digital Twin / What-If Simulations ---
@router.get("/simulations", response_model=ApiResponse[list[dict[str, Any]]])
def list_simulations(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("analytics:read")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(SimulationRun).order_by(SimulationRun.created_at.desc()).limit(50)).scalars().all())
    return ApiResponse(
        success=True,
        code="SIMULATIONS_LISTED",
        message=translator.translate("v4.listed", language=language),
        data=[
            {
                "id": str(s.id),
                "name": s.name,
                "scenario_type": s.scenario_type,
                "random_seed": s.random_seed,
                "is_isolated_simulation": s.is_isolated_simulation,
                "results": s.results_json,
                "created_at": s.created_at.isoformat(),
            }
            for s in rows
        ],
    )


@router.post("/simulations", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def run_simulation(
    payload: SimulationRequestIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("forecasting:run")),
) -> ApiResponse[dict[str, Any]]:
    params = SimulationParams(
        duration_days=payload.duration_days,
        starting_stock=payload.starting_stock,
        avg_daily_demand=payload.avg_daily_demand,
        demand_multiplier=payload.demand_multiplier,
        reorder_point=payload.reorder_point,
        reorder_quantity=payload.reorder_quantity,
        supplier_lead_time_days=payload.supplier_lead_time_days,
        supplier_delay_days=payload.supplier_delay_days,
        holding_cost_per_unit_day=payload.holding_cost_per_unit_day,
        warehouse_unavailable_days=payload.warehouse_unavailable_days,
        random_seed=payload.random_seed,
    )
    results = run_what_if_simulation(params)
    sim_id: str | None = None
    if payload.persist:
        rec = SimulationRun(
            name=payload.name,
            scenario_type=payload.scenario_type,
            random_seed=payload.random_seed,
            parameters_json=asdict(params),
            results_json=results,
            is_isolated_simulation=True,
            created_by=user.id,
        )
        db.add(rec)
        db.commit()
        sim_id = str(rec.id)
    return ApiResponse(
        success=True,
        code="SIMULATION_COMPLETE",
        message=translator.translate("v4.simulation_complete", language=language),
        data={"id": sim_id, "name": payload.name, "results": results},
    )


# --- Declarative Workflows ---
@router.get("/workflows/catalog", response_model=ApiResponse[dict[str, Any]])
def workflow_catalog(
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("analytics:read")),
) -> ApiResponse[dict[str, Any]]:
    return ApiResponse(
        success=True,
        code="WORKFLOW_CATALOG",
        message=translator.translate("v4.listed", language=language),
        data={"triggers": sorted(ALLOWED_TRIGGERS), "actions": sorted(ALLOWED_ACTIONS)},
    )


@router.get("/workflows", response_model=ApiResponse[list[dict[str, Any]]])
def list_workflows(
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[list[dict[str, Any]]]:
    rows = list(db.execute(select(WorkflowDefinition).order_by(WorkflowDefinition.created_at.desc()).limit(100)).scalars().all())
    return ApiResponse(
        success=True,
        code="WORKFLOWS_LISTED",
        message=translator.translate("workflow.listed", language=language),
        data=[
            {
                "id": str(w.id),
                "name": w.name,
                "trigger_event": w.trigger_event,
                "version": w.version,
                "is_enabled": w.is_enabled,
                "definition_json": w.definition_json,
            }
            for w in rows
        ],
    )


@router.post("/workflows", response_model=ApiResponse[dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_workflow(
    payload: WorkflowIn,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[dict[str, Any]]:
    defn = dict(payload.definition_json)
    defn.setdefault("trigger", payload.trigger_event)
    errors = validate_workflow_definition(defn)
    if errors:
        raise AppException(
            status_code=400,
            code="INVALID_WORKFLOW_DEFINITION",
            message_key="workflow.invalid",
            details={"errors": errors},
        )
    wf = WorkflowDefinition(
        name=payload.name,
        trigger_event=payload.trigger_event,
        version=1,
        is_enabled=payload.is_enabled,
        definition_json=defn,
        created_by=user.id,
    )
    db.add(wf)
    db.commit()
    return ApiResponse(
        success=True,
        code="WORKFLOW_CREATED",
        message=translator.translate("workflow.created", language=language),
        data={"id": str(wf.id), "name": wf.name, "is_enabled": wf.is_enabled},
    )


@router.post("/workflows/{workflow_id}/toggle", response_model=ApiResponse[dict[str, Any]])
def toggle_workflow(
    workflow_id: uuid.UUID,
    db: Session = Depends(get_db),
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[dict[str, Any]]:
    wf = db.execute(select(WorkflowDefinition).where(WorkflowDefinition.id == workflow_id)).scalar_one_or_none()
    if wf is None:
        raise AppException(status_code=404, code="WORKFLOW_NOT_FOUND", message_key="v4.not_found")
    wf.is_enabled = not wf.is_enabled
    db.commit()
    return ApiResponse(
        success=True,
        code="WORKFLOW_TOGGLED",
        message=translator.translate("v4.updated", language=language),
        data={"id": str(wf.id), "is_enabled": wf.is_enabled},
    )


@router.post("/workflows/test-eval", response_model=ApiResponse[dict[str, Any]])
def test_workflow_eval(
    payload: WorkflowTestEvalIn,
    language: str = Depends(get_language),
    _user: User = Depends(require_permission("system:admin")),
) -> ApiResponse[dict[str, Any]]:
    errors = validate_workflow_definition(payload.definition_json)
    matched = False if errors else evaluate_conditions(payload.definition_json.get("conditions", []), payload.sample_event)
    return ApiResponse(
        success=True,
        code="WORKFLOW_TESTED",
        message=translator.translate("v4.analysis_complete", language=language),
        data={"valid": len(errors) == 0, "errors": errors, "conditions_matched": matched},
    )
