"""V3.0 pure unit tests: Decimal PO math, waitlist aging, RBAC 9-roles, SoD, barcode sanitization."""

from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

import pytest

from app.core.exceptions import PermissionDenied
from app.reporting.barcodes import sanitize_identifier_code
from app.security.authorization import ensure_not_self_approval, has_permission
from app.services.procurement_service import calculate_po_totals
from app.services.waitlist_service import effective_waitlist_score
from app.utils.datetime_utils import utc_now


@pytest.mark.unit
def test_calculate_po_totals_uses_exact_decimal() -> None:
    totals = calculate_po_totals(
        [(3, Decimal("10.10")), (2, Decimal("5.55"))],
        tax_rate_percent=Decimal("10.00"),
        discount_amount=Decimal("1.40"),
    )
    assert totals["subtotal_amount"] == Decimal("41.40")
    assert totals["tax_amount"] == Decimal("4.14")
    assert totals["discount_amount"] == Decimal("1.40")
    assert totals["total_amount"] == Decimal("44.14")


@pytest.mark.unit
def test_waitlist_aging_improves_effective_priority() -> None:
    now = utc_now()
    fresh_p2 = effective_waitlist_score(2, now, now=now)
    aged_p3 = effective_waitlist_score(3, now - timedelta(hours=120), now=now)
    assert aged_p3 < fresh_p2  # Lower score = served earlier


@pytest.mark.unit
def test_v3_enterprise_rbac_and_separation_of_duties() -> None:
    assert has_permission("SUPER_ADMIN", "system:admin") is True
    assert has_permission("AUDITOR", "audit:read") is True
    assert has_permission("AUDITOR", "inventory:write") is False
    assert has_permission("PROCUREMENT_MANAGER", "procurement:approve") is True
    assert has_permission("WAREHOUSE_MANAGER", "transfers:approve") is True
    assert has_permission("INVENTORY_STAFF", "procurement:approve") is False

    uid = uuid.uuid4()
    with pytest.raises(PermissionDenied):
        ensure_not_self_approval(requester_id=uid, approver_id=uid)
    ensure_not_self_approval(requester_id=uid, approver_id=uuid.uuid4())


@pytest.mark.unit
def test_sanitize_identifier_code_strips_unsafe_characters() -> None:
    assert sanitize_identifier_code("LEG-001") == "LEG-001"
    assert sanitize_identifier_code("WH-MAIN; DROP TABLE users;") == "WH-MAINDROPTABLEusers"
    with pytest.raises(ValueError):
        sanitize_identifier_code("   !!!   ")
