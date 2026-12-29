"""Smart reorder recommendation engine (advisory only; never auto-places orders)."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class ReorderInput:
    on_hand_quantity: int
    reserved_quantity: int
    damaged_quantity: int
    incoming_po_quantity: int
    incoming_transfer_quantity: int
    daily_demand_forecast: float
    lead_time_days: int
    safety_stock: int
    max_stock_level: int | None = None
    min_order_quantity: int = 1
    package_size: int = 1


@dataclass(frozen=True)
class ReorderEvaluation:
    should_reorder: bool
    inventory_position: int
    reorder_point: int
    recommended_quantity: int
    urgency: str
    estimated_stockout_days: int | None
    explanation: str


def evaluate_reorder(inp: ReorderInput) -> ReorderEvaluation:
    """Compute inventory position, reorder point (ROP), urgency, and MOQ/pack-aligned order qty.

    Inventory Position = (On-hand - Reserved - Damaged) + Incoming POs + Incoming Transfers
    Reorder Point      = ceil(Expected Daily Demand * Lead Time Days) + Safety Stock
    """
    available = max(0, inp.on_hand_quantity - inp.reserved_quantity - inp.damaged_quantity)
    position = available + max(0, inp.incoming_po_quantity) + max(0, inp.incoming_transfer_quantity)
    lead_time_demand = math.ceil(max(0.0, inp.daily_demand_forecast) * max(1, inp.lead_time_days))
    rop = lead_time_demand + max(0, inp.safety_stock)

    stockout_days: int | None = None
    if inp.daily_demand_forecast > 0:
        stockout_days = math.floor(available / inp.daily_demand_forecast)

    if position >= rop:
        return ReorderEvaluation(
            should_reorder=False,
            inventory_position=position,
            reorder_point=rop,
            recommended_quantity=0,
            urgency="NONE",
            estimated_stockout_days=stockout_days,
            explanation=(
                f"Inventory position ({position}) meets or exceeds reorder point ({rop}). "
                "No replenishment required."
            ),
        )

    target = inp.max_stock_level if inp.max_stock_level and inp.max_stock_level > rop else rop + lead_time_demand
    raw_qty = max(1, target - position)
    moq_qty = max(raw_qty, max(1, inp.min_order_quantity))
    pkg = max(1, inp.package_size)
    recommended = math.ceil(moq_qty / pkg) * pkg

    if available <= 0:
        urgency = "CRITICAL"
    elif stockout_days is not None and stockout_days <= inp.lead_time_days:
        urgency = "HIGH"
    elif position < inp.safety_stock:
        urgency = "HIGH"
    else:
        urgency = "MEDIUM"

    explanation = (
        f"Inventory position ({position}) is below reorder point ({rop} = "
        f"{lead_time_demand} lead-time demand + {inp.safety_stock} safety stock). "
        f"Recommended order: {recommended} units (MOQ={inp.min_order_quantity}, pack={pkg})."
    )
    return ReorderEvaluation(
        should_reorder=True,
        inventory_position=position,
        reorder_point=rop,
        recommended_quantity=recommended,
        urgency=urgency,
        estimated_stockout_days=stockout_days,
        explanation=explanation,
    )
