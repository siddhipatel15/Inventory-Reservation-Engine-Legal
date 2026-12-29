"""Predictive stockout risk intelligence (explicitly distinguishing heuristics from probabilities)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta


@dataclass(frozen=True)
class StockoutRiskInput:
    available_quantity: int
    incoming_quantity: int
    safety_stock: int
    daily_demand_forecast: float
    lead_time_days: int
    lead_time_std_days: float = 0.0
    demand_std_daily: float = 0.0


@dataclass(frozen=True)
class StockoutRiskResult:
    risk_level: str
    heuristic_risk_score: float
    is_calibrated_probability: bool
    estimated_stockout_days: int | None
    estimated_stockout_date: str | None
    expected_shortage_quantity: int
    recommended_action: str
    explanation: str


def assess_stockout_risk(inp: StockoutRiskInput, *, now: datetime | None = None) -> StockoutRiskResult:
    """Estimate shortage risk during lead time. Always labeled heuristic (not calibrated prob)."""
    ref = now or datetime.now(UTC)
    effective_stock = max(0, inp.available_quantity) + max(0, inp.incoming_quantity)
    demand = max(0.0, inp.daily_demand_forecast)
    lt = max(1, inp.lead_time_days)
    expected_lt_demand = demand * lt

    # Buffer uncertainty using simple variance combination when variability is supplied.
    sigma_lt = math.sqrt((lt * (inp.demand_std_daily ** 2)) + ((demand * inp.lead_time_std_days) ** 2))
    buffered_lt_demand = expected_lt_demand + 1.28 * sigma_lt
    shortage = max(0, math.ceil(buffered_lt_demand - effective_stock))

    stockout_days: int | None = None
    stockout_date: str | None = None
    if demand > 0:
        stockout_days = math.floor(max(0, inp.available_quantity) / demand)
        stockout_date = (ref + timedelta(days=stockout_days)).date().isoformat()

    if inp.available_quantity <= 0:
        level, score, action = "CRITICAL", 1.0, "CREATE_DRAFT_PO_OR_EMERGENCY_TRANSFER"
    elif shortage > 0 and stockout_days is not None and stockout_days <= lt:
        ratio = min(1.0, shortage / max(1.0, buffered_lt_demand))
        level, score, action = "HIGH", round(0.65 + 0.3 * ratio, 4), "CREATE_DRAFT_PO"
    elif inp.available_quantity <= inp.safety_stock:
        level, score, action = "MEDIUM", 0.5, "REVIEW_SAFETY_STOCK_AND_TRANSFER"
    else:
        level, score, action = "LOW", 0.1, "MONITOR"

    explanation = (
        f"Available={inp.available_quantity}, incoming={inp.incoming_quantity}, "
        f"buffered lead-time demand={buffered_lt_demand:.1f} over {lt}d. "
        f"Heuristic risk score={score:.2f} (not a calibrated probability)."
    )
    return StockoutRiskResult(
        risk_level=level,
        heuristic_risk_score=score,
        is_calibrated_probability=False,
        estimated_stockout_days=stockout_days,
        estimated_stockout_date=stockout_date,
        expected_shortage_quantity=shortage,
        recommended_action=action,
        explanation=explanation,
    )
