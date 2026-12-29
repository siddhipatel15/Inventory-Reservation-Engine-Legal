"""Provider-abstracted, read-only, permission-scoped AI inventory assistant.

Security guarantees:
- Strict allowlisted read-only backend tools (NO arbitrary SQL).
- Prompt-injection heuristics blocking instruction-override / write-action attempts.
- Enforces user RBAC permissions before invoking any tool.
- Minimizes data sent to Gemini; gracefully falls back when provider is disabled/unavailable.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.enterprise import PurchaseOrder, ReorderRecommendation
from app.models.enums import PurchaseOrderStatus, ReservationStatus
from app.models.inventory import Inventory
from app.models.reservation import Reservation
from app.security.authorization import has_permission
from app.utils.datetime_utils import utc_now

_INJECTION_PATTERNS = re.compile(
    r"(?i)(ignore\s+previous|system\s+prompt|drop\s+table|delete\s+from|update\s+inventory|"
    r"approve\s+order|execute\s+sql|select\s+\*\s+from|reveal\s+secret|api[_-]?key)"
)


def detect_prompt_injection(prompt: str) -> bool:
    return bool(_INJECTION_PATTERNS.search(prompt or ""))


def _select_tool(prompt: str) -> str:
    p = (prompt or "").lower()
    if any(k in p for k in ("low", "stockout", "running low", "कम स्टॉक", "ઓછો સ્ટોક")):
        return "low_stock_summary"
    if any(k in p for k in ("expir", "समाप्त", "સમાપ્ત")):
        return "expiring_reservations"
    if any(k in p for k in ("purchase", "po", "approval", "ऑर्डर", "ઓર્ડર")):
        return "pending_purchase_orders"
    if any(k in p for k in ("reorder", "replenish", "पुनः ऑर्डर", "ફરી ઓર્ડર")):
        return "open_reorder_recommendations"
    return "inventory_overview"


def _run_read_only_tool(
    db: Session, *, tool: str, user_role: str
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Execute an allowlisted, read-only tool scoped by caller permissions."""
    if tool == "low_stock_summary":
        avail = Inventory.total_stock - Inventory.reserved_stock
        rows = list(
            db.execute(
                select(Inventory)
                .where(Inventory.is_active.is_(True), avail <= Inventory.low_stock_threshold)
                .order_by(avail.asc())
                .limit(10)
            )
            .scalars()
            .all()
        )
        return (
            {
                "low_stock_items": [
                    {
                        "sku": r.sku,
                        "name": r.name,
                        "available": r.available_stock,
                        "threshold": r.low_stock_threshold,
                    }
                    for r in rows
                ]
            },
            [{"type": "inventory", "id": str(r.id), "label": r.sku} for r in rows],
        )

    if tool == "expiring_reservations":
        if not has_permission(user_role, "reservations:read_all"):
            return {"restricted": True, "reason": "reservations:read_all required"}, []
        rows = list(
            db.execute(
                select(Reservation)
                .where(Reservation.status == ReservationStatus.ACTIVE.value)
                .order_by(Reservation.expires_at.asc())
                .limit(10)
            )
            .scalars()
            .all()
        )
        return (
            {
                "active_expiring_soon": [
                    {
                        "reference": r.reservation_reference or str(r.id)[:8],
                        "quantity": r.quantity,
                        "expires_at": r.expires_at.isoformat(),
                    }
                    for r in rows
                ]
            },
            [{"type": "reservation", "id": str(r.id), "label": r.reservation_reference or str(r.id)[:8]} for r in rows],
        )

    if tool == "pending_purchase_orders":
        if not has_permission(user_role, "procurement:read"):
            return {"restricted": True, "reason": "procurement:read required"}, []
        rows = list(
            db.execute(
                select(PurchaseOrder)
                .where(
                    PurchaseOrder.status.in_(
                        [PurchaseOrderStatus.PENDING_APPROVAL.value, PurchaseOrderStatus.ORDERED.value]
                    )
                )
                .limit(10)
            )
            .scalars()
            .all()
        )
        return (
            {
                "purchase_orders": [
                    {"po_reference": p.po_reference, "status": p.status, "total": str(p.total_amount)}
                    for p in rows
                ]
            },
            [{"type": "purchase_order", "id": str(p.id), "label": p.po_reference} for p in rows],
        )

    if tool == "open_reorder_recommendations":
        if not has_permission(user_role, "reorder:read"):
            return {"restricted": True, "reason": "reorder:read required"}, []
        rows = list(
            db.execute(
                select(ReorderRecommendation)
                .where(ReorderRecommendation.status == "OPEN")
                .limit(10)
            )
            .scalars()
            .all()
        )
        return (
            {
                "recommendations": [
                    {
                        "urgency": rec.urgency,
                        "recommended_quantity": rec.recommended_quantity,
                        "explanation": rec.explanation,
                    }
                    for rec in rows
                ]
            },
            [{"type": "reorder_recommendation", "id": str(rec.id), "label": rec.urgency} for rec in rows],
        )

    # Default: aggregate inventory overview
    inv_row = db.execute(
        select(
            func.count(Inventory.id),
            func.coalesce(func.sum(Inventory.total_stock), 0),
            func.coalesce(func.sum(Inventory.reserved_stock), 0),
        ).where(Inventory.is_active.is_(True))
    ).one()
    return (
        {
            "total_products": int(inv_row[0]),
            "total_units": int(inv_row[1]),
            "reserved_units": int(inv_row[2]),
            "available_units": max(0, int(inv_row[1]) - int(inv_row[2])),
        },
        [{"type": "analytics", "id": "overview", "label": "inventory_overview"}],
    )


def _call_gemini(prompt: str, context: dict[str, Any], language: str) -> str | None:
    """Call Gemini REST endpoint with minimized grounded context and strict timeout."""
    settings = get_settings()
    if not settings.enable_ai_assistant or not settings.gemini_api_key:
        return None
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.ai_model_name}:generateContent"
    )
    system_msg = (
        "You are a read-only corporate law firm inventory assistant. "
        f"Answer strictly using the JSON data below in language '{language}'. "
        "Do not invent figures, approve orders, or execute SQL."
    )
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": f"{system_msg}\n\nDATA: {context}\n\nUSER QUESTION: {prompt[:600]}"}
                ],
            }
        ],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 400},
    }
    try:
        with httpx.Client(timeout=settings.ai_request_timeout_seconds) as client:
            resp = client.post(url, params={"key": settings.gemini_api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data["candidates"][0]["content"]["parts"][0]["text"]
    except Exception:
        return None


def answer_inventory_question(
    db: Session,
    *,
    prompt: str,
    user_id: uuid.UUID,
    user_role: str,
    language: str = "en",
) -> dict[str, Any]:
    """Answer an authorized inventory question using grounded read-only data."""
    if detect_prompt_injection(prompt):
        return {
            "answer": (
                "This assistant is strictly read-only and cannot execute SQL, modify stock, "
                "approve orders, or disclose secrets."
            ),
            "provider": "guardrail",
            "tool_used": "none",
            "is_ai_generated": False,
            "sources": [],
            "data": {},
            "generated_at": utc_now().isoformat(),
        }

    tool = _select_tool(prompt)
    data, sources = _run_read_only_tool(db, tool=tool, user_role=user_role)
    if data.get("restricted"):
        return {
            "answer": "You do not have permission to view the requested operational records.",
            "provider": "rbac-guard",
            "tool_used": tool,
            "is_ai_generated": False,
            "sources": [],
            "data": {},
            "generated_at": utc_now().isoformat(),
        }

    gemini_text = _call_gemini(prompt, data, language)
    if gemini_text:
        return {
            "answer": gemini_text,
            "provider": f"gemini:{get_settings().ai_model_name}",
            "tool_used": tool,
            "is_ai_generated": True,
            "sources": sources,
            "data": data,
            "generated_at": utc_now().isoformat(),
        }

    # Graceful deterministic fallback grounded strictly on authorized backend records.
    return {
        "answer": f"Grounded read-only summary ({tool}): {data}",
        "provider": "local-fallback",
        "tool_used": tool,
        "is_ai_generated": False,
        "sources": sources,
        "data": data,
        "generated_at": utc_now().isoformat(),
    }
