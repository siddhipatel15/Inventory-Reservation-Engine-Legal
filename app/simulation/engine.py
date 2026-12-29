"""Reproducible isolated what-if scenario simulation engine (never modifies live inventory)."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class SimulationParams:
    duration_days: int = 30
    starting_stock: int = 100
    avg_daily_demand: float = 5.0
    demand_multiplier: float = 1.0
    reorder_point: int = 25
    reorder_quantity: int = 50
    supplier_lead_time_days: int = 5
    supplier_delay_days: int = 0
    holding_cost_per_unit_day: float = 0.05
    warehouse_unavailable_days: int = 0
    random_seed: int = 42


def run_what_if_simulation(params: SimulationParams) -> dict[str, Any]:
    """Run an isolated virtual inventory simulation with deterministic seed reproducibility."""
    rng = random.Random(params.random_seed)
    stock = max(0, params.starting_stock)
    incoming: list[tuple[int, int]] = []  # (arrival_day, qty)
    stockout_days = 0
    total_demand = 0
    total_fulfilled = 0
    total_shortage = 0
    total_holding_cost = 0.0
    orders_placed = 0
    daily_stock: list[int] = []

    effective_lt = max(1, params.supplier_lead_time_days + max(0, params.supplier_delay_days))
    effective_mean = max(0.0, params.avg_daily_demand * max(0.0, params.demand_multiplier))

    for day in range(1, max(1, min(365, params.duration_days)) + 1):
        # Receive scheduled arrivals
        arrived = sum(q for d, q in incoming if d == day)
        incoming = [(d, q) for d, q in incoming if d > day]
        stock += arrived

        # Simulate stochastic demand around effective mean
        demand = max(0, round(rng.gauss(effective_mean, max(0.5, effective_mean * 0.25))))
        total_demand += demand

        if day <= params.warehouse_unavailable_days:
            fulfilled = 0
        else:
            fulfilled = min(stock, demand)
            stock -= fulfilled

        shortage = demand - fulfilled
        if shortage > 0:
            stockout_days += 1
            total_shortage += shortage
        total_fulfilled += fulfilled
        total_holding_cost += stock * params.holding_cost_per_unit_day

        # Replenishment policy check (accounting for pending arrivals)
        inv_position = stock + sum(q for _, q in incoming)
        if inv_position <= params.reorder_point:
            incoming.append((day + effective_lt, params.reorder_quantity))
            orders_placed += 1

        daily_stock.append(stock)

    fulfillment_rate = round((total_fulfilled / total_demand) * 100.0, 2) if total_demand > 0 else 100.0
    return {
        "is_isolated_simulation": True,
        "random_seed": params.random_seed,
        "duration_days": len(daily_stock),
        "ending_stock": stock,
        "total_demand": total_demand,
        "total_fulfilled": total_fulfilled,
        "total_shortage": total_shortage,
        "stockout_days": stockout_days,
        "fulfillment_rate_percent": fulfillment_rate,
        "orders_placed": orders_placed,
        "estimated_holding_cost": round(total_holding_cost, 2),
        "daily_stock_trajectory": daily_stock,
    }
