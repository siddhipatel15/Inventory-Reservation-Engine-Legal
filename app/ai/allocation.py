"""Intelligent warehouse allocation proposal engine (advisory; never reserves stale stock)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WarehouseCandidate:
    warehouse_id: str
    warehouse_code: str
    available_quantity: int
    safety_stock: int
    unit_shipping_cost: float
    delivery_days: int
    is_active: bool = True


@dataclass(frozen=True)
class AllocationLine:
    warehouse_id: str
    warehouse_code: str
    quantity: int
    estimated_cost: float
    delivery_days: int


@dataclass(frozen=True)
class AllocationPlan:
    requested_quantity: int
    allocated_quantity: int
    unfulfilled_quantity: int
    total_estimated_cost: float
    max_delivery_days: int
    is_split: bool
    lines: list[AllocationLine]
    explanation: str


def recommend_warehouse_allocation(
    candidates: list[WarehouseCandidate],
    requested_quantity: int,
    *,
    cost_weight: float = 0.6,
    delay_weight: float = 0.4,
    protect_safety_stock: bool = True,
) -> AllocationPlan:
    """Rank active warehouses by weighted shipping cost & delay, protecting safety stock first."""
    if requested_quantity <= 0:
        raise ValueError("requested_quantity must be positive")

    active = [c for c in candidates if c.is_active and c.available_quantity > 0]
    if not active:
        return AllocationPlan(
            requested_quantity=requested_quantity,
            allocated_quantity=0,
            unfulfilled_quantity=requested_quantity,
            total_estimated_cost=0.0,
            max_delivery_days=0,
            is_split=False,
            lines=[],
            explanation="No active warehouse has available stock.",
        )

    max_cost = max(c.unit_shipping_cost for c in active) or 1.0
    max_days = max(c.delivery_days for c in active) or 1.0

    def _score(c: WarehouseCandidate) -> tuple[float, int, str]:
        norm_cost = c.unit_shipping_cost / max_cost
        norm_delay = c.delivery_days / max_days
        return (cost_weight * norm_cost + delay_weight * norm_delay, -c.available_quantity, c.warehouse_code)

    ranked = sorted(active, key=_score)
    remaining = requested_quantity
    lines: list[AllocationLine] = []

    # First pass: allocate only above safety stock when protection is enabled.
    for pass_num in (1, 2):
        if remaining <= 0:
            break
        if pass_num == 2 and protect_safety_stock:
            break
        for c in ranked:
            if remaining <= 0:
                break
            eligible = max(0, c.available_quantity - c.safety_stock) if protect_safety_stock else c.available_quantity
            if eligible <= 0:
                continue
            take = min(remaining, eligible)
            lines.append(
                AllocationLine(
                    warehouse_id=c.warehouse_id,
                    warehouse_code=c.warehouse_code,
                    quantity=take,
                    estimated_cost=round(take * c.unit_shipping_cost, 2),
                    delivery_days=c.delivery_days,
                )
            )
            remaining -= take

    allocated = requested_quantity - remaining
    total_cost = round(sum(l.estimated_cost for l in lines), 2)
    worst_days = max((l.delivery_days for l in lines), default=0)
    explanation = (
        f"Proposed allocation across {len(lines)} warehouse(s) minimizing weighted cost "
        f"({cost_weight}) and delivery delay ({delay_weight}); safety_stock_protected={protect_safety_stock}. "
        "Proposal only — revalidate under PostgreSQL row locks before reserving."
    )
    return AllocationPlan(
        requested_quantity=requested_quantity,
        allocated_quantity=allocated,
        unfulfilled_quantity=remaining,
        total_estimated_cost=total_cost,
        max_delivery_days=worst_days,
        is_split=len(lines) > 1,
        lines=lines,
        explanation=explanation,
    )
