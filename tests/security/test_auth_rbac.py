"""Security unit tests: Argon2id, JWT, RBAC matrix, log redaction, audit sanitization, CSV safety."""

from __future__ import annotations

import uuid

import pytest

from app.core.exceptions import PermissionDenied, TokenInvalid
from app.core.logging import redact_sensitive_text
from app.security.authentication import create_access_token, decode_access_token
from app.security.authorization import ensure_permission, has_permission
from app.security.password_hashing import hash_password, verify_password
from app.services.analytics_service import sanitize_csv_cell
from app.services.audit_service import sanitize_metadata


@pytest.mark.unit
def test_argon2id_password_hashing_and_verification() -> None:
    hashed = hash_password("StrongLegalPass!2026")
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, "StrongLegalPass!2026") is True
    assert verify_password(hashed, "WrongPassword") is False


@pytest.mark.unit
def test_jwt_create_and_verify_roundtrip() -> None:
    uid = uuid.uuid4()
    token, expires_in = create_access_token(user_id=uid, role="ADMIN", email="admin@example.test")
    assert expires_in > 0
    payload = decode_access_token(token)
    assert payload["sub"] == str(uid)
    assert payload["role"] == "ADMIN"

    with pytest.raises(TokenInvalid):
        decode_access_token(token + "tampered")


@pytest.mark.unit
def test_rbac_deny_by_default_matrix() -> None:
    assert has_permission("ADMIN", "users:write") is True
    assert has_permission("ADMIN", "reconciliation:run") is True
    assert has_permission("INVENTORY_MANAGER", "inventory:write") is True
    assert has_permission("INVENTORY_MANAGER", "users:write") is False
    assert has_permission("STAFF", "reservations:write") is True
    assert has_permission("STAFF", "inventory:write") is False
    assert has_permission("STAFF", "audit:read") is False
    assert has_permission("UNKNOWN_ROLE", "products:read") is False

    with pytest.raises(PermissionDenied):
        ensure_permission("STAFF", "users:write")


@pytest.mark.unit
def test_log_redaction_and_audit_metadata_sanitization() -> None:
    raw = "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abc password=SuperSecret"
    redacted = redact_sensitive_text(raw)
    assert "eyJhbGciOiJIUzI1NiJ9" not in redacted
    assert "SuperSecret" not in redacted

    cleaned = sanitize_metadata(
        {"sku": "LEG-001", "password": "plain", "nested": {"api_key": "xyz", "ok": 42}}
    )
    assert cleaned["sku"] == "LEG-001"
    assert cleaned["password"] == "[REDACTED]"
    assert cleaned["nested"]["api_key"] == "[REDACTED]"
    assert cleaned["nested"]["ok"] == 42


@pytest.mark.unit
def test_csv_formula_injection_neutralization() -> None:
    assert sanitize_csv_cell("=CMD|' /C calc'!A0").startswith("'")
    assert sanitize_csv_cell("+SUM(A1:A2)").startswith("'")
    assert sanitize_csv_cell("-1+1").startswith("'")
    assert sanitize_csv_cell("@SUM(1)").startswith("'")
    assert sanitize_csv_cell("LEG-001") == "LEG-001"
