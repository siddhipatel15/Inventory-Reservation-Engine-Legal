"""Transparent weighted supplier risk scoring separating missing data from poor performance."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SupplierRiskInput:
    total_completed_orders: int
    on_time_delivery_rate: float | None
    damaged_goods_rate: float | None
    cancellation_rate: float | None
    avg_delay_days: float | None


@dataclass(frozen=True)
class SupplierRiskResult:
    status: str
    risk_score: float | None
    risk_level: str
    explanation: str


def evaluate_supplier_risk(inp: SupplierRiskInput) -> SupplierRiskResult:
    """Never penalize suppliers solely because historical records are insufficient."""
    if inp.total_completed_orders < 3:
        return SupplierRiskResult(
            status="INSUFFICIENT_DATA",
            risk_score=None,
            risk_level="UNKNOWN",
            explanation=(
                f"Only {inp.total_completed_orders} completed orders recorded (minimum 3 required). "
                "Insufficient data is distinct from poor performance."
            ),
        )

    score = 0.0
    weight_used = 0.0
    parts: list[str] = []

    if inp.on_time_delivery_rate is not None:
        late_risk = max(0.0, min(1.0, 1.0 - inp.on_time_delivery_rate))
        score += late_risk * 45.0
        weight_used += 45.0
        parts.append(f"on_time={inp.on_time_delivery_rate:.0%}")
    if inp.damaged_goods_rate is not None:
        dmg_risk = max(0.0, min(1.0, inp.damaged_goods_rate * 5.0))
        score += dmg_risk * 25.0
        weight_used += 25.0
        parts.append(f"damaged={inp.damaged_goods_rate:.1%}")
    if inp.cancellation_rate is not None:
        cnl_risk = max(0.0, min(1.0, inp.cancellation_rate * 3.0))
        score += cnl_risk * 15.0
        weight_used += 15.0
        parts.append(f"cancelled={inp.cancellation_rate:.1%}")
    if inp.avg_delay_days is not None:
        delay_risk = max(0.0, min(1.0, inp.avg_delay_days / 14.0))
        score += delay_risk * 15.0
        weight_used += 15.0
        parts.append(f"avg_delay={inp.avg_delay_days:.1f}d")

    normalized = round((score / weight_used) * 100.0, 2) if weight_used > 0 else 0.0
    if normalized >= 65.0:
        level = "HIGH"
    elif normalized >= 35.0:
        level = "MEDIUM"
    else:
        level = "LOW"

    return SupplierRiskResult(
        status="ASSESSED",
        risk_score=normalized,
        risk_level=level,
        explanation=f"Risk score {normalized}/100 ({level}) from {inp.total_completed_orders} orders ({', '.join(parts)}).",
    )
