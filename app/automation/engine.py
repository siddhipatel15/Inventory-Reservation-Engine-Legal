"""Safe declarative workflow validation, cycle detection, and condition evaluation.

Strictly NO arbitrary Python, JavaScript, shell, or SQL execution.
"""

from __future__ import annotations

from typing import Any

ALLOWED_TRIGGERS: frozenset[str] = frozenset(
    {
        "inventory.low_stock",
        "inventory.out_of_stock",
        "reservation.created",
        "reservation.expired",
        "reservation.cancelled",
        "waitlist.created",
        "po.created",
        "po.approved",
        "goods.received",
        "transfer.completed",
        "anomaly.detected",
        "stockout_risk.detected",
        "budget.threshold_reached",
        "asset.maintenance_due",
    }
)

ALLOWED_ACTIONS: frozenset[str] = frozenset(
    {
        "notify.in_app",
        "notify.email",
        "po.create_draft",
        "transfer.create_draft",
        "approval.request",
        "report.generate",
        "webhook.emit",
        "task.schedule_followup",
    }
)

ALLOWED_OPERATORS: frozenset[str] = frozenset({"eq", "ne", "gt", "gte", "lt", "lte", "in"})


def validate_workflow_definition(definition: dict[str, Any]) -> list[str]:
    """Validate declarative trigger, conditions, allowlisted actions, and DAG acyclicity."""
    errors: list[str] = []
    trigger = definition.get("trigger")
    if trigger not in ALLOWED_TRIGGERS:
        errors.append(f"Disallowed trigger: {trigger}")

    for cond in definition.get("conditions", []):
        op = cond.get("operator")
        if op not in ALLOWED_OPERATORS:
            errors.append(f"Disallowed operator: {op}")

    actions = definition.get("actions", [])
    if not actions:
        errors.append("Workflow must define at least one allowlisted action")
    for act in actions:
        atype = act.get("type")
        if atype not in ALLOWED_ACTIONS:
            errors.append(f"Disallowed action: {atype}")

    # Detect cycles in optional transition graph using DFS.
    edges: dict[str, list[str]] = definition.get("edges", {})
    visited: set[str] = set()
    active_stack: set[str] = set()

    def _has_cycle(node: str) -> bool:
        visited.add(node)
        active_stack.add(node)
        for nxt in edges.get(node, []):
            if nxt not in visited:
                if _has_cycle(nxt):
                    return True
            elif nxt in active_stack:
                return True
        active_stack.remove(node)
        return False

    for node in list(edges.keys()):
        if node not in visited and _has_cycle(node):
            errors.append(f"Cycle detected in workflow graph at node '{node}'")
            break

    return errors


def evaluate_conditions(conditions: list[dict[str, Any]], event_payload: dict[str, Any]) -> bool:
    """Evaluate all declarative conditions against an event payload safely."""
    for cond in conditions:
        field = str(cond.get("field", ""))
        op = cond.get("operator")
        expected = cond.get("value")
        actual = event_payload.get(field)
        if actual is None:
            return False
        if op == "eq" and actual != expected:
            return False
        elif op == "ne" and actual == expected:
            return False
        elif op == "gt" and not (actual > expected):
            return False
        elif op == "gte" and not (actual >= expected):
            return False
        elif op == "lt" and not (actual < expected):
            return False
        elif op == "lte" and not (actual <= expected):
            return False
        elif op == "in" and actual not in (expected if isinstance(expected, list) else [expected]):
            return False
    return True
